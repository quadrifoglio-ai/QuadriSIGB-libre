"""
Indexation Meilisearch des actualités de veille.

Index dédié `veille_actualites` (séparé de l'index `notices` du catalogue
bibliographique). Permet la recherche plein texte tolérante aux fautes,
les facettes en temps réel sur dossier/région/sous-thématique, et un
classement par pertinence ajustable par champ (titre prioritaire sur
résumé/contenu).

Le sync est non bloquant : create/update/delete dans le router admin
déclenchent l'indexation dans un thread détaché. Si Meilisearch est
temporairement indisponible, l'opération CRUD principale n'échoue pas ;
un job de réindexation manuelle peut être déclenché côté admin.
"""
from __future__ import annotations

import json
import logging
import os
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

import meilisearch

logger = logging.getLogger("actualites_search")

MEILI_URL = os.getenv("MEILI_URL", "http://meilisearch:7700")
MEILI_KEY = os.getenv("MEILI_KEY", "changeme_meili")
INDEX_NAME = "veille_actualites"

_client: Optional[meilisearch.Client] = None
_executor = ThreadPoolExecutor(max_workers=2)


def get_client() -> meilisearch.Client:
    global _client
    if _client is None:
        _client = meilisearch.Client(MEILI_URL, MEILI_KEY)
    return _client


def get_index():
    return get_client().index(INDEX_NAME)


def configure_index() -> None:
    """Crée l'index s'il n'existe pas et applique les paramètres de recherche.
    Appelé au boot via lifespan ; idempotent."""
    try:
        client = get_client()
        try:
            client.create_index(INDEX_NAME, {"primaryKey": "id"})
        except Exception:
            # L'index existe probablement déjà — Meilisearch lève sinon.
            pass
        idx = get_index()
        idx.update_settings({
            "searchableAttributes": ["titre", "resume", "contenu", "dossier_nom",
                                      "sous_thematique_nom"],
            "filterableAttributes": ["statut", "dossier_id", "dossier_code",
                                      "region_code", "sous_thematique_id",
                                      "public_freemium", "date_publication_ts"],
            "sortableAttributes": ["date_publication_ts"],
            "rankingRules": [
                "words", "typo", "proximity", "attribute", "exactness",
                "date_publication_ts:desc",
            ],
            "stopWords": ["le", "la", "les", "de", "du", "des", "un", "une",
                          "et", "ou", "à", "au", "aux", "en", "pour", "par",
                          "sur", "dans"],
        })
        logger.info("[actualites_search] index %s configuré", INDEX_NAME)
    except Exception as e:
        logger.warning("[actualites_search] échec configure_index : %s", e)


def build_document(actu: dict) -> dict:
    """Construit le document Meilisearch à partir d'une ligne actualité."""
    sources = actu.get("sources_json")
    if isinstance(sources, str):
        try:
            sources = json.loads(sources)
        except Exception:
            sources = []
    elif sources is None:
        sources = []

    date_pub = actu.get("date_publication")
    ts = None
    if date_pub:
        try:
            ts = int(date_pub.timestamp()) if hasattr(date_pub, "timestamp") else None
        except Exception:
            ts = None

    doc = {
        "id": actu["id"],
        "titre": actu.get("titre", "") or "",
        "resume": actu.get("resume", "") or "",
        "contenu": actu.get("contenu", "") or "",
        "statut": actu.get("statut", "brouillon"),
        "dossier_id": actu.get("dossier_id"),
        "dossier_nom": actu.get("dossier_nom") or "",
        "dossier_code": actu.get("dossier_code") or "",
        "sous_thematique_id": actu.get("sous_thematique_id"),
        "sous_thematique_nom": actu.get("sous_thematique_nom") or "",
        "region_code": actu.get("region_code") or "",
        "image_url": actu.get("image_url") or "",
        "public_freemium": bool(actu.get("public_freemium", True)),
        # Champ utilisé par Meilisearch pour le tri/filtre temporel
        "date_publication_ts": ts,
        # Conservé sous le même nom que l'endpoint SQL pour homogénéité côté client
        "date_publication": date_pub.isoformat() if date_pub and hasattr(date_pub, "isoformat") else (str(date_pub) if date_pub else None),
        "sources_count": len(sources or []),
    }
    return doc


def _safe_add_doc(doc: dict) -> None:
    try:
        get_index().add_documents([doc])
    except Exception as e:
        logger.warning("[actualites_search] add_documents : %s", e)


def index_actualite_async(actu: dict) -> None:
    """Indexation non bloquante."""
    doc = build_document(actu)
    _executor.submit(_safe_add_doc, doc)


def delete_actualite(actu_id: int) -> None:
    try:
        get_index().delete_document(actu_id)
    except Exception as e:
        logger.warning("[actualites_search] delete_document : %s", e)


def fetch_full_actu(conn, actu_id: int) -> Optional[dict]:
    """Récupère l'actu enrichie (jointure dossier + sous-thématique) pour
    indexation."""
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT a.*, d.nom AS dossier_nom, d.code AS dossier_code, "
        "st.nom AS sous_thematique_nom "
        "FROM veille_actualites a "
        "LEFT JOIN veille_dossiers d ON d.id = a.dossier_id "
        "LEFT JOIN veille_sous_thematiques st ON st.id = a.sous_thematique_id "
        "WHERE a.id = %s", (actu_id,)
    )
    row = cur.fetchone()
    cur.close()
    return row


def reindex_all(conn, batch_size: int = 200) -> int:
    """Réindexe toutes les actualités. Retourne le nombre de documents
    poussés. Utile après un changement de config ou en cas de désync."""
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT a.*, d.nom AS dossier_nom, d.code AS dossier_code, "
        "st.nom AS sous_thematique_nom "
        "FROM veille_actualites a "
        "LEFT JOIN veille_dossiers d ON d.id = a.dossier_id "
        "LEFT JOIN veille_sous_thematiques st ON st.id = a.sous_thematique_id"
    )
    total = 0
    batch: list[dict] = []
    idx = get_index()
    for row in cur.fetchall():
        batch.append(build_document(row))
        if len(batch) >= batch_size:
            try:
                idx.add_documents(batch)
                total += len(batch)
            except Exception as e:
                logger.warning("[actualites_search] reindex_all batch : %s", e)
            batch = []
    if batch:
        try:
            idx.add_documents(batch)
            total += len(batch)
        except Exception as e:
            logger.warning("[actualites_search] reindex_all final : %s", e)
    cur.close()
    return total


def search(query: str, filters: list[str], limit: int = 20, offset: int = 0,
           facets: list[str] | None = None) -> dict:
    """Recherche dans l'index. filters = liste de filtres Meilisearch
    (ex: ["statut = publie", "dossier_id = 3"]). Retourne hits + facetDistribution."""
    if facets is None:
        facets = ["dossier_id", "region_code", "sous_thematique_id"]
    idx = get_index()
    params: dict = {
        "limit": limit,
        "offset": offset,
        "facets": facets,
    }
    if filters:
        params["filter"] = filters
    return idx.search(query, params)
