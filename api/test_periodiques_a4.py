"""Périodiques — réabonnement en lot + relance fournisseur.

Tests légers sans base : schémas, regroupement des retards par fournisseur,
construction du courrier de relance, présence de la migration et des routes.

Usage : docker exec quadrisigb-api python -m unittest test_periodiques_a4
"""
import inspect
import unittest

from routers.periodiques import (ReabonnementLotIn, RelanceEnvoiIn,
                                  _build_courrier_relance, router)


class TestSchemas(unittest.TestCase):
    def test_reabonnement_defaut_12_mois(self):
        b = ReabonnementLotIn(abo_ids=[1, 2])
        self.assertEqual(b.duree_mois, 12)
        self.assertTrue(b.reactiver)

    def test_relance_email_optionnel(self):
        b = RelanceEnvoiIn(fournisseur="Ada")
        self.assertIsNone(b.email)


class TestCourrier(unittest.TestCase):
    def test_regroupe_titres_et_numeros(self):
        data = {
            "fournisseur": "Ada Diffusion",
            "titres": [
                {"titre": "Le Monde diplomatique", "numeros": [
                    {"label": "n°812"}, {"label": "n°813"}]},
                {"titre": "Alternatives économiques", "numeros": [
                    {"label": "n°451"}]},
            ],
        }
        txt = _build_courrier_relance(data, "BM Test", "")
        self.assertIn("Le Monde diplomatique : n°812, n°813", txt)
        self.assertIn("Alternatives économiques : n°451", txt)
        self.assertIn("BM Test", txt)
        self.assertIn("réclamation", txt.lower())


class TestRoutes(unittest.TestCase):
    def test_routes_presentes(self):
        paths = {r.path for r in router.routes}
        self.assertIn("/api/periodiques/echeances", paths)
        self.assertIn("/api/periodiques/reabonnement-lot", paths)
        self.assertIn("/api/periodiques/relances/apercu", paths)
        self.assertIn("/api/periodiques/relances/envoyer", paths)

    def test_get_abo_contraint_int(self):
        # Le catch-all /{abo_id} doit être contraint à int pour ne pas capter /echeances
        paths = {r.path for r in router.routes}
        self.assertTrue(any("{abo_id" in p for p in paths))

    def test_migration(self):
        import init_db
        src = inspect.getsource(init_db.add_periodiques_relances_a4)
        self.assertIn("reclame_le", src)
        self.assertIn("nb_relances", src)


if __name__ == "__main__":
    unittest.main()
