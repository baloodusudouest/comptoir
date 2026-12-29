"""La carte des invités dans un vrai navigateur : tablette couchée, tablette debout, iPhone ; et le bar qui reçoit la commande.

Serveur à part (python -m tools.demo --invites), dans un autre processus : sa carte est plus longue que celle des autres essais."""
from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest

pw = pytest.importorskip("playwright.sync_api")
RACINE = Path(__file__).resolve().parents[1]
pytestmark = pytest.mark.skipif(not (RACINE / "app" / "static" / "invites.html").exists(), reason="interface non compilée")
TAILLES = {"couchee": (1194, 834), "debout": (834, 1194), "iphone": (390, 844)}


@pytest.fixture(scope="module")
def bar():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    p = subprocess.Popen([sys.executable, "-m", "tools.demo", str(port), "--invites"], cwd=RACINE)
    c = httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=10)
    try:
        for _ in range(150):
            try:
                c.get("/health")
                break
            except httpx.HTTPError:
                time.sleep(0.2)
        c.post("/api/connexion", json={"mot_de_passe": "demo-demo-demo"})
        yield c
    finally:
        p.terminate()


@pytest.fixture(scope="module")
def navigateur():
    with pw.sync_playwright() as p:
        chrome = os.environ.get("CHROME") or shutil.which("google-chrome")
        b = p.chromium.launch(executable_path=chrome, args=["--no-sandbox"]) if chrome else p.chromium.launch()
        yield b
        b.close()


def anonyme(page):
    """« Qui es-tu ? » : aucun des présents."""
    page.get_by_role("button", name="Je ne suis pas là-dessus").click()


def sans_debordement(page):
    assert not page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")


@pytest.mark.parametrize("taille", TAILLES)
def test_de_l_envie_au_verre(bar, navigateur, taille):
    soiree = bar.post("/api/soiree", json={"ouverte": True}).json()
    page = navigateur.new_page(viewport=dict(zip(("width", "height"), TAILLES[taille])))
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.goto(f"{bar.base_url}/invites/{soiree['jeton' if taille == 'iphone' else 'tablette']}")
    page.get_by_role("heading", name="Qui es-tu ?").wait_for()
    assert page.locator(".qui li").count() == 3 and page.locator(".qui li img").count() == 2          # Zoé n'a pas de portrait
    sans_debordement(page)
    _voir(page, f"qui-{taille}")
    anonyme(page)
    page.get_by_role("link", name="Me taper les hôtes").wait_for()
    assert page.locator(".envies a").count() == 8
    sans_debordement(page)
    page.get_by_role("link", name="Me taper les hôtes").click()
    page.locator(".cocktails li").first.wait_for()
    assert page.locator(".cocktails li").count() == 8 and page.locator(".ailleurs").count() == 2
    sans_debordement(page)
    if taille == "couchee":                                                  # tout tient, sans défiler
        assert page.evaluate("document.documentElement.scrollHeight <= window.innerHeight + 1")
    page.locator(".cocktails a").first.click()
    prix = page.locator(".total").inner_text()
    page.get_by_role("button", name="Refuser,").click()
    page.get_by_text("La caisse tire ton prix").wait_for()
    _voir(page, f"caisse-{taille}")
    page.get_by_label("Coupon à détacher").wait_for()
    assert page.locator(".total").inner_text() != prix
    assert page.get_by_role("button", name="Refuser,").count() == 0
    page.wait_for_timeout(900)
    sans_debordement(page)
    _voir(page, f"coupon-{taille}")
    if taille == "couchee":
        assert page.evaluate("document.documentElement.scrollHeight <= window.innerHeight + 1")
    if taille != "debout":                                                    # sinon il garde le deuxième prix
        page.get_by_role("button", name="Détacher le coupon").click()
        assert page.locator(".total").inner_text() == "Envoyer 1 carte postale au bar"
        assert page.get_by_label("Coupon à détacher").count() == 0
        _voir(page, f"detache-{taille}")
    prix = page.locator(".total").inner_text()
    sans_debordement(page)
    page.go_back()                                                            # le bouton retour ramène à la carte, pas dehors
    page.locator(".cocktails a").first.click()
    page.get_by_label("Ton prénom").fill("<i>Zoé</i>")
    page.get_by_role("button", name="J'accepte le prix").click()
    page.get_by_role("heading", name="Le bar est prévenu").wait_for()
    recue = bar.get("/api/soiree").json()["commandes"][-1]
    assert (recue["prenom"], recue["prix"], recue["etat"]) == ("<i>Zoé</i>", prix, "attente")
    if taille == "iphone":
        bar.post(f"/api/soiree/commandes/{recue['id']}", json={"etat": "servie"})
        page.get_by_role("heading", name="Ton verre est prêt").wait_for(timeout=8000)
        page.get_by_role("button", name="Revoir la carte").click()
    else:
        page.get_by_role("button", name="Au suivant").click()
    if taille == "iphone":
        page.get_by_role("heading", name="Ce soir, j'ai envie de").wait_for()
    else:
        page.get_by_role("heading", name="Qui es-tu ?").wait_for()                      # la tablette redemande à chaque ami
    assert erreurs == []


@pytest.mark.parametrize("taille", ("couchee", "iphone"))
def test_le_bar_recoit_et_ferme(bar, navigateur, taille):
    soiree = bar.post("/api/soiree", json={"ouverte": True}).json()
    page = navigateur.new_page(viewport=dict(zip(("width", "height"), TAILLES[taille])))
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.goto(f"{bar.base_url}/")
    page.fill("#mot-de-passe", "demo-demo-demo")
    page.click("button[type=submit]")
    page.get_by_role("region", name="Soirée").wait_for()
    bar.post("/api/soiree", json={"ouverte": False})                          # les commandes des autres essais s'en vont
    soiree = bar.post("/api/soiree", json={"ouverte": True}).json()
    page.reload()
    page.get_by_text("Aucune commande à préparer").wait_for()
    avant = 0
    ami = httpx.Client(base_url=bar.base_url)
    ami.get(f"/invites/{soiree['jeton']}/etat")
    k = ami.get(f"/invites/{soiree['jeton']}/cocktails?envie=moment").json()["cocktails"][0]
    ami.post(f"/invites/{soiree['jeton']}/commandes", json={"recette": k["id"], "envie": k["envie"], "prenom": "<b>Nino</b>"})
    page.get_by_text("<b>Nino</b>").first.wait_for(timeout=5500)              # critère 4 : moins de cinq secondes, et du texte, pas du HTML
    assert page.locator("ul[aria-label='Commandes à préparer'] > li").count() == avant + 1
    page.get_by_role("link", name="Partager le lien").click()                 # vers l'onglet Invités
    codes = page.locator("[data-adresse]")
    codes.first.wait_for()
    assert codes.first.get_attribute("data-adresse").endswith("/invites/" + soiree["jeton"]) and codes.count() == 2
    sans_debordement(page)
    page.get_by_role("button", name="Copier le lien").first.click()
    page.get_by_text("Lien copié").wait_for()
    # L'aperçu est la vraie page des invités, sans menu ; accepter un prix n'y commande rien
    nombre = len(bar.get("/api/soiree").json()["commandes"])
    for appareil in ("Tablette", "Téléphone"):
        page.get_by_role("group", name="Appareil montré").get_by_role("button", name=appareil).click()
        vue = page.frame_locator("iframe[title='Aperçu de la carte des invités']")
        vue.get_by_role("button", name="Je ne suis pas là-dessus").click()
        vue.get_by_role("link", name="Me taper les hôtes").click()
        vue.locator(".cocktails a").first.click()
        vue.get_by_role("button", name="J'accepte le prix").click()
        vue.get_by_text("aucune commande n'est partie").wait_for()
        assert vue.locator("nav").count() == 0
        sans_debordement(page)
    assert len(bar.get("/api/soiree").json()["commandes"]) == nombre
    page.goto(f"{bar.base_url}/#/au-bar")
    page.locator("ul[aria-label='Commandes à préparer'] > li").first.wait_for()
    sans_debordement(page)
    page.locator("ul[aria-label='Commandes à préparer'] > li").last.get_by_role("button", name="Ouvrir le cocktail").click()
    page.get_by_role("link", name="Préparer").click()
    page.get_by_text("Étape 1 sur 1").wait_for()
    assert bar.get("/api/soiree").json()["commandes"][-1]["etat"] == "preparation"
    page.goto(f"{bar.base_url}/#/reglages")
    page.get_by_role("region", name="Carte des invités").locator("summary").first.wait_for()
    # Logo : choisi dans Réglages, il remplace le nom en haut du ticket et s'ajoute à l'accueil
    page.get_by_label("Fichier du logo").set_input_files(RACINE / "frontend" / "public" / "icone-180.png")
    page.get_by_text("Logo enregistré").wait_for()
    client = navigateur.new_page(viewport=dict(zip(("width", "height"), TAILLES[taille])))
    client.goto(f"{bar.base_url}/invites/{soiree['jeton']}")
    anonyme(client)
    client.locator("img.enseigne").wait_for()
    sans_debordement(client)
    client.get_by_role("link", name="Me taper les hôtes").click()
    client.locator(".cocktails a").first.click()
    assert client.locator("img.logo-ticket").evaluate("i => i.decode().then(() => i.naturalWidth)") > 0
    assert client.locator(".ticket").get_by_text("Bar de la maison").count() == 0
    sans_debordement(client)
    if taille == "couchee":                                                  # le ticket et tous ses boutons tiennent sur la tablette
        assert client.evaluate("document.documentElement.scrollHeight <= window.innerHeight + 1")
    bar.delete("/api/logo")
    sans_debordement(page)
    bar.post("/api/soiree", json={"ouverte": False})
    dehors = navigateur.new_page()
    dehors.goto(f"{bar.base_url}/invites/{soiree['jeton']}")
    dehors.get_by_role("heading", name="Le bar est fermé").wait_for()
    assert erreurs == []


@pytest.mark.parametrize("taille", ("couchee", "iphone"))
def test_de_la_tuile_a_pret(bar, navigateur, taille):
    """0.26.0 : la commande entre dans À traiter ; tuile, cocktail, Préparer, « Prêt », et le téléphone de l'ami le dit."""
    bar.post("/api/soiree", json={"ouverte": False})
    soiree = bar.post("/api/soiree", json={"ouverte": True}).json()
    page = navigateur.new_page(viewport=dict(zip(("width", "height"), TAILLES[taille])))
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.goto(f"{bar.base_url}/")
    page.fill("#mot-de-passe", "demo-demo-demo")
    page.click("button[type=submit]")
    page.goto(f"{bar.base_url}/#/a-traiter")
    page.get_by_role("heading", name="À traiter").wait_for()
    assert page.locator("li#commande").count() == 0

    ami = navigateur.new_page(viewport=dict(zip(("width", "height"), TAILLES["iphone"])))
    ami.goto(f"{bar.base_url}/invites/{soiree['jeton']}")
    ami.get_by_role("button", name="Lola").click()
    ami.get_by_text("Salut Lola").wait_for()
    ami.locator(".envies a").first.click()
    ami.locator(".cocktails a").first.click()
    cocktail = ami.locator("h1").first.inner_text()
    ami.get_by_role("button", name="J'accepte le prix").click()
    ami.get_by_text("Le bar est prévenu").wait_for()

    page.locator("li#commande a").click(timeout=6000)                       # la tuile arrive seule, sans recharger
    page.get_by_text("Prix :").first.wait_for()
    sans_debordement(page)
    _voir(page, f"liste-{taille}")
    page.get_by_role("button", name="Ouvrir le cocktail").click()
    page.get_by_role("region", name="Commande").wait_for()
    ami.get_by_text("Ça secoue au bar").wait_for(timeout=6000)
    sans_debordement(page)
    _voir(page, f"fiche-{taille}")
    page.get_by_role("link", name="Préparer").click()
    page.get_by_role("heading", name="Ingrédients à verser").wait_for(state="attached")
    sans_debordement(page)
    _voir(page, f"preparer-{taille}")
    page.get_by_role("button", name="Prêt").click()
    page.get_by_role("heading", name="À traiter").wait_for()
    page.wait_for_timeout(400)
    assert page.locator("li#commande").count() == 0
    ami.get_by_text("Ton verre est prêt").wait_for(timeout=6000)
    _voir(ami, f"ami-{taille}")
    assert cocktail and erreurs == []


@pytest.mark.parametrize("taille", TAILLES)
def test_dire_pourquoi(bar, navigateur, taille):
    """0.27.0 : destination et carte d'embarquement, coup de cœur ou étoiles."""
    soiree = bar.post("/api/soiree", json={"ouverte": True}).json()
    logo = (RACINE / "frontend" / "public" / "icone-180.png").read_bytes()
    bar.post("/api/logo", content=logo)
    page = navigateur.new_page(viewport=dict(zip(("width", "height"), TAILLES[taille])))
    adresse = f"{bar.base_url}/invites/{soiree['tablette']}"
    page.goto(f"{adresse}#loin")
    anonyme(page)
    page.get_by_text("Destination : Cuba").wait_for()
    sans_debordement(page)
    _voir(page, f"loin-{taille}")
    page.locator(".cocktails a", has_text="Destination : Cuba").click()
    page.get_by_label("Carte d'embarquement").get_by_text("Canapé").wait_for()
    sans_debordement(page)
    page.wait_for_timeout(900)
    _voir(page, f"vol-{taille}")
    if taille == "couchee":
        assert page.evaluate("document.documentElement.scrollHeight <= window.innerHeight + 1")
    for envie in ("loin", "hotes"):                                           # le plus haut des tickets : logo et coupon
        page.goto(f"{adresse}#{envie}")
        page.locator(".cocktails a").first.click()
        page.get_by_role("button", name="Refuser,").wait_for(timeout=8000)
        _pire_ticket(page, taille, f"premier-{envie}")
        page.get_by_role("button", name="Refuser,").click()
        page.get_by_label("Coupon à détacher").wait_for(timeout=8000)
        _pire_ticket(page, taille, f"pire-{envie}")
    page.goto(f"{adresse}#moment")
    page.get_by_text("étoiles dans le livre").first.wait_for()
    _voir(page, f"moment-{taille}")
    bar.delete("/api/logo")


# Le détachement dure un tiers de seconde : la page note elle-même chaque image de la scène
TEMOIN = """() => {
  window.scene = []
  const moi = (window.temoin = {})
  const voir = () => {
    if (window.temoin !== moi) return
    const t = document.querySelector('.sortie .ticket')
    if (t) {
      const r = t.getBoundingClientRect()
      scene.push({ y: r.y, large: r.width, prix: t.querySelector('.total').textContent, cadran: document.querySelector('.cadran').textContent,
        arrache: !!document.querySelector('main.arrache'), form: !!document.querySelector('form'), deborde: document.documentElement.scrollWidth > innerWidth + 1 })
    }
    requestAnimationFrame(voir)
  }
  voir()
}"""


@pytest.mark.parametrize("taille", TAILLES)
def test_le_ticket_sort_de_la_caisse(bar, navigateur, taille):
    """0.31.0 : le ticket s'imprime en petit au-dessus de la caisse, se détache, puis prend sa place en grand."""
    soiree = bar.post("/api/soiree", json={"ouverte": True}).json()
    page = navigateur.new_page(viewport=dict(zip(("width", "height"), TAILLES[taille])))
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.goto(f"{bar.base_url}/invites/{soiree['tablette']}#loin")
    anonyme(page)
    page.locator(".cocktails a").first.wait_for()
    page.evaluate(TEMOIN)
    page.locator(".cocktails a").first.click()
    for geste in (None, "Refuser,"):
        if geste:
            page.evaluate(TEMOIN)
            page.get_by_role("button", name=geste).click()
        page.locator("form .ticket .total").wait_for(state="attached")
        page.wait_for_function("scene.some((v) => v.arrache) && document.querySelector('form .ticket') && !document.querySelector('.sortie')")
        page.wait_for_timeout(700)
        scene = page.evaluate("scene")
        prix = page.locator(".total").inner_text()
        sorti = [v for v in scene if not v["arrache"]]
        assert sorti and {v["prix"] for v in scene} == {prix} and {v["cadran"] for v in sorti} == {prix}
        assert not any(v["form"] or v["deborde"] for v in scene)
        entier = min(v["y"] for v in scene)                                       # tout le ticket reste à l'écran, en petit
        assert entier > -30 and sorti[0]["y"] > sorti[-1]["y"]                    # il monte de la fente
        petit = min(v["large"] for v in scene)
        assert page.locator("form .ticket").bounding_box()["width"] > petit * 1.3
        assert page.evaluate("document.activeElement.classList.contains('nom-ticket')")
    # Parti pendant l'impression : la scène s'arrête, et le prix tiré est gardé
    page.goto(f"{bar.base_url}/invites/{soiree['tablette']}#fort")
    page.locator(".cocktails a").first.click()
    page.locator(".sortie .total").wait_for()
    prix = page.locator(".sortie .total").inner_text()
    page.get_by_role("button", name="Voir un autre cocktail").click()
    page.locator(".cocktails a").first.wait_for()
    page.wait_for_timeout(2500)
    assert page.locator(".sortie, form").count() == 0
    page.locator(".cocktails a").first.click()
    page.locator("form .total").wait_for(timeout=1000)
    assert page.locator(".total").inner_text() == prix
    assert erreurs == []


@pytest.mark.parametrize("taille", ("couchee", "iphone"))
def test_plus_d_attente_apres_un_clic(bar, navigateur, taille):
    """0.33.0 : les listes sont lues d'avance ; page rechargée, le dernier écran revient sans attendre le serveur."""
    soiree = bar.post("/api/soiree", json={"ouverte": True}).json()
    page = navigateur.new_page(viewport=dict(zip(("width", "height"), TAILLES[taille])))
    erreurs, lues = [], []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.on("requestfinished", lambda r: lues.append(r.url.split("/")[-1]))
    page.goto(f"{bar.base_url}/invites/{soiree['jeton' if taille == 'iphone' else 'tablette']}")
    anonyme(page)
    page.locator(".envies a").first.wait_for()
    for _ in range(50):
        if sum(x.startswith("cocktails?") for x in lues) >= 8:
            break
        page.wait_for_timeout(100)
    assert lues.count("etat") == 1 and sum(x.startswith("cocktails?") for x in lues) == 8       # une fois chacune
    page.route("**/cocktails?*", lambda r: r.abort())                            # le serveur ne répondrait plus : la liste est déjà là
    page.get_by_role("link", name="Passer un bon moment").click()
    page.locator(".cocktails li").first.wait_for(timeout=1000)
    page.get_by_role("button", name="Changer d'envie").click()
    page.unroute("**/cocktails?*")
    page.get_by_role("link", name="Me taper les hôtes").wait_for()

    retenues = []
    page.route("**/etat", lambda r: retenues.append(r))                          # serveur lent
    page.reload()
    page.get_by_role("heading", name="Ce soir, j'ai envie de" if taille == "iphone" else "Qui es-tu ?").wait_for(timeout=3000)
    assert page.get_by_text("On rince les verres").count() == 0
    bar.post("/api/soiree", json={"ouverte": False})                             # fermé entre-temps : la vraie réponse gagne
    for _ in range(30):
        if retenues:
            break
        page.wait_for_timeout(100)
    retenues[0].continue_()
    page.get_by_role("heading", name="Le bar est fermé").wait_for()
    assert erreurs == []


def test_sans_animation_le_ticket_est_la_tout_de_suite(bar, navigateur):
    soiree = bar.post("/api/soiree", json={"ouverte": True}).json()
    page = navigateur.new_page(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
    page.goto(f"{bar.base_url}/invites/{soiree['tablette']}#loin")
    anonyme(page)
    page.locator(".cocktails a").first.click()
    page.locator("form .ticket").wait_for(timeout=1000)
    page.get_by_role("button", name="Refuser,").click()
    page.get_by_label("Coupon à détacher").wait_for(timeout=1000)


@pytest.mark.parametrize("taille", TAILLES)
def test_une_anecdote_jusqu_a_carnet(bar, navigateur, taille):
    """0.28.0 : sa photo, un gage refusé, une anecdote écrite, puis relue au bar et rangée."""
    bar.post("/api/soiree", json={"ouverte": False})
    soiree = bar.post("/api/soiree", json={"ouverte": True}).json()
    erreurs = []
    ami = navigateur.new_page(viewport=dict(zip(("width", "height"), TAILLES[taille])))
    ami.on("pageerror", lambda e: erreurs.append(str(e)))
    ami.goto(f"{bar.base_url}/invites/{soiree['jeton' if taille == 'iphone' else 'tablette']}")
    ami.get_by_role("button", name="Nino").click()
    ami.get_by_role("link", name="Passer un bon moment").click()
    ami.locator(".cocktails a").first.click()
    ami.get_by_role("button", name="Refuser, plutôt avouer").click(timeout=8000)
    ami.get_by_label("Écris-la ici").wait_for(timeout=8000)
    assert ami.get_by_label("Ton prénom").count() == 0
    assert ami.get_by_role("button", name="Avouer et commander").is_disabled()
    ami.get_by_label("Écris-la ici").fill("J'ai salé le café de toute la table.")
    ami.wait_for_timeout(900)
    sans_debordement(ami)
    _voir(ami, f"avouer-{taille}")
    ami.get_by_role("button", name="Avouer et commander").click()
    ami.get_by_text("Le bar est prévenu").wait_for()

    page = navigateur.new_page(viewport=dict(zip(("width", "height"), TAILLES[taille])))
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.goto(f"{bar.base_url}/")
    page.fill("#mot-de-passe", "demo-demo-demo")
    page.click("button[type=submit]")
    page.get_by_role("region", name="Qui est là").get_by_text("Zoé").wait_for()
    sans_debordement(page)
    _voir(page, f"presents-{taille}")
    page.get_by_role("button", name="Retirer Zoé").click()
    page.get_by_role("button", name="Retirer Zoé").wait_for(state="detached")
    page.get_by_label("Ajouter quelqu'un").fill("Mamie")
    page.get_by_role("button", name="Ajouter", exact=True).click()
    page.get_by_role("button", name="Retirer Mamie").wait_for()
    page.goto(f"{bar.base_url}/#/a-traiter/anecdote")
    fiche = page.locator("li[data-bloc]", has_text="J'ai salé le café")
    fiche.get_by_label("Pour la fiche de").wait_for()
    page.wait_for_timeout(400)
    assert fiche.get_by_label("Pour la fiche de").input_value() == "p-nino"
    sans_debordement(page)
    _voir(page, f"relire-{taille}")
    fiche.get_by_role("button", name="Ranger dans carnet").click()
    page.get_by_text("Rien à traiter.").wait_for()
    assert erreurs == []


def _pire_ticket(page, taille, nom):
    """Le prix livré le plus long et un nom sur deux lignes : tout tient encore sur la tablette couchée, quel que soit le tirage."""
    page.wait_for_timeout(900)
    page.locator(".total").evaluate("e => e.textContent = 'Commander le prochain verre avec ta voix de téléphone rose'")
    page.locator(".ticket h1").evaluate("e => e.textContent = '1 Daiquiri de la grande maison du port'")
    sans_debordement(page)
    _voir(page, f"{nom}-{taille}")
    if taille == "couchee":
        assert page.evaluate("document.documentElement.scrollHeight - window.innerHeight") <= 1, nom


def _voir(page, nom):
    """Captures gardées seulement si on les demande (COMPTOIR_CAPTURES=/dossier)."""
    if os.environ.get("COMPTOIR_CAPTURES"):
        page.screenshot(path=f"{os.environ['COMPTOIR_CAPTURES']}/{nom}.png")
