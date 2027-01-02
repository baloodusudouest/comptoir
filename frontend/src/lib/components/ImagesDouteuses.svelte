<script>
  // Images que l'IA de contrôle a refusées deux fois : une grille à cocher, puis une seule réponse pour toutes (0.35.0).
  // Les cases restent cochées d'une page à l'autre ; changer de filtre les vide, pour ne rien envoyer qu'on ne voit plus.
  import ChevronLeft from '@lucide/svelte/icons/chevron-left'
  import ChevronRight from '@lucide/svelte/icons/chevron-right'
  import RefreshCw from '@lucide/svelte/icons/refresh-cw'
  import { tick } from 'svelte'
  import { api } from '$lib/api.js'
  import { dureeLot } from '$lib/images.js'
  import { Button } from '$lib/components/ui/button/index.js'
  import BoutonMaintenu from '$lib/components/BoutonMaintenu.svelte'

  let { images, onfini } = $props()
  const PAR_PAGE = 60
  const NOMS = { bouteille: 'Seulement une bouteille de trop', etiquette: 'Étiquette', couleur: 'Couleur', autre: 'Autre' }
  let filtre = $state('')
  let page = $state(1)
  let coches = $state({})            // id de l'image → true
  let occupe = $state(false)
  let erreur = $state('')
  let message = $state('')
  let haut = $state(null)

  const familles = $derived(Object.keys(NOMS).map((id) => ({ id, n: images.filter((i) => i.famille === id).length })).filter((f) => f.n))
  const actif = $derived(familles.some((f) => f.id === filtre) ? filtre : '')      // la dernière d'un filtre est partie : toutes
  const liste = $derived(actif ? images.filter((i) => i.famille === actif) : images)
  const pages = $derived(Math.max(1, Math.ceil(liste.length / PAR_PAGE)))
  const vue = $derived(Math.min(page, pages))
  const montrees = $derived(liste.slice((vue - 1) * PAR_PAGE, vue * PAR_PAGE))
  const choisies = $derived(liste.filter((i) => coches[i.id]))
  const pageCochee = $derived(montrees.every((i) => coches[i.id]))
  const toutCoche = $derived(choisies.length === liste.length)

  function filtrer(id) { filtre = id; page = 1; coches = {}; message = '' }
  function cocher(lesquelles, oui) { for (const i of lesquelles) coches[i.id] = oui }
  async function aller(n) {
    page = n
    await tick()
    haut?.scrollIntoView({ block: 'start' })
    haut?.focus({ preventScroll: true })
  }
  async function repondre(action) {
    occupe = true
    erreur = message = ''
    try {
      const r = await api.post('/api/images/douteuses', { action, images: choisies.map((i) => i.id) })
      const s = r.faites > 1 ? 's' : ''
      message = { garder: `${r.faites} image${s} gardée${s}.`, refaire: `${r.faites} image${s} à refaire, en file pour le PC.`, retirer: `${r.faites} image${s} retirée${s}.` }[action]
      if (r.impossibles) message += ` ${r.impossibles} à refaire depuis la fiche du cocktail : sa recette a changé.`
      coches = {}
      await onfini()
    } catch (e) { erreur = e.message }
    occupe = false
  }
</script>

<div role="group" aria-label="Filtrer par défaut" class="mb-4 flex flex-wrap gap-2">
  {#each [{ id: '', n: images.length }, ...familles] as f (f.id)}
    <Button variant="outline" class="h-auto min-h-(--hauteur-bouton) rounded-full whitespace-normal aria-pressed:border-primary aria-pressed:text-app-texte" aria-pressed={actif === f.id} onclick={() => filtrer(f.id)}>{NOMS[f.id] ?? 'Toutes'} <span class="tabular-nums">{f.n}</span></Button>
  {/each}
</div>

<div bind:this={haut} tabindex="-1" class="mb-4 flex scroll-mt-4 flex-wrap items-center gap-2 outline-none">
  {#if pages > 1}
    <Button variant="outline" disabled={occupe} onclick={() => cocher(montrees, !pageCochee)}>{pageCochee ? 'Décocher' : 'Cocher'} la page</Button>
  {/if}
  <Button variant="outline" disabled={occupe} onclick={() => cocher(liste, !toutCoche)}>{toutCoche ? 'Tout décocher' : `Tout cocher (${liste.length})`}</Button>
  <p class="text-secondaire text-muted-foreground" role="status">{message}</p>
</div>

<ul aria-label="Images douteuses" class="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5">
  {#each montrees as i (i.id)}
    <li class="flex min-w-0 flex-col overflow-hidden rounded-2xl border bg-card {coches[i.id] ? 'border-primary ring-2 ring-primary' : ''}">
      <label class="relative block cursor-pointer">
        <input type="checkbox" class="absolute top-3 left-3 size-6 accent-primary" disabled={occupe} bind:checked={() => !!coches[i.id], (v) => (coches[i.id] = v)} aria-label={`Cocher ${i.recette_titre}`} />
        <img src={`/api/illustrations/${i.nom}`} alt={`Image générée pour ${i.recette_titre}`} loading="lazy" class="aspect-square w-full object-cover" />
      </label>
      <div class="flex flex-col gap-1 p-3">
        <a class="carte-nom-petit break-words underline-offset-4 hover:underline" href={`#/cocktail/${i.recette_id}`}>{i.recette_titre}</a>
        <p class="text-secondaire">L'IA a vu : {i.raison}.</p>
        <p class="text-petit text-muted-foreground">{i.ingredients.join(', ')}</p>
      </div>
    </li>
  {/each}
</ul>

{#if pages > 1}
  <nav aria-label="Pages des images douteuses" class="mt-6 flex items-center justify-center gap-3">
    <Button variant="outline" size="icon" class="rounded-full" aria-label="Page précédente" disabled={vue === 1} onclick={() => aller(vue - 1)}><ChevronLeft class="size-4" aria-hidden="true" /></Button>
    <span class="text-secondaire tabular-nums">{vue} sur {pages}</span>
    <Button variant="outline" size="icon" class="rounded-full" aria-label="Page suivante" disabled={vue === pages} onclick={() => aller(vue + 1)}><ChevronRight class="size-4" aria-hidden="true" /></Button>
  </nav>
{/if}

{#if choisies.length || erreur}
  <section aria-label="Réponse pour les images cochées" class="sticky bottom-24 z-10 mt-6 rounded-2xl border bg-card p-4 shadow-lg md:bottom-4">
    {#if choisies.length}
      <div class="flex flex-wrap items-center gap-2">
        <p class="mr-auto"><span class="font-medium tabular-nums">{choisies.length}</span> {choisies.length > 1 ? 'cochées' : 'cochée'} <span class="text-secondaire text-muted-foreground">(refaire : {dureeLot(choisies.length)})</span></p>
        <Button variant="valider" disabled={occupe} onclick={() => repondre('garder')}>Garder</Button>
        <Button variant="relancer" disabled={occupe} onclick={() => repondre('refaire')}><RefreshCw class="size-4" aria-hidden="true" /> Refaire</Button>
        <BoutonMaintenu nom="Retirer" forme="bouton" disabled={occupe} onconfirme={() => repondre('retirer')} />
      </div>
    {/if}
    {#if erreur}<p class="mt-2 text-secondaire text-destructive" role="alert">{erreur}</p>{/if}
  </section>
{/if}
