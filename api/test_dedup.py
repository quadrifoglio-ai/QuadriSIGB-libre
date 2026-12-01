"""Dédoublonnage multi-critères + protection des zones locales.

Tests des helpers purs (sans base).
Usage : docker exec quadrisigb-api python -m unittest test_dedup
"""
import unittest
from routers.import_router import _sz, _est_protegee
from services import sudoc


_NOTICE = {"zones": [
    {"code": "200", "sous_zones": [{"code": "a", "valeur": "Le Petit Prince"}]},
    {"code": "700", "sous_zones": [{"code": "a", "valeur": "Saint-Exupéry"}]},
    {"code": "010", "sous_zones": [{"code": "a", "valeur": "978-2-07-040850-4"}]},
    {"code": "995", "sous_zones": [{"code": "f", "valeur": "EX-LOCAL-1"}]},
]}


class TestDedup(unittest.TestCase):
    def test_extraction_sous_zone(self):
        self.assertEqual(_sz(_NOTICE, "200", "a"), "Le Petit Prince")
        self.assertEqual(_sz(_NOTICE, "700", "a"), "Saint-Exupéry")
        self.assertEqual(_sz(_NOTICE, "010", "a"), "978-2-07-040850-4")
        self.assertIsNone(_sz(_NOTICE, "606", "a"))

    def test_zones_protegees_prefixe(self):
        # 9XX : toute la centaine des zones locales est protégée.
        codes = sudoc.zones_protegees("9XX")
        self.assertTrue(_est_protegee("995", codes))
        self.assertTrue(_est_protegee("930", codes))
        self.assertFalse(_est_protegee("200", codes))
        self.assertFalse(_est_protegee("700", codes))

    def test_zones_protegees_exact(self):
        codes = sudoc.zones_protegees("316,317")
        self.assertTrue(_est_protegee("316", codes))
        self.assertFalse(_est_protegee("330", codes))

    def test_zones_protegees_dizaine(self):
        # Notation d'une bibliothèque universitaire : 92X couvre 920 à 929.
        codes = sudoc.zones_protegees("391,92X,940")
        self.assertTrue(_est_protegee("391", codes))
        self.assertTrue(_est_protegee("925", codes))
        self.assertTrue(_est_protegee("940", codes))
        self.assertFalse(_est_protegee("930", codes))
        self.assertFalse(_est_protegee("200", codes))


if __name__ == "__main__":
    unittest.main()
