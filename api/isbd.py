"""
ISBD (International Standard Bibliographic Description) formatter.

Converts UNIMARC zones into a human-readable bibliographic description
with standardized punctuation following ISBD conventions.
"""

from typing import Optional


def _get_zone(zones: list[dict], code: str) -> Optional[dict]:
    """Return the first zone matching the given code, or None."""
    for z in zones:
        if z.get("code") == code:
            return z
    return None


def _get_zones(zones: list[dict], code: str) -> list[dict]:
    """Return all zones matching the given code."""
    return [z for z in zones if z.get("code") == code]


def _get_sz(zone: dict, code: str, default: str = "") -> str:
    """Return the value of the first sous_zone matching the given code."""
    for sz in zone.get("sous_zones", []):
        if sz.get("code") == code:
            return sz.get("valeur", default) or default
    return default


def format_isbd(zones: list[dict]) -> tuple[str, list[str]]:
    """
    Format UNIMARC zones into an ISBD display string.

    Returns:
        tuple of (isbd_string, list_of_zone_codes_used)
    """
    parts: list[str] = []
    zones_used: list[str] = []

    # Zone 200: Titre et responsabilite
    z200 = _get_zone(zones, "200")
    if z200:
        zones_used.append("200")
        titre = _get_sz(z200, "a")
        type_doc = _get_sz(z200, "b")
        titre_parallele = _get_sz(z200, "d")
        sous_titre = _get_sz(z200, "e")
        resp1 = _get_sz(z200, "f")
        resp2 = _get_sz(z200, "g")

        line = titre
        if type_doc:
            line += f" [{type_doc}]"
        if titre_parallele:
            line += f" = {titre_parallele}"
        if sous_titre:
            line += f" : {sous_titre}"
        if resp1:
            line += f" / {resp1}"
        if resp2:
            line += f" ; {resp2}"
        if line:
            parts.append(line)

    # Zone 205: Edition
    z205 = _get_zone(zones, "205")
    if z205:
        edition = _get_sz(z205, "a")
        if edition:
            zones_used.append("205")
            parts.append(edition)

    # Zone 210: Publication
    z210 = _get_zone(zones, "210")
    if z210:
        lieu = _get_sz(z210, "a")
        editeur = _get_sz(z210, "c")
        date = _get_sz(z210, "d")
        pub = ""
        if lieu:
            pub = lieu
        if editeur:
            pub += f" : {editeur}" if pub else editeur
        if date:
            pub += f", {date}" if pub else date
        if pub:
            zones_used.append("210")
            parts.append(pub)

    # Zone 215: Description physique
    z215 = _get_zone(zones, "215")
    if z215:
        desc = _get_sz(z215, "a")
        illus = _get_sz(z215, "c")
        format_ = _get_sz(z215, "d")
        phys = desc
        if illus:
            phys += f" : {illus}" if phys else illus
        if format_:
            phys += f" ; {format_}" if phys else format_
        if phys:
            zones_used.append("215")
            parts.append(phys)

    # Zone 225: Collection
    z225 = _get_zone(zones, "225")
    if z225:
        coll = _get_sz(z225, "a")
        num = _get_sz(z225, "v")
        if coll:
            zones_used.append("225")
            c = f"({coll}"
            if num:
                c += f" ; {num}"
            c += ")"
            parts.append(c)

    # Zone 300: Notes (repeatable)
    for z in _get_zones(zones, "300"):
        note = _get_sz(z, "a")
        if note:
            if "300" not in zones_used:
                zones_used.append("300")
            parts.append(note)

    # Assemble main ISBD string with standard separator
    isbd = ". \u2014 ".join(parts)

    # ISBN (zone 010)
    z010 = _get_zone(zones, "010")
    if z010:
        isbn = _get_sz(z010, "a")
        if isbn:
            zones_used.append("010")
            isbd += f"\nISBN {isbn}"

    # Sujets (zone 606, repeatable)
    sujets = []
    for z in _get_zones(zones, "606"):
        sujet = _get_sz(z, "a")
        if sujet:
            sujets.append(sujet)
    if sujets:
        zones_used.append("606")
        sep = " \u2014 "
        isbd += "\nSujets : " + sep.join(sujets)

    return isbd, zones_used
