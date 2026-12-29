<script>
  // Au bar : l'écran d'ouverture. Ce qu'on peut faire ce soir, ce qu'il manque de peu, et la bouteille
  // qui en débloquerait le plus. Le geste répété (« un cocktail ce soir ») ne passe derrière aucune tuile.
  import Search from '@lucide/svelte/icons/search'
  import Heart from '@lucide/svelte/icons/heart'
  import Leaf from '@lucide/svelte/icons/leaf'
  import MapPin from '@lucide/svelte/icons/map-pin'
  import ChevronDown from '@lucide/svelte/icons/chevron-down'
  import Check from '@lucide/svelte/icons/check'
  import { api } from '$lib/api.js'
  import { etat, recharger, nomsLieux, nomContient, vues } from '$lib/donnees.svelte.js'
  import { Button } from '$lib/components/ui/button/index.js'
  import Repliable from '$lib/components/Repliable.svelte'
  import Attente from '$lib/components/Attente.svelte'
  import Zeste from '$lib/components/Zeste.svelte'
  import Soiree from '$lib/components/Soiree.svelte'
  import ListePages from '$lib/components/ListePages.svelte'
  import CarteCocktail from '$lib/components/CarteCocktail.svelte'

  let recherche = $state('')
  let favoris = $state(false)
  let sansAlcool = $state(false)
  let base = $state('')
  let ajout = $state('')
  const PREMIERES = 3                      // les bouteilles qui débloquent le plus ; le serveur en donne douze de plus
  let toutesBouteilles = $state(false)
  const bouteilles = $derived(toutesBouteilles ? etat.debloque : etat.debloque.slice(0, PREMIERES))

  function garde(r) {
    if (favoris && !r.favori) return false
    if (sansAlcool && !r.sans_alcool) return false
    if (base && r.base !== base) return false
    if (!nomContient(r, recherche)) return false
    return true
  }
  const filtres = $derived([recherche, favoris, sansAlcool, base].join('|'))
  let faisables = $derived(etat.recettes.filter((r) => etat.faisables.has(r.id) && garde(r)))
  let presque = $derived(etat.recettes.filter((r) => etat.presque.has(r.id) && garde(r))
    .sort((a, b) => etat.presque.get(a.id).length - etat.presque.get(b.id).length))

  async function jeLai(ingredient) {
    ajout = ingredient
    try {
      await api.post('/api/bar', { ingredient, present: true })
      await recharger()
    } finally {
      ajout = ''
    }
  }
</script>

<header class="mb-8 flex flex-col gap-6 sm:flex-row sm:items-center sm:gap-10">
  <Zeste valeur={etat.faisables.size} total={etat.recettes.length} libelle={etat.faisables.size > 1 ? 'faisables ce soir' : 'faisable ce soir'} />
  <div class="min-w-0 flex-1">
    <h1 class="titre">Au bar</h1>
    <p class="mt-2 max-w-prose text-muted-foreground">
      {#if !etat.recettes.length}
        Aucun livre pour l'instant. Dépose un livre de cocktails en EPUB dans <a class="text-foreground underline underline-offset-4" href="#/reglages">Réglages</a>.
      {:else}
        {etat.recettes.length} recettes dans tes livres. Ce soir, ton bar en permet {etat.faisables.size}.
      {/if}
    </p>
    <label class="mt-4 flex h-(--hauteur-bouton) max-w-md items-center gap-2 rounded-full border border-input bg-card px-4 focus-within:border-ring">
      <Search class="size-4 text-muted-foreground" aria-hidden="true" />
      <span class="sr-only">Chercher un cocktail</span>
      <input type="search" bind:value={recherche} placeholder="Chercher un cocktail" class="min-w-0 flex-1 bg-transparent outline-none" />
    </label>
  </div>
</header>

{#if etat.recettes.length}<Soiree />{/if}

<div class="mb-8 flex flex-wrap gap-2" role="group" aria-label="Filtres">
  <!-- Filtres à bascule : règle commune du bouton (socle 0.17.9) ; choisi = fond plein prune, pas choisi = pourtour et texte prune -->
  <Button variant="outline" class="rounded-full" aria-pressed={favoris} onclick={() => (favoris = !favoris)}>
    <Heart class="size-4" aria-hidden="true" /> Favoris
  </Button>
  <Button variant="outline" class="rounded-full" aria-pressed={sansAlcool} onclick={() => (sansAlcool = !sansAlcool)}>
    <Leaf class="size-4" aria-hidden="true" /> Sans alcool
  </Button>
  {#if etat.bases.length}
    <label class="flex h-(--hauteur-bouton) items-center rounded-full border border-input bg-card px-3 text-secondaire has-[option:checked:not([value=''])]:border-primary">
      <span class="sr-only">Spiritueux de base</span>
      <select bind:value={base} class="bg-transparent outline-none">
        <option value="">Tous les spiritueux</option>
        {#each etat.bases as b}<option value={b.id}>{b.nom}</option>{/each}
      </select>
    </label>
  {/if}
  <Button variant="outline" class="rounded-full" href="#/cocktails/lieux">
    <MapPin class="size-4" aria-hidden="true" /> Par lieu
  </Button>
</div>

{#if etat.debloque.length}
  <section aria-label="Une bouteille pour en débloquer le plus" class="mb-10">
    <Repliable titre="Une bouteille pour en débloquer le plus" nombre={bouteilles.length} seuil={Infinity}>
    <ul id="bouteilles" class="grid grid-cols-1 gap-2 sm:grid-cols-3">
      {#each bouteilles as d (d.ingredient)}
        <li class="flex items-center justify-between gap-3 rounded-xl bg-secondary/60 px-4 py-3">
          <span class="min-w-0">
            <span class="block truncate font-medium">{d.nom}</span>
            <span class="text-secondaire text-app-texte">+{d.recettes} {d.recettes > 1 ? 'cocktails' : 'cocktail'}</span>
          </span>
          <Button variant="outline" size="sm" class="shrink-0 rounded-full" onclick={() => jeLai(d.ingredient)} disabled={ajout === d.ingredient}>
            <Check class="size-4" aria-hidden="true" /> Je l'ai
          </Button>
        </li>
      {/each}
    </ul>
    {#if etat.debloque.length > PREMIERES}
      <Button variant="ghost" size="sm" class="mt-2 w-full border-transparent" aria-expanded={toutesBouteilles} aria-controls="bouteilles" onclick={() => (toutesBouteilles = !toutesBouteilles)}>
        <ChevronDown class={['size-4 transition-transform', toutesBouteilles && 'rotate-180']} aria-hidden="true" />
        {toutesBouteilles ? 'Replier' : `En voir ${etat.debloque.length - PREMIERES} de plus`}
      </Button>
    {/if}
    </Repliable>
  </section>
{/if}

<section aria-labelledby="titre-faisables" class="mb-12">
  <h2 id="titre-faisables" class="mb-4 text-intertitre font-medium">Faisables maintenant <span class="font-normal text-muted-foreground">{faisables.length}</span></h2>
  {#if faisables.length}
    <ListePages liste={faisables} bind:page={vues.bar.page} {filtres} nom="Faisables maintenant" classe="lg:grid-cols-4 xl:grid-cols-5">
      {#snippet carte(r)}<CarteCocktail recette={r} lieux={nomsLieux(r.evoque)} />{/snippet}
    </ListePages>
  {:else if !etat.charge}
    <Attente forme="liste" nombre={3} libelle="Lecture du bar…" />
  {:else if etat.recettes.length}
    <p class="max-w-prose text-muted-foreground">
      Rien pour l'instant avec ces filtres. Coche ce que tu as dans <a class="text-foreground underline underline-offset-4" href="#/mon-bar">Mon bar</a>, ou regarde ce qu'il manque de peu juste en dessous.
    </p>
  {/if}
</section>

{#if presque.length}
  <section aria-label="Il te manque 1 ou 2 ingrédients">
    <Repliable titre="Il te manque 1 ou 2 ingrédients" nombre={presque.length}>
    <ListePages liste={presque} bind:page={vues.bar.presque} {filtres} nom="Il manque 1 ou 2 ingrédients" classe="lg:grid-cols-4 xl:grid-cols-5">
      {#snippet carte(r)}<CarteCocktail recette={r} manque={etat.presque.get(r.id)} />{/snippet}
    </ListePages>
    </Repliable>
  </section>
{/if}
