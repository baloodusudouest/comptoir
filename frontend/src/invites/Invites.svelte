<script>
  // La carte des invités (0.20.0) : une envie, huit cocktails faisables, un ticket, une commande au bar.
  // Adresse : /invites/<jeton> puis #fort (les cocktails d'une envie) et #fort/12 (le ticket) : le bouton retour du téléphone marche.
  // Tablette du bar : revient à l'accueil toute seule. Téléphone : suit sa commande.
  import { onMount, tick } from 'svelte'
  import { ALLURE, CAISSE } from './envies.js'

  const jeton = location.pathname.split('/')[2] || ''
  const VERS_ACCUEIL_MS = 90000, APRES_COMMANDE_MS = 9000
  const calme = matchMedia('(prefers-reduced-motion: reduce)')

  let ferme = $state(false)
  let coupe = $state(false)               // le serveur ne répond pas (Wi-Fi perdu)
  let etat = $state(null)
  let liste = $state(null)                // { envie, tour, cocktails, autres, pause }
  let route = $state({ envie: '', id: 0 })
  let tires = $state({})                  // cocktail → { prix, leurres, rang } : rang 0 premier tirage, 1 rejoué, 2 coupon détaché
  let ecran = $state('')                  // ce que montre la caisse pendant qu'elle s'emballe ; vide : elle a fini
  let tirage = numeroNeuf()               // la tablette sert tout le monde : un numéro par ami
  let prenom = $state(lirePrenom())
  let erreur = $state('')
  let envoi = $state(false)
  let commande = $state(null)             // { id, titre, etat, prix }
  let titre = $state(null)
  let moi = $state(null)                  // 0.28.0 : { code, prenom, photo } choisi parmi les présents ; false : pas dans la liste
  let histoire = $state('')               // l'anecdote écrite à la place du gage
  let sansPortrait = $state([])

  // Le téléphone se souvient de qui il est, pour cette soirée ; la tablette redemande à chaque ami
  const CLE_MOI = `moi-${jeton}`
  function retrouver() {
    if (moi || moi === false) { if (moi && !etat.presents.some((p) => p.code === moi.code)) moi = null; return }
    if (tablette || etat.apercu) return
    try { const c = sessionStorage.getItem(CLE_MOI) ?? localStorage.getItem(CLE_MOI); moi = c === '-' ? false : (etat.presents.find((p) => p.code === c) ?? null) } catch { /* navigation privée */ }
  }
  function etre(p) {
    moi = p || false
    if (!tablette && !etat.apercu) { try { localStorage.setItem(CLE_MOI, p ? p.code : '-') } catch { /* navigation privée */ } }
    window.scrollTo(0, 0)
  }
  function oublierMoi() { moi = null; try { localStorage.removeItem(CLE_MOI) } catch { /* rien */ } }

  function numeroNeuf() { return Array.from(crypto.getRandomValues(new Uint8Array(10)), (o) => o.toString(16).padStart(2, '0')).join('') }
  function oublierLesPrix() { tires = {}; tirage = numeroNeuf() }

  // La caisse : elle s'affole sur des prix au hasard, ralentit, puis imprime le ticket, qui se détache et vient en grand à sa place.
  // Un cocktail déjà tiré garde son prix, sans refaire la scène. Le deuxième prix va plus vite.
  let tour = 0
  let phase = $state('')                  // 'part' : l'ancien ticket s'en va ; 'sort' : le nouveau s'imprime ; 'arrache' : il se détache
  let machine = $state(null), copie = $state(null), papier = $state(null)
  const dodo = (ms) => new Promise((r) => setTimeout(r, ms))
  async function jouer(el, images, ms, easing = 'ease-out') {
    el?.animate(images, { duration: ms, easing, fill: 'forwards' })
    await dodo(ms)
  }
  async function encaisser(c, suivant = 0) {
    const mien = ++tour
    const vite = suivant > 0
    let depart = null
    erreur = ''
    if (papier && !calme.matches) {
      phase = 'part'
      await jouer(papier, [{ transform: 'none' }, { transform: 'translateY(-115%) rotate(7deg)' }], 260, 'ease-in')
      if (mien !== tour) return
    }
    phase = ''
    ecran = 'La caisse réfléchit…'
    try {
      if (!tires[c.id]) tires[c.id] = { rang: 0, ...(await appel('prix', { recette: c.id, envie: c.envie, tirage })) }
      const leurres = tires[c.id].leurres[suivant] ?? []
      for (let n = 0; n < (vite ? 10 : 17) && !calme.matches && leurres.length > 1; n++) {
        if (mien !== tour) return
        ecran = leurres[n % leurres.length]
        await dodo(55 + n * n * 0.8)
      }
      if (mien !== tour) return
      tires[c.id].rang = suivant
      if (!calme.matches) depart = await imprimer(mien, tires[c.id].prix[suivant], vite)
    } catch (e) { if (mien === tour) erreur = e.message }
    if (mien !== tour) return
    ecran = phase = ''
    await tick()
    if (depart && papier) {               // du ticket arraché à sa place, sans saut : même point (le milieu du bas), même taille au départ
      const f = papier.getBoundingClientRect()
      papier.animate([{ transform: `translate(${depart.x - f.left - f.width / 2}px, ${depart.y - f.bottom}px) ${depart.pose}` }, { transform: 'none' }],
        { duration: vite ? 380 : 560, easing: 'cubic-bezier(0.2, 0.9, 0.3, 1)' })
    }
    titre?.focus({ preventScroll: true })
  }
  // Rend d'où part le ticket arraché ; rien si l'invité est parti ailleurs entre-temps
  async function imprimer(mien, montre, vite) {
    ecran = montre
    phase = 'sort'
    await tick()
    window.scrollTo(0, 0)
    if (!copie || !machine) return null
    const fente = copie.parentElement.getBoundingClientRect()
    const haut = copie.offsetHeight
    const taille = Math.min(1, (fente.bottom - 20) / haut, (machine.offsetWidth * 0.86) / copie.offsetWidth)
    const tenu = `translateY(${9 * taille}px) scale(${taille})`                  // les dents restent dans la fente
    await jouer(copie, [{ transform: `translateY(${haut * taille}px) scale(${taille})` }, { transform: tenu }], vite ? 600 : 1300, `steps(${vite ? 8 : 16})`)
    if (mien !== tour) return null
    await dodo(vite ? 80 : 260)
    if (mien !== tour) return null
    phase = 'arrache'
    const pose = `rotate(-4deg) scale(${taille})`
    await jouer(copie, [{ transform: tenu }, { transform: `translateY(${11 * taille}px) rotate(2deg) scale(${taille})`, offset: 0.35 }, { transform: `translateY(-10px) ${pose}` }], vite ? 240 : 360)
    return { x: fente.left + fente.width / 2, y: fente.bottom - 10, pose }
  }

  function lirePrenom() { try { return localStorage.getItem('prenom') ?? '' } catch { return '' } }

  async function appel(chemin, corps) {
    let r
    try {
      const deja = chemin === 'etat' && window.premierEtat
      if (deja) window.premierEtat = null
      r = await (deja || fetch(`/invites/${encodeURIComponent(jeton)}/${chemin}`, corps && { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(corps) }))
      coupe = false
    } catch {
      coupe = true
      throw new Error('Le bar ne répond pas. Vérifie que tu es sur le Wi-Fi de la maison.')
    }
    const d = await r.json().catch(() => null)
    if (r.status === 404 && d?.detail === 'Le bar est fermé.') ferme = true
    if (!r.ok) throw new Error(d?.detail || 'Le bar a un trou de mémoire. Réessaie.')
    return d
  }

  async function entrer() {
    try {
      etat = await appel('etat')
      try { sessionStorage.setItem(CLE_ETAT, JSON.stringify({ ...etat, commande: null })) } catch { /* navigation privée */ }
      retrouver()
      ferme = false
      if (!commande && etat.commande) commande = etat.commande
      preparer()
    } catch { /* fermé ou coupé : l'écran le dit */ }
  }

  // 0.33.0 : page rechargée, le dernier écran connu revient tout de suite ; la vraie réponse le remplace dès qu'elle arrive
  const CLE_ETAT = `etat-${jeton}`
  function reprendreEtat() {
    try { const e = JSON.parse(sessionStorage.getItem(CLE_ETAT)); if (Array.isArray(e?.envies) && Array.isArray(e.presents)) { etat = e; retrouver() } } catch { /* rien de gardé */ }
  }

  // 0.33.0 : les cocktails de chaque envie sont lus d'avance, l'un après l'autre, pendant que l'invité choisit
  const FRAIS_MS = 120000
  const gardees = new Map()               // « fort/0 » → { le, liste } ; la liste est une promesse : un clic trop rapide prend la demande déjà partie
  function demander(envie, tour) {
    const cle = `${envie}/${tour}`
    const deja = gardees.get(cle)
    if (deja && Date.now() - deja.le < FRAIS_MS) return deja
    const neuve = { le: Date.now(), prete: null, liste: null }
    neuve.liste = appel(`cocktails?envie=${envie}&tour=${tour}`).then((d) => (neuve.prete = { envie, tour, ...d }))
    neuve.liste.catch(() => { if (gardees.get(cle) === neuve) gardees.delete(cle) })
    gardees.set(cle, neuve)
    return neuve
  }
  let enAvance = false
  async function preparer() {
    if (enAvance) return
    enAvance = true
    try { for (const e of etat.envies) await demander(e.id, 0).liste } catch { /* le clic redemandera */ }
    enAvance = false
  }

  function lireAdresse() {
    const [envie, id] = location.hash.slice(1).split('/')
    return ALLURE[envie] ? { envie, id: /^\d+$/.test(id ?? '') ? Number(id) : 0 } : { envie: '', id: 0 }
  }
  let pas = 0
  async function suivreAdresse(ouverture) {      // `true` à l'ouverture : l'état du bar vient d'être demandé ; sinon, l'événement du navigateur
    const mien = ++pas
    route = lireAdresse()
    erreur = ''
    if (route.envie && liste?.envie !== route.envie) await lire(route.envie, 0)
    if (mien !== pas) return              // un autre clic est passé devant pendant la lecture
    if (route.id && !liste?.cocktails.some((k) => k.id === route.id)) location.replace('#' + route.envie)   // un ticket gardé en favori
    tour++
    ecran = phase = ''
    if (!route.envie) { liste = null; if (tablette || etat?.apercu) oublierLesPrix(); if (ouverture !== true) entrer() }
    await tick()
    window.scrollTo(0, 0)
    titre?.focus({ preventScroll: true })
    if (k && !tires[k.id]) encaisser(k)
  }
  async function lire(envie, tour) {
    const voulue = demander(envie, tour)
    liste = voulue.prete                  // déjà lue : aucun écran d'attente
    try {
      const lue = await voulue.liste
      if (route.envie !== envie) return   // reparti ailleurs entre-temps
      liste = lue
      if (lue.autres) demander(envie, tour + 1)
    } catch (e) { erreur = e.message; liste = { envie, tour, cocktails: [], autres: false } }
  }
  const accueil = () => { if (!tablette) window.scrollTo(0, 0); if (location.hash) location.hash = '' ; else suivreAdresse() }

  async function accepter() {
    envoi = true
    erreur = ''
    try {
      const { id } = await appel('commandes', { recette: k.id, envie: k.envie, rang: tires[k.id].rang, tirage, prenom, present: moi ? moi.code : null, anecdote: aEcrire ? histoire : null })
      if (!tablette && !etat.apercu) { try { localStorage.setItem('prenom', prenom) } catch { /* navigation privée */ } }
      commande = { id, titre: k.nom, prix, etat: 'attente' }
      gardees.clear()                     // la troisième commande change la carte : verre d'eau conseillé
      histoire = ''
      if (tablette) prenom = ''
      history.replaceState(null, '', '#')
      route = { envie: '', id: 0 }
      window.scrollTo(0, 0)
      if (tablette) setTimeout(() => { if (commande?.id === id) terminer() }, APRES_COMMANDE_MS)
    } catch (e) { erreur = e.message; gardees.clear() }
    envoi = false
  }
  function terminer() { if (tablette) moi = null; commande = null; liste = null; oublierLesPrix(); entrer() }

  async function suivreCommande() {
    if (!commande?.id || tablette || !['attente', 'preparation'].includes(commande.etat) || document.visibilityState !== 'visible') return
    try { commande = await appel(`commandes/${commande.id}`) } catch { /* au prochain tour */ }
  }

  const aEcrire = $derived(!!k && !!tires[k.id]?.ecrire && tires[k.id].rang === 1)
  const adresseLogo = $derived(`/invites/${encodeURIComponent(jeton)}/logo?v=${etat?.logo}`)
  const tablette = $derived(!!etat?.tablette)
  const envie = $derived(etat?.envies.find((e) => e.id === route.envie))
  const k = $derived(route.id ? liste?.cocktails.find((x) => x.id === route.id) : null)
  const prix = $derived(k && tires[k.id] ? tires[k.id].prix[tires[k.id].rang] : '')
  const allure = $derived(ALLURE[(k ?? {}).envie ?? route.envie] ?? ALLURE.hasard)
  const SUITE = {
    attente: ['Le bar est prévenu', 'Installe-toi. Le prix se règle avant la première gorgée.'],
    preparation: ['Ça secoue au bar', 'Ton verre est en préparation. Révise ton paiement.'],
    servie: ['Ton verre est prêt', 'Viens le chercher au bar. Le prix se règle maintenant.'],
    annulee: ['Petit drame au bar', "Le bar ne peut pas servir celui-là. Tu ne dois rien, garde ta dignité."],
  }

  onMount(() => {
    reprendreEtat()
    const lu = entrer()
    if (etat) suivreAdresse(true)
    else lu.then(() => suivreAdresse(true))
    const suivi = setInterval(suivreCommande, 4000)
    const reveil = setInterval(() => { if (ferme || coupe || !etat) entrer() }, 15000)
    let repos
    const bouge = () => { clearTimeout(repos); repos = setTimeout(() => { if (tablette && !commande) { prenom = histoire = ''; moi = null; accueil() } }, VERS_ACCUEIL_MS) }
    for (const e of ['pointerdown', 'keydown', 'scroll']) window.addEventListener(e, bouge, { passive: true })
    bouge()
    return () => { clearInterval(suivi); clearInterval(reveil); clearTimeout(repos) }
  })
</script>

<svelte:window onhashchange={suivreAdresse} />

{#snippet dessin(id, taille, trait = 3.6)}
  <svg width={taille} height={taille} viewBox="0 0 64 64" fill="none" stroke="currentColor" stroke-width={trait} stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d={ALLURE[id].d}></path></svg>
{/snippet}

{#snippet caisse(taille, trait = 4)}
  <svg class="caisse-dessin" width={taille} height={taille} viewBox="0 0 64 64" fill="none" stroke="currentColor" stroke-width={trait} stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d={CAISSE}></path></svg>
{/snippet}

{#snippet coeur(taille)}
  <svg width={taille} height={taille} viewBox="0 0 64 64" fill="currentColor" aria-hidden="true"><path d="M32 56C10 40 6 30 6 21 6 13 12 8 19 8c6 0 10 3 13 8 3-5 7-8 13-8 7 0 13 5 13 13 0 9-4 19-26 35z"></path></svg>
{/snippet}

{#snippet tableau(c)}
  {#if c.image}
    <img src={`/invites/${encodeURIComponent(jeton)}/image/${c.image}`} alt="" loading="lazy" />
  {:else}
    <span class="sans-image" style:background={ALLURE[c.envie].fond} style:color={ALLURE[c.envie].encre}>{@render dessin(c.envie, '42%', 2.6)}</span>
  {/if}
{/snippet}

{#snippet visage(p)}
  {#if p.photo && !sansPortrait.includes(p.code)}
    <img src={`/invites/${encodeURIComponent(jeton)}/present/${p.code}`} alt="" onerror={() => (sansPortrait = [...sansPortrait, p.code])} />
  {:else}<span class="initiale" aria-hidden="true">{p.prenom.charAt(0).toUpperCase()}</span>{/if}
{/snippet}

{#snippet ticket(c)}
  <section class="ticket" class:avec-coupon={tires[c.id].rang === 1} class:a-ecrire={aEcrire} aria-label={phase ? null : 'Ticket'}>
    {#if etat.logo}<img class="logo-ticket" src={adresseLogo} alt={etat.nom_bar} />{/if}
    <p class="centre">{#if !etat.logo}<strong>{etat.nom_bar}</strong><br />{/if}Envie du soir : {c.envie_nom}</p>
    <hr />
    {#if phase}<p class="nom-ticket">1 {c.nom}</p>{:else}<h1 class="nom-ticket" tabindex="-1" bind:this={titre}>1 {c.nom}</h1>{/if}
    {#if c.destination}
      <!-- Voyager sans bouger : la carte d'embarquement -->
      <dl class="vol" aria-label="Carte d'embarquement">
        <div><dt>Départ</dt><dd>Canapé</dd></div>
        {@render dessin('loin', '34', 4)}
        <div><dt>Destination</dt><dd>{c.destination.nom}</dd></div>
      </dl>
      <p class="pourquoi">{c.destination.ne ? "C'est là qu'il a été créé." : "C'est là que son nom t'emmène."}</p>
    {/if}
    {#if c.coeur}<p class="avec-caisse">{@render coeur(18)}Coup de cœur du bar</p>
    {:else if c.etoiles}<p>{c.etoiles} étoiles dans le livre</p>{/if}
    {#if c.alcool != null}<p>Environ {c.alcool} % d'alcool, avant la glace</p>{/if}
    {#if c.avec_alcool}<p><strong>Attention, avec alcool</strong></p>{/if}
    {#if !c.destination}<!-- la carte d'embarquement prend leur place : le ticket tient sur la tablette -->
      <p>{c.supplement}</p>
      <p class="deux tva"><span>TVA, Taxe Vaisselle Ajoutée</span><span>1 merci</span></p>
    {/if}
    <hr />
    <p class="deux"><span class="avec-caisse">{@render caisse(28)}Total à payer</span><span>0,00 €</span></p>
    <p class="doit">À la place des euros, tu dois&nbsp;:</p>
    <p class="total" aria-live="polite">{prix}</p>
    <hr />
    <p class="centre">Allergie ou doute ? Demande avant.</p>
  </section>
  {#if tires[c.id].rang === 1}
    <section class="coupon" aria-label={phase ? null : 'Coupon à détacher'}>
      <p><strong>Toujours pas ?</strong> Détache ce coupon : tu ne dois plus rien d'autre qu'1 carte postale au bar.</p>
    </section>
  {/if}
{/snippet}

{#if ferme || (!etat && coupe)}
  <main class="seul">
    <h1>{ferme ? 'Le bar est fermé' : 'Le bar ne répond pas'}</h1>
    <p>{ferme ? "Reviens quand la soirée commence, ou demande le nouveau QR code aux hôtes." : 'Vérifie que tu es sur le Wi-Fi de la maison. La page réessaie toute seule.'}</p>
  </main>
{:else if !etat}
  <main class="seul" aria-busy="true"><p>On rince les verres…</p></main>
{:else if commande}
  <main class="seul fin" style:background={commande.etat === 'annulee' ? '#6b3f8f' : '#3c7a4a'} aria-live="polite">
    <h1>{SUITE[commande.etat][0]}</h1>
    <p class="gros">{commande.titre}</p>
    <p>{SUITE[commande.etat][1]}</p>
    {#if etat.apercu}<p><strong>Aperçu : aucune commande n'est partie.</strong></p>{/if}
    {#if commande.etat !== 'annulee'}<p class="du">{@render caisse(44)}À payer : <strong>{commande.prix}</strong></p>{/if}
    {#if tablette || etat.apercu || !['attente', 'preparation'].includes(commande.etat)}
      <button class="plein" onclick={terminer}>{tablette ? 'Au suivant' : 'Revoir la carte'}</button>
    {/if}
  </main>
{:else if etat.presents.length && moi === null}
  <main class="qui">
    <h1>Qui es-tu ?</h1>
    <p>Touche ta photo, le bar saura pour qui il prépare.</p>
    <ul>
      {#each etat.presents as p (p.code)}
        <li><button type="button" onclick={() => etre(p)}>{@render visage(p)}<span>{p.prenom}</span></button></li>
      {/each}
    </ul>
    <button class="bord" type="button" onclick={() => etre(null)}>Je ne suis pas là-dessus</button>
  </main>
{:else if !route.envie}
  <main class="accueil">
    <header>
      {#if etat.logo}<img class="enseigne" src={adresseLogo} alt={etat.nom_bar} />{/if}
      <h1 tabindex="-1" bind:this={titre}>Ce soir, j'ai envie de…</h1>
      {#if moi}
        <p class="salut">Salut {moi.prenom} ! <button type="button" onclick={oublierMoi}>Ce n'est pas moi</button></p>
      {:else}<p>Touche une envie, le bar propose ce qu'il sait faire ce soir.</p>{/if}
    </header>
    <p class="monnaie">{@render caisse(40)}<span><strong>Ici, zéro euro : on paie en gages.</strong> Chanter une chanson avec ta pire voix, déboutonner un bouton… Choisis ton cocktail, la caisse tire ton prix.</span></p>
    {#if etat.envies.length}
      <div class="envies" class:peu={etat.envies.length < 7}>
        {#each etat.envies as e (e.id)}
          <a href={'#' + e.id} style:background={ALLURE[e.id].fond} style:color={ALLURE[e.id].encre}>
            {@render dessin(e.id, '100%')}
            <span>{e.nom}</span>
          </a>
        {/each}
      </div>
    {:else}
      <p class="vide">Le bar est à sec. Propose d'aller faire les courses.</p>
    {/if}
  </main>
{:else if !k}
  <main class="carte">
    <header style:background={allure.fond} style:color={allure.encre}>
      {@render dessin(route.envie, '96')}
      <h1 tabindex="-1" bind:this={titre}>{envie?.nom ?? ''}</h1>
      <p class="reponse">{liste?.pause ? "Pause conseillée : un grand verre d'eau d'abord, ce n'est pas négociable." : envie?.reponse ?? ''}</p>
      <p class="allergie">Seulement ce que le bar peut faire maintenant. Allergie ou doute : demande avant de goûter.</p>
      <div class="gestes">
        {#if liste?.autres}<button class="plein" onclick={() => lire(route.envie, liste.tour + 1)}>Autres idées</button>{/if}
        <button class="bord" onclick={accueil}>Changer d'envie</button>
      </div>
    </header>
    {#if !liste}
      <p class="vide" role="status">Le bar réfléchit…</p>
    {:else if !liste.cocktails.length}
      <p class="vide" role="alert">{erreur || "Plus rien pour cette envie. Essaie-en une autre."}</p>
    {:else}
      <ul class="cocktails" aria-label="Cocktails">
        {#each liste.cocktails as c (c.id)}
          <li>
            <a href={`#${route.envie}/${c.id}`}>
              <span class="image">{@render tableau(c)}{#if c.coeur}<span class="coeur" title="Coup de cœur">{@render coeur(24)}<span class="lu">Coup de cœur</span></span>{/if}</span>
              <span class="legende">
                <span class="nom">{c.nom}</span>
                {#if c.destination}<span class="note">Destination : {c.destination.nom}</span>{/if}
                {#if c.envie === 'moment' && c.coeur}<span class="note">Coup de cœur du bar</span>
                {:else if c.etoiles}<span class="note">{c.etoiles} étoiles dans le livre</span>{/if}
                {#if c.alcool != null}<span class="note">Environ {c.alcool} % d'alcool, avant la glace</span>{/if}
                {#if c.avec_alcool}<span class="note">Attention, avec alcool</span>{/if}
              </span>
              {#if c.ailleurs}
                <span class="ailleurs" style:background={ALLURE[c.envie].fond} style:color={ALLURE[c.envie].encre}>{@render dessin(c.envie, '26', 4.5)}{c.envie_nom}</span>
              {/if}
            </a>
          </li>
        {/each}
      </ul>
    {/if}
  </main>
{:else}
  <main class="caisse" class:arrache={phase === 'arrache'} style:background={allure.fond} style:color={allure.encre}>
    <div class="grande">{@render tableau(k)}</div>
    {#if ecran || !tires[k.id]}
      <div class="tirage">
        <h1 tabindex="-1" bind:this={titre}>{k.nom}</h1>
        {#if ecran}
          <div class="machine" bind:this={machine}>
            <div class="fente"></div>
            {#if phase}<div class="sortie" aria-hidden="true"><div class="papier" bind:this={copie}>{@render ticket(k)}</div></div>{/if}
            <p class="cadran" aria-hidden="true">{ecran}</p>
            <div class="touches" aria-hidden="true">{#each { length: 12 } as _}<i></i>{/each}</div>
          </div>
          <p role="status">{phase ? 'Ton ticket sort…' : 'La caisse tire ton prix…'}</p>
        {:else}
          <p class="erreur" role="alert">{erreur || 'La caisse est coincée.'}</p>
          <button class="plein" type="button" onclick={() => encaisser(k)}>Réessayer</button>
        {/if}
        <button class="bord" type="button" onclick={() => (location.hash = route.envie)}>Voir un autre cocktail</button>
      </div>
    {:else}
    <form inert={phase === 'part'} onsubmit={(e) => { e.preventDefault(); accepter() }}>
      <div class="papier" bind:this={papier}>{@render ticket(k)}</div>
      {#if aEcrire}
        <label><span>Écris-la ici <small>(elle peut finir dans La Récidive, notre journal)</small></span><textarea bind:value={histoire} maxlength="160" rows="3" placeholder="Raconte, en 160 signes."></textarea></label>
      {/if}
      {#if !moi}<label><span>Ton prénom (si tu l'assumes)</span><input bind:value={prenom} maxlength="30" autocomplete="off" /></label>{/if}
      {#if erreur}<p class="erreur" role="alert">{erreur}</p>{/if}
      <button class="plein" type="submit" disabled={envoi || (aEcrire && histoire.trim().length < 5)}>{envoi ? 'On prévient le bar…' : aEcrire ? 'Avouer et commander' : "J'accepte le prix"}</button>
      <div class="gestes">
        {#if tires[k.id].rang === 0 && tires[k.id].prix[1] !== tires[k.id].prix[0]}<button class="bord" type="button" onclick={() => encaisser(k, 1)}>{tires[k.id].ecrire ? 'Refuser, plutôt avouer' : 'Refuser, un autre gage'}</button>
        {:else if tires[k.id].rang !== 2}<button class="bord" type="button" onclick={() => { tires[k.id].rang = 2; histoire = ''; titre?.focus({ preventScroll: true }) }}>Détacher le coupon</button>{/if}
        <button class="bord" type="button" onclick={() => (location.hash = route.envie)}>Un autre cocktail</button>
      </div>
    </form>
    {/if}
  </main>
{/if}

<style>
  main { min-height: 100dvh; }
  h1:focus { outline: none; box-shadow: none; }
  svg { display: block; }
  .seul { display: flex; flex-direction: column; justify-content: center; align-items: center; gap: 1rem; padding: max(2rem, env(safe-area-inset-top)) 1.5rem; text-align: center; font-size: 1.25rem; color: #fff; }
  .seul h1 { font-size: clamp(4rem, 14vw, 8rem); }
  .seul p { max-width: 34ch; }
  .gros { font-family: var(--affiche); font-size: clamp(2rem, 7vw, 3.25rem); line-height: 1; }
  .du { font-size: 1.35rem; }
  .du :global(svg) { margin: 0 auto 0.25rem; }
  .vide { padding: 3rem 1.5rem; font-size: 1.25rem; }

  .plein, .bord { min-height: 3.25rem; padding: 0.5rem 1.25rem; font-weight: 700; font-size: 1.0625rem; border-radius: 0; }
  .plein { background: #161616; color: #fff; }
  .bord { background: transparent; border: 3px solid currentColor; }
  .gestes { display: grid; gap: 0.625rem; }

  /* --- envies */
  .accueil { display: flex; flex-direction: column; padding-bottom: env(safe-area-inset-bottom); }
  .accueil header { overflow: hidden; padding: calc(1.25rem + env(safe-area-inset-top)) 1.25rem 1.125rem; }
  .accueil h1 { font-size: clamp(3.25rem, 15vw, 5.25rem); }
  .accueil header p { margin-top: 0.5rem; }
  /* Le logo est dessiné pour un fond clair : une enseigne jaune à l'accueil, le papier du ticket à la caisse */
  .enseigne { float: right; width: 5.25rem; height: 6.75rem; object-fit: contain; padding: 0.5rem; margin: 0 0 0.25rem 0.75rem; background: #f2b632; }
  .logo-ticket { display: block; max-width: 70%; height: 8.5rem; object-fit: contain; margin: 0 auto; }
  .monnaie { display: flex; align-items: center; gap: 0.875rem; padding: 0.75rem 1.25rem; background: var(--creme); color: var(--encre); line-height: 1.3; margin-bottom: 6px; }
  .monnaie strong { display: block; }
  .caisse-dessin { flex: none; }
  .envies { flex: 1; display: grid; grid-template-columns: 1fr 1fr; grid-auto-rows: minmax(10.5rem, 1fr); gap: 6px; }
  .envies a { display: flex; flex-direction: column; justify-content: space-between; gap: 0.75rem; padding: 1.125rem 1rem 1rem; text-decoration: none; font-family: var(--affiche); font-size: clamp(1.75rem, 8vw, 2.75rem); line-height: 0.98; }
  .envies a :global(svg) { width: clamp(4.25rem, 20vw, 8.5rem); height: auto; }
  .envies a:active { filter: brightness(1.12); }

  /* --- cocktails */
  .carte header { padding: calc(1rem + env(safe-area-inset-top)) 1.25rem 1.25rem; display: grid; gap: 0.625rem; }
  .carte header :global(svg) { width: 3.75rem; height: 3.75rem; }
  .carte h1 { font-size: 3rem; }
  .reponse { font-weight: 700; font-size: 1.125rem; }
  .carte .gestes { grid-auto-flow: column; grid-auto-columns: 1fr; margin-top: 0.25rem; }
  .cocktails { list-style: none; margin: 0; padding: 6px 0 calc(6px + env(safe-area-inset-bottom)); display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px; }
  .cocktails li { display: grid; }
  .cocktails a { position: relative; display: flex; flex-direction: column; background: var(--creme); color: #2b1712; text-decoration: none; }
  .image { display: block; position: relative; aspect-ratio: 1; overflow: hidden; }
  .image img, .grande img { display: block; width: 100%; height: 100%; object-fit: cover; object-position: 50% 42%; }
  .coeur { position: absolute; right: 0; bottom: 0; padding: 0.5rem; background: var(--rouge); color: #fff; }
  .lu { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
  .sans-image { display: grid; place-items: center; width: 100%; height: 100%; }
  .legende { display: grid; gap: 0.25rem; padding: 0.625rem 0.75rem 0.875rem; }
  .nom { font-family: var(--affiche); font-size: 1.75rem; line-height: 1; overflow-wrap: anywhere; }
  .avec-caisse { display: flex; align-items: center; gap: 0.5rem; }
  .note { font-size: 0.8125rem; line-height: 1.25; font-weight: 600; }
  .ailleurs { position: absolute; left: 0; top: 0; max-width: 100%; display: flex; align-items: center; gap: 0.5rem; padding: 0.375rem 0.625rem 0.375rem 0.5rem; font-size: 0.8125rem; font-weight: 700; line-height: 1.1; }
  .ailleurs :global(svg) { flex: none; }

  /* --- ticket */
  .grande { height: 34dvh; overflow: hidden; }
  .caisse { overflow-x: clip; }
  .caisse form { display: grid; gap: 0.875rem; padding: 1.25rem 1.25rem calc(1.5rem + env(safe-area-inset-bottom)); }
  .ticket { background: #fff; color: #161616; font-family: 'Courier Prime', 'Courier New', monospace; font-size: 1.0625rem; line-height: 1.35; padding: 1.25rem 1.25rem 2rem; display: grid; gap: 0.5rem;
    --dent: 14px; mask: conic-gradient(from -45deg at bottom, #0000, #000 1deg 89deg, #0000 90deg) bottom / var(--dent) calc(var(--dent) / 2) repeat-x, linear-gradient(#000 0 0) top / 100% calc(100% - var(--dent) / 2 + 0.5px) no-repeat; }
  .papier { position: relative; margin-top: -4rem; transform-origin: 50% 100%; }
  .nom-ticket { font-family: inherit; font-weight: 700; font-size: 1.5rem; line-height: 1.15; }
  .ticket hr { width: 100%; border: 0; border-top: 2px dashed #161616; margin: 0.375rem 0; }
  .centre { text-align: center; }

  /* la caisse qui s'emballe, puis le ticket qui en sort */
  .tirage { display: grid; align-content: center; justify-items: center; gap: 1.25rem; padding: 2rem 1.25rem calc(2rem + env(safe-area-inset-bottom)); text-align: center; }
  .tirage h1 { font-size: 3rem; }
  .machine { position: relative; width: min(100%, 24rem); padding: 1.125rem; background: var(--rouge); color: #fff; }
  .cadran { display: grid; place-items: center; height: 6.5rem; padding: 0 0.875rem; overflow: hidden; background: #161616; color: #9be89b; font-family: 'Courier Prime', 'Courier New', monospace; font-weight: 700; font-size: 1.25rem; line-height: 1.2; }
  .touches { display: grid; grid-template-columns: repeat(6, 1fr); gap: 0.5rem; margin-top: 1rem; }
  .touches i { height: 1.75rem; background: var(--creme); }
  .fente { height: 0.625rem; margin-bottom: 1rem; background: #161616; }
  /* Le papier monte de la fente (coupé à son bord), à la largeur qu'il aura ensuite ; sa taille est calculée dans imprimer() */
  .sortie { position: absolute; z-index: 1; left: 0; right: 0; top: 1.5rem; height: 0; text-align: left; clip-path: inset(-100vh -100vw 0 -100vw); }
  .sortie .papier { position: absolute; bottom: 0; left: 50%; width: calc(100vw - 2.5rem); margin: 0 0 0 calc(1.25rem - 50vw); }
  .arrache .sortie { clip-path: none; }
  .arrache .tirage > :not(.machine) { opacity: 0; transition: opacity 0.2s; }
  .arrache .machine { background: transparent; transition: background-color 0.2s; }
  .arrache .machine > :not(.sortie) { opacity: 0; transition: opacity 0.2s; }
  form > :not(.papier) { animation: venir 0.35s both; }
  @keyframes venir { from { opacity: 0; } }
  .ticket.avec-coupon { mask: none; padding-bottom: 1rem; }
  .coupon { background: #fff; color: #161616; border-top: 3px dashed #161616; padding: 0.75rem 1.25rem; font-family: 'Courier Prime', 'Courier New', monospace; line-height: 1.25; }
  .vol { display: flex; align-items: center; justify-content: space-between; gap: 0.75rem; margin: 0; padding: 0.5rem 0.75rem; border: 2px solid #161616; }
  .vol :global(svg) { flex: none; }
  .vol div { min-width: 0; }
  .vol div:last-child { text-align: right; }
  .vol dt { font-size: 0.875rem; }
  .vol dd { margin: 0; font-weight: 700; line-height: 1.15; overflow-wrap: anywhere; }
  .deux { display: flex; justify-content: space-between; gap: 0.75rem; }
  .deux span:last-child { flex: none; }
  .ticket .total { font-family: var(--affiche); font-size: 2.5rem; line-height: 1; text-wrap: balance; }
  label { display: grid; gap: 0.25rem; font-weight: 700; }
  textarea { padding: 0.625rem 1rem; border: 0; border-radius: 0; background: #fff; color: #161616; font: inherit; font-weight: 400; font-size: 1.0625rem; line-height: 1.3; min-width: 0; resize: none; }
  label small { font-weight: 400; font-size: 0.875rem; }

  /* --- qui es-tu */
  .qui { padding: calc(1.75rem + env(safe-area-inset-top)) 1.25rem calc(2rem + env(safe-area-inset-bottom)); display: grid; align-content: center; justify-items: center; gap: 1rem; text-align: center; background: #6b3f8f; color: #fff; }
  .qui h1 { font-size: clamp(3.5rem, 15vw, 6rem); }
  .qui ul { list-style: none; margin: 0.75rem 0; padding: 0; display: flex; flex-wrap: wrap; justify-content: center; gap: 1.25rem; max-width: 62rem; }
  .qui li button { display: grid; gap: 0.5rem; justify-items: center; width: 8.5rem; background: none; padding: 0.25rem; font-family: var(--affiche); font-size: 1.75rem; line-height: 1; overflow-wrap: anywhere; }
  .qui li img, .initiale { display: grid; place-items: center; width: 7.5rem; height: 7.5rem; border-radius: 50%; object-fit: cover; border: 4px solid #fff; background: #f2b632; color: #23120c; font-size: 4rem; }
  .salut button { background: none; padding: 0.5rem; text-decoration: underline; text-underline-offset: 4px; }

  input { min-height: 3.25rem; padding: 0 1rem; border: 0; border-radius: 0; background: #fff; color: #161616; font-size: 1.125rem; min-width: 0; }
  .erreur { background: #161616; color: #fff; padding: 0.75rem 1rem; font-weight: 700; }

  /* --- tablette couchée et plus large : tout tient dans l'écran */
  @media (min-width: 700px) {
    .accueil header { display: flex; align-items: flex-end; justify-content: space-between; gap: 2rem; padding-inline: 2rem; }
    .accueil header { align-items: center; justify-content: flex-start; }
    .accueil header p { margin-left: auto; }
    .enseigne { float: none; flex: none; width: 6.5rem; height: 8rem; margin: 0; }
    .accueil header p { max-width: 22rem; text-align: right; font-size: 1.0625rem; }
    .monnaie { padding-inline: 2rem; }
    .monnaie strong { display: inline; }
    .envies { grid-template-columns: repeat(4, minmax(0, 1fr)); }
    .envies.peu { grid-template-columns: repeat(3, minmax(0, 1fr)); }
    .envies a { padding: 1.5rem; }
    .cocktails { grid-template-columns: repeat(4, minmax(0, 1fr)); }
  }
  @media (min-width: 900px) {
    .carte { display: grid; grid-template-columns: 16.5rem minmax(0, 1fr); }
    .carte header { position: sticky; top: 0; height: 100dvh; display: flex; flex-direction: column; gap: 1rem; padding: 1.75rem 1.375rem; }
    .carte header :global(svg) { width: 6rem; height: 6rem; }
    .carte .allergie { margin-top: auto; }
    .carte .gestes { grid-auto-flow: row; }
    .cocktails { padding: 0 0 0 6px; height: 100dvh; min-height: 40rem; grid-template-rows: repeat(2, minmax(0, 1fr)); }
    .cocktails a { min-height: 0; }
    .image { aspect-ratio: auto; flex: 1 1 0; min-height: 0; }
    .caisse { display: grid; grid-template-columns: minmax(0, 1fr) 29rem; }
    .grande { height: 100dvh; position: sticky; top: 0; }
    .caisse form { align-content: center; gap: 0.625rem; padding: 0.875rem 2rem; }
    .papier { margin-top: 0; }
    .sortie .papier { width: 25rem; margin-left: -12.5rem; }
    .ticket { padding: 0.875rem 1.25rem 1.375rem; gap: 0.375rem; }
    .ticket .total { font-size: 2.125rem; }
    .avec-coupon .logo-ticket { height: 4rem; }
    .a-ecrire .logo-ticket { display: none; }            /* la place d'écrire */
    textarea { height: 3.75rem; }
    .avec-coupon .tva, .avec-coupon .pourquoi, .avec-coupon .doit { display: none; }      /* le coupon prend leur place */
    .ticket.avec-coupon { padding-bottom: 0.75rem; }
    .logo-ticket { height: 5rem; }
    .caisse .gestes { grid-auto-flow: column; grid-auto-columns: 1fr; }
    .caisse .bord { font-size: 0.9375rem; padding-inline: 0.5rem; }
  }
</style>
