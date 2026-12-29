"""
Petit programme séparé qui fait tourner PaddleOCR, pour relire de petites zones de l'image :
  - modèle « arabic » : lieux, adresse, profession écrits en arabe ;
  - modèle « latin »  : cases du tableau de la carte grise (type, puissance, places, année, châssis...).
Sur ces petites zones, PaddleOCR est nettement plus précis qu'EasyOCR, qui reste le lecteur principal.

Pourquoi un programme à part ? PaddleOCR et PyTorch (utilisé par EasyOCR) chargent chacun leurs propres
bibliothèques de calcul ; ainsi isolés, ils ne peuvent pas se gêner.

Échange : messages « pickle » précédés de leur taille (4 octets), sur l'entrée / la sortie standard.
Requête : (langue, image) avec langue = "ar" ou "latin". Réponse : [(boite, texte, confiance), ...].
"""
import logging
import os
import pickle
import struct
import sys
import warnings

MODELES = {"ar": "arabic", "latin": "latin"}
# Fils de calcul (même constat qu'EasyOCR sur ce processeur : moins de fils = plus rapide)
FILS = int(os.environ.get("SAA_PADDLE_FILS", "10"))
MKLDNN = os.environ.get("SAA_PADDLE_MKLDNN", "0") == "1"


def lire_message(flux):
    entete = flux.read(4)
    if len(entete) < 4:
        return None
    return pickle.loads(flux.read(struct.unpack(">I", entete)[0]))


def ecrire_message(flux, objet):
    donnees = pickle.dumps(objet)
    flux.write(struct.pack(">I", len(donnees)) + donnees)
    flux.flush()


def main():
    # Canal réservé aux échanges : une copie de la sortie standard. La sortie standard elle-même est
    # redirigée vers la sortie d'erreur, pour que les messages internes de PaddleOCR (écrits par sa
    # partie en C++) ne se mélangent jamais aux échanges.
    sys.stdout.flush()
    sortie = os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)
    sys.stdout = sys.stderr
    entree = sys.stdin.buffer
    warnings.filterwarnings("ignore")
    logging.disable(logging.WARNING)
    from paddleocr import PaddleOCR

    lecteurs = {}

    def lecteur(langue):
        if langue not in lecteurs:  # chaque modèle n'est chargé qu'à sa première utilisation
            lecteurs[langue] = PaddleOCR(lang=MODELES[langue], use_angle_cls=False, show_log=False,
                                         cpu_threads=FILS, enable_mkldnn=MKLDNN)
        return lecteurs[langue]

    # Les deux modèles sont chargés et « échauffés » dès le démarrage (le 1er calcul est toujours plus lent) :
    # la 1re analyse n'attend plus le chargement du modèle latin.
    import numpy as np
    for langue in ("ar", "latin"):
        try:
            lecteur(langue).ocr(np.full((48, 160, 3), 255, dtype=np.uint8), cls=False)
        except Exception:
            pass
    ecrire_message(sortie, "pret")
    while True:
        message = lire_message(entree)
        if message is None:
            break
        langue, image = message
        try:
            pages = lecteur(langue).ocr(image, cls=False) or []
            resultat = [([[float(v) for v in point] for point in ligne[0]], ligne[1][0], float(ligne[1][1]))
                        for page in pages if page for ligne in page]
        except Exception:
            resultat = []
        ecrire_message(sortie, resultat)


if __name__ == "__main__":
    main()
