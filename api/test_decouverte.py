"""Tests de la recherche unique sur le catalogue local et l'index central.

Sans réseau ni base : les fonctions vérifiées ici sont celles qui traduisent les
facettes communes d'un fonds à l'autre et qui additionnent leurs compteurs. Ce
sont elles qui décident si cocher « Français » vide un volet ou non.

Usage :
    python -m unittest test_decouverte.py
"""

import unittest

from services import decouverte as D


class TestCodesDeLangue(unittest.TestCase):
    """Le catalogue écrit « fre », les métadonnées savantes écrivent « fr »."""

    def test_deux_lettres_vers_le_catalogue(self):
        self.assertEqual(D.langue_catalogue("fr"), "fre")
        self.assertEqual(D.langue_catalogue("en"), "eng")

    def test_trois_lettres_vers_l_index(self):
        self.assertEqual(D.langue_index("fre"), "fr")
        self.assertEqual(D.langue_index("ger"), "de")

    def test_code_deja_dans_la_bonne_forme(self):
        self.assertEqual(D.langue_catalogue("fre"), "fre")
        self.assertEqual(D.langue_index("fr"), "fr")

    def test_langue_inconnue_laissee_telle_quelle(self):
        # Plutôt qu'une correspondance inventée, qui viderait un volet.
        self.assertEqual(D.langue_catalogue("xyz"), "xyz")
        self.assertEqual(D.langue_index("xyz"), "xyz")

    def test_casse_et_espaces_sans_effet(self):
        self.assertEqual(D.langue_catalogue("  FR "), "fre")


class TestFiltreDuCatalogue(unittest.TestCase):

    def test_sans_facette_seules_les_notices_valides(self):
        self.assertEqual(D.filtre_catalogue(None, None), 'statut = "valide"')

    def test_deux_annees_sont_une_alternative(self):
        f = D.filtre_catalogue(["2024", "2025"], None)
        self.assertIn('(date_pub = "2024" OR date_pub = "2025")', f)
        self.assertIn('statut = "valide"', f)

    def test_la_langue_est_traduite_avant_le_filtre(self):
        self.assertIn('langue = "fre"', D.filtre_catalogue(None, ["fr"]))

    def test_deux_axes_se_croisent(self):
        f = D.filtre_catalogue(["2024"], ["en"])
        self.assertIn(" AND ", f)
        self.assertIn('date_pub = "2024"', f)
        self.assertIn('langue = "eng"', f)

    def test_guillemet_dans_une_valeur_est_neutralise(self):
        self.assertNotIn('""', D.filtre_catalogue(['20"24'], None))


class TestFusionDesFacettes(unittest.TestCase):

    def test_les_compteurs_des_deux_fonds_s_additionnent(self):
        fusion = D.fusionner_facettes({"annee": {"2024": 3}}, {"annee": {"2024": 7}})
        self.assertEqual(fusion["annee"]["2024"], 10)

    def test_les_langues_sont_ramenees_au_meme_code(self):
        fusion = D.fusionner_facettes({"langue": {"fre": 4}}, {"langue": {"fr": 6}})
        self.assertEqual(fusion["langue"], {"fr": 10})

    def test_valeur_presente_d_un_seul_cote_conservee(self):
        fusion = D.fusionner_facettes({"annee": {"1998": 2}}, {"annee": {"2024": 5}})
        self.assertEqual(fusion["annee"], {"2024": 5, "1998": 2})

    def test_ordre_par_effectif_decroissant(self):
        fusion = D.fusionner_facettes({"annee": {"2020": 1, "2021": 9}}, {})
        self.assertEqual(list(fusion["annee"]), ["2021", "2020"])

    def test_facettes_absentes_ne_font_pas_echouer(self):
        fusion = D.fusionner_facettes(None, None)
        self.assertEqual(fusion, {"annee": {}, "langue": {}})

    def test_liste_bornee_a_vingt_valeurs(self):
        beaucoup = {str(1900 + i): i for i in range(60)}
        fusion = D.fusionner_facettes({"annee": beaucoup}, {})
        self.assertEqual(len(fusion["annee"]), 20)


class TestPortee(unittest.TestCase):
    """La portée décide quels fonds sont interrogés, sans jamais en inventer un."""

    def setUp(self):
        self.appels = []

        def faux_catalogue(requete, **kw):
            self.appels.append(("catalogue", requete, kw))
            return {"total": 2, "resultats": [{"id": 1}], "facettes": {"annee": {"2024": 2}},
                    "indisponible": False}

        def faux_index(requete, **kw):
            self.appels.append(("index", requete, kw))
            return {"total": 5, "resultats": [{"id": "abc"}], "facettes": {"annee": {"2024": 5}}}

        self._catalogue, self._index = D.chercher_catalogue, D.chercher_index
        D.chercher_catalogue = faux_catalogue
        D.chercher_index = faux_index

    def tearDown(self):
        D.chercher_catalogue, D.chercher_index = self._catalogue, self._index

    def test_portee_tout_interroge_les_deux(self):
        r = D.rechercher("numérique")
        self.assertEqual([a[0] for a in self.appels], ["catalogue", "index"])
        self.assertEqual(r["catalogue"]["total"], 2)
        self.assertEqual(r["index"]["total"], 5)
        self.assertEqual(r["facettes_communes"]["annee"]["2024"], 7)

    def test_portee_index_n_interroge_pas_le_catalogue(self):
        r = D.rechercher("numérique", portee="index")
        self.assertEqual([a[0] for a in self.appels], ["index"])
        self.assertEqual(r["catalogue"]["total"], 0)

    def test_portee_catalogue_n_interroge_pas_l_index(self):
        r = D.rechercher("numérique", portee="catalogue")
        self.assertEqual([a[0] for a in self.appels], ["catalogue"])
        self.assertEqual(r["index"]["total"], 0)

    def test_les_facettes_communes_partent_vers_les_deux_fonds(self):
        D.rechercher("numérique", annees=["2024"], langues=["fr"])
        _, _, kw_catalogue = self.appels[0]
        _, _, kw_index = self.appels[1]
        self.assertEqual(kw_catalogue["annees"], ["2024"])
        self.assertEqual(kw_catalogue["langues"], ["fr"])
        self.assertEqual(kw_index["filtres"]["annee"], [2024])
        self.assertEqual(kw_index["filtres"]["langue"], ["fr"])

    def test_facette_propre_a_l_index_ne_va_pas_au_catalogue(self):
        D.rechercher("x", facettes_index={"revue": ["Nature"]})
        _, _, kw_index = self.appels[1]
        self.assertEqual(kw_index["filtres"]["revue"], ["Nature"])

    def test_valeur_vide_ignoree(self):
        D.rechercher("x", annees=["", "  "], langues=[""])
        _, _, kw_catalogue = self.appels[0]
        self.assertEqual(kw_catalogue["annees"], [])


class TestPanneDuCatalogue(unittest.TestCase):
    """Une panne du moteur du catalogue ne doit pas emporter la recherche entière."""

    def setUp(self):
        self._index = D.search_sync.get_index

        def index_en_panne():
            raise RuntimeError("connexion refusée")

        D.search_sync.get_index = index_en_panne

    def tearDown(self):
        D.search_sync.get_index = self._index

    def test_le_volet_est_signale_indisponible(self):
        r = D.chercher_catalogue("numérique")
        self.assertTrue(r["indisponible"])
        self.assertEqual(r["total"], 0)
        self.assertIn("indisponible", r["message"])


if __name__ == "__main__":
    unittest.main()
