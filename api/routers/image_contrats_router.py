"""Contrats / licences sur les images numérisées."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional
from db import get_db
from auth import get_current_user

router = APIRouter(prefix="/api", tags=["image-contrats"])


class ContratIn(BaseModel):
    type_contrat: str = "droit_auteur"
    licence_code: Optional[str] = None
    titulaire: Optional[str] = None
    date_debut: Optional[str] = None
    date_fin: Optional[str] = None
    conditions: Optional[str] = None
    filigrane_requis: bool = False
    filigrane_texte: Optional[str] = None


# ── CRUD ────────────────────────────────────────────────────────────────────

@router.get("/images/{image_id}/contrat")
def get_contrat(image_id: int, conn=Depends(get_db), _user=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute(
        "SELECT id, notice_image_id, type_contrat, licence_code, titulaire, "
        "date_debut, date_fin, conditions, filigrane_requis, filigrane_texte, "
        "created_at, updated_at "
        "FROM image_contrats WHERE notice_image_id=%s", (image_id,)
    )
    row = cur.fetchone()
    cur.close()
    if not row:
        return None
    cols = ["id", "notice_image_id", "type_contrat", "licence_code", "titulaire",
            "date_debut", "date_fin", "conditions", "filigrane_requis", "filigrane_texte",
            "created_at", "updated_at"]
    d = dict(zip(cols, row))
    d["filigrane_requis"] = bool(d["filigrane_requis"])
    for k in ("date_debut", "date_fin", "created_at", "updated_at"):
        if d[k]:
            d[k] = str(d[k])
    return d


@router.put("/images/{image_id}/contrat")
def upsert_contrat(image_id: int, body: ContratIn,
                   conn=Depends(get_db), _user=Depends(get_current_user)):
    """Créer ou mettre à jour le contrat d'une image."""
    cur = conn.cursor()
    # Vérifier que l'image existe
    cur.execute("SELECT id FROM notice_images WHERE id=%s", (image_id,))
    if not cur.fetchone():
        cur.close()
        raise HTTPException(404, "Image introuvable")

    cur.execute("SELECT id FROM image_contrats WHERE notice_image_id=%s", (image_id,))
    existing = cur.fetchone()

    if existing:
        cur.execute(
            "UPDATE image_contrats SET type_contrat=%s, licence_code=%s, titulaire=%s, "
            "date_debut=%s, date_fin=%s, conditions=%s, filigrane_requis=%s, filigrane_texte=%s "
            "WHERE notice_image_id=%s",
            (body.type_contrat, body.licence_code, body.titulaire,
             body.date_debut or None, body.date_fin or None,
             body.conditions, int(body.filigrane_requis), body.filigrane_texte,
             image_id)
        )
    else:
        cur.execute(
            "INSERT INTO image_contrats (notice_image_id, type_contrat, licence_code, titulaire, "
            "date_debut, date_fin, conditions, filigrane_requis, filigrane_texte) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (image_id, body.type_contrat, body.licence_code, body.titulaire,
             body.date_debut or None, body.date_fin or None,
             body.conditions, int(body.filigrane_requis), body.filigrane_texte)
        )
    conn.commit()
    cur.close()
    return {"ok": True}


@router.delete("/images/{image_id}/contrat", status_code=204)
def delete_contrat(image_id: int, conn=Depends(get_db), _user=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("DELETE FROM image_contrats WHERE notice_image_id=%s", (image_id,))
    conn.commit()
    cur.close()


# ── Contrats par notice (résumé) ────────────────────────────────────────────

@router.get("/notices/{notice_id}/contrats-images")
def contrats_par_notice(notice_id: int, conn=Depends(get_db), _user=Depends(get_current_user)):
    """Liste des contrats pour toutes les images d'une notice."""
    cur = conn.cursor()
    cur.execute(
        "SELECT ic.id, ic.notice_image_id, ic.type_contrat, ic.licence_code, "
        "ic.titulaire, ic.date_debut, ic.date_fin, ic.filigrane_requis, ic.filigrane_texte, "
        "ni.legende, ni.original_filename "
        "FROM image_contrats ic "
        "JOIN notice_images ni ON ni.id = ic.notice_image_id "
        "WHERE ni.notice_id=%s ORDER BY ni.ordre, ni.id",
        (notice_id,)
    )
    cols = ["id", "notice_image_id", "type_contrat", "licence_code", "titulaire",
            "date_debut", "date_fin", "filigrane_requis", "filigrane_texte",
            "legende", "original_filename"]
    rows = []
    for r in cur.fetchall():
        d = dict(zip(cols, r))
        d["filigrane_requis"] = bool(d["filigrane_requis"])
        for k in ("date_debut", "date_fin"):
            if d[k]:
                d[k] = str(d[k])
        rows.append(d)
    cur.close()
    return rows


# ── Application par lot ─────────────────────────────────────────────────────

class ContratBatchIn(BaseModel):
    image_ids: list[int]
    type_contrat: str = "droit_auteur"
    licence_code: Optional[str] = None
    titulaire: Optional[str] = None
    date_debut: Optional[str] = None
    date_fin: Optional[str] = None
    conditions: Optional[str] = None
    filigrane_requis: bool = False
    filigrane_texte: Optional[str] = None


@router.post("/notices/{notice_id}/contrats-images/batch")
def batch_upsert_contrats(notice_id: int, body: ContratBatchIn,
                          conn=Depends(get_db), _user=Depends(get_current_user)):
    """Appliquer le même contrat à plusieurs images d'une notice."""
    cur = conn.cursor()
    count = 0
    for img_id in body.image_ids:
        # Vérifier que l'image appartient bien à cette notice
        cur.execute("SELECT id FROM notice_images WHERE id=%s AND notice_id=%s", (img_id, notice_id))
        if not cur.fetchone():
            continue
        cur.execute("SELECT id FROM image_contrats WHERE notice_image_id=%s", (img_id,))
        if cur.fetchone():
            cur.execute(
                "UPDATE image_contrats SET type_contrat=%s, licence_code=%s, titulaire=%s, "
                "date_debut=%s, date_fin=%s, conditions=%s, filigrane_requis=%s, filigrane_texte=%s "
                "WHERE notice_image_id=%s",
                (body.type_contrat, body.licence_code, body.titulaire,
                 body.date_debut or None, body.date_fin or None,
                 body.conditions, int(body.filigrane_requis), body.filigrane_texte,
                 img_id)
            )
        else:
            cur.execute(
                "INSERT INTO image_contrats (notice_image_id, type_contrat, licence_code, titulaire, "
                "date_debut, date_fin, conditions, filigrane_requis, filigrane_texte) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (img_id, body.type_contrat, body.licence_code, body.titulaire,
                 body.date_debut or None, body.date_fin or None,
                 body.conditions, int(body.filigrane_requis), body.filigrane_texte)
            )
        count += 1
    conn.commit()
    cur.close()
    return {"updated": count}


# ── Info licence publique (pour le catalogue public) ────────────────────────

@router.get("/public/images/{image_id}/licence")
def public_licence(image_id: int, conn=Depends(get_db)):
    """Info licence pour affichage public (pas d'auth)."""
    cur = conn.cursor()
    cur.execute(
        "SELECT type_contrat, licence_code, titulaire FROM image_contrats WHERE notice_image_id=%s",
        (image_id,)
    )
    row = cur.fetchone()
    cur.close()
    if not row:
        return None
    return {"type_contrat": row[0], "licence_code": row[1], "titulaire": row[2]}
