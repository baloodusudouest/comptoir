<script>
  // Sous la fiche « Livres de cocktails » de Connexion (0.11.0, ex-bloc de Réglages) : les livres EPUB importés.
  // Importer, Exporter (le fichier déposé, tel quel), Supprimer (corbeille de 30 jours) et, dans la corbeille, Restaurer
  // ou Effacer maintenant. Tout geste qui efface est un BoutonMaintenu ; chaque geste laisse une ligne au Journal.
  // Le texte des livres reste dans la base de la maison : il n'est jamais montré ici, seulement leurs titres.
  import { onMount } from 'svelte'
  import Upload from '@lucide/svelte/icons/upload'
  import Download from '@lucide/svelte/icons/download'
  import RotateCcw from '@lucide/svelte/icons/rotate-ccw'
  import { api } from '$lib/api.js'
  import { recharger } from '$lib/donnees.svelte.js'
  import { dateCourte } from '$lib/dates.ts'
  import { Button } from '$lib/components/ui/button/index.js'
  import BoutonMaintenu from '$lib/components/BoutonMaintenu.svelte'
  import Repliable from '$lib/components/Repliable.svelte'
  import Vide from '$lib/components/Vide.svelte'
  import Attente from '$lib/components/Attente.svelte'

  let { onchange = () => {} } = $props()
  let livres = $state(null)
  let corbeille = $state([])
  let message = $state('')
  let erreur = $state('')
  let envoi = $state(false)
  let aRestaurer = $state(null)      // livre en corbeille proposé à la place d'un nouvel import
  let dejaImporte = $state(null)     // livre déjà importé (et pas supprimé) qu'on vient de redéposer
  let dernierFichier = null          // le fichier déposé, pour « Réimporter à neuf »
  let champ = $state(null)
  let perte = $state(null)           // ce que « Réimporter à neuf » fait perdre : { corrections, favoris }

  async function lire() {
    try { [livres, corbeille] = await Promise.all([api.get('/api/livres'), api.get('/api/corbeille')]) } catch { /* déconnecté */ }
  }
  async function apres() {
    await Promise.all([lire(), recharger()])
    onchange()
  }
  async function deposer(e) {
    const fichier = e.currentTarget.files?.[0]
    e.currentTarget.value = ''
    if (fichier) await importer(fichier)
  }
  async function importer(fichier) {
    dernierFichier = fichier
    envoi = true
    message = erreur = ''
    aRestaurer = dejaImporte = perte = null
    try {
      const r = await api.envoyer(`/api/livres/import?nom=${encodeURIComponent(fichier.name)}`, fichier)
      message = `« ${r.titre} » : ${r.recettes} recettes lues${r.a_verifier ? `, dont ${r.a_verifier} à vérifier dans À traiter` : ''}`
        + `${r.conseils ? `, et ${r.conseils} conseil${r.conseils > 1 ? 's' : ''} rangé${r.conseils > 1 ? 's' : ''} dans Cocktails › Conseils` : ''}.`
        + (r.a_reperes_page ? '' : ' Ce livre ne porte pas les pages du livre papier : aucune page ne sera affichée.')
      await apres()
    } catch (err) {
      await lire()
      if (err.donnees?.corbeille) aRestaurer = corbeille.find((c) => c.id === err.donnees.corbeille) ?? { id: err.donnees.corbeille }
      if (err.donnees?.deja) dejaImporte = livres?.find((l) => l.id === err.donnees.deja) ?? { id: err.donnees.deja }
      const cible = aRestaurer ?? dejaImporte
      if (cible) { try { perte = await api.get(`/api/livres/${cible.id}/perte`) } catch { perte = null } }
      erreur = err.message
    } finally {
      envoi = false
    }
  }
  async function supprimer(l) {
    message = erreur = ''
    try {
      const apercu = await api.get(`/api/livres/${l.id}/suppression`)
      await api.del(`/api/livres/${l.id}`)
      message = `« ${l.titre} » est dans la corbeille pour ${apercu.jours} jours : ${apercu.recettes} cocktails disparaissent de partout`
        + `${apercu.favoris ? `, dont ${apercu.favoris} favori${apercu.favoris > 1 ? 's' : ''}` : ''}. Ton bar ne change pas ; le livre est restaurable tel quel dans la corbeille.`
      await apres()
    } catch (err) { erreur = err.message }
  }
  async function effacer(c) {
    message = erreur = ''
    try {
      await api.del(`/api/corbeille/${c.id}`)
      message = `« ${c.titre ?? 'Le livre'} » est effacé pour de bon. Tu peux le déposer à nouveau.`
      await apres()
    } catch (err) { erreur = err.message }
  }
  async function reimporterANeuf() {
    // Un seul appel au serveur : il lit d'abord le nouvel EPUB, puis efface l'ancienne lecture et écrit la nouvelle dans une
    // seule transaction. Si la lecture rate, rien n'est perdu.
    const id = (aRestaurer ?? dejaImporte).id
    envoi = true
    message = erreur = ''
    try {
      const r = await api.envoyer(`/api/livres/${id}/reimporter?nom=${encodeURIComponent(dernierFichier.name)}`, dernierFichier)
      message = `« ${r.titre} » relu à neuf : ${r.recettes} recettes${r.a_verifier ? `, dont ${r.a_verifier} à vérifier dans À traiter` : ''}.`
      aRestaurer = dejaImporte = null
      perte = null
      await apres()
    } catch (err) { erreur = err.message } finally { envoi = false }
  }
  async function restaurer(id) {
    try {
      await api.post(`/api/livres/${id}/restaurer`)
      aRestaurer = null
      erreur = ''
      message = 'Livre restauré, avec ses favoris et ses corrections.'
      await apres()
    } catch (err) { erreur = err.message }
  }
  onMount(lire)
</script>

<section class="mt-4 flex min-w-0 flex-col gap-3 rounded-2xl border bg-card p-5" aria-label="Livres : importer, exporter, supprimer" data-extras="livres">
  <div>
    <h2 class="text-intertitre font-semibold">Livres importés</h2>
    <p class="mt-1 text-secondaire text-muted-foreground">Les EPUB fabriqués par Scriptorium portent les pages du livre papier ; un EPUB protégé par DRM ne peut pas être lu. Un livre supprimé reste 30 jours dans la corbeille.</p>
  </div>

  <div class="flex flex-wrap items-center gap-2" role="group" aria-label="Gestes des livres">
    <Button variant="outline" onclick={() => champ?.click()} disabled={envoi}><Upload aria-hidden="true" />{envoi ? 'Lecture du livre…' : 'Importer'}</Button>
    <input bind:this={champ} type="file" accept=".epub,application/epub+zip" class="sr-only" tabindex="-1" onchange={deposer} disabled={envoi} aria-label="Fichier EPUB à importer" />
  </div>
  {#if message}<p class="text-secondaire" role="status">{message}</p>{/if}
  {#if erreur}<p class="text-secondaire text-destructive" role="alert">{erreur}</p>{/if}

  {#if dejaImporte}
    <div class="flex flex-col gap-2">
      <BoutonMaintenu forme="bouton" nom="Réimporter à neuf" class="self-start" disabled={envoi} onconfirme={reimporterANeuf} />
      <p class="text-secondaire text-muted-foreground">Relit le livre avec le découpage de cette version. L'ancienne lecture est effacée, avec ses favoris et ses corrections ; ton bar ne change pas.
        {#if perte}<b>{perte.corrections} correction{perte.corrections > 1 ? 's' : ''} perdue{perte.corrections > 1 ? 's' : ''}, {perte.favoris} favori{perte.favoris > 1 ? 's' : ''} perdu{perte.favoris > 1 ? 's' : ''}.</b>{/if}</p>
    </div>
  {/if}
  {#if aRestaurer}
    <div class="flex flex-col gap-2">
      <div class="flex flex-wrap gap-2">
        <Button variant="outline" onclick={() => restaurer(aRestaurer.id)}><RotateCcw aria-hidden="true" /> Restaurer tel quel</Button>
        <BoutonMaintenu forme="bouton" nom="Réimporter à neuf" disabled={envoi} onconfirme={reimporterANeuf} />
      </div>
      <p class="text-secondaire text-muted-foreground">« Réimporter à neuf » relit le livre avec le découpage de cette version ; ses favoris et corrections sont perdus.
        {#if perte}<b>{perte.corrections} correction{perte.corrections > 1 ? 's' : ''} perdue{perte.corrections > 1 ? 's' : ''}, {perte.favoris} favori{perte.favoris > 1 ? 's' : ''} perdu{perte.favoris > 1 ? 's' : ''}.</b>{/if}</p>
    </div>
  {/if}

  {#if livres === null}
    <Attente forme="liste" nombre={2} libelle="Lecture des livres" />
  {:else if !livres.length}
    <Vide ton="calme" titre="Aucun livre importé." texte="Importe un EPUB : ses recettes, ses lieux et ses conseils arrivent dans Comptoir." />
  {:else}
    <Repliable titre="Livres" nombre={livres.length}>
      <ul aria-label="Livres importés" class="divide-y">
        {#each livres as l (l.id)}
          <li class="flex flex-wrap items-center justify-between gap-3 py-3">
            <span class="min-w-0">
              <span class="block font-medium">{l.titre}</span>
              <span class="text-secondaire text-muted-foreground">{l.recettes} recettes{l.a_verifier ? `, ${l.a_verifier} à vérifier` : ''}{l.a_reperes_page ? '' : ', sans pages du livre papier'}, importé le {dateCourte(l.importe_le)}</span>
            </span>
            <span class="flex shrink-0 items-center gap-2">
              <Button variant="outline" href={`/api/livres/${l.id}/fichier`} aria-label={`Exporter ${l.titre}`}><Download aria-hidden="true" /> Exporter</Button>
              <BoutonMaintenu forme="bouton" nom="Supprimer" onconfirme={() => supprimer(l)} />
            </span>
          </li>
        {/each}
      </ul>
    </Repliable>
  {/if}

  {#if corbeille.length}
    <Repliable titre="Corbeille" nombre={corbeille.length}>
      <ul class="divide-y" aria-label="Livres dans la corbeille">
        {#each corbeille as c (c.id)}
          <li class="flex flex-wrap items-center justify-between gap-3 py-3">
            <span class="min-w-0">
              <span class="block font-medium">{c.titre}</span>
              <span class="text-secondaire text-muted-foreground">{c.recettes} recettes, effacé pour de bon le {dateCourte(c.efface_le)}</span>
            </span>
            <span class="flex shrink-0 items-center gap-2">
              <Button variant="outline" onclick={() => restaurer(c.id)}><RotateCcw aria-hidden="true" /> Restaurer</Button>
              <BoutonMaintenu forme="bouton" nom="Effacer maintenant" onconfirme={() => effacer(c)} />
            </span>
          </li>
        {/each}
      </ul>
    </Repliable>
  {/if}
</section>
