"""
Export EAD3 (Encoded Archival Description, v3) depuis les notices UNIMARC.

Cible : interopérabilité avec les outils d'archivistique (PIAAF, Mnesys,
Goobi-Viewer, ATOM, FranceArchives, etc.) — notamment pour les fonds
patrimoniaux décrits dans QuadriSIGB.

Standard : EAD3, schéma officiel http://ead3.archivists.org/schema/
(SAA / Society of American Archivists, 2015) — successeur de EAD 2002.

Mapping UNIMARC → EAD3 :
    200$a       → <unittitle>
    001 / cote  → <unitid>
    100 (pos. 9-12, 13-16) ou 210$d → <unitdate>
    700 / 701   → <origination><persname>
    710         → <origination><corpname>
    215$a + $c  → <physdesc>
    101$a       → <langmaterial><language langcode="...">
    330$a       → <scopecontent><p>
    600         → <controlaccess><persname>
    606         → <controlaccess><subject>
    607         → <controlaccess><geogname>
    610         → <controlaccess><subject> (mots-clés libres)
    856$u       → <dao href="..."/>  (lien vers la ressource numérique IIIF/DAM)
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Iterable

from lxml import etree

EAD3_NS = "http://ead3.archivists.org/schema/"
XLINK_NS = "http://www.w3.org/1999/xlink"
NSMAP = {None: EAD3_NS, "xlink": XLINK_NS}

# Mapping ISO 639-1/2 + locuteurs courants → ISO 639-2/B (3 lettres, EAD3)
_LANG_MAP = {
    "fr": "fre", "fra": "fre", "fre": "fre",
    "en": "eng", "eng": "eng",
    "de": "ger", "deu": "ger", "ger": "ger",
    "es": "spa", "spa": "spa",
    "it": "ita", "ita": "ita",
    "la": "lat", "lat": "lat",
    "nl": "dut", "dut": "dut",
    "pt": "por", "por": "por",
}


# ── Helpers extraction UNIMARC ───────────────────────────────────────────────


def _zones_by_code(notice: dict, code: str) -> list[dict]:
    return [z for z in (notice.get("zones") or []) if z.get("code") == code]


def _sz_value(zone: dict, sz_code: str) -> str | None:
    for sz in zone.get("sous_zones") or []:
        if sz.get("code") == sz_code and sz.get("valeur"):
            return str(sz["valeur"]).strip()
    return None


def _sz_values(zone: dict, sz_code: str) -> list[str]:
    return [
        str(sz["valeur"]).strip()
        for sz in zone.get("sous_zones") or []
        if sz.get("code") == sz_code and sz.get("valeur")
    ]


def _first_value(notice: dict, code: str, sz_code: str) -> str | None:
    for z in _zones_by_code(notice, code):
        v = _sz_value(z, sz_code)
        if v:
            return v
    return None


def _all_values(notice: dict, code: str, sz_code: str) -> list[str]:
    out: list[str] = []
    for z in _zones_by_code(notice, code):
        out.extend(_sz_values(z, sz_code))
    return out


def _norm_lang(raw: str | None) -> str:
    if not raw:
        return "fre"
    key = raw.strip().lower()[:3]
    return _LANG_MAP.get(key, "fre")


# ── Construction du composant <c> EAD3 par notice ────────────────────────────


def _add_unittitle(did, notice):
    title = _first_value(notice, "200", "a") or f"[Notice {notice.get('id')}]"
    sub = _first_value(notice, "200", "e")
    elem = etree.SubElement(did, "unittitle")
    elem.text = title + (f" : {sub}" if sub else "")


def _add_unitid(did, notice):
    cote = _first_value(notice, "010", "a") or _first_value(notice, "001", "a") \
        or str(notice.get("id", ""))
    elem = etree.SubElement(did, "unitid")
    elem.text = cote


def _add_unitdate(did, notice):
    raw = _first_value(notice, "210", "d") or _first_value(notice, "100", "a")
    if not raw:
        return
    elem = etree.SubElement(did, "unitdate")
    elem.text = raw[:60]


def _add_origination(did, notice):
    persons: list[tuple[str, str | None]] = []  # (nom, prenom)
    for code in ("700", "701", "702"):
        for z in _zones_by_code(notice, code):
            nom = _sz_value(z, "a")
            prenom = _sz_value(z, "b")
            if nom:
                persons.append((nom, prenom))
    corp = _first_value(notice, "710", "a")
    if not persons and not corp:
        return
    orig = etree.SubElement(did, "origination")
    for nom, prenom in persons:
        p = etree.SubElement(orig, "persname")
        part_n = etree.SubElement(p, "part", localtype="surname")
        part_n.text = nom
        if prenom:
            part_p = etree.SubElement(p, "part", localtype="forename")
            part_p.text = prenom
    if corp:
        c = etree.SubElement(orig, "corpname")
        part = etree.SubElement(c, "part")
        part.text = corp


def _add_physdesc(did, notice):
    parts = []
    z215 = _zones_by_code(notice, "215")
    for z in z215:
        for k in ("a", "c", "d", "e"):
            v = _sz_value(z, k)
            if v:
                parts.append(v)
    if not parts:
        return
    elem = etree.SubElement(did, "physdesc")
    elem.text = " ; ".join(parts)


def _add_langmaterial(did, notice):
    raw = _first_value(notice, "101", "a")
    code = _norm_lang(raw)
    lm = etree.SubElement(did, "langmaterial")
    etree.SubElement(lm, "language", langcode=code)


def _add_dao(did, notice):
    """Liens vers documents numériques : UNIMARC 856$u → <dao>."""
    for z in _zones_by_code(notice, "856"):
        url = _sz_value(z, "u")
        if not url:
            continue
        dao = etree.SubElement(did, "dao")
        dao.set(f"{{{XLINK_NS}}}href", url)
        dao.set(f"{{{XLINK_NS}}}type", "simple")
        label = _sz_value(z, "y") or _sz_value(z, "z")
        if label:
            dao.set(f"{{{XLINK_NS}}}title", label)


def _add_scopecontent(c, notice):
    note = _first_value(notice, "330", "a") or _first_value(notice, "300", "a")
    if not note:
        return
    sc = etree.SubElement(c, "scopecontent")
    p = etree.SubElement(sc, "p")
    p.text = note


def _add_controlaccess(c, notice):
    persons = _all_values(notice, "600", "a")
    subjects = _all_values(notice, "606", "a") + _all_values(notice, "610", "a")
    places = _all_values(notice, "607", "a")
    if not (persons or subjects or places):
        return
    ca = etree.SubElement(c, "controlaccess")
    for n in persons:
        p = etree.SubElement(ca, "persname")
        part = etree.SubElement(p, "part")
        part.text = n
    for s in subjects:
        sb = etree.SubElement(ca, "subject")
        part = etree.SubElement(sb, "part")
        part.text = s
    for g in places:
        gn = etree.SubElement(ca, "geogname")
        part = etree.SubElement(gn, "part")
        part.text = g


# ── Mapping type_doc → level EAD3 ────────────────────────────────────────────

_LEVEL_FROM_TYPE = {
    "manuscrit": "item",
    "carte": "item",
    "monographie": "item",
    "periodique": "series",
    "dvd": "item",
    "numerique": "item",
}


def notice_to_component(notice: dict) -> etree._Element:
    """Convertit une notice UNIMARC en élément <c> EAD3."""
    level = _LEVEL_FROM_TYPE.get(notice.get("type_doc", ""), "item")
    c = etree.Element("c", level=level)
    did = etree.SubElement(c, "did")
    _add_unitid(did, notice)
    _add_unittitle(did, notice)
    _add_unitdate(did, notice)
    _add_origination(did, notice)
    _add_physdesc(did, notice)
    _add_langmaterial(did, notice)
    _add_dao(did, notice)
    _add_scopecontent(c, notice)
    _add_controlaccess(c, notice)
    return c


# ── EAD3 racine ──────────────────────────────────────────────────────────────


def build_ead(
    notices: Iterable[dict],
    *,
    title: str = "Inventaire QuadriSIGB",
    repository: str = "QuadriSIGB",
    agency_code: str = "FR-QSIGB",
    agency_name: str = "QuadriSIGB",
    fonds_id: str = "QSIGB-FONDS",
    fonds_level: str = "fonds",
) -> bytes:
    """Construit un EAD3 complet (bytes XML UTF-8 prêt à servir/sauvegarder)."""
    root = etree.Element("ead", nsmap=NSMAP)

    # ── control ──
    control = etree.SubElement(root, "control")
    rid = etree.SubElement(control, "recordid")
    rid.text = f"{agency_code}-{fonds_id}".upper().replace(" ", "_")

    filedesc = etree.SubElement(control, "filedesc")
    titlestmt = etree.SubElement(filedesc, "titlestmt")
    titleproper = etree.SubElement(titlestmt, "titleproper")
    titleproper.text = title
    pubstmt = etree.SubElement(filedesc, "publicationstmt")
    publisher = etree.SubElement(pubstmt, "publisher")
    publisher.text = agency_name
    pub_date = etree.SubElement(pubstmt, "date")
    pub_date.text = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    etree.SubElement(control, "maintenancestatus", value="new")
    ma = etree.SubElement(control, "maintenanceagency")
    ac = etree.SubElement(ma, "agencycode")
    ac.text = agency_code
    an = etree.SubElement(ma, "agencyname")
    an.text = agency_name

    ld = etree.SubElement(control, "languagedeclaration")
    etree.SubElement(ld, "language", langcode="fre")
    etree.SubElement(ld, "script", scriptcode="Latn")

    mh = etree.SubElement(control, "maintenancehistory")
    me = etree.SubElement(mh, "maintenanceevent")
    etree.SubElement(me, "eventtype", value="created")
    et = etree.SubElement(me, "eventdatetime")
    et.text = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    etree.SubElement(me, "agenttype", value="machine")
    ag = etree.SubElement(me, "agent")
    ag.text = "QuadriSIGB"

    # ── archdesc ──
    archdesc = etree.SubElement(root, "archdesc", level=fonds_level)
    did = etree.SubElement(archdesc, "did")
    fonds_unitid = etree.SubElement(did, "unitid")
    fonds_unitid.text = fonds_id
    fonds_title = etree.SubElement(did, "unittitle")
    fonds_title.text = title
    repo = etree.SubElement(did, "repository")
    corp = etree.SubElement(repo, "corpname")
    part = etree.SubElement(corp, "part")
    part.text = repository

    dsc = etree.SubElement(archdesc, "dsc")
    for n in notices:
        dsc.append(notice_to_component(n))

    return etree.tostring(
        root, pretty_print=True, xml_declaration=True, encoding="UTF-8",
    )
