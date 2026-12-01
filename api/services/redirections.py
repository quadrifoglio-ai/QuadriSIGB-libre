"""Cibles admises pour les redirections de déconnexion.

Une adresse locale passe. Une adresse absolue passe si son origine figure dans la liste :
PUBLIC_BASE_URL, QSIGB_ORIGINES et le réglage deconnexion_origines_admises.
"""
import os
from typing import Iterable, Optional
from urllib.parse import urlsplit


def origine(adresse: str) -> Optional[str]:
    """Rend schéma://hôte[:port] d'une adresse http ou https sans identifiant, sinon None."""
    try:
        parties = urlsplit((adresse or "").strip())
        port = parties.port
    except ValueError:
        return None
    if parties.scheme.lower() not in ("http", "https") or not parties.hostname or parties.username or parties.password:
        return None
    suffixe = f":{port}" if port else ""
    return f"{parties.scheme.lower()}://{parties.hostname.lower()}{suffixe}"


def origines_declarees(conn) -> set:
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='deconnexion_origines_admises'")
    ligne = cur.fetchone()
    cur.close()
    brutes = [os.getenv("PUBLIC_BASE_URL", "")] + os.getenv("QSIGB_ORIGINES", "").split(",") + (ligne[0] if ligne and ligne[0] else "").split(",")
    return {o for o in map(origine, brutes) if o}


def cible_admise(cible: str, origines: Iterable[str]) -> bool:
    if not cible or "\\" in cible or any(ord(c) < 32 or ord(c) == 127 for c in cible):
        return False
    if cible.startswith("/"):
        return not cible.startswith("//")
    candidate = origine(cible)
    return bool(candidate and candidate in set(origines))
