"""Ends, joint compound and straight-vs-hexagonal comparison (FS §11)."""
from decimal import Decimal as D

from .geometry import PI, area_to_kg, sheet_mass
from .nesting import best_count, circle_layout


def joint_compound_kg(Q, bottom_g, top_g):
    return Q * (bottom_g + top_g) / 1000


def _with_diff(points, other, radius):
    """Mark circles that have no counterpart in the other layout (comparison toggle, DS §5.2)."""
    out = []
    for cx, cy in points:
        same = any((cx - ox) ** 2 + (cy - oy) ** 2 < radius ** 2 for ox, oy in other)
        out.append({"cx": cx, "cy": cy, "diff": not same})
    return out


def _bbox(points, radius):
    if not points:
        return None
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return {"x": min(xs) - radius, "y": min(ys) - radius,
            "w": max(xs) - min(xs) + 2 * radius, "h": max(ys) - min(ys) + 2 * radius}


def layout_comparison(end, web, rho, with_geometry=False):
    """Straight vs staggered count, utilisation and steel mass for one end (TC-21).
    `with_geometry` adds drawable circles for the layout comparison panel."""
    sh = end.sheet
    n_s = best_count(sh.W, sh.L, end.blank, web, "straight")
    n_h = best_count(sh.W, sh.L, end.blank, web, "staggered")
    m_sheet = sheet_mass(sh.t, sh.W, sh.L, rho)
    per_s = m_sheet / n_s if n_s else None
    per_h = m_sheet / n_h if n_h else None
    a_circle = PI * (end.blank / 2) ** 2
    area = sh.W * sh.L
    out = {
        "reference": end.reference, "n_straight": n_s, "n_hex": n_h, "n_cal": end.pieces_cal,
        "kg_per_piece_straight": per_s, "kg_per_piece_hex": per_h,
        "kg_per_1000_straight": per_s * 1000 if per_s else None, "kg_per_1000_hex": per_h * 1000 if per_h else None,
        "util_straight": n_s * a_circle / area * 100, "util_hex": n_h * a_circle / area * 100,
        "saving_kg_per_piece": (per_s - per_h) if per_s and per_h else None,
        "saving_kg_per_1000": ((per_s - per_h) * 1000) if per_s and per_h else None,
        "saving_pct": (D(100) * (per_s - per_h) / per_s) if per_s and per_h else None,
    }
    if with_geometry and n_s and n_h:
        r = end.blank / 2
        sp, cell_s = circle_layout(sh.W, sh.L, end.blank, web, "straight")
        hp, cell_h = circle_layout(sh.W, sh.L, end.blank, web, "staggered")
        plain = lambda pts: [{"cx": x, "cy": y, "diff": False} for x, y in pts]
        out["geometry"] = {
            "sheet": {"W": sh.W, "L": sh.L}, "r": r,
            "straight": _with_diff(sp, hp, r) if len(sp) > len(hp) else plain(sp),
            "hex": _with_diff(hp, sp, r) if len(hp) > len(sp) else plain(hp),
            "bbox_straight": _bbox(sp, r), "bbox_hex": _bbox(hp, r), "cell_straight": cell_s, "cell_hex": cell_h}
    return out
