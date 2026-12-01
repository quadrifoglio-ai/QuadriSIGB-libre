"""
Router Localisations hiérarchiques — arborescence récursive par site (profondeur
illimitée), chemin matérialisé (`path`) pour le filtrage par sous-arbre.

Gère le référentiel arborescent. L'affectation d'un exemplaire à un nœud (et la
synchronisation dénormalisée section/localisation) se fait côté circulation/paniers.
"""
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from db import get_db
from auth import get_current_user, require_module_admin

router = APIRouter(prefix="/api/localisations", tags=["localisations"])

COLS = ["id", "site_id", "parent_id", "code", "libelle", "position", "profondeur", "path", "actif"]


class NoeudIn(BaseModel):
    site_id: int
    parent_id: Optional[int] = None
    libelle: str
    code: Optional[str] = ""
    position: int = 0


class NoeudUpdate(BaseModel):
    libelle: Optional[str] = None
    code: Optional[str] = None
    position: Optional[int] = None
    parent_id: Optional[int] = None      # déplacement
    move: bool = False                   # True pour prendre en compte parent_id (y.c. NULL = racine)


def _build_tree(rows, parent_id=None):
    """Reconstruit l'arbre imbriqué (comme le thésaurus)."""
    out = []
    for r in rows:
        if r["parent_id"] == parent_id:
            node = dict(r)
            node["enfants"] = _build_tree(rows, r["id"])
            out.append(node)
    return out


@router.get("", summary="Arborescence des localisations d'un site")
def list_localisations(site_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute(
        f"SELECT {','.join(COLS)} FROM localisations_hier WHERE site_id=%s ORDER BY path, position, libelle",
        (site_id,),
    )
    rows = cur.fetchall()
    cur.close()
    return {"site_id": site_id, "arbre": _build_tree(rows), "noeuds": rows}


@router.post("", status_code=201, summary="Créer un nœud de localisation")
def create_noeud(body: NoeudIn, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor(dictionary=True)
    site_id = body.site_id
    if body.parent_id is not None:
        cur.execute("SELECT site_id, path, profondeur FROM localisations_hier WHERE id=%s", (body.parent_id,))
        parent = cur.fetchone()
        if not parent:
            raise HTTPException(404, "Nœud parent introuvable")
        site_id = parent["site_id"]
        parent_path, profondeur = parent["path"], parent["profondeur"] + 1
    else:
        parent_path, profondeur = "/", 1
    w = conn.cursor()
    w.execute(
        "INSERT INTO localisations_hier (site_id, parent_id, code, libelle, position, profondeur) "
        "VALUES (%s,%s,%s,%s,%s,%s)",
        (site_id, body.parent_id, body.code or "", body.libelle, body.position, profondeur),
    )
    nid = w.lastrowid
    path = f"{parent_path}{nid}/"
    w.execute("UPDATE localisations_hier SET path=%s WHERE id=%s", (path, nid))
    conn.commit()
    w.close()
    cur.execute(f"SELECT {','.join(COLS)} FROM localisations_hier WHERE id=%s", (nid,))
    row = cur.fetchone()
    cur.close()
    return row


@router.put("/{nid}", summary="Renommer ou déplacer un nœud")
def update_noeud(nid: int, body: NoeudUpdate, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, site_id, path, profondeur FROM localisations_hier WHERE id=%s", (nid,))
    node = cur.fetchone()
    if not node:
        raise HTTPException(404, "Nœud introuvable")

    w = conn.cursor()
    # Renommage / champs simples
    sets, vals = [], []
    if body.libelle is not None:
        sets.append("libelle=%s"); vals.append(body.libelle)
    if body.code is not None:
        sets.append("code=%s"); vals.append(body.code)
    if body.position is not None:
        sets.append("position=%s"); vals.append(body.position)
    if sets:
        w.execute(f"UPDATE localisations_hier SET {','.join(sets)} WHERE id=%s", vals + [nid])

    # Déplacement (recalcul du chemin du nœud + de tout son sous-arbre)
    if body.move:
        old_path = node["path"]
        if body.parent_id is not None:
            cur.execute("SELECT site_id, path, profondeur FROM localisations_hier WHERE id=%s", (body.parent_id,))
            parent = cur.fetchone()
            if not parent:
                raise HTTPException(404, "Nœud parent introuvable")
            # interdiction de déplacer sous soi-même ou un descendant (cycle)
            if parent["path"].startswith(old_path):
                raise HTTPException(400, "Déplacement impossible : cible dans le sous-arbre du nœud")
            new_parent_path, new_prof = parent["path"], parent["profondeur"] + 1
            new_site = parent["site_id"]
        else:
            new_parent_path, new_prof = "/", 1
            new_site = node["site_id"]
        new_path = f"{new_parent_path}{nid}/"
        if new_path != old_path:
            # nœud lui-même
            w.execute(
                "UPDATE localisations_hier SET parent_id=%s, path=%s, profondeur=%s, site_id=%s WHERE id=%s",
                (body.parent_id, new_path, new_prof, new_site, nid),
            )
            # descendants : remplacer le préfixe old_path par new_path (motifs LIKE passés en paramètres)
            w.execute(
                "UPDATE localisations_hier "
                "SET path = CONCAT(%s, SUBSTRING(path, CHAR_LENGTH(%s)+1)), site_id=%s "
                "WHERE path LIKE %s AND id <> %s",
                (new_path, old_path, new_site, old_path + "_%", nid),
            )
            # profondeur recalculée pour tout le sous-arbre déplacé (nb de segments du chemin)
            w.execute(
                "UPDATE localisations_hier "
                "SET profondeur = CHAR_LENGTH(path) - CHAR_LENGTH(REPLACE(path, '/', '')) - 1 "
                "WHERE path LIKE %s",
                (new_path + "%",),
            )
    conn.commit()
    w.close()
    cur.execute(f"SELECT {','.join(COLS)} FROM localisations_hier WHERE id=%s", (nid,))
    row = cur.fetchone()
    cur.close()
    return row


@router.delete("/{nid}", status_code=204, summary="Supprimer un nœud (si vide)")
def delete_noeud(nid: int, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT COUNT(*) AS n FROM localisations_hier WHERE parent_id=%s", (nid,))
    if cur.fetchone()["n"] > 0:
        cur.close()
        raise HTTPException(400, "Ce nœud a des sous-localisations — supprimez-les ou déplacez-les d'abord")
    cur.execute("SELECT COUNT(*) AS n FROM exemplaires WHERE localisation_id=%s", (nid,))
    if cur.fetchone()["n"] > 0:
        cur.close()
        raise HTTPException(400, "Des exemplaires sont rattachés à cette localisation — réaffectez-les d'abord")
    w = conn.cursor()
    w.execute("DELETE FROM localisations_hier WHERE id=%s", (nid,))
    conn.commit()
    w.close()
    cur.close()
