"""Étude de la morille (2026-12-07) : pourquoi son indice trie mal, et ce qui le ferait mieux.

    python -m champi.etude_morille     # demande les caches de la validation et site/habitat/

N'écrit que `etudes/morille.json` : aucune règle n'est changée ici. Les variantes sont FIXÉES
D'AVANCE, chacune pour une raison mycologique (voir VARIANTES), puis mesurées une fois avec les
plans de la validation (cas-croisé pour la météo, fond « groupe cible » pour l'habitat). On
vérifie, on ne règle pas : aucune valeur n'est cherchée sur les observations.

Diagnostics en plus : chaque facteur météo seul (× saison), et ce que l'habitat voit aux cas
(essence de la case, altitude, position dans le relief) face au fond.
"""
from __future__ import annotations

import json
from dataclasses import replace
from datetime import date, timedelta

import numpy as np
import pandas as pd

from . import especes as E
from . import modele as M
from . import validation as V
from .config import DATA
from .habitat import ESSENCES

SORTIE = DATA.parent / "etudes" / "morille.json"
# Pas E.PAR_CODE : construit avant le plafonnement des mélanges, il donne l'habitat d'avant le 2026-12-06.
MORILLE = next(e for e in E.ESPECES if e.code == "morille")

# Les variantes de la météo, fixées avant toute mesure. Chacune change le moins possible.
VARIANTES = {
    "actuel": {},
    # (1) Le changement proposé : pas d'épisode de pluie pour la morille. Au printemps, les sols
    # sortent de l'hiver gorgés d'eau ; Mihail (2014, Missouri) ne trouve aucun lien net entre la
    # pluie et la date des premières morilles. Critère d'adoption, fixé avant la mesure : écart
    # apparié à « actuel » (toute la saison, France) dont l'intervalle exclut 0.
    "sans_episode": {"episode": False},
    # (2) Le sol, fixé avant la mesure : plage de température du sol abaissée de 2 °C (3, 6, 13, 17)
    # à la place de (5, 8, 13, 17), la morille de montagne sortant à la fonte des neiges, sol encore
    # froid. Critère d'adoption : écart apparié à « sans_episode » dont l'intervalle exclut 0, en
    # France ET en montagne, sans baisse en plaine ; sinon le sol reste comme il est.
    "sans_episode_sol_bas": {"episode": False, "sol": (3.0, 6.0, 13.0, 17.0)},
}
DIAGNOSTICS = ("pluie", "episode", "sol", "sol20", "gel")
TRANCHES = {"plaine": (-1000, 600), "montagne": (600, 5000)}


# --- Météo --------------------------------------------------------------------------

def facteurs_jours(esp: E.Espece, serie: dict, altitude: float, ensoleillement: float, lat: float) -> dict:
    """Pour chaque jour de la série : la saison et chaque facteur météo, dans les deux fenêtres
    de température du sol (7 et 20 jours). Mêmes entrées que `validation.indices_meteo`."""
    debut = date.fromisoformat(serie["debut"])
    pluie = np.asarray(serie["precipitation_sum"], dtype=np.float32)
    tmin = np.asarray(serie["temperature_2m_min"], dtype=np.float32)
    tsol = np.asarray(serie["soil_temperature_0_to_7cm_mean"], dtype=np.float32)
    ecart = serie["altitude"] - altitude
    tmin = tmin + E.GRADIENT_AIR * ecart
    tsol = tsol + E.GRADIENT_SOL * ecart + E.SOLEIL_SOL * ensoleillement
    sortie = {}
    for k in range(max(esp.pluie_jours[1], 20), len(pluie)):
        jour = debut + timedelta(days=k)
        s = M.facteur_saison(esp, jour, lat)
        p, t7, g = M.entrees_meteo(esp, k, pluie, tmin, tsol, ensoleillement)
        t20 = float(np.asarray(tsol[k - 20:k]).mean())
        if np.isnan(p) or np.isnan(t7) or np.isnan(t20):
            continue
        f = M.facteurs_meteo(esp, p, t7, g, M.episode_pluie(esp.pluie_jours, k, pluie))
        sortie[jour] = {"saison": float(s), "pluie": float(f["pluie"]), "episode": float(f["episode"]),
                        "sol": float(f["sol"]), "sol20": float(M.trapeze(t20, *esp.sol)), "t7": float(t7),
                        "jours_gel": int(g)}
    return sortie


def note(f: dict, variante: dict) -> float:
    gel = variante.get("gel", MORILLE.gel) ** f["jours_gel"]
    sol = float(M.trapeze(f["t7"], *variante["sol"])) if "sol" in variante else f["sol"]
    episode = f["episode"] if variante.get("episode", True) else 1.0
    return f["saison"] * f["pluie"] * episode * sol * gel


def notes(f: dict) -> dict:
    """Toutes les notes d'un jour : le calendrier seul, chaque variante, chaque facteur × saison."""
    n = {"calendrier": f["saison"]}
    n.update({v: note(f, p) for v, p in VARIANTES.items()})
    for d in DIAGNOSTICS:
        val = MORILLE.gel ** f["jours_gel"] if d == "gel" else f[d]
        n[f"saison×{d}"] = f["saison"] * val
    return n


def paires_meteo(cas: pd.DataFrame, series: dict) -> pd.DataFrame:
    """Une ligne par cas : pour chaque note, la part des témoins qu'il dépasse, au même mois
    (« mois:… ») et sur toute la saison (« saison:… »). Témoins comme la validation : même lieu,
    même année, même jour de la semaine ; « saison » = jours où le calendrier n'est pas nul."""
    lignes = []
    for _, o in cas.iterrows():
        jour = o["date"].date()
        s = series.get((float(o["lat1"]), float(o["lon1"]), jour.year))
        if s is None:
            continue
        fj = facteurs_jours(MORILLE, s, float(o["altitude"]), float(o["ensoleillement"]), float(o["lat"]))
        if jour not in fj:
            continue
        nj = {j: notes(f) for j, f in fj.items()}
        meme = [j for j in nj if j != jour and j.weekday() == jour.weekday()]
        t_mois = [j for j in meme if j.month == jour.month]
        t_saison = [j for j in meme if fj[j]["saison"] > 0]
        if not t_mois or not t_saison:
            continue
        ligne = {"date": jour.isoformat(), "mois": jour.month, "altitude": float(o["altitude"]),
                 "lat": float(o["lat"])}
        for nom, v in nj[jour].items():
            ligne[f"mois:{nom}"] = V._paire(v, np.array([nj[j][nom] for j in t_mois]))
            ligne[f"saison:{nom}"] = V._paire(v, np.array([nj[j][nom] for j in t_saison]))
        # Les facteurs le jour du cas, pour voir ce qui ferme la porte.
        ligne.update({f"jour:{k}": v for k, v in fj[jour].items()})
        lignes.append(ligne)
    return pd.DataFrame(lignes)


def resume_meteo(p: pd.DataFrame, rng) -> dict:
    n = len(p)
    if n < V.MIN_CAS:
        return {"n": n}
    ic = lambda v: [round(x, 3) for x in V.intervalle(lambda i: v[i].mean(), n, rng)]
    noms = ["calendrier", *VARIANTES, *(f"saison×{d}" for d in DIAGNOSTICS)]
    sortie = {"n": n, "notes": {}}
    for nom in noms:
        m, s = p[f"mois:{nom}"].to_numpy(), p[f"saison:{nom}"].to_numpy()
        cal, act = p["saison:calendrier"].to_numpy(), p["saison:actuel"].to_numpy()
        r = {"auc_mois": round(float(m.mean()), 3), "ic_mois": ic(m),
             "auc_saison": round(float(s.mean()), 3), "ic_saison": ic(s)}
        if nom != "calendrier":
            r["ic_ecart_calendrier"] = ic(s - cal)
        if nom not in ("calendrier", "actuel"):
            r["ic_ecart_actuel"] = ic(s - act)
            r["ic_ecart_actuel_mois"] = ic(m - p["mois:actuel"].to_numpy())
        if nom == "sans_episode_sol_bas":
            r["ic_ecart_sans_episode"] = ic(s - p["saison:sans_episode"].to_numpy())
        sortie["notes"][nom] = r
    # Le jour même des cas : combien de fois chaque facteur est-il bas (< 0,3) ?
    sortie["facteur_bas_le_jour_du_cas"] = {
        k: round(float((p[f"jour:{k}"] < 0.3).mean()), 3) for k in ("saison", "pluie", "episode", "sol", "sol20")}
    sortie["gel_le_jour_du_cas"] = round(float((p["jour:jours_gel"] > 0).mean()), 3)
    sortie["cas_par_mois"] = {int(k): int(v) for k, v in p["mois"].value_counts().sort_index().items()}
    return sortie


# --- Habitat ------------------------------------------------------------------------

def sans_plafond(esp: E.Espece) -> E.Espece:
    """La morille d'avant le 2026-12-06 : forêts en mélange à 0,8 / 0,5 / 0,5, non plafonnées."""
    return replace(esp, essences={**esp.essences, 1: 0.8, 7: 0.5, 12: 0.5})


def lieux_habitat(df: pd.DataFrame, blocs: V.Blocs) -> pd.DataFrame:
    """Comme `validation.lieux`, pour la morille seule : l'habitat de la zone (actuel et sans
    plafond des mélanges), plus ce que dit la case (essence, altitude, relief)."""
    from .export import COUVERTURE_PLEINE
    from .france import COTE, Bloc
    from .grille import lonlat_vers_merc
    from .config import PAS_FIN
    df = df.reset_index(drop=True)
    x, y = lonlat_vers_merc(df["lon"].to_numpy(), df["lat"].to_numpy())
    bx, by = np.floor(x / COTE).astype(int), np.floor(y / COTE).astype(int)
    col = np.floor((x - bx * COTE) / PAS_FIN).astype(int)
    lig = np.floor(((by + 1) * COTE - y) / PAS_FIN).astype(int)
    noms = np.array([f"{a}_{b}" for a, b in zip(bx, by)])
    n = len(df)
    cles = ("foret_zone", "france_zone", "actuel", "sans_plafond", "altitude", "relief", "essence", "ouverte")
    cols = {k: np.full(n, np.nan) for k in cles}
    variantes = {"actuel": MORILLE, "sans_plafond": sans_plafond(MORILLE)}
    for nom in np.unique(noms):
        if nom not in blocs.presents:
            continue
        sel = np.nonzero(noms == nom)[0]
        l, c = lig[sel], col[sel]
        b = blocs.lire(nom)
        foret = b["foret"]
        n_f = V._somme_zone(foret, l, c)
        cols["foret_zone"][sel] = np.minimum(1.0, n_f / V.CASES_ZONE)
        cols["france_zone"][sel] = V._somme_zone(b["commune"] > 0, l, c) / V.CASES_ZONE
        lat = Bloc.depuis_nom(nom).grille().latitudes()[:, None]
        relief = M.position_relief(b["altitude"])
        cols["altitude"][sel] = b["altitude"][l, c]
        cols["relief"][sel] = relief[l, c]
        cols["essence"][sel] = np.where(foret[l, c], b["essence"][l, c], 0)
        cols["ouverte"][sel] = b["ouverte"][l, c]
        couverture = np.minimum(1.0, n_f / V.CASES_ZONE / COUVERTURE_PLEINE)
        for v, esp in variantes.items():
            h = np.where(foret, M.facteur_habitat(esp, b["essence"], b["ouverte"], b["roche"], b["altitude"],
                                                  b["pente"], lat, relief=relief), 0)
            moy = np.divide(V._somme_zone(h, l, c), n_f, out=np.zeros(len(sel)), where=n_f > 0)
            cols[v][sel] = moy * couverture
    garde = ~np.isnan(cols["foret_zone"]) & (cols["france_zone"] >= 0.5)
    return df.assign(bloc=noms, zl=lig // V.COTE_ZONE, zc=col // V.COTE_ZONE, **cols)[garde].reset_index(drop=True)


def resume_habitat(cas: pd.DataFrame, fond: pd.DataFrame, rng) -> dict:
    cas, fond = V.sorties(cas), V.sorties(fond)
    sortie = {"n": int(len(cas)), "n_fond": int(len(fond)), "auc": {}}
    mesures = {
        "actuel": lambda d: d["actuel"], "sans_plafond": lambda d: d["sans_plafond"],
        "part_de_foret": lambda d: d["foret_zone"],
        "altitude_basse": lambda d: -d["altitude"], "fond_de_vallon": lambda d: -d["relief"],
    }
    for nom, f in mesures.items():
        a_cas, a_tem = f(cas).to_numpy(), f(fond).to_numpy()
        sortie["auc"][nom] = {"auc": round(V.auc(a_cas, a_tem), 3),
                              "ic": [round(v, 3) for v in V.intervalle(lambda i: V.auc(a_cas[i], a_tem), len(cas), rng)]}
    for v in ("actuel", "sans_plafond"):
        sortie[f"part_bonnes_zones_{v}"] = round(float((cas[v] >= 0.4).mean()), 3)
        sortie[f"part_bonnes_zones_fond_{v}"] = round(float((fond[v] >= 0.4).mean()), 3)
    part = lambda d: d["essence"].astype(int).value_counts(normalize=True)
    pc, pf = part(cas), part(fond)
    sortie["essence_de_la_case"] = {
        f"{int(k)} {ESSENCES.get(int(k), '?')}":
            {"cas": round(float(pc.get(k, 0)), 3), "fond": round(float(pf.get(k, 0)), 3)}
        for k in sorted(set(pc.index) | set(pf.index))}
    tranche = lambda d: pd.cut(d["altitude"], [-100, 300, 600, 1000, 1500, 5000]).value_counts(normalize=True).sort_index()
    tc, tf = tranche(cas), tranche(fond)
    sortie["altitude_de_la_case"] = {str(k): {"cas": round(float(tc[k]), 3), "fond": round(float(tf[k]), 3)} for k in tc.index}
    return sortie


# --- Orchestration ------------------------------------------------------------------

def etudier() -> dict:
    par_espece, fond = V.observations()
    blocs = V.Blocs()
    obs = par_espece["morille"]
    rng = np.random.default_rng(V.GRAINE)

    # Météo : les cas de la validation (case boisée, en saison), leurs séries en cache.
    lieux = V.lieux(obs.assign(groupe="morille"), blocs)
    cas_m = V.cas_meteo(MORILLE, lieux)
    series = V.series_des_cas({"morille": cas_m})
    p = paires_meteo(cas_m, series)
    meteo = {"france": resume_meteo(p, rng)}
    for nom, (a, b) in TRANCHES.items():
        meteo[nom] = resume_meteo(p[(p["altitude"] >= a) & (p["altitude"] < b)], rng)
    meteo["sud_de_45"] = resume_meteo(p[p["lat"] < 45], rng)
    meteo["nord_de_45"] = resume_meteo(p[p["lat"] >= 45], rng)

    # Habitat : mêmes filtres que la validation (incertitude d'1 km au plus).
    cas_h = lieux_habitat(obs[obs["incertitude"] <= V.INCERTITUDE_HABITAT_M], blocs)
    fond_h = lieux_habitat(fond, blocs)
    habitat = resume_habitat(cas_h, fond_h, rng)

    sortie = {"calcule_le": date.today().isoformat(), "variantes": VARIANTES,
              "observations": int(len(obs)), "meteo": meteo, "habitat": habitat}
    SORTIE.parent.mkdir(parents=True, exist_ok=True)
    SORTIE.write_text(json.dumps(sortie, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(sortie, ensure_ascii=False, indent=1))
    return sortie


if __name__ == "__main__":
    etudier()
