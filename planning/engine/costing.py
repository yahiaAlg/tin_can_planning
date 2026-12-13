"""Order cost (FS §16.1). Only BOM codes listed here are priced; sub-lines and
the sheet count are informational, so steel is costed once, on the kg line."""
from decimal import Decimal as D

from .types import Warn

FAMILY = {
    "STEEL": "steel", "STEEL_COIL": "steel", "END_STEEL_B": "steel", "END_STEEL_L": "steel",
    "COAT_INT_WHITE": "coatings_ink", "COAT_EXT_WHITE": "coatings_ink", "COAT_OVERPRINT": "coatings_ink", "INK": "coatings_ink",
    "N2": "welding", "SEAM_VARNISH": "welding", "POWDER": "welding", "CU_WIRE": "welding",
    "ENDS_BOTTOM": "ends_compound", "ENDS_LID": "ends_compound", "JC": "ends_compound",
    "PALLET": "packaging", "FRAME": "packaging", "PADS": "packaging", "STRAP": "packaging", "FILM": "packaging",
}


def family_of(ln):
    """Cost family of a BOM line; end-varnish lines carry theirs in the trail (one line per selected rate)."""
    if ln.trail.get("end_source") == "stamped":      # piece count of a stamped end: not bought
        return None
    return FAMILY.get(ln.code) or ln.trail.get("family")


def price_lines(lines, prices):
    """Fill unit_price / amount on priced lines; return the list of unpriced codes."""
    missing = []
    for ln in lines:
        if family_of(ln) is None:
            continue
        p = prices.get(ln.trail.get("price_code", ln.code))
        if p is None:
            missing.append(ln.code)
        else:
            ln.unit_price, ln.amount = p, ln.total * p
    return missing


def order_cost(lines, Q, scrap_kg, prices, recovery_share=D(0)):
    amounts = [ln for ln in lines if ln.amount is not None]
    if not amounts:
        return None
    families = {}
    for ln in amounts:
        fam = family_of(ln)
        families[fam] = families.get(fam, D(0)) + ln.amount
    credit = recovery_share * scrap_kg * prices.get("SCRAP", D(0))
    total = sum(families.values(), D(0)) - credit
    steel_price = prices.get("STEEL")
    return {
        "total": total, "per_1000": total / Q * 1000, "by_family": families, "scrap_credit": credit,
        "scrap_cost": scrap_kg * steel_price if steel_price is not None else None,
    }


def noprice_warning(missing):
    return Warn("W-NOPRICE", "info", "Some BOM lines have no unit price.", {"codes": missing}) if missing else None
