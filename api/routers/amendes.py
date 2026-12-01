"""
Gestion des amendes et suspensions.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from typing import Optional
from datetime import date, timedelta
from db import get_db
from auth import get_current_user

router = APIRouter(prefix="/api/amendes", tags=["amendes"])


# ── Schemas ───────────────────────────────────────────────────────────────────

class AmendeUpdate(BaseModel):
    statut: str
    note: Optional[str] = None

class SuspensionLevee(BaseModel):
    note: Optional[str] = None


# ── Helpers (appelés aussi depuis circulation) ────────────────────────────────

def get_params_retard(cur, usager_id: int) -> dict:
    """Récupère les paramètres de retard du type d'abonnement de l'usager."""
    cur.execute("""
        SELECT ta.mode_retard, ta.tarif_retard_jour,
               ta.retard_amende_max, ta.suspension_jours_par_jour
        FROM usagers u
        LEFT JOIN types_abonnement ta ON ta.id = u.type_abonnement_id
        WHERE u.id = %s
    """, (usager_id,))
    row = cur.fetchone()
    if not row or not row[0]:
        return {"mode_retard": "aucun", "tarif_retard_jour": 0.10,
                "retard_amende_max": 5.00, "suspension_jours_par_jour": 1}
    return {
        "mode_retard": row[0],
        "tarif_retard_jour": float(row[1] or 0),
        "retard_amende_max": float(row[2] or 0),
        "suspension_jours_par_jour": int(row[3] or 1),
    }


def appliquer_retard(cur, conn, usager_id: int, pret_id: int, jours_retard: int):
    """Crée amende et/ou suspension selon les paramètres de l'abonnement."""
    if jours_retard <= 0:
        return {"amende": None, "suspension": None}

    params = get_params_retard(cur, usager_id)
    mode = params["mode_retard"]
    result = {"amende": None, "suspension": None}

    if mode in ("amende", "amende_et_suspension"):
        montant = min(
            round(jours_retard * params["tarif_retard_jour"], 2),
            params["retard_amende_max"]
        )
        if montant > 0:
            cur.execute(
                "INSERT INTO amendes (usager_id, pret_id, jours_retard, montant, statut) "
                "VALUES (%s,%s,%s,%s,'en_cours')",
                (usager_id, pret_id, jours_retard, montant)
            )
            amende_id = cur.lastrowid
            # Débiter le portefeuille
            cur.execute(
                "UPDATE usagers SET solde_portefeuille = solde_portefeuille - %s WHERE id=%s",
                (montant, usager_id)
            )
            # Enregistrer le mouvement
            try:
                from routers.portefeuille_router import log_mouvement
                log_mouvement(cur, usager_id, 'debit', montant,
                              f"Amende retard ({jours_retard}j)", reference_id=amende_id)
            except Exception:
                pass  # table peut ne pas encore exister
            result["amende"] = {"id": amende_id, "montant": montant}

    if mode in ("suspension", "amende_et_suspension"):
        jours_susp = jours_retard * params["suspension_jours_par_jour"]
        jours_susp = max(1, min(jours_susp, 365))
        today = date.today()
        date_fin = today + timedelta(days=jours_susp)
        motif = f"Retard de {jours_retard} jour{'s' if jours_retard > 1 else ''}"
        cur.execute(
            "INSERT INTO suspensions (usager_id, pret_id, date_debut, date_fin, motif) "
            "VALUES (%s,%s,%s,%s,%s)",
            (usager_id, pret_id, today, date_fin, motif)
        )
        result["suspension"] = {"date_fin": str(date_fin), "jours": jours_susp}

    conn.commit()
    return result


def check_suspension_active(cur, usager_id: int) -> Optional[dict]:
    """Retourne la suspension active si elle existe."""
    cur.execute(
        "SELECT id, date_fin, motif FROM suspensions "
        "WHERE usager_id=%s AND levee=0 AND date_fin >= %s "
        "ORDER BY date_fin DESC LIMIT 1",
        (usager_id, date.today())
    )
    row = cur.fetchone()
    if row:
        return {"id": row[0], "date_fin": str(row[1]), "motif": row[2]}
    return None


# ── Amendes ───────────────────────────────────────────────────────────────────

@router.get("")
def list_amendes(
    usager_id: Optional[int] = None,
    statut: str = "en_cours",
    limit: int = 100,
    conn=Depends(get_db), _=Depends(get_current_user)
):
    cur = conn.cursor()
    where, params = ["a.statut=%s"], [statut]
    if usager_id:
        where.append("a.usager_id=%s"); params.append(usager_id)
    cur.execute(f"""
        SELECT a.id, a.usager_id, a.pret_id, a.jours_retard, a.montant,
               a.statut, a.note, a.created_at,
               u.nom, u.prenom, u.numero
        FROM amendes a
        JOIN usagers u ON u.id = a.usager_id
        WHERE {' AND '.join(where)}
        ORDER BY a.created_at DESC LIMIT %s
    """, params + [limit])
    cols = ['id','usager_id','pret_id','jours_retard','montant','statut',
            'note','created_at','nom','prenom','numero']
    rows = cur.fetchall()
    cur.close()
    result = [dict(zip(cols, r)) for r in rows]
    for d in result:
        if d['created_at']: d['created_at'] = str(d['created_at'])
        if d['montant']: d['montant'] = float(d['montant'])
    return result


@router.patch("/{amende_id}")
def update_amende(amende_id: int, body: AmendeUpdate,
                  conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("SELECT id, usager_id, montant, statut FROM amendes WHERE id=%s", (amende_id,))
    row = cur.fetchone()
    if not row: raise HTTPException(404, "Amende introuvable")
    amende_id_, usager_id, montant, statut_actuel = row

    # Si on passe de en_cours à payée → le portefeuille a déjà été débité, rien à faire
    # Si on annule ou dispense une amende en_cours → rembourser le portefeuille
    if statut_actuel == "en_cours" and body.statut in ("annulee", "dispensee"):
        cur.execute(
            "UPDATE usagers SET solde_portefeuille = solde_portefeuille + %s WHERE id=%s",
            (montant, usager_id)
        )
        try:
            from routers.portefeuille_router import log_mouvement
            log_mouvement(cur, usager_id, 'credit', float(montant),
                          f"Remboursement amende ({body.statut})", reference_id=amende_id_)
        except Exception:
            pass

    cur.execute(
        "UPDATE amendes SET statut=%s, note=%s WHERE id=%s",
        (body.statut, body.note, amende_id)
    )
    conn.commit()
    cur.close()
    return {"ok": True}


# ── Suspensions ───────────────────────────────────────────────────────────────

@router.get("/suspensions")
def list_suspensions(
    usager_id: Optional[int] = None,
    actives_only: bool = True,
    conn=Depends(get_db), _=Depends(get_current_user)
):
    cur = conn.cursor()
    where, params = ["1=1"], []
    if usager_id:
        where.append("s.usager_id=%s"); params.append(usager_id)
    if actives_only:
        where.append("s.levee=0 AND s.date_fin >= %s"); params.append(date.today())
    cur.execute(f"""
        SELECT s.id, s.usager_id, s.date_debut, s.date_fin, s.motif, s.levee,
               u.nom, u.prenom, u.numero
        FROM suspensions s
        JOIN usagers u ON u.id = s.usager_id
        WHERE {' AND '.join(where)}
        ORDER BY s.date_fin DESC LIMIT 200
    """, params)
    cols = ['id','usager_id','date_debut','date_fin','motif','levee','nom','prenom','numero']
    rows = cur.fetchall()
    cur.close()
    result = [dict(zip(cols, r)) for r in rows]
    for d in result:
        for k in ('date_debut','date_fin'):
            if d[k]: d[k] = str(d[k])
    return result


@router.post("/suspensions/{susp_id}/lever")
def lever_suspension(susp_id: int, body: SuspensionLevee,
                     conn=Depends(get_db), current=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("SELECT id FROM suspensions WHERE id=%s", (susp_id,))
    if not cur.fetchone(): raise HTTPException(404, "Suspension introuvable")
    from datetime import datetime
    cur.execute(
        "UPDATE suspensions SET levee=1, levee_par=%s, levee_at=%s, motif=CONCAT(motif, %s) WHERE id=%s",
        (current.get("sub"), datetime.now(), f" [Levée: {body.note or 'manuelle'}]", susp_id)
    )
    conn.commit()
    cur.close()
    return {"ok": True}


@router.get("/usager/{usager_id}/situation")
def situation_usager(usager_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    """Résumé amendes + suspension pour un usager."""
    cur = conn.cursor()
    cur.execute(
        "SELECT COALESCE(SUM(montant),0) FROM amendes WHERE usager_id=%s AND statut='en_cours'",
        (usager_id,)
    )
    total_amendes = float(cur.fetchone()[0])

    cur.execute(
        "SELECT solde_portefeuille FROM usagers WHERE id=%s", (usager_id,)
    )
    row = cur.fetchone()
    solde = float(row[0]) if row else 0.0

    suspension = check_suspension_active(cur, usager_id)

    cur.execute(
        "SELECT COUNT(*) FROM amendes WHERE usager_id=%s AND statut='en_cours'",
        (usager_id,)
    )
    nb_amendes = cur.fetchone()[0]

    cur.close()
    return {
        "total_amendes": total_amendes,
        "nb_amendes": nb_amendes,
        "solde_portefeuille": solde,
        "suspension_active": suspension,
        "bloque": suspension is not None,
    }
