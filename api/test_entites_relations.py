"""Tests de la projection des notices au modèle entités-relations.

Sans base. Deux erreurs sont cherchées : inventer une entité que la notice ne
porte pas — elle se propagerait ensuite dans le web de données — et manquer le
regroupement de deux éditions d'un même texte, qui est tout l'intérêt du modèle.

Usage :
    python -m unittest test_entites_relations.py
"""

import unittest

from services import entites_relations as ER


def zone(code, **sous_zones):
    return {"code": code,
            "sous_zones": [{"code": c, "valeur": v} for c, v in sous_zones.items()]}


NOTICE = {
    "id": 412,
    "type_doc": "monographie",
    "zones": [
        zone("010", a="978-2-07-040850-4"),
        zone("101", a="fre", c="eng"),
        zone("200", a="Le Petit Prince", e="conte"),
        zone("205", a="Nouvelle édition"),
        zone("210", a="Paris", c="Gallimard", d="2019"),
        zone("215", a="97 p."),
        zone("606", a="Littérature de jeunesse"),
        zone("700", a="Saint-Exupéry", b="Antoine de"),
    ],
    "exemplaires": [{"id": 900, "cote": "R SAI", "code_barre": "123", "site_nom": "Campus centre"}],
}


class TestProjection(unittest.TestCase):

    def setUp(self):
        self.entites = ER.entites_depuis_notice(NOTICE)

    def test_quatre_niveaux_produits(self):
        self.assertEqual(set(self.entites), {"oeuvre", "realisation", "edition", "exemplaires"})

    def test_l_oeuvre_porte_le_titre_et_son_auteur(self):
        oeuvre = self.entites["oeuvre"]
        self.assertEqual(oeuvre["titre"], "Le Petit Prince")
        self.assertEqual(oeuvre["auteur"]["nom"], "Saint-Exupéry, Antoine de")
        self.assertFalse(oeuvre["auteur"]["collectivite"])

    def test_le_titre_uniforme_prime_pour_l_oeuvre(self):
        notice = {**NOTICE, "zones": NOTICE["zones"] + [zone("500", a="Petit Prince (Le)")]}
        self.assertEqual(ER.entites_depuis_notice(notice)["oeuvre"]["titre"],
                         "Petit Prince (Le)")

    def test_la_realisation_porte_la_langue(self):
        self.assertEqual(self.entites["realisation"]["langue"], "fre")

    def test_la_traduction_est_reperee_quand_elle_est_ecrite(self):
        self.assertTrue(self.entites["realisation"]["traduction"])

    def test_pas_de_traduction_inventee(self):
        # Une notice sans langue d'origine ne permet pas de l'affirmer.
        notice = {**NOTICE, "zones": [z for z in NOTICE["zones"] if z["code"] != "101"]
                                     + [zone("101", a="fre")]}
        self.assertFalse(ER.entites_depuis_notice(notice)["realisation"]["traduction"])

    def test_l_edition_porte_la_publication(self):
        edition = self.entites["edition"]
        self.assertEqual(edition["lieu"], "Paris")
        self.assertEqual(edition["editeur"], "Gallimard")
        self.assertEqual(edition["date"], "2019")
        self.assertEqual(edition["mention_edition"], "Nouvelle édition")
        self.assertEqual(edition["etendue"], "97 p.")

    def test_l_identifiant_est_denude(self):
        self.assertEqual(self.entites["edition"]["isbn"], ["9782070408504"])

    def test_les_exemplaires_deviennent_des_entites(self):
        self.assertEqual(len(self.entites["exemplaires"]), 1)
        self.assertEqual(self.entites["exemplaires"][0]["cote"], "R SAI")

    def test_notice_sans_titre_ne_fait_pas_echouer(self):
        entites = ER.entites_depuis_notice({"id": 1, "zones": []})
        self.assertEqual(entites["oeuvre"]["titre"], "Sans titre")
        self.assertEqual(entites["exemplaires"], [])

    def test_collectivite_reperee_comme_telle(self):
        notice = {"id": 2, "zones": [zone("200", a="Rapport annuel"),
                                     zone("710", a="Université de Villebourg")]}
        auteur = ER.entites_depuis_notice(notice)["oeuvre"]["auteur"]
        self.assertTrue(auteur["collectivite"])


class TestCleDOeuvre(unittest.TestCase):
    """Le regroupement fait toute la valeur du modèle : la clé doit tenir."""

    def test_deux_graphies_donnent_la_meme_oeuvre(self):
        self.assertEqual(ER.cle_oeuvre("Le Petit Prince", "Saint-Exupéry"),
                         ER.cle_oeuvre("le petit prince", "Saint Exupery"))

    def test_deux_textes_distincts_donnent_deux_oeuvres(self):
        self.assertNotEqual(ER.cle_oeuvre("Le Petit Prince", "Saint-Exupéry"),
                            ER.cle_oeuvre("Vol de nuit", "Saint-Exupéry"))

    def test_meme_titre_deux_auteurs_reste_distinct(self):
        self.assertNotEqual(ER.cle_oeuvre("Mémoires", "Dupont"),
                            ER.cle_oeuvre("Mémoires", "Durand"))


class TestRegroupement(unittest.TestCase):

    def test_trois_editions_une_seule_oeuvre(self):
        editions = []
        for annee, identifiant in (("1946", 1), ("2019", 2), ("2021", 3)):
            editions.append(ER.entites_depuis_notice({
                "id": identifiant,
                "zones": [zone("200", a="Le Petit Prince"),
                          zone("700", a="Saint-Exupéry", b="Antoine de"),
                          zone("210", d=annee), zone("101", a="fre")]}))
        groupe = ER.regrouper_par_oeuvre(editions)
        self.assertEqual(groupe["nb_oeuvres"], 1)
        self.assertEqual(groupe["nb_editions"], 3)
        self.assertEqual(groupe["regroupees"], 1)

    def test_deux_langues_font_deux_realisations(self):
        projections = [
            ER.entites_depuis_notice({"id": 1, "zones": [
                zone("200", a="Le Petit Prince"), zone("101", a="fre"),
                zone("700", a="Saint-Exupéry")]}),
            ER.entites_depuis_notice({"id": 2, "zones": [
                zone("200", a="Le Petit Prince"), zone("101", a="eng"),
                zone("700", a="Saint-Exupéry")]}),
        ]
        groupe = ER.regrouper_par_oeuvre(projections)
        self.assertEqual(groupe["nb_oeuvres"], 1)
        self.assertEqual(len(groupe["oeuvres"][0]["realisations"]), 2)

    def test_aucune_notice(self):
        self.assertEqual(ER.regrouper_par_oeuvre([])["nb_oeuvres"], 0)


class TestEcritureEnDonneesLiees(unittest.TestCase):

    def setUp(self):
        self.entites = ER.entites_depuis_notice(NOTICE)
        self.xml = ER.en_rdf_xml(self.entites, base="https://bib.exemple.fr/e")

    def test_les_trois_classes_sont_presentes(self):
        self.assertIn("<bf:Work", self.xml)
        self.assertIn("<bf:Instance", self.xml)
        self.assertIn("<bf:Item", self.xml)

    def test_les_liens_entre_entites_sont_poses(self):
        self.assertIn("bf:hasExpression", self.xml)
        self.assertIn("bf:instanceOf", self.xml)
        self.assertIn("bf:itemOf", self.xml)

    def test_les_adresses_suivent_la_base_donnee(self):
        self.assertIn("https://bib.exemple.fr/e/oeuvre/", self.xml)
        self.assertIn("https://bib.exemple.fr/e/edition/m412", self.xml)

    def test_les_espaces_de_noms_sont_declares(self):
        self.assertIn('xmlns:bf="http://id.loc.gov/ontologies/bibframe/"', self.xml)

    def test_un_caractere_reserve_ne_casse_pas_le_document(self):
        import xml.etree.ElementTree as ET
        notice = {"id": 5, "zones": [zone("200", a="Droit & littérature <XVIIe>")]}
        xml = ER.en_rdf_xml(ER.entites_depuis_notice(notice))
        ET.fromstring(xml)  # lève si le document est mal formé

    def test_le_document_est_bien_forme(self):
        import xml.etree.ElementTree as ET
        ET.fromstring(self.xml)

    def test_forme_objet_coherente(self):
        objets = ER.en_json_ld(self.entites)
        self.assertIn("@context", objets)
        types = [n["@type"] for n in objets["@graph"]]
        self.assertIn("bf:Instance", types)
        self.assertIn("bf:Item", types)

    def test_l_identifiant_figure_dans_la_forme_objet(self):
        objets = ER.en_json_ld(self.entites)
        edition = next(n for n in objets["@graph"] if n["@type"] == "bf:Instance")
        self.assertEqual(edition["bf:identifiedBy"][0]["rdf:value"], "9782070408504")


if __name__ == "__main__":
    unittest.main()
