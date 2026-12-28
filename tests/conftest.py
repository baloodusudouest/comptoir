"""Un Comptoir de test : dossier temporaire, pas de tâche de fond, faux Wikidata, faux Mistral et faux PC d'images."""
from __future__ import annotations

import base64
import json
from io import BytesIO

import httpx
import pytest
from fastapi.testclient import TestClient

from app import main
from app.config import Config

MDP = "mot-de-passe-de-test"


class FauxWikidata:
    """Imite l'API de Wikidata (wbsearchentities, wbgetentities, siteinfo) ; relève chaque demande."""

    def __init__(self):
        self.demandes: list[httpx.Request] = []
        self.redirige: dict[str, str] = {}
        # Daïquiri : un seul cocktail, pays d'origine Cuba. Négroni : deux éléments « cocktail » aux origines différentes.
        self.recherches = {
            "Daïquiri": [{"id": "Q1", "description": "cocktail à base de rhum"}],
            "Négroni": [{"id": "Q2", "description": "cocktail italien"}, {"id": "Q3", "description": "cocktail, variante"}],
        }
        self.entites = {
            "Q1": {"claims": {"P495": [{"mainsnak": {"datavalue": {"value": {"id": "Q241"}}}}]}},
            "Q2": {"claims": {"P495": [{"mainsnak": {"datavalue": {"value": {"id": "Q38"}}}}]}},
            "Q3": {"claims": {"P1071": [{"mainsnak": {"datavalue": {"value": {"id": "Q90"}}}}]}},
            "Q241": {"labels": {"fr": {"value": "Cuba"}}},
            "Q38": {"labels": {"fr": {"value": "Italie"}}},
            "Q90": {"labels": {"fr": {"value": "Paris"}}},
        }

    def __call__(self, requete: httpx.Request) -> httpx.Response:
        self.demandes.append(requete)
        p = dict(requete.url.params)
        if p.get("action") == "wbsearchentities":
            return httpx.Response(200, json={"search": self.recherches.get(p["search"], [])})
        if p.get("action") == "wbgetentities":
            ids = [self.redirige.get(i, i) for i in p["ids"].split("|")]       # élément fusionné : clé d'arrivée
            return httpx.Response(200, json={"entities": {i: self.entites.get(i, {}) for i in ids}})
        if p.get("action") == "query":
            return httpx.Response(200, json={"query": {"general": {}}})
        return httpx.Response(400)


class FauxMistral:
    def __init__(self):
        self.demandes: list[httpx.Request] = []
        self.reponse = {"titre": "Brouillon du barman", "ingredients": ["2 cl de gin", "1 cl de sirop de sucre"],
                        "etapes": ["Remuer avec de la glace."], "chapeau": "", "origine": ""}
        self.statut = 200

    def __call__(self, requete: httpx.Request) -> httpx.Response:
        self.demandes.append(requete)
        if requete.url.path.endswith("/models"):
            return httpx.Response(self.statut, json={"data": []})
        return httpx.Response(self.statut, json={"choices": [{"message": {"content": json.dumps(self.reponse)}}]})


class FauxPC:
    """Imite sd-server (GET /v1/models, POST /sdapi/v1/txt2img), clé comprise. `cadres` : nombre d'images à rendre d'abord avec un
    cadre blanc ; `injoignables` : hôtes éteints ; `bloque` : un Event qui retient l'image."""

    CLE = "cle-du-pc-de-test"

    def __init__(self):
        self.demandes: list[httpx.Request] = []
        self.cadres, self.statut, self.injoignables, self.bloque, self.brut = 0, 200, set(), None, None

    def images(self) -> list[dict]:
        return [json.loads(d.content) for d in self.demandes if d.url.path == "/sdapi/v1/txt2img"]

    def __call__(self, requete: httpx.Request) -> httpx.Response:
        self.demandes.append(requete)
        if requete.url.host in self.injoignables:
            raise httpx.ConnectError("éteint", request=requete)
        if requete.headers.get("authorization") != f"Bearer {self.CLE}":
            return httpx.Response(401, json={"error": "unauthorized"})
        if requete.url.path == "/v1/models":
            return httpx.Response(200, json={"data": [{"id": "sd-cpp-local"}]})
        if self.bloque:
            self.bloque.wait(10)
        if self.statut != 200:
            return httpx.Response(self.statut, json={"error": "panne"})
        from PIL import Image, ImageDraw
        im = Image.new("RGB", (768, 768), "white" if self.cadres > 0 else (70, 40, 30))
        ImageDraw.Draw(im).ellipse((250, 200, 520, 560), fill=(200, 40, 40))
        self.cadres -= 1
        tampon = BytesIO()
        im.save(tampon, "PNG")
        return httpx.Response(200, json={"images": [self.brut or base64.b64encode(tampon.getvalue()).decode()]})


class FauxOllama:
    """Imite Ollama (/api/tags, /api/chat, /api/generate). `avis` : réponses à rendre dans l'ordre ; ensuite, `juste` : ce que la
    phrase envoyée au peintre demandait."""

    def __init__(self):
        self.demandes, self.avis, self.injoignables, self.modeles = [], [], set(), ["qwen2.5:7b", "qwen2.5vl:7b"]
        self.juste = {"words": ["GIN", "BITTER", "VERMOUTH"], "bottles": 3, "drink_color": "red"}

    def vues(self) -> list[dict]:
        return [json.loads(d.content) for d in self.demandes if d.url.path == "/api/chat"]

    def __call__(self, requete: httpx.Request) -> httpx.Response:
        self.demandes.append(requete)
        if requete.url.host in self.injoignables:
            raise httpx.ConnectError("éteint", request=requete)
        if requete.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": m} for m in self.modeles]})
        if requete.url.path == "/api/generate":
            return httpx.Response(200, json={"done": True})
        avis = self.avis.pop(0) if self.avis else self.juste
        return avis if isinstance(avis, httpx.Response) else httpx.Response(200, json={"message": {"content": json.dumps(avis)}})


@pytest.fixture
def faux():
    return {"wikidata": FauxWikidata(), "mistral": FauxMistral(), "pc": FauxPC(), "ollama": FauxOllama()}


def fabriquer_client(tmp_path, faux, **reglages):
    """« recherche_web=False » : réglage d'usage déjà enregistré dans <data>/reglages.json (écran Réglages)."""
    main.ETAT.clear()
    main.SERVICES._dernier.clear()          # fiches « Connexion » : aucun essai gardé d'un test à l'autre
    if "recherche_web" in reglages:
        (tmp_path / "data").mkdir(parents=True, exist_ok=True)
        (tmp_path / "data" / "reglages.json").write_text(json.dumps({"recherche_web": reglages.pop("recherche_web")}))
    main.ETAT["cfg"] = Config(password=MDP, data=tmp_path / "data", static=tmp_path / "static", attente_connexion=False,
                              travail_auto=False, mistral_cle=reglages.pop("mistral_cle", "cle-de-test"),
                              wikidata_url="https://wikidata.test/w/api.php", **reglages)
    if "pc" in faux:
        main.ETAT["client_images"] = httpx.Client(transport=httpx.MockTransport(faux["pc"]))
    if "ollama" in faux:
        main.ETAT["client_ollama"] = httpx.Client(transport=httpx.MockTransport(faux["ollama"]))
    main.ETAT["client_wikidata"] = httpx.Client(transport=httpx.MockTransport(faux["wikidata"]))
    main.ETAT["client_mistral"] = httpx.Client(transport=httpx.MockTransport(faux["mistral"]))
    return TestClient(main.app)


@pytest.fixture
def client(tmp_path, faux):
    with fabriquer_client(tmp_path, faux) as c:
        c.post("/api/connexion", json={"mot_de_passe": MDP})
        yield c
