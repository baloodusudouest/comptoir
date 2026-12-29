# Reprise — Comptoir

À lire en premier ; mis à jour dans le même commit que le code.

> **0.30.1 (29/12/2026)** : la confirmation de `LancerImages.svelte` s'efface quand la file est vide.
>
> **0.30.0 (29/12/2026)** : `Illustrateur(occupe=…)` : `Maison.soiree_douze_points()` (`en_cours` de `/externe/calendrier`, Douze points ≥ 1.60.0) avant chaque image ou contrôle ; pause `PAUSE_SOIREE`, nouvel essai toutes les `SOIREE_S`. `reprendre()` au démarrage passe après la création de `ETAT["maison"]`. Jamais essayé sur la vraie installation.
>
> **0.29.0 (28/12/2026)** : `LancerImages.svelte` et `GET /api/images/bilan`, `/pc`, `POST /api/images/generer` (`nombre`), `/anciennes`, `/controler`. Ordre dans `main._sans_image`. « Ancienne » (`_images_anciennes`) = la phrase d'aujourd'hui n'est plus celle gardée dans `illustration.consigne`, pour TOUTES les recettes qui partagent l'image ; pas la seule version des règles. Contrôle : `app/controle_images.py` (question et `juger`, d'après `consigne`, jamais d'après la recette), file `controle_file`, dans le même fil que le peintre (`Illustrateur._phase` : tous les contrôles, puis toutes les images `suite`, la carte change de modèle à chaque passage ; `ATTENTE_CARTE_S`). `illustration.controle` : '', bonne, a-refaire, douteuse, gardee ; douteuse = `recette.illustration` à NULL et numéros gardés dans `illustration.recettes`. La question réunit celles des sondes 3 et 6 : jamais essayée réunie. Jamais essayé sur la vraie installation.
>
> **0.28.0 (28/12/2026)** : `app/presents.py` (`Maison` : carnet, Registre, Douze points au jeton commun, portraits d'Immich), tables `present` (le `code` est tout ce que voit un invité) et `anecdote` (effacée une fois rangée ou jetée). Prix : rang 0 gage, rang 1 anecdote (`ecrire`, famille `confidence`, sujets et rubriques dans `soiree.yaml` › `anecdotes`), rang 2 coupon. `_chercher_presents` : à l'ouverture, en tâche de fond ; un présent retiré ne revient qu'à la main. Une pépite part avec la source `julien` : carnet n'en connaît pas pour Comptoir. Jamais essayé sur la vraie installation.
>
> **0.27.1 (28/12/2026)** : toute longue liste de cocktails passe par `ListePages.svelte` (60 par page ; `filtres` : clé des filtres, un changement ramène en page 1). `etat` (`donnees.svelte.js`) est en `$state.raw` : remplacer les listes, ne jamais modifier une recette sur place. Ne pas trier par `indexOf`. `/api/recettes` comprimée par `_comprime`. Jamais essayé sur la vraie installation.
>
> **0.27.0 (28/12/2026)** : `destination` et `etoiles` dans `/invites/{jeton}/cocktails`, seulement pour l'envie montrée (`loin`, `moment`). `main._destinations` : « évoque » avant « créé à », puis le lieu le plus précis ; sans lieu connu, pas dans `loin`. Prix : plus dans la liste ; `POST /invites/{jeton}/prix` (`Soirees.prix_de`, table `tirage`, remplace `prix_soiree`) rend [premier, rejoué, coupon] et les leurres de la caisse ; la commande porte `rang` et `tirage` (numéro donné par la tablette ; un téléphone : son cookie et le rang de sa commande). Jamais essayé sur la vraie installation.
>
> **0.26.0 (28/12/2026)** : commandes annoncées à Home Assistant (`app/annonces.py`, un seul fil, trois essais, webhook = `COMPTOIR_HA_CLE`) et retirées par `Soirees.au_reglement` (prête, annulée, soirée fermée). « Prêt » = état `servie` (pas d'état de plus). Tuile `commande` dans `TYPES` : ses éléments viennent de `_commandes_a_traiter`, pas de la table `a_traiter`. `POST /ha/soiree` (même clé, en porteur) → `Soirees.ouvrir_seule` : `sejour` (répété par HA ; chaque jour repousse `soiree.ferme_a` au lendemain 3 h, rien avant 11 h le jour de l'arrivée) et `douze_points` (jusqu'à 3 h) ; dernier jour vu dans `soiree_info.auto_<motif>`, tirages refaits à 11 h (`jour_des_prix`). Pause et plafond comptés sur douze heures. Écrans : `CommandeInvite.svelte`, `BandeauCommande.svelte`, adresse `?commande=<n>`. Paquet HA `medias/comptoir.yaml` dans le coffre privé, jamais ici (écoute aussi le webhook de Douze points). Jamais essayé sur la vraie installation.
>
> **0.25.0 (28/12/2026)** : logo du bar, `<data>/logo-invites.png`, toujours réécrit par Pillow (`_garder_logo`) ; routes `/api/logo` et `/invites/{jeton}/logo` ; `logo` (instant du fichier) dans `/etat` et `/api/reglages`. Le vrai logo ne doit jamais entrer dans ce dépôt public. Jamais essayé sur la vraie installation.
>
> **0.24.0 (28/12/2026)** : `soiree._pages` : pages de six = quatre favoris (`coeur`) + deux autres, chacun complète l'autre ; `mots_hotes` élargi (`donnees/soiree.yaml`, avec la liste des mots écartés exprès ; cas dans `test_noms_des_hotes`), doublons entre livres fondus dans `_cartes_invites` (même nom normalisé : favori, puis image, puis plus ancien), ingrédients `liqueur-abricot`, `sirop-peche`, `eau-de-rose`. Jamais essayé sur la vraie installation.
>
> **0.23.0 (28/12/2026)** : onglet Invités (`pages/Invites.svelte`) : liens, QR codes et aperçu (`<iframe src="/invites/apercu">`). `apercu` n'est pas un jeton : `_invite()` l'accepte avec la session du bar et rend `soiree.APERCU` (id 0 : `prix_de` ne garde rien, la commande rend `{"id": 0}`). Ne pas interdire `/invites/` en cadre. `Soiree.svelte` (Au bar) ne garde que les commandes. Jamais essayé sur la vraie installation.
>
> **0.22.0 (28/12/2026)** : carte des invités, prix montré comme un paiement (`CAISSE` dans `src/invites/envies.js`), aubergine, `autres: false` sur l'envie `hotes` (jamais en carte d'ailleurs, `test_les_hotes_jamais_proposes_ailleurs`). Les prix livrés n'entrent en base qu'au premier démarrage. Jamais essayé sur la vraie installation.
>
> **0.21.0 (28/12/2026)** : fruit peint sur l'étiquette des liqueurs (`dessin`, sinon `voir` pour la catégorie liqueurs ; `illustration._dessin`) et rhums nommés. Formulation A de `sonde-comptoir-images-6.ps1` ; la B (dessin qui remplit l'étiquette) fait des fautes d'orthographe, ne pas la reprendre. Jamais essayé depuis Comptoir sur la vraie installation.
>
> **0.20.0 (28/12/2026)** : carte des invités (amis seulement ; pas de version clients, décision du propriétaire). Logique et base dans `app/soiree.py` (`envies_de`, `choisir`, `Soirees`), règles dans `donnees/soiree.yaml`, routes `/invites/<jeton>…` **sans session** et `/api/soiree`, `/api/prix` dans `main.py`. Toute route ajoutée sous `/invites/` doit appeler `_invite()` et entrer dans la liste de `test_les_seules_routes_sans_session_des_invites`. Jetons : `soiree.jeton` (amis, meurt à la fermeture), `soiree_info.tablette`. Prix gardés dans `prix_soiree` (rang 0 affiché, 1 après « Changer de prix »). Écran invité : page à part `frontend/invites.html` + `src/invites/` (rien de l'appli dedans). Bar : `lib/soiree.svelte.js` (relu toutes les 4 s, son), `Soiree.svelte`, `PrixInvites.svelte`. Essais : `tests/test_soiree.py`, `tests/test_ecran_invites.py` (serveur `python -m tools.demo --invites`). Jamais essayé sur la vraie installation.
>
> **0.19.0 (28/12/2026)** : grande bouteille et mignonnettes (`illustration._bouteilles`, volumes par `CL_PAR_UNITE`, `PETITES_MAX` 3). Phrase = formulation A de l'essai du 28/12 (`sonde-comptoir-images-5.ps1`) ; la B (composition imposée) changeait 7 verres sur 10, ne pas la reprendre. `unite` est lue avec les lignes. Jamais essayé depuis Comptoir sur la vraie installation.
>
> **0.18.0 (28/12/2026)** : nom de l'alcool sur l'étiquette (`etiquette` dans `illustration.yaml`, 10 signes au plus, sans accent ni marque ; test dédié). `illustration._phrases` : formulation B de l'essai du 28/12 (étiquette entière 10 sur 10), sauf `haut` qui garde la A (la B lui dessine un pied, 2 sur 2) ; sans étiquette, l'ancienne phrase. L'empreinte ne change pas : les images d'avant restent jusqu'à « Refaire ». Contrôle possible en tranche 3 : qwen2.5vl a bien lu les 20 étiquettes (7 s). Jamais essayé depuis Comptoir sur la vraie installation.
>
> **0.17.0 (28/12/2026)** : images par lots. `Illustrateur` réécrit autour de la table `image_file` (`lot` 0 : depuis une fiche, passe devant ; 1 : lot). `_une()` fait une image et rend `None` (file vide), `""` ou un message de pause. `PCAbsent` (rien n'est parti) et `LiaisonCoupee` (trois fois, puis ratée) gardent un lot en tête de file ; `reprendre()` au démarrage et après chaque demande, `arreter()` avant la fermeture de la base. La ligne quitte `image_file` seulement une fois l'image faite ou ratée. Écrans : `modeChoix` dans `Cocktails.svelte`, prop `choix` de `CarteCocktail`, `connexion/ExtrasImages.svelte`, `lib/images.js`. Reste de la tranche 2 : la plage de nuit et le réveil (la file en base est faite). Jamais essayé sur la vraie installation.
>
> **0.16.0 (28/12/2026)** : Cocktails › Images (`pages/Images.svelte`) : en cours et file (`Illustrateur.file()`, en mémoire), traitées (table `image_traitee`, `le` en secondes depuis 1970, écrite par `_boucle` après chaque image, réussie ou non ; reprise unique des images existantes dans `Base.__init__`). « Depuis ma dernière visite » : `lib/visite.svelte.js`, navigateur de l'appareil (`comptoir.visite`), pause de 30 min ; volontairement pas côté serveur (bar commun : la visite de l'un effacerait celle de l'autre). La tranche 2 mettra la file en base : `file()` est le seul endroit à changer pour cet écran. Tests `test_suivi_*` (`test_illustration.py`, `test_ecran.py`). Jamais essayé sur la vraie installation.
>
> **0.15.0 (27/12/2026)** : ingrédients en tableau sur la fiche, avec le repère du doseur ; même repère sous chaque ligne dans Préparer. Règle dans `frontend/src/lib/doseur.js` (contenances `GROS` 3 cl, `PETIT` 1,5 cl ; pas de 0,75 cl ; « ≈ » si ce n'est pas juste ; vide au-delà d'un quart d'écart ; « verre mesureur » au-delà de 18 cl). Contenances écrites dans le code, pas dans Réglages : un seul doseur au bar. Tests `test_doseur_*` dans `tests/test_ecran.py`. Jamais essayé sur la vraie installation.
>
> **0.14.0 (27/12/2026)** : images des cocktails, tranche 1 sur 4 (à la demande). `illustration.preparer` rend la consigne et l'empreinte (nom, ingrédients, verre, déco ; ni quantités, ni version des règles) ; `images_pc.MoteurPC` (adresse gardée 5 min, secours seulement sur `TransportError`) ; `images_pc.Illustrateur` (un fil, file en mémoire, `ETAT["images"]`). `recette.illustration` = nom du fichier montré, `<empreinte>-<tirage>` : une image refaite change d'adresse. `_relier_illustrations` après chaque import. **Ne jamais écrire une négation dans la consigne sur le cadre ou le verre** (« without a border » fait apparaître un cadre) ; ne pas retoucher la phrase de fin sans un nouvel essai. Restent : file de nuit et réveil (tranche 2), contrôle et image refaite après correction (3), extinction du PC (4), ménage des images que plus aucune recette ne montre. Écran Connexion en tuiles depuis qu'il y a quatre services. Tests : `tests/test_illustration.py`, `test_image_fabriquee_depuis_la_fiche` (à garder en fin de `test_ecran.py` : ses lignes remplissent le Journal). Jamais essayé sur la vraie installation.
>
> **0.13.0 (27/12/2026)** : cœur de favori sur la vignette (`CarteCocktail.svelte`, bouton à côté du lien et jamais dedans, calé par un calque carré de la taille de la vignette) ; `basculerFavori` dans `donnees.svelte.js` (change l'écran d'abord, revient en arrière sur erreur). Cœur à la place de l'étoile pour tous les favoris ; l'étoile = note du livre. Recherche par nom dans Cocktails (`vues.liste.recherche`), règle commune `nomContient` avec Au bar. Tests `test_coeur_*` et `test_recherche_dans_cocktails` dans `tests/test_ecran.py`. Jamais essayé sur la vraie installation.
>
> **0.12.0 (22/12/2026)** : socle 0.18.1. « Nouveau lieu » dans À traiter › Origines : `lieux.situer` (Wikidata : P17, P625, P31, P299), table `lieu_ajoute`, `Lieux.charger` (liste embarquée + ajoutés, même objet partagé avec la tâche de fond), `Lieux.connu(candidat)` (toujours relire le lieu d'un candidat par là). Plusieurs P17 sur un élément : le premier (préféré d'abord) est pris. Pays retrouvé par code ISO (P299), puis `ROYAUMES`, puis nom. Seuls pays, régions et villes s'ajoutent (libellés des P31). Les noms ajoutés ne sont jamais « évoqués » par un titre (`noms_ajoutes`). Choix d'origine au Journal (`origine`, annuleur `_defaire_origine`, verrou `_VERROU_LIEUX`, lieu décidé d'après la base). Test `tests/test_nouveau_lieu.py`. Jamais essayé sur la vraie installation.
>
> **0.11.2 (21/12/2026)** : User-Agent conforme à Wikimedia (`lieux.AGENT`, `ENTETES`), envoyé par requête à Wikidata (essai de la fiche et tâche d'origine). ASCII obligatoire : l'ancien en-tête accentué faisait lever `UnicodeEncodeError` (un `ValueError`, rattrapé par `travail.py`) : la recherche d'origine n'a sans doute jamais abouti (rien n'est mis en cache sur erreur : ces recettes seront cherchées). Jamais essayé sur la vraie installation.
>
> **0.11.1 (21/12/2026)** : boutons à bascule du socle 0.17.9 (choisi = fond plein prune, pas choisi = pourtour prune) ; `button.svelte` recopié ; lignes « Par lieu » en `data-selection="propre"`. Jamais essayé sur la vraie installation.
>
> **0.11.0 (20/12/2026)** : charte commune 0.17 (socle 0.17.3) : rail, À traiter, Réglages par blocs, Connexion avec la fiche « Livres », Journal commun (`app/journal.py`, signé), prune `#974e89`. Écran principal : Au bar. Routes ajoutées : `GET /api/livres/{id}/perte`, `POST /api/livres/{id}/reimporter`. Tâche `reprise-du-journal`. 208 tests. Détail dans `CHANGELOG.md`. Jamais essayé sur la vraie installation (voir la liste du changelog).

> **0.8.4 (12 décembre 2026)** : garde du socle 0.12.5, une adresse `/api`, `/ha`, `/externe` inconnue répond 404 (audit « 20 signes »). Jamais essayé sur la vraie installation.

## État (19/12/2026) — 0.10.0 : listes repliables (socle 0.15.0). `Repliable.svelte` copié du socle (ne pas le modifier ici) ; Au bar, Lieux, Conseils et Réglages y rangent leurs listes (replié au-delà de 5, aucune mémoire). Détail dans `CHANGELOG.md`. Jamais essayé sur la vraie installation : l'affichage sur PC et iPhone réels.

## État (13/12/2026) — 0.9.0 : contrat 4, « À traiter » lu par l'Anneau (socle 0.14.0, `app/maison.py` 0.12.0, copies signées non retouchées). `A_TRAITER = maison.monter_a_traiter(...)` après `monter_services` dans `main.py` ; `_tuiles_a_traiter()` réutilise `_elements_a_traiter()` / `_tuiles_de()` de l'écran (ids `recette`, `ingredient`, `origine`, `evoque`, lien `#/a-traiter`). Le middleware `oublier_a_traiter` appelle `A_TRAITER.oublier()` après toute écriture `/api/` (POST, PUT, DELETE) ; les questions que la tâche de fond (origines, lieux évoqués) ajoute seule n'apparaissent à l'Anneau qu'au bout du calcul gardé (60 s). Écran : `AllerALaTuile` dans `pages/ATraiter.svelte`. Tests : `tests/test_a_traiter_anneau.py`, `test_ecran.py::test_a_traiter_ouvert_sur_une_tuile`. Jamais essayé sur la vraie installation.

## État (23/11/2026) — 0.8.3 : listes déroulantes lisibles en sombre (`frontend/src/app.css`, bloc « Listes déroulantes (socle 0.12.2) » : `select option, select optgroup` aux couleurs `--popover`). Jamais essayé sur la vraie installation.

## État (22/11/2026) — 0.8.2 : barre d'onglets collée en bas sur iPhone (`App.svelte`, classes du socle 0.12.1 : `fixed inset-x-0 bottom-0 … pb-[calc(0.375rem+env(safe-area-inset-bottom))]`, `md:right-auto md:justify-start`). Jamais essayé sur la vraie installation.

## État (20/11/2026)
- **0.8.1 (20/11/2026)** : copies communes du socle 0.11.1 (titre « Pour le relier » quand le réglage est dans l'appli).
- **0.8.0** (20/11/2026) : fiches « Connexion » communes (contrat 3, socle 0.11.0) : `SERVICES` dans `main.py` (section « fiches Connexion » : `wikidata`, `mistral`, textes communs dans `TEXTES_SOURCES`), `maison.monter_services` après la garde, écran `$lib/services/Services.svelte` (commun, signé : ne pas le retoucher ici, `python3 tools/diffuser_maison.py ../comptoir` depuis le socle). `ANNEAU_CLE` (facultative) ouvre les seules fiches à l'Anneau. Ancienne `GET /api/sources` et `POST /api/sources/{nom}/verifier` à retirer en 0.9.0. Les livres EPUB restent dans Réglages (dossier de données), pas dans Connexion. **Jamais essayé sur la vraie installation.**

## État (18/11/2026)
- **0.7.0** (18/11/2026) : santé des tâches de fond (socle 0.9.0, `app/maison.py` copie signée non retouchée).
  Tâches dans `maison.TACHES` : `origine-wikidata` (régulière 60 s) et `purge-corbeille` (régulière 3 600 s), déclarées par
  `Travail.demarrer` (rien quand `travail_auto` est coupé) ; `import-livre` (à la demande, route d'import) ; `copie-des-bases`
  (régulière 86 400 s, `maison.planifier_copie` lancée dans `cycle`, annulée à l'arrêt). Copie de `comptoir.db` à 02:10 heure
  de Paris dans `<data>/copies` (`comptoir-derniere.db`, `copie.json`). `/health` ajoute `version_socle`, `taches`, `copie_base`
  (messages seulement avec `MAISON_JETON` ou une session). Un seul worker uvicorn. Tests : `tests/test_sante.py`.
  Jamais essayé sur la vraie installation (ni la copie de nuit, ni une restauration depuis la copie).

## État (16/11/2026)
- **0.6.0** (16/11/2026) : chantier B (réglages dans l'appli, sauvegarde, restauration) et anciens noms retirés.
  - réglage d'usage : `recherche_web` (oui/non, défaut oui), `maison.Reglages` sur `<data>/reglages.json` ; défauts et reprise dans `app/config.py` (`REGLAGES`, `REPRISES`, `EXCLUS_SAUVEGARDE`) ; repris de `COMPTOIR_RECHERCHE_WEB` au premier démarrage seulement (ligne « Réglage » au journal), ensuite la variable n'est plus lue. La tâche de fond (`travail.py`) et Connexion lisent le réglage à chaque fois : un changement s'applique tout de suite ;
  - routes (`app/main.py`, section « réglages d'usage ») : `GET/PUT /api/reglages` (session ; mauvais type ou clé inconnue → 400), `GET /externe/sauvegarde` (jeton commun seul ; `MAISON_JETON` vide → 404 ; mauvais jeton → 401), `GET /api/restaurer` (dates), `GET /api/restaurer?le=AAAA-MM-JJ` (différences), `POST /api/restaurer` (applique, ligne « Réglages restaurés » au journal). Anneau injoignable → 503 ; rien chez l'Anneau → 404 ; le faux Anneau des tests et de la démo passe par `ETAT["lire_anneau"]` ;
  - écran : tuiles « Réglages » et « Restaurer les réglages » en tête de `pages/Reglages.svelte` ; Connexion (`Services.svelte`, jusqu'à 0.7.0) renvoyait vers Réglages pour Wikidata ;
  - nettoyage : `maison.mot_de_passe()` sans ancien nom ; `COMPTOIR_PASSWORD` et `COMPTOIR_RECHERCHE_WEB` retirés du compose ; `MAISON_JETON` ajouté (il faut maintenant le donner au conteneur pour la sauvegarde) ;
  - variables lues : `MAISON_PASSWORD`, `MAISON_JETON` (et `MAISON_JETON_ANCIEN`, `MAISON_ANNEAU_URL` par le module), `COMPTOIR_MISTRAL_CLE`, `COMPTOIR_RECHERCHE_WEB` (premier démarrage seulement), et les techniques `COMPTOIR_DATA`, `COMPTOIR_PORT`, `COMPTOIR_MISTRAL_URL`, `COMPTOIR_MISTRAL_MODELE` (hors stack) ;
  - **déploiement en deux temps** : d'abord la nouvelle image avec la stack actuelle (les réglages sont repris des anciennes variables au premier démarrage), vérifier Réglages, puis la nouvelle stack sans les anciennes lignes (`COMPTOIR_PASSWORD`, `COMPTOIR_RECHERCHE_WEB`) et avec `MAISON_JETON` ;
  - attention : la 0.6 ne lit plus `COMPTOIR_PASSWORD` ; si `MAISON_PASSWORD` n'est pas encore dans le conteneur Comptoir, elle ne démarre pas ;
  - **jamais essayé sur la vraie installation** (ni la reprise, ni la collecte par l'Anneau, ni la restauration).
- **0.5.0** (16/11/2026) : variable commune (module `app/maison.py`, copie du socle : ne pas le modifier ici, `python tools/diffuser_maison.py ../comptoir` depuis le socle ; contrat 2 depuis la 0.6). `config.charger` lisait `MAISON_PASSWORD`, repli sur l'ancien nom (retiré en 0.6). Ni jeton entre applis, ni adresse d'une autre appli, ni lecture seule (Comptoir n'écrit chez aucun service). Jamais essayé sur la vraie installation : les nouvelles variables ne sont pas encore dans la stack.
- **0.4.1** : rattachement des ingrédients guidé par le premier mot (`TETES` dans `ingredients.py`) ; 233 nœuds ; Mon bar sans doublon pour les familles sans variante.
- **0.4.0** : verres (1 à 50) ou litres (0,1 à 20) — `Portions.svelte`, `volumeVerre` et `dose` dans `donnees.svelte.js` ; Préparer reçoit `?verres=` ou `?litres=`.
- **0.3.1** : toutes les listes de noms de A à Z (`cle_alpha` dans `main.py`, `localeCompare('fr')` côté écran).
- **0.3.0** : carte zoomable (d3-zoom), retour qui garde le lieu choisi et la position (`vues` dans `donnees.svelte.js`, positions par adresse dans `App.svelte`), pastilles faisable / favori.
- **0.2.3** : variantes entre parenthèses rattachées au nom, rubriques mises en titre, conseils jamais lus comme recettes, chiffres romains. Le conseil « ordre de préparation » de l'essai est vide dans l'EPUB lui-même (Scriptorium n'a gardé que les numéros de la liste).
- **0.2.1** : la note en étoiles mise en titre par le livre ne remplace plus le nom (318 recettes touchées dans l'essai) ; corbeille : « Effacer maintenant », « Réimporter à neuf ». Un livre importé avant se relit ainsi : le redéposer et choisir « Réimporter à neuf » (0.2.2 : plus besoin de le supprimer d'abord).
- **0.2.0** : réglé sur un vrai livre (2 978 recettes, deux colonnes) ; onglet **Conseils** dans Cocktails ; rubriques et étoiles du livre sur la fiche ; écran **Connexion** des services ; 43 tests.
  - sonde : `sonde.py` hors dépôt, sur le livre réel, qui n'entre **jamais** dans le dépôt ; les cas rencontrés sont refaits en inventé dans `tools/fabrique.py` (`livre_deux_colonnes`) ;
  - restent 195 lignes sans ingrédient reconnu sur 13 338 (vraies absences de l'arbre : liqueur de yaourt, sève de bouleau, mascarpone…), 42 recettes sans préparation trouvée, une poignée de recettes lues comme des conseils puis écartées.
- **0.1.1** : icône de Comptoir.
- **0.1.0, temps 1 du dossier** (`docs/dossier.md`) : l'appli pour la maison.
  - import d'EPUB déposés dans Réglages (refus clair d'un livre protégé par DRM, d'un doublon ; un livre en corbeille se restaure au lieu de se réimporter) ;
  - découpage par règles (titre, lignes d'ingrédients, préparation, chapeau), indice de confiance, recettes douteuses dans À traiter ;
  - **page du livre papier** lue dans les repères EPUB 3 (`epub:type="pagebreak"`), « p. 42 » ou « p. 42-43 », rien sans repères ; le « p. 42 » visible de Scriptorium est retiré du texte ;
  - photo du livre reprise en vignette WebP ;
  - arbre des ingrédients (`app/donnees/ingredients.yaml`, 164 nœuds), familles avec précision, équivalences, « toujours là », produits frais ;
  - faisables, « il manque 1 ou 2 », bouteille qui débloque le plus ; favoris ; filtres sans alcool et spiritueux ;
  - lieux évoqués par règles (`app/donnees/lieux.yaml`, 129 lieux, formes ambiguës vers À traiter), origine écrite dans le livre, origine lue dans Wikidata par la tâche de fond (lecture seule, une fois par recette) ; liste pays › région › ville et carte du monde embarquée ;
  - Mistral sur un clic pour relire une recette (texte de la recette seul, proposition validée à la main) ;
  - mode Préparer : plein écran, verres, étape par étape, ingrédients à cocher, écran gardé allumé ;
  - supprimer un livre : corbeille de 30 jours, restauration à l'identique, effacement par la tâche de fond ; le bar ne bouge pas ;
  - journal avec Annuler (corrections, rattachements, recettes écartées) ;
  - tests : 36 (serveur, faux Wikidata, faux Mistral, écran sur PC et iPhone par `tools/demo.py`).
- **Essayé sur la vraie installation (15/11/2026)** : 0.4.1 déployée sur le NAS, livre d'essai réimporté à neuf par l'interface, tuile dans l'Anneau, Wikidata et Mistral vérifiés depuis l'écran Connexion.
- **Jamais essayé sur la vraie installation** :
  - les conseils d'un livre complet : l'essai n'en a que neuf (glace, rolling, filtration fine, pilonnage…) ;
  - la tablette du bar, le HTTPS (écran allumé en mode Préparer), le zoom de la carte en pinçant.

## Prochaine étape
1. Quand le livre complet est scanné : le réimporter à neuf, relire les Conseils (thèmes, passages manquants ou en trop) et rattacher les ingrédients inconnus dans À traiter.
2. HTTPS par Tailscale Serve, puis essai sur la tablette du bar.
3. Temps 2 (carte des invités) après un nouveau passage au conseil. La liste à jour est dans Atlas (`reste_a_faire` de Comptoir).

## Pièges
- **Fiches « Connexion »** : le registre `SERVICES` vit au niveau du module et garde le dernier essai 30 s ; les tests le vident dans `fabriquer_client` (`main.SERVICES._dernier.clear()`). Wikidata « Pas relié » montre « Pour le relier, dans la stack : Réglages › … » (libellé de la fiche commune) alors que c'est un réglage de l'appli.
- **Écran allumé** : l'API Wake Lock ne marche qu'en HTTPS. Ouvert en http par Tailscale, le mode Préparer le dit, et l'écran peut se mettre en veille. Pour la tablette : adresse Tailscale Serve en HTTPS (comme la caméra de Scriptorium).
- Dépôt public : aucun livre, aucune recette réelle, aucune valeur réelle. Les livres de test sont inventés.
- Le format des repères de page est celui que Scriptorium écrit depuis sa 0.2.2 : s'il change, les pages disparaissent ici (test `test_import_et_pages_du_livre_papier`).
- La carte du monde (world-atlas 110 m) a des pays sans identifiant : la boucle est indexée par le rang, pas par l'identifiant.
- `/health` est public et ne rend que des nombres (faisables, à traiter) pour la tuile de l'Anneau.
- `/externe/…` n'est pas gardé par la session (le middleware ne garde que `/api/…`) : chaque route `/externe/` vérifie elle-même le jeton commun.
- Un nouveau réglage d'usage : l'ajouter dans `REGLAGES` (le type de la valeur par défaut fixe son type), son nom dans `NOMS_REGLAGES` (`main.py`), son champ dans la tuile Réglages ; jamais un secret (la clé Mistral reste dans la stack).
- **Conseils** : un passage sans recette est gardé s'il a 200 caractères de texte et au moins un paragraphe de 120 ; même titre ailleurs dans le livre → le plus complet ; une section à rubriques (« VERRE : ») est une recette mal lue, jamais un conseil. Un « Conseil du barman » démarre toujours son propre passage (sinon il est avalé par l'encadré précédent).
- **Deux colonnes** : l'appariement quantités / noms ne se fait que si les deux nombres concordent ; sinon rien n'est recollé et la recette part dans À traiter.
- **Faux titres** : un titre sans lettre n'est jamais un nom de recette (`sans_faux_titres`). La note sous un nom est une note ; seule, elle ouvre une recette « Sans nom » (À traiter), sinon deux recettes se fondent.
- **Carte** : le zoom se lit après la fin de son animation (250 à 450 ms) ; un test qui le compare doit attendre.
- **Litres** : le volume d'un verre ne compte que les lignes avec une quantité et une unité de volume (cl, shot, cuillères, trait, goutte…) ; une recette faite surtout de « compléter avec… » donne un verre trop petit, donc trop de verres pour un litre.
- **Rattachement** : le premier mot du nom (liqueur, crème, sirop, soda, jus…) fixe la catégorie permise (`TETES`). Un alias exact passe toujours ; un alias qui commence par ce mot aussi, sauf s'il n'est que ce mot (« crème » ne prend pas « crème de fraise »). Ajouter un alias exact quand une crème est un produit laitier ou un jus (crème de noix de coco).
- Navigation à six entrées (plafond du socle) : les Conseils sont un onglet de Cocktails, pas une entrée de plus.

## Décisions tranchées
Voir `docs/dossier.md` (v0.4) : temps 1 sans carte des invités ni allergènes (temps 2, nouveau conseil), corbeille de 30 jours, rien n'est inventé pour un livre sans repères de page.
