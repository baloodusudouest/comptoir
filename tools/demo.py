"""Serveur de démonstration : Comptoir avec les trois livres inventés importés et un bar à moitié rempli.

Sert aux tests d'écran et aux captures. Rien n'est demandé à Internet : Wikidata, Mistral, le moteur d'images du PC,
Home Assistant et l'Anneau (sauvegardes) sont simulés.
Usage : python -m tools.demo [port] [--invites]   (mot de passe : demo-demo-demo)
"""
from __future__ import annotations

import base64
import json
import os
import sys
import tempfile
import time
from datetime import datetime, timedelta
from io import BytesIO
from pathlib import Path

import httpx
import uvicorn

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))

from app import images_pc, main  # noqa: E402
from app.config import Config  # noqa: E402
from tools.fabrique import livre_deux_colonnes, livre_sans_reperes, livre_scriptorium  # noqa: E402

MDP = "demo-demo-demo"


def faux_wikidata(requete: httpx.Request) -> httpx.Response:
    p = dict(requete.url.params)
    if p.get("action") == "wbsearchentities":
        trouves = {"Négroni": [{"id": "Q2", "description": "cocktail italien"}],
                   "Manhattan": [{"id": "Q4", "description": "cocktail au whisky"}]}.get(p["search"], [])
        return httpx.Response(200, json={"search": trouves})
    if p.get("action") == "wbgetentities":
        ent = {"Q2": {"claims": {"P495": [{"mainsnak": {"datavalue": {"value": {"id": "Q38"}}}}]}},
               "Q4": {"claims": {"P495": [{"mainsnak": {"datavalue": {"value": {"id": "Q30"}}}},
                                          {"mainsnak": {"datavalue": {"value": {"id": "Q816"}}}}],
                                 "P1071": [{"mainsnak": {"datavalue": {"value": {"id": "Q60"}}}}]}},
               "Q38": {"labels": {"fr": {"value": "Italie"}}}, "Q30": {"labels": {"fr": {"value": "États-Unis"}}},
               "Q60": {"labels": {"fr": {"value": "New York"}}},
               # un lieu que Comptoir ne connaît pas encore : « nouveau lieu » dans À traiter
               "Q35657": {"labels": {"fr": {"value": "État des États-Unis"}}},
               "Q816": {"labels": {"fr": {"value": "Arizona"}}, "claims": {
                   "P31": [{"mainsnak": {"datavalue": {"value": {"id": "Q35657"}}}}],
                   "P17": [{"mainsnak": {"datavalue": {"value": {"id": "Q30"}}}}],
                   "P625": [{"mainsnak": {"datavalue": {"value": {"latitude": 34.3, "longitude": -111.7}}}}]}}}
        return httpx.Response(200, json={"entities": {i: ent.get(i, {}) for i in p["ids"].split("|")}})
    return httpx.Response(200, json={})


def faux_mistral(requete: httpx.Request) -> httpx.Response:
    contenu = {"titre": "Brouillon du barman", "ingredients": ["4 cl de gin", "2 cl de vermouth sec"],
               "etapes": ["Remuer avec de la glace et filtrer."], "chapeau": "", "origine": ""}
    return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(contenu)}}], "data": []})


def faux_pc(requete: httpx.Request) -> httpx.Response:
    """Imite le moteur d'images du PC : une peinture très simple, à la couleur de la demande, en une seconde."""
    if requete.url.path != "/sdapi/v1/txt2img":
        return httpx.Response(200, json={"data": []})
    from PIL import Image, ImageDraw
    time.sleep(1)
    im = Image.new("RGB", (768, 768), (62, 38, 30))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 480, 768, 768), fill=(96, 62, 46))
    d.polygon([(234, 220), (534, 220), (384, 430)], fill=(196, 40, 44))
    d.rectangle((376, 430, 392, 600), fill=(225, 230, 232))
    d.ellipse((290, 585, 478, 620), fill=(225, 230, 232))
    tampon = BytesIO()
    im.save(tampon, "PNG")
    return httpx.Response(200, json={"images": [base64.b64encode(tampon.getvalue()).decode()]})


def faux_ollama(requete: httpx.Request) -> httpx.Response:
    """Imite l'IA de contrôle : elle ne lit jamais les étiquettes de la peinture simplifiée, donc tout finit douteux."""
    if requete.url.path == "/api/tags":
        return httpx.Response(200, json={"models": [{"name": "qwen2.5vl:7b"}]})
    time.sleep(0.2)
    return httpx.Response(200, json={"message": {"content": json.dumps({"words": [], "bottles": 1, "drink_color": "red"})}})


def faux_anneau(adresse: str, jeton: str) -> dict:
    """Imite GET /externe/sauvegardes/comptoir de l'Anneau : deux nuits sauvegardées, la plus ancienne sans recherche."""
    sauvees = {"2026-11-15": {"recherche_web": True}, "2026-11-14": {"recherche_web": False}}
    if "?le=" in adresse:
        le = adresse.split("?le=")[1]
        return {"le": le, "version": "0.6.0", "reglages": sauvees[le]}
    return {"dates": list(sauvees)}


def fausse_maison(requete: httpx.Request) -> httpx.Response:
    """carnet, Registre, Douze points et Immich, avec des personnes inventées."""
    if requete.url.path == "/douze-points/personnes":
        return httpx.Response(200, json={"personnes": [
            {"personne_id": f"p-{n.lower().replace(chr(233), chr(101))}", "prenom": n, "nom": f"{n} Martin", "immich_id": f"{i:08d}-0000-0000-0000-000000000000" if n != "Zoé" else ""}
            for i, n in enumerate(("Nino", "Lola", "Hugo", "Zoé", "Karim"))]})
    if requete.url.path == "/externe/presents":
        return httpx.Response(200, json={"jour": "x", "presents": [{"personne_id": "p-nino", "nom": "Nino Martin"}, {"personne_id": "p-zoe", "nom": "Zoé Martin"}]})
    if requete.url.path == "/externe/calendrier":
        jour = (datetime.now() - timedelta(hours=6)).date().isoformat()
        return httpx.Response(200, json={"soirees": [{"id": 1, "date": jour, "invites": [{"prenom": "Nino", "personne_id": "p-nino"}, {"prenom": "Lola", "personne_id": "p-lola"}]}]})
    if requete.url.path.endswith("/thumbnail"):
        from PIL import Image, ImageDraw
        n = int(requete.url.path.split("/")[3][:8])
        im = Image.new("RGB", (250, 250), [(70, 110, 130), (150, 90, 60), (80, 120, 80), (0, 0, 0), (110, 80, 130)][n])
        d = ImageDraw.Draw(im)
        d.ellipse((75, 45, 175, 155), fill=(236, 200, 170))
        d.ellipse((35, 165, 215, 340), fill=(230, 230, 225))
        tampon = BytesIO()
        im.save(tampon, "JPEG")
        return httpx.Response(200, content=tampon.getvalue())
    return httpx.Response(200, json={"id": "pp-1"})


def configurer(data: Path) -> None:
    main.ETAT.clear()
    main.ETAT["cfg"] = Config(password=MDP, data=data, static=RACINE / "app" / "static", attente_connexion=False,
                              travail_auto=False, mistral_cle="demo", images_url="http://pc.demo:8368", ollama_url="http://ia.demo:11434", ha_url="http://ha.demo:8123", ha_cle="demo", carnet_url="http://carnet.demo", registre_url="http://registre.demo",
                              douze_points_url="http://douze.demo", immich_url="http://immich.demo", immich_cle="demo", wikidata_url="https://wikidata.demo/w/api.php")
    main.ETAT["client_wikidata"] = httpx.Client(transport=httpx.MockTransport(faux_wikidata))
    main.ETAT["client_mistral"] = httpx.Client(transport=httpx.MockTransport(faux_mistral))
    main.ETAT["client_images"] = httpx.Client(transport=httpx.MockTransport(faux_pc))
    main.ETAT["client_ollama"] = httpx.Client(transport=httpx.MockTransport(faux_ollama))
    main.ETAT["client_ha"] = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={})))
    os.environ.setdefault("MAISON_JETON", "jeton-commun-de-demo")
    main.ETAT["client_maison"] = httpx.Client(transport=httpx.MockTransport(fausse_maison))
    main.ETAT["lire_anneau"] = faux_anneau


def preparer(data: Path) -> None:
    from fastapi.testclient import TestClient
    configurer(data)
    with TestClient(main.app) as c:
        c.post("/api/connexion", json={"mot_de_passe": MDP})
        for livre in (livre_scriptorium(), livre_sans_reperes(), livre_deux_colonnes()):
            c.post("/api/livres/import", content=livre)
        for ing in ("rhum-blanc", "citron-vert", "sirop-sucre", "gin-london-dry", "vermouth-rouge", "tequila", "menthe", "citron", "rye", "eau-gazeuse", "angostura"):
            c.post("/api/bar", json={"ingredient": ing, "present": True})
        c.post("/api/frais", json={"ingredient": "citron-vert", "frais": True})
        recettes = {r["titre"]: r["id"] for r in c.get("/api/recettes").json()["recettes"]}
        c.post(f"/api/recettes/{recettes['Daïquiri de la maison']}/favori", json={"favori": True})
        main.ETAT["travail"].tout_faire()


images_pc.ATTENTE_CARTE_S = 2                   # la fausse carte graphique se libère vite


def lancer(port: int = 8192, data: Path | None = None, invites: bool = False):
    data = data or Path(tempfile.mkdtemp(prefix="comptoir-demo-"))
    preparer(data)
    if invites:                                # une carte plus longue, avec des images, pour la carte des invités
        from fastapi.testclient import TestClient
        from tools.carte_demo import remplir
        configurer(data)
        with TestClient(main.app):
            remplir(images=True)
    configurer(data)
    uvicorn.run(main.app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    lancer(int(sys.argv[1]) if len(sys.argv) > 1 else 8192, invites="--invites" in sys.argv)
