"""Tests de l'export vers les gestionnaires de références bibliographiques.

Sans base. Un fichier mal formé se découvre au moment où l'étudiant l'importe,
c'est-à-dire trop tard : ces tests vérifient la structure et l'échappement.

Usage :
    python -m unittest test_citations.py
"""

import unittest

from services import citations as C


def zone(code, **sz):
    return {"code": code, "sous_zones": [{"code": c, "valeur": v} for c, v in sz.items()]}


NOTICE = {
    "id": 412, "type_doc": "monographie",
    "zones": [
        zone("010", a="978-2-07-040850-4"),
        zone("101", a="fre"),
        zone("200", a="La Distinction", e="critique sociale du jugement"),
        zone("205", a="Nouvelle édition"),
        zone("210", a="Paris", c="Éditions de Minuit", d="1979"),
        zone("215", a="670 p."),
        zone("330", a="Étude des pratiques culturelles."),
        zone("606", a="Sociologie de la culture"),
        zone("700", a="Bourdieu", b="Pierre"),
    ],
}


class TestFormatTabule(unittest.TestCase):

    def setUp(self):
        self.ris = C.notice_vers_ris(NOTICE, base_url="https://bib.univ-villebourg.fr")

    def test_l_enregistrement_est_ouvert_et_ferme(self):
        self.assertTrue(self.ris.startswith("TY  - BOOK"))
        self.assertIn("ER  - ", self.ris)

    def test_les_champs_essentiels_sont_presents(self):
        for attendu in ("AU  - Bourdieu, Pierre", "TI  - La Distinction",
                        "PB  - Éditions de Minuit", "PY  - 1979", "SN  - 978-2-07-040850-4"):
            self.assertIn(attendu, self.ris)

    def test_le_lien_perenne_est_porte(self):
        self.assertIn("UR  - https://bib.univ-villebourg.fr/catalogue/412", self.ris)

    def test_le_type_suit_le_document(self):
        self.assertTrue(C.notice_vers_ris({"type_doc": "these", "zones": []})
                        .startswith("TY  - THES"))

    def test_un_retour_a_la_ligne_ne_rompt_pas_l_enregistrement(self):
        notice = {"zones": [zone("200", a="Titre\navec saut")]}
        self.assertNotIn("Titre\navec", C.notice_vers_ris(notice))

    def test_notice_vide_reste_exportable(self):
        self.assertIn("TI  - Sans titre", C.notice_vers_ris({"zones": []}))


class TestFormatComposition(unittest.TestCase):

    def setUp(self):
        self.bib = C.notice_vers_bibtex(NOTICE, base_url="https://bib.univ-villebourg.fr")

    def test_l_entree_est_typee_et_clefee(self):
        self.assertTrue(self.bib.startswith("@book{bourdieu1979,"))

    def test_les_champs_essentiels_sont_presents(self):
        for attendu in ("title = {La Distinction}", "author = {Bourdieu, Pierre}",
                        "publisher = {Éditions de Minuit}", "year = {1979}"):
            self.assertIn(attendu, self.bib)

    def test_l_entree_est_fermee(self):
        self.assertTrue(self.bib.rstrip().endswith("}"))

    def test_une_accolade_dans_un_titre_est_neutralisee(self):
        notice = {"zones": [zone("200", a="Titre {étrange}")]}
        self.assertIn("\\{", C.notice_vers_bibtex(notice))

    def test_deux_auteurs_sont_joints_par_la_conjonction_attendue(self):
        notice = {"zones": [zone("200", a="T"), zone("700", a="Un", b="A"),
                            zone("701", a="Deux", b="B")]}
        self.assertIn("author = {Un, A and Deux, B}", C.notice_vers_bibtex(notice))


class TestLots(unittest.TestCase):

    def test_un_lot_tabule_contient_autant_d_enregistrements(self):
        texte = C.lot_vers_ris([NOTICE, NOTICE])
        self.assertEqual(texte.count("TY  - "), 2)
        self.assertEqual(texte.count("ER  - "), 2)

    def test_un_lot_de_composition_contient_autant_d_entrees(self):
        self.assertEqual(C.lot_vers_bibtex([NOTICE, NOTICE]).count("@book{"), 2)

    def test_lot_vide(self):
        self.assertEqual(C.lot_vers_ris([]), "")


if __name__ == "__main__":
    unittest.main()
