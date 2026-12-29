"""
Outils communs à l'extraction de la carte grise et du permis.

Principe général (valable pour n'importe quelle photo, pas seulement nos exemples) :
  - on ne se base PAS sur des coordonnées fixes ;
  - on repère les LIBELLÉS imprimés sur le document ("MARQUE", "PUISSANCE", "اللقب"...)
    même s'ils sont un peu mal lus (comparaison approximative) ;
  - on cherche la VALEUR à côté du libellé (au-dessus, à droite, à gauche...) ;
  - chaque valeur est VÉRIFIÉE par une règle (format de date, nombre, plaque...) ;
  - si rien de fiable n'est trouvé, le champ reste vide : on n'invente rien.
"""
import re
import unicodedata
from datetime import date
from difflib import SequenceMatcher

ARABE = re.compile(r"[؀-ۿ]")
LATIN = re.compile(r"[A-Za-z]")
_DIACRITIQUES_ARABES = re.compile(r"[ً-ْٰـ]")
_CHIFFRES_ARABES = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


# ----------------------------------------------------------------------------
#  Nettoyage du texte
# ----------------------------------------------------------------------------

def contient_arabe(texte):
    return bool(ARABE.search(texte or ""))


def normaliser(texte):
    """Majuscules, sans accents, sans ponctuation, arabe simplifié (أ إ آ -> ا, ة -> ه, ى -> ي)."""
    t = (texte or "").translate(_CHIFFRES_ARABES)
    t = unicodedata.normalize("NFKD", t)
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = _DIACRITIQUES_ARABES.sub("", t).upper()
    t = t.replace("ى", "ي").replace("ة", "ه").replace("إ", "ا").replace("أ", "ا").replace("آ", "ا")
    t = re.sub(r"[^0-9A-Z؀-ۿ]+", " ", t)
    return " ".join(t.split())


# Confusions fréquentes de l'OCR quand le texte devrait être un nombre
_VERS_CHIFFRES = str.maketrans("OoQDIl|!SsBZz", "0000111155822")


def vers_chiffres(texte):
    """'0O8' -> '008', 'l5' -> '15' (seulement pour les champs numériques)."""
    return (texte or "").translate(_CHIFFRES_ARABES).translate(_VERS_CHIFFRES)


def nettoyer_valeur(texte):
    """Enlève la ponctuation parasite au début et à la fin : '« 2018`' -> '2018'."""
    return re.sub(r"^[^\w؀-ۿ]+|[^\w؀-ۿ]+$", "", (texte or "").strip())


# ----------------------------------------------------------------------------
#  Repérage des libellés
# ----------------------------------------------------------------------------

def _ressemblance(a, b):
    return SequenceMatcher(None, a, b).ratio()


def _seuil(libelle):
    """Plus le libellé est court, plus on exige une lecture exacte."""
    if len(libelle) <= 4 or (contient_arabe(libelle) and len(libelle) <= 6):
        return 0.99  # ex : 'TYPE', 'اللقب' : un prénom comme 'الياس' ne doit pas passer pour le libellé 'الاسم'
    if len(libelle) <= 8:
        return 0.75
    return 0.74


def _comparer_libelle(texte_norm, libelle_norm):
    """
    Renvoie (score, reste) : score de 0 à 1 indiquant si le texte contient ce libellé,
    et 'reste' = le texte sans le libellé (au cas où la valeur est collée au libellé).
    """
    if not texte_norm or not libelle_norm:
        return 0.0, ""
    mots = texte_norm.split()
    if f" {libelle_norm} " in f" {texte_norm} ":
        reste = f" {texte_norm} ".replace(f" {libelle_norm} ", " ", 1).strip()
        return 1.0, reste
    if _seuil(libelle_norm) > 0.9:  # libellé court : il faut le mot exact
        return 0.0, ""
    n = len(libelle_norm.split())
    meilleur, reste = 0.0, ""
    for taille in (n - 1, n, n + 1):
        if taille < 1:
            continue
        for i in range(len(mots) - taille + 1):
            fenetre = " ".join(mots[i:i + taille])
            score = _ressemblance(fenetre, libelle_norm)
            if score > meilleur:
                meilleur, reste = score, " ".join(mots[:i] + mots[i + taille:])
    return meilleur, reste


def reperer_libelles(elements, libelles):
    """
    Pour chaque texte lu, indique s'il s'agit d'un libellé connu.
    libelles = {"marque": ["MARQUE", "العلامة"], ...}
    Ajoute à chaque élément : 'libelle' (nom du champ ou None), 'couverture', 'reste'.
    """
    prepares = [(champ, normaliser(s)) for champ, synonymes in libelles.items() for s in synonymes]
    for el in elements:
        el["libelle"], el["couverture"], el["reste"] = None, 0.0, ""
        meilleur_rang = 0.0
        for texte, _conf in el["alternatives"]:
            tn = normaliser(texte)
            if not tn:
                continue
            for champ, ln in prepares:
                score, reste = _comparer_libelle(tn, ln)
                if score < _seuil(ln):
                    continue
                couverture = min(1.0, len(ln) / max(len(tn), 1))
                rang = score * (0.5 + 0.5 * couverture)  # le libellé qui "remplit" le mieux le texte gagne
                if rang > meilleur_rang:
                    meilleur_rang = rang
                    el["libelle"], el["couverture"], el["reste"] = champ, couverture, reste
    return elements


def est_libelle_pur(el):
    """Vrai si ce texte est un libellé (et pas une valeur accolée à un libellé)."""
    return el.get("libelle") is not None and (el.get("couverture", 0) >= 0.6 or not el.get("reste"))


# ----------------------------------------------------------------------------
#  Recherche d'une valeur à côté d'un libellé
# ----------------------------------------------------------------------------

def _cout_position(lib, el, direction):
    """Distance (en hauteurs de ligne) entre le libellé et un texte, dans une direction. None si hors zone."""
    h = max(lib["h"], el["h"])
    meme_ligne = abs(el["cy"] - lib["cy"]) <= 0.9 * h
    chevauche_x = min(el["x2"], lib["x2"] + h) - max(el["x1"], lib["x1"] - h) > 0

    if direction == "suite":  # sens de lecture : à droite (français) ou à gauche (arabe)
        direction = "gauche" if contient_arabe(lib["texte"]) else "droite"

    if direction == "dessus":
        ecart = (lib["y1"] - el["y2"]) / h
        if el["cy"] < lib["cy"] and -0.5 <= ecart <= 3.5 and chevauche_x:
            return max(ecart, 0) + abs(el["cx"] - lib["cx"]) / (4 * h)
    elif direction == "dessous":
        ecart = (el["y1"] - lib["y2"]) / h
        if el["cy"] > lib["cy"] and -0.5 <= ecart <= 3.5 and chevauche_x:
            return max(ecart, 0) + abs(el["cx"] - lib["cx"]) / (4 * h)
    elif direction == "droite":
        ecart = (el["x1"] - lib["x2"]) / h
        if meme_ligne and ecart >= -0.5:
            return 0.15 * max(ecart, 0) + abs(el["cy"] - lib["cy"]) / h
    elif direction == "droite_proche":  # « Puissance : 7 » ; pas la case voisine d'un tableau
        ecart = (el["x1"] - lib["x2"]) / h
        if meme_ligne and -0.5 <= ecart <= 2.5:
            return 0.15 * max(ecart, 0) + abs(el["cy"] - lib["cy"]) / h
    elif direction == "gauche":
        ecart = (lib["x1"] - el["x2"]) / h
        if meme_ligne and ecart >= -0.5:
            return 0.15 * max(ecart, 0) + abs(el["cy"] - lib["cy"]) / h
    return None


def _appartient_a_un_autre_libelle(elements, el, lib):
    """Vrai si le texte el est écrit juste après un autre libellé, sur la même ligne (« Genre : VP »)."""
    for autre in elements:
        if autre is lib or autre is el or not est_libelle_pur(autre):
            continue
        h = max(autre["h"], el["h"])
        direction = "gauche" if contient_arabe(autre["texte"]) else "droite"
        cout = _cout_position(autre, el, direction)
        if cout is not None:
            ecart = (el["x1"] - autre["x2"]) if direction == "droite" else (autre["x1"] - el["x2"])
            if ecart <= 3 * h:
                return True
    return False


def valeur_validee(el, valider):
    """Essaie les lectures d'un texte (la plus sûre d'abord). Renvoie (valeur, confiance) ou None."""
    for texte, conf in el["alternatives"]:
        valeur = valider(texte)
        if valeur:
            return valeur, conf
    return None


def chercher_pres_libelle(elements, champ, valider, directions, meme_ecriture=False):
    """
    Cherche la valeur du champ à côté de son libellé.
    directions = [("dessus", 0), ("droite", 1.0)] : direction et pénalité (préférence).
    meme_ecriture=True : libellé arabe -> valeur en arabe ; libellé français -> valeur en lettres latines.
    Renvoie {"valeur", "confiance", "methode"} ou None.
    """
    meilleur = None
    valider_base = valider
    for lib in [e for e in elements if e.get("libelle") == champ]:
        if meme_ecriture:
            lib_arabe = contient_arabe(lib["texte"])
            valider = lambda t, a=lib_arabe: valider_base(t) if contient_arabe(t) == a else None
        # Cas 1 : la valeur est collée au libellé dans le même bloc ("DATE 2018/12/13")
        if lib.get("reste"):
            valeur = valider(lib["reste"])
            if valeur:
                candidat = (0.0, valeur, lib["confiance"])
                if meilleur is None or candidat[0] < meilleur[0]:
                    meilleur = candidat
        # Cas 2 : la valeur est un texte voisin
        for el in elements:
            if el is lib or est_libelle_pur(el):
                continue
            if meme_ecriture and contient_arabe(el["texte"]) != contient_arabe(lib["texte"]):
                continue  # ex : mot arabe 'اعمر' dont la 2e lecture latine 'nei' ne doit pas passer pour la profession
            for direction, penalite in directions:
                cout = _cout_position(lib, el, direction)
                if cout is None:
                    continue
                if direction in ("dessus", "dessous") and _appartient_a_un_autre_libelle(elements, el, lib):
                    continue  # ex : 'VP' de « Genre : VP » ne peut pas être la carrosserie de la ligne du dessous
                trouve = valeur_validee(el, valider)
                if not trouve:
                    continue
                candidat = (cout + penalite, trouve[0], trouve[1])
                if meilleur is None or candidat[0] < meilleur[0]:
                    meilleur = candidat
    if meilleur is None:
        return None
    return {"valeur": meilleur[1], "confiance": meilleur[2], "methode": "libellé"}


def elements_sur_ligne_apres(elements, libelles, valider, valeur_trouvee):
    """
    Réunit les morceaux d'une valeur écrite après son libellé sur la même ligne
    (vers la gauche si le libellé est en arabe, vers la droite s'il est en français).
    On s'arrête au premier trou trop grand ou au premier autre libellé.
    Renvoie [(texte, confiance), ...] dans l'ordre de lecture, ou [] si rien de mieux.
    """
    for lib in libelles:
        arabe = contient_arabe(lib["texte"])
        ligne = [e for e in elements if e is not lib and abs(e["cy"] - lib["cy"]) <= 0.9 * max(e["h"], lib["h"])
                 and (e["x2"] <= lib["x1"] + 0.5 * lib["h"] if arabe else e["x1"] >= lib["x2"] - 0.5 * lib["h"])]
        ligne.sort(key=lambda e: -e["x2"] if arabe else e["x1"])  # ordre de lecture
        morceaux, bord = [], lib["x1"] if arabe else lib["x2"]
        for el in ligne:
            if est_libelle_pur(el):
                break
            trou = (bord - el["x2"]) if arabe else (el["x1"] - bord)
            if morceaux and trou > 2.5 * max(el["h"], lib["h"]):
                break
            trouve = valeur_validee(el, valider)
            if not trouve or contient_arabe(trouve[0]) != arabe:
                if morceaux:
                    break
                continue
            morceaux.append(trouve)
            bord = el["x1"] if arabe else el["x2"]
        if any(m[0] == valeur_trouvee for m in morceaux):
            return morceaux
    return []


def elements_proches_libelle(elements, champ, direction):
    """Tous les textes (non libellés) situés dans une direction autour du libellé, triés par position."""
    resultat = []
    for lib in [e for e in elements if e.get("libelle") == champ]:
        for el in elements:
            if el is not lib and not est_libelle_pur(el) and _cout_position(lib, el, direction) is not None:
                if el not in resultat:
                    resultat.append(el)
    return sorted(resultat, key=lambda e: (e["cy"], e["x1"]))


def libelle_proche(elements, el, champs, distance=4.0):
    """Vrai si un libellé de l'un de ces champs est à proximité du texte el."""
    for lib in elements:
        if lib.get("libelle") in champs:
            h = max(lib["h"], el["h"])
            if abs(lib["cy"] - el["cy"]) <= distance * h and min(el["x2"], lib["x2"] + 2 * h) - max(el["x1"], lib["x1"] - 2 * h) > 0:
                return True
    return False


# ----------------------------------------------------------------------------
#  Validateurs : renvoient la valeur propre, ou None si le texte ne convient pas
# ----------------------------------------------------------------------------

ANNEE_COURANTE = date.today().year
CHIFFRES_ARABES_INDIENS = re.compile(r"[٠-٩۰-۹]")


def _annee_complete(annee):
    """'69' -> 1969, '17' -> 2017, '1987' -> 1987."""
    a = int(annee)
    if len(annee) == 2:
        a = 2000 + a if 2000 + a <= ANNEE_COURANTE + 10 else 1900 + a
    return a


def trouver_dates(texte):
    """Toutes les dates d'un texte, au format AAAA-MM-JJ."""
    t = vers_chiffres(texte).replace(",", ".")
    dates = []
    # Séparateur : « . », « / », « - » ou un espace ('06.08 2023' : point oublié par l'OCR) ;
    # au moins un des deux séparateurs doit être un vrai signe (sinon '12345 410 15' passerait pour une date)
    sep = r"\s*([./\-]|\s)\s*"
    motifs = [
        (rf"(?<!\d)(\d{{4}}){sep}(\d{{1,2}}){sep}(\d{{1,2}})(?!\d)", ("a", "m", "j")),
        (rf"(?<!\d)(\d{{1,2}}){sep}(\d{{1,2}}){sep}(\d{{4}})", ("j", "m", "a")),
        (rf"(?<!\d)(\d{{1,2}}){sep}(\d{{1,2}}){sep}(\d{{2}})(?!\d)", ("j", "m", "a")),
    ]
    deja_vu = set()
    for motif, ordre in motifs:
        for m in re.finditer(motif, t):
            if any(m.start() < fin and debut < m.end() for debut, fin in deja_vu):
                continue
            groupes = m.groups()  # (nombre, séparateur, nombre, séparateur, nombre)
            if not (groupes[1].strip() or groupes[3].strip()):
                continue  # deux espaces : pas une date
            parties = dict(zip(ordre, (groupes[0], groupes[2], groupes[4])))
            try:
                d = date(_annee_complete(parties["a"]), int(parties["m"]), int(parties["j"]))
            except ValueError:
                continue
            if 1900 <= d.year <= ANNEE_COURANTE + 15:
                deja_vu.add((m.start(), m.end()))
                dates.append(d.isoformat())
    return dates


def valider_date(texte):
    dates = trouver_dates(texte)
    return dates[0] if dates else None


def valider_annee(texte):
    """Une année seule (ex : '2018'), pas une date complète."""
    if trouver_dates(texte):
        return None
    t = re.sub(r"[\s.,'`\"~]", "", vers_chiffres(nettoyer_valeur(texte)))
    m = re.fullmatch(r"(19[5-9]\d|20\d\d)", t)
    if m and int(m.group(1)) <= ANNEE_COURANTE + 1:
        return m.group(1)
    return None


def valider_entier(minimum, maximum, chiffres_max=4, case_3_chiffres=False):
    """
    Fabrique un validateur de nombre entier compris entre minimum et maximum.
    case_3_chiffres : la carte grise écrit ces valeurs sur 3 chiffres ('008', '005') ; si l'OCR y colle
    un bout du libellé voisin ('00841' = '008' + 'القوة'), on garde les 3 premiers chiffres.
    """
    def valider(texte):
        if CHIFFRES_ARABES_INDIENS.search(texte or ""):
            return None  # '٧٤ ٧٢' : lettres mal lues (la carte grise écrit les nombres en chiffres latins)
        brut = nettoyer_valeur(texte)
        if case_3_chiffres:
            m = re.match(r"\s*(0\d{2})\D*\d", vers_chiffres(brut))
            if m:
                brut = m.group(1)
            elif re.fullmatch(r"0\d{3,}", re.sub(r"[\s.,]", "", vers_chiffres(brut))):
                brut = re.sub(r"[\s.,]", "", vers_chiffres(brut))[:3]  # chiffres seulement ('F005OL' refusé)
        t = re.sub(r"[\s.,]", "", vers_chiffres(brut))
        if not t or len(t) > chiffres_max or not t.isdigit():
            return None
        if sum(c.isdigit() for c in brut) < len(brut.replace(" ", "")) / 2:
            return None  # trop de lettres à l'origine : sûrement pas un nombre
        n = int(t)
        return str(n) if minimum <= n <= maximum else None
    return valider


def valider_texte(texte, max_longueur=80):
    """Un texte avec au moins 2 lettres (latin ou arabe)."""
    t = " ".join(nettoyer_valeur(texte).split())
    lettres = sum(c.isalpha() for c in t)
    if lettres < 2 or len(t) > max_longueur:
        return None
    if lettres < len(t.replace(" ", "")) / 2:
        return None  # surtout des chiffres / symboles
    return t


def valider_nom_latin(texte):
    """Un nom ou prénom en lettres latines : 'Benali Samir' -> 'BENALI SAMIR'."""
    t = re.sub(r"^\s*\d{1,2}[a-dA-D]?\s*[.,:]?\s*", "", texte or "")  # enlève un repère '1.' collé
    t = nettoyer_valeur(t)
    if not t or not re.fullmatch(r"[A-Za-zÀ-ÿ' \-]+", t):
        return None
    if sum(c.isalpha() for c in t) < 2 or len(t.split()) > 5:
        return None
    return " ".join(t.upper().split())


def valider_texte_arabe(texte):
    t = valider_texte(texte)
    return t if t and contient_arabe(t) else None


def champ(valeur="", confiance=0.0, methode="", verifie=False):
    """
    Format commun d'un champ extrait.
    verifie=True : la valeur a été confirmée par une liste officielle (ex. nom de commune).
    """
    confiance = float(confiance or 0)
    if contient_arabe(valeur) and not verifie:
        confiance = min(confiance, 0.5)  # la confiance d'EasyOCR en arabe n'est pas fiable : toujours « à vérifier »
    return {"valeur": valeur or "", "confiance": round(confiance, 2), "methode": methode}
