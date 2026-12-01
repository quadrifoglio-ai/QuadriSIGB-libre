"""
Droits d'accès au DAM — contrats nommés (matrice de droits) assignables aux
usagers, et résolution des droits effectifs pour le portail / le service d'images.
"""
from fastapi import APIRouter, Depends, HTTPException, Header
from pydantic import BaseModel
from typing import Optional
from db import get_db
from auth import require_module_admin
from routers.contributions_router import _try_get_patron

admin_router = APIRouter(prefix="/api/admin/dam-contrats", tags=["dam-droits"])
public_router = APIRouter(prefix="/api/public/dam", tags=["dam-droits"])
_admin = require_module_admin("catalogage")

CHAMPS = ["consultation", "acces_br", "dl_br", "dl_hd", "impression", "sans_filigrane"]

# Droit par défaut si aucun contrat configuré : consultation + BR filigranée, rien d'autre.
_FALLBACK = {"consultation": 1, "acces_br": 1, "dl_br": 0, "dl_hd": 0, "impression": 0, "sans_filigrane": 0}


class ContratIn(BaseModel):
    nom: str
    consultation: bool = True
    acces_br: bool = True
    dl_br: bool = False
    dl_hd: bool = False
    impression: bool = False
    sans_filigrane: bool = False
    defaut_anonyme: bool = False
    defaut_authentifie: bool = False


def _rows(cur):
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def droits_effectifs(conn, patron: Optional[dict]) -> dict:
    """Renvoie la matrice de droits applicable au demandeur (anonyme ou patron)."""
    cur = conn.cursor()
    contrat = None
    if patron and str(patron.get("sub", "")).isdigit():
        cur.execute("SELECT dam_contrat_id FROM usagers WHERE id=%s", (int(patron["sub"]),))
        row = cur.fetchone()
        if row and row[0]:
            cur.execute("SELECT * FROM dam_contrats WHERE id=%s", (row[0],))
            r = _rows(cur)
            contrat = r[0] if r else None
    if contrat is None:
        col = "defaut_authentifie" if patron else "defaut_anonyme"
        cur.execute(f"SELECT * FROM dam_contrats WHERE {col}=1 LIMIT 1")
        r = _rows(cur)
        contrat = r[0] if r else None
    cur.close()
    if not contrat:
        return dict(_FALLBACK)
    return {k: int(contrat.get(k, 0)) for k in CHAMPS}


# ── Public : droits effectifs du demandeur ───────────────────────────────────

@public_router.get("/droits", summary="Droits d'accès DAM effectifs",
                   description="Renvoie la matrice de droits (consultation, accès BR, téléchargement BR/HD, impression, filigrane) applicable au demandeur — anonyme ou usager authentifié.")
def mes_droits(authorization: Optional[str] = Header(None), conn=Depends(get_db)):
    return droits_effectifs(conn, _try_get_patron(authorization))


# ── Admin : gestion des contrats ─────────────────────────────────────────────

@admin_router.get("", summary="Lister les contrats d'accès DAM")
def list_contrats(conn=Depends(get_db), _=Depends(_admin)):
    cur = conn.cursor()
    cur.execute("SELECT * FROM dam_contrats ORDER BY nom")
    r = _rows(cur); cur.close()
    return r


@admin_router.post("", summary="Créer un contrat d'accès")
def create_contrat(body: ContratIn, conn=Depends(get_db), _=Depends(_admin)):
    cur = conn.cursor()
    _unset_defauts(cur, body)
    cur.execute(
        """INSERT INTO dam_contrats
           (nom, consultation, acces_br, dl_br, dl_hd, impression, sans_filigrane, defaut_anonyme, defaut_authentifie)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (body.nom, *[int(getattr(body, c)) for c in CHAMPS], int(body.defaut_anonyme), int(body.defaut_authentifie)),
    )
    conn.commit(); cid = cur.lastrowid; cur.close()
    return {"id": cid}


@admin_router.put("/{cid}", summary="Modifier un contrat d'accès")
def update_contrat(cid: int, body: ContratIn, conn=Depends(get_db), _=Depends(_admin)):
    cur = conn.cursor()
    _unset_defauts(cur, body, exclude=cid)
    cur.execute(
        """UPDATE dam_contrats SET nom=%s, consultation=%s, acces_br=%s, dl_br=%s, dl_hd=%s,
           impression=%s, sans_filigrane=%s, defaut_anonyme=%s, defaut_authentifie=%s WHERE id=%s""",
        (body.nom, *[int(getattr(body, c)) for c in CHAMPS], int(body.defaut_anonyme), int(body.defaut_authentifie), cid),
    )
    conn.commit(); cur.close()
    return {"ok": True}


@admin_router.delete("/{cid}", summary="Supprimer un contrat d'accès")
def delete_contrat(cid: int, conn=Depends(get_db), _=Depends(_admin)):
    cur = conn.cursor()
    cur.execute("UPDATE usagers SET dam_contrat_id=NULL WHERE dam_contrat_id=%s", (cid,))
    cur.execute("DELETE FROM dam_contrats WHERE id=%s", (cid,))
    conn.commit(); cur.close()
    return {"ok": True}


def _unset_defauts(cur, body: ContratIn, exclude: int = 0):
    """Un seul contrat peut être défaut anonyme / défaut authentifié à la fois."""
    if body.defaut_anonyme:
        cur.execute("UPDATE dam_contrats SET defaut_anonyme=0 WHERE id<>%s", (exclude,))
    if body.defaut_authentifie:
        cur.execute("UPDATE dam_contrats SET defaut_authentifie=0 WHERE id<>%s", (exclude,))
