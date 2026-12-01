"""
Prêt secouru — synchronisation offline.
Fournit les données nécessaires au fonctionnement hors-ligne du poste de prêt.
"""
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, Query
from typing import Optional
from db import get_db
from auth import get_current_user

router = APIRouter(prefix="/api/offline", tags=["offline"])


@router.get("/ping")
def ping():
    """Vérification de connectivité (sans auth)."""
    return {"ok": True}


def _serialize_value(v):
    """Convertit dates/datetimes en chaînes ISO, laisse le reste tel quel."""
    if v is None:
        return None
    if isinstance(v, datetime):
        return v.isoformat()
    if hasattr(v, 'isoformat'):  # date
        return str(v)
    return v


def _rows_to_dicts(cursor) -> list[dict]:
    cols = [d[0] for d in cursor.description]
    return [
        {col: _serialize_value(val) for col, val in zip(cols, row)}
        for row in cursor.fetchall()
    ]


@router.get("/sync-data")
def sync_data(
    since: Optional[str] = Query(None, description="ISO datetime — delta depuis cette date"),
    conn=Depends(get_db),
    user=Depends(get_current_user),
):
    """Retourne le jeu de données complet (ou delta) pour le mode hors-ligne."""
    cur = conn.cursor()
    now = datetime.now(timezone.utc)

    since_dt = None
    if since:
        try:
            since_dt = datetime.fromisoformat(since)
        except ValueError:
            pass

    # --- usagers ---
    usagers_sql = """
        SELECT id, numero, nom, prenom, type_usager, actif,
               date_expiration, type_abonnement_id, solde_portefeuille, site_id
        FROM usagers
        WHERE actif = 1
           OR date_expiration >= DATE_SUB(CURDATE(), INTERVAL 30 DAY)
    """
    usagers_params: list = []
    if since_dt:
        usagers_sql += " AND updated_at > %s"
        usagers_params.append(since_dt)
    cur.execute(usagers_sql, usagers_params)
    usagers = _rows_to_dicts(cur)

    # --- exemplaires (avec titre via sous-zones 200$a) ---
    exemplaires_sql = """
        SELECT e.id, e.code_barres, e.notice_id, e.statut, e.pret_possible, e.reservable,
               e.cote, e.localisation, e.type_doc, e.site_id,
               (SELECT GROUP_CONCAT(sz.valeur)
                FROM zones z
                JOIN sous_zones sz ON sz.zone_id = z.id
                WHERE z.notice_id = e.notice_id
                  AND z.code = '200' AND sz.code = 'a'
                LIMIT 1) AS titre
        FROM exemplaires e
    """
    exemplaires_params: list = []
    if since_dt:
        exemplaires_sql += " WHERE e.updated_at > %s"
        exemplaires_params.append(since_dt)
    cur.execute(exemplaires_sql, exemplaires_params)
    exemplaires = _rows_to_dicts(cur)

    # --- prêts en cours (toujours complet) ---
    cur.execute("""
        SELECT p.id, p.exemplaire_id, p.usager_id, p.date_pret,
               p.date_retour_prevue, p.statut, p.nb_prolongations,
               p.site_pret_id, e.code_barres, e.cote, e.type_doc
        FROM prets p
        JOIN exemplaires e ON e.id = p.exemplaire_id
        WHERE p.statut = 'en_cours'
    """)
    prets_en_cours = _rows_to_dicts(cur)

    # --- règles de circulation (toujours complet) ---
    cur.execute("SELECT * FROM regles_circulation")
    regles_circulation = _rows_to_dicts(cur)

    # --- types d'abonnement actifs (toujours complet) ---
    cur.execute("SELECT * FROM types_abonnement WHERE actif = 1")
    types_abonnement = _rows_to_dicts(cur)

    # --- paramètres mode secouru ---
    cur.execute(
        "SELECT valeur FROM parametres_globaux WHERE cle = 'pret_secouru_retour'"
    )
    row = cur.fetchone()
    pret_secouru_retour = row[0] == '1' if row else False

    cur.close()

    return {
        "timestamp": now.isoformat(),
        "usagers": usagers,
        "exemplaires": exemplaires,
        "prets_en_cours": prets_en_cours,
        "regles_circulation": regles_circulation,
        "types_abonnement": types_abonnement,
        "params": {
            "pret_secouru_retour": pret_secouru_retour,
        },
    }
