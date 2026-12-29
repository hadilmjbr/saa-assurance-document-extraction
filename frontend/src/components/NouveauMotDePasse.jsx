import { useEffect, useState } from 'react'
import { reinitialiserMotDePasse, verifierLienReinitialisation } from '../api.js'
import ChampMotDePasse from './ChampMotDePasse.jsx'

// Page ouverte depuis le lien reçu par e-mail (…/?reinitialisation=…) : choix du nouveau mot de passe.
export default function NouveauMotDePasse({ jeton, onTermine }) {
  const [valable, setValable] = useState(null) // null = vérification en cours
  const [motDePasse, setMotDePasse] = useState('')
  const [confirmation, setConfirmation] = useState('')
  const [erreur, setErreur] = useState(null)
  const [succes, setSucces] = useState(null)
  const [enCours, setEnCours] = useState(false)

  useEffect(() => {
    verifierLienReinitialisation(jeton)
      .then((r) => setValable(r.valable))
      .catch((e) => { setValable(false); setErreur(e.message) })
  }, [jeton])

  async function valider(evenement) {
    evenement.preventDefault()
    setErreur(null)
    if (motDePasse !== confirmation) {
      setErreur('Les deux mots de passe ne sont pas identiques.')
      return
    }
    setEnCours(true)
    try {
      setSucces((await reinitialiserMotDePasse(jeton, motDePasse)).message)
    } catch (e) {
      setErreur(e.message)
    } finally {
      setEnCours(false)
    }
  }

  return (
    <div className="page-connexion">
      <form className="carte carte-connexion" onSubmit={valider}>
        <img src="/logo_saa.png" alt="SAA Assurances" className="logo-connexion" />
        <h1>Nouveau mot de passe</h1>
        {valable === null && <p className="aide">Vérification du lien…</p>}
        {succes && (
          <>
            <div className="alerte succes" role="status">{succes}</div>
            <button type="button" className="bouton principal grand" onClick={onTermine}>Se connecter</button>
          </>
        )}
        {valable === false && !succes && (
          <>
            <div className="alerte erreur">
              {erreur || 'Ce lien n’est plus valable (déjà utilisé ou expiré). Faites une nouvelle demande depuis la page de connexion.'}
            </div>
            <button type="button" className="bouton principal grand" onClick={onTermine}>Retour à la connexion</button>
          </>
        )}
        {valable && !succes && (
          <>
            <p className="aide">Choisissez votre nouveau mot de passe (8 caractères minimum).</p>
            <label className="champ">
              <span>Nouveau mot de passe</span>
              <ChampMotDePasse value={motDePasse} onChange={(e) => setMotDePasse(e.target.value)}
                               autoComplete="new-password" required minLength={8} />
            </label>
            <label className="champ">
              <span>Confirmer le mot de passe</span>
              <ChampMotDePasse value={confirmation} onChange={(e) => setConfirmation(e.target.value)}
                               autoComplete="new-password" required minLength={8} />
            </label>
            {erreur && <div className="alerte erreur">{erreur}</div>}
            <button type="submit" className="bouton principal grand" disabled={enCours}>
              {enCours ? 'Enregistrement…' : 'Enregistrer le nouveau mot de passe'}
            </button>
          </>
        )}
      </form>
    </div>
  )
}
