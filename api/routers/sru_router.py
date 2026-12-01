"""SRU (Search/Retrieve via URL) server — SRU 1.2, Library of Congress standard.

Public endpoint (no authentication) for interoperability with external library systems.
Supports searchRetrieve and explain operations with Dublin Core and UNIMARC XML schemas.
"""

from fastapi import APIRouter, Query, Request, Depends
from fastapi.responses import Response
from typing import Optional
from xml.sax.saxutils import escape as xml_escape
from db import get_db

router = APIRouter(prefix="/api/sru", tags=["sru"])

# ── Gestion des agences exclues (admin) ──────────────────────────────────────

from auth import get_current_user, require_admin_general
from pydantic import BaseModel
import json as _json

class AgencesExcluesIn(BaseModel):
    agences: list[str]

@router.get("/agences")
def list_agences(conn=Depends(get_db), user=Depends(require_admin_general)):
    """Liste toutes les agences (801$b) trouvées + leur statut exclu/autorisé."""
    cur = conn.cursor()
    # Toutes les agences présentes
    cur.execute("""
        SELECT DISTINCT sz.valeur, COUNT(DISTINCT z.notice_id) as nb
        FROM zones z JOIN sous_zones sz ON sz.zone_id = z.id
        WHERE z.code = '801' AND sz.code = 'b' AND sz.valeur IS NOT NULL AND sz.valeur != ''
        GROUP BY sz.valeur ORDER BY nb DESC
    """)
    agences = [{"code": r[0], "nb_notices": r[1]} for r in cur.fetchall()]
    cur.close()

    excluded = _get_excluded_agencies(conn)
    for a in agences:
        a["exclu"] = a["code"] in excluded

    return {"agences": agences, "exclues": excluded}

@router.put("/agences")
def set_agences_exclues(body: AgencesExcluesIn, conn=Depends(get_db), user=Depends(require_admin_general)):
    """Définir la liste des agences exclues."""
    cur = conn.cursor()
    val = _json.dumps(body.agences)
    cur.execute(
        "INSERT INTO parametres_globaux (cle, valeur, description) VALUES ('sru_agences_exclues', %s, 'Agences 801$b exclues du SRU') "
        "ON DUPLICATE KEY UPDATE valeur = %s",
        (val, val)
    )
    conn.commit()
    cur.close()
    return {"ok": True, "exclues": body.agences}

SRU_NS = "http://www.loc.gov/zing/srw/"
DC_NS = "http://purl.org/dc/elements/1.1/"
MARC_NS = "http://www.loc.gov/MARC21/slim"
EXPLAIN_NS = "http://explain.z3950.org/dtd/2.0/"

XML_HEADER = '<?xml version="1.0" encoding="UTF-8"?>'


def _esc(val: Optional[str]) -> str:
    """XML-escape a string, handling None."""
    if val is None:
        return ""
    return xml_escape(str(val))


def _diagnostic(uri: str, message: str, details: str = "") -> str:
    """Build an SRU diagnostic XML."""
    return f"""{XML_HEADER}
<searchRetrieveResponse xmlns="{SRU_NS}">
  <version>1.2</version>
  <numberOfRecords>0</numberOfRecords>
  <diagnostics>
    <diagnostic xmlns="http://www.loc.gov/zing/srw/diagnostic/">
      <uri>{_esc(uri)}</uri>
      <message>{_esc(message)}</message>
      <details>{_esc(details)}</details>
    </diagnostic>
  </diagnostics>
</searchRetrieveResponse>"""


# ── CQL parsing ──────────────────────────────────────────────────────────────

# Map CQL index → (zone_code, sous_zone_code) for targeted search
CQL_INDEX_MAP = {
    "dc.title":      ("200", "a"),
    "dc.creator":    ("700", "a"),
    "dc.subject":    ("606", "a"),
    "dc.identifier": ("010", "a"),
}


def _parse_cql(query: str):
    """Parse a simple CQL query. Returns (index, term) or (None, term) for fulltext."""
    query = query.strip()
    if not query:
        return None, ""

    # Try index = "term" or index = term
    for sep in (" = ", "="):
        if sep in query:
            parts = query.split(sep, 1)
            index = parts[0].strip().lower()
            term = parts[1].strip().strip('"').strip("'")
            if index == "cql.anywhere":
                return None, term
            return index, term

    # No index prefix → fulltext
    return None, query.strip('"').strip("'")


# ── Dublin Core mapping from UNIMARC ────────────────────────────────────────

# (zone_code, sous_zone_code) → DC element
DC_MAPPING = [
    ("200", "a", "title"),
    ("700", "a", "creator"),
    ("700", "b", "creator"),       # complément auteur
    ("200", "f", "creator"),       # mention de responsabilité
    ("210", "d", "date"),
    ("210", "c", "publisher"),
    ("010", "a", "identifier"),
    ("606", "a", "subject"),
    ("330", "a", "description"),
    ("200", "b", "type"),
    ("101", "a", "language"),
]


def _build_dc_record(zones_data: list, position: int) -> str:
    """Build a Dublin Core record XML from zone/sous-zone data."""
    dc_fields: dict[str, list[str]] = {}
    for zone_code, sz_code, dc_element in DC_MAPPING:
        for z in zones_data:
            if z["code"] == zone_code:
                for sz in z["sous_zones"]:
                    if sz["code"] == sz_code and sz["valeur"]:
                        dc_fields.setdefault(dc_element, []).append(sz["valeur"])

    # Deduplicate creator (700$a + 700$b get joined, 200$f is fallback)
    if "creator" in dc_fields:
        # Join 700$a and 700$b pairs, keep unique
        seen = set()
        unique = []
        for v in dc_fields["creator"]:
            if v not in seen:
                seen.add(v)
                unique.append(v)
        dc_fields["creator"] = unique

    dc_inner = ""
    for elem in ["title", "creator", "subject", "description", "publisher",
                  "date", "type", "identifier", "language"]:
        for val in dc_fields.get(elem, []):
            dc_inner += f"\n            <{elem}>{_esc(val)}</{elem}>"

    return f"""    <record>
      <recordSchema>dc</recordSchema>
      <recordPacking>xml</recordPacking>
      <recordData>
        <dc xmlns="{DC_NS}">{dc_inner}
        </dc>
      </recordData>
      <recordPosition>{position}</recordPosition>
    </record>"""


def _build_unimarc_record(zones_data: list, position: int) -> str:
    """Build a UNIMARC/MarcXML record from zone/sous-zone data."""
    fields = ""
    for z in zones_data:
        ind1 = _esc(z.get("ind1", " ") or " ")
        ind2 = _esc(z.get("ind2", " ") or " ")
        subfields = ""
        for sz in z["sous_zones"]:
            if sz["valeur"]:
                subfields += f'\n          <subfield code="{_esc(sz["code"])}">{_esc(sz["valeur"])}</subfield>'
        if subfields:
            fields += f"""
        <datafield tag="{_esc(z['code'])}" ind1="{ind1}" ind2="{ind2}">{subfields}
        </datafield>"""

    return f"""    <record>
      <recordSchema>unimarc</recordSchema>
      <recordPacking>xml</recordPacking>
      <recordData>
        <record xmlns="{MARC_NS}">
          <leader>     nam  22     4500</leader>{fields}
        </record>
      </recordData>
      <recordPosition>{position}</recordPosition>
    </record>"""


# ── Load zones for a set of notice IDs ───────────────────────────────────────

def _load_zones(conn, notice_ids: list[int]) -> dict[int, list]:
    """Load zones + sous-zones for a list of notice IDs. Returns {notice_id: [zones]}."""
    if not notice_ids:
        return {}
    cur = conn.cursor(dictionary=True)
    fmt = ",".join(["%s"] * len(notice_ids))
    cur.execute(f"""
        SELECT z.notice_id, z.id AS zone_id, z.code, z.ind1, z.ind2, z.position,
               sz.id AS sz_id, sz.code AS sz_code, sz.valeur, sz.position AS sz_position
        FROM zones z
        LEFT JOIN sous_zones sz ON sz.zone_id = z.id
        WHERE z.notice_id IN ({fmt})
        ORDER BY z.notice_id, z.position, z.id, sz.position
    """, notice_ids)
    rows = cur.fetchall()
    cur.close()

    result: dict[int, dict[int, dict]] = {}
    for r in rows:
        nid = r["notice_id"]
        zid = r["zone_id"]
        if nid not in result:
            result[nid] = {}
        if zid not in result[nid]:
            result[nid][zid] = {
                "code": r["code"],
                "ind1": r["ind1"],
                "ind2": r["ind2"],
                "position": r["position"],
                "sous_zones": [],
            }
        if r["sz_id"]:
            result[nid][zid]["sous_zones"].append({
                "code": r["sz_code"],
                "valeur": r["valeur"],
                "position": r["sz_position"],
            })

    return {nid: list(zones.values()) for nid, zones in result.items()}


# ── Search ───────────────────────────────────────────────────────────────────

def _get_excluded_agencies(conn) -> list[str]:
    """Retourne la liste des agences (801$b) exclues de l'exposition SRU."""
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='sru_agences_exclues'")
    row = cur.fetchone()
    cur.close()
    if not row or not row[0]:
        return ["Electre"]  # Electre exclu par defaut
    import json
    try:
        return json.loads(row[0])
    except Exception:
        return [a.strip() for a in row[0].split(",") if a.strip()]


def _exclusion_clause(excluded: list[str]) -> str:
    """Genere une clause SQL NOT IN pour exclure les notices dont le 801$b est dans la liste."""
    if not excluded:
        return ""
    placeholders = ",".join(["%s"] * len(excluded))
    return f"""
        AND n.id NOT IN (
            SELECT DISTINCT z801.notice_id FROM zones z801
            JOIN sous_zones sz801 ON sz801.zone_id = z801.id
            WHERE z801.code = '801' AND sz801.code = 'b' AND sz801.valeur IN ({placeholders})
        )
    """


def _search_notices(conn, index: Optional[str], term: str, start: int, maximum: int):
    """Search notices via zones/sous_zones. Returns (total_count, list_of_notice_ids)."""
    cur = conn.cursor(dictionary=True)
    excluded = _get_excluded_agencies(conn)
    excl_clause = _exclusion_clause(excluded)
    excl_params = tuple(excluded) if excluded else ()

    if not term:
        cur.execute(f"SELECT COUNT(*) AS cnt FROM notices n WHERE n.statut != 'supprime' {excl_clause}", excl_params)
        total = cur.fetchone()["cnt"]
        cur.execute(
            f"SELECT n.id FROM notices n WHERE n.statut != 'supprime' {excl_clause} ORDER BY n.id DESC LIMIT %s OFFSET %s",
            (*excl_params, maximum, start - 1),
        )
        ids = [r["id"] for r in cur.fetchall()]
        cur.close()
        return total, ids

    like_term = f"%{term}%"

    if index and index in CQL_INDEX_MAP:
        zone_code, sz_code = CQL_INDEX_MAP[index]
        count_sql = f"""
            SELECT COUNT(DISTINCT n.id) AS cnt
            FROM notices n
            JOIN zones z ON z.notice_id = n.id AND z.code = %s
            JOIN sous_zones sz ON sz.zone_id = z.id AND sz.code = %s
            WHERE n.statut != 'supprime' AND sz.valeur LIKE %s {excl_clause}
        """
        cur.execute(count_sql, (zone_code, sz_code, like_term, *excl_params))
        total = cur.fetchone()["cnt"]

        search_sql = f"""
            SELECT DISTINCT n.id
            FROM notices n
            JOIN zones z ON z.notice_id = n.id AND z.code = %s
            JOIN sous_zones sz ON sz.zone_id = z.id AND sz.code = %s
            WHERE n.statut != 'supprime' AND sz.valeur LIKE %s {excl_clause}
            ORDER BY n.id DESC
            LIMIT %s OFFSET %s
        """
        cur.execute(search_sql, (zone_code, sz_code, like_term, *excl_params, maximum, start - 1))
        ids = [r["id"] for r in cur.fetchall()]
    else:
        count_sql = f"""
            SELECT COUNT(DISTINCT n.id) AS cnt
            FROM notices n
            JOIN zones z ON z.notice_id = n.id
            JOIN sous_zones sz ON sz.zone_id = z.id
            WHERE n.statut != 'supprime' AND sz.valeur LIKE %s {excl_clause}
        """
        cur.execute(count_sql, (like_term, *excl_params))
        total = cur.fetchone()["cnt"]

        search_sql = f"""
            SELECT DISTINCT n.id
            FROM notices n
            JOIN zones z ON z.notice_id = n.id
            JOIN sous_zones sz ON sz.zone_id = z.id
            WHERE n.statut != 'supprime' AND sz.valeur LIKE %s {excl_clause}
            ORDER BY n.id DESC
            LIMIT %s OFFSET %s
        """
        cur.execute(search_sql, (like_term, maximum, start - 1))
        ids = [r["id"] for r in cur.fetchall()]

    cur.close()
    return total, ids


# ── Endpoints ────────────────────────────────────────────────────────────────

@router.get("", response_class=Response, summary="Recherche SRU", description="Endpoint SRU (Search/Retrieve via URL). Retourne les notices en MarcXML ou Dublin Core.")
def sru_endpoint(
    request: Request,
    operation: str = Query("explain"),
    query: Optional[str] = Query(None),
    maximumRecords: int = Query(10),
    startRecord: int = Query(1),
    recordSchema: str = Query("dc"),
    version: str = Query("1.2"),
    conn=Depends(get_db),
):
    """SRU 1.2 endpoint — supports searchRetrieve and explain operations."""

    if operation == "explain":
        return _handle_explain(request)

    if operation == "searchRetrieve":
        return _handle_search(conn, query, maximumRecords, startRecord, recordSchema)

    # Unknown operation
    xml = _diagnostic(
        "info:srw/diagnostic/1/4",
        "Unsupported operation",
        f"Operation '{operation}' is not supported. Use 'searchRetrieve' or 'explain'.",
    )
    return Response(content=xml, media_type="application/xml")


def _handle_explain(request: Request) -> Response:
    """Return SRU explain response with server capabilities."""
    host = request.headers.get("host", "localhost")
    # Strip port if present for display
    display_host = host.split(":")[0] if ":" in host else host

    xml = f"""{XML_HEADER}
<explainResponse xmlns="{SRU_NS}">
  <version>1.2</version>
  <record>
    <recordSchema>http://explain.z3950.org/dtd/2.0/</recordSchema>
    <recordData>
      <explain xmlns="{EXPLAIN_NS}">
        <serverInfo protocol="SRU" version="1.2">
          <host>{_esc(display_host)}</host>
          <port>443</port>
          <database>quadrisigb</database>
        </serverInfo>
        <databaseInfo>
          <title lang="fr">QuadriSIGB - Catalogue</title>
          <description lang="fr">Catalogue de la bibliothèque</description>
        </databaseInfo>
        <indexInfo>
          <index>
            <title>Title</title>
            <map><name set="dc">title</name></map>
          </index>
          <index>
            <title>Creator</title>
            <map><name set="dc">creator</name></map>
          </index>
          <index>
            <title>Subject</title>
            <map><name set="dc">subject</name></map>
          </index>
          <index>
            <title>Identifier</title>
            <map><name set="dc">identifier</name></map>
          </index>
          <index>
            <title>Anywhere</title>
            <map><name set="cql">anywhere</name></map>
          </index>
        </indexInfo>
        <schemaInfo>
          <schema name="dc" identifier="info:srw/schema/1/dc-v1.1">Dublin Core</schema>
          <schema name="unimarc" identifier="info:srw/schema/1/marcxml-v1.1">UNIMARC XML</schema>
        </schemaInfo>
      </explain>
    </recordData>
  </record>
</explainResponse>"""
    return Response(content=xml, media_type="application/xml")


def _handle_search(
    conn, query: Optional[str], maximum_records: int, start_record: int, record_schema: str
) -> Response:
    """Handle searchRetrieve operation."""

    # Validate parameters
    if query is None:
        xml = _diagnostic(
            "info:srw/diagnostic/1/7",
            "Mandatory parameter not supplied",
            "query",
        )
        return Response(content=xml, media_type="application/xml")

    maximum_records = max(1, min(maximum_records, 100))
    start_record = max(1, start_record)
    record_schema = record_schema.lower().strip()
    if record_schema not in ("dc", "unimarc"):
        record_schema = "dc"

    # Parse CQL
    index, term = _parse_cql(query)

    # Search
    total, notice_ids = _search_notices(conn, index, term, start_record, maximum_records)

    # Load zone data for found notices
    zones_map = _load_zones(conn, notice_ids)

    # Build records
    records_xml = ""
    for i, nid in enumerate(notice_ids):
        pos = start_record + i
        zones_data = zones_map.get(nid, [])
        if record_schema == "unimarc":
            records_xml += "\n" + _build_unimarc_record(zones_data, pos)
        else:
            records_xml += "\n" + _build_dc_record(zones_data, pos)

    xml = f"""{XML_HEADER}
<searchRetrieveResponse xmlns="{SRU_NS}">
  <version>1.2</version>
  <numberOfRecords>{total}</numberOfRecords>
  <records>{records_xml}
  </records>
</searchRetrieveResponse>"""

    return Response(content=xml, media_type="application/xml")
