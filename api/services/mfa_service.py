"""
Authentification multi-facteur (MFA) par OTP envoyé par mail.

Répond au besoin d'un établissement dont les comptes professionnels doivent
être protégés par un second facteur :
    - mot de passe + OTP à usage unique (envoyé par mail)
    - code 6 chiffres, validité courte (10 min par défaut)
    - hash du code en base (ne jamais stocker en clair)
    - limite de tentatives par session (5 max), expiration auto
    - codes éphémères dans une table dédiée, nettoyage périodique

Endpoints attendus côté routers :
    1. POST /login → vérifie mdp ; si MFA actif → génère OTP, envoie par
       mail, renvoie {otp_required, session_id, otp_target}. Sinon →
       renvoie directement le JWT.
    2. POST /verify-otp → vérifie session_id + code → renvoie le JWT.

La séparation staff/patron utilise le champ `scope`.
"""
from __future__ import annotations

import hashlib
import logging
import secrets
import uuid
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)

CODE_LENGTH = 6
DEFAULT_VALIDITY_MINUTES = 10
MAX_ATTEMPTS = 5


# ── Paramètres ──────────────────────────────────────────────────────────────


def is_active(conn, scope: str) -> bool:
    """scope ∈ {'staff', 'patron'} — lit le param global correspondant."""
    cle = "mfa_staff_actif" if scope == "staff" else "mfa_patron_actif"
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle=%s", (cle,))
    row = cur.fetchone()
    cur.close()
    return bool(row) and str(row[0]).strip() in ("1", "true", "on")


def _validity_minutes(conn) -> int:
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='mfa_validity_minutes'")
    row = cur.fetchone()
    cur.close()
    try:
        return int(row[0]) if row else DEFAULT_VALIDITY_MINUTES
    except (TypeError, ValueError):
        return DEFAULT_VALIDITY_MINUTES


# ── Code OTP ─────────────────────────────────────────────────────────────────


def _generate_code() -> str:
    """Code 6 chiffres aléatoire — entropie suffisante pour OTP éphémère."""
    return "".join(secrets.choice("0123456789") for _ in range(CODE_LENGTH))


def _hash(code: str) -> str:
    """SHA-256 — stockage non réversible du code."""
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


# ── Génération ───────────────────────────────────────────────────────────────


def generate_and_send(conn, *, scope: str, user_id: int, email: str,
                     subject: str | None = None) -> dict:
    """Crée une session OTP, envoie le code par mail et renvoie {session_id, otp_target}."""
    code = _generate_code()
    session_id = uuid.uuid4().hex
    validity = _validity_minutes(conn)
    expires_at = datetime.utcnow() + timedelta(minutes=validity)

    cur = conn.cursor()
    cur.execute(
        """INSERT INTO mfa_pending
              (session_id, scope, user_id, code_hash, expires_at, attempts, used)
           VALUES (%s,%s,%s,%s,%s,0,0)""",
        (session_id, scope, user_id, _hash(code), expires_at),
    )
    conn.commit()
    cur.close()

    body = (
        f"Bonjour,\n\n"
        f"Votre code de vérification à usage unique est :\n\n"
        f"    {code}\n\n"
        f"Il est valable {validity} minutes. Si vous n'avez pas demandé cette "
        f"connexion, ignorez ce message.\n\n"
        f"— QuadriSIGB\n"
    )
    sent = False
    try:
        from services.notification_service import send_email
        # Sans habillage : un code de vérification ne se présente pas comme une
        # lettre de la bibliothèque, et l'absence de logo décourage l'imitation.
        result = send_email(email, subject or "Votre code de vérification", body, habiller=False)
        sent = result is None
        if not sent:
            logger.warning(f"[mfa] envoi du code refusé pour user {user_id}: {result}")
    except Exception as e:
        logger.exception(f"[mfa] envoi mail échoué pour user {user_id}: {e}")

    target = _mask_email(email)
    if not sent:
        # Hors production, le code passe au journal pour que le banc puisse se connecter. En
        # production, un code qui n'est pas parti ferme la connexion : personne ne le recevrait.
        import os
        if os.getenv("QSIGB_ENV", "prod").lower() not in ("dev", "test", "local", "preprod"):
            raise RuntimeError("Code de vérification non envoyé")
        logger.warning(f"[mfa] messagerie indisponible, code de banc pour {target}: {code}")

    return {"session_id": session_id, "otp_target": target, "expires_in_minutes": validity}


def _mask_email(email: str) -> str:
    """Renvoie ex***@d***.fr pour ne pas exposer l'adresse complète."""
    try:
        local, domain = email.split("@", 1)
        local_m = (local[:2] + "***") if len(local) > 2 else local + "***"
        dot = domain.find(".")
        if dot > 0:
            domain_m = (domain[:1] + "***" + domain[dot:])
        else:
            domain_m = domain[:1] + "***"
        return f"{local_m}@{domain_m}"
    except Exception:
        return "***"


# ── Vérification ─────────────────────────────────────────────────────────────


class MfaInvalid(Exception): ...
class MfaExpired(Exception): ...
class MfaTooManyAttempts(Exception): ...


def verify(conn, *, scope: str, session_id: str, code: str) -> int:
    """Renvoie user_id si OK, lève une exception sinon.

    Marque la session comme utilisée après succès. Incrémente attempts à chaque
    échec ; au-delà de MAX_ATTEMPTS, lève MfaTooManyAttempts (la session est
    bloquée jusqu'à expiration naturelle).
    """
    if not code or not session_id:
        raise MfaInvalid("Code ou session manquant")

    cur = conn.cursor(dictionary=True)
    cur.execute(
        """SELECT id, user_id, code_hash, expires_at, attempts, used
             FROM mfa_pending
            WHERE session_id=%s AND scope=%s
            LIMIT 1""",
        (session_id, scope),
    )
    row = cur.fetchone()
    if not row:
        cur.close()
        raise MfaInvalid("Session inconnue")

    if row["used"]:
        cur.close()
        raise MfaInvalid("Session déjà utilisée")

    if row["expires_at"] < datetime.utcnow():
        cur.close()
        raise MfaExpired("Code expiré")

    if row["attempts"] >= MAX_ATTEMPTS:
        cur.close()
        raise MfaTooManyAttempts("Trop de tentatives — relancez la connexion")

    if _hash(code) != row["code_hash"]:
        cur2 = conn.cursor()
        cur2.execute("UPDATE mfa_pending SET attempts=attempts+1 WHERE id=%s", (row["id"],))
        conn.commit()
        cur2.close()
        cur.close()
        raise MfaInvalid("Code incorrect")

    cur2 = conn.cursor()
    cur2.execute("UPDATE mfa_pending SET used=1 WHERE id=%s", (row["id"],))
    conn.commit()
    cur2.close()
    cur.close()
    return int(row["user_id"])


# ── Nettoyage ────────────────────────────────────────────────────────────────


def purge_expired(conn) -> int:
    """Supprime les sessions OTP expirées depuis plus d'1 heure (à appeler périodiquement)."""
    cur = conn.cursor()
    cur.execute(
        "DELETE FROM mfa_pending WHERE expires_at < DATE_SUB(NOW(), INTERVAL 1 HOUR)"
    )
    n = cur.rowcount
    conn.commit()
    cur.close()
    return n
