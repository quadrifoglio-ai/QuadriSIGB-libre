"""
Thesaurus administrables — arborescence 3 niveaux, lien exemplaires, import/export.
"""
from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import Optional, List
from db import get_db
from auth import get_current_user, require_module_admin
import json, io, csv

router = APIRouter(prefix="/api", tags=["thesaurus"])


# ── Schemas ──────────────────────────────────────────────────────────────────

class ThesaurusIn(BaseModel):
    nom: str
    description: str = ""
    actif: bool = True

class TermeIn(BaseModel):
    libelle: str
    parent_id: Optional[int] = None
    code: str = ""
    note: str = ""
    position: int = 0

class TermeUpdate(BaseModel):
    libelle: Optional[str] = None
    code: Optional[str] = None
    note: Optional[str] = None
    position: Optional[int] = None

class ExemplaireTermesIn(BaseModel):
    terme_ids: List[int] = []


# ── Helpers ──────────────────────────────────────────────────────────────────

def _build_tree(rows, parent_id=None):
    """Construit une arborescence à partir d'une liste plate."""
    children = []
    for r in rows:
        if r["parent_id"] == parent_id:
            node = {**r, "children": _build_tree(rows, r["id"])}
            children.append(node)
    children.sort(key=lambda n: (n["position"], n["id"]))
    return children


def _row_to_dict(row, cols):
    return dict(zip(cols, row))


TERME_COLS = ["id", "thesaurus_id", "parent_id", "niveau", "libelle", "code", "note", "position"]
THESAURUS_COLS = ["id", "nom", "description", "actif", "created_at"]


def _get_all_termes(conn, thesaurus_id):
    cur = conn.cursor()
    cur.execute(
        f"SELECT {','.join(TERME_COLS)} FROM thesaurus_termes WHERE thesaurus_id=%s ORDER BY position, id",
        (thesaurus_id,),
    )
    rows = [_row_to_dict(r, TERME_COLS) for r in cur.fetchall()]
    cur.close()
    return rows


# ── Thesaurus CRUD ───────────────────────────────────────────────────────────

@router.get("/thesaurus")
def list_thesauri(conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute(f"SELECT {','.join(THESAURUS_COLS)} FROM thesaurus ORDER BY id")
    rows = []
    for r in cur.fetchall():
        d = _row_to_dict(r, THESAURUS_COLS)
        if d.get("created_at"):
            d["created_at"] = d["created_at"].isoformat()
        rows.append(d)
    cur.close()
    return rows


@router.post("/thesaurus", status_code=201)
def create_thesaurus(body: ThesaurusIn, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO thesaurus (nom, description, actif) VALUES (%s, %s, %s)",
        (body.nom, body.description, int(body.actif)),
    )
    tid = cur.lastrowid
    conn.commit()
    cur.close()
    return {"id": tid, "nom": body.nom, "description": body.description, "actif": body.actif}


@router.put("/thesaurus/{tid}")
def update_thesaurus(tid: int, body: ThesaurusIn, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor()
    cur.execute(
        "UPDATE thesaurus SET nom=%s, description=%s, actif=%s WHERE id=%s",
        (body.nom, body.description, int(body.actif), tid),
    )
    conn.commit()
    cur.close()
    return {"id": tid, "nom": body.nom, "description": body.description, "actif": body.actif}


@router.delete("/thesaurus/{tid}")
def delete_thesaurus(tid: int, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor()
    cur.execute("DELETE FROM thesaurus WHERE id=%s", (tid,))
    conn.commit()
    cur.close()
    return {"ok": True}


# ── Terms CRUD ───────────────────────────────────────────────────────────────

@router.get("/thesaurus/{tid}/termes")
def get_termes_tree(tid: int, conn=Depends(get_db), _=Depends(get_current_user)):
    rows = _get_all_termes(conn, tid)
    return _build_tree(rows)


@router.post("/thesaurus/{tid}/termes", status_code=201)
def create_terme(tid: int, body: TermeIn, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor()
    # Calculer le niveau
    niveau = 1
    if body.parent_id:
        cur.execute("SELECT niveau FROM thesaurus_termes WHERE id=%s AND thesaurus_id=%s", (body.parent_id, tid))
        parent = cur.fetchone()
        if not parent:
            cur.close()
            raise HTTPException(404, "Terme parent introuvable")
        niveau = parent[0] + 1
        if niveau > 3:
            cur.close()
            raise HTTPException(400, "Profondeur maximale de 3 niveaux atteinte")

    cur.execute(
        "INSERT INTO thesaurus_termes (thesaurus_id, parent_id, niveau, libelle, code, note, position) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s)",
        (tid, body.parent_id, niveau, body.libelle, body.code, body.note, body.position),
    )
    terme_id = cur.lastrowid
    conn.commit()
    cur.close()
    return {"id": terme_id, "thesaurus_id": tid, "parent_id": body.parent_id, "niveau": niveau,
            "libelle": body.libelle, "code": body.code, "note": body.note, "position": body.position}


@router.put("/thesaurus/termes/{terme_id}")
def update_terme(terme_id: int, body: TermeUpdate, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor()
    cur.execute(f"SELECT {','.join(TERME_COLS)} FROM thesaurus_termes WHERE id=%s", (terme_id,))
    row = cur.fetchone()
    if not row:
        cur.close()
        raise HTTPException(404, "Terme introuvable")
    terme = _row_to_dict(row, TERME_COLS)

    updates = {}
    if body.libelle is not None:
        updates["libelle"] = body.libelle
    if body.code is not None:
        updates["code"] = body.code
    if body.note is not None:
        updates["note"] = body.note
    if body.position is not None:
        updates["position"] = body.position

    if updates:
        set_clause = ", ".join(f"{k}=%s" for k in updates)
        cur.execute(f"UPDATE thesaurus_termes SET {set_clause} WHERE id=%s", list(updates.values()) + [terme_id])
        conn.commit()

    cur.close()
    return {**terme, **updates}


@router.delete("/thesaurus/termes/{terme_id}")
def delete_terme(terme_id: int, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor()
    cur.execute("DELETE FROM thesaurus_termes WHERE id=%s", (terme_id,))
    conn.commit()
    cur.close()
    return {"ok": True}


# ── Exemplaire association ───────────────────────────────────────────────────

@router.get("/exemplaires/{eid}/thesaurus")
def get_exemplaire_thesaurus(eid: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute(
        "SELECT t.id, t.thesaurus_id, t.libelle, t.code, t.niveau, t.parent_id, th.nom as thesaurus_nom "
        "FROM exemplaire_thesaurus et "
        "JOIN thesaurus_termes t ON t.id = et.terme_id "
        "JOIN thesaurus th ON th.id = t.thesaurus_id "
        "WHERE et.exemplaire_id=%s",
        (eid,),
    )
    cols = ["id", "thesaurus_id", "libelle", "code", "niveau", "parent_id", "thesaurus_nom"]
    rows = [_row_to_dict(r, cols) for r in cur.fetchall()]
    cur.close()
    return rows


@router.post("/exemplaires/{eid}/thesaurus")
def set_exemplaire_thesaurus(eid: int, body: ExemplaireTermesIn, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    # Vérifier que l'exemplaire existe
    cur.execute("SELECT id FROM exemplaires WHERE id=%s", (eid,))
    if not cur.fetchone():
        cur.close()
        raise HTTPException(404, "Exemplaire introuvable")

    cur.execute("DELETE FROM exemplaire_thesaurus WHERE exemplaire_id=%s", (eid,))
    for tid in body.terme_ids:
        cur.execute(
            "INSERT IGNORE INTO exemplaire_thesaurus (exemplaire_id, terme_id) VALUES (%s, %s)",
            (eid, tid),
        )
    conn.commit()
    cur.close()
    return {"ok": True, "terme_ids": body.terme_ids}


# ── Export ───────────────────────────────────────────────────────────────────

@router.get("/thesaurus/{tid}/export")
def export_thesaurus(tid: int, format: str = Query("csv"), conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("SELECT nom FROM thesaurus WHERE id=%s", (tid,))
    th = cur.fetchone()
    if not th:
        cur.close()
        raise HTTPException(404, "Thesaurus introuvable")
    th_nom = th[0]

    rows = _get_all_termes(conn, tid)
    cur.close()

    # Build code map for parent_code lookup
    code_map = {r["id"]: r["code"] for r in rows}

    if format == "json":
        tree = _build_tree(rows)
        content = json.dumps(tree, ensure_ascii=False, indent=2)
        return StreamingResponse(
            io.BytesIO(content.encode("utf-8")),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{th_nom}.json"'},
        )

    # CSV
    output = io.StringIO()
    writer = csv.writer(output, delimiter=";")
    writer.writerow(["niveau", "code", "libelle", "parent_code", "note"])
    for r in sorted(rows, key=lambda x: (x["niveau"], x["position"], x["id"])):
        parent_code = code_map.get(r["parent_id"], "") if r["parent_id"] else ""
        writer.writerow([r["niveau"], r["code"], r["libelle"], parent_code, r["note"]])

    return StreamingResponse(
        io.BytesIO(output.getvalue().encode("utf-8")),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{th_nom}.csv"'},
    )


# ── Import ───────────────────────────────────────────────────────────────────

@router.post("/thesaurus/{tid}/import")
async def import_thesaurus(
    tid: int,
    file: UploadFile = File(...),
    conn=Depends(get_db),
    _=Depends(require_module_admin("catalogage")),
):
    cur = conn.cursor()
    cur.execute("SELECT id FROM thesaurus WHERE id=%s", (tid,))
    if not cur.fetchone():
        cur.close()
        raise HTTPException(404, "Thesaurus introuvable")

    content = await file.read()
    filename = file.filename or ""
    added = 0

    # Get existing terms for merge (skip existing)
    existing = _get_all_termes(conn, tid)
    existing_keys = {(r["code"], r["libelle"]) for r in existing}
    code_to_id = {r["code"]: r["id"] for r in existing if r["code"]}
    libelle_to_id = {r["libelle"]: r["id"] for r in existing}

    def _find_parent_id(parent_code: str, parent_libelle: str = "") -> Optional[int]:
        if parent_code and parent_code in code_to_id:
            return code_to_id[parent_code]
        if parent_libelle and parent_libelle in libelle_to_id:
            return libelle_to_id[parent_libelle]
        return None

    if filename.endswith(".json"):
        data = json.loads(content.decode("utf-8"))

        def _import_tree(nodes, parent_id=None, niveau=1):
            nonlocal added
            for node in nodes:
                libelle = node.get("libelle", "")
                code = node.get("code", "")
                note = node.get("note", "")
                position = node.get("position", 0)

                if (code, libelle) in existing_keys:
                    # Term already exists, find its ID for children
                    term_id = code_to_id.get(code) or libelle_to_id.get(libelle)
                else:
                    cur.execute(
                        "INSERT INTO thesaurus_termes (thesaurus_id, parent_id, niveau, libelle, code, note, position) "
                        "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                        (tid, parent_id, niveau, libelle, code, note, position),
                    )
                    term_id = cur.lastrowid
                    existing_keys.add((code, libelle))
                    if code:
                        code_to_id[code] = term_id
                    libelle_to_id[libelle] = term_id
                    added += 1

                children = node.get("children", [])
                if children and niveau < 3:
                    _import_tree(children, term_id, niveau + 1)

        _import_tree(data)
    else:
        # CSV
        text = content.decode("utf-8")
        reader = csv.DictReader(io.StringIO(text), delimiter=";")
        # First pass: import level 1, then 2, then 3
        rows_by_level = {1: [], 2: [], 3: []}
        for row in reader:
            niveau = int(row.get("niveau", 1))
            if niveau in rows_by_level:
                rows_by_level[niveau].append(row)

        for niveau in [1, 2, 3]:
            for row in rows_by_level[niveau]:
                libelle = row.get("libelle", "").strip()
                code = row.get("code", "").strip()
                note = row.get("note", "").strip()
                parent_code = row.get("parent_code", "").strip()

                if (code, libelle) in existing_keys:
                    continue

                parent_id = _find_parent_id(parent_code) if parent_code else None

                cur.execute(
                    "INSERT INTO thesaurus_termes (thesaurus_id, parent_id, niveau, libelle, code, note, position) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                    (tid, parent_id, niveau, libelle, code, note, 0),
                )
                term_id = cur.lastrowid
                existing_keys.add((code, libelle))
                if code:
                    code_to_id[code] = term_id
                libelle_to_id[libelle] = term_id
                added += 1

    conn.commit()
    cur.close()
    return {"ok": True, "added": added}


# ── Public endpoint ──────────────────────────────────────────────────────────

@router.get("/public/thesaurus")
def public_thesaurus(conn=Depends(get_db)):
    cur = conn.cursor()
    cur.execute(f"SELECT {','.join(THESAURUS_COLS)} FROM thesaurus WHERE actif=1 ORDER BY id")
    thesauri = []
    for r in cur.fetchall():
        d = _row_to_dict(r, THESAURUS_COLS)
        if d.get("created_at"):
            d["created_at"] = d["created_at"].isoformat()
        rows = _get_all_termes(conn, d["id"])
        d["termes"] = _build_tree(rows)
        thesauri.append(d)
    cur.close()
    return thesauri
