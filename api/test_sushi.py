"""Tests de la lecture des rapports COUNTER 5 moissonnés par SUSHI.

Sans réseau : ce qui est vérifié ici, c'est l'interprétation de ce que renvoie
une plateforme. C'est là que se logent les erreurs qui faussent une décision de
renouvellement — un identifiant mal lu, un mois attribué au mauvais exercice, un
refus pris pour une absence d'usage.

Usage :
    python -m unittest test_sushi.py
"""

import unittest

from services import sushi as S


RAPPORT = {
    "Report_Header": {
        "Report_ID": "TR_J1",
        "Report_Name": "Journal Requests (Excluding OA_Gold)",
        "Created_By": "Cairn",
    },
    "Report_Items": [
        {
            "Title": "Revue française de sociologie",
            "Publisher": "Presses de Sciences Po",
            "Platform": "Cairn",
            "Access_Type": "Controlled",
            "Item_ID": [
                {"Type": "Print_ISSN", "Value": "0035-2969"},
                {"Type": "Online_ISSN", "Value": "1958-5691"},
                {"Type": "Proprietary", "Value": "cairn:RFS"},
            ],
            "Performance": [
                {
                    "Period": {"Begin_Date": "2026-01-01", "End_Date": "2026-01-31"},
                    "Instance": [
                        {"Metric_Type": "Total_Item_Requests", "Count": 412},
                        {"Metric_Type": "Unique_Item_Requests", "Count": 310},
                    ],
                },
                {
                    "Period": {"Begin_Date": "2026-02-01", "End_Date": "2026-02-28"},
                    "Instance": [
                        {"Metric_Type": "Unique_Item_Requests", "Count": 275},
                    ],
                },
            ],
        },
    ],
}


class TestNormalisation(unittest.TestCase):

    def test_une_ligne_par_titre_par_mois_et_par_metrique(self):
        lignes = S.normaliser_rapport(RAPPORT)
        self.assertEqual(len(lignes), 3)

    def test_le_mois_est_celui_du_debut_de_periode(self):
        lignes = S.normaliser_rapport(RAPPORT)
        self.assertEqual({l["periode"] for l in lignes}, {"2026-01", "2026-02"})

    def test_les_identifiants_sont_denudes(self):
        ligne = S.normaliser_rapport(RAPPORT)[0]
        self.assertEqual(ligne["issn"], "00352969")

    def test_l_editeur_et_la_plateforme_sont_conserves(self):
        ligne = S.normaliser_rapport(RAPPORT)[0]
        self.assertEqual(ligne["editeur"], "Presses de Sciences Po")
        self.assertEqual(ligne["plateforme"], "Cairn")

    def test_le_code_du_rapport_est_repris_de_l_entete(self):
        self.assertEqual(S.normaliser_rapport(RAPPORT)[0]["rapport"], "TR_J1")

    def test_identifiants_en_dictionnaire_aussi_acceptes(self):
        # Certaines plateformes présentent Item_ID en objet et non en liste.
        variante = {"Report_Items": [{
            "Title": "Autre revue",
            "Item_ID": {"Print_ISSN": "1234-5678"},
            "Performance": [{"Period": {"Begin_Date": "2026-03-01"},
                             "Instance": [{"Metric_Type": "Unique_Item_Requests", "Count": 5}]}],
        }]}
        self.assertEqual(S.normaliser_rapport(variante, "TR_J1")[0]["issn"], "12345678")

    def test_periode_illisible_ecartee(self):
        bancal = {"Report_Items": [{
            "Title": "Revue sans date",
            "Performance": [{"Period": {"Begin_Date": "sans objet"},
                             "Instance": [{"Metric_Type": "Unique_Item_Requests", "Count": 9}]}],
        }]}
        self.assertEqual(S.normaliser_rapport(bancal), [])

    def test_compte_non_numerique_ecarte(self):
        bancal = {"Report_Items": [{
            "Title": "Revue",
            "Performance": [{"Period": {"Begin_Date": "2026-01-01"},
                             "Instance": [{"Metric_Type": "Unique_Item_Requests", "Count": "n/a"}]}],
        }]}
        self.assertEqual(S.normaliser_rapport(bancal), [])

    def test_rapport_vide_ne_leve_pas(self):
        self.assertEqual(S.normaliser_rapport({}), [])

    def test_titre_pris_du_champ_base_pour_un_rapport_de_bases(self):
        dr = {"Report_Items": [{
            "Database": "Business Source Premier",
            "Platform": "EBSCO",
            "Performance": [{"Period": {"Begin_Date": "2026-01-01"},
                             "Instance": [{"Metric_Type": "Searches_Regular", "Count": 88}]}],
        }]}
        self.assertEqual(S.normaliser_rapport(dr, "DR")[0]["titre"], "Business Source Premier")


class TestCleDeTitre(unittest.TestCase):
    """La clé décide si une remoisson corrige la ligne ou en crée une seconde."""

    def test_l_identifiant_prime_sur_le_titre(self):
        a = S.cle_titre({"issn": "00352969", "titre": "Revue française de sociologie"})
        b = S.cle_titre({"issn": "00352969", "titre": "Revue Française de Sociologie (RFS)"})
        self.assertEqual(a, b)

    def test_deux_revues_distinctes_ont_deux_cles(self):
        self.assertNotEqual(S.cle_titre({"issn": "00352969"}), S.cle_titre({"issn": "19585691"}))

    def test_a_defaut_le_titre_normalise_sert_de_cle(self):
        a = S.cle_titre({"titre": "Revue d'Histoire", "plateforme": "Cairn"})
        b = S.cle_titre({"titre": "revue d histoire", "plateforme": "Cairn"})
        self.assertEqual(a, b)

    def test_meme_titre_sur_deux_plateformes_reste_distinct(self):
        # Sans cela, les usages de deux abonnements se confondraient.
        self.assertNotEqual(S.cle_titre({"titre": "Nature", "plateforme": "Cairn"}),
                            S.cle_titre({"titre": "Nature", "plateforme": "EBSCO"}))

    def test_element_sans_rien_reste_identifiable(self):
        self.assertEqual(S.cle_titre({}), "titre:inconnu")


class TestExceptions(unittest.TestCase):
    """Un refus de la plateforme ne doit pas passer pour une absence d'usage."""

    def test_exception_de_l_entete_est_remontee(self):
        charge = {"Report_Header": {"Exceptions": [
            {"Code": 3031, "Message": "Usage Not Ready for Requested Dates",
             "Data": "2026-07"}]}}
        messages = S.exceptions_du_rapport(charge)
        self.assertEqual(len(messages), 1)
        self.assertIn("3031", messages[0])
        self.assertIn("Usage Not Ready", messages[0])

    def test_exception_unique_hors_entete(self):
        charge = {"Exception": {"Code": 2000, "Message": "Requestor Not Authorized"}}
        self.assertIn("Requestor Not Authorized", S.exceptions_du_rapport(charge)[0])

    def test_rapport_sain_n_a_pas_de_message(self):
        self.assertEqual(S.exceptions_du_rapport(RAPPORT), [])


class TestAppel(unittest.TestCase):

    def test_adresse_du_rapport(self):
        self.assertEqual(S.url_du_rapport("https://api.editeur.fr/sushi/", "tr_j1"),
                         "https://api.editeur.fr/sushi/reports/tr_j1")

    def test_rapport_inconnu_refuse(self):
        with self.assertRaises(ValueError):
            S.url_du_rapport("https://api.editeur.fr", "tr_z9")

    def test_les_jetons_vides_ne_sont_pas_envoyes(self):
        # Une clé vide provoque un refus chez certaines plateformes.
        params = S.parametres_appel({"customer_id": "UNIV-VILLEBOURG", "requestor_id": "",
                                     "api_key": None, "plateforme": "  "},
                                    "2026-01", "2026-12")
        self.assertEqual(set(params), {"begin_date", "end_date", "customer_id"})

    def test_les_bornes_sont_toujours_transmises(self):
        params = S.parametres_appel({}, "2026-01", "2026-06")
        self.assertEqual(params["begin_date"], "2026-01")
        self.assertEqual(params["end_date"], "2026-06")


class TestMetriques(unittest.TestCase):

    def test_la_metrique_de_reference_est_l_usage_unique(self):
        # Elle ne récompense pas les plateformes qui découpent un article.
        self.assertEqual(S.METRIQUE_DE_REFERENCE, "Unique_Item_Requests")

    def test_les_quatre_rapports_maitres_sont_couverts(self):
        self.assertEqual(set(S.RAPPORTS), {"tr_j1", "tr_b1", "dr", "pr"})


if __name__ == "__main__":
    unittest.main()
