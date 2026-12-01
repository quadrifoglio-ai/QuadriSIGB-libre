"""
Endpoints recherche visuelle CLIP — image inversée et image-par-texte.

Permet :
    - de retrouver les images les plus proches visuellement d'une image
      fournie par l'utilisateur (image-to-image)
    - de retrouver les images correspondant à une description textuelle,
      même si l'image n'a aucune métadonnée textuelle ("photographie d'une
      cour de prison", "gravure du XIXe", …)
    - de réindexer en masse un fonds existant (backfill admin)
"""
from __future__ import annotations

import io
import logging
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from PIL import Image

from auth import get_current_user, require_module_admin

_require_cat = require_module_admin("catalogage")
from db import get_db
from services import clip_search

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["clip"])


# ── Helpers ──────────────────────────────────────────────────────────────────


def _enrich_hits(conn, hits: list[tuple[int, float]]):
    """Joint les hits CLIP avec les notices pour renvoyer titre + URL d'image."""
    if not hits:
        return []
    ids = [h[0] for h in hits]
    placeholders = ",".join(["%s"] * len(ids))
    cur = conn.cursor(dictionary=True)
    cur.execute(
        f"""
        SELECT ni.id AS image_id, ni.notice_id, ni.filename, ni.legende, ni.mime_type,
               MAX(CASE WHEN z.code='200' AND sz.code='a' THEN sz.valeur END) AS titre
          FROM notice_images ni
          LEFT JOIN zones z ON z.notice_id = ni.notice_id
          LEFT JOIN sous_zones sz ON sz.zone_id = z.id
         WHERE ni.id IN ({placeholders})
         GROUP BY ni.id
        """,
        ids,
    )
    rows = {r["image_id"]: r for r in cur.fetchall()}
    cur.close()

    out = []
    for image_id, score in hits:
        r = rows.get(image_id)
        if not r:
            continue
        out.append({
            "image_id": image_id,
            "notice_id": r["notice_id"],
            "titre": r["titre"],
            "legende": r["legende"],
            "score": round(score, 4),
            "thumbnail": f"/api/iiif/{image_id}/full/256,/0/default.jpg",
            "url": f"/api/iiif/{image_id}/full/max/0/default.jpg",
        })
    return out


# ── Recherche par image (image inversée) ─────────────────────────────────────


@router.post("/public/clip/search/by-image", summary="Recherche d'images visuellement similaires")
async def search_by_image(
    file: UploadFile = File(...),
    k: int = Query(20, ge=1, le=100, description="Nombre de résultats à renvoyer"),
    conn=Depends(get_db),
):
    """Upload d'une image → renvoie les `k` images les plus proches du fonds."""
    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(400, "Le fichier doit être une image")
    content = await file.read()
    if len(content) > 20 * 1024 * 1024:
        raise HTTPException(400, "Image trop volumineuse (max 20 Mo)")

    try:
        img = Image.open(io.BytesIO(content)).convert("RGB")
    except Exception:
        raise HTTPException(400, "Image illisible")

    if not clip_search.is_available():
        raise HTTPException(503, "Module CLIP indisponible (modèle non chargé)")

    hits = clip_search.search_by_image_object(img, k=k)
    return {"count": len(hits), "results": _enrich_hits(conn, hits)}


# ── Recherche par texte → images ─────────────────────────────────────────────


@router.get("/public/clip/search/by-text", summary="Recherche d'images par description textuelle")
def search_by_text(
    q: str = Query(..., min_length=2, description="Description textuelle (multilingue)"),
    k: int = Query(20, ge=1, le=100),
    conn=Depends(get_db),
):
    """Renvoie les images du fonds qui correspondent le mieux à la description."""
    if not clip_search.is_available():
        raise HTTPException(503, "Module CLIP indisponible (modèle non chargé)")
    hits = clip_search.search_by_text(q, k=k)
    return {"count": len(hits), "results": _enrich_hits(conn, hits)}


# ── Admin : (ré)indexation ───────────────────────────────────────────────────


@router.post("/clip/reindex", summary="Réindexation CLIP du fonds (admin)")
def reindex(
    max_count: int | None = Query(None, ge=1, description="Limite pour test (défaut : tout)"),
    conn=Depends(get_db),
    _user=Depends(_require_cat),
):
    """Recalcule les embeddings CLIP pour toutes les images.

    Opération longue ; à lancer pendant les heures creuses ou par lot via `max_count`.
    """
    if not clip_search.is_available():
        raise HTTPException(503, "Module CLIP indisponible (modèle non chargé)")
    return clip_search.reindex_all(conn, max_count=max_count)


@router.post("/clip/index/{notice_image_id}", summary="Indexer une image précise (admin)")
def index_one(
    notice_image_id: int,
    conn=Depends(get_db),
    _user=Depends(_require_cat),
):
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT id, notice_id, filename FROM notice_images WHERE id=%s",
        (notice_image_id,),
    )
    img = cur.fetchone()
    cur.close()
    if not img:
        raise HTTPException(404, "notice_image introuvable")
    path = clip_search.UPLOAD_ROOT / str(img["notice_id"]) / img["filename"]
    if not path.exists():
        raise HTTPException(404, "Fichier image introuvable sur le disque")
    if not clip_search.is_available():
        raise HTTPException(503, "Module CLIP indisponible")
    clip_search.index_image(notice_image_id, path)
    return {"status": "indexed", "image_id": notice_image_id}


@router.delete("/clip/index/{notice_image_id}", summary="Supprimer une image de l'index CLIP (admin)")
def delete_one(notice_image_id: int, _user=Depends(_require_cat)):
    if not clip_search.is_available():
        raise HTTPException(503, "Module CLIP indisponible")
    clip_search.delete_image(notice_image_id)
    return {"status": "deleted", "image_id": notice_image_id}
