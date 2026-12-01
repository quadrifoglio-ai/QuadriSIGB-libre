"""Champs exemplaire avancés (n° d'inventaire, tomaison, code de gestion, note
typée, code statistique, nouveauté, statistiques de prêt).

Tests légers sans base : schéma ExemplaireIn, table des champs persistés,
helper _vals (bool -> int), migration et tâche de fin de nouveauté.

Usage : docker exec quadrisigb-api python -m unittest test_exemplaire_champs
"""
import inspect
import unittest

from routers.exemplaires import ExemplaireIn, _FIELDS, _vals, _BOOL_FIELDS


class TestSchema(unittest.TestCase):
    def test_champs_avances_presents(self):
        ex = ExemplaireIn()
        for f in ("numero_inventaire", "date_inventaire", "tomaison",
                  "code_gestion", "note_public_type", "code_statistique"):
            self.assertTrue(hasattr(ex, f), f)
        # Nouveaute par defaut a False (pas None), pour ecrire un entier propre
        self.assertEqual(ex.nouveaute, False)

    def test_fields_persistes(self):
        for f in ("numero_inventaire", "date_inventaire", "tomaison",
                  "code_gestion", "note_public_type", "code_statistique",
                  "nouveaute"):
            self.assertIn(f, _FIELDS)

    def test_bool_fields(self):
        self.assertIn("nouveaute", _BOOL_FIELDS)


class TestVals(unittest.TestCase):
    def test_nouveaute_devient_entier(self):
        v = _vals(ExemplaireIn(nouveaute=True))
        self.assertEqual(v["nouveaute"], 1)
        self.assertIsInstance(v["nouveaute"], int)
        v2 = _vals(ExemplaireIn(nouveaute=False))
        self.assertEqual(v2["nouveaute"], 0)

    def test_champs_texte_passent(self):
        v = _vals(ExemplaireIn(tomaison="T. 3", code_gestion="en_reliure",
                               code_statistique="POLAR"))
        self.assertEqual(v["tomaison"], "T. 3")
        self.assertEqual(v["code_gestion"], "en_reliure")
        self.assertEqual(v["code_statistique"], "POLAR")


class TestBackendLogique(unittest.TestCase):
    def test_inventaire_auto_format(self):
        from routers import exemplaires
        src = inspect.getsource(exemplaires.create_exemplaire)
        # N inventaire auto AAAA-NNNNN si non fourni
        self.assertIn("LPAD", src)
        self.assertIn("numero_inventaire", src)

    def test_stats_pret_calcule(self):
        from routers import exemplaires
        src = inspect.getsource(exemplaires.get_exemplaire)
        self.assertIn("stats_pret", src)
        self.assertIn("FROM prets", src)

    def test_migration_et_param(self):
        import init_db
        src = inspect.getsource(init_db.add_exemplaire_champs_avances)
        self.assertIn("nouveaute_duree_jours", src)
        self.assertIn("numero_inventaire", src)

    def test_cron_fin_nouveaute(self):
        import scheduler
        src = inspect.getsource(scheduler._run_nouveautes)
        self.assertIn("nouveaute", src)
        self.assertIn("nouveaute_fin", src)


if __name__ == "__main__":
    unittest.main()
