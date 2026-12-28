<script>
  // Réglages › Carte des invités (0.20.0) : le nom du bar, l'adresse du QR code, et les prix pour rire.
  import { onMount } from 'svelte'
  import { api } from '$lib/api.js'
  import { lireSoiree } from '$lib/soiree.svelte.js'
  import { Button } from '$lib/components/ui/button/index.js'
  import BoutonMaintenu from '$lib/components/BoutonMaintenu.svelte'
  import Champ from '$lib/components/Champ.svelte'
  import Repliable from '$lib/components/Repliable.svelte'
  import Attente from '$lib/components/Attente.svelte'

  let { onchange = () => {} } = $props()
  const INPUT = 'h-(--hauteur-bouton) min-w-0 rounded-lg border border-input bg-card px-3 text-courant outline-none focus:border-ring'
  let familles = $state(null)
  let garde = $state({ nom_bar: '', adresse_invites: '' })
  let nomBar = $state('')
  let adresse = $state('')
  let famille = $state('gage')
  let texte = $state('')
  let message = $state('')
  let erreur = $state('')
  const change = $derived(nomBar !== garde.nom_bar || adresse !== garde.adresse_invites)

  const poser = (r) => { garde = { nom_bar: r.nom_bar, adresse_invites: r.adresse_invites }; nomBar = r.nom_bar; adresse = r.adresse_invites }
  async function faire(geste, dit) {
    message = erreur = ''
    try { await geste(); message = dit; onchange() } catch (e) { erreur = e.message }
  }
  const enregistrer = (e) => { e.preventDefault(); faire(async () => { poser((await api.put('/api/reglages', { nom_bar: nomBar, adresse_invites: adresse })).reglages); await lireSoiree() }, 'Enregistré.') }
  const ajouter = (e) => { e.preventDefault(); faire(async () => { familles = await api.post('/api/prix', { famille, texte }); texte = '' }, 'Prix ajouté.') }
  const retirer = (p) => faire(async () => { familles = await api.del(`/api/prix/${p.id}`) }, `Prix retiré : ${p.texte}.`)
  const remettre = () => faire(async () => { familles = await api.post('/api/prix/remettre') }, 'Prix remis comme à la livraison.')

  onMount(async () => {
    try { familles = await api.get('/api/prix'); poser((await api.get('/api/reglages')).reglages) } catch (e) { erreur = e.message }
  })
</script>

<section class="flex min-w-0 flex-col gap-4 rounded-2xl border bg-card p-5" aria-label="Carte des invités">
  <div>
    <h2 class="text-intertitre font-semibold">Carte des invités</h2>
    <p class="mt-1 text-secondaire text-muted-foreground">Les prix sont tirés au sort à chaque soirée. Un changement vaut pour les cocktails qui n'ont pas encore de prix ce soir. Sans adresse écrite, le QR code reprend celle de la page ouverte.</p>
  </div>
  <form class="flex flex-wrap items-end gap-3" onsubmit={enregistrer}>
    <Champ label="Nom du bar sur le ticket" class="w-full sm:w-60"><input bind:value={nomBar} maxlength="40" class={INPUT} /></Champ>
    <Champ label="Adresse pour les téléphones" class="w-full sm:w-72"><input bind:value={adresse} placeholder="http://adresse-du-nas:port" inputmode="url" autocapitalize="off" class={INPUT} /></Champ>
    <Button type="submit" attente={!change}>Enregistrer</Button>
  </form>
  {#if familles === null}
    {#if !erreur}<Attente forme="liste" nombre={3} libelle="Lecture des prix" />{/if}
  {:else}
    {#each familles as f (f.id)}
      <Repliable titre={f.nom} nombre={f.prix.length} seuil={0} ouvert={false} sousTitre={f.envies.length ? `Seulement pour « ${f.envies.join(' », « ')} »` : ''}>
        <ul class="divide-y" aria-label={`Prix : ${f.nom}`}>
          {#each f.prix as p (p.id)}
            <li class="flex items-center justify-between gap-3 py-2"><span class="min-w-0 break-words">{p.texte}</span><BoutonMaintenu nom="Retirer" onconfirme={() => retirer(p)} /></li>
          {/each}
        </ul>
      </Repliable>
    {/each}
    <form class="flex flex-wrap items-end gap-3" onsubmit={ajouter}>
      <Champ label="Nouveau prix" class="w-full sm:w-80"><input bind:value={texte} maxlength="90" placeholder="1 tour de magie, raté" class={INPUT} /></Champ>
      <Champ label="Famille" class="w-full sm:w-48"><select bind:value={famille} class={INPUT}>{#each familles as f}<option value={f.id}>{f.nom}</option>{/each}</select></Champ>
      <Button type="submit" attente={!texte.trim()}>Ajouter ce prix</Button>
    </form>
    <div><BoutonMaintenu nom="Remettre les prix livrés" forme="bouton" onconfirme={remettre} /></div>
  {/if}
  {#if message}<p class="text-secondaire" role="status">{message}</p>{/if}
  {#if erreur}<p class="text-secondaire text-destructive" role="alert">{erreur}</p>{/if}
</section>
