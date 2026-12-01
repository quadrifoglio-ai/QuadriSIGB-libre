"""
SEO du catalogue public : sitemap.xml, robots.txt et prérendu
serveur pour les robots d'indexation (« dynamic rendering »).

- sitemap.xml = index référençant un sitemap statique (accueil, pages CMS,
  expositions, agenda) et des sous-sitemaps de notices paginés (≤ 45 000 URL).
- robots.txt autorise le public, interdit l'admin, pointe vers le sitemap.
- /api/seo/render?path=… renvoie un HTML léger (title, meta description,
  OpenGraph/Twitter, JSON-LD schema.org) indexable, servi aux crawlers par nginx
  (les humains reçoivent la SPA). Ne contient pas le bundle applicatif.

Aucune écriture. Échappement XML/HTML systématique.
"""
from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response, PlainTextResponse
from html import escape
import os
import json

from db import get_db
from services.heure_locale import maintenant

router = APIRouter(tags=["seo"])

NOTICES_PAR_SITEMAP = 45000
PAGES_STATIQUES = ["", "catalogue", "agenda", "bibliotheque", "carte", "contact",
                   "accessibilite", "mentions-legales", "expositions"]


def _base_url(request: Request) -> str:
    base = os.getenv("PUBLIC_BASE_URL", "").rstrip("/")
    if base:
        return base
    # Repli : reconstruire depuis l'en-tête Host (derrière le reverse proxy)
    proto = request.headers.get("x-forwarded-proto", "https")
    host = request.headers.get("x-forwarded-host") or request.headers.get("host", "")
    return f"{proto}://{host}".rstrip("/")


def _param(cur, cle, defaut=""):
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle=%s", (cle,))
    r = cur.fetchone()
    return (r[0] if r and r[0] is not None else defaut)


def _xml(urls: list) -> Response:
    body = ['<?xml version="1.0" encoding="UTF-8"?>',
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u in urls:
        body.append("<url><loc>" + escape(u["loc"]) + "</loc>" +
                    (f"<lastmod>{u['lastmod']}</lastmod>" if u.get("lastmod") else "") +
                    (f"<changefreq>{u['changefreq']}</changefreq>" if u.get("changefreq") else "") +
                    "</url>")
    body.append("</urlset>")
    return Response("\n".join(body), media_type="application/xml")


# ── robots.txt ───────────────────────────────────────────────────────────────
@router.get("/robots.txt", include_in_schema=False)
def robots(request: Request):
    base = _base_url(request)
    txt = ("User-agent: *\n"
           "Allow: /\n"
           "Disallow: /admin\n"
           "Disallow: /api/\n"
           "Disallow: /mon-compte\n"
           f"Sitemap: {base}/sitemap.xml\n")
    return PlainTextResponse(txt)


# ── sitemap index + sous-sitemaps ────────────────────────────────────────────
@router.get("/sitemap.xml", include_in_schema=False)
def sitemap_index(request: Request, conn=Depends(get_db)):
    base = _base_url(request)
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM notices WHERE statut='valide'")
    nb = cur.fetchone()[0]
    cur.close()
    pages = max(1, (nb + NOTICES_PAR_SITEMAP - 1) // NOTICES_PAR_SITEMAP)
    body = ['<?xml version="1.0" encoding="UTF-8"?>',
            '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
            f"<sitemap><loc>{escape(base)}/sitemap-static.xml</loc></sitemap>"]
    for p in range(1, pages + 1):
        body.append(f"<sitemap><loc>{escape(base)}/sitemap-notices-{p}.xml</loc></sitemap>")
    body.append("</sitemapindex>")
    return Response("\n".join(body), media_type="application/xml")


@router.get("/sitemap-static.xml", include_in_schema=False)
def sitemap_static(request: Request, conn=Depends(get_db)):
    base = _base_url(request)
    urls = [{"loc": f"{base}/{p}".rstrip("/"), "changefreq": "weekly"} for p in PAGES_STATIQUES]
    cur = conn.cursor()
    cur.execute("SELECT slug FROM pages_nav WHERE actif=1")
    for (slug,) in cur.fetchall():
        urls.append({"loc": f"{base}/page/{slug}", "changefreq": "monthly"})
    cur.execute("SELECT slug FROM expositions WHERE statut='publie'")
    for (slug,) in cur.fetchall():
        urls.append({"loc": f"{base}/expositions/{slug}", "changefreq": "monthly"})
    cur.execute("SELECT p.slug FROM sites_portail p JOIN sites s ON s.id=p.site_id WHERE s.actif=1")
    for (slug,) in cur.fetchall():
        urls.append({"loc": f"{base}/bibliotheques/{slug}", "changefreq": "monthly"})
    instant = maintenant(conn)
    cur.execute("SELECT slug FROM portail_articles WHERE statut='publie' AND (date_publication IS NULL OR date_publication<=%s) "
                "AND (date_fin IS NULL OR date_fin>=%s)", (instant, instant))
    for (slug,) in cur.fetchall():
        urls.append({"loc": f"{base}/actualites/{slug}", "changefreq": "monthly"})
    cur.execute("SELECT id FROM ac_evenements WHERE statut='publie' AND publier_site=1 AND COALESCE(date_fin, date_debut)>=CURDATE()")
    for (eid,) in cur.fetchall():
        urls.append({"loc": f"{base}/agenda/{eid}", "changefreq": "weekly"})
    cur.close()
    return _xml(urls)


@router.get("/sitemap-notices-{page}.xml", include_in_schema=False)
def sitemap_notices(page: int, request: Request, conn=Depends(get_db)):
    base = _base_url(request)
    offset = (max(1, page) - 1) * NOTICES_PAR_SITEMAP
    cur = conn.cursor()
    cur.execute("SELECT id, DATE(updated_at) FROM notices WHERE statut='valide' ORDER BY id LIMIT %s OFFSET %s",
                (NOTICES_PAR_SITEMAP, offset))
    urls = [{"loc": f"{base}/catalogue/{nid}", "lastmod": str(up) if up else None} for nid, up in cur.fetchall()]
    cur.close()
    return _xml(urls)


# ── Prérendu pour crawlers ───────────────────────────────────────────────────
def _notice_meta(cur, nid: int):
    cur.execute("""SELECT z.code, sz.code, sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id
                   WHERE z.notice_id=%s AND ( (z.code='200' AND sz.code IN ('a','e','f'))
                        OR (z.code='700' AND sz.code IN ('a','b')) OR (z.code='010' AND sz.code='a')
                        OR (z.code IN ('330','520') AND sz.code='a') )""", (nid,))
    d = {"titre": None, "complement": None, "auteur": None, "isbn": None, "resume": None}
    a700 = {"a": None, "b": None}
    for zc, szc, val in cur.fetchall():
        if not val:
            continue
        if zc == "200" and szc == "a" and not d["titre"]: d["titre"] = val
        elif zc == "200" and szc == "e" and not d["complement"]: d["complement"] = val
        elif zc == "200" and szc == "f" and not d["auteur"]: d["auteur"] = val
        elif zc == "700" and szc in a700 and not a700[szc]: a700[szc] = val
        elif zc == "010" and szc == "a" and not d["isbn"]: d["isbn"] = val
        elif zc in ("330", "520") and not d["resume"]: d["resume"] = val
    if a700["a"]:
        d["auteur"] = ", ".join(x for x in (a700["a"], a700["b"]) if x)
    return d


def _html_page(base, canonical, title, description, og_type="website", image=None, jsonld=None, body_html=""):
    head = [
        '<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">',
        f"<title>{escape(title)}</title>",
        f'<meta name="description" content="{escape(description)}">',
        f'<link rel="canonical" href="{escape(canonical)}">',
        f'<meta property="og:title" content="{escape(title)}">',
        f'<meta property="og:description" content="{escape(description)}">',
        f'<meta property="og:type" content="{escape(og_type)}">',
        f'<meta property="og:url" content="{escape(canonical)}">',
        '<meta name="twitter:card" content="summary">',
    ]
    if image:
        head.append(f'<meta property="og:image" content="{escape(image)}">')
    if jsonld:
        head.append('<script type="application/ld+json">' + json.dumps(jsonld, ensure_ascii=False) + "</script>")
    head.append("</head><body>")
    head.append(body_html)
    head.append(f'<p><a href="{escape(canonical)}">{escape(title)}</a></p></body></html>')
    return "\n".join(head)


@router.get("/api/seo/render", include_in_schema=False)
def render_for_crawler(path: str = "/", request: Request = None, conn=Depends(get_db)):
    base = _base_url(request)
    cur = conn.cursor()
    nom = _param(cur, "nom_bibliotheque", "Bibliothèque")
    desc_site = _param(cur, "site_description", f"Catalogue en ligne de {nom}")
    p = (path or "/").split("?")[0].rstrip("/")
    canonical = f"{base}{p or '/'}"

    # Notice
    if p.startswith("/catalogue/") and p[len("/catalogue/"):].isdigit():
        nid = int(p[len("/catalogue/"):])
        cur.execute("SELECT id FROM notices WHERE id=%s AND statut='valide'", (nid,))
        if cur.fetchone():
            m = _notice_meta(cur, nid)
            cur.close()
            titre = m["titre"] or f"Notice {nid}"
            full_title = f"{titre}" + (f" — {m['auteur']}" if m["auteur"] else "") + f" | {nom}"
            description = (m["resume"] or f"{titre}" + (f", {m['auteur']}" if m["auteur"] else "")) [:300]
            jsonld = {"@context": "https://schema.org", "@type": "Book", "name": titre, "url": canonical}
            if m["auteur"]:
                jsonld["author"] = {"@type": "Person", "name": m["auteur"]}
            if m["isbn"]:
                jsonld["isbn"] = m["isbn"]
            image = f"{base}/api/cover/{m['isbn']}" if m["isbn"] else None
            body = f"<h1>{escape(titre)}</h1>"
            if m["auteur"]:
                body += f"<p>{escape(m['auteur'])}</p>"
            if m["resume"]:
                body += f"<p>{escape(m['resume'])}</p>"
            return Response(_html_page(base, canonical, full_title, description, "book", image, jsonld, body),
                            media_type="text/html")

    # Exposition
    if p.startswith("/expositions/"):
        slug = p[len("/expositions/"):]
        cur.execute("SELECT titre, description FROM expositions WHERE slug=%s AND statut='publie'", (slug,))
        r = cur.fetchone()
        if r:
            cur.close()
            titre = r[0] or slug
            description = (r[1] or f"Exposition virtuelle — {nom}")[:300]
            body = f"<h1>{escape(titre)}</h1><p>{escape(description)}</p>"
            return Response(_html_page(base, canonical, f"{titre} | {nom}", description, "article", None, None, body),
                            media_type="text/html")

    # Page d'une bibliothèque du réseau
    if p.startswith("/bibliotheques/"):
        cur.execute("SELECT s.nom, s.ville FROM sites_portail p JOIN sites s ON s.id=p.site_id WHERE p.slug=%s AND s.actif=1",
                    (p[len("/bibliotheques/"):],))
        r = cur.fetchone()
        if r:
            cur.close()
            description = f"{r[0]}" + (f", {r[1]}" if r[1] else "") + f" : horaires, services et actualité. {nom}"
            return Response(_html_page(base, canonical, f"{r[0]} | {nom}", description[:300], "website", None, None,
                                       f"<h1>{escape(r[0])}</h1><p>{escape(description)}</p>"), media_type="text/html")

    # Article du portail
    if p.startswith("/actualites/"):
        instant = maintenant(conn)
        cur.execute("SELECT titre, chapo, image_une_url FROM portail_articles WHERE slug=%s AND statut='publie' "
                    "AND (date_publication IS NULL OR date_publication<=%s) AND (date_fin IS NULL OR date_fin>=%s)",
                    (p[len("/actualites/"):], instant, instant))
        r = cur.fetchone()
        if r:
            cur.close()
            description = (r[1] or desc_site)[:300]
            image = f"{base}{r[2]}" if r[2] and r[2].startswith("/") else r[2]
            return Response(_html_page(base, canonical, f"{r[0]} | {nom}", description, "article", image, None,
                                       f"<h1>{escape(r[0])}</h1><p>{escape(description)}</p>"), media_type="text/html")

    # Page CMS
    if p.startswith("/page/"):
        slug = p[len("/page/"):]
        cur.execute("SELECT titre FROM pages_nav WHERE slug=%s AND actif=1", (slug,))
        r = cur.fetchone()
        if r:
            cur.close()
            titre = r[0] or slug
            body = f"<h1>{escape(titre)}</h1>"
            return Response(_html_page(base, canonical, f"{titre} | {nom}", desc_site, "article", None, None, body),
                            media_type="text/html")

    # Accueil / générique
    cur.close()
    jsonld = {"@context": "https://schema.org", "@type": "Library", "name": nom, "url": base}
    body = f"<h1>{escape(nom)}</h1><p>{escape(desc_site)}</p>"
    return Response(_html_page(base, canonical, nom, desc_site, "website", None, jsonld, body),
                    media_type="text/html")
