"""Base SQLite de Comptoir.

Fichiers : <data>/comptoir.db, <data>/livres/<id>.epub (le livre déposé), <data>/photos/<recette>.webp,
<data>/illustrations/<empreinte>-<tirage>.webp (images fabriquées par le PC, 0.14.0).
Un livre supprimé garde ses lignes et ses fichiers pendant la durée de la corbeille (supprime_le rempli),
puis tout est effacé par la tâche de fond.
"""
from __future__ import annotations

import sqlite3
import threading
from datetime import datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS livre (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    titre TEXT NOT NULL,
    auteur TEXT NOT NULL DEFAULT '',
    fichier TEXT NOT NULL,
    empreinte TEXT NOT NULL UNIQUE,
    a_reperes_page INTEGER NOT NULL DEFAULT 0,
    importe_le TEXT NOT NULL,
    supprime_le TEXT                       -- rempli : le livre est dans la corbeille
);
CREATE TABLE IF NOT EXISTS recette (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    livre_id INTEGER NOT NULL REFERENCES livre(id) ON DELETE CASCADE,
    ordre INTEGER NOT NULL,
    titre TEXT NOT NULL,
    page_debut TEXT,
    page_fin TEXT,
    chapeau TEXT NOT NULL DEFAULT '',
    etapes TEXT NOT NULL DEFAULT '[]',     -- JSON : liste de phrases
    texte_original TEXT NOT NULL DEFAULT '',
    photo INTEGER NOT NULL DEFAULT 0,
    confiance REAL NOT NULL DEFAULT 1,
    etat TEXT NOT NULL DEFAULT 'valide',   -- a_verifier, valide, ignore
    source TEXT NOT NULL DEFAULT 'regles', -- regles, mistral, main
    modifie_le TEXT,
    infos TEXT NOT NULL DEFAULT '{}',      -- JSON : rubriques du livre (Verre, Déco, Mon avis, Origine, Variante, Autre nom)
    note INTEGER,                          -- étoiles données par le livre (1 à 5)
    illustration TEXT                      -- 0.14.0 : nom de l'image montrée (illustrations/<nom>.webp) ; vide : aucune
);
CREATE TABLE IF NOT EXISTS illustration (    -- 0.14.0 : rangée par empreinte (nom et ingrédients), jamais par numéro de recette :
    empreinte TEXT PRIMARY KEY,             -- un livre réimporté retrouve ses images (voir illustration.py)
    nom TEXT NOT NULL,
    consigne TEXT NOT NULL,
    regles INTEGER NOT NULL,
    secondes REAL,
    faite_le TEXT NOT NULL,
    controle TEXT NOT NULL DEFAULT '',      -- 0.29.0 : '' jamais vue, 'bonne', 'a-refaire', 'douteuse' (À traiter), 'gardee' (à la main)
    raison TEXT NOT NULL DEFAULT '',        -- pourquoi elle est douteuse
    essais INTEGER NOT NULL DEFAULT 0,      -- 1 : déjà refaite à la demande du contrôle
    recettes TEXT NOT NULL DEFAULT '[]'     -- JSON : recettes qui la montraient avant qu'elle soit cachée
);
CREATE TABLE IF NOT EXISTS controle_file (   -- 0.29.0 : images à montrer à l'IA de contrôle
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nom TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS image_file (      -- 0.17.0 : images demandées, pas encore faites ; survit à un redémarrage
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    recette_id INTEGER NOT NULL UNIQUE REFERENCES recette(id) ON DELETE CASCADE,
    lot INTEGER NOT NULL DEFAULT 0,         -- 1 : demandée avec d'autres ; passe après les demandes faites depuis une fiche
    suite INTEGER NOT NULL DEFAULT 0        -- 0.29.0 : 1, demandée par le contrôle ; la nouvelle image sera contrôlée à son tour
);
CREATE TABLE IF NOT EXISTS image_traitee (   -- 0.16.0 : ce que le PC a traité, réussi ou raté (Cocktails › Images)
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    recette_id INTEGER,                     -- sans clé étrangère : l'historique reste quand un livre est supprimé
    titre TEXT NOT NULL,
    nom TEXT,                               -- image fabriquée ; vide : ratée
    message TEXT NOT NULL DEFAULT '',       -- pourquoi, quand c'est raté
    secondes REAL,
    le REAL NOT NULL                        -- instant (secondes depuis 1970) : comparable quel que soit le fuseau
);
CREATE INDEX IF NOT EXISTS image_traitee_le ON image_traitee(le);
CREATE TABLE IF NOT EXISTS conseil (       -- passages du livre qui ne sont pas des recettes (glace, verres, techniques…)
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    livre_id INTEGER NOT NULL REFERENCES livre(id) ON DELETE CASCADE,
    ordre INTEGER NOT NULL,
    titre TEXT NOT NULL,
    theme TEXT NOT NULL DEFAULT 'Autres',  -- Verres, Matériel, Techniques, Glace, Ingrédients, Autres
    page_debut TEXT,
    page_fin TEXT,
    contenu TEXT NOT NULL DEFAULT '[]'     -- JSON : [{"sorte": para | li_ul | li_ol | sous_titre, "texte": …}]
);
CREATE TABLE IF NOT EXISTS ligne (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    recette_id INTEGER NOT NULL REFERENCES recette(id) ON DELETE CASCADE,
    ordre INTEGER NOT NULL,
    texte TEXT NOT NULL,
    quantite REAL,
    unite TEXT NOT NULL DEFAULT '',
    nom TEXT NOT NULL DEFAULT '',
    ingredient TEXT,                       -- identifiant de l'arbre ; vide : ingrédient inconnu
    facultatif INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS alias (          -- noms vus dans les livres, rattachés à la main
    texte TEXT PRIMARY KEY,
    ingredient TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ingredient_ajoute (   -- ingrédients créés dans l'appli (en plus de l'arbre livré)
    id TEXT PRIMARY KEY,
    nom TEXT NOT NULL,
    parent TEXT NOT NULL,
    niveau TEXT NOT NULL DEFAULT 'variante'
);
CREATE TABLE IF NOT EXISTS equivalence (
    a TEXT NOT NULL,
    b TEXT NOT NULL,
    ajoutee_le TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (a, b)
);
CREATE TABLE IF NOT EXISTS bar (
    ingredient TEXT PRIMARY KEY,
    ajoute_le TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS frais (          -- « à racheter souvent »
    ingredient TEXT PRIMARY KEY
);
CREATE TABLE IF NOT EXISTS favori (
    recette_id INTEGER PRIMARY KEY REFERENCES recette(id) ON DELETE CASCADE,
    ajoute_le TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS lieu_recette (
    recette_id INTEGER NOT NULL REFERENCES recette(id) ON DELETE CASCADE,
    lieu TEXT NOT NULL,
    sorte TEXT NOT NULL,                   -- cree_a, evoque
    etat TEXT NOT NULL DEFAULT 'sur',      -- sur, valide
    source TEXT NOT NULL,                  -- livre, wikidata, regle, main
    preuve TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (recette_id, sorte, lieu)
);
CREATE TABLE IF NOT EXISTS lieu_ajoute (    -- 0.12.0 : lieux ajoutés depuis « À traiter », situés par Wikidata
    id TEXT PRIMARY KEY,
    nom TEXT NOT NULL,
    type TEXT NOT NULL,                    -- pays, region
    pays TEXT NOT NULL,
    parent TEXT,
    lat REAL NOT NULL,
    lon REAL NOT NULL,
    iso INTEGER,
    element TEXT NOT NULL,                 -- identifiant Wikidata (Q…)
    ajoute_le TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS a_traiter (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    type TEXT NOT NULL,                    -- recette, ingredient, origine, evoque
    recette_id INTEGER REFERENCES recette(id) ON DELETE CASCADE,
    cle TEXT NOT NULL DEFAULT '',          -- pour « ingredient » : le nom lu, une seule question par nom
    donnees TEXT NOT NULL DEFAULT '{}',
    cree_le TEXT NOT NULL,
    resolu_le TEXT
);
CREATE TABLE IF NOT EXISTS journal (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    le TEXT NOT NULL,
    action TEXT NOT NULL,
    cible TEXT NOT NULL DEFAULT '',
    detail TEXT NOT NULL DEFAULT '',
    avant TEXT,                            -- JSON, pour « Annuler »
    annule INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS appel_externe (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    le TEXT NOT NULL,
    service TEXT NOT NULL,
    cible TEXT NOT NULL,
    statut TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cache_web (
    cle TEXT PRIMARY KEY,
    contenu TEXT NOT NULL,
    le TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS soiree (          -- 0.20.0 : la carte des invités (voir soiree.py) ; effacée au bout de trente jours
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    jeton TEXT NOT NULL,                    -- lien des amis (QR code), mort avec la soirée
    graine TEXT NOT NULL,                   -- tirages au sort de la soirée
    ouverte_le REAL NOT NULL,
    fermee_le REAL,
    ferme_a REAL                            -- 0.26.0 : fermeture prévue ; vide (avant 0.26) : douze heures après l'ouverture
);
CREATE TABLE IF NOT EXISTS soiree_info (     -- jeton de la tablette du bar, prix livrés déjà entrés
    cle TEXT PRIMARY KEY,
    valeur TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS prix (            -- prix pour rire, modifiables dans Réglages
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    famille TEXT NOT NULL,
    texte TEXT NOT NULL
);
DROP TABLE IF EXISTS prix_soiree;           -- 0.20.0 à 0.26.0 : un prix par cocktail, le même pour tous
CREATE TABLE IF NOT EXISTS tirage (          -- 0.27.0 : prix tirés par la caisse pour un ami et un cocktail
    soiree_id INTEGER NOT NULL REFERENCES soiree(id) ON DELETE CASCADE,
    cle TEXT NOT NULL,                      -- téléphone et rang de sa commande, ou numéro donné par la tablette
    recette_id INTEGER NOT NULL,
    sorte TEXT NOT NULL,
    rang INTEGER NOT NULL,                  -- 0 : premier tirage ; 1 : « Rejouer »
    texte TEXT NOT NULL,
    ecrire INTEGER NOT NULL DEFAULT 0,      -- 0.28.0 : une anecdote à écrire sur le ticket
    PRIMARY KEY (soiree_id, cle, recette_id, sorte, rang)
);
CREATE TABLE IF NOT EXISTS present (         -- 0.28.0 : qui est là ; l'invité se reconnaît en ouvrant le lien
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    soiree_id INTEGER NOT NULL REFERENCES soiree(id) ON DELETE CASCADE,
    code TEXT NOT NULL,                     -- au hasard : la page des invités ne voit jamais l'identifiant de carnet
    personne_id TEXT NOT NULL DEFAULT '',   -- fiche de carnet ; vide : un prénom tapé à la main
    prenom TEXT NOT NULL,
    immich_id TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL,                   -- registre, douze_points, main
    retire INTEGER NOT NULL DEFAULT 0       -- retiré au bar : la relecture suivante ne le remet pas
);
CREATE TABLE IF NOT EXISTS anecdote (        -- 0.28.0 : écrites par les invités, en attente dans À traiter ; effacées une fois réglées
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    personne_id TEXT NOT NULL DEFAULT '',
    prenom TEXT NOT NULL DEFAULT '',
    sujet TEXT NOT NULL,                    -- le prix tiré
    texte TEXT NOT NULL,
    le REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS commande (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    soiree_id INTEGER NOT NULL REFERENCES soiree(id) ON DELETE CASCADE,
    recette_id INTEGER NOT NULL,
    titre TEXT NOT NULL,
    envie TEXT NOT NULL,
    prix TEXT NOT NULL,
    prenom TEXT NOT NULL DEFAULT '',
    appareil TEXT NOT NULL DEFAULT '',      -- numéro au hasard d'un téléphone ; vide : la tablette du bar
    le REAL NOT NULL,
    etat TEXT NOT NULL DEFAULT 'attente'    -- attente, preparation, servie, annulee
);
CREATE INDEX IF NOT EXISTS commande_soiree ON commande(soiree_id);
CREATE INDEX IF NOT EXISTS recette_livre ON recette(livre_id);
CREATE INDEX IF NOT EXISTS ligne_recette ON ligne(recette_id);
CREATE INDEX IF NOT EXISTS conseil_livre ON conseil(livre_id);
"""

# Colonnes ajoutées après la 0.1 : posées sur une base existante au démarrage (les livres déjà importés restent sans rubriques
# ni conseils ; les réimporter après les avoir supprimés pour les avoir).
MIGRATIONS = [
    ("illustration", "controle", "ALTER TABLE illustration ADD COLUMN controle TEXT NOT NULL DEFAULT ''"),      # 0.29.0
    ("illustration", "raison", "ALTER TABLE illustration ADD COLUMN raison TEXT NOT NULL DEFAULT ''"),
    ("illustration", "essais", "ALTER TABLE illustration ADD COLUMN essais INTEGER NOT NULL DEFAULT 0"),
    ("illustration", "recettes", "ALTER TABLE illustration ADD COLUMN recettes TEXT NOT NULL DEFAULT '[]'"),
    ("image_file", "suite", "ALTER TABLE image_file ADD COLUMN suite INTEGER NOT NULL DEFAULT 0"),
    ("recette", "infos", "ALTER TABLE recette ADD COLUMN infos TEXT NOT NULL DEFAULT '{}'"),
    ("recette", "note", "ALTER TABLE recette ADD COLUMN note INTEGER"),
    ("recette", "illustration", "ALTER TABLE recette ADD COLUMN illustration TEXT"),          # 0.14.0
    ("tirage", "ecrire", "ALTER TABLE tirage ADD COLUMN ecrire INTEGER NOT NULL DEFAULT 0"),   # 0.28.0
    ("soiree", "ferme_a", "ALTER TABLE soiree ADD COLUMN ferme_a REAL"),                     # 0.26.0
    # 0.11.0 : l'instant précis où l'équivalence a été posée : « Annuler » sait si c'est encore CETTE équivalence
    ("equivalence", "ajoutee_le", "ALTER TABLE equivalence ADD COLUMN ajoutee_le TEXT NOT NULL DEFAULT ''"),
]


def maintenant() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def instant_precis() -> str:
    """Pour reconnaître une ligne précise (microsecondes) : deux gestes dans la même seconde restent distincts."""
    return datetime.now().astimezone().isoformat(timespec="microseconds")


TABLES_DU_BAR = ("livre", "recette", "ligne", "bar", "equivalence", "favori", "lieu_recette")


class Base:
    def __init__(self, data: Path):
        self.data = data
        self._verrou = threading.RLock()
        self._cnx = sqlite3.connect(data / "comptoir.db", check_same_thread=False)
        self._cnx.row_factory = sqlite3.Row
        self._cnx.execute("PRAGMA foreign_keys = ON")
        self._cnx.execute("PRAGMA journal_mode = WAL")
        existantes = {r[0] for r in self._cnx.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        if "recette" in existantes:            # base d'une version précédente : colonnes d'abord, puis le reste du schéma
            for table, colonne, sql in MIGRATIONS:
                if table not in existantes:
                    continue                   # table neuve : le schéma la crée avec sa colonne
                if colonne not in {r[1] for r in self._cnx.execute(f"PRAGMA table_info({table})")}:
                    self._cnx.execute(sql)
        self._cnx.executescript(SCHEMA)
        if "illustration" in existantes and "image_traitee" not in existantes:      # 0.16.0 : les images déjà faites entrent une fois
            self._cnx.execute("""INSERT INTO image_traitee (recette_id, titre, nom, secondes, le)
                SELECT min(r.id), r.titre, i.nom, i.secondes, CAST(strftime('%s', i.faite_le) AS REAL)
                FROM illustration i JOIN recette r ON r.illustration = i.nom GROUP BY i.nom ORDER BY i.faite_le""")
        # 0.33.0 : un numéro qui avance dès que change ce dont dépend « ce que le bar permet », quel que soit l'endroit du code
        # qui écrit (déclencheurs de SQLite, propres à cette connexion : rien n'est ajouté au fichier de la base)
        self._cnx.execute("PRAGMA temp_store = MEMORY")
        self._cnx.execute("CREATE TEMP TABLE revision_bar (n INTEGER NOT NULL)")
        self._cnx.execute("INSERT INTO revision_bar VALUES (0)")
        for table in TABLES_DU_BAR:
            for geste in ("INSERT", "UPDATE", "DELETE"):
                self._cnx.execute(f"CREATE TEMP TRIGGER rev_{table}_{geste} AFTER {geste} ON main.{table} "
                                  "BEGIN UPDATE revision_bar SET n = n + 1; END")
        self._cnx.commit()
        self._memo: dict[str, tuple] = {}

    def memo(self, nom: str, avec: tuple, calcul):
        """Le résultat de `calcul()`, refait seulement si le bar, les recettes ou les objets `avec` ont changé.

        Ne jamais modifier ce qu'il rend : tout le monde reçoit le même objet. Le verrou de la base est gardé pendant le calcul :
        dix invités qui arrivent ensemble ne calculent qu'une fois, et rien ne change en cours de lecture."""
        with self._verrou:
            if self._cnx.in_transaction:           # au milieu d'une écriture, qui peut encore être annulée : rien n'est gardé
                return calcul()
            n = self.un("SELECT n FROM revision_bar")["n"]
            garde = self._memo.get(nom)
            if garde and garde[0] == n and len(garde[1]) == len(avec) and all(x is y for x, y in zip(garde[1], avec)):
                return garde[2]
            res = calcul()
            self._memo[nom] = n, avec, res
            return res

    def lire(self, sql: str, *args) -> list[dict]:
        with self._verrou:
            return [dict(r) for r in self._cnx.execute(sql, args).fetchall()]

    def un(self, sql: str, *args) -> dict | None:
        r = self.lire(sql, *args)
        return r[0] if r else None

    def ecrire(self, sql: str, *args) -> int:
        with self._verrou:
            c = self._cnx.execute(sql, args)
            self._cnx.commit()
            return c.lastrowid

    def transaction(self):
        """« with base.transaction() as cnx: » : plusieurs écritures d'un coup, tout ou rien."""
        base = self

        class _T:
            def __enter__(self):
                base._verrou.acquire()
                return base._cnx

            def __exit__(self, typ, *_):
                try:
                    base._cnx.rollback() if typ else base._cnx.commit()
                finally:
                    base._verrou.release()
        return _T()

    def fermer(self) -> None:
        with self._verrou:
            self._cnx.close()

    # 0.11.0 : plus de `noter` ici. L'historique est le Journal commun (journal.db, app/journal.py). La table `journal` ci-dessus
    # n'est plus écrite : elle n'est lue qu'une fois, au démarrage, pour reprendre ses lignes dans le Journal commun.
