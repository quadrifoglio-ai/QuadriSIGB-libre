"""
Client SRU BnF (catalogue général) + parsing UNIMARC/MarcXchange → pivot.

API publique documentée : http://catalogue.bnf.fr/api/SRU
  version=1.2 & operation=searchRetrieve & query=<CQL> & recordSchema=unimarcXchange
CQL : bib.isbn / bib.issn / bib.ean / bib.title / bib.author / bib.ark …
Réponse : SRU XML, notices UNIMARC encapsulées en MarcXchange (UTF-8).
"""
from __future__ import annotations
import xml.etree.ElementTree as ET

from .pivot import NoticePivot, Zone, SousZone

SRU_BASE = "https://catalogue.bnf.fr/api/SRU"


def _cql_escape(v: str) -> str:
    return (v or "").replace('"', '\\"')


def _local(tag: str) -> str:
    """Nom de balise sans namespace (les réponses BnF sont namespacées)."""
    return tag.rsplit("}", 1)[-1]


def parse_marcxchange(xml_text: str) -> list[NoticePivot]:
    """Extrait les notices UNIMARC d'une réponse SRU MarcXchange → pivot."""
    out: list[NoticePivot] = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return out
    # On cherche tous les <record> MarcXchange (datafield/subfield), peu importe le prefix
    for rec in root.iter():
        if _local(rec.tag) != "record":
            continue
        datafields = [e for e in rec if _local(e.tag) == "datafield"]
        if not datafields:
            continue
        zones = []
        for df in datafields:
            sous = [SousZone(code=sf.get("code", ""), valeur=(sf.text or "").strip())
                    for sf in df if _local(sf.tag) == "subfield"]
            zones.append(Zone(code=df.get("tag", ""), ind1=df.get("ind1", " ") or " ",
                              ind2=df.get("ind2", " ") or " ", sous_zones=sous))
        if zones:
            piv = NoticePivot(source_id="", zones=zones)
            piv.ean = piv.valeur("073", "a") or piv.valeur("010", "a")
            out.append(piv)
    return out


class SourceInjoignable(Exception):
    """L'agence n'a pas répondu : ce n'est pas la même chose qu'une notice absente."""


def search_strict(cql: str, base: str = SRU_BASE, max_records: int = 3) -> list[NoticePivot]:
    """Comme `search`, mais une panne lève `SourceInjoignable`. Le recouvrement de masse
    doit distinguer les deux : une panne ne vaut pas réponse et ne se met pas en cache."""
    import httpx
    params = {"version": "1.2", "operation": "searchRetrieve", "query": cql,
              "recordSchema": "unimarcXchange", "maximumRecords": str(max_records), "startRecord": "1"}
    try:
        r = httpx.get(base, params=params, timeout=30)
    except httpx.RequestError as e:
        raise SourceInjoignable(str(e)[:200])
    if r.status_code != 200:
        raise SourceInjoignable(f"réponse {r.status_code}")
    return parse_marcxchange(r.text)


# Index SRU de la BnF pour chaque clé de recouvrement.
INDEX_SRU = {"isbn": "bib.isbn", "issn": "bib.issn", "ean": "bib.ean"}


def rechercher_par_cle(cle: str, valeur: str, base: str = SRU_BASE) -> NoticePivot | None:
    """Première notice de la BnF pour une clé (isbn, issn, ean)."""
    valeur = (valeur or "").strip()
    if not valeur or cle not in INDEX_SRU:
        return None
    res = search_strict(f'{INDEX_SRU[cle]} all "{_cql_escape(valeur)}"', base=base)
    return res[0] if res else None


def search(cql: str, base: str = SRU_BASE, max_records: int = 5) -> list[NoticePivot]:
    import httpx  # import tardif : dépendance requise seulement pour les appels SRU réels
    params = {
        "version": "1.2", "operation": "searchRetrieve",
        "query": cql, "recordSchema": "unimarcXchange",
        "maximumRecords": str(max_records), "startRecord": "1",
    }
    try:
        r = httpx.get(base, params=params, timeout=30)
    except httpx.RequestError:
        return []
    if r.status_code != 200:
        return []
    return parse_marcxchange(r.text)


def fetch_by_isbn(isbn: str, base: str = SRU_BASE) -> NoticePivot | None:
    isbn = (isbn or "").strip()
    if not isbn:
        return None
    res = search(f'bib.isbn all "{_cql_escape(isbn)}"', base=base, max_records=3)
    return res[0] if res else None
