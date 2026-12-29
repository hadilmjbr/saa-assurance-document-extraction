"""
Extraction des informations d'une carte grise algérienne.

Pour chaque champ on combine :
  - un FORMAT reconnaissable partout sur le document (plaque, numéro de châssis, marque connue...)
  - le LIBELLÉ imprimé à côté de la valeur ("PUISSANCE", "MARQUE"...), en français ou en arabe.
"""
import re

from lieux import corriger_lieu, lieu_reconnu
from outils_extraction import (
    champ, chercher_pres_libelle, elements_proches_libelle, elements_sur_ligne_apres, libelle_proche,
    nettoyer_valeur, normaliser, reperer_libelles, valeur_validee, valider_annee, valider_date, valider_entier,
    valider_nom_latin, valider_texte, vers_chiffres, est_libelle_pur, _ressemblance, contient_arabe,
    CHIFFRES_ARABES_INDIENS, trouver_dates,
)

# Libellés imprimés sur les cartes grises (plusieurs écritures possibles)
LIBELLES = {
    "immatriculation": ["NUMERO D'IMMATRICULATION", "N D'IMMATRICULATION", "IMMATRICULATION", "رقم التسجيل",
                        "رقم الترقيم", "رقم التسجيل الحالي"],
    "ancienne_immatriculation": ["PRECEDENT NUMERO", "NUMERO PRECEDENT", "ANCIEN NUMERO", "الرقم السابق",
                                 "رقم التسجيل السابق"],
    "nom": ["NOM ET PRENOM", "NOM ET PRENOMS", "NOM PRENOM", "RAISON SOCIALE", "PROPRIETAIRE", "TITULAIRE",
            "السيد", "الاسم واللقب", "اللقب والاسم", "المالك"],
    "profession": ["PROFESSION", "المهنة"],
    "adresse": ["ADRESSE", "DOMICILE", "العنوان"],
    "commune": ["COMMUNE", "VILLE", "البلدية"],
    "date_carte_grise": ["DATE", "DATE DE DELIVRANCE", "DELIVRE LE", "التاريخ", "تاريخ التسليم"],
    "genre": ["GENRE", "GENRE NATIONAL", "النوع", "الصنف"],
    "marque": ["MARQUE", "العلامة"],
    "type_vehicule": ["TYPE", "MODELE", "DENOMINATION COMMERCIALE", "TYPE COMMERCIAL", "الطراز", "النمط"],
    "num_chassis": ["N DANS LA SERIE DU TYPE", "NUMERO DANS LA SERIE DU TYPE", "DANS LA SERIE DU TYPE",
                    "NUMERO DE SERIE", "N DE SERIE", "NUMERO DE CHASSIS", "N CHASSIS", "CHASSIS", "VIN",
                    "رقم التسلسل في الطراز", "رقم الهيكل", "الرقم التسلسلي"],
    "carrosserie": ["CARROSSERIE", "الهيكل", "نوع الهيكل"],
    "num_moteur": ["N MOTEUR", "N DU MOTEUR", "NUMERO DU MOTEUR", "NUMERO MOTEUR", "رقم المحرك"],
    "cylindree": ["CYLINDREE", "CYLINDREE CM3", "سعة الاسطوانات", "سعة المحرك"],
    "energie": ["ENERGIE", "SOURCE D'ENERGIE", "CARBURANT", "الطاقة", "نوع الطاقة", "الوقود"],
    "puissance": ["PUISSANCE", "PUISSANCE FISCALE", "PUISSANCE ADMINISTRATIVE", "القوة", "القوة الجبائية", "القدرة"],
    "nombre_places": ["PLACES ASSISES", "NOMBRE DE PLACES", "PLACES", "المقاعد", "عدد المقاعد", "المقاعد الجالسة"],
    "poids_total": ["POIDS TOTAL EN CHARGE", "POIDS TOTAL", "PTAC", "EN CHARGE",  # (libellé sur 2 lignes)
                    "الوزن الإجمالي", "الوزن الكلي", "الوزن الاجمالي المحمل"],
    # « CHARGE » / « UTILE » seuls : le libellé est sur 2 lignes et souvent mal lu ('CHAAGE' / 'Uile')
    "charge_utile": ["CHARGE UTILE", "CHARGE", "UTILE", "الحمولة", "الحمولة النافعة"],
    "annee_mise_circulation": ["ANNEE DE PREMIERE MISE EN CIRCULATION", "PREMIERE MISE EN CIRCULATION",
                               "ANNEE DE PREMIERE",  # le libellé est souvent coupé en 2 lignes
                               "MISE EN CIRCULATION", "DATE DE PREMIERE MISE EN CIRCULATION", "سنة اول استعمال",
                               "تاريخ اول استعمال", "سنة اول سير"],
    # Libellés sans champ à remplir : servent seulement à ne pas les prendre pour des valeurs
    "_autre": ["QUITTANCE", "CERTIFICAT D'IMMATRICULATION", "CARTE D'IMMATRICULATION", "CARTE GRISE",
               "DUPLICATA", "WILAYA", "REPUBLIQUE ALGERIENNE", "CERTIFICAT D'IMMATRICULATION DE VEHICULE",
               "الجمهورية الجزائرية", "ولاية", "وصل", "رقم الوصل", "المولود بتاريخ", "بطاقة الترقيم",
               "شهادة التسجيل", "البطاقة الرمادية", "الدائرة"],
}

# Marques automobiles courantes en Algérie (écriture latine et arabe)
MARQUES = {
    "RENAULT": ["RENAULT", "رونو"], "PEUGEOT": ["PEUGEOT", "بيجو"], "CITROEN": ["CITROEN", "سيتروان", "ستروين", "سيتروين"],
    "DACIA": ["DACIA", "داسيا"], "VOLKSWAGEN": ["VOLKSWAGEN", "VW", "فولكس فاكن", "فولكسفاكن", "فولكس فاغن", "فولكسفاغن"],
    "HYUNDAI": ["HYUNDAI", "هيونداي", "هونداي"], "KIA": ["KIA", "كيا"], "TOYOTA": ["TOYOTA", "تويوتا"],
    "NISSAN": ["NISSAN", "نيسان"], "SUZUKI": ["SUZUKI", "سوزوكي"], "CHEVROLET": ["CHEVROLET", "شفروليه", "شيفروليه", "شوفروليه"],
    "FIAT": ["FIAT", "فيات"], "SEAT": ["SEAT", "سيات", "صيات"], "SKODA": ["SKODA", "سكودا", "صكودا"],
    "FORD": ["FORD", "فورد"],
    "MERCEDES-BENZ": ["MERCEDES", "MERCEDES BENZ", "مرسيدس"], "BMW": ["BMW"], "AUDI": ["AUDI", "اودي"],
    "OPEL": ["OPEL", "اوبل"], "MITSUBISHI": ["MITSUBISHI", "ميتسوبيشي"], "MAZDA": ["MAZDA", "مازدا"],
    "HONDA": ["HONDA", "هوندا"], "ISUZU": ["ISUZU", "ايسوزو"], "CHERY": ["CHERY", "شيري"], "GEELY": ["GEELY", "جيلي"],
    "CHANGAN": ["CHANGAN"], "DFSK": ["DFSK"], "JAC": ["JAC"], "GREAT WALL": ["GREAT WALL"], "HAVAL": ["HAVAL"],
    "DAEWOO": ["DAEWOO", "دايو"], "SSANGYONG": ["SSANGYONG"], "JEEP": ["JEEP", "جيب"], "LAND ROVER": ["LAND ROVER"],
    "IVECO": ["IVECO", "ايفيكو"], "SNVI": ["SNVI"], "LADA": ["LADA", "لادا"], "VOLVO": ["VOLVO", "فولفو"],
    "MAHINDRA": ["MAHINDRA"], "TATA": ["TATA"], "PROTON": ["PROTON"], "BAIC": ["BAIC"], "FAW": ["FAW"],
    "FOTON": ["FOTON"], "JMC": ["JMC"], "DONGFENG": ["DONGFENG"], "ZOTYE": ["ZOTYE"], "SUBARU": ["SUBARU"],
    "ALFA ROMEO": ["ALFA ROMEO"], "MG": ["MG"], "BYD": ["BYD"], "DS": ["DS"], "MINI": ["MINI"],
}

ENERGIES = {
    "ESSENCE": ["ESSENCE", "ESS", "ES", "SUPER", "SANS PLOMB", "بنزين"],
    "GASOIL": ["GASOIL", "GAZOIL", "GAZOLE", "DIESEL", "GO", "G0", "مازوت", "ديزل"],
    "GPL": ["GPL", "ES GPL", "ESSENCE GPL", "GPL C", "غاز"],
    "ELECTRIQUE": ["ELECTRIQUE", "EL", "كهرباء"],
    "HYBRIDE": ["HYBRIDE", "EH", "هجين"],
}

# Mots en majuscules du haut de la carte qui ne sont pas un nom de personne
MOTS_NON_NOMS = {"WILAYA", "ALGER", "DALGER", "TIZI", "OUZOU", "TIZI-OUZOU", "BEJAIA", "ORAN", "DATE", "QUITTANCE",
                 "PROFESSION", "ADRESSE", "COMMUNE", "DUPLICATA", "NUMERO", "IMMATRICULATION", "LMO", "DZ"}

# Valeur en général au-dessus du libellé (tableau) ; à droite seulement tout près (« Puissance : 7 »)
TABLEAU = [("dessus", 0.0), ("droite_proche", 1.0), ("dessous", 1.5)]
LIGNE = [("suite", 0.0)]                                          # valeur après le libellé (à gauche en arabe)


# ---------------------------------------------------------------------------- validateurs propres à la carte grise

_RE_IMMAT = re.compile(r"(?<!\d)(\d{5,6})\s*[.\-/ ]?\s*(\d{3})\s*[.\-/ ]?\s*(\d{2})(?!\d)")


def valider_immatriculation(texte):
    """Plaque algérienne : numéro (5-6 chiffres) + catégorie/année (3) + wilaya (2) -> '012345 118 16'."""
    t = vers_chiffres(texte).replace(",", ".")
    for m in _RE_IMMAT.finditer(t):
        serie, annee, wilaya = m.groups()
        if 1 <= int(wilaya) <= 69:
            return f"{serie} {annee} {wilaya}"
    return None


def valider_ancienne_immatriculation(texte):
    """Précédent numéro : même forme qu'une plaque, avec 2 ou 3 chiffres au milieu ('023822.00.48')."""
    if CHIFFRES_ARABES_INDIENS.search(texte or ""):
        return None
    motif = r"(?<!\d)(\d{5,6})\s*[.\-/ !:]?\s*(\d{2,3})\s*[.\-/ !:]?\s*(\d{2})(?!\d)"
    # d'abord le texte tel quel ('023822!00.48' : '!' sépare), puis avec les confusions corrigées ('|6' -> '16')
    for t in ((texte or "").replace(",", "."), vers_chiffres(texte).replace(",", ".")):
        m = re.search(motif, t)
        if m:
            return " ".join(m.groups())
    return None


def valider_vin(texte):
    """Numéro de châssis (VIN) standard : 17 caractères, jamais de I, O ou Q."""
    if sum(c.isdigit() for c in texte or "") < 4:
        return None  # un vrai VIN contient plusieurs chiffres (évite les mots mal lus)
    t = re.sub(r"[^A-Za-z0-9]", "", texte or "").upper()
    t = t.replace("O", "0").replace("Q", "0").replace("I", "1")
    m = re.search(r"[A-HJ-NPR-Z0-9]{17}", t)
    if m and re.search(r"\d", m.group()) and re.search(r"[A-Z]", m.group()):
        return m.group()
    return None


def valider_numero_serie(texte):
    """Numéro de série plus court (anciens véhicules) : lettres et chiffres, au moins 1 chiffre."""
    t = re.sub(r"[^A-Za-z0-9]", "", texte or "").upper()
    return t if 5 <= len(t) <= 20 and re.search(r"\d", t) else None


def marque_connue(texte, accepter_courtes=False, seuil=0.84):
    """
    Marque de la liste connue. seuil : ressemblance minimale ; 0.75 seulement quand le texte vient
    de la case MARQUE relue (ex. 'اوتكس فاكن' lu pour 'فولكس فاكن').
    """
    tn = normaliser(texte)
    if not tn:
        return None
    meilleure = None
    for nom, ecritures in MARQUES.items():
        for e in ecritures:
            en = normaliser(e)
            if len(en) <= 3 and not accepter_courtes:
                continue
            if f" {en} " in f" {tn} ":
                return nom
            if len(en) >= 5:
                score = max(_ressemblance(mot, en) for mot in [tn] + tn.split())
                if score >= seuil and (meilleure is None or score > meilleure[0]):
                    meilleure = (score, nom)
    return meilleure[1] if meilleure else None


# Codes constructeur (3 premiers caractères du n° de châssis, norme ISO 3780) les plus courants en Algérie
WMI_CONNUS = {
    "WVW", "WV1", "WV2", "WVG", "VF1", "VF3", "VF7", "VF6", "VR3", "VXK", "UU1", "TMB", "KMH", "KNA", "KNE", "KND",
    "WDB", "WDD", "WDC", "WDF", "9BM", "VSS", "ZFA", "ZFF", "JTD", "JTE", "JT2", "JTM", "JN1", "MAL", "MA3", "MAT",
    "JMZ", "JHM", "JMB", "WBA", "WAU", "W0L", "SAL", "LSG", "LGW", "LVS", "LJ1", "NM0", "VNK", "SJN", "TSM", "WF0",
    "KL1", "KLA", "LZW", "LB3", "LS5",
}
# Confusions fréquentes de l'OCR sur ces caractères
CONFUSIONS_VIN = {"W": "V", "V": "WY", "8": "B", "B": "8", "0": "D", "D": "0", "5": "S", "S": "5", "1": "L",
                  "2": "Z", "Z": "2", "6": "G", "G": "6", "M": "N", "N": "M"}


def corriger_code_constructeur(vin):
    """
    'WWWZZZ1KZ8W000123' -> 'WVWZZZ1KZ8W000123' : si les 3 premiers caractères ne forment pas un code
    constructeur connu mais qu'une seule confusion OCR (V/W, 8/B...) en donne un, on la corrige.
    Le reste du numéro n'est jamais modifié. Renvoie (vin, corrigé ?).
    """
    if len(vin) != 17 or vin[:3] in WMI_CONNUS:
        return vin, False
    for i in range(3):
        for remplacement in CONFUSIONS_VIN.get(vin[i], ""):
            debut = vin[:i] + remplacement + vin[i + 1:3]
            if debut in WMI_CONNUS:
                return debut + vin[3:], True
    return vin, False


def valider_energie(texte):
    tn = normaliser(texte)
    if len(tn) <= 3:
        tn = tn.replace("0", "O")  # 'G0' -> 'GO'
    for nom, ecritures in ENERGIES.items():
        for e in ecritures:
            en = normaliser(e)
            if tn == en or (len(en) >= 4 and f" {en} " in f" {tn} "):
                return nom
    if re.fullmatch(r"G[O0]S?", tn):  # 'GO' souvent lu 'GOS' ou 'G0'
        return "GASOIL"
    return None


def _valeur_courte(texte):
    """
    Valeur courte (type, genre, carrosserie) : soit en lettres latines/chiffres ('208', 'VP', 'BERLINE'),
    soit en arabe ('س.خ'). Un mélange des deux ou des symboles bizarres ('Bɛ#5Jxbآراز') = lecture ratée : refusé.
    """
    t = " ".join(nettoyer_valeur(texte).split())
    if not 1 <= len(t) <= 25:
        return None
    latin = re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 .\-/]*", t)
    arabe = re.fullmatch(r"[؀-ۿ][؀-ۿ0-9 .\-/]*", t)
    if arabe and normaliser(t).startswith("ال"):
        return None  # 'الر', 'المرار' : morceau d'un libellé arabe (النوع, الطراز...), pas une valeur
    return t.upper() if latin else (t if arabe else None)


def _valeur_genre(texte):
    """Genre : refuse une marque lue dans la case voisine ('صكوا' = 'صكودا')."""
    valeur = _valeur_courte(texte)
    return valeur if valeur and not marque_connue(valeur) else None


def _valeur_carrosserie(texte):
    """Carrosserie : refuse un code d'énergie lu dans la case voisine ('E5S' = 'ESS')."""
    valeur = _valeur_courte(texte)
    if not valeur or marque_connue(valeur):
        return None
    if len(valeur) <= 4 and valider_energie(valeur.replace("5", "S").replace("0", "O")):
        return None
    return valeur


def _valeur_latine_courte(texte):
    """Type du véhicule : lettres latines et chiffres ('AU', '208', 'MCV206', '5J')."""
    valeur = _valeur_courte(texte)
    return valeur if valeur and not contient_arabe(valeur) and len(valeur.replace(" ", "")) >= 2 else None


# ---------------------------------------------------------------------------- extraction

def _immatriculation(elements):
    """La plaque est cherchée partout ; on préfère celle proche du libellé, et on évite le 'précédent numéro'."""
    candidats = {}
    for el in elements:
        trouve = valeur_validee(el, valider_immatriculation)
        if not trouve:
            continue
        valeur, conf = trouve
        score = conf
        if libelle_proche(elements, el, {"immatriculation"}):
            score += 0.5
        if libelle_proche(elements, el, {"ancienne_immatriculation"}, distance=2.5):
            score -= 1.0
        if valeur in candidats:  # la plaque apparaît 2 fois sur la carte : c'est un bon signe
            ancien_score, ancienne_conf = candidats[valeur]
            candidats[valeur] = (max(score, ancien_score) + 0.3, max(conf, ancienne_conf))
        else:
            candidats[valeur] = (score, conf)
    if not candidats:
        return champ()
    valeur, (score, conf) = max(candidats.items(), key=lambda kv: kv[1][0])
    if score < 0:
        return champ()
    return champ(valeur, conf, "format plaque")


def _libelle(elements, nom_champ):
    """Le libellé repéré pour ce champ (le plus « pur »), ou None."""
    libelles = [e for e in elements if e.get("libelle") == nom_champ]
    return max(libelles, key=lambda e: e.get("couverture", 0)) if libelles else None


def _est_un_libelle(texte):
    """Vrai si ce texte relu est un libellé imprimé de la carte grise (et pas une valeur)."""
    essai = {"texte": texte, "alternatives": [(texte, 1.0)]}
    reperer_libelles([essai], LIBELLES)
    return est_libelle_pur(essai)


def _avec_relecture(resultat, elements, relire, nom_champ, valider, marges=(0.5, 0.5)):
    """
    Case du tableau : on relit la case au-dessus de son libellé, agrandie, avec le lecteur latin le plus
    précis (PaddleOCR), et on garde la lecture qui respecte le format du champ si elle est plus sûre
    que la première (ex. '0061' -> '005', 'U' -> 'AU', '201&' -> '2018').
    marges : largeur ajoutée à gauche / à droite du libellé (en hauteurs de ligne) ; la case TYPE est large
    et sa valeur est cadrée à gauche alors que le libellé est centré.
    """
    libelles = [e for e in elements if e.get("libelle") == nom_champ]
    if not relire or not libelles:
        return resultat
    lib = min(libelles, key=lambda e: e["y1"])  # libellé sur 2 lignes : on part de la ligne du haut
    h = lib["h"]
    for lecture in relire(lib["x1"] - marges[0] * h, lib["y1"] - 3.5 * h, lib["x2"] + marges[1] * h,
                          lib["y1"] - 0.1 * h, "fr"):
        # un libellé voisin entré dans la zone relue ('MARQUE :' au-dessus de 'TYPE :') n'est jamais une valeur
        candidats = [(valider(t["texte"]), t["confiance"]) for t in lecture if not _est_un_libelle(t["texte"])]
        candidats = [c for c in candidats if c[0] and c[1] >= 0.3]  # lecture trop douteuse : on laisse vide
        # une relecture qui ne voit qu'un morceau ('06' au lieu de 'NCV2O6') ne remplace pas la valeur
        candidats = [c for c in candidats if len(c[0]) >= len(resultat["valeur"]) or resultat["confiance"] < 0.3]
        if candidats:
            valeur, conf = max(candidats, key=lambda c: c[1])
            if not resultat["valeur"] or conf > resultat["confiance"]:
                return champ(valeur, min(conf, 0.7), "relecture de la case")
    return resultat


def _numero_chassis(elements, relire=None):
    # 1) Un VIN complet de 17 caractères, n'importe où sur le document
    resultat = champ()
    for el in elements:
        trouve = valeur_validee(el, valider_vin)
        if trouve:
            resultat = champ(trouve[0], trouve[1], "format VIN")
            break
    # 2) Le texte au-dessus du libellé (souvent coupé en 2 lignes : 'WVWZZZ1KZ8' + 'W000123')
    for direction in ("dessus", "suite"):
        morceaux = elements_proches_libelle(elements, "num_chassis", direction) if not resultat["valeur"] else []
        if morceaux:
            texte = "".join(m["texte"] for m in morceaux)
            conf = min(m["confiance"] for m in morceaux)
            valeur = valider_vin(texte) or valider_numero_serie(texte)
            if valeur:
                resultat = champ(valeur, conf, "libellé")
                break
    # 3) Relecture de la case agrandie (petits caractères souvent mal lus : 'B' lu '8', 'V' lu 'W'...)
    lib = _libelle(elements, "num_chassis")
    if relire and lib:
        h = lib["h"]
        for lecture in relire(lib["x1"] - h, lib["y1"] - 5 * h, lib["x2"] + h, lib["y1"], "fr"):
            # morceaux de haut en bas ; un débris après un point ('WWWZZZAUZJ.I') est retiré
            morceaux = [re.sub(r"[.,:;]\s*\w{1,2}$", "", t["texte"])
                        for t in sorted(lecture, key=lambda t: (round(t["cy"] / h), t["x1"]))]
            vin = valider_vin("".join(morceaux))
            conf = min([t["confiance"] for t in lecture] or [0])
            if vin and (len(resultat["valeur"]) != 17 or conf > resultat["confiance"]):
                resultat = champ(vin, min(conf, 0.7), "relecture VIN")
                break
    # Code constructeur mal lu ('WWW' pour 'WVW', '98M' pour '9BM') : corrigé, mais toujours « à vérifier »
    vin, corrige = corriger_code_constructeur(resultat["valeur"])
    if corrige:
        resultat = champ(vin, min(resultat["confiance"], 0.55), resultat["methode"] + " + code constructeur")
    return resultat


def _marque(elements, relire=None):
    # 1) Marque connue près du libellé MARQUE
    trouve = chercher_pres_libelle(elements, "marque", lambda t: marque_connue(t, True), TABLEAU)
    if trouve:
        return champ(trouve["valeur"], trouve["confiance"], "libellé + liste des marques")
    # 1 bis) Marque écrite en arabe ('فولكس فاكن', 'صكودا') : relecture de la case avec le lecteur arabe précis
    lib = _libelle(elements, "marque")
    zone = None
    if lib:  # la case au-dessus du libellé MARQUE
        h = lib["h"]
        zone = (lib["x1"] - 2 * h, lib["y1"] - 4 * h, lib["x2"] + 2 * h, lib["y1"])
    elif elements:  # libellé illisible : la case MARQUE est juste à gauche de la case TYPE
        type_lib = _libelle(elements, "type_vehicule")
        gauche, droite = min(e["x1"] for e in elements), max(e["x2"] for e in elements)
        if type_lib:
            h = type_lib["h"]
            zone = (gauche + 0.15 * (droite - gauche), type_lib["y1"] - 4 * h, type_lib["x1"] - 3 * h, type_lib["y1"])
    if relire and zone and zone[2] > zone[0]:
        for lecture in relire(*zone, "ar"):
            morceaux = [t["texte"] for t in sorted(lecture, key=lambda t: -t["x2"])]  # ordre de lecture arabe
            for texte in [" ".join(morceaux)] + morceaux:
                marque = marque_connue(texte, seuil=0.75)
                if marque:
                    return champ(marque, 0.55, "relecture + liste des marques")
    # 2) Marque connue n'importe où (marques de 4 lettres ou plus)
    meilleure = None
    for el in elements:
        if est_libelle_pur(el):
            continue
        trouve = valeur_validee(el, marque_connue)
        if trouve and (meilleure is None or trouve[1] > meilleure[1]):
            meilleure = trouve
    if meilleure:
        return champ(meilleure[0], meilleure[1], "liste des marques")
    # 3) Marque absente de la liste, écrite en lettres latines près du libellé, et lue assez nettement
    trouve = chercher_pres_libelle(elements, "marque", _marque_latine, TABLEAU)
    if trouve and trouve["confiance"] >= 0.3:
        return champ(trouve["valeur"], min(trouve["confiance"], 0.5), "libellé")
    return champ()


def _marque_latine(texte):
    t = " ".join(nettoyer_valeur(texte).split())
    return t.upper() if re.fullmatch(r"[A-Za-z][A-Za-z\- ]{1,24}", t) else None


def _nom(elements):
    trouve = chercher_pres_libelle(elements, "nom", valider_nom_latin, [("dessus", 0), ("suite", 0.3), ("droite", 0.5), ("dessous", 1.5)])
    if trouve:
        return champ(trouve["valeur"], trouve["confiance"], "libellé")
    # Sinon : texte en majuscules latines dans la partie haute gauche de la carte (au-dessus du tableau)
    if not elements:
        return champ()
    haut_doc, bas_doc = min(e["y1"] for e in elements), max(e["y2"] for e in elements)
    gauche, droite = min(e["x1"] for e in elements), max(e["x2"] for e in elements)
    zone = [e for e in elements if not e.get("libelle") and e["cy"] < haut_doc + 0.55 * (bas_doc - haut_doc)
            and e["x1"] < gauche + 0.5 * (droite - gauche)]
    lignes = []
    for el in sorted(zone, key=lambda e: e["cy"]):
        trouve = valeur_validee(el, valider_nom_latin)
        mots = trouve[0].split() if trouve else []
        if trouve and trouve[1] >= 0.3 and not marque_connue(trouve[0]) and not valider_energie(trouve[0]) \
                and all(len(m) >= 3 and m not in MOTS_NON_NOMS for m in mots):
            lignes.append((el, trouve))
    complets = [l for l in lignes if len(l[1][0].split()) >= 2]
    if complets:  # 'HADDAD AMINA'
        el, (valeur, conf) = max(complets, key=lambda l: l[1][1])
        return champ(valeur, min(conf, 0.5), "forme du texte")
    lignes = [l for l in lignes if l[1][1] >= 0.6]  # pour réunir 2 lignes, il faut qu'elles soient bien lues
    for i, (el, (valeur, conf)) in enumerate(lignes):  # nom sur 2 lignes : 'SAADI' puis 'YACINE'
        if i + 1 < len(lignes):
            suivant, (valeur2, conf2) = lignes[i + 1]
            if 0 < suivant["cy"] - el["cy"] <= 2.5 * max(el["h"], suivant["h"]):
                return champ(f"{valeur} {valeur2}", min(conf, conf2, 0.5), "forme du texte (2 lignes)")
    return champ()


LIBELLES_ARABES_PROPRIETAIRE = {"profession": "المهنة", "adresse": "العنوان", "ville": "البلدية",
                                "nom_arabe": "السيد"}
# Tous les libellés arabes du bloc propriétaire (une ligne qui en contient un n'est pas une valeur)
MOTS_LIBELLES_ARABES = ["المهنة", "العنوان", "البلدية", "السيد", "الاسم", "اللقب", "المولود", "بتاريخ"]


FACTEURS_BLOC_ARABE = (2.0,)


def _bloc_arabe(elements, relire):
    """
    Profession, adresse et commune sont écrites en arabe dans la moitié droite de la carte, chacune après
    son libellé arabe (المهنة, العنوان, البلدية). EasyOCR lit mal ce bloc : on le relit en entier avec le
    lecteur arabe précis, on regroupe les textes par ligne, puis on prend ce qui suit chaque libellé.
    Si un libellé est seul sur sa ligne, la valeur est sur la ligne juste au-dessus (ex. 'عين بنيان' / 'البلدية').
    """
    if not relire or not elements:
        return {}
    gauche, droite = min(e["x1"] for e in elements), max(e["x2"] for e in elements)
    haut_doc, bas_doc = min(e["y1"] for e in elements), max(e["y2"] for e in elements)
    hauteur = bas_doc - haut_doc
    # Haut du bloc : la ligne de la date de la carte (première date du haut du document)
    dates = [e for e in elements if e["cy"] < haut_doc + 0.4 * hauteur and valeur_validee(e, valider_date)]
    haut = min(dates, key=lambda e: e["cy"])["y2"] if dates else haut_doc + 0.15 * hauteur
    # Bas du bloc : le tableau du véhicule (libellés GENRE, MARQUE...) ou, à défaut, le libellé COMMUNE
    tableau = [e["y1"] for e in elements if e.get("libelle") in ("genre", "marque", "type_vehicule", "num_chassis")
               and e["cy"] > haut]
    commune = _libelle(elements, "commune")
    if commune and not contient_arabe(commune["texte"]):
        bas = commune["y2"] + 1.5 * commune["h"]
    elif tableau:
        bas = min(tableau) - 0.5 * (bas_doc - haut_doc) / 20
    else:
        bas = haut + 0.45 * hauteur
    if bas <= haut:
        return {}

    meilleur = {}
    # grande zone : un seul agrandissement (x2) suffit et évite une image géante, très lente à lire
    for lecture in relire(gauche + 0.4 * (droite - gauche), haut, droite, bas, "ar", facteurs=FACTEURS_BLOC_ARABE):
        textes = [t for t in lecture if contient_arabe(t["texte"]) or re.search(r"\d", t["texte"])]
        if not textes:
            continue
        h_ref = sorted(t["h"] for t in textes)[len(textes) // 2]
        lignes = []  # regroupement par ligne (même hauteur)
        for t in sorted(textes, key=lambda t: t["cy"]):
            if lignes and abs(t["cy"] - lignes[-1][0]["cy"]) <= 0.6 * h_ref:
                lignes[-1].append(t)
            else:
                lignes.append([t])
        lignes = [sorted(l, key=lambda t: -t["x2"]) for l in lignes]  # lecture arabe : de droite à gauche

        def est_ligne_de_libelle(ligne):
            mots_ligne = [normaliser(m) for t in ligne for m in t["texte"].split()]
            return any(_ressemblance(m, normaliser(l)) >= 0.8 for m in mots_ligne for l in MOTS_LIBELLES_ARABES)

        trouve, utilisees = {}, set()
        for i, ligne in enumerate(lignes):
            mots = " ".join(t["texte"] for t in ligne).split()
            for champ_nom, libelle in LIBELLES_ARABES_PROPRIETAIRE.items():
                cle = normaliser(libelle)
                position = next((k for k, m in enumerate(mots) if _ressemblance(normaliser(m), cle) >= 0.8), None)
                if position is None or champ_nom in trouve:
                    continue
                reste = [m for k, m in enumerate(mots) if k != position]
                conf = sum(t["confiance"] for t in ligne) / len(ligne)
                if not reste:
                    # Libellé seul sur sa ligne : la valeur est sur la ligne voisine la plus proche
                    # (au-dessus ou en dessous selon le modèle de carte), si ce n'est pas une ligne de libellé
                    voisines = [j for j in (i - 1, i + 1) if 0 <= j < len(lignes) and j not in utilisees
                                and not est_ligne_de_libelle(lignes[j])]
                    if voisines:
                        j = min(voisines, key=lambda j: abs(lignes[j][0]["cy"] - ligne[0]["cy"]))
                        reste = " ".join(t["texte"] for t in lignes[j]).split()
                        conf = sum(t["confiance"] for t in lignes[j]) / len(lignes[j])
                        utilisees.add(j)
                if reste:
                    trouve[champ_nom] = (" ".join(reste), conf)
                    utilisees.add(i)
        if len(trouve) > len(meilleur):
            meilleur = trouve

    resultat = {}
    for champ_nom, (valeur, conf) in meilleur.items():
        if champ_nom == "ville":
            valeur = corriger_lieu(valeur)
            if lieu_reconnu(valeur):
                resultat[champ_nom] = champ(valeur, 0.9, "liste officielle des communes", verifie=True)
                continue
        resultat[champ_nom] = champ(valeur, conf, "relecture arabe")
    return resultat


def _date_carte_grise(elements, immatriculation):
    """
    Date de la carte grise. Quand les deux lecteurs hésitent sur un chiffre de l'année
    ('2018/02/05' ou '2019/02/05'), on départage avec l'année inscrite dans la plaque
    ('001234 119 16' : 1 = catégorie, 19 = 2019), seulement si l'une des lectures lui correspond.
    """
    resultat = _depuis_libelle(elements, "date_carte_grise", valider_date, [("dessus", 0), ("suite", 0.3), ("dessous", 1.5)])
    if not resultat["valeur"] or not immatriculation:
        return resultat
    annee_plaque = "20" + immatriculation.split()[1][1:]
    if resultat["valeur"].startswith(annee_plaque):
        return resultat
    fin = resultat["valeur"][4:]  # '-MM-JJ'
    for el in elements:
        for texte, conf in el["alternatives"]:
            for d in trouver_dates(texte):
                if d == annee_plaque + fin and any(resultat["valeur"] in trouver_dates(t) for t, _ in el["alternatives"]):
                    return champ(d, min(conf, resultat["confiance"]), "libellé + année de la plaque")
    return resultat


def _ancienne_immatriculation(elements, immatriculation):
    resultat = _depuis_libelle(elements, "ancienne_immatriculation", valider_ancienne_immatriculation, TABLEAU)
    if resultat["valeur"] or not immatriculation:
        return resultat
    # Sinon : un autre numéro de même forme sur la même ligne que la plaque (ex : '023822.00.48')
    plaques = [e for e in elements if valeur_validee(e, valider_immatriculation)
               and valeur_validee(e, valider_immatriculation)[0] == immatriculation]
    for plaque in plaques:
        for el in elements:
            if el is plaque or abs(el["cy"] - plaque["cy"]) > 0.8 * max(el["h"], plaque["h"]) or el["x1"] < plaque["x2"]:
                continue
            for texte, conf in el["alternatives"]:
                t = vers_chiffres(texte).replace(",", ".")
                m = re.search(r"(?<!\d)(\d{5,6})\s*[.\-/ ]\s*(\d{2,3})\s*[.\-/ ]\s*(\d{2})(?!\d)", t)
                if m and " ".join(m.groups()) != immatriculation:
                    return champ(" ".join(m.groups()), min(conf, 0.5), "même ligne que la plaque")
    return resultat


def _sans_petits_textes(elements, nom_champ, rapport=0.6):
    """
    Textes au moins aussi hauts que 60 % du libellé : un chiffre minuscule (tache, morceau d'un mot arabe,
    ex. '5' de 14 px à côté d'un libellé de 24 px) n'est pas la valeur imprimée dans la case.
    """
    hauteurs = [e["h"] for e in elements if e.get("libelle") == nom_champ]
    if not hauteurs:
        return elements
    seuil = rapport * min(hauteurs)
    return [e for e in elements if e.get("libelle") or e["h"] >= seuil]


def _depuis_libelle(elements, nom_champ, valider, directions, plafond=1.0, meme_ecriture=False, confiance_min=0.15):
    trouve = chercher_pres_libelle(elements, nom_champ, valider, directions, meme_ecriture)
    if not trouve or trouve["confiance"] < confiance_min:
        return champ()  # lecture trop incertaine : mieux vaut un champ vide qu'une valeur fausse
    return champ(trouve["valeur"], min(trouve["confiance"], plafond), trouve["methode"])


def _texte_sur_ligne(elements, nom_champ, valider, corriger=None):
    """
    Adresse, profession, commune : la valeur suit le libellé sur la même ligne et peut être
    découpée en plusieurs morceaux par l'OCR ('حي المرجة' + 'رقم 02') : on les réunit.
    """
    trouve = chercher_pres_libelle(elements, nom_champ, valider, LIGNE, meme_ecriture=True)
    if not trouve or trouve["confiance"] < 0.15:
        return champ()
    libelles = [e for e in elements if e.get("libelle") == nom_champ]
    morceaux = elements_sur_ligne_apres(elements, libelles, valider, trouve["valeur"])
    valeur = " ".join(m[0] for m in morceaux) if morceaux else trouve["valeur"]
    if corriger:
        valeur = corriger(valeur)
    conf = min([m[1] for m in morceaux] or [trouve["confiance"]])
    return champ(valeur, conf, "libellé")


def _energie(elements):
    resultat = _depuis_libelle(elements, "energie", valider_energie, TABLEAU)
    if resultat["valeur"]:
        return resultat
    # Mots complets (ESSENCE, GASOIL, DIESEL...) n'importe où
    for el in elements:
        if est_libelle_pur(el):
            continue
        for texte, conf in el["alternatives"]:
            if len(normaliser(texte)) >= 4:
                valeur = valider_energie(texte)
                if valeur:
                    return champ(valeur, conf, "mot-clé")
    # Codes courts écrits seuls dans leur case ('GO', 'G0', 'ESS'), même si le libellé ÉNERGIE est illisible
    for el in elements:
        if est_libelle_pur(el) or contient_arabe(el["texte"]):
            continue
        texte = re.sub(r"[^A-Za-z0-9]", "", el["texte"]).upper().replace("0", "O")
        if texte in ("GO", "ESS", "GPL", "GOS"):
            return champ(valider_energie(texte) or "GASOIL", min(el["confiance"], 0.55), "code énergie")
    return champ()


def _date_mec(elements):
    """
    Date de mise en circulation (MEC) : date complète 'JJ/MM/AAAA' si le document la donne,
    sinon seulement l'année 'AAAA' (le jour et le mois ne sont pas inventés).
    """
    complete = _depuis_libelle(elements, "annee_mise_circulation", valider_date, TABLEAU)
    if complete["valeur"]:
        a, m, j = complete["valeur"].split("-")
        complete["valeur"] = f"{j}/{m}/{a}"
        return complete
    resultat = _depuis_libelle(elements, "annee_mise_circulation", valider_annee, TABLEAU)
    if resultat["valeur"]:
        return resultat
    # Une année seule sur le document (ex : '2018'), si elle est unique
    annees = {}
    for el in elements:
        if est_libelle_pur(el):
            continue
        trouve = valeur_validee(el, valider_annee)
        if trouve:
            annees[trouve[0]] = max(annees.get(trouve[0], 0), trouve[1])
    if len(annees) == 1:
        valeur, conf = next(iter(annees.items()))
        return champ(valeur, min(conf, 0.5), "année seule")
    return champ()


def extraire_carte_grise(elements, relire=None):
    """relire(x1, y1, x2, y2, langue) : relecture ciblée d'une zone (fournie par ocr.analyser_image)."""
    reperer_libelles(elements, LIBELLES)
    texte = lambda t: valider_texte(t)
    immatriculation = _immatriculation(elements)
    bloc_arabe = _bloc_arabe(elements, relire)  # profession / adresse / commune écrites en arabe

    def proprietaire(nom_champ, secours):
        """
        Valeur du bloc arabe relu (cas des cartes grises papier : valeurs écrites en arabe),
        sinon celle trouvée après le libellé français (ex. 'PROFESSION  INGENIEUR').
        (Le libellé français seul peut attraper un tampon, ex. « D'AOKAS ».)
        """
        return bloc_arabe.get(nom_champ) or secours()

    def case(nom_champ, valider, resultat, marges=(0.5, 0.5)):
        return _avec_relecture(resultat, elements, relire, nom_champ, valider, marges)

    puissance = valider_entier(1, 80, case_3_chiffres=True)
    places = valider_entier(1, 99, case_3_chiffres=True)
    poids = valider_entier(0, 99999, 6)

    champs = {
        # --- Assuré (propriétaire)
        "nom": _nom(elements),
        "profession": proprietaire("profession", lambda: _texte_sur_ligne(elements, "profession", texte)),
        "adresse": proprietaire("adresse", lambda: _texte_sur_ligne(elements, "adresse", lambda t: valider_texte(t, 150))),
        "ville": proprietaire("ville", lambda: _texte_sur_ligne(elements, "commune", texte, corriger=corriger_lieu)),
        # --- Véhicule
        "immatriculation": immatriculation,
        "ancienne_immatriculation": case("ancienne_immatriculation", valider_ancienne_immatriculation,
                                         _ancienne_immatriculation(elements, immatriculation["valeur"])),
        "marque": _marque(elements, relire),
        "type_vehicule": case("type_vehicule", _valeur_latine_courte, _depuis_libelle(
            elements, "type_vehicule", _valeur_latine_courte, TABLEAU, confiance_min=0.25), marges=(4, 2)),
        "genre": _depuis_libelle(elements, "genre", _valeur_genre, TABLEAU, confiance_min=0.25),
        "carrosserie": _depuis_libelle(elements, "carrosserie", _valeur_carrosserie, TABLEAU, confiance_min=0.25),
        "energie": _energie(elements),
        # puissance fiscale : de 1 à 80 CV (une valeur comme 676 est forcément une erreur de lecture)
        "puissance": case("puissance", puissance, _depuis_libelle(elements, "puissance", puissance, TABLEAU)),
        "nombre_places": case("nombre_places", places, _depuis_libelle(elements, "nombre_places", places, TABLEAU)),
        "poids_total": case("poids_total", poids, _depuis_libelle(
            _sans_petits_textes(elements, "poids_total"), "poids_total", poids, TABLEAU, confiance_min=0.3)),
        "charge_utile": case("charge_utile", poids, _depuis_libelle(
            _sans_petits_textes(elements, "charge_utile"), "charge_utile", poids, TABLEAU, confiance_min=0.3)),
        "num_chassis": _numero_chassis(elements, relire),
        "num_moteur": _depuis_libelle(elements, "num_moteur", valider_numero_serie, TABLEAU + [("suite", 0.2)]),
        "cylindree": _depuis_libelle(elements, "cylindree", valider_entier(50, 20000, 5), TABLEAU + [("suite", 0.2)]),
        "date_mec": case("annee_mise_circulation", valider_annee, _date_mec(elements)),
        "date_carte_grise": _date_carte_grise(elements, immatriculation["valeur"]),
    }
    # (Les valeurs écrites en arabe sont converties en caractères latins après l'extraction, comme pour le
    #  permis ; il n'y a plus de champ « en arabe » dans le formulaire.)
    return champs
