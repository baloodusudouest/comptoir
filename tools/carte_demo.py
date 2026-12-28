"""Une carte assez longue pour essayer « la carte des invités » : des recettes inventées, toutes faisables, posées dans la base."""
from __future__ import annotations

from app import main
from app.base import maintenant

BAR = ("rhum-blanc", "citron-vert", "sirop-sucre", "gin-london-dry", "vermouth-rouge", "vermouth-sec", "campari", "tequila", "menthe", "citron",
       "vodka", "champagne", "creme", "liqueur-cafe", "cafe", "eau-gazeuse", "ananas", "orange", "grenadine", "amaretto", "angostura")
# nom, note, lieu évoqué, lignes
RECETTES = [
    ("Baiser du port", 3, None, ["4 cl de rhum blanc", "2 cl de jus de citron vert", "2 cl de sirop de sucre"]),
    ("Amour en cale", 3, None, ["3 cl de vodka", "6 cl de jus d'ananas", "1 cl de grenadine"]),
    ("Sexy matelot", 3, None, ["4 cl de gin", "3 cl de jus d'orange", "2 cl de Campari"]),
    ("Corps à corps", 3, None, ["4 cl de tequila", "2 cl de jus de citron vert", "2 cl de sirop de sucre"]),
    ("Love à quai", 3, None, ["3 cl de vodka", "3 cl de jus d'orange", "1 cl de grenadine"]),
    ("Dirty mouette", 3, None, ["6 cl de gin", "1 cl de vermouth sec"]),
    ("Lune de miel à Sète", 3, None, ["3 cl d'amaretto", "3 cl de jus de citron"]),
    ("Passion du capitaine", 3, None, ["4 cl de rhum blanc", "4 cl de jus d'ananas"]),
    ("Triple ancre", 3, None, ["6 cl de gin", "2 cl de Campari", "2 cl de vermouth rouge"]),
    ("Coup de bôme", 3, None, ["6 cl de tequila", "1 cl de jus de citron vert"]),
    ("Grand mât", 5, None, ["7 cl de vodka", "1 cl de vermouth sec"]),
    ("Bulle de rade", 4, None, ["2 cl de jus d'orange", "8 cl de champagne"]),
    ("Petit clapot", 4, None, ["2 cl de vermouth rouge", "10 cl d'eau gazeuse"]),
    ("Marée douce", 2, None, ["6 cl de vermouth sec", "eau gazeuse"]),
    ("Mousse sage", 4, None, ["10 cl de jus d'ananas", "2 cl de grenadine"]),
    ("Vigie fraîche", 2, None, ["3 cl de jus de citron vert", "2 cl de sirop de sucre", "8 feuilles de menthe", "10 cl d'eau gazeuse"]),
    ("Escale au Mexique", 3, "mexique", ["4 cl de tequila", "6 cl de jus d'ananas"]),
    ("Cap Cuba", 4, "cuba", ["4 cl de rhum blanc", "2 cl de jus de citron vert"]),
    ("Dessert du bosco", 3, None, ["3 cl de liqueur de café", "3 cl de crème"]),
    ("Café des quais", 4, None, ["3 cl de liqueur de café", "3 cl de vodka", "3 cl de café"]),
]


def remplir(images: bool = False) -> dict[str, int]:
    """Rend {nom: numéro}. À appeler une fois l'appli démarrée."""
    base, le = main.B(), maintenant()
    for i in BAR:
        base.ecrire("INSERT OR IGNORE INTO bar (ingredient, ajoute_le) VALUES (?, ?)", i, le)
    livre = base.ecrire("INSERT INTO livre (titre, fichier, empreinte, importe_le) VALUES ('Carte du port', 'x.epub', 'carte-demo', ?)", le)
    ids = {}
    for n, (nom, note, lieu, lignes) in enumerate(RECETTES):
        ids[nom] = base.ecrire("INSERT INTO recette (livre_id, ordre, titre, note, etapes) VALUES (?, ?, ?, ?, '[\"Texte du livre à ne pas montrer.\"]')", livre, n, nom, note)
        with base.transaction() as cnx:
            main._ecrire_lignes(cnx, ids[nom], lignes)
        if lieu:
            base.ecrire("INSERT INTO lieu_recette (recette_id, lieu, sorte, source) VALUES (?, ?, 'evoque', 'regle')", ids[nom], lieu)
    if images:                                 # démonstration : des images et quelques coups de cœur
        _peindre(ids)
        for nom in ("Baiser du port", "Sexy matelot", "Corps à corps", "Love à quai", "Dirty mouette", "Grand mât", "Cap Cuba"):
            base.ecrire("INSERT INTO favori (recette_id, ajoute_le) VALUES (?, ?)", ids[nom], le)
    return ids


def _peindre(ids: dict[str, int]) -> None:
    from PIL import Image, ImageDraw
    couleurs = [(196, 40, 44), (226, 140, 40), (240, 200, 70), (120, 160, 60), (60, 140, 160), (150, 70, 130)]
    for n, rid in enumerate(ids.values()):
        im = Image.new("RGB", (512, 512), (62 + n, 38, 30))
        d = ImageDraw.Draw(im)
        d.rectangle((0, 330, 512, 512), fill=(96, 62, 46))
        d.polygon([(150, 140), (362, 140), (256, 290)], fill=couleurs[n % 6])
        d.rectangle((250, 290, 262, 410), fill=(225, 230, 232))
        d.ellipse((190, 400, 322, 424), fill=(225, 230, 232))
        nom = f"{rid:020x}-1"
        im.save(main.ETAT["cfg"].data / "illustrations" / f"{nom}.webp")
        main.B().ecrire("UPDATE recette SET illustration = ? WHERE id = ?", nom, rid)
