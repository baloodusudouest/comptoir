"""Qui est là ce soir (0.28.0) : les autres applis de la maison, lues pour l'ouverture d'une soirée, et carnet, où partent les
anecdotes validées. Tout passe par le jeton commun de la maison ; Immich, par sa clé de lecture. Une appli en panne ne bloque
rien : la soirée s'ouvre, et les présents s'ajoutent à la main.

- Registre (≥ 0.16.0)      GET /externe/presents            personnes en séjour aujourd'hui
- Douze points (≥ 1.57.0)  GET /externe/calendrier          soirées datées, leur heure et leurs invités (0.34.0 : présents de
                                                              deux heures avant l'heure prévue à 3 h du matin)
                                                              et, depuis sa 1.60, « en_cours » : une soirée se joue
- carnet (≥ 3.9)           GET /douze-points/personnes      prénom, nom et personne d'Immich de chaque fiche
- carnet (≥ 2.33)          POST /gazette/personnes/{id}/fiche/pepites   une anecdote, après validation au bar
- Immich                   GET /api/people/{id}/thumbnail   le portrait
"""
from __future__ import annotations

import io
import logging
import re
import threading
import time
from datetime import datetime, timedelta

import httpx
from PIL import Image

from .soiree import FIN_H

log = logging.getLogger("comptoir.presents")
UUID = re.compile(r"^[0-9a-fA-F-]{36}$")
IDENTIFIANT = re.compile(r"^[A-Za-z0-9_.:-]{1,80}$")
PERSONNES_S, PORTRAIT_S, ECHEC_S = 600, 6 * 3600, 120
AVANCE_H = 2                 # 0.34.0 : les invités de Douze points sont là deux heures avant l'heure prévue
ANNONCE_S = 24 * 3600        # une soirée est annoncée à l'écran la veille au plus tôt


def fenetre(date, heure) -> tuple[float, float, bool] | None:
    """(début, fin, heure connue) d'une soirée Douze points ; None : date illisible. De deux heures avant l'heure prévue à 3 h du
    matin (une soirée prévue après minuit finit à 3 h la même nuit). Sans heure : toute la journée, de 6 h à 6 h."""
    try:
        jour = datetime.strptime(str(date), "%Y-%m-%d")
    except ValueError:
        return None
    try:
        prevue = datetime.combine(jour, datetime.strptime(str(heure or ""), "%H:%M").time())
    except ValueError:
        return (jour + timedelta(hours=6)).timestamp(), (jour + timedelta(days=1, hours=6)).timestamp(), False
    nuit = datetime.combine((prevue - timedelta(hours=FIN_H)).date(), datetime.min.time())
    return (prevue - timedelta(hours=AVANCE_H)).timestamp(), (nuit + timedelta(days=1, hours=FIN_H)).timestamp(), True


class Panne(Exception):
    """Une appli ne répond pas, en une phrase pour l'écran. Jamais d'adresse ni de jeton dedans."""


class Maison:
    def __init__(self, cfg, jeton: str, client: httpx.Client | None = None, horloge=time.time):
        self.cfg, self.jeton, self.maintenant = cfg, jeton, horloge
        self.client = client or httpx.Client(timeout=5)
        self._personnes: tuple[float, dict[str, dict]] | None = None
        self._portraits: dict[str, tuple[float, bytes | None]] = {}
        self._verrou = threading.Lock()
        self._douze_vu = -1e9                   # la dernière fois que Douze points a dit « une soirée se joue »

    def relie(self, quoi: str) -> bool:
        return bool(getattr(self.cfg, f"{quoi}_url") and (self.cfg.immich_cle if quoi == "immich" else self.jeton))

    def _lire(self, nom: str, url: str, methode: str = "GET", **kw):
        try:
            r = self.client.request(methode, url, headers={"Authorization": f"Bearer {self.jeton}"}, **kw)
        except httpx.HTTPError as exc:
            raise Panne(f"{nom} ne répond pas ({exc.__class__.__name__}).") from None
        if r.status_code in (401, 403):
            raise Panne(f"{nom} refuse le jeton commun.")
        try:
            corps = r.json()
        except ValueError:
            corps = None
        if r.status_code >= 400:
            detail = corps.get("detail") if isinstance(corps, dict) else None
            raise Panne(f"{nom} : {detail}" if isinstance(detail, str) and r.status_code != 404 else f"{nom} a répondu {r.status_code}.")
        if not isinstance(corps, dict):
            raise Panne(f"{nom} ne connaît pas encore cette demande : mets-le à jour.")
        return corps

    # ------------------------------------------------------------ carnet
    def personnes(self) -> dict[str, dict]:
        """{personne_id: {personne_id, prenom, nom, immich_id}}, gardées dix minutes."""
        with self._verrou:
            if self._personnes and self.maintenant() - self._personnes[0] < PERSONNES_S:
                return self._personnes[1]
        res = {}
        for p in self._lire("carnet", f"{self.cfg.carnet_url}/douze-points/personnes").get("personnes") or []:
            if isinstance(p, dict) and IDENTIFIANT.match(str(p.get("personne_id") or "")):
                res[p["personne_id"]] = {"personne_id": p["personne_id"], "prenom": str(p.get("prenom") or p.get("nom") or "").strip(),
                                         "nom": str(p.get("nom") or p.get("prenom") or "").strip(), "immich_id": str(p.get("immich_id") or "")}
        with self._verrou:
            self._personnes = self.maintenant(), res
        return res

    def ajouter_pepite(self, personne_id: str, texte: str, rubrique: str) -> None:
        if not IDENTIFIANT.match(personne_id):
            raise Panne("Choisis la personne.")
        # « julien » : la source des pépites relues et validées par le propriétaire (carnet n'en connaît pas de propre à Comptoir)
        self._lire("carnet", f"{self.cfg.carnet_url}/gazette/personnes/{personne_id}/fiche/pepites", "POST",
                   json={"texte": texte, "rubrique": rubrique or "vrac", "source": "julien"})

    # ------------------------------------------------------------ une soirée Douze points se joue
    def soiree_douze_points(self) -> bool:
        """0.30.0 : le même PC dessine alors l'écran de la télé. Douze points muet : on garde sa dernière réponse dix minutes (il redémarre
        peut-être en pleine soirée), puis on n'attend plus."""
        if not self.relie("douze_points"):
            return False
        try:
            joue = self._lire("Douze points", f"{self.cfg.douze_points_url}/externe/calendrier").get("en_cours") is True
        except Panne:
            return self.maintenant() - self._douze_vu < 600
        self._douze_vu = self.maintenant() if joue else -1e9
        return joue

    def douze_points(self) -> dict:
        """0.34.0 : {invites, fin, a_l_heure, prochaine}. `invites` : ceux des soirées en cours ; `fin` : quand ils repartent (0 : pas
        de soirée en cours) ; `a_l_heure` : l'une d'elles a une heure, Comptoir peut s'ouvrir ; `prochaine` : {heure, des}, ou None."""
        t, invites, fin, a_l_heure, prochaine = self.maintenant(), [], 0.0, False, None
        for s in self._lire("Douze points", f"{self.cfg.douze_points_url}/externe/calendrier").get("soirees") or []:
            f = fenetre(s.get("date"), s.get("heure")) if isinstance(s, dict) else None
            if not f:
                continue
            if f[0] <= t < f[1]:
                invites += [i for i in s.get("invites") or [] if isinstance(i, dict)]
                fin, a_l_heure = max(fin, f[1]), a_l_heure or f[2]
            elif f[2] and t < f[0] <= t + ANNONCE_S and (not prochaine or f[0] < prochaine["des"]):
                prochaine = {"heure": f[0] + AVANCE_H * 3600, "des": f[0]}
        return {"invites": invites, "fin": fin, "a_l_heure": a_l_heure, "prochaine": prochaine}

    # ------------------------------------------------------------ les présents du jour
    def du_jour(self) -> tuple[list[dict], list[str]]:
        """(présents, pannes). Un présent : {personne_id, prenom, immich_id, source}."""
        trouves, pannes, fiches = [], [], {}
        if self.relie("carnet"):
            try:
                fiches = self.personnes()
            except Panne as exc:
                pannes.append(str(exc))
        if self.relie("registre"):
            try:
                trouves += [(p.get("personne_id"), p.get("nom"), "registre") for p in
                            self._lire("Registre", f"{self.cfg.registre_url}/externe/presents").get("presents") or [] if isinstance(p, dict)]
            except Panne as exc:
                pannes.append(str(exc))
        if self.relie("douze_points"):
            try:
                trouves += [(i.get("personne_id"), i.get("prenom"), "douze_points") for i in self.douze_points()["invites"]]
            except Panne as exc:
                pannes.append(str(exc))
        res = []
        for pid, nom, source in trouves:
            pid = str(pid or "")
            fiche = fiches.get(pid, {})
            nom = str(nom or "").strip()
            # sans fiche, le nom de famille ne se montre pas aux autres invités ; « Paul et Marie » reste entier
            prenom = fiche.get("prenom") or (nom if re.search(r"&| et ", nom) else nom.split(" ")[0])
            if prenom:
                res.append({"personne_id": pid if IDENTIFIANT.match(pid) else "", "prenom": prenom, "immich_id": fiche.get("immich_id", ""), "source": source})
        return res, pannes

    # ------------------------------------------------------------ portraits
    def portrait(self, immich_id: str) -> bytes | None:
        """Le visage, réduit et réécrit ; None s'il n'y en a pas. Un échec est oublié au bout de deux minutes."""
        if not self.relie("immich") or not UUID.match(immich_id or ""):
            return None
        with self._verrou:
            memo = self._portraits.get(immich_id)
            if memo and self.maintenant() - memo[0] < (PORTRAIT_S if memo[1] else ECHEC_S):
                return memo[1]
        image = None
        try:
            r = self.client.get(f"{self.cfg.immich_url}/api/people/{immich_id}/thumbnail", headers={"x-api-key": self.cfg.immich_cle})
            if r.status_code == 200:
                with Image.open(io.BytesIO(r.content), formats=("JPEG", "PNG", "WEBP")) as im:
                    im = im.convert("RGB")
                    im.thumbnail((360, 360))
                    tampon = io.BytesIO()
                    im.save(tampon, "WEBP", quality=82)
                    image = tampon.getvalue()
        except (httpx.HTTPError, OSError, ValueError, Image.DecompressionBombError) as exc:
            log.warning("portrait illisible (%s)", exc.__class__.__name__)
        with self._verrou:
            self._portraits[immich_id] = self.maintenant(), image
        return image

    # ------------------------------------------------------------ « Vérifier » (Connexion)
    def essai(self, quoi: str) -> tuple[bool, str]:
        try:
            if quoi == "carnet":
                self._personnes = None
                return True, f"carnet répond : {len(self.personnes())} personnes."
            if quoi == "registre":
                n = len(self._lire("Registre", f"{self.cfg.registre_url}/externe/presents").get("presents") or [])
                return True, f"Registre répond : {n} personne{'s' if n > 1 else ''} à la maison aujourd'hui."
            if quoi == "douze_points":
                n = len(self._lire("Douze points", f"{self.cfg.douze_points_url}/externe/calendrier").get("soirees") or [])
                return True, f"Douze points répond : {n} soirée{'s' if n > 1 else ''}."
            r = self.client.get(f"{self.cfg.immich_url}/api/people", params={"size": 1}, headers={"x-api-key": self.cfg.immich_cle})
            return (True, "Immich répond et accepte la clé.") if r.status_code == 200 else (False, f"Immich a répondu {r.status_code}.")
        except Panne as exc:
            return False, str(exc)
