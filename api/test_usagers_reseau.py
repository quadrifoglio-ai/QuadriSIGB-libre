"""Usagers — champs réseau + tranche d'âge auto.

Tests légers sans base : calcul de la tranche d'âge, schéma, migration.

Usage : docker exec quadrisigb-api python -m unittest test_usagers_reseau
"""
import inspect
import unittest
from datetime import date

from routers.usagers_router import UsagerIn, COLS, _tranche_age


class _Cur:
    def __init__(self, v):
        self.v = v

    def execute(self, *a, **k):
        pass

    def fetchone(self):
        return self.v

    def close(self):
        pass


class _Conn:
    def __init__(self, v):
        self.v = v

    def cursor(self, dictionary=False):
        return _Cur(self.v)


class TestSchema(unittest.TestCase):
    def test_champs_presents(self):
        u = UsagerIn(nom="X")
        for f in ("sexe", "csp", "etablissement", "classe", "code_quartier"):
            self.assertTrue(hasattr(u, f))
        for f in ("sexe", "csp", "etablissement", "classe", "code_quartier"):
            self.assertIn(f, COLS)


class TestTrancheAge(unittest.TestCase):
    def test_none_si_pas_de_date(self):
        self.assertIsNone(_tranche_age(_Conn(None), None))

    def test_bornes_par_defaut(self):
        # enfant de 8 ans -> 6-10 ans (bornes 3,6,11,...)
        dn = date(date.today().year - 8, 1, 1)
        self.assertEqual(_tranche_age(_Conn(None), dn), "6-10 ans")

    def test_senior(self):
        dn = date(date.today().year - 70, 1, 1)
        self.assertEqual(_tranche_age(_Conn(None), dn), "65 ans et +")

    def test_bornes_parametrees(self):
        dn = date(date.today().year - 20, 1, 1)
        # bornes 18 -> tranches 0-17 / 18+
        self.assertEqual(_tranche_age(_Conn(("18",)), dn), "18 ans et +")


class TestMigration(unittest.TestCase):
    def test_migration(self):
        import init_db
        src = inspect.getsource(init_db.add_usagers_champs_reseau_c1)
        self.assertIn("code_quartier", src)
        self.assertIn("usager_tranches_age", src)


if __name__ == "__main__":
    unittest.main()
