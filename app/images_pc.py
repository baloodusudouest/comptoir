"""Le moteur d'images du PC (sd-server de stable-diffusion.cpp, 0.14.0) et la fabrication d'une illustration sur un clic.

Le PC reçoit une phrase en anglais (voir illustration.py), jamais le livre ni sa photo, et rend une image. Adresse par le Wi-Fi
d'abord ; le câble seulement si le Wi-Fi ne répond pas. Une demande partie ne part jamais deux fois : seule la prise de contact
choisit l'adresse.
"""
from __future__ import annotations

import base64
import binascii
import logging
import random
import threading
import time
from collections import deque
from io import BytesIO
from pathlib import Path

import httpx

from .illustration import VERSION_REGLES, Demande

log = logging.getLogger("comptoir.images")
COTE, ETAPES = 768, 8               # essais du 27/12/2026 : 37 s par image, sans perte visible face au 1024 px
ATTENTE_CONTACT_S = 3
ATTENTE_IMAGE_S = 300               # modèle à charger et carte occupée compris ; au-delà, le PC est considéré comme bloqué
ADRESSE_GARDEE_S = 300
OCTETS_MAX = 30 * 1024 * 1024
FILE_MAX = 20


class ErreurImage(Exception):
    """Message pour l'écran, en français, sans adresse ni clé."""


class MoteurPC:
    def __init__(self, url: str, secours: str = "", cle: str = "", client: httpx.Client | None = None):
        self.adresses = [a.rstrip("/") for a in (url, secours) if a.strip()] if url.strip() else []
        self.cle, self._client = cle, client
        self._gardee: tuple[str, float] | None = None

    @property
    def regle(self) -> bool:
        return bool(self.adresses)

    def _demander(self, methode: str, adresse: str, chemin: str, attente: float, **kw) -> httpx.Response:
        entetes = {"Authorization": f"Bearer {self.cle}"} if self.cle else {}
        delais = httpx.Timeout(attente, connect=ATTENTE_CONTACT_S)
        if self._client:
            return self._client.request(methode, adresse + chemin, headers=entetes, timeout=delais, **kw)
        with httpx.Client() as c:
            return c.request(methode, adresse + chemin, headers=entetes, timeout=delais, **kw)

    def contacter(self) -> str:
        """L'adresse qui répond, gardée 5 minutes. Seul un PC injoignable fait essayer la suivante ; un refus, non."""
        if not self.regle:
            raise ErreurImage("Le moteur d'images du PC n'est pas réglé dans la stack.")
        if self._gardee and time.monotonic() - self._gardee[1] < ADRESSE_GARDEE_S:
            return self._gardee[0]
        for adresse in self.adresses:
            try:
                r = self._demander("GET", adresse, "/v1/models", 10)
            except httpx.TransportError:
                continue
            if r.status_code in (401, 403):
                raise ErreurImage("Le PC refuse la clé des images : elle doit être la même sur le PC et dans la stack.")
            if r.status_code != 200:
                raise ErreurImage(f"Le moteur d'images du PC a répondu {r.status_code}.")
            self._gardee = (adresse, time.monotonic())
            return adresse
        raise ErreurImage("Le PC est éteint, ou son moteur d'images est arrêté.")

    def image(self, consigne: str, graine: int) -> bytes:
        adresse = self.contacter()
        try:
            r = self._demander("POST", adresse, "/sdapi/v1/txt2img", ATTENTE_IMAGE_S, json={
                "prompt": consigne, "width": COTE, "height": COTE, "steps": ETAPES, "cfg_scale": 1.0, "seed": graine, "batch_size": 1})
        except httpx.TimeoutException as e:
            self._gardee = None
            raise ErreurImage("Le PC n'a pas rendu l'image en 5 minutes.") from e
        except httpx.TransportError as e:
            self._gardee = None
            raise ErreurImage("Le PC a coupé la liaison pendant la fabrication.") from e
        if r.status_code in (401, 403):
            self._gardee = None
            raise ErreurImage("Le PC refuse la clé des images : elle doit être la même sur le PC et dans la stack.")
        if r.status_code != 200:
            raise ErreurImage(f"Le moteur d'images du PC a répondu {r.status_code}.")
        try:
            brut = r.json()["images"][0]
            if len(brut) > OCTETS_MAX:
                raise ValueError("image trop lourde")
            return base64.b64decode(brut.split(",", 1)[-1], validate=True)
        except (KeyError, IndexError, TypeError, ValueError, AttributeError, binascii.Error) as e:
            raise ErreurImage("Le PC a répondu, mais sans image lisible.") from e


def cadre_blanc(im) -> bool:
    """Le moteur pose parfois la peinture sur une feuille blanche : vrai si 3 coins sur 4 sont presque blancs (18 cadres vus sur
    18, aucune fausse alerte sur 50 peintures d'essai)."""
    x, y = im.width - 6, im.height - 6
    return sum(min(im.getpixel(p)) > 200 for p in ((5, 5), (x, 5), (5, y), (x, y))) >= 3


def ouvrir(octets: bytes):
    from PIL import Image
    try:
        im = Image.open(BytesIO(octets))
        if im.width * im.height > 4096 * 4096:
            raise ValueError("trop grande")
        return im.convert("RGB")
    except Exception as e:                      # noqa: BLE001 — Pillow lève de tout sur une image abîmée
        raise ErreurImage("Le PC a répondu, mais l'image est illisible.") from e


class Illustrateur:
    """Une image à la fois, dans l'ordre des clics. La file vit en mémoire : un redémarrage l'oublie, il suffit de recliquer
    (la file de nuit, elle, sera en base)."""

    def __init__(self, base, dossier: Path, moteur: MoteurPC, noter=None, maintenant=None, relire=None):
        self.base, self.dossier, self.moteur, self.noter, self.maintenant = base, dossier, moteur, noter, maintenant
        self.relire = relire                    # recette_id → Demande actuelle : la recette a pu changer pendant la fabrication
        self._verrou = threading.Lock()
        self._file: deque[tuple[int, Demande, str]] = deque()
        self._etats: dict[int, dict] = {}       # recette → {etat: attente|en_cours|erreur, message}
        self._fil: threading.Thread | None = None
        self._courante: dict | None = None      # {id, titre, debut} de l'image que le PC peint

    def file(self) -> dict:
        """L'image en cours et celles qui attendent, dans l'ordre (Cocktails › Images)."""
        with self._verrou:
            c = self._courante
            return {"en_cours": {"id": c["id"], "titre": c["titre"], "secondes": round(time.monotonic() - c["debut"])} if c else None,
                    "attente": [{"id": i, "titre": t} for i, _, t in self._file]}

    def etat(self, recette_id: int) -> dict | None:
        with self._verrou:
            e = self._etats.get(recette_id)
            return dict(e) if e else None

    def oublier(self, recette_id: int) -> None:
        with self._verrou:
            if self._etats.get(recette_id, {}).get("etat") == "erreur":
                del self._etats[recette_id]

    def demander(self, recette_id: int, demande: Demande, titre: str) -> None:
        with self._verrou:
            if self._etats.get(recette_id, {}).get("etat") in ("attente", "en_cours"):
                return                          # double clic : une seule image
            if len(self._file) >= FILE_MAX:
                raise ErreurImage("Vingt images attendent déjà : réessaie un peu plus tard.")
            seule = not any(e["etat"] in ("attente", "en_cours") for e in self._etats.values())
            self._file.append((recette_id, demande, titre))
            self._etats[recette_id] = {"etat": "en_cours" if seule else "attente", "message": ""}   # « attente » : une autre passe avant
            if self._fil is None or not self._fil.is_alive():
                self._fil = threading.Thread(target=self._boucle, name="comptoir-images", daemon=True)
                self._fil.start()

    def attendre(self, secondes: float = 30) -> None:
        """Pour les tests : jusqu'à la fin de la file."""
        fil = self._fil
        if fil:
            fil.join(secondes)

    def _boucle(self) -> None:
        while True:
            with self._verrou:
                if not self._file:
                    self._fil = None
                    return
                recette_id, demande, titre = self._file.popleft()
                self._etats[recette_id] = {"etat": "en_cours", "message": ""}
                debut = time.monotonic()
                self._courante = {"id": recette_id, "titre": titre, "debut": debut}
            nom = None
            try:
                nom = self.fabriquer(recette_id, demande, titre)
                fini = None
            except ErreurImage as e:
                fini = {"etat": "erreur", "message": str(e)}
            except Exception:                   # noqa: BLE001 — la file ne meurt pas d'une image ratée
                log.exception("illustration en échec")
                fini = {"etat": "erreur", "message": "L'image n'a pas pu être enregistrée."}
            try:
                self.base.ecrire("INSERT INTO image_traitee (recette_id, titre, nom, message, secondes, le) VALUES (?, ?, ?, ?, ?, ?)",
                                 recette_id, titre, nom, fini["message"] if fini else "", round(time.monotonic() - debut, 1), time.time())
            except Exception:                   # noqa: BLE001 — l'historique ne doit jamais arrêter la file
                log.exception("historique des images non écrit")
            with self._verrou:
                self._courante = None
                if fini:
                    self._etats[recette_id] = fini
                else:
                    self._etats.pop(recette_id, None)

    def fabriquer(self, recette_id: int, demande: Demande, titre: str) -> str:
        debut = time.monotonic()
        for essai in range(2):                  # un cadre blanc : un second tirage, puis on garde ce qu'on a
            graine = random.randrange(1, 2**31)
            im = ouvrir(self.moteur.image(demande.consigne, graine))
            if not cadre_blanc(im):
                break
        nom = f"{demande.empreinte}-{graine}"
        chemin = self.dossier / f"{nom}.webp"
        partiel = chemin.with_suffix(".partiel")
        im.save(partiel, "WEBP", quality=82)
        partiel.replace(chemin)
        ancienne = self.base.un("SELECT nom FROM illustration WHERE empreinte = ?", demande.empreinte)
        with self.base.transaction() as cnx:
            cnx.execute("INSERT OR REPLACE INTO illustration (empreinte, nom, consigne, regles, secondes, faite_le) VALUES (?, ?, ?, ?, ?, ?)",
                        (demande.empreinte, nom, demande.consigne, VERSION_REGLES, round(time.monotonic() - debut, 1), self.maintenant()))
            if ancienne:                        # la même illustration sert parfois à deux recettes identiques
                cnx.execute("UPDATE recette SET illustration = ? WHERE illustration = ?", (nom, ancienne["nom"]))
        if ancienne and ancienne["nom"] != nom:
            (self.dossier / f"{ancienne['nom']}.webp").unlink(missing_ok=True)
        actuelle = self.relire(recette_id) if self.relire else demande
        if actuelle is None or actuelle.empreinte != demande.empreinte:
            raise ErreurImage("La recette a changé pendant la fabrication : relance l'image.")
        self.base.ecrire("UPDATE recette SET illustration = ? WHERE id = ?", nom, recette_id)
        if self.noter:
            self.noter("illustration", f"« {titre} » : image fabriquée par le PC.", "ecran", service="images")
        return nom
