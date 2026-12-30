"""Configuration lue dans l'environnement du conteneur. Aucune valeur personnelle dans le code.

Les réglages d'usage (recherche d'origine dans Wikidata) ne sont plus ici depuis la 0.6 : ils vivent dans
<data>/reglages.json et se changent dans l'écran Réglages (voir REGLAGES ci-dessous et app/main.py).
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from . import maison

APPLI = "comptoir"


# Réglages d'usage (contrat de sauvegarde 1) : valeur par défaut (son type fixe celui du réglage), et l'ancienne
# variable de la stack, lue une seule fois, au premier démarrage, pour reprendre la valeur ; ensuite seul l'écran
# Réglages fait foi.
REGLAGES = {"recherche_web": True,       # origine des cocktails dans Wikidata (lecture seule)
            "nom_bar": "Bar de la maison",   # 0.20.0 : en haut du ticket des invités
            "adresse_invites": "",       # 0.20.0 : adresse mise dans le QR code ; vide : celle de la page ouverte
            "ouverture_auto": True}      # 0.26.0 : la soirée s'ouvre seule (Home Assistant : invités à la maison ; 0.34.0 : heure de Douze points)
REPRISES = {"recherche_web": "COMPTOIR_RECHERCHE_WEB"}
# Réglages secrets (charte § 3.9) : aucun. La clé de Mistral vit dans la stack (COMPTOIR_MISTRAL_CLE), celle des
# images du PC aussi (COMPTOIR_IMAGES_CLE), jamais dans reglages.json ni dans
# une réponse de l'API. La liste est explicite, même vide : un futur réglage secret y entrerait, et le test
# test_secrets_jamais_dans_l_api le vérifie.
REGLAGES_SECRETS: tuple[str, ...] = ()
# Clés qui ne sortent jamais dans une sauvegarde (aucune n'est un réglage aujourd'hui : garde-fou explicite)
EXCLUS_SAUVEGARDE = ("password", "mistral_cle", "mistral_url", "images_cle", "images_url", "images_url_secours", "ollama_url", "ollama_url_secours", "ollama_modele", "ha_url", "ha_cle", "carnet_url", "registre_url", "douze_points_url", "immich_url", "immich_cle", "data")


@dataclass(frozen=True)
class Config:
    password: str
    data: Path
    static: Path
    attente_connexion: bool = True        # délai anti-essais ; coupé dans les tests
    mistral_cle: str = ""                 # clé d'API Mistral ; vide : l'envoi d'une recette à Mistral n'est pas proposé
    mistral_url: str = "https://api.mistral.ai/v1/chat/completions"
    mistral_modele: str = "mistral-small-latest"
    wikidata_url: str = "https://www.wikidata.org/w/api.php"
    corbeille_jours: int = 30             # un livre supprimé reste restaurable ce nombre de jours
    travail_auto: bool = True             # tâches de fond (coupées dans les tests, qui les lancent à la main)
    images_url: str = ""                  # 0.14.0 : moteur d'images du PC (sd-server), par le Wi-Fi ; vide : pas de bouton « Générer »
    images_url_secours: str = ""          # le même PC par le câble, essayé seulement si le Wi-Fi ne répond pas
    images_cle: str = ""                  # clé demandée par le PC (--api-key-file)
    ollama_url: str = ""                  # 0.29.0 : IA du PC qui contrôle les images ; vide : pas de bouton « Contrôler »
    ollama_url_secours: str = ""
    ollama_modele: str = "qwen2.5vl:7b"   # un modèle qui VOIT ; celui du texte (OLLAMA_MODELE de la stack) ne convient pas
    ha_url: str = ""                      # 0.26.0 : Home Assistant (annonces.py) ; vide, ou clé vide : aucune notification
    ha_cle: str = ""                      # clé partagée avec HA : son webhook, et la porte /ha/soiree ; vide : porte fermée
    carnet_url: str = ""                  # 0.28.0 (presents.py) : prénoms et portraits des présents, et les anecdotes validées
    registre_url: str = ""                # qui est en séjour aujourd'hui
    douze_points_url: str = ""            # les invités de la soirée du jour
    immich_url: str = ""
    immich_cle: str = ""                  # clé de lecture ; vide : pas de portrait, une initiale
    changelog: Path | None = None         # 0.11.0 : CHANGELOG.md lu par /api/changelog ; None = celui de l'image (main.CHANGELOG)


def _adresse(nom: str, defaut: str) -> str:
    """Adresse d'une appli de la même stack (nom du conteneur par défaut)."""
    return (os.environ.get(nom, "").strip() or defaut).rstrip("/")


def charger() -> Config:
    mot_de_passe = maison.mot_de_passe()          # 0.6 : MAISON_PASSWORD seul (l'ancien nom n'est plus lu)
    if len(mot_de_passe) < 12:
        raise SystemExit("MAISON_PASSWORD est absent ou trop court (12 caractères au moins) : Comptoir ne démarre pas.")
    return Config(
        password=mot_de_passe,
        data=Path(os.environ.get("COMPTOIR_DATA", "/data")),
        static=Path(__file__).parent / "static",
        mistral_cle=os.environ.get("COMPTOIR_MISTRAL_CLE", "").strip(),
        mistral_url=os.environ.get("COMPTOIR_MISTRAL_URL", "https://api.mistral.ai/v1/chat/completions").strip(),
        mistral_modele=os.environ.get("COMPTOIR_MISTRAL_MODELE", "mistral-small-latest").strip(),
        images_url=os.environ.get("COMPTOIR_IMAGES_URL", "").strip(),
        images_url_secours=os.environ.get("COMPTOIR_IMAGES_URL_SECOURS", "").strip(),
        images_cle=os.environ.get("COMPTOIR_IMAGES_CLE", "").strip(),
        ollama_url=os.environ.get("COMPTOIR_OLLAMA_URL", "").strip(),
        ollama_url_secours=os.environ.get("COMPTOIR_OLLAMA_URL_SECOURS", "").strip(),
        ollama_modele=os.environ.get("COMPTOIR_OLLAMA_MODELE", "").strip() or "qwen2.5vl:7b",
        ha_url=os.environ.get("COMPTOIR_HA_URL", "").strip(),
        ha_cle=os.environ.get("COMPTOIR_HA_CLE", "").strip(),
        carnet_url=_adresse("COMPTOIR_CARNET_URL", "http://carnet:8096"),
        registre_url=_adresse("COMPTOIR_REGISTRE_URL", "http://registre:8090"),
        douze_points_url=_adresse("COMPTOIR_DOUZE_POINTS_URL", "http://douze-points:8088"),
        immich_url=_adresse("COMPTOIR_IMMICH_URL", "http://immich_server:2283"),
        immich_cle=os.environ.get("COMPTOIR_IMMICH_CLE", "").strip(),
    )
