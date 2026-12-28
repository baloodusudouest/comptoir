<script>
  // Sous la fiche « Images du PC » (0.17.0) : refaire toutes les images déjà générées. Deux temps (le nombre et la durée
  // avant de confirmer) : le PC en a pour longtemps. Chaque ancienne image reste montrée jusqu'à la nouvelle.
  import { onMount } from 'svelte'
  import RefreshCw from '@lucide/svelte/icons/refresh-cw'
  import { api } from '$lib/api.js'
  import { bilanLot, dureeLot } from '$lib/images.js'
  import { Button } from '$lib/components/ui/button/index.js'

  let d = $state(null)
  let confirmer = $state(false)
  let envoi = $state(false)
  let message = $state('')
  let erreur = $state('')

  // `depuis` dans le futur : seulement les nombres, pas l'historique
  async function lire() {
    try { d = await api.get('/api/images?depuis=1e12') } catch (e) { erreur = e.message }
  }
  async function refaire() {
    envoi = true; message = erreur = ''
    try { message = bilanLot(await api.post('/api/images/refaire')); await lire() } catch (e) { erreur = e.message }
    confirmer = envoi = false
  }
  onMount(lire)
</script>

{#if d}
  <section class="mt-4 flex min-w-0 flex-col gap-3 rounded-2xl border bg-card p-5" aria-labelledby="titre-extras-images" data-extras="images">
    <h2 id="titre-extras-images" class="text-intertitre font-semibold">Images générées</h2>
    <p class="text-secondaire text-muted-foreground">{d.avec_image} {d.avec_image > 1 ? 'cocktails ont' : 'cocktail a'} une image générée, sur {d.recettes}.{d.attente_total ? ` ${d.attente_total} en attente.` : ''}</p>
    {#if confirmer}
      <p>Refaire {d.images > 1 ? `les ${d.images} images` : 'l\'image'} ? {dureeLot(d.images, d.secondes_par_image).replace(/^e/, 'E')} de travail pour le PC. Chaque ancienne image est remplacée quand la nouvelle est prête.</p>
      <div class="flex flex-wrap gap-2">
        <Button onclick={refaire} disabled={envoi}>{envoi ? 'Envoi…' : 'Oui, refaire'}</Button>
        <Button variant="outline" onclick={() => (confirmer = false)} disabled={envoi}>Annuler</Button>
      </div>
    {:else}
      <div class="flex flex-wrap gap-2">
        {#if d.images}<Button variant="relancer" onclick={() => { confirmer = true; message = '' }}><RefreshCw class="size-4" aria-hidden="true" /> Refaire toutes les images</Button>{/if}
        <Button variant="outline" href="#/cocktails/images">Voir la file</Button>
      </div>
    {/if}
    {#if message}<p class="text-secondaire" role="status">{message}</p>{/if}
    {#if erreur}<p class="text-secondaire text-destructive" role="alert">{erreur}</p>{/if}
  </section>
{/if}
