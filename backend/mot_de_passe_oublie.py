"""
Mot de passe oublié : réinitialisation par un lien envoyé par e-mail.

  1. L'employé saisit son adresse e-mail. Réponse TOUJOURS identique, que le compte existe ou non
     (on ne révèle pas quelles adresses ont un compte).
  2. Si le compte existe et est actif : un lien aléatoire (256 bits) lui est envoyé par e-mail. Seule son
     empreinte SHA-256 est enregistrée : même avec une copie de la base, on ne peut pas reconstituer le lien.
  3. Le lien expire (30 minutes par défaut, SAA_DUREE_LIEN_MINUTES) et ne sert qu'UNE fois ; une nouvelle
     demande annule les liens précédents.
  4. Le nouveau mot de passe est haché (jamais enregistré ni envoyé en clair) ; les sessions ouvertes avec
     l'ancien mot de passe sont fermées (voir auth.empreinte_mot_de_passe).
  Anti-abus : au plus 3 demandes par adresse e-mail et 10 par adresse IP par heure.
"""
import hashlib
import secrets
import smtplib
import ssl
import threading
from email.message import EmailMessage
from email.utils import formataddr

from werkzeug.security import generate_password_hash

import auth
from config import DUREE_LIEN_REINITIALISATION_MIN, SMTP, URL_PUBLIQUE

DEMANDES_MAX_PAR_EMAIL = 3
DEMANDES_MAX_PAR_IP = 10
FENETRE_MINUTES = 60
MESSAGE_ENVOYE = ("Si un compte actif correspond à cette adresse, un e-mail contenant un lien de réinitialisation "
                  "vient d'être envoyé. Le lien est valable {duree} minutes et ne peut servir qu'une fois. "
                  "Pensez à regarder dans les courriers indésirables.")


class TropDeDemandes(Exception):
    """Limite anti-abus atteinte."""


def smtp_configure():
    return bool(SMTP["hote"] and SMTP["expediteur"])


def _empreinte(jeton):
    return hashlib.sha256(jeton.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------- anti-abus

def compter_tentatives(nature, cle, minutes):
    return auth._requete("SELECT COUNT(*) AS n FROM tentative WHERE nature = %s AND cle = %s "
                         "AND date > NOW() - make_interval(mins => %s)", (nature, cle, minutes), une=True)["n"]


def noter_tentative(nature, cle):
    auth._requete("INSERT INTO tentative (nature, cle) VALUES (%s, %s)", (nature, cle))
    # ménage : on ne garde que le dernier jour
    auth._requete("DELETE FROM tentative WHERE date < NOW() - INTERVAL '1 day'")


# ---------------------------------------------------------------------------- envoi de l'e-mail

def envoyer_email(destinataire, sujet, texte, html):
    """Envoie un e-mail par le serveur SMTP configuré dans .env (STARTTLS, SSL ou sans chiffrement)."""
    message = EmailMessage()
    message["Subject"] = sujet
    message["From"] = formataddr((SMTP["nom_expediteur"], SMTP["expediteur"]))
    message["To"] = destinataire
    message.set_content(texte)
    message.add_alternative(html, subtype="html")
    contexte = ssl.create_default_context()
    if SMTP["securite"] == "ssl":
        serveur = smtplib.SMTP_SSL(SMTP["hote"], SMTP["port"], timeout=20, context=contexte)
    else:
        serveur = smtplib.SMTP(SMTP["hote"], SMTP["port"], timeout=20)
    with serveur:
        if SMTP["securite"] == "starttls":
            serveur.starttls(context=contexte)
        if SMTP["utilisateur"]:
            serveur.login(SMTP["utilisateur"], SMTP["mot_de_passe"])
        serveur.send_message(message)


def _envoyer_lien(compte, lien):
    nom = compte["nom_complet"]
    texte = (f"Bonjour {nom},\n\n"
             "Une réinitialisation du mot de passe de votre compte sur la plateforme de saisie des documents "
             "SAA a été demandée.\n\n"
             f"Pour choisir un nouveau mot de passe, ouvrez ce lien (valable {DUREE_LIEN_REINITIALISATION_MIN} "
             f"minutes, utilisable une seule fois) :\n{lien}\n\n"
             "Si vous n'êtes pas à l'origine de cette demande, ignorez cet e-mail : votre mot de passe actuel "
             "reste valable.\n\nSAA Assurance")
    html = (f"<p>Bonjour {nom},</p>"
            "<p>Une réinitialisation du mot de passe de votre compte sur la plateforme de saisie des documents "
            "SAA a été demandée.</p>"
            f"<p><a href=\"{lien}\" style=\"display:inline-block;padding:10px 18px;background:#111827;color:#fff;"
            "text-decoration:none;border-radius:6px\">Choisir un nouveau mot de passe</a></p>"
            f"<p>Ce lien est valable {DUREE_LIEN_REINITIALISATION_MIN} minutes et ne peut servir qu'une fois.</p>"
            "<p>Si vous n'êtes pas à l'origine de cette demande, ignorez cet e-mail : votre mot de passe actuel "
            "reste valable.</p><p>SAA Assurance</p>")
    try:
        envoyer_email(compte["identifiant"], "Réinitialisation de votre mot de passe - SAA", texte, html)
        print(f"[mot de passe oublié] lien envoyé au compte n° {compte['id_utilisateur']}")
    except Exception as e:  # le serveur e-mail ne répond pas : visible dans le journal du serveur
        print(f"[mot de passe oublié] ÉCHEC de l'envoi de l'e-mail : {e!r}")


# ---------------------------------------------------------------------------- étapes

def demander(email, adresse_ip):
    """Étape 1 : renvoie le message de confirmation (identique que le compte existe ou non)."""
    email = auth.normaliser_email(email)
    auth._verifier_email(email)
    if (compter_tentatives("reinitialisation", "email:" + email, FENETRE_MINUTES) >= DEMANDES_MAX_PAR_EMAIL
            or compter_tentatives("reinitialisation", "ip:" + adresse_ip, FENETRE_MINUTES) >= DEMANDES_MAX_PAR_IP):
        raise TropDeDemandes("Trop de demandes de réinitialisation. Réessayez dans une heure.")
    noter_tentative("reinitialisation", "email:" + email)
    noter_tentative("reinitialisation", "ip:" + adresse_ip)

    compte = auth._requete("SELECT * FROM utilisateur WHERE LOWER(identifiant) = %s", (email,), une=True)
    if compte and compte["actif"]:
        jeton = secrets.token_urlsafe(32)
        # une nouvelle demande annule les liens précédents encore valables
        auth._requete("UPDATE reinitialisation_mot_de_passe SET date_utilisation = NOW() "
                      "WHERE id_utilisateur = %s AND date_utilisation IS NULL", (compte["id_utilisateur"],))
        auth._requete("""INSERT INTO reinitialisation_mot_de_passe (id_utilisateur, jeton_hache, date_expiration, adresse_ip)
                         VALUES (%s, %s, NOW() + make_interval(mins => %s), %s)""",
                      (compte["id_utilisateur"], _empreinte(jeton), DUREE_LIEN_REINITIALISATION_MIN, adresse_ip[:45]))
        lien = f"{URL_PUBLIQUE}/?reinitialisation={jeton}"
        # envoi en arrière-plan : la réponse arrive aussi vite que pour une adresse inconnue
        threading.Thread(target=_envoyer_lien, args=(compte, lien), daemon=True).start()
    return MESSAGE_ENVOYE.format(duree=DUREE_LIEN_REINITIALISATION_MIN)


def _demande_valable(jeton):
    if not jeton or len(jeton) > 200:
        return None
    return auth._requete("""SELECT r.*, u.actif FROM reinitialisation_mot_de_passe r
                            JOIN utilisateur u ON u.id_utilisateur = r.id_utilisateur
                            WHERE r.jeton_hache = %s AND r.date_utilisation IS NULL AND r.date_expiration > NOW()
                              AND u.actif""", (_empreinte(jeton),), une=True)


def lien_valable(jeton):
    return _demande_valable(jeton) is not None


def reinitialiser(jeton, mot_de_passe):
    """Étape 3 : enregistre le nouveau mot de passe (haché) si le lien est valable ; le lien est alors consommé."""
    if len(mot_de_passe or "") < auth.LONGUEUR_MIN_MOT_DE_PASSE:
        raise auth.ErreurCompte(f"Le mot de passe doit faire au moins {auth.LONGUEUR_MIN_MOT_DE_PASSE} caractères.")
    conn = auth.base_donnees.connexion()
    try:
        with conn, conn.cursor() as cur:
            # consommé dans la même requête que la vérification : deux clics simultanés ne peuvent pas servir
            cur.execute("""UPDATE reinitialisation_mot_de_passe r SET date_utilisation = NOW()
                           FROM utilisateur u
                           WHERE r.jeton_hache = %s AND r.date_utilisation IS NULL AND r.date_expiration > NOW()
                             AND u.id_utilisateur = r.id_utilisateur AND u.actif
                           RETURNING r.id_utilisateur""", (_empreinte(jeton or ""),))
            ligne = cur.fetchone()
            if not ligne:
                raise auth.ErreurCompte("Ce lien n'est plus valable (déjà utilisé ou expiré). "
                                        "Faites une nouvelle demande depuis la page de connexion.")
            cur.execute("UPDATE utilisateur SET mot_de_passe_hache = %s WHERE id_utilisateur = %s",
                        (generate_password_hash(mot_de_passe), ligne[0]))
            cur.execute("UPDATE reinitialisation_mot_de_passe SET date_utilisation = NOW() "
                        "WHERE id_utilisateur = %s AND date_utilisation IS NULL", (ligne[0],))
            cur.execute("DELETE FROM tentative WHERE nature = 'connexion' AND cle = "
                        "(SELECT 'email:' || LOWER(identifiant) FROM utilisateur WHERE id_utilisateur = %s)", (ligne[0],))
    finally:
        conn.close()
    return True
