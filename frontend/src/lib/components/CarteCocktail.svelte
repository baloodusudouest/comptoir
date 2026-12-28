<script>
  // Un cocktail dans une liste : vignette, nom façon carte de bar, livre et page du livre papier,
  // et, s'il manque quelque chose, ce qui manque .
  // Sur la vignette, lisibles sur les photos à fond blanc : coche verte = faisable avec le bar ; cœur = favori, qui se
  // pose et s'enlève d'un clic sans ouvrir la fiche (0.13.0). Le cœur est à côté du lien, pas dedans : un bouton dans un
  // lien n'est pas permis, et le clic ouvrirait la fiche.
  import Heart from '@lucide/svelte/icons/heart'
  import Check from '@lucide/svelte/icons/check'
  import Vignette from './Vignette.svelte'
  import { Button } from '$lib/components/ui/button/index.js'
  import { etat, source, basculerFavori } from '$lib/donnees.svelte.js'

  let { recette, manque = null, lieux = null, choix = null } = $props()   // choix : { coche, basculer } pendant « Choisir » (0.17.0)
  let faisable = $derived(etat.faisables.has(recette.id))
  let envoi = false
  let erreur = $state('')

  async function favori() {
    if (envoi) return
    envoi = true
    erreur = ''
    try { await basculerFavori(recette.id) } catch (e) { erreur = `Favori non enregistré : ${e.message}` } finally { envoi = false }
  }
</script>

{#snippet contenu()}
    <div class="relative">
      <Vignette {recette} />
      {#if faisable}
        <span class="absolute top-2 right-2 grid size-7 place-items-center rounded-full bg-valide text-background shadow-md ring-2 ring-background/70"
              title="Tu as de quoi le faire"><Check class="size-4" strokeWidth={3} aria-hidden="true" /><span class="sr-only">Faisable avec ton bar</span></span>
      {/if}
    </div>
    <div class="min-w-0 px-0.5">
      <p class="carte-nom-petit text-foreground">{recette.titre}</p>
      <p class="mt-0.5 truncate text-petit text-muted-foreground">{source(recette)}</p>
      {#if manque?.length}
        <p class="mt-1 text-petit text-app-texte">Il manque {manque.map((m) => m.nom).join(' et ')}</p>
      {:else if lieux}
        <p class="mt-1 truncate text-petit text-muted-foreground">{lieux}</p>
      {/if}
    </div>
{/snippet}

{#if choix}
  <!-- Toute la carte se coche ; ni lien ni cœur pendant ce temps, pour ne rien ouvrir par erreur -->
  <label class={`relative -m-1.5 flex min-w-0 cursor-pointer flex-col gap-2.5 rounded-2xl p-1.5 ring-2 transition-colors has-focus-visible:outline-2 has-focus-visible:outline-ring ${choix.coche ? 'bg-secondary ring-primary' : 'ring-transparent hover:bg-secondary/60'}`}>
    <input type="checkbox" class="sr-only" checked={choix.coche} onchange={choix.basculer} aria-label={recette.titre} />
    {@render contenu()}
    <span class={`absolute top-3.5 left-3.5 grid size-7 place-items-center rounded-full border-2 shadow-md ${choix.coche ? 'border-primary bg-primary text-primary-foreground' : 'border-foreground/80 bg-background/70'}`} aria-hidden="true">
      {#if choix.coche}<Check class="size-4" strokeWidth={3} />{/if}
    </span>
  </label>
{:else}
<div class="relative -m-1.5 min-w-0">
  <a href={`#/cocktail/${recette.id}`} class="group flex min-w-0 flex-col gap-2.5 rounded-2xl p-1.5 transition-colors hover:bg-secondary/60">
    {@render contenu()}
  </a>
  <!-- Calque de la taille de la vignette (carrée) : le cœur se cale dans son coin, le reste du calque laisse passer le clic -->
  <div class="pointer-events-none absolute inset-x-1.5 top-1.5 aspect-square">
    <Button variant="ghost" size="icon" data-selection="propre" onclick={favori} aria-pressed={recette.favori}
            aria-label={`${recette.titre} : favori`} title={recette.favori ? 'Retirer des favoris' : 'Ajouter aux favoris'}
            class="group/coeur pointer-events-auto absolute right-0.5 bottom-0.5 rounded-full border-transparent bg-transparent hover:bg-transparent dark:hover:bg-transparent">
      <!-- Rond visible plus petit que la zone touchée (44 px sur écran tactile) -->
      <span class="grid size-8 place-items-center rounded-full bg-background/85 shadow-md ring-2 ring-background/70 transition-colors group-hover/coeur:bg-background">
        <Heart class={`size-4 ${recette.favori ? 'fill-app-texte text-app-texte' : 'text-foreground'}`} aria-hidden="true" />
      </span>
    </Button>
  </div>
  {#if erreur}<p class="px-2 pb-1.5 text-petit text-destructive" role="alert">{erreur}</p>{/if}
</div>
{/if}
