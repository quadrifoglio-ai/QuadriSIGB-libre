from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import List, Optional
from db import get_db
from auth import get_current_user, require_module_admin

router = APIRouter(prefix="/api/grilles", tags=["grilles"])


class GrilleSousZoneIn(BaseModel):
    code: str
    position: int = 0
    obligatoire: bool = False
    visible: bool = True
    valeur_defaut: Optional[str] = None
    liste_valeurs: Optional[str] = None  # une valeur par ligne
    liste_fermee: bool = False

class GrilleZoneIn(BaseModel):
    code: str
    position: int = 0
    obligatoire: bool = False
    sous_zones: List[GrilleSousZoneIn] = []

class GrilleIn(BaseModel):
    nom: str
    type_doc: str
    description: Optional[str] = None
    is_default: bool = False
    zones: List[GrilleZoneIn] = []
    exemplaire_template_id: Optional[int] = None


def fetch_grille(conn, grille_id: int):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM grilles WHERE id = %s", (grille_id,))
    g = cur.fetchone()
    if not g:
        raise HTTPException(404, "Grille introuvable")
    cur.execute("SELECT * FROM grille_zones WHERE grille_id = %s ORDER BY position", (grille_id,))
    zones = cur.fetchall()
    for z in zones:
        cur.execute("SELECT * FROM grille_sous_zones WHERE grille_zone_id = %s ORDER BY position", (z["id"],))
        z["sous_zones"] = cur.fetchall()
    g["zones"] = zones
    cur.close()
    return g


@router.get("")
def list_grilles(conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM grilles ORDER BY type_doc, nom")
    rows = cur.fetchall()
    cur.close()
    return rows


@router.get("/by_type/{type_doc}")
def get_grille_by_type(type_doc: str, conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT id FROM grilles WHERE type_doc = %s AND is_default = 1 LIMIT 1",
        (type_doc,)
    )
    row = cur.fetchone()
    cur.close()
    if not row:
        return None
    return fetch_grille(conn, row["id"])


@router.get("/{grille_id}")
def get_grille(grille_id: int, conn=Depends(get_db)):
    return fetch_grille(conn, grille_id)


@router.post("", status_code=201)
def create_grille(data: GrilleIn, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor()
    if data.is_default:
        cur.execute("UPDATE grilles SET is_default=0 WHERE type_doc=%s", (data.type_doc,))
    cur.execute(
        "INSERT INTO grilles (nom, type_doc, description, is_default, exemplaire_template_id) VALUES (%s,%s,%s,%s,%s)",
        (data.nom, data.type_doc, data.description, int(data.is_default), data.exemplaire_template_id)
    )
    grille_id = cur.lastrowid
    _save_zones(cur, grille_id, data.zones)
    conn.commit()
    cur.close()
    return fetch_grille(conn, grille_id)


@router.put("/{grille_id}")
def update_grille(grille_id: int, data: GrilleIn, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id FROM grilles WHERE id = %s", (grille_id,))
    if not cur.fetchone():
        raise HTTPException(404, "Grille introuvable")
    cur = conn.cursor()
    if data.is_default:
        cur.execute("UPDATE grilles SET is_default=0 WHERE type_doc=%s AND id != %s", (data.type_doc, grille_id))
    cur.execute(
        "UPDATE grilles SET nom=%s, type_doc=%s, description=%s, is_default=%s, exemplaire_template_id=%s WHERE id=%s",
        (data.nom, data.type_doc, data.description, int(data.is_default), data.exemplaire_template_id, grille_id)
    )
    cur.execute("DELETE FROM grille_zones WHERE grille_id = %s", (grille_id,))
    _save_zones(cur, grille_id, data.zones)
    conn.commit()
    cur.close()
    return fetch_grille(conn, grille_id)


@router.delete("/{grille_id}")
def delete_grille(grille_id: int, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor()
    cur.execute("DELETE FROM grilles WHERE id = %s", (grille_id,))
    conn.commit()
    cur.close()
    return {"ok": True}


def _save_zones(cur, grille_id: int, zones: List[GrilleZoneIn]):
    for z in zones:
        cur.execute(
            "INSERT INTO grille_zones (grille_id, code, position, obligatoire) VALUES (%s,%s,%s,%s)",
            (grille_id, z.code, z.position, int(z.obligatoire))
        )
        gz_id = cur.lastrowid
        for sz in z.sous_zones:
            cur.execute(
                "INSERT INTO grille_sous_zones (grille_zone_id, code, position, obligatoire, visible, valeur_defaut, liste_valeurs, liste_fermee) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                (gz_id, sz.code, sz.position, int(sz.obligatoire), int(sz.visible), sz.valeur_defaut or None,
                 sz.liste_valeurs or None, int(sz.liste_fermee))
            )
