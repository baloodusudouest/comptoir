<script>
  // Qui est là (0.28.0) : proposés par Registre à l'ouverture et par Douze points deux heures avant sa soirée, complétés à la main depuis carnet. Chacun se
  // reconnaît ensuite sur sa photo en ouvrant le lien.
  import X from '@lucide/svelte/icons/x'
  import RefreshCw from '@lucide/svelte/icons/refresh-cw'
  import { api } from '$lib/api.js'
  import { soiree, poser, annonceDouze } from '$lib/soiree.svelte.js'
  import { Button } from '$lib/components/ui/button/index.js'

  let gens = $state([])            // fiches de carnet, lues au premier appui dans le champ
  let lues = false
  let panne = $state('')
  let saisie = $state('')
  let erreur = $state('')
  let occupe = $state(false)
  const D_OU = { registre: 'en séjour', douze_points: 'Douze points', main: 'ajouté' }

  async function lireGens() {
    if (lues) return
    lues = true
    try { const r = await api.get('/api/personnes'); gens = r.personnes; panne = r.panne } catch (e) { panne = e.message; lues = false }
  }
  async function faire(geste) {
    occupe = true
    erreur = ''
    try { poser(await geste()); return true } catch (e) { erreur = e.message } finally { occupe = false }
  }
  async function ajouter(e) {
    e.preventDefault()
    const nom = saisie.trim()
    const fiche = gens.find((g) => g.nom === nom)
    if (nom && (await faire(() => api.post('/api/soiree/presents', fiche ? { personne_id: fiche.personne_id } : { prenom: nom })))) saisie = ''
  }
</script>

<div class="flex min-w-0 flex-col gap-3" role="region" aria-label="Qui est là">
  <div class="flex flex-wrap items-center justify-between gap-2">
    <h3 class="font-medium">Qui est là <span class="font-normal text-muted-foreground">{soiree.presents.length}</span></h3>
    <Button variant="outline" size="sm" onclick={() => faire(() => api.post('/api/soiree/presents/relire'))} disabled={occupe}><RefreshCw class="size-4" aria-hidden="true" /> Relire Registre et Douze points</Button>
  </div>
  {#if soiree.presents.length}
    <ul class="flex flex-wrap gap-2" aria-label="Présents">
      {#each soiree.presents as p (p.id)}
        <li class="flex min-w-0 items-center gap-2.5 rounded-full border bg-secondary/50 py-1 pr-1 pl-1">
          {#if p.photo}
            <img src={`/api/soiree/presents/${p.id}/portrait`} alt="" class="size-10 shrink-0 rounded-full object-cover" onerror={(e) => (e.currentTarget.style.visibility = 'hidden')} />
          {:else}
            <span class="grid size-10 shrink-0 place-items-center rounded-full bg-primary/20 text-app-texte" aria-hidden="true">{p.prenom.charAt(0).toUpperCase()}</span>
          {/if}
          <span class="min-w-0"><span class="block truncate">{p.prenom}</span><span class="block text-petit text-muted-foreground">{D_OU[p.source]}{p.fiche ? '' : ', sans fiche'}</span></span>
          <Button variant="ghost" size="icon" class="rounded-full" aria-label={`Retirer ${p.prenom}`} disabled={occupe} onclick={() => faire(() => api.del(`/api/soiree/presents/${p.id}`))}><X class="size-4" aria-hidden="true" /></Button>
        </li>
      {/each}
    </ul>
  {:else}
    <p class="text-secondaire text-muted-foreground" role="status">{soiree.presents_lus ? 'Personne de prévu en ce moment dans Registre ni dans Douze points. Ajoute tes amis : ils choisiront leur photo.' : 'Comptoir cherche qui est là…'}</p>
  {/if}
  {#if annonceDouze()}<p class="text-secondaire text-muted-foreground">{annonceDouze()}</p>{/if}
  <form class="flex flex-wrap items-end gap-2" onsubmit={ajouter}>
    <label class="flex min-w-0 flex-col gap-1 text-secondaire">Ajouter quelqu'un
      <input list="gens-carnet" bind:value={saisie} onfocus={lireGens} maxlength="80" placeholder="Nom, d'après carnet" autocomplete="off"
             class="h-(--hauteur-bouton) w-64 max-w-full rounded-lg border border-input bg-card px-3 text-courant outline-none focus:border-ring" />
    </label>
    <Button type="submit" variant="outline" disabled={occupe || !saisie.trim()}>Ajouter</Button>
  </form>
  <datalist id="gens-carnet">{#each gens as g (g.personne_id)}<option value={g.nom}></option>{/each}</datalist>
  {#each [...soiree.pannes, panne].filter(Boolean) as p}<p class="text-petit text-muted-foreground">{p}</p>{/each}
  {#if erreur}<p class="text-secondaire text-destructive" role="alert">{erreur}</p>{/if}
</div>
