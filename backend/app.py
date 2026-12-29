"""
Serveur Flask : l'API utilisée par l'interface React + l'interface elle-même.

Lancer :  python backend\\app.py     puis ouvrir http://localhost:5000  (réglages : fichier .env)
          (option --sans-navigateur ; option --chargement-differe : les modèles OCR se chargent à la 1re analyse)

Routes (toutes réservées aux personnes connectées, sauf indication) :
  GET    /api/etat                          état de la base de données (public)
  GET    /api/session                       compte connecté / installation nécessaire (public)
  POST   /api/installation                  création du 1er compte administrateur (une seule fois, depuis le serveur)
  POST   /api/connexion | /api/deconnexion  ouvrir / fermer la session (public)
  POST   /api/mot-de-passe/oublie           mot de passe oublié : lien envoyé par e-mail (public)
  GET    /api/mot-de-passe/lien?jeton=...   le lien est-il encore valable ? (public)
  POST   /api/mot-de-passe/reinitialiser    nouveau mot de passe avec le lien (public)
  GET|POST /api/utilisateurs, PUT /api/utilisateurs/<id>               comptes (administrateur)
  GET    /api/formulaires                   réglages des formulaires + champs ajoutés
  POST /api/champs, PUT|DELETE /api/champs/<id>, POST /api/champs/<id>/restaurer   champs ajoutés  (*)
  PUT|DELETE /api/reglages-champs/<type>/<cle>     champs d'origine : nom, obligatoire, retiré   (*)
         (*) administrateur, ou employé autorisé par l'administrateur
  POST   /api/analyser                      image JPG/JPEG/PNG + type -> champs extraits (rien n'est enregistré)
  POST   /api/enregistrer                   champs vérifiés -> base de données (dossier associé à son créateur)
  GET    /api/enregistrements?type=...      derniers dossiers
  GET|PUT /api/enregistrements/<type>/<id>  lire / modifier un dossier
  DELETE /api/enregistrements/<type>/<id>   supprimer un dossier (administrateur)
  GET    /api/conducteurs                   conducteurs enregistrés (pour les associer à un véhicule)
  GET    /api/wilayas[?ville=...]           les 58 wilayas, ou la wilaya d'une ville
  GET    /api/export/<type>                 CSV de l'application (carte_grise / permis)
  GET    /api/export-reference/<table>      assures.csv / vehicules.csv (assure, vehicule) ou les deux en ZIP (zip)
"""
import json
import os
import sys
import threading
import time
import warnings
import webbrowser
from datetime import timedelta

sys.stdout.reconfigure(encoding="utf-8")  # affichage de l'arabe dans le terminal Windows
warnings.filterwarnings("ignore", message=".*pin_memory.*")  # avertissement sans importance (pas de carte graphique)

import cv2
from urllib.parse import quote

from flask import Flask, Response, g, jsonify, request, send_from_directory, session

import auth
import base_donnees
import champs_personnalises
import lieux
import mot_de_passe_oublie
import ocr
import tables_reference
from auth import admin_requis, connexion_requise, gestion_champs_requise
from config import (COOKIE_SECURISE, GARDER_DERNIERE_ANALYSE, HOTE_SERVEUR, NB_FILS_SERVEUR, NB_PROXYS, PORT_SERVEUR,
                    TAILLE_MAX_IMAGE_MO, URL_PUBLIQUE)
from controle_document import verifier_document
from extraction_carte_grise import extraire_carte_grise
from extraction_permis import extraire_permis
from translitteration import champs_en_francais

DOSSIER_INTERFACE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "frontend", "dist")
DOSSIER_DIAGNOSTIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "derniere_analyse")
TYPES = {"carte_grise": extraire_carte_grise, "permis": extraire_permis}

app = Flask(__name__, static_folder=None)
app.config.update(
    MAX_CONTENT_LENGTH=TAILLE_MAX_IMAGE_MO * 1024 * 1024,
    SECRET_KEY=auth.cle_secrete(),
    SESSION_COOKIE_HTTPONLY=True,       # le cookie de session n'est pas lisible par le JavaScript
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=COOKIE_SECURISE,  # HTTPS : cookie jamais envoyé en clair
    PERMANENT_SESSION_LIFETIME=timedelta(hours=12),
)
if NB_PROXYS:  # derrière un proxy HTTPS : vraie adresse IP et vrai protocole du navigateur
    from werkzeug.middleware.proxy_fix import ProxyFix
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=NB_PROXYS, x_proto=NB_PROXYS, x_host=NB_PROXYS)
etat_bdd = {"ok": False, "message": "Base de données non initialisée."}


def _erreur(message, code=400):
    return jsonify({"erreur": message}), code


def _executer(action):
    """Exécute une opération et transforme les erreurs en messages clairs."""
    try:
        return action()
    except base_donnees.ErreurDonnees as e:
        reponse = {"erreur": str(e)}
        if e.champs_manquants:
            reponse["champs_manquants"] = e.champs_manquants  # pour les entourer en rouge dans le formulaire
        return jsonify(reponse), 400
    except (auth.TropDeTentatives, mot_de_passe_oublie.TropDeDemandes) as e:
        return _erreur(str(e), 429)
    except base_donnees.ConflitModification:
        return _erreur("Ce dossier a été modifié par quelqu'un d'autre depuis que vous l'avez ouvert. "
                       "Rouvrez-le pour voir la dernière version avant de le modifier.", 409)
    except (auth.ErreurCompte, champs_personnalises.ErreurChamp) as e:
        return _erreur(str(e))
    except Exception as e:
        print("[erreur]", repr(e))
        return _erreur("Opération impossible : la base de données ne répond pas. "
                       "Vérifiez que PostgreSQL est démarré et les réglages SAA_BDD_* du fichier .env.", 500)


# ---------------------------------------------------------------------------- session et comptes

@app.get("/api/session")
def session_courante():
    def action():
        compte = auth.utilisateur_connecte()
        return jsonify({"utilisateur": auth.public(compte), "installation_necessaire": auth.installation_necessaire()})
    return _executer(action)


@app.post("/api/installation")
def installation():
    """Premier lancement uniquement : création du compte administrateur."""
    d = request.get_json(silent=True) or {}

    def action():
        if not auth.installation_necessaire():
            return _erreur("L'installation est déjà faite : connectez-vous.", 403)
        if not _depuis_le_serveur():
            # Sinon, n'importe quel appareil du réseau pourrait devenir administrateur avant SAA.
            return _erreur("Le premier compte administrateur se crée sur le serveur lui-même : ouvrez "
                           "l'application sur le serveur (http://localhost), ou lancez la commande "
                           "« python backend\\creer_admin.py » dans le dossier de l'application.", 403)
        compte = auth.creer_compte(d.get("identifiant", "").strip(), d.get("nom_complet", ""),
                                   d.get("mot_de_passe", ""), "admin")
        auth.ouvrir_session(auth._requete("SELECT * FROM utilisateur WHERE id_utilisateur = %s", (compte["id"],), une=True))
        return jsonify({"utilisateur": compte})
    return _executer(action)


@app.post("/api/connexion")
def connexion():
    d = request.get_json(silent=True) or {}

    def action():
        compte = auth.verifier_connexion(d.get("identifiant", "").strip(), d.get("mot_de_passe", ""), _adresse_ip())
        if not compte:
            return _erreur("Adresse e-mail ou mot de passe incorrect.", 401)
        auth.ouvrir_session(compte)
        return jsonify({"utilisateur": auth.public(compte)})
    return _executer(action)


@app.post("/api/deconnexion")
def deconnexion():
    session.clear()
    return jsonify({"message": "Déconnecté."})


def _adresse_ip():
    return (request.remote_addr or "?")[:45]


def _depuis_le_serveur():
    """Vrai si la requête vient de l'ordinateur qui fait tourner l'application (127.0.0.1 ou ::1)."""
    return (request.remote_addr or "") in ("127.0.0.1", "::1", "::ffff:127.0.0.1")


# ---------------------------------------------------------------------------- mot de passe oublié (public)

@app.post("/api/mot-de-passe/oublie")
def mot_de_passe_oublie_demande():
    """Étape 1 : envoie un lien de réinitialisation par e-mail (réponse identique que le compte existe ou non)."""
    d = request.get_json(silent=True) or {}
    if not mot_de_passe_oublie.smtp_configure():
        return _erreur("L'envoi d'e-mails n'est pas encore configuré sur ce serveur. "
                       "Demandez à l'administrateur de réinitialiser votre mot de passe.", 503)
    return _executer(lambda: jsonify({"message": mot_de_passe_oublie.demander(d.get("email", ""), _adresse_ip())}))


@app.get("/api/mot-de-passe/lien")
def mot_de_passe_lien():
    """Le lien reçu par e-mail est-il encore valable ? (pour afficher tout de suite « lien expiré »)"""
    return _executer(lambda: jsonify({"valable": mot_de_passe_oublie.lien_valable(request.args.get("jeton", ""))}))


@app.post("/api/mot-de-passe/reinitialiser")
def mot_de_passe_reinitialiser():
    """Étape 3 : nouveau mot de passe (haché), le lien est consommé."""
    d = request.get_json(silent=True) or {}

    def action():
        mot_de_passe_oublie.reinitialiser(d.get("jeton", ""), d.get("mot_de_passe", ""))
        session.clear()
        return jsonify({"message": "Votre mot de passe a été modifié. Vous pouvez maintenant vous connecter."})
    return _executer(action)


@app.get("/api/utilisateurs")
@admin_requis
def utilisateurs():
    return _executer(lambda: jsonify(auth.lister_comptes()))


@app.post("/api/utilisateurs")
@admin_requis
def creer_utilisateur():
    d = request.get_json(silent=True) or {}
    return _executer(lambda: jsonify(auth.creer_compte(
        d.get("identifiant", "").strip(), d.get("nom_complet", ""), d.get("mot_de_passe", ""),
        d.get("role", "employe"), d.get("peut_gerer_champs", False))))


@app.put("/api/utilisateurs/<int:id_utilisateur>")
@admin_requis
def modifier_utilisateur(id_utilisateur):
    d = request.get_json(silent=True) or {}
    def action():
        compte = auth.modifier_compte(
            id_utilisateur, nom_complet=d.get("nom_complet"), mot_de_passe=d.get("mot_de_passe") or None,
            actif=d.get("actif"), role=d.get("role"), par=g.utilisateur, peut_gerer_champs=d.get("peut_gerer_champs"))
        if id_utilisateur == g.utilisateur["id_utilisateur"] and d.get("mot_de_passe"):
            # l'administrateur a changé SON mot de passe : sa session reste ouverte (les autres sont fermées)
            auth.ouvrir_session(auth._requete("SELECT * FROM utilisateur WHERE id_utilisateur = %s",
                                              (id_utilisateur,), une=True))
        return jsonify(compte)
    return _executer(action)


# ---------------------------------------------------------------------------- champs des formulaires

@app.get("/api/formulaires")
@connexion_requise
def formulaires():
    """
    Réglages des formulaires (carte grise et permis) : champs d'origine renommés / rendus facultatifs /
    retirés, et champs ajoutés. Les personnes autorisées reçoivent aussi les champs retirés (pour les rétablir).
    """
    def action():
        gerer = auth.peut_gerer_champs(g.utilisateur)
        tous = champs_personnalises.lister(inclure_inactifs=True, inclure_supprimes=True) if gerer else []
        return jsonify({
            "peut_gerer": gerer,
            "reglages": champs_personnalises.lister_reglages(),
            "champs": champs_personnalises.lister(),
            "champs_retires": [c for c in tous if c["supprime"] or not c["actif"]],
            "types": champs_personnalises.TYPES,
            "colonnes_libres": champs_personnalises.COLONNES_LIBRES,
        })
    return _executer(action)


@app.post("/api/champs")
@gestion_champs_requise
def creer_champ():
    d = request.get_json(silent=True) or {}
    return _executer(lambda: jsonify(champs_personnalises.creer(d, g.utilisateur)))


@app.put("/api/champs/<int:id_champ>")
@gestion_champs_requise
def modifier_champ(id_champ):
    d = request.get_json(silent=True) or {}
    return _executer(lambda: jsonify(champs_personnalises.modifier(id_champ, d)))


@app.delete("/api/champs/<int:id_champ>")
@gestion_champs_requise
def supprimer_champ(id_champ):
    def action():
        champs_personnalises.supprimer(id_champ)
        return jsonify({"message": "Champ supprimé du formulaire (ses valeurs déjà saisies sont conservées)."})
    return _executer(action)


@app.post("/api/champs/<int:id_champ>/restaurer")
@gestion_champs_requise
def restaurer_champ(id_champ):
    def action():
        champs_personnalises.restaurer(id_champ)
        return jsonify({"message": "Champ rétabli dans le formulaire."})
    return _executer(action)


@app.put("/api/reglages-champs/<type_document>/<cle>")
@gestion_champs_requise
def regler_champ(type_document, cle):
    """Champ d'origine : nouveau nom affiché, obligatoire ou non, retiré (masque=true) ou remis."""
    d = request.get_json(silent=True) or {}
    return _executer(lambda: jsonify(champs_personnalises.regler(type_document, cle, d, g.utilisateur)))


@app.delete("/api/reglages-champs/<type_document>/<cle>")
@gestion_champs_requise
def retablir_champ(type_document, cle):
    def action():
        champs_personnalises.retablir(type_document, cle)
        return jsonify({"message": "Champ remis comme à l'origine."})
    return _executer(action)


# ---------------------------------------------------------------------------- analyse d'une image

def _garder_derniere_analyse(image, type_document, elements, champs):
    """
    Diagnostic (SAA_DIAGNOSTIC=1 seulement) : garde la dernière analyse (image + texte lu) dans
    backend/derniere_analyse/, pour comprendre une erreur de lecture. Le fichier est remplacé à chaque analyse
    et n'est jamais mis dans git. Désactivé par défaut : aucun document n'est conservé sur le serveur.
    """
    if not GARDER_DERNIERE_ANALYSE:
        return
    try:
        os.makedirs(DOSSIER_DIAGNOSTIC, exist_ok=True)
        cv2.imwrite(os.path.join(DOSSIER_DIAGNOSTIC, "image.jpg"), image)
        with open(os.path.join(DOSSIER_DIAGNOSTIC, "ocr.json"), "w", encoding="utf-8") as f:
            json.dump({"type_document": type_document, "champs": champs, "elements": elements},
                      f, ensure_ascii=False, indent=1)
    except Exception as e:
        print("[diagnostic] impossible d'enregistrer la dernière analyse :", repr(e))


@app.post("/api/analyser")
@connexion_requise
def analyser():
    type_document = request.form.get("type_document")
    if type_document not in TYPES:
        return _erreur("Choisissez le type de document : carte grise ou permis.")
    fichier = request.files.get("image")
    if fichier is None or not fichier.filename:
        return _erreur("Aucun fichier reçu.")
    try:
        rotation = int(request.form.get("rotation", 0)) % 360
    except ValueError:
        rotation = 0

    debut = time.time()
    octets = fichier.read()
    # Formats acceptés : JPG / JPEG / PNG seulement (on vérifie le contenu réel, pas seulement le nom)
    if not (octets.startswith(b"\xff\xd8\xff") or octets.startswith(b"\x89PNG\r\n\x1a\n")):
        return _erreur("Format non pris en charge : choisissez une image JPG, JPEG ou PNG.", 415)
    try:
        image = ocr.ouvrir_image(octets, rotation)
    except ValueError as e:
        return _erreur(str(e))
    elements, relire = ocr.analyser_image(image)
    if not elements:
        return _erreur("Document non valide : aucun texte n'a été trouvé sur l'image. "
                       "Veuillez choisir un autre document (photo nette et bien éclairée).", 422)
    # Le document importé est-il bien du type choisi ? Sinon : refus, pas de formulaire
    probleme = verifier_document(elements, type_document)
    if probleme:
        print(f"[analyse] refusé ({type_document}) : {probleme}")
        return _erreur(probleme, 422)

    champs = TYPES[type_document](elements, relire)
    # Après l'OCR : les valeurs lues en arabe sont converties en caractères latins (français) ;
    # le texte arabe d'origine reste joint à chaque champ ('original') pour la vérification
    champs = champs_en_francais(champs, type_document)

    avertissement = None
    if sum(1 for c in champs.values() if c["valeur"]) <= 2:
        avertissement = ("Très peu d'informations ont été reconnues. Essayez avec une photo plus nette, "
                         "prise de face, bien éclairée et où le document remplit l'image.")
    if type_document == "carte_grise":
        champs["wilaya"] = _wilaya_deduite(champs.get("ville") or {})

    _garder_derniere_analyse(image, type_document, elements, champs)
    print(f"[analyse] {type_document} : {len(elements)} textes, "
          f"{sum(1 for c in champs.values() if c['valeur'])} champs trouvés en {time.time() - debut:.1f} s")
    reponse = {
        "type_document": type_document,
        "champs": champs,
        "avertissement": avertissement,
        "duree_secondes": round(time.time() - debut, 1),
        "texte_brut": [{"texte": e["texte"], "confiance": e["confiance"]} for e in elements],
    }
    return jsonify(reponse)


# ---------------------------------------------------------------------------- dossiers

@app.post("/api/enregistrer")
@connexion_requise
def enregistrer():
    corps = request.get_json(silent=True) or {}
    type_document = corps.get("type_document")
    donnees = corps.get("donnees") or {}
    if type_document not in TYPES:
        return _erreur("Type de document inconnu.")

    def action():
        if type_document == "carte_grise":
            ids = base_donnees.enregistrer_carte_grise(donnees, g.utilisateur)
            message = f"Assuré n° {ids['code_assure']} et véhicule n° {ids['id_vehicule']} enregistrés."
        else:
            ids = base_donnees.enregistrer_permis(donnees, g.utilisateur)
            message = f"Conducteur n° {ids['id_conducteur']} enregistré."
        return jsonify({"message": message, **ids})
    return _executer(action)


@app.get("/api/enregistrements/<type_document>/<int:identifiant>")
@connexion_requise
def lire_enregistrement(type_document, identifiant):
    """Un dossier complet, avec les mêmes noms de champs que le formulaire (pour le vérifier / modifier)."""
    if type_document not in TYPES:
        return _erreur("Type de document inconnu.")

    def action():
        donnees = base_donnees.lire(type_document, identifiant)
        if donnees is None:
            return _erreur("Enregistrement introuvable.", 404)
        return jsonify({"donnees": donnees})
    return _executer(action)


@app.put("/api/enregistrements/<type_document>/<int:identifiant>")
@connexion_requise
def modifier_enregistrement(type_document, identifiant):
    if type_document not in TYPES:
        return _erreur("Type de document inconnu.")
    corps = request.get_json(silent=True) or {}
    donnees = corps.get("donnees") or {}

    def action():
        if not base_donnees.modifier(type_document, identifiant, donnees, g.utilisateur, corps.get("version")):
            return _erreur("Enregistrement introuvable.", 404)
        return jsonify({"message": "Modifications enregistrées."})
    return _executer(action)


@app.get("/api/enregistrements")
@connexion_requise
def enregistrements():
    type_document = request.args.get("type", "carte_grise")
    if type_document not in TYPES:
        return _erreur("Type de document inconnu.")
    try:
        return jsonify(base_donnees.derniers_enregistrements(type_document))
    except Exception as e:
        print("[erreur BDD]", repr(e))
        return _erreur("Impossible de lire la base de données.", 500)


@app.delete("/api/enregistrements/<type_document>/<int:identifiant>")
@admin_requis
def supprimer(type_document, identifiant):
    if type_document not in TYPES:
        return _erreur("Type de document inconnu.")
    if not base_donnees.supprimer(type_document, identifiant):
        return _erreur("Enregistrement introuvable.", 404)
    return jsonify({"message": "Enregistrement supprimé."})


@app.get("/api/conducteurs")
@connexion_requise
def conducteurs():
    return _executer(lambda: jsonify(base_donnees.liste_conducteurs()))


# ---------------------------------------------------------------------------- wilayas

def _wilaya_deduite(ville):
    """Champ « Wilaya » proposé à partir de la ville lue (jamais deviné : vide si la ville est ambiguë)."""
    trouve = lieux.wilaya_de_ville(ville.get("valeur", ""))
    confiance = min(ville.get("confiance", 0), 0.9) if trouve["wilaya"] else 0.0
    return {"valeur": trouve["wilaya"], "confiance": round(confiance, 2), "methode": "déduite de la ville",
            "deduite": True, "choix_possibles": trouve["choix"]}


@app.get("/api/wilayas")
@connexion_requise
def wilayas():
    """Les 58 wilayas (« 16 - Alger ») ; avec ?ville=... : la wilaya de cette ville et les choix possibles."""
    if "ville" in request.args:
        return jsonify(lieux.wilaya_de_ville(request.args.get("ville", "")[:200]))
    return jsonify(lieux.LISTE_WILAYAS)


# ---------------------------------------------------------------------------- exports CSV

def _telechargement(nom_fichier, contenu, type_mime):
    """Envoie le fichier au navigateur (rien n'est gardé sur le serveur : il peut contenir des données personnelles)."""
    return Response(contenu, mimetype=type_mime, headers={
        "Content-Disposition": f"attachment; filename=\"{nom_fichier}\"; filename*=UTF-8''{quote(nom_fichier)}",
        "Cache-Control": "no-store"})


def _envoyer_csv(nom_fichier, contenu):
    """CSV en UTF-8 avec BOM (Excel affiche correctement l'arabe et les accents), séparateur « ; »."""
    return _telechargement(nom_fichier, "\ufeff" + contenu, "text/csv; charset=utf-8")


@app.get("/api/export/<type_document>")
@connexion_requise
def exporter_csv(type_document):
    """CSV de l'application : assurés + véhicules, ou conducteurs (permis)."""
    if type_document not in TYPES:
        return _erreur("Type de document inconnu.")
    return _executer(lambda: _envoyer_csv(*base_donnees.exporter_csv(type_document)))


@app.get("/api/export-reference/<table>")
@connexion_requise
def exporter_reference(table):
    """
    Tables de référence : assures.csv, vehicules.csv (colonnes exactes, dans l'ordre, + champs personnalisés),
    ou zip = les deux fichiers lus au même instant dans une archive.
    """
    if table == "zip":
        return _executer(lambda: _telechargement(*tables_reference.exporter_zip(), "application/zip"))
    if table not in ("assure", "vehicule"):
        return _erreur("Table inconnue.")
    return _executer(lambda: _envoyer_csv(*tables_reference.exporter(table)))


@app.get("/api/etat")
def etat():
    return jsonify({"bdd": etat_bdd})


@app.after_request
def entetes_securite(reponse):
    """En-têtes de sécurité envoyés avec chaque réponse."""
    reponse.headers.setdefault("X-Content-Type-Options", "nosniff")       # pas d'interprétation des fichiers
    reponse.headers.setdefault("X-Frame-Options", "DENY")                 # pas d'affichage dans un autre site
    reponse.headers.setdefault("Referrer-Policy", "no-referrer")          # le lien de réinitialisation ne fuit pas
    if request.path.startswith("/api/"):
        reponse.headers.setdefault("Cache-Control", "no-store")           # données personnelles : jamais en cache
    return reponse


@app.errorhandler(413)
def trop_gros(_e):
    return _erreur(f"Fichier trop lourd ({TAILLE_MAX_IMAGE_MO} Mo maximum).", 413)


# ---------------------------------------------------------------------------- interface React (dossier frontend/dist)

@app.get("/")
@app.get("/<path:chemin>")
def interface(chemin="index.html"):
    if not os.path.isdir(DOSSIER_INTERFACE):
        return ("Interface non construite. Lancez : cd frontend  puis  npm install  puis  npm run build", 404)
    if chemin.startswith("api/"):
        return _erreur("Route inconnue.", 404)
    if not os.path.isfile(os.path.join(DOSSIER_INTERFACE, chemin)):
        chemin = "index.html"
    return send_from_directory(DOSSIER_INTERFACE, chemin)


def _port_deja_utilise(port):
    """Vrai si un autre programme (souvent une ancienne fenêtre de l'application) utilise déjà le port."""
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", port)) == 0


def initialiser_base():
    try:
        base_donnees.initialiser()
        etat_bdd.update(ok=True, message="Base de données prête.")
        return True
    except Exception as e:
        etat_bdd.update(ok=False, message="PostgreSQL inaccessible : vérifiez qu'il est démarré et les réglages "
                                          "SAA_BDD_* du fichier .env. L'analyse fonctionne, l'enregistrement non.")
        print("    ERREUR :", repr(e))
        return False


def _adresses_reseau():
    """Adresses IP de ce serveur sur le réseau local (celles que les employés tapent dans leur navigateur)."""
    import socket
    adresses = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            if not info[4][0].startswith("127."):
                adresses.add(info[4][0])
    except OSError:
        pass
    return sorted(adresses)


def demarrer():
    if _port_deja_utilise(PORT_SERVEUR):
        print("=" * 70)
        print(f" L'application est DÉJÀ OUVERTE dans une autre fenêtre (port {PORT_SERVEUR}).")
        print(" Fermez toutes les fenêtres noires de l'application (ou redémarrez l'ordinateur),")
        print(" puis relancez l'application pour utiliser la dernière version.")
        print("=" * 70)
        sys.exit(1)
    print("1/2 Connexion à PostgreSQL...")
    if initialiser_base():
        print(f"    OK : base '{base_donnees.BDD['dbname']}' prête.")
    if "--chargement-differe" in sys.argv:
        print("2/2 Modèles OCR : chargés à la première analyse.")
    else:
        print("2/2 Chargement d'EasyOCR (français + arabe)...")
        ocr.charger_lecteurs()
        # Lecteur PaddleOCR (relectures ciblées) et échauffement des modèles : en arrière-plan,
        # sans retarder le démarrage (la 1re analyse est ainsi aussi rapide que les suivantes)
        threading.Thread(target=ocr.charger_lecteur_arabe_precis, daemon=True).start()
        threading.Thread(target=ocr.echauffer, daemon=True).start()

    local = f"http://127.0.0.1:{PORT_SERVEUR}"
    print(f"\n==> Application prête : {local}")
    if HOTE_SERVEUR in ("0.0.0.0", "::"):
        for ip in _adresses_reseau():
            print(f"    depuis les autres ordinateurs / téléphones du réseau : http://{ip}:{PORT_SERVEUR}")
    print(f"    adresse publique configurée (liens des e-mails) : {URL_PUBLIQUE}")
    print("    (Ctrl+C pour arrêter)\n")
    if "--sans-navigateur" not in sys.argv:
        threading.Timer(1.5, webbrowser.open, [local]).start()
    try:
        from waitress import serve
    except ImportError:  # serveur de production absent : serveur intégré de Flask (usage local seulement)
        print("[attention] Waitress n'est pas installé : pip install -r requirements.txt")
        app.run(host=HOTE_SERVEUR, port=PORT_SERVEUR, debug=False, threaded=True)
        return
    # Waitress : serveur de production, plusieurs employés en même temps (NB_FILS_SERVEUR requêtes à la fois).
    # Les analyses OCR passent une par une (mémoire) ; tout le reste (dossiers, exports...) continue en parallèle.
    serve(app, host=HOTE_SERVEUR, port=PORT_SERVEUR, threads=NB_FILS_SERVEUR, channel_timeout=600,
          ident="SAA-OCR", clear_untrusted_proxy_headers=True)


if __name__ == "__main__":
    demarrer()
