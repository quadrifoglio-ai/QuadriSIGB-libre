"""Tests du codec BER, des APDU Z39.50 et de la sérialisation ISO 2709.

Pas de base ni de client réel requis (la validation bout-en-bout se fait avec
yaz-client contre le conteneur). Couvre l'encodage/décodage BER, le parsing
d'une requête RPN Type-1 et la sérialisation des enregistrements.

Usage : python -m unittest test_z3950.py
"""
import unittest
import ber
import apdu
import backend


class TestBER(unittest.TestCase):
    def test_int_roundtrip(self):
        for v in [0, 1, 127, 128, 255, 256, 65535, 1048576, -1, -128, -129]:
            self.assertEqual(ber.dec_int(ber.enc_int_content(v)), v)

    def test_long_tag(self):
        # tag 111 (implementationName) en forme longue
        raw = ber.enc_tag(ber.CONTEXT, False, 111)
        cls, constructed, num, pos = ber.read_tag(raw, 0)
        self.assertEqual((cls, num), (ber.CONTEXT, 111))

    def test_long_length(self):
        content = b"x" * 500
        wrapped = ber.tlv(ber.UNIVERSAL, False, ber.U_OCTETSTRING, content)
        cls, c, num, body, pos = ber.read_tlv(wrapped, 0)
        self.assertEqual(body, content)

    def test_oid_roundtrip(self):
        for oid in [apdu.OID_UNIMARC, apdu.OID_USMARC, apdu.OID_BIB1, apdu.OID_XML]:
            self.assertEqual(ber.dec_oid(ber.enc_oid_content(oid)), oid)

    def test_bitstring(self):
        bs = ber.enc_bitstring_from_bits([0, 1, 2])
        self.assertEqual(bs[0], 5)  # 8-(2+1) bits inutilisés sur 1 octet
        self.assertEqual(bs[1] & 0xE0, 0xE0)  # bits 0,1,2 à 1


def _build_attr_elem(atype, aval):
    inner = ber.ctx_int(120, atype) + ber.ctx_int(121, aval)
    return ber.tlv(ber.UNIVERSAL, True, ber.U_SEQUENCE, inner)


def _build_term(term, use=4):
    attrs = ber.tlv(ber.CONTEXT, True, 44, _build_attr_elem(1, use))
    t = ber.tlv(ber.CONTEXT, False, 45, term.encode())              # term general
    apt = ber.tlv(ber.CONTEXT, True, 102, attrs + t)               # attributesPlusTerm
    return ber.tlv(ber.CONTEXT, True, 0, apt)                       # op [0] EXPLICIT Operand


class TestAPDU(unittest.TestCase):
    def test_init_response_decodable(self):
        b = apdu.encode_init_response(b"\x01", impl_name="QuadriSIGB")
        self.assertEqual(apdu.pdu_kind(b), apdu.INIT_RS)

    def test_search_response_structure(self):
        b = apdu.encode_search_response(None, 42)
        self.assertEqual(apdu.pdu_kind(b), apdu.SEARCH_RS)

    def test_decode_search_rpn_simple(self):
        # SearchRequest minimal : resultSetName + query[21]{ type-1[1]{ RPNStructure } }
        rpn_struct = _build_term("camus")
        rpnquery = ber.tlv(ber.CONTEXT, True, 1, rpn_struct)         # type-1
        query = ber.tlv(ber.CONTEXT, True, 21, rpnquery)            # query EXPLICIT
        rsn = ber.ctx_str(17, "default")
        body = rsn + query
        sr = ber.app_seq(apdu.SEARCH_RQ, body)
        dec = apdu.decode_search(sr)
        self.assertEqual(dec["result_set_name"], "default")
        self.assertEqual(dec["rpn"]["type"], "term")
        self.assertEqual(dec["rpn"]["use"], 4)
        self.assertEqual(dec["rpn"]["term"], "camus")

    def test_decode_search_rpn_boolean(self):
        # (title=camus) AND (author=x)
        left = _build_term("camus")
        right = _build_term("x", use=1003)
        op_and = ber.tlv(ber.CONTEXT, True, 46, ber.tlv(ber.CONTEXT, False, 0, b""))  # and
        rpnrpnop = ber.tlv(ber.CONTEXT, True, 1, left + right + op_and)
        rpnquery = ber.tlv(ber.CONTEXT, True, 1, rpnrpnop)
        query = ber.tlv(ber.CONTEXT, True, 21, rpnquery)
        sr = ber.app_seq(apdu.SEARCH_RQ, ber.ctx_str(17, "d") + query)
        dec = apdu.decode_search(sr)
        self.assertEqual(dec["rpn"]["type"], "op")
        self.assertEqual(dec["rpn"]["op"], "and")
        self.assertEqual(dec["rpn"]["left"]["term"], "camus")
        self.assertEqual(dec["rpn"]["right"]["use"], 1003)

    def test_decode_present(self):
        body = (ber.ctx_str(31, "default") + ber.ctx_int(30, 1) + ber.ctx_int(29, 5)
                + ber.tlv(ber.CONTEXT, False, 104, ber.enc_oid_content(apdu.OID_USMARC)))
        pr = ber.app_seq(apdu.PRESENT_RQ, body)
        dec = apdu.decode_present(pr)
        self.assertEqual(dec["start"], 1)
        self.assertEqual(dec["count"], 5)
        self.assertEqual(dec["preferred_syntax"], apdu.OID_USMARC)


class TestSerialize(unittest.TestCase):
    REC = {"type_doc": "monographie", "zones": [
        {"code": "001", "ind1": " ", "ind2": " ", "sous_zones": [{"code": "a", "valeur": "12345"}]},
        {"code": "200", "ind1": "1", "ind2": " ", "sous_zones": [
            {"code": "a", "valeur": "L'Étranger"}, {"code": "f", "valeur": "Camus"}]},
    ]}

    def test_iso2709_well_formed(self):
        raw = backend.to_iso2709(self.REC)
        self.assertEqual(raw[-1:], b"\x1d")                 # record terminator
        self.assertEqual(int(raw[:5]), len(raw))            # longueur dans le leader
        base = int(raw[12:17])
        self.assertEqual(raw[base - 1:base], b"\x1e")       # FT en fin de directory
        self.assertIn("L'Étranger".encode("utf-8"), raw)

    def test_marcxml(self):
        x = backend.to_marcxml(self.REC).decode("utf-8")
        self.assertIn('<controlfield tag="001">12345</controlfield>', x)
        self.assertIn('<datafield tag="200"', x)
        self.assertIn('<subfield code="f">Camus</subfield>', x)

    def test_serialize_default_unimarc(self):
        oid, data = backend.serialize(self.REC, None)
        self.assertEqual(oid, apdu.OID_UNIMARC)


if __name__ == "__main__":
    unittest.main()
