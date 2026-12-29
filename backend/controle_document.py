"""
Contrôle du document : vérifie que l'image importée est bien le type de document choisi.

On compte des indices propres à chaque document dans le texte lu par l'OCR :
  - carte grise : mots imprimés (IMMATRICULATION, PUISSANCE, CARROSSERIE...) + numéro de plaque algérienne
  - permis      : mots imprimés (PERMIS, DRIVING LICENSE, رخصة السياقة...) + NIN à 18 chiffres + n° de permis
Le document est accepté s'il a assez d'indices du type choisi et plus que de l'autre type.
"""
import re

from extraction_carte_grise import valider_immatriculation, valider_vin
from extraction_permis import valider_nin
from outils_extraction import normaliser

MOTS = {
    "carte_grise": ["IMMATRICULATION", "CARROSSERIE", "PUISSANCE", "ENERGIE", "MARQUE", "GENRE", "QUITTANCE",
                    "CIRCULATION", "CHASSIS", "SERIE DU TYPE", "PLACES ASSISES", "CHARGE UTILE", "POIDS TOTAL",
                    "CARTE GRISE", "PRECEDENT NUMERO", "التسجيل", "الترقيم", "البطاقه الرماديه", "الهيكل"],
    "permis": ["PERMIS", "CONDUIRE", "DRIVING", "LICENSE", "LICENCE", "رخصه", "السياقه"],
}
SCORE_MINIMUM = 2


def indices(elements):
    """Nombre d'indices trouvés pour chaque type de document."""
    texte = " " + " ".join(normaliser(t) for e in elements for t, _c in e["alternatives"]) + " "
    score = {type_doc: sum(1 for mot in mots if f" {normaliser(mot)} " in texte or
                           (len(mot) >= 8 and normaliser(mot) in texte))
             for type_doc, mots in MOTS.items()}

    def present(valider):
        return any(valider(t) for e in elements for t, _c in e["alternatives"])

    if present(valider_immatriculation):
        score["carte_grise"] += 2
    if present(valider_vin):
        score["carte_grise"] += 1
    if present(valider_nin):
        score["permis"] += 2
    if any(re.fullmatch(r"[A-Z]{1,2}\s?\d{8,10}", t.strip().upper()) for e in elements for t, _c in e["alternatives"]):
        score["permis"] += 1
    return score


def verifier_document(elements, type_choisi):
    """Renvoie None si le document correspond au type choisi, sinon le message d'erreur à afficher."""
    autre = "permis" if type_choisi == "carte_grise" else "carte_grise"
    score = indices(elements)
    if score[type_choisi] >= SCORE_MINIMUM and score[type_choisi] > score[autre]:
        return None
    attendu = "une carte grise" if type_choisi == "carte_grise" else "un permis de conduire"
    if score[autre] >= SCORE_MINIMUM and score[autre] > score[type_choisi]:
        trouve = "un permis de conduire" if autre == "permis" else "une carte grise"
        return (f"Document non valide : cette image est {trouve}, pas {attendu}. "
                "Veuillez choisir un autre document.")
    return f"Document non valide : cette image n'est pas reconnue comme {attendu}. Veuillez choisir un autre document."
