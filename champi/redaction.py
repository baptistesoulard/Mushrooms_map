"""Les phrases du site. Ne lit aucune donnée : reçoit des faits, rend du texte.

Testable sur des faits fabriqués (`tests/test_redaction.py`).
"""
from __future__ import annotations

from datetime import date

from .especes import EPISODE_JOURS, EPISODE_MM

NBSP = " "
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août",
        "septembre", "octobre", "novembre", "décembre"]
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]

# « en Vendée », « dans les Landes », « à Paris » : la préposition de chaque département, comme on
# le dit (et comme on le tape dans un moteur de recherche). Les autres prennent « en ».
_PREPOSITIONS = {"dans le ": "14 15 18 25 29 30 32 39 41 45 46 56 59 62 63 67 68 69 81 83 84 90 94 95",
                 "dans la ": "26 42 50 51 55 58 72 80 86",
                 "dans l'": "01 02 03 10 11 27 34 36 60 61 89 91",
                 "dans les ": "04 05 06 08 13 22 40 64 65 66 78 79 88 92",
                 "à ": "75"}
PREPOSITION = {code: p for p, codes in _PREPOSITIONS.items() for code in codes.split()}


def dans(code: str, nom: str) -> str:
    """« en Vendée », « dans les Landes », « dans l'Ain », « à Paris »."""
    return PREPOSITION.get(code, "en ") + nom


NIVEAUX = {
    0: "Hors saison",
    1: "Conditions défavorables",
    2: "Pousse possible, sans plus",
    3: "Conditions favorables par endroits",
    4: "Conditions favorables",
}


# Les verdicts en un ou trois mots, et ceux d'une espèce jugée par département (`par_departement`) :
# trois états seulement, hors saison (0), pas en ce moment (1), c'est la période (3).
NIVEAUX_COURTS = ["hors saison", "défavorable", "possible", "par endroits", "favorable"]
COURTS_PERIODE = {0: "hors saison", 1: "pas en ce moment", 3: "c'est la période"}
# Avant le plein de la saison, pendant, après (`export_france.faits` : « moment »).
ATTENTE = {"avant": "pas encore", "plein": "pas en ce moment", "apres": "c'est fini"}


def niveau_periode(n: int) -> int:
    """Le niveau d'une espèce jugée par département : la période dès « par endroits » (5 % de la forêt du
    département où sa météo atteint « bon »), sinon pas en ce moment."""
    return 0 if n == 0 else 3 if n >= 3 else 1


def mot(esp: dict, n: int) -> str:
    """Le verdict en quelques mots, au niveau `n`, avec les mots de l'espèce."""
    return COURTS_PERIODE[niveau_periode(n)] if esp.get("par_departement") else NIVEAUX_COURTS[n]


def court(esp: dict, resume: dict) -> str:
    """Le verdict d'un résumé en quelques mots (« pas encore », « c'est fini » le disent mieux que « pas
    en ce moment »)."""
    return resume.get("court") or mot(esp, resume["niveau"])


def _majuscule(t: str) -> str:
    return t[:1].upper() + t[1:]


def vers_date(d: date) -> str:
    """« début avril », « mi-juillet », « fin août » : une date de saison dite sans fausse précision."""
    quand = "début " if d.day <= 10 else "mi-" if d.day <= 20 else "fin "
    return f"{quand}{MOIS[d.month - 1]}"


def nombre(x: float, decimales: int = 0) -> str:
    s = f"{x:,.{decimales}f}".replace(",", NBSP).replace(".", ",")
    if s.startswith("-") and set(s[1:]) <= set("0,"):
        s = s[1:]   # jamais de zéro signé
    return s


def altitude(m: float) -> str:
    return f"{nombre(m)}{NBSP}m"


def libelle_jour(jour: date, aujourdhui: date) -> str:
    ecart = (jour - aujourdhui).days
    premier = "1er" if jour.day == 1 else str(jour.day)
    complet = f"{JOURS[jour.weekday()]} {premier} {MOIS[jour.month - 1]}"
    if ecart == 0:
        return f"aujourd'hui, {complet}"
    if ecart == 1:
        return f"demain, {complet}"
    return complet


# Le verdict : parts de la forêt à l'indice « bon » (≥ 0,40) et « moyen » (≥ 0,25). Publiés dans
# carte.json (« niveaux ») : « Que chercher ici ? » rend le même verdict pour la zone affichée.
# « Bon » dès 30 % de la forêt depuis le 2026-11-07 (15 % avant) : à 15 %, un département ou un
# carré de l'accueil était « bon » avec quelques massifs (66 départements pour la chanterelle en
# tube le 7 novembre, 50 à 30 %). Un choix de rédaction, pas une règle d'espèce : il ne change
# aucun indice, seulement le mot qui les résume.
SEUILS_NIVEAU = {"bon": 0.30, "endroits": 0.05, "possible": 0.05}


def niveau(faits: dict) -> int:
    if faits["saison"] <= 0:
        return 0
    bon = faits["part_bon"]
    if bon >= SEUILS_NIVEAU["bon"]:
        return 4
    if bon >= SEUILS_NIVEAU["endroits"]:
        return 3
    if faits["part_moyen"] >= SEUILS_NIVEAU["possible"]:
        return 2
    return 1


def lieux(esp: dict) -> str:
    """« les forêts », ou « les prés » pour une espèce des champs."""
    return "les prés" if esp.get("milieu") == "pre" else "les forêts"


def rediger(esp: dict, faits: dict) -> dict:
    """`esp` : règles de l'espèce (dict) ; `faits` : sortie de `export_france.faits`."""
    n = niveau(faits)
    phrases: list[str] = []

    if n == 0:
        debut, _, _, fin = esp["saison"]
        phrases.append(f"La saison {esp['de']} court en gros du {_date_courte(debut)} au "
                       f"{_date_courte(fin)}.")
        return {"niveau": n, "verdict": NIVEAUX[n], "phrases": phrases}

    if esp.get("par_departement"):
        return _periode(esp, faits, niveau_periode(n))

    meilleure = faits.get("meilleure_tranche")
    if meilleure and n >= 2:
        phrases.append(f"Surtout entre {altitude(meilleure[0])} et {altitude(meilleure[1])} d'altitude.")

    lim = faits["limitant"]
    j_min, j_max = esp["pluie_jours"]
    if lim == "pluie":
        phrases.append(
            f"Il a trop peu plu entre {j_max} et {j_min} jours avant : {nombre(faits['pluie_moy'])}{NBSP}mm "
            f"en moyenne sur {lieux(esp)}, quand il en faut environ {nombre(esp['pluie_mm'][1])}.")
    elif lim == "episode":
        phrases.append(f"Pas de grosse pluie entre {j_max} et {j_min} jours avant : la pousse attend un épisode "
                       f"d'au moins {nombre(EPISODE_MM[1])}{NBSP}mm en {EPISODE_JOURS}{NBSP}jours.")
    elif lim == "sol_froid":
        seuil = esp["sol"][1]
        if faits.get("froid_au_dessus") is not None:
            phrases.append(f"Le sol est trop froid au-dessus de {altitude(faits['froid_au_dessus'])} "
                           f"(moins de {nombre(seuil)}{NBSP}°C en moyenne sur la semaine).")
        elif n >= 3:   # le sol freine sans fermer la porte : « trop » contredirait le verdict
            phrases.append(f"Le sol est frais presque partout (moins de {nombre(seuil)}{NBSP}°C) : "
                           f"c'est ce qui limite l'indice.")
        else:
            phrases.append(f"Le sol est trop froid presque partout (moins de {nombre(seuil)}{NBSP}°C).")
    elif lim == "sol_chaud":
        seuil = esp["sol"][2]
        if faits.get("chaud_en_dessous") is not None:
            phrases.append(f"Le sol est trop chaud en dessous de {altitude(faits['chaud_en_dessous'])} "
                           f"(plus de {nombre(seuil)}{NBSP}°C) : la pousse remonte en altitude.")
        elif n >= 3:
            phrases.append(f"Le sol est chaud presque partout (plus de {nombre(seuil)}{NBSP}°C) : "
                           f"c'est ce qui limite l'indice.")
        else:
            phrases.append(f"Le sol est trop chaud (plus de {nombre(seuil)}{NBSP}°C).")
    elif lim == "gel":
        phrases.append(f"Des gelées ont touché {lieux(esp)} ces derniers jours : la pousse s'arrête.")
    elif lim == "saison":
        phrases.append("Début de saison : les premières pousses restent rares." if faits["debut_saison"]
                       else "Fin de saison : les pousses se raréfient.")
    else:
        phrases.append("Pluie et température du sol favorables.")

    return {"niveau": n, "verdict": NIVEAUX[n], "phrases": phrases}


def _periode(esp: dict, faits: dict, n: int) -> dict:
    """Le verdict d'une espèce jugée par département : la période ou non, et pourquoi. L'indice de ses
    faits est celui de la météo seule, sans habitat : ses tranches d'altitude disent où elle convient
    (en montagne, elle convient quand la plaine a fini)."""
    meilleure = faits.get("meilleure_tranche")
    if n == 3:
        phrases = [f"Surtout entre {altitude(meilleure[0])} et {altitude(meilleure[1])} d'altitude."] if meilleure else []
        phrases.append("La saison et la météo conviennent.")
        mots = COURTS_PERIODE[3]
    else:
        mots = ATTENTE[faits.get("moment", "plein")]
        raison = {"pluie": "Il a trop peu plu.", "sol_froid": "Le sol est encore trop froid.",
                  "sol_chaud": "Le sol est trop chaud.", "gel": "Des gelées ces derniers jours.",
                  "saison": "C'est le tout début de la saison."}.get(faits.get("limitant"))
        if faits.get("moment") == "apres":
            phrases = ["La saison se termine ici."]
        else:
            phrases = [raison or "La météo ne convient pas encore assez."]
    return {"niveau": n, "verdict": _majuscule(mots), "court": mots, "phrases": phrases}


def fiabilite(meteo: dict) -> dict:
    """Ce que la validation dit de l'indice météo d'une espèce, face au seul calendrier.

    `meteo` : le bloc « meteo » d'une espèce dans data/validation.json.
    """
    if "ic_ecart" not in meteo:
        return {"sens": "inconnu",
                "texte": "Trop peu d'observations datées pour vérifier l'indice météo de cette espèce."}
    bas, haut = meteo["ic_ecart"]
    if bas > 0:
        return {"sens": "mieux",
                "texte": "Vérifié sur les observations passées : l'indice météo repère mieux les jours "
                         "de pousse que le seul calendrier."}
    if haut < 0:
        return {"sens": "moins",
                "texte": "Attention : sur les observations passées, l'indice météo repère moins bien "
                         "les jours de pousse que le seul calendrier. Fiez-vous d'abord à la saison."}
    return {"sens": "pareil",
            "texte": "Sur les observations passées, l'indice météo ne fait pas nettement mieux que le "
                     "seul calendrier."}


def _date_courte(mmjj: str) -> str:
    m, j = (int(v) for v in mmjj.split("-"))
    return f"{'1er' if j == 1 else j} {MOIS[m - 1]}"
