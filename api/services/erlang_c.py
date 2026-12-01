"""
Dimensionnement des exemplaires via la formule Erlang-C (file M/M/c).

Principe :
- Les arrivées de demandes (emprunts) suivent une loi de Poisson de taux λ.
- Les durées de prêt sont exponentielles de taux μ = 1 / durée_moyenne.
- Il y a c exemplaires en circulation = c serveurs en parallèle.
- La formule d'Erlang-C donne P(attente > 0) et la distribution de l'attente.

Utilisation dans QuadriSIGB :
- λ est estimé à partir de l'historique récent d'emprunts d'un titre (ou d'un
  segment de fonds comparable pour les titres sans historique).
- μ vient des statistiques de durée de prêt par type_doc (service
  reservation_delay déjà en place).
- On cherche le plus petit c tel que P(wait > seuil_jours) ≤ seuil_pct.

Toutes les quantités sont exprimées par jour pour homogénéité.
"""

from __future__ import annotations
from dataclasses import dataclass
from math import exp, factorial
from typing import Optional


@dataclass
class ErlangCResult:
    c: int
    rho: float                 # taux d'utilisation λ/(cμ)
    p_wait_gt_0: float         # probabilité qu'une demande attende (erlang C)
    p_wait_gt_seuil: float     # probabilité d'attendre plus de seuil_jours
    attente_moyenne_j: float   # E[wait] en jours (conditionnel à wait > 0 ≠ inconditionnel)
    stable: bool               # rho < 1 ?


@dataclass
class SizingRecommendation:
    c_recommande: int
    c_actuel: Optional[int]
    seuil_pct: float
    seuil_jours: float
    lambda_per_day: float
    mu_per_day: float
    duree_moyenne_jours: float
    results: list[ErlangCResult]  # pour c = 1..c_recommande+2
    verdict: str                  # 'sous_dote' | 'correct' | 'sur_dote' | 'instable'


def erlang_c_probability(a: float, c: int) -> float:
    """
    Probabilité qu'une demande entrante doive attendre (P(wait > 0)).
    a = λ/μ = offered load. c = nombre de serveurs.
    Formule standard d'Erlang-C.
    """
    if c <= 0:
        return 1.0
    if a >= c:
        return 1.0  # file instable, attente explose
    # Numérateur : a^c / c! * c/(c-a)
    num = (a ** c / factorial(c)) * (c / (c - a))
    # Dénominateur : somme des a^k/k! pour k=0..c-1 + num
    denom = sum(a ** k / factorial(k) for k in range(c)) + num
    return num / denom


def erlang_c_result(lambda_per_day: float, mu_per_day: float, c: int, seuil_jours: float) -> ErlangCResult:
    """Calcule tous les indicateurs Erlang-C pour un c donné."""
    if mu_per_day <= 0:
        return ErlangCResult(c=c, rho=float("inf"), p_wait_gt_0=1.0, p_wait_gt_seuil=1.0,
                             attente_moyenne_j=float("inf"), stable=False)
    a = lambda_per_day / mu_per_day
    rho = a / c if c > 0 else float("inf")
    stable = rho < 1.0

    if not stable:
        return ErlangCResult(c=c, rho=rho, p_wait_gt_0=1.0, p_wait_gt_seuil=1.0,
                             attente_moyenne_j=float("inf"), stable=False)

    p0 = erlang_c_probability(a, c)
    # E[wait | wait > 0] = 1 / (cμ - λ), donc E[wait] (inconditionnel) = P0 * E[wait|wait>0]
    denominator = c * mu_per_day - lambda_per_day
    attente_moyenne = p0 / denominator if denominator > 0 else float("inf")

    # P(wait > t) = P0 * exp(-(cμ - λ) * t)
    p_gt_seuil = p0 * exp(-denominator * seuil_jours) if denominator > 0 else 1.0

    return ErlangCResult(
        c=c, rho=rho, p_wait_gt_0=p0, p_wait_gt_seuil=p_gt_seuil,
        attente_moyenne_j=attente_moyenne, stable=True,
    )


def recommend_sizing(
    lambda_per_day: float,
    mu_per_day: float,
    seuil_pct: float = 0.10,
    seuil_jours: float = 7.0,
    c_actuel: Optional[int] = None,
    c_max: int = 20,
) -> SizingRecommendation:
    """
    Recommande le nombre d'exemplaires pour qu'au plus seuil_pct des demandes
    attendent plus de seuil_jours.

    Args:
        lambda_per_day: taux d'arrivée des emprunts (moyenne par jour).
        mu_per_day: inverse de la durée moyenne de prêt (jours).
        seuil_pct: proba max d'attendre au-delà du seuil (par défaut 10 %).
        seuil_jours: seuil de temps acceptable (par défaut 7 jours).
        c_actuel: nombre d'exemplaires actuellement en circulation pour cette
            notice. Sert au verdict (sous-doté / sur-doté / correct).
        c_max: borne haute de recherche (évite une boucle infinie si λ/μ > c_max).
    """
    duree_moyenne = (1.0 / mu_per_day) if mu_per_day > 0 else float("inf")
    c_rec = 1
    results: list[ErlangCResult] = []

    # On balaye c de 1 à c_max et on prend le premier qui satisfait la contrainte.
    for c in range(1, c_max + 1):
        r = erlang_c_result(lambda_per_day, mu_per_day, c, seuil_jours)
        results.append(r)
        if r.stable and r.p_wait_gt_seuil <= seuil_pct:
            c_rec = c
            break
    else:
        c_rec = c_max  # pas trouvé, on renvoie la borne haute

    # Verdict relatif à c_actuel
    if c_actuel is None:
        verdict = "correct"
    elif not results[min(c_actuel - 1, len(results) - 1)].stable:
        verdict = "instable"
    elif c_actuel < c_rec:
        verdict = "sous_dote"
    elif c_actuel > c_rec + 1:
        verdict = "sur_dote"
    else:
        verdict = "correct"

    # On prolonge les résultats jusqu'à c_rec + 2 pour la courbe UI
    max_plot_c = min(c_max, max(c_rec + 2, (c_actuel or 0) + 1, 5))
    while len(results) < max_plot_c:
        c = len(results) + 1
        results.append(erlang_c_result(lambda_per_day, mu_per_day, c, seuil_jours))

    return SizingRecommendation(
        c_recommande=c_rec,
        c_actuel=c_actuel,
        seuil_pct=seuil_pct,
        seuil_jours=seuil_jours,
        lambda_per_day=lambda_per_day,
        mu_per_day=mu_per_day,
        duree_moyenne_jours=duree_moyenne,
        results=results,
        verdict=verdict,
    )
