// Ma dernière visite sur CET appareil (0.16.0) : « ce que le PC a traité depuis ». Une visite se termine après 30 minutes sans
// rien faire ni regarder ; recharger la page ou passer d'un écran à l'autre ne remet donc pas le compte à zéro.
// Gardé par le navigateur (et pas par le serveur) : la visite de quelqu'un d'autre ne doit pas effacer la mienne.
const CLE = 'comptoir.visite'
const PAUSE = 30 * 60 * 1000

export const visite = $state({ depuis: 0 })        // instant en ms ; 0 : première visite, tout est nouveau

function lire() {
  try { return JSON.parse(localStorage.getItem(CLE)) } catch { return null }
}
export function presence(maintenant = Date.now()) {
  const v = lire()
  const vue = Number(v?.vue) || 0
  visite.depuis = !vue ? visite.depuis : maintenant - vue > PAUSE ? vue : Number(v.depuis) || 0
  try { localStorage.setItem(CLE, JSON.stringify({ vue: maintenant, depuis: visite.depuis })) } catch { /* navigation privée : tout s'affiche */ }
}
