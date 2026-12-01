"""
Gestion des sources OAI-PMH moissonnées (entrepôts distants).

Permet de déclarer des entrepôts OAI, de déclencher un moissonnage et d'en
suivre le résultat. Le moissonnage effectif est réalisé par services.oai_harvest.
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional
from db import get_db
from auth import require_module_admin

router = APIRouter(prefix="/api/oai-sources", tags=["oai-sources"])
_admin = require_module_admin("catalogage")

class SourceIn(BaseModel):
    nom: str
    base_url: str
    metadata_prefix: str = "oai_dc"
    set_spec: Optional[str] = None
    from_date: Optional[str] = None      # moissonnage incrémental (YYYY-MM-DD)
    frequence_jours: int = 0             # 0 = manuel uniquement
    actif: bool = True

def _rows(cur):
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]

def _get(conn, sid: int):
    cur = conn.cursor()
    cur.execute("SELECT * FROM oai_sources WHERE id=%s", (sid,))
    r = _rows(cur); cur.close()
    if not r:
        raise HTTPException(404, "Source OAI introuvable")
    return r[0]

@router.get("", summary="Lister les sources OAI moissonnées")
def list_sources(conn=Depends(get_db), _=Depends(_admin)):
    cur = conn.cursor()
    cur.execute("SELECT * FROM oai_sources ORDER BY nom")
    r = _rows(cur); cur.close()
    return r

@router.post("", summary="Déclarer une source OAI")
def create_source(body: SourceIn, conn=Depends(get_db), _=Depends(_admin)):
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO oai_sources (nom, base_url, metadata_prefix, set_spec, from_date, frequence_jours, actif)
           VALUES (%s,%s,%s,%s,%s,%s,%s)""",
        (body.nom, body.base_url, body.metadata_prefix, body.set_spec,
         body.from_date or None, body.frequence_jours, int(body.actif)),
    )
    conn.commit()
    sid = cur.lastrowid; cur.close()
    return _get(conn, sid)

@router.put("/{sid}", summary="Modifier une source OAI")
def update_source(sid: int, body: SourceIn, conn=Depends(get_db), _=Depends(_admin)):
    _get(conn, sid)
    cur = conn.cursor()
    cur.execute(
        """UPDATE oai_sources SET nom=%s, base_url=%s, metadata_prefix=%s, set_spec=%s,
           from_date=%s, frequence_jours=%s, actif=%s WHERE id=%s""",
        (body.nom, body.base_url, body.metadata_prefix, body.set_spec,
         body.from_date or None, body.frequence_jours, int(body.actif), sid),
    )
    conn.commit(); cur.close()
    return _get(conn, sid)

@router.delete("/{sid}", summary="Supprimer une source OAI")
def delete_source(sid: int, conn=Depends(get_db), _=Depends(_admin)):
    _get(conn, sid)
    cur = conn.cursor()
    cur.execute("DELETE FROM oai_sources WHERE id=%s", (sid,))
    conn.commit(); cur.close()
    return {"ok": True}

@router.post("/{sid}/moissonner", summary="Déclencher le moissonnage d'une source",
             description="Lance immédiatement le moissonnage OAI de la source : récupération des notices (pagination resumptionToken), insertion avec dédoublonnage ISBN, indexation. Met à jour la date et le compteur.")
def harvest_now(sid: int, conn=Depends(get_db), _=Depends(_admin)):
    source = _get(conn, sid)
    from services.oai_harvest import harvest_source
    try:
        res = harvest_source(conn, source)
    except Exception as e:
        raise HTTPException(502, f"Échec du moissonnage : {e}")
    cur = conn.cursor()
    cur.execute(
        "UPDATE oai_sources SET dernier_moisson=NOW(), notices_importees=notices_importees+%s WHERE id=%s",
        (res["imported"], sid),
    )
    conn.commit(); cur.close()
    return {**res, "source": _get(conn, sid)}
