"""
IIIF Image API 3.0 + Presentation API 3.0 + image CRUD for notices.
"""
import os, io, json, hashlib
from pathlib import Path
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Request, Query
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel
from typing import Optional
from PIL import Image, ImageDraw, ImageFont
from db import get_db
from auth import get_current_user

router = APIRouter(tags=["iiif"])

UPLOAD_ROOT = Path("/app/uploads/iiif")
UPLOAD_ROOT.mkdir(parents=True, exist_ok=True)

ALLOWED_MIME = {"image/jpeg", "image/png", "image/webp", "image/tiff", "application/pdf"}


def _base_url(request: Request) -> str:
    """Construct public base URL from request."""
    proto = request.headers.get("x-forwarded-proto", "https")
    host = request.headers.get("host", "quadrisigb.quadrifoglio.ai")
    return f"{proto}://{host}"


# ── Helpers ───────────────────────────────────────────────────────────────────

def _img_dir(notice_id: int, image_id: int) -> Path:
    return UPLOAD_ROOT / str(notice_id) / str(image_id)


def _save_original(img: Image.Image, dest: Path, fmt: str = "JPEG"):
    dest.parent.mkdir(parents=True, exist_ok=True)
    if img.mode in ("RGBA", "P"):
        img = img.convert("RGB")
    img.save(dest, fmt, quality=90)


def _generate_thumbnail(img: Image.Image, dest: Path, max_width: int = 256):
    dest.parent.mkdir(parents=True, exist_ok=True)
    ratio = max_width / img.width
    thumb = img.resize((max_width, int(img.height * ratio)), Image.LANCZOS)
    if thumb.mode in ("RGBA", "P"):
        thumb = thumb.convert("RGB")
    thumb.save(dest, "JPEG", quality=80)


def _info_json(image_id: int, width: int, height: int, base: str) -> dict:
    return {
        "@context": "http://iiif.io/api/image/3/context.json",
        "id": f"{base}/api/iiif/{image_id}",
        "type": "ImageService3",
        "protocol": "http://iiif.io/api/image",
        "profile": "level1",
        "width": width,
        "height": height,
        "maxWidth": width,
        "maxHeight": height,
        "preferredFormats": ["jpg"],
        "extraQualities": ["color", "gray"],
    }


# ── Filigrane (watermark) ────────────────────────────────────────────────────

def _get_filigrane_config(conn) -> dict:
    """Charge les paramètres filigrane depuis parametres_globaux."""
    cur = conn.cursor()
    cur.execute(
        "SELECT cle, valeur FROM parametres_globaux WHERE cle LIKE 'filigrane_%%'"
    )
    cfg = {r[0]: r[1] for r in cur.fetchall()}
    cur.close()
    return cfg


def _needs_watermark(image_id: int, conn, watermark_param: Optional[str] = None) -> tuple[bool, Optional[str]]:
    """Détermine si un filigrane doit être appliqué.
    Returns (apply, custom_text)."""
    # Paramètre explicite dans l'URL
    if watermark_param == "0":
        return False, None

    # Vérifier le contrat de l'image
    cur = conn.cursor()
    cur.execute(
        "SELECT filigrane_requis, filigrane_texte FROM image_contrats WHERE notice_image_id=%s",
        (image_id,)
    )
    row = cur.fetchone()
    cur.close()

    if row and row[0]:
        return True, row[1]  # filigrane_requis=1, texte custom éventuel

    # Paramètre explicite ?watermark=1
    if watermark_param == "1":
        return True, None

    # Filigrane global actif ?
    cfg = _get_filigrane_config(conn)
    if cfg.get("filigrane_actif") == "1":
        return True, None

    return False, None


def _apply_watermark(img: Image.Image, conn, custom_text: Optional[str] = None) -> Image.Image:
    """Applique un filigrane texte sur l'image."""
    cfg = _get_filigrane_config(conn)
    text = custom_text or cfg.get("filigrane_texte", "")
    if not text:
        return img

    opacity = int(cfg.get("filigrane_opacite", "40"))
    position = cfg.get("filigrane_position", "centre")
    font_size = int(cfg.get("filigrane_taille", "36"))

    # Adapter la taille de police à l'image
    scale = max(img.width, img.height) / 1000
    font_size = max(16, int(font_size * scale))

    # Créer un calque transparent pour le filigrane
    if img.mode != "RGBA":
        img = img.convert("RGBA")
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Police — fallback sur la police par défaut PIL
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", font_size)
    except (OSError, IOError):
        try:
            font = ImageFont.truetype("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", font_size)
        except (OSError, IOError):
            font = ImageFont.load_default()

    alpha = int(255 * opacity / 100)
    fill = (255, 255, 255, alpha)

    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]

    if position == "diagonale":
        import math
        # Texte répété en diagonale
        diag = int(math.sqrt(img.width ** 2 + img.height ** 2))
        step_y = int(th * 3)
        for y in range(-diag, diag, step_y):
            txt_img = Image.new("RGBA", (diag, th + 10), (0, 0, 0, 0))
            txt_draw = ImageDraw.Draw(txt_img)
            # Répéter le texte sur la largeur
            x = 0
            while x < diag:
                txt_draw.text((x, 0), text, font=font, fill=fill)
                x += tw + 60
            txt_img = txt_img.rotate(35, expand=True, resample=Image.BICUBIC)
            # Centrer sur l'overlay
            px = (img.width - txt_img.width) // 2
            py = y + (img.height - txt_img.height) // 2
            overlay.paste(txt_img, (px, py), txt_img)
    else:
        # Position simple
        if position == "bas_droite":
            x, y = img.width - tw - 20, img.height - th - 20
        elif position == "bas_gauche":
            x, y = 20, img.height - th - 20
        else:  # centre
            x, y = (img.width - tw) // 2, (img.height - th) // 2
        draw.text((x, y), text, font=font, fill=fill)

    result = Image.alpha_composite(img, overlay)
    return result.convert("RGB")


# ── CRUD (auth required) ─────────────────────────────────────────────────────

class ImageMeta(BaseModel):
    legende: Optional[str] = None
    description: Optional[str] = None
    ordre: Optional[int] = None


@router.post("/api/notices/{notice_id}/images", status_code=201)
async def upload_image(
    notice_id: int,
    file: UploadFile = File(...),
    legende: str = Form(""),
    conn=Depends(get_db),
    user=Depends(get_current_user),
):
    ct = file.content_type or ""
    if ct not in ALLOWED_MIME:
        raise HTTPException(400, f"Format non supporté : {ct}. Acceptés : JPEG, PNG, WebP, TIFF, PDF")

    data = await file.read()

    fname = file.filename or "file"

    # PDF: store the raw file, no image processing
    if ct == "application/pdf":
        cur = conn.cursor()
        cur.execute("SELECT COALESCE(MAX(ordre),0)+1 FROM notice_images WHERE notice_id=%s", (notice_id,))
        next_ordre = cur.fetchone()[0]

        cur.execute(
            "INSERT INTO notice_images (notice_id, filename, legende, ordre, original_filename, mime_type, width, height) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
            (notice_id, "", legende or None, next_ordre, fname, ct, None, None)
        )
        image_id = cur.lastrowid

        d = _img_dir(notice_id, image_id)
        d.mkdir(parents=True, exist_ok=True)
        pdf_path = d / fname
        pdf_path.write_bytes(data)

        stored = f"iiif/{notice_id}/{image_id}/{fname}"
        cur.execute("UPDATE notice_images SET filename=%s WHERE id=%s", (stored, image_id))
        conn.commit()
        cur.close()

        return {"id": image_id, "width": None, "height": None, "ordre": next_ordre}

    try:
        img = Image.open(io.BytesIO(data))
    except Exception:
        raise HTTPException(400, "Image illisible")
    w, h = img.size

    cur = conn.cursor()
    # Next ordre
    cur.execute("SELECT COALESCE(MAX(ordre),0)+1 FROM notice_images WHERE notice_id=%s", (notice_id,))
    next_ordre = cur.fetchone()[0]

    cur.execute(
        "INSERT INTO notice_images (notice_id, filename, legende, ordre, original_filename, mime_type, width, height) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
        (notice_id, "", legende or None, next_ordre, fname, ct, w, h)
    )
    image_id = cur.lastrowid

    # Save files
    d = _img_dir(notice_id, image_id)
    full_path = d / "full" / "max" / "0"
    full_path.mkdir(parents=True, exist_ok=True)
    _save_original(img, full_path / "default.jpg")

    thumb_path = d / "full" / "256," / "0"
    _generate_thumbnail(img, thumb_path / "default.jpg")

    # Update filename to stored path
    stored = f"iiif/{notice_id}/{image_id}/full/max/0/default.jpg"
    cur.execute("UPDATE notice_images SET filename=%s WHERE id=%s", (stored, image_id))
    conn.commit()
    cur.close()

    return {"id": image_id, "width": w, "height": h, "ordre": next_ordre}


@router.get("/api/notices/{notice_id}/images")
def list_images(notice_id: int, request: Request, conn=Depends(get_db)):
    base = _base_url(request)
    cur = conn.cursor()
    cur.execute(
        "SELECT ni.id, ni.notice_id, ni.filename, ni.legende, ni.description, ni.ordre, "
        "ni.width, ni.height, ni.mime_type, ni.original_filename, ni.created_at, "
        "ic.type_contrat, ic.licence_code, ic.titulaire, ic.filigrane_requis "
        "FROM notice_images ni "
        "LEFT JOIN image_contrats ic ON ic.notice_image_id = ni.id "
        "WHERE ni.notice_id=%s ORDER BY ni.ordre, ni.id", (notice_id,)
    )
    cols = ["id", "notice_id", "filename", "legende", "description", "ordre",
            "width", "height", "mime_type", "original_filename", "created_at",
            "type_contrat", "licence_code", "titulaire", "filigrane_requis"]
    rows = [dict(zip(cols, r)) for r in cur.fetchall()]
    cur.close()
    for r in rows:
        r["iiif_id"] = f"/api/iiif/{r['id']}"
        if r.get("mime_type") == "application/pdf":
            r["url"] = f"/api/iiif/{r['id']}/pdf"
            r["pdf_url"] = f"/api/iiif/{r['id']}/pdf"
            r["thumbnail"] = None
        else:
            r["url"] = f"/api/iiif/{r['id']}/full/max/0/default.jpg"
            r["thumbnail"] = f"/api/iiif/{r['id']}/full/256,/0/default.jpg"
        if r.get("created_at"):
            r["created_at"] = str(r["created_at"])
        r["filigrane_requis"] = bool(r.get("filigrane_requis"))
        # Contrat résumé
        if r.get("type_contrat"):
            r["contrat"] = {
                "type_contrat": r["type_contrat"],
                "licence_code": r["licence_code"],
                "titulaire": r["titulaire"],
                "filigrane_requis": r["filigrane_requis"],
            }
        else:
            r["contrat"] = None
        for k in ("type_contrat", "licence_code", "titulaire"):
            del r[k]
    return rows


@router.put("/api/notices/{notice_id}/images/{image_id}")
def update_image_meta(notice_id: int, image_id: int, body: ImageMeta,
                      conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor()
    sets, params = [], []
    if body.legende is not None:
        sets.append("legende=%s"); params.append(body.legende)
    if body.description is not None:
        sets.append("description=%s"); params.append(body.description)
    if body.ordre is not None:
        sets.append("ordre=%s"); params.append(body.ordre)
    if not sets:
        raise HTTPException(400, "Rien à modifier")
    params.extend([image_id, notice_id])
    cur.execute(f"UPDATE notice_images SET {','.join(sets)} WHERE id=%s AND notice_id=%s", params)
    conn.commit()
    cur.close()
    return {"ok": True}


@router.delete("/api/notices/{notice_id}/images/{image_id}", status_code=204)
def delete_image(notice_id: int, image_id: int,
                 conn=Depends(get_db), user=Depends(get_current_user)):
    import shutil
    cur = conn.cursor()
    cur.execute("DELETE FROM notice_images WHERE id=%s AND notice_id=%s", (image_id, notice_id))
    conn.commit()
    cur.close()
    d = _img_dir(notice_id, image_id)
    if d.exists():
        shutil.rmtree(d)


@router.post("/api/notices/{notice_id}/images/reorder")
def reorder_images(notice_id: int, body: dict,
                   conn=Depends(get_db), user=Depends(get_current_user)):
    ids = body.get("image_ids", [])
    cur = conn.cursor()
    for i, img_id in enumerate(ids):
        cur.execute("UPDATE notice_images SET ordre=%s WHERE id=%s AND notice_id=%s", (i, img_id, notice_id))
    conn.commit()
    cur.close()
    return {"ok": True}


# ── PDF serving (public, no auth) ────────────────────────────────────────────

@router.get("/api/iiif/{identifier}/pdf")
def serve_pdf(identifier: int, conn=Depends(get_db)):
    """Serve a PDF file associated with a notice image."""
    cur = conn.cursor()
    cur.execute("SELECT notice_id, filename, mime_type, original_filename FROM notice_images WHERE id=%s", (identifier,))
    row = cur.fetchone()
    cur.close()
    if not row:
        raise HTTPException(404, "Document introuvable")
    notice_id, filename, mime_type, original_filename = row
    if mime_type != "application/pdf":
        raise HTTPException(400, "Ce document n'est pas un PDF")

    # The PDF is stored at UPLOAD_ROOT / notice_id / image_id / original_filename
    pdf_dir = _img_dir(notice_id, identifier)
    # Find the PDF file in the directory
    pdf_files = list(pdf_dir.glob("*.pdf"))
    if not pdf_files:
        raise HTTPException(404, "Fichier PDF introuvable sur le disque")
    pdf_path = pdf_files[0]

    return Response(
        content=pdf_path.read_bytes(),
        media_type="application/pdf",
        headers={
            "Access-Control-Allow-Origin": "*",
            "Cache-Control": "public, max-age=86400",
            "Content-Disposition": f'inline; filename="{original_filename or "document.pdf"}"',
        },
    )


# ── IIIF Image API 3.0 (public, no auth) ─────────────────────────────────────

@router.get("/api/iiif/{identifier}/info.json")
def iiif_info(identifier: int, request: Request, conn=Depends(get_db)):
    base = _base_url(request)
    cur = conn.cursor()
    cur.execute("SELECT notice_id, width, height FROM notice_images WHERE id=%s", (identifier,))
    row = cur.fetchone()
    cur.close()
    if not row:
        raise HTTPException(404, "Image introuvable")
    info = _info_json(identifier, row[1], row[2], base)
    return Response(
        content=json.dumps(info, ensure_ascii=False),
        media_type='application/ld+json;profile="http://iiif.io/api/image/3/context.json"',
        headers={"Access-Control-Allow-Origin": "*"},
    )


@router.get("/api/iiif/{identifier}/{region}/{size}/{rotation}/{quality}.{fmt}")
def iiif_image(identifier: int, region: str, size: str, rotation: str,
               quality: str, fmt: str,
               watermark: Optional[str] = Query(None, alias="watermark"),
               conn=Depends(get_db)):
    cur = conn.cursor()
    cur.execute("SELECT notice_id, width, height FROM notice_images WHERE id=%s", (identifier,))
    row = cur.fetchone()
    cur.close()
    if not row:
        raise HTTPException(404, "Image introuvable")
    notice_id, orig_w, orig_h = row

    # Filigrane ?
    apply_wm, wm_text = _needs_watermark(identifier, conn, watermark)

    # Check cache (sans filigrane seulement — les images filigranées ne sont pas cachées)
    cache_path = _img_dir(notice_id, identifier) / region / size / rotation / f"{quality}.{fmt}"
    if not apply_wm and cache_path.exists():
        mime = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}.get(fmt, "image/jpeg")
        return Response(
            content=cache_path.read_bytes(), media_type=mime,
            headers={"Access-Control-Allow-Origin": "*", "Cache-Control": "public, max-age=86400"},
        )

    # Load original
    orig_path = _img_dir(notice_id, identifier) / "full" / "max" / "0" / "default.jpg"
    if not orig_path.exists():
        raise HTTPException(404, "Fichier image introuvable")
    img = Image.open(orig_path)

    # Region
    if region == "full":
        pass
    elif region == "square":
        s = min(img.width, img.height)
        left = (img.width - s) // 2
        top = (img.height - s) // 2
        img = img.crop((left, top, left + s, top + s))
    elif region.startswith("pct:"):
        parts = [float(x) for x in region[4:].split(",")]
        x = int(parts[0] / 100 * img.width)
        y = int(parts[1] / 100 * img.height)
        w = int(parts[2] / 100 * img.width)
        h = int(parts[3] / 100 * img.height)
        img = img.crop((x, y, x + w, y + h))
    elif "," in region:
        parts = [int(x) for x in region.split(",")]
        img = img.crop((parts[0], parts[1], parts[0] + parts[2], parts[1] + parts[3]))

    # Size
    if size == "max" or size == "^max":
        pass
    elif size.startswith("pct:"):
        pct = float(size[4:]) / 100
        img = img.resize((int(img.width * pct), int(img.height * pct)), Image.LANCZOS)
    elif size.startswith("!"):
        parts = size[1:].split(",")
        max_w, max_h = int(parts[0]), int(parts[1])
        img.thumbnail((max_w, max_h), Image.LANCZOS)
    elif size.endswith(","):
        w = int(size[:-1])
        ratio = w / img.width
        img = img.resize((w, int(img.height * ratio)), Image.LANCZOS)
    elif size.startswith(","):
        h = int(size[1:])
        ratio = h / img.height
        img = img.resize((int(img.width * ratio), h), Image.LANCZOS)
    elif "," in size:
        parts = size.split(",")
        img = img.resize((int(parts[0]), int(parts[1])), Image.LANCZOS)

    # Rotation
    mirror = rotation.startswith("!")
    deg = int(rotation.lstrip("!") or "0")
    if mirror:
        img = img.transpose(Image.FLIP_LEFT_RIGHT)
    if deg:
        img = img.rotate(-deg, expand=True)

    # Quality
    if quality == "gray":
        img = img.convert("L")
    elif quality in ("color", "default"):
        if img.mode in ("RGBA", "P"):
            img = img.convert("RGB")
    else:
        if img.mode in ("RGBA", "P"):
            img = img.convert("RGB")

    # Filigrane
    if apply_wm:
        img = _apply_watermark(img, conn, wm_text)

    # Format + output
    pil_fmt = {"jpg": "JPEG", "png": "PNG", "webp": "WEBP"}.get(fmt, "JPEG")
    mime = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}.get(fmt, "image/jpeg")

    buf = io.BytesIO()
    if img.mode in ("RGBA", "P"):
        img = img.convert("RGB")
    img.save(buf, pil_fmt, quality=85)

    # Cache uniquement les images sans filigrane
    if not apply_wm:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_bytes(buf.getvalue())

    return Response(
        content=buf.getvalue(), media_type=mime,
        headers={
            "Access-Control-Allow-Origin": "*",
            "Cache-Control": "public, max-age=86400" if not apply_wm else "no-cache",
        },
    )


# ── IIIF Presentation API 3.0 (public, no auth) ──────────────────────────────

@router.get("/api/iiif/{notice_id}/manifest.json")
def iiif_manifest(notice_id: int, request: Request, conn=Depends(get_db)):
    base = _base_url(request)
    cur = conn.cursor()

    # Notice metadata
    cur.execute(
        "SELECT sz.code, sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id = z.id "
        "WHERE z.notice_id = %s AND z.code IN ('200','700','210') AND sz.code = 'a' OR "
        "(z.notice_id = %s AND z.code = '210' AND sz.code IN ('c','d'))",
        (notice_id, notice_id)
    )
    meta = {}
    for code, val in cur.fetchall():
        meta.setdefault(code, val)

    # Images
    cur.execute(
        "SELECT id, legende, description, width, height, ordre "
        "FROM notice_images WHERE notice_id=%s ORDER BY ordre, id", (notice_id,)
    )
    images = [{"id": r[0], "legende": r[1], "description": r[2], "width": r[3], "height": r[4], "ordre": r[5]}
              for r in cur.fetchall()]
    cur.close()

    titre = meta.get("a", "[sans titre]")
    manifest_id = f"{base}/api/iiif/{notice_id}/manifest.json"

    metadata = []
    if "a" in meta:
        metadata.append({"label": {"fr": ["Titre"]}, "value": {"none": [meta["a"]]}})
    if "c" in meta:
        metadata.append({"label": {"fr": ["Éditeur"]}, "value": {"none": [meta["c"]]}})
    if "d" in meta:
        metadata.append({"label": {"fr": ["Date"]}, "value": {"none": [meta["d"]]}})

    items = []
    for img in images:
        canvas_id = f"{manifest_id.replace('/manifest.json','')}/canvas/{img['id']}"
        img_service = f"{base}/api/iiif/{img['id']}"
        img_full = f"{img_service}/full/max/0/default.jpg"
        thumb = f"{img_service}/full/256,/0/default.jpg"

        canvas = {
            "id": canvas_id,
            "type": "Canvas",
            "label": {"fr": [img["legende"] or f"Image {img['ordre']+1}"]},
            "width": img["width"] or 1000,
            "height": img["height"] or 1000,
            "items": [{
                "id": f"{canvas_id}/page",
                "type": "AnnotationPage",
                "items": [{
                    "id": f"{canvas_id}/page/1",
                    "type": "Annotation",
                    "motivation": "painting",
                    "body": {
                        "id": img_full,
                        "type": "Image",
                        "format": "image/jpeg",
                        "width": img["width"] or 1000,
                        "height": img["height"] or 1000,
                        "service": [{
                            "id": img_service,
                            "type": "ImageService3",
                            "profile": "level1",
                        }]
                    },
                    "target": canvas_id,
                }]
            }],
            "thumbnail": [{"id": thumb, "type": "Image", "format": "image/jpeg"}],
        }
        items.append(canvas)

    manifest = {
        "@context": "http://iiif.io/api/presentation/3/context.json",
        "id": manifest_id,
        "type": "Manifest",
        "label": {"fr": [titre]},
        "metadata": metadata,
        "items": items,
        "thumbnail": [{"id": f"{base}/api/iiif/{images[0]['id']}/full/256,/0/default.jpg", "type": "Image", "format": "image/jpeg"}] if images else [],
    }

    return Response(
        content=json.dumps(manifest, ensure_ascii=False, indent=2),
        media_type='application/ld+json;profile="http://iiif.io/api/presentation/3/context.json"',
        headers={"Access-Control-Allow-Origin": "*"},
    )


# ── Import par lot (ZIP) ─────────────────────────────────────────────────────

@router.post("/api/notices/{notice_id}/images/batch", status_code=201)
async def batch_upload_zip(
    notice_id: int,
    file: UploadFile = File(...),
    conn=Depends(get_db),
    user=Depends(get_current_user),
):
    """Import par lot : ZIP contenant des images pour une notice."""
    import zipfile
    if not file.filename or not file.filename.lower().endswith('.zip'):
        raise HTTPException(400, "Le fichier doit être un ZIP")

    data = await file.read()
    if len(data) > 200 * 1024 * 1024:
        raise HTTPException(400, "ZIP trop volumineux (max 200 Mo)")

    results = []
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        entries = sorted([n for n in zf.namelist() if not n.startswith('__MACOSX') and not n.startswith('.')])
        for name in entries:
            ext = name.rsplit('.', 1)[-1].lower() if '.' in name else ''
            if ext not in ('jpg', 'jpeg', 'png', 'webp', 'tif', 'tiff'):
                continue
            try:
                img_data = zf.read(name)
                img = Image.open(io.BytesIO(img_data))
                w, h = img.size

                cur = conn.cursor()
                cur.execute("SELECT COALESCE(MAX(ordre),0)+1 FROM notice_images WHERE notice_id=%s", (notice_id,))
                next_ordre = cur.fetchone()[0]

                basename = name.rsplit('/', 1)[-1] if '/' in name else name
                legende = basename.rsplit('.', 1)[0] if '.' in basename else basename

                cur.execute(
                    "INSERT INTO notice_images (notice_id, filename, legende, ordre, original_filename, mime_type, width, height) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                    (notice_id, '', legende, next_ordre, basename, f'image/{ext}', w, h)
                )
                image_id = cur.lastrowid

                d = _img_dir(notice_id, image_id)
                full_path = d / 'full' / 'max' / '0'
                full_path.mkdir(parents=True, exist_ok=True)
                _save_original(img, full_path / 'default.jpg')
                thumb_path = d / 'full' / '256,' / '0'
                _generate_thumbnail(img, thumb_path / 'default.jpg')

                stored = f'iiif/{notice_id}/{image_id}/full/max/0/default.jpg'
                cur.execute('UPDATE notice_images SET filename=%s WHERE id=%s', (stored, image_id))
                conn.commit()
                cur.close()

                results.append({'id': image_id, 'filename': basename, 'width': w, 'height': h})
            except Exception as e:
                results.append({'filename': name, 'error': str(e)})

    return {'imported': len([r for r in results if 'id' in r]), 'errors': len([r for r in results if 'error' in r]), 'details': results}


@router.post("/api/images/batch-multi", status_code=201)
async def batch_upload_multi_notices(
    file: UploadFile = File(...),
    conn=Depends(get_db),
    user=Depends(get_current_user),
):
    """Import par lot multi-notices : ZIP avec dossiers nommés par ID notice."""
    import zipfile
    if not file.filename or not file.filename.lower().endswith('.zip'):
        raise HTTPException(400, "Le fichier doit être un ZIP")

    data = await file.read()
    if len(data) > 500 * 1024 * 1024:
        raise HTTPException(400, "ZIP trop volumineux (max 500 Mo)")

    results = {'notices': {}, 'errors': []}
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        entries = sorted([n for n in zf.namelist() if not n.startswith('__MACOSX') and not n.startswith('.')])
        for name in entries:
            parts = name.split('/')
            if len(parts) < 2:
                continue
            try:
                notice_id = int(parts[0])
            except ValueError:
                continue
            ext = name.rsplit('.', 1)[-1].lower() if '.' in name else ''
            if ext not in ('jpg', 'jpeg', 'png', 'webp', 'tif', 'tiff'):
                continue
            try:
                img_data = zf.read(name)
                img = Image.open(io.BytesIO(img_data))
                w, h = img.size

                cur = conn.cursor()
                cur.execute('SELECT id FROM notices WHERE id=%s', (notice_id,))
                if not cur.fetchone():
                    results['errors'].append({'filename': name, 'error': f'Notice {notice_id} introuvable'})
                    cur.close()
                    continue

                cur.execute('SELECT COALESCE(MAX(ordre),0)+1 FROM notice_images WHERE notice_id=%s', (notice_id,))
                next_ordre = cur.fetchone()[0]

                basename = parts[-1]
                legende = basename.rsplit('.', 1)[0] if '.' in basename else basename

                cur.execute(
                    'INSERT INTO notice_images (notice_id, filename, legende, ordre, original_filename, mime_type, width, height) '
                    'VALUES (%s,%s,%s,%s,%s,%s,%s,%s)',
                    (notice_id, '', legende, next_ordre, basename, f'image/{ext}', w, h)
                )
                image_id = cur.lastrowid

                d = _img_dir(notice_id, image_id)
                full_path = d / 'full' / 'max' / '0'
                full_path.mkdir(parents=True, exist_ok=True)
                _save_original(img, full_path / 'default.jpg')
                thumb_path = d / 'full' / '256,' / '0'
                _generate_thumbnail(img, thumb_path / 'default.jpg')

                stored = f'iiif/{notice_id}/{image_id}/full/max/0/default.jpg'
                cur.execute('UPDATE notice_images SET filename=%s WHERE id=%s', (stored, image_id))
                conn.commit()
                cur.close()

                if notice_id not in results['notices']:
                    results['notices'][notice_id] = 0
                results['notices'][notice_id] += 1
            except Exception as e:
                results['errors'].append({'filename': name, 'error': str(e)})

    total = sum(results['notices'].values())
    return {'imported': total, 'notices': len(results['notices']), 'errors': results['errors']}
