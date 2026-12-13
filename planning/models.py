from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from core.common import dec, gt_zero, gte_zero


class PrintSpec(models.Model):
    """Print specification attached to an order (FS §9.3, §13.1). No ink rate, waste
    factor or exclusion width is shipped by default (Req. C-5): all start empty / 0."""

    reference = models.CharField(max_length=50, unique=True)
    customer = models.CharField(max_length=150, blank=True)
    artwork_ref = models.CharField(max_length=100, blank=True)
    ink_count = models.PositiveSmallIntegerField(default=0)
    ink_rate_g_per_m2 = dec(null=True, blank=True)
    has_overprint = models.BooleanField(default=False)
    seam_exclusion_mm = dec(default=Decimal("0"))
    # δc flags: ink and overprint respect the exclusion zone, base coats do not (FS §9.3).
    exclusion_internal = models.BooleanField(default=False)
    exclusion_external = models.BooleanField(default=False)
    exclusion_ink = models.BooleanField(default=True)
    exclusion_overprint = models.BooleanField(default=True)
    waste_internal_pct = dec(default=Decimal("0"))
    waste_external_pct = dec(default=Decimal("0"))
    waste_ink_pct = dec(default=Decimal("0"))
    waste_overprint_pct = dec(default=Decimal("0"))

    class Meta:
        ordering = ["reference"]
        constraints = [
            gte_zero("printspec", "ink_rate_g_per_m2", nullable=True),
            gte_zero("printspec", "seam_exclusion_mm"),
            gte_zero("printspec", "waste_internal_pct"),
            gte_zero("printspec", "waste_external_pct"),
            gte_zero("printspec", "waste_ink_pct"),
            gte_zero("printspec", "waste_overprint_pct"),
        ]

    def __str__(self):
        return self.reference


class ProductionOrder(models.Model):
    """Production order `OF-YYYY-NNNN` (FS §13). Once issued, inputs/results/rate versions
    are frozen (C-4)."""

    class Layout(models.TextChoices):
        STRAIGHT = "straight", "Straight"
        STAGGERED = "staggered", "Staggered"

    class RoundingMode(models.TextChoices):
        CALIBRATION = "calibration", "Calibration (nearest)"
        PURCHASING = "purchasing", "Purchasing (round up)"

    class SupplyForm(models.TextChoices):
        COIL = "coil", "Coil"
        BUNDLE = "bundle", "Sheet bundles"

    class EndSource(models.TextChoices):
        BOUGHT = "bought", "Bought"
        STAMPED = "stamped", "Stamped"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        CALCULATED = "calculated", "Calculated"
        PENDING_APPROVAL = "pending_approval", "Pending approval"
        ISSUED = "issued", "Issued"
        CLOSED = "closed", "Closed"
        CANCELLED = "cancelled", "Cancelled"

    # FS §19 — allowed next statuses.
    ALLOWED_TRANSITIONS = {
        Status.DRAFT: {Status.CALCULATED, Status.CANCELLED},
        Status.CALCULATED: {Status.PENDING_APPROVAL, Status.ISSUED, Status.CANCELLED},
        Status.PENDING_APPROVAL: {Status.ISSUED, Status.DRAFT},
        Status.ISSUED: {Status.CLOSED, Status.CANCELLED},
        Status.CLOSED: set(),
        Status.CANCELLED: set(),
    }

    reference = models.CharField(max_length=20, unique=True, blank=True, editable=False)
    can_format = models.ForeignKey("formats.CanFormat", on_delete=models.PROTECT, related_name="orders")
    format_version = models.PositiveIntegerField(editable=False)
    quantity = models.PositiveIntegerField(help_text="Target can quantity Q")
    scrap_tolerance_pct = dec(default=Decimal("0"))
    nesting_layout = models.CharField(max_length=10, choices=Layout.choices, default=Layout.STRAIGHT)
    rounding_mode = models.CharField(max_length=12, choices=RoundingMode.choices,
                                     default=RoundingMode.CALIBRATION)
    # Selections that override the library defaults (FS §13.1); "" / null = use the default of the sheet / end /
    # routing. The values actually used are frozen in `frozen_inputs` at calculation.
    supply_form = models.CharField(max_length=6, choices=SupplyForm.choices, blank=True)
    coil_trim_mm = dec(null=True, blank=True, help_text="Override of the sheet's width margin to be cut, mm")
    bottom_end_source = models.CharField(max_length=8, choices=EndSource.choices, blank=True)
    top_lid_source = models.CharField(max_length=8, choices=EndSource.choices, blank=True)
    rate_profiles = models.JSONField(default=dict, blank=True,
                                     help_text="Machine code -> MachineRateProfile id (overrides the routing default)")
    print_spec = models.ForeignKey(PrintSpec, null=True, blank=True, on_delete=models.PROTECT,
                                   related_name="orders")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    frozen_inputs = models.JSONField(default=dict, blank=True)
    frozen_results = models.JSONField(default=dict, blank=True)
    rate_versions = models.JSONField(default=dict, blank=True)
    actuals = models.JSONField(default=dict, blank=True, help_text="Actual consumption entered at closure")
    cancel_reason = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                   on_delete=models.SET_NULL, related_name="orders")
    created_at = models.DateTimeField(auto_now_add=True)
    issued_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [
            gt_zero("productionorder", "quantity"),
            gte_zero("productionorder", "scrap_tolerance_pct"),
            gte_zero("productionorder", "coil_trim_mm", nullable=True),
        ]

    def __str__(self):
        return self.reference or f"Draft order #{self.pk}"

    @property
    def is_frozen(self):
        return self.issued_at is not None

    def can_transition_to(self, new_status):
        return new_status in self.ALLOWED_TRANSITIONS.get(self.status, set())

    def clean(self):
        super().clean()
        if self._state.adding and self.can_format_id and not self.can_format.is_usable_for_orders:
            raise ValidationError({"can_format": "Only released formats can be used in a new order."})
        if self.status == self.Status.CANCELLED and self.is_frozen and not self.cancel_reason.strip():
            raise ValidationError({"cancel_reason": "Cancelling an issued order requires a reason."})
        self.validate_rate_profiles()

    def validate_rate_profiles(self):
        """Selections only: every entry must be an active profile of the machine it is filed under (rule 18.1.17)."""
        from catalog.models import MachineRateProfile
        if not isinstance(self.rate_profiles, dict):
            raise ValidationError({"rate_profiles": "Profiles must be a {machine: profile id} mapping."})
        for code, pid in self.rate_profiles.items():
            ok = MachineRateProfile.objects.filter(pk=pid, machine__code=code, is_active=True).exists() \
                if str(pid).isdigit() else False
            if not ok:
                raise ValidationError({"rate_profiles": f"{code}: not an active profile of this machine."})

    def save(self, *args, **kwargs):
        if self._state.adding and self.can_format_id:
            self.format_version = self.can_format.version
        super().save(*args, **kwargs)


class BOMLine(models.Model):
    """One *Mise au Mille* line: theoretical + loss = total (FS §14.2)."""

    class Unit(models.TextChoices):
        KG = "kg", "kg"
        L = "l", "L"
        M = "m", "m"
        PCS = "pcs", "pcs"
        SHEETS = "sheets", "sheets"
        H = "h", "h"

    production_order = models.ForeignKey(ProductionOrder, on_delete=models.CASCADE, related_name="bom_lines")
    line_no = models.PositiveIntegerField()
    code = models.CharField(max_length=60)
    designation = models.CharField(max_length=200)
    level = models.PositiveSmallIntegerField(help_text="Product-tree level 1-6")
    theoretical_qty = dec()
    loss_qty = dec(default=Decimal("0"))
    total_qty = dec()
    unit = models.CharField(max_length=6, choices=Unit.choices)
    unit_price = dec(null=True, blank=True)
    amount = dec(null=True, blank=True)
    formula_id = models.CharField(max_length=50, blank=True)
    trail = models.JSONField(default=dict, blank=True, help_text="Inputs and rate version used")

    class Meta:
        ordering = ["production_order", "line_no"]
        constraints = [
            models.UniqueConstraint(fields=["production_order", "line_no"], name="bomline_order_lineno_uniq"),
            models.CheckConstraint(condition=models.Q(level__gte=1, level__lte=6), name="bomline_level_1_6"),
        ]

    def __str__(self):
        return f"{self.production_order} #{self.line_no} {self.code}"


class LossBreakdown(models.Model):
    """Steel loss split per part. Areas are mm² per sheet; masses are kg for the whole order."""

    class Part(models.TextChoices):
        BODY = "body", "Body"
        BOTTOM_END = "bottom_end", "Bottom end"
        TOP_LID = "top_lid", "Top lid"

    class Flag(models.TextChoices):
        OK = "ok", "OK"
        ERROR = "error", "Error (N_geo < N_cal)"
        OPPORTUNITY = "opportunity", "Opportunity (N_geo > N_cal)"

    production_order = models.ForeignKey(ProductionOrder, on_delete=models.CASCADE, related_name="loss_breakdowns")
    part = models.CharField(max_length=12, choices=Part.choices)
    sheet_area_mm2 = dec()
    net_mm2 = dec(default=Decimal("0"))
    seam_mm2 = dec(default=Decimal("0"))
    skeleton_mm2 = dec(default=Decimal("0"))
    margin_mm2 = dec(default=Decimal("0"))
    trim_mm2 = dec(default=Decimal("0"))
    coil_kg = dec(default=Decimal("0"))        # coil edge trim, head and tail, on top of the sheet masses
    net_kg = dec(default=Decimal("0"))
    seam_kg = dec(default=Decimal("0"))
    skeleton_kg = dec(default=Decimal("0"))
    margin_kg = dec(default=Decimal("0"))
    trim_kg = dec(default=Decimal("0"))
    pieces_per_sheet = models.PositiveIntegerField()
    n_geo = models.PositiveIntegerField()
    n_cal = models.PositiveIntegerField(null=True, blank=True)
    calibration_flag = models.CharField(max_length=12, choices=Flag.choices, default=Flag.OK)

    class Meta:
        ordering = ["production_order", "part"]
        constraints = [
            models.UniqueConstraint(fields=["production_order", "part"], name="lossbreakdown_order_part_uniq"),
        ]

    def __str__(self):
        return f"{self.production_order} / {self.part}"


class OrderApproval(models.Model):
    class Decision(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    production_order = models.ForeignKey(ProductionOrder, on_delete=models.CASCADE, related_name="approvals")
    requested_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                     on_delete=models.SET_NULL, related_name="approval_requests")
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                    on_delete=models.SET_NULL, related_name="approval_decisions")
    decision = models.CharField(max_length=10, choices=Decision.choices, default=Decision.PENDING)
    comment = models.TextField(blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["production_order", "id"]

    def __str__(self):
        return f"{self.production_order}: {self.decision}"


class LineCheck(models.Model):
    """Machine-limit check result of an order (FS §7.8). `value`, `limit_min`, `limit_max`
    are JSON so one check can carry several dimensions (width, length, thickness)."""

    class CheckCode(models.TextChoices):
        LIM1 = "LIM-1", "Coil width and sheet length inside HL-1200BS3 ranges"
        LIM2 = "LIM-2", "Sheet inside MetalStar 4 ranges"
        LIM3 = "LIM-3", "Sheet inside SGS.120 ranges"
        LIM4 = "LIM-4", "Diameter, height and strips inside SGS.120 ranges"
        LIM5 = "LIM-5", "Slowest machine versus press rate"

    class Result(models.TextChoices):
        OK = "ok", "OK"
        WARNING = "warning", "Warning"
        INFO = "info", "Info"

    production_order = models.ForeignKey(ProductionOrder, on_delete=models.CASCADE, related_name="line_checks")
    machine = models.ForeignKey("catalog.MachineSpec", on_delete=models.PROTECT, related_name="line_checks")
    check_code = models.CharField(max_length=5, choices=CheckCode.choices)
    value = models.JSONField(null=True, blank=True)
    limit_min = models.JSONField(null=True, blank=True)
    limit_max = models.JSONField(null=True, blank=True)
    result = models.CharField(max_length=8, choices=Result.choices)
    supplier_confirmation = models.TextField(null=True, blank=True)
    hours = dec(null=True, blank=True)
    # The profile the hours were computed with; PROTECT keeps a profile used by an issued order undeletable.
    rate_profile = models.ForeignKey("catalog.MachineRateProfile", null=True, blank=True,
                                     on_delete=models.PROTECT, related_name="line_checks")

    class Meta:
        ordering = ["production_order", "machine", "check_code"]

    def __str__(self):
        return f"{self.production_order} {self.machine.code} {self.check_code}: {self.result}"
