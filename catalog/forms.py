from django.utils.translation import gettext, gettext_lazy, ngettext
from django import forms
from django.core.exceptions import ValidationError

from . import references as refs
from .models import EndSpec, MachineRateProfile, MachineSpec, MaterialRate, PSFCode, ReferenceValue, SteelSheet


# ---- value lists in forms --------------------------------------------------------------------------------
def ref_field(form, name, key, required=None, include=(), depends=None, attrs=None):
    """Replace the model field `name` of `form` by a select fed by the value list `key`. The current value of the
    record stays selectable even when it has been archived since. `depends` = id of the select whose value filters
    this one (phase / execution by family, cut code by reference type): see static/js/ref_select.js."""
    old = form.fields[name]
    current = form.initial.get(name) or getattr(form.instance, name, "") or ""
    opts, widget = refs.select_for(key, include=tuple(include) + ((current,) if current else ()), blank=True,
                                   attrs={**(attrs or {}), **({"data-depends": depends} if depends else {})})
    form.fields[name] = forms.ChoiceField(
        choices=opts, widget=widget, label=old.label, help_text=old.help_text,
        required=old.required if required is None else required)
    return form.fields[name]


class SheetSelect(forms.Select):
    """Sheet select whose options carry the sheet data used by the builders (thickness, size, nature, mass...)."""

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex=subindex, attrs=attrs)
        sheet = getattr(value, "instance", None)
        if sheet is not None:
            n = lambda v: f"{v.normalize():f}"
            option["attrs"].update({
                "data-thickness": n(sheet.thickness_mm), "data-width": n(sheet.width_mm), "data-length": n(sheet.length_mm),
                "data-nature": sheet.nature, "data-nature-digit": refs.nature_digit(sheet.nature),
                "data-nature-label": refs.label("steel_nature", sheet.nature), "data-grade": sheet.grade,
                "data-mass": f"{sheet.mass_kg:.3f}", "data-code": sheet.code})
        return option


def sheet_label(sheet):
    n = lambda v: f"{v.normalize():f}".replace(".", ",")
    return gettext("{code} — ép. {t} mm · {w} × {l} mm").format(code=sheet.code, t=n(sheet.thickness_mm), w=n(sheet.width_mm), l=n(sheet.length_mm))


def style_sheet_field(field):
    field.widget = SheetSelect(attrs={"data-sheet-select": "1"})
    field.label_from_instance = sheet_label
    field.widget.choices = field.choices          # rebuild the options with the new label and widget
    return field


class SteelSheetForm(forms.ModelForm):
    """After validation, `self.duplicates` lists sheets with the same t × W × L (warning W-DUP-DIM)."""

    class Meta:
        model = SteelSheet
        fields = ("code", "nature", "grade", "thickness_mm", "width_mm", "length_mm", "default_supply",
                  "coil_trim_mm", "coil_scrap_pct", "is_active")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        ref_field(self, "nature", "steel_nature")
        grade = ref_field(self, "grade", "steel_grade", required=False, depends="id_nature")
        grade.help_text = gettext("Liste « Qualités d'acier » (filtrée par la nature).")

    def clean_grade(self):
        grade = self.cleaned_data.get("grade", "")
        nature = self.data.get(self.add_prefix("nature"), "")
        if grade and nature:
            rows = [rv for rv in refs.values("steel_grade", include_inactive=True) if rv.code == grade]
            if rows and not any(rv.parent and rv.parent.code == nature for rv in rows):
                raise ValidationError(gettext("Cette qualité n'appartient pas à la nature choisie."))
        return grade

    def clean(self):
        data = super().clean()
        keys = ("thickness_mm", "width_mm", "length_mm")
        if all(data.get(k) for k in keys):
            probe = SteelSheet(**{k: data[k] for k in keys})
            probe.pk = self.instance.pk
            self.duplicates = list(probe.find_duplicates())
        else:
            self.duplicates = []
        return data


def active_coating_rates():
    """Active rows of category coating: the only values an end varnish can be chosen from (rule 18.1.16)."""
    return MaterialRate.objects.filter(category=MaterialRate.Category.COATING,
                                       status=MaterialRate.Status.ACTIVE).order_by("code")


class EndSpecForm(forms.ModelForm):
    class Meta:
        model = EndSpec
        fields = ("reference", "end_type", "diameter_mm", "designation", "blank_diameter_mm", "sheet",
                  "pieces_per_sheet_cal", "layout", "joint_compound_g_per_pc", "source", "end_coatings")
        widgets = {"source": forms.RadioSelect, "end_coatings": forms.CheckboxSelectMultiple}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["sheet"].queryset = SteelSheet.objects.filter(is_active=True)
        style_sheet_field(self.fields["sheet"])
        ref_field(self, "end_type", "end_type")
        ref_field(self, "designation", "end_designation", required=False)
        self.fields["end_coatings"].queryset = active_coating_rates()
        self.fields["end_coatings"].label_from_instance = \
            lambda r: f"{r.code} — {r.designation} ({r.rate_value:f} g/m²)" if r.rate_value is not None else r.code


class MaterialRateForm(forms.ModelForm):
    """Rates for Methods Engineer / Admin. The price field exists only for roles allowed to enter prices
    (rule 13.3.2); for the others a new version inherits the price of the version it replaces."""

    class Meta:
        model = MaterialRate
        fields = ("code", "category", "designation", "rate_value", "rate_unit", "unit_price", "currency",
                  "effective_from", "effective_to", "status")
        widgets = {"effective_from": forms.DateInput(attrs={"type": "date"}),
                   "effective_to": forms.DateInput(attrs={"type": "date"})}

    def __init__(self, *args, can_price=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.can_price = can_price
        ref_field(self, "category", "rate_category")
        ref_field(self, "rate_unit", "rate_unit")
        if can_price:
            ref_field(self, "currency", "currency")
        else:
            del self.fields["unit_price"]
            del self.fields["currency"]

    def save(self, commit=True):
        rate = super().save(commit=False)
        if not self.can_price and rate.pk is None:
            previous = (MaterialRate.objects.filter(code=rate.code, effective_from__lt=rate.effective_from)
                        .order_by("-effective_from").first())
            if previous:
                rate.unit_price, rate.currency = previous.unit_price, previous.currency
        if commit:
            rate.save()
        return rate


class RatePriceForm(forms.Form):
    """Purchasing: a price change is a new version of the rate with its own effective date."""

    unit_price = forms.DecimalField(min_value=0, decimal_places=6, max_digits=18)
    currency = forms.ChoiceField(choices=[])
    effective_from = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))

    def __init__(self, *args, rate, **kwargs):
        super().__init__(*args, **kwargs)
        self.rate = rate
        self.fields["currency"].choices = refs.choices("currency", include=(rate.currency,))
        self.fields["currency"].initial = rate.currency
        self.fields["unit_price"].initial = rate.unit_price

    def clean_effective_from(self):
        day = self.cleaned_data["effective_from"]
        latest = MaterialRate.objects.filter(code=self.rate.code).order_by("-effective_from").first()
        if latest and day <= latest.effective_from:
            raise ValidationError(f"The new version must start after {latest.effective_from}.")
        return day

    def save(self):
        r, d = self.rate, self.cleaned_data
        new = MaterialRate(code=r.code, category=r.category, designation=r.designation, rate_value=r.rate_value,
                           rate_unit=r.rate_unit, unit_price=d["unit_price"], currency=d["currency"],
                           effective_from=d["effective_from"])
        new.full_clean()
        new.save()      # the signal supersedes the previous active version
        return new


class PSFCodeForm(forms.ModelForm):
    """The six segments are selects fed by the value lists; the description is generated from their labels."""

    class Meta:
        model = PSFCode
        fields = ("family", "sheet", "nature", "ref_type", "cut_code", "phase", "execution", "description")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        ref_field(self, "family", "psf_family")
        ref_field(self, "ref_type", "psf_ref_type")
        ref_field(self, "cut_code", "psf_cut", depends="id_ref_type")
        ref_field(self, "phase", "psf_phase", depends="id_family")
        ref_field(self, "execution", "psf_execution", depends="id_family")
        style_sheet_field(self.fields["sheet"])
        self.fields["sheet"].queryset = SteelSheet.objects.filter(is_active=True)
        # Nature: the value stored is the PSF digit of the steel nature list; it follows the chosen sheet.
        natures = [rv for rv in refs.values("steel_nature") if rv.extra]
        self.fields["nature"] = forms.ChoiceField(
            choices=[("", "---------")] + [(rv.extra, refs.display(rv)) for rv in natures],
            widget=refs.ReferenceSelect("steel_nature", meta=[{}] + [{"extra": rv.code} for rv in natures],
                                        attrs={"data-follows-sheet": "1", "data-ref-noadd": "1"}),
            label=self.fields["nature"].label, help_text=gettext("Suit la nature de la feuille choisie."))
        d = self.fields["description"]
        d.help_text = gettext("Générée à partir des six segments ; saisissez un texte pour la remplacer.")
        d.widget.attrs["placeholder"] = gettext("Générée automatiquement")
        d.widget.attrs["data-auto-description"] = "1"

    def clean(self):
        data = super().clean()
        if not self.errors and data.get("sheet"):
            self.instance.family, self.instance.sheet = data["family"], data["sheet"]
            self.instance.nature, self.instance.ref_type = data["nature"], data["ref_type"]
            self.instance.cut_code, self.instance.phase = data["cut_code"], data["phase"]
            self.instance.execution = data["execution"]
            code = self.instance.build_code()
            if PSFCode.objects.filter(code=code).exclude(pk=self.instance.pk).exists():
                raise ValidationError(f"PSF code {code} already exists.")
        return data


class MachineSpecForm(forms.ModelForm):
    """Identity of a machine. Its limits are edited as line items (`MachineLimitFormSet`), not as a JSON text."""

    class Meta:
        model = MachineSpec
        fields = ("code", "name", "vendor", "role", "source_document", "source_date")
        widgets = {"source_date": forms.DateInput(attrs={"type": "date"})}


def _num(value):
    """Decimal -> int when whole, float otherwise (JSON numbers: 500, 0.125)."""
    return int(value) if value == value.to_integral_value() else float(value)


class MachineLimitLineForm(forms.Form):
    """One limit of a machine: a parameter of the list `machine_limit`, as a [min, max] range or a single value."""

    KINDS = [("range", "Plage (min – max)"), ("value", "Valeur seule")]

    parameter = forms.ChoiceField(choices=[], required=False, label=gettext_lazy("Paramètre"))
    kind = forms.ChoiceField(choices=KINDS, initial="range", label=gettext_lazy("Type"), required=False)
    min_value = forms.DecimalField(required=False, max_digits=18, decimal_places=6, label=gettext_lazy("Min"))
    max_value = forms.DecimalField(required=False, max_digits=18, decimal_places=6, label=gettext_lazy("Max"))
    value = forms.DecimalField(required=False, max_digits=18, decimal_places=6, label=gettext_lazy("Valeur"))

    def __init__(self, *args, current_params=(), **kwargs):
        super().__init__(*args, **kwargs)
        opts, widget = refs.select_for("machine_limit", include=tuple(current_params), blank=True,
                                       attrs={"class": "limit-param", "data-ref-bare": "1"}, optgroups=False)
        self.fields["parameter"].widget = widget          # widget first: assigning `choices` feeds the widget
        self.fields["parameter"].choices = opts
        for name in ("min_value", "max_value", "value"):
            self.fields[name].widget.attrs.update({"step": "any", "inputmode": "decimal"})

    def clean(self):
        data = super().clean()
        param, kind = data.get("parameter"), data.get("kind") or "range"
        lo, hi, val = data.get("min_value"), data.get("max_value"), data.get("value")
        if not param:
            if any(v is not None for v in (lo, hi, val)):
                self.add_error("parameter", gettext("Choisissez le paramètre de cette ligne."))
            return data
        if kind == "range":
            if lo is None or hi is None:
                self.add_error("max_value" if lo is not None else "min_value", gettext("Min et max sont obligatoires pour une plage."))
            elif lo > hi:
                self.add_error("max_value", gettext("Le min dépasse le max."))
        else:
            if val is None:
                self.add_error("value", gettext("La valeur est obligatoire."))
            elif refs.is_range_parameter(param) and any(rv.is_system for rv in refs.values("machine_limit")
                                                        if rv.code == param):
                self.add_error("kind", gettext("Le contrôle de ligne lit ce paramètre comme une plage (min – max)."))
        data["kind"] = kind
        return data

    def limit(self):
        """(parameter, JSON value) of a valid, non-empty line."""
        d = self.cleaned_data
        if d["kind"] == "range":
            return d["parameter"], [_num(d["min_value"]), _num(d["max_value"])]
        return d["parameter"], _num(d["value"])


class BaseMachineLimitFormSet(forms.BaseFormSet):
    def __init__(self, *args, current_params=(), **kwargs):
        self.current_params = tuple(current_params)
        super().__init__(*args, **kwargs)

    def get_form_kwargs(self, index):
        return {**super().get_form_kwargs(index), "current_params": self.current_params}

    @property
    def empty_form(self):
        form = self.form(auto_id=self.auto_id, prefix=self.add_prefix("__prefix__"), empty_permitted=True,
                         use_required_attribute=False, current_params=self.current_params)
        self.add_fields(form, None)
        return form

    def clean(self):
        super().clean()
        seen = set()
        for form in self.forms:
            if self.can_delete and self._should_delete_form(form):
                continue
            param = getattr(form, "cleaned_data", {}).get("parameter")
            if not param:
                continue
            if param in seen:
                raise ValidationError(gettext("Le paramètre « {label} » est saisi deux fois.").format(label=refs.label('machine_limit', param)))
            seen.add(param)

    def to_limits(self, preserved=None):
        """The `limits` dict built from the valid lines; `preserved` keeps entries of an older shape untouched."""
        limits = dict(preserved or {})
        for form in self.forms:
            if self.can_delete and self._should_delete_form(form):
                continue
            if getattr(form, "cleaned_data", {}).get("parameter"):
                key, value = form.limit()
                limits[key] = value
        return limits


MachineLimitFormSet = forms.formset_factory(MachineLimitLineForm, formset=BaseMachineLimitFormSet, extra=0,
                                            can_delete=True)


def limits_to_lines(limits):
    """Initial lines of the formset from a stored `limits` dict, and the entries that cannot be shown as lines."""
    lines, preserved = [], {}
    for key, value in (limits or {}).items():
        if isinstance(value, (list, tuple)) and len(value) == 2 and all(isinstance(v, (int, float)) for v in value):
            lines.append({"parameter": key, "kind": "range", "min_value": value[0], "max_value": value[1]})
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            lines.append({"parameter": key, "kind": "value", "value": value})
        else:
            preserved[key] = value
    return lines, preserved


class PSFFilterForm(forms.Form):
    q = forms.CharField(required=False)
    family = forms.ChoiceField(required=False, choices=[])
    dimension = forms.CharField(required=False, max_length=2)
    nature = forms.ChoiceField(required=False, choices=[])

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["family"].choices = [("", "All")] + [(c, l) for c, l in refs.choices("psf_family")]
        self.fields["nature"].choices = [("", "All")] + [
            (rv.extra, refs.display(rv)) for rv in refs.values("steel_nature") if rv.extra]


class MachineRateProfileForm(forms.ModelForm):
    """Speed profile of a machine. A profile used by an issued order can only be archived (rule 18.1.17):
    every other field is then read only."""

    class Meta:
        model = MachineRateProfile
        fields = ("machine", "label", "max_sheets_per_hour", "strokes_per_min", "strokes_per_sheet_mode",
                  "strokes_per_sheet", "line_speed_m_min", "source", "source_date", "is_default", "is_active")
        widgets = {"source_date": forms.DateInput(attrs={"type": "date"}),
                   "strokes_per_sheet_mode": forms.RadioSelect}

    def __init__(self, *args, machine=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.locked = bool(self.instance.pk) and self.instance.is_locked()
        if machine is not None or self.instance.pk:
            self.fields["machine"].queryset = MachineSpec.objects.filter(pk=(machine or self.instance.machine).pk)
            self.fields["machine"].initial = machine or self.instance.machine
            self.fields["machine"].disabled = True
        if self.locked:
            for name, field in self.fields.items():
                if name not in ("is_active", "is_default"):
                    field.disabled = True

    def clean(self):
        data = super().clean()
        if data.get("strokes_per_sheet_mode") == MachineRateProfile.StrokeMode.DERIVED:
            data["strokes_per_sheet"] = None
        if data.get("strokes_per_min") and data.get("strokes_per_sheet_mode") == "fixed" and not data.get("strokes_per_sheet"):
            self.add_error("strokes_per_sheet", "A fixed number of strokes per sheet is required.")
        return data


class ReferenceValueForm(forms.ModelForm):
    """Create / edit one value of a list. The fields shown depend on the list (parent, group, extra)."""

    class Meta:
        model = ReferenceValue
        fields = ("code", "label", "label_en", "parent", "group", "extra", "sort_order", "is_active")

    def __init__(self, *args, list_def, **kwargs):
        super().__init__(*args, **kwargs)
        self.list_def = d = list_def
        self.instance.list_key = d.key
        f = self.fields
        f["code"].help_text = d.code_hint
        f["code"].widget.attrs.update({"maxlength": d.max_len, "autocomplete": "off"})
        f["label"].label = gettext("Libellé (français)")
        f["label_en"].label = gettext("Libellé (anglais)")
        f["label_en"].help_text = gettext("Facultatif : affiché quand l'interface est en anglais.")
        if d.has_parent:
            parents = refs.values(d.parent)
            current = self.instance.parent_id
            f["parent"].queryset = parents | ReferenceValue.objects.filter(pk=current) if current else parents
            f["parent"].label = d.parent_label
            f["parent"].required = True
            f["parent"].empty_label = "---------"
            f["parent"].label_from_instance = lambda rv: f"{rv.code} — {refs.display(rv)}"
        else:
            del f["parent"]
        if d.group_label:
            f["group"].label = d.group_label
            if d.key == "machine_limit":
                f["group"] = forms.ChoiceField(
                    choices=[("range", "Plage (min – max)"), ("value", "Valeur seule")], label=d.group_label,
                    help_text=gettext("Type de saisie proposé dans la fiche d'une machine."), initial="range")
            else:
                f["group"].help_text = gettext("Regroupe les options dans la liste déroulante.")
                f["group"].widget.attrs["list"] = "group-options"
                self.group_options = sorted({g for g in ReferenceValue.objects.filter(list_key=d.key)
                                             .exclude(group="").values_list("group", flat=True)} | set(d.group_choices))
        else:
            del f["group"]
        if d.extra_label:
            f["extra"].label = d.extra_label
            f["extra"].help_text = d.extra_hint
            f["extra"].required = d.extra_required
        else:
            del f["extra"]
        f["sort_order"].label = gettext("Ordre d'affichage")
        f["is_active"].label = gettext("Actif")
        used = bool(self.instance.pk and self.instance.usage_count())
        if self.instance.pk and (used or self.instance.is_system):
            f["code"].disabled = True
            f["code"].help_text = (gettext("Valeur système : le calcul la lit par son code.") if self.instance.is_system
                                   else gettext("Valeur utilisée : le code ne peut plus changer ; archivez-la pour en créer une nouvelle."))
        if self.instance.pk and self.instance.is_system:
            f["is_active"].disabled = True
            if "group" in f and d.key == "machine_limit":
                f["group"].disabled = True

    def clean_code(self):
        code = (self.cleaned_data.get("code") or "").strip()
        try:
            return refs.validate_code(self.list_def, code)
        except ValueError as exc:
            raise ValidationError(str(exc))

    def clean(self):
        data = super().clean()
        code = data.get("code")
        if code:
            dup = ReferenceValue.objects.filter(list_key=self.list_def.key, code=code,
                                                parent=data.get("parent") if self.list_def.has_parent else None)
            if self.instance.pk:
                dup = dup.exclude(pk=self.instance.pk)
            if dup.exists():
                self.add_error("code", gettext("Ce code existe déjà dans cette liste."))
        return data
