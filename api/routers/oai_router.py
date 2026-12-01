"""OAI-PMH 2.0 server — Open Archives Initiative Protocol for Metadata Harvesting.

Public endpoint (no authentication) for interoperability with BDP, portals, and aggregators.
Supports all 6 OAI-PMH verbs: Identify, ListMetadataFormats, ListSets,
ListIdentifiers, ListRecords, GetRecord.
"""

from fastapi import APIRouter, Query, Request, Depends
from fastapi.responses import Response
from typing import Optional
from xml.sax.saxutils import escape as xml_escape
from db import get_db
import json
import base64
from datetime import datetime

from routers.sru_router import (
    _esc,
    _get_excluded_agencies,
    _exclusion_clause,
    _load_zones,
    DC_MAPPING,
    MARC_NS,
)
from services import entites_relations
from services import historique_catalogage as hist

router = APIRouter(prefix="/api/oai", tags=["oai-pmh"])

OAI_NS = "http://www.openarchives.org/OAI/2.0/"
OAI_DC_NS = "http://www.openarchives.org/OAI/2.0/oai_dc/"
DC_NS = "http://purl.org/dc/elements/1.1/"
XSI_NS = "http://www.w3.org/2001/XMLSchema-instance"

# Modèle entités-relations : l'entrepôt diffuse la même projection que l'export
# notice par notice — œuvre, réalisation, édition matérielle et exemplaires —
# dans le vocabulaire de description bibliographique de la Bibliothèque du
# Congrès. Le préfixe est celui que les moissonneurs attendent pour ce modèle.
ENTITES_PREFIX = "bibframe"
ENTITES_NS = "http://id.loc.gov/ontologies/bibframe/"
ENTITES_SCHEMA = "https://id.loc.gov/ontologies/bibframe.rdf"

XML_HEADER = '<?xml version="1.0" encoding="UTF-8"?>'

PAGE_SIZE = 100

FORMATS_SUPPORTES = ("oai_dc", "unimarc", ENTITES_PREFIX)

VALID_VERBS = {"Identify", "ListMetadataFormats", "ListSets", "ListIdentifiers", "ListRecords", "GetRecord"}

# ── OAI-PMH XML envelope ───────────────────────────────────────────────────────

def _response_date() -> str:
    return datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")


def _oai_envelope(request_url: str, verb: Optional[str], attrs: str, inner: str) -> str:
    verb_attr = f' verb="{_esc(verb)}"' if verb else ""
    return f"""{XML_HEADER}
<OAI-PMH xmlns="{OAI_NS}"
         xmlns:xsi="{XSI_NS}"
         xsi:schemaLocation="{OAI_NS} http://www.openarchives.org/OAI/2.0/OAI-PMH.xsd">
  <responseDate>{_response_date()}</responseDate>
  <request{verb_attr}{attrs}>{_esc(request_url)}</request>
{inner}
</OAI-PMH>"""


def _oai_error(request_url: str, verb: Optional[str], code: str, message: str) -> Response:
    inner = f'  <error code="{_esc(code)}">{_esc(message)}</error>'
    xml = _oai_envelope(request_url, verb, "", inner)
    return Response(content=xml, media_type="application/xml")


# ── Dublin Core record (OAI-PMH format) ────────────────────────────────────────

def _build_oai_dc(zones_data: list) -> str:
    """Build oai_dc:dc XML from zones data."""
    dc_fields: dict[str, list[str]] = {}
    for zone_code, sz_code, dc_element in DC_MAPPING:
        for z in zones_data:
            if z["code"] == zone_code:
                for sz in z["sous_zones"]:
                    if sz["code"] == sz_code and sz["valeur"]:
                        dc_fields.setdefault(dc_element, []).append(sz["valeur"])

    if "creator" in dc_fields:
        seen = set()
        unique = []
        for v in dc_fields["creator"]:
            if v not in seen:
                seen.add(v)
                unique.append(v)
        dc_fields["creator"] = unique

    inner = ""
    for elem in ["title", "creator", "subject", "description", "publisher",
                  "date", "type", "identifier", "language"]:
        for val in dc_fields.get(elem, []):
            inner += f"\n            <dc:{elem}>{_esc(val)}</dc:{elem}>"

    return f"""        <oai_dc:dc
            xmlns:oai_dc="{OAI_DC_NS}"
            xmlns:dc="{DC_NS}"
            xmlns:xsi="{XSI_NS}"
            xsi:schemaLocation="{OAI_DC_NS} http://www.openarchives.org/OAI/2.0/oai_dc.xsd">{inner}
        </oai_dc:dc>"""


def _build_oai_unimarc(zones_data: list) -> str:
    """Build MARC XML from zones data for OAI-PMH."""
    fields = ""
    for z in zones_data:
        ind1 = _esc(z.get("ind1", " ") or " ")
        ind2 = _esc(z.get("ind2", " ") or " ")
        subfields = ""
        for sz in z["sous_zones"]:
            if sz["valeur"]:
                subfields += f'\n            <subfield code="{_esc(sz["code"])}">{_esc(sz["valeur"])}</subfield>'
        if subfields:
            fields += f"""
          <datafield tag="{_esc(z['code'])}" ind1="{ind1}" ind2="{ind2}">{subfields}
          </datafield>"""

    return f"""        <record xmlns="{MARC_NS}">
          <leader>     nam  22     4500</leader>{fields}
        </record>"""


# ── Entités-relations (modèle œuvre / réalisation / édition / exemplaire) ──────

def _charger_exemplaires(conn, notice_ids: list) -> dict:
    """Exemplaires des notices d'une page, avec le nom de leur bibliothèque."""
    if not notice_ids:
        return {}
    fmt = ",".join(["%s"] * len(notice_ids))
    cur = conn.cursor(dictionary=True)
    cur.execute(f"""
        SELECT e.id, e.notice_id, e.cote, e.code_barres AS code_barre, s.nom AS site_nom
        FROM exemplaires e
        LEFT JOIN sites s ON s.id = e.site_id
        WHERE e.notice_id IN ({fmt})
        ORDER BY e.notice_id, e.id
    """, notice_ids)
    par_notice: dict = {}
    for ligne in cur.fetchall():
        par_notice.setdefault(ligne["notice_id"], []).append(ligne)
    cur.close()
    return par_notice


def _build_oai_entites(notice_id: int, type_doc, zones_data: list,
                       exemplaires: list, base: str) -> str:
    """Projette une notice en entités reliées et l'écrit en données liées.

    La projection est celle du service d'export : l'entrepôt ne réinvente pas un
    second modèle, il diffuse celui que le catalogue produit déjà.
    """
    notice = {"id": notice_id, "type_doc": type_doc, "zones": zones_data,
              "exemplaires": exemplaires or []}
    entites = entites_relations.entites_depuis_notice(notice)
    rdf = entites_relations.en_rdf_xml(entites, base, declaration=False)
    return "\n".join("        " + ligne for ligne in rdf.split("\n"))


def _base_entites(request: Request, conn) -> str:
    """Racine des adresses des entités : celle du produit, sinon celle de l'appel."""
    scheme = request.headers.get("x-forwarded-proto", request.url.scheme)
    host = request.headers.get("host", "localhost")
    return entites_relations.base_reglee(conn, defaut=f"{scheme}://{host}/entites")


# ── Resumption tokens ──────────────────────────────────────────────────────────

def _encode_token(offset: int, metadata_prefix: str, from_date: Optional[str],
                  until_date: Optional[str], set_spec: Optional[str]) -> str:
    payload = {
        "o": offset,
        "p": metadata_prefix,
    }
    if from_date:
        payload["f"] = from_date
    if until_date:
        payload["u"] = until_date
    if set_spec:
        payload["s"] = set_spec
    return base64.b64encode(json.dumps(payload).encode()).decode()


def _decode_token(token: str) -> Optional[dict]:
    try:
        data = json.loads(base64.b64decode(token))
        return {
            "offset": data["o"],
            "metadataPrefix": data["p"],
            "from": data.get("f"),
            "until": data.get("u"),
            "set": data.get("s"),
        }
    except Exception:
        return None


# ── Query helpers ──────────────────────────────────────────────────────────────

def _parse_set(set_spec: Optional[str]):
    """Parse set spec into (type, value). E.g. 'site:1' -> ('site', '1')."""
    if not set_spec or ":" not in set_spec:
        return None, None
    parts = set_spec.split(":", 1)
    return parts[0], parts[1]


def _build_where_and_params(conn, from_date: Optional[str], until_date: Optional[str],
                             set_spec: Optional[str]):
    """Build WHERE clauses and params for notice queries."""
    excluded = _get_excluded_agencies(conn)
    excl_clause = _exclusion_clause(excluded)
    params: list = []

    where = "n.statut != 'supprime'"

    if from_date:
        where += " AND n.updated_at >= %s"
        params.append(from_date)
    if until_date:
        where += " AND n.updated_at <= %s"
        params.append(until_date)

    set_type, set_value = _parse_set(set_spec)
    join_clause = ""
    if set_type == "site" and set_value:
        join_clause = " JOIN exemplaires ex ON ex.notice_id = n.id"
        where += " AND ex.site_id = %s"
        params.append(set_value)
    elif set_type == "type" and set_value:
        where += " AND n.type_doc = %s"
        params.append(set_value)

    # Add exclusion
    if excluded:
        where += " " + excl_clause.strip()
        params.extend(excluded)

    return join_clause, where, params


def _get_notice_headers(conn, from_date: Optional[str], until_date: Optional[str],
                        set_spec: Optional[str], offset: int, limit: int):
    """Query notice headers. Returns (total, list of {id, updated_at, type_doc, site_ids}).

    La liste réunit les notices vivantes et les notices supprimées, dans le même
    ordre chronologique et sous la même pagination. Sans cette réunion, un
    moissonneur qui interroge le service depuis sa dernière visite recevrait les
    nouveautés mais ignorerait tout des disparitions, et garderait indéfiniment
    dans son propre catalogue des notices qui n'existent plus ici."""
    join_clause, where, params = _build_where_and_params(conn, from_date, until_date, set_spec)
    set_type, set_value = _parse_set(set_spec)
    sql_suppr, params_suppr = hist.sql_notices_supprimees(from_date, until_date, set_type, set_value)

    vivantes = (f"SELECT DISTINCT n.id, n.updated_at, n.type_doc, 0 AS deleted "
                f"FROM notices n{join_clause} WHERE {where}")
    union = f"({vivantes}) UNION ALL ({sql_suppr})"
    tous_params = [*params, *params_suppr]

    cur = conn.cursor(dictionary=True)

    # Count
    cur.execute(f"SELECT COUNT(*) AS cnt FROM ({union}) t", tous_params)
    total = cur.fetchone()["cnt"]

    # Fetch page
    cur.execute(
        f"SELECT * FROM ({union}) t ORDER BY t.updated_at, t.id LIMIT %s OFFSET %s",
        [*tous_params, limit, offset],
    )
    rows = cur.fetchall()
    notice_ids = [r["id"] for r in rows]

    # Get site_ids for each notice (via exemplaires)
    site_map: dict[int, list[int]] = {}
    if notice_ids:
        fmt = ",".join(["%s"] * len(notice_ids))
        cur.execute(f"SELECT DISTINCT notice_id, site_id FROM exemplaires WHERE notice_id IN ({fmt})", notice_ids)
        for r in cur.fetchall():
            site_map.setdefault(r["notice_id"], []).append(r["site_id"])

    # Bibliothèques d'une notice supprimée : les exemplaires ont disparu avec
    # elle, la trace de suppression est la seule à savoir où elle se trouvait.
    ids_supprimees = [r["id"] for r in rows if r.get("deleted")]
    if ids_supprimees:
        fmt = ",".join(["%s"] * len(ids_supprimees))
        cur.execute(
            f"SELECT DISTINCT notice_id, site_id FROM notice_hist "
            f"WHERE notice_id IN ({fmt}) AND site_id IS NOT NULL "
            f"AND action IN ('suppression','suppression_exemplaire')",
            ids_supprimees)
        for r in cur.fetchall():
            deja = site_map.setdefault(r["notice_id"], [])
            if r["site_id"] not in deja:
                deja.append(r["site_id"])

    cur.close()

    headers = []
    for r in rows:
        nid = r["id"]
        datestamp = r["updated_at"].strftime("%Y-%m-%dT%H:%M:%SZ") if r["updated_at"] else "2026-01-01T00:00:00Z"
        headers.append({
            "id": nid,
            "datestamp": datestamp,
            "type_doc": r["type_doc"],
            "site_ids": site_map.get(nid, []),
            "deleted": bool(r.get("deleted")),
        })

    return total, headers


def _header_xml(h: dict) -> str:
    """Build <header> XML for a notice.

    Une notice supprimée porte l'attribut status="deleted" : c'est le seul
    signal que le protocole prévoit pour dire à un moissonneur de retirer la
    notice de son propre catalogue."""
    sets = ""
    for sid in h["site_ids"]:
        sets += f"\n        <setSpec>site:{sid}</setSpec>"
    if h["type_doc"]:
        sets += f"\n        <setSpec>type:{_esc(h['type_doc'])}</setSpec>"
    statut = ' status="deleted"' if h.get("deleted") else ""
    return f"""      <header{statut}>
        <identifier>oai:quadrisigb:notice:{h['id']}</identifier>
        <datestamp>{h['datestamp']}</datestamp>{sets}
      </header>"""


def _resumption_xml(total: int, offset: int, page_size: int,
                    metadata_prefix: str, from_date: Optional[str],
                    until_date: Optional[str], set_spec: Optional[str]) -> str:
    next_offset = offset + page_size
    if next_offset >= total:
        # Final page: empty token signals end
        return f'    <resumptionToken completeListSize="{total}" cursor="{offset}"/>'
    token = _encode_token(next_offset, metadata_prefix, from_date, until_date, set_spec)
    return f'    <resumptionToken completeListSize="{total}" cursor="{offset}">{token}</resumptionToken>'


# ── Identifier parsing ─────────────────────────────────────────────────────────

def _parse_identifier(identifier: str) -> Optional[int]:
    """Parse 'oai:quadrisigb:notice:123' and return 123."""
    prefix = "oai:quadrisigb:notice:"
    if identifier and identifier.startswith(prefix):
        try:
            return int(identifier[len(prefix):])
        except ValueError:
            pass
    return None


# ── Request URL helper ─────────────────────────────────────────────────────────

def _request_url(request: Request) -> str:
    """Get the base request URL (without query string)."""
    scheme = request.headers.get("x-forwarded-proto", request.url.scheme)
    host = request.headers.get("host", "localhost")
    return f"{scheme}://{host}/api/oai"


# ── Verb handlers ──────────────────────────────────────────────────────────────

def _handle_identify(request: Request, conn) -> Response:
    url = _request_url(request)
    # Get admin email from parametres_globaux or fallback
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='admin_email'")
    row = cur.fetchone()
    cur.close()
    admin_email = row[0] if row and row[0] else "admin@quadrisigb.local"

    # deletedRecord = persistent : les traces de suppression sont conservées sans
    # limite de durée. La table `notice_hist` n'est jamais purgée et aucune clé
    # étrangère ne l'efface avec la notice, donc l'entrepôt peut répondre à un
    # moissonneur qui revient après des années d'absence. Cette déclaration
    # engage l'exploitation : mettre en place une purge de l'historique
    # obligerait à repasser à « transient ».
    inner = f"""  <Identify>
    <repositoryName>QuadriSIGB</repositoryName>
    <baseURL>{_esc(url)}</baseURL>
    <protocolVersion>2.0</protocolVersion>
    <earliestDatestamp>2026-01-01T00:00:00Z</earliestDatestamp>
    <deletedRecord>persistent</deletedRecord>
    <granularity>YYYY-MM-DDThh:mm:ssZ</granularity>
    <adminEmail>{_esc(admin_email)}</adminEmail>
  </Identify>"""
    xml = _oai_envelope(url, "Identify", "", inner)
    return Response(content=xml, media_type="application/xml")


def _handle_list_metadata_formats(request: Request, identifier: Optional[str], conn) -> Response:
    url = _request_url(request)

    # If identifier is given, check it exists
    if identifier:
        nid = _parse_identifier(identifier)
        if nid is None:
            return _oai_error(url, "ListMetadataFormats", "idDoesNotExist",
                              f"Identifier '{identifier}' is not valid")
        cur = conn.cursor()
        cur.execute("SELECT id FROM notices WHERE id = %s AND statut != 'supprime'", (nid,))
        connue = cur.fetchone() is not None
        cur.close()
        # Un identifiant de notice supprimée reste un identifiant connu de
        # l'entrepôt : répondre « inconnu » laisserait croire au moissonneur
        # qu'il s'est trompé d'identifiant.
        if not connue and not hist.notice_supprimee(conn, nid):
            return _oai_error(url, "ListMetadataFormats", "idDoesNotExist",
                              f"No record found for identifier '{identifier}'")

    attrs = ""
    if identifier:
        attrs = f' identifier="{_esc(identifier)}"'

    inner = f"""  <ListMetadataFormats>
    <metadataFormat>
      <metadataPrefix>oai_dc</metadataPrefix>
      <schema>http://www.openarchives.org/OAI/2.0/oai_dc.xsd</schema>
      <metadataNamespace>http://www.openarchives.org/OAI/2.0/oai_dc/</metadataNamespace>
    </metadataFormat>
    <metadataFormat>
      <metadataPrefix>unimarc</metadataPrefix>
      <schema>http://www.loc.gov/standards/marcxml/schema/MARC21slim.xsd</schema>
      <metadataNamespace>http://www.loc.gov/MARC21/slim</metadataNamespace>
    </metadataFormat>
    <metadataFormat>
      <metadataPrefix>{ENTITES_PREFIX}</metadataPrefix>
      <schema>{ENTITES_SCHEMA}</schema>
      <metadataNamespace>{ENTITES_NS}</metadataNamespace>
    </metadataFormat>
  </ListMetadataFormats>"""
    xml = _oai_envelope(url, "ListMetadataFormats", attrs, inner)
    return Response(content=xml, media_type="application/xml")


def _handle_list_sets(request: Request, conn) -> Response:
    url = _request_url(request)
    cur = conn.cursor(dictionary=True)

    # Site sets
    cur.execute("SELECT id, nom FROM sites WHERE actif = 1 ORDER BY id")
    sites = cur.fetchall()

    # Type_doc sets from notices enum values
    type_docs = ['monographie', 'periodique', 'dvd', 'numerique', 'manuscrit', 'carte']

    cur.close()

    sets_xml = ""
    for s in sites:
        sets_xml += f"""
    <set>
      <setSpec>site:{s['id']}</setSpec>
      <setName>{_esc(s['nom'])}</setName>
    </set>"""

    for td in type_docs:
        sets_xml += f"""
    <set>
      <setSpec>type:{_esc(td)}</setSpec>
      <setName>{_esc(td.capitalize())}</setName>
    </set>"""

    inner = f"  <ListSets>{sets_xml}\n  </ListSets>"
    xml = _oai_envelope(url, "ListSets", "", inner)
    return Response(content=xml, media_type="application/xml")


def _handle_list_identifiers(request: Request, conn,
                              metadata_prefix: Optional[str],
                              from_date: Optional[str],
                              until_date: Optional[str],
                              set_spec: Optional[str],
                              resumption_token: Optional[str]) -> Response:
    url = _request_url(request)

    # Handle resumption token
    if resumption_token:
        decoded = _decode_token(resumption_token)
        if decoded is None:
            return _oai_error(url, "ListIdentifiers", "badResumptionToken",
                              "Invalid or expired resumption token")
        metadata_prefix = decoded["metadataPrefix"]
        from_date = decoded["from"]
        until_date = decoded["until"]
        set_spec = decoded["set"]
        offset = decoded["offset"]
    else:
        offset = 0
        if not metadata_prefix:
            return _oai_error(url, "ListIdentifiers", "badArgument",
                              "Missing required argument 'metadataPrefix'")
        if metadata_prefix not in FORMATS_SUPPORTES:
            return _oai_error(url, "ListIdentifiers", "cannotDisseminateFormat",
                              f"Metadata format '{metadata_prefix}' is not supported")

    total, headers = _get_notice_headers(conn, from_date, until_date, set_spec, offset, PAGE_SIZE)

    if total == 0:
        return _oai_error(url, "ListIdentifiers", "noRecordsMatch",
                          "No records match the given criteria")

    attrs = f' metadataPrefix="{_esc(metadata_prefix)}"'
    if from_date:
        attrs += f' from="{_esc(from_date)}"'
    if until_date:
        attrs += f' until="{_esc(until_date)}"'
    if set_spec:
        attrs += f' set="{_esc(set_spec)}"'

    headers_xml = ""
    for h in headers:
        headers_xml += "\n" + _header_xml(h)

    resumption = ""
    if total > PAGE_SIZE:
        resumption = "\n" + _resumption_xml(total, offset, PAGE_SIZE, metadata_prefix,
                                             from_date, until_date, set_spec)

    inner = f"  <ListIdentifiers>{headers_xml}\n{resumption}\n  </ListIdentifiers>"
    xml = _oai_envelope(url, "ListIdentifiers", attrs, inner)
    return Response(content=xml, media_type="application/xml")


def _handle_list_records(request: Request, conn,
                          metadata_prefix: Optional[str],
                          from_date: Optional[str],
                          until_date: Optional[str],
                          set_spec: Optional[str],
                          resumption_token: Optional[str]) -> Response:
    url = _request_url(request)

    # Handle resumption token
    if resumption_token:
        decoded = _decode_token(resumption_token)
        if decoded is None:
            return _oai_error(url, "ListRecords", "badResumptionToken",
                              "Invalid or expired resumption token")
        metadata_prefix = decoded["metadataPrefix"]
        from_date = decoded["from"]
        until_date = decoded["until"]
        set_spec = decoded["set"]
        offset = decoded["offset"]
    else:
        offset = 0
        if not metadata_prefix:
            return _oai_error(url, "ListRecords", "badArgument",
                              "Missing required argument 'metadataPrefix'")
        if metadata_prefix not in FORMATS_SUPPORTES:
            return _oai_error(url, "ListRecords", "cannotDisseminateFormat",
                              f"Metadata format '{metadata_prefix}' is not supported")

    total, headers = _get_notice_headers(conn, from_date, until_date, set_spec, offset, PAGE_SIZE)

    if total == 0:
        return _oai_error(url, "ListRecords", "noRecordsMatch",
                          "No records match the given criteria")

    # Load zones for metadata (les notices supprimées n'en ont plus)
    notice_ids = [h["id"] for h in headers if not h.get("deleted")]
    zones_map = _load_zones(conn, notice_ids) if notice_ids else {}
    # Le modèle entités-relations descend jusqu'aux exemplaires : ils sont
    # chargés en une requête pour toute la page, et seulement pour ce format.
    exemplaires_map: dict = {}
    base_entites = ""
    if metadata_prefix == ENTITES_PREFIX:
        exemplaires_map = _charger_exemplaires(conn, notice_ids)
        base_entites = _base_entites(request, conn)

    attrs = f' metadataPrefix="{_esc(metadata_prefix)}"'
    if from_date:
        attrs += f' from="{_esc(from_date)}"'
    if until_date:
        attrs += f' until="{_esc(until_date)}"'
    if set_spec:
        attrs += f' set="{_esc(set_spec)}"'

    records_xml = ""
    for h in headers:
        # Une notice supprimée se réduit à son en-tête : le protocole interdit
        # d'accompagner un status="deleted" de métadonnées, et il n'en reste
        # d'ailleurs aucune à servir.
        if h.get("deleted"):
            records_xml += f"""
    <record>
{_header_xml(h)}
    </record>"""
            continue

        zones_data = zones_map.get(h["id"], [])
        if metadata_prefix == "unimarc":
            metadata_xml = _build_oai_unimarc(zones_data)
        elif metadata_prefix == ENTITES_PREFIX:
            metadata_xml = _build_oai_entites(h["id"], h.get("type_doc"), zones_data,
                                              exemplaires_map.get(h["id"], []),
                                              base_entites)
        else:
            metadata_xml = _build_oai_dc(zones_data)

        records_xml += f"""
    <record>
{_header_xml(h)}
      <metadata>
{metadata_xml}
      </metadata>
    </record>"""

    resumption = ""
    if total > PAGE_SIZE:
        resumption = "\n" + _resumption_xml(total, offset, PAGE_SIZE, metadata_prefix,
                                             from_date, until_date, set_spec)

    inner = f"  <ListRecords>{records_xml}\n{resumption}\n  </ListRecords>"
    xml = _oai_envelope(url, "ListRecords", attrs, inner)
    return Response(content=xml, media_type="application/xml")


def _handle_get_record(request: Request, conn,
                        identifier: Optional[str],
                        metadata_prefix: Optional[str]) -> Response:
    url = _request_url(request)

    if not identifier:
        return _oai_error(url, "GetRecord", "badArgument",
                          "Missing required argument 'identifier'")
    if not metadata_prefix:
        return _oai_error(url, "GetRecord", "badArgument",
                          "Missing required argument 'metadataPrefix'")
    if metadata_prefix not in FORMATS_SUPPORTES:
        return _oai_error(url, "GetRecord", "cannotDisseminateFormat",
                          f"Metadata format '{metadata_prefix}' is not supported")

    nid = _parse_identifier(identifier)
    if nid is None:
        return _oai_error(url, "GetRecord", "idDoesNotExist",
                          f"Identifier '{identifier}' is not valid")

    # Check notice exists and is not excluded
    excluded = _get_excluded_agencies(conn)
    excl_clause = _exclusion_clause(excluded)
    excl_params = tuple(excluded) if excluded else ()

    cur = conn.cursor(dictionary=True)
    cur.execute(
        f"SELECT n.id, n.updated_at, n.type_doc FROM notices n WHERE n.id = %s AND n.statut != 'supprime' {excl_clause}",
        (nid, *excl_params),
    )
    row = cur.fetchone()
    if not row:
        cur.close()
        # Notice absente du catalogue : si elle y a été et qu'elle en est sortie,
        # on répond par un en-tête de suppression plutôt que par une erreur.
        # C'est exactement ce qu'un moissonneur attend pour se mettre à jour.
        trace = hist.notice_supprimee(conn, nid)
        if trace:
            cur2 = conn.cursor(dictionary=True)
            cur2.execute("SELECT DISTINCT site_id FROM notice_hist WHERE notice_id=%s "
                         "AND site_id IS NOT NULL "
                         "AND action IN ('suppression','suppression_exemplaire')", (nid,))
            sites = [r["site_id"] for r in cur2.fetchall()]
            cur2.close()
            h = {
                "id": nid,
                "datestamp": trace["supprimee_le"].strftime("%Y-%m-%dT%H:%M:%SZ"),
                "type_doc": trace.get("type_doc"),
                "site_ids": sites,
                "deleted": True,
            }
            attrs = f' identifier="{_esc(identifier)}" metadataPrefix="{_esc(metadata_prefix)}"'
            inner = f"""  <GetRecord>
    <record>
{_header_xml(h)}
    </record>
  </GetRecord>"""
            return Response(content=_oai_envelope(url, "GetRecord", attrs, inner),
                            media_type="application/xml")
        return _oai_error(url, "GetRecord", "idDoesNotExist",
                          f"No record found for identifier '{identifier}'")

    # Get site_ids
    cur.execute("SELECT DISTINCT site_id FROM exemplaires WHERE notice_id = %s", (nid,))
    site_ids = [r["site_id"] for r in cur.fetchall()]
    cur.close()

    datestamp = row["updated_at"].strftime("%Y-%m-%dT%H:%M:%SZ") if row["updated_at"] else "2026-01-01T00:00:00Z"
    h = {
        "id": nid,
        "datestamp": datestamp,
        "type_doc": row["type_doc"],
        "site_ids": site_ids,
    }

    zones_map = _load_zones(conn, [nid])
    zones_data = zones_map.get(nid, [])

    if metadata_prefix == "unimarc":
        metadata_xml = _build_oai_unimarc(zones_data)
    elif metadata_prefix == ENTITES_PREFIX:
        metadata_xml = _build_oai_entites(nid, row["type_doc"], zones_data,
                                          _charger_exemplaires(conn, [nid]).get(nid, []),
                                          _base_entites(request, conn))
    else:
        metadata_xml = _build_oai_dc(zones_data)

    attrs = f' identifier="{_esc(identifier)}" metadataPrefix="{_esc(metadata_prefix)}"'

    inner = f"""  <GetRecord>
    <record>
{_header_xml(h)}
      <metadata>
{metadata_xml}
      </metadata>
    </record>
  </GetRecord>"""
    xml = _oai_envelope(url, "GetRecord", attrs, inner)
    return Response(content=xml, media_type="application/xml")


# ── Main endpoint ──────────────────────────────────────────────────────────────

@router.get("", response_class=Response, summary="OAI-PMH", description="Endpoint OAI-PMH pour le moissonnage de métadonnées. Verbes : Identify, ListRecords, GetRecord, ListSets, ListMetadataFormats.")
def oai_endpoint(
    request: Request,
    verb: Optional[str] = Query(None),
    identifier: Optional[str] = Query(None),
    metadataPrefix: Optional[str] = Query(None),
    resumptionToken: Optional[str] = Query(None),
    conn=Depends(get_db),
):
    """OAI-PMH 2.0 endpoint — supports all 6 verbs."""
    url = _request_url(request)

    # Extract from/until/set from query params ('from' is a Python keyword)
    from_date = request.query_params.get("from")
    until_date = request.query_params.get("until")
    set_spec = request.query_params.get("set")

    if not verb:
        return _oai_error(url, None, "badVerb", "Missing required argument 'verb'")

    if verb not in VALID_VERBS:
        return _oai_error(url, None, "badVerb",
                          f"Verb '{verb}' is not a legal OAI-PMH verb")

    if verb == "Identify":
        return _handle_identify(request, conn)

    if verb == "ListMetadataFormats":
        return _handle_list_metadata_formats(request, identifier, conn)

    if verb == "ListSets":
        return _handle_list_sets(request, conn)

    if verb == "ListIdentifiers":
        return _handle_list_identifiers(request, conn, metadataPrefix,
                                         from_date, until_date, set_spec, resumptionToken)

    if verb == "ListRecords":
        return _handle_list_records(request, conn, metadataPrefix,
                                     from_date, until_date, set_spec, resumptionToken)

    if verb == "GetRecord":
        return _handle_get_record(request, conn, identifier, metadataPrefix)

    return _oai_error(url, verb, "badVerb", "Unsupported verb")
