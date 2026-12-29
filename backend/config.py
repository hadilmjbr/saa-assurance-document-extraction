"""
Paramètres de l'installation.

Aucun mot de passe n'est écrit dans le code : tout se règle dans le fichier `.env` placé à la racine du
projet (modèle : `.env.example`). Une variable d'environnement déjà définie a priorité sur le fichier.
"""
import os

from dotenv import load_dotenv

RACINE = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
load_dotenv(os.path.join(RACINE, ".env"))


def _texte(nom, defaut=""):
    return os.environ.get(nom, defaut).strip()


def _entier(nom, defaut):
    try:
        return int(_texte(nom, str(defaut)))
    except ValueError:
        return defaut


def _oui(nom, defaut=False):
    return _texte(nom, "1" if defaut else "0").lower() in ("1", "oui", "true", "yes")


# ---- Base de données PostgreSQL (la base est créée automatiquement au démarrage si elle n'existe pas)
BDD = {
    "host": _texte("SAA_BDD_HOTE", "localhost"),
    "port": _entier("SAA_BDD_PORT", 5432),
    "dbname": _texte("SAA_BDD_NOM", "saa_ocr"),
    "user": _texte("SAA_BDD_UTILISATEUR", "postgres"),
    "password": _texte("SAA_BDD_MOT_DE_PASSE"),
}

# ---- Serveur web
# 127.0.0.1 : accessible seulement depuis ce PC ; 0.0.0.0 : accessible depuis le réseau de l'entreprise
HOTE_SERVEUR = _texte("SAA_HOTE", "127.0.0.1")
PORT_SERVEUR = _entier("SAA_PORT", 5000)
# Adresse à laquelle les employés ouvrent l'application (utilisée dans les liens envoyés par e-mail)
URL_PUBLIQUE = _texte("SAA_URL_PUBLIQUE", f"http://localhost:{PORT_SERVEUR}").rstrip("/")
NB_FILS_SERVEUR = _entier("SAA_FILS_SERVEUR", 8)   # requêtes traitées en même temps (serveur Waitress)
# Clé qui signe les cookies de session (sinon : générée une fois dans backend/cle_secrete.txt)
CLE_SECRETE = _texte("SAA_CLE_SECRETE")
# À mettre à 1 quand l'application est servie en HTTPS (le cookie de session n'est alors envoyé qu'en HTTPS)
COOKIE_SECURISE = _oui("SAA_COOKIE_SECURISE")
# Nombre de serveurs intermédiaires (proxy HTTPS, ex. IIS / nginx) devant l'application : 0 = aucun.
# Sert à connaître la vraie adresse IP des employés (protection contre les abus).
NB_PROXYS = _entier("SAA_NB_PROXYS", 0)

# ---- Envoi des e-mails (mot de passe oublié) : serveur SMTP de l'entreprise
SMTP = {
    "hote": _texte("SAA_SMTP_HOTE"),
    "port": _entier("SAA_SMTP_PORT", 587),
    "securite": _texte("SAA_SMTP_SECURITE", "starttls").lower(),   # starttls | ssl | aucune
    "utilisateur": _texte("SAA_SMTP_UTILISATEUR"),
    "mot_de_passe": _texte("SAA_SMTP_MOT_DE_PASSE"),
    "expediteur": _texte("SAA_EMAIL_EXPEDITEUR"),
    "nom_expediteur": _texte("SAA_EMAIL_NOM_EXPEDITEUR", "SAA Assurance - Saisie des documents"),
}
DUREE_LIEN_REINITIALISATION_MIN = _entier("SAA_DUREE_LIEN_MINUTES", 30)

# ---- Documents
TAILLE_MAX_IMAGE_MO = _entier("SAA_TAILLE_MAX_IMAGE_MO", 15)
# 1 = garder la dernière image analysée dans backend/derniere_analyse/ (diagnostic) ; 0 en production
GARDER_DERNIERE_ANALYSE = _oui("SAA_DIAGNOSTIC")
