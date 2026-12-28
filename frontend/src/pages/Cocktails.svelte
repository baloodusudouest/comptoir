<script>
  // Cocktails : toutes les recettes (filtres), « Par lieu » (liste pays › région › ville, et carte embarquée)
  // « Conseils » (les pages des livres qui ne sont pas des recettes) ou « Images » (ce que le PC peint, 0.16.0).
  import Conseils from './Conseils.svelte'
  import Images from './Images.svelte'
  import Heart from '@lucide/svelte/icons/heart'
  import Search from '@lucide/svelte/icons/search'
  import ListChecks from '@lucide/svelte/icons/list-checks'
  import MapIcon from '@lucide/svelte/icons/map'
  import List from '@lucide/svelte/icons/list'
  import { etat, nomsLieux, nomContient, vues } from '$lib/donnees.svelte.js'
  import { api } from '$lib/api.js'
  import { bilanLot, dureeLot } from '$lib/images.js'
  import ListePages from '$lib/components/ListePages.svelte'
  import CarteCocktail from '$lib/components/CarteCocktail.svelte'
  import { Button } from '$lib/components/ui/button/index.js'
  import Vide from '$lib/components/Vide.svelte'
  import Repliable from '$lib/components/Repliable.svelte'
  import CarteMonde from '$lib/components/CarteMonde.svelte'

  let { sous = '', detail = null, images = false } = $props()

  // ---------------------------------------------------------------- liste
  // Valeurs reprises de « vues » : le retour depuis une fiche retrouve les mêmes filtres
  let recherche = $state(vues.liste.recherche)
  let livre = $state(vues.liste.livre)
  let base = $state(vues.liste.base)
  let quoi = $state(vues.liste.quoi)        // tout, faisables, presque
  let favoris = $state(vues.liste.favoris)
  let page = $state(vues.liste.page)
  $effect(() => { Object.assign(vues.liste, { recherche, livre, base, quoi, favoris, page }) })
  let livres = $derived([...new Map(etat.recettes.map((r) => [r.livre_id, r.livre])).entries()].sort((a, b) => a[1].localeCompare(b[1], 'fr', { sensitivity: 'base' })))
  const numero = (p) => parseInt((p || '').replace(/^p\. /, ''), 10) || 0
  let filtrees = $derived(etat.recettes.filter((r) =>
      (!livre || String(r.livre_id) === livre) && (!base || r.base === base) && (!favoris || r.favori) && nomContient(r, recherche) &&
      (quoi === 'tout' || (quoi === 'faisables' ? etat.faisables.has(r.id) : etat.presque.has(r.id)))))
  // Le serveur donne l'ordre alphabétique, le filtre et le tri le gardent : rien d'autre à comparer
  let liste = $derived(livre ? filtrees.toSorted((a, b) => numero(a.pages) - numero(b.pages)) : filtrees)

  // ---------------------------------------------------------------- choisir des cocktails pour leur image (0.17.0)
  // Les coches restent quand on change de filtre : on peut réunir plusieurs recherches dans un même lot.
  let modeChoix = $state(false)
  let coches = $state(new Set())
  let envoi = $state(false)
  let bilan = $state('')
  let erreurLot = $state('')
  let ordonnees = $derived.by(() => {
    if (!coches.size) return []
    const ici = new Set(liste)
    return [...liste.filter((r) => coches.has(r.id)), ...etat.recettes.filter((r) => coches.has(r.id) && !ici.has(r))]
  })
  let aRefaire = $derived(ordonnees.filter((r) => r.illustration).length)
  let libelleLot = $derived.by(() => {
    const n = ordonnees.length, neuves = n - aRefaire
    if (!n) return 'Générer les images'
    if (!aRefaire) return n > 1 ? `Générer ${n} images` : 'Générer 1 image'
    if (!neuves) return n > 1 ? `Refaire ${n} images` : 'Refaire 1 image'
    return `Générer ${neuves}, refaire ${aRefaire}`
  })
  function cocher(id) { const n = new Set(coches); n.has(id) ? n.delete(id) : n.add(id); coches = n }
  function ajouter(rs) { coches = new Set([...coches, ...rs.map((r) => r.id)]) }
  function quitterChoix() { modeChoix = false; coches = new Set(); erreurLot = '' }
  async function lancer() {
    envoi = true; erreurLot = ''
    try { bilan = bilanLot(await api.post('/api/images', { recettes: ordonnees.map((r) => r.id) })); quitterChoix() } catch (e) { erreurLot = e.message }
    envoi = false
  }

  // ---------------------------------------------------------------- par lieu
  let sorte = $state(vues.lieux.sorte)   // cree_a, evoque, les-deux
  let carte = $state(vues.lieux.carte)
  let choisi = $state(vues.lieux.choisi)
  $effect(() => { Object.assign(vues.lieux, { sorte, carte, choisi }) })
  const ids = (l) => sorte === 'cree_a' ? l.cree_a : sorte === 'evoque' ? l.evoque : [...new Set([...l.cree_a, ...l.evoque])]
  let lieux = $derived([...etat.lieux.values()])
  let arbre = $derived.by(() => {
    const avec = lieux.filter((l) => ids(l).length)
    // De A à Z à chaque niveau (pays, régions, villes), accents compris ; le nombre de cocktails est affiché à côté
    const alpha = (a, b) => a.nom.localeCompare(b.nom, 'fr', { sensitivity: 'base' })
    const enfants = (parent) => avec.filter((l) => l.parent === parent).sort(alpha)
    return avec.filter((l) => l.type === 'pays').sort(alpha)
      .map((p) => ({ ...p, sous: enfants(p.id).map((r) => ({ ...r, sous: enfants(r.id).map((v) => ({ ...v, sous: enfants(v.id) })) })) }))
  })
  let recettesChoisies = $derived.by(() => {
    if (!choisi) return []
    const la = new Set(ids(etat.lieux.get(choisi)))
    return etat.recettes.filter((r) => la.has(r.id))
  })
  function choisir(id) {
    choisi = choisi === id ? null : id
  }
</script>

<header class="mb-6 flex flex-wrap items-end justify-between gap-4">
  <h1 class="titre">Cocktails</h1>
  <nav aria-label="Vue" class="flex rounded-full border p-1 text-secondaire">
    <a href="#/cocktails" aria-current={!['lieux', 'conseils', 'images'].includes(sous) ? 'page' : undefined} class="rounded-full px-3 py-1.5 sm:px-4 text-muted-foreground aria-[current=page]:bg-secondary aria-[current=page]:text-foreground">Tous</a>
    <a href="#/cocktails/lieux" aria-current={sous === 'lieux' ? 'page' : undefined} class="rounded-full px-3 py-1.5 sm:px-4 text-muted-foreground aria-[current=page]:bg-secondary aria-[current=page]:text-foreground">Par lieu</a>
    <a href="#/cocktails/conseils" aria-current={sous === 'conseils' ? 'page' : undefined} class="rounded-full px-3 py-1.5 sm:px-4 text-muted-foreground aria-[current=page]:bg-secondary aria-[current=page]:text-foreground">Conseils</a>
    {#if images}<a href="#/cocktails/images" aria-current={sous === 'images' ? 'page' : undefined} class="rounded-full px-3 py-1.5 sm:px-4 text-muted-foreground aria-[current=page]:bg-secondary aria-[current=page]:text-foreground">Images</a>{/if}
  </nav>
</header>

{#if sous === 'conseils'}
  <Conseils id={detail} />
{:else if sous === 'images'}
  <Images />
{:else if sous !== 'lieux'}
  <label class="mb-4 flex h-(--hauteur-bouton) max-w-md items-center gap-2 rounded-full border border-input bg-card px-4 focus-within:border-ring">
    <Search class="size-4 text-muted-foreground" aria-hidden="true" />
    <span class="sr-only">Chercher un cocktail</span>
    <input type="search" bind:value={recherche} placeholder="Chercher un cocktail" class="min-w-0 flex-1 bg-transparent outline-none" />
  </label>
  <div class="mb-6 flex flex-wrap gap-2" role="group" aria-label="Filtres">
    <label class="flex h-(--hauteur-bouton) items-center rounded-full border border-input bg-card px-3 text-secondaire"><span class="sr-only">Livre</span>
      <select bind:value={livre} class="max-w-56 bg-transparent outline-none">
        <option value="">Tous les livres</option>
        {#each livres as [id, titre]}<option value={String(id)}>{titre}</option>{/each}
      </select>
    </label>
    <label class="flex h-(--hauteur-bouton) items-center rounded-full border border-input bg-card px-3 text-secondaire"><span class="sr-only">Spiritueux</span>
      <select bind:value={base} class="bg-transparent outline-none">
        <option value="">Tous les spiritueux</option>
        {#each etat.bases as b}<option value={b.id}>{b.nom}</option>{/each}
      </select>
    </label>
    <label class="flex h-(--hauteur-bouton) items-center rounded-full border border-input bg-card px-3 text-secondaire"><span class="sr-only">Ce que le bar permet</span>
      <select bind:value={quoi} class="bg-transparent outline-none">
        <option value="tout">Toutes</option>
        <option value="faisables">Faisables</option>
        <option value="presque">Il manque 1 ou 2</option>
      </select>
    </label>
    <Button variant="outline" class="rounded-full" aria-pressed={favoris} onclick={() => (favoris = !favoris)}>
      <Heart class="size-4" aria-hidden="true" /> Favoris
    </Button>
    {#if images && !modeChoix}
      <Button variant="outline" class="rounded-full" onclick={() => { modeChoix = true; bilan = '' }}><ListChecks class="size-4" aria-hidden="true" /> Choisir pour les images</Button>
    {/if}
  </div>
  {#if modeChoix}
    <section aria-label="Images des cocktails cochés" class="sticky top-[calc(0.5rem+env(safe-area-inset-top))] z-20 mb-4 rounded-2xl border border-primary bg-card p-3 shadow-lg">
      <div class="flex flex-wrap items-center gap-2">
        <Button variant="outline" onclick={() => ajouter(liste)}>Tout cocher</Button>
        <Button variant="outline" onclick={() => ajouter(liste.filter((r) => !r.illustration))}>Cocher sans image</Button>
        {#if coches.size}<Button variant="ghost" onclick={() => (coches = new Set())}>Tout décocher</Button>{/if}
        <div class="flex flex-wrap items-center gap-2 sm:ml-auto">
          <Button variant="outline" onclick={quitterChoix}>Annuler</Button>
          <Button onclick={lancer} disabled={envoi || !ordonnees.length}>{envoi ? 'Envoi…' : libelleLot}</Button>
        </div>
      </div>
      <p class="mt-2 text-secondaire text-muted-foreground" role="status">
        {ordonnees.length ? `${ordonnees.length} ${ordonnees.length > 1 ? 'cochés' : 'coché'}, ${dureeLot(ordonnees.length)} de travail pour le PC.` : 'Coche les cocktails dont tu veux l\'image.'}
      </p>
      {#if erreurLot}<p class="mt-1 text-secondaire text-destructive" role="alert">{erreurLot}</p>{/if}
    </section>
  {/if}
  {#if bilan}<p class="mb-4 text-secondaire" role="status">{bilan} <a class="underline underline-offset-4" href="#/cocktails/images">Voir la file</a></p>{/if}
  <p class="mb-4 text-secondaire text-muted-foreground" role="status">{liste.length} {liste.length > 1 ? 'recettes' : 'recette'}{livre ? ', dans l\'ordre des pages du livre' : ''}</p>
  <ListePages {liste} bind:page filtres={[recherche, livre, base, quoi, favoris].join('|')} nom="Recettes" classe="lg:grid-cols-4 xl:grid-cols-5">
    {#snippet carte(r)}
      <CarteCocktail recette={r} manque={etat.presque.get(r.id)} lieux={nomsLieux([...r.cree_a, ...r.evoque])}
                     choix={modeChoix ? { coche: coches.has(r.id), basculer: () => cocher(r.id) } : null} />
    {/snippet}
  </ListePages>
  {#if etat.charge && etat.recettes.length && !liste.length}
    <p class="max-w-prose text-muted-foreground">Aucun cocktail avec cette recherche et ces filtres.</p>
  {/if}
{:else}
  <div class="mb-5 flex flex-wrap items-center gap-2">
    <div class="flex flex-wrap gap-2" role="radiogroup" aria-label="Sorte de lieu">
      {#each [['les-deux', 'Les deux'], ['cree_a', 'Créé à'], ['evoque', 'Évoque']] as [v, nom]}
        <Button variant="outline" role="radio" aria-checked={sorte === v} onclick={() => (sorte = v)}
                class="rounded-full aria-checked:bg-secondary aria-checked:text-foreground aria-checked:ring-1 aria-checked:ring-primary">{nom}</Button>
      {/each}
    </div>
    <Button variant="outline" class="rounded-full" onclick={() => (carte = !carte)}>
      {#if carte}<List class="size-4" aria-hidden="true" /> Liste{:else}<MapIcon class="size-4" aria-hidden="true" /> Carte{/if}
    </Button>
  </div>
  <p class="mb-5 max-w-prose text-secondaire text-muted-foreground">
    « Créé à » : là où le cocktail a été inventé, d'après le livre ou Wikidata. « Évoque » : le lieu que suggère son nom (Mexican Mule, le Mexique).
  </p>

  {#if !arbre.length}
    <Vide titre="Aucun lieu pour l'instant." texte="Les lieux évoqués par les noms et les origines écrites dans les livres apparaissent ici après l'import." ton="calme" />
  {:else}
    <div class="grid gap-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
      <div class="min-w-0">
        {#if carte}
          <div class="rounded-2xl border bg-card p-2"><CarteMonde {lieux} {sorte} {choisi} onchoisir={choisir} /></div>
        {:else}
          <ul aria-label="Lieux" class="divide-y rounded-2xl border bg-card">
            {#snippet ligne(l, retrait)}
              <Button variant="ghost" onclick={() => choisir(l.id)} aria-pressed={choisi === l.id} data-selection="propre"
                      class="w-full justify-between gap-3 rounded-none border-0 pr-4 text-left font-normal aria-pressed:bg-secondary aria-pressed:text-app-texte"
                      style={`padding-left: ${1 + retrait * 1.25}rem`}>
                <span class={retrait ? 'text-secondaire' : 'font-medium'}>{l.nom}</span>
                <span class="text-secondaire tabular-nums text-muted-foreground">{ids(l).length}</span>
              </Button>
            {/snippet}
            {#each arbre as p (p.id)}
              <li>
                {@render ligne(p, 0)}
                {#each p.sous as r (r.id)}
                  {@render ligne(r, 1)}
                  {#each r.sous as v (v.id)}
                    {@render ligne(v, 2)}
                    {#each v.sous as q (q.id)}{@render ligne(q, 3)}{/each}
                  {/each}
                {/each}
              </li>
            {/each}
          </ul>
        {/if}
      </div>
      <section aria-live="polite" class="min-w-0">
        {#if choisi}
          {#key choisi}
          <Repliable titre={etat.lieux.get(choisi).chemin.join(' › ')} nombre={recettesChoisies.length}>
            <ListePages liste={recettesChoisies} nom="Recettes du lieu" classe="p-2">
              {#snippet carte(r)}<CarteCocktail recette={r} manque={etat.presque.get(r.id)} />{/snippet}
            </ListePages>
          </Repliable>
          {/key}
        {:else}
          <p class="text-muted-foreground">Choisis un lieu pour voir ses cocktails.</p>
        {/if}
      </section>
    </div>
  {/if}
{/if}
