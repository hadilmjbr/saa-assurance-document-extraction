import { useEffect, useState } from 'react'
import { enregistrerDocument, lireFormulaires, listerConducteurs } from '../api.js'
import { CONFIG_VIDE, FORMULAIRES, champsVides, groupesEffectifs, libellesDe, valeursDepart } from '../champs.js'
import { allerAuChamp } from '../outils.js'
import ChampsDocument from './ChampsDocument.jsx'
import VisionneuseDocument from './VisionneuseDocument.jsx'

const SEUIL_CONFIANCE = 0.6

export default function Formulaire({ resultat, apercu, rotation, nomFichier, onEnregistre, onAnnuler }) {
  const typeDocument = resultat.type_document
  const formulaire = FORMULAIRES[typeDocument]
  const extraits = resultat.champs
  const imageDocument = apercu
  const rotationAffichee = rotation

  // Valeurs du formulaire, pré-remplies avec ce que l'OCR a trouvé
  const [valeurs, setValeurs] = useState(() => valeursDepart(typeDocument, extraits, CONFIG_VIDE, true))
  const [modifies, setModifies] = useState({})
  const [manquants, setManquants] = useState([])
  const [enCours, setEnCours] = useState(false)
  const [erreur, setErreur] = useState(null)
  const [config, setConfig] = useState(CONFIG_VIDE) // réglages des champs (administrateur)
  const [conducteurs, setConducteurs] = useState([])

  // Réglages des champs (champs ajoutés, renommés, retirés) + conducteurs déjà enregistrés (carte grise)
  useEffect(() => {
    let annule = false
    lireFormulaires()
      .then((reglages) => {
        if (annule) return
        setConfig(reglages)
        // un champ retiré du formulaire n'est pas pré-rempli (lecture que personne ne vérifierait)
        const retires = groupesEffectifs(typeDocument, reglages).flatMap((g) => g.retires).map((d) => d.cle)
        setValeurs((v) => ({
          ...valeursDepart(typeDocument, extraits, reglages, true), // (+ champs ajoutés, vides)
          ...v,
          ...Object.fromEntries(retires.map((cle) => [cle, ''])),
        }))
      })
      .catch(() => {})
    if (typeDocument === 'carte_grise') listerConducteurs().then((l) => { if (!annule) setConducteurs(l) }).catch(() => {})
    return () => { annule = true }
  }, [typeDocument, extraits])

  // Après l'ajout / la modification d'un champ : nouveaux réglages, sans perdre ce qui est déjà saisi.
  // Un champ d'origine rétabli retrouve ce que l'OCR avait lu.
  async function rechargerConfig() {
    const reglages = await lireFormulaires()
    const depart = valeursDepart(typeDocument, extraits, reglages, true)
    setConfig(reglages)
    setValeurs((v) => {
      const suite = { ...depart, ...v }
      Object.keys(depart).forEach((cle) => { if (!String(v[cle] ?? '').trim() && depart[cle]) suite[cle] = depart[cle] })
      return suite
    })
  }

  // Compteurs : champs attendus sur le document + champs facultatifs que l'OCR a quand même trouvés
  const lus = groupesEffectifs(typeDocument, config).flatMap((g) => g.champs)
    .filter((c) => c.origine && !c.automatique && !c.facultatif && (!c.manuel || extraits[c.cle]?.valeur))
  const compte = { ok: 0, verifier: 0, absent: 0 }
  lus.forEach((c) => {
    const e = extraits[c.cle]
    compte[!e?.valeur ? 'absent' : e.confiance >= SEUIL_CONFIANCE ? 'ok' : 'verifier'] += 1
  })

  function changer(cle, valeur) {
    setValeurs((v) => ({ ...v, [cle]: valeur }))
    setModifies((m) => ({ ...m, [cle]: valeur !== (extraits[cle]?.valeur || '') }))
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
    if (vides.length) return signalerIncomplets(vides) // refus : il reste des champs vides
    setEnCours(true)
    setErreur(null)
    try {
      // champs retirés du formulaire : rien n'est enregistré pour eux sur un nouveau document
      const retires = groupesEffectifs(typeDocument, config).flatMap((g) => g.retires).map((d) => d.cle)
      const donnees = { ...valeurs, ...Object.fromEntries(retires.map((cle) => [cle, ''])) }
      const reponse = await enregistrerDocument(typeDocument, donnees)
      onEnregistre(reponse)
    } catch (e) {
      if (e.champsManquants?.length) signalerIncomplets(e.champsManquants)
      else setErreur(e.message)
    } finally {
      setEnCours(false)
    }
  }

  return (
    <form onSubmit={enregistrer} className="verification-page" noValidate>
      <section className="carte bandeau-resultat">
        <div>
          <h2>Vérifiez les informations lues</h2>
          <p className="aide">
            {formulaire.titre} · {nomFichier}
            {' '}· analysé en {resultat.duree_secondes} s.
            Comparez chaque champ avec le document, corrigez si nécessaire et complétez les champs vides.
          </p>
        </div>
        <div className="compteurs">
          <span className="compteur ok"><strong>{compte.ok}</strong> lus</span>
          <span className="compteur verifier"><strong>{compte.verifier}</strong> à vérifier</span>
          <span className="compteur absent"><strong>{compte.absent}</strong> non trouvés</span>
        </div>
      </section>

      {resultat.avertissement && <div className="alerte attention">{resultat.avertissement}</div>}

      <div className="verification">
        <aside className="colonne-document">
          <div className="carte">
            <h3>Document</h3>
            <VisionneuseDocument url={imageDocument} rotation={rotationAffichee} hauteur="haute" />
            <details className="texte-brut">
              <summary>Texte brut lu par l’OCR ({resultat.texte_brut.length} zones)</summary>
              <ul>
                {resultat.texte_brut.map((t, i) => (
                  <li key={i} dir="auto">{t.texte} <small>{Math.round(t.confiance * 100)} %</small></li>
                ))}
              </ul>
            </details>
          </div>
        </aside>

        <div className="colonne-formulaire">
          <ChampsDocument
            typeDocument={typeDocument}
            valeurs={valeurs}
            onChange={changer}
            extraits={extraits}
            modifies={modifies}
            manquants={manquants}
            config={config}
            conducteurs={conducteurs}
            onConfigChange={rechargerConfig}
          />
        </div>
      </div>

      <div className="barre-actions">
        <div className="barre-actions-contenu">
          {erreur ? <div className="alerte erreur compacte">{erreur}</div>
            : <span className="aide">* Champs obligatoires</span>}
          <div className="actions">
            <button type="button" className="bouton" onClick={onAnnuler} disabled={enCours}>Annuler</button>
            <button type="submit" className="bouton principal" disabled={enCours}>
              {enCours ? 'Enregistrement…' : '✓ Valider et enregistrer'}
            </button>
          </div>
        </div>
      </div>
    </form>
  )
}
