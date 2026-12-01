"""Fusion multi-notices + sélection de zones.

Tests légers : présence des routes et schéma d'entrée.
Usage : docker exec quadrisigb-api python -m unittest test_merge
"""
import unittest
from routers.notices import router, MergeMultiIn


class TestMergeMulti(unittest.TestCase):
    def test_schema(self):
        m = MergeMultiIn(target_id=1, source_ids=[2, 3])
        self.assertEqual(m.target_id, 1)
        self.assertEqual(m.source_ids, [2, 3])
        self.assertEqual(m.prendre_zones, [])
        m2 = MergeMultiIn(target_id=1, source_ids=[2], prendre_zones=["200", "700"])
        self.assertEqual(m2.prendre_zones, ["200", "700"])

    def test_routes_presentes(self):
        paths = {getattr(r, "path", "") for r in router.routes}
        self.assertIn("/api/notices/merge", paths)
        self.assertIn("/api/notices/merge-preview", paths)


if __name__ == "__main__":
    unittest.main()
