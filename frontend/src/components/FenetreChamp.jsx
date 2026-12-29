import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { creerChamp, modifierChamp, reglerChamp, retablirChamp } from '../api.js'

const TYPES = [['texte', 'Texte'], ['nombre', 'Nombre'], ['date', 'Date'], ['liste', 'Liste de choix']]
// Partie du formulaire -> table où le champ ajouté est rattaché (pour les colonnes de référence)
const DESTINATION = { assure: 'assure', vehicule: 'vehicule', autres: 'vehicule', conducteur: 'conducteur' }

/**
 * Petite fenêtre pour ajouter un champ dans une partie du formulaire, ou modifier un champ.
 *   mode 'ajout'   : nouveau champ dans la partie `groupe`
 *   mode 'ajoute'  : modifier un champ ajouté (nom, type, choix, obligatoire)
 *   mode 'origine' : champ lu par l'OCR -> seulement le nom affiché et obligatoire / facultatif
 */
export default function FenetreChamp({ mode, typeDocument, groupe, definition, colonnesLibres = {}, onFermer, onEnregistre }) {
  const source = definition?.source // champ ajouté, tel que renvoyé par le serveur
  const [libelle, setLibelle] = useState(definition?.libelle || '')
  const [type, setType] = useState(source?.type || 'texte')
  const [options, setOptions] = useState((source?.options || []).join('\n'))
  const [obligatoire, setObligatoire] = useState(definition ? !definition.facultatif : false)
  const [colonne, setColonne] = useState(source?.colonne_reference || '')
  const [erreur, setErreur] = useState(null)
  const [enCours, setEnCours] = useState(false)
  const premierChamp = useRef(null)

  const partie = mode === 'ajout' ? groupe : (source?.groupe || source?.destination)
  const colonnes = colonnesLibres[DESTINATION[partie]] || []
  const titre = mode === 'ajout' ? 'Ajouter un champ' : `Modifier le champ « ${definition.libelle} »`

  useEffect(() => { premierChamp.current?.focus() }, [])
  useEffect(() => {
    const echap = (e) => { if (e.key === 'Escape') onFermer() }
    window.addEventListener('keydown', echap)
    return () => window.removeEventListener('keydown', echap)
  }, [onFermer])

  async function executer(appel) {
    setEnCours(true)
    setErreur(null)
    try {
      await appel()
      onEnregistre()
    } catch (e) {
      setErreur(e.message)
      setEnCours(false)
    }
  }

  function enregistrer(evenement) {
    // la fenêtre est affichée par-dessus le formulaire du document : elle ne doit pas l'envoyer
    evenement.preventDefault()
    evenement.stopPropagation()
    if (!libelle.trim()) return setErreur('Écrivez le nom du champ.')
    const liste = options.split('\n').map((o) => o.trim()).filter(Boolean)
    if (mode !== 'origine' && type === 'liste' && !liste.length) return setErreur('Écrivez au moins un choix (un par ligne).')
    if (mode === 'origine') {
      return executer(() => reglerChamp(typeDocument, definition.cle, { libelle: libelle.trim(), obligatoire }))
    }
    const champ = { libelle: libelle.trim(), type, options: liste, obligatoire, colonne_reference: colonne || null }
    if (mode === 'ajout') return executer(() => creerChamp({ ...champ, type_document: typeDocument, groupe }))
    return executer(() => modifierChamp(definition.id, champ))
  }

  return createPortal(
    <div className="fenetre-fond" onMouseDown={(e) => { if (e.target === e.currentTarget) onFermer() }}>
      <form className="fenetre" role="dialog" aria-modal="true" aria-labelledby="fenetre-titre" onSubmit={enregistrer}>
        <h3 id="fenetre-titre">{titre}</h3>

        <label className="champ">
          <span>Nom du champ</span>
          <input ref={premierChamp} value={libelle} onChange={(e) => setLibelle(e.target.value)} maxLength={100}
                 placeholder="ex. Agence, Observation…" required />
        </label>
        {mode === 'origine' && definition.libelle !== definition.libelleOrigine && (
          <small className="aide">Nom d’origine : {definition.libelleOrigine}</small>
        )}

        {mode !== 'origine' && (
          <label className="champ">
            <span>Type</span>
            <select value={type} onChange={(e) => setType(e.target.value)}>
              {TYPES.map(([cle, nom]) => <option key={cle} value={cle}>{nom}</option>)}
            </select>
          </label>
        )}
        {mode !== 'origine' && type === 'liste' && (
          <label className="champ">
            <span>Choix (un par ligne)</span>
            <textarea rows={4} value={options} onChange={(e) => setOptions(e.target.value)} placeholder={'Choix 1\nChoix 2'} />
          </label>
        )}
        {mode !== 'origine' && colonnes.length > 0 && (
          <label className="champ">
            <span>Place dans le fichier CSV exporté (facultatif)</span>
            <select value={colonne} onChange={(e) => setColonne(e.target.value)}>
              <option value="">Nouvelle colonne à la fin du fichier (par défaut)</option>
              {colonnes.map((c) => <option key={c} value={c}>Remplir la colonne {c}</option>)}
            </select>
            <small className="champ-aide">
              Le fichier {DESTINATION[partie] === 'vehicule' ? 'VÉHICULE' : 'ASSURÉ'} contient des colonnes que
              l’application ne peut pas lire sur le document ({colonnes.join(', ')}) : elles restent vides.
              Si ce champ sert à remplir l’une d’elles, choisissez-la ; sinon, il est ajouté comme nouvelle colonne.
            </small>
          </label>
        )}

        <label className="case-a-cocher">
          <input type="checkbox" checked={obligatoire} onChange={(e) => setObligatoire(e.target.checked)} />
          Obligatoire (à remplir pour enregistrer)
        </label>

        {erreur && <div className="alerte erreur compacte">{erreur}</div>}

        <div className="actions">
          {mode === 'origine' && definition.regle && (
            <button type="button" className="bouton discret" disabled={enCours}
                    onClick={() => executer(() => retablirChamp(typeDocument, definition.cle))}>
              Remettre comme à l’origine
            </button>
          )}
          <button type="button" className="bouton" onClick={onFermer} disabled={enCours}>Annuler</button>
          <button type="submit" className="bouton principal" disabled={enCours}>
            {enCours ? 'Enregistrement…' : 'Enregistrer'}
          </button>
        </div>
      </form>
    </div>,
    document.body,
  )
}
