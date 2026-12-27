# CLAUDE.md — ce qu'il faut savoir avant de toucher au dépôt

État courant et règles. Pas de chiffre qui bouge avec les données ici : les résultats de
validation vivent dans `data/validation.json`, les décisions datées dans les commits.

## Le projet

**Champimétéo** (nom du site depuis le 2026-11-06 : `pages.NOM`, titres des pages écrites à la
main, manifeste), sur champimeteo.fr : carte des forêts de France métropolitaine favorables aux
champignons (`especes.ESPECES`), aujourd'hui et à J+7. **Indice = habitat × météo** (`champi/modele.py`),
calculé par cases de 50 m, montré au public par zones de 250 m (cases de 50 m avec mot de passe). Né en Haute-Savoie (2026-10-30), étendu à la France le 2026-10-31 ; bolet
bai et lactaire délicieux ajoutés le même jour (bois acides du bocage, pinèdes du littoral) ;
chanterelle en tube, oronge et hygrophore de mars le 2026-11-01, avec deux espèces des champs
(coulemelle, rosé des prés) calculées par département et par commune seulement ; sparassis crépu le
2026-11-17 (au pied des pins ; photo le 2026-12-06 ; ni vérification ni climatologie tant que
le workflow « Validation » n'a pas tourné : la fiche montre
« pas encore vérifiée »).

```
champi.france (habitat.yml, rarement) → release « habitat » (blocs PNG, échantillon) — jamais dans git
champi.depot + champi.export_france (carte.yml, chaque nuit) → site/data/ + pages du matin
  → champi.zones (data/zones/, 250 m) → champi.chiffre (habitat/fin/, 50 m chiffré) → GitHub Pages (+ hébergeur à soi)
site/modele.js : le navigateur calcule l'indice des blocs affichés (zones, ou cases déchiffrées par site/fin.js)
champi.validation (à la main, France et trois régions ; workflow « Validation » lancé à la main, avec la climatologie)
  → data/validation.json (versionné) → copié par l'export
```

## Règles

- **Les seuils vivent dans `champi/especes.py` et nulle part ailleurs.** Le site les relit
  depuis `especes.json` (calcul, fiche, fenêtre d'une case) : aucun seuil en dur en JS.
- **Le calcul existe deux fois, en Python (`modele.py`, `export_france.CalculChamps`) et
  en JS (`site/modele.js`)** : `tests/test_modele_js.py` vérifie l'égalité case par case
  (Node). Toute modification de l'un passe par l'autre et par ce test.
- **Les règles ne se règlent pas sur les observations.** Elles sont trop peu nombreuses
  (une centaine par espèce au mieux) : on vérifie, on ne règle pas. Changer un seuil exige
  une raison mycologique, pas un meilleur AUC. L'étalonnage d'un instrument (la pluie face
  aux pluviomètres) n'est pas un réglage : il se valide hors échantillon.
- **Indice, pas probabilité.** Ne jamais écrire « probabilité » ni « chance de trouver ».
- **Un produit, pas une moyenne** : chaque facteur peut fermer la porte (gel, hors saison).
- **Classes à seuils fixes** (`modele.CLASSES`), jamais des quantiles : un jour sans pousse
  doit donner une carte pâle. Six classes en marches de 15 points depuis le 2026-11-02
  (« Excellent » dès 0,70) ; une couleur `--classe-k` par classe visible, reprise par
  `partage.CLASSES` (tests). Le verdict d'un département compte les forêts à 0,40 et plus
  (`redaction.SEUILS_NIVEAU`) : « bon » dès 30 % de sa forêt depuis le 2026-11-07 (15 % avant ;
  choix de rédaction, mesuré sur l'export du jour : chanterelle en tube de 66 à 50 départements,
  pied-de-mouton de 91 à 86, sa forêt dépassant 0,40 aux trois quarts presque partout).
  **Deux échelles, deux vocabulaires (2026-12-06)** : la carte nomme les classes d'une case (Faible,
  Moyen, Bon, Très bon, Excellent) ; un département, une zone ou une forêt a un VERDICT (hors saison,
  défavorable, possible, par endroits, favorable : `pages.NIVEAUX_COURTS`, `carte.js NIVEAU_COURT`,
  `redaction.NIVEAUX`). Jamais « bon » pour un verdict : le même mot y désignait deux couleurs.
- **Ce qui est habituel à cette date** (`climatologie.py` → `data/climatologie.json`, versionné,
  recalculé à la main après la validation) : par espèce et par décade, la part des jours où sa
  météo (indice sans l'habitat) atteint 0,5, sur la météo passée de la validation. Affiché à côté
  du verdict (« en ce moment », pages des départements : « météo favorable 7 années sur 10 à cette date »), parce
  qu'un verdict ne dit pas s'il est ordinaire (le pied-de-mouton « bon » dans 95 départements début
  novembre, question de l'utilisateur du 2026-11-02). Un repère pour le lecteur : aucune règle ni
  aucun seuil n'en dépend.
- **Saison typique (2026-12-06)** (`saison_typique.py` → `data/saison_typique.npz`, versionné, refait à
  la main par `python -m champi.saison_typique`, ~10 min de réseau, possible depuis le cloud) : par espèce et
  par mois, la météo (saison × pluie × sol × gel, ensoleillement nul) MOYENNE des jours de ce mois sur
  `ANNEES` (trois années complètes : une seule dépend trop de sa météo), sur la grille ERA5 de 0,25° et à
  sept altitudes (la température ne se corrige pas après la moyenne). Moyenne de l'indice = habitat ×
  moyenne de la météo : l'export la multiplie chaque nuit à l'habitat de l'échantillon (`export_france.Typique`
  → `apercu/<code>_t<mois>.png`, `vue[_fine]/t<mois>.png`, `communes/<code>_t<mois>.png`, et
  `typique/<code>_<mois>.png`, la table) ; la carte lit « t10 » comme un jour de plus et calcule les zones
  (et les cases de la carte fine) avec `modele.meteoTypique` (test Python/JS). **La carte s'ouvre toujours sur
  le jour (2026-12-23, remplace la bascule seule du 2026-12-06, qui se lisait comme la carte d'aujourd'hui)** :
  quand elle est vide pour l'espèce (`carte.json` `typique.especes[code].calme` : aucun département « par
  endroits »), le bandeau le dit (« Presque rien aujourd'hui ») et propose le mois courant s'il pèse au moins la
  moitié du meilleur mois de l'espèce, sinon le meilleur ; un lien `jour=typique` ou `typique-10` (pages des
  départements) l'ouvre d'emblée. En saison typique, la case dit « en septembre, d'habitude ». Le
  panneau (verdicts, semaine) reste au jour. Aucune règle ni aucun seuil n'en dépend. À avancer d'un an
  (`ANNEES`) chaque janvier, puis relancer.
- **Public à 250 m, fin à 50 m sous mot de passe (décision du 2026-11-06, remplace « site
  personnel à 50 m, non indexé » du 2026-10-31)** : une carte publique à 50 m enverrait tout le
  monde aux mêmes coins. Le site est indexé (`pages.INDEXER`, `robots.txt`, plan du site) et la
  carte de tous est en ZONES de 5 × 5 cases (`zones.py` → `data/zones/<bloc>.png`) : par espèce,
  le HAUT de la distribution de l'habitat de la zone (`config.HAUT_ZONE`, 80e centile au rang le plus
  proche, `modele.haut_par_groupe`, depuis le 2026-12-06 ; le maximum d'avant colorait presque toute
  la forêt ; forêts hors urbain et zones protégées), l'altitude et
  l'ensoleillement moyens, deux drapeaux ; le navigateur y multiplie la saison et la météo
  (`modele.js`, `cases.habitat`, test Python/JS). Jamais rien de plus fin en clair : les couches
  a, b, d des blocs sont chiffrées chaque nuit (`chiffre.py`, AES-256-GCM, clé PBKDF2 du secret
  `CARTE_FINE_MOT_DE_PASSE` créé par l'utilisateur, jamais dans git ni la conversation) puis
  retirées en clair, secret ou non ; la couche c (communes, zones protégées) reste en clair. Le
  navigateur déchiffre (`site/fin.js`, WebCrypto) et garde la clé (`champi-carte-fine`), pas le
  mot de passe. Un seul mot de passe partagé : le changer = changer le secret, l'adresse des
  fichiers change (`habitat/fin/<id>/`), chacun le redonne. **Lien d'accès (2026-11-08)**, pour un
  proche peu à l'aise avec l'informatique : `carte/#fine=<clé en hexadécimal>` (`fin.lienAcces`,
  `chiffre.lien`), envoyé par « Envoyer le lien d'accès » une fois la carte fine ouverte ; la carte
  garde la clé et la retire de l'adresse. Il vaut
  le mot de passe sans le révéler, et meurt avec lui. « Revenir aux zones » demande confirmation.
  Exploration et fenêtre d'une case (essence, roche, pente) : carte fine seulement. Limite assumée : la release « habitat » (données
  ouvertes retraitées) et le code restent publics ; la protection vise la carte affichée, pas un
  développeur décidé. Aucune observation publique ponctuelle n'est affichée. Un passage éventuel
  en service payant est décidé ailleurs : voir `CLAUDE.local.md` s'il existe.
- **Carnet et département sans réseau (2026-12-26)**, pour l'appli ajoutée à l'écran d'accueil.
  « Mon carnet » (`carnet.js`, onglet Mes outils) : un point, une date, une espèce, une note, gardés
  dans le navigateur seulement (`champi-carnet`), noté depuis la fenêtre d'une case ou à sa position ;
  sauvegarde et restauration par fichier. Ni groupe, ni synchronisation, ni envoi. Les coins d'avant
  (`champi-coins`) y sont repris une fois, les siens seulement. « Télécharger mon département »
  (`horsligne.js`, un seul à la fois) : données du jour, résumés, zones, communes, cases de 50 m
  chiffrées avec la carte fine, et le plan IGN (Licence Ouverte, WMTS sans limite de débit) jusqu'au
  zoom 13, ou 14 (« plan plus détaillé »), recompressé en JPEG (13 Ko au lieu de 100) ; les données se
  refont à l'ouverture quand la carte en ligne est plus récente. `sw.js` la sert quand le réseau
  manque et agrandit l'image gardée de plus près. Rien n'y entre sans ce bouton. Test.
- **Mention de gratuité (2026-12-27)** : « Gratuit jusqu'à fin août 2027 » (`details.gratuit`, texte complet au
  toucher) à côté du téléchargement du département, des jours à venir de la carte (un jour après aujourd'hui
  choisi) et des alertes. Pas sur « Mon carnet », aucun prix sur le site.
- **Pas de notifications push (décision du 2026-11-27)** : ni `alertes.js`, ni `champi/alertes.py`, ni
  secrets VAPID ou ALERTES, ni pywebpush. La lettre du jeudi et les alertes par e-mail (plus bas) en
  tiennent lieu. La synchro et le groupe des anciens
  coins restent retirés. L'accueil renvoie encore un ancien lien `#depot=…` vers la carte, qui l'ignore.
- **La position est demandée à l'ouverture** (choix de l'utilisateur, 2026-10-31) pour se
  placer sur son département, sauf si le navigateur l'a déjà refusée (`navigator.permissions`) :
  on n'insiste pas, le bouton dit comment réautoriser. Elle est suivie tant que la page est
  visible, ne change jamais un département choisi entre-temps et ne quitte pas l'appareil.
  Le département vient de la commune de la case (blocs d'habitat).
- **Pages du matin** (`pages.py` pour le socle : en-tête, pied, état national) : l'accueil et
  « en ce moment » (`pages_accueil.py`), les fiches espèces (`pages_especes.py`), le calendrier
  (`pages_mois.py`), les départements (`pages_departements.py`). Réécrites chaque matin par l'export,
  hors git (`site/index.html`, `en-ce-moment.html`, `especes/`, `calendrier/`, `departements/`), lisibles sans
  JavaScript, testées sur des résumés fabriqués (`tests/test_pages_accueil.py`, liens compris).
  Aucun coin : départements, altitudes, communes, comme le panneau. Rien en dur : seuils et
  saisons viennent des règles, les chiffres de fiabilité de `validation.json`. Indexées
  (`INDEXER`, vrai depuis le 2026-11-06 : il ouvre les pages, écrit `sitemap.xml` et
  `robots.txt` ; les pages écrites à la main suivent, test).
- **Référencement (2026-11-07)** : chaque page a une adresse canonique (pages écrites à la main
  comprises : la carte en a UNE, sans paramètres ; un choix y va derrière un « # »,
  `carte/#departement=85&espece=cepe&jour=…`, toujours par `pages.lien_carte` : en « ? », avant le
  2026-12-22, les pages du matin publiaient dix mille adresses datées par nuit, que Google visitait à
  la place des vraies pages ; `robots.txt` ferme les anciennes, test) et ses données structurées JSON-LD (`pages.donnees_structurees` : `WebSite` sur
  l'accueil, fil d'Ariane, `WebPage` daté, `FAQPage` des départements). Le plan du site date les
  pages du matin (`lastmod`) et liste les pages écrites à la main, jamais `404.html` (servie par
  GitHub Pages à toute adresse inconnue, `<base href="/">`, `noindex, follow`). Une page
  département répond à la recherche qu'on tape : « Où trouver des champignons en Vendée (85) cette
  semaine » (titre sans date depuis le 2026-12-13, le H1 le reprend ; la date est dans la page et le JSON-LD ;
  titres de 60 caractères au plus et descriptions de 160 au plus pour les 96 départements, test : `titre_page`
  laisse « cette semaine » quand la place manque, `description_page` donne la réponse du jour DATÉE, Google la
  gardant parfois des semaines, puis les plus grandes forêts, 2026-12-22 ; préposition de chaque département : `pages.dans`), chiffres de tête,
  questions fréquentes répondues avec les chiffres du jour (le texte du JSON-LD est celui de la
  page, test), départements voisins (`carte_departements.voisins`, tirés des contours versionnés) et une
  phrase de sources en bas (`pages_departements.sources` : IGN, BRGM, Open-Meteo, ONF avec des forêts nommées ;
  renvoi aux licences et à la méthode, 2026-12-13).
- **Forêts publiques nommées (décision du 2026-11-07)** : la page d'un département nomme ses forêts
  publiques d'au moins 100 ha (`forets.py` → `data/forets_publiques.json.gz`, versionné, refait par
  `python -m champi.forets` : BD TOPO `foret_publique`, d'après l'ONF, contours simplifiés à 100 m),
  chacune jugée chaque nuit sur ses cases libres de l'échantillon comme un département
  (`export_france.verdict_foret`, `redaction.niveau`) : tableau « Où chercher : les forêts
  publiques » (après les champignons de la semaine depuis le 2026-11-14, test ; quand rien ne pousse nulle part,
  les grandes forêts avec leur propriétaire et leur surface, 2026-12-22), questions fréquentes,
  description. Toujours la forêt entière, jamais une parcelle ;
  jamais une forêt privée ; les zones protégées restent hors calcul, et la page rappelle qu'une
  forêt publique peut avoir sa réserve ou son arrêté. Remplace « aucun coin » pour ces seules forêts.
  Les noms de la BD TOPO se lisent en français (`forets.nom_propre` : « de le-Sen » → « du Sen », sans
  R.T.M. ni numéro de site ; test sur tout le fichier). Quand quelques-unes font mieux que leur
  département (`forets_devant`), la tête de page, les chiffres, les questions et la description le disent :
  la page ne se contredit pas (2026-12-22, test).
- **Droit de cueillir (2026-12-22)** : en forêt publique, l'autorisation est présumée jusqu'à 5 litres, sauf
  règle locale plus stricte (article R163-5 du Code forestier) ; mêmes mots sur `avant-de-partir.html`, la
  carte, les questions fréquentes et les pages des départements. Jamais « autorisé » tout court.
- **Adresses lisibles (2026-11-07)** : `departements/vendee/` (`pages.chemin_departement`, nom sans
  accents), `especes/pied-de-mouton/` (`pages.chemin_espece`, des tirets). Les anciennes adresses
  (`departements/85.html`, `especes/pied_de_mouton.html`) restent écrites chaque matin en pages de
  renvoi (`pages.renvoi` : refresh immédiat, canonical, `noindex, follow`) : liens partagés et applis
  installées continuent de marcher. `carte.json` donne la page de chaque département
  (`page`) : le JavaScript ne fabrique pas d'adresse.
- **Pages légères (2026-11-08)** : « en ce moment » met la semaine en tableau d'abord, puis « Où,
  aujourd'hui » : une ligne par espèce qui pousse (`pages_accueil.ou_aujourdhui` : cinq départements, les autres
  repliés mais liés), et l'année de celles qui sont hors saison ; une page département ne détaille que les espèces qui ont au moins un jour
  favorable, les autres tiennent en une phrase (le tableau de la semaine les montre toutes).
- **Fiches espèces (2026-11-08)** : plus de liste des départements du jour (l'accueil et « en ce
  moment » la donnent, la fiche renvoie à la carte) ; « Où il pousse », « Astuces pour le trouver »,
  la saveur en étoiles (en tête, et sur la liste des espèces) et « En cuisine » à la fin, tirés de
  `portraits.py` (un portrait par espèce, test ; rien pour le calcul, rien dans `especes.json`).
  Exception assumée aux textes courts : c'est ce qu'on vient y lire.
- **Fiches sans carte (2026-12-24)** (`complements.py`) : cèpe d'été et cèpe bronzé (comptés avec le
  « Cèpe », dont la fiche mène à eux), mousseron de la Saint-Georges et pleurote en huître (essayés puis
  écartés de la carte : l'indice ne les datait pas nettement mieux que le calendrier). Ni règle, ni
  seuil, ni verdict ; leur saison ne sert qu'à la fiche (celle du pleurote finit l'année suivante).
  Listées sous « Aussi à chercher » sur la page des espèces ; hors calendrier, lettre et carte. Test.
- **Calendrier (2026-11-14)** : `calendrier/` et une page par mois (`calendrier/novembre/`,
  `pages.chemin_mois`, `pages_mois.py`), pour les recherches « quels champignons en novembre » : les
  espèces en pleine saison (photo, saveur, milieu, une astuce) puis en début ou fin de saison, d'après
  `pages.mois_saison` (le tableau de la page des espèces, dont chaque mois mène à sa page) ; un mois
  creux dit ce qui dure au sud (`modele.dates_saison` à `LAT_SUD`, Perpignan) et ce qui revient. Liens :
  pied de page (`pages.PLAN`), accueil (« Les champignons de novembre »), page des espèces. Test.
- **Portraits des départements (2026-11-14)** : `terroirs.py`, dix départements (Haute-Savoie, Isère,
  Jura, Doubs, Vosges, Corrèze, Puy-de-Dôme, Dordogne, Landes, Gironde : faute de chiffres de recherche
  publiés par département, les grandes régions à champignons pondérées par la population ; la Search
  Console dira lesquels ajouter). Forêts, espèces, où chercher, bon à savoir, à l'échelle des massifs et
  des grandes forêts publiques ; une ligne commune renvoie aux arrêtés et à la mairie, rien de
  réglementaire au cas par cas. Après les champignons de la semaine, avant les forêts publiques (test).
- **Revenir et être prévenu (2026-12-20)** : la **lettre de la pousse** (`pages.formulaire_lettre`) : e-mail et département (l'espèce sur les fiches ; sur l'accueil, sous la une, depuis le 2026-12-20) ; hors d'une page département, plusieurs départements ou une région entière (liste groupée par région, étiquettes de `pages.js`, codes joints par des virgules dans `DEPARTEMENT`, 15 au plus), postés au formulaire Brevo (`config.LETTRE`, variable du dépôt `LETTRE_FORMULAIRE`), qui garde la liste, confirme l'adresse et désinscrit ; sans elle, aucun formulaire n'est écrit. Champs nommés comme Brevo (`EMAIL`, `DEPARTEMENT`, `ESPECE`, piège `email_address_check`) ; déclarée dans `a-propos.html`. Sur l'accueil, à côté du formulaire, un avant-goût (2026-12-21) : l'en-tête et un département d'une lettre en image (`img/lettre-exemple.jpg`, verdicts inventés d'octobre, à refaire si la mise en page de la lettre change ; test). « Prévenez-moi quand ça repousse » quand rien ne pousse, « le week-end, chaque jeudi » sinon. Hors saison, une page département dit la **prochaine pleine saison** de ses espèces (`prochaines_saisons` : `modele.dates_saison` à sa latitude, sans les espèces de montagne là où il n'y en a pas : l'hygrophore de mars seulement si ses forêts dépassent 600 m, 2026-12-22) et renvoie à la saison typique. Samedi et dimanche marqués dans les semaines (`pages.classe_jour`, `we`). **L'envoi du jeudi** (`lettre.py`, job `lettre` de `carte.yml`, après la publication) : le jeudi de la carte, lit la carte EN LIGNE et les contacts de la liste Brevo (`LETTRE_LISTE`), un e-mail par groupe d'abonnés aux mêmes choix (API transactionnelle, secret `BREVO_CLE` créé par l'utilisateur), seulement si un de leurs départements a une espèce « par endroits » ou mieux samedi ou dimanche ; une fois par semaine, et sans seconde fois pour personne (2026-12-22) : chaque appel réessaie quand un service ne répond pas (`lettre.ATTENTES`, une clé évite le doublon), chaque paquet parti est retenu aussitôt (identifiants Brevo, cache `lettre-<semaine>-…`), et le départ suivant du workflow, vendredi compris, ne reprend que les autres ; de jour seulement (`lettre.DE_JOUR`, 7 h à 22 h à Paris : la carte sort souvent la nuit), comme la lettre de bienvenue ; lien et en-tête de désinscription (`LETTRE_DESINSCRIPTION`), expéditeur `LETTRE_EXPEDITEUR` (défaut lettre@champimeteo.fr). « Votre champimétéo du week-end » (titre et objet), et sous chaque département la frise des 7 jours de ses espèces annoncées, en cellules de tableau au format du tableau `.semaine` du site (cases arrondies bordées de `--trait`, « – » hors saison, dates, week-end souligné à l'accent) aux couleurs des verdicts (`lettre.frise`, `lettre.FRISE` la retire, couleurs = `partage.NIVEAUX_COULEURS`, test). Mise en page de messagerie (tableaux, styles en ligne, 600 px, blocs qui passent l'un sous l'autre sur téléphone) : aplat vert avec l'accroche, par département les espèces en vignettes (les dessins du site en PNG, `img/especes/<code>-dessin.png`, rendus depuis les SVG par un navigateur : Gmail n'affiche pas le SVG, et un dessin n'a aucun crédit à afficher ; à refaire si un dessin change, test) avec leurs verdicts du week-end, la frise, « Où chercher » (altitude et trois communes des résumés, comme le panneau) ; un ⚠ à côté de chaque espèce qui a un vrai sosie, et les sosies en encart « Sosies à connaître » juste avant l'avertissement d'identification, une ligne par espèce (première phrase des `confusions` de la fiche ; rien quand elle dit « Peu de sosies », `sosie_a_connaitre` ; 2026-12-21, ils prenaient trop de place sous chaque espèce) ; puis l'astuce de la semaine (une ligne : les astuces de `portraits.py` des espèces annoncées, tour à tour selon la semaine, `astuce_de_la_semaine` ; jamais l'oronge, `JAMAIS_A_LA_UNE`) et le baromètre national (`lettre.barometre` : départements « par endroits » ou mieux par espèce, `BAROMETRE` le retire ; l'envoi lit alors tous les résumés) avec la carte de France du jour. Lisibilité (2026-12-21) : « Vos départements ce week-end » une fois en tête (plus de « Votre département » sur chaque bloc), la légende de la frise une seule fois, des blocs séparés par un filet épais de papier ; un en-tête `X-Entity-Ref-ID` neuf à chaque envoi, sinon Gmail range la lettre dans le fil de la précédente et replie (« ••• ») ce qui se répète, mise en page perdue. **La lettre de bienvenue (2026-12-21)**, même hors saison (`lettre.bienvenue`, `python -m champi.lettre bienvenue`, job `lettre` de chaque nuit) : l'inscription confirmée, puis UN tableau (une ligne par espèce, huit au plus, une colonne par département, quatre au plus, les autres en une phrase ; 2026-12-21, une liste par département se répétait) : le verdict des espèces qui poussent déjà, « en saison » en gris quand c'est leur période mais que rien ne pousse (une phrase l'explique ; jamais « en saison · défavorable »), sinon leur prochaine pleine saison (`modele.prochaines_saisons`, déplacée des pages départements : la règle du calcul, rien d'écrit à la main ; `redaction.vers_date`), et trois renvois au site. Aux contacts de la liste arrivés depuis moins de trois jours (`nouveaux`, `createdAt` de Brevo) et pas encore accueillis : leurs identifiants Brevo vivent dans le cache d'Actions `bienvenue-…`, jamais dans git ; le job installe numpy pour elle. Essai à la main (`lettre_essai`) : à l'adresse du compte Brevo seulement, avec aussi une lettre de bienvenue (objet « [Essai] ») ; quand rien ne pousse, la même mise en page sur des verdicts inventés (`lettre.exemple`, objet « [Essai, verdicts inventés] », bandeau en tête). Aucune adresse dans le journal (dépôt public). Test.
- **Alertes par e-mail (2026-12-26)** (`lettre.py`, `python -m champi.lettre alertes`, job `lettre`) : en plus
  de la lettre du jeudi, n'importe quel jour, à qui l'a demandé. Attribut Brevo `ALERTE` : « 3 » (« par
  endroits ») ou « 4 » (« favorable »), suivi des espèces choisies (« 4:cepe,girolle » ; aucune : toutes).
  Un e-mail quand une de ces espèces ATTEINT ce verdict aujourd'hui dans un département de l'abonné ; un
  retour n'est annoncé qu'après 7 jours sous le seuil (`REARMEMENT`), 3 jours au moins entre deux alertes
  (`ECART_ALERTE`), 200 e-mails par jour au plus (`ALERTES_PAR_JOUR`, sous les 300 de Brevo gratuit), le
  reste le lendemain ; de jour seulement ; le jeudi, rien (la lettre part, et ce qu'elle annonce est retenu
  comme dit). Ce qui est déjà annoncé : identifiants Brevo dans le cache d'Actions `alertes-…`, jamais dans
  git. Variable du dépôt `LETTRE_ALERTES` = `oui` : propose le choix dans le formulaire et lance l'envoi ;
  à ne poser qu'une fois l'attribut `ALERTE` créé chez Brevo et ajouté au formulaire. Test.
- **Sosies sur les pages départements (2026-12-12)** : « Attention aux sosies » (après les champignons de
  la semaine) et une question fréquente reprennent, pour les seules espèces détaillées de la page, les
  `confusions` et l'`avertissement` de leurs fiches (`pages_departements.sosies`), avec le rappel de faire
  contrôler la récolte par un pharmacien ou une société mycologique. Rien d'écrit deux fois.
- **Textes courts (2026-11-08), sur tout le site** : une légende reste une légende (pastilles,
  `legende-semaine`), jamais une phrase ; une explication tient en une phrase ; le calcul s'explique
  une fois, sur `methode.html`, et les autres pages y renvoient (« Calculé le … », sans redire sur
  quoi). Pas de 46° N ni de Hopkins hors de la méthode : « au centre de la France ; au sud, plus tôt
  au printemps et plus tard à l'automne » (`pages_especes.CENTRE`, `SUD`).

- **Images de partage** (`partage.py` → `data/partage/`) : l'aperçu des liens dans les
  messageries (`og:image`, 1200 × 630), la carte du jour (la meilleure espèce de chaque pixel
  de 1,15 km, jamais plus fin) et la semaine. Leur adresse change à chaque export
  (`pages.image_partage`) : les messageries gardent longtemps l'image d'une adresse déjà vue.
  Couleurs = jetons de `style.css` (test). Police DejaVu sur les serveurs de GitHub, repli sur
  celle de Pillow. Le bouton Partager (`site/partage.js`) : la feuille de partage du téléphone,
  sinon le lien copié.
- **Classement national « surtout … »** : par surface de forêt aux bonnes conditions
  (`pages.surface_bonne`), pas par indice moyen, qui met en tête Paris et la petite couronne
  (quelques bois suffisent à la moyenne). « Où chercher en France » sur la carte garde l'indice
  moyen, et le dit.
- **La carte vit sous `/carte/` depuis le 2026-11-01**, avec `<base href="../">` : tout ce
  qu'elle charge (scripts, données, habitat, `sw.js`) reste à la racine, où est l'accueil. Les
  anciens liens de la racine (`?departement=…`, lien de groupe `#depot=…`, appli installée
  avant, figée sur la racine sur iPhone) sont renvoyés à la carte par le script de tête de
  l'accueil (`pages_accueil.RENVOI`). Le manifeste démarre sur `carte/` et garde l'identité
  d'avant (`"id": "/Mushrooms_map/"`) pour que les applis installées se mettent à jour. La
  carte lit `#departement=&espece=&jour=` (une date) et `#autour` (centrer sur la position), et
  toujours les mêmes en « ? » (liens d'avant le 2026-12-22) ; un autre lien ouvert dans le même
  onglet la recharge (`hashchange`).
- **Espèces des prés** (`Espece.milieu == "pre"` : coulemelle, rosé des prés) : jamais de carte
  case par case, les prés sont presque tous privés (décision du 2026-11-01). Calculées chaque
  matin sur l'échantillon des prés (`prairies.py` → `data/prairies.npz`, versionné : un point
  tous les 576 m dans les prairies, pelouses et mosaïques agricoles de Corine Land Cover, avec
  altitude et commune), publiées dans les résumés par département et par commune comme les
  autres (pages, semaine, images). Affinités par milieu (`prairies.MILIEUX`), pas
  d'essence, de roche ni de pente. Sur la carte, COMMUNE PAR COMMUNE (jamais un pré) : l'indice
  moyen des prés de chaque commune (`export_france.indices_communes`, rien sous 25 ha de prés),
  publié en table (`data/communes/<espèce>_<k>.png`, peinte de près avec la couche « c » des
  blocs) et en aperçu (chaque pixel prend sa commune) ; un bandeau le dit. Vérifiées
  sur le seul moment (pas d'habitat à 50 m à tester). Le fichier porte l'empreinte des communes
  de l'habitat : un habitat refait avec une autre liste oblige à relancer `python -m champi.prairies`
  (sinon l'export saute ces espèces et le dit).
- **La carte, lot B (2026-11-01)** : la fenêtre d'une case en tuiles, l'indice sur 100 avec sa
  jauge aux seuils des classes et « ce qui limite » (`modele.partsHabitat`, dont le produit refait
  l'habitat : test) ; « Y aller » (`itineraire.js`, Google Maps, Waze, Plans : rien ne part avant le
  toucher) ; « Forêts publiques seulement ». « Que chercher ici ? » classe les espèces pour la zone
  affichée au même verdict que les départements (`export_france.Vue` → `data/vue/<jour>.png`, grille
  de 9,2 km, `ici.js` : test Python/JS). Sur téléphone, la carte plein écran et le panneau en feuille
  qui glisse du bas (`feuille.js`), une case touchée s'y ouvre. Présentation de première visite
  (`guide.js`, `champi-guide`) : UN écran depuis le 2026-11-11 (cinq avant la carte, c'était trop) :
  l'échelle des couleurs, comment s'en servir, l'avertissement, « Voir la carte » ; la visite guidée
  (trois écrans) à la demande, depuis cet écran ou « Revoir la présentation ». La demande de
  position suit sa fermeture.
- **Identité visuelle (2026-11-07)** : le logo est un cèpe en réserve dans une goutte de pluie (`icones.py`,
  une seule géométrie) : en ligne dans la barre, la goutte à l'accent et le cèpe aux couleurs du creux
  (le fond de la barre en mode sombre, classes `marque-*`), et en fichiers
  (`favicon.svg`, `favicon.ico`, icônes de l'appli) refaits par `python -m champi.icones` (test). Plus de
  champignon rouge à pois : il évoquait l'amanite tue-mouches. Le nom s'écrit « Champi » + « météo » à
  l'accent. Titres en garalde des systèmes (`--police-titre` : Palatino, Iowan, Noto Serif), aucune
  police téléchargée ni tierce. Un pied commun (`pages.pied_site`, entre
  `<!-- pied -->` et `<!-- /pied -->` sur les pages écrites à la main, sauf la carte ; même commande que
  la barre, test). La hauteur de la barre est `--hauteur-barre` ; `--barre` est la couleur des tranches
  d'altitude (le même nom pour les deux vidait la carte sur téléphone en mode sombre).
- **Charte, jetons (2026-12-06)** : trois arrondis (`--rayon-s`, `--rayon`, `--rayon-l`) et six
  tailles de texte (`--t-xs` à `--t-xl`, les titres à part) dans `style.css` ; pas de valeur en dur
  hors de ces jetons. Une seule largeur de page (`--largeur-page`, 1180 px, pied compris) depuis le
  2026-12-07 : le texte courant reste à 75 caractères.
  Contrastes AA : `--texte-3` à #6f6a5f ; texte foncé sur la classe 3. Verdicts
  sans couleur d'indice : hors saison presque blanc (`--niveau-0`), défavorable gris (`--niveau-1`), mêmes
  valeurs dans `partage.NIVEAUX_COULEURS` (test). Légende compacte sur la carte (`legende-carte` ; sur téléphone,
  au-dessus de la feuille repliée). Mode sombre : le plan gris inversé, l'indice posé sans mode produit
  (il disparaîtrait sur le sombre).
  **Accent vert sapin (2026-12-06)**, choisi sur maquettes contre le brun et un bleu : #2f5d3e en clair,
  #8fca9e en sombre (`--accent`, `icones.ACCENT`, `theme-color`, manifeste) ; l'accent n'est jamais une
  couleur de l'indice.
- **Charte « papier et sapin » (2026-12-20)**, choisie sur maquettes entre un carnet de terrain et une affiche :
  papier verdi (`--fond` #eceee2), encre bleu-noir (`--texte` #1d2530), filets d'encre, arrondis de 6, 10 et 16 px,
  grands titres de garalde (poids 500), aplat vert sapin (`--bande`, `--bande-texte`) pour la barre et le pied.
  `partage.py` reprend les jetons (test). Le sous-bois dessiné (`img/sous-bois*.svg`, `icones.py`) ne sert plus.
- **Pages sans décor (2026-12-22)**, choisies sur maquette par l'utilisateur, qui trouvait au site un air « fait par
  une IA ». Une page commence par sa RÉPONSE : le titre, puis `p.reponse` (`--t-xl`), la phrase qu'on est venu lire ;
  ni bandeau vert, ni sur-titre, ni petites capitales, ni ombre, ni carte « icône, titre, phrase », ni tuile de
  chiffres. Une section d'explication met son titre à gauche et son texte à droite (`pages.a_cote`, `.a-cote`) ;
  une liste d'espèces est une liste de lignes (`pages.nom_espece`), pas une grille de vignettes ; les réponses des
  questions fréquentes sont ouvertes. Ce qui se compare se montre : l'année d'une espèce en douze cases
  (`pages.rangs_saison`), sa semaine en huit. **Ces frises gardent leurs cases séparées et arrondies, l'initiale
  du mois, le mois ou le jour en cours entouré** : une bande continue a été essayée et refusée par l'utilisateur.
  Le 15, les huit centres antipoison et la marche à suivre ouvrent `avant-de-partir.html`, avant les conseils.
- **La carte d'un département sur sa page (2026-12-22)** (`figures.py` → `data/partage/carte-<département>.png`) :
  sa forêt en pixels de 1,15 km, jamais plus fin, sous son contour, liée à la carte. L'espèce la mieux placée
  aujourd'hui ; quand rien ne pousse, l'espèce et le mois où la saison typique couvre le plus de forêt, et la légende le dit.
- **Conçu en Haute-Savoie (2026-11-25)** : « Conçu en Haute-Savoie, pour toute la France » dans le
  pied commun, « D'où vient le site » dans
  `a-propos.html`, chacun avec un lien vers `departements/haute-savoie/` (le poids de la page). « Conçu », pas « fabriqué » ni « hébergé » : GitHub Pages est aux
  États-Unis. Jamais le nom de l'auteur (choix du 2026-11-24).
- **Barre du haut, sur toutes les pages** (`pages.barre`, rubriques `pages.BARRE`) : les pages du
  matin l'écrivent ; celles écrites à la main (`pages.STATIQUES`, la carte comprise) la portent
  entre `<!-- barre -->` et `<!-- /barre -->`, réécrite par `python -m champi.pages barre` (test).
  Sur écran étroit, un menu qui s'ouvre sans JavaScript. Devant elle, « Aller au contenu », visible au clavier
  seulement ; le contenu de chaque page est un `<main>` (tests, 2026-12-22).
- **Dessins et photos des espèces** : un dessin SVG par espèce (`site/img/especes/<code>.svg`, fait
  main : liste de la carte, pages) ; une photo de Wikimedia Commons, l'image de l'article de
  Wikipédia (`python -m champi.photos` → `<code>.jpg` et `data/photos.json`), licences libres
  seulement et CRÉDITÉE partout où elle paraît. Une photo aide à chercher, jamais à identifier.
- **Deux gris un jour sans rien (2026-12-23)** (`partage.gris_fondus`, `pages.js`, `carte.js`) : sous un carré ou
  département sur vingt au-dessus de « défavorable », « hors saison » se peint du même gris (la limite de saison,
  une latitude, coupait la France d'une ligne droite). Les mots et les infobulles ne changent pas. Ce jour-là les
  endroits au-dessus sont cernés (`partage.amas`, quatre au plus ; contour des départements sur leur page).
- **Accueil** (`pages_accueil.page_accueil`), court depuis le 2026-12-19 : la réponse du jour et du week-end, UN
  bouton « Voir la carte », ce qui pousse ou ce qui revient, la carte de France, puis la lettre et tous les
  départements par région, liés, chaque région repliée (2026-12-23) sous une liste « Mon département », et le calcul en deux phrases (2026-12-22 : ni « Comment ça marche » en
  trois cartes, ni portes : la barre et le pied y mènent). La semaine et les questions fréquentes sont sur « en ce moment ».
  La carte de la une (2026-11-07) : l'espèce la mieux placée d'abord, des boutons pour les espèces
  aux bonnes conditions au moins par endroits (`especes_de_la_une`, six au plus) et « Toutes »,
  cachés sans JavaScript (`pages.js`, `uneCarte` : l'espèce de `champi-espece` d'abord) ; les
  images `partage/carte-france[-<espèce>].png` sont peintes sur le cadre Mercator des contours
  (`carte_departements.cadre_une`, `partage.carte_cadre`) et les départements s'y posent en SVG,
  chacun menant à `carte/?departement=…&espece=…`. Le cadre de `departements_carte.json` (absent
  du fichier d'origine) a été recalé le 2026-11-07 sur les communes des blocs ; `construire` l'écrit.
- **Page des départements** : une carte de France cliquable (`carte_departements.py` →
  `data/departements_carte.json`, contours ADMIN EXPRESS simplifiés à ~2 km, versionnés), chaque
  département au verdict de l'espèce et du jour choisis (dessins des espèces pour choisir, l'espèce
  vue sur la carte d'abord) ; sans JavaScript, l'espèce du moment aujourd'hui. Le classement à côté
  suit l'ordre de « surtout » (`pages.national`).
- **Jamais un lien dans un lien** : le navigateur coupe alors l'élément en morceaux (bug du
  2026-11-01, le crédit d'une photo dans une fiche cliquable). Une photo dans un lien n'a pas son
  crédit à côté (`figure_photo(..., credit=False)`), il est en bas de page ; le test d'intégration
  des pages générées le contrôle.
- **Les niveaux de la carte (2026-11-07)**, chacun avec son rôle : sous le zoom 8 (`SYNTHESE`),
  la vue France, chaque carré au verdict des départements, de 18,4 km au zoom 5 (`CARRES_GROS` :
  quatre carrés de 9,2 km regroupés dans le navigateur, pondérés par leur forêt), de 9,2 km au zoom 6
  (`data/vue`, comme la carte de l'accueil et « Que chercher ici ? ») puis de 4,6 km au zoom 7 (`CARRES_FINS`,
  `data/vue_fine`, `export_france.VUE_FINE`), rien sous `carre_min_km2` de forêt (5 % du carré) ;
  les espèces des prés gardent leurs communes ; Leaflet choisit ses tuiles au zoom ARRONDI et les
  retire au zoom exact : les seuils suivent le zoom arrondi ; du zoom 8 à 10,5, l'aperçu de 1,15 km, le haut de distribution
  de chaque pixel (`export_france.Apercu`, la règle des zones, `HAUT_ZONE` ; la moyenne diluée d'avant foncissait d'un
  coup au zoom 11) ; dès le zoom 11 (`DETAIL`), les zones de 250 m, pour tous ; avec la carte fine,
  les cases de 50 m dès le zoom 13 seulement (`FIN`, `carte.casesA`, décision du 2026-11-08 : du pixel
  de 1,15 km à la case de 50 m d'un coup, l'écart était trop grand ; chaque niveau fait ~4-5 pixels à
  son premier zoom), et la fenêtre d'une case suit ce qui est peint (zone avant, case après). Les
  coins et l'exploration gardent la case de 50 m dès le zoom 11. La légende de l'onglet Ici suit le
  niveau. Rien de plus fin que 250 m en clair.
- **La France seulement (2026-12-23)** (`carte.js`) : on ne dézoome pas au-delà de la vue qui contient
  la métropole et la Corse, ni ne s'en éloigne (`borner`) ; jusqu'au zoom 9, un voile à la couleur du fond
  couvre pays voisins et mer (devinables, pour se repérer : le plan IGN a ses noms dans l'image), et les
  couleurs des vues larges (carrés, aperçu) sont découpées au contour des départements, élargi de l'écart
  de sa simplification.
- **Le panneau de la carte** : l'espèce (un champ encadré avec sa flèche, pour qu'on voie qu'il se change,
  liste en boîte de dialogue, en saison d'abord ; le verdict dessous, hors du champ, 2026-12-23), le jour, puis quatre onglets — Ici (que chercher ici, légende), Département (verdict,
  semaine, altitude, communes, France), L'espèce (fiche), Mes outils (carte fine, exploration).
  **Jamais un département par défaut (2026-12-22)** : sans lien, choix gardé ni position, aucun n'est
  posé (`etat.departement` nul) ; le bouton de l'espèce nomme le jour et le département de son verdict,
  la liste des espèces dit la zone affichée, l'onglet Département demande de choisir. Une panne se dit
  sur la carte (`bandeau(true)`, classe `en-panne`), jamais les couleurs du choix d'avant sous un autre
  nom. Une liste refaite rend le focus du clavier (`refaire`, `data-cle`).
  Fonds : plan IGN grisé par défaut (l'indice ressort), relief (estompage IGN), photos ; le choix
  est gardé (`champi-fond`). L'indice a son calque (« indice ») en mode produit sur le plan et le relief
  (pas sur les photos) ; par-dessus, les contours des départements (calque « contours »,
  `departements_carte.json` publié par l'export) : les limites ENTRE départements seulement
  (`carte_departements.frontieres`, sans le littoral ni les frontières, qui doublaient le plan avec
  l'écart de la simplification), en trait fin, blanc sur les carrés de la vue France, sombre sur les
  pixels de la vue régionale ; le département choisi, côte comprise, en trait sombre épais. Deux
  précisions : ~2 km jusqu'au zoom 8,5 ; ~250 m dès le zoom 9 et jusqu'au zoom 13
  (`data/departements_fin.json`, versionné, tiré des communes des blocs d'habitat par
  `python -m champi.carte_departements fin`, sans réseau ; publié en `contours_fins/`, la carte ne
  charge que les limites et le département choisi). Le tracé à ~2 km s'arrête au zoom 11 :
  simplifiés à ~2 km, ils s'écarteraient des vraies limites de plus près), puis les marques
  (position). Les noms de lieux de l'IGN (`GEOGRAPHICALNAMES.NAMES`) ont été essayés
  par-dessus le 2026-11-07, puis retirés : doublés par ceux du plan, peu satisfaisants.
- **GitHub part en retard, ou pas du tout** : ses départs programmés sont « au mieux ». Mesuré de la
  mi-novembre à la mi-décembre 2026, celui de 23 h 20 UTC part 3 à 7 h en retard, jusqu'à 19 h les mauvais
  jours (la carte entre 11 h et 18 h, du 10 au 15 décembre). `carte.yml` prend donc un rendez-vous toutes les
  deux heures, dès 13 h 20 UTC la veille (2026-12-22 ; trois par nuit avant) : à l'heure, le job `verifier`
  (`champi/publication.py`, bibliothèque standard seulement) trouve la carte du jour en ligne et l'arrête en
  quelques secondes (avant 23 h UTC, `publication.jour_de_la_carte` donne encore la veille) ; en retard, il
  tombe dans la nuit et publie. Ceux d'après 23 h UTC publient même à l'heure ; le dernier, à 6 h 20 UTC, est
  pour la lettre, qui ne part pas la nuit. La concurrence se règle par job, pas par workflow : un départ qui
  s'arrête n'annule jamais un calcul en attente. Si le retard dépasse encore la nuit, le remède est un
  déclencheur extérieur (`workflow_dispatch` appelé par un service de cron, avec un jeton que l'utilisateur
  crée lui-même).
- **Veille (2026-12-22)** (`champi/veille.py`, job `prevenir`) : un e-mail à l'adresse du compte Brevo quand un
  travail de `carte.yml` échoue, ou quand un départ programmé trouve la carte encore absente après 7 h
  (`publication.RETARD`). Tout nouveau travail de `carte.yml` s'ajoute à ses `needs` et à `veille.ECHECS` (test).
  Elle ne voit pas une journée où GitHub ne lance rien.
- **Entretien (2026-12-22)** (`entretien.yml`) : GitHub coupe les départs programmés d'un dépôt public resté
  60 jours sans activité ; deux fois par mois, un commit vide sur main si le dernier a plus de 30 jours.
  Les bibliothèques ont des versions figées (`requirements*.txt`) : les avancer ensemble, par une PR.
- **Domaine `champimeteo.fr` (2026-11-06)**, servi par GitHub Pages (domaine déclaré dans les
  réglages Pages, pas de fichier CNAME : le déploiement passe par Actions ; DNS chez OVH). L'ancienne
  adresse `baptistesoulard.github.io/Mushrooms_map/` y renvoie ; le bandeau de déménagement est
  retiré. `config.ADRESSE` vaut le domaine (la variable `SITE_ADRESSE` peut la remplacer) : un
  site injoignable fausse la garde de la nuit. Un hébergeur en France
  plus tard ne change que le DNS : l'adresse, donc ce que gardent les navigateurs, reste la même.
- **Hébergeur à soi** (job `heberger` de `carte.yml`, en plus de GitHub Pages) : `rsync` par SSH du
  site déployé, rien ne tourne tant que la variable `DEPLOI_HOTE` est vide (`DEPLOI_COMPTE`,
  `DEPLOI_DOSSIER`, `DEPLOI_CONNU` = ligne de `ssh-keyscan` ; secret `DEPLOI_CLE`, créé par
  l'utilisateur). `SITE_ADRESSE` (→ `CHAMPI_ADRESSE` → `config.ADRESSE`) se renseigne en même temps :
  la garde et les aperçus regardent cette adresse. Changer d'adresse remet chaque
  navigateur à zéro (carte fine, préférences : le stockage suit l'adresse du site). Zones
  publiques et couches chiffrées ne changent pas avec l'hébergeur. Mentions légales (`a-propos.html`) : nom
  et adresse de l'hébergeur effectif.
- **Une page du jour porte sa date** (`pages.calcule_pour`, sur sa ligne « Calculé le ») : quand
  la mise à jour de la nuit manque, `pages.js` le dit en tête de page, comme `carte.js` sur la carte.
- **Appli installable et hors ligne** (`manifest.webmanifest`, `sw.js`) : le site et les données
  du jour en « réseau d'abord » (copie au-delà de 5 s), l'habitat en « copie d'abord ». Changer
  le format des blocs (`france.FORMAT`) oblige à incrémenter `sw.VERSION`, sinon les anciennes
  copies restent. Ni compteur ni, sauf le département
  téléchargé, fonds IGN dans ces caches.
- **Zones protégées : hachurées, sans indice** (réserves, arrêtés de biotope, cœurs de parcs
  nationaux). Leur règlement varie ; le site ne dit jamais qu'on peut y cueillir.
- **La rédaction ne lit pas de données** : `redaction.rediger(espèce, faits)`, testable sur
  des faits fabriqués. Typographie : espace insécable avant les unités, jamais de « -0 ».
- **Le site ne dit jamais si une récolte se mange** (décision du 2026-11-08, remplace « jamais quoi
  manger » ; devise du pied de page : « Le site dit où chercher, jamais si votre récolte se mange »).
  Les fiches donnent la réputation d'une espèce en cuisine (saveur de 1 à 5, d'après les guides) et
  une recette VÉGÉTARIENNE (ni viande ni poisson, le parmesan admis, accompagnements
  compris ; test), toujours APRÈS l'avertissement « Avant de cuisiner » (`pages_especes.AVANT_DE_CUISINER` :
  récolte contrôlée, exemplaires sains, jamais cru, pas pour les jeunes enfants, photo avant cuisson)
  et le geste propre à l'espèce. Durées de cuisson de l'Anses dans toutes les recettes (2026-12-22, test) : 20 à
  30 minutes à la poêle ou 15 à l'eau bouillante, eau jetée ; morille : jamais l'eau de trempage, même filtrée. Ni note ni recette pour
  l'oronge : une amanite, on n'y pousse pas un débutant (test). Avertissement d'identification sur
  chaque page utile ; les huit centres antipoison (`avant-de-partir.html`, `carte.js` pour le plus
  proche), vérifiés sur centres-antipoison.net.
- **Le site ne renvoie pas vers son dépôt (2026-11-08)** : les sources de données restent citées
  (`a-propos.html`, les licences l'exigent), le code non ; le contact est contact@champimeteo.fr
  (redirection d'e-mail OVH), pas les tickets GitHub.
  Le code servi est minifié au déploiement (étape « Minifier le code servi » de `carte.yml`,
  esbuild) : la source reste lisible dans le dépôt, les tests tournent sur elle.
- **Aucun script tiers** :
 Leaflet est servi depuis `site/vendor/`. Seuls les fonds de carte
  IGN sont appelés depuis le navigateur, et le compteur de visites (déclarés dans `a-propos.html`). **Compteur (2026-11-24)** :
  GoatCounter, `soulabat.goatcounter.com`, sans cookie ni donnée personnelle ; pas son script mais
  `site/compteur.js` (une image vers `/count` : page, titre, site d'origine, largeur d'écran), chargé
  par `pages.js`, `carte.js` et les pages écrites à la main qui n'ont pas `pages.js` ; seulement sur
  champimeteo.fr. Événements de la carte : `espece-<code>` (choix au toucher), `saison-typique` (un mois choisi), `carte-fine-par-lien`,
  `carte-fine-par-mot-de-passe`, `lien-acces-envoye`, `sortie-<panier|bredouille>-<département>` (« Vous êtes allé aux champignons ? », page département et onglet Département : une mesure de satisfaction, jamais une observation, aucune règle ne s'y règle), `lettre-inscription`. Opposition (2026-12-11) : « Ne plus me compter » dans `a-propos.html`, clé `champi-sans-compteur` que `compteur.js` respecte. Le tableau de bord est chez GoatCounter. Toute nouvelle clé `localStorage` et tout
  nouveau geste compté se déclarent dans `a-propos.html` (tests). La lettre y dit aussi son consentement, la durée
  de garde et que ses envois sont préparés chez GitHub (2026-12-22).

## Calcul

- **Contre l'optimisme (2026-12-06)**, quatre règles mycologiques, pas un réglage sur les
  observations (mesuré avant : l'habitat du cèpe ≥ 0,40 sur 85 % de la forêt). Dans `especes.py` :
  (1) une forêt en mélange (codes 1, 7, 12) vaut au plus `MELANGE` (60 %) de la meilleure essence
  pure qu'elle peut contenir (`plafonner_melanges`, qui ne fait que baisser) : on ne sait pas si
  l'essence hôte y est ; (2) le relief (`RELIEF_*`, `modele.position_relief`/`facteur_relief`,
  `positionRelief` en JS) : l'altitude de la case moins la moyenne à 5 cases autour, calculée
  dans le bloc (coupée au bord) ; une crête ou une bosse (+8 à +40 m) descend jusqu'à 0,6, sol vite
  sec ; un creux n'est pas récompensé ; (3) l'épisode (`EPISODE_*`) : le facteur « episode » monte de
  8 à 20 mm sur la plus grosse pluie de 3 jours de la fenêtre de l'espèce (champ
  `episode_<jmin>_<jmax>_<k>` de l'export, `modele.episode_pluie`) : des petites pluies qui
  s'additionnent ne déclenchent pas une pousse ; (4) zones et aperçu au 80e centile (plus haut).
  La validation publie `part_fond_pour_80` (part des forêts témoins retenues pour couvrir 80 % des
  cas : plus bas = moins optimiste), affichée sur `validation.html`.
- **Morille (2026-12-07)**, mesurée par `champi/etude_morille.py` (variantes et critères d'adoption fixés
  avant la mesure ; résultats par le workflow, jamais réglés sur les cas) : pas d'épisode de pluie
  (`Espece.episode=False`, facteur égal à 1 en Python et en JS : le sol du printemps est gorgé d'eau) et
  plage de sol abaissée de 2 °C (3-6-13-17, la morille de montagne sort à la fonte des neiges). La météo
  passe de 0,66 à 0,71 d'AUC sur toute la saison, au niveau du calendrier seul (0,70). L'habitat reste
  proche du hasard (0,54) : la BD Forêt ne la voit pas ; piste, des sources hors forêt (Corine, rivières).
  `data/saison_typique.npz` refait ; validation et climatologie refaites avec cette règle le 2026-12-22.
- **Morille par département (2026-12-22)** (`Espece.par_departement`, le texte du « pourquoi » ; vide pour
  les autres) : la carte ne sait pas la placer (observations souvent hors forêt, habitat proche du hasard),
  elle ne colore aucune forêt. L'export la calcule avec un habitat de 1 (la météo seule, aux forêts et à leur
  altitude) : un département est à « c'est la période » (niveau 3) dès que 5 % de sa forêt atteint « bon »
  (`redaction.niveau_periode`), sinon « pas encore », « pas en ce moment » ou « c'est fini » (niveau 1) ;
  les tranches d'altitude règlent la montagne. Mots : `redaction.mot` et `court`, `COURT_PERIODE` (carte.js).
  La carte peint les départements (`carte.json` `periodes`, « c'est la période » en hachures) et dit pourquoi (note du panneau, bandeau) ;
  ni communes, ni forêts publiques, ni images « toutes espèces » pour elle. La raison est écrite partout où
  elle s'affiche autrement (fiche, pages départements, « en ce moment », lettre, méthode). Toute nouvelle
  surface qui juge une espèce passe par ces mots.
- **Saisons corrigées (2026-12-22)**, d'après des fiches mycologiques (citées dans `especes.py`), les mois
  d'observation servant de contrôle : cèpe dès la mi-mai (cèpe d'été), girolle jusqu'à fin novembre, oronge
  ouverte en octobre, coulemelle et rosé des prés jusqu'à début décembre avec un sol plus frais.
  `data/saison_typique.npz` refait ; validation et climatologie refaites avec ces saisons le même jour.
- **Validation dans GitHub Actions (2026-12-07)** : `validation.yml`, lancé à la main, fait la
  validation puis la climatologie, commite `data/validation.json` et `data/climatologie.json` sur
  main et relance la carte. Windows bloque désormais la DLL d'omfiles sur le poste, et le cloud de
  Claude ne joint pas GBIF. Caches `cache/validation/` gardés par `actions/cache`.

- **Couche « d » des blocs** (`sol.py`, ajoutée après coup par `sol.yml`, d'emblée par
  `france.construire_bloc`) : bits 0-6 = pH du sol × 10 (SoilGrids, copie versionnée
  `data/ph_sol.npz`), bit 7 = zone urbanisée (Corine Land Cover 2018, classes 1xx). Ses bois ne
  sont pas de la forêt : ni indice, ni exploration, ni échantillon, ni validation. Une release
  sans couche « d » reste lisible (rien d'exclu, pH inconnu).
- **Le pH remplace la roche pour les espèces `sol_ph` seulement** (cèpe, bolet bai, girolle) :
  SoilGrids tasse les sols calcaires vers 6, une règle calcicole n'y trouve pas son seuil
  (mesuré : la trompette y perdait). La validation publie toujours les deux variantes.

- **Tout est en Web Mercator** (`grille.py`) : les images se posent sur Leaflet sans
  reprojection. Pas de PROJ/pyproj : bloqué ou mal configuré sur ce poste Windows (DLL
  bloquée, `proj.db` de PostGIS). Les services renvoient du 3857 ou du WGS84.
- **Grille de 72 m Mercator ≈ 50 m au sol**, calée sur l'origine du Mercator ; blocs de
  512 × 512 cases (36 864 m). Format des trois PNG d'un bloc : en tête de `france.py`, lu
  par `carte.js` et `export_france.py`.
- **L'habitat se construit par complément** : `habitat.yml` (poussée de `france.py`,
  `habitat.py` ou `sources.py`, et chaque dimanche) ne construit que les blocs qui manquent
  à la release, et publie même si des groupes échouent (`blocs.json` liste les
  `manquants`). Changer le format ou le calcul d'un bloc = incrémenter `france.FORMAT`,
  sinon les blocs publiés restent à l'ancien calcul.
- **Relief** : lu en latitude/longitude puis interpolé (`sources.wms_bil_lonlat`), lissé
  3 × 3 avant la pente. Demandé en Mercator, le service double une ligne sur trois : stries.
- **Roche** : lue dans `data/lithologie_1m.geojson.gz`, copie versionnée de la couche du
  BRGM (`python -m champi.habitat lithologie` la refait, depuis le poste). Le pare-feu du
  BRGM rejette les serveurs de GitHub ; et sur une emprise sans roche, le service renvoie un
  corps vide, pas un JSON vide. Ne pas revenir au service dans la construction.
- **Météo** (`depot.py`) : le dépôt AWS d'Open-Meteo (pas l'API, pas de quota). AROME
  2,5 km, puis ARPEGE, puis IFS, point par point ; température du sol d'IFS. Températures
  ramenées au niveau de la mer avec le relief de chaque modèle, puis redescendues à la case
  (`GRADIENT_AIR`, `GRADIENT_SOL`), plus l'effet du versant. Pas de correction de pluie :
  mesurée inutile hors échantillon sur 1 801 pluviomètres.
- **Ce que publie l'export** : par bloc, les champs météo déjà cumulés aux points AROME
  (pluie de chaque fenêtre, sol sur 7 jours, Tmin de chaque jour), en dixièmes ; le panneau
  et l'aperçu sont calculés sur l'échantillon (une case sur 16) avec ces MÊMES champs
  arrondis, pour dire la même chose que la carte.
- **Voie rapide** (`export.Calcul`) : pluie cumulée et température moyenne sont linéaires,
  donc cumulées aux points PUIS interpolées ; le gel est compté case par case.
  `tests/test_export.py` vérifie l'égalité avec `modele.entrees_meteo` (que la validation
  utilise).
- **Latitude** : saisons et plafonds d'altitude sont écrits à 46° N (la Haute-Savoie) et
  décalés ailleurs par la loi de Hopkins (`modele.dates_saison`, `modele.plafond_altitude`) :
  jamais de dates ou d'altitudes régionales en dur. Un plancher d'altitude (`Espece.plancher`,
  décalé de même) pour les seules espèces de montagne : l'hygrophore de mars. Les autres
  poussent jusqu'au niveau de la mer.
- **GBIF** : paginer par périodes de moins de 8 000 observations, coupées en deux tant
  qu'il le faut (`validation._pages`) : au-delà d'environ 10 000, une page met plusieurs
  minutes à venir. Seules les incertitudes
  DÉCLARÉES comptent, filtrées chez GBIF, pour les cas comme pour le fond : sans elle, une
  donnée peut être le centre d'une maille de 10 km.
- **Météo passée de la validation** : le dépôt AWS d'Open-Meteo, lu à distance par plages
  d'octets (`validation.Distant`, `omfiles.from_fsspec`) : seuls les points utiles sont
  téléchargés. Températures d'ERA5-Land (0,1°), pluie d'ERA5 (0,25° ; le dépôt n'a pas celle
  d'ERA5-Land). Un fichier par année jusqu'en 2021, des morceaux de 21 jours ensuite. Relief
  du modèle (`static/HSURF.om`) pour ramener les températures à la case. Caches dans
  `cache/validation/` (hors git) ; la validation ne passe plus par l'API (quota).
- **Régions de la validation** (`validation.REGIONS`) : chacune face à son propre fond. Le
  département vient de la commune de la case, dans les blocs de la release.

## Limites connues (dites sur le site)

- BD Forêt : beaucoup de forêts sont « feuillus en mélange » ou « mixtes » ; le hêtre est
  souvent invisible. Trompette et morille en pâtissent. Une seule classe « Pins », sans âge :
  le lactaire délicieux voit toutes les pinèdes pareilles.
- Affinités pour les essences du Midi (pin d'Alep, chênes verts, pin maritime) : moins sûres ;
  vérifiées à part (pourtour méditerranéen) ; les Landes de Gascogne, trop peu observées,
  ne se jugent pas.
- Roche au 1/1 000 000 : la BD Charm-50 (1/50 000) demande un formulaire, pas scriptable.
- Observations GBIF : la plupart sont localisées à la maille de 10 km (INPN) ; seules les
  positions de précision déclarée à moins d'1 km servent au test d'habitat, à moins de
  10 km au test météo.

## Commandes

```bash
python -m pytest tests -q
python -m champi.depot                  # réseau ~3 min ; gardé 3 h dans cache/
python -m champi.export_france          # demande site/habitat/ (asset de la release « habitat »)
python -m champi.zones                  # après l'export : data/zones/ (carte publique, 250 m)
python -m champi.chiffre                # ensuite : chiffre a, b, d (CARTE_FINE_MOT_DE_PASSE), retire le clair
python -m champi.chiffre lien           # le lien d'accès à la carte fine (mot de passe demandé, jamais affiché)
python -m champi.france bloc 18_156     # un bloc, pour essayer (habitat/)
python -m champi.validation meteo       # réseau ; la météo passée des cas, sans attendre le fond
python -m champi.validation             # réseau (~1 h la 1re fois) ; demande site/habitat/ ; caches dans cache/validation/
python -m champi.climatologie           # après la validation, ~5 min : data/climatologie.json (ce qui est habituel)
python -m champi.saison_typique         # réseau, ~10 min : data/saison_typique.npz (la saison typique de la carte)
python -m champi.prairies               # réseau, ~10 min : data/prairies.npz (les prés), à refaire avec l'habitat
python -m champi.carte_departements     # réseau, quelques secondes : data/departements_carte.json (contours)
python -m champi.forets                 # réseau, quelques minutes : data/forets_publiques.json.gz (forêts publiques nommées)
python -m champi.carte_departements fin # demande site/habitat/, ~30 s : data/departements_fin.json (contours fins)
python -m champi.photos                 # réseau : les photos des espèces (Wikimedia Commons), avec leurs crédits
python -m champi.icones                 # le logo : favicon.svg, favicon.ico, icônes de l'appli
python -m http.server 8765 --directory site   # la carte : /carte/ ; les pages du matin demandent l'export
```

## Pièges du poste (Windows)

- Console en cp1252 : `PYTHONIOENCODING=utf-8` pour les accents dans les sorties.
- Un `cd` en tête de commande persiste : chemins absolus.
- Disque C: presque plein : l'habitat se construit dans GitHub Actions, et `cache/depot/`
  (~1 Go de grilles météo) se vide sans risque.
- Le panneau navigateur masqué suspend `Image.decode()` : `carte.js` décode par
  `createImageBitmap`.

## Branches

`main` est le site en ligne : chaque fusion le redéploie. On passe par une PR, où `tests.yml` lance les tests
et la minification (2026-12-22) ; la publication les relance.
