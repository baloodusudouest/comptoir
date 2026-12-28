<script>
  // Une anecdote écrite par un invité (0.28.0) : relue, reliée à sa fiche, puis rangée dans les pépites de carnet, ou jetée.
  import { untrack } from 'svelte'
  import { api } from '$lib/api.js'
  import { Button } from '$lib/components/ui/button/index.js'
  import BoutonMaintenu from '$lib/components/BoutonMaintenu.svelte'

  let { anecdote: a, gens = [], onfini } = $props()
  let texte = $state(untrack(() => a.propose))
  let qui = $state(untrack(() => a.personne_id))
  let erreur = $state('')
  let occupe = $state(false)

  async function faire(geste) {
    occupe = true
    erreur = ''
    try { await geste(); onfini() } catch (e) { erreur = e.message }
    occupe = false
  }
</script>

<p class="font-medium">{a.sujet}</p>
<p class="mt-1 text-secondaire text-muted-foreground">Écrit par {a.prenom || 'un invité sans prénom'} : « {a.texte} »</p>
<div class="mt-4 grid gap-3 sm:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
  <label class="flex min-w-0 flex-col gap-1 text-secondaire">Pépite
    <textarea bind:value={texte} maxlength="200" rows="2" class="min-w-0 rounded-lg border border-input bg-card px-3 py-2 text-courant outline-none focus:border-ring"></textarea>
  </label>
  <label class="flex min-w-0 flex-col gap-1 text-secondaire">Pour la fiche de
    <select bind:value={qui} class="h-(--hauteur-bouton) min-w-0 rounded-lg border border-input bg-card px-3 text-courant outline-none focus:border-ring">
      <option value="">Choisir…</option>
      {#each gens as g (g.personne_id)}<option value={g.personne_id}>{g.nom}</option>{/each}
    </select>
  </label>
</div>
<div class="mt-4 flex flex-wrap items-center gap-2">
  <Button variant="valider" disabled={occupe || !qui || !texte.trim()} onclick={() => faire(() => api.post(`/api/anecdotes/${a.id}`, { texte, personne_id: qui }))}>Ranger dans carnet</Button>
  <BoutonMaintenu nom="Jeter" forme="bouton" onconfirme={() => faire(() => api.del(`/api/anecdotes/${a.id}`))} />
</div>
{#if erreur}<p class="mt-2 text-secondaire text-destructive" role="alert">{erreur}</p>{/if}
