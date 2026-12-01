"""Statut ouvert ou fermé d'une bibliothèque à un instant donné."""
from datetime import date, datetime, timedelta


def _minutes(valeur):
    """Heure en minutes depuis minuit, depuis « 09:30:00 » ou un timedelta de MariaDB."""
    if valeur is None:
        return None
    if isinstance(valeur, timedelta):
        return int(valeur.total_seconds()) // 60
    morceaux = str(valeur).split(":")
    try:
        return int(morceaux[0]) * 60 + int(morceaux[1])
    except (IndexError, ValueError):
        return None


def _hm(minutes: int) -> str:
    return f"{minutes // 60:02d} h {minutes % 60:02d}"


def _ferme_ce_jour(jour: date, fermetures) -> dict | None:
    for f in fermetures or []:
        if str(f["date_debut"])[:10] <= jour.isoformat() <= str(f["date_fin"])[:10]:
            return f
    return None


def etat(horaires: list, fermetures: list, instant: datetime) -> dict:
    """Rend {ouvert, libelle, motif} pour un site.

    `horaires` : plages {jour (1 = lundi), heure_ouverture, heure_fermeture, ferme}.
    Une fermeture exceptionnelle l'emporte sur les horaires ; un site sans horaires
    saisis n'a pas de statut connu plutôt qu'un statut faux.
    """
    if not horaires:
        return {"ouvert": None, "libelle": "Horaires non renseignés", "motif": None}
    ferme = _ferme_ce_jour(instant.date(), fermetures)
    if ferme:
        return {"ouvert": False, "libelle": "Fermeture exceptionnelle", "motif": ferme.get("motif")}
    plages = sorted(
        ((_minutes(h["heure_ouverture"]), _minutes(h["heure_fermeture"]))
         for h in horaires if h["jour"] == instant.isoweekday() and not h.get("ferme")),
        key=lambda p: p[0] if p[0] is not None else 0)
    actuel = instant.hour * 60 + instant.minute
    for debut, fin in plages:
        if debut is not None and fin is not None and debut <= actuel < fin:
            return {"ouvert": True, "libelle": f"Ouvert jusqu'à {_hm(fin)}", "motif": None}
    for debut, _fin in plages:
        if debut is not None and debut > actuel:
            return {"ouvert": False, "libelle": f"Ouvre à {_hm(debut)}", "motif": None}
    return {"ouvert": False, "libelle": "Fermé", "motif": None}
