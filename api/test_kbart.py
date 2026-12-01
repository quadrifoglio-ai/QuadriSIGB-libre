"""Tests de l'analyseur KBART et du client de la base de connaissance nationale.

Sans base et sans réseau : les jeux d'essai reproduisent des irrégularités
observées sur des fichiers réels, dont l'objet vide que renvoie BACON en JSON.

Usage :
    python -m unittest test_kbart.py
"""
import unittest

from services import bacon, kbart


class TestNormalisationDesNoms(unittest.TestCase):
    def test_casse_espaces_et_tirets(self):
        for source in ("Date First Issue Online", "date-first-issue-online",
                       "DATE_FIRST_ISSUE_ONLINE", "  date first issue online  "):
            self.assertEqual(kbart.normaliser_nom(source), "date_first_issue_online", source)

    def test_marque_d_ordre_des_octets_en_tete_de_fichier(self):
        self.assertEqual(kbart.normaliser_nom("﻿publication_title"), "publication_title")

    def test_synonymes_de_fournisseurs(self):
        self.assertEqual(kbart.normaliser_nom("bestPPN"), "best_ppn")
        self.assertEqual(kbart.normaliser_nom("eISSN"), "online_identifier")
        self.assertEqual(kbart.normaliser_nom("Online ISBN"), "online_identifier")
        self.assertEqual(kbart.normaliser_nom("Journal Title"), "publication_title")


class TestValeursVides(unittest.TestCase):
    def test_objet_vide_de_bacon(self):
        # Le piège principal : sans ce traitement, la base recevrait « {} ».
        self.assertIsNone(kbart.valeur({}))
        self.assertIsNone(kbart.valeur([]))

    def test_autres_formes_de_vide(self):
        for v in ("", "   ", "null", "NULL", "None", "-", "--", "n/a", "NA", "{}"):
            self.assertIsNone(kbart.valeur(v), repr(v))

    def test_valeur_reelle_conservee_et_deespacee(self):
        self.assertEqual(kbart.valeur("  1062-1458 "), "1062-1458")
        self.assertEqual(kbart.valeur(2019), "2019")

    def test_zero_n_est_pas_vide(self):
        # Un volume 0 ou une année 0 restent des données.
        self.assertEqual(kbart.valeur(0), "0")


class TestLigneVersTitre(unittest.TestCase):
    def test_ligne_bacon_complete(self):
        brut = {
            "publication_title": "20 & 21. Revue d'histoire",
            "print_identifier": "2649-664X", "online_identifier": "2649-6100",
            "date_first_issue_online": "2019", "date_last_issue_online": {},
            "embargo_info": "R3Y", "coverage_depth": "fulltext", "access_type": "P",
            "bestppn": "233425772", "notes": {}, "first_author": {},
        }
        titre, avs = kbart.ligne_vers_titre(brut)
        self.assertEqual(titre["publication_title"], "20 & 21. Revue d'histoire")
        self.assertEqual(titre["best_ppn"], "233425772")
        self.assertIsNone(titre["date_last_issue_online"])
        self.assertIsNone(titre["notes"])
        self.assertEqual(avs, [])

    def test_tous_les_champs_kbart_sont_presents_meme_absents_de_la_source(self):
        titre, _ = kbart.ligne_vers_titre({"publication_title": "Revue"})
        for champ in kbart.CHAMPS_KBART:
            self.assertIn(champ, titre, champ)
        self.assertIn("best_ppn", titre)

    def test_ligne_sans_titre_rejetee(self):
        titre, avs = kbart.ligne_vers_titre({"print_identifier": "1234-5678"})
        self.assertIsNone(titre)
        self.assertIn("ligne sans titre de publication", avs)

    def test_colonne_inconnue_signalee_sans_faire_echouer(self):
        titre, avs = kbart.ligne_vers_titre(
            {"publication_title": "Revue", "colonne_maison": "x"})
        self.assertIsNotNone(titre)
        self.assertTrue(any("colonnes ignorées" in a for a in avs))

    def test_titre_trop_long_tronque_et_signale(self):
        titre, avs = kbart.ligne_vers_titre({"publication_title": "A" * 700})
        self.assertEqual(len(titre["publication_title"]), 600)
        self.assertTrue(any("tronqué" in a for a in avs))


class TestAnalyseDesLignes(unittest.TestCase):
    def test_comptes_et_numeros_de_ligne(self):
        lignes = [
            {"publication_title": "Revue A"},
            {"print_identifier": "1111-1111"},          # sans titre
            {"publication_title": "Revue B"},
        ]
        r = kbart.analyser_lignes(lignes)
        self.assertEqual(len(r["titres"]), 2)
        self.assertEqual(r["lignes_lues"], 3)
        # La 2e ligne de données est la ligne 3 du fichier, en-tête compris.
        self.assertEqual(r["rejets"], [{"ligne": 3, "motif": "ligne sans titre de publication"}])

    def test_alertes_dedoublonnees_avec_leur_nombre(self):
        lignes = [{"publication_title": f"Revue {i}", "inconnue": "x"} for i in range(5)]
        r = kbart.analyser_lignes(lignes)
        self.assertEqual(len(r["alertes"]), 1)
        self.assertEqual(r["alertes"][0]["occurrences"], 5)


class TestAnalyseDeFichier(unittest.TestCase):
    def _fichier(self, sep):
        entetes = ["publication_title", "print_identifier", "online_identifier", "title_url"]
        lignes = [sep.join(entetes),
                  sep.join(["Revue A", "1111-1111", "2222-2222", "https://exemple.fr/a"]),
                  sep.join(["Revue B", "", "3333-3333", ""])]
        return ("\n".join(lignes)).encode("utf-8")

    def test_tabulation_norme_kbart(self):
        r = kbart.analyser_fichier(self._fichier("\t"), "essai.tsv")
        self.assertEqual(r["separateur"], "tabulation")
        self.assertEqual(len(r["titres"]), 2)
        self.assertIsNone(r["titres"][1]["print_identifier"])

    def test_point_virgule_et_virgule_deduits(self):
        self.assertEqual(kbart.analyser_fichier(self._fichier(";"))["separateur"], "point-virgule")
        self.assertEqual(kbart.analyser_fichier(self._fichier(","))["separateur"], "virgule")

    def test_marque_d_ordre_des_octets_toleree(self):
        contenu = "﻿".encode("utf-8") + self._fichier("\t")
        r = kbart.analyser_fichier(contenu)
        self.assertEqual(len(r["titres"]), 2)

    def test_fichier_sans_colonnes_ne_leve_pas(self):
        r = kbart.analyser_fichier(b"du texte quelconque", "erreur.txt")
        self.assertEqual(r["titres"], [])
        self.assertTrue(r["alertes"])


class TestCleDeRapprochement(unittest.TestCase):
    def test_ordre_de_preference(self):
        base = {"publication_title": "Revue", "title_id": "revue-x",
                "online_identifier": "2222-2222", "print_identifier": "1111-1111",
                "best_ppn": "123"}
        self.assertEqual(kbart.cle_de_titre(base), "title_id:revuex")
        del base["title_id"]
        self.assertEqual(kbart.cle_de_titre(base), "online_identifier:22222222")
        del base["online_identifier"]
        self.assertEqual(kbart.cle_de_titre(base), "print_identifier:11111111")
        del base["print_identifier"]
        self.assertEqual(kbart.cle_de_titre(base), "best_ppn:123")

    def test_repli_sur_le_titre(self):
        self.assertEqual(kbart.cle_de_titre({"publication_title": "Revue d'Histoire"}),
                         "titre:revuedhistoire")

    def test_cle_stable_malgre_la_ponctuation_de_l_issn(self):
        a = kbart.cle_de_titre({"publication_title": "R", "online_identifier": "2649-6100"})
        b = kbart.cle_de_titre({"publication_title": "R", "online_identifier": "26496100"})
        self.assertEqual(a, b)


class TestIdentifiantBacon(unittest.TestCase):
    def test_suffixe_de_date_retire(self):
        self.assertEqual(
            bacon.identifiant_courant("CAIRN_GLOBAL_ALLJOURNALS_2026-07-28"),
            "CAIRN_GLOBAL_ALLJOURNALS")

    def test_identifiant_sans_date_inchange(self):
        self.assertEqual(
            bacon.identifiant_courant("ELSEVIER_COUPERIN_COMPLETE-FREEDOM-COLLECTION"),
            "ELSEVIER_COUPERIN_COMPLETE-FREEDOM-COLLECTION")

    def test_identifiant_invalide_refuse_sans_appel_reseau(self):
        with self.assertRaises(bacon.ErreurBacon):
            bacon.kbart_du_bouquet("../etc/passwd")
        with self.assertRaises(bacon.ErreurBacon):
            bacon.kbart_du_bouquet("")


if __name__ == "__main__":
    unittest.main(verbosity=2)


class TestCleDeSegment(unittest.TestCase):
    """Deux lignes d'un même titre ne doivent pas se confondre.

    Cas réel : Cairn publie une ligne payante sur les années récentes et une
    ligne gratuite sur l'antériorité. Les confondre ferait perdre la moitié du
    modèle d'accès.
    """

    def _cairn(self, access_type, embargo):
        return {"publication_title": "A contrario", "title_id": "revue-a-contrario",
                "date_first_issue_online": "2003", "date_last_issue_online": None,
                "access_type": access_type, "embargo_info": embargo,
                "coverage_depth": "fulltext"}

    def test_les_deux_lignes_cairn_ont_des_cles_distinctes(self):
        a = kbart.cle_de_segment(self._cairn("P", "R1Y"))
        b = kbart.cle_de_segment(self._cairn("F", "P1Y"))
        self.assertNotEqual(a, b)

    def test_mais_le_meme_titre_pour_la_comparaison(self):
        # cle_de_titre reste l'identité du titre : la comparaison de deux
        # bouquets et la sélection par fichier travaillent à ce niveau.
        self.assertEqual(kbart.cle_de_titre(self._cairn("P", "R1Y")),
                         kbart.cle_de_titre(self._cairn("F", "P1Y")))

    def test_deux_lignes_strictement_identiques_ont_la_meme_cle(self):
        self.assertEqual(kbart.cle_de_segment(self._cairn("P", "R1Y")),
                         kbart.cle_de_segment(self._cairn("P", "R1Y")))

    def test_couverture_differente_donne_une_cle_differente(self):
        a = dict(self._cairn("P", None), date_first_issue_online="1990")
        b = dict(self._cairn("P", None), date_first_issue_online="2010")
        self.assertNotEqual(kbart.cle_de_segment(a), kbart.cle_de_segment(b))
