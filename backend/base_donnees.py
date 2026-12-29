"""
Tout ce qui concerne PostgreSQL : création de la base et des tables, vérification des saisies,
enregistrement, lecture, modification, suppression et export CSV.
"""
import csv
import io
import os
import re
from datetime import date, datetime

import psycopg2
import psycopg2.errors
from psycopg2.extras import RealDictCursor

from config import BDD
from outils_extraction import contient_arabe
from translitteration import en_latin

DOSSIER = os.path.dirname(os.path.abspath(__file__))


class ErreurDonnees(Exception):
    """Donnée invalide ou manquante dans le formulaire (message affiché à l'utilisateur)."""

    def __init__(self, message, champs_manquants=None):
        super().__init__(message)
        self.champs_manquants = champs_manquants or []


def connexion(nom_base=None):
    parametres = dict(BDD)
    if nom_base:
        parametres["dbname"] = nom_base
    conn = psycopg2.connect(**parametres)
    conn.set_client_encoding("UTF8")
    return conn


def initialiser():
    """Crée la base 'saa_ocr' si elle n'existe pas, puis les tables."""
    conn = connexion("postgres")
    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (BDD["dbname"],))
        if cur.fetchone() is None:
            cur.execute(f'CREATE DATABASE "{BDD["dbname"]}" ENCODING \'UTF8\' TEMPLATE template0')
            print(f"Base de données '{BDD['dbname']}' créée.")
    conn.close()

    with open(os.path.join(DOSSIER, "schema.sql"), encoding="utf-8") as f:
        schema = f.read()
    conn = connexion()
    with conn, conn.cursor() as cur:
        cur.execute(schema)
    conn.close()


# ---------------------------------------------------------------------------- champs du formulaire
# Tous les champs affichés dans le formulaire sont obligatoires (clé -> libellé affiché).
# Ils doivent correspondre à frontend/src/champs.js.

CHAMPS = {
    "carte_grise": {
        # Assuré
        "nom": "Nom", "num_piece_identite": "N° pièce identité", "adresse": "Adresse", "ville": "Ville",
        "wilaya": "Wilaya", "profession": "Profession", "activite": "Activité", "telephone": "Téléphone", "email": "E-mail",
        # Véhicule
        "genre": "Genre", "usage": "Usage", "zone": "Zone", "num_ordre": "N° d'ordre", "marque": "Marque",
        "type_vehicule": "Type", "immatriculation": "Immatriculation", "date_mec": "Date MEC",
        "dernier_controle": "Dernier contrôle", "energie": "Énergie", "turbo": "Turbo",
        "delegataire_credit": "Délégataire crédit", "num_chassis": "N° châssis", "num_moteur": "N° moteur",
        "carrosserie": "Carrosserie", "puissance": "Puissance", "charge_utile": "Tonnage / Charge utile",
        "cylindree": "Cylindrée", "nombre_places": "Nombre de places", "avec_remorque": "Avec remorque",
        "matieres_inflammables": "Matières inflammables",
        # Autres informations de la carte grise
        "ancienne_immatriculation": "Précédent numéro", "poids_total": "Poids total en charge",
        "date_carte_grise": "Date de la carte grise",
    },
    "permis": {
        "nom": "Nom", "prenom": "Prénom", "date_naissance": "Date de naissance", "lieu_naissance": "Lieu de naissance",
        "sexe": "Sexe", "categories": "Type de permis", "num_permis": "N° permis",
        "date_delivrance": "Date de délivrance", "date_expiration": "Date d'expiration",
        "lieu_delivrance": "Lieu de délivrance", "nin": "N° d'identification national (NIN)",
    },
}


def verifier_complet(type_document, donnees):
    """
    Refuse l'enregistrement si un champ obligatoire du formulaire est vide : champs d'origine (selon les
    réglages de l'administrateur : un champ retiré ou rendu facultatif n'est plus exigé) + champs ajoutés.
    """
    import champs_personnalises  # (import ici : champs_personnalises utilise aussi ce module)
    manquants = [(cle, libelle) for cle, libelle in champs_personnalises.obligatoires_d_origine(type_document).items()
                 if not str(donnees.get(cle) or "").strip()]
    manquants += champs_personnalises.manquants(donnees, type_document)
    if manquants:
        noms = ", ".join(libelle for _cle, libelle in manquants)
        raise ErreurDonnees(f"Champs incomplets ({len(manquants)}) : {noms}. Remplissez-les pour enregistrer.",
                            [cle for cle, _libelle in manquants])


def _texte_arabe(donnees, cle, longueur_max=500):
    """Nom / adresse écrits en arabe (RAISOCAR, ADRASSAR) : gardés tels quels, sans conversion."""
    valeur = str(donnees.get(cle) or "").strip()
    if len(valeur) > longueur_max:
        raise ErreurDonnees(f"« {cle} » est trop long ({longueur_max} caractères maximum).")
    return valeur or None


# ---------------------------------------------------------------------------- vérification des saisies

NATURES = {"lieu_naissance": "lieu", "lieu_delivrance": "lieu", "ville": "lieu", "profession": "profession",
           "genre": "genre"}


def en_caracteres_latins(cle, valeur):
    """Dernière sécurité avant la base : une valeur encore en arabe est convertie en caractères latins."""
    if isinstance(valeur, str) and contient_arabe(valeur):
        return en_latin(valeur, NATURES.get(cle, "adresse"))[0]
    return valeur


def _texte(donnees, cle, longueur_max=150):
    valeur = en_caracteres_latins(cle, str(donnees.get(cle) or "").strip())
    if len(valeur) > longueur_max:
        raise ErreurDonnees(f"« {cle} » est trop long ({longueur_max} caractères maximum).")
    return valeur or None


def _entier(donnees, cle, libelle):
    valeur = str(donnees.get(cle) or "").strip()
    if not valeur:
        return None
    if not re.fullmatch(r"\d{1,6}", valeur):
        raise ErreurDonnees(f"« {libelle} » doit être un nombre entier.")
    return int(valeur)


def _date(donnees, cle, libelle):
    valeur = str(donnees.get(cle) or "").strip()
    if not valeur:
        return None
    try:
        return date.fromisoformat(valeur)
    except ValueError:
        raise ErreurDonnees(f"« {libelle} » n'est pas une date valide.")


def _oui_non(donnees, cle):
    """'Oui' -> True, 'Non' -> False, vide -> NULL (non renseigné)."""
    valeur = str(donnees.get(cle) or "").strip().lower()
    return {"oui": True, "non": False}.get(valeur)


def _date_mec(donnees):
    """
    'Date MEC' accepte 'JJ/MM/AAAA', 'AAAA-MM-JJ' ou seulement l'année 'AAAA'.
    Renvoie (date complète ou None, année ou None) : on n'invente jamais le jour et le mois.
    """
    valeur = str(donnees.get("date_mec") or "").strip()
    if not valeur:
        return None, None
    if re.fullmatch(r"(19|20)\d\d", valeur):
        return None, int(valeur)
    m = re.fullmatch(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})", valeur)
    try:
        d = date(int(m.group(3)), int(m.group(2)), int(m.group(1))) if m else date.fromisoformat(valeur)
    except ValueError:
        raise ErreurDonnees("« Date MEC » doit être une date (JJ/MM/AAAA) ou une année (AAAA).")
    return d, d.year


def _valeurs_assure(d):
    email = _texte(d, "email")
    if email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ErreurDonnees("L'adresse e-mail n'est pas valide.")
    return {
        "nom": _texte(d, "nom"), "num_piece_identite": _texte(d, "num_piece_identite", 50),
        "adresse": _texte(d, "adresse", 500), "ville": _texte(d, "ville", 100), "wilaya": _texte(d, "wilaya", 60),
        "profession": _texte(d, "profession", 100), "activite": _texte(d, "activite", 100),
        "telephone": _texte(d, "telephone", 30), "email": email,
        "nom_arabe": _texte_arabe(d, "nom_arabe", 150), "adresse_arabe": _texte_arabe(d, "adresse_arabe"),
    }


def _valeurs_vehicule(d):
    date_mec, annee_mec = _date_mec(d)
    return {
        "genre": _texte(d, "genre", 30), "usage": _texte(d, "usage", 50), "zone": _texte(d, "zone", 30),
        "num_ordre": _entier(d, "num_ordre", "N° d'ordre"), "marque": _texte(d, "marque", 80),
        "type_vehicule": _texte(d, "type_vehicule", 80), "immatriculation": _texte(d, "immatriculation", 30),
        "date_mec": date_mec, "annee_mise_circulation": annee_mec,
        "dernier_controle": _date(d, "dernier_controle", "Dernier contrôle"), "energie": _texte(d, "energie", 30),
        "turbo": _oui_non(d, "turbo"), "delegataire_credit": _texte(d, "delegataire_credit", 100),
        "num_chassis": _texte(d, "num_chassis", 40), "num_moteur": _texte(d, "num_moteur", 40),
        "carrosserie": _texte(d, "carrosserie", 50), "puissance": _entier(d, "puissance", "Puissance"),
        "charge_utile": _entier(d, "charge_utile", "Tonnage / Charge utile"),
        "cylindree": _entier(d, "cylindree", "Cylindrée"),
        "nombre_places": _entier(d, "nombre_places", "Nombre de places"),
        "avec_remorque": _oui_non(d, "avec_remorque"),
        "matieres_inflammables": _oui_non(d, "matieres_inflammables"),
        "ancienne_immatriculation": _texte(d, "ancienne_immatriculation", 30),
        "poids_total": _entier(d, "poids_total", "Poids total"),
        "date_carte_grise": _date(d, "date_carte_grise", "Date de la carte grise"),
    }


def _valeurs_conducteur(d):
    sexe = (_texte(d, "sexe", 1) or "").upper() or None
    if sexe not in (None, "M", "F"):
        raise ErreurDonnees("Le sexe doit être M ou F.")
    nin = _texte(d, "nin", 20)
    if nin and not re.fullmatch(r"\d{18}", nin):
        raise ErreurDonnees("Le NIN doit contenir 18 chiffres.")
    return {
        "nom": _texte(d, "nom", 100), "prenom": _texte(d, "prenom", 100),
        "date_naissance": _date(d, "date_naissance", "Date de naissance"),
        "lieu_naissance": _texte(d, "lieu_naissance", 100), "sexe": sexe,
        "num_permis": _texte(d, "num_permis", 30), "categories": _texte(d, "categories", 50),
        "date_delivrance": _date(d, "date_delivrance", "Date de délivrance"),
        "date_expiration": _date(d, "date_expiration", "Date d'expiration"),
        "lieu_delivrance": _texte(d, "lieu_delivrance", 100), "nin": nin,
    }


def _inserer(cur, table, valeurs, cle_retour):
    colonnes = ", ".join(valeurs)
    cur.execute(f"INSERT INTO {table} ({colonnes}) VALUES ({', '.join(['%s'] * len(valeurs))}) RETURNING {cle_retour}",
                list(valeurs.values()))
    return cur.fetchone()[0]


def _seulement_envoyes(valeurs, d):
    """
    Modification d'un dossier : on ne met à jour que les colonnes dont le champ a été envoyé par le
    formulaire ; une information absente du formulaire (ex. ancien nom en arabe) n'est jamais effacée.
    """
    envoyes = set(d) | ({"annee_mise_circulation"} if "date_mec" in d else set())
    return {colonne: v for colonne, v in valeurs.items() if colonne in envoyes}


def _mettre_a_jour(cur, table, valeurs, cle, identifiant):
    if not valeurs:
        return 0
    affectations = ", ".join(f"{colonne} = %s" for colonne in valeurs)
    cur.execute(f"UPDATE {table} SET {affectations} WHERE {cle} = %s", list(valeurs.values()) + [identifiant])
    return cur.rowcount


# ---------------------------------------------------------------------------- enregistrement

def _associer_conducteur(cur, d, id_vehicule):
    """
    Conducteur (permis déjà enregistré) associé au véhicule : il remplit les colonnes conducteur de la table
    VÉHICULE (D Naissance, CODTYPPE, Num Permis, Date Permis, Lieu Permi). Facultatif.
    """
    if "id_conducteur" not in d:
        return
    cur.execute("UPDATE conducteur SET id_vehicule = NULL WHERE id_vehicule = %s", (id_vehicule,))
    id_conducteur = _entier(d, "id_conducteur", "Conducteur")
    if id_conducteur:
        cur.execute("UPDATE conducteur SET id_vehicule = %s WHERE id_conducteur = %s", (id_vehicule, id_conducteur))
        if cur.rowcount == 0:
            raise ErreurDonnees("Le conducteur choisi n'existe pas.")


def enregistrer_carte_grise(d, par=None):
    """
    Enregistre l'assuré, son véhicule et leurs champs personnalisés (une seule transaction).
    par : compte qui crée le dossier. Renvoie les identifiants.
    """
    import champs_personnalises
    verifier_complet("carte_grise", d)
    auteur = {"cree_par": par["id_utilisateur"]} if par else {}
    assure, vehicule = {**_valeurs_assure(d), **auteur}, {**_valeurs_vehicule(d), **auteur}
    conn = connexion()
    try:
        with conn, conn.cursor() as cur:
            code_assure = _inserer(cur, "assure", assure, "code_assure")
            id_vehicule = _inserer(cur, "vehicule", {"code_assure": code_assure, **vehicule}, "id_vehicule")
            champs_personnalises.enregistrer_valeurs(cur, d, {"assure": code_assure, "vehicule": id_vehicule})
            _associer_conducteur(cur, d, id_vehicule)
    except psycopg2.errors.UniqueViolation:
        raise ErreurDonnees(f"Un véhicule immatriculé « {vehicule['immatriculation']} » est déjà enregistré.")
    finally:
        conn.close()
    return {"code_assure": code_assure, "id_vehicule": id_vehicule}


def enregistrer_permis(d, par=None):
    import champs_personnalises
    verifier_complet("permis", d)
    conducteur = _valeurs_conducteur(d)
    if par:
        conducteur["cree_par"] = par["id_utilisateur"]
    conn = connexion()
    try:
        with conn, conn.cursor() as cur:
            id_conducteur = _inserer(cur, "conducteur", conducteur, "id_conducteur")
            champs_personnalises.enregistrer_valeurs(cur, d, {"conducteur": id_conducteur})
    except psycopg2.errors.UniqueViolation:
        raise ErreurDonnees(f"Un permis numéro « {conducteur['num_permis']} » est déjà enregistré.")
    finally:
        conn.close()
    return {"id_conducteur": id_conducteur}


class ConflitModification(Exception):
    """Le dossier a été modifié par quelqu'un d'autre depuis son ouverture."""


def _version(ligne):
    """Repère de version d'un dossier : date de dernière modification (ou de création)."""
    moment = ligne.get("date_modification") or ligne.get("date_creation")
    return moment.isoformat() if moment else ""


def modifier(type_document, identifiant, d, par=None, version=None):
    """
    Met à jour un dossier après vérification. Renvoie False s'il n'existe pas.
    version : repère reçu à l'ouverture ; si le dossier a changé entre-temps, la modification est refusée
    (on n'écrase jamais sans le savoir les corrections d'un collègue).
    """
    import champs_personnalises
    verifier_complet(type_document, d)
    auteur = {"modifie_par": par["id_utilisateur"] if par else None, "date_modification": datetime.now()}
    conn = connexion()
    try:
        with conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
            if type_document == "carte_grise":
                cur.execute("SELECT code_assure, date_modification, date_creation FROM vehicule "
                            "WHERE id_vehicule = %s FOR UPDATE", (identifiant,))
                ligne = cur.fetchone()
                if ligne is None:
                    return False
                if version and version != _version(ligne):
                    raise ConflitModification()
                _mettre_a_jour(cur, "vehicule", {**_seulement_envoyes(_valeurs_vehicule(d), d), **auteur},
                               "id_vehicule", identifiant)
                if ligne["code_assure"]:
                    _mettre_a_jour(cur, "assure", {**_seulement_envoyes(_valeurs_assure(d), d), **auteur},
                                   "code_assure", ligne["code_assure"])
                champs_personnalises.enregistrer_valeurs(cur, d, {"assure": ligne["code_assure"],
                                                                  "vehicule": identifiant})
                _associer_conducteur(cur, d, identifiant)
            else:
                cur.execute("SELECT date_modification, date_creation FROM conducteur "
                            "WHERE id_conducteur = %s FOR UPDATE", (identifiant,))
                ligne = cur.fetchone()
                if ligne is None:
                    return False
                if version and version != _version(ligne):
                    raise ConflitModification()
                _mettre_a_jour(cur, "conducteur", {**_seulement_envoyes(_valeurs_conducteur(d), d), **auteur},
                               "id_conducteur", identifiant)
                champs_personnalises.enregistrer_valeurs(cur, d, {"conducteur": identifiant})
    except psycopg2.errors.UniqueViolation:
        objet = "véhicule (immatriculation)" if type_document == "carte_grise" else "permis (numéro)"
        raise ErreurDonnees(f"Ce {objet} existe déjà dans un autre enregistrement.")
    finally:
        conn.close()
    return True


# ---------------------------------------------------------------------------- lecture

def _pour_formulaire(valeur):
    """Valeur de la base -> texte du formulaire (dates AAAA-MM-JJ, booléens Oui/Non)."""
    if valeur is None:
        return ""
    if isinstance(valeur, bool):
        return "Oui" if valeur else "Non"
    if isinstance(valeur, (date, datetime)):
        return valeur.isoformat()
    return str(valeur)


def lire(type_document, identifiant):
    """Un enregistrement complet, avec les noms de champs du formulaire."""
    if type_document == "carte_grise":
        requete = """SELECT a.*, v.* FROM vehicule v LEFT JOIN assure a ON a.code_assure = v.code_assure
                     WHERE v.id_vehicule = %s"""
    else:
        requete = "SELECT * FROM conducteur WHERE id_conducteur = %s"
    conn = connexion()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(requete, (identifiant,))
            ligne = cur.fetchone()
    finally:
        conn.close()
    if ligne is None:
        return None
    import champs_personnalises
    donnees = {cle: _pour_formulaire(ligne.get(cle)) for cle in CHAMPS[type_document]}
    if type_document == "carte_grise":
        # Date MEC : date complète si connue, sinon l'année seule
        donnees["date_mec"] = (ligne["date_mec"].strftime("%d/%m/%Y") if ligne.get("date_mec")
                               else _pour_formulaire(ligne.get("annee_mise_circulation")))
        donnees["code"] = _pour_formulaire(ligne.get("code_assure"))
        donnees["nom_arabe"] = ligne.get("nom_arabe") or ""
        donnees["adresse_arabe"] = ligne.get("adresse_arabe") or ""
        donnees.update(champs_personnalises.lire_valeurs({"assure": ligne.get("code_assure"),
                                                          "vehicule": ligne.get("id_vehicule")}))
        conducteur = _une_ligne("SELECT id_conducteur FROM conducteur WHERE id_vehicule = %s "
                                "ORDER BY id_conducteur DESC LIMIT 1", (identifiant,))
        donnees["id_conducteur"] = str(conducteur["id_conducteur"]) if conducteur else ""
    else:
        donnees.update(champs_personnalises.lire_valeurs({"conducteur": ligne.get("id_conducteur")}))
    donnees["_version"] = _version(ligne)
    return donnees


def _une_ligne(sql, parametres=()):
    conn = connexion()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql, parametres)
            return cur.fetchone()
    finally:
        conn.close()


def liste_conducteurs():
    """Conducteurs enregistrés, pour les associer à un véhicule."""
    conn = connexion()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("SELECT id_conducteur, nom, prenom, num_permis, id_vehicule FROM conducteur ORDER BY nom, prenom")
            return cur.fetchall()
    finally:
        conn.close()


def derniers_enregistrements(type_document, limite=50):
    if type_document == "carte_grise":
        requete = """SELECT v.id_vehicule, a.code_assure, a.nom, a.ville, a.telephone, v.immatriculation, v.marque,
                            v.type_vehicule, v.genre, v.usage, v.zone, v.energie, v.puissance,
                            COALESCE(TO_CHAR(v.date_mec, 'DD/MM/YYYY'), v.annee_mise_circulation::TEXT) AS date_mec,
                            v.num_chassis, v.date_creation, u.nom_complet AS cree_par
                     FROM vehicule v LEFT JOIN assure a ON a.code_assure = v.code_assure
                     LEFT JOIN utilisateur u ON u.id_utilisateur = v.cree_par
                     ORDER BY v.date_creation DESC LIMIT %s"""
    else:
        requete = """SELECT c.id_conducteur, c.nom, c.prenom, c.date_naissance, c.lieu_naissance, c.sexe, c.categories,
                            c.num_permis, c.date_delivrance, c.lieu_delivrance, c.date_creation,
                            u.nom_complet AS cree_par
                     FROM conducteur c LEFT JOIN utilisateur u ON u.id_utilisateur = c.cree_par
                     ORDER BY c.date_creation DESC LIMIT %s"""
    conn = connexion()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(requete, (limite,))
            lignes = cur.fetchall()
    finally:
        conn.close()
    return [{k: (v.isoformat(sep=" ", timespec="minutes") if hasattr(v, "hour") else
                 v.isoformat() if hasattr(v, "isoformat") else v) for k, v in ligne.items()} for ligne in lignes]


def supprimer(type_document, identifiant):
    """Supprime un enregistrement (et l'assuré s'il n'a plus de véhicule), avec ses valeurs personnalisées."""
    import champs_personnalises
    conn = connexion()
    try:
        with conn, conn.cursor() as cur:
            if type_document == "carte_grise":
                cur.execute("DELETE FROM vehicule WHERE id_vehicule = %s RETURNING code_assure", (identifiant,))
                ligne = cur.fetchone()
                if ligne:
                    champs_personnalises.supprimer_valeurs(cur, "vehicule", identifiant)
                if ligne and ligne[0]:
                    cur.execute("DELETE FROM assure WHERE code_assure = %s AND NOT EXISTS "
                                "(SELECT 1 FROM vehicule WHERE code_assure = %s) RETURNING code_assure",
                                (ligne[0], ligne[0]))
                    if cur.fetchone():
                        champs_personnalises.supprimer_valeurs(cur, "assure", ligne[0])
            else:
                cur.execute("DELETE FROM conducteur WHERE id_conducteur = %s RETURNING id_conducteur", (identifiant,))
                ligne = cur.fetchone()
                if ligne:
                    champs_personnalises.supprimer_valeurs(cur, "conducteur", identifiant)
    finally:
        conn.close()
    return ligne is not None


# ---------------------------------------------------------------------------- export CSV

def exporter_csv(type_document):
    """
    Toutes les données au format CSV (séparateur « ; », lisible directement par Excel en français).
    Renvoie (nom du fichier, contenu).
    """
    if type_document == "carte_grise":
        requete = """SELECT a.code_assure, v.id_vehicule, a.* , v.* FROM vehicule v
                     LEFT JOIN assure a ON a.code_assure = v.code_assure ORDER BY v.id_vehicule"""
        colonnes = [("code_assure", "Code assuré"), ("id_vehicule", "N° véhicule")] + \
                   list(CHAMPS["carte_grise"].items())
        nom = "assures_vehicules"
    else:
        requete = "SELECT * FROM conducteur ORDER BY id_conducteur"
        colonnes = [("id_conducteur", "N° conducteur")] + list(CHAMPS["permis"].items())
        nom = "conducteurs"
    conn = connexion()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(requete)
            lignes = cur.fetchall()
    finally:
        conn.close()

    persos, valeurs_persos = [], {}
    if type_document == "permis":
        import champs_personnalises
        persos, valeurs_persos = champs_personnalises.valeurs_pour_export("conducteur")
    sortie = io.StringIO()
    ecrivain = csv.writer(sortie, delimiter=";", lineterminator="\r\n")
    ecrivain.writerow([titre for _cle, titre in colonnes] + ["Enregistré le"] + [c["libelle"] for c in persos])
    for ligne in lignes:
        valeurs = []
        for cle, _titre in colonnes:
            if cle == "date_mec":
                valeurs.append(ligne["date_mec"].strftime("%d/%m/%Y") if ligne.get("date_mec")
                               else _pour_formulaire(ligne.get("annee_mise_circulation")))
            elif isinstance(ligne.get(cle), date) and not isinstance(ligne.get(cle), datetime):
                valeurs.append(ligne[cle].strftime("%d/%m/%Y"))
            else:
                # (anciens enregistrements encore en arabe : convertis en caractères latins dans le CSV)
                valeurs.append(en_caracteres_latins(cle, _pour_formulaire(ligne.get(cle))))
        valeurs.append(ligne["date_creation"].strftime("%d/%m/%Y %H:%M") if ligne.get("date_creation") else "")
        propres = valeurs_persos.get(ligne.get("id_conducteur"), {})
        valeurs += [propres.get(c["id"], "") for c in persos]
        ecrivain.writerow(valeurs)
    horodatage = datetime.now().strftime("%Y-%m-%d_%Hh%M")
    return f"{nom}_{horodatage}.csv", sortie.getvalue()
