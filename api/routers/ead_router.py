"""
Export EAD3 — endpoints REST.

Permet de livrer les notices d'un fonds patrimonial à un outil
archivistique tiers (Mnesys, ATOM, Goobi-Viewer, FranceArchives, PIAAF…)
au format EAD3 (Encoded Archival Description v3, SAA 2015).

Utile pour :
    - réversibilité contractuelle (export normalisé d'un fonds)
    - interopérabilité (cohabitation SIGB / SI archives)
    - alimentation d'un catalogue collectif (FranceArchives, portails régionaux)
"""
from __future__ import annotations

import logging
from typing import Iterable

from fastapi import APIRouter, Body, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel

from auth import get_current_user, require_module_admin

_require_cat = require_module_admin("catalogage")
from db import get_db
from routers.notices import fetch_notice
from services import ead_export, ead_import

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/ead", tags=["ead"])


def _param(cur, cle: str, defaut: str = "0") -> str:
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle=%s", (cle,))
    r = cur.fetchone()
    return r[0] if r and r[0] is not None else defaut


# ── Sélecteurs de notices ────────────────────────────────────────────────────


def _select_notice_ids(
    conn,
    *,
    type_doc: str | None,
    site_id: int | None,
    panier_id: int | None,
    statut: str = "valide",
) -> list[int]:
    if panier_id:
        cur = conn.cursor()
        cur.execute(
            "SELECT notice_id FROM panier_items WHERE panier_id=%s AND notice_id IS NOT NULL",
            (panier_id,),
        )
        ids = [r[0] for r in cur.fetchall()]
        cur.close()
        return ids

    where = ["statut = %s"]
    params: list = [statut]
    if type_doc:
        where.append("type_doc = %s")
        params.append(type_doc)

    cur = conn.cursor()
    if site_id:
        cur.execute(
            f"""
            SELECT DISTINCT n.id FROM notices n
              JOIN exemplaires e ON e.notice_id = n.id
             WHERE {' AND '.join(where)} AND e.site_id = %s
            """,
            (*params, site_id),
        )
    else:
        cur.execute(
            f"SELECT id FROM notices WHERE {' AND '.join(where)} ORDER BY id",
            params,
        )
    ids = [r[0] for r in cur.fetchall()]
    cur.close()
    return ids


def _iter_notices(conn, ids: Iterable[int]):
    for nid in ids:
        try:
            yield fetch_notice(conn, nid)
        except HTTPException:
            continue


# ── Endpoints ────────────────────────────────────────────────────────────────


@router.get("/export", summary="Export EAD3 d'un fonds")
def export_ead(
    type_doc: str | None = Query(None, description="Filtre type_doc (ex. manuscrit, carte)"),
    site_id: int | None = Query(None, description="Filtre par site"),
    panier_id: int | None = Query(None, description="Si défini, exporte les notices du panier"),
    title: str = Query("Inventaire QuadriSIGB"),
    repository: str = Query("QuadriSIGB"),
    agency_code: str = Query("FR-QSIGB"),
    agency_name: str = Query("QuadriSIGB"),
    fonds_id: str = Query("QSIGB-FONDS"),
    fonds_level: str = Query("fonds", description="EAD3 level : fonds, collection, recordgrp, series, subfonds, subgrp, subseries"),
    conn=Depends(get_db),
    _user=Depends(_require_cat),
):
    """Exporte un ensemble de notices au format EAD3 (XML).

    Sélection (combinable) :
        - `panier_id`   → notices d'un panier (prioritaire)
        - `type_doc`    → filtre par type de document
        - `site_id`     → filtre via exemplaires sur le site

    Sans filtre, exporte toutes les notices validées (lourd, à manier avec prudence).
    """
    ids = _select_notice_ids(
        conn, type_doc=type_doc, site_id=site_id, panier_id=panier_id,
    )
    if not ids:
        raise HTTPException(404, "Aucune notice à exporter")

    xml = ead_export.build_ead(
        _iter_notices(conn, ids),
        title=title, repository=repository,
        agency_code=agency_code, agency_name=agency_name,
        fonds_id=fonds_id, fonds_level=fonds_level,
    )
    filename = f"{fonds_id}.ead.xml".lower()
    return Response(
        content=xml, media_type="application/xml",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/export/notices", summary="Export EAD3 d'une sélection de notices")
def export_ead_notices(
    payload: dict = Body(..., example={
        "notice_ids": [1, 2, 3],
        "title": "Fonds patrimonial — sélection",
        "repository": "Bibliothèque XYZ",
        "agency_code": "FR-XXXX",
        "agency_name": "Bibliothèque XYZ",
        "fonds_id": "XXXX-FONDS-2026-01",
        "fonds_level": "fonds",
    }),
    conn=Depends(get_db),
    _user=Depends(_require_cat),
):
    ids = payload.get("notice_ids") or []
    if not isinstance(ids, list) or not all(isinstance(i, int) for i in ids):
        raise HTTPException(400, "notice_ids doit être une liste d'entiers")
    if not ids:
        raise HTTPException(400, "Liste de notices vide")

    xml = ead_export.build_ead(
        _iter_notices(conn, ids),
        title=payload.get("title", "Inventaire QuadriSIGB"),
        repository=payload.get("repository", "QuadriSIGB"),
        agency_code=payload.get("agency_code", "FR-QSIGB"),
        agency_name=payload.get("agency_name", "QuadriSIGB"),
        fonds_id=payload.get("fonds_id", "QSIGB-FONDS"),
        fonds_level=payload.get("fonds_level", "fonds"),
    )
    filename = f"{payload.get('fonds_id', 'qsigb-fonds')}.ead.xml".lower()
    return Response(
        content=xml, media_type="application/xml",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ── Import EAD ───────────────────────────────────────────────────────────────


def _enregistrer_ead(conn, parsed: dict, source: str) -> dict:
    """Insère un instrument de recherche EAD et ses composants (hiérarchie
    reconstruite via parent_idx → id en base)."""
    f = parsed["fonds"]
    comps = parsed["composants"]
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO ead_fonds (eadid, titre, repository, source, nb_composants) "
        "VALUES (%s,%s,%s,%s,%s)",
        (f["eadid"], f["titre"], f["repository"], source[:300], len(comps)),
    )
    fonds_id = cur.lastrowid
    idx_to_id: dict = {}
    for c in comps:
        parent_db = idx_to_id.get(c["parent_idx"]) if c["parent_idx"] is not None else None
        cur.execute(
            "INSERT INTO ead_composants (fonds_id, parent_id, niveau, unitid, unittitle, "
            "unitdate, physdesc, scopecontent, dao_href, position) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (fonds_id, parent_db, c["niveau"], c["unitid"], c["unittitle"],
             c["unitdate"], c["physdesc"], c["scopecontent"], c["dao_href"], c["idx"]),
        )
        idx_to_id[c["idx"]] = cur.lastrowid
    conn.commit()
    cur.close()
    return {"fonds_id": fonds_id, "titre": f["titre"], "nb_composants": len(comps)}


@router.post("/import", summary="Importer un instrument de recherche EAD (Tapir, etc.)")
async def import_ead(
    fichier: UploadFile | None = File(None),
    url: str | None = Query(None, description="URL d'un fichier EAD à importer"),
    conn=Depends(get_db),
    _user=Depends(_require_cat),
):
    """Importe un fichier EAD (EAD3 ou EAD 2002 / Tapir) : indexe le fonds et ses
    composants pour la recherche et l'affichage dans le portail patrimonial."""
    if fichier is not None:
        raw = await fichier.read()
        source = fichier.filename or "import.xml"
    elif url:
        from services import sortie_http
        try:
            r = sortie_http.demander("GET", url, schemas=("http", "https"), delai=30, plafond=50 * 1024 * 1024)
            if r.statut != 200:
                raise ValueError(f"le serveur répond {r.statut}")
            raw = r.contenu
            source = url
        except Exception as e:
            raise HTTPException(400, f"Téléchargement EAD impossible : {e}")
    else:
        raise HTTPException(400, "Fournir un fichier ou une URL")
    try:
        parsed = ead_import.parse_ead(raw)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if not parsed["composants"]:
        raise HTTPException(400, "Aucun composant EAD trouvé (archdesc absent ?)")
    return _enregistrer_ead(conn, parsed, source)


@router.get("/status", summary="État du module patrimonial EAD")
def ead_status(conn=Depends(get_db), _user=Depends(_require_cat)):
    cur = conn.cursor()
    actif = _param(cur, "ead_public_actif") == "1"
    cur.execute("SELECT COUNT(*) FROM ead_fonds")
    nb = cur.fetchone()[0]
    cur.close()
    return {"public_actif": actif, "nb_fonds": nb}


@router.post("/config", summary="Activer/désactiver le module patrimonial public")
def ead_config(actif: bool, conn=Depends(get_db), _user=Depends(_require_cat)):
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO parametres_globaux (cle, valeur) VALUES ('ead_public_actif', %s) "
        "ON DUPLICATE KEY UPDATE valeur=VALUES(valeur)",
        ("1" if actif else "0",),
    )
    conn.commit()
    cur.close()
    return {"public_actif": actif}


@router.get("/fonds", summary="Liste des instruments de recherche EAD importés")
def list_fonds(conn=Depends(get_db), _user=Depends(_require_cat)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, eadid, titre, repository, source, nb_composants, created_at "
                "FROM ead_fonds ORDER BY created_at DESC")
    rows = cur.fetchall()
    cur.close()
    return rows


@router.delete("/fonds/{fid}", summary="Supprimer un instrument de recherche EAD")
def delete_fonds(fid: int, conn=Depends(get_db), _user=Depends(_require_cat)):
    cur = conn.cursor()
    cur.execute("DELETE FROM ead_fonds WHERE id=%s", (fid,))
    conn.commit()
    cur.close()
    return {"ok": True}


def _fonds_arbre(conn, fid: int) -> dict:
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM ead_fonds WHERE id=%s", (fid,))
    fonds = cur.fetchone()
    if not fonds:
        cur.close()
        raise HTTPException(404, "Instrument de recherche introuvable")
    cur.execute(
        "SELECT id, parent_id, niveau, unitid, unittitle, unitdate, physdesc, "
        "scopecontent, dao_href FROM ead_composants WHERE fonds_id=%s ORDER BY position",
        (fid,),
    )
    comps = cur.fetchall()
    cur.close()
    return {"fonds": fonds, "composants": comps}


@router.get("/public/recherche", summary="Recherche dans les fonds EAD (portail)")
def recherche_publique(q: str = Query(..., min_length=2), limit: int = 50, conn=Depends(get_db)):
    """Recherche plein texte dans les composants EAD importés. Gardée par le
    paramètre `ead_public_actif` (module patrimonial du portail)."""
    gate = conn.cursor()
    actif = _param(gate, "ead_public_actif") == "1"
    gate.close()
    if not actif:
        raise HTTPException(404, "Module patrimonial désactivé")
    cur = conn.cursor(dictionary=True)
    like = f"%{q}%"
    cur.execute(
        "SELECT c.id, c.fonds_id, c.niveau, c.unitid, c.unittitle, c.unitdate, "
        "c.dao_href, f.titre AS fonds_titre "
        "FROM ead_composants c JOIN ead_fonds f ON f.id = c.fonds_id "
        "WHERE MATCH(c.unittitle, c.unitid, c.scopecontent) AGAINST (%s IN BOOLEAN MODE) "
        "   OR c.unittitle LIKE %s OR c.unitid LIKE %s "
        "LIMIT %s",
        (q, like, like, int(limit)),
    )
    rows = cur.fetchall()
    cur.close()
    return {"total": len(rows), "items": rows}


@router.get("/public/fonds/{fid}", summary="Affichage d'un instrument de recherche EAD (portail)")
def fonds_public(fid: int, conn=Depends(get_db)):
    cur = conn.cursor()
    if _param(cur, "ead_public_actif") != "1":
        cur.close()
        raise HTTPException(404, "Module patrimonial désactivé")
    cur.close()
    return _fonds_arbre(conn, fid)
