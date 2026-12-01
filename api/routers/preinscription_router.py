"""
(Pré)inscription en ligne d'un nouvel usager.

Un visiteur remplit un formulaire public → une demande de pré-inscription est
créée (statut en_attente). Un agent la valide depuis le back-office : cela crée
le véritable usager (numéro de carte attribué) en réutilisant la logique
d'inscription existante. La demande peut aussi être rejetée (avec motif).

Le formulaire public est sans authentification (donc hors périmètre du
middleware démo lecture-seule) mais gardé par le paramètre `preinscription_active`.
Les écrans back-office exigent la permission module « usagers ».
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional
from datetime import date, datetime

from db import get_db
from auth import require_module_admin
from routers.usagers_router import create_usager, UsagerIn
from services import usagers_doublons

public_router = APIRouter(prefix="/api/public", tags=["preinscription"])
admin_router = APIRouter(prefix="/api/admin/preinscriptions", tags=["admin-preinscription"])


class PreinscriptionIn(BaseModel):
    nom: str
    prenom: Optional[str] = None
    date_naissance: Optional[date] = None
    email: Optional[str] = None
    telephone: Optional[str] = None
    adresse: Optional[str] = None
    code_postal: Optional[str] = None
    ville: Optional[str] = None
    message: Optional[str] = None
    site_souhaite_id: Optional[int] = None
    website: Optional[str] = None  # honeypot anti-spam (doit rester vide)


class RejetIn(BaseModel):
    motif: Optional[str] = None


def _param(cur, cle: str, defaut: str = "0") -> str:
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle=%s", (cle,))
    r = cur.fetchone()
    return r[0] if r and r[0] is not None else defaut


def _row(r) -> dict:
    cols = ["id", "nom", "prenom", "date_naissance", "email", "telephone", "adresse",
            "code_postal", "ville", "message", "site_souhaite_id", "statut",
            "motif_rejet", "usager_id", "traite_par", "traite_at", "created_at"]
    d = dict(zip(cols, r))
    for k, v in d.items():
        if isinstance(v, (date, datetime)):
            d[k] = v.isoformat()
    return d


# ── Public ───────────────────────────────────────────────────────────────────
@public_router.get("/preinscription/params", summary="Paramètres du formulaire de pré-inscription")
def preinscription_params(conn=Depends(get_db)):
    cur = conn.cursor()
    active = _param(cur, "preinscription_active", "0") == "1"
    sites = []
    if active:
        cur.execute("SELECT id, nom FROM sites ORDER BY nom")
        sites = [{"id": r[0], "nom": r[1]} for r in cur.fetchall()]
    cur.close()
    return {"active": active, "sites": sites}


@public_router.post("/preinscription", status_code=201, summary="Soumettre une demande de pré-inscription")
def creer_preinscription(body: PreinscriptionIn, conn=Depends(get_db)):
    cur = conn.cursor()
    if _param(cur, "preinscription_active", "0") != "1":
        cur.close()
        raise HTTPException(403, "La pré-inscription en ligne n'est pas activée.")
    # Anti-spam : si le honeypot est rempli, on renvoie un succès sans rien enregistrer
    if body.website:
        cur.close()
        return {"ok": True}
    if not body.nom.strip():
        cur.close()
        raise HTTPException(400, "Le nom est obligatoire.")
    cur.execute(
        """INSERT INTO preinscriptions
           (nom, prenom, date_naissance, email, telephone, adresse, code_postal, ville, message, site_souhaite_id)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (body.nom.strip(), body.prenom, body.date_naissance, body.email, body.telephone,
         body.adresse, body.code_postal, body.ville, body.message, body.site_souhaite_id),
    )
    conn.commit()
    pid = cur.lastrowid
    cur.close()
    return {"ok": True, "id": pid}


# ── Back-office ──────────────────────────────────────────────────────────────
@admin_router.get("", summary="Liste des demandes de pré-inscription")
def lister(statut: Optional[str] = None, conn=Depends(get_db), _=Depends(require_module_admin("usagers"))):
    cur = conn.cursor()
    if statut:
        cur.execute("SELECT * FROM preinscriptions WHERE statut=%s ORDER BY created_at DESC", (statut,))
    else:
        cur.execute("SELECT * FROM preinscriptions ORDER BY FIELD(statut,'en_attente','validee','rejetee'), created_at DESC")
    rows = [_row(r) for r in cur.fetchall()]
    cur.close()
    return rows


@admin_router.get("/{pid}/doublons", summary="Comptes lecteurs proches d'une demande")
def doublons_demande(pid: int, conn=Depends(get_db), _=Depends(require_module_admin("usagers"))):
    """Contrôle de rapprochement avant de valider une demande d'inscription.

    Une demande faite en ligne est le cas le plus courant de double compte : le
    lecteur ne sait pas toujours qu'il est déjà inscrit. L'agent voit ici les
    comptes proches avant de créer le compte, et reste libre de valider.
    """
    cur = conn.cursor()
    cur.execute("SELECT * FROM preinscriptions WHERE id=%s", (pid,))
    r = cur.fetchone()
    cur.close()
    if not r:
        raise HTTPException(404, "Demande introuvable")
    d = _row(r)
    return usagers_doublons.rapprocher(conn, d["nom"], d["prenom"],
                                       d["date_naissance"], d["email"])


@admin_router.post("/{pid}/valider", summary="Valider une demande → crée l'usager")
def valider(pid: int, conn=Depends(get_db), user=Depends(require_module_admin("usagers"))):
    cur = conn.cursor()
    cur.execute("SELECT * FROM preinscriptions WHERE id=%s", (pid,))
    r = cur.fetchone()
    if not r:
        cur.close(); raise HTTPException(404, "Demande introuvable")
    d = _row(r)
    if d["statut"] != "en_attente":
        cur.close(); raise HTTPException(400, f"Demande déjà traitée (statut: {d['statut']})")
    cur.close()

    # Crée le véritable usager en réutilisant la logique d'inscription (numéro auto, etc.)
    usager_in = UsagerIn(
        nom=d["nom"], prenom=d["prenom"],
        date_naissance=d["date_naissance"], email=d["email"], telephone=d["telephone"],
        adresse=d["adresse"], code_postal=d["code_postal"], ville=d["ville"],
        site_id=d["site_souhaite_id"], date_inscription=date.today(),
    )
    usager = create_usager(usager_in, conn, user)

    cur = conn.cursor()
    cur.execute(
        "UPDATE preinscriptions SET statut='validee', usager_id=%s, traite_par=%s, traite_at=%s WHERE id=%s",
        (usager["id"], user.get("id") if isinstance(user, dict) else None, datetime.now(), pid),
    )
    conn.commit()
    cur.close()
    return {"ok": True, "usager": usager}


@admin_router.post("/{pid}/rejeter", summary="Rejeter une demande")
def rejeter(pid: int, body: RejetIn, conn=Depends(get_db), user=Depends(require_module_admin("usagers"))):
    cur = conn.cursor()
    cur.execute("SELECT statut FROM preinscriptions WHERE id=%s", (pid,))
    r = cur.fetchone()
    if not r:
        cur.close(); raise HTTPException(404, "Demande introuvable")
    if r[0] != "en_attente":
        cur.close(); raise HTTPException(400, f"Demande déjà traitée (statut: {r[0]})")
    cur.execute(
        "UPDATE preinscriptions SET statut='rejetee', motif_rejet=%s, traite_par=%s, traite_at=%s WHERE id=%s",
        (body.motif, user.get("id") if isinstance(user, dict) else None, datetime.now(), pid),
    )
    conn.commit()
    cur.close()
    return {"ok": True}


@admin_router.delete("/{pid}", summary="Supprimer une demande")
def supprimer(pid: int, conn=Depends(get_db), _=Depends(require_module_admin("usagers"))):
    cur = conn.cursor()
    cur.execute("DELETE FROM preinscriptions WHERE id=%s", (pid,))
    conn.commit()
    cur.close()
    return {"ok": True}
