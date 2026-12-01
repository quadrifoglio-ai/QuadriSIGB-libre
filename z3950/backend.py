"""
Backend du serveur Z39.50 : traduit une requête RPN (Bib-1) en recherche SQL
sur le catalogue QuadriSIGB, et sérialise les notices dans la syntaxe demandée
(UNIMARC/USMARC ISO 2709, MARCXML, SUTRS).
"""
from __future__ import annotations
import apdu

# Bib-1 « use » attribute → (zone, sous-zone) ciblée ; None = plein texte toutes zones
USE_ATTR = {
    4: ("200", "a"),     # title
    1003: ("700", "a"),  # author
    1004: ("700", "a"),  # author-name personal
    1: ("700", "a"),     # personal name
    7: ("010", "a"),     # ISBN
    8: ("011", "a"),     # ISSN
    21: ("606", "a"),    # subject
    1016: None,          # any / keyword
    1018: ("210", "c"),  # publisher
    31: ("210", "d"),    # date of publication
    12: None,            # local number → traité comme id si numérique
}


def _ids_for_term(conn, use, term):
    """Renvoie l'ensemble des id de notices correspondant à un terme."""
    term = (term or "").strip()
    if not term:
        return set()
    like = f"%{term}%"
    cur = conn.cursor()
    target = USE_ATTR.get(use, None)
    if use == 12 and term.isdigit():  # local number → id direct
        cur.execute("SELECT id FROM notices WHERE id=%s AND statut!='supprime'", (int(term),))
    elif target:
        zone, sz = target
        cur.execute(
            """SELECT DISTINCT n.id FROM notices n
               JOIN zones z ON z.notice_id=n.id AND z.code=%s
               JOIN sous_zones sz ON sz.zone_id=z.id AND sz.code=%s
               WHERE sz.valeur LIKE %s AND n.statut!='supprime' LIMIT 2000""",
            (zone, sz, like))
    else:  # plein texte toutes sous-zones
        cur.execute(
            """SELECT DISTINCT n.id FROM notices n
               JOIN zones z ON z.notice_id=n.id
               JOIN sous_zones sz ON sz.zone_id=z.id
               WHERE sz.valeur LIKE %s AND n.statut!='supprime' LIMIT 2000""",
            (like,))
    ids = {r[0] for r in cur.fetchall()}
    cur.close()
    return ids


def search(conn, rpn: dict) -> list[int]:
    """Évalue l'arbre RPN → liste triée d'id de notices."""
    def ev(node) -> set:
        if not node:
            return set()
        if node.get("type") == "term":
            return _ids_for_term(conn, node.get("use"), node.get("term"))
        op = node.get("op")
        l, r = ev(node.get("left")), ev(node.get("right"))
        if op == "or":
            return l | r
        if op == "and-not":
            return l - r
        return l & r  # and
    return sorted(ev(rpn))


def load_zones(conn, notice_ids: list[int]) -> dict:
    """Charge les zones/sous-zones + type_doc pour une liste d'id."""
    if not notice_ids:
        return {}
    out = {}
    cur = conn.cursor()
    fmt = ",".join(["%s"] * len(notice_ids))
    cur.execute(f"SELECT id, type_doc FROM notices WHERE id IN ({fmt})", notice_ids)
    for nid, td in cur.fetchall():
        out[nid] = {"type_doc": td, "zones": []}
    cur.execute(f"""SELECT z.notice_id, z.code, z.ind1, z.ind2, z.id, z.position
                    FROM zones z WHERE z.notice_id IN ({fmt}) ORDER BY z.notice_id, z.position""",
                notice_ids)
    zrows = cur.fetchall()
    zmap = {}
    for nid, code, ind1, ind2, zid, pos in zrows:
        z = {"code": code, "ind1": ind1 or " ", "ind2": ind2 or " ", "sous_zones": []}
        out.setdefault(nid, {"type_doc": "", "zones": []})["zones"].append(z)
        zmap[zid] = z
    if zmap:
        zfmt = ",".join(["%s"] * len(zmap))
        cur.execute(f"""SELECT zone_id, code, valeur FROM sous_zones
                        WHERE zone_id IN ({zfmt}) ORDER BY position""", list(zmap.keys()))
        for zid, code, val in cur.fetchall():
            zmap[zid]["sous_zones"].append({"code": code, "valeur": val or ""})
    cur.close()
    return out


# ── Sérialisation ─────────────────────────────────────────────────────────────

_FT = b"\x1e"   # field terminator
_RT = b"\x1d"   # record terminator
_SF = b"\x1f"   # subfield delimiter


def to_iso2709(rec: dict) -> bytes:
    """Construit un enregistrement ISO 2709 (UNIMARC) à partir des zones."""
    dir_entries = bytearray()
    data = bytearray()
    # zones de contrôle (00X) = valeur directe de la 1re sous-zone ; data fields = indicateurs+sous-zones
    for z in rec.get("zones", []):
        code = (z["code"] or "").ljust(3)[:3]
        if code.startswith("00"):
            val = (z["sous_zones"][0]["valeur"] if z["sous_zones"] else "").encode("utf-8")
            field = val + _FT
        else:
            field = (f"{z.get('ind1',' ')}{z.get('ind2',' ')}").encode("utf-8")
            for sz in z["sous_zones"]:
                field += _SF + (sz["code"] or "").encode("utf-8") + (sz["valeur"] or "").encode("utf-8")
            field += _FT
        start = len(data)
        data += field
        dir_entries += f"{code}{len(field):04d}{start:05d}".encode("utf-8")
    dir_entries += _FT
    base_address = 24 + len(dir_entries)
    total = base_address + len(data) + 1  # +1 pour RT
    leader = (f"{total:05d}"
              "nam a22"
              f"{base_address:05d}"
              "450 ")
    leader = (leader + " " * 24)[:24]
    return leader.encode("utf-8") + bytes(dir_entries) + bytes(data) + _RT


def _xml_escape(s: str) -> str:
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def to_marcxml(rec: dict) -> bytes:
    out = ['<record xmlns="http://www.loc.gov/MARC21/slim">']
    out.append("<leader>00000nam a2200000 450 </leader>")
    for z in rec.get("zones", []):
        code = z["code"]
        if code.startswith("00"):
            val = z["sous_zones"][0]["valeur"] if z["sous_zones"] else ""
            out.append(f'<controlfield tag="{code}">{_xml_escape(val)}</controlfield>')
        else:
            out.append(f'<datafield tag="{code}" ind1="{_xml_escape(z.get("ind1"," "))}" ind2="{_xml_escape(z.get("ind2"," "))}">')
            for sz in z["sous_zones"]:
                out.append(f'<subfield code="{_xml_escape(sz["code"])}">{_xml_escape(sz["valeur"])}</subfield>')
            out.append("</datafield>")
    out.append("</record>")
    return "".join(out).encode("utf-8")


def to_sutrs(rec: dict) -> bytes:
    lines = []
    for z in rec.get("zones", []):
        if z["code"].startswith("00"):
            v = z["sous_zones"][0]["valeur"] if z["sous_zones"] else ""
            lines.append(f"{z['code']}  {v}")
        else:
            parts = " ".join(f"${sz['code']}{sz['valeur']}" for sz in z["sous_zones"])
            lines.append(f"{z['code']} {z.get('ind1',' ')}{z.get('ind2',' ')} {parts}")
    return "\n".join(lines).encode("utf-8")


def serialize(rec: dict, preferred_oid):
    """Renvoie (oid_syntaxe, octets) selon la syntaxe demandée (défaut UNIMARC ISO 2709)."""
    if preferred_oid == apdu.OID_SUTRS:
        return apdu.OID_SUTRS, to_sutrs(rec)
    if preferred_oid == apdu.OID_XML:
        return apdu.OID_XML, to_marcxml(rec)
    if preferred_oid == apdu.OID_USMARC:
        return apdu.OID_UNIMARC, to_iso2709(rec)
    return apdu.OID_UNIMARC, to_iso2709(rec)
