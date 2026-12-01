"""Tests du circuit avec le catalogue collectif.

Sans base ni réseau. Ce qui est vérifié ici décide du sort de notices réelles :
qu'une synchronisation nocturne n'efface pas une cote, qu'un identifiant mal
formé ne se propage pas dans les traitements, et qu'un rapport d'import soit
exploitable par le catalogueur qui le lit le lendemain matin.

Usage :
    python -m unittest test_sudoc.py
"""

import unittest

from services import sudoc as S


def zone(code, **sous_zones):
    return {"code": code,
            "sous_zones": [{"code": c, "valeur": v} for c, v in sous_zones.items()]}


class TestFormeDeLIdentifiant(unittest.TestCase):

    def test_forme_exacte_acceptee(self):
        self.assertTrue(S.ppn_valide("(PPN)123456789"))

    def test_caractere_de_controle_x_accepte(self):
        self.assertTrue(S.ppn_valide("(PPN)12345678X"))

    def test_x_minuscule_refuse(self):
        self.assertFalse(S.ppn_valide("(PPN)12345678x"))

    def test_longueur_fausse_refusee(self):
        self.assertFalse(S.ppn_valide("(PPN)1234567"))
        self.assertFalse(S.ppn_valide("(PPN)1234567890"))

    def test_prefixe_absent_refuse(self):
        self.assertFalse(S.ppn_valide("123456789"))

    def test_autre_prefixe_refuse(self):
        # Un identifiant de fournisseur ne doit pas passer pour celui du réseau.
        self.assertFalse(S.ppn_valide("(OCoLC)123456789"))

    def test_vide_refuse(self):
        self.assertFalse(S.ppn_valide(""))
        self.assertFalse(S.ppn_valide(None))


class TestNormalisation(unittest.TestCase):
    """L'identifiant arrive sous trois formes : nu, parenthésé, ou en adresse."""

    def test_identifiant_nu(self):
        self.assertEqual(S.normaliser_ppn("123456789"), "(PPN)123456789")

    def test_forme_deja_canonique(self):
        self.assertEqual(S.normaliser_ppn("(PPN)123456789"), "(PPN)123456789")

    def test_adresse_de_la_notice(self):
        self.assertEqual(S.normaliser_ppn("http://www.sudoc.fr/123456789"), "(PPN)123456789")
        self.assertEqual(S.normaliser_ppn("https://www.sudoc.abes.fr/12345678X/"),
                         "(PPN)12345678X")

    def test_casse_du_caractere_de_controle_redressee(self):
        self.assertEqual(S.normaliser_ppn("12345678x"), "(PPN)12345678X")

    def test_valeur_inexploitable_rend_rien(self):
        self.assertIsNone(S.normaliser_ppn("notice sans identifiant"))
        self.assertIsNone(S.normaliser_ppn(""))


class TestZonesProtegees(unittest.TestCase):

    def test_les_zones_par_defaut_couvrent_la_tranche(self):
        codes = S.zones_protegees()
        self.assertIn("391", codes)
        self.assertIn("940", codes)
        for chiffre in "0123456789":
            self.assertIn(f"92{chiffre}", codes)

    def test_une_tranche_se_developpe(self):
        self.assertEqual(S.zones_protegees(["93X"]),
                         {f"93{c}" for c in "0123456789"})

    def test_reglage_en_texte_accepte(self):
        self.assertEqual(S.zones_protegees("391, 940"), {"391", "940"})

    def test_valeur_absurde_ignoree(self):
        self.assertEqual(S.zones_protegees(["abc", "12", "391"]), {"391"})

    def test_une_centaine_se_developpe(self):
        # Notation historique de l'import de fichiers, qu'il faut continuer d'admettre.
        codes = S.zones_protegees("9XX")
        self.assertEqual(len(codes), 100)
        self.assertIn("930", codes)
        self.assertIn("995", codes)
        self.assertNotIn("200", codes)

    def test_chiffre_de_tete_equivaut_a_la_centaine(self):
        self.assertEqual(S.zones_protegees("9"), S.zones_protegees("9XX"))

    def test_la_dizaine_ne_deborde_pas_sur_la_centaine(self):
        codes = S.zones_protegees("92X")
        self.assertIn("929", codes)
        self.assertNotIn("930", codes)
        self.assertNotIn("919", codes)

    def test_notations_melangees(self):
        codes = S.zones_protegees("391,92X,940")
        self.assertEqual(len(codes), 12)

    def test_predicat_de_protection(self):
        codes = S.zones_protegees("391,92X")
        self.assertTrue(S.est_protegee("925", codes))
        self.assertFalse(S.est_protegee("200", codes))
        self.assertFalse(S.est_protegee("", codes))


class TestFusionProtectrice(unittest.TestCase):
    """Le cœur du circuit : la mise à jour du réseau ne doit rien emporter."""

    def setUp(self):
        self.locale = [
            zone("200", a="Titre local"),
            zone("391", a="Don Dupont 2019"),
            zone("925", a="Fonds ancien"),
            zone("940", a="Exclu du prêt"),
        ]
        self.distante = [
            zone("200", a="Titre corrigé au réseau"),
            zone("606", a="Sociologie"),
        ]

    def test_les_zones_locales_survivent(self):
        resultat = S.fusionner(self.locale, self.distante)
        codes = [z["code"] for z in resultat["zones"]]
        self.assertIn("391", codes)
        self.assertIn("925", codes)
        self.assertIn("940", codes)

    def test_les_zones_du_reseau_sont_reprises(self):
        resultat = S.fusionner(self.locale, self.distante)
        titres = [z for z in resultat["zones"] if z["code"] == "200"]
        self.assertEqual(len(titres), 1)
        self.assertEqual(titres[0]["sous_zones"][0]["valeur"], "Titre corrigé au réseau")

    def test_une_zone_locale_venue_du_reseau_est_ecartee(self):
        # Sinon la protection laisserait entrer par la porte ce qu'elle défend.
        distante = self.distante + [zone("391", a="Provenance d'un autre établissement")]
        resultat = S.fusionner(self.locale, distante)
        provenances = [sz["valeur"] for z in resultat["zones"] if z["code"] == "391"
                       for sz in z["sous_zones"]]
        self.assertEqual(provenances, ["Don Dupont 2019"])
        self.assertIn("391", resultat["ecartees"])

    def test_le_compte_rendu_dit_ce_qui_a_ete_preserve(self):
        resultat = S.fusionner(self.locale, self.distante)
        self.assertEqual(resultat["conservees"], ["391", "925", "940"])
        self.assertEqual(resultat["reprises"], 2)

    def test_notice_locale_vide_ne_fabrique_rien(self):
        resultat = S.fusionner([], self.distante)
        self.assertEqual(resultat["conservees"], [])
        self.assertEqual(len(resultat["zones"]), 2)

    def test_reglage_particulier_respecte(self):
        resultat = S.fusionner(self.locale, self.distante, reglage=["940"])
        codes = [z["code"] for z in resultat["zones"]]
        self.assertIn("940", codes)
        self.assertNotIn("391", codes)  # non protégée par ce réglage, donc non conservée


class TestZone035(unittest.TestCase):

    def test_l_identifiant_du_reseau_passe_en_tete(self):
        ordonnes = S.ordonner_identifiants(["(OCoLC)987", "(PPN)123456789", "(ABC)1"])
        self.assertEqual(ordonnes[0], "(PPN)123456789")

    def test_l_ordre_des_autres_est_conserve(self):
        ordonnes = S.ordonner_identifiants(["(OCoLC)987", "(ABC)1"])
        self.assertEqual(ordonnes, ["(OCoLC)987", "(ABC)1"])

    def test_seul_l_identifiant_du_reseau_est_exportable(self):
        self.assertTrue(S.identifiant_exportable("(PPN)123456789"))
        self.assertFalse(S.identifiant_exportable("(OCoLC)987654321"))
        self.assertFalse(S.identifiant_exportable("(PPN)12345"))


class TestControleDeNotice(unittest.TestCase):

    def test_notice_saine(self):
        controle = S.controler_notice([zone("035", a="(PPN)123456789"), zone("391", a="Don")])
        self.assertEqual(controle["ppn"], "(PPN)123456789")
        self.assertEqual(controle["anomalies"], [])
        self.assertEqual(controle["zones_locales"], ["391"])

    def test_deux_identifiants_du_reseau_signales(self):
        zones = [{"code": "035", "sous_zones": [
            {"code": "a", "valeur": "(PPN)123456789"},
            {"code": "a", "valeur": "(PPN)987654321"}]}]
        codes = [a["code"] for a in S.controler_notice(zones)["anomalies"]]
        self.assertIn("ppn_multiple", codes)

    def test_identifiant_mal_forme_signale(self):
        controle = S.controler_notice([zone("035", a="(PPN)12345")])
        self.assertEqual([a["code"] for a in controle["anomalies"]], ["ppn_mal_forme"])

    def test_identifiant_d_un_autre_reseau_n_est_pas_une_anomalie(self):
        controle = S.controler_notice([zone("035", a="(OCoLC)12345")])
        self.assertEqual(controle["anomalies"], [])
        self.assertIsNone(controle["ppn"])


class TestRapportDImport(unittest.TestCase):

    def test_adresse_de_la_notice_au_catalogue_collectif(self):
        self.assertEqual(S.url_notice("(PPN)123456789"), "https://www.sudoc.fr/123456789")
        self.assertEqual(S.url_notice("123456789"), "https://www.sudoc.fr/123456789")

    def test_pas_d_adresse_sans_identifiant_exploitable(self):
        self.assertIsNone(S.url_notice("inconnu"))

    def test_les_echecs_sont_groupes_par_cause(self):
        groupes = S.regrouper_echecs([
            {"motif": "ppn_absent", "support": "imprime"},
            {"motif": "ppn_absent", "support": "electronique"},
            {"motif": "doublon_ppn", "support": "imprime"},
        ])
        self.assertEqual(groupes[0]["motif"], "ppn_absent")
        self.assertEqual(groupes[0]["nombre"], 2)
        self.assertEqual(groupes[0]["electroniques"], 1)
        self.assertEqual(groupes[0]["imprimes"], 1)

    def test_le_motif_le_plus_frequent_vient_en_premier(self):
        groupes = S.regrouper_echecs([{"motif": "a"}, {"motif": "b"}, {"motif": "b"}])
        self.assertEqual(groupes[0]["motif"], "b")

    def test_chaque_motif_porte_un_libelle_lisible(self):
        groupes = S.regrouper_echecs([{"motif": "ppn_absent"}])
        self.assertEqual(groupes[0]["libelle"], "Identifiant du catalogue collectif absent")

    def test_motif_inconnu_ne_fait_pas_perdre_la_ligne(self):
        groupes = S.regrouper_echecs([{"motif": "cas_imprevu"}])
        self.assertEqual(groupes[0]["nombre"], 1)

    def test_aucun_echec(self):
        self.assertEqual(S.regrouper_echecs([]), [])


if __name__ == "__main__":
    unittest.main()
