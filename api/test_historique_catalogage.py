"""Historique des interventions sur les notices et les autorités.

Tests hors base : comparaison de deux états de notice, écriture groupée des
lignes, présence des routes de consultation. La partie base de données est
vérifiée par le chargement du schéma au démarrage.

Usage : docker exec quadrisigb-api python -m unittest test_historique_catalogage
"""
import unittest

from services import historique_catalogage as hist


class CurseurFactice:
    """Recueille les requêtes exécutées, pour compter les allers-retours."""

    def __init__(self):
        self.requetes = []

    def execute(self, sql, params=None):
        self.requetes.append((sql, params))


def _zone(code, *couples):
    return {"code": code, "sous_zones": [{"code": c, "valeur": v} for c, v in couples]}


class TestComparaisonDeZones(unittest.TestCase):
    def test_signature_reduit_aux_couples_zone_sous_zone(self):
        sig = hist.signature_zones([_zone("200", ("a", "Le petit prince"), ("f", "Saint-Exupery"))])
        self.assertEqual(sig["200$a"], "Le petit prince")
        self.assertEqual(sig["200$f"], "Saint-Exupery")

    def test_occurrences_repetees_sont_jointes(self):
        sig = hist.signature_zones([_zone("606", ("a", "Roman")), _zone("606", ("a", "Aviation"))])
        self.assertEqual(sig["606$a"], "Roman | Aviation")

    def test_differences_ajout_modification_retrait(self):
        avant = [_zone("200", ("a", "Titre ancien")), _zone("330", ("a", "Resume"))]
        apres = [_zone("200", ("a", "Titre nouveau"), ("e", "sous-titre"))]
        diff = dict((champ, (a, b)) for champ, a, b in hist.diff_zones(avant, apres))
        self.assertEqual(diff["200$a"], ("Titre ancien", "Titre nouveau"))
        self.assertEqual(diff["200$e"], ("", "sous-titre"))
        self.assertEqual(diff["330$a"], ("Resume", ""))

    def test_aucune_difference_aucune_ligne(self):
        zones = [_zone("200", ("a", "Identique"))]
        self.assertEqual(hist.diff_zones(zones, list(zones)), [])
        cur = CurseurFactice()
        ecrites = hist.journal_modification_notice(cur, 1, zones, list(zones))
        self.assertEqual(ecrites, 0)
        self.assertEqual(cur.requetes, [])   # un enregistrement sans changement n'écrit rien


class TestEcritureGroupee(unittest.TestCase):
    def test_un_lot_de_notices_tient_en_une_requete(self):
        cur = CurseurFactice()
        hist.journal_notices_lot(cur, list(range(500)), "import", origine="reprise")
        self.assertEqual(len(cur.requetes), 1,
                         "un chargement de masse ne doit pas écrire ligne par ligne")
        sql, params = cur.requetes[0]
        self.assertEqual(sql.count("(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"), 500)
        self.assertEqual(len(params), 500 * 10)

    def test_lot_vide_n_ecrit_rien(self):
        cur = CurseurFactice()
        hist.journal_notices_lot(cur, [], "import")
        self.assertEqual(cur.requetes, [])

    def test_agent_recopie_depuis_le_jeton(self):
        cur = CurseurFactice()
        hist.journal_notice(cur, 12, "creation", user={"sub": "7", "login": "mdupont"})
        _, params = cur.requetes[0]
        self.assertIn(7, params)            # identifiant du compte
        self.assertIn("mdupont", params)    # login recopié en clair

    def test_sans_agent_la_ligne_reste_ecrite(self):
        cur = CurseurFactice()
        hist.journal_notice(cur, 12, "moissonnage", origine="moissonnage")
        self.assertEqual(len(cur.requetes), 1)

    def test_suppression_ecrit_la_ligne_generale_et_les_lignes_par_site(self):
        cur = CurseurFactice()
        hist.tombstone_notices(cur, [3, 4], user={"sub": "1", "login": "agent"})
        self.assertEqual(len(cur.requetes), 2)
        self.assertNotIn("site_id", cur.requetes[0][0])
        self.assertIn("e.site_id", cur.requetes[1][0])
        # La trace se fabrique depuis l'état encore présent en base.
        self.assertIn("FROM notices n", cur.requetes[0][0])


class TestRoutesDeConsultation(unittest.TestCase):
    def test_routes_presentes(self):
        from routers.historique_router import router
        chemins = {getattr(r, "path", "") for r in router.routes}
        self.assertIn("/api/historique/notice/{notice_id}", chemins)
        self.assertIn("/api/historique/autorite/{autorite_id}", chemins)
        self.assertIn("/api/historique/recherche", chemins)
        self.assertIn("/api/historique/intervenants", chemins)


class TestMigrationAuDemarrage(unittest.TestCase):
    def test_la_migration_est_appelee_au_demarrage(self):
        import inspect
        import init_db
        source = inspect.getsource(init_db.wait_and_init)
        self.assertIn("add_historique_catalogage(conn)", source,
                      "la migration doit s'appliquer au démarrage, jamais à la main")

    def test_les_tables_ne_portent_pas_de_cle_etrangere(self):
        import inspect
        import init_db
        source = inspect.getsource(init_db.add_historique_catalogage)
        self.assertIn("CREATE TABLE IF NOT EXISTS notice_hist", source)
        self.assertIn("CREATE TABLE IF NOT EXISTS autorite_hist", source)
        # Une clé étrangère en cascade effacerait la trace au moment où elle sert.
        debut = source.index("CREATE TABLE IF NOT EXISTS notice_hist")
        fin = source.index("CREATE TABLE IF NOT EXISTS autorite_hist")
        self.assertNotIn("FOREIGN KEY", source[debut:fin])


if __name__ == "__main__":
    unittest.main()
