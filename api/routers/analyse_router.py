"""
Analyse croisée — datasets plats par mesure avec filtre temporel.
"""
import json
from fastapi import APIRouter, Depends, Query, HTTPException
from typing import Optional
from pydantic import BaseModel
from datetime import date, datetime, timedelta
from decimal import Decimal
from db import get_db
from services import perimetre
from auth import get_current_user

router = APIRouter(prefix="/api/analyse", tags=["analyse"])


def _serialize(val):
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(val, date):
        return val.strftime("%Y-%m-%d")
    if isinstance(val, timedelta):
        return val.days
    if isinstance(val, Decimal):
        return float(val)
    if isinstance(val, bytes):
        return val.decode("utf-8", errors="replace")
    return val


# ── Dimensions communes (sous-zones UNIMARC) ─────────────────────────────────

_UNIMARC_JOINS = """
LEFT JOIN zones z_titre   ON z_titre.notice_id = n.id AND z_titre.code = '200'
LEFT JOIN sous_zones sz_titre ON sz_titre.zone_id = z_titre.id AND sz_titre.code = 'a'
LEFT JOIN zones z_auteur  ON z_auteur.notice_id = n.id AND z_auteur.code = '700'
LEFT JOIN sous_zones sz_auteur ON sz_auteur.zone_id = z_auteur.id AND sz_auteur.code = 'a'
LEFT JOIN zones z_editeur ON z_editeur.notice_id = n.id AND z_editeur.code = '210'
LEFT JOIN sous_zones sz_editeur ON sz_editeur.zone_id = z_editeur.id AND sz_editeur.code = 'c'
LEFT JOIN sous_zones sz_date_pub ON sz_date_pub.zone_id = z_editeur.id AND sz_date_pub.code = 'd'
LEFT JOIN zones z_coll    ON z_coll.notice_id = n.id AND z_coll.code = '225'
LEFT JOIN sous_zones sz_collection ON sz_collection.zone_id = z_coll.id AND sz_collection.code = 'a'
LEFT JOIN zones z_sujet   ON z_sujet.notice_id = n.id AND z_sujet.code = '606'
LEFT JOIN sous_zones sz_sujet ON sz_sujet.zone_id = z_sujet.id AND sz_sujet.code = 'a'
LEFT JOIN zones z_langue  ON z_langue.notice_id = n.id AND z_langue.code = '101'
LEFT JOIN sous_zones sz_langue ON sz_langue.zone_id = z_langue.id AND sz_langue.code = 'a'
"""

_UNIMARC_COLS = """
  COALESCE(sz_titre.valeur, '[sans titre]')  AS titre,
  sz_auteur.valeur                           AS auteur,
  sz_editeur.valeur                          AS editeur,
  sz_date_pub.valeur                         AS date_publication,
  sz_collection.valeur                       AS collection_editoriale,
  sz_sujet.valeur                            AS sujet_principal,
  sz_langue.valeur                           AS langue,
"""

_USAGER_DIMS = """
  u.type_usager,
  CASE WHEN u.date_naissance IS NOT NULL THEN
    CASE
      WHEN TIMESTAMPDIFF(YEAR, u.date_naissance, {date_ref}) < 4  THEN '0-3 ans'
      WHEN TIMESTAMPDIFF(YEAR, u.date_naissance, {date_ref}) < 12 THEN '4-11 ans'
      WHEN TIMESTAMPDIFF(YEAR, u.date_naissance, {date_ref}) < 18 THEN '12-17 ans'
      WHEN TIMESTAMPDIFF(YEAR, u.date_naissance, {date_ref}) < 26 THEN '18-25 ans'
      WHEN TIMESTAMPDIFF(YEAR, u.date_naissance, {date_ref}) < 40 THEN '26-39 ans'
      WHEN TIMESTAMPDIFF(YEAR, u.date_naissance, {date_ref}) < 60 THEN '40-59 ans'
      WHEN TIMESTAMPDIFF(YEAR, u.date_naissance, {date_ref}) < 75 THEN '60-74 ans'
      ELSE '75 ans et +'
    END
    ELSE 'Inconnu'
  END                                        AS tranche_age,
  CASE WHEN u.date_naissance IS NOT NULL THEN
    CASE
      WHEN TIMESTAMPDIFF(YEAR, u.date_naissance, {date_ref}) < 18 THEN 'Jeunesse'
      ELSE 'Adulte'
    END
    ELSE 'Inconnu'
  END                                        AS public_cible,
  u.ville                                    AS ville_usager,
  u.code_postal                              AS cp_usager,
  ta.nom                                     AS type_abonnement,
"""

_USAGER_JOINS = """
LEFT JOIN usagers u       ON {usager_fk}
LEFT JOIN types_abonnement ta ON u.type_abonnement_id = ta.id
"""

# ── Dimensions des mesures assises sur le prêt ───────────────────────────────
#
# Un prêt rendu perd son emprunteur au terme de la durée de rétention. Les
# dimensions qui le décrivent viennent donc de la ligne de prêt elle-même, où
# elles ont été relevées au moment de la transaction, et non d'une jointure vers
# le compte : celle-ci ne rend plus rien passé quelques mois, et le rapport
# d'activité porte précisément sur l'année écoulée. La jointure sert encore de
# recours pour les prêts antérieurs à la reprise, jamais l'inverse.
#
# La ville et le code postal restent des données du compte : ils ne sont pas
# recopiés sur le prêt et disparaissent avec lui, ce qui est voulu.
_USAGER_DIMS_PRET = """
  COALESCE(p.usager_type_usager, u.type_usager)  AS type_usager,
  COALESCE(p.usager_tranche_age,
    CASE WHEN u.date_naissance IS NOT NULL THEN
      CASE
        WHEN TIMESTAMPDIFF(YEAR, u.date_naissance, {date_ref}) < 4  THEN '0-3 ans'
        WHEN TIMESTAMPDIFF(YEAR, u.date_naissance, {date_ref}) < 12 THEN '4-11 ans'
        WHEN TIMESTAMPDIFF(YEAR, u.date_naissance, {date_ref}) < 18 THEN '12-17 ans'
        WHEN TIMESTAMPDIFF(YEAR, u.date_naissance, {date_ref}) < 26 THEN '18-25 ans'
        WHEN TIMESTAMPDIFF(YEAR, u.date_naissance, {date_ref}) < 40 THEN '26-39 ans'
        WHEN TIMESTAMPDIFF(YEAR, u.date_naissance, {date_ref}) < 60 THEN '40-59 ans'
        WHEN TIMESTAMPDIFF(YEAR, u.date_naissance, {date_ref}) < 75 THEN '60-74 ans'
        ELSE '75 ans et +'
      END
      ELSE 'Inconnu'
    END)                                         AS tranche_age,
  COALESCE(p.usager_public_cible,
    CASE WHEN u.date_naissance IS NOT NULL THEN
      CASE
        WHEN TIMESTAMPDIFF(YEAR, u.date_naissance, {date_ref}) < 18 THEN 'Jeunesse'
        ELSE 'Adulte'
      END
      ELSE 'Inconnu'
    END)                                         AS public_cible,
  u.ville                                        AS ville_usager,
  u.code_postal                                  AS cp_usager,
  COALESCE(p.usager_type_abonnement, ta.nom)     AS type_abonnement,
  COALESCE(p.usager_categorie_population, '')    AS categorie_population,
  COALESCE(p.usager_composante, '')              AS composante,
  COALESCE(p.usager_niveau_etude, '')            AS niveau_etude,
  COALESCE(p.usager_diplome, '')                 AS diplome,
  CASE WHEN p.usager_id IS NULL THEN 'Oui' ELSE 'Non' END AS pret_anonymise,
"""


# ── SQL par mesure ────────────────────────────────────────────────────────────

def _sql_prets(du: Optional[str], au: Optional[str]) -> tuple[str, list]:
    params = []
    where = []
    if du:
        where.append("p.date_pret >= %s")
        params.append(du)
    if au:
        where.append("p.date_pret <= %s")
        params.append(au)
    where_clause = ("WHERE " + " AND ".join(where)) if where else ""

    sql = f"""
SELECT
  p.date_pret,
  p.statut                                          AS statut_pret,
  p.nb_prolongations,
  MONTH(p.date_pret)                                AS mois,
  YEAR(p.date_pret)                                 AS annee,
  CONCAT(YEAR(p.date_pret),'-T',QUARTER(p.date_pret)) AS trimestre,
  ELT(DAYOFWEEK(p.date_pret),
      'Dimanche','Lundi','Mardi','Mercredi',
      'Jeudi','Vendredi','Samedi')                  AS jour_semaine,
  HOUR(p.created_at)                                AS heure_pret,
  CASE
    WHEN p.date_retour_effective IS NOT NULL
         AND p.date_retour_effective > p.date_retour_prevue
    THEN 'Oui' ELSE 'Non'
  END                                               AS en_retard,
  CASE WHEN p.date_retour_effective IS NOT NULL
    THEN DATEDIFF(p.date_retour_effective, p.date_pret)
    ELSE NULL
  END                                               AS duree_pret_jours,
  ex.section, ex.type_doc, ex.mode_acquisition, ex.cote, ex.localisation,
  SUBSTRING_INDEX(ex.cote, ' ', 1) AS debut_cote,
  COALESCE(f_analyse.nom, '') AS fonds,
  ex.prix, YEAR(ex.date_acquisition)                AS annee_acquisition,
  {_UNIMARC_COLS}
  {_USAGER_DIMS_PRET.format(date_ref='p.date_pret')}
  s_pret.nom                                        AS site_pret,
  s_ex.nom                                          AS site_exemplaire
FROM prets p
JOIN exemplaires ex       ON p.exemplaire_id = ex.id
JOIN notices n            ON ex.notice_id = n.id
{_UNIMARC_JOINS}
{_USAGER_JOINS.format(usager_fk='p.usager_id = u.id')}
LEFT JOIN sites s_pret    ON p.site_pret_id = s_pret.id
LEFT JOIN sites s_ex      ON ex.site_id = s_ex.id
LEFT JOIN fonds f_analyse  ON ex.fonds_id = f_analyse.id
{where_clause}
"""
    return sql, params


def _sql_retours(du: Optional[str], au: Optional[str]) -> tuple[str, list]:
    params = []
    where = ["p.date_retour_effective IS NOT NULL"]
    if du:
        where.append("p.date_retour_effective >= %s")
        params.append(du)
    if au:
        where.append("p.date_retour_effective <= %s")
        params.append(au)
    where_clause = "WHERE " + " AND ".join(where)

    sql = f"""
SELECT
  p.date_retour_effective                           AS date_retour,
  MONTH(p.date_retour_effective)                    AS mois,
  YEAR(p.date_retour_effective)                     AS annee,
  CONCAT(YEAR(p.date_retour_effective),'-T',QUARTER(p.date_retour_effective)) AS trimestre,
  ELT(DAYOFWEEK(p.date_retour_effective),
      'Dimanche','Lundi','Mardi','Mercredi',
      'Jeudi','Vendredi','Samedi')                  AS jour_semaine,
  DATEDIFF(p.date_retour_effective, p.date_pret)    AS duree_pret_jours,
  CASE WHEN p.date_retour_effective > p.date_retour_prevue THEN 'Oui' ELSE 'Non' END AS en_retard,
  p.nb_prolongations,
  ex.section, ex.type_doc, ex.mode_acquisition, ex.cote, ex.localisation,
  SUBSTRING_INDEX(ex.cote, ' ', 1) AS debut_cote,
  COALESCE(f_analyse.nom, '') AS fonds,
  {_UNIMARC_COLS}
  {_USAGER_DIMS_PRET.format(date_ref='p.date_retour_effective')}
  s_pret.nom                                        AS site_pret,
  s_ex.nom                                          AS site_exemplaire
FROM prets p
JOIN exemplaires ex       ON p.exemplaire_id = ex.id
JOIN notices n            ON ex.notice_id = n.id
{_UNIMARC_JOINS}
{_USAGER_JOINS.format(usager_fk='p.usager_id = u.id')}
LEFT JOIN sites s_pret    ON p.site_pret_id = s_pret.id
LEFT JOIN sites s_ex      ON ex.site_id = s_ex.id
LEFT JOIN fonds f_analyse  ON ex.fonds_id = f_analyse.id
{where_clause}
"""
    return sql, params


def _sql_exemplaires(du: Optional[str], au: Optional[str]) -> tuple[str, list]:
    params = []
    where = ["ex.statut != 'desherbee'"]
    if du:
        where.append("ex.date_acquisition >= %s")
        params.append(du)
    if au:
        where.append("ex.date_acquisition <= %s")
        params.append(au)
    where_clause = "WHERE " + " AND ".join(where)

    sql = f"""
SELECT
  ex.section, ex.type_doc, ex.mode_acquisition, ex.cote, ex.localisation,
  SUBSTRING_INDEX(ex.cote, ' ', 1) AS debut_cote,
  COALESCE(f_analyse.nom, '') AS fonds,
  ex.statut                                         AS statut_exemplaire,
  CASE WHEN ex.pret_possible = 1 THEN 'Oui' ELSE 'Non' END AS pretable,
  CASE WHEN ex.reservable = 1 THEN 'Oui' ELSE 'Non' END AS reservable,
  ex.prix,
  ex.date_acquisition,
  YEAR(ex.date_acquisition)                         AS annee_acquisition,
  {_UNIMARC_COLS}
  n.type_doc                                        AS type_notice,
  s.nom                                             AS site
FROM exemplaires ex
LEFT JOIN fonds f_analyse ON ex.fonds_id = f_analyse.id
JOIN notices n ON ex.notice_id = n.id
{_UNIMARC_JOINS}
LEFT JOIN sites s ON ex.site_id = s.id
{where_clause}
"""
    return sql, params


def _sql_notices(du: Optional[str], au: Optional[str]) -> tuple[str, list]:
    params = []
    where = ["n.statut = 'valide'"]
    if du:
        where.append("n.created_at >= %s")
        params.append(du)
    if au:
        where.append("n.created_at <= %s")
        params.append(au)
    where_clause = "WHERE " + " AND ".join(where)

    sql = f"""
SELECT
  n.type_doc,
  YEAR(n.created_at)                                AS annee_creation,
  MONTH(n.created_at)                               AS mois_creation,
  {_UNIMARC_COLS}
  (SELECT COUNT(*) FROM exemplaires e2 WHERE e2.notice_id = n.id AND e2.statut != 'desherbee') AS nb_exemplaires
FROM notices n
{_UNIMARC_JOINS}
{where_clause}
"""
    return sql, params


def _sql_reservations(du: Optional[str], au: Optional[str]) -> tuple[str, list]:
    params = []
    where = []
    if du:
        where.append("r.date_resa >= %s")
        params.append(du)
    if au:
        where.append("r.date_resa <= %s")
        params.append(au)
    where_clause = ("WHERE " + " AND ".join(where)) if where else ""

    sql = f"""
SELECT
  r.statut                                          AS statut_resa,
  DATE(r.date_resa)                                 AS date_resa,
  MONTH(r.date_resa)                                AS mois,
  YEAR(r.date_resa)                                 AS annee,
  ELT(DAYOFWEEK(r.date_resa),
      'Dimanche','Lundi','Mardi','Mercredi',
      'Jeudi','Vendredi','Samedi')                  AS jour_semaine,
  ex.section, ex.type_doc, ex.mode_acquisition, ex.localisation,
  SUBSTRING_INDEX(ex.cote, ' ', 1) AS debut_cote,
  COALESCE(f_analyse.nom, '') AS fonds,
  {_UNIMARC_COLS}
  {_USAGER_DIMS.format(date_ref='r.date_resa')}
  s.nom                                             AS site_resa
FROM reservations r
LEFT JOIN exemplaires ex  ON r.exemplaire_id = ex.id
LEFT JOIN notices n       ON r.notice_id = n.id
LEFT JOIN fonds f_analyse ON ex.fonds_id = f_analyse.id
{_UNIMARC_JOINS}
{_USAGER_JOINS.format(usager_fk='r.usager_id = u.id')}
LEFT JOIN sites s         ON r.site_id = s.id
{where_clause}
"""
    return sql, params


def _sql_usagers(du: Optional[str], au: Optional[str]) -> tuple[str, list]:
    params = []
    where = []
    if du:
        where.append("u.date_inscription >= %s")
        params.append(du)
    if au:
        where.append("u.date_inscription <= %s")
        params.append(au)
    where_clause = ("WHERE " + " AND ".join(where)) if where else ""

    sql = f"""
SELECT
  u.type_usager,
  u.ville,
  u.code_postal,
  u.date_inscription,
  YEAR(u.date_inscription)                          AS annee_inscription,
  MONTH(u.date_inscription)                         AS mois_inscription,
  CASE WHEN u.date_expiration >= CURDATE() THEN 'Actif' ELSE 'Expiré' END AS statut_abo,
  CASE WHEN u.date_naissance IS NOT NULL THEN
    CASE
      WHEN TIMESTAMPDIFF(YEAR, u.date_naissance, CURDATE()) < 4  THEN '0-3 ans'
      WHEN TIMESTAMPDIFF(YEAR, u.date_naissance, CURDATE()) < 12 THEN '4-11 ans'
      WHEN TIMESTAMPDIFF(YEAR, u.date_naissance, CURDATE()) < 18 THEN '12-17 ans'
      WHEN TIMESTAMPDIFF(YEAR, u.date_naissance, CURDATE()) < 26 THEN '18-25 ans'
      WHEN TIMESTAMPDIFF(YEAR, u.date_naissance, CURDATE()) < 40 THEN '26-39 ans'
      WHEN TIMESTAMPDIFF(YEAR, u.date_naissance, CURDATE()) < 60 THEN '40-59 ans'
      WHEN TIMESTAMPDIFF(YEAR, u.date_naissance, CURDATE()) < 75 THEN '60-74 ans'
      ELSE '75 ans et +'
    END
    ELSE 'Inconnu'
  END                                               AS tranche_age,
  CASE WHEN u.date_naissance IS NOT NULL THEN
    CASE
      WHEN TIMESTAMPDIFF(YEAR, u.date_naissance, CURDATE()) < 18 THEN 'Jeunesse'
      ELSE 'Adulte'
    END
    ELSE 'Inconnu'
  END                                               AS public_cible,
  ta.nom                                            AS type_abonnement,
  u.actif,
  s.nom                                             AS site_inscription
FROM usagers u
LEFT JOIN types_abonnement ta ON u.type_abonnement_id = ta.id
LEFT JOIN sites s ON u.site_id = s.id
{where_clause}
"""
    return sql, params


_MEASURES = {
    "prets":        ("Prêts",         _sql_prets),
    "retours":      ("Retours",       _sql_retours),
    "exemplaires":  ("Exemplaires",   _sql_exemplaires),
    "notices":      ("Notices",       _sql_notices),
    "reservations": ("Réservations",  _sql_reservations),
    "usagers":      ("Usagers",       _sql_usagers),
}


@router.get("/measures")
def list_measures(user=Depends(get_current_user)):
    return [{"key": k, "label": v[0]} for k, v in _MEASURES.items()]


@router.get("/dataset")
def get_dataset(
    measure: str = Query("prets"),
    du: Optional[str] = Query(None, description="Date début YYYY-MM-DD"),
    au: Optional[str] = Query(None, description="Date fin YYYY-MM-DD"),
    limit: int = Query(100000, ge=1, le=500000),
    conn=Depends(get_db),
    user=Depends(get_current_user),
):
    if measure not in _MEASURES:
        from fastapi import HTTPException
        raise HTTPException(400, f"Mesure inconnue : {measure}")

    label, sql_fn = _MEASURES[measure]
    sql, params = sql_fn(du, au)
    sql += f" LIMIT {limit}"

    cur = conn.cursor()
    cur.execute(sql, params)
    columns = [desc[0] for desc in cur.description]
    rows = cur.fetchall()
    cur.close()

    data = [{col: _serialize(val) for col, val in zip(columns, row)} for row in rows]
    data = _bornees_au_perimetre(conn, data, perimetre.sites_du_compte(conn, user))

    return {
        "measure": measure,
        "measure_label": label,
        "du": du,
        "au": au,
        "count": len(data),
        "columns": columns,
        "data": data,
    }


# -- Rapports sauvegardes --

class RapportIn(BaseModel):
    titre: str
    commentaire: Optional[str] = None
    config: dict


@router.get("/rapports")
def list_rapports(conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("""
        SELECT r.id, r.titre, r.commentaire, r.created_at, r.updated_at,
               u.nom, u.prenom
        FROM analyse_rapports r
        LEFT JOIN utilisateurs u ON r.created_by = u.id
        ORDER BY r.updated_at DESC
    """)
    rows = cur.fetchall()
    cur.close()
    return [
        {
            "id": row[0],
            "titre": row[1],
            "commentaire": row[2],
            "created_at": _serialize(row[3]),
            "updated_at": _serialize(row[4]),
            "created_by_nom": row[5],
            "created_by_prenom": row[6],
        }
        for row in rows
    ]


@router.post("/rapports", status_code=201)
def create_rapport(body: RapportIn, conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO analyse_rapports (titre, commentaire, config, created_by) VALUES (%s, %s, %s, %s)",
        (body.titre, body.commentaire, json.dumps(body.config), int(user["sub"])),
    )
    conn.commit()
    new_id = cur.lastrowid
    cur.close()
    return {"id": new_id, "titre": body.titre}


@router.get("/rapports/{rapport_id}")
def get_rapport(rapport_id: int, conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("""
        SELECT r.id, r.titre, r.commentaire, r.config, r.created_at, r.updated_at,
               r.created_by, u.nom, u.prenom
        FROM analyse_rapports r
        LEFT JOIN utilisateurs u ON r.created_by = u.id
        WHERE r.id = %s
    """, (rapport_id,))
    row = cur.fetchone()
    cur.close()
    if not row:
        raise HTTPException(status_code=404, detail="Rapport non trouve")
    config_raw = row[3]
    config = json.loads(config_raw) if isinstance(config_raw, str) else config_raw
    return {
        "id": row[0],
        "titre": row[1],
        "commentaire": row[2],
        "config": config,
        "created_at": _serialize(row[4]),
        "updated_at": _serialize(row[5]),
        "created_by": row[6],
        "created_by_nom": row[7],
        "created_by_prenom": row[8],
    }


@router.put("/rapports/{rapport_id}")
def update_rapport(rapport_id: int, body: RapportIn, conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute(
        "UPDATE analyse_rapports SET titre=%s, commentaire=%s, config=%s WHERE id=%s",
        (body.titre, body.commentaire, json.dumps(body.config), rapport_id),
    )
    conn.commit()
    if cur.rowcount == 0:
        cur.close()
        raise HTTPException(status_code=404, detail="Rapport non trouve")
    cur.close()
    return {"id": rapport_id, "titre": body.titre}


@router.delete("/rapports/{rapport_id}", status_code=204)
def delete_rapport(rapport_id: int, conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("DELETE FROM analyse_rapports WHERE id=%s", (rapport_id,))
    conn.commit()
    if cur.rowcount == 0:
        cur.close()
        raise HTTPException(status_code=404, detail="Rapport non trouve")
    cur.close()


# ── Planification (cron) des rapports sauvegardés ─────────────────────────────
import csv as _csv, io as _io, os as _os, smtplib as _smtplib
from email.message import EmailMessage


class PlanifIn(BaseModel):
    frequence: str = "mensuel"        # quotidien | hebdomadaire | mensuel
    jour: Optional[int] = None        # 1-7 (hebdo) ou 1-28 (mensuel)
    heure: int = 7
    destinataires: str                # emails séparés par , ou ;
    format: str = "csv"
    actif: bool = True


_COLONNES_SITE = ("site_pret", "site_exemplaire", "site", "site_resa", "site_inscription")


def _bornees_au_perimetre(conn, lignes: list, sites) -> list:
    """Garde les lignes d'un jeu de données qui touchent une bibliothèque de l'agent."""
    if sites is None:
        return lignes
    filtre, valeurs = perimetre.clause(sites, "id")
    cur = conn.cursor()
    cur.execute(f"SELECT nom FROM sites WHERE {filtre}", valeurs)
    noms = {l[0] for l in cur.fetchall()}
    cur.close()
    return [l for l in lignes if any(l.get(c) in noms for c in _COLONNES_SITE)]


def executer_config(conn, config: dict, sites=None):
    """Rejoue un rapport sauvegardé → (colonnes, lignes de dicts). Réutilisé par le cron."""
    measure = (config or {}).get("measure", "prets")
    du = (config or {}).get("du")
    au = (config or {}).get("au")
    if measure not in _MEASURES:
        raise ValueError(f"Mesure inconnue : {measure}")
    _label, sql_fn = _MEASURES[measure]
    sql, params = sql_fn(du, au)
    sql += " LIMIT 500000"
    cur = conn.cursor()
    cur.execute(sql, params)
    cols = [d[0] for d in cur.description]
    rows = [{c: _serialize(v) for c, v in zip(cols, r)} for r in cur.fetchall()]
    cur.close()
    return cols, _bornees_au_perimetre(conn, rows, sites)


def _rapport_csv(cols, rows) -> bytes:
    buf = _io.StringIO()
    buf.write("﻿")  # BOM UTF-8 (compatibilité Excel)
    w = _csv.DictWriter(buf, fieldnames=cols, delimiter=";", extrasaction="ignore")
    w.writeheader()
    for r in rows:
        w.writerow(r)
    return buf.getvalue().encode("utf-8")


def _emails(dest: str) -> list:
    return [e.strip() for e in (dest or "").replace(";", ",").split(",") if e.strip()]


def _envoyer_rapport(destinataires: list, titre: str, contenu: bytes, filename: str):
    host = _os.getenv("SMTP_HOST", "")
    if not host:
        raise RuntimeError("SMTP non configuré (SMTP_HOST)")
    port = int(_os.getenv("SMTP_PORT", "587"))
    user = _os.getenv("SMTP_USER", "")
    pwd = _os.getenv("SMTP_PASS", "")
    sender = _os.getenv("SMTP_FROM", user)
    msg = EmailMessage()
    msg["Subject"] = f"[Rapport] {titre}"
    msg["From"] = sender
    msg["To"] = ", ".join(destinataires)
    msg.set_content(f"Veuillez trouver ci-joint le rapport « {titre} » généré automatiquement par QuadriSIGB.")
    msg.add_attachment(contenu, maintype="text", subtype="csv", filename=filename)
    with _smtplib.SMTP(host, port, timeout=20) as s:
        s.starttls()
        if user:
            s.login(user, pwd)
        s.send_message(msg)


def executer_planification(conn, planif: dict) -> int:
    """Génère le rapport de la planification et l'envoie par e-mail. Retourne le nb de lignes."""
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT titre, config FROM analyse_rapports WHERE id=%s", (planif["rapport_id"],))
    rap = cur.fetchone()
    cur.close()
    if not rap:
        raise ValueError("Rapport introuvable")
    config = rap["config"] if isinstance(rap["config"], dict) else json.loads(rap["config"])
    # Le rapport s'envoie avec le périmètre actuel du compte qui l'a programmé.
    cols, rows = executer_config(conn, config, perimetre.sites_du_compte_id(conn, planif.get("created_by")))
    dest = _emails(planif["destinataires"])
    if not dest:
        raise ValueError("Aucun destinataire")
    fname = (rap["titre"].replace(" ", "_")[:50] or "rapport") + ".csv"
    _envoyer_rapport(dest, rap["titre"], _rapport_csv(cols, rows), fname)
    return len(rows)


def _planif_row(r: dict) -> dict:
    for k in ("last_run_at", "created_at"):
        if r.get(k):
            r[k] = r[k].isoformat()
    r["actif"] = bool(r["actif"])
    return r


@router.get("/planifications")
def list_planifications(conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute("""SELECT p.*, r.titre AS rapport_titre FROM rapport_planifications p
                   JOIN analyse_rapports r ON r.id=p.rapport_id ORDER BY p.created_at DESC""")
    rows = [_planif_row(r) for r in cur.fetchall()]
    cur.close()
    return rows


@router.post("/rapports/{rapport_id}/planifications", status_code=201)
def create_planif(rapport_id: int, body: PlanifIn, conn=Depends(get_db), user=Depends(get_current_user)):
    if body.frequence not in ("quotidien", "hebdomadaire", "mensuel"):
        raise HTTPException(400, "Fréquence invalide")
    if not _emails(body.destinataires):
        raise HTTPException(400, "Au moins un destinataire requis")
    cur = conn.cursor()
    cur.execute("SELECT id FROM analyse_rapports WHERE id=%s", (rapport_id,))
    if not cur.fetchone():
        cur.close(); raise HTTPException(404, "Rapport introuvable")
    cur.execute("""INSERT INTO rapport_planifications
        (rapport_id, frequence, jour, heure, destinataires, format, actif, created_by)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
        (rapport_id, body.frequence, body.jour, body.heure, body.destinataires,
         body.format, int(body.actif), int(user["sub"])))
    conn.commit()
    pid = cur.lastrowid
    cur.close()
    return {"id": pid}


@router.put("/planifications/{pid}")
def update_planif(pid: int, body: PlanifIn, conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("""UPDATE rapport_planifications SET frequence=%s, jour=%s, heure=%s,
                   destinataires=%s, format=%s, actif=%s WHERE id=%s""",
                (body.frequence, body.jour, body.heure, body.destinataires,
                 body.format, int(body.actif), pid))
    conn.commit()
    cur.close()
    return {"ok": True}


@router.delete("/planifications/{pid}")
def delete_planif(pid: int, conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("DELETE FROM rapport_planifications WHERE id=%s", (pid,))
    conn.commit()
    cur.close()
    return {"ok": True}


@router.post("/planifications/{pid}/executer")
def run_planif_now(pid: int, conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM rapport_planifications WHERE id=%s", (pid,))
    p = cur.fetchone()
    cur.close()
    if not p:
        raise HTTPException(404, "Planification introuvable")
    try:
        n = executer_planification(conn, p)
        cur = conn.cursor()
        cur.execute("UPDATE rapport_planifications SET last_run_at=NOW(), derniere_erreur=NULL WHERE id=%s", (pid,))
        conn.commit(); cur.close()
        return {"ok": True, "lignes": n}
    except Exception as e:
        cur = conn.cursor()
        cur.execute("UPDATE rapport_planifications SET derniere_erreur=%s WHERE id=%s", (str(e)[:500], pid))
        conn.commit(); cur.close()
        raise HTTPException(400, f"Échec : {e}")
