"""
Flux RSS externes (entrants) affichés en encarts d'actualités sur le portail.

- admin : déclaration des sources (URL de flux RSS/Atom)
- public : agrégation des derniers items des sources actives
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional
from db import get_db
from auth import require_module_admin

admin_router = APIRouter(prefix="/api/admin/rss-externes", tags=["rss-externes"])
public_router = APIRouter(prefix="/api/public", tags=["public"])
_admin = require_module_admin("site_public")


class SourceIn(BaseModel):
    nom: str
    url: str
    actif: bool = True
    position: int = 0


def _rows(cur):
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


@admin_router.get("", summary="Lister les flux RSS externes")
def list_sources(conn=Depends(get_db), _=Depends(_admin)):
    cur = conn.cursor()
    cur.execute("SELECT * FROM rss_externe_sources ORDER BY position, nom")
    r = _rows(cur); cur.close()
    return r


@admin_router.post("", summary="Ajouter un flux RSS externe")
def create_source(body: SourceIn, conn=Depends(get_db), _=Depends(_admin)):
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO rss_externe_sources (nom, url, actif, position) VALUES (%s,%s,%s,%s)",
        (body.nom, body.url, int(body.actif), body.position),
    )
    conn.commit()
    sid = cur.lastrowid; cur.close()
    return {"id": sid}


@admin_router.put("/{sid}", summary="Modifier un flux RSS externe")
def update_source(sid: int, body: SourceIn, conn=Depends(get_db), _=Depends(_admin)):
    cur = conn.cursor()
    cur.execute(
        "UPDATE rss_externe_sources SET nom=%s, url=%s, actif=%s, position=%s WHERE id=%s",
        (body.nom, body.url, int(body.actif), body.position, sid),
    )
    conn.commit(); cur.close()
    return {"ok": True}


@admin_router.delete("/{sid}", summary="Supprimer un flux RSS externe")
def delete_source(sid: int, conn=Depends(get_db), _=Depends(_admin)):
    cur = conn.cursor()
    cur.execute("DELETE FROM rss_externe_sources WHERE id=%s", (sid,))
    conn.commit(); cur.close()
    return {"ok": True}


@public_router.get("/actualites-externes", summary="Actualités des flux RSS externes",
                   description="Agrège les derniers items des flux RSS externes actifs, pour affichage en encart sur le portail.")
def actualites_externes(limit: int = 5, source_id: Optional[int] = None, conn=Depends(get_db)):
    from services.rss_reader import fetch_feed
    cur = conn.cursor()
    if source_id:
        cur.execute("SELECT id, nom, url FROM rss_externe_sources WHERE actif=1 AND id=%s", (source_id,))
    else:
        cur.execute("SELECT id, nom, url FROM rss_externe_sources WHERE actif=1 ORDER BY position, nom")
    sources = [{"id": r[0], "nom": r[1], "url": r[2]} for r in cur.fetchall()]
    cur.close()
    out = []
    for s in sources:
        for it in fetch_feed(s["url"], limit=limit):
            out.append({**it, "source": s["nom"]})
    return out[: limit * max(1, len(sources))]
