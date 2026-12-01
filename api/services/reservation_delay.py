"""
Estimation probabiliste du délai d'attente d'une réservation.

Principe : on observe l'historique des prêts effectivement rendus pour chaque
type de document, on en tire une distribution de durée (percentiles p20/p50/p80),
et on compose cette distribution sur la longueur de la queue pour obtenir un
intervalle d'attente plausible.

Approche V1 analytique (pas de Monte Carlo) : rapide, explicable, cohérente
avec le parti pris produit "afficher l'incertitude en face" sans exagérer la
précision du modèle.
"""

from __future__ import annotations
from typing import Optional
import numpy as np


# Fallback si pas assez d'historique pour un type_doc précis
_DEFAULT_STATS = {"p20": 10.0, "p50": 18.0, "p80": 28.0, "n": 0}

# Fenêtre d'observation : 24 mois par défaut (capture saisonnalité + fait de changements)
_WINDOW_MONTHS = 24

# Minimum d'observations pour se fier à une distribution type_doc-spécifique
_MIN_SAMPLES = 30


def compute_duree_stats_par_type_doc(conn, window_months: int = _WINDOW_MONTHS) -> dict[str, dict]:
    """
    Retourne un dict { type_doc: {p20, p50, p80, n} }.
    Percentiles de la durée effective des prêts rendus (en jours), par type_doc.

    On exclut les prêts aberrants (< 1 j ou > 180 j) pour limiter l'impact des
    erreurs de saisie et des cas exceptionnels (livres oubliés des mois).
    """
    cur = conn.cursor(dictionary=True)
    cur.execute(
        """
        SELECT e.type_doc,
               DATEDIFF(p.date_retour_effective, p.date_pret) AS duree_j
        FROM prets p
        JOIN exemplaires e ON e.id = p.exemplaire_id
        WHERE p.date_retour_effective IS NOT NULL
          AND p.date_pret >= DATE_SUB(CURDATE(), INTERVAL %s MONTH)
          AND DATEDIFF(p.date_retour_effective, p.date_pret) BETWEEN 1 AND 180
        """,
        (window_months,),
    )
    rows = cur.fetchall()
    cur.close()

    by_type: dict[str, list[int]] = {}
    for r in rows:
        td = r["type_doc"] or "_inconnu"
        by_type.setdefault(td, []).append(int(r["duree_j"]))

    stats: dict[str, dict] = {}
    for td, durees in by_type.items():
        if len(durees) < _MIN_SAMPLES:
            continue
        arr = np.array(durees)
        stats[td] = {
            "p20": float(np.percentile(arr, 20)),
            "p50": float(np.percentile(arr, 50)),
            "p80": float(np.percentile(arr, 80)),
            "n": len(durees),
        }
    return stats


def get_stats_for_type(stats: dict[str, dict], type_doc: Optional[str]) -> dict:
    """Récupère les stats pour un type_doc, avec fallback sur l'ensemble puis valeurs défaut."""
    if type_doc and type_doc in stats:
        return stats[type_doc]
    # Fallback global : concatenation de tous les types_doc vus
    if stats:
        all_p20 = np.mean([s["p20"] for s in stats.values()])
        all_p50 = np.mean([s["p50"] for s in stats.values()])
        all_p80 = np.mean([s["p80"] for s in stats.values()])
        total_n = sum(s["n"] for s in stats.values())
        return {"p20": float(all_p20), "p50": float(all_p50), "p80": float(all_p80), "n": total_n}
    return dict(_DEFAULT_STATS)


def estimate_delay(
    position: int,
    type_doc: Optional[str],
    stats_by_type: dict[str, dict],
    nb_exemplaires_actifs: int = 1,
) -> dict:
    """
    Estime le délai avant disponibilité pour une réservation.

    Args:
        position:
            Rang dans la queue des réservations en attente (1 = prochain bénéficiaire
            quand un exemplaire se libère, 2 = le suivant, etc.).
            0 = disponibilité immédiate (cas où un exemplaire libre existe mais pas
            encore alloué).
        type_doc: type de document (permet d'utiliser la bonne distribution).
        stats_by_type: sortie de compute_duree_stats_par_type_doc().
        nb_exemplaires_actifs:
            Nombre d'exemplaires actuellement en circulation pour cette notice
            (prêtés ou réservés). La queue avance proportionnellement : avec 2
            exemplaires, être en position 3 c'est attendre ~1 cycle de prêt, pas 2.

    Returns:
        dict { median_j, p20_j, p80_j, n_samples, confiance } exprimés en jours entiers.
        confiance: 'haute' (≥ 100 observations du type_doc),
                   'moyenne' (30-100),
                   'basse' (fallback global ou défaut).
    """
    stats = get_stats_for_type(stats_by_type, type_doc)
    n = stats.get("n", 0)

    if position <= 0:
        return {"median_j": 0, "p20_j": 0, "p80_j": 0, "n_samples": n, "confiance": _confiance(stats, type_doc)}

    # Nombre de "cycles de prêt" à attendre avant ma position
    c = max(1, nb_exemplaires_actifs)
    cycles = (position + c - 1) // c  # ceil(position / c)

    # Durée restante sur le prêt en cours : approximation du half-life
    # (hypothèse : à un instant quelconque, un prêt en cours a en moyenne
    # parcouru la moitié de sa durée totale)
    remaining_current_p50 = stats["p50"] / 2
    remaining_current_p20 = stats["p20"] / 2
    remaining_current_p80 = stats["p80"] / 2

    # Cycles supplémentaires après le prêt courant
    extra_cycles = cycles - 1

    median = remaining_current_p50 + extra_cycles * stats["p50"]
    p20 = remaining_current_p20 + extra_cycles * stats["p20"]
    p80 = remaining_current_p80 + extra_cycles * stats["p80"]

    return {
        "median_j": int(round(median)),
        "p20_j": int(round(p20)),
        "p80_j": int(round(p80)),
        "n_samples": n,
        "confiance": _confiance(stats, type_doc),
    }


def _confiance(stats: dict, type_doc: Optional[str]) -> str:
    """Classe de confiance basée sur le nombre d'observations."""
    n = stats.get("n", 0)
    if n >= 100:
        return "haute"
    if n >= _MIN_SAMPLES:
        return "moyenne"
    return "basse"
