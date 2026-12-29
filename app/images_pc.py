"""Le moteur d'images du PC (sd-server de stable-diffusion.cpp, 0.14.0) et la fabrication d'une illustration sur un clic.

Le PC reçoit une phrase en anglais (voir illustration.py), jamais le livre ni sa photo, et rend une image. Adresse par le Wi-Fi
d'abord ; le câble seulement si le Wi-Fi ne répond pas. Une demande partie ne part jamais deux fois : seule la prise de contact
choisit l'adresse.
"""
from __future__ import annotations

import base64
import binascii
import json
import logging
import random
import threading
import time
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
ATTENTE_CARTE_S = 75                # le moteur rend la carte graphique après 60 s : l'IA de contrôle attend ce moment
REESSAI_S = 300                     # file en pause : nouvel essai du PC toutes les 5 minutes


class ErreurImage(Exception):
    """Message pour l'écran, en français, sans adresse ni clé."""


class PCAbsent(ErreurImage):
    """Rien n'est parti : PC éteint, moteur arrêté ou clé refusée."""


class LiaisonCoupee(ErreurImage):
    """Partie, mais le PC s'est tu avant la fin."""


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
            raise PCAbsent("Le moteur d'images du PC n'est pas réglé dans la stack.")
        if self._gardee and time.monotonic() - self._gardee[1] < ADRESSE_GARDEE_S:
            return self._gardee[0]
        for adresse in self.adresses:
            try:
                r = self._demander("GET", adresse, "/v1/models", 10)
            except httpx.TransportError:
                continue
            if r.status_code in (401, 403):
                raise PCAbsent("Le PC refuse la clé des images : elle doit être la même sur le PC et dans la stack.")
            if r.status_code != 200:
                raise PCAbsent(f"Le moteur d'images du PC a répondu {r.status_code}.")
            self._gardee = (adresse, time.monotonic())
            return adresse
        raise PCAbsent("Le PC est éteint, ou son moteur d'images est arrêté.")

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
            raise LiaisonCoupee("Le PC a coupé la liaison pendant la fabrication.") from e
        if r.status_code in (401, 403):
            self._gardee = None
            raise PCAbsent("Le PC refuse la clé des images : elle doit être la même sur le PC et dans la stack.")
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


PAUSE_SOIREE = "Une soirée Douze points se joue : l'IA du PC attend la fin, pour ne pas faire saccader la télé."
SOIREE_S = 60.0


class Illustrateur:
    """Une image à la fois. La file est en base (`image_file`, 0.17.0) : un redémarrage la reprend, l'image en cours comprise.
    Une demande faite depuis une fiche passe avant les lots. PC absent : une demande seule échoue aussitôt avec un message ;
    un lot, lui, attend le PC (nouvel essai toutes les 5 minutes, ou dès qu'une autre image est demandée)."""

    def __init__(self, base, dossier: Path, moteur: MoteurPC, noter=None, maintenant=None, relire=None, controleur=None, occupe=None):
        self.occupe = occupe or (lambda: False)  # 0.30.0 : une soirée Douze points se joue, le PC est à la télé
        self.controleur = controleur            # 0.29.0 : l'IA qui regarde les images (controle_images.py)
        self.base, self.dossier, self.moteur, self.noter, self.maintenant = base, dossier, moteur, noter, maintenant
        self.relire = relire                    # recette_id → Demande actuelle : la recette a pu changer pendant la fabrication
        self._verrou = threading.RLock()
        self._reveil = threading.Event()
        self._arret = False
        self._fil: threading.Thread | None = None
        self._courante: dict | None = None      # {id, titre, debut} de l'image que le PC peint
        self._erreurs: dict[int, str] = {}      # recette → message de la dernière demande ratée
        self._coupures: dict[int, int] = {}     # recette → liaisons coupées : trois, et elle est comptée ratée
        self._suite = 0                         # images de lot ratées d'affilée
        self._controle: dict | None = None      # {id, titre, debut} de l'image que l'IA regarde
        self._phase = ""                        # « controle » ou « suite » : finir l'un avant l'autre, la carte change de modèle à chaque fois
        self._fin_image = -ATTENTE_CARTE_S * 2.0
        self._delai = REESSAI_S
        self.pause = ""                         # pourquoi la file attend ; vide : elle avance

    # ------------------------------------------------------------ ce que les écrans montrent
    def file(self, maximum: int = 100) -> dict:
        """L'image en cours et celles qui attendent, dans l'ordre (Cocktails › Images)."""
        with self._verrou:
            c = self._courante
            attente = self.base.lire("""SELECT r.id, r.titre FROM image_file f JOIN recette r ON r.id = f.recette_id
                                        WHERE f.recette_id != ? ORDER BY f.lot, f.suite, f.id LIMIT ?""", c["id"] if c else -1, maximum)
            total = self.base.un("SELECT count(*) AS n FROM image_file WHERE recette_id != ?", c["id"] if c else -1)["n"]
            v = self._controle
            voir = self.base.un("SELECT count(*) AS n FROM controle_file WHERE nom != ?", v["nom"] if v else "")["n"]
            dire = lambda x: {"id": x["id"], "titre": x["titre"], "secondes": round(time.monotonic() - x["debut"])} if x else None   # noqa: E731
            return {"en_cours": dire(c), "attente": attente, "attente_total": total, "pause": self.pause if total or voir else "",
                    "controle": {"en_cours": dire(v), "attente": voir}}

    def etat(self, recette_id: int) -> dict | None:
        with self._verrou:
            if self._courante and self._courante["id"] == recette_id:
                return {"etat": "en_cours", "message": ""}
            premiere = self.base.un("SELECT recette_id FROM image_file ORDER BY lot, suite, id LIMIT 1")
            if premiere and self.base.un("SELECT 1 FROM image_file WHERE recette_id = ?", recette_id):
                if not self._courante and not self.pause and premiere["recette_id"] == recette_id:
                    return {"etat": "en_cours", "message": ""}               # elle part à l'instant
                return {"etat": "attente", "message": self.pause}
            if recette_id in self._erreurs:
                return {"etat": "erreur", "message": self._erreurs[recette_id]}
            return None

    def oublier(self, recette_id: int) -> None:
        with self._verrou:
            self._erreurs.pop(recette_id, None)

    # ------------------------------------------------------------ demander, vider
    def demander(self, recettes: list[int], lot: bool = False, suite: bool = False) -> int:
        """Ajoute à la file ; rend le nombre de nouvelles demandes. Une recette n'y est qu'une fois (double clic)."""
        with self._verrou:
            avant = {x["recette_id"] for x in self.base.lire("SELECT recette_id FROM image_file")}
            nouvelles = [r for r in dict.fromkeys(recettes) if r not in avant]
            with self.base.transaction() as cnx:
                cnx.executemany("INSERT INTO image_file (recette_id, lot) VALUES (?, ?)", [(r, int(lot)) for r in nouvelles])
                cnx.executemany("UPDATE image_file SET suite = ? WHERE recette_id = ?", [(int(suite), r) for r in nouvelles])
                if not lot:                     # déjà dans un lot : elle passe devant
                    cnx.executemany("UPDATE image_file SET lot = 0 WHERE recette_id = ?", [(r,) for r in recettes])
            for r in recettes:
                self._erreurs.pop(r, None)
                self._coupures.pop(r, None)
            self.reprendre()
        return len(nouvelles)

    def controler(self, noms: list[str]) -> int:
        """Images à montrer à l'IA ; rend le nombre de nouvelles demandes."""
        with self._verrou:
            avant = {x["nom"] for x in self.base.lire("SELECT nom FROM controle_file")}
            nouvelles = [n for n in dict.fromkeys(noms) if n not in avant]
            with self.base.transaction() as cnx:
                cnx.executemany("INSERT INTO controle_file (nom) VALUES (?)", [(n,) for n in nouvelles])
            self.reprendre()
        return len(nouvelles)

    def vider(self) -> int:
        """Oublie ce qui attend, contrôles compris ; l'image en cours va au bout."""
        with self._verrou:
            c = self._courante["id"] if self._courante else -1
            n = self.base.un("SELECT count(*) AS n FROM image_file WHERE recette_id != ?", c)["n"]
            self.base.ecrire("DELETE FROM image_file WHERE recette_id != ?", c)
            v = self._controle["nom"] if self._controle else ""
            n += self.base.un("SELECT count(*) AS n FROM controle_file WHERE nom != ?", v)["n"]
            self.base.ecrire("DELETE FROM controle_file WHERE nom != ?", v)
            self.pause = ""
            self._suite = 0
        self._reveil.set()
        return n

    def reprendre(self) -> None:
        """Au démarrage et après chaque demande : la file avance s'il y a de quoi faire."""
        with self._verrou:
            peindre = self.moteur.regle and self.base.un("SELECT 1 FROM image_file LIMIT 1")
            if self._arret or not (peindre or self._a_controler()):
                return
            self._reveil.set()                  # en pause : nouvel essai tout de suite
            if self._fil is None or not self._fil.is_alive():
                self._fil = threading.Thread(target=self._boucle, name="comptoir-images", daemon=True)
                self._fil.start()

    def arreter(self) -> None:
        self._arret = True
        self._reveil.set()
        if self._fil:
            self._fil.join(2)                   # image en cours : elle reste dans la file et sera refaite au démarrage

    def attendre(self, secondes: float = 30) -> None:
        """Pour les tests : jusqu'à la fin de la file."""
        fil = self._fil
        if fil:
            fil.join(secondes)

    # ------------------------------------------------------------ le fil
    def _a_controler(self) -> bool:
        return bool(self.controleur and self.controleur.regle and self.base.un("SELECT 1 FROM controle_file LIMIT 1"))

    def _mettre_en_pause(self, message: str, delai: float | None = None) -> str:
        """Sous le verrou : une demande qui arrive juste après réveille bien la file."""
        self._delai = REESSAI_S if delai is None else delai
        self.pause = message
        self._reveil.clear()
        return message

    def _attendre_le_pc(self) -> None:
        self._reveil.wait(self._delai)
        with self._verrou:
            self.pause = ""

    def _boucle(self) -> None:
        while not self._arret:
            try:
                attendre = self._une()
            except Exception:                   # noqa: BLE001 — base fermée ou pleine : on n'insiste pas, le démarrage reprendra
                if not self._arret:
                    log.exception("file d'images arrêtée")
                with self._verrou:
                    self._courante, self._controle, self._fil = None, None, None
                return
            if attendre is None:
                return
            if attendre:
                self._attendre_le_pc()

    def _une(self) -> str | None:
        """La prochaine image. Rend None quand la file est vide, un message quand elle doit attendre le PC, sinon ""."""
        if self.occupe():                       # hors du verrou : c'est une question à une autre appli
            with self._verrou:
                if self._a_controler() or self.moteur.regle and self.base.un("SELECT 1 FROM image_file LIMIT 1"):
                    return self._mettre_en_pause(PAUSE_SOIREE, SOIREE_S)
        with self._verrou:
            t = self.base.un("""SELECT f.recette_id, f.lot, f.suite, r.titre, r.illustration FROM image_file f
                                JOIN recette r ON r.id = f.recette_id ORDER BY f.lot, f.suite, f.id LIMIT 1""") if self.moteur.regle else None
            voir = self._a_controler()
            if t and not t["suite"]:
                self._phase = ""
            elif t and voir:                    # les images à refaire attendent la fin des contrôles, puis partent toutes ensemble
                self._phase = self._phase or "controle"
            else:
                self._phase = "suite" if t else "controle" if voir else ""
            if self._phase == "controle":
                reste = self._fin_image + ATTENTE_CARTE_S - time.monotonic()
                if reste > 0:
                    return self._mettre_en_pause("Le contrôle commence dans une minute, quand la carte graphique est libre.", reste)
        if self._phase == "controle":
            return self._regarder()
        if self.controleur:
            self.controleur.liberer()
        with self._verrou:
            if not t:
                if self.base.un("SELECT 1 FROM image_file LIMIT 1") and self.moteur.regle or self._a_controler():
                    return ""                   # une demande est arrivée pendant ce temps
                self._fil = None
                return None
            if not self.base.un("SELECT 1 FROM image_file WHERE recette_id = ?", t["recette_id"]):
                return ""                       # la file vient d'être vidée
            debut = time.monotonic()
            rid, titre = t["recette_id"], t["titre"]
            self._courante = {"id": rid, "titre": titre, "debut": debut}
        nom, message, pause = None, "", ""
        try:
            demande = self.relire(rid)
            if demande is None:
                raise ErreurImage("Aucun ingrédient de cette recette n'est reconnu : corrige-la d'abord.")
            if t["lot"] and not t["illustration"] and not t["suite"] and self._relier(rid, demande.empreinte):
                with self._verrou:              # même cocktail dans deux livres : une seule peinture
                    self._courante = None
                    self.base.ecrire("DELETE FROM image_file WHERE recette_id = ?", rid)
                return ""
            nom = self.fabriquer(rid, demande, titre, bool(t["lot"]), bool(t["suite"]))
        except PCAbsent as e:
            message = str(e)
            pause = message if t["lot"] else ""
        except LiaisonCoupee as e:
            message = str(e)
            if t["lot"]:
                self._coupures[rid] = self._coupures.get(rid, 0) + 1
                if self._coupures[rid] < 3:
                    pause = message
        except ErreurImage as e:
            message = str(e)
        except Exception:                       # noqa: BLE001 — la file ne meurt pas d'une image ratée
            if self._arret:
                raise
            log.exception("illustration en échec")
            message = "L'image n'a pas pu être enregistrée."
        with self._verrou:
            if self._arret and nom is None:
                return None                     # l'arrêt a coupé la fabrication : elle reste dans la file
            self._courante = None
            if not pause:                       # le PC a travaillé : sa carte est prise encore une minute
                self._fin_image = time.monotonic()
            if pause:
                return self._mettre_en_pause(pause)    # elle reste en tête de la file
            self.base.ecrire("INSERT INTO image_traitee (recette_id, titre, nom, message, secondes, le) VALUES (?, ?, ?, ?, ?, ?)",
                             rid, titre, nom, message, round(time.monotonic() - debut, 1), time.time())
            self.base.ecrire("DELETE FROM image_file WHERE recette_id = ?", rid)
            self._coupures.pop(rid, None)
            if message:
                self._erreurs[rid] = message
            if not t["lot"]:
                return ""
            self._suite = self._suite + 1 if message else 0
            if self._suite >= 3 and self.base.un("SELECT 1 FROM image_file WHERE lot = 1 LIMIT 1"):
                self._suite = 0                 # un moteur en panne ne doit pas user toute la file
                return self._mettre_en_pause("Trois images de suite ont raté : la file fait une pause de quelques minutes.")
            return ""

    def _relier(self, recette_id: int, empreinte: str) -> bool:
        i = self.base.un("SELECT nom FROM illustration WHERE empreinte = ? AND controle IN ('', 'bonne', 'gardee')", empreinte)
        if i:
            self.base.ecrire("UPDATE recette SET illustration = ? WHERE id = ?", i["nom"], recette_id)
        return bool(i)

    def _regarder(self) -> str:
        """0.29.0 : montre la prochaine image à l'IA. Bonne : rien ne bouge. Douteuse : refaite une fois ; encore douteuse, elle est
        cachée et attend une réponse dans À traiter (en attendant : la photo du livre, ou l'initiale)."""
        with self._verrou:
            f = self.base.un("SELECT nom FROM controle_file ORDER BY id LIMIT 1")
            if not f:
                return ""
            nom = f["nom"]
            i = self.base.un("SELECT * FROM illustration WHERE nom = ?", nom)
            montrees = self.base.lire("SELECT id, titre FROM recette WHERE illustration = ? ORDER BY id", nom)
            if not i or not montrees:           # refaite ou retirée depuis
                self.base.ecrire("DELETE FROM controle_file WHERE nom = ?", nom)
                return ""
            self._controle = {**montrees[0], "nom": nom, "debut": time.monotonic()}
        from .controle_images import juger
        raisons, pause, rate = None, "", False
        try:
            raisons = juger(i["consigne"], *self.controleur.regarder(self.dossier / f"{nom}.webp"))
        except PCAbsent as e:
            pause = str(e)
        except LiaisonCoupee as e:
            self._coupures[-1] = self._coupures.get(-1, 0) + 1
            rate = self._coupures[-1] >= 3
            pause = "" if rate else str(e)
        except ErreurImage:
            rate = True
        except Exception:                       # noqa: BLE001 — la file ne meurt pas d'un contrôle raté
            if self._arret:
                raise
            log.exception("contrôle en échec")
            rate = True
        with self._verrou:
            self._controle = None
            if self._arret and raisons is None:
                return ""                       # reste dans la file
            if pause:
                return self._mettre_en_pause(pause)
            self._coupures.pop(-1, None)
            self.base.ecrire("DELETE FROM controle_file WHERE nom = ?", nom)
            if rate:                            # sans avis : l'image reste « à contrôler »
                self._suite += 1
                if self._suite >= 3 and self._a_controler():
                    self._suite = 0
                    return self._mettre_en_pause("Trois contrôles de suite ont raté : la file fait une pause de quelques minutes.")
                return ""
            self._suite = 0
            if not raisons:
                self.base.ecrire("UPDATE illustration SET controle = 'bonne', raison = '' WHERE nom = ?", nom)
                return ""
            refaisable = next((m["id"] for m in montrees if (d := self.relire(m["id"])) and d.empreinte == i["empreinte"]), None)
            if not i["essais"] and refaisable and self.moteur.regle:
                self.base.ecrire("UPDATE illustration SET controle = 'a-refaire', raison = ? WHERE nom = ?", ", ".join(raisons), nom)
                self.demander([refaisable], lot=True, suite=True)
                return ""
            with self.base.transaction() as cnx:
                cnx.execute("""UPDATE illustration SET controle = 'douteuse', raison = ?,
                               recettes = (SELECT json_group_array(id) FROM recette WHERE illustration = ?) WHERE nom = ?""",
                            (", ".join(raisons), nom, nom))
                cnx.execute("UPDATE recette SET illustration = NULL WHERE illustration = ?", (nom,))
            return ""

    def fabriquer(self, recette_id: int, demande: Demande, titre: str, lot: bool = False, suite: bool = False) -> str:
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
        ancienne = self.base.un("SELECT nom, recettes FROM illustration WHERE empreinte = ?", demande.empreinte)
        with self.base.transaction() as cnx:
            cnx.execute("INSERT OR REPLACE INTO illustration (empreinte, nom, consigne, regles, secondes, faite_le, essais) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (demande.empreinte, nom, demande.consigne, VERSION_REGLES, round(time.monotonic() - debut, 1), self.maintenant(), int(suite)))
            if ancienne:                        # la même illustration sert parfois à deux recettes identiques
                cnx.execute("UPDATE recette SET illustration = ? WHERE illustration = ?", (nom, ancienne["nom"]))
                cnx.executemany("UPDATE recette SET illustration = ? WHERE id = ? AND illustration IS NULL",
                                [(nom, i) for i in json.loads(ancienne["recettes"])])      # elle était cachée : douteuse
            if suite and self.controleur and self.controleur.regle:
                cnx.execute("INSERT OR IGNORE INTO controle_file (nom) VALUES (?)", (nom,))
        if ancienne and ancienne["nom"] != nom:
            (self.dossier / f"{ancienne['nom']}.webp").unlink(missing_ok=True)
        actuelle = self.relire(recette_id) if self.relire else demande
        if actuelle is None or actuelle.empreinte != demande.empreinte:
            raise ErreurImage("La recette a changé pendant la fabrication : relance l'image.")
        self.base.ecrire("UPDATE recette SET illustration = ? WHERE id = ?", nom, recette_id)
        if self.noter and not lot:              # un lot a déjà sa ligne au Journal ; le détail est dans Cocktails › Images
            self.noter("illustration", f"« {titre} » : image fabriquée par le PC.", "ecran", service="images")
        return nom
