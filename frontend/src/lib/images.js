// Durée d'un lot d'images, pour savoir à quoi s'attendre avant de cliquer : « environ 25 min », « environ 3 h ».
export function dureeLot(n, secondesParImage = 40) {
  const min = (n * secondesParImage) / 60
  if (min < 1.5) return 'environ 1 min'
  if (min < 90) return `environ ${Math.round(min)} min`
  return `environ ${Math.round(min / 60)} h`
}

// Ce que le serveur a fait d'un lot : { ajoutees, deja, impossibles }
export function bilanLot(r) {
  const phrases = [r.ajoutees ? `${r.ajoutees} ${r.ajoutees > 1 ? 'images ajoutées' : 'image ajoutée'} à la file.` : 'Aucune image ajoutée à la file.']
  if (r.deja) phrases.push(`${r.deja} déjà en attente.`)
  if (r.impossibles) phrases.push(`${r.impossibles} sans ingrédient reconnu, à corriger d'abord.`)
  return phrases.join(' ')
}
