<script module>
  // 60 : des lignes pleines à 2, 3, 4 ou 5 colonnes
  export const PAR_PAGE = 60
</script>

<script>
  // Une longue liste de cocktails, 60 à la fois (0.27.1) : des milliers de vignettes d'un coup bloquaient la tablette.
  // `page` commence à 1. Le choix de page montre le premier nom de chacune : on saute à une lettre sans tout feuilleter.
  import ChevronLeft from '@lucide/svelte/icons/chevron-left'
  import ChevronRight from '@lucide/svelte/icons/chevron-right'
  import { tick, untrack } from 'svelte'
  import { Button } from '$lib/components/ui/button/index.js'

  let { liste, page = $bindable(1), filtres = '', nom, classe = '', carte } = $props()
  let haut = $state(null)
  const pages = $derived(Math.max(1, Math.ceil(liste.length / PAR_PAGE)))
  const vue = $derived(Math.min(Math.max(1, page), pages))          // la liste a raccourci : jamais une page vide
  const montrees = $derived(liste.slice((vue - 1) * PAR_PAGE, vue * PAR_PAGE))
  // Un filtre change : retour à la première page (mais pas au retour d'une fiche, où rien n'a changé)
  let vus = untrack(() => filtres)
  $effect.pre(() => { if (filtres !== vus) { vus = filtres; page = 1 } })
  const court = (t) => (t.length > 22 ? t.slice(0, 21) + '…' : t)

  async function aller(n) {
    page = n
    await tick()
    haut?.scrollIntoView({ block: 'start' })
    haut?.focus({ preventScroll: true })
  }
</script>

{#snippet barre(place)}
  <nav aria-label={`Pages, ${place} : ${nom}`} class="flex flex-wrap items-center justify-center gap-2">
    <Button variant="outline" size="icon" class="rounded-full" aria-label="Page précédente" disabled={vue === 1} onclick={() => aller(vue - 1)}><ChevronLeft class="size-4" aria-hidden="true" /></Button>
    <label class="flex h-(--hauteur-bouton) min-w-0 items-center rounded-full border border-input bg-card px-3 text-secondaire tabular-nums">
      <span class="sr-only">Aller à la page</span>
      <select value={vue} onchange={(e) => aller(Number(e.currentTarget.value))} class="max-w-60 min-w-0 bg-transparent outline-none">
        {#each { length: pages } as _, i}<option value={i + 1}>{i + 1} sur {pages} : {court(liste[i * PAR_PAGE]?.titre ?? '')}</option>{/each}
      </select>
    </label>
    <Button variant="outline" size="icon" class="rounded-full" aria-label="Page suivante" disabled={vue === pages} onclick={() => aller(vue + 1)}><ChevronRight class="size-4" aria-hidden="true" /></Button>
  </nav>
{/snippet}

<div bind:this={haut} tabindex="-1" class="scroll-mt-4 outline-none">
  {#if pages > 1}<div class="mb-5">{@render barre('en haut')}</div>{/if}
  <ul aria-label={nom} class="grid grid-cols-2 gap-x-4 gap-y-6 sm:grid-cols-3 {classe}">
    {#each montrees as r (r.id)}<li>{@render carte(r)}</li>{/each}
  </ul>
  {#if pages > 1}<div class="mt-8">{@render barre('en bas')}</div>{/if}
</div>
