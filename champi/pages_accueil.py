"""L'accueil (la racine du site) et « En ce moment », réécrits chaque matin par l'export.

L'accueil répond d'abord à la question du visiteur, où chercher cette semaine, puis dit comment
la carte calcule, ce que vaut sa vérification, ce qu'on peut y faire, les espèces et les
départements. La carte est sous /carte/ depuis le 2026-11-01 ; les anciens liens de la racine
(`?departement=…`, ancien lien de groupe `#depot=…`, appli installée avant cette date) y sont renvoyés
par un script en tête de page, avant tout affichage, comme un lien d'accès (`#fine=…`) mal recopié.

Ne lit aucune donnée : reçoit les résumés (`export_france`) et la validation, rend du HTML.
"""
from __future__ import annotations

import json
from datetime import date
from math import cos, radians
from pathlib import Path

from .carte_departements import cadre_une, charger as charger_contours
from .config import PAS_FIN
from .especes import LATITUDE_REF
from .modele import prochaines_saisons
from .pages import (COIN, aller_departement, JOURS_COURTS, LEGENDE, mot, classe_jour, NOM, PARTAGER, a_cote, article, calcule_pour,
                    cle_departement, dans, date_courte, date_longue, departements_de, e, enumerer, habituel, icone,
                    image_partage, instant_paris, meilleur_niveau, national, nom_espece, ordre_annee, ordre_saison,
                    page_web, pct, pied, rangs_saison, site_web, tete, fil_ariane, chemin_departement, chemin_espece,
                    bandeau, formulaire_lettre, lien_carte)
from .partage import LARGEUR_UNE
from .photos import charger as charger_photos
from .redaction import NBSP, NIVEAUX, nombre, vers_date

# Avant tout affichage : la carte reçoit ses anciens liens, et l'appli installée quand la carte
# était à la racine (iPhone : l'adresse de départ y est figée à l'installation).
RENVOI = """
<script>
  (function () {
    var l = location, appli = matchMedia("(display-mode: standalone)").matches || navigator.standalone === true;
    if (/[?&](departement|espece|jour)=/.test(l.search) || /(^#|&)(depot|jeton|fine)=/.test(l.hash)
        || (appli && document.referrer.indexOf(l.origin + "/") !== 0)) {
      var choix = [l.search.slice(1), l.hash.slice(1)].filter(Boolean).join("&");
      l.replace("carte/" + (choix && "#" + choix));
    }
  })();
</script>"""
APPLI = """
<link rel="manifest" href="manifest.webmanifest">
<link rel="apple-touch-icon" href="icone-180.png">
<meta name="theme-color" content="#2f5d3e">"""

# Sous le tableau de la semaine : ce que dit un chiffre, quand une case en porte un.
NOTE_CLIC = "Un clic ouvre la carte de ce jour."
NOTE_CHIFFRE = "Chiffre : départements aux bonnes conditions, au moins par endroits. "


# --- Phrases ----------------------------------------------------------------------------

def _lien_dep(code: str, noms: dict, racine: str) -> str:
    return f'<a href="{racine}{chemin_departement(code, noms.get(code, code))}">{e(noms.get(code, code))}</a>'


def etat_espece(niv: list[dict], jours: list[date], noms: dict, racine: str = "", periode: bool = False) -> str:
    """L'état d'une espèce en France aujourd'hui, puis ce que la semaine change, en HTML :
    « bonnes conditions dans 41 départements (surtout Landes, Gironde et Dordogne), et jusqu'à
    52 jeudi 5 novembre »."""
    auj = niv[0]

    def tete_de(codes):
        liste = enumerer([_lien_dep(c, noms, racine) for c in codes[:3]])
        return f"surtout {liste}" if len(codes) > 3 else liste

    if periode:
        if auj[3]:
            return f"c'est la période dans {departements_de(len(auj[3]))} ({tete_de(auj[3])})"
        return "pas en ce moment" if auj[1] else "hors saison partout"
    if auj[4]:
        t = f"bonnes conditions dans {departements_de(len(auj[4]))} ({tete_de(auj[4])})"
    elif auj[3]:
        t = f"bonnes conditions par endroits dans {departements_de(len(auj[3]))} ({tete_de(auj[3])})"
    elif auj[2]:
        t = f"pousse possible dans {departements_de(len(auj[2]))}, sans plus"
    elif auj[1]:
        t = "conditions défavorables partout aujourd'hui"
    else:
        return "hors saison partout"
    # La semaine : le premier jour de « bon » s'il n'y en a pas aujourd'hui, sinon le jour où les
    # départements en « bon » sont le plus nombreux, s'il en compte davantage.
    bons = [len(j[4]) for j in niv]
    if not bons[0]:
        k = next((k for k in range(1, len(niv)) if bons[k]), None)
        if k is not None:
            t += f" ; bonnes conditions dès {date_longue(jours[k])} dans {departements_de(bons[k])}"
    else:
        k = max(range(len(niv)), key=lambda k: (bons[k], -k))
        if bons[k] > bons[0]:
            t += f", et jusqu'à {bons[k]} {date_longue(jours[k])}"
    return t


def phase(resumes_jour: list[dict]) -> str | None:
    """« Début de saison » ou « fin de saison » quand la saison freine la plupart des
    départements où l'espèce pousse ; rien en pleine saison. `resumes_jour` : les faits du jour
    de chaque département en saison."""
    freine = [r for r in resumes_jour if r["saison"] < 0.95]
    if not resumes_jour or len(freine) * 2 <= len(resumes_jour):
        return None
    debut = sum(r["debut_saison"] for r in freine)
    return "Début de saison." if debut * 2 > len(freine) else "Fin de saison."


# Les treize régions de la métropole, pour les liens de l'accueil : un département dont le code
# manque ici (extrait fabriqué des tests, par exemple) tombe dans « Autres ».
REGIONS = {
    "Auvergne-Rhône-Alpes": "01 03 07 15 26 38 42 43 63 69 73 74",
    "Bourgogne-Franche-Comté": "21 25 39 58 70 71 89 90",
    "Bretagne": "22 29 35 56",
    "Centre-Val de Loire": "18 28 36 37 41 45",
    "Corse": "2A 2B",
    "Grand Est": "08 10 51 52 54 55 57 67 68 88",
    "Hauts-de-France": "02 59 60 62 80",
    "Île-de-France": "75 77 78 91 92 93 94 95",
    "Normandie": "14 27 50 61 76",
    "Nouvelle-Aquitaine": "16 17 19 23 24 33 40 47 64 79 86 87",
    "Occitanie": "09 11 12 30 31 32 34 46 48 65 66 81 82",
    "Pays de la Loire": "44 49 53 72 85",
    "Provence-Alpes-Côte d'Azur": "04 05 06 13 83 84",
}
REGION_DE = {c: r for r, codes in REGIONS.items() for c in codes.split()}


def par_region(departements: list[dict]) -> list[tuple[str, list[dict]]]:
    """Les départements groupés par région (ordre alphabétique), chacun par numéro."""
    groupes: dict[str, list[dict]] = {}
    for d in sorted(departements, key=lambda d: cle_departement(d["code"])):
        groupes.setdefault(REGION_DE.get(d["code"], "Autres"), []).append(d)
    return sorted(groupes.items())


def en_bref(especes: list[dict], nat: dict) -> str:
    """La réponse du jour en une phrase : les trois espèces aux bonnes conditions dans le plus de
    départements, sinon la mieux placée, sinon la saison."""
    bonnes = sorted(((len(nat[x["code"]][0][4]), k, x) for k, x in enumerate(especes) if nat[x["code"]][0][4]),
                    key=lambda t: (-t[0], t[1]))[:3]
    if bonnes:
        morceaux = [f'{article(x["de"])} dans {departements_de(n)}' if k == 0 else f'{article(x["de"])} dans {n}'
                    for k, (n, _, x) in enumerate(bonnes)]
        return f"Aujourd'hui, bonnes conditions pour {enumerer(morceaux)}."
    meilleure = ordre_saison(especes, nat)[0]
    n = meilleur_niveau(nat[meilleure["code"]][0])
    if n in (0, None):
        return "Aujourd'hui, toutes les espèces de la carte sont hors saison."
    if meilleure.get("par_departement") and n >= 3:
        return f"Aujourd'hui, c'est la période {meilleure['de']}."
    return (f"Aujourd'hui, aucune espèce n'est en bonnes conditions ; au mieux, {mot(meilleure, n)} "
            f"pour {article(meilleure['de'])}.")


def ce_matin(especes: list[dict], nat: dict, phases: dict, jours: list[date], noms: dict,
             racine: str = "") -> list[str]:
    """Une ligne par espèce en saison, les mieux placées d'abord ; les espèces hors saison
    partout ferment la liste, ensemble."""
    lignes, hors = [], []
    for x in ordre_saison(especes, nat):
        if meilleur_niveau(nat[x["code"]][0]) in (0, None):
            hors.append(article(x["de"]))
            continue
        fin = f" {phases[x['code']]}" if phases.get(x["code"]) else ""
        lignes.append(f'<a href="{racine}{chemin_espece(x["code"])}">{e(x["nom"])}</a> : '
                      f'{etat_espece(nat[x["code"]], jours, noms, racine, bool(x.get("par_departement")))}.{fin}')
    if hors:
        lignes.append(f"Hors saison partout : {e(enumerer(hors))}.")
    return lignes


def etiquette(x: dict, jour: dict) -> str:
    """Le verdict d'une espèce en France, en quelques mots : « favorable dans 41 départements »."""
    codes = jour[4] or jour[3]
    if codes:
        return f"{mot(x, 4 if jour[4] else 3)} dans {departements_de(len(codes))}"
    if meilleur_niveau(jour) in (0, None):
        return "hors saison"
    if x.get("par_departement"):
        return "pas en ce moment"
    return f"possible dans {departements_de(len(jour[2]))}" if jour[2] else "défavorable partout"


def _ou(codes: list[str], noms: dict, n: int = 3) -> str:
    """« dans les Landes, en Gironde et dans le Gard » : les `n` premiers."""
    return enumerer([dans(c, noms.get(c, c)) for c in codes[:n]])


def reponse_du_jour(especes: list[dict], nat: dict, noms: dict) -> str:
    """La réponse de l'accueil à son titre, avec des lieux : où pousse l'espèce la mieux placée aujourd'hui."""
    x = ordre_saison(especes, nat)[0]
    j = nat[x["code"]][0]
    n, nom = meilleur_niveau(j), article(x["de"])
    if n in (0, None):
        return "Nulle part aujourd'hui : toutes les espèces de la carte sont hors saison."
    if n == 1:
        return "Nulle part aujourd'hui : les espèces en saison n'ont pas leurs conditions."
    if n == 2:
        return f"Presque nulle part aujourd'hui. Au mieux, {nom} est possible {_ou(j[2], noms)}."
    codes = j[n]
    d_abord = f", d'abord {_ou(codes, noms)}" if len(codes) > 3 else f" : {_ou(codes, noms)}"
    if x.get("par_departement"):
        return f"C'est la période {x['de']} dans {departements_de(len(codes))}{d_abord}."
    endroits = "" if n == 4 else ", par endroits,"
    return f"{nom[:1].upper()}{nom[1:]} trouve{endroits} de bonnes conditions dans {departements_de(len(codes))}{d_abord}."


def phrase_week_end(especes: list[dict], nat: dict, jours: list[date], noms: dict) -> str:
    """Le prochain week-end (aujourd'hui compris) en une phrase ; vide quand la semaine n'en a pas."""
    debut = next((k for k, d in enumerate(jours) if d.weekday() >= 5), None)
    if debut is None:
        return ""
    ks = [debut] + ([debut + 1] if jours[debut].weekday() == 5 and debut + 1 < len(jours) else [])
    def mieux(x):                              # (niveau, départements) au meilleur des deux jours
        return max(((n, nat[x["code"]][k][n]) for k in ks if (n := meilleur_niveau(nat[x["code"]][k])) is not None),
                   key=lambda t: (t[0], len(t[1])), default=(0, []))
    par_espece = [(mieux(x), x) for x in especes]
    bons = sorted(((len(c), -i, x) for i, ((n, c), x) in enumerate(par_espece) if n >= 3), key=lambda t: t[:2], reverse=True)
    if bons:
        return ("Ce week-end, des conditions au moins par endroits pour "
                + enumerer([f"{article(x['de'])} ({departements_de(c)})" for c, _, x in bons[:3]]) + ".")
    (n, codes), x = max(par_espece, key=lambda t: (t[0][0], len(t[0][1])))
    if n == 2:
        return f"Rien de bon ce week-end : au mieux, {article(x['de'])} est possible {_ou(codes, noms)}."
    return "Rien de bon ce week-end."


def ce_qui_revient(especes: list[dict], nat: dict, jours: list[date], n: int = 3) -> list[tuple[dict, str]]:
    """Les prochaines pleines saisons, au centre de la France, des espèces hors saison toute la semaine."""
    r = {x["code"]: [{"niveau": meilleur_niveau(j) or 0, "tranches": [{"a": 9000}]} for j in nat[x["code"]]]
         for x in especes}
    return [(x, vers_date(d) + (", en montagne" if x["plancher"][1] > 0 else ""))
            for x, d in prochaines_saisons({"centre": [LATITUDE_REF, 2.0]}, especes, r, jours)[:n]]


def tableau_national(especes: list[dict], nat: dict, jours: list[date], racine: str = "") -> list[str]:
    """La semaine en France : par espèce et par jour, le nombre de départements aux bonnes
    conditions, au moins par endroits ; la couleur est celle du meilleur d'entre eux."""
    colonnes = "".join(f'<th scope="col"{classe_jour(d, k)}>{JOURS_COURTS[d.weekday()]}<br>{d.day}</th>'
                       for k, d in enumerate(jours))
    corps = []
    for x in especes:
        cases = []
        for k, d in enumerate(jours):
            j = nat[x["code"]][k]
            n = meilleur_niveau(j)
            compte = len(j[4]) + len(j[3])
            texte = (f"{x['nom']}, {date_longue(d)} : hors saison partout" if n in (0, None) else
                     (f"{x['nom']}, {date_longue(d)} : c'est la période dans {departements_de(compte)}"
                      if x.get("par_departement") else
                      f"{x['nom']}, {date_longue(d)} : {departements_de(compte)} aux bonnes conditions, "
                      f"au moins par endroits") if compte else
                     f"{x['nom']}, {date_longue(d)} : {mot(x, n)} au mieux")
            contenu = "–" if n in (0, None) else str(compte) if compte else ""
            lien = lien_carte(racine, espece=x["code"], jour=d.isoformat())
            cases.append(f'<td><a class="niveau n{"x" if n is None else n}" href="{lien}" title="{e(texte)}" '
                         f'aria-label="{e(texte)}">{contenu}</a></td>')
        corps.append(f'<tr id="{x["code"]}"><th scope="row">{nom_espece(x, racine, etiquette(x, nat[x["code"]][0]))}</th>'
                     f'{"".join(cases)}</tr>')
    return ['  <div class="tableau-semaine"><table class="semaine nationale">',
            f"  <thead><tr>{COIN}{colonnes}</tr></thead>",
            f"  <tbody>{''.join(corps)}</tbody>",
            "  </table></div>"]


def preuve(especes: list[dict], validation: dict | None, racine: str = "") -> list[str]:
    """Ce que vaut la carte, espèce par espèce, d'après la validation publiée."""
    if not validation:
        return ["  <p>La vérification face aux observations n'est pas encore publiée.</p>"]
    v = validation["regions"]["france"]["especes"]
    testees = [x for x in especes if x["code"] in v]
    # Chaque compte sur les espèces que ce test a pu juger : assez de cas datés pour le moment ;
    # pour le lieu, assez de lieux précis, et une carte fine (pas les espèces des prés).
    au_moment = [x for x in testees if "auc_saison" in v[x["code"]]["meteo"]]
    au_lieu = [x for x in testees if "auc" in v[x["code"]]["habitat"]]
    moment = [x for x in au_moment if v[x["code"]]["meteo"]["ic_ecart"][0] > 0]
    lieu = [x for x in au_lieu if v[x["code"]]["habitat"]["ic_ecart"][0] > 0]
    observations = sum(v[x["code"]]["observations"] for x in testees)
    lignes = [f"  <p>Écrites avant de regarder les observations, les règles ont été vérifiées sur "
              f"{nombre(observations)} observations (GBIF, {validation['periode'][0]} à "
              f"{validation['periode'][1]}) : la météo de la carte repère mieux les jours de pousse que le "
              f"calendrier pour {len(moment)} espèce{'s' if len(moment) > 1 else ''} sur {len(au_moment)} ; ses "
              f"forêts trouvent mieux les lieux que la seule présence de forêt pour {len(lieu)} sur "
              f"{len(au_lieu)}.</p>",
              '  <div class="tableau"><table>',
              '  <thead><tr><th>Espèce</th><th>Le bon endroit</th><th>Le bon moment</th></tr></thead><tbody>']
    for x in testees:
        h, m = v[x["code"]]["habitat"], v[x["code"]]["meteo"]
        endroit = (f"{pct(h['auc'])} (forêt seule : {pct(h['auc_foret'])})" if "auc" in h
                   else "pas de carte des prés" if h.get("sans_carte") else "trop peu de cas")
        quand = (f"{pct(m['auc_saison'])} (calendrier seul : {pct(m['auc_calendrier'])})"
                 if "auc_saison" in m else "trop peu de cas")
        lignes.append(f'  <tr><th scope="row"><a href="{racine}{chemin_espece(x["code"])}">{e(x["nom"])}</a></th>'
                      f"<td>{endroit}</td><td>{quand}</td></tr>")
    lignes += ["  </tbody></table></div>",
               f'  <p class="muet">La part des paires (lieu ou jour de l\'espèce, autre lieu ou autre jour) que la '
               f'carte classe dans le bon ordre ; 50{NBSP}% : le hasard. <a href="{racine}validation.html">Le '
               "détail</a>.</p>"]
    return lignes


def faq(especes: list[dict]) -> list[str]:
    """Les questions fréquentes ; les fenêtres de pluie viennent des règles."""
    fenetres: dict[tuple, list[str]] = {}
    for x in especes:
        fenetres.setdefault(tuple(x["pluie_jours"]), []).append(article(x["de"]))
    pluie = "; ".join(f"du {jmax}e au {jmin}e jour avant pour {enumerer(qui)}"
                      for (jmin, jmax), qui in fenetres.items())
    qr = [
        ("Combien de temps après la pluie ?",
         "Une à trois semaines, selon l'espèce et la chaleur du sol. La carte compte la pluie tombée "
         f"{pluie}. Un sol trop froid ou trop chaud, ou une gelée, peut tout arrêter."),
        ("A-t-on le droit de cueillir partout ?",
         "Non. Les champignons appartiennent au propriétaire du terrain. En forêt publique (domaniale "
         f"ou communale), l'autorisation est présumée jusqu'à 5{NBSP}litres, sauf règle locale plus "
         "stricte ; en forêt privée, et dans un pré, il faut l'accord du propriétaire. Un clic sur une case "
         "de la carte dit si la forêt est publique."),
        ("Combien peut-on ramasser ?",
         f"En forêt publique, jusqu'à 5{NBSP}litres (article R163-5 du Code forestier), sauf règle locale plus "
         "stricte : beaucoup de préfectures limitent la cueillette par arrêté (quantité par personne et par "
         "jour, jours autorisés). Sans autorisation du propriétaire, ramasser est une contravention en dessous "
         f"de 10{NBSP}litres, un délit au-delà. Renseignez-vous en mairie, en préfecture ou auprès de l'ONF."),
        ("La carte dit-elle ce qui se mange ?",
         "Non. Elle dit où les conditions sont réunies pour qu'une espèce pousse, jamais ce que vous "
         "avez trouvé. Presque toutes les espèces de la carte ont des sosies toxiques : faites contrôler votre "
         "récolte par un pharmacien ou une société mycologique."),
    ]
    return [ligne for q, r in qr for ligne in (f"  <h3>{e(q)}</h3>", f"  <p>{e(r)}</p>")]


# L'échelle des verdicts sous une carte : une seule bande, du plus pâle au plus foncé.
ECHELLE = ('  <div class="echelle">' + "".join(
    f'<span class="n{n}">{t}</span>' for n, t in
    enumerate(("hors saison", "défavorable", "possible", "par endroits", "favorable"))) + "</div>")


# --- La carte de la une -----------------------------------------------------------------

UNE_MAX = 6                      # boutons d'espèce de la une, au plus (« Toutes » en plus)


def especes_de_la_une(especes: list[dict], nat: dict) -> list[dict]:
    """Les espèces proposées sur la carte de la une : celles aux bonnes conditions quelque part
    aujourd'hui, au moins par endroits, les mieux placées d'abord ; à défaut, les trois premières
    en saison ; aucune si tout est hors saison."""
    # Sans les espèces jugées par département : cette carte est faite de carrés de forêt.
    en_saison = [x for x in ordre_saison(especes, nat)
                 if not x.get("par_departement") and meilleur_niveau(nat[x["code"]][0]) not in (0, None)]
    return [x for x in en_saison if meilleur_niveau(nat[x["code"]][0]) >= 3][:UNE_MAX] or en_saison[:3]


def niveaux_du_jour(nat_espece: list[dict]) -> dict[str, int]:
    """Le niveau de chaque département aujourd'hui, pour une espèce."""
    return {c: n for n, codes in nat_espece[0].items() for c in codes}


# Le côté d'un carré de la carte de la une, m Mercator : celui de « Que chercher ici ? »
# (`export_france`, APERCU × VUE cases de 50 m ; test).
CARRE_UNE_M = PAS_FIN * 16 * 8


def carre_km() -> int:
    """Le côté au sol d'un carré de la carte de la une, en km arrondi, au milieu de la France."""
    return round(CARRE_UNE_M * cos(radians(46.5)) / 1000)


def une_carte(especes: list[dict], nat: dict, departements: list[dict], genere_le: str,
              contours: dict | None) -> list[str]:
    """La carte de France de la une : l'espèce la mieux placée d'abord (lisible sans JavaScript),
    des boutons pour en voir une autre ou toutes, et les contours des départements par-dessus,
    chacun menant à la carte de l'espèce sur ce département. Les images : `partage.carte_cadre`."""
    choix = especes_de_la_une(especes, nat)
    km = f"{carre_km()}{NBSP}km"
    avec_contours = bool(contours and "cadre" in contours)
    clic = " Un clic sur un département l'ouvre sur la carte." if avec_contours else ""
    par_numero = sorted(departements, key=lambda d: cle_departement(d["code"]))
    ordre = [d["code"] for d in par_numero if avec_contours and d["code"] in contours["traces"]]
    noms = {d["code"]: d["nom"] for d in par_numero}

    def vue(x: dict | None) -> dict:
        if x is None:                          # toutes espèces : le meilleur niveau de chaque département
            niv: dict[str, int] = {}
            for y in (z for z in especes if not z.get("par_departement")):   # jamais forêt par forêt
                for c, n in niveaux_du_jour(nat[y["code"]]).items():
                    niv[c] = max(n, niv.get(c, 0))
            return {"espece": "", "image": image_partage("carte-france", genere_le),
                    "alt": f"Carte de France du jour, toutes espèces : chaque carré de {km} au meilleur verdict "
                           "de ses espèces, de « hors saison » à « favorable »",
                    "legende": f"Aujourd'hui, toutes espèces, par carrés de {km}.{clic}",
                    "niveaux": "".join(str(niv[c]) if c in niv else "x" for c in ordre)}
        niv = niveaux_du_jour(nat[x["code"]])
        pre = x.get("milieu") == "pre"
        return {"espece": x["code"], "image": image_partage(f"carte-france-{x['code']}", genere_le),
                "alt": f"Carte de France du jour pour {article(x['de'])} : chaque carré de {km} au verdict de ses "
                       f"{'prés' if pre else 'forêts'}, de « hors saison » à « favorable »",
                "legende": f"Aujourd'hui, {article(x['de'])}, par carrés de {km}.{clic}",

                "niveaux": "".join(str(niv[c]) if c in niv else "x" for c in ordre)}

    vues = {x["code"]: vue(x) for x in choix}
    vues["toutes"] = vue(None)
    defaut = choix[0]["code"] if choix else "toutes"
    v = vues[defaut]
    lignes = ['  <figure class="une-carte">']
    if choix:
        boutons = "".join(
            f'<button type="button" data-une="{x["code"]}" aria-pressed="{str(x["code"] == defaut).lower()}">'
            f'{icone("", x["code"], 30)}<span>{e(x["nom"])}</span></button>' for x in choix)
        boutons += (f'<button type="button" data-une="toutes" aria-pressed="{str(defaut == "toutes").lower()}">'
                    "<span>Toutes</span></button>")
        # Cachés sans JavaScript : la carte montre alors l'espèce la mieux placée.
        lignes.append(f'  <div class="onglets-page une-especes" role="group" aria-label="Espèce de la carte" '
                      f'data-une-especes hidden>{boutons}</div>')
    vue_box = cadre_une(contours)[0] if avec_contours else [0, 0, 1, 1]
    lignes.append(f'  <div class="une-carte-cadre"><a class="une-fond" href="{lien_carte(espece=v["espece"])}">'
                  f'<img src="{v["image"]}" alt="{e(v["alt"])}" width="{LARGEUR_UNE}" '
                  f'height="{round(LARGEUR_UNE * vue_box[3] / vue_box[2])}"></a>')
    if avec_contours:
        chemins = "".join(
            f'<a href="{lien_carte(departement=c, espece=v["espece"])}" data-dep="{c}">'
            f'<path d="{contours["traces"][c]}"><title>{e(noms[c])} : '
            f'{e(NIVEAUX[int(n)].lower() if (n := v["niveaux"][k]) != "x" else "rien de calculé")}</title></path></a>'
            for k, c in enumerate(ordre))
        lignes.append(f'  <svg viewBox="{" ".join(f"{v:g}" for v in vue_box)}" role="group" '
                      f'aria-label="Départements">{chemins}</svg>')
    lignes.append("  </div>")
    # Les verdicts, comme la carte des départements ; un carré blanc n'a pas assez de forêt.
    lignes += [ECHELLE,
               f"  <figcaption>{e(v['legende'])}</figcaption>",
               "  </figure>"]
    if choix:
        donnees = {"defaut": defaut, "ordre": ordre, "noms": {c: noms[c] for c in ordre}, "vues": vues}
        lignes.append(f'  <script type="application/json" id="une-donnees">{json.dumps(donnees, ensure_ascii=False)}'
                      "</script>")
    return lignes


# --- Pages ------------------------------------------------------------------------------

def page_accueil(departements: list[dict], especes: list[dict], nat: dict, phases: dict, jours: list[date],
                 validation: dict | None, genere_le: str, photos: dict | None = None,
                 contours: dict | None = None) -> str:
    # Le titre répond à la recherche qu'on tape (« où trouver des champignons ») ; la carte, elle,
    # porte « carte des champignons » : chacune sa recherche, la marque à la fin.
    titre = f"Où trouver des champignons ? La carte du jour | {NOM}"
    haut = tete(titre,
                "Où trouver des champignons en France ? La carte des forêts favorables, région par région, "
                "mise à jour chaque matin : aujourd'hui et pour 7 jours.",

                "", "", image=image_partage("france", genere_le), plus=APPLI + RENVOI,
                ld=[site_web(), page_web(titre, "", genere_le)])
    # La réponse d'abord, avec des lieux, un seul bouton, la carte ; puis ce qui pousse aussi (ou ce qui
    # revient), la lettre, les 96 départements, et le calcul en deux phrases (refonte du 2026-12-22).
    noms = {d["code"]: d["nom"] for d in departements}
    aussi = [x for x in ordre_saison(especes, nat)[1:] if (meilleur_niveau(nat[x["code"]][0]) or 0) >= 3][:3]
    titre_suite, suite = (("Bien placés aussi", [(x, etiquette(x, nat[x["code"]][0])) for x in aussi]) if aussi else
                          ("La pleine saison revient", ce_qui_revient(especes, nat, jours)))
    lignes = ['  <div class="accueil">',
              '  <section class="une">',
              '  <div class="une-texte">',
              "  <h1>Où poussent les champignons aujourd'hui</h1>",
              f'  <p class="reponse">{e(reponse_du_jour(especes, nat, noms))}</p>',
              '  <p class="actions"><a class="bouton principal" href="carte/" data-une-lien>Voir la carte</a></p>',
              '  <p class="muet">La météo des champignons, forêt par forêt, d\'après la pluie, le sol et la saison. '
              "Un indice, pas une promesse de récolte.</p>",
              f'  <p class="muet"{calcule_pour(jours)}>Calculé le {instant_paris(genere_le)}.</p>',
              "  </div>"]
    lignes += une_carte(especes, nat, departements, genere_le, contours)
    if suite:
        lignes += ['  <div class="une-suite">', f"  <h2>{titre_suite}</h2>", "  <ul>"]
        lignes += [f"    <li>{nom_espece(x, '', note)}</li>" for x, note in suite]
        lignes += ["  </ul>", "  </div>"]
    lignes.append("  </section>")

    # La lettre de la pousse, sous la une : la porte la plus passante (2026-12-20). Rien sans service.
    lettre = formulaire_lettre("Le jeudi, si ça pousse près de chez vous",
                               "Une lettre avant le week-end, avec les espèces, l'altitude et les communes. Rien "
                               "quand il n'y a rien à cueillir.", departements=departements)
    # À côté, un avant-goût : l'en-tête et un département d'une lettre en image (`img/lettre-exemple.jpg`, verdicts
    # inventés d'un week-end d'octobre ; à refaire si la mise en page de la lettre change).
    if lettre:
        lignes += ['  <section class="lettre-une">', *lettre,
                   '  <figure class="lettre-apercu"><img src="img/lettre-exemple.jpg" width="520" height="726" '
                   'loading="lazy" alt="Le haut d\'une lettre : le week-end en Haute-Savoie, cèpe favorable samedi, '
                   'girolle et pied-de-mouton par endroits, avec leurs dessins.">'
                   "<figcaption>Un exemple de lettre, un week-end d'octobre.</figcaption></figure>",
                   "  </section>"]

    # Les 96 départements, région par région : en vue, un toucher suffit.
    lignes += ['  <section class="bloc">', "  <h2>Votre département</h2>",
               *aller_departement(departements, lambda d: chemin_departement(d["code"], d["nom"]), "carte/#autour"),
               '  <div class="regions">']
    for region, ds in par_region(departements):
        lignes.append(f"  <details><summary>{e(region)}</summary><p>" + ", ".join(
            f'<a href="{chemin_departement(d["code"], d["nom"])}" data-departement="{d["code"]}">{e(d["nom"])}</a>'
            for d in ds) + "</p></details>")
    lignes += ["  </div>", "  </section>"]

    lignes += a_cote("Comment la carte calcule", [
        "  <p class=\"reponse\">Elle multiplie ce que vaut la forêt pour l'espèce par ce que vaut la météo du "
        "moment. Un seul facteur contraire, un gel ou une saison finie, éteint l'indice.</p>",
        '  <p><a href="methode.html">La méthode</a>, et <a href="validation.html">ce que vaut la carte</a> face aux '
        "observations passées.</p>"])
    lignes.append("  </div>")
    return haut + "\n".join(lignes) + "\n" + pied("")


def page_en_ce_moment(departements: list[dict], especes: list[dict], nat: dict, phases: dict,
                      jours: list[date], genere_le: str) -> str:
    noms = {d["code"]: d["nom"] for d in departements}
    haut = tete("Champignons en ce moment en France : conditions de la semaine",
                "Où les conditions sont bonnes en ce moment, département par département, pour "
                "aujourd'hui et les sept jours suivants.", "", "en-ce-moment.html",
                image=image_partage("france", genere_le),
                ld=[page_web("Champignons en ce moment en France", "en-ce-moment.html", genere_le),
                    fil_ariane([("./", NOM), ("en-ce-moment.html", "En ce moment")])])
    lignes = bandeau("La champimétéo de la semaine", [
        f'  <p class="reponse">{e(en_bref(especes, nat))} {e(phrase_week_end(especes, nat, jours, noms))}</p>',
        f'  <p class="actions"><a class="bouton principal" href="carte/">Voir la carte</a>{PARTAGER}</p>',
        f'  <p class="muet"{calcule_pour(jours)}>Calculé le {instant_paris(genere_le)}.</p>'])
    # La semaine des espèces en saison ; puis où elles poussent aujourd'hui ; les autres, sur leur année.
    ordre = ordre_saison(especes, nat)
    hors = [x for x in ordre if all(meilleur_niveau(j) in (0, None) for j in nat[x["code"]])]
    en_saison = [x for x in ordre if x not in hors]
    if en_saison:
        chiffre = any((meilleur_niveau(j) or 0) >= 3 for x in en_saison for j in nat[x["code"]])
        lignes += ["  <h2>En saison</h2>"] + tableau_national(en_saison, nat, jours) + [
            LEGENDE, f'  <p class="muet">{NOTE_CHIFFRE if chiffre else ""}{NOTE_CLIC}</p>']
    ou = [x for x in en_saison if (meilleur_niveau(nat[x["code"]][0]) or 0) >= 2]
    if ou:
        lignes += ["  <h2>Où, aujourd'hui</h2>", '  <ul class="ou">']
        for x in ou:
            lignes += ou_aujourdhui(x, nat[x["code"]], jours, noms, phases.get(x["code"]))
        lignes.append("  </ul>")
    if hors:
        lignes += ["  <h2>Hors saison</h2>"] + rangs_saison(
            ordre_annee(hors), jours[0].month, "", lambda x: f"possible dès le {date_courte(x['saison'][0])}", ancres=True)
        lignes.append('  <p class="muet">Dates au centre de la France. <a href="calendrier/">Le calendrier, mois par '
                      "mois</a></p>")
    lignes += a_cote("Questions fréquentes", faq(especes), classe="faq")
    return haut + "\n".join(lignes) + "\n" + pied("")


VISIBLES = 5            # les départements montrés par espèce ; les autres, repliés


def ou_aujourdhui(x: dict, niv: list[dict], jours: list[date], noms: dict, phase_x: str | None) -> list[str]:
    """Une espèce et ses départements du jour, les cinq mieux placés, les autres repliés (toujours liés : moteurs
    et curieux) ; à droite de son nom, ce qui change dans la semaine et ce qui est habituel."""
    j0 = niv[0]
    codes = j0[4] or j0[3] or j0[2]
    lignes = [f"    <li>{nom_espece(x, '', etiquette(x, j0))}<div>",
              f"  <p>{enumerer([_lien_dep(c, noms, '') for c in codes[:VISIBLES]])}"
              f"{', puis ' + departements_de(len(codes) - VISIBLES) if len(codes) > VISIBLES else ''}.</p>"]
    if len(codes) > VISIBLES:
        lignes.append(f'  <details class="detail"><summary>Les {len(codes) - VISIBLES} autres</summary>'
                      f"<p>{', '.join(_lien_dep(c, noms, '') for c in codes[VISIBLES:])}.</p></details>")
    notes = [phase_x] if phase_x else []
    bons = [len(j[4]) for j in niv]
    k = max(range(len(niv)), key=lambda k: (bons[k], -k))
    if bons[k] > bons[0]:
        notes.append(f"Jusqu'à {departements_de(bons[k])} {date_longue(jours[k])}.")
    if (h := habituel(x)):
        notes.append(f"{h}.")
    if x.get("par_departement"):
        notes.append(x["par_departement"])
    lignes.append(f'  <p class="muet">{e(" ".join(notes))} <a href="{lien_carte(espece=x["code"])}">Sur la carte</a></p>')
    return lignes + ["  </div></li>"]


def phases_du_jour(especes: list[dict], departements: list[dict], resumes: dict) -> dict:
    """La phase de saison de chaque espèce aujourd'hui, sur les départements où elle est en saison."""
    sortie = {}
    for x in especes:
        jour0 = [r[0] for d in departements if (r := (resumes.get(d["code"]) or {}).get(x["code"]))
                 and r[0]["niveau"] >= 1]
        sortie[x["code"]] = phase(jour0)
    return sortie


def ecrire(site: Path, departements: list[dict], especes: list[dict], resumes: dict, jours: list[date],
           genere_le: str, validation: dict | None) -> list[str]:
    """Écrit l'accueil et « en ce moment » ; rend leurs chemins depuis la racine."""
    nat = national(especes, departements, resumes, len(jours))
    phases = phases_du_jour(especes, departements, resumes)
    (site / "index.html").write_text(
        page_accueil(departements, especes, nat, phases, jours, validation, genere_le, charger_photos(),
                     charger_contours()),
        encoding="utf-8")
    (site / "en-ce-moment.html").write_text(
        page_en_ce_moment(departements, especes, nat, phases, jours, genere_le), encoding="utf-8")
    return ["", "en-ce-moment.html"]
