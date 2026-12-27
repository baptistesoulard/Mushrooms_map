"""Pages par département : phrases, tableau et garde-fous, sur des résumés fabriqués."""
import json
import re
from datetime import date, timedelta

from champi import especes as E
from champi import pages
from champi import pages_departements as P
from champi.config import DATA
from champi.forets import charger as charger_forets, nom_propre

DEPARTEMENTS = json.loads((DATA / "departements.json").read_text(encoding="utf-8"))

JOURS = [date(2026, 11, 1) + timedelta(days=k) for k in range(8)]
ESPECES = [
    {"code": "cepe", "nom": "Cèpe", "de": "du cèpe", "latin": "Boletus edulis",
     "confusions": "Bolet amer (Tylopilus felleus) : pores rosés."},
    {"code": "girolle", "nom": "Girolle", "de": "de la girolle", "latin": "Cantharellus cibarius"},
    {"code": "morille", "nom": "Morille", "de": "de la morille", "latin": "Morchella spp."},
]
VERDICTS = ["Hors saison", "Conditions défavorables", "Pousse possible, sans plus",
            "Conditions favorables par endroits", "Conditions favorables"]


def jour(niveau, communes=("Pouzauges", "Mauléon")):
    return {"niveau": niveau, "verdict": VERDICTS[niveau], "phrases": ["Une phrase."], "indice_moyen": niveau / 4,
            "communes": [{"nom": c} for c in communes]}


def resumes(cepe, girolle, morille):
    return {"cepe": [jour(n) for n in cepe], "girolle": [jour(n) for n in girolle],
            "morille": [jour(n) for n in morille]}


def test_articles_et_enumeration():
    assert P.article("du cèpe") == "le cèpe" and P.article("de la girolle") == "la girolle"
    assert P.enumerer(["a"]) == "a" and P.enumerer(["a", "b", "c"]) == "a, b et c"


def test_synthese():
    r = resumes([4] * 8, [1, 1, 2, 4, 4, 3, 3, 3], [0] * 8)
    assert P.synthese(ESPECES, r, JOURS) == [
        "Aujourd'hui, bonnes conditions pour le cèpe.",
        "Dans la semaine, bonnes conditions aussi pour la girolle (dès mercredi 4 novembre).",
        "Hors saison toute la semaine : la morille.",
    ]
    rien = resumes([1] * 8, [3] * 8, [0] * 8)
    assert P.synthese(ESPECES, rien, JOURS)[0] == "Aujourd'hui, bonnes conditions par endroits pour la girolle."


def test_page_departement():
    r = resumes([4] * 8, [1] * 8, [0] * 8)
    r["cepe"][0]["communes"] = [{"nom": "Saint-<Mesmin>"}]
    page = P.page_departement({"code": "85", "nom": "Vendée"}, ESPECES, r, JOURS, "2026-11-01T05:20+00:00")
    assert f'<meta name="robots" content="{"index, follow" if pages.INDEXER else "noindex, nofollow"}">' in page
    assert "<title>Où trouver des champignons en Vendée (85) cette semaine</title>" in page
    assert "<h1>Où trouver des champignons en Vendée cette semaine</h1>" in page
    assert len(re.search(r'<meta name="description" content="([^"]+)"', page).group(1)) <= 160   # ce que Google affiche
    assert '<header class="dep-tete">' in page and "sur-titre" not in page
    assert '<p class="reponse">Aujourd&#x27;hui, bonnes conditions pour le cèpe.</p>' in page
    assert '<footer class="pied-site">' in page                              # le pied commun
    assert "Calculé le dimanche 1er novembre 2026 à 6\u00a0h\u00a020" in page          # heure de Paris, heure d'hiver
    assert len(re.findall(r'<a class="niveau n\w"', page)) == 2 * 8       # la morille, hors saison toute la semaine, n'y est pas
    # Les sources, une phrase en bas, renvoyant aux licences et à la méthode ; l'ONF seulement avec des forêts nommées.
    assert '<p class="muet sources">Sources : BD Forêt (IGN), lithologie (BRGM), météo Open-Meteo. ' in page
    assert 'href="../../a-propos.html">Licences</a>' in page and 'href="../../methode.html">Méthode</a>' in page
    assert "ONF" not in re.search(r'<p class="muet sources">.*?</p>', page).group(0)
    assert 'href="../../carte/#departement=85&amp;espece=cepe&amp;jour=2026-11-03"' in page   # sous /carte/
    assert "Saint-&lt;Mesmin&gt;" in page and "<Mesmin>" not in page        # échappé
    # Un bloc pour l'espèce favorable ; les autres en une phrase (le tableau les montre toutes).
    detail = page.split('<ul class="ou">')[1].split("</ul>")[0]
    assert re.findall(r'<a class="nom-espece" href="../../especes/(.+?)/">', detail) == ["cepe"]   # et mène à sa fiche
    assert ('<p class="muet">Aucun jour favorable cette semaine : '
            '<a href="../../especes/girolle/">la girolle</a>.</p>') in page
    assert '<p class="muet">Hors saison toute la semaine : <a href="../../especes/morille/">la morille</a>.</p>' in page


def test_titres_et_descriptions_tiennent_dans_google():
    """Pour les 96 départements, quelles que soient la saison et les forêts : un titre de 60 caractères
    au plus, une description de 160 au plus qui donne la réponse du jour et sa date. Un seul département
    était testé : 94 descriptions sur 96 étaient coupées (2026-12-22)."""
    especes = E.en_json()["especes"]
    noms = sorted({nom_propre(f["nom"]) for f in charger_forets()["forets"]}, key=len)
    longues = [{"nom": n, "ha": 1000 + k} for k, n in enumerate(noms[-3:])]
    courtes = [{"nom": n, "ha": 1000 + k} for k, n in enumerate(noms[:4])]
    jours = [date(2026, 9, 22) + timedelta(days=k) for k in range(8)]
    titres = set()
    for code, nom in DEPARTEMENTS.items():
        titre = P.titre_page(code, nom)
        titres.add(titre)
        assert len(titre) <= 60 and nom in titre and f"({code})" in titre, titre
        lieu = pages.dans(code, nom)
        for n in range(5):
            r = {x["code"]: [jour(n)] * 8 for x in especes}
            prochaines = P.prochaines_saisons({"code": code, "centre": [46.0, 2.0]}, especes, r, jours)
            for forets in ([], courtes, longues):
                d = P.description_page(lieu, especes, r, jours, forets, prochaines)
                assert len(d) <= 160 and d.startswith(f"Le 22 septembre {lieu} : ") and d.endswith("."), d
    assert len(titres) == 96
    assert P.titre_page("85", "Vendée") == "Où trouver des champignons en Vendée (85) cette semaine"
    assert P.titre_page("04", "Alpes-de-Haute-Provence") == "Où trouver des champignons : Alpes-de-Haute-Provence (04)"


def test_description_du_jour():
    """Le verdict le plus haut d'abord ; quand rien ne pousse, ce qui revient."""
    forets = [{"nom": "Forêt domaniale de Mervent", "ha": 2548}, {"nom": "Domaine de Chambord", "ha": 5057}]
    tous = {x["code"]: x for x in ESPECES}
    def d(cepe, girolle, morille, prochaines=()):
        return P.description_page("en Vendée", ESPECES, resumes([cepe] * 8, [girolle] * 8, [morille] * 8), JOURS,
                                  forets, list(prochaines))
    assert d(4, 4, 3) == ("Le 1er novembre en Vendée : conditions favorables pour le cèpe et la girolle. "
                          "Forêt de Mervent. Mis à jour chaque matin.")
    assert "conditions favorables par endroits pour le cèpe." in d(3, 2, 0)
    assert "pousse possible pour la girolle." in d(1, 2, 0)
    assert d(1, 0, 0, [(tous["morille"], date(2027, 3, 28))]).startswith(
        "Le 1er novembre en Vendée : rien de favorable. Prochaine pleine saison : la morille fin mars. ")


def test_donnees_structurees_du_departement():
    """Le fil d'Ariane et les questions fréquentes : celles des données structurées sont, mot pour
    mot, celles écrites dans la page."""
    import html
    import json
    r = resumes([4] * 8, [3] * 8, [0] * 8)
    page = P.page_departement({"code": "40", "nom": "Landes"}, ESPECES, r, JOURS, "2026-11-01T05:20+00:00")
    graphe = json.loads(re.search(r'<script type="application/ld\+json">(.+?)</script>', page).group(1))["@graph"]
    types = {g["@type"]: g for g in graphe}
    assert set(types) == {"WebPage", "BreadcrumbList", "FAQPage"}
    assert [x["name"] for x in types["BreadcrumbList"]["itemListElement"]] == [pages.NOM, "Départements", "Landes"]
    assert types["BreadcrumbList"]["itemListElement"][2]["item"] == f"{pages.ADRESSE}departements/landes/"
    faq = page.split('<section class="a-cote faq">')[1].split("</section>")[0]
    visibles = [(html.unescape(q), html.unescape(rep))
                for q, rep in re.findall(r"<h3>(.+?)</h3>\n  <p>(.+?)</p>", faq)]
    attendues = [(q["name"], q["acceptedAnswer"]["text"]) for q in types["FAQPage"]["mainEntity"]]
    assert visibles == attendues and len(attendues) == 5
    assert attendues[0][0] == "Y a-t-il des champignons en ce moment dans les Landes ?"
    assert attendues[0][1].startswith("Aujourd'hui, bonnes conditions pour le cèpe.")
    assert "Pouzauges, Mauléon" in attendues[1][1] or "Pouzauges et Mauléon" in attendues[1][1]
    assert "probabilit" not in page.lower() and "chance de trouver" not in page.lower()


def test_chiffres_de_tete():
    r = resumes([2, 2, 4, 4, 2, 2, 2, 2], [1] * 8, [0] * 8)
    for j in r["cepe"]:
        j.update(part_bon=0.34, km2=503.0)
    esp = [dict(ESPECES[0], habituel=0.7), *ESPECES[1:]]
    assert P.chiffres(esp, r, JOURS) == [
        ("Le mieux placé aujourd'hui", "Cèpe", "Pousse possible, sans plus"),
        ("Forêt aux bonnes conditions", "34 %", "des 503 km² de forêt, pour le cèpe"),
        ("Meilleur jour de la semaine", "Mardi 3 novembre", "Cèpe : favorable"),
        ("D'habitude à cette date", "7 années sur 10", "en France, la météo du cèpe est favorable"),
    ]
    hors = resumes([0] * 8, [0] * 8, [0] * 8)
    assert P.chiffres(ESPECES, hors, JOURS) == [("Aujourd'hui", "Hors saison", "pour toutes les espèces suivies")]


def test_voisins_et_prepositions():
    r = resumes([4] * 8, [1] * 8, [0] * 8)
    voisins = [({"code": "44", "nom": "Loire-Atlantique"}, resumes([1] * 8, [3] * 8, [0] * 8)),
               ({"code": "79", "nom": "Deux-Sèvres"}, resumes([1] * 8, [1] * 8, [0] * 8))]
    page = P.page_departement({"code": "85", "nom": "Vendée"}, ESPECES, r, JOURS, "2026-11-01T05:20+00:00", voisins)
    assert '<li><a href="../loire-atlantique/">Loire-Atlantique (44)</a> : par endroits pour la girolle</li>' in page
    assert '<li><a href="../deux-sevres/">Deux-Sèvres (79)</a></li>' in page
    assert [pages.dans(c, n) for c, n in (("85", "Vendée"), ("40", "Landes"), ("01", "Ain"), ("75", "Paris"),
                                          ("83", "Var"), ("26", "Drôme"))] == \
        ["en Vendée", "dans les Landes", "dans l'Ain", "à Paris", "dans le Var", "dans la Drôme"]


def test_voisins_des_contours():
    """Les départements qui se touchent, tirés des contours versionnés : un coin commun ne compte pas."""
    from champi import carte_departements as C
    v = C.voisins(C.charger()["traces"])
    assert v["85"] == ["17", "44", "49", "79"] and v["2A"] == ["2B"] and v["75"] == ["92", "93", "94"]
    assert all(c in v[w] for c, l in v.items() for w in l)                  # symétrique


def test_index_par_numero():
    deps = [{"code": c, "nom": n} for c, n in (("21", "Côte-d'Or"), ("2A", "Corse-du-Sud"), ("19", "Corrèze"))]
    r = {d["code"]: resumes([4] * 8, [4] * 8, [0] * 8) for d in deps}
    page = P.page_index(deps, ESPECES, r, JOURS, "2026-11-01T05:20+00:00")
    assert re.findall(r'<li><a href="([\w-]+)/">', page) == ["correze", "corse-du-sud", "cote-d-or"]
    assert "favorable : cèpe et girolle" in page


def test_carte_des_departements():
    """Chaque département est un lien coloré au verdict de l'espèce du moment ; les données du
    choix (espèce, jour) suivent l'ordre des tracés."""
    import json
    deps = [{"code": c, "nom": n} for c, n in (("21", "Côte-d'Or"), ("2A", "Corse-du-Sud"), ("19", "Corrèze"))]
    r = {"21": resumes([4] * 8, [1] * 8, [0] * 8), "2A": resumes([2] * 8, [3] * 8, [0] * 8),
         "19": resumes([3] + [4] * 7, [0] * 8, [0] * 8)}
    contours = {"largeur": 100, "hauteur": 90, "traces": {"21": "M1 1l1 0 0 1z", "2A": "M5 5l1 0 0 1z",
                                                          "19": "M9 9l1 0 0 1z"}}
    page = P.page_index(deps, ESPECES, r, JOURS, "2026-11-01T05:20+00:00", contours)
    assert re.findall(r'<a href="[\w-]+/" data-dep="(\w+)"><path class="n(\w)"', page) == \
        [("19", "3"), ("2A", "2"), ("21", "4")]                       # le cèpe, le mieux placé aujourd'hui
    assert donnees_pages(page)["21"] == "cote-d-or/"                  # pages.js : les liens du classement
    donnees = json.loads(re.search(r'<script type="application/json" id="niveaux-deps">(.+?)</script>', page).group(1))
    assert donnees["defaut"] == "cepe" and donnees["ordre"] == ["19", "2A", "21"]
    assert donnees["especes"]["cepe"]["niveaux"][:2] == ["324", "424"]
    assert donnees["especes"]["girolle"]["niveaux"][0] == "031"
    assert '<strong>Conditions favorables</strong> (1) : <a href="cote-d-or/">Côte-d&#x27;Or</a>' in page


def donnees_pages(page: str) -> dict:
    import json
    return json.loads(re.search(r'<script type="application/json" id="niveaux-deps">(.+?)</script>', page).group(1))["pages"]


def test_adresses_lisibles_et_renvois(tmp_path):
    """Les pages vivent à une adresse lisible (departements/vendee/) ; l'ancienne (departements/85.html)
    renvoie aussitôt à la nouvelle, sans être indexée, et dit aux moteurs où est la page."""
    assert pages.slug("Côte-d'Or") == "cote-d-or" and pages.slug("Territoire de Belfort") == "territoire-de-belfort"
    assert pages.chemin_departement("85", "Vendée") == "departements/vendee/"
    assert pages.chemin_espece("pied_de_mouton") == "especes/pied-de-mouton/"
    deps = [{"code": "85", "nom": "Vendée"}, {"code": "2A", "nom": "Corse-du-Sud"}]
    r = {d["code"]: resumes([4] * 8, [1] * 8, [0] * 8) for d in deps}
    chemins = P.ecrire(tmp_path, deps, ESPECES, r, JOURS, "2026-11-01T05:20+00:00")
    assert chemins == ["departements/", "departements/vendee/", "departements/corse-du-sud/"]
    assert (tmp_path / "departements" / "vendee" / "index.html").exists()
    ancien = (tmp_path / "departements" / "85.html").read_text(encoding="utf-8")
    assert '<meta http-equiv="refresh" content="0; url=vendee/">' in ancien
    assert f'<link rel="canonical" href="{pages.ADRESSE}departements/vendee/">' in ancien
    assert '<meta name="robots" content="noindex, follow">' in ancien


def test_sosies_des_especes_detaillees():
    """Les sosies viennent des fiches, pour les seules espèces détaillées, dans la page et la FAQ."""
    r = resumes([4] * 8, [3] * 8, [0] * 8)
    page = P.page_departement({"code": "85", "nom": "Vendée"}, ESPECES, r, JOURS, "2026-11-01T05:20+00:00")
    assert "<h2>Attention aux sosies</h2>" in page and "Bolet amer (Tylopilus felleus)" in page
    assert "pharmacien ou une société mycologique" in page
    q = dict(P.questions({"code": "85", "nom": "Vendée"}, ESPECES, r, JOURS, "2026-11-01T05:20+00:00"))
    rep = q["Quels sont les sosies toxiques des champignons à chercher en Vendée ?"]
    assert "Bolet amer" in rep and "pharmacien" in rep
    # Aucune espèce détaillée : ni section ni question.
    r = resumes([0] * 8, [1] * 8, [0] * 8)
    page = P.page_departement({"code": "85", "nom": "Vendée"}, ESPECES, r, JOURS, "2026-11-01T05:20+00:00")
    assert "Attention aux sosies" not in page and "sosies toxiques" not in page


def test_week_end_marque():
    """Le samedi et le dimanche, jours de sortie, sont marqués dans la semaine (audit du 2026-12-20)."""
    r = resumes([4] * 8, [1] * 8, [0] * 8)
    page = P.page_departement({"code": "85", "nom": "Vendée"}, ESPECES, r, JOURS, "2026-11-01T05:20+00:00")
    # Le 1er novembre 2026 est un dimanche : aujourd'hui et week-end ; puis samedi 7 et dimanche 8.
    assert '<th scope="col" class="actuel we">dim.<br>1</th>' in page
    assert '<th scope="col" class="we">sam.<br>7</th>' in page and '<th scope="col">lun.<br>2</th>' in page


def test_prochaines_saisons():
    """Hors saison, la page dit quand revient chaque espèce, d'après la règle des saisons à la
    latitude du département ; une espèce de montagne trop haute pour ses forêts n'est pas promise."""
    decembre = [date(2026, 12, 20) + timedelta(days=k) for k in range(8)]
    especes = ESPECES + [{"code": "hygrophore_mars", "nom": "Hygrophore de mars", "de": "de l'hygrophore de mars",
                          "latin": "Hygrophorus marzuolus"}]
    r = resumes([0] * 8, [0] * 8, [0] * 8)
    r["hygrophore_mars"] = [dict(jour(0), tranches=[{"de": 0, "a": 200}]) for _ in range(8)]
    dep = {"code": "85", "nom": "Vendée", "centre": [46.6, -1.3]}
    prochaines = P.prochaines_saisons(dep, especes, r, decembre)
    assert [x["code"] for x, _ in prochaines] == ["morille", "cepe", "girolle"]
    # Au nord, le plancher descend jusqu'à la plaine : elle ne s'annonce que là où il y a une montagne.
    for lat, haut, promise in ((48.75, 200, False), (50.3, 400, False), (46.0, 600, False), (46.0, 1200, True)):
        r["hygrophore_mars"] = [dict(jour(0), tranches=[{"de": 0, "a": haut}]) for _ in range(8)]
        codes = [x["code"] for x, _ in P.prochaines_saisons({"code": "00", "centre": [lat, 2.0]}, especes, r, decembre)]
        assert ("hygrophore_mars" in codes) is promise, (lat, haut)
    r["hygrophore_mars"] = [dict(jour(0), tranches=[{"de": 0, "a": 200}]) for _ in range(8)]
    assert all(d > decembre[0] for _, d in prochaines)
    assert P.phrase_prochaines(prochaines).startswith("Prochaine pleine saison ici : la morille ")
    page = P.page_departement(dep, especes, r, decembre, "2026-12-20T05:20+00:00")
    assert "Prochaine pleine saison ici : la morille" in re.search(r'<header class="dep-tete">.*?</header>', page, re.S).group(0)
    assert 'href="../../carte/#departement=85&amp;espece=morille&amp;jour=typique-4">La saison typique de la morille sur la carte</a>' in page
    # En saison, la phrase descend en bas de page, avec les espèces hors saison.
    page = P.page_departement(dep, ESPECES, resumes([4] * 8, [1] * 8, [0] * 8), JOURS, "2026-11-01T05:20+00:00")
    assert '<p class="muet">Prochaine pleine saison ici : la morille ' in page


def test_bloc_sortie():
    """« Vous êtes allé aux champignons ? » : caché sans JavaScript, le département en attribut."""
    page = P.page_departement({"code": "2A", "nom": "Corse-du-Sud"}, ESPECES, resumes([4] * 8, [1] * 8, [0] * 8),
                              JOURS, "2026-11-01T05:20+00:00")
    assert '<div class="sortie" data-sortie="2A" hidden>' in page
    assert 'data-reponse="panier"' in page and 'data-reponse="bredouille"' in page


def test_formulaire_lettre(monkeypatch):
    """La lettre de la pousse : aucun formulaire sans service d'envoi ; avec, un formulaire qui poste
    l'e-mail et le département au service, sans script tiers."""
    from champi import config
    r = resumes([0] * 8, [0] * 8, [0] * 8)
    dep = {"code": "85", "nom": "Vendée", "centre": [46.6, -1.3]}
    monkeypatch.setattr(config, "LETTRE", "")
    assert "<form" not in P.page_departement(dep, ESPECES, r, JOURS, "2026-11-01T05:20+00:00")
    monkeypatch.setattr(config, "LETTRE", "https://exemple.sibforms.com/serve/ABC")
    page = P.page_departement(dep, ESPECES, r, JOURS, "2026-11-01T05:20+00:00")
    assert '<form class="lettre" method="post" action="https://exemple.sibforms.com/serve/ABC">' in page
    assert "<h2>Prévenez-moi quand ça repousse en Vendée</h2>" in page
    assert '<input type="email" name="EMAIL" required' in page
    assert '<input type="hidden" name="DEPARTEMENT" value="85">' in page
    en_saison = P.page_departement(dep, ESPECES, resumes([4] * 8, [1] * 8, [0] * 8), JOURS, "2026-11-01T05:20+00:00")
    assert "<h2>Le week-end en Vendée, chaque jeudi</h2>" in en_saison
    # Ailleurs (fiches), une liste des départements, par numéro.
    f = "\n".join(pages.formulaire_lettre("T", "P", departements=[{"code": "85", "nom": "Vendée"},
                                                                    {"code": "2A", "nom": "Corse-du-Sud"}],
                                          espece="cepe"))
    assert f.index('value="2A"') < f.index('value="85"')
    assert '<input type="hidden" name="ESPECE" value="cepe">' in f


def test_formulaire_alertes(monkeypatch):
    """Le choix d'une alerte ne paraît qu'une fois le service d'envoi prêt à le garder (`config.ALERTES`)."""
    from champi import config
    monkeypatch.setattr(config, "LETTRE", "https://exemple.sibforms.com/serve/ABC")
    monkeypatch.setattr(config, "ALERTES", False)
    assert "ALERTE" not in "\n".join(pages.formulaire_lettre("T", "P", departement="85"))
    monkeypatch.setattr(config, "ALERTES", True)
    f = "\n".join(pages.formulaire_lettre("T", "P", departement="85", espece="cepe"))
    assert '<select name="ALERTE" data-lettre-alerte>' in f
    assert f"<summary>{pages.e(config.GRATUIT)}</summary>" in f
    assert 'value="cepe" checked' in f and '<fieldset class="lettre-especes" hidden>' in f
