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


def sans_debordement(page):
    assert not page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")


@pytest.mark.parametrize("taille", TAILLES)
def test_de_l_envie_au_verre(bar, navigateur, taille):
    soiree = bar.post("/api/soiree", json={"ouverte": True}).json()
    page = navigateur.new_page(viewport=dict(zip(("width", "height"), TAILLES[taille])))
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.goto(f"{bar.base_url}/invites/{soiree['jeton' if taille == 'iphone' else 'tablette']}")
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
    page.get_by_role("button", name="Changer de prix").click()
    assert page.locator(".total").inner_text() != prix
    assert page.get_by_role("button", name="Changer de prix").count() == 0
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
        page.get_by_role("heading", name="À la tienne").wait_for(timeout=8000)
        page.get_by_role("button", name="Revoir la carte").click()
    else:
        page.get_by_role("button", name="Au suivant").click()
    page.get_by_role("heading", name="Ce soir, j'ai envie de").wait_for()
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
    avant = page.locator("ul[aria-label='Commandes à servir'] > li").count()
    ami = httpx.Client(base_url=bar.base_url)
    ami.get(f"/invites/{soiree['jeton']}/etat")
    k = ami.get(f"/invites/{soiree['jeton']}/cocktails?envie=moment").json()["cocktails"][0]
    ami.post(f"/invites/{soiree['jeton']}/commandes", json={"recette": k["id"], "envie": k["envie"], "prenom": "<b>Nino</b>"})
    page.get_by_text("<b>Nino</b>").first.wait_for(timeout=5500)              # critère 4 : moins de cinq secondes, et du texte, pas du HTML
    assert page.locator("ul[aria-label='Commandes à servir'] > li").count() == avant + 1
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
        vue.get_by_role("link", name="Me taper les hôtes").click()
        vue.locator(".cocktails a").first.click()
        vue.get_by_role("button", name="J'accepte le prix").click()
        vue.get_by_text("aucune commande n'est partie").wait_for()
        assert vue.locator("nav").count() == 0
        sans_debordement(page)
    assert len(bar.get("/api/soiree").json()["commandes"]) == nombre
    page.goto(f"{bar.base_url}/#/au-bar")
    page.locator("ul[aria-label='Commandes à servir'] > li").first.wait_for()
    sans_debordement(page)
    page.locator("ul[aria-label='Commandes à servir'] > li").last.get_by_role("button", name="Préparer").click()
    page.get_by_text("Étape 1 sur 1").wait_for()
    assert bar.get("/api/soiree").json()["commandes"][-1]["etat"] == "preparation"
    page.goto(f"{bar.base_url}/#/reglages")
    page.get_by_role("region", name="Carte des invités").locator("summary").first.wait_for()
    # Logo : choisi dans Réglages, il remplace le nom en haut du ticket et s'ajoute à l'accueil
    page.get_by_label("Fichier du logo").set_input_files(RACINE / "frontend" / "public" / "icone-180.png")
    page.get_by_text("Logo enregistré").wait_for()
    client = navigateur.new_page(viewport=dict(zip(("width", "height"), TAILLES[taille])))
    client.goto(f"{bar.base_url}/invites/{soiree['jeton']}")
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
