from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP, Decimal

EPS = Decimal("0.000000001")


def _clean(x):
    return Decimal(x).quantize(EPS, rounding=ROUND_HALF_UP)


def ifloor(x):
    """Floor with a 1e-9 tolerance against Decimal artefacts."""
    return int(_clean(x).to_integral_value(rounding=ROUND_FLOOR))


def iceil(x):
    return int(_clean(x).to_integral_value(rounding=ROUND_CEILING))


def round_nearest(x):
    """Calibration mode: half up to the nearest unit."""
    return _clean(x).quantize(Decimal(1), rounding=ROUND_HALF_UP)


def round_up(x):
    """Purchasing mode: always up to the next whole unit."""
    return Decimal(iceil(x))


def apply_mode(mode, x):
    return round_up(x) if mode == "purchasing" else round_nearest(x)
