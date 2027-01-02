"""Tests d'écran : le serveur de démonstration (tools/demo.py) ouvert dans un vrai navigateur, sur PC et iPhone.

À chaque écran : aucune erreur de page, aucun débordement horizontal. Sautés si Playwright ou l'interface
compilée manquent (la CI les installe : voir .github/workflows/tests.yml).
Le serveur est partagé entre les deux tailles : un test qui change un état le remet comme il l'a trouvé.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import socket
import threading
import time
from pathlib import Path

import pytest

pw = pytest.importorskip("playwright.sync_api")
STATIQUE = Path(__file__).resolve().parents[1] / "app" / "static" / "index.html"
pytestmark = pytest.mark.skipif(not STATIQUE.exists(), reason="interface non compilée (cd frontend && npx vite build)")

TAILLES = {"pc": {"width": 1366, "height": 900}, "iphone": {"width": 390, "height": 844}}


@pytest.fixture(scope="module")
def adresse(tmp_path_factory):
    from tools import demo
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    threading.Thread(target=demo.lancer, args=(port, tmp_path_factory.mktemp("demo")), daemon=True).start()
    import httpx
    for _ in range(200):
        try:
            if httpx.get(f"http://127.0.0.1:{port}/health", timeout=1).status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.2)
    return f"http://127.0.0.1:{port}"


@pytest.fixture(scope="module")
def navigateur():
    with pw.sync_playwright() as p:
        chrome = os.environ.get("CHROME") or shutil.which("google-chrome")
        b = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"]) if chrome else p.chromium.launch()
        yield b
        b.close()


def ouvrir(navigateur, adresse, taille, page_hash=None, routes=None):
    """Ouvre l'appli connectée. `routes` : {motif d'adresse: (statut, corps JSON)} pour simuler une réponse du serveur."""
    page = navigateur.new_page(viewport=TAILLES[taille])
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    for motif, (statut, corps) in (routes or {}).items():
        page.route(re.compile(motif), lambda r, _req=None, st=statut, c=corps: r.fulfill(status=st, content_type="application/json", body=json.dumps(c)))
    page.goto(adresse + "/")
    page.fill("#mot-de-passe", "demo-demo-demo")
    page.click("button[type=submit]")
    page.locator("ul[aria-label='Faisables maintenant'] li").first.wait_for()
    if page_hash is not None:
        page.goto(adresse + "/#/" + page_hash)
    return page, erreurs


def ouvrir_fiche(page, nom):
    """Connexion, quatre services et plus (0.14.0) : des tuiles, la fiche s'ouvre d'un clic (règle commune du socle)."""
    tuile = page.locator("button[aria-controls=fiche-ouverte]").filter(has_text=nom)
    tuile.wait_for()
    if tuile.get_attribute("aria-expanded") != "true":
        tuile.click()
    return page.locator("article", has=page.get_by_role("heading", name=nom))


def sans_debordement(page):
    assert not page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")


@pytest.mark.parametrize("taille", TAILLES)
def test_au_bar(navigateur, adresse, taille):
    page, erreurs = ouvrir(navigateur, adresse, taille)
    faisables = page.locator("ul[aria-label='Faisables maintenant'] li")
    assert faisables.count() >= 3
    assert page.get_by_text("Cocktails du port, p. 11").first.is_visible()      # livre et page du livre papier
    page.get_by_text("Une bouteille pour en débloquer le plus").wait_for()
    page.locator("summary", has_text="Il te manque 1 ou 2 ingrédients").click()   # plus de 5 : replié au départ (socle 0.15.0)
    page.get_by_text("Il manque ginger beer").wait_for()
    # Filtre « Sans alcool » : ne restent que les recettes sans alcool
    page.get_by_role("button", name="Sans alcool").click()
    page.wait_for_timeout(150)
    textes = faisables.all_inner_texts()
    assert textes and all("DAÏQUIRI" not in t for t in textes)
    sans_debordement(page)
    assert erreurs == []


@pytest.mark.parametrize("taille", TAILLES)
def test_trois_bouteilles_puis_douze_de_plus(navigateur, adresse, taille):
    """0.32.0 : les trois meilleures, et douze de plus une fois déplié."""
    page, erreurs = ouvrir(navigateur, adresse, taille)
    donnees = page.evaluate("fetch('/api/recettes').then((r) => r.json())")
    donnees["debloque"] = [{"ingredient": f"i{n}", "nom": f"Bouteille au nom un peu long {n}", "recettes": 60 - n} for n in range(15)]
    page.route("**/api/recettes", lambda r: r.fulfill(json=donnees))
    page.reload()
    bloc = page.get_by_role("region", name="Une bouteille pour en débloquer le plus")
    bloc.get_by_role("button", name="En voir 12 de plus").wait_for()
    assert bloc.get_by_role("listitem").count() == 3
    bloc.get_by_role("button", name="En voir 12 de plus").click()
    assert bloc.get_by_role("listitem").count() == 15
    sans_debordement(page)
    cadre, ligne = bloc.bounding_box(), bloc.get_by_role("listitem").last.bounding_box()
    assert ligne["x"] + ligne["width"] <= cadre["x"] + cadre["width"]              # un nom long ne pousse pas la ligne hors du cadre
    page.wait_for_timeout(300)
    if os.environ.get("COMPTOIR_CAPTURES"):
        page.screenshot(path=f"{os.environ['COMPTOIR_CAPTURES']}/bouteilles-{taille}.png", full_page=True)
    bloc.get_by_role("button", name="Replier").click()
    assert bloc.get_by_role("listitem").count() == 3
    assert erreurs == []


@pytest.mark.parametrize("taille", TAILLES)
def test_fiche_page_du_livre_et_preparer(navigateur, adresse, taille):
    page, erreurs = ouvrir(navigateur, adresse, taille)
    page.goto(adresse + "/#/cocktails")
    page.locator("ul[aria-label=Recettes] li").filter(has_text="Mexican Mule").click()
    page.get_by_text("p. 12-13").wait_for()                                     # recette à cheval sur deux pages
    page.get_by_text("Mexique").first.wait_for()
    page.get_by_role("button", name="Un verre de plus").click()
    page.get_by_text("10 cl").wait_for()                                         # 5 cl de tequila pour deux verres
    sans_debordement(page)
    page.get_by_role("link", name="Préparer").click()
    page.get_by_text("Étape 1 sur 1").wait_for()
    page.get_by_text("10 cl", exact=False).first.wait_for()                      # le nombre de verres suit
    case = page.get_by_role("checkbox").first
    case.click()
    assert case.get_attribute("aria-checked") == "true"
    assert page.get_by_role("navigation", name="Sections").count() == 0          # rien entre le pouce et le bouton
    sans_debordement(page)
    page.get_by_role("link", name="Quitter").click()
    page.get_by_role("button", name="Corriger").wait_for()
    assert erreurs == []


@pytest.mark.parametrize("taille", TAILLES)
def test_par_lieu_et_carte(navigateur, adresse, taille):
    page, erreurs = ouvrir(navigateur, adresse, taille)
    page.emulate_media(reduced_motion="reduce")                                      # le zoom ne s'anime pas : le test n'attend rien
    page.goto(adresse + "/#/cocktails/lieux")
    page.get_by_role("button", name="Mexique").click()
    page.locator("ul[aria-label='Recettes du lieu'] li").filter(has_text="Mexican Mule").wait_for()
    # Ouvrir le cocktail puis Retour : le pays reste choisi et ses cocktails restent affichés
    page.locator("ul[aria-label='Recettes du lieu'] a").filter(has_text="Mexican Mule").click()
    page.get_by_role("link", name="Retour").click()
    page.locator("ul[aria-label='Recettes du lieu'] li").filter(has_text="Mexican Mule").wait_for()
    assert page.get_by_role("button", name="Mexique").get_attribute("aria-pressed") == "true"
    page.get_by_role("button", name="Carte").click()
    carte = page.locator("svg[aria-label^='Carte du monde des cocktails']")
    carte.wait_for()
    assert carte.locator("path").count() > 100                                    # les pays sont dessinés, hors ligne
    assert carte.get_by_role("button", name="Mexique : 1").count() == 1           # le pays qui a un cocktail est cliquable
    assert page.locator("svg[role=img]").count() == 0                              # la carte est un groupe de boutons, pas une image
    # La carte s'est centrée sur le pays choisi : zoomée, avec les noms des pays
    page.locator("svg text").filter(has_text="Mexique").wait_for()
    page.get_by_role("button", name="Recentrer la carte").click()
    page.wait_for_function("document.querySelectorAll('svg text').length === 0")
    page.get_by_role("button", name="Zoomer", exact=True).click()
    page.get_by_role("button", name="Zoomer", exact=True).click()
    page.locator("svg text").first.wait_for()
    page.wait_for_timeout(600)                                                     # fin de l'animation du zoom
    zoom = carte.locator("g").first.get_attribute("transform")
    # Retour depuis une fiche avec la carte : carte toujours affichée, au même zoom
    page.locator("ul[aria-label='Recettes du lieu'] a").first.click()
    page.get_by_role("link", name="Retour").click()
    carte.wait_for()
    assert carte.locator("g").first.get_attribute("transform") == zoom
    sans_debordement(page)
    assert erreurs == []


@pytest.mark.parametrize("taille", TAILLES)
def test_pastilles_faisable_et_favori(navigateur, adresse, taille):
    page, erreurs = ouvrir(navigateur, adresse, taille)
    faisables = page.locator("ul[aria-label='Faisables maintenant'] li")
    assert faisables.first.get_by_text("Faisable avec ton bar").count() == 1
    page.goto(adresse + "/#/cocktails")
    daiquiri = page.locator("li").filter(has_text="Daïquiri de la maison").first
    coeur = daiquiri.get_by_role("button", name=re.compile("favori$"))
    coeur.wait_for()
    assert coeur.get_attribute("aria-pressed") == "true"                         # le favori de la démonstration
    assert daiquiri.get_by_text("Faisable avec ton bar").count() == 1
    sans_debordement(page)
    assert erreurs == []


@pytest.mark.parametrize("taille", TAILLES)
def test_coeur_sur_la_vignette(navigateur, adresse, taille):
    """0.13.0 : le cœur met en favori depuis la liste, sans ouvrir la fiche ; gardé par le serveur ; remis comme avant."""
    page, erreurs = ouvrir(navigateur, adresse, taille)
    liste = page.locator("ul[aria-label='Faisables maintenant'] li")
    carte = liste.filter(has=page.locator("button[aria-pressed=false]")).first
    nom = carte.locator("p.carte-nom-petit").inner_text()
    titre = carte.get_by_role("button").get_attribute("aria-label")
    coeur = page.get_by_role("button", name=titre, exact=True)
    adresse_avant = page.url
    with page.expect_response(re.compile("/favori$")) as rep:
        coeur.click()
    assert rep.value.ok and coeur.get_attribute("aria-pressed") == "true"
    assert page.url == adresse_avant                                             # la fiche ne s'est pas ouverte
    assert page.locator("a button").count() == 0
    boite = coeur.bounding_box()
    image = carte.locator("a > div").first.bounding_box() if taille == "pc" else None
    assert boite["width"] >= 40 and boite["height"] >= 40
    if image:
        assert image["y"] < boite["y"] and boite["y"] + boite["height"] <= image["y"] + image["height"] + 1
    page.reload()
    coeur.wait_for()
    assert coeur.get_attribute("aria-pressed") == "true"                         # gardé par le serveur
    page.get_by_role("button", name="Favoris", exact=True).click()
    page.wait_for_timeout(150)
    assert nom in [t.strip() for t in liste.locator("p.carte-nom-petit").all_inner_texts()]
    with page.expect_response(re.compile("/favori$")):
        coeur.click()                                                             # remis comme avant : quitte la liste filtrée
    page.wait_for_function("(n) => ![...document.querySelectorAll(\"ul[aria-label='Faisables maintenant'] p.carte-nom-petit\")].some((p) => p.innerText === n)", arg=nom)
    sans_debordement(page)
    assert erreurs == []


@pytest.mark.parametrize("taille", TAILLES)
def test_coeur_refuse_par_le_serveur(navigateur, adresse, taille):
    page, erreurs = ouvrir(navigateur, adresse, taille, routes={"/favori$": (500, {"detail": "Base illisible."})})
    coeur = page.locator("ul[aria-label='Faisables maintenant'] button[aria-pressed=false]").first
    titre = coeur.get_attribute("aria-label")
    coeur.click()
    page.get_by_role("alert").filter(has_text="Favori non enregistré : Base illisible.").wait_for()
    assert page.get_by_role("button", name=titre, exact=True).get_attribute("aria-pressed") == "false"   # l'ancien état revient
    assert erreurs == []


@pytest.mark.parametrize("taille", TAILLES)
def test_recherche_dans_cocktails(navigateur, adresse, taille):
    """0.13.0 : recherche par nom, sans accent, gardée au retour d'une fiche, avec une phrase quand rien ne correspond."""
    page, erreurs = ouvrir(navigateur, adresse, taille, "cocktails")
    liste = page.locator("ul[aria-label=Recettes] li")
    champ = page.get_by_role("searchbox", name="Chercher un cocktail")
    champ.wait_for()
    total = liste.count()
    champ.fill("DAIQUIRI")
    page.wait_for_timeout(150)
    noms = liste.locator("p.carte-nom-petit").all_text_contents()
    assert 0 < len(noms) < total and all("aïquiri" in n for n in noms)
    liste.first.locator("a").click()
    page.get_by_role("link", name="Retour").click()
    champ.wait_for()
    assert champ.input_value() == "DAIQUIRI" and liste.count() == len(noms)
    champ.fill("zzz")
    page.get_by_text("Aucun cocktail avec cette recherche et ces filtres.").wait_for()
    champ.fill("")
    page.wait_for_timeout(150)
    assert liste.count() == total
    sans_debordement(page)
    assert erreurs == []


@pytest.mark.parametrize("taille", TAILLES)
def test_mon_bar_cocher(navigateur, adresse, taille):
    page, erreurs = ouvrir(navigateur, adresse, taille)
    page.goto(adresse + "/#/mon-bar")
    statut = page.locator("p[role=status]").first
    statut.wait_for()
    avant = statut.inner_text()
    case = page.locator("ul[aria-label='Apéritif amer']").get_by_role("checkbox", name="Campari")
    case.click()
    page.wait_for_function("(a) => document.querySelector('p[role=status]').innerText !== a", arg=avant)
    case.click()                                                                  # remis comme avant
    page.wait_for_function("(a) => document.querySelector('p[role=status]').innerText === a", arg=avant)
    sans_debordement(page)
    assert erreurs == []



@pytest.mark.parametrize("taille", TAILLES)
def test_a_traiter_ouvert_sur_une_tuile(navigateur, adresse, taille):
    """Contrat 4 : l'Anneau ouvre « #/a-traiter?tuile=<id> » ; l'écran « À traiter » s'affiche, la tuile existe."""
    page, erreurs = ouvrir(navigateur, adresse, taille)
    page.goto(adresse + "/#/a-traiter?tuile=ingredient")
    page.get_by_role("heading", name="À traiter").wait_for()
    page.locator("#ingredient").wait_for()
    assert page.locator("#ingredient").get_by_text("Nouveaux ingrédients").count() == 1
    sans_debordement(page)
    assert erreurs == []


@pytest.mark.parametrize("taille", TAILLES)
def test_reglages_par_blocs_et_restaurer(navigateur, adresse, taille):
    """Réglages (0.11.0) : Le bar, Carte des invités, Restaurer, Journal, État, version et déconnexion ; la restauration se compare sans s'appliquer."""
    page, erreurs = ouvrir(navigateur, adresse, taille, "reglages")
    page.get_by_role("heading", name="Réglages", level=1).wait_for()
    titres = page.get_by_role("heading", level=2).all_inner_texts()
    assert titres[:4] == ["Le bar", "Carte des invités", "Restaurer les réglages", "Journal"] and "État" in titres
    assert page.get_by_role("switch").count() == 0                              # la recherche d'origine est sous la fiche Wikidata
    page.get_by_role("button", name="Voir les sauvegardes").click()
    choix = page.get_by_label("Sauvegarde du")
    choix.wait_for()
    choix.select_option("2026-11-14")
    differences = page.locator("ul[aria-label='Différences'] li")
    differences.first.wait_for()
    texte = differences.first.inner_text().replace("\n", " ")
    assert "Recherche d'origine dans Wikidata" in texte and "oui" in texte and "non" in texte
    assert not re.search(r"recherche_web", page.inner_text("body"))             # jamais le nom technique d'un réglage
    page.get_by_role("button", name="Restaurer", exact=True).wait_for()          # pas cliqué : le serveur est partagé
    sans_debordement(page)
    assert page.get_by_text("Données", exact=True).is_visible()
    assert page.get_by_text("écriture possible").is_visible()
    assert page.get_by_role("button", name="Se déconnecter").is_visible()
    assert erreurs == []


@pytest.mark.parametrize("taille", TAILLES)
def test_equivalence_ajoutee_puis_retiree_au_journal(navigateur, adresse, taille):
    """Une équivalence s'ajoute (une ligne au Journal) et se retire par un BoutonMaintenu (une autre ligne), remise comme trouvée."""
    page, erreurs = ouvrir(navigateur, adresse, taille, "reglages")
    page.get_by_role("heading", name="Le bar", level=2).wait_for()
    page.get_by_label("Premier ingrédient").fill("Sirop de sucre")
    page.get_by_label("Second ingrédient").fill("Sirop d'agave")
    page.get_by_role("button", name="Ajouter", exact=True).click()
    page.get_by_text("Équivalence ajoutée", exact=False).first.wait_for()
    page.get_by_text("Équivalence ajoutée : ", exact=False).nth(1).wait_for()   # la ligne du Journal
    retirer_equivalence(page, taille)
    page.get_by_text("Équivalence retirée :", exact=False).first.wait_for()
    sans_debordement(page)
    assert erreurs == []



@pytest.mark.parametrize("taille", TAILLES)
def test_connexion_des_services(navigateur, adresse, taille):
    """0.11.0 : écran commun (contrat 3) — quatre tuiles : Wikidata, Mistral, les images du PC et les livres (un fichier importé)."""
    page, erreurs = ouvrir(navigateur, adresse, taille, "connexion")
    page.get_by_role("heading", name="Connexion", level=1).wait_for()
    wikidata = ouvrir_fiche(page, "Wikidata")
    wikidata.get_by_text("Ce qui est écrit").wait_for()
    wikidata.get_by_text("Rien chez Wikidata").wait_for()
    wikidata.get_by_role("button", name="Vérifier").click()
    wikidata.get_by_text("Wikidata répond.").wait_for()                         # le faux Wikidata de la démonstration
    wikidata.get_by_text("Répond", exact=True).wait_for()
    mistral = ouvrir_fiche(page, "Mistral")
    mistral.get_by_text("Le texte d'une seule recette").wait_for()
    assert mistral.get_by_text("Relié", exact=True).is_visible()                 # pas essayé : seul Wikidata l'a été
    images = ouvrir_fiche(page, "Images du PC")
    images.get_by_role("button", name="Vérifier").click()
    images.get_by_text("Le moteur d'images du PC répond.").wait_for()
    # Les livres sont un fichier importé : leur contenu et leur date, jamais « Vérifier »
    livres = ouvrir_fiche(page, "Livres de cocktails")
    livres.get_by_text("3 livres", exact=False).wait_for()
    assert livres.get_by_role("button", name="Vérifier").count() == 0
    assert not re.search(r"\d{4}-\d{2}-\d{2}T", livres.inner_text())
    sans_debordement(page)
    assert erreurs == []


@pytest.mark.parametrize("taille", TAILLES)
def test_connexion_livres_gestes_et_reglage_du_lien(navigateur, adresse, taille):
    """Sous les fiches : Importer, Exporter, Supprimer maintenu pour les livres ; le réglage de Wikidata avec son Enregistrer."""
    page, erreurs = ouvrir(navigateur, adresse, taille, "connexion")
    ouvrir_fiche(page, "Livres de cocktails")
    liste = page.locator("ul[aria-label='Livres importés']")
    liste.get_by_text("Cocktails du port", exact=True).wait_for()
    assert page.get_by_role("button", name="Importer", exact=True).count() == 1
    exporter = liste.get_by_role("link", name="Exporter Cocktails du port")
    assert exporter.get_attribute("href").endswith("/fichier")
    assert liste.get_by_role("button", name="Supprimer").count() >= 1             # pas cliqué : le serveur est partagé
    ouvrir_fiche(page, "Wikidata")
    interrupteur = page.get_by_role("switch", name="Recherche d'origine dans Wikidata")
    assert interrupteur.get_attribute("aria-checked") == "true"
    enregistrer = page.locator("form[aria-label^='Réglage'] button[type=submit]")
    assert enregistrer.get_attribute("aria-disabled") == "true"                  # rien n'a changé : pourtour seul
    interrupteur.click()
    assert enregistrer.get_attribute("aria-disabled") is None
    enregistrer.click()
    page.get_by_text("Réglage enregistré.").wait_for()
    interrupteur.click()                                                          # remis comme trouvé
    enregistrer.click()
    page.wait_for_function("() => document.querySelectorAll('[role=status]').length > 0")
    page.goto(adresse + "/#/reglages")
    page.get_by_text("Recherche d'origine dans Wikidata", exact=False).first.wait_for()   # deux lignes du Journal, en français
    sans_debordement(page)
    assert erreurs == []



@pytest.mark.parametrize("taille", TAILLES)
def test_conseils_et_rubriques_du_livre(navigateur, adresse, taille):
    page, erreurs = ouvrir(navigateur, adresse, taille)
    page.goto(adresse + "/#/cocktails/conseils")
    page.get_by_role("link", name="Glace").first.wait_for()                     # le thème (liste repliable, ouverte : peu d'éléments)
    sans_debordement(page)
    page.get_by_role("link", name="Glace").first.click()
    page.get_by_role("heading", name="Glace", level=2).wait_for()
    page.get_by_text("Bible du port, p. 31").wait_for()
    page.get_by_text("un gros glaçon fond plus lentement", exact=False).wait_for()
    sans_debordement(page)
    # La fiche montre la note du livre, le verre, la déco et ce que le livre en dit
    page.goto(adresse + "/#/cocktails")
    page.get_by_role("link", name="Triangle du Port").first.click()
    page.get_by_role("img", name="Note du livre : 4 sur 5").wait_for()
    page.get_by_text("zeste d'orange", exact=True).wait_for()               # mis en capitale par le CSS seulement
    page.get_by_role("heading", name="Dans le livre").wait_for()
    page.get_by_text("Mon avis").wait_for()
    sans_debordement(page)
    assert erreurs == []


@pytest.mark.parametrize("taille", TAILLES)
def test_redeposer_un_livre_deja_importe(navigateur, adresse, taille, tmp_path):
    """Redéposer un livre déjà là : le message propose « Réimporter à neuf » (pas cliqué ici : le serveur est partagé)."""
    from tools.fabrique import livre_scriptorium
    fichier = tmp_path / "cocktails-du-port.epub"
    fichier.write_bytes(livre_scriptorium())
    page, erreurs = ouvrir(navigateur, adresse, taille, "connexion")
    ouvrir_fiche(page, "Livres de cocktails")
    page.locator("input[type=file]").wait_for(state="attached")
    page.locator("input[type=file]").set_input_files(str(fichier))
    page.get_by_text("Ce livre est déjà importé").wait_for()
    page.get_by_role("button", name="Réimporter à neuf").wait_for()
    sans_debordement(page)
    assert erreurs == []



@pytest.mark.parametrize("taille", TAILLES)
def test_preparer_en_litres(navigateur, adresse, taille):
    """Daïquiri de la maison : 6 + 3 + 2 = 11 cl par verre ; 1,1 litre = dix fois la recette (60 cl de rhum)."""
    page, erreurs = ouvrir(navigateur, adresse, taille)
    page.goto(adresse + "/#/cocktails")
    page.locator("ul[aria-label=Recettes] li").filter(has_text="Daïquiri de la maison").first.click()
    page.get_by_role("button", name="Litres").click()
    champ = page.get_by_label("Nombre de litres")
    champ.fill("1,1")
    champ.press("Enter")
    page.get_by_text("≈ 10 verres de 11 cl, avant la glace").wait_for()
    page.get_by_text("60 cl", exact=True).wait_for()
    page.get_by_role("button", name="Un quart de litre de plus").click()           # 1,35 l
    page.get_by_text("73,64 cl", exact=True).wait_for()
    for _ in range(3):
        page.get_by_role("button", name="Un quart de litre de plus").click()       # 2,1 l : les cl passent en litres
    page.get_by_text("1,15 l", exact=True).wait_for()
    sans_debordement(page)
    page.get_by_role("link", name="Préparer").click()                              # le volume suit dans Préparer
    page.get_by_text("1,15 l", exact=False).first.wait_for()
    assert page.get_by_label("Nombre de litres").input_value() == "2,1"
    sans_debordement(page)
    assert erreurs == []


@pytest.mark.parametrize("taille", TAILLES)
def test_liste_de_plus_de_cinq_elements_repliee_puis_ouverte(navigateur, adresse, taille):
    """Socle 0.15.0 : « Il te manque 1 ou 2 ingrédients » (plus de 5 cocktails) part repliée avec son nombre, s'ouvre au clic."""
    page, erreurs = ouvrir(navigateur, adresse, taille)
    en_tete = page.locator("details[data-repliable] > summary", has_text="Il te manque 1 ou 2 ingrédients")
    en_tete.wait_for()
    bloc = en_tete.locator("xpath=..")
    assert bloc.get_attribute("open") is None
    nombre = int(en_tete.locator("span.tabular-nums").inner_text())
    assert nombre > 5
    assert not page.locator("ul[aria-label='Il manque 1 ou 2 ingrédients']").is_visible()
    en_tete.click()
    liste = page.locator("ul[aria-label='Il manque 1 ou 2 ingrédients'] > li")
    liste.first.wait_for()
    assert liste.count() == nombre
    en_tete.click()                                    # un second clic la referme
    assert bloc.get_attribute("open") is None
    sans_debordement(page)
    assert erreurs == []


def maintenir(page, bouton, duree_ms=1800):
    """Appui maintenu au-delà de 1,5 s sur un BoutonMaintenu (souris : le chemin de PC, que Chromium prend aussi à 390 px)."""
    b = bouton.bounding_box()
    page.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
    page.wait_for_timeout(500)                                                    # le nom se déplie au survol
    b = bouton.bounding_box()
    page.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
    page.mouse.down()
    page.wait_for_timeout(duree_ms)
    page.mouse.up()


def retirer_equivalence(page, taille):
    liste = page.locator("ul[aria-label='Équivalences déclarées']")
    liste.wait_for()
    maintenir(page, liste.get_by_role("button", name="Retirer").first)
    page.wait_for_function("() => !document.querySelector(\"ul[aria-label='Équivalences déclarées']\")")


# ---------------------------------------------------------------- 0.11.0 : charte 0.17 (rail, écran d'ouverture, À traiter, changelog)

ISO = re.compile(r"\d{4}-\d{2}-\d{2}(T|\b)")
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
PAGES = ["a-traiter", "au-bar", "cocktails", "cocktails/lieux", "cocktails/conseils", "cocktails/images", "mon-bar", "connexion", "reglages", "cocktail/1"]


@pytest.mark.parametrize("taille", TAILLES)
def test_ordre_du_menu_et_rail(navigateur, adresse, taille):
    page, erreurs = ouvrir(navigateur, adresse, taille, "mon-bar")
    entrees = page.locator("nav[aria-label=Sections] > a")
    noms = [e.get_attribute("aria-label").split(",")[0] for e in entrees.all()]
    assert noms == ["À traiter", "Au bar", "Invités", "Cocktails", "Mon bar", "Connexion", "Réglages"]    # À traiter d'abord, Réglages en dernier
    assert page.locator("nav[aria-label=Sections] > a[aria-current=page]").get_attribute("aria-label") == "Mon bar"
    if taille == "pc":
        rail = page.get_by_role("navigation", name="Sections")
        assert rail.locator("img[src='/icone.svg']").is_visible()                  # l'icône de l'appli, puis son nom
        assert rail.get_by_text("Comptoir", exact=True).first.is_visible()
        assert re.fullmatch(r"Comptoir \d+\.\d+\.\d+", rail.locator("[data-version]").inner_text().strip())
    else:
        assert not page.locator("nav[aria-label=Sections] img").is_visible()
        page.goto(adresse + "/#/reglages")
        page.get_by_role("button", name=re.compile("Nouveautés de la version")).wait_for()   # iPhone : la version est en bas de Réglages
    sans_debordement(page)
    assert erreurs == []
    page.close()


def test_ecran_d_ouverture_et_adresses_precises(navigateur, adresse):
    page, erreurs = ouvrir(navigateur, adresse, "pc")
    page.goto(adresse + "/#/")                                                   # adresse vide : l'écran principal, Au bar
    page.get_by_role("heading", level=1, name="Au bar").wait_for()
    page.goto(adresse + "/#/a-traiter?tuile=ingredient")                         # adresse précise : l'écran demandé
    page.get_by_role("heading", level=1, name="À traiter").wait_for()
    page.goto(adresse + "/#/reglages")
    page.get_by_role("heading", level=1, name="Réglages").wait_for()
    page.goto(adresse + "/#/nimporte-quoi")                                       # adresse inconnue : réécrite vers l'écran principal
    page.get_by_role("heading", level=1, name="Au bar").wait_for()
    assert page.evaluate("location.hash") == "#/au-bar"
    assert erreurs == []
    page.close()


@pytest.mark.parametrize("taille", ["pc", "iphone"])
def test_a_traiter_tuile_donnees_et_compteur(navigateur, adresse, taille):
    """Le dossier de données refuse l'écriture : une tuile « donnees » qui explique, et le compteur du rail la compte (contrat 4)."""
    tuiles = {"tuiles": [{"type": "donnees", "nom": "Dossier de données", "nombre": 1},
                         {"type": "recette", "nom": "Recettes à vérifier", "nombre": 0}], "elements": []}
    maison = {"contrat": 4, "lien": "#/a-traiter", "total": 1, "le": "2026-12-20T10:00:00+00:00",
              "tuiles": [{"id": "donnees", "nom": "Dossier de données", "nombre": 1, "lien": "#/a-traiter?tuile=donnees"}]}
    page, erreurs = ouvrir(navigateur, adresse, taille, "a-traiter?tuile=donnees",
                           routes={r"/api/a-traiter$": (200, tuiles), r"/api/maison/a-traiter$": (200, maison)})
    page.get_by_text("Le dossier de données refuse l'écriture").wait_for()
    assert page.locator("#donnees").is_visible()
    assert page.get_by_text("Recettes à vérifier").count() == 0                   # une tuile à 0 ne s'affiche pas
    assert page.locator("nav[aria-label=Sections] > a[aria-label='À traiter, 1']").count() == 1
    sans_debordement(page)
    assert erreurs == []
    page.close()


@pytest.mark.parametrize("taille", ["pc", "iphone"])
def test_a_traiter_rien(navigateur, adresse, taille):
    rien = {"tuiles": [{"type": "recette", "nom": "Recettes à vérifier", "nombre": 0}], "elements": []}
    maison = {"contrat": 4, "lien": "#/a-traiter", "total": 0, "tuiles": [], "le": "2026-12-20T10:00:00+00:00"}
    page, erreurs = ouvrir(navigateur, adresse, taille, "a-traiter",
                           routes={r"/api/a-traiter$": (200, rien), r"/api/maison/a-traiter$": (200, maison)})
    page.get_by_text("Rien à traiter.").wait_for()
    assert page.get_by_role("main").get_by_role("button").count() == 0            # une bonne nouvelle : aucune action
    assert page.get_by_role("main").get_by_role("link").count() == 0
    assert erreurs == []
    page.close()


MD = {"version": "0.11.0", "versions": [
    {"version": "0.11.0", "date": "2026-12-20", "titre": "Essai",
     "texte": "- **Gras** et `code`\n- <img src=x onerror=window.pirate=1> [piège](javascript:window.pirate=2) [sûr](https://example.org/a)"}]}


@pytest.mark.parametrize("taille", ["pc", "iphone"])
def test_changelog_depuis_la_version(navigateur, adresse, taille):
    page, erreurs = ouvrir(navigateur, adresse, taille, "reglages", routes={r"/api/changelog$": (200, MD)})
    ouvreur = page.locator("[data-version]") if taille == "pc" else page.get_by_role("button", name=re.compile("Nouveautés de la version"))
    ouvreur.click()
    dialogue = page.get_by_role("dialog")
    dialogue.get_by_text("Gras", exact=True).wait_for()
    assert "20 déc. 2026" in dialogue.inner_text() and not ISO.search(dialogue.inner_text())
    assert page.evaluate("window.pirate") is None                                  # rien du texte ne s'exécute
    assert dialogue.locator("img, script").count() == 0
    page.keyboard.press("Escape")
    dialogue.wait_for(state="detached")
    assert erreurs == []
    page.close()


@pytest.mark.parametrize("page_hash", PAGES)
@pytest.mark.parametrize("taille", ["pc", "iphone"])
def test_aucune_date_machine_ni_identifiant_a_l_ecran(navigateur, adresse, taille, page_hash):
    page, erreurs = ouvrir(navigateur, adresse, taille, page_hash)
    page.wait_for_timeout(700)
    page.evaluate("document.querySelectorAll('details').forEach((d) => { d.open = true })")
    page.wait_for_timeout(200)
    texte = page.inner_text("body")
    assert not ISO.search(texte), ISO.search(texte)
    assert not UUID.search(texte)
    assert "COMPTOIR_" not in texte and "/data" not in texte and "/home/" not in texte      # ni variable, ni chemin, ni adresse interne
    sans_debordement(page)                                                          # y compris à 390 px
    assert erreurs == []
    page.close()


@pytest.mark.parametrize("page_hash", PAGES + ["a-traiter/ingredient", "a-traiter/recette"])
@pytest.mark.parametrize("taille", ["pc", "iphone"])
def test_un_seul_bouton_plein_par_bloc_et_hauteur_commune(navigateur, adresse, taille, page_hash):
    page, erreurs = ouvrir(navigateur, adresse, taille, page_hash)
    page.wait_for_timeout(700)
    plein = page.evaluate("""() => {
        const sonde = document.createElement('i'); sonde.style.background = 'var(--primary)'; document.body.append(sonde)
        const primaire = getComputedStyle(sonde).backgroundColor; sonde.remove()
        const sortie = []
        const BLOC = 'section, [data-bloc]'                       // un bloc : une section, ou une carte marquée data-bloc
        for (const bloc of document.querySelectorAll(BLOC)) {
          const n = [...bloc.querySelectorAll('[data-slot=button]')].filter((b) =>
            b.closest(BLOC) === bloc && !b.hasAttribute('aria-pressed') && getComputedStyle(b).backgroundColor === primaire).length   // 0.17.9 : un bouton à bascule choisi est un état, pas un geste
          if (n > 1) sortie.push((bloc.getAttribute('aria-label') || bloc.querySelector('h2')?.textContent || '?') + ' : ' + n)
        }
        return sortie
    }""")
    assert plein == [], f"plus d'un bouton plein dans : {plein}"
    hauteurs = page.evaluate("""() => [...document.querySelectorAll('[data-slot=button]')]
        .filter((b) => b.getBoundingClientRect().height > 0 && !b.matches('[class*=size-]') && !b.getAttribute('aria-label') && !b.matches('[role=checkbox]'))
        .map((b) => Math.round(b.getBoundingClientRect().height))""")
    attendu = 40 if taille == "pc" else 44
    assert set(hauteurs) <= {attendu}, (attendu, sorted(set(hauteurs)))
    assert erreurs == []
    page.close()


def test_couleur_prune_et_contrastes(navigateur, adresse):
    """--app est la prune #974e89 ; --app-texte et --app-contraste tiennent 4,5:1 (texte sur la carte, texte sur --app)."""
    page, erreurs = ouvrir(navigateur, adresse, "pc", "mon-bar")
    page.wait_for_timeout(300)
    couleurs = page.evaluate("""() => {
        const toile = document.createElement('canvas').getContext('2d', { willReadFrequently: true })
        const lire = (v) => { const e = document.createElement('i'); e.style.color = v; document.body.append(e)
          toile.clearRect(0, 0, 1, 1); toile.fillStyle = getComputedStyle(e).color; e.remove(); toile.fillRect(0, 0, 1, 1)
          const [r, g, b] = toile.getImageData(0, 0, 1, 1).data; return `rgb(${r}, ${g}, ${b})` }
        return { app: lire('var(--app)'), texte: lire('var(--app-texte)'), contraste: lire('var(--app-contraste)'), carte: lire('var(--card)') }
    }""")
    def rgb(c):
        n = [float(x) for x in re.findall(r"[\d.]+", c)[:3]]
        if "oklch" in c or "color(" in c:
            raise AssertionError(c)
        return n
    def lum(c):
        def f(v):
            v /= 255
            return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
        r, g, b = [f(x) for x in rgb(c)]
        return 0.2126 * r + 0.7152 * g + 0.0722 * b
    def rapport(a, b):
        x, y = sorted((lum(a), lum(b)), reverse=True)
        return (x + 0.05) / (y + 0.05)
    assert couleurs["app"] == "rgb(151, 78, 137)"                                    # #974e89
    assert rapport(couleurs["app"], couleurs["carte"]) >= 3                          # fonds pleins et pourtours : 3,04:1
    assert rapport(couleurs["texte"], couleurs["carte"]) >= 4.5
    assert rapport(couleurs["contraste"], couleurs["app"]) >= 4.5
    assert erreurs == []
    page.close()


# ---------------------------------------------------------------- 0.11.1 : boutons à bascule (socle 0.17.9)

_RVB = """(couleur) => { const c = document.createElement('canvas'); c.width = c.height = 1
    const x = c.getContext('2d', {colorSpace: 'srgb'}); x.clearRect(0, 0, 1, 1); x.fillStyle = couleur; x.fillRect(0, 0, 1, 1)
    return [...x.getImageData(0, 0, 1, 1).data] }"""


def _lum(c):
    def f(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2])


def _contraste(a, b):
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


@pytest.mark.parametrize("taille", TAILLES)
def test_filtres_a_bascule_prune(navigateur, adresse, taille):
    page, erreurs = ouvrir(navigateur, adresse, taille)
    page.mouse.move(0, 0)
    rvb = lambda c: page.evaluate(_RVB, c)
    css = """(b) => { const s = getComputedStyle(b); const r = getComputedStyle(document.documentElement)
        return {fond: s.backgroundColor, texte: s.color, bord: s.borderTopColor, app: r.getPropertyValue('--app'),
                appTexte: r.getPropertyValue('--app-texte'), contraste: r.getPropertyValue('--app-contraste')} }"""
    favoris = page.get_by_role("button", name="Favoris", exact=True)
    alcool = page.get_by_role("button", name="Sans alcool", exact=True)
    favoris.wait_for()
    assert favoris.get_attribute("aria-pressed") == "false" and alcool.get_attribute("aria-pressed") == "false"
    p = page.evaluate(css, favoris.element_handle())
    app = rvb(p["app"])
    assert app[:3] == [0x97, 0x4e, 0x89]                                     # prune #974e89
    assert rvb(p["fond"])[3] == 0 and rvb(p["bord"]) == app and rvb(p["texte"]) == rvb(p["appTexte"])
    assert _contraste(rvb(p["texte"]), rvb("#1f1c19")) >= 4.5
    alcool.click()
    page.mouse.move(0, 0)
    page.wait_for_timeout(500)
    assert alcool.get_attribute("aria-pressed") == "true"
    c = page.evaluate(css, alcool.element_handle())
    assert rvb(c["fond"]) == app and rvb(c["bord"]) == app and rvb(c["texte"]) == rvb(c["contraste"])
    assert _contraste(rvb(c["texte"]), rvb(c["fond"])) >= 4.5
    # la liste déroulante des spiritueux n'est pas une bascule ; « Par lieu » est un lien, sans aria-pressed
    assert page.locator("select").first.get_attribute("aria-pressed") is None
    assert page.get_by_role("link", name="Par lieu").get_attribute("aria-pressed") is None
    # les pastilles des Cocktails (Favoris) suivent la même règle
    page.goto(adresse + "/#/cocktails")
    fav = page.get_by_role("button", name="Favoris", exact=True)
    fav.wait_for()
    fav.click()
    page.mouse.move(0, 0)
    page.wait_for_timeout(500)
    assert rvb(page.evaluate(css, fav.element_handle())["fond"]) == app
    sans_debordement(page)
    assert erreurs == []
    page.close()


@pytest.mark.parametrize("taille", ["pc", "iphone"])
def test_nouveau_lieu_dans_les_origines(navigateur, adresse, taille):
    """0.12.0 : l'origine inconnue est un bouton normal (contour de l'appli, mention lisible), « Aucune » un lien placé
    après ; un clic ajoute le lieu et règle la question ; annulé depuis le Journal pour le serveur partagé."""
    page, erreurs = ouvrir(navigateur, adresse, taille, "a-traiter/origine")
    bouton = page.get_by_role("button", name="Arizona · nouveau lieu")
    bouton.wait_for()
    style, bord, primaire = bouton.evaluate("""(b) => {
        const sonde = document.createElement('i'); sonde.style.color = 'var(--primary)'; document.body.append(sonde)
        const primaire = getComputedStyle(sonde).color; sonde.remove()
        return [getComputedStyle(b).borderStyle, getComputedStyle(b).borderTopColor, primaire] }""")
    assert style == "solid" and bord == primaire                                # le contour de l'appli
    aucune = page.locator("[data-bloc]", has=bouton).get_by_role("button", name="Aucune")
    assert aucune.evaluate("(b) => getComputedStyle(b).borderTopColor") in ("rgba(0, 0, 0, 0)", "transparent")
    assert aucune.bounding_box()["y"] >= bouton.bounding_box()["y"]
    sans_debordement(page)
    bouton.click()
    bouton.wait_for(state="detached")
    page.evaluate("""async () => {
        const l = (await (await fetch('/api/journal')).json()).lignes.find((x) => x.phrase.includes('Arizona'))
        await fetch(`/api/journal/${l.id}/annuler`, { method: 'POST' }) }""")
    assert erreurs == []
    page.close()


def test_doseur_regle(navigateur, adresse):
    """0.15.0 : gros côté 3 cl, petit côté 1,5 cl (plein ou à moitié) ; ≈ si ce n'est pas juste, vide si le doseur ne sert pas."""
    source = (Path(__file__).parents[1] / "frontend/src/lib/doseur.js").read_text(encoding="utf-8").replace("export ", "")
    page = navigateur.new_page()
    attendus = {0.5: "", 0.75: "½ petit", 1: "≈ ½ petit", 1.5: "1 petit", 2: "≈ 1 petit + ½ petit", 3: "1 gros", 3.5: "≈ 1 gros + ½ petit",
                4.5: "1 gros + 1 petit", 6: "2 gros", 18: "6 gros", 50: "verre mesureur"}
    for cl, texte in attendus.items():
        assert page.evaluate(f"() => {{ {source}\n return doseur({{ quantite: {cl}, unite: 'cl' }}) }}") == texte, cl
    assert page.evaluate(f"() => {{ {source}\n return [doseur({{ quantite: 1, unite: 'shot' }}), doseur({{ quantite: 2, unite: 'trait' }}), doseur({{ quantite: null, unite: '' }})] }}") == ["1 gros", "", ""]
    page.close()


@pytest.mark.parametrize("taille", TAILLES)
def test_doseur_fiche_et_preparer(navigateur, adresse, taille):
    """0.15.0 : tableau de la fiche, repère recalculé avec le nombre de verres, repris dans Préparer."""
    page, erreurs = ouvrir(navigateur, adresse, taille, "cocktails")
    page.locator("ul[aria-label=Recettes] li").filter(has_text="Daïquiri de la maison").first.locator("a").click()
    tableau = page.get_by_role("table")
    tableau.wait_for()
    assert tableau.get_by_role("columnheader").all_inner_texts() == ["Quantité", "Doseur", "Ingrédient"]
    rhum = tableau.get_by_role("row").filter(has_text="rhum")
    print(tableau.inner_text())
    avant = rhum.get_by_role("cell").nth(1).inner_text()
    assert "gros" in avant
    page.get_by_role("button", name="Un verre de plus").click()
    assert rhum.get_by_role("cell").nth(1).inner_text() != avant
    sans_debordement(page)
    page.screenshot(path=f"/tmp/doseur-{taille}.png", full_page=True)
    deux = rhum.get_by_role("cell").nth(1).inner_text()
    page.get_by_role("link", name="Préparer").click()
    page.get_by_role("checkbox").filter(has_text="rhum").get_by_text(deux, exact=True).wait_for()
    sans_debordement(page)
    page.screenshot(path=f"/tmp/preparer-{taille}.png", full_page=True)
    assert erreurs == []
    page.close()


@pytest.mark.parametrize("taille", TAILLES)
def test_image_fabriquee_depuis_la_fiche(navigateur, adresse, taille):
    """0.14.0 : Générer, suivre, voir l'image (fiche et liste), basculer vers la photo du livre, retirer (remis comme avant)."""
    page, erreurs = ouvrir(navigateur, adresse, taille, "cocktails")
    page.locator("ul[aria-label=Recettes] li").filter(has_text="Daïquiri de la maison").first.locator("a").click()   # a une photo du livre
    image = page.locator("article img").first
    page.get_by_role("button", name="Générer une image").wait_for()
    assert "/api/photos/" in image.get_attribute("src")
    page.get_by_role("button", name="Générer une image").click()
    page.get_by_role("status").filter(has_text="Le PC peint l'image").wait_for()
    page.get_by_role("button", name="Image générée").wait_for(timeout=15000)
    assert "/api/illustrations/" in image.get_attribute("src")
    assert page.evaluate("document.querySelector('article img').naturalWidth") == 768
    page.get_by_role("button", name="Photo du livre").click()
    assert "/api/photos/" in image.get_attribute("src")
    sans_debordement(page)
    page.goto(adresse + "/#/cocktails")
    vignette = page.locator("ul[aria-label=Recettes] li").filter(has_text="Daïquiri de la maison").first
    vignette.locator("img[src*='/api/illustrations/']").wait_for()
    vignette.locator("a").click()
    page.get_by_role("button", name="Refaire l'image").wait_for()
    retirer = page.get_by_role("button", name="Retirer l'image")
    retirer.focus()
    page.keyboard.down("Enter")
    page.wait_for_timeout(1800)
    page.keyboard.up("Enter")
    page.get_by_role("button", name="Générer une image").wait_for()
    assert "/api/photos/" in image.get_attribute("src")
    assert erreurs == []


@pytest.mark.parametrize("taille", TAILLES)
def test_suivi_des_images(navigateur, adresse, taille):
    """0.16.0 : image en cours, file, puis traitées ; « depuis ma dernière visite » ne garde que ce qui suit la dernière présence."""
    page, erreurs = ouvrir(navigateur, adresse, taille, "cocktails")
    page.evaluate("""async () => {
        const l = (await (await fetch('/api/recettes')).json()).recettes.slice(0, 4)
        for (const r of l) await fetch(`/api/recettes/${r.id}/illustration`, { method: 'POST' }) }""")
    page.get_by_role("link", name="Images", exact=True).click()
    page.locator("ol[aria-label=\"File d'attente\"] li").first.wait_for()
    page.get_by_text(re.compile(r"^depuis \d+ s$")).wait_for()
    sans_debordement(page)
    page.screenshot(path=f"/tmp/images-{taille}.png", full_page=True)
    page.get_by_text("Aucune image en cours.").wait_for(timeout=30000)
    traitees = page.locator("ul[aria-label='Images traitées'] li")
    assert traitees.count() >= 3                                              # la 4e recette n'a aucun ingrédient reconnu
    sans_debordement(page)
    page.screenshot(path=f"/tmp/images-fini-{taille}.png", full_page=True)
    # Une heure plus tard : la dernière présence est après ces images, il n'y a rien de neuf ; « Tout » les retrouve
    page.evaluate("localStorage.setItem('comptoir.visite', JSON.stringify({ vue: Date.now() + 1000, depuis: 0 }))")
    page.clock.install()
    page.clock.set_fixed_time(time.time() + 3600)
    page.reload()
    page.get_by_text(re.compile("0 image réussie, depuis le")).wait_for()
    assert traitees.count() == 0
    page.get_by_role("button", name="Tout", exact=True).click()
    traitees.nth(2).wait_for()
    assert erreurs == []
    page.close()


@pytest.mark.parametrize("taille", TAILLES)
def test_lancer_le_pc_depuis_images(navigateur, adresse, taille):
    """0.29.0 : générer, refaire les anciennes, contrôler ; l'image deux fois douteuse arrive dans À traiter et se garde."""
    page, erreurs = ouvrir(navigateur, adresse, taille, "cocktails/images")
    lancer = page.locator("section[aria-labelledby=titre-lancer]")
    lancer.get_by_text("Le PC est allumé et prêt.").wait_for()
    sans_debordement(page)
    if lancer.get_by_role("button", name="Tout générer").count():
        lancer.get_by_role("button", name="Tout générer").click()
        lancer.get_by_text(re.compile("ajoutées? à la file")).wait_for()
        lancer.get_by_text("Tous les cocktails ont une image, ou sont en file").wait_for()
    page.get_by_text("Aucune image en cours.").wait_for(timeout=60000)
    page.screenshot(path=f"/tmp/lancer-{taille}.png", full_page=True)
    bouton = lancer.get_by_role("button", name="Contrôler")
    if bouton.count():
        bouton.click()
        lancer.get_by_text(re.compile("^\\d+ images? envoyées? au contrôle\\.$")).wait_for()
    lien = lancer.get_by_role("link", name=re.compile("dans À traiter$"))
    lien.wait_for(timeout=90000)
    for _ in range(180):
        if page.evaluate("async () => { const i = await (await fetch('/api/images')).json(); return !i.en_cours && !i.attente_total && !i.controle.en_cours && !i.controle.attente }"):
            break
        page.wait_for_timeout(500)
    lancer.get_by_text(re.compile("au contrôle|à la file")).wait_for(state="detached")      # la confirmation ne reste pas
    lien.click()
    page.get_by_text(re.compile("^L'IA a vu :")).first.wait_for()
    page.wait_for_timeout(300)
    sans_debordement(page)
    page.screenshot(path=f"/tmp/douteuses-{taille}.png")
    n = page.locator("ul[aria-label='Images douteuses'] > li").count()
    page.locator("ul[aria-label='Images douteuses'] input").first.check()
    page.get_by_role("button", name="Garder").click()
    page.wait_for_function("n => document.querySelectorAll(\"ul[aria-label='Images douteuses'] > li\").length < n", arg=n)
    assert erreurs == []
    page.close()


@pytest.mark.parametrize("taille", TAILLES)
def test_trier_les_images_douteuses_par_lot(navigateur, adresse, taille):
    """0.35.0 : filtrer, tout cocher, décocher les ratées, garder le reste d'un coup ; le filtre vide les cases."""
    images = [{"type": "image", "id": f"{n:020x}", "nom": f"{n:020x}-1", "recette_id": n, "recette_titre": f"Cocktail {n}", "ingredients": ["gin", "triple sec"],
               "raison": "3 bouteilles au lieu de 2" if n <= 130 else "boisson verte", "famille": "bouteille" if n <= 130 else "couleur"} for n in range(1, 141)]
    page, erreurs = ouvrir(navigateur, adresse, taille)
    page.route(re.compile("/api/illustrations/"), lambda r: r.fulfill(status=200, content_type="image/svg+xml", body='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 9 9"><rect width="9" height="9" fill="#764"/></svg>'))
    page.route(re.compile("/api/a-traiter$"), lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps({"tuiles": [{"type": "image", "nom": "Images douteuses", "nombre": len(images)}], "elements": images})))
    envois = []

    def repondre(r):
        envois.append(json.loads(r.request.post_data))
        images[:] = [i for i in images if i["id"] not in envois[-1]["images"]]
        r.fulfill(status=200, content_type="application/json", body=json.dumps({"faites": len(envois[-1]["images"]), "impossibles": 0}))
    page.route(re.compile("/api/images/douteuses$"), repondre)
    page.goto(adresse + "/#/a-traiter/image")
    cartes = page.locator("ul[aria-label='Images douteuses'] > li")
    cartes.nth(59).wait_for()
    assert cartes.count() == 60
    page.get_by_role("button", name=re.compile("^Seulement une bouteille de trop")).click()
    page.get_by_role("button", name="Tout cocher (130)").click()
    page.get_by_label("Cocher Cocktail 2", exact=True).uncheck()
    page.get_by_role("button", name="Page suivante").click()
    page.get_by_label("Cocher Cocktail 61", exact=True).uncheck()
    reponse = page.get_by_role("region", name="Réponse pour les images cochées")
    assert "128" in reponse.inner_text()
    sans_debordement(page)
    if os.environ.get("COMPTOIR_CAPTURES"):
        page.screenshot(path=f"{os.environ['COMPTOIR_CAPTURES']}/tri-{taille}.png")
    # La barre du téléphone ne couvre pas la réponse : un vrai clic passe
    reponse.get_by_role("button", name="Garder").click()
    page.get_by_text("128 images gardées.").wait_for()
    assert envois[0]["action"] == "garder" and len(envois[0]["images"]) == 128 and f"{2:020x}" not in envois[0]["images"]
    page.get_by_role("button", name="Tout cocher (2)").click()
    page.get_by_role("button", name=re.compile("^Toutes")).click()
    assert reponse.count() == 0 and cartes.count() == 12
    assert erreurs == []
    page.close()


@pytest.mark.parametrize("taille", TAILLES)
def test_choisir_des_cocktails_pour_les_images(navigateur, adresse, taille):
    """0.17.0 : cocher des cartes (sans ouvrir la fiche), lancer le lot, puis refaire toutes les images depuis Connexion."""
    page, erreurs = ouvrir(navigateur, adresse, taille, "cocktails")
    page.get_by_role("button", name="Choisir pour les images").click()
    lancer = page.locator("section[aria-label='Images des cocktails cochés']").get_by_role("button", name=re.compile("^(Générer|Refaire)"))
    assert lancer.is_disabled()
    cartes = page.locator("ul[aria-label=Recettes] li")
    for nom in ("Brise du Large", "Daïquiri de la maison"):
        cartes.filter(has_text=nom).first.locator("label").click()
    page.get_by_text("2 cochés, environ 1 min").wait_for()
    assert page.url.endswith("#/cocktails")
    page.get_by_label("Chercher un cocktail").fill("citronnade")                 # les coches restent quand la liste change
    page.get_by_text("2 cochés").wait_for()
    page.get_by_role("button", name="Tout cocher").click()
    page.get_by_text("3 cochés").wait_for()
    page.get_by_label("Chercher un cocktail").fill("")
    page.wait_for_timeout(200)
    sans_debordement(page)
    page.screenshot(path=f"/tmp/choix-{taille}.png")
    lancer.click()
    page.get_by_text("3 images ajoutées à la file.").wait_for()
    assert page.locator("ul[aria-label=Recettes] input[type=checkbox]").count() == 0
    page.get_by_role("link", name="Voir la file").click()
    page.get_by_role("button", name="Vider la file").wait_for()
    sans_debordement(page)
    page.screenshot(path=f"/tmp/file-{taille}.png")
    page.get_by_text("Aucune image en cours.").wait_for(timeout=30000)
    page.goto(adresse + "/#/connexion")
    ouvrir_fiche(page, "Images du PC")
    page.get_by_role("button", name="Refaire toutes les images").click()
    page.get_by_text(re.compile("^Refaire les \\d+ images \\?")).wait_for()
    sans_debordement(page)
    page.screenshot(path=f"/tmp/refaire-{taille}.png", full_page=True)
    page.get_by_role("button", name="Annuler").click()
    page.get_by_role("button", name="Refaire toutes les images").click()
    page.get_by_role("button", name="Oui, refaire").click()
    page.get_by_text(re.compile("images ajoutées à la file")).wait_for()
    page.get_by_role("link", name="Voir la file").click()
    page.get_by_text("Aucune image en cours.").wait_for(timeout=30000)
    assert erreurs == []
    page.close()


@pytest.mark.parametrize("taille", TAILLES)
def test_pages_de_soixante(navigateur, adresse, taille):
    """0.27.1 : 130 cocktails, 60 à la fois ; filtre, retour d'une fiche et choix de page."""
    recettes = [{"id": 1000 + n, "titre": f"Verre {n:03d}", "livre": "Grand livre", "livre_id": 1 + n % 2, "pages": f"p. {200 - n}", "photo": False,
                 "illustration": None, "favori": False, "note": 0, "etat": "valide", "sans_alcool": False, "base": None, "evoque": [], "cree_a": []}
                for n in range(130)]
    corps = {"recettes": recettes, "faisables": [r["id"] for r in recettes[:70]], "presque": [], "debloque": [], "bases": []}
    page, erreurs = ouvrir(navigateur, adresse, taille, "cocktails", routes={r"/api/recettes$": (200, corps)})
    liste = page.locator("ul[aria-label='Recettes'] > li")
    noms = page.locator("ul[aria-label='Recettes'] .carte-nom-petit")
    page.get_by_text("130 recettes").wait_for()
    assert liste.count() == 60 and noms.first.inner_text().lower() == "verre 000"
    assert page.get_by_role("button", name="Page précédente").first.is_disabled()
    page.get_by_role("button", name="Page suivante").last.click()
    assert noms.first.inner_text().lower() == "verre 060"
    assert page.locator("ul[aria-label='Recettes']").bounding_box()["y"] < 400                  # remonté en haut de la liste
    sans_debordement(page)
    if os.environ.get("COMPTOIR_CAPTURES"):
        page.screenshot(path=f"{os.environ['COMPTOIR_CAPTURES']}/pages-{taille}.png")
    page.evaluate("location.hash = '#/cocktail/1'")
    page.get_by_text("Retour").wait_for()
    page.go_back()
    page.get_by_text("130 recettes").wait_for()
    assert noms.first.inner_text().lower() == "verre 060"                                        # la page est gardée
    page.get_by_label("Aller à la page").first.select_option("3")
    assert liste.count() == 10
    page.get_by_placeholder("Chercher un cocktail").fill("verre 0")
    page.get_by_text("100 recettes").wait_for()
    assert noms.first.inner_text().lower() == "verre 000"                                        # un filtre : page 1
    page.get_by_placeholder("Chercher un cocktail").fill("verre 01")
    page.get_by_text("10 recettes").wait_for()
    assert page.get_by_role("button", name="Page suivante").count() == 0
    page.goto(adresse + "/#/au-bar")
    assert page.locator("ul[aria-label='Faisables maintenant'] > li").count() == 60
    assert erreurs == []
