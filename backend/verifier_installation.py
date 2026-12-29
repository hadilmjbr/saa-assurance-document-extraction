"""
Vérification de l'installation (à lancer sur le serveur après l'installation ou après un changement du .env).

    venv\\Scripts\\python.exe backend\\verifier_installation.py
    venv\\Scripts\\python.exe backend\\verifier_installation.py --modeles          (+ télécharge / charge les modèles OCR)
    venv\\Scripts\\python.exe backend\\verifier_installation.py --email adresse@saa.dz   (+ envoie un e-mail de test)

Affiche OK / ATTENTION / ERREUR pour : Python, bibliothèques, fichier .env, base de données, comptes
administrateurs, interface web, e-mails (SMTP), accès réseau et modèles OCR. Ne modifie aucune donnée
(seules les tables manquantes sont créées, comme au démarrage de l'application).
"""
import importlib
import os
import sys

sys.stdout.reconfigure(encoding="utf-8")

resultats = {"OK": 0, "ATTENTION": 0, "ERREUR": 0}


def ligne(etat, texte):
    resultats[etat] += 1
    print(f"  [{etat:^9}] {texte}")


def main():
    print("=== Vérification de l'installation SAA OCR ===\n")

    # ---- Python et bibliothèques
    v = sys.version_info
    ligne("OK" if (v.major, v.minor) == (3, 9) else "ATTENTION",
          f"Python {v.major}.{v.minor}.{v.micro}" + ("" if (v.major, v.minor) == (3, 9) else " (version testée : 3.9)"))
    for module, nom, obligatoire in [("flask", "Flask", True), ("waitress", "Waitress (serveur)", True),
                                     ("dotenv", "python-dotenv", True), ("psycopg2", "psycopg2 (PostgreSQL)", True),
                                     ("easyocr", "EasyOCR", True), ("torch", "PyTorch", True),
                                     ("cv2", "OpenCV", True), ("paddleocr", "PaddleOCR (arabe)", False)]:
        try:
            importlib.import_module(module)
            ligne("OK", nom)
        except Exception as e:
            ligne("ERREUR" if obligatoire else "ATTENTION", f"{nom} manquant : {e}  → pip install -r requirements.txt")

    # ---- Fichier .env
    import config
    chemin_env = os.path.join(config.RACINE, ".env")
    if os.path.isfile(chemin_env):
        ligne("OK", "Fichier .env présent")
    else:
        ligne("ERREUR", "Fichier .env absent : copiez .env.example en .env puis remplissez-le")
    if (config.BDD.get("password") or "") in ("", "a_remplacer"):
        ligne("ERREUR", "SAA_BDD_MOT_DE_PASSE n'est pas renseigné dans .env")
    if config.CLE_SECRETE:
        ligne("OK" if len(config.CLE_SECRETE) >= 32 else "ATTENTION",
              "Clé secrète des sessions (SAA_CLE_SECRETE)" + ("" if len(config.CLE_SECRETE) >= 32 else " trop courte (32 caractères minimum conseillés)"))
    else:
        ligne("OK", "Clé secrète des sessions : générée automatiquement dans backend/cle_secrete.txt")

    # ---- Base de données
    try:
        import auth
        import base_donnees
        base_donnees.initialiser()
        ligne("OK", f"Base PostgreSQL « {config.BDD['dbname']} » sur {config.BDD['host']}:{config.BDD['port']}")
        admins = auth._requete("SELECT count(*) AS n FROM utilisateur WHERE role = 'admin' AND actif", une=True)["n"]
        comptes = auth._requete("SELECT count(*) AS n FROM utilisateur", une=True)["n"]
        if admins:
            ligne("OK", f"{admins} administrateur(s) actif(s), {comptes} compte(s) au total")
        else:
            ligne("ATTENTION", "Aucun administrateur : lancez  venv\\Scripts\\python.exe backend\\creer_admin.py")
    except Exception as e:
        ligne("ERREUR", f"Base de données inaccessible (PostgreSQL démarré ? réglages SAA_BDD_* ?) : {e}")

    # ---- Interface web
    index = os.path.join(config.RACINE, "frontend", "dist", "index.html")
    ligne("OK" if os.path.isfile(index) else "ERREUR",
          "Interface web construite (frontend/dist)" if os.path.isfile(index)
          else "Interface web absente : dans frontend, lancez  npm install  puis  npm run build")

    # ---- Réseau et sécurité
    if config.HOTE_SERVEUR in ("0.0.0.0", "::"):
        ligne("OK", f"Accessible depuis le réseau (port {config.PORT_SERVEUR})")
        if "localhost" in config.URL_PUBLIQUE or "127.0.0.1" in config.URL_PUBLIQUE:
            ligne("ATTENTION", f"SAA_URL_PUBLIQUE = {config.URL_PUBLIQUE} : mettez l'adresse que tapent les employés "
                               "(sinon les liens « mot de passe oublié » ne marcheront pas depuis leurs appareils)")
        else:
            ligne("OK", f"Adresse publique : {config.URL_PUBLIQUE}")
    else:
        ligne("ATTENTION", f"SAA_HOTE = {config.HOTE_SERVEUR} : application accessible depuis ce PC seulement "
                           "(mettez 0.0.0.0 pour le réseau)")
    if config.URL_PUBLIQUE.startswith("https://") and not config.COOKIE_SECURISE:
        ligne("ATTENTION", "Adresse en HTTPS : mettez SAA_COOKIE_SECURISE=1")
    elif not config.URL_PUBLIQUE.startswith("https://"):
        ligne("ATTENTION", "Adresse en HTTP : sur un réseau interne c'est possible, HTTPS est recommandé (voir le guide)")

    # ---- E-mails
    import mot_de_passe_oublie
    if mot_de_passe_oublie.smtp_configure():
        ligne("OK", f"SMTP configuré : {config.SMTP['hote']}:{config.SMTP['port']} ({config.SMTP['securite']}), "
                    f"expéditeur {config.SMTP['expediteur']}")
        if "--email" in sys.argv:
            i = sys.argv.index("--email")
            destinataire = sys.argv[i + 1] if i + 1 < len(sys.argv) else ""
            try:
                mot_de_passe_oublie.envoyer_email(
                    destinataire, "Test SAA OCR : envoi des e-mails",
                    "Ceci est un e-mail de test de la plateforme SAA OCR. L'envoi des e-mails fonctionne.",
                    "<p>Ceci est un e-mail de test de la plateforme SAA OCR. L'envoi des e-mails fonctionne.</p>")
                ligne("OK", f"E-mail de test envoyé à {destinataire} (vérifiez la boîte de réception et les indésirables)")
            except Exception as e:
                ligne("ERREUR", f"Envoi de l'e-mail de test impossible : {e}")
    else:
        ligne("ATTENTION", "SMTP non configuré : « Mot de passe oublié » est désactivé "
                           "(un administrateur peut toujours changer un mot de passe)")

    # ---- Modèles OCR
    if "--modeles" in sys.argv:
        print("\n  Chargement des modèles OCR (téléchargés depuis Internet la première fois, environ 330 Mo)...")
        try:
            import ocr
            ocr.charger_lecteurs()
            ligne("OK", "EasyOCR : modèles français et arabe prêts")
        except Exception as e:
            ligne("ERREUR", f"EasyOCR : {e}")
        try:
            import ocr
            ocr.charger_lecteur_arabe_precis()
            if ocr._lecteur_paddle is not None:
                ligne("OK", "PaddleOCR : relecture arabe prête")
            else:
                ligne("ATTENTION", "PaddleOCR indisponible : la relecture arabe utilisera EasyOCR")
        except Exception as e:
            ligne("ATTENTION", f"PaddleOCR : {e}")
    else:
        print("\n  (Modèles OCR non vérifiés : ajoutez --modeles pour les télécharger / les charger.)")

    print(f"\nRésultat : {resultats['OK']} OK, {resultats['ATTENTION']} attention(s), {resultats['ERREUR']} erreur(s).")
    sys.stdout.flush()
    os._exit(1 if resultats["ERREUR"] else 0)  # _exit : ferme aussi le processus PaddleOCR éventuel


if __name__ == "__main__":
    main()
