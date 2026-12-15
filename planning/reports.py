"""Standard report data (Req. §16.2). Each function returns plain data for a page or the JSON API."""
from django.utils.translation import gettext, gettext_lazy
from collections import defaultdict
from decimal import Decimal

from django.db.models import Sum

from accounts.permissions import has_capability
from catalog.models import MachineSpec, MaterialRate
from formats.models import CanFormat, FormatConsumable

from . import presenters
from .engine.consumables import CONSUMABLES
from .models import LineCheck, LossBreakdown, ProductionOrder
from .services import end_layout_report

ACTIVE_STATUSES = ["calculated", "pending_approval", "issued", "closed"]


def _codes():
    """Format codes offered by the filters."""
    return sorted(set(CanFormat.objects.values_list("code", flat=True)))


def scrap_breakdown(user, fmt=None):
    """Skeleton, seam and trim (kg) per format and part, with the steel scrap rate; `by_format` adds the
    per-format totals the charts draw (stored kg only, summed here)."""
    qs = LossBreakdown.objects.filter(production_order__status__in=ACTIVE_STATUSES)
    if fmt:
        qs = qs.filter(production_order__can_format__code=fmt)
    qs = (qs.values("production_order__can_format__code", "part")
          .annotate(net=Sum("net_kg"), seam=Sum("seam_kg"), skeleton=Sum("skeleton_kg"),
                    margin=Sum("margin_kg"), trim=Sum("trim_kg"),
                    coil=Sum("coil_kg"))
          .order_by("production_order__can_format__code", "part"))
    rows = []
    for r in qs:
        total = r["net"] + r["seam"] + r["skeleton"] + r["margin"] + r["trim"] + r["coil"]
        rows.append({"format": r["production_order__can_format__code"], "part": r["part"],
                     "part_label": presenters.PART_LABELS.get(r["part"], r["part"]), "net_kg": r["net"],
                     "seam_kg": r["seam"], "skeleton_kg": r["skeleton"], "margin_kg": r["margin"],
                     "trim_kg": r["trim"], "coil_kg": r["coil"], "scrap_pct": (total - r["net"]) / total * 100 if total else None})
    agg = {}
    for r in rows:
        a = agg.setdefault(r["format"], dict.fromkeys(("net", "seam", "skeleton", "trim", "coil"), Decimal(0)))
        a["net"] += r["net_kg"]
        a["seam"] += r["seam_kg"]
        a["skeleton"] += r["skeleton_kg"]
        a["trim"] += r["margin_kg"] + r["trim_kg"]
        a["coil"] += r["coil_kg"]
    by_format = []
    for code, a in agg.items():
        total = sum(a.values(), Decimal(0))
        by_format.append({"format": code, **a, "total": total,
                          "scrap_pct": (total - a["net"]) / total * 100 if total else None})
    return {"rows": rows, "by_format": by_format, "formats": _codes()}


def layout_comparison(user):
    return {"rows": end_layout_report()}


def consumption_per_format(user, fmt=None, source=None):
    """Per-can and per-million consumption of every format (latest version of each code)."""
    latest = {}
    for f in CanFormat.objects.exclude(status="archived").order_by(gettext("version")):
        if not fmt or f.code == fmt:
            latest[f.code] = f
    rows = []
    consumables = FormatConsumable.objects.filter(can_format__in=latest.values())
    if source:
        consumables = consumables.filter(source=source)
    for c in consumables.select_related("can_format", "material"):
        meta = CONSUMABLES.get(c.material.code)
        div = meta[2] if meta else Decimal(1)
        rows.append({"format": c.can_format.code, "version": c.can_format.version, "item": c.material.code,
                     "per_can": c.rate_per_can, "per_million": c.rate_per_can * 1_000_000 / div,
                     "unit": meta[1] if meta else "", "source": c.source, "model_error_pct": c.model_error_pct})
    return {"rows": sorted(rows, key=lambda r: (r["format"], r["item"])), "formats": _codes()}


def cost_summary(user, fmt=None):
    """Order cost by family and per 1,000 cans (amounts come from the frozen results)."""
    rows = []
    orders = ProductionOrder.objects.filter(status__in=ACTIVE_STATUSES).select_related("can_format")
    if fmt:
        orders = orders.filter(can_format__code=fmt)
    for o in orders:
        cost = (o.frozen_results or {}).get("cost")
        if cost:
            per_1000 = {k: Decimal(str(v)) / o.quantity * 1000 for k, v in cost["by_family"].items()} if o.quantity else {}
            rows.append({"order": o.reference, "format": o.can_format.code, "quantity": o.quantity,
                         "total": cost["total"], "per_1000": cost["per_1000"], "by_family": cost["by_family"],
                         "family_per_1000": per_1000, "scrap_cost": cost.get("scrap_cost")})
    return {"rows": rows, "formats": _codes()}


def rate_history(user, category=None, status=None):
    """Rate versions and the issued orders that used each of them."""
    used = defaultdict(list)
    for o in ProductionOrder.objects.filter(status__in=["issued", "closed"]):
        for info in (o.rate_versions or {}).values():
            used[info["id"]].append(o.reference)
    show = has_capability(user, "view_prices")
    rates = MaterialRate.objects.order_by("code", "effective_from")
    if category:
        rates = rates.filter(category=category)
    if status:
        rates = rates.filter(status=status)
    return {"categories": sorted(set(MaterialRate.objects.values_list("category", flat=True))), "rows": [{
        "code": r.code, "category": r.category, "effective_from": r.effective_from, "effective_to": r.effective_to,
        "status": r.status, "rate_value": r.rate_value, "unit_price": r.unit_price if show else None,
        "orders": sorted(set(used.get(r.pk, [])))} for r in rates]}


def line_check(user, machine=None, result=None):
    checks = LineCheck.objects.select_related("production_order", "machine").filter(
        production_order__status__in=ACTIVE_STATUSES)
    if machine:
        checks = checks.filter(machine__code=machine)
    if result:
        checks = checks.filter(result=result)
    rows = [{"order": c.production_order.reference, "order_id": c.production_order_id,
             "title": presenters.CHECK_TITLES.get(c.check_code, c.check_code), "dims": presenters._dimensions(c),
             "machine": c.machine.code, "check": c.check_code,
             "result": c.result, "value": c.value, "limit_min": c.limit_min, "limit_max": c.limit_max,
             "supplier_confirmation": c.supplier_confirmation, "hours": c.hours}
            for c in checks]
    hours = {}                      # machine hours per order: the stored figure of the check that carries it
    for r in rows:
        if r["hours"] is not None:
            hours.setdefault(r["order"], {})[r["machine"]] = r["hours"]
    return {"rows": rows, "hours": [{"order": o, **m} for o, m in hours.items()],
            "machines": sorted(set(MachineSpec.objects.values_list("code", flat=True)))}


# name -> (function, capability)
REPORTS = {
    "scrap-breakdown": (scrap_breakdown, "view_reports"),
    "layout-comparison": (layout_comparison, "view_reports"),
    "consumption": (consumption_per_format, "view_reports"),
    "cost-summary": (cost_summary, "view_costs"),
    "rate-history": (rate_history, "view_reports"),
    "line-check": (line_check, "view_reports"),
}


TITLES = {  # name -> (French title, icon)
    "scrap-breakdown": (gettext_lazy("Chute d'acier par format"), "bi-scissors"),
    "layout-comparison": (gettext_lazy("Disposition droite ou quinconce"), "bi-grid-3x3-gap"),
    "consumption": (gettext_lazy("Consommations par format"), "bi-droplet-half"),
    "cost-summary": (gettext_lazy("Synthèse des coûts"), "bi-cash-stack"),
    "rate-history": (gettext_lazy("Historique des taux"), "bi-clock-history"),
    "line-check": (gettext_lazy("Contrôle de ligne"), "bi-gear-wide-connected"),
}
FILTERS = {"scrap-breakdown": ("fmt",), "consumption": ("fmt", "source"), "cost-summary": ("fmt",),
           "rate-history": ("category", "status"), "line-check": ("machine", "result"), "layout-comparison": ()}


def run(name, user, params=None):
    """Run a report with the filters it declares; unknown query parameters are ignored."""
    func, _ = REPORTS[name]
    params = params or {}
    wanted = {k: params.get(k) for k in FILTERS.get(name, ()) if params.get(k)}
    return func(user, **wanted), wanted


def available(user):
    """[(name, title, icon)] of the reports this role may open."""
    return [(n, *TITLES[n]) for n, (_, cap) in REPORTS.items() if has_capability(user, cap)]
