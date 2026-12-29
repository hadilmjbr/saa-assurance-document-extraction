"""
Extraction des informations d'un permis de conduire algérien.

Permis biométrique (format carte) : les champs sont numérotés
  1 nom, 2 prénom, 3 date et lieu de naissance, 4a date de délivrance, 4b date d'expiration,
  4c autorité de délivrance, 4d numéro d'identification national (NIN), 5 numéro du permis,
  9 catégories, 15 sexe.
Les libellés ne sont écrits qu'en arabe et sont souvent mal lus : on s'appuie donc surtout
sur la FORME des valeurs (n° de permis, NIN à 18 chiffres, dates) et sur leur ordre.
Les libellés (arabes, ou français pour l'ancien permis) sont utilisés quand ils sont lus.
"""
import re
from datetime import date

from lieux import assembler_lieu, corriger_lieu, lieu_reconnu
from outils_extraction import (
    champ, chercher_pres_libelle, contient_arabe, est_libelle_pur, normaliser, reperer_libelles,
    trouver_dates, valeur_validee, valider_date, valider_nom_latin, valider_texte_arabe,
    vers_chiffres, nettoyer_valeur,
)

LIBELLES = {
    "num_permis": ["رقم الرخصة", "PERMIS N", "NUMERO DU PERMIS", "N DU PERMIS", "PERMIS DE CONDUIRE N"],
    "lieu_delivrance": ["سلطة الاصدار", "DELIVRE PAR", "DELIVRE A", "AUTORITE", "LIEU DE DELIVRANCE"],
    "date_delivrance": ["تاريخ الاصدار", "DELIVRE LE", "DATE DE DELIVRANCE"],
    "date_expiration": ["تاريخ الانتهاء", "VALABLE JUSQU'AU", "DATE D'EXPIRATION", "EXPIRE LE"],
    "nom": ["اللقب", "NOM"],
    "prenom": ["الاسم", "PRENOM", "PRENOMS"],
    "date_naissance": ["تاريخ ومكان الميلاد", "تاريخ و مكان الميلاد", "NE LE", "NEE LE", "DATE DE NAISSANCE",
                       "DATE ET LIEU DE NAISSANCE"],
    "lieu_naissance": ["LIEU DE NAISSANCE", "مكان الميلاد"],
    "nin": ["رقم التعريف الوطني", "NIN", "NUMERO D'IDENTIFICATION NATIONAL"],
    "categories": ["اصناف رخص السياقة", "CATEGORIES", "CATEGORIE"],
    "sexe": ["الجنس", "SEXE"],
    "_autre": ["PERMIS DE CONDUIRE", "DRIVING LICENSE", "DRIVING LICENCE", "رخصة السياقة",
               "الجمهورية الجزائرية الديمقراطية الشعبية", "REPUBLIQUE ALGERIENNE DEMOCRATIQUE ET POPULAIRE"],
}

CATEGORIES = ["A1", "A", "B", "BE", "C1", "C1E", "C", "CE", "D1", "D1E", "D", "DE", "F"]
MOTS_ENTETE = {"DZ", "PERMIS", "DE", "CONDUIRE", "DRIVING", "LICENSE", "LICENCE", "REPUBLIQUE",
               "ALGERIENNE", "DEMOCRATIQUE", "ET", "POPULAIRE"}


# ---------------------------------------------------------------------------- validateurs

def valider_num_permis(texte):
    """N° de permis : 1 ou 2 lettres + 6 à 10 chiffres ('A01234567', 'DA 000000000'), ou chiffres seuls."""
    t = re.sub(r"[\s.\-/]", "", nettoyer_valeur(texte or "")).upper()
    t = re.sub(r"^\^", "A", t)  # le « A » est parfois lu « ^ »
    m = re.fullmatch(r"([A-Z]{1,2})([0-9OQDIlSB]{6,10})", t)
    if m:
        chiffres = vers_chiffres(m.group(2))
        if chiffres.isdigit() and m.group(1) != "DZ":
            return m.group(1) + chiffres
    chiffres = vers_chiffres(t)
    if re.fullmatch(r"\d{7,10}", chiffres) and not trouver_dates(texte):
        return chiffres
    return None


def valider_num_permis_lettres(texte):
    """Forme habituelle du n° de permis biométrique : lettre(s) + chiffres ('A01234567')."""
    valeur = valider_num_permis(texte)
    return valeur if valeur and valeur[0].isalpha() else None


def valider_nin(texte):
    """Numéro d'identification national : 18 chiffres."""
    t = re.sub(r"[\s.\-]", "", vers_chiffres(texte or ""))
    m = re.search(r"(?<!\d)\d{18}(?!\d)", t)
    return m.group() if m else None


def valider_sexe(texte):
    tn = normaliser(texte)
    tn = re.sub(r"^\d{1,2}\s*", "", tn)  # enlève le repère '15'
    if tn in ("M", "MASCULIN", "ذكر"):
        return "M"
    if tn in ("F", "FEMININ", "انثي", "انثى"):
        return "F"
    return None


_RE_CATEGORIE = re.compile(r"C1E|D1E|BE|C1|CE|D1|DE|A1|A|B|C|D|F")


def valider_categories(texte, collees=True):
    """
    'B C' -> 'B C' ; avec collees=True, 'BC' (lettres collées par l'OCR) -> 'B C', 'A1B' -> 'A1 B'.
    Les blocs collés sont limités à 4 caractères sans répétition, pour ne pas prendre un nom ('ADA') pour des catégories.
    """
    t = normaliser(texte)
    t = re.sub(r"^(9D?|9)\s+", "", t)  # enlève le repère '9'
    mots = []
    for mot in t.split():
        if mot in CATEGORIES:
            morceaux = [mot]
        elif collees and len(mot) <= 4:
            morceaux = _RE_CATEGORIE.findall(mot)
            if "".join(morceaux) != mot or len(set(morceaux)) != len(morceaux):
                return None
        else:
            return None  # un mot qui n'est pas fait que de catégories
        mots += [m for m in morceaux if m not in mots]
    return " ".join(mots) if mots else None


def valider_lieu(texte):
    t = valider_texte_arabe(texte)
    if t and not trouver_dates(t):
        return t
    return None


def _est_entete(texte):
    mots = normaliser(texte).split()
    return bool(mots) and all(m in MOTS_ENTETE for m in mots)


# ---------------------------------------------------------------------------- extraction

def _meilleur_partout(elements, valider):
    meilleur, element = None, None
    for el in elements:
        if est_libelle_pur(el):
            continue
        trouve = valeur_validee(el, valider)
        if trouve and (meilleur is None or trouve[1] > meilleur[1]):
            meilleur, element = trouve, el
    return meilleur, element


def _dates(elements):
    """Toutes les dates lues, avec le texte qui les contient."""
    resultat = []
    for el in elements:
        for texte, conf in el["alternatives"]:
            ds = trouver_dates(texte)
            if ds:
                resultat.append({"date": ds[0], "conf": conf, "el": el})
                break
    return resultat


def _repartir_dates(dates):
    """
    Le permis porte 3 dates : naissance, délivrance, expiration.
    La plus ancienne est la naissance ; des deux autres, la plus ancienne est la délivrance.
    """
    uniques = {}
    for d in dates:
        if d["date"] not in uniques or d["conf"] > uniques[d["date"]]["conf"]:
            uniques[d["date"]] = d
    ordre = sorted(uniques.values(), key=lambda d: d["date"])
    naissance = delivrance = expiration = None
    if len(ordre) >= 3:
        naissance, delivrance, expiration = ordre[0], ordre[-2], ordre[-1]
    elif len(ordre) == 2:
        a, b = ordre
        ecart = int(b["date"][:4]) - int(a["date"][:4])
        if 4 <= ecart <= 15:
            delivrance, expiration = a, b  # écart typique de validité (5 ou 10 ans) ; naissance -> permis : 18 ans ou plus
        else:
            naissance, delivrance = a, b
    elif len(ordre) == 1 and int(ordre[0]["date"][:4]) < date.today().year - 16:
        naissance = ordre[0]
    return naissance, delivrance, expiration


def _colonne_libelles(elements):
    """
    Abscisse où commence la colonne des libellés arabes du permis biométrique
    (petits textes collés au bord droit : 'رقم الرخصة', 'تاريخ ومكان الميلاد'...).
    """
    bord_droit = max(e["x2"] for e in elements)
    gauche = min(e["x1"] for e in elements)
    largeur = bord_droit - gauche
    hauteurs = sorted(e["h"] for e in elements if not contient_arabe(e["texte"]) and e["confiance"] >= 0.5)
    h_ref = hauteurs[len(hauteurs) // 2] if hauteurs else None
    petits = [e for e in elements if e["x2"] >= bord_droit - 0.05 * largeur and e["x1"] > gauche + 0.6 * largeur
              and (h_ref is None or e["h"] <= 0.8 * h_ref)]
    if len(petits) >= 2:
        xs = sorted(e["x1"] for e in petits)
        return xs[len(xs) // 2], largeur
    return bord_droit - 0.1 * largeur, largeur


def _enchainer(morceaux):
    """
    Garde le morceau le mieux lu et ses voisins directs sur la ligne (trou de moins de 1,5 hauteur),
    puis les remet dans l'ordre de lecture arabe (de droite à gauche).
    Écarte ainsi les débris éloignés (bout de tampon, chiffres isolés).
    """
    if not morceaux:
        return []
    morceaux = sorted(morceaux, key=lambda m: -m["x2"])
    ancre = max(range(len(morceaux)), key=lambda i: morceaux[i]["confiance"])
    garde = [morceaux[ancre]]
    for sens in (-1, 1):  # vers la droite, puis vers la gauche
        i = ancre + sens
        while 0 <= i < len(morceaux):
            precedent, courant = garde[0] if sens < 0 else garde[-1], morceaux[i]
            trou = (courant["x1"] - precedent["x2"]) if sens < 0 else (precedent["x1"] - courant["x2"])
            if trou > 1.5 * max(precedent["h"], courant["h"]):
                break
            if sens < 0:
                garde.insert(0, courant)
            else:
                garde.append(courant)
            i += sens
    return garde


def _lieu_dans_zone(elements, relire, x_debut, y_haut, y_bas):
    """
    Lieu écrit en arabe dans une zone du permis (entre x_debut et la colonne des libellés).
    1) morceaux déjà lus par l'OCR ; 2) relecture ciblée de la zone agrandie (mot non détecté).
    On garde la meilleure des deux lectures, puis on l'écrit comme le nom officiel (liste des communes).
    """
    x_colonne, largeur = _colonne_libelles(elements)
    x_limite = x_colonne - 0.03 * largeur  # un texte qui commence ici appartient aux libellés

    def utilisables(textes):
        return [t for t in textes if contient_arabe(t["texte"]) and valider_lieu(t["texte"])
                and x_debut <= t["x1"] < x_limite and y_haut <= t["cy"] <= y_bas]

    originaux = utilisables([
        {"texte": e["texte"], "confiance": e["confiance"], "x1": e["x1"], "x2": e["x2"], "cy": e["cy"], "h": e["h"]}
        for e in elements if not est_libelle_pur(e)
    ])
    candidats = [_enchainer(originaux)]
    if relire:  # relectures ciblées de la zone agrandie (PaddleOCR si disponible)
        candidats += [_enchainer(utilisables(lecture)) for lecture in relire(x_debut, y_haut, x_colonne, y_bas)]
    propositions = []
    for chaine in candidats:
        if chaine:
            texte = assembler_lieu([m["texte"] for m in chaine])
            conf = sum(m["confiance"] for m in chaine) / len(chaine)
            # (reconnu en entier, reconnu en partie, confiance, texte)
            propositions.append((lieu_reconnu(texte), lieu_reconnu(texte), conf, texte))
    if not propositions:
        return champ()
    # Un débris de libellé collé au lieu ('اند وبخان لاااد سيدي امحمد') : on garde la plus longue
    # suite de mots qui forme un nom officiel ('سيدي امحمد') — moins prioritaire qu'une lecture reconnue en entier
    for k, (entier, _partiel, conf, texte) in enumerate(propositions):
        if not entier:
            mots = texte.replace(" - ", " ").split()
            for taille in range(len(mots) - 1, 0, -1):
                sous = [" ".join(mots[i:i + taille]) for i in range(len(mots) - taille + 1)]
                trouve = next((corriger_lieu(s) for s in sous if lieu_reconnu(corriger_lieu(s))), None)
                if trouve:
                    propositions[k] = (False, True, conf, trouve)
                    break
    # 1) lecture reconnue en entier ; 2) reconnue en partie ; 3) sinon la lecture la plus sûre
    entier, partiel, conf, texte = max(propositions)
    reconnu = entier or partiel
    if reconnu:
        return champ(texte, max(conf, 0.9), "liste officielle des communes", verifie=True)
    return champ(texte, conf, "position")


def _avec_libelle_ou(elements, nom_champ, valider, directions, secours):
    """Valeur trouvée près du libellé ; sinon la valeur 'secours' (calculée autrement)."""
    trouve = chercher_pres_libelle(elements, nom_champ, valider, directions)
    if trouve:
        return champ(trouve["valeur"], trouve["confiance"], "libellé")
    return secours


def extraire_permis(elements, relire=None):
    """relire(x1, y1, x2, y2) : relecture ciblée d'une zone (facultatif, fournie par ocr.analyser_image)."""
    reperer_libelles(elements, LIBELLES)
    apres = [("suite", 0.0), ("droite", 0.3), ("gauche", 0.3), ("dessous", 1.2)]

    # --- Numéro du permis et NIN : reconnaissables à leur forme
    # (on préfère la forme lettre + chiffres 'A01234567' à une suite de chiffres, qui peut être une date mal lue)
    num, el_num = _meilleur_partout(elements, valider_num_permis_lettres)
    if not num:
        num, el_num = _meilleur_partout(elements, valider_num_permis)
        # Numéro sans sa lettre (ex. '^0000023') : relecture de la case agrandie pour retrouver 'A00000234'
        if relire and el_num:
            h = el_num["h"]
            for lecture in relire(el_num["x1"] - 1.5 * h, el_num["y1"] - 0.4 * h, el_num["x2"] + 1.5 * h,
                                  el_num["y2"] + 0.4 * h, "fr"):
                lus = [(valider_num_permis_lettres(t["texte"]), t["confiance"]) for t in lecture]
                lus = [l for l in lus if l[0]]
                if lus:
                    num = max(lus, key=lambda l: l[1])
                    break
    nin, el_nin = _meilleur_partout(elements, valider_nin)

    # --- Dates : réparties selon leur ordre chronologique
    naissance, delivrance, expiration = _repartir_dates(_dates(elements))

    # --- Nom et prénom : textes en lettres latines situés entre les dates du haut et la date de naissance
    haut = max([d["el"]["cy"] for d in (delivrance, expiration) if d] + [el_num["cy"] if el_num else -1])
    bas = naissance["el"]["cy"] if naissance else (el_nin["cy"] if el_nin else float("inf"))
    noms = []
    for el in elements:
        if est_libelle_pur(el) or not (haut < el["cy"] <= bas + 0.3 * el["h"]):
            continue
        if any(contient_arabe(t) and c >= 0.15 for t, c in el["alternatives"]) or el["confiance"] < 0.25:
            continue  # zone écrite en arabe (sa lecture en latin n'est que du bruit, ex. 'sys') ou trop mal lue
        if naissance and el["x1"] > naissance["el"]["x2"]:
            continue  # les noms latins sont dans la colonne de gauche, alignés sur la date de naissance
        trouve = valeur_validee(el, valider_nom_latin)
        if trouve and not _est_entete(trouve[0]) and not valider_categories(trouve[0], collees=False) \
                and not valider_sexe(trouve[0]) and len(trouve[0].replace(" ", "")) >= 2:
            noms.append((el, trouve))
    noms.sort(key=lambda n: n[0]["cy"])
    nom_secours = champ(noms[0][1][0], noms[0][1][1], "position") if noms else champ()
    prenom_secours = champ(noms[1][1][0], noms[1][1][1], "position") if len(noms) > 1 else champ()

    # --- Lieu de délivrance (4c) : texte arabe entre le n° de permis et la date de délivrance
    lieu_deliv = champ()
    if delivrance:
        d_el = delivrance["el"]
        colonne_dates = min(x["el"]["x1"] for x in (delivrance, expiration) if x)
        # bande entre le centre de la ligne du n° de permis et celui de la date de délivrance
        y_haut = el_num["cy"] if el_num and el_num["cy"] < d_el["cy"] else d_el["y1"] - 3 * d_el["h"]
        lieu_deliv = _lieu_dans_zone(elements, relire, colonne_dates - d_el["h"], y_haut, d_el["cy"])

    # --- Lieu de naissance : texte arabe sur la même ligne que la date de naissance, à sa droite
    lieu_naiss = champ()
    if naissance:
        n_el = naissance["el"]
        lieu_naiss = _lieu_dans_zone(elements, relire, n_el["x2"] + 0.3 * n_el["h"],
                                     n_el["y1"] - 0.4 * n_el["h"], n_el["y2"] + 0.4 * n_el["h"])

    # --- Catégories : ligne composée uniquement de catégories (A, B, C...) sous la date de naissance
    categories, el_cat = champ(), None
    limite = naissance["el"]["cy"] if naissance else haut
    for el in elements:
        if el["cy"] > limite and not est_libelle_pur(el):
            trouve = valeur_validee(el, valider_categories)
            if trouve:
                el_cat = el
                # regrouper les catégories écrites sur la même ligne
                ligne = [e for e in elements if abs(e["cy"] - el["cy"]) <= 0.6 * el["h"]]
                mots = []
                for e in sorted(ligne, key=lambda e: e["x1"]):
                    v = valeur_validee(e, valider_categories)
                    if v:
                        mots += [m for m in v[0].split() if m not in mots]
                categories = champ(" ".join(mots), trouve[1], "position")
                break

    # --- Sexe : 'M'/'F' seul sur sa ligne, ou ذكر / أنثى
    sexe = champ()
    for el in sorted(elements, key=lambda e: -e["cy"]):
        trouve = valeur_validee(el, valider_sexe)
        if not trouve or est_libelle_pur(el):
            continue
        voisins_latins = [e for e in elements if e is not el and abs(e["cy"] - el["cy"]) <= 0.6 * el["h"]
                          and not contient_arabe(e["texte"]) and not re.fullmatch(r"\d{1,2}\.?", e["texte"].strip())]
        if contient_arabe(el["texte"]) or not voisins_latins:
            sexe = champ(trouve[0], trouve[1], "position")
            break

    # Sexe non détecté (lettre seule, souvent trop petite) : relecture ciblée de la ligne sous les catégories.
    # Seulement si la ligne des catégories est courte (« 9. B C ») : l'ancien modèle a un tableau de catégories.
    if not sexe["valeur"] and relire and el_cat and len(categories["valeur"].split()) <= 3 and noms:
        colonne, h = noms[0][0]["x1"], el_cat["h"]
        for lecture in relire(colonne - h, el_cat["y2"] + 0.2 * h, colonne + 2.5 * h, el_cat["y2"] + 2.6 * h, "fr"):
            lettres = [t for t in lecture if valider_sexe(t["texte"])]
            if lettres:
                meilleur = max(lettres, key=lambda t: t["confiance"])
                sexe = champ(valider_sexe(meilleur["texte"]), min(meilleur["confiance"], 0.55), "relecture")
                break

    d = lambda x: champ(x["date"], x["conf"], "ordre des dates") if x else champ()
    return {
        "nom": _avec_libelle_ou(elements, "nom", valider_nom_latin, apres, nom_secours),
        "prenom": _avec_libelle_ou(elements, "prenom", valider_nom_latin, apres, prenom_secours),
        "date_naissance": _avec_libelle_ou(elements, "date_naissance", valider_date, apres, d(naissance)),
        "lieu_naissance": _avec_libelle_ou(elements, "lieu_naissance", valider_lieu, apres, lieu_naiss),
        "sexe": _avec_libelle_ou(elements, "sexe", valider_sexe, apres, sexe),
        "num_permis": _avec_libelle_ou(elements, "num_permis", valider_num_permis, apres,
                                       champ(num[0], num[1], "format") if num else champ()),
        "categories": _avec_libelle_ou(elements, "categories", valider_categories, apres, categories),
        "date_delivrance": _avec_libelle_ou(elements, "date_delivrance", valider_date, apres, d(delivrance)),
        "date_expiration": _avec_libelle_ou(elements, "date_expiration", valider_date, apres, d(expiration)),
        "lieu_delivrance": _avec_libelle_ou(elements, "lieu_delivrance", valider_lieu, apres, lieu_deliv),
        "nin": _avec_libelle_ou(elements, "nin", valider_nin, apres,
                                champ(nin[0], nin[1], "format") if nin else champ()),
    }
