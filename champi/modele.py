"""Le calcul de l'indice, sans aucune entrée-sortie : des tableaux entrent, des tableaux sortent.

    indice = habitat × météo
    habitat = essence × roche × altitude (plafond, et plancher en montagne) × pente × relief
              (× forêt ouverte)
    météo   = saison × pluie × épisode pluvieux × température du sol × gel

Un produit, pas une moyenne : chaque facteur peut à lui seul fermer la porte (pas de cèpe
sous une gelée, quelle que soit la forêt). C'est un INDICE de favorabilité entre 0 et 1,
pas une probabilité : personne ne recense les endroits où les champignons ne poussent pas.
"""
from __future__ import annotations

from datetime import date

import numpy as np

from . import especes as E


def trapeze(x, a, b, c, d):
    """0 sous a, monte jusqu'à 1 en b, 1 jusqu'à c, redescend à 0 en d (bornes scalaires ou tableaux)."""
    x = np.asarray(x, dtype=np.float32)
    montee = np.clip((x - a) / np.maximum(np.subtract(b, a), 1e-6), 0, 1)
    descente = np.clip((d - x) / np.maximum(np.subtract(d, c), 1e-6), 0, 1)
    return np.minimum(montee, descente).astype(np.float32)


def montee(x, a, b):
    """0 sous a, 1 au-delà de b, linéaire entre les deux."""
    return np.clip((np.asarray(x, dtype=np.float32) - a) / max(b - a, 1e-6), 0, 1).astype(np.float32)


def _jour(mmjj: str, annee: int) -> int:
    m, j = (int(v) for v in mmjj.split("-"))
    return date(annee, m, j).toordinal()


def decalage_jours(mmjj: str, lat):
    """Loi de Hopkins : le printemps arrive plus tard vers le nord, l'automne plus tôt.

    Une date de mars à juin recule de `HOPKINS_JOURS` par degré au nord de la latitude
    de référence ; une date d'août à décembre avance d'autant ; juillet ne bouge pas.
    """
    mois = int(mmjj[:2])
    sens = 1 if mois <= 6 else -1 if mois >= 8 else 0
    return sens * E.HOPKINS_JOURS * (np.asarray(lat, dtype=np.float64) - E.LATITUDE_REF)


def dates_saison(esp: E.Espece, annee: int, lat) -> list:
    """Les quatre bornes de la saison (ordinaux, décimaux) à cette latitude."""
    return [_jour(s, annee) + decalage_jours(s, lat) for s in esp.saison]


def facteur_saison(esp: E.Espece, jour: date, lat):
    """Saison du jour à la latitude `lat` (scalaire ou tableau) ; une saison qui déborde sur
    janvier (pied-de-mouton dans le Midi) compte aussi pour le début de l'année suivante."""
    f = np.zeros(np.shape(lat), dtype=np.float32)
    for annee in (jour.year - 1, jour.year):
        a, b, c, d = (v - jour.toordinal() for v in dates_saison(esp, annee, lat))
        f = np.maximum(f, trapeze(0.0, a, b, c, d))
    return f if f.ndim else float(f)


def plafond_altitude(esp: E.Espece, lat):
    """Plafond (pleine jusqu'à, nulle au-dessus de) à cette latitude : la loi de Hopkins
    l'élève de `HOPKINS_METRES` par degré vers le sud."""
    monte = E.HOPKINS_METRES * (E.LATITUDE_REF - np.asarray(lat, dtype=np.float32))
    return esp.altitude[0] + monte, esp.altitude[1] + monte


def plancher_altitude(esp: E.Espece, lat):
    """Plancher (nulle en dessous de, pleine à partir de) d'une espèce de montagne à cette
    latitude : il monte vers le sud comme le plafond."""
    monte = E.HOPKINS_METRES * (E.LATITUDE_REF - np.asarray(lat, dtype=np.float32))
    return esp.plancher[0] + monte, esp.plancher[1] + monte


def assez_haut(esp: E.Espece, lat: float, resume: dict) -> bool:
    """Le département a-t-il la montagne d'une espèce de montagne ? Ses plus hautes forêts (les tranches du résumé
    d'un jour) dépassent l'altitude où l'espèce vient pleinement (`plancher`, à 46° N) et son plancher à cette
    latitude. Toujours vrai pour les autres espèces."""
    if esp.plancher[1] <= 0:
        return True
    haut = max((t["a"] for t in resume.get("tranches") or []), default=0)
    return haut > max(esp.plancher[1], float(plancher_altitude(esp, lat)[0]))


def prochaines_saisons(dep: dict, especes: list[dict], resumes: dict, jours: list[date]) -> list[tuple[dict, date]]:
    """Les espèces hors saison toute la semaine (pages des départements, lettre de bienvenue), avec le
    début de leur prochaine pleine saison à la latitude du département (`dates_saison`, la règle du
    calcul : rien d'écrit à la main), la plus proche d'abord. Sans les espèces qui n'ont rien de calculé
    ici, ni celles de montagne là où il n'y en a pas (`assez_haut`) : vers le nord ce plancher descend jusqu'à la plaine : l'hygrophore de mars s'annonçait à Paris."""
    if not jours or "centre" not in dep:
        return []
    lat, aujourdhui = dep["centre"][0], jours[0].toordinal()
    sortie = []
    for x in especes:
        r = resumes.get(x["code"]) or []
        if not r or any(j["niveau"] > 0 for j in r[:len(jours)]):
            continue
        esp = E.PAR_CODE.get(x["code"])
        if esp is None or not assez_haut(esp, lat, r[0]):
            continue
        debuts = [dates_saison(esp, a, lat)[1] for a in (jours[0].year, jours[0].year + 1)]
        debut = min((d for d in debuts if d > aujourdhui), default=None)
        if debut is not None:
            sortie.append((x, date.fromordinal(int(debut))))
    sortie.sort(key=lambda t: t[1])
    return sortie


def facteur_altitude(esp: E.Espece, altitude, lat) -> np.ndarray:
    """Le plafond, et le plancher pour une espèce de montagne."""
    alt = np.asarray(altitude, dtype=np.float32)
    plein, nul = plafond_altitude(esp, lat)
    f = np.clip((nul - alt) / (nul - plein), 0, 1)
    if esp.plancher[1] > 0:
        bas, haut = plancher_altitude(esp, lat)
        f = f * np.clip((alt - bas) / (haut - bas), 0, 1)
    return f


def facteur_ph(esp: E.Espece, ph) -> np.ndarray:
    """Affinité pour le pH du sol (donné × 10, comme dans les blocs) : trapèze relevé d'un plancher."""
    p = np.asarray(ph, dtype=np.float32) / 10
    a, b, c, d = esp.ph
    t = np.clip(np.minimum((p - a) / max(b - a, 1e-6), (d - p) / max(d - c, 1e-6)), 0, 1)
    return (esp.ph_plancher + (1 - esp.ph_plancher) * t).astype(np.float32)


def facteur_habitat(esp: E.Espece, essence, ouverte, roche, altitude, pente, lat, ph=None,
                    relief=None) -> np.ndarray:
    """`ph` (× 10, 0 = inconnu) : pour une espèce `sol_ph`, il remplace l'affinité pour la
    roche là où il est connu ; pour les autres, il est ignoré. `relief` : la hauteur de la case
    au-dessus de son voisinage (`position_relief`), None pour l'ignorer."""
    tab_ess = np.zeros(256, dtype=np.float32)
    for k, v in esp.essences.items():
        tab_ess[k] = v
    tab_roche = np.zeros(256, dtype=np.float32)
    for k, v in esp.roches.items():
        tab_roche[k] = v
    sol = tab_roche[roche]
    if ph is not None and esp.sol_ph:
        sol = np.where(np.asarray(ph) > 0, facteur_ph(esp, ph), sol)
    f = tab_ess[essence] * sol
    f = f * facteur_altitude(esp, altitude, lat)
    f = f * facteur_pente(pente)
    if relief is not None:
        f = f * facteur_relief(relief)
    return np.where(ouverte, f * E.FORET_OUVERTE, f).astype(np.float32)


def position_relief(altitude: np.ndarray) -> np.ndarray:
    """La hauteur (m) de chaque case au-dessus de la moyenne de son voisinage carré (RELIEF_RAYON
    cases de chaque côté, coupé au bord du bloc), sur une grille d'altitudes 2D (un bloc). Même
    calcul que `site/modele.js` (`positionRelief`)."""
    alt = np.asarray(altitude, dtype=np.float64)
    r = E.RELIEF_RAYON
    ny, nx = alt.shape
    s = np.zeros((ny + 1, nx + 1))
    s[1:, 1:] = alt.cumsum(0).cumsum(1)
    i, j = np.arange(ny), np.arange(nx)
    l0, l1 = np.clip(i - r, 0, ny)[:, None], np.clip(i + r + 1, 0, ny)[:, None]
    c0, c1 = np.clip(j - r, 0, nx)[None, :], np.clip(j + r + 1, 0, nx)[None, :]
    somme = s[l1, c1] - s[l0, c1] - s[l1, c0] + s[l0, c0]
    return (alt - somme / ((l1 - l0) * (c1 - c0))).astype(np.float32)


def facteur_relief(relief) -> np.ndarray:
    """1 jusqu'à RELIEF_DEBUT m au-dessus du voisinage, RELIEF_PLANCHER dès RELIEF_FIN m (crêtes)."""
    r = np.asarray(relief, dtype=np.float32)
    baisse = (r - E.RELIEF_DEBUT) / (E.RELIEF_FIN - E.RELIEF_DEBUT) * (1 - E.RELIEF_PLANCHER)
    return np.clip(1 - baisse, E.RELIEF_PLANCHER, 1).astype(np.float32)


def haut_par_groupe(groupe: np.ndarray, valeurs: np.ndarray, n_groupes: int, q: float) -> np.ndarray:
    """Le quantile q (au rang le plus proche : la ⌈q·n⌉-ième valeur dans l'ordre croissant) des valeurs de chaque
    groupe ; 0 pour un groupe vide. Les zones de 250 m et l'aperçu prennent un haut de
    distribution (q = 0,8), pas le maximum : une seule bonne case ne colore plus toute la zone."""
    groupe, valeurs = np.asarray(groupe), np.asarray(valeurs)
    sortie = np.zeros(n_groupes, dtype=np.float64)
    if not len(groupe):
        return sortie
    ordre = np.lexsort((valeurs, groupe))
    g = groupe[ordre]
    n = np.bincount(g, minlength=n_groupes)
    debut = np.concatenate([[0], np.cumsum(n)[:-1]])
    plein = n > 0
    rang = debut[plein] + np.ceil(q * n[plein] - 1e-9).astype(np.int64) - 1
    sortie[plein] = valeurs[ordre][rang]
    return sortie


def facteur_habitat_pre(esp: E.Espece, milieu, altitude, lat) -> np.ndarray:
    """Une espèce des champs (`esp.milieu == "pre"`) : l'affinité pour le milieu de Corine Land
    Cover (`prairies.MILIEUX`), sous le plafond d'altitude. Ni essence, ni roche, ni pente : les
    points des prés sont à 576 m les uns des autres, et jamais publiés un par un."""
    tab = np.zeros(256, dtype=np.float32)
    for k, v in esp.prairies.items():
        tab[k] = v
    return (tab[np.asarray(milieu)] * facteur_altitude(esp, altitude, lat)).astype(np.float32)


def facteur_pente(pente) -> np.ndarray:
    p = np.asarray(pente, dtype=np.float32)
    baisse = (p - E.PENTE_DEBUT) / (E.PENTE_FIN - E.PENTE_DEBUT) * (1 - E.PENTE_PLANCHER)
    return np.clip(1 - baisse, E.PENTE_PLANCHER, 1).astype(np.float32)


def pluie_efficace(pluie_mm, ensoleillement) -> np.ndarray:
    """Un versant au soleil sèche plus vite : une part de la pluie y compte moins."""
    return (np.asarray(pluie_mm, dtype=np.float32)
            * (1 - E.SECHERESSE_SUD * np.asarray(ensoleillement, dtype=np.float32)))


def temperature_locale(t_niveau_mer, altitude, gradient, ensoleillement=None, soleil=0.0):
    """Température ramenée du niveau de la mer à l'altitude de la case (et à son versant)."""
    t = np.asarray(t_niveau_mer, dtype=np.float32) - gradient * np.asarray(altitude, dtype=np.float32)
    if ensoleillement is not None:
        t = t + soleil * np.asarray(ensoleillement, dtype=np.float32)
    return t.astype(np.float32)


def entrees_meteo(esp: E.Espece, k: int, pluie, tmin, tsol, ensoleillement):
    """Les trois entrées météo du jour d'indice `k`, à partir de séries locales (temps en axe 0).

    `pluie` en mm, `tmin` et `tsol` déjà ramenées à l'altitude de la case (°C).
    Renvoie (pluie de la fenêtre, efficace ; température du sol, moyenne des 7 jours
    précédents ; nombre de jours de gel des 7 derniers jours, jour compris).
    """
    j_min, j_max = esp.pluie_jours
    if k - j_max < 0 or k - 7 < 0:
        raise ValueError(f"pas assez d'historique pour le jour {k} (il faut {max(j_max, 7)} jours)")
    fenetre = np.asarray(pluie[k - j_max:k - j_min + 1], dtype=np.float32).sum(axis=0)
    t_sol = np.asarray(tsol[k - 7:k], dtype=np.float32).mean(axis=0)
    gel = (np.asarray(tmin[k - 6:k + 1]) < E.GEL_SEUIL).sum(axis=0)
    return pluie_efficace(fenetre, ensoleillement), t_sol, gel


def episode_pluie(pluie_jours: tuple[int, int], k: int, pluie) -> np.ndarray:
    """Le plus gros épisode de la fenêtre de pluie du jour `k` : la plus forte somme de
    EPISODE_JOURS jours de suite, tous dans la fenêtre (`pluie_jours`), en mm. Pluie brute :
    l'épisode dit qu'il a plu fort, le cumul (efficace) dit ce qu'il en reste au sol."""
    j_min, j_max = pluie_jours
    n = E.EPISODE_JOURS
    fenetre = np.asarray(pluie[k - j_max:k - j_min + 1], dtype=np.float32)
    cumul = np.concatenate([np.zeros((1, *fenetre.shape[1:]), np.float32), np.cumsum(fenetre, axis=0)])
    return (cumul[n:] - cumul[:-n]).max(axis=0)


def facteurs_meteo(esp: E.Espece, pluie_fenetre, t_sol_moyenne, jours_gel, episode=None) -> dict[str, np.ndarray]:
    """Les facteurs météo d'une case, séparés pour pouvoir dire lequel limite. `episode` (mm,
    `episode_pluie`) : sans lui, pas de facteur d'épisode (anciens appels, tests)."""
    f = {
        "pluie": montee(pluie_fenetre, *esp.pluie_mm),
        "sol": trapeze(t_sol_moyenne, *esp.sol),
        "gel": np.power(np.float32(esp.gel), np.asarray(jours_gel, dtype=np.float32)).astype(np.float32),
    }
    if episode is not None:
        f["episode"] = (montee(episode, *E.EPISODE_MM) if esp.episode
                        else np.ones_like(np.asarray(episode, dtype=np.float32)))
    return f


def indice(habitat, saison: float, facteurs: dict[str, np.ndarray]) -> np.ndarray:
    m = np.float32(saison)
    for f in facteurs.values():
        m = m * f
    return (np.asarray(habitat, dtype=np.float32) * m).astype(np.float32)


# Classes affichées. Seuils fixes, pas des quantiles : quand il ne pousse rien, la carte
# doit rester pâle partout, pas « remplir » ses classes. Des marches de 15 points ; « Excellent »
# (2026-11-02, à la demande de l'utilisateur) coupe en deux l'ancien « Très bon », de 55 à 100.
CLASSES = [
    (0.10, "Très faible"),
    (0.25, "Faible"),
    (0.40, "Moyen"),
    (0.55, "Bon"),
    (0.70, "Très bon"),
    (1.01, "Excellent"),
]


def classe(valeur: float) -> int:
    for k, (seuil, _) in enumerate(CLASSES):
        if valeur < seuil:
            return k
    return len(CLASSES) - 1
