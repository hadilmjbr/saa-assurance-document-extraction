# Guide d'installation et d'administration – Plateforme OCR SAA

Ce guide s'adresse au service informatique de SAA. Il décrit comment installer l'application sur un
**serveur central** du réseau de l'entreprise. Les employés y accèdent ensuite avec leur navigateur
(ordinateur, portable, téléphone Android ou iPhone), sans rien installer sur leurs appareils.

---

## 1. Ce qu'il faut prévoir

| Élément | Minimum | Conseillé |
|---|---|---|
| Serveur | Windows 10/11 ou Windows Server 2019+, 64 bits | Machine dédiée, allumée en permanence |
| Mémoire vive | 8 Go | 16 Go |
| Disque libre | 5 Go (application + modèles OCR) | 10 Go et plus (sauvegardes) |
| Processeur | 4 cœurs | 8 cœurs (l'analyse est plus rapide) |
| Réseau | Adresse IP **fixe** sur le réseau interne | Nom DNS interne (ex. `ocr.saa.local`) |
| Internet | Pendant l'installation seulement (bibliothèques et modèles OCR) | – |

Logiciels à installer sur le serveur avant de commencer :

1. **Python 3.9 (64 bits)** : <https://www.python.org/downloads/release/python-3913/>
   (« Windows installer (64-bit) »). Cochez **« Add Python to PATH »** pendant l'installation.
   C'est la version avec laquelle l'application a été testée.
2. **PostgreSQL 14 ou plus récent** : <https://www.postgresql.org/download/windows/>.
   Notez le mot de passe choisi pour l'utilisateur `postgres`.
3. **Node.js (version LTS)** : <https://nodejs.org>. Il ne sert qu'à construire l'interface pendant
   l'installation, pas pendant l'utilisation.

À fournir par SAA (à reporter dans le fichier `.env`, voir §4) :

- l'adresse IP fixe ou le nom du serveur, et le port (5000 par défaut) ;
- les paramètres du **serveur de messagerie (SMTP)** et une adresse d'expéditeur, par exemple
  `ocr@saa.dz`, pour les e-mails « mot de passe oublié » ;
- facultatif : un certificat HTTPS (voir §8).

---

## 2. Préparer la base de données (recommandé)

L'application peut utiliser le compte `postgres`, mais il vaut mieux lui créer un utilisateur dédié.
Pour cela, ouvrez **pgAdmin** ou **SQL Shell (psql)** en tant que `postgres` et exécutez
(remplacez le mot de passe) :

```sql
CREATE ROLE saa_ocr LOGIN PASSWORD 'Un-Mot-De-Passe-Solide';
CREATE DATABASE saa_ocr OWNER saa_ocr ENCODING 'UTF8' TEMPLATE template0;
```

Les **tables sont créées automatiquement** au premier lancement. Aucune autre commande SQL n'est
nécessaire.

---

## 3. Installer l'application

1. Copiez le dossier de l'application sur le serveur, par exemple dans `C:\SAA\saa-ocr`. Vous pouvez
   utiliser le fichier ZIP livré, ou `git clone` du dépôt.
   Évitez les dossiers synchronisés (OneDrive) et les chemins avec des accents.
2. Double-cliquez sur **`installer.bat`**. Le script :
   1. vérifie Python 3.9 ;
   2. crée l'environnement Python (`venv`) et installe les bibliothèques (environ 2 Go, quelques minutes) ;
   3. crée le fichier **`.env`** avec une clé secrète générée au hasard, puis l'ouvre dans le Bloc-notes :
      remplissez-le (voir §4), enregistrez et fermez le Bloc-notes ;
   4. construit l'interface web ;
   5. vérifie la configuration, crée les tables et télécharge les modèles OCR (environ 330 Mo) ;
   6. demande l'adresse e-mail, le nom et le mot de passe du **premier administrateur**.
3. À la fin, le message « Installation terminée » s'affiche.

En cas d'erreur, corrigez ce qui est indiqué (le plus souvent le fichier `.env` ou PostgreSQL),
puis relancez `installer.bat`. Il reprend là où il s'était arrêté.

---

## 4. Le fichier de configuration `.env`

Il se trouve à la racine du dossier de l'application. Il contient des mots de passe : **ne le diffusez pas**.
Le modèle commenté est le fichier `.env.example`.

| Variable | Rôle | Exemple |
|---|---|---|
| `SAA_BDD_HOTE`, `SAA_BDD_PORT` | Serveur PostgreSQL | `localhost`, `5432` |
| `SAA_BDD_NOM`, `SAA_BDD_UTILISATEUR`, `SAA_BDD_MOT_DE_PASSE` | Base et compte (§2) | `saa_ocr`, `saa_ocr`, `…` |
| `SAA_HOTE` | `0.0.0.0` = accessible depuis le réseau ; `127.0.0.1` = ce PC seulement | `0.0.0.0` |
| `SAA_PORT` | Port web | `5000` |
| `SAA_URL_PUBLIQUE` | Adresse que tapent les employés (sert aux liens envoyés par e-mail) | `http://192.168.1.10:5000` |
| `SAA_FILS_SERVEUR` | Requêtes traitées en même temps | `8` |
| `SAA_CLE_SECRETE` | Clé des sessions (générée par l'installation) | 64 caractères hexadécimaux |
| `SAA_COOKIE_SECURISE` | `1` si l'application est servie en HTTPS | `0` |
| `SAA_NB_PROXYS` | Nombre de proxys HTTPS devant l'application (§8) | `0` |
| `SAA_SMTP_HOTE`, `SAA_SMTP_PORT` | Serveur de messagerie | `smtp.saa.dz`, `587` |
| `SAA_SMTP_SECURITE` | `starttls` (587), `ssl` (465) ou `aucune` (relais interne) | `starttls` |
| `SAA_SMTP_UTILISATEUR`, `SAA_SMTP_MOT_DE_PASSE` | Compte d'envoi (vide si le relais n'en demande pas) | `ocr@saa.dz` |
| `SAA_EMAIL_EXPEDITEUR`, `SAA_EMAIL_NOM_EXPEDITEUR` | Expéditeur affiché | `ocr@saa.dz` |
| `SAA_DUREE_LIEN_MINUTES` | Validité d'un lien de réinitialisation | `30` |
| `SAA_TAILLE_MAX_IMAGE_MO` | Taille maximale d'une image importée | `15` |
| `SAA_DIAGNOSTIC` | `1` = garde la dernière image analysée pour un diagnostic (laisser `0`) | `0` |
| `SAA_FILS_CALCUL`, `SAA_LECTURES_PARALLELES` | Réglages de vitesse de l'OCR | `4`, `3` |

**Après chaque modification du `.env`**, redémarrez l'application et lancez la vérification :

```bat
venv\Scripts\python.exe backend\verifier_installation.py
venv\Scripts\python.exe backend\verifier_installation.py --email votre.adresse@saa.dz
```

La deuxième commande envoie un vrai e-mail de test, pour valider les réglages SMTP.

---

## 5. Démarrer l'application et la rendre accessible sur le réseau

1. Double-cliquez sur **`lancer_serveur.bat`**. La fenêtre affiche les adresses à utiliser, par exemple
   `http://192.168.1.10:5000`. Elle doit **rester ouverte** : la fermer arrête l'application.
2. Autorisez le port dans le **pare-feu Windows** (invite de commandes **en administrateur**) :
   ```bat
   netsh advfirewall firewall add rule name="SAA OCR" dir=in action=allow protocol=TCP localport=5000
   ```
3. Depuis un autre poste ou un téléphone connecté au **réseau de l'entreprise** (Wi-Fi interne),
   ouvrez l'adresse affichée.

`demarrer.bat` sert à utiliser l'application sur un seul ordinateur : il ouvre aussi le navigateur.

### Démarrage automatique avec le serveur (conseillé)

Dans le **Planificateur de tâches** Windows :

1. Créez une tâche, nommée par exemple « SAA OCR » :
   - cochez **« Exécuter même si l'utilisateur n'est pas connecté »** ;
   - utilisez le compte Windows qui a fait l'installation : les modèles OCR sont rangés dans son profil.
2. Déclencheur : **Au démarrage**.
3. Action : démarrer `C:\SAA\saa-ocr\lancer_serveur.bat`, avec comme dossier de démarrage `C:\SAA\saa-ocr`.
4. Paramètres : décochez « Arrêter la tâche si elle s'exécute plus de… ».

---

## 6. Comptes des employés

- **Premier administrateur** : il est créé par `installer.bat`. Sinon, utilisez **`creer_admin.bat`**
  ou ouvrez `http://localhost:5000` **sur le serveur lui-même**. Pour la sécurité, l'écran de création
  du premier compte refuse les autres appareils du réseau.
- **Comptes des employés** : un administrateur se connecte, ouvre l'onglet **Utilisateurs**, puis remplit
  « Créer un compte » : adresse e-mail, nom, mot de passe provisoire, rôle. Il transmet le mot de passe
  provisoire à l'employé. L'employé peut ensuite en choisir un autre avec **« Mot de passe oublié ? »**,
  si le SMTP est configuré.
- **Départ d'un employé** : dans **Utilisateurs**, **désactivez** son compte. Il est déconnecté
  immédiatement, et ses dossiers restent enregistrés.
- **Plus aucun administrateur ne peut se connecter** : sur le serveur, lancez `creer_admin.bat`. Avec une
  adresse existante, il redonne le rôle administrateur au compte, le réactive et change son mot de passe.
- Les mots de passe sont enregistrés **hachés** (scrypt). Personne, même pas l'administrateur, ne peut
  lire un mot de passe. Aucun e-mail ne contient jamais de mot de passe.

---

## 7. Sauvegarde et restauration

**Sauvegarder** : double-cliquez sur **`sauvegarder_base.bat`**. Le fichier
`sauvegardes\saa_ocr_AAAA-MM-JJ_HHhMM.dump` est créé. Il contient toute la base : comptes, dossiers,
champs ajoutés et réglages.

- **Copiez les sauvegardes sur un autre support** (serveur de fichiers, disque externe).
- Sauvegarde quotidienne automatique : dans le Planificateur de tâches, ajoutez une tâche
  **quotidienne** qui lance `sauvegarder_base.bat D:\Sauvegardes\SAA`. Avec un dossier en argument,
  le script ne s'arrête pas en fin d'exécution et peut tourner sans personne.

Gardez aussi une copie du fichier **`.env`** (et de `backend\cle_secrete.txt` s'il existe) dans un
endroit sûr : ils sont nécessaires pour réinstaller à l'identique.

**Restaurer** (sur ce serveur ou sur un nouveau serveur) :

1. Arrêtez l'application (fermez la fenêtre de `lancer_serveur.bat`).
2. Faites glisser le fichier `.dump` sur **`restaurer_base.bat`**, puis tapez `RESTAURER` pour confirmer.
   La restauration se fait en une seule transaction : en cas d'erreur, la base n'est pas modifiée.
3. Relancez l'application.

**Changer de serveur** : installez l'application sur le nouveau serveur (§3), recopiez le `.env`
en adaptant les adresses, restaurez la dernière sauvegarde, puis relancez.

---

## 8. HTTPS (recommandé)

Sur un réseau interne, l'application fonctionne en HTTP. Le HTTPS est recommandé pour que les mots
de passe et les documents ne circulent pas en clair sur le Wi-Fi. La méthode habituelle consiste à
placer un **proxy HTTPS** devant l'application, avec le certificat de l'entreprise :
IIS + URL Rewrite/ARR, nginx ou Caddy. Ensuite :

1. Le proxy reçoit `https://ocr.saa.local` et transmet à `http://127.0.0.1:5000`.
2. Dans `.env` :
   - `SAA_HOTE=127.0.0.1` (seul le proxy parle à l'application) ;
   - `SAA_NB_PROXYS=1` ;
   - `SAA_COOKIE_SECURISE=1` ;
   - `SAA_URL_PUBLIQUE=https://ocr.saa.local`.
3. Le proxy doit accepter des envois d'au moins 16 Mo et attendre la réponse au moins **5 minutes**,
   car une analyse peut prendre une minute quand plusieurs employés analysent en même temps.

---

## 9. Mettre à jour l'application

1. **Sauvegardez** la base (§7) et copiez le dossier de l'application.
2. Remplacez les fichiers du programme : `backend`, `frontend`, les fichiers `.bat` et
   `requirements.txt`. **Gardez** `.env`, `backend\cle_secrete.txt`, `venv` et `sauvegardes`.
3. Supprimez le dossier `frontend\dist`, puis relancez `installer.bat` : il met à jour les
   bibliothèques et reconstruit l'interface.
4. Relancez l'application.

La base de données n'est jamais modifiée de façon destructive : les nouvelles versions ne font
qu'ajouter des tables ou des colonnes.

---

## 10. Fonctionnement à plusieurs

- Tous les employés travaillent sur la **même base** : chacun voit les dossiers de l'équipe, et chaque
  dossier garde son créateur et son dernier modificateur.
- Si deux personnes modifient le même dossier en même temps, la seconde est prévenue au lieu
  d'écraser la première modification.
- Une même immatriculation ou un même numéro de permis ne peut pas être enregistré deux fois.
- Les **analyses OCR passent une par une**, pour protéger la mémoire du serveur. Si trois employés
  analysent en même temps, le troisième attend un peu. Tout le reste (formulaires, dossiers,
  exports) répond sans attendre.

---

## 11. Dépannage

| Problème | Solution |
|---|---|
| « PostgreSQL inaccessible » | Vérifiez que le service PostgreSQL est démarré (services.msc) et les `SAA_BDD_*` du `.env` |
| Les téléphones n'ouvrent pas la page | `SAA_HOTE=0.0.0.0`, règle du pare-feu (§5), téléphone sur le Wi-Fi **interne** |
| « L'application est DÉJÀ OUVERTE » | Une autre fenêtre du serveur tourne déjà : fermez-la, ou utilisez celle qui est ouverte |
| « Mot de passe oublié » indisponible | SMTP non configuré : remplissez `SAA_SMTP_*` puis testez avec `verifier_installation.py --email` |
| Le lien reçu par e-mail ne s'ouvre pas | `SAA_URL_PUBLIQUE` doit être l'adresse tapée par les employés, pas `localhost` |
| Connexion « bloquée 15 minutes » | 5 mots de passe faux de suite : attendre, ou un administrateur change le mot de passe |
| Analyse très lente | Fermez les autres programmes lourds du serveur ; 16 Go de mémoire conseillés |
| Vérification complète | `venv\Scripts\python.exe backend\verifier_installation.py --modeles` |

---

## 12. Données personnelles

- Les images importées sont analysées **en mémoire** puis oubliées : elles ne sont jamais enregistrées
  sur le disque du serveur, sauf si `SAA_DIAGNOSTIC=1`.
- La base et les sauvegardes contiennent des données personnelles (noms, adresses, numéros de permis) :
  protégez l'accès au serveur et aux sauvegardes.
- Les fichiers CSV et ZIP exportés sont téléchargés par l'employé. Le serveur n'en garde pas de copie.
