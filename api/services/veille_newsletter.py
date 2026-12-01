"""
Newsletter de veille — envoi d'emails de confirmation et de digest périodique.

Trois entrées :
- send_confirmation_email(abo_id) : envoie le mail double opt-in juste après
  l'inscription publique. Lien à cliquer pour activer l'abonnement.
- send_unsubscribed_email(abo_id) : envoi optionnel après désinscription
  (non utilisé pour l'instant).
- send_digest(frequence) : compile pour chaque abonné confirmé+actif de la
  fréquence donnée la liste des actualités publiées depuis son dernier envoi
  qui matchent ses dossiers/régions, et lui envoie un email récapitulatif.

L'envoi SMTP utilise les variables d'environnement standards
(SMTP_HOST/PORT/USER/PASS/FROM, PUBLIC_BASE_URL pour les liens). En
préproduction (QSIGB_ENV=preprod) le SMTP est typiquement redirigé vers
mailhog côté docker-compose, donc aucun mail n'atteint d'usager réel.
"""
from __future__ import annotations

import json
import logging
import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Optional

logger = logging.getLogger("veille_newsletter")


# ──────────────────────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────────────────────

def _smtp_config() -> dict:
    return {
        "host": os.getenv("SMTP_HOST", ""),
        "port": int(os.getenv("SMTP_PORT", "587") or 587),
        "user": os.getenv("SMTP_USER", ""),
        "passw": os.getenv("SMTP_PASS", ""),
        "from": os.getenv("SMTP_FROM", "veille@quadrifoglio.local"),
    }


def _public_base() -> str:
    return (os.getenv("PUBLIC_BASE_URL") or "").rstrip("/")


def _send_html(to_email: str, subject: str, html: str, text_alt: str = "") -> bool:
    cfg = _smtp_config()
    if not cfg["host"]:
        logger.warning("[newsletter] SMTP_HOST vide, envoi simulé pour %s", to_email)
        return False
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = cfg["from"]
    msg["To"] = to_email
    if text_alt:
        msg.attach(MIMEText(text_alt, "plain", "utf-8"))
    msg.attach(MIMEText(html, "html", "utf-8"))
    try:
        with smtplib.SMTP(cfg["host"], cfg["port"], timeout=15) as s:
            try:
                s.starttls()
            except Exception:
                pass
            if cfg["user"] and cfg["passw"]:
                try:
                    s.login(cfg["user"], cfg["passw"])
                except Exception as e:
                    logger.warning("[newsletter] login SMTP refusé : %s", e)
            s.sendmail(cfg["from"], [to_email], msg.as_string())
        return True
    except Exception as e:
        logger.error("[newsletter] échec envoi à %s : %s", to_email, e)
        return False


def _layout(title: str, content_html: str, footer_html: str = "") -> str:
    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>{title}</title></head>
<body style="font-family: -apple-system, system-ui, sans-serif; color: #222; max-width: 640px; margin: 0 auto; padding: 24px; background: #fafaf8;">
<div style="background: white; border-radius: 12px; padding: 28px;">
<h1 style="font-size: 20px; color: #1a1a1a; margin: 0 0 16px;">{title}</h1>
{content_html}
</div>
<div style="font-size: 12px; color: #888; padding: 16px 0; text-align: center;">
{footer_html}
</div>
</body></html>"""


# ──────────────────────────────────────────────────────────────────────────
# Email de confirmation (double opt-in)
# ──────────────────────────────────────────────────────────────────────────

def send_confirmation_email(abo_id: int, conn) -> bool:
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT email, token_confirme, token_unsubscribe FROM veille_abonnements "
        "WHERE id=%s", (abo_id,)
    )
    abo = cur.fetchone()
    cur.close()
    if not abo or not abo.get("token_confirme"):
        return False

    base = _public_base()
    confirm_url = f"{base}/veille/abonnement/confirmer/{abo['token_confirme']}" if base else f"/veille/abonnement/confirmer/{abo['token_confirme']}"
    unsub_url = f"{base}/veille/desinscription/{abo['token_unsubscribe']}" if base else f"/veille/desinscription/{abo['token_unsubscribe']}"

    # Tant que l'adresse n'est pas confirmée, le nom saisi au formulaire n'entre pas dans le message.
    salutation = "Bonjour,"

    html = _layout(
        "Confirmez votre abonnement aux alertes de veille",
        f"""
<p style="font-size: 14px; line-height: 1.6;">{salutation}</p>
<p style="font-size: 14px; line-height: 1.6;">Vous venez de demander à recevoir les alertes du fil de veille documentaire. Pour activer votre abonnement, cliquez sur le bouton ci-dessous.</p>
<p style="text-align: center; margin: 24px 0;">
  <a href="{confirm_url}" style="display: inline-block; background: #D2961F; color: white; padding: 12px 24px; border-radius: 8px; text-decoration: none; font-weight: 600;">Confirmer mon abonnement</a>
</p>
<p style="font-size: 12px; color: #666; line-height: 1.6;">Si vous n'avez pas demandé cet abonnement, vous pouvez ignorer ce message — aucun envoi ne sera effectué tant que la confirmation n'aura pas été cliquée.</p>
""",
        f'Si le bouton ne fonctionne pas, copiez ce lien dans votre navigateur :<br><span style="color:#666; word-break:break-all;">{confirm_url}</span><br><br>Pour vous désinscrire à tout moment : <a href="{unsub_url}">{unsub_url}</a>'
    )
    text = (
        f"{salutation}\n\nPour confirmer votre abonnement, ouvrez ce lien :\n{confirm_url}\n\n"
        f"Pour vous désinscrire à tout moment :\n{unsub_url}\n"
    )
    return _send_html(abo["email"], "Confirmez votre abonnement aux alertes de veille", html, text)


# ──────────────────────────────────────────────────────────────────────────
# Newsletter périodique (digest)
# ──────────────────────────────────────────────────────────────────────────

def _format_actu_html(a: dict, base_url: str) -> str:
    detail_url = f"{base_url}/veille/{a['id']}" if base_url else f"/veille/{a['id']}"
    date_fr = a["date_publication"].strftime("%d/%m/%Y") if hasattr(a.get("date_publication"), "strftime") else str(a.get("date_publication", ""))
    meta_parts = [date_fr]
    if a.get("dossier_nom"):
        meta_parts.append(a["dossier_nom"])
    if a.get("region_code"):
        meta_parts.append(a["region_code"])
    meta = " · ".join(meta_parts)
    resume_html = f'<p style="font-size: 14px; color: #444; margin: 6px 0 0;">{a["resume"]}</p>' if a.get("resume") else ""
    return f"""
<div style="border-top: 1px solid #eee; padding: 14px 0;">
  <div style="font-size: 11px; color: #888; text-transform: uppercase; letter-spacing: 0.5px;">{meta}</div>
  <a href="{detail_url}" style="font-size: 16px; font-weight: 600; color: #1a1a1a; text-decoration: none; display: block; margin-top: 4px;">{a['titre']}</a>
  {resume_html}
</div>"""


def _list_subscribers(conn, frequence: str) -> list[dict]:
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT id, email, nom, frequence, dossiers_json, regions_json, "
        "last_sent_at, token_unsubscribe "
        "FROM veille_abonnements "
        "WHERE actif=1 AND confirme=1 AND frequence=%s",
        (frequence,)
    )
    rows = cur.fetchall()
    cur.close()
    out: list[dict] = []
    for r in rows:
        for k in ("dossiers_json", "regions_json"):
            v = r.get(k)
            if isinstance(v, str):
                try:
                    r[k.replace("_json", "")] = json.loads(v)
                except Exception:
                    r[k.replace("_json", "")] = []
            else:
                r[k.replace("_json", "")] = v or []
            r.pop(k, None)
        out.append(r)
    return out


def _compile_digest(conn, abo: dict, since_default_days: int) -> list[dict]:
    """Récupère les actualités publiées depuis last_sent_at (ou since_default_days)
    qui matchent les filtres de l'abonné."""
    where = ["a.statut='publie'", "a.date_publication<=NOW()"]
    args: list = []
    if abo.get("last_sent_at"):
        where.append("a.date_publication > %s"); args.append(abo["last_sent_at"])
    else:
        where.append(f"a.date_publication >= DATE_SUB(NOW(), INTERVAL {int(since_default_days)} DAY)")
    if abo.get("dossiers"):
        ph = ",".join(["%s"] * len(abo["dossiers"]))
        where.append(f"a.dossier_id IN ({ph})")
        args.extend(abo["dossiers"])
    if abo.get("regions"):
        ph = ",".join(["%s"] * len(abo["regions"]))
        where.append(f"a.region_code IN ({ph})")
        args.extend(abo["regions"])
    sql = (
        "SELECT a.id, a.titre, a.resume, a.date_publication, a.region_code, "
        "d.nom AS dossier_nom "
        "FROM veille_actualites a "
        "LEFT JOIN veille_dossiers d ON d.id = a.dossier_id "
        "WHERE " + " AND ".join(where) +
        " ORDER BY a.date_publication DESC LIMIT 50"
    )
    cur = conn.cursor(dictionary=True)
    cur.execute(sql, tuple(args))
    rows = cur.fetchall()
    cur.close()
    return rows


def send_digest(frequence: str, conn, mark_sent: bool = True) -> dict:
    """Envoie le digest aux abonnés de la fréquence donnée. Retourne stats."""
    if frequence not in ("quotidien", "hebdomadaire", "mensuel"):
        raise ValueError(f"Fréquence invalide : {frequence}")
    days = {"quotidien": 1, "hebdomadaire": 7, "mensuel": 30}[frequence]
    base = _public_base()
    subs = _list_subscribers(conn, frequence)
    sent = 0
    skipped_empty = 0
    failed = 0
    for abo in subs:
        actus = _compile_digest(conn, abo, days)
        if not actus:
            skipped_empty += 1
            continue
        items_html = "".join(_format_actu_html(a, base) for a in actus)
        period = {"quotidien": "du jour", "hebdomadaire": "de la semaine",
                  "mensuel": "du mois"}[frequence]
        intro = f"Voici les actualités {period} qui correspondent à vos centres d'intérêt."
        unsub_url = f"{base}/veille/desinscription/{abo['token_unsubscribe']}" if base else f"/veille/desinscription/{abo['token_unsubscribe']}"
        html = _layout(
            f"Veille documentaire — {len(actus)} actualité{'s' if len(actus) > 1 else ''} {period}",
            f'<p style="font-size:14px; line-height:1.6;">{intro}</p>{items_html}',
            f'Vous recevez cette alerte parce que vous y êtes abonné. <a href="{unsub_url}">Se désinscrire</a>.'
        )
        ok = _send_html(abo["email"],
                        f"Veille documentaire — {len(actus)} actualité{'s' if len(actus) > 1 else ''} {period}",
                        html)
        if ok:
            sent += 1
            if mark_sent:
                cur = conn.cursor()
                cur.execute(
                    "UPDATE veille_abonnements SET last_sent_at=NOW() WHERE id=%s",
                    (abo["id"],)
                )
                conn.commit()
                cur.close()
        else:
            failed += 1
    return {
        "frequence": frequence,
        "candidats": len(subs),
        "envoyes": sent,
        "echecs": failed,
        "vides": skipped_empty,
    }
