"""La carte des invités (0.20.0) : une soirée ouverte, une envie, huit cocktails faisables, un prix pour rire, une commande au bar.

Deux liens, sans mot de passe, qui n'ouvrent QUE la carte et la commande (routes /invites/… de main.py) :
  soirée   : dans le QR code des amis ; il meurt à la fermeture de la soirée, ou au bout de 12 heures ;
  tablette : posée au bar ; il reste valable d'une soirée à l'autre, et se remplace d'un clic. Hors soirée, il dit « fermé ».
Rien ici ne sort le texte d'un livre : un nom, une image fabriquée par le PC, un prix.
"""
from __future__ import annotations

import hashlib
import random
import re
import secrets
import time
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path

import yaml

from .base import Base
from .ingredients import Arbre, normaliser

FICHIER = Path(__file__).parent / "donnees" / "soiree.yaml"
DUREE_S = 12 * 3600          # soirée ouverte à la main
OUVRE_H, FIN_H = 11, 3       # 0.26.0 : ouverte par Home Assistant, de 11 h à 3 h du matin
GARDE_S = 30 * 86400            # une soirée et ses prénoms s'effacent au bout de trente jours
MEMES, AILLEURS = 6, 2          # huit cartes : six de l'envie, deux d'ailleurs
COUPS_DE_COEUR = 4              # parmi les six : quatre favoris, deux qui n'en sont pas (0.24.0)
EN_COURS_MAX = 20               # commandes pas encore servies, tous appareils confondus
PAR_SOIREE_MAX = 200
ANECDOTE = "confidence"         # famille des prix à écrire ; son nom d'origine reste dans les bases déjà installées
ANECDOTE_MIN, ANECDOTE_MAX, PEPITE_MAX = 5, 160, 200     # 200 : une pépite de carnet
PRESENTS_MAX = 60
PRENOM_MAX, PRIX_MAX, PRIX_NOMBRE_MAX = 30, 90, 200
LEURRES, TIRAGES_MAX = 10, 2000  # prix qui défilent sur la caisse ; prix tirés par soirée (la tablette fournit ses numéros)
DEBORDE = "Le barman est débordé. Va le voir directement, avec un sourire."
PAUSE_APRES = 3                 # commandes d'un même téléphone avant de proposer un verre d'eau et du sans alcool
DENSITE_ALCOOL = 7.89           # grammes d'alcool pur dans un centilitre
OUVERTES = ("attente", "preparation")
ETATS = (*OUVERTES, "servie", "annulee")


AVANT_0_28 = ("Ton pire souvenir de camping", "Ta première idole", "Le plat que tu rates toujours", "Ta chanson honteuse", "Un surnom d'enfance",
              "Ta dernière recherche avouable", "Ton talent parfaitement inutile", "1 anecdote de vacances ratées")


class Refus(Exception):
    """Ce qui ne se peut pas, en une phrase pour l'écran."""


@lru_cache(maxsize=1)
def regles() -> dict:
    r = yaml.safe_load(FICHIER.read_text(encoding="utf-8"))
    r["mots"] = re.compile(r"\b(?:" + "|".join(re.escape(normaliser(m.rstrip("*"))) + ("[a-z]*" if m.endswith("*") else "")
                                             for m in map(str, r["mots_hotes"])) + r")\b")
    r["anecdotes"] = {a["texte"]: a for a in r["anecdotes"]}
    r["prix"][ANECDOTE] = list(r["anecdotes"])
    r["par_envie"] = {e["id"]: e for e in r["envies"]}
    r["speciales"] = {e: f["id"] for f in r["familles"] for e in f.get("envies", [])}
    return r


# ================================================================ alcool estimé

def degre(arbre: Arbre, ingredient: str | None) -> float | None:
    """0 : sans alcool ; None : ingrédient inconnu, on ne sait pas."""
    n = arbre.noeuds.get(ingredient or "")
    if n is None:
        return None
    if n.sans_alcool:
        return 0.0
    table = regles()["degres"]
    while n:
        if n.id in table:
            return float(table[n.id])
        n = arbre.noeuds.get(n.parent) if n.parent else None
    return None


def alcool(arbre: Arbre, lignes: list[dict]) -> tuple[float | None, int | None]:
    """(grammes d'alcool pur, titre en %) d'un verre, avant la glace. None : une quantité ou un ingrédient manque pour le dire."""
    r = regles()
    grammes, volume = 0.0, 0.0
    for l in lignes:
        if l["facultatif"]:
            continue
        d = degre(arbre, l["ingredient"])
        if d is None:
            return None, None
        n = arbre.noeuds[l["ingredient"]]
        q, unite = l["quantite"], l["unite"]
        cl = None
        if q is not None:
            if unite in r["centilitres"]:
                cl = q * r["centilitres"][unite]
            elif not unite:
                piece = r["pieces"].get(n.id) or r["pieces"].get(n.parent or "")
                cl = q * piece if piece else None
        if cl is None:
            if d:
                return None, None                 # de l'alcool sans quantité : rien d'honnête à annoncer
            if n.categorie not in r["sans_volume"]:
                volume = float("nan")             # « compléter avec du soda » : les grammes restent justes, pas le titre
            continue
        grammes += cl * d / 100 * DENSITE_ALCOOL
        volume += cl
    titre = round(grammes / DENSITE_ALCOOL / volume * 100) if volume == volume and volume > 0 else None
    return round(grammes, 1), titre


# ================================================================ quelle envie pour quel cocktail

def sobre(arbre: Arbre, lignes: list[dict]) -> bool:
    """Plus strict que le filtre « Sans alcool » : la garniture compte aussi, et un ingrédient inconnu ne passe jamais."""
    return bool(lignes) and all(degre(arbre, l["ingredient"]) == 0 for l in lignes)


def envies_de(arbre: Arbre, recette: dict, lignes: list[dict]) -> dict:
    """recette : titre, favori, note, lieux (nombre). Rend {"envies": {…}, "titre_alcool", "sans_alcool"}."""
    r, s = regles(), regles()["seuils"]
    grammes, titre = alcool(arbre, lignes)
    sans = sobre(arbre, lignes)
    sortes = {"hasard"}
    if recette["favori"] or (recette["note"] or 0) >= s["note_moment"]:
        sortes.add("moment")
    if sans:
        sortes.add("sobre")
    if not sans and grammes is not None and 0 < grammes <= s["doux_grammes"]:
        sortes.add("doux")
    if titre is not None and titre >= s["fort_pourcent"]:
        sortes.add("fort")
    if r["mots"].search(normaliser(recette["titre"])):
        sortes.add("hotes")
    if recette["lieux"]:
        sortes.add("loin")
    voulus = set(r["dessert"])
    for l in lignes:
        n = arbre.noeuds.get(l["ingredient"] or "")
        if n and not l["facultatif"] and (n.id in voulus or n.parent in voulus):
            sortes.add("dessert")
    return {"envies": sortes, "titre_alcool": titre, "sans_alcool": sans}


def _hasard(*graine) -> random.Random:
    """Le même tirage pour la même graine, d'un redémarrage à l'autre."""
    return random.Random(hashlib.sha256("|".join(map(str, graine)).encode()).digest())


def _pages(ordre: list[int], cartes: dict[int, dict]) -> list[list[int]]:
    """Des pages de six : quatre coups de cœur puis deux autres. Quand un côté manque, l'autre complète."""
    favoris = [i for i in ordre if cartes[i]["favori"]]
    autres = [i for i in ordre if not cartes[i]["favori"]]
    pages = []
    while favoris or autres:
        n = max(COUPS_DE_COEUR, MEMES - len(autres))
        page, favoris = favoris[:n], favoris[n:]
        n = MEMES - len(page)
        pages.append(page + autres[:n])
        autres = autres[n:]
    return pages


def choisir(cartes: dict[int, dict], envie: str, tour: int, graine: str, pause: bool = False) -> list[tuple[int, str]]:
    """Les huit cartes d'un écran : [(recette, envie montrée)]. `cartes` : recette → {envies, titre_alcool, favori, image}.
    `tour` : « Autres idées » avance d'une page, et revient au début quand tout a été vu."""
    r = regles()
    ordre = sorted(i for i, c in cartes.items() if envie in c["envies"])
    _hasard(graine, envie).shuffle(ordre)
    if envie == "fort":
        ordre.sort(key=lambda i: -(cartes[i]["titre_alcool"] or 0))
    else:
        ordre.sort(key=lambda i: not cartes[i]["image"])          # les cocktails peints d'abord : la carte est plus belle
    if not ordre:
        return []
    pages = _pages(ordre, cartes)
    memes = pages[tour % len(pages)]
    # Deux cartes d'ailleurs : deux envies différentes, jamais un cocktail qui aurait aussi sa place ici
    alea = _hasard(graine, envie, "ailleurs", tour)
    reste = [i for i, c in cartes.items() if i not in memes and (envie == "hasard" or envie not in c["envies"])]
    autres = [e["id"] for e in r["envies"] if e.get("autres", True) and e["id"] != envie]
    alea.shuffle(autres)
    if pause and "sobre" in autres:
        autres.remove("sobre")
        autres.insert(0, "sobre")
    ailleurs: list[tuple[int, str]] = []
    for autre in autres:
        if len(ailleurs) == AILLEURS:
            break
        possibles = sorted(i for i in reste if autre in cartes[i]["envies"] and i not in {x for x, _ in ailleurs})
        if possibles:
            peints = [i for i in possibles if cartes[i]["image"]]
            ailleurs.append((alea.choice(peints or possibles), autre))
    return [(i, envie) for i in memes] + ailleurs


# ================================================================ soirées, prix, commandes

APERCU = {"id": 0, "graine": "apercu"}      # la carte vue depuis l'onglet Invités : rien n'est gardé, rien n'est commandé


class Soirees:
    def __init__(self, base: Base, horloge=time.time, au_reglement=lambda ids: None):
        """`au_reglement` : appelé avec les commandes qui ne sont plus à préparer (prêtes, annulées, soirée fermée)."""
        self.base, self.maintenant, self.au_reglement = base, horloge, au_reglement

    # ------------------------------------------------------------ prix modifiables
    def amorcer(self) -> None:
        """Premier démarrage : les prix livrés entrent une seule fois ; une liste vidée exprès reste vide."""
        if not self.base.un("SELECT 1 x FROM soiree_info WHERE cle = 'prix_livres'"):
            return self.remettre_prix()
        # 0.28.0 : les confidences livrées avant (à dire) laissent la place aux anecdotes (à écrire) ; une seule fois, et les
        # prix ajoutés à la main dans cette famille restent
        if not self.base.un("SELECT 1 x FROM soiree_info WHERE cle = 'anecdotes_livrees'"):
            with self.base.transaction() as cnx:
                cnx.executemany("DELETE FROM prix WHERE famille = ? AND texte = ?", [(ANECDOTE, t) for t in (*AVANT_0_28, *regles()["anecdotes"])])
                cnx.executemany("INSERT INTO prix (famille, texte) VALUES (?, ?)", [(ANECDOTE, t) for t in regles()["anecdotes"]])
                cnx.execute("INSERT INTO soiree_info (cle, valeur) VALUES ('anecdotes_livrees', '1')")

    def remettre_prix(self) -> None:
        with self.base.transaction() as cnx:
            cnx.execute("DELETE FROM prix")
            cnx.executemany("INSERT INTO prix (famille, texte) VALUES (?, ?)",
                            [(f, t) for f, textes in regles()["prix"].items() for t in textes])
            cnx.execute("INSERT OR REPLACE INTO soiree_info (cle, valeur) VALUES ('prix_livres', '1'), ('anecdotes_livrees', '1')")

    def prix(self) -> list[dict]:
        par = {}
        for p in self.base.lire("SELECT id, famille, texte FROM prix ORDER BY id"):
            par.setdefault(p["famille"], []).append({"id": p["id"], "texte": p["texte"]})
        return [{"id": f["id"], "nom": f["nom"], "envies": [regles()["par_envie"][e]["nom"] for e in f.get("envies", [])],
                 "prix": par.get(f["id"], [])} for f in regles()["familles"]]

    def ajouter_prix(self, famille: str, texte) -> None:
        texte = _propre(texte, PRIX_MAX + 1)
        if famille not in {f["id"] for f in regles()["familles"]}:
            raise Refus("Famille de prix inconnue.")
        if not texte:
            raise Refus("Écris un prix.")
        if len(texte) > PRIX_MAX:
            raise Refus(f"{PRIX_MAX} signes au plus : le ticket n'est pas large.")
        if self.base.un("SELECT 1 x FROM prix WHERE famille = ? AND texte = ?", famille, texte):
            raise Refus("Ce prix est déjà dans la liste.")
        if self.base.un("SELECT COUNT(*) n FROM prix")["n"] >= PRIX_NOMBRE_MAX:
            raise Refus("La liste est pleine : retires-en un d'abord.")
        self.base.ecrire("INSERT INTO prix (famille, texte) VALUES (?, ?)", famille, texte)

    def retirer_prix(self, id_: int) -> dict | None:
        p = self.base.un("SELECT famille, texte FROM prix WHERE id = ?", id_)
        self.base.ecrire("DELETE FROM prix WHERE id = ?", id_)
        return p

    # ------------------------------------------------------------ ouvrir, fermer, liens
    def ouverte(self) -> dict | None:
        s = self.base.un("SELECT id, jeton, graine, ouverte_le, COALESCE(ferme_a, ouverte_le + ?) ferme_a FROM soiree "
                         "WHERE fermee_le IS NULL ORDER BY id DESC LIMIT 1", DUREE_S)
        if s and self.maintenant() >= s["ferme_a"]:
            self.fermer()                                    # oubliée ouverte : elle se ferme seule
            return None
        return s

    def ouvrir(self, ferme_a: float | None = None) -> dict:
        self.purger()
        with self.base.transaction():                        # deux clics en même temps : une seule soirée
            deja = self.ouverte()
            if deja:
                return deja
            self.base.ecrire("INSERT INTO soiree (jeton, graine, ouverte_le, ferme_a) VALUES (?, ?, ?, ?)",
                             secrets.token_urlsafe(16), secrets.token_hex(8), self.maintenant(), ferme_a or self.maintenant() + DUREE_S)
        return self.ouverte()

    def ouvrir_seule(self, motif: str) -> bool:
        """Ouverture demandée par Home Assistant (0.26.0), ou par l'heure lue dans Douze points (0.34.0) ; vrai si la soirée vient
        de s'ouvrir.

        « douze_points » : au signal, jusqu'à 3 h du matin. « sejour », répété tant que des invités dorment ici : de 11 h le jour
        de l'arrivée à 3 h le lendemain du départ, sans coupure et avec le même lien ; chaque jour repousse la fermeture d'un jour.
        Une soirée fermée à la main ne se rouvre pas avant le lendemain."""
        t = datetime.fromtimestamp(self.maintenant())
        jour = (t if motif == "sejour" else t - timedelta(hours=FIN_H)).date()
        fin = datetime.combine(jour + timedelta(days=1), datetime.min.time().replace(hour=FIN_H)).timestamp()
        matin = motif == "sejour" and t.hour < OUVRE_H
        with self.base.transaction():
            vu = (self.base.un("SELECT valeur FROM soiree_info WHERE cle = ?", f"auto_{motif}") or {}).get("valeur", "")
            s = self.ouverte()
            if s:
                if matin and vu not in (jour.isoformat(), (jour - timedelta(days=1)).isoformat()):
                    return False                             # matin de l'arrivée : la soirée de la veille ne se prolonge pas
                self.base.ecrire("UPDATE soiree SET ferme_a = ? WHERE id = ?", max(fin, s["ferme_a"]), s["id"])
            elif matin or vu == jour.isoformat():
                return False
            else:
                self.ouvrir(fin)
            if not matin:
                self._changer_les_prix(jour.isoformat())
            self.base.ecrire("INSERT OR REPLACE INTO soiree_info (cle, valeur) VALUES (?, ?)", f"auto_{motif}", jour.isoformat())
            return not s

    def _changer_les_prix(self, jour: str) -> None:
        """Un séjour dure plusieurs jours sur le même lien : à 11 h, les tirages et les prix de la veille sont refaits."""
        vu = self.base.un("SELECT valeur FROM soiree_info WHERE cle = 'jour_des_prix'")
        if vu and vu["valeur"] == jour:
            return
        self.base.ecrire("INSERT OR REPLACE INTO soiree_info (cle, valeur) VALUES ('jour_des_prix', ?)", jour)
        s = self.ouverte()
        if datetime.fromtimestamp(s["ouverte_le"]).date().isoformat() != jour:
            self.base.ecrire("UPDATE soiree SET graine = ? WHERE id = ?", secrets.token_hex(8), s["id"])
            self.base.ecrire("DELETE FROM tirage WHERE soiree_id = ?", s["id"])

    def fermer(self) -> None:
        with self.base.transaction() as cnx:
            ids = [c["id"] for c in self.base.lire("SELECT id FROM commande WHERE etat IN ('attente', 'preparation')")]
            cnx.execute("UPDATE commande SET etat = 'annulee' WHERE etat IN ('attente', 'preparation') "
                        "AND soiree_id IN (SELECT id FROM soiree WHERE fermee_le IS NULL)")
            cnx.execute("UPDATE soiree SET fermee_le = ? WHERE fermee_le IS NULL", (self.maintenant(),))
        self.au_reglement(ids)

    def purger(self) -> None:
        self.base.ecrire("DELETE FROM soiree WHERE COALESCE(ferme_a, ouverte_le) < ?", self.maintenant() - GARDE_S)
        self.base.ecrire("DELETE FROM commande WHERE le < ?", self.maintenant() - GARDE_S)      # long séjour : les prénoms, eux, partent à trente jours

    def tablette(self, nouveau: bool = False) -> str:
        with self.base.transaction():
            j = self.base.un("SELECT valeur FROM soiree_info WHERE cle = 'tablette'")
            if j and not nouveau:
                return j["valeur"]
            jeton = secrets.token_urlsafe(16)
            self.base.ecrire("INSERT OR REPLACE INTO soiree_info (cle, valeur) VALUES ('tablette', ?)", jeton)
            return jeton

    def entrer(self, jeton: str) -> tuple[dict, bool] | None:
        """(soirée, est-ce la tablette) ; None : lien inconnu, ou bar fermé (la réponse ne dit pas lequel des deux)."""
        s = self.ouverte()
        if not s:
            return None
        j = (jeton or "").encode()
        if secrets.compare_digest(j, s["jeton"].encode()):
            return s, False
        t = self.base.un("SELECT valeur FROM soiree_info WHERE cle = 'tablette'")
        if t and secrets.compare_digest(j, t["valeur"].encode()):
            return s, True
        return None

    # ------------------------------------------------------------ le prix, tiré par la caisse quand le cocktail est choisi (0.27.0)
    def cle(self, soiree: dict, tablette: bool, appareil: str, tirage) -> str:
        """À qui est le tirage. Un téléphone : lui, et le rang de sa commande (revenir en arrière ne donne pas d'autre prix).
        La tablette et l'aperçu servent tout le monde : la page fournit un numéro neuf à chaque ami."""
        if appareil and not tablette:
            n = self.base.un("SELECT COUNT(*) n FROM commande WHERE soiree_id = ? AND appareil = ?", soiree["id"], appareil)["n"]
            return f"{appareil}.{n}"
        if not isinstance(tirage, str) or not re.fullmatch(r"[A-Za-z0-9]{8,32}", tirage):
            raise Refus("La caisse a perdu ton ticket. Choisis à nouveau ton cocktail.")
        return tirage

    def prix_de(self, soiree: dict, cle: str, recette: int, envie: str) -> dict:
        """{prix, leurres, ecrire}. Trois prix, chacun quand le précédent est refusé : un gage, une anecdote à écrire (`ecrire` ;
        pour « Me taper les hôtes », un second acte), puis le coupon « carte postale ». Tirés une fois et gardés : le ticket et la
        commande disent la même chose. Les prix les moins sortis de la soirée passent d'abord ; les leurres, un jeu par tirage,
        défilent sur l'écran de la caisse."""
        r = regles()
        sorte = r["speciales"].get(envie, "")
        with self.base.transaction():
            listes: dict[str, list[str]] = {}
            for p in self.base.lire("SELECT famille, texte FROM prix ORDER BY id"):
                f = p["famille"]
                listes.setdefault(f if f == ANECDOTE or f in r["speciales"].values() else "", []).append(p["texte"])
            # famille vidée dans Réglages : les prix ordinaires prennent le relais
            un = list(listes.get(sorte) or listes.get("") or ["1 merci, dit avec le cœur"])
            deux = un if sorte else list(listes.get(ANECDOTE) or un)
            deja = self.base.lire("SELECT texte, ecrire FROM tirage WHERE soiree_id = ? AND cle = ? AND recette_id = ? AND sorte = ? ORDER BY rang",
                                  soiree["id"], cle, recette, sorte)
            if not deja:
                sortis = {x["texte"]: x["n"] for x in self.base.lire(
                    "SELECT texte, COUNT(*) n FROM tirage WHERE soiree_id = ? GROUP BY texte", soiree["id"])}
                if sum(sortis.values()) >= TIRAGES_MAX:
                    raise Refus(DEBORDE)
                hasard = _hasard(soiree["graine"], cle, recette, sorte)

                def tirer(liste: list[str], sauf: str = "") -> str:
                    liste = [t for t in liste if t != sauf] or liste
                    return min(hasard.sample(liste, len(liste)), key=lambda t: sortis.get(t, 0))
                premier = tirer(un)
                deja = [{"texte": premier, "ecrire": 0}, {"texte": tirer(deux, premier), "ecrire": int(deux is not un)}]
                for rang, x in enumerate(deja if soiree["id"] else []):              # aperçu : rien n'est gardé
                    self.base.ecrire("INSERT INTO tirage (soiree_id, cle, recette_id, sorte, rang, texte, ecrire) VALUES (?, ?, ?, ?, ?, ?, ?)",
                                     soiree["id"], cle, recette, sorte, rang, x["texte"], x["ecrire"])
        return {"prix": [*(x["texte"] for x in deja), r["coupon"]], "ecrire": bool(deja[1]["ecrire"]),
                "leurres": [random.sample(x, min(LEURRES, len(x))) for x in (un, deux)]}

    # ------------------------------------------------------------ les présents et leurs anecdotes (0.28.0)
    def presents(self, soiree: dict) -> list[dict]:
        return self.base.lire("SELECT id, code, personne_id, prenom, immich_id, source FROM present WHERE soiree_id = ? AND retire = 0 "
                              "ORDER BY prenom COLLATE NOCASE, id", soiree["id"])

    def present(self, soiree: dict, code) -> dict | None:
        return self.base.un("SELECT id, personne_id, prenom, immich_id FROM present WHERE soiree_id = ? AND code = ? AND retire = 0",
                            soiree["id"], code) if isinstance(code, str) and code else None

    def ajouter_presents(self, soiree: dict, liste: list[dict], a_la_main: bool = False) -> int:
        """Une personne n'entre qu'une fois (par sa fiche, sinon par son prénom). Retirée au bar, seule la main la remet."""
        n = 0
        with self.base.transaction():
            for p in liste:
                prenom = _propre(p["prenom"], PRENOM_MAX)
                if not prenom:
                    continue
                la = self.base.un("SELECT id, retire FROM present WHERE soiree_id = ? AND (personne_id = ? AND personne_id != '' "
                                  "OR personne_id = '' AND ? = '' AND prenom = ? COLLATE NOCASE)", soiree["id"], p["personne_id"], p["personne_id"], prenom)
                if la:
                    if la["retire"] and a_la_main:
                        self.base.ecrire("UPDATE present SET retire = 0 WHERE id = ?", la["id"])
                        n += 1
                    continue
                if self.base.un("SELECT COUNT(*) n FROM present WHERE soiree_id = ?", soiree["id"])["n"] >= PRESENTS_MAX:
                    raise Refus("La liste des présents est pleine.")
                self.base.ecrire("INSERT INTO present (soiree_id, code, personne_id, prenom, immich_id, source) VALUES (?, ?, ?, ?, ?, ?)",
                                 soiree["id"], secrets.token_urlsafe(9), p["personne_id"], prenom, p["immich_id"], p["source"])
                n += 1
        return n

    def retirer_present(self, soiree: dict, id_: int) -> None:
        self.base.ecrire("UPDATE present SET retire = 1 WHERE id = ? AND soiree_id = ?", id_, soiree["id"])

    def retirer_douze_points(self, soiree: dict) -> bool:
        """0.34.0 : la soirée Douze points est finie, ses invités s'en vont ; vrai s'il y en avait. Effacés plutôt que retirés :
        pendant un long séjour, ils pourront revenir à la prochaine."""
        with self.base.transaction():
            la = self.base.un("SELECT 1 x FROM present WHERE soiree_id = ? AND source = 'douze_points'", soiree["id"])
            if la:
                self.base.ecrire("DELETE FROM present WHERE soiree_id = ? AND source = 'douze_points'", soiree["id"])
        return bool(la)

    def anecdotes(self) -> list[dict]:
        """En attente d'une relecture au bar. `propose` : le texte tel qu'il serait rangé dans carnet."""
        res = self.base.lire("SELECT id, personne_id, prenom, sujet, texte, le FROM anecdote ORDER BY id")
        for a in res:
            debut = regles()["anecdotes"].get(a["sujet"], {}).get("debut")
            a["propose"] = (f"{debut} : {a['texte']}" if debut else a["texte"])[:PEPITE_MAX]
        return res

    def anecdote(self, id_: int) -> dict:
        a = self.base.un("SELECT * FROM anecdote WHERE id = ?", id_)
        if not a:
            raise Refus("Cette anecdote est déjà réglée.")
        return {**a, "rubrique": regles()["anecdotes"].get(a["sujet"], {}).get("rubrique", "")}

    def effacer_anecdote(self, id_: int) -> None:
        self.base.ecrire("DELETE FROM anecdote WHERE id = ?", id_)

    # ------------------------------------------------------------ commandes
    def commander(self, soiree: dict, tablette: bool, appareil: str, recette: dict, envie: str, rang: int, prenom, tirage=None,
                  present: dict | None = None, histoire=None) -> int:
        t = self.prix_de(soiree, self.cle(soiree, tablette, appareil, tirage), recette["id"], envie)
        rang = rang if 0 <= rang < len(t["prix"]) else 0
        prenom = present["prenom"] if present else _propre(prenom, PRENOM_MAX)
        histoire = _propre(histoire, ANECDOTE_MAX) if rang == 1 and t["ecrire"] else ""
        if rang == 1 and t["ecrire"] and len(histoire) < ANECDOTE_MIN:
            raise Refus("Le ticket est vide : écris ton anecdote, ou détache le coupon.")
        with self.base.transaction():
            if not tablette and self.en_cours(soiree, appareil):
                raise Refus("Ton verre précédent est encore au bar. Va le chercher d'abord.")
            n = self.base.un("SELECT COUNT(*) n, SUM(etat IN ('attente', 'preparation')) ouvertes FROM commande WHERE soiree_id = ? AND le > ?",
                             soiree["id"], self.maintenant() - DUREE_S)
            if (n["ouvertes"] or 0) >= EN_COURS_MAX or n["n"] >= PAR_SOIREE_MAX:
                raise Refus(DEBORDE)
            if histoire:
                self.base.ecrire("INSERT INTO anecdote (personne_id, prenom, sujet, texte, le) VALUES (?, ?, ?, ?, ?)",
                                 present["personne_id"] if present else "", prenom, t["prix"][1], histoire, self.maintenant())
            return self.base.ecrire(
                "INSERT INTO commande (soiree_id, recette_id, titre, envie, prix, prenom, appareil, le) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                soiree["id"], recette["id"], recette["titre"], envie, t["prix"][rang], prenom, "" if tablette else appareil, self.maintenant())

    def commande(self, id_: int) -> dict:
        return self.base.un("SELECT titre, prenom, prix FROM commande WHERE id = ?", id_)

    def en_cours(self, soiree: dict, appareil: str) -> dict | None:
        return self.base.un("SELECT id, titre, etat, prix FROM commande WHERE soiree_id = ? AND appareil = ? AND appareil != '' "
                            "AND etat IN ('attente', 'preparation') ORDER BY id DESC LIMIT 1", soiree["id"], appareil)

    def suivre(self, soiree: dict, appareil: str, id_: int) -> dict | None:
        """Le téléphone ne suit que ses propres commandes."""
        return self.base.un("SELECT id, titre, etat, prix FROM commande WHERE id = ? AND soiree_id = ? AND appareil = ? AND appareil != ''",
                            id_, soiree["id"], appareil)

    def pause(self, soiree: dict, appareil: str) -> bool:
        return bool(appareil) and self.base.un("SELECT COUNT(*) n FROM commande WHERE soiree_id = ? AND appareil = ? AND etat != 'annulee' AND le > ?",
                                               soiree["id"], appareil, self.maintenant() - DUREE_S)["n"] >= PAUSE_APRES

    def commandes(self, soiree: dict) -> list[dict]:
        noms = regles()["par_envie"]
        return [{**c, "envie_nom": noms[c["envie"]]["nom"] if c["envie"] in noms else ""} for c in self.base.lire(
            "SELECT id, recette_id, titre, envie, prix, prenom, le, etat FROM commande WHERE soiree_id = ? ORDER BY id", soiree["id"])]

    def changer(self, id_: int, etat: str) -> dict:
        if etat not in ETATS:
            raise Refus("État inconnu.")
        s = self.ouverte()
        c = self.base.un("SELECT * FROM commande WHERE id = ? AND soiree_id = ?", id_, s["id"] if s else -1)
        if not c:
            raise Refus("Cette commande n'existe plus.")
        self.base.ecrire("UPDATE commande SET etat = ? WHERE id = ?", etat, id_)
        if etat not in OUVERTES:
            self.au_reglement([id_])
        return c


def _propre(texte, maximum: int) -> str:
    """Une ligne de texte simple : ni retour à la ligne, ni caractère de commande."""
    t = "".join(c if c.isprintable() else " " for c in str(texte or ""))
    return re.sub(r"\s+", " ", t).strip()[:maximum].strip()
