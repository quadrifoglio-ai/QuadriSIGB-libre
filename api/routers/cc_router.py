"""
Clique & Collecte — choix d'un créneau de retrait par l'usager.

Pour une réservation devenue disponible, l'usager peut choisir un créneau horaire
de retrait calculé à partir des horaires d'ouverture du site (hors fermetures
exceptionnelles), dans la limite de la date d'expiration de la mise à disposition.
Endpoints publics (authentification patron), gardés par le paramètre
`cc_creneau_actif`.
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from datetime import date, time, datetime, timedelta

from db import get_db
from routers.opac import get_current_patron
from services.pickup_slots import generate_slots, slot_est_valide

router = APIRouter(prefix="/api/public", tags=["clique-collecte"])


class CreneauIn(BaseModel):
    date: str   # YYYY-MM-DD
    debut: str  # HH:MM
    fin: str    # HH:MM


def _param(cur, cle: str, defaut: str = "0") -> str:
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle=%s", (cle,))
    r = cur.fetchone()
    return r[0] if r and r[0] is not None else defaut


def _to_time(v):
    """TIME MySQL (renvoyé en timedelta par le connecteur) → datetime.time."""
    if v is None:
        return None
    if isinstance(v, time):
        return v
    if isinstance(v, timedelta):
        secs = int(v.total_seconds())
        return time(secs // 3600, (secs % 3600) // 60)
    return None


def _reservation_patron(cur, resa_id: int, usager_id: int):
    cur.execute(
        "SELECT id, usager_id, statut, site_id, date_expiration FROM reservations WHERE id=%s",
        (resa_id,),
    )
    r = cur.fetchone()
    if not r:
        raise HTTPException(404, "Réservation introuvable")
    if r[1] != usager_id:
        raise HTTPException(403, "Cette réservation ne vous appartient pas")
    return {"id": r[0], "statut": r[2], "site_id": r[3] or 1, "date_expiration": r[4]}


def _horaires_par_jour(cur, site_id: int):
    cur.execute(
        "SELECT jour_semaine, heure_ouverture, heure_fermeture FROM horaires "
        "WHERE site_id=%s AND ferme=0 ORDER BY jour_semaine, heure_ouverture",
        (site_id,),
    )
    h = {}
    for jour, ouv, fer in cur.fetchall():
        h.setdefault(jour, []).append((_to_time(ouv), _to_time(fer)))
    return h


def _fermetures_dates(cur, site_id: int, start: date, end: date):
    cur.execute(
        "SELECT date_debut, date_fin FROM fermetures_exceptionnelles "
        "WHERE date_fin >= %s AND (site_id=%s OR site_id IS NULL)",
        (start, site_id),
    )
    fermes = set()
    for dd, df in cur.fetchall():
        d = dd
        while d <= df:
            if start <= d <= end:
                fermes.add(d)
            d += timedelta(days=1)
    return fermes


def _slots_for(cur, resa, now: datetime):
    start = now.date()
    if resa["date_expiration"]:
        end = resa["date_expiration"].date() if isinstance(resa["date_expiration"], datetime) else resa["date_expiration"]
    else:
        end = start + timedelta(days=7)
    if end < start:
        end = start
    horaires = _horaires_par_jour(cur, resa["site_id"])
    fermes = _fermetures_dates(cur, resa["site_id"], start, end)
    return generate_slots(horaires, fermes, start, end, slot_min=30, now=now)


@router.get("/mon-compte/reservations/{resa_id}/creneaux", summary="Créneaux de retrait disponibles")
def creneaux_disponibles(resa_id: int, patron=Depends(get_current_patron), conn=Depends(get_db)):
    cur = conn.cursor()
    if _param(cur, "cc_creneau_actif", "0") != "1":
        cur.close()
        raise HTTPException(403, "Le choix d'un créneau de retrait n'est pas activé.")
    resa = _reservation_patron(cur, resa_id, int(patron["sub"]))
    if resa["statut"] != "disponible":
        cur.close()
        raise HTTPException(400, "La réservation n'est pas encore disponible au retrait.")
    slots = _slots_for(cur, resa, datetime.now())
    cur.close()
    return {"slots": slots}


@router.post("/mon-compte/reservations/{resa_id}/creneau", summary="Choisir un créneau de retrait")
def choisir_creneau(resa_id: int, body: CreneauIn, patron=Depends(get_current_patron), conn=Depends(get_db)):
    cur = conn.cursor()
    if _param(cur, "cc_creneau_actif", "0") != "1":
        cur.close()
        raise HTTPException(403, "Le choix d'un créneau de retrait n'est pas activé.")
    resa = _reservation_patron(cur, resa_id, int(patron["sub"]))
    if resa["statut"] != "disponible":
        cur.close()
        raise HTTPException(400, "La réservation n'est pas encore disponible au retrait.")
    slots = _slots_for(cur, resa, datetime.now())
    if not slot_est_valide(slots, body.date, body.debut, body.fin):
        cur.close()
        raise HTTPException(400, "Créneau invalide ou indisponible.")
    cur.execute(
        "UPDATE reservations SET creneau_retrait_date=%s, creneau_retrait_debut=%s, creneau_retrait_fin=%s WHERE id=%s",
        (body.date, body.debut, body.fin, resa_id),
    )
    conn.commit()
    cur.close()
    return {"ok": True, "creneau": {"date": body.date, "debut": body.debut, "fin": body.fin}}
