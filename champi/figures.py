"""La petite carte de chaque page département, réécrite chaque matin par l'export : la forêt du département seul,
en pixels de 1,15 km (ceux de la vue régionale de la carte, jamais plus fin), aux couleurs de l'indice.

L'espèce la mieux placée aujourd'hui quand quelque chose pousse ; sinon, le meilleur mois de l'année ici (l'espèce et
le mois où la saison typique couvre le plus de forêt), pour qu'une page de janvier montre autre chose que du pâle.
Un PNG d'un pixel par pixel de l'aperçu (`data/partage/carte-<département>.png`), agrandi par la page
(`image-rendering: pixelated`), et le cadre où poser le contour du département (`carte_departements`).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

from .carte_departements import lire_traces
from .partage import CLASSES, FORET, _rgb, classes

BON = 3                 # la classe « bon » de l'indice (`modele.CLASSES`) : ce que compte le meilleur mois
MARGE = 1               # pixels autour du département


def _lire(chemin: Path) -> np.ndarray | None:
    return np.asarray(Image.open(chemin)) if chemin.exists() else None


def meilleur_mois(apercus: Path, codes: list[str], pixel_dep: np.ndarray, n_dep: int, echelle: int,
                  seuils: list[float]) -> list[tuple[str, int] | None]:
    """Par département (son rang), l'espèce et le mois où le plus de forêt est « bon » ou mieux en saison typique ;
    None sans saison typique, ou quand aucun mois n'y arrive."""
    gagnants, records = [None] * n_dep, np.zeros(n_dep)
    dep = pixel_dep.ravel()
    for code in codes:
        for mois in range(1, 13):
            a = _lire(apercus / f"{code}_t{mois}.png")
            if a is None:
                continue
            bons = (classes(a, echelle, seuils).ravel() >= BON) & (dep >= 0)
            compte = np.bincount(dep[bons], minlength=n_dep)[:n_dep]
            for k in np.nonzero(compte > records)[0]:
                gagnants[k], records[k] = (code, mois), compte[k]
    return gagnants


def ecrire(donnees: Path, rang: dict[str, int], choix_du_jour: dict[str, str | None], codes: list[str],
           pixel_dep: np.ndarray, grille, echelle: int, seuils: list[float], contours: dict | None) -> dict[str, dict]:
    """`choix_du_jour` : l'espèce qui pousse aujourd'hui dans chaque département (None : la saison typique) ; `codes` :
    les espèces qui ont une carte de forêt. Rend, par département, {espece, mois (None : aujourd'hui), boite} : la
    boîte est le cadre de l'image dans l'unité des contours, pour y poser celui du département."""
    apercus, dossier = donnees / "apercu", donnees / "partage"
    dossier.mkdir(parents=True, exist_ok=True)
    pixel_dep = pixel_dep.reshape(grille.ny, grille.nx)
    typiques = meilleur_mois(apercus, codes, pixel_dep, max(rang.values()) + 1, echelle, seuils)
    lus: dict[str, np.ndarray] = {}
    sortie = {}
    for dep, k in rang.items():
        espece = choix_du_jour.get(dep)
        espece, mois = (espece, None) if espece else (typiques[k] or (None, None))
        if not espece:
            continue
        nom = f"{espece}_{f't{mois}' if mois else 0}"
        if nom not in lus:
            a = _lire(apercus / f"{nom}.png")
            if a is None:
                continue
            lus[nom] = classes(a, echelle, seuils)
        ici = pixel_dep == k
        lignes, colonnes = np.nonzero(ici.any(axis=1))[0], np.nonzero(ici.any(axis=0))[0]
        if not len(lignes):
            continue
        i0, i1, j0, j1 = lignes[0], lignes[-1] + 1, colonnes[0], colonnes[-1] + 1
        if contours and dep in contours["traces"] and "cadre" in contours:
            # Le contour dépasse la forêt (une plaine, un littoral) : le cadre prend les deux.
            ouest, _, est, nord = contours["cadre"]
            unite = (est - ouest) / contours["largeur"]
            xs, ys = np.vstack(lire_traces(contours["traces"][dep])).T
            j0 = min(j0, int(np.floor((ouest + xs.min() * unite - grille.x0) / grille.pas)))
            j1 = max(j1, int(np.ceil((ouest + xs.max() * unite - grille.x0) / grille.pas)))
            i0 = min(i0, int(np.floor((grille.y1 - nord + ys.min() * unite) / grille.pas)))
            i1 = max(i1, int(np.ceil((grille.y1 - nord + ys.max() * unite) / grille.pas)))
        i0, j0 = max(i0 - MARGE, 0), max(j0 - MARGE, 0)
        i1, j1 = min(i1 + MARGE, grille.ny), min(j1 + MARGE, grille.nx)
        cl = np.where(ici[i0:i1, j0:j1], lus[nom][i0:i1, j0:j1], -1)
        img = Image.fromarray((cl + 1).astype(np.uint8), "P")       # 0 : hors du département, transparent
        img.putpalette([v for c in ("#000000", FORET, *CLASSES) for v in _rgb(c)])
        img.save(dossier / f"carte-{dep}.png", transparency=0, optimize=True)
        d = {"espece": espece, "mois": mois, "taille": [int(j1 - j0), int(i1 - i0)]}
        if contours and dep in contours["traces"] and "cadre" in contours:
            d["boite"] = [round(float(v), 2) for v in (
                (grille.x0 + j0 * grille.pas - ouest) / unite, (nord - (grille.y1 - i0 * grille.pas)) / unite,
                (j1 - j0) * grille.pas / unite, (i1 - i0) * grille.pas / unite)]
            d["trace"] = contours["traces"][dep]
        sortie[dep] = d
    return sortie
