import { useState } from 'react'
import { telechargerCsv } from '../api.js'

const URLS = {
  carte_grise: { url: '/api/export/carte_grise', libelle: 'CSV assurés + véhicules (application)' },
  permis: { url: '/api/export/permis', libelle: 'CSV conducteurs' },
  assure: { url: '/api/export-reference/assure', libelle: 'assures.csv (table ASSURÉ)' },
  vehicule: { url: '/api/export-reference/vehicule', libelle: 'vehicules.csv (table VÉHICULE)' },
  zip: { url: '/api/export-reference/zip', libelle: 'Les deux fichiers (ZIP)' },
}

// Bouton d'export : télécharge le fichier (CSV lisible par Excel, ou ZIP) dans le dossier Téléchargements
export default function BoutonCsv({ typeDocument, libelle, principal = false }) {
  const [message, setMessage] = useState(null)
  const [enCours, setEnCours] = useState(false)
  const cible = URLS[typeDocument]

  async function exporter() {
    setEnCours(true)
    setMessage(null)
    try {
      const { nomFichier } = await telechargerCsv(cible.url)
      setMessage({ ok: true, texte: `« ${nomFichier} » téléchargé.` })
    } catch (e) {
      setMessage({ ok: false, texte: e.message })
    } finally {
      setEnCours(false)
    }
  }

  return (
    <span className="bouton-csv">
      <button type="button" className={`bouton csv ${principal ? 'csv-principal' : ''}`} onClick={exporter} disabled={enCours}>
        ⬇ {enCours ? 'Export…' : libelle || cible.libelle}
      </button>
      {message && <small className={message.ok ? 'csv-ok' : 'csv-erreur'}>{message.texte}</small>}
    </span>
  )
}
