"""Tests unitaires des modules optionnels — sans base réelle.

Valident le registre, la lecture de l'état, la règle d'activation en cascade et
la garde d'API. La base est remplacée par une connexion factice (FakeConn) qui
rejoue les lignes de parametres_globaux — aucune base requise.

Usage : depuis le container API,
    docker exec quadrisigb-api python -m unittest test_modules.py
"""
import unittest

from fastapi import HTTPException

from services import modules as M


class FakeCursor:
    def __init__(self, lignes):
        self._lignes = lignes
        self._resultat = []

    def execute(self, sql, params=None):
        # Le seul SELECT du module filtre sur le préfixe des clés.
        assert "parametres_globaux" in sql, sql
        self._resultat = list(self._lignes)

    def fetchall(self):
        return self._resultat

    def close(self):
        pass


class FakeConn:
    """Rejoue un jeu de lignes (cle, valeur) tel que le renverrait la base."""

    def __init__(self, etat: dict):
        # etat : {"ressources_electroniques": True, ...} -> lignes préfixées
        self._lignes = [
            (M.PREFIXE + cle, "true" if actif else "false")
            for cle, actif in etat.items()
        ]

    def cursor(self, *a, **kw):
        return FakeCursor(self._lignes)


RE = "ressources_electroniques"
IC = "index_central"
ES = "enseignement_superieur"


class TestRegistre(unittest.TestCase):
    def test_les_trois_modules_sont_declares(self):
        self.assertEqual({m.cle for m in M.MODULES}, {RE, IC, ES})

    def test_chaque_module_decrit_ce_qu_il_ouvre(self):
        for m in M.MODULES:
            self.assertTrue(m.nom and m.resume, m.cle)
            self.assertGreaterEqual(len(m.apporte), 3, m.cle)

    def test_les_prerequis_pointent_vers_des_modules_existants(self):
        for m in M.MODULES:
            for p in m.prerequis:
                self.assertIn(p, M.PAR_CLE, f"{m.cle} dépend de {p}, inconnu")

    def test_cle_de_parametre_prefixee(self):
        self.assertEqual(M.PAR_CLE[RE].cle_parametre, "module_ressources_electroniques")

    def test_seul_l_enseignement_superieur_est_invisible_du_public(self):
        self.assertTrue(M.PAR_CLE[RE].public)
        self.assertTrue(M.PAR_CLE[IC].public)
        self.assertFalse(M.PAR_CLE[ES].public)


class TestEtat(unittest.TestCase):
    def test_base_vierge_tout_eteint(self):
        etat = M.etat_modules(FakeConn({}))
        self.assertEqual(set(etat), {RE, IC, ES})
        self.assertFalse(any(etat.values()))

    def test_cle_absente_vaut_eteint(self):
        # Une base antérieure aux modules ne porte aucune clé : rien ne s'ouvre.
        self.assertFalse(M.module_actif(FakeConn({}), RE))

    def test_activation_simple(self):
        self.assertTrue(M.module_actif(FakeConn({RE: True}), RE))


class TestCascade(unittest.TestCase):
    def test_module_dependant_reste_ferme_si_le_prerequis_est_eteint(self):
        conn = FakeConn({RE: False, IC: True})
        self.assertFalse(M.module_actif(conn, IC))

    def test_module_dependant_ouvert_si_le_prerequis_est_actif(self):
        conn = FakeConn({RE: True, IC: True})
        self.assertTrue(M.module_actif(conn, IC))

    def test_enseignement_superieur_depend_aussi_des_ressources(self):
        self.assertFalse(M.module_actif(FakeConn({RE: False, ES: True}), ES))
        self.assertTrue(M.module_actif(FakeConn({RE: True, ES: True}), ES))

    def test_prerequis_manquants_nomme_ce_qui_bloque(self):
        etat = M.etat_modules(FakeConn({RE: False, IC: True}))
        self.assertEqual(M.prerequis_manquants(IC, etat), [RE])
        self.assertEqual(M.prerequis_manquants(RE, etat), [])

    def test_module_inconnu_n_est_jamais_actif(self):
        self.assertFalse(M.module_actif(FakeConn({RE: True}), "inexistant"))


class TestGarde(unittest.TestCase):
    def test_module_inconnu_refuse_a_la_declaration(self):
        # Erreur au chargement du routeur, pas à l'exécution : une faute de frappe
        # dans la clé doit casser au démarrage, pas silencieusement fermer une route.
        with self.assertRaises(ValueError):
            M.exige_module("pas_un_module")

    def test_module_eteint_repond_404_et_non_403(self):
        # 404 délibéré : un module éteint n'existe pas et n'annonce pas son existence.
        garde = M.exige_module(RE)
        with self.assertRaises(HTTPException) as ctx:
            garde(conn=FakeConn({RE: False}))
        self.assertEqual(ctx.exception.status_code, 404)

    def test_module_actif_laisse_passer(self):
        garde = M.exige_module(RE)
        self.assertTrue(garde(conn=FakeConn({RE: True})))

    def test_garde_d_un_module_dependant_suit_la_cascade(self):
        garde = M.exige_module(IC)
        with self.assertRaises(HTTPException) as ctx:
            garde(conn=FakeConn({RE: False, IC: True}))
        self.assertEqual(ctx.exception.status_code, 404)
        self.assertTrue(garde(conn=FakeConn({RE: True, IC: True})))


class TestAmorceBase(unittest.TestCase):
    def test_toutes_les_cles_sont_amorcees_a_false_dans_init_db(self):
        # Un module déclaré sans seed n'apparaîtrait pas dans les paramètres
        # généraux : le contrôle évite l'oubli au moment d'en ajouter un.
        with open("init_db.py", encoding="utf-8") as f:
            source = f.read()
        for m in M.MODULES:
            self.assertIn(f"('{m.cle_parametre}', 'false'", source, m.cle)


if __name__ == "__main__":
    unittest.main(verbosity=2)
