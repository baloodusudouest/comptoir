"""0.28.0 : qui est là, et les anecdotes écrites par les invités (personnes inventées)."""
from __future__ import annotations

import io
import json
from datetime import datetime, timedelta

import httpx
import pytest
from PIL import Image

from app import main, soiree
from tests.conftest import MDP, fabriquer_client
from tests.test_soiree import carte, commander, invite, tirer
from tools.carte_demo import remplir

JETON, CLE = "jeton-commun-de-test-12345", "cle-immich-de-test"
VISAGE = "0a0a0a0a-0000-0000-0000-000000000001"


class FausseMaison:
    def __init__(self):
        jour = (datetime.now() - timedelta(hours=6)).date()
        self.pannes, self.pepites, self.vus = set(), [], []
        self.presents = [{"personne_id": "p-nino", "nom": "Nino Martin"}]
        self.soirees = [{"id": 1, "date": jour.isoformat(), "invites": [{"prenom": "Nino", "personne_id": "p-nino"}, {"prenom": "Lola", "personne_id": "p-lola"},
                                                                       {"prenom": "Tonton", "personne_id": ""}]},
                        {"id": 2, "date": (jour + timedelta(days=1)).isoformat(), "invites": [{"prenom": "Demain", "personne_id": "p-demain"}]}]

    def __call__(self, r: httpx.Request) -> httpx.Response:
        hote, chemin = r.url.host.split(".")[0], r.url.path
        self.vus.append((r.method, hote, chemin))
        if hote in self.pannes:
            raise httpx.ConnectError("éteint", request=r)
        if hote == "immich":
            assert r.headers["x-api-key"] == CLE and "authorization" not in r.headers
            tampon = io.BytesIO()
            Image.new("RGB", (500, 500), "tan").save(tampon, "JPEG")
            return httpx.Response(200, content=tampon.getvalue())
        assert r.headers["authorization"] == f"Bearer {JETON}"
        if chemin == "/douze-points/personnes":
            return httpx.Response(200, json={"personnes": [
                {"personne_id": "p-nino", "prenom": "Nino", "nom": "Nino Martin", "immich_id": VISAGE},
                {"personne_id": "p-lola", "prenom": "Lola", "nom": "Lola Petit", "immich_id": ""}, {"personne_id": "p-hugo", "prenom": "Hugo", "nom": "Hugo Roux", "immich_id": ""}]})
        if chemin == "/externe/presents":
            return httpx.Response(200, json={"presents": self.presents})
        if chemin == "/externe/calendrier":
            return httpx.Response(200, json={"soirees": self.soirees})
        assert r.method == "POST" and chemin.startswith("/gazette/personnes/")
        self.pepites.append((chemin.split("/")[3], json.loads(r.content)))
        return httpx.Response(200, json={"id": "pp-1"})


@pytest.fixture
def maison_():
    return FausseMaison()


@pytest.fixture
def bar(tmp_path, faux, maison_, monkeypatch):
    monkeypatch.setenv("MAISON_JETON", JETON)
    c = fabriquer_client(tmp_path, faux, carnet_url="http://carnet.test", registre_url="http://registre.test", douze_points_url="http://douze.test",
                         immich_url="http://immich.test", immich_cle=CLE)
    main.ETAT["client_maison"] = httpx.Client(transport=httpx.MockTransport(maison_))
    with c:
        assert c.post("/api/connexion", json={"mot_de_passe": MDP}).status_code == 200
        remplir()
        yield c


def ouvrir(bar):
    return bar.post("/api/soiree", json={"ouverte": True}).json()


def noms(s):
    return [p["prenom"] for p in s["presents"]]


def test_les_presents_viennent_de_registre_et_de_douze_points(bar):
    s = ouvrir(bar)
    assert noms(s) == ["Lola", "Nino", "Tonton"] and s["presents_lus"] and s["pannes"] == []          # Nino une fois, Demain pas ce soir
    assert {p["prenom"]: (p["source"], p["fiche"], p["photo"]) for p in s["presents"]} == {
        "Nino": ("registre", True, True), "Lola": ("douze_points", True, False), "Tonton": ("douze_points", False, False)}


def test_l_invite_ne_voit_que_les_presents(bar):
    s = ouvrir(bar)
    c = invite()
    r = c.get(f"/invites/{s['jeton']}/etat")
    assert [set(p) for p in r.json()["presents"]] == [{"code", "prenom", "photo"}] * 3
    for secret in ("p-nino", "Martin", "Hugo", VISAGE, JETON, CLE):
        assert secret not in r.text
    nino = next(p for p in r.json()["presents"] if p["prenom"] == "Nino")
    image = c.get(f"/invites/{s['jeton']}/present/{nino['code']}")
    assert image.status_code == 200 and Image.open(io.BytesIO(image.content)).size == (360, 360)
    lola = next(p for p in r.json()["presents"] if p["prenom"] == "Lola")
    for code in (lola["code"], "inconnu", VISAGE):
        assert c.get(f"/invites/{s['jeton']}/present/{code}").status_code == 404
    bar.post("/api/soiree", json={"ouverte": False})
    assert c.get(f"/invites/{s['jeton']}/present/{nino['code']}").status_code == 404


def test_sans_fiche_pas_de_nom_de_famille(bar, maison_):
    maison_.presents = [{"personne_id": "", "nom": "Karim Durand"}, {"personne_id": "p-perdue", "nom": "Paul et Marie"}]
    maison_.soirees = []
    assert noms(ouvrir(bar)) == ["Karim", "Paul et Marie"]


def test_ajouter_retirer_et_ne_pas_revenir_tout_seul(bar, maison_):
    s = ouvrir(bar)
    nino = next(p for p in s["presents"] if p["prenom"] == "Nino")
    assert "Nino" not in noms(bar.delete(f"/api/soiree/presents/{nino['id']}").json())
    assert "Nino" not in noms(bar.post("/api/soiree/presents/relire").json())
    assert "Nino" in noms(bar.post("/api/soiree/presents", json={"personne_id": "p-nino"}).json())
    assert noms(bar.post("/api/soiree/presents", json={"prenom": " Mamie "}).json()).count("Mamie") == 1
    assert noms(bar.post("/api/soiree/presents", json={"prenom": "mamie"}).json()).count("Mamie") == 1
    assert bar.post("/api/soiree/presents", json={"personne_id": "p-parti"}).status_code == 404
    assert bar.post("/api/soiree/presents", json={}).status_code == 400
    assert [p["nom"] for p in bar.get("/api/personnes").json()["personnes"]] == ["Hugo Roux", "Lola Petit", "Nino Martin"]


def test_une_panne_n_empeche_pas_la_soiree(bar, maison_):
    maison_.pannes = {"registre", "douze", "carnet", "immich"}
    s = ouvrir(bar)
    assert s["ouverte"] and s["presents"] == [] and len(s["pannes"]) == 3 and "test" not in " ".join(s["pannes"])
    assert noms(bar.post("/api/soiree/presents", json={"prenom": "Mamie"}).json()) == ["Mamie"]
    assert bar.get("/api/personnes").json()["personnes"] == []


def test_l_anecdote_du_ticket_a_la_pepite(bar, maison_):
    s = ouvrir(bar)
    t, jeton = invite(), s["tablette"]
    code = next(p["code"] for p in t.get(f"/invites/{jeton}/etat").json()["presents"] if p["prenom"] == "Nino")
    k = carte(t, jeton, "moment")["cocktails"][0]
    sujet = tirer(t, jeton, k)[1]
    for vide in (None, "", "  ", "non", 12):
        assert commander(t, jeton, k, rang=1, present=code, anecdote=vide).status_code == 409
    assert commander(t, jeton, k, rang=1, present=code, prenom="Un autre", anecdote="  J'ai salé\nle café. " + "x" * 300).status_code == 201
    assert bar.get("/api/soiree").json()["commandes"][-1]["prenom"] == "Nino"                          # la photo, pas le prénom tapé
    a = next(e for e in bar.get("/api/a-traiter").json()["elements"] if e["type"] == "anecdote")
    assert (a["personne_id"], a["prenom"], a["sujet"]) == ("p-nino", "Nino", sujet) and a["texte"].startswith("J'ai salé le café. x") and len(a["texte"]) == 160
    assert len(a["propose"]) <= 200 and maison_.pepites == []                                          # rien ne part sans relecture
    maison_.pannes = {"carnet"}
    assert bar.post(f"/api/anecdotes/{a['id']}", json={"texte": "Sale le café.", "personne_id": "p-nino"}).status_code == 409
    maison_.pannes = set()
    assert bar.post(f"/api/anecdotes/{a['id']}", json={"texte": "Sale le café.", "personne_id": ""}).status_code == 409
    assert bar.post(f"/api/anecdotes/{a['id']}", json={"texte": "x" * 201, "personne_id": "p-nino"}).status_code == 400
    assert bar.post(f"/api/anecdotes/{a['id']}", json={"texte": "Sale le café.", "personne_id": "p-nino"}).status_code == 200
    rubrique = soiree.regles()["anecdotes"][sujet]["rubrique"]
    assert maison_.pepites == [("p-nino", {"texte": "Sale le café.", "rubrique": rubrique, "source": "julien"})]
    assert not [e for e in bar.get("/api/a-traiter").json()["elements"] if e["type"] == "anecdote"]


def test_gage_et_coupon_n_ecrivent_rien_et_jeter_n_envoie_rien(bar, maison_):
    jeton = ouvrir(bar)["tablette"]
    t = invite()
    k = carte(t, jeton, "moment")["cocktails"][0]
    for rang in (0, 2):
        assert commander(t, jeton, k, rang=rang, anecdote="Une histoire en trop.").status_code == 201
    assert main.S().anecdotes() == []
    hotes = next(x for x in carte(t, jeton, "hotes")["cocktails"] if x["envie"] == "hotes")
    assert commander(t, jeton, hotes, rang=1).status_code == 201                                       # un acte, rien à écrire
    assert commander(t, jeton, k, rang=1, anecdote="À jeter vite.").status_code == 201
    a = main.S().anecdotes()[0]
    assert a["personne_id"] == "" and bar.delete(f"/api/anecdotes/{a['id']}").status_code == 200
    assert main.S().anecdotes() == [] and maison_.pepites == []


def test_les_rubriques_existent_dans_carnet():
    """Copie des clés de carnet (rubriques_journaux.json, version 1) : une clé inconnue y serait refusée."""
    cles = set("""metier ville-maison conjoint enfants animaux famille amis voiture plats-aimes plats-detestes boissons musique ecrans livres sports jeux
        loisirs voyages fetes traits manies peurs agace talents defauts style sommeil techno anecdotes gaffes surnoms phrases running-gags sejours projets
        ton ressemble si-c-etait autre""".split())
    a = soiree.regles()["anecdotes"]
    assert len(a) == 24 and {x["rubrique"] for x in a.values()} <= cles
    assert all(len(x.get("debut", "")) + 3 + soiree.ANECDOTE_MAX <= soiree.PEPITE_MAX and len(t) <= soiree.PRIX_MAX for t, x in a.items())


def test_les_confidences_d_avant_deviennent_des_anecdotes(bar):
    b = main.B()
    b.ecrire("DELETE FROM soiree_info WHERE cle = 'anecdotes_livrees'")
    b.ecrire("DELETE FROM prix WHERE famille = 'confidence'")
    for t in (*soiree.AVANT_0_28, "Mon sujet à moi"):
        b.ecrire("INSERT INTO prix (famille, texte) VALUES ('confidence', ?)", t)
    for _ in range(2):
        main.S().amorcer()
        textes = [p["texte"] for p in b.lire("SELECT texte FROM prix WHERE famille = 'confidence'")]
        assert sorted(textes) == sorted(["Mon sujet à moi", *soiree.regles()["anecdotes"]])
