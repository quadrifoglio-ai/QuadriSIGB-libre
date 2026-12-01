"""Recommandation collaborative par co-emprunt — administration.

Le précalcul tourne chaque nuit (scheduler). Ces endpoints permettent de le
relancer à la demande (première mise en service, après une reprise de données)
et d'en consulter l'état.
"""
from fastapi import APIRouter, Depends
from db import get_db
from auth import require_admin_general

admin_router = APIRouter(prefix="/api/admin/reco", tags=["admin-reco"])


@admin_router.post("/rebuild", summary="Recalculer les recommandations collaboratives")
def rebuild_reco(conn=Depends(get_db), _=Depends(require_admin_general)):
    from services.reco_collaborative import rebuild
    n = rebuild(conn)
    return {"ok": True, "paires": n}


@admin_router.get("/status", summary="État du précalcul des recommandations")
def status_reco(conn=Depends(get_db), _=Depends(require_admin_general)):
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*), COUNT(DISTINCT notice_id) FROM reco_co_emprunts")
    total, notices = cur.fetchone()
    cur.close()
    return {"paires": int(total or 0), "notices_couvertes": int(notices or 0)}
