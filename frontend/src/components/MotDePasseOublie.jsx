import { useState } from 'react'
import { demanderReinitialisation } from '../api.js'

// « Mot de passe oublié ? » : l'employé saisit son adresse e-mail et reçoit un lien de réinitialisation.
export default function MotDePasseOublie({ emailDepart = '', onRetour }) {
  const [email, setEmail] = useState(emailDepart)
  const [message, setMessage] = useState(null)
  const [erreur, setErreur] = useState(null)
  const [enCours, setEnCours] = useState(false)

  async function valider(evenement) {
    evenement.preventDefault()
    setErreur(null)
    setEnCours(true)
    try {
      setMessage((await demanderReinitialisation(email)).message)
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
        <h1>Mot de passe oublié</h1>
        {message ? (
          <>
            <div className="alerte succes" role="status">{message}</div>
            <button type="button" className="bouton principal grand" onClick={onRetour}>Retour à la connexion</button>
          </>
        ) : (
          <>
            <p className="aide">
              Saisissez l’adresse e-mail de votre compte : vous recevrez un lien pour choisir un nouveau mot de passe.
            </p>
            <label className="champ">
              <span>Adresse e-mail</span>
              <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username"
                     placeholder="nom@exemple.com" required autoFocus />
            </label>
            {erreur && <div className="alerte erreur">{erreur}</div>}
            <button type="submit" className="bouton principal grand" disabled={enCours}>
              {enCours ? 'Envoi…' : 'Recevoir le lien par e-mail'}
            </button>
            <button type="button" className="bouton discret" onClick={onRetour}>← Retour à la connexion</button>
          </>
        )}
      </form>
    </div>
  )
}
