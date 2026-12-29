import { useState } from 'react'
import { installer, seConnecter } from '../api.js'
import ChampMotDePasse from './ChampMotDePasse.jsx'
import MotDePasseOublie from './MotDePasseOublie.jsx'

// Page de connexion. Au tout premier lancement (aucun compte), elle sert à créer le compte administrateur.
export default function Connexion({ installation, onConnecte }) {
  const [identifiant, setIdentifiant] = useState('')
  const [nomComplet, setNomComplet] = useState('')
  const [motDePasse, setMotDePasse] = useState('')
  const [confirmation, setConfirmation] = useState('')
  const [erreur, setErreur] = useState(null)
  const [enCours, setEnCours] = useState(false)
  const [oubli, setOubli] = useState(false)

  async function valider(evenement) {
    evenement.preventDefault()
    setErreur(null)
    if (installation && motDePasse !== confirmation) {
      setErreur('Les deux mots de passe ne sont pas identiques.')
      return
    }
    setEnCours(true)
    try {
      const reponse = installation
        ? await installer({ identifiant, nom_complet: nomComplet, mot_de_passe: motDePasse })
        : await seConnecter(identifiant, motDePasse)
      onConnecte(reponse.utilisateur)
    } catch (e) {
      setErreur(e.message)
    } finally {
      setEnCours(false)
    }
  }

  if (oubli) return <MotDePasseOublie emailDepart={identifiant} onRetour={() => setOubli(false)} />

  return (
    <div className="page-connexion">
      <form className="carte carte-connexion" onSubmit={valider}>
        <img src="/logo_saa.png" alt="SAA Assurances" className="logo-connexion" />
        <h1>{installation ? 'Première installation' : 'Connexion'}</h1>
        <p className="aide">
          {installation
            ? 'Aucun compte n’existe encore : créez le compte administrateur. Il pourra ensuite créer les comptes des employés.'
            : 'Saisie automatique des cartes grises et permis de conduire'}
        </p>

        <label className="champ">
          <span>Adresse e-mail</span>
          <input type="email" value={identifiant} onChange={(e) => setIdentifiant(e.target.value)} autoComplete="username"
                 placeholder="nom@exemple.com" required autoFocus />
        </label>
        {installation && (
          <label className="champ">
            <span>Nom complet</span>
            <input value={nomComplet} onChange={(e) => setNomComplet(e.target.value)} required />
          </label>
        )}
        <label className="champ">
          <span>Mot de passe</span>
          <ChampMotDePasse value={motDePasse} onChange={(e) => setMotDePasse(e.target.value)}
                           autoComplete={installation ? 'new-password' : 'current-password'} required />
        </label>
        {installation && (
          <>
            <label className="champ">
              <span>Confirmer le mot de passe</span>
              <ChampMotDePasse value={confirmation} onChange={(e) => setConfirmation(e.target.value)}
                               autoComplete="new-password" required />
            </label>
            <small className="aide">8 caractères minimum.</small>
          </>
        )}

        {erreur && <div className="alerte erreur">{erreur}</div>}
        <button type="submit" className="bouton principal grand" disabled={enCours}>
          {enCours ? 'Veuillez patienter…' : installation ? 'Créer le compte administrateur' : 'Se connecter'}
        </button>
        {!installation && (
          <button type="button" className="bouton discret lien-oubli" onClick={() => setOubli(true)}>
            Mot de passe oublié ?
          </button>
        )}
      </form>
    </div>
  )
}
