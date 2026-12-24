"""Étude avant ajout (2026-12-24) : le mousseron de la Saint-Georges et le pleurote en huître.

    python -m champi.etude_nouvelles     # demande site/habitat/ ; GBIF et météo passée (réseau)

N'écrit que `etudes/nouvelles_especes.json` : aucune espèce n'est ajoutée ici, rien ne change sur
le site. Les règles ci-dessous sont tirées de fiches mycologiques et FIXÉES AVANT toute mesure :
on vérifie, on ne règle pas.

Critère, fixé avant la mesure : sur toute la saison, l'indice (règles principales, France) doit
mieux classer les jours d'observation que le calendrier seul, l'intervalle à 95 % de l'écart
apparié excluant 0. La variante « sans épisode de pluie » (la raison de la morille : sol gorgé
d'eau hors été) est donnée à titre d'information et ne décide pas.

Saisons (à 46° N) et plages, sources :
- Saint-Georges, `Calocybe gambosa` : d'avril à juin, pic en avril et mai (les-champignons.fr,
  first-nature.com) ; prés, haies, lisières (Mycocharentes 285) ; températures moyennes de 10 à
  15 °C (mycora.fr). Une espèce des prés : jugée sur le seul moment, comme la coulemelle.
- Pleurote, `Pleurotus ostreatus` : d'octobre à janvier (Mycocharentes 420), jusqu'en février
  (mycora.fr) ; souches et troncs de feuillus, hêtre, peuplier, saule, chêne (mycora.fr,
  pleine-terre.fr) ; supporte le gel et reprend au redoux (mycora.fr).
La pluie (fenêtres et seuils) reprend les valeurs des espèces de même saison de `especes.py`.
"""
from __future__ import annotations

import json
from datetime import date, timedelta

import numpy as np
import pandas as pd

from . import especes as E
from . import modele as M
from . import validation as V
from .config import DATA

SORTIE = DATA.parent / "etudes" / "nouvelles_especes.json"
_COMMUN = dict(habitat_texte="", meteo_texte="")

SAINT_GEORGES = E.Espece(
    code="saint_georges", nom="Mousseron de la Saint-Georges", de="du mousseron", latin="Calocybe gambosa",
    saison=("03-20", "04-15", "05-31", "06-30"), essences={}, roches={}, altitude=(1500, 2000),
    pluie_jours=(3, 21), pluie_mm=(10, 30), sol=(7, 10, 16, 20), gel=0.6, milieu="pre", **_COMMUN)

PLEUROTE = E.plafonner_melanges(E.Espece(
    code="pleurote", nom="Pleurote en huître", de="du pleurote", latin="Pleurotus ostreatus",
    saison=("09-15", "10-15", "01-31", "03-15"),   # à cheval sur deux années
    essences={0: 0.0, 1: 0.9, 2: 1.0, 3: 0.7, 4: 0.5, 5: 0.8, 6: 1.0, 7: 0.7, 8: 0.1,
              9: 0.05, 10: 0.1, 11: 0.05, 12: 0.1, 13: 0.05, 14: 0.3},
    roches={0: 1.0, 1: 1.0, 2: 1.0, 3: 1.0}, altitude=(1500, 1900),
    pluie_jours=(7, 25), pluie_mm=(15, 40), sol=(1, 4, 12, 17), gel=0.9, **_COMMUN))

# code -> (espèce, nom GBIF, premier mois d'une campagne : la saison et ses témoins tiennent dans 12 mois)
ETUDIEES = {"saint_georges": (SAINT_GEORGES, "Calocybe gambosa", 1),
            "pleurote": (PLEUROTE, "Pleurotus ostreatus", 7)}
DIAGNOSTICS = ("pluie", "episode", "sol", "gel")


def facteur_saison(esp: E.Espece, jour: date, lat: float) -> float:
    """Comme `modele.facteur_saison`, pour une saison qui peut finir l'année suivante."""
    f = 0.0
    for annee in (jour.year - 1, jour.year):
        bornes = [M._jour(s, annee + (s < esp.saison[0])) + M.decalage_jours(s, lat) for s in esp.saison]
        a, b, c, d = (float(v) - jour.toordinal() for v in bornes)
        f = max(f, float(M.trapeze(0.0, a, b, c, d)))
    return f


def campagne(jour: date, premier_mois: int) -> tuple[date, date]:
    an = jour.year if jour.month >= premier_mois else jour.year - 1
    return date(an, premier_mois, 1), date(an + 1, premier_mois, 1) - timedelta(days=1)


def annees(jour: date, premier_mois: int) -> list[int]:
    a, b = campagne(jour, premier_mois)
    return [an for an in range(a.year, b.year + 1) if an <= date.today().year]


def coller(series: list[dict]) -> dict:
    """Les années d'une campagne bout à bout. Le 1er janvier manque toujours (`quotidien`) : à la
    jointure, il reprend la veille, sans quoi trois semaines de janvier n'auraient pas de pluie."""
    s = {"altitude": series[0]["altitude"], "debut": series[0]["debut"]}
    for nom in (l[3] for l in V.LECTURES):
        v = np.concatenate([np.asarray(x[nom], dtype=np.float32) for x in series])
        k = 0
        for x in series[:-1]:
            k += len(x[nom])
            if np.isnan(v[k]):
                v[k] = v[k - 1]
        s[nom] = v
    return s


def notes_jours(esp, serie, altitude, ensoleillement, lat, debut_c, fin_c) -> dict:
    debut = date.fromisoformat(serie["debut"])
    pluie = np.asarray(serie["precipitation_sum"], dtype=np.float32)
    ecart = serie["altitude"] - altitude
    tmin = np.asarray(serie["temperature_2m_min"], dtype=np.float32) + E.GRADIENT_AIR * ecart
    tsol = (np.asarray(serie["soil_temperature_0_to_7cm_mean"], dtype=np.float32)
            + E.GRADIENT_SOL * ecart + E.SOLEIL_SOL * ensoleillement)
    sortie = {}
    for k in range(max(esp.pluie_jours[1], 7), len(pluie)):
        jour = debut + timedelta(days=k)
        if not debut_c <= jour <= fin_c:
            continue
        p, t, g = M.entrees_meteo(esp, k, pluie, tmin, tsol, ensoleillement)
        if np.isnan(p) or np.isnan(t):
            continue
        s = facteur_saison(esp, jour, lat)
        f = {n: float(v) for n, v in
             M.facteurs_meteo(esp, p, t, g, M.episode_pluie(esp.pluie_jours, k, pluie)).items()}
        meteo = f["pluie"] * f["sol"] * f["gel"]
        sortie[jour] = {"saison": s, "calendrier": s, "indice": s * meteo * f["episode"], "sans_episode": s * meteo,
                        **{f"saison×{d}": s * f[d] for d in DIAGNOSTICS}}
    return sortie


def cas_meteo(esp, d: pd.DataFrame) -> pd.DataFrame:
    """Comme `validation.cas_meteo` : un jour et une maille de 0,1°, en saison, assez ancien."""
    d = d.assign(lat1=d["lat"].round(1), lon1=d["lon"].round(1)).drop_duplicates(subset=["date", "lat1", "lon1"])
    d = d[d["date"] <= pd.Timestamp(date.today() - timedelta(days=14))]
    return d[[facteur_saison(esp, t.date(), la) > 0 for t, la in zip(d["date"], d["lat"])]] if len(d) else d


def test_meteo(esp, premier_mois, cas, series, rng) -> dict:
    lignes = []
    for _, o in cas.iterrows():
        jour = o["date"].date()
        s = [series.get((float(o["lat1"]), float(o["lon1"]), an)) for an in annees(jour, premier_mois)]
        if not s or any(x is None for x in s):
            continue
        s = coller(s)
        pre = esp.milieu != "foret"     # comme la validation : un pré à l'altitude du modèle, à plat
        nj = notes_jours(esp, s, s["altitude"] if pre else float(o["altitude"]),
                         0.0 if pre else float(o["ensoleillement"]), float(o["lat"]), *campagne(jour, premier_mois))
        if jour not in nj:
            continue
        meme = [j for j in nj if j != jour and j.weekday() == jour.weekday()]
        t_mois = [j for j in meme if j.month == jour.month]
        t_saison = [j for j in meme if nj[j]["saison"] > 0]
        if not t_mois or not t_saison:
            continue
        ligne = {"mois": jour.month}
        for nom, v in nj[jour].items():
            ligne[f"mois:{nom}"] = V._paire(v, np.array([nj[j][nom] for j in t_mois]))
            ligne[f"saison:{nom}"] = V._paire(v, np.array([nj[j][nom] for j in t_saison]))
        lignes.append(ligne)
    p = pd.DataFrame(lignes)
    n = len(p)
    if n < V.MIN_CAS:
        return {"n": n}
    ic = lambda v: [round(x, 3) for x in V.intervalle(lambda i: v[i].mean(), n, rng)]
    res = {"n": n, "cas_par_mois": {int(k): int(v) for k, v in p["mois"].value_counts().sort_index().items()},
           "notes": {}}
    cal = p["saison:calendrier"].to_numpy()
    for nom in ["calendrier", "indice", "sans_episode", *(f"saison×{d}" for d in DIAGNOSTICS)]:
        m, s = p[f"mois:{nom}"].to_numpy(), p[f"saison:{nom}"].to_numpy()
        r = {"auc_mois": round(float(m.mean()), 3), "ic_mois": ic(m),
             "auc_saison": round(float(s.mean()), 3), "ic_saison": ic(s)}
        if nom != "calendrier":
            r["ic_ecart_calendrier"] = ic(s - cal)
        res["notes"][nom] = r
    return res


def etudier() -> dict:
    cles = {c: [V.cle_taxon(nom)] for c, (_, nom, _) in ETUDIEES.items()}
    obs = {c: V.telecharger(k, c, V.INCERTITUDE_METEO_M) for c, k in cles.items()}
    fond = V.telecharger([5], "fond_champignons", V.INCERTITUDE_HABITAT_M)
    fond = fond[~fond["taxon"].isin({k for v in cles.values() for k in v})]
    blocs = V.Blocs()
    E.DE_FORET = [PLEUROTE]                 # `validation.lieux` ne calcule que son habitat
    lieux_fond = V.lieux(fond, blocs)
    rng = np.random.default_rng(V.GRAINE)
    sortie = {"calcule_le": date.today().isoformat(), "especes": {}}
    cas = {}
    for code, (esp, _, _) in ETUDIEES.items():
        lieux = V.lieux(obs[code], blocs)
        cas[code] = {"principal": cas_meteo(esp, lieux[lieux["foret_case"]] if esp.milieu == "foret" else lieux)}
        if esp.milieu == "foret":
            cas[code]["toutes_cases"] = cas_meteo(esp, lieux)
        sortie["especes"][code] = {
            "nom": esp.nom, "observations": int(len(obs[code])),
            "observations_par_mois": {int(k): int(v) for k, v in
                                      obs[code]["date"].dt.month.value_counts().sort_index().items()},
            "part_des_observations_en_foret": round(float(lieux["foret_case"].mean()), 3),
        }
        if esp.milieu == "foret":
            sortie["especes"][code]["habitat"] = V.test_habitat(
                esp, lieux[lieux["incertitude"] <= V.INCERTITUDE_HABITAT_M], lieux_fond, rng)
    cles_meteo = {(float(a), float(b), an)
                  for code, parts in cas.items() for d in parts.values()
                  for a, b, t in zip(d["lat1"], d["lon1"], d["date"])
                  for an in annees(t.date(), ETUDIEES[code][2])}
    series = V.meteo_passee(cles_meteo)
    for code, (esp, _, premier) in ETUDIEES.items():
        for nom, d in cas[code].items():
            sortie["especes"][code][f"meteo_{nom}"] = test_meteo(esp, premier, d, series, rng)
    SORTIE.parent.mkdir(parents=True, exist_ok=True)
    SORTIE.write_text(json.dumps(sortie, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(sortie, ensure_ascii=False, indent=1))
    return sortie


if __name__ == "__main__":
    etudier()
