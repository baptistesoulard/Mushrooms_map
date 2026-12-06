"""La saison typique : l'indice moyen de chaque mois sur trois années passées, pour la carte hors saison.

Hors saison, la carte du jour est pâle partout, et c'est voulu (classes à seuils fixes). Elle ne
dit plus alors où chercher l'automne venu. La saison typique répond à « où chercher en octobre » :
pour chaque mois, l'indice MOYEN des jours de ce mois sur `ANNEES`, case par case.

L'habitat ne change pas d'un jour à l'autre, donc la moyenne de l'indice (habitat × météo) est
l'habitat × la moyenne de la météo (saison × pluie × épisode × sol × gel). Ce module calcule cette météo
moyenne une fois, sur une grille de 0,25° (ERA5, le dépôt AWS d'Open-Meteo, comme la validation),
à plusieurs altitudes (`ALTITUDES`) parce que la température dépend de l'altitude et que la
moyenne ne se corrige pas après coup. Chaque nuit, l'export multiplie l'habitat de chaque case par
cette météo, interpolée à sa position et à son altitude (`Table`), et le navigateur fait de même
pour les zones de 250 m (`site/modele.js`, `meteoTypique`, test Python/JS).

Une seule année dépend trop de sa météo (ses forêts chanceuses, ses trous) : trois années la
lissent sans remonter à un climat qui n'est plus celui d'aujourd'hui. Aucune règle ni aucun seuil
n'en dépend : les règles restent celles de `especes.py`. L'ensoleillement n'y entre pas (un versant
plat) : c'est une carte pour préparer ses sorties, pas une prévision.

    python -m champi.saison_typique     # réseau, ~10 min : data/saison_typique.npz (versionné)

Températures d'ERA5 (0,25°) et non d'ERA5-Land (0,1°) comme la validation : la grille de la France
entière se lit en une tranche par fichier, celle d'ERA5-Land demanderait six fois plus de lectures.
La pluie est celle d'ERA5 dans les deux cas.
"""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

import numpy as np

from . import especes as E
from . import modele as M
from .config import DATA

FICHIER = DATA / "saison_typique.npz"
ANNEES = (2023, 2025)                     # trois années complètes, les plus récentes
ALTITUDES = (0, 400, 800, 1200, 1600, 2000, 2400)   # m : la météo est calculée à chacune
PAR = 250                                 # un octet : la météo moyenne × PAR
# La France métropolitaine, Corse comprise, avec une maille de marge (points de 0,25°).
SUD, NORD, OUEST, EST = 41.0, 51.5, -5.5, 10.0
PAS = 0.25
AVANCE_JOURS = 31                         # lus avant le 1er janvier de la première année (fenêtres)


# --- Lire la table (export, tests) ---------------------------------------------------

class Table:
    """La météo moyenne de chaque mois, par espèce, sur la grille de 0,25° et les `ALTITUDES`.

    `valeurs[code]` : (12, altitudes, lat, lon) en octets (× PAR), latitudes croissantes."""

    def __init__(self, z: dict):
        self.codes = [str(c) for c in z["codes"]]
        self.lat0, self.lon0, self.pas = float(z["lat0"]), float(z["lon0"]), float(z["pas"])
        self.altitudes = np.asarray(z["altitudes"], dtype=np.float64)
        self.periode = [int(a) for a in z["periode"]]
        v = np.asarray(z["valeurs"])
        self.ny, self.nx = v.shape[-2:]
        self.valeurs = {c: v[k] for k, c in enumerate(self.codes)}

    def poids(self, lat, lon, altitude) -> "Poids":
        return Poids(self, lat, lon, altitude)

    def en_dict(self) -> dict:
        """Ce que le navigateur doit savoir pour lire `data/typique/<code>_<mois>.png`."""
        return {"lat0": self.lat0, "lon0": self.lon0, "pas": self.pas, "ny": int(self.ny), "nx": int(self.nx),
                "altitudes": [int(a) for a in self.altitudes], "par": PAR, "periode": self.periode}

    def image(self, code: str, mois: int) -> np.ndarray:
        """La table d'un mois en image : une bande de `ny` lignes par altitude, la plus basse en haut."""
        return self.valeurs[code][mois - 1].reshape(-1, self.nx)


class Poids:
    """Les poids d'interpolation de points (bilinéaire en lat/lon, linéaire en altitude), calculés
    une fois : la même règle que `site/modele.js` (`meteoTypique`)."""

    def __init__(self, t: Table, lat, lon, altitude):
        lat, lon, alt = (np.asarray(v, dtype=np.float64) for v in (lat, lon, altitude))
        fi, fj = (lat - t.lat0) / t.pas, (lon - t.lon0) / t.pas
        self.i0 = np.clip(np.floor(fi), 0, t.ny - 2).astype(np.int64)
        self.j0 = np.clip(np.floor(fj), 0, t.nx - 2).astype(np.int64)
        self.wi = np.clip(fi - self.i0, 0, 1)
        self.wj = np.clip(fj - self.j0, 0, 1)
        a = t.altitudes
        fa = np.clip((alt - a[0]) / (a[1] - a[0]), 0, len(a) - 1)
        self.a0 = np.minimum(np.floor(fa), len(a) - 2).astype(np.int64)
        self.wa = fa - self.a0
        self.table = t

    def __call__(self, code: str, mois: int) -> np.ndarray:
        v = self.table.valeurs[code][mois - 1].astype(np.float64) / PAR      # altitudes × lat × lon
        i0, j0, wi, wj = self.i0, self.j0, self.wi, self.wj

        def plan(a):
            return ((v[a, i0, j0] * (1 - wi) + v[a, i0 + 1, j0] * wi) * (1 - wj)
                    + (v[a, i0, j0 + 1] * (1 - wi) + v[a, i0 + 1, j0 + 1] * wi) * wj)
        return (plan(self.a0) * (1 - self.wa) + plan(self.a0 + 1) * self.wa).astype(np.float32)


def charger() -> Table | None:
    if not FICHIER.exists():
        return None
    with np.load(FICHIER, allow_pickle=False) as z:
        return Table(dict(z))


def mois_milieu(mois: int, annee: int) -> date:
    """Le jour qui représente un mois (la saison du verdict, le panneau) : le 15."""
    return date(annee, mois, 15)


# --- Construire la table (réseau, une fois) -------------------------------------------

def _grille() -> tuple[np.ndarray, np.ndarray]:
    return np.arange(SUD, NORD + PAS / 2, PAS), np.arange(OUEST, EST + PAS / 2, PAS)


def _tranche(variable: str, h0: int, h1: int) -> np.ndarray:
    """Valeurs horaires (lat × lon × heures) d'ERA5 sur la grille, de l'heure h0 à h1 (exclue),
    lues morceau par morceau en parallèle (une lecture de tranche par fichier)."""
    from . import validation as V
    lats, lons = _grille()
    i0, j0 = V._indices(V.ERA5, lats[0], lons[0])
    ni, nj = len(lats), len(lons)
    sortie = np.full((ni, nj, h1 - h0), np.nan, dtype=np.float32)
    morceaux = range(h0 // V.MORCEAU_H, (h1 - 1) // V.MORCEAU_H + 1)

    def lire(c):
        chemin = f"{V.ERA5[0]}/{variable}/chunk_{c}.om"
        if not V._existe(chemin):
            return c, None
        return c, np.asarray(V._lecteur(chemin)[i0:i0 + ni, j0:j0 + nj, :], dtype=np.float32)

    t0 = time.time()
    with ThreadPoolExecutor(V.FILS) as ex:
        for n, (c, v) in enumerate(ex.map(lire, morceaux), 1):
            if v is not None:
                a, b = max(h0, c * V.MORCEAU_H), min(h1, (c + 1) * V.MORCEAU_H)
                sortie[:, :, a - h0:b - h0] = v[:, :, a - c * V.MORCEAU_H:b - c * V.MORCEAU_H]
            if n % 10 == 0:
                print(f"    {variable} : {n}/{len(morceaux)} morceaux ({time.time() - t0:.0f} s)", flush=True)
    return sortie


def _par_jour(horaire: np.ndarray, h0: int, operation: str) -> tuple[np.ndarray, date]:
    """Jours de Paris complets (jours × lat × lon) et la date du premier."""
    from .depot import decalage_paris
    heures = np.arange(h0, h0 + horaire.shape[-1])
    jours = np.array([datetime.fromtimestamp(h * 3600 + decalage_paris(h * 3600), timezone.utc).date().toordinal()
                      for h in heures])
    debuts = np.flatnonzero(np.r_[True, jours[1:] != jours[:-1]])
    longueurs = np.diff(np.r_[debuts, len(jours)])
    if operation == "min":
        v = np.minimum.reduceat(horaire, debuts, axis=-1)
    else:
        v = np.add.reduceat(horaire, debuts, axis=-1)
        if operation == "moyenne":
            v = v / longueurs
    complets = longueurs >= 23                     # le changement d'heure fait des jours de 23 et 25 heures
    complets[0] = complets[-1] = False             # le premier et le dernier jour sont tronqués
    v = np.moveaxis(v[..., complets], -1, 0).astype(np.float32)
    return v, date.fromordinal(int(jours[debuts[complets][0]]))


def meteo_moyenne(esp: E.Espece, debut: date, pluie, tmin, tsol, relief, lats, mois_de_jour, garde) -> np.ndarray:
    """(12, altitudes, lat, lon) : la météo (saison × pluie × sol × gel) moyenne de chaque mois, aux
    jours `garde`, à chaque altitude de `ALTITUDES`. `pluie`, `tmin`, `tsol` : jours × lat × lon, à
    l'altitude du relief du modèle (`relief`, lat × lon)."""
    n = pluie.shape[0]
    jmin, jmax = esp.pluie_jours
    cumul = np.concatenate([np.zeros((1, *pluie.shape[1:]), np.float32), np.cumsum(pluie, axis=0)])
    k = np.arange(max(jmax, 7), n)
    fenetre = cumul[k - jmin + 1] - cumul[k - jmax]             # pluie[k - jmax : k - jmin + 1]
    # Le plus gros épisode de la fenêtre (`modele.episode_pluie`) : les sommes de EPISODE_JOURS jours
    # finissant au jour d, pour d de k - jmax + n - 1 à k - jmin, et leur maximum.
    n_ep = E.EPISODE_JOURS
    roulant = cumul[n_ep:] - cumul[:-n_ep]                      # roulant[d - n + 1] : jours d - n + 1 … d
    vues = np.lib.stride_tricks.sliding_window_view(roulant, jmax - jmin + 2 - n_ep, axis=0)
    episode = vues[k - jmax].max(axis=-1)
    cumul_sol = np.concatenate([np.zeros((1, *tsol.shape[1:]), np.float32), np.cumsum(tsol, axis=0)])
    sol_moyen = (cumul_sol[k] - cumul_sol[k - 7]) / 7           # tsol[k - 7 : k]
    saison = np.stack([M.facteur_saison(esp, debut + timedelta(days=int(j)), lats) for j in k])        # jours × lat × 1
    sortie = np.zeros((12, len(ALTITUDES), *pluie.shape[1:]))
    gk, mk = garde[k], mois_de_jour[k]
    for a, alt in enumerate(ALTITUDES):
        ecart = relief - alt
        froid = (tmin + E.GRADIENT_AIR * ecart) < E.GEL_SEUIL
        cumul_gel = np.concatenate([np.zeros((1, *froid.shape[1:]), np.int32), np.cumsum(froid, axis=0)])
        gel = cumul_gel[k + 1] - cumul_gel[k - 6]               # tmin[k - 6 : k + 1]
        f = M.facteurs_meteo(esp, fenetre, sol_moyen + E.GRADIENT_SOL * ecart, gel, episode)
        m = saison * f["pluie"] * f["episode"] * f["sol"] * f["gel"]
        for mois in range(1, 13):
            sel = gk & (mk == mois)
            if sel.any():
                sortie[mois - 1, a] = m[sel].mean(axis=0)
    return sortie


def construire() -> dict:
    from . import validation as V
    t0 = time.time()
    lats, lons = _grille()
    premier = date(ANNEES[0], 1, 1) - timedelta(days=AVANCE_JOURS)
    h0 = int(datetime(premier.year, premier.month, premier.day, tzinfo=timezone.utc).timestamp()) // 3600 - 24
    h1 = int(datetime(ANNEES[1] + 1, 1, 2, tzinfo=timezone.utc).timestamp()) // 3600
    i0, j0 = V._indices(V.ERA5, lats[0], lons[0])
    relief = np.asarray(V._lecteur(f"{V.ERA5[0]}/static/HSURF.om")[i0:i0 + len(lats), j0:j0 + len(lons)],
                        dtype=np.float32)
    print(f"Saison typique : grille {len(lats)} × {len(lons)} points, {ANNEES[0]}-{ANNEES[1]}", flush=True)
    series = {}
    for nom, variable, operation in (("pluie", "precipitation", "somme"), ("tmin", "temperature_2m", "min"),
                                     ("tsol", "soil_temperature_0_to_7cm", "moyenne")):
        series[nom], debut = _par_jour(_tranche(variable, h0, h1), h0, operation)
        print(f"  {nom} : {series[nom].shape[0]} jours depuis le {debut} ({time.time() - t0:.0f} s)", flush=True)
    jours = [debut + timedelta(days=j) for j in range(series["pluie"].shape[0])]
    manque = np.isnan(series["pluie"]).any(axis=(1, 2)) | np.isnan(series["tmin"]).any(axis=(1, 2)) \
        | np.isnan(series["tsol"]).any(axis=(1, 2))
    if manque.any():
        print(f"  {int(manque.sum())} jours incomplets, laissés de côté", flush=True)
    garde = np.array([ANNEES[0] <= d.year <= ANNEES[1] for d in jours]) & ~manque
    mois_de_jour = np.array([d.month for d in jours])
    for nom in series:                                # un jour manquant ne doit pas empoisonner les fenêtres
        series[nom] = np.nan_to_num(series[nom])
    valeurs = []
    for esp in E.ESPECES:
        m = meteo_moyenne(esp, debut, series["pluie"], series["tmin"], series["tsol"], relief, lats[:, None],
                          mois_de_jour, garde)
        valeurs.append(np.clip(np.round(m * PAR), 0, PAR).astype(np.uint8))
        print(f"  {esp.nom} : octobre au niveau de la mer, {m[9, 0].mean():.2f} en moyenne "
              f"({time.time() - t0:.0f} s)", flush=True)
    return {
        "codes": np.array([e.code for e in E.ESPECES]),
        "lat0": lats[0], "lon0": lons[0], "pas": PAS,
        "altitudes": np.array(ALTITUDES, dtype=np.int16),
        "periode": np.array(ANNEES, dtype=np.int16),
        "calcule_le": np.array(date.today().isoformat()),
        "valeurs": np.stack(valeurs),
    }


def main() -> None:
    t0 = time.time()
    z = construire()
    np.savez_compressed(FICHIER, **z)
    print(f"Écrit {FICHIER.relative_to(DATA.parent)} ({FICHIER.stat().st_size / 1e3:.0f} ko) en {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
