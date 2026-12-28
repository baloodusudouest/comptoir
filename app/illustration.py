"""Illustration d'un cocktail (0.14.0) : ce que l'on demande au moteur d'images du PC, écrit par des règles, sans IA.

Les règles vivent dans app/donnees/illustration.yaml. Le texte est en anglais (la langue du moteur) et ne décrit QUE ce
qu'on veut voir : une négation (« sans cadre », « sans pied ») fait apparaître la chose (essais du 27/12/2026).

`empreinte` reconnaît une recette par son nom et ce qui se voit, jamais par son numéro : un livre réimporté retrouve ses
images, et corriger une quantité ne change rien. La version des règles n'en fait pas partie (gardée à côté de l'image).
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

from .ingredients import Arbre, normaliser

FICHIER = Path(__file__).parent / "donnees" / "illustration.yaml"
VERSION_REGLES = 4              # 2 : le nom de l'alcool sur l'étiquette (0.18.0) ; 3 : mignonnettes des autres alcools (0.19.0)
                                # 4 : fruit peint sur les liqueurs, rhum blanc, ambré ou brun (0.20.0)
ELEMENTS_MAX = 4
ELEMENTS_AVEC_PETITES = 2       # les mignonnettes prennent la place
PETITES_MAX = 3
# Volume en cl, pour savoir quel alcool domine (mêmes valeurs que l'écran, donnees.svelte.js) ; « compléter » : pas de volume
CL_PAR_UNITE = {"cl": 1, "shot": 3, "cuillère à soupe": 1.5, "cuillère à café": 0.5, "cuillère de bar": 0.5, "cuillère": 0.5,
                "trait": 0.1, "goutte": 0.005, "pinte": 50, "tasse": 25, "verre": 12}
# Ordre de ce qu'on pose sur la table : ce qui fait reconnaître le cocktail d'abord
ORDRE = {"jus": 0, "epices": 1, "garnitures": 2, "laitiers": 3, "sodas": 4, "liqueurs": 5, "sirops": 6}
PRESENTS = {"poivre", "sel", "sucre"}           # « toujours là », mais jolis sur la table quand la recette les cite
FORMES = [(r"zestes?|ecorces?|twist|pelures?", "peel"), (r"quartiers?", "wedge"), (r"rondelles?|roues?", "wheel"),
          (r"tranches?|demi", "slice")]


@dataclass(frozen=True)
class Demande:
    consigne: str
    empreinte: str
    couleur: str | None           # None : couleur inconnue, rien n'en est dit
    verre: str
    verre_du_livre: bool


@lru_cache(maxsize=1)
def regles() -> dict:
    r = yaml.safe_load(FICHIER.read_text(encoding="utf-8"))
    for v in r["verres"]:
        v["re"] = re.compile(rf"\b({v['motif']})")
    r["fruits"] = [(re.compile(rf"\b({m})\b"), un, table) for m, un, table in r["fruits"]]
    r["decos"] = [(re.compile(m), texte) for m, texte in r["decos"]]
    return r


def _regle(arbre: Arbre, id_: str | None) -> dict:
    """La règle d'un ingrédient ; une variante (ou un ingrédient ajouté dans l'appli) complète la sienne par celle du parent."""
    n, trouve = arbre.noeuds.get(id_ or ""), {}
    while n and n.niveau != "categorie":
        trouve = {**regles()["ingredients"].get(n.id, {}), **trouve}
        n = arbre.noeuds.get(n.parent) if n.parent else None
    return trouve


def _un(mot: str) -> str:
    return f"{'an' if mot[0] in 'aeiou' else 'a'} {mot}"


def _fruits(texte: str | None) -> list[str]:
    """Les fruits entiers cités dans un texte, comme on les pose sur la table (« citron vert » n'est pas aussi un citron)."""
    t, trouve = normaliser(texte or ""), []
    for motif, _, table in regles()["fruits"]:
        t, n = motif.subn(" ", t)
        if n:
            trouve.append(table)
    return trouve


def deco(texte: str) -> list[str]:
    """« Zeste d'orange et feuille de menthe » → ["an orange peel", "a mint sprig"]. Ce qui n'est pas reconnu est tu."""
    trouve: list[str] = []
    for bout in map(normaliser, re.split(r"[,;+/.]| et | ou | puis | avec ", texte or "", flags=re.I)):
        for motif, dit in regles()["decos"]:
            if motif.search(bout):
                trouve.append(dit)
                break
        else:
            for motif, un, _ in regles()["fruits"]:
                if motif.search(bout):
                    forme = next((f for m, f in FORMES if re.search(rf"\b({m})\b", bout)), None)
                    trouve.append(_un(f"{un} {forme}" if forme else un))
                    break
    return list(dict.fromkeys(trouve))[:2]


def _verre(texte: str, petillant: bool) -> tuple[str, str, bool]:
    r = regles()
    t = normaliser(texte)
    for v in r["verres"]:
        if t and v["re"].search(t):
            return v["id"], v["texte"], True
    id_ = r["verre_petillant"] if petillant else r["verre_defaut"]
    return id_, next(v["texte"] for v in r["verres"] if v["id"] == id_), False


def _couleur(utiles: list[tuple[dict, dict]], inconnus: bool) -> str | None:
    """La couleur la plus forte l'emporte, puis la plus grande quantité. Un ingrédient inconnu dans la recette : une couleur
    faible ne prouve plus rien, on n'en dit rien plutôt que de se tromper."""
    choix = [(r["couleur"][1], l.get("quantite") or 0, -i, r["couleur"][0]) for i, (l, r) in enumerate(utiles) if r.get("couleur")]
    force, _, _, dite = max(choix) if choix else (0, 0, 0, "almost colourless")
    if inconnus and force < 50:
        return None
    if any(r.get("cremeux") for _, r in utiles):
        if force >= 80:
            dite = "creamy light brown"
        elif force < 45:
            dite = "opaque creamy white"
        elif not dite.startswith("creamy"):
            dite = f"creamy {'' if 'pale' in dite else 'pastel '}{re.sub(r'^(cloudy|transparent|translucent|thick opaque|thick|very|deep|bright) ', '', dite)}"
    if any(r.get("petillant") for _, r in utiles) and "beer" not in dite:
        dite = f"sparkling {dite.removeprefix('transparent ')} with fine bubbles"
    if any(r.get("mousse") for _, r in utiles):
        dite += ", topped with a white foam"
    return dite


STYLE = "Dark warm brown background, visible brush strokes, rich colours, simple shapes, vintage cocktail book illustration."


def _avec_dessin(r: dict, categorie: str) -> dict:
    """Une liqueur porte le dessin de son fruit : `dessin`, sinon ce qu'on poserait sur la table (`voir`)."""
    return {**r, "dessin": r.get("dessin") or (r.get("voir") if categorie == "liqueurs" else None)}


def _dessin(r: dict) -> str:
    """Formulation A de l'essai du 28/12/2026 : petit dessin, mots tous justes ; un grand dessin faisait écrire « VOKA »."""
    return f" under a small painting of {r['dessin']}" if r.get("dessin") else ""


def _bouteilles(alcools: list[tuple[dict, dict, str]]) -> tuple[dict | None, list[dict]]:
    """La grande bouteille (l'alcool versé en plus grande quantité ; à égalité, le spiritueux, puis l'ordre de la recette) et les
    mignonnettes des autres, une par nom, les trois plus versées au plus, dans l'ordre de la recette."""
    rang = {"spiritueux": 0, "vins": 1, "liqueurs": 2}
    trouves = [(-(l.get("quantite") or 0) * CL_PAR_UNITE.get(l.get("unite") or "", 0), rang[c], i, r)
               for i, (l, r, c) in enumerate((l, _avec_dessin(r, c), c) for l, r, c in alcools) if c in rang and r.get("bouteille")]
    if not trouves:
        return None, []
    trouves.sort(key=lambda t: (not t[3].get("etiquette"), *t[:3]))
    grande, vus, petites = trouves[0], {trouves[0][3].get("etiquette")}, []
    for t in trouves[1:]:
        if t[3].get("etiquette") and t[3]["etiquette"] not in vus:
            vus.add(t[3]["etiquette"])
            petites.append(t)
    return grande[3], [t[3] for t in sorted(petites[:PETITES_MAX], key=lambda t: t[2])]


def _phrases(verre_id: str, verre: str, scene: str, grande: dict | None, petites: list[dict]) -> list[str]:
    """Phrases telles qu'essayées sur le PC : ne pas les retoucher sans un nouvel essai.
    Avec une étiquette, plus de « no text, no letters » : cela contredirait le mot demandé (essai du 28/12/2026)."""
    debut = f"Gouache painted illustration of one cocktail in {verre}"
    bouteille, etiquette = (grande["bouteille"], grande.get("etiquette")) if grande else (None, None)
    if etiquette and (petites or grande.get("dessin")):     # essais du 28/12/2026 : tous les mots justes, jusqu'à 4 bouteilles
        dites = [f"{debut}.", scene, f'Behind the glass, one large glass bottle of {bouteille} whose wide cream paper label reads "{etiquette}" '
                 f"in large bold black capital letters{_dessin(grande)}."]
        if petites:
            combien = ("one tiny miniature bottle", "two tiny miniature bottles", "three tiny miniature bottles")[len(petites) - 1]
            liste = ", ".join(f'a miniature of {r["bouteille"]} whose label reads "{r["etiquette"]}"{_dessin(r)}' for r in petites)
            dites.append(f"Beside the glass, {combien}, much smaller than the glass, with cream paper labels in bold black capital letters: {liste}.")
        return [*dites, "Exactly one cocktail glass, square composition. No people, no hands.", STYLE]
    if bouteille and etiquette and verre_id != "haut":      # formulation B : 10 étiquettes entières sur 10
        return [f"{debut} standing in front of one glass bottle of {bouteille}. The bottle faces the viewer and its wide cream paper label "
                f'is fully visible beside the glass, with the single word "{etiquette}" hand-painted in large bold black capital letters.',
                scene, "Exactly one cocktail glass, square composition. No people, no hands.", STYLE]
    if bouteille and etiquette:                             # verre haut : la B lui dessine un pied (2 sur 2), la A non
        return [f"{debut}.", scene, f'Behind the glass, one plain glass bottle of {bouteille} with a cream paper label that reads "{etiquette}" in capital letters.',
                "Exactly one cocktail glass, centred, square composition. No people, no hands.", STYLE]
    return [f"{debut}.", scene, f"Behind the glass, one plain glass bottle of {bouteille} with a blank label." if bouteille else "No bottle anywhere in the picture.",
            "Exactly one cocktail glass, centred, square composition. No people, no hands, no text, no letters, no logo.", STYLE]


def preparer(titre: str, lignes: list[dict], infos: dict, arbre: Arbre) -> Demande | None:
    """La demande pour une recette ; None si aucun ingrédient n'est connu (il n'y aurait rien à montrer).
    `lignes` : {ingredient, nom, quantite, unite, facultatif}."""
    connues = [(l, _regle(arbre, l["ingredient"])) for l in lignes if l["ingredient"] in arbre.noeuds]
    if not connues:
        return None
    noeud = lambda l: arbre.noeuds[l["ingredient"]]                                                        # noqa: E731
    utiles = [(l, r) for l, r in connues if not l["facultatif"]]
    inconnus = any(l["ingredient"] not in arbre.noeuds and not l["facultatif"] for l in lignes)
    petillant = any(r.get("petillant") for _, r in utiles)
    verre_id, verre, du_livre = _verre(infos.get("Verre", ""), petillant)
    couleur = _couleur(utiles, inconnus)
    # Ce qui se pose sur la table : fruits et herbes d'abord, dans l'ordre de la recette
    visibles = [(ORDRE.get(noeud(l).categorie, 9), i, r["voir"]) for i, (l, r) in enumerate(connues)
                if r.get("voir") and (not noeud(l).toujours_la or l["ingredient"] in PRESENTS)]
    for i, l in enumerate(lignes):              # « zeste d'orange » en ligne d'ingrédient : le fruit se pose aussi
        if l["ingredient"] in ("zeste", "rondelle"):
            visibles += [(ORDRE["garnitures"], i, f) for f in _fruits(l["nom"])]
        elif l["ingredient"] == "fruits-rouges" and _fruits(l["nom"]):      # « fraises » : des fraises, pas un mélange
            visibles = [v for v in visibles if v[1] != i] + [(0, i, _fruits(l["nom"])[0])]
    visibles += [(8, i, f) for i, f in enumerate(_fruits(infos.get("Déco", "")))]       # le fruit de la déco, s'il reste de la place
    elements = list(dict.fromkeys(v for _, _, v in sorted(visibles)))[:ELEMENTS_MAX]
    decore = deco(infos.get("Déco", "")) or deco(", ".join(l["nom"] or "" for l in lignes if l["ingredient"] in ("zeste", "rondelle", "cerise", "olive")))
    grande, petites = _bouteilles([(l, r, noeud(l).categorie) for l, r in utiles])
    if petites:
        elements = elements[:ELEMENTS_AVEC_PETITES]

    scene = []
    if couleur:
        scene.append(f"The drink inside the glass is {couleur}.")
    if decore:
        scene.append(f"Garnished with {' and '.join(decore)}.")
    if elements:
        scene.append(f"{'On' if petites else 'Around the glass on'} the table: {', '.join(elements)}.")
    p = _phrases(verre_id, verre, " ".join(scene), grande, petites)
    identite = {"nom": normaliser(titre), "ingredients": sorted({l["ingredient"] for l, _ in connues if not noeud(l).toujours_la}),
                "verre": verre_id, "deco": decore}
    empreinte = hashlib.sha256(json.dumps(identite, sort_keys=True).encode()).hexdigest()[:20]
    return Demande(" ".join(x for x in p if x), empreinte, couleur, verre_id, du_livre)
