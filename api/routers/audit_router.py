"""
Consultation et export du journal d'audit de sécurité.

Réservé aux administrateurs généraux. Fournit :
- GET /api/audit-securite         : liste filtrée et paginée ;
- GET /api/audit-securite/export  : export CSV ou JSON Lines (SIEM).

Le format JSON Lines (une ligne JSON auto-porteuse par événement) est
directement ingérable par un collecteur type syslog/SIEM.
"""
import io
import csv
import json
from typing import Optional

from fastapi import APIRouter, Depends, Request, Query
from fastapi.responses import StreamingResponse
from db import get_db
from auth import require_admin_general
from services import audit_service

router = APIRouter(prefix="/api/audit-securite", tags=["audit-securite"])


def _construire_where(date_debut, date_fin, acteur, action):
    """Construit la clause WHERE paramétrée commune à la liste et à l'export."""
    clauses, params = [], []
    if date_debut:
        clauses.append("horodatage >= %s")
        params.append(f"{date_debut} 00:00:00")
    if date_fin:
        clauses.append("horodatage <= %s")
        params.append(f"{date_fin} 23:59:59")
    if acteur:
        clauses.append("acteur_login LIKE %s")
        params.append(f"%{acteur}%")
    if action:
        clauses.append("action = %s")
        params.append(action)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    return where, params


@router.get("")
def liste_audit(
    conn=Depends(get_db),
    _=Depends(require_admin_general),
    date_debut: Optional[str] = Query(None, description="Date de début (AAAA-MM-JJ)"),
    date_fin: Optional[str] = Query(None, description="Date de fin (AAAA-MM-JJ)"),
    acteur: Optional[str] = Query(None, description="Filtre sur le login de l'acteur"),
    action: Optional[str] = Query(None, description="Code d'action exact"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
):
    """Liste paginée des événements d'audit, filtrable par période, acteur et action."""
    where, params = _construire_where(date_debut, date_fin, acteur, action)
    cur = conn.cursor()
    cur.execute(f"SELECT COUNT(*) FROM audit_securite{where}", params)
    total = cur.fetchone()[0]
    offset = (page - 1) * page_size
    cur.execute(
        "SELECT id, horodatage, acteur_id, acteur_login, action, cible, adresse_ip, details "
        f"FROM audit_securite{where} ORDER BY horodatage DESC, id DESC LIMIT %s OFFSET %s",
        params + [page_size, offset],
    )
    rows = cur.fetchall()
    cur.close()
    evenements = [
        {
            "id": r[0],
            "horodatage": str(r[1]),
            "acteur_id": r[2],
            "acteur_login": r[3],
            "action": r[4],
            "cible": r[5],
            "adresse_ip": r[6],
            "details": (json.loads(r[7]) if _is_json(r[7]) else r[7]),
        }
        for r in rows
    ]
    return {"total": total, "page": page, "page_size": page_size, "evenements": evenements}


def _is_json(txt) -> bool:
    if not txt:
        return False
    try:
        json.loads(txt)
        return True
    except (ValueError, TypeError):
        return False


@router.get("/actions")
def actions_disponibles(_=Depends(require_admin_general)):
    """Liste des codes d'action normalisés (pour alimenter un filtre d'IHM)."""
    return sorted(audit_service.ACTIONS)


@router.get("/export")
def export_audit(
    request: Request,
    conn=Depends(get_db),
    current=Depends(require_admin_general),
    format: str = Query("csv", pattern="^(csv|jsonl)$",
                        description="Format d'export : csv ou jsonl (JSON Lines / SIEM)"),
    date_debut: Optional[str] = Query(None),
    date_fin: Optional[str] = Query(None),
    acteur: Optional[str] = Query(None),
    action: Optional[str] = Query(None),
):
    """Exporte le journal filtré au format CSV ou JSON Lines.

    Le format `jsonl` produit une ligne JSON auto-porteuse par événement,
    exploitable par un collecteur SIEM. L'export lui-même est journalisé.
    """
    where, params = _construire_where(date_debut, date_fin, acteur, action)
    cur = conn.cursor()
    cur.execute(
        "SELECT id, horodatage, acteur_id, acteur_login, action, cible, adresse_ip, details "
        f"FROM audit_securite{where} ORDER BY horodatage DESC, id DESC",
        params,
    )
    rows = cur.fetchall()
    cur.close()

    # Traçabilité de l'export (exigence de reddition de comptes).
    audit_service.journaliser(
        current.get("login"), "export.donnees", cible="audit_securite",
        acteur_id=_acteur_id(current), ip=audit_service.client_ip(request),
        details={"format": format, "nb_lignes": len(rows),
                 "filtres": {"date_debut": date_debut, "date_fin": date_fin,
                             "acteur": acteur, "action": action}},
    )

    colonnes = ["id", "horodatage", "acteur_id", "acteur_login",
                "action", "cible", "adresse_ip", "details"]

    if format == "jsonl":
        def gen_jsonl():
            for r in rows:
                obj = {
                    "id": r[0],
                    "horodatage": str(r[1]),
                    "acteur_id": r[2],
                    "acteur_login": r[3],
                    "action": r[4],
                    "cible": r[5],
                    "adresse_ip": r[6],
                    "details": (json.loads(r[7]) if _is_json(r[7]) else r[7]),
                }
                yield json.dumps(obj, ensure_ascii=False) + "\n"
        return StreamingResponse(
            gen_jsonl(), media_type="application/x-ndjson",
            headers={"Content-Disposition": "attachment; filename=audit_securite.jsonl"},
        )

    # CSV (BOM UTF-8 pour Excel)
    buf = io.StringIO()
    buf.write("﻿")
    writer = csv.writer(buf, delimiter=";")
    writer.writerow(colonnes)
    for r in rows:
        writer.writerow([r[0], str(r[1]), r[2], r[3], r[4], r[5], r[6], r[7]])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]), media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=audit_securite.csv"},
    )


def _acteur_id(current: dict):
    sub = (current or {}).get("sub")
    try:
        return int(sub)
    except (TypeError, ValueError):
        return None
