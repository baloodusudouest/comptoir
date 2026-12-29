<script>
  // Cocktails › Images (0.29.0) : lancer le PC quand il est allumé. Peindre les cocktails sans image (10 par 10 ou tous, dans
  // l'ordre favoris, faisables, autres), refaire les images d'une ancienne version, faire contrôler les images par l'IA.
  import { onMount } from 'svelte'
  import RefreshCw from '@lucide/svelte/icons/refresh-cw'
  import { api } from '$lib/api.js'
  import { bilanLot, dureeLot } from '$lib/images.js'
  import { Button } from '$lib/components/ui/button/index.js'

  let { avecImage, occupe, secondes, onlance } = $props()
  const SECONDES_CONTROLE = 8              // sonde du 27/12/2026
  let b = $state(null)
  let pc = $state(null)
  let envoi = $state(false)
  let message = $state('')
  let erreur = $state('')

  async function lire() {
    try { b = await api.get('/api/images/bilan') } catch (e) { erreur = e.message }
  }
  async function lancer(chemin, corps) {
    envoi = true
    message = erreur = ''
    try {
      const r = await api.post(chemin, corps)
      message = chemin.endsWith('controler') ? `${r.ajoutees} ${r.ajoutees > 1 ? 'images envoyées' : 'image envoyée'} au contrôle.` : bilanLot(r)
      await Promise.all([lire(), onlance()])
    } catch (e) { erreur = e.message }
    envoi = false
  }
  onMount(async () => { try { pc = await api.get('/api/images/pc') } catch { /* le voyant manque, les boutons marchent */ } })
  $effect(() => { avecImage; occupe; lire() })      // les nombres suivent le travail du PC

  // la confirmation d'un clic s'efface quand le PC a tout fini : sinon elle contredit les nombres au-dessus
  let avant = 0
  $effect(() => {
    if (avant && !occupe) message = ''
    avant = occupe
  })

  let sans = $derived(b ? b.sans_image.favoris + b.sans_image.faisables + b.sans_image.autres : 0)
  let detail = $derived(b ? [[b.sans_image.favoris, 'favori', 'favoris'], [b.sans_image.faisables, 'faisable', 'faisables'], [b.sans_image.autres, 'autre', 'autres']]
    .filter(([n]) => n).map(([n, un, plusieurs]) => `${n} ${n > 1 ? plusieurs : un}`).join(', puis ') : '')
</script>

{#if b}
  <section aria-labelledby="titre-lancer" class="mb-5 rounded-2xl border bg-card px-4 py-3" data-bloc>
    <h2 id="titre-lancer" class="text-intertitre font-medium">Lancer le PC</h2>
    {#if pc}
      <p class="mt-1 text-secondaire text-muted-foreground" role="status">
        {pc.images.pret ? 'Le PC est allumé et prêt.' : `${pc.images.message} Ce que tu lances attendra son retour.`}
        {#if pc.images.pret && b.controle_regle && !pc.controle.pret}{pc.controle.message}{/if}
      </p>
    {/if}
    <ul class="mt-2 divide-y">
      <li class="flex flex-wrap items-center justify-between gap-3 py-3">
        <div class="min-w-0 flex-1 basis-64">
          <p>{sans ? `${sans} ${sans > 1 ? 'cocktails' : 'cocktail'} sans image` : 'Tous les cocktails ont une image, ou sont en file'}</p>
          {#if sans}<p class="text-secondaire text-muted-foreground">Dans l'ordre : {detail}. Tout : {dureeLot(sans, secondes)}.</p>{/if}
          {#if b.sans_image.a_verifier}<p class="text-secondaire text-muted-foreground">{b.sans_image.a_verifier} de plus {b.sans_image.a_verifier > 1 ? 'attendent' : 'attend'} d'abord ta vérification dans <a class="underline underline-offset-4" href="#/a-traiter/recette">À traiter</a>.</p>{/if}
        </div>
        {#if sans}
          <div class="flex flex-wrap gap-2">
            {#if sans > 10}<Button disabled={envoi} onclick={() => lancer('/api/images/generer', { nombre: 10 })}>Générer les 10 suivantes</Button>{/if}
            <Button variant={sans > 10 ? 'outline' : 'default'} disabled={envoi} onclick={() => lancer('/api/images/generer', {})}>Tout générer</Button>
          </div>
        {/if}
      </li>
      <li class="flex flex-wrap items-center justify-between gap-3 py-3">
        <div class="min-w-0 flex-1 basis-64">
          <p>{b.anciennes ? `${b.anciennes} ${b.anciennes > 1 ? 'images' : 'image'} d'une ancienne version` : 'Aucune image d\'une ancienne version'}</p>
          {#if b.anciennes}<p class="text-secondaire text-muted-foreground">Seulement celles qui changeraient. {dureeLot(b.anciennes, secondes).replace(/^e/, 'E')} ; chaque ancienne reste montrée jusqu'à la nouvelle.</p>{/if}
        </div>
        {#if b.anciennes}<Button variant="relancer" disabled={envoi} onclick={() => lancer('/api/images/anciennes')}><RefreshCw class="size-4" aria-hidden="true" /> Refaire les anciennes</Button>{/if}
      </li>
      {#if b.controle_regle}
        <li class="flex flex-wrap items-center justify-between gap-3 py-3">
          <div class="min-w-0 flex-1 basis-64">
            <p>{b.a_controler ? `${b.a_controler} ${b.a_controler > 1 ? 'images' : 'image'} à contrôler` : 'Aucune image à contrôler'}</p>
            <p class="text-secondaire text-muted-foreground">
              {#if b.a_controler}Une IA cherche les étiquettes fausses, les couleurs fausses et les cadres blancs, {dureeLot(b.a_controler, SECONDES_CONTROLE)}. Une image ratée est refaite une fois.{/if}
              {#if b.bonnes}{b.bonnes} déjà {b.bonnes > 1 ? 'bonnes' : 'bonne'}.{/if}
              {#if b.douteuses}<a class="underline underline-offset-4" href="#/a-traiter/image">{b.douteuses} {b.douteuses > 1 ? 'douteuses' : 'douteuse'} dans À traiter</a>.{/if}
            </p>
          </div>
          {#if b.a_controler}<Button variant="outline" disabled={envoi} onclick={() => lancer('/api/images/controler')}>Contrôler</Button>{/if}
        </li>
      {/if}
    </ul>
    {#if message}<p class="pb-1 text-secondaire" role="status">{message}</p>{/if}
    {#if erreur}<p class="pb-1 text-secondaire text-destructive" role="alert">{erreur}</p>{/if}
  </section>
{/if}
