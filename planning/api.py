"""fetch / XHR endpoints required by the spec: live preview, nesting geometry, line check, report data."""
from decimal import Decimal

from django.shortcuts import get_object_or_404

from accounts.permissions import has_capability
from core.http import api_view, dec, json_body, json_response
from formats.models import CanFormat

from . import presenters, reports, services
from .models import PrintSpec, ProductionOrder


def _resolve_format(ref):
    """`format` is a numeric id or a code (latest released version)."""
    if str(ref).isdigit():
        return get_object_or_404(CanFormat, pk=int(ref))
    fmt = CanFormat.objects.filter(code=ref, status="released").order_by("-version").first()
    if fmt is None:
        raise ValueError(f"No released format with code {ref!r}")
    return fmt


def _payload(result, user):
    prices, costs = has_capability(user, "view_prices"), has_capability(user, "view_costs")
    bom = []
    for l in result.bom_lines:
        row = {"line_no": l.line_no, "code": l.code, "designation": l.designation, "level": l.level,
               "theoretical": l.theoretical, "loss": l.loss, "total": l.total, "unit": l.unit}
        if prices:
            row["unit_price"] = l.unit_price
        if costs:
            row["amount"] = l.amount
        bom.append(row)
    s = result.summary
    return {
        "sheets": s["sheets"], "pieces_per_sheet": s["pieces_per_sheet"], "steel_kg": s["steel_kg"],
        "scrap_pct": s["scrap_pct"], "requires_approval": s["requires_approval"],
        "machine_hours": s["machine_hours"], "machine_rates_per_min": s["machine_rates_per_min"],
        "supply_form": s["supply_form"], "strips": s["strips"], "strokes_per_sheet": s["strokes_per_sheet"],
        "profiles": s["profiles"], "bom": bom, "loss": result.loss_breakdown,
        "line_checks": result.line_checks, "nesting": result.nesting_geometry,
        "warnings": [{"code": w.code, "level": w.level, "message": w.message,
                      "text": presenters.warning_text(w.code, w.level, w.message, w.data)} for w in result.warnings],
        "cost": result.cost if costs else None,
    }


@api_view("calculate")
def api_calc_preview(request):
    """POST /api/calc/preview/ : stateless calculation, nothing is saved."""
    body = json_body(request)
    fmt = _resolve_format(body["format"])
    quantity = int(body["quantity"])
    if quantity <= 0:
        raise ValueError("quantity must be positive")
    tolerance = dec(body.get("tolerance_pct", 0), "tolerance_pct")
    if tolerance < 0:
        raise ValueError("tolerance_pct must not be negative")
    layout = body.get("layout", "straight")
    mode = body.get("rounding_mode", "calibration")
    if layout not in ProductionOrder.Layout.values or mode not in ProductionOrder.RoundingMode.values:
        raise ValueError("invalid layout or rounding_mode")
    spec = get_object_or_404(PrintSpec, pk=body["print_spec"]) if body.get("print_spec") else None
    options = services.build_options(body.get("supply_form", ""), body.get("coil_trim_mm"),
                                     body.get("bottom_end_source", ""), body.get("top_lid_source", ""),
                                     body.get("rate_profiles"))
    result, _ = services.preview_plan(fmt, quantity, tolerance, layout, mode, spec, options=options)
    return json_response(_payload(result, request.user))


@api_view("view_reports")
def api_order_nesting(request, pk):
    """GET /api/orders/{id}/nesting/ : stored geometry of an issued order, a fresh preview otherwise."""
    order = get_object_or_404(ProductionOrder, pk=pk)
    if order.is_frozen and (order.frozen_results or {}).get("nesting"):
        return json_response(order.frozen_results["nesting"])
    result, _ = services.preview_plan(order.can_format, order.quantity, order.scrap_tolerance_pct,
                                      order.nesting_layout, order.rounding_mode, order.print_spec,
                                      options=services.order_options(order))
    return json_response(result.nesting_geometry)


@api_view("view_reports")
def api_order_line_check(request, pk):
    order = get_object_or_404(ProductionOrder, pk=pk)
    rows = [{"machine": c.machine.code, "check": c.check_code, "result": c.result, "value": c.value,
             "limit_min": c.limit_min, "limit_max": c.limit_max, "hours": c.hours,
             "supplier_confirmation": c.supplier_confirmation,
             "rate_profile": c.rate_profile.label if c.rate_profile_id else None} for c in services.line_check_summary(order)]
    return json_response({"order": order.reference, "checks": rows})


@api_view("view_reports")
def api_report(request, name):
    if name not in reports.REPORTS:
        return json_response({"error": "Unknown report."}, status=404)
    func, capability = reports.REPORTS[name]
    if not has_capability(request.user, capability):
        return json_response({"error": "Permission denied."}, status=403)
    return json_response(reports.run(name, request.user, request.GET)[0])
