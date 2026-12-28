<script>
  // « Réglages » (0.11.0), par blocs dans l'ordre commun : « Le bar » (les équivalences d'ingrédients), « Carte des invités » (0.20.0), Restaurer les
  // réglages, le Journal commun, les lignes d'état (Données), puis la version et la déconnexion.
  // La recherche d'origine dans Wikidata est sous la fiche du service dans Connexion (`reglages_lien`) ; les livres EPUB
  // importés (importer, exporter, supprimer, corbeille) sont aussi dans Connexion, sur la fiche « Livres ».
  import { onMount } from 'svelte'
  import { api } from '$lib/api.js'
  import { NOM_APPLI } from '$lib/config.js'
  import { dateCourte } from '$lib/dates.ts'
  import { recharger } from '$lib/donnees.svelte.js'
  import { Button } from '$lib/components/ui/button/index.js'
  import Champ from '$lib/components/Champ.svelte'
  import Journal from '$lib/components/Journal.svelte'
  import Repliable from '$lib/components/Repliable.svelte'
  import BoutonMaintenu from '$lib/components/BoutonMaintenu.svelte'
  import Attente from '$lib/components/Attente.svelte'
  import PrixInvites from '$lib/components/PrixInvites.svelte'
  import Vide from '$lib/components/Vide.svelte'

  let { session, deconnecter, onversion = () => {} } = $props()
  let journal = $state(null)            // le Journal est rechargé par journal.lire(), jamais recréé
  let noms = $state({})                 // libellés des réglages, donnés par le serveur
  const nom = (cle) => noms[cle] ?? 'Un autre réglage'

  // ------------------------------------------------------------ Le bar : équivalences d'ingrédients
  let equivalences = $state(null)
  let ingredients = $state([])
  let eqA = $state('')
  let eqB = $state('')
  let messageBar = $state('')
  let erreurBar = $state('')
  let envoiBar = $state(false)
  const INPUT = 'h-(--hauteur-bouton) min-w-0 rounded-lg border border-input bg-card px-3 text-courant outline-none focus:border-ring'
  const choix = (v) => ingredients.find((i) => i.chemin.join(' › ') === v) ?? ingredients.find((i) => i.nom === v && i.niveau !== 'categorie')

  async function lireBar() {
    try {
      ;[equivalences, ingredients] = await Promise.all([api.get('/api/equivalences'), api.get('/api/ingredients')])
    } catch (e) { erreurBar = e.message }
  }
  async function ajouterEquivalence(e) {
    e.preventDefault()
    messageBar = erreurBar = ''
    const a = choix(eqA), b = choix(eqB)
    if (!a || !b) { erreurBar = 'Choisis deux ingrédients dans la liste.'; return }
    envoiBar = true
    try {
      equivalences = await api.post('/api/equivalences', { a: a.id, b: b.id })
      messageBar = `Équivalence ajoutée : ${a.nom} = ${b.nom}.`
      eqA = eqB = ''
      await Promise.all([recharger(), journal?.lire()])
    } catch (err) { erreurBar = err.message }
    envoiBar = false
  }
  async function retirerEquivalence(e) {
    messageBar = erreurBar = ''
    try {
      equivalences = await api.del(`/api/equivalences/${e.a}/${e.b}`)
      messageBar = `Équivalence retirée : ${e.nom_a} = ${e.nom_b}.`
      await Promise.all([recharger(), journal?.lire()])
    } catch (err) { erreurBar = err.message }
  }

  // ------------------------------------------------------------ restaurer
  let rest = $state({ ouvert: false, dates: [], le: '', diff: null, version: '', message: '', attente: false, confirmer: false })
  function valeur(v) {
    if (typeof v === 'boolean') return v ? 'oui' : 'non'
    if (v === null || v === undefined || v === '') return '(vide)'
    const s = String(v)
    return s.length > 80 ? s.slice(0, 79) + '…' : s
  }
  async function ouvrirRestaurer() {
    rest = { ouvert: true, dates: [], le: '', diff: null, version: '', message: '', attente: true, confirmer: false }
    try { rest.dates = (await api.get('/api/restaurer')).dates; rest.le = rest.dates[0] ?? ''; if (rest.le) await voirDifferences() }
    catch (err) { rest.message = err.message }
    rest.attente = false
  }
  async function voirDifferences() {
    rest.diff = null; rest.message = ''; rest.attente = true; rest.confirmer = false
    try { const v = await api.get('/api/restaurer?le=' + encodeURIComponent(rest.le)); rest.diff = v.differences; rest.version = v.version }
    catch (err) { rest.message = err.message }
    rest.attente = false
  }
  async function confirmerRestaurer() {
    rest.attente = true; rest.message = ''
    try {
      const r2 = await api.post('/api/restaurer', { le: rest.le })
      rest.diff = []
      const faits = r2.appliques ?? []
      rest.message = faits.length ? `Réglages du ${dateCourte(rest.le)} remis : ${faits.length} changé${faits.length > 1 ? 's' : ''}.` : 'Rien à restaurer.'
      await Promise.all([journal?.lire(), recharger()])
    } catch (err) { rest.message = err.message }
    rest.confirmer = false
    rest.attente = false
  }

  // ------------------------------------------------------------ lignes d'état (GET /api/etat)
  let etat = $state(null)
  let erreurEtat = $state(false)
  async function lireEtat() { try { etat = await api.get('/api/etat') } catch { erreurEtat = true } }

  onMount(async () => {
    lireBar(); lireEtat()
    try { noms = (await api.get('/api/reglages')).noms ?? {} } catch { /* déconnecté */ }
  })
</script>

<header class="mb-5">
  <h1 class="titre">Réglages</h1>
</header>

<div class="flex min-w-0 flex-col gap-4">
  <section class="flex min-w-0 flex-col gap-3 rounded-2xl border bg-card p-5" aria-label="Le bar">
    <div>
      <h2 class="text-intertitre font-semibold">Le bar</h2>
      <p class="mt-1 text-secondaire text-muted-foreground">Deux ingrédients qui se remplacent l'un l'autre chez toi, dans les deux sens (par exemple, sirop de sucre et sirop d'agave). La recherche d'origine dans Wikidata se règle dans Connexion, sous sa fiche.</p>
    </div>
    {#if equivalences === null}
      <Attente forme="liste" nombre={2} libelle="Lecture des équivalences" />
    {:else if equivalences.length}
      <Repliable titre="Équivalences déclarées" nombre={equivalences.length}>
        <ul class="divide-y" aria-label="Équivalences déclarées">
          {#each equivalences as e (e.a + e.b)}
            <li class="flex items-center justify-between gap-3 py-2">
              <span class="min-w-0 break-words">{e.nom_a} = {e.nom_b}</span>
              <BoutonMaintenu nom="Retirer" onconfirme={() => retirerEquivalence(e)} />
            </li>
          {/each}
        </ul>
      </Repliable>
    {:else}
      <Vide ton="calme" titre="Aucune équivalence déclarée." />
    {/if}
    <form class="flex flex-wrap items-end gap-3" onsubmit={ajouterEquivalence}>
      <Champ label="Premier ingrédient" class="w-full sm:w-60">
        <input list="liste-ingredients" bind:value={eqA} placeholder="Chercher un ingrédient" class={INPUT} />
      </Champ>
      <Champ label="Second ingrédient" class="w-full sm:w-60">
        <input list="liste-ingredients" bind:value={eqB} placeholder="Chercher un ingrédient" class={INPUT} />
      </Champ>
      <Button type="submit" attente={!eqA || !eqB} disabled={envoiBar}>{envoiBar ? 'Ajout…' : 'Ajouter'}</Button>
    </form>
    <datalist id="liste-ingredients">{#each ingredients.filter((i) => i.niveau !== 'categorie') as i}<option value={i.chemin.join(' › ')}></option>{/each}</datalist>
    {#if messageBar}<p class="text-secondaire" role="status">{messageBar}</p>{/if}
    {#if erreurBar}<p class="text-secondaire text-destructive" role="alert">{erreurBar}</p>{/if}
  </section>

  <PrixInvites onchange={() => journal?.lire()} />

  <section class="flex min-w-0 flex-col gap-4 rounded-2xl border bg-card p-5" aria-label="Restaurer les réglages">
    <div>
      <h2 class="text-intertitre font-semibold">Restaurer les réglages</h2>
      <p class="mt-1 text-secondaire text-muted-foreground">Reprendre les réglages d'un jour gardé par l'Anneau (rien d'autre : ni les livres, ni le bar, ni les favoris). Choisis une date, vérifie ce qui changerait, puis confirme.</p>
    </div>
    {#if !rest.ouvert}
      <div><Button variant="outline" onclick={ouvrirRestaurer}>Voir les sauvegardes</Button></div>
    {:else}
      {#if rest.dates.length}
        <Champ label="Sauvegarde du">
          <select class={INPUT} bind:value={rest.le} onchange={voirDifferences} disabled={rest.attente}>
            {#each rest.dates as d}<option value={d}>{dateCourte(d)}</option>{/each}
          </select>
        </Champ>
      {/if}
      {#if rest.diff && rest.diff.length}
        <Repliable titre="Différences" nombre={rest.diff.length}>
          <ul class="grid gap-2 p-1 text-secondaire" aria-label="Différences">
            {#each rest.diff as d}
              <li class="min-w-0 rounded-lg border bg-background px-3 py-2">
                <span class="block text-muted-foreground">{nom(d.cle)}</span>
                <span class="block break-words"><span class="text-muted-foreground line-through">{valeur(d.actuel)}</span> <span aria-hidden="true">→</span><span class="sr-only">devient</span> {valeur(d.sauve)}</span>
              </li>
            {/each}
          </ul>
        </Repliable>
        {#if rest.confirmer}
          <div class="flex flex-wrap items-center gap-2" role="group" aria-label="Confirmer la restauration">
            <span class="text-secondaire">Remplacer {rest.diff.length} réglage{rest.diff.length > 1 ? 's' : ''} ?</span>
            <Button variant="valider" onclick={confirmerRestaurer} disabled={rest.attente}>Confirmer</Button>
            <Button variant="outline" onclick={() => (rest.confirmer = false)}>Annuler</Button>
          </div>
        {:else}
          <div class="flex flex-wrap items-center gap-3">
            <Button onclick={() => (rest.confirmer = true)} disabled={rest.attente}>Restaurer</Button>
            <span class="text-petit text-muted-foreground">Sauvegarde faite par Comptoir {rest.version || '?'}.</span>
          </div>
        {/if}
      {:else if rest.diff && !rest.message}
        <p class="text-secondaire text-muted-foreground">Rien à restaurer : les réglages actuels sont ceux de cette sauvegarde.</p>
      {:else if !rest.dates.length && !rest.attente && !rest.message}
        <p class="text-secondaire text-muted-foreground" role="status">L'Anneau n'a encore aucune sauvegarde de cette appli.</p>
      {/if}
      {#if rest.attente}<p class="text-secondaire text-muted-foreground" role="status">Lecture chez l'Anneau…</p>{/if}
      {#if rest.message}<p class="text-secondaire" role="status">{rest.message}</p>{/if}
    {/if}
  </section>

  <div class="min-w-0"><Journal bind:this={journal} onchange={() => { lireBar(); recharger() }} /></div>

  <section class="rounded-2xl border bg-card p-5" aria-label="État">
    <h2 class="text-intertitre font-semibold">État</h2>
    <dl class="mt-3 grid gap-x-6 gap-y-2 text-secondaire sm:grid-cols-[auto_1fr]">
      <dt class="text-muted-foreground">Données</dt>
      <dd>{#if etat}{etat.donnees_ecriture ? 'écriture possible' : 'écriture refusée'}{:else if erreurEtat}état indisponible{:else}lecture…{/if}</dd>
    </dl>
  </section>
</div>

<p class="mt-6 flex items-center justify-between gap-3 text-secondaire text-muted-foreground">
  <Button variant="ghost" onclick={onversion} aria-haspopup="dialog" aria-label={`Nouveautés de la version ${session.version}`}>{NOM_APPLI} {session.version}</Button>
  <Button variant="outline" onclick={deconnecter}>Se déconnecter</Button>
</p>
