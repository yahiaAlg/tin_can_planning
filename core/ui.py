"""One place for the French UI vocabulary: status badges, choice labels and field labels (DS §10.3)."""

from django.utils.translation import gettext_lazy
from django.utils.translation import gettext_lazy

# domain -> value -> (label FR, bootstrap icon, css class)
STATUS_UI = {
    "order": {
        "draft": (gettext_lazy("Brouillon"), "bi-pencil-square", "badge-brouillon"),
        "calculated": (gettext_lazy("Calculé"), "bi-calculator", "badge-calcule"),
        "pending_approval": (gettext_lazy("En approbation"), "bi-hourglass-split", "badge-approbation"),
        "issued": (gettext_lazy("Émis"), "bi-check-circle-fill", "badge-emis"),
        "closed": (gettext_lazy("Clôturé"), "bi-flag", "badge-cloture"),
        "cancelled": (gettext_lazy("Annulé"), "bi-x-circle", "badge-annule"),
    },
    "format": {
        "draft": (gettext_lazy("Brouillon"), "bi-pencil-square", "badge-brouillon"),
        "released": (gettext_lazy("Validé"), "bi-check-circle-fill", "badge-valide"),
        "archived": (gettext_lazy("Archivé"), "bi-archive", "badge-archive"),
    },
    "rate": {
        "active": (gettext_lazy("Actif"), "bi-check-circle", "badge-actif"),
        "superseded": (gettext_lazy("Remplacé"), "bi-arrow-repeat", "badge-remplace"),
    },
    "flag": {  # N_geo versus N_cal
        "ok": (gettext_lazy("Conforme"), "bi-check-circle", "badge-conforme"),
        "opportunity": (gettext_lazy("Opportunité"), "bi-lightbulb", "badge-opportunite"),
        "error": (gettext_lazy("Impossible"), "bi-x-octagon", "badge-impossible"),
    },
    "calibration": {
        "pass": (gettext_lazy("Réussi"), "bi-check-circle", "badge-conforme"),
        "fail": (gettext_lazy("Échec"), "bi-x-octagon", "badge-impossible"),
        "": (gettext_lazy("Non exécuté"), "bi-dash-circle", "badge-brouillon"),
    },
    "linecheck": {
        "ok": ("OK", "bi-check-circle", "badge-conforme"),
        "warning": (gettext_lazy("Avertissement"), "bi-exclamation-triangle", "badge-avertissement"),
        "info": (gettext_lazy("Information"), "bi-info-circle", "badge-info"),
    },
    "level": {
        "error": (gettext_lazy("Erreur"), "bi-x-octagon", "badge-erreur"),
        "warning": (gettext_lazy("Avertissement"), "bi-exclamation-triangle", "badge-avertissement"),
        "info": (gettext_lazy("Info"), "bi-info-circle", "badge-info"),
    },
    "approval": {
        "pending": (gettext_lazy("En attente"), "bi-hourglass-split", "badge-brouillon"),
        "approved": (gettext_lazy("Approuvé"), "bi-check-circle", "badge-conforme"),
        "rejected": (gettext_lazy("Rejeté"), "bi-x-octagon", "badge-impossible"),
    },
}

ROLE_UI = {  # role -> (label FR, icon)
    "admin": (gettext_lazy("Administrateur"), "bi-shield-lock"),
    "methods": (gettext_lazy("Méthodes"), "bi-rulers"),
    "planner": (gettext_lazy("Planificateur"), "bi-calendar3"),
    "purchasing": (gettext_lazy("Achats"), "bi-cart"),
    "manager": (gettext_lazy("Direction"), "bi-shield-check"),
    "viewer": (gettext_lazy("Consultation"), "bi-eye"),
}

PIPELINE = [  # label, icon, machine caption (DS §5.2) : the seven phases of FS §7.1
    (gettext_lazy("Découpe de bobine"), "bi-layers", gettext_lazy("Hengli HL-1200BS3")),
    (gettext_lazy("Vernissage"), "bi-paint-bucket", gettext_lazy("MetalStar 4")),
    (gettext_lazy("Impression"), "bi-printer", gettext_lazy("MetalStar 4")),
    (gettext_lazy("Découpe des flans"), "bi-scissors", gettext_lazy("Soudronic SGS.120")),
    (gettext_lazy("Roulage / Soudage"), "bi-lightning-charge", gettext_lazy("Soudeuse")),
    (gettext_lazy("Poudrage"), "bi-wind", gettext_lazy("Poudrage")),
    (gettext_lazy("Pliage des fonds / Sertissage"), "bi-arrows-collapse", gettext_lazy("Sertisseuse")),
]

# English choice label (model) -> French label shown in <select>, tables and filters
CHOICE_LABELS_FR = {
    "---------": gettext_lazy("— choisir —"), "All": gettext_lazy("Tous"),
    "Tinplate EN 10202": gettext_lazy("Fer blanc EN 10202"), "ECCS / TFS EN 10202": gettext_lazy("Fer chromé ECCS / TFS EN 10202"),
    "Tinplate": gettext_lazy("Fer blanc"), "ECCS / TFS": gettext_lazy("Fer chromé ECCS / TFS"),
    "Straight": gettext_lazy("Droite"), "Staggered": gettext_lazy("Quinconce"), "Staggered (hexagonal)": gettext_lazy("Quinconce (hexagonale)"),
    "Coating": gettext_lazy("Revêtement"), "Ink": gettext_lazy("Encre"), "Consumable": gettext_lazy("Consommable"), "Joint compound": gettext_lazy("Compound de joint"),
    "Packaging": gettext_lazy("Emballage"), "Steel": gettext_lazy("Acier"), "Scrap": gettext_lazy("Chute"),
    "per pallet": gettext_lazy("par palette"), "g/pallet": "g/palette", "m/pallet": "m/palette", "L/can": gettext_lazy("L/boîte"),
    "g/can": gettext_lazy("g/boîte"), "g/pc": gettext_lazy("g/pièce"), "Active": gettext_lazy("Actif"), "Superseded": gettext_lazy("Remplacé"),
    "Découpe (cutting)": gettext_lazy("Découpe"), "Vernissage (varnishing)": gettext_lazy("Vernissage"), "Impression (printing)": gettext_lazy("Impression"),
    "Flan": gettext_lazy("Flan"), "Disc": gettext_lazy("Disque"), "Cutting": gettext_lazy("Découpe"), "Print line": gettext_lazy("Ligne d'impression"),
    "Flan (reading A)": gettext_lazy("Flan (lecture A)"), "Trimmed panel (reading B)": gettext_lazy("Panneau rogné (lecture B)"),
    "Sheet only (reading C)": gettext_lazy("Feuille seule (lecture C)"), "Manual": gettext_lazy("Manuel"), "Estimated (±10 %)": gettext_lazy("Estimé (±10 %)"),
    "Draft": gettext_lazy("Brouillon"), "Released": gettext_lazy("Validé"), "Archived": gettext_lazy("Archivé"), "Measured": gettext_lazy("Mesuré"),
    "Body": gettext_lazy("Corps"), "Bottom end": gettext_lazy("Fond"), "Top lid": gettext_lazy("Couvercle"), "Pass": gettext_lazy("Réussi"), "Fail": gettext_lazy("Échec"), "sheets": gettext_lazy("feuilles"),
    "Coil cutting (Découpe de bobine)": gettext_lazy("Découpe de bobine"), "Flan cutting (Découpe des flans)": gettext_lazy("Découpe des flans"),
    "Coil (cut in-house)": gettext_lazy("Bobine (découpée sur site)"), "Sheet bundles (fardeaux)": gettext_lazy("Fardeaux de feuilles"),
    "Coil": gettext_lazy("Bobine"), "Sheet bundles": gettext_lazy("Fardeaux"), "Bought (finished)": gettext_lazy("Acheté (fini)"), "Bought": gettext_lazy("Acheté"),
    "Stamped in the plant": gettext_lazy("Embouti sur site"), "Stamped": gettext_lazy("Embouti"),
    "Coil cutting": gettext_lazy("Découpe de bobine"), "Coating and printing line": gettext_lazy("Ligne de vernissage et d'impression"),
    "Flan cutting": gettext_lazy("Découpe des flans"), "Derived (flan columns per sheet)": gettext_lazy("Déduit (colonnes de flans par feuille)"),
    "Fixed number": gettext_lazy("Nombre fixe"), "Catalogue": gettext_lazy("Catalogue"), "Supplier": gettext_lazy("Fournisseur"),
    "Cutting (Découpe)": gettext_lazy("Découpe"), "Base coating (Vernissage)": gettext_lazy("Vernissage"), "Printing (Impression)": gettext_lazy("Impression"),
    "Rolling and welding": gettext_lazy("Roulage et soudage"), "Seam powder": gettext_lazy("Poudrage"), "End folding and seaming": gettext_lazy("Pliage des fonds et sertissage"),
    "Calibration (nearest)": gettext_lazy("Étalonnage (arrondi au plus proche)"), "Purchasing (round up)": gettext_lazy("Achat (arrondi supérieur)"),
    "Calculated": gettext_lazy("Calculé"), "Pending approval": gettext_lazy("En approbation"), "Issued": gettext_lazy("Émis"), "Closed": gettext_lazy("Clôturé"), "Cancelled": gettext_lazy("Annulé"),
    "Pending": gettext_lazy("En attente"), "Approved": gettext_lazy("Approuvé"), "Rejected": gettext_lazy("Rejeté"), "Approve": gettext_lazy("Approuver"), "Reject": gettext_lazy("Rejeter"),
    "Administrator": gettext_lazy("Administrateur"), "Methods Engineer": gettext_lazy("Méthodes"), "Production Planner": gettext_lazy("Planificateur"),
    "Purchasing Officer": gettext_lazy("Achats"), "Plant Manager": gettext_lazy("Direction"), "Viewer": gettext_lazy("Consultation"),
    "Create": gettext_lazy("Création"), "Update": gettext_lazy("Modification"), "Calculate": gettext_lazy("Calcul"), "Issue": gettext_lazy("Émission"), "Cancel": gettext_lazy("Annulation"),
    "Export": gettext_lazy("Export"), "Login": gettext_lazy("Connexion"), "Failed login": gettext_lazy("Échec de connexion"),
    "Straight cut": gettext_lazy("Coupe droite"), "Error (N_geo < N_cal)": gettext_lazy("Impossible (N_geo < N_cal)"),
    "Opportunity (N_geo > N_cal)": gettext_lazy("Opportunité (N_geo > N_cal)"), "OK": "OK",
}

FIELD_LABELS_FR = {
    "username": gettext_lazy("Identifiant"), "new_password1": gettext_lazy("Nouveau mot de passe"), "new_password2": gettext_lazy("Nouveau mot de passe (confirmation)"), "password": gettext_lazy("Mot de passe"), "password1": gettext_lazy("Mot de passe"), "password2": gettext_lazy("Mot de passe (confirmation)"),
    "first_name": gettext_lazy("Prénom"), "last_name": gettext_lazy("Nom"), "email": gettext_lazy("Courriel"), "role": gettext_lazy("Rôle"), "is_active": gettext_lazy("Actif"),
    "code": gettext_lazy("Code"), "nature": gettext_lazy("Nature"), "grade": gettext_lazy("Qualité d'acier"), "thickness_mm": gettext_lazy("Épaisseur (mm)"),
    "width_mm": gettext_lazy("Largeur (mm)"), "length_mm": gettext_lazy("Longueur (mm)"), "reference": gettext_lazy("Référence"), "end_type": gettext_lazy("Type de fond"),
    "diameter_mm": gettext_lazy("Diamètre (mm)"), "designation": gettext_lazy("Désignation"), "blank_diameter_mm": gettext_lazy("Diamètre du flan (mm)"),
    "sheet": gettext_lazy("Feuille"), "pieces_per_sheet_cal": gettext_lazy("Pièces par feuille (étalonné)"), "layout": gettext_lazy("Disposition"),
    "joint_compound_g_per_pc": gettext_lazy("Compound de joint (g/pièce)"), "category": gettext_lazy("Catégorie"), "rate_value": gettext_lazy("Taux"),
    "rate_unit": gettext_lazy("Unité du taux"), "unit_price": gettext_lazy("Prix unitaire"), "currency": gettext_lazy("Devise"), "effective_from": gettext_lazy("Début de validité"),
    "effective_to": gettext_lazy("Fin de validité"), "status": gettext_lazy("Statut"), "family": gettext_lazy("Famille"), "ref_type": gettext_lazy("Type de référence"),
    "cut_code": gettext_lazy("Code de coupe"), "phase": gettext_lazy("Phase"), "execution": gettext_lazy("Exécution"), "description": gettext_lazy("Description"),
    "name": gettext_lazy("Nom"), "vendor": gettext_lazy("Constructeur"), "limits": gettext_lazy("Limites (JSON)"), "rate_per_min": gettext_lazy("Cadences (JSON)"),
    "source_document": gettext_lazy("Document source"), "source_date": gettext_lazy("Date du document"),
    "height_mm": gettext_lazy("Hauteur (mm)"), "seam_overlap_mm": gettext_lazy("Recouvrement de soudure w (mm)"), "web_mm": gettext_lazy("Pont s (mm)"),
    "supply_form": gettext_lazy("Forme d'approvisionnement"), "default_supply": gettext_lazy("Approvisionnement par défaut"),
    "coil_trim_mm": gettext_lazy("Marge de largeur de bobine (mm)"), "coil_scrap_pct": gettext_lazy("Rebut de bobine (%)"),
    "bottom_end_source": gettext_lazy("Origine du fond"), "top_lid_source": gettext_lazy("Origine du couvercle"), "end_coatings": gettext_lazy("Vernis des fonds embouti"),
    "label": gettext_lazy("Libellé"), "max_sheets_per_hour": gettext_lazy("Feuilles par heure (max)"), "strokes_per_min": gettext_lazy("Coups par minute"),
    "strokes_per_sheet_mode": gettext_lazy("Coups par feuille"), "strokes_per_sheet": gettext_lazy("Coups par feuille (nombre fixe)"),
    "line_speed_m_min": gettext_lazy("Vitesse de ligne (m/min)"), "is_default": gettext_lazy("Profil par défaut"), "default_profile": gettext_lazy("Profil par défaut"),
    "calibrated_flans_per_sheet": gettext_lazy("Flans par feuille (étalonné)"),
    "cans_per_pallet": gettext_lazy("Boîtes par palette"), "pads_per_pallet": gettext_lazy("Intercalaires par palette"),
    "bottom_end": gettext_lazy("Fond"), "top_lid": gettext_lazy("Couvercle"), "consumable_mode": gettext_lazy("Mode des consommables"),
    "material": gettext_lazy("Matière"), "rate_per_can": gettext_lazy("Taux par boîte"), "source": gettext_lazy("Source"), "model_error_pct": gettext_lazy("Erreur du modèle (%)"),
    "machine": gettext_lazy("Machine"), "reference_quantity": gettext_lazy("Quantité de référence"), "expected": gettext_lazy("Valeurs imprimées (JSON)"),
    "tolerance": gettext_lazy("Tolérances (JSON)"), "text": gettext_lazy("Texte"), "confirmed_on": gettext_lazy("Date de confirmation"),
    "quantity": gettext_lazy("Quantité Q"), "scrap_tolerance_pct": gettext_lazy("Tolérance de rebut (%)"), "nesting_layout": gettext_lazy("Disposition"),
    "rounding_mode": gettext_lazy("Mode d'arrondi"), "print_spec": gettext_lazy("Spécification d'impression"), "can_format": gettext_lazy("Format"),
    "customer": gettext_lazy("Client"), "artwork_ref": gettext_lazy("Référence du visuel"), "ink_count": gettext_lazy("Nombre d'encres"),
    "ink_rate_g_per_m2": gettext_lazy("Taux d'encre (g/m²)"), "has_overprint": gettext_lazy("Vernis sur impression"),
    "seam_exclusion_mm": gettext_lazy("Zone non imprimée (mm)"), "exclusion_internal": gettext_lazy("Zone non imprimée : intérieur"),
    "exclusion_external": gettext_lazy("Zone non imprimée : extérieur"), "exclusion_ink": gettext_lazy("Zone non imprimée : encre"),
    "exclusion_overprint": gettext_lazy("Zone non imprimée : vernis"), "waste_internal_pct": gettext_lazy("Perte vernis intérieur (%)"),
    "waste_external_pct": gettext_lazy("Perte vernis extérieur (%)"), "waste_ink_pct": gettext_lazy("Perte encre (%)"),
    "waste_overprint_pct": gettext_lazy("Perte vernis sur impression (%)"), "reason": gettext_lazy("Motif"), "decision": gettext_lazy("Décision"),
    "comment": gettext_lazy("Commentaire"), "steel_density_kg_m3": gettext_lazy("Masse volumique de l'acier (kg/m³)"),
    "default_scrap_tolerance_pct": gettext_lazy("Tolérance de rebut par défaut (%)"), "approval_threshold_pct": gettext_lazy("Seuil d'approbation (%)"),
    "default_rounding_mode": gettext_lazy("Mode d'arrondi par défaut"), "strap_m_per_pallet": gettext_lazy("Feuillard par palette (m)"),
    "film_g_per_pallet": gettext_lazy("Film étirable par palette (g)"), "legal_form": gettext_lazy("Forme juridique"), "activity": gettext_lazy("Activité"),
    "department_name": gettext_lazy("Service"), "logo": gettext_lazy("Logo"), "address": gettext_lazy("Adresse"), "postal_code": gettext_lazy("Code postal"), "city": gettext_lazy("Ville"),
    "state_region": gettext_lazy("Wilaya"), "country": gettext_lazy("Pays"), "phone": gettext_lazy("Téléphone"), "fax": gettext_lazy("Fax"), "website": gettext_lazy("Site web"),
    "nif": gettext_lazy("NIF"), "nis": gettext_lazy("NIS"), "rc_number": "N° RC", "article_imposition": gettext_lazy("Article d'imposition"),
    "tva_number": gettext_lazy("N° TVA"), "tva_rate": gettext_lazy("Taux de TVA (%)"), "share_capital": gettext_lazy("Capital social"),
    "bank_name": gettext_lazy("Banque"), "bank_account": gettext_lazy("RIB / IBAN"), "q": gettext_lazy("Recherche"), "dimension": gettext_lazy("Dimension"), "user": gettext_lazy("Utilisateur"),
    "module": gettext_lazy("Module"), "action_type": gettext_lazy("Action"), "date_from": "Du", "date_to": "Au",
}

LIMIT_LABELS_FR = {
    "sheet_width_mm": gettext_lazy("Largeur de feuille (mm)"), "sheet_length_mm": gettext_lazy("Longueur de feuille (mm)"),
    "thickness_mm": gettext_lazy("Épaisseur (mm)"), "diameter_mm": gettext_lazy("Diamètre (mm)"), "blank_height_mm": gettext_lazy("Hauteur de flan (mm)"),
    "strips": gettext_lazy("Bandes"), "piece_short_mm": gettext_lazy("Petit côté de la pièce (mm)"), "piece_long_mm": gettext_lazy("Grand côté de la pièce (mm)"),
    "print_area_mm": gettext_lazy("Zone d'impression (mm)"), "gripper_margin_mm": gettext_lazy("Marge des pinces (mm)"),
    "print_start_mm": gettext_lazy("Début d'impression (mm)"), "sheets_per_min": gettext_lazy("Feuilles par minute"),
    "min_sheets_per_min": gettext_lazy("Feuilles par minute (minimum)"), "strokes_per_min": gettext_lazy("Coups par minute"),
    "sheets_per_h": gettext_lazy("Feuilles par heure"),
}

STAGE_ICONS = {"coil_cut": "bi-layers", "coat": "bi-paint-bucket", "print": "bi-printer", "flan_cut": "bi-scissors",
               "weld": "bi-lightning-charge", "powder": "bi-wind", "seam": "bi-arrows-collapse"}
STAGE_CAPTIONS = {"coil_cut": gettext_lazy("Hengli"), "coat": gettext_lazy("Vernissage"), "print": gettext_lazy("Impression"), "flan_cut": gettext_lazy("Guillotine"),
                  "weld": gettext_lazy("Soudeuse"), "powder": gettext_lazy("Poudrage"), "seam": gettext_lazy("Sertisseuse")}

# BOM line code -> French designation (the stored designation stays as the engine wrote it, e.g. in the CSV export)
BOM_NAMES_FR = {
    "SHEETS": gettext_lazy("Feuilles de fer blanc"), "STEEL": gettext_lazy("Masse d'acier"), "STEEL_NET": gettext_lazy("— surface nette du cylindre"),
    "STEEL_SEAM": gettext_lazy("— recouvrement de soudure"), "STEEL_TRIM": gettext_lazy("— rognure et pont (guillotine)"),
    "STEEL_COIL_TOTAL": gettext_lazy("Acier consommé en bobine"),
    "STEEL_COIL": gettext_lazy("— rive de bobine et rebut de bobine (approvisionnement en bobine)"),
    "COAT_INT_WHITE": gettext_lazy("Vernis blanc intérieur"), "COAT_EXT_WHITE": gettext_lazy("Couche blanc extérieur"),
    "COAT_OVERPRINT": gettext_lazy("Vernis sur impression"), "INK": gettext_lazy("Encre"), "N2": gettext_lazy("Azote liquide"), "SEAM_VARNISH": gettext_lazy("Vernis de soudure"),
    "POWDER": gettext_lazy("Poudre de soudure"), "CU_WIRE": gettext_lazy("Fil de cuivre Ø 1,38 mm"), "JC": gettext_lazy("Compound de joint"),
    "PALLET": gettext_lazy("Palettes"), "FRAME": gettext_lazy("Cadres"), "PADS": gettext_lazy("Intercalaires"), "STRAP": gettext_lazy("Feuillard plastique"), "FILM": gettext_lazy("Film étirable"),
    "HOURS_HL": gettext_lazy("Temps Hengli HL-1200BS3 (information)"),
    "HOURS_SGS": gettext_lazy("Temps Soudronic SGS.120 (information)"), "HOURS_MS4": gettext_lazy("Temps MetalStar 4 (information)"),
}
BOM_ENDS_FR = {"END_STEEL_B": gettext_lazy("Acier des fonds emboutis"), "END_STEEL_L": gettext_lazy("Acier des couvercles emboutis"),
               "ENDS_BOTTOM": gettext_lazy("Fonds"), "ENDS_LID": gettext_lazy("Couvercles")}
