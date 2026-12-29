"""
Noms de lieux algériens : les 1541 communes, les daïras et les 58 wilayas (en arabe),
chargés depuis donnees/communes_algerie.json (source : github.com/othmanus/algeria-cities).

Ils servent à corriger une lecture OCR PROCHE d'un vrai nom, pour l'écrire exactement comme
sur le document ('بنى مسرس' -> 'بني مسوس', 'سيدى امحمد' -> 'سيدي امحمد').
La correction n'est faite que si la ressemblance est forte ; sinon le texte lu est gardé.
"""
import json
import re
import os
from difflib import SequenceMatcher

from outils_extraction import normaliser

_FICHIER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "donnees", "communes_algerie.json")
with open(_FICHIER, encoding="utf-8") as _f:
    _COMMUNES = json.load(_f)["communes"]

WILAYAS = sorted({c["wilaya"] for c in _COMMUNES})
_NOMS = {}
_WILAYAS_DU_NOM = {}                               # nom simplifié -> wilayas où il existe
for _c in _COMMUNES:
    for _nom in (_c["commune"], _c["daira"], _c["wilaya"]):
        _NOMS.setdefault(normaliser(_nom), _nom)
        _WILAYAS_DU_NOM.setdefault(normaliser(_nom), set()).add(normaliser(_c["wilaya"]))
_LIEUX = list(_NOMS.items())                       # (nom simplifié, nom officiel)
_WILAYAS_NORM = {normaliser(w) for w in WILAYAS}

# Mots qui accompagnent un lieu sans en être un : jamais « corrigés » (sinon 'بلدية' -> 'البليدة')
MOTS_GARDES = {normaliser(m) for m in ["بلدية", "دائرة", "ولاية", "حي", "رقم", "شارع", "طريق", "نهج", "مدينة", "قرية"]}

SEUIL_PLUSIEURS_MOTS = 0.8   # 'بنى مسرس' -> 'بني مسوس'
SEUIL_UN_MOT = 0.85          # un seul mot : il faut être plus sûr
SEUIL_SOUPLE = 0.75          # en dessous : jamais de correction
ECART_MINIMUM = 0.12         # entre 0,75 et le seuil : il faut que ce nom soit nettement le plus proche


def _meilleur_lieu(fenetre, nb_mots, wilaya=None):
    """
    Nom officiel le plus proche. Si la wilaya est écrite à côté ('... - الجزائر'), on préfère
    les communes de cette wilaya ('بني مسوس' (Alger) plutôt que 'بني مستر' (Tlemcen)).
    """
    seuil = SEUIL_UN_MOT if nb_mots == 1 else SEUIL_PLUSIEURS_MOTS
    classement = []
    for cle, nom in _LIEUX:
        if len(cle.split()) != nb_mots or abs(len(cle) - len(fenetre)) > max(3, len(cle) // 2):
            continue
        score = 1.0 if cle == fenetre else SequenceMatcher(None, fenetre, cle).ratio()
        rang = score + (0.1 if wilaya and wilaya in _WILAYAS_DU_NOM.get(cle, ()) else 0)
        classement.append((rang, score, nom))  # tous les noms, pour mesurer l'avance du meilleur
    if not classement:
        return None
    classement.sort(reverse=True)
    rang, score, nom = classement[0]
    if score < SEUIL_SOUPLE:
        return None
    second = classement[1][0] if len(classement) > 1 else 0.0
    # Accepté si très proche, OU assez proche ET nettement devant tous les autres noms
    # ('لحدامات' -> 'الحمامات' : 0,80 et 0,18 d'avance ; 'الرمط' -> 'القرط' : 0,80 mais 0,07 d'avance = refusé)
    if score >= seuil or rang - second >= ECART_MINIMUM:
        return (rang, nom)
    return None


def _wilaya_citee(morceaux):
    for morceau in morceaux:
        cle = normaliser(morceau)
        if cle in _WILAYAS_NORM:
            return cle
        for w in _WILAYAS_NORM:
            if len(cle) >= 4 and SequenceMatcher(None, cle, w).ratio() >= SEUIL_UN_MOT:
                return w
    return None


def corriger_lieu(texte):
    """Remplace les mots lus par le nom de lieu officiel le plus proche, seulement s'il est très proche."""
    if not texte:
        return texte
    morceaux = [m.strip() for m in texte.replace("،", "-").split("-")]
    wilaya = _wilaya_citee(morceaux) if len(morceaux) > 1 else None
    corriges = []
    for morceau in morceaux:
        # Débris de lecture : un « mot » arabe de 1 ou 2 lettres isolé ('ال', 'ن') n'est pas un lieu
        mots = [m for m in morceau.split()
                if not (len(normaliser(m)) <= 2 and not normaliser(m).isdigit() and normaliser(m) not in MOTS_GARDES)]
        # mots tels qu'ils ont été lus
        cles = [normaliser(m) for m in mots]     # mêmes mots, simplifiés pour la comparaison
        resultat, i = [], 0
        while i < len(mots):
            if cles[i] in MOTS_GARDES or not cles[i]:
                resultat.append(mots[i])
                i += 1
                continue
            trouve = None
            for taille in (3, 2, 1):  # on essaie d'abord les noms de 3 mots, puis 2, puis 1
                fenetre_cles = cles[i:i + taille]
                if len(fenetre_cles) == taille and not any(c in MOTS_GARDES or not c for c in fenetre_cles):
                    fenetre = " ".join(fenetre_cles)
                    if len(fenetre) >= 3:
                        meilleur = _meilleur_lieu(fenetre, taille, wilaya)
                        if meilleur:
                            trouve = (meilleur[1], taille)
                            break
            if trouve:
                resultat.append(trouve[0])
                i += trouve[1]
            else:
                resultat.append(mots[i])
                i += 1
        if resultat:
            corriges.append(" ".join(resultat))
    return " - ".join(corriges)


def lieu_reconnu(texte):
    """Vrai si chaque partie du lieu est exactement un nom officiel ('بلدية بومرداس - بومرداس' -> vrai)."""
    if not texte:
        return False
    for morceau in texte.split("-"):
        mots = [m for m in normaliser(morceau).split() if m not in MOTS_GARDES]
        if not mots or " ".join(mots) not in _NOMS:
            return False
    return True


def est_wilaya(texte):
    return normaliser(texte) in _WILAYAS_NORM


def assembler_lieu(morceaux):
    """
    Réunit les morceaux d'un lieu (déjà dans l'ordre de lecture) et remet le tiret avant la wilaya :
    ['بلدية بومرداس', 'بومرداس'] -> 'بلدية بومرداس - بومرداس'
    """
    morceaux = [m.strip() for m in morceaux if m and m.strip()]
    if not morceaux:
        return ""
    if len(morceaux) >= 2 and est_wilaya(corriger_lieu(morceaux[-1])) and "-" not in morceaux[-2]:
        texte = " ".join(morceaux[:-1]) + " - " + morceaux[-1]
    else:
        texte = " ".join(morceaux)
    return corriger_lieu(texte)  # corrigé en entier : la wilaya aide à choisir la bonne commune


# ---------------------------------------------------------------------------- wilaya d'une ville
# (champ « Wilaya » de la carte grise, rempli à partir de la ville ; n'intervient pas dans la lecture OCR)
# Libellés affichés et enregistrés : « 16 - Alger ».
LISTE_WILAYAS = [f"{code} - {nom}" for code, nom in sorted({(c["code_wilaya"], c["wilaya_fr"]) for c in _COMMUNES})]
_LIBELLE_WILAYA = {c["code_wilaya"]: f"{c['code_wilaya']} - {c['wilaya_fr']}" for c in _COMMUNES}
_WILAYAS_D_UN_NOM = {}                             # commune ou wilaya (français ou arabe) -> libellés de wilaya
_NOMS_DE_WILAYA = {}                               # nom de wilaya (français ou arabe) -> libellé
for _c in _COMMUNES:
    _libelle = _LIBELLE_WILAYA[_c["code_wilaya"]]
    for _nom in (_c["commune_fr"], _c["commune"], _c["wilaya_fr"], _c["wilaya"]):
        _WILAYAS_D_UN_NOM.setdefault(normaliser(_nom), set()).add(_libelle)
    for _nom in (_c["wilaya_fr"], _c["wilaya"]):
        _NOMS_DE_WILAYA[normaliser(_nom)] = _libelle
_PREFIXES_LIEU = ("COMMUNE DE ", "COMMUNE D ", "COMMUNE ", "DAIRA DE ", "DAIRA D ", "WILAYA DE ", "WILAYA D ",
                  "بلديه ", "دائره ", "ولايه ")


def _sans_prefixe(texte):
    t = normaliser(texte)
    for prefixe in _PREFIXES_LIEU:
        if t.startswith(prefixe):
            return t[len(prefixe):]
    return t


def wilaya_de_ville(ville):
    """
    Wilaya d'une ville d'Algérie, d'après la liste officielle des communes.
    Renvoie {"wilaya": "16 - Alger" ou "", "choix": [wilayas possibles]} :
      - ville connue dans une seule wilaya            -> cette wilaya ;
      - wilaya écrite après la ville ('X - BOUMERDES') -> cette wilaya ;
      - nom présent dans plusieurs wilayas (ex. EL MARSA) -> "" + les wilayas possibles (l'employé choisit) ;
      - ville inconnue -> "" (rien n'est deviné).
    """
    morceaux = [m for m in re.split(r"\s+-\s+|\s*,\s*", ville or "") if m.strip()]
    if not morceaux:
        return {"wilaya": "", "choix": []}
    if len(morceaux) >= 2 and _sans_prefixe(morceaux[-1]) in _NOMS_DE_WILAYA:
        libelle = _NOMS_DE_WILAYA[_sans_prefixe(morceaux[-1])]
        return {"wilaya": libelle, "choix": [libelle]}
    possibles = sorted(_WILAYAS_D_UN_NOM.get(_sans_prefixe(morceaux[0]), set()))
    return {"wilaya": possibles[0] if len(possibles) == 1 else "", "choix": possibles}
