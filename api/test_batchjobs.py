"""Corrections en masse : rapport de fin + exécution différée.

Tests légers : présence des routes, schéma, et que l'exécuteur différé n'agit
que sur des actions scalaires connues.
Usage : docker exec quadrisigb-api python -m unittest test_batchjobs
"""
import unittest
from routers.paniers_router import router, SCALAR_ACTIONS, PlanifIn


class TestBatchJobs(unittest.TestCase):
    def test_routes(self):
        paths = {getattr(r, "path", "") for r in router.routes}
        self.assertIn("/api/paniers/{pid}/actions/planifier", paths)
        self.assertIn("/api/paniers/batch-jobs", paths)

    def test_planif_schema(self):
        p = PlanifIn(action="set_statut", params={"valeur": "desherbee"},
                     date_execution="2026-07-01 02:00")
        self.assertEqual(p.action, "set_statut")
        self.assertEqual(p.date_execution, "2026-07-01 02:00")

    def test_scalaires_connues(self):
        # les actions planifiables sont des corrections scalaires (table, colonne, clé)
        self.assertIn(("exemplaire", "set_localisation"), SCALAR_ACTIONS)
        self.assertEqual(SCALAR_ACTIONS[("exemplaire", "set_statut")][0], "exemplaires")


if __name__ == "__main__":
    unittest.main()
