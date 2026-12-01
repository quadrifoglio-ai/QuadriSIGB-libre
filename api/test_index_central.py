"""Tests de l'index central : normalisation, identifiants pérennes, fusion.

Sans réseau ni base. Les jeux d'essai reproduisent la forme réelle des notices,
y compris le résumé distribué sous forme inversée.

Usage :
    python -m unittest test_index_central.py
"""

import unittest

from services import index_central as I

NOTICE = {
    "id": "https://openalex.org/W2741809807",
    "doi": "https://doi.org/10.1016/J.CHB.2015.03.011",
    "title": "Les usages numériques en bibliothèque universitaire",
    "publication_year": 2019,
    "type": "journal-article",
    "language": "fr",
    "abstract_inverted_index": {"Cette": [0], "étude": [1], "porte": [2], "sur": [3],
                                "les": [4], "usages": [5]},
    "authorships": [
        {"author": {"display_name": "Claire Dubois"}},
        {"author": {"display_name": "Marc Lefèvre"}},
    ],
    "primary_location": {"source": {
        "display_name": "Revue française des bibliothèques",
        "issn_l": "0035-2985", "issn": ["0035-2985", "2118-4755"],
        "host_organization_name": "Presses universitaires"}},
    "open_access": {"is_oa": True, "oa_url": "https://hal.science/hal-01234567"},
    "topics": [{"display_name": "Sciences de l'information"},
               {"display_name": "Éducation"}],
    "biblio": {"volume": "64", "issue": "3", "first_page": "112", "last_page": "128"},
    "cited_by_count": 17,
}


class TestNormalisationIdentifiants(unittest.TestCase):
    def test_identifiant_nu(self):
        self.assertEqual(I.normaliser_identifiant("0035-2985"), "00352985")
        self.assertEqual(I.normaliser_identifiant("2118 4755"), "21184755")

    def test_identifiant_vide(self):
        for v in (None, "", "  ", "s.n."):
            self.assertIsNone(I.normaliser_identifiant(v), repr(v))

    def test_objet_numerique_sans_prefixe_ni_casse(self):
        self.assertEqual(I.normaliser_doi("https://doi.org/10.1016/J.CHB.2015.03.011"),
                         "10.1016/j.chb.2015.03.011")
        self.assertEqual(I.normaliser_doi("http://dx.doi.org/10.1000/XYZ"), "10.1000/xyz")
        self.assertEqual(I.normaliser_doi("10.1000/abc"), "10.1000/abc")

    def test_objet_numerique_absent(self):
        self.assertIsNone(I.normaliser_doi(None))


class TestResumeInverse(unittest.TestCase):
    def test_reconstitution_fidele(self):
        self.assertEqual(
            I.resume_depuis_index_inverse(NOTICE["abstract_inverted_index"]),
            "Cette étude porte sur les usages")

    def test_mots_repetes_a_plusieurs_positions(self):
        self.assertEqual(
            I.resume_depuis_index_inverse({"le": [0, 2], "chat": [1], "chien": [3]}),
            "le chat le chien")

    def test_absent(self):
        self.assertIsNone(I.resume_depuis_index_inverse(None))
        self.assertIsNone(I.resume_depuis_index_inverse({}))


class TestNormalisationNotice(unittest.TestCase):
    def setUp(self):
        self.d = I.normaliser_openalex(NOTICE)

    def test_champs_principaux(self):
        self.assertEqual(self.d["titre"], "Les usages numériques en bibliothèque universitaire")
        self.assertEqual(self.d["annee"], 2019)
        self.assertEqual(self.d["type"], "Article")
        self.assertEqual(self.d["revue"], "Revue française des bibliothèques")

    def test_auteurs_dans_l_ordre(self):
        self.assertEqual(self.d["auteurs"], ["Claire Dubois", "Marc Lefèvre"])

    def test_identifiants_de_revue_normalises_et_dedoublonnes(self):
        self.assertEqual(self.d["issn"], "00352985")
        self.assertEqual(self.d["issn_tous"], ["00352985", "21184755"])

    def test_libre_acces_et_son_adresse(self):
        self.assertTrue(self.d["libre_acces"])
        self.assertEqual(self.d["url_libre_acces"], "https://hal.science/hal-01234567")

    def test_pagination_recomposee(self):
        self.assertEqual(self.d["pages"], "112-128")

    def test_notice_sans_titre_ecartee(self):
        # Une référence sans titre n'est pas trouvable : elle encombrerait l'index.
        self.assertIsNone(I.normaliser_openalex({"id": "https://openalex.org/W1"}))

    def test_type_inconnu_ramene_a_autre(self):
        d = I.normaliser_openalex({**NOTICE, "type": "peer-review"})
        self.assertEqual(d["type"], "Autre")


class TestIdentifiantPerenne(unittest.TestCase):
    """L'adresse d'une référence ne doit pas changer d'une ingestion à l'autre."""

    def test_stable_entre_deux_ingestions(self):
        a = I.normaliser_openalex(NOTICE)["id"]
        b = I.normaliser_openalex(NOTICE)["id"]
        self.assertEqual(a, b)

    def test_insensible_aux_champs_qui_evoluent(self):
        # Le nombre de citations change tous les mois : l'adresse, non.
        a = I.normaliser_openalex(NOTICE)["id"]
        b = I.normaliser_openalex({**NOTICE, "cited_by_count": 481})["id"]
        self.assertEqual(a, b)

    def test_derive_de_l_objet_numerique_quand_il_existe(self):
        sans_source = {"doi": "10.1000/abc", "titre": "X"}
        autre_source = {"doi": "10.1000/abc", "titre": "X", "source": "crossref",
                        "id_source": "zzz"}
        self.assertEqual(I.identifiant_stable(sans_source),
                         I.identifiant_stable(autre_source))

    def test_repli_sur_titre_et_annee(self):
        a = I.identifiant_stable({"titre": "Les usages", "annee": 2019})
        b = I.identifiant_stable({"titre": "Les  usages !", "annee": 2019})
        self.assertEqual(a, b)
        c = I.identifiant_stable({"titre": "Les usages", "annee": 2009})
        self.assertNotEqual(a, c)


class TestDedoublonnage(unittest.TestCase):
    def test_meme_objet_numerique_meme_cle(self):
        self.assertEqual(I.cle_dedoublonnage({"doi": "10.1/a", "titre": "X"}),
                         I.cle_dedoublonnage({"doi": "10.1/a", "titre": "Y"}))

    def test_titres_homonymes_d_annees_differentes_distingues(self):
        self.assertNotEqual(I.cle_dedoublonnage({"titre": "Rapport annuel", "annee": 2019}),
                            I.cle_dedoublonnage({"titre": "Rapport annuel", "annee": 2009}))

    def test_ponctuation_et_accents_ignores(self):
        self.assertEqual(I.cle_dedoublonnage({"titre": "L'été, enfin !", "annee": 2020}),
                         I.cle_dedoublonnage({"titre": "L ete enfin", "annee": 2020}))


class TestFusionDesSources(unittest.TestCase):
    def test_une_source_comble_un_champ_vide(self):
        # C'est l'intérêt de croiser les corpus : un résumé absent d'une source
        # peut venir d'une autre.
        a = {"source": "openalex", "titre": "X", "resume": None}
        b = {"source": "pubmed", "titre": "X", "resume": "Un résumé"}
        self.assertEqual(I.fusionner(a, b)["resume"], "Un résumé")

    def test_une_source_plus_faible_n_ecrase_pas(self):
        a = {"source": "openalex", "titre": "Titre juste"}
        b = {"source": "doaj", "titre": "Titre approximatif"}
        self.assertEqual(I.fusionner(a, b)["titre"], "Titre juste")

    def test_une_source_plus_forte_ecrase(self):
        a = {"source": "doaj", "titre": "Titre approximatif"}
        b = {"source": "openalex", "titre": "Titre juste"}
        self.assertEqual(I.fusionner(a, b)["titre"], "Titre juste")

    def test_l_enrichissement_local_resiste_a_toute_reingestion(self):
        local = {"source": "local", "titre": "Titre corrigé par la bibliothèque"}
        externe = {"source": "openalex", "titre": "Titre de la source"}
        self.assertEqual(I.fusionner(local, externe)["titre"],
                         "Titre corrigé par la bibliothèque")

    def test_sources_tracees(self):
        f = I.fusionner({"source": "openalex", "titre": "X"},
                        {"source": "pubmed", "titre": "X", "resume": "R"})
        self.assertEqual(f["sources"], ["openalex", "pubmed"])


class TestCitation(unittest.TestCase):
    def test_reference_complete(self):
        c = I.citation(I.normaliser_openalex(NOTICE))
        self.assertIn("Claire Dubois", c)
        self.assertIn("« Les usages numériques en bibliothèque universitaire »", c)
        self.assertIn("vol. 64", c)
        self.assertIn("n° 3", c)
        self.assertIn("p. 112-128", c)

    def test_au_dela_de_trois_auteurs(self):
        d = I.normaliser_openalex({**NOTICE, "authorships": [
            {"author": {"display_name": f"Auteur {i}"}} for i in range(6)]})
        self.assertIn("et al.", I.citation(d))

    def test_sans_revue(self):
        c = I.citation({"titre": "Un rapport", "annee": 2021})
        self.assertEqual(c, "« Un rapport ». 2021.")


if __name__ == "__main__":
    unittest.main(verbosity=2)


class TestMentionsAZero(unittest.TestCase):
    """Un volume ou un numéro à zéro est une absence encodée, pas une donnée.

    Cas relevé sur des notices réelles : la citation portait « n° 0 », ce qui
    fait douter de toute la notice.
    """

    def test_numero_zero_absent_de_la_citation(self):
        d = I.normaliser_openalex({**NOTICE, "biblio": {"volume": "15", "issue": "0"}})
        self.assertIsNone(d["numero"])
        self.assertNotIn("n° 0", I.citation(d))
        self.assertIn("vol. 15", I.citation(d))

    def test_volume_zero_egalement(self):
        d = I.normaliser_openalex({**NOTICE, "biblio": {"volume": "0", "issue": "3"}})
        self.assertIsNone(d["volume"])

    def test_pages_a_zero(self):
        d = I.normaliser_openalex({**NOTICE, "biblio": {"first_page": "0", "last_page": "0"}})
        self.assertIsNone(d["pages"])

    def test_valeurs_reelles_conservees(self):
        d = I.normaliser_openalex(NOTICE)
        self.assertEqual(d["volume"], "64")
        self.assertEqual(d["numero"], "3")


class TestTraductionDesFiltres(unittest.TestCase):
    """Un même filtre métier doit produire la bonne requête sur chaque moteur."""

    def test_meili_echappe_les_guillemets(self):
        from services.index_central_moteurs import meili
        clause = meili._clause("revue", ['Revue "critique"'])
        self.assertIn('\\"critique\\"', clause)

    def test_meili_disjonction_sur_plusieurs_valeurs(self):
        from services.index_central_moteurs import meili
        self.assertEqual(meili._clause("annee", [2024, 2025]),
                         "(annee = 2024 OR annee = 2025)")

    def test_meili_booleen_sans_guillemets(self):
        from services.index_central_moteurs import meili
        self.assertEqual(meili._clause("libre_acces", [True]), "(libre_acces = true)")

    def test_opensearch_facette_sur_la_forme_exacte(self):
        from services.index_central_moteurs import opensearch as os_
        corps = os_.corps_recherche("", facettes=["revue", "annee"])
        self.assertEqual(corps["aggs"]["revue"]["terms"]["field"], "revue.exact")
        self.assertEqual(corps["aggs"]["annee"]["terms"]["field"], "annee")

    def test_opensearch_filtre_devient_une_condition(self):
        from services.index_central_moteurs import opensearch as os_
        corps = os_.corps_recherche("bibliothèque", filtres={"annee": [2025]})
        self.assertIn("bool", corps["query"])
        self.assertEqual(corps["query"]["bool"]["filter"], [{"terms": {"annee": [2025]}}])

    def test_opensearch_filtre_vide_ignore(self):
        from services.index_central_moteurs import opensearch as os_
        corps = os_.corps_recherche("", filtres={"annee": []})
        self.assertNotIn("bool", corps["query"])

    def test_opensearch_pagination_et_tri(self):
        from services.index_central_moteurs import opensearch as os_
        corps = os_.corps_recherche("", page=3, par_page=20, tri="annee")
        self.assertEqual((corps["from"], corps["size"]), (40, 20))
        self.assertEqual(corps["sort"], [{"annee": {"order": "desc", "missing": "_last"}}])

    def test_opensearch_tri_inconnu_ignore(self):
        from services.index_central_moteurs import opensearch as os_
        self.assertNotIn("sort", os_.corps_recherche("", tri="popularite"))

    def test_le_vocabulaire_des_facettes_est_le_meme(self):
        from services.index_central_moteurs import meili, opensearch as os_
        self.assertEqual(meili.FACETTES, os_.FACETTES)


class TestFacettesRetenues(unittest.TestCase):
    """Ce que l'écran envoie dans l'adresse doit redevenir un filtre juste."""

    def setUp(self):
        from services import index_central as m
        self.traduire = m.filtres_depuis_facettes

    def test_deux_valeurs_du_meme_champ_sont_une_alternative(self):
        self.assertEqual(self.traduire(["annee:2024", "annee:2025"]), {"annee": [2024, 2025]})

    def test_annee_devient_un_nombre(self):
        self.assertEqual(self.traduire(["annee:2025"])["annee"], [2025])

    def test_libre_acces_devient_un_booleen(self):
        self.assertEqual(self.traduire(["libre_acces:oui"]), {"libre_acces": [True]})
        self.assertEqual(self.traduire(["libre_acces:non"]), {"libre_acces": [False]})

    def test_valeur_a_deux_points_conservee_entiere(self):
        self.assertEqual(self.traduire(["revue:Droit : théorie et pratique"]),
                         {"revue": ["Droit : théorie et pratique"]})

    def test_champ_inconnu_ignore_sans_erreur(self):
        self.assertEqual(self.traduire(["popularite:haute", "annee:2020"]), {"annee": [2020]})

    def test_entree_vide_ou_mal_formee(self):
        self.assertEqual(self.traduire(["", "annee", "annee:", None]), {})

    def test_aucune_facette(self):
        self.assertEqual(self.traduire(None), {})
