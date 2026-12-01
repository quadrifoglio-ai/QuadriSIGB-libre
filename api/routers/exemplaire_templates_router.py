"""
CRUD modèles d'exemplaires.
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional
from db import get_db
from auth import get_current_user, require_module_admin

router = APIRouter(prefix="/api/exemplaire-templates", tags=["exemplaires"])


class TemplateIn(BaseModel):
    nom: str
    cote: Optional[str] = None
    localisation: Optional[str] = None
    section: Optional[str] = None
    type_doc: Optional[str] = None
    pret_possible: bool = True
    reservable: bool = True
    note: Optional[str] = None
    note_interne: Optional[str] = None


def _fmt(r: dict) -> dict:
    r["pret_possible"] = bool(r.get("pret_possible", 1))
    r["reservable"] = bool(r.get("reservable", 1))
    return r


# La lecture reste ouverte aux agents : la fiche d'exemplaire propose ces modèles à tout
# catalogueur, et un agent lit déjà la note interne des exemplaires eux-mêmes.
@router.get("", summary="Liste des modèles d'exemplaires")
def list_templates(conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM exemplaire_templates ORDER BY nom")
    rows = [_fmt(r) for r in cur.fetchall()]
    cur.close()
    return rows


@router.post("", status_code=201, summary="Créer un modèle")
def create_template(body: TemplateIn, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO exemplaire_templates
          (nom, cote, localisation, section, type_doc, pret_possible, reservable, note, note_interne)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
    """, (body.nom, body.cote, body.localisation, body.section,
          body.type_doc, int(body.pret_possible), int(body.reservable), body.note, body.note_interne))
    new_id = cur.lastrowid
    conn.commit()
    cur.close()
    cur2 = conn.cursor(dictionary=True)
    cur2.execute("SELECT * FROM exemplaire_templates WHERE id=%s", (new_id,))
    row = cur2.fetchone()
    cur2.close()
    return _fmt(row)


@router.put("/{tpl_id}", summary="Modifier un modèle")
def update_template(tpl_id: int, body: TemplateIn, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor()
    cur.execute("SELECT id FROM exemplaire_templates WHERE id=%s", (tpl_id,))
    if not cur.fetchone():
        raise HTTPException(404, "Modèle introuvable")
    cur.execute("""
        UPDATE exemplaire_templates SET
          nom=%s, cote=%s, localisation=%s, section=%s, type_doc=%s,
          pret_possible=%s, reservable=%s, note=%s, note_interne=%s
        WHERE id=%s
    """, (body.nom, body.cote, body.localisation, body.section,
          body.type_doc, int(body.pret_possible), int(body.reservable), body.note, body.note_interne, tpl_id))
    conn.commit()
    cur.close()
    cur2 = conn.cursor(dictionary=True)
    cur2.execute("SELECT * FROM exemplaire_templates WHERE id=%s", (tpl_id,))
    row = cur2.fetchone()
    cur2.close()
    return _fmt(row)


@router.delete("/{tpl_id}", status_code=204, summary="Supprimer un modèle")
def delete_template(tpl_id: int, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor()
    cur.execute("DELETE FROM exemplaire_templates WHERE id=%s", (tpl_id,))
    conn.commit()
    cur.close()
