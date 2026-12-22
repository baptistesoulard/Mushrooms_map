"""La garde des départs programmés : la carte du jour déjà en ligne arrête le job de la nuit."""
import re
from datetime import date, datetime, timezone

from champi import publication as P
from champi.config import RACINE


def instant(texte: str) -> float:
    return datetime.fromisoformat(texte).replace(tzinfo=timezone.utc).timestamp()


def test_le_jour_de_la_carte_change_a_23_h_utc():
    assert P.jour_de_la_carte(instant("2026-11-01T22:59")) == date(2026, 11, 1)
    assert P.jour_de_la_carte(instant("2026-11-01T23:20")) == date(2026, 11, 2)    # 0 h 20 à Paris
    assert P.jour_de_la_carte(instant("2026-07-01T23:20")) == date(2026, 7, 2)     # 1 h 20 l'été


def test_rien_a_refaire_quand_la_carte_du_jour_est_en_ligne():
    j = date(2026, 11, 2)
    assert P.a_faire(date(2026, 11, 1), j)        # celle d'hier : à calculer
    assert not P.a_faire(j, j)
    assert P.a_faire(None, j)                     # site muet : calculer plutôt que rien


def test_chaque_rendez_vous_de_la_nuit_calcule_le_bon_jour():
    """Trois rendez-vous après 23 h UTC et avant le matin : à l'heure, ils publient la carte du jour. Ceux de
    l'après-midi ne calculeraient encore que la veille, que la garde trouve en ligne : ils ne servent qu'en
    retard, et se suivent de deux heures au plus pour qu'il en tombe un dans la nuit quel que soit ce retard."""
    yml = (RACINE / ".github" / "workflows" / "carte.yml").read_text(encoding="utf-8")
    heures = [int(h) for liste in re.findall(r'cron: "\d+ ([\d,]+) \* \* \*"', yml) for h in liste.split(",")]
    assert sum(h == 23 or h <= 5 for h in heures) >= 3
    apres_midi = [h for h in heures if h >= 12]
    assert len(apres_midi) >= 5 and all(0 < b - a <= 2 for a, b in zip(apres_midi, apres_midi[1:]))
    assert "python3 -m champi.publication" in yml


def test_carte_en_retard_des_7_h_a_paris():
    assert P.en_retard(True, instant("2026-12-22T06:00"))          # 7 h l'hiver
    assert not P.en_retard(True, instant("2026-12-22T05:59"))
    assert P.en_retard(True, instant("2026-07-22T05:00"))          # 7 h l'été
    assert not P.en_retard(True, instant("2026-12-22T23:20"))      # 0 h 20 : la nuit commence
    assert not P.en_retard(False, instant("2026-12-22T11:00"))     # la carte est en ligne
