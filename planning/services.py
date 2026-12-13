"""Database <-> engine glue and order workflow (calculate, issue, approve, cancel, close, export)."""
import csv
import io
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from catalog.models import EndSpec, MachineRateProfile, MachineSpec, MaterialRate
from core.audit import log_action
from core.common import DEFAULT_STEEL_DENSITY
from core.models import AuditLog, SystemSetting

from .engine import CalculationError, plan_order
from .engine.ends import layout_comparison
from .engine.serialize import jsonable
from .engine.types import (EndIn, FormatIn, MachineIn, OrderOptions, PrintIn, ProfileIn, RateSet, SheetIn, Warn)
from .models import BOMLine, LineCheck, LossBreakdown, OrderApproval, ProductionOrder

A = AuditLog.Action
CONSUMABLE_CODES = ("N2", "SEAM_VARNISH", "POWDER", "CU_WIRE")
Q6 = Decimal("0.000001")


def _d(v):
    """Decimal from any stored/typed number (instances not yet reloaded may hold int or float)."""
    return None if v is None else Decimal(str(v))


# ---- DB -> engine inputs ------------------------------------------------------------------
def _sheet_in(s):
    return SheetIn(s.code, _d(s.thickness_mm), _d(s.width_mm), _d(s.length_mm),
                   getattr(s, "default_supply", None) or "coil", _d(getattr(s, "coil_trim_mm", None)) or Decimal(0),
                   _d(getattr(s, "coil_scrap_pct", None)))


def profile_in(p):
    """MachineRateProfile -> engine input (None stays None)."""
    if p is None:
        return None
    return ProfileIn(p.pk, p.machine.code, p.label, _d(p.max_sheets_per_hour), _d(p.strokes_per_min),
                     p.strokes_per_sheet_mode, p.strokes_per_sheet, _d(p.line_speed_m_min), p.source)


def _end_in(e):
    coatings = tuple(sorted(e.end_coatings.values_list("code", flat=True))) if e.pk else ()
    return EndIn(e.reference, _d(e.diameter_mm), _sheet_in(e.sheet), _d(e.blank_diameter_mm),
                 e.pieces_per_sheet_cal, _d(e.joint_compound_g_per_pc), e.source, coatings)


def to_format_in(f):
    cons = {c.material.code: c for c in f.consumables.select_related("material")}
    return FormatIn(
        code=f.code, d=_d(f.diameter_mm), h=_d(f.height_mm), sheet=_sheet_in(f.sheet), w=_d(f.seam_overlap_mm),
        web=_d(f.web_mm), n_cal=f.calibrated_flans_per_sheet,
        cans_per_pallet=f.cans_per_pallet, pads_per_pallet=f.pads_per_pallet,
        bottom_end=_end_in(f.bottom_end), top_lid=_end_in(f.top_lid), consumable_mode=f.consumable_mode,
        consumable_rates={k: _d(c.rate_per_can) for k, c in cons.items()},
        consumable_sources={k: c.source for k, c in cons.items()},
        routing=tuple(f.routing.order_by("seq").values_list("stage", flat=True)),
        profiles={st.machine.code: profile_in(st.rate_profile)
                  for st in f.routing.select_related("machine", "rate_profile__machine")
                  if st.machine_id and st.rate_profile_id},
    )


def order_options(order):
    """Order selections (FS §13.1) -> engine options. Profiles are looked up by id: only active profiles of the
    machine they are filed under are accepted (the model's clean() enforces it on input)."""
    profiles = {}
    for code, pid in (order.rate_profiles or {}).items():
        p = MachineRateProfile.objects.select_related("machine").filter(pk=pid, machine__code=code).first()
        if p is not None:
            profiles[code] = profile_in(p)
    return OrderOptions(
        supply_form=order.supply_form or None, coil_trim_mm=_d(order.coil_trim_mm),
        bottom_end_source=order.bottom_end_source or None, top_lid_source=order.top_lid_source or None,
        profiles=profiles)


def build_options(supply_form="", coil_trim_mm=None, bottom_end_source="", top_lid_source="", rate_profiles=None):
    """Validated order selections from raw values (API). Only library values are accepted (rule 18.1.18);
    raises ValueError with a message the API returns as a 400."""
    PO = ProductionOrder
    for label, value, allowed in (("supply_form", supply_form, PO.SupplyForm.values),
                                  ("bottom_end_source", bottom_end_source, PO.EndSource.values),
                                  ("top_lid_source", top_lid_source, PO.EndSource.values)):
        if value and value not in allowed:
            raise ValueError(f"invalid {label}")
    trim = None if coil_trim_mm in (None, "") else _d(coil_trim_mm)
    if trim is not None and trim < 0:
        raise ValueError("coil_trim_mm must not be negative")
    profiles = {}
    for code, pid in (rate_profiles or {}).items():
        p = MachineRateProfile.objects.select_related("machine").filter(
            pk=pid if str(pid).isdigit() else 0, machine__code=code, is_active=True).first()
        if p is None:
            raise ValueError(f"rate_profiles.{code}: not an active profile of this machine")
        profiles[code] = profile_in(p)
    return OrderOptions(supply_form or None, trim, bottom_end_source or None, top_lid_source or None, profiles)


def to_print_in(p):
    if p is None:
        return None
    return PrintIn(
        ink_rate_g_m2=_d(p.ink_rate_g_per_m2), ink_count=p.ink_count, has_overprint=p.has_overprint,
        seam_exclusion_mm=_d(p.seam_exclusion_mm),
        exclusion={"internal": p.exclusion_internal, "external": p.exclusion_external,
                   "ink": p.exclusion_ink, "overprint": p.exclusion_overprint},
        waste_pct={"internal": _d(p.waste_internal_pct), "external": _d(p.waste_external_pct),
                   "ink": _d(p.waste_ink_pct), "overprint": _d(p.waste_overprint_pct)},
    )


def rates_in_force(on_date=None):
    """{code: MaterialRate} effective on `on_date` (latest start wins)."""
    on_date = on_date or timezone.localdate()
    out = {}
    qs = MaterialRate.objects.filter(effective_from__lte=on_date).order_by("effective_from")
    for r in qs:
        if r.effective_to is None or r.effective_to >= on_date:
            out[r.code] = r
    return out


def build_rate_set(on_date=None, can_format=None):
    rates = rates_in_force(on_date)
    prices = {c: _d(r.unit_price) for c, r in rates.items() if r.unit_price is not None}
    machines = {m.code: MachineIn(m.code, m.limits, profile_in(m.default_profile))
                for m in MachineSpec.objects.prefetch_related("profiles")}
    confirmations = {}
    if can_format is not None:
        confirmations = {sc.machine.code: sc.text
                         for sc in can_format.supplier_confirmations.select_related("machine")}
    kwargs = {}
    for key, setting in (("strap_m_per_pallet", "strap_m_per_pallet"), ("film_g_per_pallet", "film_g_per_pallet")):
        v = SystemSetting.get_decimal(setting)
        if v is not None:
            kwargs[key] = v
    return RateSet(
        density=SystemSetting.get_decimal("steel_density_kg_m3", DEFAULT_STEEL_DENSITY),
        coating_g_m2={c: _d(r.rate_value) for c, r in rates.items()
                      if r.category == MaterialRate.Category.COATING and r.rate_value is not None},
        unit_prices=prices,
        currency=next((r.currency for r in rates.values() if r.unit_price is not None), None),
        approval_threshold_pct=SystemSetting.get_decimal("approval_threshold_pct"),
        machines=machines, confirmations=confirmations,
        versions={c: {"id": r.pk, "effective_from": r.effective_from, "rate_value": r.rate_value,
                      "unit_price": r.unit_price} for c, r in rates.items()},
        **kwargs,
    )


# ---- Stateless calculation ----------------------------------------------------------------
def preview_plan(can_format, quantity, tolerance_pct=0, layout="straight", rounding_mode="calibration",
                 print_spec=None, on_date=None, options=None):
    """`POST /api/calc/preview/`: nothing is saved."""
    rates = build_rate_set(on_date, can_format)
    result = plan_order(to_format_in(can_format), quantity, _d(tolerance_pct), layout, rounding_mode,
                        to_print_in(print_spec), rates, options=options)
    if can_format.sheet.find_duplicates().exists():
        result.warnings.append(Warn("W-DUP-DIM", "warning", "Another sheet has the same dimensions."))
    return result, rates


def end_layout_report(web=Decimal(0), geometry=False):
    """Straight vs staggered comparison for every end (layout comparison report / panel)."""
    rho = SystemSetting.get_decimal("steel_density_kg_m3", DEFAULT_STEEL_DENSITY)
    return [layout_comparison(_end_in(e), web, rho, with_geometry=geometry)
            for e in EndSpec.objects.select_related("sheet")]


# ---- Persisted calculation ----------------------------------------------------------------
def _q(v):
    return None if v is None else Decimal(v).quantize(Q6)


def _profile_values(profile_ids):
    """Full values of the profiles an order used, stored with it (rule 18.1.17)."""
    out = {}
    for m, ref in profile_ids.items():
        p = MachineRateProfile.objects.filter(pk=ref["id"]).first() if ref.get("id") else None
        if p is not None:
            out[m] = {"id": p.pk, "label": p.label, "max_sheets_per_hour": p.max_sheets_per_hour,
                      "strokes_per_min": p.strokes_per_min, "strokes_per_sheet_mode": p.strokes_per_sheet_mode,
                      "strokes_per_sheet": p.strokes_per_sheet, "line_speed_m_min": p.line_speed_m_min,
                      "source": p.source}
    return out


def _inputs_snapshot(order, rates, summary):
    f, p = order.can_format, order.print_spec
    sh = f.sheet
    return jsonable({
        "format": {"id": f.pk, "code": f.code, "version": f.version, "diameter_mm": f.diameter_mm,
                   "height_mm": f.height_mm, "seam_overlap_mm": f.seam_overlap_mm, "web_mm": f.web_mm,
                   "calibrated_flans_per_sheet": f.calibrated_flans_per_sheet,
                   "sheet": str(sh), "cans_per_pallet": f.cans_per_pallet, "pads_per_pallet": f.pads_per_pallet},
        "steel": {"supply_form": summary["supply_form"], "sheet_default_supply": sh.default_supply,
                  "coil_trim_mm": summary["coil_trim_mm"], "sheet_coil_trim_mm": sh.coil_trim_mm,
                  "coil_scrap_pct": summary["coil_scrap_pct"], "coil_width_mm": summary["coil_width_mm"]},
        "ends": {"sources": summary["end_sources"],
                 "coatings": {"bottom_end": sorted(f.bottom_end.end_coatings.values_list("code", flat=True)),
                              "top_lid": sorted(f.top_lid.end_coatings.values_list("code", flat=True))}},
        "rate_profiles": _profile_values(summary["profiles"]),
        "quantity": order.quantity, "scrap_tolerance_pct": order.scrap_tolerance_pct,
        "nesting_layout": order.nesting_layout, "rounding_mode": order.rounding_mode,
        "print_spec": None if p is None else {f_.name: getattr(p, f_.name) for f_ in p._meta.concrete_fields},
        "density": rates.density, "calculated_on": timezone.localdate(),
    })


@transaction.atomic
def calculate_order(order, user=None):
    """Run the engine, replace BOM / loss / line-check rows and store the snapshot (draft or calculated only)."""
    if order.status not in (ProductionOrder.Status.DRAFT, ProductionOrder.Status.CALCULATED):
        raise ValidationError("Only draft or calculated orders can be calculated.")
    result, rates = preview_plan(order.can_format, order.quantity, order.scrap_tolerance_pct,
                                 order.nesting_layout, order.rounding_mode, order.print_spec,
                                 options=order_options(order))
    errors = [w for w in result.warnings if w.level == "error"]
    if errors:
        raise CalculationError(errors[0].code, errors[0].message)

    order.bom_lines.all().delete()
    order.loss_breakdowns.all().delete()
    order.line_checks.all().delete()
    machines = {m.code: m for m in MachineSpec.objects.all()}
    BOMLine.objects.bulk_create([BOMLine(
        production_order=order, line_no=l.line_no, code=l.code, designation=l.designation, level=l.level,
        theoretical_qty=_q(l.theoretical), loss_qty=_q(l.loss), total_qty=_q(l.total), unit=l.unit,
        unit_price=_q(l.unit_price), amount=_q(l.amount), formula_id=l.formula_id, trail=jsonable(l.trail),
    ) for l in result.bom_lines])
    LossBreakdown.objects.bulk_create([LossBreakdown(
        production_order=order, part=x.part, sheet_area_mm2=_q(x.sheet_area_mm2), net_mm2=_q(x.net_mm2),
        seam_mm2=_q(x.seam_mm2), skeleton_mm2=_q(x.skeleton_mm2), margin_mm2=_q(x.margin_mm2),
        trim_mm2=_q(x.trim_mm2), net_kg=_q(x.net_kg), seam_kg=_q(x.seam_kg), skeleton_kg=_q(x.skeleton_kg),
        margin_kg=_q(x.margin_kg), trim_kg=_q(x.trim_kg), coil_kg=_q(x.coil_kg), pieces_per_sheet=x.pieces_per_sheet,
        n_geo=x.n_geo, n_cal=x.n_cal, calibration_flag=x.calibration_flag,
    ) for x in result.loss_breakdown])
    first_row = set()
    rows = []
    for c in result.line_checks:
        rows.append(LineCheck(
            production_order=order, machine=machines[c.machine], check_code=c.check_code,
            value=jsonable(c.value), limit_min=jsonable(c.limit_min), limit_max=jsonable(c.limit_max),
            result=c.result, supplier_confirmation=c.supplier_confirmation,
            hours=_q(c.hours) if c.machine not in first_row and c.hours is not None else None,
            rate_profile_id=c.profile.id if c.profile is not None else None))
        if c.hours is not None:
            first_row.add(c.machine)
    LineCheck.objects.bulk_create(rows)

    order.frozen_inputs = _inputs_snapshot(order, rates, result.summary)
    order.frozen_results = jsonable({"summary": result.summary, "cost": result.cost,
                                     "warnings": [jsonable(w) for w in result.warnings],   # dataclass -> dict (a bare list would be stored as repr strings)
                                     "nesting": result.nesting_geometry})
    order.rate_versions = jsonable(rates.versions)
    if order.status == ProductionOrder.Status.DRAFT:
        order.status = ProductionOrder.Status.CALCULATED
    order.save()
    log_action(A.CALCULATE, "planning", order, user=user,
               detail={"warnings": [w.code for w in result.warnings], "sheets": result.summary["sheets"]})
    return result


@transaction.atomic
def issue_order(order, user=None):
    """Calculated -> issued (or pending approval when the tolerance exceeds the threshold);
    pending approval -> issued once an approval is granted."""
    S = ProductionOrder.Status
    if order.status == S.CALCULATED:
        result = calculate_order(order, user)           # refresh with the rates in force today
        if result.summary["requires_approval"]:
            order.status = S.PENDING_APPROVAL
            order.save()
            return order
    elif order.status != S.PENDING_APPROVAL:
        raise ValidationError("Only calculated or approved orders can be issued.")
    order.status = S.ISSUED
    order.save()
    return order


@transaction.atomic
def decide_approval(approval, decision, comment="", user=None):
    """Manager / Admin decision; a rejection returns the order to draft (signal)."""
    approval.decision = decision
    approval.comment = comment
    approval.approved_by = user
    approval.save()
    return approval


@transaction.atomic
def cancel_order(order, reason="", user=None):
    order.status = ProductionOrder.Status.CANCELLED
    order.cancel_reason = reason
    order.save()
    return order


@transaction.atomic
def close_order(order, actuals, user=None):
    """Store actual consumption ({bom code: quantity}) and close the order."""
    order.actuals = jsonable(actuals)
    order.status = ProductionOrder.Status.CLOSED
    order.save()
    return order


COIL_ACTUAL = "STEEL_COIL_TOTAL"       # closure entry of a coil order: coil consumed, next to the sheet kg


def planned_coil_kg(order, lines=None):
    """Planned coil mass of a coil order (lines 2 + 2d of the BOM); None for bundle supply."""
    if ((order.frozen_results or {}).get("summary") or {}).get("supply_form") != "coil":
        return None
    lines = order.bom_lines.all() if lines is None else lines
    return sum((l.total_qty for l in lines if l.code in ("STEEL", "STEEL_COIL")), Decimal(0))


def bom_variance(order):
    """Actual vs theoretical BOM quantity per code (Req. §11.5)."""
    out = []
    actuals, lines = order.actuals or {}, list(order.bom_lines.all())

    def add(code, planned, unit):
        if code in actuals:
            actual = Decimal(str(actuals[code]))
            out.append({"code": code, "planned": planned, "actual": actual, "variance": actual - planned, "unit": unit})

    coil = planned_coil_kg(order, lines)
    for line in lines:
        add(line.code, line.total_qty, line.unit)
        if line.code == "STEEL" and coil is not None:
            add(COIL_ACTUAL, coil, line.unit)
    return out


def bom_csv(order, user=None):
    """CSV export of the BOM (FS §16.3); the export is written to the audit log."""
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["code", "designation", "theoretical", "loss", "total", "unit", "unit_price", "amount"])
    for l in order.bom_lines.all():
        w.writerow([l.code, l.designation, l.theoretical_qty, l.loss_qty, l.total_qty, l.unit,
                    "" if l.unit_price is None else l.unit_price, "" if l.amount is None else l.amount])
    log_action(A.EXPORT, "planning", order, user=user, detail={"format": "csv"})
    return buf.getvalue()


def line_check_summary(order):
    """Rows for the line-check card of the order screen."""
    return list(order.line_checks.select_related("machine", "rate_profile"))
