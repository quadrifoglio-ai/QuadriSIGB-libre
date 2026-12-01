"""
Enrichissement externe du catalogue public.

Récupère des CONTENUS externes pour enrichir l'affichage public d'une notice :
- biographie d'auteur (Wikipédia, API REST summary) ;
- résumé / quatrième de couverture (Google Books, par ISBN) ;
- bande-annonce / média (oEmbed YouTube / Dailymotion / Vimeo, à partir des
  URL vidéo présentes dans les zones 856 de la notice).

Chaque source est activable/désactivable indépendamment (paramètres globaux) :
une bibliothèque qui ne veut pas dépendre d'un service tiers l'éteint sans
toucher au reste de l'affichage. Les résultats sont mis en cache (table
enrichissement_cache) pour ne pas solliciter les services externes à chaque
consultation d'une notice.

Les fonctions `parse_*` et `detect_video` sont pures (sans réseau) → testables.
"""
import json
import re
import urllib.request
import urllib.parse

_UA = "QuadriSIGB/1.0 (+https://quadrifoglio.ai)"
_TIMEOUT = 6


def _http_json(url: str, timeout: int = _TIMEOUT):
    """GET JSON, renvoie dict/list ou None en cas d'échec (silencieux)."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": _UA, "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except Exception:
        return None


# ── Wikipédia : biographie d'auteur ──────────────────────────────────────────
def parse_wikipedia(data: dict):
    """Transforme une réponse REST summary Wikipédia en dict bio, ou None."""
    if not isinstance(data, dict):
        return None
    if data.get("type") == "disambiguation":
        return None
    extract = (data.get("extract") or "").strip()
    if not extract:
        return None
    return {
        "extrait": extract,
        "url": (data.get("content_urls", {}).get("desktop", {}) or {}).get("page"),
        "vignette": (data.get("thumbnail", {}) or {}).get("source"),
        "source": "Wikipédia",
    }


def wikipedia_bio(nom_auteur: str, lang: str = "fr"):
    if not nom_auteur:
        return None
    # Nom UNIMARC "Nom, Prénom" → "Prénom Nom" pour la recherche
    nom = nom_auteur.strip().rstrip(".")
    if "," in nom:
        a, b = nom.split(",", 1)
        nom = f"{b.strip()} {a.strip()}".strip()
    title = urllib.parse.quote(nom.replace(" ", "_"))
    data = _http_json(f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{title}")
    return parse_wikipedia(data)


# ── Google Books : résumé par ISBN ───────────────────────────────────────────
def parse_google_books(data: dict):
    if not isinstance(data, dict):
        return None
    items = data.get("items") or []
    if not items:
        return None
    info = items[0].get("volumeInfo", {}) or {}
    desc = (info.get("description") or "").strip()
    if not desc:
        return None
    return {"texte": desc, "source": "Google Books"}


def google_books_resume(isbn: str):
    clean = "".join(c for c in (isbn or "") if c.isdigit() or c in "Xx")
    if len(clean) < 10:
        return None
    data = _http_json(f"https://www.googleapis.com/books/v1/volumes?q=isbn:{clean}&country=FR")
    return parse_google_books(data)


# ── oEmbed : bande-annonce / média vidéo ─────────────────────────────────────
_VIDEO_PATTERNS = [
    ("youtube", re.compile(r"(?:youtube\.com/watch\?v=|youtu\.be/|youtube\.com/embed/)([\w-]{6,})"),
     "https://www.youtube.com/embed/{id}", "https://www.youtube.com/oembed?format=json&url={url}"),
    ("dailymotion", re.compile(r"dailymotion\.com/(?:video/|embed/video/)([\w]+)"),
     "https://www.dailymotion.com/embed/video/{id}", "https://www.dailymotion.com/services/oembed?format=json&url={url}"),
    ("vimeo", re.compile(r"vimeo\.com/(?:video/)?(\d+)"),
     "https://player.vimeo.com/video/{id}", "https://vimeo.com/api/oembed.json?url={url}"),
]


def detect_video(url: str):
    """URL → (provider, video_id, embed_url, oembed_endpoint) ou None. Pur."""
    if not url:
        return None
    for provider, pat, embed_tpl, oembed_tpl in _VIDEO_PATTERNS:
        m = pat.search(url)
        if m:
            vid = m.group(1)
            return {
                "provider": provider,
                "id": vid,
                "embed_url": embed_tpl.format(id=vid),
                "oembed": oembed_tpl.format(url=urllib.parse.quote(url, safe="")),
            }
    return None


def video_media(url: str):
    """Construit un média vidéo embarquable (embed_url sûr + titre/vignette best-effort)."""
    d = detect_video(url)
    if not d:
        return None
    media = {"provider": d["provider"], "embed_url": d["embed_url"], "titre": None, "vignette": None, "source": "URL notice (zone 856)"}
    meta = _http_json(d["oembed"])
    if isinstance(meta, dict):
        media["titre"] = meta.get("title")
        media["vignette"] = meta.get("thumbnail_url")
    return media
