"""Format workflow: calibration, release, versioning, estimated consumables."""
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from catalog.models import MaterialRate
from core.audit import log_action
from core.models import AuditLog
from planning.engine import CalculationError, plan_order
from planning.engine.calibration import (calibration_flag, compare_with_expected, floor_tenth,
                                         max_feasible_overlap)
from planning.engine.consumables import CONSUMABLES, estimate_rate
from planning.engine.geometry import body_areas, flan_layout, flan_size
from planning.engine.nesting import flan_positions
from planning.services import _sheet_in, build_rate_set, to_format_in

from .models import CalibrationRecord, CanFormat, FormatConsumable

COPY_EXCLUDED = {"id", "status", "version", "previous_version", "created_by", "created_at",
                 "yield_confirmation", "yield_confirmed_by", "yield_confirmed_at"}


def builder_geometry(sheet, d, h, w, web=Decimal(0), n_cal=None, with_pieces=True):
    """Live computation of the format builder: flan size, geometric yield, calibration flag, maximum
    overlap and the mini nesting preview. Pure computation, nothing is saved."""
    d, h, w, web = (Decimal(str(v)) for v in (d, h, w, web))
    sh = _sheet_in(sheet)
    wf, hf = flan_size(d, h, w)
    lay = flan_layout(sh.W, sh.L, wf, hf, web)
    flag = calibration_flag(lay.n_geo, n_cal)
    n = n_cal or lay.n_geo
    out = {"flan_width_mm": wf, "flan_height_mm": hf, "n_geo": lay.n_geo, "n_cal": n_cal, "flag": flag,
           "cols": lay.cols, "rows": lay.rows, "rotated": lay.swap,
           "sheet": {"W": sh.W, "L": sh.L, "t": sh.t}, "max_overlap_mm": None, "max_overlap_step_mm": None}
    if n_cal:
        wmax = max_feasible_overlap(d, h, n_cal, sh.W, sh.L, web)
        out["max_overlap_mm"] = wmax
        out["max_overlap_step_mm"] = floor_tenth(wmax) if wmax is not None else None
    if lay.n_geo:
        areas = body_areas(n, d, h, w, web, sh)
        out["loss"] = {k: areas[k] / areas["sheet"] * 100 for k in ("net", "seam", "trim")}
        if with_pieces:
            out["pieces"] = flan_positions(sh, lay, wf, hf, web, n)
    return out


def geometric_check(fmt):
    """N_geo vs N_cal of a stored format (no drawing data)."""
    return builder_geometry(fmt.sheet, fmt.diameter_mm, fmt.height_mm, fmt.seam_overlap_mm, fmt.web_mm,
                            fmt.calibrated_flans_per_sheet, with_pieces=False)


@transaction.atomic
def run_calibration(fmt, user=None):
    """Run the engine in calibration mode on the record's reference quantity and compare with the
    printed values (expected / tolerance keyed by BOM code, e.g. SHEETS, N2, PALLET)."""
    record = fmt.calibration
    rates = build_rate_set(None, fmt)
    try:
        result = plan_order(to_format_in(fmt), record.reference_quantity, Decimal(0), "straight",
                            "calibration", None, rates)
    except CalculationError as exc:
        record.differences, record.result = {"error": str(exc)}, CalibrationRecord.Result.FAIL
    else:
        totals = {l.code: l.total for l in result.bom_lines}
        table, passed = compare_with_expected(totals, record.expected, record.tolerance)
        passed = passed and not result.has_errors
        record.differences = table
        record.result = CalibrationRecord.Result.PASS if passed else CalibrationRecord.Result.FAIL
    record.last_run_at = timezone.now()
    record.save()
    log_action(AuditLog.Action.CALCULATE, "formats", fmt, user=user, detail={"calibration": record.result})
    return record


def confirm_geometric_yield(fmt, text, user):
    """Written confirmation by the Methods Engineer (alternative to a passing calibration)."""
    fmt.yield_confirmation, fmt.yield_confirmed_by, fmt.yield_confirmed_at = text, user, timezone.now()
    fmt.save()
    return fmt


@transaction.atomic
def release_format(fmt, user=None):
    """Calibrate (when a record exists) then release; the pre_save gate refuses a failed check
    without written confirmation."""
    if hasattr(fmt, "calibration"):
        run_calibration(fmt, user)
    fmt.status = CanFormat.Status.RELEASED
    fmt.save()
    return fmt


@transaction.atomic
def create_new_version(fmt, user=None):
    """Editing a released format = a new draft version; consumables, routing, confirmations and
    the calibration record are copied by the post_save signal."""
    if fmt.status != CanFormat.Status.RELEASED:
        raise ValidationError("Only a released format needs a new version.")
    latest = CanFormat.objects.filter(code=fmt.code).order_by("-version").first()
    data = {f.attname: getattr(fmt, f.attname) for f in CanFormat._meta.concrete_fields if f.name not in COPY_EXCLUDED}
    data.update(version=latest.version + 1, previous_version=fmt, status=CanFormat.Status.DRAFT, created_by=user)
    return CanFormat.objects.create(**data)


@transaction.atomic
def propose_estimated_consumables(fmt):
    """Estimated mode: create per-can rates from the linear model of FS §10.4 (±10 % badge).
    Existing measured rates are never overwritten."""
    for code in CONSUMABLES:
        material = MaterialRate.objects.filter(code=code).order_by("-effective_from").first()
        if material is None:
            raise ValidationError(f"Rate item {code} does not exist in the rate library.")
        FormatConsumable.objects.get_or_create(
            can_format=fmt, material=material,
            defaults={"rate_per_can": estimate_rate(code, Decimal(str(fmt.height_mm))).quantize(Decimal("0.000001")),
                      "source": FormatConsumable.Source.ESTIMATED, "model_error_pct": CONSUMABLES[code][3][2]})
    fmt.consumable_mode = CanFormat.ConsumableMode.ESTIMATED
    fmt.save()
    return fmt.consumables.all()
