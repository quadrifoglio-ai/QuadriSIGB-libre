"""
Recherche visuelle CLIP — image inversée et image-par-texte.

Permet de retrouver dans le fonds numérisé les images les plus proches :
    - d'une image fournie (« cherche-moi les gravures qui ressemblent à celle-ci »)
    - d'une description textuelle (« cherche-moi les photographies de cellule »)

Deux modèles, un seul espace :
    - `clip-ViT-B-32` encode les images. C'est la tour visuelle de CLIP.
    - `clip-ViT-B-32-multilingual-v1` encode le texte. C'est une tour texte
      distillée pour projeter cinquante langues, dont le français, dans l'espace
      512D de la tour visuelle ci-dessus.

Les deux tours sont indispensables et ne sont pas interchangeables : la tour
multilingue refuse les images, la tour visuelle ne comprend que l'anglais. Les
faire coopérer n'a de sens que parce qu'elles partagent le même espace — c'est
la propriété que garantit la distillation, et que vérifie le test d'alignement.

Reste de la chaîne :
    - faiss-cpu (IndexFlatIP, similarité cosinus normalisée)
    - 100% on-premise, pas de GPU requis, pas de service externe.

Standards :
    - Embeddings normalisés (cosine via inner product sur vecteurs unitaires)
    - Index FAISS persistant sur disque (/app/data/clip/)
    - Mapping position → notice_image_id sérialisé en JSON
"""
from __future__ import annotations

import json
import logging
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

logger = logging.getLogger(__name__)

# --- Configuration ----------------------------------------------------------

# Tour visuelle : seule à accepter des images. Encode dans l'espace 512D de CLIP.
IMAGE_MODEL_NAME = "clip-ViT-B-32"
# Tour texte multilingue, distillée pour viser ce même espace 512D.
TEXT_MODEL_NAME = "clip-ViT-B-32-multilingual-v1"
EMBEDDING_DIM = 512
INDEX_DIR = Path("/app/data/clip")
INDEX_PATH = INDEX_DIR / "faiss.index"
ID_MAP_PATH = INDEX_DIR / "id_map.json"

UPLOAD_ROOT = Path("/app/uploads/notice_images")

# --- Module state -----------------------------------------------------------

_image_model = None  # SentenceTransformer, tour visuelle (chargement paresseux)
_text_model = None   # SentenceTransformer, tour texte (chargement paresseux)
_model_lock = threading.Lock()

_index = None
_id_map: list[int] = []  # position FAISS → notice_image_id
_lock = threading.Lock()

_executor = ThreadPoolExecutor(max_workers=1)


def is_available() -> bool:
    """Renvoie True si les modèles *pourraient* être chargés, sans les instancier.

    Les instancier ici coûterait près d'un gigaoctet résident dès le démarrage de
    l'API, même si la recherche visuelle n'est jamais utilisée. Chaque tour se
    charge à son premier usage, et seulement celle dont on a besoin : indexer un
    fonds n'appelle que la tour visuelle, chercher par une phrase que la tour
    texte.
    """
    import importlib.util
    return importlib.util.find_spec("sentence_transformers") is not None


def _get_image_model():
    """Tour visuelle. Seule à savoir encoder une image."""
    global _image_model
    if _image_model is None:
        with _model_lock:
            if _image_model is None:
                from sentence_transformers import SentenceTransformer
                _image_model = SentenceTransformer(IMAGE_MODEL_NAME)
                logger.info(f"[clip] tour visuelle chargée : {IMAGE_MODEL_NAME}")
    return _image_model


def _get_text_model():
    """Tour texte multilingue, alignée sur l'espace de la tour visuelle."""
    global _text_model
    if _text_model is None:
        with _model_lock:
            if _text_model is None:
                from sentence_transformers import SentenceTransformer
                _text_model = SentenceTransformer(TEXT_MODEL_NAME)
                logger.info(f"[clip] tour texte chargée : {TEXT_MODEL_NAME}")
    return _text_model


def _faiss():
    import faiss
    return faiss


# --- Encodage ---------------------------------------------------------------


def _normalize(vec: np.ndarray) -> np.ndarray:
    norm = np.linalg.norm(vec, axis=-1, keepdims=True)
    norm = np.where(norm == 0, 1, norm)
    return (vec / norm).astype("float32")


def encode_image_path(path: Path) -> np.ndarray:
    from PIL import Image
    img = Image.open(path).convert("RGB")
    return encode_image(img)


def encode_image(img) -> np.ndarray:
    """Encode une image PIL dans l'espace 512D partagé."""
    model = _get_image_model()
    vec = model.encode([img], convert_to_numpy=True, show_progress_bar=False)[0]
    return _normalize(np.asarray(vec, dtype="float32"))


def encode_text(query: str) -> np.ndarray:
    """Encode une phrase, en français ou dans une autre langue, dans ce même espace."""
    model = _get_text_model()
    vec = model.encode([query], convert_to_numpy=True, show_progress_bar=False)[0]
    return _normalize(np.asarray(vec, dtype="float32"))


# --- Index FAISS ------------------------------------------------------------


def _ensure_index():
    """Crée un index FAISS vide si nécessaire."""
    global _index
    if _index is None:
        faiss = _faiss()
        _index = faiss.IndexFlatIP(EMBEDDING_DIM)


def load_index():
    """Charge l'index FAISS et le mapping depuis le disque (si présents)."""
    global _index, _id_map
    INDEX_DIR.mkdir(parents=True, exist_ok=True)
    with _lock:
        if INDEX_PATH.exists() and ID_MAP_PATH.exists():
            faiss = _faiss()
            _index = faiss.read_index(str(INDEX_PATH))
            _id_map = json.loads(ID_MAP_PATH.read_text(encoding="utf-8"))
            logger.info(f"[clip] index chargé : {_index.ntotal} vecteurs")
        else:
            _ensure_index()
            _id_map = []


def save_index():
    with _lock:
        if _index is None:
            return
        faiss = _faiss()
        INDEX_DIR.mkdir(parents=True, exist_ok=True)
        faiss.write_index(_index, str(INDEX_PATH))
        ID_MAP_PATH.write_text(json.dumps(_id_map), encoding="utf-8")


# --- Indexation -------------------------------------------------------------


def index_image(notice_image_id: int, image_path: Path):
    """Calcule l'embedding et l'ajoute (ou remplace) dans l'index."""
    vec = encode_image_path(image_path)
    with _lock:
        _ensure_index()
        # Si déjà indexé → reconstruction (IndexFlatIP ne supporte pas l'update inline)
        if notice_image_id in _id_map:
            _rebuild_replacing(notice_image_id, vec)
        else:
            _index.add(vec.reshape(1, -1))
            _id_map.append(notice_image_id)
    save_index()
    logger.debug(f"[clip] indexé image #{notice_image_id}")


def _rebuild_replacing(notice_image_id: int, new_vec: np.ndarray):
    """Reconstruit l'index en remplaçant le vecteur d'une image existante.

    IndexFlatIP n'expose pas de remove ni de update efficace ; on reconstruit.
    Acceptable pour des fonds de quelques dizaines de milliers d'images.
    """
    faiss = _faiss()
    pos = _id_map.index(notice_image_id)
    all_vecs = _index.reconstruct_n(0, _index.ntotal)
    all_vecs[pos] = new_vec
    new_index = faiss.IndexFlatIP(EMBEDDING_DIM)
    new_index.add(all_vecs)
    globals()["_index"] = new_index


def index_image_async(notice_image_id: int, image_path: Path):
    def _task():
        try:
            index_image(notice_image_id, image_path)
        except Exception as e:
            logger.exception(f"[clip] indexation async échouée pour #{notice_image_id}: {e}")
    _executor.submit(_task)


def delete_image(notice_image_id: int):
    with _lock:
        if notice_image_id not in _id_map:
            return
        faiss = _faiss()
        pos = _id_map.index(notice_image_id)
        if _index is None or _index.ntotal == 0:
            return
        all_vecs = _index.reconstruct_n(0, _index.ntotal)
        keep = np.delete(all_vecs, pos, axis=0)
        new_index = faiss.IndexFlatIP(EMBEDDING_DIM)
        if keep.shape[0] > 0:
            new_index.add(keep)
        globals()["_index"] = new_index
        _id_map.pop(pos)
    save_index()


# --- Recherche --------------------------------------------------------------


def _search(vec: np.ndarray, k: int = 20) -> list[tuple[int, float]]:
    with _lock:
        if _index is None or _index.ntotal == 0:
            return []
        scores, idx = _index.search(vec.reshape(1, -1), min(k, _index.ntotal))
    out: list[tuple[int, float]] = []
    for pos, score in zip(idx[0], scores[0]):
        if 0 <= pos < len(_id_map):
            out.append((_id_map[pos], float(score)))
    return out


def search_by_image(image_path: Path, k: int = 20) -> list[tuple[int, float]]:
    return _search(encode_image_path(image_path), k=k)


def search_by_image_object(img, k: int = 20) -> list[tuple[int, float]]:
    return _search(encode_image(img), k=k)


def search_by_text(query: str, k: int = 20) -> list[tuple[int, float]]:
    return _search(encode_text(query), k=k)


# --- Backfill ---------------------------------------------------------------


def reindex_all(conn, *, max_count: int | None = None) -> dict:
    """Réindexe l'intégralité des notice_images. Lourd, à lancer en admin / off-peak.

    L'index est vidé avant d'être reconstruit, comme le fait la réindexation
    sémantique avec sa table. Sans cela, les images retirées du catalogue
    restaient dans l'index : la recherche les remontait, l'affichage les écartait
    faute de trouver la ligne correspondante, et l'utilisateur voyait moins de
    résultats que le nombre annoncé.

    Une réindexation partielle, bornée par `max_count`, ne vide rien : elle
    complète l'index existant, puisqu'elle ne prétend pas le refaire en entier.
    """
    global _index, _id_map

    if max_count is None:
        faiss = _faiss()
        with _lock:
            _index = faiss.IndexFlatIP(EMBEDDING_DIM)
            _id_map = []
        save_index()

    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT id, notice_id, filename, mime_type FROM notice_images "
        "WHERE mime_type IS NULL OR mime_type LIKE 'image/%%' "
        "ORDER BY id"
    )
    rows = cur.fetchall()
    cur.close()

    indexed = 0
    skipped = 0
    errors: list[dict] = []
    limit = max_count if max_count else len(rows)

    for img in rows[:limit]:
        path = UPLOAD_ROOT / str(img["notice_id"]) / img["filename"]
        if not path.exists():
            skipped += 1
            continue
        try:
            index_image(img["id"], path)
            indexed += 1
        except Exception as e:
            errors.append({"id": img["id"], "error": str(e)[:200]})
            logger.warning(f"[clip] reindex erreur image #{img['id']}: {e}")

    return {"indexed": indexed, "skipped": skipped, "errors": errors,
            "total_seen": min(limit, len(rows))}
