"""La veille : quoi écrire quand la carte manque ou qu'un travail échoue."""
from datetime import datetime

import pytest

from champi import veille as V
from champi.config import RACINE

MATIN = datetime(2026, 12, 10, 11, 38)
LIEN = "https://exemple.invalid/runs/1"


def travaux(retard="non", **resultats):
    t = {nom: {"result": "success", "outputs": {}} for nom in V.ECHECS}
    t["verifier"]["outputs"] = {"a_faire": "oui", "en_retard": retard}
    for nom, r in resultats.items():
        t[nom]["result"] = r
    return t


def test_rien_a_dire_quand_tout_va_bien():
    assert V.message(travaux(), LIEN, MATIN) is None
    assert V.message(travaux(heberger="skipped", lettre="skipped"), LIEN, MATIN) is None
    assert V.message({}, LIEN, MATIN) is None


def test_carte_sortie_en_retard():
    m = V.message(travaux(retard="oui"), LIEN, MATIN)
    assert m["sujet"] == "Champimétéo : la carte du jour est sortie en retard"
    assert "Ce jeudi 10 décembre, la carte n'est sortie que vers 11 h 38" in m["texte"] and LIEN in m["texte"]


@pytest.mark.parametrize("nom", ["construire", "publier"])
def test_carte_pas_publiee(nom):
    """Un calcul en échec laisse la carte d'avant : même en retard, ne jamais dire qu'elle est en ligne."""
    m = V.message(travaux(retard="oui", **{nom: "failure"}), LIEN, MATIN)
    assert m["sujet"] == "Champimétéo : la carte n'a pas pu être publiée"
    assert V.ECHECS[nom] in m["texte"] and "garde la dernière carte" in m["texte"] and "n'est sortie que" not in m["texte"]


def test_lettre_en_echec():
    m = V.message(travaux(lettre="failure"), LIEN, MATIN)
    assert m["sujet"] == "Champimétéo : un travail de la nuit a échoué" and V.ECHECS["lettre"] in m["texte"]
    assert "<p>" in m["html"] and "n&#x27;" in m["html"]                    # le texte, échappé


def test_chaque_travail_du_workflow_est_surveille():
    """`prevenir` attend tous les autres travaux de `carte.yml`, et la veille sait nommer l'échec de chacun."""
    import re
    yml = (RACINE / ".github" / "workflows" / "carte.yml").read_text(encoding="utf-8")
    noms = set(re.findall(r"^  (\w+):$", yml.split("\njobs:\n")[1], re.M))
    attendus = {n.strip() for n in re.search(r"prevenir:\n    needs: \[(.*?)\]", yml).group(1).split(",")}
    assert noms - {"prevenir"} == attendus == set(V.ECHECS)


def test_sans_cle_personne_n_est_prevenu_mais_rien_ne_casse(monkeypatch, capsys):
    import json
    monkeypatch.delenv("BREVO_CLE", raising=False)
    monkeypatch.setenv("TRAVAUX", json.dumps(travaux(construire="failure")))
    monkeypatch.setattr(V, "envoyer", lambda *a: pytest.fail("aucun envoi sans clé"))
    assert V.main() == 0
    assert "BREVO_CLE absent" in capsys.readouterr().out


def test_un_seul_destinataire_jamais_dans_le_journal(monkeypatch, capsys):
    import json
    partis = []
    monkeypatch.setenv("BREVO_CLE", "cle")
    monkeypatch.setenv("TRAVAUX", json.dumps(travaux(publier="failure")))
    monkeypatch.setattr(V, "adresse_du_compte", lambda cle: "compte@exemple.invalid")
    monkeypatch.setattr(V, "envoyer", lambda cle, exp, courriel, a, desinscription: partis.append(a))
    assert V.main() == 0
    assert partis == [["compte@exemple.invalid"]] and "@" not in capsys.readouterr().out
