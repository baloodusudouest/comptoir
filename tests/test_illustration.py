"""0.14.0 : illustration d'un cocktail fabriquée par le PC. Règles (sans IA), appel du PC (clé, secours, pannes), fiche, réimport."""
import json
import re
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
        res.append({"ingredient": ing, "nom": ligne.nom, "quantite": ligne.quantite, "unite": ligne.unite,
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
    assert "On the table: an orange." in d.consigne and "bottle of gin" in d.consigne and 'wide cream paper label reads "GIN"' in d.consigne
    assert "two tiny miniature bottles" in d.consigne and d.consigne.index('"BITTER"') < d.consigne.index('"VERMOUTH"')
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


# ---------------------------------------------------------------- étiquette (0.18.0)

@pytest.mark.parametrize("ligne, mot", [
    ("4 cl de rhum ambré", "RHUM AMBRE"), ("4 cl de rhum blanc", "RHUM BLANC"), ("4 cl de rhum brun", "RHUM BRUN"), ("4 cl de scotch", "WHISKY"), ("4 cl de Campari", "BITTER"), ("4 cl de kirsch", "KIRSCH"),
    ("4 cl de prosecco", "PROSECCO"), ("4 cl de crème de cassis", "CASSIS"), ("4 cl de Cointreau", "TRIPLE SEC")])
def test_etiquette_du_bon_alcool(ligne, mot):
    c = demande("Essai", [ligne], verre="coupe").consigne
    assert f'"{mot}"' in c and "no letters" not in c and "blank label" not in c


def test_etiquette_verre_haut_garde_la_formulation_sans_pied():
    c = demande("Essai", ["4 cl de vodka", "10 cl de jus de tomate"], verre="highball").consigne
    assert 'label that reads "VODKA"' in c and "standing in front" not in c


def test_etiquette_courte_en_majuscules_sans_accent_ni_marque():
    marques = {"CAMPARI", "APEROL", "SUZE", "CHARTREUSE", "BENEDICTINE", "GALLIANO", "DRAMBUIE", "STREGA", "PIMMS", "LILLET", "COINTREAU"}
    for id_, r in illustration.regles()["ingredients"].items():
        if r.get("bouteille") or "etiquette" in r:
            assert re.fullmatch(r"[A-Z ]{3,10}", r["etiquette"]) and r["etiquette"] not in marques, id_


@pytest.mark.parametrize("lignes, grande, petites", [
    (["2 cl de crème de cassis", "10 cl de champagne"], "CHAMPAGNE", ["CASSIS"]),
    (["2 traits d'absinthe", "6 cl de cognac"], "COGNAC", ["ABSINTHE"]),                       # deux traits ne font pas 2 cl
    (["3 cl de triple sec", "3 cl de rhum blanc"], "RHUM BLANC", ["TRIPLE SEC"]),                    # à égalité : le spiritueux
    (["4 cl de rhum blanc", "2 cl de rhum brun", "2 cl de curaçao"], "RHUM BLANC", ["RHUM BRUN", "CURACAO"]),     # les deux rhums se voient
    (["4 cl de gin", "2 cl de triple sec", "1 cl de Cointreau"], "GIN", ["TRIPLE SEC"]),         # même nom : une seule bouteille
    (["5 cl de vodka", "1 cl de gin", "2 cl de tequila", "2 cl de rhum blanc", "2 cl de triple sec"], "VODKA", ["TEQUILA", "RHUM BLANC", "TRIPLE SEC"]),
])
def test_grande_bouteille_et_mignonnettes(lignes, grande, petites):
    c = demande("Essai", lignes, verre="coupe").consigne
    assert re.findall(r'"([A-Z ]+)"', c) == [grande, *petites]
    assert c.index("one large glass bottle") < c.index("tiny miniature") and "no letters" not in c


def test_fruit_peint_sur_les_liqueurs_seulement():
    c = demande("Essai", ["4 cl de vodka", "2 cl de crème de pêche", "2 cl de crème de cassis"], verre="highball").consigne
    assert 'reads "PECHE" under a small painting of a peach' in c and 'reads "CASSIS" under a small painting of blackcurrants' in c
    assert '"VODKA" in large bold black capital letters.' in c
    assert '"AMARETTO" in large bold black capital letters under a small painting of almonds.' in demande("Essai", ["4 cl d'amaretto"]).consigne
    assert "painting of" not in demande("Essai", ["4 cl de gin", "2 cl de vermouth sec"]).consigne.split("illustration", 1)[1]


def test_mignonnettes_laissent_deux_elements_au_plus_sur_la_table():
    c = demande("Essai", ["4 cl de gin", "2 cl de Campari", "2 cl de jus d'orange", "2 cl de jus de citron", "2 cl de jus d'ananas"]).consigne
    assert len(re.search(r"On the table: ([^.]+)\.", c)[1].split(", ")) == 2


def test_quantite_corrigee_ne_change_pas_l_empreinte_meme_si_la_grande_bouteille_change():
    a, b = demande("Essai", ["4 cl de gin", "2 cl de vodka"]), demande("Essai", ["2 cl de gin", "4 cl de vodka"])
    assert a.empreinte == b.empreinte and a.consigne != b.consigne


def test_sans_alcool_ni_bouteille_ni_lettres():
    c = demande("Essai", ["10 cl de jus d'orange"]).consigne
    assert "No bottle anywhere" in c and "no letters" in c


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


# ---------------------------------------------------------------- lots (0.17.0)

def possibles(c, n):
    """Des recettes dont l'image est possible ; le livre d'essai en a peu, on le complète."""
    ids = [x["id"] for x in recettes(c).values() if main._demande_illustration(x["id"])]
    livre = main.B().un("SELECT id FROM livre")["id"]
    while len(ids) < n:
        k = main.B().ecrire("INSERT INTO recette (livre_id, titre) VALUES (?, ?)", livre, f"Essai {len(ids)}")
        main.B().ecrire("INSERT INTO ligne (recette_id, ordre, texte, nom, ingredient) VALUES (?, 0, 'gin', 'gin', 'gin')", k)
        ids.append(k)
    return ids[:n]


def vite(test, secondes=5):
    fin = time.monotonic() + secondes
    while time.monotonic() < fin:
        if (r := test()):
            return r
        time.sleep(0.02)
    raise AssertionError("trop long")


def test_lot_dans_l_ordre_et_la_fiche_passe_devant(maison, faux):
    a, b, c = possibles(maison, 3)
    faux["pc"].bloque = threading.Event()
    assert maison.post("/api/images", json={"recettes": [a, b, a]}).json() == {"ajoutees": 2, "deja": 0, "impossibles": 0}
    vite(lambda: maison.get("/api/images").json()["en_cours"])
    assert maison.post("/api/images", json={"recettes": [a, b]}).json()["deja"] == 2
    maison.post(f"/api/recettes/{c}/illustration")
    s = maison.get("/api/images").json()
    assert s["en_cours"]["id"] == a and [x["id"] for x in s["attente"]] == [c, b] and s["attente_total"] == 2
    faux["pc"].bloque.set()
    main.ETAT["images"].attendre()
    assert [x["recette"] for x in maison.get("/api/images").json()["traitees"]] == [b, c, a]
    phrases = [x["phrase"] for x in maison.get("/api/journal").json()["lignes"]]
    assert sum("fabriquée par le PC" in p for p in phrases) == 1 and any("2 images demandées" in p for p in phrases)   # un lot : une ligne


def test_lot_pc_eteint_attend_puis_reprend(maison, faux):
    a, b, c = possibles(maison, 3)
    faux["pc"].injoignables = {"pc-wifi.test", "pc-cable.test"}
    maison.post("/api/images", json={"recettes": [a, b]})
    s = vite(lambda: (x := maison.get("/api/images").json())["pause"] and x)
    assert "éteint" in s["pause"] and s["attente_total"] == 2 and s["total"] == 0           # rien n'est perdu ni compté raté
    assert "éteint" in maison.get(f"/api/recettes/{a}/illustration").json()["fabrication"]["message"]
    faux["pc"].injoignables = set()
    maison.post("/api/images", json={"recettes": [c]})                                     # une demande réveille la file
    main.ETAT["images"].attendre()
    assert maison.get("/api/images").json()["reussies"] == 3


def test_vider_la_file(maison, faux):
    ids = possibles(maison, 3)
    faux["pc"].injoignables = {"pc-wifi.test", "pc-cable.test"}
    maison.post("/api/images", json={"recettes": ids})
    vite(lambda: maison.get("/api/images").json()["pause"])
    assert maison.delete("/api/images/file").json() == {"retirees": 3}
    main.ETAT["images"].attendre()
    s = maison.get("/api/images").json()
    assert s["attente"] == [] and s["pause"] == "" and s["total"] == 0


def test_moteur_en_panne_n_use_pas_toute_la_file(maison, faux):
    ids = possibles(maison, 5)
    faux["pc"].statut = 500
    maison.post("/api/images", json={"recettes": ids})
    s = vite(lambda: (x := maison.get("/api/images").json())["pause"] and x)
    assert "Trois images" in s["pause"] and s["attente_total"] == 2 and s["total"] == 3
    maison.delete("/api/images/file")


def test_liaison_coupee_trois_fois_compte_ratee(maison, faux, monkeypatch):
    monkeypatch.setattr("app.images_pc.REESSAI_S", 0.01)
    rid = recettes(maison)["Négroni"]["id"]

    def coupe(requete):
        if requete.url.path == "/v1/models":
            return httpx.Response(200, json={"data": []})
        raise httpx.ReadError("coupé", request=requete)
    main.ETAT["images"].moteur._client = httpx.Client(transport=httpx.MockTransport(coupe))
    maison.post("/api/images", json={"recettes": [rid]})
    main.ETAT["images"].attendre()
    s = maison.get("/api/images").json()
    assert s["attente_total"] == 0 and s["total"] == 1 and "coupé" in s["traitees"][0]["message"]


def test_la_file_survit_a_un_redemarrage(tmp_path, faux):
    reglages = dict(images_url=WIFI, images_url_secours=CABLE, images_cle=FauxPC.CLE)
    faux["pc"].injoignables = {"pc-wifi.test", "pc-cable.test"}
    with fabriquer_client(tmp_path, faux, **reglages) as c:
        c.post("/api/connexion", json={"mot_de_passe": MDP})
        c.post("/api/livres/import", content=livre_scriptorium())
        ids = possibles(c, 2)
        c.post("/api/images", json={"recettes": ids})
        vite(lambda: c.get("/api/images").json()["pause"])
    faux["pc"].injoignables = set()
    with fabriquer_client(tmp_path, faux, **reglages) as c:
        c.post("/api/connexion", json={"mot_de_passe": MDP})
        main.ETAT["images"].attendre()
        s = c.get("/api/images").json()
        assert s["attente_total"] == 0 and s["reussies"] == 2


def test_refaire_toutes_les_images(maison, faux):
    assert maison.post("/api/images/refaire").status_code == 409                          # rien à refaire
    a, b, c = possibles(maison, 3)
    noms = [fabriquer(maison, r)["illustration"] for r in (a, b)]
    maison.post(f"/api/recettes/{b}/favori", json={"favori": True})
    faux["pc"].bloque = threading.Event()
    assert maison.post("/api/images/refaire").json()["ajoutees"] == 2
    s = vite(lambda: (x := maison.get("/api/images").json())["en_cours"] and x)
    assert s["en_cours"]["id"] == b and maison.get(f"/api/recettes/{b}").json()["illustration"] == noms[1]   # favori d'abord, l'ancienne reste
    faux["pc"].bloque.set()
    main.ETAT["images"].attendre()
    apres = [maison.get(f"/api/recettes/{r}").json()["illustration"] for r in (a, b, c)]
    assert apres[0] != noms[0] and apres[1] != noms[1] and apres[2] is None and len(fichiers()) == 2


@pytest.mark.parametrize("corps", [{}, {"recettes": []}, {"recettes": "1"}, {"recettes": [True]}, {"recettes": ["1"]}])
def test_lot_refuse(maison, corps):
    assert maison.post("/api/images", json=corps).status_code == 400


def test_lot_sans_reglage(client):
    assert client.get("/api/session").json()["images"] is False
    assert client.post("/api/images", json={"recettes": [1]}).status_code == 409


def test_lot_sans_connexion(maison):
    maison.cookies.clear()
    assert maison.post("/api/images", json={"recettes": [1]}).status_code == 401
    assert maison.post("/api/images/refaire").status_code == 401 and maison.delete("/api/images/file").status_code == 401


def test_lot_laisse_de_cote_une_recette_sans_ingredient_reconnu(maison, faux):
    mauvaise = next(x["id"] for x in recettes(maison).values() if not main._demande_illustration(x["id"]))
    assert maison.post("/api/images", json={"recettes": [mauvaise]}).json() == {"ajoutees": 0, "deja": 0, "impossibles": 1}


def test_l_ia_du_pc_attend_la_fin_de_la_soiree_douze_points(tmp_path, faux, monkeypatch):
    """0.30.0 : le PC dessine l'écran de la télé pendant une soirée Douze points : aucune image ne part, puis la file reprend."""
    import httpx

    from app import images_pc
    soiree = {"en_cours": True, "panne": False, "lu": 0}

    def douze(r):
        soiree["lu"] += 1
        if soiree["panne"]:
            raise httpx.ConnectError("éteint", request=r)
        assert r.url.path == "/externe/calendrier"
        return httpx.Response(200, json={"en_cours": soiree["en_cours"], "soirees": []})
    monkeypatch.setenv("MAISON_JETON", "jeton-commun-de-test-12345")
    monkeypatch.setattr(images_pc, "SOIREE_S", 0.1)
    c = fabriquer_client(tmp_path, faux, images_url=WIFI, images_cle=FauxPC.CLE, douze_points_url="http://douze.test")
    main.ETAT["client_maison"] = httpx.Client(transport=httpx.MockTransport(douze))
    try:
        with c:
            c.post("/api/connexion", json={"mot_de_passe": MDP})
            assert c.post("/api/livres/import", content=livre_scriptorium()).status_code == 200
            a, b = possibles(c, 2)
            c.post("/api/images", json={"recettes": [a]})
            c.post(f"/api/recettes/{b}/illustration")                                     # même une seule, depuis une fiche
            vite(lambda: "Douze points" in c.get("/api/images").json()["pause"])
            assert "Douze points" in c.get(f"/api/recettes/{b}/illustration").json()["fabrication"]["message"]
            soiree["panne"] = True                                                        # il redémarre en pleine soirée : on attend toujours
            vite(lambda: soiree["lu"] > 6)
            assert c.get("/api/images").json()["attente_total"] == 2 and c.get("/api/images").json()["total"] == 0
            soiree.update(panne=False, en_cours=False)
            main.ETAT["images"].attendre()
            assert c.get("/api/images").json()["reussies"] == 2
    finally:
        main.ETAT.pop("client_maison", None)
