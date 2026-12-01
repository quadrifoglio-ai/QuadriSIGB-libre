"""Tests des helpers de rapports programmés (sans base/SMTP).

Usage : docker exec quadrisigb-api python -m unittest test_rapports_planifies.py
"""
import unittest
from routers import analyse_router as A


class TestCsv(unittest.TestCase):
    def test_csv_bom_entete_delimiteur(self):
        out = A._rapport_csv(["titre", "nb"], [{"titre": "Le Petit Prince", "nb": 12}])
        text = out.decode("utf-8")
        self.assertTrue(text.startswith("﻿"))          # BOM Excel
        self.assertIn("titre;nb", text)                       # délimiteur ;
        self.assertIn("Le Petit Prince;12", text)

    def test_csv_ignore_cles_en_trop(self):
        out = A._rapport_csv(["a"], [{"a": 1, "b": 2}])       # extrasaction ignore
        self.assertIn("a", out.decode())


class TestEmails(unittest.TestCase):
    def test_parsing(self):
        self.assertEqual(A._emails("a@x.fr, b@y.fr ; c@z.fr"), ["a@x.fr", "b@y.fr", "c@z.fr"])
        self.assertEqual(A._emails(""), [])
        self.assertEqual(A._emails("  seul@x.fr  "), ["seul@x.fr"])


if __name__ == "__main__":
    unittest.main()
