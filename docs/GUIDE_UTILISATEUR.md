# Guide utilisateur – Saisie automatique des documents SAA

L'application lit une photo de **carte grise** ou de **permis de conduire**, remplit le formulaire
toute seule, vous laisse vérifier et corriger, puis enregistre le dossier dans la base commune de l'agence.

Elle s'utilise **dans le navigateur** (Chrome, Edge, Firefox, Safari), sur ordinateur, sur tablette
ou sur téléphone. Il n'y a rien à installer. L'adresse à ouvrir vous est donnée par le service
informatique (par exemple `http://192.168.1.10:5000`).

---

## 1. Se connecter

1. Ouvrez l'adresse de l'application.
2. Saisissez votre **adresse e-mail** et votre **mot de passe**. Le bouton en forme d'œil affiche le
   mot de passe pendant la saisie.
3. Cliquez sur **Se connecter**.

**Mot de passe oublié ?**

1. Sur l'écran de connexion, cliquez sur **Mot de passe oublié ?** et saisissez votre adresse e-mail.
2. Vous recevez un e-mail contenant un lien, valable **30 minutes** et utilisable **une seule fois**.
   Pensez à regarder dans les courriers indésirables.
3. Ouvrez le lien et choisissez un nouveau mot de passe (8 caractères minimum).

Après 5 mots de passe faux de suite, la connexion est bloquée 15 minutes. Si besoin, demandez à un
administrateur de changer votre mot de passe.

Pensez à cliquer sur **Déconnexion** quand vous utilisez un poste partagé.

---

## 2. Traiter un document (onglet « Nouveau document »)

Le traitement se fait en 4 étapes : **Type de document → Image → Vérification → Enregistré**.

### Étape 1 – Type de document
Choisissez **Carte grise** (crée un assuré et un véhicule) ou **Permis de conduire** (crée un conducteur).

### Étape 2 – Image
- Cliquez sur **Choisir une image ou prendre une photo**. Sur ordinateur, vous pouvez aussi glisser
  le fichier dans le cadre. Sur téléphone, vous pouvez photographier le document directement.
- Formats acceptés : **JPG, JPEG ou PNG**, 15 Mo au maximum.
- Si le texte n'est pas à l'endroit, utilisez **↺ Gauche** ou **↻ Droite**.
- Cliquez sur **Analyser le document**. L'analyse dure environ 10 à 30 secondes pour un permis et
  40 à 60 secondes pour une carte grise.

**Pour une bonne lecture** : posez le document à plat sur une surface unie, dans un endroit bien
éclairé, sans reflet ni doigt sur le texte, et photographiez-le d'aussi près que possible.
Vous pouvez envoyer la photo telle quelle : quand le document ne remplit pas la photo (table visible
autour, document un peu de travers ou pris légèrement en biais), l'application le trouve elle-même,
le découpe et le remet droit avant de le lire.

Si l'image ne correspond pas au type choisi (par exemple un permis importé comme carte grise),
l'application affiche **Document non valide** : choisissez un autre document.

### Étape 3 – Vérification
Le document s'affiche à côté du formulaire (en dessous sur téléphone). Le bouton **Agrandir** permet
de zoomer. Chaque champ porte une pastille :

| Pastille | Signification | Que faire |
|---|---|---|
| **Lu** | Lecture fiable | Jeter un coup d'œil |
| **À vérifier** | Lecture incertaine | Comparer avec le document et corriger si besoin |
| **Non trouvé** | Information non trouvée sur l'image | La saisir à la main |
| **À saisir** | Information absente du document (téléphone, e-mail, usage…) | La saisir à la main |
| **Facultatif** | Champ non obligatoire | À remplir si vous avez l'information |

Selon le champ, la saisie se fait de différentes façons :

- **Oui / Non** (turbo, remorque, matières inflammables…) : cochez la case **Oui** ou la case **Non**.
  Aucune case cochée = information non renseignée.
- **Choix limités** (énergie, sexe…) : cliquez directement sur le bon bouton, sans rien écrire.
- **Catégories du permis** : cliquez sur chaque catégorie obtenue (plusieurs choix possibles).
- **Wilaya** : remplie automatiquement d'après la ville (pastille « D'après la ville »). Si le nom de
  la ville existe dans plusieurs wilayas, les wilayas possibles sont proposées en haut de la liste
  (pastille « À choisir ») : choisissez la bonne. Vous pouvez toujours la changer à la main.

Les champs marqués d'un **\*** sont obligatoires. Tant qu'un champ obligatoire est vide, le dossier
n'est pas enregistré : les champs manquants sont listés et entourés en rouge.

Pour une carte grise, vous pouvez rattacher au véhicule un **conducteur** déjà enregistré
(champ « Conducteur »).

Cliquez sur **✓ Valider et enregistrer**.

### Étape 4 – Enregistré
Le message « Enregistrement réussi » s'affiche. Cliquez sur **Traiter un nouveau document** pour continuer.

> Rien n'est enregistré avant que vous cliquiez sur « Valider et enregistrer ». L'image elle-même
> n'est jamais conservée sur le serveur.

---

## 3. Consulter et corriger les dossiers (onglet « Dossiers »)

- Choisissez **Assurés / véhicules** ou **Conducteurs**. La case **Rechercher…** filtre la liste.
- **Vérifier / Modifier** ouvre un dossier pour le corriger. Si un collègue a modifié le même dossier
  entre-temps, un message vous prévient au lieu d'écraser sa modification : rechargez le dossier.
- **Supprimer** (administrateurs seulement) supprime un dossier, après confirmation.
- Une immatriculation ou un numéro de permis déjà enregistré est refusé, pour éviter les doublons.

### Exporter en CSV
Les boutons verts de l'onglet **Dossiers** téléchargent :

| Bouton | Fichier |
|---|---|
| **assures.csv (table ASSURÉ)** | Les assurés, dans les colonnes de la table de référence ASSURÉ |
| **vehicules.csv (table VÉHICULE)** | Les véhicules, dans les colonnes de la table de référence VÉHICULE |
| **Les deux fichiers (ZIP)** | `assures.csv` et `vehicules.csv` dans un seul fichier, pris au même instant |
| **CSV … (application)** | Export complet de l'application, avec toutes les informations lues |

Les fichiers s'ouvrent directement dans **Excel** : l'arabe, les accents et les numéros
commençant par 0 sont conservés. Les champs ajoutés par l'agence apparaissent dans des colonnes
supplémentaires, en fin de fichier, intitulées `[Champ perso] …`.

---

## 4. Modifier les champs des formulaires

*Réservé aux administrateurs et aux employés autorisés par un administrateur.*

Tout se fait directement dans le formulaire de vérification ou de modification :

- **+ Ajouter un champ** (dans chaque partie : Assuré, Véhicule, Conducteur…) : donnez un nom, un type
  (texte, nombre, date, liste de choix) et indiquez si le champ est obligatoire.
- **✎** à côté d'un champ : changer son nom ou le rendre obligatoire ou facultatif.
- **🗑** à côté d'un champ : retirer le champ du formulaire. Les champs retirés sont listés en bas de
  leur partie, et le bouton **↺** les rétablit.

Aucune donnée n'est perdue : retirer un champ ne supprime pas les valeurs déjà enregistrées.

---

## 5. Gérer les comptes (onglet « Utilisateurs », administrateurs)

- **Créer un compte** : adresse e-mail, nom complet, mot de passe provisoire (8 caractères minimum)
  et rôle (**Employé** ou **Administrateur**). La case « Peut ajouter / modifier / supprimer les champs
  des formulaires » donne ce droit à un employé.
- **Modifier** un compte : nom, rôle, mot de passe, droit sur les champs.
- **Désactiver** un compte (départ d'un employé) : la personne est déconnectée immédiatement et ne
  peut plus se connecter. Ses dossiers sont conservés. Un compte désactivé peut être réactivé.
- Un administrateur ne peut pas désactiver son propre compte.

| | Employé | Administrateur |
|---|---|---|
| Analyser, vérifier, enregistrer, modifier des dossiers | ✓ | ✓ |
| Exporter en CSV / ZIP | ✓ | ✓ |
| Modifier les champs des formulaires | si autorisé | ✓ |
| Supprimer un dossier | – | ✓ |
| Gérer les comptes | – | ✓ |

---

## 6. Questions fréquentes

**L'analyse a mal lu un champ.** Corrigez-le avant d'enregistrer. Les lectures incertaines sont
marquées « À vérifier ». La vérification humaine reste indispensable.

**Peu de champs ont été trouvés sur ma photo.** Reprenez la photo de plus près, de face, sans
reflet (évitez le flash sur une carte plastifiée) et sans ombre sur le texte. Si le texte apparaît
couché ou à l'envers, utilisez **↺ Gauche** / **↻ Droite** avant d'analyser.

**Le bouton « Valider et enregistrer » ne fait rien.** Un champ obligatoire est vide : il est
entouré en rouge.

**L'analyse dure plus longtemps que d'habitude.** D'autres collègues analysent en même
temps. Les analyses passent l'une après l'autre : patientez.

**La page ne s'ouvre pas sur mon téléphone.** Vérifiez que le téléphone est connecté au Wi-Fi de
l'agence, et non aux données mobiles.
