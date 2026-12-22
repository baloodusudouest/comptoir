"""Lieux : ceux qu'évoque le nom d'un cocktail (par règles) et celui de sa création (livre, puis Wikidata).

Les lieux connus sont embarqués (donnees/lieux.yaml). Une forme « ambiguë » (Manhattan, Champagne, Martinez…)
ne pose jamais le lieu seule : elle devient une question dans « À traiter ».
La recherche dans Wikidata ne fait que lire ; elle se coupe dans Réglages (réglage « recherche_web »).
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

import httpx

from . import __version__
import yaml

from .ingredients import normaliser

FICHIER = Path(__file__).parent / "donnees" / "lieux.yaml"


@dataclass
class Lieu:
    id: str
    nom: str
    type: str                 # pays, region, ville
    pays: str                 # identifiant du pays (lui-même pour un pays)
    parent: str | None        # région ou pays au-dessus (ville → région si connue, sinon pays ; quartier → ville)
    lat: float
    lon: float
    iso: int | None = None


class Lieux:
    def __init__(self, ajoutes: list[dict] | None = None):
        self.lieux: dict[str, Lieu] = {}
        self.formes: dict[str, tuple[str, bool]] = {}     # forme normalisée → (lieu, ambiguë)
        self.charger(ajoutes or [])

    def charger(self, ajoutes: list[dict]) -> None:
        """Les lieux embarqués, puis ceux ajoutés à la main depuis « À traiter » (table lieu_ajoute). Tout est construit à
        part puis posé d'un coup : une lecture en cours dans un autre fil garde l'ancienne liste entière."""
        neuf = Lieux.__new__(Lieux)
        neuf.lieux, neuf.formes = {}, {}
        neuf._embarques()
        embarques, noms_ajoutes = frozenset(neuf.lieux), {}
        for a in ajoutes:
            lieu = Lieu(a["id"], a["nom"], a["type"], a["pays"], a["parent"], a["lat"], a["lon"], a["iso"])
            neuf.lieux[lieu.id] = lieu
            # À part de `formes` : un nom ajouté se retrouve (trouver_nom) mais n'est jamais « évoqué » par un titre
            noms_ajoutes[normaliser(lieu.nom)] = lieu.id
        self._max_mots = max(len(f.split()) for f in neuf.formes)
        self.lieux, self.formes, self.noms_ajoutes, self.embarques = neuf.lieux, neuf.formes, noms_ajoutes, embarques

    def _embarques(self) -> None:
        donnees = yaml.safe_load(FICHIER.read_text(encoding="utf-8"))
        for p in donnees["pays"]:
            self._ajouter(Lieu(p["id"], p["nom"], "pays", p["id"], None, p["lat"], p["lon"], p.get("iso")), p, False)
        for r in donnees["regions"]:
            self._ajouter(Lieu(r["id"], r["nom"], "region", r["pays"], r["pays"], r["lat"], r["lon"]), r, bool(r.get("ambigu")))
        for v in donnees["villes"]:
            parent = v.get("ville") or v.get("region") or v["pays"]
            self._ajouter(Lieu(v["id"], v["nom"], "ville", v["pays"], parent, v["lat"], v["lon"]), v, bool(v.get("ambigu")))

    def _ajouter(self, lieu: Lieu, brut: dict, ambigu: bool) -> None:
        self.lieux[lieu.id] = lieu
        for f in [lieu.nom, *brut.get("formes", [])]:
            cle = normaliser(f)
            if cle and (cle not in self.formes or not ambigu):
                self.formes[cle] = (lieu.id, ambigu and cle in [normaliser(x) for x in brut.get("formes", [])] or ambigu)

    def chemin(self, id_: str) -> list[str]:
        """Du pays au lieu : ["États-Unis", "New York", "Manhattan"]."""
        noms, l = [], self.lieux.get(id_)
        while l:
            noms.insert(0, l.nom)
            l = self.lieux.get(l.parent) if l.parent else None
        return noms

    def ancetres(self, id_: str) -> list[str]:
        ids, l = [], self.lieux.get(id_)
        while l:
            ids.append(l.id)
            l = self.lieux.get(l.parent) if l.parent else None
        return ids

    def trouver_nom(self, texte: str) -> str | None:
        """Lieu dont un nom ou une forme correspond exactement au texte (« La Havane », « Cuba »)."""
        cle = normaliser(texte)
        r = self.formes.get(cle)
        return r[0] if r else self.noms_ajoutes.get(cle)

    def connu(self, candidat: dict) -> str | None:
        """Le lieu de Comptoir d'une origine proposée par Wikidata, tel que la liste est AUJOURD'HUI (un lieu a pu être
        ajouté, ou son ajout annulé, depuis que la question a été posée)."""
        lieu = candidat.get("lieu")
        return lieu if lieu in self.lieux else self.trouver_nom(candidat.get("libelle") or "")

    def evoques(self, titre: str) -> tuple[list[str], list[str]]:
        """Lieux évoqués par un nom de cocktail : (sûrs, ambigus). Les groupes de mots les plus longs d'abord."""
        mots = normaliser(titre).replace("-", " ").split()
        surs, ambigus, pris = [], [], set()
        for n in range(min(self._max_mots, len(mots)), 0, -1):
            for i in range(len(mots) - n + 1):
                if any(j in pris for j in range(i, i + n)):
                    continue
                for cle in (" ".join(mots[i:i + n]), "-".join(mots[i:i + n])):
                    if cle in self.formes:
                        lieu, ambigu = self.formes[cle]
                        (ambigus if ambigu else surs).append(lieu)
                        pris.update(range(i, i + n))
                        break
        return list(dict.fromkeys(surs)), [a for a in dict.fromkeys(ambigus) if a not in surs]


# ================================================================ Wikidata (lecture seule)

# 0.11.2 : Wikimedia refuse (403) les requêtes sans User-Agent explicite (nom de l'outil, version, contact).
# ASCII seulement : httpx lève UnicodeEncodeError sur un en-tête accentué.
AGENT = (f"Comptoir/{__version__} (https://github.com/baloodusudouest/comptoir; appli maison auto-hebergee) "
         f"httpx/{httpx.__version__}")
ENTETES = {"User-Agent": AGENT}


@dataclass
class Candidat:
    lieu: str | None          # lieu connu de Comptoir, ou None si le nom rendu n'est pas dans la liste
    libelle: str              # tel que Wikidata le nomme
    element: str              # identifiant Wikidata du cocktail (Q…)
    description: str
    origine: str = ""         # identifiant Wikidata du lieu (vide dans les questions posées avant la 0.12.0)


def chercher_origine(titre: str, lieux: Lieux, url: str, client: httpx.Client | None = None) -> list[Candidat]:
    """Cherche le cocktail dans Wikidata et lit son pays d'origine (P495) ou son lieu de création (P1071).
    Ne retient que les éléments décrits comme un cocktail. Lecture seule : uniquement des GET."""
    propre = client or httpx.Client(timeout=15)
    try:
        r = propre.get(url, params={"action": "wbsearchentities", "search": titre, "language": "fr", "uselang": "fr",
                                    "type": "item", "limit": 7, "format": "json"}, headers=ENTETES)
        r.raise_for_status()
        trouves = [t for t in r.json().get("search", []) if "cocktail" in (t.get("description") or "").lower()]
        if not trouves:
            return []
        ids = "|".join(t["id"] for t in trouves)
        e = propre.get(url, params={"action": "wbgetentities", "ids": ids, "props": "claims|labels|descriptions",
                                    "languages": "fr|en", "format": "json"}, headers=ENTETES)
        e.raise_for_status()
        entites = e.json().get("entities", {})
        lieux_q: dict[str, str] = {}
        par_cocktail: dict[str, list[str]] = {}
        for qid, ent in entites.items():
            valeurs = []
            for prop in ("P1071", "P495"):
                for c in ent.get("claims", {}).get(prop, []):
                    v = c.get("mainsnak", {}).get("datavalue", {}).get("value", {})
                    if isinstance(v, dict) and v.get("id"):
                        valeurs.append(v["id"])
            par_cocktail[qid] = valeurs
            lieux_q.update({v: "" for v in valeurs})
        if lieux_q:
            n = propre.get(url, params={"action": "wbgetentities", "ids": "|".join(lieux_q), "props": "labels",
                                        "languages": "fr|en", "format": "json"}, headers=ENTETES)
            n.raise_for_status()
            for qid, ent in n.json().get("entities", {}).items():
                lab = ent.get("labels", {})
                lieux_q[qid] = (lab.get("fr") or lab.get("en") or {}).get("value", "")
        candidats = []
        for t in trouves:
            for v in par_cocktail.get(t["id"], []):
                libelle = lieux_q.get(v, "")
                if libelle:
                    candidats.append(Candidat(lieux.trouver_nom(libelle), libelle, t["id"], t.get("description", ""), v))
        return candidats
    finally:
        if client is None:
            propre.close()


# ================================================================ situer un lieu inconnu (0.12.0)

ETAT_SOUVERAIN, PAYS = "Q3624078", "Q6256"
_QID = re.compile(r"^Q[1-9]\d*$")


# Les royaumes dont relèvent des territoires, ramenés au pays de la carte (ils n'ont pas son code ISO)
ROYAUMES = {"Q29999": "pays-bas", "Q756617": "danemark"}

# La nature (P31) se juge au libellé de ses éléments : un lieu géographique, jamais un bâtiment ni un commerce.
_PAS_UN_LIEU = re.compile(r"\b(hôtel|hotel|bar|restaurant|bâtiment|building|immeuble|édifice|café|pub|entreprise|company|"
                          r"business|club|casino|distillerie|distillery|brasserie|taverne|tavern)\b", re.I)
_UNE_VILLE = re.compile(r"\b(ville|city|town|village|commune|municipalité|municipality|capitale|capital|métropole|"
                        r"metropolis|quartier|borough|arrondissement)\b", re.I)
_UNE_REGION = re.compile(r"\b(région|region|état|state|province|îles?|islands?|archipel|archipelago|territoire|territory|"
                         r"département|department|comté|county|district|canton|land|pays|country|collectivité)\b", re.I)


class Insituable(Exception):
    """Wikidata ne donne pas de quoi situer ce lieu (coordonnées ou pays) : il n'est pas ajouté."""


class PasUnLieu(Insituable):
    """Ni un pays, ni une région, ni une ville (un bar, un hôtel, un bâtiment…)."""


def _entite(client: httpx.Client, url: str, qid: str) -> dict:
    if not _QID.match(qid or ""):
        raise Insituable()
    r = client.get(url, params={"action": "wbgetentities", "ids": qid, "props": "claims|labels", "languages": "fr|en",
                                "format": "json"}, headers=ENTETES)
    r.raise_for_status()
    entites = r.json().get("entities", {})
    # élément redirigé (fusionné) : la réponse porte l'identifiant d'arrivée, et lui seul
    return entites.get(qid) or (next(iter(entites.values())) if len(entites) == 1 else {})


def _valeurs(entite: dict, propriete: str) -> list:
    """Valeurs actuelles d'une propriété : ni obsolètes, ni terminées (date de fin) ; les préférées d'abord."""
    declarations = [d for d in entite.get("claims", {}).get(propriete, [])
                    if d.get("rank") != "deprecated" and "P582" not in d.get("qualifiers", {})]
    declarations.sort(key=lambda d: d.get("rank") != "preferred")
    valeurs = [d.get("mainsnak", {}).get("datavalue", {}).get("value") for d in declarations]
    return [v for v in valeurs if v is not None]


def _nom(entite: dict) -> str:
    lab = entite.get("labels", {})
    return (lab.get("fr") or lab.get("en") or {}).get("value", "")


def _fiche_lieu(qid: str, entite: dict, type_: str, pays: str | None, parent: str | None = None) -> dict:
    """La ligne de lieu_ajoute. Sans nom ou sans coordonnées sur la Terre : Insituable."""
    nom = _nom(entite)
    point = next((v for v in _valeurs(entite, "P625") if isinstance(v, dict)
                  and str(v.get("globe", "Q2")).endswith("Q2")), None)
    if not nom or not point or not isinstance(point.get("latitude"), (int, float)) \
            or not isinstance(point.get("longitude"), (int, float)):
        raise Insituable()
    iso = None
    if type_ == "pays":                              # code numérique ISO 3166 : colore le pays sur la carte
        iso = next((int(v) for v in _valeurs(entite, "P299") if isinstance(v, str) and v.isdigit()), None)
    qid = entite.get("id") or qid
    id_ = "wd-" + qid.lower()
    return {"id": id_, "nom": nom[:80], "type": type_, "pays": pays or id_, "parent": parent or pays, "lat": point["latitude"],
            "lon": point["longitude"], "iso": iso, "element": qid}


def _element_origine(candidat: dict, url: str, client: httpx.Client) -> str:
    """Question posée avant la 0.12.0 : le lieu se retrouve par son nom parmi les origines du cocktail."""
    if candidat.get("origine"):
        return candidat["origine"]
    cocktail = _entite(client, url, candidat.get("element", ""))
    for prop in ("P1071", "P495"):
        for v in _valeurs(cocktail, prop):
            if isinstance(v, dict) and v.get("id") and _nom(_entite(client, url, v["id"])) == candidat.get("libelle"):
                return v["id"]
    raise Insituable()


def _pays_connu(qid: str, entite: dict, lieux: Lieux) -> str | None:
    """Le pays de Comptoir qui est cet élément : par son code ISO 3166, puis la table des royaumes, puis son nom."""
    codes = {int(v) for v in _valeurs(entite, "P299") if isinstance(v, str) and v.isdigit()}
    par_code = next((i for i, l in lieux.lieux.items() if l.type == "pays" and l.iso in codes), None)
    if par_code:
        return par_code
    royaume = ROYAUMES.get(entite.get("id") or qid) or ROYAUMES.get(qid)
    if royaume:
        return royaume
    nomme = lieux.trouver_nom(_nom(entite))
    return nomme if nomme and lieux.lieux[nomme].type == "pays" else None


def _type_de_lieu(entite: dict, url: str, client: httpx.Client) -> str:
    """« ville » ou « region » d'après les libellés des natures (P31). PasUnLieu pour tout le reste."""
    natures = [v["id"] for v in _valeurs(entite, "P31") if isinstance(v, dict) and _QID.match(v.get("id", ""))][:50]
    if not natures:
        raise PasUnLieu()
    r = client.get(url, params={"action": "wbgetentities", "ids": "|".join(natures), "props": "labels",
                                "languages": "fr|en", "format": "json"}, headers=ENTETES)
    r.raise_for_status()
    noms = [_nom(e) for e in r.json().get("entities", {}).values()]
    if any(_PAS_UN_LIEU.search(n) for n in noms):
        raise PasUnLieu()
    if any(_UNE_VILLE.search(n) for n in noms):
        return "ville"
    if any(_UNE_REGION.search(n) for n in noms):
        return "region"
    raise PasUnLieu()


def _region_connue(entite: dict, pays: str, lieux: Lieux, url: str, client: httpx.Client) -> str | None:
    """La région de Comptoir où se range une ville, en remontant P131 (trois niveaux au plus)."""
    for _ in range(3):
        dessus = next((v.get("id") for v in _valeurs(entite, "P131") if isinstance(v, dict)), None)
        if not dessus:
            return None
        entite = _entite(client, url, dessus)
        connu = lieux.trouver_nom(_nom(entite))
        if connu and lieux.lieux[connu].type == "region" and lieux.lieux[connu].pays == pays:
            return connu
    return None


def situer(candidat: dict, lieux: Lieux, url: str, client: httpx.Client | None = None) -> tuple[str, list[dict]]:
    """Situe une origine inconnue d'après son élément Wikidata (P17 pays, P625 coordonnées, P31 nature). Plusieurs P17 :
    le premier (préféré d'abord) est pris. Rend (identifiant du lieu, lignes à ajouter : son pays d'abord s'il manque
    aussi ; aucune si c'est un pays que Comptoir a déjà sous un autre nom). Lecture seule : uniquement des GET."""
    propre = client or httpx.Client(timeout=15)
    try:
        qid = _element_origine(candidat, url, propre)
        entite = _entite(propre, url, qid)
        qid = entite.get("id") or qid
        natures = {v.get("id") for v in _valeurs(entite, "P31") if isinstance(v, dict)}
        pays = [v.get("id") for v in _valeurs(entite, "P17") if isinstance(v, dict)]
        if qid in pays or ETAT_SOUVERAIN in natures or (not pays and PAYS in natures):
            connu = _pays_connu(qid, entite, lieux)
            if connu:
                return connu, []
            fiche = _fiche_lieu(qid, entite, "pays", None)
            return fiche["id"], [fiche]
        if not pays:
            raise Insituable()
        type_ = _type_de_lieu(entite, url, propre)
        parent = _entite(propre, url, pays[0])
        connu = _pays_connu(pays[0], parent, lieux)
        ajoutes = []
        if not connu:
            ajoutes.append(_fiche_lieu(pays[0], parent, "pays", None))
            connu = ajoutes[0]["id"]
        region = _region_connue(entite, connu, lieux, url, propre) if type_ == "ville" else None
        fiche = _fiche_lieu(qid, entite, type_, connu, region)
        return fiche["id"], [*ajoutes, fiche]
    finally:
        if client is None:
            propre.close()


def candidats_json(c: list[Candidat]) -> str:
    return json.dumps([c_.__dict__ for c_ in c], ensure_ascii=False)


def nettoyer_titre(titre: str) -> str:
    """« Daïquiri de la maison » se cherche « Daïquiri » : on retire les compléments courants."""
    return re.split(r"\s+(?:de la maison|maison|à ma façon|revisité|du chef)\b", titre, flags=re.I)[0].strip()
