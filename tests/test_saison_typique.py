"""La saison typique (champi/saison_typique.py) : la table se lit pareil en Python (export) et dans
le navigateur (site/modele.js, meteoTypique et indicesTypiques), et sa moyenne est celle des jours."""
import json
import shutil
import subprocess
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pytest

from champi import especes as E
from champi import modele as M
from champi import saison_typique as S
from champi.export_france import calme

SITE = Path(__file__).resolve().parent.parent / "site"
NODE = shutil.which("node")


def _table(rng, codes, ny=6, nx=7):
    return S.Table({
        "codes": np.array(codes), "lat0": 44.0, "lon0": 4.0, "pas": 0.25,
        "altitudes": np.array(S.ALTITUDES), "periode": np.array(S.ANNEES),
        "valeurs": rng.integers(0, S.PAR + 1, (len(codes), 12, len(S.ALTITUDES), ny, nx)).astype(np.uint8),
    })


def test_interpolation_aux_noeuds_et_bornes():
    rng = np.random.default_rng(1)
    t = _table(rng, ["cepe"])
    v = t.valeurs["cepe"][9].astype(float) / S.PAR
    # Sur un nœud et une altitude de la table : la valeur même.
    p = t.poids([44.5], [4.75], [800])
    assert p("cepe", 10)[0] == pytest.approx(v[2, 2, 3], abs=1e-6)
    # Entre deux altitudes : la moitié de chacune.
    p = t.poids([44.5], [4.75], [1000])
    assert p("cepe", 10)[0] == pytest.approx((v[2, 2, 3] + v[3, 2, 3]) / 2, abs=1e-6)
    # Plus haut que la dernière altitude, hors de la grille : les bords, sans erreur.
    p = t.poids([60.0], [-20.0], [4000])
    assert p("cepe", 10)[0] == pytest.approx(v[-1, -1, 0], abs=1e-6)


def test_moyenne_des_jours():
    """Une météo constante donne une moyenne égale à la météo du jour (saison comprise)."""
    esp = next(e for e in E.ESPECES if e.code == "cepe")
    n, lats = 400, np.array([[45.0], [46.0]])
    debut = date(2023, 1, 1) - timedelta(days=S.AVANCE_JOURS)
    jours = [debut + timedelta(days=j) for j in range(n)]
    forme = (n, 2, 3)
    pluie, tmin, tsol = np.full(forme, 4.0, np.float32), np.full(forme, 5.0, np.float32), np.full(forme, 12.0, np.float32)
    relief = np.zeros((2, 3), np.float32)
    garde = np.array([d.year == 2023 for d in jours])
    mois = np.array([d.month for d in jours])
    m = S.meteo_moyenne(esp, debut, pluie, tmin, tsol, relief, lats, mois, garde)
    attendu = []
    for d in (d for d in jours if d.year == 2023 and d.month == 10):
        f = M.facteurs_meteo(esp, np.float32(4.0 * (esp.pluie_jours[1] - esp.pluie_jours[0] + 1)), np.float32(12.0), 0,
                             np.float32(4.0 * E.EPISODE_JOURS))
        attendu.append(M.facteur_saison(esp, d, 45.0) * f["pluie"] * f["episode"] * f["sol"] * f["gel"])
    assert m[9, 0, 0, 0] == pytest.approx(float(np.mean(attendu)), abs=1e-5)
    # Plus haut, plus froid : jamais plus favorable qu'au niveau de la mer quand le sol est déjà frais.
    assert m[9, -1, 0, 0] <= m[9, 0, 0, 0] + 1e-9


def test_calme():
    assert calme([]) and calme([{"part_bon": 0.01}])
    assert not calme([{"part_bon": 0.01}, {"part_bon": 0.2}])


COUREUR = """
import { readFileSync, writeFileSync } from "node:fs";
import { pathToFileURL } from "node:url";
const [, , modele, entree, sortie] = process.argv;
const M = await import(pathToFileURL(modele).href);
const f = JSON.parse(readFileSync(entree, "utf8"));
const res = {};
for (const esp of f.regles.especes) {
  res[esp.code] = Array.from(M.indicesTypiques(esp, f.cases, f.v[esp.code], f.T, f.regles.communs));
}
writeFileSync(sortie, JSON.stringify(res));
"""


@pytest.mark.skipif(NODE is None, reason="Node absent")
def test_navigateur_egal_export(tmp_path):
    rng = np.random.default_rng(20261206)
    especes = [e for e in E.ESPECES if e.milieu == "foret"]
    t = _table(rng, [e.code for e in especes])
    n = 300
    cases = {
        "lat": rng.uniform(43.8, 45.6, n), "lon": rng.uniform(3.8, 5.7, n),
        "altitude": rng.integers(0, 2800, n).astype(np.float32),
        "pente": rng.integers(0, 60, n).astype(np.uint8), "essence": rng.integers(0, 15, n).astype(np.uint8),
        "ouverte": rng.random(n) < 0.2, "roche": rng.integers(0, 4, n).astype(np.uint8),
        "ph": np.where(rng.random(n) < 0.2, 0, rng.integers(35, 85, n)).astype(np.uint8),
    }
    regles = E.en_json()
    mois = 10
    entree = {
        "regles": {**regles, "especes": [r for r in regles["especes"] if r["code"] in t.valeurs]},
        "T": t.en_dict(),
        "v": {c: t.image(c, mois).ravel().tolist() for c in t.valeurs},
        "cases": {k: [float(x) for x in v] for k, v in cases.items()},
    }
    (tmp_path / "entree.json").write_text(json.dumps(entree))
    (tmp_path / "coureur.mjs").write_text(COUREUR)
    subprocess.run([NODE, str(tmp_path / "coureur.mjs"), str(SITE / "modele.js"), str(tmp_path / "entree.json"),
                    str(tmp_path / "sortie.json")], check=True)
    js = json.loads((tmp_path / "sortie.json").read_text())
    p = t.poids(cases["lat"], cases["lon"], cases["altitude"])
    for esp in especes:
        h = M.facteur_habitat(esp, cases["essence"], cases["ouverte"], cases["roche"], cases["altitude"],
                              cases["pente"], cases["lat"], ph=cases["ph"])
        attendu = M.indice(h, 1.0, {"meteo": p(esp.code, mois)})
        assert np.allclose(js[esp.code], attendu, atol=1e-5), esp.code


def test_export_ecrit_chaque_mois(tmp_path, monkeypatch):
    """L'export : un aperçu par espèce et par mois, les carrés de chaque mois, la table pour le
    navigateur, et le mois où chaque espèce a le plus de forêt aux bonnes conditions."""
    from types import SimpleNamespace
    from PIL import Image
    from champi import export_france as X
    from champi.grille import Grille, lonlat_vers_merc

    monkeypatch.setattr(X, "SITE_DATA", tmp_path)
    rng = np.random.default_rng(3)
    esp = next(e for e in E.ESPECES if e.code == "cepe")
    t = _table(rng, ["cepe"])
    t.valeurs["cepe"][:] = 0
    t.valeurs["cepe"][9] = S.PAR                                # octobre : la météo idéale partout
    lat, lon = np.array([44.6, 44.7]), np.array([4.6, 4.7])
    x, y = lonlat_vers_merc(lon, lat)
    g = Grille(float(x.min()) - 500, float(y.max()) + 500, 1000.0, 20, 20)
    ech = SimpleNamespace(lat=lat, lon=lon, altitude=np.array([300.0, 900.0]), protege=np.zeros(2, bool))
    ap = X.Apercu(g, ech)
    typ = X.Typique(t, ap, np.ones(2), ech)
    for e in E.DE_FORET:                                         # les couches des carrés, dans l'ordre
        typ.foret(e, np.array([0.8, 0.3]) if e is esp else np.zeros(2))
    sortie = typ.ecrire([esp], {"cepe": True})
    assert sortie["especes"]["cepe"]["calme"] is True
    parts = sortie["especes"]["cepe"]["parts"]
    assert parts[9] == 0.5 and sum(parts) == 0.5                # la case à 0,8 ; pas celle à 0,3
    assert (tmp_path / "vue" / "t10.png").exists() and (tmp_path / "vue_fine" / "t1.png").exists()
    a = np.asarray(Image.open(tmp_path / "apercu" / "cepe_t10.png"))
    assert a[a <= X.ECHELLE].max() == round(0.8 * X.ECHELLE)
    tab = np.asarray(Image.open(tmp_path / "typique" / "cepe_10.png"))
    assert tab.shape == (len(S.ALTITUDES) * t.ny, t.nx) and tab.max() == S.PAR
