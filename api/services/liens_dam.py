"""
Gestion des liens 856 (ressource électronique) du DAM.

- ensure_856 : renseigne automatiquement la zone UNIMARC 856$u à l'upload d'un
  fichier, pour la portabilité vers les exports (OAI DC, EAD3, MARC).
- verifier_liens : vérifie l'intégrité de tous les liens 856 (fichiers internes
  présents sur disque, URL externes joignables) et journalise les liens cassés.
"""
import os
import logging

from services import sortie_http

logger = logging.getLogger("liens_dam")

IMAGES_DIR = "/app/uploads/notice_images"


def ensure_856(conn, notice_id: int, url: str):
    """Ajoute une zone 856$u sur la notice si cette URL n'y figure pas déjà."""
    cur = conn.cursor()
    # déjà présent ?
    cur.execute(
        """SELECT 1 FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id
           WHERE z.notice_id=%s AND z.code='856' AND sz.code='u' AND sz.valeur=%s LIMIT 1""",
        (notice_id, url),
    )
    if cur.fetchone():
        cur.close()
        return
    cur.execute("SELECT COALESCE(MAX(position),0)+1 FROM zones WHERE notice_id=%s", (notice_id,))
    pos = cur.fetchone()[0]
    cur.execute(
        "INSERT INTO zones (notice_id, code, ind1, ind2, position) VALUES (%s,'856','4',' ',%s)",
        (notice_id, pos),
    )
    zid = cur.lastrowid
    cur.execute("INSERT INTO sous_zones (zone_id, code, valeur, position) VALUES (%s,'u',%s,0)", (zid, url[:500]))
    conn.commit()
    cur.close()


def _lien_ok(url: str) -> tuple[bool, int | None]:
    """Vérifie un lien : fichier interne présent, ou URL externe joignable (HEAD)."""
    if url.startswith("/api/public/notices/") and "/images/" in url:
        # /api/public/notices/{nid}/images/{fname}
        try:
            parts = url.split("/")
            nid = parts[4]; fname = parts[-1]
            return (os.path.isfile(os.path.join(IMAGES_DIR, nid, fname)), None)
        except Exception:
            return (False, None)
    if url.startswith("http://") or url.startswith("https://"):
        # Un lien vient d'une notice, donc d'un agent : il ne doit jamais ramener le serveur
        # sur une machine interne. Refusé, il compte comme injoignable.
        try:
            r = sortie_http.demander("HEAD", url, schemas=("http", "https"), delai=15, plafond=1024,
                                     entetes={"User-Agent": "QuadriSIGB-linkcheck/1.0"})
            return (200 <= r.statut < 400, r.statut)
        except Exception:
            return (False, None)
    # URL relative interne non servie / inconnue → considérée à vérifier manuellement
    return (True, None)


def verifier_liens(conn) -> dict:
    """Vérifie tous les liens 856 du catalogue et journalise les cassés. Idempotent."""
    cur = conn.cursor()
    cur.execute("""
        SELECT z.notice_id, sz.valeur
        FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id
        WHERE z.code='856' AND sz.code='u' AND sz.valeur IS NOT NULL AND sz.valeur<>''
    """)
    liens = cur.fetchall()
    cur.execute("DELETE FROM liens_856_verif")
    casses = 0
    for notice_id, url in liens:
        ok, code = _lien_ok(url)
        if not ok:
            casses += 1
            cur.execute(
                "INSERT INTO liens_856_verif (notice_id, url, http_code, checked_at) VALUES (%s,%s,%s,NOW())",
                (notice_id, url[:500], code),
            )
    conn.commit()
    cur.close()
    logger.info(f"[liens_dam] {len(liens)} liens 856 vérifiés, {casses} cassés")
    return {"verifies": len(liens), "casses": casses}
