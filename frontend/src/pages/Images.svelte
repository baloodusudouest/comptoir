<script>
  // Cocktails › Images (0.16.0) : l'image que le PC peint, la file d'attente, et ce qu'il a traité depuis ma dernière visite.
  // Relu toutes les 3 s pendant le travail, toutes les 15 s sinon, et seulement quand la page est visible.
  import { onDestroy, onMount } from 'svelte'
  import { api } from '$lib/api.js'
  import { dateHeure } from '$lib/dates.ts'
  import { recharger } from '$lib/donnees.svelte.js'
  import { visite } from '$lib/visite.svelte.js'
  import { Button } from '$lib/components/ui/button/index.js'
  import { dureeLot } from '$lib/images.js'
  import Attente from '$lib/components/Attente.svelte'
  import BoutonMaintenu from '$lib/components/BoutonMaintenu.svelte'
  import LancerImages from '$lib/components/LancerImages.svelte'
  import Repliable from '$lib/components/Repliable.svelte'
  import Vignette from '$lib/components/Vignette.svelte'

  let d = $state(null)
  let erreur = $state('')
  let tout = $state(false)
  let minuterie = null
  let fini = false

  async function lire() {
    clearTimeout(minuterie)
    const demande = tout
    try {
      const n = await api.get('/api/images' + (tout ? '' : `?depuis=${visite.depuis / 1000}`))
      if (demande !== tout || fini) return
      if (d && n.avec_image !== d.avec_image) recharger()      // les listes montrent la nouvelle image
      d = n; erreur = ''
    } catch (e) { erreur = e.message }
    clearTimeout(minuterie)
    if (!fini && document.visibilityState === 'visible') minuterie = setTimeout(lire, d?.en_cours || d?.attente.length || d?.controle.en_cours || d?.controle.attente ? 3000 : 15000)
  }
  async function vider() {
    try { await api.del('/api/images/file'); await lire() } catch (e) { erreur = e.message }
  }
  function basculer(v) { tout = v; lire() }
  const duree = (s) => s < 60 ? `${Math.round(s)} s` : `${Math.floor(s / 60)} min ${String(Math.round(s) % 60).padStart(2, '0')}`
  let ratees = $derived(d ? d.total - d.reussies : 0)
  onMount(lire)
  onDestroy(() => { fini = true; clearTimeout(minuterie) })
</script>

<svelte:document onvisibilitychange={() => document.visibilityState === 'visible' && lire()} />

{#if erreur}<p class="mb-4 text-destructive" role="alert">{erreur}</p>{/if}
{#if !d}
  {#if !erreur}<Attente forme="liste" nombre={4} libelle="Lecture des images…" />{/if}
{:else}
  <p class="mb-5 text-secondaire text-muted-foreground">{d.avec_image} {d.avec_image > 1 ? 'cocktails ont' : 'cocktail a'} une image générée, sur {d.recettes}.</p>

  <LancerImages avecImage={d.avec_image} occupe={d.attente_total + d.controle.attente + (d.en_cours ? 1 : 0) + (d.controle.en_cours ? 1 : 0)} secondes={d.secondes_par_image} onlance={lire} />

  <section aria-labelledby="titre-en-cours" class="mb-5 rounded-2xl border bg-card px-4 py-3">
    <h2 id="titre-en-cours" class="text-secondaire text-muted-foreground">En cours sur le PC</h2>
    {#if d.en_cours}
      <p class="mt-1 flex flex-wrap items-baseline justify-between gap-x-4">
        <a class="text-intertitre underline-offset-4 hover:underline" href={`#/cocktail/${d.en_cours.id}`}>{d.en_cours.titre}</a>
        <span class="tabular-nums text-muted-foreground">depuis {duree(d.en_cours.secondes)}</span>
      </p>
    {:else if d.controle.en_cours}
      <p class="mt-1 flex flex-wrap items-baseline justify-between gap-x-4">
        <span>Contrôle de <a class="underline-offset-4 hover:underline" href={`#/cocktail/${d.controle.en_cours.id}`}>{d.controle.en_cours.titre}</a></span>
        <span class="tabular-nums text-muted-foreground">depuis {duree(d.controle.en_cours.secondes)}</span>
      </p>
    {:else}
      <p class="mt-1">Aucune image en cours.</p>
    {/if}
  </section>

  {#if d.pause}<p class="mb-5 rounded-xl border border-primary/50 px-4 py-2 text-secondaire" role="status">File en pause : {d.pause}{d.pause.startsWith('Le contrôle') || d.pause.startsWith('Une soirée') ? '' : ' Nouvel essai toutes les 5 minutes.'}</p>{/if}
  {#if d.controle.attente}<p class="mb-3 text-secondaire text-muted-foreground">{d.controle.attente} {d.controle.attente > 1 ? 'images attendent leur' : 'image attend son'} contrôle.{#if !d.attente.length}{' '}<BoutonMaintenu forme="bouton" nom="Vider la file" onconfirme={vider} />{/if}</p>{/if}
  {#if d.attente.length}
    <div class="mb-3 flex flex-wrap items-center justify-between gap-3">
      <p class="text-secondaire text-muted-foreground">{dureeLot(d.attente_total, d.secondes_par_image).replace(/^e/, 'E')} de travail en attente.</p>
      <BoutonMaintenu forme="bouton" nom="Vider la file" onconfirme={vider} />
    </div>
    <Repliable titre="File d'attente" nombre={d.attente_total} class="mb-5">
      <ol aria-label="File d'attente" class="divide-y">
        {#each d.attente as x, i (x.id)}
          <li class="flex gap-3 px-2 py-2.5"><span class="w-6 shrink-0 text-right tabular-nums text-muted-foreground">{i + 1}</span>
            <a class="min-w-0 underline-offset-4 hover:underline" href={`#/cocktail/${x.id}`}>{x.titre}</a></li>
        {/each}
      </ol>
      {#if d.attente_total > d.attente.length}<p class="px-2 py-2 text-secondaire text-muted-foreground">Et {d.attente_total - d.attente.length} autres.</p>{/if}
    </Repliable>
  {:else}
    <p class="mb-5 text-muted-foreground">Aucune image en attente.</p>
  {/if}

  <section aria-labelledby="titre-traitees" class="mt-8">
    <h2 id="titre-traitees" class="text-intertitre font-medium">Traitées par le PC</h2>
    <div class="mt-3 flex flex-wrap gap-2" role="group" aria-label="Période">
      <Button variant="outline" class="rounded-full" aria-pressed={!tout} onclick={() => basculer(false)}>Depuis ma dernière visite</Button>
      <Button variant="outline" class="rounded-full" aria-pressed={tout} onclick={() => basculer(true)}>Tout</Button>
    </div>
    <p class="mt-3 text-secondaire text-muted-foreground" role="status">
      {d.reussies} {d.reussies > 1 ? 'images réussies' : 'image réussie'}{ratees ? `, ${ratees} ${ratees > 1 ? 'ratées' : 'ratée'}` : ''}{!tout && visite.depuis ? `, depuis le ${dateHeure(new Date(visite.depuis))}` : ''}{d.total > d.traitees.length ? ` ; les ${d.traitees.length} dernières sont montrées` : ''}.
    </p>
    {#if d.traitees.length}
      <ul aria-label="Images traitées" class="mt-3 divide-y rounded-2xl border bg-card">
        {#each d.traitees as x (x.id)}
          <li class="flex items-center gap-3 px-3 py-2.5">
            {#if x.recette}<Vignette recette={{ id: x.recette, titre: x.titre, illustration: x.illustration, photo: x.photo }} taille="sm" class="shrink-0" />{/if}
            <div class="min-w-0 flex-1">
              {#if x.recette}<a class="underline-offset-4 hover:underline" href={`#/cocktail/${x.recette}`}>{x.titre}</a>{:else}{x.titre}{/if}
              {#if x.reussie}
                <p class="text-secondaire text-muted-foreground">{dateHeure(x.le)}{x.secondes ? `, en ${duree(x.secondes)}` : ''}</p>
              {:else}
                <p class="text-secondaire text-destructive">Ratée, {dateHeure(x.le)} : {x.message}</p>
              {/if}
            </div>
          </li>
        {/each}
      </ul>
    {/if}
  </section>
{/if}
