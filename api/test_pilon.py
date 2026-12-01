"""Désherbage — codes de pilon + cascade suppression dernier exemplaire.

Tests légers sans base : schéma, présence des routes, migration.

Usage : docker exec quadrisigb-api python -m unittest test_pilon
"""
import inspect
import unittest

from routers.exemplaires import ExemplaireIn, _FIELDS, router


class TestSchema(unittest.TestCase):
    def test_motif_pilon(self):
        self.assertTrue(hasattr(ExemplaireIn(), "motif_pilon"))
        self.assertIn("motif_pilon", _FIELDS)


class TestRoutes(unittest.TestCase):
    def test_codes_pilon_route(self):
        paths = {r.path for r in router.routes}
        self.assertTrue(any("codes-pilon" in p for p in paths))

    def test_delete_cascade_param(self):
        src = inspect.getsource(__import__("routers.exemplaires", fromlist=["delete_exemplaire"]).delete_exemplaire)
        self.assertIn("supprimer_notice_orpheline", src)
        self.assertIn("notice_orpheline", src)


class TestMigration(unittest.TestCase):
    def test_migration(self):
        import init_db
        src = inspect.getsource(init_db.add_pilon_c2)
        self.assertIn("motif_pilon", src)
        self.assertIn("codes_pilon", src)


if __name__ == "__main__":
    unittest.main()
