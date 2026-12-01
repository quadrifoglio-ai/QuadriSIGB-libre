"""
Lecteur de flux RSS/Atom externes (flux entrants).

Récupère et parse des flux d'actualité externes (site de la collectivité,
partenaires culturels, réseaux documentaires…) pour affichage en encarts
dynamiques sur le portail public.
Parsing stdlib (xml.etree), cache mémoire court pour ne pas surcharger les
sources à chaque affichage de page.
"""
import time
import logging
import urllib.request
import xml.etree.ElementTree as ET

logger = logging.getLogger("rss_reader")

_CACHE: dict[str, tuple[float, list]] = {}
_TTL = 900  # 15 minutes


def _local(tag: str) -> str:
    return tag.split("}")[-1] if "}" in tag else tag


def _text(el) -> str:
    return (el.text or "").strip() if el is not None else ""


def _find_child(parent, name: str):
    for c in list(parent):
        if _local(c.tag) == name:
            return c
    return None


def _parse(raw: bytes) -> list[dict]:
    """Parse un flux RSS 2.0 ou Atom en liste d'items normalisés."""
    root = ET.fromstring(raw)
    items: list[dict] = []

    # RSS 2.0 : channel/item
    for el in root.iter():
        lname = _local(el.tag)
        if lname == "item":  # RSS
            title = _text(_find_child(el, "title"))
            link_el = _find_child(el, "link")
            link = _text(link_el)
            desc = _text(_find_child(el, "description"))
            date = _text(_find_child(el, "pubDate")) or _text(_find_child(el, "date"))
            if title:
                items.append({"title": title, "link": link, "summary": desc, "date": date})
        elif lname == "entry":  # Atom
            title = _text(_find_child(el, "title"))
            link = ""
            for c in list(el):
                if _local(c.tag) == "link":
                    link = c.get("href", "") or link
            summary = _text(_find_child(el, "summary")) or _text(_find_child(el, "content"))
            date = _text(_find_child(el, "updated")) or _text(_find_child(el, "published"))
            if title:
                items.append({"title": title, "link": link, "summary": summary, "date": date})
    return items


def fetch_feed(url: str, limit: int = 5) -> list[dict]:
    """Retourne les `limit` derniers items d'un flux, avec cache mémoire (TTL 15 min)."""
    now = time.time()
    cached = _CACHE.get(url)
    if cached and now - cached[0] < _TTL:
        return cached[1][:limit]
    try:
        from services import sortie_http
        reponse = sortie_http.demander("GET", url, schemas=("http", "https"), delai=15,
                                       entetes={"User-Agent": "QuadriSIGB-RSS/1.0"})
        if reponse.statut != 200:
            raise ValueError(f"le flux répond {reponse.statut}")
        raw = reponse.contenu
        items = _parse(raw)
    except Exception as e:
        logger.warning(f"[rss_reader] échec flux {url}: {e}")
        # On renvoie le cache périmé s'il existe, sinon vide.
        return cached[1][:limit] if cached else []
    _CACHE[url] = (now, items)
    return items[:limit]
