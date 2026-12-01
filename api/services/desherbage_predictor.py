"""
Scoring probabiliste anti-désherbage.

Prédit P(au moins 1 emprunt dans les 12 mois à venir | features) pour chaque
exemplaire. Se présente comme un complément au scoring heuristique existant :
là où les règles actuelles trient sur « nombre de mois sans emprunt », ce
modèle apprend les vrais patterns de réemprunt à partir de l'historique.

Approche :
- Entraînement : on fige une date de référence T (par défaut : aujourd'hui - 12
  mois). On calcule les features de chaque exemplaire tel qu'il était à T, et
  le label est : "au moins 1 emprunt entre T et aujourd'hui ?".
- Prédiction : les mêmes features, calculées sur l'état courant, sont données
  au modèle entraîné, qui sort une probabilité.

Le modèle est un RandomForest : robuste aux outliers, gère naturellement les
mélanges de variables numériques et catégorielles, et produit de l'importance
de variables explicable.
"""

from __future__ import annotations
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Optional
import numpy as np


# Fenêtre d'observation pour l'entraînement
TRAIN_WINDOW_MONTHS = 12

# Minimum d'exemplaires avec historique pour tenter un entraînement
MIN_TRAINING_SAMPLES = 200

# Random state fixé pour reproductibilité
RANDOM_STATE = 42


@dataclass
class PredictorResult:
    n_train: int
    n_predicted: int
    auc: Optional[float]
    feature_importances: dict[str, float]
    training_date_ref: str
    confiance: str  # 'haute' | 'moyenne' | 'basse'


# ── Features ──────────────────────────────────────────────────────────────────

NUMERIC_FEATURES = [
    "age_acquisition_jours",   # depuis la date de ref
    "nb_prets_avant_ref",
    "mois_depuis_dernier_pret",
    "etat_physique",
]

CATEGORICAL_FEATURES = [
    "type_doc",
    "cote_first_char",
    "section",
    "site_id",
]


def _build_features(rows, date_ref: date):
    """
    Transforme les lignes SQL en matrice (X, y_or_none, exemplaire_ids).
    Si `last_pret_before_ref` est None, `mois_depuis_dernier_pret` = 99 (sentinel).
    """
    X_num = []
    X_cat = []
    y = []
    ids = []
    labels_available = rows and "emprunted_after_ref" in rows[0]

    for r in rows:
        age_days = (date_ref - r["date_acquisition"]).days if r.get("date_acquisition") else 0
        if age_days < 0:
            continue  # exemplaire acquis après la ref, on exclut
        nb_prets_avant = int(r.get("nb_prets_before_ref") or 0)
        last_pret = r.get("last_pret_before_ref")
        if last_pret:
            mois_depuis = max(0, (date_ref - last_pret).days) // 30
        else:
            mois_depuis = 99
        etat = int(r.get("etat_physique") or 3)

        cote = (r.get("cote") or "").strip()
        cote_first = cote[0] if cote else "_"

        X_num.append([age_days, nb_prets_avant, mois_depuis, etat])
        X_cat.append([
            (r.get("type_doc") or "_inconnu"),
            cote_first,
            (r.get("section") or "_inconnue"),
            str(r.get("site_id") or "1"),
        ])
        ids.append(int(r["id"]))
        if labels_available:
            y.append(1 if r.get("emprunted_after_ref") else 0)

    return np.array(X_num, dtype=float), X_cat, (np.array(y) if labels_available else None), ids


def _fetch_training_data(conn, date_ref: date):
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT
            e.id,
            e.type_doc,
            e.cote,
            e.section,
            e.site_id,
            e.etat_physique,
            e.date_acquisition,
            (COALESCE(e.nb_prets_total,0) + (SELECT COUNT(*) FROM prets p
             WHERE p.exemplaire_id = e.id AND p.date_pret < %s)) AS nb_prets_before_ref,
            COALESCE((SELECT MAX(p.date_pret) FROM prets p
             WHERE p.exemplaire_id = e.id AND p.date_pret < %s), e.date_derniere_circulation) AS last_pret_before_ref,
            EXISTS(SELECT 1 FROM prets p
                   WHERE p.exemplaire_id = e.id
                     AND p.date_pret >= %s
                     AND p.date_pret < %s) AS emprunted_after_ref
        FROM exemplaires e
        WHERE e.date_acquisition < %s
          AND e.statut NOT IN ('perdue','desherbee')
    """, (date_ref, date_ref, date_ref, date_ref + timedelta(days=365), date_ref))
    rows = cur.fetchall()
    cur.close()
    return rows


def _fetch_predict_data(conn):
    today = date.today()
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT
            e.id,
            e.type_doc,
            e.cote,
            e.section,
            e.site_id,
            e.etat_physique,
            e.date_acquisition,
            (COALESCE(e.nb_prets_total,0) + (SELECT COUNT(*) FROM prets p
             WHERE p.exemplaire_id = e.id)) AS nb_prets_before_ref,
            COALESCE((SELECT MAX(p.date_pret) FROM prets p
             WHERE p.exemplaire_id = e.id), e.date_derniere_circulation) AS last_pret_before_ref
        FROM exemplaires e
        WHERE e.statut NOT IN ('perdue','desherbee')
    """)
    rows = cur.fetchall()
    cur.close()
    return rows, today


# ── Pipeline ──────────────────────────────────────────────────────────────────

def train_and_predict(conn) -> PredictorResult:
    """
    Entraîne un modèle sur l'historique et produit une probabilité de réemprunt
    pour chaque exemplaire. Écrit le résultat dans desherbage_scores.proba_reemprunt.
    """
    # Lazy imports : ne charger scikit-learn qu'au moment du calcul
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.preprocessing import OneHotEncoder
    from sklearn.metrics import roc_auc_score
    from sklearn.model_selection import train_test_split

    today = date.today()
    date_ref = today - timedelta(days=365)

    # 1. Entraînement
    train_rows = _fetch_training_data(conn, date_ref)
    X_num_tr, X_cat_tr, y_tr, _ = _build_features(train_rows, date_ref)

    if len(X_num_tr) < MIN_TRAINING_SAMPLES or y_tr is None or y_tr.sum() < 20:
        raise RuntimeError(
            f"Historique insuffisant pour entraîner un modèle robuste "
            f"({len(X_num_tr)} exemplaires, {int(y_tr.sum()) if y_tr is not None else 0} labels positifs). "
            f"Il faut au moins {MIN_TRAINING_SAMPLES} exemplaires avec 12 mois d'historique "
            f"et 20 emprunts récents."
        )

    encoder = OneHotEncoder(handle_unknown="ignore", sparse_output=False)
    X_cat_tr_enc = encoder.fit_transform(X_cat_tr)
    X_train = np.hstack([X_num_tr, X_cat_tr_enc])

    clf = RandomForestClassifier(
        n_estimators=150,
        max_depth=12,
        min_samples_leaf=5,
        random_state=RANDOM_STATE,
        n_jobs=-1,
        class_weight="balanced",
    )

    # Évaluation AUC sur split (indicative, pour surveiller la qualité)
    auc_score = None
    try:
        X_train_split, X_eval_split, y_train_split, y_eval_split = train_test_split(
            X_train, y_tr, test_size=0.2, random_state=RANDOM_STATE, stratify=y_tr
        )
        clf.fit(X_train_split, y_train_split)
        y_pred_proba = clf.predict_proba(X_eval_split)[:, 1]
        auc_score = float(roc_auc_score(y_eval_split, y_pred_proba))
    except Exception:
        pass

    # Ré-entraîne sur tout le dataset pour la prédiction finale
    clf.fit(X_train, y_tr)

    # Importance des features (pour explicabilité)
    feature_names = list(NUMERIC_FEATURES) + list(encoder.get_feature_names_out(CATEGORICAL_FEATURES))
    importances = dict(zip(feature_names, clf.feature_importances_))
    top_importances = dict(sorted(importances.items(), key=lambda kv: -kv[1])[:10])

    # 2. Prédiction sur l'état courant
    pred_rows, today_date = _fetch_predict_data(conn)
    X_num_pred, X_cat_pred, _, ids = _build_features(
        [{**r, "emprunted_after_ref": None} for r in pred_rows], today_date
    )
    # _build_features attend la clé "emprunted_after_ref" pour décider s'il renvoie y ;
    # ici elle est toujours None → y reste None, on récupère juste X et ids.

    # Re-injection du flag pour forcer le chemin "sans labels"
    rows_no_label = [{k: v for k, v in r.items() if k != "emprunted_after_ref"} for r in pred_rows]
    X_num_pred, X_cat_pred, _, ids = _build_features(rows_no_label, today_date)

    if len(X_num_pred) == 0:
        raise RuntimeError("Aucun exemplaire à scorer.")

    X_cat_pred_enc = encoder.transform(X_cat_pred)
    X_pred = np.hstack([X_num_pred, X_cat_pred_enc])
    probas = clf.predict_proba(X_pred)[:, 1]

    # 3. Écriture en base
    cur = conn.cursor()
    # S'assurer qu'il y a une ligne par exemplaire (upsert minimal)
    for i, ex_id in enumerate(ids):
        cur.execute(
            """
            INSERT INTO desherbage_scores (exemplaire_id, notice_id, proba_reemprunt)
            SELECT %s, e.notice_id, %s FROM exemplaires e WHERE e.id = %s
            ON DUPLICATE KEY UPDATE proba_reemprunt = %s, calculated_at = NOW()
            """,
            (ex_id, float(probas[i]), ex_id, float(probas[i]))
        )
    conn.commit()
    cur.close()

    confiance = (
        "haute"   if len(X_train) >= 2000 and (auc_score or 0) >= 0.72 else
        "moyenne" if len(X_train) >= 500  and (auc_score or 0) >= 0.62 else
        "basse"
    )

    return PredictorResult(
        n_train=len(X_train),
        n_predicted=len(ids),
        auc=auc_score,
        feature_importances=top_importances,
        training_date_ref=date_ref.isoformat(),
        confiance=confiance,
    )
