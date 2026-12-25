"""Les champignons qui ont leur fiche sans être calculés par la carte (2026-12-24) : le cèpe d'été et
le cèpe bronzé, que la carte compte avec le « Cèpe », et le mousseron de la Saint-Georges et le pleurote
en huître, essayés puis écartés de la carte (l'indice ne les datait pas nettement mieux que le calendrier).

Ni règle, ni seuil, ni verdict : `especes.py` reste la seule source du calcul. La saison ne sert qu'à la
frise de la fiche et à sa première phrase ; elle vient des fiches mycologiques (Mycocharentes n° 264,
265, 285 et 420 ; First Nature) et des guides (`especes.REFERENCES`).
"""
from __future__ import annotations

from dataclasses import dataclass

from .portraits import U, Portrait, Recette


@dataclass(frozen=True)
class Complement:
    code: str
    nom: str
    de: str
    latin: str
    parent: str                    # le code de l'espèce de la carte qui le compte ; vide : pas sur la carte
    saison: tuple[str, str, str, str]   # comme `Espece.saison` ; peut finir l'année suivante
    description: str
    confusions: str
    quand: str                     # ce qui le fait sortir
    portrait: Portrait
    avertissement: str = ""


_BOLET_AMER = ("Bolet amer (Tylopilus felleus) : pores rosés, réseau brun foncé sur le pied, saveur très "
               "amère. Bolets à pores rouges, dont certains toxiques (bolet de Satan), et bolets dont la chair "
               "bleuit.")

COMPLEMENTS: list[Complement] = [
    Complement(
        code="cepe_ete", nom="Cèpe d'été", de="du cèpe d'été",
        latin="Boletus reticulatus (Boletus aestivalis)", parent="cepe",
        saison=("05-01", "06-15", "09-15", "11-01"),
        description="Chapeau brun clair à brun, mat et velouté, vite sec, qui se craquelle souvent par temps "
                    "sec. Dessous : des tubes, blancs puis jaune verdâtre. Pied beige à brun clair, couvert "
                    "d'un réseau clair en relief qui descend souvent très bas. Chair blanche qui ne change pas "
                    "à la coupe, moins ferme que celle du cèpe de Bordeaux.",
        confusions="Le cèpe de Bordeaux a un chapeau plus gras, bordé de blanc, et un réseau surtout en haut "
                   "du pied. " + _BOLET_AMER,
        quand="C'est le premier des cèpes : il sort dès mai, quand des pluies tombent sur un sol déjà doux, "
              "et revient après les orages tout l'été.",
        portrait=Portrait(
            ou_pousse="Sous les feuillus surtout, chênes et châtaigniers en tête, aussi les hêtres : lisières, "
                      "allées forestières, bois clairs où le sol se réchauffe vite.",
            astuces=(
                "Une à deux semaines après un bon orage d'été, faites le tour des vieux chênes et châtaigniers.",
                "Cherchez les lisières et les bords d'allées, avant le cœur du bois.",
                "Ramassez-le jeune : les vers s'y mettent très vite quand il fait chaud.",
            ),
            saveur=5, saveur_texte="très parfumé, à la chair plus tendre que celle du cèpe de Bordeaux",
            cuisine="Gardez les jeunes exemplaires fermes et ouvrez le pied : il est souvent véreux en été. "
                    "Brossez-les sans les laver.",
            recette=Recette(
                titre="Cèpes d'été poêlés au persil", pour="4 personnes",
                ingredients=(f"500{U}g de cèpes d'été", "1 gousse d'ail", "1 petit bouquet de persil",
                             "2 cuillerées à soupe d'huile d'olive", "sel, poivre"),
                etapes=(
                    "Brossez les cèpes et coupez-les en tranches épaisses.",
                    "Faites-les dorer à feu vif dans l'huile, 10 minutes, en les retournant.",
                    "Poursuivez 10 à 15 minutes à feu moyen ; ajoutez l'ail et le persil hachés à la fin.",
                    "Salez, poivrez et servez avec des tagliatelles ou du pain grillé.",
                )),
        ),
    ),
    Complement(
        code="cepe_bronze", nom="Cèpe bronzé", de="du cèpe bronzé",
        latin="Boletus aereus (tête de nègre)", parent="cepe",
        saison=("06-01", "07-15", "10-01", "11-15"),
        description="Chapeau brun foncé à presque noir, parfois marbré de plus clair, mat, qui peut se "
                    "craqueler par temps sec. Dessous : des tubes, blanchâtres puis jaunâtres. Pied épais, "
                    "brun ocre, avec un réseau dans sa partie haute. Chair blanche, très ferme, qui ne change "
                    "guère à la coupe.",
        confusions="Le cèpe d'été a un chapeau plus clair et un pied à réseau clair. " + _BOLET_AMER,
        quand="Il aime la chaleur : de l'été au début de l'automne, après des pluies sur un sol chaud.",
        portrait=Portrait(
            ou_pousse="Sous les feuillus, surtout les chênes, aussi les châtaigniers et les hêtres, dans les "
                      "bois clairs et chauds, les lisières et les talus bien exposés. Il est bien plus courant "
                      "dans le sud de la France que dans le nord.",
            astuces=(
                "Visitez les chênaies claires et les versants exposés au soleil.",
                "Son chapeau sombre se confond avec les feuilles mortes : avancez lentement.",
                "Après un orage d'été suivi de chaleur, laissez passer une à deux semaines.",
            ),
            saveur=5, saveur_texte="ferme et très parfumé, parmi les plus recherchés",
            cuisine="Gardez les exemplaires jeunes et fermes. Brossez-les sans les laver.",
            recette=Recette(
                titre="Cèpes bronzés et pommes de terre", pour="4 personnes",
                ingredients=(f"400{U}g de cèpes bronzés", f"600{U}g de pommes de terre", "2 échalotes",
                             "3 cuillerées à soupe d'huile d'olive", "persil, sel, poivre"),
                etapes=(
                    "Faites sauter les pommes de terre en cubes dans la moitié de l'huile jusqu'à ce qu'elles "
                    "soient dorées.",
                    "Dans une autre poêle, faites dorer les cèpes en tranches 10 minutes à feu vif.",
                    "Poursuivez 10 à 15 minutes à feu moyen avec les échalotes hachées.",
                    "Mélangez, salez, poivrez, parsemez de persil.",
                )),
        ),
    ),
    Complement(
        code="saint_georges", nom="Mousseron de la Saint-Georges", de="du mousseron de la Saint-Georges",
        latin="Calocybe gambosa (tricholome de la Saint-Georges)", parent="",
        saison=("03-20", "04-15", "05-25", "06-15"),
        description="Chapeau de 5 à 15 cm, charnu, souvent bosselé, blanc crème à ocre pâle. Lames blanches, "
                    "fines et très serrées. Pied trapu, blanc, sans anneau. Forte odeur de farine fraîche.",
        confusions="Inocybe de Patouillard, TRÈS TOXIQUE, parfois mortel : au printemps aussi, lisières et "
                   "parcs ; chapeau pointu puis étalé, fendillé, lames rosées puis brunes, chair qui rougit, "
                   "pas d'odeur de farine. Entolomes de printemps : lames qui deviennent roses. Amanite "
                   "printanière, MORTELLE : un anneau, et un sac (la volve) à la base du pied.",
        avertissement="Au printemps, des champignons blancs mortels poussent aux mêmes endroits : au moindre "
                      "doute, laissez-le.",
        quand="Des pluies de printemps sur un sol qui se réchauffe, autour de la Saint-Georges (23 avril) : "
              "plus tôt dans le sud, jusqu'en juin en montagne.",
        portrait=Portrait(
            ou_pousse="Dans les prés pâturés, les pelouses, les talus, les haies et les lisières, plus rarement "
                      "en forêt, souvent sur sol calcaire. Il pousse en lignes ou en ronds et revient au même "
                      "endroit des années de suite.",
            astuces=(
                "Repérez les arcs d'herbe plus verte et plus haute dans les prés.",
                "Longez les haies d'aubépines et de prunelliers, et les talus.",
                "Fiez-vous au nez : l'odeur de farine se sent souvent à la cueillette.",
                "Les prés sont presque tous privés : demandez au propriétaire.",
            ),
            saveur=4, saveur_texte="chair ferme, au goût de farine qui s'adoucit à la cuisson",
            cuisine="Coupez chaque pied en deux pour chercher les vers, et brossez sans tremper.",
            recette=Recette(
                titre="Mousserons à la crème", pour="4 personnes",
                ingredients=(f"400{U}g de mousserons de la Saint-Georges", "1 échalote", f"20{U}g de beurre",
                             f"15{U}cl de crème fraîche", "ciboulette, sel, poivre"),
                etapes=(
                    "Brossez les mousserons et coupez les plus gros.",
                    "Faites-les revenir au beurre avec l'échalote hachée, 20 minutes à feu moyen.",
                    "Ajoutez la crème et laissez épaissir 5 minutes.",
                    "Salez, poivrez, parsemez de ciboulette ; servez sur du pain grillé ou du riz.",
                )),
        ),
    ),
    Complement(
        code="pleurote", nom="Pleurote en huître", de="du pleurote en huître", latin="Pleurotus ostreatus",
        parent="", saison=("09-01", "10-01", "12-31", "01-31"),
        description="Chapeaux en éventail ou en coquille, de 5 à 18 cm, gris-brun à gris bleuté, parfois "
                    "crème, étagés en touffes sur le bois. Lames blanches qui descendent sur le pied. Pied très "
                    "court ou absent, sur le côté, laineux à la base.",
        confusions="Les pleurotes proches (pulmonaire, corne d'abondance), plus clairs, sont comestibles. La "
                   "pleurocybelle (Pleurocybella porrigens), mince et toute blanche, pousse sur les résineux : "
                   "elle a causé des intoxications graves au Japon.",
        quand="L'automne et le début de l'hiver, par temps frais et humide ; il supporte les premières gelées "
              "et sort parfois tout l'hiver quand le temps est doux.",
        portrait=Portrait(
            ou_pousse="Sur le bois mort ou mourant des feuillus : troncs couchés, souches, grosses branches, "
                      "surtout de hêtre et de chêne, aussi de peuplier, en forêt comme au bord de l'eau.",
            astuces=(
                "Regardez les troncs à terre et les souches, pas le sol.",
                "Après un coup de froid suivi de pluie, revenez voir les mêmes bois morts.",
                "Une souche qui en a donné en redonne souvent, plusieurs années de suite.",
            ),
            saveur=3, saveur_texte="doux, à la chair un peu molle qui devient ferme en vieillissant",
            cuisine="Ne gardez que les jeunes chapeaux et retirez le pied, coriace. Essuyez-les sans les tremper.",
            recette=Recette(
                titre="Pleurotes en persillade", pour="4 personnes",
                ingredients=(f"500{U}g de pleurotes", "2 gousses d'ail", "1 bouquet de persil",
                             "3 cuillerées à soupe d'huile d'olive", "sel, poivre"),
                etapes=(
                    "Effilochez les chapeaux en lanières.",
                    "Faites-les dorer dans l'huile à feu vif, 10 minutes.",
                    "Poursuivez 10 à 15 minutes à feu moyen ; ajoutez l'ail et le persil les 5 dernières "
                    "minutes.",
                    "Salez, poivrez et servez aussitôt.",
                )),
        ),
    ),
]

PAR_CODE = {c.code: c for c in COMPLEMENTS}
