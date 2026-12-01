"""
Rapport mensuel — données d'activité agrégées pour un mois donné.
Sert de source de données pour la page frontend de dataviz.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from db import get_db
from auth import get_current_user
from datetime import date

router = APIRouter(prefix="/api/rapport-mensuel", tags=["rapport-mensuel"])


def _compute_mois(conn, annee: int, mois: int, site_id: int = None):
    """Calcule toutes les métriques d'activité pour un mois donné."""
    cur = conn.cursor(dictionary=True)
    debut = f"{annee}-{mois:02d}-01"
    if mois == 12:
        fin = f"{annee + 1}-01-01"
    else:
        fin = f"{annee}-{mois + 1:02d}-01"

    sv = [site_id] if site_id else []
    sp = "AND p.site_pret_id = %s" if site_id else ""
    su = "AND u.site_id = %s" if site_id else ""

    result = {}

    # ── Prêts ────────────────────────────────────────────────────────────────
    cur.execute(f"SELECT COUNT(*) AS c FROM prets p WHERE p.date_pret >= %s AND p.date_pret < %s {sp}", [debut, fin] + sv)
    result["prets"] = cur.fetchone()["c"]

    cur.execute(f"SELECT COUNT(*) AS c FROM prets p WHERE p.date_retour_effective >= %s AND p.date_retour_effective < %s {sp}", [debut, fin] + sv)
    result["retours"] = cur.fetchone()["c"]

    cur.execute(f"SELECT COUNT(*) AS c FROM prets p WHERE p.date_pret >= %s AND p.date_pret < %s AND p.sur_place = 1 {sp}", [debut, fin] + sv)
    result["consultations_sur_place"] = cur.fetchone()["c"]

    # Prêts par type de doc
    cur.execute(f"""
        SELECT COALESCE(e.type_doc, 'autre') AS type_doc, COUNT(*) AS c
        FROM prets p JOIN exemplaires e ON e.id=p.exemplaire_id
        WHERE p.date_pret >= %s AND p.date_pret < %s {sp}
        GROUP BY e.type_doc ORDER BY c DESC
    """, [debut, fin] + sv)
    result["prets_par_type"] = [{"type_doc": r["type_doc"], "valeur": r["c"]} for r in cur.fetchall()]

    # Prêts par jour du mois (courbe)
    cur.execute(f"""
        SELECT DAY(p.date_pret) AS jour, COUNT(*) AS c
        FROM prets p WHERE p.date_pret >= %s AND p.date_pret < %s {sp}
        GROUP BY DAY(p.date_pret) ORDER BY jour
    """, [debut, fin] + sv)
    result["prets_par_jour"] = [{"jour": r["jour"], "valeur": r["c"]} for r in cur.fetchall()]

    # ── Usagers ──────────────────────────────────────────────────────────────
    cur.execute(f"SELECT COUNT(*) AS c FROM usagers u WHERE u.date_inscription >= %s AND u.date_inscription < %s {su}", [debut, fin] + sv)
    result["inscriptions"] = cur.fetchone()["c"]

    cur.execute(f"SELECT COUNT(DISTINCT p.usager_id) AS c FROM prets p WHERE p.date_pret >= %s AND p.date_pret < %s {sp}", [debut, fin] + sv)
    result["emprunteurs_actifs"] = cur.fetchone()["c"]

    # Inscriptions par tranche d'âge
    cur.execute(f"""
        SELECT CASE
            WHEN u.date_naissance IS NULL THEN 'Inconnu'
            WHEN TIMESTAMPDIFF(YEAR, u.date_naissance, %s) < 15 THEN '0-14 ans'
            WHEN TIMESTAMPDIFF(YEAR, u.date_naissance, %s) < 65 THEN '15-64 ans'
            ELSE '65+ ans' END AS tranche, COUNT(*) AS c
        FROM usagers u WHERE u.date_inscription >= %s AND u.date_inscription < %s {su}
        GROUP BY tranche ORDER BY tranche
    """, [debut, debut, debut, fin] + sv)
    result["inscriptions_par_age"] = [{"tranche": r["tranche"], "valeur": r["c"]} for r in cur.fetchall()]

    # ── Collections ──────────────────────────────────────────────────────────
    se = "AND e.site_id = %s" if site_id else ""
    cur.execute(f"SELECT COUNT(*) AS c FROM exemplaires e WHERE e.date_acquisition >= %s AND e.date_acquisition < %s {se}", [debut, fin] + sv)
    result["acquisitions"] = cur.fetchone()["c"]

    cur.execute(f"SELECT COALESCE(SUM(e.prix), 0) AS total FROM exemplaires e WHERE e.date_acquisition >= %s AND e.date_acquisition < %s {se}", [debut, fin] + sv)
    result["acquisitions_montant"] = round(cur.fetchone()["total"], 2)

    # ── Réservations ─────────────────────────────────────────────────────────
    cur.execute(f"SELECT COUNT(*) AS c FROM reservations r WHERE r.date_reservation >= %s AND r.date_reservation < %s", [debut, fin])
    result["reservations"] = cur.fetchone()["c"]

    # ── Retards & amendes ────────────────────────────────────────────────────
    cur.execute(f"SELECT COUNT(*) AS c FROM prets p WHERE p.statut='en_cours' AND p.date_retour_prevue < %s {sp}", [debut] + sv)
    result["retards_en_cours"] = cur.fetchone()["c"]

    cur.execute(f"SELECT COALESCE(SUM(a.montant), 0) AS total, COUNT(*) AS nb FROM amendes a WHERE a.created_at >= %s AND a.created_at < %s", [debut, fin])
    row = cur.fetchone()
    result["amendes_montant"] = round(row["total"], 2)
    result["amendes_nombre"] = row["nb"]

    # ── Top 10 documents les plus prêtés ──────────────────────────────────────
    cur.execute(f"""
        SELECT e.notice_id,
               (SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id
                WHERE z.notice_id=e.notice_id AND z.code='200' AND sz.code='a' LIMIT 1) AS titre,
               COUNT(*) AS nb_prets
        FROM prets p JOIN exemplaires e ON e.id=p.exemplaire_id
        WHERE p.date_pret >= %s AND p.date_pret < %s {sp}
        GROUP BY e.notice_id ORDER BY nb_prets DESC LIMIT 10
    """, [debut, fin] + sv)
    result["top_documents"] = [{"titre": r["titre"] or f"Notice #{r['notice_id']}", "nb_prets": r["nb_prets"]} for r in cur.fetchall()]

    # ── Top 10 emprunteurs ────────────────────────────────────────────────────
    cur.execute(f"""
        SELECT u.id, CONCAT(COALESCE(u.prenom,''), ' ', u.nom) AS nom, u.numero, COUNT(*) AS nb_prets
        FROM prets p JOIN usagers u ON u.id=p.usager_id
        WHERE p.date_pret >= %s AND p.date_pret < %s {sp}
        GROUP BY u.id ORDER BY nb_prets DESC LIMIT 10
    """, [debut, fin] + sv)
    result["top_emprunteurs"] = [{"nom": r["nom"].strip(), "numero": r["numero"], "nb_prets": r["nb_prets"]} for r in cur.fetchall()]

    # ── Comparaison N-1 ──────────────────────────────────────────────────────
    debut_n1 = f"{annee - 1}-{mois:02d}-01"
    if mois == 12:
        fin_n1 = f"{annee}-01-01"
    else:
        fin_n1 = f"{annee - 1}-{mois + 1:02d}-01"

    cur.execute(f"SELECT COUNT(*) AS c FROM prets p WHERE p.date_pret >= %s AND p.date_pret < %s {sp}", [debut_n1, fin_n1] + sv)
    result["prets_n1"] = cur.fetchone()["c"]
    cur.execute(f"SELECT COUNT(*) AS c FROM usagers u WHERE u.date_inscription >= %s AND u.date_inscription < %s {su}", [debut_n1, fin_n1] + sv)
    result["inscriptions_n1"] = cur.fetchone()["c"]

    cur.close()
    return result


MOIS_NOMS = ["", "Janvier", "Février", "Mars", "Avril", "Mai", "Juin",
             "Juillet", "Août", "Septembre", "Octobre", "Novembre", "Décembre"]


@router.get("/{annee}/{mois}")
def rapport_mensuel(annee: int, mois: int, site_id: int = Query(None),
                    conn=Depends(get_db), _=Depends(get_current_user)):
    if mois < 1 or mois > 12:
        raise HTTPException(400, "Mois invalide (1-12)")

    data = _compute_mois(conn, annee, mois, site_id)

    # Nom du site
    site_nom = None
    if site_id:
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT nom FROM sites WHERE id=%s", (site_id,))
        row = cur.fetchone()
        site_nom = row["nom"] if row else None
        cur.close()

    return {
        "annee": annee,
        "mois": mois,
        "mois_nom": MOIS_NOMS[mois],
        "site_id": site_id,
        "site_nom": site_nom,
        **data,
    }
