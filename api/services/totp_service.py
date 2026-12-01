"""
MFA forte par TOTP applicatif (RFC 6238).

Second facteur « possession d'un appareil » compatible Google Authenticator,
Microsoft Authenticator et FreeOTP. Vient EN PLUS de l'OTP par mail existant
(services.mfa_service) : lorsqu'un compte a activé le TOTP, celui-ci devient le
second facteur au login, plus fort que l'e-mail.

Choix de conception (recommandations ANSSI) :
    - le secret TOTP est CHIFFRÉ au repos (secret_box / Fernet, clé hors base) ;
      un dump de la base ne révèle aucun secret d'authentification ;
    - enrôlement en deux temps : génération du secret (état « non confirmé »)
      puis confirmation par un premier code valide avant activation ;
    - anti-rejeu : le pas de temps (« timestep ») du dernier code accepté est
      mémorisé ; un code déjà consommé est refusé même dans sa fenêtre de validité ;
    - codes de secours à usage unique, stockés HACHÉS (SHA-256), affichés une
      seule fois, pour la perte d'appareil (attendu par un RSSI) ;
    - fenêtre de tolérance ±1 pas (±30 s) pour absorber la dérive d'horloge.

La lib `qrcode` est optionnelle : si elle est absente, l'enrôlement renvoie
l'URI otpauth:// seule (l'utilisateur la saisit manuellement dans son
application), sans image QR.
"""
from __future__ import annotations

import hashlib
import logging
import secrets
import time
import uuid
from datetime import datetime, timedelta

import pyotp

from secret_box import encrypt as _enc, decrypt as _dec

logger = logging.getLogger(__name__)

ISSUER = "QuadriSIGB"
INTERVAL = 30              # période TOTP en secondes (RFC 6238, valeur standard)
VALID_WINDOW = 1          # tolérance de dérive d'horloge : ±1 pas (±30 s)
NB_CODES_SECOURS = 10     # jeu de codes de secours généré à l'enrôlement
DUREE_SESSION_LOGIN_MIN = 10   # validité d'une session de login en attente de TOTP


# ── QR code (dépendance optionnelle) ─────────────────────────────────────────

def _qr_data_uri(uri: str):
    """Renvoie une image PNG (data URI base64) encodant l'URI otpauth://, ou
    None si la lib `qrcode` n'est pas disponible."""
    try:
        import base64
        import io
        import qrcode
    except Exception:
        return None
    try:
        img = qrcode.make(uri)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        return "data:image/png;base64," + b64
    except Exception as e:
        logger.warning("[totp] génération du QR code échouée : %s", e)
        return None


# ── Primitives TOTP ──────────────────────────────────────────────────────────

def nouveau_secret() -> str:
    """Secret TOTP aléatoire en base32 (compatible authenticators)."""
    return pyotp.random_base32()


def uri_provisioning(secret: str, login: str) -> str:
    """URI otpauth:// à encoder dans le QR code d'enrôlement."""
    return pyotp.totp.TOTP(secret).provisioning_uri(name=login, issuer_name=ISSUER)


def _pas_courant(instant: float | None = None) -> int:
    """Numéro de pas de temps TOTP courant (timestep)."""
    return int((instant if instant is not None else time.time()) // INTERVAL)


def verifier_code(secret: str, code: str, dernier_pas: int | None = None):
    """Vérifie un code TOTP dans la fenêtre ±VALID_WINDOW.

    Renvoie le numéro de pas (timestep) qui a validé le code, ou None si aucun
    ne correspond. Pour l'anti-rejeu, l'appelant refuse un pas déjà consommé :
    si `dernier_pas` est fourni, un pas <= dernier_pas est ignoré.
    """
    if not code or not secret:
        return None
    code = code.strip().replace(" ", "")
    if not code.isdigit():
        return None
    totp = pyotp.totp.TOTP(secret, interval=INTERVAL)
    pas_courant = _pas_courant()
    # On balaie du plus ancien au plus récent pour retenir le premier pas valide.
    for offset in range(-VALID_WINDOW, VALID_WINDOW + 1):
        pas = pas_courant + offset
        if dernier_pas is not None and pas <= dernier_pas:
            continue
        attendu = totp.at(pas * INTERVAL)
        if secrets.compare_digest(attendu, code):
            return pas
    return None


# ── Accès base (état TOTP du compte) ─────────────────────────────────────────

def _lire_etat(conn, user_id: int):
    """Renvoie (totp_actif, secret_chiffre, dernier_pas) ou None si compte absent."""
    cur = conn.cursor()
    cur.execute(
        "SELECT totp_actif, totp_secret_chiffre, totp_dernier_pas "
        "FROM utilisateurs WHERE id=%s",
        (user_id,),
    )
    row = cur.fetchone()
    cur.close()
    if row is None:
        return None
    return (bool(row[0]), row[1], row[2])


def is_totp_active(conn, user_id: int) -> bool:
    """True si le compte a un TOTP confirmé et actif (second facteur fort)."""
    etat = _lire_etat(conn, user_id)
    return bool(etat and etat[0])


def statut(conn, user_id: int) -> dict:
    """État TOTP exposable à l'utilisateur (sans jamais renvoyer le secret)."""
    cur = conn.cursor()
    cur.execute(
        "SELECT totp_actif, totp_confirme_le FROM utilisateurs WHERE id=%s",
        (user_id,),
    )
    row = cur.fetchone()
    cur.close()
    actif = bool(row and row[0])
    confirme_le = row[1] if row else None
    cur = conn.cursor()
    cur.execute(
        "SELECT COUNT(*) FROM mfa_totp_recovery WHERE user_id=%s AND used=0",
        (user_id,),
    )
    restants = cur.fetchone()[0]
    cur.close()
    return {
        "actif": actif,
        "confirme_le": str(confirme_le) if confirme_le else None,
        "codes_secours_restants": int(restants),
    }


# ── Enrôlement ───────────────────────────────────────────────────────────────

def demarrer_enrolement(conn, user_id: int, login: str) -> dict:
    """Génère un secret TOTP, le chiffre et le stocke en état « non confirmé ».

    Renvoie le secret EN CLAIR (uniquement à cet instant, pour l'affichage),
    l'URI otpauth:// et, si `qrcode` est disponible, le QR en data URI PNG.
    Le compteur anti-rejeu est réinitialisé pour ce nouveau secret.
    """
    secret = nouveau_secret()
    uri = uri_provisioning(secret, login)
    cur = conn.cursor()
    cur.execute(
        "UPDATE utilisateurs "
        "SET totp_secret_chiffre=%s, totp_actif=0, totp_confirme_le=NULL, "
        "    totp_dernier_pas=NULL "
        "WHERE id=%s",
        (_enc(secret), user_id),
    )
    conn.commit()
    cur.close()
    return {
        "secret": secret,
        "otpauth_uri": uri,
        "qr_data_uri": _qr_data_uri(uri),
        "emetteur": ISSUER,
    }


def confirmer_enrolement(conn, user_id: int, code: str) -> list[str]:
    """Confirme l'enrôlement si `code` est un TOTP valide pour le secret en attente.

    Active le TOTP (totp_actif=1, totp_confirme_le=now) et génère un jeu de
    codes de secours à usage unique (renvoyés EN CLAIR une seule fois, stockés
    hachés). Lève ValueError si aucun secret en attente ou code invalide.
    """
    etat = _lire_etat(conn, user_id)
    if etat is None:
        raise ValueError("Compte introuvable")
    _, secret_chiffre, _ = etat
    if not secret_chiffre:
        raise ValueError("Aucun enrôlement TOTP en cours — démarrez l'enrôlement d'abord")
    secret = _dec(secret_chiffre)
    pas = verifier_code(secret, code)
    if pas is None:
        raise ValueError("Code TOTP invalide")

    cur = conn.cursor()
    cur.execute(
        "UPDATE utilisateurs "
        "SET totp_actif=1, totp_confirme_le=%s, totp_dernier_pas=%s WHERE id=%s",
        (datetime.utcnow(), pas, user_id),
    )
    conn.commit()
    cur.close()

    return _regenerer_codes_secours(conn, user_id)


def desactiver(conn, user_id: int) -> None:
    """Désactive le TOTP et purge secret + codes de secours du compte."""
    cur = conn.cursor()
    cur.execute(
        "UPDATE utilisateurs "
        "SET totp_actif=0, totp_secret_chiffre=NULL, totp_confirme_le=NULL, "
        "    totp_dernier_pas=NULL "
        "WHERE id=%s",
        (user_id,),
    )
    cur.execute("DELETE FROM mfa_totp_recovery WHERE user_id=%s", (user_id,))
    conn.commit()
    cur.close()


# ── Codes de secours ─────────────────────────────────────────────────────────

def _format_code_secours() -> str:
    """Code de secours lisible : deux groupes base32 de 5 caractères (ex. 3F7QK-9WZ2D)."""
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"  # base32 sans 0/1/O/I ambigus
    part = lambda: "".join(secrets.choice(alphabet) for _ in range(5))
    return f"{part()}-{part()}"


def _hash_secours(code: str) -> str:
    """SHA-256 du code normalisé (majuscules, sans tiret/espace)."""
    norm = code.strip().upper().replace("-", "").replace(" ", "")
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()


def _regenerer_codes_secours(conn, user_id: int) -> list[str]:
    """Remplace les codes de secours du compte par un nouveau jeu. Renvoie les
    codes EN CLAIR (à afficher une seule fois) ; seuls les hachés sont stockés."""
    cur = conn.cursor()
    cur.execute("DELETE FROM mfa_totp_recovery WHERE user_id=%s", (user_id,))
    codes = [_format_code_secours() for _ in range(NB_CODES_SECOURS)]
    for c in codes:
        cur.execute(
            "INSERT INTO mfa_totp_recovery (user_id, code_hash) VALUES (%s, %s)",
            (user_id, _hash_secours(c)),
        )
    conn.commit()
    cur.close()
    return codes


def regenerer_codes_secours(conn, user_id: int) -> list[str]:
    """Régénère un jeu de codes de secours (invalide les anciens). Réservé à un
    compte ayant un TOTP actif."""
    if not is_totp_active(conn, user_id):
        raise ValueError("TOTP non actif pour ce compte")
    return _regenerer_codes_secours(conn, user_id)


def _consommer_code_secours(conn, user_id: int, code: str) -> bool:
    """Consomme un code de secours à usage unique. True si accepté."""
    h = _hash_secours(code)
    cur = conn.cursor()
    cur.execute(
        "SELECT id FROM mfa_totp_recovery WHERE user_id=%s AND code_hash=%s AND used=0 LIMIT 1",
        (user_id, h),
    )
    row = cur.fetchone()
    if not row:
        cur.close()
        return False
    cur.execute(
        "UPDATE mfa_totp_recovery SET used=1, used_at=%s WHERE id=%s",
        (datetime.utcnow(), row[0]),
    )
    conn.commit()
    cur.close()
    return True


# ── Vérification du second facteur au login ──────────────────────────────────

class TotpInvalide(Exception): ...
class TotpRejoue(Exception): ...


def verifier_second_facteur(conn, user_id: int, code: str) -> str:
    """Valide un code au login : d'abord comme TOTP, sinon comme code de secours.

    Renvoie la méthode ayant validé ("totp" ou "secours"). Lève TotpInvalide si
    aucun ne correspond, TotpRejoue si un code TOTP déjà consommé est réutilisé
    (anti-rejeu). En cas de succès TOTP, le pas consommé est mémorisé.
    """
    etat = _lire_etat(conn, user_id)
    if etat is None or not etat[0] or not etat[1]:
        raise TotpInvalide("TOTP non actif pour ce compte")
    _, secret_chiffre, dernier_pas = etat
    secret = _dec(secret_chiffre)

    # 1) Tentative TOTP avec anti-rejeu (refus d'un pas <= dernier consommé).
    pas = verifier_code(secret, code, dernier_pas=dernier_pas)
    if pas is not None:
        cur = conn.cursor()
        cur.execute("UPDATE utilisateurs SET totp_dernier_pas=%s WHERE id=%s", (pas, user_id))
        conn.commit()
        cur.close()
        return "totp"

    # Détection explicite d'un rejeu : le code est valide dans la fenêtre mais
    # correspond à un pas déjà consommé.
    if verifier_code(secret, code, dernier_pas=None) is not None:
        raise TotpRejoue("Code déjà utilisé — attendez le code suivant")

    # 2) Repli : code de secours à usage unique (perte d'appareil).
    if _consommer_code_secours(conn, user_id, code):
        return "secours"

    raise TotpInvalide("Code invalide")


# ── Sessions de login en attente de TOTP ─────────────────────────────────────
# Une fois le mot de passe validé, on émet une session courte qui lie session_id
# -> user_id, sans révéler le compte. /verify-totp l'échange contre un JWT.

def creer_session_login(conn, user_id: int) -> str:
    session_id = uuid.uuid4().hex
    expires = datetime.utcnow() + timedelta(minutes=DUREE_SESSION_LOGIN_MIN)
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO mfa_totp_login (session_id, user_id, expires_at) VALUES (%s, %s, %s)",
        (session_id, user_id, expires),
    )
    conn.commit()
    cur.close()
    return session_id


def resoudre_session_login(conn, session_id: str):
    """Renvoie user_id pour une session valide et non expirée, ou None."""
    if not session_id:
        return None
    cur = conn.cursor()
    cur.execute(
        "SELECT user_id, expires_at FROM mfa_totp_login WHERE session_id=%s",
        (session_id,),
    )
    row = cur.fetchone()
    cur.close()
    if not row:
        return None
    if row[1] < datetime.utcnow():
        return None
    return int(row[0])


def compter_essai_session(conn, session_id: str) -> int:
    """Ajoute un échec à la session et rend le total."""
    cur = conn.cursor()
    cur.execute("UPDATE mfa_totp_login SET essais=essais+1 WHERE session_id=%s", (session_id,))
    cur.execute("SELECT essais FROM mfa_totp_login WHERE session_id=%s", (session_id,))
    ligne = cur.fetchone()
    conn.commit()
    cur.close()
    return int(ligne[0]) if ligne else 0


def consommer_session_login(conn, session_id: str) -> None:
    cur = conn.cursor()
    cur.execute("DELETE FROM mfa_totp_login WHERE session_id=%s", (session_id,))
    conn.commit()
    cur.close()


def purge_sessions_login(conn) -> int:
    """Supprime les sessions de login TOTP expirées (à appeler périodiquement)."""
    cur = conn.cursor()
    cur.execute("DELETE FROM mfa_totp_login WHERE expires_at < UTC_TIMESTAMP()")
    n = cur.rowcount
    conn.commit()
    cur.close()
    return n
