from django import forms
from django.core.exceptions import ValidationError
from django.forms import inlineformset_factory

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

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["sheet"].queryset = SteelSheet.objects.filter(is_active=True)
        self.fields["bottom_end"].queryset = self.fields["top_lid"].queryset = EndSpec.objects.all()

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
    class Meta:
        model = CalibrationRecord
        fields = ("reference_quantity", "expected", "tolerance")

    def clean(self):
        data = super().clean()
        for key in ("expected", "tolerance"):
            value = data.get(key)
            if value is not None and not isinstance(value, dict):
                self.add_error(key, "Expected a JSON object {BOM code: value}.")
            elif value:
                for code, v in value.items():
                    try:
                        float(v)
                    except (TypeError, ValueError):
                        self.add_error(key, f"{code}: not a number.")
        return data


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
