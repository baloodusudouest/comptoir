# Journal des versions

## 0.35.0 — 2 janvier 2027 (trier les images douteuses)
### Demande du propriétaire
- 355 images douteuses dans À traiter, presque toutes pour « 3 bouteilles au lieu de 2 » : les trier soi-même, par lot.
### Cause
- L'IA compte une bouteille de trop dès qu'il y a une mignonnette. Les quatre images regardées à l'œil avaient leurs deux bouteilles et les bonnes étiquettes.
### Contrôle
- Une bouteille de plus n'est plus un défaut quand l'image devait en montrer au moins deux. Deux de trop, une de moins, ou une seule demandée : toujours signalé. En contrepartie, une vraie troisième bouteille passe sans être vue.
### Écran
- À traiter › Images douteuses devient une grille : cocher les images, la page ou toute la liste, puis Garder, Refaire ou Retirer d'un coup. Un filtre par défaut met à part celles dont le seul reproche est une bouteille de trop.
- Jamais essayé sur la vraie installation.

## 0.34.0 — 30 décembre 2026 (l'heure de Douze points)
### Demande du propriétaire
- Reprendre dans Comptoir l'heure de la soirée écrite dans Douze points, et y mettre ses invités de deux heures avant l'heure prévue au lendemain 3 h du matin.
### Fonctionnement
- Deux heures avant l'heure prévue, la carte des invités s'ouvre toute seule, avec les invités de Douze points dans « Qui est là ». À 3 h, elle ferme ; si un séjour la garde ouverte, seuls les invités de Douze points s'en vont.
- Déjà ouverte : les invités s'ajoutent à l'heure dite, pas avant. Un invité ajouté pendant la soirée entre dans les deux minutes. Une heure changée dans Douze points est suivie.
- Fermée à la main, elle ne se rouvre pas. Une personne retirée au bar ne revient pas de la soirée. Douze points muet : personne ne part avant 3 h.
- Sans heure dans Douze points : comme avant, invités toute la journée, sans ouverture automatique. Les soirées « test » restent ignorées.
### Écran
- Au bar et Invités annoncent la soirée Douze points à venir : son heure, et quand ses invités arrivent.
- Connexion : « Laisser Home Assistant ouvrir la soirée » devient « Ouvrir la soirée toute seule » (même réglage, il vaut aussi pour Douze points).
- Jamais essayé sur la vraie installation.

## 0.33.0 — 29 décembre 2026 (la carte des invités, plus rapide)
### Demande du propriétaire
- L'écran « On rince les verres… » revenait trop souvent, et chaque clic faisait attendre.
### Cause
- À chaque clic d'un invité, Comptoir relisait toute la collection et recalculait tout ce que le bar permet ; à l'ouverture, deux fois.
### Vitesse
- Le calcul est gardé tant que ni le bar, ni les livres, ni les favoris ne changent, et préparé au démarrage et à l'ouverture d'une soirée. Essai à 3000 cocktails : 3 à 5 ms par clic au lieu de 98.
- Les cocktails de chaque envie sont lus d'avance pendant que l'invité choisit : la liste s'affiche sans écran d'attente.
- L'état du bar est demandé dès l'ouverture, sans attendre le reste de la page. Page rechargée : le dernier écran revient tout de suite, puis se met à jour.
- Le téléphone garde les fichiers de la page et les polices au lieu de les redemander.
- La tuile de l'Anneau et « Mon bar » profitent du même calcul gardé.
- Jamais essayé sur la vraie installation.

## 0.32.0 — 29 décembre 2026 (les bouteilles qui débloquent le plus)
### Demande du propriétaire
- Au bar : montrer les 3 bouteilles qui permettent le plus de cocktails, et déplier la liste pour en voir 12 de plus.
### Écran
- « En voir 12 de plus » sous les trois premières, puis « Replier ». Sur iPhone, un nom long ne dépasse plus du cadre.
### Corrigé
- Le compte ne regardait que l'ingrédient écrit dans la recette. Une variante compte maintenant aussi pour sa famille (un rhum blanc sert aux recettes qui demandent « rhum »), et une équivalence validée compte aussi. Le nombre annoncé est celui des cocktails vraiment gagnés avec cette seule bouteille.
- Un ingrédient qui n'apporte rien de plus qu'un autre mieux placé n'est plus proposé.
- Jamais essayé sur la vraie installation.

## 0.31.0 — 29 décembre 2026 (le ticket sort de la caisse)
### Demande du propriétaire
- À la caisse, le ticket doit sortir de la machine, être détaché, puis affiché en grand.
### Carte des invités
- Le prix tiré, le ticket s'imprime par la fente du haut de la caisse, se détache tout seul, puis grandit jusqu'à sa place habituelle. L'écran d'arrivée ne change pas.
- « Refuser » : l'ancien ticket s'en va, la caisse en imprime un autre, en plus rapide.
- Un cocktail déjà tiré montre son ticket sans refaire la scène. Avec « Réduire les animations », le ticket est là tout de suite.
- Jamais essayé sur la vraie installation.

## 0.30.1 — 29 décembre 2026 (confirmation qui restait)
### Corrigé
- Cocktails › Images : après un contrôle, « 1 image à contrôler » restait affiché sous « Aucune image à contrôler ». La confirmation dit maintenant « 1 image envoyée au contrôle » et s'efface quand le PC a fini.
- Jamais essayé sur la vraie installation.

## 0.30.0 — 29 décembre 2026 (l'IA attend la fin de la soirée Douze points)
### Demande du propriétaire
- Pendant une soirée Douze points, l'écran de la télé est dessiné par le même PC : Comptoir ne lui demande plus ni image, ni contrôle.
### Fonctionnement
- Avant chaque image et chaque contrôle, Comptoir demande à Douze points (1.60.0 ou plus) si une soirée se joue. Oui : la file se met en pause et le dit dans Cocktails › Images ; elle repart seule dans la minute qui suit la fin. Rien n'est perdu.
- Une image déjà partie va au bout. Douze points muet : la dernière réponse vaut dix minutes, puis la file continue.
- La relecture d'une recette par Mistral n'utilise pas le PC : elle reste possible.
- Jamais essayé sur la vraie installation.

## 0.29.0 — 28 décembre 2026 (lancer le PC depuis Images)
### Demande du propriétaire
- Dans Cocktails › Images : lancer la génération quand le PC est allumé, 10 par 10 ou tout, dans l'ordre déjà choisi ; refaire les images peintes par une ancienne version ; contrôler les images.
### Écran
- « Lancer le PC » dit si le PC est prêt, et ce qu'il y a à faire, avec la durée. PC éteint : ce qui est lancé attend son retour.
- Générer : favoris, puis faisables avec le bar du moment, puis les autres. Une recette encore à vérifier attend sa validation. Le même cocktail dans deux livres n'est peint qu'une fois.
- Refaire les anciennes : seulement celles qui changeraient, parce que les règles se sont améliorées ou que la recette a été corrigée. L'ancienne reste montrée jusqu'à la nouvelle.
### Contrôle
- L'IA du PC regarde chaque image sans connaître la recette : mots des étiquettes, nombre de bouteilles, couleur de la boisson. Le cadre blanc est mesuré. La forme du verre n'est pas jugée.
- Une image ratée est refaite une fois. Encore ratée : elle est cachée et attend dans À traiter, nouvelle tuile « Images douteuses » (Garder, Refaire, Retirer).
- Le contrôle attend que la carte graphique soit libre, puis finit toutes les images avant d'en refaire.
### À régler
- `COMPTOIR_OLLAMA_URL` (et `COMPTOIR_OLLAMA_URL_SECOURS`) dans la stack ; sur le PC, le modèle `qwen2.5vl:7b`. Sans adresse : pas de bouton « Contrôler ».
- Jamais essayé sur la vraie installation.

## 0.28.0 — 28 décembre 2026 (qui est là, et les anecdotes)
### Demande du propriétaire
- Dire qui est présent à l'ouverture d'une soirée, d'après Registre et Douze points ; l'invité choisit sa photo en ouvrant le lien.
- Sur le ticket : un gage, puis une anecdote, puis une carte postale si les deux sont refusés. L'anecdote s'écrit dans l'application et nourrit les pépites de carnet, donc La Récidive.
### Les présents
- À l'ouverture, Comptoir propose les personnes en séjour (Registre 0.16.0) et les invités de la soirée du jour (Douze points 1.57.0). On ajoute ou on retire à la main, d'après carnet. Une appli en panne n'empêche pas d'ouvrir.
- L'invité touche sa photo (Immich) ou son initiale. Il ne voit que les prénoms des présents. Son téléphone s'en souvient ; la tablette redemande à chaque ami.
### Les anecdotes
- 24 sujets, chacun relié à une rubrique de carnet, à la place des anciennes confidences. Ils se modifient dans Réglages. 160 signes au plus, et le ticket prévient : « elle peut finir dans La Récidive, notre journal ».
- Nouvelle tuile « Anecdotes des invités » dans À traiter : relire, corriger, ranger dans carnet ou jeter. Rien ne part tout seul.
- « Me taper les hôtes » reste en actes : deux gages, puis la carte postale.
### À régler
- `COMPTOIR_IMMICH_CLE` dans la stack pour les portraits (clé de lecture commune). Les autres adresses ont un défaut.
- Jamais essayé sur la vraie installation.

## 0.27.1 — 28 décembre 2026 (des pages, et la vitesse)
### Demande du propriétaire
- L'application est lente : ne plus charger 3000 cocktails sur une seule page.
### Écrans
- Cocktails, Au bar et Par lieu montrent 60 cocktails par page. Le choix de page donne le premier nom de chacune, pour sauter à une lettre. La recherche et les filtres portent toujours sur toute la collection.
- La page est gardée au retour d'une fiche ; un filtre ramène à la première.
### Vitesse
- Le tri de la liste relisait toute la liste à chaque comparaison. Essai à 3000 cocktails, processeur quatre fois ralenti : ouvrir Cocktails passe de 15 s à 0,5 s, effacer une recherche de 11 s à 0,2 s.
- La liste des recettes part comprimée : 61 Ko au lieu de 766.
- Jamais essayé sur la vraie installation.

## 0.27.0 — 28 décembre 2026 (la caisse tire le prix)
### Demande du propriétaire
- Dire à l'invité pourquoi un cocktail est dans « Voyager sans bouger » et dans « Passer un bon moment ».
- Ne plus montrer le prix sur les cartes : le tirer au sort une fois le cocktail choisi.
### La caisse
- Le prix apparaît quand l'invité choisit son cocktail : la caisse s'emballe deux secondes, puis le ticket sort. Deux amis qui prennent le même cocktail n'ont plus le même prix.
- « Rejouer », une fois. Toujours pas ? Un coupon à détacher du ticket remplace le gage : envoyer une carte postale au bar.
- Sur un téléphone, revenir en arrière ne donne pas un autre prix. Un appareil qui demande moins d'animations a son ticket tout de suite.
### Carte des invités
- Voyager sans bouger : « Destination : Cuba » sous chaque cocktail, et une carte d'embarquement sur le ticket (départ : canapé). Le lieu que le nom évoque passe avant celui où le cocktail a été créé ; le ticket dit lequel des deux.
- Passer un bon moment : « Coup de cœur du bar » pour un favori, sinon le nombre d'étoiles donné par le livre.
- Ces mentions suivent la carte quand elle est proposée dans une autre envie.
- Jamais essayé sur la vraie installation.

## 0.26.0 — 28 décembre 2026 (prévenu à chaque commande)
### Demande du propriétaire
- Recevoir une notification quand un invité commande, la retrouver dans À traiter, ouvrir le cocktail et appuyer sur Prêt.
- Ouvrir la soirée toute seule quand il y a une soirée Douze points ou des invités à la maison.
### Commandes des invités
- Nouvelle tuile « Commandes des invités » dans À traiter, la première, lue aussi par l'Anneau. Elle ouvre la liste ; « Ouvrir le cocktail » montre la recette avec le prénom et le prix.
- « Prêt » remplace « Servi » : sur la commande, sur le cocktail et à la dernière étape de Préparer. Le téléphone de l'ami affiche « Ton verre est prêt », et la commande quitte À traiter.
### Home Assistant
- Une notification par commande, retirée quand le verre est prêt, la commande annulée ou la soirée fermée. Home Assistant en panne : la commande arrive quand même au bar.
- Home Assistant peut ouvrir la soirée. Des invités dorment à la maison : de 11 h le jour de l'arrivée à 3 h le lendemain du départ, sans coupure et avec le même lien ; les prix changent chaque jour. Soirée Douze points : jusqu'à 3 h du matin.
- Fermée à la main, elle ne se rouvre pas avant le lendemain. À couper dans Connexion › Home Assistant.
- À régler : `COMPTOIR_HA_URL` et `COMPTOIR_HA_CLE` dans la stack, et le paquet Home Assistant `medias/comptoir.yaml` (gardé hors de ce dépôt). Sans clé, rien ne change.
- Jamais essayé sur la vraie installation.

## 0.25.0 — 28 décembre 2026 (le logo du bar)
### Demande du propriétaire
- Mettre le logo du bar à l'accueil des invités, et en haut du ticket sans carré autour.
### Carte des invités
- Réglages › Carte des invités › Logo du bar : une image PNG, JPEG ou WebP (10 Mo au plus). Au fond transparent, elle se pose directement sur le ticket, à la place du nom.
- À l'accueil, le logo est sur une petite enseigne jaune. Sans logo, rien ne change.
### Serveur
- L'image est réécrite en PNG et ses marges transparentes sont coupées ; un SVG est refusé. Elle vit dans le dossier de données (`logo-invites.png`), pas dans la sauvegarde des réglages de l'Anneau.
- Jamais essayé sur la vraie installation.

## 0.24.0 — 28 décembre 2026 (coups de cœur et noms coquins)
### Demande du propriétaire
- Reconnaître plus de cocktails coquins dans les livres déjà importés, d'après deux listes de noms.
- Sur les huit cocktails : quatre coups de cœur avec un cœur, deux autres faisables, deux d'autres envies.
### Carte des invités
- Les coups de cœur sont les favoris de Comptoir. S'il en manque, d'autres cocktails de l'envie complètent la page, et l'inverse.
- « Me taper les hôtes » reconnaît beaucoup plus de mots : nipple, screw, navel, stocking, blow job, wallbanger, cupid, valentine… Rien à réimporter : le nom est relu à chaque fois.
- Des mots trop larges restent dehors (butter, virgin, cowboy, hot, slow…) pour ne pas y mettre un Virgin Mojito. Un Screwdriver y entre, pour le jeu de mots.
- Le même cocktail présent dans deux livres ne donne plus qu'une carte.
### Bar
- Trois ingrédients de plus : liqueur d'abricot, sirop de pêche, eau de rose (elle était lue comme du vin rosé). Ils valent pour les prochains imports.
- Jamais essayé sur la vraie installation : le nombre de cocktails reconnus dans les vrais livres.

## 0.23.0 — 28 décembre 2026 (l'onglet Invités)
### Demande du propriétaire
- Un onglet pour voir la carte comme un invité et partager son lien. L'invité, lui, n'a que sa page, sans menu.
### Écrans
- Nouvel onglet « Invités » : ouvrir ou fermer la soirée, QR codes et liens (Partager quand l'appareil le permet, Copier le lien), et aperçu de la carte en taille téléphone ou tablette.
- L'aperçu est la vraie page des invités ; il marche soirée fermée, et accepter un prix n'y commande rien.
- Au bar garde les commandes ; les QR codes passent dans l'onglet Invités.
### Serveur
- `/invites/apercu` : ouvert par la session de Comptoir seulement, il ne garde ni prix ni commande.
- Jamais essayé sur la vraie installation : le partage depuis l'iPhone (il demande l'adresse en HTTPS), l'aperçu dans le cadre de l'Anneau.

## 0.22.0 — 28 décembre 2026 (on paie en gages, et ça se voit)
### Demandes du propriétaire
- Carte des invités : dire clairement que le prix est un gage, avec une caisse enregistreuse.
- Une aubergine pour « Me taper les hôtes », et cette envie ne doit jamais être proposée sur les autres écrans.
### Invités
- Accueil : « Ici, zéro euro : on paie en gages », avec deux exemples. Sous chaque cocktail, une caisse et « Prix à payer ». Ticket : total 0,00 €, puis le gage dû à la place.
- « Me taper les hôtes » et ses prix olé olé n'apparaissent que si on touche cette envie. Un cocktail au nom coquin peut encore sortir ailleurs pour une autre raison (favori, dessert…), avec un prix ordinaire.
- Deux prix livrés réécrits : chanson avec ta pire voix, déboutonner un bouton. Si la 0.20.0 ou la 0.21.0 a déjà démarré : Réglages › « Remettre les prix livrés ».
- Jamais essayé sur la vraie installation : la carte avec de vrais livres, un téléphone, la tablette.

## 0.21.0 — 28 décembre 2026 (le fruit sur les liqueurs, et le bon rhum)
### Demandes du propriétaire
- Faire la différence entre rhum blanc et rhum brun.
- Peindre le fruit sur l'étiquette des liqueurs.
### Images
- Étiquettes RHUM BLANC, RHUM AMBRE, RHUM BRUN, RHUM VIEUX, RHUM EPICE ; un cocktail à deux rhums montre les deux bouteilles.
- Liqueurs : un petit dessin sous le mot (pêche, cassis, orange, amandes, grains de café…), sur la grande bouteille comme sur les mignonnettes. Aussi sur le kirsch, la poire et la mirabelle.
- Essai sur le PC : tous les mots justes avec le petit dessin. Le grand dessin est écarté : il a fait écrire « VOKA » et « PROSECCCO ».
- Les images déjà faites changent avec « Refaire ».
### Serveur
- `dessin` dans `donnees/illustration.yaml` ; règles en version 4. Rien d'autre ne change.
- Jamais essayé sur la vraie installation : l'image demandée depuis Comptoir (l'essai du PC employait les mêmes phrases).

## 0.20.0 — 28 décembre 2026 (la carte des invités)
### Demande du propriétaire
- Une carte pour les amis : ils touchent une envie, voient des cocktails faisables, paient d'un prix pour rire, et le bar reçoit la commande.
### Invités (tablette du bar, ou téléphone par QR code)
- « Ce soir, j'ai envie de… » : huit envies. Une envie dont aucun cocktail n'est faisable n'est pas montrée.
- Huit cocktails : six de l'envie, deux d'ailleurs avec le pictogramme de leur envie. « Autres idées » montre la suite.
- Seulement ce que le bar peut faire maintenant ; jamais une recette encore « à vérifier ». Image fabriquée par le PC, sinon le pictogramme de l'envie ; les photos et les textes des livres ne sortent pas.
- Le prix est tiré au sort, fixe pendant la soirée, et se change une fois. « Me taper les hôtes » a ses propres prix, olé olé.
- « Me bourrer la gueule » : les plus forts d'abord, avec le titre estimé et un verre d'eau au ticket. Après trois commandes d'un même téléphone, une pause est conseillée et une carte sans alcool est proposée.
- Le téléphone suit sa commande. La tablette revient toute seule à l'accueil.
### Bar
- Au bar › Soirée : ouvrir, fermer, QR codes, commandes (Préparer, Servi, Annuler). Une pastille et un petit son préviennent, sur tous les écrans.
- Réglages › Carte des invités : prix à ajouter ou retirer, nom du bar sur le ticket, adresse mise dans le QR code.
### Serveur
- Lien `/invites/<jeton>`, sans mot de passe : il n'ouvre que la carte, les images et la commande. Un test vérifie que toutes les autres routes le refusent. Le lien des amis meurt avec la soirée (12 heures au plus) ; celui de la tablette reste valable et se remplace.
- Une commande à la fois par téléphone, vingt en attente au plus. Soirées et prénoms effacés au bout de trente jours.
- Règles dans `donnees/soiree.yaml` (envies, mots, degrés moyens, prix livrés). Les titres d'alcool sont des estimations. Aucune variable de stack nouvelle.
- Jamais essayé sur la vraie installation : la carte avec de vrais livres, un téléphone sur le Wi-Fi de la maison, la tablette, le son.

## 0.19.0 — 28 décembre 2026 (une grande bouteille et des mignonnettes)
### Demande du propriétaire
- Quand un cocktail a plusieurs alcools : une grande bouteille pour le principal, des mignonnettes à côté pour les autres, chacune avec son nom.
### Images
- La grande bouteille est celle de l'alcool versé en plus grande quantité ; à égalité, le spiritueux.
- Trois mignonnettes au plus, les plus versées. Deux alcools du même nom (deux rhums) ne font qu'une bouteille.
- Avec des mignonnettes, deux fruits ou garnitures au plus sur la table, pour garder de la place.
- Vingt alcools de plus ont une étiquette (sureau, falernum, gingembre, vermouth…).
- Essai sur le PC : 56 mots justes sur 56, jusqu'à quatre bouteilles. Un verre haut sur deux a encore été dessiné avec un pied.
- Un seul alcool : rien ne change. Les images déjà faites changent avec « Refaire ».
### Serveur
- Cocktails › Images : le nombre d'images traitées pouvait être en retard d'une image sur la file ; corrigé.
- Règles en version 3. L'empreinte ne change pas : corriger une quantité ne refait pas l'image, même si la grande bouteille devrait changer.
- Jamais essayé sur la vraie installation : l'image demandée depuis Comptoir (l'essai du PC employait les mêmes phrases).

## 0.18.0 — 28 décembre 2026 (le nom de l'alcool sur l'étiquette)
### Demande du propriétaire
- Marquer l'alcool sur l'étiquette de la bouteille dans les images générées.
### Images
- L'alcool principal est peint sur l'étiquette : GIN, RHUM, VODKA, CASSIS… Un mot court, en majuscules sans accent, jamais une marque (Campari : BITTER). Un alcool sans mot prévu garde une étiquette vierge.
- Essai sur le PC : 20 mots bien orthographiés sur 20, dont un en partie caché par le verre. La formulation qui montre l'étiquette entière est employée partout, sauf pour les verres hauts : elle leur dessinait un pied.
- Les images déjà faites ne changent pas toutes seules : Connexion › Images du PC › « Refaire toutes les images ».
- De fausses petites lignes illisibles peuvent apparaître sous le mot, comme sur une vraie étiquette.
### Serveur
- `etiquette` dans `donnees/illustration.yaml` ; règles en version 2. Rien d'autre ne change.
- Jamais essayé sur la vraie installation : l'étiquette demandée depuis Comptoir (l'essai du PC employait les mêmes phrases).

## 0.17.0 — 28 décembre 2026 (des images par lots, et tout refaire)
### Demandes du propriétaire
- Refaire les images déjà générées depuis Connexion.
- Cocher des cocktails dans Cocktails pour générer ou refaire leurs images.
### Interface
- Cocktails › « Choisir pour les images » : la carte entière se coche. « Tout cocher » prend la liste affichée (filtres et recherche compris), « Cocher sans image » laisse de côté celles déjà faites. Les coches restent quand on change de filtre. Le bouton dit combien sont à générer et à refaire, avec la durée.
- Connexion › Images du PC : « Refaire toutes les images », avec le nombre et la durée avant de confirmer. L'ancienne image reste jusqu'à la nouvelle.
- Cocktails › Images : durée de la file, « Vider la file », et la raison d'une pause.
### Serveur
- La file est en base (`image_file`) : un redémarrage la reprend, l'image en cours comprise. La limite de vingt images est retirée.
- Une image demandée depuis une fiche passe avant les lots.
- PC éteint, moteur arrêté ou clé refusée : un lot attend et réessaie toutes les 5 minutes ; une demande seule échoue aussitôt avec un message, comme avant. Trois images ratées de suite mettent la file en pause.
- `POST /api/images`, `POST /api/images/refaire`, `DELETE /api/images/file`. Un lot fait une seule ligne au Journal.
- Jamais essayé sur la vraie installation.

## 0.16.0 — 28 décembre 2026 (ce que le PC peint, et ce qu'il a fini)
### Demande du propriétaire
- Voir la file d'attente des images et ce que le PC a traité depuis la dernière connexion à Comptoir.
### Interface
- Cocktails › Images (quand le moteur d'images est réglé) : l'image en cours et son temps, la file dans l'ordre, puis les images traitées, réussies ou ratées avec la raison.
- « Depuis ma dernière visite » au départ, « Tout » pour l'historique complet. Une visite se termine après 30 minutes d'absence : recharger la page ne remet pas le compte à zéro. Elle est propre à chaque appareil.
- Nombre de cocktails qui ont une image générée, sur le total. Lien « Voir la file » depuis une fiche en fabrication.
### Serveur
- `GET /api/images?depuis=` ; table `image_traitee` (réussites et échecs, gardée après un redémarrage ou la suppression d'un livre). Les images déjà fabriquées y entrent une fois, à la mise à jour ; les échecs d'avant la 0.16.0 n'étaient pas gardés.
- La file d'attente vit toujours en mémoire : un redémarrage de Comptoir l'oublie (en base avec la fabrication de nuit).
- Seul le travail demandé par Comptoir est montré, pas celui d'Ollama pour d'autres applis.
- Jamais essayé sur la vraie installation.

## 0.15.0 — 27 décembre 2026 (les ingrédients en tableau, avec le doseur)
### Demande du propriétaire
- Les quantités en tableau, avec le côté du doseur à utiliser, pour préparer plus vite.
### Interface
- Fiche : tableau « Quantité, Doseur, Ingrédient ». Doseur double sans trait, gros côté 3 cl et petit côté 1,5 cl : « 1 gros + 1 petit » pour 4,5 cl.
- Le petit côté sert aussi à moitié (0,75 cl). La moitié du gros côté n'est pas proposée : c'est le petit côté plein.
- Quantité qui ne tombe pas juste : la mesure la plus proche, précédée de « ≈ » ; la quantité exacte reste à côté. Rien quand l'écart dépasse un quart (0,5 cl) ou quand le doseur ne sert pas (traits, feuilles).
- Au-delà de 18 cl : « verre mesureur ».
- Le repère suit le nombre de verres ou de litres. Il est aussi sous chaque ingrédient dans Préparer.
### Serveur
- Rien ne change.
- Jamais essayé sur la vraie installation.

## 0.14.0 — 27 décembre 2026 (une image peinte par le PC, sur un clic)
### Demande du propriétaire
- Une image pour chaque cocktail, fabriquée par une IA d'après ses ingrédients. Première tranche : à la demande, depuis la fiche. La file de nuit, le contrôle automatique et l'extinction du PC viendront ensuite.
### Interface
- Fiche : « Générer une image », puis « Refaire l'image » et « Retirer l'image ». La fabrication prend environ une minute ; la fiche peut être quittée. PC éteint, clé refusée ou panne : une phrase le dit et l'ancienne image reste.
- L'image générée passe devant la photo du livre, dans les listes et sur la fiche. « Image générée » et « Photo du livre » permettent de passer de l'une à l'autre.
- Connexion : nouvelle fiche « Images du PC ». Avec quatre services, l'écran montre des tuiles à ouvrir.
### Serveur
- `illustration.py` et `donnees/illustration.yaml` : verre, couleur, déco, fruits et bouteille déduits de la recette par des règles, sans IA. Une couleur incertaine n'est pas décrite.
- `images_pc.py` : appel de `sd-server` avec une clé, par le Wi-Fi puis par le câble seulement si le PC est injoignable ; une demande partie n'est jamais renvoyée. Un cadre blanc est refait une fois.
- Images rangées par nom et ingrédients (`illustrations/`), pas par numéro de recette : un livre réimporté les retrouve. Corriger une quantité ne change rien.
- Seule une phrase en anglais part au PC : ni le nom du cocktail, ni le livre, ni sa photo.
- `COMPTOIR_IMAGES_URL`, `COMPTOIR_IMAGES_URL_SECOURS`, `COMPTOIR_IMAGES_CLE` : facultatives ; sans URL, rien ne change.
- `pc/images-du-pc.ps1` : installe le service du PC (démarrage avec Windows, clé, pare-feu limité au serveur).
- Jamais essayé sur la vraie installation : le service sans session Windows, la liaison entre le serveur et le PC, les règles sur de vraies recettes.

## 0.13.0 — 27 décembre 2026 (un cœur sur la vignette, une recherche dans Cocktails)
### Demandes du propriétaire
- Mettre un cocktail en favori directement depuis la liste, sans ouvrir sa fiche.
- Un champ de recherche dans Cocktails.
### Interface
- Cocktails › Tous : champ « Chercher un cocktail » au-dessus des filtres, par nom, sans tenir compte des accents ni des majuscules (même règle qu'Au bar). Il se combine aux filtres et reste rempli au retour d'une fiche ; rien trouvé = une phrase le dit.
- Un cœur en bas à droite de chaque vignette (Au bar, Cocktails, Par lieu) : un clic ajoute aux favoris, un autre retire. Il change tout de suite ; si le serveur refuse, il revient en arrière et un message le dit sous le cocktail.
- Zone touchée de 44 px sur écran tactile, rond visible de 32 px. La coche verte « faisable » reste en haut à droite.
- Le cœur remplace l'étoile des favoris partout (pastille, filtre « Favoris », fiche) : l'étoile ne sert plus qu'à la note du livre.
- Avec le filtre « Favoris », retirer un favori l'enlève aussitôt de la liste.
### Serveur
- Rien ne change : même route `POST /api/recettes/{id}/favori`, favoris existants gardés.
- Jamais essayé sur la vraie installation (vrai iPhone, vrais livres).

## 0.12.0 — 22 décembre 2026 (ajouter un lieu inconnu depuis « Origines à vérifier », socle 0.18.1)
### Remarque du propriétaire
- Une origine que Comptoir ne situe pas avait l'air désactivée (pointillés, gris) et ne pouvait pas être choisie ; « Aucune » était le seul bouton net.
### Interface
- « Nouveau lieu » : un bouton normal. Un clic situe le lieu d'après Wikidata (pays ou région, coordonnées, pays d'une région), l'ajoute à la liste de Comptoir et le pose sur le cocktail. Sans coordonnées ni pays, ou si Wikidata ne répond pas, un message le dit et rien n'est ajouté.
- « Aucune » devient un lien, après les origines. Pendant l'ajout, les choix de la question sont grisés.
- Seuls un pays, une région ou une ville s'ajoutent (un bar, un hôtel ou un bâtiment est refusé avec un message). Un pays déjà connu sous un autre nom n'est pas doublé ; un territoire d'un royaume va sous son pays.
- Journal : « Annuler » est un appui maintenu quand il efface un lieu ajouté ou une origine qui n'existait pas.
- Carte : un pays ajouté trop petit pour la carte du monde (ou sans code ISO) se montre par un point.
### Serveur
- Table `lieu_ajoute` (dans `comptoir.db`, donc dans la copie de nuit) ; `lieux.situer` (lecture seule : P17, P625, P31, P299).
- Tous les choix d'origine (lieu connu, nouveau lieu, « Aucune ») sont au Journal et s'annulent : la question revient ; un lieu ajouté s'en va dès que plus aucune recette ne l'emploie.
- La recherche coupée dans Connexion bloque aussi l'ajout d'un lieu.
### Socle 0.18.1
- `maison.py`, `journal.py`, `services/`, `BoutonMaintenu`, `Journal`, `Rail`, `Repliable` recopiés.
- Jamais essayé sur la vraie installation (réponses réelles de Wikidata, affichage sur un vrai iPhone).

## 0.11.2 — 21 décembre 2026 (Wikidata : en-tête User-Agent)
- **Remarque du propriétaire** (21/12/2026) : la fiche Wikidata affichait « Ne répond pas — Wikidata a répondu 403 ».
- Wikimedia refuse les requêtes sans nom d'outil, version et contact : toutes les requêtes Wikidata envoient maintenant `Comptoir/<version> (adresse du dépôt ; appli maison auto-hebergee) httpx/<version>`.
- Corrige aussi la recherche d'origine des cocktails : son ancien en-tête contenait un accent, que httpx refuse avant tout envoi ; l'erreur était rattrapée sans bruit par la tâche de fond.
- Jamais essayé sur la vraie installation (réponse réelle de Wikidata depuis le NAS ; depuis l'atelier, Wikidata répond 429 quel que soit l'en-tête).

## 0.11.1 — 21 décembre 2026 (boutons à bascule, socle 0.17.9)
- **Remarque du propriétaire** (21/12/2026) : les filtres qu'on active et désactive ne se distinguaient pas assez. Règle commune du socle 0.17.9 : **choisi** = fond plein prune (`#974e89`), texte et icône sombres ; **pas choisi** = fond sombre, pourtour, texte et icône prune. Vaut pour « Favoris » et « Sans alcool » (Au bar, Cocktails), les thèmes de Conseils, « frais » de Mon bar, « Verres / Litres » des portions, l'étoile de la fiche et les filtres du Journal.
- `button.svelte` recopié du socle 0.17.9 (apporte aussi `pourquoi`, 0.17.7). Retirés les styles de sélection propres à Comptoir qui contredisaient la règle (`aria-pressed:bg-secondary`, anneau, bordure retirée des portions). Les lignes de la liste « Par lieu » (choix d'un lieu) gardent leur fond doux : `data-selection="propre"`. « Tous les spiritueux » (liste déroulante) et « Par lieu » (lien) ne sont pas des bascules : inchangés.
- Test d'écran PC et iPhone : couleurs calculées des deux états, contraste ≥ 4,5:1, inversion au clic.
- Jamais essayé sur la vraie installation (rendu sur un vrai iPhone ou Safari, avec les vrais livres).

## 0.11.0 — 20 décembre 2026 (charte commune 0.17, socle 0.17.3)
Interface
- Menu commun : l'icône et le nom de l'appli en haut du rail, « À traiter » en premier (avec son nombre, le même que lit l'Anneau), puis Au bar, Cocktails, Mon bar, « Connexion » et « Réglages » en dernier ; la version en bas du rail ouvre les nouveautés (sur iPhone : en bas de Réglages). Comptoir s'ouvre sur Au bar.
- Couleur prune `#974e89` (l'ambre est retiré, l'orange est réservé) ; icône, icônes 180 et 512 px refaites.
- Relecture : annuler une équivalence ou un rattachement vérifie que c'est bien la même (`ajoutee_le`, ingrédient créé retiré, `facultatif` remis, pas de question en double) ; annuler une correction rouvre les questions fermées, recrée celles des ingrédients inconnus et recalcule les lieux avec l'ancien titre ; « Ce n'est pas une recette » ne ferme que les questions de la recette (une question d'ingrédient partagée reste ouverte, rattachée à une autre recette) et l'annulation les rouvre.
- « Réimporter à neuf » : une seule route `POST /api/livres/{id}/reimporter` (lit d'abord le nouvel EPUB, puis efface et insère en une transaction ; relecture ratée = rien de perdu) ; « N corrections perdues » affichées avant l'appui maintenu (`GET /api/livres/{id}/perte`).
- Reprise de l'ancien journal : une phrase par action, noms au lieu des identifiants, dates communes, origine « automatique » pour la purge et la reprise de la stack ; ligne par ligne (date illisible gardée dans le détail) ; tâche `reprise-du-journal` visible dans /health.
- Export d'un livre : seul le nom du fichier compte, le chemin résolu doit rester sous `livres/`. Carte du monde : mouvement réduit respecté, touche Espace, plus de `role=img`. Tests : un seul bouton plein par bloc couvre les cartes d'À traiter et la fiche d'un cocktail ; 208 tests.
- « À traiter » ne montre que des décisions ; sans question : « Rien à traiter. ».
- Réglages par blocs : « Le bar » (équivalences d'ingrédients, retrait par appui maintenu), Restaurer les réglages, Journal commun, état (« Données : écriture possible »), version et déconnexion.
- Connexion : trois fiches, Wikidata (avec son réglage « Recherche d'origine dans Wikidata » et son Enregistrer), Mistral et « Livres de cocktails » (un fichier importé : contenu, date, Importer, Exporter, Supprimer maintenu, corbeille).
- Boutons et tailles de texte communs partout (aucun bouton écrit à la main, sauf la carte du monde, voir `tools/boutons_nus_permis.txt`) ; dates communes ; attente en forme d'écran.
Serveur
- Journal commun (`app/journal.py`, socle 0.17.3) : un seul historique « Journal » dans Réglages, phrases en français, « Annuler » seulement si la valeur n'a pas changé. L'ancien journal est repris ligne par ligne, sans perte ni doublon, en tâche de fond.
- Chaque suppression laisse une ligne au Journal (livre mis à la corbeille, effacé pour de bon, équivalence retirée) ; nouvelle route d'export du livre déposé (`GET /api/livres/{id}/fichier`).
- Dossier de données : essai d'écriture au démarrage puis chaque heure ; s'il refuse, tuile « Dossier de données » dans « À traiter » (lue par l'Anneau) et `GET /api/etat`.
- `GET /api/changelog` (le CHANGELOG.md est copié dans l'image) ; contrôle de même origine sur toutes les écritures, y compris « Vérifier » des fiches.
- Retirés : `/api/sources` et l'ancien `/api/journal` (remplacé par celui du socle). Aucun réglage secret : la clé Mistral reste dans la stack.
- **Jamais essayé sur la vraie installation** : l'affichage sur PC et iPhone réels, la reprise de l'ancien journal sur la vraie base, l'écriture refusée sur le vrai dossier de données, l'Anneau qui lit la tuile « Dossier de données ».

## 0.10.0 — 19 décembre 2026 (listes repliables)
- Composant commun `Repliable` (socle 0.15.0, `frontend/src/lib/components/Repliable.svelte`, copie du socle) : les listes de l'appli sont dans un bloc repliable, **ouvert au départ jusqu'à 5 éléments, replié au-delà**, sans mémoire de l'état (choix de Julien du 19/12/2026). Aucun autre comportement, texte ou donnée ne change. Aucun import adapté : `$lib`, `cn` et lucide existent ici.
- Listes passées dans `Repliable` (écran › liste) :
  - Au bar › « Une bouteille pour en débloquer le plus » ; Au bar › « Il te manque 1 ou 2 ingrédients ».
  - Cocktails › Lieux › « Recettes du lieu » (une liste par lieu choisi).
  - Conseils › une liste par thème (le titre du thème est l'en-tête du bloc).
  - Réglages › Différences avec la sauvegarde ; Livres importés ; Corbeille ; Équivalences déclarées ; Journal.
- Laissées telles quelles : navigation, grille de tuiles de « À traiter » et de Connexion ; « Faisables maintenant » et « Recettes » (listes principales de leurs écrans) ; arbre des lieux (navigation) ; « À traiter » › liste des questions (liste principale, chaque carte porte ses actions) ; Mon bar (cases à cocher = choix d'un formulaire) ; fiche d'un cocktail (ingrédients, étapes : contenu de la recette) ; `<select>`, `<datalist>`, interrupteurs de forme et listes inline ; `Services.svelte` et `FicheService.svelte` (copies du socle, ne pas modifier ici).
- Réglages : les sections de la grille reçoivent `min-w-0` (un titre de bloc repliable ne doit pas élargir la page sur iPhone).
- Tests : `test_liste_de_plus_de_cinq_elements_repliee_puis_ouverte` (PC et iPhone) ; `test_au_bar` ouvre « Il te manque… » avant d'y lire ; `test_conseils_et_rubriques_du_livre` cherche le thème par l'en-tête du bloc (les thèmes n'ont plus de titre `h2`).
- **Jamais essayé sur la vraie installation** : l'affichage sur PC et iPhone réels.

## 0.9.0 — 13 décembre 2026 (contrat 4 : « À traiter » lu par l'Anneau)
- **Contrat 4 : nombres « À traiter » lus par l'Anneau ; maison.py 0.12.0** (socle 0.14.0). `GET /api/maison/a-traiter` (session ou `ANNEAU_CLE`, jamais le jeton commun) publie les tuiles de l'écran « À traiter » : « Recettes à vérifier », « Nouveaux ingrédients », « Origines à vérifier », « Lieux évoqués ambigus ». Le calcul est celui de l'écran (`_elements_a_traiter` et `_tuiles_de`, une seule requête) ; lien `#/a-traiter`.
- L'écran porte `id="recette"`, `id="ingredient"`, `id="origine"`, `id="evoque"` sur ses tuiles et `AllerALaTuile` (commun, signé) : `#/a-traiter?tuile=<id>` défile jusqu'à la tuile.
- Après chaque écriture de l'API (POST, PUT, DELETE), le calcul de l'Anneau est oublié (`A_TRAITER.oublier()`, un seul endroit : middleware `oublier_a_traiter`).
- Tests : `tests/test_a_traiter_anneau.py`, `test_a_traiter_ouvert_sur_une_tuile` (écran). **Jamais essayé sur la vraie installation.**

## 0.8.4 — 12 décembre 2026 (adresses de programme inconnues : 404)
- **Garde du socle 0.12.5** (audit « 20 signes » du 12/12/2026) : `/api/…`, `/ha/…` ou `/externe/…` inconnue répond 404 en JSON « Adresse inconnue. » au lieu de la page d'accueil en 200 (l'écran restait sur « Lecture… »). Test `tests/test_adresses_inconnues.py`. **Jamais essayé sur la vraie installation.**

## 0.8.3 — 23 novembre 2026 (listes déroulantes lisibles en sombre)

- **Listes déroulantes illisibles sur PC** (constaté par Julien dans Dîme, 23/11/2026) : la liste ouverte d'un `<select>` gardait un fond blanc tout en reprenant le texte crème de l'appli. `frontend/src/app.css` reprend le bloc du socle 0.12.2 (« Listes déroulantes (socle 0.12.2) ») : choix aux couleurs des menus, titres de groupe en gras, choix désactivés en gris.
- Jamais essayé sur la vraie installation.

## 0.8.2 — 22 novembre 2026 (barre d'onglets collée en bas)
- **iPhone : barre d'onglets collée au bord bas**, sur toute la largeur, au lieu de la pilule flottante (demande de Julien, 22/11/2026, pour toutes les applis maison ; socle 0.12.1). Le rail des PC ne change pas.
- **Jamais essayé sur la vraie installation.**

## 0.8.1 — 20 novembre 2026 (socle 0.11.1)
- Copies communes du socle 0.11.1 : sur une fiche « Connexion », le titre devient « Pour le relier » quand le réglage se fait dans Réglages de l'appli (et non dans la stack).
- **Jamais essayé sur la vraie installation.**

## 0.8.0 — 20 novembre 2026 (fiches « Connexion » communes, contrat 3)
- L'écran « Connexion » passe à l'écran commun des applis maison (socle 0.11.0, `$lib/services/`, copies signées) : deux fiches dépliées (Wikidata, Mistral), « Vérifier » ne teste que son service, l'âge du dernier essai est affiché. Les phrases « Ce qui est lu » et « Ce qui est écrit » sont reprises mot pour mot ; la phrase de rôle (« Lit le pays… », « Relit une recette… ») passe dans la note de la fiche.
- Serveur : registre `SERVICES` (`maison.Services`, section « fiches Connexion » de `app/main.py`) et `GET /api/maison/services`, `POST /api/maison/services/{id}/verifier` (session ou `ANNEAU_CLE`, au plus un essai toutes les 30 s, rien d'écrit). La fiche « État » de l'Anneau les lit. Essais : Wikidata lit `siteinfo` ; Mistral lit sa liste de modèles (gratuite, aucune recette envoyée). Wikidata est « Pas relié » quand la recherche d'origine est coupée dans Réglages ; Mistral, sans `COMPTOIR_MISTRAL_CLE`. Une relecture Mistral réussie compte comme essai.
- Aucun geste qui écrit sur les fiches : Comptoir n'écrit chez aucun service. Les livres EPUB ne sont pas un service : ils se déposent dans Réglages et restent dans le dossier de données (`<data>/livres`).
- Ce qui n'est plus à l'écran : le lien vers Réglages depuis la fiche Wikidata, la liste des « Derniers appels » (toujours au journal `appel_externe`, et dans l'ancienne route).
- `maison.py` du socle 0.11.0 (contrat 3). Nouvelle variable facultative `ANNEAU_CLE`.
- L'ancienne route `GET /api/sources` (et `POST /api/sources/{nom}/verifier`) reste en 0.8.0, plus lue par l'interface : elle ne sert qu'à l'ancien écran, à retirer en 0.9.0. `pages/Services.svelte` est retiré.
- Tests : `tests/test_fiches_connexion.py` (forme du contrat 3, accès, pas relié, essais en lecture seule, limite de 30 s, textes repris, copies signées) ; test d'écran Connexion adapté ; contrat 3 et socle 0.11.0 dans `test_api.py` et `test_sante.py`.
- **Jamais essayé sur la vraie installation.**

## 0.7.0 — 18 novembre 2026 (santé des tâches de fond)
- **Tâches suivies** (module commun `maison.TACHES`, lues dans `/health` et par la veille de l'Anneau) : `origine-wikidata` (régulière, 60 s : la boucle repasse toutes les 2 à 20 s, plus jusqu'à deux appels à Wikidata de 15 s), `purge-corbeille` (régulière, 3 600 s), `import-livre` (à la demande : « erreur » si le dernier livre déposé n'a pas pu être lu), `copie-des-bases` (régulière, 86 400 s). Le comportement ne change pas : une erreur reste notée au journal et la boucle continue.
- **Copie des bases** : chaque nuit à 02:10 (heure de Paris, quel que soit le fuseau du conteneur), copie cohérente de `comptoir.db` (API de sauvegarde de SQLite, contrôle d'intégrité) dans `<data>/copies/comptoir-derniere.db`, écrasée chaque nuit (Hyper Backup tient l'historique) ; résultat dans `<data>/copies/copie.json`.
- **`/health`** : ajoute `version_socle`, `taches` et `copie_base` ; rien d'existant ne change. Les messages d'erreur des tâches n'apparaissent qu'avec le jeton commun (`Authorization: Bearer MAISON_JETON`) ou une session valide.
- `maison.py` du socle 0.9.1. Un seul worker uvicorn (le registre des tâches vit en mémoire).

## 0.6.5 — 18 novembre 2026 (constats moyens de l'audit)
- **M15** : une image du livre de plus de 50 millions de pixels n'est plus décodée (seul son en-tête est lu) ; la recette garde la vignette sobre.
- **M36** : la limite de 200 Mo vaut aussi pour le contenu décompressé de l'EPUB, par fichier de l'archive et au total (tailles annoncées vérifiées d'abord, puis octets comptés pendant la décompression) ; seules les images placées dans le texte sont lues ; le fichier envoyé est refusé dès qu'il dépasse 200 Mo, sans attendre la fin ; la lecture du livre tourne dans un fil à part : le serveur continue de répondre pendant un import.
- `maison.py` du socle 0.8.2 (audit M3) : réglages secrets reconnus par mots, adresse avec identifiant écartée, champ `ecartes` dans la sauvegarde (noms seulement).

## 0.6.4 — 18 novembre 2026 (cookies Secure)
- **Cookies `Secure` en https** (audit du 17/11/2026, même correctif dans toutes les applis maison) : ouverte en https (directement, derrière Tailscale Serve qui le dit par `X-Forwarded-Proto`, ou d'après l'origine de la page), l'appli pose ses cookies de session avec l'attribut `Secure` : ils ne partent jamais en clair. En http (adresse locale), rien ne change.
- `entrypoint.sh` refuse de lancer l'appli en root quand `/data` appartient à root (dossier créé par Docker) et dit le remède ; dépannage seulement : `MAISON_ROOT_ACCEPTE=oui`.

## 0.6.3 — 18 novembre 2026 (révocation du cookie commun)
- **« Se déconnecter » dans l'Anneau ferme vraiment la connexion commune** (audit du 17/11/2026, même correctif dans toutes les applis maison) : le cookie commun `maison_session` porte maintenant la génération tenue par l'Anneau (« génération.expiration.signature ») ; « Se déconnecter » l'augmente, et chaque appli la lit dans l'annuaire de l'Anneau (`/externe/services`, au plus une minute de retard) : un cookie commun d'avant la déconnexion ne vaut plus nulle part. Si l'Anneau ne répond pas, le cookie reste accepté comme avant (rien ne se bloque). **Toutes les applis doivent être à jour ensemble** ; une seule reconnexion est demandée après la mise à jour.
- Module commun `maison.py` (socle 0.8.0) : `generation_commune()`, `definir_generation_commune()` ; l'annuaire lit aussi `generation_commune` (une ancienne réponse de l'Anneau, liste seule, reste lue).

## 0.6.2 — 17 novembre 2026 (connexion plus sûre)
- **Connexion plus sûre** (audit du 17/11/2026, même correctif dans toutes les applis maison) :
  - un cookie portant un caractère non ASCII donnait une erreur 500 sur toute l'API ; il est maintenant simplement refusé ;
  - les clés qui signent les cookies (celui de l'appli et le cookie commun `maison_session` posé par l'Anneau) sont tirées du mot de passe par PBKDF2 : un cookie capté sur le réseau local ne permet plus de chercher le mot de passe à grande vitesse. **Toutes les applis doivent être à jour ensemble** ; une seule reconnexion est demandée après la mise à jour ;
  - des essais de mot de passe lancés en parallèle ne contournent plus le délai : au-delà de 30 essais en 5 minutes, tout est refusé sans comparer.
- Module commun `maison.py` (socle 0.7.0) : l'annuaire de l'Anneau est relu 30 s après un échec (avant : 10 min sans adresses après un redémarrage de la stack) ; un réglage `nan` ou infini est refusé ; un `reglages.json` abîmé est mis de côté (`.corrompu`) au lieu d'être écrasé.

## 0.6.1 — 17 novembre 2026 (corrections de l'audit)
- **Bug** : une réponse de Wikidata qui n'est pas du JSON (portail, panne) faisait sauter la purge horaire de la corbeille ; un livre supprimé pouvait rester au-delà des 30 jours. La purge a maintenant son propre essai, et ces réponses sont notées comme une erreur ordinaire de Wikidata.
- **Plus rapide** : la reconnaissance d'un ingrédient compile ses 712 motifs une seule fois (avant : 58 ms par nom inconnu, recompilés à chaque fois). L'import d'un livre en profite.
- Intégration continue : l'image n'est plus publiée si les tests échouent.

## 0.6.0 — 16 novembre 2026
- **Réglages dans l'appli** : la recherche d'origine dans Wikidata s'allume et se coupe dans Réglages (interrupteur), plus dans la stack. Au premier démarrage, Comptoir reprend la valeur de l'ancienne ligne `COMPTOIR_RECHERCHE_WEB` (une ligne au journal le dit), puis ne la lit plus jamais. Les réglages sont gardés dans `reglages.json`, dans le dossier de données.
- **Sauvegarde par l'Anneau** : nouvelle adresse `/externe/sauvegarde`, ouverte seulement avec le jeton commun `MAISON_JETON`, qui rend les réglages et la version (jamais la clé Mistral, ni mot de passe, ni chemin). Sans `MAISON_JETON`, l'adresse est fermée.
- **Restaurer les réglages** (Réglages) : choisir une nuit sauvegardée par l'Anneau, voir ce qui changerait (actuel → sauvegardé), confirmer. Ni les livres, ni le bar, ni les favoris ne bougent. Anneau injoignable ou rien de sauvegardé : un message le dit.
- **Anciens noms retirés** : `COMPTOIR_PASSWORD` n'est plus lu, seul `MAISON_PASSWORD` compte (sans lui, Comptoir ne démarre pas).
- Connexion : la tuile Wikidata renvoie vers Réglages quand la recherche est coupée.
- Tests : reprise puis variable ignorée, changement de réglage et mauvais type, porte de sauvegarde (jeton commun seul, aucun secret), restauration (dates, différences, application, Anneau injoignable), écran Réglages et Restaurer sur PC et iPhone. 67 tests.

## 0.5.0 — 16 novembre 2026
- **Variable commune de la maison** (module `app/maison.py` du socle 0.5.0, copié tel quel) : le mot de passe est lu dans `MAISON_PASSWORD`, avec repli sur `COMPTOIR_PASSWORD`.
- Comptoir n'échange avec aucune autre appli maison et n'écrit chez aucun service : pas de jeton commun ni de lecture seule.
- Rien ne change tant que la stack n'a pas la nouvelle variable : l'ancien nom reste lu.
- Tests : mot de passe commun puis repli, copie du module non retouchée. 54 tests.

## 0.4.1 — 14 novembre 2026
- Corrigé : un ingrédient était rattaché au mot connu le plus long contenu dans son nom, sans regarder ce qu'il était. « Liqueur de pomme » devenait du jus de pomme, « soda au gingembre » du gingembre, « crème de fraise » des fruits rouges, « sirop de marasquin » la liqueur. Désormais le premier mot (liqueur, crème, sirop, soda, jus, nectar, bitter, eau-de-vie…) dit la catégorie, et le rattachement doit y appartenir ; une marque reste acceptée (« liqueur Galliano »). Sur le livre d'essai, 233 lignes sont mieux rattachées.
- Arbre des ingrédients : 233 nœuds. Nouveaux : liqueurs de pomme, de miel, d'ananas, de pamplemousse, de fruit de la passion, de whisky, de thé ; crèmes de fraise, de myrtille, de citron, de châtaigne, de prune, de figue, de noyaux ; cordial de citron vert, sirop de marasquin, sirop de cannelle ; soda au pamplemousse, bitter lemon.
- Mon bar : une famille sans variante (Liqueur de banane) n'apparaît qu'une fois, sans son nom répété au-dessus.
- Un livre déjà importé garde ses anciens rattachements : le redéposer et choisir « Réimporter à neuf ». 53 tests.

## 0.4.0 — 14 novembre 2026
- **Verres ou litres** sur la fiche et en mode Préparer : un nombre de verres (1 à 50, au lieu de 8), ou un volume en litres (0,1 à 20 l, au quart de litre ou saisi) pour un pichet ou un punch. En litres, l'appli dit à combien de verres cela correspond (« ≈ 10 verres de 11 cl, avant la glace »). Le volume d'un verre est celui des ingrédients mesurés : un « compléter avec… » sans quantité ne compte pas.
- Quantités : au-delà d'un litre, les cl passent en litres ; ce qui se compte (feuilles, zestes, œufs) s'arrondit au demi quand le facteur n'est pas entier.
- Le choix (verres ou litres) suit dans le mode Préparer.
- 52 tests.

## 0.3.1 — 14 novembre 2026
- Listes de A à Z, à la française (« Écorce » avec les E, majuscules ignorées, guillemets du début ignorés : « Two Guns » Miller aux T) : ingrédients de À traiter et des Réglages, Mon bar (catégories, familles, variantes), lieux de Par lieu (le nombre de cocktails reste affiché), recettes.
- 50 tests.

## 0.3.0 — 14 novembre 2026
- **Carte du monde zoomable** : molette et glisser sur PC, pincer et glisser au doigt, double-clic, boutons + / − / Recentrer. Les noms des pays qui ont des cocktails apparaissent à partir du zoom ×2, ceux des villes à partir de ×4 ; choisir un lieu centre la carte sur lui. Traits et points gardent leur épaisseur.
- **Retour** depuis un cocktail : Cocktails retrouve le lieu choisi, la carte ou la liste, « créé à / évoque », le zoom de la carte, les filtres de la liste et la position dans la page.
- **Pastilles** sur les vignettes, lisibles sur les photos à fond blanc : coche verte = j'ai de quoi le faire ; étoile = favori.
- 49 tests.

## 0.2.3 — 14 novembre 2026
- La variante écrite entre parenthèses sous le nom (« (FORMULE CLASSIQUE) », « (RECETTE DIFFORD) », en titre ou en paragraphe) est rattachée au nom : « Blood & Sand (Formule classique) », « Blood & Sand (Recette Difford) ». Avant, elle devenait le nom ou deux variantes portaient le même.
- Une rubrique mise en titre par le livre (« VERRE: martini ») reste une rubrique au lieu de devenir le nom d'une recette.
- Un « Conseil du barman » n'est plus jamais lu comme une recette (5 fausses recettes dans l'essai).
- Chiffres romains gardés en capitales dans les noms (« Amaretto Sour II »).
- Livre d'essai : 2 973 recettes, 176 lignes sans ingrédient reconnu sur 13 319. 47 tests.

## 0.2.2 — 14 novembre 2026
- Redéposer un livre déjà importé propose **Réimporter à neuf** en un clic (il passe par la corbeille et y est effacé), au lieu d'un simple refus. Plus besoin de le supprimer d'abord.
- 47 tests.

## 0.2.1 — 14 novembre 2026
- Corrigé : 318 recettes du livre d'essai avaient pour nom leurs étoiles (« ★★★★☆ »). Le livre écrit la note, et parfois un « 0 », comme des titres sous le nom du cocktail. Ces faux titres sont écartés et la note est lue comme note. Le nom est cherché au-dessus, même séparé par une image ou un parasite du scan (« O-E »), ou écrit en simple paragraphe en capitales. Une note sans aucun nom au-dessus donne une recette « Sans nom, p. N » envoyée dans À traiter, au lieu de se fondre dans la précédente.
- Petits parasites du scan (moins de trois lettres) écartés du chapeau.
- Corbeille : **Effacer maintenant** ; et en redéposant un livre qui est dans la corbeille, **Réimporter à neuf** (relu avec le découpage de la version installée) à côté de « Restaurer tel quel ».
- 45 tests.

## 0.2.0 — 14 novembre 2026 — réglé sur un vrai livre
- Découpage réglé sur un vrai livre de 2 978 recettes mis en page en deux colonnes : toutes ont leur page, 1 806 leur photo ;
  les lignes d'ingrédients sans ingrédient reconnu passent de 232 à 195 sur 13 338.
  - colonnes de quantités suivies de colonnes de noms (« 30 ml », « 15 ml »… puis « de rhum… », « de xérès… ») : appariées dans l'ordre quand les nombres concordent ;
  - rubriques du livre (Verre, Déco, Méthode, Mon avis, Origine, Variante, Autre nom) et note en étoiles rangées à part ; la préparation est tirée de « Méthode » ;
  - lieu de création lu d'abord dans les parenthèses de la rubrique « Origine » ;
  - arbre des ingrédients porté à 213 nœuds (marques, liqueurs, thé, herbes…).
- **Conseils** : nouvel onglet de Cocktails. Les passages du livre qui ne sont pas des recettes (glace, techniques, verres, matériel…) y sont rangés par thème, avec leur page ; recherche et filtre par thème. Les encadrés répétés (légende des étoiles) sont écartés.
- Fiche : note du livre en étoiles, verre et déco, « Dans le livre » (avis, origine, variante). Le mode Préparer montre le verre et la déco.
- Écran **Connexion** (format commun) : une tuile par service (Wikidata, Mistral), avec voyant, ce qu'il lit, ce qu'il écrit, réglage, derniers appels et Vérifier. Sorti des Réglages.
- Base d'une 0.1 mise à niveau au démarrage (colonnes `infos` et `note`, table `conseil`). Un livre déjà importé n'a ni rubriques ni conseils : le supprimer puis le réimporter.
- Livres inventés des tests fabriqués à date fixe : le test du doublon en corbeille échouait au hasard (une seconde d'écart changeait l'empreinte).
- 43 tests (nouveau livre inventé en deux colonnes, mise à niveau de la base, écrans Conseils et Connexion).

## 0.1.1 — 14 novembre 2026
- Icône propre à Comptoir (verre à cocktail et rondelle d'orange amer), à la place de celle reprise du squelette.

## 0.1.0 — 14 novembre 2026 — temps 1 : l'appli pour la maison
- Import d'EPUB, découpage par règles, page du livre papier (repères EPUB 3), photos.
- Mon bar (familles avec précision, équivalences, produits frais), faisables, « il manque 1 ou 2 », bouteille qui débloque le plus, favoris.
- Lieux évoqués (règles) et lieu de création (livre, puis Wikidata en lecture seule), liste et carte du monde embarquée.
- À traiter : recettes douteuses, ingrédients inconnus, origines, lieux ambigus ; Mistral sur un clic.
- Mode Préparer (verres, étapes, ingrédients à cocher, écran allumé en HTTPS).
- Supprimer un livre : corbeille de 30 jours. Journal avec Annuler.
- 36 tests (serveur et écran PC / iPhone).

## Conception — 14 novembre 2026 (v0.3 du dossier)
- Supprimer un livre supprime tous ses cocktails, avec une corbeille de 30 jours ; le bar ne change pas.
- Page du livre papier sur chaque recette (« p. 42 » ou « p. 42-43 »), lue dans les repères de page EPUB 3 ; rien quand l'EPUB n'en a pas.

## Conception — 14 novembre 2026
- Dossier de conception v0.2 (`docs/dossier.md`), après le grill et le passage au conseil : sonde sur un vrai livre d'abord, livraison en deux temps, carte des invités et allergènes reportées au temps 2, mode Préparer testé sur téléphone et PC.
