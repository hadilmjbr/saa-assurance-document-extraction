import { useEffect, useRef, useState } from 'react'
import { analyserDocument } from '../api.js'
import BoutonCsv from './BoutonCsv.jsx'
import Etapes from './Etapes.jsx'
import Formulaire from './Formulaire.jsx'
import VisionneuseDocument from './VisionneuseDocument.jsx'

const FORMATS = ['image/jpeg', 'image/png']

const TYPES = {
  carte_grise: { titre: 'Carte grise', detail: "Certificat d'immatriculation du véhicule", icone: '🚗', donne: 'Assuré + véhicule' },
  permis: { titre: 'Permis de conduire', detail: 'Permis biométrique ou ancien modèle', icone: '🪪', donne: 'Conducteur' },
}

// Messages affichés pendant l'analyse (pour savoir ce qui se passe)
const PHASES = [
  [0, "Préparation de l'image (OpenCV)…"],
  [3, 'Détection des zones de texte…'],
  [8, 'Lecture du texte en français et en arabe (EasyOCR)…'],
  [30, 'Extraction des informations…'],
  [50, 'Presque terminé, merci de patienter…'],
]

export default function NouveauDocument({ onVoirHistorique, onModifier }) {
  const [typeDocument, setTypeDocument] = useState(null)
  const [fichier, setFichier] = useState(null)
  const [apercu, setApercu] = useState(null)
  const [rotation, setRotation] = useState(0)
  const [analyseEnCours, setAnalyseEnCours] = useState(false)
  const [secondes, setSecondes] = useState(0)
  const [resultat, setResultat] = useState(null)
  const [erreur, setErreur] = useState(null)
  const [succes, setSucces] = useState(null)
  const [survol, setSurvol] = useState(false)
  const champFichier = useRef(null)

  useEffect(() => {
    if (!analyseEnCours) return
    const minuteur = setInterval(() => setSecondes((s) => s + 1), 1000)
    return () => clearInterval(minuteur)
  }, [analyseEnCours])

  const etape = succes ? 3 : resultat ? 2 : typeDocument ? 1 : 0

  function choisirType(cle) {
    setTypeDocument(cle)
    setResultat(null)
    setErreur(null)
  }

  function choisirFichier(nouveau) {
    if (!nouveau) return
    // Images seulement : JPG, JPEG, PNG (le serveur vérifie aussi le contenu réel du fichier)
    if (!FORMATS.includes(nouveau.type) && !/\.(jpe?g|png)$/i.test(nouveau.name)) {
      setErreur('Format non pris en charge. Choisissez une image JPG, JPEG ou PNG.')
      if (champFichier.current) champFichier.current.value = ''
      return
    }
    if (apercu && apercu.startsWith('blob:')) URL.revokeObjectURL(apercu)
    setFichier(nouveau)
    setRotation(0)
    setResultat(null)
    setErreur(null)
    setApercu(URL.createObjectURL(nouveau))
  }

  async function analyser() {
    setSecondes(0)
    setAnalyseEnCours(true)
    setErreur(null)
    setResultat(null)
    try {
      setResultat(await analyserDocument(typeDocument, fichier, rotation))
    } catch (e) {
      setErreur(e.message)
    } finally {
      setAnalyseEnCours(false)
    }
  }

  function retirerImage() {
    if (apercu && apercu.startsWith('blob:')) URL.revokeObjectURL(apercu)
    setFichier(null)
    setApercu(null)
    setRotation(0)
    setResultat(null)
    setErreur(null)
    if (champFichier.current) champFichier.current.value = ''
  }

  function nouveauDocument() {
    retirerImage()
    setSucces(null)
    setTypeDocument(null)
  }

  const phase = [...PHASES].reverse().find(([debut]) => secondes >= debut)[1]

  return (
    <div className="parcours">
      <Etapes courante={etape} />

      {/* ---------------- Enregistré */}
      {succes && (
        <section className="carte succes-final">
          <div className="pastille-succes">✓</div>
          <h2>Enregistrement réussi</h2>
          <p>{succes.message}</p>
          <div className="actions centre">
            <button className="bouton principal" onClick={() => {
              const type = succes.id_vehicule ? 'carte_grise' : 'permis'
              const id = succes.id_vehicule ?? succes.id_conducteur
              nouveauDocument()
              onModifier(type, id)
            }}>
              ✎ Vérifier / modifier cet enregistrement
            </button>
            <BoutonCsv typeDocument={succes.id_vehicule ? 'carte_grise' : 'permis'} />
          </div>
          <div className="actions centre">
            <button className="bouton" onClick={nouveauDocument}>Traiter un nouveau document</button>
            <button className="bouton discret" onClick={() => { nouveauDocument(); onVoirHistorique() }}>
              Voir toutes les données enregistrées
            </button>
          </div>
        </section>
      )}

      {/* ---------------- Étape 1 : type */}
      {!succes && !typeDocument && (
        <section className="carte">
          <header className="carte-entete">
            <h2>Quel document voulez-vous traiter ?</h2>
            <p>Les informations lues seront proposées dans un formulaire à vérifier avant l’enregistrement.</p>
          </header>
          <div className="choix-type">
            {Object.entries(TYPES).map(([cle, t]) => (
              <button key={cle} className="type" onClick={() => choisirType(cle)}>
                <span className="icone" aria-hidden="true">{t.icone}</span>
                <span className="type-texte">
                  <strong>{t.titre}</strong>
                  <small>{t.detail}</small>
                  <em>Enregistre : {t.donne}</em>
                </span>
                <span className="fleche" aria-hidden="true">→</span>
              </button>
            ))}
          </div>
        </section>
      )}

      {/* ---------------- Étape 2 : image */}
      {!succes && typeDocument && !resultat && (
        <section className="carte">
          <header className="carte-entete ligne">
            <div>
              <h2>{TYPES[typeDocument].icone} {TYPES[typeDocument].titre} : importer le document</h2>
              <p>Image JPG, JPEG ou PNG · photo nette, document à plat, de face et bien éclairé.</p>
            </div>
            <button className="bouton discret" onClick={() => { retirerImage(); setTypeDocument(null) }} disabled={analyseEnCours}>
              ← Changer de type
            </button>
          </header>

          {!apercu ? (
            <label
              className={`zone-depot ${survol ? 'survol' : ''}`}
              onDragOver={(e) => { e.preventDefault(); setSurvol(true) }}
              onDragLeave={() => setSurvol(false)}
              onDrop={(e) => { e.preventDefault(); setSurvol(false); choisirFichier(e.dataTransfer.files[0]) }}
            >
              <input ref={champFichier} type="file" accept="image/jpeg,image/png,.jpg,.jpeg,.png"
                     onChange={(e) => choisirFichier(e.target.files[0])} />
              <span className="depot-icone" aria-hidden="true">⬆</span>
              <strong>Choisir une image ou prendre une photo</strong>
              <span>ou glissez-la ici · JPG, JPEG ou PNG · 15 Mo maximum</span>
            </label>
          ) : (
            <div className="import">
              <VisionneuseDocument url={apercu} rotation={rotation} />
              <div className="import-panneau">
                <div className="fichier">
                  <span className="fichier-nom">{fichier.name}</span>
                  <span className="fichier-taille">{(fichier.size / 1024 / 1024).toFixed(2)} Mo</span>
                </div>

                <div className="bloc">
                  <span className="bloc-titre">Orientation</span>
                  <p className="aide">Le texte doit être lisible à l’endroit avant l’analyse.</p>
                  <div className="rotation">
                    <button className="bouton" onClick={() => setRotation((r) => (r + 270) % 360)} disabled={analyseEnCours}>↺ Gauche</button>
                    <button className="bouton" onClick={() => setRotation((r) => (r + 90) % 360)} disabled={analyseEnCours}>↻ Droite</button>
                  </div>
                </div>

                {analyseEnCours ? (
                  <div className="progression">
                    <div className="progression-barre"><span style={{ width: `${Math.min(95, secondes * 2)}%` }} /></div>
                    <p><strong>{phase}</strong></p>
                    <p className="aide">{secondes} s écoulées · en général entre 20 secondes et 1 minute</p>
                  </div>
                ) : (
                  <button className="bouton principal grand" onClick={analyser}>Analyser le document</button>
                )}
                <button className="bouton discret" onClick={retirerImage} disabled={analyseEnCours}>Choisir un autre document</button>
              </div>
            </div>
          )}
          {erreur && (erreur.startsWith('Document non valide') ? (
            <div className="document-refuse" role="alert">
              <span className="document-refuse-icone" aria-hidden="true">✕</span>
              <div>
                <strong>Document non valide</strong>
                <p>{erreur.replace(/^Document non valide\s*:\s*/, '')}</p>
                <button className="bouton principal" onClick={retirerImage}>Choisir un autre document</button>
              </div>
            </div>
          ) : <div className="alerte erreur">{erreur}</div>)}
        </section>
      )}

      {/* ---------------- Étape 3 : vérification */}
      {!succes && resultat && (
        <Formulaire
          key={`${resultat.type_document}-${resultat.duree_secondes}-${fichier?.name}`}
          resultat={resultat}
          apercu={apercu}
          rotation={rotation}
          nomFichier={fichier?.name}
          onEnregistre={setSucces}
          onAnnuler={retirerImage}
        />
      )}
    </div>
  )
}
