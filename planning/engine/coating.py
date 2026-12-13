"""Coating and ink consumption on the full sheet (FS §9, v1.2+): flan cutting follows printing, so the trim
and web are coated and printed before they are cut away."""
from decimal import Decimal as D

M2 = D("1000000")


def sheet_area_mm2(sheet):
    """W · L: the whole sheet receives the coating (FS §9.2)."""
    return sheet.W * sheet.L


def coated_area_m2(n_sheets, a_sheet, excluded, N, w_ex, h):
    """A_c = n_sheets · (W·L − δ·N·w_ex·h) / 10^6 (FS §9.2, §9.3)."""
    excl = N * w_ex * h if excluded else D(0)
    return n_sheets * (a_sheet - excl) / M2


def coating_kg(rate_g_m2, area_m2, waste_pct=D(0)):
    return rate_g_m2 * area_m2 / 1000 * (1 + waste_pct / 100)


def end_varnish_kg(rate_g_m2, n_end_sheets, sheet):
    """M = g_k · n_end_sheets · W·L / (10^6 · 1000), no exclusion zone, no waste factor (FS §11.4)."""
    return rate_g_m2 * n_end_sheets * sheet.W * sheet.L / (M2 * 1000)
