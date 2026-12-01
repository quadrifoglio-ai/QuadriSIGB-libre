"""Portail public — contenus externes embarqués et réservoirs moissonnés.

Tests légers sans base : liste blanche de domaines des blocs widget, validation
d'URL, presets de réservoirs standardisés, migration.

Usage : docker exec quadrisigb-api python -m unittest test_portail_a6
"""
import inspect
import unittest

from fastapi import HTTPException


class _FakeCursor:
    def __init__(self, val):
        self.val = val

    def execute(self, *a, **k):
        pass

    def fetchone(self):
        return self.val

    def close(self):
        pass


class _FakeConn:
    def __init__(self, val):
        self.val = val

    def cursor(self, dictionary=False):
        return _FakeCursor(self.val)


class TestWidgetWhitelist(unittest.TestCase):
    def test_domaine_autorise(self):
        from routers.site_public_router import _valider_widget
        # param NULL -> défauts (YouTube autorisé)
        _valider_widget(_FakeConn(None), "https://www.youtube.com/watch?v=abc")  # ne lève pas

    def test_sous_domaine_autorise(self):
        from routers.site_public_router import _valider_widget
        _valider_widget(_FakeConn(None), "https://player.vimeo.com/video/123")

    def test_domaine_refuse(self):
        from routers.site_public_router import _valider_widget
        with self.assertRaises(HTTPException):
            _valider_widget(_FakeConn(None), "https://evil.example.com/x")

    def test_url_vide_refusee(self):
        from routers.site_public_router import _valider_widget
        with self.assertRaises(HTTPException):
            _valider_widget(_FakeConn(None), "")

    def test_whitelist_parametree(self):
        from routers.site_public_router import _valider_widget
        # whitelist personnalisée ne contenant que example.org
        with self.assertRaises(HTTPException):
            _valider_widget(_FakeConn(("example.org",)), "https://www.youtube.com/watch?v=abc")
        _valider_widget(_FakeConn(("example.org",)), "https://example.org/embed/1")


class TestPresets(unittest.TestCase):
    def test_presets_contiennent_ccfr(self):
        from routers.z3950 import CATALOG_PRESETS
        cles = {p["cle"] for p in CATALOG_PRESETS}
        self.assertIn("ccfr", cles)
        self.assertIn("bnf", cles)
        bnf = next(p for p in CATALOG_PRESETS if p["cle"] == "bnf")
        self.assertEqual(bnf["protocole"], "sru")


class TestMigration(unittest.TestCase):
    def test_migration_a6(self):
        import init_db
        src = inspect.getsource(init_db.add_portail_a6)
        self.assertIn("cms_widget_domaines", src)


if __name__ == "__main__":
    unittest.main()
