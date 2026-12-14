from django.core.exceptions import ValidationError
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from catalog.models import MachineSpec

from .models import (ROUTING_ORDER, CalibrationRecord, CanFormat, FormatConsumable,
                     RoutingStep, SupplierConfirmation)

S = CanFormat.Status

# Fields that define a released format; changing them requires a new version (rule 18.2.1).
TECHNICAL_FIELDS = (
    "code", "version", "diameter_mm", "height_mm", "sheet_id", "seam_overlap_mm", "web_mm",
    "calibrated_flans_per_sheet", "cans_per_pallet", "pads_per_pallet", "bottom_end_id", "top_lid_id",
    "consumable_mode",
)
DEFAULT_MACHINES = {"coil_cut": "HL1200", "coat": "MS4", "print": "MS4", "flan_cut": "SGS120"}


@receiver(pre_save, sender=CanFormat, dispatch_uid="formats_guard")
def guard_format(sender, instance, raw=False, **kwargs):
    if raw:
        return
    old = None if instance._state.adding else CanFormat.objects.filter(pk=instance.pk).first()

    if old is not None:
        # Only an administrator (flag set by the admin, see CanFormatAdmin) may reactivate an archived format.
        if (old.status == S.ARCHIVED and instance.status != S.ARCHIVED
                and not getattr(instance, "_admin_override", False)):
            raise ValidationError("An archived format cannot be reactivated.")
        if old.status == S.RELEASED:
            if instance.status == S.DRAFT:
                raise ValidationError("A released format cannot return to draft; create a new version.")
            changed = [f for f in TECHNICAL_FIELDS if getattr(old, f) != getattr(instance, f)]
            if changed:
                raise ValidationError(
                    f"A released format is read-only ({', '.join(changed)}); create a new version.")

    # Release gate: calibration pass or written confirmation of the geometric yield.
    if instance.status == S.RELEASED and (old is None or old.status != S.RELEASED):
        passed = bool(instance.pk) and CalibrationRecord.objects.filter(
            can_format_id=instance.pk, result=CalibrationRecord.Result.PASS).exists()
        confirmed = bool(instance.yield_confirmation.strip()) and instance.yield_confirmed_by_id is not None
        if not (passed or confirmed):
            raise ValidationError(
                "Release requires a passing calibration check or a written confirmation of the geometric yield.")


def _copy_from_previous(new, prev):
    for c in prev.consumables.all():
        FormatConsumable.objects.create(can_format=new, material=c.material, rate_per_can=c.rate_per_can,
                                        source=c.source, model_error_pct=c.model_error_pct)
    for r in prev.routing.all():
        RoutingStep.objects.create(can_format=new, seq=r.seq, stage=r.stage, machine=r.machine,
                                   rate_profile=r.rate_profile)
    for sc in prev.supplier_confirmations.all():
        SupplierConfirmation.objects.create(can_format=new, machine=sc.machine, text=sc.text,
                                            reference=sc.reference, confirmed_on=sc.confirmed_on,
                                            recorded_by=sc.recorded_by)
    cal = getattr(prev, "calibration", None)
    if cal is not None:
        CalibrationRecord.objects.create(can_format=new, reference_quantity=cal.reference_quantity,
                                         expected=cal.expected, tolerance=cal.tolerance)


def _default_routing(fmt):
    machines = {m.code: m for m in MachineSpec.objects.filter(code__in=set(DEFAULT_MACHINES.values()))}
    for seq, stage in ROUTING_ORDER.items():
        machine = machines.get(DEFAULT_MACHINES.get(stage))
        RoutingStep.objects.create(can_format=fmt, seq=seq, stage=stage, machine=machine,
                                   rate_profile=machine.default_profile if machine else None)


@receiver(post_save, sender=CanFormat, dispatch_uid="formats_after_save")
def format_after_save(sender, instance, created, raw=False, **kwargs):
    if raw:
        return
    if created:
        if instance.previous_version_id:
            _copy_from_previous(instance, instance.previous_version)
        if not instance.routing.exists():
            _default_routing(instance)
    # Releasing a new version archives the version it replaces.
    if instance.status == S.RELEASED and instance.previous_version_id:
        prev = instance.previous_version
        if prev.status == S.RELEASED:
            prev.status = S.ARCHIVED
            prev.save()
