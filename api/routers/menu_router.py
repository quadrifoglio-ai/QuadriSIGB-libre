"""
Configuration du menu de navigation — visibilité des items + liens personnalisés.
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional
from db import get_db
from auth import get_current_user, require_admin_general

router = APIRouter(prefix="/api", tags=["menu"])


# ── Schemas ──────────────────────────────────────────────────────────────────

class VisibilityIn(BaseModel):
    visible: bool

class CustomLinkIn(BaseModel):
    custom_label: str
    custom_url: str
    custom_icon: str = "Link"
    parent_group: str = ""
    position: int = 0
    custom_target: str = "_blank"


# ── Helpers ──────────────────────────────────────────────────────────────────

COLS = ["id", "item_key", "visible", "is_custom", "custom_label", "custom_url",
        "custom_icon", "custom_target", "parent_group", "position"]

def _row_to_dict(row):
    d = dict(zip(COLS, row))
    d["visible"] = bool(d["visible"])
    d["is_custom"] = bool(d["is_custom"])
    return d


# ── Admin endpoints ──────────────────────────────────────────────────────────

@router.get("/admin/menu")
def list_menu_config(conn=Depends(get_db), _=Depends(require_admin_general)):
    cur = conn.cursor()
    cur.execute(f"SELECT {','.join(COLS)} FROM menu_config ORDER BY parent_group, position, id")
    rows = [_row_to_dict(r) for r in cur.fetchall()]
    cur.close()
    return rows


@router.put("/admin/menu/{item_key:path}")
def toggle_visibility(item_key: str, body: VisibilityIn,
                      conn=Depends(get_db), _=Depends(require_admin_general)):
    cur = conn.cursor()
    cur.execute("SELECT id FROM menu_config WHERE item_key=%s", (item_key,))
    row = cur.fetchone()
    if row:
        cur.execute("UPDATE menu_config SET visible=%s WHERE item_key=%s",
                    (1 if body.visible else 0, item_key))
    else:
        cur.execute(
            "INSERT INTO menu_config (item_key, visible, is_custom) VALUES (%s,%s,0)",
            (item_key, 1 if body.visible else 0))
    conn.commit()
    cur.close()
    return {"ok": True}


@router.post("/admin/menu/custom", status_code=201)
def add_custom_link(body: CustomLinkIn,
                    conn=Depends(get_db), _=Depends(require_admin_general)):
    cur = conn.cursor()
    item_key = f"custom_{body.custom_label.lower().replace(' ', '_')}_{id(body) % 10000}"
    cur.execute("""
        INSERT INTO menu_config
            (item_key, visible, is_custom, custom_label, custom_url, custom_icon,
             custom_target, parent_group, position)
        VALUES (%s, 1, 1, %s, %s, %s, %s, %s, %s)
    """, (item_key, body.custom_label, body.custom_url, body.custom_icon,
          body.custom_target, body.parent_group, body.position))
    new_id = cur.lastrowid
    conn.commit()
    cur.close()
    return {"id": new_id, "item_key": item_key}


@router.delete("/admin/menu/custom/{row_id}")
def delete_custom_link(row_id: int,
                       conn=Depends(get_db), _=Depends(require_admin_general)):
    cur = conn.cursor()
    cur.execute("DELETE FROM menu_config WHERE id=%s AND is_custom=1", (row_id,))
    if cur.rowcount == 0:
        cur.close()
        raise HTTPException(404, "Lien personnalisé introuvable")
    conn.commit()
    cur.close()
    return {"ok": True}


# ── Public-ish endpoint (auth required, not admin) ──────────────────────────

@router.get("/menu-config")
def get_menu_config(conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute(f"SELECT {','.join(COLS)} FROM menu_config ORDER BY parent_group, position, id")
    rows = [_row_to_dict(r) for r in cur.fetchall()]
    cur.close()
    # Split into visibility map and custom items
    visibility = {}
    custom_items = []
    for r in rows:
        if r["is_custom"]:
            custom_items.append(r)
        else:
            visibility[r["item_key"]] = r["visible"]
    return {"visibility": visibility, "custom_items": custom_items}
