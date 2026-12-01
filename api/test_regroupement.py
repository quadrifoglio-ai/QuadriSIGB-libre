"""Règles de regroupement par œuvre : calcul de la clé, sans base de données.

La logique est pure : elle ne dépend que des arguments reçus. C'est ce qui permet
de la vérifier ici et de rejouer ensuite le même calcul sur un catalogue entier.
"""
import unittest

from services.work_key import (MODES_PROVENANCE, REGLES_DEFAUT, calculer_cle,
                               compute_work_key, normalize, normaliser_regles)


def regles(**modifications):
    return normaliser_regles({**REGLES_DEFAUT, **modifications})


class NormalisationDesRegles(unittest.TestCase):

    def test_un_dictionnaire_vide_rend_les_valeurs_par_defaut(self):
        self.assertEqual(normaliser_regles({}), REGLES_DEFAUT)

    def test_une_valeur_hors_domaine_revient_au_defaut(self):
        self.assertEqual(normaliser_regles({"provenance": "n_importe_quoi"})["provenance"],
                         REGLES_DEFAUT["provenance"])
        for mode in MODES_PROVENANCE:
            self.assertEqual(normaliser_regles({"provenance": mode})["provenance"], mode)

    def test_les_booleens_venus_de_l_interface_sont_acceptes(self):
        self.assertFalse(normaliser_regles({"actif": "false"})["actif"])
        self.assertTrue(normaliser_regles({"actif": "true"})["actif"])
        self.assertFalse(normaliser_regles({"actif": 0})["actif"])

    def test_les_listes_se_saisissent_aussi_en_chaine(self):
        r = normaliser_regles({"types_doc_exclus": "periodique, DVD",
                               "provenances_isolees": "Electre,Electre, BnF"})
        self.assertEqual(r["types_doc_exclus"], ["periodique", "dvd"])
        self.assertEqual(r["provenances_isolees"], ["Electre", "BnF"])

    def test_normaliser_ne_modifie_pas_les_defauts(self):
        normaliser_regles({"types_doc_exclus": ["dvd"]})
        self.assertEqual(REGLES_DEFAUT["types_doc_exclus"], ["periodique"])


class CleParDefaut(unittest.TestCase):
    """Les règles livrées reproduisent exactement le comportement d'origine."""

    def test_deux_editions_du_meme_texte_donnent_la_meme_cle(self):
        premiere = calculer_cle(auteur="Saint-Exupéry, Antoine de",
                                titre_propre="Le Petit Prince")
        seconde = calculer_cle(auteur="Saint-Exupéry, Antoine de",
                               titre_propre="  le petit  prince ")
        self.assertIsNotNone(premiere)
        self.assertEqual(premiere, seconde)

    def test_le_titre_uniforme_rapproche_une_traduction_de_son_original(self):
        vf = calculer_cle(auteur="Tolkien, J.R.R.", titre_uniforme="Lord of the Rings",
                          titre_propre="Le Seigneur des Anneaux")
        vo = calculer_cle(auteur="Tolkien, J.R.R.", titre_uniforme="Lord of the Rings",
                          titre_propre="The Lord of the Rings")
        self.assertEqual(vf, vo)

    def test_sans_auteur_la_notice_reste_seule(self):
        self.assertIsNone(calculer_cle(titre_propre="Titre sans auteur"))

    def test_sans_titre_aucune_cle(self):
        self.assertIsNone(calculer_cle(auteur="Auteur sans titre"))

    def test_l_ancienne_fonction_donne_le_meme_resultat(self):
        self.assertEqual(compute_work_key("Hugo", None, "Les Misérables"),
                         calculer_cle(auteur="Hugo", titre_propre="Les Misérables"))


class ReglesDeTitre(unittest.TestCase):

    def test_le_titre_propre_peut_primer_sur_le_titre_uniforme(self):
        r = regles(titre_uniforme_prioritaire=False)
        vf = calculer_cle(auteur="Tolkien", titre_uniforme="Lord of the Rings",
                          titre_propre="Le Seigneur des Anneaux", regles=r)
        vo = calculer_cle(auteur="Tolkien", titre_uniforme="Lord of the Rings",
                          titre_propre="The Lord of the Rings", regles=r)
        self.assertNotEqual(vf, vo)

    def test_l_auteur_cesse_d_etre_obligatoire(self):
        r = regles(auteur_obligatoire=False)
        cle = calculer_cle(titre_propre="Chanson de Roland", regles=r)
        self.assertIsNotNone(cle)
        self.assertEqual(cle, calculer_cle(titre_propre="La Chanson de Roland", regles=r))

    def test_conserver_les_articles_initiaux_separe_deux_titres(self):
        r = regles(retirer_articles_initiaux=False)
        avec = calculer_cle(auteur="Anonyme", titre_propre="La Chanson de Roland", regles=r)
        sans = calculer_cle(auteur="Anonyme", titre_propre="Chanson de Roland", regles=r)
        self.assertNotEqual(avec, sans)

    def test_le_regroupement_se_desactive_entierement(self):
        self.assertIsNone(calculer_cle(auteur="Hugo", titre_propre="Les Misérables",
                                       regles=regles(actif=False)))


class ReglesDeProvenance(unittest.TestCase):

    def test_par_defaut_la_provenance_ne_separe_pas(self):
        une = calculer_cle(auteur="Hugo", titre_propre="Les Misérables", provenance="BnF")
        autre = calculer_cle(auteur="Hugo", titre_propre="Les Misérables", provenance="Abes")
        self.assertEqual(une, autre)

    def test_provenance_identique_separe_deux_agences(self):
        r = regles(provenance="identique")
        une = calculer_cle(auteur="Hugo", titre_propre="Les Misérables",
                           provenance="BnF", regles=r)
        autre = calculer_cle(auteur="Hugo", titre_propre="Les Misérables",
                             provenance="Abes", regles=r)
        meme = calculer_cle(auteur="Hugo", titre_propre="Les misérables",
                            provenance="bnf", regles=r)
        self.assertNotEqual(une, autre)
        self.assertEqual(une, meme)

    def test_une_notice_sans_provenance_forme_son_propre_groupe(self):
        r = regles(provenance="identique")
        sans = calculer_cle(auteur="Hugo", titre_propre="Les Misérables", regles=r)
        avec = calculer_cle(auteur="Hugo", titre_propre="Les Misérables",
                            provenance="BnF", regles=r)
        self.assertIsNotNone(sans)
        self.assertNotEqual(sans, avec)

    def test_seules_les_agences_designees_sont_tenues_a_l_ecart(self):
        r = regles(provenance="isolees", provenances_isolees=["Electre"])
        electre = calculer_cle(auteur="Hugo", titre_propre="Les Misérables",
                               provenance="Electre", regles=r)
        bnf = calculer_cle(auteur="Hugo", titre_propre="Les Misérables",
                           provenance="BnF", regles=r)
        abes = calculer_cle(auteur="Hugo", titre_propre="Les Misérables",
                            provenance="Abes", regles=r)
        self.assertNotEqual(electre, bnf)
        self.assertEqual(bnf, abes)


class TypesDeDocumentEcartes(unittest.TestCase):

    def test_un_periodique_n_est_pas_regroupe_par_defaut(self):
        self.assertIsNone(calculer_cle(auteur="Société de mathématiques",
                                       titre_propre="Bulletin", type_doc="periodique"))

    def test_une_monographie_reste_regroupee(self):
        self.assertIsNotNone(calculer_cle(auteur="Hugo", titre_propre="Les Misérables",
                                          type_doc="monographie"))

    def test_l_exclusion_ne_tient_pas_compte_de_la_casse(self):
        r = regles(types_doc_exclus=["DVD"])
        self.assertIsNone(calculer_cle(auteur="Hugo", titre_propre="Les Misérables",
                                       type_doc="dvd", regles=r))

    def test_la_liste_d_exclusion_se_vide(self):
        r = regles(types_doc_exclus=[])
        self.assertIsNotNone(calculer_cle(auteur="Société de mathématiques",
                                          titre_propre="Bulletin",
                                          type_doc="periodique", regles=r))


class Normalisation(unittest.TestCase):

    def test_articles_accents_et_ponctuation(self):
        self.assertEqual(normalize("Le Petit Prince"), "petit prince")
        self.assertEqual(normalize("Saint-Exupéry"), "saint exupery")
        self.assertEqual(normalize("  L'Étranger  "), "etranger")

    def test_les_articles_se_conservent_a_la_demande(self):
        self.assertEqual(normalize("Le Petit Prince", retirer_articles=False),
                         "le petit prince")


if __name__ == "__main__":
    unittest.main(verbosity=2)
