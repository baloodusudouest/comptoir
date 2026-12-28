<script>
  // Une image que l'IA de contrôle a refusée deux fois (0.29.0) : la garder, la refaire encore, ou la retirer.
  import RefreshCw from '@lucide/svelte/icons/refresh-cw'
  import { api } from '$lib/api.js'
  import { Button } from '$lib/components/ui/button/index.js'
  import BoutonMaintenu from '$lib/components/BoutonMaintenu.svelte'

  let { image: q, onfini } = $props()
  let erreur = $state('')
  let occupe = $state(false)

  async function repondre(action) {
    occupe = true
    erreur = ''
    try { await api.post(`/api/images/douteuses/${q.id}`, { action }); await onfini() } catch (e) { erreur = e.message }
    occupe = false
  }
</script>

<div class="flex flex-col gap-4 sm:flex-row">
  <img src={`/api/illustrations/${q.nom}`} alt={`Image générée pour ${q.recette_titre}`} class="aspect-square w-full rounded-xl object-cover sm:w-64 sm:shrink-0" />
  <div class="flex min-w-0 flex-col gap-3">
    <p><a class="carte-nom-petit underline-offset-4 hover:underline" href={`#/cocktail/${q.recette_id}`}>{q.recette_titre}</a></p>
    <p>L'IA a vu : {q.raison}.</p>
    <p class="text-secondaire text-muted-foreground">{q.ingredients.join(', ')}</p>
    <div class="mt-auto flex flex-wrap items-center gap-2">
      <Button variant="valider" disabled={occupe} onclick={() => repondre('garder')}>Garder</Button>
      <Button variant="relancer" disabled={occupe} onclick={() => repondre('refaire')}><RefreshCw class="size-4" aria-hidden="true" /> Refaire</Button>
      <BoutonMaintenu nom="Retirer" forme="bouton" onconfirme={() => repondre('retirer')} />
    </div>
    {#if erreur}<p class="text-secondaire text-destructive" role="alert">{erreur}</p>{/if}
  </div>
</div>
