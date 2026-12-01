"""
Enrichissement externe du catalogue public.

Endpoint public unique qui agrège, pour une notice, les contenus externes :
biographie d'auteur (Wikipédia), résumé (Google Books), bande-annonce (oEmbed
des URL vidéo en zone 856). Chaque source est désactivable via les paramètres
globaux. Les résultats sont mis en cache (table enrichissement_cache, TTL) pour
limiter les appels externes.
"""
from fastapi import APIRouter, Depends
from datetime import datetime, timedelta
import json

from db import get_db
from services import enrichment

router = APIRouter(prefix="/api/public", tags=["enrichissement"])

# TTL de cache par source (jours)
_TTL_JOURS = {"bio": 30, "resume": 30, "media": 7}


def _param(cur, cle: str, defaut: str = "0") -> str:
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle=%s", (cle,))
    r = cur.fetchone()
    return r[0] if r and r[0] is not None else defaut


def _cache_get(cur, cle: str, ttl_jours: int):
    cur.execute("SELECT contenu_json, fetched_at FROM enrichissement_cache WHERE cle=%s", (cle,))
    r = cur.fetchone()
    if not r:
        return None  # absent
    contenu, fetched = r
    if fetched and fetched < datetime.now() - timedelta(days=ttl_jours):
        return None  # périmé
    try:
        return ("HIT", json.loads(contenu) if contenu else None)
    except Exception:
        return None


def _cache_set(conn, cur, cle: str, valeur):
    cur.execute(
        "REPLACE INTO enrichissement_cache (cle, contenu_json, fetched_at) VALUES (%s,%s,%s)",
        (cle, json.dumps(valeur, ensure_ascii=False) if valeur is not None else None, datetime.now()),
    )
    conn.commit()


def _resolve(conn, cur, cle: str, ttl_jours: int, fetcher):
    """Cache-aside : renvoie la valeur (cache si frais, sinon fetch + stocke).
    Le None est aussi mis en cache (évite de re-frapper une source qui n'a rien)."""
    cached = _cache_get(cur, cle, ttl_jours)
    if cached is not None:
        return cached[1]
    valeur = fetcher()
    _cache_set(conn, cur, cle, valeur)
    return valeur


def _notice_meta(cur, notice_id: int) -> dict:
    """Extrait auteur principal, ISBN et URL vidéo (856$u) d'une notice."""
    cur.execute(
        """SELECT z.code, sz.code, sz.valeur
           FROM zones z JOIN sous_zones sz ON sz.zone_id = z.id
           WHERE z.notice_id = %s
             AND ( (z.code='200' AND sz.code IN ('f','a'))
                OR (z.code='700' AND sz.code IN ('a','b'))
                OR (z.code='010' AND sz.code='a')
                OR (z.code='856' AND sz.code='u') )
           ORDER BY z.position, sz.position""",
        (notice_id,),
    )
    auteur_700 = {"a": None, "b": None}
    auteur_200f = None
    isbn = None
    urls = []
    for zc, szc, val in cur.fetchall():
        if not val:
            continue
        if zc == "700" and szc in auteur_700 and not auteur_700[szc]:
            auteur_700[szc] = val.strip()
        elif zc == "200" and szc == "f" and not auteur_200f:
            auteur_200f = val.strip()
        elif zc == "010" and szc == "a" and not isbn:
            isbn = val.strip()
        elif zc == "856" and szc == "u":
            urls.append(val.strip())
    # Auteur : 700 (vedette structurée) prioritaire, sinon 200$f
    if auteur_700["a"]:
        auteur = ", ".join(p for p in (auteur_700["a"], auteur_700["b"]) if p)
    else:
        auteur = auteur_200f
    return {"auteur": auteur, "isbn": isbn, "video_urls": urls}


@router.get(
    "/notices/{notice_id}/enrichissement",
    summary="Enrichissement externe d'une notice (catalogue public)",
    description="Agrège biographie d'auteur (Wikipédia), résumé (Google Books) et "
                "bande-annonce (oEmbed) pour l'affichage public. Sources désactivables.",
)
def enrichissement(notice_id: int, conn=Depends(get_db)):
    cur = conn.cursor()
    if _param(cur, "enrichissement_actif", "0") != "1":
        cur.close()
        return {"actif": False, "bio": None, "resume": None, "media": []}

    meta = _notice_meta(cur, notice_id)
    out = {"actif": True, "bio": None, "resume": None, "media": []}

    if _param(cur, "enrich_wikipedia", "1") == "1" and meta["auteur"]:
        out["bio"] = _resolve(conn, cur, f"bio:{meta['auteur']}", _TTL_JOURS["bio"],
                              lambda: enrichment.wikipedia_bio(meta["auteur"]))

    if _param(cur, "enrich_google_books", "1") == "1" and meta["isbn"]:
        out["resume"] = _resolve(conn, cur, f"resume:{meta['isbn']}", _TTL_JOURS["resume"],
                                lambda: enrichment.google_books_resume(meta["isbn"]))

    if _param(cur, "enrich_oembed", "1") == "1":
        for url in meta["video_urls"]:
            m = _resolve(conn, cur, f"media:{url}", _TTL_JOURS["media"],
                        lambda u=url: enrichment.video_media(u))
            if m:
                out["media"].append(m)

    cur.close()
    return out
