"""Tests de la veille sur les nouveautés de l'index central.

Sans base ni serveur de courrier : ce qui est vérifié ici, c'est la règle
d'échéance, la borne d'ancienneté à partir de laquelle une référence est
nouvelle, et la rédaction du message. Ce sont les trois endroits où une erreur
se voit chez le lecteur.

Usage :
    python -m unittest test_veille_index.py
"""

import sys
import types
import unittest
from datetime import date, datetime, timedelta

# Le module ouvre une connexion à la base et parle au service de courrier dès son
# chargement. On substitue ces deux dépendances avant l'import, pour que le test
# porte sur la règle et non sur l'infrastructure.
sys.modules.setdefault("db", types.SimpleNamespace(get_db_connection=lambda: None,
                                                   get_db=lambda: None))

from services import veille_index as V  # noqa: E402


VEILLE = {
    "id": 1, "courriel": "lecteur@exemple.fr", "libelle": "Sobriété énergétique",
    "requete": "sobriété énergétique", "facettes": "langue:fr", "frequence": "hebdomadaire",
    "actif": 1, "jeton": "jeton-de-test", "dernier_envoi": None, "nb_envois": 0,
}

REFERENCE = {
    "id": "abc123", "titre": "Mesurer la sobriété énergétique des campus",
    "auteurs": ["Claire Dubois"], "revue": "Revue française des bibliothèques",
    "annee": 2025, "acces": [{"bouquet_id": 3, "bouquet": "Cairn"}],
}


class TestEcheance(unittest.TestCase):

    def test_veille_jamais_envoyee_est_due_tout_de_suite(self):
        self.assertTrue(V.echue(VEILLE, date(2026, 7, 31)))

    def test_veille_hebdomadaire_due_au_septieme_jour(self):
        v = {**VEILLE, "dernier_envoi": date(2026, 7, 24)}
        self.assertTrue(V.echue(v, date(2026, 7, 31)))

    def test_veille_hebdomadaire_pas_due_avant(self):
        v = {**VEILLE, "dernier_envoi": date(2026, 7, 28)}
        self.assertFalse(V.echue(v, date(2026, 7, 31)))

    def test_veille_mensuelle_attend_trente_jours(self):
        v = {**VEILLE, "frequence": "mensuelle", "dernier_envoi": date(2026, 7, 10)}
        self.assertFalse(V.echue(v, date(2026, 7, 31)))
        self.assertTrue(V.echue(v, date(2026, 8, 9)))

    def test_veille_arretee_n_est_jamais_due(self):
        v = {**VEILLE, "actif": 0}
        self.assertFalse(V.echue(v, date(2026, 7, 31)))

    def test_horodatage_complet_accepte_comme_date(self):
        v = {**VEILLE, "dernier_envoi": datetime(2026, 7, 24, 9, 30)}
        self.assertTrue(V.echue(v, date(2026, 7, 31)))


class TestBorneDeNouveaute(unittest.TestCase):

    def test_depuis_le_dernier_envoi(self):
        v = {**VEILLE, "dernier_envoi": date(2026, 7, 24)}
        self.assertEqual(V.depuis_quand(v, date(2026, 7, 31)), 20260724)

    def test_premiere_execution_remonte_d_une_periode(self):
        # Sans cela, un lecteur qui vient de s'inscrire recevrait un message vide.
        self.assertEqual(V.depuis_quand(VEILLE, date(2026, 7, 31)), 20260724)

    def test_premiere_execution_mensuelle_remonte_de_trente_jours(self):
        v = {**VEILLE, "frequence": "mensuelle"}
        attendu = int((date(2026, 7, 31) - timedelta(days=30)).strftime("%Y%m%d"))
        self.assertEqual(V.depuis_quand(v, date(2026, 7, 31)), attendu)

    def test_la_borne_est_un_entier_comparable(self):
        self.assertIsInstance(V.depuis_quand(VEILLE, date(2026, 1, 5)), int)
        self.assertEqual(V._entier_du_jour(date(2026, 1, 5)), 20260105)


class TestMessage(unittest.TestCase):

    def test_le_titre_de_la_veille_est_repris(self):
        corps = V.corps_du_message(VEILLE, [REFERENCE], "https://bib.exemple.fr")
        self.assertIn("Sobriété énergétique", corps)

    def test_la_reference_est_citee_en_entier(self):
        corps = V.corps_du_message(VEILLE, [REFERENCE], "https://bib.exemple.fr")
        self.assertIn("Mesurer la sobriété énergétique des campus", corps)
        self.assertIn("Claire Dubois", corps)

    def test_l_acces_par_abonnement_est_signale(self):
        corps = V.corps_du_message(VEILLE, [REFERENCE], "")
        self.assertIn("Accessible par nos abonnements", corps)

    def test_le_libre_acces_est_signale_a_defaut(self):
        r = {**REFERENCE, "acces": [], "libre_acces": True}
        self.assertIn("libre accès", V.corps_du_message(VEILLE, [r], ""))

    def test_adresse_perenne_de_chaque_reference(self):
        corps = V.corps_du_message(VEILLE, [REFERENCE], "https://bib.exemple.fr/")
        self.assertIn("https://bib.exemple.fr/articles/abc123", corps)

    def test_le_lien_d_arret_figure_toujours(self):
        avec = V.corps_du_message(VEILLE, [REFERENCE], "https://bib.exemple.fr")
        self.assertIn("/articles/veille/arret/jeton-de-test", avec)
        sans = V.corps_du_message(VEILLE, [REFERENCE], "")
        self.assertIn("jeton-de-test", sans)

    def test_la_nature_de_la_nouveaute_est_expliquee(self):
        # Le lecteur doit comprendre pourquoi un article de 2019 lui arrive.
        corps = V.corps_du_message(VEILLE, [REFERENCE], "")
        self.assertIn("entrées dans notre index", corps)


class TestFrequences(unittest.TestCase):

    def test_seules_deux_cadences_existent(self):
        self.assertEqual(set(V.FREQUENCES), {"hebdomadaire", "mensuelle"})

    def test_un_envoi_reste_borne(self):
        # Un message de deux cents références ne serait pas lu.
        self.assertLessEqual(V.MAX_REFERENCES_PAR_ENVOI, 50)


if __name__ == "__main__":
    unittest.main()
