"""
Génération des créneaux de retrait (Clique & Collecte).

À partir des horaires d'ouverture d'un site (une ou plusieurs plages par jour,
ex. matin + après-midi), des jours de fermeture exceptionnelle et d'une fenêtre
de dates, produit la liste des créneaux horaires sélectionnables par l'usager
pour venir retirer sa réservation disponible.

Fonction pure (sans base) → testable.
"""
from datetime import date, time, datetime, timedelta


def _t_to_min(t: time) -> int:
    return t.hour * 60 + t.minute


def _min_to_str(m: int) -> str:
    return f"{m // 60:02d}:{m % 60:02d}"


def generate_slots(horaires_par_jour, fermetures_dates, start_date: date, end_date: date,
                   slot_min: int = 30, now: datetime = None, max_jours: int = 14):
    """
    horaires_par_jour : dict {jour_semaine 1-7 : [(heure_ouverture: time, heure_fermeture: time), ...]}
    fermetures_dates  : set de date fermées (exceptionnelles)
    start_date/end_date : bornes inclusives de la fenêtre de retrait
    now : datetime de référence (pour exclure les créneaux déjà passés aujourd'hui)
    Retourne une liste de jours : [{"date": "YYYY-MM-DD", "creneaux": [{"debut","fin"}, ...]}].
    """
    fermetures_dates = fermetures_dates or set()
    result = []
    d = start_date
    jours = 0
    while d <= end_date and jours < max_jours:
        jours += 1
        if d not in fermetures_dates:
            jour = d.isoweekday()  # 1=lundi … 7=dimanche
            creneaux = []
            for ouv, fer in horaires_par_jour.get(jour, []):
                if not ouv or not fer:
                    continue
                debut = _t_to_min(ouv)
                fin_plage = _t_to_min(fer)
                while debut + slot_min <= fin_plage:
                    # Exclure les créneaux déjà passés si c'est aujourd'hui
                    skip = False
                    if now and d == now.date() and debut <= (now.hour * 60 + now.minute):
                        skip = True
                    if not skip:
                        creneaux.append({"debut": _min_to_str(debut), "fin": _min_to_str(debut + slot_min)})
                    debut += slot_min
            if creneaux:
                result.append({"date": d.isoformat(), "creneaux": creneaux})
        d += timedelta(days=1)
    return result


def slot_est_valide(slots, jour: str, debut: str, fin: str) -> bool:
    """Vérifie qu'un créneau (jour, debut, fin) figure bien dans les créneaux générés."""
    for j in slots:
        if j["date"] == jour:
            return any(c["debut"] == debut and c["fin"] == fin for c in j["creneaux"])
    return False
