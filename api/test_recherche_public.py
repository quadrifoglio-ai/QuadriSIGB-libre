"""Recherche & catalogue public.

Tests légers sans base : construction du courriel de notice, lecture du seuil
de reformulation, présence des routes d'historique et des paramètres.

Usage : docker exec quadrisigb-api python -m unittest test_recherche_public
"""
import inspect
import unittest


class _FakeCursor:
    def __init__(self, rows):
        self._rows = list(rows)
        self._last = None

    def execute(self, sql, args=None):
        self._last = (sql, args)

    def fetchone(self):
        return self._rows.pop(0) if self._rows else None

    def close(self):
        pass


class _FakeConn:
    """Renvoie des réponses prédéfinies, une par appel à fetchone()."""
    def __init__(self, rows):
        self._rows = rows

    def cursor(self, dictionary=False):
        return _FakeCursor(self._rows)


NOTICE = {
    "id": 42,
    "zones": [
        {"code": "200", "ind1": "1", "ind2": " ", "sous_zones": [
            {"code": "a", "valeur": "Le Petit Prince"}]},
        {"code": "700", "ind1": " ", "ind2": " ", "sous_zones": [
            {"code": "a", "valeur": "Saint-Exupéry"}]},
    ],
}


class TestNoticeMail(unittest.TestCase):
    def test_bloc_contient_titre_auteur(self):
        from services.notice_mail import notice_bloc
        bloc = notice_bloc(NOTICE, base_url="https://bib.example")
        self.assertIn("Le Petit Prince", bloc)
        self.assertIn("Saint-Exupéry", bloc)
        self.assertIn("https://bib.example/catalogue/notice/42", bloc)

    def test_corps_mono_et_multi(self):
        from services import notice_mail
        # _nom_bib puis _base_url -> deux fetchone
        corps1 = notice_mail.build_corps([NOTICE], _FakeConn([("BM Test",), (None,)]))
        self.assertIn("Le Petit Prince", corps1)
        self.assertIn("BM Test", corps1)
        corps2 = notice_mail.build_corps([NOTICE, NOTICE], _FakeConn([("BM Test",), (None,)]))
        self.assertIn("2 notices", corps2)


class TestSeuil(unittest.TestCase):
    def test_defaut_500(self):
        from routers.search import get_seuil_reformulation
        self.assertEqual(get_seuil_reformulation(_FakeConn([None])), 500)

    def test_valeur_parametree(self):
        from routers.search import get_seuil_reformulation
        self.assertEqual(get_seuil_reformulation(_FakeConn([("120",)])), 120)


class TestRoutes(unittest.TestCase):
    def test_historique_router(self):
        from routers.historique_recherches_router import router, _MAX_PAR_USER
        paths = {r.path for r in router.routes}
        self.assertIn("/api/historique-recherches", paths)
        self.assertGreaterEqual(_MAX_PAR_USER, 10)

    def test_envoi_mail_routes_notices(self):
        from routers import notices
        src = inspect.getsource(notices)
        self.assertIn("/envoyer-mail", src)
        self.assertIn("_valide_email", src)

    def test_migration_params(self):
        import init_db
        src = inspect.getsource(init_db.add_recherche_public_a3)
        for p in ("recherche_seuil_reformulation", "catalogue_public_vue_unimarc",
                  "catalogue_public_envoi_mail", "historique_recherches"):
            self.assertIn(p, src)


if __name__ == "__main__":
    unittest.main()
