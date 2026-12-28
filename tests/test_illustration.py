"""0.14.0 : illustration d'un cocktail fabriquée par le PC. Règles (sans IA), appel du PC (clé, secours, pannes), fiche, réimport."""
import json
import sqlite3
import threading
import time

import httpx
import pytest

from app import illustration, main
from app.base import Base
from app.images_pc import ErreurImage, MoteurPC
from app.ingredients import Arbre, lire_ligne, rapprocher
from tests.conftest import MDP, FauxPC, fabriquer_client
from tools.fabrique import livre_scriptorium

ARBRE = Arbre()
WIFI, CABLE = "http://pc-wifi.test:8368", "http://pc-cable.test:8368"


def demande(titre, lignes, **infos):
    res = []
    for t in lignes:
        ligne = lire_ligne(t)
        ing = rapprocher(ARBRE, ligne)
        res.append({"ingredient": ing, "nom": ligne.nom, "quantite": ligne.quantite,
                    "facultatif": ligne.facultatif or bool(ing and ARBRE.noeuds[ing].garniture)})
    return illustration.preparer(titre, res, {{"verre": "Verre", "deco": "Déco"}[k]: v for k, v in infos.items()}, ARBRE)


# ---------------------------------------------------------------- règles

def test_les_regles_ne_citent_que_des_ingredients_connus():
    assert set(illustration.regles()["ingredients"]) <= set(ARBRE.noeuds)


@pytest.mark.parametrize("lignes, couleur", [
    (["3 cl de gin", "3 cl de Campari", "3 cl de vermouth rouge"], "transparent deep red"),
    (["5 cl de vodka", "2 cl de liqueur de café", "3 cl de café"], "very dark brown coffee"),
    (["5 cl de vodka", "2 cl de liqueur de café", "3 cl de crème liquide"], "creamy light brown"),
    (["5 cl de vodka", "10 cl de jus de tomate", "1 cl de jus de citron"], "thick opaque tomato red"),
    (["2 cl de crème de cassis", "10 cl de champagne"], "sparkling raspberry pink with fine bubbles"),
    (["4 cl de tequila", "2 cl de cointreau", "2 cl de jus de citron vert"], "cloudy pale lime green"),
    (["5 cl de rhum blanc", "10 cl de jus d'ananas", "5 cl de crème de coco"], "creamy pale yellow"),
    (["5 cl de bourbon", "3 cl de jus de citron", "1 blanc d'œuf"], "transparent golden amber, topped with a white foam"),
    (["5 cl de gin", "1 cl de vermouth sec"], "almost colourless"),
])
def test_couleur_de_la_boisson(lignes, couleur):
    assert demande("Essai", lignes).couleur == couleur


def test_couleur_tue_quand_un_ingredient_inconnu_peut_la_changer():
    d = demande("Mystère", ["4 cl de sève de bouleau", "2 cl de gin"])
    assert d.couleur is None and "drink inside" not in d.consigne
    assert demande("Mystère", ["4 cl de sève de bouleau", "2 cl de jus de tomate"]).couleur == "thick opaque tomato red"


def test_verre_deco_table_et_bouteille():
    d = demande("Négroni", ["3 cl de gin", "3 cl de Campari", "3 cl de vermouth rouge"], verre="old-fashioned", deco="zeste d'orange")
    assert "in a short wide tumbler glass" in d.consigne and "Garnished with an orange peel." in d.consigne
    assert "on the table: an orange." in d.consigne and "bottle of gin with a blank label" in d.consigne
    d = demande("Margarita", ["4 cl de tequila", "2 cl de jus de citron vert"], verre="coupe", deco="verre givré au sel, rondelle de citron vert")
    assert "a salt rim and a lime wheel" in d.consigne and "lemon" not in d.consigne      # un citron vert n'est pas aussi un citron
    d = demande("Fraisier", ["4 fraises", "jus de citron", "basilic", "eau gazeuse"])
    assert "No bottle" in d.consigne and "strawberries, a lemon" in d.consigne and "raspberries" not in d.consigne
    assert d.verre == "haut" and not d.verre_du_livre                                      # verre absent du livre : boisson allongée


def test_jamais_de_negation_sur_le_verre_ni_le_cadre():
    """« without a border » fait apparaître un cadre, « without a stem » un pied (essais du 27/12/2026)."""
    textes = json.dumps([v["texte"] for v in illustration.regles()["verres"]]) + demande("X", ["5 cl de gin"]).consigne
    assert not any(m in textes.lower() for m in ("without", "border", "frame", "margin", "stemless"))


def test_empreinte_quantites_nom_et_ingredients():
    a = demande("Négroni", ["3 cl de gin", "3 cl de Campari"], verre="coupe")
    assert a.empreinte == demande("NEGRONI", ["2 cl de Campari", "6 cl de gin"], verre="coupe").empreinte     # quantité, ordre, accent : rien ne change
    assert a.empreinte != demande("Négroni", ["3 cl de gin", "3 cl d'Aperol"], verre="coupe").empreinte
    assert a.empreinte != demande("Autre", ["3 cl de gin", "3 cl de Campari"], verre="coupe").empreinte


# ---------------------------------------------------------------- appel du PC

def moteur(pc, secours=CABLE, cle=FauxPC.CLE):
    return MoteurPC(WIFI, secours, cle, httpx.Client(transport=httpx.MockTransport(pc)))


def test_wifi_puis_cable_seulement_si_injoignable():
    pc = FauxPC()
    m = moteur(pc)
    assert m.contacter() == WIFI and {d.url.host for d in pc.demandes} == {"pc-wifi.test"}
    pc.injoignables = {"pc-wifi.test"}
    m = moteur(pc)
    m.image("x", 1)
    assert [d.url.host for d in pc.demandes if d.method == "POST"] == ["pc-cable.test"]
    pc.injoignables = {"pc-wifi.test", "pc-cable.test"}
    with pytest.raises(ErreurImage, match="éteint"):
        moteur(pc).contacter()


def test_cle_refusee_n_essaie_pas_l_autre_adresse():
    pc = FauxPC()
    with pytest.raises(ErreurImage, match="refuse la clé"):
        moteur(pc, cle="fausse").contacter()
    assert len(pc.demandes) == 1


def test_une_demande_partie_ne_part_jamais_deux_fois():
    pc = FauxPC()
    m = moteur(pc)
    m.contacter()
    pc.injoignables = {"pc-wifi.test"}
    with pytest.raises(ErreurImage, match="coupé"):
        m.image("x", 1)
    assert len([d for d in pc.demandes if d.method == "POST"]) == 1


# ---------------------------------------------------------------- fiche

@pytest.fixture
def maison(tmp_path, faux):
    with fabriquer_client(tmp_path, faux, images_url=WIFI, images_url_secours=CABLE, images_cle=FauxPC.CLE) as c:
        c.post("/api/connexion", json={"mot_de_passe": MDP})
        assert c.post("/api/livres/import", content=livre_scriptorium()).status_code == 200
        yield c


def recettes(c):
    return {r["titre"]: r for r in c.get("/api/recettes").json()["recettes"]}


def fabriquer(c, rid):
    assert c.post(f"/api/recettes/{rid}/illustration").status_code == 202
    main.ETAT["images"].attendre()
    return c.get(f"/api/recettes/{rid}").json()


def fichiers():
    return sorted(p.name for p in (main.ETAT["cfg"].data / "illustrations").iterdir())


def test_generer_montrer_refaire_retirer(maison, faux):
    rid = recettes(maison)["Négroni"]["id"]
    assert maison.get("/api/session").json()["images"] is True
    f = fabriquer(maison, rid)
    assert f["fabrication"] is None and recettes(maison)["Négroni"]["illustration"] == f["illustration"]
    corps = faux["pc"].images()[0]
    assert set(corps) == {"prompt", "width", "height", "steps", "cfg_scale", "seed", "batch_size"} and corps["width"] == 768
    assert "Négroni" not in corps["prompt"]                                  # ni le nom, ni le livre ne partent au PC
    r = maison.get(f"/api/illustrations/{f['illustration']}")
    assert r.status_code == 200 and r.headers["content-type"] == "image/webp" and "immutable" in r.headers["cache-control"]
    # Refaire : un autre nom (le navigateur ne garde pas l'ancienne), l'ancien fichier s'en va
    g = fabriquer(maison, rid)
    assert g["illustration"] != f["illustration"] and fichiers() == [f"{g['illustration']}.webp"]
    # Retirer : le fichier part, une ligne au Journal
    assert maison.delete(f"/api/recettes/{rid}/illustration").json()["illustration"] is None
    assert fichiers() == [] and maison.get(f"/api/illustrations/{g['illustration']}").status_code == 404
    phrases = [x["phrase"] for x in maison.get("/api/journal").json()["lignes"]]
    assert any("image fabriquée retirée" in p for p in phrases) and any("fabriquée par le PC" in p for p in phrases)


def test_un_cadre_blanc_est_refait_une_fois(maison, faux):
    rid = recettes(maison)["Négroni"]["id"]
    faux["pc"].cadres = 1
    fabriquer(maison, rid)
    graines = [i["seed"] for i in faux["pc"].images()]
    assert len(graines) == 2 and graines[0] != graines[1]
    faux["pc"].cadres = 9
    assert fabriquer(maison, rid)["illustration"] and len(faux["pc"].images()) == 4      # deux tirages au plus, l'image est gardée


def test_pc_eteint_message_clair_et_ancienne_image_gardee(maison, faux):
    rid = recettes(maison)["Négroni"]["id"]
    avant = fabriquer(maison, rid)["illustration"]
    main.ETAT["images"].moteur._gardee = None
    faux["pc"].injoignables = {"pc-wifi.test", "pc-cable.test"}
    f = fabriquer(maison, rid)
    assert f["illustration"] == avant and f["fabrication"]["etat"] == "erreur" and "éteint" in f["fabrication"]["message"]
    assert "test" not in f["fabrication"]["message"] and FauxPC.CLE not in json.dumps(f)
    faux["pc"].injoignables = set()
    assert fabriquer(maison, rid)["fabrication"] is None


@pytest.mark.parametrize("brut", ["pas-une-image", "%%%"])
def test_reponse_illisible(maison, faux, brut):
    faux["pc"].brut = brut
    f = fabriquer(maison, recettes(maison)["Négroni"]["id"])
    assert f["fabrication"]["etat"] == "erreur" and f["illustration"] is None and fichiers() == []


def test_double_clic_une_seule_image_et_file_dans_l_ordre(maison, faux):
    liste = [recettes(maison)[n] for n in ("Négroni", "Daïquiri de la maison")]
    faux["pc"].bloque = threading.Event()
    for r in (liste[0], liste[0], liste[1]):
        maison.post(f"/api/recettes/{r['id']}/illustration")
    etats = [maison.get(f"/api/recettes/{r['id']}/illustration").json()["fabrication"]["etat"] for r in liste]
    assert etats == ["en_cours", "attente"]
    faux["pc"].bloque.set()
    main.ETAT["images"].attendre()
    assert len(faux["pc"].images()) == 2


def test_recette_corrigee_pendant_la_fabrication(maison, faux):
    rid = recettes(maison)["Négroni"]["id"]
    faux["pc"].bloque = threading.Event()
    maison.post(f"/api/recettes/{rid}/illustration")
    maison.put(f"/api/recettes/{rid}", json={"lignes": ["10 cl de jus de tomate"], "etapes": ["Verser."]})
    faux["pc"].bloque.set()
    main.ETAT["images"].attendre()
    f = maison.get(f"/api/recettes/{rid}").json()
    assert f["illustration"] is None and "a changé" in f["fabrication"]["message"]


def test_livre_reimporte_a_neuf_garde_ses_images(maison, faux):
    r = recettes(maison)["Négroni"]
    nom = fabriquer(maison, r["id"])["illustration"]
    livre = maison.get("/api/livres").json()
    livre = (livre["livres"] if isinstance(livre, dict) else livre)[0]["id"]
    assert maison.post(f"/api/livres/{livre}/reimporter", content=livre_scriptorium()).status_code == 200
    apres = recettes(maison)["Négroni"]
    assert apres["id"] != r["id"] and apres["illustration"] == nom and len(faux["pc"].images()) == 1


def test_sans_reglage_pas_de_bouton(client):
    client.post("/api/livres/import", content=livre_scriptorium())
    assert client.get("/api/session").json()["images"] is False
    assert client.post(f"/api/recettes/{recettes(client)['Négroni']['id']}/illustration").status_code == 409


def test_fichier_jamais_hors_du_dossier(maison):
    for nom in ("..%2f..%2fcomptoir", "0123456789abcdef0123-1", "comptoir"):
        assert maison.get(f"/api/illustrations/{nom}").status_code == 404


def test_verifier_la_fiche_ne_demande_pas_d_image(maison, faux):
    f = maison.post("/api/maison/services/images/verifier").json()
    assert f["etat"] == "repond" and faux["pc"].images() == []


def test_base_d_une_version_precedente(tmp_path):
    b = Base(tmp_path)
    b.fermer()
    cnx = sqlite3.connect(tmp_path / "comptoir.db")
    cnx.execute("ALTER TABLE recette DROP COLUMN illustration")
    cnx.execute("DROP TABLE illustration")
    cnx.commit()
    cnx.close()
    b = Base(tmp_path)
    assert b.lire("SELECT illustration FROM recette") == [] and b.lire("SELECT * FROM illustration") == []
    b.fermer()


# ---------------------------------------------------------------- suivi (0.16.0)

def test_suivi_file_puis_traitees(maison, faux):
    a, b = (recettes(maison)[n]["id"] for n in ("Négroni", "Daïquiri de la maison"))
    vide = maison.get("/api/images").json()
    assert vide["en_cours"] is None and vide["attente"] == [] and vide["traitees"] == [] and vide["avec_image"] == 0
    faux["pc"].bloque = threading.Event()
    for r in (a, b):
        maison.post(f"/api/recettes/{r}/illustration")
    for _ in range(100):
        s = maison.get("/api/images").json()
        if s["en_cours"]:
            break
        time.sleep(0.02)
    assert s["en_cours"]["id"] == a and [x["id"] for x in s["attente"]] == [b]
    faux["pc"].bloque.set()
    main.ETAT["images"].attendre()
    s = maison.get("/api/images").json()
    assert s["en_cours"] is None and s["attente"] == [] and (s["total"], s["reussies"], s["avec_image"]) == (2, 2, 2)
    assert [x["recette"] for x in s["traitees"]] == [b, a] and s["traitees"][0]["illustration"]
    instant = time.time()                                                    # la visite commence ici
    assert maison.get("/api/images", params={"depuis": instant}).json()["total"] == 0
    main.ETAT["images"].moteur._gardee = None
    faux["pc"].injoignables = {"pc-wifi.test", "pc-cable.test"}
    fabriquer(maison, a)
    s = maison.get("/api/images", params={"depuis": instant}).json()
    assert (s["total"], s["reussies"]) == (1, 0) and "éteint" in s["traitees"][0]["message"] and not s["traitees"][0]["reussie"]


def test_suivi_garde_l_historique_d_un_livre_supprime(maison, faux):
    fabriquer(maison, recettes(maison)["Négroni"]["id"])
    main.B().ecrire("DELETE FROM recette")
    x = maison.get("/api/images").json()["traitees"][0]
    assert x["titre"] == "Négroni" and x["recette"] is None and x["reussie"]


def test_suivi_ferme_sans_connexion(maison):
    maison.cookies.clear()
    assert maison.get("/api/images").status_code == 401


def test_suivi_reprend_une_fois_les_images_deja_faites(maison, faux, tmp_path):
    fabriquer(maison, recettes(maison)["Négroni"]["id"])
    b = main.B()
    b.ecrire("DROP TABLE image_traitee")
    dossier = tmp_path / "copie"
    dossier.mkdir()
    b.ecrire(f"VACUUM INTO '{dossier / 'comptoir.db'}'")
    for _ in range(2):                                                       # le second démarrage n'ajoute rien
        c = Base(dossier)
        lignes = c.lire("SELECT * FROM image_traitee")
        c.fermer()
        assert [x["titre"] for x in lignes] == ["Négroni"] and abs(lignes[0]["le"] - time.time()) < 60
