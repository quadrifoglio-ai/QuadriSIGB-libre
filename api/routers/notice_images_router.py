"""Images patrimoniales rattachées aux notices — upload, listing, suppression."""
import os, uuid, io
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Header
from fastapi.responses import FileResponse, Response
from db import get_db
from auth import get_current_user
from typing import Optional

router = APIRouter(prefix="/api", tags=["notice-images"])

IMAGES_DIR = "/app/uploads/notice_images"
os.makedirs(IMAGES_DIR, exist_ok=True)


# ── Public : lister et servir les images ─────────────────────────────────────

@router.get("/public/notices/{notice_id}/images")
def list_images(notice_id: int, conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute(
        """SELECT id, filename, legende, ordre, mime_type,
                  media_duration_seconds, media_video_codec, media_audio_codec, media_bitrate,
                  width, height, geo_lat, geo_lon
             FROM notice_images WHERE notice_id=%s ORDER BY ordre, id""",
        (notice_id,)
    )
    rows = cur.fetchall()
    cur.close()
    for r in rows:
        img_id = r["id"]
        for coord in ("geo_lat", "geo_lon"):
            if r.get(coord) is not None:
                r[coord] = float(r[coord])
        mime = r.get("mime_type") or ""
        if mime == "application/pdf":
            r["url"] = f"/api/iiif/{img_id}/pdf"
            r["pdf_url"] = f"/api/iiif/{img_id}/pdf"
            r["thumbnail"] = None
        elif mime.startswith("audio/") or mime.startswith("video/"):
            # Servi en direct via /api/public/notices/{notice_id}/images/{filename}
            # pour bénéficier du support Range natif de FileResponse (seek vidéo/audio).
            r["url"] = f"/api/public/notices/{notice_id}/images/{r['filename']}"
            r["thumbnail"] = None
        else:
            r["url"] = f"/api/iiif/{img_id}/full/max/0/default.jpg"
            r["thumbnail"] = f"/api/iiif/{img_id}/full/256,/0/default.jpg"
    return rows


@router.get("/public/notices/{notice_id}/images/{filename}")
def serve_image(notice_id: int, filename: str):
    path = os.path.join(IMAGES_DIR, str(notice_id), filename)
    if not os.path.isfile(path):
        raise HTTPException(404, "Image introuvable")
    ext = filename.rsplit(".", 1)[-1].lower()
    media = {
        "jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png",
        "webp": "image/webp", "tif": "image/tiff", "tiff": "image/tiff",
        "mp4": "video/mp4", "webm": "video/webm", "ogg": "video/ogg", "mov": "video/quicktime",
        "mp3": "audio/mpeg", "wav": "audio/wav", "flac": "audio/flac", "m4a": "audio/mp4",
        "oga": "audio/ogg", "opus": "audio/opus",
        "pdf": "application/pdf",
    }.get(ext, "application/octet-stream")
    return FileResponse(path, media_type=media, headers={"Cache-Control": "public, max-age=86400"})


@router.get("/public/notices/{notice_id}/images/{image_id}/download")
def download_image(notice_id: int, image_id: int, res: str = "br",
                   authorization: Optional[str] = Header(None), conn=Depends(get_db)):
    """Téléchargement d'un document numérique, bridé par le contrat d'accès du demandeur
    (basse vs haute résolution, filigrane). `res` = 'br' (basse) ou 'hd' (haute)."""
    from routers.dam_droits_router import droits_effectifs
    from routers.contributions_router import _try_get_patron
    droits = droits_effectifs(conn, _try_get_patron(authorization))
    if res == "hd" and not droits["dl_hd"]:
        raise HTTPException(403, "Téléchargement haute résolution non autorisé par votre contrat d'accès.")
    if res == "br" and not droits["dl_br"]:
        raise HTTPException(403, "Téléchargement non autorisé par votre contrat d'accès.")

    cur = conn.cursor()
    cur.execute("SELECT filename, mime_type FROM notice_images WHERE id=%s AND notice_id=%s", (image_id, notice_id))
    row = cur.fetchone()
    cur.close()
    if not row:
        raise HTTPException(404, "Document introuvable")
    fname, mime = row
    path = os.path.join(IMAGES_DIR, str(notice_id), fname)
    if not os.path.isfile(path):
        raise HTTPException(404, "Fichier introuvable")

    if (mime or "").startswith("image/"):
        from PIL import Image
        img = Image.open(path).convert("RGB")
        if res == "br":
            img.thumbnail((1200, 1200), Image.LANCZOS)
        if not droits["sans_filigrane"]:
            try:
                from routers.iiif_router import _apply_watermark
                img = _apply_watermark(img, conn)
            except Exception:
                pass
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=90)
        return Response(
            content=buf.getvalue(), media_type="image/jpeg",
            headers={"Content-Disposition": f'attachment; filename="{image_id}_{res}.jpg"'},
        )
    # Fichiers non-image (PDF, A/V) : servis tels quels si le téléchargement est autorisé
    return FileResponse(path, media_type=mime or "application/octet-stream", filename=fname)


@router.get("/public/carte")
def carte_documents(conn=Depends(get_db)):
    """Documents géolocalisés (coordonnées GPS EXIF) pour l'affichage cartographique."""
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT ni.notice_id, ni.geo_lat AS latitude, ni.geo_lon AS longitude,
               MAX(CASE WHEN z.code='200' AND sz.code='a' THEN sz.valeur END) AS titre
        FROM notice_images ni
        JOIN notices n ON n.id = ni.notice_id AND n.statut = 'valide'
        LEFT JOIN zones z ON z.notice_id = ni.notice_id AND z.code = '200'
        LEFT JOIN sous_zones sz ON sz.zone_id = z.id AND sz.code = 'a'
        WHERE ni.geo_lat IS NOT NULL AND ni.geo_lon IS NOT NULL
        GROUP BY ni.notice_id, ni.geo_lat, ni.geo_lon
        LIMIT 2000
    """)
    rows = cur.fetchall()
    cur.close()
    out = []
    for r in rows:
        out.append({
            "notice_id": r["notice_id"],
            "titre": r["titre"] or "[Sans titre]",
            "latitude": float(r["latitude"]),
            "longitude": float(r["longitude"]),
            "url": f"/catalogue/{r['notice_id']}",
        })
    return out


# ── Admin : upload et suppression ────────────────────────────────────────────

@router.post("/notices/{notice_id}/images", status_code=201)
async def upload_image(
    notice_id: int,
    file: UploadFile = File(...),
    legende: Optional[str] = Form(None),
    conn=Depends(get_db),
    _user=Depends(get_current_user),
):
    ctype = file.content_type or ""
    accepted = (
        ctype.startswith("image/") or ctype.startswith("audio/")
        or ctype.startswith("video/") or ctype == "application/pdf"
    )
    if not accepted:
        raise HTTPException(400, "Type non supporté (images, audio, vidéo ou PDF uniquement)")

    is_av = ctype.startswith("audio/") or ctype.startswith("video/")
    max_mb = 500 if is_av else 20
    content = await file.read()
    if len(content) > max_mb * 1024 * 1024:
        raise HTTPException(400, f"Fichier trop volumineux (max {max_mb} Mo)")

    ext = file.filename.rsplit(".", 1)[-1].lower() if file.filename and "." in file.filename else "bin"
    fname = f"{uuid.uuid4().hex[:12]}.{ext}"
    notice_dir = os.path.join(IMAGES_DIR, str(notice_id))
    os.makedirs(notice_dir, exist_ok=True)
    fpath = os.path.join(notice_dir, fname)
    with open(fpath, "wb") as f:
        f.write(content)

    # Dimensions pour les images
    w, h = None, None
    geo_lat, geo_lon = None, None
    if ctype.startswith("image/"):
        try:
            from PIL import Image
            img = Image.open(io.BytesIO(content))
            w, h = img.size
        except Exception:
            pass
        # Géolocalisation : coordonnées GPS depuis l'EXIF (best-effort)
        try:
            from services.exif_geo import extract_gps
            coords = extract_gps(content)
            if coords:
                geo_lat, geo_lon = coords
        except Exception:
            pass

    # Métadonnées A/V (durée, codecs, bitrate) extraites via pymediainfo
    av: dict = {}
    if is_av:
        try:
            from services.av_metadata import extract
            av = extract(fpath)
            # Pour les vidéos, on peut récupérer les dimensions ici
            if not w and av.get("width"):
                w = av["width"]
            if not h and av.get("height"):
                h = av["height"]
        except Exception:
            pass

    cur = conn.cursor()
    cur.execute("SELECT COALESCE(MAX(ordre), -1) + 1 FROM notice_images WHERE notice_id=%s", (notice_id,))
    ordre = cur.fetchone()[0]
    cur.execute(
        """
        INSERT INTO notice_images
            (notice_id, filename, original_filename, legende, width, height, ordre,
             mime_type, media_duration_seconds, media_video_codec, media_audio_codec, media_bitrate,
             geo_lat, geo_lon)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        """,
        (notice_id, fname, file.filename, legende, w, h, ordre, ctype,
         av.get("duration_seconds"), av.get("video_codec"),
         av.get("audio_codec"), av.get("bitrate"), geo_lat, geo_lon),
    )
    conn.commit()
    img_id = cur.lastrowid
    cur.close()

    # Indexation CLIP asynchrone (recherche visuelle, best-effort, images uniquement)
    if ctype.startswith("image/"):
        try:
            from pathlib import Path as _Path
            from services import clip_search
            if clip_search.is_available():
                clip_search.index_image_async(img_id, _Path(notice_dir) / fname)
        except Exception:
            pass

    # 856$u — lien de ressource électronique renseigné automatiquement (portabilité exports)
    try:
        from services.liens_dam import ensure_856
        ensure_856(conn, notice_id, f"/api/public/notices/{notice_id}/images/{fname}")
    except Exception:
        pass

    return {
        "id": img_id, "filename": fname, "mime_type": ctype,
        "url": f"/api/public/notices/{notice_id}/images/{fname}",
        "av": av or None,
    }


def _fmt_duree(sec) -> str:
    if not sec:
        return ""
    sec = int(sec)
    h, m, s = sec // 3600, (sec % 3600) // 60, sec % 60
    return f"{h:02d}:{m:02d}:{s:02d}"


@router.post("/notices/import-media", status_code=201,
             summary="Créer une notice à partir d'un fichier audio/vidéo",
             description="Génère automatiquement une notice bibliographique pré-remplie depuis un fichier A/V (titre déduit du nom de fichier, description matérielle déduite de la durée et des codecs), puis y attache le fichier.")
async def import_media(
    file: UploadFile = File(...),
    titre: Optional[str] = Form(None),
    conn=Depends(get_db),
    _user=Depends(get_current_user),
):
    ctype = file.content_type or ""
    if not (ctype.startswith("audio/") or ctype.startswith("video/")):
        raise HTTPException(400, "Fichier audio ou vidéo attendu")
    content = await file.read()
    if len(content) > 500 * 1024 * 1024:
        raise HTTPException(400, "Fichier trop volumineux (max 500 Mo)")

    # Titre : fourni, sinon déduit du nom de fichier
    base = (file.filename or "Document audiovisuel").rsplit(".", 1)[0]
    titre_final = (titre or base.replace("_", " ").replace("-", " ").strip()) or "Document audiovisuel"

    # Écriture du fichier
    ext = file.filename.rsplit(".", 1)[-1].lower() if file.filename and "." in file.filename else "bin"
    fname = f"{uuid.uuid4().hex[:12]}.{ext}"

    # Extraction des métadonnées techniques
    av: dict = {}
    tmp = os.path.join(IMAGES_DIR, fname)
    try:
        with open(tmp, "wb") as f:
            f.write(content)
        from services.av_metadata import extract
        av = extract(tmp) or {}
    except Exception:
        pass
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)

    cur = conn.cursor()
    # 1. Créer la notice (ressource numérique)
    cur.execute("INSERT INTO notices (type_doc, statut) VALUES ('numerique', 'valide')")
    notice_id = cur.lastrowid

    # 2. Zones UNIMARC : 200$a titre + 215 description matérielle
    media_type = "Vidéo" if ctype.startswith("video/") else "Document sonore"
    desc_parts = [media_type]
    if av.get("duration_seconds"):
        desc_parts.append(f"durée {_fmt_duree(av['duration_seconds'])}")
    codecs = [c for c in (av.get("video_codec"), av.get("audio_codec")) if c]
    if codecs:
        desc_parts.append("/".join(codecs))
    description = " ; ".join(desc_parts)

    def _zone(code, subs, pos):
        cur.execute("INSERT INTO zones (notice_id, code, ind1, ind2, position) VALUES (%s,%s,' ',' ',%s)",
                    (notice_id, code, pos))
        zid = cur.lastrowid
        for j, (c, v) in enumerate(subs):
            cur.execute("INSERT INTO sous_zones (zone_id, code, valeur, position) VALUES (%s,%s,%s,%s)",
                        (zid, c, v[:500], j))
    _zone("200", [("a", titre_final), ("b", media_type)], 0)
    _zone("215", [("a", description)], 1)
    conn.commit()

    # 3. Attacher le fichier comme média de la notice
    notice_dir = os.path.join(IMAGES_DIR, str(notice_id))
    os.makedirs(notice_dir, exist_ok=True)
    with open(os.path.join(notice_dir, fname), "wb") as f:
        f.write(content)
    cur.execute(
        """INSERT INTO notice_images
            (notice_id, filename, original_filename, ordre, mime_type,
             media_duration_seconds, media_video_codec, media_audio_codec, media_bitrate)
           VALUES (%s,%s,%s,0,%s,%s,%s,%s,%s)""",
        (notice_id, fname, file.filename, ctype, av.get("duration_seconds"),
         av.get("video_codec"), av.get("audio_codec"), av.get("bitrate")),
    )
    conn.commit()
    cur.close()

    # 4. Indexation recherche
    try:
        from routers.notices import fetch_notice
        from routers.search import get_facets_cfg
        import search_sync
        search_sync.index_notice(fetch_notice(conn, notice_id), get_facets_cfg(conn))
    except Exception:
        pass

    return {"notice_id": notice_id, "titre": titre_final, "description": description, "av": av or None}


@router.get("/notices/{notice_id}/images")
def list_images_admin(notice_id: int, conn=Depends(get_db), _user=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT id, filename, original_filename, legende, width, height, ordre "
        "FROM notice_images WHERE notice_id=%s ORDER BY ordre, id",
        (notice_id,)
    )
    rows = cur.fetchall()
    cur.close()
    for r in rows:
        img_id = r["id"]
        r["url"] = f"/api/iiif/{img_id}/full/max/0/default.jpg"
        r["thumbnail"] = f"/api/iiif/{img_id}/full/256,/0/default.jpg"
    return rows


@router.put("/notices/{notice_id}/images/{image_id}")
def update_image(notice_id: int, image_id: int, body: dict, conn=Depends(get_db), _user=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute(
        "UPDATE notice_images SET legende=%s WHERE id=%s AND notice_id=%s",
        (body.get("legende", ""), image_id, notice_id)
    )
    conn.commit()
    cur.close()
    return {"ok": True}


@router.delete("/notices/{notice_id}/images/{image_id}")
def delete_image(notice_id: int, image_id: int, conn=Depends(get_db), _user=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT filename FROM notice_images WHERE id=%s AND notice_id=%s", (image_id, notice_id))
    row = cur.fetchone()
    if not row:
        raise HTTPException(404, "Image introuvable")
    path = os.path.join(IMAGES_DIR, str(notice_id), row["filename"])
    if os.path.isfile(path):
        os.remove(path)
    cur.execute("DELETE FROM notice_images WHERE id=%s", (image_id,))
    conn.commit()
    cur.close()
    return {"ok": True}
