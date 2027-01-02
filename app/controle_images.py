"""Le contrôle des images par l'IA qui voit (0.29.0) : Ollama du PC, modèle qwen2.5vl.

L'IA décrit ce qu'elle voit SANS connaître la recette ; c'est `juger` qui compare avec la phrase envoyée au peintre (gardée avec
l'image). La forme du verre n'est pas jugée : l'IA en confond trop (sonde du 27/12/2026). Elle peut aussi corriger une faute sans
le dire (« VODKKA » lu « VODKA ») : l'œil du propriétaire a le dernier mot.
"""
from __future__ import annotations

import base64
import json
import re
import time
import unicodedata
from io import BytesIO
from pathlib import Path

import httpx

from .images_pc import ADRESSE_GARDEE_S, ATTENTE_CONTACT_S, ErreurImage, LiaisonCoupee, PCAbsent, cadre_blanc

ATTENTE_REPONSE_S = 300
COULEURS = {"clear": "transparente", "white": "blanche", "yellow": "jaune", "orange": "orange", "amber": "ambrée", "pink": "rose",
            "red": "rouge", "purple": "violette", "blue": "bleue", "green": "verte", "brown": "brune", "black": "noire"}
SCHEMA = {"type": "object", "required": ["words", "bottles", "drink_color"], "properties": {
    "words": {"type": "array", "items": {"type": "string"}}, "bottles": {"type": "integer"},
    "drink_color": {"type": "string", "enum": list(COULEURS)}}}
# Phrases des sondes 3 (couleur) et 6 (mots, bouteilles), réunies en une seule question
QUESTION = ("Copy every word written anywhere in this picture, letter by letter, exactly as it is painted. Keep spelling mistakes, "
            "repeated letters and missing letters: do not correct them. Answer as JSON. words: the list of written words, empty if "
            "nothing is written. bottles: number of bottles. drink_color: main colour of the liquid inside the main cocktail glass, "
            "not of the garnish.")
# Mot de la phrase envoyée au peintre → couleurs acceptées. Large exprès : une image juste ne doit pas être refaite pour rien.
ACCEPTEES = [
    (r"colourless", "clear white yellow"), (r"\b(pale|sparkling)\b", "clear"), (r"\b(cloudy|creamy|white|foam)\b", "white"),
    (r"\b(red|reddish|ruby)\b", "red pink orange"), (r"\b(wine|purple)\b", "purple red pink black"), (r"\bviolet\b", "purple pink"),
    (r"\b(pink|raspberry|grapefruit)\b", "pink red orange"), (r"\b(orange|mango|peach)\b", "orange amber yellow"),
    (r"\b(amber|gold|golden|tea|beer)\b", "amber orange yellow brown"), (r"\b(yellow|lemon)\b", "yellow amber white"),
    (r"\b(green|lime)\b", "green yellow"), (r"\bblue\b", "blue green"), (r"\b(brown|coffee|cola|chocolate)\b", "brown black amber")]


def attendu(consigne: str) -> dict:
    """Ce qui a été demandé au peintre : mots des étiquettes, nombre de bouteilles, couleurs acceptées (None : rien n'en était dit)."""
    mots = re.findall(r'(?:reads|single word) "([^"]+)"', consigne)
    couleur = re.search(r"The drink inside the glass is ([^.]+)\.", consigne)
    trouvees = {c for motif, noms in ACCEPTEES if re.search(motif, couleur.group(1)) for c in noms.split()} if couleur else set()
    return {"mots": mots, "bouteilles": len(mots) if mots else (0 if "No bottle" in consigne else 1), "couleurs": trouvees or None}


def _lettres(texte: str) -> str:
    sans = "".join(c for c in unicodedata.normalize("NFD", texte) if unicodedata.category(c) != "Mn")
    return re.sub(r"[^A-Z0-9]", "", sans.upper())


def juger(consigne: str, vu: dict, cadre: bool) -> list[str]:
    """Les raisons de douter, en français ; liste vide : l'image est bonne.
    Une bouteille de plus quand on en demandait au moins deux n'est pas une raison (0.35.0) : avec une mignonnette, l'IA en compte
    presque toujours une de trop (316 des 355 images douteuses du 02/01/2027, les quatre regardées à l'œil étaient justes)."""
    a, raisons = attendu(consigne), []
    lu = _lettres(" ".join(vu["words"]))
    manque = [m for m in a["mots"] if _lettres(m) not in lu]
    if manque:
        raisons.append(f"étiquette mal écrite ou illisible : {', '.join(manque)}")
    if not a["mots"] and lu:
        raisons.append("du texte sur l'image")
    if vu["bottles"] != a["bouteilles"] and not (a["bouteilles"] >= 2 and vu["bottles"] == a["bouteilles"] + 1):
        raisons.append(f"{vu['bottles']} bouteille{'s' if vu['bottles'] > 1 else ''} au lieu de {a['bouteilles']}")
    if a["couleurs"] and vu["drink_color"] not in a["couleurs"]:
        raisons.append(f"boisson {COULEURS[vu['drink_color']]}")
    if cadre:
        raisons.append("cadre blanc")
    return raisons


def famille(raison: str) -> str:
    """Pour trier les images douteuses : « bouteille » (une de trop, et rien d'autre), sinon le défaut le plus gênant."""
    if re.fullmatch(r"(\d+) bouteilles? au lieu de (\d+)", raison):
        vues, voulues = map(int, re.findall(r"\d+", raison))
        return "bouteille" if vues == voulues + 1 else "autre"
    return "etiquette" if "étiquette" in raison else "couleur" if "boisson " in raison else "autre"


class Controleur:
    """Wi-Fi d'abord, câble si le Wi-Fi est injoignable. Mêmes erreurs que le peintre : PCAbsent (rien n'est parti), LiaisonCoupee."""

    def __init__(self, url: str, secours: str = "", modele: str = "", client: httpx.Client | None = None):
        self.adresses = [a.rstrip("/") for a in (url, secours) if a.strip()] if url.strip() else []
        self.modele, self._client = modele, client
        self._gardee: tuple[str, float] | None = None
        self.charge = False                     # le modèle occupe la carte graphique : à libérer avant de peindre

    @property
    def regle(self) -> bool:
        return bool(self.adresses and self.modele)

    def _appel(self, methode: str, url: str, attente: float, **kw) -> httpx.Response:
        delais = httpx.Timeout(attente, connect=ATTENTE_CONTACT_S)
        if self._client:
            return self._client.request(methode, url, timeout=delais, **kw)
        with httpx.Client() as c:
            return c.request(methode, url, timeout=delais, **kw)

    def contacter(self) -> str:
        if not self.regle:
            raise PCAbsent("L'IA de contrôle n'est pas réglée dans la stack.")
        if self._gardee and time.monotonic() - self._gardee[1] < ADRESSE_GARDEE_S:
            return self._gardee[0]
        for adresse in self.adresses:
            try:
                r = self._appel("GET", adresse + "/api/tags", 10)
            except httpx.TransportError:
                continue
            try:
                noms = {m["name"] for m in r.json()["models"]} if r.status_code == 200 else None
            except (ValueError, KeyError, TypeError):
                noms = None
            if noms is None:
                raise PCAbsent(f"L'IA du PC a répondu {r.status_code}, sans la liste de ses modèles.")
            if self.modele not in noms:
                raise PCAbsent(f"L'IA du PC n'a pas le modèle {self.modele} : sur le PC, lancer « ollama pull {self.modele} ».")
            self._gardee = (adresse, time.monotonic())
            return adresse
        raise PCAbsent("Le PC est éteint, ou son IA (Ollama) est arrêtée.")

    def regarder(self, chemin: Path) -> tuple[dict, bool]:
        """Ce que l'IA voit ({words, bottles, drink_color}), et si l'image a un cadre blanc (mesuré, sans IA)."""
        from PIL import Image
        try:
            with Image.open(chemin) as im:
                im = im.convert("RGB")
        except (OSError, ValueError) as e:
            raise ErreurImage("Le fichier de l'image est illisible.") from e
        tampon = BytesIO()
        im.save(tampon, "JPEG", quality=90)
        adresse = self.contacter()
        self.charge = True
        try:
            r = self._appel("POST", adresse + "/api/chat", ATTENTE_REPONSE_S, json={
                "model": self.modele, "stream": False, "format": SCHEMA, "options": {"temperature": 0}, "keep_alive": "2m",
                "messages": [{"role": "user", "content": QUESTION, "images": [base64.b64encode(tampon.getvalue()).decode()]}]})
        except httpx.TransportError as e:
            self._gardee = None
            raise LiaisonCoupee("L'IA du PC n'a pas répondu jusqu'au bout.") from e
        if r.status_code != 200:
            self._gardee = None
            raise ErreurImage(f"L'IA du PC a répondu {r.status_code}.")
        try:
            vu = json.loads(r.json()["message"]["content"])
            vu = {"words": [str(m) for m in vu["words"]], "bottles": int(vu["bottles"]), "drink_color": vu["drink_color"]}
            if vu["drink_color"] not in COULEURS:
                raise ValueError("couleur inconnue")
        except (KeyError, TypeError, ValueError) as e:
            raise ErreurImage("L'IA du PC a répondu, mais sans avis lisible.") from e
        return vu, cadre_blanc(im)

    def liberer(self) -> None:
        """Rend la carte graphique au peintre. Sans effet si le PC s'est tu : Ollama la rend seul après deux minutes."""
        if not self.charge:
            return
        self.charge = False
        try:
            self._appel("POST", self.contacter() + "/api/generate", 30, json={"model": self.modele, "keep_alive": 0})
        except (httpx.TransportError, ErreurImage):
            pass
