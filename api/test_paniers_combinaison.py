"""Combinaison de deux paniers par ET, OU et SAUF (sans base).

La base est remplacée par une connexion factice qui enregistre les requêtes :
le test porte sur la sémantique des trois opérateurs, sur le refus des cas qui
produiraient un panier incohérent, et sur le fait que le calcul reste
ensembliste — aucun chargement des listes en mémoire, un panier n'étant pas
plafonné par le logiciel.

Usage : docker exec quadrisigb-api python -m unittest test_paniers_combinaison
"""
import re
import unittest

from fastapi import HTTPException

from routers.paniers_router import (CombinaisonIn, _COMBINAISONS, combiner_paniers,
                                    router)


class FakeCursor:
    def __init__(self, conn, dictionnaire):
        self.conn = conn
        self.dictionnaire = dictionnaire
        self._resultat = None
        self.lastrowid = 99
        self.rowcount = 0

    def execute(self, sql, params=None):
        self.conn.requetes.append((sql, params))
        if sql.startswith("SELECT id, nom, type_entite FROM paniers"):
            self._resultat = self.conn.paniers.get(params[0])
        elif sql.startswith("SELECT COUNT(*)"):
            self._resultat = {"total": self.conn.total}
        elif sql.startswith("INSERT INTO paniers"):
            self.lastrowid = 99
        elif sql.startswith("INSERT IGNORE INTO panier_items"):
            self.rowcount = self.conn.total

    def fetchone(self):
        return self._resultat

    def close(self):
        pass


class FakeConn:
    def __init__(self, paniers, total=0):
        self.paniers = paniers
        self.total = total
        self.requetes = []
        self.commits = 0

    def cursor(self, dictionary=False):
        return FakeCursor(self, dictionary)

    def commit(self):
        self.commits += 1


UTILISATEUR = {"sub": "7"}
PANIERS = {
    1: {"id": 1, "nom": "Magasin B", "type_entite": "exemplaire"},
    2: {"id": 2, "nom": "Déjà pointés", "type_entite": "exemplaire"},
    3: {"id": 3, "nom": "Nouveautés", "type_entite": "notice"},
}


class TestOperateurs(unittest.TestCase):
    def test_trois_operateurs_declares(self):
        self.assertEqual(set(_COMBINAISONS), {"et", "ou", "sauf"})

    def test_et_est_une_intersection(self):
        sql = _COMBINAISONS["et"]
        self.assertIn("JOIN panier_items b", sql)
        self.assertNotIn("LEFT JOIN", sql)

    def test_ou_est_une_reunion_sans_doublon(self):
        self.assertIn("DISTINCT", _COMBINAISONS["ou"])

    def test_sauf_est_une_difference(self):
        sql = _COMBINAISONS["sauf"]
        self.assertIn("LEFT JOIN panier_items b", sql)
        self.assertIn("b.item_id IS NULL", sql)

    def test_aucun_chargement_en_memoire(self):
        """Le résultat est inséré par INSERT ... SELECT, pas ligne à ligne."""
        import inspect
        source = inspect.getsource(combiner_paniers)
        self.assertIn("INSERT IGNORE INTO panier_items", source)
        self.assertIn("SELECT %(pid)s, item_id", source)
        self.assertNotIn("fetchall", source)


class TestRefus(unittest.TestCase):
    def _appel(self, **kwargs):
        corps = {"panier_a_id": 1, "panier_b_id": 2, "operateur": "et"}
        corps.update(kwargs)
        return combiner_paniers(CombinaisonIn(**corps), FakeConn(PANIERS), UTILISATEUR)

    def test_operateur_inconnu(self):
        with self.assertRaises(HTTPException) as e:
            self._appel(operateur="xor")
        self.assertEqual(e.exception.status_code, 400)

    def test_deux_fois_le_meme_panier(self):
        with self.assertRaises(HTTPException) as e:
            self._appel(panier_b_id=1)
        self.assertEqual(e.exception.status_code, 400)

    def test_natures_differentes_refusees(self):
        with self.assertRaises(HTTPException) as e:
            self._appel(panier_b_id=3)
        self.assertEqual(e.exception.status_code, 400)
        self.assertIn("nature", e.exception.detail)

    def test_panier_d_un_autre_compte_introuvable(self):
        with self.assertRaises(HTTPException) as e:
            self._appel(panier_a_id=42)
        self.assertEqual(e.exception.status_code, 404)


class TestExecution(unittest.TestCase):
    def test_apercu_ne_cree_rien(self):
        conn = FakeConn(PANIERS, total=17)
        reponse = combiner_paniers(
            CombinaisonIn(panier_a_id=1, panier_b_id=2, operateur="sauf", dry_run=True),
            conn, UTILISATEUR)
        self.assertTrue(reponse["dry_run"])
        self.assertEqual(reponse["total"], 17)
        self.assertEqual(conn.commits, 0)
        self.assertFalse(any(s.startswith("INSERT") for s, _ in conn.requetes))

    def test_creation_du_troisieme_panier(self):
        conn = FakeConn(PANIERS, total=5)
        reponse = combiner_paniers(
            CombinaisonIn(panier_a_id=1, panier_b_id=2, operateur="et"), conn, UTILISATEUR)
        self.assertEqual(reponse["id"], 99)
        self.assertEqual(reponse["nb_items"], 5)
        self.assertEqual(reponse["type_entite"], "exemplaire")
        self.assertEqual(conn.commits, 1)

    def test_nom_deduit_des_deux_paniers(self):
        reponse = combiner_paniers(
            CombinaisonIn(panier_a_id=1, panier_b_id=2, operateur="sauf"),
            FakeConn(PANIERS, total=3), UTILISATEUR)
        self.assertEqual(reponse["nom"], "Magasin B SAUF Déjà pointés")

    def test_nom_fourni_tronque_a_la_colonne(self):
        reponse = combiner_paniers(
            CombinaisonIn(panier_a_id=1, panier_b_id=2, operateur="ou", nom="N" * 200),
            FakeConn(PANIERS, total=1), UTILISATEUR)
        self.assertEqual(len(reponse["nom"]), 100)

    def test_les_paniers_d_origine_ne_sont_pas_modifies(self):
        conn = FakeConn(PANIERS, total=4)
        combiner_paniers(CombinaisonIn(panier_a_id=1, panier_b_id=2, operateur="et"),
                         conn, UTILISATEUR)
        for sql, _params in conn.requetes:
            self.assertFalse(re.match(r"\s*(UPDATE|DELETE)", sql), sql)


class TestRoute(unittest.TestCase):
    def test_route_declaree_avant_les_routes_a_parametre(self):
        chemins = [r.path for r in router.routes]
        self.assertIn("/api/paniers/combiner", chemins)
        self.assertLess(chemins.index("/api/paniers/combiner"),
                        chemins.index("/api/paniers/{pid}/items"))


if __name__ == "__main__":
    unittest.main()
