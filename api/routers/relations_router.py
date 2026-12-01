"""
Router Notice Relations — liens parent-enfant (notices analytiques).
Zones UNIMARC : 461 (ensemble), 462 (sous-ensemble), 463 (partie de), 464 (partie constitutive).
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional, List
from db import get_db
from auth import get_current_user

router = APIRouter(prefix="/api/notices", tags=["relations"])


class RelationIn(BaseModel):
    child_id: int
    position: int = 0


class RelationOut(BaseModel):
    id: int
    notice_id: int
    titre: Optional[str]
    type_doc: Optional[str]
    position: int


def _get_titre(cur, notice_id: int) -> Optional[str]:
    cur.execute("""
        SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id
        WHERE z.notice_id=%s AND z.code='200' AND sz.code='a' LIMIT 1
    """, (notice_id,))
    r = cur.fetchone()
    return r["valeur"] if r else None


@router.get("/{notice_id}/children")
def get_children(notice_id: int, conn=Depends(get_db), user=Depends(get_current_user)):
    """Récupère les notices filles (parties constitutives) d'une notice mère."""
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT nr.id AS relation_id, nr.child_id AS notice_id, nr.position, n.type_doc
        FROM notice_relations nr
        JOIN notices n ON n.id = nr.child_id
        WHERE nr.parent_id = %s
        ORDER BY nr.position, nr.child_id
    """, (notice_id,))
    rows = cur.fetchall()
    for r in rows:
        r["titre"] = _get_titre(cur, r["notice_id"])
    cur.close()
    return rows


@router.get("/{notice_id}/parents")
def get_parents(notice_id: int, conn=Depends(get_db), user=Depends(get_current_user)):
    """Récupère les notices mères dont cette notice fait partie."""
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT nr.id AS relation_id, nr.parent_id AS notice_id, nr.position, n.type_doc
        FROM notice_relations nr
        JOIN notices n ON n.id = nr.parent_id
        WHERE nr.child_id = %s
        ORDER BY nr.position
    """, (notice_id,))
    rows = cur.fetchall()
    for r in rows:
        r["titre"] = _get_titre(cur, r["notice_id"])
    cur.close()
    return rows


@router.post("/{notice_id}/children", status_code=201)
def add_child(notice_id: int, data: RelationIn, conn=Depends(get_db), user=Depends(get_current_user)):
    """Ajoute une notice fille à une notice mère."""
    if data.child_id == notice_id:
        raise HTTPException(400, "Une notice ne peut pas être liée à elle-même")

    cur = conn.cursor(dictionary=True)
    # Vérifier que la notice fille existe
    cur.execute("SELECT id FROM notices WHERE id=%s", (data.child_id,))
    if not cur.fetchone():
        raise HTTPException(404, f"Notice #{data.child_id} introuvable")

    # Vérifier qu'il n'y a pas de boucle (la fille ne doit pas être parente de la mère)
    cur.execute("SELECT id FROM notice_relations WHERE parent_id=%s AND child_id=%s", (data.child_id, notice_id))
    if cur.fetchone():
        raise HTTPException(400, "Relation circulaire détectée")

    try:
        cur.execute(
            "INSERT INTO notice_relations (parent_id, child_id, position) VALUES (%s, %s, %s)",
            (notice_id, data.child_id, data.position)
        )
        conn.commit()
    except Exception as e:
        if "Duplicate" in str(e):
            raise HTTPException(409, "Cette relation existe déjà")
        raise

    rid = cur.lastrowid
    cur.close()
    return {"id": rid, "parent_id": notice_id, "child_id": data.child_id, "position": data.position}


@router.delete("/{notice_id}/relations/{relation_id}")
def remove_relation(notice_id: int, relation_id: int, conn=Depends(get_db), user=Depends(get_current_user)):
    """Supprime une relation parent-enfant."""
    cur = conn.cursor()
    cur.execute(
        "DELETE FROM notice_relations WHERE id=%s AND (parent_id=%s OR child_id=%s)",
        (relation_id, notice_id, notice_id)
    )
    if cur.rowcount == 0:
        raise HTTPException(404, "Relation introuvable")
    conn.commit()
    cur.close()
    return {"ok": True}


@router.patch("/{notice_id}/relations/{relation_id}/position")
def update_position(notice_id: int, relation_id: int, position: int, conn=Depends(get_db), user=Depends(get_current_user)):
    """Met à jour l'ordre d'une relation."""
    cur = conn.cursor()
    cur.execute(
        "UPDATE notice_relations SET position=%s WHERE id=%s AND parent_id=%s",
        (position, relation_id, notice_id)
    )
    conn.commit()
    cur.close()
    return {"ok": True}
