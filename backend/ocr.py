"""
Lecture du texte d'une image :
  1. ouverture de l'image (PIL) et remise à l'endroit si la photo vient d'un téléphone ;
     sur une grande photo, le document est trouvé, découpé et redressé (voir recadrage.py)
  2. prétraitement avec OpenCV (taille + niveaux de gris)
  3. EasyOCR : on détecte les zones de texte UNE fois, puis on les lit avec
     le lecteur français et avec le lecteur arabe
  4. fusion : pour chaque zone on garde la lecture la plus sûre (et l'autre en réserve)
"""
import io
from concurrent.futures import ThreadPoolExecutor
import os
import re
import sys
import threading

import cv2
import easyocr
import torch
import numpy as np
from PIL import Image, ImageOps

from recadrage import recadrer_document

# Vitesse (mesurée sur ce PC, processeur à cœurs rapides + cœurs lents), sans changer le texte lu :
#  - détection : 4 fils de calcul au lieu de 10 (nettement plus rapide) ;
#  - lecture : 3 lectures en même temps de 3 fils chacune (voir _reconnaitre), 2 à 3 fois plus rapide.
NB_FILS_CALCUL = int(os.environ.get("SAA_FILS_CALCUL", "4"))
NB_LECTURES_PARALLELES = int(os.environ.get("SAA_LECTURES_PARALLELES", "3"))  # 1 = une zone après l'autre
FILS_PAR_LECTURE = 3
MORCEAUX_ARABE, MORCEAUX_FRANCAIS = 6, 2   # le lecteur arabe est ~6 fois plus lent que le français
torch.set_num_threads(NB_FILS_CALCUL)

_lecteur_fr = None
_lecteur_ar = None
_verrou = threading.Lock()  # EasyOCR ne doit traiter qu'une image à la fois


def charger_lecteurs():
    """Charge les deux lecteurs EasyOCR (une seule fois, c'est un peu long)."""
    global _lecteur_fr, _lecteur_ar
    if _lecteur_fr is None:
        _lecteur_fr = easyocr.Reader(["fr"], gpu=False, verbose=False)
        _lecteur_ar = easyocr.Reader(["ar", "en"], gpu=False, verbose=False)


def echauffer():
    """
    « Échauffement » au démarrage du serveur : le tout premier calcul d'un modèle est nettement plus lent
    (préparation interne). On le fait une fois sur une petite image, pour que la 1re vraie analyse soit rapide.
    """
    image = np.full((120, 600), 255, dtype=np.uint8)
    cv2.putText(image, "SAA 2026 OCR", (20, 80), cv2.FONT_HERSHEY_SIMPLEX, 2, 0, 4)
    try:
        _lire(image)
    except Exception as e:  # sans importance : la 1re analyse sera simplement un peu plus longue
        print("[ocr] échauffement impossible :", repr(e))


def ouvrir_image(octets, rotation=0):
    """Transforme le fichier reçu en image OpenCV. rotation : 0, 90, 180 ou 270 degrés."""
    try:
        image_pil = Image.open(io.BytesIO(octets))
        image_pil = ImageOps.exif_transpose(image_pil)  # photo de téléphone : remise à l'endroit
        image_pil = image_pil.convert("RGB")
    except Exception:
        raise ValueError("Fichier illisible : envoyez une image JPG, JPEG ou PNG.")

    image = cv2.cvtColor(np.array(image_pil), cv2.COLOR_RGB2BGR)
    rotations = {
        90: cv2.ROTATE_90_CLOCKWISE,
        180: cv2.ROTATE_180,
        270: cv2.ROTATE_90_COUNTERCLOCKWISE,
    }
    if rotation in rotations:
        image = cv2.rotate(image, rotations[rotation])
    return image


def pretraiter(image):
    """
    Réglages choisis après comparaison sur nos images de test :
      - petite image (< 1000 px)  : agrandir x2  (meilleur résultat que x3 ou x4.5)
      - très grande photo (> 2400 px, gros plan pris au téléphone) : réduire à 1600 px
        (essai sur des photos 4000 px : près de 2 fois plus rapide qu'à 2400 px, champs aussi justes)
      - puis niveaux de gris
    """
    hauteur, largeur = image.shape[:2]
    plus_grand_cote = max(hauteur, largeur)
    if plus_grand_cote < 1000:
        image = cv2.resize(image, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    elif plus_grand_cote > 2400:
        facteur = 1600 / plus_grand_cote
        image = cv2.resize(image, None, fx=facteur, fy=facteur, interpolation=cv2.INTER_AREA)
    return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)


def _cle_boite(boite):
    return tuple((int(p[0]), int(p[1])) for p in boite)


def lire_document(image):
    """Raccourci : seulement la liste des textes trouvés (voir analyser_image)."""
    return analyser_image(image)[0]


def analyser_image(image):
    """
    Renvoie (elements, relire) :
      - elements : les textes trouvés, chacun est un dictionnaire
        texte, confiance, alternatives [(texte, confiance), ...], x1, y1, x2, y2, cx, cy, h
      - relire(x1, y1, x2, y2) : relit une zone précise de l'image, agrandie (voir relire_zone)
    """
    # Photo de téléphone (document posé sur une table) : on ne garde que le document, remis à plat.
    # Une image déjà recadrée (scan, capture, petite image) est rendue telle quelle.
    image = recadrer_document(image)
    gris = pretraiter(image)
    elements = _lire(gris)
    return elements, (lambda x1, y1, x2, y2, langue="ar", facteurs=None:
                      relire_zone(gris, x1, y1, x2, y2, langue, facteurs))


class _LecteurPaddleSepare:
    """
    PaddleOCR lancé dans un programme séparé (lecteur_paddle.py) pour éviter tout conflit avec PyTorch.
    ocr(image, langue) envoie l'image ("ar" ou "latin") et renvoie [(boite, texte, confiance), ...].
    """

    def __init__(self):
        import subprocess
        from lecteur_paddle import ecrire_message, lire_message
        self._ecrire, self._lire = ecrire_message, lire_message
        script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lecteur_paddle.py")
        self._processus = subprocess.Popen([sys.executable, script], stdin=subprocess.PIPE,
                                           stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self._verrou = threading.Lock()
        if self._lire(self._processus.stdout) != "pret":
            raise RuntimeError("le lecteur PaddleOCR n'a pas démarré")

    def ocr(self, image, langue="ar"):
        with self._verrou:
            if self._processus.poll() is not None:
                return []  # le programme séparé s'est arrêté : on fera sans lui
            self._ecrire(self._processus.stdin, (langue, image))
            return self._lire(self._processus.stdout) or []


def charger_lecteur_arabe_precis():
    """
    PaddleOCR (modèles PP-OCR arabe et latin) : sur de petites zones, il lit bien mieux qu'EasyOCR
    l'arabe imprimé (lieux, adresse) et les petites cases du tableau de la carte grise (type, places...).
    Il sert UNIQUEMENT à ces relectures ciblées ; EasyOCR reste le lecteur principal.
    Lancé dans un programme séparé, en arrière-plan ; s'il n'est pas disponible, on garde EasyOCR.
    """
    global _lecteur_paddle
    if _paddle_demarre.is_set():
        return  # déjà lancé (ou en cours de lancement)
    _paddle_demarre.set()
    try:
        _lecteur_paddle = _LecteurPaddleSepare()
    except Exception as e:  # PaddleOCR absent ou en erreur : la relecture se fera avec EasyOCR
        print("[ocr] PaddleOCR indisponible, relecture arabe avec EasyOCR :", repr(e))
        _lecteur_paddle = None
    finally:
        _paddle_pret.set()


_lecteur_paddle = None
_paddle_pret = threading.Event()
_paddle_demarre = threading.Event()


def _remettre_a_l_endroit(texte):
    """PaddleOCR rend l'arabe dans l'ordre visuel (gauche -> droite) : 'رئازجلا' -> 'الجزائر'."""
    if not re.search(r"[؀-ۿ]", texte):
        return texte.strip()
    inverse = texte[::-1]
    return re.sub(r"\d+", lambda m: m.group()[::-1], inverse).strip()  # les nombres restent lisibles


def relire_zone(gris, x1, y1, x2, y2, langue="ar", facteurs=None):
    """
    Relecture ciblée d'une zone (même repère que les éléments) : la zone est découpée, agrandie,
    puis relue avec le lecteur le plus précis disponible :
      langue='ar' : PaddleOCR arabe (sinon EasyOCR arabe) ;
      langue='fr' : PaddleOCR latin (sinon EasyOCR français) — cases du tableau, lettre M/F du sexe...
    Renvoie plusieurs lectures (une par agrandissement) : [[{texte, confiance, x1, x2, cy, h}, ...], ...].
    facteurs : agrandissements à utiliser (par défaut x2 puis x3) ; une grande zone peut se contenter de x2.
    """
    hauteur, largeur = gris.shape[:2]
    x1, y1, x2, y2 = max(0, int(x1)), max(0, int(y1)), min(largeur, int(x2)), min(hauteur, int(y2))
    if x2 - x1 < 10 or y2 - y1 < 8:
        return []
    zone = gris[y1:y2, x1:x2]
    if not _paddle_demarre.is_set():  # pas encore lancé (démarrage différé) : on le lance maintenant
        charger_lecteur_arabe_precis()
    _paddle_pret.wait(timeout=180)  # au tout premier lancement, on attend la fin du chargement

    lectures = []
    if not facteurs or not _lecteur_paddle:
        facteurs = ((2.0, 3.0) if _lecteur_paddle else ((3.0,) if langue == "fr" else (2.0,)))
    for facteur in facteurs:
        agrandie = cv2.resize(zone, None, fx=facteur, fy=facteur, interpolation=cv2.INTER_CUBIC)
        with _verrou:
            if _lecteur_paddle:
                image_couleur = cv2.cvtColor(agrandie, cv2.COLOR_GRAY2BGR)
                if langue == "fr":
                    resultats = _lecteur_paddle.ocr(image_couleur, "latin")
                else:
                    resultats = [(boite, _remettre_a_l_endroit(texte), conf)
                                 for boite, texte, conf in _lecteur_paddle.ocr(image_couleur, "ar")]
            elif langue == "fr":
                if _lecteur_fr is None:
                    charger_lecteurs()
                resultats = _lecteur_fr.readtext(agrandie, min_size=5)
            else:
                charger_lecteurs()
                resultats = _lecteur_ar.readtext(agrandie, min_size=10)
        textes = []
        for boite, texte, confiance in resultats:
            xs = [float(p[0]) for p in boite]
            ys = [float(p[1]) for p in boite]
            if texte.strip():
                textes.append({
                    "texte": texte.strip(), "confiance": round(float(confiance), 2),
                    "x1": x1 + min(xs) / facteur, "x2": x1 + max(xs) / facteur,
                    "cy": y1 + (min(ys) + max(ys)) / 2 / facteur, "h": (max(ys) - min(ys)) / facteur,
                })
        lectures.append(textes)
    return lectures


def _morceaux(liste, nombre):
    """Découpe une liste en `nombre` morceaux qui se suivent (l'ordre est conservé)."""
    return [liste[i * len(liste) // nombre:(i + 1) * len(liste) // nombre] for i in range(nombre)]


def _reconnaitre(gris, zones_horizontales, zones_libres):
    """
    Lit les zones avec les deux lecteurs ; renvoie (resultats_fr, resultats_ar), exactement comme
    _lecteur_fr.recognize(...) et _lecteur_ar.recognize(...) appelés l'un après l'autre.

    Vitesse : sur processeur, EasyOCR lit de toute façon chaque zone SEULE (une zone ne dépend pas des
    autres). On découpe donc la liste des zones en morceaux qui se suivent, lus EN MÊME TEMPS par plusieurs
    fils, puis on remet les résultats bout à bout dans l'ordre d'origine : même calcul, même résultat,
    mais 2 à 3 fois plus vite (le lecteur arabe, 30 fois plus gros que le français, prend ~1 s par zone).
    """
    if NB_LECTURES_PARALLELES <= 1:
        return (_lecteur_fr.recognize(gris, zones_horizontales, zones_libres),
                _lecteur_ar.recognize(gris, zones_horizontales, zones_libres))

    def lire(lecteur, horizontales, libres):
        if not horizontales and not libres:
            return []
        return lecteur.recognize(gris, horizontales, libres)

    # Morceaux (lecteur, zones horizontales, zones libres) ; EasyOCR lit d'abord toutes les zones
    # horizontales puis les zones libres : on garde cet ordre en les mettant dans des morceaux séparés.
    taches = {"ar": [], "fr": []}
    for langue, lecteur, nombre in (("ar", _lecteur_ar, MORCEAUX_ARABE), ("fr", _lecteur_fr, MORCEAUX_FRANCAIS)):
        taches[langue] += [(lecteur, m, []) for m in _morceaux(zones_horizontales, nombre)]
        taches[langue] += [(lecteur, [], m) for m in _morceaux(zones_libres, nombre)]
    torch.set_num_threads(FILS_PAR_LECTURE)
    try:
        with ThreadPoolExecutor(NB_LECTURES_PARALLELES) as fils:
            # l'arabe (le plus long) d'abord, pour que tous les fils finissent à peu près ensemble
            en_cours = {langue: [fils.submit(lire, *t) for t in taches[langue]] for langue in ("ar", "fr")}
            resultats = {langue: [r for f in en_cours[langue] for r in f.result()] for langue in en_cours}
    finally:
        torch.set_num_threads(NB_FILS_CALCUL)
    return resultats["fr"], resultats["ar"]


def _lire(gris):
    with _verrou:
        charger_lecteurs()
        # 1) Détection des zones de texte (une seule fois pour les deux langues)
        # min_size=10 : garde aussi les petites zones, comme un chiffre seul ('7' pour la puissance)
        # (par défaut EasyOCR ignore les zones de moins de 20 pixels)
        zones_horizontales, zones_libres = _lecteur_fr.detect(gris, min_size=10)
        zones_horizontales, zones_libres = zones_horizontales[0], zones_libres[0]
        if not zones_horizontales and not zones_libres:
            return []
        # 2) Lecture des mêmes zones par les deux lecteurs
        resultats_fr, resultats_ar = _reconnaitre(gris, zones_horizontales, zones_libres)

    # 3) Regrouper les deux lectures de chaque zone
    lectures = {}
    for boite, texte, confiance in resultats_fr + resultats_ar:
        cle = _cle_boite(boite)
        if cle not in lectures:
            lectures[cle] = {"boite": boite, "alternatives": []}
        texte = texte.strip()
        if texte:
            lectures[cle]["alternatives"].append((texte, round(float(confiance), 2)))

    elements = []
    for lecture in lectures.values():
        alternatives = sorted(lecture["alternatives"], key=lambda a: a[1], reverse=True)
        if not alternatives:
            continue
        xs = [float(p[0]) for p in lecture["boite"]]
        ys = [float(p[1]) for p in lecture["boite"]]
        elements.append({
            "texte": alternatives[0][0],
            "confiance": alternatives[0][1],
            "alternatives": alternatives,
            "x1": min(xs), "y1": min(ys), "x2": max(xs), "y2": max(ys),
            "cx": (min(xs) + max(xs)) / 2, "cy": (min(ys) + max(ys)) / 2,
            "h": max(max(ys) - min(ys), 1.0),
        })

    # 4) Ordre de lecture : de haut en bas, puis de gauche à droite
    elements.sort(key=lambda e: (round(e["cy"] / 10), e["x1"]))
    return elements
