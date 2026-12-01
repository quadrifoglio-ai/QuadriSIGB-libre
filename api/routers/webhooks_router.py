"""
Webhooks — API d'administration.

CRUD des abonnements webhook + endpoint test (envoie un ping synchrone avec
retour du status code et extrait de réponse) + endpoint historique de
livraisons.
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from typing import Optional, List
import json
import secrets as _secrets

from db import get_db
from auth import require_module_admin
from secret_box import encrypt as _enc
from services.rule_engine import EVENT_TYPES

router = APIRouter(prefix="/api/admin/webhooks", tags=["admin-webhooks"])


class WebhookIn(BaseModel):
    nom: str
    description: Optional[str] = None
    url: str
    secret: Optional[str] = None
    events: List[str] = Field(default_factory=list)
    actif: bool = True
    timeout_ms: int = 10000


class WebhookUpdate(BaseModel):
    nom: Optional[str] = None
    description: Optional[str] = None
    url: Optional[str] = None
    secret: Optional[str] = None
    events: Optional[List[str]] = None
    actif: Optional[bool] = None
    timeout_ms: Optional[int] = None


def _row_to_webhook(r: dict) -> dict:
    ev = r.get("events_json")
    if isinstance(ev, str):
        try:
            r["events"] = json.loads(ev)
        except Exception:
            r["events"] = []
    elif isinstance(ev, list):
        r["events"] = ev
    else:
        r["events"] = []
    r.pop("events_json", None)
    return r


# ── Schema (réutilise la liste des événements du moteur de règles) ────────────

@router.get("/schema")
def schema(_=Depends(require_module_admin("parametres"))):
    return {
        "events": [
            {"event_type": k, "label": v["label"], "entity": v["entity"]}
            for k, v in EVENT_TYPES.items()
        ],
    }


# ── Liste + stats ─────────────────────────────────────────────────────────────

@router.get("")
def list_webhooks(conn=Depends(get_db),
                  _=Depends(require_module_admin("parametres"))):
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT w.*,
          (SELECT COUNT(*) FROM webhook_deliveries d
             WHERE d.webhook_id = w.id
               AND d.delivered_at >= DATE_SUB(NOW(), INTERVAL 7 DAY)) AS nb_livr_7j,
          (SELECT COUNT(*) FROM webhook_deliveries d
             WHERE d.webhook_id = w.id AND d.succeeded = 0
               AND d.delivered_at >= DATE_SUB(NOW(), INTERVAL 7 DAY)) AS nb_echecs_7j,
          (SELECT MAX(delivered_at) FROM webhook_deliveries d WHERE d.webhook_id = w.id) AS derniere_livr
        FROM webhooks w
        ORDER BY w.updated_at DESC
    """)
    rows = [_row_to_webhook(dict(r)) for r in cur.fetchall()]
    cur.close()
    # Masquer le secret dans la liste
    for r in rows:
        if r.get("secret"):
            r["secret_defined"] = True
        else:
            r["secret_defined"] = False
        r.pop("secret", None)
    return rows


# ── Détail (sans secret) ──────────────────────────────────────────────────────

@router.get("/{wid}")
def get_webhook(wid: int, conn=Depends(get_db),
                _=Depends(require_module_admin("parametres"))):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM webhooks WHERE id=%s", (wid,))
    row = cur.fetchone()
    cur.close()
    if not row:
        raise HTTPException(404, "Webhook introuvable")
    out = _row_to_webhook(dict(row))
    out["secret_defined"] = bool(out.pop("secret", None))
    return out


# ── Création ──────────────────────────────────────────────────────────────────

@router.post("", status_code=201)
def create_webhook(body: WebhookIn, conn=Depends(get_db),
                   _=Depends(require_module_admin("parametres"))):
    for ev in body.events:
        if ev not in EVENT_TYPES:
            raise HTTPException(400, f"Événement inconnu : {ev}")
    if not body.url.startswith(("http://", "https://")):
        raise HTTPException(400, "URL doit commencer par http:// ou https://")
    # Génération d'un secret si non fourni
    secret = body.secret or _secrets.token_urlsafe(32)
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO webhooks (nom, description, url, secret, events_json,
                                 actif, timeout_ms)
           VALUES (%s, %s, %s, %s, %s, %s, %s)""",
        (body.nom, body.description, body.url, _enc(secret),
         json.dumps(body.events), 1 if body.actif else 0, body.timeout_ms)
    )
    new_id = cur.lastrowid
    conn.commit()
    cur.close()
    # Le secret en clair n'est renvoyé qu'à la création ; il est stocké chiffré au repos.
    return {"id": new_id, "secret": secret, "message": "Webhook créé. Conservez le secret — il ne sera plus affiché."}


# ── Mise à jour ───────────────────────────────────────────────────────────────

@router.put("/{wid}")
def update_webhook(wid: int, body: WebhookUpdate, conn=Depends(get_db),
                   _=Depends(require_module_admin("parametres"))):
    cur = conn.cursor()
    cur.execute("SELECT id FROM webhooks WHERE id=%s", (wid,))
    if not cur.fetchone():
        cur.close()
        raise HTTPException(404, "Webhook introuvable")
    fields, vals = [], []
    data = body.dict(exclude_unset=True)
    if "events" in data:
        for ev in data["events"]:
            if ev not in EVENT_TYPES:
                cur.close()
                raise HTTPException(400, f"Événement inconnu : {ev}")
        fields.append("events_json=%s"); vals.append(json.dumps(data["events"]))
    for k in ("nom", "description", "url", "timeout_ms"):
        if k in data:
            fields.append(f"{k}=%s"); vals.append(data[k])
    if "actif" in data:
        fields.append("actif=%s"); vals.append(1 if data["actif"] else 0)
    if "secret" in data and data["secret"]:
        fields.append("secret=%s"); vals.append(_enc(data["secret"]))
    if not fields:
        cur.close()
        return get_webhook(wid, conn)
    vals.append(wid)
    cur.execute(f"UPDATE webhooks SET {', '.join(fields)} WHERE id=%s", tuple(vals))
    conn.commit()
    cur.close()
    return get_webhook(wid, conn)


# ── Suppression ───────────────────────────────────────────────────────────────

@router.delete("/{wid}", status_code=204)
def delete_webhook(wid: int, conn=Depends(get_db),
                   _=Depends(require_module_admin("parametres"))):
    cur = conn.cursor()
    cur.execute("DELETE FROM webhooks WHERE id=%s", (wid,))
    conn.commit()
    cur.close()


# ── Livraisons ────────────────────────────────────────────────────────────────

@router.get("/{wid}/deliveries")
def list_deliveries(wid: int, limit: int = Query(100, le=500),
                    conn=Depends(get_db),
                    _=Depends(require_module_admin("parametres"))):
    cur = conn.cursor(dictionary=True)
    cur.execute(
        """SELECT id, event_type, entity_id, status_code, succeeded,
                  error, duration_ms, response_excerpt, delivered_at
           FROM webhook_deliveries
           WHERE webhook_id=%s
           ORDER BY delivered_at DESC
           LIMIT %s""",
        (wid, limit)
    )
    rows = cur.fetchall()
    cur.close()
    return rows


# ── Test / ping ───────────────────────────────────────────────────────────────

@router.post("/{wid}/test")
def ping_webhook(wid: int, conn=Depends(get_db),
                 _=Depends(require_module_admin("parametres"))):
    """Envoie un ping synchrone au webhook. Retourne le résultat immédiat."""
    from services.webhook_service import _deliver_one
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, url, secret, events_json, timeout_ms FROM webhooks WHERE id=%s", (wid,))
    h = cur.fetchone()
    cur.close()
    if not h:
        raise HTTPException(404, "Webhook introuvable")
    payload = {"test": True, "message": "Ping depuis QuadriSIGB — vérification de la configuration."}
    _deliver_one(h, "test_ping", payload, None, conn)
    # On relit la dernière livraison pour renvoyer le résultat à l'UI
    cur = conn.cursor(dictionary=True)
    cur.execute(
        """SELECT status_code, succeeded, error, duration_ms, response_excerpt, delivered_at
           FROM webhook_deliveries WHERE webhook_id=%s ORDER BY id DESC LIMIT 1""",
        (wid,)
    )
    row = cur.fetchone()
    cur.close()
    return row or {"error": "Aucune trace de livraison"}
