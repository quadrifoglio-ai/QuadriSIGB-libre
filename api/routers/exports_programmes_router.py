"""
Exports programmés.

Programmation d'exports automatiques récurrents : un modèle d'export enregistré
est rejoué périodiquement par l'ordonnanceur et envoyé par courriel. CRUD +
déclenchement manuel.
"""
import re
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional
from db import get_db
from auth import get_current_user

router = APIRouter(prefix="/api/exports-programmes", tags=["exports-programmes"])

_FREQUENCES = {"quotidien", "hebdomadaire", "mensuel"}


class ExportProgIn(BaseModel):
    nom: str
    modele_id: int
    email: str
    frequence: str = "hebdomadaire"
    actif: bool = True


def _row(r) -> dict:
    return {
        "id": r[0], "nom": r[1], "modele_id": r[2], "email": r[3],
        "frequence": r[4], "actif": bool(r[5]),
        "last_run": str(r[6]) if r[6] else None,
        "derniere_erreur": r[7],
        "modele_nom": r[8],
    }


_SELECT = ("SELECT p.id, p.nom, p.modele_id, p.email, p.frequence, p.actif, "
           "p.last_run, p.derniere_erreur, m.nom "
           "FROM exports_programmes p LEFT JOIN modeles_export m ON m.id=p.modele_id")


@router.get("", summary="Lister les exports programmés")
def list_exports(conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute(_SELECT + " WHERE p.user_id=%s ORDER BY p.nom", (int(user["sub"]),))
    rows = cur.fetchall()
    cur.close()
    return [_row(r) for r in rows]


@router.post("", status_code=201, summary="Programmer un export")
def create_export(body: ExportProgIn, conn=Depends(get_db), user=Depends(get_current_user)):
    if body.frequence not in _FREQUENCES:
        raise HTTPException(400, f"Fréquence invalide ({', '.join(sorted(_FREQUENCES))}).")
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", (body.email or "").strip()):
        raise HTTPException(400, "Adresse de courriel invalide.")
    cur = conn.cursor()
    cur.execute("SELECT id FROM modeles_export WHERE id=%s", (body.modele_id,))
    if not cur.fetchone():
        cur.close()
        raise HTTPException(404, "Modèle d'export introuvable.")
    cur.execute(
        "INSERT INTO exports_programmes (user_id, nom, modele_id, email, frequence, actif) "
        "VALUES (%s,%s,%s,%s,%s,%s)",
        (int(user["sub"]), body.nom, body.modele_id, body.email.strip(), body.frequence,
         1 if body.actif else 0))
    nid = cur.lastrowid
    conn.commit()
    cur.close()
    return {"id": nid, "ok": True}


@router.patch("/{pid}/toggle", summary="Activer/désactiver un export programmé")
def toggle_export(pid: int, conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("UPDATE exports_programmes SET actif=1-actif WHERE id=%s AND user_id=%s",
                (pid, int(user["sub"])))
    conn.commit()
    cur.close()
    return {"ok": True}


@router.delete("/{pid}", summary="Supprimer un export programmé")
def delete_export(pid: int, conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("DELETE FROM exports_programmes WHERE id=%s AND user_id=%s", (pid, int(user["sub"])))
    conn.commit()
    cur.close()
    return {"ok": True}


@router.post("/{pid}/executer", summary="Exécuter maintenant",
             description="Déclenche immédiatement l'export programmé (génération + envoi par courriel).")
def run_now(pid: int, conn=Depends(get_db), user=Depends(get_current_user)):
    from services.export_runner import executer_export
    cur = conn.cursor()
    cur.execute(_SELECT + " WHERE p.id=%s AND p.user_id=%s", (pid, int(user["sub"])))
    r = cur.fetchone()
    cur.close()
    if not r:
        raise HTTPException(404, "Export programmé introuvable.")
    prog = _row(r)
    ok, message = executer_export(conn, prog)
    cur = conn.cursor()
    if ok:
        cur.execute("UPDATE exports_programmes SET last_run=NOW(), derniere_erreur=NULL WHERE id=%s", (pid,))
    else:
        cur.execute("UPDATE exports_programmes SET derniere_erreur=%s WHERE id=%s", (message, pid))
    conn.commit()
    cur.close()
    if not ok:
        raise HTTPException(502, message)
    return {"ok": True, "message": message}
