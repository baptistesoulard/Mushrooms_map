"""Paramètres partagés : chemins, département, résolution des grilles."""
import os
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
DATA = RACINE / "data"            # versionné : habitat statique, caches de validation
CACHE = RACINE / "cache"          # non versionné : téléchargements bruts
SITE = RACINE / "site"
SITE_DATA = SITE / "data"         # généré chaque jour, jamais versionné

DEPARTEMENT = "74"
NOM_DEPARTEMENT = "Haute-Savoie"

# Grille de calcul : 72 m en Web Mercator, soit 50 m au sol à 46° N. Le site, à usage
# personnel (décision du 2026-10-31), publie l'indice à cette résolution.
PAS_FIN = 72.0
# Zones de 250 m (5 × 5 cases) : pluie de la fenêtre dans la fenêtre d'une case, et test
# d'habitat de la validation (positions connues à 1 km près). Les bords de grille sont
# calés sur ce pas pour que le regroupement tombe juste.
FACTEUR_ZONE = 5
# Les zones de 250 m et l'aperçu prennent ce quantile de leurs cases (2026-12-06 ; le maximum avant) :
# un haut de distribution, pour qu'une case isolée ne colore pas toute une zone.
HAUT_ZONE = 0.8
PAS_ZONE = PAS_FIN * FACTEUR_ZONE

# Marge autour du département, pour que les cases du bord aient leurs voisines.
MARGE_M = 1500.0

USER_AGENT = "Mushrooms_map/0.1 (+https://github.com/baptistesoulard/Mushrooms_map)"
# Le site publié (champimeteo.fr depuis le 2026-11-06) : la garde de la nuit et les aperçus de
# partage regardent cette adresse. La variable du dépôt SITE_ADRESSE peut la remplacer
# pour tout le workflow (CHAMPI_ADRESSE).
ADRESSE = (os.environ.get("CHAMPI_ADRESSE") or "https://champimeteo.fr/").rstrip("/") + "/"

# La lettre de la pousse (audit du 2026-12-20) : l'adresse où poste le formulaire d'inscription, celle
# du service d'envoi, qui garde les inscrits, confirme l'adresse et désinscrit. Vide (variable du dépôt
# LETTRE_FORMULAIRE non renseignée) : aucun formulaire n'est écrit.
LETTRE = os.environ.get("CHAMPI_LETTRE", "").strip()
# Les alertes par e-mail : proposées dans le formulaire une fois l'attribut ALERTE créé chez le service
# d'envoi (variable du dépôt LETTRE_ALERTES = oui), sinon le choix serait perdu en route.
ALERTES = os.environ.get("CHAMPI_ALERTES", "").strip().lower() == "oui"
# La mention des alertes (formulaire et e-mail) : la pastille, puis le texte complet.
GRATUIT = "Gratuit jusqu'à fin août 2027"
GRATUIT_DETAIL = ("Cette fonction est gratuite au moins jusqu'au 31 août 2027. Elle pourra ensuite devenir payante. "
                  "Vous serez prévenu avant, et rien ne sera débité automatiquement.")

# Carte fine (cases de 50 m) chiffrée, `chiffre.py` et `site/fin.js` : sel et coût de PBKDF2-SHA256.
# Les changer change la clé : chacun redonne le mot de passe.
FINE_SEL = "champimeteo/carte-fine/1"
FINE_ITERATIONS = 600_000
