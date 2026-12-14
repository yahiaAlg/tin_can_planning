"""plan_order: pure, deterministic calculation of a production order (Req. §14.3-14.4)."""
from dataclasses import replace
from decimal import Decimal as D

from . import calibration, coating, consumables, costing, ends, lines, nesting, packaging
from .geometry import PI, area_to_kg, body_areas, flan_layout, flan_size, sheet_mass
from .rounding import apply_mode, iceil
from .types import BomLineOut, CalculationError, LossOut, OrderOptions, PlanResult, Warn

COATINGS = (  # code, designation, flag key, level
    ("COAT_INT_WHITE", "Internal white varnish (Vernis blanc intérieur)", "internal", 5),
    ("COAT_EXT_WHITE", "External white base coat (Couche blanc extérieur)", "external", 4),
    ("COAT_OVERPRINT", "Overprint varnish (Vernis sur impression)", "overprint", 3),
)


class _Bom:
    def __init__(self, mode):
        self.mode, self.alt = mode, ("calibration" if mode == "purchasing" else "purchasing")
        self.lines, self.round_diff = [], []

    def add(self, code, designation, level, theo, loss, unit, formula, trail=None, rounded=True):
        raw = theo + loss
        total = apply_mode(self.mode, raw) if rounded else raw
        if rounded and apply_mode(self.alt, raw) != total:
            self.round_diff.append(code)
        self.lines.append(BomLineOut(len(self.lines) + 1, code, designation, level, theo, loss, total,
                                     unit, formula_id=formula, trail=trail or {}))
        return self.lines[-1]


def _coil_mass(sheet_kg, supply, width, trim_mm, scrap_pct):
    """Coil steel to buy for `sheet_kg` of sheets (FS §7.2); bundles are bought as sheets."""
    if supply != "coil":
        return sheet_kg
    sigma = D(scrap_pct or 0) / 100
    return sheet_kg / (1 - sigma) * (width + trim_mm) / width


def _end_loss(part, end, Q_end, layout, web, rho, warnings):
    sh = end.sheet
    n_geo = nesting.best_count(sh.W, sh.L, end.blank, web, layout)
    if n_geo == 0:
        raise CalculationError("W-NOFIT", f"End {end.reference} does not fit on its sheet.")
    if layout == "staggered" and n_geo < nesting.best_count(sh.W, sh.L, end.blank, web, "straight"):
        raise CalculationError("W-INTERNAL", "Hexagonal count below straight count.")
    N = end.pieces_cal or n_geo
    area = sh.W * sh.L
    split = nesting.circle_split(N, end.blank, web, layout, area)
    n_sheets = Q_end / N
    kg = lambda a: area_to_kg(a * n_sheets, sh.t, rho)
    flag = calibration.calibration_flag(n_geo, end.pieces_cal)
    if flag == "error":
        warnings.append(Warn("W-CAL-ERR", "error", f"{end.reference}: calibrated count {end.pieces_cal} > geometric {n_geo}."))
    loss = LossOut(part, area, split["circle"], D(0), split["skeleton"], split["margin"], D(0),
                   kg(split["circle"]), D(0), kg(split["skeleton"]), kg(split["margin"]), D(0),
                   N, n_geo, end.pieces_cal, flag)
    pts, cell = nesting.circle_layout(sh.W, sh.L, end.blank, web, layout)
    geom = {"sheet": {"W": sh.W, "L": sh.L, "t": sh.t}, "layout": f"circles_{layout}", "cell": cell,
            "reference": end.reference, "diameter": end.blank,
            "pieces": [{"id": i + 1, "cx": x, "cy": y, "r": end.blank / 2} for i, (x, y) in enumerate(pts[:N])],
            # positions that fit on the sheet but are not used because the calibrated count is lower (drawn faded)
            "spare": [{"cx": x, "cy": y, "r": end.blank / 2} for x, y in pts[N:]],
            "loss": {"skeleton_pct": split["skeleton"] / area * 100, "margin_pct": split["margin"] / area * 100}}
    return loss, geom


def plan_order(fmt, quantity, tolerance_pct, layout, rounding_mode, print_spec, rates,
               scrap_recovery_share=D(0), end_tolerance_pct=D(0), options=None):
    """Pure function: no database access. Raises CalculationError for blocking conditions.
    `options` carries the order selections (supply form, width margin, end sources, rate profiles)."""
    Q, tau = D(quantity), D(tolerance_pct) / 100
    rho, sh = rates.density, fmt.sheet
    opt = options or OrderOptions()
    supply = opt.supply_form or sh.supply
    trim_mm = D(opt.coil_trim_mm) if opt.coil_trim_mm is not None else D(sh.coil_trim_mm or 0)
    sigma = D(sh.coil_scrap_pct) / 100 if sh.coil_scrap_pct else D(0)
    lines.validate_routing(fmt.routing, supply)
    warnings = []
    end_bottom = replace(fmt.bottom_end, source=opt.bottom_end_source or fmt.bottom_end.source)
    end_lid = replace(fmt.top_lid, source=opt.top_lid_source or fmt.top_lid.source)

    # 1. Effective flans per sheet --------------------------------------------------------
    wf, hf = flan_size(fmt.d, fmt.h, fmt.w)
    lay = flan_layout(sh.W, sh.L, wf, hf, fmt.web)
    if lay.n_geo == 0:
        raise CalculationError("W-NOFIT", f"A flan of {wf:.1f} × {hf} mm fits the sheet in neither orientation.")
    N = fmt.n_cal or lay.n_geo
    cols = lay.cols
    rows = iceil(D(N) / cols)
    flag = calibration.calibration_flag(lay.n_geo, fmt.n_cal)
    if flag == "error":
        wmax = calibration.max_feasible_overlap(fmt.d, fmt.h, fmt.n_cal, sh.W, sh.L, fmt.web)
        warnings.append(Warn("W-CAL-ERR", "error",
                             f"Calibrated yield {fmt.n_cal} is impossible (geometric {lay.n_geo}); "
                             f"maximum overlap {wmax:.2f} mm." if wmax is not None else
                             f"Calibrated yield {fmt.n_cal} is impossible (geometric {lay.n_geo}).",
                             {"n_geo": lay.n_geo, "n_cal": fmt.n_cal, "w_max": wmax}))
    elif flag == "opportunity":
        warnings.append(Warn("W-CAL-OPP", "info", f"{lay.n_geo} flans would fit against {fmt.n_cal} calibrated.",
                             {"n_geo": lay.n_geo, "n_cal": fmt.n_cal}))

    # 2. Sheets ---------------------------------------------------------------------------
    n_exact = Q / N
    n_sheets = apply_mode(rounding_mode, Q * (1 + tau) / N)
    if n_sheets <= 0:      # a tiny quantity rounds to no sheet at all: blocking, instead of a division by zero below
        raise CalculationError("W-NOSHEET", f"Quantity {quantity} rounds to zero sheets ({rounding_mode} mode).")
    bom = _Bom(rounding_mode)
    bom.add("SHEETS", "Tinplate sheets (Feuilles)", 6, n_exact, Q * tau / N, "sheets", "FS-8.6",
            {"Q": Q, "N": N, "tolerance_pct": tolerance_pct})

    # 3. Steel: net, seam, trim -----------------------------------------------------------
    areas = body_areas(N, fmt.d, fmt.h, fmt.w, fmt.web, sh)
    if abs(areas["net"] + areas["seam"] + areas["trim"] - areas["sheet"]) > D("0.000001") * areas["sheet"]:
        raise CalculationError("W-BALANCE", "Net + seam + trim differs from the sheet area.")
    m_sheet = sheet_mass(sh.t, sh.W, sh.L, rho)
    gross = n_sheets * m_sheet
    net_kg = area_to_kg(Q * PI * fmt.d * fmt.h, sh.t, rho)
    seam_kg = area_to_kg(Q * fmt.w * fmt.h, sh.t, rho)
    trim_kg = gross - net_kg - seam_kg
    t = {"sheet_mass_kg": m_sheet, "n_sheets": n_sheets, "density": rho}
    label = "purchased as coil" if supply == "coil" else "purchased as sheet bundles"
    t["supply"] = supply
    bom.add("STEEL", f"Steel mass (Masse d'acier) — {label}", 6, net_kg, seam_kg + trim_kg, "kg", "FS-8.2", t)
    bom.add("STEEL_NET", "— net cylinder surface", 6, net_kg, D(0), "kg", "FS-8.3", t)
    bom.add("STEEL_SEAM", "— seam overlap", 6, D(0), seam_kg, "kg", "FS-8.3", t)
    bom.add("STEEL_TRIM", "— sheet trim and web (cut away at the SGS.120)", 6, D(0), trim_kg, "kg", "FS-8.3", t)
    coil_kg = _coil_mass(gross, supply, sh.W, trim_mm, sh.coil_scrap_pct)
    if supply == "coil":
        # FS §7.2: M_coil = M_sheets / (1 - sigma) · (W + m_w) / W ; line 2d is the difference.
        if trim_mm > 0 or sigma > 0:
            edge = gross * trim_mm / sh.W
            bom.add("STEEL_COIL", "— coil edge trim and scrap (coil supply)", 6, D(0), coil_kg - gross, "kg", "FS-7.2",
                    {**t, "width_margin_mm": trim_mm, "coil_width_mm": sh.W + trim_mm, "coil_scrap_pct": sigma * 100,
                     "sheet_steel_kg": gross, "edge_trim_kg": edge, "head_tail_kg": coil_kg - gross - edge,
                     "coil_kg": coil_kg, "price_code": "STEEL", "family": "steel"})
        else:
            warnings.append(Warn("W-COILSCRAP", "info",
                                 "Coil supply with no coil scrap rate and no width margin: the coil quantity "
                                 "equals the sheet steel."))

    coil_loss = coil_kg - gross
    scrap_pct = (coil_kg - net_kg) / coil_kg * 100          # FS §16.1: every bought kg that is not in a can

    # 4. Coatings and ink on the full sheet ------------------------------------------------
    a_sheet = coating.sheet_area_mm2(sh)
    ps = print_spec
    w_ex = ps.seam_exclusion_mm if ps else D(0)
    items = [c for c in COATINGS if c[2] != "overprint" or ps is None or ps.has_overprint]
    for code, name, key, level in items:
        g = rates.coating_g_m2.get(code)
        if g is None:
            raise CalculationError("W-NORATE", f"No coating rate {code}.")
        excl = ps.exclusion[key] if ps else False
        waste = ps.waste_pct[key] if ps else D(0)
        area = coating.coated_area_m2(n_sheets, a_sheet, excl, N, w_ex, fmt.h)
        actual = coating.coating_kg(g, area, waste)
        theo = coating.coating_kg(g, coating.coated_area_m2(n_exact, a_sheet, excl, N, w_ex, fmt.h))
        bom.add(code, name, level, theo, actual - theo, "kg", "FS-9.2",
                {"rate_g_m2": g, "coated_area_m2": area, "a_sheet_mm2": a_sheet, "exclusion": excl,
                 "waste_pct": waste})
    if ps and ps.ink_rate_g_m2 is not None:
        area = coating.coated_area_m2(n_sheets, a_sheet, ps.exclusion["ink"], N, w_ex, fmt.h)
        theo = coating.coating_kg(ps.ink_rate_g_m2, coating.coated_area_m2(n_exact, a_sheet, ps.exclusion["ink"], N, w_ex, fmt.h))
        actual = coating.coating_kg(ps.ink_rate_g_m2, area, ps.waste_pct["ink"])
        bom.add("INK", "Ink (Encre)", 3, theo, actual - theo, "kg", "FS-9.2",
                {"rate_g_m2": ps.ink_rate_g_m2, "coated_area_m2": area, "a_sheet_mm2": a_sheet})

    # 5. Welding consumables --------------------------------------------------------------
    per_can = consumables.resolve_rates(fmt)
    for code, (rate, source) in per_can.items():
        name, unit, div = consumables.CONSUMABLES[code][:3]
        bom.add(code, name, 2, rate * Q / div, rate * Q * tau / div, unit, "FS-10.3",
                {"rate_per_can": rate, "source": source})
        if source == "estimated":
            warnings.append(Warn("W-EST", "info", f"{code}: estimated rate (±10 %).", {"code": code}))

    # 6. Ends and joint compound ----------------------------------------------------------
    te = D(end_tolerance_pct) / 100
    end_parts = (("bottom_end", end_bottom), ("top_lid", end_lid))
    end_loss, end_sheets = {}, {}
    for part, end in end_parts:
        end_loss[part] = _end_loss(part, end, Q * (1 + te), layout, fmt.web, rho, warnings)
        end_sheets[part] = iceil(Q * (1 + te) / end_loss[part][0].pieces_per_sheet)
    for code, name, end in (("ENDS_BOTTOM", "Bottom ends", end_bottom), ("ENDS_LID", "Top lids", end_lid)):
        # a stamped end is costed on its steel and varnish lines, so its piece count carries no price
        bom.add(code, f"{name} ({end.reference})", 2, Q, Q * te, "pcs", "FS-11.1",
                {"end_source": "stamped"} if end.source == "stamped" else {})
    bom.add("JC", "Joint compound", 2, ends.joint_compound_kg(Q, end_bottom.jc_g, end_lid.jc_g), D(0),
            "kg", "FS-11.2", {"bottom_g": end_bottom.jc_g, "top_g": end_lid.jc_g})

    # 7. Packaging ------------------------------------------------------------------------
    pk = packaging.packaging_quantities(Q, fmt.cans_per_pallet, fmt.pads_per_pallet,
                                        rates.strap_m_per_pallet, rates.film_g_per_pallet)
    pk_t = {"cans_per_pallet": fmt.cans_per_pallet, "pads_per_pallet": fmt.pads_per_pallet}
    bom.add("PALLET", "Pallets (Palettes)", 3, pk["PALLET"], D(0), "pcs", "FS-12.1", pk_t)
    bom.add("FRAME", "Frames (Cadres)", 3, pk["FRAME"], D(0), "pcs", "FS-12.1", pk_t)
    bom.add("PADS", "Layer pads (Intercalaires)", 3, pk["PADS"], D(0), "pcs", "FS-12.1", pk_t)
    bom.add("STRAP", "Plastic strapping (Feuillard)", 3, pk["STRAP"], D(0), "m", "FS-12.1", pk_t)
    bom.add("FILM", "Stretch film (Film étirable)", 3, pk["FILM"], D(0), "kg", "FS-12.1", pk_t)

    # 8. Line check, machine hours, end-sheet varnish ----------------------------------------
    stamped = [(p, e) for p, e in end_parts if e.source == "stamped"]
    end_var, extra_ms = [], 0
    for part, end in stamped:
        if not end.coatings:
            continue
        extra_ms += end_sheets[part]
        for code in end.coatings:
            g = rates.coating_g_m2.get(code)
            if g is None:
                raise CalculationError("W-NORATE", f"No coating rate {code} for the stamped end {end.reference}.")
            end_var.append((part, end, code, g))
    if stamped and not end_var:
        warnings.append(Warn("W-END-COATING", "info",
                             "Stamped ends with no coating rate selected: end varnish lines omitted.",
                             {"ends": [e.reference for _, e in stamped]}))
    profiles = {m: lines.resolve_profile(m, rates, fmt, opt) for m in (lines.HL, lines.MS4, lines.SGS)
                if m in rates.machines}
    checks, line_warns, hours, mrates = lines.line_check(
        fmt, rates, sh, supply, trim_mm, wf, hf, cols, rows, n_sheets, profiles, extra_ms)
    warnings += line_warns
    for code, name, key in (("HOURS_HL", "Hengli HL-1200BS3 time (information)", lines.HL),
                            ("HOURS_MS4", "MetalStar 4 time (information)", lines.MS4),
                            ("HOURS_SGS", "Soudronic SGS.120 time (information)", lines.SGS)):
        if hours.get(key) is not None:
            bom.add(code, name, 1, hours[key], D(0), "h", "FS-7.8",
                    {"rate_sheets_per_min": mrates.get(key),
                     "profile": profiles[key].label if key in profiles else None,
                     "end_sheets": extra_ms if key == lines.MS4 else 0}, rounded=False)
    for part, end, code, g in end_var:
        kg = coating.end_varnish_kg(g, end_sheets[part], end.sheet)
        bom.add(f"END_VAR_{'B' if part == 'bottom_end' else 'L'}_{code}",
                f"End varnish {code} — {end.reference}", 2, kg, D(0), "kg", "FS-11.4",
                {"rate_g_m2": g, "n_end_sheets": end_sheets[part], "end": end.reference, "rate_code": code,
                 "sheet_mm": (end.sheet.W, end.sheet.L), "price_code": code, "family": "coatings_ink"})

    # Steel of the end sheets stamped in the plant (FS §11.4): one line per stamped end
    for part, end in stamped:
        es = end.sheet
        m_end = sheet_mass(es.t, es.W, es.L, rho)
        sheets_kg = end_sheets[part] * m_end
        buy_kg = _coil_mass(sheets_kg, es.supply, es.W, es.coil_trim_mm, es.coil_scrap_pct)
        net = area_to_kg(Q * PI * end.blank * end.blank / 4, es.t, rho)
        end_loss[part][0].coil_kg = buy_kg - sheets_kg
        bom.add("END_STEEL_B" if part == "bottom_end" else "END_STEEL_L", f"End steel ({end.reference})", 2,
                net, buy_kg - net, "kg", "FS-11.4",
                {"end": end.reference, "n_end_sheets": end_sheets[part], "sheet_mass_kg": m_end,
                 "sheet_mm": (es.W, es.L), "supply": es.supply, "sheet_steel_kg": sheets_kg,
                 "coil_loss_kg": buy_kg - sheets_kg, "price_code": "STEEL", "family": "steel"})

    # 9. Loss breakdown and nesting geometry ----------------------------------------------
    body = LossOut("body", areas["sheet"], areas["net"], areas["seam"], D(0), D(0), areas["trim"],
                   net_kg, seam_kg, D(0), D(0), trim_kg, N, lay.n_geo, fmt.n_cal, flag, coil_loss)
    losses = [body]
    pieces = nesting.flan_positions(sh, lay, wf, hf, fmt.web, N)
    unprinted = ps and w_ex > 0 and any(ps.exclusion.values())
    # Soldering stripe (FS §8.3, fig. 2): the seam overlap w is left uncoated, half on each of the two edges of the
    # flan that meet at the weld (5 mm + 5 mm for the default w = 10 mm).
    seam_margin = {"total": fmt.w, "each": fmt.w / 2, "sides": 2}
    for p in pieces:
        p["overlap"] = {"w": fmt.w}
        if unprinted:
            p["unprinted"] = {"w": w_ex}
    extra = nesting.flan_positions(sh, lay, wf, hf, fmt.web, lay.n_geo)[N:] if fmt.n_cal and lay.n_geo > N else []
    bands = nesting.band_layout(sh, lay, pieces)
    geometry = {"body": {
        "sheet": {"W": sh.W, "L": sh.L, "t": sh.t}, "layout": "flan_grid", "pieces": pieces, "bands": bands["bands"], "slits": bands["slits"],
        "seam_margin": seam_margin, "flan": {"w": wf, "h": hf},
        "strokes": bands["strokes"],
        "loss": {"net_pct": areas["net"] / areas["sheet"] * 100, "seam_pct": areas["seam"] / areas["sheet"] * 100,
                 "trim_pct": areas["trim"] / areas["sheet"] * 100,
                 "scrap_kg_per_sheet": m_sheet - area_to_kg(areas["net"], sh.t, rho)},
        "comparison": {"n_geo": lay.n_geo, "n_cal": fmt.n_cal, "geometric_only_pieces": extra}}}
    for part, _end in end_parts:
        loss, geom = end_loss[part]
        losses.append(loss)
        geometry[part] = geom

    # 10. Prices, cost, warnings ----------------------------------------------------------
    missing = costing.price_lines(bom.lines, rates.unit_prices)
    cost = costing.order_cost(bom.lines, Q, trim_kg + coil_loss, rates.unit_prices, D(scrap_recovery_share))
    w = costing.noprice_warning(missing)
    if w:
        warnings.append(w)
    if bom.round_diff:
        warnings.append(Warn("W-ROUND", "info", "Purchasing and calibration quantities differ.", {"codes": bom.round_diff}))
    # Both readings of the spec are applied: tolerance above the threshold (rules 13.4.2, 18.3.2) and
    # estimated steel scrap above it (workflow 11.2, approvals screen). No threshold -> never required.
    thr = rates.approval_threshold_pct
    reasons = []
    if thr is not None:
        if D(tolerance_pct) > thr:
            reasons.append("tolerance")
        if scrap_pct > thr:
            reasons.append("scrap")
    requires_approval = bool(reasons)
    if requires_approval:
        warnings.append(Warn("W-TOL", "warning", "Scrap above the approval threshold (" + " and ".join(reasons) + ").",
                             {"tolerance_pct": tolerance_pct, "scrap_pct": scrap_pct, "threshold_pct": thr,
                              "reasons": reasons}))

    summary = {
        "format": fmt.code, "quantity": Q, "tolerance_pct": D(tolerance_pct), "rounding_mode": rounding_mode,
        "pieces_per_sheet": N, "n_geo": lay.n_geo, "n_cal": fmt.n_cal, "cols": cols, "rows": rows,
        "strips": rows, "strokes_per_sheet": cols,
        "sheets_exact": n_exact, "sheets": n_sheets, "sheet_mass_kg": m_sheet,
        "steel_kg": {"net": net_kg, "seam": seam_kg, "trim": trim_kg, "gross": gross, "coil": coil_kg},
        "supply_form": supply, "coil_width_mm": sh.W + trim_mm if supply == "coil" else None,
        "coil_trim_mm": trim_mm, "coil_scrap_pct": sigma * 100,
        "end_sources": {"bottom_end": end_bottom.source, "top_lid": end_lid.source},
        "scrap_pct": scrap_pct, "requires_approval": requires_approval, "approval_reasons": reasons,
        "approval_threshold_pct": thr,
        "machine_hours": {k: v for k, v in hours.items() if v is not None},
        "machine_rates_per_min": {k: v for k, v in mrates.items() if v is not None},
        "profiles": {m: {"id": p.id, "label": p.label} for m, p in profiles.items()
                     if p is not None and not (m == lines.HL and supply == "bundle")},
        "a_sheet_mm2": a_sheet, "flan_mm": (wf, hf),
    }
    return PlanResult(bom.lines, losses, geometry, warnings, checks, cost, summary)
