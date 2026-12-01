"""
Router couvertures livres : image locale > Electre > Open Library > Google Books.
Cache mémoire simple (TTL 24h) pour éviter de reconsommer le quota.
"""
import os, time, urllib.request, urllib.parse
from collections import OrderedDict
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from fastapi.responses import Response
from auth import get_current_user
from db import get_db

router = APIRouter(prefix="/api/cover", tags=["cover"])

COVERS_DIR = "/app/uploads/covers"
os.makedirs(COVERS_DIR, exist_ok=True)

# Cache : isbn → (bytes_or_None, timestamp)
# Borné en nombre d'entrées : on stocke des images entières (20-100 Ko) et la route
# est publique, donc un cache non borné finit par retenir tout le catalogue en RAM.
_cache: "OrderedDict[str, tuple]" = OrderedDict()
_TTL = 86400  # 24h
_CACHE_MAX = 512


def _cache_put(key: str, value: tuple) -> None:
    now = time.time()
    for k in [k for k, (_, ts) in _cache.items() if now - ts >= _TTL]:
        del _cache[k]
    _cache[key] = value
    _cache.move_to_end(key)
    while len(_cache) > _CACHE_MAX:
        _cache.popitem(last=False)

GOOGLE_BOOKS_KEY = os.getenv("GOOGLE_BOOKS_KEY", "")

# Config Electre (chargée au premier appel)
_electre_cfg: dict | None = None
def _get_electre_cfg():
    global _electre_cfg
    if _electre_cfg is not None:
        return _electre_cfg
    try:
        # Réutilise le pool de connexions de l'application plutôt qu'une
        # connexion ad hoc avec des identifiants par défaut (« changeme »).
        from db import get_db_connection
        conn = get_db_connection()
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT cle, valeur FROM parametres_globaux WHERE cle IN ('electre_url','electre_key','demo_mode')")
        _electre_cfg = {r["cle"]: r["valeur"] for r in cur.fetchall()}
        cur.close()
        conn.close()
    except Exception:
        _electre_cfg = {}
    return _electre_cfg

PLACEHOLDER_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00"
    b"\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
)


def _clean_isbn(isbn: str) -> str | None:
    clean = "".join(c for c in isbn if c.isdigit())
    return clean if len(clean) in (10, 13) else None


def _try_electre(isbn: str) -> bytes | None:
    """Couverture via Electre (nécessite abonnement + clé API)."""
    cfg = _get_electre_cfg()
    url = cfg.get("electre_url", "").rstrip("/")
    key = cfg.get("electre_key", "")
    if not url or not key:
        return None
    try:
        req = urllib.request.urlopen(
            urllib.request.Request(
                f"{url}/couvertures/{isbn}",
                headers={"Authorization": f"Bearer {key}", "Accept": "image/jpeg"},
            ),
            timeout=5,
        )
        data = req.read()
        return data if len(data) > 500 else None
    except Exception:
        return None


def _isbn13_to_10(isbn13: str) -> str | None:
    """Convertit un ISBN-13 en ISBN-10 (nécessaire pour certaines sources)."""
    if len(isbn13) != 13 or not isbn13.startswith("978"):
        return None
    body = isbn13[3:12]
    total = sum(int(d) * (10 - i) for i, d in enumerate(body))
    check = (11 - total % 11) % 11
    return body + ("X" if check == 10 else str(check))


def _try_amazon(isbn: str) -> bytes | None:
    """Couverture via Amazon (démo uniquement — désactiver en production)."""
    isbn10 = _isbn13_to_10(isbn) if len(isbn) == 13 else isbn
    if not isbn10:
        return None
    try:
        req = urllib.request.urlopen(
            urllib.request.Request(
                f"https://images-na.ssl-images-amazon.com/images/P/{isbn10}.01._SCLZZZZZZZ_.jpg",
                headers={"User-Agent": "Mozilla/5.0"},
            ),
            timeout=5,
        )
        data = req.read()
        # Amazon retourne une image 1x1 GIF (43 bytes) si pas de couverture
        return data if len(data) > 1000 else None
    except Exception:
        return None


def _try_open_library(isbn: str) -> bytes | None:
    url = f"https://covers.openlibrary.org/b/isbn/{isbn}-M.jpg"
    try:
        req = urllib.request.urlopen(url, timeout=5)
        data = req.read()
        # Open Library renvoie une image 1×1 (43 bytes) si pas de couverture
        return data if len(data) > 500 else None
    except Exception:
        return None


def _try_google_books(isbn: str) -> bytes | None:
    params = {"q": f"isbn:{isbn}", "fields": "items/volumeInfo/imageLinks"}
    if GOOGLE_BOOKS_KEY:
        params["key"] = GOOGLE_BOOKS_KEY
    url = "https://www.googleapis.com/books/v1/volumes?" + urllib.parse.urlencode(params)
    try:
        import json
        req = urllib.request.urlopen(url, timeout=5)
        data = json.loads(req.read())
        items = data.get("items", [])
        if not items:
            return None
        links = items[0].get("volumeInfo", {}).get("imageLinks", {})
        img_url = links.get("thumbnail") or links.get("smallThumbnail")
        if not img_url:
            return None
        # Remplacer http par https et zoom=1 par zoom=2 pour meilleure qualité
        img_url = img_url.replace("http://", "https://")
        img_req = urllib.request.urlopen(urllib.request.Request(img_url, headers={"User-Agent": "Mozilla/5.0"}), timeout=5)
        img_data = img_req.read()
        return img_data if len(img_data) > 500 else None
    except Exception:
        return None


def _get_local_cover(notice_id: str) -> tuple[bytes, str] | None:
    """Cherche une couverture locale uploadée pour cette notice."""
    for ext in ("jpg", "jpeg", "png", "webp"):
        path = os.path.join(COVERS_DIR, f"{notice_id}.{ext}")
        if os.path.isfile(path):
            with open(path, "rb") as f:
                data = f.read()
            ctype = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp"}[ext]
            return data, ctype
    return None


@router.get("/notice/{notice_id}")
def get_cover_by_notice(notice_id: int):
    """Couverture locale par notice_id (priorité sur ISBN)."""
    local = _get_local_cover(str(notice_id))
    if local:
        return Response(content=local[0], media_type=local[1],
                        headers={"Cache-Control": "public, max-age=3600"})
    # Sans couverture déposée, la notice passe par son ISBN, comme dans le reste du
    # catalogue : le carrousel du site public n'appelle que cette route.
    isbn = _isbn_de_la_notice(notice_id)
    if isbn:
        return get_cover(isbn)
    return Response(content=PLACEHOLDER_PNG, media_type="image/png")


def _isbn_de_la_notice(notice_id: int) -> str | None:
    """Premier ISBN (zone 010 $a) de la notice, ou None."""
    try:
        from db import get_db_connection
        conn = get_db_connection()
        try:
            cur = conn.cursor()
            cur.execute("""SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id = z.id
                           WHERE z.notice_id = %s AND z.code = '010' AND sz.code = 'a'
                           ORDER BY z.id, sz.id LIMIT 1""", (notice_id,))
            ligne = cur.fetchone()
            cur.close()
        finally:
            conn.close()
        return ligne[0] if ligne and ligne[0] else None
    except Exception:
        return None


@router.post("/notice/{notice_id}")
async def upload_cover(notice_id: int, file: UploadFile = File(...), user=Depends(get_current_user)):
    """Upload une couverture locale pour une notice."""
    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(400, "Le fichier doit être une image (JPEG, PNG, WebP)")

    # Déterminer l'extension
    ext_map = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
    ext = ext_map.get(file.content_type, "jpg")

    # Supprimer les anciennes couvertures pour cette notice
    for old_ext in ("jpg", "jpeg", "png", "webp"):
        old_path = os.path.join(COVERS_DIR, f"{notice_id}.{old_ext}")
        if os.path.isfile(old_path):
            os.remove(old_path)

    # Sauvegarder
    content = await file.read()
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(400, "Image trop volumineuse (max 5 Mo)")

    path = os.path.join(COVERS_DIR, f"{notice_id}.{ext}")
    with open(path, "wb") as f:
        f.write(content)

    return {"ok": True, "path": f"/api/cover/notice/{notice_id}"}


@router.delete("/notice/{notice_id}")
def delete_cover(notice_id: int, user=Depends(get_current_user)):
    """Supprime la couverture locale d'une notice."""
    deleted = False
    for ext in ("jpg", "jpeg", "png", "webp"):
        path = os.path.join(COVERS_DIR, f"{notice_id}.{ext}")
        if os.path.isfile(path):
            os.remove(path)
            deleted = True
    if not deleted:
        raise HTTPException(404, "Aucune couverture locale pour cette notice")
    return {"ok": True}


@router.get("/{isbn}")
def get_cover(isbn: str):
    clean = _clean_isbn(isbn)
    if not clean:
        return Response(content=PLACEHOLDER_PNG, media_type="image/png")

    now = time.time()
    cached = _cache.get(clean)
    if cached and now - cached[1] < _TTL:
        img = cached[0]
    else:
        img = _try_electre(clean) or _try_open_library(clean) or _try_google_books(clean)
        if not img:
            cfg = _get_electre_cfg()  # réutilise le cache config
            if cfg.get("demo_mode") == "1":
                img = _try_amazon(clean)
        _cache_put(clean, (img, now))

    if img:
        # Détecter le format
        ctype = "image/jpeg" if img[:2] == b"\xff\xd8" else "image/png"
        return Response(content=img, media_type=ctype,
                        headers={"Cache-Control": "public, max-age=86400"})
    return Response(content=PLACEHOLDER_PNG, media_type="image/png",
                    headers={"Cache-Control": "public, max-age=3600"})
