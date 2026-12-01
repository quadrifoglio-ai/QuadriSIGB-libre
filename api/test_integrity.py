"""Tests du contrôle d'intégrité UNIMARC (sans base).

Usage : docker exec quadrisigb-api python -m unittest test_integrity.py
"""
import unittest
from services.integrity import isbn_valide, verifier_notice


class TestISBN(unittest.TestCase):
    def test_isbn10_valide(self):
        self.assertTrue(isbn_valide("2-07-061275-9"))   # Le Petit Prince (Folio)
        self.assertTrue(isbn_valide("080442957X"))       # clé X

    def test_isbn13_valide(self):
        self.assertTrue(isbn_valide("978-2-07-061275-8"))

    def test_isbn_invalide(self):
        self.assertFalse(isbn_valide("2-07-061275-5"))   # mauvaise clé
        self.assertFalse(isbn_valide("9782070612750"))   # mauvaise clé
        self.assertFalse(isbn_valide("123"))
        self.assertFalse(isbn_valide(""))


def _z(code, **sz):
    return {"code": code, "sous_zones": [{"code": k, "valeur": v} for k, v in sz.items()]}


class TestVerifierNotice(unittest.TestCase):
    def setUp(self):
        # grille : 200 obligatoire avec $a obligatoire ; 700 facultatif
        self.grille = {
            "200": {"obligatoire": True, "sous_zones": {"a": True, "f": False}},
            "700": {"obligatoire": False, "sous_zones": {"a": True}},
        }

    def test_notice_conforme(self):
        zones = [_z("200", a="Le Petit Prince", f="Saint-Exupéry"), _z("010", a="978-2-07-061275-8")]
        self.assertEqual(verifier_notice(zones, self.grille), [])

    def test_zone_obligatoire_manquante(self):
        probs = verifier_notice([_z("010", a="978-2-07-040850-1")], self.grille)
        codes = {p["code"] for p in probs}
        self.assertIn("zone_obligatoire_manquante", codes)  # 200 absente
        self.assertIn("titre_manquant", codes)

    def test_sous_zone_obligatoire_vide(self):
        probs = verifier_notice([_z("200", a="")], self.grille)
        codes = {p["code"] for p in probs}
        # 200$a obligatoire présent mais vide → signalé comme sous_zone_vide
        # (pas de doublon titre_manquant pour la même zone 200$a)
        self.assertIn("sous_zone_vide", codes)
        self.assertNotIn("titre_manquant", codes)

    def test_isbn_invalide_detecte(self):
        zones = [_z("200", a="Titre"), _z("010", a="2-07-040850-5")]
        probs = verifier_notice(zones, self.grille)
        self.assertTrue(any(p["code"] == "isbn_invalide" for p in probs))

    def test_zone_non_repetable_dupliquee(self):
        zones = [_z("200", a="T1"), _z("200", a="T2")]
        probs = verifier_notice(zones, self.grille)
        self.assertTrue(any(p["code"] == "zone_non_repetable_dupliquee" and p["zone"] == "200" for p in probs))


if __name__ == "__main__":
    unittest.main()
