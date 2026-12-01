"""
Pilotage de la préproduction (côté admin métier).

Affiche l'URL et l'état du dernier clone, expose un bouton « rafraîchir
maintenant » qui dépose un fichier-trigger lu chaque minute par
clone_trigger_watcher.sh côté hôte. Le clonage lui-même n'a pas lieu dans
le container.

L'URL préprod est posée par l'éditeur en variable d'environnement (PREPROD_URL)
et n'est pas modifiable depuis l'UI — sécurité (cible d'un dump SQL).
"""

from __future__ import annotations
import os
import json
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException

from auth import require_admin_general

router = APIRouter(prefix="/api/admin/preprod", tags=["admin-preprod"])

STATE_DIR = Path("/app/preprod_state")
TRIGGER = STATE_DIR / "refresh_request"
RUNNING = STATE_DIR / "clone_running"
LAST_AT = STATE_DIR / "last_clone_at"
LAST_RESULT = STATE_DIR / "last_clone_result"


def _read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return None
    except Exception:
        return None


@router.get("/status")
def get_status(user=Depends(require_admin_general)):
    """État de la préprod : URL, dernier clone, clone en cours, dernier résultat."""
    last_result_raw = _read_text(LAST_RESULT)
    last_result = None
    if last_result_raw:
        try:
            last_result = json.loads(last_result_raw)
        except Exception:
            last_result = {"raw": last_result_raw[:500]}

    return {
        "preprod_url": os.getenv("PREPROD_URL") or None,
        "last_clone_at": _read_text(LAST_AT),
        "clone_in_progress": RUNNING.exists(),
        "trigger_pending": TRIGGER.exists(),
        "last_result": last_result,
    }


@router.post("/refresh")
def request_refresh(user=Depends(require_admin_general)):
    """
    Dépose une demande de rafraîchissement. Le watcher hôte la consomme
    dans la minute. Refuse si un clone tourne déjà ou si une demande
    est déjà en attente.
    """
    if not STATE_DIR.exists():
        raise HTTPException(
            status_code=503,
            detail="État préprod indisponible — vérifier que le volume preprod_state est monté"
        )

    if RUNNING.exists():
        raise HTTPException(status_code=409, detail="Un clonage est déjà en cours")
    if TRIGGER.exists():
        raise HTTPException(status_code=409, detail="Une demande est déjà en attente")

    login = (user or {}).get("login", "admin") if isinstance(user, dict) else "admin"
    TRIGGER.write_text(f"admin:{login}", encoding="utf-8")
    return {"status": "queued", "message": "Demande enregistrée, exécution dans la minute"}
