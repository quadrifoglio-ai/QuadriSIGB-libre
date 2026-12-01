"""
Envoi d'une notice ou d'une liste de notices par courriel.

Construit un corps de message lisible à partir des notices (titre, auteur, ISBD,
lien permanent vers le catalogue public) et délègue l'expédition au service de
notification existant (SMTP paramétré au déploiement).
"""
import os
from typing import List, Optional

from isbd import format_isbd
from services.notification_service import send_email


def _sz(zones: list, code: str, sz_code: str) -> Optional[str]:
    for z in zones or []:
        if z.get("code") == code:
            for sz in z.get("sous_zones", []):
                if sz.get("code") == sz_code:
                    return sz.get("valeur")
    return None


def _nom_bib(conn) -> str:
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='nom_bibliotheque'")
    r = cur.fetchone()
    cur.close()
    return (r[0] if r and r[0] else "La bibliothèque")


def _base_url(conn) -> str:
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='url_publique'")
    r = cur.fetchone()
    cur.close()
    if r and r[0]:
        return r[0].rstrip("/")
    return os.getenv("PUBLIC_BASE_URL", "").rstrip("/")


def notice_bloc(notice: dict, base_url: str = "") -> str:
    """Bloc texte décrivant une notice (titre, auteur, ISBD, lien)."""
    zones = notice.get("zones", [])
    titre = _sz(zones, "200", "a") or "Sans titre"
    auteur = _sz(zones, "700", "a") or _sz(zones, "701", "a") or ""
    isbd, _ = format_isbd(zones)
    lignes = [titre + (f" / {auteur}" if auteur else "")]
    if isbd and isbd.strip() and isbd.strip() != titre:
        lignes.append(isbd.strip())
    if base_url:
        lignes.append(f"{base_url}/catalogue/notice/{notice['id']}")
    return "\n".join(lignes)


def build_corps(notices: List[dict], conn, message_perso: str = "") -> str:
    base_url = _base_url(conn)
    nom = _nom_bib(conn)
    parts = []
    if message_perso:
        parts.append(message_perso.strip())
        parts.append("")
    if len(notices) == 1:
        parts.append("Une notice vous est transmise depuis le catalogue de " + nom + " :")
    else:
        parts.append(f"{len(notices)} notices vous sont transmises depuis le catalogue de " + nom + " :")
    parts.append("")
    for i, n in enumerate(notices, 1):
        prefix = f"{i}. " if len(notices) > 1 else ""
        parts.append(prefix + notice_bloc(n, base_url).replace("\n", "\n   " if len(notices) > 1 else "\n"))
        parts.append("")
    parts.append("--")
    parts.append(nom)
    return "\n".join(parts)


def envoyer_notices(conn, notices: List[dict], destinataire: str,
                    message_perso: str = "") -> dict:
    """Construit et envoie le courriel. Retourne {ok, erreur?}."""
    if not notices:
        return {"ok": False, "erreur": "Aucune notice à envoyer."}
    nom = _nom_bib(conn)
    if len(notices) == 1:
        titre = _sz(notices[0].get("zones", []), "200", "a") or "Notice"
        sujet = f"[{nom}] {titre}"
    else:
        sujet = f"[{nom}] Sélection de {len(notices)} notices"
    corps = build_corps(notices, conn, message_perso)
    erreur = send_email(destinataire, sujet, corps)
    if erreur:
        return {"ok": False, "erreur": erreur}
    return {"ok": True, "destinataire": destinataire, "nb": len(notices)}
