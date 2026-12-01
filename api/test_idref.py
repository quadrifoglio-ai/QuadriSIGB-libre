"""Tests du parseur IdRef (sans réseau).

Usage : docker exec quadrisigb-api python -m unittest test_idref.py
"""
import unittest
from routers.autorites import parse_idref_name, parse_bnf_autorites


_SRU_SAMPLE = """<?xml version="1.0"?>
<srw:searchRetrieveResponse xmlns:srw="http://www.loc.gov/zing/srw/">
  <srw:records><srw:record><srw:recordData>
    <mxc:record xmlns:mxc="info:lc/xmlns/marcxchange-v2" type="Authority" id="ark:/12148/cb11931337w">
      <mxc:controlfield tag="001">FRBNF11931337X</mxc:controlfield>
      <mxc:datafield tag="250"><mxc:subfield code="a">Écologie animale</mxc:subfield>
        <mxc:subfield code="a">Zoologie</mxc:subfield></mxc:datafield>
    </mxc:record>
  </srw:recordData></srw:record>
  <srw:record><srw:recordData>
    <mxc:record xmlns:mxc="info:lc/xmlns/marcxchange-v2" type="Authority" id="ark:/12148/cbXYZ">
      <mxc:controlfield tag="001">FRBNF42</mxc:controlfield>
      <mxc:datafield tag="200"><mxc:subfield code="a">Hugo, Victor</mxc:subfield></mxc:datafield>
    </mxc:record>
  </srw:recordData></srw:record></srw:records>
</srw:searchRetrieveResponse>"""


class TestParseBnfAutorites(unittest.TestCase):
    def test_sujet_rameau_et_personne(self):
        res = parse_bnf_autorites(_SRU_SAMPLE)
        self.assertEqual(len(res), 2)
        sujet, pers = res[0], res[1]
        self.assertEqual(sujet["label"], "Écologie animale")     # 1er 250$a (pas les "voir aussi")
        self.assertEqual(sujet["type_autorite"], "SC")           # 250 → sujet/Rameau
        self.assertEqual(sujet["bnf_id"], "FRBNF11931337X")
        self.assertEqual(pers["label"], "Hugo, Victor")
        self.assertEqual(pers["type_autorite"], "NP")            # 200 → personne

    def test_xml_invalide(self):
        self.assertEqual(parse_bnf_autorites("pas du xml"), [])
        self.assertEqual(parse_bnf_autorites("<a></a>"), [])


class TestParseIdref(unittest.TestCase):
    def test_nom_present(self):
        payload = {"sudoc": {"result": {"name": "Hugo, Victor (1802-1885)", "countRoles": "0"}}}
        self.assertEqual(parse_idref_name(payload), "Hugo, Victor (1802-1885)")

    def test_nom_vide(self):
        self.assertIsNone(parse_idref_name({"sudoc": {"result": {"name": ""}}}))
        self.assertIsNone(parse_idref_name({"sudoc": {"result": {}}}))
        self.assertIsNone(parse_idref_name({}))
        self.assertIsNone(parse_idref_name(None))


if __name__ == "__main__":
    unittest.main()
