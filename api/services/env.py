"""
Environnement applicatif (prod / preprod).

QSIGB_ENV doit être posé explicitement par l'opérateur au déploiement :
- 'prod'    : envois sortants réels (SMTP, webhooks, connecteurs tiers)
- 'preprod' : kill switch outbound, bandeau UI, données issues d'un clone prod

Défaut = 'prod' pour ne pas casser un déploiement existant, mais main.py
émet un WARNING au boot si la variable n'est pas explicitement positionnée,
de façon à forcer la mise en conformité.
"""

from __future__ import annotations
import os

_VALID = ("prod", "preprod")


def current_env() -> str:
    val = (os.getenv("QSIGB_ENV") or "").strip().lower()
    return val if val in _VALID else "prod"


def is_preprod() -> bool:
    return current_env() == "preprod"


def is_prod() -> bool:
    return current_env() == "prod"


def env_is_explicit() -> bool:
    return (os.getenv("QSIGB_ENV") or "").strip().lower() in _VALID
