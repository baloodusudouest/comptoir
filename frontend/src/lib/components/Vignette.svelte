<script>
  // Photo de la recette (reprise du livre), ou vignette unie à la couleur de l'appli avec l'initiale.
  let { recette, taille = 'md', class: classe = '' } = $props()
  const tailles = { sm: 'size-12 text-intertitre rounded-lg', md: 'aspect-square w-full text-titre rounded-xl', lg: 'aspect-square w-full text-affiche rounded-2xl' }
  let rate = $state(false)
</script>

{#if recette.photo && !rate}
  <img src={`/api/photos/${recette.id}`} alt="" loading="lazy" onerror={() => (rate = true)}
       class={`${tailles[taille]} object-cover ${classe}`} />
{:else}
  <div aria-hidden="true" class={`${tailles[taille]} grid place-items-center bg-primary/15 font-light text-app-texte ${classe}`}>
    {recette.titre.replace(/^(le |la |les |l')/i, '').charAt(0).toUpperCase()}
  </div>
{/if}
