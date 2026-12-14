"""Message catalogue for the toasts and error messages of the views. The English source text is the key; in the
French interface (default) it is looked up here, in English it is shown as written. Static texts are matched exactly,
texts that carry a value (a code, a reference) by pattern. A text with no entry is shown as written."""
import re

from django.utils.translation import get_language

FR = {
    # catalog
    "Sheet created.": "Feuille créée.", "Sheet updated.": "Feuille modifiée.",
    "End created.": "Fond ou couvercle créé.", "End updated.": "Fond ou couvercle modifié.",
    "Rate saved.": "Taux enregistré.", "Rate updated.": "Taux modifié.",
    "PSF code created.": "Code PSF créé.", "Machine created.": "Machine créée.", "Machine updated.": "Machine modifiée.",
    # formats
    "Only draft formats can be edited; create a new version.": "Seul un format brouillon peut être modifié ; créez une nouvelle version.",
    "Format created as draft.": "Format créé en brouillon.", "Format updated.": "Format modifié.",
    "Consumable rates saved.": "Taux de consommables enregistrés.",
    "Estimated rates proposed (±10 %).": "Taux estimés proposés (± 10 %).", "Routing saved.": "Gamme enregistrée.",
    "Supplier confirmation recorded.": "Confirmation du fournisseur enregistrée.",
    "Calibration record saved.": "Relevé d'étalonnage enregistré.",
    "Store the printed values (calibration record) first.": "Saisissez d'abord les valeurs imprimées (relevé d'étalonnage).",
    "Geometric yield confirmed.": "Rendement géométrique confirmé.", "New draft version created.": "Nouvelle version brouillon créée.",
    # orders
    "Order created; run the calculation.": "Ordre créé ; lancez le calcul.", "Order updated.": "Ordre modifié.",
    "Only draft or calculated orders can be edited.": "Seul un ordre brouillon ou calculé peut être modifié.",
    "Order sent for approval.": "Ordre envoyé pour approbation.",
    "Calculate the order before exporting.": "Calculez l'ordre avant de l'exporter.",
    "Print specification created.": "Spécification d'impression créée.", "Print specification updated.": "Spécification d'impression modifiée.",
    # core / accounts
    "Settings saved.": "Paramètres enregistrés.", "Company information saved.": "Informations de la société enregistrées.",
    "User created.": "Utilisateur créé.", "User updated.": "Utilisateur modifié.", "Password changed.": "Mot de passe modifié.",
    "Saved.": "Enregistré.", "This account is disabled.": "Ce compte est désactivé.",
    # services and signals
    "Only a released format needs a new version.": "Seul un format validé nécessite une nouvelle version.",
    "Only draft or calculated orders can be calculated.": "Seul un ordre brouillon ou calculé peut être calculé.",
    "Only calculated or approved orders can be issued.": "Seul un ordre calculé ou approuvé peut être émis.",
    "Results of an issued order are frozen.": "Les résultats d'un ordre émis sont figés.",
    "Results of an issued order cannot be deleted.": "Les résultats d'un ordre émis ne peuvent pas être supprimés.",
    "Audit log rows are immutable.": "Les lignes du journal d'audit ne sont pas modifiables.",
    "Audit log rows cannot be deleted.": "Les lignes du journal d'audit ne peuvent pas être supprimées.",
    "Another active rate with the same code overlaps this period.": "Un autre taux actif de même code chevauche cette période.",
    "An archived format cannot be reactivated.": "Un format archivé ne peut pas être réactivé.",
    "Only an administrator can reactivate a format.": "Seul un administrateur peut réactiver un format.",
    "Reactivate the selected archived formats (back to draft)": "Réactiver les formats archivés sélectionnés (retour en brouillon)",
    "A released format cannot return to draft; create a new version.": "Un format validé ne peut pas redevenir brouillon ; créez une nouvelle version.",
    "This format code already exists; to change a released format create a new version.": "Ce code de format existe déjà ; pour modifier un format validé, créez une nouvelle version.",
    "The order has no approved decision; it cannot be issued.": "L'ordre n'a pas de décision d'approbation ; il ne peut pas être émis.",
    "A pending-approval order needs an approval before issue.": "Un ordre en attente d'approbation doit être approuvé avant son émission.",
    "Issuing requires frozen inputs, results and rate versions.": "L'émission exige des données, des résultats et des versions de taux figés.",
    "An issued order is frozen.": "Un ordre émis est figé.",
    "Cancelling an issued order requires a reason.": "L'annulation d'un ordre émis exige un motif.",
    "Closing an order requires the actual consumption.": "La clôture d'un ordre exige les consommations réelles.",
    "An issued order cannot be deleted; cancel it instead.": "Un ordre émis ne peut pas être supprimé ; annulez-le.",
    "A decided approval cannot be changed.": "Une approbation déjà décidée ne peut pas être modifiée.",
    "Only released formats can be used in a new order.": "Seuls les formats validés peuvent servir à un nouvel ordre.",
    "A previous version must share the same code.": "La version précédente doit avoir le même code.",
    "Limits must be a JSON object.": "Les limites doivent être un objet JSON.",
    "Cut code outside the range of this reference type.": "Code de coupe hors de la plage de ce type de référence.",
    "Nature does not match the sheet's nature.": "La nature ne correspond pas à celle de la feuille.",
}

PATTERNS = [(re.compile(p), t) for p, t in [
    (r"^(.+) cancelled\.$", "{0} annulé."), (r"^(.+) closed\.$", "{0} clôturé."), (r"^(.+) released\.$", "{0} validé."),
    (r"^(.+) archived\.$", "{0} archivé."), (r"^Decision recorded: (.+)\.$", "Décision enregistrée : {0}."),
    (r"^New price version of (.+) saved\.$", "Nouvelle version de prix de {0} enregistrée."),
    (r"^Calibration check: (.+)\.$", "Contrôle d'étalonnage : {0}."),
    (r"^W-DUP-DIM: another sheet has the same dimensions: (.+)$", "W-DUP-DIM : une autre feuille a les mêmes dimensions : {0}"),
    (r"^W-CAL-ERR: calibrated yield (.+) is impossible \(geometric (.+)\); maximum overlap (.+) mm\.$",
     "W-CAL-ERR : le rendement étalonné de {0} est impossible (géométrique {1}) ; recouvrement maximal {2} mm."),
    (r"^W-CAL-OPP: (.+) flans fit against (.+) calibrated\.$", "W-CAL-OPP : {0} flans tiennent, contre {1} étalonnés."),
    (r"^PSF code (.+) already exists\.$", "Le code PSF {0} existe déjà."),
    (r"^Rate item (.+) does not exist in the rate library\.$", "L'article {0} n'existe pas dans la bibliothèque de taux."),
    (r"^Transition (.+) -> (.+) is not allowed\.$", "Le passage de {0} à {1} n'est pas autorisé."),
    (r"^The new version must start after (.+)\.$", "La nouvelle version doit commencer après le {0}."),
    (r"^An issued order is frozen \((.+)\)\.$", "Un ordre émis est figé ({0})."),
    (r"^Invalid phase for family (.+)\.$", "Phase invalide pour la famille {0}."),
    (r"^Invalid execution for family (.+)\.$", "Exécution invalide pour la famille {0}."),
    (r"^(.+): expected \[min, max\]\.$", "{0} : [min, max] attendu."),
    (r"^(.+): min and max must be numbers\.$", "{0} : min et max doivent être des nombres."),
    (r"^(.+): min is above max\.$", "{0} : min est supérieur à max."),
]]


VALUES = {"approved": "approuvée", "rejected": "rejetée", "pass": "réussi", "fail": "échec"}   # statuses inside a message


def tr(text, **values):
    """Text in the active language; `values` fill {placeholders} of the English source."""
    text = str(text).format(**values) if values else str(text)
    if (get_language() or "fr").startswith("en"):
        return text
    if text in FR:
        return FR[text]
    for pattern, template in PATTERNS:
        m = pattern.match(text)
        if m:
            return template.format(*(VALUES.get(g, g) for g in m.groups()))
    return text
