"""0.29.0 : lancer depuis Cocktails › Images (10 par 10 ou tout, dans l'ordre), refaire les anciennes, contrôler par l'IA qui voit."""
import json
import sqlite3

import httpx
import pytest

from app import controle_images, illustration, main
from app.base import Base
from tests.conftest import MDP, FauxPC, fabriquer_client
from tests.test_illustration import CABLE, WIFI, demande, fabriquer, fichiers, recettes, vite
from tools.fabrique import livre_scriptorium

IA, IA_CABLE = "http://pc-wifi.test:11434", "http://pc-cable.test:11434"
MAUVAIS = {"words": ["GNI"], "bottles": 5, "drink_color": "blue"}


@pytest.fixture
def maison(tmp_path, faux, monkeypatch):
    monkeypatch.setattr("app.images_pc.ATTENTE_CARTE_S", 0)
    with fabriquer_client(tmp_path, faux, images_url=WIFI, images_url_secours=CABLE, images_cle=FauxPC.CLE, ollama_url=IA, ollama_url_secours=IA_CABLE) as c:
        c.post("/api/connexion", json={"mot_de_passe": MDP})
        assert c.post("/api/livres/import", content=livre_scriptorium()).status_code == 200
        yield c


def bilan(c):
    return c.get("/api/images/bilan").json()


def attendre():
    main.ETAT["images"].attendre()


# ---------------------------------------------------------------- ce que juge l'IA

def test_attendu_lu_dans_chaque_formulation():
    d = demande("Négroni", ["3 cl de gin", "3 cl de Campari", "3 cl de vermouth rouge"], verre="old-fashioned")
    a = controle_images.attendu(d.consigne)
    assert a["mots"] == ["GIN", "BITTER", "VERMOUTH"] and a["bouteilles"] == 3 and "red" in a["couleurs"]
    assert controle_images.attendu(demande("X", ["5 cl de gin"], verre="coupe").consigne)["mots"] == ["GIN"]
    assert controle_images.attendu(demande("X", ["5 cl de gin"], verre="highball").consigne)["mots"] == ["GIN"]
    sans = controle_images.attendu(demande("X", ["4 fraises", "jus de citron", "eau gazeuse"]).consigne)
    assert sans["mots"] == [] and sans["bouteilles"] == 0


def test_chaque_couleur_des_regles_est_comprise():
    for r in illustration.regles()["ingredients"].values():
        if r.get("couleur"):
            assert controle_images.attendu(f"The drink inside the glass is {r['couleur'][0]}.")["couleurs"], r["couleur"][0]


def test_juger():
    consigne = demande("Négroni", ["3 cl de gin", "3 cl de Campari", "3 cl de vermouth rouge"]).consigne
    bon = {"words": ["Gin", "BITTER", "VERMOUTH"], "bottles": 3, "drink_color": "red"}
    assert controle_images.juger(consigne, bon, False) == []
    raisons = controle_images.juger(consigne, {"words": ["GIN", "BITER"], "bottles": 1, "drink_color": "blue"}, True)
    assert raisons == ["étiquette mal écrite ou illisible : BITTER, VERMOUTH", "1 bouteille au lieu de 3", "boisson bleue", "cadre blanc"]


def test_une_bouteille_de_trop_n_est_pas_une_raison():
    """0.35.0 : l'IA en compte une de trop dès qu'il y a une mignonnette. Deux de trop, ou une de moins : toujours une raison."""
    consigne = demande("Négroni", ["3 cl de gin", "3 cl de Campari", "3 cl de vermouth rouge"]).consigne
    vu = lambda n: {"words": ["GIN", "BITTER", "VERMOUTH"], "bottles": n, "drink_color": "red"}                      # noqa: E731
    assert controle_images.juger(consigne, vu(4), False) == []
    assert controle_images.juger(consigne, vu(5), False) == ["5 bouteilles au lieu de 3"]
    assert controle_images.juger(consigne, vu(2), False) == ["2 bouteilles au lieu de 3"]
    seule = demande("X", ["5 cl de gin"], verre="coupe").consigne
    assert "2 bouteilles au lieu de 1" in controle_images.juger(seule, {"words": ["GIN"], "bottles": 2, "drink_color": "clear"}, False)


def test_famille_des_images_douteuses():
    f = controle_images.famille
    assert f("3 bouteilles au lieu de 2") == f("1 bouteille au lieu de 0") == "bouteille"
    assert f("3 bouteilles au lieu de 4") == f("cadre blanc") == "autre"
    assert f("étiquette mal écrite ou illisible : RHUM, 3 bouteilles au lieu de 2") == "etiquette"
    assert f("3 bouteilles au lieu de 2, boisson rose") == "couleur"


# ---------------------------------------------------------------- générer

def test_generer_dans_l_ordre_favoris_faisables_autres(maison, faux):
    faux["pc"].injoignables = {"pc-wifi.test", "pc-cable.test"}                    # rien ne se peint : on regarde la file
    r = recettes(maison)
    for ing in ("rhum-blanc", "citron-vert", "sirop-sucre"):
        maison.post("/api/bar", json={"ingredient": ing, "present": True})
    maison.post(f"/api/recettes/{r['Négroni']['id']}/favori", json={"favori": True})
    s = main._sans_image()
    assert s["favoris"] == [r["Négroni"]["id"]] and r["Daïquiri de la maison"]["id"] in s["faisables"] and s["autres"]
    ordre = s["favoris"] + s["faisables"] + s["autres"]
    assert maison.post("/api/images/generer", json={"nombre": 2}).json()["ajoutees"] == 2
    assert [x["recette_id"] for x in main.B().lire("SELECT recette_id FROM image_file ORDER BY id")] == ordre[:2]
    avant = sum(bilan(maison)["sans_image"][k] for k in ("favoris", "faisables", "autres"))
    assert avant == len(ordre) - 2                                                  # les deux de la file ne sont plus proposés
    maison.post("/api/images/generer", json={})
    assert [x["recette_id"] for x in main.B().lire("SELECT recette_id FROM image_file ORDER BY id")] == ordre
    assert maison.post("/api/images/generer", json={}).status_code == 409


def test_une_recette_a_verifier_attend(maison):
    n = bilan(maison)["sans_image"]
    rid = recettes(maison)["Négroni"]["id"]
    main.B().ecrire("UPDATE recette SET etat = 'a_verifier' WHERE id = ?", rid)
    assert bilan(maison)["sans_image"]["a_verifier"] == n["a_verifier"] + 1 and rid not in sum((main._sans_image()[k] for k in ("favoris", "faisables", "autres")), [])


def test_meme_cocktail_deux_fois_une_seule_peinture(maison, faux):
    a, b = (recettes(maison)[n]["id"] for n in ("Négroni", "Daïquiri de la maison"))
    main.B().ecrire("DELETE FROM ligne WHERE recette_id = ?", b)
    main.B().ecrire("INSERT INTO ligne (recette_id, ordre, texte, nom, quantite, unite, ingredient, facultatif) SELECT ?, ordre, texte, nom, quantite, unite, ingredient, facultatif FROM ligne WHERE recette_id = ?", b, a)
    main.B().ecrire("UPDATE recette SET titre = 'Négroni', infos = (SELECT infos FROM recette WHERE id = ?) WHERE id = ?", a, b)
    maison.post("/api/images", json={"recettes": [a, b]})
    attendre()
    assert len(faux["pc"].images()) == 1
    assert maison.get(f"/api/recettes/{a}").json()["illustration"] == maison.get(f"/api/recettes/{b}").json()["illustration"] is not None


@pytest.mark.parametrize("nombre", [0, -1, "10", True, 1.5])
def test_nombre_refuse(maison, nombre):
    assert maison.post("/api/images/generer", json={"nombre": nombre}).status_code == 400


# ---------------------------------------------------------------- anciennes

def test_refaire_seulement_celles_qui_changeraient(maison, faux):
    a, b = (recettes(maison)[n]["id"] for n in ("Négroni", "Daïquiri de la maison"))
    noms = [fabriquer(maison, r)["illustration"] for r in (a, b)]
    main.B().ecrire("UPDATE illustration SET regles = 1")                           # d'anciennes règles, mais la même phrase : à jour
    assert bilan(maison)["anciennes"] == 0 and maison.post("/api/images/anciennes").status_code == 409
    main.B().ecrire("UPDATE illustration SET consigne = 'ancienne phrase' WHERE nom = ?", noms[0])
    assert bilan(maison)["anciennes"] == 1
    assert maison.post("/api/images/anciennes").json()["ajoutees"] == 1
    attendre()
    assert maison.get(f"/api/recettes/{a}").json()["illustration"] != noms[0] and maison.get(f"/api/recettes/{b}").json()["illustration"] == noms[1]
    assert bilan(maison)["anciennes"] == 0


# ---------------------------------------------------------------- contrôle

def test_bonne_image(maison, faux):
    rid = recettes(maison)["Négroni"]["id"]
    nom = fabriquer(maison, rid)["illustration"]
    assert bilan(maison)["a_controler"] == 1
    assert maison.post("/api/images/controler").json() == {"ajoutees": 1}
    attendre()
    b = bilan(maison)
    assert (b["bonnes"], b["a_controler"], b["douteuses"]) == (1, 0, 0) and maison.get(f"/api/recettes/{rid}").json()["illustration"] == nom
    vue = faux["ollama"].vues()[0]
    assert vue["model"] == "qwen2.5vl:7b" and "Négroni" not in json.dumps(vue["messages"][0]["content"], ensure_ascii=False)
    assert faux["ollama"].demandes[-1].url.path == "/api/generate"                 # la carte graphique est rendue
    assert maison.post("/api/images/controler").status_code == 409


def test_ratee_une_fois_puis_bonne(maison, faux):
    rid = recettes(maison)["Négroni"]["id"]
    nom = fabriquer(maison, rid)["illustration"]
    faux["ollama"].avis = [MAUVAIS]
    maison.post("/api/images/controler")
    attendre()
    assert len(faux["pc"].images()) == 2 and len(faux["ollama"].vues()) == 2
    assert maison.get(f"/api/recettes/{rid}").json()["illustration"] not in (None, nom) and bilan(maison)["bonnes"] == 1


def douteuse(maison, faux):
    rid = recettes(maison)["Négroni"]["id"]
    fabriquer(maison, rid)
    faux["ollama"].avis = [MAUVAIS, MAUVAIS]
    maison.post("/api/images/controler")
    attendre()
    e = [x for x in maison.get("/api/a-traiter").json()["elements"] if x["type"] == "image"]
    assert len(e) == 1 and maison.get(f"/api/recettes/{rid}").json()["illustration"] is None and len(faux["pc"].images()) == 2
    return rid, e[0]


def test_douteuse_deux_fois_cachee_puis_gardee(maison, faux):
    rid, e = douteuse(maison, faux)
    assert "GIN" in e["raison"] and e["recette_titre"] == "Négroni" and e["ingredients"]
    assert bilan(maison)["douteuses"] == 1 and rid not in sum((main._sans_image()[k] for k in ("favoris", "faisables", "autres")), [])
    assert any(t["id"] == "image" and t["nombre"] == 1 for t in main._tuiles_a_traiter())
    assert maison.post(f"/api/images/douteuses/{e['id']}", json={"action": "garder"}).status_code == 200
    assert maison.get(f"/api/recettes/{rid}").json()["illustration"] == e["nom"] and bilan(maison)["a_controler"] == 0
    assert maison.post(f"/api/images/douteuses/{e['id']}", json={"action": "garder"}).status_code == 404


def test_douteuse_refaite_encore(maison, faux):
    rid, e = douteuse(maison, faux)
    assert maison.post(f"/api/images/douteuses/{e['id']}", json={"action": "refaire"}).status_code == 200
    attendre()
    assert maison.get(f"/api/recettes/{rid}").json()["illustration"] not in (None, e["nom"]) and bilan(maison)["bonnes"] == 1 and len(fichiers()) == 1


def test_douteuse_retiree(maison, faux):
    rid, e = douteuse(maison, faux)
    assert maison.post(f"/api/images/douteuses/{e['id']}", json={"action": "retirer"}).status_code == 200
    assert maison.get(f"/api/recettes/{rid}").json()["illustration"] is None and fichiers() == [] and bilan(maison)["douteuses"] == 0


@pytest.mark.parametrize("action", ["garder", "refaire", "retirer"])
def test_douteuses_en_lot(maison, faux, action):
    r = recettes(maison)
    ids = [x["id"] for x in r.values() if (d := main._demande_illustration(x["id"])) and "reads" in d.consigne][:2]
    assert len(ids) == 2
    for rid in ids:
        fabriquer(maison, rid)
    faux["ollama"].avis = [MAUVAIS] * 4
    maison.post("/api/images/controler")
    attendre()
    e = [x for x in maison.get("/api/a-traiter").json()["elements"] if x["type"] == "image"]
    assert len(e) == 2 and {x["famille"] for x in e} == {"etiquette"}
    envoi = {"action": action, "images": [x["id"] for x in e] + [e[0]["id"], "inconnue"]}
    assert maison.post("/api/images/douteuses", json=envoi).json() == {"faites": 2, "impossibles": 0}
    attendre()
    montrees = [maison.get(f"/api/recettes/{rid}").json()["illustration"] for rid in ids]
    if action == "garder":
        assert sorted(montrees) == sorted(x["nom"] for x in e)
    elif action == "refaire":
        assert len(faux["pc"].images()) == 6            # 2 peintes, 2 refaites, 2 redemandées
    else:
        assert montrees == [None, None] and fichiers() == []
    assert maison.post("/api/images/douteuses", json={"action": action, "images": []}).status_code == 400
    assert maison.post("/api/images/douteuses", json={"action": "brûler", "images": ["x"]}).status_code == 400


def test_douteuse_refaite_depuis_la_fiche(maison, faux):
    rid, e = douteuse(maison, faux)
    assert fabriquer(maison, rid)["illustration"] and bilan(maison)["douteuses"] == 0


def test_douteuse_attend_toujours_apres_un_reimport(maison, faux):
    rid, _ = douteuse(maison, faux)
    main.B().ecrire("DELETE FROM livre")
    assert bilan(maison)["douteuses"] == 0
    maison.post("/api/livres/import", content=livre_scriptorium())
    n = recettes(maison)["Négroni"]
    assert bilan(maison)["douteuses"] == 1 and n["illustration"] is None


def test_les_controles_finissent_avant_de_refaire(maison, faux):
    """La carte graphique ne change de modèle que deux fois : tous les contrôles, puis toutes les images à refaire."""
    for n in ("Négroni", "Daïquiri de la maison"):
        fabriquer(maison, recettes(maison)[n]["id"])
    suite = []
    faux["ollama"].avis = [MAUVAIS] * 4
    ia, pc = faux["ollama"].__class__.__call__, faux["pc"].__class__.__call__
    m = main.ETAT["images"]
    m.controleur._client = httpx.Client(transport=httpx.MockTransport(lambda r: (r.url.path == "/api/chat" and suite.append("voir"), ia(faux["ollama"], r))[1]))
    m.moteur._client = httpx.Client(transport=httpx.MockTransport(lambda r: (r.method == "POST" and suite.append("peindre"), pc(faux["pc"], r))[1]))
    maison.post("/api/images/controler")
    attendre()
    assert suite == ["voir", "voir", "peindre", "peindre", "voir", "voir"] and bilan(maison)["douteuses"] == 2


def test_ia_eteinte_attend_puis_reprend_par_le_cable(maison, faux):
    fabriquer(maison, recettes(maison)["Négroni"]["id"])
    faux["ollama"].injoignables = {"pc-wifi.test", "pc-cable.test"}
    maison.post("/api/images/controler")
    s = vite(lambda: (x := maison.get("/api/images").json())["pause"] and x)
    assert "éteint" in s["pause"] and s["controle"]["attente"] == 1 and maison.get("/api/images/pc").json()["controle"]["pret"] is False
    faux["ollama"].injoignables = {"pc-wifi.test"}
    main.ETAT["images"].reprendre()
    attendre()
    assert bilan(maison)["bonnes"] == 1 and {d.url.host for d in faux["ollama"].demandes if d.url.path == "/api/chat"} == {"pc-cable.test"}


def test_modele_absent_le_dit(maison, faux):
    faux["ollama"].modeles = ["qwen2.5:7b"]
    assert "ollama pull qwen2.5vl:7b" in maison.get("/api/images/pc").json()["controle"]["message"]


def test_avis_illisible_l_image_reste_a_controler(maison, faux):
    rid = recettes(maison)["Négroni"]["id"]
    nom = fabriquer(maison, rid)["illustration"]
    faux["ollama"].avis = [httpx.Response(200, json={"message": {"content": "pas du JSON"}})]
    maison.post("/api/images/controler")
    attendre()
    assert bilan(maison)["a_controler"] == 1 and maison.get(f"/api/recettes/{rid}").json()["illustration"] == nom


def test_le_controle_attend_que_la_carte_soit_libre(maison, faux, monkeypatch):
    fabriquer(maison, recettes(maison)["Négroni"]["id"])
    monkeypatch.setattr("app.images_pc.ATTENTE_CARTE_S", 30)
    maison.post("/api/images/controler")
    assert "carte graphique" in vite(lambda: maison.get("/api/images").json()["pause"]) and not faux["ollama"].vues()
    assert maison.delete("/api/images/file").json() == {"retirees": 1}


def test_sans_ia_reglee(tmp_path, faux):
    with fabriquer_client(tmp_path, faux, images_url=WIFI, images_cle=FauxPC.CLE) as c:
        c.post("/api/connexion", json={"mot_de_passe": MDP})
        assert bilan(c)["controle_regle"] is False and c.post("/api/images/controler").status_code == 409


def test_portes_fermees_sans_session(maison):
    maison.cookies.clear()
    for chemin in ("bilan", "pc"):
        assert maison.get(f"/api/images/{chemin}").status_code == 401
    for chemin in ("generer", "anciennes", "controler", "douteuses", "douteuses/x"):
        assert maison.post(f"/api/images/{chemin}", json={}).status_code == 401


def test_base_de_la_0_28(tmp_path):
    base = Base(tmp_path)
    base.ecrire("INSERT INTO illustration (empreinte, nom, consigne, regles, faite_le) VALUES ('e', 'e-1', 'x', 2, 'hier')")
    base.fermer()
    fichier = next(tmp_path.glob("*.db"))
    cnx = sqlite3.connect(fichier)
    for col in ("controle", "raison", "essais", "recettes"):
        cnx.execute(f"ALTER TABLE illustration DROP COLUMN {col}")
    cnx.execute("ALTER TABLE image_file DROP COLUMN suite")
    cnx.commit()
    cnx.close()
    base = Base(tmp_path)
    assert base.un("SELECT controle, essais, recettes FROM illustration") == {"controle": "", "essais": 0, "recettes": "[]"}
    assert base.lire("SELECT suite FROM image_file") == []
    base.fermer()
