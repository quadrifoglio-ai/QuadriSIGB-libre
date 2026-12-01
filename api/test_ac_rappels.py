"""Action culturelle — rappels avant événement.

Tests légers sans base : présence de la route, du service, du cron, de la migration.

Usage : docker exec quadrisigb-api python -m unittest test_ac_rappels
"""
import inspect
import unittest


class TestRappels(unittest.TestCase):
    def test_service_et_route(self):
        from routers import action_culturelle_router as ac
        self.assertTrue(hasattr(ac, "envoyer_rappels_evenement"))
        paths = {r.path for r in ac.router.routes}
        self.assertTrue(any("rappels" in p for p in paths))

    def test_service_signature(self):
        from routers.action_culturelle_router import envoyer_rappels_evenement
        sig = inspect.signature(envoyer_rappels_evenement)
        self.assertIn("force", sig.parameters)

    def test_cron(self):
        import scheduler
        self.assertTrue(hasattr(scheduler, "_run_rappels_evenements"))
        self.assertIn("rappels_evenements", inspect.getsource(scheduler.start))

    def test_anti_doublon(self):
        # Le service ne renvoie pas deux fois sauf force : filtre rappel_le IS NULL
        from routers.action_culturelle_router import envoyer_rappels_evenement
        src = inspect.getsource(envoyer_rappels_evenement)
        self.assertIn("rappel_le", src)

    def test_migration(self):
        import init_db
        src = inspect.getsource(init_db.add_ac_rappels_a6)
        self.assertIn("ac_rappel_jours_avant", src)
        self.assertIn("rappel_le", src)


if __name__ == "__main__":
    unittest.main()
