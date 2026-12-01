"""
Moissonneur OAI-PMH entrant.

Interroge un entrepôt OAI-PMH distant (verbe ListRecords, pagination par
resumptionToken) et insère les notices dans le catalogue. Le format oai_dc est
géré par tous les entrepôts OAI (obligatoire dans la norme) ; les formats MARC
(marcxml) sont pris en charge en complément.

Réutilise les parseurs et l'insertion existants (importers.parsers,
routers.notices._save_zones, search_sync) pour rester cohérent avec l'import
manuel de notices.
"""
import logging
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET

from importers.parsers import parse_dublincore, parse_marcxml
from routers.notices import _save_zones, fetch_notice
import search_sync

logger = logging.getLogger("oai_harvest")

OAI_NS = "http://www.openarchives.org/OAI/2.0/"
MARCSLIM_NS = "http://www.loc.gov/MARC21/slim"
MAX_PAGES = 2000  # garde-fou anti-boucle


def _zones_to_pydantic(zones):
    class _SZ:
        def __init__(self, d): self.code = d["code"]; self.valeur = d["valeur"]; self.position = d.get("position", 0)
    class _Z:
        def __init__(self, d):
            self.code = d["code"]; self.ind1 = d.get("ind1", " "); self.ind2 = d.get("ind2", " ")
            self.position = d.get("position", 0)
            self.sous_zones = [_SZ(s) for s in d.get("sous_zones", [])]
    return [_Z(z) for z in zones]


def _fetch(base_url: str, params: dict) -> bytes:
    url = f"{base_url}?{urllib.parse.urlencode(params)}"
    from services import sortie_http
    reponse = sortie_http.demander("GET", url, schemas=("http", "https"), delai=60, plafond=100 * 1024 * 1024,
                                   entetes={"User-Agent": "QuadriSIGB-OAI/1.0"})
    if reponse.statut != 200:
        raise ValueError(f"le dépôt OAI répond {reponse.statut}")
    return reponse.contenu


def _local(tag: str) -> str:
    return tag.split("}")[-1] if "}" in tag else tag


def _records_to_notices(raw: bytes, metadata_prefix: str) -> list[dict]:
    """Convertit une réponse ListRecords en liste de notices internes."""
    if metadata_prefix == "oai_dc":
        # parse_dublincore sait déjà extraire les <record> OAI-PMH.
        return parse_dublincore(raw)
    # Formats MARC : on extrait chaque enregistrement MARC du bloc <metadata>
    # et on les regroupe dans une <collection> pour le parseur MARCXML.
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as e:
        raise ValueError(f"Réponse OAI illisible : {e}")
    coll = ET.Element(f"{{{MARCSLIM_NS}}}collection")
    for md in root.iter():
        if _local(md.tag) != "metadata":
            continue
        for child in list(md):
            coll.append(child)
    if len(coll) == 0:
        return []
    return parse_marcxml(ET.tostring(coll, encoding="utf-8"))


def _resumption_token(raw: bytes) -> str | None:
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        return None
    for el in root.iter():
        if _local(el.tag) == "resumptionToken":
            tok = (el.text or "").strip()
            return tok or None
    return None


def _oai_error(raw: bytes) -> str | None:
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        return None
    for el in root.iter():
        if _local(el.tag) == "error":
            return f"{el.get('code', 'error')}: {(el.text or '').strip()}"
    return None


def _insert_notice(conn, cur, notice: dict, facets_cfg) -> bool:
    """Insère une notice (dédoublonnage ISBN). Retourne True si insérée."""
    isbn = None
    for z in notice.get("zones", []):
        if z["code"] == "010":
            for sz in z.get("sous_zones", []):
                if sz["code"] == "a":
                    isbn = sz["valeur"]
    if isbn:
        cur.execute(
            "SELECT n.id FROM notices n JOIN zones z ON z.notice_id=n.id "
            "JOIN sous_zones sz ON sz.zone_id=z.id "
            "WHERE z.code='010' AND sz.code='a' AND sz.valeur=%s LIMIT 1",
            (isbn,),
        )
        if cur.fetchone():
            return False  # déjà présent → on saute
    cur.execute("INSERT INTO notices (type_doc, statut) VALUES (%s, %s)",
                (notice.get("type_doc", "monographie"), "valide"))
    notice_id = cur.lastrowid
    _save_zones(cur, notice_id, _zones_to_pydantic(notice["zones"]))
    # Une notice entrée par moissonnage porte la trace de son origine : c'est la
    # première question qu'on se pose devant une notice qu'aucun agent n'a saisie.
    from services.historique_catalogage import journal_notice_lignes
    journal_notice_lignes(cur, [(notice_id, "moissonnage", "type_doc", None,
                                 notice.get("type_doc", "monographie"),
                                 "moissonnage", None, "Moissonnage OAI-PMH")])
    conn.commit()
    try:
        search_sync.index_notice(fetch_notice(conn, notice_id), facets_cfg)
    except Exception:
        pass
    return True


def harvest_source(conn, source: dict) -> dict:
    """Moissonne un entrepôt OAI et insère les notices. `source` = ligne oai_sources."""
    from routers.search import get_facets_cfg
    try:
        facets_cfg = get_facets_cfg(conn)
    except Exception:
        facets_cfg = None

    prefix = source.get("metadata_prefix") or "oai_dc"
    params = {"verb": "ListRecords", "metadataPrefix": prefix}
    if source.get("set_spec"):
        params["set"] = source["set_spec"]
    if source.get("from_date"):
        params["from"] = source["from_date"]

    imported = skipped = pages = 0
    cur = conn.cursor()
    token = None
    try:
        while pages < MAX_PAGES:
            if token:
                params = {"verb": "ListRecords", "resumptionToken": token}
            raw = _fetch(source["base_url"], params)
            err = _oai_error(raw)
            if err:
                if err.startswith("noRecordsMatch"):
                    break
                raise ValueError(f"Erreur OAI — {err}")
            for notice in _records_to_notices(raw, prefix):
                if not notice.get("zones"):
                    continue
                try:
                    if _insert_notice(conn, cur, notice, facets_cfg):
                        imported += 1
                    else:
                        skipped += 1
                except Exception:
                    conn.rollback()
            pages += 1
            token = _resumption_token(raw)
            if not token:
                break
    finally:
        cur.close()

    logger.info(f"[oai] source '{source.get('nom')}' : {imported} importées, {skipped} ignorées, {pages} pages")
    return {"imported": imported, "skipped": skipped, "pages": pages}
