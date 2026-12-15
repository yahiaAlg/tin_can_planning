"""Display-only helpers of the order screens: they re-arrange values the engine already stored (French wording,
grouping, percentages of a stored total). No business rule or quantity is computed here (DS §10.3)."""
from django.utils.translation import gettext, gettext_lazy, ngettext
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
    "W-NOFIT": gettext_lazy("Le flan ne tient pas sur la feuille."),
    "W-NOSHEET": gettext_lazy("La quantité est trop petite : elle donne 0 feuille avec ce mode d'arrondi."),
    "W-LINE-HL-SHEET": gettext_lazy("Largeur de bobine (feuille + marge), longueur de feuille ou épaisseur hors des plages de la Hengli HL-1200BS3."),
    "W-LINE-MS-SHEET": gettext_lazy("Feuille hors des plages de la MetalStar 4 (taille, zone d'impression ou épaisseur)."),
    "W-LINE-SGS-SHEET": gettext_lazy("Feuille hors des plages de la SGS.120 (largeur, longueur ou épaisseur)."),
    "W-LINE-SGS-BODY": gettext_lazy("Diamètre, hauteur ou nombre de bandes hors des plages de la SGS.120."),
    "W-COILSCRAP": gettext_lazy("Approvisionnement en bobine sans taux de rebut ni marge de largeur : la quantité de bobine égale l'acier des feuilles."),
    "W-DUP-DIM": gettext_lazy("Une autre feuille du catalogue a les mêmes dimensions."),
    "W-ORDER-SEQ": gettext_lazy("La gamme doit suivre l'ordre découpe de bobine, vernissage, impression, découpe des flans, soudage, poudrage, sertissage."),
    "W-INTERNAL": gettext_lazy("Le nombre de pièces en quinconce est inférieur au nombre en disposition droite."),
    "W-BALANCE": gettext_lazy("Net + recouvrement + rognure ne reconstitue pas la surface de la feuille."),
}


MACHINE_NAMES = {"HL1200": gettext_lazy("La Hengli HL-1200BS3"), "MS4": gettext_lazy("La MetalStar 4"), "SGS120": gettext_lazy("La SGS.120")}


def _codes(data):
    return ", ".join(data.get("codes") or [])


def warning_text(code, level="info", message="", data=None):
    """French sentence of a warning; falls back to the engine message for an unknown code."""
    data = data or {}
    if code in STATIC_TEXT:
        return STATIC_TEXT[code]
    if code == "W-NORATE":
        return message or gettext("Taux manquant : le calcul est impossible.")
    if code == "W-CAL-ERR":
        text = gettext("Le rendement étalonné ({n_cal}) est impossible : {n_geo} flans tiennent géométriquement.").format(
            n_cal=dn(data.get('n_cal')), n_geo=dn(data.get('n_geo')))
        if _d(data.get("w_max")) is not None:
            text += gettext(" Recouvrement maximal : {w} mm.").format(w=dn(data['w_max']))
        return text
    if code == "W-CAL-OPP":
        return gettext("{n_geo} flans tiennent géométriquement contre {n_cal} étalonnés : opportunité de rendement.").format(
            n_geo=dn(data.get('n_geo')), n_cal=dn(data.get('n_cal')))
    if code == "W-EST":
        return gettext("Taux estimé (± 10 %) pour {code}.").format(code=data["code"]) if data.get("code") else gettext("Taux estimé (± 10 %).")
    if code == "W-NOPRICE":
        codes = data.get("codes") or []
        if not codes:
            return gettext("Des lignes n'ont pas de prix unitaire.")
        return ngettext("Prix non saisi pour {n} ligne", "Prix non saisi pour {n} lignes", len(codes)).format(n=len(codes)) + (f" ({', '.join(codes)})." if len(codes) <= 6 else ".")
    if code == "W-ROUND":
        return (gettext("Les quantités diffèrent entre les modes Étalonnage et Achat")
                + (gettext(" pour : {codes}").format(codes=_codes(data)) if data.get("codes") else "")
                + gettext(". Les lignes concernées sont marquées ⇄."))
    if code == "W-TOL":
        parts = []
        if "tolerance" in (data.get("reasons") or []):
            parts.append(gettext("tolérance de {pct} %").format(pct=dn(data.get('tolerance_pct'))))
        if "scrap" in (data.get("reasons") or []):
            parts.append(gettext("rebut acier estimé de {pct} %").format(pct=dn(_round2(data.get('scrap_pct')))))
        return gettext("Seuil d'approbation de {pct} dépassé ({reasons}) : l'émission passe par une approbation.").format(
            pct=f"{dn(data.get('threshold_pct'))} %", reasons=gettext(" et ").join(parts))
    if code == "W-END-COATING":
        ends = ", ".join(data.get("ends") or [])
        return gettext("Fond embouti sans vernis sélectionné : lignes de vernis de fond omises") + (f" ({ends})." if ends else ".")
    if code == "W-LINE-RATE":
        util = _d(data.get("line_utilisation"))
        who = MACHINE_NAMES.get(data.get("slowest"), data.get("slowest") or gettext("Une machine"))
        if util is not None:
            return gettext("{who} limite la ligne à {pct} de la vitesse de la presse.").format(who=who, pct=f"{dn(_round2(util * HUNDRED))} %")
        return gettext("{who} limite la ligne.").format(who=who)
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
                      "text": ngettext("{n} consommable au taux estimé (± 10 %) : {items}.", "{n} consommables au taux estimé (± 10 %) : {items}.",
                                       len(estimated)).format(n=len(estimated), items=", ".join(estimated))})
    return cards


def rounding_codes(warnings):
    """BOM codes whose quantity differs between calibration and purchasing mode (W-ROUND)."""
    for w in warnings or []:
        if isinstance(w, dict) and w.get("code") == "W-ROUND":
            return set((w.get("data") or {}).get("codes") or [])
    return set()


# ---- line check -------------------------------------------------------------------------------------
CHECK_TITLES = {
    "LIM-1": gettext_lazy("Largeur de bobine et longueur de feuille dans les plages de la Hengli HL-1200BS3"),
    "LIM-2": gettext_lazy("Feuille dans les plages de la MetalStar 4"),
    "LIM-3": gettext_lazy("Feuille dans les plages de la SGS.120"),
    "LIM-4": gettext_lazy("Diamètre, hauteur et bandes dans les plages de la SGS.120"),
    "LIM-5": gettext_lazy("Machine la plus lente face à la presse"),
}
BALANCE_CODE = "LIM-5"
DIM_LABELS = {
    "coil_width_mm": (gettext_lazy("Largeur de bobine"), "mm"),
    "width_mm": ("Largeur de feuille", "mm"), "length_mm": (gettext_lazy("Longueur de feuille"), "mm"),
    "thickness_mm": (gettext_lazy("Épaisseur"), "mm"), "diameter_mm": (gettext_lazy("Diamètre"), "mm"),
    "blank_height_mm": (gettext_lazy("Hauteur de flan"), "mm"), "strips": ("Bandes", ""),
    "short_mm": (gettext_lazy("Petit côté de la pièce"), "mm"), "long_mm": (gettext_lazy("Grand côté de la pièce"), "mm"),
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
PART_LABELS = {"body": gettext_lazy("Corps"), "bottom_end": gettext_lazy("Fond"), "top_lid": gettext_lazy("Couvercle")}


def loss_bars(losses):
    """Stacked-bar segments per part, each as a share of the sheet area (stored mm² columns). The Σ check
    turns bad when the parts do not add up to the sheet (rule 13.1.2)."""
    bars = []
    for x in losses:
        if x.part == "body":
            spec = (("net", gettext("Net"), x.net_mm2, x.net_kg), ("seam", gettext("Recouvrement"), x.seam_mm2, x.seam_kg),
                    ("trim", gettext("Rognure"), x.trim_mm2, x.trim_kg))
        else:
            spec = (("net", gettext("Net"), x.net_mm2, x.net_kg), ("skeleton", gettext("Squelette"), x.skeleton_mm2, x.skeleton_kg),
                    ("trim", gettext("Chute / rognure"), x.margin_mm2, x.margin_kg))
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
    "Q": gettext_lazy("Quantité Q"), "N": gettext_lazy("Flans par feuille N"), "tolerance_pct": gettext_lazy("Tolérance (%)"), "sheet_mass_kg": gettext_lazy("Masse d'une feuille (kg)"),
    "n_sheets": gettext_lazy("Feuilles"), "density": "Masse volumique (kg/m³)", "rate_g_m2": "Taux (g/m²)",
    "coated_area_m2": "Surface enduite (m²)", "a_cut_mm2": gettext_lazy("Surface découpée par feuille (mm²)"),
    "width_margin_mm": "Marge de largeur (mm)", "coil_width_mm": gettext_lazy("Largeur de bobine (mm)"), "coil_scrap_pct": gettext_lazy("Rebut de bobine (%)"),
    "sheet_steel_kg": gettext_lazy("Acier des feuilles (kg)"), "edge_trim_kg": "Rive de bobine (kg)", "head_tail_kg": gettext_lazy("Tête, queue et défauts (kg)"),
    "coil_kg": "Masse de bobine (kg)", "rate_sheets_per_min": "Cadence (feuilles/min)", "profile": gettext_lazy("Profil de cadence"),
    "end_sheets": "Feuilles de fonds vernies", "n_end_sheets": "Feuilles de fonds", "end": gettext_lazy("Fond"), "rate_code": gettext_lazy("Code du vernis"),
    "sheet_mm": "Feuille (mm)", "coil_loss_kg": "Perte de bobine (kg)", "supply": gettext_lazy("Approvisionnement"),
    "end_source": gettext_lazy("Origine du fond"),
    "exclusion": gettext_lazy("Zone non imprimée appliquée"), "waste_pct": "Perte (%)", "rate_per_can": gettext_lazy("Taux par boîte"),
    "source": gettext_lazy("Source du taux"), "bottom_g": gettext_lazy("Compound du fond (g)"), "top_g": gettext_lazy("Compound du couvercle (g)"),
    "cans_per_pallet": gettext_lazy("Boîtes par palette"), "pads_per_pallet": gettext_lazy("Intercalaires par palette"),
}
SOURCE_FR = {"stamped": gettext_lazy("Embouti"), "measured": gettext_lazy("Mesuré"), "estimated": gettext_lazy("Estimé (± 10 %)")}


def _short(value):
    """Stored inputs carry up to 24 digits; the popover shows at most 6 decimals (DS example: 0,862955 m²)."""
    d = _d(value)
    return dn(value) if d is None else dn(d.quantize(Decimal("0.000001")))


def _trail_value(key, value):
    if isinstance(value, bool):
        return gettext("Oui") if value else gettext("Non")
    if isinstance(value, (list, tuple)):
        return " × ".join(_short(v) for v in value)
    if key in ("source", "end_source"):
        return str(SOURCE_FR.get(value, value))
    return _short(value) if _d(value) is not None else str(value)


def _expression(line, order):
    """Substituted expression of the line from the inputs stored in its trail (text only, nothing is evaluated)."""
    t, q, tol = line.trail or {}, dn(order.quantity), dn(order.scrap_tolerance_pct)
    code = line.code
    if code == "SHEETS":
        return f"{q} × (1 + {tol} %) ÷ {_short(t.get('N'))}"
    if code == "STEEL":
        return gettext("{n} feuilles × {m} kg").format(n=_short(t.get('n_sheets')), m=_short(t.get('sheet_mass_kg')))
    if code.startswith("COAT_") or code == "INK":
        waste = f" × (1 + {_short(t['waste_pct'])} %)" if "waste_pct" in t else gettext(" × (1 + perte)")
        return f"{_short(t.get('rate_g_m2'))} g/m² × {_short(t.get('coated_area_m2'))} m² ÷ 1 000{waste}"
    if code == "STEEL_COIL":
        return gettext("{kg} kg ÷ (1 − {pct} %) × {w} mm ÷ largeur de feuille − {kg} kg").format(
            kg=_short(t.get('sheet_steel_kg')), pct=_short(t.get('coil_scrap_pct')), w=_short(t.get('coil_width_mm')))
    if code.startswith("END_STEEL_"):
        coil = gettext(" + {kg} kg de bobine").format(kg=_short(t.get('coil_loss_kg'))) if t.get("supply") == "coil" else ""
        return gettext("{n} feuilles × {m} kg").format(n=_short(t.get('n_end_sheets')), m=_short(t.get('sheet_mass_kg'))) + coil
    if code.startswith("END_VAR_"):
        return gettext("{rate} g/m² × {n} feuilles × surface de feuille ÷ 1 000").format(rate=_short(t.get('rate_g_m2')), n=_short(t.get('n_end_sheets')))
    if code.startswith("HOURS_"):
        return gettext("feuilles ÷ ({rate} feuilles/min × 60)").format(rate=_short(t.get('rate_sheets_per_min')))
    if code in CONSUMABLES:
        return f"{_short(t.get('rate_per_can'))} × {q} × (1 + {tol} %) ÷ {dn(CONSUMABLES[code][2])}"
    if code == "JC":
        return f"{q} × ({_short(t.get('bottom_g'))} + {_short(t.get('top_g'))}) g ÷ 1 000"
    if code in ("PALLET", "FRAME"):
        return f"{q} ÷ {_short(t.get('cans_per_pallet'))}"
    if code == "PADS":
        return f"{q} ÷ {_short(t.get('cans_per_pallet'))} × {_short(t.get('pads_per_pallet'))}"
    if code in ("STRAP", "FILM"):
        return gettext("{q} ÷ {c} × quantité par palette (paramètres)").format(q=q, c=_short(t.get('cans_per_pallet')))
    if code in ("ENDS_BOTTOM", "ENDS_LID"):
        return gettext("{q} pièces").format(q=q)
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
        inputs = [{"label": str(TRAIL_LABELS.get(k, k)), "value": _trail_value(k, v)} for k, v in trail.items()]
        out[line.line_no] = {"formula_id": line.formula_id, "expression": _expression(line, order), "inputs": inputs,
                             "version": _version(order, line.code)}
    return out


# ---- order actions and closure ----------------------------------------------------------------------
def issue_action(order, can_issue, summary, warnings):
    """Label, state and reason of the *Émettre* button (DS §4.2: disabled with the reason on hover)."""
    S = type(order).Status
    needs_approval = bool(summary and summary.get("requires_approval"))
    label = gettext("Soumettre à l'approbation") if order.status == S.CALCULATED and needs_approval else gettext("Émettre")
    reason = ""
    if order.status == S.PENDING_APPROVAL:
        last = order.approvals.order_by("-id").first()
        if last is None or last.decision != "approved":
            reason = gettext("En attente de la décision de la direction.")
    if any(isinstance(w, dict) and w.get("level") == "error" for w in warnings or []):
        reason = gettext("Une erreur bloquante est ouverte : corrigez le format ou les paramètres.")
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
