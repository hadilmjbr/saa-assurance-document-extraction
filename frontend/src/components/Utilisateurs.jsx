import { useEffect, useState } from 'react'
import { creerUtilisateur, listerUtilisateurs, modifierUtilisateur } from '../api.js'
import ChampMotDePasse from './ChampMotDePasse.jsx'

const VIDE = { identifiant: '', nom_complet: '', mot_de_passe: '', role: 'employe', peut_gerer_champs: false }

// Gestion des comptes (administrateur) : créer, modifier, réinitialiser le mot de passe, activer / désactiver
export default function Utilisateurs({ moi }) {
  const [comptes, setComptes] = useState(null)
  const [erreur, setErreur] = useState(null)
  const [message, setMessage] = useState(null)
  const [nouveau, setNouveau] = useState(VIDE)
  const [edition, setEdition] = useState(null) // { id, nom_complet, role, mot_de_passe }
  const [version, setVersion] = useState(0)

  useEffect(() => {
    let annule = false
    listerUtilisateurs()
      .then((liste) => { if (!annule) setComptes(liste) })
      .catch((e) => { if (!annule) setErreur(e.message) })
    return () => { annule = true }
  }, [version])

  async function action(appel, texte) {
    setErreur(null)
    setMessage(null)
    try {
      await appel()
      setMessage(texte)
      setVersion((v) => v + 1)
      return true
    } catch (e) {
      setErreur(e.message)
      return false
    }
  }

  async function creer(evenement) {
    evenement.preventDefault()
    if (await action(() => creerUtilisateur(nouveau), `Compte « ${nouveau.identifiant} » créé.`)) setNouveau(VIDE)
  }

  async function enregistrerEdition(evenement) {
    evenement.preventDefault()
    const modifications = { nom_complet: edition.nom_complet, role: edition.role, peut_gerer_champs: edition.peut_gerer_champs }
    if (edition.mot_de_passe) modifications.mot_de_passe = edition.mot_de_passe
    if (await action(() => modifierUtilisateur(edition.id, modifications), 'Compte modifié.')) setEdition(null)
  }

  function basculer(compte) {
    const verbe = compte.actif ? 'Désactiver' : 'Réactiver'
    if (compte.actif && !window.confirm(`${verbe} le compte « ${compte.identifiant} » ? Il ne pourra plus se connecter.`)) return
    action(() => modifierUtilisateur(compte.id, { actif: !compte.actif }), `Compte ${compte.actif ? 'désactivé' : 'réactivé'}.`)
  }

  return (
    <div className="page-admin">
      <section className="carte">
        <header className="carte-entete">
          <h2>Utilisateurs</h2>
          <p>Chaque employé se connecte avec sa propre adresse e-mail et son mot de passe. Un compte désactivé ne peut plus se connecter ;
            ses dossiers restent enregistrés.</p>
        </header>
        {erreur && <div className="alerte erreur">{erreur}</div>}
        {message && <div className="alerte succes">✓ {message}</div>}
        {comptes === null ? <p className="vide">Chargement…</p> : (
          <div className="tableau-defilant">
            <table>
              <thead>
                <tr><th>Adresse e-mail</th><th>Nom complet</th><th>Rôle</th><th>Modifier les champs</th><th>État</th><th>Dernière connexion</th><th></th></tr>
              </thead>
              <tbody>
                {comptes.map((c) => (
                  <tr key={c.id} className={c.actif ? '' : 'ligne-inactive'}>
                    <td><strong>{c.identifiant}</strong>{c.id === moi.id && <small className="aide"> (vous)</small>}</td>
                    <td>{c.nom_complet}</td>
                    <td><span className={`pastille ${c.role === 'admin' ? 'auto' : 'manuel'}`}>{c.role === 'admin' ? 'Administrateur' : 'Employé'}</span></td>
                    <td>{c.role === 'admin' ? 'Oui (administrateur)' : c.peut_gerer_champs ? 'Autorisé' : 'Non'}</td>
                    <td><span className={`pastille ${c.actif ? 'ok' : 'absent'}`}>{c.actif ? 'Actif' : 'Désactivé'}</span></td>
                    <td>{c.derniere_connexion || '—'}</td>
                    <td className="actions-ligne">
                      <button className="bouton petit" onClick={() => setEdition({ id: c.id, identifiant: c.identifiant, nom_complet: c.nom_complet, role: c.role, mot_de_passe: '', peut_gerer_champs: c.peut_gerer_champs })}>
                        Modifier
                      </button>
                      {c.id !== moi.id && (
                        <button className={`bouton petit ${c.actif ? 'danger' : ''}`} onClick={() => basculer(c)}>
                          {c.actif ? 'Désactiver' : 'Réactiver'}
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {edition && (
        <form className="carte" onSubmit={enregistrerEdition}>
          <h3>Modifier le compte « {edition.identifiant} »</h3>
          <div className="grille">
            <label className="champ"><span>Nom complet</span>
              <input value={edition.nom_complet} onChange={(e) => setEdition({ ...edition, nom_complet: e.target.value })} required />
            </label>
            <label className="champ"><span>Rôle</span>
              <select value={edition.role} onChange={(e) => setEdition({ ...edition, role: e.target.value })} disabled={edition.id === moi.id}>
                <option value="employe">Employé</option>
                <option value="admin">Administrateur</option>
              </select>
            </label>
            <label className="champ"><span>Nouveau mot de passe (facultatif)</span>
              <ChampMotDePasse value={edition.mot_de_passe} autoComplete="new-password" placeholder="Laisser vide pour ne pas changer"
                               onChange={(e) => setEdition({ ...edition, mot_de_passe: e.target.value })} />
            </label>
            {edition.role === 'employe' && (
              <label className="case-a-cocher">
                <input type="checkbox" checked={Boolean(edition.peut_gerer_champs)}
                       onChange={(e) => setEdition({ ...edition, peut_gerer_champs: e.target.checked })} />
                Peut ajouter / modifier / supprimer les champs des formulaires
              </label>
            )}
          </div>
          <div className="actions">
            <button type="button" className="bouton" onClick={() => setEdition(null)}>Annuler</button>
            <button type="submit" className="bouton principal">Enregistrer</button>
          </div>
        </form>
      )}

      <form className="carte" onSubmit={creer}>
        <h3>Créer un compte</h3>
        <div className="grille">
          <label className="champ"><span>Adresse e-mail</span>
            <input type="email" value={nouveau.identifiant} onChange={(e) => setNouveau({ ...nouveau, identifiant: e.target.value })}
                   required placeholder="ex. k.benali@saa.dz" autoComplete="off" />
          </label>
          <label className="champ"><span>Nom complet</span>
            <input value={nouveau.nom_complet} onChange={(e) => setNouveau({ ...nouveau, nom_complet: e.target.value })} required />
          </label>
          <label className="champ"><span>Mot de passe (8 caractères min.)</span>
            <ChampMotDePasse value={nouveau.mot_de_passe} autoComplete="new-password"
                             onChange={(e) => setNouveau({ ...nouveau, mot_de_passe: e.target.value })} required />
          </label>
          <label className="champ"><span>Rôle</span>
            <select value={nouveau.role} onChange={(e) => setNouveau({ ...nouveau, role: e.target.value })}>
              <option value="employe">Employé</option>
              <option value="admin">Administrateur</option>
            </select>
          </label>
          {nouveau.role === 'employe' && (
            <label className="case-a-cocher">
              <input type="checkbox" checked={nouveau.peut_gerer_champs}
                     onChange={(e) => setNouveau({ ...nouveau, peut_gerer_champs: e.target.checked })} />
              Peut ajouter / modifier / supprimer les champs des formulaires
            </label>
          )}
        </div>
        <div className="actions">
          <button type="submit" className="bouton principal">+ Créer le compte</button>
        </div>
      </form>
    </div>
  )
}
