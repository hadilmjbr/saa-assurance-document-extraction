// Petits outils partagés par les composants

// Fait défiler la page jusqu'à un champ du formulaire (ex. le premier champ incomplet) et le sélectionne
export function allerAuChamp(cle) {
  const champ = document.getElementById(`champ-${cle}`)
  if (champ) {
    champ.scrollIntoView({ behavior: 'smooth', block: 'center' })
    setTimeout(() => champ.focus(), 400)
  }
}
