"""La carte des invités (0.20.0) : ce que le lien ouvre et surtout ce qu'il n'ouvre pas, les huit cartes, les prix, les commandes."""
from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from app import main, soiree
from app.ingredients import Arbre, lire_ligne, rapprocher
from tools.carte_demo import RECETTES, remplir

ENVIES = [e["id"] for e in soiree.regles()["envies"]]


@pytest.fixture
def bar(client):
    """Une soirée ouverte, vingt cocktails faisables ; `invite()` : un téléphone neuf, sans session."""
    client.ids = remplir()
    client.soiree = client.post("/api/soiree", json={"ouverte": True}).json()
    return client


def invite():
    return TestClient(main.app)          # sans « with » : l'appli tourne déjà, et rien de la session du bar ne suit


def carte(c, jeton, envie, tour=0):
    r = c.get(f"/invites/{jeton}/cocktails", params={"envie": envie, "tour": tour})
    assert r.status_code == 200, r.text
    return r.json()


def lignes(*textes):
    arbre, res = Arbre(), []
    for t in textes:
        l = lire_ligne(t)
        res.append({"ingredient": rapprocher(arbre, l), "quantite": l.quantite, "unite": l.unite, "facultatif": l.facultatif})
    return arbre, res


# ---------------------------------------------------------------- le lien n'ouvre que la carte

def test_le_lien_n_ouvre_rien_d_autre(bar):
    """Critère 5 : avec le lien d'une soirée ouverte et le cookie d'invité, TOUTE route /api/ répond 401."""
    c, jeton = invite(), bar.soiree["jeton"]
    assert c.get(f"/invites/{jeton}/etat").status_code == 200
    vues = 0
    for route in main.app.routes:
        chemin = getattr(route, "path", "")
        if not chemin.startswith("/api/") or chemin in main.PUBLIQUES:
            continue
        vrai = re.sub(r"\{[^}]+\}", "1", chemin)
        for methode in route.methods - {"HEAD", "OPTIONS"}:
            assert c.request(methode, vrai, json={} if methode in ("POST", "PUT") else None).status_code == 401, f"{methode} {vrai}"
            vues += 1
    assert vues > 40


def test_les_seules_routes_sans_session_des_invites():
    """Une route ajoutée sous /invites/ doit être voulue : cette liste se change à la main."""
    assert {(m, r.path) for r in main.app.routes if getattr(r, "path", "").startswith("/invites") for m in r.methods} == {
        ("GET", "/invites/{jeton}"), ("GET", "/invites/{jeton}/etat"), ("GET", "/invites/{jeton}/cocktails"),
        ("GET", "/invites/{jeton}/image/{nom}"), ("GET", "/invites/{jeton}/logo"), ("POST", "/invites/{jeton}/prix"), ("GET", "/invites/{jeton}/present/{code}"), ("POST", "/invites/{jeton}/commandes"), ("GET", "/invites/{jeton}/commandes/{id_}")}


def test_mauvais_lien_et_bar_ferme(bar):
    jeton, tablette = bar.soiree["jeton"], bar.soiree["tablette"]
    c = invite()
    for faux in ("x", "é", jeton[:-1], jeton + "a", "undefined"):
        for suite in ("etat", "cocktails?envie=moment", "image/" + "0" * 20 + "-1", "commandes/1"):
            assert c.get(f"/invites/{faux}/{suite}").status_code == 404
        assert c.post(f"/invites/{faux}/commandes", json={"recette": 1, "envie": "moment"}).status_code == 404
    assert c.get("/invites/a/b/c").status_code == 404
    bar.post("/api/soiree", json={"ouverte": False})
    for j in (jeton, tablette):
        r = c.get(f"/invites/{j}/etat")
        assert r.status_code == 404 and r.json()["detail"] == "Le bar est fermé."
    neuve = bar.post("/api/soiree", json={"ouverte": True}).json()
    assert neuve["jeton"] != jeton and neuve["tablette"] == tablette
    assert c.get(f"/invites/{jeton}/etat").status_code == 404                 # le vieux QR code reste mort
    assert c.get(f"/invites/{tablette}/etat").json()["tablette"] is True       # la tablette repart toute seule
    remplacee = bar.post("/api/soiree/tablette").json()["tablette"]
    assert c.get(f"/invites/{tablette}/etat").status_code == 404
    assert c.get(f"/invites/{remplacee}/etat").status_code == 200


def test_rien_du_livre_ne_sort(bar):
    c, jeton = invite(), bar.soiree["jeton"]
    for envie in ENVIES:
        r = c.get(f"/invites/{jeton}/cocktails", params={"envie": envie})
        assert "Texte du livre" not in r.text and "Carte du port" not in r.text and " cl " not in r.text
        for k in r.json()["cocktails"]:
            assert set(k) == {"id", "nom", "image", "envie", "envie_nom", "ailleurs", "coeur", "supplement", "alcool", "avec_alcool",
                              "destination", "etoiles"}
    assert c.get(f"/invites/{jeton}/etat").headers["referrer-policy"] == "no-referrer"


def test_une_ecriture_venue_d_un_autre_site_est_refusee(bar):
    c, jeton = invite(), bar.soiree["jeton"]
    c.get(f"/invites/{jeton}/etat")
    r = c.post(f"/invites/{jeton}/commandes", json={"recette": 1, "envie": "moment"}, headers={"Sec-Fetch-Site": "cross-site"})
    assert r.status_code == 403


# ---------------------------------------------------------------- huit cartes : six de l'envie, deux d'ailleurs

def test_six_et_deux(bar):
    c, jeton = invite(), bar.soiree["jeton"]
    d = carte(c, jeton, "hotes")
    memes = [k for k in d["cocktails"] if not k["ailleurs"]]
    autres = [k for k in d["cocktails"] if k["ailleurs"]]
    assert len(memes) == 6 and len(autres) == 2 and d["autres"] is True
    assert all(k["envie"] == "hotes" for k in memes)
    assert len({k["envie"] for k in autres}) == 2 and not {k["envie"] for k in autres} & {"hotes", "hasard"}
    assert len({k["id"] for k in d["cocktails"]}) == 8
    # « Autres idées » : les huit cocktails des hôtes finissent par passer, puis on revient au début
    suite = [k["id"] for k in carte(c, jeton, "hotes", 1)["cocktails"] if not k["ailleurs"]]
    assert len({k["id"] for k in memes} | set(suite)) == 8
    assert [k["id"] for k in carte(c, jeton, "hotes", 2)["cocktails"] if not k["ailleurs"]] == [k["id"] for k in memes]


def test_un_cocktail_dans_deux_livres_ne_fait_qu_une_carte(bar):
    double = main.B().ecrire("INSERT INTO recette (livre_id, ordre, titre) SELECT livre_id, 99, 'BAISER DU PORT' FROM recette WHERE id = ?", bar.ids["Baiser du port"])
    with main.B().transaction() as cnx:
        main._ecrire_lignes(cnx, double, ["4 cl de rhum blanc"])
    assert double not in main._cartes_invites() and bar.ids["Baiser du port"] in main._cartes_invites()
    bar.post(f"/api/recettes/{double}/favori", json={"favori": True})
    assert double in main._cartes_invites() and bar.ids["Baiser du port"] not in main._cartes_invites()


def test_les_hotes_jamais_proposes_ailleurs(bar):
    """Demande du propriétaire : « Me taper les hôtes » (et ses gages) ne vient qu'à qui l'a touchée."""
    c, jeton = invite(), bar.soiree["jeton"]
    for envie in ENVIES:
        for t in range(12):
            for k in carte(c, jeton, envie, t)["cocktails"]:
                assert not k["ailleurs"] or k["envie"] not in ("hotes", "hasard")


def test_quatre_coups_de_coeur_deux_autres_deux_d_ailleurs(bar):
    c, jeton = invite(), bar.soiree["jeton"]
    def page(envie, tour=0):
        cocktails = carte(c, jeton, envie, tour)["cocktails"]
        return [k["coeur"] for k in cocktails if not k["ailleurs"]], [k for k in cocktails if k["ailleurs"]]
    noms = [n for n, *_ in RECETTES[:8]]                                      # les huit cocktails des hôtes
    assert page("hotes")[0] == [False] * 6                                     # aucun favori : la page reste pleine
    for n in noms[:2]:
        bar.post(f"/api/recettes/{bar.ids[n]}/favori", json={"favori": True})
    assert page("hotes")[0] == [True] * 2 + [False] * 4                        # deux favoris seulement : les autres complètent
    for n in noms[2:5]:
        bar.post(f"/api/recettes/{bar.ids[n]}/favori", json={"favori": True})
    memes, ailleurs = page("hotes")
    assert memes == [True] * 4 + [False] * 2 and len(ailleurs) == 2
    assert page("hotes", 1)[0] == [True, False]                                # « Autres idées » : le reste, sans répétition
    for n in noms[5:]:
        bar.post(f"/api/recettes/{bar.ids[n]}/favori", json={"favori": True})
    assert page("hotes")[0] == [True] * 6                                      # que des favoris : ils complètent


def test_la_destination_et_les_etoiles(bar):
    """0.27.0 : chaque carte dit pourquoi elle est là, et seulement dans son envie."""
    c, jeton = invite(), bar.soiree["jeton"]
    cuba, mexique = bar.ids["Cap Cuba"], bar.ids["Escale au Mexique"]
    main.B().ecrire("INSERT OR REPLACE INTO lieu_recette (recette_id, lieu, sorte, etat, source) VALUES (?, 'mexique', 'cree_a', 'sur', 'livre')", cuba)
    main.B().ecrire("UPDATE lieu_recette SET sorte = 'cree_a' WHERE recette_id = ?", mexique)
    assert main._destinations()[cuba] == {"nom": "Cuba", "ne": False}            # le nom fait voyager, avant le lieu de création
    assert main._destinations()[mexique] == {"nom": "Mexique", "ne": True}
    vues = [k for e in ENVIES for k in carte(c, jeton, e)["cocktails"]]
    assert {k["id"] for k in vues if k["destination"]} == {cuba, mexique}
    for k in vues:
        assert bool(k["destination"]) == (k["envie"] == "loin")
        assert bool(k["etoiles"]) == (k["envie"] == "moment" and not k["coeur"])
        assert k["etoiles"] in (0, 4, 5)
    main.B().ecrire("UPDATE lieu_recette SET lieu = 'lieu-disparu' WHERE recette_id = ?", mexique)
    assert "loin" not in main._cartes_invites()[mexique]["envies"]


def test_seulement_ce_que_le_bar_peut_faire(bar):
    """Critère 1 : retirer une bouteille fait disparaître ses cocktails tout de suite, de la carte et des commandes."""
    c, jeton, ids = invite(), bar.soiree["jeton"], bar.ids
    c.get(f"/invites/{jeton}/etat")
    tout = {k["nom"] for t in range(4) for k in carte(c, jeton, "fort", t)["cocktails"]}
    assert "Coup de bôme" in tout
    bar.post("/api/bar", json={"ingredient": "tequila", "present": False})
    for envie in ENVIES:
        for t in range(4):
            assert not {k["nom"] for k in carte(c, jeton, envie, t)["cocktails"]} & {"Coup de bôme", "Corps à corps", "Escale au Mexique"}
    r = c.post(f"/invites/{jeton}/commandes", json={"recette": ids["Coup de bôme"], "envie": "fort"})
    assert r.status_code == 409 and "ne peut plus" in r.json()["detail"]


def test_recette_a_verifier_jamais_montree(bar):
    main.B().ecrire("UPDATE recette SET etat = 'a_verifier' WHERE id = ?", bar.ids["Grand mât"])
    assert bar.ids["Grand mât"] not in main._cartes_invites()


def test_envie_sans_cocktail_pas_montree(bar):
    main.B().ecrire("DELETE FROM lieu_recette")
    envies = [e["id"] for e in invite().get(f"/invites/{bar.soiree['jeton']}/etat").json()["envies"]]
    assert "loin" not in envies and "hotes" in envies


def test_le_plus_fort_d_abord_avec_son_titre_et_le_verre_d_eau(bar):
    d = carte(invite(), bar.soiree["jeton"], "fort")
    titres = [k["alcool"] for k in d["cocktails"] if not k["ailleurs"]]
    assert titres == sorted(titres, reverse=True) and titres[0] >= 35
    assert all("verre d'eau" in k["supplement"] for k in d["cocktails"] if k["envie"] == "fort")
    assert all(k["alcool"] is None for k in d["cocktails"] if k["ailleurs"])


def test_sobre_dit_quand_une_carte_d_ailleurs_a_de_l_alcool(bar):
    d = carte(invite(), bar.soiree["jeton"], "sobre")
    assert {k["nom"] for k in d["cocktails"] if not k["ailleurs"]} == {"Mousse sage", "Vigie fraîche"}
    assert all(k["avec_alcool"] for k in d["cocktails"] if k["ailleurs"])
    assert not any(k["avec_alcool"] for k in d["cocktails"] if not k["ailleurs"])


@pytest.mark.parametrize("textes, grammes, titre", [
    (["6 cl de gin", "1 cl de vermouth sec"], 20.2, 37),
    (["4 cl de rhum blanc", "eau gazeuse"], 12.6, None),                 # soda sans quantité : les grammes, pas le titre
    (["gin", "2 cl de citron"], None, None),                              # alcool sans quantité : rien d'annoncé
    (["4 cl de liquide mystère", "2 cl de gin"], None, None),
    (["10 cl de jus d'ananas"], 0, 0),
    (["4 cl de gin", "1 citron vert", "6 feuilles de menthe"], 12.6, 23),
])
def test_alcool_estime(textes, grammes, titre):
    assert soiree.alcool(*lignes(*textes)) == (grammes, titre)


def test_sobre_ne_laisse_rien_passer():
    assert soiree.sobre(*lignes("10 cl de jus d'ananas", "2 cl de grenadine"))
    assert not soiree.sobre(*lignes("10 cl de jus d'ananas", "2 traits d'Angostura"))
    assert not soiree.sobre(*lignes("10 cl de jus d'ananas", "poudre mystère, pour la décoration"))
    assert not soiree.sobre(Arbre(), [])


@pytest.mark.parametrize("nom, oui", [("Sex on the pier", True), ("Baisers volés", True), ("Cœur de port", True), ("Corps à Corps", True),
                                      ("Virginia sour", False), ("Essex fizz", False), ("Élite du bar", False), ("Bedford", False), ("Clover", False),
                                      ("Slippery Nipple", True), ("Buttery Nipple", True), ("Slow Comfortable Screw", True), ("Hairy Navel", True),
                                      ("Blow Job (Kahlúa)", True), ("Quick Fuck", True), ("Silk Stocking", True), ("Missionary's Downfall", True),
                                      ("Stupid Cupid", True), ("Valentine's Martini", True), ("Elle Loves", True), ("Woo Woo", True), ("Angel's Tit", True),
                                      ("Harvey Wallbanger", True), ("French 69", True), ("Hanky-Panky", True), ("Screwdriver", True),
                                      ("Virgin Mojito", False), ("Virgin Mary", False), ("Hot Buttered Rum", False), ("Mint Julep", False), ("French 75", False),
                                      ("Petit Punch Vieux", False), ("Titanic", False), ("Lustau Flip", False), ("Bangkok Sour", False), ("Hugo", False),
                                      ("Pêche Melba", False), ("Cocktail du port", False), ("Sucre d'orge", False), ("Suckling", False), ("Bitter Sweet", False),
                                      ("Whisky Sour", False), ("Old Fashioned", False), ("Sweet Martini", False), ("Wooden Barrel", False)])
def test_noms_des_hotes(nom, oui):
    from app.ingredients import normaliser
    assert bool(soiree.regles()["mots"].search(normaliser(nom))) is oui


def test_ingredients_de_la_0_24():
    assert [l["ingredient"] for l in lignes("6 gouttes d'eau de rose", "2 cl de liqueur d'abricot", "2 cl de sirop de pêche", "3 cl de vin rosé")[1]] == [
        "eau-de-rose", "liqueur-abricot", "sirop-peche", "vin-rose"]


def test_ingredients_et_degres_existent_dans_l_arbre():
    r, connus = soiree.regles(), Arbre().noeuds
    assert not {*r["dessert"], *r["degres"], *r["pieces"], *r["sans_volume"]} - set(connus)
    arbre = Arbre()
    assert all(soiree.degre(arbre, i) is not None for i in connus)


# ---------------------------------------------------------------- prix

TIRAGE = "a1b2c3d4e5f6"


def tirer(c, jeton, k, tirage=TIRAGE):
    r = c.post(f"/invites/{jeton}/prix", json={"recette": k["id"], "envie": k["envie"], "tirage": tirage})
    assert r.status_code == 200, r.text
    return r.json()["prix"]


def test_la_carte_ne_dit_pas_le_prix_et_la_caisse_le_garde(bar):
    c, ami, jeton = invite(), invite(), bar.soiree["jeton"]
    for x in (c, ami):
        x.get(f"/invites/{jeton}/etat")
    k = carte(c, jeton, "moment")["cocktails"][0]
    assert "prix" not in k
    prix = tirer(c, jeton, k)
    assert len(prix) == 3 and len(set(prix)) == 3 and prix[2] == "Envoyer 1 carte postale au bar"
    assert tirer(c, jeton, k) == prix == tirer(c, jeton, k, "z" * 12)                     # revenir en arrière ne change rien
    assert not set(tirer(ami, jeton, k)[:2]) & set(prix[:2])                              # l'ami a les siens
    for p in bar.get("/api/prix").json():                                                              # vider la liste non plus
        for x in p["prix"]:
            bar.delete(f"/api/prix/{x['id']}")
    assert tirer(c, jeton, k) == prix
    bar.post("/api/prix/remettre")
    n = commander(c, jeton, k, rang=1, anecdote="J'ai versé le café dans la salière.").json()["id"]
    assert bar.get("/api/soiree").json()["commandes"][0]["prix"] == prix[1]
    bar.post(f"/api/soiree/commandes/{n}", json={"etat": "servie"})
    assert tirer(c, jeton, k) != prix                                                     # verre suivant, prix suivant


def test_la_tablette_tire_pour_chaque_ami(bar):
    t, jeton = invite(), bar.soiree["tablette"]
    k = carte(t, jeton, "moment")["cocktails"][0]
    un, deux = tirer(t, jeton, k, "ami000001"), tirer(t, jeton, k, "ami000002")
    assert tirer(t, jeton, k, "ami000001") == un != deux
    for mauvais in (None, "", "court", 12, "a" * 40, "avec espace"):
        assert t.post(f"/invites/{jeton}/prix", json={"recette": k["id"], "envie": k["envie"], "tirage": mauvais}).status_code == 409
    assert commander(t, jeton, k, tirage="ami000002", rang=2).status_code == 201           # le coupon détaché
    assert bar.get("/api/soiree").json()["commandes"][0]["prix"] == "Envoyer 1 carte postale au bar"


def test_un_prix_ne_se_repete_pas_avant_que_la_liste_soit_finie(bar):
    t, jeton = invite(), bar.soiree["tablette"]
    k = carte(t, jeton, "moment")["cocktails"][0]
    vus = [p for n in range(15) for p in tirer(t, jeton, k, f"ami{n:06d}")[:2]]
    assert len(set(vus)) == 30 and set(vus[1::2]) <= set(soiree.regles()["anecdotes"])


def test_la_caisse_a_une_fin(bar, monkeypatch):
    monkeypatch.setattr(soiree, "TIRAGES_MAX", 4)
    t, jeton = invite(), bar.soiree["tablette"]
    k = carte(t, jeton, "moment")["cocktails"][0]
    codes = [t.post(f"/invites/{jeton}/prix", json={"recette": k["id"], "envie": k["envie"], "tirage": f"ami{n:06d}"}).status_code for n in range(3)]
    assert codes == [200, 200, 409]


def test_oles_oles_reserves_aux_hotes(bar):
    c, jeton = invite(), bar.soiree["tablette"]
    oles = set(soiree.regles()["prix"]["oleole"])
    assert len(oles) >= 12
    for envie in ENVIES:
        for k in carte(c, jeton, envie)["cocktails"]:
            r = c.post(f"/invites/{jeton}/prix", json={"recette": k["id"], "envie": k["envie"], "tirage": TIRAGE}).json()
            assert r["ecrire"] is (k["envie"] != "hotes")                                  # aux hôtes : que des actes
            for textes in (r["prix"][:2], *r["leurres"]):                                 # ni le prix, ni ce qui défile
                assert (set(textes) <= oles) is (k["envie"] == "hotes"), k
                assert k["envie"] == "hotes" or not set(textes) & oles
            if k["envie"] == "hotes":
                assert "droit de dire non" in k["supplement"]


def test_prix_modifiables(bar):
    assert bar.post("/api/prix", json={"famille": "gage", "texte": "  Faire\nle phare  "}).status_code == 200
    gage = next(f for f in bar.get("/api/prix").json() if f["id"] == "gage")
    neuf = next(p for p in gage["prix"] if p["texte"] == "Faire le phare")
    for mauvais in ({"famille": "gage", "texte": "Faire le phare"}, {"famille": "gage", "texte": " "}, {"famille": "x", "texte": "a"},
                    {"famille": "gage", "texte": "a" * 91}):
        assert bar.post("/api/prix", json=mauvais).status_code == 409
    bar.delete(f"/api/prix/{neuf['id']}")
    assert "Faire le phare" not in bar.get("/api/prix").text


def test_une_liste_vide_ne_bloque_pas_la_carte(bar):
    main.B().ecrire("DELETE FROM prix")
    t, jeton = invite(), bar.soiree["tablette"]
    k = carte(t, jeton, "hotes")["cocktails"][0]
    assert tirer(t, jeton, k)[:2] == ["1 merci, dit avec le cœur"] * 2


# ---------------------------------------------------------------- commandes

def commander(c, jeton, k, **plus):
    return c.post(f"/invites/{jeton}/commandes", json={"recette": k["id"], "envie": k["envie"], "rang": 0, "tirage": TIRAGE, "prenom": "Zoé", **plus})


def test_commande_du_telephone_au_bar(bar):
    c, jeton = invite(), bar.soiree["jeton"]
    c.get(f"/invites/{jeton}/etat")
    k = carte(c, jeton, "moment")["cocktails"][0]
    prix = tirer(c, jeton, k)
    numero = commander(c, jeton, k, rang=1, anecdote="Une belle gaffe.", prenom="  <b>Zoé</b> " + "x" * 50).json()["id"]
    s = bar.get("/api/soiree").json()
    assert s["attente"] == 1
    recue = s["commandes"][0]
    assert recue["titre"] == k["nom"] and recue["prix"] == prix[1] and recue["envie_nom"] == "Passer un bon moment"
    assert recue["prenom"].startswith("<b>Zoé</b>") and len(recue["prenom"]) <= 30          # du texte, jamais du HTML : l'écran l'échappe
    # une seule à la fois par téléphone ; la tablette du bar, elle, en envoie autant que d'amis
    assert commander(c, jeton, k).status_code == 409
    t = invite()
    assert [commander(t, bar.soiree["tablette"], k).status_code for _ in range(3)] == [201] * 3
    # le téléphone suit la sienne, et seulement la sienne
    assert c.get(f"/invites/{jeton}/commandes/{numero}").json()["etat"] == "attente"
    assert invite().get(f"/invites/{jeton}/commandes/{numero}").status_code == 404
    assert c.get(f"/invites/{jeton}/commandes/{numero + 1}").status_code == 404
    assert bar.post(f"/api/soiree/commandes/{numero}", json={"etat": "preparation"}).json()["attente"] == 3
    assert c.get(f"/invites/{jeton}/etat").json()["commande"]["etat"] == "preparation"
    bar.post(f"/api/soiree/commandes/{numero}", json={"etat": "servie"})
    assert c.get(f"/invites/{jeton}/commandes/{numero}").json()["etat"] == "servie"
    assert commander(c, jeton, k).status_code == 201


def test_commandes_illisibles(bar):
    c, jeton = invite(), bar.soiree["jeton"]
    k = carte(c, jeton, "hotes")["cocktails"][0]
    assert commander(c, jeton, k).status_code == 400                              # pas de cookie : pas de commande anonyme
    c.get(f"/invites/{jeton}/etat")
    for corps in ({"recette": "1"}, {"recette": True}, {"envie": "x"}, {"recette": 999999}, {"rang": "0"}):
        assert commander(c, jeton, k, **corps).status_code in (400, 409)
    assert bar.get("/api/soiree").json()["commandes"] == []
    prix = tirer(c, jeton, k)
    assert commander(c, jeton, k, rang=99).status_code == 201                      # rang fantaisiste : le prix affiché
    assert bar.get("/api/soiree").json()["commandes"][0]["prix"] == prix[0]


def test_le_bar_ne_se_noie_pas(bar):
    t = invite()
    k = carte(t, bar.soiree["tablette"], "moment")["cocktails"][0]
    codes = [commander(t, bar.soiree["tablette"], k).status_code for _ in range(soiree.EN_COURS_MAX + 2)]
    assert codes == [201] * soiree.EN_COURS_MAX + [409, 409]


def test_pause_apres_trois_verres(bar):
    c, jeton = invite(), bar.soiree["jeton"]
    c.get(f"/invites/{jeton}/etat")
    k = carte(c, jeton, "moment")["cocktails"][0]
    for _ in range(3):
        n = commander(c, jeton, k).json()["id"]
        bar.post(f"/api/soiree/commandes/{n}", json={"etat": "servie"})
    d = carte(c, jeton, "fort")
    assert d["pause"] is True and "sobre" in [x["envie"] for x in d["cocktails"] if x["ailleurs"]]
    assert carte(invite(), bar.soiree["tablette"], "fort")["pause"] is False


def test_la_soiree_se_ferme_seule_et_s_efface(bar):
    s = main.S()
    depart = s.maintenant()
    k = next(iter(main._cartes_invites().values()))
    s.commander(s.ouverte(), True, "", k, "hasard", 0, "Zoé", TIRAGE)
    s.maintenant = lambda: depart + soiree.DUREE_S + 1
    assert bar.get("/api/soiree").json()["ouverte"] is False
    assert invite().get(f"/invites/{bar.soiree['jeton']}/etat").status_code == 404
    s.maintenant = lambda: depart + soiree.GARDE_S + 60
    s.purger()
    assert main.B().un("SELECT COUNT(*) n FROM commande")["n"] == 0
    s.maintenant = lambda: depart + soiree.DUREE_S + soiree.GARDE_S + 60
    s.purger()
    assert main.B().un("SELECT COUNT(*) n FROM tirage")["n"] == 0


def test_ouvrir_deux_fois_garde_le_meme_lien(bar):
    assert bar.post("/api/soiree", json={"ouverte": True}).json()["jeton"] == bar.soiree["jeton"]
    assert len([l for l in bar.get("/api/journal").json()["lignes"] if "Soirée ouverte" in l["phrase"]]) == 1
    assert bar.soiree["jeton"] not in bar.get("/api/journal").text


def test_reglages_du_ticket(bar):
    assert bar.put("/api/reglages", json={"adresse_invites": "http://bar.exemple:8092/"}).status_code == 200
    assert bar.get("/api/soiree").json()["adresse"] == "http://bar.exemple:8092"
    for mauvaise in ("javascript:alert(1)", "http://bar.exemple/chemin", "bar.exemple", "http://a@b"):
        assert bar.put("/api/reglages", json={"adresse_invites": mauvaise}).status_code == 400
    bar.put("/api/reglages", json={"adresse_invites": "", "nom_bar": "  Le   Phare "})
    assert invite().get(f"/invites/{bar.soiree['jeton']}/etat").json()["nom_bar"] == "Le Phare"


# ---------------------------------------------------------------- aperçu (onglet Invités)

def test_apercu_reserve_au_bar_et_sans_effet(bar):
    """L'aperçu marche soirée fermée, avec la session seulement, et ne laisse aucune trace."""
    assert invite().get("/invites/apercu/etat").status_code == 404
    bar.post("/api/soiree", json={"ouverte": False})
    assert invite().get("/invites/apercu/etat").status_code == 404
    r = bar.get("/invites/apercu/etat")
    assert r.json()["apercu"] is True and "set-cookie" not in r.headers
    d = carte(bar, "apercu", "hotes")
    assert len(d["cocktails"]) == 8 and len(tirer(bar, "apercu", d["cocktails"][0])) == 3
    assert carte(bar, "apercu", "hotes") == d
    assert commander(bar, "apercu", d["cocktails"][0]).json() == {"id": 0}
    for table in ("commande", "tirage"):
        assert main.B().un(f"SELECT COUNT(*) n FROM {table}")["n"] == 0


# ---------------------------------------------------------------- logo du bar

def _png(taille=(400, 300), boite=(100, 50, 300, 250), format="PNG"):
    from io import BytesIO
    from PIL import Image
    im = Image.new("RGBA", taille, (0, 0, 0, 0))
    if boite:
        im.paste((200, 40, 40, 255), boite)
    t = BytesIO()
    (im if format == "PNG" else im.convert("RGB")).save(t, format)
    return t.getvalue()


def test_logo_du_bar(bar):
    from io import BytesIO
    from PIL import Image
    c, jeton = invite(), bar.soiree["jeton"]
    assert c.get(f"/invites/{jeton}/etat").json()["logo"] is None and c.get(f"/invites/{jeton}/logo").status_code == 404
    version = bar.post("/api/logo", content=_png()).json()["logo"]
    assert c.get(f"/invites/{jeton}/etat").json()["logo"] == version
    r = c.get(f"/invites/{jeton}/logo")
    im = Image.open(BytesIO(r.content))
    assert r.headers["content-type"] == "image/png" and im.size == (200, 200)          # marges transparentes coupées
    assert c.get("/invites/faux/logo").status_code == 404
    bar.delete("/api/logo")
    assert c.get(f"/invites/{jeton}/logo").status_code == 404


def test_logo_refuse_ce_qui_n_est_pas_une_image(bar):
    bar.post("/api/logo", content=_png())
    avant = bar.get("/api/logo").content
    for mauvais in (b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>", b"GIF89a", _png()[:200], _png(boite=None)):
        assert bar.post("/api/logo", content=mauvais).status_code == 400
    assert bar.post("/api/logo", content=b"").status_code == 400
    assert bar.post("/api/logo", content=b"x" * (main.LOGO_MAX + 1)).status_code == 413
    assert bar.get("/api/logo").content == avant                                         # l'ancien logo reste en place
    assert bar.post("/api/logo", content=_png(format="JPEG")).status_code == 200


# ------------------------------------------------------------------ 0.33.0 : la carte gardée en mémoire

def test_la_carte_n_est_calculee_qu_une_fois_et_suit_chaque_changement(client, monkeypatch):
    remplir()
    s = client.post("/api/soiree", json={"ouverte": True}).json()
    u = f"/invites/{s['tablette']}"
    comptes = []
    vrai = main._calculer_cartes_invites
    monkeypatch.setattr(main, "_calculer_cartes_invites", lambda: (comptes.append(1), vrai())[1])
    base = main.B()
    base.ecrire("UPDATE recette SET note = note")                                # repart d'une carte à calculer

    def noms():
        client.get(f"{u}/etat")
        return {c["titre"] for c in main._cartes_invites().values()}
    avant = noms()
    k = client.get(f"{u}/cocktails?envie=moment").json()["cocktails"][0]
    assert client.post(f"{u}/prix", json={"recette": k["id"], "envie": k["envie"], "tirage": "abcdefgh12"}).status_code == 200
    assert client.post(f"{u}/commandes", json={"recette": k["id"], "envie": k["envie"], "tirage": "abcdefgh12"}).status_code == 201
    assert len(comptes) == 1 and "Escale au Mexique" in avant                    # accueil, liste, prix, commande : un seul calcul

    client.post("/api/bar", json={"ingredient": "tequila", "present": False})
    assert "Escale au Mexique" not in noms()
    client.post("/api/bar", json={"ingredient": "tequila", "present": True})
    assert noms() == avant
    rid = base.un("SELECT id FROM recette WHERE titre = 'Cap Cuba'")["id"]
    client.post(f"/api/recettes/{rid}/favori", json={"favori": True})
    assert main._cartes_invites()[rid]["favori"] is True
    base.ecrire("UPDATE recette SET illustration = 'abc-1' WHERE id = ?", rid)
    assert main._cartes_invites()[rid]["image"] == "abc-1"
    base.ecrire("DELETE FROM lieu_recette WHERE recette_id = ?", rid)
    assert main._cartes_invites()[rid]["destination"] is None
    client.post(f"/api/recettes/{rid}/ignorer")
    assert "Cap Cuba" not in noms()
    livre = base.un("SELECT id FROM livre WHERE titre = 'Carte du port'")["id"]
    base.ecrire("DELETE FROM livre WHERE id = ?", livre)                         # recettes effacées en cascade
    assert not noms() & avant


def test_une_ecriture_annulee_ne_laisse_rien_en_memoire(client):
    remplir()
    base = main.B()
    avant = set(main._cartes_invites())
    with pytest.raises(RuntimeError):
        with base.transaction() as cnx:
            cnx.execute("DELETE FROM bar")
            assert not main._cartes_invites()
            raise RuntimeError
    assert set(main._cartes_invites()) == avant
    base.ecrire("DELETE FROM bar WHERE ingredient = 'tequila'")
    assert set(main._cartes_invites()) < avant


def test_un_fichier_a_empreinte_est_garde_par_le_telephone(client, tmp_path):
    from dataclasses import replace
    (tmp_path / "statique" / "assets").mkdir(parents=True)
    (tmp_path / "statique" / "assets" / "invites-abc.js").write_text("1")
    (tmp_path / "statique" / "icone.svg").write_text("<svg/>")
    main.ETAT["cfg"] = replace(main.ETAT["cfg"], static=tmp_path / "statique")
    assert "immutable" in client.get("/assets/invites-abc.js").headers["cache-control"]
    assert "immutable" not in client.get("/icone.svg").headers.get("cache-control", "")
