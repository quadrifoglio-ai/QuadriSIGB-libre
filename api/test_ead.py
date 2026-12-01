"""Tests du parseur d'import EAD (sans base ni réseau).

Usage : docker exec quadrisigb-api python -m unittest test_ead
"""
import unittest
from services.ead_import import parse_ead

# EAD 2002 (namespace ISBN) avec composants numérotés <c01>/<c02> — style Tapir
_EAD2002 = """<?xml version="1.0" encoding="UTF-8"?>
<ead xmlns="urn:isbn:1-931666-22-9">
  <eadheader>
    <eadid>FR-VBG-MS-001</eadid>
    <filedesc><titlestmt><titleproper>Fonds Mirabeau</titleproper></titlestmt></filedesc>
  </eadheader>
  <archdesc level="fonds">
    <did>
      <unitid>MS-001</unitid>
      <unittitle>Fonds Mirabeau</unittitle>
      <unitdate>1750-1791</unitdate>
      <repository>Bibliothèque de Villebourg</repository>
    </did>
    <dsc>
      <c01 level="series">
        <did><unitid>MS-001-1</unitid><unittitle>Correspondance</unittitle></did>
        <scopecontent><p>Lettres autographes.</p></scopecontent>
        <c02 level="file">
          <did><unitid>MS-001-1-1</unitid><unittitle>Lettres à Sophie</unittitle><unitdate>1777</unitdate></did>
          <dao xlink:href="https://dam.example/ms001" xmlns:xlink="http://www.w3.org/1999/xlink"/>
        </c02>
      </c01>
      <c01 level="series">
        <did><unitid>MS-001-2</unitid><unittitle>Manuscrits politiques</unittitle></did>
      </c01>
    </dsc>
  </archdesc>
</ead>
"""

# EAD3 (namespace SAA) avec <c level="...">
_EAD3 = """<?xml version="1.0" encoding="UTF-8"?>
<ead xmlns="http://ead3.archivists.org/schema/">
  <control><recordid>FR-EAD3-002</recordid>
    <filedesc><titlestmt><titleproper>Collection Cézanne</titleproper></titlestmt></filedesc>
  </control>
  <archdesc level="collection">
    <did><unitid>COL-2</unitid><unittitle>Collection Cézanne</unittitle></did>
    <dsc>
      <c level="item">
        <did><unitid>COL-2-1</unitid><unittitle>Carnet de dessins</unittitle></did>
      </c>
    </dsc>
  </archdesc>
</ead>
"""


class TestEadImport(unittest.TestCase):
    def test_ead2002_metadata(self):
        d = parse_ead(_EAD2002)
        self.assertEqual(d["fonds"]["eadid"], "FR-VBG-MS-001")
        self.assertEqual(d["fonds"]["titre"], "Fonds Mirabeau")
        self.assertEqual(d["fonds"]["repository"], "Bibliothèque de Villebourg")

    def test_ead2002_hierarchie(self):
        comps = parse_ead(_EAD2002)["composants"]
        # racine (archdesc) + 2 séries + 1 fichier = 4
        self.assertEqual(len(comps), 4)
        racine = comps[0]
        self.assertIsNone(racine["parent_idx"])
        self.assertEqual(racine["niveau"], "fonds")
        # la correspondance est enfant de la racine
        corr = next(c for c in comps if c["unittitle"] == "Correspondance")
        self.assertEqual(corr["parent_idx"], 0)
        self.assertEqual(corr["scopecontent"], "Lettres autographes.")
        # le fichier "Lettres à Sophie" est enfant de la correspondance + a un DAO
        lettre = next(c for c in comps if c["unittitle"] == "Lettres à Sophie")
        self.assertEqual(lettre["parent_idx"], corr["idx"])
        self.assertEqual(lettre["unitdate"], "1777")
        self.assertEqual(lettre["dao_href"], "https://dam.example/ms001")

    def test_ead3(self):
        d = parse_ead(_EAD3)
        self.assertEqual(d["fonds"]["eadid"], "FR-EAD3-002")
        self.assertEqual(d["fonds"]["titre"], "Collection Cézanne")
        comps = d["composants"]
        self.assertEqual(len(comps), 2)  # collection + item
        self.assertEqual(comps[1]["unittitle"], "Carnet de dessins")
        self.assertEqual(comps[1]["parent_idx"], 0)

    def test_xml_invalide(self):
        with self.assertRaises(ValueError):
            parse_ead(b"<ead><archdesc>pas ferme")


if __name__ == "__main__":
    unittest.main()
