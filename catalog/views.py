from collections import Counter, defaultdict

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models import ProtectedError, Q
from django.shortcuts import get_object_or_404, redirect, render

from accounts.permissions import capability_required, has_capability
from core.http import api_view, edit_object, json_response, paginate, run_action
from planning.services import end_layout_report

from .forms import (EndSpecForm, MachineRateProfileForm, MachineSpecForm, MaterialRateForm, PSFCodeForm,
                    PSFFilterForm, RatePriceForm, SteelSheetForm)
from .models import EndSpec, MachineRateProfile, MachineSpec, MaterialRate, PSFCode, SteelSheet
from .signals import describe_psf


# ---- Steel sheets (12.2) ------------------------------------------------------------------
@capability_required("view_reports")
def sheet_list(request):
    sheets = list(SteelSheet.objects.all())
    count = Counter((s.thickness_mm, s.width_mm, s.length_mm) for s in sheets)
    for s in sheets:
        s.is_duplicate = count[(s.thickness_mm, s.width_mm, s.length_mm)] > 1   # W-DUP-DIM badge
    return render(request, "catalog/sheet_list.html", {"sheets": sheets})


def _warn_duplicates(request):
    def callback(obj, form):
        if form.duplicates:
            messages.warning(request, "W-DUP-DIM: another sheet has the same dimensions: "
                             + ", ".join(s.code for s in form.duplicates))
    return callback


@capability_required("manage_catalog")
def sheet_create(request):
    return edit_object(request, SteelSheetForm, "catalog/sheet_form.html", "catalog:sheet_list",
                       success="Sheet created.", on_saved=_warn_duplicates(request))


@capability_required("manage_catalog")
def sheet_edit(request, pk):
    return edit_object(request, SteelSheetForm, "catalog/sheet_form.html", "catalog:sheet_list",
                       instance=get_object_or_404(SteelSheet, pk=pk), success="Sheet updated.",
                       on_saved=_warn_duplicates(request))


# ---- Ends and joint compound (12.5) -----------------------------------------------------------
@capability_required("view_reports")
def end_list(request):
    rows = end_layout_report(geometry=True)
    geometries = [r.pop("geometry", None) for r in rows]          # drawn by static/js/layout_panel.js
    return render(request, "catalog/end_list.html", {
        "ends": EndSpec.objects.select_related("sheet"), "layout_comparison": rows, "geometries": geometries})


@capability_required("manage_catalog")
def end_create(request):
    return edit_object(request, EndSpecForm, "catalog/end_form.html", "catalog:end_list", success="End created.")


@capability_required("manage_catalog")
def end_edit(request, pk):
    return edit_object(request, EndSpecForm, "catalog/end_form.html", "catalog:end_list",
                       instance=get_object_or_404(EndSpec, pk=pk), success="End updated.")


# ---- Rates (12.6) ---------------------------------------------------------------------------
def _hide_prices(rates, user):
    """Unit prices are visible to Purchasing and Admin only (rule 13.3.2)."""
    if not has_capability(user, "view_prices"):
        for r in rates:
            r.unit_price = None
    return rates


@capability_required("view_reports")
def rate_list(request):
    groups = defaultdict(list)
    for r in _hide_prices(list(MaterialRate.objects.all()), request.user):
        groups[r.get_category_display()].append(r)
    return render(request, "catalog/rate_list.html", {"groups": dict(groups)})


@capability_required("manage_rates")
def rate_create(request):
    return edit_object(request, MaterialRateForm, "catalog/rate_form.html", "catalog:rate_list",
                       success="Rate saved.", form_kwargs={"can_price": has_capability(request.user, "enter_prices")})


@capability_required("manage_rates")
def rate_edit(request, pk):
    return edit_object(request, MaterialRateForm, "catalog/rate_form.html", "catalog:rate_list",
                       instance=get_object_or_404(MaterialRate, pk=pk), success="Rate updated.",
                       form_kwargs={"can_price": has_capability(request.user, "enter_prices")})


@capability_required("enter_prices")
def rate_price(request, pk):
    """Purchasing: new version of the rate with a new price and effective date."""
    rate = get_object_or_404(MaterialRate, pk=pk)
    form = RatePriceForm(request.POST or None, rate=rate)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"New price version of {rate.code} saved.")
        return redirect("catalog:rate_list")
    return render(request, "catalog/rate_price_form.html", {"form": form, "object": rate})


# ---- PSF codes (12.7) -----------------------------------------------------------------------
@capability_required("view_reports")
def psf_list(request):
    form = PSFFilterForm(request.GET or None)
    qs = PSFCode.objects.select_related("sheet")
    if form.is_valid():
        d = form.cleaned_data
        if d["q"]:
            qs = qs.filter(Q(code__icontains=d["q"]) | Q(description__icontains=d["q"]))
        if d["family"]:
            qs = qs.filter(family=d["family"])
        if d["dimension"]:
            qs = qs.filter(sheet__code=d["dimension"])
        if d["nature"]:
            qs = qs.filter(nature=d["nature"])
    return render(request, "catalog/psf_list.html", {
        "form": form, "page": paginate(request, qs, 50), "sheets": SteelSheet.objects.all()})


@capability_required("manage_rates")
def psf_create(request):
    return edit_object(request, PSFCodeForm, "catalog/psf_form.html", "catalog:psf_list", success="PSF code created.")


@api_view("view_reports")
def api_psf_builder(request):
    """GET /api/psf/ : code and description preview from the six segments (nothing is saved)."""
    g = request.GET
    psf = PSFCode(family=g["family"], sheet=get_object_or_404(SteelSheet, pk=g["sheet"]), nature=g["nature"],
                  ref_type=g["ref_type"], cut_code=g["cut_code"], phase=g["phase"], execution=g["execution"])
    errors = []
    try:
        psf.clean()
    except Exception as exc:                       # ValidationError with field dict or messages
        errors = getattr(exc, "messages", [str(exc)])
    code = psf.build_code()
    return json_response({"code": code, "description": describe_psf(psf), "errors": errors,
                          "exists": PSFCode.objects.filter(code=code).exists()})


# ---- Machines (12.15) -----------------------------------------------------------------------
@capability_required("view_reports")
def machine_list(request):
    machines = MachineSpec.objects.prefetch_related("profiles").all()
    for m in machines:
        m.profile_rows = list(m.profiles.all())          # default first, archived last (template shows the badge)
        for p in m.profile_rows:
            p.locked = p.is_locked()
    return render(request, "catalog/machine_list.html", {"machines": machines})


@capability_required("manage_machines")
def machine_create(request):
    return edit_object(request, MachineSpecForm, "catalog/machine_form.html", "catalog:machine_list",
                       success="Machine created.")


@capability_required("manage_machines")
def machine_edit(request, pk):
    return edit_object(request, MachineSpecForm, "catalog/machine_form.html", "catalog:machine_list",
                       instance=get_object_or_404(MachineSpec, pk=pk), success="Machine updated.")


# ---- Machine rate profiles (FS §7.8) ---------------------------------------------------------
@capability_required("manage_machines")
def profile_create(request, machine_pk):
    machine = get_object_or_404(MachineSpec, pk=machine_pk)
    return edit_object(request, MachineRateProfileForm, "catalog/profile_form.html", "catalog:machine_list",
                       success="Profile created.", form_kwargs={"machine": machine}, context={"machine": machine})


@capability_required("manage_machines")
def profile_edit(request, pk):
    profile = get_object_or_404(MachineRateProfile, pk=pk)
    return edit_object(request, MachineRateProfileForm, "catalog/profile_form.html", "catalog:machine_list",
                       instance=profile, success="Profile updated.", context={"machine": profile.machine})


@capability_required("manage_machines")
def profile_archive(request, pk):
    """POST: archive (or restore) a profile; the default profile of a machine cannot be archived."""
    profile = get_object_or_404(MachineRateProfile, pk=pk)
    if request.method == "POST":
        def toggle():
            profile.is_active = not profile.is_active
            profile.full_clean()
            profile.save()
        run_action(request, toggle, success="Profile archived." if profile.is_active else "Profile restored.")
    return redirect("catalog:machine_list")


@capability_required("manage_machines")
def profile_delete(request, pk):
    """POST: delete a profile that no issued order, routing or default uses."""
    profile = get_object_or_404(MachineRateProfile, pk=pk)
    if request.method == "POST":
        def remove():
            if profile.is_default:
                raise ValidationError("The default profile of a machine cannot be deleted.")
            try:
                profile.delete()
            except ProtectedError:
                raise ValidationError("This profile is used by a routing or an order; archive it instead.")
        run_action(request, remove, success="Profile deleted.")
    return redirect("catalog:machine_list")
