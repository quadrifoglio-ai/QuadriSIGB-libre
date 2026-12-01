"""Diffusion du modèle entités-relations par l'entrepôt de moissonnage.

Le protocole impose qu'un format annoncé soit servi : on vérifie donc à la fois
la déclaration du format et le contenu produit, sans base de données.
"""
import unittest
import xml.etree.ElementTree as ET

from services import entites_relations
from services.entites_relations import ESPACES


NOTICE = {
    "id": 42,
    "type_doc": "monographie",
    "zones": [
        {"code": "101", "sous_zones": [{"code": "a", "valeur": "fre"},
                                       {"code": "c", "valeur": "eng"}]},
        {"code": "200", "sous_zones": [{"code": "a", "valeur": "Le Seigneur des Anneaux"},
                                       {"code": "e", "valeur": "la communauté de l'anneau"}]},
        {"code": "210", "sous_zones": [{"code": "a", "valeur": "Paris"},
                                       {"code": "c", "valeur": "Christian Bourgois"},
                                       {"code": "d", "valeur": "2003"}]},
        {"code": "500", "sous_zones": [{"code": "a", "valeur": "Lord of the Rings"}]},
        {"code": "700", "sous_zones": [{"code": "a", "valeur": "Tolkien"},
                                       {"code": "b", "valeur": "John Ronald Reuel"}]},
        {"code": "010", "sous_zones": [{"code": "a", "valeur": "978-2-267-01316-6"}]},
    ],
    "exemplaires": [
        {"id": 7, "cote": "R TOL", "code_barre": "0001", "site_nom": "Bibliothèque centrale"},
    ],
}


class ProjectionEnEntites(unittest.TestCase):

    def test_les_quatre_entites_sont_produites(self):
        entites = entites_relations.entites_depuis_notice(NOTICE)
        self.assertEqual(entites["oeuvre"]["titre"], "Lord of the Rings")
        self.assertEqual(entites["edition"]["titre"], "Le Seigneur des Anneaux")
        self.assertEqual(entites["realisation"]["langue"], "fre")
        self.assertTrue(entites["realisation"]["traduction"])
        self.assertEqual(len(entites["exemplaires"]), 1)


class EcritureEnDonneesLiees(unittest.TestCase):

    def setUp(self):
        self.entites = entites_relations.entites_depuis_notice(NOTICE)

    def test_la_declaration_xml_se_retire_pour_l_enchassement(self):
        avec = entites_relations.en_rdf_xml(self.entites, "https://exemple.test/entites")
        sans = entites_relations.en_rdf_xml(self.entites, "https://exemple.test/entites",
                                            declaration=False)
        self.assertTrue(avec.startswith("<?xml"))
        self.assertFalse(sans.startswith("<?xml"))
        self.assertTrue(sans.lstrip().startswith("<rdf:RDF"))
        self.assertIn(sans, avec)

    def test_le_document_est_bien_forme_et_porte_les_espaces_de_noms(self):
        rdf = entites_relations.en_rdf_xml(self.entites, "https://exemple.test/entites",
                                           declaration=False)
        racine = ET.fromstring(rdf)
        self.assertTrue(racine.tag.endswith("RDF"))
        oeuvres = racine.findall(f"{{{ESPACES['bf']}}}Work")
        instances = racine.findall(f"{{{ESPACES['bf']}}}Instance")
        self.assertEqual(len(oeuvres), 2)      # œuvre + réalisation
        self.assertEqual(len(instances), 1)    # édition matérielle

    def test_les_adresses_portent_la_racine_demandee(self):
        rdf = entites_relations.en_rdf_xml(self.entites, "https://catalogue.exemple.test/entites",
                                           declaration=False)
        self.assertIn("https://catalogue.exemple.test/entites/oeuvre/", rdf)
        self.assertNotIn("catalogue.exemple.fr", rdf)

    def test_une_racine_terminee_par_une_barre_ne_double_pas_le_separateur(self):
        rdf = entites_relations.en_rdf_xml(self.entites, "https://exemple.test/entites/",
                                           declaration=False)
        self.assertNotIn("entites//oeuvre", rdf)


class FormatDeclareParLEntrepot(unittest.TestCase):
    """Le format doit être annoncé et accepté partout où le protocole l'exige."""

    def setUp(self):
        from routers import oai_router
        self.oai = oai_router

    def test_le_format_figure_parmi_les_formats_supportes(self):
        self.assertIn(self.oai.ENTITES_PREFIX, self.oai.FORMATS_SUPPORTES)
        self.assertIn("oai_dc", self.oai.FORMATS_SUPPORTES)
        self.assertIn("unimarc", self.oai.FORMATS_SUPPORTES)

    def test_l_espace_de_noms_et_le_schema_sont_declares(self):
        self.assertTrue(self.oai.ENTITES_NS.startswith("http"))
        self.assertTrue(self.oai.ENTITES_SCHEMA.startswith("http"))
        self.assertEqual(self.oai.ENTITES_NS, ESPACES["bf"])

    def test_l_enveloppe_des_metadonnees_est_bien_formee(self):
        bloc = self.oai._build_oai_entites(
            NOTICE["id"], NOTICE["type_doc"], NOTICE["zones"],
            NOTICE["exemplaires"], "https://exemple.test/entites")
        racine = ET.fromstring(bloc)
        self.assertTrue(racine.tag.endswith("RDF"))
        self.assertIn("https://exemple.test/entites/edition/m42", bloc)


class RegroupementDesProjections(unittest.TestCase):

    def test_trois_editions_d_un_meme_texte_donnent_une_seule_oeuvre(self):
        projections = []
        for annee in ("2001", "2003", "2010"):
            notice = {**NOTICE, "id": int(annee),
                      "zones": [z if z["code"] != "210" else
                                {"code": "210", "sous_zones": [{"code": "d", "valeur": annee}]}
                                for z in NOTICE["zones"]]}
            projections.append(entites_relations.entites_depuis_notice(notice))
        resultat = entites_relations.regrouper_par_oeuvre(projections)
        self.assertEqual(resultat["nb_oeuvres"], 1)
        self.assertEqual(resultat["nb_editions"], 3)
        self.assertEqual(resultat["regroupees"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
