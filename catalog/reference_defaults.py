"""Initial content of the value lists (PSF workbook « Codification Produit Semi-Fini », planning workbook, FS §4, §6, §7.8).
Used by the data migration and by `seed_initial_data` (idempotent: existing rows are never modified)."""

# list_key -> rows (code, label FR, label EN, parent code, group, extra, system)
FAMILY = [("D", "Découpe", "Cutting"), ("V", "Vernissage", "Varnishing"), ("I", "Impression", "Printing")]

NATURES = [("tinplate", "Fer blanc EN 10202", "Tinplate EN 10202", "1"),
           ("eccs", "Fer chromé ECCS / TFS EN 10202", "ECCS / TFS EN 10202", "2")]

GRADES = [("TH550", "tinplate"), ("TH580", "tinplate"), ("TH435-CA", "eccs"), ("TH415-CA", "eccs")]

REF_TYPES = [("1", "Flan", "Flan"), ("2", "Disque", "Disc")]

# (code, label, group, ref type)
CUTS = [("01", "3 pièces Ø52 mm", "Flan", "1"), ("02", "3 pièces Ø65 mm", "Flan", "1"),
        ("03", "3 pièces Ø73 mm", "Flan", "1"), ("04", "3 pièces Ø99 mm", "Flan", "1"),
        ("20", "DRD Ø65 mm", "DRD", "2"), ("21", "DRD Ø83 mm", "DRD", "2"),
        ("30", "END 52 mm", "END", "2"), ("31", "END 65 mm", "END", "2"), ("32", "END 73 mm", "END", "2"),
        ("33", "END 99 mm", "END", "2"),
        ("40", "EOE 52 mm", "EOE", "2"), ("41", "EOE 65 mm", "EOE", "2"), ("42", "EOE 70 mm", "EOE", "2"),
        ("43", "EOE 73 mm", "EOE", "2"), ("44", "EOE 83 mm", "EOE", "2"), ("45", "EOE 99 mm", "EOE", "2")]

# (family, code, label FR, label EN)
PHASES = [("D", "1", "Découpe", "Cutting"),
          ("V", "1", "Vernis intérieur 1ʳᵉ couche", "Internal varnish, 1st coat"),
          ("V", "2", "Vernis intérieur 2ᵉ couche", "Internal varnish, 2nd coat"),
          ("V", "3", "Vernis extérieur", "External varnish"),
          ("I", "1", "Impression 1ʳᵉ couche", "Printing, 1st pass"),
          ("I", "2", "Impression 2ᵉ couche", "Printing, 2nd pass")]
EXECUTIONS = [("D", "1", "Coupe droite", "Straight cut"),
              ("D", "2", "Coupe quinconce (zig-zag)", "Staggered zig-zag cut"),
              ("V", "1", "Transparent", "Transparent"), ("V", "2", "Or", "Gold"), ("V", "3", "Couche blanc", "White coat"),
              ("I", "1", "Impression sans vernis", "Printing without varnish"),
              ("I", "2", "Impression avec vernis", "Printing with varnish")]

END_TYPES = [("neo", "NEO"), ("eoe", "EOE"), ("end", "END"), ("drd", "DRD")]
END_DESIGNATIONS = ["401", "211", "202", "300"]

# (code, label FR, label EN, symbol, system)
CURRENCIES = [("DZD", "Dinar algérien", "Algerian dinar", "DA", True), ("EUR", "Euro", "Euro", "€", False),
              ("USD", "Dollar US", "US dollar", "$", False)]

RATE_CATEGORIES = [("coating", "Revêtement", "Coating"), ("ink", "Encre", "Ink"), ("consumable", "Consommable", "Consumable"),
                   ("compound", "Compound de joint", "Joint compound"), ("packaging", "Emballage", "Packaging"),
                   ("steel", "Acier", "Steel"), ("scrap", "Chute", "Scrap")]
RATE_UNITS = [("g_per_m2", "g/m²", "g/m²"), ("g_per_pc", "g/pièce", "g/pc"), ("g_per_can", "g/boîte", "g/can"),
              ("l_per_can", "L/boîte", "L/can"), ("per_pallet", "par palette", "per pallet"),
              ("g_per_pallet", "g/palette", "g/pallet"), ("m_per_pallet", "m/palette", "m/pallet"),
              ("kg_per_m3", "kg/m³", "kg/m³")]

# (key, label FR, unit, default kind, read by the line check)
MACHINE_LIMITS = [
    ("sheet_width_mm", "Largeur de feuille", "mm", "range", True),
    ("sheet_length_mm", "Longueur de feuille", "mm", "range", True),
    ("thickness_mm", "Épaisseur", "mm", "range", True),
    ("coil_width_mm", "Largeur de bobine", "mm", "range", True),
    ("diameter_mm", "Diamètre du flan", "mm", "range", True),
    ("blank_height_mm", "Hauteur de flan", "mm", "range", True),
    ("strips", "Bandes", "", "range", True),
    ("piece_short_mm", "Petit côté de la pièce", "mm", "range", True),
    ("piece_long_mm", "Grand côté de la pièce", "mm", "range", True),
    ("print_area_mm", "Zone d'impression (petit côté, grand côté)", "mm", "range", True),
    ("gripper_margin_mm", "Marge des pinces", "mm", "value", False),
    ("print_start_mm", "Début d'impression", "mm", "value", False),
    ("max_cuts_per_min", "Coupes par minute (max)", "coupes/min", "value", False),
    ("line_speed_m_min", "Vitesse de ligne", "m/min", "value", False),
    ("coil_weight_kg", "Poids de bobine", "kg", "value", False),
    ("coil_bore_mm", "Diamètre intérieur de bobine", "mm", "value", False),
    ("coil_outside_mm", "Diamètre extérieur de bobine", "mm", "range", False),
    ("bundle_weight_kg", "Poids d'un fardeau", "kg", "value", False),
    ("bundle_height_mm", "Hauteur de fardeau", "mm", "value", False),
    ("length_tolerance_mm", "Tolérance de longueur", "mm", "value", False),
    ("sheets_per_min", "Feuilles par minute", "feuilles/min", "value", False),
    ("strokes_per_min", "Coups par minute", "coups/min", "value", False),
]


def rows():
    """Every default row as dict(list_key, code, label, label_en, parent=(list_key, code)|None, group, extra,
    sort_order, is_system). Parents come first so they can be resolved while inserting."""
    out = []
    add = lambda **kw: out.append({"label_en": "", "parent": None, "group": "", "extra": "", "is_system": False, **kw})
    for i, (c, fr, en) in enumerate(FAMILY, 1):
        add(list_key="psf_family", code=c, label=fr, label_en=en, sort_order=i)
    for i, (c, fr, en, digit) in enumerate(NATURES, 1):
        add(list_key="steel_nature", code=c, label=fr, label_en=en, extra=digit, sort_order=i)
    for i, (c, nature) in enumerate(GRADES, 1):
        add(list_key="steel_grade", code=c, label=c, parent=("steel_nature", nature), sort_order=i)
    for i, (c, fr, en) in enumerate(REF_TYPES, 1):
        add(list_key="psf_ref_type", code=c, label=fr, label_en=en, sort_order=i)
    for i, (c, fr, group, ref) in enumerate(CUTS, 1):
        add(list_key="psf_cut", code=c, label=fr, group=group, parent=("psf_ref_type", ref), sort_order=i)
    for i, (fam, c, fr, en) in enumerate(PHASES, 1):
        add(list_key="psf_phase", code=c, label=fr, label_en=en, parent=("psf_family", fam), sort_order=i)
    for i, (fam, c, fr, en) in enumerate(EXECUTIONS, 1):
        add(list_key="psf_execution", code=c, label=fr, label_en=en, parent=("psf_family", fam), sort_order=i)
    for i, (c, label) in enumerate(END_TYPES, 1):
        add(list_key="end_type", code=c, label=label, sort_order=i)
    for i, c in enumerate(END_DESIGNATIONS, 1):
        add(list_key="end_designation", code=c, label=c, sort_order=i)
    for i, (c, fr, en, sym, system) in enumerate(CURRENCIES, 1):
        add(list_key="currency", code=c, label=f"{c} — {fr}", label_en=f"{c} — {en}", extra=sym, is_system=system,
            sort_order=i)
    for i, (c, fr, en) in enumerate(RATE_CATEGORIES, 1):
        add(list_key="rate_category", code=c, label=fr, label_en=en, is_system=True, sort_order=i)
    for i, (c, fr, en) in enumerate(RATE_UNITS, 1):
        add(list_key="rate_unit", code=c, label=fr, label_en=en, is_system=True, sort_order=i)
    for i, (c, fr, unit, kind, system) in enumerate(MACHINE_LIMITS, 1):
        add(list_key="machine_limit", code=c, label=fr, group=kind, extra=unit, is_system=system, sort_order=i)
    return out


def seed(model):
    """Insert the missing default rows with `model` (the real or the historical ReferenceValue). Returns the number created."""
    created = 0
    for r in rows():
        parent = None
        if r["parent"]:
            parent = model.objects.filter(list_key=r["parent"][0], code=r["parent"][1]).first()
            if parent is None:
                continue
        lookup = {"list_key": r["list_key"], "code": r["code"], "parent": parent}
        if model.objects.filter(**lookup).exists():
            continue
        data = {k: v for k, v in r.items() if k not in ("parent", "list_key", "code")}
        model.objects.create(**lookup, **data)
        created += 1
    return created
