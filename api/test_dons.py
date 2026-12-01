"""Mode d'acquisition de l'exemplaire (dons).

Tests légers sans base : schéma ExemplaireIn + présence de la dimension
statistique mode_acquisition.

Usage : docker exec quadrisigb-api python -m unittest test_dons
"""
import unittest
from routers.exemplaires import ExemplaireIn


class TestModeAcquisition(unittest.TestCase):
    def test_defaut_achat(self):
        ex = ExemplaireIn()
        self.assertEqual(ex.mode_acquisition, "achat")
        self.assertIsNone(ex.origine_acquisition)

    def test_don_avec_origine(self):
        ex = ExemplaireIn(mode_acquisition="don", origine_acquisition="Legs M. Dupont")
        self.assertEqual(ex.mode_acquisition, "don")
        self.assertEqual(ex.origine_acquisition, "Legs M. Dupont")

    def test_dimension_stats_presente(self):
        # mode_acquisition doit être exposé comme dimension d'analyse (dons comptables)
        import routers.analyse_router as a
        import inspect
        src = inspect.getsource(a)
        self.assertIn("mode_acquisition", src)


if __name__ == "__main__":
    unittest.main()
