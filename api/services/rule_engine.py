"""
Moteur d'automatismes de règles.

Un événement métier (pret_cree, reservation_satisfaite, etc.) est émis par un
router au moyen de emit_event(). Le moteur charge les règles actives qui
correspondent au type d'événement, évalue leur condition, exécute leur action
et journalise l'exécution.

Exécution synchrone côté API (dans le request handler), encapsulée par un
try/except global : une règle qui plante n'interrompt jamais la requête qui
l'a déclenchée. Les erreurs sont journalisées dans rule_executions.error.

Les trois types d'événements temporels du catalogue ci-dessous — cron_quotidien,
cron_hebdomadaire, cron_mensuel — sont proposés à la création d'une règle mais
aucun émetteur ne les déclenche à ce jour : le planificateur exécute ses propres
tâches sans passer par ce moteur. Une règle bâtie sur l'un d'eux ne s'exécutera
donc jamais. Il n'existe pas de emit_cron_event() ; la version précédente de ce
texte en annonçait un.
"""

from __future__ import annotations
import json
import logging
from typing import Any, Optional
from datetime import datetime

log = logging.getLogger("rule_engine")

# ─────────────────────────────────────────────────────────────────────────────
# Catalogue des events métier supportés
# ─────────────────────────────────────────────────────────────────────────────

EVENT_TYPES: dict[str, dict] = {
    "pret_cree":             {"label": "Prêt effectué",         "entity": "pret"},
    "pret_retourne":         {"label": "Retour enregistré",     "entity": "pret"},
    "reservation_prise":     {"label": "Réservation prise",     "entity": "reservation"},
    "reservation_satisfaite":{"label": "Réservation mise à disposition", "entity": "reservation"},
    "reservation_forte_demande":{"label": "Forte demande sur un document (seuil de réservations atteint)", "entity": "reservation"},
    "usager_inscrit":        {"label": "Nouvel usager inscrit", "entity": "usager"},
    "suggestion_deposee":    {"label": "Suggestion d'achat déposée", "entity": "suggestion"},
    "amende_depassee":       {"label": "Seuil d'amendes dépassé", "entity": "usager"},
    "exemplaire_perdu":      {"label": "Exemplaire marqué perdu", "entity": "exemplaire"},
    "cron_quotidien":        {"label": "Cron quotidien",        "entity": "none"},
    "cron_hebdomadaire":     {"label": "Cron hebdomadaire",     "entity": "none"},
    "cron_mensuel":          {"label": "Cron mensuel",          "entity": "none"},
}

# Champs utilisables en condition selon l'entité
# (remonté au front par /api/admin/rules/schema)
FIELDS_BY_ENTITY: dict[str, list[dict]] = {
    "pret": [
        {"field": "usager.type_abonnement_id", "type": "int",    "label": "Type d'abonnement de l'usager"},
        {"field": "usager.site_id",            "type": "int",    "label": "Site de rattachement usager"},
        {"field": "usager.solde_portefeuille", "type": "float",  "label": "Solde du portefeuille"},
        {"field": "exemplaire.type_doc",       "type": "str",    "label": "Type de document"},
        {"field": "exemplaire.site_id",        "type": "int",    "label": "Site de l'exemplaire"},
        {"field": "exemplaire.fonds_id",       "type": "int",    "label": "Fonds de l'exemplaire"},
    ],
    "reservation": [
        {"field": "usager.type_abonnement_id", "type": "int",    "label": "Type d'abonnement"},
        {"field": "notice.fonds_id",           "type": "int",    "label": "Fonds de la notice"},
    ],
    "usager": [
        {"field": "usager.type_abonnement_id", "type": "int",    "label": "Type d'abonnement"},
        {"field": "usager.solde_portefeuille", "type": "float",  "label": "Solde portefeuille"},
        {"field": "usager.site_id",            "type": "int",    "label": "Site de rattachement"},
        {"field": "montant_amendes",           "type": "float",  "label": "Montant d'amendes impayées (€)"},
    ],
    "suggestion": [
        {"field": "notice.fonds_id",           "type": "int",    "label": "Fonds suggéré"},
    ],
    "exemplaire": [
        {"field": "site_id",                   "type": "int",    "label": "Site"},
        {"field": "fonds_id",                  "type": "int",    "label": "Fonds"},
        {"field": "type_doc",                  "type": "str",    "label": "Type de document"},
    ],
    "none": [],
}

# Opérateurs utilisables en condition
OPERATORS = [
    {"op": "=",      "label": "égal à",         "types": ["int", "float", "str"]},
    {"op": "!=",     "label": "différent de",   "types": ["int", "float", "str"]},
    {"op": ">",      "label": "supérieur à",    "types": ["int", "float"]},
    {"op": ">=",     "label": "supérieur ou égal à", "types": ["int", "float"]},
    {"op": "<",      "label": "inférieur à",    "types": ["int", "float"]},
    {"op": "<=",     "label": "inférieur ou égal à", "types": ["int", "float"]},
    {"op": "in",     "label": "dans la liste",  "types": ["int", "float", "str"]},
    {"op": "not_in", "label": "pas dans la liste", "types": ["int", "float", "str"]},
    {"op": "contient","label": "contient",      "types": ["str"]},
]

ACTION_TYPES = {
    "email":         {"label": "Envoyer un e-mail", "params": ["destinataire", "sujet", "corps"]},
    "webhook":       {"label": "Appeler un webhook", "params": ["url", "secret"]},
    "suspendre_usager": {"label": "Suspendre le droit de prêt de l'usager", "params": ["duree_jours", "motif"]},
    "creer_ticket":  {"label": "Créer un ticket support", "params": ["titre", "corps"]},
}


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _get_nested(obj: dict, path: str) -> Any:
    """Résout 'usager.solde_portefeuille' sur un dict imbriqué."""
    cur: Any = obj
    for part in path.split("."):
        if cur is None:
            return None
        if isinstance(cur, dict):
            cur = cur.get(part)
        else:
            cur = getattr(cur, part, None)
    return cur


def _coerce(value: Any, target_type: str) -> Any:
    try:
        if target_type == "int":
            return int(value)
        if target_type == "float":
            return float(value)
        if target_type == "str":
            return str(value) if value is not None else ""
    except (TypeError, ValueError):
        return None
    return value


# ─────────────────────────────────────────────────────────────────────────────
# Évaluation de condition
# ─────────────────────────────────────────────────────────────────────────────

def evaluate_condition(cond: Optional[dict], payload: dict) -> bool:
    """
    Évalue une condition JSON contre un payload.

    Format attendu : {"field": "usager.solde_portefeuille", "op": ">=", "valeur": 5}
    Si cond est None ou vide → True (pas de condition).
    """
    if not cond:
        return True
    field = cond.get("field")
    op = cond.get("op")
    val = cond.get("valeur")
    if not field or not op:
        return True
    actual = _get_nested(payload, field)

    try:
        if op == "=":
            return actual == val
        if op == "!=":
            return actual != val
        if op == ">":
            return actual is not None and float(actual) > float(val)
        if op == ">=":
            return actual is not None and float(actual) >= float(val)
        if op == "<":
            return actual is not None and float(actual) < float(val)
        if op == "<=":
            return actual is not None and float(actual) <= float(val)
        if op == "in":
            vals = val if isinstance(val, list) else [val]
            return actual in vals
        if op == "not_in":
            vals = val if isinstance(val, list) else [val]
            return actual not in vals
        if op == "contient":
            return actual is not None and str(val).lower() in str(actual).lower()
    except (TypeError, ValueError):
        return False
    return False


# ─────────────────────────────────────────────────────────────────────────────
# Exécution d'actions
# ─────────────────────────────────────────────────────────────────────────────

def _render_template(tpl: str, payload: dict) -> str:
    """Rend un template simple avec {{ champ.sous_champ }}."""
    if not tpl:
        return ""
    import re
    def repl(m):
        path = m.group(1).strip()
        v = _get_nested(payload, path)
        return str(v) if v is not None else ""
    return re.sub(r"\{\{\s*([\w\.]+)\s*\}\}", repl, tpl)


def _action_email(conn, action: dict, payload: dict) -> None:
    import os, smtplib
    from email.mime.text import MIMEText
    from email.mime.multipart import MIMEMultipart

    to = _render_template(action.get("destinataire", ""), payload)
    subject = _render_template(action.get("sujet", "Notification QuadriSIGB"), payload)
    body = _render_template(action.get("corps", ""), payload)
    if not to:
        raise ValueError("Destinataire manquant")

    smtp_host = os.getenv("SMTP_HOST", "")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER", "")
    smtp_pass = os.getenv("SMTP_PASS", "")
    smtp_from = os.getenv("SMTP_FROM", smtp_user)
    if not smtp_host:
        raise RuntimeError("SMTP non configuré")

    msg = MIMEMultipart()
    msg["From"] = smtp_from
    msg["To"] = to
    msg["Subject"] = subject
    msg.attach(MIMEText(body, "plain", "utf-8"))

    with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as s:
        s.starttls()
        if smtp_user:
            s.login(smtp_user, smtp_pass)
        s.sendmail(smtp_from, [to], msg.as_string())


def _action_webhook(conn, action: dict, payload: dict) -> None:
    import urllib.request
    import hmac
    import hashlib

    url = action.get("url", "")
    secret = action.get("secret", "")
    if not url:
        raise ValueError("URL manquante")

    data = json.dumps(payload, default=str).encode("utf-8")
    entetes = {"Content-Type": "application/json"}
    if secret:
        sig = hmac.new(secret.encode(), data, hashlib.sha256).hexdigest()
        entetes["X-QuadriSIGB-Signature"] = f"sha256={sig}"
    from services import sortie_http
    # Une règle se règle à l'écran : elle ne doit jamais viser une machine interne.
    reponse = sortie_http.demander("POST", url, schemas=("http", "https"), delai=10, plafond=1024 * 1024,
                                   redirections=0, contenu=data, entetes=entetes)
    if reponse.statut >= 400:
        raise ValueError(f"Le service distant répond {reponse.statut}")


def _action_suspendre_usager(conn, action: dict, payload: dict) -> None:
    from datetime import timedelta
    usager_id = _get_nested(payload, "usager.id") or _get_nested(payload, "id")
    if not usager_id:
        raise ValueError("Pas d'usager cible")
    duree = int(action.get("duree_jours", 30))
    motif = _render_template(action.get("motif", "Suspension automatique"), payload)
    cur = conn.cursor()
    cur.execute(
        "UPDATE usagers SET actif=0, note=CONCAT(COALESCE(note, ''), %s) WHERE id=%s",
        (f"\n[Auto {datetime.now().strftime('%Y-%m-%d')}] Suspension {duree}j — {motif}", usager_id)
    )
    conn.commit()
    cur.close()


def _action_creer_ticket(conn, action: dict, payload: dict) -> None:
    # Si la table tickets existe, on insère ; sinon, no-op silencieux.
    titre = _render_template(action.get("titre", "Ticket automatique"), payload)
    corps = _render_template(action.get("corps", ""), payload)
    try:
        cur = conn.cursor()
        cur.execute("SHOW TABLES LIKE 'tickets'")
        if not cur.fetchone():
            cur.close()
            return
        cur.execute(
            "INSERT INTO tickets (titre, description, statut, origine, created_at) VALUES (%s, %s, 'ouvert', 'regle_auto', NOW())",
            (titre, corps)
        )
        conn.commit()
        cur.close()
    except Exception as e:
        raise RuntimeError(f"Création ticket : {e}")


_ACTION_HANDLERS = {
    "email": _action_email,
    "webhook": _action_webhook,
    "suspendre_usager": _action_suspendre_usager,
    "creer_ticket": _action_creer_ticket,
}


def execute_action(conn, action: dict, payload: dict) -> None:
    kind = action.get("type")
    handler = _ACTION_HANDLERS.get(kind)
    if not handler:
        raise ValueError(f"Type d'action inconnu : {kind}")
    handler(conn, action, payload)


# ─────────────────────────────────────────────────────────────────────────────
# Journal
# ─────────────────────────────────────────────────────────────────────────────

def _log_execution(conn, rule_id: int, event_type: str, entity_id: Optional[int],
                   payload: dict, matched: bool, executed: bool, error: Optional[str]):
    try:
        cur = conn.cursor()
        cur.execute(
            """INSERT INTO rule_executions
               (rule_id, event_type, entity_id, payload_json, matched, executed, error)
               VALUES (%s, %s, %s, %s, %s, %s, %s)""",
            (rule_id, event_type, entity_id,
             json.dumps(payload, default=str)[:64000],
             1 if matched else 0,
             1 if executed else 0,
             (error[:4000] if error else None))
        )
        conn.commit()
        cur.close()
    except Exception as e:
        log.exception("Journalisation rule_execution échouée : %s", e)


# ─────────────────────────────────────────────────────────────────────────────
# Entrée principale
# ─────────────────────────────────────────────────────────────────────────────

def emit_event(conn, event_type: str, payload: dict,
               entity_id: Optional[int] = None) -> None:
    """
    Émet un événement. Toutes les règles actives pour ce type d'événement sont
    évaluées. Les actions sont exécutées pour les règles dont la condition
    passe. Les webhooks abonnés sont également livrés (en thread détaché).
    Les erreurs sont journalisées, jamais propagées.
    """
    # 1. Webhooks (fire-and-forget, thread détaché)
    try:
        from services.webhook_service import dispatch_event as dispatch_webhook
        dispatch_webhook(conn, event_type, payload, entity_id)
    except Exception as e:
        log.exception("Dispatch webhooks échoué : %s", e)

    # 2. Règles
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute(
            "SELECT id, condition_json, action_json FROM rules WHERE actif=1 AND event_type=%s",
            (event_type,)
        )
        rules = cur.fetchall()
        cur.close()
    except Exception as e:
        log.exception("Lecture rules échouée : %s", e)
        return

    for r in rules:
        rid = r["id"]
        cond = r.get("condition_json")
        if isinstance(cond, str):
            try: cond = json.loads(cond)
            except: cond = None
        action = r.get("action_json")
        if isinstance(action, str):
            try: action = json.loads(action)
            except: action = None

        error = None
        matched = False
        executed = False
        try:
            matched = evaluate_condition(cond, payload)
            if matched and action:
                execute_action(conn, action, payload)
                executed = True
        except Exception as e:
            error = str(e)
            log.exception("Règle %s en erreur : %s", rid, e)

        _log_execution(conn, rid, event_type, entity_id, payload, matched, executed, error)


def emit_event_safe(conn, event_type: str, payload: dict,
                    entity_id: Optional[int] = None) -> None:
    """Variante qui attrape absolument toute exception — à appeler depuis
    les endpoints API."""
    try:
        emit_event(conn, event_type, payload, entity_id)
    except Exception as e:
        log.exception("emit_event_safe %s : %s", event_type, e)


def dry_run(conn, event_type: str, condition: Optional[dict], days: int = 7) -> dict:
    """
    Simule la règle sur les N derniers jours : combien d'exécutions auraient
    matché. S'appuie sur la table rule_executions si des exécutions passées
    existent pour ce type d'événement, sinon retourne une estimation vide.
    """
    cur = conn.cursor(dictionary=True)
    cur.execute(
        """SELECT payload_json, entity_id, executed_at FROM rule_executions
           WHERE event_type=%s AND executed_at >= DATE_SUB(NOW(), INTERVAL %s DAY)
           ORDER BY executed_at DESC LIMIT 2000""",
        (event_type, days)
    )
    rows = cur.fetchall()
    cur.close()

    matched = []
    total = len(rows)
    for row in rows:
        try:
            p = row["payload_json"]
            if isinstance(p, str):
                p = json.loads(p)
            if evaluate_condition(condition, p):
                matched.append({
                    "executed_at": row["executed_at"].isoformat() if row["executed_at"] else None,
                    "entity_id": row["entity_id"],
                    "preview": {k: p.get(k) for k in list(p.keys())[:6] if isinstance(p, dict)},
                })
        except Exception:
            continue

    return {
        "event_type": event_type,
        "days": days,
        "total_events_observed": total,
        "would_match": len(matched),
        "samples": matched[:3],
        "note": ("Aucun historique pour ce type d'événement sur la fenêtre demandée."
                 if total == 0 else None),
    }
