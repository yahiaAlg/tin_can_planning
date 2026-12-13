"""Shared model helpers: decimal fields, check constraints, currency choices."""
from decimal import Decimal

from django.db import models

# Source value (FS §6.2). Overridable through SystemSetting `steel_density_kg_m3`.
DEFAULT_STEEL_DENSITY = Decimal("7850")


class Currency(models.TextChoices):
    DZD = "DZD", "DZD"
    EUR = "EUR", "EUR"
    USD = "USD", "USD"


def dec(**kwargs):
    """Fixed-point field used for every quantity (Req. §14.7: 18 digits, 6 decimals)."""
    kwargs.setdefault("max_digits", 18)
    kwargs.setdefault("decimal_places", 6)
    return models.DecimalField(**kwargs)


def _check(model, field, lookup, suffix, nullable):
    cond = models.Q(**{f"{field}__{lookup}": 0})
    if nullable:
        cond |= models.Q(**{f"{field}__isnull": True})
    return models.CheckConstraint(condition=cond, name=f"{model}_{field}_{suffix}")


def gt_zero(model, field, nullable=False):
    """CHECK field > 0 (strictly positive values, FS §18.2.4)."""
    return _check(model, field, "gt", "gt0", nullable)


def gte_zero(model, field, nullable=False):
    """CHECK field >= 0."""
    return _check(model, field, "gte", "gte0", nullable)
