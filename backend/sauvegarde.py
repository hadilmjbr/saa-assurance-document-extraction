"""
Sauvegarde et restauration de la base de données PostgreSQL de l'application.

Lancer, depuis le dossier de l'application (ou avec sauvegarder_base.bat / restaurer_base.bat) :
    venv\\Scripts\\python.exe backend\\sauvegarde.py sauvegarder [dossier]
    venv\\Scripts\\python.exe backend\\sauvegarde.py restaurer <fichier.dump>

- sauvegarder : crée sauvegardes\\saa_ocr_AAAA-MM-JJ_HHhMM.dump (format compressé de pg_dump) ;
  toutes les tables : comptes, dossiers, champs ajoutés, réglages.
- restaurer   : remplace le contenu actuel de la base par celui de la sauvegarde (confirmation demandée).
  Arrêtez l'application avant de restaurer.

Les réglages de connexion viennent du fichier .env (SAA_BDD_*). Les outils pg_dump / pg_restore
sont cherchés dans le PATH puis dans C:\\Program Files\\PostgreSQL\\<version>\\bin.
"""
import datetime
import glob
import os
import shutil
import subprocess
import sys

sys.stdout.reconfigure(encoding="utf-8")

from config import BDD, RACINE  # noqa: E402

DOSSIER_SAUVEGARDES = os.path.join(RACINE, "sauvegardes")


def outil(nom):
    """Chemin de pg_dump / pg_restore (PATH, sinon dernière version installée de PostgreSQL)."""
    trouve = shutil.which(nom)
    if trouve:
        return trouve
    candidats = sorted(glob.glob(rf"C:\Program Files\PostgreSQL\*\bin\{nom}.exe"),
                       key=lambda p: int(p.split("\\")[-3]) if p.split("\\")[-3].isdigit() else 0)
    if candidats:
        return candidats[-1]
    print(f"Outil « {nom} » introuvable : installez PostgreSQL ou ajoutez son dossier bin au PATH.")
    sys.exit(1)


def environnement():
    env = dict(os.environ)
    env["PGPASSWORD"] = str(BDD.get("password") or "")  # jamais affiché, jamais écrit sur le disque
    return env


def connexion_args():
    return ["-h", str(BDD["host"]), "-p", str(BDD["port"]), "-U", str(BDD["user"])]


def sauvegarder(dossier=DOSSIER_SAUVEGARDES):
    os.makedirs(dossier, exist_ok=True)
    nom = f"{BDD['dbname']}_{datetime.datetime.now():%Y-%m-%d_%Hh%M}.dump"
    chemin = os.path.join(dossier, nom)
    r = subprocess.run([outil("pg_dump"), *connexion_args(), "-Fc", "-f", chemin, BDD["dbname"]],
                       env=environnement(), capture_output=True, text=True)
    if r.returncode != 0:
        print("La sauvegarde a échoué :", r.stderr.strip())
        sys.exit(1)
    print(f"Sauvegarde créée : {chemin} ({os.path.getsize(chemin) / 1024:.0f} Ko)")
    print("Copiez ce fichier sur un autre support (serveur de fichiers, disque externe) : "
          "une sauvegarde gardée sur la même machine ne protège pas d'une panne de disque.")
    return chemin


def restaurer(chemin, confirmer=True):
    if not os.path.isfile(chemin):
        print("Fichier introuvable :", chemin)
        sys.exit(1)
    if confirmer:
        print(f"ATTENTION : le contenu actuel de la base « {BDD['dbname']} » va être remplacé par {chemin}.")
        print("Arrêtez l'application avant de continuer.")
        if input("Tapez RESTAURER pour confirmer : ").strip() != "RESTAURER":
            print("Restauration annulée.")
            return False
    import base_donnees
    base_donnees.initialiser()  # la base doit exister (nouveau serveur)
    r = subprocess.run([outil("pg_restore"), *connexion_args(), "-d", BDD["dbname"], "--clean", "--if-exists",
                        "--no-owner", "--single-transaction", chemin],
                       env=environnement(), capture_output=True, text=True)
    if r.returncode != 0:
        print("La restauration a échoué (la base n'a pas été modifiée) :", r.stderr.strip())
        sys.exit(1)
    print("Restauration terminée. Vous pouvez redémarrer l'application.")
    return True


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "sauvegarder":
        sauvegarder(sys.argv[2] if len(sys.argv) > 2 else DOSSIER_SAUVEGARDES)
    elif len(sys.argv) >= 3 and sys.argv[1] == "restaurer":
        restaurer(sys.argv[2])
    else:
        print(__doc__)
        sys.exit(1)
