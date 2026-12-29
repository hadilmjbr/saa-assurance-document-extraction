# Documentation technique – Plateforme OCR SAA

Fonctionnement interne : extraction, correspondance des champs, format des exports, organisation du code.
Pour l'installation, voir [GUIDE_INSTALLATION.md](GUIDE_INSTALLATION.md) ; pour l'utilisation,
voir [GUIDE_UTILISATEUR.md](GUIDE_UTILISATEUR.md).

```
Image JPG/PNG ─► React (import) ─► Flask ─► OpenCV (prétraitement) ─► EasyOCR (français + arabe)
              ─► extraction des champs ─► React (vérification / correction) ─► PostgreSQL ─► CSV / ZIP
```

## Organisation du projet

| Fichier | Rôle |
|---|---|
| `backend/app.py` | Serveur Flask (servi par Waitress) : routes de l'API, en-têtes de sécurité, affichage de l'interface |
| `backend/config.py` | Réglages lus dans `.env` (base, réseau, SMTP, limites) |
| `backend/ocr.py` | Prétraitement OpenCV et lecture EasyOCR (deux lecteurs : `fr` et `ar`+`en`) |
| `backend/recadrage.py` | Photos de téléphone : repère le document dans la photo, le découpe et le redresse |
| `backend/lecteur_paddle.py` | Relecture précise (PaddleOCR) dans un programme séparé |
| `backend/outils_extraction.py` | Outils communs : repérage des libellés, valeurs voisines, dates, nombres |
| `backend/extraction_carte_grise.py` | Règles d'extraction de la carte grise |
| `backend/extraction_permis.py` | Règles d'extraction du permis de conduire |
| `backend/controle_document.py` | Refus des documents qui ne sont pas du type choisi |
| `backend/translitteration.py`, `backend/lieux.py`, `backend/donnees/communes_algerie.json` | Passage de l'arabe aux caractères latins ; wilaya d'une ville |
| `backend/base_donnees.py`, `backend/schema.sql` | Création des tables (ajouts seulement), enregistrement, historique |
| `backend/auth.py` | Comptes, connexion, mots de passe hachés, rôles, limites anti-abus |
| `backend/mot_de_passe_oublie.py` | Liens de réinitialisation par e-mail (SMTP) |
| `backend/champs_personnalises.py` | Champs ajoutés (définition, valeurs, validation) |
| `backend/tables_reference.py` | Exports `assures.csv` / `vehicules.csv` / ZIP |
| `backend/creer_admin.py` | Création d'un administrateur en ligne de commande |
| `backend/sauvegarde.py` | Sauvegarde / restauration de la base (pg_dump / pg_restore) |
| `backend/verifier_installation.py` | Vérification de l'installation (base, SMTP, réseau, modèles) |
| `backend/tester_extraction.py` | Mesure du taux de réussite sur `images_test/` |
| `frontend/src/` | Interface React (`App.jsx`, `components/`, `champs.js` = liste des champs du formulaire) |
| `images_test/` | Images de test **fictives** + `attendu.json` (bonnes valeurs) |

## Comptes, rôles et sécurité

| Rôle | Accès |
|---|---|
| **Administrateur** | tout ce que fait l'employé, plus l'onglet **Utilisateurs** (créer, modifier, désactiver et réactiver les comptes, donner le droit de modifier les champs), la modification des champs dans les formulaires et la suppression de dossiers |
| **Employé** | import d'image, OCR, vérification, enregistrement, consultation des dossiers et exports CSV. Il ne peut modifier les champs **que si l'administrateur lui en donne le droit** |

**Connexion et mots de passe**
- On se connecte avec son **adresse e-mail** : le format est vérifié et l'adresse est enregistrée en
  minuscules.
- Les mots de passe sont **hachés** (werkzeug, scrypt), avec 8 caractères minimum.
- La session mémorise une empreinte du mot de passe : changer le mot de passe ferme les autres sessions.
- Un compte désactivé est coupé immédiatement.

**Contrôle des droits et des modifications**
- Les droits sont contrôlés **côté serveur**, sur chaque route de l'API.
- Chaque dossier garde son créateur (`cree_par`) et son dernier modificateur (`modifie_par`,
  `date_modification`).
- Modifications simultanées : chaque dossier porte une version (`_version`). Une modification faite sur
  une version dépassée est refusée (erreur 409) au lieu d'écraser celle du collègue.
- Immatriculation et numéro de permis sont **uniques** : un doublon est refusé.

**Limites anti-abus** (table `tentative`)
- Connexion : 5 échecs par e-mail ou 20 par adresse IP bloquent la connexion 15 minutes.
- Mot de passe oublié : 3 demandes par e-mail et 10 par adresse IP par heure.

**Mot de passe oublié**
- Le jeton est créé avec `secrets.token_urlsafe(32)`. Seule son empreinte SHA-256 est stockée
  (table `reinitialisation_mot_de_passe`).
- Le lien est à usage unique et expire après 30 minutes (réglable). Une nouvelle demande annule les liens
  précédents.
- La réponse est identique, que le compte existe ou non.

**Serveur**
- Premier administrateur : l'écran d'installation n'est accepté que depuis le serveur lui-même
  (127.0.0.1 / ::1). Sinon, on utilise `creer_admin.py`.
- En-têtes HTTP : `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`,
  `Cache-Control: no-store` sur l'API.
- Cookies HttpOnly et SameSite=Lax, plus *Secure* si `SAA_COOKIE_SECURISE=1`. ProxyFix s'active si
  `SAA_NB_PROXYS` est supérieur à 0.
- Images : le format est vérifié par le contenu (signature JPEG/PNG). Les images sont traitées en mémoire
  et jamais écrites sur le disque, sauf si `SAA_DIAGNOSTIC=1`.

## Modifier les champs des formulaires

Tout se fait **directement dans les formulaires** (vérification d'un document ou modification d'un dossier).

- **+ Ajouter un champ** (dans chaque partie) ouvre une petite fenêtre : nom, type (texte, nombre, date,
  liste de choix) et caractère obligatoire. Pour la carte grise, on peut aussi choisir la colonne de la
  table de référence à remplir (facultatif).
- **✎ Modifier** change le nom affiché ou le caractère obligatoire, et aussi le type et les choix pour un
  champ ajouté. **🗑 Supprimer** retire le champ du formulaire, et **↺** le rétablit.
- **Aucune donnée n'est perdue** : retirer un champ ne supprime ni sa colonne ni les valeurs enregistrées.
- Stockage : les champs ajoutés sont dans `champ_personnalise` et `valeur_champ_personnalise` ; les
  réglages des champs d'origine sont dans `reglage_champ`. Les tables `assure`, `vehicule` et
  `conducteur` ne changent pas.
- Saisie adaptée au champ (`frontend/src/champs.js`) : `ouiNon` → deux cases Oui / Non (aucune cochée =
  vide) ; `boutons` → un bouton par choix (énergie, sexe) ; `multiple` → plusieurs boutons (catégories
  du permis). Un champ ajouté de type « liste » s'affiche en boutons s'il a 6 choix ou moins, sinon en
  liste déroulante. Une valeur lue qui n'est pas dans les choix reste affichée et modifiable.

### Wilaya

La colonne `assure.wilaya` (ajoutée par `ALTER TABLE … ADD COLUMN IF NOT EXISTS`) est obligatoire et
suit la ville. Après l'analyse, puis à chaque changement de ville dans le formulaire
(`GET /api/wilayas?ville=…`), `lieux.wilaya_de_ville` la déduit de la liste officielle des communes :
ville connue dans une seule wilaya → remplie ; « VILLE - WILAYA » → wilaya écrite ; nom présent dans
plusieurs wilayas (ex. El Marsa) → laissée vide, avec les wilayas possibles proposées en tête de liste ;
ville inconnue → vide. Elle est exportée dans la colonne « Wilaya » des exports CSV de l'application.

## Import des documents

- Formats : **JPG, JPEG et PNG** uniquement. Le contrôle se fait par le contenu du fichier, et le
  maximum est de 15 Mo (réglable).
- Sur iPhone, les photos HEIC sont converties automatiquement en JPEG par Safari lors de l'envoi.
- L'image peut être tournée avant l'analyse (↺ / ↻). L'orientation EXIF des photos de téléphone est
  appliquée automatiquement.

### Photos prises au téléphone (`backend/recadrage.py`)

Une photo de téléphone (souvent 4000 × 3000 px) montre le document posé sur une table, de travers,
avec de la perspective et parfois une ombre. Avant la lecture, `ocr.analyser_image` appelle
`recadrer_document` :

1. recherche du contour du document sur une copie réduite (bords, seuillage, correction d'éclairage) ;
2. contrôle de la forme : 4 angles entre 72° et 108°, côtés opposés de longueur proche, rapport
   largeur / hauteur d'une carte, surface entre 12 % et 85 % de la photo, et chacun des 4 côtés doit
   longer un vrai bord net (un cadre qui couperait le document à la limite d'une ombre est refusé) ;
3. découpe avec une marge de 2 %, redressement (perspective) et réduction à 1600 px au plus.

Gros plan (le document remplit toute la photo, rien à découper) : `ocr.pretraiter` ramène les images de
plus de 2400 px à 1600 px, près de deux fois plus rapide à lire pour des champs aussi justes.

Garde-fous : une image de moins de 1800 px (scan, capture, image déjà recadrée) n'est **pas modifiée**,
et si aucun contour fiable n'est trouvé l'image est lue telle quelle. Les résultats des images déjà
recadrées (dont tous les permis testés) restent donc strictement identiques.

Essai sur 200 photos simulées (4000 × 3000 px : document posé sur une table, de travers, en perspective,
avec ombre, flou + forte compression JPEG, ou téléphone tenu en portrait) : 196 documents bien
recadrés, 4 photos lues telles quelles par prudence, aucun recadrage erroné. Lecture OCR complète de
ces photos (2 cartes grises + 1 permis fictifs, 6 situations) : les champs lus sont les mêmes que sur
l'image d'origine, sauf sur la photo très floue et fortement compressée (une catégorie du permis mal
lue, à corriger à la main).

## Exports CSV des tables de référence

Les exports sont dans l'onglet « Dossiers » (`backend/tables_reference.py`). Trois fichiers sont proposés :
**assures.csv**, **vehicules.csv** et le **ZIP des deux**. Les deux tables sont lues dans la même
transaction (REPEATABLE READ) : elles contiennent exactement les mêmes dossiers.

- Les colonnes suivent **exactement l'ordre** des tables de référence. Viennent ensuite les colonnes
  supplémentaires : les informations lues sans colonne de référence, puis les champs ajoutés,
  intitulés `[Champ perso] …`.
- Séparateur `;`, encodage UTF-8 avec BOM : Excel affiche correctement l'arabe et les accents.
- Les numéros longs ou qui commencent par 0 (téléphone, NIN, châssis…) sont protégés pour qu'Excel
  ne les transforme pas. Les dates sont au format JJ/MM/AAAA et les valeurs absentes restent vides.
- Les fichiers sont générés à la demande et téléchargés : le serveur n'en garde pas de copie.

Correspondances utilisées :

| ASSURÉ | Source | VÉHICULE | Source |
|---|---|---|---|
| Code Assuré | code_assure | Code Agence, Num Contrat | vide (ou champ personnalisé rattaché) |
| Raison Sociale | nom (latin) | D Naissance, CODTYPPE, Num Permis, Date Permis, Lieu Permi | dernier conducteur associé au véhicule |
| Adresse assuré | adresse (latin) | Marq Véhi, Type Véhi | marque, type |
| Telephone | telephone | NUMEIMMA | immatriculation |
| Num_CIN | vide (ou champ rattaché) | DATE_MEC | date de mise en circulation (ou année) |
| Code Qualité | qualite | Carrosserie, Code Genre, Code Usage, ZONE | carrosserie, genre, usage, zone |
| Code Profession, CODE Activité | profession, activite | TYPEMOTE | vide (ou champ rattaché) |
| CODEVILL | ville | NUMEMOTE, Num Chassi | n° moteur, n° châssis |
| RAISOCAR, ADRASSAR | anciens dossiers : nom et adresse en arabe ; sinon vide (ou champ rattaché) | Puissance, Cylinderie, Nb Place | puissance, cylindrée, places |
| CODTYPPI, NUMPIEID | type et n° de pièce | FLAGTURB | turbo (Oui/Non) |
| GENRASSU | vide (ou champ rattaché) | | |

## Correspondance des champs (fenêtres de l'application d'assurance → base)

**ASSURÉ** (table `assure`, rempli depuis la carte grise)

| Fenêtre | Colonne |
|---|---|
| Code | `code_assure` (automatique) |
| Qualité | `qualite` |
| Nom | `nom` |
| Type pièce | `type_piece` |
| N° pièce identité | `num_piece_identite` |
| Adresse | `adresse` |
| Ville | `ville` |
| Profession | `profession` |
| Activité | `activite` |
| Téléphone | `telephone` |
| E-mail | `email` |

**VÉHICULE** (table `vehicule`, rempli depuis la carte grise)

| Fenêtre | Colonne |
|---|---|
| Genre | `genre` |
| Usage | `usage` |
| Zone | `zone` |
| N° d'ordre | `num_ordre` |
| Marque / Type | `marque` + `type_vehicule` |
| Immatriculation | `immatriculation` |
| Date MEC | `date_mec` (date complète) ou `annee_mise_circulation` (année seule) |
| Dernier contrôle | `dernier_controle` |
| Énergie | `energie` |
| Turbo | `turbo` |
| Délégataire crédit | `delegataire_credit` |
| N° châssis | `num_chassis` |
| N° moteur | `num_moteur` |
| Carrosserie | `carrosserie` |
| Puissance | `puissance` |
| Tonnage / Charge utile | `charge_utile` |
| Cylindrée | `cylindree` |
| Nombre de places | `nombre_places` |
| Avec remorque | `avec_remorque` |
| Matières inflammables | `matieres_inflammables` |

Également lus sur la carte grise : `ancienne_immatriculation`, `poids_total` et `date_carte_grise`.
Le lien `code_assure` relie le véhicule à l'assuré.

**CONDUCTEUR** (table `conducteur`, rempli depuis le permis)

| Fenêtre | Colonne |
|---|---|
| Nom | `nom` (+ `prenom`) |
| Date de naissance | `date_naissance` |
| Sexe | `sexe` |
| Type de permis | `categories` |
| N° permis | `num_permis` |
| Date de délivrance | `date_delivrance` |
| Lieu de délivrance | `lieu_delivrance` |

Également lus sur le permis : `lieu_naissance`, `date_expiration` et `nin`. Le lien facultatif
`id_vehicule` désigne le véhicule conduit.

Les champs absents des documents (usage, zone, turbo, téléphone…) restent vides et sont marqués « À saisir ».

## Données en français (caractères latins)

Tout ce qui est enregistré et exporté est en caractères latins (`backend/translitteration.py`).
La conversion se fait trois fois :
- après l'OCR : le formulaire montre la version française, avec le texte arabe lu sous le champ ;
- avant l'enregistrement ;
- à l'export.

Elle suit quatre règles :
1. **Lieux** : nom français officiel tiré de la liste des communes. C'est exact et marqué « Lu ».
2. **Professions courantes et genre** : équivalent français exact (`فلاح` → AGRICULTEUR, `س خ` → VP).
3. **Mots d'adresse** : forme française usuelle (`حي` → CITE, `رقم` → N°).
4. **Le reste** : translittération lettre à lettre. Elle est approchée, car l'arabe s'écrit sans
   voyelles, donc le champ est marqué « À vérifier ».

Les noms, prénoms, dates, numéros et codes ne sont jamais modifiés.

## Lieux écrits en arabe

- Les lieux sont relus de façon ciblée (zone découpée et agrandie) avec **PaddleOCR** (modèle arabe
  PP-OCRv4). Il est bien plus précis qu'EasyOCR sur l'arabe imprimé, mais EasyOCR reste le lecteur
  principal.
- PaddleOCR tourne dans un programme séparé (`backend/lecteur_paddle.py`), pour ne pas entrer en conflit
  avec PyTorch.
- Sur la carte grise, le bloc arabe du propriétaire (المهنة, العنوان, البلدية) est relu en entier, puis
  découpé grâce à ces libellés.
- Les lieux sont comparés à la **liste officielle des 1541 communes, daïras et 58 wilayas**
  (`backend/donnees/communes_algerie.json`, source : github.com/othmanus/algeria-cities).

## Principe de l'extraction

Aucune **coordonnée fixe** n'est utilisée. Le programme procède ainsi :
1. Il repère les **libellés** imprimés (`MARQUE`, `PUISSANCE`, `اللقب`…), même mal lus.
2. Il cherche la valeur **à côté** : au-dessus, à droite, ou à gauche pour l'arabe.
3. Il la **vérifie** avec une règle : format de plaque, VIN de 17 caractères, date, nombre, liste des
   marques, NIN à 18 chiffres…

Pour le permis biométrique, les dates sont réparties par ordre chronologique
(naissance < délivrance < expiration). Rien n'est inventé : un champ non trouvé reste vide.

## Performances

- L'analyse se fait sur le processeur, sans carte graphique : environ 10 à 30 secondes pour un permis
  et 40 à 60 secondes pour une carte grise.
- Les zones de texte sont lues par 3 fils en même temps (`SAA_LECTURES_PARALLELES`). Le résultat est
  identique à une lecture zone par zone.
- Une seule analyse à la fois (verrou), pour protéger la mémoire. Les autres requêtes sont servies en
  parallèle (`SAA_FILS_SERVEUR`).

## Limites connues de l'OCR

- La **qualité de la photo** est décisive : document à plat, bien éclairé, sans reflet. Le fond, un
  léger angle ou une légère perspective sont corrigés automatiquement (voir « Photos prises au
  téléphone ») ; un reflet de flash ou un texte flou ne peuvent pas l'être.
- L'arabe manuscrit ou très petit est souvent mal reconnu. Ces champs sont signalés « À vérifier ».
- Des confusions ponctuelles restent possibles (`6` lu `G`, `0` lu `O`…). La vérification humaine
  est indispensable.

## Mesurer la qualité

```
venv\Scripts\python.exe backend\tester_extraction.py
```

## Développement de l'interface

Après une modification dans `frontend/src/`, reconstruisez l'interface : `cd frontend`, puis
`npm run build`. Pour voir les changements en direct, lancez `npm run dev` et ouvrez
<http://localhost:5173>, avec le serveur Flask lancé à côté.
