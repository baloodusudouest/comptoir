<script>
  // Fiche d'un cocktail : le livre et la page du livre papier pour le retrouver sur l'étagère,
  // la note du livre, les lieux, les ingrédients en tableau avec le repère du doseur (ce qui manque en couleur de l'appli), recalculés pour N verres ou N litres, la préparation,
  // le verre et la déco, puis ce que le livre en dit (avis, origine, variante, autre nom).
  import { onDestroy, onMount } from 'svelte'
  import ArrowLeft from '@lucide/svelte/icons/arrow-left'
  import Heart from '@lucide/svelte/icons/heart'
  import Image from '@lucide/svelte/icons/image'
  import RefreshCw from '@lucide/svelte/icons/refresh-cw'
  import Martini from '@lucide/svelte/icons/martini'
  import { api } from '$lib/api.js'
  import { recharger, dose } from '$lib/donnees.svelte.js'
  import { doseur } from '$lib/doseur.js'
  import Portions from '$lib/components/Portions.svelte'
  import { Button } from '$lib/components/ui/button/index.js'
  import Vignette from '$lib/components/Vignette.svelte'
  import Attente from '$lib/components/Attente.svelte'
  import BoutonMaintenu from '$lib/components/BoutonMaintenu.svelte'
  import Editeur from '$lib/components/Editeur.svelte'
  import BandeauCommande from '$lib/components/BandeauCommande.svelte'

  let { id, session, commande = null } = $props()
  let r = $state(null)
  let erreur = $state('')
  let facteur = $state(1)                      // 2 verres → 2 ; 1,5 l d'un verre de 12 cl → 12,5
  let reglage = $state({ mode: 'verres', verres: 1, litres: 1 })
  let lienPreparer = $derived((reglage.mode === 'litres' ? `litres=${reglage.litres}` : `verres=${reglage.verres}`) + (commande ? `&commande=${commande}` : ''))
  // Rubriques du livre : le service (verre, déco) près de la préparation, le reste (avis, origine, variante…) en dessous
  const SERVICE = ['Verre', 'Déco']
  let service = $derived((r?.infos ?? []).filter((i) => SERVICE.includes(i.nom)))
  let livre = $derived((r?.infos ?? []).filter((i) => !SERVICE.includes(i.nom)))
  let edition = $state(false)
  let avecDoseur = $derived((r?.lignes ?? []).some((l) => doseur(l, facteur)))   // rien à mesurer : pas de colonne vide

  const sources = { livre: 'd\'après le livre', wikidata: 'd\'après Wikidata', regle: 'd\'après le nom', main: 'choisi à la main' }

  async function charger() {
    try { r = await api.get(`/api/recettes/${id}`) } catch (e) { erreur = e.message }
  }
  async function basculerFavori() {
    const f = await api.post(`/api/recettes/${id}/favori`, { favori: !r.favori })
    r.favori = f.favori
    recharger()
  }
  async function ignorer() {
    await api.post(`/api/recettes/${id}/ignorer`)
    await recharger()
    location.hash = '#/cocktails'
  }

  // ---------------------------------------------------------------- image fabriquée par le PC (0.14.0)
  // Le serveur la met en route et répond aussitôt ; la fiche relit l'état toutes les 3 s. L'ancienne image reste montrée.
  let vue = $state('image')                    // image, livre : quand les deux existent
  let messageImage = $state('')
  let minuterie = null
  let enFabrication = $derived(['attente', 'en_cours'].includes(r?.fabrication?.etat))
  function recevoir(x) {
    const nouvelle = x.illustration !== r.illustration
    r.illustration = x.illustration
    r.fabrication = x.fabrication
    if (nouvelle) recharger()                  // les listes montrent la même image
    clearTimeout(minuterie)
    if (enFabrication) minuterie = setTimeout(suivre, 3000)
  }
  async function suivre() {
    try { recevoir(await api.get(`/api/recettes/${id}/illustration`)) } catch { if (enFabrication) minuterie = setTimeout(suivre, 10000) }
  }
  async function fabriquer() {
    messageImage = ''
    try { recevoir(await api.post(`/api/recettes/${id}/illustration`)); vue = 'image' } catch (e) { messageImage = e.message }
  }
  async function retirer() {
    messageImage = ''
    try { recevoir(await api.del(`/api/recettes/${id}/illustration`)) } catch (e) { messageImage = e.message }
  }
  onDestroy(() => clearTimeout(minuterie))
  onMount(async () => { await charger(); if (enFabrication) suivre() })
</script>

<a href="#/cocktails" onclick={(e) => { if (history.length > 1) { e.preventDefault(); history.back() } }}
   class="mb-5 inline-flex items-center gap-1.5 text-secondaire text-muted-foreground hover:text-foreground">
  <ArrowLeft class="size-4" aria-hidden="true" /> Retour
</a>

{#if erreur}
  <p class="text-destructive" role="alert">{erreur}</p>
{:else if r && edition}
  <h1 class="titre mb-6">Corriger la recette</h1>
  <Editeur recette={r} mistral={session.mistral} onannuler={() => (edition = false)}
           onfini={(n) => { r = n; edition = false; recharger() }} />
{:else if !r}
  <Attente forme="liste" nombre={5} libelle="Lecture de la recette…" />
{:else if r}
  {#if commande}<BandeauCommande id={commande} classe="mb-6" />{/if}
  <article data-bloc class="grid gap-8 md:grid-cols-[minmax(0,2fr)_minmax(0,3fr)] md:gap-12">
    <div class="min-w-0">
      <Vignette recette={vue === 'livre' && r.photo ? { ...r, illustration: null } : r} taille="lg" />
      {#if r.illustration && r.photo}
        <div class="mt-3 flex flex-wrap gap-2" role="group" aria-label="Image montrée">
          <Button variant="outline" class="rounded-full" aria-pressed={vue === 'image'} onclick={() => (vue = 'image')}>Image générée</Button>
          <Button variant="outline" class="rounded-full" aria-pressed={vue === 'livre'} onclick={() => (vue = 'livre')}>Photo du livre</Button>
        </div>
      {:else if r.illustration}
        <p class="mt-3 text-petit text-muted-foreground">Image générée d'après les ingrédients.</p>
      {/if}
      {#if enFabrication}
        <p class="mt-3 text-secondaire text-muted-foreground" role="status">{r.fabrication.etat === 'attente' ? (r.fabrication.message ? `En attente : ${r.fabrication.message}` : 'D\'autres images passent avant, celle-ci suit.') : 'Le PC peint l\'image, environ 1 minute. Tu peux quitter la fiche.'} <a class="text-foreground underline underline-offset-4" href="#/cocktails/images">Voir la file</a></p>
      {:else if session.images}
        <div class="mt-3 flex flex-wrap gap-2">
          {#if r.illustration}
            <Button variant="relancer" onclick={fabriquer}><RefreshCw class="size-4" aria-hidden="true" /> Refaire l'image</Button>
            <BoutonMaintenu forme="bouton" nom="Retirer l'image" onconfirme={retirer} />
          {:else}
            <Button variant="outline" onclick={fabriquer}><Image class="size-4" aria-hidden="true" /> Générer une image</Button>
          {/if}
        </div>
      {/if}
      {#if messageImage || r.fabrication?.etat === 'erreur'}
        <p class="mt-2 text-secondaire text-destructive" role="alert">{messageImage || r.fabrication.message}</p>
      {/if}
    </div>
    <div class="min-w-0">
      <div class="flex items-start justify-between gap-4">
        <h1 class="carte-nom text-grand md:text-titre">{r.titre}</h1>
        <Button variant="outline" size="icon" class="shrink-0 rounded-full" onclick={basculerFavori} aria-pressed={r.favori} aria-label={r.favori ? 'Retirer des favoris' : 'Ajouter aux favoris'}>
          <Heart class={`size-5 ${r.favori ? 'fill-current' : ''}`} aria-hidden="true" />
        </Button>
      </div>
      <p class="mt-3 flex flex-wrap items-center gap-x-3 gap-y-1 text-muted-foreground">
        <span>{r.livre}{#if r.pages}, <span class="text-foreground">{r.pages}</span>{/if}</span>
        {#if r.note}
          <span class="tracking-[0.15em] text-app-texte" role="img" aria-label={`Note du livre : ${r.note} sur 5`}>{'★'.repeat(r.note)}<span class="text-muted-foreground/40">{'★'.repeat(Math.max(0, 5 - r.note))}</span></span>
        {/if}
      </p>
      {#if r.etat === 'a_verifier'}
        <p class="mt-3 rounded-xl border border-primary/50 px-4 py-2 text-secondaire" role="status">Découpage à vérifier : compare avec le livre, puis corrige ou valide dans « À traiter ».</p>
      {/if}

      {#if r.lieux.length}
        <dl class="mt-5 grid gap-1.5 text-secondaire">
          {#each r.lieux as l}
            <div class="flex flex-wrap gap-x-2">
              <dt class="text-muted-foreground">{l.sorte === 'cree_a' ? 'Créé à' : 'Évoque'}</dt>
              <dd><a class="underline-offset-4 hover:underline" href="#/cocktails/lieux">{l.chemin.slice().reverse().join(', ')}</a>
                <span class="text-muted-foreground">({sources[l.source] ?? l.source})</span></dd>
            </div>
          {/each}
        </dl>
      {/if}

      {#if r.chapeau}<p class="mt-5 max-w-prose">{r.chapeau}</p>{/if}

      <section aria-labelledby="titre-ingredients" class="mt-8">
        <div class="flex flex-wrap items-center justify-between gap-3">
          <h2 id="titre-ingredients" class="text-intertitre font-medium">Ingrédients</h2>
          <Portions lignes={r.lignes} bind:facteur bind:reglage />
        </div>
        <!-- Tableau (0.15.0) : quantité, repère du doseur, ingrédient -->
        <table class="mt-3 w-full text-left">
          <thead>
            <tr class="border-b text-secondaire text-muted-foreground">
              <th scope="col" class="py-2 pr-3 font-normal">Quantité</th>
              {#if avecDoseur}<th scope="col" class="py-2 pr-3 font-normal">Doseur</th>{/if}
              <th scope="col" class="py-2 font-normal">Ingrédient</th>
            </tr>
          </thead>
          <tbody class="divide-y">
            {#each r.lignes as l}
              <tr class="align-baseline">
                <td class="py-2.5 pr-3 tabular-nums text-muted-foreground">{dose(l, facteur)}</td>
                {#if avecDoseur}<td class="py-2.5 pr-3 tabular-nums">{#each (doseur(l, facteur) || '—').split(' + ') as part, i}{i ? ' + ' : ''}<span class="whitespace-nowrap">{part}</span>{/each}</td>{/if}
                <td class={`py-2.5 ${l.present || l.facultatif ? '' : 'text-app-texte'}`}>
                  {l.nom || l.texte}
                  {#if l.facultatif}<span class="text-secondaire text-muted-foreground"> (facultatif)</span>{/if}
                  {#if !l.present && !l.facultatif}<span class="sr-only"> (manque)</span>{/if}
                </td>
              </tr>
            {/each}
          </tbody>
        </table>
        {#if avecDoseur}<p class="mt-2 text-petit text-muted-foreground">Doseur : gros côté 3 cl, petit côté 1,5 cl. ½ petit : le petit côté à moitié. ≈ : au plus proche.</p>{/if}
        {#if r.manque}<p class="mt-2 text-secondaire text-app-texte">{r.manque > 1 ? `Il manque ${r.manque} ingrédients.` : 'Il manque un ingrédient.'}</p>{/if}
      </section>

      {#if r.etapes.length}
        <section aria-labelledby="titre-preparation" class="mt-8">
          <h2 id="titre-preparation" class="text-intertitre font-medium">Préparation</h2>
          <ol class="mt-3 grid list-decimal gap-2 pl-5 marker:text-muted-foreground">
            {#each r.etapes as e}<li class="max-w-prose pl-1">{e}</li>{/each}
          </ol>
        </section>
      {/if}

      {#if service.length}
        <dl class="mt-6 grid gap-x-4 gap-y-1.5 text-secondaire sm:grid-cols-[6rem_1fr]">
          {#each service as i}<dt class="text-muted-foreground">{i.nom}</dt><dd class="first-letter:uppercase">{i.texte}</dd>{/each}
        </dl>
      {/if}

      {#if livre.length}
        <section aria-labelledby="titre-livre" class="mt-8">
          <h2 id="titre-livre" class="text-intertitre font-medium">Dans le livre</h2>
          <dl class="mt-3 grid gap-3">
            {#each livre as i}
              <div><dt class="text-secondaire text-muted-foreground">{i.nom}</dt><dd class="mt-0.5 max-w-prose first-letter:uppercase">{i.texte}</dd></div>
            {/each}
          </dl>
        </section>
      {/if}

      <div class="mt-10 flex flex-wrap gap-2">
        <Button size="lg" href={`#/cocktail/${r.id}/preparer?${lienPreparer}`}><Martini class="size-4" aria-hidden="true" /> Préparer</Button>
        <Button size="lg" variant="outline" onclick={() => (edition = true)}>Corriger</Button>
        {#if r.etat === 'a_verifier'}
          <Button size="lg" variant="ghost" onclick={ignorer}>Ce n'est pas une recette</Button>
        {/if}
      </div>
    </div>
  </article>
{/if}
