from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.db.models import Q

from core.common import DEFAULT_STEEL_DENSITY, Currency, dec, gt_zero, gte_zero
from core.models import SystemSetting

CODE_01_20 = RegexValidator(r"^(0[1-9]|1\d|20)$", "Dimension code must be 01 to 20.")
TWO_DIGITS = RegexValidator(r"^\d{2}$", "Two digits required.")


class SteelSheet(models.Model):
    """Steel sheet library = PSF dimension codes 01-20 (FS §4.3)."""

    class Nature(models.TextChoices):
        TINPLATE = "tinplate", "Tinplate EN 10202"
        ECCS = "eccs", "ECCS / TFS EN 10202"

    class Supply(models.TextChoices):
        COIL = "coil", "Coil (cut in-house)"
        BUNDLE = "bundle", "Sheet bundles (fardeaux)"

    code = models.CharField(max_length=2, unique=True, validators=[CODE_01_20])
    nature = models.CharField(max_length=10, choices=Nature.choices)
    grade = models.CharField(max_length=20, blank=True, help_text="e.g. TH550, TH580, TH435-CA")
    thickness_mm = dec()
    width_mm = dec()
    length_mm = dec()
    mass_kg = dec(editable=False, default=Decimal("0"))
    # Steel supply (FS §7.2): coil is cut in-house at phase 1, bundles (fardeaux) skip it.
    default_supply = models.CharField(max_length=6, choices=Supply.choices, default=Supply.COIL)
    coil_scrap_pct = dec(null=True, blank=True, help_text="Head, tail and defects of the coil, % (empty = none)")
    coil_trim_mm = dec(default=Decimal("0"), help_text="Width margin to be cut from the coil, both edges, mm "
                       "(coil width = sheet width + margin; the sheet length is the length fed per stroke)")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(
                fields=["thickness_mm", "width_mm", "length_mm", "nature"],
                name="steelsheet_dimensions_nature_uniq",
            ),
            gte_zero("steelsheet", "coil_trim_mm"),
            models.CheckConstraint(
                condition=Q(coil_scrap_pct__isnull=True) | (Q(coil_scrap_pct__gte=0) & Q(coil_scrap_pct__lt=100)),
                name="steelsheet_coil_scrap_range"),
            gt_zero("steelsheet", "thickness_mm"),
            gt_zero("steelsheet", "width_mm"),
            gt_zero("steelsheet", "length_mm"),
        ]

    def __str__(self):
        n = lambda v: f"{Decimal(v).normalize():f}"
        return f"{self.code} — {n(self.thickness_mm)} × {n(self.width_mm)} × {n(self.length_mm)}"

    def compute_mass(self, density=None):
        """m = t·W·L·ρ / 10^9 kg (FS §8.2)."""
        if density is None:
            density = SystemSetting.get_decimal("steel_density_kg_m3", DEFAULT_STEEL_DENSITY)
        mass = self.thickness_mm * self.width_mm * self.length_mm * density / Decimal("1000000000")
        return mass.quantize(Decimal("0.000001"))

    @property
    def coil_width_mm(self):
        """W_coil = W + m_w (FS §7.2)."""
        return self.width_mm + (self.coil_trim_mm or Decimal("0"))

    def find_duplicates(self):
        """Other sheets with the same t × W × L (any nature) -> warning W-DUP-DIM."""
        return SteelSheet.objects.filter(
            thickness_mm=self.thickness_mm, width_mm=self.width_mm, length_mm=self.length_mm,
        ).exclude(pk=self.pk)

    def save(self, *args, **kwargs):
        self.mass_kg = self.compute_mass()
        super().save(*args, **kwargs)


class EndSpec(models.Model):
    """Bottom end / top lid / DRD blank (FS §11)."""

    class EndType(models.TextChoices):
        NEO = "neo", "NEO"
        EOE = "eoe", "EOE"
        END = "end", "END"
        DRD = "drd", "DRD"

    class Layout(models.TextChoices):
        STRAIGHT = "straight", "Straight"
        STAGGERED = "staggered", "Staggered (hexagonal)"

    class Source(models.TextChoices):
        BOUGHT = "bought", "Bought (finished)"
        STAMPED = "stamped", "Stamped in the plant"

    reference = models.CharField(max_length=60, unique=True)
    end_type = models.CharField(max_length=5, choices=EndType.choices)
    diameter_mm = dec()
    designation = models.CharField(max_length=20, blank=True, help_text="e.g. 401, 211, 202, 300")
    blank_diameter_mm = dec(null=True, blank=True)
    sheet = models.ForeignKey(SteelSheet, on_delete=models.PROTECT, related_name="end_specs")
    pieces_per_sheet_cal = models.PositiveIntegerField(null=True, blank=True)
    layout = models.CharField(max_length=10, choices=Layout.choices, default=Layout.STRAIGHT)
    joint_compound_g_per_pc = dec(default=Decimal("0"))
    # FS §11.4: bought (finished, default) or stamped in the plant; stamped end sheets are varnished
    # on the MetalStar 4 with coating rates *selected* from the rate library (never typed).
    source = models.CharField(max_length=8, choices=Source.choices, default=Source.BOUGHT)
    end_coatings = models.ManyToManyField("MaterialRate", blank=True, related_name="varnished_ends",
                                          limit_choices_to={"category": "coating", "status": "active"})

    class Meta:
        ordering = ["reference"]
        constraints = [
            gt_zero("endspec", "diameter_mm"),
            gt_zero("endspec", "blank_diameter_mm", nullable=True),
            gt_zero("endspec", "pieces_per_sheet_cal", nullable=True),
            gte_zero("endspec", "joint_compound_g_per_pc"),
        ]

    def __str__(self):
        return self.reference


class MaterialRate(models.Model):
    """Versioned rate / price library (FS §6). A new version = new row with a new
    `effective_from`; the former row becomes *superseded*. `unit_price` is expressed per
    BOM unit of the item (kg, L, m, pcs, sheets). No default price, ink rate or waste
    factor is ever created by the system (Req. C-5)."""

    class Category(models.TextChoices):
        COATING = "coating", "Coating"
        INK = "ink", "Ink"
        CONSUMABLE = "consumable", "Consumable"
        COMPOUND = "compound", "Joint compound"
        PACKAGING = "packaging", "Packaging"
        STEEL = "steel", "Steel"
        SCRAP = "scrap", "Scrap"

    class RateUnit(models.TextChoices):
        G_PER_M2 = "g_per_m2", "g/m²"
        G_PER_PC = "g_per_pc", "g/pc"
        G_PER_CAN = "g_per_can", "g/can"
        L_PER_CAN = "l_per_can", "L/can"
        PER_PALLET = "per_pallet", "per pallet"
        G_PER_PALLET = "g_per_pallet", "g/pallet"
        M_PER_PALLET = "m_per_pallet", "m/pallet"
        KG_PER_M3 = "kg_per_m3", "kg/m³"

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        SUPERSEDED = "superseded", "Superseded"

    code = models.CharField(max_length=40)
    category = models.CharField(max_length=12, choices=Category.choices)
    designation = models.CharField(max_length=150)
    rate_value = dec(null=True, blank=True)
    rate_unit = models.CharField(max_length=15, choices=RateUnit.choices)
    unit_price = dec(null=True, blank=True)
    currency = models.CharField(max_length=3, choices=Currency.choices, default=Currency.DZD)
    effective_from = models.DateField()
    effective_to = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ACTIVE)

    class Meta:
        ordering = ["category", "code", "-effective_from"]
        constraints = [
            models.UniqueConstraint(fields=["code", "effective_from"], name="materialrate_code_effective_uniq"),
            gte_zero("materialrate", "rate_value", nullable=True),
            gte_zero("materialrate", "unit_price", nullable=True),
            models.CheckConstraint(
                condition=Q(effective_to__isnull=True) | Q(effective_to__gte=models.F("effective_from")),
                name="materialrate_effective_range_valid",
            ),
        ]

    def __str__(self):
        return f"{self.code} (from {self.effective_from})"

    def clean(self):
        super().clean()
        if self.status != self.Status.ACTIVE or not self.effective_from:
            return
        # Two active rates of the same code must not overlap (FS §18.2.2, Req. §13.3.1).
        # An earlier open rate is not a conflict: the post_save signal supersedes it.
        others = MaterialRate.objects.filter(code=self.code, status=self.Status.ACTIVE).exclude(pk=self.pk)
        later = others.filter(effective_from__gte=self.effective_from)
        if self.effective_to:
            later = later.filter(effective_from__lte=self.effective_to)
        conflict = later.exists()
        if not conflict and self.effective_to:
            conflict = others.filter(effective_from__lt=self.effective_from).filter(
                Q(effective_to__isnull=True) | Q(effective_to__gt=self.effective_to)).exists()
        if conflict:
            raise ValidationError("Another active rate with the same code overlaps this period.")


# PSF structure (FS §4.4, §4.5): allowed phases / executions per family.
PSF_RULES = {
    "D": {"phase": {"1"}, "execution": {"1", "2"}},
    "V": {"phase": {"1", "2", "3"}, "execution": {"1", "2", "3"}},
    "I": {"phase": {"1", "2"}, "execution": {"1", "2"}},
}
PSF_CUT_RANGES = {"1": range(1, 11), "2": range(20, 50)}  # flans 01-10; discs: DRD 20-29, END 30-39, EOE 40-49


class PSFCode(models.Model):
    """Semi-finished product code: {family}{dim 2}{nature}{ref_type}{cut 2}{phase}{execution}."""

    class Family(models.TextChoices):
        CUTTING = "D", "Découpe (cutting)"
        VARNISHING = "V", "Vernissage (varnishing)"
        PRINTING = "I", "Impression (printing)"

    class RefType(models.TextChoices):
        FLAN = "1", "Flan"
        DISC = "2", "Disc"

    family = models.CharField(max_length=1, choices=Family.choices)
    sheet = models.ForeignKey(SteelSheet, on_delete=models.PROTECT, related_name="psf_codes")
    nature = models.CharField(max_length=1, choices=[("1", "Tinplate"), ("2", "ECCS / TFS")])
    ref_type = models.CharField(max_length=1, choices=RefType.choices)
    cut_code = models.CharField(max_length=2, validators=[TWO_DIGITS])
    phase = models.CharField(max_length=1)
    execution = models.CharField(max_length=1)
    code = models.CharField(max_length=9, unique=True, editable=False)
    description = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["code"]

    def __str__(self):
        return self.code

    def build_code(self):
        return f"{self.family}{self.sheet.code}{self.nature}{self.ref_type}{self.cut_code}{self.phase}{self.execution}"

    def clean(self):
        super().clean()
        rules = PSF_RULES.get(self.family)
        if rules:
            if self.phase not in rules["phase"]:
                raise ValidationError({"phase": f"Invalid phase for family {self.family}."})
            if self.execution not in rules["execution"]:
                raise ValidationError({"execution": f"Invalid execution for family {self.family}."})
        if self.cut_code.isdigit() and self.ref_type in PSF_CUT_RANGES:
            if int(self.cut_code) not in PSF_CUT_RANGES[self.ref_type]:
                raise ValidationError({"cut_code": "Cut code outside the range of this reference type "
                                                   "(flans 01–10; discs 20–49: DRD 20–29, END 30–39, EOE 40–49)."})
        if self.sheet_id and self.sheet.nature != {"1": "tinplate", "2": "eccs"}.get(self.nature):
            raise ValidationError({"nature": "Nature does not match the sheet's nature."})

    def save(self, *args, **kwargs):
        self.code = self.build_code()
        super().save(*args, **kwargs)


class MachineSpec(models.Model):
    """Machine limit library: HL1200 (coil cutting), MS4 (MetalStar 4), SGS120 (flan cutting) — FS §7.8.
    Speeds live in the machine's rate profiles (`MachineRateProfile`), never on the machine."""

    class Role(models.TextChoices):
        COIL_CUT = "coil_cut", "Coil cutting"
        PRINT_LINE = "print_line", "Coating and printing line"
        FLAN_CUT = "flan_cut", "Flan cutting"

    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=150)
    vendor = models.CharField(max_length=100, blank=True)
    role = models.CharField(max_length=12, choices=Role.choices)
    limits = models.JSONField(default=dict, help_text="sheet width/length/thickness min-max, diameter, "
                              "blank height, strips, print area, gripper margin, print start, coil / bundle")
    source_document = models.CharField(max_length=255, blank=True)
    source_date = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["code"]

    def __str__(self):
        return f"{self.code} — {self.name}"

    @property
    def default_profile(self):
        """The active profile flagged as default (kept in sync by the catalog signals)."""
        return self.profiles.filter(is_default=True, is_active=True).first()


class MachineRateProfile(models.Model):
    """Selectable speed profile of a machine (FS §7.8, Req. §10.2). The rate in sheets/min is the slowest
    of the limits the profile defines: r = min(S_max/60, k/n_str, 1000·v/L). A profile used by an issued
    order is never edited or deleted, only archived."""

    class StrokeMode(models.TextChoices):
        DERIVED = "derived", "Derived (flan columns per sheet)"
        FIXED = "fixed", "Fixed number"

    class Source(models.TextChoices):
        CATALOGUE = "catalogue", "Catalogue"
        SUPPLIER = "supplier", "Supplier"
        MEASURED = "measured", "Measured"

    machine = models.ForeignKey(MachineSpec, on_delete=models.PROTECT, related_name="profiles")
    label = models.CharField(max_length=80)
    max_sheets_per_hour = dec(null=True, blank=True)
    strokes_per_min = dec(null=True, blank=True)
    strokes_per_sheet_mode = models.CharField(max_length=8, choices=StrokeMode.choices, default=StrokeMode.DERIVED)
    strokes_per_sheet = models.PositiveSmallIntegerField(null=True, blank=True)
    line_speed_m_min = dec(null=True, blank=True)
    source = models.CharField(max_length=10, choices=Source.choices, default=Source.MEASURED)
    source_date = models.DateField(null=True, blank=True)
    is_default = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["machine__code", "-is_default", "label"]
        constraints = [
            models.UniqueConstraint(fields=["machine", "label"], name="machineprofile_machine_label_uniq"),
            gt_zero("machinerateprofile", "max_sheets_per_hour", nullable=True),
            gt_zero("machinerateprofile", "strokes_per_min", nullable=True),
            gt_zero("machinerateprofile", "line_speed_m_min", nullable=True),
            gt_zero("machinerateprofile", "strokes_per_sheet", nullable=True),
        ]

    def __str__(self):
        return f"{self.machine.code} — {self.label}"

    def clean(self):
        super().clean()
        if self.max_sheets_per_hour is None and self.strokes_per_min is None and self.line_speed_m_min is None:
            raise ValidationError("Define at least one limit: sheets per hour, strokes per minute or line speed.")
        if self.strokes_per_min is not None and self.strokes_per_sheet_mode == self.StrokeMode.FIXED \
                and not self.strokes_per_sheet:
            raise ValidationError({"strokes_per_sheet": "A fixed number of strokes per sheet is required."})
        if self.is_default and not self.is_active:
            raise ValidationError({"is_active": "The default profile of a machine cannot be archived."})

    def is_locked(self):
        """True when an issued order used this profile (it can then only be archived)."""
        from planning.models import LineCheck  # lazy: planning depends on catalog
        return LineCheck.objects.filter(rate_profile=self, production_order__issued_at__isnull=False).exists()

    def rate_per_min(self, n_cols, length_mm):
        """Sheets/min for this profile, or None when no limit is defined (see planning.engine.lines)."""
        from planning.engine.lines import profile_rate
        from planning.services import profile_in
        return profile_rate(profile_in(self), n_cols, length_mm)
