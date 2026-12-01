"""Types de document exemplaire — paramétrable."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional
from db import get_db
from auth import get_current_user, require_module_admin

router = APIRouter(prefix="/api/types-doc-exemplaire", tags=["types_doc"])


class TypeDocIn(BaseModel):
    code: str
    label: str
    icone: Optional[str] = ""
    ordre: int = 0
    actif: bool = True


@router.get("")
def list_types(actif_only: bool = True, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    sql = "SELECT id, code, label, icone, ordre, actif FROM types_doc_exemplaire"
    if actif_only:
        sql += " WHERE actif=1"
    sql += " ORDER BY ordre, label"
    cur.execute(sql)
    cols = [d[0] for d in cur.description]
    rows = [dict(zip(cols, r)) for r in cur.fetchall()]
    cur.close()
    return rows


@router.post("", status_code=201)
def create_type(body: TypeDocIn, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO types_doc_exemplaire (code, label, icone, ordre, actif) VALUES (%s,%s,%s,%s,%s)",
        (body.code, body.label, body.icone, body.ordre, int(body.actif))
    )
    conn.commit()
    new_id = cur.lastrowid
    cur.close()
    return {"id": new_id, "code": body.code, "label": body.label}


@router.put("/{type_id}")
def update_type(type_id: int, body: TypeDocIn, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor()
    cur.execute(
        "UPDATE types_doc_exemplaire SET code=%s, label=%s, icone=%s, ordre=%s, actif=%s WHERE id=%s",
        (body.code, body.label, body.icone, body.ordre, int(body.actif), type_id)
    )
    conn.commit()
    cur.close()
    return {"ok": True}


@router.delete("/{type_id}", status_code=204)
def delete_type(type_id: int, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor()
    cur.execute("DELETE FROM types_doc_exemplaire WHERE id=%s", (type_id,))
    conn.commit()
    cur.close()
