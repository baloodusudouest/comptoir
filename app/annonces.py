"""Annonces à Home Assistant (0.26.0) : une commande d'invité devient une notification, retirée quand elle est réglée.

Comptoir n'a aucun jeton de Home Assistant : il appelle un webhook du réseau local (paquet HA medias/comptoir.yaml), dont
l'identifiant est COMPTOIR_HA_CLE. Un seul fil envoie, dans l'ordre : un retrait ne double jamais sa commande. Un échec est
écrit dans les logs, jamais montré à l'invité : la commande est déjà au bar.

    {"type": "comptoir", "contrat": 1, "quoi": "commande", "id": 12, "cocktail": "…", "prenom": "…", "prix": "…"}
    {"type": "comptoir", "contrat": 1, "quoi": "retirer", "ids": [12]}
"""
from __future__ import annotations

import logging
import time
from concurrent.futures import ThreadPoolExecutor

import httpx

log = logging.getLogger("comptoir.annonces")
DELAI_S = 4
ESSAIS = 3
SANS_MODELE = str.maketrans("{}", "()")       # un prénom écrit par un invité ne doit jamais devenir un modèle de Home Assistant


class Annonces:
    def __init__(self, url: str, cle: str, client: httpx.Client | None = None, dormir=time.sleep):
        self.url, self.cle, self.dormir = url.rstrip("/"), cle, dormir
        self.client = client or httpx.Client(timeout=DELAI_S)
        self.fil = ThreadPoolExecutor(max_workers=1, thread_name_prefix="annonces")

    @property
    def relie(self) -> bool:
        return bool(self.url and self.cle)

    def commande(self, id_: int, cocktail: str, prenom: str, prix: str) -> None:
        self._mettre({"quoi": "commande", "id": id_, "cocktail": cocktail.translate(SANS_MODELE),
                      "prenom": prenom.translate(SANS_MODELE), "prix": prix.translate(SANS_MODELE)})

    def retirer(self, ids: list[int]) -> None:
        if ids:
            self._mettre({"quoi": "retirer", "ids": ids})

    def _mettre(self, corps: dict) -> None:
        if self.relie:
            self.fil.submit(self._envoyer, {"type": "comptoir", "contrat": 1, **corps})

    def _envoyer(self, corps: dict) -> bool:
        for n in range(ESSAIS):
            if n:
                self.dormir(2)
            try:
                if self.client.post(f"{self.url}/api/webhook/{self.cle}", json=corps).status_code < 400:
                    return True
                raison = "refus"
            except httpx.HTTPError as exc:
                raison = exc.__class__.__name__            # jamais le message : il porte l'adresse, donc la clé
        log.warning("Home Assistant n'a pas reçu l'annonce « %s » (%s)", corps["quoi"], raison)
        return False

    def essai(self) -> tuple[bool, str]:
        """Home Assistant répond-il ? Rien n'est envoyé au webhook : HA répond 200 même à un identifiant inconnu."""
        r = self.client.get(f"{self.url}/manifest.json")
        if r.status_code != 200:
            return False, f"Home Assistant a répondu {r.status_code}."
        return True, "Home Assistant répond. Pour vérifier la clé, passe une commande d'essai avec le lien des invités."

    def arreter(self) -> None:
        self.fil.shutdown(wait=False, cancel_futures=True)
