"""
Synonymes de recherche.

Gère des groupes de termes équivalents (ex. « BU, bibliothèque universitaire »)
poussés dans Meilisearch : une recherche sur un terme ramène aussi les documents
contenant ses synonymes. Lecture/écriture réservée au module catalogage.
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from db import get_db
from auth import require_module_admin
import search_sync

router = APIRouter(prefix="/api/admin/synonymes", tags=["synonymes"])


class GroupeIn(BaseModel):
    groupe: str   # termes équivalents séparés par des virgules


def _appliquer(conn):
    """Recharge tous les groupes et les pousse vers Meilisearch."""
    cur = conn.cursor()
    cur.execute("SELECT groupe FROM synonymes_recherche")
    groupes = [r[0] for r in cur.fetchall()]
    cur.close()
    search_sync.configure_synonyms(groupes)


@router.get("", summary="Liste des groupes de synonymes")
def lister(conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, groupe, created_at FROM synonymes_recherche ORDER BY groupe")
    rows = cur.fetchall()
    cur.close()
    for r in rows:
        if r.get("created_at"):
            r["created_at"] = r["created_at"].isoformat()
    return rows


@router.post("", status_code=201, summary="Créer un groupe de synonymes")
def creer(body: GroupeIn, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    termes = [t.strip() for t in body.groupe.split(",") if t.strip()]
    if len(termes) < 2:
        raise HTTPException(400, "Indiquez au moins deux termes équivalents (séparés par des virgules).")
    cur = conn.cursor()
    cur.execute("INSERT INTO synonymes_recherche (groupe) VALUES (%s)", (", ".join(termes),))
    conn.commit()
    pid = cur.lastrowid
    cur.close()
    _appliquer(conn)
    return {"id": pid}


@router.put("/{sid}", summary="Modifier un groupe de synonymes")
def modifier(sid: int, body: GroupeIn, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    termes = [t.strip() for t in body.groupe.split(",") if t.strip()]
    if len(termes) < 2:
        raise HTTPException(400, "Indiquez au moins deux termes équivalents.")
    cur = conn.cursor()
    cur.execute("UPDATE synonymes_recherche SET groupe=%s WHERE id=%s", (", ".join(termes), sid))
    conn.commit()
    cur.close()
    _appliquer(conn)
    return {"ok": True}


@router.delete("/{sid}", summary="Supprimer un groupe de synonymes")
def supprimer(sid: int, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor()
    cur.execute("DELETE FROM synonymes_recherche WHERE id=%s", (sid,))
    conn.commit()
    cur.close()
    _appliquer(conn)
    return {"ok": True}


@router.post("/reappliquer", summary="Repousser tous les synonymes vers le moteur")
def reappliquer(conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    _appliquer(conn)
    return {"ok": True}
