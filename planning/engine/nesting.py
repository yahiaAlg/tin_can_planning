"""Circle nesting (straight / hexagonal) and drawable coordinates (FS §8.4, Req. §14.5).
Counts and coordinates share the same arithmetic so the drawing equals the count (TC-14)."""
from decimal import Decimal as D

from .geometry import PI, SQRT3
from .rounding import ifloor

HALF = D("0.5")


def straight_count(A, B, Dm, s):
    return max(ifloor((A + s) / (Dm + s)), 0) * max(ifloor((B + s) / (Dm + s)), 0)


def hex_count(A, B, Dm, s):
    if A < Dm or B < Dm:
        return 0
    px = Dm + s
    py = SQRT3 / 2 * px
    rows = ifloor((B - Dm) / py) + 1
    c_even = ifloor((A - Dm) / px) + 1
    c_odd = max(ifloor((A - Dm - px / 2) / px) + 1, 0)
    return -(-rows // 2) * c_even + (rows // 2) * c_odd


def best_count(W, L, Dm, s, layout):
    """Staggered keeps the straight grid as a floor, so N_hex >= N_straight always holds (rule 18.1.7)."""
    straight = straight_count(W, L, Dm, s)
    if layout != "staggered":
        return straight
    hexa = max(hex_count(W, L, Dm, s), hex_count(L, W, Dm, s))
    return max(hexa, straight)


def circle_layout(W, L, Dm, s, layout):
    """Centres of the circles and the shape of the cell around each one, in the sheet frame (x along W, y along L).

    Returns (points, cell): `cell` = {"shape": "square", "pitch": Dm+s} for the straight grid, or
    {"shape": "hexagon", "pitch": Dm+s, "circumradius": pitch/sqrt(3), "angle": 0|30} for the staggered one, where
    `angle` 0 = pointy-top hexagons (rows along x) and 30 = flat-top (rows along y, when the sheet is transposed).
    The hexagon is the Voronoi cell of the circle: a staggered layout that falls back to the straight grid
    (when the straight count is higher, rule 18.1.7) is drawn with square cells."""
    px = Dm + s
    square = {"shape": "square", "pitch": px}
    n = best_count(W, L, Dm, s, layout)
    if n == 0:
        return [], square
    r = Dm / 2
    straight = [(r + i * px, r + j * px) for i in range(ifloor((W + s) / px)) for j in range(ifloor((L + s) / px))]
    if layout != "staggered" or len(straight) >= n:
        return straight, square
    for swap, (A, B) in ((False, (W, L)), (True, (L, W))):
        if hex_count(A, B, Dm, s) == n:
            py = SQRT3 / 2 * px
            pts = []
            for row in range(ifloor((B - Dm) / py) + 1):
                off = r + (px / 2 if row % 2 else 0)
                for col in range(max(ifloor((A - Dm - (px / 2 if row % 2 else 0)) / px) + 1, 0)):
                    a, b = off + col * px, r + row * py
                    pts.append((b, a) if swap else (a, b))
            return pts, {"shape": "hexagon", "pitch": px, "circumradius": px / SQRT3, "angle": 30 if swap else 0}
    return straight, square


def circle_positions(W, L, Dm, s, layout):
    """List of (cx, cy) centres in the sheet frame (x along W, y along L)."""
    return circle_layout(W, L, Dm, s, layout)[0]


def circle_split(N, Dm, s, layout, sheet_area):
    """Skeleton / margin split of the circle loss (FS §8.4)."""
    a_circle = PI * (Dm / 2) ** 2
    cell = (SQRT3 / 2 if layout == "staggered" else D(1)) * (Dm + s) ** 2
    total = sheet_area - N * a_circle
    skeleton = min(total, N * (cell - a_circle))
    return {"circle": N * a_circle, "skeleton": skeleton, "margin": total - skeleton, "total": total}


def flan_positions(sheet, layout, wf, hf, s, N):
    """First N cells of the flan grid in the sheet frame. Each: x, y, w, h (mm)."""
    pieces = []
    cw, ch = (hf, wf) if layout.swap else (wf, hf)   # extent along sheet width / length
    ncx = ifloor((sheet.W + s) / (cw + s))
    ncy = ifloor((sheet.L + s) / (ch + s))
    for j in range(ncy):
        for i in range(ncx):
            if len(pieces) < N:
                pieces.append({"id": len(pieces) + 1, "x": i * (cw + s), "y": j * (ch + s),
                               "w": cw, "h": ch, "rotated": layout.swap})
    return pieces


def band_layout(sheet, layout, pieces):
    """Bands (strips) and cut lines drawn on the sheet preview (FS §7.5, §15): the slitter cuts the printed
    sheet into bands along the circumference side, then cross-cuts every band into flans.
    Bands stack along y when the circumference runs along the width (not swapped), along x otherwise."""
    if not pieces:
        return {"bands": [], "slits": [], "strokes": 0}
    along_x = not layout.swap
    key, size = ("y", "h") if along_x else ("x", "w")
    levels = sorted({p[key] for p in pieces})
    bands, slits = [], []
    for i, v in enumerate(levels):
        members = [p for p in pieces if p[key] == v]
        ext = max(p[size] for p in members)
        a0 = min(p["x" if along_x else "y"] for p in members)
        a1 = max(p["x" if along_x else "y"] + p["w" if along_x else "h"] for p in members)
        band = {"id": i + 1, "pieces": len(members)}
        band.update({"x": a0, "y": v, "w": a1 - a0, "h": ext} if along_x else {"x": v, "y": a0, "w": ext, "h": a1 - a0})
        bands.append(band)
        # slit lines on both long edges of the band (first / last ones are the edges of the printed sheet)
        for edge in (v, v + ext):
            line = ({"x1": 0, "y1": edge, "x2": sheet.W, "y2": edge} if along_x
                    else {"x1": edge, "y1": 0, "x2": edge, "y2": sheet.L})
            if line not in slits:
                slits.append(line)
    strokes = len({p["x" if along_x else "y"] for p in pieces})
    return {"bands": bands, "slits": slits, "strokes": strokes}
