"""Pages par département, réécrites chaque matin par l'export : la semaine de chaque espèce,
lisible sans JavaScript (ce que lisent les moteurs de recherche et les aperçus de partage).

Elles ne montrent aucun coin : le département, les tranches d'altitude et les communes, comme
le panneau de la carte. En-tête, pied et indexation : `pages.py`.

Ne lit aucune donnée : reçoit les résumés déjà calculés (`export_france`), rend du HTML.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

import json
import re

from .forets import STATUTS
from . import especes as E
from .modele import assez_haut, prochaines_saisons
from .carte_departements import charger as charger_contours, voisins as voisins_de
from .terroirs import TERROIRS
from .pages import (COIN, JOURS_COURTS, LEGENDE, classe_jour, formulaire_lettre, vers_date, NIVEAUX_COURTS, mot, court, NOM, PARTAGER, a_cote, article, bandeau, calcule_pour, chemin_departement,
                    chemin_espece, cle_departement, lien_carte, renvoi, slug,
                    dans, date_courte, date_longue, e, enumerer, faq, fil_ariane, icone, image_partage, instant_paris,
                    meilleur_niveau, national, nom_espece, ordre_annee, ordre_saison, page_web, pct, pied, rangs_saison,
                    surface_bonne, tete)
from .redaction import COURTS_PERIODE, MOIS, NBSP, NIVEAUX, altitude, nombre

DOSSIER = "departements"                  # sous site/, à côté de la carte


def _niveau(resumes: dict, code: str, k: int) -> int | None:
    jours = resumes.get(code) or []
    return jours[k]["niveau"] if k < len(jours) else None


def synthese(especes: list[dict], resumes: dict, jours: list[date], forets: list[dict] | None = None) -> list[str]:
    """Les phrases de tête : ce qui est bon aujourd'hui (à défaut, les forêts publiques mieux placées que
    leur département), ce qui le devient dans la semaine, ce qui est hors saison toute la semaine."""
    n = len(jours)
    bon = [x for x in especes if _niveau(resumes, x["code"], 0) == 4]
    endroits = [x for x in especes if _niveau(resumes, x["code"], 0) == 3 and not x.get("par_departement")]
    periode = [x for x in especes if _niveau(resumes, x["code"], 0) == 3 and x.get("par_departement")]
    phrases = []
    if bon:
        phrases.append(f"Aujourd'hui, bonnes conditions pour {enumerer([article(x['de']) for x in bon])}.")
    elif endroits:
        phrases.append("Aujourd'hui, bonnes conditions par endroits pour "
                       f"{enumerer([article(x['de']) for x in endroits])}.")
    elif (devant := forets_devant(forets, especes, resumes)):
        f, x, n_f = devant[0]
        qui = f"{len(devant)} forêts publiques font mieux, d'abord" if len(devant) > 1 else "une forêt publique fait mieux :"
        phrases.append(f"Aujourd'hui, aucune espèce n'a de bonnes conditions à l'échelle du département, mais {qui} "
                       f"{_avec_article(f['nom'])} ({x['nom'].lower()}, {NIVEAUX_COURTS[n_f]}).")
    else:
        phrases.append("Aujourd'hui, aucune espèce n'a de bonnes conditions dans le département.")
    phrases += [f"C'est la période {x['de']}." for x in periode]
    plus_tard = []
    for x in especes:
        if x in bon:
            continue
        k = next((k for k in range(1, n) if _niveau(resumes, x["code"], k) == 4), None)
        if k is not None:
            plus_tard.append(f"{article(x['de'])} (dès {date_longue(jours[k])})")
    if plus_tard:
        phrases.append(f"Dans la semaine, bonnes conditions aussi pour {enumerer(plus_tard)}.")
    hors = [article(x["de"]) for x in especes
            if all(_niveau(resumes, x["code"], k) in (0, None) for k in range(n))]
    if hors:
        phrases.append(f"Hors saison toute la semaine : {enumerer(hors)}.")
    return phrases


def meilleure_espece(especes: list[dict], resumes: dict, k: int = 0) -> dict | None:
    """L'espèce la mieux placée le jour `k` : le niveau, puis la forêt aux bonnes conditions, puis
    l'indice ; l'ordre des règles départage. None sans aucun calcul."""
    # À niveau égal, une espèce jugée par département passe après : sa « surface » n'est que de la météo.
    cands = [((r[k]["niveau"], not x.get("par_departement"), surface_bonne(r[k]), r[k]["indice_moyen"], -i), x)
             for i, x in enumerate(especes) if k < len(r := resumes.get(x["code"]) or [])]
    return max(cands, key=lambda c: c[0])[1] if cands else None


def meilleur_moment(especes: list[dict], resumes: dict, n_jours: int) -> tuple[dict | None, int]:
    """L'espèce et le jour les mieux placés de la semaine, le plus tôt à égalité."""
    cands = [((r["niveau"], not x.get("par_departement"), surface_bonne(r), r["indice_moyen"], -k, -i), x, k)
             for i, x in enumerate(especes) for k, r in enumerate((resumes.get(x["code"]) or [])[:n_jours])]
    if not cands:
        return None, 0
    _, x, k = max(cands, key=lambda c: c[0])
    return x, k


def _annees_sur_10(f: float) -> str:
    """La part des années favorables (`climatologie`), dite comme sur les fiches."""
    if f < 0.05:
        return "Rarement"
    if f >= 0.95:
        return "Presque chaque année"
    n = int(f * 10 + 0.5)
    return f"{n} année{'s' if n > 1 else ''} sur 10"


def _majuscule(t: str) -> str:
    return t[:1].upper() + t[1:]


def chiffres(especes: list[dict], resumes: dict, jours: list[date],
             forets: list[dict] | None = None) -> list[tuple[str, str, str]]:
    """Les chiffres de tête, (titre, valeur, précision) : l'espèce la mieux placée aujourd'hui, la
    part de forêt aux bonnes conditions, le meilleur jour de la semaine, et ce qui est habituel à
    cette date (en France, `climatologie`)."""
    x = meilleure_espece(especes, resumes)
    if x is None:
        return []
    r0 = resumes[x["code"]][0]
    n = r0["niveau"]
    sortie = []
    if n >= 2:
        sortie.append(("Le mieux placé aujourd'hui", x["nom"], r0["verdict"] if x.get("par_departement") else NIVEAUX[n]))
        if r0.get("km2") and "part_bon" in r0 and not x.get("par_departement"):
            lieu = "prés" if x.get("milieu") == "pre" else "forêt"
            sortie.append((f"{_majuscule(lieu)} aux bonnes conditions", pct(r0["part_bon"]),
                           f"des {nombre(r0['km2'])}{NBSP}km² de {lieu}, pour {article(x['de'])}"))
    elif n == 0:
        sortie.append(("Aujourd'hui", "Hors saison", "pour toutes les espèces suivies"))
    else:
        d = len(forets_devant(forets, especes, resumes))
        sortie.append(("Aujourd'hui", "Rien de favorable",
                       f"à l'échelle du département ; {f'{d} forêts publiques font' if d > 1 else 'une forêt publique fait'} mieux"
                       if d else "aucune espèce au-dessus de « défavorable »"))
    y, k = meilleur_moment(especes, resumes, len(jours))
    ny = resumes[y["code"]][k]["niveau"] if y else 0
    if ny >= 2:
        quand = "Aujourd'hui" if k == 0 else _majuscule(date_longue(jours[k]))
        sortie.append(("Meilleur jour de la semaine", quand, f"{y['nom']} : {mot(y, ny)}"))
    h = x if n >= 2 or not y else y
    if h.get("habituel") is not None:
        sortie.append(("D'habitude à cette date", _annees_sur_10(h["habituel"]),
                       f"en France, la météo {h['de']} est favorable"))
    return sortie


# --- Les forêts publiques nommées (décision du 2026-11-07, `forets.py`) --------------------

FORETS_MAX = 10           # les forêts montrées sur la page d'un département


def _avec_article(nom: str) -> str:
    """« Forêt domaniale de Mervent » au milieu d'une phrase : « la forêt domaniale de Mervent »."""
    if nom.startswith("Forêt"):
        return "la f" + nom[1:]
    if nom.startswith(("Bois ", "Domaine ", "Massif ")):
        return "le " + nom[0].lower() + nom[1:]
    return nom


def _statut(f: dict) -> str:
    """« domaniale » ou « publique », quand le nom de la forêt ne le dit pas déjà."""
    nom = f["nom"].lower()
    if f["nature"] == "domaniale":
        return "" if "domaniale" in nom else "domaniale"
    return "" if re.search(r"communale|départementale|sectionale|indivise|régionale|syndicale", nom) else "publique"


def nom_court(nom: str) -> str | None:
    """« Forêt domaniale des Pays de Monts » → « des Pays de Monts » (pour « Forêts de Mervent, des Pays
    de Monts… »), sans numéro de partie (« de Hanau 3 ») ; None sans « Forêt … de » (« Domaine de Chambord »)."""
    m = re.match(rf"^(?:Forêt|Bois)(?: (?:{STATUTS}))* ((?:de |du |des |d').+?)(?: ?\d+)?$", nom)
    return m.group(1) if m else None


# --- Ce que Google affiche : le titre et la description ------------------------------------

TITRE_MAX, DESCRIPTION_MAX = 60, 160      # caractères ; au-delà, il coupe


def titre_page(code: str, nom: str) -> str:
    """La recherche telle qu'on la tape, « cette semaine » si la place y est ; pour les plus longs noms,
    sans préposition."""
    lieu = dans(code, nom)
    variantes = [f"Où trouver des champignons {lieu} ({code}) cette semaine",
                 f"Où trouver des champignons {lieu} ({code})", f"Où trouver des champignons : {nom} ({code})"]
    return next((t for t in variantes if len(t) <= TITRE_MAX), variantes[-1])


def description_page(lieu: str, especes: list[dict], resumes: dict, jours: list[date], forets: list[dict],
                     prochaines: list[tuple[dict, date]]) -> str:
    """La réponse du jour, DATÉE (Google garde parfois une description des semaines : sans date, elle
    mentirait), puis les plus grandes forêts publiques, ce que l'on tape aussi (« forêt de Mervent
    champignons »), ou les seules bien placées quand le département ne l'est pas. Le plus d'espèces et de
    forêts qui tient en `DESCRIPTION_MAX` caractères."""
    le = f"Le {date_courte(f'{jours[0]:%m-%d}')} {lieu} : "
    par_niveau = {n: [article(x["de"]) for x in especes
                      if _niveau(resumes, x["code"], 0) == n and not x.get("par_departement")] for n in (4, 3, 2)}
    periode = next((x for x in especes if x.get("par_departement") and _niveau(resumes, x["code"], 0) == 3), None)
    niveau = next((n for n in (4, 3, 2) if par_niveau[n]), None)
    devant = forets_devant(forets, especes, resumes) if niveau is None else []
    niveau_devant = devant[0][2] if devant else 0
    devant = [f for f, _, n in devant if n >= min(3, niveau_devant)]
    noms = list(dict.fromkeys(c for f in devant or sorted(forets, key=lambda f: -f["ha"]) if (c := nom_court(f["nom"]))))

    def reponse(n_especes: int, n_forets: int) -> str:
        cites, plusieurs = noms[:n_forets], "s" if len(noms[:n_forets]) > 1 else ""
        if devant:
            quoi = "bonnes conditions" if niveau_devant >= 3 else "pousse possible"
            if len(devant) == 1:
                return f"{quoi} dans {f'la forêt {cites[0]}' if cites else 'une forêt publique'}."
            dont = "dont " if len(cites) < len(devant) else ""
            return (f"{quoi} dans {len(devant)} forêts publiques"
                    + (f", {dont}celle{plusieurs} {enumerer(cites)}." if cites else "."))
        ou = f" Forêt{plusieurs} {enumerer(cites)}{'…' if len(noms) > n_forets else '.'}" if cites else ""
        if niveau is None and periode:
            return f"c'est la période {periode['de']}." + ou
        if niveau is None:
            avenir = [f"{article(x['de'])} {vers_date(d)}" for x, d in prochaines[:n_especes]]
            return "rien de favorable." + (f" Prochaine pleine saison : {enumerer(avenir)}." if avenir else "") + ou
        liste, reste = par_niveau[niveau][:n_especes], len(par_niveau[niveau]) - n_especes
        if reste > 0:
            liste.append(f"{reste} autre{'s' if reste > 1 else ''} espèce{'s' if reste > 1 else ''}")
        quoi = {4: "conditions favorables pour", 3: "conditions favorables par endroits pour", 2: "pousse possible pour"}
        return f"{quoi[niveau]} {enumerer(liste)}." + ou

    for combien in ((3, 3), (2, 3), (3, 2), (2, 2), (1, 3), (1, 2), (2, 1), (1, 1), (2, 0), (1, 0)):
        texte = f"{le}{reponse(*combien)} Mis à jour chaque matin."
        if len(texte) <= DESCRIPTION_MAX:
            break
    return texte


def classer_forets(forets: list[dict], especes: list[dict]) -> list[tuple[dict, dict | None, int]]:
    """Les forêts du département, (forêt, espèce la mieux placée aujourd'hui, niveau), les mieux
    placées d'abord : le niveau, puis la surface aux bonnes conditions, puis la surface."""
    sortie = []
    for f in forets:
        meilleure, cle_m = None, (0, 0.0)
        for x in especes:
            j = (f.get("especes", {}).get(x["code"]) or [None])[0]
            if j and (j["niveau"], j["part_bon"]) > cle_m:
                meilleure, cle_m = x, (j["niveau"], j["part_bon"])
        sortie.append((f, meilleure, cle_m[0]))
    sortie.sort(key=lambda t: (-t[2], -(t[0]["especes"][t[1]["code"]][0]["part_bon"] * t[0]["ha"] if t[1] else 0),
                               -t[0]["ha"]))
    return sortie


def forets_devant(forets: list[dict] | None, especes: list[dict], resumes: dict) -> list[tuple[dict, dict, int]]:
    """Les forêts publiques mieux placées que leur département, quand il n'a pas de bonnes conditions : un
    verdict d'ensemble dilue quelques forêts bien arrosées. Sans elles, la page disait « rien de
    favorable » en tête et « favorable » plus bas (l'Aude, 2026-12-22)."""
    ensemble = max((_niveau(resumes, x["code"], 0) or 0 for x in especes), default=0)
    if ensemble >= 3:
        return []
    return [(f, x, n) for f, x, n in classer_forets(forets or [], especes) if x and n >= max(2, ensemble + 1)]


def section_forets(forets: list[dict], especes: list[dict], jours: list[date], lieu: str) -> list[str]:
    """« Où chercher : les forêts publiques » : un tableau des forêts publiques du département, chacune avec son
    espèce la mieux placée aujourd'hui et son meilleur jour. Quand rien n'y pousse de la semaine, les plus grandes,
    avec leur surface : dix lignes « rien de favorable » n'apprenaient rien (2026-12-22)."""
    classees = classer_forets(forets, especes)
    if not classees:
        return []
    def meilleur_jour(f):
        cands = [(j["niveau"], j["part_bon"], -k, z, k) for z in especes
                 for k, j in enumerate((f.get("especes", {}).get(z["code"]) or [])[:len(jours)])]
        b = max(cands, key=lambda c: c[:3], default=None)
        return (jours[b[4]], b[3], b[0]) if b and b[0] >= 2 else None
    droit = (f"Celles de plus de 100{NBSP}ha. L'autorisation de cueillir y est présumée jusqu'à 5{NBSP}litres, sauf règle locale "
             "plus stricte : une forêt peut avoir sa réserve ou son arrêté, renseignez-vous auprès de l'ONF ou de la "
             "mairie.")
    pousse = any(n >= 2 or meilleur_jour(f) for f, _, n in classees)
    if pousse:
        classees = classees[:FORETS_MAX]
        entete = ('<th scope="col">Forêt</th><th scope="col">Aujourd\'hui</th><th scope="col">Meilleur jour</th>')
    else:
        classees = sorted(classees, key=lambda t: -t[0]["ha"])[:FORETS_MAX]
        entete = '<th scope="col">Forêt</th><th scope="col">Propriété</th><th scope="col" class="num">Surface</th>'
    lignes = ['  <div class="tableau"><table class="forets">', f"  <thead><tr>{entete}</tr></thead>", "  <tbody>"]
    for f, x, n in classees:
        if not pousse:
            lignes.append(f'    <tr><th scope="row">{e(f["nom"])}</th><td>{_propriete(f)}</td>'
                          f'<td class="num">{nombre(f["ha"])}{NBSP}ha</td></tr>')
            continue
        auj = f"{x['nom']} : {NIVEAUX_COURTS[n]}" if x and n >= 2 else (
            "hors saison" if n == 0 else "rien de favorable")
        semaine = "—"
        if (m := meilleur_jour(f)):
            semaine = f"{JOURS_COURTS[m[0].weekday()]} {m[0].day} : {m[1]['nom'].lower()}, {NIVEAUX_COURTS[m[2]]}"
        statut = f" · {_statut(f)}" if _statut(f) else ""
        lignes.append(f'    <tr><th scope="row">{e(f["nom"])}<span class="cl">{nombre(f["ha"])}{NBSP}ha{statut}</span></th>'
                      f"<td>{e(auj)}</td><td>{e(semaine)}</td></tr>")
    lignes += ["  </tbody></table></div>",
               '  <p class="muet">Chaque forêt est jugée sur l\'ensemble de ses bois, hors zones protégées. '
               "Forêts : IGN, BD TOPO.</p>"]
    titre = f"Où chercher {lieu} : les forêts publiques" if pousse else f"Les plus grandes forêts publiques {lieu}"
    return a_cote(titre, lignes, note=e(droit), ident="forets")


def _propriete(f: dict) -> str:
    """« domaniale », « communale »… d'après la nature ou le nom de la forêt."""
    m = re.search(r"domaniale|communale|départementale|sectionale|indivise|régionale|syndicale", f["nom"].lower())
    return "domaniale" if f["nature"] == "domaniale" else m.group(0) if m else "publique"


# --- La petite carte du département (`figures.py`) ----------------------------------------

def espece_a_montrer(especes: list[dict], resumes: dict) -> str | None:
    """L'espèce dont la page montre la carte du jour : la mieux placée aujourd'hui, si elle est au moins possible et
    qu'elle a une carte de forêt ; None sinon (la page montre alors le meilleur mois de l'année)."""
    x = meilleure_espece([x for x in especes if x.get("milieu") != "pre" and not x.get("par_departement")], resumes)
    return x["code"] if x and resumes[x["code"]][0]["niveau"] >= 2 else None


def figure_departement(dep: dict, figure: dict | None, especes: list[dict], genere_le: str, R: str) -> list[str]:
    x = next((x for x in especes if figure and x["code"] == figure["espece"]), None)
    if x is None:
        return []
    mois = figure["mois"]
    quand = f"en {MOIS[mois - 1]}" if mois else "aujourd'hui"
    sujet = _majuscule(article(x["de"]))
    precision = ", le meilleur mois de l'année ici (moyenne de trois années)" if mois else ""
    w, h = figure["taille"]
    trace = ""
    if "boite" in figure:
        trace = (f'<svg viewBox="{" ".join(f"{v:g}" for v in figure["boite"])}" aria-hidden="true">'
                 f'<path d="{figure["trace"]}"></path></svg>')
    lien = lien_carte(R, dep["code"], x["code"], f"typique-{mois}" if mois else "")
    alt = f"{dep['nom']} : l'indice {x['de']} {quand}, forêt par forêt, du plus pâle au plus foncé"
    return ['  <figure class="dep-carte">',
            f'  <a href="{lien}" style="aspect-ratio: {w} / {h}"><img src="{R}{image_partage("carte-" + dep["code"], genere_le)}" '
            f'width="{w}" height="{h}" alt="{e(alt)}">{trace}</a>',
            f"  <figcaption><strong>{e(sujet)} {quand}</strong>{precision}</figcaption>", ECHELLE_INDICE, "  </figure>"]


# L'échelle de l'indice sous cette carte : la forêt, puis les classes (`modele.CLASSES`).
ECHELLE_INDICE = ('  <div class="echelle">' + "".join(
    f'<span class="{c}">{t}</span>' for c, t in (("foret", "très faible"), ("c1", "faible"), ("c2", "moyen"), ("c3", "bon"),
                                                ("c4", "très bon"), ("c5", "excellent"))) + "</div>")


# --- Ce qui revient, quand rien ne pousse (audit du 2026-12-20) ---------------------------

PROCHAINES_MAX = 3        # les espèces nommées dans « Prochaine pleine saison ici »


def phrase_prochaines(prochaines: list[tuple[dict, date]]) -> str:
    """« Prochaine pleine saison ici : la morille mi-avril, le cèpe mi-juillet. »"""
    return ("Prochaine pleine saison ici : "
            + enumerer([f"{article(x['de'])} {vers_date(d)}" for x, d in prochaines[:PROCHAINES_MAX]]) + ".")


def bloc_sortie(code: str) -> list[str]:
    """« Vous êtes allé en forêt ? » : deux boutons, un clic anonyme compté par le compteur de visites
    (`pages.js`, événement `sortie-<panier|bredouille>-<département>`). Une mesure de satisfaction, pas
    une observation : aucune règle ne s'y règle. Caché sans JavaScript."""
    return [f'  <div class="sortie" data-sortie="{e(code)}" hidden>',
            "  <p><strong>Vous êtes allé aux champignons par ici cette semaine ?</strong></p>",
            '  <p class="actions"><button type="button" class="bouton" data-reponse="panier">Panier</button>'
            '<button type="button" class="bouton" data-reponse="bredouille">Bredouille</button></p>',
            '  <p class="muet">Un clic anonyme, compté sans rien d\'autre : il dit si la carte aide.</p>',
            "  </div>"]


RAPPEL_SOSIES = ("Faites toujours contrôler votre récolte par un pharmacien ou une société mycologique avant de "
                 "la cuisiner : la carte dit où chercher, jamais si une récolte se mange.")


def sosies(especes: list[dict], resumes: dict) -> list[tuple[dict, str]]:
    """Les sosies des espèces dont la page détaille la semaine (au moins un jour favorable), tels que
    les disent leurs fiches (`especes.py` : `confusions`, `avertissement`)."""
    sortie = []
    for x in especes:
        r = resumes.get(x["code"]) or []
        if r and max(j["niveau"] for j in r) >= 2 and x.get("confusions"):
            sortie.append((x, " ".join(t for t in (x["confusions"], x.get("avertissement")) if t)))
    return sortie


def questions(dep: dict, especes: list[dict], resumes: dict, jours: list[date], genere_le: str,
              forets: list[dict] | None = None) -> list[tuple[str, str]]:
    """Les questions fréquentes du département, répondues avec les chiffres du jour, en texte brut :
    écrites dans la page et reprises telles quelles dans ses données structurées (FAQPage)."""
    lieu = dans(dep["code"], dep["nom"])
    x = meilleure_espece(especes, resumes)
    r0 = resumes[x["code"]][0] if x else None
    y, k = meilleur_moment(especes, resumes, len(jours))
    sortie = [(f"Y a-t-il des champignons en ce moment {lieu} ?",
               f"{' '.join(synthese(especes, resumes, jours, forets))} Calculé le {instant_paris(genere_le)}.")]

    carte = ("Sur la carte, le filtre « Forêts publiques seulement » garde les forêts où l'on peut ramasser sans "
             "demander l'accord d'un propriétaire.")
    bonnes = [(f, z, n) for f, z, n in classer_forets(forets or [], especes) if n >= 2][:3]
    if bonnes:
        carte = ("Parmi les forêts publiques, les mieux placées aujourd'hui sont "
                 + enumerer([f"{_avec_article(f['nom'])} ({z['nom'].lower()}, {NIVEAUX_COURTS[n]})"
                             for f, z, n in bonnes]) + ". " + carte)
    if r0 and r0["niveau"] >= 2:
        ou = [x["par_departement"]] if x.get("par_departement") else []
        if r0.get("communes"):
            ou.append(f"Pour {article(x['de'])}, les communes les mieux placées aujourd'hui sont "
                      f"{enumerer([c['nom'] for c in r0['communes'][:4]])}.")
        if r0.get("meilleure_tranche"):
            a, b = r0["meilleure_tranche"]
            ou.append(f"Surtout entre {altitude(a)} et {altitude(b)} d'altitude.")
        if x.get("milieu") == "pre":
            ou.append("Les prés sont presque tous privés : la carte les montre commune par commune, jamais pré par pré.")
        sortie.append((f"Où chercher des champignons {lieu} ?", " ".join(ou + [carte])))
    else:
        quand = ""
        if y and resumes[y["code"]][k]["niveau"] >= 2:
            quand = (f" Le meilleur moment de la semaine : {date_longue(jours[k])}, pour {article(y['de'])} "
                     f"({mot(y, resumes[y['code']][k]['niveau'])}).")
        rien = ("À l'échelle du département, aucune espèce n'a de bonnes conditions aujourd'hui."
                if forets_devant(forets, especes, resumes) else f"Aucune espèce n'a de bonnes conditions aujourd'hui {lieu}.")
        sortie.append((f"Où chercher des champignons {lieu} ?", f"{rien}{quand} {carte}"))

    semaine = []
    for z in especes:
        r = (resumes.get(z["code"]) or [])[:len(jours)]
        if r and max(j["niveau"] for j in r) >= 3 and not z.get("par_departement"):
            kk = max(range(len(r)), key=lambda i: (r[i]["niveau"], r[i]["indice_moyen"], -i))
            semaine.append(f"{article(z['de'])} ({NIVEAUX_COURTS[r[kk]['niveau']]} {date_longue(jours[kk])})")
    saison_de = [z["de"] for z in especes if z.get("par_departement")
                 and any(j["niveau"] == 3 for j in (resumes.get(z["code"]) or [])[:len(jours)])]
    if semaine:
        reponse = f"Cette semaine, les conditions sont bonnes au moins par endroits pour {enumerer(semaine)}."
    elif any(j["niveau"] > 0 for z in especes for j in (resumes.get(z["code"]) or [])[:len(jours)]):
        reponse = "Aucune espèce suivie n'atteint de bonnes conditions cette semaine."
        if (devant := forets_devant(forets, especes, resumes)):
            pour = enumerer(list(dict.fromkeys(article(z["de"]) for _, z, _ in devant)))
            reponse = ("À l'échelle du département, aucune espèce suivie n'atteint de bonnes conditions cette semaine ; "
                       f"dans quelques forêts publiques, elles sont meilleures pour {pour}.")
    else:
        reponse = "Toutes les espèces suivies sont hors saison cette semaine."
    if saison_de:
        reponse += f" Et c'est la période {enumerer(saison_de)} (jugée par département, pas forêt par forêt)."
    sortie.append((f"Quels champignons chercher {lieu} cette semaine ?", reponse))

    if (sx := sosies(especes, resumes)):
        sortie.append((f"Quels sont les sosies toxiques des champignons à chercher {lieu} ?",
                       " ".join(f"{_majuscule(article(x['de']))} : {t}" for x, t in sx) + " " + RAPPEL_SOSIES))

    sortie.append((f"A-t-on le droit de ramasser des champignons {lieu} ?",
                   f"Oui en forêt publique, jusqu'à 5{NBSP}litres, sauf règle locale plus stricte (article R163-5 du Code "
                   "forestier) ; en forêt privée, il faut l'accord du propriétaire. Sans autorisation, c'est une "
                   f"contravention sous 10{NBSP}litres, un délit au-delà. Beaucoup de préfectures limitent la cueillette "
                   "par arrêté : renseignez-vous en mairie ou auprès de l'ONF."))
    return sortie


def page_departement(dep: dict, especes: list[dict], resumes: dict, jours: list[date], genere_le: str,
                     voisins: list[tuple[dict, dict]] | None = None, forets: list[dict] | None = None,
                     figure: dict | None = None) -> str:
    """`dep` : {code, nom} ; `especes` : règles (code, nom, de, latin, habituel) ; `resumes` : par
    espèce, un résumé par jour (`export_france.faits` + `redaction.rediger`) ; `jours` : les dates ;
    `voisins` : les départements qui le touchent, avec leurs résumés ; `forets` : ses forêts
    publiques nommées, avec leur verdict par espèce et par jour (`export_france.verdict_foret`) ;
    `figure` : sa petite carte (`figures.ecrire`)."""
    code, nom = dep["code"], dep["nom"]
    lieu = dans(code, nom)
    chemin = chemin_departement(code, nom)
    R = "../../"                                   # la page est dans departements/<nom>/
    carte = lien_carte(R, code)
    titre = titre_page(code, nom)
    grandes = sorted(forets or [], key=lambda f: -f["ha"])
    prochaines = prochaines_saisons(dep, especes, resumes, jours)
    description = description_page(lieu, especes, resumes, jours, grandes, prochaines)
    qr = questions(dep, especes, resumes, jours, genere_le, forets)
    web = page_web(titre, chemin, genere_le, description)
    if grandes:
        web["mentions"] = [{"@type": "Place", "name": f["nom"]} for f in grandes[:FORETS_MAX]]
    haut = tete(titre, description, R, chemin, image=image_partage(code, genere_le),
                ld=[web, fil_ariane([("./", NOM), (f"{DOSSIER}/", "Départements"), (chemin, nom)]), faq(qr)])
    phrases = synthese(especes, resumes, jours, forets)
    voir = ' <a href="#forets">Les voir</a>.' if len(forets_devant(forets, especes, resumes)) > 1 else ""
    rien_aujourdhui = all(_niveau(resumes, x["code"], 0) in (0, 1, None) for x in especes)
    a_venir = []
    if prochaines and rien_aujourdhui:
        typique = lien_carte(R, code, prochaines[0][0]["code"], f"typique-{prochaines[0][1].month}")
        a_venir = [f'  <p>{e(phrase_prochaines(prochaines))} <a href="{typique}">La saison typique {e(prochaines[0][0]["de"])} sur la carte</a>.</p>']
    lignes = ['  <header class="dep-tete">', "  <div>",
              f'  <p class="fil"><a href="../">Départements</a> › {e(nom)}</p>',
              f"  <h1>Où trouver des champignons {e(lieu)} cette semaine</h1>",
              f'  <p class="reponse">{e(phrases[0])}{voir}</p>']
    # Les espèces hors saison : plus bas, avec celles qui n'ont aucun jour favorable.
    lignes += [f"  <p>{e(p)}</p>" for p in phrases[1:] if not p.startswith("Hors saison")] + a_venir
    lignes += [f'  <p class="actions"><a class="bouton principal" href="{carte}">Voir sur la carte</a>{PARTAGER}</p>',
               f'  <p class="muet"{calcule_pour(jours)}>Calculé le {instant_paris(genere_le)}.</p>', "  </div>"]
    lignes += figure_departement(dep, figure, especes, genere_le, R) + ["  </header>"]

    # La semaine, quand il s'y passe quelque chose : les espèces en saison un jour au moins. Sinon une phrase
    # suffit, et l'année prend la place.
    rien, hors, absentes, detail = [], [], [], []
    for x in especes:
        jours_x = resumes.get(x["code"]) or []
        lien_x = f'<a href="{R}{chemin_espece(x["code"])}">{e(article(x["de"]))}</a>'
        if not jours_x:
            absentes.append(lien_x)
        elif all(r["niveau"] == 0 for r in jours_x):
            hors.append(lien_x)
        elif max(r["niveau"] for r in jours_x) <= 1:
            rien.append(lien_x)
        else:
            detail.append(x)
    if detail:
        colonnes = "".join(f'<th scope="col"{classe_jour(d, k)}>{JOURS_COURTS[d.weekday()]}<br>{d.day}</th>'
                           for k, d in enumerate(jours))
        corps = []
        for x in especes:
            jours_x = resumes.get(x["code"]) or []
            if not any(r["niveau"] for r in jours_x):
                continue
            cases = []
            for k, d in enumerate(jours):
                r = jours_x[k] if k < len(jours_x) else None
                n = r["niveau"] if r else None
                texte = f"{x['nom']}, {date_longue(d)} : {r['verdict'].lower() if r else 'rien de calculé ici'}"
                lien = lien_carte(R, code, x["code"], d.isoformat())
                cases.append(f'<td><a class="niveau n{"x" if n is None else n}" href="{lien}" title="{e(texte)}" '
                             f'aria-label="{e(texte)}">{"–" if n == 0 else ""}</a></td>')
            corps.append(f'<tr><th scope="row">{nom_espece(x, R, "")}</th>{"".join(cases)}</tr>')
        lignes += ["  <h2>La semaine, espèce par espèce</h2>",
                   '  <div class="tableau-semaine"><table class="semaine">',
                   f"  <thead><tr>{COIN}{colonnes}</tr></thead>",
                   f"  <tbody>{''.join(corps)}</tbody>",
                   "  </table></div>", LEGENDE,
                   '  <p class="muet">Un clic ouvre ce jour sur la carte.</p>', '  <ul class="ou">']
        for x in detail:
            jours_x = resumes[x["code"]]
            r0 = jours_x[0]
            k = max(range(len(jours_x)), key=lambda k: (jours_x[k]["niveau"], jours_x[k]["indice_moyen"], -k))
            # Le meilleur jour, seulement s'il n'est pas aujourd'hui.
            mieux = (f" Meilleur jour : {date_longue(jours[k])} ({court(x, jours_x[k])})."
                     if k > 0 and jours_x[k]["niveau"] > r0["niveau"] else "")
            lignes += [f"    <li>{nom_espece(x, R, x['latin'])}<div>",
                       f"  <p><strong>Aujourd'hui : {e(r0['verdict'])}.</strong> {e(' '.join(r0['phrases']))}{e(mieux)}</p>"]
            if x.get("par_departement"):
                lignes.append(f'  <p class="muet">{e(x["par_departement"])}</p>')
            if r0["niveau"] >= 2 and r0["communes"]:
                lignes.append("  <p>Communes les mieux placées : "
                              f"{e(enumerer([c['nom'] for c in r0['communes'][:4]]))}.</p>")
            lignes.append("  </div></li>")
        lignes.append("  </ul>")
    for liste, quoi in ((rien, "Aucun jour favorable cette semaine"), (hors, "Hors saison toute la semaine"),
                        (absentes, "Pas de forêt ni de pré calculé ici")):
        if liste:
            lignes.append(f'  <p class="muet">{quoi} : {enumerer(liste)}.</p>')
    if prochaines and not a_venir:
        lignes.append(f'  <p class="muet">{e(phrase_prochaines(prochaines))}</p>')
    if detail and (cles := chiffres(especes, resumes, jours, forets)):
        lignes += a_cote("En chiffres", ['  <dl class="reperes">'] + [
            f"    <div><dt>{e(t)}</dt><dd><strong>{e(v)}</strong>, {e(p)}</dd></div>" for t, v, p in cles] + ["  </dl>"])

    # L'année : chaque espèce calculée ici, sans celle de montagne là où il n'y en a pas.
    lat = dep["centre"][0] if "centre" in dep else E.LATITUDE_REF
    annee = [x for x in especes if x.get("saison") and (r := resumes.get(x["code"]))
             and assez_haut(E.PAR_CODE[x["code"]], lat, r[0])]
    if annee:
        lignes += [f"  <h2>L'année {e(lieu)}</h2>"] + rangs_saison(ordre_annee(annee), jours[0].month, R)
        lignes.append('  <p class="muet">Dates au centre de la France ; au sud, plus tôt au printemps et plus tard à '
                      "l'automne.</p>")
    # La lettre de la pousse : « prévenez-moi » quand rien ne pousse, la lettre du jeudi sinon.
    if rien_aujourdhui:
        lignes += formulaire_lettre(f"Prévenez-moi quand ça repousse {lieu}",
                                    f"Un e-mail quand une espèce revient {lieu}, puis chaque jeudi en saison : "
                                    "le week-end espèce par espèce et les forêts publiques les mieux placées.", code, racine=R)
    else:
        lignes += formulaire_lettre(f"Le week-end {lieu}, chaque jeudi",
                                    "Un e-mail le jeudi en saison : le week-end espèce par espèce et les forêts "
                                    "publiques les mieux placées.", code, racine=R)

    # Les sosies des espèces détaillées plus haut, tirés de leurs fiches.
    if (sx := sosies(especes, resumes)):
        lignes += a_cote("Attention aux sosies", [
            f'  <p><strong><a href="{R}{chemin_espece(x["code"])}">{e(x["nom"])}</a>.</strong> {e(t)}</p>'
            for x, t in sx], note=f"<strong>Ces lignes aident à chercher, jamais à identifier.</strong> {e(RAPPEL_SOSIES)}",
            classe="prudence")

    # Le portrait du département (`terroirs.py`, dix départements), puis les forêts publiques, après
    # les champignons de la semaine (demandes du 2026-11-14).
    if (t := TERROIRS.get(code)):
        lignes += a_cote(f"Les champignons {lieu} : forêts, espèces, saisons", [
            "  <h3>Les forêts</h3>", f"  <p>{e(t.forets)}</p>",
            "  <h3>Les espèces</h3>", f"  <p>{e(t.especes)}</p>",
            "  <h3>Où chercher</h3>", f"  <p>{e(t.ou)}</p>",
            "  <h3>Bon à savoir</h3>", f"  <p>{e(t.savoir)} La cueillette peut aussi être encadrée par "
            f'arrêté préfectoral ou municipal : renseignez-vous en mairie (<a href="{R}avant-de-partir.html">'
            "avant de partir</a>).</p>"])
    lignes += section_forets(forets or [], especes, jours, lieu)

    lignes += a_cote("Questions fréquentes", [l for q, r in qr for l in (f"  <h3>{e(q)}</h3>", f"  <p>{e(r)}</p>")],
                     classe="faq")

    if voisins:
        vus = ['  <ul class="voisins">']
        for d, r in voisins:
            y = meilleure_espece(especes, r)
            n = r[y["code"]][0]["niveau"] if y else 0
            etat = f" : {mot(y, n)} pour {article(y['de'])}" if n >= 2 else ""
            vus.append(f'    <li><a href="../{slug(d["nom"])}/">{e(d["nom"])} ({d["code"]})</a>{e(etat)}</li>')
        lignes += a_cote("À côté", vus + ["  </ul>"])
    lignes += bloc_sortie(code)
    lignes.append(f'  <p class="muet sources">{sources(R, bool(grandes))}</p>')
    return haut + "\n".join(lignes) + "\n" + pied(R)


def sources(R: str, avec_forets: bool) -> str:
    """Une phrase de sources en bas de page (HTML) : d'où viennent les données, avec renvoi vers les
    licences (`a-propos.html`) et le calcul (`methode.html`), qui l'expliquent une fois."""
    foret = ", forêts publiques d'après l'ONF" if avec_forets else ""
    return (f"Sources : BD Forêt (IGN), lithologie (BRGM), météo Open-Meteo{foret}. "
            f'<a href="{R}a-propos.html">Licences</a> · <a href="{R}methode.html">Méthode</a>.')


def page_index(departements: list[dict], especes: list[dict], resumes: dict, jours: list[date],
               genere_le: str, contours: dict | None = None) -> str:
    """La carte des départements : l'espèce la mieux placée aujourd'hui d'abord (lisible sans
    JavaScript) ; avec, le choix de l'espèce et du jour repeint la carte et le classement."""
    haut = tete("Champignons par département : conditions de la semaine",
                "Les conditions de pousse des champignons dans chaque département de France "
                "métropolitaine, espèce par espèce, pour aujourd'hui et les sept jours suivants.",
                "../", f"{DOSSIER}/", image=image_partage("france", genere_le),
                ld=[fil_ariane([("./", NOM), (f"{DOSSIER}/", "Départements")])])
    par_numero = sorted(departements, key=lambda d: cle_departement(d["code"]))
    R_CARTE = "../carte/#autour"
    nat = national(especes, departements, resumes, len(jours))
    ordre = ordre_saison(especes, nat)
    defaut = ordre[0]

    def niveau(code, esp, k):
        n = _niveau(resumes.get(code, {}), esp, k)
        return "x" if n is None else str(n)

    lignes = bandeau("Champignons par département", [
        '  <p class="reponse">Choisissez une espèce et un jour ; un clic sur un département ouvre sa '
        "semaine.</p>",

        f'  <p class="muet"{calcule_pour(jours)}>Calculé le {instant_paris(genere_le)}.</p>'])
    # Aller à son département sans chercher dans la liste (caché sans JavaScript ; pages.js y remet le dernier choisi).
    lignes += ['  <p class="aller-dep" data-aller-dep hidden><label>Mon département <select>',
               '    <option value="">Choisir…</option>']
    lignes += [f'    <option value="{slug(d["nom"])}/" data-dep="{d["code"]}">{d["code"]} – {e(d["nom"])}</option>'
               for d in par_numero]
    lignes += [f'  </select></label> <a href="{R_CARTE}">La carte autour de moi</a></p>']
    if contours:
        # Les choix (cachés sans JavaScript : la carte montre alors l'espèce du moment, aujourd'hui).
        boutons = "".join(
            f'<button type="button" class="espece-dep{" hors" if meilleur_niveau(nat[x["code"]][0]) in (0, None) else ""}" '
            f'data-espece="{x["code"]}" aria-pressed="{str(x is defaut).lower()}">{icone("../", x["code"], 30)}'
            f'<span>{e(x["nom"])}</span></button>' for x in ordre)
        jours_boutons = "".join(
            f'<button type="button" data-jour="{k}" aria-pressed="{str(k == 0).lower()}">'
            f'{"Aujourd’hui" if k == 0 else "Demain" if k == 1 else f"{JOURS_COURTS[d.weekday()]} {d.day}"}</button>'
            for k, d in enumerate(jours))
        chemins = "\n".join(
            f'    <a href="{slug(d["nom"])}/" data-dep="{d["code"]}"><path class="n{niveau(d["code"], defaut["code"], 0)}" '
            f'd="{contours["traces"][d["code"]]}"><title>{e(d["nom"])} : '
            f'{e((mot(defaut, int(n)) if defaut.get("par_departement") else NIVEAUX.get(int(n), "")) if (n := niveau(d["code"], defaut["code"], 0)) != "x" else "rien de calculé")}'
            f"</title></path></a>"
            for d in par_numero if d["code"] in contours["traces"])
        donnees = {
            "defaut": defaut["code"],
            "ordre": [d["code"] for d in par_numero if d["code"] in contours["traces"]],
            "noms": {d["code"]: d["nom"] for d in par_numero},
            "pages": {d["code"]: f"{slug(d['nom'])}/" for d in par_numero},
            "especes": {x["code"]: {"nom": x["nom"], "de": x["de"],
                                    **({"mots": COURTS_PERIODE} if x.get("par_departement") else {}),
                                    "niveaux": ["".join(niveau(c, x["code"], k) for c in
                                                        [d["code"] for d in par_numero if d["code"] in contours["traces"]])
                                                for k in range(len(jours))],
                                    "tete": [[nat[x["code"]][k][4], nat[x["code"]][k][3]] for k in range(len(jours))]}
                        for x in especes},
            "jours": [date_longue(d) for d in jours],
        }
        lignes += ['  <div class="choix-carte" data-carte-deps hidden>',
                   f'  <div class="onglets-page especes-dep" role="group" aria-label="Espèce">{boutons}</div>',
                   f'  <div class="jours-dep" role="group" aria-label="Jour">{jours_boutons}</div>',
                   "  </div>",
                   '  <div class="carte-deps-bloc">',
                   f'  <figure class="carte-deps"><svg{_calme(donnees["especes"][defaut["code"]]["niveaux"][0])} '
                   f'viewBox="0 0 {contours["largeur"]} {contours["hauteur"]}" '
                   f'role="group" aria-label="Carte des départements : {e(defaut["nom"])}, aujourd\'hui">',
                   chemins,
                   "  </svg></figure>",
                   '  <div class="carte-deps-cote">',
                   f'  <h2 id="titre-carte-deps">{e(defaut["nom"])}, {e(date_longue(jours[0]))}</h2>',
                   LEGENDE,
                   '  <div id="classement-deps">']
        lignes += _classement(defaut, nat[defaut["code"]][0], {d["code"]: d["nom"] for d in par_numero})
        lignes += ["  </div>",
                   '  <p class="muet au-survol">Au survol, le verdict de chaque département.</p>',
                   "  </div>",
                   "  </div>",
                   f'  <script type="application/json" id="niveaux-deps">{json.dumps(donnees, ensure_ascii=False)}</script>']

    # La liste par numéro : l'espèce la mieux placée de chaque département aujourd'hui.
    lignes += ["  <h2>Tous les départements, par numéro</h2>", '  <ul class="departements">']
    for d in par_numero:
        r = resumes.get(d["code"], {})
        meilleur = max((_niveau(r, x["code"], 0) or 0 for x in especes), default=0)
        if meilleur >= 2:
            quoi = [x["nom"].lower() for x in especes if _niveau(r, x["code"], 0) == meilleur]
            seule = all(x.get("par_departement") for x in especes if x["nom"].lower() in quoi)
            etat = f"{COURTS_PERIODE[3] if seule else NIVEAUX_COURTS[meilleur]} : {enumerer(quoi)}"
        else:
            etat = ""
        lignes.append(f'    <li><a href="{slug(d["nom"])}/"><b>{d["code"]}</b> {e(d["nom"])}'
                      + (f'<span class="cl">{e(etat)}</span>' if etat else "") + "</a></li>")
    lignes += ["  </ul>"]
    return haut + "\n".join(lignes) + "\n" + pied("../")


def _calme(niveaux: str) -> str:
    """La classe qui fond les deux gris de la carte des départements un jour sans rien (`partage.gris_fondus`)."""
    juges = [n for n in niveaux if n != "x"]
    calme = "0" in juges and "1" in juges and sum(n > "1" for n in juges) < len(juges) * 0.05
    return ' class="calme"' if calme else ""


def _classement(x: dict, jour: dict, noms: dict) -> list[str]:
    """Les départements aux bonnes conditions, puis par endroits, ceux qui ont le plus de forêt
    favorable d'abord (`pages.national`) ; la même liste que repeint pages.js."""
    lignes = []
    for n, quoi in ((4, "Conditions favorables"), (3, "C'est la période" if x.get("par_departement") else "Par endroits")):
        if jour[n]:
            lignes.append(f"  <p><strong>{quoi}</strong> ({len(jour[n])}) : "
                          + ", ".join(f'<a href="{slug(noms.get(c, c))}/">{e(noms.get(c, c))}</a>' for c in jour[n]) + ".</p>")
    if not jour[4] and not jour[3]:
        lignes.append(f"  <p>Aucun département aux bonnes conditions pour {e(article(x['de']))} ce jour-là.</p>")
    return lignes


def ecrire(site: Path, departements: list[dict], especes: list[dict], resumes: dict,
           jours: list[date], genere_le: str, forets: dict[str, list[dict]] | None = None,
           figures: dict[str, dict] | None = None) -> list[str]:
    """Écrit les pages ; rend leurs chemins depuis la racine, pour le plan du site."""
    dossier = site / DOSSIER
    dossier.mkdir(parents=True, exist_ok=True)
    contours = charger_contours()
    adjacents = voisins_de(contours["traces"]) if contours else {}
    par_code = {d["code"]: d for d in departements}
    for d in departements:
        proches = [(par_code[c], resumes.get(c, {})) for c in adjacents.get(d["code"], []) if c in par_code]
        chemin = chemin_departement(d["code"], d["nom"])
        (site / chemin).mkdir(parents=True, exist_ok=True)
        (site / chemin / "index.html").write_text(
            page_departement(d, especes, resumes.get(d["code"], {}), jours, genere_le, proches,
                             (forets or {}).get(d["code"]), (figures or {}).get(d["code"])), encoding="utf-8")
        # L'ancienne adresse (avant le 2026-11-07) renvoie à la nouvelle.
        (dossier / f"{d['code']}.html").write_text(
            renvoi(f"{slug(d['nom'])}/", chemin, f"Champignons {dans(d['code'], d['nom'])}"), encoding="utf-8")
    (dossier / "index.html").write_text(page_index(departements, especes, resumes, jours, genere_le,
                                                   contours), encoding="utf-8")
    return [f"{DOSSIER}/"] + [chemin_departement(d["code"], d["nom"]) for d in departements]
