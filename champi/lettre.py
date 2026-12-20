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

Secret `BREVO_CLE` (créé par l'utilisateur, jamais dans git) ; variables `LETTRE_LISTE` (numéro de
la liste), `LETTRE_DESINSCRIPTION` (page de désinscription Brevo), `LETTRE_EXPEDITEUR`. Sans clé ou
sans liste, rien ne part. Le journal ne montre jamais une adresse : le dépôt est public.
Bibliothèque standard seulement.
"""
from __future__ import annotations

import html
import json
import os
import sys
import time
import urllib.request
from datetime import date

from .config import ADRESSE, USER_AGENT
from .publication import jour_de_la_carte

API = "https://api.brevo.com/v3/"
SEUIL = 3                     # « par endroits » : le verdict à partir duquel on écrit
PAR_ENVOI = 1000              # destinataires par appel (limite de Brevo)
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
    rangs = [k for k, j in enumerate(jours) if date.fromisoformat(j).weekday() >= 5]
    return rangs[:2]


def choix_abonne(attributs: dict) -> tuple[tuple[str, ...], str]:
    """(départements, espèce) d'un abonné, d'après ses attributs Brevo."""
    deps = tuple(dict.fromkeys(c.strip().upper() for c in str(attributs.get("DEPARTEMENT") or "").split(",")
                               if c.strip()))
    return deps, str(attributs.get("ESPECE") or "").strip()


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


def _verdicts(niveaux: list[int], noms_jours: list[str]) -> str:
    if len(set(niveaux)) == 1:
        return f"{NIVEAUX[niveaux[0]]} samedi et dimanche" if len(niveaux) == 2 else NIVEAUX[niveaux[0]]
    return ", ".join(f"{NIVEAUX[n]} {j}" for n, j in zip(niveaux, noms_jours))


def frise(resume: dict, codes: list[str], especes: dict, jours: list[str]) -> str:
    """La semaine en tableau (une ligne par espèce, une case colorée par jour, au verdict du
    département) : des cellules de tableau, que toutes les messageries affichent, pas d'image."""
    n = min(JOURS_FRISE, len(jours))
    dates = [date.fromisoformat(j) for j in jours[:n]]
    cel = "padding:0;width:34px;height:20px;border:2px solid #ffffff"
    tete = "".join(f'<th style="font:{"bold " if d.weekday() >= 5 else ""}12px Arial,sans-serif;color:#1d2530;'
                   f'padding:2px 0;text-align:center">{INITIALES[d.weekday()]}</th>' for d in dates)
    lignes = []
    for x in codes:
        cases = "".join(
            f'<td title="{NIVEAUX[v]}" style="{cel};background:{COULEURS[v]}"></td>'
            for v in (int(resume[x][k].get("niveau", 0)) if k < len(resume[x]) else 0 for k in range(n)))
        lignes.append(f'<tr><td style="font:13px Arial,sans-serif;padding:0 8px 0 0;white-space:nowrap">'
                      f'{html.escape(especes.get(x, x))}</td>{cases}</tr>')
    legende = " ".join(f'<span style="display:inline-block;width:10px;height:10px;background:{COULEURS[v]};'
                       f'margin:0 3px 0 8px"></span>{NIVEAUX[v]}' for v in (2, 3, 4))
    return ('<table role="presentation" cellpadding="0" cellspacing="0" style="border-collapse:collapse;margin:.4em 0">'
            f'<tr><td></td>{tete}</tr>{"".join(lignes)}</table>'
            f'<p style="font:11px Arial,sans-serif;color:#6f6a5f;margin:0 0 .4em">{legende}</p>')


MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
        "novembre", "décembre"]


def dates_week_end(samedi: date) -> str:
    """« Samedi 17 et dimanche 18 octobre », « Samedi 31 octobre et dimanche 1er novembre »."""
    dimanche = date.fromordinal(samedi.toordinal() + 1)
    j = lambda d: "1er" if d.day == 1 else str(d.day)
    if samedi.month == dimanche.month:
        return f"Samedi {j(samedi)} et dimanche {j(dimanche)} {MOIS[samedi.month - 1]}"
    return f"Samedi {j(samedi)} {MOIS[samedi.month - 1]} et dimanche {j(dimanche)} {MOIS[dimanche.month - 1]}"


def composer(deps: tuple[str, ...], espece: str, carte: dict, resumes: dict[str, dict],
             desinscription: str = "", adresse: str = ADRESSE) -> dict | None:
    """L'e-mail d'un groupe d'abonnés (sujet, HTML, texte), ou None si rien n'est à annoncer."""
    rangs = jours_du_week_end([j["date"] for j in carte["jours"]])
    if not rangs:
        return None
    noms_jours = [JOURS[date.fromisoformat(carte["jours"][k]["date"]).weekday()] for k in rangs]
    especes = {x["code"]: x["nom"] for x in carte["especes"]}
    par_code = {d["code"]: d for d in carte["departements"]}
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

    e = html.escape
    h = ['<div style="font-family:Georgia,serif;max-width:600px;margin:auto;color:#1d2530;line-height:1.5">',
         f'<p style="color:#2f5d3e;font-variant:small-caps;letter-spacing:.05em;margin:0">{NOM} · la lettre de la pousse</p>',
         '<h1 style="font-weight:500;margin:.2em 0 .1em">Votre champimétéo du week-end</h1>',
         f'<p style="margin:0 0 .8em;color:#6f6a5f">{e(dates_week_end(date_samedi))}</p>']
    t = [f"{NOM} · la lettre de la pousse", sujet, ""]
    for d, lignes in blocs:
        page = adresse + d.get("page", "")
        carte_url = f'{adresse}carte/?departement={d["code"]}'
        h.append(f'<h2 style="font-weight:500;margin:1.2em 0 .3em"><a href="{e(page)}" style="color:#1d2530">'
                 f'{e(d["nom"])} ({e(d["code"])})</a></h2><ul style="padding-left:1.2em;margin:.2em 0">')
        t.append(f'{d["nom"]} ({d["code"]}) : {page}')
        for x, niveaux in lignes:
            v = _verdicts(niveaux, noms_jours)
            h.append(f"<li><strong>{e(especes.get(x, x))}</strong> : {e(v)}</li>")
            t.append(f"- {especes.get(x, x)} : {v}")
        h.append("</ul>")
        if FRISE:
            h.append(frise(resumes[d["code"]], [x for x, _ in lignes], especes, [j["date"] for j in carte["jours"]]))
        h.append(f'<p style="margin:.3em 0"><a href="{e(carte_url)}" style="color:#2f5d3e">Voir la carte</a></p>')
        t += [f"Voir la carte : {carte_url}", ""]
    avert = ("Ne consommez jamais un champignon sans identification certaine : faites contrôler votre "
             "récolte par un pharmacien ou une société mycologique.")
    pied = "Un indice calculé chaque nuit, pas une promesse de récolte. Le site dit où chercher, jamais si votre récolte se mange."
    h += [f'<p style="margin-top:1.5em;padding:.6em .8em;border-left:3px solid #2f5d3e">{e(avert)}</p>',
          f'<p style="color:#6f6a5f;font-size:13px">{e(pied)}<br>Vous recevez cet e-mail parce que vous vous êtes '
          f'inscrit sur <a href="{e(adresse)}" style="color:#6f6a5f">champimeteo.fr</a>. Votre adresse ne sert qu’à cette lettre, jamais vendue ni prêtée.']
    t += [avert, "", pied, "Votre adresse ne sert qu’à cette lettre, jamais vendue ni prêtée."]
    if desinscription:
        h.append(f' <a href="{e(desinscription)}" style="color:#6f6a5f">Se désinscrire</a>.')
        t.append(f"Se désinscrire : {desinscription}")
    h.append("</p></div>")
    return {"sujet": sujet, "html": "".join(h), "texte": "\n".join(t)}


# --- Brevo et le site -----------------------------------------------------------------------------

def _appel(chemin: str, cle: str, corps: dict | None = None) -> dict:
    req = urllib.request.Request(
        API + chemin, data=None if corps is None else json.dumps(corps).encode(),
        headers={"api-key": cle, "accept": "application/json", "content-type": "application/json",
                 "User-Agent": USER_AGENT}, method="GET" if corps is None else "POST")
    with urllib.request.urlopen(req, timeout=60) as r:
        texte = r.read().decode() or "{}"
    return json.loads(texte)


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
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": USER_AGENT}), timeout=60) as r:
        return json.load(r)


def envoyer(cle: str, expediteur: str, courriel: dict, destinataires: list[str], desinscription: str) -> None:
    for k in range(0, len(destinataires), PAR_ENVOI):
        corps = {"sender": {"name": NOM, "email": expediteur}, "subject": courriel["sujet"],
                 "htmlContent": courriel["html"], "textContent": courriel["texte"], "tags": ["lettre"],
                 "messageVersions": [{"to": [{"email": a}]} for a in destinataires[k:k + PAR_ENVOI]]}
        if desinscription:
            corps["headers"] = {"List-Unsubscribe": f"<{desinscription}>"}
        _appel("smtp/email", cle, corps)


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
        _sortie(a_faire="oui" if pret and (essai or jour.weekday() == 3) else "non",
                essai="oui" if essai else "non", semaine=f"{a}-S{s:02d}")
        if not pret:
            print("Lettre : secret BREVO_CLE ou variable LETTRE_LISTE absents, rien n'est envoyé.")
        return 0
    if not (cle and liste):
        print("Lettre : secret BREVO_CLE ou variable LETTRE_LISTE absents, rien n'est envoyé.")
        return 0
    carte = lire_site("data/carte.json")
    if carte["jours"][0]["date"] != jour.isoformat():
        print(f"Lettre : la carte en ligne est du {carte['jours'][0]['date']}, pas du {jour} : rien n'est envoyé.")
        return 1
    if essai:
        groupes = {}
        moi = _appel("account", cle).get("email")
        tous = abonnes(cle, liste)
        deps = sorted({c for a in tous for c in choix_abonne(a.get("attributes", {}))[0]}) or ["74"]
        groupes[(tuple(deps), "")] = [moi]
    else:
        groupes: dict[tuple, list[str]] = {}
        for a in abonnes(cle, liste):
            choix = choix_abonne(a.get("attributes", {}))
            if choix[0]:
                groupes.setdefault(choix, []).append(a["email"])
    resumes: dict[str, dict] = {}
    for c in sorted({c for deps, _ in groupes for c in deps}):
        try:
            resumes[c] = lire_site(f"data/resumes/{c}.json")
        except Exception:
            print(f"Lettre : résumé du département {c} illisible, ignoré.")
    envoyes = 0
    for (deps, espece), destinataires in groupes.items():
        courriel = composer(deps, espece, carte, resumes, desinscription)
        if courriel is None and essai:
            courriel = {"sujet": "Essai : rien à annoncer ce week-end", "html": "<p>Aucun département choisi par "
                        "les abonnés n'a d'espèce « par endroits » ou mieux ce week-end : la lettre ne partirait "
                        "pas.</p>", "texte": "Rien à annoncer ce week-end : la lettre ne partirait pas."}
        if courriel:
            envoyer(cle, expediteur, courriel, destinataires, desinscription)
            envoyes += len(destinataires)
    print(f"Lettre : {envoyes} e-mail(s) envoyé(s) sur {sum(map(len, groupes.values()))} abonné(s)"
          f"{' (essai, à l’adresse du compte Brevo)' if essai else ''}.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
