"""Comptes agents — expiration d'accès dans le temps.

Tests légers sans base : logique d'expiration, schémas, cron, migration.

Usage : docker exec quadrisigb-api python -m unittest test_acces_expiration
"""
import inspect
import unittest
from datetime import date, timedelta

from routers.users_router import _acces_expire, UserCreate, UserUpdate, UserOut


class TestExpire(unittest.TestCase):
    def test_pas_de_date(self):
        self.assertFalse(_acces_expire([1, 2, 3], 10))  # idx hors borne -> non expiré

    def test_date_future(self):
        row = [0] * 10 + [date.today() + timedelta(days=5)]
        self.assertFalse(_acces_expire(row, 10))

    def test_date_passee(self):
        row = [0] * 10 + [date.today() - timedelta(days=1)]
        self.assertTrue(_acces_expire(row, 10))


class TestSchemas(unittest.TestCase):
    def test_champs(self):
        self.assertIn("date_expiration_acces", UserCreate.model_fields)
        self.assertIn("date_expiration_acces", UserUpdate.model_fields)
        self.assertIn("date_expiration_acces", UserOut.model_fields)


class TestInfra(unittest.TestCase):
    def test_login_verifie_expiration(self):
        from routers import users_router
        self.assertIn("_acces_expire(row, 10)", inspect.getsource(users_router.controler_premier_facteur))
        self.assertIn("controler_premier_facteur", inspect.getsource(users_router.login))

    def test_cron(self):
        import scheduler
        self.assertTrue(hasattr(scheduler, "_run_acces_expires"))
        self.assertIn("acces_expires", inspect.getsource(scheduler.start))

    def test_migration(self):
        import init_db
        self.assertIn("date_expiration_acces", inspect.getsource(init_db.add_acces_expiration_c3))


if __name__ == "__main__":
    unittest.main()
