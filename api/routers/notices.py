from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional, List
from db import get_db
from auth import get_current_user, get_current_user_optional
import search_sync
from isbd import format_isbd
from services import historique_catalogage as hist

router = APIRouter(prefix="/api/notices", tags=["notices"])


class SousZoneIn(BaseModel):
    code: str
    valeur: str
    position: int = 0

class ZoneIn(BaseModel):
    code: str
    ind1: str = " "
    ind2: str = " "
    position: int = 0
    sous_zones: List[SousZoneIn] = []

class NoticeIn(BaseModel):
    type_doc: str = "monographie"
    statut: str = "en_cours"
    zones: List[ZoneIn] = []


def fetch_notice(conn, notice_id: int):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM notices WHERE id = %s", (notice_id,))
    notice = cur.fetchone()
    if not notice:
        raise HTTPException(404, "Notice introuvable")
    # Une seule requête JOIN au lieu de N+1
    cur.execute("""
        SELECT z.id AS zone_id, z.code, z.ind1, z.ind2, z.position,
               sz.id AS sz_id, sz.code AS sz_code, sz.valeur, sz.position AS sz_position
        FROM zones z
        LEFT JOIN sous_zones sz ON sz.zone_id = z.id
        WHERE z.notice_id = %s
        ORDER BY z.position, z.id, sz.position, sz.id
    """, (notice_id,))
    rows = cur.fetchall()

    zones_map = {}
    for r in rows:
        zid = r["zone_id"]
        if zid not in zones_map:
            zones_map[zid] = {
                "id": zid, "code": r["code"], "ind1": r["ind1"],
                "ind2": r["ind2"], "position": r["position"], "sous_zones": [],
            }
        if r["sz_id"]:
            zones_map[zid]["sous_zones"].append({
                "id": r["sz_id"], "code": r["sz_code"],
                "valeur": r["valeur"], "position": r["sz_position"],
            })

    notice["zones"] = list(zones_map.values())
    cur.close()
    return notice


@router.get("")
def list_notices(conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT n.id, n.type_doc, n.statut, n.created_at, n.updated_at,
               MAX(CASE WHEN z.code='200' AND sz.code='a' THEN sz.valeur END) AS titre,
               MAX(CASE WHEN z.code='700' AND sz.code='a' THEN sz.valeur END) AS auteur_nom,
               MAX(CASE WHEN z.code='700' AND sz.code='b' THEN sz.valeur END) AS auteur_prenom,
               MAX(CASE WHEN z.code='010' AND sz.code='a' THEN sz.valeur END) AS isbn
        FROM notices n
        LEFT JOIN zones z ON z.notice_id = n.id
        LEFT JOIN sous_zones sz ON sz.zone_id = z.id
        WHERE n.statut != 'supprime'
        GROUP BY n.id
        ORDER BY n.updated_at DESC
    """)
    rows = cur.fetchall()
    cur.close()
    return rows


@router.get("/{notice_id:int}", summary="Fiche notice", description="Retourne une notice complète avec ses zones UNIMARC, exemplaires et relations.")
def get_notice(notice_id: int, conn=Depends(get_db)):
    return fetch_notice(conn, notice_id)


@router.post("", status_code=201, summary="Créer une notice", description="Crée une notice bibliographique avec ses zones UNIMARC.")
def create_notice(data: NoticeIn, conn=Depends(get_db),
                  user=Depends(get_current_user_optional)):
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO notices (type_doc, statut) VALUES (%s, %s)",
        (data.type_doc, data.statut)
    )
    notice_id = cur.lastrowid
    # 001 automatique : toute notice reçoit un numéro de notice QuadriSIGB (incrémental)
    # si elle n'en porte pas déjà un (les notices reprises gardent leur 001 d'origine).
    zones = list(data.zones)
    if not any(z.code == "001" for z in zones):
        zones.insert(0, ZoneIn(code="001", sous_zones=[SousZoneIn(code="a", valeur=str(notice_id))]))
    _save_zones(cur, notice_id, zones)
    # La création ouvre l'historique de la notice, dans la même transaction que
    # la notice elle-même.
    hist.journal_notice(cur, notice_id, "creation", user=user,
                        champ="type_doc", apres=data.type_doc)
    conn.commit()
    cur.close()
    notice = fetch_notice(conn, notice_id)
    _sync(conn, notice)
    try:
        from services.suggestion_service import process_series_suggestions
        process_series_suggestions(notice_id, conn)
    except Exception:
        pass
    return notice


@router.get("/by-source/{source_id}", summary="Résoudre un identifiant source",
            description="Retrouve une notice par son identifiant d'origine (n° de notice du système sortant, n° d'exemplaire, ou zone 001). Sert au rapprochement après reprise.")
def notice_by_source(source_id: str, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    src = source_id.strip()
    # 1) table de correspondance de reprise : notice
    cur.execute("SELECT target_id FROM migration_map WHERE entite='notice' AND source_id=%s LIMIT 1", (src,))
    row = cur.fetchone()
    if row:
        cur.close()
        return {"notice_id": row["target_id"], "via": "notice", "source_id": src}
    # 2) correspondance exemplaire -> sa notice
    cur.execute("SELECT target_id FROM migration_map WHERE entite='exemplaire' AND source_id=%s LIMIT 1", (src,))
    row = cur.fetchone()
    if row:
        cur.execute("SELECT notice_id FROM exemplaires WHERE id=%s", (row["target_id"],))
        n = cur.fetchone()
        cur.close()
        if n:
            return {"notice_id": n["notice_id"], "exemplaire_id": row["target_id"], "via": "exemplaire", "source_id": src}
    # 3) repli : correspondance exacte sur la zone 001
    cur.execute("""SELECT z.notice_id FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id
                   WHERE z.code='001' AND sz.valeur=%s LIMIT 1""", (src,))
    n = cur.fetchone()
    cur.close()
    if n:
        return {"notice_id": n["notice_id"], "via": "001", "source_id": src}
    raise HTTPException(404, "Identifiant source introuvable")


@router.put("/{notice_id}", summary="Modifier une notice", description="Met à jour les zones UNIMARC d'une notice.")
def update_notice(notice_id: int, data: NoticeIn, conn=Depends(get_db),
                  user=Depends(get_current_user_optional)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id FROM notices WHERE id = %s", (notice_id,))
    if not cur.fetchone():
        raise HTTPException(404, "Notice introuvable")
    # État avant enregistrement : la mise à jour réécrit toutes les zones, il
    # faut donc les avoir lues pour savoir ce qui a réellement changé.
    avant = fetch_notice(conn, notice_id)
    cur = conn.cursor()
    cur.execute(
        "UPDATE notices SET type_doc=%s, statut=%s WHERE id=%s",
        (data.type_doc, data.statut, notice_id)
    )
    cur.execute("DELETE FROM zones WHERE notice_id = %s", (notice_id,))
    _save_zones(cur, notice_id, data.zones)
    hist.journal_modification_notice(
        cur, notice_id, avant.get("zones", []), data.zones, user=user,
        attributs=[("type_doc", avant.get("type_doc"), data.type_doc),
                   ("statut", avant.get("statut"), data.statut)])
    # Une notice remise en service après suppression redevient moissonnable :
    # la restauration est tracée pour que l'entrepôt cesse de l'annoncer comme
    # supprimée et que l'on sache qui l'a rétablie.
    if avant.get("statut") == "supprime" and data.statut != "supprime":
        hist.journal_notice(cur, notice_id, "restauration", user=user,
                            champ="statut", avant="supprime", apres=data.statut)
    conn.commit()
    cur.close()
    notice = fetch_notice(conn, notice_id)
    _sync(conn, notice)
    try:
        from services.suggestion_service import process_series_suggestions
        process_series_suggestions(notice_id, conn)
    except Exception:
        pass
    return notice


@router.delete("/{notice_id}", summary="Supprimer une notice", description="Supprime une notice et tous ses exemplaires. Irréversible.")
def delete_notice(notice_id: int, conn=Depends(get_db),
                  user=Depends(get_current_user_optional)):
    cur = conn.cursor()
    # La trace est écrite AVANT la suppression : elle recopie le type de document
    # et les bibliothèques d'exemplarisation, que l'entrepôt OAI-PMH utilisera
    # pour annoncer la suppression dans les bons sets.
    hist.tombstone_notices(cur, [notice_id], user=user)
    cur.execute("UPDATE notices SET statut='supprime' WHERE id=%s", (notice_id,))
    conn.commit()
    cur.close()
    try:
        search_sync.delete_notice(notice_id)
    except Exception:
        pass
    return {"ok": True}


@router.post("/{notice_id}/dupliquer", status_code=201, summary="Dupliquer une notice",
             description="Crée une nouvelle notice (brouillon) à partir d'une notice existante : "
                         "toutes les zones UNIMARC sont copiées (héritage). Les exemplaires ne sont pas dupliqués.")
def dupliquer_notice(notice_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("SELECT type_doc FROM notices WHERE id=%s AND statut!='supprime'", (notice_id,))
    r = cur.fetchone()
    if not r:
        cur.close(); raise HTTPException(404, "Notice introuvable")
    cur.execute("INSERT INTO notices (type_doc, statut) VALUES (%s, 'en_cours')", (r[0],))
    new_id = cur.lastrowid
    cur.execute("SELECT id, code, ind1, ind2, position FROM zones WHERE notice_id=%s ORDER BY position", (notice_id,))
    zones = cur.fetchall()
    for old_zid, code, ind1, ind2, pos in zones:
        cur.execute("INSERT INTO zones (notice_id,code,ind1,ind2,position) VALUES (%s,%s,%s,%s,%s)",
                    (new_id, code, ind1 or " ", ind2 or " ", pos))
        new_zid = cur.lastrowid
        cur.execute("SELECT code, valeur, position FROM sous_zones WHERE zone_id=%s ORDER BY position", (old_zid,))
        for szc, val, szp in cur.fetchall():
            cur.execute("INSERT INTO sous_zones (zone_id,code,valeur,position) VALUES (%s,%s,%s,%s)",
                        (new_zid, szc, val, szp))
    conn.commit()
    cur.close()
    notice = fetch_notice(conn, new_id)
    _sync(conn, notice)
    return notice


def _save_zones(cur, notice_id: int, zones: List[ZoneIn]):
    for z in zones:
        cur.execute(
            "INSERT INTO zones (notice_id, code, ind1, ind2, position) VALUES (%s,%s,%s,%s,%s)",
            (notice_id, z.code, z.ind1 or " ", z.ind2 or " ", z.position)
        )
        zone_id = cur.lastrowid
        for sz in z.sous_zones:
            cur.execute(
                "INSERT INTO sous_zones (zone_id, code, valeur, position) VALUES (%s,%s,%s,%s)",
                (zone_id, sz.code, sz.valeur, sz.position)
            )


def _sync(conn, notice: dict):
    """Sync une notice vers Meilisearch (silencieux si indisponible)."""
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT * FROM search_facets WHERE actif=1 ORDER BY position")
        facets_cfg = cur.fetchall()
        cur.close()
        search_sync.index_notice(notice, facets_cfg)
    except Exception:
        pass


@router.get("/{notice_id}/unimarc")
def get_unimarc_raw(notice_id: int, conn=Depends(get_db)):
    """Retourne la notice au format texte UNIMARC lisible (norme AFNOR Z44-050)."""
    notice = fetch_notice(conn, notice_id)
    if not notice:
        raise HTTPException(404, "Notice introuvable")

    lines = []
    lines.append(f"LDR     [notice #{notice_id} — {notice.get('type_doc','?')}" + f" — {notice.get('statut','?')}]")

    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT z.id, z.code, z.ind1, z.ind2, z.position,
               sz.code AS sz_code, sz.valeur, sz.position AS sz_pos
        FROM zones z
        LEFT JOIN sous_zones sz ON sz.zone_id = z.id
        WHERE z.notice_id = %s
        ORDER BY z.position, z.code, sz.position
    """, (notice_id,))
    rows = cur.fetchall()
    cur.close()

    # Regrouper par zone
    zones: dict = {}
    order: list = []
    for row in rows:
        zid = row["id"]
        if zid not in zones:
            zones[zid] = {
                "code": row["code"], "ind1": row["ind1"] or " ",
                "ind2": row["ind2"] or " ", "sous_zones": []
            }
            order.append(zid)
        if row["sz_code"]:
            zones[zid]["sous_zones"].append((row["sz_code"], row["valeur"] or ""))

    for zid in order:
        z = zones[zid]
        i1 = z["ind1"] if z["ind1"] != " " else "#"
        i2 = z["ind2"] if z["ind2"] != " " else "#"
        subs = "  ".join(f"$${s[0]} {s[1]}" for s in z["sous_zones"])
        zcode = z["code"]
        lines.append(f"{zcode} {i1}{i2}  {subs}")

    return {"notice_id": notice_id, "unimarc": "\n".join(lines)}


# ── ISBD display ─────────────────────────────────────────────────────────────

@router.get("/{notice_id}/isbd")
def get_isbd(notice_id: int, conn=Depends(get_db)):
    """Return ISBD formatted display for a single notice."""
    notice = fetch_notice(conn, notice_id)
    isbd_str, zones_used = format_isbd(notice.get("zones", []))
    return {"isbd": isbd_str, "zones_used": zones_used}


class IsbdBatchIn(BaseModel):
    notice_ids: List[int]


@router.post("/isbd", summary="ISBD en masse")
def batch_isbd(body: IsbdBatchIn, conn=Depends(get_db)):
    """Return ISBD formatted display for multiple notices."""
    results = {}
    for nid in body.notice_ids:
        try:
            notice = fetch_notice(conn, nid)
            isbd_str, _ = format_isbd(notice.get("zones", []))
            results[str(nid)] = isbd_str
        except Exception:
            results[str(nid)] = ""
    return {"results": results}


# ── Envoi par courriel ───────────────────────────────────────

class EnvoiMailIn(BaseModel):
    email: str
    notice_ids: Optional[List[int]] = None   # None/[] = la seule notice de l'URL
    message: str = ""


def _valide_email(email: str) -> bool:
    import re
    return bool(re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", (email or "").strip()))


@router.post("/{notice_id:int}/envoyer-mail", summary="Envoyer une notice par courriel",
    description="Envoie la notice (titre, auteur, ISBD, lien) à une adresse de courriel.")
def envoyer_notice_mail(notice_id: int, body: EnvoiMailIn,
                        conn=Depends(get_db), _=Depends(get_current_user)):
    from services.notice_mail import envoyer_notices
    if not _valide_email(body.email):
        raise HTTPException(400, "Adresse de courriel invalide.")
    notice = fetch_notice(conn, notice_id)
    res = envoyer_notices(conn, [notice], body.email.strip(), body.message)
    if not res.get("ok"):
        raise HTTPException(502, res.get("erreur", "Échec de l'envoi."))
    return res


@router.post("/envoyer-mail", summary="Envoyer une liste de notices par courriel",
    description="Envoie une sélection de notices à une adresse de courriel (panier, résultats…).")
def envoyer_liste_mail(body: EnvoiMailIn, conn=Depends(get_db), _=Depends(get_current_user)):
    from services.notice_mail import envoyer_notices
    if not _valide_email(body.email):
        raise HTTPException(400, "Adresse de courriel invalide.")
    ids = body.notice_ids or []
    if not ids:
        raise HTTPException(400, "Aucune notice sélectionnée.")
    notices = []
    for nid in ids[:100]:
        try:
            notices.append(fetch_notice(conn, nid))
        except Exception:
            pass
    if not notices:
        raise HTTPException(404, "Aucune notice valide dans la sélection.")
    res = envoyer_notices(conn, notices, body.email.strip(), body.message)
    if not res.get("ok"):
        raise HTTPException(502, res.get("erreur", "Échec de l'envoi."))
    return res


# ── Batch edit ────────────────────────────────────────────────────────────────

class BatchIn(BaseModel):
    notice_ids: List[int]
    action: str   # set_statut | set_type_doc | set_zone | supprimer
    params: dict = {}


@router.post("/batch", summary="Modification en masse de notices")
def batch_update(body: BatchIn, conn=Depends(get_db), user=Depends(get_current_user)):
    ids = body.notice_ids
    if not ids:
        return {"affected": 0}
    ph = ",".join(["%s"] * len(ids))
    cur = conn.cursor()
    affected = 0
    a, pr = body.action, body.params

    if a == "set_statut":
        cur.execute(f"UPDATE notices SET statut=%s WHERE id IN ({ph})", [pr["valeur"]] + ids)
        affected = cur.rowcount
        hist.journal_notices_lot(cur, ids, "modification", user=user,
                                 champ="statut", apres=pr["valeur"],
                                 motif="Modification en masse")
    elif a == "set_type_doc":
        cur.execute(f"UPDATE notices SET type_doc=%s WHERE id IN ({ph})", [pr["valeur"]] + ids)
        affected = cur.rowcount
        hist.journal_notices_lot(cur, ids, "modification", user=user,
                                 champ="type_doc", apres=pr["valeur"],
                                 motif="Modification en masse")
    elif a == "set_zone":
        zone_code = pr.get("zone", "")
        sz_code   = pr.get("sous_zone", "a")
        valeur    = pr.get("valeur", "")
        for nid in ids:
            cur.execute("SELECT id FROM zones WHERE notice_id=%s AND code=%s LIMIT 1", (nid, zone_code))
            z = cur.fetchone()
            if z:
                cur.execute("UPDATE sous_zones SET valeur=%s WHERE zone_id=%s AND code=%s", (valeur, z[0], sz_code))
                if cur.rowcount == 0:
                    cur.execute("INSERT INTO sous_zones (zone_id,code,valeur,position) VALUES (%s,%s,%s,99)", (z[0], sz_code, valeur))
            else:
                cur.execute("INSERT INTO zones (notice_id,code,ind1,ind2,position) VALUES (%s,%s,' ',' ',99)", (nid, zone_code))
                zid = cur.lastrowid
                cur.execute("INSERT INTO sous_zones (zone_id,code,valeur,position) VALUES (%s,%s,%s,0)", (zid, sz_code, valeur))
            affected += 1
        # Une ligne par notice, écrite en un seul INSERT : le détail de la zone
        # touchée suffit, on ne recalcule pas un différentiel complet sur un lot.
        hist.journal_notices_lot(cur, ids, "modification", user=user,
                                 champ=f"{zone_code}${sz_code}", apres=valeur,
                                 motif="Modification en masse")
    elif a == "supprimer":
        hist.tombstone_notices(cur, ids, user=user, origine="lot",
                               motif="Suppression en masse")
        cur.execute(f"UPDATE notices SET statut='supprime' WHERE id IN ({ph})", ids)
        affected = cur.rowcount

    conn.commit()
    cur.close()
    return {"affected": affected}


# ── Export en masse ───────────────────────────────────────────────────────────

from fastapi.responses import Response as FastAPIResponse
from importers.exporters import notices_to_unimarc_iso, notices_to_marc21_iso, notices_to_marcxml, charger_exemplaires_995


class ExportIn(BaseModel):
    notice_ids: List[int]
    format: str = "unimarc"   # unimarc | marc21 | marcxml


@router.post("/export", summary="Export MARC en masse")
def export_notices(body: ExportIn, conn=Depends(get_db), _=Depends(get_current_user)):
    notices_data = []
    for nid in body.notice_ids:
        try:
            notices_data.append(fetch_notice(conn, nid))
        except Exception:
            pass
    if not notices_data:
        raise HTTPException(400, "Aucune notice valide")

    # Sérialiser le fonds : exemplaires (table relationnelle) → 995 / 852 à l'export
    charger_exemplaires_995(conn, notices_data)

    if body.format == "unimarc":
        data = notices_to_unimarc_iso(notices_data)
        media, fname = "application/octet-stream", "export_unimarc.mrc"
    elif body.format == "marc21":
        data = notices_to_marc21_iso(notices_data)
        media, fname = "application/octet-stream", "export_marc21.mrc"
    elif body.format == "marcxml":
        data = notices_to_marcxml(notices_data)
        media, fname = "application/xml", "export.xml"
    else:
        raise HTTPException(400, "Format inconnu")

    return FastAPIResponse(content=data, media_type=media,
                           headers={"Content-Disposition": f"attachment; filename={fname}"})


# ── Fusion de doublons ────────────────────────────────────────────────────────

@router.post("/{notice_id}/merge/{other_id}", summary="Fusionner deux notices")
def merge_notices(notice_id: int, other_id: int, conn=Depends(get_db), user=Depends(get_current_user)):
    if notice_id == other_id:
        raise HTTPException(400, "Impossible de fusionner une notice avec elle-meme")
    cur = conn.cursor()

    # Vérifier existence
    cur.execute("SELECT id FROM notices WHERE id=%s AND statut!='supprime'", (notice_id,))
    if not cur.fetchone(): raise HTTPException(404, "Notice cible introuvable")
    cur.execute("SELECT id FROM notices WHERE id=%s AND statut!='supprime'", (other_id,))
    if not cur.fetchone(): raise HTTPException(404, "Notice source introuvable")

    # Transférer les exemplaires
    cur.execute("UPDATE exemplaires SET notice_id=%s WHERE notice_id=%s", (notice_id, other_id))

    # Copier les zones absentes (par code) de other_id vers notice_id
    cur.execute("SELECT DISTINCT code FROM zones WHERE notice_id=%s", (notice_id,))
    existing_codes = {r[0] for r in cur.fetchall()}
    cur.execute("SELECT id, code, ind1, ind2, position FROM zones WHERE notice_id=%s", (other_id,))
    zones_to_copy = [(r[0], r[1], r[2], r[3], r[4]) for r in cur.fetchall() if r[1] not in existing_codes]
    for old_zid, code, ind1, ind2, pos in zones_to_copy:
        cur.execute("INSERT INTO zones (notice_id,code,ind1,ind2,position) VALUES (%s,%s,%s,%s,%s)",
                    (notice_id, code, ind1 or " ", ind2 or " ", pos))
        new_zid = cur.lastrowid
        cur.execute("SELECT code, valeur, position FROM sous_zones WHERE zone_id=%s", (old_zid,))
        for sz in cur.fetchall():
            cur.execute("INSERT INTO sous_zones (zone_id,code,valeur,position) VALUES (%s,%s,%s,%s)",
                        (new_zid, sz[0], sz[1], sz[2]))

    # Réattribuer les liens d'autorité
    cur.execute("UPDATE zone_autorite_links l "
                "JOIN zones z ON z.id = l.zone_id "
                "SET z.notice_id=%s WHERE z.notice_id=%s", (notice_id, other_id))

    # Réattribuer les réservations
    cur.execute("UPDATE reservations SET notice_id=%s WHERE notice_id=%s", (notice_id, other_id))

    # Supprimer l'autre notice
    hist.journal_notice(cur, notice_id, "fusion", user=user, champ="fusion_avec",
                        apres=str(other_id),
                        motif=f"Fusion de la notice {other_id} dans la notice {notice_id}")
    hist.tombstone_notices(cur, [other_id], user=user,
                           motif=f"Fusionnée dans la notice {notice_id}")
    cur.execute("UPDATE notices SET statut='supprime' WHERE id=%s", (other_id,))
    conn.commit()
    cur.close()

    notice = fetch_notice(conn, notice_id)
    _sync(conn, notice)
    try:
        search_sync.delete_notice(other_id)
    except Exception:
        pass
    return notice


class MergeMultiIn(BaseModel):
    target_id: int
    source_ids: List[int]
    prendre_zones: List[str] = []   # codes de zone repris des sources (remplacent la cible)


def _copier_zone(cur, target_id, old_zid, code, ind1, ind2, pos):
    cur.execute("INSERT INTO zones (notice_id,code,ind1,ind2,position) VALUES (%s,%s,%s,%s,%s)",
                (target_id, code, ind1 or " ", ind2 or " ", pos))
    new_zid = cur.lastrowid
    cur.execute("SELECT code, valeur, position FROM sous_zones WHERE zone_id=%s", (old_zid,))
    for sz in cur.fetchall():
        cur.execute("INSERT INTO sous_zones (zone_id,code,valeur,position) VALUES (%s,%s,%s,%s)",
                    (new_zid, sz[0], sz[1], sz[2]))
    cur.execute("SELECT autorite_id FROM zone_autorite_links WHERE zone_id=%s", (old_zid,))
    a = cur.fetchone()
    if a:
        cur.execute("INSERT IGNORE INTO zone_autorite_links (zone_id, autorite_id) VALUES (%s,%s)", (new_zid, a[0]))


@router.get("/merge-preview", summary="Aperçu comparatif avant fusion",
            description="Retourne les notices (avec leurs zones) pour comparaison côte à côte avant fusion. ids=1,2,3")
def merge_preview(ids: str, conn=Depends(get_db), _=Depends(get_current_user)):
    out = []
    for x in ids.split(","):
        x = x.strip()
        if not x:
            continue
        try:
            out.append(fetch_notice(conn, int(x)))
        except HTTPException:
            continue
    return out


@router.post("/merge", summary="Fusionner plusieurs notices",
             description="Fusionne une ou plusieurs notices source dans une notice cible. "
                         "prendre_zones : codes de zone repris des sources (remplacent la cible) ; "
                         "les autres codes absents de la cible sont complétés depuis les sources.")
def merge_multiple(body: MergeMultiIn, conn=Depends(get_db), user=Depends(get_current_user)):
    if not body.source_ids:
        raise HTTPException(400, "Aucune notice source")
    if body.target_id in body.source_ids:
        raise HTTPException(400, "La cible ne peut pas être dans les sources")
    cur = conn.cursor()
    cur.execute("SELECT id FROM notices WHERE id=%s AND statut!='supprime'", (body.target_id,))
    if not cur.fetchone():
        cur.close(); raise HTTPException(404, "Notice cible introuvable")
    override = set(body.prendre_zones)
    fusionnees = []
    for sid in body.source_ids:
        cur.execute("SELECT id FROM notices WHERE id=%s AND statut!='supprime'", (sid,))
        if not cur.fetchone():
            continue
        cur.execute("UPDATE exemplaires SET notice_id=%s WHERE notice_id=%s", (body.target_id, sid))
        cur.execute("UPDATE reservations SET notice_id=%s WHERE notice_id=%s", (body.target_id, sid))
        # Zones à reprendre de la source : on supprime d'abord celles de la cible
        for code in override:
            cur.execute("DELETE FROM zones WHERE notice_id=%s AND code=%s", (body.target_id, code))
        cur.execute("SELECT DISTINCT code FROM zones WHERE notice_id=%s", (body.target_id,))
        target_codes = {r[0] for r in cur.fetchall()}
        cur.execute("SELECT id, code, ind1, ind2, position FROM zones WHERE notice_id=%s ORDER BY position", (sid,))
        for zid, code, ind1, ind2, pos in cur.fetchall():
            if code in override or code not in target_codes:
                _copier_zone(cur, body.target_id, zid, code, ind1, ind2, pos)
        hist.journal_notice(cur, body.target_id, "fusion", user=user,
                            champ="fusion_avec", apres=str(sid),
                            motif=f"Fusion de la notice {sid} dans la notice {body.target_id}")
        hist.tombstone_notices(cur, [sid], user=user,
                               motif=f"Fusionnée dans la notice {body.target_id}")
        cur.execute("UPDATE notices SET statut='supprime' WHERE id=%s", (sid,))
        fusionnees.append(sid)
    conn.commit()
    cur.close()
    notice = fetch_notice(conn, body.target_id)
    _sync(conn, notice)
    for sid in fusionnees:
        try:
            search_sync.delete_notice(sid)
        except Exception:
            pass
    return {"notice": notice, "fusionnees": fusionnees}
