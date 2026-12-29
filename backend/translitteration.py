"""
Conversion en lettres latines (français) des valeurs lues en arabe, APRÈS l'OCR et AVANT l'enregistrement :
toutes les données enregistrées et exportées en CSV sont ainsi en caractères latins.

Règles, de la plus sûre à la moins sûre :
  1. Lieux (communes, daïras, wilayas) : nom FRANÇAIS OFFICIEL tiré de la liste des communes
     ('الحمامات' -> 'HAMMAMET', 'بني مسوس' -> 'BENI MESSOUS'). Exact : aucune approximation.
  2. Professions courantes et codes de genre : équivalent français exact ('فلاح' -> 'AGRICULTEUR', 'س خ' -> 'VP').
  3. Mots qui structurent une adresse : forme française usuelle ('حي' -> 'CITE', 'رقم' -> 'N°').
  4. Tout le reste (noms de quartiers, de rues...) : translittération lettre à lettre selon l'usage
     algérien ('المرجة' -> 'EL MERDJA'). L'arabe s'écrivant sans voyelles, le résultat est approché :
     le champ est alors marqué « À vérifier » et le texte arabe d'origine reste affiché pour comparaison.
Les noms, prénoms, dates, numéros et codes (déjà en caractères latins) ne sont jamais modifiés.
"""
import re
import unicodedata
from difflib import SequenceMatcher

from lieux import _COMMUNES, corriger_lieu, lieu_reconnu
from outils_extraction import champ, contient_arabe, normaliser


def _sans_accents(texte):
    return "".join(c for c in unicodedata.normalize("NFKD", texte) if not unicodedata.combining(c))


# ---------------------------------------------------------------------------- 1. lieux officiels
LIEUX_FR = {}
for _c in _COMMUNES:
    for _ar, _fr in ((_c["commune"], _c["commune_fr"]), (_c["daira"], _c["daira_fr"]), (_c["wilaya"], _c["wilaya_fr"])):
        LIEUX_FR.setdefault(normaliser(_ar), _sans_accents(_fr).upper())

# Mots qui précèdent un lieu ('بلدية بومرداس' -> 'COMMUNE DE BOUMERDES')
PREFIXES_LIEU = {normaliser(k): v for k, v in {
    "بلدية": "COMMUNE DE", "دائرة": "DAIRA DE", "ولاية": "WILAYA DE", "مدينة": "VILLE DE",
}.items()}

# ---------------------------------------------------------------------------- 2. équivalents exacts
PROFESSIONS = {normaliser(k): v for k, v in {
    "فلاح": "AGRICULTEUR", "بدون وظيفة": "SANS PROFESSION", "بدون مهنة": "SANS PROFESSION",
    "بدون عمل": "SANS PROFESSION", "لا شيء": "SANS PROFESSION", "لاشيء": "SANS PROFESSION",
    "شيء": "SANS PROFESSION",  # 'لا شيء' dont l'OCR a perdu le 'لا'
    "موظف": "FONCTIONNAIRE", "موظفة": "FONCTIONNAIRE", "تاجر": "COMMERCANT", "تاجرة": "COMMERCANTE",
    "طالب": "ETUDIANT", "طالبة": "ETUDIANTE", "متقاعد": "RETRAITE", "متقاعدة": "RETRAITEE",
    "عامل": "OUVRIER", "عاملة": "OUVRIERE", "سائق": "CHAUFFEUR", "طبيب": "MEDECIN", "طبيبة": "MEDECIN",
    "ممارس أخصائي": "PRATICIEN SPECIALISTE", "ممارسة أخصائية": "PRATICIENNE SPECIALISTE",
    "أستاذ": "ENSEIGNANT", "أستاذة": "ENSEIGNANTE", "معلم": "ENSEIGNANT", "معلمة": "ENSEIGNANTE",
    "مهندس": "INGENIEUR", "مهندسة": "INGENIEUR", "محامي": "AVOCAT", "محامية": "AVOCATE",
    "ماكثة بالبيت": "FEMME AU FOYER", "ماكثة في البيت": "FEMME AU FOYER", "بطال": "CHOMEUR",
    "حرفي": "ARTISAN", "مقاول": "ENTREPRENEUR", "إطار": "CADRE", "عسكري": "MILITAIRE", "شرطي": "POLICIER",
    "ممرض": "INFIRMIER", "ممرضة": "INFIRMIERE", "صيدلي": "PHARMACIEN", "صيدلية": "PHARMACIENNE",
    "تقني": "TECHNICIEN", "محاسب": "COMPTABLE", "ميكانيكي": "MECANICIEN", "مسير": "GERANT",
}.items()}

# Genre du véhicule écrit en abréviation arabe sur la carte grise
GENRES = {normaliser(k): v for k, v in {
    "س خ": "VP", "س.خ": "VP", "سخ": "VP", "سيارة خاصة": "VP", "حافلة": "BUS", "شاحنة": "CAMION",
    "شاحنة صغيرة": "CAMIONNETTE", "دراجة نارية": "MOTO", "جرار": "TRACTEUR", "مقطورة": "REMORQUE",
}.items()}

# ---------------------------------------------------------------------------- 3. mots d'adresse
MOTS_ADRESSE = {normaliser(k): v for k, v in {
    "حي": "CITE", "شارع": "RUE", "نهج": "RUE", "طريق": "ROUTE", "رقم": "N°", "عمارة": "BT", "مسكن": "LOGTS",
    "مساكن": "LOGTS", "قطعة": "LOT", "تجزئة": "LOTISSEMENT", "ساحة": "PLACE", "الطابق": "ETAGE",
    "مدخل": "ENTREE", "شقة": "APPT", "دوار": "DOUAR", "قرية": "VILLAGE", "بلدية": "COMMUNE DE",
    "دائرة": "DAIRA DE", "ولاية": "WILAYA DE",
}.items()}

# ---------------------------------------------------------------------------- 4. lettre à lettre
LETTRES = {
    "ا": "A", "ب": "B", "ت": "T", "ث": "T", "ج": "DJ", "ح": "H", "خ": "KH", "د": "D", "ذ": "D", "ر": "R",
    "ز": "Z", "س": "S", "ش": "CH", "ص": "S", "ض": "D", "ط": "T", "ظ": "DH", "ع": "A", "غ": "GH", "ف": "F",
    "ق": "K", "ك": "K", "ل": "L", "م": "M", "ن": "N", "ه": "H", "و": "OU", "ي": "I", "ء": "", "ئ": "I",
    "ؤ": "OU", "پ": "P", "ڤ": "V", "گ": "G",
}
VOYELLES = {"ا", "و", "ي", "ع"}


def translitterer_mot(mot):
    """'المرجة' -> 'EL MERDJA', 'فلاح' -> 'FELAH', 'بنيان' -> 'BENIAN' (usage algérien)."""
    m = normaliser(mot)  # sans diacritiques, alef unifié, ة -> ه, ى -> ي
    if not m or not contient_arabe(m):
        return mot
    article = ""
    if m.startswith("ال") and len(m) > 3:
        article, m = "EL ", m[2:]
    if m.endswith("ه"):
        m = m[:-1] + "ا"  # ة finale -> A
    lettres = list(m)
    sortie = []
    for i, l in enumerate(lettres):
        if l == "و" and i == 0:
            sortie.append("OU")
        elif l == "ي" and i == 0:
            sortie.append("Y")
        else:
            sortie.append(LETTRES.get(l, l))
        # deux consonnes au début du mot : on intercale un « e » ('مرجة' -> 'MERDJA', 'فلاح' -> 'FELAH')
        if i == 0 and len(lettres) > 2 and l not in VOYELLES and lettres[1] not in VOYELLES:
            sortie.append("E")
    texte = "".join(sortie)
    texte = re.sub(r"A{2,}", "A", texte)
    texte = re.sub(r"I{2,}", "I", texte)
    texte = re.sub(r"(OU){2,}", "OU", texte)
    return article + texte


def _mots_avec_lieux(texte, prefixes):
    """Remplace d'abord les noms de lieux (jusqu'à 3 mots), puis les mots connus, puis le lettre à lettre."""
    mots = texte.split()
    # Lettre arabe isolée au début : reste d'un mot mal lu ('ي المرجة' pour 'حي المرجة')
    while mots and contient_arabe(mots[0]) and len(normaliser(mots[0])) == 1:
        mots = mots[1:]
    sortie, i, exact = [], 0, True
    while i < len(mots):
        cle_mot = normaliser(mots[i])
        if cle_mot not in prefixes and cle_mot.startswith("ال") and cle_mot[2:] in prefixes:
            cle_mot = cle_mot[2:]  # 'الحي' -> 'حي'
        if not contient_arabe(mots[i]):
            sortie.append(mots[i].upper())
            i += 1
            continue
        trouve = None
        for taille in (3, 2, 1):
            fenetre = normaliser(" ".join(mots[i:i + taille]))
            if i + taille <= len(mots) and fenetre in LIEUX_FR:
                trouve = (LIEUX_FR[fenetre], taille)
                break
        if trouve:
            sortie.append(trouve[0])
            i += trouve[1]
        elif cle_mot in prefixes:
            sortie.append(prefixes[cle_mot])
            i += 1
        else:
            sortie.append(translitterer_mot(mots[i]))
            exact = False
            i += 1
    return " ".join(sortie), exact


def lieu_en_francais(texte):
    """Lieu (commune / daïra / wilaya). Renvoie (texte latin, exact ?)."""
    texte = corriger_lieu(texte)
    parties, exact = [], True
    for morceau in [m.strip() for m in texte.split("-") if m.strip()]:
        latin, ok = _mots_avec_lieux(morceau, PREFIXES_LIEU)
        parties.append(latin)
        exact = exact and ok
    return " - ".join(parties), exact and lieu_reconnu(texte)


def adresse_en_francais(texte):
    """Adresse : lieux officiels + mots d'adresse + lettre à lettre. Renvoie (texte latin, exact ?)."""
    latin, exact = _mots_avec_lieux(texte, MOTS_ADRESSE)
    return re.sub(r"\s+", " ", latin).strip(), exact


def _equivalent(texte, table, seuil=0.8):
    """Équivalent exact d'un dictionnaire, en tolérant une petite faute de lecture ('فلااح' -> 'فلاح')."""
    cle = normaliser(texte)
    if cle in table:
        return table[cle]
    meilleur = max(table, key=lambda k: SequenceMatcher(None, cle, k).ratio())
    return table[meilleur] if SequenceMatcher(None, cle, meilleur).ratio() >= seuil else None


def en_latin(texte, nature="texte"):
    """Toute valeur arabe -> caractères latins. Renvoie (texte latin, exact ?)."""
    if not texte or not contient_arabe(texte):
        return texte, True
    if nature == "lieu":
        return lieu_en_francais(texte)
    if nature == "profession":
        equivalent = _equivalent(texte, PROFESSIONS)
        return (equivalent, True) if equivalent else adresse_en_francais(texte)
    if nature == "genre":
        equivalent = _equivalent(texte, GENRES, 0.9)
        return (equivalent, True) if equivalent else adresse_en_francais(texte)
    return adresse_en_francais(texte)


# Champs volontairement gardés en arabe (colonnes RAISOCAR / ADRASSAR de la table ASSURÉ)
CHAMPS_EN_ARABE = {"nom_arabe", "adresse_arabe"}

# Nature de chaque champ (pour choisir la bonne règle)
NATURES = {
    "permis": {"lieu_naissance": "lieu", "lieu_delivrance": "lieu"},
    "carte_grise": {"ville": "lieu", "adresse": "adresse", "profession": "profession", "genre": "genre"},
}


def champs_en_francais(champs, type_document):
    """
    Après l'OCR : chaque champ lu en arabe est converti en caractères latins. Le texte arabe lu reste
    disponible (clé 'original') pour que l'utilisateur compare ; une conversion approchée est « à vérifier ».
    """
    natures = NATURES.get(type_document, {})
    for cle, valeur in champs.items():
        texte = valeur.get("valeur", "")
        if cle in CHAMPS_EN_ARABE or not contient_arabe(texte):
            continue
        latin, exact = en_latin(texte, natures.get(cle, "texte"))
        confiance = max(valeur.get("confiance", 0), 0.85) if exact else min(valeur.get("confiance", 0), 0.45)
        champs[cle] = {**champ(latin, confiance, valeur.get("methode", "") + (" + nom français officiel" if exact
                                                                              else " + translittération")),
                       "original": texte}
    return champs
