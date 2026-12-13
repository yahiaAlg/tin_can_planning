"""Routing order, rate profiles and line check of the three machines (FS §7.8, Req. §14.8).

MachineSpec.limits keys (ranges are [min, max]):
  HL1200 : coil_width_mm, sheet_length_mm, thickness_mm
  MS4    : piece_short_mm, piece_long_mm, thickness_mm, print_area_mm [short, long]
  SGS120 : sheet_width_mm, sheet_length_mm, thickness_mm, diameter_mm, blank_height_mm, strips
Speeds come only from rate profiles (`ProfileIn`)."""
from decimal import Decimal as D

from .types import CalculationError, LineCheckOut, Warn

FIXED_ROUTING = ("coil_cut", "coat", "print", "flan_cut", "weld", "powder", "seam")
HL, MS4, SGS = "HL1200", "MS4", "SGS120"


def validate_routing(stages, supply="coil"):
    """Rule 18.1.11: the order never changes; `bundle` supply skips step 1 only (the stored routing keeps it)."""
    stages = tuple(stages)
    if stages != FIXED_ROUTING and not (supply == "bundle" and stages == FIXED_ROUTING[1:]):
        raise CalculationError(
            "W-ORDER-SEQ", "routing must be coil cut, coat, print, flan cut, weld, powder, seam; "
                           "coating or printing cannot precede the coil cut, nor the flan cut precede printing.")


def _rng(limits, key):
    v = limits.get(key)
    return (D(str(v[0])), D(str(v[1]))) if v else None


def _in(x, rng):
    return rng is None or rng[0] <= x <= rng[1]


def _bounds(pairs):
    return {k: (r[0] if r else None) for k, r in pairs}, {k: (r[1] if r else None) for k, r in pairs}


def profile_rate(profile, n_cols, length_mm):
    """r = min(S_max/60, k/n_str, 1000·v/L) in sheets/min over the limits the profile defines; None if none."""
    if profile is None:
        return None
    cands = []
    if profile.max_sheets_per_hour:
        cands.append(D(str(profile.max_sheets_per_hour)) / 60)
    if profile.strokes_per_min:
        n_str = n_cols if profile.strokes_mode == "derived" else (profile.strokes_per_sheet or 0)
        if n_str:
            cands.append(D(str(profile.strokes_per_min)) / D(max(n_str, 1)))
    if profile.line_speed_m_min and length_mm:
        cands.append(D(1000) * D(str(profile.line_speed_m_min)) / D(str(length_mm)))
    return min(cands) if cands else None


def resolve_profile(machine, rates, fmt, options):
    """Order selection > routing default > machine default profile."""
    if options is not None and machine in options.profiles:
        return options.profiles[machine]
    if machine in fmt.profiles:
        return fmt.profiles[machine]
    m = rates.machines.get(machine)
    return m.default_profile if m else None


def machine_rates(profiles, n_cols, length_mm):
    """{machine: sheets/min or None} from the selected profiles."""
    return {m: profile_rate(p, n_cols, length_mm) for m, p in profiles.items()}


def line_check(fmt, rates, sheet, supply, trim_mm, wf, hf, n_cols, n_rows, n_sheets, profiles, extra_ms_sheets=0):
    """Return (checks, warnings, hours per machine, rates per machine). LIM-1 and the Hengli hours are skipped
    for `bundle` supply. A supplier confirmation clears a warning (rule 18.1.12). `extra_ms_sheets` are the end
    sheets varnished on the MetalStar 4 (their hours are added, FS §11.4)."""
    checks, warns = [], []
    sh = sheet
    r = machine_rates(profiles, n_cols, sh.L)
    hours = {m: None for m in (HL, MS4, SGS)}
    for m, rate in r.items():
        if rate:
            n = n_sheets + (extra_ms_sheets if m == MS4 else 0)
            hours[m] = n / (60 * rate)
    if supply == "bundle":
        hours[HL] = None

    def add(machine, code, wcode, value, lo, hi, ok, msg, hrs=None):
        conf = rates.confirmations.get(machine)
        if ok:
            result, text = "ok", None
        elif conf:
            result, text = "ok", conf
        else:
            result, text = "warning", None
            warns.append(Warn(wcode, "warning", msg, {"machine": machine, "value": value}))
        checks.append(LineCheckOut(machine, code, value, lo, hi, result, text, hrs, profiles.get(machine)))

    hl, ms, sgs = rates.machines.get(HL), rates.machines.get(MS4), rates.machines.get(SGS)
    if hl and supply == "coil":
        lim = hl.limits
        wr, lr, tr = _rng(lim, "coil_width_mm"), _rng(lim, "sheet_length_mm"), _rng(lim, "thickness_mm")
        coil_w = sh.W + trim_mm
        ok = _in(coil_w, wr) and _in(sh.L, lr) and _in(sh.t, tr)
        lo, hi = _bounds([("coil_width_mm", wr), ("length_mm", lr), ("thickness_mm", tr)])
        add(HL, "LIM-1", "W-LINE-HL-SHEET",
            {"coil_width_mm": coil_w, "width_margin_mm": trim_mm, "length_mm": sh.L, "thickness_mm": sh.t},
            lo, hi, ok, "Coil width (sheet width + margin), sheet length or thickness outside the HL-1200BS3 range.",
            hours[HL])
    if ms:
        lim = ms.limits
        ps, pl, tr = _rng(lim, "piece_short_mm"), _rng(lim, "piece_long_mm"), _rng(lim, "thickness_mm")
        pa = lim.get("print_area_mm")
        short, long_ = min(sh.W, sh.L), max(sh.W, sh.L)
        ok = _in(short, ps) and _in(long_, pl) and _in(sh.t, tr)
        if pa:
            ok = ok and short <= D(str(pa[0])) and long_ <= D(str(pa[1]))
        lo, hi = _bounds([("short_mm", ps), ("long_mm", pl), ("thickness_mm", tr)])
        add(MS4, "LIM-2", "W-LINE-MS-SHEET", {"short_mm": short, "long_mm": long_, "thickness_mm": sh.t},
            lo, hi, ok, "Sheet outside the MetalStar 4 size, printable area or thickness range.", hours[MS4])
    if sgs:
        lim = sgs.limits
        wr, lr, tr = _rng(lim, "sheet_width_mm"), _rng(lim, "sheet_length_mm"), _rng(lim, "thickness_mm")
        ok = ((_in(sh.W, wr) and _in(sh.L, lr)) or (_in(sh.L, wr) and _in(sh.W, lr))) and _in(sh.t, tr)
        lo, hi = _bounds([("width_mm", wr), ("length_mm", lr), ("thickness_mm", tr)])
        add(SGS, "LIM-3", "W-LINE-SGS-SHEET", {"width_mm": sh.W, "length_mm": sh.L, "thickness_mm": sh.t},
            lo, hi, ok, "Sheet outside the SGS.120 width, length or thickness range.", hours[SGS])
        dr, hr, sr = _rng(lim, "diameter_mm"), _rng(lim, "blank_height_mm"), _rng(lim, "strips")
        ok = _in(fmt.d, dr) and _in(fmt.h, hr) and _in(D(n_rows), sr)
        lo, hi = _bounds([("diameter_mm", dr), ("blank_height_mm", hr), ("strips", sr)])
        add(SGS, "LIM-4", "W-LINE-SGS-BODY",
            {"diameter_mm": fmt.d, "blank_height_mm": fmt.h, "strips": n_rows, "strokes_per_sheet": n_cols},
            lo, hi, ok, "Diameter, height or number of strips outside the SGS.120 range.")
    # LIM-5: the slowest machine of the selected profiles versus the press (FS §7.8)
    rates_ok = {m: v for m, v in r.items() if v and not (m == HL and supply == "bundle")}
    r_ms = rates_ok.get(MS4)
    if r_ms is not None and len(rates_ok) > 1:
        slowest = min(rates_ok, key=rates_ok.get)
        limits_line = rates_ok[slowest] < r_ms
        value = {"slowest": slowest, "sheets_per_min": {m: v for m, v in rates_ok.items()},
                 "line_utilisation": min(rates_ok.values()) / r_ms}
        checks.append(LineCheckOut(slowest if limits_line else MS4, "LIM-5", value, {}, {},
                                   "info" if limits_line else "ok", None, None,
                                   profiles.get(slowest if limits_line else MS4)))
        if limits_line:
            warns.append(Warn("W-LINE-RATE", "info", f"{slowest} limits the line.", value))
    return checks, warns, hours, r
