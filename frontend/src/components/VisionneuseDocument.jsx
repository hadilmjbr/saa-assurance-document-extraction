import { useEffect, useState } from 'react'
import { createPortal } from 'react-dom'

// Crée une copie tournée de l'image (pour que l'aperçu soit toujours entier et à l'endroit)
function imageTournee(url, rotation) {
  return new Promise((resolve) => {
    if (!rotation) return resolve(url)
    const img = new Image()
    img.onload = () => {
      const canvas = document.createElement('canvas')
      const couche = rotation === 90 || rotation === 270
      canvas.width = couche ? img.height : img.width
      canvas.height = couche ? img.width : img.height
      const ctx = canvas.getContext('2d')
      ctx.translate(canvas.width / 2, canvas.height / 2)
      ctx.rotate((rotation * Math.PI) / 180)
      ctx.drawImage(img, -img.width / 2, -img.height / 2)
      canvas.toBlob((blob) => resolve(URL.createObjectURL(blob)), 'image/jpeg', 0.92)
    }
    img.onerror = () => resolve(url)
    img.src = url
  })
}

// Affiche le document en entier, avec un bouton pour l'ouvrir en grand et zoomer
export default function VisionneuseDocument({ url, rotation = 0, hauteur = 'normale' }) {
  const [affichee, setAffichee] = useState(url)
  const [pleinEcran, setPleinEcran] = useState(false)
  const [zoom, setZoom] = useState(1)

  useEffect(() => {
    let annule = false
    let creee = null
    imageTournee(url, rotation).then((u) => {
      if (u !== url) creee = u
      if (!annule) setAffichee(u)
    })
    return () => {
      annule = true
      if (creee) URL.revokeObjectURL(creee)
    }
  }, [url, rotation])

  useEffect(() => {
    if (!pleinEcran) return
    const touche = (e) => { if (e.key === 'Escape') setPleinEcran(false) }
    window.addEventListener('keydown', touche)
    return () => window.removeEventListener('keydown', touche)
  }, [pleinEcran])

  function ouvrir() {
    setZoom(1)
    setPleinEcran(true)
  }

  return (
    <>
      <div className={`visionneuse ${hauteur}`}>
        <img src={affichee} alt="Document" onClick={ouvrir} title="Cliquer pour agrandir" />
        <button type="button" className="bouton-agrandir" onClick={ouvrir}>⤢ Agrandir</button>
      </div>

      {/* createPortal : la vue agrandie est placée directement dans la page, au-dessus de tout */}
      {pleinEcran && createPortal(
        <div className="plein-ecran" role="dialog" aria-label="Document en grand" onClick={() => setPleinEcran(false)}>
          <div className="plein-ecran-barre" onClick={(e) => e.stopPropagation()}>
            <button type="button" onClick={() => setZoom((z) => Math.max(0.5, z - 0.25))}>−</button>
            <span>{Math.round(zoom * 100)} %</span>
            <button type="button" onClick={() => setZoom((z) => Math.min(4, z + 0.25))}>+</button>
            <button type="button" onClick={() => setZoom(1)}>Ajuster</button>
            <button type="button" className="fermer" onClick={() => setPleinEcran(false)}>✕ Fermer</button>
          </div>
          <div className="plein-ecran-zone" onClick={(e) => e.stopPropagation()}>
            <img
              src={affichee}
              alt="Document en grand"
              className={zoom === 1 ? 'ajustee' : ''}
              style={zoom === 1 ? undefined : { width: `${zoom * 100}%` }}
            />
          </div>
        </div>,
        document.body,
      )}
    </>
  )
}
