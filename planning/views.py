from django.utils.translation import gettext, gettext_lazy, ngettext
from django.contrib import messages
from django.db.models import Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.permissions import capability_required, has_capability
from core.audit import log_action
from core.sorting import table_queryset
from core.http import edit_object, paginate, run_action
from core.models import AuditLog, CompanyInformation, SystemSetting

from . import presenters, printing, reports, services
from .forms import (ApprovalDecisionForm, CancelForm, ClosureForm, OrderFilterForm, PrintSpecForm,
                    ProductionOrderForm)
from .models import OrderApproval, PrintSpec, ProductionOrder

S = ProductionOrder.Status
EDITABLE = (S.DRAFT, S.CALCULATED)


def _visible_lines(request, order):
    """BOM lines with prices removed for roles that may not see them (unit price: Purchasing/Admin only;
    derived amounts: Purchasing/Admin/Manager)."""
    lines = list(order.bom_lines.all())
    for line in lines:
        if not has_capability(request.user, "view_prices"):
            line.unit_price = None
        if not has_capability(request.user, "view_costs"):
            line.amount = None
    return lines


def _flags(user, order):
    return {
        "can_edit": has_capability(user, "edit_orders") and order.status in EDITABLE,
        "can_issue": has_capability(user, "issue_orders") and order.status in (S.CALCULATED, S.PENDING_APPROVAL),
        "can_cancel": has_capability(user, "cancel_orders") and order.status in (S.DRAFT, S.CALCULATED, S.PENDING_APPROVAL, S.ISSUED),
        "can_close": has_capability(user, "edit_orders") and order.status == S.ISSUED,
        "can_export": has_capability(user, "export") and order.bom_lines.exists(),
    }


ORDER_SORT = {"reference": "reference", "format": "can_format__code", "quantity": "quantity",
              "tolerance": "scrap_tolerance_pct", "layout": "nesting_layout", "status": "status", "created": "created_at"}
APPROVAL_SORT = {"order": "production_order__reference", "format": "production_order__can_format__code",
                 "quantity": "production_order__quantity", "tolerance": "production_order__scrap_tolerance_pct",
                 "requester": "requested_by__username"}
PRINTSPEC_SORT = {k: k for k in ("reference", "customer", "artwork_ref", "ink_count", "ink_rate_g_per_m2",
                                 "has_overprint", "seam_exclusion_mm")}


# ---- Orders (12.8) ----------------------------------------------------------------------------------
@capability_required("view_reports")
def order_list(request):
    form = OrderFilterForm(request.GET or None)
    qs = ProductionOrder.objects.select_related("can_format")
    if form.is_valid():
        d = form.cleaned_data
        if d["q"]:
            qs = qs.filter(Q(reference__icontains=d["q"]) | Q(can_format__code__icontains=d["q"]))
        if d["status"]:
            qs = qs.filter(status=d["status"])
        if d["can_format"]:
            qs = qs.filter(can_format__code=d["can_format"])
    qs = table_queryset(request, qs, ORDER_SORT)
    return render(request, "planning/order_list.html", {"form": form, "page": paginate(request, qs)})


@capability_required("edit_orders")
def order_create(request):
    return edit_object(request, ProductionOrderForm, "planning/order_form.html",
                       lambda o: ("planning:order_detail", o.pk),
                       instance=ProductionOrder(created_by=request.user), success="Order created; run the calculation.")


@capability_required("edit_orders")
def order_edit(request, pk):
    order = get_object_or_404(ProductionOrder, pk=pk)
    if order.status not in EDITABLE:
        messages.error(request, "Only draft or calculated orders can be edited.")
        return redirect("planning:order_detail", order.pk)

    def recalculate(obj, form):
        if obj.status == S.CALCULATED:           # keep the stored results in step with the new inputs
            run_action(request, services.calculate_order, obj, request.user)
    return edit_object(request, ProductionOrderForm, "planning/order_form.html",
                       lambda o: ("planning:order_detail", o.pk), instance=order, success="Order updated.",
                       on_saved=recalculate)


@capability_required("view_reports")
def order_detail(request, pk):
    order = get_object_or_404(ProductionOrder.objects.select_related("can_format", "can_format__sheet", "print_spec"), pk=pk)
    frozen = order.frozen_results or {}
    can_see_cost = has_capability(request.user, "view_costs")
    flags = _flags(request.user, order)
    lines = _visible_lines(request, order)
    warnings = frozen.get("warnings", [])
    checks = services.line_check_summary(order)
    line_cards = presenters.line_check_cards(checks)
    return render(request, "planning/order_detail.html", {
        "order": order, "lines": lines, "losses": order.loss_breakdowns.all(), "line_checks": checks,
        "summary": frozen.get("summary"), "warnings": warnings,
        "cost": frozen.get("cost") if can_see_cost else None,
        "approvals": order.approvals.select_related("requested_by", "approved_by"),
        "variance": presenters.variance_rows(services.bom_variance(order), lines) if order.status == S.CLOSED else [],
        # display helpers (presenters.py): nothing here recomputes a stored quantity
        "alerts": presenters.warning_cards(warnings), "line_cards": line_cards,
        "stepper": presenters.stepper(order, line_cards, frozen.get("summary")), "loss_bars": presenters.loss_bars(order.loss_breakdowns.all()),
        "trails": presenters.trail_views(order, lines), "priced_codes": presenters.PRICED_CODES,
        "rate_versions": presenters.rate_version_rows(order), "round_codes": presenters.rounding_codes(warnings),
        "issue": presenters.issue_action(order, flags["can_issue"], frozen.get("summary"), warnings),
        **flags})


@require_POST
@capability_required("edit_orders")
def order_calculate(request, pk):
    order = get_object_or_404(ProductionOrder, pk=pk)
    result = run_action(request, services.calculate_order, order, request.user, success=gettext("Calcul terminé."))
    if result and result is not True:
        open_warnings = [w for w in result.warnings if w.level in ("error", "warning")]
        if open_warnings:       # the alerts themselves are on the order page (French texts, presenters.py)
            messages.warning(request, ngettext("{n} avertissement à examiner.", "{n} avertissements à examiner.", len(open_warnings)).format(n=len(open_warnings)))
    return redirect("planning:order_detail", order.pk)


@require_POST
@capability_required("issue_orders")
def order_issue(request, pk):
    order = get_object_or_404(ProductionOrder, pk=pk)
    done = run_action(request, services.issue_order, order, request.user)
    if done:
        order.refresh_from_db()
        messages.success(request, "Order sent for approval." if order.status == S.PENDING_APPROVAL
                         else f"{order.reference} issued and frozen.")
    return redirect("planning:order_detail", order.pk)


@capability_required("cancel_orders")
def order_cancel(request, pk):
    order = get_object_or_404(ProductionOrder, pk=pk)
    form = CancelForm(request.POST if request.method == "POST" else None, issued=order.is_frozen)
    if request.method == "POST" and form.is_valid():
        if run_action(request, services.cancel_order, order, form.cleaned_data["reason"], request.user,
                      success=f"{order.reference} cancelled."):
            return redirect("planning:order_detail", order.pk)
    return render(request, "planning/order_cancel.html", {"order": order, "form": form})


@capability_required("edit_orders")
def order_close(request, pk):
    order = get_object_or_404(ProductionOrder, pk=pk)
    form = ClosureForm(request.POST if request.method == "POST" else None, order=order)
    if request.method == "POST" and form.is_valid():
        if run_action(request, services.close_order, order, form.actuals(), request.user,
                      success=f"{order.reference} closed."):
            return redirect("planning:order_detail", order.pk)
    return render(request, "planning/order_close.html", {"order": order, "form": form})


# ---- Exports (printable page and CSV; no PDF library) -----------------------------------------
@capability_required("export")
def order_print(request, pk):
    """Printable Mise au Mille (HTML + @media print). `?variant=purchasing` adds Théorique / Perte / Total, and the
    prices the role may see; the standard sheet never carries prices (DS §8.2)."""
    order = get_object_or_404(ProductionOrder.objects.select_related("can_format", "print_spec"), pk=pk)
    if not order.bom_lines.exists():
        messages.error(request, "Calculate the order before exporting.")
        return redirect("planning:order_detail", order.pk)
    purchasing = request.GET.get("variant") == "purchasing"
    log_action(AuditLog.Action.EXPORT, "planning", order, user=request.user,
               detail={"format": "print", "variant": "purchasing" if purchasing else "mise-au-mille"})
    frozen = order.frozen_results or {}
    lines = _visible_lines(request, order)
    summary = frozen.get("summary")
    show_prices = purchasing and has_capability(request.user, "view_prices")
    show_amounts = purchasing and has_capability(request.user, "view_costs")
    return render(request, "planning/order_print.html", {
        "order": order, "company": CompanyInformation.load(), "lines": lines, "purchasing": purchasing,
        "rows": printing.rows(order, lines, summary, purchasing), "foot": printing.footnotes(lines),
        "rate_footer": printing.rate_footer(order), "drawings": printing.drawings(order),
        "legend": printing.legend_svg(), "summary": summary, "losses": order.loss_breakdowns.all(),
        "line_checks": services.line_check_summary(order), "rate_versions": order.rate_versions,
        "show_amounts": show_amounts, "cost": frozen.get("cost") if show_amounts else None,
        "cost_rows": printing.cost_rows(frozen.get("cost")) if show_amounts else [],
        "estimated": [l for l in order.bom_lines.all() if (l.trail or {}).get("source") == "estimated"],
        "show_prices": show_prices, "priced_codes": presenters.PRICED_CODES})


@capability_required("export")
def order_bom_csv(request, pk):
    order = get_object_or_404(ProductionOrder, pk=pk)
    if not order.bom_lines.exists():
        raise Http404("The order has not been calculated.")
    content = services.bom_csv(order, request.user)
    if not has_capability(request.user, "view_costs"):         # strip price columns for other roles
        import csv, io
        rows = [r[:6] for r in csv.reader(io.StringIO(content))]
        out = io.StringIO()
        csv.writer(out).writerows(rows)
        content = out.getvalue()
    response = HttpResponse(content, content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{order.reference}-bom.csv"'
    return response


# ---- Approvals (12.9) -------------------------------------------------------------------------
@capability_required("approve_orders")
def approval_list(request):
    page = paginate(request, table_queryset(request, OrderApproval.objects.filter(decision="pending").select_related(
        "production_order", "production_order__can_format", "requested_by"), APPROVAL_SORT))
    rows = [{"approval": a, "summary": (a.production_order.frozen_results or {}).get("summary", {})}
            for a in page.object_list]
    return render(request, "planning/approval_list.html", {
        "rows": rows, "page": page, "threshold": SystemSetting.get_decimal("approval_threshold_pct")})


@capability_required("approve_orders")
def approval_decide(request, pk):
    approval = get_object_or_404(OrderApproval, pk=pk, decision="pending")
    form = ApprovalDecisionForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        if run_action(request, services.decide_approval, approval, d["decision"], d["comment"], request.user,
                      success=f"Decision recorded: {d['decision']}."):
            return redirect("planning:approval_list")
    order = approval.production_order
    frozen = order.frozen_results or {}
    return render(request, "planning/approval_form.html", {
        "approval": approval, "order": order, "form": form, "summary": frozen.get("summary") or {},
        "alerts": presenters.warning_cards(frozen.get("warnings", []))})


# ---- Print specifications -------------------------------------------------------------------------
@capability_required("view_reports")
def printspec_list(request):
    page = paginate(request, table_queryset(request, PrintSpec.objects.all(), PRINTSPEC_SORT))
    return render(request, "planning/printspec_list.html", {"specs": page.object_list, "page": page})


@capability_required("edit_orders")
def printspec_create(request):
    return edit_object(request, PrintSpecForm, "planning/printspec_form.html", "planning:printspec_list",
                       success="Print specification created.")


@capability_required("edit_orders")
def printspec_edit(request, pk):
    return edit_object(request, PrintSpecForm, "planning/printspec_form.html", "planning:printspec_list",
                       instance=get_object_or_404(PrintSpec, pk=pk), success="Print specification updated.")


# ---- Reports (16, 12.11, 12.12) -----------------------------------------------------------------
@capability_required("view_reports")
def report(request, name):
    if name not in reports.REPORTS:
        raise Http404
    func, capability = reports.REPORTS[name]
    if not has_capability(request.user, capability):
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    data, filters = reports.run(name, request.user, request.GET)
    return render(request, f"planning/reports/{name}.html", {
        "name": name, **data, "filters": filters, "report_links": reports.available(request.user),
        "title": reports.TITLES[name][0], "threshold": SystemSetting.get_decimal("approval_threshold_pct")})
