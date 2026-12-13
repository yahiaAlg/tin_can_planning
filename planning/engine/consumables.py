"""Per-can welding consumables (FS §10). BOM code = MaterialRate code = dict key."""
from decimal import Decimal as D

from .types import CalculationError

# code -> (designation, unit, per-can unit divisor to BOM unit, (a, b, max error %) of r = a + b·h)
CONSUMABLES = {
    "N2": ("Liquid nitrogen (Azote liquide)", "l", D(1), (D("0.000014"), D("0.000002372"), D("7.4"))),
    "SEAM_VARNISH": ("Seam varnish (Vernis)", "kg", D(1000), (D("0.00111"), D("0.000274"), D("4.0"))),
    "POWDER": ("Seam powder (Poudre)", "kg", D(1000), (D("0.02784"), D("0.000746"), D("8.3"))),
    "CU_WIRE": ("Copper wire Ø1.38 mm (Fil de cuivre)", "kg", D(1000), (D("0.04731"), D("0.012599"), D("2.5"))),
}


def estimate_rate(code, h):
    a, b, _ = CONSUMABLES[code][3]
    return a + b * h


def resolve_rates(fmt):
    """Return {code: (rate_per_can, source)}. Measured rates override the linear model."""
    out = {}
    for code in CONSUMABLES:
        if code in fmt.consumable_rates:
            out[code] = (fmt.consumable_rates[code], fmt.consumable_sources.get(code, "measured"))
        elif fmt.consumable_mode == "estimated":
            out[code] = (estimate_rate(code, fmt.h), "estimated")
        else:
            raise CalculationError("W-NORATE", f"No per-can rate for {code} on format {fmt.code}.")
    return out
