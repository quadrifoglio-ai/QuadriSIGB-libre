"""Circulation & admin.

Tests légers sans base : identifiant de retrait anonyme, schéma export programmé,
construction de l'export, présence migration/routes/cron.

Usage : docker exec quadrisigb-api python -m unittest test_admin_a5
"""
import inspect
import unittest

from routers.reservations_router import _identifiant_retrait
from routers.exports_programmes_router import ExportProgIn, router as exp_router


class TestIdentifiantRetrait(unittest.TestCase):
    def test_nom(self):
        self.assertEqual(_identifiant_retrait("nom", 42, "Dupont", "Marie", "C123"), "Dupont Marie")

    def test_initiales(self):
        self.assertEqual(_identifiant_retrait("initiales", 42, "Dupont", "Marie", "C123"), "D.M. 23")

    def test_code_anonyme(self):
        out = _identifiant_retrait("code", 42, "Dupont", "Marie", "C123")
        self.assertEqual(out, "R-00042")
        # aucune donnée nominative
        self.assertNotIn("Dupont", out)
        self.assertNotIn("Marie", out)


class TestExportProgramme(unittest.TestCase):
    def test_schema_defaut(self):
        b = ExportProgIn(nom="X", modele_id=1, email="a@b.fr")
        self.assertEqual(b.frequence, "hebdomadaire")
        self.assertTrue(b.actif)

    def test_routes(self):
        paths = {r.path for r in exp_router.routes}
        self.assertIn("/api/exports-programmes", paths)
        self.assertTrue(any("executer" in p for p in paths))


class TestInfra(unittest.TestCase):
    def test_migration(self):
        import init_db
        src = inspect.getsource(init_db.add_admin_a5)
        self.assertIn("reservation_etiquette_mode", src)
        self.assertIn("exports_programmes", src)

    def test_cron_enregistre(self):
        import scheduler
        src = inspect.getsource(scheduler.start)
        self.assertIn("exports_programmes", src)

    def test_send_email_attachments(self):
        from services.notification_service import send_email
        sig = inspect.signature(send_email)
        self.assertIn("attachments", sig.parameters)

    def test_runner_importable(self):
        from services.export_runner import construire_csv, executer_export  # noqa: F401


if __name__ == "__main__":
    unittest.main()
