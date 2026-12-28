"""Contrat 4 (socle 0.12.0) : « À traiter » lu par l'Anneau. GET /api/maison/a-traiter : accès par session ou ANNEAU_CLE
(jamais MAISON_JETON), mêmes nombres que l'écran, nombre remis à jour tout de suite après un geste. Données inventées."""
from app import main, maison
from tests.conftest import MDP, fabriquer_client
from tools.fabrique import livre_deux_colonnes

CLE = "cle-anneau-de-test-1234567890"
IDS = ["commande", "anecdote", "image", "recette", "ingredient", "origine", "evoque"]
NOMS = {"commande": "Commandes des invités", "anecdote": "Anecdotes des invités", "image": "Images douteuses", "recette": "Recettes à vérifier", "ingredient": "Nouveaux ingrédients", "origine": "Origines à vérifier",
        "evoque": "Lieux évoqués ambigus"}


def lire_anneau(client):
    return client.get("/api/maison/a-traiter", headers={"Authorization": f"Bearer {CLE}"})


def test_acces_session_ou_cle_anneau_seulement(tmp_path, faux, monkeypatch):
    with fabriquer_client(tmp_path, faux) as client:                      # sans session
        assert client.get("/api/maison/a-traiter").status_code == 401
        monkeypatch.setenv("MAISON_JETON", "jeton-commun-de-test-12345")
        assert client.get("/api/maison/a-traiter",
                          headers={"Authorization": "Bearer jeton-commun-de-test-12345"}).status_code == 401
        monkeypatch.setenv("ANNEAU_CLE", CLE)
        assert lire_anneau(client).status_code == 200
        assert client.get("/api/maison/a-traiter", headers={"Authorization": "Bearer mauvaise"}).status_code == 401
        assert client.post("/api/maison/a-traiter", headers={"Authorization": f"Bearer {CLE}"}).status_code in (401, 404, 405)
        assert client.post("/api/connexion", json={"mot_de_passe": MDP}).status_code == 200
        assert client.get("/api/maison/a-traiter").status_code == 200          # la session suffit


def test_ids_et_nombres_egaux_a_ceux_de_l_ecran(client, monkeypatch):
    monkeypatch.setenv("ANNEAU_CLE", CLE)
    client.post("/api/livres/import?nom=livre.epub", content=livre_deux_colonnes())
    ecran = {t["type"]: t for t in client.get("/api/a-traiter").json()["tuiles"]}
    r = lire_anneau(client)
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    corps = r.json()
    assert corps["contrat"] == 1 and corps["lien"] == "#/a-traiter"
    assert [t["id"] for t in corps["tuiles"]] == IDS
    for t in corps["tuiles"]:
        assert t["nom"] == NOMS[t["id"]] == ecran[t["id"]]["nom"]
        assert t["nombre"] == ecran[t["id"]]["nombre"]
    assert corps["total"] == sum(t["nombre"] for t in corps["tuiles"])
    assert ecran["recette"]["nombre"] >= 1                                    # le livre d'essai laisse au moins un doute


def test_un_geste_change_le_nombre_vu_par_l_anneau(client, monkeypatch):
    monkeypatch.setenv("ANNEAU_CLE", CLE)
    client.post("/api/livres/import?nom=livre.epub", content=livre_deux_colonnes())
    avant = {t["id"]: t["nombre"] for t in lire_anneau(client).json()["tuiles"]}   # calcul gardé 60 s
    question = next(e for e in client.get("/api/a-traiter").json()["elements"] if e["type"] == "recette")
    assert client.post(f"/api/a-traiter/{question['id']}", json={"action": "valider"}).status_code == 200
    apres = {t["id"]: t["nombre"] for t in lire_anneau(client).json()["tuiles"]}
    assert apres["recette"] == avant["recette"] - 1
    assert {k: v for k, v in apres.items() if k != "recette"} == {k: v for k, v in avant.items() if k != "recette"}


def test_import_et_ignorer_oublient_aussi(client, monkeypatch):
    monkeypatch.setenv("ANNEAU_CLE", CLE)
    assert lire_anneau(client).json()["total"] == 0                          # lecture gardée 60 s
    client.post("/api/livres/import?nom=livre.epub", content=livre_deux_colonnes())
    apres_import = lire_anneau(client).json()["total"]
    assert apres_import > 0
    question = next(e for e in client.get("/api/a-traiter").json()["elements"] if e["type"] == "recette")
    assert client.post(f"/api/recettes/{question['recette_id']}/ignorer").status_code == 200
    assert lire_anneau(client).json()["total"] < apres_import


def test_copies_communes_du_contrat_4():
    assert maison.CONTRAT_A_TRAITER == 1 and main.A_TRAITER is not None
