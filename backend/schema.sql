-- Structure de la base "saa_ocr" (exécutée automatiquement au démarrage du serveur).
-- CREATE TABLE IF NOT EXISTS : les tables ne sont créées qu'une fois, les données sont conservées.

-- Assuré : le propriétaire du véhicule (nom, adresse... lus sur la carte grise)
-- + informations saisies à la main (téléphone, email, pièce d'identité...)
CREATE TABLE IF NOT EXISTS assure (
    code_assure        SERIAL PRIMARY KEY,
    qualite            VARCHAR(50),
    nom                VARCHAR(150) NOT NULL,
    type_piece         VARCHAR(30),
    num_piece_identite VARCHAR(50),
    adresse            TEXT,
    ville              VARCHAR(100),
    profession         VARCHAR(100),
    activite           VARCHAR(100),
    telephone          VARCHAR(30),
    email              VARCHAR(150),
    date_creation      TIMESTAMP NOT NULL DEFAULT NOW()
);

-- Véhicule : informations de la carte grise + données de tarification (genre, usage, zone)
CREATE TABLE IF NOT EXISTS vehicule (
    id_vehicule              SERIAL PRIMARY KEY,
    code_assure              INTEGER REFERENCES assure(code_assure) ON DELETE SET NULL,
    immatriculation          VARCHAR(30) NOT NULL UNIQUE,
    ancienne_immatriculation VARCHAR(30),
    marque                   VARCHAR(80),
    type_vehicule            VARCHAR(80),
    genre                    VARCHAR(30),
    carrosserie              VARCHAR(50),
    energie                  VARCHAR(30),
    puissance                INTEGER,
    nombre_places            INTEGER,
    poids_total              INTEGER,
    charge_utile             INTEGER,
    num_chassis              VARCHAR(40),
    annee_mise_circulation   INTEGER,
    date_carte_grise         DATE,
    usage                    VARCHAR(50),
    zone                     VARCHAR(30),
    date_creation            TIMESTAMP NOT NULL DEFAULT NOW()
);

-- Conducteur : informations du permis de conduire
CREATE TABLE IF NOT EXISTS conducteur (
    id_conducteur   SERIAL PRIMARY KEY,
    nom             VARCHAR(100) NOT NULL,
    prenom          VARCHAR(100),
    date_naissance  DATE,
    lieu_naissance  VARCHAR(100),
    sexe            CHAR(1) CHECK (sexe IN ('M', 'F')),
    num_permis      VARCHAR(30) NOT NULL UNIQUE,
    categories      VARCHAR(50),          -- type de permis (B, C, ...)
    date_delivrance DATE,
    date_expiration DATE,
    lieu_delivrance VARCHAR(100),
    nin             VARCHAR(20),          -- numéro d'identification national
    date_creation   TIMESTAMP NOT NULL DEFAULT NOW()
);

-- ---------------------------------------------------------------------------
-- Champs de la fenêtre VÉHICULE ajoutés ensuite.
-- ADD COLUMN IF NOT EXISTS : ajoute la colonne seulement si elle manque (les données sont conservées).
-- ---------------------------------------------------------------------------
ALTER TABLE vehicule ADD COLUMN IF NOT EXISTS num_ordre             INTEGER;      -- N° d'ordre
ALTER TABLE vehicule ADD COLUMN IF NOT EXISTS date_mec              DATE;         -- date de mise en circulation (si complète)
ALTER TABLE vehicule ADD COLUMN IF NOT EXISTS dernier_controle      DATE;
ALTER TABLE vehicule ADD COLUMN IF NOT EXISTS turbo                 BOOLEAN;
ALTER TABLE vehicule ADD COLUMN IF NOT EXISTS delegataire_credit    VARCHAR(100);
ALTER TABLE vehicule ADD COLUMN IF NOT EXISTS num_moteur            VARCHAR(40);
ALTER TABLE vehicule ADD COLUMN IF NOT EXISTS cylindree             INTEGER;      -- en cm3
ALTER TABLE vehicule ADD COLUMN IF NOT EXISTS avec_remorque         BOOLEAN;
ALTER TABLE vehicule ADD COLUMN IF NOT EXISTS matieres_inflammables BOOLEAN;
-- annee_mise_circulation reste utilisée quand la carte grise ne donne que l'année (pas de date inventée)

-- Conducteur : véhicule qu'il conduit (facultatif)
ALTER TABLE conducteur ADD COLUMN IF NOT EXISTS id_vehicule INTEGER REFERENCES vehicule(id_vehicule) ON DELETE SET NULL;

-- ---------------------------------------------------------------------------
-- Comptes : administrateur et employés (mots de passe hachés, jamais en clair)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS utilisateur (
    id_utilisateur     SERIAL PRIMARY KEY,
    identifiant        VARCHAR(254) NOT NULL UNIQUE,  -- adresse e-mail
    nom_complet        VARCHAR(100) NOT NULL,
    mot_de_passe_hache VARCHAR(255) NOT NULL,
    role               VARCHAR(10) NOT NULL CHECK (role IN ('admin', 'employe')),
    actif              BOOLEAN NOT NULL DEFAULT TRUE,
    date_creation      TIMESTAMP NOT NULL DEFAULT NOW(),
    derniere_connexion TIMESTAMP
);
-- L'identifiant de connexion est l'adresse e-mail : colonne agrandie (254 = longueur maximale d'un e-mail).
-- Agrandir une colonne VARCHAR ne modifie et ne perd aucune donnée.
ALTER TABLE utilisateur ALTER COLUMN identifiant TYPE VARCHAR(254);

-- Chaque dossier est associé à son créateur (et à la dernière personne qui l'a modifié)
ALTER TABLE assure     ADD COLUMN IF NOT EXISTS cree_par    INTEGER REFERENCES utilisateur(id_utilisateur) ON DELETE SET NULL;
ALTER TABLE assure     ADD COLUMN IF NOT EXISTS modifie_par INTEGER REFERENCES utilisateur(id_utilisateur) ON DELETE SET NULL;
ALTER TABLE assure     ADD COLUMN IF NOT EXISTS date_modification TIMESTAMP;
ALTER TABLE vehicule   ADD COLUMN IF NOT EXISTS cree_par    INTEGER REFERENCES utilisateur(id_utilisateur) ON DELETE SET NULL;
ALTER TABLE vehicule   ADD COLUMN IF NOT EXISTS modifie_par INTEGER REFERENCES utilisateur(id_utilisateur) ON DELETE SET NULL;
ALTER TABLE vehicule   ADD COLUMN IF NOT EXISTS date_modification TIMESTAMP;
ALTER TABLE conducteur ADD COLUMN IF NOT EXISTS cree_par    INTEGER REFERENCES utilisateur(id_utilisateur) ON DELETE SET NULL;
ALTER TABLE conducteur ADD COLUMN IF NOT EXISTS modifie_par INTEGER REFERENCES utilisateur(id_utilisateur) ON DELETE SET NULL;
ALTER TABLE conducteur ADD COLUMN IF NOT EXISTS date_modification TIMESTAMP;

-- Nom et adresse de l'assuré tels qu'écrits en arabe sur la carte grise (colonnes RAISOCAR / ADRASSAR)
ALTER TABLE assure ADD COLUMN IF NOT EXISTS nom_arabe     VARCHAR(150);
ALTER TABLE assure ADD COLUMN IF NOT EXISTS adresse_arabe TEXT;

-- Wilaya de l'assuré (« 16 - Alger »), proposée automatiquement à partir de la ville
ALTER TABLE assure ADD COLUMN IF NOT EXISTS wilaya VARCHAR(60);

-- ---------------------------------------------------------------------------
-- Champs personnalisés créés par l'administrateur (stockage dynamique :
-- les colonnes des tables assure / vehicule ne sont jamais modifiées)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS champ_personnalise (
    id_champ            SERIAL PRIMARY KEY,
    libelle             VARCHAR(100) NOT NULL,
    type_champ          VARCHAR(10) NOT NULL CHECK (type_champ IN ('texte', 'nombre', 'date', 'liste')),
    options             TEXT,                       -- choix de la liste déroulante, un par ligne
    obligatoire         BOOLEAN NOT NULL DEFAULT FALSE,
    destination         VARCHAR(10) NOT NULL CHECK (destination IN ('assure', 'vehicule')),
    colonne_reference   VARCHAR(30),                -- facultatif : colonne vide de la table de référence à remplir
    actif               BOOLEAN NOT NULL DEFAULT TRUE,
    supprime            BOOLEAN NOT NULL DEFAULT FALSE, -- suppression « douce » : les valeurs sont conservées
    ordre               INTEGER NOT NULL DEFAULT 0,
    cree_par            INTEGER REFERENCES utilisateur(id_utilisateur) ON DELETE SET NULL,
    date_creation       TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS valeur_champ_personnalise (
    id_valeur           SERIAL PRIMARY KEY,
    id_champ            INTEGER NOT NULL REFERENCES champ_personnalise(id_champ),
    id_enregistrement   INTEGER NOT NULL,          -- code_assure ou id_vehicule selon la destination du champ
    valeur              TEXT,
    date_modification   TIMESTAMP NOT NULL DEFAULT NOW(),
    UNIQUE (id_champ, id_enregistrement)
);

-- ---------------------------------------------------------------------------
-- Gestion des champs depuis les formulaires (carte grise ET permis)
-- (ajouts uniquement : aucune colonne existante n'est renommée ni supprimée)
-- ---------------------------------------------------------------------------
-- Les champs personnalisés peuvent aussi être ajoutés au permis (table CONDUCTEUR)
ALTER TABLE champ_personnalise DROP CONSTRAINT IF EXISTS champ_personnalise_destination_check;
ALTER TABLE champ_personnalise ADD CONSTRAINT champ_personnalise_destination_check
    CHECK (destination IN ('assure', 'vehicule', 'conducteur'));
-- Partie du formulaire où le champ est affiché (assure, vehicule, autres, conducteur)
ALTER TABLE champ_personnalise ADD COLUMN IF NOT EXISTS groupe VARCHAR(30);

-- Réglages des champs d'origine (lus par l'OCR) : nom affiché, obligatoire ou non, retiré du formulaire.
-- Les colonnes et les données des tables assure / vehicule / conducteur ne sont jamais touchées.
CREATE TABLE IF NOT EXISTS reglage_champ (
    type_document       VARCHAR(20) NOT NULL CHECK (type_document IN ('carte_grise', 'permis')),
    cle                 VARCHAR(60) NOT NULL,
    libelle             VARCHAR(100),               -- NULL : nom d'origine
    obligatoire         BOOLEAN,                    -- NULL : réglage d'origine
    masque              BOOLEAN NOT NULL DEFAULT FALSE, -- retiré du formulaire (données conservées)
    modifie_par         INTEGER REFERENCES utilisateur(id_utilisateur) ON DELETE SET NULL,
    date_modification   TIMESTAMP NOT NULL DEFAULT NOW(),
    PRIMARY KEY (type_document, cle)
);

-- Un employé peut recevoir de l'administrateur le droit de modifier les champs des formulaires
ALTER TABLE utilisateur ADD COLUMN IF NOT EXISTS peut_gerer_champs BOOLEAN NOT NULL DEFAULT FALSE;

-- ---------------------------------------------------------------------------
-- Mot de passe oublié : liens de réinitialisation (seule l'empreinte SHA-256 du lien est enregistrée ;
-- un lien expire et ne sert qu'une fois)
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS reinitialisation_mot_de_passe (
    id_reinitialisation SERIAL PRIMARY KEY,
    id_utilisateur      INTEGER NOT NULL REFERENCES utilisateur(id_utilisateur) ON DELETE CASCADE,
    jeton_hache         CHAR(64) NOT NULL UNIQUE,
    date_creation       TIMESTAMP NOT NULL DEFAULT NOW(),
    date_expiration     TIMESTAMP NOT NULL,
    date_utilisation    TIMESTAMP,
    adresse_ip          VARCHAR(45)
);

-- Protection contre les abus : demandes de réinitialisation et échecs de connexion récents
-- (en base de données : la limite vaut pour tous les fils du serveur et survit à un redémarrage)
CREATE TABLE IF NOT EXISTS tentative (
    id_tentative SERIAL PRIMARY KEY,
    nature       VARCHAR(20) NOT NULL,      -- 'connexion' | 'reinitialisation'
    cle          VARCHAR(300) NOT NULL,     -- 'email:...' ou 'ip:...'
    date         TIMESTAMP NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS tentative_recherche ON tentative (nature, cle, date);
