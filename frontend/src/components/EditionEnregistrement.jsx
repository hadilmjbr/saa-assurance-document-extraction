import { useEffect, useState } from 'react'
import { lireEnregistrement, lireFormulaires, listerConducteurs, modifierEnregistrement } from '../api.js'
import { CONFIG_VIDE, FORMULAIRES, champsVides, libellesDe, valeursDepart } from '../champs.js'
import { allerAuChamp } from '../outils.js'
import BoutonCsv from './BoutonCsv.jsx'
import ChampsDocument from './ChampsDocument.jsx'

// Vérifier et modifier un dossier déjà en base
export default function EditionEnregistrement({ typeDocument, id, onRetour }) {
  const [valeurs, setValeurs] = useState(null)
  const [initiales, setInitiales] = useState({})
  const [code, setCode] = useState('')
  const [version, setVersion] = useState(null) // repère : refuse d'écraser une modification faite entre-temps
  const [config, setConfig] = useState(CONFIG_VIDE) // réglages des champs du formulaire
  const [source, setSource] = useState({}) // dossier tel que lu dans la base
  const [conducteurs, setConducteurs] = useState([])
  const [manquants, setManquants] = useState([])
  const [enCours, setEnCours] = useState(false)
  const [erreur, setErreur] = useState(null)
  const [succes, setSucces] = useState(null)
  const [rechargement, setRechargement] = useState(0)

  useEffect(() => {
    let annule = false
    const carteGrise = typeDocument === 'carte_grise'
    Promise.all([
      lireEnregistrement(typeDocument, id),
      lireFormulaires(),
      carteGrise ? listerConducteurs() : Promise.resolve([]),
    ])
      .then(([{ donnees }, reglages, listeConducteurs]) => {
        if (annule) return
        const depart = valeursDepart(typeDocument, donnees, reglages)
        setConfig(reglages)
        setSource(donnees)
        setConducteurs(listeConducteurs)
        setValeurs(depart)
        setInitiales(depart)
        setCode(donnees.code || '')
        setVersion(donnees._version)
      })
      .catch((e) => { if (!annule) setErreur(e.message) })
    return () => { annule = true }
  }, [typeDocument, id, rechargement])

  // Après l'ajout / la modification d'un champ : nouveaux réglages, sans perdre ce qui est en cours de saisie.
  // Un champ rétabli retrouve la valeur déjà enregistrée dans ce dossier.
  async function rechargerConfig() {
    const reglages = await lireFormulaires()
    const depart = valeursDepart(typeDocument, source, reglages)
    setConfig(reglages)
    setValeurs((v) => ({ ...depart, ...v }))
    setInitiales((v) => ({ ...depart, ...v }))
  }

  function changer(cle, valeur) {
    setValeurs((v) => ({ ...v, [cle]: valeur }))
    setSucces(null)
    if (String(valeur).trim()) setManquants((liste) => liste.filter((c) => c !== cle))
  }

  function signalerIncomplets(cles) {
    setManquants(cles)
    setErreur(`Champs incomplets (${cles.length}) : ${libellesDe(typeDocument, cles, config).join(', ')}. `
              + 'Remplissez tous les champs obligatoires pour enregistrer.')
    allerAuChamp(cles[0])
  }

  async function enregistrer(evenement) {
    evenement.preventDefault()
    const vides = champsVides(typeDocument, valeurs, config)
    if (vides.length) return signalerIncomplets(vides)
    setEnCours(true)
    setErreur(null)
    try {
      const reponse = await modifierEnregistrement(typeDocument, id, valeurs, version)
      setRechargement((n) => n + 1) // relit le dossier (nouvelle version)
      setSucces(reponse.message)
    } catch (e) {
      if (e.champsManquants?.length) signalerIncomplets(e.champsManquants)
      else setErreur(e.message)
    } finally {
      setEnCours(false)
    }
  }

  const modifies = valeurs
    ? Object.fromEntries(Object.keys(valeurs).map((c) => [c, valeurs[c] !== initiales[c]])) : {}
  const titre = typeDocument === 'carte_grise' ? `Véhicule n° ${id} et son assuré` : `Conducteur n° ${id}`

  return (
    <form onSubmit={enregistrer} className="verification-page" noValidate>
      <section className="carte bandeau-resultat">
        <div>
          <h2>Vérifier / modifier : {titre}</h2>
          <p className="aide">{FORMULAIRES[typeDocument].titre} · corrigez les champs puis enregistrez les modifications.</p>
        </div>
        <div className="actions">
          <BoutonCsv typeDocument={typeDocument} />
          <button type="button" className="bouton" onClick={onRetour}>← Retour à la liste</button>
        </div>
      </section>

      {!valeurs && !erreur && <p className="vide">Chargement…</p>}
      {valeurs && (
        <div className="edition-champs">
          <ChampsDocument typeDocument={typeDocument} valeurs={valeurs} onChange={changer}
                          modifies={modifies} manquants={manquants} codeAutomatique={code} modeEdition
                          config={config} conducteurs={conducteurs} onConfigChange={rechargerConfig} />
        </div>
      )}

      <div className="barre-actions">
        <div className="barre-actions-contenu">
          {erreur ? <div className="alerte erreur compacte">{erreur}</div>
            : succes ? <div className="alerte succes compacte">✓ {succes}</div>
              : <span className="aide">* Champs obligatoires</span>}
          <div className="actions">
            <button type="button" className="bouton" onClick={onRetour} disabled={enCours}>Fermer</button>
            <button type="submit" className="bouton principal" disabled={enCours || !valeurs}>
              {enCours ? 'Enregistrement…' : '✓ Enregistrer les modifications'}
            </button>
          </div>
        </div>
      </div>
    </form>
  )
}
