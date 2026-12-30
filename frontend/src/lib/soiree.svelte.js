// La soirée vue du bar (0.20.0) : ouverte ou non, et ses commandes. Relue toutes les 4 s pendant une soirée, toutes les
// 60 s sinon ; une commande qui arrive fait un petit bruit de verre, quel que soit l'écran affiché.
import { api } from './api.js'

export const soiree = $state({ lue: false, ouverte: false, attente: 0, commandes: [], jeton: '', tablette: '', adresse: '', ferme_le: 0, presents: [], presents_lus: true, pannes: [], douze: null })
let derniere = null // numéro de la dernière commande connue ; null : pas encore lu (rien ne sonne au premier affichage)
let audio = null

export function poser(s) {
  const plusRecente = Math.max(0, ...s.commandes.map((c) => c.id))
  if (derniere !== null && plusRecente > derniere) tinter()
  derniere = Math.max(derniere ?? 0, plusRecente)
  Object.assign(soiree, s, { lue: true })
}
export async function lireSoiree() { poser(await api.get('/api/soiree')) }
export async function ouvrirSoiree(ouverte) { poser(await api.post('/api/soiree', { ouverte })) }
export async function nouvelleTablette() { poser(await api.post('/api/soiree/tablette')) }
export async function changerCommande(id, etat) { poser(await api.post(`/api/soiree/commandes/${id}`, { etat })) }

const hhmm = (t) => new Date(t * 1000).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })
/** 0.34.0 : l'heure lue dans Douze points, tant que ses invités ne sont pas encore là ; '' sinon. */
export function annonceDouze() {
  const d = soiree.douze
  if (!d) return ''
  return `Soirée Douze points à ${hhmm(d.heure)}. ` + (soiree.ouverte || !d.ouvre ? `Ses invités s'ajoutent à ${hhmm(d.des)}${soiree.ouverte ? '' : ', si la soirée est ouverte'}.` : `La carte s'ouvre toute seule à ${hhmm(d.des)}, avec ses invités.`)
}

/** La commande `id` si elle est encore à préparer (0.26.0). */
export const aPreparer = (id) => soiree.commandes.find((c) => c.id === id && (c.etat === 'attente' || c.etat === 'preparation'))
/** « Prêt » depuis un cocktail ouvert par une commande : retour à ce qui reste à traiter. */
export async function rendrePrete(id) { await changerCommande(id, 'servie'); location.hash = '#/a-traiter' }

// Le navigateur n'autorise le son qu'après un premier geste dans la page
export function preparerSon() {
  try { audio ??= new AudioContext(); audio.resume?.() } catch { /* pas de son sur cet appareil */ }
}
function tinter() {
  if (audio?.state !== 'running') return
  for (const [f, retard] of [[1318, 0], [1760, 0.14]]) {
    const o = audio.createOscillator(), g = audio.createGain(), t = audio.currentTime + retard
    o.type = 'sine'
    o.frequency.value = f
    g.gain.setValueAtTime(0.0001, t)
    g.gain.exponentialRampToValueAtTime(0.25, t + 0.01)
    g.gain.exponentialRampToValueAtTime(0.0001, t + 0.7)
    o.connect(g).connect(audio.destination)
    o.start(t)
    o.stop(t + 0.75)
  }
}

let minuteur = null
export function suivreSoiree() {
  const tour = async () => {
    try { if (document.visibilityState === 'visible' || soiree.ouverte) await lireSoiree() } catch { /* au prochain tour */ }
    minuteur = setTimeout(tour, soiree.ouverte ? 4000 : 60000)
  }
  clearTimeout(minuteur)
  tour()
  return () => clearTimeout(minuteur)
}
