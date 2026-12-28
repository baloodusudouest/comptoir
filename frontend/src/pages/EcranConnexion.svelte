<script>
  // « Connexion » (0.11.0) : l'écran commun des services (Services, signé : une fiche par service) et, SOUS les fiches,
  // ce qui est propre à Comptoir : les gestes des livres EPUB importés (fiche « Livres de cocktails », un fichier importé :
  // Importer, Exporter, Supprimer maintenu, corbeille), « Refaire toutes les images » du PC (0.17.0) et le réglage qui va avec un lien (`reglages` de la fiche :
  // la recherche d'origine dans Wikidata, avec son « Enregistrer »). Services ne sait pas les dessiner : ils vivent juste
  // en dessous. Avec trois services ou moins (pas de tuiles), toutes les fiches sont dépliées : tout est montré.
  import { onMount } from 'svelte'
  import Services from '$lib/services/Services.svelte'
  import ExtrasImages from '$lib/connexion/ExtrasImages.svelte'
  import ExtrasLivres from '$lib/connexion/ExtrasLivres.svelte'
  import ReglagesLien from '$lib/connexion/ReglagesLien.svelte'

  let { ondeconnecte = null, images = false } = $props()
  let racine = $state(null)
  let ouvert = $state('')            // id du service dont la fiche est ouverte ; « * » : pas de tuiles, tout est montré
  let services = $state([])
  let version = $state(0)            // monte après chaque geste sur les livres : les fiches se relisent (contenu, date)

  const est = { livres: (id) => id === 'livres', images: (id) => images && id === 'images' }
  const choisis = $derived(ouvert === '*' ? services : services.filter((s) => s.id === ouvert))
  const montrer = (quoi) => choisis.some((s) => est[quoi](s.id))
  const liens = $derived(choisis.filter((s) => s.reglages?.length))

  function suivre() {
    if (!racine) return
    const tuiles = racine.querySelectorAll('[id^="tuile-"]')
    if (!tuiles.length) { ouvert = services.length && services.length <= 3 ? '*' : ''; return }
    const t = racine.querySelector('[id^="tuile-"][aria-expanded="true"]')
    ouvert = t ? t.id.slice('tuile-'.length) : ''
  }
  async function lireServices() {
    try {
      const r = await fetch('/api/maison/services', { credentials: 'same-origin', headers: { Accept: 'application/json' } })
      if (r.status === 401) { ondeconnecte?.(); return }
      services = (await r.json()).services ?? []
      suivre()
    } catch { services = [] }
  }
  onMount(() => {
    lireServices()
    const observateur = new MutationObserver(suivre)
    observateur.observe(racine, { subtree: true, childList: true, attributes: true, attributeFilter: ['aria-expanded'] })
    suivre()
    return () => observateur.disconnect()
  })
</script>

<div bind:this={racine}>
  {#key version}<Services {ondeconnecte} />{/key}
  <div id="extras-connexion" class="min-w-0" aria-label="Ce qui est propre à ce lien">
    {#if montrer('images')}<ExtrasImages />{/if}
    {#if montrer('livres')}<ExtrasLivres onchange={() => version++} />{/if}
    {#each liens as s (s.id)}<ReglagesLien reglages={s.reglages} titre="Réglage : {s.nom}" />{/each}
  </div>
</div>
