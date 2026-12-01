"""Tests des licences de ressources électroniques — laquelle s'applique, et ce
qu'elle annonce au lecteur.

Sans base : les deux décisions qui comptent sont pures. Choisir la licence en
vigueur parmi les reconductions successives, et écrire la phrase qui dit la
limite d'accès simultanés sans la confondre avec une absence de limite.

Usage :
    python -m unittest test_re_licences.py
"""

import sys
import types
import unittest
from datetime import date

sys.modules.setdefault("db", types.SimpleNamespace(get_db_connection=lambda: None,
                                                   get_db=lambda: None))

from services import re_licences as L  # noqa: E402


class TestLicenceEnVigueur(unittest.TestCase):

    JOUR = date(2027, 6, 15)

    def test_la_licence_dont_la_periode_couvre_le_jour(self):
        licences = [
            {"id": 1, "statut": "en_vigueur", "date_debut": "2026-01-01",
             "date_fin": "2026-12-31"},
            {"id": 2, "statut": "en_vigueur", "date_debut": "2027-01-01",
             "date_fin": "2027-12-31"},
        ]
        self.assertEqual(L.licence_en_vigueur(licences, self.JOUR)["id"], 2)

    def test_une_licence_a_l_etat_de_projet_ne_s_applique_jamais(self):
        licences = [{"id": 3, "statut": "projet", "date_debut": "2027-01-01",
                     "date_fin": "2027-12-31"}]
        self.assertIsNone(L.licence_en_vigueur(licences, self.JOUR))

    def test_une_licence_echue_ne_s_applique_plus(self):
        licences = [{"id": 4, "statut": "en_vigueur", "date_debut": "2020-01-01",
                     "date_fin": "2020-12-31"}]
        self.assertIsNone(L.licence_en_vigueur(licences, self.JOUR))

    def test_une_licence_a_venir_ne_s_applique_pas_encore(self):
        licences = [{"id": 5, "statut": "en_vigueur", "date_debut": "2028-01-01",
                     "date_fin": "2028-12-31"}]
        self.assertIsNone(L.licence_en_vigueur(licences, self.JOUR))

    def test_une_licence_sans_date_couvre_toujours(self):
        licences = [{"id": 6, "statut": "en_vigueur", "date_debut": None,
                     "date_fin": None}]
        self.assertEqual(L.licence_en_vigueur(licences, self.JOUR)["id"], 6)

    def test_entre_deux_licences_couvrantes_la_plus_recente_l_emporte(self):
        licences = [
            {"id": 7, "statut": "en_vigueur", "date_debut": "2027-01-01", "date_fin": None},
            {"id": 8, "statut": "en_vigueur", "date_debut": "2027-04-01", "date_fin": None},
        ]
        self.assertEqual(L.licence_en_vigueur(licences, self.JOUR)["id"], 8)

    def test_une_date_illisible_ne_disqualifie_pas_la_licence(self):
        licences = [{"id": 9, "statut": "en_vigueur", "date_debut": "sans date",
                     "date_fin": ""}]
        self.assertEqual(L.licence_en_vigueur(licences, self.JOUR)["id"], 9)

    def test_aucune_licence_ne_donne_rien(self):
        self.assertIsNone(L.licence_en_vigueur([], self.JOUR))
        self.assertIsNone(L.licence_en_vigueur(None, self.JOUR))


class TestPhraseDesAccesSimultanes(unittest.TestCase):

    def test_un_contrat_muet_n_affiche_rien(self):
        self.assertIsNone(L.libelle_acces_simultanes(None))

    def test_zero_vaut_illimite_et_non_aucun_acces(self):
        self.assertEqual(L.libelle_acces_simultanes(0),
                         "Accès simultanés illimités par le contrat")

    def test_un_seul_acces_reste_au_singulier(self):
        self.assertEqual(L.libelle_acces_simultanes(1),
                         "1 accès simultané autorisé par le contrat")

    def test_plusieurs_acces_passent_au_pluriel(self):
        self.assertEqual(L.libelle_acces_simultanes(25),
                         "25 accès simultanés autorisés par le contrat")

    def test_la_phrase_dit_que_la_limite_vient_du_contrat(self):
        # Le lecteur doit comprendre d'où vient le refus : de l'éditeur, pas de
        # la bibliothèque.
        self.assertIn("contrat", L.libelle_acces_simultanes(5))


class TestResume(unittest.TestCase):

    TERMES = [
        {"statut": "permis"}, {"statut": "permis"},
        {"statut": "interdit"}, {"statut": "silence"},
    ]

    def test_le_resume_compte_ce_qui_est_permis_et_interdit(self):
        texte = L.resume({"acces_simultanes": 10}, self.TERMES)
        self.assertIn("4 termes", texte)
        self.assertIn("2 permis", texte)
        self.assertIn("1 interdit", texte)
        self.assertIn("1 à vérifier", texte)

    def test_le_resume_annonce_la_limite_quand_elle_existe(self):
        self.assertIn("10 accès simultanés",
                      L.resume({"acces_simultanes": 10}, self.TERMES))

    def test_le_resume_reste_muet_quand_le_contrat_l_est(self):
        self.assertNotIn("accès simultané",
                         L.resume({"acces_simultanes": None}, self.TERMES))


class TestMessageDImport(unittest.TestCase):

    def test_le_message_compte_les_termes_et_les_defauts(self):
        message = L._message_import(
            12, {"non_reconnus": 2, "rejets": [{"terme": 3, "motif": "x"}]}, 25)
        self.assertIn("12 termes de licence enregistrés", message)
        self.assertIn("2 usages hors vocabulaire", message)
        self.assertIn("1 clause sans type d'usage", message)
        self.assertIn("25 accès simultanés", message)

    def test_un_import_sans_defaut_ne_parle_que_des_termes(self):
        message = L._message_import(3, {"non_reconnus": 0, "rejets": []}, None)
        self.assertEqual(message, "3 termes de licence enregistrés.")


if __name__ == "__main__":
    unittest.main()
