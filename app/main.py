"""Comptoir : les cocktails de la maison, depuis des livres EPUB.

Routes publiques : /health, /api/session, /api/connexion, /invites/<jeton> (le jeton d'une soirée ouverte). /externe/sauvegarde s'ouvre au seul jeton commun
(MAISON_JETON) pour l'Anneau. Tout le reste demande la session.
Comptoir n'écrit chez aucun service extérieur : il lit Wikidata (origine) et, sur un clic, envoie le texte
d'une recette à Mistral. Tout ce qu'il écrit reste dans son dossier de données.
0.7.0 (santé des tâches de fond, socle 0.9.0) : tâches suivies dans maison.TACHES (voir travail.py, et
« import-livre » à la demande), copie cohérente de comptoir.db chaque nuit à 02:10 (heure de Paris) dans
<data>/copies ; /health ajoute version_socle, taches et copie_base. Un seul worker uvicorn (registre en mémoire).
0.8.0 (fiches « Connexion » communes, contrat 3, socle 0.11.0) : /api/maison/services s'ouvre à la session ou à
ANNEAU_CLE (jamais à MAISON_JETON), voir la section « fiches Connexion ».
0.11.0 (charte commune 0.17.0, socle 0.17.2) : Journal commun (journal.db) à la place de l'ancienne table `journal`
(reprise sans perte, ligne par ligne), /api/etat (dossier de données essayé au démarrage puis chaque heure, tuile « À traiter »
si l'écriture est refusée), /api/changelog, même origine exigée sur toute écriture, les livres EPUB en fiche « source » de
Connexion, la recherche d'origine en réglage de la fiche Wikidata. Anciennes routes /api/sources et /api/journal retirées.
0.29.0 : lancer les images depuis Cocktails › Images (générer, refaire les anciennes, contrôler par l'IA : controle_images.py).
0.20.0 : la carte des invités (soiree.py) sur /invites/<jeton>, SANS session : elle n'ouvre que la carte, les images fabriquées et la commande.
0.14.0 : illustration d'un cocktail fabriquée par le PC, sur un clic (illustration.py : ce qu'on demande ; images_pc.py : l'appel).
"""
from __future__ import annotations

import asyncio
import gzip
import hashlib
import io
import json
import logging
import re
import secrets
import sqlite3
import threading
import time
import urllib.error
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path

import httpx
from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from PIL import Image

from . import __version__, annonces, epub, illustration, journal as historique, maison, mistral, presents, soiree
from .auth import COMMUN, DUREE, Sessions, en_https
from .base import Base, instant_precis, maintenant
from .calcul import Bar, calculer, manquants
from .config import APPLI, EXCLUS_SAUVEGARDE, REGLAGES, REGLAGES_SECRETS, REPRISES, Config, charger
from .controle_images import Controleur, famille
from .images_pc import ErreurImage, Illustrateur, MoteurPC
from .ingredients import Arbre, lire_ligne, normaliser, rapprocher
from .lieux import ENTETES as ENTETES_WIKIDATA, Insituable, Lieux, PasUnLieu, situer
from .travail import Travail

log = logging.getLogger("comptoir")
ETAT: dict = {}
PUBLIQUES = ("/api/connexion", "/api/session")
SEUIL_CONFIANCE = 0.6
TAILLE_MAX = 200 * 1024 * 1024
TACHE_IMPORT = "import-livre"     # 0.7.0 : tâche à la demande suivie dans maison.TACHES


def _generation(cfg: Config) -> int:
    try:
        return int((cfg.data / "session_generation").read_text().strip())
    except (OSError, ValueError):
        return 0


# ---------------------------------------------------------------- dossier de données (0.11.0, charte § 8)
# Le dossier de données est essayé en écriture au démarrage puis toutes les heures : un refus devient la tuile « Dossier de
# données » de À traiter (jamais acceptable) et fait échouer le tour de la tâche suivie (/health). Plus de bloc ni de
# bouton « fichier témoin » dans Réglages : seulement la ligne d'état.
TACHE_DONNEES = "ecriture-du-dossier"
TACHE_DOUZE, PERIODE_DOUZE_S = "soiree-douze-points", 120      # 0.34.0 : heure et invités de Douze points
PERIODE_DONNEES_S = 3600
ID_TUILE_DONNEES = "donnees"


def _essai_ecriture(dossier: Path) -> str:
    """Écrit un fichier d'essai puis l'efface. « ok » ; « ecriture » : l'écriture est refusée (volume plein, en lecture
    seule, parti) ; « effacement » : l'écriture passe mais le fichier d'essai ne s'efface pas (le dossier reste utilisable)."""
    essai = dossier / ".essai-ecriture"
    try:
        essai.write_text("ok")
    except OSError:
        return "ecriture"
    try:
        essai.unlink()
    except OSError:
        return "effacement"
    return "ok"


def verifier_donnees() -> bool:
    """Essaie d'écrire dans le dossier de données et garde le résultat dans ETAT. Un refus : l'« À traiter » se recalcule et
    le tour échoue (OSError). Un fichier d'essai qui ne s'efface pas n'est pas un refus d'écriture (avertissement seulement)."""
    cfg = ETAT.get("cfg")
    if cfg is None:
        return False
    avant = ETAT.get("donnees_ecriture")
    resultat = _essai_ecriture(cfg.data)
    if resultat == "effacement":
        log.warning("le dossier de données accepte l'écriture mais pas l'effacement du fichier d'essai")
    ok = resultat != "ecriture"
    ETAT["donnees_ecriture"] = ok
    if avant is not ok and "a_traiter" in ETAT:
        ETAT["a_traiter"].oublier()
    if not ok:
        log.warning("le dossier de données refuse l'écriture")
        raise OSError("le dossier de données refuse l'écriture")
    return ok


async def surveiller_donnees(dormir=asyncio.sleep, tours: int | None = None) -> None:
    """Boucle d'une heure (tâche régulière du registre TACHES) ; `dormir` et `tours` servent aux tests."""
    fait = 0
    while tours is None or fait < tours:
        await dormir(PERIODE_DONNEES_S)
        try:
            async with maison.TACHES.tour_async(TACHE_DONNEES):
                await asyncio.to_thread(verifier_donnees)
                if "soirees" in ETAT:                          # 0.20.0 : les prénoms d'une soirée ne restent pas plus de trente jours
                    await asyncio.to_thread(ETAT["soirees"].purger)
        except Exception as exc:                                  # noqa: BLE001 — la boucle ne meurt pas
            log.warning("essai d'écriture du dossier de données raté (%s)", maison.message_erreur(exc))
        fait += 1


@asynccontextmanager
async def cycle(app: FastAPI):
    cfg: Config = ETAT.get("cfg") or charger()
    for d in ("", "livres", "photos", "illustrations"):
        (cfg.data / d).mkdir(parents=True, exist_ok=True)
    base = Base(cfg.data)
    # 0.11.0 : le Journal commun s'ouvre d'abord (les reprises y laissent une ligne). Base du journal illisible : l'appli
    # démarre quand même (journal absent, routes en 503).
    ETAT["journal"] = app.state.journal = None
    try:
        j = historique.Journal(cfg.data / "journal.db")
        for quoi, annuleur in ANNULEURS.items():
            j.annuleur(quoi, annuleur)
        ETAT["journal"] = app.state.journal = j
    except (OSError, sqlite3.Error) as exc:
        log.warning("journal indisponible (%s)", maison.message_erreur(exc))
    # Réglages d'usage : <data>/reglages.json ; l'ancienne variable de la stack n'est lue qu'au premier démarrage
    reglages = maison.Reglages(cfg.data / "reglages.json", REGLAGES, REPRISES, REGLAGES_SECRETS)
    ETAT.update(cfg=cfg, base=base, reglages=reglages, sessions=Sessions(APPLI, cfg.password, _generation(cfg)), lieux=Lieux(base.lire("SELECT * FROM lieu_ajoute")))
    for k in reglages.repris:      # le nom de la variable reste dans le détail replié, jamais dans la phrase
        _noter("reglage", f"« {_libelle_reglage(k)} » repris de la stack au premier démarrage : {_texte(reglages.get(k))}. "
                          "Il se change maintenant dans Connexion.", "automatique", detail=f"Variable lue : {REPRISES[k]}.")
    ETAT["a_traiter"] = A_TRAITER
    ETAT.setdefault("lire_anneau", None)
    recharger_arbre()
    travail = Travail(base, ETAT["lieux"], cfg, reglages, ETAT.get("client_wikidata"), noter=_noter)
    ETAT["travail"] = travail
    ETAT["images"] = Illustrateur(base, cfg.data / "illustrations",
                                  MoteurPC(cfg.images_url, cfg.images_url_secours, cfg.images_cle, ETAT.get("client_images")),
                                  _noter, maintenant, _demande_illustration,
                                  Controleur(cfg.ollama_url, cfg.ollama_url_secours, cfg.ollama_modele, ETAT.get("client_ollama")),
                                  occupe=lambda: ETAT["maison"].soiree_douze_points())
    ETAT["annonces"] = annonces.Annonces(cfg.ha_url, cfg.ha_cle, ETAT.get("client_ha"))
    ETAT["maison"] = presents.Maison(cfg, maison.jeton_a_envoyer(), ETAT.get("client_maison"))
    ETAT["images"].reprendre()                # 0.17.0 : la file laissée par l'arrêt précédent ; 0.30.0 : après la maison, à qui elle demande
    ETAT["presents_lus"] = {"le": 0.0, "pannes": []}
    ETAT["douze"] = {"fin": 0.0, "lus": None, "prochaine": None}
    ETAT["soirees"] = soiree.Soirees(base, au_reglement=_commandes_reglees)
    ETAT["soirees"].amorcer()
    ETAT["soirees"].purger()
    _preparer_la_carte()
    if cfg.travail_auto:
        travail.demarrer()
    maison.TACHES.declarer(TACHE_IMPORT, type="demande")
    maison.TACHES.declarer(TACHE_REPRISE, type="demande")
    # Le dossier de données s'essaie d'abord ; un refus fait échouer le tour, jamais le démarrage
    maison.TACHES.declarer(TACHE_DONNEES, PERIODE_DONNEES_S)
    try:
        with maison.TACHES.tour(TACHE_DONNEES):
            verifier_donnees()
    except OSError:
        pass                                  # déjà dit : ETAT["donnees_ecriture"] vaut False, la tâche est en erreur
    taches: list[asyncio.Task] = [asyncio.create_task(surveiller_donnees())]
    # 0.7.0 : copie cohérente de la base chaque nuit (heure de Paris), dans <data>/copies
    taches.append(asyncio.create_task(maison.planifier_copie(APPLI, [cfg.data / "comptoir.db"], cfg.data / "copies",
                                                             maison.HEURES_COPIE[APPLI])))
    if cfg.travail_auto and ETAT["maison"].relie("douze_points"):
        maison.TACHES.declarer(TACHE_DOUZE, PERIODE_DOUZE_S)
        taches.append(asyncio.create_task(surveiller_douze_points()))
    if ETAT["journal"] is not None:
        taches.append(asyncio.create_task(ETAT["journal"].planifier_purge()))
        if cfg.travail_auto:
            taches.append(asyncio.create_task(_reprendre_en_fond(base, ETAT["journal"])))   # le démarrage n'attend pas
        else:
            _reprendre_ancien_historique(base, ETAT["journal"])         # tests : tout est repris avant la première requête
    ETAT["taches"] = taches
    try:
        yield
    finally:
        for t in taches:
            t.cancel()
        await asyncio.gather(*taches, return_exceptions=True)
        travail.arreter()
        await asyncio.to_thread(ETAT["images"].arreter)
        ETAT["annonces"].arreter()
        base.fermer()


app = FastAPI(title=APPLI, version=__version__, lifespan=cycle, docs_url=None, redoc_url=None)


def B() -> Base:
    return ETAT["base"]


def R() -> maison.Reglages:
    return ETAT["reglages"]


def recharger_arbre() -> Arbre:
    ETAT["arbre"] = Arbre(B().lire("SELECT * FROM ingredient_ajoute"), B().lire("SELECT * FROM alias"))
    return ETAT["arbre"]


# ================================================================ sécurité

def _origine_permise(request: Request) -> None:
    """Origin / Sec-Fetch-Site ne doivent pas montrer un autre site (0.11.0 : toute écriture sous /api/, pas seulement
    les routes qui lisent du JSON)."""
    # Sec-Fetch-Site est posé par le navigateur lui-même : fiable même derrière Tailscale Serve ou un relais qui
    # réécrit Host. Sans lui (vieux navigateur, programme), on compare Origin et Host.
    site = request.headers.get("sec-fetch-site")
    if site:
        if site not in ("same-origin", "none"):
            raise HTTPException(403, "Demande venue d'un autre site : refusée.")
        return
    origine = request.headers.get("origin")
    if origine:
        hote = origine.split("://", 1)[-1].split("/", 1)[0]
        if hote != request.headers.get("host"):
            raise HTTPException(403, "Demande venue d'un autre site : refusée.")


@app.middleware("http")
async def garde(request: Request, appel):
    # /externe/… n'est pas gardé ici : chaque route y vérifie le jeton commun elle-même.
    chemin = request.url.path
    if chemin.startswith("/api/"):
        if chemin not in PUBLIQUES and not ETAT["sessions"].connecte(request.cookies):
            return JSONResponse({"detail": "Connexion nécessaire."}, status_code=401)
        # 0.11.0 : toute écriture venue d'un autre site est refusée, quelle que soit la route (sauf la connexion)
        if request.method not in ("GET", "HEAD", "OPTIONS") and chemin != "/api/connexion":
            try:
                _origine_permise(request)
            except HTTPException as exc:
                return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
    elif chemin.startswith("/invites/") and request.method not in ("GET", "HEAD", "OPTIONS"):
        try:
            _origine_permise(request)
        except HTTPException as exc:
            return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
    reponse = await appel(request)
    if chemin.startswith(("/api/", "/invites/")) and "Cache-Control" not in reponse.headers:
        reponse.headers["Cache-Control"] = "no-store"
    if chemin.startswith("/invites/"):
        reponse.headers["Referrer-Policy"] = "no-referrer"        # le jeton de l'adresse ne part chez personne
    return reponse


def exiger_ecriture(quoi: str = "") -> None:
    """Comptoir n'écrit chez aucun service extérieur : il n'a pas de mode lecture seule. La fonction existe parce que le
    Journal commun la demande à chaque appli (garde de ses annuleurs) ; ici elle ne refuse jamais."""
    return None


@app.get("/health")
def sante(request: Request):
    """Public. Pour la tuile de l'Anneau : le nombre de cocktails faisables et de cas à traiter (aucun nom).
    0.7.0 : + version_socle, taches, copie_base (messages d'erreur seulement avec le jeton commun ou une session)."""
    taches = maison.sante(request, jeton_commun=maison.jetons(), session_ok=ETAT["sessions"].connecte(request.cookies))
    try:
        c = _calcul()
        return {"ok": True, "version": __version__, "faisables": len(c["faisables"]), "a_traiter": _compte_a_traiter(),
                **taches}
    except Exception:   # la santé répond même si la base est occupée
        return {"ok": True, "version": __version__, **taches}


@app.get("/api/session")
def session(request: Request):
    cfg: Config = ETAT["cfg"]
    return {"connecte": ETAT["sessions"].connecte(request.cookies), "version": __version__,
            "mistral": bool(cfg.mistral_cle), "images": bool(cfg.images_url), "recherche_web": R().get("recherche_web") if "reglages" in ETAT else True}


@app.post("/api/connexion")
async def connexion(request: Request, corps: dict = Body(...)):
    s = ETAT["sessions"]
    if ETAT["cfg"].attente_connexion:
        await asyncio.sleep(s.attente())
    if not s.verifier_mot_de_passe(str(corps.get("mot_de_passe", ""))):
        raise HTTPException(401, "Mot de passe incorrect.")
    r = JSONResponse({"ok": True})
    r.set_cookie(s.cookie, s.creer(), max_age=DUREE, httponly=True, samesite="strict", secure=en_https(request))
    return r


@app.post("/api/deconnexion")
def deconnexion():
    s = ETAT["sessions"]
    s.generation += 1
    try:
        (ETAT["cfg"].data / "session_generation").write_text(str(s.generation))
    except OSError:
        pass
    r = JSONResponse({"ok": True})
    r.delete_cookie(s.cookie)
    r.delete_cookie(COMMUN)
    return r


# ---------------------------------------------------------------- état du dossier de données (0.11.0)

@app.get("/api/etat")
def etat():
    """Les lignes d'état de Réglages : le dossier de données accepte-t-il l'écriture ? Comptoir n'écrit chez aucun
    service : pas de mode lecture seule, donc pas de ligne « Écriture »."""
    return {"donnees_ecriture": bool(ETAT.get("donnees_ecriture"))}


# ---------------------------------------------------------------- journal des versions (0.11.0)
CHANGELOG = Path(__file__).resolve().parent.parent / "CHANGELOG.md"      # dans l'image : /app/CHANGELOG.md (Dockerfile)


@app.get("/api/changelog")
def changelog():
    """Les 10 dernières versions (Markdown brut, jamais d'HTML) : {"version", "versions": [{version, date, titre, texte}]}."""
    cfg: Config = ETAT["cfg"]
    return {"version": __version__, "versions": maison.lire_changelog(cfg.changelog or CHANGELOG, 10)}


# ================================================================ outils communs

def cle_alpha(texte: str) -> str:
    """Clé de tri alphabétique à la française : « Écorce » avec les E, pas après le Z ; majuscules ignorées."""
    import unicodedata
    sans_accents = "".join(c for c in unicodedata.normalize("NFD", texte) if unicodedata.category(c) != "Mn").casefold()
    return sans_accents.lstrip("«»\"'“”‘’()[]#*-–— .")       # « Two Guns » Miller se range aux T


ACTIVES = "FROM recette r JOIN livre l ON l.id = r.livre_id WHERE l.supprime_le IS NULL AND r.etat != 'ignore'"


def _lignes_par_recette() -> dict[int, list[dict]]:
    res: dict[int, list[dict]] = {}
    for l in B().lire("SELECT g.* FROM ligne g JOIN recette r ON r.id = g.recette_id JOIN livre l ON l.id = r.livre_id "
                      "WHERE l.supprime_le IS NULL AND r.etat != 'ignore' ORDER BY g.recette_id, g.ordre"):
        res.setdefault(l["recette_id"], []).append(l)
    return res


def _bar() -> Bar:
    return Bar(ETAT["arbre"], {r["ingredient"] for r in B().lire("SELECT ingredient FROM bar")},
               [(e["a"], e["b"]) for e in B().lire("SELECT a, b FROM equivalence")])


def _calcul() -> dict:
    """Gardé d'une demande à l'autre (0.33.0) : à lire, jamais à modifier."""
    return B().memo("calcul", (ETAT["arbre"],), lambda: calculer(_bar(), _lignes_par_recette()))


def _compte_a_traiter() -> int:
    return len(_commandes_a_traiter()) + len(_images_douteuses()) + B().un("SELECT COUNT(*) n FROM anecdote")["n"] + (0 if ETAT.get("donnees_ecriture", True) else 1) + B().un("""SELECT COUNT(*) n FROM a_traiter t LEFT JOIN recette r ON r.id = t.recette_id LEFT JOIN livre l ON l.id = r.livre_id
                      WHERE t.resolu_le IS NULL AND (t.recette_id IS NULL OR (l.supprime_le IS NULL AND r.etat != 'ignore'))""")["n"]


def _sans_alcool(lignes: list[dict]) -> bool:
    """Sans alcool : chaque ligne non facultative est un ingrédient connu et sans alcool (un inconnu ne passe pas)."""
    arbre = ETAT["arbre"]
    utiles = [l for l in lignes if not l["facultatif"]]
    return bool(utiles) and all(l["ingredient"] in arbre.noeuds and arbre.noeuds[l["ingredient"]].sans_alcool for l in utiles)


def _base_alcool(lignes: list[dict]) -> str | None:
    """Spiritueux principal (la famille de la première ligne de spiritueux), pour le filtre « spiritueux »."""
    arbre = ETAT["arbre"]
    for l in lignes:
        n = arbre.noeuds.get(l["ingredient"] or "")
        if n and n.categorie == "spiritueux":
            return n.id if n.niveau == "famille" else n.parent
    return None


def _ecrire_lignes(cnx, recette_id: int, textes: list[str]) -> list[dict]:
    """Remplace les lignes d'une recette ; rend les noms d'ingrédients inconnus."""
    arbre = ETAT["arbre"]
    cnx.execute("DELETE FROM ligne WHERE recette_id = ?", (recette_id,))
    inconnus = []
    for i, t in enumerate(textes):
        l = lire_ligne(t)
        ing = rapprocher(arbre, l)
        facultatif = l.facultatif or (ing is not None and arbre.noeuds[ing].garniture)
        cnx.execute("INSERT INTO ligne (recette_id, ordre, texte, quantite, unite, nom, ingredient, facultatif) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (recette_id, i, l.texte, l.quantite, l.unite, l.nom, ing, int(facultatif)))
        if ing is None and l.nom:
            inconnus.append({"nom": l.nom, "texte": l.texte})
    return inconnus


def _question_ingredient(cnx, recette_id: int, inconnu: dict) -> None:
    """Une seule question par nom inconnu, quel que soit le nombre de recettes qui l'emploient."""
    cle = normaliser(inconnu["nom"])
    deja = cnx.execute("SELECT 1 FROM a_traiter WHERE type = 'ingredient' AND cle = ? AND resolu_le IS NULL", (cle,)).fetchone()
    if not deja:
        proposition = ETAT["arbre"].proposer(inconnu["nom"])
        cnx.execute("INSERT INTO a_traiter (type, recette_id, cle, donnees, cree_le) VALUES ('ingredient', ?, ?, ?, ?)",
                    (recette_id, cle, json.dumps({"nom": inconnu["nom"], "texte": inconnu["texte"], "proposition": proposition}, ensure_ascii=False), maintenant()))


def _lieux_recette(cnx, recette_id: int, titre: str, textes: str, rubrique_origine: str = "") -> None:
    lieux: Lieux = ETAT["lieux"]
    surs, ambigus = lieux.evoques(titre)
    for lieu in surs:
        cnx.execute("INSERT OR IGNORE INTO lieu_recette (recette_id, lieu, sorte, etat, source) VALUES (?, ?, 'evoque', 'sur', 'regle')", (recette_id, lieu))
    for lieu in ambigus:
        cnx.execute("INSERT INTO a_traiter (type, recette_id, donnees, cree_le) VALUES ('evoque', ?, ?, ?)",
                    (recette_id, json.dumps({"lieu": lieu, "chemin": lieux.chemin(lieu)}, ensure_ascii=False), maintenant()))
    for nom in epub.origine_ecrite(textes, rubrique_origine):
        mots = nom.split()
        # « Ritz de Paris » : le plus long groupe de mots qui soit un lieu connu
        groupes = [" ".join(mots[i:i + n]) for n in range(len(mots), 0, -1) for i in range(len(mots) - n + 1)]
        lieu = next((lieux.trouver_nom(g) for g in groupes if lieux.trouver_nom(g)), None)
        if lieu:
            cnx.execute("INSERT OR IGNORE INTO lieu_recette (recette_id, lieu, sorte, etat, source, preuve) VALUES (?, ?, 'cree_a', 'sur', 'livre', ?)",
                        (recette_id, lieu, f"« … {nom} »"))
            break


# ================================================================ journal commun (0.11.0, charte § 11)
# Une ligne par chose faite, en phrase du quotidien (jamais un nom de variable, un identifiant ou un message brut ; le texte
# technique va dans `detail`, replié à l'écran). Origines : « ecran » (un geste de l'écran), « automatique » (la tâche de
# fond : purge de la corbeille, reprise d'un réglage), « externe » (aucune aujourd'hui : Comptoir n'a pas de porte à jeton
# qui écrit). « Annuler » : seulement si ce qui a été fait n'a pas changé depuis (chaque annuleur le vérifie, et dit
# pourquoi s'il refuse). Les titres des livres sont ceux des livres du foyer : ils ne sont jamais écrits dans le dépôt.

def _noter(quoi: str, phrase: str, origine: str = "ecran", service: str | None = None, avant: dict | None = None,
           apres: dict | None = None, annulable: bool = False, detail: str | None = None, maintenir: bool = False):
    """Écrit au Journal ; rend le numéro de la ligne (None si le Journal est absent ou en panne : une panne du Journal
    n'empêche jamais un geste, il est déjà fait)."""
    j = ETAT.get("journal")
    if j is None:
        return None
    try:
        return j.ecrire(quoi, phrase, origine, service, avant=avant, apres=apres, annulable=annulable, detail=detail,
                        maintenir=maintenir)
    except Exception as exc:                                       # noqa: BLE001
        log.warning("geste fait, mais non noté au Journal (%s)", maison.message_erreur(exc))
        return None


def _libelle_reglage(cle: str) -> str:
    return NOMS_REGLAGES.get(cle, "Un réglage")


def _noter_reglages(avant: dict, apres: dict, debut: str = "Réglage modifié", origine: str = "ecran") -> None:
    """Une ligne annulable par lot de réglages changés (aucun secret ici : voir REGLAGES_SECRETS)."""
    changes = [k for k in apres if apres[k] != avant.get(k)]
    if changes:
        _noter("reglage", f"{debut} : {', '.join(_libelle_reglage(k) for k in changes)}.", origine,
               avant={k: avant.get(k) for k in changes}, apres={k: apres[k] for k in changes}, annulable=True)


def _defaire_reglage(avant, apres) -> None:
    """Remet l'ancienne valeur SEULEMENT si la valeur actuelle est encore celle d'après (vérifié et écrit sous le même
    verrou). Permis comme tout réglage : ils sont à l'appli (charte § 8)."""
    try:
        R().changer_si(apres or {}, avant or {})
    except maison.ValeurChangee as exc:
        raise historique.PlusAnnulable("Ce réglage a changé depuis : rien n'a été remis.") from exc


def _etat_recette(recette_id: int) -> dict | None:
    r = B().un("SELECT titre, chapeau, etapes, etat, source FROM recette WHERE id = ?", recette_id)
    if not r:
        return None
    return {"titre": r["titre"], "chapeau": r["chapeau"], "etapes": json.loads(r["etapes"]), "etat": r["etat"],
            "source": r["source"], "lignes": [l["texte"] for l in B().lire("SELECT texte FROM ligne WHERE recette_id = ? ORDER BY ordre", recette_id)]}


def _defaire_correction(avant, apres) -> None:
    avant, apres = avant or {}, apres or {}
    rid = apres.get("recette")
    actuel = _etat_recette(rid) if rid else None
    if actuel is None:
        raise historique.PlusAnnulable("Cette recette n'existe plus : rien n'a été remis.")
    if any(actuel.get(k) != apres.get(k) for k in ("titre", "chapeau", "etapes", "etat", "source", "lignes")):
        raise historique.PlusAnnulable("Cette recette a changé depuis : rien n'a été remis.")
    with B().transaction() as cnx:
        cnx.execute("UPDATE recette SET titre = ?, chapeau = ?, etapes = ?, etat = ?, source = ?, modifie_le = ? WHERE id = ?",
                    (avant["titre"], avant["chapeau"], json.dumps(avant["etapes"], ensure_ascii=False), avant["etat"],
                     avant["source"], maintenant(), rid))
        # Les questions reviennent comme avant : celles que la correction a posées s'en vont, celles qu'elle a fermées se rouvrent,
        # les ingrédients inconnus de l'ancien texte redeviennent une question, les lieux évoqués se recalculent avec l'ancien titre
        for q in apres.get("creees", []):
            cnx.execute("DELETE FROM a_traiter WHERE id = ? AND resolu_le IS NULL", (q,))
        for q in avant.get("fermees", []):
            cnx.execute("UPDATE a_traiter SET resolu_le = NULL WHERE id = ?", (q,))
        for inconnu in _ecrire_lignes(cnx, rid, avant["lignes"]):
            _question_ingredient(cnx, rid, inconnu)
        if avant["titre"] != apres["titre"]:
            cnx.execute("DELETE FROM lieu_recette WHERE recette_id = ? AND sorte = 'evoque' AND source = 'regle'", (rid,))
            cnx.execute("DELETE FROM a_traiter WHERE recette_id = ? AND type = 'evoque' AND resolu_le IS NULL", (rid,))
            _lieux_recette(cnx, rid, avant["titre"], "")


def _defaire_ecartee(avant, apres) -> None:
    avant, apres = avant or {}, apres or {}
    r = B().un("SELECT etat FROM recette WHERE id = ?", apres.get("recette"))
    if not r:
        raise historique.PlusAnnulable("Cette recette n'existe plus : rien n'a été remis.")
    if r["etat"] != "ignore":
        raise historique.PlusAnnulable("Cette recette a changé depuis : rien n'a été remis.")
    with B().transaction() as cnx:
        cnx.execute("UPDATE recette SET etat = ?, modifie_le = ? WHERE id = ?", (avant["etat"], maintenant(), apres["recette"]))
        for q in avant.get("fermees", []):
            cnx.execute("UPDATE a_traiter SET resolu_le = NULL WHERE id = ?", (q,))
        for x in avant.get("reaffectees", []):                       # la question d'ingrédient repart chez sa première recette
            cnx.execute("UPDATE a_traiter SET recette_id = ? WHERE id = ? AND recette_id = ? AND resolu_le IS NULL", (x["de"], x["id"], x["vers"]))


def _defaire_rattachement(avant, apres) -> None:
    avant, apres = avant or {}, apres or {}
    alias = B().un("SELECT ingredient FROM alias WHERE texte = ?", avant.get("alias"))
    if not alias or alias["ingredient"] != apres.get("ingredient"):
        raise historique.PlusAnnulable("Ce rattachement a changé depuis : rien n'a été remis.")
    for lid in avant.get("lignes", []):
        l = B().un("SELECT ingredient FROM ligne WHERE id = ?", lid)
        if l and l["ingredient"] != apres["ingredient"]:
            raise historique.PlusAnnulable("Une ligne de recette a changé depuis : rien n'a été remis.")
    cree = avant.get("cree")
    if cree:                                    # l'ingrédient créé par « Créer » : retiré s'il ne sert plus à rien d'autre
        sert = B().un("""SELECT 1 x FROM bar WHERE ingredient = ? UNION SELECT 1 FROM frais WHERE ingredient = ?
                         UNION SELECT 1 FROM equivalence WHERE a = ? OR b = ? UNION SELECT 1 FROM ingredient_ajoute WHERE parent = ?
                         UNION SELECT 1 FROM alias WHERE ingredient = ? AND texte != ?""",
                      cree, cree, cree, cree, cree, cree, avant["alias"])
        autres = [l for l in B().lire("SELECT id FROM ligne WHERE ingredient = ?", cree) if l["id"] not in avant.get("lignes", [])]
        if sert or autres:
            raise historique.PlusAnnulable("Cet ingrédient sert à autre chose depuis (bar, équivalence, autre recette) : rien n'a été remis.")
    with B().transaction() as cnx:
        cnx.execute("DELETE FROM alias WHERE texte = ?", (avant["alias"],))
        for lid in avant.get("lignes", []):
            cnx.execute("UPDATE ligne SET ingredient = NULL, facultatif = ? WHERE id = ?", (int((avant.get("facultatif") or {}).get(str(lid), 0)), lid))
        if cree:
            cnx.execute("DELETE FROM ingredient_ajoute WHERE id = ?", (cree,))
        # La question se rouvre, sauf si une question ouverte pour ce même nom existe déjà (jamais deux)
        if cnx.execute("SELECT 1 FROM a_traiter WHERE type = 'ingredient' AND cle = ? AND resolu_le IS NULL", (avant["alias"],)).fetchone() is None:
            cnx.execute("UPDATE a_traiter SET resolu_le = NULL WHERE id = ?", (avant["a_traiter"],))
    recharger_arbre()


def _defaire_suppression(avant, apres) -> None:
    apres = apres or {}
    l = B().un("SELECT supprime_le FROM livre WHERE id = ?", apres.get("livre"))
    if not l or l["supprime_le"] != apres.get("supprime_le"):
        raise historique.PlusAnnulable("Ce livre a changé depuis (restauré ou effacé) : rien n'a été remis.")
    B().ecrire("UPDATE livre SET supprime_le = NULL WHERE id = ?", apres["livre"])


def _defaire_equivalence_ajoutee(avant, apres) -> None:
    a, b, le = (apres or {}).get("a"), (apres or {}).get("b"), (apres or {}).get("ajoutee_le")
    ligne = B().un("SELECT ajoutee_le FROM equivalence WHERE a = ? AND b = ?", a, b)
    if not ligne:
        raise historique.PlusAnnulable("Cette équivalence n'existe plus : rien n'a été remis.")
    if ligne["ajoutee_le"] != le:
        raise historique.PlusAnnulable("Cette équivalence a été retirée puis posée de nouveau depuis : rien n'a été remis.")
    B().ecrire("DELETE FROM equivalence WHERE a = ? AND b = ? AND ajoutee_le = ?", a, b, le)


def _defaire_equivalence_retiree(avant, apres) -> None:
    a, b = (avant or {}).get("a"), (avant or {}).get("b")
    if B().un("SELECT 1 x FROM equivalence WHERE a = ? AND b = ?", a, b):
        raise historique.PlusAnnulable("Cette équivalence a été remise depuis : rien n'a été fait.")
    if a not in ETAT["arbre"].noeuds or b not in ETAT["arbre"].noeuds:
        raise historique.PlusAnnulable("Un de ces ingrédients n'existe plus : rien n'a été remis.")
    B().ecrire("INSERT OR IGNORE INTO equivalence (a, b, ajoutee_le) VALUES (?, ?, ?)", a, b, (avant or {}).get("ajoutee_le") or instant_precis())


def recharger_lieux() -> None:
    ETAT["lieux"].charger(B().lire("SELECT * FROM lieu_ajoute"))      # même objet : la tâche de fond le partage


def _lieu_existe(id_: str) -> bool:
    """D'après la base (et la liste embarquée), jamais d'après la mémoire des lieux."""
    return id_ in ETAT["lieux"].embarques or B().un("SELECT 1 x FROM lieu_ajoute WHERE id = ?", id_) is not None


def _retirer_orphelins(cnx, ids: list[str]) -> None:
    """Retire, parmi `ids`, les lieux ajoutés que plus aucune recette ni aucun autre lieu ajouté n'utilise."""
    retire = True
    while retire:                                   # une ville partie, sa région puis son pays peuvent suivre
        retire = False
        for id_ in ids:
            sert = cnx.execute("""SELECT 1 FROM lieu_recette WHERE lieu = ?
                                  UNION SELECT 1 FROM lieu_ajoute WHERE parent = ? OR (pays = ? AND id != ?)""",
                               (id_, id_, id_, id_)).fetchone()
            if not sert and cnx.execute("DELETE FROM lieu_ajoute WHERE id = ?", (id_,)).rowcount:
                retire = True


def _defaire_origine(avant, apres) -> None:
    """Retire l'origine choisie (ou rouvre la question après « Aucune »). Un lieu ajouté (par ce choix ou un autre) s'en va
    aussi dès que plus aucune recette ne l'emploie."""
    avant, apres = avant or {}, apres or {}
    rid, lieu = apres.get("recette"), apres.get("lieu")
    with _VERROU_LIEUX:
        if not B().un("SELECT 1 x FROM recette WHERE id = ?", rid):
            raise historique.PlusAnnulable("Cette recette n'existe plus : rien n'a été remis.")
        if lieu:
            actuel = B().un("SELECT etat, source, preuve FROM lieu_recette WHERE recette_id = ? AND sorte = 'cree_a' AND lieu = ?", rid, lieu)
            if not actuel or any(actuel[k] != apres.get(k) for k in ("etat", "source", "preuve")):
                raise historique.PlusAnnulable("Cette origine a changé depuis : rien n'a été remis.")
        # le lieu et ceux qui le contiennent (ville, région, pays), avant tout retrait
        concernes, courant = list(reversed(apres.get("ajoutes", []))), lieu
        while courant:
            ligne = B().un("SELECT parent, pays FROM lieu_ajoute WHERE id = ?", courant)
            if not ligne:
                break
            concernes += [courant, ligne["pays"]]
            courant = ligne["parent"]
        with B().transaction() as cnx:
            if lieu:
                cnx.execute("DELETE FROM lieu_recette WHERE recette_id = ? AND sorte = 'cree_a' AND lieu = ?", (rid, lieu))
                ancien = avant.get("origine")
                if ancien:
                    cnx.execute("INSERT INTO lieu_recette (recette_id, lieu, sorte, etat, source, preuve) VALUES (?, ?, 'cree_a', ?, ?, ?)",
                                (rid, lieu, ancien["etat"], ancien["source"], ancien["preuve"]))
            _retirer_orphelins(cnx, concernes)
            if cnx.execute("SELECT 1 FROM a_traiter WHERE type = 'origine' AND recette_id = ? AND resolu_le IS NULL", (rid,)).fetchone() is None:
                cnx.execute("UPDATE a_traiter SET resolu_le = NULL WHERE id = ?", (avant.get("a_traiter"),))
        recharger_lieux()


ANNULEURS = {"origine": _defaire_origine, "reglage": _defaire_reglage, "correction": _defaire_correction, "ecartee": _defaire_ecartee,
             "rattachement": _defaire_rattachement, "suppression": _defaire_suppression,
             "equivalence-ajout": _defaire_equivalence_ajoutee, "equivalence-retrait": _defaire_equivalence_retiree}


# ---------------------------------------------------------------- reprise de l'ancien historique (table `journal`)
# Sans perte : chaque ancienne ligne entre au Journal commun, NON annulable et jamais purgée. Une clé stable PAR LIGNE (son
# numéro, sa date, son geste, sa cible et son détail, en empreinte), jamais une marque globale : une base restaurée en arrière
# (qui réutilise des numéros pour d'autres lignes) ou un Journal refait se rattrape seul au démarrage suivant, sans doublon.

_DEBUTS_ANCIENS = {
    "import": "Livre importé", "suppression": "Livre mis à la corbeille", "restauration": "Livre sorti de la corbeille",
    "effacement": "Livre effacé pour de bon", "correction": "Recette corrigée", "rattachement": "Ingrédient rattaché",
    "ignore": "Recette écartée", "equivalence": "Équivalence ajoutée", "annulation": "Annulation", "reglage": "Réglage modifié",
    "restauration_reglages": "Réglages restaurés",
}
TACHE_REPRISE = "reprise-du-journal"      # tâche à la demande suivie dans maison.TACHES : une ligne refusée se voit dans /health
_DATE_ISO = re.compile(r"\d{4}-\d{2}-\d{2}")


def _dates_communes(texte: str) -> str:
    """« 2026-11-14 » → « 14 nov. 2026 » (jamais une date machine à l'écran)."""
    def une(m):
        try:
            return historique.date_courte(m.group(0))
        except ValueError:
            return m.group(0)
    return _DATE_ISO.sub(une, texte)


def _nom_ingredient(identifiant: str) -> str:
    n = ETAT.get("arbre") and ETAT["arbre"].noeuds.get(identifiant.strip())
    return n.nom if n else "un ingrédient"


def _fin(phrase: str) -> str:
    return phrase if phrase.endswith((".", "!", "?")) else phrase + "."


def _ligne_ancienne(r: dict) -> dict:
    """Une ligne de l'ancienne table `journal` {id, le, action, cible, detail, annule} → une ligne du Journal commun : UNE phrase
    par sorte de geste, des noms (jamais des identifiants), des dates communes ; le nom d'une variable de la stack et le texte
    d'avant vont dans `detail`, replié. Origine « automatique » pour la purge de nuit et la reprise de la stack."""
    action = str(r.get("action") or "")
    cible, texte = (r.get("cible") or "").strip(), (r.get("detail") or "").strip()
    origine, detail = "ecran", [f"Ancien historique de Comptoir, geste « {action} »" + (" ; déjà annulé à l'époque" if r.get("annule") else "")]
    if action == "import":
        phrase = f"Livre « {cible} » importé" + (f" : {texte}" if texte else "")
    elif action == "suppression":
        phrase = f"Livre « {cible} » mis à la corbeille" + (f" ({texte})" if texte else "")
    elif action == "restauration":
        phrase = f"Livre « {cible} » sorti de la corbeille"
    elif action == "effacement":
        phrase = f"Livre « {cible} » effacé pour de bon" + (f" : {texte}" if texte else "")
        if "corbeille vidée" in texte:
            origine = "automatique"
    elif action == "correction":
        phrase = f"Recette « {cible} » corrigée" + (f" : {texte}" if texte else "")
    elif action == "ignore":
        phrase = f"« {cible} » écartée : ce n'est pas une recette"
    elif action == "rattachement":
        phrase = f"« {cible} » rattaché" + (f" à {texte.lstrip('→ ').strip()}" if texte else "")
    elif action == "equivalence":
        a, _, b = cible.partition(" = ")
        phrase = f"Équivalence ajoutée : {_nom_ingredient(a)} = {_nom_ingredient(b)}"
        detail.append(f"Identifiants lus : {cible}")
    elif action == "annulation":
        phrase = f"Annulation d'un geste ({_DEBUTS_ANCIENS.get(texte, texte or 'geste')} : {cible})"
    elif action == "reglage":
        m = re.match(r"repris de la stack \(([^)]*)\) au premier démarrage\s*:?\s*(.*)", texte)
        if m:
            phrase = f"« {cible} » repris de la stack au premier démarrage" + (f" : {m.group(2)}" if m.group(2) else "")
            detail.append(f"Variable lue : {m.group(1)}")
            origine = "automatique"
        else:
            phrase = f"Réglage modifié : « {cible} »" + (f" ({texte})" if texte else "")
    elif action == "restauration_reglages":
        phrase = f"Réglages restaurés depuis la {cible}" + (f" ({texte})" if texte else "")
    else:
        phrase = (action.capitalize() or "Ancienne ligne") + (f" : {cible}" if cible else "") + (f" ({texte})" if texte else "")
    phrase = _fin(_dates_communes(phrase))
    if texte and len(phrase) > 190:
        detail.append(texte)
    return {"phrase": phrase, "le": r["le"], "origine": origine, "service": None, "detail": " ; ".join(detail)}


def _cle_reprise(r: dict) -> str:
    graine = "\x1f".join(str(r.get(k) or "") for k in ("id", "le", "action", "cible", "detail"))
    return f"comptoir-{r['id']}-{hashlib.sha1(graine.encode()).hexdigest()[:12]}"


def _cles_migrees(j) -> set[str]:
    """Les clés de reprise déjà posées dans journal.db (table `migrations` du module commun)."""
    try:
        c = sqlite3.connect(f"file:{j.chemin}?mode=ro", uri=True, timeout=5)
        try:
            return {r[0] for r in c.execute("SELECT cle FROM migrations")}
        finally:
            c.close()
    except sqlite3.Error:
        return set()


def _lignes_a_reprendre(base: Base, j) -> list[dict]:
    deja = _cles_migrees(j)
    return [r for r in base.lire("SELECT id, le, action, cible, detail, annule FROM journal ORDER BY id")
            if _cle_reprise(r) not in deja]


def _reprendre_lot(j, lot: list[dict]) -> int:
    """Une ligne à la fois : une date illisible n'arrête pas les autres (la ligne entre sans date, la date d'origine en Détail).
    Une ligne qui ne passe vraiment pas est comptée dans `ECHECS_REPRISE` (elle sera retentée au prochain démarrage)."""
    n = 0
    for r in lot:
        try:
            ligne = _ligne_ancienne(r)
        except Exception as exc:                                   # noqa: BLE001
            ECHECS_REPRISE.append(f"ligne {r.get('id')} : {maison.message_erreur(exc)}")
            continue
        try:
            n += j.migrer([ligne], _cle_reprise(r))
        except Exception:                                          # noqa: BLE001 : date illisible, le plus souvent
            try:
                sans_date = {**ligne, "le": None, "detail": f"{ligne['detail']} ; date d'origine illisible : {r.get('le')}"}
                n += j.migrer([sans_date], _cle_reprise(r))
            except Exception as exc:                               # noqa: BLE001
                ECHECS_REPRISE.append(f"ligne {r.get('id')} : {maison.message_erreur(exc)}")
    return n


ECHECS_REPRISE: list[str] = []


TAILLE_LOT_REPRISE = 200


def _reprendre_ancien_historique(base: Base, j) -> int:
    """La reprise d'un seul tenant (tests, petites bases), suivie comme tâche (/health montre l'erreur). Rend le nombre de
    lignes reprises."""
    ECHECS_REPRISE.clear()
    try:
        with maison.TACHES.tour(TACHE_REPRISE):
            n = _reprendre_lot(j, _lignes_a_reprendre(base, j))
            if ECHECS_REPRISE:
                raise RuntimeError(f"{len(ECHECS_REPRISE)} ligne(s) de l'ancien historique non reprises : {ECHECS_REPRISE[0]}")
            return n
    except Exception as exc:                                       # noqa: BLE001
        log.warning("reprise de l'ancien historique ratée (%s)", maison.message_erreur(exc))
        return 0


async def _reprendre_en_fond(base: Base, j, lot: int = TAILLE_LOT_REPRISE) -> int:
    """La même reprise, hors du démarrage : par lots, dans un fil, l'appli répond (/health) pendant ce temps."""
    repris = 0
    ECHECS_REPRISE.clear()
    try:
        async with maison.TACHES.tour_async(TACHE_REPRISE):
            restantes = await asyncio.to_thread(_lignes_a_reprendre, base, j)
            for i in range(0, len(restantes), lot):
                repris += await asyncio.to_thread(_reprendre_lot, j, restantes[i:i + lot])
                await asyncio.sleep(0)
            if ECHECS_REPRISE:
                raise RuntimeError(f"{len(ECHECS_REPRISE)} ligne(s) de l'ancien historique non reprises : {ECHECS_REPRISE[0]}")
    except asyncio.CancelledError:
        raise
    except Exception as exc:                                       # noqa: BLE001
        log.warning("reprise de l'ancien historique ratée (%s)", maison.message_erreur(exc))
    return repris


# ================================================================ livres

@app.get("/api/livres")
def livres():
    return B().lire("""SELECT l.id, l.titre, l.auteur, l.a_reperes_page, l.importe_le, l.supprime_le,
                              (SELECT COUNT(*) FROM recette r WHERE r.livre_id = l.id AND r.etat != 'ignore') recettes,
                              (SELECT COUNT(*) FROM recette r WHERE r.livre_id = l.id AND r.etat = 'a_verifier') a_verifier
                       FROM livre l WHERE l.supprime_le IS NULL ORDER BY l.titre""")


@app.post("/api/livres/import")
async def importer(request: Request, nom: str = "livre.epub"):
    """0.6.5 (audit, M36) : le corps est reçu par morceaux et refusé dès qu'il dépasse 200 Mo ; la lecture du livre,
    longue, tourne dans un fil à part : le serveur continue de répondre pendant l'import."""
    contenu = await _corps(request)
    async with maison.TACHES.tour_async(TACHE_IMPORT):      # 0.7.0 : livre illisible → tâche en erreur
        return await asyncio.to_thread(_importer, contenu, nom)


async def _corps(request: Request, maximum: int | None = None) -> bytes:
    """Le fichier envoyé, refusé dès qu'il dépasse la taille permise (celle d'un livre, sauf avis contraire)."""
    maximum = maximum or TAILLE_MAX
    morceaux, taille = [], 0
    async for morceau in request.stream():
        taille += len(morceau)
        if taille > maximum:
            raise HTTPException(413, f"Fichier trop gros ({maximum // 1024 // 1024} Mo au plus).")
        morceaux.append(morceau)
    contenu = b"".join(morceaux)
    if not contenu:
        raise HTTPException(400, "Fichier vide.")
    return contenu


@app.get("/api/livres/{livre_id}/perte")
def perte_du_reimport(livre_id: int):
    """Ce que « Réimporter à neuf » fait perdre (livre actif ou à la corbeille), à montrer AVANT l'appui maintenu."""
    l = B().un("SELECT id, titre FROM livre WHERE id = ?", livre_id)
    if not l:
        raise HTTPException(404, "Livre introuvable.")
    n = lambda sql: B().un(sql, livre_id)["n"]   # noqa: E731
    return {"titre": l["titre"], "corrections": n("SELECT COUNT(*) n FROM recette WHERE livre_id = ? AND source != 'regles'"),
            "favoris": n("SELECT COUNT(*) n FROM favori f JOIN recette r ON r.id = f.recette_id WHERE r.livre_id = ?")}


@app.post("/api/livres/{livre_id}/reimporter")
async def reimporter(livre_id: int, request: Request, nom: str = "livre.epub"):
    """« Réimporter à neuf » en UN geste : le nouvel EPUB est lu d'abord ; seulement s'il est lisible, l'ancienne lecture est
    effacée et la nouvelle écrite dans une seule transaction. Une relecture ratée ne perd rien."""
    if not B().un("SELECT 1 x FROM livre WHERE id = ?", livre_id):
        raise HTTPException(404, "Livre introuvable.")
    contenu = await _corps(request)
    async with maison.TACHES.tour_async(TACHE_IMPORT):
        return await asyncio.to_thread(_importer, contenu, nom, livre_id)


def _importer(contenu: bytes, nom: str, remplace: int | None = None):
    empreinte = hashlib.sha256(contenu).hexdigest()
    deja = B().un("SELECT id, titre, supprime_le FROM livre WHERE empreinte = ?", empreinte)
    if deja and deja["id"] == remplace:
        deja = None                                          # le même fichier relu à neuf : c'est le but
    if deja and deja["supprime_le"]:
        return JSONResponse({"detail": f"« {deja['titre']} » est dans la corbeille : le restaurer plutôt que de l'importer à nouveau ?",
                             "corbeille": deja["id"]}, status_code=409)
    if deja:
        return JSONResponse({"detail": f"Ce livre est déjà importé (« {deja['titre']} »).", "deja": deja["id"]}, status_code=409)
    try:
        lu = epub.lire(contenu, ETAT["arbre"])
    except epub.LivreIllisible as e:
        raise HTTPException(422, str(e))
    cfg: Config = ETAT["cfg"]
    fichier = f"{empreinte[:16]}.epub"
    ancien = B().un("SELECT id, titre, fichier FROM livre WHERE id = ?", remplace) if remplace else None
    anciennes_photos = [p["id"] for p in B().lire("SELECT id FROM recette WHERE livre_id = ? AND photo = 1", remplace)] if ancien else []
    perdues = B().un("SELECT COUNT(*) n FROM recette WHERE livre_id = ? AND source != 'regles'", remplace)["n"] if ancien else 0
    (cfg.data / "livres" / fichier).write_bytes(contenu)
    photos: list[tuple[int, str]] = []
    with B().transaction() as cnx:
        if ancien:
            cnx.execute("DELETE FROM livre WHERE id = ?", (remplace,))       # recettes, lignes, conseils, favoris, lieux en cascade
        livre_id = cnx.execute("INSERT INTO livre (titre, auteur, fichier, empreinte, a_reperes_page, importe_le) VALUES (?, ?, ?, ?, ?, ?)",
                               (lu.titre, lu.auteur, fichier, empreinte, int(lu.a_reperes_page), maintenant())).lastrowid
        for i, r in enumerate(lu.recettes):
            etat = "valide" if r.confiance >= SEUIL_CONFIANCE else "a_verifier"
            rid = cnx.execute("""INSERT INTO recette (livre_id, ordre, titre, page_debut, page_fin, chapeau, etapes, texte_original, confiance, etat,
                                                      infos, note)
                                 VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                              (livre_id, i, r.titre, r.page_debut, r.page_fin, r.chapeau, json.dumps(r.etapes, ensure_ascii=False),
                               r.texte_original, r.confiance, etat, json.dumps(r.infos, ensure_ascii=False), r.note)).lastrowid
            for inconnu in _ecrire_lignes(cnx, rid, r.lignes):
                _question_ingredient(cnx, rid, inconnu)
            if etat == "a_verifier":
                cnx.execute("INSERT INTO a_traiter (type, recette_id, donnees, cree_le) VALUES ('recette', ?, ?, ?)",
                            (rid, json.dumps({"raisons": r.raisons}, ensure_ascii=False), maintenant()))
            _lieux_recette(cnx, rid, r.titre, " ".join([r.chapeau, *r.etapes]), r.infos.get("Origine", ""))
            if r.image and r.image in lu.images:
                photos.append((rid, r.image))
        for i, c in enumerate(lu.conseils):
            cnx.execute("INSERT INTO conseil (livre_id, ordre, titre, theme, page_debut, page_fin, contenu) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (livre_id, i, c.titre, c.theme, c.page_debut, c.page_fin, json.dumps(c.contenu, ensure_ascii=False)))
    if ancien:                                               # la transaction a réussi : seulement maintenant, les fichiers de l'ancienne lecture
        for pid in anciennes_photos:
            (cfg.data / "photos" / f"{pid}.webp").unlink(missing_ok=True)
        if ancien["fichier"] != fichier:
            (cfg.data / "livres" / ancien["fichier"]).unlink(missing_ok=True)
    for rid, image in photos:
        if epub.ecrire_photo(lu.images[image], cfg.data / "photos" / f"{rid}.webp"):
            B().ecrire("UPDATE recette SET photo = 1 WHERE id = ?", rid)
    _relier_illustrations(livre_id)
    a_verifier = sum(1 for r in lu.recettes if r.confiance < SEUIL_CONFIANCE)
    if ancien:
        _noter("effacement", f"Livre « {ancien['titre']} » relu à neuf : l'ancienne lecture est effacée"
               + (f", {perdues} correction{'s' if perdues > 1 else ''} perdue{'s' if perdues > 1 else ''}" if perdues else "") + ".",
               "ecran", service="livres")
    _noter("import", f"Livre « {lu.titre} » importé : {len(lu.recettes)} recettes"
           + (f", dont {a_verifier} à vérifier" if a_verifier else "") + f", {len(lu.conseils)} conseils"
           + ("" if lu.a_reperes_page else " ; pas de repères de page") + ".", "ecran", service="livres",
           detail=f"Fichier déposé : {nom}")
    return {"id": livre_id, "titre": lu.titre, "recettes": len(lu.recettes), "a_verifier": a_verifier, "conseils": len(lu.conseils),
            "a_reperes_page": lu.a_reperes_page, "nom_fichier": nom}


@app.get("/api/livres/{livre_id}/suppression")
def apercu_suppression(livre_id: int):
    """Ce que la suppression emporte, pour la confirmation."""
    l = B().un("SELECT id, titre FROM livre WHERE id = ? AND supprime_le IS NULL", livre_id)
    if not l:
        raise HTTPException(404, "Livre introuvable.")
    n = lambda sql: B().un(sql, livre_id)["n"]   # noqa: E731
    return {"titre": l["titre"], "recettes": n("SELECT COUNT(*) n FROM recette WHERE livre_id = ? AND etat != 'ignore'"),
            "favoris": n("SELECT COUNT(*) n FROM favori f JOIN recette r ON r.id = f.recette_id WHERE r.livre_id = ?"),
            "corrections": n("SELECT COUNT(*) n FROM recette WHERE livre_id = ? AND source != 'regles'"),
            "jours": ETAT["cfg"].corbeille_jours}


@app.delete("/api/livres/{livre_id}")
def supprimer_livre(livre_id: int):
    l = B().un("SELECT id, titre FROM livre WHERE id = ? AND supprime_le IS NULL", livre_id)
    if not l:
        raise HTTPException(404, "Livre introuvable.")
    quand = maintenant()
    B().ecrire("UPDATE livre SET supprime_le = ? WHERE id = ?", quand, livre_id)
    _noter("suppression", f"Livre « {l['titre']} » mis à la corbeille pour {ETAT['cfg'].corbeille_jours} jours.", "ecran",
           service="livres", avant={"livre": livre_id}, apres={"livre": livre_id, "supprime_le": quand}, annulable=True)
    return {"ok": True}


@app.get("/api/corbeille")
def corbeille():
    jours = ETAT["cfg"].corbeille_jours
    res = B().lire("""SELECT l.id, l.titre, l.auteur, l.supprime_le,
                             (SELECT COUNT(*) FROM recette r WHERE r.livre_id = l.id AND r.etat != 'ignore') recettes
                      FROM livre l WHERE l.supprime_le IS NOT NULL ORDER BY l.supprime_le DESC""")
    for r in res:
        r["efface_le"] = (datetime.fromisoformat(r["supprime_le"]) + timedelta(days=jours)).isoformat(timespec="seconds")
    return res


@app.delete("/api/corbeille/{livre_id}")
def effacer_livre(livre_id: int):
    """Efface tout de suite un livre de la corbeille (pour le réimporter à neuf après une nouvelle version du découpage)."""
    l = B().un("SELECT id, titre, fichier FROM livre WHERE id = ? AND supprime_le IS NOT NULL", livre_id)
    if not l:
        raise HTTPException(404, "Ce livre n'est pas dans la corbeille.")
    ETAT["travail"].effacer(l, "effacé à la main depuis la corbeille", "ecran")
    return {"ok": True}


@app.post("/api/livres/{livre_id}/restaurer")
def restaurer_livre(livre_id: int):
    l = B().un("SELECT id, titre FROM livre WHERE id = ? AND supprime_le IS NOT NULL", livre_id)
    if not l:
        raise HTTPException(404, "Ce livre n'est pas dans la corbeille.")
    B().ecrire("UPDATE livre SET supprime_le = NULL WHERE id = ?", livre_id)
    _noter("restauration", f"Livre « {l['titre']} » sorti de la corbeille.", "ecran", service="livres")
    return {"ok": True}


@app.get("/api/livres/{livre_id}/fichier")
def exporter_livre(livre_id: int):
    """Le livre EPUB déposé, tel quel (Exporter, sur la fiche « Livres » de Connexion). Une ligne au Journal."""
    l = B().un("SELECT id, titre, fichier FROM livre WHERE id = ? AND supprime_le IS NULL", livre_id)
    dossier = (ETAT["cfg"].data / "livres").resolve()
    chemin = (dossier / Path(l["fichier"]).name).resolve() if l else None
    if not l or dossier not in chemin.parents or not chemin.is_file():      # jamais hors de livres/, quoi que dise la base
        raise HTTPException(404, "Livre introuvable.")
    _noter("export", f"Livre « {l['titre']} » exporté.", "ecran", service="livres")
    nom = re.sub(r'[\\/:*?"<>|\r\n]+', " ", l["titre"]).strip() or "livre"
    return FileResponse(chemin, media_type="application/epub+zip", filename=f"{nom}.epub")


# ================================================================ recettes

def _resume(r: dict, lignes: list[dict], lieux_r: list[dict], favoris: set[int]) -> dict:
    return {"id": r["id"], "titre": r["titre"], "livre": r["livre"], "livre_id": r["livre_id"],
            "pages": epub.texte_pages(r), "photo": bool(r["photo"]), "illustration": r["illustration"], "favori": r["id"] in favoris, "note": r["note"],
            "etat": r["etat"], "sans_alcool": _sans_alcool(lignes), "base": _base_alcool(lignes),
            "evoque": [x["lieu"] for x in lieux_r if x["sorte"] == "evoque"],
            "cree_a": [x["lieu"] for x in lieux_r if x["sorte"] == "cree_a"]}


def _comprime(request: Request, donnees: dict) -> Response:
    """0.27.1 : la grosse liste part comprimée (dix fois plus petite) : hors de la maison, c'est elle qu'on attend."""
    corps = json.dumps(donnees, ensure_ascii=False, separators=(",", ":")).encode()
    if "gzip" not in request.headers.get("accept-encoding", ""):
        return Response(corps, media_type="application/json")
    return Response(gzip.compress(corps, 5), media_type="application/json", headers={"Content-Encoding": "gzip", "Vary": "Accept-Encoding"})


@app.get("/api/recettes")
def recettes(request: Request):
    lignes = _lignes_par_recette()
    favoris = {f["recette_id"] for f in B().lire("SELECT recette_id FROM favori")}
    lieux_par: dict[int, list[dict]] = {}
    for x in B().lire("SELECT * FROM lieu_recette"):
        lieux_par.setdefault(x["recette_id"], []).append(x)
    liste = sorted(B().lire(f"SELECT r.*, l.titre livre {ACTIVES}"), key=lambda r: cle_alpha(r["titre"]))
    calc = calculer(_bar(), lignes)
    arbre = ETAT["arbre"]
    bases = sorted({b for b in (_base_alcool(lignes.get(r["id"], [])) for r in liste) if b}, key=lambda b: arbre.noeuds[b].nom)
    return _comprime(request, {"recettes": [_resume(r, lignes.get(r["id"], []), lieux_par.get(r["id"], []), favoris) for r in liste],
            "faisables": calc["faisables"], "presque": calc["presque"], "debloque": calc["debloque"],
            "bases": [{"id": b, "nom": arbre.noeuds[b].nom} for b in bases]})


def _recette(recette_id: int) -> dict:
    r = B().un("SELECT r.*, l.titre livre, l.supprime_le FROM recette r JOIN livre l ON l.id = r.livre_id WHERE r.id = ?", recette_id)
    if not r or r["supprime_le"]:
        raise HTTPException(404, "Recette introuvable.")
    return r


@app.get("/api/recettes/{recette_id}")
def recette(recette_id: int):
    r = _recette(recette_id)
    arbre, lieux, bar = ETAT["arbre"], ETAT["lieux"], _bar()
    lignes = B().lire("SELECT * FROM ligne WHERE recette_id = ? ORDER BY ordre", recette_id)
    sorties = []
    for l in lignes:
        sorties.append({"texte": l["texte"], "quantite": l["quantite"], "unite": l["unite"], "nom": l["nom"],
                        "ingredient": l["ingredient"], "ingredient_nom": arbre.noeuds[l["ingredient"]].nom if l["ingredient"] in arbre.noeuds else None,
                        "facultatif": bool(l["facultatif"]), "present": bar.satisfait(l["ingredient"])})
    lieux_r = [{"lieu": x["lieu"], "sorte": x["sorte"], "source": x["source"], "preuve": x["preuve"],
                "chemin": lieux.chemin(x["lieu"])} for x in B().lire("SELECT * FROM lieu_recette WHERE recette_id = ?", recette_id)]
    return {"id": r["id"], "titre": r["titre"], "livre": r["livre"], "livre_id": r["livre_id"], "pages": epub.texte_pages(r),
            "photo": bool(r["photo"]), "illustration": r["illustration"], "fabrication": ETAT["images"].etat(recette_id), "chapeau": r["chapeau"], "etapes": json.loads(r["etapes"]), "lignes": sorties,
            "lieux": lieux_r, "favori": bool(B().un("SELECT 1 x FROM favori WHERE recette_id = ?", recette_id)),
            "etat": r["etat"], "source": r["source"], "texte_original": r["texte_original"],
            "infos": [{"nom": k, "texte": v} for k, v in json.loads(r["infos"] or "{}").items()], "note": r["note"],
            "manque": len(manquants(bar, lignes)), "sans_alcool": _sans_alcool(lignes)}


@app.post("/api/recettes/{recette_id}/favori")
def favori(recette_id: int, corps: dict = Body(...)):
    _recette(recette_id)
    if corps.get("favori"):
        B().ecrire("INSERT OR IGNORE INTO favori (recette_id, ajoute_le) VALUES (?, ?)", recette_id, maintenant())
    else:
        B().ecrire("DELETE FROM favori WHERE recette_id = ?", recette_id)
    return {"favori": bool(corps.get("favori"))}


@app.get("/api/photos/{recette_id}")
def photo(recette_id: int):
    r = _recette(recette_id)
    chemin = ETAT["cfg"].data / "photos" / f"{r['id']}.webp"
    if not r["photo"] or not chemin.is_file():
        raise HTTPException(404, "Pas de photo.")
    return FileResponse(chemin, media_type="image/webp", headers={"Cache-Control": "private, max-age=86400"})


# ================================================================ illustration fabriquée par le PC (0.14.0)

def _demande_illustration(recette_id: int) -> illustration.Demande | None:
    """Ce qu'on demanderait au PC pour cette recette, telle qu'elle est maintenant ; None : recette partie, ou aucun ingrédient connu."""
    r = B().un("SELECT titre, infos FROM recette WHERE id = ?", recette_id)
    if not r:
        return None
    lignes = B().lire("SELECT ingredient, nom, quantite, unite, facultatif FROM ligne WHERE recette_id = ? ORDER BY ordre", recette_id)
    return illustration.preparer(r["titre"], lignes, json.loads(r["infos"] or "{}"), ETAT["arbre"])


def _relier_illustrations(livre_id: int) -> int:
    """Après un import : chaque recette retrouve l'image déjà fabriquée pour le même nom et les mêmes ingrédients."""
    connues = {i["empreinte"]: i["nom"] for i in B().lire("SELECT empreinte, nom FROM illustration WHERE controle NOT IN ('douteuse', 'a-refaire')")}
    cachees = {i["empreinte"]: json.loads(i["recettes"]) for i in B().lire("SELECT empreinte, recettes FROM illustration WHERE controle = 'douteuse'")}
    trouvees = []
    for r in B().lire("SELECT id FROM recette WHERE livre_id = ?", livre_id) if connues or cachees else []:
        d = _demande_illustration(r["id"])
        if d and d.empreinte in connues:
            trouvees.append((connues[d.empreinte], r["id"]))
        elif d and d.empreinte in cachees:      # douteuse : elle attend toujours sa réponse, pour la recette réimportée
            cachees[d.empreinte].append(r["id"])
            B().ecrire("UPDATE illustration SET recettes = ? WHERE empreinte = ?", json.dumps(cachees[d.empreinte]), d.empreinte)
    with B().transaction() as cnx:
        cnx.executemany("UPDATE recette SET illustration = ? WHERE id = ?", trouvees)
    return len(trouvees)


@app.get("/api/recettes/{recette_id}/illustration")
def etat_illustration(recette_id: int):
    """Suivi de la fabrication, relu par la fiche toutes les 3 s."""
    r = _recette(recette_id)
    return {"illustration": r["illustration"], "fabrication": ETAT["images"].etat(recette_id)}


@app.post("/api/recettes/{recette_id}/illustration", status_code=202)
def fabriquer_illustration(recette_id: int):
    """« Générer » ou « Refaire » : met l'image en route et répond aussitôt. L'ancienne image reste montrée pendant ce temps."""
    _recette(recette_id)
    if not ETAT["cfg"].images_url:
        raise HTTPException(409, "Le moteur d'images du PC n'est pas réglé dans la stack.")
    if _demande_illustration(recette_id) is None:
        raise HTTPException(409, "Aucun ingrédient de cette recette n'est reconnu : corrige-la d'abord.")
    ETAT["images"].demander([recette_id])
    return etat_illustration(recette_id)


@app.delete("/api/recettes/{recette_id}/illustration")
def retirer_illustration(recette_id: int):
    """« Retirer » : la recette retrouve la photo du livre ou son initiale. Le fichier part avec la dernière recette qui le montre."""
    r = _recette(recette_id)
    nom = r["illustration"]
    ETAT["images"].oublier(recette_id)
    if nom:
        with B().transaction() as cnx:
            cnx.execute("UPDATE recette SET illustration = NULL WHERE id = ?", (recette_id,))
            reste = cnx.execute("SELECT 1 FROM recette WHERE illustration = ? LIMIT 1", (nom,)).fetchone()
            if not reste:
                cnx.execute("DELETE FROM illustration WHERE nom = ?", (nom,))
        if not reste:
            (ETAT["cfg"].data / "illustrations" / f"{nom}.webp").unlink(missing_ok=True)
        _noter("illustration", f"« {r['titre']} » : image fabriquée retirée.", "ecran", service="images")
    return etat_illustration(recette_id)


SECONDES_PAR_IMAGE = 40                                  # avant toute mesure : essais du 27/12/2026
TRAITEES_MAX = 200                                       # lignes rendues ; les nombres, eux, comptent tout


@app.get("/api/images")
def suivi_images(depuis: float = 0):
    """Cocktails › Images (0.16.0) : l'image en cours, la file, et ce que le PC a traité après `depuis` (secondes depuis 1970)."""
    file = ETAT["images"].file()                # en premier : une image finie entre-temps est déjà dans les nombres
    n = B().un("SELECT count(*) AS total, count(nom) AS reussies FROM image_traitee WHERE le > ?", depuis)
    lignes = B().lire("""SELECT t.id, t.titre, t.message, t.secondes, t.le, t.nom IS NOT NULL AS reussie, r.id AS recette, r.illustration, r.photo
                         FROM image_traitee t LEFT JOIN recette r ON r.id = t.recette_id AND r.titre = t.titre
                         WHERE t.le > ? ORDER BY t.id DESC LIMIT ?""", depuis, TRAITEES_MAX)
    c = B().un("SELECT count(*) AS recettes, count(illustration) AS avec, count(DISTINCT illustration) AS images FROM recette")
    m = B().un("SELECT avg(secondes) AS s FROM (SELECT secondes FROM image_traitee WHERE nom IS NOT NULL ORDER BY id DESC LIMIT 20)")
    return {**file, "total": n["total"], "reussies": n["reussies"], "recettes": c["recettes"], "avec_image": c["avec"], "images": c["images"],
            "secondes_par_image": round(m["s"] or SECONDES_PAR_IMAGE, 1),
            "traitees": [{**x, "reussie": bool(x["reussie"]), "photo": bool(x["photo"]),
                          "le": datetime.fromtimestamp(x["le"]).astimezone().isoformat(timespec="seconds")} for x in lignes]}


def _demander_lot(recettes: list[int], phrase: str) -> dict:
    """Ajoute un lot à la file. Une recette sans aucun ingrédient reconnu est laissée de côté et comptée."""
    if not ETAT["cfg"].images_url:
        raise HTTPException(409, "Le moteur d'images du PC n'est pas réglé dans la stack.")
    possibles = {x["recette_id"] for x in B().lire("SELECT DISTINCT recette_id FROM ligne WHERE ingredient IS NOT NULL")}
    bonnes = [r for r in dict.fromkeys(recettes) if r in possibles]
    n = ETAT["images"].demander(bonnes, lot=True)
    if n:
        _noter("illustration", f"{phrase} : {n} {'images demandées' if n > 1 else 'image demandée'} au PC.", "ecran", service="images")
    return {"ajoutees": n, "deja": len(bonnes) - n, "impossibles": len(set(recettes)) - len(bonnes)}


@app.post("/api/images", status_code=202)
def demander_images(corps: dict = Body(...)):
    """Cocktails › Choisir (0.17.0) : générer ou refaire l'image des cocktails cochés, dans l'ordre de l'écran."""
    ids = corps.get("recettes")
    if not isinstance(ids, list) or not ids or len(ids) > 10000 or not all(type(i) is int for i in ids):
        raise HTTPException(400, "Coche au moins un cocktail.")
    connues = {x["id"] for x in B().lire("SELECT id FROM recette")}
    return _demander_lot([i for i in ids if i in connues], "Cocktails cochés")


@app.post("/api/images/refaire", status_code=202)
def refaire_images():
    """Connexion › Images du PC (0.17.0) : refait toutes les images déjà générées, favoris d'abord. Une image partagée par deux
    recettes identiques n'est refaite qu'une fois. L'ancienne reste montrée jusqu'à la nouvelle."""
    ids = [x["id"] for x in B().lire("""SELECT min(r.id) AS id, max(f.recette_id IS NOT NULL) AS favori FROM recette r LEFT JOIN favori f ON f.recette_id = r.id
                                        WHERE r.illustration IS NOT NULL GROUP BY r.illustration ORDER BY favori DESC, r.titre""")]
    if not ids:
        raise HTTPException(409, "Aucune image générée pour l'instant.")
    return _demander_lot(ids, "Images déjà générées, à refaire")


@app.delete("/api/images/file")
def vider_file_images():
    """Oublie les images qui attendent ; celle que le PC peint va au bout."""
    n = ETAT["images"].vider()
    if n:
        _noter("illustration", f"File des images vidée : {n} {'images' if n > 1 else 'image'} en attente.", "ecran", service="images")
    return {"retirees": n}


# ---------------------------------------------------------------- lancer depuis Cocktails › Images (0.29.0)

def _sans_image() -> dict:
    """Les cocktails à peindre, dans l'ordre voulu : favoris, faisables avec le bar du moment, puis tous les autres.
    Une recette encore à vérifier attend sa validation ; une image douteuse attend dans À traiter ; la file est déjà en route."""
    exclues = {x["recette_id"] for x in B().lire("SELECT recette_id FROM image_file")}
    for i in B().lire("SELECT recettes FROM illustration WHERE controle = 'douteuse'"):
        exclues |= set(json.loads(i["recettes"]))
    possibles = {x["recette_id"] for x in B().lire("SELECT DISTINCT recette_id FROM ligne WHERE ingredient IS NOT NULL")}
    favoris = {f["recette_id"] for f in B().lire("SELECT recette_id FROM favori")}
    faisables = set(_calcul()["faisables"])
    groupes, a_verifier = {"favoris": [], "faisables": [], "autres": []}, 0
    for r in sorted(B().lire(f"SELECT r.id, r.titre, r.etat {ACTIVES} AND r.illustration IS NULL"), key=lambda r: (cle_alpha(r["titre"]), r["id"])):
        if r["id"] in exclues or r["id"] not in possibles:
            continue
        if r["etat"] != "valide":
            a_verifier += 1
            continue
        groupes["favoris" if r["id"] in favoris else "faisables" if r["id"] in faisables else "autres"].append(r["id"])
    return {**groupes, "a_verifier": a_verifier}


def _images_anciennes() -> tuple[list[int], set[str]]:
    """Les images qui changeraient si on les refaisait : la phrase d'aujourd'hui n'est plus celle qui les a peintes (règles
    améliorées, ou recette corrigée). Rend une recette par image, favoris d'abord, et leurs noms. Une image partagée est à jour dès
    qu'UNE de ses recettes la redemanderait pareille : sinon deux recettes aux quantités différentes se la referaient sans fin."""
    favoris = {f["recette_id"] for f in B().lire("SELECT recette_id FROM favori")}
    consignes = {i["nom"]: i["consigne"] for i in B().lire("SELECT nom, consigne FROM illustration")}
    par_image: dict[str, list[dict]] = {}
    for r in B().lire(f"SELECT r.id, r.titre, r.illustration {ACTIVES} AND r.illustration IS NOT NULL"):
        par_image.setdefault(r["illustration"], []).append(r)
    trouvees = []
    for nom, montrees in par_image.items():
        demandes = [(r, d) for r in montrees if (d := _demande_illustration(r["id"]))]
        if demandes and not any(d.consigne == consignes.get(nom) for _, d in demandes):
            r = min((r for r, _ in demandes), key=lambda r: (r["id"] not in favoris, r["id"]))
            trouvees.append((r["id"] not in favoris, cle_alpha(r["titre"]), r["id"], nom))
    trouvees.sort()
    return [t[2] for t in trouvees], {t[3] for t in trouvees}


def _images_a_controler(anciennes: set[str]) -> list[str]:
    """Jamais vues par l'IA et à jour : contrôler une image qui va être refaite ne sert à rien."""
    return [i["nom"] for i in B().lire("""SELECT DISTINCT i.nom, i.faite_le FROM illustration i JOIN recette r ON r.illustration = i.nom
                                          WHERE i.controle IN ('', 'a-refaire') AND r.id NOT IN (SELECT recette_id FROM image_file)
                                          AND i.nom NOT IN (SELECT nom FROM controle_file) ORDER BY i.faite_le, i.nom""")
            if i["nom"] not in anciennes]


@app.get("/api/images/bilan")
def bilan_images():
    """Ce qu'on peut lancer : cocktails sans image, images d'une ancienne version, images jamais contrôlées."""
    sans, (anciennes, noms) = _sans_image(), _images_anciennes()
    en_file = {x["recette_id"] for x in B().lire("SELECT recette_id FROM image_file")}
    n = {x["controle"]: x["n"] for x in B().lire("SELECT controle, count(*) AS n FROM illustration GROUP BY controle")}
    return {"sans_image": {k: len(v) if isinstance(v, list) else v for k, v in sans.items()},
            "anciennes": len([r for r in anciennes if r not in en_file]), "a_controler": len(_images_a_controler(noms)),
            "bonnes": n.get("bonne", 0) + n.get("gardee", 0), "douteuses": len(_images_douteuses()),
            "controle_regle": ETAT["images"].controleur.regle}


@app.get("/api/images/pc")
def etat_pc_images():
    """Le PC est-il prêt à peindre, et à contrôler ? Lectures courtes : la carte graphique ne travaille pas."""
    def essai(service) -> dict:
        try:
            service.contacter()
        except ErreurImage as e:
            return {"pret": False, "message": str(e)}
        return {"pret": True, "message": ""}
    return {"images": essai(ETAT["images"].moteur), "controle": essai(ETAT["images"].controleur)}


@app.post("/api/images/generer", status_code=202)
def generer_images(corps: dict = Body(default={})):
    """« Les 10 suivants » (`nombre`) ou tout, dans l'ordre : favoris, faisables, autres. PC éteint : la file l'attend."""
    nombre = corps.get("nombre")
    if nombre is not None and (type(nombre) is not int or not 1 <= nombre <= 10000):
        raise HTTPException(400, "Nombre d'images refusé.")
    s = _sans_image()
    ids = (s["favoris"] + s["faisables"] + s["autres"])[:nombre]
    if not ids:
        raise HTTPException(409, "Aucun cocktail à peindre : tous ont une image, ou attendent dans À traiter.")
    return _demander_lot(ids, "Cocktails sans image")


@app.post("/api/images/anciennes", status_code=202)
def refaire_images_anciennes():
    ids, _ = _images_anciennes()
    if not ids:
        raise HTTPException(409, "Toutes les images sont à jour.")
    return _demander_lot(ids, "Images d'une ancienne version, à refaire")


@app.post("/api/images/controler", status_code=202)
def controler_images():
    if not ETAT["images"].controleur.regle:
        raise HTTPException(409, "L'IA de contrôle n'est pas réglée dans la stack.")
    noms = _images_a_controler(_images_anciennes()[1])
    if not noms:
        raise HTTPException(409, "Aucune image à contrôler.")
    n = ETAT["images"].controler(noms)
    _noter("illustration", f"Contrôle de {n} {'images demandé' if n > 1 else 'image demandé'} à l'IA du PC.", "ecran", service="images")
    return {"ajoutees": n}


def _images_douteuses() -> list[dict]:
    """À traiter : refaites une fois et encore douteuses. Sans recette vivante, il n'y a rien à décider."""
    res = []
    for i in B().lire("SELECT empreinte, nom, raison, recettes FROM illustration WHERE controle = 'douteuse' ORDER BY faite_le"):
        for rid in json.loads(i["recettes"]):
            r = B().un(f"SELECT r.id, r.titre {ACTIVES} AND r.id = ?", rid)
            if r:
                lignes = [l["nom"] for l in B().lire("SELECT nom FROM ligne WHERE recette_id = ? ORDER BY ordre", rid) if l["nom"]]
                res.append({"type": "image", "id": i["empreinte"], "nom": i["nom"], "raison": i["raison"], "famille": famille(i["raison"]), "recette_id": rid,
                            "recette_titre": r["titre"], "ingredients": lignes})
                break
    return res


def _trancher_images(empreintes: list[str], action: str) -> dict:
    """« Garder », « Refaire » ou « Retirer » des images douteuses. Celles qui n'attendent plus de réponse sont sautées."""
    if action not in ("garder", "refaire", "retirer"):
        raise HTTPException(400, "Réponse inconnue.")
    if action == "refaire" and not ETAT["cfg"].images_url:
        raise HTTPException(409, "Le moteur d'images du PC n'est pas réglé dans la stack.")
    faites, impossibles, a_refaire, fichiers = 0, 0, [], []
    with B().transaction() as cnx:
        for empreinte in dict.fromkeys(empreintes):
            i = B().un("SELECT * FROM illustration WHERE empreinte = ? AND controle = 'douteuse'", empreinte)
            if not i:
                continue
            ids = [r for r in json.loads(i["recettes"]) if B().un("SELECT 1 FROM recette WHERE id = ?", r)]
            if action == "garder":
                cnx.execute("UPDATE illustration SET controle = 'gardee', recettes = '[]' WHERE empreinte = ?", (empreinte,))
                cnx.executemany("UPDATE recette SET illustration = ? WHERE id = ? AND illustration IS NULL", [(i["nom"], r) for r in ids])
            elif action == "refaire":
                bonne = next((r for r in ids if (d := _demande_illustration(r)) and d.empreinte == empreinte), None)
                if bonne is None:
                    impossibles += 1
                    continue
                cnx.execute("UPDATE illustration SET controle = 'a-refaire' WHERE empreinte = ?", (empreinte,))
                a_refaire.append(bonne)
            else:
                cnx.execute("DELETE FROM illustration WHERE empreinte = ?", (empreinte,))
                fichiers.append(i["nom"])
            faites += 1
    if a_refaire:
        ETAT["images"].demander(a_refaire, lot=True, suite=True)
    for nom in fichiers:
        (ETAT["cfg"].data / "illustrations" / f"{nom}.webp").unlink(missing_ok=True)
    return {"faites": faites, "impossibles": impossibles}


@app.post("/api/images/douteuses")
def trancher_images(corps: dict = Body(...)):
    """0.35.0 : une seule réponse pour toutes les images cochées dans À traiter."""
    empreintes = corps.get("images")
    if not isinstance(empreintes, list) or not empreintes or not all(isinstance(e, str) for e in empreintes):
        raise HTTPException(400, "Aucune image cochée.")
    return _trancher_images(empreintes, corps.get("action"))


@app.post("/api/images/douteuses/{empreinte}")
def trancher_image(empreinte: str, corps: dict = Body(...)):
    """La même chose pour une seule image."""
    r = _trancher_images([empreinte], corps.get("action"))
    if r["impossibles"]:
        raise HTTPException(409, "Cette image ne peut plus être refaite d'ici : ouvre la fiche du cocktail.")
    if not r["faites"]:
        raise HTTPException(404, "Cette image n'attend plus de réponse.")
    return {"ok": True}


NOM_ILLUSTRATION = re.compile(r"^[0-9a-f]{20}-\d{1,10}$")


@app.get("/api/illustrations/{nom}")
def fichier_illustration(nom: str):
    chemin = ETAT["cfg"].data / "illustrations" / f"{nom}.webp"
    if not NOM_ILLUSTRATION.match(nom) or not chemin.is_file():
        raise HTTPException(404, "Pas d'image.")
    # Une image refaite change de nom : celle-ci ne changera jamais
    return FileResponse(chemin, media_type="image/webp", headers={"Cache-Control": "private, max-age=31536000, immutable"})


@app.put("/api/recettes/{recette_id}")
def corriger(recette_id: int, corps: dict = Body(...)):
    """Correction à la main, ou validation de ce que Mistral a proposé (source = « mistral »)."""
    r = _recette(recette_id)
    titre = str(corps.get("titre") or r["titre"]).strip()
    lignes = [str(x).strip() for x in corps.get("lignes", []) if str(x).strip()]
    etapes = [str(x).strip() for x in corps.get("etapes", []) if str(x).strip()]
    if not lignes:
        raise HTTPException(400, "Une recette a au moins un ingrédient.")
    source = "mistral" if corps.get("source") == "mistral" else "main"
    avant = {"recette": recette_id, **_etat_recette(recette_id)}
    ouvertes = {q["id"] for q in B().lire("SELECT id FROM a_traiter WHERE recette_id = ? AND resolu_le IS NULL", recette_id)}
    avant["fermees"] = sorted(q["id"] for q in B().lire(
        "SELECT id FROM a_traiter WHERE type = 'recette' AND recette_id = ? AND resolu_le IS NULL", recette_id))
    with B().transaction() as cnx:
        cnx.execute("UPDATE recette SET titre = ?, chapeau = ?, etapes = ?, etat = 'valide', source = ?, modifie_le = ? WHERE id = ?",
                    (titre, str(corps.get("chapeau", r["chapeau"]) or "").strip(), json.dumps(etapes, ensure_ascii=False), source, maintenant(), recette_id))
        for inconnu in _ecrire_lignes(cnx, recette_id, lignes):
            _question_ingredient(cnx, recette_id, inconnu)
        cnx.execute("UPDATE a_traiter SET resolu_le = ? WHERE type = 'recette' AND recette_id = ? AND resolu_le IS NULL", (maintenant(), recette_id))
        if titre != r["titre"]:
            cnx.execute("DELETE FROM lieu_recette WHERE recette_id = ? AND sorte = 'evoque' AND source = 'regle'", (recette_id,))
            _lieux_recette(cnx, recette_id, titre, "")
    creees = sorted(q["id"] for q in B().lire("SELECT id FROM a_traiter WHERE recette_id = ? AND resolu_le IS NULL", recette_id)
                    if q["id"] not in ouvertes)             # les questions que CETTE correction a posées (ingrédients inconnus, lieux)
    _noter("correction", f"Recette « {titre} » corrigée" + (" : proposition de Mistral, validée." if source == "mistral" else " à la main."),
           "ecran", service="mistral" if source == "mistral" else None, avant=avant,
           apres={"recette": recette_id, **_etat_recette(recette_id), "creees": creees}, annulable=True)
    return recette(recette_id)


@app.post("/api/recettes/{recette_id}/ignorer")
def ignorer(recette_id: int):
    """« Ce n'est pas une recette » : ferme les questions de CETTE recette (découpage, origine, lieu évoqué). Une question
    d'ingrédient inconnu est partagée entre les recettes : elle reste ouverte, rattachée à une autre recette qui emploie ce nom,
    et ne se ferme que si plus aucune recette ne l'emploie. Les numéros touchés sont gardés pour « Annuler »."""
    r = _recette(recette_id)
    fermees, reaffectees = [], []
    with B().transaction() as cnx:
        cnx.execute("UPDATE recette SET etat = 'ignore', modifie_le = ? WHERE id = ?", (maintenant(), recette_id))
        for q in cnx.execute("SELECT id, type, cle FROM a_traiter WHERE recette_id = ? AND resolu_le IS NULL", (recette_id,)).fetchall():
            if q[1] in ("recette", "origine", "evoque"):
                cnx.execute("UPDATE a_traiter SET resolu_le = ? WHERE id = ?", (maintenant(), q[0]))
                fermees.append(q[0])
            elif q[1] == "ingredient":
                autre = next((x[0] for x in cnx.execute(
                    """SELECT li.recette_id, li.nom FROM ligne li JOIN recette re ON re.id = li.recette_id JOIN livre lv ON lv.id = re.livre_id
                       WHERE li.ingredient IS NULL AND li.recette_id != ? AND re.etat != 'ignore' AND lv.supprime_le IS NULL""", (recette_id,)).fetchall()
                    if normaliser(x[1]) == q[2]), None)
                if autre is None:
                    cnx.execute("UPDATE a_traiter SET resolu_le = ? WHERE id = ?", (maintenant(), q[0]))
                    fermees.append(q[0])
                else:
                    cnx.execute("UPDATE a_traiter SET recette_id = ? WHERE id = ?", (autre, q[0]))
                    reaffectees.append({"id": q[0], "de": recette_id, "vers": autre})
    _noter("ecartee", f"« {r['titre']} » écartée : ce n'est pas une recette.", "ecran",
           avant={"recette": recette_id, "etat": r["etat"], "fermees": fermees, "reaffectees": reaffectees},
           apres={"recette": recette_id, "etat": "ignore"}, annulable=True)
    return {"ok": True}


@app.post("/api/recettes/{recette_id}/mistral")
def demander_mistral(recette_id: int):
    r = _recette(recette_id)
    cfg: Config = ETAT["cfg"]
    try:
        rel = mistral.relire_recette(r["texte_original"], cfg.mistral_cle, cfg.mistral_url, cfg.mistral_modele, ETAT.get("client_mistral"))
        statut = "ok"
    except mistral.ErreurMistral as e:
        B().ecrire("INSERT INTO appel_externe (le, service, cible, statut) VALUES (?, 'mistral', ?, ?)", maintenant(), r["titre"], "erreur")
        raise HTTPException(502, str(e))
    B().ecrire("INSERT INTO appel_externe (le, service, cible, statut) VALUES (?, 'mistral', ?, ?)", maintenant(), r["titre"], statut)
    SERVICES.noter("mistral", True, "Dernière relecture réussie.")
    return {"titre": rel.titre, "lignes": rel.ingredients, "etapes": rel.etapes, "chapeau": rel.chapeau, "origine": rel.origine}


# ================================================================ bar

@app.get("/api/bar")
def bar():
    """Les ingrédients que les livres emploient, rangés catégorie > famille, avec les variantes de chaque famille."""
    arbre = ETAT["arbre"]
    presents = {r["ingredient"] for r in B().lire("SELECT ingredient FROM bar")}
    frais = {r["ingredient"] for r in B().lire("SELECT ingredient FROM frais")}
    emplois: dict[str, int] = {}
    for l in B().lire("SELECT g.ingredient, COUNT(DISTINCT g.recette_id) n FROM ligne g JOIN recette r ON r.id = g.recette_id "
                      "JOIN livre l ON l.id = r.livre_id WHERE l.supprime_le IS NULL AND r.etat != 'ignore' AND g.ingredient IS NOT NULL GROUP BY g.ingredient"):
        emplois[l["ingredient"]] = l["n"]
    familles: set[str] = set()
    for i in emplois:
        n = arbre.noeuds.get(i)
        if n and n.niveau != "categorie":
            familles.add(n.id if n.niveau == "famille" else n.parent)
    cats: dict[str, dict] = {}
    for f in familles:
        fam = arbre.noeuds[f]
        cat = arbre.noeuds[fam.categorie]
        items = [fam.id, *sorted(fam.enfants, key=lambda e: cle_alpha(arbre.noeuds[e].nom))]   # la famille, puis ses variantes de A à Z
        bloc = cats.setdefault(cat.id, {"id": cat.id, "nom": cat.nom, "familles": []})
        bloc["familles"].append({"id": fam.id, "nom": fam.nom, "ingredients": [
            {"id": i, "nom": arbre.noeuds[i].nom, "niveau": arbre.noeuds[i].niveau, "present": i in presents,
             "frais": i in frais, "frais_propose": arbre.noeuds[i].frais,
             "toujours_la": arbre.noeuds[i].toujours_la, "recettes": emplois.get(i, 0)} for i in items]})
    sortie = sorted(cats.values(), key=lambda c: cle_alpha(c["nom"]))
    for c in sortie:
        c["familles"].sort(key=lambda f: cle_alpha(f["nom"]))
    return {"categories": sortie, "faisables": len(_calcul()["faisables"])}


@app.post("/api/bar")
def cocher(corps: dict = Body(...)):
    ing = str(corps.get("ingredient", ""))
    if ing not in ETAT["arbre"].noeuds:
        raise HTTPException(404, "Ingrédient inconnu.")
    if corps.get("present"):
        B().ecrire("INSERT OR IGNORE INTO bar (ingredient, ajoute_le) VALUES (?, ?)", ing, maintenant())
    else:
        B().ecrire("DELETE FROM bar WHERE ingredient = ?", ing)
    return {"ok": True, "faisables": len(_calcul()["faisables"])}


@app.post("/api/frais")
def marquer_frais(corps: dict = Body(...)):
    ing = str(corps.get("ingredient", ""))
    if ing not in ETAT["arbre"].noeuds:
        raise HTTPException(404, "Ingrédient inconnu.")
    if corps.get("frais"):
        B().ecrire("INSERT OR IGNORE INTO frais (ingredient) VALUES (?)", ing)
    else:
        B().ecrire("DELETE FROM frais WHERE ingredient = ?", ing)
    return {"ok": True}


@app.get("/api/ingredients")
def ingredients():
    """Tout l'arbre, pour rattacher un nom inconnu ou créer une équivalence."""
    arbre = ETAT["arbre"]
    liste = [{"id": n.id, "nom": n.nom, "niveau": n.niveau, "chemin": arbre.chemin(n.id)} for n in arbre.noeuds.values()]
    return sorted(liste, key=lambda i: [cle_alpha(x) for x in i["chemin"]])        # catégorie, puis famille, puis variante


@app.get("/api/equivalences")
def equivalences():
    arbre = ETAT["arbre"]
    return [{"a": e["a"], "b": e["b"], "nom_a": arbre.noeuds[e["a"]].nom, "nom_b": arbre.noeuds[e["b"]].nom}
            for e in B().lire("SELECT * FROM equivalence") if e["a"] in arbre.noeuds and e["b"] in arbre.noeuds]


@app.post("/api/equivalences")
def ajouter_equivalence(corps: dict = Body(...)):
    a, b = str(corps.get("a", "")), str(corps.get("b", ""))
    if a == b or a not in ETAT["arbre"].noeuds or b not in ETAT["arbre"].noeuds:
        raise HTTPException(400, "Choisir deux ingrédients différents.")
    a, b = sorted((a, b))
    existait = B().un("SELECT 1 x FROM equivalence WHERE a = ? AND b = ?", a, b)
    le = instant_precis()
    B().ecrire("INSERT OR IGNORE INTO equivalence (a, b, ajoutee_le) VALUES (?, ?, ?)", a, b, le)
    if not existait:
        arbre = ETAT["arbre"]
        _noter("equivalence-ajout", f"Équivalence ajoutée : {arbre.noeuds[a].nom} = {arbre.noeuds[b].nom}.", "ecran",
               avant={"a": a, "b": b}, apres={"a": a, "b": b, "ajoutee_le": le}, annulable=True)
    return equivalences()


@app.delete("/api/equivalences/{a}/{b}")
def retirer_equivalence(a: str, b: str):
    a, b = sorted((a, b))
    existait = B().un("SELECT ajoutee_le FROM equivalence WHERE a = ? AND b = ?", a, b)
    B().ecrire("DELETE FROM equivalence WHERE a = ? AND b = ?", a, b)
    if existait:
        arbre = ETAT["arbre"]
        nom = lambda i: arbre.noeuds[i].nom if i in arbre.noeuds else "un ingrédient"   # noqa: E731
        _noter("equivalence-retrait", f"Équivalence retirée : {nom(a)} = {nom(b)}.", "ecran",
               avant={"a": a, "b": b, "ajoutee_le": existait["ajoutee_le"]}, apres={"a": a, "b": b, "presente": False}, annulable=True)
    return equivalences()


# ================================================================ À traiter

TYPES = {"commande": "Commandes des invités", "anecdote": "Anecdotes des invités", "image": "Images douteuses", "recette": "Recettes à vérifier", "ingredient": "Nouveaux ingrédients", "origine": "Origines à vérifier", "evoque": "Lieux évoqués ambigus"}


def _commandes_a_traiter() -> list[dict]:
    """0.26.0 : les commandes de la soirée ouverte que le bar n'a pas encore rendues prêtes, la plus ancienne d'abord."""
    s = S().ouverte()
    return [{**c, "type": "commande"} for c in S().commandes(s) if c["etat"] in soiree.OUVERTES] if s else []


def _elements_a_traiter() -> list[dict]:
    """Les commandes des invités, puis les questions en attente (une ligne chacune), pour l'écran ET pour l'Anneau (contrat 4)."""
    return _commandes_a_traiter() + [{**a, "type": "anecdote"} for a in S().anecdotes()] + _images_douteuses() + B().lire("""SELECT t.*, r.titre recette_titre, r.texte_original, l.titre livre FROM a_traiter t
                       LEFT JOIN recette r ON r.id = t.recette_id LEFT JOIN livre l ON l.id = r.livre_id
                       WHERE t.resolu_le IS NULL AND (t.recette_id IS NULL OR (l.supprime_le IS NULL AND r.etat != 'ignore'))
                       ORDER BY t.id""")


def _tuiles_de(elements: list[dict]) -> list[dict]:
    """Une tuile par type de question, avec son nombre : le calcul de l'écran « À traiter ». Dernière tuile, seulement si le
    dossier de données refuse l'écriture (0.11.0) : jamais acceptable."""
    tuiles = [{"type": t, "nom": nom, "nombre": sum(1 for e in elements if e["type"] == t)} for t, nom in TYPES.items()]
    if not ETAT.get("donnees_ecriture", True):
        tuiles.append({"type": ID_TUILE_DONNEES, "nom": "Dossier de données", "nombre": 1})
    return tuiles


def _tuiles_a_traiter() -> list[dict]:
    """Contrat 4 : les mêmes tuiles que l'écran, sous la forme lue par l'Anneau. L'id est celui de l'élément du DOM
    (`id="commande"`, `id="anecdote"`, `id="image"`, `id="recette"`, `id="ingredient"`, `id="origine"`, `id="evoque"`, et `id="donnees"` si le dossier de données refuse l'écriture) ;
    les libellés sont génériques."""
    return [{"id": t["type"], "nom": t["nom"], "nombre": t["nombre"]} for t in _tuiles_de(_elements_a_traiter())]


@app.get("/api/a-traiter")
def a_traiter():
    lieux = ETAT["lieux"]
    elements = _elements_a_traiter()
    arbre = ETAT["arbre"]
    inconnus: dict[str, set[int]] = {}
    for l in B().lire("SELECT recette_id, nom FROM ligne WHERE ingredient IS NULL"):
        inconnus.setdefault(normaliser(l["nom"]), set()).add(l["recette_id"])
    for e in elements:
        if e["type"] in ("commande", "anecdote", "image"):
            continue
        e["donnees"] = json.loads(e["donnees"] or "{}")
        if e["type"] == "ingredient":
            p = e["donnees"].get("proposition")
            e["donnees"]["proposition_nom"] = " › ".join(arbre.chemin(p)) if p in arbre.noeuds else None
            e["recettes"] = len(inconnus.get(e["cle"], ()))
        if e["type"] == "origine":
            for c in e["donnees"].get("candidats", []):
                c["lieu"] = lieux.connu(c)
                c["chemin"] = lieux.chemin(c["lieu"]) if c["lieu"] else None
    return {"tuiles": _tuiles_de(elements), "elements": elements}


def _resoudre(id_: int) -> None:
    B().ecrire("UPDATE a_traiter SET resolu_le = ? WHERE id = ?", maintenant(), id_)


_VERROU_LIEUX = threading.Lock()      # tout choix d'origine et son annulation écrivent l'un après l'autre
# Le Journal s'écrit hors de ce verrou : son annuleur le prend, sous le verrou du Journal.


def _encore_ouverte(id_: int) -> None:
    if not B().un("SELECT 1 x FROM a_traiter WHERE id = ? AND resolu_le IS NULL", id_):
        raise HTTPException(404, "Cette question est déjà réglée.")


def _poser_origine(t: dict, lieu: str | None, source: str, preuve: str, ajoutes: tuple = ()) -> dict:
    """Règle une question d'origine (lieu None : « Aucune »), sous _VERROU_LIEUX. Rend la ligne à écrire au Journal."""
    rid = t["recette_id"]
    avant = {"a_traiter": t["id"], "origine": None}
    if lieu:
        avant["origine"] = B().un("SELECT etat, source, preuve FROM lieu_recette WHERE recette_id = ? AND sorte = 'cree_a' AND lieu = ?", rid, lieu)
        B().ecrire("INSERT OR REPLACE INTO lieu_recette (recette_id, lieu, sorte, etat, source, preuve) VALUES (?, ?, 'cree_a', 'valide', ?, ?)",
                   rid, lieu, source, preuve)
    _resoudre(t["id"])
    titre = B().un("SELECT titre FROM recette WHERE id = ?", rid)["titre"]
    nom = " › ".join(ETAT["lieux"].chemin(lieu)) if lieu else "aucune retenue"
    mention = " (nouveau lieu ajouté)" if ajoutes else ""
    return {"phrase": f"Origine de « {titre} » : {nom}{mention}.", "avant": avant,
            "apres": {"recette": rid, "lieu": lieu, "etat": "valide", "source": source, "preuve": preuve, "ajoutes": list(ajoutes)},
            # annuler efface un lieu ajouté, ou une origine qui n'existait pas : appui maintenu
            "maintenir": bool(ajoutes) or bool(lieu and not avant["origine"])}


def _noter_origine(ligne: dict) -> None:
    _noter("origine", ligne["phrase"], "ecran", avant=ligne["avant"], apres=ligne["apres"], annulable=True,
           maintenir=ligne["maintenir"])


def _ajouter_lieu_et_origine(t: dict, donnees: dict, libelle: str) -> dict:
    """Le lieu que Comptoir ne connaît pas : situé par Wikidata, ajouté à la liste, puis posé sur la recette."""
    candidat = next((c for c in donnees.get("candidats", []) if c.get("libelle") == libelle), None)
    if candidat is None:
        raise HTTPException(400, "Lieu inconnu.")
    preuve = f"https://www.wikidata.org/wiki/{candidat.get('element')}"
    lieux: Lieux = ETAT["lieux"]
    with _VERROU_LIEUX:
        recharger_lieux()
    lieu, fiches = lieux.connu(candidat), []
    if lieu is None:                                  # Wikidata s'interroge hors du verrou
        if not R().get("recherche_web"):
            raise HTTPException(409, "La recherche dans Wikidata est coupée (Connexion) : le lieu n'est pas ajouté.")
        try:
            lieu, fiches = situer(candidat, lieux, ETAT["cfg"].wikidata_url, ETAT.get("client_wikidata"))
        except PasUnLieu:
            _noter_appel(libelle, "pas un lieu")
            raise HTTPException(422, f"D'après Wikidata, « {libelle} » n'est ni un pays, ni une région, ni une ville : "
                                     "le lieu n'est pas ajouté.") from None
        except Insituable:
            _noter_appel(libelle, "insituable")
            raise HTTPException(422, f"Wikidata ne donne pas de quoi situer « {libelle} » (pays ou coordonnées) : "
                                     "le lieu n'est pas ajouté.") from None
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError) as e:
            _noter_appel(libelle, f"erreur ({e.__class__.__name__})")
            raise HTTPException(502, "Wikidata ne répond pas : le lieu n'est pas ajouté. Réessaie plus tard.") from None
        _noter_appel(libelle, "ok")
    change = HTTPException(409, "La liste des lieux vient de changer : réessaie.")
    with _VERROU_LIEUX:
        _encore_ouverte(t["id"])                      # réglée pendant la recherche : ni second choix, ni lieu ajouté
        recharger_lieux()
        deja = lieux.connu(candidat)
        if deja:
            lieu, fiches = deja, []
        neuves = [f for f in fiches if not _lieu_existe(f["id"])]
        prevus = {f["id"] for f in neuves}
        if any(p and p not in prevus and not _lieu_existe(p) for f in neuves for p in (f["parent"],)) \
                or (lieu not in prevus and not _lieu_existe(lieu)):
            raise change
        for f in neuves:
            B().ecrire("INSERT INTO lieu_ajoute (id, nom, type, pays, parent, lat, lon, iso, element, ajoute_le) "
                       "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", f["id"], f["nom"], f["type"], f["pays"], f["parent"],
                       f["lat"], f["lon"], f["iso"], f["element"], maintenant())
        recharger_lieux()
        ajoutes = tuple(f["id"] for f in neuves)
        ligne = _poser_origine(t, lieu, "wikidata", preuve, ajoutes)
    _noter_origine(ligne)
    return {"ok": True, "lieu": lieu, "ajoutes": list(ajoutes)}


def _noter_appel(cible: str, statut: str) -> None:
    B().ecrire("INSERT INTO appel_externe (le, service, cible, statut) VALUES (?, 'wikidata', ?, ?)", maintenant(), cible, statut)


@app.post("/api/a-traiter/{id_}")
def resoudre(id_: int, corps: dict = Body(...)):
    t = B().un("SELECT * FROM a_traiter WHERE id = ? AND resolu_le IS NULL", id_)
    if not t:
        raise HTTPException(404, "Cette question est déjà réglée.")
    d = json.loads(t["donnees"] or "{}")
    arbre, lieux = ETAT["arbre"], ETAT["lieux"]
    action = corps.get("action")
    if t["type"] == "ingredient":
        if action == "ignorer":
            _resoudre(id_)
            return {"ok": True}
        ing = corps.get("ingredient")
        if action == "creer":
            parent = str(corps.get("parent", ""))
            nom = str(corps.get("nom") or d["nom"]).strip()
            if parent not in arbre.noeuds or arbre.noeuds[parent].niveau == "variante":
                raise HTTPException(400, "Choisir une catégorie ou une famille où ranger le nouvel ingrédient.")
            ing = "x-" + normaliser(nom).replace(" ", "-").replace("'", "")[:40]
            cree = None if B().un("SELECT 1 x FROM ingredient_ajoute WHERE id = ?", ing) else ing      # nouveau : « Annuler » le retire
            niveau = "famille" if arbre.noeuds[parent].niveau == "categorie" else "variante"
            B().ecrire("INSERT OR IGNORE INTO ingredient_ajoute (id, nom, parent, niveau) VALUES (?, ?, ?, ?)", ing, nom, parent, niveau)
        elif ing not in arbre.noeuds:
            raise HTTPException(400, "Choisir un ingrédient.")
        else:
            cree = None
        B().ecrire("INSERT OR REPLACE INTO alias (texte, ingredient) VALUES (?, ?)", t["cle"], ing)
        arbre = recharger_arbre()
        # Toutes les lignes qui portent ce nom, dans tous les livres, sont rattachées d'un coup
        lignes = [l for l in B().lire("SELECT id, nom, facultatif FROM ligne WHERE ingredient IS NULL") if normaliser(l["nom"]) == t["cle"]]
        for l in lignes:
            B().ecrire("UPDATE ligne SET ingredient = ?, facultatif = facultatif OR ? WHERE id = ?", ing, int(arbre.noeuds[ing].garniture), l["id"])
        _resoudre(id_)
        _noter("rattachement", f"« {d['nom']} » rattaché à {' › '.join(arbre.chemin(ing))} ({len(lignes)} ligne{'s' if len(lignes) > 1 else ''}).",
               "ecran", avant={"alias": t["cle"], "lignes": [l["id"] for l in lignes], "a_traiter": id_, "cree": cree,
                               "facultatif": {str(l["id"]): l["facultatif"] for l in lignes}},
               apres={"alias": t["cle"], "ingredient": ing, "lignes": [l["id"] for l in lignes]}, annulable=True)
        return {"ok": True, "lignes": len(lignes)}
    if t["type"] == "origine":
        if corps.get("nouveau"):
            return _ajouter_lieu_et_origine(t, d, str(corps["nouveau"]))
        lieu = corps.get("lieu")
        with _VERROU_LIEUX:
            _encore_ouverte(t["id"])
            if lieu and not _lieu_existe(lieu):
                raise HTTPException(400, "Lieu inconnu.")
            ligne = _poser_origine(t, lieu, "main" if corps.get("saisi") else d.get("source", "wikidata"), str(corps.get("preuve", "")))
        _noter_origine(ligne)
        return {"ok": True}
    if t["type"] == "evoque":
        lieu = corps.get("lieu") or (d.get("lieu") if action == "oui" else None)
        if action in ("oui", "autre") and lieu:
            if lieu not in lieux.lieux:
                raise HTTPException(400, "Lieu inconnu.")
            B().ecrire("INSERT OR REPLACE INTO lieu_recette (recette_id, lieu, sorte, etat, source) VALUES (?, ?, 'evoque', 'valide', ?)",
                       t["recette_id"], lieu, "regle" if action == "oui" else "main")
        _resoudre(id_)
        return {"ok": True}
    if t["type"] == "recette" and action == "valider":
        B().ecrire("UPDATE recette SET etat = 'valide', modifie_le = ? WHERE id = ?", maintenant(), t["recette_id"])
        _resoudre(id_)
        return {"ok": True}
    raise HTTPException(400, "Action inconnue pour cette question.")


# ================================================================ lieux

@app.get("/api/lieux")
def lieux_connus():
    lieux: Lieux = ETAT["lieux"]
    actifs = {r["id"] for r in B().lire(f"SELECT r.id {ACTIVES}")}
    compte: dict[str, dict[str, set[int]]] = {}
    for x in B().lire("SELECT recette_id, lieu, sorte FROM lieu_recette"):
        if x["recette_id"] not in actifs or x["lieu"] not in lieux.lieux:
            continue
        for anc in lieux.ancetres(x["lieu"]):        # une recette de Manhattan compte aussi pour New York et les États-Unis
            compte.setdefault(anc, {"cree_a": set(), "evoque": set()})[x["sorte"]].add(x["recette_id"])
    sortie = []
    for id_, l in lieux.lieux.items():
        c = compte.get(id_, {"cree_a": set(), "evoque": set()})
        sortie.append({"id": id_, "nom": l.nom, "type": l.type, "parent": l.parent, "pays": l.pays, "lat": l.lat, "lon": l.lon,
                       "iso": l.iso, "chemin": lieux.chemin(id_), "cree_a": sorted(c["cree_a"]), "evoque": sorted(c["evoque"])})
    return sortie


# ================================================================ conseils du livre

ORDRE_THEMES = ["Techniques", "Glace", "Verres", "Matériel", "Ingrédients", "Autres"]


@app.get("/api/conseils")
def conseils():
    """Passages des livres qui ne sont pas des recettes, rangés par thème (sans leur texte, pour la liste)."""
    liste = B().lire("""SELECT c.id, c.titre, c.theme, c.page_debut, c.page_fin, c.livre_id, l.titre livre, c.contenu
                        FROM conseil c JOIN livre l ON l.id = c.livre_id WHERE l.supprime_le IS NULL ORDER BY l.titre, c.ordre""")
    for c in liste:
        contenu = json.loads(c.pop("contenu"))
        premier = next((x["texte"] for x in contenu if x["sorte"] == "para"), "")
        c["apercu"] = premier[:160] + ("…" if len(premier) > 160 else "")
        c["pages"] = epub.texte_pages(c)
    themes = sorted({c["theme"] for c in liste}, key=lambda t: ORDRE_THEMES.index(t) if t in ORDRE_THEMES else 99)
    return {"conseils": liste, "themes": themes,
            "livres": B().un("SELECT COUNT(*) n FROM livre WHERE supprime_le IS NULL")["n"]}


@app.get("/api/conseils/{conseil_id}")
def conseil(conseil_id: int):
    c = B().un("""SELECT c.*, l.titre livre FROM conseil c JOIN livre l ON l.id = c.livre_id
                  WHERE c.id = ? AND l.supprime_le IS NULL""", conseil_id)
    if not c:
        raise HTTPException(404, "Conseil introuvable.")
    return {"id": c["id"], "titre": c["titre"], "theme": c["theme"], "livre": c["livre"], "livre_id": c["livre_id"],
            "pages": epub.texte_pages(c), "contenu": json.loads(c["contenu"])}


# Textes des fiches « Connexion » (contrat 3). Wikidata et Mistral sont des services ; les livres EPUB sont une SOURCE
# importée (0.11.0, charte § 9) : une fiche « contenu, date, Importer, Exporter, Supprimer ».
TEXTES_SOURCES = {
    "wikidata": {"role": "Lit le pays ou le lieu de création des cocktails (lecture seule, une fois par recette).",
                 "lit": "Le nom du cocktail et, s'il existe, son pays ou son lieu d'origine.",
                 "ecrit": "Rien chez Wikidata. Un lieu sûr est posé dans Comptoir ; un doute part dans À traiter.",
                 "reglage": "Sur cette fiche : « Recherche d'origine dans Wikidata »"},
    "mistral": {"role": "Relit une recette mal découpée, seulement sur ton clic ; rien n'est enregistré sans ta validation.",
                "lit": "Le texte d'une seule recette, celle que tu lui envoies depuis À traiter.",
                "ecrit": "Rien : sa proposition attend que tu la valides ou la corriges.",
                "reglage": "COMPTOIR_MISTRAL_CLE"},
    "images": {"role": "Fabrique l'image d'un cocktail sur ton clic, avec la carte graphique du PC. PC éteint : les images cochées en nombre attendent son retour.",
               "lit": "Une phrase en anglais : le verre, la couleur, les fruits et les alcools du cocktail (écrits sur les étiquettes). Ni le livre, ni sa photo.",
               "ecrit": "Rien sur le PC. L'image rendue est gardée dans le dossier de données de Comptoir.",
               "reglage": "COMPTOIR_IMAGES_URL"},
    "ollama": {"role": "Regarde les images peintes et signale les ratées, sur ton clic (Cocktails › Images). Une image douteuse est refaite une fois, puis attend dans À traiter.",
               "lit": "L'image peinte par le PC, sans le nom du cocktail ni sa recette.",
               "ecrit": "Rien sur le PC.", "reglage": "COMPTOIR_OLLAMA_URL"},
    "ha": {"role": "Te prévient sur ton téléphone quand un invité commande, et ouvre la soirée toute seule quand il y a des invités à la maison ou une soirée Douze points.",
           "lit": "Rien. C'est Home Assistant qui appelle Comptoir pour ouvrir la soirée, avec une clé qui n'ouvre rien d'autre.",
           "ecrit": "Une notification par commande : le prénom, le cocktail et le prix. Elle est retirée quand le verre est prêt.",
           "reglage": "COMPTOIR_HA_CLE"},
    "carnet": {"role": "Montre à tes invités leur prénom et leur portrait à l'ouverture du lien, et range leurs anecdotes dans les pépites de leur fiche.",
               "lit": "Le prénom, le nom et la personne d'Immich de chaque fiche. Un invité ne voit que les prénoms de ceux que tu dis présents.",
               "ecrit": "Une pépite par anecdote que tu valides dans À traiter. Rien ne part tout seul.", "reglage": "MAISON_JETON"},
    "registre": {"role": "Propose les personnes en séjour quand une soirée s'ouvre.",
                 "lit": "Le nom des personnes à la maison aujourd'hui.", "ecrit": "Rien.", "reglage": "MAISON_JETON"},
    "douze-points": {"role": "Ouvre la soirée deux heures avant l'heure écrite dans Douze points, avec ses invités jusqu'à 3 h du matin, et met en pause l'IA du PC pendant qu'elle se joue.",
                     "lit": "La date et l'heure des soirées, et le prénom des invités.", "ecrit": "Rien.", "reglage": "MAISON_JETON"},
    "immich": {"role": "Donne le portrait des présents. Sans lui, une initiale.",
               "lit": "La vignette du visage des personnes présentes.", "ecrit": "Rien.", "reglage": "COMPTOIR_IMMICH_CLE"},
    "livres": {"lit": "Les livres de cocktails que tu déposes en EPUB : le texte de chaque recette, ses pages du livre papier, "
                      "sa photo. Un livre protégé par DRM ne se lit pas.",
               "ecrit": "Rien chez un autre service. Les livres restent dans le dossier de données de Comptoir ; en supprimer un "
                        "le met à la corbeille 30 jours."},
}


def _essai_wikidata() -> tuple[bool, str]:
    """Lecture courte de Wikidata (siteinfo), rien d'écrit. Une erreur réseau remonte (httpx.HTTPError)."""
    cfg: Config = ETAT["cfg"]
    if not R().get("recherche_web"):
        return False, "Recherche coupée : réglage « Recherche d'origine dans Wikidata » de cette fiche."
    client = ETAT.get("client_wikidata") or httpx.Client(timeout=10)
    r = client.get(cfg.wikidata_url, params={"action": "query", "meta": "siteinfo", "format": "json"}, headers=ENTETES_WIKIDATA)
    return r.status_code == 200, "Wikidata répond." if r.status_code == 200 else f"Wikidata a répondu {r.status_code}."


def _essai_mistral() -> tuple[bool, str]:
    """Liste des modèles de Mistral (gratuite), rien d'envoyé à relire. Une erreur réseau remonte (httpx.HTTPError)."""
    cfg: Config = ETAT["cfg"]
    if not cfg.mistral_cle:
        return False, "Aucune clé réglée."
    client = ETAT.get("client_mistral") or httpx.Client(timeout=10)
    r = client.get(cfg.mistral_url.replace("/chat/completions", "/models"), headers={"Authorization": f"Bearer {cfg.mistral_cle}"})
    if r.status_code in (401, 403):
        return False, "Mistral refuse la clé."
    return r.status_code == 200, "Mistral répond et accepte la clé." if r.status_code == 200 else f"Mistral a répondu {r.status_code}."


def _essai_images() -> tuple[bool, str]:
    """Le PC répond-il, et accepte-t-il la clé ? Aucune image n'est demandée (la carte graphique ne travaille pas)."""
    moteur = ETAT["images"].moteur
    moteur._gardee = None                       # « Vérifier » essaie vraiment, sans l'adresse gardée
    try:
        moteur.contacter()
    except ErreurImage as e:
        return False, str(e)
    return True, "Le moteur d'images du PC répond."


def _essai_ollama() -> tuple[bool, str]:
    """L'IA répond-elle, avec un modèle qui voit ? Rien n'est chargé sur la carte graphique."""
    ia = ETAT["images"].controleur
    ia._gardee = None
    try:
        ia.contacter()
    except ErreurImage as e:
        return False, str(e)
    return True, f"L'IA du PC répond, avec {ia.modele}."


# ================================================================ fiches « Connexion » (0.8.0, contrat 3, socle 0.11.0)
# GET /api/maison/services et POST /api/maison/services/{id}/verifier (session ou ANNEAU_CLE) : écran commun
# $lib/services/Services.svelte, et fiche « État » de l'Anneau. Essais légers, rien d'écrit : Wikidata lit siteinfo,
# Mistral lit sa liste de modèles (gratuite, aucune recette envoyée). Aucun geste qui écrit : Comptoir n'écrit chez
# aucun des deux. Les livres EPUB sont une source importée (genre « source », 0.11.0) : jamais « Vérifier » ; ses
# gestes (Importer, Exporter, Supprimer) sont sur l'écran, sous la fiche.

def _contenu_livres() -> str | None:
    n = B().un("""SELECT COUNT(*) livres,
                         COALESCE(SUM((SELECT COUNT(*) FROM recette r WHERE r.livre_id = l.id AND r.etat != 'ignore')), 0) recettes
                  FROM livre l WHERE l.supprime_le IS NULL""")
    if not n or not n["livres"]:
        return None
    return f"{n['livres']} livre{'s' if n['livres'] > 1 else ''}, {n['recettes']} recette{'s' if n['recettes'] > 1 else ''}."


def _importe_livres() -> str | None:
    r = B().un("SELECT MAX(importe_le) le FROM livre WHERE supprime_le IS NULL")
    return r["le"] if r and r["le"] else None


SERVICES = maison.Services(APPLI)
SERVICES.ajouter(
    "wikidata", "Wikidata",
    lit=TEXTES_SOURCES["wikidata"]["lit"], ecrit=TEXTES_SOURCES["wikidata"]["ecrit"],
    regle=lambda: bool(R().get("recherche_web")), reglage=TEXTES_SOURCES["wikidata"]["reglage"],
    essai=_essai_wikidata, guide={"note": TEXTES_SOURCES["wikidata"]["role"]},
    reglages_lien=[("recherche_web", "Recherche d'origine dans Wikidata")])
SERVICES.ajouter(
    "mistral", "Mistral",
    lit=TEXTES_SOURCES["mistral"]["lit"], ecrit=TEXTES_SOURCES["mistral"]["ecrit"],
    regle=lambda: bool(ETAT["cfg"].mistral_cle), reglage=TEXTES_SOURCES["mistral"]["reglage"],
    essai=_essai_mistral, guide={"note": TEXTES_SOURCES["mistral"]["role"]})
SERVICES.ajouter(
    "images", "Images du PC",
    lit=TEXTES_SOURCES["images"]["lit"], ecrit=TEXTES_SOURCES["images"]["ecrit"],
    regle=lambda: bool(ETAT["cfg"].images_url), reglage=TEXTES_SOURCES["images"]["reglage"],
    essai=_essai_images, guide={"note": TEXTES_SOURCES["images"]["role"]})
SERVICES.ajouter(
    "ollama", "IA du PC",
    lit=TEXTES_SOURCES["ollama"]["lit"], ecrit=TEXTES_SOURCES["ollama"]["ecrit"],
    regle=lambda: bool(ETAT["cfg"].ollama_url), reglage=TEXTES_SOURCES["ollama"]["reglage"],
    essai=_essai_ollama, guide={"note": TEXTES_SOURCES["ollama"]["role"]})
SERVICES.ajouter(
    "ha", "Home Assistant",
    lit=TEXTES_SOURCES["ha"]["lit"], ecrit=TEXTES_SOURCES["ha"]["ecrit"],
    regle=lambda: "annonces" in ETAT and ETAT["annonces"].relie, reglage=TEXTES_SOURCES["ha"]["reglage"],
    essai=lambda: ETAT["annonces"].essai(), guide={"note": TEXTES_SOURCES["ha"]["role"]},
    reglages_lien=[("ouverture_auto", "Ouvrir la soirée toute seule")])
for _id, _nom, _genre, _cible in (("carnet", "carnet", "maison", "carnet"), ("registre", "Registre", "maison", "registre"),
                                  ("douze-points", "Douze points", "maison", "douze-points"), ("immich", "Immich", "exterieur", None)):
    SERVICES.ajouter(
        _id, _nom, genre=_genre, cible=_cible, lit=TEXTES_SOURCES[_id]["lit"], ecrit=TEXTES_SOURCES[_id]["ecrit"],
        regle=lambda q=_id: "maison" in ETAT and ETAT["maison"].relie(q.replace("-", "_")), reglage=TEXTES_SOURCES[_id]["reglage"],
        essai=lambda q=_id: ETAT["maison"].essai(q.replace("-", "_")), guide={"note": TEXTES_SOURCES[_id]["role"]})
SERVICES.ajouter(
    "livres", "Livres de cocktails", genre="source",
    lit=TEXTES_SOURCES["livres"]["lit"], ecrit=TEXTES_SOURCES["livres"]["ecrit"],
    contenu=lambda: _contenu_livres() if "base" in ETAT else None, importe_le=lambda: _importe_livres() if "base" in ETAT else None)
# Monté APRÈS la garde : le dernier middleware ajouté passe en premier.
maison.monter_services(app, SERVICES, lambda r: "sessions" in ETAT and ETAT["sessions"].connecte(r.cookies))


@app.middleware("http")
async def _meme_origine_des_fiches(request: Request, appel):
    """« Vérifier » d'une fiche (POST /api/maison/services/{id}/verifier) passe par la route du socle, montée avant la garde :
    le contrôle de même origine est refait ici (relecture d'Ultron sur Gazette 0.37.0). L'Anneau appelle depuis son serveur,
    sans en-tête de navigateur : rien à refuser."""
    if request.method not in ("GET", "HEAD", "OPTIONS") and request.url.path.startswith(maison.CHEMIN_SERVICES + "/"):
        try:
            _origine_permise(request)
        except HTTPException as exc:
            return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)
    return await appel(request)


# Contrat 4 (socle 0.12.0) : « À traiter » lu par l'Anneau, sur GET /api/maison/a-traiter (session ou ANNEAU_CLE).
A_TRAITER = maison.monter_a_traiter(app, _tuiles_a_traiter,
                                    lambda r: "sessions" in ETAT and ETAT["sessions"].connecte(r.cookies),
                                    lien="#/a-traiter")


@app.middleware("http")
async def oublier_a_traiter(request: Request, appel):
    """Après tout geste d'écriture de l'écran (réponse à une question, import, suppression, correction d'une recette,
    annulation au Journal…), l'Anneau doit voir le nouveau nombre tout de suite, pas jusqu'à une minute plus tard."""
    reponse = await appel(request)
    if request.method in ("POST", "PUT", "DELETE", "PATCH") and request.url.path.startswith("/api/") and reponse.status_code < 400:
        A_TRAITER.oublier()
    return reponse


# ================================================================ réglages d'usage, sauvegarde et restauration (contrat 1)
# Réglages internes de l'appli : les changer ou les restaurer est permis comme tout réglage (charte § 8). Un seul aujourd'hui,
# « recherche_web », qui se règle sur la fiche Wikidata de Connexion (c'est un réglage de ce lien : sa clé ne change pas).

NOMS_REGLAGES = {"recherche_web": "Recherche d'origine dans Wikidata", "nom_bar": "Nom du bar sur le ticket",
                 "adresse_invites": "Adresse des invités", "ouverture_auto": "Ouvrir la soirée toute seule"}
ADRESSE_INVITES = re.compile(r"^https?://[A-Za-z0-9.\-\[\]:]+$")
JOUR = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _texte(v) -> str:
    return "oui" if v is True else "non" if v is False else str(v)


@app.get("/api/reglages")
def lire_reglages():
    # Aucun réglage secret (REGLAGES_SECRETS est vide : la clé Mistral vit dans la stack) ; `noms` : la table des libellés,
    # la même que celle du Journal
    return {"reglages": R().vue(), "noms": NOMS_REGLAGES, "logo": _logo_version()}


def _reglages_propres(corps):
    """0.20.0 : les deux réglages de texte, nettoyés et vérifiés avant d'être gardés."""
    if not isinstance(corps, dict):
        return corps
    corps = dict(corps)
    if isinstance(corps.get("nom_bar"), str):
        corps["nom_bar"] = " ".join(corps["nom_bar"].split())[:40] or REGLAGES["nom_bar"]
    if isinstance(corps.get("adresse_invites"), str):
        corps["adresse_invites"] = corps["adresse_invites"].strip().rstrip("/")
        if corps["adresse_invites"] and not ADRESSE_INVITES.match(corps["adresse_invites"]):
            raise HTTPException(400, "Adresse des invités : http:// ou https://, puis le nom ou les chiffres, et le port. Rien après.")
    return corps


@app.put("/api/reglages")
def changer_reglages(corps=Body(...)):
    corps = _reglages_propres(corps)
    if not isinstance(corps, dict) or not corps:
        raise HTTPException(400, "Rien à changer.")
    inconnus = [k for k in corps if k not in REGLAGES]
    if inconnus:
        raise HTTPException(400, "Réglage inconnu.")
    for k, v in corps.items():
        if isinstance(REGLAGES[k], bool) and not isinstance(v, bool):
            return JSONResponse({"detail": f"« {NOMS_REGLAGES.get(k, 'Ce réglage')} » : oui ou non attendu.", "champ": k}, status_code=400)
    try:
        avant, apres = R().changer_avec_avant(corps)
    except maison.ValeurRefusee as exc:
        return JSONResponse({"detail": f"Valeur refusée : {exc}.", "champ": exc.champ}, status_code=400)
    except (TypeError, ValueError) as e:
        raise HTTPException(400, f"Valeur refusée : {e}.")
    _noter_reglages(avant, apres)
    return {"reglages": R().vue()}


@app.get("/externe/sauvegarde")
def externe_sauvegarde(request: Request):
    """Pour l'Anneau (collecte de nuit) : les réglages d'usage et la version, rien d'autre. Jeton commun seulement ;
    MAISON_JETON vide : porte fermée."""
    acceptes = maison.jetons()
    if not acceptes:
        raise HTTPException(404, "Not Found")
    if not maison.jeton_valide(maison.jeton_propose(request.headers), acceptes):
        raise HTTPException(401, "Jeton refusé.")
    return maison.sauvegarde(APPLI, __version__, R().publics(), exclus=EXCLUS_SAUVEGARDE)


def _demander_anneau(le: str = "") -> dict:
    """Lit une sauvegarde chez l'Anneau ; toute panne devient un message clair (503 injoignable, 404 rien)."""
    try:
        r = maison.lire_sauvegarde(APPLI, le, lire=ETAT.get("lire_anneau"))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise HTTPException(404, "L'Anneau n'a aucune sauvegarde de Comptoir pour ce jour." if le
                                else "L'Anneau n'a encore aucune sauvegarde de Comptoir.")
        raise HTTPException(503, f"L'Anneau a répondu {e.code} : restauration impossible pour l'instant.")
    except HTTPException:
        raise
    except Exception as e:                                     # noqa: BLE001 — Anneau injoignable, réponse illisible…
        raise HTTPException(503, f"L'Anneau est injoignable ({e.__class__.__name__}) : restauration impossible pour l'instant.")
    if not isinstance(r, dict):
        raise HTTPException(503, "Réponse de l'Anneau illisible.")
    return r


def _sauvegarde_du(le: str) -> dict:
    if not JOUR.match(le or ""):
        raise HTTPException(400, "Date attendue au format AAAA-MM-JJ.")
    r = _demander_anneau(le)
    if not isinstance(r.get("reglages"), dict):
        raise HTTPException(404, "L'Anneau n'a aucune sauvegarde de Comptoir pour ce jour.")
    return r


@app.get("/api/restaurer")
def apercu_restaurer(le: str = ""):
    """Sans « le » : les dates sauvegardées chez l'Anneau. Avec « le » : ce qui changerait (actuel → sauvegardé)."""
    if not le:
        dates = _demander_anneau().get("dates") or []
        return {"dates": [str(d) for d in dates]}
    s = _sauvegarde_du(le)
    diffs = maison.differences(R().publics(), s["reglages"], EXCLUS_SAUVEGARDE)
    for d in diffs:
        d["nom"] = _libelle_reglage(d["cle"])
    return {"le": s.get("le", le), "version": s.get("version", ""), "differences": diffs}


@app.post("/api/restaurer")
def restaurer_reglages(corps: dict = Body(...)):
    """Applique les réglages d'une sauvegarde (réglages seulement, jamais les livres ni le bar). Une ligne au Journal."""
    le = str((corps or {}).get("le", ""))
    s = _sauvegarde_du(le)
    avant: dict = {}                           # valeurs d'avant, prises sous le verrou à chaque changement
    appliques, ignores = [], []
    for d in maison.differences(R().publics(), s["reglages"], EXCLUS_SAUVEGARDE):
        try:
            d_avant, _ = R().changer_avec_avant({d["cle"]: d["sauve"]})
            avant.setdefault(d["cle"], d_avant[d["cle"]])
            appliques.append(d["cle"])
        except (TypeError, ValueError):
            ignores.append(d["cle"])          # valeur d'une ancienne version qui n'a plus le bon type
    if appliques:
        apres_tout = R().tout()
        _noter_reglages(avant, {k: apres_tout[k] for k in appliques},
                        f"Réglages restaurés depuis la sauvegarde du {historique.date_courte(le)}")
    return {"le": le, "appliques": appliques, "ignores": ignores, "reglages": R().vue()}


# ================================================================ la carte des invités (0.20.0, voir soiree.py)
# Côté bar : /api/soiree…, avec la session, comme tout le reste. Côté invités : /invites/<jeton>…, sans session ; chaque route
# vérifie le jeton elle-même et ne rend que : envies, noms de cocktails faisables, images fabriquées, prix, sa propre commande.

COOKIE_INVITE = "comptoir_invite"        # numéro au hasard : « ta commande », rien d'autre
NUMERO_INVITE = re.compile(r"^[A-Za-z0-9_-]{16,32}$")


def S() -> soiree.Soirees:
    return ETAT["soirees"]


def _commandes_reglees(ids: list[int]) -> None:
    ETAT["annonces"].retirer(ids)
    A_TRAITER.oublier()


def _destinations() -> dict[int, dict]:
    """0.27.0 : où emmène chaque cocktail de « Voyager sans bouger ». Le lieu que son nom évoque d'abord (c'est lui qui fait
    voyager), sinon celui où il a été créé ; à égalité, le plus précis. Un lieu que Comptoir ne connaît plus ne compte pas."""
    res: dict[int, tuple] = {}
    for x in B().lire("SELECT recette_id, lieu, sorte FROM lieu_recette ORDER BY lieu"):
        chemin = ETAT["lieux"].chemin(x["lieu"])
        if chemin:
            rang = (x["sorte"] == "evoque", len(chemin))
            if x["recette_id"] not in res or rang > res[x["recette_id"]][0]:
                nom = chemin[-1] if len(chemin) == 1 else f"{chemin[-1]}, {chemin[0]}"
                res[x["recette_id"]] = rang, {"nom": nom, "ne": x["sorte"] == "cree_a"}
    return {k: v for k, (_, v) in res.items()}


def _cartes_invites() -> dict[int, dict]:
    """0.33.0 : chaque geste d'un invité en a besoin ; gardé tant que rien n'a changé au bar ni dans les livres. Jamais à modifier."""
    return B().memo("cartes", (ETAT["arbre"], ETAT["lieux"].lieux), _calculer_cartes_invites)


def _preparer_la_carte() -> None:
    """Fait d'avance, à part : le premier invité n'attend pas le calcul."""
    def faire():
        try:
            _cartes_invites()
        except Exception as exc:                              # noqa: BLE001 — base fermée entre-temps : la demande suivante calculera
            log.info("carte des invités pas préparée (%s)", exc.__class__.__name__)
    if ETAT["cfg"].travail_auto:
        threading.Thread(target=faire, daemon=True, name="carte-invites").start()


def _calculer_cartes_invites() -> dict[int, dict]:
    """Les cocktails montrables : faisables avec le bar du moment, et sans question en suspens sur leur lecture."""
    lignes = _lignes_par_recette()
    faisables = set(_calcul()["faisables"])
    favoris = {f["recette_id"] for f in B().lire("SELECT recette_id FROM favori")}
    destinations = _destinations()
    res = {}
    for r in B().lire(f"SELECT r.id, r.titre, r.note, r.illustration {ACTIVES} AND r.etat = 'valide'"):
        if r["id"] in faisables:
            fav = r["id"] in favoris
            res[r["id"]] = {"id": r["id"], "titre": r["titre"], "image": r["illustration"], "favori": fav,
                            "note": r["note"] or 0, "destination": destinations.get(r["id"]),
                            **soiree.envies_de(ETAT["arbre"], {"titre": r["titre"], "favori": fav, "note": r["note"],
                                                               "lieux": int(r["id"] in destinations)}, lignes.get(r["id"], []))}
    # 0.24.0 : le même cocktail dans deux livres ne fait qu'une carte (le favori, puis celui qui a une image, puis le plus ancien)
    par_nom: dict[str, dict] = {}
    for c in sorted(res.values(), key=lambda c: (not c["favori"], not c["image"], c["id"])):
        par_nom.setdefault(normaliser(c["titre"]), c)
    return {c["id"]: c for c in par_nom.values()}


JETON_APERCU = "apercu"                  # pas un jeton : l'onglet Invités, avec la session du bar (0.23.0)


# 0.25.0 : le logo du bar vit dans le dossier de données, jamais dans le dépôt (public). Toujours réécrit en PNG par Pillow :
# aucun fichier reçu n'est servi tel quel aux invités.
LOGO_MAX, LOGO_PIXELS = 10 * 1024 * 1024, 40_000_000


def _logo() -> Path:
    return ETAT["cfg"].data / "logo-invites.png"


def _logo_version() -> int | None:
    try:
        return _logo().stat().st_mtime_ns // 1_000_000
    except OSError:
        return None


def _logo_fichier() -> FileResponse:
    if not _logo().is_file():
        raise HTTPException(404, "Pas de logo.")
    return FileResponse(_logo(), media_type="image/png", headers={"Cache-Control": "private, max-age=86400"})


def _garder_logo(contenu: bytes) -> None:
    try:
        with Image.open(io.BytesIO(contenu), formats=("PNG", "JPEG", "WEBP")) as im:
            if im.width * im.height > LOGO_PIXELS:
                raise HTTPException(400, "Image trop grande : 40 millions de pixels au plus.")
            im = im.convert("RGBA")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise HTTPException(400, "Ce fichier n'est pas une image PNG, JPEG ou WebP.") from exc
    boite = im.getchannel("A").getbbox()
    if not boite:
        raise HTTPException(400, "Cette image est entièrement transparente.")
    im = im.crop(boite)                          # les marges transparentes feraient un logo minuscule sur le ticket
    im.thumbnail((1000, 1000))
    essai = _logo().with_suffix(".tmp")
    im.save(essai, "PNG")
    essai.replace(_logo())


def _invite(jeton: str, request: Request) -> tuple[dict, bool, str]:
    if jeton == JETON_APERCU and ETAT["sessions"].connecte(request.cookies):
        return soiree.APERCU, False, ""
    entree = S().entrer(jeton)
    if not entree:
        raise HTTPException(404, "Le bar est fermé.")
    numero = request.cookies.get(COOKIE_INVITE, "")
    return *entree, numero if NUMERO_INVITE.match(numero) else ""


def _commande_vue(c: dict | None) -> dict | None:
    return c and {"id": c["id"], "titre": c["titre"], "etat": c["etat"], "prix": c["prix"]}


@app.get("/invites/{jeton}/etat")
def invites_etat(jeton: str, request: Request):
    s, tablette, numero = _invite(jeton, request)
    presentes = {e for c in _cartes_invites().values() for e in c["envies"]}
    la = _soiree_des_presents(s)
    r = JSONResponse({"presents": [{"code": p["code"], "prenom": p["prenom"], "photo": bool(p["immich_id"]) and ETAT["maison"].relie("immich")}
                                   for p in (S().presents(la) if la else [])],
                      "nom_bar": R().get("nom_bar"), "tablette": tablette, "apercu": not s["id"], "logo": _logo_version(),
                      "envies": [{k: e[k] for k in ("id", "nom", "reponse")} for e in soiree.regles()["envies"] if e["id"] in presentes],
                      "commande": _commande_vue(S().en_cours(s, numero))})
    if s["id"] and not tablette and not numero:
        r.set_cookie(COOKIE_INVITE, secrets.token_urlsafe(16), max_age=soiree.DUREE_S, path="/invites", httponly=True,
                     samesite="strict", secure=en_https(request))
    return r


@app.get("/invites/{jeton}/cocktails")
def invites_cocktails(jeton: str, request: Request, envie: str, tour: int = 0):
    s, tablette, numero = _invite(jeton, request)
    regles = soiree.regles()
    if envie not in regles["par_envie"] or not 0 <= tour < 10000:
        raise HTTPException(400, "Envie inconnue.")
    cartes = _cartes_invites()
    pause = not tablette and S().pause(s, numero)
    choix = soiree.choisir(cartes, envie, tour, s["graine"], pause)
    memes = sum(envie in c["envies"] for c in cartes.values())
    sortie = []
    for rid, montree in choix:
        c = cartes[rid]
        supplement = (regles["supplement_fort"] if montree == "fort" or pause and not c["sans_alcool"]
                      else regles["supplement_hotes"] if montree == "hotes"
                      else regles["supplements"][rid % len(regles["supplements"])])
        sortie.append({"id": rid, "nom": c["titre"], "image": c["image"], "envie": montree, "envie_nom": regles["par_envie"][montree]["nom"],
                       "ailleurs": montree != envie, "coeur": c["favori"], "supplement": supplement,
                       "alcool": c["titre_alcool"] if montree == "fort" else None,
                       # 0.27.0 : pourquoi ce cocktail est dans cette envie
                       "destination": c["destination"] if montree == "loin" else None,
                       "etoiles": c["note"] if montree == "moment" and not c["favori"] else 0,
                       "avec_alcool": envie == "sobre" and not c["sans_alcool"]})
    return {"cocktails": sortie, "autres": memes > soiree.MEMES, "pause": pause}


@app.get("/invites/{jeton}/image/{nom}")
def invites_image(jeton: str, nom: str, request: Request):
    """Les images fabriquées seulement : une photo du livre ne sort jamais par ce lien."""
    _invite(jeton, request)
    return fichier_illustration(nom)


def _soiree_des_presents(s: dict) -> dict | None:
    """L'aperçu montre les présents de la soirée ouverte, s'il y en a une."""
    return s if s["id"] else S().ouverte()


def _image_portrait(p: dict | None) -> Response:
    image = ETAT["maison"].portrait(p["immich_id"]) if p else None
    if not image:
        raise HTTPException(404, "Pas de portrait.")
    return Response(image, media_type="image/webp", headers={"Cache-Control": "private, max-age=3600"})


@app.get("/invites/{jeton}/present/{code}")
def invites_portrait(jeton: str, code: str, request: Request):
    """Le portrait d'un présent de la soirée, et de personne d'autre."""
    s, _, _ = _invite(jeton, request)
    la = _soiree_des_presents(s)
    return _image_portrait(S().present(la, code) if la else None)


@app.get("/invites/{jeton}/logo")
def invites_logo(jeton: str, request: Request):
    _invite(jeton, request)
    return _logo_fichier()


def _demande(jeton: str, request: Request, corps: dict) -> tuple[dict, bool, str, dict, str]:
    """Le début commun du tirage et de la commande : la soirée, la tablette ou non, le téléphone, le cocktail, l'envie."""
    s, tablette, numero = _invite(jeton, request)
    if s["id"] and not tablette and not numero:
        raise HTTPException(400, "Ton téléphone refuse les cookies : passe ta commande sur la tablette du bar.")
    rid, envie = corps.get("recette"), corps.get("envie")
    if type(rid) is not int:
        raise HTTPException(400, "Commande illisible.")
    c = _cartes_invites().get(rid)
    if not c or envie not in c["envies"]:
        raise HTTPException(409, "Trop tard : le bar ne peut plus faire ce cocktail. Choisis-en un autre.")
    return s, tablette, numero, c, envie


@app.post("/invites/{jeton}/prix")
def invites_prix(jeton: str, request: Request, corps: dict = Body(...)):
    """0.27.0 : la caisse tire le prix quand le cocktail est choisi. `prix` : premier tirage, second, coupon."""
    s, tablette, numero, c, envie = _demande(jeton, request, corps)
    try:
        return S().prix_de(s, S().cle(s, tablette, numero, corps.get("tirage")), c["id"], envie)
    except soiree.Refus as exc:
        raise HTTPException(409, str(exc)) from exc


@app.post("/invites/{jeton}/commandes", status_code=201)
def invites_commander(jeton: str, request: Request, corps: dict = Body(...)):
    s, tablette, numero, c, envie = _demande(jeton, request, corps)
    rang = corps.get("rang", 0)
    if type(rang) is not int:
        raise HTTPException(400, "Commande illisible.")
    if not s["id"]:
        return {"id": 0}                                     # aperçu : le bar ne reçoit rien
    try:
        id_ = S().commander(s, tablette, numero, c, envie, rang, corps.get("prenom"), corps.get("tirage"),
                            S().present(s, corps.get("present")), corps.get("anecdote"))
    except soiree.Refus as exc:
        raise HTTPException(409, str(exc)) from exc
    A_TRAITER.oublier()
    recue = S().commande(id_)
    ETAT["annonces"].commande(id_, recue["titre"], recue["prenom"], recue["prix"])
    return {"id": id_}


@app.get("/invites/{jeton}/commandes/{id_}")
def invites_suivre(jeton: str, id_: int, request: Request):
    s, _, numero = _invite(jeton, request)
    c = S().suivre(s, numero, id_)
    if not c:
        raise HTTPException(404, "Commande introuvable.")
    return _commande_vue(c)


@app.get("/invites/{jeton}")
def invites_page(jeton: str):
    """La même page pour tous les jetons : c'est /etat qui dit si le bar est ouvert."""
    page = ETAT["cfg"].static / "invites.html"
    if not page.is_file():
        return JSONResponse({"detail": "Interface non compilée."}, status_code=404)
    return FileResponse(page, headers={"Cache-Control": "no-cache"})


def _soiree_vue() -> dict:
    s = S().ouverte()
    p = ETAT["douze"]["prochaine"]                           # 0.34.0 : {heure, des, ouvre} tant que ses invités ne sont pas là
    douze = {**p, "ouvre": bool(R().get("ouverture_auto"))} if p and p["des"] > ETAT["maison"].maintenant() else None
    if not s:
        return {"ouverte": False, "commandes": [], "attente": 0, "presents": [], "presents_lus": True, "pannes": [], "douze": douze}
    commandes = S().commandes(s)
    adresse = R().get("adresse_invites")                     # revérifiée : une restauration peut remettre une vieille valeur
    return {"ouverte": True, "douze": douze, "jeton": s["jeton"], "tablette": S().tablette(), "ouverte_le": s["ouverte_le"],
            "ferme_le": s["ferme_a"], "attente": sum(c["etat"] == "attente" for c in commandes),
            "presents": [{"id": p["id"], "prenom": p["prenom"], "source": p["source"], "fiche": bool(p["personne_id"]),
                          "photo": bool(p["immich_id"]) and ETAT["maison"].relie("immich")} for p in S().presents(s)],
            "presents_lus": bool(ETAT["presents_lus"]["le"]), "pannes": ETAT["presents_lus"]["pannes"],
            "commandes": commandes, "adresse": adresse if ADRESSE_INVITES.match(adresse) else ""}


# ---------------------------------------------------------------- qui est là (0.28.0, voir presents.py)

def _lire_presents(id_soiree: int) -> None:
    trouves, pannes = ETAT["maison"].du_jour()
    s = S().ouverte()
    if s and s["id"] == id_soiree:                            # fermée pendant la lecture : rien à écrire
        try:
            S().ajouter_presents(s, trouves)
        except soiree.Refus as exc:
            pannes.append(str(exc))
        ETAT["presents_lus"] = {"le": time.time(), "pannes": pannes}


def _chercher_presents(attendre_s: float = 0) -> None:
    """Registre et Douze points sont lus à part : l'ouverture n'attend pas. `attendre_s` : pas de relecture avant ce délai."""
    s = S().ouverte()
    if not s or time.time() - ETAT["presents_lus"]["le"] < attendre_s:
        return
    if ETAT["cfg"].travail_auto:
        threading.Thread(target=_lire_presents, args=(s["id"],), daemon=True, name="presents").start()
    else:
        _lire_presents(s["id"])                               # essais : tout de suite


def suivre_douze_points() -> None:
    """0.34.0 : deux heures avant l'heure écrite dans Douze points, la soirée s'ouvre (sauf « ouverture_auto » coupé) et ses invités
    sont là ; à 3 h, ils s'en vont. Fermée à la main, elle ne se rouvre pas (`ouvrir_seule`). Douze points muet : rien ne bouge,
    sauf la fin déjà connue. Un invité ajouté en cours de soirée entre au tour suivant ; aucun n'est retiré avant la fin, car
    Douze points n'envoie plus que ceux qui sont venus dès que le dévoilement commence."""
    d, la_maison = ETAT["douze"], ETAT["maison"]
    try:
        etat = la_maison.douze_points()
    except presents.Panne as exc:
        log.info("soirée Douze points : %s", exc)
        if not d["fin"] or la_maison.maintenant() < d["fin"]:
            return
        etat = {"invites": [], "fin": 0.0, "a_l_heure": False, "prochaine": None}
    d["prochaine"], d["fin"] = etat["prochaine"], etat["fin"]
    if etat["a_l_heure"] and R().get("ouverture_auto") and S().ouvrir_seule("douze_points"):
        _noter("soiree", "Soirée ouverte toute seule : deux heures avant la soirée Douze points.", "automatique")
        _preparer_la_carte()
    s = S().ouverte()
    if not s:
        d["lus"] = None
    elif not etat["fin"]:
        d["lus"] = None
        if S().retirer_douze_points(s):
            _lire_presents(s["id"])                          # quelqu'un peut être aussi en séjour : Registre le remet
    else:
        lus = s["id"], sorted((str(i.get("personne_id") or ""), str(i.get("prenom") or "")) for i in etat["invites"])
        if lus != d["lus"]:
            _lire_presents(s["id"])
            d["lus"] = None if ETAT["presents_lus"]["pannes"] else lus


async def surveiller_douze_points() -> None:
    while True:
        try:
            async with maison.TACHES.tour_async(TACHE_DOUZE):
                await asyncio.to_thread(suivre_douze_points)
        except Exception as exc:                                  # noqa: BLE001 — la boucle ne meurt pas
            log.warning("suivi de Douze points raté (%s)", maison.message_erreur(exc))
        await asyncio.sleep(PERIODE_DOUZE_S)


def _la_soiree() -> dict:
    s = S().ouverte()
    if not s:
        raise HTTPException(409, "La soirée est fermée.")
    return s


@app.get("/api/personnes")
def lire_personnes():
    """Les fiches de carnet, pour ajouter un présent ou dire de qui vient une anecdote."""
    if not ETAT["maison"].relie("carnet"):
        return {"personnes": [], "panne": "carnet n'est pas relié."}
    try:
        gens = ETAT["maison"].personnes().values()
    except presents.Panne as exc:
        return {"personnes": [], "panne": str(exc)}
    return {"personnes": sorted(({"personne_id": p["personne_id"], "nom": p["nom"], "prenom": p["prenom"]} for p in gens), key=lambda p: cle_alpha(p["nom"])), "panne": ""}


@app.post("/api/soiree/presents")
def ajouter_present(corps: dict = Body(...)):
    s = _la_soiree()
    pid = str(corps.get("personne_id") or "")
    p = {"personne_id": "", "prenom": str(corps.get("prenom") or ""), "immich_id": "", "source": "main"}
    try:
        if pid:
            fiche = ETAT["maison"].personnes().get(pid)
            if not fiche:
                raise HTTPException(404, "Cette personne n'est plus dans carnet.")
            p = {**p, "personne_id": pid, "prenom": fiche["prenom"], "immich_id": fiche["immich_id"]}
        if not p["prenom"].strip():
            raise HTTPException(400, "Écris un prénom.")
        S().ajouter_presents(s, [p], a_la_main=True)
    except (presents.Panne, soiree.Refus) as exc:
        raise HTTPException(409, str(exc)) from exc
    return _soiree_vue()


@app.post("/api/soiree/presents/relire")
def relire_presents():
    s = _la_soiree()
    _lire_presents(s["id"])
    return _soiree_vue()


@app.delete("/api/soiree/presents/{id_}")
def retirer_present(id_: int):
    S().retirer_present(_la_soiree(), id_)
    return _soiree_vue()


@app.get("/api/soiree/presents/{id_}/portrait")
def portrait_present(id_: int):
    return _image_portrait(next((p for p in S().presents(_la_soiree()) if p["id"] == id_), None))


@app.post("/api/anecdotes/{id_}")
def envoyer_anecdote(id_: int, corps: dict = Body(...)):
    """Relue au bar : elle devient une pépite de la fiche de carnet, puis quitte Comptoir. carnet en panne : elle reste."""
    texte = " ".join(str(corps.get("texte") or "").split())
    if not texte or len(texte) > soiree.PEPITE_MAX:
        raise HTTPException(400, f"Entre 1 et {soiree.PEPITE_MAX} signes.")
    try:
        a = S().anecdote(id_)
        ETAT["maison"].ajouter_pepite(str(corps.get("personne_id") or ""), texte, a["rubrique"])
    except (presents.Panne, soiree.Refus) as exc:
        raise HTTPException(409, str(exc)) from exc
    S().effacer_anecdote(id_)
    _noter("soiree", f"Anecdote de {a['prenom'] or 'un invité'} rangée dans les pépites de carnet.")
    return {"ok": True}


@app.delete("/api/anecdotes/{id_}")
def jeter_anecdote(id_: int):
    S().effacer_anecdote(id_)
    return {"ok": True}


MOTIFS_OUVERTURE = {"sejour": "des invités sont à la maison", "douze_points": "une soirée Douze points commence"}


@app.post("/ha/soiree")
def ha_ouvrir_soiree(request: Request, corps: dict = Body(...)):
    """0.26.0 : la seule porte de Home Assistant (Authorization: Bearer <COMPTOIR_HA_CLE>). Elle ouvre, elle ne ferme pas et
    ne rend pas le lien des invités. Clé vide : porte fermée."""
    cle = ETAT["cfg"].ha_cle
    if not cle:
        raise HTTPException(404, "Not Found")
    if not maison.jeton_valide(maison.jeton_propose(request.headers), (cle,)):
        raise HTTPException(401, "Clé refusée.")
    motif = corps.get("motif")
    if not isinstance(motif, str) or motif not in MOTIFS_OUVERTURE:
        raise HTTPException(400, "Motif inconnu.")
    if R().get("ouverture_auto") and S().ouvrir_seule(motif):
        _noter("soiree", f"Soirée ouverte par Home Assistant : {MOTIFS_OUVERTURE[motif]}.")
        _preparer_la_carte()
        _chercher_presents()
    else:
        _chercher_presents(3600)                              # un séjour dure : les arrivées du jour s'ajoutent toutes les heures
    return {"ouverte": bool(S().ouverte())}


@app.get("/api/soiree")
def voir_soiree():
    return _soiree_vue()


@app.post("/api/soiree")
def changer_soiree(corps: dict = Body(...)):
    avant = S().ouverte()
    if corps.get("ouverte") is True:
        S().ouvrir()
        if not avant:
            _preparer_la_carte()
            ETAT["presents_lus"] = {"le": 0.0, "pannes": []}
            _chercher_presents()
            _noter("soiree", "Soirée ouverte : la carte des invités est accessible.")
    elif corps.get("ouverte") is False:
        S().fermer()
        if avant:
            _noter("soiree", "Soirée fermée : le lien des invités ne marche plus.")
    else:
        raise HTTPException(400, "Ouvrir ou fermer ?")
    return _soiree_vue()


@app.post("/api/soiree/tablette")
def nouvelle_tablette():
    S().tablette(nouveau=True)
    _noter("soiree", "Lien de la tablette remplacé : l'ancien ne marche plus.")
    return _soiree_vue()


@app.post("/api/soiree/commandes/{id_}")
def changer_commande(id_: int, corps: dict = Body(...)):
    try:
        S().changer(id_, str(corps.get("etat")))
    except soiree.Refus as exc:
        raise HTTPException(409, str(exc)) from exc
    return _soiree_vue()


@app.get("/api/logo")
def voir_logo():
    return _logo_fichier()


@app.post("/api/logo")
async def poser_logo(request: Request):
    contenu = await _corps(request, LOGO_MAX)
    await asyncio.to_thread(_garder_logo, contenu)
    _noter("soiree", "Logo du bar changé.")
    return {"logo": _logo_version()}


@app.delete("/api/logo")
def retirer_logo():
    if _logo().is_file():
        _logo().unlink()
        _noter("soiree", "Logo du bar retiré.")
    return {"logo": None}


@app.get("/api/prix")
def lire_prix():
    return S().prix()


@app.post("/api/prix")
def ajouter_prix(corps: dict = Body(...)):
    try:
        S().ajouter_prix(str(corps.get("famille")), corps.get("texte"))
    except soiree.Refus as exc:
        raise HTTPException(409, str(exc)) from exc
    return S().prix()


@app.post("/api/prix/remettre")
def remettre_prix():
    S().remettre_prix()
    _noter("soiree", "Prix pour rire remis comme à la livraison.")
    return S().prix()


@app.delete("/api/prix/{id_}")
def retirer_prix(id_: int):
    p = S().retirer_prix(id_)
    if p:
        _noter("soiree", f"Prix pour rire retiré : « {p['texte']} ».")
    return S().prix()


# ================================================================ journal commun (routes)
# AVANT la route qui sert l'interface (adresse fourre-tout), APRÈS la garde.
historique.monter(app, lambda r: "sessions" in ETAT and ETAT["sessions"].connecte(r.cookies), exiger_ecriture)


# ================================================================ interface

PREFIXES_MACHINE = ("api", "ha", "externe", "invites")   # socle 0.12.5 : adresses lues par des programmes, jamais la page d'accueil


@app.get("/{chemin:path}")
def interface(chemin: str):
    # socle 0.12.5 : une adresse de programme inconnue répond 404 en JSON. Avant, elle recevait index.html en 200 :
    # l'écran n'arrivait pas à lire le JSON et restait sur « Lecture… » (audit du 12/12/2026).
    if chemin.split("/", 1)[0] in PREFIXES_MACHINE:
        raise HTTPException(404, "Adresse inconnue.")
    statique: Path = ETAT["cfg"].static
    fichier = (statique / chemin).resolve() if chemin else None
    if fichier and fichier.is_file() and statique.resolve() in fichier.parents:
        # 0.33.0 : un fichier de assets/ porte son empreinte dans son nom, il ne change jamais : le téléphone ne le redemande plus
        jamais = fichier.parent == (statique / "assets").resolve()
        return FileResponse(fichier, headers={"Cache-Control": "public, max-age=31536000, immutable"} if jamais else None)
    index = statique / "index.html"
    if index.is_file():
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
    return JSONResponse({"detail": "Interface non compilée."}, status_code=404)
