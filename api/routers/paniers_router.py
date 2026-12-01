"""
Router Paniers — sélection et actions en masse sur notices/exemplaires/autorités/usagers.
"""
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime
import json
from db import get_db
from services import perimetre, statuts_exemplaire
from auth import get_current_user
from services import historique_catalogage as hist

router = APIRouter(prefix="/api/paniers", tags=["paniers"])

TYPES_VALIDES = ("notice", "exemplaire", "autorite", "usager")

# Actions « scalaires » (une colonne, une valeur) qui supportent l'aperçu et l'annulation.
# (type_entite, action) -> (table, colonne, clé du paramètre de valeur)
SCALAR_ACTIONS = {
    ("notice", "set_statut"):        ("notices", "statut", "valeur"),
    ("notice", "set_type_doc"):      ("notices", "type_doc", "valeur"),
    ("usager", "set_statut"):        ("usagers", "statut", "valeur"),
    ("exemplaire", "set_statut"):    ("exemplaires", "statut", "valeur"),
    ("exemplaire", "set_code_gestion"): ("exemplaires", "code_gestion", "valeur"),
    ("exemplaire", "set_site"):      ("exemplaires", "site_id", "site_id"),
    ("exemplaire", "set_localisation"): ("exemplaires", "localisation", "valeur"),
    ("exemplaire", "set_section"):   ("exemplaires", "section", "valeur"),
    ("exemplaire", "set_type_doc"):  ("exemplaires", "type_doc", "valeur"),
    ("exemplaire", "set_pret_possible"): ("exemplaires", "pret_possible", "valeur"),
    ("exemplaire", "set_reservable"): ("exemplaires", "reservable", "valeur"),
    ("exemplaire", "set_flottant"):  ("exemplaires", "flottant", "valeur"),
    ("exemplaire", "set_cote_type"): ("exemplaires", "cote_type", "valeur"),
    ("exemplaire", "set_zone_locale_1"): ("exemplaires", "zone_locale_1", "valeur"),
    ("exemplaire", "set_zone_locale_2"): ("exemplaires", "zone_locale_2", "valeur"),
    ("exemplaire", "set_zone_locale_3"): ("exemplaires", "zone_locale_3", "valeur"),
    ("exemplaire", "set_localisation_temporaire"): ("exemplaires", "localisation_temporaire", "valeur"),
}


def _capture_before(cur, table: str, colonne: str, ids: list) -> dict:
    """Valeur courante de la colonne pour chaque id (avant modification)."""
    ph = ",".join(["%s"] * len(ids))
    cur.execute(f"SELECT id, {colonne} FROM {table} WHERE id IN ({ph})", ids)
    rows = cur.fetchall()
    out = {}
    for r in rows:
        if isinstance(r, dict):
            out[r["id"]] = r[colonne]
        else:
            out[r[0]] = r[1]
    return out


def _labels(cur, type_entite: str, ids: list) -> dict:
    """Libellé lisible par id pour l'aperçu (échantillon)."""
    if not ids:
        return {}
    ph = ",".join(["%s"] * len(ids))
    lab = {}
    try:
        if type_entite == "exemplaire":
            cur.execute(f"""SELECT e.id, e.code_barres, COALESCE(sz.valeur,'') AS titre
                FROM exemplaires e LEFT JOIN zones z ON z.notice_id=e.notice_id AND z.code='200'
                LEFT JOIN sous_zones sz ON sz.zone_id=z.id AND sz.code='a'
                WHERE e.id IN ({ph}) GROUP BY e.id""", ids)
            for r in cur.fetchall():
                d = r if isinstance(r, dict) else {"id": r[0], "code_barres": r[1], "titre": r[2]}
                lab[d["id"]] = f"{d.get('code_barres') or d['id']} — {d.get('titre') or ''}".strip(" —")
        elif type_entite == "notice":
            cur.execute(f"""SELECT z.notice_id AS id, COALESCE(sz.valeur,'') AS titre
                FROM zones z LEFT JOIN sous_zones sz ON sz.zone_id=z.id AND sz.code='a'
                WHERE z.code='200' AND z.notice_id IN ({ph}) GROUP BY z.notice_id""", ids)
            for r in cur.fetchall():
                d = r if isinstance(r, dict) else {"id": r[0], "titre": r[1]}
                lab[d["id"]] = d.get("titre") or str(d["id"])
        elif type_entite == "usager":
            cur.execute(f"SELECT id, numero, nom FROM usagers WHERE id IN ({ph})", ids)
            for r in cur.fetchall():
                d = r if isinstance(r, dict) else {"id": r[0], "numero": r[1], "nom": r[2]}
                lab[d["id"]] = f"{d.get('numero') or d['id']} {d.get('nom') or ''}".strip()
    except Exception:
        pass
    return lab


def _preview_response(cur, t, a, scalar, pr, ids):
    """Aperçu avant/après (sans écriture). Renvoie l'échantillon et le nb d'éléments modifiés."""
    total = len(ids)
    if not scalar:
        return {"dry_run": True, "previsualisable": False, "undoable": False, "total": total,
                "note": "Cette action n'est pas prévisualisable en détail et n'est pas annulable (suppression, désherbage, fusion…)."}
    s_table, s_col, s_key = scalar
    before = _capture_before(cur, s_table, s_col, ids)
    new_val = pr.get(s_key)
    labels = _labels(cur, t, ids[:50])
    apercu, n_change = [], 0
    for i in ids:
        old = before.get(i)
        change = (str(old) if old is not None else None) != (str(new_val) if new_val is not None else None)
        if change:
            n_change += 1
        if len(apercu) < 50:
            apercu.append({"id": i, "label": labels.get(i, str(i)),
                           "avant": old, "apres": new_val, "change": change})
    return {"dry_run": True, "previsualisable": True, "undoable": True,
            "total": total, "nb_modifies": n_change, "colonne": s_col,
            "nouvelle_valeur": new_val, "apercu": apercu}


def _record_operation(cur, pid, uid, t, a, scalar, pr, before):
    """Journalise l'état avant action pour permettre l'annulation."""
    s_table, s_col, s_key = scalar
    new_val = pr.get(s_key)
    snap = {str(k): (None if v is None else str(v)) for k, v in before.items()}
    cur.execute("""INSERT INTO batch_operations
        (panier_id, user_id, type_entite, action, cible_table, cible_colonne, nouvelle_valeur, snapshot_json, affected)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (pid, uid, t, a, s_table, s_col, None if new_val is None else str(new_val),
         json.dumps(snap), len(snap)))
    return cur.lastrowid


# Couples (table, colonne) autorisés pour l'annulation (anti-injection sur les noms).
_UNDO_ALLOWED = {(tab, col) for (tab, col, _k) in SCALAR_ACTIONS.values()}

class PanierIn(BaseModel):
    nom: str
    type_entite: str

class ItemsIn(BaseModel):
    item_ids: List[int]

class BarcodesIn(BaseModel):
    barcodes: List[str]

class PointerIn(BaseModel):
    code_barres: str

class ActionIn(BaseModel):
    action: str                  # set_zone / set_statut / set_type_doc / prolonger_abonnement / fusionner ...
    params: dict = {}
    dry_run: bool = False        # True = aperçu (avant/après) sans rien écrire


def _snapshot_localisation(cur, ids):
    """Photographie site/localisation/section des exemplaires avant modification."""
    if not ids:
        return {}
    placeholders = ",".join(["%s"] * len(ids))
    cur.execute(
        f"SELECT id, site_id, localisation, section FROM exemplaires WHERE id IN ({placeholders})",
        ids,
    )
    return {r["id"]: (r["site_id"], r["localisation"], r["section"]) for r in cur.fetchall()}


def _log_localisation(cur, ids, avant, panier_id, agent_id, motif, origine="panier"):
    """Compare l'état après modification au snapshot `avant` et journalise les changements
    de site/localisation/section dans exemplaire_localisation_hist."""
    if not ids:
        return
    placeholders = ",".join(["%s"] * len(ids))
    cur.execute(
        f"SELECT id, site_id, localisation, section FROM exemplaires WHERE id IN ({placeholders})",
        ids,
    )
    for r in cur.fetchall():
        anc = avant.get(r["id"], (None, None, None))
        nouv = (r["site_id"], r["localisation"], r["section"])
        if anc == nouv:
            continue
        cur.execute(
            """INSERT INTO exemplaire_localisation_hist
               (exemplaire_id, ancien_site_id, ancienne_localisation, ancienne_section,
                nouveau_site_id, nouvelle_localisation, nouvelle_section,
                origine, panier_id, agent_id, motif)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
            (r["id"], anc[0], anc[1], anc[2], nouv[0], nouv[1], nouv[2],
             origine, panier_id, agent_id, motif),
        )

# ── CRUD paniers ──────────────────────────────────────────────────────────────

@router.get("", summary="Liste des paniers", description="Paniers de l'utilisateur courant.")
def list_paniers(conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT p.id, p.nom, p.type_entite, p.public_site, p.titre_public, p.created_at, COUNT(pi.id) AS nb_items
        FROM paniers p
        LEFT JOIN panier_items pi ON pi.panier_id = p.id
        WHERE p.user_id = %s
        GROUP BY p.id ORDER BY p.updated_at DESC
    """, (int(user["sub"]),))
    rows = cur.fetchall()
    for r in rows:
        for k, v in r.items():
            if hasattr(v, 'isoformat'):
                r[k] = v.isoformat()
    cur.close()
    return rows

@router.post("", status_code=201)
def create_panier(data: PanierIn, conn=Depends(get_db), user=Depends(get_current_user)):
    if data.type_entite not in TYPES_VALIDES:
        raise HTTPException(400, f"type_entite doit être parmi {TYPES_VALIDES}")
    cur = conn.cursor()
    cur.execute("INSERT INTO paniers (nom, type_entite, user_id) VALUES (%s,%s,%s)",
                (data.nom.strip(), data.type_entite, int(user["sub"])))
    pid = cur.lastrowid
    conn.commit()
    cur.close()
    return {"id": pid, "nom": data.nom, "type_entite": data.type_entite, "nb_items": 0}

class PanierPublicIn(BaseModel):
    public_site: bool
    titre_public: Optional[str] = None


# ── Corrections en masse : historique & annulation ───────────────────────────
# (déclaré avant les routes /{pid} pour ne pas être capté par le param pid:int)
@router.get("/batch-operations", summary="Historique des corrections en masse",
            description="Liste des dernières opérations en lot de l'utilisateur, avec indicateur d'annulation possible.")
def list_batch_operations(conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute("""SELECT id, panier_id, type_entite, action, cible_colonne, nouvelle_valeur,
                          affected, undone, undone_at, created_at
                   FROM batch_operations WHERE user_id=%s ORDER BY created_at DESC LIMIT 50""",
                (int(user["sub"]),))
    rows = cur.fetchall()
    cur.close()
    for r in rows:
        for k in ("created_at", "undone_at"):
            if r.get(k):
                r[k] = r[k].isoformat()
        r["annulable"] = (not r["undone"])
    return rows


@router.post("/batch-operations/{op_id}/undo", summary="Annuler une correction en masse",
             description="Restaure l'état antérieur des éléments modifiés par une opération en lot scalaire.")
def undo_batch_operation(op_id: int, conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM batch_operations WHERE id=%s AND user_id=%s", (op_id, int(user["sub"])))
    op = cur.fetchone()
    if not op:
        cur.close(); raise HTTPException(404, "Opération introuvable")
    if op["undone"]:
        cur.close(); raise HTTPException(400, "Opération déjà annulée")
    table, col = op["cible_table"], op["cible_colonne"]
    if (table, col) not in _UNDO_ALLOWED:
        cur.close(); raise HTTPException(400, "Cette opération n'est pas annulable")
    snap = json.loads(op["snapshot_json"] or "{}")
    restored = 0
    for id_str, old in snap.items():
        if old is None:
            cur.execute(f"UPDATE {table} SET {col}=NULL WHERE id=%s", (int(id_str),))
        else:
            cur.execute(f"UPDATE {table} SET {col}=%s WHERE id=%s", (old, int(id_str)))
        restored += cur.rowcount
    cur.execute("UPDATE batch_operations SET undone=1, undone_at=NOW() WHERE id=%s", (op_id,))
    conn.commit()
    cur.close()
    return {"ok": True, "restored": restored}


# ── Combinaison de deux paniers par ET, OU, SAUF ─────────────────────────────
# (déclaré avant les routes /{pid} pour ne pas être capté par le param pid:int)

# Chaque opérateur est une requête ensembliste, jamais un chargement des deux
# listes en mémoire : un panier n'est pas plafonné par le logiciel, et une
# combinaison de deux inventaires complets doit passer comme une petite
# sélection. La sélection porte sur item_id seul, l'insertion se fait dans la
# foulée par INSERT ... SELECT.
_COMBINAISONS = {
    # ET : les éléments présents des deux côtés.
    "et": ("SELECT a.item_id FROM panier_items a "
           "JOIN panier_items b ON b.item_id = a.item_id AND b.panier_id = %(b)s "
           "WHERE a.panier_id = %(a)s"),
    # OU : la réunion, dédoublonnée par le DISTINCT.
    "ou": ("SELECT DISTINCT item_id FROM panier_items "
           "WHERE panier_id IN (%(a)s, %(b)s)"),
    # SAUF : ce que porte le premier et que le second ne porte pas.
    "sauf": ("SELECT a.item_id FROM panier_items a "
             "LEFT JOIN panier_items b ON b.item_id = a.item_id AND b.panier_id = %(b)s "
             "WHERE a.panier_id = %(a)s AND b.item_id IS NULL"),
}

_LIBELLE_OPERATEUR = {"et": "ET", "ou": "OU", "sauf": "SAUF"}


class CombinaisonIn(BaseModel):
    panier_a_id: int
    panier_b_id: int
    operateur: str                 # et | ou | sauf
    nom: Optional[str] = None      # nom du panier produit ; déduit si absent
    dry_run: bool = False          # True = compter le résultat sans rien créer


def _panier_de(cur, pid: int, uid: int, role: str) -> dict:
    cur.execute("SELECT id, nom, type_entite FROM paniers WHERE id=%s AND user_id=%s", (pid, uid))
    p = cur.fetchone()
    if not p:
        raise HTTPException(404, f"Panier {role} introuvable")
    return p


@router.post("/combiner", summary="Combiner deux paniers par ET, OU ou SAUF",
             description="Produit un troisième panier à partir de deux paniers de même nature : "
                         "ET garde les éléments communs, OU réunit les deux, SAUF retire du premier "
                         "ce que porte le second. Les paniers d'origine ne sont pas modifiés.")
def combiner_paniers(body: CombinaisonIn, conn=Depends(get_db), user=Depends(get_current_user)):
    operateur = (body.operateur or "").strip().lower()
    if operateur not in _COMBINAISONS:
        raise HTTPException(400, "Opérateur inconnu : attendu et, ou ou sauf")
    if body.panier_a_id == body.panier_b_id:
        raise HTTPException(400, "Choisissez deux paniers différents")

    uid = int(user["sub"])
    cur = conn.cursor(dictionary=True)
    a = _panier_de(cur, body.panier_a_id, uid, "de gauche")
    b = _panier_de(cur, body.panier_b_id, uid, "de droite")
    # Combiner des natures différentes produirait un panier dont les
    # identifiants ne désignent pas tous la même chose : c'est refusé ici et non
    # constaté après coup sur un panier déjà créé.
    if a["type_entite"] != b["type_entite"]:
        cur.close()
        raise HTTPException(400, "Les deux paniers doivent porter la même nature d'objet "
                                 f"({a['type_entite']} ≠ {b['type_entite']})")

    selection = _COMBINAISONS[operateur]
    marques = {"a": body.panier_a_id, "b": body.panier_b_id}

    cur.execute(f"SELECT COUNT(*) AS total FROM ({selection}) AS resultat", marques)
    total = int((cur.fetchone() or {}).get("total") or 0)

    if body.dry_run:
        cur.close()
        return {"dry_run": True, "operateur": operateur, "type_entite": a["type_entite"],
                "panier_a": a["nom"], "panier_b": b["nom"], "total": total}

    nom = (body.nom or "").strip() or f"{a['nom']} {_LIBELLE_OPERATEUR[operateur]} {b['nom']}"
    cur.close()

    cur2 = conn.cursor()
    cur2.execute("INSERT INTO paniers (nom, type_entite, user_id) VALUES (%s,%s,%s)",
                 (nom[:100], a["type_entite"], uid))
    pid = cur2.lastrowid
    # INSERT IGNORE : la clé unique (panier_id, item_id) suffit à écarter un
    # doublon que le DISTINCT n'aurait pas attrapé.
    cur2.execute(f"INSERT IGNORE INTO panier_items (panier_id, item_id) "
                 f"SELECT %(pid)s, item_id FROM ({selection}) AS resultat",
                 {**marques, "pid": pid})
    inseres = cur2.rowcount
    conn.commit()
    cur2.close()

    return {"id": pid, "nom": nom[:100], "type_entite": a["type_entite"],
            "operateur": operateur, "nb_items": inseres, "total": total,
            "panier_a": a["nom"], "panier_b": b["nom"]}


@router.patch("/{pid}/public")
def set_panier_public(pid: int, data: PanierPublicIn, conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("UPDATE paniers SET public_site=%s, titre_public=%s, updated_at=NOW() WHERE id=%s AND user_id=%s",
                (int(data.public_site), data.titre_public, pid, int(user["sub"])))
    conn.commit(); cur.close()
    return {"ok": True}

@router.patch("/{pid}")
def rename_panier(pid: int, data: PanierIn, conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("UPDATE paniers SET nom=%s, updated_at=NOW() WHERE id=%s AND user_id=%s",
                (data.nom.strip(), pid, int(user["sub"])))
    conn.commit(); cur.close()
    return {"ok": True}

@router.delete("/{pid}")
def delete_panier(pid: int, conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("DELETE FROM paniers WHERE id=%s AND user_id=%s", (pid, int(user["sub"])))
    conn.commit(); cur.close()
    return {"ok": True}

# ── Items ─────────────────────────────────────────────────────────────────────

@router.get("/{pid}/items")
def get_items(pid: int, conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, type_entite FROM paniers WHERE id=%s AND user_id=%s", (pid, int(user["sub"])))
    p = cur.fetchone()
    if not p: raise HTTPException(404, "Panier introuvable")

    t = p["type_entite"]
    if t == "notice":
        cur.execute("""
            SELECT pi.item_id AS id, pi.pointe, pi.pointe_at, n.type_doc, n.statut,
                   (SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id
                    WHERE z.notice_id=n.id AND z.code='200' AND sz.code='a' LIMIT 1) AS titre,
                   (SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id
                    WHERE z.notice_id=n.id AND z.code='700' AND sz.code='a' LIMIT 1) AS auteur_nom,
                   (SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id
                    WHERE z.notice_id=n.id AND z.code='010' AND sz.code='a' LIMIT 1) AS isbn
            FROM panier_items pi JOIN notices n ON n.id=pi.item_id
            WHERE pi.panier_id=%s ORDER BY n.id DESC
        """, (pid,))
    elif t == "usager":
        cur.execute("""
            SELECT pi.item_id AS id, pi.pointe, pi.pointe_at, u.nom, u.prenom, u.email, u.statut,
                   u.date_fin_abonnement
            FROM panier_items pi JOIN usagers u ON u.id=pi.item_id
            WHERE pi.panier_id=%s ORDER BY u.nom
        """, (pid,))
    elif t == "exemplaire":
        cur.execute("""
            SELECT pi.item_id AS id, pi.pointe, pi.pointe_at, e.code_barres, e.cote, e.statut, e.localisation,
                   (SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id
                    WHERE z.notice_id=e.notice_id AND z.code='200' AND sz.code='a' LIMIT 1) AS titre
            FROM panier_items pi JOIN exemplaires e ON e.id=pi.item_id
            WHERE pi.panier_id=%s ORDER BY e.cote
        """, (pid,))
    elif t == "autorite":
        cur.execute("""
            SELECT pi.item_id AS id, pi.pointe, pi.pointe_at, a.type_autorite, a.forme_retenue, a.statut, a.bnf_id
            FROM panier_items pi JOIN autorites a ON a.id=pi.item_id
            WHERE pi.panier_id=%s ORDER BY a.forme_retenue
        """, (pid,))
    else:
        cur.close(); return []

    rows = cur.fetchall()
    for r in rows:
        for k, v in r.items():
            if hasattr(v, 'isoformat'):
                r[k] = v.isoformat()
    cur.close()
    return {"panier": p, "items": rows}

@router.post("/{pid}/items")
def add_items(pid: int, data: ItemsIn, conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("SELECT id FROM paniers WHERE id=%s AND user_id=%s", (pid, int(user["sub"])))
    if not cur.fetchone(): raise HTTPException(404, "Panier introuvable")
    added = 0
    for iid in data.item_ids:
        try:
            cur.execute("INSERT IGNORE INTO panier_items (panier_id, item_id) VALUES (%s,%s)", (pid, iid))
            added += cur.rowcount
        except Exception:
            pass
    cur.execute("UPDATE paniers SET updated_at=NOW() WHERE id=%s", (pid,))
    conn.commit(); cur.close()
    return {"added": added}

@router.delete("/{pid}/items/{item_id}")
def remove_item(pid: int, item_id: int, conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("SELECT id FROM paniers WHERE id=%s AND user_id=%s", (pid, int(user["sub"])))
    if not cur.fetchone(): raise HTTPException(404)
    cur.execute("DELETE FROM panier_items WHERE panier_id=%s AND item_id=%s", (pid, item_id))
    conn.commit(); cur.close()
    return {"ok": True}

@router.delete("/{pid}/items")
def clear_items(pid: int, conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("SELECT id FROM paniers WHERE id=%s AND user_id=%s", (pid, int(user["sub"])))
    if not cur.fetchone(): raise HTTPException(404)
    cur.execute("DELETE FROM panier_items WHERE panier_id=%s", (pid,))
    conn.commit(); cur.close()
    return {"ok": True}

# ── Import par codes-barres ───────────────────────────────────────────────────

def _resolve_barcodes(cur, type_entite: str, barcodes: List[str]):
    """Resolve barcodes to item IDs. Returns (found: dict[barcode->id], not_found: list)."""
    found = {}
    not_found = []
    for bc in barcodes:
        bc = bc.strip()
        if not bc:
            continue
        if type_entite == "exemplaire":
            cur.execute("SELECT id FROM exemplaires WHERE code_barres=%s LIMIT 1", (bc,))
            row = cur.fetchone()
            if row:
                found[bc] = row["id"]
            else:
                not_found.append(bc)
        elif type_entite == "notice":
            cur.execute("SELECT notice_id FROM exemplaires WHERE code_barres=%s LIMIT 1", (bc,))
            row = cur.fetchone()
            if row:
                found[bc] = row["notice_id"]
            else:
                not_found.append(bc)
        else:
            not_found.append(bc)
    return found, not_found

@router.post("/{pid}/import-txt")
def import_txt(pid: int, file: UploadFile = File(...), conn=Depends(get_db), user=Depends(get_current_user)):
    """Import items into a panier from a .txt file (one code-barres per line)."""
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, type_entite FROM paniers WHERE id=%s AND user_id=%s", (pid, int(user["sub"])))
    p = cur.fetchone()
    if not p:
        raise HTTPException(404, "Panier introuvable")

    content = file.file.read().decode("utf-8", errors="ignore")
    barcodes = [line.strip() for line in content.splitlines() if line.strip()]

    found, not_found = _resolve_barcodes(cur, p["type_entite"], barcodes)

    added = 0
    duplicates = 0
    for bc, item_id in found.items():
        cur.execute("INSERT IGNORE INTO panier_items (panier_id, item_id) VALUES (%s,%s)", (pid, item_id))
        if cur.rowcount > 0:
            added += 1
        else:
            duplicates += 1

    if added:
        cur.execute("UPDATE paniers SET updated_at=NOW() WHERE id=%s", (pid,))
    conn.commit()
    cur.close()
    return {"added": added, "not_found": not_found, "duplicates": duplicates}

@router.post("/{pid}/import-barcodes")
def import_barcodes(pid: int, body: BarcodesIn, conn=Depends(get_db), user=Depends(get_current_user)):
    """Import items from a list of barcodes."""
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, type_entite FROM paniers WHERE id=%s AND user_id=%s", (pid, int(user["sub"])))
    p = cur.fetchone()
    if not p:
        raise HTTPException(404, "Panier introuvable")

    found, not_found = _resolve_barcodes(cur, p["type_entite"], body.barcodes)

    added = 0
    duplicates = 0
    for bc, item_id in found.items():
        cur.execute("INSERT IGNORE INTO panier_items (panier_id, item_id) VALUES (%s,%s)", (pid, item_id))
        if cur.rowcount > 0:
            added += 1
        else:
            duplicates += 1

    if added:
        cur.execute("UPDATE paniers SET updated_at=NOW() WHERE id=%s", (pid,))
    conn.commit()
    cur.close()
    return {"added": added, "not_found": not_found, "duplicates": duplicates}

# ── Pointage ─────────────────────────────────────────────────────────────────

@router.post("/{pid}/pointer")
def pointer_item(pid: int, body: PointerIn, conn=Depends(get_db), user=Depends(get_current_user)):
    """Mark an item as pointed by barcode."""
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, type_entite FROM paniers WHERE id=%s AND user_id=%s", (pid, int(user["sub"])))
    p = cur.fetchone()
    if not p:
        raise HTTPException(404, "Panier introuvable")

    bc = body.code_barres.strip()
    t = p["type_entite"]

    # Resolve barcode to item_id
    item_id = None
    titre = ""
    if t == "exemplaire":
        cur.execute("""
            SELECT e.id, (SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id
                WHERE z.notice_id=e.notice_id AND z.code='200' AND sz.code='a' LIMIT 1) AS titre
            FROM exemplaires e WHERE e.code_barres=%s LIMIT 1
        """, (bc,))
        row = cur.fetchone()
        if row:
            item_id = row["id"]
            titre = row["titre"] or ""
    elif t == "notice":
        cur.execute("""
            SELECT e.notice_id AS id, (SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id
                WHERE z.notice_id=e.notice_id AND z.code='200' AND sz.code='a' LIMIT 1) AS titre
            FROM exemplaires e WHERE e.code_barres=%s LIMIT 1
        """, (bc,))
        row = cur.fetchone()
        if row:
            item_id = row["id"]
            titre = row["titre"] or ""

    if item_id is None:
        return {"found": False, "code_barres": bc, "message": "Code-barres inconnu"}

    # Check if in panier
    cur.execute("SELECT id, pointe FROM panier_items WHERE panier_id=%s AND item_id=%s", (pid, item_id))
    pi = cur.fetchone()
    if not pi:
        cur.close()
        return {"found": False, "code_barres": bc, "message": "Pas dans ce panier"}

    already = bool(pi["pointe"])
    if not already:
        cur.execute("UPDATE panier_items SET pointe=1, pointe_at=NOW() WHERE id=%s", (pi["id"],))
        conn.commit()

    cur.close()
    return {"found": True, "item_id": item_id, "titre": titre, "already_pointed": already}

@router.post("/{pid}/pointer-lot")
def pointer_lot(pid: int, body: BarcodesIn, conn=Depends(get_db), user=Depends(get_current_user)):
    """Mark multiple items as pointed from a list of barcodes."""
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, type_entite FROM paniers WHERE id=%s AND user_id=%s", (pid, int(user["sub"])))
    p = cur.fetchone()
    if not p:
        raise HTTPException(404, "Panier introuvable")

    t = p["type_entite"]
    pointed = 0
    already_pointed = 0
    not_in_panier = []

    for bc in body.barcodes:
        bc = bc.strip()
        if not bc:
            continue

        item_id = None
        if t == "exemplaire":
            cur.execute("SELECT id FROM exemplaires WHERE code_barres=%s LIMIT 1", (bc,))
            row = cur.fetchone()
            if row:
                item_id = row["id"]
        elif t == "notice":
            cur.execute("SELECT notice_id FROM exemplaires WHERE code_barres=%s LIMIT 1", (bc,))
            row = cur.fetchone()
            if row:
                item_id = row["notice_id"]

        if item_id is None:
            not_in_panier.append(bc)
            continue

        cur.execute("SELECT id, pointe FROM panier_items WHERE panier_id=%s AND item_id=%s", (pid, item_id))
        pi = cur.fetchone()
        if not pi:
            not_in_panier.append(bc)
            continue

        if pi["pointe"]:
            already_pointed += 1
        else:
            cur.execute("UPDATE panier_items SET pointe=1, pointe_at=NOW() WHERE id=%s", (pi["id"],))
            pointed += 1

    conn.commit()
    cur.close()
    return {"pointed": pointed, "not_in_panier": not_in_panier, "already_pointed": already_pointed}

@router.post("/{pid}/depointer")
def depointer(pid: int, conn=Depends(get_db), user=Depends(get_current_user)):
    """Reset all pointage for this panier."""
    cur = conn.cursor()
    cur.execute("SELECT id FROM paniers WHERE id=%s AND user_id=%s", (pid, int(user["sub"])))
    if not cur.fetchone():
        raise HTTPException(404, "Panier introuvable")
    cur.execute("UPDATE panier_items SET pointe=0, pointe_at=NULL WHERE panier_id=%s", (pid,))
    affected = cur.rowcount
    conn.commit()
    cur.close()
    return {"ok": True, "reset": affected}

@router.get("/{pid}/pointage-stats")
def pointage_stats(pid: int, conn=Depends(get_db), user=Depends(get_current_user)):
    """Return pointage progress."""
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id FROM paniers WHERE id=%s AND user_id=%s", (pid, int(user["sub"])))
    if not cur.fetchone():
        raise HTTPException(404, "Panier introuvable")
    cur.execute("""
        SELECT COUNT(*) AS total, SUM(pointe) AS pointe
        FROM panier_items WHERE panier_id=%s
    """, (pid,))
    row = cur.fetchone()
    cur.close()
    total = row["total"] or 0
    pointe = int(row["pointe"] or 0)
    manquant = total - pointe
    percent = round(pointe / total * 100, 1) if total > 0 else 0
    return {"total": total, "pointe": pointe, "manquant": manquant, "percent": percent}

# ── Actions en masse ──────────────────────────────────────────────────────────

@router.post("/{pid}/actions", summary="Exécuter une action en lot", description="Applique une action sur tous les éléments d'un panier : changement de statut, localisation, section, prêtable/réservable, désherbage, suppression…")
def execute_action(pid: int, data: ActionIn, conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, type_entite FROM paniers WHERE id=%s AND user_id=%s", (pid, int(user["sub"])))
    p = cur.fetchone()
    if not p: raise HTTPException(404, "Panier introuvable")

    t = p["type_entite"]
    a = data.action
    pr = dict(data.params or {})
    # La suite lit et écrit l'entier contrôlé ici, jamais la valeur reçue.
    if t == "exemplaire" and a == "set_site":
        pr["site_id"] = perimetre.site_cible(conn, user, pr.get("site_id"))

    cur.execute("SELECT item_id FROM panier_items WHERE panier_id=%s", (pid,))
    ids = [r["item_id"] for r in cur.fetchall()]
    if not ids: return {"ok": True, "affected": 0}

    placeholders = ",".join(["%s"] * len(ids))
    affected = 0

    # Chaque bibliothèque traite ses propres exemplaires et ses propres lecteurs.
    perimetre.refuser_lot_hors_perimetre(conn, user, t, ids)
    if t == "exemplaire" and a == "set_statut":
        statuts_exemplaire.exiger(cur, "statut", pr.get("valeur"))
    if t == "exemplaire" and a == "set_code_gestion":
        statuts_exemplaire.exiger(cur, "gestion", pr.get("valeur"))

    # ── Correction en masse : aperçu (dry-run) + capture pour annulation ──────
    scalar = SCALAR_ACTIONS.get((t, a))
    if data.dry_run:
        resp = _preview_response(cur, t, a, scalar, pr, ids)
        cur.close()
        return resp
    before_snapshot = None
    if scalar:
        before_snapshot = _capture_before(cur, scalar[0], scalar[1], ids)

    # ── Notices ──────────────────────────────────────────────────────────────
    if t == "notice":
        if a == "set_statut":
            cur.execute(f"UPDATE notices SET statut=%s WHERE id IN ({placeholders})",
                        [pr["valeur"]] + ids)
            affected = cur.rowcount
        elif a == "set_type_doc":
            cur.execute(f"UPDATE notices SET type_doc=%s WHERE id IN ({placeholders})",
                        [pr["valeur"]] + ids)
            affected = cur.rowcount
        elif a == "set_zone":
            # Modifier une sous-zone dans toutes les notices du panier
            zone_code = pr.get("zone", "")
            sz_code   = pr.get("sous_zone", "a")
            valeur    = pr.get("valeur", "")
            for nid in ids:
                cur.execute("SELECT id FROM zones WHERE notice_id=%s AND code=%s LIMIT 1",
                            (nid, zone_code))
                z = cur.fetchone()
                if z:
                    cur.execute("""
                        UPDATE sous_zones SET valeur=%s
                        WHERE zone_id=%s AND code=%s
                    """, (valeur, z["id"], sz_code))
                    if cur.rowcount == 0:
                        cur.execute("INSERT INTO sous_zones (zone_id,code,valeur,position) VALUES (%s,%s,%s,99)",
                                    (z["id"], sz_code, valeur))
                else:
                    cur.execute("INSERT INTO zones (notice_id,code,ind1,ind2,position) VALUES (%s,%s,' ',' ',99)",
                                (nid, zone_code))
                    zid = cur.lastrowid
                    cur.execute("INSERT INTO sous_zones (zone_id,code,valeur,position) VALUES (%s,%s,%s,0)",
                                (zid, sz_code, valeur))
                affected += 1
        elif a == "supprimer":
            # Suppression définitive : la trace est écrite d'abord, sinon il ne
            # resterait rien à annoncer aux moissonneurs OAI-PMH.
            hist.tombstone_notices(cur, ids, user=user, origine="lot",
                                   motif="Suppression depuis un panier")
            cur.execute(f"DELETE FROM notices WHERE id IN ({placeholders})", ids)
            affected = cur.rowcount

    # ── Usagers ──────────────────────────────────────────────────────────────
    elif t == "usager":
        if a == "set_statut":
            cur.execute(f"UPDATE usagers SET statut=%s WHERE id IN ({placeholders})",
                        [pr["valeur"]] + ids)
            affected = cur.rowcount
        elif a == "prolonger_abonnement":
            jours = int(pr.get("jours", 365))
            cur.execute(f"""
                UPDATE usagers SET
                  date_fin_abonnement = DATE_ADD(
                    GREATEST(COALESCE(date_fin_abonnement, CURDATE()), CURDATE()),
                    INTERVAL %s DAY
                  )
                WHERE id IN ({placeholders})
            """, [jours] + ids)
            affected = cur.rowcount
        elif a == "suspendre":
            jours = int(pr.get("jours", 30))
            cur.execute(f"""
                INSERT INTO suspensions (usager_id, date_debut, date_fin, motif)
                SELECT id, CURDATE(), DATE_ADD(CURDATE(), INTERVAL %s DAY), %s
                FROM usagers WHERE id IN ({placeholders})
            """, [jours, pr.get("motif", "Suspension en masse")] + ids)
            affected = cur.rowcount

    # ── Exemplaires ──────────────────────────────────────────────────────────
    elif t == "exemplaire":
        if a == "set_statut":
            cur.execute(f"UPDATE exemplaires SET statut=%s WHERE id IN ({placeholders})",
                        [pr["valeur"]] + ids)
            affected = cur.rowcount
        elif a == "set_code_gestion":
            cur.execute(f"UPDATE exemplaires SET code_gestion=%s WHERE id IN ({placeholders})",
                        [pr.get("valeur") or None] + ids)
            affected = cur.rowcount
        elif a == "set_site":
            avant = _snapshot_localisation(cur, ids)
            cur.execute(f"UPDATE exemplaires SET site_id=%s WHERE id IN ({placeholders})",
                        [pr["site_id"]] + ids)
            affected = cur.rowcount
            _log_localisation(cur, ids, avant, pid, int(user["sub"]), pr.get("motif"))
        elif a == "set_localisation":
            avant = _snapshot_localisation(cur, ids)
            cur.execute(f"UPDATE exemplaires SET localisation=%s WHERE id IN ({placeholders})",
                        [pr["valeur"]] + ids)
            affected = cur.rowcount
            _log_localisation(cur, ids, avant, pid, int(user["sub"]), pr.get("motif"))
        elif a == "set_section":
            avant = _snapshot_localisation(cur, ids)
            cur.execute(f"UPDATE exemplaires SET section=%s WHERE id IN ({placeholders})",
                        [pr["valeur"]] + ids)
            affected = cur.rowcount
            _log_localisation(cur, ids, avant, pid, int(user["sub"]), pr.get("motif"))
        elif a == "set_type_doc":
            cur.execute(f"UPDATE exemplaires SET type_doc=%s WHERE id IN ({placeholders})",
                        [pr["valeur"]] + ids)
            affected = cur.rowcount
        elif a == "set_pret_possible":
            val = 1 if pr.get("valeur") in (True, "true", "1", 1, "oui") else 0
            cur.execute(f"UPDATE exemplaires SET pret_possible=%s WHERE id IN ({placeholders})",
                        [val] + ids)
            affected = cur.rowcount
        elif a == "set_reservable":
            val = 1 if pr.get("valeur") in (True, "true", "1", 1, "oui") else 0
            cur.execute(f"UPDATE exemplaires SET reservable=%s WHERE id IN ({placeholders})",
                        [val] + ids)
            affected = cur.rowcount
        elif a == "set_flottant":
            val = 1 if pr.get("flottant") in (True, "true", "1", 1) else 0
            cur.execute(f"UPDATE exemplaires SET flottant=%s WHERE id IN ({placeholders})",
                        [val] + ids)
            affected = cur.rowcount
        elif a == "set_cote_type":
            from services import exemplaire_cotation
            valeur = pr.get("valeur")
            if not exemplaire_cotation.valide(valeur):
                raise HTTPException(400, f"Type de cote inconnu : {valeur}")
            cur.execute(f"UPDATE exemplaires SET cote_type=%s WHERE id IN ({placeholders})",
                        [valeur or None] + ids)
            affected = cur.rowcount
        elif a in ("set_zone_locale_1", "set_zone_locale_2", "set_zone_locale_3"):
            numero = int(a[-1])
            valeur = pr.get("valeur") or None
            if valeur:
                cur.execute("SELECT valeur FROM exemplaire_zones_locales_valeurs "
                            "WHERE zone_numero=%s AND actif=1", (numero,))
                autorisees = {r["valeur"] for r in cur.fetchall()}
                if autorisees and valeur not in autorisees:
                    raise HTTPException(400, f"Valeur hors liste pour la zone locale {numero} : {valeur}")
            cur.execute(f"UPDATE exemplaires SET zone_locale_{numero}=%s WHERE id IN ({placeholders})",
                        [valeur] + ids)
            affected = cur.rowcount
        elif a == "set_localisation_temporaire":
            # Envoyer un lot en exposition : la localisation permanente reste en
            # place, et l'échéance saisie ramènera seule les exemplaires au rayon.
            valeur = pr.get("valeur") or None
            fin = pr.get("date_fin") or None
            avant = _snapshot_localisation(cur, ids)
            cur.execute(
                f"UPDATE exemplaires SET localisation_temporaire=%s, localisation_temporaire_fin=%s "
                f"WHERE id IN ({placeholders})", [valeur, fin] + ids)
            affected = cur.rowcount
            for exemplaire_id in ids:
                anc = avant.get(exemplaire_id, (None, None, None))
                cur.execute(
                    """INSERT INTO exemplaire_localisation_hist
                       (exemplaire_id, ancien_site_id, ancienne_localisation, ancienne_section,
                        nouveau_site_id, nouvelle_localisation, nouvelle_section,
                        origine, panier_id, agent_id, motif)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,'temporaire',%s,%s,%s)""",
                    (exemplaire_id, anc[0], anc[1], anc[2], anc[0], valeur or anc[1], anc[2],
                     pid, int(user["sub"]),
                     pr.get("motif") or (f"Localisation temporaire jusqu'au {fin}" if fin
                                         else "Retour à la localisation permanente")),
                )
        elif a in ("desincorporer", "desherber"):
            # Vérifier les périodiques
            cur.execute(f"""
                SELECT COUNT(*) AS c FROM exemplaires e
                JOIN notices n ON n.id = e.notice_id
                JOIN periodiques_abonnements pa ON pa.notice_id = n.id
                JOIN periodiques_numeros pn ON pn.abonnement_id = pa.id
                WHERE e.id IN ({placeholders})
                AND pn.statut IN ('attendu','retard','manquant')
            """, ids)
            perio_warn = cur.fetchone()["c"]
            if perio_warn > 0:
                raise HTTPException(400, f"{perio_warn} exemplaire(s) lié(s) à un périodique avec des numéros en attente — vérifiez le bulletinage")
            motif = (pr or {}).get("motif_pilon")
            if motif:
                cur.execute(f"UPDATE exemplaires SET statut='desherbee', motif_pilon=%s WHERE id IN ({placeholders})", [motif] + ids)
            else:
                cur.execute(f"UPDATE exemplaires SET statut='desherbee' WHERE id IN ({placeholders})", ids)
            affected = cur.rowcount
        elif a == "desherber_complet":
            # Désherbage complet : supprime l'exemplaire + notice si dernier exemplaire
            # 1. Vérifier qu'aucun n'est en prêt
            cur.execute(f"SELECT COUNT(*) AS c FROM exemplaires WHERE id IN ({placeholders}) AND statut='pretee'", ids)
            en_pret = cur.fetchone()["c"]
            if en_pret > 0:
                raise HTTPException(400, f"{en_pret} exemplaire(s) actuellement en prêt — retour nécessaire avant désherbage")
            # 1b. Vérifier les exemplaires de périodiques — pas de désherbage si numéros en attente/retard/manquant
            cur.execute(f"""
                SELECT COUNT(*) AS c FROM exemplaires e
                JOIN notices n ON n.id = e.notice_id
                JOIN periodiques_abonnements pa ON pa.notice_id = n.id
                JOIN periodiques_numeros pn ON pn.abonnement_id = pa.id
                WHERE e.id IN ({placeholders})
                AND pn.statut IN ('attendu','retard','manquant')
            """, ids)
            perio_bloque = cur.fetchone()["c"]
            if perio_bloque > 0:
                raise HTTPException(400, f"{perio_bloque} exemplaire(s) lié(s) à un périodique avec des numéros en attente ou manquants — vérifiez le bulletinage avant de désherber")
            # 2. Identifier les notices qui n'auront plus d'exemplaire après suppression
            cur.execute(f"SELECT DISTINCT notice_id, site_id, code_barres FROM exemplaires WHERE id IN ({placeholders})", ids)
            exemplaires_supprimes = cur.fetchall()
            notice_ids = sorted({r["notice_id"] for r in exemplaires_supprimes})
            # Départ de chaque exemplaire, bibliothèque par bibliothèque : c'est
            # cette trace que l'entrepôt sert dans les sets « bibliothèque ».
            hist.journal_notice_lignes(
                cur,
                [(r["notice_id"], "suppression_exemplaire", "code_barres",
                  r.get("code_barres"), None, "lot", r.get("site_id"),
                  "Désherbage depuis un panier") for r in exemplaires_supprimes],
                user=user)
            # 3. Supprimer les exemplaires
            cur.execute(f"DELETE FROM exemplaires WHERE id IN ({placeholders})", ids)
            affected = cur.rowcount
            # 4. Supprimer les notices orphelines
            notices_supprimees = 0
            orphelines = []
            for nid in notice_ids:
                cur.execute("SELECT COUNT(*) AS c FROM exemplaires WHERE notice_id=%s", (nid,))
                if cur.fetchone()["c"] == 0:
                    orphelines.append(nid)
            if orphelines:
                hist.tombstone_notices(cur, orphelines, user=user, origine="lot",
                                       motif="Notice orpheline après désherbage")
                ph_orph = ",".join(["%s"] * len(orphelines))
                cur.execute(f"DELETE FROM notices WHERE id IN ({ph_orph})", orphelines)
                notices_supprimees = len(orphelines)
            conn.commit()
            cur.close()
            return {"ok": True, "exemplaires_supprimes": affected, "notices_supprimees": notices_supprimees}
        elif a == "supprimer":
            # Vérifier qu'aucun exemplaire n'est en prêt
            cur.execute(f"SELECT COUNT(*) AS c FROM exemplaires WHERE id IN ({placeholders}) AND statut='pretee'", ids)
            en_pret = cur.fetchone()["c"]
            if en_pret > 0:
                raise HTTPException(400, f"{en_pret} exemplaire(s) actuellement en prêt — impossible de supprimer")
            cur.execute(f"SELECT notice_id, site_id, code_barres FROM exemplaires WHERE id IN ({placeholders})", ids)
            hist.journal_notice_lignes(
                cur,
                [(r["notice_id"], "suppression_exemplaire", "code_barres",
                  r.get("code_barres"), None, "lot", r.get("site_id"),
                  "Suppression depuis un panier") for r in cur.fetchall()],
                user=user)
            cur.execute(f"DELETE FROM exemplaires WHERE id IN ({placeholders})", ids)
            affected = cur.rowcount

    # ── Autorités ─────────────────────────────────────────────────────────────
    elif t == "autorite":
        if a == "set_statut":
            cur.execute(f"UPDATE autorites SET statut=%s WHERE id IN ({placeholders})",
                        [pr["valeur"]] + ids)
            affected = cur.rowcount
            action = "suppression" if pr["valeur"] == "supprimee" else "modification"
            hist.journal_autorite_lignes(
                cur,
                [(aid, action, "statut", None, pr["valeur"], "lot",
                  "Modification en masse depuis un panier") for aid in ids],
                user=user)
        elif a == "fusionner":
            cible_id = int(pr.get("cible_id", 0))
            if not cible_id: raise HTTPException(400, "cible_id requis pour fusion")
            for aid in ids:
                if aid == cible_id: continue
                cur.execute("UPDATE zone_autorite_links SET autorite_id=%s WHERE autorite_id=%s",
                            (cible_id, aid))
                hist.journal_autorite_lignes(
                    cur,
                    [(cible_id, "fusion", "fusion_avec", None, str(aid), "lot",
                      f"Fusion de l'autorité {aid} dans l'autorité {cible_id}"),
                     (aid, "suppression", "statut", None, "supprimee", "lot",
                      f"Fusionnée dans l'autorité {cible_id}")],
                    user=user)
                cur.execute("UPDATE autorites SET statut='supprimee' WHERE id=%s", (aid,))
                affected += 1

    # Journalise l'état avant action (correction en masse annulable)
    operation_id = None
    if scalar and affected and before_snapshot:
        operation_id = _record_operation(cur, pid, int(user["sub"]), t, a, scalar, pr, before_snapshot)

    conn.commit()
    cur.close()

    # Réindexer les notices si nécessaire
    if t == "notice" and a in ("set_zone", "set_statut", "set_type_doc"):
        try:
            import search_sync
            conn2 = conn
            cur2 = conn2.cursor(dictionary=True)
            for nid in ids:
                cur2.execute("SELECT id,type_doc,statut FROM notices WHERE id=%s", (nid,))
                n = cur2.fetchone()
                if n:
                    cur2.execute("SELECT id,code,ind1,ind2,position FROM zones WHERE notice_id=%s ORDER BY position", (nid,))
                    zrows = cur2.fetchall()
                    nf = {"id": n["id"], "type_doc": n["type_doc"], "statut": n["statut"], "zones": []}
                    for zr in zrows:
                        cur2.execute("SELECT code,valeur,position FROM sous_zones WHERE zone_id=%s ORDER BY position", (zr["id"],))
                        nf["zones"].append({"id": zr["id"], "code": zr["code"], "ind1": zr["ind1"], "ind2": zr["ind2"],
                                            "position": zr["position"], "sous_zones": cur2.fetchall()})
                    search_sync.index_notice(nf, [])
            cur2.close()
        except Exception:
            pass

    return {
        "ok": True, "affected": affected, "operation_id": operation_id,
        "rapport": {
            "action": a, "type_entite": t,
            "total": len(ids), "modifies": affected,
            "non_modifies": max(0, len(ids) - affected),
        },
    }


# ── Exécution différée planifiée des corrections en masse ──────────────────────

class PlanifIn(BaseModel):
    action: str
    params: dict = {}
    date_execution: str          # ISO 'YYYY-MM-DD HH:MM'


@router.post("/{pid}/actions/planifier", summary="Planifier une correction en masse",
             description="Diffère l'exécution d'une correction scalaire (statut, localisation, "
                         "section, type, prêtable, réservable) à une date donnée, pour les gros volumes.")
def planifier_action(pid: int, body: PlanifIn, conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, type_entite FROM paniers WHERE id=%s AND user_id=%s", (pid, int(user["sub"])))
    p = cur.fetchone()
    if not p:
        cur.close(); raise HTTPException(404, "Panier introuvable")
    if (p["type_entite"], body.action) not in SCALAR_ACTIONS:
        cur.close(); raise HTTPException(400, "Seules les corrections scalaires sont planifiables (statut, localisation, section, type, prêtable, réservable)")
    # Le lot se contrôle dès la planification, avec le périmètre de l'agent qui la demande.
    cur.execute("SELECT item_id FROM panier_items WHERE panier_id=%s", (pid,))
    perimetre.refuser_lot_hors_perimetre(conn, user, p["type_entite"], [r["item_id"] for r in cur.fetchall()])
    params = dict(body.params or {})
    if p["type_entite"] == "exemplaire" and body.action == "set_site":
        params["site_id"] = perimetre.site_cible(conn, user, params.get("site_id"))
    if p["type_entite"] == "exemplaire" and body.action == "set_statut":
        statuts_exemplaire.exiger(cur, "statut", params.get("valeur"))
    if p["type_entite"] == "exemplaire" and body.action == "set_code_gestion":
        statuts_exemplaire.exiger(cur, "gestion", params.get("valeur"))
    cur2 = conn.cursor()
    cur2.execute(
        "INSERT INTO batch_jobs (panier_id, type_entite, action, params, date_execution, user_id) "
        "VALUES (%s,%s,%s,%s,%s,%s)",
        (pid, p["type_entite"], body.action, json.dumps(params), body.date_execution, int(user["sub"])))
    jid = cur2.lastrowid
    conn.commit(); cur2.close(); cur.close()
    return {"id": jid, "statut": "en_attente", "date_execution": body.date_execution}


@router.get("/batch-jobs", summary="Corrections en masse planifiées")
def list_batch_jobs(conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, panier_id, type_entite, action, date_execution, statut, rapport, created_at "
                "FROM batch_jobs WHERE user_id=%s ORDER BY created_at DESC LIMIT 50", (int(user["sub"]),))
    rows = cur.fetchall()
    for r in rows:
        for k, v in r.items():
            if hasattr(v, "isoformat"):
                r[k] = v.isoformat()
        if r.get("rapport"):
            try:
                r["rapport"] = json.loads(r["rapport"])
            except Exception:
                pass
    cur.close()
    return rows


@router.delete("/batch-jobs/{jid}", summary="Annuler une correction planifiée")
def delete_batch_job(jid: int, conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("DELETE FROM batch_jobs WHERE id=%s AND user_id=%s AND statut='en_attente'", (jid, int(user["sub"])))
    n = cur.rowcount
    conn.commit(); cur.close()
    if not n:
        raise HTTPException(400, "Tâche introuvable ou déjà exécutée")
    return {"ok": True}


# ── Restauration de localisation (bibliothèque éphémère) ──────────────────────
@router.post("/{pid}/restaurer-localisation",
             summary="Restaurer la localisation précédente",
             description="Annule la dernière réaffectation de localisation effectuée via ce panier "
                         "(bibliothèque éphémère) : chaque exemplaire retrouve son site/localisation/"
                         "section d'avant le dernier mouvement tracé pour ce panier.")
def restaurer_localisation(pid: int, conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, type_entite FROM paniers WHERE id=%s AND user_id=%s", (pid, int(user["sub"])))
    p = cur.fetchone()
    if not p:
        raise HTTPException(404, "Panier introuvable")
    if p["type_entite"] != "exemplaire":
        raise HTTPException(400, "Restauration réservée aux paniers d'exemplaires")

    # Dernier mouvement tracé par exemplaire pour ce panier
    cur.execute("""
        SELECT h.exemplaire_id, h.ancien_site_id, h.ancienne_localisation, h.ancienne_section
        FROM exemplaire_localisation_hist h
        JOIN (
            SELECT exemplaire_id, MAX(id) AS max_id
            FROM exemplaire_localisation_hist
            WHERE panier_id=%s
            GROUP BY exemplaire_id
        ) d ON d.max_id = h.id
    """, (pid,))
    lignes = cur.fetchall()
    if not lignes:
        return {"ok": True, "restored": 0}

    ids = [l["exemplaire_id"] for l in lignes]
    avant = _snapshot_localisation(cur, ids)
    for l in lignes:
        cur.execute(
            "UPDATE exemplaires SET site_id=%s, localisation=%s, section=%s WHERE id=%s",
            (l["ancien_site_id"], l["ancienne_localisation"], l["ancienne_section"], l["exemplaire_id"]),
        )
    _log_localisation(cur, ids, avant, pid, int(user["sub"]),
                      "Restauration localisation (bibliothèque éphémère)")
    conn.commit()
    cur.close()
    return {"ok": True, "restored": len(ids)}
