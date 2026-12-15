from collections import Counter, defaultdict

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import ProtectedError, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render

from django.http import JsonResponse
from django.views.decorators.http import require_POST

from accounts.permissions import capability_required, has_capability
from core.sorting import table_queryset
from core.http import api_view, edit_object, error_messages, json_body, json_response, paginate, run_action
from planning.services import end_layout_report

from . import references as refs
from .forms import (EndSpecForm, MachineLimitFormSet, MachineRateProfileForm, MachineSpecForm, MaterialRateForm,
                    PSFCodeForm, limits_to_lines,
                    PSFFilterForm, RatePriceForm, ReferenceValueForm, SteelSheetForm)
from .models import (EndSpec, MachineRateProfile, MachineSpec, MaterialRate, PSFCode, ReferenceValue, SteelSheet)
from .signals import describe_psf


SHEET_SORT = {k: k for k in ("code", "nature", "grade", "thickness_mm", "width_mm", "length_mm", "mass_kg",
                             "default_supply", "coil_trim_mm", "coil_scrap_pct", "is_active")}
END_SORT = {"reference": "reference", "end_type": "end_type", "diameter_mm": "diameter_mm", "designation": "designation",
            "sheet": "sheet__code", "pieces_per_sheet_cal": "pieces_per_sheet_cal", "layout": "layout",
            "joint_compound_g_per_pc": "joint_compound_g_per_pc", "source": "source"}
RATE_SORT = {k: k for k in ("code", "designation", "rate_value", "rate_unit", "unit_price", "effective_from",
                            "effective_to", "status")}
PSF_SORT = {"code": "code", "family": "family", "sheet": "sheet__code", "nature": "nature", "ref_type": "ref_type",
            "cut_code": "cut_code", "phase": "phase", "execution": "execution", "description": "description"}
REFVALUE_SORT = {"code": "code", "label": "label", "parent": "parent__code", "group": "group", "extra": "extra",
                 "sort_order": "sort_order", "is_active": "is_active"}


# ---- Steel sheets (12.2) ------------------------------------------------------------------
@capability_required("view_reports")
def sheet_list(request):
    page = paginate(request, table_queryset(request, SteelSheet.objects.all(), SHEET_SORT))
    count = Counter((s.thickness_mm, s.width_mm, s.length_mm) for s in SteelSheet.objects.all())
    sheets = list(page.object_list)
    for s in sheets:
        s.is_duplicate = count[(s.thickness_mm, s.width_mm, s.length_mm)] > 1   # W-DUP-DIM badge
    return render(request, "catalog/sheet_list.html", {"sheets": sheets, "page": page})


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
    page = paginate(request, table_queryset(request, EndSpec.objects.select_related("sheet"), END_SORT))
    return render(request, "catalog/end_list.html", {
        "ends": page.object_list, "page": page, "layout_comparison": rows, "geometries": geometries})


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
    columns = dict(RATE_SORT)
    if not has_capability(request.user, "view_prices"):
        columns.pop("unit_price")                    # never order by a price the user cannot see
    groups = {c: [] for c in dict.fromkeys(r.get_category_display() for r in MaterialRate.objects.all())}
    page = paginate(request, table_queryset(request, MaterialRate.objects.all(), columns))
    for r in _hide_prices(list(page.object_list), request.user):
        groups[r.get_category_display()].append(r)   # the groups keep their order, the rows inside are sorted
    return render(request, "catalog/rate_list.html", {
        "groups": {c: rows for c, rows in groups.items() if rows}, "page": page})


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
    qs = table_queryset(request, qs, PSF_SORT)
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


def _machine_form(request, machine=None, success="Machine saved."):
    """Machine identity + limits as dynamic line items (formset): the server builds the `limits` JSON."""
    machine = machine or MachineSpec()
    lines, preserved = limits_to_lines(machine.limits)
    current = [l["parameter"] for l in lines]
    form = MachineSpecForm(request.POST or None, instance=machine)
    formset = MachineLimitFormSet(request.POST or None, initial=None if request.method == "POST" else lines,
                                  prefix="limits", current_params=current)
    if request.method == "POST":
        if form.is_valid() & formset.is_valid():
            try:
                with transaction.atomic():
                    obj = form.save(commit=False)
                    obj.limits = formset.to_limits(preserved)
                    obj.save()
            except ValidationError as exc:
                for msg in error_messages(exc):
                    form.add_error(None, msg)
            else:
                messages.success(request, success)
                return redirect("catalog:machine_list")
    return render(request, "catalog/machine_form.html", {"form": form, "formset": formset, "object": machine if machine.pk else None,
                                                         "preserved": preserved})


@capability_required("manage_machines")
def machine_create(request):
    return _machine_form(request, success="Machine created.")


@capability_required("manage_machines")
def machine_edit(request, pk):
    return _machine_form(request, get_object_or_404(MachineSpec, pk=pk), success="Machine updated.")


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


# ---- Value lists (« Listes de valeurs »): full CRUD of every list feeding the selects ----------------------
def _list_or_404(key):
    try:
        return refs.get_list(key)
    except KeyError:
        raise Http404("Unknown list")


def _manage_or_403(request, list_def):
    if not refs.can_manage(request.user, list_def):
        raise PermissionDenied


@capability_required("view_reports")
def list_index(request):
    rows = []
    for d in refs.LISTS.values():
        qs = ReferenceValue.objects.filter(list_key=d.key)
        rows.append({"def": d, "total": qs.count(), "active": qs.filter(is_active=True).count(),
                     "editable": refs.can_manage(request.user, d),
                     "roles": " · ".join(str(refs.CAPABILITY_LABELS[c]) for c in d.capabilities)})
    return render(request, "catalog/reflist_index.html", {"lists": rows, "system_enums": refs.SYSTEM_ENUMS})


@capability_required("view_reports")
def list_values(request, key):
    d = _list_or_404(key)
    show_all = request.GET.get("all") == "1"
    qs = ReferenceValue.objects.filter(list_key=key).select_related("parent")
    parent_filter = request.GET.get("parent", "")
    if d.has_parent and parent_filter.isdigit():
        qs = qs.filter(parent_id=int(parent_filter))
    if not show_all:
        qs = qs.filter(is_active=True)
    page = paginate(request, table_queryset(request, qs, REFVALUE_SORT))
    rows = list(page.object_list)
    for rv in rows:
        rv.used = d.usage(rv) + rv.children.count()
    parents = ReferenceValue.objects.filter(list_key=d.parent) if d.has_parent else []
    return render(request, "catalog/reflist_values.html", {
        "list": d, "rows": rows, "page": page, "show_all": show_all, "parents": parents, "parent_filter": parent_filter,
        "editable": refs.can_manage(request.user, d)})


@capability_required("view_reports")
def list_create(request, key):
    d = _list_or_404(key)
    _manage_or_403(request, d)
    initial = {}
    if d.has_parent and request.GET.get("parent", "").isdigit():
        initial["parent"] = int(request.GET["parent"])
    return edit_object(request, ReferenceValueForm, "catalog/reflist_form.html", ("catalog:list_values", key),
                       instance=ReferenceValue(list_key=key, **{"parent_id": initial.get("parent")} if initial else {}),
                       success="Value created.", form_kwargs={"list_def": d}, context={"list": d})


@capability_required("view_reports")
def list_edit(request, key, pk):
    d = _list_or_404(key)
    _manage_or_403(request, d)
    rv = get_object_or_404(ReferenceValue, pk=pk, list_key=key)
    return edit_object(request, ReferenceValueForm, "catalog/reflist_form.html", ("catalog:list_values", key),
                       instance=rv, success="Value updated.", form_kwargs={"list_def": d}, context={"list": d})


@require_POST
@capability_required("view_reports")
def list_toggle(request, key, pk):
    """Archive or restore a value: archived values leave the selects but stay readable on existing records."""
    d = _list_or_404(key)
    _manage_or_403(request, d)
    rv = get_object_or_404(ReferenceValue, pk=pk, list_key=key)

    def toggle():
        rv.is_active = not rv.is_active
        rv.full_clean()
        rv.save()
    run_action(request, toggle, success="Value archived." if rv.is_active else "Value restored.")
    return redirect("catalog:list_values", key)


@require_POST
@capability_required("view_reports")
def list_delete(request, key, pk):
    d = _list_or_404(key)
    _manage_or_403(request, d)
    rv = get_object_or_404(ReferenceValue, pk=pk, list_key=key)
    run_action(request, rv.delete, success="Value deleted.")
    return redirect("catalog:list_values", key)


@require_POST
def api_list_create(request, key):
    """POST /api/lists/<key>/ : quick-add of a value from a select (« + » button). JSON in, JSON out."""
    if not request.user.is_authenticated:
        return JsonResponse({"error": "Authentication required."}, status=401)
    d = _list_or_404(key)
    if not refs.can_manage(request.user, d):
        return JsonResponse({"error": "Permission denied."}, status=403)
    body = json_body(request)
    form = ReferenceValueForm(
        {"code": body.get("code", ""), "label": body.get("label", ""), "label_en": body.get("label_en", ""),
         "parent": body.get("parent") or "", "group": body.get("group", ""), "extra": body.get("extra", ""),
         "sort_order": body.get("sort_order") or 0, "is_active": "on"},
        instance=ReferenceValue(list_key=key), list_def=d)
    if "parent" in form.fields and body.get("parent_code"):
        parent = refs.values(d.parent).filter(code=body["parent_code"]).first()
        form.data = {**form.data, "parent": parent.pk if parent else ""}
    if not form.is_valid():
        return JsonResponse({"error": " ".join(m for errs in form.errors.values() for m in errs),
                             "fields": {k: list(v) for k, v in form.errors.items()}}, status=400)
    try:
        rv = form.save()
    except ValidationError as exc:
        return JsonResponse({"error": " ".join(exc.messages)}, status=400)
    return JsonResponse({"id": rv.pk, "code": rv.code, "label": refs.display(rv), "parent": rv.parent.code if rv.parent_id else "",
                         "group": rv.group, "extra": rv.extra, "option": (f"{rv.code} — {refs.display(rv)}"
                                                                          if d.code_in_label else refs.display(rv))}, status=201)
