"""Absences constatées au récolement : le statut posé garde la mémoire du précédent.

Un document retrouvé, en rayon ou au retour d'un prêt, regagne seul son statut d'avant.
"""
from __future__ import annotations

from typing import Optional


def lever_absence(conn, exemplaire_id: int, origine: str) -> Optional[str]:
    """Lève l'absence ouverte de l'exemplaire et rend le statut restitué, ou None."""
    cur = conn.cursor()
    cur.execute("SELECT id, statut_precedent FROM recolement_absences "
                "WHERE exemplaire_id=%s AND date_levee IS NULL ORDER BY id DESC LIMIT 1", (exemplaire_id,))
    ligne = cur.fetchone()
    if not ligne:
        cur.close()
        return None
    cur.execute("UPDATE recolement_absences SET date_levee=NOW(), levee_par=%s "
                "WHERE exemplaire_id=%s AND date_levee IS NULL", (origine, exemplaire_id))
    cur.execute("UPDATE exemplaires SET statut=%s, date_dernier_vu=CURDATE() WHERE id=%s", (ligne[1], exemplaire_id))
    conn.commit()
    cur.close()
    return ligne[1]
