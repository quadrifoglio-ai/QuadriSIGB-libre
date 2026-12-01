"""
Expositions virtuelles / dossiers numériques multimédias.

Un agent documentaire compose une **exposition** = un parcours éditorial
publié sur le portail public, structuré en **étapes** (texte, galerie de
notices, document, vidéo externe). Chaque étape peut référencer des notices
du catalogue pour bénéficier de leurs images, métadonnées et liens.

Cibles d'usage :
    - valorisation d'un fonds patrimonial (parcours thématique sur un
      auteur, une époque, un événement)
    - dossier documentaire en marge d'une animation culturelle
    - exposition virtuelle complémentaire à une exposition physique
"""
from __future__ import annotations

import logging
import re
import unicodedata

from fastapi import APIRouter, Body, Depends, HTTPException

from auth import get_current_user, require_module_admin

_require_cat = require_module_admin("catalogage")
from db import get_db

logger = logging.getLogger(__name__)

admin_router = APIRouter(prefix="/api/admin/expositions", tags=["expositions"])
public_router = APIRouter(prefix="/api/public/expositions", tags=["expositions"])


# ── Helpers ──────────────────────────────────────────────────────────────────


def _slugify(s: str) -> str:
    if not s:
        return "exposition"
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
    s = re.sub(r"[^a-zA-Z0-9]+", "-", s).strip("-").lower()
    return s[:140] or "exposition"


def _ensure_unique_slug(conn, base: str, ignore_id: int | None = None) -> str:
    cur = conn.cursor()
    candidate = base
    i = 2
    while True:
        if ignore_id:
            cur.execute("SELECT 1 FROM expositions WHERE slug=%s AND id<>%s", (candidate, ignore_id))
        else:
            cur.execute("SELECT 1 FROM expositions WHERE slug=%s", (candidate,))
        if not cur.fetchone():
            cur.close()
            return candidate
        candidate = f"{base}-{i}"
        i += 1


def _fetch_etape_notices(conn, etape_ids: list[int]) -> dict[int, list[dict]]:
    if not etape_ids:
        return {}
    placeholders = ",".join(["%s"] * len(etape_ids))
    cur = conn.cursor(dictionary=True)
    cur.execute(
        f"""
        SELECT een.etape_id, een.notice_id, een.position, een.commentaire,
               MAX(CASE WHEN z.code='200' AND sz.code='a' THEN sz.valeur END) AS titre,
               MAX(CASE WHEN z.code='700' AND sz.code='a' THEN sz.valeur END) AS auteur,
               n.type_doc
          FROM exposition_etape_notices een
          JOIN notices n ON n.id = een.notice_id
          LEFT JOIN zones z ON z.notice_id = n.id
          LEFT JOIN sous_zones sz ON sz.zone_id = z.id
         WHERE een.etape_id IN ({placeholders}) AND n.statut <> 'supprime'
         GROUP BY een.id
         ORDER BY een.etape_id, een.position, een.id
        """,
        etape_ids,
    )
    rows = cur.fetchall()
    cur.close()
    out: dict[int, list[dict]] = {}
    for r in rows:
        out.setdefault(r["etape_id"], []).append(r)
    return out


def _fetch_full(conn, expo_id: int) -> dict | None:
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM expositions WHERE id=%s", (expo_id,))
    expo = cur.fetchone()
    if not expo:
        cur.close()
        return None
    cur.execute(
        "SELECT * FROM exposition_etapes WHERE exposition_id=%s ORDER BY position, id",
        (expo_id,),
    )
    etapes = cur.fetchall()
    cur.close()
    notices_by_etape = _fetch_etape_notices(conn, [e["id"] for e in etapes])
    for e in etapes:
        e["notices"] = notices_by_etape.get(e["id"], [])
    expo["etapes"] = etapes
    return expo


# ── Admin : CRUD ─────────────────────────────────────────────────────────────


@admin_router.get("")
def list_admin(conn=Depends(get_db), _user=Depends(_require_cat)):
    cur = conn.cursor(dictionary=True)
    cur.execute(
        """SELECT id, titre, slug, sous_titre, statut, ordre, publie_at,
                  created_at, updated_at, couverture_image_id
             FROM expositions ORDER BY ordre, id DESC"""
    )
    rows = cur.fetchall()
    cur.close()
    return rows


@admin_router.post("", status_code=201)
def create(payload: dict = Body(...), conn=Depends(get_db), _user=Depends(_require_cat)):
    titre = (payload.get("titre") or "").strip()
    if not titre:
        raise HTTPException(400, "Titre obligatoire")
    slug = _ensure_unique_slug(conn, payload.get("slug") or _slugify(titre))
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO expositions
              (titre, slug, sous_titre, description, couverture_image_id, statut, site_id, ordre)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
        (titre, slug, payload.get("sous_titre"), payload.get("description"),
         payload.get("couverture_image_id"), payload.get("statut", "brouillon"),
         payload.get("site_id"), payload.get("ordre", 0)),
    )
    expo_id = cur.lastrowid
    conn.commit()
    cur.close()
    return {"id": expo_id, "slug": slug}


@admin_router.get("/{expo_id}")
def get_admin(expo_id: int, conn=Depends(get_db), _user=Depends(_require_cat)):
    expo = _fetch_full(conn, expo_id)
    if not expo:
        raise HTTPException(404, "Exposition introuvable")
    return expo


@admin_router.put("/{expo_id}")
def update(expo_id: int, payload: dict = Body(...), conn=Depends(get_db), _user=Depends(_require_cat)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT statut FROM expositions WHERE id=%s", (expo_id,))
    row = cur.fetchone()
    cur.close()
    if not row:
        raise HTTPException(404, "Exposition introuvable")

    fields: dict = {}
    for key in ("titre", "sous_titre", "description", "couverture_image_id",
                "site_id", "ordre", "statut"):
        if key in payload:
            fields[key] = payload[key]

    if "slug" in payload and payload["slug"]:
        fields["slug"] = _ensure_unique_slug(conn, _slugify(payload["slug"]), ignore_id=expo_id)

    # Bascule en publié → enregistrer publie_at si absent
    if fields.get("statut") == "publie" and row["statut"] != "publie":
        fields["publie_at"] = None  # NOW() ci-dessous via SQL

    if not fields:
        return {"ok": True}

    cur = conn.cursor()
    set_parts = []
    values: list = []
    for k, v in fields.items():
        if k == "publie_at" and v is None and fields.get("statut") == "publie":
            set_parts.append("publie_at = COALESCE(publie_at, NOW())")
        else:
            set_parts.append(f"{k} = %s")
            values.append(v)
    values.append(expo_id)
    cur.execute(f"UPDATE expositions SET {', '.join(set_parts)} WHERE id=%s", values)
    conn.commit()
    cur.close()
    return {"ok": True}


@admin_router.delete("/{expo_id}")
def delete(expo_id: int, conn=Depends(get_db), _user=Depends(_require_cat)):
    cur = conn.cursor()
    cur.execute("DELETE FROM expositions WHERE id=%s", (expo_id,))
    conn.commit()
    cur.close()
    return {"ok": True}


# ── Admin : étapes ───────────────────────────────────────────────────────────


@admin_router.post("/{expo_id}/etapes", status_code=201)
def add_etape(expo_id: int, payload: dict = Body(...), conn=Depends(get_db), _user=Depends(_require_cat)):
    cur = conn.cursor()
    cur.execute(
        "SELECT COALESCE(MAX(position), -1) + 1 FROM exposition_etapes WHERE exposition_id=%s",
        (expo_id,),
    )
    pos = cur.fetchone()[0]
    cur.execute(
        """INSERT INTO exposition_etapes
              (exposition_id, position, titre, contenu, etape_type, lien_externe)
           VALUES (%s,%s,%s,%s,%s,%s)""",
        (expo_id, pos, payload.get("titre"), payload.get("contenu"),
         payload.get("etape_type", "texte"), payload.get("lien_externe")),
    )
    etape_id = cur.lastrowid
    conn.commit()
    cur.close()
    return {"id": etape_id, "position": pos}


@admin_router.put("/{expo_id}/etapes/{etape_id}")
def update_etape(expo_id: int, etape_id: int, payload: dict = Body(...),
                 conn=Depends(get_db), _user=Depends(_require_cat)):
    fields = {k: payload[k] for k in ("titre", "contenu", "etape_type", "lien_externe", "position")
              if k in payload}
    if not fields:
        return {"ok": True}
    cur = conn.cursor()
    set_parts = ", ".join(f"{k}=%s" for k in fields)
    cur.execute(
        f"UPDATE exposition_etapes SET {set_parts} WHERE id=%s AND exposition_id=%s",
        [*fields.values(), etape_id, expo_id],
    )
    conn.commit()
    cur.close()
    return {"ok": True}


@admin_router.delete("/{expo_id}/etapes/{etape_id}")
def delete_etape(expo_id: int, etape_id: int, conn=Depends(get_db), _user=Depends(_require_cat)):
    cur = conn.cursor()
    cur.execute(
        "DELETE FROM exposition_etapes WHERE id=%s AND exposition_id=%s",
        (etape_id, expo_id),
    )
    conn.commit()
    cur.close()
    return {"ok": True}


@admin_router.post("/{expo_id}/etapes/{etape_id}/notices")
def add_notice_to_etape(expo_id: int, etape_id: int, payload: dict = Body(...),
                        conn=Depends(get_db), _user=Depends(_require_cat)):
    notice_id = payload.get("notice_id")
    if not isinstance(notice_id, int):
        raise HTTPException(400, "notice_id obligatoire (entier)")
    cur = conn.cursor()
    cur.execute(
        "SELECT COALESCE(MAX(position), -1) + 1 FROM exposition_etape_notices WHERE etape_id=%s",
        (etape_id,),
    )
    pos = cur.fetchone()[0]
    cur.execute(
        """INSERT IGNORE INTO exposition_etape_notices
              (etape_id, notice_id, position, commentaire)
           VALUES (%s,%s,%s,%s)""",
        (etape_id, notice_id, pos, payload.get("commentaire")),
    )
    conn.commit()
    cur.close()
    return {"ok": True}


@admin_router.delete("/{expo_id}/etapes/{etape_id}/notices/{notice_id}")
def remove_notice_from_etape(expo_id: int, etape_id: int, notice_id: int,
                              conn=Depends(get_db), _user=Depends(_require_cat)):
    cur = conn.cursor()
    cur.execute(
        "DELETE FROM exposition_etape_notices WHERE etape_id=%s AND notice_id=%s",
        (etape_id, notice_id),
    )
    conn.commit()
    cur.close()
    return {"ok": True}


# ── Public ──────────────────────────────────────────────────────────────────


@public_router.get("")
def list_public(conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute(
        """SELECT id, titre, slug, sous_titre, couverture_image_id, publie_at, ordre
             FROM expositions
            WHERE statut='publie'
            ORDER BY ordre, publie_at DESC"""
    )
    rows = cur.fetchall()
    cur.close()
    for r in rows:
        if r["couverture_image_id"]:
            r["couverture_url"] = f"/api/iiif/{r['couverture_image_id']}/full/800,/0/default.jpg"
            r["couverture_thumbnail"] = f"/api/iiif/{r['couverture_image_id']}/full/400,/0/default.jpg"
    return rows


@public_router.get("/{slug}")
def get_public(slug: str, conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute(
        """SELECT id FROM expositions WHERE slug=%s AND statut='publie'""",
        (slug,),
    )
    row = cur.fetchone()
    cur.close()
    if not row:
        raise HTTPException(404, "Exposition introuvable")
    expo = _fetch_full(conn, row["id"])
    if expo and expo.get("couverture_image_id"):
        expo["couverture_url"] = f"/api/iiif/{expo['couverture_image_id']}/full/1200,/0/default.jpg"
    # URLs des images de notices pour la galerie
    for etape in expo.get("etapes", []):
        for n in etape.get("notices", []):
            cur = conn.cursor(dictionary=True)
            cur.execute(
                "SELECT id FROM notice_images WHERE notice_id=%s ORDER BY ordre, id LIMIT 1",
                (n["notice_id"],),
            )
            img = cur.fetchone()
            cur.close()
            if img:
                n["thumbnail"] = f"/api/iiif/{img['id']}/full/400,/0/default.jpg"
                n["image_url"] = f"/api/iiif/{img['id']}/full/max/0/default.jpg"
    return expo
