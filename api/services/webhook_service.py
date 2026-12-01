"""
Dispatch de webhooks.

Appelé par rule_engine.emit_event() après traitement des règles. Pour chaque
événement émis, on récupère les webhooks actifs dont le champ events_json
contient ce type d'événement, et on POST le payload JSON signé HMAC-SHA256
au bon endpoint. Les livraisons sont journalisées dans webhook_deliveries.

Exécution dans un thread détaché pour ne pas bloquer le request handler.
"""

from __future__ import annotations
import json
import hmac
import hashlib
import urllib.request
import urllib.error
import logging
import threading
import time
from typing import Optional

from services.env import is_preprod
from secret_box import decrypt as _dec

log = logging.getLogger("webhook_service")


def _list_webhooks_for_event(conn, event_type: str):
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT id, url, secret, events_json, timeout_ms FROM webhooks WHERE actif=1"
    )
    rows = cur.fetchall()
    cur.close()

    out = []
    for r in rows:
        events = r.get("events_json")
        if isinstance(events, str):
            try:
                events = json.loads(events)
            except Exception:
                events = []
        if event_type in (events or []):
            out.append(r)
    return out


def _poster(url: str, body: bytes, entetes: dict, timeout_ms: int) -> tuple:
    """Livre le corps à l'adresse du webhook : réglée à l'écran, jamais vers une machine interne."""
    from services import sortie_http
    r = sortie_http.demander("POST", url, schemas=("http", "https"), delai=timeout_ms / 1000.0, plafond=64 * 1024,
                             redirections=0, contenu=body, entetes=entetes)
    return r.statut, r.contenu[:1024].decode("utf-8", errors="replace")


def _sign(body: bytes, secret: str) -> str:
    return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def _deliver_one(webhook: dict, event_type: str, payload: dict,
                 entity_id: Optional[int], conn) -> None:
    """Effectue la livraison + journalise. Ne lève pas."""
    wid = webhook["id"]
    url = webhook["url"]
    secret = _dec(webhook.get("secret") or "")
    timeout_ms = int(webhook.get("timeout_ms") or 10000)

    body_obj = {
        "event": event_type,
        "entity_id": entity_id,
        "delivered_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "payload": payload,
    }
    body = json.dumps(body_obj, default=str).encode("utf-8")

    if is_preprod():
        try:
            cur = conn.cursor()
            cur.execute(
                """INSERT INTO webhook_deliveries
                   (webhook_id, event_type, entity_id, payload_json, status_code,
                    response_excerpt, succeeded, error, duration_ms)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                (wid, event_type, entity_id,
                 json.dumps(body_obj, default=str)[:60000],
                 None, "[preprod] livraison simulée, aucun appel HTTP", 0,
                 "preprod: outbound désactivé", 0)
            )
            conn.commit()
            cur.close()
        except Exception as e:
            log.exception("Journalisation livraison webhook (preprod) échouée : %s", e)
        return

    entetes = {"Content-Type": "application/json", "User-Agent": "QuadriSIGB-Webhook/1.0",
               "X-QuadriSIGB-Event": event_type}
    if secret:
        entetes["X-QuadriSIGB-Signature"] = f"sha256={_sign(body, secret)}"

    status = None
    excerpt = None
    error = None
    succeeded = False
    t0 = time.time()
    try:
        status, excerpt = _poster(url, body, entetes, timeout_ms)
        succeeded = 200 <= status < 300
        if status >= 400:
            error = f"HTTP {status}"
    except Exception as e:
        error = str(e)[:2000]
    duration_ms = int((time.time() - t0) * 1000)

    try:
        cur = conn.cursor()
        cur.execute(
            """INSERT INTO webhook_deliveries
               (webhook_id, event_type, entity_id, payload_json, status_code,
                response_excerpt, succeeded, error, duration_ms)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (wid, event_type, entity_id,
             json.dumps(body_obj, default=str)[:60000],
             status,
             (excerpt[:1000] if excerpt else None),
             1 if succeeded else 0,
             (error[:2000] if error else None),
             duration_ms)
        )
        conn.commit()
        cur.close()
    except Exception as e:
        log.exception("Journalisation livraison webhook échouée : %s", e)


def _dispatch_thread(event_type: str, payload: dict, entity_id: Optional[int]):
    """Worker thread : ouvre sa propre connexion (hors du pool partagé)."""
    import mysql.connector, os
    conn = mysql.connector.connect(
        host=os.getenv("DB_HOST", "db"),
        database=os.getenv("DB_NAME", "quadrisigb_db"),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASS", "changeme"),
    )
    try:
        hooks = _list_webhooks_for_event(conn, event_type)
        for h in hooks:
            _deliver_one(h, event_type, payload, entity_id, conn)
    finally:
        try:
            conn.close()
        except Exception:
            pass


def dispatch_event(conn, event_type: str, payload: dict,
                   entity_id: Optional[int] = None) -> None:
    """
    Lance la livraison des webhooks pour un événement donné dans un thread
    détaché, sans bloquer la requête HTTP d'origine.
    """
    # Fast-check : y a-t-il au moins un webhook actif ? Évite de lancer un
    # thread pour rien.
    try:
        hooks = _list_webhooks_for_event(conn, event_type)
        if not hooks:
            return
    except Exception:
        return

    t = threading.Thread(
        target=_dispatch_thread,
        args=(event_type, payload, entity_id),
        daemon=True,
    )
    t.start()
