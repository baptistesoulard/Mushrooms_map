"""Fiches espèces (`site/especes/`), réécrites chaque matin par l'export : où l'espèce pousse et
des astuces pour la trouver, quand chercher, à quoi elle ressemble (jamais assez pour l'identifier :
la page le dit d'abord), ce que la vérification dit de la carte pour elle, puis sa saveur et une
recette, après l'avertissement (2026-11-08). Où les conditions sont bonnes aujourd'hui : la carte,
l'accueil et « en ce moment » le disent, la fiche y renvoie.

Règles, saisons et seuils viennent des règles (`especes.en_json`) et de la validation, les
portraits de `portraits.py` : aucune valeur en dur ici, pour qu'un seuil changé dans `especes.py`
ne laisse jamais une fiche en retard.
"""
from __future__ import annotations

from dataclasses import asdict
from datetime import date
from pathlib import Path

from .complements import COMPLEMENTS, Complement
from .pages import (LEGENDE_MOIS, NOM, PARTAGER, a_cote, article, bandeau, calendrier_mois, chemin_espece,
                    chemin_mois, credit_photo, date_courte, e, fil_ariane, formulaire_lettre, icone,
                    image_partage, lien_carte, meilleur_niveau, mois_saison, national, ordre_annee,
                    nom_espece, page_web, pct, pied, renvoi, tete)
from .photos import charger as charger_photos
from .portraits import PORTRAITS, SAVEURS
from .pages_accueil import etiquette
from .prairies import NOMS_MILIEUX
from .redaction import MOIS, NBSP, fiabilite, nombre

DOSSIER = "especes"
# Saisons et altitudes sont écrites à la latitude de référence (46° N, à peu près le milieu de la
# France) et décalées ailleurs par la loi de Hopkins : la page le dit en quelques mots, la méthode
# donne les chiffres.
CENTRE = "au centre de la France"
SUD = "au sud, plus tôt au printemps et plus tard à l'automne"
# Avant toute recette, pour toutes les espèces (conseils de l'Anses et des centres antipoison) ; le
# geste propre à l'espèce s'y ajoute (`Portrait.cuisine`).
AVANT_DE_CUISINER = (
    "Seulement une récolte identifiée avec certitude, contrôlée par un pharmacien ou une société "
    "mycologique.",
    "Des exemplaires jeunes, fermes et sains : jamais ceux qui sont abîmés, véreux ou détrempés.",
    "Toujours bien cuits, jamais crus : 20 à 30 minutes à la poêle, ou 15 à l'eau bouillante, eau jetée "
    "(recommandation de l'Anses). En quantité raisonnable ; jamais pour les jeunes enfants.",
    "Une photo de la récolte avant de la cuire : elle aide le centre antipoison en cas de malaise.",
)


def fr(x: float) -> str:
    """6.5 → « 6,5 », 4.0 → « 4 »."""
    return nombre(x, 0 if float(x).is_integer() else 1)


def pronom(x: dict) -> str:
    feminin = x.get("feminin")
    return "elle" if (x["de"].startswith("de la") if feminin is None else feminin) else "il"


def essences_entre(x: dict, noms: dict, mini: float, maxi: float, cle: str = "essences") -> str:
    """Les essences (ou les milieux des prés) dont l'affinité est dans [mini, maxi[, les plus
    favorables d'abord."""
    retenues = sorted(((v, int(k)) for k, v in x[cle].items() if int(k) > 0 and mini <= v < maxi),
                      key=lambda t: (-t[0], t[1]))
    return ", ".join(noms[k].lower() for _, k in retenues)


def sol(x: dict, roches: dict) -> str:
    if x["sol_ph"]:
        return f"Sol acide, pH de {fr(x['ph'][1])} à {fr(x['ph'][2])} au mieux."
    groupes: dict[str, list[str]] = {"favorable": [], "possible": [], "plus rare": []}
    for k in sorted(x["roches"], key=int):
        if int(k) > 0:
            a = x["roches"][k]
            groupes["favorable" if a >= 0.9 else "possible" if a >= 0.5 else "plus rare"].append(roches[int(k)].lower())
    return "Roche " + " ; ".join(f"{mot} : {', '.join(qui)}" for mot, qui in groupes.items() if qui) + "."


def ce_que_la_carte_en_sait(x: dict, v: dict | None) -> list[str]:
    if not v:
        return ["  <p>Pas encore vérifiée face aux observations.</p>"]
    h, m = v["habitat"], v["meteo"]
    lignes = []
    if x.get("milieu") == "pre":
        lignes.append("  <p><strong>Le bon endroit.</strong> Pas vérifié : la carte ne note pas les prés un "
                      "par un, seulement les départements et les communes.</p>")
    elif "auc" in h:
        bas, haut = h["ic_ecart"]
        verdict = ("Ses forêts font mieux que la seule présence de forêt." if bas > 0 else
                   "Ses forêts font moins bien que la seule présence de forêt." if haut < 0 else
                   "Ses forêts ne font pas nettement mieux que la seule présence de forêt.")
        lignes.append(f"  <p><strong>Le bon endroit.</strong> Sur {nombre(h['n'])} lieux d'observation précis, "
                      f"la carte note plus haut le lieu de l'espèce que celui d'un autre champignon dans "
                      f"{pct(h['auc'])} des paires (la seule présence de forêt : {pct(h['auc_foret'])} ; le "
                      f"hasard : 50{NBSP}%). {verdict}</p>")
    else:
        lignes.append("  <p><strong>Le bon endroit.</strong> Trop peu de lieux d'observation précis pour "
                      "conclure.</p>")
    chiffres = (f" Sur {nombre(m['n'])} observations datées, {pct(m['auc_saison'])} des paires de jours "
                f"bien triées (le seul calendrier : {pct(m['auc_calendrier'])}).") if "auc_saison" in m else ""
    lignes.append(f"  <p><strong>Le bon moment.</strong> {e(fiabilite(m)['texte'])}{chiffres}</p>")
    return lignes


def note_saveur(p) -> str:
    """La saveur en étoiles (lues « 4 sur 5 ») et en mots ; vide sans note (l'oronge)."""
    if not p or not p.saveur:
        return ""
    return (f'<span class="etoiles" role="img" aria-label="{p.saveur} sur 5">'
            f'{"★" * p.saveur}{"☆" * (5 - p.saveur)}</span> {SAVEURS[p.saveur]}')


def en_cuisine(x: dict, p) -> list[str]:
    """La fin de la fiche : la saveur, l'avertissement, puis la recette ; pour l'oronge, pourquoi
    il n'y en a pas."""
    if not p.recette:
        return a_cote("En cuisine", [f"  <p><strong>{e(p.cuisine)}</strong></p>"], ident="cuisine")
    lignes = [f'  <p class="saveur"><strong>Saveur</strong> {note_saveur(p)} : {e(p.saveur_texte)}.</p>',
              "  <h3>Avant de cuisiner</h3>", '  <ul class="avant-cuisine">']
    lignes += [f"    <li>{e(t)}</li>" for t in AVANT_DE_CUISINER]
    lignes += [f"    <li><strong>{e(x['nom'])}.</strong> {e(p.cuisine)}</li>",
               "  </ul>",
               '  <p>Un malaise après un repas de champignons : le 15, ou un <a href="../../avant-de-partir.html">'
               "centre antipoison</a>.</p>"]
    r = p.recette
    return a_cote("En cuisine", lignes, ident="cuisine") + a_cote(r.titre, [
        '  <div class="recette"><div>', "  <h3>Ingrédients</h3>", "  <ul>"]
        + [f"    <li>{e(i)}</li>" for i in r.ingredients]
        + ["  </ul></div><div>", "  <h3>Préparation</h3>", "  <ol>"] + [f"    <li>{e(t)}</li>" for t in r.etapes]
        + ["  </ol></div></div>"], note=f"Pour {e(r.pour)} · végétarienne")


def phrase_saison(x: dict, jour: date, il: str) -> str:
    """Où en est la saison de l'espèce, en tête de sa fiche : « Hors saison. Il revient mi-mai, et pousse en plein du
    1er juillet au 20 octobre. » (au centre de la France)."""
    s0, s1, s2, s3 = x["saison"]
    auj = f"{jour:%m-%d}"
    plein = f"du {date_courte(s1)} au {date_courte(s2)}"
    def entre(a: str, b: str) -> bool:      # la saison du pleurote finit l'année suivante
        return a <= auj <= b if a <= b else auj >= a or auj <= b

    if entre(s1, s2):
        return f"En pleine saison, jusqu'au {date_courte(s2)}."
    if entre(s0, s1) and auj != s1:
        return f"Début de saison : {il} pousse en plein {plein}."
    if entre(s2, s3) and auj != s2:
        return f"Fin de saison : {il} peut encore sortir jusqu'au {date_courte(s3)}."
    return f"Hors saison. {il.capitalize()} revient vers le {date_courte(s0)}, et pousse en plein {plein}."


def figure_photo(x: dict, photo: dict | None, racine: str = "../", classe: str = "photo",
                 paresseuse: bool = True, credit: bool = True, note: str = "") -> str:
    """La photo de l'espèce et son crédit ; son dessin quand elle n'en a pas. Les photos du haut de
    page se chargent tout de suite, les autres à l'approche. Sans crédit (`credit=False`) dans une
    fiche qui est elle-même un lien : un lien dans un lien casse la page (le navigateur coupe la
    fiche en morceaux) ; les crédits sont alors en bas de page."""
    if not photo:
        return f'<figure class="{classe} dessin">{icone(racine, x["code"], 120)}</figure>'
    return (f'<figure class="{classe}"><img src="{racine}img/especes/{x["code"]}.jpg" alt="{e(x["nom"])}" '
            f'width="{photo["largeur"]}" height="{photo["hauteur"]}"{' loading="lazy"' if paresseuse else ""}>'
            + (f"<figcaption>{credit_photo(photo)}.{note}</figcaption>" if credit else "") + "</figure>")


def page_espece(x: dict, legendes: dict, jours: list[date], validation: dict | None, genere_le: str,
                photo: dict | None = None, departements: list[dict] | None = None) -> str:
    """`x` : règles de l'espèce (`especes.en_json`) ; `validation` : son bloc France. Son portrait
    (où, astuces, cuisine) vient de `portraits.PORTRAITS`."""
    code, nom = x["code"], x["nom"]
    R = "../../"                                   # la page est dans especes/<nom>/
    il = pronom(x)
    pre = x.get("milieu") == "pre"
    p = PORTRAITS.get(code)
    s0, s1, s2, s3 = x["saison"]
    jmin, jmax = x["pluie_jours"]
    p0, p1 = x["pluie_mm"]
    t0, t1, t2, t3 = x["sol"]
    a1, a2 = x["altitude"]
    haut = tete(f"{nom} : où et quand le chercher en France",
                f"{nom} : où {il} pousse, comment {'la' if il == 'elle' else 'le'} trouver, sa saison et sa météo, "
                f"à quoi {il} ressemble et ses sosies"
                + (", sa saveur et une recette." if p and p.recette else "."),
                R, chemin_espece(code), image=image_partage("france", genere_le),
                ld=[page_web(f"{nom} : où et quand le chercher en France", chemin_espece(code), genere_le),
                    fil_ariane([("./", NOM), (f"{DOSSIER}/", "Les espèces"), (chemin_espece(code), nom)])])
    carte = lien_carte(R, espece="" if pre else code)
    # La tête : le nom en grand, où en est la saison, l'année en douze cases, la photo en regard.
    semaine = f'<a class="bouton{" principal" if pre else ""}" href="{R}en-ce-moment.html#{code}">La semaine en France</a>'
    voir = "" if pre else f'<a class="bouton principal" href="{carte}">Voir la carte {e(x["de"])}</a>'
    lignes = ['  <header class="fiche-tete">', '  <div class="fiche-nom">',
              f'  <p class="fil"><a href="../">Les espèces</a> › {e(nom)}</p>',
              f'  <h1>{e(nom)}</h1>', f'  <p class="latin">{e(x["latin"])}</p>',
              f'  <p class="reponse">{e(phrase_saison(x, jours[0], il))}</p>',
              f"  {calendrier_mois(x['saison'], jours[0].month)}", LEGENDE_MOIS]
    if note_saveur(p):
        lignes.append(f'  <p class="saveur"><strong>Saveur</strong> <a href="#cuisine">{note_saveur(p)}</a></p>')
    lignes += [f'  <p class="actions">{voir}{semaine}{PARTAGER}</p>', "  </div>",
               f"  {figure_photo(x, photo, racine=R, paresseuse=False, note=' Elle aide à chercher, jamais à identifier.')}",
               "  </header>"]

    ou = [f"  <p>{e(p.ou_pousse if p else x['habitat_texte'])}</p>", "  <ul>"]
    if pre:
        favorables = essences_entre(x, NOMS_MILIEUX, 0.8, 2, "prairies")
        possibles = essences_entre(x, NOMS_MILIEUX, 0.4, 0.8, "prairies")
        quoi = "Milieux"
    else:
        favorables = essences_entre(x, legendes["essences"], 0.8, 2)
        possibles = essences_entre(x, legendes["essences"], 0.4, 0.8)
        quoi = "Forêts"
    if favorables:
        ou.append(f"    <li>{quoi} favorables : {e(favorables)}.</li>")
    if possibles:
        ou.append(f"    <li>{quoi} possibles : {e(possibles)}.</li>")
    b0, b1 = x["plancher"]
    if b1 > 0:      # une espèce de montagne
        altitude = (f"    <li>Altitude : favorable de {nombre(b1)} à {nombre(a1)}{NBSP}m, plus du tout sous "
                    f"{nombre(b0)}{NBSP}m ni au-dessus de {nombre(a2)}{NBSP}m ({CENTRE}, plus haut au sud).</li>")
    else:
        altitude = (f"    <li>Altitude : favorable jusqu'à {nombre(a1)}{NBSP}m, plus du tout au-dessus de "
                    f"{nombre(a2)}{NBSP}m ({CENTRE}, plus haut au sud).</li>")
    if pre:
        ou += [altitude, "    <li>Pas de carte des prés un par un, presque tous privés : les conditions "
               "se lisent par département et par commune.</li>", "  </ul>"]
    else:
        ou += [f"    <li>{e(sol(x, legendes['roches']))}</li>", altitude, "  </ul>"]
    if x.get("repere"):
        ou.append(f"  <p><strong>Repère de terrain.</strong> {e(x['repere'])}</p>")
    lignes += a_cote(f"Où {il} pousse", ou, ident="ou")
    if p and p.astuces:
        lignes += a_cote(f"Astuces pour {'la' if il == 'elle' else 'le'} trouver",
                         ['  <ul class="astuces">'] + [f"    <li>{e(t)}</li>" for t in p.astuces] + ["  </ul>"],
                         ident="astuces")
    lignes += a_cote(f"Ce qui {'la' if il == 'elle' else 'le'} fait sortir", [
        f"  <p>{e(x['meteo_texte'])}</p>",
        '  <dl class="reperes">',
        f"    <div><dt>Saison</dt><dd>Pleine du {date_courte(s1)} au {date_courte(s2)}, possible du {date_courte(s0)} "
        f"au {date_courte(s3)} ({CENTRE} ; {SUD}).</dd></div>",
        f"    <div><dt>Pluie</dt><dd>Du {jmax}e au {jmin}e jour avant : rien sous {fr(p0)}{NBSP}mm, pleine pousse "
        f"dès {fr(p1)}{NBSP}mm.</dd></div>",
        f"    <div><dt>Sol</dt><dd>Au mieux entre {fr(t1)} et {fr(t2)}{NBSP}°C en moyenne sur les 7 jours "
        f"précédents ; rien sous {fr(t0)}{NBSP}°C ni au-dessus de {fr(t3)}{NBSP}°C.</dd></div>",
        f"    <div><dt>Gel</dt><dd>Chaque jour de gel de la semaine multiplie l'indice par {fr(x['gel'])}.</dd></div>",
        "  </dl>"], ident="quand")
    # À quoi elle ressemble et ses sosies : le seul fond coloré de la page, c'est ce qu'il ne faut pas manquer.
    portrait = [f"  <p>{e(x['description'])}</p>"]
    if x.get("confusions"):
        portrait.append(f"  <p><strong>Sosies.</strong> {e(x['confusions'])}</p>")
    if x.get("avertissement"):
        portrait.append(f"  <p><strong>{e(x['avertissement'])}</strong></p>")
    lignes += a_cote(f"À quoi {il} ressemble, et ses sosies" if x.get("confusions") else f"À quoi {il} ressemble",
                     portrait, note="<strong>Ces lignes aident à chercher, jamais à identifier.</strong>",
                     ident="ressemblance", classe="prudence")
    # La lettre de la pousse (audit du 2026-12-20) : être prévenu quand l'espèce revient, ou pousse.
    hors = mois_saison(x["saison"])[jours[0].month - 1] not in ("plein", "possible")
    sujet = article(x["de"])
    lignes += formulaire_lettre(
        f"Prévenez-moi quand {sujet} revient" if hors else f"Prévenez-moi quand {il} pousse près de chez moi",
        f"Un e-mail quand {sujet} {'revient' if hors else 'pousse'} dans votre département, puis chaque jeudi en "
        "saison : le week-end espèce par espèce et les forêts publiques les mieux placées.",
        departements=departements, espece=x["code"], racine=R)
    proches = [c for c in COMPLEMENTS if c.parent == code]
    if proches:
        lignes += a_cote(f"Les autres {nom.lower()}s", [
            f"  <p>La carte les compte avec {e(article(x['de']))}.</p>"] + [
            f"  <p>{nom_espece(asdict(c), R, c.latin)}</p>" for c in proches], ident="proches")
    su = ce_que_la_carte_en_sait(x, validation)
    if x.get("par_departement"):
        su.append(f'  <p><strong>Sur la carte.</strong> {e(x["par_departement"])} La carte dit, département '
                  "par département, si c'est la période.</p>")
    su += [f'  <p class="muet">Limite : {e(lim)}</p>' for lim in x.get("limites") or []]
    su.append(f'  <p><a href="{R}validation.html">Le détail de la vérification</a> · '
              f'<a href="{R}methode.html">Toutes les règles du calcul</a></p>')
    lignes += a_cote("Ce que la carte en sait", su, ident="verification")
    if p:
        lignes += en_cuisine(x, p)
    return haut + "\n".join(lignes) + "\n" + pied(R)


def page_complement(c: Complement, jours: list[date], genere_le: str, photo: dict | None = None,
                    departements: list[dict] | None = None, parent: dict | None = None) -> str:
    """La fiche d'un champignon que la carte ne calcule pas (`complements.py`) : ni verdict ni
    vérification. Un cèpe renvoie à la carte et à la lettre du « Cèpe » (`parent`)."""
    x, p, R = asdict(c), c.portrait, "../../"
    titre = f"{c.nom} : où et quand le chercher en France"
    if len(titre) > 60:
        titre = f"{c.nom} : où et quand le chercher"
    haut = tete(titre, f"{c.nom} : où il pousse, comment le trouver, sa saison, à quoi il ressemble et ses "
                "sosies, sa saveur et une recette.", R, chemin_espece(c.code),
                image=image_partage("france", genere_le),
                ld=[page_web(titre, chemin_espece(c.code), genere_le),
                    fil_ariane([("./", NOM), (f"{DOSSIER}/", "Les espèces"), (chemin_espece(c.code), c.nom)])])
    voir = (f'<a class="bouton principal" href="{lien_carte(R, espece=parent["code"])}">Voir la carte '
            f'{e(parent["de"])}</a>' if parent else "")
    lignes = ['  <header class="fiche-tete">', '  <div class="fiche-nom">',
              f'  <p class="fil"><a href="../">Les espèces</a> › {e(c.nom)}</p>',
              f'  <h1>{e(c.nom)}</h1>', f'  <p class="latin">{e(c.latin)}</p>',
              f'  <p class="reponse">{e(phrase_saison(x, jours[0], "il"))}</p>',
              f"  {calendrier_mois(list(c.saison), jours[0].month)}", LEGENDE_MOIS,
              f'  <p class="saveur"><strong>Saveur</strong> <a href="#cuisine">{note_saveur(p)}</a></p>',
              f'  <p class="actions">{voir}{PARTAGER}</p>', "  </div>",
              f"  {figure_photo(x, photo, racine=R, paresseuse=False, note=' Elle aide à chercher, jamais à identifier.')}",
              "  </header>"]
    lignes += a_cote("Sur la carte", [
        f"  <p>La carte ne le distingue pas : il est compté avec {e(article(parent['de']))}, dont elle suit les "
        "règles.</p>" if parent else
        "  <p>Il n'est pas sur la carte : essayé sur les observations passées, l'indice ne datait pas sa "
        "pousse nettement mieux que le seul calendrier.</p>"], ident="sur-la-carte")
    lignes += a_cote("Où il pousse", [f"  <p>{e(p.ou_pousse)}</p>"], ident="ou")
    lignes += a_cote("Astuces pour le trouver", ['  <ul class="astuces">']
                     + [f"    <li>{e(t)}</li>" for t in p.astuces] + ["  </ul>"], ident="astuces")
    lignes += a_cote("Ce qui le fait sortir", [f"  <p>{e(c.quand)}</p>"], ident="quand")
    portrait = [f"  <p>{e(c.description)}</p>", f"  <p><strong>Sosies.</strong> {e(c.confusions)}</p>"]
    if c.avertissement:
        portrait.append(f"  <p><strong>{e(c.avertissement)}</strong></p>")
    lignes += a_cote("À quoi il ressemble, et ses sosies", portrait,
                     note="<strong>Ces lignes aident à chercher, jamais à identifier.</strong>",
                     ident="ressemblance", classe="prudence")
    if parent:
        sujet = article(parent["de"])
        lignes += formulaire_lettre(
            f"Prévenez-moi quand {sujet} pousse près de chez moi",
            f"Un e-mail quand {sujet} pousse dans votre département, puis chaque jeudi en saison : le week-end "
            "espèce par espèce et les forêts publiques les mieux placées.",
            departements=departements, espece=parent["code"], racine=R)
    lignes += en_cuisine(x, p)
    return haut + "\n".join(lignes) + "\n" + pied(R)


def page_index(especes: list[dict], nat: dict, jours: list[date], genere_le: str) -> str:
    """Toutes les espèces d'un coup d'œil, dans l'ordre de leur saison : le dessin, le nom, la saveur, le verdict
    du jour quand elle est de saison, et l'année en douze cases. Chaque ligne mène à la fiche."""
    haut = tete("Les champignons de la carte : saisons, milieux, où les chercher",
                f"Les {len(especes)} champignons de la carte : leurs milieux, leur saison mois par mois, "
                "leurs sosies, et où les conditions sont bonnes aujourd'hui en France.",
                "../", f"{DOSSIER}/", image=image_partage("france", genere_le),
                ld=[fil_ariane([("./", NOM), (f"{DOSSIER}/", "Les espèces")])])
    ordre, mois = ordre_annee(especes), jours[0].month
    pres = [x for x in especes if x.get("milieu") == "pre"]
    lignes = bandeau("Les champignons, dans l'ordre de leur saison", [
        f'  <p class="reponse">{len(especes)} espèces, {e(article(ordre[0]["de"]))} en tête et '
        f'{e(article(ordre[-1]["de"]))} pour finir l\'année. {len(especes) - len(pres)} poussent en forêt, '
        f"{len(pres)} dans les prés.</p>"])
    # Les filtres : cachés sans JavaScript (toutes les lignes restent visibles).
    lignes += ['  <div class="onglets-page" role="group" aria-label="Filtrer" data-filtres hidden>'
               '<button type="button" data-filtre="tout" aria-pressed="true">Toutes</button>'
               '<button type="button" data-filtre="saison" aria-pressed="false">En saison aujourd\'hui</button>'
               '<button type="button" data-filtre="foret" aria-pressed="false">En forêt</button>'
               '<button type="button" data-filtre="pre" aria-pressed="false">Dans les prés</button></div>',
               '  <ul class="saisons especes-liste">']
    for x in ordre:
        jour = nat[x["code"]][0]
        en_saison = meilleur_niveau(jour) not in (0, None)
        saveur = SAVEURS[p.saveur] if (p := PORTRAITS.get(x["code"])) and p.saveur else "sans note"
        milieu = "dans les prés" if x.get("milieu") == "pre" else "en forêt"
        lignes.append(
            f'    <li data-milieu="{x.get("milieu", "foret")}" data-saison="{"oui" if en_saison else "non"}">'
            f'<a class="nom-espece" href="{x["code"].replace("_", "-")}/">{icone("../", x["code"], 52)}'
            f'<span><strong>{e(x["nom"])}</strong><small class="latin">{e(x["latin"])}</small>'
            + (f"<small>Aujourd'hui : {e(etiquette(x, jour))}</small>" if en_saison else "") + "</span></a>"
            f'<span class="saveur">{saveur}<small>{milieu}</small></span>{calendrier_mois(x["saison"], mois)}</li>')
    lignes += ["  </ul>", LEGENDE_MOIS,
               f'  <p class="muet">« Excellent », « bon » : la réputation de l\'espèce en cuisine. Dates {CENTRE} ; {SUD}. '
               "Une saison dit quand chercher, pas si ça pousse.</p>"]
    lignes += a_cote("Aussi à chercher", [
        "  <p>Des champignons sans verdict du jour : la carte les compte avec une autre espèce, ou pas du "
        "tout.</p>", '  <ul class="saisons especes-liste">'] + [
        f'    <li>{nom_espece(asdict(c), "../", "", 52)}<span class="saveur">{SAVEURS[c.portrait.saveur]}'
        f'<small>{"avec le " + next(x for x in especes if x["code"] == c.parent)["nom"].lower() if c.parent else "hors carte"}'
        f"</small></span>{calendrier_mois(list(c.saison), mois)}</li>" for c in COMPLEMENTS] + ["  </ul>"])
    lignes += a_cote("Mois par mois", ["  <p>" + ", ".join(
        f'<a href="../{chemin_mois(m)}">{nom}</a>' for m, nom in enumerate(MOIS, start=1)) + ".</p>"])
    return haut + "\n".join(lignes) + "\n" + pied("../")


def ecrire(site: Path, departements: list[dict], regles: dict, legendes: dict, resumes: dict,
           jours: list[date], genere_le: str, validation: dict | None) -> list[str]:
    """Écrit les fiches et leur sommaire ; rend leurs chemins depuis la racine."""
    especes = regles["especes"]
    nat = national(especes, departements, resumes, len(jours))
    par_espece = (validation or {}).get("regions", {}).get("france", {}).get("especes", {})
    photos = charger_photos()
    dossier = site / DOSSIER
    dossier.mkdir(parents=True, exist_ok=True)
    for x in especes:
        chemin = chemin_espece(x["code"])
        (site / chemin).mkdir(parents=True, exist_ok=True)
        (site / chemin / "index.html").write_text(
            page_espece(x, legendes, jours, par_espece.get(x["code"]), genere_le, photos.get(x["code"]), departements),
            encoding="utf-8")
        # L'ancienne adresse (avant le 2026-11-07) renvoie à la nouvelle.
        (dossier / f"{x['code']}.html").write_text(
            renvoi(f"{x['code'].replace('_', '-')}/", chemin, x["nom"]), encoding="utf-8")
    for c in COMPLEMENTS:
        chemin = chemin_espece(c.code)
        (site / chemin).mkdir(parents=True, exist_ok=True)
        (site / chemin / "index.html").write_text(
            page_complement(c, jours, genere_le, photos.get(c.code), departements,
                            next((x for x in especes if x["code"] == c.parent), None)), encoding="utf-8")
    (dossier / "index.html").write_text(page_index(especes, nat, jours, genere_le), encoding="utf-8")
    return [f"{DOSSIER}/"] + [chemin_espece(x.code if isinstance(x, Complement) else x["code"])
                              for x in [*especes, *COMPLEMENTS]]
