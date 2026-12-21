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


def test_dessins_en_png():
    from champi.config import SITE
    for x in (SITE / "img" / "especes").glob("*.svg"):
        assert x.with_name(x.stem + "-dessin.png").exists(), x.name     # refaire si un dessin change


def test_couleurs_du_site():
    from champi import partage
    assert L.COULEURS == partage.NIVEAUX_COULEURS


def test_dates_week_end():
    from datetime import date
    assert L.dates_week_end(date(2026, 12, 26)) == "Samedi 26 et dimanche 27 décembre"
    assert L.dates_week_end(date(2026, 10, 31)) == "Samedi 31 octobre et dimanche 1er novembre"


def test_barometre():
    assert L.barometre(RESUMES, [2, 3]) == {"cepe": 1}          # girolle « possible » en Vendée : non


def test_mise_en_page():
    """Un ⚠ à côté des espèces qui ont un vrai sosie, les sosies en un encart à la fin (une ligne par
    espèce), l'astuce de la semaine, les dessins (sans crédit à afficher), et le baromètre si on le donne."""
    c = L.composer(("74", "85"), "", CARTE, {**RESUMES, "85": RESUMES["74"]}, tous=RESUMES)
    assert c["html"].count("Sosies à connaître") == 1 and c["html"].count("Bolet amer") == 1
    assert c["html"].index("Sosies à connaître") < c["html"].index("Ne consommez jamais")
    assert c["html"].count("Sosie à connaître, en bas") == 2          # le cèpe, dans les deux départements
    assert "L’astuce de la semaine" in c["html"] and "img/especes/cepe-dessin.png" in c["html"]
    assert ".jpg" not in c["html"] and "Photo" not in c["html"]
    assert "La France ce week-end" in c["html"] and "1 dép." in c["html"]
    assert "La France ce week-end" not in L.composer(("74",), "", CARTE, RESUMES)["html"]
    assert "probabilit" not in c["html"].lower() and "chance" not in c["html"].lower()


def test_lisible():
    """Le titre de rubrique une fois, la légende de la frise une fois, et un identifiant neuf par envoi
    (Gmail replierait sinon la lettre dans le fil de la précédente)."""
    c = L.composer(("74", "85"), "", CARTE, {**RESUMES, "85": RESUMES["74"]})
    assert c["html"].count("Vos départements ce week-end") == 1 and "Votre département" not in c["html"]
    assert c["html"].count("hors saison") == 1
    vus = []
    L._appel, avant = (lambda chemin, cle, corps=None: vus.append(corps)), L._appel
    try:
        L.envoyer("cle", "a@b.fr", c, ["x@y.fr"], "https://d")
        L.envoyer("cle", "a@b.fr", c, ["x@y.fr"], "https://d")
    finally:
        L._appel = avant
    assert vus[0]["headers"]["X-Entity-Ref-ID"] != vus[1]["headers"]["X-Entity-Ref-ID"]
    assert vus[0]["headers"]["List-Unsubscribe"] == "<https://d>"


def test_vrais_sosies():
    """« Peu de sosies… » n'est pas un sosie : rien dans l'encart pour le pied-de-mouton."""
    from champi.especes import ESPECES
    fiches = {x.code: x for x in ESPECES}
    assert L.sosie_a_connaitre(fiches["cepe"].confusions).startswith("Bolet amer")
    for code in ("pied_de_mouton", "trompette", "sparassis", "hygrophore_mars"):
        assert L.sosie_a_connaitre(fiches[code].confusions) == ""


def test_astuce_qui_tourne():
    from datetime import date
    vues = {L.astuce_de_la_semaine(["cepe", "girolle"], date.fromordinal(date(2026, 9, 5).toordinal() + 7 * k))
            for k in range(10)}
    assert len(vues) >= 8                                         # dix jeudis, presque jamais la même
    assert L.astuce_de_la_semaine(["oronge"], date(2026, 10, 3)) is None


def test_exemple_quand_rien_ne_pousse():
    vide = {"85": resume([0] * 8, [1] * 8), "74": resume([1] * 8, [1] * 8)}
    assert L.composer(("85",), "", CARTE, vide) is None
    c = L.exemple(("85",), CARTE, vide)
    assert c["sujet"].startswith("[Essai, verdicts inventés]") and "Vendée" in c["texte"]
    assert "verdicts de cet e-mail sont inventés" in c["html"]


def test_week_end_qui_se_suit():
    """Une carte qui commence un dimanche : ce dimanche n'est pas le samedi d'après."""
    jours = [f"2026-12-{j}" for j in range(20, 28)]            # dimanche 20 → dimanche 27
    assert L.jours_du_week_end(jours) == [6, 7]
    assert L.jours_du_week_end(jours[:7]) == [6]


def test_bienvenue_hors_saison():
    """L'inscription confirmée et, hors saison, le retour des espèces à la latitude du département
    (`modele.prochaines_saisons`) ; ce qui pousse déjà, en tête."""
    carte = {**CARTE, "departements": [dict(d, centre=[46.0, 6.4]) for d in CARTE["departements"]]}
    hiver = {"74": resume([0] * 8, [0] * 8), "85": resume([0] * 8, [3] * 8)}
    c = L.bienvenue(("74",), "", carte, hiver, "https://d")
    assert c["sujet"] == "C'est confirmé : la lettre de la pousse pour Haute-Savoie"
    assert "C'est calme" in c["texte"] or "c'est calme" in c["texte"]
    assert "Cèpe : " in c["texte"] and "Girolle : " in c["texte"] and "en saison" not in c["texte"]
    assert "https://d" in c["html"] and "img/especes/cepe-dessin.png" in c["html"]
    c = L.bienvenue(("85", "74"), "", carte, hiver)
    assert "vos 2 départements" in c["sujet"] and "Girolle : Vendée par endroits (en saison), Haute-Savoie " in c["texte"]
    assert c["html"].count("img/especes/girolle-dessin.png") == 1      # un seul tableau : une ligne par espèce
    assert c["texte"].index("Girolle") < c["texte"].index("Cèpe")       # ce qui pousse déjà, en tête
    assert "rendez-vous jeudi" in c["texte"]
    assert L.bienvenue(("74",), "cepe", carte, hiver)["texte"].count(" : mi-") + \
        L.bienvenue(("74",), "cepe", carte, hiver)["texte"].count(" : début ") + \
        L.bienvenue(("74",), "cepe", carte, hiver)["texte"].count(" : fin ") == 1   # seulement l'espèce choisie
    assert L.bienvenue(("99",), "", carte, hiver) is None
    assert "probabilit" not in c["html"].lower() and "chance" not in c["html"].lower()


def test_bienvenue_en_saison_mais_calme():
    """« en saison » en gris, et la phrase qui l'explique, quand c'est la période mais rien en ce moment."""
    carte = {**CARTE, "departements": [dict(d, centre=[46.0, 6.4]) for d in CARTE["departements"]]}
    c = L.bienvenue(("74",), "", carte, {"74": resume([1] * 8, [0] * 8)})
    assert "Cèpe : en saison" in c["texte"] and "mais rien ne pousse en ce moment" in c["html"]
    assert "défavorable" not in c["html"].split("Le retour des champignons")[1].split("Ne consommez")[0]


def test_nouveaux():
    """Seulement les contacts pas encore accueillis et arrivés depuis moins de trois jours."""
    from datetime import datetime, timezone
    maintenant = datetime(2026, 12, 21, 23, 30, tzinfo=timezone.utc)
    contacts = [{"id": 1, "createdAt": "2026-12-21T10:00:00.000+01:00"},
                {"id": 2, "createdAt": "2026-12-20T10:00:00.000+01:00"},
                {"id": 3, "createdAt": "2026-11-01T10:00:00.000+01:00"},     # abonné de longue date
                {"id": 4, "createdAt": "pas une date"}]
    assert [c["id"] for c in L.nouveaux(contacts, {"2"}, maintenant)] == [1]
