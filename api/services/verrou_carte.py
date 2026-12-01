"""Verrou du code du lecteur, à la charge de la carte.

Une table à part garde les échecs : la fiche du lecteur ne change pas à chaque essai d'un tiers,
et le compte survit à un changement d'adresse réseau. La bibliothèque règle le seuil et la durée
à l'écran ; un seuil de 0 retire le verrou.
"""
from fastapi import HTTPException

SEUIL_DEFAUT = 10
MINUTES_DEFAUT = 15


def _entier(valeur, defaut: int) -> int:
    try:
        return max(0, int(str(valeur).strip()))
    except (TypeError, ValueError):
        return defaut


def reglages(conn) -> tuple:
    cur = conn.cursor()
    cur.execute("SELECT cle, valeur FROM parametres_globaux WHERE cle IN ('lecteur_verrou_seuil','lecteur_verrou_minutes')")
    valeurs = dict(cur.fetchall())
    cur.close()
    return _entier(valeurs.get("lecteur_verrou_seuil"), SEUIL_DEFAUT), _entier(valeurs.get("lecteur_verrou_minutes"), MINUTES_DEFAUT)


def verrouillee(conn, lecteur_id: int) -> bool:
    if not reglages(conn)[0]:
        return False
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM cartes_verrou WHERE lecteur_id=%s AND verrou_jusqu_a > NOW()", (lecteur_id,))
    ligne = cur.fetchone()
    cur.close()
    return bool(ligne)


def refuser_si_verrouillee(conn, lecteur_id: int) -> None:
    """Le refus précède le contrôle du code : il ne distingue plus le bon code du mauvais."""
    if verrouillee(conn, lecteur_id):
        raise HTTPException(429, "Cette carte est temporairement verrouillée après plusieurs essais. "
                                 "Réessayez plus tard, réinitialisez votre mot de passe ou adressez-vous à l'accueil.")


def noter_echec(conn, lecteur_id: int) -> None:
    seuil, minutes = reglages(conn)
    if not seuil:
        return
    cur = conn.cursor()
    cur.execute("INSERT INTO cartes_verrou (lecteur_id, echecs) VALUES (%s,1) ON DUPLICATE KEY UPDATE echecs=echecs+1", (lecteur_id,))
    cur.execute("SELECT echecs FROM cartes_verrou WHERE lecteur_id=%s", (lecteur_id,))
    if cur.fetchone()[0] >= seuil:
        cur.execute("UPDATE cartes_verrou SET echecs=0, verrou_jusqu_a=NOW() + INTERVAL %s MINUTE WHERE lecteur_id=%s", (minutes, lecteur_id))
    conn.commit()
    cur.close()


def noter_succes(conn, lecteur_id: int) -> None:
    cur = conn.cursor()
    cur.execute("UPDATE cartes_verrou SET echecs=0, verrou_jusqu_a=NULL WHERE lecteur_id=%s", (lecteur_id,))
    conn.commit()
    cur.close()
