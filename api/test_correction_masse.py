"""Tests de l'aperçu/annulation des corrections en masse (sans base).

Usage : docker exec quadrisigb-api python -m unittest test_correction_masse.py
"""
import unittest
from routers import paniers_router as P


class FakeCursor:
    """Curseur factice : fetchall() consomme des jeux de résultats scriptés."""
    def __init__(self, result_sets):
        self._sets = list(result_sets)

    def execute(self, sql, params=None):
        pass

    def fetchall(self):
        return self._sets.pop(0) if self._sets else []

    def close(self):
        pass


class TestRegistry(unittest.TestCase):
    def test_scalaires_connues(self):
        self.assertIn(("exemplaire", "set_statut"), P.SCALAR_ACTIONS)
        self.assertIn(("exemplaire", "set_site"), P.SCALAR_ACTIONS)
        self.assertIn(("notice", "set_statut"), P.SCALAR_ACTIONS)
        # set_zone, supprimer, fusionner ne sont PAS scalaires (non annulables)
        self.assertNotIn(("notice", "set_zone"), P.SCALAR_ACTIONS)
        self.assertNotIn(("exemplaire", "supprimer"), P.SCALAR_ACTIONS)

    def test_undo_allowed_couples(self):
        self.assertIn(("exemplaires", "statut"), P._UNDO_ALLOWED)
        self.assertIn(("notices", "type_doc"), P._UNDO_ALLOWED)
        self.assertNotIn(("exemplaires", "code_barres"), P._UNDO_ALLOWED)


class TestApercu(unittest.TestCase):
    def test_preview_scalaire_compte_les_modifies(self):
        scalar = P.SCALAR_ACTIONS[("exemplaire", "set_statut")]
        # 1er fetchall = capture avant ; 2e = labels (vide)
        cur = FakeCursor([
            [{"id": 1, "statut": "disponible"},
             {"id": 2, "statut": "pretee"},
             {"id": 3, "statut": "disponible"}],
            [],
        ])
        resp = P._preview_response(cur, "exemplaire", "set_statut", scalar,
                                   {"valeur": "disponible"}, [1, 2, 3])
        self.assertTrue(resp["dry_run"])
        self.assertTrue(resp["previsualisable"])
        self.assertTrue(resp["undoable"])
        self.assertEqual(resp["total"], 3)
        self.assertEqual(resp["nb_modifies"], 1)  # seul l'exemplaire 2 (pretee→disponible) change
        self.assertEqual(resp["colonne"], "statut")
        self.assertEqual(len(resp["apercu"]), 3)

    def test_preview_action_non_scalaire(self):
        resp = P._preview_response(FakeCursor([]), "notice", "set_zone", None, {}, [1, 2])
        self.assertFalse(resp["previsualisable"])
        self.assertFalse(resp["undoable"])
        self.assertEqual(resp["total"], 2)


if __name__ == "__main__":
    unittest.main()
