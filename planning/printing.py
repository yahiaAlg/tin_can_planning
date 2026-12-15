"""Display-only helpers of the printed pages (DS §8): rows of the Mise au Mille, footnotes, rate footer and the
sheet drawings as black-and-white SVG. Everything is read from stored results; no quantity is recomputed except the
per-can ratio shown in the second column (stored total ÷ order quantity, shown on the Decimal)."""
from django.utils.translation import gettext, gettext_lazy, ngettext
from collections import OrderedDict
from decimal import Decimal

from django.utils.html import escape
from django.utils.safestring import mark_safe

from core import ui
from core.templatetags.planning_filters import _fmt, _to_decimal, dn

HIDDEN_CODES = frozenset({"HOURS_HL", "HOURS_SGS", "HOURS_MS4"})            # information lines, not material consumption
SUB_CODES = frozenset({"STEEL_NET", "STEEL_SEAM", "STEEL_TRIM", "STEEL_COIL"})  # loss detail: purchasing variant only
RATIO_PLACES = Decimal("0.00000001")
PART_TITLES = {"body": gettext_lazy("Corps"), "bottom_end": gettext_lazy("Fond"), "top_lid": gettext_lazy("Couvercle")}


def _name(line):
    from core.templatetags.planning_filters import bom_name
    return bom_name(line.designation, line.code)


def sheet_label(order):
    """'952×926×0,16' of the body sheet, from the stored geometry (None before calculation)."""
    sheet = ((order.frozen_results or {}).get("nesting") or {}).get("body", {}).get("sheet")
    return f"{dn(sheet['W'])}×{dn(sheet['L'])}×{dn(sheet['t'])}" if sheet else None


def _ratio(order, line, summary):
    if line.code == "SHEETS" and summary and not order.scrap_tolerance_pct and summary.get("pieces_per_sheet"):
        return f"1/{summary['pieces_per_sheet']}"
    if not order.quantity:
        return "—"
    return dn((line.total_qty / order.quantity).quantize(RATIO_PLACES))


def rows(order, lines, summary, purchasing=False):
    """Printed lines: the Mise au Mille keeps consumption lines only; the purchasing variant adds the steel detail."""
    out = []
    for line in lines:
        if line.code in HIDDEN_CODES or (line.code in SUB_CODES and not purchasing):
            continue
        name = _name(line)
        if line.code == "SHEETS" and sheet_label(order):
            name = f"Nombre de feuilles ({sheet_label(order)})"
        out.append({"line": line, "name": name, "sub": line.code in SUB_CODES,
                    "ratio": None if purchasing else _ratio(order, line, summary),
                    "estimated": (line.trail or {}).get("source") == "estimated"})
    return out


def footnotes(lines):
    """Coating rates (g/m²) and joint-compound weights per piece, as under the printed page 2."""
    by = {l.code: (l.trail or {}) for l in lines}
    coats = [(label, by[code].get("rate_g_m2")) for code, label in
             (("COAT_INT_WHITE", gettext("vernis blanc intérieur")), ("COAT_EXT_WHITE", gettext("couche blanc extérieur")),
              ("COAT_OVERPRINT", gettext("vernis sur impression")), ("INK", "encre")) if by.get(code, {}).get("rate_g_m2")]
    jc = by.get("JC", {})
    return {"coats": [{"label": l, "rate": dn(r)} for l, r in coats],
            "jc": {"bottom": dn(jc["bottom_g"]), "top": dn(jc["top_g"])} if jc.get("bottom_g") is not None else None}


def rate_footer(order):
    """Rate versions grouped by start date: 'du 26/10/2025 : CODE, CODE'. Unit prices are never read."""
    groups = OrderedDict()
    for code, info in (order.rate_versions or {}).items():
        since = str(info.get("effective_from") or "")[:10]
        label = f"{since[8:10]}/{since[5:7]}/{since[:4]}" if len(since) == 10 else "date inconnue"
        groups.setdefault(label, []).append(code)
    return [{"since": s, "codes": ", ".join(c)} for s, c in groups.items()]


# ---- sheet drawings -----------------------------------------------------------------------------------------------
INK, GREY, MID = "#000", "#d4d4d4", "#555"


def _n(value):
    return format(Decimal(str(value)).quantize(Decimal("0.01")), "f")


def _rect(x, y, w, h):
    return f"M{_n(x)} {_n(y)}h{_n(w)}v{_n(h)}h{_n(-w)}z"


def _circle(cx, cy, r):
    return f"M{_n(cx - r)} {_n(cy)}a{_n(r)} {_n(r)} 0 1 0 {_n(2 * r)} 0a{_n(r)} {_n(r)} 0 1 0 {_n(-2 * r)} 0z"


def _patterns(uid):
    return (f'<pattern id="{uid}-trim" width="6" height="6" patternUnits="userSpaceOnUse">'
            f'<path d="M0 0L6 6M6 0L0 6" stroke="{INK}" stroke-width=".6"/></pattern>'
            f'<pattern id="{uid}-skel" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
            f'<line x1="0" y1="0" x2="0" y2="5" stroke="{MID}" stroke-width="1"/></pattern>')


def sheet_svg(geo, uid):
    """One sheet as markup, drawn from the stored coordinates (same layers as static/js/nesting_view.js)."""
    W, L = Decimal(str(geo["sheet"]["W"])), Decimal(str(geo["sheet"]["L"]))
    m = max(W, L) * Decimal("0.07")
    fs = m * Decimal("0.3")
    pieces = geo.get("pieces") or []
    net = seam = unp = ""
    round_ = bool(pieces) and "r" in pieces[0]
    xs, ys = [], []
    for p in pieces:
        if "r" in p:
            cx, cy, r = Decimal(str(p["cx"])), Decimal(str(p["cy"])), Decimal(str(p["r"]))
            net += _circle(cx, cy, r)
            xs += [cx - r, cx + r]
            ys += [cy - r, cy + r]
            continue
        x, y, w, h = (Decimal(str(p[k])) for k in ("x", "y", "w", "h"))
        net += _rect(x, y, w, h)
        rot = bool(p.get("rotated"))
        if p.get("overlap"):
            ow = Decimal(str(p["overlap"]["w"]))
            seam += _rect(x, y + h - ow, w, ow) if rot else _rect(x + w - ow, y, ow, h)
        if p.get("unprinted"):
            uw = Decimal(str(p["unprinted"]["w"]))
            unp += _rect(x, y + h - uw, w, uw) if rot else _rect(x + w - uw, y, uw, h)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{_n(-m)} {_n(-m)} {_n(W + 2 * m)} {_n(L + 2 * m)}" '
           f'preserveAspectRatio="xMidYMid meet" role="img" aria-label="{escape(gettext("Plan de découpe"))} {escape(_fmt(W, 0))} × {escape(_fmt(L, 0))} mm">',
           f"<defs>{_patterns(uid)}</defs>",
           f'<rect x="0" y="0" width="{_n(W)}" height="{_n(L)}" fill="#fff"/>',
           f'<rect x="0" y="0" width="{_n(W)}" height="{_n(L)}" fill="url(#{uid}-trim)"/>']
    if round_ and xs:
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        out += [f'<rect x="{_n(x0)}" y="{_n(y0)}" width="{_n(x1 - x0)}" height="{_n(y1 - y0)}" fill="#fff"/>',
                f'<rect x="{_n(x0)}" y="{_n(y0)}" width="{_n(x1 - x0)}" height="{_n(y1 - y0)}" fill="url(#{uid}-skel)"/>']
    if net:
        out += [f'<path d="{net}" fill="#fff"/>', f'<path d="{net}" fill="{GREY}" stroke="{INK}" stroke-width=".6"/>']
    if seam:
        out.append(f'<path d="{seam}" fill="{INK}"/>')
    if unp:
        out.append(f'<path d="{unp}" fill="none" stroke="{INK}" stroke-width="1" stroke-dasharray="2 3"/>')
    out.append(f'<rect x="0" y="0" width="{_n(W)}" height="{_n(L)}" fill="none" stroke="{INK}" stroke-width="2.4"/>')
    yy, xx = -m / 2, -m / 2
    wl, ll = f"{_fmt(W, 0)} mm", f"{_fmt(L, 0)} mm"
    out.append(f'<g font-family="Inter, sans-serif" font-size="{_n(fs)}" text-anchor="middle" stroke="{INK}" stroke-width="1" fill="{INK}">'
               f'<line x1="0" y1="{_n(yy)}" x2="{_n(W)}" y2="{_n(yy)}"/><line x1="0" y1="{_n(yy - m / 8)}" x2="0" y2="{_n(yy + m / 8)}"/>'
               f'<line x1="{_n(W)}" y1="{_n(yy - m / 8)}" x2="{_n(W)}" y2="{_n(yy + m / 8)}"/>'
               f'<rect x="{_n(W / 2 - len(wl) * fs * Decimal("0.32"))}" y="{_n(yy - fs * Decimal("0.75"))}" width="{_n(len(wl) * fs * Decimal("0.64"))}" '
               f'height="{_n(fs * Decimal("1.5"))}" fill="#fff" stroke="none"/>'
               f'<text x="{_n(W / 2)}" y="{_n(yy + fs * Decimal("0.35"))}" stroke="none">{escape(wl)}</text>'
               f'<line x1="{_n(xx)}" y1="0" x2="{_n(xx)}" y2="{_n(L)}"/><line x1="{_n(xx - m / 8)}" y1="0" x2="{_n(xx + m / 8)}" y2="0"/>'
               f'<line x1="{_n(xx - m / 8)}" y1="{_n(L)}" x2="{_n(xx + m / 8)}" y2="{_n(L)}"/>'
               f'<g transform="translate({_n(xx)} {_n(L / 2)}) rotate(-90)">'
               f'<rect x="{_n(-len(ll) * fs * Decimal("0.32"))}" y="{_n(-fs * Decimal("0.75"))}" width="{_n(len(ll) * fs * Decimal("0.64"))}" '
               f'height="{_n(fs * Decimal("1.5"))}" fill="#fff" stroke="none"/>'
               f'<text x="0" y="{_n(fs * Decimal("0.35"))}" stroke="none">{escape(ll)}</text></g></g></svg>')
    return mark_safe("".join(out))


def legend_svg():
    """Grayscale legend: the same five categories as the screen drawing, told apart by fill and hatch."""
    items = [("net", gettext("Matière nette")), ("seam", gettext("Recouvrement soudure")), ("skel", gettext("Squelette")),
             ("trim", gettext("Chute / rognure")), ("unp", gettext("Zone non imprimée"))]
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 560 16" role="img" aria-label="{escape(gettext("Légende"))}">',
             f"<defs>{_patterns('lg')}</defs>", '<g font-family="Inter, sans-serif" font-size="8">']
    x = 0
    for key, label in items:
        fill = {"net": GREY, "seam": INK, "skel": "url(#lg-skel)", "trim": "url(#lg-trim)", "unp": "none"}[key]
        dash = ' stroke-dasharray="2 2"' if key == "unp" else ""
        parts.append(f'<rect x="{x}" y="3" width="12" height="10" fill="{fill}" stroke="{INK}" stroke-width=".6"{dash}/>'
                     f'<text x="{x + 16}" y="11" fill="{INK}">{escape(label)}</text>')
        x += 16 + len(label) * 4.6 + 12
    parts.append("</g></svg>")
    return mark_safe("".join(parts))


def drawings(order):
    """[{title, svg, pieces, caption}] for each part present in the stored nesting geometry."""
    nesting = (order.frozen_results or {}).get("nesting") or {}
    out = []
    for part in ("body", "bottom_end", "top_lid"):
        geo = nesting.get(part)
        if not geo or not geo.get("sheet"):
            continue
        s = geo["sheet"]
        out.append({"title": PART_TITLES[part], "svg": sheet_svg(geo, f"d-{part}"), "pieces": len(geo.get("pieces") or []),
                    "caption": f"{dn(s['W'])} × {dn(s['L'])} × {dn(s['t'])} mm"})
    return out


FAMILY_FR = {"steel": gettext_lazy("Acier"), "coatings_ink": gettext_lazy("Revêtements et encre"), "welding": gettext_lazy("Soudage"),
             "ends_compound": gettext_lazy("Fonds, couvercles et compound"), "packaging": gettext_lazy("Emballage")}


def cost_rows(cost):
    """Cost by family in the order of the design system; amounts are the stored ones."""
    if not cost:
        return []
    fam = cost.get("by_family") or {}
    return [{"label": FAMILY_FR[k], "amount": fam[k]} for k in FAMILY_FR if k in fam]
