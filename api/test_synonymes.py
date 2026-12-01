"""Tests du builder de synonymes Meilisearch (sans base/Meili).

Usage : docker exec quadrisigb-api python -m unittest test_synonymes.py
"""
import unittest
from search_sync import build_synonyms_dict


class TestSynonymes(unittest.TestCase):
    def test_symetrique(self):
        d = build_synonyms_dict(["BU, bibliothèque universitaire"])
        self.assertEqual(d["BU"], ["bibliothèque universitaire"])
        self.assertEqual(d["bibliothèque universitaire"], ["BU"])

    def test_groupe_trois_termes(self):
        d = build_synonyms_dict(["voiture, auto, automobile"])
        self.assertIn("auto", d["voiture"])
        self.assertIn("automobile", d["voiture"])
        self.assertEqual(len(d["voiture"]), 2)

    def test_groupe_incomplet_ignore(self):
        self.assertEqual(build_synonyms_dict(["seul"]), {})
        self.assertEqual(build_synonyms_dict([""]), {})

    def test_plusieurs_groupes(self):
        d = build_synonyms_dict(["BU, bibliothèque universitaire", "BM, bibliothèque municipale"])
        self.assertIn("BU", d)
        self.assertIn("BM", d)


if __name__ == "__main__":
    unittest.main()
