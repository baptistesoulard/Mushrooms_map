"""« Télécharger mon département » (site/horsligne.js) : les images du plan et les fichiers à garder."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

SITE = Path(__file__).resolve().parent.parent / "site"
NODE = shutil.which("node")

COUREUR = """
import { pathToFileURL } from "node:url";
const H = await import(pathToFileURL(process.argv[2]).href);
// Un carré de 100 km avec un trou de 60 km au milieu, et une île à l'est.
const km = 1000;
const carre = (x, y, c) => [[x, y], [x + c, y], [x + c, y + c], [x, y + c]];
const polys = [carre(0, 0, 100 * km), carre(20 * km, 20 * km, 60 * km), carre(150 * km, 0, 2 * km)];
const contour = H.anneaux({ origine: [1000, 9000], unite: 100, trace: "M0 0 10 0 0 10 z" });
const carte = {
  blocs: { cote: 36864, liste: ["0_0", "1_0", "1_1", "4_0", "9_9"] }, jours: [{}, {}], zones: {}, vue_fine: {},
  especes: [{ code: "cepe" }, { code: "coulemelle", milieu: "pre" }], fine: { id: "abc" },
};
console.log(JSON.stringify({
  contour,
  carres: H.carres(polys, 10 * km).map((c) => c.join(",")),
  zooms: [...new Set(H.images(polys, 9).map((t) => t.z))],
  url: H.urlPlan({ z: 12, x: 2119, y: 1457 }),
  sans: H.fichiers(carte, polys, "74", false),
  avec: H.fichiers(carte, polys, "74", true),
  pack: [H.PACK, H.FOND],
}));
"""


@pytest.fixture(scope="module")
def r(tmp_path_factory):
    if NODE is None:
        pytest.skip("Node absent")
    dossier = tmp_path_factory.mktemp("horsligne")
    (dossier / "coureur.mjs").write_text(COUREUR, encoding="utf-8")
    return json.loads(subprocess.run([NODE, str(dossier / "coureur.mjs"), str(SITE / "horsligne.js")], check=True,
                                     capture_output=True, encoding="utf-8").stdout)


def test_contour_en_mercator(r):
    assert r["contour"] == [[[1000, 9000], [2000, 9000], [2000, 8000]]]


def test_carres_du_departement(r):
    carres = set(r["carres"])
    assert {"0,0", "10,10", "1,5", "5,0", "15,0"} <= carres      # le bord, l'intérieur, l'île
    assert "5,5" not in carres and "13,0" not in carres          # ni le trou, ni entre les deux
    assert r["zooms"] == [6, 7, 8, 9]


def test_fichiers_a_garder(r):
    sans, avec = set(r["sans"]), set(r["avec"])
    assert {"data/carte.json", "data/resumes/74.json", "data/apercu/cepe_1.png", "data/communes/coulemelle_0.png",
            "data/zones/0_0.png", "data/meteo/4_0.bin", "habitat/blocs/1_0_c.png"} <= sans
    assert not any("9_9" in f or "1_1" in f or "habitat/fin" in f for f in sans) and "data/communes/cepe_0.png" not in sans
    assert not any(re.search(r"habitat/blocs/.*_[abd]\.png", f) for f in sans)     # 50 m jamais en clair
    assert {"habitat/fin/abc/0_0_a.bin", "habitat/fin/abc/0_0_d.bin"} <= avec - sans
    assert len(r["sans"]) == len(sans)


def test_memes_noms_de_caches_que_le_service_worker(r):
    sw = (SITE / "sw.js").read_text(encoding="utf-8")
    version = re.search(r'const VERSION = "([^"]+)"', sw).group(1)
    assert r["pack"] == [f"{version}-pack", f"{version}-pack-fond"]
    assert "const PACK = `${VERSION}-pack`;" in sw and "const FOND = `${PACK}-fond`;" in sw


def test_plan_de_la_carte_et_du_telechargement(r):
    assert "TILEMATRIX=12&TILEROW=1457&TILECOL=2119&LAYER=GEOGRAPHICALGRIDSYSTEMS.PLANIGNV2" in r["url"]
    assert "L.tileLayer(PLAN," in (SITE / "carte.js").read_text(encoding="utf-8")
