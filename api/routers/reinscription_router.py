"""Réinscription en ligne.

L'usager authentifié déclenche une demande de réinscription depuis Mon compte
(gardée par le paramètre `reinscription_en_ligne_active`). Un agent la valide
en back-office : la date d'expiration est prolongée de la durée de l'abonnement
(sans perdre le temps restant). Rejet possible avec motif.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from db import get_db
from auth import require_module_admin
from routers.opac import get_current_patron

public_router = APIRouter(prefix="/api/public", tags=["reinscription"])
admin_router = APIRouter(prefix="/api/admin/reinscriptions", tags=["admin-reinscription"])


def _param(conn, cle, default=""):
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle=%s", (cle,))
    r = cur.fetchone()
    cur.close()
    return r[0] if r and r[0] is not None else default


@public_router.get("/mon-compte/reinscription", summary="Statut de réinscription de l'usager")
def statut_reinscription(patron=Depends(get_current_patron), conn=Depends(get_db)):
    actif = _param(conn, "reinscription_en_ligne_active", "1") != "0"
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT date_expiration FROM usagers WHERE id=%s", (patron["sub"],))
    u = cur.fetchone() or {}
    cur.execute("SELECT id, statut, date_demande FROM demandes_reinscription WHERE usager_id=%s ORDER BY id DESC LIMIT 1",
                (patron["sub"],))
    d = cur.fetchone()
    cur.close()
    if d:
        d["date_demande"] = str(d["date_demande"])
    return {
        "active": actif,
        "date_expiration": str(u["date_expiration"]) if u.get("date_expiration") else None,
        "demande_en_cours": bool(d and d["statut"] == "en_attente"),
        "derniere_demande": d,
    }


@public_router.post("/mon-compte/reinscription", status_code=201, summary="Déclencher une demande de réinscription")
def demander_reinscription(patron=Depends(get_current_patron), conn=Depends(get_db)):
    if _param(conn, "reinscription_en_ligne_active", "1") == "0":
        raise HTTPException(403, "La réinscription en ligne n'est pas activée. Contactez votre bibliothèque.")
    cur = conn.cursor()
    cur.execute("SELECT id FROM demandes_reinscription WHERE usager_id=%s AND statut='en_attente'", (patron["sub"],))
    if cur.fetchone():
        cur.close()
        raise HTTPException(400, "Une demande de réinscription est déjà en cours.")
    cur.execute("INSERT INTO demandes_reinscription (usager_id) VALUES (%s)", (patron["sub"],))
    conn.commit()
    cur.close()
    return {"ok": True}


@admin_router.get("", summary="Demandes de réinscription (back-office)")
def list_reinscriptions(statut: str = Query("en_attente"), conn=Depends(get_db),
                        _=Depends(require_module_admin("usagers"))):
    cur = conn.cursor(dictionary=True)
    cur.execute("""SELECT d.id, d.usager_id, d.date_demande, d.statut, d.motif,
                          u.numero, u.nom, u.prenom, u.email, u.date_expiration
                   FROM demandes_reinscription d JOIN usagers u ON u.id = d.usager_id
                   WHERE d.statut = %s ORDER BY d.date_demande""", (statut,))
    rows = cur.fetchall()
    cur.close()
    for r in rows:
        r["date_demande"] = str(r["date_demande"])
        r["date_expiration"] = str(r["date_expiration"]) if r["date_expiration"] else None
    return rows


@admin_router.post("/{did}/valider", summary="Valider une réinscription (prolonge l'abonnement)")
def valider_reinscription(did: int, conn=Depends(get_db), user=Depends(require_module_admin("usagers"))):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM demandes_reinscription WHERE id=%s", (did,))
    d = cur.fetchone()
    if not d or d["statut"] != "en_attente":
        cur.close()
        raise HTTPException(400, "Demande introuvable ou déjà traitée")
    cur.execute("""UPDATE usagers u
                   LEFT JOIN types_abonnement ta ON ta.id = u.type_abonnement_id
                   SET u.date_expiration = DATE_ADD(
                         GREATEST(CURDATE(), COALESCE(u.date_expiration, CURDATE())),
                         INTERVAL COALESCE(ta.duree_mois, 12) MONTH)
                   WHERE u.id = %s""", (d["usager_id"],))
    cur.execute("UPDATE demandes_reinscription SET statut='validee', traite_par=%s, date_traitement=NOW() WHERE id=%s",
                (user.get("login", ""), did))
    cur.execute("SELECT date_expiration FROM usagers WHERE id=%s", (d["usager_id"],))
    newexp = cur.fetchone()["date_expiration"]
    conn.commit()
    cur.close()
    return {"ok": True, "date_expiration": str(newexp)}


@admin_router.post("/{did}/rejeter", summary="Rejeter une réinscription")
def rejeter_reinscription(did: int, motif: str = Query(""), conn=Depends(get_db),
                          user=Depends(require_module_admin("usagers"))):
    cur = conn.cursor()
    cur.execute("UPDATE demandes_reinscription SET statut='rejetee', motif=%s, traite_par=%s, date_traitement=NOW() "
                "WHERE id=%s AND statut='en_attente'", (motif, user.get("login", ""), did))
    if cur.rowcount == 0:
        cur.close()
        raise HTTPException(400, "Impossible de rejeter cette demande")
    conn.commit()
    cur.close()
    return {"ok": True}
