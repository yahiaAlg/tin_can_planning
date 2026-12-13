from decimal import Decimal

from django import forms

from planning.models import ProductionOrder

from .models import AuditLog, CompanyInformation, SystemSetting


class CompanyInformationForm(forms.ModelForm):
    class Meta:
        model = CompanyInformation
        exclude = ()


class SystemSettingsForm(forms.Form):
    """One form for the six known settings (FS §18.4). An empty optional field removes the setting:
    no default tolerance or approval threshold is ever invented."""

    steel_density_kg_m3 = forms.DecimalField(min_value=Decimal("0.000001"), decimal_places=6, max_digits=18)
    default_scrap_tolerance_pct = forms.DecimalField(min_value=0, decimal_places=6, max_digits=18, required=False)
    approval_threshold_pct = forms.DecimalField(min_value=0, decimal_places=6, max_digits=18, required=False)
    default_rounding_mode = forms.ChoiceField(choices=ProductionOrder.RoundingMode.choices, required=False)
    strap_m_per_pallet = forms.DecimalField(min_value=0, decimal_places=6, max_digits=18)
    film_g_per_pallet = forms.DecimalField(min_value=0, decimal_places=6, max_digits=18)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        current = dict(SystemSetting.objects.values_list("key", "value"))
        for key, field in self.fields.items():
            if key in current and not self.is_bound:
                field.initial = current[key]

    def save(self):
        for key, value in self.cleaned_data.items():
            if value in (None, ""):
                SystemSetting.objects.filter(key=key).delete()
            else:
                SystemSetting.objects.update_or_create(key=key, defaults={"value": str(value)})


class AuditFilterForm(forms.Form):
    user = forms.CharField(required=False)
    module = forms.CharField(required=False)
    action_type = forms.ChoiceField(required=False, choices=[("", "All")] + AuditLog.Action.choices)
    date_from = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
    date_to = forms.DateField(required=False, widget=forms.DateInput(attrs={"type": "date"}))
