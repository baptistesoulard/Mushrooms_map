"""Images de partage, réécrites chaque matin par l'export : l'aperçu qu'affichent les
messageries et les réseaux quand on y colle le lien d'une page (`og:image`, 1200 × 630).

`data/partage/<département>.png` et `france.png` : à gauche la carte du jour (pour chaque
pixel de 1,15 km, la meilleure des espèces), à droite la semaine espèce par espèce, aux
couleurs du site (`style.css`, vérifié par les tests). Aucun coin : des pixels de 1,15 km au plus
fin, comme la vue large de la carte.

Pour l'accueil, `carte-france.png` (toutes espèces) et `carte-france-<espèce>.png` : le verdict des
départements sur chaque carré de 9,2 km (`export_france.verdicts_carres`), aux couleurs de la carte
des départements, peint sur le cadre des contours (`carte_departements.cadre_une`) que la page pose
par-dessus.

Ne lit aucune donnée : reçoit l'aperçu du jour et les niveaux, rend des PNG.
"""
from __future__ import annotations

from datetime import date
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .pages import JOURS_COURTS, NOM, dans, date_longue

LARGEUR, HAUTEUR = 1200, 630
CARTE = (560, 430)                           # la place de la carte, à gauche, sous le titre
VIGNETTE = (560, 560)                        # la carte seule, sans cadre de contours
LARGEUR_UNE = 560                            # la carte de l'accueil, sur le cadre des contours
NETTETE_UNE = 2                              # ses images, à deux pixels par pixel affiché (écrans denses)
# Les couleurs du site (style.css) : la classe 0 de l'indice n'en a pas (transparente sur la carte).
FOND, TRAIT, TEXTE, TEXTE_2, TEXTE_3 = "#eceee2", "#c8ccb8", "#1d2530", "#4b5361", "#5c6472"
CLASSES = ["#f9d7a6", "#f2a65a", "#d9662b", "#9c3510", "#5e1b13"]   # --classe-1 à --classe-5
# Les verdicts (0 hors saison à 4 favorable), comme `.carte-deps path.n0` à `.n4` dans style.css.
NIVEAUX_COULEURS = ["#f3f1ec", "#dcd6cb", CLASSES[1], CLASSES[2], CLASSES[3]]
FORET = "#dfe6d3"                 # forêt à l'indice très faible : la forme des massifs
VOISINS = "#e6e3dc"               # la forêt des départements voisins, pour situer
POLICES = {
    False: ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf"],
    True: ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
           "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
           "C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf"],
}


@lru_cache(maxsize=None)
def police(taille: int, gras: bool = False):
    for chemin in POLICES[gras]:
        try:
            return ImageFont.truetype(chemin, taille)
        except OSError:
            continue
    return ImageFont.load_default(taille)        # Pillow ≥ 10.1 : une police vectorielle


def _rgb(hexa: str) -> tuple[int, int, int]:
    return tuple(int(hexa[i:i + 2], 16) for i in (1, 3, 5))


def classes(codes: np.ndarray, echelle: int, seuils: list[float]) -> np.ndarray:
    """Codes de l'aperçu (indice × échelle, ou au-delà hors forêt) → classe 0 à 4, -1 hors forêt."""
    k = np.searchsorted(np.asarray(seuils[:-1]), codes / echelle, side="right")
    return np.where(codes <= echelle, k, -1).astype(np.int8)


def _peindre(cl: np.ndarray, voisin: np.ndarray | None = None) -> Image.Image:
    rgb = np.empty((*cl.shape, 3), dtype=np.uint8)
    rgb[:] = _rgb(FOND)
    rgb[cl == 0] = _rgb(FORET)
    for k, c in enumerate(CLASSES, start=1):
        rgb[cl == k] = _rgb(c)
    if voisin is not None:
        rgb[voisin] = _rgb(VOISINS)
    return Image.fromarray(rgb, "RGB")


def carte_france(cl: np.ndarray, place: tuple[int, int] = CARTE) -> Image.Image:
    """Toute la France dans `place` (largeur, hauteur) : le meilleur pixel de chaque carré, pour
    que les bons massifs restent visibles une fois réduits."""
    f = int(np.ceil(max(cl.shape[1] / place[0], cl.shape[0] / place[1])))
    h, w = (cl.shape[0] // f) * f, (cl.shape[1] // f) * f
    reduite = cl[:h, :w].reshape(h // f, f, w // f, f).max(axis=(1, 3))
    img = _peindre(reduite)
    s = min(place[0] / img.width, place[1] / img.height)
    return img.resize((round(img.width * s), round(img.height * s)), Image.Resampling.NEAREST)


# Un jour presque sans rien (moins d'un carré ou département sur vingt au-dessus de « défavorable ») : le blanc
# « hors saison » et le gris « défavorable » se partagent la France le long d'une latitude, une ligne droite qui
# fait croire à une image à moitié chargée (2026-12-23). La carte les peint alors du même gris ; les mots, eux,
# ne changent pas. La même règle dans `pages.js` (départements) et `carte.js` (vue France).
CALME = 0.05


def gris_fondus(niveaux: np.ndarray) -> bool:
    n = np.asarray(niveaux)
    juges = n[n >= 0]
    return bool(juges.size) and (juges == 0).any() and (juges == 1).any() and (juges >= 2).mean() < CALME


def _dehors(vide: np.ndarray) -> np.ndarray:
    """Les pixels sans verdict reliés au bord de l'image : le tour du pays, pas les trous au milieu."""
    img = Image.fromarray(np.pad(np.where(vide, 255, 0).astype(np.uint8), 1, constant_values=255), "L").copy()
    ImageDraw.floodfill(img, (0, 0), 128)
    return np.asarray(img)[1:-1, 1:-1] == 128


def carte_niveaux(niv: np.ndarray, grille, cadre: list[float], largeur: int = LARGEUR_UNE * NETTETE_UNE
                  ) -> Image.Image:
    """La carte de l'accueil : chaque carré de `grille` à la couleur de son verdict (`niv`, -1 sans
    verdict : le fond, transparent autour du pays), peinte sur `cadre` (ouest, sud, est, nord, m Mercator) ; chaque pixel prend
    le carré où tombe son centre."""
    x0, y0, x1, y1 = cadre
    hauteur = round(largeur * (y1 - y0) / (x1 - x0))
    x = x0 + (np.arange(largeur) + 0.5) * (x1 - x0) / largeur
    y = y1 - (np.arange(hauteur) + 0.5) * (y1 - y0) / hauteur
    j = np.floor((x - grille.x0) / grille.pas).astype(np.int64)
    i = np.floor((grille.y1 - y) / grille.pas).astype(np.int64)
    dedans = ((i >= 0) & (i < grille.ny))[:, None] & ((j >= 0) & (j < grille.nx))[None, :]
    v = np.where(dedans, niv[np.clip(i, 0, grille.ny - 1)][:, np.clip(j, 0, grille.nx - 1)], -1)
    rgb = np.empty((hauteur, largeur, 4), dtype=np.uint8)
    rgb[:] = (*_rgb(FOND), 255)                              # un carré sans forêt, au milieu du pays
    rgb[_dehors(v < 0), 3] = 0                               # hors de la carte : transparent, la page dessous
    if gris_fondus(niv):
        v = np.where(v == 0, 1, v)
    for n, c in enumerate(NIVEAUX_COULEURS):
        rgb[v == n] = (*_rgb(c), 255)
    img = Image.fromarray(rgb, "RGBA")
    if gris_fondus(niv):
        d = ImageDraw.Draw(img)
        for i0, i1, j0, j1 in amas(niv >= 2):
            xs = [(grille.x0 + j * grille.pas - x0) / (x1 - x0) * largeur for j in (j0, j1 + 1)]
            ys = [(y1 - grille.y1 + i * grille.pas) / (y1 - y0) * hauteur for i in (i0, i1 + 1)]
            rayon = max(xs[1] - xs[0], ys[1] - ys[0]) / 2 * 1.2 + largeur / 80
            cx, cy = sum(xs) / 2, sum(ys) / 2
            d.ellipse([cx - rayon, cy - rayon, cx + rayon, cy + rayon], outline=(*_rgb(NIVEAUX_COULEURS[3]), 255),   # lu aussi sur fond sombre
                      width=max(2, round(largeur / 350)))
    return img


# Au-delà, des cercles partout ne montreraient plus rien.
CERCLES_MAX = 4


def amas(masque: np.ndarray, portee: int = 3) -> list[tuple[int, int, int, int]]:
    """Les groupes de carrés à moins de `portee` les uns des autres, en (i0, i1, j0, j1) : les endroits à
    cerner. Un carré isolé ne compte que s'il n'y a rien de plus grand ; rien s'il y en a trop."""
    reste = set(zip(*(int_.tolist() for int_ in np.nonzero(masque))))
    groupes = []
    while reste:
        groupe, a_voir = [], [reste.pop()]
        while a_voir:
            i, j = a_voir.pop()
            groupe.append((i, j))
            proches = [p for p in reste if abs(p[0] - i) <= portee and abs(p[1] - j) <= portee]
            reste.difference_update(proches)
            a_voir += proches
        groupes.append(groupe)
    groupes = [g for g in groupes if len(g) > 1] or groupes
    if len(groupes) > CERCLES_MAX:
        return []
    return sorted((min(i for i, _ in g), max(i for i, _ in g), min(j for _, j in g), max(j for _, j in g))
                  for g in groupes)


def carte_cadre(cl: np.ndarray, grille, cadre: list[float], largeur: int = LARGEUR_UNE) -> Image.Image:
    """La carte de l'accueil, peinte sur `cadre` (ouest, sud, est, nord, m Mercator : celui des
    contours des départements) pour qu'ils s'y posent exactement. Chaque pixel prend le meilleur
    des pixels de l'aperçu (`grille`) dont le centre y tombe, comme `carte_france`."""
    x0, y0, x1, y1 = cadre
    hauteur = round(largeur * (y1 - y0) / (x1 - x0))
    j = np.floor((grille.centres_x() - x0) / (x1 - x0) * largeur).astype(np.int64)
    i = np.floor((y1 - grille.centres_y()) / (y1 - y0) * hauteur).astype(np.int64)
    dans_j, dans_i = (j >= 0) & (j < largeur), (i >= 0) & (i < hauteur)
    sortie = np.full((hauteur, largeur), -1, dtype=np.int8)
    ii, jj = np.meshgrid(i[dans_i], j[dans_j], indexing="ij")
    np.maximum.at(sortie, (ii.ravel(), jj.ravel()), cl[np.ix_(dans_i, dans_j)].ravel())
    return _peindre(sortie)


def carte_departement(cl: np.ndarray, dans: np.ndarray, place: tuple[int, int] = CARTE) -> Image.Image:
    """Le département seul en couleurs, la forêt des voisins en gris autour ; des pixels
    agrandis d'un nombre entier de fois."""
    lignes, colonnes = np.nonzero(dans)
    i0, i1 = max(lignes.min() - 3, 0), min(lignes.max() + 4, cl.shape[0])
    j0, j1 = max(colonnes.min() - 3, 0), min(colonnes.max() + 4, cl.shape[1])
    morceau, d = cl[i0:i1, j0:j1], dans[i0:i1, j0:j1]
    img = _peindre(morceau, voisin=(~d) & (morceau >= 0))
    s = max(1, min(place[0] // img.width, place[1] // img.height))
    return img.resize((img.width * s, img.height * s), Image.Resampling.NEAREST)


def _ajuster(texte: str, largeur: int, taille: int, gras: bool = False):
    """La plus grande police (jusqu'à `taille`) où le texte tient dans `largeur`."""
    while taille > 14 and police(taille, gras).getlength(texte) > largeur:
        taille -= 2
    return police(taille, gras)


def image(titre: str, sous_titre: str, carte: Image.Image, legende_carte: str,
          lignes: list[tuple[str, list[int | None], list[str] | None]], jours: list[date]) -> Image.Image:
    """`lignes` : (espèce, niveau de chaque jour — None sans forêt calculée —, texte de chaque
    case ou None)."""
    img = Image.new("RGB", (LARGEUR, HAUTEUR), FOND)
    d = ImageDraw.Draw(img)
    d.text((40, 34), titre, fill=TEXTE, font=_ajuster(titre, LARGEUR - 80, 46, gras=True))
    d.text((40, 94), sous_titre, fill=TEXTE_2, font=police(24))
    # La carte, centrée dans sa place, et sa légende dessous.
    x0, y0 = 40, 146
    img.paste(carte, (x0 + (CARTE[0] - carte.width) // 2, y0 + (CARTE[1] - carte.height) // 2))
    d.text((x0, HAUTEUR - 26), legende_carte, fill=TEXTE_3, font=police(17), anchor="ls")
    # La semaine : des lignes plus serrées quand les espèces sont nombreuses.
    gauche, haut, nom_l = 640, 150, 170
    pas = min(44, (HAUTEUR - 64 - (haut + 46)) // max(len(lignes), 1))
    case = pas - 6
    for k, j in enumerate(jours):
        x = gauche + nom_l + k * pas
        d.text((x + case / 2, haut), f"{JOURS_COURTS[j.weekday()]}", fill=TEXTE if k == 0 else TEXTE_3,
               font=police(15, gras=k == 0), anchor="mt")
        d.text((x + case / 2, haut + 18), str(j.day), fill=TEXTE if k == 0 else TEXTE_3,
               font=police(15, gras=k == 0), anchor="mt")
    y = haut + 46
    for nom, niveaux, textes in lignes:
        d.text((gauche, y + case / 2), nom, fill=TEXTE_2, font=_ajuster(nom, nom_l - 8, min(19, case // 2 + 2)),
               anchor="lm")
        for k, n in enumerate(niveaux):
            x = gauche + nom_l + k * pas
            boite = (x, y, x + case, y + case)
            if n is not None and n >= 2:
                d.rounded_rectangle(boite, radius=6, fill=CLASSES[n - 1])
            else:
                d.rounded_rectangle(boite, radius=6, outline=TRAIT, width=2)
            texte = "–" if n == 0 else (textes[k] if textes else "")
            if texte:
                d.text((x + case / 2, y + case / 2), texte, fill="#ffffff" if (n or 0) >= 3 else TEXTE_2,
                       font=police(min(16, case // 2), gras=True), anchor="mm")
        y += pas
    # Légende de la semaine.
    x, y = gauche, y + 12
    for n, mot in ((4, "favorable"), (3, "par endroits"), (2, "possible")):
        d.rounded_rectangle((x, y, x + 18, y + 18), radius=4, fill=CLASSES[n - 1])
        d.text((x + 24, y + 9), mot, fill=TEXTE_2, font=police(16), anchor="lm")
        x += 24 + police(16).getlength(mot) + 22
    d.text((LARGEUR - 40, HAUTEUR - 26), NOM, fill=TEXTE_3, font=police(18, gras=True), anchor="rs")
    return img


def en_saison(lignes: list) -> list:
    """Les espèces en saison un jour de la semaine au moins ; toutes si aucune ne l'est."""
    return [l for l in lignes if any(n for n in l[1] if n)] or lignes


def ecrire(dossier: Path, departements: list[dict], rang: dict, especes: list[dict], resumes: dict,
           nat: dict, jours: list[date], codes: np.ndarray, pixel_dep: np.ndarray, echelle: int,
           seuils: list[float], une: dict | None = None, grille=None, cadre: list[float] | None = None) -> None:
    """`codes` : l'aperçu du jour, la meilleure espèce de chaque pixel ; `pixel_dep` : le rang du
    département de chaque pixel (-1 hors forêt), `rang` celui de chaque code de département.
    `une` : le verdict de chaque carré aujourd'hui, par espèce, sur `grille` (9,2 km) ; avec `cadre`
    (celui des contours), les cartes de l'accueil, « toutes » prenant le meilleur verdict du carré."""
    dossier.mkdir(parents=True, exist_ok=True)
    cl = classes(codes, echelle, seuils)
    sous_titre = f"La semaine à partir du {date_longue(jours[0])}"
    if une and grille is not None and cadre:
        carte_niveaux(np.maximum.reduce(list(une.values())), grille, cadre).save(
            dossier / "carte-france.png", optimize=True)
        for code, niv in une.items():
            carte_niveaux(niv, grille, cadre).save(dossier / f"carte-france-{code}.png", optimize=True)
    else:
        carte_france(cl, VIGNETTE).save(dossier / "carte-france.png", optimize=True)
    france = carte_france(cl)
    lignes = []
    for x in especes:
        niv = nat[x["code"]]
        meilleurs = [max((n for n, v in j.items() if v), default=None) for j in niv]
        comptes = [str(len(j[4]) + len(j[3])) if j[4] or j[3] else "" for j in niv]
        lignes.append((x["nom"], meilleurs, comptes))
    image(NOM, sous_titre, france, "Aujourd'hui, toutes espèces : la meilleure de chaque forêt",
          en_saison(lignes), jours).save(dossier / "france.png", optimize=True)
    for dep in departements:
        chez_lui = (pixel_dep == rang[dep["code"]]).reshape(cl.shape)
        if not chez_lui.any():
            continue
        r = resumes.get(dep["code"]) or {}
        lignes = [(x["nom"], [(r.get(x["code"]) or [])[k]["niveau"] if k < len(r.get(x["code"]) or []) else None
                              for k in range(len(jours))], None) for x in especes]
        image(f"Champignons {dans(dep['code'], dep['nom'])} ({dep['code']})", sous_titre, carte_departement(cl, chez_lui),
              "Aujourd'hui, toutes espèces : la meilleure de chaque forêt", en_saison(lignes), jours
              ).save(dossier / f"{dep['code']}.png", optimize=True)
