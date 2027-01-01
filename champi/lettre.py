"""La lettre de la pousse : l'e-mail du jeudi, pour le week-end (2026-12-20).

Les abonnés viennent du formulaire du site (`pages.formulaire_lettre`) et vivent chez Brevo, dans une
liste (`LETTRE_LISTE`) : e-mail, départements (`DEPARTEMENT`, codes joints par des virgules), espèce
attendue (`ESPECE`, depuis une fiche). Le jeudi de la carte, après sa publication, ce module lit la
carte EN LIGNE (`data/carte.json`, `data/resumes/<département>.json`), écrit un e-mail par groupe
d'abonnés aux mêmes choix, et l'envoie par l'API transactionnelle de Brevo. Un abonné dont aucun
département n'a d'espèce « par endroits » ou mieux samedi ou dimanche ne reçoit rien : pas d'e-mail
pour dire que rien ne pousse.

    python3 -m champi.lettre quand      # écrit a_faire=oui|non, essai=oui|non, semaine=AAAA-Sss
    python3 -m champi.lettre envoyer    # l'envoi du jeudi (ou l'essai : à l'adresse du compte Brevo)
    python3 -m champi.lettre alertes    # les alertes, n'importe quel jour, à qui les a demandées

Les alertes (2026-12-26) : l'attribut `ALERTE` d'un contact (« 3 », « 4 » ou « 4:cepe,girolle » : le
verdict à partir duquel écrire, et les espèces, toutes par défaut). Un e-mail quand, dans l'un de ses
départements, une de ces espèces ATTEINT ce verdict aujourd'hui (`alertes_a_envoyer`).

Un service muet n'annule pas la lettre (2026-12-22) : chaque appel réessaie (`ATTENTES`), et ce qui est
parti est retenu aussitôt (`SERVIS`, les identifiants Brevo). Le départ suivant du workflow, vendredi
compris, ne reprend que les autres ; quand tout est parti (`ENVOYEE`), il n'y a plus rien à faire.

Secret `BREVO_CLE` (créé par l'utilisateur, jamais dans git) ; variables `LETTRE_LISTE` (numéro de
la liste), `LETTRE_DESINSCRIPTION` (page de désinscription Brevo), `LETTRE_EXPEDITEUR`. Sans clé ou
sans liste, rien ne part. Le journal ne montre jamais une adresse : le dépôt est public.
Bibliothèque standard seulement.
"""
from __future__ import annotations

import html
import http.client
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from . import especes as E
from .redaction import dans, mot
from .config import ADRESSE, GRATUIT_DETAIL, USER_AGENT
from .portraits import PORTRAITS
from .publication import PARIS, jour_de_la_carte

API = "https://api.brevo.com/v3/"
SEUIL = 3                     # « par endroits » : le verdict à partir duquel on écrit
PAR_ENVOI = 1000              # destinataires par appel (limite de Brevo)
JOURS_ENVOI = (3, 4)          # le jeudi ; le vendredi, seulement ce que le jeudi a laissé en plan
DE_JOUR = range(7, 22)        # les heures (Paris) où l'on écrit : la carte sort souvent la nuit, pas la lettre
ATTENTES = (5, 30, 120, 300)  # secondes avant chaque nouvel essai, quand un service ne répond pas
# Ce qui est déjà parti : des identifiants Brevo, gardés par le cache d'Actions, jamais dans git.
SERVIS = Path(".lettre/servis.txt")             # les abonnés servis cette semaine
ENVOYEE = Path(".lettre/envoyee")               # la lettre de la semaine est partie à tous
ACCUEILLIS = Path(".bienvenue/accueillis.txt")  # les abonnés qui ont eu leur lettre de bienvenue
ALERTES = Path(".alertes/etat.json")            # ce que chacun a déjà reçu en alerte
SEUILS_ALERTE = (3, 4)        # « par endroits », « favorable »
ECART_ALERTE = 3              # jours au moins entre deux alertes à la même personne
REARMEMENT = 7                # jours passés sous le seuil avant qu'un retour soit annoncé à nouveau
ALERTES_PAR_JOUR = 200        # sous les 300 e-mails par jour de Brevo gratuit, qui servent aussi à la bienvenue
NIVEAUX = ["hors saison", "défavorable", "possible", "par endroits", "favorable"]
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
NOM = "Champimétéo"
# La frise des 7 jours sous chaque département (2026-12-20) : False la retire de la lettre.
FRISE = True
JOURS_FRISE = 7
# Couleurs des verdicts, celles des images de partage (`partage.NIVEAUX_COULEURS`, test).
COULEURS = ["#f3f1ec", "#dcd6cb", "#f2a65a", "#d9662b", "#9c3510"]
INITIALES = ["lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim."]


# --- Le contenu (testable sans réseau) ----------------------------------------------------------

def jours_du_week_end(jours: list[str]) -> list[int]:
    """Les rangs du samedi et du dimanche qui viennent dans les jours de la carte (dates ISO)."""
    jours_ = [date.fromisoformat(j) for j in jours]
    for k, d in enumerate(jours_):          # le premier samedi et son dimanche, s'il est dans la carte
        if d.weekday() == 5:
            return [k, k + 1] if k + 1 < len(jours_) else [k]
    return [0] if jours_ and jours_[0].weekday() == 6 else []


def choix_abonne(attributs: dict) -> tuple[tuple[str, ...], str]:
    """(départements, espèce) d'un abonné, d'après ses attributs Brevo."""
    deps = tuple(dict.fromkeys(c.strip().upper() for c in str(attributs.get("DEPARTEMENT") or "").split(",")
                               if c.strip()))
    return deps, str(attributs.get("ESPECE") or "").strip()


def _regle(code: str) -> dict:
    """Ce que `redaction.mot` lit d'une espèce : si elle est jugée par département."""
    return {"par_departement": next((x.par_departement for x in E.ESPECES if x.code == code), "")}


def ce_week_end(resume: dict, rangs: list[int], espece: str = "") -> list[tuple[str, list[int]]]:
    """Les espèces d'un département « par endroits » ou mieux un jour du week-end, avec leurs verdicts
    de ces jours ; la mieux placée d'abord. Seulement `espece` si l'abonné en a choisi une."""
    lignes = []
    for code, jours in resume.items():
        if espece and code != espece:
            continue
        niveaux = [int(jours[k].get("niveau", 0)) for k in rangs if k < len(jours)]
        if niveaux and max(niveaux) >= SEUIL:
            lignes.append((code, niveaux))
    return sorted(lignes, key=lambda t: (-max(t[1]), -sum(t[1]), t[0]))


def _verdicts(niveaux: list[int], noms_jours: list[str], code: str = "") -> str:
    x = _regle(code)
    if len(set(niveaux)) == 1:
        return f"{mot(x, niveaux[0])} samedi et dimanche" if len(niveaux) == 2 else mot(x, niveaux[0])
    return ", ".join(f"{mot(x, n)} {j}" for n, j in zip(niveaux, noms_jours))


TRAIT = "#c8ccb8"          # --trait de style.css : le bord des cases vides


def _case(v: int, largeur: int = 34, titre: str = "") -> str:
    """Une case du jour, comme `.semaine .niveau` du site : arrondie, bordée ; colorée au verdict dès
    « possible », vide si défavorable, un tiret hors saison."""
    plein = v >= 2
    return (f'<td title="{titre or NIVEAUX[v]}" style="padding:0"><div style="width:{largeur}px;height:24px;border-radius:5px;'
            f'border:1px solid {COULEURS[v] if plein else TRAIT};background:{COULEURS[v] if plein else "transparent"};'
            f'font:13px/24px {TEXTE};color:{GRIS};text-align:center">{"" if v else "–"}</div></td>')


def frise(resume: dict, codes: list[str], especes: dict, jours: list[str], legende: bool = True) -> str:
    """La semaine en tableau, au format du site (`.semaine` : cases arrondies, dates, week-end souligné
    à l'accent) : une ligne par espèce, une case par jour au verdict du département. Des cellules de
    tableau, que toutes les messageries affichent, pas d'image. `legende` : la légende des couleurs
    (une fois par lettre, sous la première frise)."""
    n = min(JOURS_FRISE, len(jours))
    dates = [date.fromisoformat(j) for j in jours[:n]]
    tete = "".join(
        f'<th style="font:{"600 " if d.weekday() >= 5 else "400 "}12px/1.15 {TEXTE};color:{ENCRE if d.weekday() >= 5 else GRIS};'
        f'text-align:center;padding:0 0 3px;{f"border-bottom:2px solid {VERT}" if d.weekday() >= 5 else ""}">'
        f'{INITIALES[d.weekday()]}<br>{d.day}</th>' for d in dates)
    lignes = []
    for x in codes:
        regle = _regle(x)
        cases = "".join(_case(v, titre=mot(regle, v)) for v in
                        (int(resume[x][k].get("niveau", 0)) if k < len(resume[x]) else 0 for k in range(n)))
        lignes.append(f'<tr><td style="font:13px/1.15 {TEXTE};color:#4b5361;padding:0 6px 0 0">'
                      f'{html.escape(especes.get(x, x))}</td>{cases}</tr>')
    pastille = lambda v: (f'<span style="display:inline-block;width:18px;height:11px;border-radius:3px;vertical-align:-1px;'
                          f'border:1px solid {COULEURS[v] if v >= 2 else TRAIT};background:{COULEURS[v] if v >= 2 else "transparent"};'
                          f'margin:0 4px 0 0"></span>')
    item = lambda contenu: f'<span style="white-space:nowrap;margin-right:12px">{contenu}</span> '
    texte_legende = ("".join(item(f'{pastille(v)}{NIVEAUX[v]}') for v in (4, 3, 2)) + item(f'{pastille(1)}défavorable')
               + item("– hors saison")
               # La morille n'a que deux couleurs : la période, ou pas.
               + (item(f'{pastille(3)}c’est la période (morille)') if any(_regle(x)["par_departement"] for x in codes)
                  else ""))
    return (f'<table role="presentation" cellpadding="0" cellspacing="3" style="border-collapse:separate;margin:.4em 0 0 -3px">'
            f'<tr><td></td>{tete}</tr>{"".join(lignes)}</table>'
            + (f'<p style="font:12px/1.9 {TEXTE};color:{GRIS};margin:2px 0 .4em">{texte_legende}</p>' if legende else ""))


# --- Les alertes (testables sans réseau) ---------------------------------------------------------

def choix_alerte(attributs: dict) -> tuple[int, tuple[str, ...]] | None:
    """(seuil, espèces) d'après l'attribut `ALERTE`, ou None sans alerte. Aucune espèce : toutes."""
    seuil, _, codes = str(attributs.get("ALERTE") or "").partition(":")
    if seuil.strip() not in {str(s) for s in SEUILS_ALERTE}:
        return None
    connus = {x.code for x in E.ESPECES}
    return int(seuil), tuple(sorted({c.strip() for c in codes.split(",")} & connus))


def au_seuil(resumes: dict[str, dict], deps, seuil: int, especes: tuple[str, ...], rang: int = 0) -> dict[str, int]:
    """{« département/espèce » : verdict} de ce qui atteint `seuil` ce jour-là. Une espèce jugée par
    département (la morille) n'a qu'un cran, « c'est la période » : il vaut pour les deux seuils."""
    trouve = {}
    for d in deps:
        for x, jours in resumes.get(d, {}).items():
            if especes and x not in especes:
                continue
            n = int(jours[rang].get("niveau", 0)) if rang < len(jours) else 0
            if n >= (SEUIL if _regle(x)["par_departement"] else seuil):
                trouve[f"{d}/{x}"] = n
    return trouve


def alertes_a_envoyer(contacts: list[dict], resumes: dict[str, dict], jour: date, etat: dict,
                      quota: int = ALERTES_PAR_JOUR) -> dict[tuple, list[dict]]:
    """Les abonnés à alerter, réunis par même e-mail : {(nouveautés,): contacts}, où les nouveautés sont
    des couples (« département/espèce », verdict), et le seuil demandé : {(nouveautés, seuil): contacts}. Est nouveau ce qui atteint le seuil sans l'avoir
    atteint, pour cet abonné, depuis `REARMEMENT` jours. Met à jour dans `etat` ce qui reste au seuil ; les
    nouveautés ne sont retenues qu'une fois l'e-mail parti (`retenir_alertes`) : ce qui attend (`ECART_ALERTE`,
    quota du jour) reviendra. Les moins récemment servis d'abord."""
    abonnes_ = etat.setdefault("abonnes", {})
    dus = []
    for c in contacts:
        attributs = c.get("attributes", {})
        choix, deps = choix_alerte(attributs), choix_abonne(attributs)[0]
        if not choix or not deps:
            continue
        memoire = abonnes_.setdefault(str(c["id"]), {})
        vu = {k: v for k, v in memoire.get("vu", {}).items() if (jour - date.fromisoformat(v)).days <= REARMEMENT}
        dessus = au_seuil(resumes, deps, *choix)
        vu.update({k: jour.isoformat() for k in dessus if k in vu})
        memoire["vu"] = vu
        nouveau = tuple(sorted((k, n) for k, n in dessus.items() if k not in vu))
        dernier = memoire.get("le", "")
        if nouveau and (not dernier or (jour - date.fromisoformat(dernier)).days >= ECART_ALERTE):
            dus.append((dernier, c, nouveau))
    groupes: dict[tuple, list[dict]] = {}
    for _, c, nouveau in sorted(dus, key=lambda t: t[0])[:max(0, quota)]:
        groupes.setdefault((nouveau, choix_alerte(c["attributes"])[0]), []).append(c)
    return groupes


def retenir_alertes(etat: dict, paquet: list[dict], nouveau: tuple, jour: date) -> None:
    for c in paquet:
        memoire = etat["abonnes"].setdefault(str(c["id"]), {})
        memoire["le"] = jour.isoformat()
        memoire.setdefault("vu", {}).update({k: jour.isoformat() for k, _ in nouveau})


def marquer_annonce(contacts: list[dict], resumes: dict[str, dict], jours: list[str], etat: dict) -> None:
    """Le jeudi, pas d'alerte : la lettre part. Ce qu'elle annonce (au seuil aujourd'hui et « par endroits »
    ou mieux ce week-end) est retenu comme déjà dit."""
    rangs = jours_du_week_end(jours)
    for c in contacts:
        attributs = c.get("attributes", {})
        choix = choix_alerte(attributs)
        deps, espece = choix_abonne(attributs)
        if not choix or not deps:
            continue
        lettre = {f"{d}/{x}" for d in deps for x, _ in ce_week_end(resumes.get(d, {}), rangs, espece)}
        vu = etat.setdefault("abonnes", {}).setdefault(str(c["id"]), {}).setdefault("vu", {})
        vu.update({k: jours[0] for k in au_seuil(resumes, deps, *choix) if k in lettre})


def _titre_alerte(blocs: dict, par_code: dict, especes: dict) -> str:
    """« Cèpe favorable dans l’Ain », « Cèpe et girolle : du nouveau dans 3 de vos départements »."""
    if len(blocs) == 1:
        d = next(iter(blocs))
        ou = dans(d, par_code[d]["nom"]).replace("'", "’")
    else:
        ou = f"dans {len(blocs)} de vos départements"
    codes = list(dict.fromkeys(x for lignes in blocs.values() for x, _ in lignes))
    noms = [especes.get(x, x) for x in codes]
    if len(codes) == 1:
        x, niveaux = codes[0], {n for lignes in blocs.values() for _, n in lignes}
        if _regle(x)["par_departement"]:
            return f"{noms[0]} : {mot(_regle(x), max(niveaux))} {ou}"
        if len(niveaux) == 1:
            return f"{noms[0]} {mot(_regle(x), niveaux.pop())} {ou}"
        return f"{noms[0]} : ça pousse {ou}"
    if len(noms) > 3:
        return f"{len(noms)} champignons : du nouveau {ou}"
    liste = ", ".join([noms[0]] + [n.lower() for n in noms[1:-1]]) + " et " + noms[-1].lower()
    return f"{liste} : du nouveau {ou}"


def composer_alerte(nouveau: tuple, carte: dict, resumes: dict[str, dict], desinscription: str = "",
                    adresse: str = ADRESSE, seuil: int = SEUIL) -> dict | None:
    """L'e-mail d'alerte : le titre dit quoi et où, la phrase dessous pourquoi on écrit ; puis par département, les espèces qui viennent d'atteindre le verdict demandé, leur
    semaine, où chercher, et le bouton vers la carte."""
    especes = {x["code"]: x["nom"] for x in carte["especes"]}
    par_code = {d["code"]: d for d in carte["departements"]}
    fiches = {x.code: x for x in E.ESPECES}
    blocs: dict[str, list[tuple[str, int]]] = {}
    for cle_, n in sorted(nouveau, key=lambda t: (t[0].split("/")[0], -t[1], t[0])):
        d, x = cle_.split("/")
        if d in par_code and d in resumes:
            blocs.setdefault(d, []).append((x, n))
    if not blocs:
        return None
    titre = _titre_alerte(blocs, par_code, especes)
    sujet = titre                       # l’expéditeur dit déjà « Champimétéo »
    apercu = " · ".join(f"{par_code[c]['nom']} : " + ", ".join(f"{especes.get(x, x).lower()} {mot(_regle(x), n)}" for x, n in lignes)
                        for c, lignes in list(blocs.items())[:3])
    if all(_regle(x)["par_departement"] for lignes in blocs.values() for x, _ in lignes):
        demande = "vous avez demandé une alerte"
    else:
        demande = f"vous avez demandé à être prévenu dès «\u00a0{NIVEAUX[seuil].replace(' ', chr(160))}\u00a0»"
    chapeau = f"C’est nouveau aujourd’hui, et {demande}. Un indice, pas une promesse de récolte."
    jour = date.fromisoformat(carte["jours"][0]["date"])
    le = f"{JOURS[jour.weekday()]} {'1er' if jour.day == 1 else jour.day} {MOIS[jour.month - 1]}"
    e = html.escape
    h = _entete(sujet, apercu, f"L’alerte de la pousse · {le}", titre, chapeau, "", adresse)
    t = [f"{NOM} · alerte", "", titre, le, chapeau, ""]
    sosies: dict[str, str] = {}
    premier = True
    for c, lignes in blocs.items():
        d = par_code[c]
        page, carte_url = adresse + d.get("page", ""), f'{adresse}carte/?departement={c}'
        h.append(f'<tr><td style="padding:24px 24px 28px;border-bottom:6px solid {PAPIER}">'
                 f'<h2 style="margin:0 0 12px;font:500 26px/1.2 {TITRE}"><a href="{e(page)}" style="color:{ENCRE};text-decoration:none">'
                 f'{e(d["nom"])} <span style="color:{GRIS};font-size:18px">({e(c)})</span></a></h2>')
        t += [f"{d['nom'].upper()} ({c})", page]
        for x, n in lignes:
            nom = especes.get(x, x)
            if x in fiches and x not in sosies and sosie_a_connaitre(fiches[x].confusions):
                sosies[x] = sosie_a_connaitre(fiches[x].confusions)
            marque = (f' <span title="Sosie à connaître, en bas de l’e-mail" style="font:15px {TEXTE};color:{ROUGE}">⚠</span>'
                      if x in sosies else "")
            h.append(f'<p style="margin:0 0 8px"><a href="{e(adresse)}{e(_chemin_espece(x))}" style="font:bold 17px {TITRE};color:{ENCRE};text-decoration:none">{e(nom)}</a>{marque} '
                     f'{_pastille(n, mot(_regle(x), n))}</p>')
            t.append(f"- {nom} : {mot(_regle(x), n)}" + (" ⚠" if x in sosies else ""))
        if FRISE:
            h.append(frise(resumes[c], [x for x, _ in lignes], especes, [j["date"] for j in carte["jours"]],
                           legende=premier))
        altitude, communes = _ou_chercher(resumes[c][lignes[0][0]], 0)
        conseils = ([altitude] if altitude else []) + (
            [f"Communes les mieux placées : {', '.join(communes)}."] if communes else [])
        if conseils:
            h.append(f'<p style="margin:12px 0 0;font:14px/1.5 {TEXTE};color:{ENCRE}"><strong>Où chercher · '
                     f'{e(especes.get(lignes[0][0], lignes[0][0]))}.</strong> {e(" ".join(conseils))}</p>')
            t.append(" ".join(["Où chercher :", *conseils]))
        h.append(_bouton(carte_url, "Ouvrir la carte du département") + "</td></tr>")
        t += [f"La carte : {carte_url}", ""]
        premier = False
    h.append(f'<tr><td style="padding:14px 24px 0;font:13px/1.5 {TEXTE};color:{GRIS}"><strong>Les alertes.</strong> '
             f'{e(GRATUIT_DETAIL)}</td></tr>')
    t += [f"Les alertes. {GRATUIT_DETAIL}", ""]
    _pied(h, t, sosies, especes, desinscription, adresse)
    return {"sujet": sujet, "html": "".join(h), "texte": "\n".join(t)}


MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
        "novembre", "décembre"]


def dates_week_end(samedi: date) -> str:
    """« Samedi 17 et dimanche 18 octobre », « Samedi 31 octobre et dimanche 1er novembre »."""
    dimanche = date.fromordinal(samedi.toordinal() + 1)
    j = lambda d: "1er" if d.day == 1 else str(d.day)
    if samedi.month == dimanche.month:
        return f"Samedi {j(samedi)} et dimanche {j(dimanche)} {MOIS[samedi.month - 1]}"
    return f"Samedi {j(samedi)} {MOIS[samedi.month - 1]} et dimanche {j(dimanche)} {MOIS[dimanche.month - 1]}"


# --- La mise en page (2026-12-20 : « un truc qui pète ») ---------------------------------------
# Une lettre de messagerie, pas une page : des tableaux, des styles en ligne, 600 px au plus, des
# blocs qui passent l'un sous l'autre sur téléphone (inline-block), aucune police ni script. Les
# images (logo, dessins des espèces, carte de France) sont sur le site ; sans elles, tout se lit encore.
VERT = "#2f5d3e"
VERT_CLAIR = "#8fca9e"
BANDE_TEXTE = "#f5f6ee"     # les jetons de l'aplat (style.css : --bande-texte, --bande-texte-2, --bande-trait)
BANDE_TEXTE_2 = "#d3e2cd"
BANDE_TRAIT = "#a9b9a9"     # le filet clair sur le vert, sans transparence (messageries)
PAPIER = "#eceee2"
ENCRE = "#1d2530"
GRIS = "#6f6a5f"
TITRE = "Georgia,'Palatino Linotype',Palatino,serif"
TEXTE = "Arial,Helvetica,sans-serif"
# Aucune astuce pour une amanite (pages_especes : on n'y pousse pas un débutant).
JAMAIS_A_LA_UNE = {"oronge"}
# Le baromètre national : les espèces à « par endroits » ou mieux dans au moins un département.
BAROMETRE = True
# Les sosies : le rouge sombre des avertissements.
ROUGE = "#8a2a1c"


def _pastille(n: int, texte: str) -> str:
    fond, encre = COULEURS[n], ("#ffffff" if n >= 3 else ENCRE)
    return (f'<span style="display:inline-block;background:{fond};color:{encre};font:bold 12px {TEXTE};'
            f'padding:3px 8px;border-radius:3px;white-space:nowrap">{html.escape(texte)}</span>')


def _phrase(texte: str, n: int = 2) -> str:
    """Les `n` premières phrases d'un texte des fiches."""
    morceaux = [m for m in texte.replace(" : ", " : ").split(". ") if m]
    court = ". ".join(morceaux[:n])
    return court if court.endswith(".") else court + "."


def sosie_a_connaitre(confusions: str) -> str:
    """Le sosie principal d'une fiche (sa première phrase), rien quand la fiche dit qu'il n'y en a
    guère (« Peu de sosies… » : pied-de-mouton, trompette, sparassis, hygrophore de mars)."""
    if not confusions or re.match(r"(au printemps, )?peu de ", confusions.strip(), re.I):
        return ""
    return _phrase(confusions, 1)


def barometre(resumes: dict[str, dict], rangs: list[int]) -> dict[str, int]:
    """Par espèce, le nombre de départements « par endroits » ou mieux samedi ou dimanche."""
    comptes: dict[str, int] = {}
    for r in resumes.values():
        for x, jours in r.items():
            if any(k < len(jours) and int(jours[k].get("niveau", 0)) >= SEUIL for k in rangs):
                comptes[x] = comptes.get(x, 0) + 1
    return dict(sorted(comptes.items(), key=lambda t: (-t[1], t[0])))


def astuce_de_la_semaine(codes: list[str], samedi: date) -> tuple[str, str] | None:
    """(espèce, astuce) : les astuces des fiches (`portraits.py`) des espèces annoncées, jamais l'oronge,
    prises tour à tour selon la semaine de l'année : sans mémoire, et rarement la même deux jeudis de suite."""
    pool = [(x, a) for x in sorted(set(codes)) if x not in JAMAIS_A_LA_UNE and x in PORTRAITS
            for a in PORTRAITS[x].astuces]
    if not pool:
        return None
    a, s, _ = samedi.isocalendar()
    return pool[(a * 53 + s) * 7 % len(pool)]


def _ou_chercher(jours: list[dict], rang: int) -> tuple[str, list[str]]:
    """L'altitude conseillée (phrase des résumés) et les trois communes les mieux placées ce jour-là."""
    j = jours[rang] if rang < len(jours) else {}
    altitude = next((p for p in j.get("phrases", []) if p.startswith("Surtout")), "")
    communes = [c["nom"] for c in (j.get("communes") or [])[:3]]
    return altitude, communes


def _bouton(url: str, texte: str) -> str:
    e = html.escape
    return (f'<table role="presentation" cellpadding="0" cellspacing="0" style="margin:14px 0 4px"><tr>'
            f'<td style="background:{VERT};border-radius:3px"><a href="{e(url)}" style="display:inline-block;'
            f'padding:11px 20px;font:bold 15px {TEXTE};color:#ffffff;text-decoration:none">{e(texte)} →</a>'
            f'</td></tr></table>')


def _entete(sujet: str, apercu: str, sur_titre: str, titre: str, chapeau: str, phrase: str,
            adresse: str = ADRESSE) -> list[str]:
    """Le début de l'e-mail : l'aplat vert, comme l'en-tête du site (`pages.barre`, `pages.bandeau`) :
    la marque, un filet, le sur-titre en petites capitales, le grand titre, le chapeau, la phrase en
    italique (s'il y en a une), le bouton. `apercu` : le texte gris sous l'objet dans la boîte de réception."""
    e = html.escape
    return ['<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta name="color-scheme" content="light only"><meta name="supported-color-schemes" content="light">'
            f'<title>{e(sujet)}</title></head>'
            f'<body style="margin:0;padding:0;background:{PAPIER}">',
            f'<div style="display:none;max-height:0;overflow:hidden;opacity:0">{e(apercu)}&#8199;&#847;' + "&#8199;&#847;" * 40 + '</div>',
            f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{PAPIER}"><tr><td align="center" style="padding:16px 8px">',
            f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:600px;background:#ffffff;border:1px solid #d6d8cb">',
            f'<tr><td style="background:{VERT};padding:16px 24px 28px">'
            f'<a href="{e(adresse)}" style="text-decoration:none;color:{BANDE_TEXTE}">'
            f'<img src="{e(adresse)}img/marque-lettre.png" width="34" height="34" alt="" style="vertical-align:middle;border:0">'
            f'<span style="font:500 25px {TITRE};color:{BANDE_TEXTE};vertical-align:middle;padding-left:10px;letter-spacing:.01em">'
            f'Champi<i style="font-weight:400;color:{BANDE_TEXTE_2}">météo</i></span></a>'
            f'<div style="border-top:1px solid {BANDE_TRAIT};margin:14px 0 22px;font-size:0;line-height:0">&nbsp;</div>'
            f'<p style="margin:0;font:600 15px/1.5 {TITRE};'
            f'font-variant:small-caps;letter-spacing:.1em;color:{BANDE_TEXTE_2}">{e(sur_titre)}</p>'
            f'<h1 style="margin:8px 0 12px;font:500 36px/1.06 {TITRE};letter-spacing:-.02em;color:{BANDE_TEXTE}">{e(titre)}</h1>'
            f'<p style="margin:0 0 16px;font:17px/1.5 {TEXTE};color:{BANDE_TEXTE_2}">{e(chapeau)}</p>'
            + (f'<p style="margin:0;padding:14px 0;border-top:1px solid {BANDE_TRAIT};border-bottom:1px solid {BANDE_TRAIT};'
               f'font:italic 21px/1.35 {TITRE};color:{BANDE_TEXTE}">{e(phrase)}</p>' if phrase else "") +
            f'<table role="presentation" cellpadding="0" cellspacing="0" style="margin:20px 0 0"><tr>'
            f'<td style="background:{BANDE_TEXTE};border-radius:12px"><a href="{e(adresse)}carte/" style="display:inline-block;'
            f'padding:12px 22px;font:600 17px {TEXTE};color:{VERT};text-decoration:none">Voir la carte</a></td></tr></table>'
            f'</td></tr>']


def _pied(h: list[str], t: list[str], sosies: dict[str, str], especes: dict, desinscription: str,
          adresse: str = ADRESSE) -> None:
    """La fin de l'e-mail : les sosies à connaître (s'il y en a) dans le cadre de l'avertissement
    d'identification, puis le pied vert (désinscription)."""
    e = html.escape
    avert = ("Ne consommez jamais un champignon sans identification certaine : faites contrôler votre "
             "récolte par un pharmacien ou une société mycologique.")
    pied = "Un indice calculé chaque nuit, pas une promesse de récolte. Le site dit où chercher, jamais si votre récolte se mange."
    # Les sosies à connaître : une ligne par espèce annoncée qui en a un vrai, juste avant l'avertissement.
    encart = ""
    if sosies:
        encart = (f'<p style="margin:0 0 6px;font:600 15px {TITRE};font-variant:small-caps;letter-spacing:.1em;color:{ROUGE}">⚠ Sosies à connaître</p>'
                  + "".join(f'<p style="margin:0 0 6px;font:13px/1.45 {TEXTE};color:{ENCRE}"><strong>{e(especes.get(x, x))} :</strong> {e(texte)}</p>'
                            for x, texte in sosies.items()))
        t += ["SOSIES À CONNAÎTRE"] + [f"- {especes.get(x, x)} : {texte}" for x, texte in sosies.items()] + [""]
    h.append(f'<tr><td style="padding:16px 24px 28px"><table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
             f'<td style="border:2px solid {ENCRE};padding:10px 12px">{encart}'
             f'<p style="margin:0;font:bold 14px/1.5 {TEXTE};color:{ENCRE}">{e(avert)}</p></td></tr></table></td></tr>')
    h.append(f'<tr><td bgcolor="{VERT}" style="background:{VERT};padding:20px 24px;font:12px/1.6 {TEXTE};color:#dfe9e1">'
             f'{e(pied)}<br>Vous recevez cet e-mail parce que vous vous êtes inscrit sur '
             f'<a href="{e(adresse)}" style="color:#ffffff">champimeteo.fr</a>. Votre adresse ne sert qu’à la lettre et aux alertes, jamais vendue ni prêtée.')
    t += [avert, "", pied, "Votre adresse ne sert qu’à la lettre et aux alertes, jamais vendue ni prêtée."]
    if desinscription:
        h.append(f' <a href="{e(desinscription)}" style="color:#ffffff">Se désinscrire</a>.')
        t.append(f"Se désinscrire : {desinscription}")
    h.append("</td></tr></table></td></tr></table></body></html>")


def _resume_week_end(blocs: list, deps: tuple[str, ...], especes: dict, noms_jours: list[str]) -> str:
    """La phrase du haut de la lettre : l'espèce la mieux placée, et TOUS les départements où elle a ces
    verdicts-là (pas seulement le premier), puis ce qui reste à surveiller."""
    x, niveaux = max((ligne for _, lignes in blocs for ligne in lignes), key=lambda t: (max(t[1]), sum(t[1])))
    memes = [d for d, lignes in blocs if (x, niveaux) in lignes]
    nom, quand = especes.get(x, x), _verdicts(niveaux, noms_jours, x)
    quoi = f"{nom} : {quand}" if _regle(x)["par_departement"] else f"{nom.lower()} {quand}"
    autres = len(blocs) - len(memes)
    if len(memes) == 1:
        texte, suite = f"{memes[0]['nom']} : {quoi}", "de vos départements"
    else:
        tous = "vos " if len(memes) == len(deps) else ""
        texte = f"{quoi} dans {tous}{len(memes)} {'départements' if tous else 'de vos départements'}"
        texte, suite = texte[0].upper() + texte[1:], "département" + ("s" if autres > 1 else "")
    if autres:
        texte += f", et {autres} autre{'s' if autres > 1 else ''} {suite} à surveiller"
    return texte + "."


def composer(deps: tuple[str, ...], espece: str, carte: dict, resumes: dict[str, dict],
             desinscription: str = "", adresse: str = ADRESSE, tous: dict[str, dict] | None = None) -> dict | None:
    """L'e-mail d'un groupe d'abonnés (sujet, HTML, texte), ou None si rien n'est à annoncer.
    `tous` : les résumés de tous les départements, pour le baromètre national (absent : pas de
    baromètre). Les vignettes sont les dessins du site en PNG (`img/especes/<code>-dessin.png`) :
    aucun crédit à afficher, contrairement aux photos (CC BY)."""
    rangs = jours_du_week_end([j["date"] for j in carte["jours"]])
    if not rangs:
        return None
    noms_jours = [JOURS[date.fromisoformat(carte["jours"][k]["date"]).weekday()] for k in rangs]
    especes = {x["code"]: x["nom"] for x in carte["especes"]}
    par_code = {d["code"]: d for d in carte["departements"]}
    fiches = {x.code: x for x in E.ESPECES}
    blocs = []
    for c in deps:
        if c in par_code and c in resumes:
            lignes = ce_week_end(resumes[c], rangs, espece)
            if lignes:
                blocs.append((par_code[c], lignes))
    if not blocs:
        return None
    vues = list(dict.fromkeys(especes.get(x, x) for _, lignes in blocs for x, _ in lignes))
    premieres = ", ".join(v.lower() for v in vues[:3]) + (" et d'autres" if len(vues) > 3 else "")
    lieu = blocs[0][0]["nom"] if len(blocs) == 1 else f"{len(blocs)} de vos départements"
    sujet = f"Votre champimétéo du week-end : {premieres} ({lieu})"
    date_samedi = date.fromisoformat(carte["jours"][rangs[0]]["date"])
    meilleur = max(max(n) for _, lignes in blocs for _, n in lignes)
    accroche = ("Ça pousse !" if meilleur >= 4 else "Ça frémit par endroits.")
    chapeau = _resume_week_end(blocs, deps, especes, noms_jours)
    version = "".join(ch for ch in str(carte.get("genere_le", ""))[:16] if ch.isdigit())

    e = html.escape
    h = _entete(sujet, chapeau, f"La lettre de la pousse · {dates_week_end(date_samedi).lower()}",
                "Votre champimétéo du week-end",
                "Ce qui pousse ce week-end dans vos départements, espèce par espèce. Un indice, pas une promesse de récolte.",
                f"{accroche} {chapeau}", adresse)
    t = [f"{NOM} · la lettre de la pousse", "", "Votre champimétéo du week-end", dates_week_end(date_samedi),
         "", f"{accroche} {chapeau}", ""]

    sosies: dict[str, str] = {}        # les vrais sosies des espèces annoncées, en encart à la fin
    # Un bloc par département : les espèces en vignettes, la frise, où chercher, le bouton.
    for d, lignes in blocs:
        page = adresse + d.get("page", "")
        # En « ? », que la carte lit toujours : un e-mail n'est pas exploré par les moteurs, et son lien
        # passe par la redirection de Brevo (sur le site : `pages.lien_carte`).
        carte_url = f'{adresse}carte/?departement={d["code"]}'
        m = max(max(n) for _, n in lignes)
        # Un titre de rubrique une seule fois, au-dessus du premier département.
        rubrique = (f'<p style="margin:0 0 6px;font:600 15px {TITRE};font-variant:small-caps;letter-spacing:.1em;color:{VERT}">'
                    f'{"Votre département" if len(blocs) == 1 else "Vos départements"} ce week-end</p>' if d is blocs[0][0] else "")
        h.append(f'<tr><td style="padding:{28 if rubrique else 24}px 24px 28px;border-bottom:6px solid {PAPIER}">{rubrique}'
                 f'<h2 style="margin:0 0 12px;font:500 26px/1.2 {TITRE}"><a href="{e(page)}" style="color:{ENCRE};text-decoration:none">'
                 f'{e(d["nom"])} <span style="color:{GRIS};font-size:18px">({e(d["code"])})</span></a> {_pastille(m, mot(_regle(lignes[0][0]), m))}</h2>')
        t += [f"{d['nom'].upper()} ({d['code']})", page]
        for x, niveaux in lignes:
            nom = especes.get(x, x)
            img = (f'<img src="{e(adresse)}img/especes/{e(x)}-dessin.png" width="56" height="56" alt="" '
                   f'style="display:block;border:0;border-radius:50%">')
            if x in fiches and x not in sosies:
                sosie = sosie_a_connaitre(fiches[x].confusions)
                if sosie:
                    sosies[x] = sosie
            marque = (f' <span title="Sosie à connaître, en bas de la lettre" style="font:15px {TEXTE};color:{ROUGE}">⚠</span>'
                      if x in sosies else "")
            regle = _regle(x)
            jours_txt = " ".join(_pastille(n, f"{j[:3]}. {mot(regle, n)}") for n, j in zip(niveaux, noms_jours))
            h.append(f'<table role="presentation" cellpadding="0" cellspacing="0" style="margin:0 0 10px"><tr>'
                     f'<td style="width:64px;vertical-align:middle">{img}</td>'
                     f'<td style="vertical-align:middle"><a href="{e(adresse)}{e(_chemin_espece(x))}" style="font:bold 17px {TITRE};color:{ENCRE};text-decoration:none">{e(nom)}</a>{marque}'
                     f'<br><span style="line-height:26px">{jours_txt}</span>'
                     + (f'<br><span style="font:12px/1.5 {TEXTE};color:{GRIS}">{e(regle["par_departement"])}</span>'
                        if regle["par_departement"] else "") + '</td></tr></table>')
            t.append(f"- {nom} : {_verdicts(niveaux, noms_jours, x)}" + (" ⚠" if x in sosies else ""))
            if regle["par_departement"]:
                t.append(f"  {regle['par_departement']}")
        if FRISE:
            h.append(f'<p style="margin:14px 0 0;font:bold 12px {TEXTE};letter-spacing:.08em;text-transform:uppercase;color:{GRIS}">La semaine</p>')
            h.append(frise(resumes[d["code"]], [x for x, _ in lignes], especes, [j["date"] for j in carte["jours"]],
                           legende=d is blocs[0][0]))
        x0 = lignes[0][0]
        rang = max(rangs, key=lambda k: int(resumes[d["code"]][x0][k].get("niveau", 0)) if k < len(resumes[d["code"]][x0]) else -1)
        altitude, communes = _ou_chercher(resumes[d["code"]][x0], rang)
        conseils = []
        if altitude:
            conseils.append(f"<strong>Altitude :</strong> {e(altitude[0].lower() + altitude[1:])}")
        if communes:
            conseils.append(f"<strong>Communes les mieux placées :</strong> {e(', '.join(communes))}")
        if conseils:
            h.append(f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin:12px 0 0"><tr>'
                     f'<td style="background:#f3f5ea;border-left:3px solid {VERT};padding:10px 12px;font:14px/1.5 {TEXTE};color:{ENCRE}">'
                     f'<span style="font:bold 12px {TEXTE};letter-spacing:.08em;text-transform:uppercase;color:{VERT}">Où chercher · {e(especes.get(x0, x0))}</span><br>'
                     + "<br>".join(conseils) + "</td></tr></table>")
            t += [f"Où chercher : {altitude} " + (f"Communes les mieux placées : {', '.join(communes)}." if communes else "")]
        h.append(_bouton(carte_url, "Ouvrir la carte du département") + "</td></tr>")
        t += [f"La carte : {carte_url}", ""]

    # L'astuce de la semaine : une ligne, qui tourne d'une semaine à l'autre parmi les espèces annoncées.
    astuce = astuce_de_la_semaine([x for _, lignes in blocs for x, _ in lignes], date_samedi)
    if astuce:
        x, texte = astuce
        h.append(f'<tr><td style="padding:22px 24px;background:#f7f4ec;border-bottom:6px solid {PAPIER};font:15px/1.5 {TEXTE};color:{ENCRE}">'
                 f'<span style="font:600 15px {TITRE};font-variant:small-caps;letter-spacing:.1em;color:{VERT}">L’astuce de la semaine · '
                 f'{e(especes.get(x, x).lower())}</span><br>{e(texte)} '
                 f'<a href="{e(adresse)}{e(_chemin_espece(x))}" style="color:{VERT};font-weight:bold;white-space:nowrap">La fiche →</a></td></tr>')
        t += [f"L'astuce de la semaine ({especes.get(x, x)}) : {texte}", ""]

    # Le baromètre national : combien de départements, par espèce, et la carte de France du jour.
    comptes = barometre(tous, rangs) if (BAROMETRE and tous) else {}
    if comptes:
        total = len(carte["departements"])
        h.append(f'<tr><td style="padding:28px 24px 20px">'
                 f'<p style="margin:0 0 2px;font:11px {TEXTE};letter-spacing:.12em;text-transform:uppercase;color:{GRIS}">Le baromètre</p>'
                 f'<h2 style="margin:0 0 12px;font:500 24px/1.2 {TITRE};color:{ENCRE}">La France ce week-end</h2>'
                 f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">')
        t.append("LE BAROMÈTRE : départements « par endroits » ou mieux ce week-end")
        for code, n in list(comptes.items())[:6]:
            pc = max(2, round(100 * n / total))
            h.append(f'<tr><td style="font:14px {TEXTE};color:{ENCRE};padding:4px 10px 4px 0;white-space:nowrap;width:120px">{e(especes.get(code, code))}</td>'
                     f'<td style="padding:4px 0;width:100%"><div style="background:#f0efe8;height:14px;width:100%">'
                     f'<div style="background:{COULEURS[3]};height:14px;width:{pc}%;font-size:0;line-height:0">&nbsp;</div></div></td>'
                     f'<td style="font:bold 14px {TEXTE};color:{ENCRE};padding:4px 0 4px 10px;white-space:nowrap;text-align:right">{n} dép.</td></tr>')
            t.append(f"- {especes.get(code, code)} : {n} département{'s' if n > 1 else ''}")
        h.append(f'</table><p style="margin:6px 0 14px;font:12px {TEXTE};color:{GRIS}">Départements où l’espèce est « par endroits » ou mieux samedi ou dimanche, sur {total}.</p>'
                 f'<div style="text-align:center"><a href="{e(adresse)}carte/"><img src="{e(adresse)}data/partage/carte-france.png?v={version}" width="320" alt="La carte de France du jour" '
                 f'style="display:inline-block;width:100%;max-width:320px;height:auto;border:1px solid #d6d8cb"></a>'
                 f'<p style="margin:4px 0 0;font:12px {TEXTE};color:{GRIS}">La France aujourd’hui, toutes espèces : la meilleure de chaque forêt.</p></div>'
                 f'</td></tr>')
        t += [f"La carte : {adresse}carte/", ""]

    _pied(h, t, sosies, especes, desinscription, adresse)
    return {"sujet": sujet, "html": "".join(h), "texte": "\n".join(t)}


def _chemin_espece(code: str) -> str:
    """`especes/pied-de-mouton/` (comme `pages.chemin_espece`, sans importer les pages)."""
    return f"especes/{code.replace('_', '-')}/"


# L'essai quand rien ne pousse (2026-12-20) : la vraie mise en page, sur des verdicts INVENTÉS
# (tout le reste vient de la carte en ligne : départements, communes), objet marqué.
EXEMPLE = {"cepe": [2, 3, 4, 4, 3, 2, 2, 1], "girolle": [2, 2, 3, 3, 3, 2, 1, 1],
           "pied_de_mouton": [1, 2, 2, 3, 3, 3, 2, 2]}


def exemple(deps: tuple[str, ...], carte: dict, resumes: dict[str, dict], desinscription: str = "",
            adresse: str = ADRESSE) -> dict | None:
    """Le courriel d'essai sur des verdicts inventés, calés sur le week-end de la carte."""
    rangs = jours_du_week_end([j["date"] for j in carte["jours"]])
    if not rangs:
        return None
    decale = rangs[0] - 2                  # le samedi de l'exemple est au rang 2
    faux: dict[str, dict] = {}
    for n, (c, r) in enumerate(sorted(resumes.items())):
        faux[c] = {}
        for x, jours in r.items():
            motif = EXEMPLE.get(x, [1] * 8)
            if c not in deps:              # le reste de la France, pour le baromètre
                motif = [max(0, v - (n + len(x)) % 3) for v in motif]
            faux[c][x] = [dict(j, niveau=motif[min(max(k - decale, 0), len(motif) - 1)])
                          for k, j in enumerate(jours)]
    courriel = composer(deps, "", carte, faux, desinscription, adresse, tous=faux)
    if courriel:
        avis = ("ESSAI : rien ne pousse cette semaine, les verdicts de cet e-mail sont inventés pour montrer "
                "la mise en page. Le vrai envoi du jeudi ne part que quand ça pousse.")
        courriel["sujet"] = "[Essai, verdicts inventés] " + courriel["sujet"]
        courriel["html"] = courriel["html"].replace(
            f'<body style="margin:0;padding:0;background:{PAPIER}">',
            f'<body style="margin:0;padding:0;background:{PAPIER}"><p style="margin:0;padding:10px 16px;'
            f'background:#fff3c4;font:bold 13px {TEXTE};color:{ENCRE};text-align:center">{html.escape(avis)}</p>', 1)
        courriel["texte"] = avis + "\n\n" + courriel["texte"]
    return courriel


# --- La lettre de bienvenue (2026-12-21) ----------------------------------------------------------
# À chaque nouvel abonné, même hors saison : l'inscription confirmée, ce qui pousse déjà, et quand
# reviennent les principales espèces dans ses départements (`modele.prochaines_saisons`, la règle du
# calcul). Partie avec l'envoi de la nuit qui suit la confirmation de l'adresse.
BIENVENUE_DEPARTEMENTS = 4      # les départements détaillés ; les autres tiennent en une phrase
BIENVENUE_ESPECES = 8           # les espèces par département
BIENVENUE_JOURS = 3             # un contact créé il y a plus longtemps n'est plus « nouveau »


def retour_des_especes(dep: dict, carte: dict, resume: dict, espece: str = "") -> dict[str, tuple[int, str, int]]:
    """Par espèce, (verdict, quand, ordre) : déjà en saison cette semaine (le verdict de son meilleur
    jour, « en saison »), sinon la date de sa prochaine pleine saison (« mi-juillet ») ; `ordre` pour
    trier (en saison d'abord, puis la plus proche). `espece` : seulement celle-là (abonné depuis une fiche)."""
    from .modele import prochaines_saisons
    from .redaction import vers_date
    especes = [x for x in carte["especes"] if (not espece or x["code"] == espece) and x["code"] not in JAMAIS_A_LA_UNE]
    jours = [date.fromisoformat(j["date"]) for j in carte["jours"]][:JOURS_FRISE]
    sortie = {}
    for x in especes:
        r = resume.get(x["code"]) or []
        meilleur = max((int(j.get("niveau", 0)) for j in r[:len(jours)]), default=0)
        if meilleur > 0:
            sortie[x["code"]] = (meilleur, "en saison", -meilleur)
    for x, d in prochaines_saisons(dep, especes, resume, jours):
        sortie[x["code"]] = (0, vers_date(d), d.toordinal())
    return sortie


def _cellule(v: int, quand: str, code: str = "") -> str:
    """Une case du tableau de bienvenue : le verdict en couleur quand ça pousse, « en saison » en gris
    quand c'est la période mais rien en ce moment, sinon la date du retour."""
    e = html.escape
    if v >= 2:
        return _pastille(v, mot(_regle(code), v))
    if v == 1:
        return f'<span style="font:italic 13px {TEXTE};color:{GRIS};white-space:nowrap">en saison</span>'
    return f'<span style="font:bold 13px {TEXTE};color:{ENCRE}">{e(quand).replace("mi-", "mi&#8209;")}</span>'


def bienvenue(deps: tuple[str, ...], espece: str, carte: dict, resumes: dict[str, dict],
              desinscription: str = "", adresse: str = ADRESSE) -> dict | None:
    """L'e-mail de bienvenue d'un nouvel abonné (sujet, HTML, texte), ou None sans département connu.
    Le retour des espèces en UN tableau : une ligne par espèce, une colonne par département."""
    par_code = {d["code"]: d for d in carte["departements"]}
    connus = [par_code[c] for c in deps if c in par_code and c in resumes]
    if not connus:
        return None
    especes = {x["code"]: x["nom"] for x in carte["especes"]}
    blocs = [(d, retour_des_especes(d, carte, resumes[d["code"]], espece)) for d in connus]
    pousse = any(v >= 3 for _, r in blocs for v, _, _ in r.values())
    lieu = connus[0]["nom"] if len(connus) == 1 else f"vos {len(connus)} départements"
    sujet = f"C'est confirmé : la lettre de la pousse pour {lieu}"
    phrase = ("Ça pousse déjà par endroits chez vous : rendez-vous jeudi pour le week-end." if pousse else
              "En ce moment, c'est calme. Voici quand reviennent les champignons chez vous.")
    e = html.escape
    h = _entete(sujet, phrase, "La lettre de la pousse · bienvenue", "C'est confirmé !",
                "Chaque jeudi où ça pousse dans vos départements, vous recevrez la champimétéo du week-end. "
                "Pas de pousse, pas d'e-mail.", phrase, adresse)
    t = [f"{NOM} · la lettre de la pousse", "", "C'est confirmé !",
         "Chaque jeudi où ça pousse dans vos départements, vous recevrez la champimétéo du week-end. Pas de pousse, pas d'e-mail.",
         "", phrase, ""]
    colonnes = blocs[:BIENVENUE_DEPARTEMENTS]
    ordre: dict[str, int] = {}
    for _, r in colonnes:
        for x, (_, _, o) in r.items():
            ordre[x] = min(ordre.get(x, o), o)
    lignes = sorted(ordre, key=lambda x: ordre[x])[:BIENVENUE_ESPECES]
    h.append(f'<tr><td style="padding:28px 24px 22px;border-bottom:6px solid {PAPIER}">'
             f'<p style="margin:0 0 12px;font:600 15px {TITRE};font-variant:small-caps;letter-spacing:.1em;color:{VERT}">'
             f'Le retour des champignons</p>')
    t.append("LE RETOUR DES CHAMPIGNONS")
    if not lignes:
        h.append(f'<p style="margin:0;font:14px {TEXTE};color:{GRIS}">Rien de prévu chez vous pour l’instant.</p>')
    else:
        tete = "".join(f'<th style="font:600 12px/1.25 {TEXTE};color:{GRIS};text-align:left;padding:0 0 6px 8px;vertical-align:bottom">'
                       f'<a href="{e(adresse + d.get("page", ""))}" style="color:{GRIS};text-decoration:none">{e(d["nom"])}</a></th>'
                       for d, _ in colonnes)
        h.append(f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><th></th>{tete}</tr>')
        for x in lignes:
            cases = "".join(f'<td style="padding:6px 0 6px 8px;border-top:1px solid #e3e5d8;vertical-align:middle">'
                            + (_cellule(*r[x][:2], x) if x in r else f'<span style="color:{GRIS}">–</span>') + "</td>"
                            for _, r in colonnes)
            h.append(f'<tr><td style="padding:6px 0;border-top:1px solid #e3e5d8;vertical-align:middle">'
                     f'<table role="presentation" cellpadding="0" cellspacing="0"><tr>'
                     f'<td style="width:38px;vertical-align:middle"><img src="{e(adresse)}img/especes/{e(x)}-dessin.png" width="32" height="32" alt="" '
                     f'style="display:block;border:0;border-radius:50%"></td>'
                     f'<td style="vertical-align:middle"><a href="{e(adresse)}{e(_chemin_espece(x))}" '
                     f'style="font:bold 15px/1.2 {TITRE};color:{ENCRE};text-decoration:none">{e(especes.get(x, x))}</a></td>'
                     f'</tr></table></td>{cases}</tr>')
            valeurs = [(d["nom"], r[x]) for d, r in colonnes if x in r]
            mots = lambda v: (mot(_regle(x), v[0]) + ("" if _regle(x)["par_departement"] else " (en saison)")) if v[0] >= 2 else v[1]
            if len({mots(v) for _, v in valeurs}) == 1:
                t.append(f"- {especes.get(x, x)} : {mots(valeurs[0][1])}")
            else:
                t.append(f"- {especes.get(x, x)} : " + ", ".join(f"{n} {mots(v)}" for n, v in valeurs))
        h.append("</table>")
        for x in lignes:
            if (pourquoi := _regle(x)["par_departement"]):
                h.append(f'<p style="margin:10px 0 0;font:12px/1.5 {TEXTE};color:{GRIS}">{e(pourquoi)}</p>')
                t.append(pourquoi)
        if any(r.get(x, (0,))[0] == 1 for _, r in colonnes for x in lignes):
            h.append(f'<p style="margin:10px 0 0;font:12px/1.5 {TEXTE};color:{GRIS}">« En saison » : c’est sa période, '
                     f'mais rien ne pousse en ce moment.</p>')
            t.append("« En saison » : c'est sa période, mais rien ne pousse en ce moment.")
    h.append("</td></tr>")
    t.append("")
    reste = blocs[BIENVENUE_DEPARTEMENTS:]
    if reste:
        noms = ", ".join(d["nom"] for d, _ in reste)
        h.append(f'<tr><td style="padding:14px 24px;font:14px/1.5 {TEXTE};color:{ENCRE};border-bottom:6px solid {PAPIER}">'
                 f'Et {e(noms)} : les mêmes saisons, à quelques jours près.</td></tr>')
        t += [f"Et {noms} : les mêmes saisons, à quelques jours près.", ""]
    h.append(f'<tr><td style="padding:22px 24px;background:#f7f4ec;font:15px/1.6 {TEXTE};color:{ENCRE}">'
             f'<span style="font:600 15px {TITRE};font-variant:small-caps;letter-spacing:.1em;color:{VERT}">En attendant</span><br>'
             f'<a href="{e(adresse)}calendrier/" style="color:{VERT};font-weight:bold">Le calendrier</a> : ce qui pousse mois par mois. '
             f'<a href="{e(adresse)}especes/" style="color:{VERT};font-weight:bold">Les espèces</a> : où les chercher, leurs sosies. '
             f'<a href="{e(adresse)}avant-de-partir.html" style="color:{VERT};font-weight:bold">Avant de partir</a> : '
             f'cueillette, sécurité, centres antipoison.</td></tr>')
    t += ["EN ATTENDANT", f"Le calendrier : {adresse}calendrier/", f"Les espèces : {adresse}especes/",
          f"Avant de partir : {adresse}avant-de-partir.html", ""]
    _pied(h, t, {}, especes, desinscription, adresse)
    return {"sujet": sujet, "html": "".join(h), "texte": "\n".join(t)}


def nouveaux(contacts: list[dict], deja: set[str], maintenant, jours: int = BIENVENUE_JOURS) -> list[dict]:
    """Les contacts pas encore accueillis et créés depuis moins de `jours` jours (le premier envoi
    n'accueille donc pas des abonnés de longue date)."""
    sortie = []
    for c in contacts:
        try:
            cree = datetime.fromisoformat(str(c.get("createdAt", "")).replace("Z", "+00:00"))
        except ValueError:
            continue
        if str(c.get("id")) not in deja and maintenant - cree <= timedelta(days=jours):
            sortie.append(c)
    return sortie


# --- Brevo et le site -----------------------------------------------------------------------------

def passagere(err: Exception) -> bool:
    """Une panne qui passe (réseau coupé, trop d'appels, service en erreur), et non un refus."""
    if isinstance(err, urllib.error.HTTPError):
        return err.code == 429 or err.code >= 500
    return isinstance(err, (OSError, http.client.HTTPException))


def _ouvrir(req: urllib.request.Request) -> bytes:
    """La réponse à une requête, en réessayant tant que la panne peut passer."""
    for attente in (*ATTENTES, None):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except Exception as err:
            if attente is None or not passagere(err):
                raise
            print(f"Pas de réponse ({motif(err)}) : nouvel essai dans {attente} s.")
            time.sleep(attente)


def motif(err: Exception) -> str:
    """Une erreur en deux mots pour le journal, sans son texte, qui peut citer une adresse."""
    return f"{type(err).__name__} {getattr(err, 'code', '')}".strip()


def _appel(chemin: str, cle: str, corps: dict | None = None) -> dict:
    req = urllib.request.Request(
        API + chemin, data=None if corps is None else json.dumps(corps).encode(),
        headers={"api-key": cle, "accept": "application/json", "content-type": "application/json",
                 "User-Agent": USER_AGENT}, method="GET" if corps is None else "POST")
    return json.loads(_ouvrir(req).decode() or "{}")


def adresse_du_compte(cle: str) -> str:
    """L'adresse du compte Brevo : celle des essais et de la veille (`champi.veille`)."""
    return _appel("account", cle)["email"]


def abonnes(cle: str, liste: str) -> list[dict]:
    """Les contacts de la liste, sauf ceux qui ont refusé les envois."""
    tous, decalage = [], 0
    while True:
        page = _appel(f"contacts/lists/{liste}/contacts?limit=500&offset={decalage}", cle)
        contacts = page.get("contacts", [])
        tous += [c for c in contacts if not c.get("emailBlacklisted")]
        decalage += len(contacts)
        if not contacts or decalage >= page.get("count", 0):
            return tous


def lire_site(chemin: str, adresse: str = ADRESSE):
    url = f"{adresse}{chemin}?lettre={int(time.time())}"
    return json.loads(_ouvrir(urllib.request.Request(url, headers={"User-Agent": USER_AGENT})))


def carte_du_jour(jour: date) -> dict | None:
    """La carte en ligne si c'est celle de `jour` : une publication toute fraîche met parfois quelques
    minutes à paraître partout."""
    for attente in (*ATTENTES, None):
        carte = lire_site("data/carte.json")
        en_ligne = carte["jours"][0]["date"]
        if en_ligne == jour.isoformat():
            return carte
        print(f"La carte en ligne est du {en_ligne}, pas du {jour}.")
        if attente:
            time.sleep(attente)
    return None


def lire_resumes(codes) -> dict[str, dict]:
    """Les résumés de ces départements. Un code inconnu (404) est sauté ; une panne arrête tout : la lettre
    ne part pas avec un département manquant, le départ suivant la reprendra."""
    resumes = {}
    for c in sorted(codes):
        try:
            resumes[c] = lire_site(f"data/resumes/{c}.json")
        except urllib.error.HTTPError as err:
            if err.code != 404:
                raise
            print(f"Pas de résumé pour le département {c}, ignoré.")
    return resumes


def envoyer(cle: str, expediteur: str, courriel: dict, destinataires: list[str], desinscription: str) -> None:
    """Le même courriel à chacun de ces destinataires (`PAR_ENVOI` au plus), qui ne se voient pas."""
    corps = {"sender": {"name": NOM, "email": expediteur}, "subject": courriel["sujet"],
             "htmlContent": courriel["html"], "textContent": courriel["texte"], "tags": ["lettre"],
             "messageVersions": [{"to": [{"email": a}]} for a in destinataires]}
    # Un identifiant neuf à chaque envoi : Gmail ne range pas deux lettres dans le même fil, où il
    # replierait (« ••• ») tout ce qui ressemble à la lettre d'avant, mise en page perdue. Et une clé que
    # Brevo retient une demi-heure : un nouvel essai après une coupure n'écrit pas deux fois.
    corps["headers"] = {"X-Entity-Ref-ID": uuid.uuid4().hex, "idempotencyKey": str(uuid.uuid4())}
    if desinscription:
        corps["headers"]["List-Unsubscribe"] = f"<{desinscription}>"
    try:
        _appel("smtp/email", cle, corps)
    except urllib.error.HTTPError as err:
        if not _deja_recu(err):
            raise


def _deja_recu(err: urllib.error.HTTPError) -> bool:
    """Brevo refuse le doublon : l'essai d'avant était passé, seule sa réponse s'était perdue."""
    try:
        return json.loads(err.read()).get("code") == "duplicate_parameter"
    except Exception:
        return False


def grouper(contacts: list[dict]) -> dict[tuple, list[dict]]:
    """Les abonnés réunis par choix (départements, espèce) : un même e-mail pour chaque groupe."""
    groupes: dict[tuple, list[dict]] = {}
    for c in contacts:
        choix = choix_abonne(c.get("attributes", {}))
        if choix[0]:
            groupes.setdefault(choix, []).append(c)
    return groupes


def retenus(chemin: Path) -> set[str]:
    return set(chemin.read_text(encoding="utf-8").split()) if chemin.exists() else set()


def distribuer(groupes: dict[tuple, list[dict]], ecrire, cle: str, expediteur: str, desinscription: str,
               retenir) -> tuple[int, int]:
    """Envoie à chaque groupe le courriel que donne `ecrire(départements, espèce)` (None : rien à lui dire).
    Rend le nombre d'abonnés servis et celui des envois en échec.

    Chaque paquet parti est retenu aussitôt dans `retenir` (un fichier, ou une fonction qui reçoit le paquet
    et son choix) : si la suite casse, personne ne recevra deux fois
    la même lettre. Un refus de Brevo ne prive que son groupe ; un service muet arrête l'envoi."""
    servis = echecs = 0
    muet = False
    for choix, contacts in groupes.items():
        courriel = ecrire(*choix)
        if not courriel:
            continue
        for k in range(0, len(contacts), PAR_ENVOI):
            paquet = contacts[k:k + PAR_ENVOI]
            if muet:
                echecs += len(paquet)
                continue
            try:
                envoyer(cle, expediteur, courriel, [c["email"] for c in paquet], desinscription)
            except Exception as err:
                print(f"Un envoi à {len(paquet)} abonné(s) a échoué ({motif(err)}).")
                muet = passagere(err)
                echecs += len(paquet)
                continue
            servis += len(paquet)
            if callable(retenir):
                retenir(paquet, choix)
            elif retenir:
                retenir.parent.mkdir(parents=True, exist_ok=True)
                with open(retenir, "a", encoding="utf-8") as f:
                    f.write("".join(f"{c['id']}\n" for c in paquet))
    return servis, echecs


def heure_de_paris() -> int:
    return datetime.now(PARIS).hour


def _sortie(**valeurs: str) -> None:
    lignes = "".join(f"{k}={v}\n" for k, v in valeurs.items())
    print(lignes, end="")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(lignes)


def main(argv: list[str]) -> int:
    cle = os.environ.get("BREVO_CLE", "").strip()
    liste = os.environ.get("LETTRE_LISTE", "").strip()
    essai = os.environ.get("LETTRE_ESSAI", "").strip().lower() in ("1", "oui", "true", "essai")
    desinscription = os.environ.get("LETTRE_DESINSCRIPTION", "").strip()
    expediteur = os.environ.get("LETTRE_EXPEDITEUR", "").strip() or "lettre@champimeteo.fr"
    jour = jour_de_la_carte()
    if argv[:1] == ["quand"]:
        pret = bool(cle and liste)
        a, s, _ = jour.isocalendar()
        voulu = essai or (jour.weekday() in JOURS_ENVOI and heure_de_paris() in DE_JOUR)
        _sortie(a_faire="oui" if pret and voulu else "non",
                essai="oui" if essai else "non", semaine=f"{a}-S{s:02d}")
        if not pret:
            print("Lettre : secret BREVO_CLE ou variable LETTRE_LISTE absents, rien n'est envoyé.")
        return 0
    if not (cle and liste):
        print("Lettre : secret BREVO_CLE ou variable LETTRE_LISTE absents, rien n'est envoyé.")
        return 0
    if argv[:1] == ["bienvenue"]:
        if not essai and heure_de_paris() not in DE_JOUR:
            print("Bienvenue : pas la nuit, au prochain passage.")
            return 0
        return accueillir(cle, liste, essai, desinscription, expediteur)
    if argv[:1] == ["alertes"]:
        if not essai and heure_de_paris() not in DE_JOUR:
            print("Alertes : pas la nuit, au prochain passage.")
            return 0
        return alerter(cle, liste, essai, desinscription, expediteur, jour)
    if not essai and ENVOYEE.exists():
        print("Lettre : déjà envoyée cette semaine.")
        return 0
    carte = carte_du_jour(jour)
    if carte is None:
        print("Lettre : la carte du jour n'est pas en ligne, rien n'est envoyé.")
        return 1
    deja = retenus(SERVIS)
    groupes = pour_l_essai(cle, liste) if essai else grouper(
        [c for c in abonnes(cle, liste) if str(c["id"]) not in deja])
    voulus = {c for deps, _ in groupes for c in deps}
    if BAROMETRE:                 # le baromètre national lit tous les départements
        voulus |= {d["code"] for d in carte["departements"]}
    resumes = lire_resumes(voulus)

    def ecrire(deps, espece):
        courriel = composer(deps, espece, carte, resumes, desinscription, tous=resumes)
        return courriel or (exemple(deps, carte, resumes, desinscription) if essai else None)

    servis, echecs = distribuer(groupes, ecrire, cle, expediteur, desinscription, None if essai else SERVIS)
    print(f"Lettre : {servis} e-mail(s) envoyé(s) sur {sum(map(len, groupes.values()))} abonné(s)"
          f"{' (essai, à l’adresse du compte Brevo)' if essai else ''}"
          f"{f', {echecs} en échec : le départ suivant les reprendra' if echecs else ''}.")
    if not essai and not echecs:
        ENVOYEE.parent.mkdir(parents=True, exist_ok=True)
        ENVOYEE.write_text(f"{jour}\n", encoding="utf-8")
    return 1 if echecs else 0


def pour_l_essai(cle: str, liste: str) -> dict[tuple, list[dict]]:
    """Un seul groupe : l'adresse du compte Brevo, avec tous les départements des abonnés."""
    deps = sorted({c for a in abonnes(cle, liste) for c in choix_abonne(a.get("attributes", {}))[0]}) or ["74"]
    return {(tuple(deps), ""): [{"email": adresse_du_compte(cle)}]}


def alerter(cle: str, liste: str, essai: bool, desinscription: str, expediteur: str, jour: date) -> int:
    """Les alertes du jour. En essai : une seule, à l'adresse du compte Brevo, rien de retenu."""
    carte = carte_du_jour(jour)
    if carte is None:
        print("Alertes : la carte du jour n'est pas en ligne, rien n'est envoyé.")
        return 1
    if essai:
        return essayer_alerte(cle, liste, carte, desinscription, expediteur)
    contacts = [c for c in abonnes(cle, liste) if choix_alerte(c.get("attributes", {}))]
    if not contacts:
        print("Alertes : personne n'en demande.")
        return 0
    resumes = lire_resumes({d for c in contacts for d in choix_abonne(c.get("attributes", {}))[0]})
    etat = json.loads(ALERTES.read_text(encoding="utf-8")) if ALERTES.exists() else {}

    def garder() -> None:
        ALERTES.parent.mkdir(parents=True, exist_ok=True)
        ALERTES.write_text(json.dumps(etat), encoding="utf-8")

    if jour.weekday() == JOURS_ENVOI[0]:
        marquer_annonce(contacts, resumes, [j["date"] for j in carte["jours"]], etat)
        garder()
        print("Alertes : pas le jeudi, la lettre part.")
        return 0
    if etat.get("jour") != jour.isoformat():
        etat.update(jour=jour.isoformat(), partis=0)
    groupes = alertes_a_envoyer(contacts, resumes, jour, etat, ALERTES_PAR_JOUR - etat["partis"])
    garder()

    def retenir(paquet, choix) -> None:
        retenir_alertes(etat, paquet, choix[0], jour)
        etat["partis"] += len(paquet)
        garder()

    servis, echecs = distribuer(
        groupes, lambda nouveau, seuil: composer_alerte(nouveau, carte, resumes, desinscription, seuil=seuil),
        cle, expediteur, desinscription, retenir)
    print(f"Alertes : {servis} e-mail(s) envoyé(s), {len(contacts)} abonné(s) aux alertes"
          f"{f', {echecs} en échec : le départ suivant les reprendra' if echecs else ''}.")
    return 1 if echecs else 0


def essayer_alerte(cle: str, liste: str, carte: dict, desinscription: str, expediteur: str) -> int:
    """Une alerte d'essai, au seuil « par endroits » sur les départements des abonnés ; quand rien n'y est,
    la même mise en page sur un verdict INVENTÉ, objet marqué."""
    deps = next(iter(pour_l_essai(cle, liste)))[0]
    resumes = lire_resumes(deps)
    nouveau = tuple(au_seuil(resumes, deps, SEUIL, ()).items())
    marque = "[Essai] "
    if not nouveau:
        d, x = next(iter(resumes)), carte["especes"][0]["code"]
        nouveau, marque = ((f"{d}/{x}", 4),), "[Essai, verdict inventé] "
        semaine = resumes[d].get(x) or [{}] * len(carte["jours"])
        resumes[d] = dict(resumes[d], **{x: [dict(j, niveau=n) for j, n in zip(semaine, [4, 4, 4, 3, 3, 2, 2, 1])]})
    courriel = composer_alerte(nouveau, carte, resumes, desinscription)
    envoyer(cle, expediteur, dict(courriel, sujet=marque + courriel["sujet"]), [adresse_du_compte(cle)],
            desinscription)
    print("Alertes : essai envoyé à l'adresse du compte Brevo.")
    return 0


def accueillir(cle: str, liste: str, essai: bool, desinscription: str, expediteur: str) -> int:
    """La lettre de bienvenue aux contacts de la liste arrivés depuis le dernier envoi (au plus
    `BIENVENUE_JOURS` jours). En essai : une seule, à l'adresse du compte Brevo, rien de retenu."""
    groupes = pour_l_essai(cle, liste) if essai else grouper(
        nouveaux(abonnes(cle, liste), retenus(ACCUEILLIS), datetime.now(timezone.utc)))
    if not groupes:
        print("Bienvenue : pas de nouvel abonné.")
        return 0
    carte = lire_site("data/carte.json")
    resumes = lire_resumes({c for deps, _ in groupes for c in deps})

    def ecrire(deps, espece):
        courriel = bienvenue(deps, espece, carte, resumes, desinscription)
        return dict(courriel, sujet="[Essai] " + courriel["sujet"]) if courriel and essai else courriel

    servis, echecs = distribuer(groupes, ecrire, cle, expediteur, desinscription, None if essai else ACCUEILLIS)
    print(f"Bienvenue : {servis} e-mail(s) envoyé(s)"
          f"{' (essai, à l’adresse du compte Brevo)' if essai else ''}"
          f"{f', {echecs} en échec : le départ suivant les reprendra' if echecs else ''}.")
    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
