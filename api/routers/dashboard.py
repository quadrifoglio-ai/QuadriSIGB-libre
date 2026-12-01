"""
Endpoint stats dashboard — agrège les données de toutes les tables.
"""
from fastapi import APIRouter, Depends, Query
from typing import Optional
from datetime import date, timedelta
from db import get_db
from auth import get_current_user

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/stats")
def stats(site_id: Optional[int] = Query(None), conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    today = date.today()
    hier = today - timedelta(days=1)
    dans_30j = today + timedelta(days=30)
    il_y_a_7j = today - timedelta(days=7)

    def q(sql, params=()):
        cur.execute(sql, params)
        return cur.fetchone()[0]

    # ── Filtres site (doivent être définis avant toute requête) ─────────────
    site_filter_pret = " AND site_pret_id=%s" if site_id else ""
    site_filter_ex   = " AND site_id=%s" if site_id else ""
    site_params      = (site_id,) if site_id else ()

    # ── Fonds ────────────────────────────────────────────────────────────────
    nb_notices    = q("SELECT COUNT(*) FROM notices WHERE statut != 'supprime'")
    nb_exemplaires = q(f"SELECT COUNT(*) FROM exemplaires WHERE statut != 'desherbee'{site_filter_ex}", site_params)
    nb_dispo      = q(f"SELECT COUNT(*) FROM exemplaires WHERE statut = 'disponible'{site_filter_ex}", site_params)

    # ── Usagers ──────────────────────────────────────────────────────────────
    nb_usagers    = q("SELECT COUNT(*) FROM usagers WHERE actif = 1")
    expires_bientot = q(
        "SELECT COUNT(*) FROM usagers WHERE actif=1 AND date_expiration BETWEEN %s AND %s",
        (today, dans_30j)
    )
    expires_depasses = q(
        "SELECT COUNT(*) FROM usagers WHERE actif=1 AND date_expiration < %s",
        (today,)
    )

    # ── Circulation aujourd'hui ───────────────────────────────────────────────

    prets_jour    = q(f"SELECT COUNT(*) FROM prets WHERE DATE(date_pret) = %s{site_filter_pret}", (today,) + site_params)
    retours_jour  = q(f"SELECT COUNT(*) FROM prets WHERE DATE(date_retour_effective) = %s{site_filter_pret}", (today,) + site_params)
    prets_en_cours = q(f"SELECT COUNT(*) FROM prets WHERE statut = 'en_cours'{site_filter_pret}", site_params)
    retards       = q(f"SELECT COUNT(*) FROM prets WHERE statut='en_cours' AND date_retour_prevue < %s{site_filter_pret}", (today,) + site_params)

    # ── Activité 7 jours ──────────────────────────────────────────────────────
    cur.execute(f"""
        SELECT DATE(date_pret) as jour, COUNT(*) as nb
        FROM prets WHERE date_pret >= %s{site_filter_pret}
        GROUP BY jour ORDER BY jour
    """, (il_y_a_7j,) + site_params)
    prets_7j = {str(r[0]): r[1] for r in cur.fetchall()}

    cur.execute(f"""
        SELECT DATE(date_retour_effective) as jour, COUNT(*) as nb
        FROM prets WHERE date_retour_effective >= %s AND date_retour_effective IS NOT NULL{site_filter_pret}
        GROUP BY jour ORDER BY jour
    """, (il_y_a_7j,) + site_params)
    retours_7j = {str(r[0]): r[1] for r in cur.fetchall()}

    # Construire la série des 7 derniers jours
    serie_7j = []
    for i in range(7):
        d = str(il_y_a_7j + timedelta(days=i+1))
        serie_7j.append({
            "date": d,
            "prets": prets_7j.get(d, 0),
            "retours": retours_7j.get(d, 0),
        })

    # ── Retards détail (top 5) ────────────────────────────────────────────────
    cur.execute(f"""
        SELECT u.nom, u.prenom, u.numero,
               COALESCE(sz.valeur,'[sans titre]') AS titre,
               p.date_retour_prevue,
               DATEDIFF(%s, p.date_retour_prevue) AS retard_jours
        FROM prets p
        JOIN usagers u ON u.id = p.usager_id
        JOIN exemplaires e ON e.id = p.exemplaire_id
        LEFT JOIN zones z ON z.notice_id = e.notice_id AND z.code='200'
        LEFT JOIN sous_zones sz ON sz.zone_id = z.id AND sz.code='a'
        WHERE p.statut='en_cours' AND p.date_retour_prevue < %s{site_filter_pret}
        ORDER BY retard_jours DESC LIMIT 5
    """, (today, today) + site_params)
    top_retards = [
        {"usager": f"{r[1]} {r[0]}", "numero": r[2], "titre": r[3],
         "date_retour_prevue": str(r[4]), "retard_jours": r[5]}
        for r in cur.fetchall()
    ]

    # ── Expirations proches (top 5) ───────────────────────────────────────────
    cur.execute("""
        SELECT nom, prenom, numero, date_expiration,
               DATEDIFF(date_expiration, %s) AS jours_restants
        FROM usagers
        WHERE actif=1 AND date_expiration BETWEEN %s AND %s
        ORDER BY date_expiration LIMIT 5
    """, (today, today, dans_30j))
    top_expirations = [
        {"nom": f"{r[1]} {r[0]}", "numero": r[2],
         "date_expiration": str(r[3]), "jours_restants": r[4]}
        for r in cur.fetchall()
    ]

    cur.close()
    return {
        "fonds": {"notices": nb_notices, "exemplaires": nb_exemplaires, "disponibles": nb_dispo},
        "usagers": {"total": nb_usagers, "expires_bientot": expires_bientot, "expires_depasses": expires_depasses},
        "circulation": {
            "prets_aujourd_hui": prets_jour,
            "retours_aujourd_hui": retours_jour,
            "en_cours": prets_en_cours,
            "retards": retards,
        },
        "serie_7j": serie_7j,
        "top_retards": top_retards,
        "top_expirations": top_expirations,
    }
