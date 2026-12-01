"""Complétion d'adresse — l'appel part du serveur, jamais du navigateur.

Quand un lecteur saisit son adresse, chaque frappe déclenchait jusqu'ici une
requête depuis son navigateur vers le service de normalisation. Ce service voyait
donc l'adresse du lecteur, son navigateur et son adresse réseau, sans que ni le
lecteur ni la bibliothèque l'aient demandé.

Le serveur de l'établissement fait désormais l'appel à sa place : le service de
normalisation ne voit plus qu'une machine, celle de la bibliothèque, et le
navigateur du lecteur ne joint que le domaine du catalogue.

Deux réglages :
    adresse_completion_active : « 0 » coupe la fonction ; la saisie reste
        possible, simplement sans proposition. Défaut : active.
    adresse_completion_url    : le service interrogé. Une collectivité qui héberge
        son propre service de normalisation le renseigne ici.
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

CLE_ACTIVE = "adresse_completion_active"
CLE_URL = "adresse_completion_url"

# Base Adresse Nationale, service public français.
URL_DEFAUT = "https://api-adresse.data.gouv.fr/search/"

DELAI_MAX_SECONDES = 4.0
LIMITE_MAX = 10


def _parametre(conn, cle: str, defaut: str) -> str:
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle=%s", (cle,))
    ligne = cur.fetchone()
    cur.close()
    if not ligne or ligne[0] is None or str(ligne[0]).strip() == "":
        return defaut
    return str(ligne[0]).strip()


def est_active(conn) -> bool:
    """La bibliothèque autorise-t-elle encore la proposition d'adresses ?"""
    return _parametre(conn, CLE_ACTIVE, "1") != "0"


def completer(conn, requete: str, limite: int = 5,
              type_adresse: str | None = None) -> list[dict]:
    """Renvoie des adresses normalisées pour la saisie en cours.

    Ne lève jamais : une complétion qui échoue ne doit pas empêcher un agent
    d'enregistrer un lecteur, ni un lecteur de corriger son adresse. En cas
    d'échec, la liste est vide et la saisie libre reste possible.
    """
    requete = (requete or "").strip()
    if len(requete) < 3 or not est_active(conn):
        return []

    limite = max(1, min(int(limite or 5), LIMITE_MAX))
    parametres = {"q": requete, "limit": limite}
    if type_adresse:
        parametres["type"] = type_adresse

    try:
        import httpx
        reponse = httpx.get(_parametre(conn, CLE_URL, URL_DEFAUT),
                            params=parametres, timeout=DELAI_MAX_SECONDES)
        reponse.raise_for_status()
        traits = reponse.json().get("features", []) or []
    except Exception:
        logger.warning("Complétion d'adresse indisponible", exc_info=True)
        return []

    resultats: list[dict] = []
    for trait in traits:
        p = (trait or {}).get("properties") or {}
        etiquette = p.get("label") or p.get("name") or ""
        if not etiquette:
            continue
        resultats.append({
            "label": etiquette,
            "adresse": p.get("name") or etiquette,
            "code_postal": p.get("postcode") or "",
            "ville": p.get("city") or "",
        })
    return resultats
