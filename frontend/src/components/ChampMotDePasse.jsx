import { useState } from 'react'

// Champ mot de passe avec un bouton « œil » pour afficher / masquer ce qui est tapé
export default function ChampMotDePasse(props) {
  const [visible, setVisible] = useState(false)
  const texte = visible ? 'Masquer le mot de passe' : 'Afficher le mot de passe'
  return (
    <span className="mot-de-passe">
      <input {...props} type={visible ? 'text' : 'password'} />
      <button type="button" className="voir-mot-de-passe" onClick={() => setVisible((v) => !v)}
              aria-label={texte} title={texte} aria-pressed={visible}>
        <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true" fill="none" stroke="currentColor"
             strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z" />
          <circle cx="12" cy="12" r="3" />
          {visible && <line x1="3" y1="3" x2="21" y2="21" />}
        </svg>
      </button>
    </span>
  )
}
