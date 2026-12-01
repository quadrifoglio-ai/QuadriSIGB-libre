"""
Contributions participatives portail public.

Permet aux usagers (patrons authentifiés ou anonymes selon configuration)
de proposer :
    - une **transcription** d'un document manuscrit ou ancien
    - une **correction d'OCR** (texte produit par Tesseract sur un fonds patrimonial)
    - une **identification** (compléter les métadonnées d'une image : qui, où, quand)
    - un **témoignage** sur un document (anecdote, contexte, souvenir)
    - une **annotation de zone** (sur une zone précise d'une image, x/y/w/h)

Toutes les contributions passent en file de modération (`statut = en_attente`)
avant publication. La modération se fait depuis l'admin Bibliothèque numérique.
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Query
from pydantic import BaseModel

from auth import get_current_user, require_module_admin

_require_cat = require_module_admin("catalogage")
from db import get_db

logger = logging.getLogger(__name__)

admin_router = APIRouter(prefix="/api/admin/contributions", tags=["contributions"])
public_router = APIRouter(prefix="/api/public/contributions", tags=["contributions"])

VALID_TYPES = {"transcription", "correction_ocr", "identification", "temoignage", "annotation"}


# ── Helpers config ───────────────────────────────────────────────────────────


def _is_actif(conn) -> bool:
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='contributions_actif'")
    row = cur.fetchone()
    cur.close()
    return bool(row) and str(row[0]).strip() in ("1", "true", "on")


def _types_actifs(conn) -> set[str]:
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='contributions_types_actifs'")
    row = cur.fetchone()
    cur.close()
    if not row or not row[0]:
        return VALID_TYPES.copy()
    return {t.strip() for t in str(row[0]).split(",") if t.strip()}


def _autorise_anonymes(conn) -> bool:
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='contributions_anonymes'")
    row = cur.fetchone()
    cur.close()
    return bool(row) and str(row[0]).strip() in ("1", "true", "on")


# ── Patron auth optionnelle ──────────────────────────────────────────────────


def _try_get_patron(authorization: str | None):
    """Tente de décoder le JWT patron ; renvoie None si absent ou invalide."""
    if not authorization or not authorization.startswith("Bearer "):
        return None
    try:
        from auth import TYPE_LECTEUR, decode_jeton_de_type
        return decode_jeton_de_type(authorization.split(" ", 1)[1], TYPE_LECTEUR)
    except Exception:
        return None


# ── Schemas ──────────────────────────────────────────────────────────────────


class ContributionIn(BaseModel):
    type_contribution: str
    notice_id: int
    notice_image_id: int | None = None
    page: int | None = None
    zone_x: int | None = None
    zone_y: int | None = None
    zone_w: int | None = None
    zone_h: int | None = None
    contenu: str
    auteur_libelle: str | None = None  # pour les anonymes


# ── Public : soumettre une contribution ──────────────────────────────────────


@public_router.post("", status_code=201, summary="Soumettre une contribution")
def submit(payload: ContributionIn,
           authorization: str | None = Header(default=None),
           conn=Depends(get_db)):
    # Auth optionnelle : si un Bearer patron est fourni, on l'utilise ; sinon,
    # on accepte la contribution selon le paramètre contributions_anonymes.

    if not _is_actif(conn):
        raise HTTPException(404, "Module participatif désactivé")

    if payload.type_contribution not in VALID_TYPES:
        raise HTTPException(400, "Type de contribution inconnu")
    if payload.type_contribution not in _types_actifs(conn):
        raise HTTPException(400, "Ce type de contribution n'est pas ouvert")

    patron = _try_get_patron(authorization)
    if not patron and not _autorise_anonymes(conn):
        raise HTTPException(401, "Authentification requise pour contribuer")

    usager_id = int(patron["sub"]) if patron else None
    contenu = (payload.contenu or "").strip()
    if not contenu:
        raise HTTPException(400, "Contenu de contribution vide")
    if len(contenu) > 50_000:
        raise HTTPException(400, "Contribution trop longue (max 50 000 caractères)")

    # Anti-spam basique : pas plus de 5 contributions en attente par usager / 1h
    if usager_id:
        cur = conn.cursor()
        cur.execute(
            """SELECT COUNT(*) FROM contributions
                WHERE usager_id=%s AND statut='en_attente'
                  AND created_at > DATE_SUB(NOW(), INTERVAL 1 HOUR)""",
            (usager_id,),
        )
        n = cur.fetchone()[0]
        cur.close()
        if n >= 5:
            raise HTTPException(429, "Trop de contributions en attente — patientez avant d'en soumettre d'autres")

    cur = conn.cursor()
    cur.execute(
        """INSERT INTO contributions
              (type_contribution, notice_id, notice_image_id, page,
               zone_x, zone_y, zone_w, zone_h,
               usager_id, auteur_libelle, contenu, statut)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'en_attente')""",
        (payload.type_contribution, payload.notice_id, payload.notice_image_id, payload.page,
         payload.zone_x, payload.zone_y, payload.zone_w, payload.zone_h,
         usager_id, payload.auteur_libelle if not patron else None, contenu),
    )
    new_id = cur.lastrowid
    conn.commit()
    cur.close()
    return {"id": new_id, "statut": "en_attente"}


@public_router.get("/notice/{notice_id}", summary="Contributions validées d'une notice")
def list_for_notice(notice_id: int, conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute(
        """SELECT c.id, c.type_contribution, c.notice_image_id, c.page,
                  c.zone_x, c.zone_y, c.zone_w, c.zone_h,
                  c.contenu, c.auteur_libelle, c.created_at,
                  u.prenom AS usager_prenom
             FROM contributions c
             LEFT JOIN usagers u ON u.id = c.usager_id
            WHERE c.notice_id=%s AND c.statut='valide'
            ORDER BY c.created_at DESC""",
        (notice_id,),
    )
    rows = cur.fetchall()
    cur.close()
    # Anonymisation : on n'expose jamais le nom complet d'un usager — seulement
    # le prénom + éventuel libellé public auto-déclaré.
    for r in rows:
        if r.get("usager_prenom"):
            r["auteur"] = r["usager_prenom"]
        elif r.get("auteur_libelle"):
            r["auteur"] = r["auteur_libelle"]
        else:
            r["auteur"] = "Anonyme"
        r.pop("usager_prenom", None)
        r.pop("auteur_libelle", None)
    return rows


# ── Admin : modération ───────────────────────────────────────────────────────


@admin_router.get("", summary="File de modération")
def list_admin(
    statut: str = Query("en_attente", description="en_attente | valide | rejete"),
    type_contribution: str | None = None,
    notice_id: int | None = None,
    limit: int = 100,
    offset: int = 0,
    conn=Depends(get_db),
    _user=Depends(_require_cat),
):
    where = ["c.statut=%s"]
    params: list = [statut]
    if type_contribution:
        where.append("c.type_contribution=%s")
        params.append(type_contribution)
    if notice_id:
        where.append("c.notice_id=%s")
        params.append(notice_id)
    params.extend([limit, offset])
    cur = conn.cursor(dictionary=True)
    cur.execute(
        f"""SELECT c.id, c.type_contribution, c.notice_id, c.notice_image_id, c.page,
                   c.zone_x, c.zone_y, c.zone_w, c.zone_h,
                   c.usager_id, c.auteur_libelle, c.contenu, c.statut,
                   c.motif_rejet, c.modere_at, c.created_at,
                   u.nom AS usager_nom, u.prenom AS usager_prenom, u.numero AS usager_numero,
                   MAX(CASE WHEN z.code='200' AND sz.code='a' THEN sz.valeur END) AS notice_titre
              FROM contributions c
              LEFT JOIN usagers u ON u.id = c.usager_id
              LEFT JOIN zones z ON z.notice_id = c.notice_id
              LEFT JOIN sous_zones sz ON sz.zone_id = z.id
             WHERE {' AND '.join(where)}
             GROUP BY c.id
             ORDER BY c.created_at DESC
             LIMIT %s OFFSET %s""",
        params,
    )
    rows = cur.fetchall()
    cur.close()
    return rows


@admin_router.post("/{cid}/valider")
def valider(cid: int, conn=Depends(get_db), user=Depends(_require_cat)):
    cur = conn.cursor()
    cur.execute(
        """UPDATE contributions
              SET statut='valide', motif_rejet=NULL,
                  modere_par=%s, modere_at=NOW()
            WHERE id=%s""",
        (int(user.get("sub")), cid),
    )
    conn.commit()
    cur.close()
    return {"ok": True}


@admin_router.post("/{cid}/rejeter")
def rejeter(cid: int, payload: dict = Body(default={}),
            conn=Depends(get_db), user=Depends(_require_cat)):
    motif = (payload.get("motif") or "")[:500]
    cur = conn.cursor()
    cur.execute(
        """UPDATE contributions
              SET statut='rejete', motif_rejet=%s,
                  modere_par=%s, modere_at=NOW()
            WHERE id=%s""",
        (motif, int(user.get("sub")), cid),
    )
    conn.commit()
    cur.close()
    return {"ok": True}


@admin_router.delete("/{cid}")
def delete(cid: int, conn=Depends(get_db), _user=Depends(_require_cat)):
    cur = conn.cursor()
    cur.execute("DELETE FROM contributions WHERE id=%s", (cid,))
    conn.commit()
    cur.close()
    return {"ok": True}
