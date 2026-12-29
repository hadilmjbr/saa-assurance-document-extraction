"""
Création d'un compte administrateur en ligne de commande (sur le serveur).

À utiliser :
  - pour créer le PREMIER administrateur lors de l'installation chez SAA ;
  - ou pour retrouver l'accès si plus aucun administrateur ne peut se connecter.

Lancer, depuis le dossier de l'application :
    venv\\Scripts\\python.exe backend\\creer_admin.py

Le programme demande l'adresse e-mail, le nom complet et le mot de passe (saisi sans affichage).
Si l'adresse existe déjà, il propose de redonner le rôle administrateur à ce compte, de le réactiver
et de changer son mot de passe. Le mot de passe est enregistré haché, jamais en clair.
"""
import getpass
import sys

sys.stdout.reconfigure(encoding="utf-8")

import auth  # noqa: E402
import base_donnees  # noqa: E402


def demander(question):
    valeur = input(question).strip()
    if not valeur:
        print("Saisie vide : opération annulée.")
        sys.exit(1)
    return valeur


def demander_mot_de_passe():
    while True:
        mdp = getpass.getpass("Mot de passe (8 caractères minimum, rien ne s'affiche) : ")
        if len(mdp) < 8:
            print("  Trop court : 8 caractères minimum.")
            continue
        if getpass.getpass("Confirmez le mot de passe : ") != mdp:
            print("  Les deux saisies sont différentes, recommencez.")
            continue
        return mdp


def main():
    print("=== Création d'un compte administrateur SAA ===")
    try:
        base_donnees.initialiser()  # crée la base et les tables si besoin
    except Exception as e:
        print("Base de données inaccessible : vérifiez que PostgreSQL est démarré et les réglages SAA_BDD_* "
              "du fichier .env.\n  Détail :", e)
        sys.exit(1)

    email = auth.normaliser_email(demander("Adresse e-mail (identifiant de connexion) : "))
    existant = auth._requete("SELECT * FROM utilisateur WHERE LOWER(identifiant) = LOWER(%s)", (email,), une=True)
    try:
        if existant:
            print(f"Un compte existe déjà pour {email} ({existant['nom_complet']}, rôle {existant['role']}).")
            if input("Lui donner le rôle administrateur, le réactiver et changer son mot de passe ? (o/n) : ") \
                    .strip().lower() not in ("o", "oui"):
                print("Opération annulée.")
                return
            auth.modifier_compte(existant["id_utilisateur"], mot_de_passe=demander_mot_de_passe(),
                                 actif=True, role="admin")
            print(f"Compte {email} : administrateur, actif, mot de passe changé.")
        else:
            nom = demander("Nom complet : ")
            auth.creer_compte(email, nom, demander_mot_de_passe(), "admin")
            print(f"Compte administrateur créé : {email}")
    except auth.ErreurCompte as e:
        print("Erreur :", e)
        sys.exit(1)
    print("Vous pouvez maintenant vous connecter à l'application avec cette adresse et ce mot de passe.")


if __name__ == "__main__":
    main()
