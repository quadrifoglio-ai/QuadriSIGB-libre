"""
Fréquentation physique des bibliothèques — saisie manuelle des entrées par
site et par jour. Alimente le rapport mensuel (KPI Entrées) et les futures
analyses météo × fréquentation.

Volontairement simple : un formulaire calendrier, pas de webhook ni d'import
multi-formats. Les connecteurs Bibliotheca / Nedap / etc. pourront écrire
dans la même table le jour où ils existent.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from typing import Optional
from datetime import date
import csv
import io

from db import get_db
from auth import get_current_user, require_module_admin


router = APIRouter(prefix="/api/frequentation", tags=["frequentation"])


# ── Schémas ───────────────────────────────────────────────────────────────────

class EntreeIn(BaseModel):
    date: date
    nb: int
    notes: Optional[str] = None


class BulkUpsertIn(BaseModel):
    site_id: int
    entrees: list[EntreeIn]


# ── Lecture ───────────────────────────────────────────────────────────────────

@router.get("", summary="Lire les entrées d'un site pour un mois")
def list_entrees(
    site_id: int = Query(...),
    annee: int = Query(..., ge=2000, le=2100),
    mois: int = Query(..., ge=1, le=12),
    conn=Depends(get_db),
    _=Depends(get_current_user),
):
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT date, nb, notes, saisie_par, saisie_le
        FROM entrees_quotidiennes
        WHERE site_id = %s
          AND YEAR(date) = %s
          AND MONTH(date) = %s
        ORDER BY date
    """, (site_id, annee, mois))
    rows = cur.fetchall()
    cur.close()
    for r in rows:
        r["date"] = str(r["date"])
        r["saisie_le"] = str(r["saisie_le"]) if r.get("saisie_le") else None
    return rows


@router.get("/recap", summary="Récapitulatif par mois sur 12 derniers mois")
def recap(
    site_id: int = Query(...),
    conn=Depends(get_db),
    _=Depends(get_current_user),
):
    """Total des entrées par mois pour les 12 derniers mois (coverage + volume)."""
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT DATE_FORMAT(date, '%Y-%m') AS mois,
               SUM(nb) AS total,
               COUNT(*) AS jours_saisis
        FROM entrees_quotidiennes
        WHERE site_id = %s
          AND date >= DATE_SUB(CURDATE(), INTERVAL 12 MONTH)
        GROUP BY mois
        ORDER BY mois
    """, (site_id,))
    rows = cur.fetchall()
    cur.close()
    return rows


# ── Écriture ──────────────────────────────────────────────────────────────────

@router.put("", summary="Upsert d'un lot d'entrées pour un site")
def upsert_entrees(body: BulkUpsertIn, conn=Depends(get_db),
                   user=Depends(require_module_admin("parametres"))):
    """Upsert : (site_id, date) unique, on remplace nb et notes."""
    if not body.entrees:
        return {"inserted": 0, "updated": 0}

    uid = int(user["sub"])
    cur = conn.cursor()
    # On ne distingue pas insert/update côté retour — upsert global
    for e in body.entrees:
        if e.nb < 0:
            continue
        cur.execute("""
            INSERT INTO entrees_quotidiennes (site_id, date, nb, saisie_par, notes)
            VALUES (%s, %s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE nb = %s, saisie_par = %s, notes = %s
        """, (body.site_id, e.date, e.nb, uid, e.notes,
              e.nb, uid, e.notes))
    conn.commit()
    cur.close()
    return {"ok": True, "count": len(body.entrees)}


@router.delete("/{site_id}/{date_iso}", summary="Supprimer une saisie")
def delete_entree(site_id: int, date_iso: str, conn=Depends(get_db),
                  _=Depends(require_module_admin("parametres"))):
    cur = conn.cursor()
    cur.execute("DELETE FROM entrees_quotidiennes WHERE site_id = %s AND date = %s",
                (site_id, date_iso))
    conn.commit()
    cur.close()
    return {"ok": True}


# ── Import CSV ────────────────────────────────────────────────────────────────

@router.post("/import-csv", summary="Import CSV minimaliste",
    description="Format attendu : une ligne d'en-tête optionnelle, puis `date;nb` (ou virgule). La date au format ISO (YYYY-MM-DD) ou DD/MM/YYYY. Le site_id est donné en paramètre, pas dans le CSV.")
async def import_csv(
    site_id: int = Query(...),
    contenu: str = Query(..., description="Contenu du CSV en texte brut"),
    conn=Depends(get_db),
    user=Depends(require_module_admin("parametres")),
):
    uid = int(user["sub"])
    # Détection du séparateur : ; ou ,
    sep = ";" if contenu.count(";") >= contenu.count(",") else ","
    reader = csv.reader(io.StringIO(contenu), delimiter=sep)

    cur = conn.cursor()
    inserted = 0
    errors = []

    for line_no, row in enumerate(reader, start=1):
        if not row or not row[0].strip():
            continue
        # Skip header si le premier champ n'est pas une date parsable
        date_val = None
        raw = row[0].strip()
        for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
            try:
                from datetime import datetime
                date_val = datetime.strptime(raw, fmt).date()
                break
            except ValueError:
                continue
        if date_val is None:
            if line_no == 1:
                continue  # probablement en-tête
            errors.append(f"Ligne {line_no} : date illisible « {raw} »")
            continue
        if len(row) < 2:
            errors.append(f"Ligne {line_no} : valeur manquante")
            continue
        try:
            nb = int(row[1].strip())
        except ValueError:
            errors.append(f"Ligne {line_no} : valeur non numérique « {row[1]} »")
            continue
        if nb < 0:
            continue
        cur.execute("""
            INSERT INTO entrees_quotidiennes (site_id, date, nb, saisie_par)
            VALUES (%s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE nb = %s, saisie_par = %s
        """, (site_id, date_val, nb, uid, nb, uid))
        inserted += 1

    conn.commit()
    cur.close()
    return {"inserted": inserted, "errors": errors}
