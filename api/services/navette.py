"""Navette : lieu de retour imposé, mise en route d'un document, arrivée sans validation manuelle.

Le réseau règle ces comportements à l'écran des règles de circulation. Un document dont le type
ne circule pas par la navette se rend à son lieu imposé et y reste, réservation comprise.
"""
from typing import Optional


def _reglage(cur, cle: str, defaut: str = "") -> str:
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle=%s", (cle,))
    ligne = cur.fetchone()
    if not ligne:
        return defaut
    valeur = ligne["valeur"] if isinstance(ligne, dict) else ligne[0]
    return defaut if valeur is None else valeur


def retour_impose(conn, type_doc: Optional[str]) -> Optional[dict]:
    """Règle active pour ce type de document, ou None."""
    if not type_doc:
        return None
    cur = conn.cursor(dictionary=True)
    cur.execute("""SELECT r.site_id, r.hors_navette, s.nom AS site_nom FROM retours_imposes r
                   JOIN sites s ON s.id=r.site_id WHERE r.type_doc=%s AND r.actif=1""", (type_doc,))
    ligne = cur.fetchone()
    cur.close()
    return ligne


def reglages_arrivee(conn) -> dict:
    cur = conn.cursor()
    actif = _reglage(cur, "transit_arrivee_automatique", "0") == "1"
    try:
        delai = max(0, int(_reglage(cur, "transit_arrivee_delai_heures", "24")))
    except ValueError:
        delai = 24
    cur.close()
    return {"automatique": actif, "delai_heures": delai}


def arrivees_echues(conn) -> list:
    """Clôt les transits dont la route est finie, si le réglage le demande. Rend ceux qu'il a clos."""
    reglages = reglages_arrivee(conn)
    if not reglages["automatique"]:
        return []
    cur = conn.cursor()
    cur.execute("SELECT id FROM transits WHERE statut='en_cours' AND created_at <= NOW() - INTERVAL %s HOUR ORDER BY id",
                (reglages["delai_heures"],))
    identifiants = [ligne[0] for ligne in cur.fetchall()]
    cur.close()
    from routers.transit_router import _recevoir_transit
    return [_recevoir_transit(identifiant, None, conn) for identifiant in identifiants]
