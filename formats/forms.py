from django.utils.translation import gettext, gettext_lazy, ngettext
from django import forms
from django.core.exceptions import ValidationError
from django.forms import inlineformset_factory

from django.urls import reverse

from catalog.forms import style_sheet_field
from catalog.models import EndSpec, MachineRateProfile, MachineSpec, MaterialRate, SteelSheet

from .models import CalibrationRecord, CanFormat, FormatConsumable, RoutingStep, SupplierConfirmation


def latest_consumable_rates():
    """Most recent version of every consumable rate item."""
    latest = {}
    for r in MaterialRate.objects.filter(category="consumable").order_by("effective_from"):
        latest[r.code] = r.pk
    return MaterialRate.objects.filter(pk__in=latest.values()).order_by("code")


class CanFormatForm(forms.ModelForm):
    """Format builder form (draft formats only; a released format gets a new version instead)."""

    class Meta:
        model = CanFormat
        fields = ("code", "designation", "diameter_mm", "height_mm", "sheet", "seam_overlap_mm", "web_mm",
                  "calibrated_flans_per_sheet", "cans_per_pallet", "pads_per_pallet",
                  "bottom_end", "top_lid", "consumable_mode")

    # The thickness is a property of the sheet: shown read-only right under the sheet select and refreshed on change.
    sheet_thickness = forms.CharField(
        label=gettext_lazy("Épaisseur (mm)"), required=False,
        widget=forms.TextInput(attrs={"readonly": True, "class": "computed", "data-sheet-thickness": "1"}),
        help_text=gettext_lazy("Fixée par la feuille choisie ; elle se modifie dans Feuilles d'acier."))
    field_order = ["code", "designation", "diameter_mm", "height_mm", "sheet", "sheet_thickness", "seam_overlap_mm",
                   "web_mm", "calibrated_flans_per_sheet", "cans_per_pallet", "pads_per_pallet", "bottom_end",
                   "top_lid", "consumable_mode"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["sheet"].queryset = SteelSheet.objects.filter(is_active=True)
        style_sheet_field(self.fields["sheet"])
        self.fields["sheet"].widget.attrs["data-manage-url"] = reverse("catalog:sheet_list")
        self.fields["bottom_end"].queryset = self.fields["top_lid"].queryset = EndSpec.objects.all()
        for name in ("bottom_end", "top_lid"):
            self.fields[name].widget.attrs["data-manage-url"] = reverse("catalog:end_list")
        sheet = self.instance.sheet if self.instance.pk and self.instance.sheet_id else None
        if sheet:
            self.fields["sheet_thickness"].initial = f"{sheet.thickness_mm.normalize():f}"

    def clean_code(self):
        code = self.cleaned_data["code"].strip()
        clash = CanFormat.objects.filter(code=code)
        if self.instance.pk:   # a draft new version shares the code of its predecessor
            clash = clash.exclude(code=self.instance.code) if self.instance.previous_version_id else clash.exclude(pk=self.instance.pk)
        if clash.exists():
            raise ValidationError("This format code already exists; to change a released format create a new version.")
        return code

    def clean(self):
        data = super().clean()
        if self.instance.pk and self.instance.status != CanFormat.Status.DRAFT:
            raise ValidationError("Only draft formats can be edited; create a new version.")
        return data


class ConsumableForm(forms.ModelForm):
    class Meta:
        model = FormatConsumable
        fields = ("material", "rate_per_can", "source", "model_error_pct")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["material"].queryset = latest_consumable_rates()


ConsumableFormSet = inlineformset_factory(CanFormat, FormatConsumable, form=ConsumableForm, extra=1, can_delete=True)

class RoutingStepForm(forms.ModelForm):
    """Machine of the step and its default rate profile (selected from the machine's active profiles)."""

    class Meta:
        model = RoutingStep
        fields = ("machine", "rate_profile")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["rate_profile"].queryset = MachineRateProfile.objects.filter(is_active=True) \
            .select_related("machine")
        self.fields["rate_profile"].required = False


# Seven fixed rows created by the signal; the machine and its default profile are the editable parts.
RoutingFormSet = inlineformset_factory(CanFormat, RoutingStep, form=RoutingStepForm, extra=0, can_delete=False)


class CalibrationRecordForm(forms.ModelForm):
    """Reference quantity of the printed Mise au Mille. The printed values and tolerances are edited as line items
    (`CalibrationLineFormSet`): one BOM code, its printed value and an optional tolerance per line."""

    class Meta:
        model = CalibrationRecord
        fields = ("reference_quantity",)


def bom_choices(include=()):
    from core import ui
    names = {**ui.BOM_NAMES_FR, **ui.BOM_ENDS_FR}
    codes = list(names) + [c for c in include if c and c not in names]
    return [("", "— choisir —")] + [(c, f"{c} — {names.get(c, c)}") for c in codes]


class CalibrationLineForm(forms.Form):
    code = forms.ChoiceField(choices=[], required=False, label=gettext_lazy("Poste de nomenclature"))
    expected = forms.DecimalField(required=False, max_digits=18, decimal_places=6, label=gettext_lazy("Valeur imprimée"))
    tolerance = forms.DecimalField(required=False, max_digits=18, decimal_places=6, min_value=0,
                                   label=gettext_lazy("Tolérance (±)"), help_text=gettext_lazy("Vide = valeur exacte"))

    def __init__(self, *args, current_codes=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["code"].choices = bom_choices(current_codes)
        for name in ("expected", "tolerance"):
            self.fields[name].widget.attrs.update({"step": "any", "inputmode": "decimal"})

    def clean(self):
        data = super().clean()
        code, expected, tol = data.get("code"), data.get("expected"), data.get("tolerance")
        if not code:
            if expected is not None or tol is not None:
                self.add_error("code", gettext("Choisissez le poste de nomenclature de cette ligne."))
        elif expected is None:
            self.add_error("expected", gettext("La valeur imprimée est obligatoire."))
        return data


class BaseCalibrationFormSet(forms.BaseFormSet):
    def __init__(self, *args, current_codes=(), **kwargs):
        self.current_codes = tuple(current_codes)
        super().__init__(*args, **kwargs)

    def get_form_kwargs(self, index):
        return {**super().get_form_kwargs(index), "current_codes": self.current_codes}

    @property
    def empty_form(self):
        form = self.form(auto_id=self.auto_id, prefix=self.add_prefix("__prefix__"), empty_permitted=True,
                         use_required_attribute=False, current_codes=self.current_codes)
        self.add_fields(form, None)
        return form

    def clean(self):
        super().clean()
        seen = set()
        for form in self.forms:
            if self.can_delete and self._should_delete_form(form):
                continue
            code = getattr(form, "cleaned_data", {}).get("code")
            if code and code in seen:
                raise ValidationError(gettext("Le poste « {code} » est saisi deux fois.").format(code=code))
            seen.add(code)

    def to_dicts(self):
        """(expected, tolerance) dicts keyed by BOM code; whole numbers stay integers."""
        num = lambda v: int(v) if v == v.to_integral_value() else float(v)
        expected, tolerance = {}, {}
        for form in self.forms:
            if self.can_delete and self._should_delete_form(form):
                continue
            d = getattr(form, "cleaned_data", {})
            if d.get("code"):
                expected[d["code"]] = num(d["expected"])
                if d.get("tolerance") is not None:
                    tolerance[d["code"]] = num(d["tolerance"])
        return expected, tolerance


CalibrationLineFormSet = forms.formset_factory(CalibrationLineForm, formset=BaseCalibrationFormSet, extra=0, can_delete=True)


def calibration_lines(record):
    """Initial lines from a stored record: expected values with their tolerance."""
    tol = record.tolerance or {}
    return [{"code": c, "expected": v, "tolerance": tol.get(c)} for c, v in (record.expected or {}).items()
            if isinstance(v, (int, float))]


class YieldConfirmationForm(forms.Form):
    text = forms.CharField(widget=forms.Textarea, label="Written confirmation of the geometric yield")


class SupplierConfirmationForm(forms.ModelForm):
    """One confirmation per machine and format: saving again for the same machine replaces it."""

    class Meta:
        model = SupplierConfirmation
        fields = ("machine", "text", "reference", "confirmed_on")
        widgets = {"confirmed_on": forms.DateInput(attrs={"type": "date"})}

    def __init__(self, *args, can_format, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.can_format, self.user = can_format, user
        self.fields["machine"].queryset = MachineSpec.objects.all()

    def save(self, commit=True):
        d = self.cleaned_data
        obj, _ = SupplierConfirmation.objects.update_or_create(
            can_format=self.can_format, machine=d["machine"],
            defaults={"text": d["text"], "reference": d["reference"], "confirmed_on": d["confirmed_on"],
                      "recorded_by": self.user})
        return obj


class FormatFilterForm(forms.Form):
    q = forms.CharField(required=False)
    status = forms.ChoiceField(required=False, choices=[("", "All")] + CanFormat.Status.choices)
