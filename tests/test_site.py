"""Garde-fous du site statique : liens, scripts, promesses des mentions."""
import re
from pathlib import Path

import pytest

SITE = Path(__file__).resolve().parent.parent / "site"
# Écrits chaque matin par l'export (champi/pages*.py), hors git : vérifiés par tests/test_pages_accueil.py.
GENERES = {"departements", "especes", "calendrier", "en-ce-moment.html", "index.html"}
# Les pages versionnées : pas celles de l'export, qu'un export local laisse dans site/.
PAGES = sorted(p for p in [*SITE.glob("*.html"), *SITE.glob("carte/*.html")] if p.name not in GENERES)


def nom(p):
    return p.relative_to(SITE).as_posix()


def liens(page: Path) -> list[Path]:
    """Les liens et sources internes d'une page, résolus comme le navigateur (avec sa `<base>`)."""
    html = page.read_text(encoding="utf-8")
    base = re.search(r'<base href="([^"]+)">', html)
    # « / » (la page 404) : la racine du domaine, c'est-à-dire celle du site.
    dossier = (SITE / base.group(1).lstrip("/") if base.group(1).startswith("/") else page.parent / base.group(1)) \
        if base else page.parent
    html = re.sub(r"<base [^>]+>", "", html)
    return [(dossier / c).resolve() for c in re.findall(r'(?:href|src)="([^"#:?]+)["#?]', html)]


@pytest.mark.parametrize("page", PAGES, ids=nom)
def test_page_complete(page):
    html = page.read_text(encoding="utf-8")
    assert '<html lang="fr">' in html
    assert re.search(r"<title>[^<]{5,}</title>", html)
    assert re.search(r'<meta name="description" content="[^"]{60,}"', html)
    assert 'name="viewport"' in html
    assert len(re.findall(r"<main\b", html)) == html.count("</main>") == 1


@pytest.mark.parametrize("page", PAGES, ids=nom)
def test_aller_au_contenu(page):
    """Le premier lien saute la barre, vers une ancre de la page. Il part de `<base>` comme les autres : sur la
    carte, « #panneau » tout court mènerait à l'accueil. La page 404, servie à toute adresse, s'en passe."""
    html = page.read_text(encoding="utf-8")
    saut = re.search(r'<a class="evitement" href="([^"#]*)#([^"]+)">', html)
    if nom(page) == "404.html":
        assert not saut
        return
    base = '<base href="../">' in html
    assert saut and saut.group(1) == ("carte/" if base else "") and f'id="{saut.group(2)}"' in html


@pytest.mark.parametrize("page", PAGES, ids=nom)
def test_liens_internes_existent(page):
    for cible in liens(page):
        rel = cible.relative_to(SITE).as_posix() if cible.is_relative_to(SITE) else str(cible)
        if rel.split("/")[0] in GENERES or cible == SITE:
            continue
        assert cible.exists(), f"{nom(page)} → {rel} introuvable"


def test_la_carte_charge_tout_depuis_la_racine():
    """Sous /carte/, la carte garde ses fichiers à la racine : scripts, données, habitat, appli."""
    carte = SITE / "carte" / "index.html"
    assert '<base href="../">' in carte.read_text(encoding="utf-8")
    assert all(c.is_relative_to(SITE) and c.parent != SITE / "carte" for c in liens(carte))


@pytest.mark.parametrize("page", PAGES, ids=nom)
def test_aucun_script_tiers(page):
    """Leaflet est servi par le site ; seuls les fonds de carte viennent de l'IGN."""
    html = page.read_text(encoding="utf-8")
    assert not re.search(r'<script[^>]+src="https?://', html)
    assert not re.search(r'<link(?![^>]*rel="canonical")[^>]+href="https?://', html)   # l'adresse canonique n'est rien chargé


def test_stockage_navigateur_declare():
    """Toute clé localStorage du site est déclarée dans les mentions."""
    js = "\n".join(p.read_text(encoding="utf-8") for p in SITE.glob("*.js"))
    cles = set(re.findall(r'"(champi-[a-z-]+)"', js))
    mentions = (SITE / "a-propos.html").read_text(encoding="utf-8")
    assert cles, "la clé de l'espèce mémorisée a disparu ?"
    for c in cles:
        assert c in mentions


def test_gestes_comptes_declares():
    """Chaque geste envoyé au compteur (`evenement`) est dit dans les mentions, en français."""
    dits = {"espece-": "l'espèce choisie", "saison-typique": "un mois de la saison typique",
            "carte-fine-par-lien": "par un lien", "carte-fine-par-mot-de-passe": "par le mot de passe",
            "lien-acces-envoye": "l'envoi de son lien d'accès", "lettre-inscription": "une inscription à la lettre",
            "sortie-": "« Panier » ou « Bredouille »"}
    js = "\n".join(p.read_text(encoding="utf-8") for p in SITE.glob("*.js"))
    mentions = " ".join((SITE / "a-propos.html").read_text(encoding="utf-8").split())
    for geste in set(re.findall(r"evenement\([\"`]([a-z-]+)", js)):
        assert dits[geste] in mentions, geste


def test_l_appli_hors_ligne_garde_tous_les_scripts():
    """Un module oublié dans la coquille de sw.js, et la carte ne s'ouvre plus sans réseau."""
    coquille = re.search(r"const COQUILLE = \[(.*?)\];", (SITE / "sw.js").read_text(encoding="utf-8"), re.S).group(1)
    for js in SITE.glob("*.js"):
        if js.name != "sw.js":
            assert f'"{js.name}"' in coquille, js.name


def test_carte_lit_les_fichiers_que_l_export_ecrit():
    js = (SITE / "carte.js").read_text(encoding="utf-8")
    export = (SITE.parent / "champi" / "export_france.py").read_text(encoding="utf-8")
    france = (SITE.parent / "champi" / "france.py").read_text(encoding="utf-8")
    for f in ("carte.json", "especes.json"):
        assert f in js and f in export
    assert "data/apercu/${cle}.png" in js and '"apercu" / f"{esp.code}_{k}.png"' in export
    assert "data/vue/${k}.png" in js and '"vue" / f"{k}.png"' in export
    assert "data/meteo/${nom}.bin" in js and '"meteo"' in export and 'f"{nom}.bin"' in export
    assert "data/resumes/${dep}.json" in js and """"resumes" / f"{dep['code']}.json\"""" in export
    assert "habitat/blocs/${nom}_${l}.png" in js and '"blocs" / f"{nom}_{lettre}.png"' in france
    for f in ("communes.json", "blocs.json"):
        assert f"habitat/{f}" in js and f in france


@pytest.mark.parametrize("page", PAGES, ids=nom)
def test_indexation_suit_indexer(page):
    """Les pages écrites à la main s'ouvrent aux moteurs avec les pages du matin (pages.INDEXER) :
    depuis que la carte publique est en zones de 250 m (CLAUDE.md)."""
    from champi import pages as P
    html = page.read_text(encoding="utf-8")
    if nom(page) == P.INTROUVABLE:                     # la page 404 : jamais indexée, ses liens suivis
        assert '<meta name="robots" content="noindex, follow">' in html and "canonical" not in html
        return
    robots = "index, follow" if P.INDEXER else "noindex, nofollow"
    assert f'<meta name="robots" content="{robots}">' in html
    if P.INDEXER:                                      # une seule adresse par page (la carte : sans paramètres)
        chemin = nom(page).removesuffix("index.html")
        assert f'<link rel="canonical" href="{P.ADRESSE}{chemin}">' in html


def test_plan_du_site(tmp_path):
    """Le plan du site : les pages du matin datées du jour, les pages écrites à la main sans date,
    jamais la 404 ; robots.txt écarte les couches d'habitat et les adresses de la carte en « ? »."""
    from datetime import date
    from champi import pages as P
    if not P.INDEXER:
        return
    P.ecrire_plan(tmp_path, ["", "departements/85.html"], date(2026, 11, 7))
    plan = (tmp_path / "sitemap.xml").read_text(encoding="utf-8")
    assert f"<url><loc>{P.ADRESSE}departements/85.html</loc><lastmod>2026-11-07</lastmod></url>" in plan
    assert f"<url><loc>{P.ADRESSE}carte/</loc></url>" in plan and f"{P.ADRESSE}methode.html" in plan
    assert "404" not in plan and plan.count("<url>") == 2 + len(P.STATIQUES) - 1
    robots = (tmp_path / "robots.txt").read_text(encoding="utf-8").splitlines()
    assert robots[:3] == ["User-agent: *", "Disallow: /habitat/", "Disallow: /carte/?"]


def test_liens_vers_la_carte():
    """Les choix d'un lien vers la carte sont derrière un « # », et la carte les lit, comme les anciens
    en « ? » (liens déjà partagés) ; `pages.js` fabrique les mêmes."""
    from champi import pages as P
    assert P.lien_carte() == "carte/" and P.lien_carte("../", espece="cepe") == "../carte/#espece=cepe"
    assert P.lien_carte("../../", "2A", "cepe", "2026-12-24") == \
        "../../carte/#departement=2A&amp;espece=cepe&amp;jour=2026-12-24"
    carte = (SITE / "carte.js").read_text(encoding="utf-8")
    assert "new URLSearchParams([lien.reste, location.search.slice(1)]" in carte and '"hashchange"' in carte
    assert not re.search(r"carte/\?\w", "".join(p.read_text(encoding="utf-8") for p in SITE.glob("*.js")))


def test_classes_de_couleur_alignees_sur_le_modele():
    """Une couleur CSS par classe visible (la première, « très faible », reste transparente)."""
    from champi.modele import CLASSES
    css = (SITE / "style.css").read_text(encoding="utf-8")
    assert len(set(re.findall(r"--classe-(\d):", css))) == len(CLASSES) - 1


def test_la_carte_n_invente_rien():
    """Sans lien, choix gardé ni position, aucun département : jusqu'au 2026-12-22 un nouveau visiteur
    lisait les verdicts de la Haute-Savoie sans qu'on le lui dise. Et des données qui n'arrivent pas se
    disent sur la carte, sans laisser les couleurs du choix d'avant."""
    js = (SITE / "carte.js").read_text(encoding="utf-8")
    assert "departement: depDemande ?? (deps[memoDep]?.centre ? memoDep : null)," in js and '"74"' not in js
    assert '<div id="du-departement" hidden>' in (SITE / "carte" / "index.html").read_text(encoding="utf-8")
    assert "if (!a) bandeau(true);" in js and 'document.body.classList.add("en-panne")' in js


def test_verdicts_aux_memes_couleurs_sur_la_carte():
    """Un carré de la vue France a la couleur de sa légende et des pages (jetons de style.css, comme
    partage.NIVEAUX_COULEURS) : hors saison et défavorable y étaient inversés (2026-12-22)."""
    js = (SITE / "carte.js").read_text(encoding="utf-8")
    assert 'niveaux: [hex("--niveau-0"), hex("--niveau-1"), ...classes.slice(2, 5)]' in js
    css = (SITE / "style.css").read_text(encoding="utf-8")
    for n, jeton in enumerate(["niveau-0", "niveau-1", "classe-2", "classe-3", "classe-4"]):
        assert re.search(rf"^\.[^{{}}]*, \.pastille\.n{n} \{{[^}}]*background: var\(--{jeton}\); }}", css, re.M), n


def test_un_element_cache_reste_cache():
    """`hidden` cède devant tout `display` d'une classe : une règle générale, avant les autres, le
    rétablit (la liste « Mois » de la carte s'affichait vide, 2026-12-22)."""
    css = (SITE / "style.css").read_text(encoding="utf-8")
    assert "\n[hidden] { display: none !important; }" in css


def test_barre_des_pages_ecrites_a_la_main_a_jour():
    """La barre du haut des pages écrites à la main est celle du socle : sinon,
    `python -m champi.pages barre` la réécrit."""
    from champi import pages
    for chemin in pages.STATIQUES:
        html = (SITE / chemin).read_text(encoding="utf-8")
        assert pages.barre("", chemin) in html, chemin
        if chemin not in pages.SANS_PIED:          # le pied commun aussi, et le bandeau d'en-tête
            assert pages.pied_site("") in html and '<header class="bandeau">' in html, chemin


def test_saison_mois_par_mois():
    from champi.pages import mois_saison
    assert mois_saison(["06-01", "07-15", "10-20", "11-30"]) == \
        ["", "", "", "", "", "possible", "plein", "plein", "plein", "plein", "possible", ""]


STATIQUES_LD = ["a-propos.html", "avant-de-partir.html", "methode.html", "validation.html", "carte/index.html"]


@pytest.mark.parametrize("chemin", STATIQUES_LD)
def test_pages_ecrites_a_la_main_ont_titre_court_et_donnees_structurees(chemin):
    """Titre qui dit ce qu'est la page, description que Google affiche en entier, et le fil d'Ariane
    et la WebPage en JSON-LD, comme les pages du matin (même adresse canonique, même titre)."""
    import json
    html = (SITE / chemin).read_text(encoding="utf-8")
    titre = re.search(r"<title>([^<]+)</title>", html).group(1)
    canonique = re.search(r'<link rel="canonical" href="([^"]+)"', html).group(1)
    assert len(titre) <= 65 and len(re.search(r'<meta name="description" content="([^"]+)"', html).group(1)) <= 160
    blocs = re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)
    assert len(blocs) == 1
    graphe = {o["@type"]: o for o in json.loads(blocs[0])["@graph"]}
    assert graphe["WebPage"]["url"] == canonique and graphe["WebPage"]["name"] == titre
    assert graphe["BreadcrumbList"]["itemListElement"][-1]["item"] == canonique
