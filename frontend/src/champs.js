// Description des formulaires : quels champs afficher, dans quelle partie (groupe), et comment.
// L'administrateur peut ensuite, depuis les formulaires, renommer / rendre facultatif / retirer un champ,
// ou ajouter des champs (voir groupesEffectifs).
// L'ordre suit les fenêtres ASSURÉ, VÉHICULE et CONDUCTEUR de l'application d'assurance.
// TOUS les champs sont obligatoires pour enregistrer (sauf le Code, attribué automatiquement).
//   cle        : nom du champ (le même que dans le backend Python et la base de données)
//   manuel     : information en général absente du document, à saisir à la main
//                (si l'OCR la trouve quand même, elle est pré-remplie)
//   type       : 'date', 'number', 'email', 'tel' (texte par défaut)
//   choix      : liste déroulante ; suggestions : propositions (saisie libre possible)
//   ouiNon     : deux cases à cocher « Oui » / « Non » (on coche la bonne réponse)
//   boutons    : choix courts et limités, affichés directement (un seul choix)
//   multiple   : choix courts et limités, plusieurs possibles (valeurs séparées par un espace : 'B C')
//   wilaya     : liste des 58 wilayas, remplie automatiquement à partir de la ville
//   automatique: champ rempli par la base de données (non modifiable)

// Mêmes catégories et même ordre que la lecture du permis (backend/extraction_permis.py, CATEGORIES)
export const CATEGORIES_PERMIS = ['A1', 'A', 'B', 'BE', 'C1', 'C1E', 'C', 'CE', 'D1', 'D1E', 'D', 'DE', 'F']

export const FORMULAIRES = {
  carte_grise: {
    titre: 'Carte grise',
    groupes: [
      {
        cle: 'assure',
        titre: 'Assuré',
        champs: [
          { cle: 'code', libelle: 'Code', automatique: true, aide: 'Attribué automatiquement à l’enregistrement' },
          { cle: 'nom', libelle: 'Nom' },
          { cle: 'num_piece_identite', libelle: 'N° pièce identité', manuel: true },
          { cle: 'adresse', libelle: 'Adresse', large: true },
          { cle: 'ville', libelle: 'Ville' },
          { cle: 'wilaya', libelle: 'Wilaya', wilaya: true },
          { cle: 'profession', libelle: 'Profession' },
          { cle: 'activite', libelle: 'Activité', manuel: true },
          { cle: 'telephone', libelle: 'Téléphone', manuel: true, type: 'tel' },
          { cle: 'email', libelle: 'E-mail', manuel: true, type: 'email' },
        ],
      },
      {
        cle: 'vehicule',
        titre: 'Véhicule',
        champs: [
          { cle: 'genre', libelle: 'Genre' },
          { cle: 'usage', libelle: 'Usage', manuel: true },
          { cle: 'zone', libelle: 'Zone', manuel: true },
          { cle: 'num_ordre', libelle: "N° d'ordre", manuel: true, type: 'number' },
          { cle: 'marque', libelle: 'Marque' },
          { cle: 'type_vehicule', libelle: 'Type' },
          { cle: 'immatriculation', libelle: 'Immatriculation' },
          { cle: 'date_mec', libelle: 'Date MEC', placeholder: 'JJ/MM/AAAA ou AAAA', aide: 'Mise en circulation : date ou année seule' },
          { cle: 'dernier_controle', libelle: 'Dernier contrôle', manuel: true, type: 'date' },
          { cle: 'energie', libelle: 'Énergie', large: true, boutons: ['ESSENCE', 'GASOIL', 'GPL', 'ELECTRIQUE', 'HYBRIDE'] },
          { cle: 'turbo', libelle: 'Turbo', manuel: true, ouiNon: true },
          { cle: 'delegataire_credit', libelle: 'Délégataire crédit', manuel: true, suggestions: ['Aucun'] },
          { cle: 'num_chassis', libelle: 'N° châssis', large: true },
          { cle: 'num_moteur', libelle: 'N° moteur', manuel: true },
          { cle: 'carrosserie', libelle: 'Carrosserie' },
          { cle: 'puissance', libelle: 'Puissance (CV)', type: 'number' },
          { cle: 'charge_utile', libelle: 'Tonnage / Charge utile (kg)', type: 'number' },
          { cle: 'cylindree', libelle: 'Cylindrée (cm³)', manuel: true, type: 'number' },
          { cle: 'nombre_places', libelle: 'Nombre de places', type: 'number' },
          { cle: 'avec_remorque', libelle: 'Avec remorque', manuel: true, ouiNon: true },
          { cle: 'matieres_inflammables', libelle: 'Matières inflammables', manuel: true, ouiNon: true },
          {
            cle: 'id_conducteur', libelle: 'Conducteur (permis déjà enregistré)', manuel: true, facultatif: true,
            conducteurs: true, large: true, aide: 'Remplit les colonnes conducteur de la table VÉHICULE',
          },
        ],
      },
      {
        cle: 'autres',
        titre: 'Autres informations de la carte grise',
        champs: [
          { cle: 'ancienne_immatriculation', libelle: 'Précédent numéro' },
          { cle: 'poids_total', libelle: 'Poids total en charge (kg)', type: 'number' },
          { cle: 'date_carte_grise', libelle: 'Date de la carte grise', type: 'date' },
        ],
      },
    ],
  },
  permis: {
    titre: 'Permis de conduire',
    groupes: [
      {
        cle: 'conducteur',
        titre: 'Conducteur',
        champs: [
          { cle: 'nom', libelle: 'Nom' },
          { cle: 'prenom', libelle: 'Prénom' },
          { cle: 'date_naissance', libelle: 'Date de naissance', type: 'date' },
          { cle: 'lieu_naissance', libelle: 'Lieu de naissance' },
          { cle: 'sexe', libelle: 'Sexe', boutons: ['M', 'F'] },
          { cle: 'categories', libelle: 'Type de permis', multiple: CATEGORIES_PERMIS, large: true,
            aide: 'Cochez toutes les catégories du permis' },
          { cle: 'num_permis', libelle: 'N° permis' },
          { cle: 'date_delivrance', libelle: 'Date de délivrance', type: 'date' },
          { cle: 'date_expiration', libelle: "Date d'expiration", type: 'date' },
          { cle: 'lieu_delivrance', libelle: 'Lieu de délivrance', large: true },
          { cle: 'nin', libelle: "N° d'identification national (NIN)", large: true },
        ],
      },
    ],
  },
}

// ---------------------------------------------------------------------------------------------------
// Réglages faits par l'administrateur (ou un employé autorisé) directement dans les formulaires :
//   config = réponse de /api/formulaires : { reglages: {carte_grise: {cle: {libelle, obligatoire, masque}}},
//            champs: [champs ajoutés actifs], champs_retires: [...], peut_gerer }
export const CONFIG_VIDE = { peut_gerer: false, reglages: { carte_grise: {}, permis: {} }, champs: [], champs_retires: [] }

const TYPES_SAISIE = { nombre: 'number', date: 'date' }

// Champ ajouté -> même format que les champs ci-dessus
function definitionAjoutee(c) {
  return {
    cle: c.cle,
    libelle: c.libelle,
    type: TYPES_SAISIE[c.type],
    // liste courte (6 choix au plus) : choix affichés directement ; liste longue : liste déroulante
    choix: c.type === 'liste' && (c.options || []).length > 6 ? c.options : undefined,
    boutons: c.type === 'liste' && (c.options || []).length <= 6 ? c.options : undefined,
    facultatif: !c.obligatoire,
    manuel: true,
    perso: true,
    id: c.id,
    source: c,
    aide: c.colonne_reference ? `Colonne ${c.colonne_reference}` : undefined,
  }
}

const groupeDuChamp = (c) => c.groupe || c.destination

// Parties du formulaire telles qu'elles s'affichent : réglages appliqués, champs ajoutés à la fin de leur partie,
// et liste des champs retirés de chaque partie (pour pouvoir les rétablir)
export function groupesEffectifs(typeDocument, config = CONFIG_VIDE) {
  const reglages = config.reglages?.[typeDocument] || {}
  const ajoutes = (config.champs || []).filter((c) => c.type_document === typeDocument)
  const retiresAjoutes = (config.champs_retires || []).filter((c) => c.type_document === typeDocument)
  return FORMULAIRES[typeDocument].groupes.map((groupe) => {
    const champs = []
    const retires = []
    groupe.champs.forEach((d) => {
      const r = reglages[d.cle] || {}
      const definition = {
        ...d,
        origine: true,
        libelleOrigine: d.libelle,
        libelle: r.libelle || d.libelle,
        facultatif: r.obligatoire === null || r.obligatoire === undefined ? d.facultatif : !r.obligatoire,
        regle: Boolean(r.libelle || (r.obligatoire !== null && r.obligatoire !== undefined)),
      }
      if (r.masque) retires.push(definition)
      else champs.push(definition)
    })
    ajoutes.filter((c) => groupeDuChamp(c) === groupe.cle).forEach((c) => champs.push(definitionAjoutee(c)))
    retiresAjoutes.filter((c) => groupeDuChamp(c) === groupe.cle).forEach((c) => retires.push(definitionAjoutee(c)))
    return { ...groupe, champs, retires }
  })
}

const champsAffiches = (typeDocument, config) => groupesEffectifs(typeDocument, config).flatMap((g) => g.champs)

// Champs à remplir obligatoirement : tous les champs affichés, sauf ceux remplis automatiquement ou facultatifs
export function champsObligatoires(typeDocument, config = CONFIG_VIDE) {
  return champsAffiches(typeDocument, config).filter((c) => !c.automatique && !c.facultatif)
}

// Liste des champs vides (clés)
export function champsVides(typeDocument, valeurs, config = CONFIG_VIDE) {
  return champsObligatoires(typeDocument, config)
    .filter((c) => !String(valeurs[c.cle] ?? '').trim()).map((c) => c.cle)
}

// Libellés lisibles d'une liste de clés
export function libellesDe(typeDocument, cles, config = CONFIG_VIDE) {
  const tous = [...champsAffiches(typeDocument, config), ...FORMULAIRES[typeDocument].groupes.flatMap((g) => g.champs)]
  return cles.map((cle) => tous.find((c) => c.cle === cle)?.libelle || cle)
}

// Valeurs de départ du formulaire : depuis l'OCR ({cle: {valeur}}) ou depuis la base ({cle: 'texte'}).
// Tous les champs d'origine sont gardés, même retirés du formulaire : en modification, leurs valeurs déjà
// enregistrées sont renvoyées telles quelles (jamais effacées). Pour un nouveau document (nouveau=true),
// un champ retiré n'est pas rempli : on n'enregistre pas une lecture que personne n'a vérifiée.
export function valeursDepart(typeDocument, source = {}, config = CONFIG_VIDE, nouveau = false) {
  const depart = {}
  const retires = new Set(groupesEffectifs(typeDocument, config).flatMap((g) => g.retires).map((c) => c.cle))
  const tous = [...FORMULAIRES[typeDocument].groupes.flatMap((g) => g.champs),
    ...(config.champs || []).filter((c) => c.type_document === typeDocument).map(definitionAjoutee)]
  tous.forEach((c) => {
    const v = source[c.cle]
    depart[c.cle] = nouveau && retires.has(c.cle) ? '' : ((v && typeof v === 'object' ? v.valeur : v) ?? '')
  })
  return depart
}

// Colonnes affichées dans l'onglet « Données enregistrées »
export const COLONNES_HISTORIQUE = {
  carte_grise: [
    ['code_assure', 'Code'], ['nom', 'Assuré'], ['ville', 'Ville'], ['immatriculation', 'Immatriculation'],
    ['marque', 'Marque'], ['type_vehicule', 'Type'], ['genre', 'Genre'], ['usage', 'Usage'], ['zone', 'Zone'],
    ['energie', 'Énergie'], ['puissance', 'CV'], ['date_mec', 'Date MEC'], ['cree_par', 'Créé par'],
    ['date_creation', 'Enregistré le'],
  ],
  permis: [
    ['id_conducteur', 'N°'], ['nom', 'Nom'], ['prenom', 'Prénom'], ['date_naissance', 'Naissance'],
    ['lieu_naissance', 'Lieu de naissance'], ['sexe', 'Sexe'],
    ['categories', 'Type permis'], ['num_permis', 'N° permis'], ['date_delivrance', 'Délivré le'],
    ['lieu_delivrance', 'Lieu de délivrance'], ['cree_par', 'Créé par'], ['date_creation', 'Enregistré le'],
  ],
}
