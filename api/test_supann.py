"""Tests de la traduction des attributs d'annuaire en comptes de lecteurs.

Sans annuaire ni base. Ce qui est vérifié ici se voit directement sur les
comptes : un nom de famille rendu sous forme de liste s'imprime tel quel sur les
courriers, une date mal lue ferme un compte au mauvais moment, et un attribut
absent silencieusement remplacé fausse les statistiques de l'établissement.

Usage :
    python -m unittest test_supann.py
"""

import unittest
from datetime import date

from services import supann as S


ANNUAIRE = {
    "supannAliasLogin": ["ddupont"],
    "sn": ["Dupont"],
    "givenName": ["Delphine"],
    "mail": ["delphine.dupont@univ-villebourg.fr"],
    "supannMailPerso": ["d.dupont@exemple.fr"],
    "telephoneNumber": ["0199000000"],
    "postalAddress": ["14 rue des Écoles$99100 Villebourg"],
    "schacDateOfBirth": ["19980312"],
    "eduPersonPrimaryAffiliation": ["student"],
    "supannEtuCursusAnnee": ["{SUPANN}03"],
    "supannEntiteAffectationPrincipale": ["UFR de Lettres"],
    "supannEtuDiplome": ["Master Information-documentation"],
    "supannEtuEtape": ["M2 IDOC"],
    "supannEtuId": ["21900123"],
}


class TestValeursMultiples(unittest.TestCase):
    """Un annuaire rend presque tout en liste ; un compte n'en attend qu'une."""

    def test_le_nom_n_est_pas_une_liste(self):
        resultat = S.depuis_attributs(ANNUAIRE)
        self.assertEqual(resultat["compte"]["nom"], "Dupont")

    def test_valeur_simple_acceptee_aussi(self):
        resultat = S.depuis_attributs({"sn": "Martin"}, {"nom": "sn"})
        self.assertEqual(resultat["compte"]["nom"], "Martin")

    def test_premiere_valeur_non_vide_retenue(self):
        resultat = S.depuis_attributs({"sn": ["", "Durand"]}, {"nom": "sn"})
        self.assertEqual(resultat["compte"]["nom"], "Durand")

    def test_structure_de_recherche_garde_toutes_ses_valeurs(self):
        # Un chercheur peut relever de deux unités : les perdre fausserait le compte.
        resultat = S.depuis_attributs({"supannEntiteAffectation": ["CRHEC", "IMAGER"]})
        self.assertEqual(resultat["locaux"]["structure_recherche"]["libelle"],
                         "CRHEC, IMAGER")


class TestChampsDuCompte(unittest.TestCase):

    def test_les_champs_courants_sont_remplis(self):
        compte = S.depuis_attributs(ANNUAIRE)["compte"]
        self.assertEqual(compte["numero"], "ddupont")
        self.assertEqual(compte["prenom"], "Delphine")
        self.assertEqual(compte["email"], "delphine.dupont@univ-villebourg.fr")
        self.assertEqual(compte["email_personnel"], "d.dupont@exemple.fr")

    def test_correspondance_particuliere_respectee(self):
        # L'établissement peut peupler un autre attribut : le réglage prime.
        resultat = S.depuis_attributs({"employeeNumber": ["X42"]}, {"numero": "employeeNumber"})
        self.assertEqual(resultat["compte"]["numero"], "X42")

    def test_attribut_absent_signale_et_non_invente(self):
        resultat = S.depuis_attributs({"sn": ["Dupont"]}, {"nom": "sn", "email": "mail"})
        self.assertNotIn("email", resultat["compte"])
        self.assertIn("mail", resultat["absents"])


class TestDates(unittest.TestCase):

    def test_forme_condensee(self):
        self.assertEqual(S.normaliser_date("19980312"), "1998-03-12")

    def test_forme_normalisee(self):
        self.assertEqual(S.normaliser_date("1998-03-12"), "1998-03-12")

    def test_forme_francaise(self):
        self.assertEqual(S.normaliser_date("12/03/1998"), "1998-03-12")

    def test_date_impossible_refusee(self):
        # Mieux vaut pas de date qu'une date fausse : elle fermerait un compte.
        self.assertIsNone(S.normaliser_date("19980230"))

    def test_valeur_illisible_refusee(self):
        self.assertIsNone(S.normaliser_date("inconnue"))
        self.assertIsNone(S.normaliser_date(""))

    def test_date_illisible_compte_comme_absente(self):
        resultat = S.depuis_attributs({"schacDateOfBirth": ["hier"]},
                                      {"date_naissance": "schacDateOfBirth"})
        self.assertNotIn("date_naissance", resultat["compte"])
        self.assertIn("schacDateOfBirth", resultat["absents"])


class TestChampsLocaux(unittest.TestCase):

    def test_la_population_est_traduite(self):
        locaux = S.depuis_attributs(ANNUAIRE)["locaux"]
        self.assertEqual(locaux["categorie_population"]["code"], "student")
        self.assertEqual(locaux["categorie_population"]["libelle"], "Étudiant")

    def test_population_propre_a_l_etablissement_conservee_telle_quelle(self):
        self.assertEqual(S.libelle_population("pemf"), "pemf")

    def test_l_annee_de_cursus_est_extraite_de_l_attribut_compose(self):
        locaux = S.depuis_attributs(ANNUAIRE)["locaux"]
        self.assertEqual(locaux["niveau_etude"]["code"], "03")

    def test_les_champs_de_scolarite_sont_repris(self):
        locaux = S.depuis_attributs(ANNUAIRE)["locaux"]
        self.assertEqual(locaux["composante"]["libelle"], "UFR de Lettres")
        self.assertEqual(locaux["diplome"]["libelle"], "Master Information-documentation")
        self.assertEqual(locaux["etape"]["libelle"], "M2 IDOC")
        self.assertEqual(locaux["identifiant_etablissement"]["code"], "21900123")

    def test_population_sans_niveau_d_etude_reste_sans(self):
        # Un personnel n'a pas d'année de cursus : le champ reste vide.
        resultat = S.depuis_attributs({"eduPersonPrimaryAffiliation": ["staff"]})
        self.assertNotIn("niveau_etude", resultat["locaux"])
        self.assertEqual(resultat["locaux"]["categorie_population"]["libelle"],
                         "Personnel administratif ou technique")


class TestExpiration(unittest.TestCase):
    """Le seul champ dont l'absence a une conséquence de gestion."""

    def test_la_date_de_l_annuaire_prime(self):
        self.assertEqual(S.expiration({"date_expiration": "2027-09-30"}, duree_jours=365),
                         "2027-09-30")

    def test_a_defaut_la_duree_du_type_de_lecteur_s_applique(self):
        self.assertEqual(S.expiration({}, duree_jours=30, aujourdhui=date(2026, 7, 31)),
                         "2026-08-30")

    def test_sans_duree_reglee_l_appelant_doit_trancher(self):
        self.assertIsNone(S.expiration({}))

    def test_compte_echu_repere(self):
        self.assertFalse(S.compte_est_actif({"date_expiration": "2026-07-30"},
                                            aujourdhui=date(2026, 7, 31)))

    def test_compte_expirant_aujourd_hui_encore_valable(self):
        self.assertTrue(S.compte_est_actif({"date_expiration": "2026-07-31"},
                                           aujourdhui=date(2026, 7, 31)))

    def test_compte_sans_terme_reste_actif(self):
        self.assertTrue(S.compte_est_actif({}))

    def test_terme_illisible_ne_ferme_pas_le_compte(self):
        # Fermer sur une donnée qu'on n'a pas su lire serait le pire des choix.
        self.assertTrue(S.compte_est_actif({"date_expiration": "à définir"}))


class TestDemandeAlaDSI(unittest.TestCase):

    def test_la_liste_des_attributs_attendus_est_complete(self):
        attendus = S.attributs_attendus()
        self.assertIn("supannAliasLogin", attendus)
        self.assertIn("eduPersonPrimaryAffiliation", attendus)
        self.assertIn("supannEtuDiplome", attendus)

    def test_la_liste_suit_le_reglage(self):
        attendus = S.attributs_attendus({"numero": "employeeNumber"}, {})
        self.assertEqual(attendus, ["employeeNumber"])


if __name__ == "__main__":
    unittest.main()
