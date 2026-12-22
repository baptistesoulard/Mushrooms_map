"""La voie rapide du calcul d'un jour, et ce que l'export de la France en reprend.

Jusqu'à l'extension à la France (2026-10-31), ce module exportait la Haute-Savoie. Il en reste les constantes de
l'export (`export_france`), `ecrire_png`, et `Calcul`, qui cumule la météo aux points avant de l'interpoler :
`tests/test_export.py` vérifie qu'elle rend ce que rendrait le calcul case par case (`modele.entrees_meteo`).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PIL import Image

from . import especes as E
from . import modele as M
from .grille import Grille
from .meteo import Interpolateur, Meteo

JOURS_FUTURS = 8
TRANCHE_M = 200
ECHELLE = 200                        # indice publié = round(indice × 200)
HORS_FORET = 251
COUVERTURE_PLEINE = 0.3              # une zone à 30 % boisée ou plus garde tout son indice


@dataclass
class Cases:
    """Les cases de 50 m boisées (ou en lande) d'une grille, à plat."""

    lignes: np.ndarray
    colonnes: np.ndarray
    lat: np.ndarray
    lon: np.ndarray
    altitude: np.ndarray
    ensoleillement: np.ndarray
    pente: np.ndarray
    essence: np.ndarray
    ouverte: np.ndarray
    roche: np.ndarray
    protege: np.ndarray
    commune: np.ndarray


def cases_de_foret(grille: Grille, h: dict) -> Cases:
    lig, col = np.nonzero((h["commune"] > 0) & (h["essence"] > 0))
    return Cases(
        lignes=lig, colonnes=col,
        lat=grille.latitudes()[lig], lon=grille.longitudes()[col],
        altitude=h["altitude"][lig, col].astype(np.float32),
        ensoleillement=h["ensoleillement"][lig, col].astype(np.float32) / 100,
        pente=h["pente"][lig, col], essence=h["essence"][lig, col], ouverte=h["ouverte"][lig, col],
        roche=h["roche"][lig, col], protege=h["protege"][lig, col], commune=h["commune"][lig, col],
    )


# --- Calcul -------------------------------------------------------------------------

class Calcul:
    """Toutes les grandeurs d'un jour, pour toutes les cases, sans recopier 38 jours de météo.

    La pluie cumulée et la température moyenne sont linéaires : on les cumule aux points
    météo, puis on interpole (identique à interpoler chaque jour puis cumuler, en bien
    moins de mémoire ; vérifié par `tests/test_export.py`). Le gel, non linéaire, est
    compté case par case.
    """

    def __init__(self, meteo: Meteo, cases: Cases):
        self.meteo, self.cases = meteo, cases
        self.interp = Interpolateur(meteo.lats, meteo.lons, cases.lat, cases.lon)
        self._gel: dict[int, np.ndarray] = {}
        self._sol: dict[int, np.ndarray] = {}

    def _gele(self, d: int) -> np.ndarray:
        if d not in self._gel:
            tmin = M.temperature_locale(self.interp(self.meteo.tmin_mer[d]), self.cases.altitude, E.GRADIENT_AIR)
            self._gel[d] = tmin < E.GEL_SEUIL
        return self._gel[d]

    def sol(self, k: int) -> np.ndarray:
        """Température du sol de chaque case, moyenne des 7 jours précédant le jour k."""
        if k not in self._sol:
            c, m = self.cases, self.meteo
            self._sol[k] = M.temperature_locale(self.interp(m.tsol_mer[k - 7:k].mean(axis=0)), c.altitude,
                                                E.GRADIENT_SOL, c.ensoleillement, E.SOLEIL_SOL)
        return self._sol[k]

    def entrees(self, esp: E.Espece, k: int):
        """Mêmes sorties que `modele.entrees_meteo`, calculées par la voie rapide."""
        c, m = self.cases, self.meteo
        j_min, j_max = esp.pluie_jours
        pluie = self.interp(m.pluie[k - j_max:k - j_min + 1].sum(axis=0))
        gel = np.zeros(len(c.lat), dtype=np.int8)
        for d in range(k - 6, k + 1):
            gel += self._gele(d)
        return M.pluie_efficace(pluie, c.ensoleillement), self.sol(k), gel


def ecrire_png(chemin, image: np.ndarray) -> None:
    """Niveaux de gris pour une grille 2D, RVB pour une grille à trois canaux."""
    chemin.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(image, "L" if image.ndim == 2 else "RGB").save(chemin, optimize=True)
