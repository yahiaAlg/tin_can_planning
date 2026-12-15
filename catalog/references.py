"""Registry and helpers of the admin-editable value lists (« Listes de valeurs »).

Every business `<select>` whose options are *data* (PSF segments, steel natures and grades, end designations,
currencies, rate categories and units, machine limit parameters) reads its options from `ReferenceValue` rows.
This module declares the lists (title, code rule, parent list, who may edit, how to count the records that use
a value) and the small API the forms, models and templates use:

    choices("psf_family")                 -> [(code, label), ...]   active values only
    label("psf_family", "D")              -> "Découpe"              language aware, falls back to the code
    ReferenceSelect                       -> widget adding data-parent / optgroup / data-ref-list

Enumerations that carry engine or permission semantics (machine role, rounding mode, supply form, statuses, user
roles...) are *not* here: they stay fixed in code (see SYSTEM_ENUMS, shown read-only on the lists index).
"""
from django.utils.translation import gettext, gettext_lazy
import re
import threading
from dataclasses import dataclass, field
from typing import Callable, Optional, Tuple

from django import forms
from django.core.signals import request_finished, request_started
from django.utils.translation import get_language


# --------------------------------------------------------------------------------------------------------------
# Usage counters: how many records use a value (a used value can neither be deleted nor change its code).
# Imports are lazy: models import this module.
# --------------------------------------------------------------------------------------------------------------
def _used_psf_family(rv):
    from .models import PSFCode
    return PSFCode.objects.filter(family=rv.code).count()


def _used_psf_ref_type(rv):
    from .models import PSFCode
    return PSFCode.objects.filter(ref_type=rv.code).count()


def _used_psf_cut(rv):
    from .models import PSFCode
    qs = PSFCode.objects.filter(cut_code=rv.code)
    return qs.filter(ref_type=rv.parent.code).count() if rv.parent_id else qs.count()


def _used_psf_phase(rv):
    from .models import PSFCode
    qs = PSFCode.objects.filter(phase=rv.code)
    return qs.filter(family=rv.parent.code).count() if rv.parent_id else qs.count()


def _used_psf_execution(rv):
    from .models import PSFCode
    qs = PSFCode.objects.filter(execution=rv.code)
    return qs.filter(family=rv.parent.code).count() if rv.parent_id else qs.count()


def _used_nature(rv):
    from .models import SteelSheet
    return SteelSheet.objects.filter(nature=rv.code).count() + rv.children.count()


def _used_grade(rv):
    from .models import SteelSheet
    return SteelSheet.objects.filter(grade=rv.code).count()


def _used_end_designation(rv):
    from .models import EndSpec
    return EndSpec.objects.filter(designation=rv.code).count()


def _used_end_type(rv):
    from .models import EndSpec
    return EndSpec.objects.filter(end_type=rv.code).count()


def _used_currency(rv):
    from .models import MaterialRate
    return MaterialRate.objects.filter(currency=rv.code).count()


def _used_rate_category(rv):
    from .models import MaterialRate
    return MaterialRate.objects.filter(category=rv.code).count()


def _used_rate_unit(rv):
    from .models import MaterialRate
    return MaterialRate.objects.filter(rate_unit=rv.code).count()


def _used_machine_limit(rv):
    from .models import MachineSpec
    return sum(1 for m in MachineSpec.objects.only("limits") if rv.code in (m.limits or {}))


def _children(rv):
    return rv.children.count()


@dataclass(frozen=True)
class ListDef:
    key: str
    title: str                       # French title of the list
    singular: str                    # « une famille »
    icon: str
    description: str
    code_regex: str                  # format of the code
    code_hint: str
    max_len: int = 40
    parent: Optional[str] = None     # key of the list the parent value belongs to
    parent_label: str = ""
    group_label: str = ""            # when set the form shows a free « group » field (optgroup in the selects)
    group_choices: Tuple[str, ...] = ()
    extra_label: str = ""            # when set the form shows an « extra » field
    extra_hint: str = ""
    extra_regex: str = ""
    extra_required: bool = False
    capabilities: Tuple[str, ...] = ("manage_lists",)
    used_in: str = ""                # where the values are used (shown on the index)
    usage: Callable = lambda rv: 0
    code_upper: bool = False
    code_in_label: bool = False       # selects show « 01 — 3 pièces Ø52 mm »
    used_by_fields: Tuple[str, ...] = field(default_factory=tuple)

    @property
    def has_parent(self):
        return self.parent is not None


LISTS = {d.key: d for d in [
    ListDef("psf_family", gettext_lazy("Familles PSF"), gettext_lazy("une famille"), "bi-diagram-3",
            gettext_lazy("1ʳᵉ position du code PSF : D découpe, V vernissage, I impression."),
            r"^[A-Z]$", gettext_lazy("Une lettre majuscule"), max_len=1, used_in="Codes PSF (position 1)",
            usage=_used_psf_family, code_upper=True, code_in_label=True),
    ListDef("steel_nature", gettext_lazy("Natures d'acier"), gettext_lazy("une nature"), "bi-layers",
            gettext_lazy("Fer blanc, fer chromé… Le chiffre PSF est la 4ᵉ position du code PSF."),
            r"^[a-z][a-z0-9_]{1,9}$", gettext_lazy("Identifiant minuscule (tinplate, eccs…), 10 caractères max."), max_len=10,
            extra_label="Chiffre PSF", extra_hint=gettext_lazy("Un chiffre, unique (1 = fer blanc, 2 = fer chromé…)"),
            extra_regex=r"^\d$", extra_required=True,
            used_in=gettext_lazy("Feuilles d'acier (nature), Codes PSF (nature)"), usage=_used_nature),
    ListDef("steel_grade", gettext_lazy("Qualités d'acier"), gettext_lazy("une qualité"), "bi-award",
            gettext_lazy("TH550, TH580, TH435-CA… proposées dans la fiche d'une feuille selon sa nature."),
            r"^[A-Za-z0-9][A-Za-z0-9 ./,\-]{1,19}$", gettext_lazy("2 à 20 caractères (lettres, chiffres, - . / ,)"), max_len=20,
            parent="steel_nature", parent_label=gettext_lazy("Nature d'acier"),
            used_in=gettext_lazy("Feuilles d'acier (qualité)"), usage=_used_grade),
    ListDef("psf_ref_type", gettext_lazy("Types de référence PSF"), gettext_lazy("un type de référence"), "bi-bounding-box",
            gettext_lazy("Flan ou disque : 1ʳᵉ moitié du segment « Référence et coupe » du code PSF."),
            r"^\d$", gettext_lazy("Un chiffre"), max_len=1, used_in=gettext_lazy("Codes PSF (type de référence)"), usage=_used_psf_ref_type, code_in_label=True),
    ListDef("psf_cut", gettext_lazy("Codes de coupe PSF"), gettext_lazy("un code de coupe"), "bi-scissors",
            gettext_lazy("2ᵉ moitié du segment « Référence et coupe » : 01-10 flans, 20-29 DRD, 30-39 END, 40-49 EOE."),
            r"^\d{2}$", "Deux chiffres (01, 20, 41…)", max_len=2,
            parent="psf_ref_type", parent_label=gettext_lazy("Type de référence"),
            group_label="Groupe", group_choices=(gettext_lazy("Flan"), "DRD", "END", "EOE"),
            used_in="Codes PSF (code de coupe)", usage=_used_psf_cut, code_in_label=True),
    ListDef("psf_phase", "Phases PSF", gettext_lazy("une phase"), "bi-skip-forward",
            gettext_lazy("Phase du code PSF : dépend de la famille (découpe, vernis 1ʳᵉ couche, impression…)."),
            r"^\d$", gettext_lazy("Un chiffre"), max_len=1, parent="psf_family", parent_label=gettext_lazy("Famille"),
            used_in="Codes PSF (phase)", usage=_used_psf_phase, code_in_label=True),
    ListDef("psf_execution", gettext_lazy("Exécutions PSF"), gettext_lazy("une exécution"), "bi-palette",
            gettext_lazy("Exécution du code PSF : coupe droite / quinconce, vernis transparent / or / blanc, impression avec ou sans vernis."),
            r"^\d$", gettext_lazy("Un chiffre"), max_len=1, parent="psf_family", parent_label=gettext_lazy("Famille"),
            used_in=gettext_lazy("Codes PSF (exécution)"), usage=_used_psf_execution, code_in_label=True),
    ListDef("end_type", gettext_lazy("Types de fond / couvercle"), gettext_lazy("un type de fond"), "bi-record-circle",
            gettext_lazy("NEO, EOE, END, DRD : type de pièce de la fiche d'un fond ou d'un couvercle."),
            r"^[a-z][a-z0-9]{1,4}$", gettext_lazy("Minuscules, 5 caractères max (neo, eoe…)"), max_len=5,
            used_in=gettext_lazy("Fonds et couvercles (type)"), usage=_used_end_type),
    ListDef("end_designation", gettext_lazy("Désignations de fond"), gettext_lazy("une désignation"), "bi-tag",
            gettext_lazy("401, 211, 202, 300… : désignation commerciale d'un fond."),
            r"^[0-9A-Za-z][0-9A-Za-z\-/]{1,9}$", gettext_lazy("2 à 10 caractères"), max_len=10,
            used_in=gettext_lazy("Fonds et couvercles (désignation)"), usage=_used_end_designation),
    ListDef("currency", gettext_lazy("Devises"), gettext_lazy("une devise"), "bi-currency-exchange",
            gettext_lazy("Devises des prix. La devise par défaut (DZD) est protégée."),
            r"^[A-Z]{3}$", gettext_lazy("Code ISO sur 3 lettres"), max_len=3, extra_label="Symbole",
            extra_hint=gettext_lazy("Affiché après le montant (DA, €, $…)"), code_upper=True,
            capabilities=("manage_lists", "enter_prices"),
            used_in=gettext_lazy("Taux et matières (devise du prix)"), usage=_used_currency),
    ListDef("rate_category", gettext_lazy("Catégories de taux"), gettext_lazy("une catégorie"), "bi-droplet-half",
            gettext_lazy("Regroupement des lignes de la bibliothèque de taux. Les catégories d'origine pilotent le calcul et sont protégées."),
            r"^[a-z][a-z0-9_]{1,11}$", gettext_lazy("Minuscules, 12 caractères max"), max_len=12,
            capabilities=("manage_lists", "manage_rates"),
            used_in=gettext_lazy("Taux et matières (catégorie)"), usage=_used_rate_category),
    ListDef("rate_unit", gettext_lazy("Unités de taux"), gettext_lazy("une unité"), "bi-123",
            gettext_lazy("Unité d'un taux (g/m², g/pièce, par palette…). Les unités d'origine sont protégées."),
            r"^[a-z][a-z0-9_]{1,14}$", gettext_lazy("Minuscules, 15 caractères max"), max_len=15,
            capabilities=("manage_lists", "manage_rates"),
            used_in=gettext_lazy("Taux et matières (unité du taux)"), usage=_used_rate_unit),
    ListDef("machine_limit", gettext_lazy("Paramètres de limites machine"), gettext_lazy("un paramètre"), "bi-sliders2",
            gettext_lazy("Noms des limites d'une machine (largeur de feuille, épaisseur…). Le contrôle de ligne les lit par leur nom."),
            r"^[a-z][a-z0-9_]{1,39}$", gettext_lazy("Minuscules et _ (sheet_width_mm…)"), max_len=40,
            group_label=gettext_lazy("Saisie par défaut"), group_choices=("range", "value"),
            extra_label=gettext_lazy("Unité"), extra_hint="mm, kg, m/min…",
            capabilities=("manage_lists", "manage_machines"),
            used_in="Machines (limites)", usage=_used_machine_limit),
]}

# Fixed enumerations (engine / permission semantics): documented on the index, never editable.
SYSTEM_ENUMS = [
    (gettext_lazy("Rôle d'une machine"), gettext_lazy("Découpe de bobine, ligne de vernissage et d'impression, découpe des flans : le contrôle de ligne "
                           "applique une règle différente à chacun.")),
    (gettext_lazy("Mode d'arrondi"), gettext_lazy("Étalonnage (au plus proche) ou Achat (arrondi supérieur) : deux règles de calcul.")),
    (gettext_lazy("Forme d'approvisionnement, origine des fonds"), gettext_lazy("Bobine / fardeaux, acheté / embouti : ils décident des phases du calcul.")),
    (gettext_lazy("Disposition des fonds"), gettext_lazy("Droite ou quinconce : deux algorithmes d'imbrication.")),
    (gettext_lazy("Statuts, rôles utilisateur"), gettext_lazy("Cycle de vie des ordres et des formats, matrice des droits.")),
    (gettext_lazy("Mode des consommables, mode de coups, source d'un profil"), gettext_lazy("Choix qui pilotent des formules de cadence ou d'estimation.")),
]

CAPABILITY_LABELS = {"manage_lists": gettext_lazy("Administrateur, Méthodes"), "enter_prices": gettext_lazy("Achats"), "manage_rates": gettext_lazy("Méthodes (taux)"),
                     "manage_machines": gettext_lazy("Méthodes (machines)")}


def get_list(key):
    try:
        return LISTS[key]
    except KeyError:
        raise KeyError(f"Unknown value list {key!r}")


def can_manage(user, list_def):
    """True when the role of `user` may edit the list: any of the capabilities of the list is enough."""
    from accounts.permissions import has_capability
    if isinstance(list_def, str):
        list_def = get_list(list_def)
    return any(has_capability(user, c) for c in list_def.capabilities)


def validate_code(list_def, code):
    code = (code or "").strip()
    if list_def.code_upper:
        code = code.upper()
    if len(code) > list_def.max_len or not re.match(list_def.code_regex, code):
        raise ValueError(f"{list_def.code_hint}")
    return code


# --------------------------------------------------------------------------------------------------------------
# Query API (request-scoped cache for the display labels)
# --------------------------------------------------------------------------------------------------------------
_local = threading.local()


def _cache():
    return getattr(_local, "cache", None)


def _start(**kwargs):
    _local.cache = {}


def _stop(**kwargs):
    _local.cache = None


request_started.connect(_start, dispatch_uid="refs_cache_start")
request_finished.connect(_stop, dispatch_uid="refs_cache_stop")


def clear_cache():
    if _cache() is not None:
        _local.cache = {}


def values(key, include_inactive=False):
    from .models import ReferenceValue
    qs = ReferenceValue.objects.filter(list_key=key).select_related("parent")
    return qs if include_inactive else qs.filter(is_active=True)


def _rows(key):
    cache = _cache()
    if cache is not None and key in cache:
        return cache[key]
    rows = list(values(key, include_inactive=True))
    if cache is not None:
        cache[key] = rows
    return rows


def display(rv):
    """Label of a value in the active language (English label when set, French otherwise)."""
    if (get_language() or "fr").startswith("en"):
        return rv.label_en or gettext(rv.label)   # no English label: the catalog may know the French text
    return rv.label


def label(key, code, parent_code=None, default=None):
    """Display label of a code; the code itself when it is unknown (never raises)."""
    if code in (None, ""):
        return default if default is not None else ""
    for rv in _rows(key):
        if rv.code == str(code) and (parent_code is None or (rv.parent and rv.parent.code == parent_code)):
            return display(rv)
    return default if default is not None else str(code)


def options(key, include=(), blank=False, parent_code=None):
    """Ordered option dicts {code, label, parent, group, extra} of the active values, plus the `include`d codes
    (a record keeps its archived value). The same code may appear under several parents (phase 1 of D, V and I)."""
    out, seen = [], set()
    if blank:
        out.append({"code": "", "label": "---------", "parent": "", "group": "", "extra": ""})
    for rv in _rows(key):
        if not rv.is_active and rv.code not in include:
            continue
        pcode = rv.parent.code if rv.parent_id else ""
        if parent_code is not None and pcode != parent_code:
            continue
        if (pcode, rv.code) in seen:
            continue
        seen.add((pcode, rv.code))
        text = f"{rv.code} — {display(rv)}" if LISTS[key].code_in_label else display(rv)
        out.append({"code": rv.code, "label": text, "parent": pcode, "group": rv.group, "extra": rv.extra})
    have = {o["code"] for o in out}
    for code in include:
        if code and code not in have:
            out.append({"code": code, "label": str(code), "parent": "", "group": "", "extra": ""})
    return out


def choices(key, include=(), blank=False, parent_code=None):
    """[(code, label)] of the active values (see `options`)."""
    return [(o["code"], o["label"]) for o in options(key, include, blank, parent_code)]


def codes(key, parent_code=None, active_only=True):
    """Valid codes of a list (all parents unless `parent_code` is given)."""
    return {rv.code for rv in _rows(key)
            if (rv.is_active or not active_only) and (parent_code is None or (rv.parent and rv.parent.code == parent_code))}


def exists(key, code, parent_code=None, active_only=True):
    return code in codes(key, parent_code, active_only)


def extra(key, code, default=""):
    """The « extra » field of a value (currency symbol, unit, PSF digit)."""
    for rv in _rows(key):
        if rv.code == str(code):
            return rv.extra or default
    return default


def nature_digit(nature_code):
    """PSF digit of a steel nature code (« tinplate » -> « 1 »)."""
    for rv in _rows("steel_nature"):
        if rv.code == nature_code:
            return rv.extra
    return ""


def nature_code(digit):
    for rv in _rows("steel_nature"):
        if rv.extra == str(digit):
            return rv.code
    return ""


# --------------------------------------------------------------------------------------------------------------
# Select widget
# --------------------------------------------------------------------------------------------------------------
class ReferenceSelect(forms.Select):
    """Select fed by a value list. Options carry `data-parent` (code of the parent value, for the dependent filtering
    done by static/js/ref_select.js) and `data-extra`, and are grouped in `<optgroup>`s when the values have a group.
    `data-ref-list` lets the script add the « + » quick-add button for the roles that may edit the list.
    `meta` is aligned with `choices`, because the same code can appear under several parents."""

    def __init__(self, list_key, meta=None, attrs=None, optgroups=True):
        super().__init__(attrs)
        self.list_key = list_key
        self.meta = meta or []
        self.use_optgroups = optgroups      # False: the group is only exposed as data-group (machine limits)

    def build_attrs(self, base_attrs, extra_attrs=None):
        attrs = super().build_attrs(base_attrs, extra_attrs)
        attrs.setdefault("data-ref-list", self.list_key)
        return attrs

    def _meta(self, index):
        return self.meta[index] if 0 <= index < len(self.meta) else {}

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex=subindex, attrs=attrs)
        m = self._meta(index)
        if m.get("parent"):
            option["attrs"]["data-parent"] = m["parent"]
        if m.get("extra"):
            option["attrs"]["data-extra"] = m["extra"]
        if not self.use_optgroups and m.get("group"):
            option["attrs"]["data-group"] = m["group"]
        return option

    def optgroups(self, name, value, attrs=None):
        if not self.use_optgroups or not any(m.get("group") for m in self.meta):
            return super().optgroups(name, value, attrs)
        selected = {str(v) for v in value}
        groups, order = {}, []
        for index, (code, text) in enumerate(self.choices):
            g = self._meta(index).get("group", "")
            if g not in groups:
                groups[g] = []
                order.append(g)
            groups[g].append(self.create_option(name, code, text, str(code) in selected, index, attrs=attrs))
        return [(g or None, groups[g], i) for i, g in enumerate(order)]


def select_for(key, include=(), blank=True, attrs=None, parent_code=None, optgroups=True):
    """(choices, widget) pair for a ChoiceField fed by the list `key`."""
    opts = options(key, include=include, blank=blank, parent_code=parent_code)
    return [(o["code"], o["label"]) for o in opts], ReferenceSelect(key, meta=opts, attrs=attrs, optgroups=optgroups)


def is_range_parameter(code):
    """True for a machine-limit parameter the line check reads as a [min, max] range."""
    for rv in _rows("machine_limit"):
        if rv.code == code:
            return rv.group != "value"
    return False
