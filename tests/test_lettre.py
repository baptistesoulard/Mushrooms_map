"""La lettre du jeudi : contenu sur une carte fabriquée, sans réseau."""
from champi import lettre as L

# Jeudi 24 décembre 2026 : samedi = rang 2, dimanche = rang 3.
JOURS = [{"date": f"2026-12-{j}"} for j in range(24, 32)]
CARTE = {"jours": JOURS,
         "especes": [{"code": "cepe", "nom": "Cèpe"}, {"code": "girolle", "nom": "Girolle"}],
         "departements": [{"code": "74", "nom": "Haute-Savoie", "page": "departements/haute-savoie/"},
                          {"code": "85", "nom": "Vendée", "page": "departements/vendee/"}]}


def resume(cepe, girolle):
    return {"cepe": [{"niveau": n} for n in cepe], "girolle": [{"niveau": n} for n in girolle]}


RESUMES = {"74": resume([4, 4, 4, 3, 1, 1, 1, 1], [1] * 8), "85": resume([0] * 8, [2] * 8)}


def test_week_end():
    assert L.jours_du_week_end([j["date"] for j in JOURS]) == [2, 3]


def test_choix_abonne():
    assert L.choix_abonne({"DEPARTEMENT": "74, 2a,74", "ESPECE": "cepe"}) == (("74", "2A"), "cepe")
    assert L.choix_abonne({}) == ((), "")


def test_composer():
    c = L.composer(("85", "74"), "", CARTE, RESUMES, "https://exemple.invalid/desinscription")
    assert c["sujet"] == "Votre champimétéo du week-end : cèpe (Haute-Savoie)"
    assert "favorable samedi, par endroits dimanche" in c["texte"]
    assert "Vendée" not in c["texte"]                  # rien à annoncer là-bas : absente
    assert "https://exemple.invalid/desinscription" in c["html"]
    assert "jamais si votre récolte se mange" in c["texte"]
    assert "probabilit" not in c["html"].lower() and "chance" not in c["html"].lower()


def test_rien_a_annoncer():
    assert L.composer(("85",), "", CARTE, RESUMES) is None
    assert L.composer(("74",), "girolle", CARTE, RESUMES) is None   # seulement l'espèce choisie


def test_frise():
    c = L.composer(("74",), "", CARTE, RESUMES)
    assert c["html"].count('title="favorable"') == 3 and "sam." in c["html"]   # jeudi → mercredi, 7 jours
    L.FRISE = False
    try:
        assert 'title="favorable"' not in L.composer(("74",), "", CARTE, RESUMES)["html"]
    finally:
        L.FRISE = True


def test_couleurs_du_site():
    from champi import partage
    assert L.COULEURS == partage.NIVEAUX_COULEURS


def test_dates_week_end():
    from datetime import date
    assert L.dates_week_end(date(2026, 12, 26)) == "Samedi 26 et dimanche 27 décembre"
    assert L.dates_week_end(date(2026, 10, 31)) == "Samedi 31 octobre et dimanche 1er novembre"
