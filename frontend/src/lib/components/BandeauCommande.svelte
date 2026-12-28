<script>
  // En haut du cocktail ouvert depuis une commande (0.26.0, adresse « ?commande=12 ») : pour qui, à quel prix, et « Prêt ».
  // `bouton` à non : dans Préparer, où « Prêt » est le grand bouton de la dernière étape.
  import { aPreparer, rendrePrete } from '$lib/soiree.svelte.js'
  import { Button } from '$lib/components/ui/button/index.js'

  let { id, bouton = true, classe = '' } = $props()
  let erreur = $state('')
  let occupe = $state(false)
  const c = $derived(aPreparer(id))

  async function pret() {
    occupe = true
    erreur = ''
    try { await rendrePrete(id) } catch (e) { erreur = e.message }
    occupe = false
  }
</script>

{#if c}
  <section aria-label="Commande" class={`flex flex-wrap items-center justify-between gap-3 rounded-2xl border bg-card px-5 py-4 ${classe}`}>
    <div class="min-w-0">
      <p class="font-medium break-words">Pour {c.prenom || 'un invité sans prénom'}</p>
      <p class="text-secondaire text-muted-foreground break-words">Prix : {c.prix}</p>
    </div>
    {#if bouton}<Button variant="valider" onclick={pret} disabled={occupe}>Prêt</Button>{/if}
    {#if erreur}<p class="w-full text-secondaire text-destructive" role="alert">{erreur}</p>{/if}
  </section>
{/if}
