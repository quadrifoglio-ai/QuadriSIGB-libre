"""
Gestion des fonds — regroupement logique de collections.
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional
from db import get_db
from auth import get_current_user, require_admin_general

router = APIRouter(prefix="/api/fonds", tags=["fonds"])


class FondsIn(BaseModel):
    code: str
    nom: str
    description: Optional[str] = None
    position: int = 0


@router.get("", summary="Liste des fonds",
    description="Retourne tous les fonds actifs avec le nombre d'exemplaires rattachés.")
def list_fonds(conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT f.*, COUNT(e.id) AS nb_exemplaires
        FROM fonds f
        LEFT JOIN exemplaires e ON e.fonds_id = f.id AND e.statut != 'desherbee'
        WHERE f.actif = 1
        GROUP BY f.id
        ORDER BY f.position, f.nom
    """)
    rows = cur.fetchall()
    cur.close()
    for r in rows:
        for k in ("created_at", "updated_at"):
            if r.get(k): r[k] = str(r[k])
    return rows


@router.post("", status_code=201, summary="Créer un fonds")
def create_fonds(body: FondsIn, conn=Depends(get_db), _=Depends(require_admin_general)):
    cur = conn.cursor()
    cur.execute("INSERT INTO fonds (code, nom, description, position) VALUES (%s,%s,%s,%s)",
                (body.code, body.nom, body.description, body.position))
    conn.commit()
    fid = cur.lastrowid
    cur.close()
    return {"id": fid, "ok": True}


@router.put("/{fid}", summary="Modifier un fonds")
def update_fonds(fid: int, body: FondsIn, conn=Depends(get_db), _=Depends(require_admin_general)):
    cur = conn.cursor()
    cur.execute("UPDATE fonds SET code=%s, nom=%s, description=%s, position=%s WHERE id=%s",
                (body.code, body.nom, body.description, body.position, fid))
    conn.commit()
    cur.close()
    return {"ok": True}


@router.delete("/{fid}", summary="Supprimer un fonds")
def delete_fonds(fid: int, conn=Depends(get_db), _=Depends(require_admin_general)):
    cur = conn.cursor()
    # Détacher les exemplaires
    cur.execute("UPDATE exemplaires SET fonds_id=NULL WHERE fonds_id=%s", (fid,))
    cur.execute("DELETE FROM fonds WHERE id=%s", (fid,))
    conn.commit()
    cur.close()
    return {"ok": True}
