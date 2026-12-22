"""La veille : un e-mail quand la carte du jour a manqué, ou qu'un travail de la nuit a échoué (2026-12-22).

Du 10 au 15 décembre 2026, la carte est sortie entre 11 h et 18 h sans que personne ne soit prévenu. Le
travail « prevenir » de `carte.yml` écrit maintenant à l'adresse du compte Brevo, celle des essais de la
lettre, dans deux cas : un départ programmé a trouvé la carte absente après 7 h (`publication.RETARD`), ou un
travail a échoué. Ce qu'elle ne voit pas : une journée où GitHub ne lance rien du tout.

    python3 -m champi.veille       # BREVO_CLE, LETTRE_EXPEDITEUR, TRAVAUX (les `needs` du travail), LANCEMENT

Rien sans la clé. Le journal ne montre aucune adresse : le dépôt est public. Bibliothèque standard seulement.
"""
from __future__ import annotations

import html
import json
import os
import sys
from datetime import datetime

from .lettre import JOURS, MOIS, adresse_du_compte, envoyer
from .publication import PARIS

# Ce que veut dire l'échec de chaque travail, et ce qui se passe ensuite.
ECHECS = {
    "verifier": "La garde de la nuit n'a pas pu vérifier la carte en ligne.",
    "construire": "Le calcul de la carte s'est arrêté avant la fin (tests, données du jour ou export).",
    "publier": "La carte est calculée, mais GitHub Pages ne l'a pas mise en ligne.",
    "lettre": "Un envoi de la lettre a échoué. Les abonnés déjà servis sont retenus : le départ suivant "
              "n'écrira qu'aux autres.",
    "heberger": "L'envoi du site chez l'hébergeur a échoué.",
}


def message(travaux: dict, lancement: str, maintenant: datetime) -> dict | None:
    """Le courriel pour ces résultats de travaux, ou None s'il n'y a rien à signaler."""
    echecs = [nom for nom in ECHECS if travaux.get(nom, {}).get("result") == "failure"]
    retard = travaux.get("verifier", {}).get("outputs", {}).get("en_retard") == "oui"
    if not (echecs or retard):
        return None
    jour = f"{JOURS[maintenant.weekday()]} {maintenant.day} {MOIS[maintenant.month - 1]}"
    heure = f"{maintenant.hour} h {maintenant.minute:02d}"
    sans_carte = {"construire", "publier"} & set(echecs)
    if sans_carte:
        sujet = "la carte n'a pas pu être publiée"
        lignes = [ECHECS[nom] for nom in echecs]
        lignes.append("Le site garde la dernière carte publiée, et prévient ses visiteurs si elle n'est plus du jour. "
                      "Le prochain départ réessaiera ; si l'échec se répète, il faut regarder le journal.")
    elif retard:
        sujet = "la carte du jour est sortie en retard"
        lignes = [f"Ce {jour}, la carte n'est sortie que vers {heure} : GitHub a lancé le calcul trop tard. "
                  "Elle est en ligne, il n'y a rien à faire."] + [ECHECS[nom] for nom in echecs]
    else:
        sujet = "un travail de la nuit a échoué"
        lignes = [ECHECS[nom] for nom in echecs]
    lignes.append(f"Le journal : {lancement}")
    return {"sujet": f"Champimétéo : {sujet}", "texte": "\n\n".join(lignes),
            "html": "".join(f"<p>{html.escape(x)}</p>" for x in lignes)}


def main() -> int:
    cle = os.environ.get("BREVO_CLE", "").strip()
    courriel = message(json.loads(os.environ.get("TRAVAUX") or "{}"), os.environ.get("LANCEMENT", ""),
                       datetime.now(PARIS))
    if courriel is None:
        print("Veille : rien à signaler.")
        return 0
    print(f"Veille : {courriel['sujet']}.")
    if not cle:
        print("Veille : secret BREVO_CLE absent, personne n'est prévenu.")
        return 0
    expediteur = os.environ.get("LETTRE_EXPEDITEUR", "").strip() or "lettre@champimeteo.fr"
    envoyer(cle, expediteur, courriel, [adresse_du_compte(cle)], "")
    return 0


if __name__ == "__main__":
    sys.exit(main())
