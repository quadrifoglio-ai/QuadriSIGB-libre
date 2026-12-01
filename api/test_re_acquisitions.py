"""Tests du passage d'un bouquet à une ligne de commande.

Sans base : ce qui est vérifié ici, ce sont les décisions prises avant toute
écriture. La plus importante est le refus des corpus acquis pour tous, dont la
commande n'aurait aucun objet comptable.

Usage :
    python -m unittest test_re_acquisitions.py
"""

import sys
import types
import unittest
from datetime import date

sys.modules.setdefault("db", types.SimpleNamespace(get_db_connection=lambda: None,
                                                   get_db=lambda: None))

from services import re_acquisitions as A  # noqa: E402


BOUQUET = {
    "id": 12,
    "identifiant": "CAIRN_REVUES",
    "nom": "Cairn revues générales",
    "nom_affiche": "Cairn — bouquet revues",
    "acquisition": "abonnement",
    "cout_annuel": 12500.50,
    "date_debut": "2027-01-01",
    "fournisseur_id": 4,
    "fournisseur_nom": "Cairn",
}


class TestRefusDesCorpusAcquisPourTous(unittest.TestCase):

    def test_la_licence_nationale_est_refusee(self):
        motif = A.motif_de_refus({**BOUQUET, "acquisition": "licence_nationale"})
        self.assertIsNotNone(motif)
        self.assertIn("licence nationale", motif)

    def test_le_libre_acces_est_refuse(self):
        motif = A.motif_de_refus({**BOUQUET, "acquisition": "libre_acces"})
        self.assertIsNotNone(motif)
        self.assertIn("libre accès", motif)

    def test_le_refus_dit_pourquoi_et_ou_aller(self):
        motif = A.motif_de_refus({**BOUQUET, "acquisition": "licence_nationale"})
        self.assertIn("dépense qui n'existe pas", motif)
        self.assertIn("signalement des corpus", motif)

    def test_l_abonnement_et_l_achat_perenne_passent(self):
        self.assertIsNone(A.motif_de_refus(BOUQUET))
        self.assertIsNone(A.motif_de_refus({**BOUQUET, "acquisition": "achat_perenne"}))


class TestCeQueLaLigneReprend(unittest.TestCase):

    def test_l_intitule_affiche_prime(self):
        self.assertEqual(A.intitule(BOUQUET), "Cairn — bouquet revues")

    def test_l_intitule_de_la_base_nationale_sert_a_defaut(self):
        self.assertEqual(A.intitule({**BOUQUET, "nom_affiche": None}),
                         "Cairn revues générales")

    def test_l_exercice_vient_de_la_date_de_debut(self):
        self.assertEqual(A.exercice_par_defaut(BOUQUET), 2027)

    def test_l_exercice_est_l_annee_en_cours_sans_date_de_debut(self):
        self.assertEqual(
            A.exercice_par_defaut({**BOUQUET, "date_debut": None}, date(2026, 8, 1)),
            2026)

    def test_le_montant_est_le_cout_annuel(self):
        self.assertEqual(A.montant_par_defaut(BOUQUET), 12500.50)

    def test_un_cout_absent_n_est_pas_un_cout_nul(self):
        self.assertIsNone(A.montant_par_defaut({**BOUQUET, "cout_annuel": None}))


class TestCompteRendu(unittest.TestCase):

    def test_la_reference_porte_le_bon_puis_la_ligne(self):
        self.assertEqual(A.reference_de_ligne("CMD-00042", 7), "CMD-00042/7")

    def test_le_message_nomme_la_ligne_le_bouquet_et_l_exercice(self):
        message = A.message_de_creation("CMD-00042/7", "Cairn — bouquet revues",
                                        a_completer=False, montant=12500.5,
                                        exercice=2027)
        self.assertIn("n° CMD-00042/7", message)
        self.assertIn("Cairn — bouquet revues", message)
        self.assertIn("12500.50", message)
        self.assertIn("2027", message)

    def test_le_message_dit_ce_qui_reste_a_completer(self):
        message = A.message_de_creation("CMD-00042/7", "Cairn", a_completer=True)
        self.assertIn("reste à compléter", message)

    def test_le_message_nomme_la_ligne_de_credit_quand_elle_est_choisie(self):
        message = A.message_de_creation("CMD-00042/7", "Cairn", a_completer=False,
                                        montant=100.0, exercice=2027,
                                        enveloppe="Documentation électronique")
        self.assertIn("ligne de crédit « Documentation électronique »", message)

    def test_le_message_reste_muet_sur_l_imputation_quand_il_n_y_en_a_pas(self):
        message = A.message_de_creation("CMD-00042/7", "Cairn", a_completer=False,
                                        montant=100.0, exercice=2027)
        self.assertNotIn("ligne de crédit", message)


class TestPeriodeEtVolume(unittest.TestCase):
    """Ce que la ligne dit de l'abonnement : sa période et ce qui est retenu."""

    def test_la_periode_encadre_l_abonnement(self):
        bouquet = {**BOUQUET, "date_debut": "2027-01-01", "date_fin": "2027-12-31"}
        self.assertEqual(A.periode_abonnement(bouquet),
                         "du 1er janvier 2027 au 31 décembre 2027")

    def test_une_periode_ouverte_se_dit_a_partir_du(self):
        bouquet = {**BOUQUET, "date_debut": "2027-03-04", "date_fin": None}
        self.assertEqual(A.periode_abonnement(bouquet), "à partir du 4 mars 2027")

    def test_une_periode_absente_se_dit_plutot_que_de_s_inventer(self):
        bouquet = {**BOUQUET, "date_debut": None, "date_fin": None}
        self.assertEqual(A.periode_abonnement(bouquet), "période non précisée")

    def test_le_nombre_de_titres_retenus_s_accorde(self):
        self.assertEqual(A.libelle_titres_retenus(1), "1 titre retenu")
        self.assertEqual(A.libelle_titres_retenus(240), "240 titres retenus")

    def test_un_nombre_inconnu_n_est_pas_zero(self):
        self.assertEqual(A.libelle_titres_retenus(None), "nombre de titres non connu")
        self.assertEqual(A.libelle_titres_retenus(0), "aucun titre retenu")

    def test_la_description_reunit_ce_que_la_commande_devrait_ressaisir(self):
        description = A.description_de_ligne(
            {**BOUQUET, "date_fin": "2027-12-31"}, 240)
        self.assertIn("Cairn — bouquet revues", description)
        self.assertIn("CAIRN_REVUES", description)
        self.assertIn("du 1er janvier 2027 au 31 décembre 2027", description)
        self.assertIn("240 titres retenus", description)


class TestLigneDeCredit(unittest.TestCase):
    """L'imputation doit se retrouver là où on ira la chercher."""

    ENVELOPPE = {"id": 3, "nom": "Documentation électronique", "annee": 2027,
                 "nb_filles": 0}

    def test_une_ligne_terminale_du_bon_exercice_est_acceptee(self):
        self.assertIsNone(A.motif_de_refus_enveloppe(self.ENVELOPPE, 2027))

    def test_une_ligne_d_un_autre_exercice_est_refusee(self):
        motif = A.motif_de_refus_enveloppe(self.ENVELOPPE, 2028)
        self.assertIn("exercice 2027", motif)
        self.assertIn("2028", motif)

    def test_une_ligne_qui_en_regroupe_d_autres_est_refusee(self):
        motif = A.motif_de_refus_enveloppe({**self.ENVELOPPE, "nb_filles": 4}, 2027)
        self.assertIn("lignes terminales", motif)

    def test_une_ligne_introuvable_le_dit(self):
        self.assertEqual(A.motif_de_refus_enveloppe(None, 2027),
                         "Ligne de crédit introuvable.")


if __name__ == "__main__":
    unittest.main()
