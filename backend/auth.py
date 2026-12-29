"""
Comptes et permissions.

  - Deux rôles : « admin » (accès complet, gestion des comptes et des champs) et « employe ».
  - Mots de passe HACHÉS (werkzeug, fourni avec Flask) : le mot de passe en clair n'est jamais enregistré.
  - Session : cookie signé par une clé secrète propre à cette installation (SAA_CLE_SECRETE ou cle_secrete.txt).
    Un changement de mot de passe ferme les sessions ouvertes avec l'ancien.
  - Anti-abus : connexion bloquée 15 minutes après 5 échecs pour une adresse e-mail (20 pour une adresse IP).
  - À chaque requête, le compte est relu dans la base : un compte désactivé perd l'accès immédiatement.
  - Au tout premier lancement (aucun compte), l'interface propose de créer le compte administrateur.
"""
import hashlib
import os
import re
import secrets
from functools import wraps

from flask import g, jsonify, session
from psycopg2.extras import RealDictCursor
from werkzeug.security import check_password_hash, generate_password_hash

import base_donnees

DOSSIER = os.path.dirname(os.path.abspath(__file__))
LONGUEUR_MIN_MOT_DE_PASSE = 8


class ErreurCompte(Exception):
    """Erreur de saisie sur un compte (message affiché à l'utilisateur)."""


def cle_secrete():
    """Clé qui signe les cookies de session : SAA_CLE_SECRETE (.env), sinon créée une fois dans
    backend/cle_secrete.txt (fichier propre à l'installation, jamais mis dans git)."""
    from config import CLE_SECRETE
    if CLE_SECRETE:
        return CLE_SECRETE
    chemin = os.path.join(DOSSIER, "cle_secrete.txt")
    if not os.path.exists(chemin):
        with open(chemin, "w", encoding="utf-8") as f:
            f.write(secrets.token_hex(32))
    with open(chemin, encoding="utf-8") as f:
        return f.read().strip()


# ---------------------------------------------------------------------------- accès à la table

def _requete(sql, parametres=(), une=False, ecriture=False):
    conn = base_donnees.connexion()
    try:
        with conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql, parametres)
            if cur.description is None:
                return None
            return cur.fetchone() if une else cur.fetchall()
    finally:
        conn.close()


def _public(u):
    """Ce que l'interface peut voir d'un compte (jamais le mot de passe haché)."""
    if not u:
        return None
    return {
        "id": u["id_utilisateur"], "identifiant": u["identifiant"], "nom_complet": u["nom_complet"],
        "role": u["role"], "actif": u["actif"],
        # droit de modifier les champs des formulaires : toujours pour l'administrateur, sur autorisation pour l'employé
        "peut_gerer_champs": u["role"] == "admin" or bool(u.get("peut_gerer_champs")),
        "date_creation": u["date_creation"].isoformat(sep=" ", timespec="minutes") if u.get("date_creation") else None,
        "derniere_connexion": (u["derniere_connexion"].isoformat(sep=" ", timespec="minutes")
                               if u.get("derniere_connexion") else None),
    }


def installation_necessaire():
    return _requete("SELECT COUNT(*) AS n FROM utilisateur", une=True)["n"] == 0


FORMAT_EMAIL = re.compile(r"[A-Za-z0-9._%+'-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")


def normaliser_email(email):
    """L'identifiant de connexion est l'adresse e-mail, sans espaces et en minuscules."""
    return (email or "").strip().lower()


def _verifier_email(email):
    if len(email) > 254 or not FORMAT_EMAIL.fullmatch(email):
        raise ErreurCompte("Adresse e-mail invalide : l'identifiant doit être une adresse e-mail (ex. nom@exemple.com).")


def _verifier_saisie(nom_complet, mot_de_passe, mot_de_passe_obligatoire=True):
    if not (nom_complet or "").strip():
        raise ErreurCompte("Le nom complet est obligatoire.")
    if mot_de_passe_obligatoire or mot_de_passe:
        if len(mot_de_passe or "") < LONGUEUR_MIN_MOT_DE_PASSE:
            raise ErreurCompte(f"Le mot de passe doit faire au moins {LONGUEUR_MIN_MOT_DE_PASSE} caractères.")


def creer_compte(identifiant, nom_complet, mot_de_passe, role, peut_gerer_champs=False):
    identifiant = normaliser_email(identifiant)
    _verifier_email(identifiant)
    _verifier_saisie(nom_complet, mot_de_passe)
    if role not in ("admin", "employe"):
        raise ErreurCompte("Rôle inconnu.")
    if _requete("SELECT 1 FROM utilisateur WHERE LOWER(identifiant) = LOWER(%s)", (identifiant,), une=True):
        raise ErreurCompte(f"L'adresse e-mail « {identifiant} » est déjà utilisée par un autre compte.")
    return _public(_requete(
        """INSERT INTO utilisateur (identifiant, nom_complet, mot_de_passe_hache, role, peut_gerer_champs)
           VALUES (%s, %s, %s, %s, %s) RETURNING *""",
        (identifiant, nom_complet.strip(), generate_password_hash(mot_de_passe), role, bool(peut_gerer_champs)),
        une=True))


def modifier_compte(id_utilisateur, nom_complet=None, mot_de_passe=None, actif=None, role=None, par=None,
                    peut_gerer_champs=None):
    compte = _requete("SELECT * FROM utilisateur WHERE id_utilisateur = %s", (id_utilisateur,), une=True)
    if not compte:
        raise ErreurCompte("Compte introuvable.")
    _verifier_saisie(nom_complet if nom_complet is not None else compte["nom_complet"],
                     mot_de_passe, mot_de_passe_obligatoire=False)
    if par and par["id_utilisateur"] == id_utilisateur and (actif is False or (role and role != "admin")):
        raise ErreurCompte("Vous ne pouvez pas désactiver votre propre compte ni retirer votre rôle d'administrateur.")
    if role is not None and role not in ("admin", "employe"):
        raise ErreurCompte("Rôle inconnu.")
    champs, valeurs = [], []
    if nom_complet is not None:
        champs.append("nom_complet = %s"); valeurs.append(nom_complet.strip())
    if mot_de_passe:
        champs.append("mot_de_passe_hache = %s"); valeurs.append(generate_password_hash(mot_de_passe))
    if actif is not None:
        champs.append("actif = %s"); valeurs.append(bool(actif))
    if role is not None:
        champs.append("role = %s"); valeurs.append(role)
    if peut_gerer_champs is not None:
        champs.append("peut_gerer_champs = %s"); valeurs.append(bool(peut_gerer_champs))
    if champs:
        _requete(f"UPDATE utilisateur SET {', '.join(champs)} WHERE id_utilisateur = %s", (*valeurs, id_utilisateur))
    return _public(_requete("SELECT * FROM utilisateur WHERE id_utilisateur = %s", (id_utilisateur,), une=True))


def lister_comptes():
    return [_public(u) for u in _requete("SELECT * FROM utilisateur ORDER BY role, identifiant")]


# Anti-abus : après trop d'échecs, la connexion est bloquée 15 minutes (par adresse e-mail et par adresse IP)
ECHECS_MAX_PAR_EMAIL = 5
ECHECS_MAX_PAR_IP = 20
BLOCAGE_MINUTES = 15


class TropDeTentatives(Exception):
    """Trop d'échecs de connexion récents."""


def verifier_connexion(identifiant, mot_de_passe, adresse_ip="?"):
    """Renvoie le compte si l'identifiant et le mot de passe sont bons et le compte actif, sinon None."""
    from mot_de_passe_oublie import compter_tentatives, noter_tentative
    email = normaliser_email(identifiant)
    if (compter_tentatives("connexion", "email:" + email, BLOCAGE_MINUTES) >= ECHECS_MAX_PAR_EMAIL
            or compter_tentatives("connexion", "ip:" + adresse_ip, BLOCAGE_MINUTES) >= ECHECS_MAX_PAR_IP):
        raise TropDeTentatives(f"Trop de tentatives de connexion. Réessayez dans {BLOCAGE_MINUTES} minutes, "
                               "ou utilisez « Mot de passe oublié ? ».")
    compte = _requete("SELECT * FROM utilisateur WHERE LOWER(identifiant) = LOWER(%s)", (email,), une=True)
    if not compte or not check_password_hash(compte["mot_de_passe_hache"], mot_de_passe or ""):
        noter_tentative("connexion", "email:" + email)
        noter_tentative("connexion", "ip:" + adresse_ip)
        return None
    _requete("DELETE FROM tentative WHERE nature = 'connexion' AND cle = %s", ("email:" + email,))
    if not compte["actif"]:
        raise ErreurCompte("Ce compte est désactivé. Contactez l'administrateur.")
    _requete("UPDATE utilisateur SET derniere_connexion = NOW() WHERE id_utilisateur = %s", (compte["id_utilisateur"],))
    return compte


def empreinte_mot_de_passe(compte):
    """
    Petite empreinte du mot de passe haché, gardée dans la session : si le mot de passe change (réinitialisation,
    modification par l'administrateur), les sessions ouvertes avec l'ancien mot de passe sont fermées.
    """
    return hashlib.sha256(compte["mot_de_passe_hache"].encode("utf-8")).hexdigest()[:16]


def ouvrir_session(compte):
    session.clear()
    session.permanent = True
    session["id_utilisateur"] = compte["id_utilisateur"]
    session["empreinte"] = empreinte_mot_de_passe(compte)


def utilisateur_connecte():
    """Compte de la session en cours, relu dans la base (None si non connecté, désactivé ou mot de passe changé)."""
    identifiant = session.get("id_utilisateur")
    if not identifiant:
        return None
    compte = _requete("SELECT * FROM utilisateur WHERE id_utilisateur = %s", (identifiant,), une=True)
    if not compte or not compte["actif"] or session.get("empreinte") != empreinte_mot_de_passe(compte):
        session.clear()
        return None
    return compte


# ---------------------------------------------------------------------------- protections des routes

def connexion_requise(fonction):
    """Route réservée aux personnes connectées (employé ou administrateur)."""
    @wraps(fonction)
    def protegee(*args, **kwargs):
        g.utilisateur = utilisateur_connecte()
        if not g.utilisateur:
            return jsonify({"erreur": "Veuillez vous connecter.", "connexion_requise": True}), 401
        return fonction(*args, **kwargs)
    return protegee


def admin_requis(fonction):
    """Route réservée à l'administrateur."""
    @wraps(fonction)
    def protegee(*args, **kwargs):
        g.utilisateur = utilisateur_connecte()
        if not g.utilisateur:
            return jsonify({"erreur": "Veuillez vous connecter.", "connexion_requise": True}), 401
        if g.utilisateur["role"] != "admin":
            return jsonify({"erreur": "Action réservée à l'administrateur."}), 403
        return fonction(*args, **kwargs)
    return protegee


def peut_gerer_champs(compte):
    return bool(compte) and (compte["role"] == "admin" or bool(compte.get("peut_gerer_champs")))


def gestion_champs_requise(fonction):
    """Modifier les champs des formulaires : administrateur, ou employé autorisé par l'administrateur."""
    @wraps(fonction)
    def protegee(*args, **kwargs):
        g.utilisateur = utilisateur_connecte()
        if not g.utilisateur:
            return jsonify({"erreur": "Veuillez vous connecter.", "connexion_requise": True}), 401
        if not peut_gerer_champs(g.utilisateur):
            return jsonify({"erreur": "Vous n'avez pas l'autorisation de modifier les champs. "
                                      "Demandez-la à l'administrateur."}), 403
        return fonction(*args, **kwargs)
    return protegee


def public(compte):
    return _public(compte)
