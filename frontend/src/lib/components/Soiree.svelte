<script>
  // Bloc « Soirée » d'Au bar (0.20.0) : ouvrir ou fermer la carte des invités, servir les commandes.
  import QrCode from '@lucide/svelte/icons/qr-code'
  import PartyPopper from '@lucide/svelte/icons/party-popper'
  import { soiree, ouvrirSoiree, changerCommande, suivreSoiree } from '$lib/soiree.svelte.js'
  import { Button } from '$lib/components/ui/button/index.js'
  import BoutonMaintenu from '$lib/components/BoutonMaintenu.svelte'
  import Repliable from '$lib/components/Repliable.svelte'

  let erreur = $state('')
  let occupe = $state(false)

  const aServir = $derived(soiree.commandes.filter((c) => c.etat === 'attente' || c.etat === 'preparation'))
  const passees = $derived(soiree.commandes.filter((c) => c.etat === 'servie' || c.etat === 'annulee').reverse())
  const heure = (t) => new Date(t * 1000).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })

  async function faire(geste) {
    occupe = true
    erreur = ''
    try { await geste() } catch (e) { erreur = e.message }
    occupe = false
  }
  const ouvrir = () => faire(async () => { await ouvrirSoiree(true); suivreSoiree() })
  const fermer = () => faire(async () => { await ouvrirSoiree(false) })
  const preparer = (c) => faire(async () => {
    if (c.etat === 'attente') await changerCommande(c.id, 'preparation')
    location.hash = `#/cocktail/${c.recette_id}/preparer`
  })
</script>

<section class="mb-8 flex min-w-0 flex-col gap-4 rounded-2xl border bg-card p-5" aria-label="Soirée">
  <div class="flex flex-wrap items-center justify-between gap-3">
    <div class="min-w-0">
      <h2 class="text-intertitre font-semibold">Soirée</h2>
      <p class="text-secondaire text-muted-foreground">
        {#if soiree.ouverte}Carte des invités ouverte, jusqu'à {heure(soiree.ferme_le)} au plus tard.{:else}Tes amis choisissent un cocktail faisable, paient d'un gage, et la commande arrive ici.{/if}
      </p>
    </div>
    <div class="flex flex-wrap items-center gap-2">
      {#if soiree.ouverte}
        <Button variant="outline" href="#/invites"><QrCode class="size-4" aria-hidden="true" /> Partager le lien</Button>
        <BoutonMaintenu nom="Fermer la soirée" forme="bouton" onconfirme={fermer} />
      {:else}
        <Button onclick={ouvrir} disabled={occupe || !soiree.lue}><PartyPopper class="size-4" aria-hidden="true" /> Ouvrir la soirée</Button>
      {/if}
    </div>
  </div>
  {#if erreur}<p class="text-secondaire text-destructive" role="alert">{erreur}</p>{/if}

  {#if soiree.ouverte}
    {#if aServir.length}
      <ul class="grid gap-3 lg:grid-cols-2" aria-label="Commandes à servir">
        {#each aServir as c (c.id)}
          <li class="flex min-w-0 flex-col gap-3 rounded-xl bg-secondary/60 p-4">
            <div class="min-w-0">
              <p class="flex justify-between gap-3 text-secondaire text-muted-foreground"><span class="min-w-0 truncate">{c.prenom || 'Sans prénom'}</span><span>{c.etat === 'preparation' ? 'en préparation' : heure(c.le)}</span></p>
              <p class="carte-nom-petit mt-1 break-words">{c.titre}</p>
              <p class="mt-1 text-secondaire">Prix : <strong class="font-semibold">{c.prix}</strong></p>
              <p class="text-petit text-muted-foreground">{c.envie_nom}</p>
            </div>
            <div class="mt-auto flex flex-wrap items-center gap-2">
              <Button onclick={() => preparer(c)} disabled={occupe}>Préparer</Button>
              <Button variant="valider" onclick={() => faire(() => changerCommande(c.id, 'servie'))} disabled={occupe}>Servi</Button>
              <Button variant="ghost" onclick={() => faire(() => changerCommande(c.id, 'annulee'))} disabled={occupe}>Annuler</Button>
            </div>
          </li>
        {/each}
      </ul>
    {:else}
      <p class="text-secondaire text-muted-foreground">Aucune commande à servir.</p>
    {/if}
    {#if passees.length}
      <Repliable titre="Déjà passées" nombre={passees.length} seuil={0} ouvert={false}>
        <ul class="divide-y text-secondaire" aria-label="Commandes passées">
          {#each passees as c (c.id)}
            <li class="flex flex-wrap items-baseline justify-between gap-x-3 py-2"><span class="min-w-0 break-words">{c.prenom || 'Sans prénom'} : {c.titre}, {c.prix}</span><span class="text-muted-foreground">{c.etat === 'servie' ? 'servi' : 'annulé'}</span></li>
          {/each}
        </ul>
      </Repliable>
    {/if}
  {/if}
</section>
