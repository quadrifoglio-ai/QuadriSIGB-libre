"""Vérification des liens 856 du DAM — écran « Liens cassés »."""
from fastapi import APIRouter, Depends
from db import get_db
from auth import require_module_admin

router = APIRouter(prefix="/api/dam", tags=["dam-liens"])
_admin = require_module_admin("catalogage")


@router.get("/liens-casses", summary="Liste des liens 856 cassés",
            description="Liens de ressource électronique (856$u) détectés comme cassés lors de la dernière vérification.")
def liens_casses(conn=Depends(get_db), _=Depends(_admin)):
    cur = conn.cursor()
    cur.execute("""
        SELECT lv.id, lv.notice_id, lv.url, lv.http_code, lv.checked_at,
               COALESCE(MAX(CASE WHEN z.code='200' AND sz.code='a' THEN sz.valeur END), '[sans titre]') AS titre
        FROM liens_856_verif lv
        LEFT JOIN zones z ON z.notice_id = lv.notice_id AND z.code='200'
        LEFT JOIN sous_zones sz ON sz.zone_id = z.id AND sz.code='a'
        GROUP BY lv.id, lv.notice_id, lv.url, lv.http_code, lv.checked_at
        ORDER BY lv.checked_at DESC, lv.notice_id
    """)
    cols = [d[0] for d in cur.description]
    rows = [dict(zip(cols, r)) for r in cur.fetchall()]
    cur.close()
    for r in rows:
        if r.get("checked_at"):
            r["checked_at"] = str(r["checked_at"])
    return rows


@router.post("/verif-liens", summary="Lancer la vérification des liens 856",
             description="Vérifie immédiatement l'intégrité de tous les liens 856 (fichiers internes + URL externes) et met à jour la liste des liens cassés.")
def verif_liens(conn=Depends(get_db), _=Depends(_admin)):
    from services.liens_dam import verifier_liens
    return verifier_liens(conn)
