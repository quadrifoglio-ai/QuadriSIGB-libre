"""Réglages du regroupement par œuvre : lecture, écriture, mise en cache.

Les règles de rapprochement des éditions étaient autrefois écrites dans le code.
Elles sont désormais tenues dans les paramètres globaux, sous la clé
``regroupement_oeuvres``, et administrées depuis un écran. Ce module fait le lien
entre la table et le calcul de la clé, qui reste dans ``services.work_key``.

L'indexation appelle ces règles pour chaque notice traitée : elles sont donc
gardées en mémoire pendant une minute, et le cache est vidé aussitôt qu'un
réglage change, pour qu'un enregistrement se voie sans attendre.
"""
import json
import logging
import threading
import time

from services.work_key import REGLES_DEFAUT, normaliser_regles

logger = logging.getLogger(__name__)

CLE_PARAMETRE = "regroupement_oeuvres"
DUREE_CACHE_S = 60

_verrou = threading.Lock()
_cache: dict = {"regles": None, "horodatage": 0.0}


def _lire_en_base(conn) -> dict:
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle=%s", (CLE_PARAMETRE,))
    ligne = cur.fetchone()
    cur.close()
    if not ligne or not ligne[0]:
        return dict(REGLES_DEFAUT)
    try:
        return normaliser_regles(json.loads(ligne[0]))
    except Exception:
        logger.warning("[regroupement] réglage illisible, retour aux règles par défaut")
        return dict(REGLES_DEFAUT)


def charger(conn) -> dict:
    """Règles enregistrées, complétées par les valeurs par défaut."""
    regles = _lire_en_base(conn)
    with _verrou:
        _cache["regles"] = regles
        _cache["horodatage"] = time.time()
    return regles


def enregistrer(conn, brut: dict) -> dict:
    """Écrit les règles et rend celles qui font désormais foi."""
    regles = normaliser_regles(brut)
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO parametres_globaux (cle, valeur, description) VALUES (%s,%s,%s) "
        "ON DUPLICATE KEY UPDATE valeur=VALUES(valeur), updated_at=NOW()",
        (CLE_PARAMETRE, json.dumps(regles, ensure_ascii=False),
         "Règles de regroupement des éditions sous une même œuvre"))
    conn.commit()
    cur.close()
    vider_cache()
    with _verrou:
        _cache["regles"] = regles
        _cache["horodatage"] = time.time()
    return regles


def vider_cache():
    with _verrou:
        _cache["regles"] = None
        _cache["horodatage"] = 0.0


def regles_courantes() -> dict:
    """Règles applicables, sans exiger de connexion de la part de l'appelant.

    L'indexation d'une notice n'a pas toujours de connexion sous la main ; le
    module en ouvre une lui-même et garde le résultat. Si la base est
    injoignable, les règles par défaut s'appliquent plutôt que d'interrompre une
    indexation.
    """
    with _verrou:
        if _cache["regles"] is not None and (time.time() - _cache["horodatage"]) < DUREE_CACHE_S:
            return _cache["regles"]
    try:
        from db import get_db_connection
        conn = get_db_connection()
        try:
            return charger(conn)
        finally:
            conn.close()
    except Exception:
        return dict(REGLES_DEFAUT)


def provenances_du_catalogue(conn, limite: int = 100) -> list:
    """Agences de catalogage rencontrées en 801$b, avec le nombre de notices.

    L'écran de réglage en a besoin : demander à un bibliothécaire de saisir à la
    main le nom exact d'une agence de catalogage, c'est lui demander de deviner
    ce que ses imports ont écrit.
    """
    cur = conn.cursor()
    cur.execute("""
        SELECT sz.valeur AS agence, COUNT(DISTINCT z.notice_id) AS notices
        FROM zones z
        JOIN sous_zones sz ON sz.zone_id = z.id
        JOIN notices n ON n.id = z.notice_id
        WHERE z.code = '801' AND sz.code = 'b'
          AND sz.valeur IS NOT NULL AND sz.valeur <> ''
          AND n.statut <> 'supprime'
        GROUP BY sz.valeur
        ORDER BY notices DESC
        LIMIT %s
    """, (limite,))
    lignes = [{"agence": r[0], "notices": int(r[1])} for r in cur.fetchall()]
    cur.close()
    return lignes


def types_de_document(conn) -> list:
    """Valeurs possibles de ``notices.type_doc``, prises dans le schéma lui-même."""
    cur = conn.cursor()
    cur.execute("""
        SELECT COLUMN_TYPE FROM information_schema.columns
        WHERE table_schema = DATABASE() AND table_name = 'notices'
          AND column_name = 'type_doc'
    """)
    ligne = cur.fetchone()
    cur.close()
    if not ligne or not ligne[0]:
        return []
    brut = ligne[0]
    if isinstance(brut, (bytes, bytearray)):
        brut = brut.decode("utf-8", "replace")
    interieur = brut[brut.find("(") + 1: brut.rfind(")")]
    return [valeur.strip().strip("'") for valeur in interieur.split(",") if valeur.strip()]
