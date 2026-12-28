"""0.26.0 : une commande prévient Home Assistant et entre dans À traiter ; Home Assistant peut ouvrir la soirée, rien d'autre."""
from __future__ import annotations

import json
from datetime import datetime

import httpx
import pytest

from app import annonces, main
from tests.conftest import MDP, fabriquer_client
from tests.test_soiree import carte, commander, invite, tirer
from tools.carte_demo import remplir

CLE = "cle-partagee-de-test-0123456789"


class FauxHA:
    def __init__(self):
        self.recus, self.panne = [], 0

    def __call__(self, r: httpx.Request) -> httpx.Response:
        if self.panne:
            self.panne -= 1
            raise httpx.ConnectError("éteint", request=r)
        if r.method == "POST":
            assert r.url.path == f"/api/webhook/{CLE}"
            self.recus.append(json.loads(r.content))
        return httpx.Response(200, json={})


def attendre():
    main.ETAT["annonces"].fil.submit(lambda: None).result(5)


@pytest.fixture
def ha():
    return FauxHA()


@pytest.fixture
def bar(tmp_path, faux, ha):
    c = fabriquer_client(tmp_path, faux, ha_url="http://ha.test:8123/", ha_cle=CLE)
    main.ETAT["client_ha"] = httpx.Client(transport=httpx.MockTransport(ha))
    with c:
        main.ETAT["annonces"].dormir = lambda s: None
        assert c.post("/api/connexion", json={"mot_de_passe": MDP}).status_code == 200
        remplir()
        yield c


def ouvrir_ha(c, motif="sejour", cle=CLE):
    return c.post("/ha/soiree", json={"motif": motif}, headers={"Authorization": f"Bearer {cle}"})


def commande(bar, prenom="Nino"):
    jeton = bar.post("/api/soiree", json={"ouverte": True}).json()["jeton"]
    ami = invite()
    ami.get(f"/invites/{jeton}/etat")
    r = commander(ami, jeton, carte(ami, jeton, "moment")["cocktails"][0], prenom=prenom)
    assert r.status_code == 201, r.text
    attendre()
    return r.json()["id"], ami, jeton


def tuiles(bar):
    ecran = {t["type"]: t["nombre"] for t in bar.get("/api/a-traiter").json()["tuiles"]}
    maison = {t["id"]: t["nombre"] for t in bar.get("/api/maison/a-traiter").json()["tuiles"]}
    assert ecran == maison
    return ecran


def test_une_commande_previent_puis_se_retire(bar, ha):
    sante = bar.get("/health").json()["a_traiter"]
    assert tuiles(bar)["commande"] == 0
    id_, ami, jeton = commande(bar)
    assert tuiles(bar)["commande"] == 1 and bar.get("/health").json()["a_traiter"] == sante + 1
    recu = ha.recus[-1]
    assert recu["type"] == "comptoir" and recu["quoi"] == "commande" and recu["id"] == id_ and recu["prenom"] == "Nino"
    assert recu["cocktail"] and recu["prix"] and jeton not in json.dumps(recu)
    e = bar.get("/api/a-traiter").json()["elements"][0]
    assert e["type"] == "commande" and e["id"] == id_ and e["recette_id"]
    bar.post(f"/api/soiree/commandes/{id_}", json={"etat": "preparation"})      # en cours : toujours à traiter
    attendre()
    assert len(ha.recus) == 1 and tuiles(bar)["commande"] == 1
    bar.post(f"/api/soiree/commandes/{id_}", json={"etat": "servie"})           # « Prêt »
    attendre()
    assert ha.recus[-1] == {"type": "comptoir", "contrat": 1, "quoi": "retirer", "ids": [id_]}
    assert tuiles(bar)["commande"] == 0
    assert ami.get(f"/invites/{jeton}/commandes/{id_}").json()["etat"] == "servie"


def test_fermer_retire_les_notifications(bar, ha):
    id_, *_ = commande(bar)
    bar.post("/api/soiree", json={"ouverte": False})
    attendre()
    assert ha.recus[-1]["ids"] == [id_] and tuiles(bar)["commande"] == 0


def test_l_apercu_ne_previent_personne(bar, ha):
    k = carte(bar, "apercu", "moment")["cocktails"][0]
    assert commander(bar, "apercu", k).status_code == 201
    attendre()
    assert ha.recus == [] and tuiles(bar)["commande"] == 0


def test_un_prenom_ne_devient_pas_un_modele(bar, ha):
    commande(bar, prenom="{{ states }}")
    assert "{" not in json.dumps(ha.recus[-1]["prenom"]) and "states" in ha.recus[-1]["prenom"]


def test_home_assistant_en_panne_ne_bloque_rien(bar, ha, caplog):
    ha.panne = 2                                                                # troisième essai : bon
    commande(bar)
    assert len(ha.recus) == 1
    ha.panne = 3
    main.ETAT["annonces"].retirer([1])
    attendre()
    assert len(ha.recus) == 1 and "ConnectError" in caplog.text and CLE not in caplog.text


def test_sans_reglage_rien_ne_part():
    ha = FauxHA()
    a = annonces.Annonces("http://ha.test", "", httpx.Client(transport=httpx.MockTransport(ha)))
    a.commande(1, "x", "y", "z")
    a.fil.shutdown()
    assert not a.relie and ha.recus == []


# ---------------------------------------------------------------- Home Assistant ouvre la soirée

def test_la_porte_de_home_assistant(bar, tmp_path):
    c = invite()
    assert c.post("/ha/soiree", json={"motif": "sejour"}).status_code == 401
    assert ouvrir_ha(c, cle="mauvaise").status_code == 401
    for motif in ("autre", None, ["sejour"]):
        assert ouvrir_ha(c, motif).status_code == 400
    assert bar.get("/api/soiree").json()["ouverte"] is False
    a(10, 12)
    r = ouvrir_ha(c)
    assert r.status_code == 200 and r.json() == {"ouverte": True}               # jamais le lien des invités
    assert bar.get("/api/soiree").json()["ouverte"] is True
    assert c.get("/api/soiree", headers={"Authorization": f"Bearer {CLE}"}).status_code == 401
    assert [r.path for r in main.app.routes if getattr(r, "path", "").startswith("/ha")] == ["/ha/soiree"]


def test_porte_fermee_sans_cle(client):
    assert ouvrir_ha(client, cle="").status_code == 404
    assert ouvrir_ha(client).status_code == 404


def a(jour, h, m=10):
    """Le <jour> janvier 2026 à h:m, heure du serveur."""
    main.S().maintenant = lambda: datetime(2026, 1, jour, h, m).timestamp()


def soiree_de(bar):
    s = bar.get("/api/soiree").json()
    return s["ouverte"] and s["jeton"], s["ouverte"] and datetime.fromtimestamp(s["ferme_le"]).strftime("%d %Hh%M")


def test_un_sejour_de_l_arrivee_au_lendemain_du_depart(bar):
    """Arrivée le 10, départ le 12 : ouverte sans coupure, même lien, du 10 à 11 h au 13 à 3 h."""
    for h in (0, 6, 10):                                                        # le matin de l'arrivée : pas encore
        a(10, h)
        assert ouvrir_ha(bar).json() == {"ouverte": False}
    a(10, 11, 0)
    assert ouvrir_ha(bar).json() == {"ouverte": True}
    lien, ferme = soiree_de(bar)
    assert ferme == "11 03h00"
    ami = invite()
    ami.get(f"/invites/{lien}/etat")
    k = carte(ami, lien, "moment")["cocktails"][0]
    prix = tirer(ami, lien, k)
    a(10, 23)
    ouvrir_ha(bar)
    assert soiree_de(bar) == (lien, "11 03h00") and tirer(ami, lien, k) == prix
    a(11, 0)                                                                    # nuit du séjour : repoussée d'un jour, prix gardés
    ouvrir_ha(bar)
    assert soiree_de(bar) == (lien, "12 03h00") and tirer(ami, lien, k) == prix
    graine = main.S().ouverte()["graine"]
    a(11, 11)                                                                   # nouveau jour : tirages refaits, même lien
    ouvrir_ha(bar)
    assert main.S().ouverte()["graine"] != graine and soiree_de(bar)[0] == lien
    a(12, 0)
    ouvrir_ha(bar)
    a(12, 23, 55)                                                               # dernier jour, puis Home Assistant n'appelle plus
    ouvrir_ha(bar)
    a(13, 2, 59)
    assert soiree_de(bar) == (lien, "13 03h00")
    a(13, 3, 0)
    assert soiree_de(bar)[0] is False


def test_soiree_douze_points_jusqu_a_3_h(bar):
    a(10, 20)
    assert ouvrir_ha(bar, "douze_points").json() == {"ouverte": True}
    lien, ferme = soiree_de(bar)
    assert ferme == "11 03h00"
    a(11, 1)                                                                    # un signal de la même nuit ne repousse rien
    ouvrir_ha(bar, "douze_points")
    assert soiree_de(bar) == (lien, "11 03h00")
    a(11, 0)                                                                    # des invités arrivent le 11 : pas avant 11 h
    ouvrir_ha(bar)
    assert soiree_de(bar) == (lien, "11 03h00")


def test_fermee_a_la_main_elle_attend_le_lendemain_11_h(bar):
    a(10, 12)
    ouvrir_ha(bar)
    bar.post("/api/soiree", json={"ouverte": False})
    for jour, h in ((10, 13), (10, 23), (11, 0), (11, 10)):
        a(jour, h)
        assert ouvrir_ha(bar).json() == {"ouverte": False}
    a(11, 11)
    assert ouvrir_ha(bar).json() == {"ouverte": True}


def test_ouverte_a_la_main_puis_prolongee_jamais_raccourcie(bar):
    a(10, 9)
    lien = bar.post("/api/soiree", json={"ouverte": True}).json()["jeton"]
    assert soiree_de(bar) == (lien, "10 21h10")
    a(10, 11)
    ouvrir_ha(bar)
    assert soiree_de(bar) == (lien, "11 03h00")
    bar.post("/api/soiree", json={"ouverte": False})
    a(10, 20)
    lien = bar.post("/api/soiree", json={"ouverte": True}).json()["jeton"]
    ouvrir_ha(bar, "douze_points")
    assert soiree_de(bar) == (lien, "11 08h10")


def test_ouverture_auto_se_coupe(bar):
    a(10, 12)
    bar.put("/api/reglages", json={"ouverture_auto": False})
    assert ouvrir_ha(bar).json() == {"ouverte": False}
    bar.put("/api/reglages", json={"ouverture_auto": True})
    assert ouvrir_ha(bar).json() == {"ouverte": True}
