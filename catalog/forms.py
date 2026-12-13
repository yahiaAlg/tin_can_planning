from django import forms
from django.core.exceptions import ValidationError

from .models import EndSpec, MachineRateProfile, MachineSpec, MaterialRate, PSFCode, SteelSheet


class SteelSheetForm(forms.ModelForm):
    """After validation, `self.duplicates` lists sheets with the same t × W × L (warning W-DUP-DIM)."""

    class Meta:
        model = SteelSheet
        fields = ("code", "nature", "grade", "thickness_mm", "width_mm", "length_mm", "default_supply",
                  "coil_trim_mm", "coil_scrap_pct", "is_active")

    def clean(self):
        data = super().clean()
        keys = ("thickness_mm", "width_mm", "length_mm")
        if all(data.get(k) for k in keys):
            probe = SteelSheet(**{k: data[k] for k in keys})
            probe.pk = self.instance.pk
            self.duplicates = list(probe.find_duplicates())
        else:
            self.duplicates = []
        return data


def active_coating_rates():
    """Active rows of category coating: the only values an end varnish can be chosen from (rule 18.1.16)."""
    return MaterialRate.objects.filter(category=MaterialRate.Category.COATING,
                                       status=MaterialRate.Status.ACTIVE).order_by("code")


class EndSpecForm(forms.ModelForm):
    class Meta:
        model = EndSpec
        fields = ("reference", "end_type", "diameter_mm", "designation", "blank_diameter_mm", "sheet",
                  "pieces_per_sheet_cal", "layout", "joint_compound_g_per_pc", "source", "end_coatings")
        widgets = {"source": forms.RadioSelect, "end_coatings": forms.CheckboxSelectMultiple}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["sheet"].queryset = SteelSheet.objects.filter(is_active=True)
        self.fields["end_coatings"].queryset = active_coating_rates()
        self.fields["end_coatings"].label_from_instance = \
            lambda r: f"{r.code} — {r.designation} ({r.rate_value:f} g/m²)" if r.rate_value is not None else r.code


class MaterialRateForm(forms.ModelForm):
    """Rates for Methods Engineer / Admin. The price field exists only for roles allowed to enter prices
    (rule 13.3.2); for the others a new version inherits the price of the version it replaces."""

    class Meta:
        model = MaterialRate
        fields = ("code", "category", "designation", "rate_value", "rate_unit", "unit_price", "currency",
                  "effective_from", "effective_to", "status")
        widgets = {"effective_from": forms.DateInput(attrs={"type": "date"}),
                   "effective_to": forms.DateInput(attrs={"type": "date"})}

    def __init__(self, *args, can_price=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.can_price = can_price
        if not can_price:
            del self.fields["unit_price"]

    def save(self, commit=True):
        rate = super().save(commit=False)
        if not self.can_price and rate.pk is None:
            previous = (MaterialRate.objects.filter(code=rate.code, effective_from__lt=rate.effective_from)
                        .order_by("-effective_from").first())
            if previous:
                rate.unit_price, rate.currency = previous.unit_price, previous.currency
        if commit:
            rate.save()
        return rate


class RatePriceForm(forms.Form):
    """Purchasing: a price change is a new version of the rate with its own effective date."""

    unit_price = forms.DecimalField(min_value=0, decimal_places=6, max_digits=18)
    currency = forms.ChoiceField(choices=[("DZD", "DZD"), ("EUR", "EUR"), ("USD", "USD")])
    effective_from = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))

    def __init__(self, *args, rate, **kwargs):
        super().__init__(*args, **kwargs)
        self.rate = rate
        self.fields["currency"].initial = rate.currency
        self.fields["unit_price"].initial = rate.unit_price

    def clean_effective_from(self):
        day = self.cleaned_data["effective_from"]
        latest = MaterialRate.objects.filter(code=self.rate.code).order_by("-effective_from").first()
        if latest and day <= latest.effective_from:
            raise ValidationError(f"The new version must start after {latest.effective_from}.")
        return day

    def save(self):
        r, d = self.rate, self.cleaned_data
        new = MaterialRate(code=r.code, category=r.category, designation=r.designation, rate_value=r.rate_value,
                           rate_unit=r.rate_unit, unit_price=d["unit_price"], currency=d["currency"],
                           effective_from=d["effective_from"])
        new.full_clean()
        new.save()      # the signal supersedes the previous active version
        return new


class PSFCodeForm(forms.ModelForm):
    class Meta:
        model = PSFCode
        fields = ("family", "sheet", "nature", "ref_type", "cut_code", "phase", "execution", "description")

    def clean(self):
        data = super().clean()
        if not self.errors and data.get("sheet"):
            self.instance.family, self.instance.sheet = data["family"], data["sheet"]
            self.instance.nature, self.instance.ref_type = data["nature"], data["ref_type"]
            self.instance.cut_code, self.instance.phase = data["cut_code"], data["phase"]
            self.instance.execution = data["execution"]
            code = self.instance.build_code()
            if PSFCode.objects.filter(code=code).exclude(pk=self.instance.pk).exists():
                raise ValidationError(f"PSF code {code} already exists.")
        return data


class MachineSpecForm(forms.ModelForm):
    class Meta:
        model = MachineSpec
        fields = ("code", "name", "vendor", "role", "limits", "source_document", "source_date")
        widgets = {"source_date": forms.DateInput(attrs={"type": "date"})}

    def clean_limits(self):
        limits = self.cleaned_data["limits"]
        if not isinstance(limits, dict):
            raise ValidationError("Limits must be a JSON object.")
        for key, value in limits.items():
            if isinstance(value, list):
                if len(value) != 2 or not all(isinstance(v, (int, float, str)) for v in value):
                    raise ValidationError(f"{key}: expected [min, max].")
                try:
                    lo, hi = float(value[0]), float(value[1])
                except ValueError:
                    raise ValidationError(f"{key}: min and max must be numbers.")
                if lo > hi:
                    raise ValidationError(f"{key}: min is above max.")
        return limits


class PSFFilterForm(forms.Form):
    q = forms.CharField(required=False)
    family = forms.ChoiceField(required=False, choices=[("", "All")] + PSFCode.Family.choices)
    dimension = forms.CharField(required=False, max_length=2)
    nature = forms.ChoiceField(required=False, choices=[("", "All"), ("1", "Tinplate"), ("2", "ECCS / TFS")])


class MachineRateProfileForm(forms.ModelForm):
    """Speed profile of a machine. A profile used by an issued order can only be archived (rule 18.1.17):
    every other field is then read only."""

    class Meta:
        model = MachineRateProfile
        fields = ("machine", "label", "max_sheets_per_hour", "strokes_per_min", "strokes_per_sheet_mode",
                  "strokes_per_sheet", "line_speed_m_min", "source", "source_date", "is_default", "is_active")
        widgets = {"source_date": forms.DateInput(attrs={"type": "date"}),
                   "strokes_per_sheet_mode": forms.RadioSelect}

    def __init__(self, *args, machine=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.locked = bool(self.instance.pk) and self.instance.is_locked()
        if machine is not None or self.instance.pk:
            self.fields["machine"].queryset = MachineSpec.objects.filter(pk=(machine or self.instance.machine).pk)
            self.fields["machine"].initial = machine or self.instance.machine
            self.fields["machine"].disabled = True
        if self.locked:
            for name, field in self.fields.items():
                if name not in ("is_active", "is_default"):
                    field.disabled = True

    def clean(self):
        data = super().clean()
        if data.get("strokes_per_sheet_mode") == MachineRateProfile.StrokeMode.DERIVED:
            data["strokes_per_sheet"] = None
        if data.get("strokes_per_min") and data.get("strokes_per_sheet_mode") == "fixed" and not data.get("strokes_per_sheet"):
            self.add_error("strokes_per_sheet", "A fixed number of strokes per sheet is required.")
        return data
