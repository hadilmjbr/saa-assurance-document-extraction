"""
Mesure la qualité de l'extraction sur les images de test.

Lancer :  python backend\\tester_extraction.py
Compare ce que le programme extrait avec les bonnes valeurs écrites dans images_test\\attendu.json
et affiche le taux de réussite (utile pour le rapport de projet).
"""
import json
import os
import sys
import warnings

sys.stdout.reconfigure(encoding="utf-8")
warnings.filterwarnings("ignore", message=".*pin_memory.*")

import ocr
from extraction_carte_grise import extraire_carte_grise
from extraction_permis import extraire_permis
from outils_extraction import normaliser

DOSSIER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "images_test")
EXTRACTEURS = {"carte_grise": extraire_carte_grise, "permis": extraire_permis}


def main():
    with open(os.path.join(DOSSIER, "attendu.json"), encoding="utf-8") as f:
        attendu = json.load(f)
    print("Chargement d'EasyOCR et de PaddleOCR (arabe)...")
    ocr.charger_lecteurs()
    ocr.charger_lecteur_arabe_precis()

    total_bons = total = 0
    for nom_image, infos in attendu.items():
        with open(os.path.join(DOSSIER, nom_image), "rb") as f:
            elements, relire = ocr.analyser_image(ocr.ouvrir_image(f.read()))
        champs = EXTRACTEURS[infos["type"]](elements, relire)

        bons = 0
        print(f"\n===== {nom_image} ({infos['type']})")
        for cle, valeur_attendue in infos["champs"].items():
            obtenu = champs.get(cle, {}).get("valeur", "")
            correct = normaliser(obtenu) == normaliser(valeur_attendue)
            bons += correct
            symbole = "OK  " if correct else ("VIDE" if not obtenu else "FAUX")
            detail = "" if correct else f"   (attendu : {valeur_attendue})"
            print(f"  {symbole}  {cle:26} {obtenu}{detail}")
        print(f"  -> {bons}/{len(infos['champs'])} champs corrects")
        total_bons += bons
        total += len(infos["champs"])

    print(f"\nTOTAL : {total_bons}/{total} champs corrects ({100 * total_bons / total:.0f} %)")
    print("VIDE = non trouvé (à saisir), FAUX = valeur incorrecte (à corriger dans le formulaire)")


if __name__ == "__main__":
    main()
