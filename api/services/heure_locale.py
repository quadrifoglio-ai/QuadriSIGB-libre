"""Heure du portail : celle du lecteur et du bibliothécaire, jamais celle du serveur.

Le serveur de bases de données tourne le plus souvent en temps universel. Une
publication programmée à 9 h ou l'ouverture d'une bibliothèque s'entendent à l'heure
légale du réseau, que l'administrateur peut régler dans Portail > Réglages.
"""
from datetime import datetime
from zoneinfo import ZoneInfo

FUSEAU_PAR_DEFAUT = "Europe/Paris"


def maintenant(conn=None) -> datetime:
    """Date et heure locales, sans fuseau : la forme des colonnes DATETIME saisies à l'écran."""
    nom = FUSEAU_PAR_DEFAUT
    if conn is not None:
        cur = conn.cursor()
        cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='portail_fuseau'")
        ligne = cur.fetchone()
        cur.close()
        if ligne and ligne[0]:
            nom = ligne[0]
    try:
        return datetime.now(ZoneInfo(nom)).replace(tzinfo=None, microsecond=0)
    except Exception:
        return datetime.now(ZoneInfo(FUSEAU_PAR_DEFAUT)).replace(tzinfo=None, microsecond=0)
