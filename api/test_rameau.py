"""Tests du parseur N-Triples Rameau (sans base/réseau).

Usage : docker exec quadrisigb-api python -m unittest test_rameau.py
"""
import unittest
from routers.rameau_router import parse_ntriples, parse_concepts, _ark_id, _literal

_NT_FULL = [
    '<http://data.bnf.fr/ark:/12148/cbA> <http://www.w3.org/2004/02/skos/core#prefLabel> "Écologie"@fr .',
    '<http://data.bnf.fr/ark:/12148/cbA> <http://www.w3.org/2004/02/skos/core#altLabel> "Bionomie"@fr .',
    '<http://data.bnf.fr/ark:/12148/cbA> <http://www.w3.org/2004/02/skos/core#altLabel> "Écobiologie"@fr .',
    '<http://data.bnf.fr/ark:/12148/cbA> <http://www.w3.org/2004/02/skos/core#broader> <http://data.bnf.fr/ark:/12148/cbB> .',
    '<http://data.bnf.fr/ark:/12148/cbA> <http://www.w3.org/2004/02/skos/core#related> <http://data.bnf.fr/ark:/12148/cbC> .',
    '<http://data.bnf.fr/ark:/12148/cbB> <http://www.w3.org/2004/02/skos/core#prefLabel> "Biologie"@fr .',
]

_NT = [
    '<http://data.bnf.fr/ark:/12148/cb11931337w#about> <http://www.w3.org/2004/02/skos/core#prefLabel> "Écologie animale"@fr .',
    '<http://data.bnf.fr/ark:/12148/cb11931337w#about> <http://purl.org/dc/terms/subject> <http://data.bnf.fr/ark:/12148/cbXXX> .',
    '<http://data.bnf.fr/ark:/12148/cb12345678z> <http://www.w3.org/2000/01/rdf-schema#label> "Zoologie" .',
    '<http://data.bnf.fr/ark:/12148/cb11931337w#about> <http://www.w3.org/2000/01/rdf-schema#label> "Écologie (ignorer, prefLabel prioritaire)"@fr .',
    'ligne pourrie sans triplet',
]


class TestRameauNt(unittest.TestCase):
    def test_ark_id(self):
        self.assertEqual(_ark_id("http://data.bnf.fr/ark:/12148/cb11931337w#about"), "cb11931337w")
        self.assertEqual(_ark_id("http://example.org/x"), "http://example.org/x")

    def test_literal(self):
        self.assertEqual(_literal('"Écologie animale"@fr'), "Écologie animale")
        self.assertEqual(_literal('"Sans lang"'), "Sans lang")
        self.assertIsNone(_literal('<http://uri>'))

    def test_parse(self):
        d = parse_ntriples(_NT)
        self.assertEqual(d["cb11931337w"], "Écologie animale")     # prefLabel gagne sur rdfs:label
        self.assertEqual(d["cb12345678z"], "Zoologie")             # rdfs:label en repli
        self.assertEqual(len(d), 2)                                # ligne pourrie + dcterms:subject ignorés


class TestRameauConcepts(unittest.TestCase):
    def test_renvois_et_relations(self):
        c = parse_concepts(_NT_FULL)
        a = c["cbA"]
        self.assertEqual(a["pref"], "Écologie")
        self.assertEqual(sorted(a["alt"]), ["Bionomie", "Écobiologie"])   # renvois
        self.assertEqual(a["TG"], ["cbB"])                                 # broader → terme générique
        self.assertEqual(a["TA"], ["cbC"])                                 # related → terme associé
        self.assertEqual(a["TS"], [])
        self.assertEqual(c["cbB"]["pref"], "Biologie")


if __name__ == "__main__":
    unittest.main()
