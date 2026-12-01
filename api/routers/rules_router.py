"""
Moteur d'automatismes de règles — API d'administration.

CRUD des règles + endpoint schema (pour alimenter l'UI) + endpoint dry-run.
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from typing import Optional, Any
import json

from db import get_db
from auth import require_module_admin
from services.rule_engine import (
    EVENT_TYPES, FIELDS_BY_ENTITY, OPERATORS, ACTION_TYPES,
    dry_run as rule_dry_run,
)

router = APIRouter(prefix="/api/admin/rules", tags=["admin-rules"])


class RuleIn(BaseModel):
    nom: str
    description: Optional[str] = None
    event_type: str
    condition_json: Optional[dict] = None
    action_json: dict
    actif: bool = True


class RuleUpdate(BaseModel):
    nom: Optional[str] = None
    description: Optional[str] = None
    event_type: Optional[str] = None
    condition_json: Optional[dict] = None
    action_json: Optional[dict] = None
    actif: Optional[bool] = None


def _row_to_rule(r: dict) -> dict:
    for k in ("condition_json", "action_json"):
        v = r.get(k)
        if isinstance(v, str) and v:
            try:
                r[k] = json.loads(v)
            except Exception:
                pass
    return r


# ── Schema pour l'UI ──────────────────────────────────────────────────────────

@router.get("/schema")
def schema(_=Depends(require_module_admin("parametres"))):
    """Retourne le catalogue complet pour construire le formulaire front."""
    events = []
    for k, v in EVENT_TYPES.items():
        entity = v["entity"]
        events.append({
            "event_type": k,
            "label": v["label"],
            "entity": entity,
            "fields": FIELDS_BY_ENTITY.get(entity, []),
        })
    return {
        "events": events,
        "operators": OPERATORS,
        "actions": [{"type": k, **v} for k, v in ACTION_TYPES.items()],
    }


# ── Liste + stats ─────────────────────────────────────────────────────────────

@router.get("")
def list_rules(conn=Depends(get_db), _=Depends(require_module_admin("parametres"))):
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT r.*,
          (SELECT COUNT(*) FROM rule_executions re
             WHERE re.rule_id = r.id
               AND re.executed_at >= DATE_SUB(NOW(), INTERVAL 7 DAY)) AS nb_exec_7j,
          (SELECT COUNT(*) FROM rule_executions re
             WHERE re.rule_id = r.id AND re.error IS NOT NULL
               AND re.executed_at >= DATE_SUB(NOW(), INTERVAL 7 DAY)) AS nb_erreurs_7j,
          (SELECT MAX(executed_at) FROM rule_executions re WHERE re.rule_id = r.id) AS derniere_exec
        FROM rules r
        ORDER BY r.updated_at DESC
    """)
    rows = [_row_to_rule(dict(r)) for r in cur.fetchall()]
    cur.close()
    return rows


# ── Détail ────────────────────────────────────────────────────────────────────

@router.get("/{rule_id}")
def get_rule(rule_id: int, conn=Depends(get_db),
             _=Depends(require_module_admin("parametres"))):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM rules WHERE id=%s", (rule_id,))
    row = cur.fetchone()
    cur.close()
    if not row:
        raise HTTPException(404, "Règle introuvable")
    return _row_to_rule(dict(row))


# ── Création ──────────────────────────────────────────────────────────────────

@router.post("", status_code=201)
def create_rule(body: RuleIn, conn=Depends(get_db),
                user=Depends(require_module_admin("parametres"))):
    if body.event_type not in EVENT_TYPES:
        raise HTTPException(400, f"Type d'événement inconnu : {body.event_type}")
    if body.action_json.get("type") not in ACTION_TYPES:
        raise HTTPException(400, "Type d'action inconnu")
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO rules (nom, description, event_type, condition_json,
                              action_json, actif, created_by)
           VALUES (%s, %s, %s, %s, %s, %s, %s)""",
        (body.nom, body.description, body.event_type,
         json.dumps(body.condition_json) if body.condition_json else None,
         json.dumps(body.action_json),
         1 if body.actif else 0,
         user.get("id") if isinstance(user, dict) else None)
    )
    new_id = cur.lastrowid
    conn.commit()
    cur.close()
    cur2 = conn.cursor(dictionary=True)
    cur2.execute("SELECT * FROM rules WHERE id=%s", (new_id,))
    row = cur2.fetchone()
    cur2.close()
    return _row_to_rule(dict(row))


# ── Mise à jour ───────────────────────────────────────────────────────────────

@router.put("/{rule_id}")
def update_rule(rule_id: int, body: RuleUpdate, conn=Depends(get_db),
                _=Depends(require_module_admin("parametres"))):
    cur = conn.cursor()
    cur.execute("SELECT id FROM rules WHERE id=%s", (rule_id,))
    if not cur.fetchone():
        cur.close()
        raise HTTPException(404, "Règle introuvable")
    fields, vals = [], []
    for k, v in body.dict(exclude_unset=True).items():
        if k in ("condition_json", "action_json"):
            fields.append(f"{k}=%s"); vals.append(json.dumps(v) if v is not None else None)
        elif k == "actif":
            fields.append("actif=%s"); vals.append(1 if v else 0)
        else:
            fields.append(f"{k}=%s"); vals.append(v)
    if not fields:
        cur.close()
        return get_rule(rule_id, conn)
    vals.append(rule_id)
    cur.execute(f"UPDATE rules SET {', '.join(fields)} WHERE id=%s", tuple(vals))
    conn.commit()
    cur.close()
    return get_rule(rule_id, conn)


# ── Suppression ───────────────────────────────────────────────────────────────

@router.delete("/{rule_id}", status_code=204)
def delete_rule(rule_id: int, conn=Depends(get_db),
                _=Depends(require_module_admin("parametres"))):
    cur = conn.cursor()
    cur.execute("DELETE FROM rules WHERE id=%s", (rule_id,))
    conn.commit()
    cur.close()


# ── Historique d'exécution ────────────────────────────────────────────────────

@router.get("/{rule_id}/executions")
def list_executions(rule_id: int, limit: int = Query(50, le=500),
                    conn=Depends(get_db),
                    _=Depends(require_module_admin("parametres"))):
    cur = conn.cursor(dictionary=True)
    cur.execute(
        """SELECT id, event_type, entity_id, matched, executed, error, executed_at
           FROM rule_executions
           WHERE rule_id=%s
           ORDER BY executed_at DESC
           LIMIT %s""",
        (rule_id, limit)
    )
    rows = cur.fetchall()
    cur.close()
    return rows


# ── Dry run ───────────────────────────────────────────────────────────────────

class DryRunBody(BaseModel):
    event_type: str
    condition_json: Optional[dict] = None
    days: int = 7


@router.post("/dry-run")
def dry_run_rule(body: DryRunBody, conn=Depends(get_db),
                 _=Depends(require_module_admin("parametres"))):
    if body.event_type not in EVENT_TYPES:
        raise HTTPException(400, "Type d'événement inconnu")
    return rule_dry_run(conn, body.event_type, body.condition_json, body.days)
