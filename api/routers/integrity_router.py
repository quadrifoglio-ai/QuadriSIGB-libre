"""
Contrôle d'intégrité UNIMARC.

Compare les notices à la grille de catalogage de leur type_doc (zones/sous-zones
obligatoires) et applique des règles UNIMARC génériques (ISBN, titre, zones non
répétables) + détection de doublons. Lecture seule (ne corrige rien).
"""
from fastapi import APIRouter, Depends, Query, HTTPException
from typing import Optional

from db import get_db
from auth import require_module_admin
from services.integrity import verifier_notice

router = APIRouter(prefix="/api/notices", tags=["integrite"])


def _grille_pour_type(cur, type_doc: str) -> dict:
    """Construit {zone_code: {obligatoire, sous_zones:{sz:oblig}}} pour la grille par défaut du type_doc."""
    cur.execute("SELECT id FROM grilles WHERE type_doc=%s ORDER BY is_default DESC, id LIMIT 1", (type_doc,))
    g = cur.fetchone()
    if not g:
        return {}
    gid = g["id"]
    cur.execute("SELECT id, code, obligatoire FROM grille_zones WHERE grille_id=%s", (gid,))
    zrows = cur.fetchall()
    grille, zid_to_code = {}, {}
    for z in zrows:
        grille[z["code"]] = {"obligatoire": bool(z["obligatoire"]), "sous_zones": {}}
        zid_to_code[z["id"]] = z["code"]
    if zid_to_code:
        ph = ",".join(["%s"] * len(zid_to_code))
        cur.execute(f"SELECT grille_zone_id, code, obligatoire FROM grille_sous_zones WHERE grille_zone_id IN ({ph})",
                    list(zid_to_code.keys()))
        for sz in cur.fetchall():
            zc = zid_to_code.get(sz["grille_zone_id"])
            if zc:
                grille[zc]["sous_zones"][sz["code"]] = bool(sz["obligatoire"])
    return grille


def _zones_for_notices(cur, ids: list) -> dict:
    """{notice_id: [{code, sous_zones:[{code,valeur}]}]} chargé en 2 requêtes."""
    if not ids:
        return {}
    ph = ",".join(["%s"] * len(ids))
    cur.execute(f"SELECT id, notice_id, code FROM zones WHERE notice_id IN ({ph}) ORDER BY notice_id, position", ids)
    zrows = cur.fetchall()
    by_notice, zone_index = {}, {}
    for z in zrows:
        zd = {"code": z["code"], "sous_zones": []}
        by_notice.setdefault(z["notice_id"], []).append(zd)
        zone_index[z["id"]] = zd
    if zone_index:
        zph = ",".join(["%s"] * len(zone_index))
        cur.execute(f"SELECT zone_id, code, valeur FROM sous_zones WHERE zone_id IN ({zph}) ORDER BY position",
                    list(zone_index.keys()))
        for sz in cur.fetchall():
            z = zone_index.get(sz["zone_id"])
            if z is not None:
                z["sous_zones"].append({"code": sz["code"], "valeur": sz["valeur"]})
    return by_notice


def _titre(zones: list) -> str:
    for z in zones:
        if z["code"] == "200":
            for sz in z["sous_zones"]:
                if sz["code"] == "a" and sz["valeur"]:
                    return sz["valeur"]
    return "[sans titre]"


@router.get("/{notice_id}/integrity", summary="Contrôle d'intégrité d'une notice")
def check_one(notice_id: int, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, type_doc FROM notices WHERE id=%s", (notice_id,))
    n = cur.fetchone()
    if not n:
        cur.close(); raise HTTPException(404, "Notice introuvable")
    zones = _zones_for_notices(cur, [notice_id]).get(notice_id, [])
    grille = _grille_pour_type(cur, n["type_doc"])
    cur.close()
    problemes = verifier_notice(zones, grille)
    return {"notice_id": notice_id, "titre": _titre(zones), "type_doc": n["type_doc"],
            "ok": len(problemes) == 0, "problemes": problemes}


@router.get("/integrity", summary="Rapport de contrôle d'intégrité (lot)",
            description="Contrôle un lot de notices (filtrable par type_doc/statut, plafonné). "
                        "Le contrôle exhaustif de gros volumes relève du rapport programmé.")
def check_report(type_doc: Optional[str] = None,
                 statut: str = "valide",
                 limit: int = Query(1000, le=5000),
                 conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor(dictionary=True)
    where = ["statut=%s"]
    args = [statut]
    if type_doc:
        where.append("type_doc=%s")
        args.append(type_doc)
    cur.execute(f"SELECT id, type_doc FROM notices WHERE {' AND '.join(where)} ORDER BY id LIMIT %s",
                args + [limit])
    notices = cur.fetchall()
    ids = [n["id"] for n in notices]
    zones_map = _zones_for_notices(cur, ids)
    grille_cache = {}
    detail, par_code = [], {}
    for n in notices:
        td = n["type_doc"]
        if td not in grille_cache:
            grille_cache[td] = _grille_pour_type(cur, td)
        zones = zones_map.get(n["id"], [])
        problemes = verifier_notice(zones, grille_cache[td])
        if problemes:
            detail.append({"notice_id": n["id"], "titre": _titre(zones), "type_doc": td, "problemes": problemes})
            for p in problemes:
                par_code[p["code"]] = par_code.get(p["code"], 0) + 1

    # Doublons d'ISBN (global, sur les notices valides) — borné
    cur.execute("""
        SELECT sz.valeur AS isbn, COUNT(DISTINCT z.notice_id) AS n,
               GROUP_CONCAT(DISTINCT z.notice_id ORDER BY z.notice_id SEPARATOR ',') AS ids
        FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id
        JOIN notices nt ON nt.id=z.notice_id AND nt.statut='valide'
        WHERE z.code='010' AND sz.code='a' AND sz.valeur IS NOT NULL AND sz.valeur<>''
        GROUP BY sz.valeur HAVING n > 1 LIMIT 200
    """)
    doublons = [{"isbn": r["isbn"], "notice_ids": [int(x) for x in r["ids"].split(",")][:20], "nb": r["n"]}
                for r in cur.fetchall()]
    cur.close()

    return {
        "scanned": len(notices),
        "limite_atteinte": len(notices) >= limit,
        "notices_avec_probleme": len(detail),
        "par_code": par_code,
        "doublons_isbn": doublons,
        "detail": detail[:500],
    }
