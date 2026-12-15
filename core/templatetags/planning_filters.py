"""Template helpers (DS §10.3): number formatting on Decimal, status badges, form controls, querystrings."""
import json
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django import template
from django.utils.formats import number_format
from django.utils.html import format_html, format_html_join
from django.utils.translation import gettext
from django.utils.safestring import mark_safe

from core import ui
from core.i18n import tr

register = template.Library()
NARROW_NBSP = "\u202f"
DASH = "—"
DECIMALS = {"kg": 1, "kg3": 3, "g": 3, "l": 0, "pcs": 0, "m": 0, "sheets": 0, "h": 2, "pct": 2, "mm": 1, "mm2": 0, "m2": 0}


def _to_decimal(value):
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except InvalidOperation:
        return None


def _fmt(value, places):
    d = _to_decimal(value)
    if d is None:
        return DASH
    d = d.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    text = number_format(d, decimal_pos=places, use_l10n=True, force_grouping=True)
    text = text.replace("\xa0", NARROW_NBSP)
    return text.replace("-", "\u2212") if text.startswith("-") else text      # true minus


@register.filter
def qty(value, unit="pcs"):
    """Quantity with the precision of its unit; missing value -> em dash, never 0."""
    return _fmt(value, DECIMALS.get(unit, 0))


@register.filter
def num(value, places=2):
    return _fmt(value, int(places))


@register.filter
def pct2(value):
    d = _to_decimal(value)
    return DASH if d is None else f"{_fmt(d, 2)}{NARROW_NBSP}%"


@register.filter
def hours(value):
    d = _to_decimal(value)
    return DASH if d is None else f"{_fmt(d, 2)}{NARROW_NBSP}h"


@register.filter
def da_format(value, currency="DZD"):
    d = _to_decimal(value)
    if d is None:
        return DASH
    from catalog import references as refs
    symbol = refs.extra("currency", currency or "DZD") or {"DZD": "DA", "EUR": "€", "USD": "$"}.get(currency or "DZD", currency)
    return f"{_fmt(d, 2)}{NARROW_NBSP}{symbol}"


@register.filter(name="abs")
def abs_filter(value):
    d = _to_decimal(value)
    return DASH if d is None else abs(d)


@register.filter
def getitem(mapping, key):
    try:
        return mapping[key]
    except (KeyError, TypeError, IndexError):
        return None


# ---- status badges -------------------------------------------------------------------------
@register.simple_tag
def status_badge(domain, value, label=None):
    """Pill with icon and text (colour independence, DS §11): classes and labels come from core.ui."""
    text, icon, css = ui.STATUS_UI.get(domain, {}).get(value, (value or DASH, "bi-dot", "badge-brouillon"))
    return format_html('<span class="badge-app {}"><i class="bi {}" aria-hidden="true"></i>{}</span>',
                       css, icon, label or text)


@register.filter
def role_label(role):
    return ui.ROLE_UI.get(role, (role, "bi-person"))[0]


@register.filter
def role_icon(role):
    return ui.ROLE_UI.get(role, (role, "bi-person"))[1]


@register.filter
def fr(label):
    """French label of a model choice (or the label itself)."""
    return ui.CHOICE_LABELS_FR.get(str(label), label)


# ---- forms ---------------------------------------------------------------------------------
@register.filter
def flabel(field):
    return ui.FIELD_LABELS_FR.get(field.name, field.label)


@register.filter
def ctl(field):
    """Render a bound field as a Bootstrap control with French choice labels."""
    widget = field.field.widget
    input_type = getattr(widget, "input_type", "")
    css = "form-check-input" if input_type == "checkbox" else "form-select" if hasattr(widget, "choices") else "form-control"
    if field.errors:
        css += " is-invalid"
    attrs = {"class": css}
    if hasattr(widget, "choices") and not isinstance(widget.choices, type(None)):
        try:
            widget.choices = [(v, fr(l)) if not isinstance(l, (list, tuple)) else (v, l) for v, l in widget.choices]
        except (TypeError, ValueError):
            pass
    return field.as_widget(attrs=attrs)


@register.filter
def is_checkbox(field):
    return getattr(field.field.widget, "input_type", "") == "checkbox"


@register.filter
def is_hidden(field):
    return field.field.widget.is_hidden


# ---- pagination -----------------------------------------------------------------------------
@register.simple_tag(takes_context=True)
def qs(context, **kwargs):
    """Current querystring with some parameters replaced (used by pagination links)."""
    params = context["request"].GET.copy()
    for key, value in kwargs.items():
        if value in (None, ""):
            params.pop(key, None)
        else:
            params[key] = value
    return mark_safe("?" + params.urlencode()) if params else "?"


def _hidden(items):
    return format_html_join("", '<input type="hidden" name="{}" value="{}">', items)


@register.simple_tag(takes_context=True)
def colfilter_form(context):
    """The one GET form the column filter inputs belong to (`form="colfilter"`), plus a reset link while a column
    filter is active. It carries the other parameters (search bar, sort) along and drops the page."""
    get = context["request"].GET
    keep = [(k, v) for k in get for v in get.getlist(k) if not k.startswith("f_") and k != "page"]
    active = any(k.startswith("f_") and get[k].strip() for k in get)
    reset = ""
    if active:
        params = get.copy()
        for k in [k for k in params if k.startswith("f_") or k == "page"]:
            del params[k]
        reset = format_html('<div class="colfilter-active"><i class="bi bi-funnel-fill" aria-hidden="true"></i>{}'
                            ' <a href="?{}">{}</a></div>', gettext("Filtres de colonnes actifs."),
                            params.urlencode(), gettext("Effacer les filtres de colonnes"))
    return format_html('<form id="colfilter" method="get">{}<button type="submit" class="visually-hidden" '
                       'tabindex="-1">{}</button></form>{}', _hidden(keep), gettext("Filtrer"), reset)


@register.simple_tag(takes_context=True)
def hidden_params(context, *exclude):
    """Every current query parameter as a hidden input, except the named ones (forms that replace them)."""
    get = context["request"].GET
    return _hidden([(k, v) for k in get if k not in exclude for v in get.getlist(k)])


@register.simple_tag(takes_context=True)
def keep_table_params(context):
    """Hidden inputs for the page's own filter bar, so searching keeps the sort and the column filters."""
    get = context["request"].GET
    return _hidden([(k, get[k]) for k in get if k in ("sort", "per_page") or k.startswith("f_")])


@register.simple_tag(takes_context=True)
def filter_th(context, key, label=""):
    """Header cell with the 'contains' filter input of one column; Enter applies it."""
    value = context["request"].GET.get("f_" + key, "")
    return format_html('<th class="filter-cell"><input type="search" name="f_{}" value="{}" form="colfilter" '
                       'class="col-filter" placeholder="…" maxlength="100" autocomplete="off" aria-label="{}"></th>',
                       key, value, label)


@register.simple_tag(takes_context=True)
def sort_th(context, key, label, css=""):
    """Sortable column header: first click ascending, then it toggles; filters are kept, the page resets."""
    current = context["request"].GET.get("sort", "")
    active = current.lstrip("-") == key
    desc = active and current.startswith("-")
    href = qs(context, sort=("-" + key) if active and not desc else key, page=None)
    icon = ("bi-caret-down-fill" if desc else "bi-caret-up-fill") if active else "bi-arrow-down-up"
    return format_html(
        '<th class="sortable{}{}" aria-sort="{}"><a href="{}">{}<i class="bi {} sort-ico" aria-hidden="true"></i></a></th>',
        " " + css if css else "", " sorted" if active else "",
        ("descending" if desc else "ascending") if active else "none", href, label, icon)


@register.filter
def dn(value):
    """Decimal without trailing zeros, French separators (rates: 26, 0,083, 11,2)."""
    d = _to_decimal(value)
    if d is None:
        return DASH
    d = d.normalize()
    places = max(-d.as_tuple().exponent, 0)
    return _fmt(d, places)


@register.filter
def limit_label(key):
    from catalog import references as refs
    name = refs.label("machine_limit", key, default="")
    if not name:
        return ui.LIMIT_LABELS_FR.get(key, key)
    unit = refs.extra("machine_limit", key)
    return f"{name} ({unit})" if unit else name


@register.filter
def limit_unit(key):
    from catalog import references as refs
    return refs.extra("machine_limit", key)


@register.filter
def limit_value(value):
    """[min, max] -> 'min – max'; a scalar stays as it is."""
    if isinstance(value, (list, tuple)) and len(value) == 2:
        return f"{dn(value[0])} – {dn(value[1])}"
    return dn(value) if _to_decimal(value) is not None else value


# ---- formats: routing stepper and calibration delta cells ------------------------------------
@register.filter
def stage_icon(stage):
    return ui.STAGE_ICONS.get(stage, "bi-gear")


@register.filter
def stage_caption(step):
    """Machine code of a routing step, or the generic caption of its stage."""
    return step.machine.code if step.machine_id else ui.STAGE_CAPTIONS.get(step.stage, DASH)


@register.filter
def delta_class(row):
    """DS §5.2: equal -> delta-ok, within tolerance -> delta-minor, outside -> delta-alert."""
    if not isinstance(row, dict) or not row.get("ok"):
        return "delta-alert"
    diff = _to_decimal(row.get("difference"))
    return "delta-ok" if diff == 0 else "delta-minor"


@register.filter
def bom_name(designation, code):
    """French designation of a BOM line by its code; unknown codes keep the stored text."""
    if code in ui.BOM_ENDS_FR:                       # "Bottom ends (Fond NEO Ø73)" -> "Fonds (Fond NEO Ø73)"
        inner = designation.split("(", 1)[1].rstrip(")") if "(" in designation else ""
        return f"{ui.BOM_ENDS_FR[code]} ({inner})" if inner else ui.BOM_ENDS_FR[code]
    return ui.BOM_NAMES_FR.get(code, designation)


@register.filter
def pretty_json(value):
    """Indented JSON of an audit detail (display only)."""
    return json.dumps(value, indent=2, ensure_ascii=False, default=str, sort_keys=True)


@register.filter(name="msg")
def msg_filter(message):
    """A flashed message in the active language (core/i18n.py); unknown texts are shown as written."""
    return tr(message)
