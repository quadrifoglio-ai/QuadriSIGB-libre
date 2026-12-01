"""
Connecteur Webkiosk (Aesis) — push usagers + SSO réservation de poste.

Protocole : les données usager sont chiffrées RSA (clé publique Webkiosk)
puis encodées base64 pour transmission.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from typing import Optional
from db import get_db
from auth import get_current_user, require_admin_general
import base64
import json

router = APIRouter(prefix="/api/webkiosk", tags=["webkiosk"])


# ── Helpers ──────────────────────────────────────────────────────────────────

def _get_config(conn):
    """Récupère la config Webkiosk depuis parametres_globaux."""
    cur = conn.cursor()
    cur.execute(
        "SELECT cle, valeur FROM parametres_globaux WHERE cle IN "
        "('webkiosk_url', 'webkiosk_public_key')"
    )
    cfg = {r[0]: r[1] for r in cur.fetchall()}
    cur.close()
    return cfg


def _encrypt_rsa(data: dict, public_key_pem: str) -> str:
    """Chiffre un dict JSON avec la clé publique RSA, retourne du base64."""
    from cryptography.hazmat.primitives.asymmetric import padding
    from cryptography.hazmat.primitives import hashes, serialization

    pem_bytes = public_key_pem.encode("utf-8")
    public_key = serialization.load_pem_public_key(pem_bytes)
    plaintext = json.dumps(data, ensure_ascii=False).encode("utf-8")
    ciphertext = public_key.encrypt(
        plaintext,
        padding.PKCS1v15()
    )
    return base64.b64encode(ciphertext).decode("ascii")


def _format_usager(row) -> dict:
    """Formatte un usager pour le push Webkiosk."""
    return {
        "idabon": row[0],       # numero
        "login": row[0],        # numero = login par défaut
        "nom": row[1] or "",
        "prenom": row[2] or "",
        "mail": row[3] or "",
    }


# ── Status ───────────────────────────────────────────────────────────────────

@router.get("/status")
def webkiosk_status(conn=Depends(get_db), _=Depends(get_current_user)):
    """Vérifie si le connecteur Webkiosk est configuré."""
    cfg = _get_config(conn)
    enabled = bool(cfg.get("webkiosk_url")) and bool(cfg.get("webkiosk_public_key"))
    return {
        "enabled": enabled,
        "url_configured": bool(cfg.get("webkiosk_url")),
        "key_configured": bool(cfg.get("webkiosk_public_key")),
        "url": cfg.get("webkiosk_url") or "",
    }


class WebkioskConfigIn(BaseModel):
    webkiosk_url: str
    webkiosk_public_key: Optional[str] = None   # vide = conserver la clé existante


@router.post("/config", summary="Configurer le connecteur Webkiosk",
             description="Enregistre l'URL de l'instance Webkiosk et la clé publique RSA (PEM). "
                         "La clé est validée avant enregistrement. Laisser la clé vide conserve "
                         "celle déjà en place.")
def webkiosk_config(body: WebkioskConfigIn, conn=Depends(get_db), _=Depends(require_admin_general)):
    url = (body.webkiosk_url or "").strip()
    key = (body.webkiosk_public_key or "").strip()
    if not url.startswith(("http://", "https://")):
        raise HTTPException(400, "L'URL de l'instance doit commencer par http:// ou https://")
    cur = conn.cursor()
    cur.execute("INSERT INTO parametres_globaux (cle, valeur) VALUES ('webkiosk_url', %s) "
                "ON DUPLICATE KEY UPDATE valeur=VALUES(valeur)", (url,))
    if key:
        # Valider la clé publique PEM avant enregistrement
        try:
            from cryptography.hazmat.primitives import serialization
            serialization.load_pem_public_key(key.encode("utf-8"))
        except Exception:
            cur.close()
            raise HTTPException(400, "Clé publique invalide : fournissez une clé RSA au format PEM.")
        cur.execute("INSERT INTO parametres_globaux (cle, valeur) VALUES ('webkiosk_public_key', %s) "
                    "ON DUPLICATE KEY UPDATE valeur=VALUES(valeur)", (key,))
    conn.commit()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='webkiosk_public_key'")
    r = cur.fetchone()
    cur.close()
    return {"ok": True, "url_configured": True, "key_configured": bool(r and r[0])}


# ── Push usagers ─────────────────────────────────────────────────────────────

@router.post("/push")
def push_all_users(conn=Depends(get_db), _=Depends(require_admin_general)):
    """Pousse tous les usagers actifs vers Webkiosk (chiffrés RSA)."""
    cfg = _get_config(conn)
    if not cfg.get("webkiosk_url") or not cfg.get("webkiosk_public_key"):
        raise HTTPException(400, "Webkiosk non configuré (URL ou clé publique manquante)")

    cur = conn.cursor()
    cur.execute(
        "SELECT numero, nom, prenom, email FROM usagers WHERE actif=1 ORDER BY numero"
    )
    usagers = [_format_usager(r) for r in cur.fetchall()]
    cur.close()

    payload = _encrypt_rsa({"users": usagers}, cfg["webkiosk_public_key"])
    return {
        "count": len(usagers),
        "encrypted_payload": payload,
        "target_url": cfg["webkiosk_url"] + "/push/all",
    }


@router.post("/push/modified")
def push_modified_users(
    since: str = Query(..., description="Date ISO (YYYY-MM-DD) depuis laquelle chercher les modifs"),
    conn=Depends(get_db),
    _=Depends(require_admin_general),
):
    """Pousse uniquement les usagers modifiés depuis une date."""
    cfg = _get_config(conn)
    if not cfg.get("webkiosk_url") or not cfg.get("webkiosk_public_key"):
        raise HTTPException(400, "Webkiosk non configuré")

    cur = conn.cursor()
    cur.execute(
        "SELECT numero, nom, prenom, email FROM usagers "
        "WHERE actif=1 AND updated_at >= %s ORDER BY numero",
        (since,)
    )
    usagers = [_format_usager(r) for r in cur.fetchall()]
    cur.close()

    payload = _encrypt_rsa({"users": usagers}, cfg["webkiosk_public_key"])
    return {
        "count": len(usagers),
        "encrypted_payload": payload,
        "target_url": cfg["webkiosk_url"] + "/push/modified",
    }


# ── SSO réservation ─────────────────────────────────────────────────────────

@router.get("/sso-link/{usager_id}")
def sso_reservation_link(usager_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    """Génère un lien SSO chiffré pour la réservation de poste Webkiosk."""
    cfg = _get_config(conn)
    if not cfg.get("webkiosk_url") or not cfg.get("webkiosk_public_key"):
        raise HTTPException(400, "Webkiosk non configuré")

    cur = conn.cursor()
    cur.execute("SELECT numero, nom, prenom, email FROM usagers WHERE id=%s", (usager_id,))
    row = cur.fetchone()
    cur.close()
    if not row:
        raise HTTPException(404, "Usager introuvable")

    token = _encrypt_rsa({"login": row[0]}, cfg["webkiosk_public_key"])
    base_url = cfg["webkiosk_url"].rstrip("/")
    return {
        "url": f"{base_url}/reservation?token={token}",
        "usager": {"numero": row[0], "nom": row[1], "prenom": row[2]},
    }
