"""
Référentiels : sections/localisations par site + cotes validées.
"""
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from pydantic import BaseModel
from typing import Optional
from db import get_db
from auth import get_current_user, require_module_admin
import io, csv

router = APIRouter(prefix="/api/refs", tags=["refs"])


# ── Localisations ─────────────────────────────────────────────────────────────

class LocalisationIn(BaseModel):
    site_id: int
    section: str
    localisation: str


@router.get("/localisations")
def list_localisations(
    site_id: Optional[int] = None,
    include_used: Optional[str] = None,
    conn=Depends(get_db),
    _=Depends(get_current_user),
):
    cur = conn.cursor(dictionary=True)
    if site_id:
        cur.execute(
            "SELECT * FROM refs_localisation WHERE site_id=%s ORDER BY section, localisation",
            (site_id,)
        )
    else:
        cur.execute("SELECT * FROM refs_localisation ORDER BY site_id, section, localisation")
    rows = cur.fetchall()

    if include_used in ("1", "true"):
        # Fusion avec les paires (section, localisation) déjà utilisées en exemplaires
        # (utile si les refs_localisation du site sont vides — fallback suggestion)
        seen = {(r["section"], r["localisation"]) for r in rows}
        if site_id:
            cur.execute(
                "SELECT DISTINCT section, localisation FROM exemplaires "
                "WHERE (site_id=%s OR site_id IS NULL) "
                "AND section IS NOT NULL AND section != '' "
                "AND localisation IS NOT NULL AND localisation != ''",
                (site_id,)
            )
        else:
            cur.execute(
                "SELECT DISTINCT section, localisation FROM exemplaires "
                "WHERE section IS NOT NULL AND section != '' "
                "AND localisation IS NOT NULL AND localisation != ''"
            )
        for r in cur.fetchall():
            key = (r["section"], r["localisation"])
            if key not in seen:
                rows.append({"id": None, "site_id": site_id, "section": r["section"], "localisation": r["localisation"]})
                seen.add(key)
        rows.sort(key=lambda r: (r["section"], r["localisation"]))

    cur.close()
    return rows


@router.post("/localisations", status_code=201)
def create_localisation(data: LocalisationIn, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor()
    try:
        cur.execute(
            "INSERT INTO refs_localisation (site_id, section, localisation) VALUES (%s,%s,%s)",
            (data.site_id, data.section.strip(), data.localisation.strip())
        )
        new_id = cur.lastrowid
        conn.commit()
    except Exception as e:
        raise HTTPException(400, str(e))
    cur.close()
    return {"id": new_id, "site_id": data.site_id, "section": data.section.strip(), "localisation": data.localisation.strip()}


@router.delete("/localisations/{ref_id}", status_code=204)
def delete_localisation(ref_id: int, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor()
    cur.execute("DELETE FROM refs_localisation WHERE id=%s", (ref_id,))
    conn.commit()
    cur.close()


# ── Cotes validées ────────────────────────────────────────────────────────────

class CoteIn(BaseModel):
    cote: str
    description: Optional[str] = None


@router.get("/cotes")
def list_cotes(conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM cotes_validees ORDER BY cote")
    rows = cur.fetchall()
    cur.close()
    return rows


@router.post("/cotes", status_code=201)
def create_cote(data: CoteIn, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor()
    try:
        cur.execute(
            "INSERT INTO cotes_validees (cote, description) VALUES (%s,%s)",
            (data.cote.strip(), data.description)
        )
        new_id = cur.lastrowid
        conn.commit()
    except Exception as e:
        raise HTTPException(400, str(e))
    cur.close()
    return {"id": new_id, "cote": data.cote.strip(), "description": data.description}


@router.post("/cotes/import")
async def import_cotes_csv(
    file: UploadFile = File(...),
    conn=Depends(get_db),
    _=Depends(require_module_admin("catalogage")),
):
    content = await file.read()
    text = content.decode("utf-8-sig").strip()
    reader = csv.reader(io.StringIO(text))
    added = 0
    skipped = 0
    cur = conn.cursor()
    for row in reader:
        if not row:
            continue
        cote = row[0].strip()
        description = row[1].strip() if len(row) > 1 else None
        if not cote:
            continue
        try:
            cur.execute(
                "INSERT IGNORE INTO cotes_validees (cote, description) VALUES (%s,%s)",
                (cote, description)
            )
            if cur.rowcount:
                added += 1
            else:
                skipped += 1
        except Exception:
            skipped += 1
    conn.commit()
    cur.close()
    return {"added": added, "skipped": skipped}


@router.delete("/cotes/{cote_id}", status_code=204)
def delete_cote(cote_id: int, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor()
    cur.execute("DELETE FROM cotes_validees WHERE id=%s", (cote_id,))
    conn.commit()
    cur.close()


@router.delete("/cotes", status_code=204)
def clear_cotes(conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor()
    cur.execute("DELETE FROM cotes_validees")
    conn.commit()
    cur.close()
