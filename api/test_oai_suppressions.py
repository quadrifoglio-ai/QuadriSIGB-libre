"""Exposition des suppressions par l'entrepôt OAI-PMH.

Tests hors base : forme de l'en-tête servi pour une notice supprimée, déclaration
du dépôt, et construction de la requête qui sélectionne les suppressions selon le
set demandé.

Usage : docker exec quadrisigb-api python -m unittest test_oai_suppressions
"""
import unittest

from services import historique_catalogage as hist


class TestEnteteSupprime(unittest.TestCase):
    def setUp(self):
        from routers import oai_router
        self.oai = oai_router

    def test_notice_supprimee_porte_le_statut_deleted(self):
        xml = self.oai._header_xml({
            "id": 42, "datestamp": "2026-07-14T09:12:03Z",
            "type_doc": "monographie", "site_ids": [2], "deleted": True,
        })
        self.assertIn('<header status="deleted">', xml)
        self.assertIn("oai:quadrisigb:notice:42", xml)
        self.assertIn("<setSpec>site:2</setSpec>", xml)

    def test_notice_vivante_ne_porte_aucun_statut(self):
        xml = self.oai._header_xml({
            "id": 42, "datestamp": "2026-07-14T09:12:03Z",
            "type_doc": "monographie", "site_ids": [], "deleted": False,
        })
        self.assertIn("<header>", xml)
        self.assertNotIn("status=", xml)

    def test_le_depot_declare_conserver_les_suppressions(self):
        import inspect
        source = inspect.getsource(self.oai._handle_identify)
        self.assertIn("<deletedRecord>persistent</deletedRecord>", source)
        self.assertNotIn("<deletedRecord>no</deletedRecord>", source)

    def test_une_notice_supprimee_est_servie_sans_metadonnees(self):
        import inspect
        source = inspect.getsource(self.oai._handle_list_records)
        # Le protocole interdit d'accompagner un status="deleted" de métadonnées.
        self.assertIn('if h.get("deleted")', source)


class TestSelectionDesSuppressions(unittest.TestCase):
    def test_sans_set_toutes_les_suppressions(self):
        sql, params = hist.sql_notices_supprimees(None, None, None, None)
        self.assertIn("h.action = 'suppression'", sql)
        self.assertIn("GROUP BY h.notice_id", sql)
        self.assertEqual(params, [])

    def test_une_notice_restauree_n_est_plus_annoncee(self):
        sql, _ = hist.sql_notices_supprimees(None, None, None, None)
        self.assertIn("NOT EXISTS", sql)
        self.assertIn("n2.statut <> 'supprime'", sql)

    def test_filtres_de_date_pour_le_moissonnage_incremental(self):
        sql, params = hist.sql_notices_supprimees("2026-01-01T00:00:00Z",
                                                  "2026-12-31T23:59:59Z", None, None)
        self.assertIn("h.created_at >= %s", sql)
        self.assertIn("h.created_at <= %s", sql)
        self.assertEqual(len(params), 2)

    def test_set_bibliotheque_ajoute_les_departs_d_exemplaire(self):
        sql, params = hist.sql_notices_supprimees(None, None, "site", "2")
        self.assertIn("h.site_id = %s", sql)
        # Une notice qui a quitté la bibliothèque a disparu du point de vue
        # d'un moissonneur abonné à ce set.
        self.assertIn("h.action = 'suppression_exemplaire'", sql)
        self.assertIn("UNION ALL", sql)
        self.assertIn("2", params)

    def test_set_type_document_lit_le_type_conserve_dans_la_trace(self):
        sql, params = hist.sql_notices_supprimees(None, None, "type", "periodique")
        self.assertIn("h.champ = 'type_doc'", sql)
        self.assertIn("periodique", params)
        # Hors set « bibliothèque », pas de branche sur les exemplaires.
        self.assertNotIn("suppression_exemplaire", sql)

    def test_les_colonnes_permettent_l_union_avec_les_notices_vivantes(self):
        sql, _ = hist.sql_notices_supprimees(None, None, None, None)
        for colonne in ("AS id", "AS updated_at", "AS type_doc", "AS deleted"):
            self.assertIn(colonne, sql)


if __name__ == "__main__":
    unittest.main()
