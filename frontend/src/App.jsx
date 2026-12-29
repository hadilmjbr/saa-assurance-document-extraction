import { useEffect, useState } from 'react'
import { etatServeur, lireSession, seDeconnecter } from './api.js'
import Connexion from './components/Connexion.jsx'
import Historique from './components/Historique.jsx'
import NouveauDocument from './components/NouveauDocument.jsx'
import NouveauMotDePasse from './components/NouveauMotDePasse.jsx'
import Utilisateurs from './components/Utilisateurs.jsx'

export default function App() {
  const [session, setSession] = useState(null) // { utilisateur, installation_necessaire }
  const [onglet, setOnglet] = useState('nouveau')
  const [alerteServeur, setAlerteServeur] = useState(null)
  const [edition, setEdition] = useState(null) // dossier ouvert pour vérification / modification
  // Lien « mot de passe oublié » reçu par e-mail : …/?reinitialisation=<jeton>
  const [jetonReinitialisation, setJetonReinitialisation] = useState(
    () => new URLSearchParams(window.location.search).get('reinitialisation'))

  // Au chargement : session en cours ? base de données prête ?
  useEffect(() => {
    lireSession()
      .then(setSession)
      .catch((e) => { setSession({ utilisateur: null, installation_necessaire: false }); setAlerteServeur(e.message) })
    etatServeur()
      .then((etat) => setAlerteServeur(etat.bdd.ok ? null : etat.bdd.message))
      .catch((e) => setAlerteServeur(e.message))
  }, [])

  // Session expirée ou compte désactivé (réponse 401 du serveur) : retour à la connexion
  useEffect(() => {
    const expiree = () => setSession((s) => (s ? { ...s, utilisateur: null } : s))
    window.addEventListener('session-expiree', expiree)
    return () => window.removeEventListener('session-expiree', expiree)
  }, [])

  const utilisateur = session?.utilisateur
  const estAdmin = utilisateur?.role === 'admin'

  function ouvrirEnregistrement(typeDocument, id) {
    setEdition({ typeDocument, id })
    setOnglet('historique')
  }

  async function deconnexion() {
    await seDeconnecter().catch(() => {})
    setSession({ utilisateur: null, installation_necessaire: false })
    setOnglet('nouveau')
    setEdition(null)
  }

  if (jetonReinitialisation) {
    return (
      <NouveauMotDePasse jeton={jetonReinitialisation} onTermine={() => {
        window.history.replaceState(null, '', window.location.pathname) // le lien disparaît de la barre d'adresse
        setJetonReinitialisation(null)
        setSession({ utilisateur: null, installation_necessaire: false })
      }} />
    )
  }
  if (!session) return <p className="vide">Chargement…</p>
  if (!utilisateur) {
    return (
      <>
        {alerteServeur && <div className="alerte erreur alerte-connexion">{alerteServeur}</div>}
        <Connexion installation={session.installation_necessaire}
                   onConnecte={(u) => setSession({ utilisateur: u, installation_necessaire: false })} />
      </>
    )
  }

  const onglets = [
    ['nouveau', 'Nouveau document'],
    ['historique', 'Dossiers'],
    ...(estAdmin ? [['utilisateurs', 'Utilisateurs']] : []),
  ]

  return (
    <div className="page">
      <header className="entete">
        <div className="entete-contenu">
          <img src="/logo_saa.png" alt="SAA Assurances" className="logo" />
          <div className="titre">
            <h1>Saisie automatique des documents</h1>
            <p>{estAdmin ? 'Espace administrateur' : 'Espace employé'} · carte grise et permis de conduire</p>
          </div>
          <nav className="onglets">
            {onglets.map(([cle, nom]) => (
              <button key={cle} className={onglet === cle ? 'actif' : ''}
                      onClick={() => { if (cle === 'historique') setEdition(null); setOnglet(cle) }}>
                {nom}
              </button>
            ))}
          </nav>
          <div className="compte">
            <span className="compte-nom">{utilisateur.nom_complet}</span>
            <span className="compte-role">{estAdmin ? 'Administrateur' : 'Employé'}</span>
            <button className="bouton-deconnexion" onClick={deconnexion}>Déconnexion</button>
          </div>
        </div>
      </header>

      <main>
        {alerteServeur && <div className="alerte erreur">{alerteServeur}</div>}
        {/* Les onglets restent chargés : on ne perd pas la saisie en changeant d'onglet */}
        <div hidden={onglet !== 'nouveau'}>
          <NouveauDocument
            onVoirHistorique={() => { setEdition(null); setOnglet('historique') }}
            onModifier={ouvrirEnregistrement}
          />
        </div>
        <div hidden={onglet !== 'historique'}>
          <Historique visible={onglet === 'historique'} edition={edition} onEdition={setEdition} estAdmin={estAdmin} />
        </div>
        {estAdmin && onglet === 'utilisateurs' && <Utilisateurs moi={utilisateur} />}
      </main>
    </div>
  )
}
