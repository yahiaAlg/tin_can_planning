from collections import defaultdict
from decimal import Decimal

from django.contrib import messages
from django.db.models import Count, Sum
from django.shortcuts import redirect, render

from accounts.permissions import capability_required
from formats.models import CalibrationRecord
from planning.models import LossBreakdown, ProductionOrder

from .forms import AuditFilterForm, CompanyInformationForm, SystemSettingsForm
from .http import edit_object, paginate
from .sorting import table_queryset
from .models import AuditLog, CompanyInformation, SystemSetting


@capability_required("view_reports")
def dashboard(request):
    """KPI cards, steel per million cans and scrap rate by format, approvals, failing calibrations."""
    by_status = dict(ProductionOrder.objects.values_list("status").annotate(n=Count("id")).order_by())
    body = LossBreakdown.objects.filter(
        part="body", production_order__status__in=["issued", "closed"]
    ).aggregate(net=Sum("net_kg"), seam=Sum("seam_kg"), trim=Sum("trim_kg"), coil=Sum("coil_kg"))
    net, seam, trim, coil = (body[k] or Decimal(0) for k in ("net", "seam", "trim", "coil"))
    gross = net + seam + trim + coil

    per_format = defaultdict(list)         # format code -> [(net, seam, trim, coil) per million cans]
    for o in ProductionOrder.objects.exclude(status__in=["draft", "cancelled"]).exclude(
            frozen_results={}).select_related("can_format").order_by("-created_at")[:300]:
        steel = (o.frozen_results.get("summary") or {}).get("steel_kg")
        if steel and o.quantity:
            k = Decimal(1_000_000) / o.quantity
            coil = Decimal(steel.get("coil", steel["gross"])) - Decimal(steel["gross"])
            per_format[o.can_format.code].append(
                (*(Decimal(steel[x]) * k for x in ("net", "seam", "trim")), coil * k))
    steel_chart = []
    for code, rows in sorted(per_format.items()):
        n = len(rows)
        net_m, seam_m, trim_m, coil_m = (sum(r[i] for r in rows) / n for i in range(4))
        total = net_m + seam_m + trim_m + coil_m
        steel_chart.append({"format": code, "net": net_m, "seam": seam_m, "trim": trim_m, "coil": coil_m,
                            "scrap_pct": (total - net_m) / total * 100 if total else None})
    return render(request, "core/dashboard.html", {
        "orders_by_status": [(value, label, by_status.get(value, 0)) for value, label in ProductionOrder.Status.choices],
        "steel_issued_t": gross / 1000, "scrap_t": (seam + trim + coil) / 1000,
        "scrap_pct": (seam + trim + coil) / gross * 100 if gross else None,
        "steel_chart": steel_chart, "scrap_threshold": SystemSetting.get_decimal("approval_threshold_pct"),
        "recent_orders": ProductionOrder.objects.select_related("can_format")[:8],
        "awaiting_approval": ProductionOrder.objects.filter(status="pending_approval").select_related("can_format"),
        "failing_formats": CalibrationRecord.objects.filter(result="fail").exclude(
            can_format__status="archived").select_related("can_format"),
    })


@capability_required("manage_system")
def settings_view(request):
    form = SystemSettingsForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Settings saved.")
        return redirect("core:settings")
    return render(request, "core/settings.html", {"form": form})


@capability_required("manage_system")
def company_view(request):
    return edit_object(request, CompanyInformationForm, "core/company_form.html", "core:company",
                       instance=CompanyInformation.load(), success="Company information saved.")


AUDIT_SORT = {"date": "timestamp", "user": "user__username", "action": "action_type", "module": "module",
              "object": ("entity_type", "entity_reference")}


@capability_required("view_audit")
def audit_log(request):
    form = AuditFilterForm(request.GET or None)
    qs = AuditLog.objects.select_related("user")
    if form.is_valid():
        d = form.cleaned_data
        if d["user"]:
            qs = qs.filter(user__username__icontains=d["user"])
        if d["module"]:
            qs = qs.filter(module=d["module"])
        if d["action_type"]:
            qs = qs.filter(action_type=d["action_type"])
        if d["date_from"]:
            qs = qs.filter(timestamp__date__gte=d["date_from"])
        if d["date_to"]:
            qs = qs.filter(timestamp__date__lte=d["date_to"])
    qs = table_queryset(request, qs, AUDIT_SORT)
    return render(request, "core/audit_log.html", {"form": form, "page": paginate(request, qs, 50)})
