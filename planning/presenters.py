"""Display-only helpers of the order screens: they re-arrange values the engine already stored (French wording,
grouping, percentages of a stored total). No business rule or quantity is computed here (DS §10.3)."""
import datetime
from decimal import Decimal, InvalidOperation

from core.templatetags.planning_filters import bom_name, dn
from core.ui import CHOICE_LABELS_FR

from .engine.consumables import CONSUMABLES
from .engine.costing import FAMILY

PRICED_CODES = frozenset(FAMILY)      # BOM codes that carry a unit price (others are information lines)
ZERO = Decimal(0)
HUNDRED = Decimal(100)


def _d(value):
    try:
        return None if value in (None, "") else Decimal(str(value))
    except InvalidOperation:
        return None


# ---- warnings ---------------------------------------------------------------------------------------
LEVEL_UI = {  # level -> (alert class, icon)
    "error": ("alert-err", "bi-x-octagon"),
    "warning": ("alert-warn", "bi-exclamation-triangle"),
    "info": ("alert-info", "bi-info-circle"),
}
STATIC_TEXT = {
    "W-NOFIT": "Le flan ne tient pas sur la feuille.",
    "W-NOSHEET": "La quantité est trop petite : elle donne 0 feuille avec ce mode d'arrondi.",
    "W-LINE-HL-SHEET": "Largeur de bobine (feuille + marge), longueur de feuille ou épaisseur hors des plages de la Hengli HL-1200BS3.",
    "W-LINE-MS-SHEET": "Feuille hors des plages de la MetalStar 4 (taille, zone d'impression ou épaisseur).",
    "W-LINE-SGS-SHEET": "Feuille hors des plages de la SGS.120 (largeur, longueur ou épaisseur).",
    "W-LINE-SGS-BODY": "Diamètre, hauteur ou nombre de bandes hors des plages de la SGS.120.",
    "W-COILSCRAP": "Approvisionnement en bobine sans taux de rebut ni marge de largeur : la quantité de bobine égale l'acier des feuilles.",
    "W-DUP-DIM": "Une autre feuille du catalogue a les mêmes dimensions.",
    "W-ORDER-SEQ": "La gamme doit suivre l'ordre découpe de bobine, vernissage, impression, découpe des flans, soudage, poudrage, sertissage.",
    "W-INTERNAL": "Le nombre de pièces en quinconce est inférieur au nombre en disposition droite.",
    "W-BALANCE": "Net + recouvrement + rognure ne reconstitue pas la surface de la feuille.",
}


MACHINE_NAMES = {"HL1200": "La Hengli HL-1200BS3", "MS4": "La MetalStar 4", "SGS120": "La SGS.120"}


def _codes(data):
    return ", ".join(data.get("codes") or [])


def warning_text(code, level="info", message="", data=None):
    """French sentence of a warning; falls back to the engine message for an unknown code."""
    data = data or {}
    if code in STATIC_TEXT:
        return STATIC_TEXT[code]
    if code == "W-NORATE":
        return message or "Taux manquant : le calcul est impossible."
    if code == "W-CAL-ERR":
        text = f"Le rendement étalonné ({dn(data.get('n_cal'))}) est impossible : {dn(data.get('n_geo'))} flans tiennent géométriquement."
        if _d(data.get("w_max")) is not None:
            text += f" Recouvrement maximal : {dn(data['w_max'])} mm."
        return text
    if code == "W-CAL-OPP":
        return (f"{dn(data.get('n_geo'))} flans tiennent géométriquement contre "
                f"{dn(data.get('n_cal'))} étalonnés : opportunité de rendement.")
    if code == "W-EST":
        return f"Taux estimé (± 10 %) pour {data['code']}." if data.get("code") else "Taux estimé (± 10 %)."
    if code == "W-NOPRICE":
        codes = data.get("codes") or []
        if not codes:
            return "Des lignes n'ont pas de prix unitaire."
        return f"Prix non saisi pour {len(codes)} ligne{'s' if len(codes) > 1 else ''}" + (f" ({', '.join(codes)})." if len(codes) <= 6 else ".")
    if code == "W-ROUND":
        return ("Les quantités diffèrent entre les modes Étalonnage et Achat"
                + (f" pour : {_codes(data)}" if data.get("codes") else "")
                + ". Les lignes concernées sont marquées ⇄.")
    if code == "W-TOL":
        parts = []
        if "tolerance" in (data.get("reasons") or []):
            parts.append(f"tolérance de {dn(data.get('tolerance_pct'))} %")
        if "scrap" in (data.get("reasons") or []):
            parts.append(f"rebut acier estimé de {dn(_round2(data.get('scrap_pct')))} %")
        return (f"Seuil d'approbation de {dn(data.get('threshold_pct'))} % dépassé ({' et '.join(parts)}) : "
                "l'émission passe par une approbation.")
    if code == "W-END-COATING":
        ends = ", ".join(data.get("ends") or [])
        return "Fond embouti sans vernis sélectionné : lignes de vernis de fond omises" + (f" ({ends})." if ends else ".")
    if code == "W-LINE-RATE":
        util = _d(data.get("line_utilisation"))
        who = MACHINE_NAMES.get(data.get("slowest"), data.get("slowest") or "Une machine")
        return (f"{who} limite la ligne"
                + (f" à {dn(_round2(util * HUNDRED))} % de la vitesse de la presse" if util is not None else "") + ".")
    return message or code


def _round2(value):
    d = _d(value)
    return None if d is None else d.quantize(Decimal("0.01"))


def warning_cards(warnings, include_line=False):
    """Alerts of the order screen. Estimated-rate warnings are folded into one line (the BOM carries the badge);
    line-limit warnings belong to the line-check card unless `include_line`."""
    cards, estimated = [], []
    for w in warnings or []:
        if not isinstance(w, dict):                       # orders calculated before warnings were stored as dicts
            w = {"code": "", "level": "info", "message": str(w)}
        code = w.get("code", "")
        if code == "W-EST":
            estimated.append((w.get("data") or {}).get("code", ""))
            continue
        if code.startswith("W-LINE") and not include_line:
            continue
        css, icon = LEVEL_UI.get(w.get("level"), LEVEL_UI["info"])
        cards.append({"code": code, "level": w.get("level"), "css": css, "icon": icon,
                      "text": warning_text(code, w.get("level"), w.get("message", ""), w.get("data"))})
    if estimated:
        cards.append({"code": "W-EST", "level": "info", "css": "alert-info", "icon": "bi-info-circle",
                      "text": f"{len(estimated)} consommable{'s' if len(estimated) > 1 else ''} au taux estimé (± 10 %) : "
                              + ", ".join(estimated) + "."})
    return cards


def rounding_codes(warnings):
    """BOM codes whose quantity differs between calibration and purchasing mode (W-ROUND)."""
    for w in warnings or []:
        if isinstance(w, dict) and w.get("code") == "W-ROUND":
            return set((w.get("data") or {}).get("codes") or [])
    return set()


# ---- line check -------------------------------------------------------------------------------------
CHECK_TITLES = {
    "LIM-1": "Largeur de bobine et longueur de feuille dans les plages de la Hengli HL-1200BS3",
    "LIM-2": "Feuille dans les plages de la MetalStar 4",
    "LIM-3": "Feuille dans les plages de la SGS.120",
    "LIM-4": "Diamètre, hauteur et bandes dans les plages de la SGS.120",
    "LIM-5": "Machine la plus lente face à la presse",
}
BALANCE_CODE = "LIM-5"
DIM_LABELS = {
    "coil_width_mm": ("Largeur de bobine", "mm"),
    "width_mm": ("Largeur de feuille", "mm"), "length_mm": ("Longueur de feuille", "mm"),
    "thickness_mm": ("Épaisseur", "mm"), "diameter_mm": ("Diamètre", "mm"),
    "blank_height_mm": ("Hauteur de flan", "mm"), "strips": ("Bandes", ""),
    "short_mm": ("Petit côté de la pièce", "mm"), "long_mm": ("Grand côté de la pièce", "mm"),
}


def _dimensions(check):
    value, lo, hi = check.value or {}, check.limit_min or {}, check.limit_max or {}
    rows = []
    for key in value:
        if key not in lo and key not in hi:
            continue
        label, unit = DIM_LABELS.get(key, (key, ""))
        v, mn, mx = _round2(value[key]), _round2(lo.get(key)), _round2(hi.get(key))
        below = check.result == "warning" and v is not None and mn is not None and v < mn
        above = check.result == "warning" and v is not None and mx is not None and v > mx
        words = ""
        if below:
            words = f"{label} {dn(v)} {unit} < minimum {dn(mn)} {unit}".replace("  ", " ").strip()
        elif above:
            words = f"{label} {dn(v)} {unit} > maximum {dn(mx)} {unit}".replace("  ", " ").strip()
        rows.append({"label": label, "unit": unit, "value": v, "min": mn, "max": mx, "out": below or above, "words": words})
    return rows


def line_check_cards(line_checks):
    """One card per machine (DS §5.2): worst result, failed limits in words, hours at maximum speed, and the
    line balance (LIM-5) kept apart as the footer of the card."""
    cards, balance = {}, None
    for c in line_checks:
        if c.check_code == BALANCE_CODE:
            v = c.value or {}
            util = _d(v.get("line_utilisation"))
            slowest = v.get("slowest")
            balance = {"slower": c.result == "info", "slowest": slowest,
                       "slowest_name": MACHINE_NAMES.get(slowest, slowest or "").replace("La ", "", 1),
                       "utilisation_pct": None if util is None else _round2(util * HUNDRED)}
            continue
        card = cards.setdefault(c.machine_id, {"machine": c.machine, "status": "ok", "hours": None, "checks": [],
                                               "confirmations": [], "words": [], "profile": None})
        dims = _dimensions(c)
        card["checks"].append({"code": c.check_code, "title": CHECK_TITLES.get(c.check_code, c.check_code),
                               "result": c.result, "confirmation": c.supplier_confirmation, "dimensions": dims})
        card["words"] += [d["words"] for d in dims if d["words"]]
        if c.result == "warning":
            card["status"] = "warning"
        if c.supplier_confirmation:
            card["confirmations"].append(c.supplier_confirmation)
        if card["hours"] is None and c.hours is not None:
            card["hours"] = c.hours
        if card["profile"] is None and getattr(c, "rate_profile", None) is not None:
            card["profile"] = c.rate_profile.label
    for card in cards.values():
        if card["status"] == "ok" and card["confirmations"]:
            card["status"] = "confirmed"
    ordered = list(cards.values())
    return {"machines": ordered, "balance": balance, "has_warning": any(c["status"] == "warning" for c in ordered)}


def stepper(order, line_card_data, summary=None):
    """The seven phases of the order's routing (FS §7.1); a step shows the amber dot when its machine has an open
    warning. A bundle supply skips phase 1 (shown struck out); the stored profile label is the one of the order."""
    flagged = {c["machine"].code for c in line_card_data["machines"] if c["status"] == "warning"}
    summary = summary or {}
    skipped_first = (summary.get("supply_form") or order.supply_form) == "bundle"
    profiles = summary.get("profiles") or {}
    out = []
    for s in order.can_format.routing.select_related("machine").order_by("seq"):
        code = s.machine.code if s.machine_id else None
        out.append({"step": s, "warning": bool(code and code in flagged),
                    "skipped": skipped_first and s.stage == "coil_cut",
                    "profile": (profiles.get(code) or {}).get("label") if code else None})
    return out


# ---- loss bars --------------------------------------------------------------------------------------
PART_LABELS = {"body": "Corps", "bottom_end": "Fond", "top_lid": "Couvercle"}


def loss_bars(losses):
    """Stacked-bar segments per part, each as a share of the sheet area (stored mm² columns). The Σ check
    turns bad when the parts do not add up to the sheet (rule 13.1.2)."""
    bars = []
    for x in losses:
        if x.part == "body":
            spec = (("net", "Net", x.net_mm2, x.net_kg), ("seam", "Recouvrement", x.seam_mm2, x.seam_kg),
                    ("trim", "Rognure", x.trim_mm2, x.trim_kg))
        else:
            spec = (("net", "Net", x.net_mm2, x.net_kg), ("skeleton", "Squelette", x.skeleton_mm2, x.skeleton_kg),
                    ("trim", "Chute / rognure", x.margin_mm2, x.margin_kg))
        sheet = x.sheet_area_mm2 or ZERO
        segments = [{"key": k, "label": label, "kg": kg, "pct": ((area / sheet * HUNDRED) if sheet else ZERO).quantize(Decimal("0.0001"))}
                    for k, label, area, kg in spec]
        total = sum((area for _, _, area, _ in spec), ZERO)
        balanced = bool(sheet) and abs(total - sheet) <= Decimal("0.000001") * sheet
        bars.append({"part": x.part, "label": PART_LABELS.get(x.part, x.part), "segments": segments, "balanced": balanced,
                     "flag": x.calibration_flag, "n_geo": x.n_geo, "n_cal": x.n_cal, "pieces": x.pieces_per_sheet})
    return bars


# ---- calculation trail ------------------------------------------------------------------------------
TRAIL_LABELS = {
    "Q": "Quantité Q", "N": "Flans par feuille N", "tolerance_pct": "Tolérance (%)", "sheet_mass_kg": "Masse d'une feuille (kg)",
    "n_sheets": "Feuilles", "density": "Masse volumique (kg/m³)", "rate_g_m2": "Taux (g/m²)",
    "coated_area_m2": "Surface enduite (m²)", "a_cut_mm2": "Surface découpée par feuille (mm²)",
    "width_margin_mm": "Marge de largeur (mm)", "coil_width_mm": "Largeur de bobine (mm)", "coil_scrap_pct": "Rebut de bobine (%)",
    "sheet_steel_kg": "Acier des feuilles (kg)", "edge_trim_kg": "Rive de bobine (kg)", "head_tail_kg": "Tête, queue et défauts (kg)",
    "coil_kg": "Masse de bobine (kg)", "rate_sheets_per_min": "Cadence (feuilles/min)", "profile": "Profil de cadence",
    "end_sheets": "Feuilles de fonds vernies", "n_end_sheets": "Feuilles de fonds", "end": "Fond", "rate_code": "Code du vernis",
    "sheet_mm": "Feuille (mm)", "coil_loss_kg": "Perte de bobine (kg)", "supply": "Approvisionnement",
    "end_source": "Origine du fond",
    "exclusion": "Zone non imprimée appliquée", "waste_pct": "Perte (%)", "rate_per_can": "Taux par boîte",
    "source": "Source du taux", "bottom_g": "Compound du fond (g)", "top_g": "Compound du couvercle (g)",
    "cans_per_pallet": "Boîtes par palette", "pads_per_pallet": "Intercalaires par palette",
}
SOURCE_FR = {"stamped": "Embouti", "measured": "Mesuré", "estimated": "Estimé (± 10 %)"}


def _short(value):
    """Stored inputs carry up to 24 digits; the popover shows at most 6 decimals (DS example: 0,862955 m²)."""
    d = _d(value)
    return dn(value) if d is None else dn(d.quantize(Decimal("0.000001")))


def _trail_value(key, value):
    if isinstance(value, bool):
        return "Oui" if value else "Non"
    if isinstance(value, (list, tuple)):
        return " × ".join(_short(v) for v in value)
    if key in ("source", "end_source"):
        return SOURCE_FR.get(value, value)
    return _short(value) if _d(value) is not None else str(value)


def _expression(line, order):
    """Substituted expression of the line from the inputs stored in its trail (text only, nothing is evaluated)."""
    t, q, tol = line.trail or {}, dn(order.quantity), dn(order.scrap_tolerance_pct)
    code = line.code
    if code == "SHEETS":
        return f"{q} × (1 + {tol} %) ÷ {_short(t.get('N'))}"
    if code == "STEEL":
        return f"{_short(t.get('n_sheets'))} feuilles × {_short(t.get('sheet_mass_kg'))} kg"
    if code.startswith("COAT_") or code == "INK":
        waste = f" × (1 + {_short(t['waste_pct'])} %)" if "waste_pct" in t else " × (1 + perte)"
        return f"{_short(t.get('rate_g_m2'))} g/m² × {_short(t.get('coated_area_m2'))} m² ÷ 1 000{waste}"
    if code == "STEEL_COIL":
        return (f"{_short(t.get('sheet_steel_kg'))} kg ÷ (1 − {_short(t.get('coil_scrap_pct'))} %) × "
                f"{_short(t.get('coil_width_mm'))} mm ÷ largeur de feuille − {_short(t.get('sheet_steel_kg'))} kg")
    if code.startswith("END_STEEL_"):
        coil = f" + {_short(t.get('coil_loss_kg'))} kg de bobine" if t.get("supply") == "coil" else ""
        return f"{_short(t.get('n_end_sheets'))} feuilles × {_short(t.get('sheet_mass_kg'))} kg{coil}"
    if code.startswith("END_VAR_"):
        return f"{_short(t.get('rate_g_m2'))} g/m² × {_short(t.get('n_end_sheets'))} feuilles × surface de feuille ÷ 1 000"
    if code.startswith("HOURS_"):
        return f"feuilles ÷ ({_short(t.get('rate_sheets_per_min'))} feuilles/min × 60)"
    if code in CONSUMABLES:
        return f"{_short(t.get('rate_per_can'))} × {q} × (1 + {tol} %) ÷ {dn(CONSUMABLES[code][2])}"
    if code == "JC":
        return f"{q} × ({_short(t.get('bottom_g'))} + {_short(t.get('top_g'))}) g ÷ 1 000"
    if code in ("PALLET", "FRAME"):
        return f"{q} ÷ {_short(t.get('cans_per_pallet'))}"
    if code == "PADS":
        return f"{q} ÷ {_short(t.get('cans_per_pallet'))} × {_short(t.get('pads_per_pallet'))}"
    if code in ("STRAP", "FILM"):
        return f"{q} ÷ {_short(t.get('cans_per_pallet'))} × quantité par palette (paramètres)"
    if code in ("ENDS_BOTTOM", "ENDS_LID"):
        return f"{q} pièces"
    return None


def _version(order, code):
    v = (order.rate_versions or {}).get(code)
    if not v:
        return None
    try:
        since = datetime.date.fromisoformat(str(v.get("effective_from"))[:10]).strftime("%d/%m/%Y")
    except ValueError:
        since = None
    return {"id": v.get("id"), "since": since}      # never the unit price: it is not for every role


def rate_version_rows(order):
    return [{"code": code, **(_version(order, code) or {})} for code in (order.rate_versions or {})]


def trail_views(order, lines):
    """{line_no: popover content} for every BOM line that has inputs or a formula."""
    out = {}
    for line in lines:
        trail = line.trail or {}
        inputs = [{"label": TRAIL_LABELS.get(k, k), "value": _trail_value(k, v)} for k, v in trail.items()]
        out[line.line_no] = {"formula_id": line.formula_id, "expression": _expression(line, order), "inputs": inputs,
                             "version": _version(order, line.code)}
    return out


# ---- order actions and closure ----------------------------------------------------------------------
def issue_action(order, can_issue, summary, warnings):
    """Label, state and reason of the *Émettre* button (DS §4.2: disabled with the reason on hover)."""
    S = type(order).Status
    needs_approval = bool(summary and summary.get("requires_approval"))
    label = "Soumettre à l'approbation" if order.status == S.CALCULATED and needs_approval else "Émettre"
    reason = ""
    if order.status == S.PENDING_APPROVAL:
        last = order.approvals.order_by("-id").first()
        if last is None or last.decision != "approved":
            reason = "En attente de la décision de la direction."
    if any(isinstance(w, dict) and w.get("level") == "error" for w in warnings or []):
        reason = "Une erreur bloquante est ouverte : corrigez le format ou les paramètres."
    return {"label": label, "enabled": can_issue and not reason, "reason": reason}


def variance_rows(variance, lines):
    names = {l.code: bom_name(l.designation, l.code) for l in lines}
    rows = []
    for v in variance:
        planned = v["planned"]
        rows.append({**v, "designation": names.get(v["code"]) or bom_name(v["code"], v["code"]),
                     "pct": (v["variance"] / planned * HUNDRED) if planned else None,
                     "css": "delta-ok" if v["variance"] <= 0 else "delta-minor"})
    return rows
