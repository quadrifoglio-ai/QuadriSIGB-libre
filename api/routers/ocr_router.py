"""
Endpoints OCR + ALTO + recherche plein texte sur documents numérisés.

Cible :
    - OCRiser à la demande les documents patrimoniaux (PDF, JPG, PNG, TIFF)
    - Exporter le rendu au format ALTO XML (intégration tiers, conservation)
    - Indexer les mots reconnus pour la recherche plein texte côté portail
    - Fournir les bbox au pixel pour le highlight dans la visionneuse OSD
    - Filtrer par notice / image / page pour les périodiques numérisés
"""
from __future__ import annotations

import logging
from pathlib import Path

from fastapi import APIRouter, Body, Depends, HTTPException
from fastapi.responses import FileResponse

from auth import get_current_user, require_module_admin

_require_cat = require_module_admin("catalogage")
from db import get_db, get_db_connection
from services import ocr_index, ocr_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["ocr"])


# ── Admin : lancement OCR ────────────────────────────────────────────────────


@router.post("/ocr/run/{notice_image_id}")
def run_ocr_single(
    notice_image_id: int,
    sync: bool = False,
    lang: str = ocr_service.DEFAULT_LANGS,
    conn=Depends(get_db),
    _user=Depends(_require_cat),
):
    """Lance l'OCR (sync ou async) pour une notice_image. Réponse immédiate en async."""
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, ocr_status FROM notice_images WHERE id=%s", (notice_image_id,))
    row = cur.fetchone()
    cur.close()
    if not row:
        raise HTTPException(404, "notice_image introuvable")

    if sync:
        result = ocr_service.run_ocr(notice_image_id, conn, lang=lang)
        return {
            "status": "done",
            "pages": result.pages,
            "words": result.words_count,
            "skipped_existing_text": result.skipped_existing_text,
        }
    ocr_service.run_ocr_async(notice_image_id, get_db_connection, lang=lang)
    return {"status": "queued"}


@router.post("/ocr/bulk")
def run_ocr_bulk(
    payload: dict = Body(..., example={"notice_image_ids": [1, 2, 3]}),
    lang: str = ocr_service.DEFAULT_LANGS,
    _user=Depends(_require_cat),
):
    """Enfile un lot de notice_image_ids pour OCR asynchrone."""
    ids = payload.get("notice_image_ids") or []
    if not isinstance(ids, list) or not all(isinstance(i, int) for i in ids):
        raise HTTPException(400, "notice_image_ids doit être une liste d'entiers")
    for nid in ids:
        ocr_service.run_ocr_async(nid, get_db_connection, lang=lang)
    return {"queued": len(ids)}


@router.get("/ocr/status/{notice_image_id}")
def ocr_status(notice_image_id: int, conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute(
        """SELECT id, ocr_status, ocr_lang, ocr_words_count, ocr_at, ocr_error
             FROM notice_images WHERE id=%s""",
        (notice_image_id,),
    )
    row = cur.fetchone()
    cur.close()
    if not row:
        raise HTTPException(404, "notice_image introuvable")
    return row


@router.get("/ocr/alto/{notice_image_id}")
def get_alto(
    notice_image_id: int,
    conn=Depends(get_db),
    _user=Depends(_require_cat),
):
    """Renvoie l'ALTO XML brut (export, contrôle qualité, intégration tiers)."""
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT notice_id, filename, ocr_alto_path FROM notice_images WHERE id=%s",
        (notice_image_id,),
    )
    row = cur.fetchone()
    cur.close()
    if not row or not row["ocr_alto_path"]:
        raise HTTPException(404, "ALTO indisponible (OCR non effectué)")
    path = Path(row["ocr_alto_path"])
    if not path.is_absolute():
        path = ocr_service.IMAGES_DIR.parent / row["ocr_alto_path"]
    if not path.exists():
        raise HTTPException(404, "Fichier ALTO introuvable sur le disque")
    return FileResponse(str(path), media_type="application/xml",
                        filename=f"image_{notice_image_id}.alto.xml")


# ── Public : recherche plein texte + bbox highlight ──────────────────────────


@router.get("/public/ocr/search")
def public_ocr_search(q: str, limit: int = 50, offset: int = 0,
                      notice_id: int | None = None):
    """Recherche plein texte dans tous les documents numérisés OCRisés.

    Sortie agrégée : groupes par notice_id avec compteur de matches et 1er hit.
    """
    if not q or len(q.strip()) < 2:
        raise HTTPException(400, "Requête trop courte (min 2 caractères)")
    res = ocr_index.search(q, notice_id=notice_id, limit=limit, offset=offset)
    return res


@router.get("/public/notices/{notice_id}/ocr-hits")
def public_notice_ocr_hits(notice_id: int, q: str, limit: int = 200):
    """Bbox pour highlight d'un terme dans la visionneuse OSD d'une notice."""
    if not q or len(q.strip()) < 1:
        raise HTTPException(400, "Requête vide")
    res = ocr_index.search(q, notice_id=notice_id, limit=limit)
    hits = res.get("hits", [])
    # Format prêt à consommer côté frontend (overlay coords).
    return {
        "notice_id": notice_id,
        "query": q,
        "count": res.get("estimatedTotalHits", len(hits)),
        "hits": [
            {
                "notice_image_id": h["notice_image_id"],
                "page": h["page"],
                "x": h["x"], "y": h["y"], "w": h["w"], "h": h["h"],
                "text": h["text"],
            }
            for h in hits
        ],
    }
