from django.utils.translation import gettext, gettext_lazy
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db.models.signals import m2m_changed, post_delete, post_save, pre_delete, pre_save
from django.dispatch import receiver

from core.models import SystemSetting

from . import references as refs
from .models import EndSpec, MachineRateProfile, MaterialRate, PSFCode, ReferenceValue, SteelSheet

def _n(value):
    """Decimal without trailing zeros: 0.160000 -> 0.16, 952.000000 -> 952."""
    return f"{value.normalize():f}"


def describe_psf(instance):
    """Human description built from the six PSF segments (also used by the code builder). The wording of every
    segment is the label of its value in the lists, so a new phase or cut code describes itself."""
    s = instance.sheet
    nature = refs.label("steel_nature", refs.nature_code(instance.nature), default="")
    family = refs.label("psf_family", instance.family)
    phase = refs.label("psf_phase", instance.phase, parent_code=instance.family)
    parts = [family] + ([phase] if phase != family else []) + [
        refs.label("psf_execution", instance.execution, parent_code=instance.family),
        f"{refs.label('psf_ref_type', instance.ref_type)} {refs.label('psf_cut', instance.cut_code, parent_code=instance.ref_type)}",
        f"{nature} {_n(s.thickness_mm)} × {_n(s.width_mm)} × {_n(s.length_mm)} mm"]
    return " — ".join(parts)[:255]


@receiver(pre_save, sender=PSFCode, dispatch_uid="catalog_psf_description")
def fill_psf_description(sender, instance, raw=False, **kwargs):
    """Generate the description from the six segments when left blank."""
    if not raw and not instance.description:
        instance.description = describe_psf(instance)


@receiver(post_save, sender=MaterialRate, dispatch_uid="catalog_rate_supersede")
def supersede_previous_rates(sender, instance, raw=False, **kwargs):
    """A new active rate closes the earlier active rates of the same code (Req. §11.3)."""
    if raw or instance.status != MaterialRate.Status.ACTIVE:
        return
    day_before = instance.effective_from - timedelta(days=1)
    earlier = MaterialRate.objects.filter(
        code=instance.code, status=MaterialRate.Status.ACTIVE, effective_from__lt=instance.effective_from,
    ).exclude(pk=instance.pk)
    for rate in earlier:
        if rate.effective_to is None or rate.effective_to > day_before:
            rate.effective_to = day_before
        rate.status = MaterialRate.Status.SUPERSEDED
        rate.save()


@receiver(post_save, sender=SystemSetting, dispatch_uid="catalog_density_recompute")
def recompute_sheet_masses(sender, instance, raw=False, **kwargs):
    """Steel density is global (rule 18.1.1): refresh stored sheet masses when it changes."""
    if raw or instance.key != "steel_density_kg_m3":
        return
    for sheet in SteelSheet.objects.all():
        sheet.save()  # save() recomputes mass_kg


# ---- Machine rate profiles (FS §7.8, rule 18.1.17) ------------------------------------------
# Fields of a profile that an issued order used: only archiving (is_active) and the default flag may change.
PROFILE_FROZEN_OK = {"is_active", "is_default"}


@receiver(pre_save, sender=MachineRateProfile, dispatch_uid="catalog_profile_guard")
def guard_profile(sender, instance, raw=False, **kwargs):
    if raw or instance._state.adding:
        return
    old = MachineRateProfile.objects.filter(pk=instance.pk).first()
    if old is None or not instance.is_locked():
        return
    changed = [f.name for f in MachineRateProfile._meta.concrete_fields
               if f.name not in PROFILE_FROZEN_OK and getattr(old, f.attname) != getattr(instance, f.attname)]
    if changed:
        raise ValidationError(
            f"A profile used by an issued order cannot be edited ({', '.join(changed)}); archive it instead.")


@receiver(pre_delete, sender=MachineRateProfile, dispatch_uid="catalog_profile_nodelete")
def forbid_profile_delete(sender, instance, **kwargs):
    if instance.is_locked():
        raise ValidationError("A profile used by an issued order cannot be deleted; archive it instead.")


@receiver(post_save, sender=MachineRateProfile, dispatch_uid="catalog_profile_default")
def keep_one_default(sender, instance, raw=False, **kwargs):
    """One default profile per machine: the first active profile becomes it, a new default replaces the old one."""
    if raw:
        return
    others = MachineRateProfile.objects.filter(machine=instance.machine).exclude(pk=instance.pk)
    if instance.is_default:
        others.filter(is_default=True).update(is_default=False)
    elif instance.is_active and not others.filter(is_default=True, is_active=True).exists():
        MachineRateProfile.objects.filter(pk=instance.pk).update(is_default=True)
        instance.is_default = True


# ---- End coatings: only active rates of category coating (rule 18.1.16) --------------------
@receiver(m2m_changed, sender=EndSpec.end_coatings.through, dispatch_uid="catalog_end_coatings_valid")
def validate_end_coatings(sender, instance, action, reverse, pk_set, **kwargs):
    if action != "pre_add" or reverse or not pk_set:
        return
    valid = set(MaterialRate.objects.filter(pk__in=pk_set, category=MaterialRate.Category.COATING,
                                            status=MaterialRate.Status.ACTIVE).values_list("pk", flat=True))
    if valid != set(pk_set):
        raise ValidationError("Only active rates of category coating can be selected as end varnish.")


# ---- Value lists (catalog/references.py) --------------------------------------------------------
@receiver(post_save, sender=ReferenceValue, dispatch_uid="catalog_refvalue_cache_save")
@receiver(post_delete, sender=ReferenceValue, dispatch_uid="catalog_refvalue_cache_delete")
def refresh_reference_cache(sender, **kwargs):
    refs.clear_cache()


@receiver(pre_delete, sender=ReferenceValue, dispatch_uid="catalog_refvalue_nodelete")
def forbid_used_value_delete(sender, instance, **kwargs):
    if instance.is_system:
        raise ValidationError(gettext("Une valeur système (utilisée par le calcul) ne peut pas être supprimée."))
    if instance.usage_count():
        raise ValidationError(gettext("Cette valeur est utilisée : archivez-la au lieu de la supprimer."))


@receiver(pre_save, sender=ReferenceValue, dispatch_uid="catalog_refvalue_system_guard")
def guard_system_value(sender, instance, raw=False, **kwargs):
    """A system value keeps its code and stays active: the calculation reads it by name."""
    if raw or instance._state.adding:
        return
    old = ReferenceValue.objects.filter(pk=instance.pk).first()
    if old and old.is_system:
        if not instance.is_system:
            raise ValidationError(gettext("Le caractère système d'une valeur ne se modifie pas."))
        if old.is_active and not instance.is_active:
            raise ValidationError(gettext("Une valeur système ne peut pas être archivée."))
