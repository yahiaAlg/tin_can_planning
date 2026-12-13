"""Initial data taken from the supplied sources (Req. §18, FS §4.3, §5.3, §6, §7.8, §10.2, §11.3, §12.2).
Prices, inks and waste factors are deliberately absent (rule 13.3.3). Values the specification does not
give are marked TO CONFIRM and listed by the seed command."""
import datetime
from decimal import Decimal as D

MM02_DATE = datetime.date(2025, 10, 26)       # Mise au Mille MM 02, effective date

SETTINGS = {                                    # key: (value, description)
    "steel_density_kg_m3": ("7850", "Steel density, kg/m³ (assumption A-1)"),
    "strap_m_per_pallet": ("11.2", "Strapping per pallet, m"),
    "film_g_per_pallet": ("355", "Stretch film per pallet, g"),
}

# code, thickness, width, length, nature, grade, active, note
SHEETS = [
    ("01", "0.15", "854", "827", "tinplate", "", True),
    ("02", "0.15", "926", "1000", "tinplate", "", True),
    ("03", "0.16", "832", "706", "tinplate", "", True),
    ("04", "0.16", "952", "926", "tinplate", "", True),
    ("05", "0.16", "997", "926", "tinplate", "", True),
    ("06", "0.17", "919", "942", "tinplate", "", True),
    ("07", "0.17", "940", "910", "tinplate", "", True),
    ("08", "0.19", "870", "899", "tinplate", "", True),
    ("09", "0.19", "870", "899", "eccs", "", False),        # duplicate of 08 in the PSF workbook
    ("10", "0.19", "900", "956", "tinplate", "", True),
    ("11", "0.19", "935", "982", "tinplate", "", True),
    ("12", "0.20", "828", "935", "tinplate", "", True),
    ("13", "0.16", "935", "956", "tinplate", "", False),    # alternate record, brief value of 1/2H OF (F-1)
    ("14", "0.15", "999", "926", "tinplate", "", False),    # alternate record, brief value of 1/6 OF (F-1)
]

MACHINES = [
    dict(code="HL1200", name="Scroll cutting line HL-1200BS3", vendor="Hengli CNC", role="coil_cut",
         limits={"coil_width_mm": [500, 1200], "sheet_length_mm": [500, 1200], "thickness_mm": [0.125, 0.525],
                 "max_cuts_per_min": 70, "line_speed_m_min": 56, "coil_weight_kg": 12000, "coil_bore_mm": 420,
                 "coil_outside_mm": [915, 1700], "bundle_weight_kg": 2100, "bundle_height_mm": 460,
                 "length_tolerance_mm": 0.15},
         source_document="Hengli CNC web page 'Scroll Cutting Line', model HL-1200BS3", source_date=None),
    dict(code="MS4", name="MetalStar 4", vendor="Koenig & Bauer", role="print_line",
         limits={"piece_short_mm": [510, 1000], "piece_long_mm": [710, 1200], "thickness_mm": [0.12, 0.40],
                 "print_area_mm": [995, 1200], "gripper_margin_mm": 3, "print_start_mm": 5},
         source_document="Koenig & Bauer brochure 'MetalStar 4' 601-61-en, technical data",
         source_date=datetime.date(2026, 11, 1)),
    dict(code="SGS120", name="Guillotine slitter SGS.120", vendor="Soudronic / Ocsam Cepak", role="flan_cut",
         limits={"sheet_width_mm": [650, 1150], "sheet_length_mm": [450, 1100], "thickness_mm": [0.14, 0.40],
                 "diameter_mm": [45, 360], "blank_height_mm": [45, 550], "strips": [2, 20]},
         source_document="Soudronic datasheet 'Series Guillotine Slitter', machine type SGS.120", source_date=None),
]

# Seeded rate profiles (FS §7.8): machine, label, max sheets/h, strokes/min, stroke mode, fixed strokes,
# line speed m/min, default. Every value comes from the datasheets; real speeds are added by the Methods Engineer.
PROFILES = [
    ("HL1200", "Catalogue", "4200", None, "derived", None, "56", True),
    ("MS4", "Catalogue", "8500", None, "derived", None, None, True),
    ("SGS120", "Catalogue, maximum", "1800", "150", "derived", None, None, True),
    ("SGS120", "Catalogue, minimum", "300", None, "derived", None, None, False),
]

# code, category, designation, rate_value, rate_unit
RATES = [
    ("COAT_INT_WHITE", "coating", "Internal white varnish (Vernis blanc intérieur)", "26", "g_per_m2"),
    ("COAT_EXT_WHITE", "coating", "External white base coat (Couche blanc extérieur)", "22", "g_per_m2"),
    ("COAT_OVERPRINT", "coating", "Overprint varnish (Vernis sur impression)", "13", "g_per_m2"),
    ("INK", "ink", "Ink (Encre) — configured per print job", None, "g_per_m2"),
    ("N2", "consumable", "Liquid nitrogen (Azote liquide)", None, "l_per_can"),
    ("SEAM_VARNISH", "consumable", "Seam varnish (Vernis)", None, "g_per_can"),
    ("POWDER", "consumable", "Seam powder (Poudre)", None, "g_per_can"),
    ("CU_WIRE", "consumable", "Copper wire Ø1.38 mm (Fil de cuivre)", None, "g_per_can"),
    ("JC", "compound", "Joint compound (price per kg)", None, "g_per_pc"),
    ("JC_NEO_99", "compound", "Joint compound — Fond NEO Ø99", "0.083", "g_per_pc"),
    ("JC_NEO_73", "compound", "Joint compound — Fond NEO Ø73", "0.058", "g_per_pc"),
    ("JC_NEO_65", "compound", "Joint compound — Fond NEO Ø65", "0.054", "g_per_pc"),
    ("JC_NEO_52", "compound", "Joint compound — Fond NEO Ø52", "0.042", "g_per_pc"),
    ("JC_EOE_70", "compound", "Joint compound — Couvercle EOE Ø70", "0.083", "g_per_pc"),
    ("JC_EOE_65", "compound", "Joint compound — Couvercle EOE Ø65", "0.083", "g_per_pc"),
    ("ENDS_BOTTOM", "compound", "Bottom ends (Fonds)", None, "per_pallet"),
    ("ENDS_LID", "compound", "Top lids (Couvercles)", None, "per_pallet"),
    ("PALLET", "packaging", "Pallets (Palettes)", "1", "per_pallet"),
    ("FRAME", "packaging", "Frames (Cadres)", "1", "per_pallet"),
    ("PADS", "packaging", "Layer pads (Intercalaires)", None, "per_pallet"),
    ("STRAP", "packaging", "Plastic strapping (Feuillard)", "11.2", "m_per_pallet"),
    ("FILM", "packaging", "Stretch film (Film étirable)", "355", "g_per_pallet"),
    ("STEEL", "steel", "Tinplate / ECCS steel (price per kg)", "7850", "kg_per_m3"),
]

# reference, type, diameter, designation, sheet, pieces per sheet (workbook), joint compound g/pc, to_confirm
ENDS = [
    ("Fond NEO Ø99", "neo", "99", "401", "12", 64, "0.083", False),
    ("Fond NEO Ø65", "neo", "65", "211", "11", 156, "0.054", False),
    ("Fond NEO Ø52", "neo", "52", "202", "10", 210, "0.042", False),
    ("Fond NEO Ø73", "neo", "73", "300", "08", 110, "0.058", False),
    ("DRD 83", "drd", "83", "", "07", 42, "0", False),
    ("DRD 65", "drd", "65", "", "03", 48, "0", False),
    # lids used by the presets: the sources give their joint compound but not their sheet -> TO CONFIRM
    ("Couvercle NEO Ø99", "neo", "99", "", "12", None, "0.083", True),
    ("Couvercle EOE Ø70", "eoe", "70", "", "08", None, "0.083", True),
    ("Couvercle EOE Ø65", "eoe", "65", "", "11", None, "0.083", True),
    ("Couvercle EOE Ø52", "eoe", "52", "", "10", None, "0", True),     # no joint compound rate given
]

_COMMON_EXPECTED = {"ENDS_BOTTOM": 1000000, "ENDS_LID": 1000000}
FORMATS = [
    dict(code="1/2H OF", designation="1/2 haute, ouverture facile", d="73", h="101", sheet="04", w="8", n_cal=36,
         cpp=3456, pads=13, bottom="Fond NEO Ø73", lid="Couvercle EOE Ø70",
         rates={"N2": "0.000236", "SEAM_VARNISH": "0.030", "POWDER": "0.106", "CU_WIRE": "1.353"},
         expected={"SHEETS": 27778, "N2": 236, "SEAM_VARNISH": 30, "POWDER": 106, "CU_WIRE": 1353, "PALLET": 290,
                   "FRAME": 290, "PADS": 3762, "STRAP": 3240, "FILM": 103, "JC": 141, **_COMMON_EXPECTED}),
    dict(code="4/4 ON", designation="4/4, ouverture normale", d="99", h="109", sheet="06", w="2.9", n_cal=24,
         cpp=1716, pads=12, bottom="Fond NEO Ø99", lid="Couvercle NEO Ø99",
         rates={"N2": "0.000284", "SEAM_VARNISH": "0.030", "POWDER": "0.110", "CU_WIRE": "1.389"},
         expected={"SHEETS": 41667, "N2": 284, "SEAM_VARNISH": 30, "POWDER": 110, "CU_WIRE": 1389, "PALLET": 583,
                   "FRAME": 583, "PADS": 6993, "STRAP": 6527, "FILM": 207, **_COMMON_EXPECTED}),
    dict(code="1/6 OF", designation="1/6 / 402, ouverture facile", d="52", h="73", sheet="02", w="3.3", n_cal=72,
         cpp=9350, pads=18, bottom="Fond NEO Ø52", lid="Couvercle EOE Ø52",
         rates={"N2": "0.000195", "SEAM_VARNISH": "0.021", "POWDER": "0.076", "CU_WIRE": "0.970"},
         expected={"SHEETS": 13889, "N2": 195, "SEAM_VARNISH": 21, "POWDER": 76, "CU_WIRE": 970, "PALLET": 107,
                   "FRAME": 107, "PADS": 1925, "STRAP": 1198, "FILM": 38, **_COMMON_EXPECTED}),
    dict(code="Thon 65 g OF", designation="Thon 65 g, ouverture facile", d="65", h="29", sheet="01", w="9.2", n_cal=104,
         cpp=13320, pads=38, bottom="Fond NEO Ø65", lid="Couvercle EOE Ø65",
         rates={"N2": "0.000081", "SEAM_VARNISH": "0.009", "POWDER": "0.052", "CU_WIRE": "0.4075"},
         expected={"SHEETS": 9615, "N2": 81, "SEAM_VARNISH": 9, "POWDER": 52, "CU_WIRE": 408, "PALLET": 75,
                   "FRAME": 75, "PADS": 2853, "STRAP": 841, "FILM": 27, **_COMMON_EXPECTED}),
]
# Tolerance in the calibration of every preset: strapping is printed from a per-can ratio rounded to 0.00324
# (FS §12.2 note 2), and the 1/2H OF sheet prints 290 pallets for an exact 289.35 (nearest = 289).
CALIBRATION_TOLERANCE = {"STRAP": 1, "PALLET": 1, "FRAME": 1}

# PSF cut products (family D, phase 1, straight cut; flans 01–10, DRD 20–29, FS §4.5): (sheet, ref_type, cut code)
PSF_CODES = [("02", "1", "01"), ("01", "1", "02"), ("04", "1", "03"), ("06", "1", "04"),   # flans 3 pièces Ø52 Ø65 Ø73 Ø99
             ("03", "2", "20"), ("07", "2", "21")]                                         # DRD Ø65, Ø83
