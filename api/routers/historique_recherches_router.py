"""
Historique des recherches professionnelles.

Mémorisation passive des recherches effectuées en interface professionnelle :
chaque recherche est enregistrée automatiquement pour l'utilisateur courant,
rappelable et relançable. Complémentaire des recherches *enregistrées*
(nommées, persistantes) gérées par recherches_router.
"""
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from typing import Optional
from db import get_db
from auth import get_current_user
import json

router = APIRouter(prefix="/api/historique-recherches", tags=["historique-recherches"])

# Nombre de lignes conservées par utilisateur (purge des plus anciennes)
_MAX_PAR_USER = 50


class HistoriqueIn(BaseModel):
    module: str = "catalogue"   # catalogue, avancee, exemplaires…
    requete: str
    filtres: Optional[dict] = None
    nb_resultats: Optional[int] = None


@router.get("", summary="Historique des recherches",
    description="Recherches récentes de l'utilisateur courant, dédoublonnées sur la requête "
                "(la plus récente prime), classées par date décroissante.")
def list_historique(module: Optional[str] = None, limit: int = 30,
                    conn=Depends(get_db), user=Depends(get_current_user)):
    uid = int(user["sub"])
    cur = conn.cursor(dictionary=True)
    sql = ("SELECT MAX(id) AS id, module, requete, MAX(created_at) AS created_at, "
           "MAX(nb_resultats) AS nb_resultats "
           "FROM historique_recherches WHERE user_id=%s")
    args = [uid]
    if module:
        sql += " AND module=%s"
        args.append(module)
    sql += " GROUP BY module, requete ORDER BY created_at DESC LIMIT %s"
    args.append(max(1, min(limit, 100)))
    cur.execute(sql, tuple(args))
    rows = cur.fetchall()
    cur.close()
    for r in rows:
        if r.get("created_at"):
            r["created_at"] = str(r["created_at"])
    return rows


@router.post("", status_code=201, summary="Mémoriser une recherche",
    description="Enregistre passivement une recherche dans l'historique de l'utilisateur. "
                "Appelé automatiquement par l'interface après chaque recherche aboutie.")
def add_historique(body: HistoriqueIn, conn=Depends(get_db), user=Depends(get_current_user)):
    requete = (body.requete or "").strip()
    if not requete:
        return {"ok": False, "ignore": True}
    uid = int(user["sub"])
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO historique_recherches (user_id, module, requete, filtres, nb_resultats) "
        "VALUES (%s, %s, %s, %s, %s)",
        (uid, body.module, requete[:500],
         json.dumps(body.filtres, ensure_ascii=False) if body.filtres else None,
         body.nb_resultats),
    )
    new_id = cur.lastrowid
    # Purge : ne garder que les _MAX_PAR_USER lignes les plus récentes
    cur.execute(
        "DELETE FROM historique_recherches WHERE user_id=%s AND id NOT IN "
        "(SELECT id FROM (SELECT id FROM historique_recherches WHERE user_id=%s "
        "ORDER BY id DESC LIMIT %s) t)",
        (uid, uid, _MAX_PAR_USER),
    )
    conn.commit()
    cur.close()
    return {"id": new_id, "ok": True}


@router.delete("", summary="Vider l'historique",
    description="Supprime tout l'historique de recherche de l'utilisateur courant.")
def clear_historique(conn=Depends(get_db), user=Depends(get_current_user)):
    uid = int(user["sub"])
    cur = conn.cursor()
    cur.execute("DELETE FROM historique_recherches WHERE user_id=%s", (uid,))
    n = cur.rowcount
    conn.commit()
    cur.close()
    return {"ok": True, "supprimees": n}


@router.delete("/{hid}", summary="Supprimer une ligne d'historique")
def delete_historique(hid: int, conn=Depends(get_db), user=Depends(get_current_user)):
    uid = int(user["sub"])
    cur = conn.cursor()
    cur.execute("DELETE FROM historique_recherches WHERE id=%s AND user_id=%s", (hid, uid))
    conn.commit()
    cur.close()
    return {"ok": True}
