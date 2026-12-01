"""
Parseurs UNIMARC ISO 2709 / MarcXML / MARC21 / Intermarc / Dublin Core
→ format interne Notice
"""
import io, re
from typing import Optional
import xml.etree.ElementTree as ET
import pymarc


# ── Format interne ────────────────────────────────────────────────────────────

def _sz(code: str, valeur: str, pos: int) -> dict:
    return {"code": code, "valeur": valeur, "position": pos}

def _zone(code: str, ind1: str, ind2: str, sous_zones: list, pos: int) -> dict:
    return {"code": code, "ind1": ind1 or " ", "ind2": ind2 or " ",
            "position": pos, "sous_zones": sous_zones}

def _flat_sf(field) -> list:
    """Sous-zones en liste plate [code, val, code, val, …], quelle que soit la
    version de pymarc (liste plate ancienne, ou objets Subfield récents)."""
    raw = field.subfields
    if raw and hasattr(raw[0], "code"):
        out = []
        for sf in raw:
            out.extend([sf.code, sf.value])
        return out
    return list(raw)

def _type_from_leader(leader) -> str:
    # pymarc récent renvoie un objet Leader (pas une str) → normaliser, sinon len()/index lèvent
    leader = str(leader) if leader else ""
    if len(leader) < 7:
        return "monographie"
    rec_type = leader[6] if len(leader) > 6 else "a"
    bib_lvl  = leader[7] if len(leader) > 7 else "m"
    if rec_type in ("g", "k", "o", "r"):   return "dvd"
    if rec_type in ("j", "d", "i", "c"):   return "periodique"
    if rec_type == "e":                     return "carte"
    if rec_type in ("m",):                  return "numerique"
    if bib_lvl in ("b", "i", "s"):         return "periodique"
    return "monographie"


# ── UNIMARC / Intermarc ISO 2709 ──────────────────────────────────────────────

def parse_unimarc_iso(data: bytes) -> list[dict]:
    """Parse un fichier ISO 2709 UNIMARC ou Intermarc."""
    notices = []
    try:
        reader = pymarc.MARCReader(io.BytesIO(data), to_unicode=True,
                                   force_utf8=True, hide_utf8_warnings=True)
    except Exception:
        reader = pymarc.MARCReader(io.BytesIO(data), to_unicode=True)
    for record in reader:
        try:
            notices.append(_unimarc_record_to_notice(record))
        except Exception:
            continue
    return notices


def _unimarc_record_to_notice(record: pymarc.Record) -> dict:
    zones = []
    for i, field in enumerate(record.fields):
        if field.is_control_field():
            zones.append(_zone(field.tag, " ", " ",
                               [_sz("a", field.data, 0)], i))
        else:
            raw = field.subfields
            subs = []
            if raw and hasattr(raw[0], "code"):
                # pymarc >= 5 : liste d'objets Subfield(code, value)
                subs = [_sz(sf.code, sf.value, j) for j, sf in enumerate(raw)]
            else:
                # pymarc ancien : liste plate [code, val, code, val, …]
                for j in range(0, len(raw) - 1, 2):
                    subs.append(_sz(raw[j], raw[j + 1], j // 2))
            ind1 = getattr(field, "indicator1", None) or (field.indicators[0] if getattr(field, "indicators", None) else " ")
            ind2 = getattr(field, "indicator2", None) or (field.indicators[1] if getattr(field, "indicators", None) and len(field.indicators) > 1 else " ")
            zones.append(_zone(field.tag, ind1, ind2, subs, i))
    return {
        "type_doc": _type_from_leader(record.leader),
        "statut":   "en_cours",
        "zones":    zones,
    }


# ── MarcXML ───────────────────────────────────────────────────────────────────

def parse_marcxml(data: bytes) -> list[dict]:
    """Parse MarcXML (UNIMARC ou MARC21 encodé en XML)."""
    notices = []
    try:
        records = pymarc.parse_xml_to_array(io.BytesIO(data))
        for record in records:
            try:
                # Détecter si MARC21 ou UNIMARC via le leader / la présence de 245
                is_marc21 = any(f.tag == "245" for f in record.fields)
                if is_marc21:
                    notices.append(_marc21_record_to_notice(record))
                else:
                    notices.append(_unimarc_record_to_notice(record))
            except Exception:
                continue
    except Exception as e:
        raise ValueError(f"Fichier MarcXML invalide : {e}")
    return notices


# ── MARC21 ────────────────────────────────────────────────────────────────────

def parse_marc21(data: bytes) -> list[dict]:
    """Parse un fichier MARC21 ISO 2709 et convertit en UNIMARC interne."""
    notices = []
    try:
        reader = pymarc.MARCReader(io.BytesIO(data), to_unicode=True,
                                   force_utf8=True, hide_utf8_warnings=True)
    except Exception:
        reader = pymarc.MARCReader(io.BytesIO(data), to_unicode=True)
    for record in reader:
        try:
            notices.append(_marc21_record_to_notice(record))
        except Exception:
            continue
    return notices


# Table de correspondance MARC21 → UNIMARC
_M21_MAP = {
    # (marc21_tag, marc21_sz) → (unimarc_tag, unimarc_sz)
    ("020", "a"): ("010", "a"),  ("020", "z"): ("010", "z"),
    ("022", "a"): ("011", "a"),  ("022", "y"): ("011", "y"),
    ("041", "a"): ("101", "a"),  ("041", "b"): ("101", "b"),
    ("044", "a"): ("102", "a"),
    ("245", "a"): ("200", "a"),  ("245", "b"): ("200", "e"),
    ("245", "c"): ("200", "f"),  ("245", "n"): ("200", "h"),
    ("245", "p"): ("200", "i"),
    ("246", "a"): ("517", "a"),
    ("250", "a"): ("205", "a"),  ("250", "b"): ("205", "f"),
    ("260", "a"): ("210", "a"),  ("260", "b"): ("210", "c"),
    ("260", "c"): ("210", "d"),
    ("264", "a"): ("210", "a"),  ("264", "b"): ("210", "c"),
    ("264", "c"): ("210", "d"),
    ("300", "a"): ("215", "a"),  ("300", "b"): ("215", "b"),
    ("300", "c"): ("215", "d"),  ("300", "e"): ("215", "e"),
    ("440", "a"): ("225", "a"),  ("440", "v"): ("225", "v"),
    ("440", "x"): ("225", "x"),
    ("490", "a"): ("225", "a"),  ("490", "v"): ("225", "v"),
    ("500", "a"): ("300", "a"),
    ("504", "a"): ("320", "a"),
    ("505", "a"): ("327", "a"),
    ("520", "a"): ("330", "a"),
    ("521", "a"): ("333", "a"),
    ("600", "a"): ("600", "a"),  ("600", "b"): ("600", "b"),
    ("600", "d"): ("600", "f"),  ("600", "x"): ("600", "x"),
    ("600", "y"): ("600", "z"),  ("600", "z"): ("600", "y"),
    ("610", "a"): ("601", "a"),  ("610", "b"): ("601", "b"),
    ("630", "a"): ("605", "a"),
    ("650", "a"): ("606", "a"),  ("650", "x"): ("606", "x"),
    ("650", "y"): ("606", "z"),  ("650", "z"): ("606", "y"),
    ("651", "a"): ("607", "a"),  ("651", "x"): ("607", "x"),
    ("700", "a"): ("701", "a"),  ("700", "b"): ("701", "b"),
    ("700", "d"): ("701", "f"),  ("700", "e"): ("701", "4"),
    ("710", "a"): ("711", "a"),  ("710", "b"): ("711", "b"),
    ("856", "u"): ("856", "u"),  ("856", "z"): ("856", "z"),
}

# Tags MARC21 qui génèrent plusieurs zones UNIMARC (100 → 700 mais ind1 différent)
_M21_PERSON_MAIN   = {"100", "110", "111"}
_M21_PERSON_ADDED  = {"700", "710", "711"}


def _marc21_record_to_notice(record: pymarc.Record) -> dict:
    zones: list[dict] = []
    pos = 0

    for field in record.fields:
        tag = field.tag
        if field.is_control_field():
            zones.append(_zone(tag, " ", " ", [_sz("a", field.data, 0)], pos)); pos += 1
            continue

        raw = _flat_sf(field)  # [code, val, ...] (robuste version pymarc)

        # Responsabilité principale (100/110 → 700/710)
        if tag == "100":
            subs, j = [], 0
            for k in range(0, len(raw)-1, 2):
                target = _M21_MAP.get(("100", raw[k]))
                if target:
                    subs.append(_sz(target[1], raw[k+1], j)); j += 1
            if subs:
                zones.append(_zone("700", field.indicator1, " ", subs, pos)); pos += 1
            continue
        if tag == "110":
            subs, j = [], 0
            for k in range(0, len(raw)-1, 2):
                target = _M21_MAP.get(("110", raw[k]))
                if not target: target = ("710", raw[k])
                subs.append(_sz(target[1], raw[k+1], j)); j += 1
            if subs:
                zones.append(_zone("710", field.indicator1, " ", subs, pos)); pos += 1
            continue

        # Regrouper les sous-zones par zone UNIMARC cible
        target_zones: dict[str, list] = {}
        for k in range(0, len(raw)-1, 2):
            key = (tag, raw[k])
            target = _M21_MAP.get(key)
            if target:
                unimarc_tag, unimarc_sz = target
                if unimarc_tag not in target_zones:
                    target_zones[unimarc_tag] = []
                target_zones[unimarc_tag].append((unimarc_sz, raw[k+1]))

        if target_zones:
            for utag, pairs in target_zones.items():
                subs = [_sz(c, v, j) for j, (c, v) in enumerate(pairs)]
                ind1 = field.indicator1; ind2 = field.indicator2
                zones.append(_zone(utag, ind1, ind2, subs, pos)); pos += 1
        else:
            # Zone non mappée : on la passe telle quelle avec son tag MARC21
            subs = [_sz(raw[k], raw[k+1], k//2) for k in range(0, len(raw)-1, 2)]
            zones.append(_zone(tag, field.indicator1, field.indicator2, subs, pos)); pos += 1

    return {"type_doc": _type_from_leader(record.leader), "statut": "en_cours", "zones": zones}


# ── Dublin Core ───────────────────────────────────────────────────────────────

_DC_NS  = "http://purl.org/dc/elements/1.1/"
_OAI_NS = "http://www.openarchives.org/OAI/2.0/"

_DC_MAP = {
    "title":       ("200", "a"),
    "creator":     ("700", "a"),
    "contributor": ("701", "a"),
    "subject":     ("606", "a"),
    "description": ("330", "a"),
    "publisher":   ("210", "c"),
    "date":        ("210", "d"),
    "format":      ("215", "a"),
    "language":    ("101", "a"),
    "source":      ("300", "a"),
    "coverage":    ("607", "a"),
    "rights":      ("300", "a"),
    "relation":    ("300", "a"),
    "type":        None,  # → type_doc
    "identifier":  None,  # → 010 ou 011 selon contenu
}

def parse_dublincore(data: bytes) -> list[dict]:
    """Parse Dublin Core XML (éléments simples ou OAI-PMH)."""
    notices = []
    try:
        root = ET.fromstring(data)
    except ET.ParseError as e:
        raise ValueError(f"XML Dublin Core invalide : {e}")

    # Détecter OAI-PMH ou fichier DC simple
    records = root.findall(f".//{{{_OAI_NS}}}record") or \
              root.findall(".//record") or \
              [root]

    for rec in records:
        try:
            notices.append(_dc_record_to_notice(rec))
        except Exception:
            continue
    return notices


def _dc_record_to_notice(elem: ET.Element) -> dict:
    zones: list[dict] = []
    pos = 0
    type_doc = "monographie"

    # Chercher les éléments DC (avec ou sans namespace)
    for child in elem.iter():
        tag = child.tag
        val = (child.text or "").strip()
        if not val:
            continue

        # Extraire le nom local sans namespace
        local = tag.split("}")[-1] if "}" in tag else tag
        if local not in _DC_MAP:
            continue

        target = _DC_MAP[local]

        if local == "type":
            tl = val.lower()
            if any(w in tl for w in ("serial", "journal", "revue", "périodique")):
                type_doc = "periodique"
            elif any(w in tl for w in ("video", "dvd", "film")):
                type_doc = "dvd"
            elif any(w in tl for w in ("electronic", "numérique", "digital")):
                type_doc = "numerique"
            continue

        if local == "identifier":
            val_clean = re.sub(r"[^0-9X-]", "", val.upper())
            if re.match(r"^97[89]\d{10}$", val_clean) or re.match(r"^\d{9}[\dX]$", val_clean):
                zones.append(_zone("010", " ", " ", [_sz("a", val_clean, 0)], pos)); pos += 1
            elif re.match(r"^\d{4}-\d{3}[\dX]$", val_clean):
                zones.append(_zone("011", " ", " ", [_sz("a", val_clean, 0)], pos)); pos += 1
            else:
                zones.append(_zone("035", " ", " ", [_sz("a", val, 0)], pos)); pos += 1
            continue

        if target:
            utag, usz = target
            zones.append(_zone(utag, " ", " ", [_sz(usz, val, 0)], pos)); pos += 1

    return {"type_doc": type_doc, "statut": "en_cours", "zones": zones}


# ── Extracteur de méta pour preview ──────────────────────────────────────────

def extract_preview(notice: dict) -> dict:
    """Extraire titre/auteur/isbn pour l'affichage du preview."""
    zones_by_code: dict[str, list] = {}
    for z in notice.get("zones", []):
        zones_by_code.setdefault(z["code"], []).append(z)

    def get_sz(code, szcode):
        for z in zones_by_code.get(code, []):
            for sz in z.get("sous_zones", []):
                if sz["code"] == szcode and sz["valeur"]:
                    return sz["valeur"]
        return None

    titre   = get_sz("200", "a") or get_sz("245", "a") or "—"
    auteur  = get_sz("700", "a")
    if auteur:
        prenom = get_sz("700", "b")
        if prenom: auteur = f"{auteur}, {prenom}"
    isbn    = get_sz("010", "a") or get_sz("020", "a")
    date    = get_sz("210", "d") or get_sz("260", "c") or get_sz("264", "c")
    editeur = get_sz("210", "c") or get_sz("260", "b")

    return {
        "titre": titre, "auteur": auteur or "—",
        "isbn": isbn, "date": date, "editeur": editeur,
        "type_doc": notice.get("type_doc", "monographie"),
        "nb_zones": len(notice.get("zones", [])),
    }
