"""Calibration helpers (FS §18.1.5, Req. §14.6)."""
from decimal import ROUND_FLOOR, Decimal as D

from .geometry import PI
from .rounding import iceil, ifloor


def max_feasible_overlap(d, h, n_cal, W, L, web=D(0)):
    """Largest overlap w for which N_cal flans fit, over both orientations; None if impossible."""
    best = None
    for A, B in ((W, L), (L, W)):
        rows = ifloor((B + web) / (h + web))
        if rows <= 0:
            continue
        n_x = iceil(D(n_cal) / rows)
        if n_x <= 0:
            continue
        w = (A + web) / n_x - web - PI * d
        if w >= 0 and (best is None or w > best):
            best = w
    return best


def floor_tenth(x):
    """Largest 0.1 mm step not above x (how the preset overlaps were chosen)."""
    return x.quantize(D("0.1"), rounding=ROUND_FLOOR)


def calibration_flag(n_geo, n_cal):
    if n_cal is None or n_geo == n_cal:
        return "ok"
    return "error" if n_geo < n_cal else "opportunity"


def compare_with_expected(bom_totals, expected, tolerance):
    """Per-item differences between computed and printed values -> (table, passed)."""
    table, passed = {}, True
    for code, exp in expected.items():
        exp = D(str(exp))
        got = bom_totals.get(code)
        tol = D(str(tolerance.get(code, 0)))
        diff = None if got is None else got - exp
        ok = diff is not None and abs(diff) <= tol
        passed &= ok
        table[code] = {"expected": str(exp), "computed": None if got is None else str(got),
                       "difference": None if diff is None else str(diff), "tolerance": str(tol), "ok": ok}
    return table, passed
