"""Jours fériés français, calculés plutôt que saisis.

Onze jours fériés reviennent chaque année, dont quatre se déplacent avec Pâques.
Les faire saisir à la main revient à demander onze fois par an, à onze
bibliothèques, une information que le calendrier donne : la première année, la
saisie est faite ; la troisième, elle est oubliée dans deux établissements sur
onze, et une date de retour tombe un lundi de Pentecôte.

Le module ne dépend d'aucune bibliothèque tierce. Un calendrier de fériés est
une donnée réglementaire stable, dont la règle tient en trente lignes ; la faire
entrer par une dépendance externe ajouterait une mise à jour annuelle à
surveiller pour un calcul qui n'a pas bougé depuis 1886.

Le calcul de Pâques est l'algorithme grégorien anonyme, valable de 1583 à 4099.
"""

from __future__ import annotations

from datetime import date, timedelta

# Départements où le Vendredi saint et la Saint-Étienne sont fériés. Le droit
# local d'Alsace-Moselle n'est pas une curiosité : une université qui y a un site
# doit pouvoir le déclarer, et une université qui n'en a pas ne doit pas hériter
# de deux fermetures qui ne la concernent pas. D'où un réglage explicite, jamais
# une valeur devinée à partir du code postal.
DEPARTEMENTS_DROIT_LOCAL = ("57", "67", "68")


def _paques(annee: int) -> date:
    """Dimanche de Pâques, par l'algorithme grégorien anonyme."""
    a = annee % 19
    b, c = divmod(annee, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    lune = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * lune) // 451
    mois, jour = divmod(h + lune - 7 * m + 114, 31)
    return date(annee, mois, jour + 1)


def jours_feries(annee: int, droit_local: bool = False) -> list[dict]:
    """Jours fériés d'une année civile, du 1er janvier au 31 décembre.

    Chaque entrée porte sa date et son nom : le nom part dans le motif de la
    fermeture, de sorte qu'un agent qui ouvre le calendrier lise « Lundi de
    Pentecôte » et non une date sans explication.

    `droit_local` ajoute le Vendredi saint et la Saint-Étienne, fériés dans le
    Bas-Rhin, le Haut-Rhin et la Moselle.
    """
    paques = _paques(annee)
    feries = [
        (date(annee, 1, 1), "Jour de l'an"),
        (paques + timedelta(days=1), "Lundi de Pâques"),
        (date(annee, 5, 1), "Fête du Travail"),
        (date(annee, 5, 8), "Victoire de 1945"),
        (paques + timedelta(days=39), "Ascension"),
        (paques + timedelta(days=50), "Lundi de Pentecôte"),
        (date(annee, 7, 14), "Fête nationale"),
        (date(annee, 8, 15), "Assomption"),
        (date(annee, 11, 1), "Toussaint"),
        (date(annee, 11, 11), "Armistice de 1918"),
        (date(annee, 12, 25), "Noël"),
    ]
    if droit_local:
        feries.append((paques - timedelta(days=2), "Vendredi saint"))
        feries.append((date(annee, 12, 26), "Saint-Étienne"))
    feries.sort(key=lambda f: f[0])
    return [{"date": d, "nom": nom} for d, nom in feries]


def fermetures_feriees(annee: int, droit_local: bool = False, mode: str = "decompte",
                       portee: str = "institution") -> list[dict]:
    """Jours fériés sous la forme de lignes de fermeture prêtes à insérer.

    Le mode par défaut est `decompte` : un férié isolé s'ajoute à la durée du
    prêt, faute de quoi le lecteur perdrait une journée d'emprunt pour une
    fermeture d'un jour dont il n'est pas responsable. La portée par défaut est
    l'établissement, puisque c'est là que le calendrier national s'applique ;
    une bibliothèque qui ouvre malgré tout le déclare par une dérogation.
    """
    return [{
        "date_debut": f["date"],
        "date_fin": f["date"],
        "motif": f["nom"],
        "portee": portee,
        "mode": mode,
        "source": "ferie",
        "site_id": None,
        "reseau_id": None,
        "date_retour_fixe": None,
        "ouverture": 0,
    } for f in jours_feries(annee, droit_local)]
