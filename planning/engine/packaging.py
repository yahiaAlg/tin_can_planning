"""Pallets, frames, layer pads, strapping, stretch film (FS §12)."""
from decimal import Decimal as D


def packaging_quantities(Q, cans_per_pallet, pads_per_pallet, strap_m, film_g):
    c = D(cans_per_pallet)
    pallets = Q / c
    return {
        "PALLET": pallets,
        "FRAME": pallets,
        "PADS": Q / c * pads_per_pallet,
        "STRAP": strap_m / c * Q,
        "FILM": film_g / 1000 / c * Q,
    }
