"""
Champs des formulaires gérés par l'administrateur (ou un employé qu'il a autorisé), directement
depuis les formulaires de la carte grise et du permis :
  - champs AJOUTÉS (ex. agence, agent responsable, observation...) : table « champ_personnalise » ;
  - champs D'ORIGINE (lus par l'OCR) : nom affiché, obligatoire ou non, retirés du formulaire,
    dans la table « reglage_champ » (les colonnes des tables ne changent jamais).

Stockage dynamique : la définition des champs est dans « champ_personnalise », leurs valeurs dans
« valeur_champ_personnalise ». Les colonnes des tables assure / vehicule ne sont jamais modifiées.
Désactiver ou supprimer un champ le retire des formulaires mais CONSERVE ses valeurs déjà saisies
(suppression « douce »). Ces champs ne sont pas lus par l'OCR : l'employé les remplit.
"""
from datetime import date

from psycopg2.extras import RealDictCursor

import base_donnees

TYPES = {"texte": "Texte", "nombre": "Nombre", "date": "Date", "liste": "Liste déroulante"}
DESTINATIONS = {"assure": "Assuré", "vehicule": "Véhicule", "conducteur": "Conducteur (permis)"}
# Parties des formulaires où l'on peut ajouter un champ -> table où ses valeurs sont rattachées
GROUPES = {
    "carte_grise": {"assure": "assure", "vehicule": "vehicule", "autres": "vehicule"},
    "permis": {"conducteur": "conducteur"},
}
TYPE_DOCUMENT = {"assure": "carte_grise", "vehicule": "carte_grise", "conducteur": "permis"}
# Colonnes des tables de référence que l'application ne remplit pas elle-même :
# un champ personnalisé peut y être rattaché pour qu'elles soient remplies à l'export CSV.
COLONNES_LIBRES = {
    "assure": ["Num_CIN", "Code Qualité", "CODTYPPI", "GENRASSU", "RAISOCAR", "ADRASSAR"],
    "vehicule": ["Code Agence", "Num Contrat", "TYPEMOTE"],
    "conducteur": [],
}


class ErreurChamp(Exception):
    """Erreur de saisie sur un champ personnalisé (message affiché à l'utilisateur)."""


def _requete(sql, parametres=(), une=False):
    conn = base_donnees.connexion()
    try:
        with conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql, parametres)
            if cur.description is None:
                return None
            return cur.fetchone() if une else cur.fetchall()
    finally:
        conn.close()


def _public(c):
    return {
        "id": c["id_champ"], "cle": f"perso_{c['id_champ']}", "libelle": c["libelle"], "type": c["type_champ"],
        "options": [o for o in (c["options"] or "").splitlines() if o.strip()],
        "obligatoire": c["obligatoire"], "destination": c["destination"],
        "groupe": c.get("groupe") or c["destination"], "type_document": TYPE_DOCUMENT[c["destination"]],
        "colonne_reference": c["colonne_reference"], "actif": c["actif"], "supprime": c["supprime"],
        "ordre": c["ordre"],
    }


def lister(inclure_inactifs=False, inclure_supprimes=False):
    conditions = []
    if not inclure_inactifs:
        conditions.append("actif")
    if not inclure_supprimes:
        conditions.append("NOT supprime")
    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    return [_public(c) for c in _requete(f"SELECT * FROM champ_personnalise {where} ORDER BY destination, ordre, id_champ")]


def _verifier(d, id_champ=None):
    libelle = (d.get("libelle") or "").strip()
    if not libelle or len(libelle) > 100:
        raise ErreurChamp("Le nom du champ est obligatoire (100 caractères maximum).")
    if d.get("type") not in TYPES:
        raise ErreurChamp("Type de champ inconnu.")
    # Ajout depuis un formulaire : la partie choisie (groupe) donne la table de destination
    if d.get("groupe") and not d.get("destination"):
        d["destination"] = GROUPES.get(d.get("type_document"), {}).get(d["groupe"])
    if d.get("destination") not in DESTINATIONS:
        raise ErreurChamp("Partie du formulaire inconnue.")
    if d.get("groupe") and d["groupe"] not in GROUPES[TYPE_DOCUMENT[d["destination"]]]:
        raise ErreurChamp("Partie du formulaire inconnue.")
    options = [o.strip() for o in (d.get("options") or []) if str(o).strip()] if isinstance(d.get("options"), list) \
        else [o.strip() for o in str(d.get("options") or "").splitlines() if o.strip()]
    if d["type"] == "liste" and not options:
        raise ErreurChamp("Une liste déroulante doit avoir au moins un choix.")
    colonne = d.get("colonne_reference") or None
    if colonne and colonne not in COLONNES_LIBRES[d["destination"]]:
        raise ErreurChamp("Cette colonne de référence n'est pas disponible pour cette destination.")
    if colonne:
        deja = _requete("""SELECT libelle FROM champ_personnalise WHERE colonne_reference = %s AND NOT supprime
                           AND destination = %s AND id_champ <> %s""", (colonne, d["destination"], id_champ or 0), une=True)
        if deja:
            raise ErreurChamp(f"La colonne « {colonne} » est déjà remplie par le champ « {deja['libelle']} ».")
    return libelle, options, colonne


def creer(d, par):
    libelle, options, colonne = _verifier(d)
    ordre = _requete("SELECT COALESCE(MAX(ordre), 0) + 1 AS n FROM champ_personnalise", une=True)["n"]
    return _public(_requete(
        """INSERT INTO champ_personnalise (libelle, type_champ, options, obligatoire, destination, groupe,
                                           colonne_reference, actif, ordre, cree_par)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING *""",
        (libelle, d["type"], "\n".join(options) or None, bool(d.get("obligatoire")), d["destination"],
         d.get("groupe") or d["destination"], colonne, d.get("actif", True) is not False, ordre,
         par["id_utilisateur"]), une=True))


def modifier(id_champ, d):
    actuel = _requete("SELECT * FROM champ_personnalise WHERE id_champ = %s AND NOT supprime", (id_champ,), une=True)
    if not actuel:
        raise ErreurChamp("Champ introuvable.")
    complet = {"libelle": actuel["libelle"], "type": actuel["type_champ"], "options": actuel["options"] or "",
               "destination": actuel["destination"], "colonne_reference": actuel["colonne_reference"],
               "groupe": actuel.get("groupe"), "type_document": TYPE_DOCUMENT[actuel["destination"]], **d}
    if "groupe" in d and "destination" not in d:  # changement de partie : la destination suit
        complet["destination"] = GROUPES.get(complet["type_document"], {}).get(d["groupe"])
    if complet["destination"] != actuel["destination"] and _requete(
            "SELECT 1 FROM valeur_champ_personnalise WHERE id_champ = %s LIMIT 1", (id_champ,), une=True):
        raise ErreurChamp("Ce champ a déjà des valeurs : sa destination ne peut plus changer.")
    libelle, options, colonne = _verifier(complet, id_champ)
    return _public(_requete(
        """UPDATE champ_personnalise SET libelle = %s, type_champ = %s, options = %s, obligatoire = %s,
                  destination = %s, groupe = %s, colonne_reference = %s, actif = %s
           WHERE id_champ = %s RETURNING *""",
        (libelle, complet["type"], "\n".join(options) or None,
         bool(complet.get("obligatoire", actuel["obligatoire"])), complet["destination"],
         complet.get("groupe") or complet["destination"], colonne,
         complet.get("actif", actuel["actif"]) is not False, id_champ), une=True))


def supprimer(id_champ):
    """Suppression douce : le champ disparaît des formulaires et de la liste, ses valeurs sont conservées."""
    ligne = _requete("""UPDATE champ_personnalise SET supprime = TRUE, actif = FALSE, colonne_reference = NULL
                        WHERE id_champ = %s AND NOT supprime RETURNING id_champ""", (id_champ,), une=True)
    if not ligne:
        raise ErreurChamp("Champ introuvable.")


def restaurer(id_champ):
    ligne = _requete("UPDATE champ_personnalise SET supprime = FALSE, actif = TRUE WHERE id_champ = %s "
                     "RETURNING id_champ", (id_champ,), une=True)
    if not ligne:
        raise ErreurChamp("Champ introuvable.")


# ---------------------------------------------------------------------------- valeurs

def _valeur_verifiee(champ, brut):
    texte = str(brut if brut is not None else "").strip()
    if not texte:
        return None
    if champ["type"] == "nombre":
        try:
            float(texte.replace(",", "."))
        except ValueError:
            raise base_donnees.ErreurDonnees(f"« {champ['libelle']} » doit être un nombre.")
    elif champ["type"] == "date":
        try:
            date.fromisoformat(texte)
        except ValueError:
            raise base_donnees.ErreurDonnees(f"« {champ['libelle']} » n'est pas une date valide.")
    elif champ["type"] == "liste" and texte not in champ["options"]:
        raise base_donnees.ErreurDonnees(f"« {champ['libelle']} » : choix non autorisé.")
    if len(texte) > 1000:
        raise base_donnees.ErreurDonnees(f"« {champ['libelle']} » est trop long.")
    return texte


def manquants(donnees, type_document="carte_grise"):
    """Champs ajoutés (actifs, obligatoires) du document laissés vides : [(cle, libellé), ...]."""
    return [(c["cle"], c["libelle"]) for c in lister() if c["obligatoire"] and c["type_document"] == type_document
            and not str(donnees.get(c["cle"]) or "").strip()]


def enregistrer_valeurs(cur, donnees, ids):
    """
    Enregistre les valeurs des champs personnalisés ACTIFS présents dans le formulaire (clés 'perso_<id>'),
    dans la même transaction que le dossier.
    ids = {"assure": code_assure, "vehicule": id_vehicule} (carte grise) ou {"conducteur": id_conducteur} (permis).
    Les valeurs des champs désactivés ou supprimés ne sont pas touchées.
    """
    for c in lister():
        if c["cle"] not in donnees or not ids.get(c["destination"]):
            continue
        valeur = _valeur_verifiee(c, donnees.get(c["cle"]))
        cur.execute(
            """INSERT INTO valeur_champ_personnalise (id_champ, id_enregistrement, valeur)
               VALUES (%s, %s, %s)
               ON CONFLICT (id_champ, id_enregistrement)
               DO UPDATE SET valeur = EXCLUDED.valeur, date_modification = NOW()""",
            (c["id"], ids[c["destination"]], valeur))


def lire_valeurs(ids):
    """{'perso_<id>': valeur} pour un dossier (tous les champs, même désactivés, pour ne rien perdre)."""
    resultat = {}
    for destination, ident in ids.items():
        if not ident:
            continue
        for ligne in _requete(
                """SELECT v.id_champ, v.valeur FROM valeur_champ_personnalise v
                   JOIN champ_personnalise c ON c.id_champ = v.id_champ
                   WHERE c.destination = %s AND v.id_enregistrement = %s""", (destination, ident)):
            resultat[f"perso_{ligne['id_champ']}"] = ligne["valeur"] or ""
    return resultat


def supprimer_valeurs(cur, destination, ident):
    """Quand un dossier est supprimé par l'administrateur, ses valeurs personnalisées le sont aussi."""
    cur.execute("""DELETE FROM valeur_champ_personnalise WHERE id_enregistrement = %s
                   AND id_champ IN (SELECT id_champ FROM champ_personnalise WHERE destination = %s)""",
                (ident, destination))


def valeurs_pour_export(destination, cur=None):
    """
    Pour l'export CSV : (liste des champs à inclure, {id_enregistrement: {id_champ: valeur}}).
    cur : curseur (RealDictCursor) d'une transaction déjà ouverte, pour lire au même instant que l'export.
    """
    def lire(sql, parametres):
        if cur is None:
            return _requete(sql, parametres)
        cur.execute(sql, parametres)
        return cur.fetchall()

    champs = [_public(c) for c in lire(
        """SELECT * FROM champ_personnalise c WHERE destination = %s
           AND (NOT supprime OR EXISTS (SELECT 1 FROM valeur_champ_personnalise v WHERE v.id_champ = c.id_champ))
           ORDER BY ordre, id_champ""", (destination,))]
    valeurs = {}
    for ligne in lire(
            """SELECT v.id_enregistrement, v.id_champ, v.valeur FROM valeur_champ_personnalise v
               JOIN champ_personnalise c ON c.id_champ = v.id_champ WHERE c.destination = %s""", (destination,)):
        valeurs.setdefault(ligne["id_enregistrement"], {})[ligne["id_champ"]] = ligne["valeur"] or ""
    return champs, valeurs


# ---------------------------------------------------------------------------- champs d'origine (lus par l'OCR)

# Champs d'origine que l'on peut régler (le Code assuré, attribué automatiquement, ne se règle pas)
FACULTATIFS = {"carte_grise": {"id_conducteur": "Conducteur (permis déjà enregistré)"}, "permis": {}}


def champs_d_origine(type_document):
    return {**base_donnees.CHAMPS[type_document], **FACULTATIFS[type_document]}


def lister_reglages():
    """{'carte_grise': {cle: {libelle, obligatoire, masque}}, 'permis': {...}}"""
    reglages = {"carte_grise": {}, "permis": {}}
    for r in _requete("SELECT * FROM reglage_champ"):
        reglages[r["type_document"]][r["cle"]] = {"libelle": r["libelle"], "obligatoire": r["obligatoire"],
                                                  "masque": r["masque"]}
    return reglages


def regler(type_document, cle, d, par):
    """Change le nom affiché, le caractère obligatoire, ou retire / remet un champ d'origine."""
    if type_document not in GROUPES or cle not in champs_d_origine(type_document):
        raise ErreurChamp("Ce champ ne peut pas être modifié.")
    actuel = lister_reglages()[type_document].get(cle, {})
    libelle = d.get("libelle", actuel.get("libelle"))
    libelle = (libelle or "").strip() or None
    if libelle and len(libelle) > 100:
        raise ErreurChamp("Le nom du champ est trop long (100 caractères maximum).")
    if libelle == champs_d_origine(type_document)[cle]:
        libelle = None  # nom d'origine
    obligatoire = d.get("obligatoire", actuel.get("obligatoire"))
    masque = bool(d.get("masque", actuel.get("masque", False)))
    _requete("""INSERT INTO reglage_champ (type_document, cle, libelle, obligatoire, masque, modifie_par)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (type_document, cle) DO UPDATE SET libelle = EXCLUDED.libelle,
                    obligatoire = EXCLUDED.obligatoire, masque = EXCLUDED.masque,
                    modifie_par = EXCLUDED.modifie_par, date_modification = NOW()""",
             (type_document, cle, libelle, None if obligatoire is None else bool(obligatoire), masque,
              par["id_utilisateur"] if par else None))
    return lister_reglages()[type_document][cle]


def retablir(type_document, cle):
    """Remet le champ d'origine comme au départ (nom, obligatoire, affiché)."""
    _requete("DELETE FROM reglage_champ WHERE type_document = %s AND cle = %s", (type_document, cle))


def obligatoires_d_origine(type_document):
    """Champs d'origine à remplir obligatoirement, avec les réglages : {cle: libellé affiché}."""
    reglages = lister_reglages()[type_document]
    resultat = {}
    for cle, libelle in champs_d_origine(type_document).items():
        r = reglages.get(cle, {})
        par_defaut = cle not in FACULTATIFS[type_document]
        obligatoire = par_defaut if r.get("obligatoire") is None else r["obligatoire"]
        if obligatoire and not r.get("masque"):
            resultat[cle] = r.get("libelle") or libelle
    return resultat
