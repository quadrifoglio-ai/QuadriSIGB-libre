"""Tests de la reconnaissance d'une bibliothèque par son adresse réseau.

Sans base. Une plage mal interprétée ouvre une ressource sous licence à qui n'y
a pas droit, ou la refuse à un lecteur assis dans la salle : la règle se vérifie
donc ici, à la ligne, plutôt qu'en recette.

Usage :
    python -m unittest test_sites_reseau.py
"""

import unittest

from services import sites_reseau as R


def plage(site_id, cidr, actif=1, libelle=""):
    return {"site_id": site_id, "cidr": cidr, "actif": actif, "libelle": libelle}


class TestValidation(unittest.TestCase):

    def test_une_plage_ordinaire_est_acceptee(self):
        self.assertEqual(R.plage_canonique("193.51.24.0/24"), "193.51.24.0/24")

    def test_l_adresse_d_un_poste_est_ramenee_a_son_sous_reseau(self):
        self.assertEqual(R.plage_canonique("193.51.24.17/24"), "193.51.24.0/24")

    def test_les_espaces_autour_sont_tolérés(self):
        self.assertEqual(R.plage_canonique("  10.0.0.0/8  "), "10.0.0.0/8")

    def test_une_adresse_seule_vaut_un_hote_unique(self):
        self.assertEqual(R.plage_canonique("10.1.2.3"), "10.1.2.3/32")

    def test_ipv6_passe_sans_traitement_particulier(self):
        self.assertEqual(R.plage_canonique("2001:660:3301::/48"), "2001:660:3301::/48")

    def test_une_plage_incoherente_est_refusee(self):
        for mauvaise in ("", "pas une plage", "193.51.24.0/33", "999.1.1.1/24"):
            with self.subTest(valeur=mauvaise):
                self.assertFalse(R.plage_valide(mauvaise))
                with self.assertRaises(ValueError):
                    R.plage_canonique(mauvaise)


class TestReconnaissance(unittest.TestCase):

    CAMPUS = plage(1, "193.51.0.0/16", libelle="Campus")
    SALLE = plage(7, "193.51.24.0/24", libelle="Salle de lecture")

    def test_une_adresse_dans_la_plage_designe_la_bibliotheque(self):
        r = R.site_pour_adresse([self.SALLE], "193.51.24.17")
        self.assertEqual(r["site_id"], 7)

    def test_une_adresse_hors_plage_ne_designe_rien(self):
        self.assertIsNone(R.site_pour_adresse([self.SALLE], "10.0.0.1"))

    def test_la_plage_la_plus_etroite_l_emporte(self):
        r = R.site_pour_adresse([self.CAMPUS, self.SALLE], "193.51.24.17")
        self.assertEqual(r["site_id"], 7)

    def test_l_ordre_de_declaration_ne_change_pas_le_resultat(self):
        r = R.site_pour_adresse([self.SALLE, self.CAMPUS], "193.51.24.17")
        self.assertEqual(r["site_id"], 7)

    def test_hors_de_la_salle_le_campus_reprend_la_main(self):
        r = R.site_pour_adresse([self.CAMPUS, self.SALLE], "193.51.99.4")
        self.assertEqual(r["site_id"], 1)

    def test_une_plage_desactivee_ne_reconnait_plus_rien(self):
        r = R.site_pour_adresse([plage(7, "193.51.24.0/24", actif=0)], "193.51.24.17")
        self.assertIsNone(r)

    def test_une_ligne_illisible_n_empeche_pas_les_autres(self):
        r = R.site_pour_adresse([plage(3, "n'importe quoi"), self.SALLE], "193.51.24.17")
        self.assertEqual(r["site_id"], 7)

    def test_une_adresse_invalide_ne_leve_pas(self):
        self.assertIsNone(R.site_pour_adresse([self.SALLE], "pas une adresse"))

    def test_ipv4_et_ipv6_ne_se_melangent_pas(self):
        v6 = plage(9, "2001:660:3301::/48")
        self.assertIsNone(R.site_pour_adresse([v6], "193.51.24.17"))
        self.assertEqual(R.site_pour_adresse([v6, self.SALLE], "2001:660:3301::5")["site_id"], 9)

    def test_aucune_plage_declaree(self):
        self.assertIsNone(R.site_pour_adresse([], "193.51.24.17"))
        self.assertIsNone(R.site_pour_adresse(None, "193.51.24.17"))

    def test_les_usages_sont_documentes(self):
        self.assertEqual(set(R.USAGES),
                         {"publique", "professionnelle", "automate", "impression", "autre"})


if __name__ == "__main__":
    unittest.main()
