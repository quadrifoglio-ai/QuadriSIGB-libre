"""
Indexation Meilisearch des mots OCRisés (index `ocr_words`).

Un document = un mot reconnu, avec coordonnées dans la page :
    {
      "id": "<notice_image_id>:<page>:<seq>",
      "notice_image_id": int,
      "notice_id": int,
      "page": int,
      "text": str,
      "x": int, "y": int, "w": int, "h": int,
      "line_id": str | null,
      "lang": str,
    }

Permet :
    - Recherche plein texte sur les fonds patrimoniaux numérisés
    - Renvoi des cadres de mots, pour le surlignage dans la visionneuse
    - Filtrage par notice_id / notice_image_id / page (cas des périodiques)
"""
from __future__ import annotations

import logging
import os
from typing import Iterable, Optional

import meilisearch

from services.ocr_service import OcrWord

logger = logging.getLogger(__name__)

MEILI_URL = os.getenv("MEILI_URL", "http://meilisearch:7700")
MEILI_KEY = os.getenv("MEILI_KEY", "changeme_meili")
INDEX_NAME = "ocr_words"

_client: Optional[meilisearch.Client] = None


def get_client() -> meilisearch.Client:
    global _client
    if _client is None:
        _client = meilisearch.Client(MEILI_URL, MEILI_KEY)
    return _client


def get_index():
    client = get_client()
    try:
        return client.index(INDEX_NAME)
    except Exception:
        client.create_index(INDEX_NAME, {"primaryKey": "id"})
        return client.index(INDEX_NAME)


def ensure_settings():
    """À appeler au boot — configure les attributs filtrables, searchables, facettes."""
    idx = get_index()
    idx.update_settings({
        "searchableAttributes": ["text"],
        "filterableAttributes": ["notice_id", "notice_image_id", "page", "lang"],
        "sortableAttributes": ["page"],
        "rankingRules": ["words", "typo", "proximity", "attribute", "sort", "exactness"],
    })


# ── Indexation ───────────────────────────────────────────────────────────────


def index_words(*, notice_image_id: int, notice_id: int, words: Iterable[OcrWord],
                lang: str = "fra"):
    """Indexe un lot de mots OCR pour une image / un PDF."""
    docs = []
    for seq, w in enumerate(words):
        if not (w.text or "").strip():
            continue
        docs.append({
            "id": f"{notice_image_id}:{w.page}:{seq}",
            "notice_image_id": notice_image_id,
            "notice_id": notice_id,
            "page": w.page,
            "text": w.text,
            "x": w.x, "y": w.y, "w": w.w, "h": w.h,
            "line_id": w.line_id,
            "lang": lang,
        })
    if not docs:
        return
    # On purge d'abord les anciens documents de cette image (réindexation safe).
    delete_for_image(notice_image_id)
    get_index().add_documents(docs)


def delete_for_image(notice_image_id: int):
    try:
        get_index().delete_documents(filter=f"notice_image_id = {notice_image_id}")
    except Exception as e:
        logger.warning(f"[ocr_index] delete_for_image #{notice_image_id} : {e}")


def delete_for_notice(notice_id: int):
    try:
        get_index().delete_documents(filter=f"notice_id = {notice_id}")
    except Exception as e:
        logger.warning(f"[ocr_index] delete_for_notice #{notice_id} : {e}")


# ── Recherche ────────────────────────────────────────────────────────────────


def search(query: str, *, notice_id: int | None = None,
           notice_image_id: int | None = None, limit: int = 100,
           offset: int = 0) -> dict:
    """Recherche dans les mots OCR. Renvoie hits Meilisearch (incluant bbox)."""
    params: dict = {"limit": limit, "offset": offset, "attributesToHighlight": ["text"]}
    filters = []
    if notice_id is not None:
        filters.append(f"notice_id = {notice_id}")
    if notice_image_id is not None:
        filters.append(f"notice_image_id = {notice_image_id}")
    if filters:
        params["filter"] = " AND ".join(filters)
    return get_index().search(query, params)
