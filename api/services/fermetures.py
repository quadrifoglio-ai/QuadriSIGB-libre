"""Calendriers de fermeture : trois niveaux, et trois façons de traiter un jour fermé.

Une fermeture ne se déclare pas toujours au niveau d'une bibliothèque. Un jour
férié vaut pour l'établissement entier, une fermeture de campus vaut pour un
regroupement de sites, et une fermeture pour travaux ne vaut que pour un site. Ce
module tient ces trois niveaux et fait prévaloir le plus fin, de sorte qu'un site
ouvert un jour où le reste de l'établissement ferme puisse le déclarer.

**Un jour fermé ne se traite pas toujours de la même façon**, et c'est le second
apport de ce module. Un jour férié isolé se décompte de la durée de prêt, faute de
quoi le lecteur perdrait une journée d'emprunt sans raison. Une fermeture estivale
de trois semaines ne se décompte pas, sans quoi tous les prêts de juin
s'allongeraient d'autant. Et certaines périodes appellent une date de retour fixe,
commune à tous les prêts dont l'échéance y tombe, ce qui est la pratique des
bibliothèques universitaires à l'approche des congés.

Le mode se déclare sur la fermeture elle-même, parce que c'est là que la
bibliothèque connaît son intention.

**Une déclaration peut aussi rouvrir**, et c'est ce qui rend l'héritage vivable.
Une fermeture saisie une seule fois au niveau de l'établissement descend sur
toutes les bibliothèques ; celle qui reste ouverte ce jour-là pose une ligne de
portée site marquée `ouverture`, que la préséance fait gagner comme n'importe
quelle déclaration plus fine. L'établissement n'a donc pas à connaître les
exceptions pour saisir sa fermeture, et la bibliothèque n'a pas à attendre une
correction centrale pour rétablir la sienne.
"""

from __future__ import annotations

from datetime import date, timedelta

# Portées, du plus général au plus fin. L'ordre compte : c'est celui dans lequel
# une déclaration plus précise l'emporte sur une déclaration plus large.
PORTEES = ("institution", "reseau", "site")

MODES = {
    "decompte": "Le jour fermé est décompté : la durée de prêt est allongée d'autant",
    "non_decompte": "Le jour fermé n'est pas décompté : la date de retour glisse au jour d'ouverture",
    "retour_fixe": "Tous les prêts échéant dans la période reçoivent une date de retour commune",
}
MODE_DEFAUT = "non_decompte"

# Origine d'une ligne de fermeture. La génération des jours fériés ne réécrit et
# n'efface que ce qu'elle a produit : une fermeture saisie par un agent ne doit
# jamais disparaître parce qu'une année a été régénérée.
SOURCES = {
    "saisie": "Déclarée par un agent",
    "ferie": "Produite par la génération du calendrier des jours fériés",
}


def est_ouverture(fermeture: dict | None) -> bool:
    """Vrai si la déclaration ouvre la bibliothèque au lieu de la fermer.

    C'est la dérogation : la bibliothèque annonce qu'elle assure le service un
    jour où une fermeture plus large s'applique. Elle ne vaut que par la règle de
    préséance, qui la fait gagner sur la déclaration qu'elle contredit.
    """
    return bool(fermeture and fermeture.get("ouverture"))


def _en_date(valeur) -> date | None:
    if isinstance(valeur, date):
        return valeur
    if not valeur:
        return None
    return date.fromisoformat(str(valeur)[:10])


def fermeture_applicable(fermetures: list, site_id: int, reseau_id: int | None,
                         jour: date) -> dict | None:
    """Fermeture qui s'applique à ce site ce jour-là, la plus précise l'emportant.

    Les fermetures sont fournies telles que la base les rend, avec leur portée et
    leur mode. Rien n'est interrogé ici : la fonction est pure, et c'est elle qui
    porte la règle de préséance.
    """
    candidates = []
    for f in fermetures or []:
        debut, fin = _en_date(f.get("date_debut")), _en_date(f.get("date_fin"))
        if not debut or not fin or not (debut <= jour <= fin):
            continue
        portee = f.get("portee") or "site"
        if portee == "site" and f.get("site_id") == site_id:
            candidates.append((2, f))
        elif portee == "reseau" and reseau_id is not None and f.get("reseau_id") == reseau_id:
            candidates.append((1, f))
        elif portee == "institution":
            candidates.append((0, f))
    if not candidates:
        return None
    # Le rang le plus élevé est la portée la plus fine ; à rang égal, la fermeture
    # déclarée en dernier l'emporte, ce qui permet de corriger sans supprimer.
    candidates.sort(key=lambda c: (c[0], c[1].get("id") or 0))
    return candidates[-1][1]


def jour_ferme(fermetures: list, jours_fermes_hebdo: set, site_id: int,
               reseau_id: int | None, jour: date) -> bool:
    """Vrai si la bibliothèque est fermée ce jour-là, pour une raison ou pour l'autre.

    La dérogation est examinée avant l'horaire hebdomadaire : une bibliothèque
    qui déclare ouvrir un jour donné ouvre, y compris si son calendrier
    hebdomadaire ferme ce jour de la semaine. C'est le seul ordre qui rende la
    dérogation utilisable pour une permanence de dimanche en période d'examens.
    """
    applicable = fermeture_applicable(fermetures, site_id, reseau_id, jour)
    if est_ouverture(applicable):
        return False
    if jour.isoweekday() in (jours_fermes_hebdo or set()):
        return True
    return applicable is not None


def date_de_retour(depart: date, duree_jours: int, *, fermetures: list,
                   jours_fermes_hebdo: set, site_id: int, reseau_id: int | None,
                   plafond: int = 120) -> dict:
    """Calcule la date de retour en tenant compte des fermetures et de leur mode.

    Renvoie la date obtenue et la règle qui l'a produite, car une date de retour
    inattendue est la première question qu'un lecteur pose au comptoir, et l'agent
    doit pouvoir lui répondre autrement que par une conjecture.
    """
    echeance = depart + timedelta(days=max(1, int(duree_jours)))

    # Décompte : chaque jour fermé rencontré dans la période allonge le prêt.
    ajoutes, curseur, examines = 0, depart + timedelta(days=1), 0
    while curseur <= echeance and examines < plafond:
        examines += 1
        f = fermeture_applicable(fermetures, site_id, reseau_id, curseur)
        # Une dérogation n'est pas un jour fermé : elle ne se décompte pas.
        if f and not est_ouverture(f) and (f.get("mode") or MODE_DEFAUT) == "decompte":
            echeance += timedelta(days=1)
            ajoutes += 1
        curseur += timedelta(days=1)

    # Date de retour fixe : elle prévaut sur tout le reste.
    fixe = fermeture_applicable(fermetures, site_id, reseau_id, echeance)
    if (fixe and not est_ouverture(fixe)
            and (fixe.get("mode") or MODE_DEFAUT) == "retour_fixe"
            and fixe.get("date_retour_fixe")):
        retour = _en_date(fixe["date_retour_fixe"])
        # `jours_glisses` est rendu même ici, à zéro : un appelant qui lit la
        # même clé sur toutes les branches n'a pas à connaître la règle appliquée
        # pour savoir comment lire la réponse.
        return {"date": retour, "regle": "retour_fixe", "jours_ajoutes": ajoutes,
                "jours_glisses": 0, "motif": fixe.get("motif") or ""}

    # À défaut, la date glisse au prochain jour d'ouverture.
    glisses = 0
    while glisses < plafond and jour_ferme(fermetures, jours_fermes_hebdo, site_id,
                                           reseau_id, echeance):
        echeance += timedelta(days=1)
        glisses += 1

    regle = "decompte" if ajoutes else ("glissement" if glisses else "aucune")
    return {"date": echeance, "regle": regle, "jours_ajoutes": ajoutes,
            "jours_glisses": glisses, "motif": ""}


def vue_heritage(fermetures: list, site_id: int, reseau_id: int | None) -> list:
    """Calendrier tel qu'une bibliothèque le voit, en distinguant ce qui vient d'en haut.

    L'écran d'une bibliothèque doit montrer les fermetures de l'établissement et
    du réseau au même titre que les siennes, sinon l'agent croit son calendrier
    vide alors que ses prêts sont déjà calculés autrement. Chaque ligne dit d'où
    elle vient, si elle se modifie sur place, et quelles dérogations locales la
    contredisent déjà.

    Fonction pure : elle reçoit les lignes que la base rend et n'interroge rien.
    """
    derogations = [f for f in fermetures or []
                   if (f.get("portee") or "site") == "site"
                   and f.get("site_id") == site_id and est_ouverture(f)]
    vue = []
    for f in fermetures or []:
        portee = f.get("portee") or "site"
        if portee == "site" and f.get("site_id") != site_id:
            continue
        if portee == "reseau" and (reseau_id is None or f.get("reseau_id") != reseau_id):
            continue
        debut, fin = _en_date(f.get("date_debut")), _en_date(f.get("date_fin"))
        # Une dérogation « couvre » la fermeture héritée dès que les périodes se
        # chevauchent : c'est l'information que l'agent cherche, savoir si son
        # écart est déjà posé, et non le détail jour par jour.
        couverte = []
        if portee != "site" and debut and fin:
            for d in derogations:
                dd, df = _en_date(d.get("date_debut")), _en_date(d.get("date_fin"))
                if dd and df and dd <= fin and debut <= df:
                    couverte.append(d.get("id"))
        vue.append({**f, "heritee": portee != "site",
                    "derogation": est_ouverture(f),
                    "couverte_par": couverte,
                    "modifiable_ici": portee == "site"})
    vue.sort(key=lambda f: (str(f.get("date_debut") or ""), f.get("id") or 0))
    return vue


def prets_a_reporter(prets: list, debut: date, fin: date, nouvelle_date: date) -> list:
    """Prêts dont l'échéance tombe dans une période, avec leur nouvelle date.

    Sert au report en masse qu'appelle une fermeture imprévue. La fonction est pure
    afin que l'écran puisse annoncer le nombre de prêts concernés avant que
    l'opération ne soit confirmée : un report qui s'exécute sans compte préalable
    ne se vérifie qu'après coup.
    """
    touches = []
    for p in prets or []:
        echeance = _en_date(p.get("date_retour_prevue"))
        if echeance and debut <= echeance <= fin:
            touches.append({**p, "nouvelle_date": nouvelle_date,
                            "ancienne_date": echeance})
    return touches
