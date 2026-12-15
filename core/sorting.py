"""Column sorting and per-column text filters of the listing pages.

A view declares its columns once, `{key: orm_field or (fields...)}`, and passes its queryset through
`table_queryset`:
  * `?sort=key` ascending / `?sort=-key` descending;
  * `?f_key=text` keeps the rows whose column *contains* the text (case-insensitive). The text is matched against
    what the user reads: the French label of a choice or coded value (`fer blanc`), `oui`/`non`/`actif` for a
    yes/no column, `26/10/2025` for a date, a decimal comma for a number.
Unknown keys are ignored, so a URL can never reach a field the view did not list. The header cells are drawn by the
`{% sort_th %}` and `{% filter_th %}` template tags."""
from django.db.models import BooleanField, CharField, DateField, F, Q, TextField
from django.db.models.functions import Cast

from core import ui

SORT_PARAM = "sort"
FILTER_PREFIX = "f_"
MAX_FILTER_LENGTH = 100
TRUE_WORDS = ("oui", "yes", "actif", "active", "vrai", "true")
FALSE_WORDS = ("non", "no", "inactif", "inactive", "faux", "false")


def _fields(columns, key):
    fields = columns[key]
    return (fields,) if isinstance(fields, str) else tuple(fields)


def _resolve(model, path):
    """(model owning the last field, that field) for an ORM path such as `sheet__code`."""
    owner = model
    *relations, name = path.split("__")
    for relation in relations:
        owner = owner._meta.get_field(relation).related_model
    return owner, owner._meta.get_field(name)


def _names(value, label):
    """Every spelling of a coded value a user may type: the code, the label, its French label."""
    label = str(label)
    return [str(value), label, str(ui.CHOICE_LABELS_FR.get(label, label))]


def _coded_values(owner, field, needle):
    """Stored values whose code or label contains `needle`; None for a plain text column."""
    if field.flatchoices:
        pairs = [(v, _names(v, l)) for v, l in field.flatchoices]
    elif hasattr(owner, f"get_{field.name}_display"):          # code of an editable list (nature, family...)
        values = set(owner._default_manager.order_by().values_list(field.name, flat=True))
        pairs = [(v, _names(v, getattr(owner(**{field.name: v}), f"get_{field.name}_display")()))
                 for v in values if v not in (None, "")]
    else:
        return None
    return [v for v, names in pairs if any(needle in n.casefold() for n in names)]


def filter_queryset(request, queryset, columns):
    model, counter = queryset.model, 0
    for key in columns:
        text = request.GET.get(FILTER_PREFIX + key, "").strip()[:MAX_FILTER_LENGTH]
        if not text:
            continue
        needle, condition = text.casefold(), Q(pk__in=[])
        for path in _fields(columns, key):
            owner, field = _resolve(model, path)
            if isinstance(field, BooleanField):
                wanted = [flag for flag, words in ((True, TRUE_WORDS), (False, FALSE_WORDS))
                          if any(w.startswith(needle) for w in words)]
                condition |= Q(**{f"{path}__in": wanted})
                continue
            coded = _coded_values(owner, field, needle)
            if coded is not None:
                condition |= Q(**{f"{path}__in": coded})
            elif isinstance(field, (CharField, TextField)):
                condition |= Q(**{f"{path}__icontains": text})
            else:                                               # numbers, dates: compare with the stored text
                value = text
                if isinstance(field, DateField):                # 26/10/2025 -> 2025-10-26 (also 26/10, 10/2025)
                    value = "-".join(reversed([p.strip() for p in text.split("/")]))
                else:
                    value = text.replace(",", ".")
                counter += 1
                alias = f"cf{counter}"
                queryset = queryset.alias(**{alias: Cast(path, CharField())})
                condition |= Q(**{f"{alias}__icontains": value})
        queryset = queryset.filter(condition)
    return queryset


def sort_queryset(request, queryset, columns):
    raw = request.GET.get(SORT_PARAM, "")
    desc = raw.startswith("-")
    key = raw.lstrip("-")
    if key not in columns:
        return queryset
    order = [F(f).desc(nulls_last=True) if desc else F(f).asc(nulls_last=True) for f in _fields(columns, key)]
    return queryset.order_by(*order, "-pk" if desc else "pk")       # pk keeps the order stable between ties


def table_queryset(request, queryset, columns):
    return sort_queryset(request, filter_queryset(request, queryset, columns), columns)
