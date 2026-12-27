<script>
  // L'image d'une recette : celle fabriquée par le PC d'abord (0.14.0), sinon la photo reprise du livre, sinon une vignette
  // unie à la couleur de l'appli avec l'initiale. Une image qui ne se charge pas laisse la place à la suivante.
  let { recette, taille = 'md', class: classe = '' } = $props()
  const tailles = { sm: 'size-12 text-intertitre rounded-lg', md: 'aspect-square w-full text-titre rounded-xl', lg: 'aspect-square w-full text-affiche rounded-2xl' }
  let ratees = $state([])
  let source = $derived([
    recette.illustration && `/api/illustrations/${recette.illustration}`,
    recette.photo && `/api/photos/${recette.id}`,
  ].find((s) => s && !ratees.includes(s)))
</script>

{#if source}
  <img src={source} alt="" loading="lazy" onerror={() => (ratees = [...ratees, source])}
       class={`${tailles[taille]} object-cover ${classe}`} />
{:else}
  <div aria-hidden="true" class={`${tailles[taille]} grid place-items-center bg-primary/15 font-light text-app-texte ${classe}`}>
    {recette.titre.replace(/^(le |la |les |l')/i, '').charAt(0).toUpperCase()}
  </div>
{/if}
