"""Réglage individuel des fonctions d'intelligence artificielle (sans base).

Vérifie que la préférence est portée par le compte, qu'elle vaut « actif » par
défaut, et surtout qu'elle est appliquée par le serveur : les suggestions ne
sont plus calculées et l'agent conversationnel refuse la demande. Un réglage
qui se contenterait de masquer un bloc dans le navigateur ne serait pas un
réglage.

Usage : docker exec quadrisigb-api python -m unittest test_preferences_ia
"""
import inspect
import unittest

from fastapi import HTTPException

from services import preferences_agent as P


class FakeCursor:
    def __init__(self, conn):
        self.conn = conn

    def execute(self, sql, params=None):
        self.conn.requetes.append((sql, params))
        if sql.startswith("SELECT"):
            self.conn.dernier_select = sql

    def fetchone(self):
        return self.conn.ligne

    def close(self):
        pass


class FakeConn:
    def __init__(self, ligne=None):
        self.ligne = ligne
        self.requetes = []
        self.commits = 0
        self.dernier_select = ""

    def cursor(self, dictionary=False):
        return FakeCursor(self)

    def commit(self):
        self.commits += 1


class TestLecture(unittest.TestCase):
    def test_colonnes_portees_par_le_compte(self):
        self.assertEqual(P.PREFERENCES,
                         {"suggestions": "pref_ia_suggestions", "assistant": "pref_ia_assistant"})

    def test_actif_par_defaut_si_le_compte_est_introuvable(self):
        self.assertEqual(P.lire(FakeConn(None), 7), {"suggestions": True, "assistant": True})

    def test_actif_par_defaut_si_la_migration_n_a_pas_tourne(self):
        class ConnSansColonne:
            def cursor(self, dictionary=False):
                raise RuntimeError("Unknown column")
        self.assertTrue(P.lire(ConnSansColonne(), 7)["suggestions"])

    def test_lecture_des_deux_valeurs(self):
        conn = FakeConn({"pref_ia_suggestions": 0, "pref_ia_assistant": 1})
        self.assertEqual(P.lire(conn, 7), {"suggestions": False, "assistant": True})

    def test_autorise_suit_la_preference(self):
        conn = FakeConn({"pref_ia_suggestions": 0, "pref_ia_assistant": 1})
        self.assertFalse(P.autorise(conn, {"sub": "7"}, "suggestions"))
        self.assertTrue(P.autorise(conn, {"sub": "7"}, "assistant"))


class TestEcriture(unittest.TestCase):
    def test_seules_les_cles_fournies_sont_ecrites(self):
        conn = FakeConn({"pref_ia_suggestions": 0, "pref_ia_assistant": 1})
        P.enregistrer(conn, 7, {"suggestions": False, "assistant": None})
        maj = [s for s, _ in conn.requetes if s.startswith("UPDATE")]
        self.assertEqual(len(maj), 1)
        self.assertIn("pref_ia_suggestions=%s", maj[0])
        self.assertNotIn("pref_ia_assistant", maj[0])

    def test_aucune_ecriture_sans_valeur(self):
        conn = FakeConn({"pref_ia_suggestions": 1, "pref_ia_assistant": 1})
        P.enregistrer(conn, 7, {})
        self.assertFalse([s for s, _ in conn.requetes if s.startswith("UPDATE")])
        self.assertEqual(conn.commits, 0)


class TestGardes(unittest.TestCase):
    """La préférence est appliquée par le serveur, pas seulement affichée."""

    def test_suggestions_non_calculees(self):
        from routers.search import semantic_search_endpoint
        source = inspect.getsource(semantic_search_endpoint)
        position_garde = source.index('preferences_agent.autorise')
        position_calcul = source.index('semantic_search.is_available')
        self.assertLess(position_garde, position_calcul,
                        "La garde doit précéder le calcul, pas le suivre")

    def test_suggestions_rendent_une_liste_vide(self):
        from routers import search
        conn = FakeConn({"pref_ia_suggestions": 0, "pref_ia_assistant": 1})
        reponse = search.semantic_search_endpoint(q="renaissance", limit=10,
                                                  conn=conn, user={"sub": "7"})
        self.assertEqual(reponse["hits"], [])
        self.assertTrue(reponse["desactive_par_agent"])

    def test_agent_conversationnel_refuse(self):
        from routers.assistant_router import repondre_agent, Question
        conn = FakeConn({"pref_ia_suggestions": 1, "pref_ia_assistant": 0})
        with self.assertRaises(HTTPException) as e:
            repondre_agent(Question(question="Des livres sur la Renaissance ?"),
                           conn, {"sub": "7"})
        self.assertEqual(e.exception.status_code, 403)
        self.assertIn("Préférences", e.exception.detail)

    def test_etat_expose_a_l_interface(self):
        from routers.assistant_router import etat_pour_agent
        conn = FakeConn({"pref_ia_suggestions": 1, "pref_ia_assistant": 0})
        self.assertEqual(etat_pour_agent(conn, {"sub": "7"}), {"actif": False})


class TestRoutes(unittest.TestCase):
    def test_routes_de_preferences(self):
        from routers.users_router import router
        chemins = {(r.path, tuple(sorted(r.methods))) for r in router.routes}
        self.assertIn(("/api/auth/preferences", ("GET",)), chemins)
        self.assertIn(("/api/auth/preferences", ("PUT",)), chemins)

    def test_routes_de_l_agent_professionnel(self):
        from routers.assistant_router import router
        chemins = {r.path for r in router.routes}
        self.assertIn("/api/assistant/question", chemins)
        self.assertIn("/api/assistant/etat", chemins)


class TestMigration(unittest.TestCase):
    def test_migration_idempotente_et_enregistree(self):
        import init_db
        source = inspect.getsource(init_db.add_preferences_ia_agent)
        self.assertIn("information_schema.columns", source)
        self.assertIn("pref_ia_suggestions", source)
        self.assertIn("pref_ia_assistant", source)
        self.assertIn("DEFAULT 1", source)
        self.assertIn("add_preferences_ia_agent(conn)",
                      inspect.getsource(init_db.wait_and_init))


if __name__ == "__main__":
    unittest.main()
