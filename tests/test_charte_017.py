"""Charte commune 0.17 (Comptoir 0.11.0) : secrets, même origine, dossier de données, nouveautés, Journal commun
(reprise de l'ancien historique, « Annuler » seulement si inchangé), export des livres. Livres inventés (tools/fabrique.py)."""
from __future__ import annotations

from pathlib import Path

import pytest

from app import main
from tests.conftest import MDP, fabriquer_client
from tools.fabrique import livre_scriptorium

RACINE = Path(__file__).resolve().parent.parent
CLE_MISTRAL = "cle-de-test-ultra-secrete-0123456789"


def connecter(c):
    assert c.post("/api/connexion", json={"mot_de_passe": MDP}).status_code == 200


def lignes(c, fragment=""):
    return [j for j in c.get("/api/journal").json()["lignes"] if fragment in j["phrase"]]


# ---------------------------------------------------------------- secrets (format.md § 3.9)

def test_aucune_valeur_secrete_dans_une_reponse_get(tmp_path, faux):
    """La clé Mistral et le mot de passe n'apparaissent dans AUCUNE réponse GET ; Reglages est déclaré avec ses secrets (aucun ici)."""
    assert main.REGLAGES_SECRETS == ()
    with fabriquer_client(tmp_path, faux, mistral_cle=CLE_MISTRAL) as c:
        connecter(c)
        c.post("/api/livres/import", content=livre_scriptorium())
        c.post("/api/maison/services/mistral/verifier")
        chemins = ["/health", "/api/session", "/api/etat", "/api/reglages", "/api/maison/services", "/api/maison/a-traiter",
                   "/api/journal", "/api/livres", "/api/corbeille", "/api/recettes", "/api/a-traiter", "/api/changelog", "/api/equivalences"]
        for chemin in chemins:
            texte = c.get(chemin).text
            assert CLE_MISTRAL not in texte and MDP not in texte and "wikidata.test" not in texte, chemin
        for chemin in ("/externe/sauvegarde",):                # le jeton commun est absent : refusé, rien n'est lu
            assert CLE_MISTRAL not in c.get(chemin).text


# ---------------------------------------------------------------- même origine

@pytest.mark.parametrize("methode,chemin", [("post", "/api/frais"), ("put", "/api/reglages"), ("post", "/api/equivalences"),
                                             ("post", "/api/restaurer"), ("post", "/api/maison/services/wikidata/verifier"),
                                             ("delete", "/api/livres/1"), ("post", "/api/deconnexion")])
def test_ecriture_depuis_un_autre_site_refusee(client, methode, chemin):
    r = getattr(client, methode)(chemin, headers={"Sec-Fetch-Site": "cross-site", "Origin": "https://autre.example"})
    assert r.status_code == 403
    r = getattr(client, methode)(chemin, headers={"Origin": "https://autre.example", "Host": "comptoir.test"})
    assert r.status_code == 403


def test_verifier_une_fiche_meme_origine_permis(client):
    r = client.post("/api/maison/services/wikidata/verifier", headers={"Sec-Fetch-Site": "same-origin"})
    assert r.status_code == 200 and r.json()["id"] == "wikidata"


# ---------------------------------------------------------------- dossier de données refusé

def test_dossier_de_donnees_qui_refuse_l_ecriture(client, monkeypatch):
    assert client.get("/api/etat").json() == {"donnees_ecriture": True}
    assert client.get("/api/maison/a-traiter").json()["total"] == 0
    monkeypatch.setattr(main, "_essai_ecriture", lambda dossier: "ecriture")
    with pytest.raises(OSError):
        main.verifier_donnees()
    assert client.get("/api/etat").json() == {"donnees_ecriture": False}
    a = client.get("/api/maison/a-traiter").json()
    assert a["total"] == 1 and [t["id"] for t in a["tuiles"] if t["nombre"]] == ["donnees"]
    assert any(t["type"] == "donnees" for t in client.get("/api/a-traiter").json()["tuiles"])
    monkeypatch.setattr(main, "_essai_ecriture", lambda dossier: "ok")                # le dossier revient : la tuile disparaît
    assert main.verifier_donnees() is True
    assert client.get("/api/maison/a-traiter").json()["total"] == 0


def test_fichier_d_essai_qui_ne_s_efface_pas_n_est_pas_un_refus(client, monkeypatch):
    monkeypatch.setattr(main, "_essai_ecriture", lambda dossier: "effacement")
    assert main.verifier_donnees() is True


def test_essai_ecriture_reel(tmp_path):
    assert main._essai_ecriture(tmp_path) == "ok" and not list(tmp_path.iterdir())
    assert main._essai_ecriture(tmp_path / "absent") == "ecriture"


# ---------------------------------------------------------------- nouveautés

def test_changelog_lu_et_copie_dans_l_image(client):
    r = client.get("/api/changelog").json()
    assert r["version"] == main.__version__ == "0.11.2" and r["versions"][0]["version"] == "0.11.2"
    assert "Jamais essayé sur la vraie installation" in r["versions"][0]["texte"]
    assert "COPY CHANGELOG.md ./CHANGELOG.md" in (RACINE / "Dockerfile").read_text()


def test_versions_alignees():
    import json
    assert json.loads((RACINE / "frontend" / "package.json").read_text())["version"] == main.__version__
    assert json.loads((RACINE / "frontend" / "package-lock.json").read_text())["version"] == main.__version__


# ---------------------------------------------------------------- export, suppression au Journal

def test_exporter_un_livre_et_le_noter(client):
    livre = livre_scriptorium()
    i = client.post("/api/livres/import", content=livre).json()["id"]
    r = client.get(f"/api/livres/{i}/fichier")
    assert r.status_code == 200 and r.content == livre and r.headers["content-type"] == "application/epub+zip"
    assert lignes(client, "exporté")
    assert client.get("/api/livres/999/fichier").status_code == 404


def test_suppression_annulable_seulement_si_inchangee(client):
    i = client.post("/api/livres/import", content=livre_scriptorium()).json()["id"]
    assert client.delete(f"/api/livres/{i}").status_code == 200
    ligne = lignes(client, "mis à la corbeille")[0]
    assert ligne["annulable"]
    client.post(f"/api/livres/{i}/restaurer")                               # restauré à la main entre-temps : l'état d'après a changé
    r = client.post(f"/api/journal/{ligne['id']}/annuler")
    assert r.status_code == 409 and r.json()["detail"]
    assert [l["id"] for l in client.get("/api/livres").json()] == [i]       # rien n'a bougé


def test_equivalence_ajout_retrait_et_annulation(client):
    arbre = client.get("/api/ingredients").json()
    a, b = [x["id"] for x in arbre if x["niveau"] != "categorie"][:2]
    assert client.post("/api/equivalences", json={"a": a, "b": b}).status_code == 200
    ajout = lignes(client, "Équivalence ajoutée")[0]
    assert client.post(f"/api/journal/{ajout['id']}/annuler").status_code == 200       # inchangée : retirée
    assert client.get("/api/equivalences").json() == []
    client.post("/api/equivalences", json={"a": a, "b": b})
    ajout = lignes(client, "Équivalence ajoutée")[0]
    client.delete(f"/api/equivalences/{a}/{b}")
    assert lignes(client, "Équivalence retirée")
    assert client.post(f"/api/journal/{ajout['id']}/annuler").status_code == 409        # elle n'est plus là : refusé


def test_effacement_pour_de_bon_au_journal(client):
    i = client.post("/api/livres/import", content=livre_scriptorium()).json()["id"]
    client.delete(f"/api/livres/{i}")
    assert client.delete(f"/api/corbeille/{i}").status_code == 200
    assert lignes(client, "effacé pour de bon")


# ---------------------------------------------------------------- reprise de l'ancien journal

def ancien_journal(base, n):
    for k in range(1, n + 1):
        base.ecrire("INSERT INTO journal (le, action, cible, detail, annule) VALUES (?,?,?,?,0)",
                    f"2026-11-{10 + k:02d}T10:00:00+00:00", "import", f"Livre inventé {k}", "3 recettes")


def test_reprise_de_l_ancien_historique_sans_perte_ni_doublon(client):
    base, j = main.ETAT["base"], main.ETAT["journal"]
    ancien_journal(base, 3)
    assert main._reprendre_ancien_historique(base, j) == 3
    assert len(lignes(client, "Livre « Livre inventé")) == 3
    assert main._reprendre_ancien_historique(base, j) == 0                  # rien en double à la relance
    ancien_journal(base, 1)                                                  # une ligne de plus (même id suivant) : seule elle est reprise
    base.ecrire("UPDATE journal SET cible = 'Livre inventé 9' WHERE id = (SELECT MAX(id) FROM journal)")
    assert main._reprendre_ancien_historique(base, j) == 1
    assert len(lignes(client, "Livre « Livre inventé")) == 4
    # Journal restauré d'une sauvegarde plus ancienne : les lignes déjà reprises ne sont pas redites, les nouvelles le sont
    base.ecrire("DELETE FROM journal")
    ancien_journal(base, 2)
    assert main._reprendre_ancien_historique(base, j) in (0, 1, 2)
    avant = len(lignes(client, "Livre « Livre inventé"))
    assert main._reprendre_ancien_historique(base, j) == 0
    assert len(lignes(client, "Livre « Livre inventé")) == avant


def test_reprise_phrases_en_francais_et_texte_gardé(client):
    base, j = main.ETAT["base"], main.ETAT["journal"]
    base.ecrire("INSERT INTO journal (le, action, cible, detail, annule) VALUES (?,?,?,?,1)",
                "2026-11-12T08:00:00+00:00", "correction", "Mexican Mule", "à la main")
    main._reprendre_ancien_historique(base, j)
    ligne = lignes(client, "Recette « Mexican Mule » corrigée")[0]
    assert ligne["phrase"].endswith(".") and "à la main" in ligne["phrase"]
    assert "déjà annulé" in ligne["detail"] and not ligne["annulable"]


# ---------------------------------------------------------------- relecture d'Ultron (0.11.0)

def questions(c, type_=None):
    q = c.get("/api/a-traiter").json()["elements"]
    return [e for e in q if type_ is None or e["type"] == type_]


def un_livre(c):
    assert c.post("/api/livres/import", content=livre_scriptorium()).status_code == 200
    return {r["titre"]: r for r in c.get("/api/recettes").json()["recettes"]}


def test_t1_equivalence_ajout_retrait_ajout_annuler_la_premiere(client):
    a, b = [x["id"] for x in client.get("/api/ingredients").json() if x["niveau"] != "categorie"][:2]
    client.post("/api/equivalences", json={"a": a, "b": b})
    premiere = lignes(client, "Équivalence ajoutée")[0]
    client.delete(f"/api/equivalences/{a}/{b}")
    client.post("/api/equivalences", json={"a": a, "b": b})
    deuxieme = lignes(client, "Équivalence ajoutée")[0]
    assert deuxieme["id"] != premiere["id"]
    r = client.post(f"/api/journal/{premiere['id']}/annuler")
    assert r.status_code == 409 and client.get("/api/equivalences").json()          # c'est une autre équivalence : intacte
    assert client.post(f"/api/journal/{deuxieme['id']}/annuler").status_code == 200
    assert client.get("/api/equivalences").json() == []
    # retrait annulé : l'équivalence revient avec son identité d'origine, donc l'ajout d'origine redevient annulable
    client.post("/api/equivalences", json={"a": a, "b": b})
    ajout = lignes(client, "Équivalence ajoutée")[0]
    client.delete(f"/api/equivalences/{a}/{b}")
    retrait = lignes(client, "Équivalence retirée")[0]
    assert client.post(f"/api/journal/{retrait['id']}/annuler").status_code == 200
    assert client.get("/api/equivalences").json()
    assert client.post(f"/api/journal/{ajout['id']}/annuler").status_code == 200


def test_t2_annuler_une_correction_rouvre_les_questions(client, faux):
    t = un_livre(client)
    rid = t["Brouillon du barman"]["id"]
    avant = {q["id"] for q in questions(client)}
    assert any(q["type"] == "recette" for q in questions(client))
    client.put(f"/api/recettes/{rid}", json={"titre": "Mexican Mule", "lignes": ["2 cl de gin", "1 cl de nectar bizarre"], "etapes": []})
    assert not [q for q in questions(client, "recette") if q["recette_id"] == rid]
    assert any("nectar" in q["donnees"]["nom"] for q in questions(client, "ingredient"))
    assert any(l["sorte"] == "evoque" for l in client.get(f"/api/recettes/{rid}").json()["lieux"])       # Mexique, par le nouveau titre
    ligne = lignes(client, "corrigée")[0]
    assert client.post(f"/api/journal/{ligne['id']}/annuler").status_code == 200
    apres = client.get(f"/api/recettes/{rid}").json()
    assert apres["titre"] == "Brouillon du barman" and apres["lieux"] == []                   # lieux recalculés avec l'ancien titre
    assert any(q["type"] == "recette" and q["recette_id"] == rid for q in questions(client))   # la question du découpage est rouverte
    assert not any("nectar" in q["donnees"].get("nom", "") for q in questions(client, "ingredient"))
    anciennes = [q for q in questions(client, "ingredient") if "quelque chose" in q["donnees"]["nom"]]
    assert len(anciennes) == 1                                                                 # recréée, jamais en double
    assert {q["id"] for q in questions(client)} >= {i for i in avant if i in {q["id"] for q in questions(client)}}


def test_t2_annuler_recree_la_question_d_un_ingredient_ferme(client):
    t = un_livre(client)
    rid = t["Brouillon du barman"]["id"]
    q = next(x for x in questions(client, "ingredient") if "quelque chose" in x["donnees"]["nom"])
    client.post(f"/api/a-traiter/{q['id']}", json={"action": "ignorer"})                       # fermée avant la correction
    client.put(f"/api/recettes/{rid}", json={"titre": "Brouillon du barman", "lignes": ["2 cl de gin"], "etapes": []})
    client.post(f"/api/journal/{lignes(client, 'corrigée')[0]['id']}/annuler")
    assert len([x for x in questions(client, "ingredient") if "quelque chose" in x["donnees"]["nom"]]) == 1


def test_t3_ecarter_une_recette_garde_la_question_partagee(client):
    t = un_livre(client)
    a, b = t["Brouillon du barman"]["id"], t["Fleur des prés"]["id"]
    for rid, titre in ((a, "Brouillon du barman"), (b, "Fleur des prés")):
        client.put(f"/api/recettes/{rid}", json={"titre": titre, "lignes": ["2 cl de gin", "1 cl de nectar bizarre"], "etapes": []})
    partagee = [q for q in questions(client, "ingredient") if "nectar" in q["donnees"]["nom"]]
    assert len(partagee) == 1
    assert client.post(f"/api/recettes/{a}/ignorer").status_code == 200
    restante = [q for q in questions(client, "ingredient") if "nectar" in q["donnees"]["nom"]]
    assert len(restante) == 1 and restante[0]["recette_id"] == b                                 # rattachée à une autre recette
    assert client.post(f"/api/recettes/{b}/ignorer").status_code == 200
    assert not [q for q in questions(client, "ingredient") if "nectar" in q["donnees"]["nom"]]  # plus personne ne l'emploie
    # « Annuler » dans l'ordre inverse : tout revient, au même endroit
    for _ in range(2):
        encore = [x for x in lignes(client, "écartée") if x["annulable"] and not x["annulee"]]
        assert client.post(f"/api/journal/{encore[0]['id']}/annuler").status_code == 200
    retour = [q for q in questions(client, "ingredient") if "nectar" in q["donnees"]["nom"]]
    assert len(retour) == 1 and retour[0]["id"] == partagee[0]["id"] and retour[0]["recette_id"] == a


def test_t3_ecarter_ferme_les_questions_de_la_recette_et_les_rouvre(client):
    t = un_livre(client)
    rid = t["Brouillon du barman"]["id"]
    assert any(q["type"] == "recette" and q["recette_id"] == rid for q in questions(client))
    client.post(f"/api/recettes/{rid}/ignorer")
    assert not [q for q in questions(client) if q["recette_id"] == rid]
    client.post(f"/api/journal/{lignes(client, 'écartée')[0]['id']}/annuler")
    assert any(q["type"] == "recette" and q["recette_id"] == rid for q in questions(client))


def test_t4_reimporter_en_une_transaction(client):
    t = un_livre(client)
    livre = client.get("/api/livres").json()[0]["id"]
    rid = t["Daïquiri de la maison"]["id"]
    client.put(f"/api/recettes/{rid}", json={"titre": "Daïquiri corrigé", "lignes": ["6 cl de rhum blanc"], "etapes": ["Secouer."]})
    perte = client.get(f"/api/livres/{livre}/perte").json()
    assert perte["corrections"] == 1
    r = client.post(f"/api/livres/{livre}/reimporter?nom=cocktails.epub", content=livre_scriptorium())
    assert r.status_code == 200 and r.json()["recettes"] == 6
    assert "Daïquiri corrigé" not in {x["titre"] for x in client.get("/api/recettes").json()["recettes"]}   # lecture neuve
    assert [l["id"] for l in client.get("/api/livres").json()] != [livre] and len(client.get("/api/livres").json()) == 1
    assert lignes(client, "relu à neuf") and "1 correction perdue" in lignes(client, "relu à neuf")[0]["phrase"]
    assert len(list((main.ETAT["cfg"].data / "livres").glob("*.epub"))) == 1


def test_t4_relecture_ratee_ne_perd_rien(client):
    t = un_livre(client)
    livre = client.get("/api/livres").json()[0]["id"]
    rid = t["Daïquiri de la maison"]["id"]
    client.put(f"/api/recettes/{rid}", json={"titre": "Daïquiri corrigé", "lignes": ["6 cl de rhum blanc"], "etapes": ["Secouer."]})
    r = client.post(f"/api/livres/{livre}/reimporter", content=b"ce n'est pas un EPUB")
    assert r.status_code == 422
    noms = {x["titre"] for x in client.get("/api/recettes").json()["recettes"]}
    assert "Daïquiri corrigé" in noms and [l["id"] for l in client.get("/api/livres").json()] == [livre]
    assert len(list((main.ETAT["cfg"].data / "livres").glob("*.epub"))) == 1
    assert client.post("/api/livres/999/reimporter", content=livre_scriptorium()).status_code == 404
    from tools.fabrique import livre_deux_colonnes
    assert client.post("/api/livres/import", content=livre_deux_colonnes()).status_code == 200
    assert client.post(f"/api/livres/{livre}/reimporter", content=livre_deux_colonnes()).status_code == 409   # un autre livre déjà là


def test_t5_phrases_reprises(client):
    base, j = main.ETAT["base"], main.ETAT["journal"]
    a, b = [x["id"] for x in client.get("/api/ingredients").json() if x["niveau"] != "categorie"][:2]
    noms = {x["id"]: x["nom"] for x in client.get("/api/ingredients").json()}
    anciennes = [("equivalence", f"{a} = {b}", ""), ("effacement", "Un livre", "corbeille vidée après 30 jours"),
                 ("reglage", "Recherche d'origine dans Wikidata", "repris de la stack (COMPTOIR_RECHERCHE_WEB) au premier démarrage : non"),
                 ("reglage", "Recherche d'origine dans Wikidata", "oui → non"),
                 ("restauration_reglages", "sauvegarde du 2026-11-14", "1 réglage"), ("rattachement", "pissenlit", "→ Liqueurs › Liqueur de pissenlit (1 ligne(s))"),
                 ("annulation", "Mexican Mule", "correction"), ("effacement", "Un autre", "effacé à la main depuis la corbeille")]
    for action, cible, detail in anciennes:
        base.ecrire("INSERT INTO journal (le, action, cible, detail, annule) VALUES (?,?,?,?,0)", "2026-11-15T09:00:00+00:00", action, cible, detail)
    assert main._reprendre_ancien_historique(base, j) == len(anciennes)
    toutes = {x["id"]: x for x in client.get("/api/journal?page=1").json()["lignes"]}
    textes = [x["phrase"] for x in toutes.values()]
    assert f"Équivalence ajoutée : {noms[a]} = {noms[b]}." in textes                            # des noms, pas des identifiants
    assert not any(ISO_RE.search(t) or a in t.split() for t in textes)
    purge = next(x for x in toutes.values() if "effacé pour de bon" in x["phrase"] and "Un livre" in x["phrase"])
    assert purge["origine"] == "automatique"
    main_ = next(x for x in toutes.values() if "Un autre" in x["phrase"])
    assert main_["origine"] == "ecran"
    repris = next(x for x in toutes.values() if "repris de la stack" in x["phrase"])
    assert repris["origine"] == "automatique" and "COMPTOIR_" not in repris["phrase"] and "COMPTOIR_RECHERCHE_WEB" in repris["detail"]
    assert any(t.startswith("Réglages restaurés depuis la sauvegarde du 14 nov. 2026") for t in textes)
    assert any("rattaché à Liqueurs › Liqueur de pissenlit" in t for t in textes)


ISO_RE = __import__("re").compile(r"\d{4}-\d{2}-\d{2}")


def test_t6_reprise_ligne_par_ligne_et_tache_suivie(client):
    base, j = main.ETAT["base"], main.ETAT["journal"]
    base.ecrire("INSERT INTO journal (le, action, cible, detail, annule) VALUES (?,?,?,?,0)", "pas une date", "import", "Livre A", "1 recettes")
    base.ecrire("INSERT INTO journal (le, action, cible, detail, annule) VALUES (?,?,?,?,0)", "2026-11-15T09:00:00+00:00", "import", "Livre B", "1 recettes")
    assert main._reprendre_ancien_historique(base, j) == 2                                       # la date illisible n'arrête rien
    a = lignes(client, "Livre « Livre A »")[0]
    assert "pas une date" in a["detail"] and a["le"]
    taches = {t["nom"]: t for t in client.get("/health").json()["taches"]}
    assert taches[main.TACHE_REPRISE]["etat"] == "ok"


def test_t6_reprise_impossible_visible_dans_health(client, monkeypatch):
    base, j = main.ETAT["base"], main.ETAT["journal"]
    base.ecrire("INSERT INTO journal (le, action, cible, detail, annule) VALUES (?,?,?,?,0)", "2026-11-15T09:00:00+00:00", "import", "Livre C", "")
    monkeypatch.setattr(j, "migrer", lambda *a, **k: (_ for _ in ()).throw(ValueError("base du journal fermée")))
    assert main._reprendre_ancien_historique(base, j) == 0
    taches = {t["nom"]: t for t in client.get("/health").json()["taches"]}
    assert taches[main.TACHE_REPRISE]["etat"] == "erreur"


def test_t10_export_reste_sous_livres(client):
    i = client.post("/api/livres/import", content=livre_scriptorium()).json()["id"]
    data = main.ETAT["cfg"].data
    (data / "dehors.epub").write_bytes(b"secret")
    main.ETAT["base"].ecrire("UPDATE livre SET fichier = '../dehors.epub' WHERE id = ?", i)
    assert client.get(f"/api/livres/{i}/fichier").status_code == 404                              # le nom seul compte, jamais le chemin


def test_t12_annuler_un_rattachement_retire_l_ingredient_cree(client):
    t = un_livre(client)
    q = next(e for e in questions(client, "ingredient") if "pissenlit" in e["donnees"]["nom"])
    fleur = t["Fleur des prés"]["id"]
    avant = [l["facultatif"] for l in client.get(f"/api/recettes/{fleur}").json()["lignes"]]
    client.post(f"/api/a-traiter/{q['id']}", json={"action": "creer", "parent": "liqueurs", "nom": "Liqueur de pissenlit"})
    assert any(x["id"].startswith("x-liqueur") for x in client.get("/api/ingredients").json())
    ligne = lignes(client, "rattaché à")[0]
    assert client.post(f"/api/journal/{ligne['id']}/annuler").status_code == 200
    assert not any(x["id"].startswith("x-liqueur") for x in client.get("/api/ingredients").json())   # l'ingrédient créé est retiré
    assert [l["facultatif"] for l in client.get(f"/api/recettes/{fleur}").json()["lignes"]] == avant
    ouvertes = [e for e in questions(client, "ingredient") if "pissenlit" in e["donnees"]["nom"]]
    assert len(ouvertes) == 1                                                                       # une seule question


def test_t12_ingredient_cree_puis_utilise_ailleurs_refuse(client):
    un_livre(client)
    q = next(e for e in questions(client, "ingredient") if "pissenlit" in e["donnees"]["nom"])
    client.post(f"/api/a-traiter/{q['id']}", json={"action": "creer", "parent": "liqueurs", "nom": "Liqueur de pissenlit"})
    nouveau = next(x["id"] for x in client.get("/api/ingredients").json() if x["id"].startswith("x-liqueur"))
    client.post("/api/bar", json={"ingredient": nouveau, "present": True})
    r = client.post(f"/api/journal/{lignes(client, 'rattaché à')[0]['id']}/annuler")
    assert r.status_code == 409
