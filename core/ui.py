"""One place for the French UI vocabulary: status badges, choice labels and field labels (DS §10.3)."""

# domain -> value -> (label FR, bootstrap icon, css class)
STATUS_UI = {
    "order": {
        "draft": ("Brouillon", "bi-pencil-square", "badge-brouillon"),
        "calculated": ("Calculé", "bi-calculator", "badge-calcule"),
        "pending_approval": ("En approbation", "bi-hourglass-split", "badge-approbation"),
        "issued": ("Émis", "bi-check-circle-fill", "badge-emis"),
        "closed": ("Clôturé", "bi-flag", "badge-cloture"),
        "cancelled": ("Annulé", "bi-x-circle", "badge-annule"),
    },
    "format": {
        "draft": ("Brouillon", "bi-pencil-square", "badge-brouillon"),
        "released": ("Validé", "bi-check-circle-fill", "badge-valide"),
        "archived": ("Archivé", "bi-archive", "badge-archive"),
    },
    "rate": {
        "active": ("Actif", "bi-check-circle", "badge-actif"),
        "superseded": ("Remplacé", "bi-arrow-repeat", "badge-remplace"),
    },
    "flag": {  # N_geo versus N_cal
        "ok": ("Conforme", "bi-check-circle", "badge-conforme"),
        "opportunity": ("Opportunité", "bi-lightbulb", "badge-opportunite"),
        "error": ("Impossible", "bi-x-octagon", "badge-impossible"),
    },
    "calibration": {
        "pass": ("Réussi", "bi-check-circle", "badge-conforme"),
        "fail": ("Échec", "bi-x-octagon", "badge-impossible"),
        "": ("Non exécuté", "bi-dash-circle", "badge-brouillon"),
    },
    "linecheck": {
        "ok": ("OK", "bi-check-circle", "badge-conforme"),
        "warning": ("Avertissement", "bi-exclamation-triangle", "badge-avertissement"),
        "info": ("Information", "bi-info-circle", "badge-info"),
    },
    "level": {
        "error": ("Erreur", "bi-x-octagon", "badge-erreur"),
        "warning": ("Avertissement", "bi-exclamation-triangle", "badge-avertissement"),
        "info": ("Info", "bi-info-circle", "badge-info"),
    },
    "approval": {
        "pending": ("En attente", "bi-hourglass-split", "badge-brouillon"),
        "approved": ("Approuvé", "bi-check-circle", "badge-conforme"),
        "rejected": ("Rejeté", "bi-x-octagon", "badge-impossible"),
    },
}

ROLE_UI = {  # role -> (label FR, icon)
    "admin": ("Administrateur", "bi-shield-lock"),
    "methods": ("Méthodes", "bi-rulers"),
    "planner": ("Planificateur", "bi-calendar3"),
    "purchasing": ("Achats", "bi-cart"),
    "manager": ("Direction", "bi-shield-check"),
    "viewer": ("Consultation", "bi-eye"),
}

PIPELINE = [  # label, icon, machine caption (DS §5.2) : the seven phases of FS §7.1
    ("Découpe de bobine", "bi-layers", "Hengli HL-1200BS3"),
    ("Vernissage", "bi-paint-bucket", "MetalStar 4"),
    ("Impression", "bi-printer", "MetalStar 4"),
    ("Découpe des flans", "bi-scissors", "Soudronic SGS.120"),
    ("Roulage / Soudage", "bi-lightning-charge", "Soudeuse"),
    ("Poudrage", "bi-wind", "Poudrage"),
    ("Pliage des fonds / Sertissage", "bi-arrows-collapse", "Sertisseuse"),
]

# English choice label (model) -> French label shown in <select>, tables and filters
CHOICE_LABELS_FR = {
    "---------": "— choisir —", "All": "Tous",
    "Tinplate EN 10202": "Fer blanc EN 10202", "ECCS / TFS EN 10202": "Fer chromé ECCS / TFS EN 10202",
    "Tinplate": "Fer blanc", "ECCS / TFS": "Fer chromé ECCS / TFS",
    "Straight": "Droite", "Staggered": "Quinconce", "Staggered (hexagonal)": "Quinconce (hexagonale)",
    "Coating": "Revêtement", "Ink": "Encre", "Consumable": "Consommable", "Joint compound": "Compound de joint",
    "Packaging": "Emballage", "Steel": "Acier", "Scrap": "Chute",
    "per pallet": "par palette", "g/pallet": "g/palette", "m/pallet": "m/palette", "L/can": "L/boîte",
    "g/can": "g/boîte", "g/pc": "g/pièce", "Active": "Actif", "Superseded": "Remplacé",
    "Découpe (cutting)": "Découpe", "Vernissage (varnishing)": "Vernissage", "Impression (printing)": "Impression",
    "Flan": "Flan", "Disc": "Disque", "Cutting": "Découpe", "Print line": "Ligne d'impression",
    "Flan (reading A)": "Flan (lecture A)", "Trimmed panel (reading B)": "Panneau rogné (lecture B)",
    "Sheet only (reading C)": "Feuille seule (lecture C)", "Manual": "Manuel", "Estimated (±10 %)": "Estimé (±10 %)",
    "Draft": "Brouillon", "Released": "Validé", "Archived": "Archivé", "Measured": "Mesuré",
    "Body": "Corps", "Bottom end": "Fond", "Top lid": "Couvercle", "Pass": "Réussi", "Fail": "Échec", "sheets": "feuilles",
    "Coil cutting (Découpe de bobine)": "Découpe de bobine", "Flan cutting (Découpe des flans)": "Découpe des flans",
    "Coil (cut in-house)": "Bobine (découpée sur site)", "Sheet bundles (fardeaux)": "Fardeaux de feuilles",
    "Coil": "Bobine", "Sheet bundles": "Fardeaux", "Bought (finished)": "Acheté (fini)", "Bought": "Acheté",
    "Stamped in the plant": "Embouti sur site", "Stamped": "Embouti",
    "Coil cutting": "Découpe de bobine", "Coating and printing line": "Ligne de vernissage et d'impression",
    "Flan cutting": "Découpe des flans", "Derived (flan columns per sheet)": "Déduit (colonnes de flans par feuille)",
    "Fixed number": "Nombre fixe", "Catalogue": "Catalogue", "Supplier": "Fournisseur",
    "Cutting (Découpe)": "Découpe", "Base coating (Vernissage)": "Vernissage", "Printing (Impression)": "Impression",
    "Rolling and welding": "Roulage et soudage", "Seam powder": "Poudrage", "End folding and seaming": "Pliage des fonds et sertissage",
    "Calibration (nearest)": "Étalonnage (arrondi au plus proche)", "Purchasing (round up)": "Achat (arrondi supérieur)",
    "Calculated": "Calculé", "Pending approval": "En approbation", "Issued": "Émis", "Closed": "Clôturé", "Cancelled": "Annulé",
    "Pending": "En attente", "Approved": "Approuvé", "Rejected": "Rejeté", "Approve": "Approuver", "Reject": "Rejeter",
    "Administrator": "Administrateur", "Methods Engineer": "Méthodes", "Production Planner": "Planificateur",
    "Purchasing Officer": "Achats", "Plant Manager": "Direction", "Viewer": "Consultation",
    "Create": "Création", "Update": "Modification", "Calculate": "Calcul", "Issue": "Émission", "Cancel": "Annulation",
    "Export": "Export", "Login": "Connexion", "Failed login": "Échec de connexion",
    "Straight cut": "Coupe droite", "Error (N_geo < N_cal)": "Impossible (N_geo < N_cal)",
    "Opportunity (N_geo > N_cal)": "Opportunité (N_geo > N_cal)", "OK": "OK",
}

FIELD_LABELS_FR = {
    "username": "Identifiant", "new_password1": "Nouveau mot de passe", "new_password2": "Nouveau mot de passe (confirmation)", "password": "Mot de passe", "password1": "Mot de passe", "password2": "Mot de passe (confirmation)",
    "first_name": "Prénom", "last_name": "Nom", "email": "Courriel", "role": "Rôle", "is_active": "Actif",
    "code": "Code", "nature": "Nature", "grade": "Qualité d'acier", "thickness_mm": "Épaisseur (mm)",
    "width_mm": "Largeur (mm)", "length_mm": "Longueur (mm)", "reference": "Référence", "end_type": "Type de fond",
    "diameter_mm": "Diamètre (mm)", "designation": "Désignation", "blank_diameter_mm": "Diamètre du flan (mm)",
    "sheet": "Feuille", "pieces_per_sheet_cal": "Pièces par feuille (étalonné)", "layout": "Disposition",
    "joint_compound_g_per_pc": "Compound de joint (g/pièce)", "category": "Catégorie", "rate_value": "Taux",
    "rate_unit": "Unité du taux", "unit_price": "Prix unitaire", "currency": "Devise", "effective_from": "Début de validité",
    "effective_to": "Fin de validité", "status": "Statut", "family": "Famille", "ref_type": "Type de référence",
    "cut_code": "Code de coupe", "phase": "Phase", "execution": "Exécution", "description": "Description",
    "name": "Nom", "vendor": "Constructeur", "limits": "Limites (JSON)", "rate_per_min": "Cadences (JSON)",
    "source_document": "Document source", "source_date": "Date du document",
    "height_mm": "Hauteur (mm)", "seam_overlap_mm": "Recouvrement de soudure w (mm)", "web_mm": "Pont s (mm)",
    "supply_form": "Forme d'approvisionnement", "default_supply": "Approvisionnement par défaut",
    "coil_trim_mm": "Marge de largeur de bobine (mm)", "coil_scrap_pct": "Rebut de bobine (%)",
    "bottom_end_source": "Origine du fond", "top_lid_source": "Origine du couvercle", "end_coatings": "Vernis des fonds embouti",
    "label": "Libellé", "max_sheets_per_hour": "Feuilles par heure (max)", "strokes_per_min": "Coups par minute",
    "strokes_per_sheet_mode": "Coups par feuille", "strokes_per_sheet": "Coups par feuille (nombre fixe)",
    "line_speed_m_min": "Vitesse de ligne (m/min)", "is_default": "Profil par défaut", "default_profile": "Profil par défaut",
    "calibrated_flans_per_sheet": "Flans par feuille (étalonné)",
    "cans_per_pallet": "Boîtes par palette", "pads_per_pallet": "Intercalaires par palette",
    "bottom_end": "Fond", "top_lid": "Couvercle", "consumable_mode": "Mode des consommables",
    "material": "Matière", "rate_per_can": "Taux par boîte", "source": "Source", "model_error_pct": "Erreur du modèle (%)",
    "machine": "Machine", "reference_quantity": "Quantité de référence", "expected": "Valeurs imprimées (JSON)",
    "tolerance": "Tolérances (JSON)", "text": "Texte", "confirmed_on": "Date de confirmation",
    "quantity": "Quantité Q", "scrap_tolerance_pct": "Tolérance de rebut (%)", "nesting_layout": "Disposition",
    "rounding_mode": "Mode d'arrondi", "print_spec": "Spécification d'impression", "can_format": "Format",
    "customer": "Client", "artwork_ref": "Référence du visuel", "ink_count": "Nombre d'encres",
    "ink_rate_g_per_m2": "Taux d'encre (g/m²)", "has_overprint": "Vernis sur impression",
    "seam_exclusion_mm": "Zone non imprimée (mm)", "exclusion_internal": "Zone non imprimée : intérieur",
    "exclusion_external": "Zone non imprimée : extérieur", "exclusion_ink": "Zone non imprimée : encre",
    "exclusion_overprint": "Zone non imprimée : vernis", "waste_internal_pct": "Perte vernis intérieur (%)",
    "waste_external_pct": "Perte vernis extérieur (%)", "waste_ink_pct": "Perte encre (%)",
    "waste_overprint_pct": "Perte vernis sur impression (%)", "reason": "Motif", "decision": "Décision",
    "comment": "Commentaire", "steel_density_kg_m3": "Masse volumique de l'acier (kg/m³)",
    "default_scrap_tolerance_pct": "Tolérance de rebut par défaut (%)", "approval_threshold_pct": "Seuil d'approbation (%)",
    "default_rounding_mode": "Mode d'arrondi par défaut", "strap_m_per_pallet": "Feuillard par palette (m)",
    "film_g_per_pallet": "Film étirable par palette (g)", "legal_form": "Forme juridique", "activity": "Activité",
    "department_name": "Service", "logo": "Logo", "address": "Adresse", "postal_code": "Code postal", "city": "Ville",
    "state_region": "Wilaya", "country": "Pays", "phone": "Téléphone", "fax": "Fax", "website": "Site web",
    "nif": "NIF", "nis": "NIS", "rc_number": "N° RC", "article_imposition": "Article d'imposition",
    "tva_number": "N° TVA", "tva_rate": "Taux de TVA (%)", "share_capital": "Capital social",
    "bank_name": "Banque", "bank_account": "RIB / IBAN", "q": "Recherche", "dimension": "Dimension", "user": "Utilisateur",
    "module": "Module", "action_type": "Action", "date_from": "Du", "date_to": "Au",
}

LIMIT_LABELS_FR = {
    "sheet_width_mm": "Largeur de feuille (mm)", "sheet_length_mm": "Longueur de feuille (mm)",
    "thickness_mm": "Épaisseur (mm)", "diameter_mm": "Diamètre (mm)", "blank_height_mm": "Hauteur de flan (mm)",
    "strips": "Bandes", "piece_short_mm": "Petit côté de la pièce (mm)", "piece_long_mm": "Grand côté de la pièce (mm)",
    "print_area_mm": "Zone d'impression (mm)", "gripper_margin_mm": "Marge des pinces (mm)",
    "print_start_mm": "Début d'impression (mm)", "sheets_per_min": "Feuilles par minute",
    "min_sheets_per_min": "Feuilles par minute (minimum)", "strokes_per_min": "Coups par minute",
    "sheets_per_h": "Feuilles par heure",
}

STAGE_ICONS = {"coil_cut": "bi-layers", "coat": "bi-paint-bucket", "print": "bi-printer", "flan_cut": "bi-scissors",
               "weld": "bi-lightning-charge", "powder": "bi-wind", "seam": "bi-arrows-collapse"}
STAGE_CAPTIONS = {"coil_cut": "Hengli", "coat": "Vernissage", "print": "Impression", "flan_cut": "Guillotine",
                  "weld": "Soudeuse", "powder": "Poudrage", "seam": "Sertisseuse"}

# BOM line code -> French designation (the stored designation stays as the engine wrote it, e.g. in the CSV export)
BOM_NAMES_FR = {
    "SHEETS": "Feuilles de fer blanc", "STEEL": "Masse d'acier", "STEEL_NET": "— surface nette du cylindre",
    "STEEL_SEAM": "— recouvrement de soudure", "STEEL_TRIM": "— rognure et pont (guillotine)",
    "STEEL_COIL_TOTAL": "Acier consommé en bobine",
    "STEEL_COIL": "— rive de bobine et rebut de bobine (approvisionnement en bobine)",
    "COAT_INT_WHITE": "Vernis blanc intérieur", "COAT_EXT_WHITE": "Couche blanc extérieur",
    "COAT_OVERPRINT": "Vernis sur impression", "INK": "Encre", "N2": "Azote liquide", "SEAM_VARNISH": "Vernis de soudure",
    "POWDER": "Poudre de soudure", "CU_WIRE": "Fil de cuivre Ø 1,38 mm", "JC": "Compound de joint",
    "PALLET": "Palettes", "FRAME": "Cadres", "PADS": "Intercalaires", "STRAP": "Feuillard plastique", "FILM": "Film étirable",
    "HOURS_HL": "Temps Hengli HL-1200BS3 (information)",
    "HOURS_SGS": "Temps Soudronic SGS.120 (information)", "HOURS_MS4": "Temps MetalStar 4 (information)",
}
BOM_ENDS_FR = {"END_STEEL_B": "Acier des fonds emboutis", "END_STEEL_L": "Acier des couvercles emboutis",
               "ENDS_BOTTOM": "Fonds", "ENDS_LID": "Couvercles"}
