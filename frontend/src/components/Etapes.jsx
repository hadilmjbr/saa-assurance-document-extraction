// Barre de progression : Type -> Image -> Vérification -> Enregistré
const ETAPES = ['Type de document', 'Image', 'Vérification', 'Enregistré']

export default function Etapes({ courante }) {
  return (
    <ol className="etapes">
      {ETAPES.map((nom, i) => {
        const etat = i < courante ? 'faite' : i === courante ? 'courante' : 'a-venir'
        return (
          <li key={nom} className={etat}>
            <span className="rond">{i < courante ? '✓' : i + 1}</span>
            <span className="nom">{nom}</span>
          </li>
        )
      })}
    </ol>
  )
}
