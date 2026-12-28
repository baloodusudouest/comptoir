<script>
  // Une commande d'invité à préparer (0.26.0) : la même carte dans Au bar et dans À traiter.
  import { changerCommande } from '$lib/soiree.svelte.js'
  import { Button } from '$lib/components/ui/button/index.js'

  let { commande: c } = $props()
  let erreur = $state('')
  let occupe = $state(false)
  const heure = (t) => new Date(t * 1000).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })

  async function changer(etat) {
    occupe = true
    erreur = ''
    try { await changerCommande(c.id, etat); return true } catch (e) { erreur = e.message } finally { occupe = false }
  }
  async function ouvrir() {
    if (c.etat !== 'attente' || (await changer('preparation'))) location.hash = `#/cocktail/${c.recette_id}?commande=${c.id}`
  }
</script>

<div class="min-w-0">
  <p class="flex justify-between gap-3 text-secondaire text-muted-foreground"><span class="min-w-0 truncate">{c.prenom || 'Sans prénom'}</span><span>{c.etat === 'preparation' ? 'en préparation' : heure(c.le)}</span></p>
  <p class="carte-nom-petit mt-1 break-words">{c.titre}</p>
  <p class="mt-1 text-secondaire">Prix : <strong class="font-semibold">{c.prix}</strong></p>
  <p class="text-petit text-muted-foreground">{c.envie_nom}</p>
</div>
<div class="mt-4 flex flex-wrap items-center gap-2">
  <Button onclick={ouvrir} disabled={occupe}>Ouvrir le cocktail</Button>
  <Button variant="valider" onclick={() => changer('servie')} disabled={occupe}>Prêt</Button>
  <Button variant="ghost" onclick={() => changer('annulee')} disabled={occupe}>Annuler</Button>
</div>
{#if erreur}<p class="mt-2 text-secondaire text-destructive" role="alert">{erreur}</p>{/if}
