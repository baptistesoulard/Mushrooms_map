"""La lettre du jeudi : contenu sur une carte fabriquée, envoi sur un service fabriqué, sans réseau."""
import io
import json
import urllib.error
import uuid
from datetime import date, datetime, timezone

import pytest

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
    maintenant = datetime(2026, 12, 21, 23, 30, tzinfo=timezone.utc)
    contacts = [{"id": 1, "createdAt": "2026-12-21T10:00:00.000+01:00"},
                {"id": 2, "createdAt": "2026-12-20T10:00:00.000+01:00"},
                {"id": 3, "createdAt": "2026-11-01T10:00:00.000+01:00"},     # abonné de longue date
                {"id": 4, "createdAt": "pas une date"}]
    assert [c["id"] for c in L.nouveaux(contacts, {"2"}, maintenant)] == [1]


# --- L'envoi : réessayer, retenir, reprendre (2026-12-22) -----------------------------------------

def erreur(code, corps=b"{}"):
    return urllib.error.HTTPError("https://exemple.invalid", code, "non", {}, io.BytesIO(corps))


@pytest.fixture
def sans_attente(monkeypatch):
    pauses = []
    monkeypatch.setattr(L.time, "sleep", pauses.append)
    return pauses


def service(monkeypatch, *reponses):
    """`urlopen` qui rend ces réponses à tour de rôle (une exception : levée) ; les requêtes reçues."""
    recues, suite = [], list(reponses)

    def urlopen(req, timeout=None):
        recues.append(req)
        r = suite.pop(0)
        if isinstance(r, Exception):
            raise r
        return io.BytesIO(json.dumps(r).encode())
    monkeypatch.setattr(L.urllib.request, "urlopen", urlopen)
    return recues


def test_un_service_muet_est_reessaye(monkeypatch, sans_attente, capsys):
    """Une panne qui passe se réessaie, à la même adresse et avec le même corps ; un refus, jamais."""
    recues = service(monkeypatch, erreur(503), TimeoutError(), {"messageId": "1"})
    L.envoyer("cle", "a@b.fr", {"sujet": "s", "html": "h", "texte": "t"}, ["x@y.fr"], "")
    assert len(recues) == 3 and len({r.data for r in recues}) == 1
    assert sans_attente == list(L.ATTENTES[:2])
    assert uuid.UUID(json.loads(recues[0].data)["headers"]["idempotencyKey"])
    recues = service(monkeypatch, erreur(400))
    with pytest.raises(urllib.error.HTTPError):
        L._appel("smtp/email", "cle", {})
    assert len(recues) == 1
    assert "@" not in capsys.readouterr().out                # le journal est public


def test_un_doublon_refuse_veut_dire_deja_parti(monkeypatch, sans_attente):
    """La réponse s'est perdue, l'e-mail non : Brevo reconnaît la clé, et l'envoi compte pour fait."""
    service(monkeypatch, TimeoutError(), erreur(400, b'{"code": "duplicate_parameter"}'))
    L.envoyer("cle", "a@b.fr", {"sujet": "s", "html": "h", "texte": "t"}, ["x@y.fr"], "")


ABONNES = [{"id": 1, "email": "un@exemple.invalid", "attributes": {"DEPARTEMENT": "74"}},
           {"id": 2, "email": "deux@exemple.invalid", "attributes": {"DEPARTEMENT": "74", "ESPECE": "cepe"}},
           {"id": 3, "email": "trois@exemple.invalid", "attributes": {"DEPARTEMENT": "85"}},       # rien ce week-end
           {"id": 4, "email": "quatre@exemple.invalid", "attributes": {}}]


@pytest.fixture
def jeudi(monkeypatch, tmp_path, sans_attente):
    """Un jeudi d'envoi dans un dossier vide ; rend la liste des (destinataires, sujet) partis."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("BREVO_CLE", "cle")
    monkeypatch.setenv("LETTRE_LISTE", "3")
    monkeypatch.delenv("LETTRE_ESSAI", raising=False)
    monkeypatch.setattr(L, "jour_de_la_carte", lambda: date(2026, 12, 24))
    monkeypatch.setattr(L, "heure_de_paris", lambda: 8)
    monkeypatch.setattr(L, "abonnes", lambda cle, liste: ABONNES)
    monkeypatch.setattr(L, "lire_site", lambda chemin: CARTE if chemin == "data/carte.json"
                        else RESUMES[chemin.split("/")[-1].removesuffix(".json")])
    return []


def test_envoi_repris_la_ou_il_s_est_arrete(monkeypatch, jeudi, capsys):
    """L'envoi casse au deuxième groupe : le premier est retenu, et le départ suivant n'écrit qu'aux autres."""
    def envoyer(cle, expediteur, courriel, destinataires, desinscription):
        if panne and destinataires == ["deux@exemple.invalid"]:
            raise erreur(503)
        jeudi.append(destinataires)
    monkeypatch.setattr(L, "envoyer", envoyer)
    panne = True
    assert L.main(["envoyer"]) == 1                          # le travail échoue : on le saura
    assert jeudi == [["un@exemple.invalid"]] and L.retenus(L.SERVIS) == {"1"} and not L.ENVOYEE.exists()
    panne = False
    assert L.main(["envoyer"]) == 0
    assert jeudi == [["un@exemple.invalid"], ["deux@exemple.invalid"]] and L.ENVOYEE.exists()
    assert L.main(["envoyer"]) == 0                          # tout est parti : plus rien, même vendredi
    assert len(jeudi) == 2
    assert "@" not in capsys.readouterr().out


def test_un_refus_ne_prive_que_son_groupe(monkeypatch, jeudi):
    def envoyer(cle, expediteur, courriel, destinataires, desinscription):
        if destinataires == ["un@exemple.invalid"]:
            raise erreur(400)
        jeudi.append(destinataires)
    monkeypatch.setattr(L, "envoyer", envoyer)
    assert L.main(["envoyer"]) == 1
    assert jeudi == [["deux@exemple.invalid"]] and L.retenus(L.SERVIS) == {"2"}


def test_rien_ne_part_sans_la_carte_du_jour(monkeypatch, jeudi, sans_attente):
    """La carte d'hier encore en ligne : on attend un peu, puis le travail échoue sans rien envoyer."""
    monkeypatch.setattr(L, "jour_de_la_carte", lambda: date(2026, 12, 25))
    monkeypatch.setattr(L, "envoyer", lambda *a: jeudi.append(a))
    assert L.main(["envoyer"]) == 1
    assert not jeudi and sans_attente == list(L.ATTENTES)


def test_un_departement_illisible_arrete_l_envoi(monkeypatch, sans_attente):
    """Un code inconnu est sauté ; une panne ne fait pas partir une lettre à trous."""
    def lire(chemin):
        raise erreur(404 if "99" in chemin else 500)
    monkeypatch.setattr(L, "lire_site", lire)
    assert L.lire_resumes({"99"}) == {}
    with pytest.raises(urllib.error.HTTPError):
        L.lire_resumes({"74"})


@pytest.mark.parametrize("jour, attendu", [(23, "non"), (24, "oui"), (25, "oui"), (26, "non")])
def test_jeudi_et_vendredi_en_rattrapage(monkeypatch, jeudi, capsys, jour, attendu):
    monkeypatch.setattr(L, "jour_de_la_carte", lambda: date(2026, 12, jour))
    monkeypatch.delenv("GITHUB_OUTPUT", raising=False)
    L.main(["quand"])
    sortie = capsys.readouterr().out
    assert f"a_faire={attendu}\n" in sortie and "semaine=2026-S52" in sortie


@pytest.mark.parametrize("heure, attendu", [(1, "non"), (6, "non"), (7, "oui"), (21, "oui"), (22, "non")])
def test_jamais_la_nuit(monkeypatch, jeudi, capsys, heure, attendu):
    """La carte sort souvent entre minuit et 5 h : la lettre attend le matin, un passage suivant l'envoie."""
    monkeypatch.setattr(L, "heure_de_paris", lambda: heure)
    monkeypatch.delenv("GITHUB_OUTPUT", raising=False)
    L.main(["quand"])
    assert f"a_faire={attendu}\n" in capsys.readouterr().out
    if attendu == "non":
        monkeypatch.setattr(L, "abonnes", lambda *a: pytest.fail("aucune lettre de bienvenue la nuit"))
        assert L.main(["bienvenue"]) == 0


def test_bienvenue_retenue_groupe_par_groupe(monkeypatch, jeudi):
    """Les nouveaux abonnés servis sont retenus un groupe après l'autre : la nuit suivante ne reprend que les autres."""
    maintenant = datetime.now(timezone.utc).isoformat()
    monkeypatch.setattr(L, "abonnes", lambda cle, liste: [dict(a, createdAt=maintenant) for a in ABONNES])
    monkeypatch.setattr(L, "bienvenue", lambda deps, espece, *a: {"sujet": "s", "html": "h", "texte": "t"})

    def envoyer(cle, expediteur, courriel, destinataires, desinscription):
        if panne and destinataires == ["trois@exemple.invalid"]:
            raise erreur(503)
        jeudi.extend(destinataires)
    monkeypatch.setattr(L, "envoyer", envoyer)
    panne = True
    assert L.main(["bienvenue"]) == 1 and L.retenus(L.ACCUEILLIS) == {"1", "2"}
    panne = False
    assert L.main(["bienvenue"]) == 0 and L.retenus(L.ACCUEILLIS) == {"1", "2", "3"}
    assert jeudi == ["un@exemple.invalid", "deux@exemple.invalid", "trois@exemple.invalid"]
