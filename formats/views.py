from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from accounts.permissions import capability_required
from catalog.models import SteelSheet
from core.sorting import table_queryset
from core.http import api_view, dec, edit_object, error_messages, json_body, json_response, paginate, run_action

from . import forms, utils
from .forms import (CalibrationRecordForm, CanFormatForm, ConsumableFormSet, FormatFilterForm,
                    RoutingFormSet, SupplierConfirmationForm, YieldConfirmationForm)
from .models import CalibrationRecord, CanFormat



def _draft_or_redirect(request, fmt):
    """Released formats are read-only: send the user to the version button instead."""
    if fmt.status != CanFormat.Status.DRAFT:
        messages.error(request, "Only draft formats can be edited; create a new version.")
        return redirect("formats:detail", fmt.pk)
    return None


def _geometry_messages(request):
    def callback(fmt, form):
        check = utils.geometric_check(fmt)
        if check["flag"] == "error":
            messages.error(request, f"W-CAL-ERR: calibrated yield {fmt.calibrated_flans_per_sheet} is impossible "
                                    f"(geometric {check['n_geo']}); maximum overlap {check['max_overlap_mm']:.2f} mm.")
        elif check["flag"] == "opportunity":
            messages.info(request, f"W-CAL-OPP: {check['n_geo']} flans fit against "
                                   f"{fmt.calibrated_flans_per_sheet} calibrated.")
    return callback


FORMAT_SORT = {"code": "code", "designation": "designation", "dimensions": ("diameter_mm", "height_mm"),
               "sheet": "sheet__code", "thickness": "sheet__thickness_mm", "flans": "calibrated_flans_per_sheet",
               "calibration": "calibration__result", "version": "version", "status": "status"}


# ---- List and detail (12.3) -----------------------------------------------------------------------
@capability_required("view_reports")
def format_list(request):
    form = FormatFilterForm(request.GET or None)
    qs = CanFormat.objects.select_related("sheet")
    if form.is_valid():
        d = form.cleaned_data
        if d["q"]:
            qs = qs.filter(Q(code__icontains=d["q"]) | Q(designation__icontains=d["q"]))
        if d["status"]:
            qs = qs.filter(status=d["status"])
    qs = table_queryset(request, qs, FORMAT_SORT)
    return render(request, "formats/format_list.html", {"form": form, "page": paginate(request, qs)})


@capability_required("view_reports")
def format_detail(request, pk):
    fmt = get_object_or_404(CanFormat.objects.select_related("sheet", "bottom_end", "top_lid"), pk=pk)
    return render(request, "formats/format_detail.html", {
        "format": fmt,
        "consumables": fmt.consumables.select_related("material"),
        "routing": fmt.routing.select_related("machine", "rate_profile").order_by("seq"),
        "calibration": getattr(fmt, "calibration", None),
        "confirmations": fmt.supplier_confirmations.select_related("machine"),
        "versions": CanFormat.objects.filter(code=fmt.code).order_by("-version"),
        "geometry": utils.geometric_check(fmt),
    })


# ---- Builder (12.4) -------------------------------------------------------------------------------
@capability_required("manage_catalog")
def format_create(request):
    return edit_object(request, CanFormatForm, "formats/format_form.html",
                       lambda f: ("formats:detail", f.pk), instance=CanFormat(created_by=request.user),
                       success="Format created as draft.", on_saved=_geometry_messages(request))


@capability_required("manage_catalog")
def format_edit(request, pk):
    fmt = get_object_or_404(CanFormat, pk=pk)
    blocked = _draft_or_redirect(request, fmt)
    if blocked:
        return blocked
    return edit_object(request, CanFormatForm, "formats/format_form.html", lambda f: ("formats:detail", f.pk),
                       instance=fmt, success="Format updated.", on_saved=_geometry_messages(request))


@capability_required("manage_catalog")
def format_consumables(request, pk):
    fmt = get_object_or_404(CanFormat, pk=pk)
    blocked = _draft_or_redirect(request, fmt)
    if blocked:
        return blocked
    formset = ConsumableFormSet(request.POST or None, instance=fmt)
    if request.method == "POST" and formset.is_valid():
        formset.save()
        messages.success(request, "Consumable rates saved.")
        return redirect("formats:detail", fmt.pk)
    return render(request, "formats/consumables_form.html", {"format": fmt, "formset": formset})


@require_POST
@capability_required("manage_catalog")
def format_estimate(request, pk):
    """Estimated mode: the system proposes per-can rates from the linear model (±10 % badge)."""
    fmt = get_object_or_404(CanFormat, pk=pk)
    blocked = _draft_or_redirect(request, fmt)
    if blocked:
        return blocked
    run_action(request, utils.propose_estimated_consumables, fmt, success="Estimated rates proposed (±10 %).")
    return redirect("formats:consumables", fmt.pk)


# ---- Routing and machines (12.15) --------------------------------------------------------------
@capability_required("manage_machines")
def format_routing(request, pk):
    fmt = get_object_or_404(CanFormat, pk=pk)
    formset = RoutingFormSet(request.POST or None, instance=fmt)
    if request.method == "POST" and formset.is_valid():
        try:
            with transaction.atomic():
                formset.save()
        except ValidationError as exc:
            for msg in error_messages(exc):
                messages.error(request, msg)
        else:
            messages.success(request, "Routing saved.")
            return redirect("formats:detail", fmt.pk)
    return render(request, "formats/routing_form.html", {"format": fmt, "formset": formset})


@capability_required("manage_machines")
def supplier_confirmation(request, pk):
    fmt = get_object_or_404(CanFormat, pk=pk)
    return edit_object(request, SupplierConfirmationForm, "formats/confirmation_form.html",
                       lambda o: ("formats:detail", fmt.pk), success="Supplier confirmation recorded.",
                       form_kwargs={"can_format": fmt, "user": request.user}, context={"format": fmt})


# ---- Calibration and release (11.1, 11.4) ---------------------------------------------------------
@capability_required("release_format")
def calibration_edit(request, pk):
    """Printed Mise au Mille values as line items (BOM code, value, tolerance): the server builds the two dicts."""
    fmt = get_object_or_404(CanFormat, pk=pk)
    record = getattr(fmt, "calibration", None) or CalibrationRecord(can_format=fmt)
    lines = forms.calibration_lines(record)
    current = [l["code"] for l in lines]
    form = forms.CalibrationRecordForm(request.POST or None, instance=record)
    formset = forms.CalibrationLineFormSet(request.POST or None, initial=None if request.method == "POST" else lines,
                                           prefix="lines", current_codes=current)
    if request.method == "POST" and form.is_valid() & formset.is_valid():
        try:
            with transaction.atomic():
                obj = form.save(commit=False)
                obj.expected, obj.tolerance = formset.to_dicts()
                obj.full_clean()
                obj.save()
        except ValidationError as exc:
            for msg in error_messages(exc):
                form.add_error(None, msg)
        else:
            messages.success(request, "Calibration record saved.")
            return redirect("formats:detail", fmt.pk)
    return render(request, "formats/calibration_form.html", {"form": form, "formset": formset, "format": fmt})


@require_POST
@capability_required("release_format")
def format_calibrate(request, pk):
    fmt = get_object_or_404(CanFormat, pk=pk)
    if not hasattr(fmt, "calibration"):
        messages.error(request, "Store the printed values (calibration record) first.")
        return redirect("formats:calibration_edit", fmt.pk)
    record = run_action(request, utils.run_calibration, fmt, request.user)
    if record and record is not True:
        (messages.success if record.result == "pass" else messages.error)(
            request, f"Calibration check: {record.result}.")
    return redirect("formats:detail", fmt.pk)


@require_POST
@capability_required("release_format")
def format_release(request, pk):
    fmt = get_object_or_404(CanFormat, pk=pk)
    run_action(request, utils.release_format, fmt, request.user, success=f"{fmt} released.")
    return redirect("formats:detail", fmt.pk)


@capability_required("release_format")
def format_confirm_yield(request, pk):
    fmt = get_object_or_404(CanFormat, pk=pk)
    form = YieldConfirmationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if run_action(request, utils.confirm_geometric_yield, fmt, form.cleaned_data["text"], request.user,
                      success="Geometric yield confirmed."):
            return redirect("formats:detail", fmt.pk)
    return render(request, "formats/yield_form.html", {"form": form, "format": fmt})


@require_POST
@capability_required("manage_catalog")
def format_new_version(request, pk):
    fmt = get_object_or_404(CanFormat, pk=pk)
    new = run_action(request, utils.create_new_version, fmt, request.user, success="New draft version created.")
    return redirect("formats:detail", new.pk if new and new is not True else fmt.pk)


@require_POST
@capability_required("manage_catalog")
def format_archive(request, pk):
    fmt = get_object_or_404(CanFormat, pk=pk)
    fmt.status = CanFormat.Status.ARCHIVED
    if run_action(request, fmt.save, success=f"{fmt} archived."):
        pass
    return redirect("formats:detail", fmt.pk)


@capability_required("view_reports")
def calibration_report(request):
    """12.10: geometric vs calibrated yield, printed vs computed values, pass / fail."""
    records = CalibrationRecord.objects.select_related("can_format", "can_format__sheet").exclude(
        can_format__status="archived")
    rows = [{"record": r, "geometry": utils.geometric_check(r.can_format)} for r in records]
    released = CanFormat.objects.filter(status="released").count()
    passing = records.filter(result="pass", can_format__status="released").count()
    return render(request, "formats/calibration_report.html", {
        "rows": rows, "pass_rate": passing / released * 100 if released else None})


# ---- fetch / XHR ------------------------------------------------------------------------------------
@api_view("calculate")
def api_format_geometry(request):
    """Live builder computation from unsaved values (flan size, N_geo, flag, max overlap, mini nesting)."""
    body = json_body(request)
    sheet = get_object_or_404(SteelSheet, pk=body["sheet"])
    n_cal = int(body["calibrated_flans_per_sheet"]) if body.get("calibrated_flans_per_sheet") else None
    return json_response(utils.builder_geometry(
        sheet, dec(body["diameter_mm"], "diameter_mm"), dec(body["height_mm"], "height_mm"),
        dec(body.get("seam_overlap_mm", 0), "seam_overlap_mm"), dec(body.get("web_mm", 0), "web_mm"), n_cal))
