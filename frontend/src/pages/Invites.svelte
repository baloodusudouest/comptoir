<script>
  // « Invités » (0.23.0) : partager le lien de la soirée, et voir la carte exactement comme un invité.
  // L'aperçu est la vraie page des invités (/invites/apercu, ouverte par la session du bar) : elle marche soirée fermée, et
  // « J'accepte le prix » n'y envoie rien au bar. L'invité, lui, ne reçoit que sa page : ni ce menu, ni aucun autre écran.
  import { renderSVG } from 'uqr'
  import PartyPopper from '@lucide/svelte/icons/party-popper'
  import Share2 from '@lucide/svelte/icons/share-2'
  import Copy from '@lucide/svelte/icons/copy'
  import Smartphone from '@lucide/svelte/icons/smartphone'
  import Tablet from '@lucide/svelte/icons/tablet'
  import RotateCcw from '@lucide/svelte/icons/rotate-ccw'
  import { annonceDouze, soiree, ouvrirSoiree, nouvelleTablette, suivreSoiree } from '$lib/soiree.svelte.js'
  import { Button } from '$lib/components/ui/button/index.js'
  import Presents from '$lib/components/Presents.svelte'
  import BoutonMaintenu from '$lib/components/BoutonMaintenu.svelte'

  let erreur = $state('')
  let message = $state('')
  let occupe = $state(false)
  let ecran = $state(window.innerWidth < 900 ? 'telephone' : 'tablette')
  let largeur = $state(0)
  let tirage = $state(0)

  const ECRANS = { telephone: { l: 390, h: 760 }, tablette: { l: 1194, h: 834 } }
  const taille = $derived(ECRANS[ecran])
  const echelle = $derived(largeur ? Math.min(1, largeur / taille.l) : 0)
  const partage = typeof navigator.share === 'function'

  const base = $derived(soiree.adresse || location.origin)
  const amis = $derived(`${base}/invites/${soiree.jeton}`)
  const tablette = $derived(`${base}/invites/${soiree.tablette}`)
  // Une adresse Tailscale ou « localhost » ne s'ouvre pas sur le téléphone d'un ami
  const privee = $derived(/\.ts\.net(:|$)|\/\/(localhost|127\.|100\.)/.test(base))
  const heure = (t) => new Date(t * 1000).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })

  async function faire(geste) {
    occupe = true
    erreur = message = ''
    try { await geste() } catch (e) { erreur = e.message }
    occupe = false
  }
  const ouvrir = () => faire(async () => { await ouvrirSoiree(true); suivreSoiree() })
  const fermer = () => faire(() => ouvrirSoiree(false))

  async function partager(adresse) {
    message = erreur = ''
    try { await navigator.share({ title: 'La carte du bar', text: 'Choisis ton cocktail, on paie en gages :', url: adresse }) }
    catch (e) { if (e.name !== 'AbortError') copier(adresse) }
  }
  async function copier(adresse) {
    message = erreur = ''
    let fait = false
    try { await navigator.clipboard.writeText(adresse); fait = true } catch {
      // En http, le navigateur ferme le presse-papiers moderne : l'ancienne façon marche encore
      const zone = document.createElement('textarea')
      zone.value = adresse
      zone.style.cssText = 'position:fixed;opacity:0'
      document.body.append(zone)
      zone.select()
      try { fait = document.execCommand('copy') } catch { /* dit plus bas */ }
      zone.remove()
    }
    if (fait) message = 'Lien copié.'
    else erreur = 'Ce navigateur refuse la copie : appuie longtemps sur le lien.'
  }
</script>

{#snippet lien(titre, adresse, aide)}
  <div class="flex min-w-0 flex-col gap-3">
    <h3 class="font-medium">{titre}</h3>
    <!-- Le dessin vient de uqr, à partir d'une adresse faite ici : jamais d'un texte d'invité -->
    <div class="w-44 rounded-lg bg-white p-2" role="img" aria-label={`QR code : ${titre}`} data-adresse={adresse}>{@html renderSVG(adresse, { border: 1 })}</div>
    <div class="flex flex-wrap gap-2">
      {#if partage}<Button onclick={() => partager(adresse)}><Share2 class="size-4" aria-hidden="true" /> Partager</Button>{/if}
      <Button variant="outline" onclick={() => copier(adresse)}><Copy class="size-4" aria-hidden="true" /> Copier le lien</Button>
    </div>
    <p class="max-w-xs text-secondaire text-muted-foreground">{aide}</p>
    <a class="text-petit break-all text-muted-foreground underline underline-offset-4" href={adresse} target="_blank" rel="noreferrer">{adresse}</a>
  </div>
{/snippet}

<header class="mb-5">
  <h1 class="titre">Invités</h1>
  <p class="mt-2 max-w-prose text-muted-foreground">Le lien à partager, et la carte telle que tes amis la voient. Ils n'ont que cette page : aucun menu, aucun accès au reste.</p>
</header>

<div class="flex min-w-0 flex-col gap-4">
  <section class="flex min-w-0 flex-col gap-4 rounded-2xl border bg-card p-5" aria-label="Partager le lien">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div class="min-w-0">
        <h2 class="text-intertitre font-semibold">Partager le lien</h2>
        <p class="text-secondaire text-muted-foreground">{#if soiree.ouverte}Soirée ouverte, jusqu'à {heure(soiree.ferme_le)} au plus tard.{:else}Ouvre la soirée pour créer le lien. Il mourra quand elle fermera.{/if}</p>
        {#if !soiree.ouverte && annonceDouze()}<p class="text-secondaire">{annonceDouze()}</p>{/if}
      </div>
      {#if soiree.ouverte}
        <BoutonMaintenu nom="Fermer la soirée" forme="bouton" onconfirme={fermer} />
      {:else}
        <Button onclick={ouvrir} disabled={occupe || !soiree.lue}><PartyPopper class="size-4" aria-hidden="true" /> Ouvrir la soirée</Button>
      {/if}
    </div>
    {#if soiree.ouverte}
      <Presents />
      {#if privee}
        <p class="rounded-lg bg-relancer/15 px-3 py-2 text-secondaire text-relancer" role="status">Tes amis ne pourront sans doute pas ouvrir cette adresse. Écris celle du NAS sur le Wi-Fi dans <a class="underline underline-offset-4" href="#/reglages">Réglages</a>, « Carte des invités ».</p>
      {/if}
      <div class="flex flex-wrap gap-8">
        {@render lien('Téléphones des amis', amis, 'À ouvrir sur le Wi-Fi de la maison. Ce lien meurt quand la soirée ferme.')}
        {@render lien('Tablette du bar', tablette, 'À ouvrir une seule fois sur la tablette : ce lien resservira à chaque soirée.')}
      </div>
      <div><Button variant="outline" size="sm" onclick={() => faire(nouvelleTablette)} disabled={occupe}>Changer le lien de la tablette</Button></div>
    {/if}
    {#if message}<p class="text-secondaire" role="status">{message}</p>{/if}
    {#if erreur}<p class="text-secondaire text-destructive" role="alert">{erreur}</p>{/if}
  </section>

  <section class="flex min-w-0 flex-col gap-4 rounded-2xl border bg-card p-5" aria-label="Ce que voient les invités">
    <div class="flex flex-wrap items-center justify-between gap-3">
      <div class="min-w-0">
        <h2 class="text-intertitre font-semibold">Ce que voient les invités</h2>
        <p class="text-secondaire text-muted-foreground">Essaie tout : aucune commande ne part. Le prix est tiré au sort dès que tu choisis un cocktail.</p>
      </div>
      <div class="flex flex-wrap gap-2" role="group" aria-label="Appareil montré">
        <Button variant="outline" aria-pressed={ecran === 'telephone'} onclick={() => (ecran = 'telephone')}><Smartphone class="size-4" aria-hidden="true" /> Téléphone</Button>
        <Button variant="outline" aria-pressed={ecran === 'tablette'} onclick={() => (ecran = 'tablette')}><Tablet class="size-4" aria-hidden="true" /> Tablette</Button>
        <Button variant="outline" onclick={() => tirage++}><RotateCcw class="size-4" aria-hidden="true" /> Recommencer</Button>
      </div>
    </div>
    <div class="min-w-0" bind:clientWidth={largeur}>
      <div class="mx-auto overflow-hidden rounded-xl border" style:width={`${taille.l * echelle}px`} style:height={`${taille.h * echelle}px`}>
        {#if echelle}
          {#key tirage + ecran}
            <iframe title="Aperçu de la carte des invités" src="/invites/apercu" class="block origin-top-left border-0" style:width={`${taille.l}px`} style:height={`${taille.h}px`} style:transform={`scale(${echelle})`}></iframe>
          {/key}
        {/if}
      </div>
    </div>
  </section>
</div>
