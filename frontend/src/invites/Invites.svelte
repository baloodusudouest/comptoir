<script>
  // La carte des invités (0.20.0) : une envie, huit cocktails faisables, un ticket, une commande au bar.
  // Adresse : /invites/<jeton> puis #fort (les cocktails d'une envie) et #fort/12 (le ticket) : le bouton retour du téléphone marche.
  // Tablette du bar : revient à l'accueil toute seule. Téléphone : suit sa commande.
  import { onMount, tick } from 'svelte'
  import { ALLURE, CAISSE } from './envies.js'

  const jeton = location.pathname.split('/')[2] || ''
  const VERS_ACCUEIL_MS = 90000, APRES_COMMANDE_MS = 9000

  let ferme = $state(false)
  let coupe = $state(false)               // le serveur ne répond pas (Wi-Fi perdu)
  let etat = $state(null)
  let liste = $state(null)                // { envie, tour, cocktails, autres, pause }
  let route = $state({ envie: '', id: 0 })
  let rang = $state({})                   // cocktail → 1 : prix changé (une seule fois)
  let prenom = $state(lirePrenom())
  let erreur = $state('')
  let envoi = $state(false)
  let commande = $state(null)             // { id, titre, etat, prix }
  let titre = $state(null)

  function lirePrenom() { try { return localStorage.getItem('prenom') ?? '' } catch { return '' } }

  async function appel(chemin, corps) {
    let r
    try {
      r = await fetch(`/invites/${encodeURIComponent(jeton)}/${chemin}`, corps && { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(corps) })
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
      ferme = false
      if (!commande && etat.commande) commande = etat.commande
    } catch { /* fermé ou coupé : l'écran le dit */ }
  }

  function lireAdresse() {
    const [envie, id] = location.hash.slice(1).split('/')
    return ALLURE[envie] ? { envie, id: /^\d+$/.test(id ?? '') ? Number(id) : 0 } : { envie: '', id: 0 }
  }
  async function suivreAdresse() {
    route = lireAdresse()
    erreur = ''
    if (route.envie && liste?.envie !== route.envie) await lire(route.envie, 0)
    if (route.id && !liste?.cocktails.some((k) => k.id === route.id)) location.replace('#' + route.envie)   // un ticket gardé en favori
    if (!route.envie) { liste = null; rang = {}; entrer() }
    await tick()
    window.scrollTo(0, 0)
    titre?.focus({ preventScroll: true })
  }
  async function lire(envie, tour) {
    liste = null
    try { liste = { envie, tour, ...(await appel(`cocktails?envie=${envie}&tour=${tour}`)) } }
    catch (e) { erreur = e.message; liste = { envie, tour, cocktails: [], autres: false } }
  }
  const accueil = () => { if (!tablette) window.scrollTo(0, 0); if (location.hash) location.hash = '' ; else suivreAdresse() }

  async function accepter() {
    envoi = true
    erreur = ''
    try {
      const { id } = await appel('commandes', { recette: k.id, envie: k.envie, rang: rang[k.id] ?? 0, prenom })
      if (!tablette && !etat.apercu) { try { localStorage.setItem('prenom', prenom) } catch { /* navigation privée */ } }
      commande = { id, titre: k.nom, prix, etat: 'attente' }
      if (tablette) prenom = ''
      history.replaceState(null, '', '#')
      route = { envie: '', id: 0 }
      window.scrollTo(0, 0)
      if (tablette) setTimeout(() => { if (commande?.id === id) terminer() }, APRES_COMMANDE_MS)
    } catch (e) { erreur = e.message }
    envoi = false
  }
  function terminer() { commande = null; liste = null; rang = {}; entrer() }

  async function suivreCommande() {
    if (!commande?.id || tablette || !['attente', 'preparation'].includes(commande.etat) || document.visibilityState !== 'visible') return
    try { commande = await appel(`commandes/${commande.id}`) } catch { /* au prochain tour */ }
  }

  const adresseLogo = $derived(`/invites/${encodeURIComponent(jeton)}/logo?v=${etat?.logo}`)
  const tablette = $derived(!!etat?.tablette)
  const envie = $derived(etat?.envies.find((e) => e.id === route.envie))
  const k = $derived(route.id ? liste?.cocktails.find((x) => x.id === route.id) : null)
  const prix = $derived(k ? (k.prix[rang[k.id] ?? 0] ?? k.prix[0]) : '')
  const allure = $derived(ALLURE[(k ?? {}).envie ?? route.envie] ?? ALLURE.hasard)
  const SUITE = {
    attente: ['Le bar est prévenu', 'Installe-toi. Le prix se règle avant la première gorgée.'],
    preparation: ['Ça secoue au bar', 'Ton verre est en préparation. Révise ton paiement.'],
    servie: ['Ton verre est prêt', 'Viens le chercher au bar. Le prix se règle maintenant.'],
    annulee: ['Petit drame au bar', "Le bar ne peut pas servir celui-là. Tu ne dois rien, garde ta dignité."],
  }

  onMount(() => {
    entrer().then(suivreAdresse)
    const suivi = setInterval(suivreCommande, 4000)
    const reveil = setInterval(() => { if (ferme || coupe || !etat) entrer() }, 15000)
    let repos
    const bouge = () => { clearTimeout(repos); repos = setTimeout(() => { if (tablette && !commande) { prenom = ''; accueil() } }, VERS_ACCUEIL_MS) }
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
{:else if !route.envie}
  <main class="accueil">
    <header>
      {#if etat.logo}<img class="enseigne" src={adresseLogo} alt={etat.nom_bar} />{/if}
      <h1 tabindex="-1" bind:this={titre}>Ce soir, j'ai envie de…</h1>
      <p>Touche une envie, le bar propose ce qu'il sait faire ce soir.</p>
    </header>
    <p class="monnaie">{@render caisse(40)}<span><strong>Ici, zéro euro : on paie en gages.</strong> Chanter une chanson avec ta pire voix, déboutonner un bouton… Le prix est sous chaque cocktail.</span></p>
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
                <span class="prix">{@render caisse(26, 5)}<span><span class="mot">Prix à payer</span>{c.prix[rang[c.id] ?? 0] ?? c.prix[0]}</span></span>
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
  <main class="caisse" style:background={allure.fond} style:color={allure.encre}>
    <div class="grande">{@render tableau(k)}</div>
    <form onsubmit={(e) => { e.preventDefault(); accepter() }}>
      <section class="ticket" aria-label="Ticket">
        {#if etat.logo}<img class="logo-ticket" src={adresseLogo} alt={etat.nom_bar} />{/if}
        <p class="centre">{#if !etat.logo}<strong>{etat.nom_bar}</strong><br />{/if}Envie du soir : {k.envie_nom}</p>
        <hr />
        <h1 tabindex="-1" bind:this={titre}>1 {k.nom}</h1>
        {#if k.coeur}<p class="avec-caisse">{@render coeur(18)}Coup de cœur de la maison</p>{/if}
        {#if k.alcool != null}<p>Environ {k.alcool} % d'alcool, avant la glace</p>{/if}
        {#if k.avec_alcool}<p><strong>Attention, avec alcool</strong></p>{/if}
        <p>{k.supplement}</p>
        <p class="deux"><span>TVA, Taxe Vaisselle Ajoutée</span><span>1 merci</span></p>
        <hr />
        <p class="deux"><span class="avec-caisse">{@render caisse(28)}Total à payer</span><span>0,00 €</span></p>
        <p>À la place des euros, tu dois&nbsp;:</p>
        <p class="total" aria-live="polite">{prix}</p>
        <hr />
        <p class="centre">Allergie ou doute ? Demande avant.</p>
      </section>
      <label><span>Ton prénom (si tu l'assumes)</span><input bind:value={prenom} maxlength="30" autocomplete="off" /></label>
      {#if erreur}<p class="erreur" role="alert">{erreur}</p>{/if}
      <button class="plein" type="submit" disabled={envoi}>{envoi ? 'On prévient le bar…' : "J'accepte le prix"}</button>
      <div class="gestes">
        {#if k.prix.length > 1 && !rang[k.id]}<button class="bord" type="button" onclick={() => (rang = { ...rang, [k.id]: 1 })}>Changer de prix (1 fois)</button>{/if}
        <button class="bord" type="button" onclick={() => (location.hash = route.envie)}>Voir un autre cocktail</button>
      </div>
    </form>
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
  .prix { display: flex; align-items: flex-start; gap: 0.5rem; margin-top: 0.125rem; font-weight: 700; font-size: 0.9375rem; line-height: 1.25; color: var(--rouge); }
  .mot { display: block; font-size: 0.8125rem; color: #2b1712; }
  .avec-caisse { display: flex; align-items: center; gap: 0.5rem; }
  .note { font-size: 0.8125rem; line-height: 1.25; font-weight: 600; }
  .ailleurs { position: absolute; left: 0; top: 0; max-width: 100%; display: flex; align-items: center; gap: 0.5rem; padding: 0.375rem 0.625rem 0.375rem 0.5rem; font-size: 0.8125rem; font-weight: 700; line-height: 1.1; }
  .ailleurs :global(svg) { flex: none; }

  /* --- ticket */
  .grande { height: 34dvh; overflow: hidden; }
  .caisse form { display: grid; gap: 0.875rem; padding: 1.25rem 1.25rem calc(1.5rem + env(safe-area-inset-bottom)); }
  .ticket { background: #fff; color: #161616; font-family: 'Courier Prime', 'Courier New', monospace; font-size: 1.0625rem; line-height: 1.35; padding: 1.25rem 1.25rem 2rem; margin-top: -4rem; position: relative; display: grid; gap: 0.5rem;
    --dent: 14px; mask: conic-gradient(from -45deg at bottom, #0000, #000 1deg 89deg, #0000 90deg) bottom / var(--dent) calc(var(--dent) / 2) repeat-x, linear-gradient(#000 0 0) top / 100% calc(100% - var(--dent) / 2 + 0.5px) no-repeat; }
  .ticket h1 { font-family: inherit; font-weight: 700; font-size: 1.5rem; line-height: 1.15; }
  .ticket hr { width: 100%; border: 0; border-top: 2px dashed #161616; margin: 0.375rem 0; }
  .centre { text-align: center; }
  .deux { display: flex; justify-content: space-between; gap: 0.75rem; }
  .deux span:last-child { flex: none; }
  .ticket .total { font-family: var(--affiche); font-size: 2.5rem; line-height: 1; text-wrap: balance; }
  label { display: grid; gap: 0.25rem; font-weight: 700; }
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
    .ticket { margin-top: 0; padding-bottom: 1.5rem; }
    .logo-ticket { height: 6.5rem; }
    .caisse .gestes { grid-auto-flow: column; grid-auto-columns: 1fr; }
    .caisse .bord { font-size: 0.9375rem; padding-inline: 0.5rem; }
  }
</style>
