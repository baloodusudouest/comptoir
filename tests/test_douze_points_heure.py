"""0.34.0 : l'heure de Douze points. Ses invités sont là de deux heures avant à 3 h du matin (personnes inventées)."""
from __future__ import annotations

from datetime import datetime

import pytest

from app import main, presents
from tests.test_presents import bar, maison_, noms, ouvrir  # noqa: F401 — les mêmes fausses applis

JOUR = "2026-01-10"
INVITES = [{"prenom": "Lola", "personne_id": "p-lola"}, {"prenom": "Hugo", "personne_id": "p-hugo"}]


def a(jour, h, m=0):
    """Le <jour> janvier 2026 à h:m, puis un tour du suivi."""
    main.S().maintenant = main.ETAT["maison"].maintenant = lambda: datetime(2026, 1, jour, h, m).timestamp()
    main.suivre_douze_points()


def lire(bar):  # noqa: F811
    return bar.get("/api/soiree").json()


def hm(t):
    return datetime.fromtimestamp(t).strftime("%d %H:%M")


@pytest.fixture(autouse=True)
def soiree_a_21_h(maison_):  # noqa: F811
    maison_.presents = []
    maison_.soirees = [{"id": 1, "date": JOUR, "heure": "21:00", "invites": list(INVITES)}]


@pytest.mark.parametrize("date, heure, attendu", [
    (JOUR, "21:00", ("10 19:00", "11 03:00", True)), (JOUR, "01:00", ("09 23:00", "10 03:00", True)),
    (JOUR, "00:30", ("09 22:30", "10 03:00", True)), (JOUR, "", ("10 06:00", "11 06:00", False)), (JOUR, None, ("10 06:00", "11 06:00", False)),
    (JOUR, "99:99", ("10 06:00", "11 06:00", False))])
def test_la_fenetre(date, heure, attendu):
    debut, fin, connue = presents.fenetre(date, heure)
    assert (hm(debut), hm(fin), connue) == attendu


def test_date_illisible():
    assert presents.fenetre("bientôt", "21:00") is None and presents.fenetre(None, None) is None


def test_ouverte_deux_heures_avant_et_fermee_a_3_h(bar):  # noqa: F811
    a(10, 18, 59)
    s = lire(bar)
    assert not s["ouverte"] and (hm(s["douze"]["heure"]), hm(s["douze"]["des"]), s["douze"]["ouvre"]) == ("10 21:00", "10 19:00", True)
    a(10, 19)
    s = lire(bar)
    assert s["ouverte"] and noms(s) == ["Hugo", "Lola"] and hm(s["ferme_le"]) == "11 03:00" and s["douze"] is None
    a(11, 2, 59)
    assert noms(lire(bar)) == ["Hugo", "Lola"]
    a(11, 3)
    assert not lire(bar)["ouverte"]
    a(11, 3, 2)
    assert not lire(bar)["ouverte"]


def test_deja_ouverte_les_invites_n_arrivent_qu_a_l_heure(bar):  # noqa: F811
    a(10, 14)
    lien = ouvrir(bar)["jeton"]
    assert lire(bar)["presents"] == [] and bar.post("/api/soiree/presents/relire").json()["presents"] == []
    a(10, 19)
    s = lire(bar)
    assert s["jeton"] == lien and noms(s) == ["Hugo", "Lola"] and hm(s["ferme_le"]) == "11 03:00"


def test_pendant_un_sejour_ils_s_en_vont_a_3_h_et_reviennent_a_la_suivante(bar, maison_):  # noqa: F811
    maison_.presents = [{"personne_id": "p-nino", "nom": "Nino Martin"}]
    maison_.soirees.append({"id": 2, "date": "2026-01-11", "heure": "20:30", "invites": [INVITES[0]]})
    a(10, 12)
    ouvrir(bar)
    for jour in (10, 11):                                                       # la maison d'hôte garde la soirée ouverte
        main.S().maintenant = lambda j=jour: datetime(2026, 1, j, 12).timestamp()
        main.S().ouvrir_seule("sejour")
    a(10, 19)
    s = lire(bar)
    lola = next(p for p in s["presents"] if p["prenom"] == "Lola")
    assert noms(s) == ["Hugo", "Lola", "Nino"]
    bar.delete(f"/api/soiree/presents/{lola['id']}")
    a(10, 22)
    assert noms(lire(bar)) == ["Hugo", "Nino"]                                   # retirée au bar : pas ce soir
    bar.post("/api/soiree/presents", json={"prenom": "Mamie"})
    maison_.pannes = {"douze"}
    a(11, 3)                                                                    # Douze points arrêté : la fin était connue
    assert noms(lire(bar)) == ["Mamie", "Nino"]
    maison_.pannes = set()
    a(11, 18, 29)
    assert noms(lire(bar)) == ["Mamie", "Nino"]
    a(11, 18, 30)
    assert noms(lire(bar)) == ["Lola", "Mamie", "Nino"]


def test_en_sejour_aussi_il_reste(bar, maison_):  # noqa: F811
    maison_.pannes = {"registre"}
    a(10, 19)
    main.B().ecrire("UPDATE soiree SET ferme_a = ?", datetime(2026, 1, 12, 3).timestamp())
    maison_.pannes, maison_.presents = set(), [{"personne_id": "p-lola", "nom": "Lola Petit"}]
    a(11, 3)
    assert [(p["prenom"], p["source"]) for p in lire(bar)["presents"]] == [("Lola", "registre")]


def test_panne_en_pleine_soiree_personne_ne_part(bar, maison_):  # noqa: F811
    a(10, 19)
    maison_.pannes = {"douze"}
    a(10, 23)
    assert noms(lire(bar)) == ["Hugo", "Lola"]


def test_un_invite_de_plus_entre_et_un_absent_reste(bar, maison_):  # noqa: F811
    a(10, 19)
    maison_.soirees[0]["invites"] = [INVITES[0], {"prenom": "Tonton", "personne_id": ""}]
    a(10, 21)
    assert noms(lire(bar)) == ["Hugo", "Lola", "Tonton"]


def test_heure_repoussee(bar, maison_):  # noqa: F811
    a(10, 19)
    maison_.soirees[0]["heure"] = "23:00"
    a(10, 19, 30)
    s = lire(bar)
    assert s["presents"] == [] and hm(s["douze"]["des"]) == "10 21:00"
    a(10, 21)
    assert noms(lire(bar)) == ["Hugo", "Lola"]


def test_fermee_a_la_main_elle_ne_se_rouvre_pas(bar):  # noqa: F811
    a(10, 19)
    bar.post("/api/soiree", json={"ouverte": False})
    a(10, 21)
    assert not lire(bar)["ouverte"]


def test_ouverture_coupee_dans_les_reglages(bar):  # noqa: F811
    bar.put("/api/reglages", json={"ouverture_auto": False})
    a(10, 18)
    assert lire(bar)["douze"]["ouvre"] is False
    a(10, 19)
    assert not lire(bar)["ouverte"]
    assert noms(ouvrir(bar)) == ["Hugo", "Lola"]


def test_sans_heure_comme_avant(bar, maison_):  # noqa: F811
    maison_.soirees[0]["heure"] = ""
    a(10, 12)
    s = lire(bar)
    assert not s["ouverte"] and s["douze"] is None
    assert noms(ouvrir(bar)) == ["Hugo", "Lola"]


def test_rien_a_relire_pour_rien(bar, maison_):  # noqa: F811
    a(10, 19)
    maison_.vus.clear()
    a(10, 19, 2)
    assert [v[2] for v in maison_.vus] == ["/externe/calendrier"]
