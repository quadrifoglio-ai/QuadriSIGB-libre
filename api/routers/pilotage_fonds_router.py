"""
Pilotage du fonds — dimensionnement via Erlang-C.

Trois endpoints :
- POST /api/pilotage-fonds/simuler : simulateur à la volée (λ et type_doc fournis)
- GET /api/pilotage-fonds/notice/{notice_id} : audit d'une notice spécifique
  (λ estimé depuis l'historique, μ depuis type_doc)
- GET /api/pilotage-fonds/audit : liste des titres sous-dotés et sur-dotés
"""

from fastapi import APIRouter, Depends, Query, HTTPException
from pydantic import BaseModel
from typing import Optional
from db import get_db
from auth import get_current_user, require_admin_general
from services.erlang_c import recommend_sizing
from services.reservation_delay import compute_duree_stats_par_type_doc, get_stats_for_type


router = APIRouter(prefix="/api/pilotage-fonds", tags=["pilotage-fonds"])


def _mu_from_type_doc(stats_by_type: dict, type_doc: Optional[str]) -> float:
    """Dérive mu_per_day (1/durée_moyenne) depuis la médiane de durée de prêt."""
    stats = get_stats_for_type(stats_by_type, type_doc)
    duree_mediane_j = stats.get("p50", 18.0)
    return 1.0 / max(duree_mediane_j, 1.0)


def _result_to_dict(r) -> dict:
    return {
        "c": r.c,
        "rho": round(r.rho, 3) if r.rho != float("inf") else None,
        "p_wait_gt_0": round(r.p_wait_gt_0, 4),
        "p_wait_gt_seuil": round(r.p_wait_gt_seuil, 4),
        "attente_moyenne_j": round(r.attente_moyenne_j, 2) if r.attente_moyenne_j != float("inf") else None,
        "stable": r.stable,
    }


def _reco_to_dict(reco) -> dict:
    return {
        "c_recommande": reco.c_recommande,
        "c_actuel": reco.c_actuel,
        "seuil_pct": reco.seuil_pct,
        "seuil_jours": reco.seuil_jours,
        "lambda_per_day": round(reco.lambda_per_day, 4),
        "lambda_per_month": round(reco.lambda_per_day * 30, 2),
        "mu_per_day": round(reco.mu_per_day, 4),
        "duree_moyenne_jours": round(reco.duree_moyenne_jours, 1),
        "verdict": reco.verdict,
        "results": [_result_to_dict(r) for r in reco.results],
    }


# ── Simulateur libre ──────────────────────────────────────────────────────────

class SimulInput(BaseModel):
    lambda_per_month: float                  # nb emprunts attendus par mois
    type_doc: Optional[str] = None           # pour déduire μ depuis l'historique
    duree_moyenne_jours: Optional[float] = None  # override manuel de la durée
    seuil_pct: float = 0.10                  # 10 % par défaut
    seuil_jours: float = 7.0                 # 7 jours par défaut
    c_actuel: Optional[int] = None


@router.post("/simuler", summary="Simulateur de dimensionnement",
    description="Calcule la recommandation Erlang-C à partir d'un taux de demande fourni manuellement. Utile pour estimer le nombre d'exemplaires à acquérir pour un nouveau titre.")
def simuler(body: SimulInput, conn=Depends(get_db), _=Depends(get_current_user)):
    if body.lambda_per_month <= 0:
        raise HTTPException(400, "Le taux d'emprunts par mois doit être positif.")
    lambda_per_day = body.lambda_per_month / 30.0

    if body.duree_moyenne_jours and body.duree_moyenne_jours > 0:
        mu = 1.0 / body.duree_moyenne_jours
    else:
        stats = compute_duree_stats_par_type_doc(conn)
        mu = _mu_from_type_doc(stats, body.type_doc)

    reco = recommend_sizing(
        lambda_per_day=lambda_per_day,
        mu_per_day=mu,
        seuil_pct=body.seuil_pct,
        seuil_jours=body.seuil_jours,
        c_actuel=body.c_actuel,
    )
    return _reco_to_dict(reco)


# ── Audit d'une notice spécifique ─────────────────────────────────────────────

@router.get("/notice/{notice_id}", summary="Recommandation pour une notice existante",
    description="Estime λ à partir de l'historique récent des prêts de cette notice, déduit μ du type_doc dominant, et renvoie la recommandation.")
def audit_notice(
    notice_id: int,
    seuil_pct: float = Query(0.10),
    seuil_jours: float = Query(7.0),
    window_months: int = Query(6, ge=1, le=24),
    conn=Depends(get_db),
    _=Depends(get_current_user),
):
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT n.id,
               (SELECT COUNT(*) FROM prets p
                JOIN exemplaires e ON e.id = p.exemplaire_id
                WHERE e.notice_id = n.id
                  AND p.date_pret >= DATE_SUB(CURDATE(), INTERVAL %s MONTH)) AS nb_prets_window,
               (SELECT COUNT(*) FROM exemplaires
                WHERE notice_id = n.id
                  AND pret_possible = 1
                  AND statut NOT IN ('perdue','desherbee')) AS nb_exemplaires_actifs,
               (SELECT type_doc FROM exemplaires
                WHERE notice_id = n.id AND pret_possible = 1
                GROUP BY type_doc ORDER BY COUNT(*) DESC LIMIT 1) AS type_doc
        FROM notices n
        WHERE n.id = %s
    """, (window_months, notice_id))
    row = cur.fetchone()
    cur.close()
    if not row:
        raise HTTPException(404, "Notice introuvable.")

    nb_prets = int(row["nb_prets_window"] or 0)
    nb_ex = int(row["nb_exemplaires_actifs"] or 0)
    type_doc = row["type_doc"]

    days = window_months * 30
    lambda_per_day = nb_prets / days if days > 0 else 0.0

    stats = compute_duree_stats_par_type_doc(conn)
    mu = _mu_from_type_doc(stats, type_doc)

    reco = recommend_sizing(
        lambda_per_day=lambda_per_day,
        mu_per_day=mu,
        seuil_pct=seuil_pct,
        seuil_jours=seuil_jours,
        c_actuel=nb_ex or None,
    )
    out = _reco_to_dict(reco)
    out["notice_id"] = notice_id
    out["type_doc"] = type_doc
    out["window_months"] = window_months
    out["nb_prets_window"] = nb_prets
    return out


# ── Audit global du fonds ─────────────────────────────────────────────────────

@router.get("/audit", summary="Audit du fonds",
    description="Liste les titres significativement sous-dotés ou sur-dotés selon Erlang-C. Filtres optionnels.")
def audit_global(
    seuil_pct: float = Query(0.10),
    seuil_jours: float = Query(7.0),
    window_months: int = Query(6, ge=1, le=24),
    verdict: Optional[str] = Query(None, description="Filtre : sous_dote / sur_dote / correct"),
    min_prets: int = Query(3, ge=1, description="Titre doit avoir au moins N emprunts sur la fenêtre"),
    limit: int = Query(100, le=500),
    conn=Depends(get_db),
    _=Depends(require_admin_general),
):
    # On ne regarde que les notices qui ont une activité minimale, sinon le calcul
    # Erlang n'a pas de sens (λ=0 → c_recommande=0, inutile).
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT n.id AS notice_id,
               COALESCE(sz.valeur, '[sans titre]') AS titre,
               (SELECT COUNT(*) FROM prets p
                JOIN exemplaires e ON e.id = p.exemplaire_id
                WHERE e.notice_id = n.id
                  AND p.date_pret >= DATE_SUB(CURDATE(), INTERVAL %s MONTH)) AS nb_prets_window,
               (SELECT COUNT(*) FROM exemplaires
                WHERE notice_id = n.id
                  AND pret_possible = 1
                  AND statut NOT IN ('perdue','desherbee')) AS nb_exemplaires_actifs,
               (SELECT type_doc FROM exemplaires
                WHERE notice_id = n.id AND pret_possible = 1
                GROUP BY type_doc ORDER BY COUNT(*) DESC LIMIT 1) AS type_doc
        FROM notices n
        LEFT JOIN zones z ON z.notice_id = n.id AND z.code='200'
        LEFT JOIN sous_zones sz ON sz.zone_id = z.id AND sz.code='a'
        HAVING nb_prets_window >= %s AND nb_exemplaires_actifs >= 1
        ORDER BY nb_prets_window DESC
        LIMIT %s
    """, (window_months, min_prets, limit * 4))  # on prend large, on trie ensuite
    rows = cur.fetchall()
    cur.close()

    stats = compute_duree_stats_par_type_doc(conn)
    days = window_months * 30

    items = []
    for r in rows:
        nb_prets = int(r["nb_prets_window"] or 0)
        nb_ex = int(r["nb_exemplaires_actifs"] or 0)
        type_doc = r["type_doc"]
        lambda_per_day = nb_prets / days if days > 0 else 0.0
        mu = _mu_from_type_doc(stats, type_doc)

        reco = recommend_sizing(
            lambda_per_day=lambda_per_day, mu_per_day=mu,
            seuil_pct=seuil_pct, seuil_jours=seuil_jours,
            c_actuel=nb_ex,
        )

        if verdict and reco.verdict != verdict:
            continue

        items.append({
            "notice_id": r["notice_id"],
            "titre": r["titre"],
            "type_doc": type_doc,
            "nb_prets_window": nb_prets,
            "c_actuel": nb_ex,
            "c_recommande": reco.c_recommande,
            "verdict": reco.verdict,
            "lambda_per_month": round(lambda_per_day * 30, 2),
            "p_wait_gt_seuil_actuel": round(
                reco.results[nb_ex - 1].p_wait_gt_seuil if 0 < nb_ex <= len(reco.results) else 1.0,
                3
            ),
        })

    # Tri : d'abord les sous-dotés les plus graves (plus grand écart c_rec - c_actuel)
    items.sort(key=lambda x: (
        {"sous_dote": 0, "instable": 1, "sur_dote": 3, "correct": 2}.get(x["verdict"], 4),
        -(x["c_recommande"] - (x["c_actuel"] or 0)),
    ))
    items = items[:limit]

    # Résumé
    counts = {"sous_dote": 0, "correct": 0, "sur_dote": 0, "instable": 0}
    for it in items:
        counts[it["verdict"]] = counts.get(it["verdict"], 0) + 1

    return {
        "seuil_pct": seuil_pct,
        "seuil_jours": seuil_jours,
        "window_months": window_months,
        "min_prets": min_prets,
        "counts": counts,
        "items": items,
    }


@router.get("/pression-reservations", summary="Documents sous forte pression de réservations",
    description="Liste de travail (live) des titres dont la file de réservations est la plus tendue, "
                "classés par pression (réservations actives / exemplaires réservables). Pour examiner et décider d'un achat.")
def pression_reservations(
    min_reservations: int = Query(2, ge=1, description="N'inclure que les titres ayant au moins N réservations en attente"),
    type_doc: Optional[str] = Query(None),
    limit: int = Query(100, le=500),
    conn=Depends(get_db),
    _=Depends(get_current_user),
):
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT t.notice_id, t.nb_reservations,
               COALESCE((SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id
                         WHERE z.notice_id=t.notice_id AND z.code='200' AND sz.code='a' LIMIT 1), '[sans titre]') AS titre,
               (SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id
                WHERE z.notice_id=t.notice_id AND z.code='200' AND sz.code='f' LIMIT 1) AS auteur,
               (SELECT COUNT(*) FROM exemplaires e WHERE e.notice_id=t.notice_id
                  AND e.statut NOT IN ('perdue','desherbee')) AS nb_exemplaires,
               (SELECT COUNT(*) FROM exemplaires e WHERE e.notice_id=t.notice_id AND e.reservable=1
                  AND e.statut NOT IN ('perdue','desherbee')) AS nb_reservables,
               (SELECT type_doc FROM exemplaires e WHERE e.notice_id=t.notice_id
                GROUP BY type_doc ORDER BY COUNT(*) DESC LIMIT 1) AS type_doc
        FROM (
            SELECT notice_id, COUNT(*) AS nb_reservations
            FROM reservations
            WHERE statut IN ('en_attente','disponible','suspendue','en_transit')
            GROUP BY notice_id
            HAVING COUNT(*) >= %s
        ) t
        ORDER BY t.nb_reservations DESC
        LIMIT %s
    """, (min_reservations, limit * 3))
    rows = cur.fetchall()
    cur.close()

    items = []
    for r in rows:
        if type_doc and r.get("type_doc") != type_doc:
            continue
        nb_res = int(r["nb_reservations"] or 0)
        nb_resa = int(r["nb_reservables"] or 0)
        r["pression"] = round(nb_res / nb_resa, 2) if nb_resa > 0 else None  # None = aucun exemplaire réservable (cas à traiter)
        items.append(r)
    # tri par pression décroissante (les sans exemplaire réservable en tête : demande sans offre)
    items.sort(key=lambda x: (x["pression"] is None, x["pression"] or 0, x["nb_reservations"]), reverse=True)
    items = items[:limit]
    return {"min_reservations": min_reservations, "total": len(items), "items": items}
