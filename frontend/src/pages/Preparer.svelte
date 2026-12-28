<script>
  // Mode Préparer : plein écran, une étape à la fois, en grand. Ingrédients à cocher, quantités pour N verres ou N litres,
  // écran maintenu allumé, boutons larges et balayage pour avancer (mains mouillées).
  // Une colonne sur téléphone ; ingrédients | étape à partir de la largeur d'une tablette.
  import { onMount } from 'svelte'
  import X from '@lucide/svelte/icons/x'
  import Check from '@lucide/svelte/icons/check'
  import { api } from '$lib/api.js'
  import { dose } from '$lib/donnees.svelte.js'
  import { aPreparer, rendrePrete } from '$lib/soiree.svelte.js'
  import { doseur } from '$lib/doseur.js'
  import { Button } from '$lib/components/ui/button/index.js'
  import Attente from '$lib/components/Attente.svelte'
  import BandeauCommande from '$lib/components/BandeauCommande.svelte'
  import Portions from '$lib/components/Portions.svelte'

  let { id } = $props()
  let r = $state(null)
  // ?verres=3 ou ?litres=1.5, venus de la fiche
  const parametres = new URLSearchParams(location.hash.split('?')[1] || '')
  const reglage = parametres.get('litres')
    ? { mode: 'litres', verres: 1, litres: Math.min(20, Math.max(0.1, Number(parametres.get('litres')) || 1)) }
    : { mode: 'verres', verres: Math.min(50, Math.max(1, Math.round(Number(parametres.get('verres')) || 1))), litres: 1 }
  const commande = Number(parametres.get('commande')) || null      // 0.26.0 : ouvert depuis une commande d'invité
  const retour = `#/cocktail/${id}${commande ? `?commande=${commande}` : ''}`
  let refus = $state('')
  const pret = async () => { refus = ''; try { await rendrePrete(commande) } catch (e) { refus = e.message } }
  let facteur = $state(reglage.mode === 'verres' ? reglage.verres : 1)
  let etape = $state(0)
  let coches = $state(new Set())
  let eveille = $state('')          // « Écran maintenu allumé » ou la raison de l'échec
  let verrou = null

  let etapes = $derived(r ? (r.etapes.length ? r.etapes : ['Assembler les ingrédients et servir.']) : [])

  async function garderAllume() {
    if (!window.isSecureContext) {
      // Le navigateur ne garde l'écran allumé que sur une adresse en HTTPS (Tailscale Serve, par exemple)
      eveille = "L'écran ne peut rester allumé que si Comptoir est ouvert en HTTPS : règle la mise en veille de l'appareil, ou ouvre l'adresse HTTPS."
      return
    }
    try {
      verrou = await navigator.wakeLock.request('screen')
      eveille = 'Écran maintenu allumé'
    } catch {
      // Navigateur sans Wake Lock (iOS avant 16.4) ou demande refusée : on le dit, sans bricolage
      eveille = "Ce navigateur ne peut pas garder l'écran allumé : règle la mise en veille de l'appareil."
    }
  }
  function cocher(i) {
    const n = new Set(coches)
    n.has(i) ? n.delete(i) : n.add(i)
    coches = n
  }
  function suivant() { if (etape < etapes.length - 1) etape++ }
  function precedent() { if (etape > 0) etape-- }

  let debutX = null
  function toucher(e) { debutX = e.touches[0].clientX }
  function relacher(e) {
    if (debutX == null) return
    const d = e.changedTouches[0].clientX - debutX
    if (Math.abs(d) > 60) (d < 0 ? suivant : precedent)()
    debutX = null
  }

  onMount(async () => {
    r = await api.get(`/api/recettes/${id}`)
    garderAllume()
    const reprise = () => document.visibilityState === 'visible' && garderAllume()
    document.addEventListener('visibilitychange', reprise)
    return () => { document.removeEventListener('visibilitychange', reprise); verrou?.release?.() }
  })
</script>

<svelte:window onkeydown={(e) => { if (e.key === 'ArrowRight') suivant(); if (e.key === 'ArrowLeft') precedent() }} />


{#if !r}
  <div class="p-4"><Attente forme="liste" nombre={5} libelle="Préparation de la recette…" /></div>
{:else}
  <div class="flex min-h-dvh flex-col px-[max(1rem,env(safe-area-inset-left))] pt-[calc(0.75rem+env(safe-area-inset-top))] pb-[calc(1rem+env(safe-area-inset-bottom))] md:px-8"
       ontouchstart={toucher} ontouchend={relacher} role="presentation">
    <header class="flex items-center justify-between gap-3">
      <Button variant="outline" class="rounded-full" href={retour}><X class="size-4" aria-hidden="true" /> Quitter</Button>
      <Portions lignes={r.lignes} bind:facteur {reglage} grand />
    </header>

    {#if commande}<BandeauCommande id={commande} bouton={false} classe="mt-4" />{/if}
    <h1 class="carte-nom mt-5 text-grand md:text-titre">{r.titre}</h1>
    {#if (r.infos ?? []).some((i) => i.nom === 'Verre' || i.nom === 'Déco')}
      <p class="mt-1 flex flex-wrap gap-x-5 text-muted-foreground">
        {#each r.infos.filter((i) => i.nom === 'Verre' || i.nom === 'Déco') as i}<span>{i.nom} : <span class="text-foreground">{i.texte}</span></span>{/each}
      </p>
    {/if}
    {#if eveille}<p class="mt-1 text-petit text-muted-foreground" role="status">{eveille}</p>{/if}

    <div class="mt-6 grid flex-1 gap-8 md:grid-cols-[minmax(0,2fr)_minmax(0,3fr)] md:gap-12">
      <section aria-labelledby="titre-a-verser">
        <h2 id="titre-a-verser" class="sr-only">Ingrédients à verser</h2>
        <ul class="grid gap-2">
          {#each r.lignes as l, i}
            <li>
              <!-- Mains mouillées : lignes hautes (min. 56 px), le même bouton commun que partout -->
              <Button variant="outline" role="checkbox" aria-checked={coches.has(i)} onclick={() => cocher(i)}
                      class="h-auto min-h-14 w-full justify-start gap-4 rounded-2xl px-4 py-3 text-left text-intertitre font-normal whitespace-normal transition-colors aria-checked:border-transparent aria-checked:bg-secondary aria-checked:text-muted-foreground">
                <span class="grid size-7 shrink-0 place-items-center rounded-full border-2 border-primary" aria-hidden="true">
                  {#if coches.has(i)}<Check class="size-4 text-app-texte" />{/if}
                </span>
                <span class="min-w-0">
                  <span class="tabular-nums font-medium">{dose(l, facteur)}</span>
                  <span class={coches.has(i) ? 'line-through' : ''}>{l.nom || l.texte}</span>
                  {#if doseur(l, facteur)}<span class="mt-0.5 block text-secondaire text-muted-foreground">{doseur(l, facteur)}</span>{/if}
                </span>
              </Button>
            </li>
          {/each}
        </ul>
      </section>

      <section aria-labelledby="titre-etape" aria-live="polite" class="flex flex-col">
        <h2 id="titre-etape" class="text-muted-foreground">Étape {etape + 1} sur {etapes.length}</h2>
        <p class="etape-grande mt-3 max-w-[30ch]">{etapes[etape]}</p>
        <div class="mt-auto grid grid-cols-2 gap-3 pt-8">
          <Button variant="outline" onclick={precedent} disabled={etape === 0} class="h-16 rounded-2xl text-intertitre">Précédente</Button>
          {#if etape < etapes.length - 1}
            <Button onclick={suivant} class="h-16 rounded-2xl text-intertitre">Suivante</Button>
          {:else if aPreparer(commande)}
            <Button variant="valider" onclick={pret} class="h-16 rounded-2xl text-intertitre">Prêt</Button>
          {:else}
            <Button href={retour} class="h-16 rounded-2xl text-intertitre">Santé !</Button>
          {/if}
        </div>
        {#if refus}<p class="mt-3 text-secondaire text-destructive" role="alert">{refus}</p>{/if}
      </section>
    </div>
  </div>
{/if}
