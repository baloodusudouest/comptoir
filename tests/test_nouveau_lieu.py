"""0.12.0 : « nouveau lieu » dans « Origines à vérifier » : situé par (faux) Wikidata, ajouté, posé, journalisé, annulable."""
from __future__ import annotations

import pytest

from app import main
from app.lieux import Lieux
from tests.test_comptoir import importer, par_titre
from tools.fabrique import livre_scriptorium


def _valeur(v):
    return [{"mainsnak": {"datavalue": {"value": v}}}]


NATURES = {"Q35657": "État des États-Unis", "Q515": "ville", "Q23442": "île", "Q27686": "hôtel", "Q543654": "hôtel de ville"}


def _element(nom, *, pays=None, point=None, nature=None, iso=None, dans=None):
    claims = {}
    if dans:
        claims["P131"] = _valeur({"id": dans})
    if pays:
        claims["P17"] = _valeur({"id": pays})
    if point:
        claims["P625"] = _valeur({"latitude": point[0], "longitude": point[1]})
    if nature:
        claims["P31"] = _valeur({"id": nature})
    if iso:
        claims["P299"] = _valeur(iso)
    return {"labels": {"fr": {"value": nom}}, "claims": claims}


def _question(client, faux, qid, element):
    """Le Négroni a une origine que Comptoir ne situe pas (élément `qid`) : la question attend dans « À traiter »."""
    w = faux["wikidata"]
    w.entites.update({q: {"labels": {"fr": {"value": n}}} for q, n in NATURES.items()})
    w.recherches["Négroni"] = [{"id": "Q2", "description": "cocktail italien"}]
    w.entites["Q2"] = {"claims": {"P495": _valeur({"id": qid})}}
    w.entites[qid] = element
    importer(client, livre_scriptorium())
    main.ETAT["base"].ecrire("DELETE FROM lieu_recette WHERE sorte = 'cree_a'")
    main.ETAT["travail"].tout_faire()
    return next(e for e in client.get("/api/a-traiter").json()["elements"] if e["type"] == "origine")


def _ligne(client):
    return next(x for x in client.get("/api/journal").json()["lignes"] if x["phrase"].startswith("Origine de"))


def _ouverte(client):
    return [e for e in client.get("/api/a-traiter").json()["elements"] if e["type"] == "origine"]


def _lieu(client, nom):
    return next((x for x in client.get("/api/lieux").json() if x["nom"] == nom), None)


def test_ajouter_un_pays(client, faux):
    q = _question(client, faux, "Q29990", _element("Freedonie", pays="Q29990", point=(12.5, 3.0), iso="999"))
    assert q["donnees"]["candidats"][0]["lieu"] is None
    r = client.post(f"/api/a-traiter/{q['id']}", json={"nouveau": "Freedonie"})
    assert r.status_code == 200, r.text
    lieu = _lieu(client, "Freedonie")
    assert (lieu["type"], lieu["lat"], lieu["lon"], lieu["iso"], lieu["chemin"]) == ("pays", 12.5, 3.0, 999, ["Freedonie"])
    assert par_titre(client)["Négroni"]["cree_a"] == [lieu["id"]] and not _ouverte(client)
    assert Lieux(main.ETAT["base"].lire("SELECT * FROM lieu_ajoute")).trouver_nom("freedonie") == lieu["id"]   # gardé
    ligne = _ligne(client)
    assert ligne["annulable"] and ligne["phrase"] == "Origine de « Négroni » : Freedonie (nouveau lieu ajouté)."
    assert all(d.method == "GET" and d.headers["user-agent"].startswith("Comptoir/") for d in faux["wikidata"].demandes)


def test_ajouter_une_region_avec_son_pays_connu_puis_annuler(client, faux):
    faux["wikidata"].entites["Q30"] = _element("États-Unis", pays="Q30", point=(39.8, -98.6))
    q = _question(client, faux, "Q816", _element("Arizona", pays="Q30", point=(34.3, -111.7), nature="Q35657"))
    assert client.post(f"/api/a-traiter/{q['id']}", json={"nouveau": "Arizona"}).status_code == 200
    lieu = _lieu(client, "Arizona")
    assert lieu["type"] == "region" and lieu["pays"] == "etats-unis" and lieu["chemin"] == ["États-Unis", "Arizona"]
    negroni = par_titre(client)["Négroni"]["id"]
    assert negroni in lieu["cree_a"] and negroni in _lieu(client, "États-Unis")["cree_a"]
    assert _ligne(client)["maintenir"] is True                               # annuler efface le lieu ajouté
    assert client.post(f"/api/journal/{_ligne(client)['id']}/annuler").status_code == 200
    assert _lieu(client, "Arizona") is None and par_titre(client)["Négroni"]["cree_a"] == []
    (rouverte,) = _ouverte(client)
    assert rouverte["id"] == q["id"] and rouverte["donnees"]["candidats"][0]["lieu"] is None


def test_region_et_pays_inconnus_ajoutes_tous_les_deux(client, faux):
    faux["wikidata"].entites["Q29990"] = _element("Freedonie", pays="Q29990", point=(12.5, 3.0))
    q = _question(client, faux, "Q29980", _element("Val Rieur", pays="Q29990", point=(12.0, 3.1), nature="Q23442"))
    assert client.post(f"/api/a-traiter/{q['id']}", json={"nouveau": "Val Rieur"}).status_code == 200
    assert _lieu(client, "Val Rieur")["chemin"] == ["Freedonie", "Val Rieur"]
    assert client.post(f"/api/journal/{_ligne(client)['id']}/annuler").status_code == 200
    assert _lieu(client, "Val Rieur") is None and _lieu(client, "Freedonie") is None


def test_question_d_avant_sans_identifiant_du_lieu(client, faux):
    """Les questions posées avant la 0.12.0 n'ont que le nom du lieu : il est retrouvé sur l'élément du cocktail."""
    q = _question(client, faux, "Q29990", _element("Freedonie", pays="Q29990", point=(12.5, 3.0)))
    main.ETAT["base"].ecrire("UPDATE a_traiter SET donnees = json_remove(donnees, '$.candidats[0].origine') WHERE id = ?", q["id"])
    assert client.post(f"/api/a-traiter/{q['id']}", json={"nouveau": "Freedonie"}).status_code == 200
    assert _lieu(client, "Freedonie")


@pytest.mark.parametrize("element", [
    _element("Nulle Part", pays="Q30"),                                  # sans coordonnées
    _element("Nulle Part", point=(1.0, 2.0)),                            # sans pays, ni pays lui-même
])
def test_echec_sans_de_quoi_situer(client, faux, element):
    faux["wikidata"].entites["Q30"] = _element("États-Unis", pays="Q30", point=(39.8, -98.6))
    q = _question(client, faux, "Q29970", element)
    r = client.post(f"/api/a-traiter/{q['id']}", json={"nouveau": "Nulle Part"})
    assert r.status_code == 422 and "n'est pas ajouté" in r.json()["detail"]
    assert _lieu(client, "Nulle Part") is None and len(_ouverte(client)) == 1
    assert not main.ETAT["base"].lire("SELECT * FROM lieu_ajoute")


def test_wikidata_muet_et_libelle_inconnu(client, faux):
    q = _question(client, faux, "Q29990", _element("Freedonie", pays="Q29990", point=(12.5, 3.0)))
    assert client.post(f"/api/a-traiter/{q['id']}", json={"nouveau": "Ailleurs"}).status_code == 400
    del faux["wikidata"].entites["Q29990"]
    faux["wikidata"].entites = None                                      # la réponse n'est plus lisible
    assert client.post(f"/api/a-traiter/{q['id']}", json={"nouveau": "Freedonie"}).status_code == 502
    assert len(_ouverte(client)) == 1


def test_aucune_et_lieu_connu_au_journal(client, faux):
    q = _question(client, faux, "Q29990", _element("Freedonie", pays="Q29990", point=(12.5, 3.0)))
    client.post(f"/api/a-traiter/{q['id']}", json={})
    ligne = _ligne(client)
    assert ligne["phrase"] == "Origine de « Négroni » : aucune retenue."
    assert client.post(f"/api/journal/{ligne['id']}/annuler").status_code == 200 and len(_ouverte(client)) == 1
    client.post(f"/api/a-traiter/{q['id']}", json={"lieu": "italie"})
    assert client.post(f"/api/journal/{_ligne(client)['id']}/annuler").status_code == 200
    assert par_titre(client)["Négroni"]["cree_a"] == [] and len(_ouverte(client)) == 1


# ---------------------------------------------------------------- relecture d'Ultron

@pytest.mark.parametrize("qid,element,attendu", [
    ("Q25279", _element("Curaçao", pays="Q29999", point=(12.2, -69.0), nature="Q23442"), ["Pays-Bas", "Curaçao"]),
    ("Q223", _element("Groenland", pays="Q756617", point=(72.0, -40.0), nature="Q23442"), ["Danemark", "Groenland"]),
])
def test_territoire_d_un_royaume_range_sous_son_pays(client, faux, qid, element, attendu):
    faux["wikidata"].entites["Q29999"] = _element("royaume des Pays-Bas", pays="Q29999", point=(52.0, 5.0))
    faux["wikidata"].entites["Q756617"] = _element("royaume du Danemark", pays="Q756617", point=(56.0, 10.0))
    q = _question(client, faux, qid, element)
    assert client.post(f"/api/a-traiter/{q['id']}", json={"nouveau": attendu[-1]}).status_code == 200
    assert _lieu(client, attendu[-1])["chemin"] == attendu
    assert [x["nom"] for x in main.ETAT["base"].lire("SELECT nom FROM lieu_ajoute")] == attendu[-1:]


def test_pays_connu_sous_un_autre_nom_pas_de_doublon(client, faux):
    q = _question(client, faux, "Q148", _element("république populaire de Chine", pays="Q148", point=(35.0, 103.0), iso="156"))
    r = client.post(f"/api/a-traiter/{q['id']}", json={"nouveau": "république populaire de Chine"})
    assert r.status_code == 200 and r.json() == {"ok": True, "lieu": "chine", "ajoutes": []}
    assert not main.ETAT["base"].lire("SELECT * FROM lieu_ajoute")


@pytest.mark.parametrize("nature", ["Q27686", "Q543654", None])
def test_un_batiment_n_est_pas_un_lieu(client, faux, nature):
    faux["wikidata"].entites["Q30"] = _element("États-Unis", pays="Q30", point=(39.8, -98.6))
    q = _question(client, faux, "Q29970", _element("Palace Imaginaire", pays="Q30", point=(40.0, -74.0), nature=nature))
    r = client.post(f"/api/a-traiter/{q['id']}", json={"nouveau": "Palace Imaginaire"})
    assert r.status_code == 422 and "ni une ville" in r.json()["detail"] and len(_ouverte(client)) == 1
    assert not main.ETAT["base"].lire("SELECT * FROM lieu_ajoute")


def test_ville_sous_sa_region_connue_et_nom_jamais_evoque(client, faux):
    faux["wikidata"].entites["Q30"] = _element("États-Unis", pays="Q30", point=(39.8, -98.6))
    faux["wikidata"].entites["Q99"] = _element("Californie", pays="Q30", point=(36.8, -119.4))
    faux["wikidata"].entites["Q108"] = _element("comté inventé", pays="Q30", point=(37.0, -120.0), dans="Q99")
    q = _question(client, faux, "Q29980", _element("Grenouilleville", pays="Q30", point=(37.1, -120.1), nature="Q515", dans="Q108"))
    assert client.post(f"/api/a-traiter/{q['id']}", json={"nouveau": "Grenouilleville"}).status_code == 200
    lieu = _lieu(client, "Grenouilleville")
    assert lieu["type"] == "ville" and lieu["chemin"] == ["États-Unis", "Californie", "Grenouilleville"]
    lieux = main.ETAT["lieux"]
    assert lieux.trouver_nom("Grenouilleville") == lieu["id"] and lieux.evoques("Grenouilleville Sour") == ([], [])


def test_element_redirige(client, faux):
    faux["wikidata"].redirige["Q29970"] = "Q29990"
    element = {**_element("Freedonie", pays="Q29990", point=(12.5, 3.0)), "id": "Q29990"}
    q = _question(client, faux, "Q29990", element)
    main.ETAT["base"].ecrire("UPDATE a_traiter SET donnees = json_set(donnees, '$.candidats[0].origine', 'Q29970') WHERE id = ?", q["id"])
    assert client.post(f"/api/a-traiter/{q['id']}", json={"nouveau": "Freedonie"}).json()["lieu"] == "wd-q29990"


def test_question_reglee_pendant_la_recherche(client, faux, monkeypatch):
    q = _question(client, faux, "Q29990", _element("Freedonie", pays="Q29990", point=(12.5, 3.0)))
    vrai = main.situer

    def pendant(*a, **k):
        assert client.post(f"/api/a-traiter/{q['id']}", json={}).status_code == 200        # « Aucune » entre-temps
        return vrai(*a, **k)

    monkeypatch.setattr(main, "situer", pendant)
    assert client.post(f"/api/a-traiter/{q['id']}", json={"nouveau": "Freedonie"}).status_code == 404
    assert _lieu(client, "Freedonie") is None and par_titre(client)["Négroni"]["cree_a"] == []


def test_lieu_orphelin_retire_a_la_derniere_annulation(client, faux):
    q = _question(client, faux, "Q29990", _element("Freedonie", pays="Q29990", point=(12.5, 3.0)))
    client.post(f"/api/a-traiter/{q['id']}", json={"nouveau": "Freedonie"})
    premiere, lieu = _ligne(client), _lieu(client, "Freedonie")["id"]
    base = main.ETAT["base"]
    autre = base.un("SELECT id FROM recette WHERE titre != 'Négroni' ORDER BY id LIMIT 1")["id"]
    base.ecrire("INSERT INTO a_traiter (type, recette_id, donnees, cree_le) VALUES ('origine', ?, '{}', '2026-01-01')", autre)
    client.post(f"/api/a-traiter/{_ouverte(client)[0]['id']}", json={"lieu": lieu})
    seconde = _ligne(client)
    assert client.post(f"/api/journal/{premiere['id']}/annuler").status_code == 200
    assert _lieu(client, "Freedonie")                                         # l'autre recette l'emploie encore
    assert client.post(f"/api/journal/{seconde['id']}/annuler").status_code == 200
    assert _lieu(client, "Freedonie") is None


def test_maintenir_seulement_quand_annuler_efface(client, faux):
    q = _question(client, faux, "Q29990", _element("Freedonie", pays="Q29990", point=(12.5, 3.0)))
    client.post(f"/api/a-traiter/{q['id']}", json={})
    assert not _ligne(client).get("maintenir")                                # « Aucune » : rien à effacer
    client.post(f"/api/journal/{_ligne(client)['id']}/annuler")
    client.post(f"/api/a-traiter/{q['id']}", json={"lieu": "italie"})
    assert _ligne(client)["maintenir"] is True                                # l'origine n'existait pas
