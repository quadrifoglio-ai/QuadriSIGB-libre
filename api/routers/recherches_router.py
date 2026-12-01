"""
Recherches enregistrées — CRUD générique (désherbage, catalogue, exemplaires).
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional
from db import get_db
from auth import get_current_user
import json

router = APIRouter(prefix="/api/recherches-enregistrees", tags=["recherches-enregistrees"])


class RechercheIn(BaseModel):
    module: str   # desherbage, catalogue, exemplaires
    nom: str
    filtres: dict


@router.get("", summary="Liste des recherches enregistrées",
    description="Retourne les recherches enregistrées de l'utilisateur courant, filtrable par module.")
def list_recherches(module: Optional[str] = None, conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    uid = int(user["sub"])
    if module:
        cur.execute(
            "SELECT * FROM recherches_enregistrees WHERE user_id=%s AND module=%s ORDER BY updated_at DESC",
            (uid, module)
        )
    else:
        cur.execute(
            "SELECT * FROM recherches_enregistrees WHERE user_id=%s ORDER BY module, updated_at DESC",
            (uid,)
        )
    rows = cur.fetchall()
    cur.close()
    for r in rows:
        if isinstance(r.get("filtres"), str):
            try: r["filtres"] = json.loads(r["filtres"])
            except: pass
        for k in ("created_at", "updated_at"):
            if r.get(k): r[k] = str(r[k])
    return rows


@router.post("", status_code=201, summary="Enregistrer une recherche",
    description="Sauvegarde les filtres actuels sous un nom pour les rappeler ultérieurement.")
def create_recherche(body: RechercheIn, conn=Depends(get_db), user=Depends(get_current_user)):
    uid = int(user["sub"])
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO recherches_enregistrees (user_id, module, nom, filtres) VALUES (%s, %s, %s, %s)",
        (uid, body.module, body.nom, json.dumps(body.filtres, ensure_ascii=False))
    )
    new_id = cur.lastrowid
    conn.commit()
    cur.close()
    return {"id": new_id, "ok": True}


@router.put("/{rid}", summary="Modifier une recherche enregistrée")
def update_recherche(rid: int, body: RechercheIn, conn=Depends(get_db), user=Depends(get_current_user)):
    uid = int(user["sub"])
    cur = conn.cursor()
    cur.execute("SELECT id FROM recherches_enregistrees WHERE id=%s AND user_id=%s", (rid, uid))
    if not cur.fetchone():
        cur.close(); raise HTTPException(404, "Recherche introuvable")
    cur.execute(
        "UPDATE recherches_enregistrees SET nom=%s, filtres=%s WHERE id=%s",
        (body.nom, json.dumps(body.filtres, ensure_ascii=False), rid)
    )
    conn.commit()
    cur.close()
    return {"ok": True}


@router.delete("/{rid}", summary="Supprimer une recherche enregistrée")
def delete_recherche(rid: int, conn=Depends(get_db), user=Depends(get_current_user)):
    uid = int(user["sub"])
    cur = conn.cursor()
    cur.execute("DELETE FROM recherches_enregistrees WHERE id=%s AND user_id=%s", (rid, uid))
    conn.commit()
    cur.close()
    return {"ok": True}
