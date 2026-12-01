"""
Rapport statistique mensuel automatique.

V0 : chiffres bruts + comparaison N-1 + ventilation fine par section / type_doc /
fonds / site + graphique évolution 12 mois glissants + chiffre du mois détecté
par plus gros écart relatif à N-1.

Extensions prévues V1+ : décomposition STL sur série 24 mois, détection
d'anomalies par z-score sur résidu, commentaires auto par templates, focus
thématique tournant (désherbage / acquisitions / usagers…).

Le rendu est un PDF exportable directement (voir rapport_mensuel_pdf).
"""

from __future__ import annotations
from dataclasses import dataclass, field
from datetime import date
from calendar import monthrange
from typing import Optional


MOIS_FR = ["", "janvier", "février", "mars", "avril", "mai", "juin",
           "juillet", "août", "septembre", "octobre", "novembre", "décembre"]


# Nombre d'années précédentes à remonter (en plus de l'année courante)
# N, N-1, N-2, N-3 par défaut — 4 points au total
NB_ANNEES_COMPARAISON = 3


@dataclass
class KPI:
    label: str
    valeur: int
    # Historique : liste de (annee, valeur) triée par annee décroissante, sans l'année courante
    historique: list[tuple[int, int]]
    # Variation vs N-1 (None si N-1 = 0 ou absente) — utile pour la détection du chiffre du mois
    variation_pct: Optional[float] = None

    @property
    def signe(self) -> str:
        if self.variation_pct is None: return "neutre"
        if self.variation_pct > 5:    return "hausse"
        if self.variation_pct < -5:   return "baisse"
        return "stable"


@dataclass
class Ventilation:
    label: str  # nom de la dimension (Section / Type de document / Fonds / Site)
    # rows[i] = {dimension, prets, retours, historique: [(annee, prets), ...], variation_pct}
    rows: list[dict]
    annees_comparaison: list[int] = field(default_factory=list)  # [N-1, N-2, N-3] pour entête


@dataclass
class SerieMensuelle:
    mois: list[str]   # 12 labels ex: "Mai 2025", "Juin 2025", …, "Avril 2026"
    prets: list[int]
    retours: list[int]
    inscriptions: list[int]


@dataclass
class RapportMensuel:
    annee: int
    mois: int
    nom_mois: str
    nom_bib: str
    date_generation: str

    kpis: list[KPI] = field(default_factory=list)
    ventilations: list[Ventilation] = field(default_factory=list)
    serie_12m: Optional[SerieMensuelle] = None
    chiffre_du_mois: Optional[dict] = None  # {titre, valeur, commentaire}


# ── Calcul ────────────────────────────────────────────────────────────────────

def _mois_bornes(annee: int, mois: int) -> tuple[date, date]:
    """Retourne (début inclus, fin exclus) du mois."""
    debut = date(annee, mois, 1)
    _, last_day = monthrange(annee, mois)
    # fin exclus : le 1er du mois suivant
    if mois == 12:
        fin = date(annee + 1, 1, 1)
    else:
        fin = date(annee, mois + 1, 1)
    return debut, fin


def _count(conn, query: str, params: tuple) -> int:
    cur = conn.cursor()
    cur.execute(query, params)
    row = cur.fetchone()
    cur.close()
    return int(row[0] if row and row[0] is not None else 0)


def _variation(v: int, v_ref: int) -> Optional[float]:
    if v_ref == 0:
        return None
    return round(100 * (v - v_ref) / v_ref, 1)


def _count_safe(conn, query: str, params: tuple) -> Optional[int]:
    """Variante de _count qui retourne None si la colonne/table est absente."""
    try:
        return _count(conn, query, params)
    except Exception:
        return None


def _kpi_multi(label: str, valeur: int, hist_raw: list[tuple[int, Optional[int]]]) -> KPI:
    """hist_raw = [(annee, valeur_ou_None)]. On ne garde que les années avec une donnée."""
    historique = [(a, v) for (a, v) in hist_raw if v is not None]
    # variation vs N-1 pour compat et détection du chiffre du mois
    v_n1 = historique[0][1] if historique else 0
    return KPI(label=label, valeur=valeur, historique=historique,
               variation_pct=_variation(valeur, v_n1))


def _compute_kpis(conn, annee: int, mois: int, site_id: Optional[int] = None) -> list[KPI]:
    """Calcule les KPIs du mois + comparaison sur NB_ANNEES_COMPARAISON années précédentes.

    Si `site_id` est fourni, filtre toutes les métriques sur ce site (via le site_id
    porté par exemplaires pour les prêts, par site_id direct pour les entrées et résas).
    """
    debut, fin = _mois_bornes(annee, mois)

    kpis = []

    def _run(sql: str, params: tuple, optional: bool) -> Optional[int]:
        return _count_safe(conn, sql, params) if optional else _count(conn, sql, params)

    def _with_history(label: str, sql_global: str, sql_site: Optional[str] = None,
                      optional: bool = False):
        """Helper : exécute la query (site ou global) pour M et les années précédentes."""
        if site_id is not None and sql_site is None:
            # Pas de version scopée par site pour cette métrique, on ne l'affiche pas
            return
        sql = sql_site if site_id is not None else sql_global
        base_params = (debut, fin) if site_id is None else (debut, fin, site_id)
        current = _run(sql, base_params, optional)
        if current is None:
            return
        hist = []
        for delta in range(1, NB_ANNEES_COMPARAISON + 1):
            d, f = _mois_bornes(annee - delta, mois)
            p = (d, f) if site_id is None else (d, f, site_id)
            v = _run(sql, p, optional)
            hist.append((annee - delta, v))
        kpis.append(_kpi_multi(label, current, hist))

    _with_history(
        "Prêts",
        "SELECT COUNT(*) FROM prets WHERE date_pret >= %s AND date_pret < %s",
        "SELECT COUNT(*) FROM prets p JOIN exemplaires e ON e.id = p.exemplaire_id "
        "WHERE p.date_pret >= %s AND p.date_pret < %s AND e.site_id = %s",
    )
    _with_history(
        "Retours",
        "SELECT COUNT(*) FROM prets WHERE date_retour_effective >= %s AND date_retour_effective < %s",
        "SELECT COUNT(*) FROM prets p JOIN exemplaires e ON e.id = p.exemplaire_id "
        "WHERE p.date_retour_effective >= %s AND p.date_retour_effective < %s AND e.site_id = %s",
    )
    _with_history(
        "Nouvelles inscriptions",
        "SELECT COUNT(*) FROM usagers WHERE created_at >= %s AND created_at < %s",
        # Les usagers n'ont pas de site_id stricte dans ce schéma — on ne scope pas
        None,
        optional=True,
    )
    _with_history(
        "Réservations",
        "SELECT COUNT(*) FROM reservations WHERE date_resa >= %s AND date_resa < %s",
        "SELECT COUNT(*) FROM reservations WHERE date_resa >= %s AND date_resa < %s AND site_id = %s",
        optional=True,
    )
    _with_history(
        "Entrées",
        "SELECT COALESCE(SUM(nb), 0) FROM entrees_quotidiennes WHERE date >= %s AND date < %s",
        "SELECT COALESCE(SUM(nb), 0) FROM entrees_quotidiennes WHERE date >= %s AND date < %s AND site_id = %s",
        optional=True,
    )

    return kpis


def _ventilation(conn, annee: int, mois: int, dim_col: str, dim_label: str,
                 site_id: Optional[int] = None) -> Ventilation:
    """
    Ventilation des prêts du mois + comparaison sur plusieurs années précédentes,
    par une dimension de la table exemplaires (section / type_doc / site_id).
    """
    debut, fin = _mois_bornes(annee, mois)
    annees_comparaison = [annee - d for d in range(1, NB_ANNEES_COMPARAISON + 1)]

    site_clause = " AND e.site_id = %s" if site_id is not None else ""
    extra_params = (site_id,) if site_id is not None else tuple()

    cur = conn.cursor(dictionary=True)

    # 1) Mois courant : prêts + retours groupés par dimension
    cur.execute(f"""
        SELECT e.{dim_col} AS dim,
               SUM(CASE WHEN p.date_pret >= %s AND p.date_pret < %s THEN 1 ELSE 0 END) AS prets,
               SUM(CASE WHEN p.date_retour_effective >= %s AND p.date_retour_effective < %s THEN 1 ELSE 0 END) AS retours
        FROM prets p
        JOIN exemplaires e ON e.id = p.exemplaire_id
        WHERE ((p.date_pret >= %s AND p.date_pret < %s)
           OR (p.date_retour_effective >= %s AND p.date_retour_effective < %s)){site_clause}
        GROUP BY e.{dim_col}
    """, (debut, fin, debut, fin, debut, fin, debut, fin) + extra_params)
    base_rows = cur.fetchall()

    # Map dim -> {prets, retours}
    data: dict[str, dict] = {}
    for r in base_rows:
        dim_val = str(r["dim"] or "(non renseigné)")
        data[dim_val] = {
            "dimension": dim_val,
            "prets": int(r.get("prets") or 0),
            "retours": int(r.get("retours") or 0),
            "historique": {},  # {annee: valeur}
        }

    # 2) Pour chaque année précédente : prêts groupés par dimension, mêmes mois
    for a in annees_comparaison:
        d, f = _mois_bornes(a, mois)
        cur.execute(f"""
            SELECT e.{dim_col} AS dim, COUNT(*) AS prets
            FROM prets p
            JOIN exemplaires e ON e.id = p.exemplaire_id
            WHERE p.date_pret >= %s AND p.date_pret < %s{site_clause}
            GROUP BY e.{dim_col}
        """, (d, f) + extra_params)
        for r in cur.fetchall():
            dim_val = str(r["dim"] or "(non renseigné)")
            if dim_val not in data:
                data[dim_val] = {"dimension": dim_val, "prets": 0, "retours": 0, "historique": {}}
            data[dim_val]["historique"][a] = int(r.get("prets") or 0)

    cur.close()

    # Finaliser : convertir historique en liste triée, calculer variation_pct vs N-1
    result_rows = []
    for dim_val, r in data.items():
        hist_list = [(a, r["historique"].get(a, 0)) for a in annees_comparaison]
        v_n1 = hist_list[0][1] if hist_list else 0
        r["historique"] = hist_list
        r["variation_pct"] = _variation(r["prets"], v_n1)
        result_rows.append(r)

    # Tri décroissant par prêts du mois
    result_rows.sort(key=lambda r: -r["prets"])
    return Ventilation(label=dim_label, rows=result_rows, annees_comparaison=annees_comparaison)




def _chiffre_du_mois(kpis: list[KPI], ventilations: list[Ventilation]) -> Optional[dict]:
    """
    Détecte un "chiffre du mois" : indicateur avec le plus gros écart relatif à N-1,
    soit côté KPIs globaux, soit côté ventilation (section / type_doc qui bouge le plus).
    """
    candidats = []

    for k in kpis:
        if k.variation_pct is not None and abs(k.variation_pct) >= 5:
            v_n1 = k.historique[0][1] if k.historique else 0
            candidats.append({
                "titre": f"{k.label} : {k.variation_pct:+.1f}% vs année dernière",
                "valeur": k.valeur,
                "variation_pct": k.variation_pct,
                "score": abs(k.variation_pct),
                "commentaire": f"Le volume de {k.label.lower()} du mois ({k.valeur}) s'écarte significativement du même mois l'année précédente ({v_n1}).",
            })

    for v in ventilations:
        for r in v.rows[:5]:  # on regarde les 5 dimensions les plus volumineuses
            if r["variation_pct"] is not None and abs(r["variation_pct"]) >= 15 and r["prets"] >= 10:
                v_n1 = r["historique"][0][1] if r.get("historique") else 0
                candidats.append({
                    "titre": f"{v.label} « {r['dimension']} » : {r['variation_pct']:+.1f}% de prêts",
                    "valeur": r["prets"],
                    "variation_pct": r["variation_pct"],
                    "score": abs(r["variation_pct"]) * 0.8,
                    "commentaire": f"La dimension {v.label.lower()} « {r['dimension']} » connaît une évolution notable : {r['prets']} prêts ce mois contre {v_n1} l'an dernier.",
                })

    if not candidats:
        return None
    return max(candidats, key=lambda c: c["score"])


def _nom_bibliotheque(conn) -> str:
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle = 'nom_bibliotheque'")
    row = cur.fetchone()
    cur.close()
    return (row[0] if row and row[0] else "Bibliothèque")


def _serie_12_mois(conn, fin_mois: date, site_id: Optional[int] = None) -> SerieMensuelle:
    """Série agrégée par mois sur les 12 derniers mois (optionnellement filtrée par site)."""
    mois_labels = []
    mois_dates = []
    last_month_first = date(fin_mois.year, fin_mois.month, 1)
    for offset in range(11, -1, -1):
        year = last_month_first.year
        month = last_month_first.month - 1 - offset
        while month <= 0:
            month += 12; year -= 1
        d = date(year, month, 1)
        mois_dates.append(d)
        mois_labels.append(f"{MOIS_FR[month].capitalize()} {year}")

    prets = []
    retours = []
    inscriptions = []
    for i, d in enumerate(mois_dates):
        next_d = mois_dates[i + 1] if i < len(mois_dates) - 1 else fin_mois
        if site_id is None:
            prets.append(_count(conn,
                "SELECT COUNT(*) FROM prets WHERE date_pret >= %s AND date_pret < %s",
                (d, next_d)))
            retours.append(_count(conn,
                "SELECT COUNT(*) FROM prets WHERE date_retour_effective >= %s AND date_retour_effective < %s",
                (d, next_d)))
        else:
            prets.append(_count(conn,
                "SELECT COUNT(*) FROM prets p JOIN exemplaires e ON e.id = p.exemplaire_id "
                "WHERE p.date_pret >= %s AND p.date_pret < %s AND e.site_id = %s",
                (d, next_d, site_id)))
            retours.append(_count(conn,
                "SELECT COUNT(*) FROM prets p JOIN exemplaires e ON e.id = p.exemplaire_id "
                "WHERE p.date_retour_effective >= %s AND p.date_retour_effective < %s AND e.site_id = %s",
                (d, next_d, site_id)))
        try:
            # Inscriptions sans scope site (pas de site_id sur usagers)
            inscriptions.append(_count(conn,
                "SELECT COUNT(*) FROM usagers WHERE created_at >= %s AND created_at < %s",
                (d, next_d)))
        except Exception:
            inscriptions.append(0)

    return SerieMensuelle(mois=mois_labels, prets=prets, retours=retours, inscriptions=inscriptions)


def generate_rapport_mensuel(conn, annee: int, mois: int,
                              site_id: Optional[int] = None) -> RapportMensuel:
    """Construit le rapport complet pour un mois donné.

    Si `site_id` est fourni, le rapport est scopé à ce site unique. Sinon, il
    agrège l'ensemble du réseau (comportement par défaut).
    """
    if not (1 <= mois <= 12):
        raise ValueError("Le mois doit être entre 1 et 12.")

    _, fin = _mois_bornes(annee, mois)

    kpis = _compute_kpis(conn, annee, mois, site_id=site_id)

    ventilations = [
        _ventilation(conn, annee, mois, "section", "Section", site_id=site_id),
        _ventilation(conn, annee, mois, "type_doc", "Type de document", site_id=site_id),
    ]
    # Ventilation par site seulement si rapport réseau ET plusieurs sites existent
    nom_site = None
    if site_id is None:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM sites WHERE actif = 1")
        nb_sites = int(cur.fetchone()[0] or 0)
        cur.close()
        if nb_sites > 1:
            v_site = _ventilation(conn, annee, mois, "site_id", "Site")
            cur = conn.cursor(dictionary=True)
            cur.execute("SELECT id, nom FROM sites")
            id_to_nom = {str(r["id"]): r["nom"] for r in cur.fetchall()}
            cur.close()
            for row in v_site.rows:
                row["dimension"] = id_to_nom.get(row["dimension"], row["dimension"])
            ventilations.append(v_site)
    else:
        # Récupère le nom du site pour l'en-tête
        cur = conn.cursor()
        cur.execute("SELECT nom FROM sites WHERE id = %s", (site_id,))
        row = cur.fetchone()
        cur.close()
        nom_site = row[0] if row else f"Site #{site_id}"

    serie = _serie_12_mois(conn, fin, site_id=site_id)

    cdm = _chiffre_du_mois(kpis, ventilations)

    from datetime import datetime
    return RapportMensuel(
        annee=annee,
        mois=mois,
        nom_mois=MOIS_FR[mois],
        nom_bib=_nom_bibliotheque(conn) + (f" — {nom_site}" if nom_site else ""),
        date_generation=datetime.now().strftime("%d/%m/%Y"),
        kpis=kpis,
        ventilations=ventilations,
        serie_12m=serie,
        chiffre_du_mois=cdm,
    )
