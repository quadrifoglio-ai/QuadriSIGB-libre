"""Tests du résolveur de liens — couverture, embargo, ordre des accès.

Sans base : ne portent que sur le calcul, qui est la partie où une erreur promet
au lecteur un texte auquel il n'a pas accès, ou l'en prive à tort.

La date de référence est toujours passée en paramètre : un test d'embargo qui
dépend du jour où il tourne ne vaut rien.

Usage :
    python -m unittest test_resolveur.py
"""
import unittest
from datetime import date

from services import resolveur as R

AUJ = date(2026, 7, 30)


def titre(**kw):
    base = {"publication_title": "Revue", "date_first_issue_online": None,
            "date_last_issue_online": None, "embargo_info": None,
            "coverage_depth": "fulltext", "access_type": "P", "title_url": None,
            "bouquet_id": 1, "bouquet_nom": "Bouquet", "priorite": 0}
    base.update(kw)
    return base


class TestLectureDesAnnees(unittest.TestCase):
    def test_formes_rencontrees_dans_les_fichiers(self):
        for v, attendu in [("2019", 2019), ("2019-04-01", 2019), ("avr. 2019", 2019),
                           ("01/04/2019", 2019), (2019, 2019)]:
            self.assertEqual(R.annee(v), attendu, repr(v))

    def test_vide_et_illisible(self):
        for v in (None, "", "en cours", "n.d."):
            self.assertIsNone(R.annee(v), repr(v))

    def test_annee_hors_plage_plausible_ignoree(self):
        self.assertIsNone(R.annee("0042"))


class TestEmbargo(unittest.TestCase):
    def test_fenetre_recente(self):
        # R = la fenêtre accessible est la période récente (abonnement Cairn : R3Y).
        e = R.lire_embargo("R3Y")
        self.assertEqual((e["type"], e["duree"], e["unite"]), ("R", 3, "Y"))
        self.assertIn("seuls les 3 ans les plus récents sont accessibles", e["libelle"])

    def test_fenetre_archive(self):
        # P = la fenêtre accessible est l'antériorité (libre accès Cairn : P3Y).
        e = R.lire_embargo("P12M")
        self.assertEqual((e["type"], e["duree"], e["unite"]), ("P", 12, "M"))
        self.assertIn("ne sont pas accessibles", e["libelle"])

    def test_casse_et_espaces_toleres(self):
        self.assertIsNotNone(R.lire_embargo(" r 6 m "))

    def test_embargo_illisible_ne_restreint_rien(self):
        # Une syntaxe exotique ne doit jamais priver le lecteur d'un texte auquel
        # la bibliothèque est abonnée.
        for v in (None, "", "voir contrat", "3 ans"):
            self.assertIsNone(R.lire_embargo(v), repr(v))
        t = titre(date_first_issue_online="2000", embargo_info="voir contrat")
        self.assertEqual(R.fenetre_accessible(t, AUJ), (2000, None))


class TestFenetreAccessible(unittest.TestCase):
    def test_sans_embargo_les_bornes_du_fournisseur(self):
        t = titre(date_first_issue_online="2010", date_last_issue_online="2020")
        self.assertEqual(R.fenetre_accessible(t, AUJ), (2010, 2020))

    def test_type_R_releve_le_debut_a_la_fenetre_recente(self):
        # L'abonné voit les 3 dernières années, pas l'antériorité de 1995.
        t = titre(date_first_issue_online="1995", embargo_info="R3Y")
        self.assertEqual(R.fenetre_accessible(t, AUJ), (2023, None))

    def test_type_R_ne_rabaisse_pas_un_debut_plus_recent(self):
        t = titre(date_first_issue_online="2025", embargo_info="R3Y")
        self.assertEqual(R.fenetre_accessible(t, AUJ), (2025, None))

    def test_type_P_ferme_la_fin_au_mur(self):
        # Le libre accès porte sur ce qui a plus de 3 ans.
        t = titre(date_first_issue_online="1995", embargo_info="P3Y")
        self.assertEqual(R.fenetre_accessible(t, AUJ), (1995, 2023))

    def test_type_P_ne_repousse_pas_une_fin_deja_plus_proche(self):
        t = titre(date_first_issue_online="1995", date_last_issue_online="2005",
                  embargo_info="P3Y")
        self.assertEqual(R.fenetre_accessible(t, AUJ), (1995, 2005))

    def test_les_deux_lignes_cairn_se_completent(self):
        """Le cas réel : deux lignes, deux fenêtres complémentaires, aucun trou."""
        payante = titre(date_first_issue_online="2003", embargo_info="R3Y", access_type="P")
        gratuite = titre(date_first_issue_online="2003", embargo_info="P3Y", access_type="F")
        self.assertEqual(R.fenetre_accessible(payante, AUJ), (2023, None))
        self.assertEqual(R.fenetre_accessible(gratuite, AUJ), (2003, 2023))
        # Une année ancienne passe par la gratuite, une récente par la payante.
        self.assertFalse(R.couvre(payante, 2010, AUJ))
        self.assertTrue(R.couvre(gratuite, 2010, AUJ))
        self.assertTrue(R.couvre(payante, 2025, AUJ))
        self.assertFalse(R.couvre(gratuite, 2025, AUJ))

    def test_monographie_sans_date_de_revue(self):
        t = titre(date_first_issue_online=None, date_monograph_published_online="2018")
        self.assertEqual(R.fenetre_accessible(t, AUJ), (2018, None))


class TestCouverture(unittest.TestCase):
    def test_annee_dans_la_fenetre(self):
        t = titre(date_first_issue_online="2010", date_last_issue_online="2020")
        self.assertTrue(R.couvre(t, 2015, AUJ))

    def test_annee_avant_le_debut(self):
        t = titre(date_first_issue_online="2010")
        self.assertFalse(R.couvre(t, 1985, AUJ))

    def test_annee_apres_la_fin(self):
        t = titre(date_first_issue_online="2010", date_last_issue_online="2020")
        self.assertFalse(R.couvre(t, 2024, AUJ))

    def test_annee_bloquee_par_l_embargo(self):
        t = titre(date_first_issue_online="1995", embargo_info="R3Y")
        self.assertFalse(R.couvre(t, 2020, AUJ))   # hors de la fenêtre récente
        self.assertTrue(R.couvre(t, 2025, AUJ))

    def test_sans_annee_demandee_l_acces_reste_visible(self):
        # Le lecteur qui cherche une revue sans préciser d'année doit voir l'accès.
        t = titre(date_first_issue_online="2010", date_last_issue_online="2020")
        self.assertTrue(R.couvre(t, None, AUJ))

    def test_titre_sans_aucune_date(self):
        self.assertTrue(R.couvre(titre(), 2015, AUJ))


class TestOrdreDesAcces(unittest.TestCase):
    def test_priorite_du_bouquet_d_abord(self):
        lignes = [titre(bouquet_id=1, bouquet_nom="Faible", priorite=0),
                  titre(bouquet_id=2, bouquet_nom="Fort", priorite=10)]
        acces = R._lignes_vers_acces(lignes, None, AUJ)
        self.assertEqual([a["bouquet"] for a in acces], ["Fort", "Faible"])

    def test_a_priorite_egale_le_texte_integral_passe_devant(self):
        lignes = [titre(bouquet_id=1, bouquet_nom="Dépouillement", coverage_depth="abstracts"),
                  titre(bouquet_id=2, bouquet_nom="Intégral", coverage_depth="fulltext")]
        acces = R._lignes_vers_acces(lignes, None, AUJ)
        self.assertEqual(acces[0]["bouquet"], "Intégral")

    def test_les_titres_hors_couverture_sont_ecartes(self):
        lignes = [titre(bouquet_id=1, bouquet_nom="Trop récent", date_first_issue_online="2020"),
                  titre(bouquet_id=2, bouquet_nom="Bon", date_first_issue_online="1990")]
        acces = R._lignes_vers_acces(lignes, 1995, AUJ)
        self.assertEqual([a["bouquet"] for a in acces], ["Bon"])

    def test_libre_acces_signale(self):
        acces = R._lignes_vers_acces([titre(access_type="F")], None, AUJ)
        self.assertTrue(acces[0]["libre_acces"])
        acces = R._lignes_vers_acces([titre(access_type="P")], None, AUJ)
        self.assertFalse(acces[0]["libre_acces"])

    def test_la_fenetre_et_l_embargo_sont_restitues_au_lecteur(self):
        acces = R._lignes_vers_acces(
            [titre(date_first_issue_online="1995", embargo_info="P2Y")], None, AUJ)
        self.assertEqual(acces[0]["annee_debut"], 1995)
        self.assertEqual(acces[0]["annee_fin"], 2024)
        self.assertIn("ne sont pas accessibles", acces[0]["embargo"])


class TestAccesSimultanesTransmis(unittest.TestCase):
    """La limite du contrat accompagne l'accès sans jamais le refuser."""

    def test_la_limite_de_la_licence_accompagne_l_acces(self):
        acces = R._lignes_vers_acces([titre(acces_simultanes=25)], None, AUJ)
        self.assertEqual(acces[0]["acces_simultanes"], 25)
        self.assertIn("25 accès simultanés", acces[0]["acces_simultanes_libelle"])

    def test_un_contrat_muet_n_annonce_rien(self):
        acces = R._lignes_vers_acces([titre()], None, AUJ)
        self.assertIsNone(acces[0]["acces_simultanes"])
        self.assertIsNone(acces[0]["acces_simultanes_libelle"])

    def test_la_limite_ne_supprime_jamais_un_acces(self):
        # Un contrat à un seul accès simultané reste un accès : c'est l'éditeur
        # qui décompte les connexions, pas nous.
        acces = R._lignes_vers_acces([titre(acces_simultanes=1)], None, AUJ)
        self.assertEqual(len(acces), 1)
        self.assertIn("1 accès simultané", acces[0]["acces_simultanes_libelle"])


class TestNormalisationDesIdentifiants(unittest.TestCase):
    def test_tirets_espaces_et_points_retires(self):
        self.assertEqual(R._normaliser_identifiant("2649-664X"), "2649664X")
        self.assertEqual(R._normaliser_identifiant("978-2-07-040850-4"), "9782070408504")
        self.assertEqual(R._normaliser_identifiant(" 1062 1458 "), "10621458")

    def test_vide(self):
        for v in (None, "", "   ", "s.n."):
            self.assertIsNone(R._normaliser_identifiant(v), repr(v))


if __name__ == "__main__":
    unittest.main(verbosity=2)
