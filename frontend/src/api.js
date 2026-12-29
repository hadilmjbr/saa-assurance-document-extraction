// Appels au serveur Python (Flask). Chaque fonction renvoie les données ou lance une erreur lisible.
// La session (cookie) est envoyée automatiquement : même adresse que l'interface.

async function appel(url, options) {
  let reponse
  try {
    reponse = await fetch(url, { credentials: 'same-origin', ...options })
  } catch {
    throw new Error('Le serveur ne répond pas. Vérifiez votre connexion au réseau, puis réessayez.')
  }
  const donnees = await reponse.json().catch(() => ({}))
  if (!reponse.ok) {
    if (reponse.status === 401 && donnees.connexion_requise) {
      window.dispatchEvent(new Event('session-expiree')) // retour à la page de connexion
    }
    const erreur = new Error(donnees.erreur || `Erreur du serveur (${reponse.status}).`)
    erreur.champsManquants = donnees.champs_manquants || [] // champs vides refusés par le serveur
    erreur.statut = reponse.status
    throw erreur
  }
  return donnees
}

const JSON_ENTETE = { 'Content-Type': 'application/json' }
const envoyer = (url, methode, corps) => appel(url, { method: methode, headers: JSON_ENTETE, body: JSON.stringify(corps) })

// ---- Session et comptes
export const lireSession = () => appel('/api/session')
export const installer = (compte) => envoyer('/api/installation', 'POST', compte)
export const seConnecter = (identifiant, motDePasse) =>
  envoyer('/api/connexion', 'POST', { identifiant, mot_de_passe: motDePasse })
export const seDeconnecter = () => envoyer('/api/deconnexion', 'POST', {})
export const listerUtilisateurs = () => appel('/api/utilisateurs')
export const creerUtilisateur = (compte) => envoyer('/api/utilisateurs', 'POST', compte)
export const modifierUtilisateur = (id, modifications) => envoyer(`/api/utilisateurs/${id}`, 'PUT', modifications)

// ---- Champs des formulaires (administrateur, ou employé autorisé)
export const lireFormulaires = () => appel('/api/formulaires')
export const creerChamp = (champ) => envoyer('/api/champs', 'POST', champ)
export const modifierChamp = (id, champ) => envoyer(`/api/champs/${id}`, 'PUT', champ)
export const supprimerChamp = (id) => appel(`/api/champs/${id}`, { method: 'DELETE' })
export const restaurerChamp = (id) => envoyer(`/api/champs/${id}/restaurer`, 'POST', {})
export const reglerChamp = (typeDocument, cle, reglage) =>
  envoyer(`/api/reglages-champs/${typeDocument}/${cle}`, 'PUT', reglage)
export const retablirChamp = (typeDocument, cle) =>
  appel(`/api/reglages-champs/${typeDocument}/${cle}`, { method: 'DELETE' })

// ---- Documents
export function analyserDocument(typeDocument, fichier, rotation) {
  const formulaire = new FormData()
  formulaire.append('type_document', typeDocument)
  formulaire.append('image', fichier)
  formulaire.append('rotation', rotation)
  return appel('/api/analyser', { method: 'POST', body: formulaire })
}

// ---- Dossiers
export const enregistrerDocument = (typeDocument, donnees) =>
  envoyer('/api/enregistrer', 'POST', { type_document: typeDocument, donnees })
export const lireEnregistrement = (typeDocument, id) => appel(`/api/enregistrements/${typeDocument}/${id}`)
export const modifierEnregistrement = (typeDocument, id, donnees, version) =>
  envoyer(`/api/enregistrements/${typeDocument}/${id}`, 'PUT', { donnees, version })
export const listerEnregistrements = (typeDocument) => appel(`/api/enregistrements?type=${typeDocument}`)
export const supprimerEnregistrement = (typeDocument, id) =>
  appel(`/api/enregistrements/${typeDocument}/${id}`, { method: 'DELETE' })
export const listerConducteurs = () => appel('/api/conducteurs')
export const etatServeur = () => appel('/api/etat')

// ---- Wilayas : la liste des 58 (chargée une seule fois), et la wilaya d'une ville
let wilayasEnMemoire = null
export function listerWilayas() {
  if (!wilayasEnMemoire) wilayasEnMemoire = appel('/api/wilayas').catch((e) => { wilayasEnMemoire = null; throw e })
  return wilayasEnMemoire
}
export const wilayaDeVille = (ville) => appel(`/api/wilayas?ville=${encodeURIComponent(ville)}`)

// Télécharge un fichier d'export (rien n'est conservé sur le serveur).
// url : '/api/export/carte_grise', '/api/export/permis', '/api/export-reference/assure', '.../vehicule' ou '.../zip'
export async function telechargerCsv(url) {
  let reponse
  try {
    reponse = await fetch(url, { credentials: 'same-origin' })
  } catch {
    throw new Error('Le serveur ne répond pas. Vérifiez votre connexion au réseau, puis réessayez.')
  }
  if (!reponse.ok) {
    const donnees = await reponse.json().catch(() => ({}))
    if (reponse.status === 401) window.dispatchEvent(new Event('session-expiree'))
    throw new Error(donnees.erreur || 'Export impossible.')
  }
  const disposition = reponse.headers.get('Content-Disposition') || ''
  const nomFichier = (disposition.match(/filename="([^"]+)"/) || [])[1] || 'export'
  const lien = document.createElement('a')
  lien.href = URL.createObjectURL(await reponse.blob())
  lien.download = nomFichier
  document.body.appendChild(lien)
  lien.click()
  lien.remove()
  setTimeout(() => URL.revokeObjectURL(lien.href), 1000)
  return { nomFichier }
}

// ---- Mot de passe oublié (sans être connecté)
export const demanderReinitialisation = (email) => envoyer('/api/mot-de-passe/oublie', 'POST', { email })
export const verifierLienReinitialisation = (jeton) => appel(`/api/mot-de-passe/lien?jeton=${encodeURIComponent(jeton)}`)
export const reinitialiserMotDePasse = (jeton, motDePasse) =>
  envoyer('/api/mot-de-passe/reinitialiser', 'POST', { jeton, mot_de_passe: motDePasse })
