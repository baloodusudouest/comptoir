// Doseur double du bar, sans trait gravé : gros côté 3 cl, petit côté 1,5 cl. Chaque côté se remplit en entier, et le petit
// aussi à moitié (0,75 cl). La moitié du gros côté n'est jamais proposée : c'est exactement le petit côté plein.
export const GROS = 3
export const PETIT = 1.5
const DEMI = PETIT / 2
const GROS_MAX = 6            // au-delà (18 cl), compter les doseurs n'aide plus
const ECART_MAX = 0.25        // un repère faux de plus d'un quart ne sert à rien (0,5 cl ≠ ½ petit)
const EN_CL = { cl: 1, shot: 3 }

// Repère d'une ligne pour un facteur : « 1 gros + 1 petit », « ≈ 1 gros + ½ petit » quand ça ne tombe pas juste,
// vide quand le doseur ne sert pas (feuilles, traits, « compléter avec… », volume trop petit).
export function doseur(l, facteur = 1) {
  if (l.quantite == null || !EN_CL[l.unite]) return ''
  const cl = l.quantite * facteur * EN_CL[l.unite]
  const demis = Math.round(cl / DEMI)
  const mesure = demis * DEMI
  if (!demis || Math.abs(mesure - cl) > cl * ECART_MAX + 1e-9) return ''
  if (mesure > GROS * GROS_MAX) return 'verre mesureur'
  const gros = Math.floor(demis / 4), reste = demis % 4
  const parts = []
  if (gros) parts.push(`${gros} gros`)
  if (reste >= 2) parts.push('1 petit')
  if (reste % 2) parts.push('½ petit')
  return (Math.abs(mesure - cl) > 0.02 ? '≈ ' : '') + parts.join(' + ')
}
