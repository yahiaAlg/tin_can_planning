from django.utils.translation import gettext, gettext_lazy
from decimal import Decimal
from types import SimpleNamespace

from django import forms

from catalog.models import MachineRateProfile, MachineSpec
from core.models import SystemSetting
from formats.models import CanFormat

from .models import OrderApproval, PrintSpec, ProductionOrder
from .services import COIL_ACTUAL, planned_coil_kg


class PrintSpecForm(forms.ModelForm):
    class Meta:
        model = PrintSpec
        exclude = ()


class ProductionOrderForm(forms.ModelForm):
    """Planner input (FS §13). Only released formats are offered; tolerance and rounding mode start from
    the system settings when those are defined."""

    class Meta:
        model = ProductionOrder
        fields = ("can_format", "quantity", "scrap_tolerance_pct", "nesting_layout", "rounding_mode", "print_spec",
                  "supply_form", "coil_trim_mm", "bottom_end_source", "top_lid_source")
        widgets = {"nesting_layout": forms.RadioSelect, "rounding_mode": forms.RadioSelect,   # segmented toggles (DS §5.2)
                   "supply_form": forms.RadioSelect, "bottom_end_source": forms.RadioSelect,
                   "top_lid_source": forms.RadioSelect}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["can_format"].queryset = CanFormat.objects.filter(status=CanFormat.Status.RELEASED)
        # "" = the default of the sheet / end (shown first); only library values are offered (rule 18.1.18).
        for name in ("supply_form", "bottom_end_source", "top_lid_source"):
            f = self.fields[name]
            f.required = False
            f.choices = [("", gettext("Défaut"))] + [c for c in f.choices if c[0]]
        # one optional selection per machine, from its active profiles; empty = default of the routing
        self.machines = list(MachineSpec.objects.order_by("code"))
        saved = (self.instance.rate_profiles or {}) if self.instance.pk else {}
        for m in self.machines:
            self.fields[f"profile_{m.code}"] = forms.ModelChoiceField(
                queryset=MachineRateProfile.objects.filter(machine=m, is_active=True), required=False,
                empty_label=gettext("Défaut du gamme"), label=gettext("{code} — profil de cadence").format(code=m.code),
                initial=saved.get(m.code))
        self.fields["quantity"] = forms.IntegerField(min_value=1, label="Quantity Q")
        if not self.instance.pk:
            tol = SystemSetting.get_decimal("default_scrap_tolerance_pct")
            mode = SystemSetting.get_str("default_rounding_mode")
            if tol is not None:
                self.fields["scrap_tolerance_pct"].initial = tol
            if mode:
                self.fields["rounding_mode"].initial = mode
        else:
            # keep the order's own (possibly superseded) format selectable when editing
            self.fields["can_format"].queryset = CanFormat.objects.filter(
                pk=self.instance.can_format_id) | self.fields["can_format"].queryset

    def clean(self):
        data = super().clean()
        if self.instance.pk and self.instance.is_frozen:
            raise forms.ValidationError("An issued order is frozen.")
        self.instance.rate_profiles = {m.code: data[f"profile_{m.code}"].pk for m in self.machines
                                       if data.get(f"profile_{m.code}")}
        return data

    def profile_fields(self):
        return [self[f"profile_{m.code}"] for m in self.machines]


class CancelForm(forms.Form):
    reason = forms.CharField(widget=forms.Textarea, required=False)

    def __init__(self, *args, issued=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["reason"].required = issued   # rule 13.4.4


class ApprovalDecisionForm(forms.Form):
    decision = forms.ChoiceField(choices=[(OrderApproval.Decision.APPROVED, "Approve"),
                                          (OrderApproval.Decision.REJECTED, "Reject")])
    comment = forms.CharField(widget=forms.Textarea, required=False)


class ClosureForm(forms.Form):
    """Actual consumption per BOM line (information lines are skipped)."""

    def __init__(self, *args, order, **kwargs):
        super().__init__(*args, **kwargs)
        self.lines = [l for l in order.bom_lines.all() if not l.code.startswith(("HOURS", "STEEL_"))]
        coil = planned_coil_kg(order)
        self.has_coil = coil is not None
        if self.has_coil:          # both options: sheet kg (STEEL) and coil kg, each optional
            at = next(i for i, l in enumerate(self.lines) if l.code == "STEEL") + 1
            self.lines.insert(at, SimpleNamespace(code=COIL_ACTUAL, designation="Coil steel", total_qty=coil,
                                                  unit="kg", get_unit_display="kg"))
        for l in self.lines:
            self.fields[l.code] = forms.DecimalField(
                required=False, min_value=Decimal(0), label=f"{l.designation} ({l.unit})",
                initial=(order.actuals or {}).get(l.code))

    def actuals(self):
        return {k: str(v) for k, v in self.cleaned_data.items() if v is not None}

    def clean(self):
        data = super().clean()
        if not any(v is not None for v in data.values()):
            raise forms.ValidationError(gettext("Saisissez au moins une quantité réelle."))
        return data


class OrderFilterForm(forms.Form):
    q = forms.CharField(required=False)
    status = forms.ChoiceField(required=False, choices=[("", "All")] + ProductionOrder.Status.choices)
    can_format = forms.CharField(required=False)
