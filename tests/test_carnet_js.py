"""« Mon carnet » (site/carnet.js) : les trouvailles gardées sur le téléphone, leur sauvegarde, et la
reprise de l'ancien « Mes coins »."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

SITE = Path(__file__).resolve().parent.parent / "site"
NODE = shutil.which("node")

COUREUR = """
import { pathToFileURL } from "node:url";
const C = await import(pathToFileURL(process.argv[2]).href);
const codes = new Set(["cepe", "girolle"]);
const t = (id, plus = {}) => ({ id, lat: 45.9, lon: 6.3, espece: "cepe", date: "2026-10-03", ...plus });
const texte = C.sauvegarde([t("a", { note: "sous les hêtres", lieu: "Thônes" })]);
console.log(JSON.stringify({
  retour: C.lireSauvegarde(texte, codes),
  ancienFichier: C.lireSauvegarde(JSON.stringify({ format: "champi-coins", coins: [t("b", { de: "Léa" })] }), codes),
  autreFichier: C.lireSauvegarde('{"format":"autre"}', codes),
  illisible: C.lireSauvegarde("pas du JSON", codes),
  refus: [t("", {}), t("c", { lat: 200 }), t("d", { date: "hier" }), null].map((x) => C.propre(x, codes)),
  inconnue: C.propre(t("e", { espece: "truffe", note: "x".repeat(500) }), codes),
  fusion: C.fusionner([t("a"), t("b", { date: "2025-09-01" })], [t("a", { note: "n" }), t("c", { date: "2026-11-01" })]),
  anciens: C.anciens([t("moi"), t("signe", { auteur: "Sam" }), t("groupe", { auteur: "Léa" }), t("confie", { de: "Léa" })],
                     "Sam", codes).map((x) => x.id),
  groupes: C.regrouper([t("a"), t("b", { lat: 45.9002 }), t("c", { lat: 45.91 })]).map((g) => g.trouvailles.length),
}));
"""


@pytest.mark.skipif(NODE is None, reason="Node absent")
def test_carnet(tmp_path):
    (tmp_path / "coureur.mjs").write_text(COUREUR, encoding="utf-8")
    r = json.loads(subprocess.run([NODE, str(tmp_path / "coureur.mjs"), str(SITE / "carnet.js")], check=True,
                                  capture_output=True, encoding="utf-8").stdout)
    assert r["retour"] == [{"id": "a", "lat": 45.9, "lon": 6.3, "espece": "cepe", "date": "2026-10-03",
                            "note": "sous les hêtres", "lieu": "Thônes"}]
    assert [t["id"] for t in r["ancienFichier"]] == ["b"]
    assert r["autreFichier"] is None and r["illisible"] is None and r["refus"] == [None] * 4
    assert r["inconnue"]["espece"] == "autre" and len(r["inconnue"]["note"]) == 200
    assert [t["id"] for t in r["fusion"]] == ["c", "a", "b"] and r["fusion"][1]["note"] == "n"
    assert r["anciens"] == ["moi", "signe"]
    assert r["groupes"] == [2, 1]
