<script>
  // Navigation commune aux applis (0.2.0, revue en 0.11.0 sur le socle 0.17) : rail à gauche sur PC (l'icône de l'appli,
  // son nom, la version en bas), barre d'icônes collée en bas sur iPhone (lib/components/Rail.svelte). Entrées, dans cet
  // ordre (format.md § 1) : « À traiter » en premier (avec son nombre), les écrans de travail (Au bar, Cocktails, Mon bar),
  // puis « Connexion » et « Réglages » en dernier. L'appli s'ouvre sur Au bar (ECRAN_PRINCIPAL, lib/config.js) quand
  // l'adresse est vide : « un cocktail ce soir » est le geste répété. Une adresse précise ouvre toujours l'écran demandé.
  // Adresses : #/au-bar · #/cocktails · #/cocktails/lieux · #/cocktails/conseils · #/cocktails/conseils/5 · #/cocktails/images · #/cocktail/12 ·
  // #/cocktail/12/preparer (plein écran, sans rail ; ?commande=3 : ouvert depuis une commande) · #/invites · #/mon-bar · #/a-traiter · #/a-traiter/recette · #/connexion · #/reglages
  import { onMount, tick } from 'svelte'
  import { fade } from 'svelte/transition'
  import Martini from '@lucide/svelte/icons/martini'
  import BookOpen from '@lucide/svelte/icons/book-open'
  import Wine from '@lucide/svelte/icons/wine'
  import PartyPopper from '@lucide/svelte/icons/party-popper'
  import Inbox from '@lucide/svelte/icons/inbox'
  import SlidersHorizontal from '@lucide/svelte/icons/sliders-horizontal'
  import Plug from '@lucide/svelte/icons/plug'
  import { api } from '$lib/api.js'
  import { NOM_APPLI, ICONE_APPLI, ECRAN_PRINCIPAL } from '$lib/config.js'
  import { etat, recharger } from '$lib/donnees.svelte.js'
  import { soiree, suivreSoiree, preparerSon } from '$lib/soiree.svelte.js'
  import { presence } from '$lib/visite.svelte.js'
  import Rail from '$lib/components/Rail.svelte'
  import Changelog from '$lib/components/Changelog.svelte'
  import Connexion from './pages/Connexion.svelte'
  import EcranConnexion from './pages/EcranConnexion.svelte'
  import AuBar from './pages/AuBar.svelte'
  import Cocktails from './pages/Cocktails.svelte'
  import Fiche from './pages/Fiche.svelte'
  import Preparer from './pages/Preparer.svelte'
  import Invites from './pages/Invites.svelte'
  import MonBar from './pages/MonBar.svelte'
  import ATraiter from './pages/ATraiter.svelte'
  import Reglages from './pages/Reglages.svelte'

  // Menu : À traiter, puis le travail de l'appli, puis Connexion et Réglages
  const onglets = [
    { page: 'a-traiter', nom: 'À traiter', icone: Inbox },
    { page: 'au-bar', nom: 'Au bar', icone: Martini },
    { page: 'invites', nom: 'Invités', icone: PartyPopper },      // 0.23.0 : ce que voient les invités, et le lien à partager
    { page: 'cocktails', nom: 'Cocktails', icone: BookOpen },
    { page: 'mon-bar', nom: 'Mon bar', icone: Wine },
    { page: 'connexion', nom: 'Connexion', icone: Plug },
    { page: 'reglages', nom: 'Réglages', icone: SlidersHorizontal },
  ]
  const connues = onglets.map((o) => o.page)

  let connecte = $state(null) // null : on ne sait pas encore
  let session = $state({ version: '', mistral: false, images: false, recherche_web: true })
  let route = $state(lireRoute())
  let compteur = $state(0)
  let changelog = $state(false)
  let retourFocus = $state(null)
  function ouvrirChangelog() { retourFocus = document.activeElement; changelog = true }

  function lireRoute() {
    const morceaux = location.hash.replace(/^#\/?/, '').split('?')[0].split('/').filter(Boolean)
    if (morceaux[0] === 'cocktail' && /^\d+$/.test(morceaux[1] || '')) {
      return { page: 'cocktails', fiche: Number(morceaux[1]), preparer: morceaux[2] === 'preparer',
               commande: Number(new URLSearchParams(location.hash.split('?')[1] || '').get('commande')) || null }
    }
    // Adresse vide : l'écran principal. Adresse inconnue : réécrite vers l'écran principal (l'adresse affichée dit vrai).
    const page = connues.includes(morceaux[0]) ? morceaux[0] : ECRAN_PRINCIPAL
    return { page, sous: morceaux[1] || '', detail: /^\d+$/.test(morceaux[2] || '') ? Number(morceaux[2]) : null }
  }
  function normaliser() {
    const h = location.hash.replace(/^#\/?/, '').split('?')[0].split('/').filter(Boolean)
    if (location.hash && h[0] !== 'cocktail' && !connues.includes(h[0])) history.replaceState(null, '', '#/' + ECRAN_PRINCIPAL)
  }
  normaliser()

  // Position dans la page, gardée par adresse : en revenant d'une fiche, la liste (ou les lieux) reprend où on était
  const positions = new Map()
  let adresse = location.hash
  async function changerDePage() {
    if (connecte) presence()
    positions.set(adresse, window.scrollY)
    normaliser()
    adresse = location.hash
    route = lireRoute()
    await tick()
    requestAnimationFrame(() => window.scrollTo(0, route.fiche ? 0 : positions.get(adresse) ?? 0))
    compter()
  }

  // Le nombre de la pastille de « À traiter » : celui que lit aussi l'Anneau (contrat 4)
  async function compter() {
    try { compteur = (await api.get('/api/maison/a-traiter')).total ?? 0 } catch { /* sans gravité */ }
  }
  async function verifier() {
    try {
      session = await api.get('/api/session')
      connecte = session.connecte
      if (connecte) { presence(); await recharger(); compter() }
    } catch {
      connecte = false
    }
  }

  async function deconnecter() {
    try { await api.post('/api/deconnexion') } catch { /* déjà déconnecté */ }
    connecte = false
  }

  const entrees = $derived(onglets.map((o) => {
    if (o.page === 'a-traiter' && compteur > 0) return { ...o, compteur }
    if (o.page === 'au-bar' && soiree.attente > 0) return { ...o, compteur: soiree.attente }      // 0.20.0 : commandes des invités
    return o
  }))
  $effect(() => { if (connecte) return suivreSoiree() })

  // Toute relecture des données (un geste dans un écran) remet le nombre à jour ; et une fois par minute (l'import et le
  // travail de nuit peuvent poser des questions sans qu'on touche à rien)
  $effect(() => { if (etat.maj && connecte) compter() })
  // 0.26.0 : une commande d'invité compte dans À traiter dès qu'elle arrive, et n'y compte plus dès qu'elle est prête
  const aPreparer = $derived(soiree.commandes.map((c) => c.id + c.etat).join())
  $effect(() => { aPreparer; if (connecte) compter() })
  onMount(() => {
    verifier()
    const minuteur = setInterval(() => { if (connecte) compter() }, 60000)
    return () => clearInterval(minuteur)
  })
</script>

<svelte:window onpointerdown={preparerSon} onhashchange={changerDePage} oncomptoir-deconnecte={() => (connecte = false)} />
<svelte:document onvisibilitychange={() => connecte && presence()} />

{#if connecte === false}
  <Connexion onconnecte={verifier} />
{:else if connecte && route.preparer}
  <!-- Mode Préparer : plein écran, sans navigation (rien entre le pouce et le bouton) -->
  <Preparer id={route.fiche} />
{:else if connecte}
  <!-- Fenêtre des nouveautés ouverte : tout le reste est inerte -->
  <div class="md:pl-52" inert={changelog}>
    <Rail nom={NOM_APPLI} icone={ICONE_APPLI} {entrees} liens={[]} page={route.page} version={session.version} onversion={ouvrirChangelog} />

    <main
      class="mx-auto max-w-6xl px-[max(1rem,env(safe-area-inset-left))] pt-[calc(1.25rem+env(safe-area-inset-top))] pb-[calc(6.5rem+env(safe-area-inset-bottom))] md:px-8 md:pt-8 md:pb-12"
    >
      {#key route.page + (route.fiche ?? '') + (route.sous ?? '') + (route.detail ?? '')}
        <div in:fade={{ duration: 140 }}>
          {#if route.fiche}
            <Fiche id={route.fiche} {session} commande={route.commande} />
          {:else if route.page === 'cocktails'}
            <Cocktails sous={route.sous} detail={route.detail} images={session.images} />
          {:else if route.page === 'invites'}
            <Invites />
          {:else if route.page === 'mon-bar'}
            <MonBar />
          {:else if route.page === 'a-traiter'}
            <ATraiter sous={route.sous} />
          {:else if route.page === 'connexion'}
            <EcranConnexion images={session.images} ondeconnecte={() => (connecte = false)} />
          {:else if route.page === 'reglages'}
            <Reglages {session} {deconnecter} onversion={ouvrirChangelog} />
          {:else}
            <AuBar />
          {/if}
        </div>
      {/key}
    </main>
  </div>
  <Changelog ouvert={changelog} retour={retourFocus} onferme={() => (changelog = false)} />
{/if}
