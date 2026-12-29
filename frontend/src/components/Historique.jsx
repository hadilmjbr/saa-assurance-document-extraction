import { useEffect, useState } from 'react'
import { listerEnregistrements, supprimerEnregistrement } from '../api.js'
import { COLONNES_HISTORIQUE } from '../champs.js'
import BoutonCsv from './BoutonCsv.jsx'
import EditionEnregistrement from './EditionEnregistrement.jsx'

// edition : {typeDocument, id} de l'enregistrement ouvert pour vérification / modification (géré par App)
export default function Historique({ visible, edition, onEdition, estAdmin }) {
  const [typeDocument, setTypeDocument] = useState('carte_grise')
  const [lignes, setLignes] = useState(null) // null = en cours de chargement
  const [erreur, setErreur] = useState(null)
  const [version, setVersion] = useState(0) // augmente après une suppression / modification pour recharger
  const [recherche, setRecherche] = useState('')

  // Recharge la liste à chaque ouverture de l'onglet, changement de type, suppression ou modification
  useEffect(() => {
    if (!visible || edition) return
    let annule = false
    listerEnregistrements(typeDocument)
      .then((resultat) => { if (!annule) { setLignes(resultat); setErreur(null) } })
      .catch((e) => { if (!annule) { setLignes([]); setErreur(e.message) } })
    return () => { annule = true }
  }, [visible, typeDocument, version, edition])

  function changerType(nouveau) {
    setLignes(null)
    setTypeDocument(nouveau)
  }

  async function supprimer(ligne) {
    const id = typeDocument === 'carte_grise' ? ligne.id_vehicule : ligne.id_conducteur
    if (!window.confirm(`Supprimer l'enregistrement n° ${id} ?`)) return
    try {
      await supprimerEnregistrement(typeDocument, id)
      setVersion((v) => v + 1)
    } catch (e) {
      setErreur(e.message)
    }
  }

  if (edition) {
    return (
      <EditionEnregistrement
        key={`${edition.typeDocument}-${edition.id}`}
        typeDocument={edition.typeDocument}
        id={edition.id}
        onRetour={() => {
          setTypeDocument(edition.typeDocument)
          setLignes(null)
          setVersion((v) => v + 1)
          onEdition(null)
        }}
      />
    )
  }

  const colonnes = COLONNES_HISTORIQUE[typeDocument]
  const filtre = recherche.trim().toLowerCase()
  const lignesAffichees = (lignes || []).filter(
    (ligne) => !filtre || Object.values(ligne).some((v) => String(v ?? '').toLowerCase().includes(filtre)),
  )

  return (
    <section className="carte">
      <div className="historique-entete">
        <h2>Dossiers enregistrés</h2>
        <div className="historique-outils">
          <input
            className="recherche"
            type="search"
            placeholder="🔍 Rechercher…"
            value={recherche}
            onChange={(e) => setRecherche(e.target.value)}
          />
          <div className="segments">
            <button className={typeDocument === 'carte_grise' ? 'actif' : ''} onClick={() => changerType('carte_grise')}>
              Assurés / véhicules
            </button>
            <button className={typeDocument === 'permis' ? 'actif' : ''} onClick={() => changerType('permis')}>
              Conducteurs
            </button>
          </div>
        </div>
      </div>

      <div className="barre-csv">
        {typeDocument === 'carte_grise' ? (
          <>
            <BoutonCsv typeDocument="assure" principal />
            <BoutonCsv typeDocument="vehicule" principal />
            <BoutonCsv typeDocument="zip" principal />
            <BoutonCsv typeDocument="carte_grise" />
          </>
        ) : (
          <BoutonCsv typeDocument="permis" principal />
        )}
      </div>

      {erreur && <div className="alerte erreur">{erreur}</div>}
      {lignes === null && <p className="vide">Chargement…</p>}
      {lignes !== null && !erreur && lignesAffichees.length === 0 && (
        <p className="vide">{filtre ? 'Aucun résultat pour cette recherche.' : 'Aucun enregistrement pour le moment.'}</p>
      )}

      {lignesAffichees.length > 0 && (
        <div className="tableau-defilant">
          <table>
            <thead>
              <tr>
                {colonnes.map(([cle, titre]) => <th key={cle}>{titre}</th>)}
                <th></th>
              </tr>
            </thead>
            <tbody>
              {lignesAffichees.map((ligne) => {
                const id = typeDocument === 'carte_grise' ? ligne.id_vehicule : ligne.id_conducteur
                return (
                  <tr key={id}>
                    {colonnes.map(([cle]) => <td key={cle} dir="auto">{ligne[cle] ?? '—'}</td>)}
                    <td className="actions-ligne">
                      <button className="bouton petit" onClick={() => onEdition({ typeDocument, id })}>
                        Vérifier / Modifier
                      </button>
                      {estAdmin && (
                        <button className="bouton petit danger" onClick={() => supprimer(ligne)}>Supprimer</button>
                      )}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
