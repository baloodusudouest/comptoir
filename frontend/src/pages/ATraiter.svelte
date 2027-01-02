<script>
  // À traiter : une tuile par type de question, avec son nombre. Une tuile ouvre sa liste.
  // Rien n'est décidé seul : recettes douteuses, noms d'ingrédients inconnus, origines incertaines, lieux ambigus.
  import ArrowLeft from '@lucide/svelte/icons/arrow-left'
  import { api } from '$lib/api.js'
  import { recharger } from '$lib/donnees.svelte.js'
  import { soiree } from '$lib/soiree.svelte.js'
  import { Button } from '$lib/components/ui/button/index.js'
  import AllerALaTuile from '$lib/services/AllerALaTuile.svelte'
  import Attente from '$lib/components/Attente.svelte'
  import Vide from '$lib/components/Vide.svelte'
  import AnecdoteInvite from '$lib/components/AnecdoteInvite.svelte'
  import ImagesDouteuses from '$lib/components/ImagesDouteuses.svelte'
  import CommandeInvite from '$lib/components/CommandeInvite.svelte'

  let { sous = '' } = $props()
  let donnees = $state(null)
  let ingredients = $state([])
  let gens = $state([])
  let erreur = $state('')
  let choix = $state({})       // id de la question → valeur saisie

  const explications = {
    commande: 'Ouvre le cocktail, prépare-le, puis appuie sur Prêt. Ton ami le voit sur son téléphone ; s\'il a commandé sur la tablette du bar, appelle-le.',
    anecdote: 'Écrites par tes invités à la place d\'un gage. Relis, corrige, puis range : elle devient une pépite de sa fiche dans carnet, où La Récidive pioche.',
    image: 'L\'IA du PC les trouve ratées, deux fois de suite. Elles sont cachées en attendant ta réponse : elle se trompe parfois, ton œil décide. Coche, puis réponds pour toutes à la fois.',
    recette: 'Le découpage de ces recettes est incertain : compare avec le livre, puis valide ou corrige.',
    ingredient: 'Noms d\'ingrédients que Comptoir ne reconnaît pas. Une réponse vaut pour toutes les recettes qui les emploient.',
    origine: 'Wikidata propose plusieurs origines, ou une origine que Comptoir ne situe pas encore : choisis un « nouveau lieu » pour l\'ajouter.',
    evoque: 'Ces noms ressemblent à un lieu, mais peuvent vouloir dire autre chose.',
  }
  // Un nom de lieu long passe à la ligne dans son bouton
  const LIEU = 'h-auto min-h-(--hauteur-bouton) max-w-full whitespace-normal py-1.5 text-left'
  let ajout = $state(null)     // question dont le nouveau lieu est en train d'être situé
  let refus = $state({})       // id de la question → pourquoi le lieu n'a pas été ajouté
  const INPUT = 'h-(--hauteur-bouton) rounded-lg border border-input bg-card px-3 text-courant outline-none focus:border-ring'

  async function charger() {
    try {
      donnees = await api.get('/api/a-traiter')
      if (sous === 'anecdote' && !gens.length) { const r = await api.get('/api/personnes'); gens = r.personnes; if (r.panne) erreur = r.panne }
      if (sous === 'ingredient' && !ingredients.length) ingredients = await api.get('/api/ingredients')
    } catch (e) { erreur = e.message }
  }
  async function repondre(q, corps) {
    erreur = ''
    try {
      await api.post(`/api/a-traiter/${q.id}`, corps)
      await Promise.all([charger(), recharger()])
    } catch (e) { erreur = e.message }
  }
  async function ajouter(q, libelle) {
    ajout = q.id
    refus[q.id] = ''
    try {
      await api.post(`/api/a-traiter/${q.id}`, { nouveau: libelle })
      await Promise.all([charger(), recharger()])
    } catch (e) { refus[q.id] = e.message }
    ajout = null
  }
  async function ignorerRecette(q) {
    await api.post(`/api/recettes/${q.recette_id}/ignorer`)
    await Promise.all([charger(), recharger()])
  }
  let elements = $derived((donnees?.elements ?? []).filter((e) => e.type === sous))
  let parents = $derived(ingredients.filter((i) => i.niveau !== 'variante'))
  const parNom = (nom) => ingredients.find((i) => i.chemin.join(' › ') === nom || i.nom === nom)
  // 0.26.0 : une commande qui arrive, ou qui vient d'être rendue prête, change la liste sans recharger la page
  const suivies = $derived(soiree.commandes.map((c) => c.id + c.etat).join())
  $effect(() => { suivies; charger() })
</script>

{#if !sous}
  <AllerALaTuile pret={donnees != null} />
  <h1 class="titre mb-6">À traiter</h1>
  {#if erreur}<p class="text-destructive" role="alert">{erreur}</p>{/if}
  {#if !donnees && !erreur}
    <Attente forme="tuiles" nombre={3} libelle="Lecture des questions…" />
  {:else if donnees}
    {@const pleines = donnees.tuiles.filter((t) => t.nombre)}
    {#if !pleines.length}
      <Vide ton="calme" titre="Rien à traiter." />
    {:else}
      <ul aria-label="Questions" class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {#each pleines as t (t.type)}
          {#if t.type === 'donnees'}
            <!-- Le dossier de données refuse l'écriture : rien à décider ici, la tuile dit quoi vérifier -->
            <li id={t.type} class="flex h-full flex-col justify-between gap-3 rounded-2xl border border-destructive/60 bg-card p-5">
              <span class="font-medium">Le dossier de données refuse l'écriture</span>
              <span class="text-secondaire text-muted-foreground">Comptoir lit encore ses livres, mais ne peut plus rien enregistrer. Vérifie les droits du dossier de données de l'appli ; la tuile disparaît dès qu'il accepte de nouveau l'écriture (contrôle toutes les heures).</span>
            </li>
          {:else}
            <li id={t.type}>
              <a href={`#/a-traiter/${t.type}`} class="flex h-full flex-col justify-between gap-6 rounded-2xl border bg-card p-5 hover:border-primary/60">
                <span class="chiffre text-affiche text-app-texte">{t.nombre}</span>
                <span class="font-medium">{t.nom}</span>
              </a>
            </li>
          {/if}
        {/each}
      </ul>
    {/if}
  {/if}
{:else}
  <a href="#/a-traiter" class="mb-5 inline-flex items-center gap-1.5 text-secondaire text-muted-foreground hover:text-foreground"><ArrowLeft class="size-4" aria-hidden="true" /> À traiter</a>
  <h1 class="titre">{donnees?.tuiles.find((t) => t.type === sous)?.nom ?? 'À traiter'}</h1>
  <p class="mt-2 mb-6 max-w-prose text-muted-foreground">{explications[sous]}</p>
  {#if erreur}<p class="mb-4 text-secondaire text-destructive" role="alert">{erreur}</p>{/if}
  {#if !donnees && !erreur}
    <Attente forme="liste" nombre={3} libelle="Lecture des questions…" />
  {:else if donnees && !elements.length}
    <Vide ton="calme" titre="Rien à traiter." />
  {/if}
  {#if sous === 'image'}
    {#if elements.length}<ImagesDouteuses images={elements} onfini={() => Promise.all([charger(), recharger()])} />{/if}
  {:else}
  <ul aria-label="Liste à traiter" class="grid gap-4">
    {#each elements as q (q.id)}
      <li class="rounded-2xl border bg-card p-5" data-bloc>
        {#if q.type === 'commande'}
          <CommandeInvite commande={q} />
        {:else if q.type === 'anecdote'}
          <AnecdoteInvite anecdote={q} {gens} onfini={charger} />
        {:else if q.type === 'recette'}
          <p class="carte-nom-petit">{q.recette_titre}</p>
          <p class="mt-1 text-secondaire text-muted-foreground">{q.livre} : {q.donnees.raisons?.join(', ')}</p>
          <pre class="mt-3 max-h-40 overflow-auto rounded-lg bg-secondary/50 p-3 font-sans text-secondaire whitespace-pre-wrap">{q.texte_original}</pre>
          <div class="mt-4 flex flex-wrap gap-2">
            <Button href={`#/cocktail/${q.recette_id}`}>Ouvrir et corriger</Button>
            <Button variant="outline" onclick={() => repondre(q, { action: 'valider' })}>Valider tel quel</Button>
            <Button variant="ghost" onclick={() => ignorerRecette(q)}>Ce n'est pas une recette</Button>
          </div>
        {:else if q.type === 'ingredient'}
          <p><span class="font-medium">« {q.donnees.nom} »</span>{' '}<span class="text-secondaire text-muted-foreground">dans {q.recettes} {q.recettes > 1 ? 'recettes' : 'recette'}, par exemple « {q.donnees.texte} » ({q.recette_titre})</span></p>
          <div class="mt-4 flex flex-wrap items-end gap-2">
            {#if q.donnees.proposition}
              <Button onclick={() => repondre(q, { ingredient: q.donnees.proposition })}>C'est : {q.donnees.proposition_nom}</Button>
            {/if}
            <label class="flex flex-col gap-1 text-secondaire">Rattacher à
              <input list="tous-ingredients" bind:value={choix[q.id]} placeholder="Chercher un ingrédient"
                     class="{INPUT} w-64 max-w-full" />
            </label>
            <Button variant="outline" disabled={!parNom(choix[q.id] ?? '')} onclick={() => repondre(q, { ingredient: parNom(choix[q.id]).id })}>Rattacher</Button>
            <label class="flex flex-col gap-1 text-secondaire">ou créer dans
              <select bind:value={choix[`p${q.id}`]} class="{INPUT} w-56 max-w-full">
                <option value="">Choisir…</option>
                {#each parents as p}<option value={p.id}>{p.chemin.join(' › ')}</option>{/each}
              </select>
            </label>
            <Button variant="outline" disabled={!choix[`p${q.id}`]} onclick={() => repondre(q, { action: 'creer', parent: choix[`p${q.id}`], nom: q.donnees.nom })}>Créer</Button>
            <Button variant="ghost" onclick={() => repondre(q, { action: 'ignorer' })}>Laisser inconnu</Button>
          </div>
        {:else if q.type === 'origine'}
          <p><span class="carte-nom-petit">{q.recette_titre}</span>{' '}<span class="text-secondaire text-muted-foreground">({q.livre})</span></p>
          <p class="mt-2 text-secondaire text-muted-foreground">Origines trouvées dans Wikidata :</p>
          <div class="mt-3 flex flex-wrap items-center gap-2" class:opacity-60={ajout === q.id} aria-busy={ajout === q.id}>
            {#each q.donnees.candidats as c}
              {#if c.lieu}
                <Button variant="outline" class={LIEU} disabled={ajout === q.id} onclick={() => repondre(q, { lieu: c.lieu, preuve: `https://www.wikidata.org/wiki/${c.element}` })}>{c.chemin.join(' › ')}</Button>
              {:else}
                <Button variant="outline" class={LIEU} disabled={ajout === q.id} onclick={() => ajouter(q, c.libelle)}>{c.libelle} · <span class="text-app-texte">nouveau lieu</span></Button>
              {/if}
            {/each}
            <Button variant="link" disabled={ajout === q.id} onclick={() => repondre(q, {})}>Aucune</Button>
          </div>
          {#if refus[q.id]}<p class="mt-3 text-secondaire text-destructive" role="alert">{refus[q.id]}</p>{/if}
        {:else if q.type === 'evoque'}
          <p><span class="carte-nom-petit">{q.recette_titre}</span> évoque-t-il <span class="font-medium">{q.donnees.chemin.slice().reverse().join(', ')}</span> ?</p>
          <div class="mt-4 flex flex-wrap gap-2">
            <Button onclick={() => repondre(q, { action: 'oui' })}>Oui</Button>
            <Button variant="outline" onclick={() => repondre(q, { action: 'non' })}>Non</Button>
          </div>
        {/if}
      </li>
    {/each}
  </ul>
  {/if}
  <datalist id="tous-ingredients">
    {#each ingredients as i}<option value={i.chemin.join(' › ')}></option>{/each}
  </datalist>
{/if}
