"""Étude de la morille hors forêt (2026-12-09) : la BD Forêt ne la voit pas, d'autres couches la voient-elles ?

    python -m champi.etude_morille_hors_foret   # réseau (Géoplateforme) ; demande site/habitat/ et GBIF (caches)

N'écrit que `etudes/morille_hors_foret.json` : aucune règle n'est changée ici. Même plan que la
validation de l'habitat (`validation.test_habitat`) : les zones où la morille a été observée face aux
zones où d'AUTRES champignons l'ont été (fond « groupe cible »), pour neutraliser le biais d'observation.

Les indicateurs sont FIXÉS D'AVANCE, chacun pour une raison mycologique (INDICATEURS), sans valeur à
chercher sur les observations. Critère d'adoption d'un indicateur dans l'habitat, fixé avant la mesure :
son AUC (cas contre fond) a un intervalle à 95 % qui exclut 0,5, DANS LES DEUX MOITIÉS des années
(paires, impaires) avec le même sens ; cinq indicateurs sont testés, un seul passage. Ce qui ne passe
pas reste une piste, pas une règle.

Sources : Corine Land Cover 2018 (classes, Géoplateforme) et le réseau hydrographique de la BD TOPO
(cours d'eau). Corine ne voit rien sous 25 ha : un petit verger de village échappe à la mesure, qui
sous-estime donc ces milieux.
"""
from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import numpy as np
import pandas as pd

from . import especes as E
from . import validation as V
from .config import DATA
from .france import COTE, Bloc
from .grille import Grille, lonlat_vers_merc
from .prairies import CLC
from .sources import wfs_geopf

SORTIE = DATA.parent / "etudes" / "morille_hors_foret.json"
COURS_D_EAU = "BDTOPO_V3:cours_d_eau"
PAS = 576.0                    # m Mercator : 64 × 64 points par bloc, comme `prairies`
PAR_BLOC = int(round(COTE / PAS))
MARGE_EAU = 300.0              # m : les cours d'eau juste hors du bloc comptent pour ses bords
FILS = 4                       # requêtes en parallèle : sans brusquer le service
RAYON_EAU = 250.0              # m : la position des cas est connue à 1 km près, la zone fait 250 m

# Chaque indicateur, sa raison. « part » : part des 3 × 3 points de Corine (≈ 1,7 km) autour du lieu.
INDICATEURS = {
    "verger": "les vieux vergers et pommiers sont un milieu classique de la morille ; Corine 222 "
              "(vergers et petits fruits), part du voisinage",
    "coupe_friche": "elle suit les perturbations : coupes, jeunes plantations, friches ; Corine 324 "
                    "(forêt et végétation arbustive en mutation), part du voisinage",
    "brulis": "les brûlis de l'année précédente en donnent beaucoup ; Corine 334 (zones incendiées), "
              "part du voisinage",
    "riviere": "frênaies et ripisylves des plaines alluviales ; cours d'eau de la BD TOPO à moins de "
               f"{RAYON_EAU:.0f} m (1 si oui)",
    "proche_riviere": "la même idée en continu : moins la distance au cours d'eau le plus proche (m)",
}
CODES = {"verger": ("222",), "coupe_friche": ("324",), "brulis": ("334",)}


# --- Lecture des couches, bloc par bloc ----------------------------------------------

def _grille_bloc(nom: str, marge: float = 0.0) -> Grille:
    b = Bloc.depuis_nom(nom)
    n = PAR_BLOC + 2 * int(np.ceil(marge / PAS))
    m = int(np.ceil(marge / PAS)) * PAS
    return Grille(b.bx * COTE - m, (b.by + 1) * COTE + m, PAS, n, n)


def corine_bloc(nom: str) -> np.ndarray:
    """Le code Corine (entier, 0 = inconnu) de chaque point de 576 m du bloc."""
    from .sources import rasteriser
    g = _grille_bloc(nom)
    entites = []
    for f in wfs_geopf(CLC, g):
        code = str(f["properties"].get("code_18") or "")
        if code.isdigit():
            entites.append((f["geometry"], int(code)))
    return rasteriser(entites, g, dtype=np.uint16)


def segments_vers_points(lignes: list, pas: float = 30.0) -> np.ndarray:
    """Les sommets des lignes (Mercator), densifiés tous les `pas` m : le plus proche d'un point est
    alors à moins de pas / 2 de la ligne."""
    sortie = []
    for geometrie in lignes:
        if geometrie is None:
            continue
        morceaux = geometrie["coordinates"] if geometrie["type"] == "MultiLineString" else [geometrie["coordinates"]]
        for m in morceaux:
            a = np.asarray(m, dtype=float)[:, :2]
            for p, q in zip(a[:-1], a[1:]):
                n = max(int(np.ceil(np.hypot(*(q - p)) / pas)), 1)
                t = np.linspace(0, 1, n, endpoint=False)[:, None]
                sortie.append(p + t * (q - p))
            sortie.append(a[-1:])
    return np.concatenate(sortie) if sortie else np.zeros((0, 2))


def distance_au_plus_proche(points: np.ndarray, sommets: np.ndarray, lot: int = 200) -> np.ndarray:
    """Distance (m) de chaque point (n × 2) au sommet le plus proche ; inf s'il n'y en a pas."""
    if not len(sommets):
        return np.full(len(points), np.inf)
    sortie = np.empty(len(points))
    for i in range(0, len(points), lot):
        d = points[i:i + lot, None, :] - sommets[None, :, :]
        sortie[i:i + lot] = np.sqrt((d ** 2).sum(-1)).min(axis=1)
    return sortie


def eau_bloc(nom: str, points: np.ndarray) -> np.ndarray:
    g = _grille_bloc(nom, MARGE_EAU)
    lignes = [f["geometry"] for f in wfs_geopf(COURS_D_EAU, g)]
    return distance_au_plus_proche(points, segments_vers_points(lignes))


def voisinage(code: np.ndarray, lig: np.ndarray, col: np.ndarray, codes: tuple[str, ...]) -> np.ndarray:
    """Part des 3 × 3 points autour de (lig, col) dont le code est dans `codes` (bord du bloc coupé)."""
    est = np.isin(code, [int(c) for c in codes]).astype(float)
    n = est.shape[0]
    sortie = np.zeros(len(lig))
    for dl in (-1, 0, 1):
        for dc in (-1, 0, 1):
            sortie += est[np.clip(lig + dl, 0, n - 1), np.clip(col + dc, 0, n - 1)]
    return sortie / 9


def indicateurs(df: pd.DataFrame, journal: dict) -> pd.DataFrame:
    """Ajoute à chaque lieu ses indicateurs ; une couche qui échoue laisse NaN et le dit."""
    x, y = lonlat_vers_merc(df["lon"].to_numpy(), df["lat"].to_numpy())
    noms = df["bloc"].to_numpy()
    cols = {k: np.full(len(df), np.nan) for k in INDICATEURS}
    cols["code_corine"] = np.full(len(df), np.nan)
    uniques = sorted(set(noms))
    t0 = time.time()

    def un_bloc(nom):
        sel = np.nonzero(noms == nom)[0]
        b = Bloc.depuis_nom(nom)
        col = np.clip(((x[sel] - b.bx * COTE) // PAS).astype(int), 0, PAR_BLOC - 1)
        lig = np.clip((((b.by + 1) * COTE - y[sel]) // PAS).astype(int), 0, PAR_BLOC - 1)
        sortie = {"sel": sel}
        try:
            code = corine_bloc(nom)
            sortie["code_corine"] = code[lig, col]
            for k, codes in CODES.items():
                sortie[k] = voisinage(code, lig, col, codes)
        except Exception as e:                                   # noqa: BLE001 : une couche qui manque ne stoppe pas
            sortie["erreur_corine"] = repr(e)[:200]
        try:
            d = eau_bloc(nom, np.column_stack([x[sel], y[sel]]))
            sortie["proche_riviere"] = -d
            sortie["riviere"] = (d <= RAYON_EAU).astype(float)
        except Exception as e:                                   # noqa: BLE001
            sortie["erreur_eau"] = repr(e)[:200]
        return sortie

    erreurs = {"corine": [], "eau": []}
    with ThreadPoolExecutor(FILS) as ex:
        for k, r in enumerate(ex.map(un_bloc, uniques), 1):
            for cle in (*INDICATEURS, "code_corine"):
                if cle in r:
                    cols[cle][r["sel"]] = r[cle]
            for couche in erreurs:
                if f"erreur_{couche}" in r:
                    erreurs[couche].append(r[f"erreur_{couche}"])
            if k % 50 == 0:
                print(f"    couches : {k}/{len(uniques)} blocs ({time.time() - t0:.0f} s)", flush=True)
    journal["blocs"] = len(uniques)
    journal["blocs_en_erreur"] = {c: len(v) for c, v in erreurs.items()}
    journal["premieres_erreurs"] = {c: v[:3] for c, v in erreurs.items() if v}
    return df.assign(**cols)


# --- Mesure --------------------------------------------------------------------------

def mesure(cas: pd.DataFrame, fond: pd.DataFrame, rng) -> dict:
    """Pour chaque indicateur : AUC cas contre fond (et son intervalle), part de chacun, puis la même
    chose par moitié des années et sur les seuls lieux hors forêt (part de forêt de la zone < 0,16)."""
    sortie = {}
    for nom in INDICATEURS:
        r = {"raison": INDICATEURS[nom]}
        for etiquette, c, f in (("tous", cas, fond),
                                ("hors_foret", cas[cas["foret_zone"] < 0.16], fond[fond["foret_zone"] < 0.16]),
                                ("annees_paires", cas[cas["date"].dt.year % 2 == 0], fond[fond["date"].dt.year % 2 == 0]),
                                ("annees_impaires", cas[cas["date"].dt.year % 2 == 1], fond[fond["date"].dt.year % 2 == 1])):
            a, b = c[nom].dropna().to_numpy(), f[nom].dropna().to_numpy()
            if len(a) < V.MIN_CAS or len(b) < V.MIN_CAS:
                r[etiquette] = {"n": int(len(a)), "n_fond": int(len(b))}
                continue
            r[etiquette] = {
                "n": int(len(a)), "n_fond": int(len(b)),
                "auc": round(V.auc(a, b), 3),
                "ic": [round(v, 3) for v in V.intervalle(lambda i: V.auc(a[i], b), len(a), rng)],
                "moyenne_cas": round(float(a.mean()), 4), "moyenne_fond": round(float(b.mean()), 4),
            }
        passe = all(r.get(e, {}).get("ic", [0, 1])[0] > 0.5 for e in ("tous", "annees_paires", "annees_impaires"))
        r["adoptable"] = bool(passe)
        sortie[nom] = r
    return sortie


def classes_corine(cas: pd.DataFrame, fond: pd.DataFrame) -> dict:
    """La classe Corine du lieu, cas contre fond : où sont les morilles, hors forêt comprise."""
    pc = cas["code_corine"].dropna().astype(int).value_counts(normalize=True)
    pf = fond["code_corine"].dropna().astype(int).value_counts(normalize=True)
    haut = sorted(set(pc.index) | set(pf.index), key=lambda k: -(pc.get(k, 0) + pf.get(k, 0)))[:15]
    return {str(k): {"cas": round(float(pc.get(k, 0)), 3), "fond": round(float(pf.get(k, 0)), 3)} for k in haut}


def etudier() -> dict:
    par_espece, fond = V.observations()
    blocs = V.Blocs()
    obs = par_espece["morille"]
    rng = np.random.default_rng(V.GRAINE)
    lieux = V.lieux(pd.concat([obs[obs["incertitude"] <= V.INCERTITUDE_HABITAT_M].assign(groupe="morille"),
                               fond.assign(groupe="fond")]), blocs)
    cas = V.sorties(lieux[lieux["groupe"] == "morille"])
    fd = V.sorties(lieux[lieux["groupe"] == "fond"])
    journal: dict = {}
    toutes = indicateurs(pd.concat([cas, fd]), journal)
    cas, fd = toutes[toutes["groupe"] == "morille"], toutes[toutes["groupe"] == "fond"]
    sortie = {
        "calcule_le": date.today().isoformat(), "n_cas": int(len(cas)), "n_fond": int(len(fd)),
        "journal": journal, "indicateurs": mesure(cas, fd, rng), "classes_corine": classes_corine(cas, fd),
    }
    SORTIE.parent.mkdir(parents=True, exist_ok=True)
    SORTIE.write_text(json.dumps(sortie, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(sortie, ensure_ascii=False, indent=1))
    return sortie


if __name__ == "__main__":
    etudier()
