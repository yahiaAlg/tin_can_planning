from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from core.common import dec, gt_zero, gte_zero

# Fixed production routing (FS §7.1, rule 18.1.11): seq -> stage. With the `bundle` supply form step 1 is skipped
# by the engine; the stored routing always keeps the seven steps.
ROUTING_ORDER = {1: "coil_cut", 2: "coat", 3: "print", 4: "flan_cut", 5: "weld", 6: "powder", 7: "seam"}


class CanFormat(models.Model):
    """Technical identity of a can (FS §5). Editing a *released* format creates a new
    row with `version + 1` and `previous_version` pointing to the former one."""

    class ConsumableMode(models.TextChoices):
        MANUAL = "manual", "Manual"
        ESTIMATED = "estimated", "Estimated (±10 %)"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        RELEASED = "released", "Released"
        ARCHIVED = "archived", "Archived"

    code = models.CharField(max_length=50, help_text="e.g. 1/2H OF, 4/4 ON, 1/6 OF, Thon 65 g OF")
    designation = models.CharField(max_length=150, blank=True)
    diameter_mm = dec()
    height_mm = dec()
    sheet = models.ForeignKey("catalog.SteelSheet", on_delete=models.PROTECT, related_name="can_formats")
    seam_overlap_mm = dec(default=Decimal("10"))
    web_mm = dec(default=Decimal("0"))
    calibrated_flans_per_sheet = models.PositiveIntegerField(null=True, blank=True)
    cans_per_pallet = models.PositiveIntegerField()
    pads_per_pallet = models.PositiveIntegerField()
    bottom_end = models.ForeignKey("catalog.EndSpec", on_delete=models.PROTECT, related_name="as_bottom_of")
    top_lid = models.ForeignKey("catalog.EndSpec", on_delete=models.PROTECT, related_name="as_lid_of")
    consumable_mode = models.CharField(max_length=10, choices=ConsumableMode.choices,
                                       default=ConsumableMode.MANUAL)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    version = models.PositiveIntegerField(default=1)
    previous_version = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT,
                                         related_name="next_versions")
    # Written confirmation of the geometric yield, alternative to a calibrated yield (FS §18.1.6).
    yield_confirmation = models.TextField(blank=True)
    yield_confirmed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                           on_delete=models.SET_NULL, related_name="+")
    yield_confirmed_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                   on_delete=models.SET_NULL, related_name="created_formats")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["code", "-version"]
        constraints = [
            # `code` is unique per version: a new version re-uses the code of its predecessor.
            models.UniqueConstraint(fields=["code", "version"], name="canformat_code_version_uniq"),
            gt_zero("canformat", "diameter_mm"),
            gt_zero("canformat", "height_mm"),
            gte_zero("canformat", "seam_overlap_mm"),
            gte_zero("canformat", "web_mm"),
            gt_zero("canformat", "cans_per_pallet"),
            gt_zero("canformat", "pads_per_pallet"),
            gt_zero("canformat", "calibrated_flans_per_sheet", nullable=True),
        ]

    def __str__(self):
        return f"{self.code} v{self.version}"

    @property
    def is_usable_for_orders(self):
        return self.status == self.Status.RELEASED

    def clean(self):
        super().clean()
        if self.previous_version_id and self.previous_version.code != self.code:
            raise ValidationError({"previous_version": "A previous version must share the same code."})


class FormatConsumable(models.Model):
    """Per-can rate of nitrogen / seam varnish / powder / copper wire (FS §10.2)."""

    class Source(models.TextChoices):
        MEASURED = "measured", "Measured"
        ESTIMATED = "estimated", "Estimated (±10 %)"

    can_format = models.ForeignKey(CanFormat, on_delete=models.CASCADE, related_name="consumables")
    material = models.ForeignKey("catalog.MaterialRate", on_delete=models.PROTECT, related_name="format_consumables",
                                 limit_choices_to={"category": "consumable"})
    rate_per_can = dec()
    source = models.CharField(max_length=10, choices=Source.choices, default=Source.MEASURED)
    model_error_pct = dec(null=True, blank=True)

    class Meta:
        ordering = ["can_format", "material__code"]
        constraints = [
            models.UniqueConstraint(fields=["can_format", "material"], name="formatconsumable_format_material_uniq"),
            gte_zero("formatconsumable", "rate_per_can"),
        ]

    def __str__(self):
        return f"{self.can_format} / {self.material.code}: {self.rate_per_can}"


class CalibrationRecord(models.Model):
    """Printed Mise au Mille values of a format and the result of the last check (Req. §11.4)."""

    class Result(models.TextChoices):
        PASS = "pass", "Pass"
        FAIL = "fail", "Fail"

    can_format = models.OneToOneField(CanFormat, on_delete=models.CASCADE, related_name="calibration")
    reference_quantity = models.PositiveIntegerField(default=1_000_000)
    expected = models.JSONField(default=dict, help_text="printed values per item")
    tolerance = models.JSONField(default=dict, help_text="tolerance per item (e.g. strapping ±1 m)")
    differences = models.JSONField(default=dict, blank=True, help_text="per-item difference table of the last run")
    last_run_at = models.DateTimeField(null=True, blank=True)
    result = models.CharField(max_length=4, choices=Result.choices, blank=True)

    class Meta:
        constraints = [gt_zero("calibrationrecord", "reference_quantity")]

    def __str__(self):
        return f"Calibration {self.can_format} ({self.result or 'not run'})"


class RoutingStep(models.Model):
    """Fixed seven-step routing of a format: coil cut, coat, print, flan cut, weld, powder, seam (FS §7.1).
    `rate_profile` is the default speed profile of the machine of this step (FS §7.8)."""

    class Stage(models.TextChoices):
        COIL_CUT = "coil_cut", "Coil cutting (Découpe de bobine)"
        COAT = "coat", "Base coating (Vernissage)"
        PRINT = "print", "Printing (Impression)"
        FLAN_CUT = "flan_cut", "Flan cutting (Découpe des flans)"
        WELD = "weld", "Rolling and welding"
        POWDER = "powder", "Seam powder"
        SEAM = "seam", "End folding and seaming"

    can_format = models.ForeignKey(CanFormat, on_delete=models.CASCADE, related_name="routing")
    seq = models.PositiveSmallIntegerField()
    stage = models.CharField(max_length=10, choices=Stage.choices)
    machine = models.ForeignKey("catalog.MachineSpec", null=True, blank=True, on_delete=models.PROTECT,
                                related_name="routing_steps")
    rate_profile = models.ForeignKey("catalog.MachineRateProfile", null=True, blank=True,
                                     on_delete=models.PROTECT, related_name="routing_steps")

    class Meta:
        ordering = ["can_format", "seq"]
        constraints = [
            models.UniqueConstraint(fields=["can_format", "seq"], name="routingstep_format_seq_uniq"),
            models.UniqueConstraint(fields=["can_format", "stage"], name="routingstep_format_stage_uniq"),
            models.CheckConstraint(
                condition=Q(*[Q(seq=s, stage=st) for s, st in ROUTING_ORDER.items()], _connector=Q.OR),
                name="routingstep_fixed_order",
            ),
        ]

    def __str__(self):
        return f"{self.can_format} #{self.seq} {self.stage}"

    def clean(self):
        super().clean()
        if ROUTING_ORDER.get(self.seq) != self.stage:
            raise ValidationError(
                "W-ORDER-SEQ: routing must be coil cut, coat, print, flan cut, weld, powder, seam; "
                "coating or printing cannot precede the coil cut, nor the flan cut precede printing.",
                code="W-ORDER-SEQ",
            )
        if self.rate_profile_id:
            if self.machine_id is None or self.rate_profile.machine_id != self.machine_id:
                raise ValidationError({"rate_profile": "The profile must belong to the machine of this step."})


class SupplierConfirmation(models.Model):
    """Supplier confirmation per machine and format; clears the machine-limit warning on
    later calculations (Req. rule 13.1.13, screen 12.15)."""

    can_format = models.ForeignKey(CanFormat, on_delete=models.CASCADE, related_name="supplier_confirmations")
    machine = models.ForeignKey("catalog.MachineSpec", on_delete=models.PROTECT, related_name="supplier_confirmations")
    text = models.TextField()
    reference = models.CharField(max_length=100, blank=True)
    confirmed_on = models.DateField()
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                    on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-confirmed_on"]
        constraints = [
            models.UniqueConstraint(fields=["can_format", "machine"], name="supplierconfirmation_format_machine_uniq"),
        ]

    def __str__(self):
        return f"{self.can_format} / {self.machine.code} ({self.confirmed_on})"
