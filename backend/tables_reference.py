"""
Export CSV des tables de référence ASSURÉ et VÉHICULE, avec EXACTEMENT leurs colonnes, dans leur ordre.

Les données restent enregistrées dans les tables de l'application (assure, vehicule, conducteur) : aucune
colonne n'est renommée, supprimée ou modifiée. Ce module fait la correspondance au moment de l'export.

Règles :
  - une colonne de référence est remplie seulement quand sa correspondance est sûre ;
  - une colonne ambiguë (ex. TYPEMOTE, Code Agence) reste VIDE, sauf si l'administrateur y rattache
    un champ personnalisé (bouton « + Ajouter un champ » du formulaire) : on n'invente jamais une signification ;
  - après les colonnes de référence viennent des colonnes supplémentaires clairement nommées
    (informations de l'application absentes de la référence, puis champs personnalisés « [Champ perso] ») ;
  - Excel : séparateur « ; », UTF-8 avec BOM (l'arabe et les accents s'affichent), et les numéros longs ou
    commençant par 0 sont protégés pour qu'Excel ne les transforme pas (ex. 0123 -> 123, NIN en 1,1E+17).
"""
import csv
import io
import zipfile
from datetime import date, datetime

from psycopg2.extras import RealDictCursor

import base_donnees
import champs_personnalises


def _d(valeur):
    """Date -> JJ/MM/AAAA ; vide -> ''."""
    if isinstance(valeur, datetime):
        return valeur.strftime("%d/%m/%Y %H:%M")
    if isinstance(valeur, date):
        return valeur.strftime("%d/%m/%Y")
    return "" if valeur is None else str(valeur)


def _oui_non(valeur):
    return "" if valeur is None else ("Oui" if valeur else "Non")


def _date_mec(l):
    return l["date_mec"].strftime("%d/%m/%Y") if l.get("date_mec") else _d(l.get("annee_mise_circulation"))


def _latin(cle):
    """Valeur de l'application (anciennes saisies en arabe : converties en caractères latins)."""
    return lambda l: base_donnees.en_caracteres_latins(cle, _d(l.get(cle)))


# (nom exact de la colonne de référence, valeur) — None = colonne laissée vide sauf champ personnalisé rattaché
ASSURE = [
    ("Code Assuré", lambda l: _d(l["code_assure"])),
    ("Raison Sociale", _latin("nom")),
    ("Adresse assuré", _latin("adresse")),
    ("Telephone", lambda l: _d(l.get("telephone"))),
    ("Num_CIN", None),
    ("Code Qualité", lambda l: _d(l.get("qualite"))),
    ("Code Profession", _latin("profession")),
    ("CODE Activité", _latin("activite")),
    ("CODEVILL", _latin("ville")),
    ("RAISOCAR", lambda l: _d(l.get("nom_arabe"))),        # nom écrit en arabe sur la carte grise
    ("ADRASSAR", lambda l: _d(l.get("adresse_arabe"))),    # adresse écrite en arabe sur la carte grise
    ("CODTYPPI", lambda l: _d(l.get("type_piece"))),
    ("NUMPIEID", lambda l: _d(l.get("num_piece_identite"))),
    ("GENRASSU", None),
]
ASSURE_SUPPLEMENTAIRES = [
    ("E-mail", lambda l: _d(l.get("email"))),
    ("Créé par", lambda l: _d(l.get("createur"))),
    ("Date de création", lambda l: _d(l.get("date_creation"))),
    ("Wilaya", lambda l: _d(l.get("wilaya"))),            # pas de colonne wilaya dans la table de référence
]

VEHICULE = [
    ("Code Agence", None),
    ("Num Contrat", None),
    ("D Naissance", lambda l: _d(l.get("c_date_naissance"))),      # conducteur associé au véhicule
    ("CODTYPPE", lambda l: _d(l.get("c_categories"))),
    ("Num Permis", lambda l: _d(l.get("c_num_permis"))),
    ("Date Permis", lambda l: _d(l.get("c_date_delivrance"))),
    ("Lieu Permi", lambda l: base_donnees.en_caracteres_latins("lieu_delivrance", _d(l.get("c_lieu_delivrance")))),
    ("Marq Véhi", lambda l: _d(l.get("marque"))),
    ("Type Véhi", lambda l: _d(l.get("type_vehicule"))),
    ("NUMEIMMA", lambda l: _d(l.get("immatriculation"))),
    ("DATE_MEC", _date_mec),
    ("Carrosserie", _latin("carrosserie")),
    ("Code Genre", _latin("genre")),
    ("Code Usage", lambda l: _d(l.get("usage"))),
    ("ZONE", lambda l: _d(l.get("zone"))),
    ("TYPEMOTE", None),
    ("NUMEMOTE", lambda l: _d(l.get("num_moteur"))),
    ("Num Chassi", lambda l: _d(l.get("num_chassis"))),
    ("Puissance", lambda l: _d(l.get("puissance"))),
    ("Cylinderie", lambda l: _d(l.get("cylindree"))),
    ("Nb Place", lambda l: _d(l.get("nombre_places"))),
    ("FLAGTURB", lambda l: _oui_non(l.get("turbo"))),
]
VEHICULE_SUPPLEMENTAIRES = [
    ("N° véhicule (application)", lambda l: _d(l["id_vehicule"])),
    ("Code Assuré (propriétaire)", lambda l: _d(l.get("code_assure"))),
    ("Énergie", lambda l: _d(l.get("energie"))),
    ("N° d'ordre", lambda l: _d(l.get("num_ordre"))),
    ("Dernier contrôle", lambda l: _d(l.get("dernier_controle"))),
    ("Délégataire crédit", lambda l: _d(l.get("delegataire_credit"))),
    ("Tonnage / Charge utile", lambda l: _d(l.get("charge_utile"))),
    ("Avec remorque", lambda l: _oui_non(l.get("avec_remorque"))),
    ("Matières inflammables", lambda l: _oui_non(l.get("matieres_inflammables"))),
    ("Précédent numéro", lambda l: _d(l.get("ancienne_immatriculation"))),
    ("Poids total en charge", lambda l: _d(l.get("poids_total"))),
    ("Date de la carte grise", lambda l: _d(l.get("date_carte_grise"))),
    ("Conducteur associé", lambda l: " ".join(filter(None, [l.get("c_nom"), l.get("c_prenom")]))),
    ("Créé par", lambda l: _d(l.get("createur"))),
    ("Date de création", lambda l: _d(l.get("date_creation"))),
]

REQUETES = {
    "assure": """SELECT a.*, u.nom_complet AS createur FROM assure a
                 LEFT JOIN utilisateur u ON u.id_utilisateur = a.cree_par ORDER BY a.code_assure""",
    "vehicule": """SELECT v.*, u.nom_complet AS createur,
                          c.nom AS c_nom, c.prenom AS c_prenom, c.date_naissance AS c_date_naissance,
                          c.categories AS c_categories, c.num_permis AS c_num_permis,
                          c.date_delivrance AS c_date_delivrance, c.lieu_delivrance AS c_lieu_delivrance
                   FROM vehicule v
                   LEFT JOIN utilisateur u ON u.id_utilisateur = v.cree_par
                   LEFT JOIN LATERAL (SELECT * FROM conducteur WHERE id_vehicule = v.id_vehicule
                                      ORDER BY id_conducteur DESC LIMIT 1) c ON TRUE
                   ORDER BY v.id_vehicule""",
}


def pour_excel(valeur):
    """Numéro long ou commençant par 0 : écrit ="..." pour qu'Excel le garde tel quel."""
    texte = "" if valeur is None else str(valeur)
    if texte.isdigit() and (len(texte) > 11 or (len(texte) > 1 and texte.startswith("0"))):
        return f'="{texte}"'
    return texte


FICHIERS = {"assure": "assures.csv", "vehicule": "vehicules.csv"}


def _contenu(destination, cur):
    """Contenu CSV de la table de référence 'assure' ou 'vehicule', lu avec le curseur donné."""
    reference = ASSURE if destination == "assure" else VEHICULE
    supplementaires = ASSURE_SUPPLEMENTAIRES if destination == "assure" else VEHICULE_SUPPLEMENTAIRES
    cle_id = "code_assure" if destination == "assure" else "id_vehicule"

    cur.execute(REQUETES[destination])
    lignes = cur.fetchall()
    champs, valeurs = champs_personnalises.valeurs_pour_export(destination, cur)
    rattaches = {c["colonne_reference"]: c for c in champs if c["colonne_reference"]}
    libres = [c for c in champs if not c["colonne_reference"]]

    def etiquette(c):
        etat = " (supprimé)" if c["supprime"] else (" (désactivé)" if not c["actif"] else "")
        return f"[Champ perso] {c['libelle']}{etat}"

    sortie = io.StringIO()
    ecrivain = csv.writer(sortie, delimiter=";", lineterminator="\r\n")
    ecrivain.writerow([nom for nom, _ in reference] + [nom for nom, _ in supplementaires] + [etiquette(c) for c in libres])
    for l in lignes:
        perso = valeurs.get(l[cle_id], {})
        ligne = []
        for nom, source in reference:
            valeur = perso.get(rattaches[nom]["id"], "") if nom in rattaches else ""
            # champ rattaché rempli -> sa valeur ; sinon la donnée de l'application (ex. anciens noms en arabe)
            ligne.append(valeur or (source(l) if source else ""))
        ligne += [source(l) for _, source in supplementaires]
        ligne += [perso.get(c["id"], "") for c in libres]
        ecrivain.writerow([pour_excel(v) for v in ligne])
    return sortie.getvalue()


def exporter_tables(destinations=("assure", "vehicule")):
    """
    {nom de fichier: contenu CSV} pour les tables demandées.
    Les tables sont lues dans UNE SEULE transaction en lecture cohérente (REPEATABLE READ) : assures.csv et
    vehicules.csv correspondent exactement aux mêmes dossiers, même si un employé enregistre pendant l'export.
    """
    conn = base_donnees.connexion()
    try:
        conn.set_session(isolation_level="REPEATABLE READ", readonly=True)
        with conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
            return {FICHIERS[d]: _contenu(d, cur) for d in destinations}
    finally:
        conn.close()


def exporter(destination):
    """Renvoie (nom du fichier, contenu CSV) pour la table de référence 'assure' ou 'vehicule'."""
    return next(iter(exporter_tables((destination,)).items()))


def exporter_zip():
    """Renvoie (nom de l'archive, octets) : assures.csv + vehicules.csv lus au même instant, dans un ZIP."""
    fichiers = exporter_tables()
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as archive:
        for nom, contenu in fichiers.items():
            archive.writestr(nom, "\ufeff" + contenu)   # UTF-8 avec BOM : Excel affiche l'arabe et les accents
    return f"export_SAA_{datetime.now().strftime('%Y-%m-%d_%Hh%M')}.zip", tampon.getvalue()
