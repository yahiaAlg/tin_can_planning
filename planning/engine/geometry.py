"""Sheet mass, flan size, loss decomposition (FS §8.2, §8.3)."""
from dataclasses import dataclass
from decimal import Decimal as D

from .rounding import ifloor

PI = D("3.14159265358979323846264338327950288")
SQRT3 = D(3).sqrt()
MM3_PER_M3 = D("1000000000")


def sheet_mass(t, W, L, rho):
    return t * W * L * rho / MM3_PER_M3


def area_to_kg(area_mm2, t, rho):
    """Area in mm², thickness in mm, density in kg/m³ -> kg."""
    return area_mm2 * t * rho / MM3_PER_M3


def flan_size(d, h, w):
    return PI * d + w, h


@dataclass(frozen=True)
class FlanLayout:
    n_geo: int
    swap: bool      # False: side A = sheet width W carries the circumference; True: A = length L
    cols: int       # flans along the circumference side
    rows: int
    A: D
    B: D


def flan_layout(W, L, wf, hf, s):
    """Both orientations; the larger count wins (ties keep A = W). FS §8.3."""
    best = None
    for swap, (A, B) in ((False, (W, L)), (True, (L, W))):
        cols, rows = ifloor((A + s) / (wf + s)), ifloor((B + s) / (hf + s))
        cand = FlanLayout(cols * rows, swap, cols, rows, A, B)
        if best is None or cand.n_geo > best.n_geo:
            best = cand
    return best


def body_areas(N, d, h, w, web, sheet):
    """Per-sheet areas (mm²): net, seam overlap, trim and web (identity of rule 18.1.2)."""
    wf, hf = flan_size(d, h, w)
    area = sheet.W * sheet.L
    net, seam = N * PI * d * h, N * w * h
    trim = area - N * wf * hf
    return {"sheet": area, "net": net, "seam": seam, "trim": trim, "wf": wf, "hf": hf}
