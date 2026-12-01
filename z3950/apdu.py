"""
APDU Z39.50 v3 — sous-ensemble serveur : Init, Search, Present, Close.

Décode les requêtes entrantes (dont la requête RPN Type-1 / jeu d'attributs
Bib-1) et encode les réponses. S'appuie sur le codec BER (ber.py).

Tags (classe context) des PDU : initRequest=20, initResponse=21, searchRequest=22,
searchResponse=23, presentRequest=24, presentResponse=25, close=48.
"""
from __future__ import annotations
import ber

# OID de syntaxes d'enregistrement (Z39.50)
OID_BIB1 = [1, 2, 840, 10003, 3, 1]
OID_UNIMARC = [1, 2, 840, 10003, 5, 1]
OID_USMARC = [1, 2, 840, 10003, 5, 10]
OID_MARC21 = [1, 2, 840, 10003, 5, 10]
OID_SUTRS = [1, 2, 840, 10003, 5, 101]
OID_XML = [1, 2, 840, 10003, 5, 109, 10]

# PDU : tags de classe CONTEXT (module Z39.50 IMPLICIT TAGS)
INIT_RQ, INIT_RS = 20, 21
SEARCH_RQ, SEARCH_RS = 22, 23
PRESENT_RQ, PRESENT_RS = 24, 25
CLOSE = 48


def _pdu(num: int, content: bytes) -> bytes:
    """Encode un PDU Z39.50 : tag de classe CONTEXT, constructed (module IMPLICIT TAGS)."""
    return ber.tlv(ber.CONTEXT, True, num, content)


def pdu_kind(buf: bytes) -> int:
    cls, _, num, _ = ber.read_tag(buf, 0)
    return num if cls == ber.CONTEXT else -1


# ── Décodage des requêtes ─────────────────────────────────────────────────────

def _children_map(content: bytes) -> dict:
    """Indexe les enfants context-tag d'un SEQUENCE par numéro de tag."""
    out = {}
    for cls, constructed, num, child in ber.iter_children(content):
        out.setdefault((cls, num), []).append((constructed, child))
    return out


def decode_init(buf: bytes) -> dict:
    _, _, _, content, _ = ber.read_tlv(buf, 0)
    m = _children_map(content)
    res = {"reference_id": None, "implementation_name": "", "preferred_message_size": 1048576}
    if (ber.CONTEXT, 2) in m:
        res["reference_id"] = m[(ber.CONTEXT, 2)][0][1]
    if (ber.CONTEXT, 5) in m:
        res["preferred_message_size"] = ber.dec_int(m[(ber.CONTEXT, 5)][0][1])
    if (ber.CONTEXT, 111) in m:
        res["implementation_name"] = m[(ber.CONTEXT, 111)][0][1].decode("utf-8", "replace")
    return res


def _parse_attrs_plus_term(content: bytes) -> dict:
    """[102] AttributesPlusTerm : { attributes [44] SEQ OF AttributeElement, term }."""
    use_attr = None
    relation = None
    term = ""
    for cls, constructed, num, child in ber.iter_children(content):
        if cls == ber.CONTEXT and num == 44:  # AttributeList
            for _, _, _, elem in ber.iter_children(child):
                a_type = a_val = None
                # AttributeElement ::= SEQUENCE { [120] type INT, value [121] INT | ... }
                for c2, cn2, n2, ch2 in ber.iter_children(elem):
                    if c2 == ber.CONTEXT and n2 == 120:
                        a_type = ber.dec_int(ch2)
                    elif c2 == ber.CONTEXT and n2 == 121:
                        a_val = ber.dec_int(ch2)
                if a_type == 1:      # use
                    use_attr = a_val
                elif a_type == 2:    # relation
                    relation = a_val
        elif cls == ber.CONTEXT and num == 45:  # term general (octet string)
            term = child.decode("utf-8", "replace")
    return {"use": use_attr, "relation": relation, "term": term}


def _parse_rpn_structure(content: bytes) -> dict:
    """RPNStructure CHOICE : op [0] EXPLICIT Operand, ou rpnRpnOp [1] (binaire).
    L'opérande attributesPlusTerm est lui-même tagué [102]."""
    for cls, constructed, num, child in ber.iter_children(content):
        if cls == ber.CONTEXT and num == 0:    # op [0] EXPLICIT Operand → on descend
            return _parse_rpn_structure(child)
        if cls == ber.CONTEXT and num == 102:  # AttributesPlusTerm
            return {"type": "term", **_parse_attrs_plus_term(child)}
        if cls == ber.CONTEXT and num == 1:  # rpnRpnOp
            parts = list(ber.iter_children(child))
            rpn1 = _parse_rpn_structure_from_tlv(parts[0])
            rpn2 = _parse_rpn_structure_from_tlv(parts[1])
            op = "and"
            if len(parts) >= 3:
                opc = parts[2][3]  # Operator [46] EXPLICIT CHOICE
                for oc, on, onum, _och in ber.iter_children(opc):
                    op = {0: "and", 1: "or", 2: "and-not"}.get(onum, "and")
                    break
            return {"type": "op", "op": op, "left": rpn1, "right": rpn2}
    return {"type": "term", "use": None, "relation": None, "term": ""}


def _parse_rpn_structure_from_tlv(tlv_tuple) -> dict:
    """Reconstruit le TLV brut d'un enfant pour le re-parser comme RPNStructure."""
    cls, constructed, num, child = tlv_tuple
    raw = ber.enc_tag(cls, constructed, num) + ber.enc_len(len(child)) + child
    return _parse_rpn_structure(raw)


def decode_search(buf: bytes) -> dict:
    _, _, _, content, _ = ber.read_tlv(buf, 0)
    res = {"reference_id": None, "result_set_name": "default", "databases": [], "rpn": None}
    for cls, constructed, num, child in ber.iter_children(content):
        if cls == ber.CONTEXT and num == 2:
            res["reference_id"] = child
        elif cls == ber.CONTEXT and num == 17:
            res["result_set_name"] = child.decode("utf-8", "replace")
        elif cls == ber.CONTEXT and num == 18:  # databaseNames SEQ OF [105]
            for c2, _, n2, ch2 in ber.iter_children(child):
                if n2 == 105:
                    res["databases"].append(ch2.decode("utf-8", "replace"))
        elif cls == ber.CONTEXT and num == 21:  # query (EXPLICIT)
            # contenu = Query CHOICE ; type-1 [1] IMPLICIT RPNQuery
            for c2, _, n2, ch2 in ber.iter_children(child):
                if n2 == 1:  # type-1 RPNQuery
                    # RPNQuery : [attributeSet OID] + RPNStructure
                    rpn_content = ch2
                    # sauter un éventuel OID de jeu d'attributs en tête
                    sub = list(ber.iter_children(ch2))
                    rebuilt = b""
                    for (sc, scon, sn, sch) in sub:
                        if sc == ber.UNIVERSAL and sn == ber.U_OID:
                            continue  # attributeSet, ignoré (Bib-1 supposé)
                        rebuilt += ber.enc_tag(sc, scon, sn) + ber.enc_len(len(sch)) + sch
                    res["rpn"] = _parse_rpn_structure(rebuilt)
                break
    return res


def decode_present(buf: bytes) -> dict:
    _, _, _, content, _ = ber.read_tlv(buf, 0)
    res = {"reference_id": None, "result_set_id": "default",
           "start": 1, "count": 1, "preferred_syntax": None}
    for cls, constructed, num, child in ber.iter_children(content):
        if cls == ber.CONTEXT and num == 2:
            res["reference_id"] = child
        elif cls == ber.CONTEXT and num == 31:
            res["result_set_id"] = child.decode("utf-8", "replace")
        elif cls == ber.CONTEXT and num == 30:
            res["start"] = ber.dec_int(child)
        elif cls == ber.CONTEXT and num == 29:
            res["count"] = ber.dec_int(child)
        elif cls == ber.CONTEXT and num == 104:
            res["preferred_syntax"] = ber.dec_oid(child)
    return res


# ── Encodage des réponses ─────────────────────────────────────────────────────

def _ref(reference_id: bytes | None) -> bytes:
    return ber.ctx_octets(2, reference_id) if reference_id else b""


def encode_init_response(reference_id, accept: bool = True,
                         impl_name="QuadriSIGB", impl_id="QSIGB",
                         impl_version="1.0", message_size=1048576) -> bytes:
    # protocolVersion : v1,v2,v3 (bits 0,1,2) ; options : search,present (bits 0,1)
    pv = ber.tlv(ber.CONTEXT, False, 3, ber.enc_bitstring_from_bits([0, 1, 2]))
    opts = ber.tlv(ber.CONTEXT, False, 4, ber.enc_bitstring_from_bits([0, 1]))
    body = b"".join([
        _ref(reference_id),
        pv, opts,
        ber.ctx_int(5, message_size),
        ber.ctx_int(6, message_size),
        ber.ctx_bool(12, accept),
        ber.ctx_str(110, impl_id),
        ber.ctx_str(111, impl_name),
        ber.ctx_str(112, impl_version),
    ])
    return _pdu(INIT_RS, body)


def _external_marc(oid: list[int], data: bytes) -> bytes:
    """EXTERNAL { direct-reference OID, encoding octet-aligned [1] OCTET STRING }."""
    direct = ber.tlv(ber.UNIVERSAL, False, ber.U_OID, ber.enc_oid_content(oid))
    encoding = ber.tlv(ber.CONTEXT, False, 1, data)  # octet-aligned [1] IMPLICIT
    return direct + encoding


def _name_plus_record(oid: list[int], data: bytes, dbname: str = "") -> bytes:
    """NamePlusRecord ::= SEQUENCE { name [0] IMPLICIT, record [1] EXPLICIT CHOICE {
       retrievalRecord [1] IMPLICIT EXTERNAL, surrogateDiagnostic [2], ... } }.
       Soit deux niveaux [1] : le wrapper EXPLICIT du champ record, puis le tag
       context [1] de retrievalRecord (qui remplace le tag natif EXTERNAL)."""
    retrieval = ber.tlv(ber.CONTEXT, True, 1, _external_marc(oid, data))  # retrievalRecord [1] IMPLICIT EXTERNAL
    record_field = ber.tlv(ber.CONTEXT, True, 1, retrieval)              # record [1] EXPLICIT
    name = ber.ctx_str(0, dbname) if dbname else b""
    return ber.tlv(ber.UNIVERSAL, True, ber.U_SEQUENCE, name + record_field)


def _response_records(records: list[tuple[list[int], bytes]], dbname: str = "") -> bytes:
    """records = liste de (oid_syntaxe, octets). responseRecords [28] SEQUENCE OF."""
    body = b"".join(_name_plus_record(oid, data, dbname) for oid, data in records)
    return ber.tlv(ber.CONTEXT, True, 28, body)


def encode_search_response(reference_id, result_count: int,
                           records: list | None = None, dbname: str = "") -> bytes:
    n_returned = len(records or [])
    body = b"".join([
        _ref(reference_id),
        ber.ctx_int(23, result_count),
        ber.ctx_int(24, n_returned),
        ber.ctx_int(25, n_returned + 1),
        ber.ctx_bool(22, True),     # searchStatus
        ber.ctx_int(27, 0),         # presentStatus = success
    ]) + (_response_records(records, dbname) if records else b"")
    return _pdu(SEARCH_RS, body)


def encode_present_response(reference_id, records: list, next_position: int,
                            present_status: int = 0, dbname: str = "") -> bytes:
    body = b"".join([
        _ref(reference_id),
        ber.ctx_int(24, len(records)),
        ber.ctx_int(25, next_position),
        ber.ctx_int(27, present_status),
    ]) + (_response_records(records, dbname) if records else b"")
    return _pdu(PRESENT_RS, body)


def encode_close(reference_id, reason: int = 0, info: str = "") -> bytes:
    body = _ref(reference_id) + ber.ctx_int(211, reason)
    if info:
        body += ber.ctx_str(3, info)
    return _pdu(CLOSE, body)
