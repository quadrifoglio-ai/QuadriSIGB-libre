"""
Module Désherbage intelligent — scoring, calcul cron, consultation.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from typing import Optional
from datetime import date, datetime
from db import get_db
from auth import get_current_user, require_admin_general
import json

router = APIRouter(prefix="/api/desherbage", tags=["desherbage"])


# ── Profil de pondération ────────────────────────────────────────────────────

class ProfilIn(BaseModel):
    nom: str = "Défaut"
    poids_age: int = 20
    poids_nb_prets: int = 25
    poids_dernier_pret: int = 25
    poids_etat_physique: int = 15
    poids_doublons: int = 10
    poids_date_publication: int = 5
    seuil_alerte: int = 60
    exclure_sections: Optional[str] = None
    exclure_types_doc: Optional[str] = None


@router.get("/profil", summary="Profil de pondération actif",
    description="Retourne le profil de pondération actif pour le calcul du score de désherbage.")
def get_profil(conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    uid = int(user["sub"])
    # Profil personnel d'abord, sinon profil global
    cur.execute("SELECT * FROM desherbage_profil WHERE user_id=%s AND actif=1 ORDER BY id LIMIT 1", (uid,))
    row = cur.fetchone()
    if not row:
        cur.execute("SELECT * FROM desherbage_profil WHERE user_id IS NULL AND actif=1 ORDER BY id LIMIT 1")
        row = cur.fetchone()
    cur.close()
    if row:
        row["personnel"] = row.get("user_id") is not None
    return row or {}


@router.put("/profil", summary="Modifier le profil de pondération",
    description="Met à jour les poids des critères et le seuil d'alerte. Nécessite un recalcul pour prendre effet.")
def update_profil(body: ProfilIn, conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor()
    uid = int(user["sub"])
    # Chercher le profil personnel
    cur.execute("SELECT id FROM desherbage_profil WHERE user_id=%s AND actif=1 ORDER BY id LIMIT 1", (uid,))
    row = cur.fetchone()
    if row:
        cur.execute("""
            UPDATE desherbage_profil SET nom=%s, poids_age=%s, poids_nb_prets=%s,
            poids_dernier_pret=%s, poids_etat_physique=%s, poids_doublons=%s,
            poids_date_publication=%s, seuil_alerte=%s,
            exclure_sections=%s, exclure_types_doc=%s
            WHERE id=%s
        """, (body.nom, body.poids_age, body.poids_nb_prets, body.poids_dernier_pret,
              body.poids_etat_physique, body.poids_doublons, body.poids_date_publication,
              body.seuil_alerte, body.exclure_sections, body.exclure_types_doc, row[0]))
    else:
        cur.execute("""
            INSERT INTO desherbage_profil (user_id, nom, poids_age, poids_nb_prets, poids_dernier_pret,
                poids_etat_physique, poids_doublons, poids_date_publication, seuil_alerte,
                exclure_sections, exclure_types_doc)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        """, (uid, body.nom, body.poids_age, body.poids_nb_prets, body.poids_dernier_pret,
              body.poids_etat_physique, body.poids_doublons, body.poids_date_publication,
              body.seuil_alerte, body.exclure_sections, body.exclure_types_doc))
    conn.commit()
    cur.close()
    return {"ok": True}


# ── Calcul du score ──────────────────────────────────────────────────────────

def calculer_scores(conn):
    """Calcule le score de désherbage pour chaque exemplaire actif. Appelé par le cron."""
    cur = conn.cursor(dictionary=True)

    # Charger le profil actif
    cur.execute("SELECT * FROM desherbage_profil WHERE actif=1 ORDER BY id LIMIT 1")
    profil = cur.fetchone()
    if not profil:
        cur.close()
        return 0

    poids = {
        "age": profil["poids_age"],
        "nb_prets": profil["poids_nb_prets"],
        "dernier_pret": profil["poids_dernier_pret"],
        "etat": profil["poids_etat_physique"],
        "doublons": profil["poids_doublons"],
        "date_pub": profil["poids_date_publication"],
    }
    total_poids = sum(poids.values()) or 1

    # Sections et types exclus
    exclure_sections = set(s.strip() for s in (profil.get("exclure_sections") or "").split(",") if s.strip())
    exclure_types = set(s.strip() for s in (profil.get("exclure_types_doc") or "").split(",") if s.strip())

    today = date.today()

    # Charger tous les exemplaires actifs (pas désherbés, pas perdus)
    cur.execute("""
        SELECT e.id, e.notice_id, e.date_acquisition, e.etat_physique, e.section, e.type_doc,
               e.site_id
        FROM exemplaires e
        WHERE e.statut NOT IN ('desherbee', 'perdue')
    """)
    exemplaires = cur.fetchall()

    if not exemplaires:
        cur.close()
        return 0

    # Pré-charger les données agrégées
    # Nb prêts et dernier prêt par exemplaire + ventilation par année
    annee_courante = today.year
    cur.execute("""
        SELECT exemplaire_id, COUNT(*) AS nb, MAX(date_pret) AS dernier,
               SUM(CASE WHEN YEAR(date_pret) = %s THEN 1 ELSE 0 END) AS an,
               SUM(CASE WHEN YEAR(date_pret) = %s THEN 1 ELSE 0 END) AS an_1,
               SUM(CASE WHEN YEAR(date_pret) = %s THEN 1 ELSE 0 END) AS an_2,
               SUM(CASE WHEN YEAR(date_pret) = %s THEN 1 ELSE 0 END) AS an_3
        FROM prets GROUP BY exemplaire_id
    """, (annee_courante, annee_courante - 1, annee_courante - 2, annee_courante - 3))
    prets_map = {}
    for r in cur.fetchall():
        prets_map[r["exemplaire_id"]] = {
            "nb": r["nb"], "dernier": r["dernier"],
            "an": int(r["an"] or 0), "an_1": int(r["an_1"] or 0),
            "an_2": int(r["an_2"] or 0), "an_3": int(r["an_3"] or 0),
        }

    # Nb exemplaires par notice (doublons réseau)
    cur.execute("""
        SELECT notice_id, COUNT(*) AS nb
        FROM exemplaires WHERE statut NOT IN ('desherbee', 'perdue')
        GROUP BY notice_id
    """)
    doublons_map = {r["notice_id"]: r["nb"] for r in cur.fetchall()}

    # Réservations actives par notice
    cur.execute("""
        SELECT notice_id, COUNT(*) AS nb
        FROM reservations WHERE statut IN ('en_attente', 'disponible', 'en_transit', 'suspendue')
        GROUP BY notice_id
    """)
    resas_map = {r["notice_id"]: r["nb"] for r in cur.fetchall()}

    # Notices faisant partie d'une série (zone 225$a non vide OU relation parent)
    cur.execute("""
        SELECT DISTINCT z.notice_id
        FROM zones z
        JOIN sous_zones sz ON sz.zone_id = z.id
        WHERE z.code = '225' AND sz.code = 'a' AND sz.valeur IS NOT NULL AND sz.valeur != ''
    """)
    series_set = {r["notice_id"] for r in cur.fetchall()}
    cur.execute("SELECT DISTINCT child_id FROM notice_relations")
    series_set.update(r["child_id"] for r in cur.fetchall())

    # Date de publication par notice (zone 210$d)
    cur.execute("""
        SELECT z.notice_id, sz.valeur
        FROM zones z
        JOIN sous_zones sz ON sz.zone_id = z.id
        WHERE z.code = '210' AND sz.code = 'd'
    """)
    date_pub_map = {}
    for r in cur.fetchall():
        try:
            # Extraire l'année (peut être "2015", "cop. 2015", "DL 2020", etc.)
            import re
            m = re.search(r'(\d{4})', r["valeur"] or "")
            if m:
                date_pub_map[r["notice_id"]] = int(m.group(1))
        except:
            pass

    # Calculer les scores
    now = datetime.now()
    scores = []

    for ex in exemplaires:
        # Exclusions
        if ex["section"] in exclure_sections:
            continue
        if ex["type_doc"] in exclure_types:
            continue

        nid = ex["notice_id"]
        nb_ex_reseau = doublons_map.get(nid, 1)
        dernier_ex = nb_ex_reseau <= 1
        en_serie = nid in series_set
        nb_resas = resas_map.get(nid, 0)
        prets_data = prets_map.get(ex["id"], {"nb": 0, "dernier": None, "an": 0, "an_1": 0, "an_2": 0, "an_3": 0})
        nb_prets = prets_data["nb"]
        dernier_pret = prets_data["dernier"]

        # ── Sous-scores (chacun de 0 à 100) ──

        # Âge (0 = récent, 100 = très vieux)
        age_ans = 0
        if ex["date_acquisition"]:
            age_ans = (today - ex["date_acquisition"]).days / 365.25
        score_age = min(100, age_ans * 5)  # 20 ans = 100

        # Nb prêts (inversé : beaucoup de prêts = score bas)
        score_prets = max(0, 100 - nb_prets * 10)  # 10+ prêts = 0

        # Dernier prêt (longtemps = score haut)
        if dernier_pret:
            jours_depuis = (today - dernier_pret.date() if hasattr(dernier_pret, 'date') else (today - dernier_pret)).days
            score_dernier = min(100, jours_depuis / 365.25 * 20)  # 5 ans sans prêt = 100
        else:
            score_dernier = 80  # jamais emprunté = mauvais signe mais pas le max

        # État physique (5=neuf→0, 1=impropre→100)
        etat = ex.get("etat_physique") or 4
        score_etat = max(0, (5 - etat) * 25)  # 5→0, 4→25, 3→50, 2→75, 1→100

        # Doublons (beaucoup d'exemplaires = score haut pour celui-ci)
        score_doublons = min(100, max(0, (nb_ex_reseau - 1) * 25))  # 5+ = 100

        # Date de publication
        annee_pub = date_pub_map.get(nid)
        if annee_pub:
            anciennete_pub = today.year - annee_pub
            score_date_pub = min(100, anciennete_pub * 4)  # 25 ans = 100
        else:
            score_date_pub = 50  # pas de date = neutre

        # ── Score pondéré ──
        score_brut = (
            score_age * poids["age"] +
            score_prets * poids["nb_prets"] +
            score_dernier * poids["dernier_pret"] +
            score_etat * poids["etat"] +
            score_doublons * poids["doublons"] +
            score_date_pub * poids["date_pub"]
        ) / total_poids

        # ── Protections ──
        if nb_resas > 0:
            score_brut = max(0, score_brut - 20)  # réservé = réduction
        if dernier_ex:
            score_brut = max(0, score_brut * 0.8)  # dernier ex = réduction 20%
        if en_serie:
            score_brut = max(0, score_brut * 0.85)  # série = réduction 15%

        score_final = min(100, max(0, round(score_brut)))

        detail = {
            "age": round(score_age, 1),
            "nb_prets": round(score_prets, 1),
            "dernier_pret": round(score_dernier, 1),
            "etat": round(score_etat, 1),
            "doublons": round(score_doublons, 1),
            "date_pub": round(score_date_pub, 1),
            "prets_an": prets_data["an"],
            "prets_n1": prets_data["an_1"],
            "prets_n2": prets_data["an_2"],
            "prets_n3": prets_data["an_3"],
        }

        scores.append((
            ex["id"], nid, score_final, json.dumps(detail),
            dernier_pret.date() if dernier_pret and hasattr(dernier_pret, 'date') else dernier_pret,
            nb_prets, nb_ex_reseau, int(dernier_ex), int(en_serie), nb_resas, now
        ))

    # Écrire les scores
    cur.execute("DELETE FROM desherbage_scores")
    if scores:
        cur.executemany("""
            INSERT INTO desherbage_scores
                (exemplaire_id, notice_id, score, detail, dernier_pret, nb_prets,
                 nb_exemplaires_reseau, dernier_exemplaire, fait_partie_serie,
                 reservations_actives, calculated_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, scores)
    conn.commit()
    cur.close()
    return len(scores)


# ── Endpoints ────────────────────────────────────────────────────────────────

@router.post("/calculer", summary="Lancer le calcul des scores",
    description="Recalcule les scores de désherbage pour tous les exemplaires actifs. Normalement exécuté par le cron de nuit.")
def lancer_calcul(conn=Depends(get_db), _=Depends(get_current_user)):
    nb = calculer_scores(conn)
    return {"ok": True, "exemplaires_scores": nb}


@router.post("/proba/calculer", summary="Calculer les probabilités de réemprunt",
    description="Entraîne un RandomForest sur l'historique des prêts et produit une probabilité de réemprunt à 12 mois pour chaque exemplaire. Complémentaire au scoring heuristique.")
def lancer_calcul_proba(conn=Depends(get_db), _=Depends(require_admin_general)):
    from services.desherbage_predictor import train_and_predict
    try:
        result = train_and_predict(conn)
    except RuntimeError as e:
        raise HTTPException(400, str(e))
    return {
        "ok": True,
        "n_train": result.n_train,
        "n_predicted": result.n_predicted,
        "auc": result.auc,
        "confiance": result.confiance,
        "training_date_ref": result.training_date_ref,
        "feature_importances": result.feature_importances,
    }


_SORT_COLUMNS = {
    "score": "d.score",
    "titre": "titre",
    "cote": "e.cote",
    "site": "site_nom",
    "etat": "e.etat_physique",
    "nb_prets": "d.nb_prets",
    "dernier_pret": "d.dernier_pret",
    "prets_an": "CAST(JSON_EXTRACT(d.detail, '$.prets_an') AS SIGNED)",
    "prets_n1": "CAST(JSON_EXTRACT(d.detail, '$.prets_n1') AS SIGNED)",
    "prets_n2": "CAST(JSON_EXTRACT(d.detail, '$.prets_n2') AS SIGNED)",
    "prets_n3": "CAST(JSON_EXTRACT(d.detail, '$.prets_n3') AS SIGNED)",
    "proba_reemprunt": "d.proba_reemprunt",
}

def _sort_clause(sort_key: str | None, sort_dir: str | None) -> str:
    col = _SORT_COLUMNS.get(sort_key or "", "d.score")
    direction = "ASC" if sort_dir == "asc" else "DESC"
    return f"{col} {direction}, d.score DESC"


@router.get("/scores", summary="Consulter les scores de désherbage",
    description="Liste paginée avec facettes. Filtres exemplaire (site, section, localisation, type_doc, état) et notice (auteur, collection, date pub).")
def get_scores(
    site_id: Optional[int] = Query(None),
    section: Optional[str] = Query(None),
    localisation: Optional[str] = Query(None),
    type_doc: Optional[str] = Query(None),
    etat_max: Optional[int] = Query(None, description="État physique maximum (ex: 2 = abîmé et pire)"),
    auteur: Optional[str] = Query(None),
    cote: Optional[str] = Query(None, description="Préfixe ou tranche de cote"),
    collection: Optional[str] = Query(None),
    seuil: Optional[int] = Query(None, description="Score minimum"),
    search: Optional[str] = Query(None),
    sort_key: Optional[str] = Query(None, description="Colonne de tri"),
    sort_dir: Optional[str] = Query("desc", description="asc ou desc"),
    limit: int = Query(50, le=200),
    offset: int = Query(0),
    conn=Depends(get_db), _=Depends(get_current_user)
):
    cur = conn.cursor(dictionary=True)

    where = []
    params = []

    if site_id:
        where.append("e.site_id = %s"); params.append(site_id)
    if section:
        where.append("e.section = %s"); params.append(section)
    if localisation:
        where.append("e.localisation = %s"); params.append(localisation)
    if type_doc:
        where.append("e.type_doc = %s"); params.append(type_doc)
    if etat_max is not None:
        where.append("e.etat_physique <= %s"); params.append(etat_max)
    if auteur:
        where.append("sz_auteur.valeur LIKE %s"); params.append(f"%{auteur}%")
    if cote:
        where.append("e.cote LIKE %s"); params.append(f"{cote}%")
    if collection:
        where.append("sz_coll.valeur LIKE %s"); params.append(f"%{collection}%")
    if seuil is not None:
        where.append("d.score >= %s"); params.append(seuil)
    if search:
        where.append("(sz_titre.valeur LIKE %s OR e.code_barres LIKE %s OR e.cote LIKE %s OR sz_auteur.valeur LIKE %s)")
        like = f"%{search}%"
        params += [like, like, like, like]

    where_sql = (" WHERE " + " AND ".join(where)) if where else ""

    # Count
    cur.execute(f"""
        SELECT COUNT(*) AS total
        FROM desherbage_scores d
        JOIN exemplaires e ON e.id = d.exemplaire_id
        LEFT JOIN zones z ON z.notice_id = d.notice_id AND z.code = '200'
        LEFT JOIN sous_zones sz_titre ON sz_titre.zone_id = z.id AND sz_titre.code = 'a'
        LEFT JOIN zones z_aut ON z_aut.notice_id = d.notice_id AND z_aut.code = '700'
        LEFT JOIN sous_zones sz_auteur ON sz_auteur.zone_id = z_aut.id AND sz_auteur.code = 'a'
        LEFT JOIN zones z_coll ON z_coll.notice_id = d.notice_id AND z_coll.code = '225'
        LEFT JOIN sous_zones sz_coll ON sz_coll.zone_id = z_coll.id AND sz_coll.code = 'a'
        {where_sql}
    """, params[:])
    total = cur.fetchone()["total"]

    # Data
    cur.execute(f"""
        SELECT d.exemplaire_id, d.notice_id, d.score, d.detail,
               d.dernier_pret, d.nb_prets, d.nb_exemplaires_reseau,
               d.dernier_exemplaire, d.fait_partie_serie, d.reservations_actives,
               d.proba_reemprunt, d.calculated_at,
               e.code_barres, e.cote, e.section, e.localisation, e.type_doc,
               e.date_acquisition, e.etat_physique, e.site_id, e.statut,
               COALESCE(sz_titre.valeur, '[sans titre]') AS titre,
               COALESCE(sz_auteur.valeur, '') AS auteur,
               COALESCE(sz_collection.valeur, '') AS collection,
               s.nom AS site_nom
        FROM desherbage_scores d
        JOIN exemplaires e ON e.id = d.exemplaire_id
        LEFT JOIN zones z ON z.notice_id = d.notice_id AND z.code = '200'
        LEFT JOIN sous_zones sz_titre ON sz_titre.zone_id = z.id AND sz_titre.code = 'a'
        LEFT JOIN zones z2 ON z2.notice_id = d.notice_id AND z2.code = '700'
        LEFT JOIN sous_zones sz_auteur ON sz_auteur.zone_id = z2.id AND sz_auteur.code = 'a'
        LEFT JOIN zones z_coll2 ON z_coll2.notice_id = d.notice_id AND z_coll2.code = '225'
        LEFT JOIN sous_zones sz_collection ON sz_collection.zone_id = z_coll2.id AND sz_collection.code = 'a'
        LEFT JOIN sites s ON s.id = e.site_id
        {where_sql}
        ORDER BY {_sort_clause(sort_key, sort_dir)}
        LIMIT %s OFFSET %s
    """, params + [limit, offset])
    items = cur.fetchall()

    # Parse JSON detail
    for item in items:
        if isinstance(item.get("detail"), str):
            try:
                item["detail"] = json.loads(item["detail"])
            except:
                pass
        # Dates
        for k in ("dernier_pret", "date_acquisition", "calculated_at"):
            if item.get(k):
                item[k] = str(item[k])

    # Facettes
    facets_sql = f"""
        SELECT
            e.section, e.localisation, e.type_doc, e.etat_physique, s.nom AS site_nom, e.site_id
        FROM desherbage_scores d
        JOIN exemplaires e ON e.id = d.exemplaire_id
        LEFT JOIN sites s ON s.id = e.site_id
    """
    cur.execute(facets_sql)
    facet_rows = cur.fetchall()
    facets = {"section": {}, "localisation": {}, "type_doc": {}, "etat_physique": {}, "site": {}}
    etat_labels = {5: "Neuf", 4: "Bon", 3: "Usé", 2: "Abîmé", 1: "Impropre"}
    for fr in facet_rows:
        for key in ("section", "localisation", "type_doc"):
            v = fr.get(key)
            if v: facets[key][v] = facets[key].get(v, 0) + 1
        ep = fr.get("etat_physique")
        if ep:
            label = etat_labels.get(ep, str(ep))
            facets["etat_physique"][label] = facets["etat_physique"].get(label, 0) + 1
        sn = fr.get("site_nom")
        if sn: facets["site"][sn] = facets["site"].get(sn, 0) + 1

    cur.close()
    return {"items": items, "total": total, "facets": facets}


@router.get("/stats", summary="Statistiques de désherbage",
    description="Répartition des scores par tranche (0-20 vert, 20-40, 40-60, 60-80, 80-100 rouge) + date du dernier calcul.")
def stats_desherbage(conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT
            SUM(score < 20) AS vert,
            SUM(score >= 20 AND score < 40) AS vert_clair,
            SUM(score >= 40 AND score < 60) AS orange,
            SUM(score >= 60 AND score < 80) AS rouge_clair,
            SUM(score >= 80) AS rouge,
            COUNT(*) AS total,
            MAX(calculated_at) AS dernier_calcul
        FROM desherbage_scores
    """)
    row = cur.fetchone()
    cur.close()
    if row and row.get("dernier_calcul"):
        row["dernier_calcul"] = str(row["dernier_calcul"])
    return row or {}


# ── Désherbage périodiques (conservation) ────────────────────────────────────

@router.get("/periodiques",
    summary="Numéros de périodiques à désherber",
    description="Liste les numéros de périodiques dont la date de réception dépasse la durée de conservation définie sur l'abonnement.")
def desherbage_periodiques(
    site_id: Optional[int] = Query(None),
    conn=Depends(get_db), _=Depends(get_current_user)
):
    cur = conn.cursor(dictionary=True)
    where, params = [], []
    if site_id:
        where.append("a.site_id = %s")
        params.append(site_id)

    site_filter = f"AND {' AND '.join(where)}" if where else ""

    cur.execute(f"""
        SELECT n.id AS numero_id, n.label, n.date_reception, n.statut,
               a.id AS abonnement_id, a.notice_id, a.site_id, a.cote,
               a.conservation_duree, a.conservation_unite,
               COALESCE(sz.valeur, '[sans titre]') AS titre,
               s.nom AS site_nom,
               CASE
                   WHEN a.conservation_unite = 'mois' THEN DATE_ADD(n.date_reception, INTERVAL a.conservation_duree MONTH)
                   WHEN a.conservation_unite = 'annees' THEN DATE_ADD(n.date_reception, INTERVAL a.conservation_duree YEAR)
                   ELSE NULL
               END AS date_fin_conservation
        FROM periodiques_numeros n
        JOIN periodiques_abonnements a ON a.id = n.abonnement_id
        LEFT JOIN zones z ON z.notice_id = a.notice_id AND z.code = '200'
        LEFT JOIN sous_zones sz ON sz.zone_id = z.id AND sz.code = 'a'
        LEFT JOIN sites s ON s.id = a.site_id
        WHERE n.statut = 'arrive'
          AND a.conservation_unite != 'indefini'
          AND a.conservation_duree IS NOT NULL
          AND a.conservation_duree > 0
          AND n.date_reception IS NOT NULL
          {site_filter}
        HAVING date_fin_conservation < CURDATE()
        ORDER BY titre, a.site_id, n.date_reception
    """, params)
    rows = cur.fetchall()
    cur.close()
    for r in rows:
        if r.get("date_reception"): r["date_reception"] = str(r["date_reception"])
        if r.get("date_fin_conservation"): r["date_fin_conservation"] = str(r["date_fin_conservation"])
    return rows
