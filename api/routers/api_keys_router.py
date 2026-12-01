"""
Gestion des clés API — accès tiers interopérabilité.
"""
import secrets, hashlib, json
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import List
from db import get_db
from auth import require_admin_general, MODULES
from services import perimetre

router = APIRouter(
    prefix="/api/admin/api-keys",
    tags=["api-keys"],
)


def _sha256(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


class ApiKeyCreate(BaseModel):
    nom: str
    permissions: dict = {}
    # Le périmètre se choisit : tout le réseau, ou une liste de bibliothèques.
    reseau_entier: bool = False
    sites_access: List[int] = []


class PerimetreCleIn(BaseModel):
    reseau_entier: bool = False
    sites_access: List[int] = []


def _perimetre_valide(reseau_entier: bool, sites: list) -> list:
    propres = perimetre.normaliser(sites)
    if not reseau_entier and not propres:
        raise HTTPException(400, "Choisissez le périmètre de la clé : tout le réseau ou au moins une bibliothèque")
    return [] if reseau_entier else propres


@router.get(
    "",
    summary="Lister les clés API",
    description="Retourne toutes les clés API (sans le secret). Réservé admin général.",
)
def list_keys(conn=Depends(get_db), _=Depends(require_admin_general)):
    cur = conn.cursor()
    cur.execute(
        "SELECT id, nom, key_prefix, permissions, created_at, last_used_at, actif, reseau_entier, sites_access "
        "FROM api_keys ORDER BY created_at DESC"
    )
    rows = cur.fetchall()
    cur.close()
    return [
        {
            "id": r[0],
            "nom": r[1],
            "key_prefix": r[2],
            "permissions": json.loads(r[3] or "{}"),
            "created_at": str(r[4]) if r[4] else None,
            "last_used_at": str(r[5]) if r[5] else None,
            "actif": bool(r[6]),
            "reseau_entier": bool(r[7]),
            "sites_access": perimetre.normaliser(r[8]),
        }
        for r in rows
    ]


@router.post(
    "",
    status_code=201,
    summary="Créer une clé API",
    description="Génère une clé API. **La valeur complète n'est retournée qu'une seule fois.** Conserver-la immédiatement.",
)
def create_key(body: ApiKeyCreate, conn=Depends(get_db), user=Depends(require_admin_general)):
    sites = _perimetre_valide(body.reseau_entier, body.sites_access)
    raw = "qsigb_" + secrets.token_hex(20)
    prefix = raw[:12]          # "qsigb_" + 6 chars
    key_hash = _sha256(raw)
    perms = {m: body.permissions.get(m, False) for m in MODULES}
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO api_keys (nom, key_prefix, key_hash, permissions, created_by, reseau_entier, sites_access) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s)",
        (body.nom, prefix, key_hash, json.dumps(perms), int(user["sub"]),
         int(body.reseau_entier), json.dumps(sites))
    )
    new_id = cur.lastrowid
    conn.commit()
    cur.close()
    return {
        "id": new_id,
        "nom": body.nom,
        "key_prefix": prefix,
        "key": raw,          # seul moment où la clé en clair est exposée
        "permissions": perms,
        "reseau_entier": body.reseau_entier,
        "sites_access": sites,
    }


@router.put(
    "/{key_id}/perimetre",
    summary="Modifier le périmètre d'une clé",
)
def modifier_perimetre(key_id: int, body: PerimetreCleIn, conn=Depends(get_db), _=Depends(require_admin_general)):
    sites = _perimetre_valide(body.reseau_entier, body.sites_access)
    cur = conn.cursor()
    cur.execute("SELECT id FROM api_keys WHERE id=%s", (key_id,))
    if not cur.fetchone():
        cur.close()
        raise HTTPException(404, "Clé introuvable")
    cur.execute("UPDATE api_keys SET reseau_entier=%s, sites_access=%s WHERE id=%s",
                (int(body.reseau_entier), json.dumps(sites), key_id))
    conn.commit()
    cur.close()
    return {"ok": True, "reseau_entier": body.reseau_entier, "sites_access": sites}


@router.patch(
    "/{key_id}/toggle",
    summary="Activer / désactiver une clé",
)
def toggle_key(key_id: int, conn=Depends(get_db), _=Depends(require_admin_general)):
    cur = conn.cursor()
    cur.execute("SELECT id FROM api_keys WHERE id=%s", (key_id,))
    if not cur.fetchone():
        cur.close()
        raise HTTPException(404, "Clé introuvable")
    cur.execute("UPDATE api_keys SET actif = NOT actif WHERE id=%s", (key_id,))
    conn.commit()
    cur.close()
    return {"ok": True}


@router.delete(
    "/{key_id}",
    status_code=204,
    summary="Supprimer définitivement une clé",
)
def delete_key(key_id: int, conn=Depends(get_db), _=Depends(require_admin_general)):
    cur = conn.cursor()
    cur.execute("DELETE FROM api_keys WHERE id=%s", (key_id,))
    conn.commit()
    cur.close()
