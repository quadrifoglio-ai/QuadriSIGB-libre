"""
Recherche semantique pour QuadriSIGB.

sentence-transformers + FAISS, 100% on-premise, pas de GPU requis.
Modele : paraphrase-multilingual-MiniLM-L12-v2 (384 dimensions).
"""

import hashlib
import json
import logging
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

logger = logging.getLogger(__name__)

# --- Configuration -----------------------------------------------------------

MODEL_NAME = "paraphrase-multilingual-MiniLM-L12-v2"
EMBEDDING_DIM = 384
INDEX_DIR = Path("/app/data/semantic")
INDEX_PATH = INDEX_DIR / "faiss.index"
ID_MAP_PATH = INDEX_DIR / "id_map.json"

# --- Module state ------------------------------------------------------------

_model = None
_model_lock = threading.Lock()

_index = None        # faiss.IndexFlatIP
_id_map: list[int] = []   # position -> notice_id
_lock = threading.Lock()

_executor = ThreadPoolExecutor(max_workers=1)

# --- UNIMARC text extraction ------------------------------------------------


def build_text(notice: dict) -> str:
    """Construit le texte a vectoriser a partir d'une notice UNIMARC."""
    try:
        zones = notice.get("zones", [])
        parts: list[str] = []

        zone_map: dict[str, list[dict]] = {}
        for z in zones:
            code = z.get("code", "")
            zone_map.setdefault(code, []).append(z)

        # Titre (200$a + 200$e)
        for z in zone_map.get("200", []):
            for sz in z.get("sous_zones", []):
                if sz.get("code") in ("a", "e"):
                    val = sz.get("valeur", "").strip()
                    if val:
                        parts.append(val)

        # Auteurs (700/710 $a)
        for code in ("700", "710"):
            for z in zone_map.get(code, []):
                for sz in z.get("sous_zones", []):
                    if sz.get("code") == "a":
                        val = sz.get("valeur", "").strip()
                        if val:
                            parts.append(val)

        # Sujets (606/607/610 $a)
        for code in ("606", "607", "610"):
            for z in zone_map.get(code, []):
                for sz in z.get("sous_zones", []):
                    if sz.get("code") == "a":
                        val = sz.get("valeur", "").strip()
                        if val:
                            parts.append(val)

        # Collection (225$a)
        for z in zone_map.get("225", []):
            for sz in z.get("sous_zones", []):
                if sz.get("code") == "a":
                    val = sz.get("valeur", "").strip()
                    if val:
                        parts.append(val)

        # Resume (330$a)
        for z in zone_map.get("330", []):
            for sz in z.get("sous_zones", []):
                if sz.get("code") == "a":
                    val = sz.get("valeur", "").strip()
                    if val:
                        parts.append(val)

        return " ".join(parts)
    except Exception:
        logger.exception("Erreur build_text")
        return ""


# --- Model -------------------------------------------------------------------


def _get_model():
    """Charge le modele sentence-transformers (lazy, une seule fois)."""
    global _model
    if _model is not None:
        return _model
    with _model_lock:
        if _model is not None:
            return _model
        from sentence_transformers import SentenceTransformer
        logger.info("Chargement du modele %s ...", MODEL_NAME)
        _model = SentenceTransformer(MODEL_NAME)
        logger.info("Modele charge.")
        return _model


def _encode(text: str) -> np.ndarray:
    """Encode un texte et normalise le vecteur (norme L2 = 1)."""
    model = _get_model()
    vec = model.encode(text, convert_to_numpy=True).astype(np.float32)
    norm = np.linalg.norm(vec)
    if norm > 0:
        vec = vec / norm
    return vec.reshape(1, -1)


# --- Index persistence -------------------------------------------------------


def load_index():
    """Charge l'index FAISS et la table id_map depuis le disque."""
    global _index, _id_map
    try:
        import faiss

        INDEX_DIR.mkdir(parents=True, exist_ok=True)

        with _lock:
            if INDEX_PATH.exists() and ID_MAP_PATH.exists():
                _index = faiss.read_index(str(INDEX_PATH))
                with open(ID_MAP_PATH, "r") as f:
                    _id_map = json.load(f)
                logger.info(
                    "Index FAISS charge : %d vecteurs.", _index.ntotal
                )
            else:
                _index = faiss.IndexFlatIP(EMBEDDING_DIM)
                _id_map = []
                logger.info("Index FAISS vide initialise.")
    except Exception:
        logger.exception("Erreur load_index")


def save_index():
    """Sauvegarde l'index FAISS et la table id_map sur le disque."""
    try:
        import faiss

        INDEX_DIR.mkdir(parents=True, exist_ok=True)

        with _lock:
            if _index is not None:
                faiss.write_index(_index, str(INDEX_PATH))
                with open(ID_MAP_PATH, "w") as f:
                    json.dump(_id_map, f)
                logger.info("Index FAISS sauvegarde : %d vecteurs.", _index.ntotal)
    except Exception:
        logger.exception("Erreur save_index")


# --- Rebuild index from DB ---------------------------------------------------


def _rebuild_index_from_db(conn):
    """Reconstruit l'index FAISS a partir de toutes les lignes notice_embeddings."""
    global _index, _id_map
    try:
        import faiss

        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            "SELECT notice_id, embedding FROM notice_embeddings ORDER BY notice_id"
        )
        rows = cursor.fetchall()
        cursor.close()

        new_index = faiss.IndexFlatIP(EMBEDDING_DIM)
        new_id_map: list[int] = []

        if rows:
            vectors = []
            for row in rows:
                vec = np.frombuffer(row["embedding"], dtype=np.float32).reshape(1, -1)
                vectors.append(vec)
                new_id_map.append(row["notice_id"])
            matrix = np.vstack(vectors).astype(np.float32)
            new_index.add(matrix)

        with _lock:
            _index = new_index
            _id_map = new_id_map

        logger.info("Index FAISS reconstruit : %d vecteurs.", new_index.ntotal)
    except Exception:
        logger.exception("Erreur _rebuild_index_from_db")


# --- Index / delete / search -------------------------------------------------


def index_notice(notice: dict, conn):
    """Indexe une notice : calcul embedding, stockage DB, reconstruction index."""
    try:
        notice_id = notice.get("id")
        if notice_id is None:
            return

        text = build_text(notice)
        if not text.strip():
            return

        text_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()

        # Verifier si le hash a change
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            "SELECT text_hash FROM notice_embeddings WHERE notice_id = %s",
            (notice_id,),
        )
        row = cursor.fetchone()
        cursor.close()

        if row and row["text_hash"] == text_hash:
            return  # Inchange, rien a faire

        # Encoder
        vec = _encode(text)
        embedding_blob = vec.tobytes()

        # Stocker en DB
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO notice_embeddings (notice_id, embedding, text_hash)
            VALUES (%s, %s, %s)
            ON DUPLICATE KEY UPDATE embedding = VALUES(embedding),
                                    text_hash = VALUES(text_hash)
            """,
            (notice_id, embedding_blob, text_hash),
        )
        conn.commit()
        cursor.close()

        # Reconstruire l'index
        _rebuild_index_from_db(conn)
        save_index()

    except Exception:
        logger.exception("Erreur index_notice (notice_id=%s)", notice.get("id"))


def index_notice_async(notice: dict, conn_factory):
    """Soumet l'indexation d'une notice au pool (fire-and-forget)."""
    try:
        def _task():
            try:
                conn = conn_factory()
                try:
                    index_notice(notice, conn)
                finally:
                    conn.close()
            except Exception:
                logger.exception("Erreur index_notice_async task")

        _executor.submit(_task)
    except Exception:
        logger.exception("Erreur soumission index_notice_async")


def delete_notice(notice_id: int, conn):
    """Supprime une notice de l'index semantique."""
    try:
        cursor = conn.cursor()
        cursor.execute(
            "DELETE FROM notice_embeddings WHERE notice_id = %s", (notice_id,)
        )
        conn.commit()
        cursor.close()

        _rebuild_index_from_db(conn)
        save_index()

    except Exception:
        logger.exception("Erreur delete_notice (notice_id=%s)", notice_id)


def search(query: str, top_k: int = 10) -> list[dict]:
    """Recherche semantique : retourne [{"notice_id": int, "score": float}]."""
    try:
        if _index is None or _index.ntotal == 0:
            return []

        vec = _encode(query)

        with _lock:
            if _index.ntotal == 0:
                return []
            k = min(top_k, _index.ntotal)
            scores, indices = _index.search(vec, k)

        results = []
        for score, idx in zip(scores[0], indices[0]):
            if idx < 0 or idx >= len(_id_map):
                continue
            results.append({
                "notice_id": _id_map[idx],
                "score": float(score),
            })
        return results

    except Exception:
        logger.exception("Erreur search")
        return []


# --- Full reindex ------------------------------------------------------------


def reindex_all(conn) -> int:
    """Reindexation complete de toutes les notices. Retourne le nombre traite."""
    try:
        import faiss

        cursor = conn.cursor(dictionary=True)

        # Lire toutes les notices avec leurs zones
        cursor.execute(
            """
            SELECT n.id, n.id AS notice_id,
                   z.code AS zone_code, z.id AS zone_id
            FROM notices n
            LEFT JOIN zones z ON z.notice_id = n.id
            ORDER BY n.id, z.id
            """
        )
        zone_rows = cursor.fetchall()
        cursor.close()

        # Regrouper les zones par notice et charger les sous-zones
        notice_ids = []
        seen = set()
        for row in zone_rows:
            nid = row["notice_id"]
            if nid not in seen:
                seen.add(nid)
                notice_ids.append(nid)

        if not notice_ids:
            logger.info("Aucune notice a indexer.")
            return 0

        # Construire les notices avec zones + sous_zones
        notices: dict[int, dict] = {nid: {"id": nid, "zones": []} for nid in notice_ids}

        # Charger toutes les zones
        cursor = conn.cursor(dictionary=True)
        cursor.execute(
            "SELECT id, notice_id, code FROM zones WHERE notice_id IN ({})".format(
                ",".join(["%s"] * len(notice_ids))
            ),
            notice_ids,
        )
        all_zones = cursor.fetchall()
        cursor.close()

        zone_ids = [z["id"] for z in all_zones]

        # Charger toutes les sous-zones
        sz_map: dict[int, list[dict]] = {}
        if zone_ids:
            cursor = conn.cursor(dictionary=True)
            batch_size = 1000
            for i in range(0, len(zone_ids), batch_size):
                batch = zone_ids[i : i + batch_size]
                cursor.execute(
                    "SELECT zone_id, code, valeur FROM sous_zones WHERE zone_id IN ({})".format(
                        ",".join(["%s"] * len(batch))
                    ),
                    batch,
                )
                for sz in cursor.fetchall():
                    sz_map.setdefault(sz["zone_id"], []).append(sz)
            cursor.close()

        for z in all_zones:
            nid = z["notice_id"]
            if nid in notices:
                notices[nid]["zones"].append({
                    "code": z["code"],
                    "sous_zones": sz_map.get(z["id"], []),
                })

        # Encoder par batch
        model = _get_model()
        count = 0
        batch_notices: list[tuple[int, str]] = []

        for nid in notice_ids:
            text = build_text(notices[nid])
            if text.strip():
                batch_notices.append((nid, text))

        logger.info("Reindexation : %d notices a encoder.", len(batch_notices))

        # Supprimer les anciens embeddings
        cursor = conn.cursor()
        cursor.execute("DELETE FROM notice_embeddings")
        conn.commit()
        cursor.close()

        batch_size = 64
        for i in range(0, len(batch_notices), batch_size):
            batch = batch_notices[i : i + batch_size]
            texts = [t for _, t in batch]
            ids = [nid for nid, _ in batch]

            vecs = model.encode(texts, convert_to_numpy=True, batch_size=64).astype(
                np.float32
            )
            # Normaliser
            norms = np.linalg.norm(vecs, axis=1, keepdims=True)
            norms[norms == 0] = 1
            vecs = vecs / norms

            cursor = conn.cursor()
            for j, nid in enumerate(ids):
                vec_bytes = vecs[j].tobytes()
                text_hash = hashlib.sha256(texts[j].encode("utf-8")).hexdigest()
                cursor.execute(
                    """
                    INSERT INTO notice_embeddings (notice_id, embedding, text_hash)
                    VALUES (%s, %s, %s)
                    ON DUPLICATE KEY UPDATE embedding = VALUES(embedding),
                                            text_hash = VALUES(text_hash)
                    """,
                    (nid, vec_bytes, text_hash),
                )
            conn.commit()
            cursor.close()
            count += len(batch)
            logger.info("Reindexation : %d/%d", count, len(batch_notices))

        # Reconstruire l'index FAISS
        _rebuild_index_from_db(conn)
        save_index()

        logger.info("Reindexation terminee : %d notices.", count)
        return count

    except Exception:
        logger.exception("Erreur reindex_all")
        return 0


# --- Availability check ------------------------------------------------------


def is_available() -> bool:
    """Retourne True si sentence_transformers est disponible, sans l'importer.

    L'import seul tire torch (~300 Mo résidents). On teste la présence du paquet ;
    l'import réel a lieu au premier usage (_get_model).
    """
    import importlib.util
    return importlib.util.find_spec("sentence_transformers") is not None
