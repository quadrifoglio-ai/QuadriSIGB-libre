"""Tests du serveur de contexte applicatif et de l'agent conversationnel.

Sans base ni modèle. Deux garanties sont vérifiées : le serveur n'expose aucune
donnée nominative, et l'agent ne répond jamais sans source.

Usage :
    python -m unittest test_mcp_agent.py
"""

import unittest

from services import agent_documentaire as A
from services import mcp as M


def executeur_bidon(nom, arguments):
    return M.resultat_outil([M.texte(f"appel {nom} avec {sorted(arguments)}")])


class TestProtocole(unittest.TestCase):

    def test_initialisation_annonce_le_serveur(self):
        r = M.traiter({"jsonrpc": "2.0", "id": 1, "method": "initialize"}, executeur_bidon)
        self.assertEqual(r["result"]["serverInfo"]["name"], "quadrisigb")
        self.assertIn("protocolVersion", r["result"])

    def test_la_decouverte_liste_les_outils(self):
        r = M.traiter({"id": 2, "method": "tools/list"}, executeur_bidon)
        noms = {o["name"] for o in r["result"]["tools"]}
        self.assertIn("rechercher_catalogue", noms)
        self.assertIn("rechercher_articles", noms)

    def test_chaque_outil_declare_son_schema(self):
        for outil in M.OUTILS:
            self.assertIn("description", outil)
            self.assertEqual(outil["inputSchema"]["type"], "object")

    def test_un_outil_s_appelle(self):
        r = M.traiter({"id": 3, "method": "tools/call",
                       "params": {"name": "rechercher_catalogue",
                                  "arguments": {"requete": "sociologie"}}}, executeur_bidon)
        self.assertFalse(r["result"]["isError"])
        self.assertIn("rechercher_catalogue", r["result"]["content"][0]["text"])

    def test_aucune_donnee_nominative_n_est_exposee(self):
        r = M.traiter({"id": 4, "method": "tools/call",
                       "params": {"name": "compte_lecteur", "arguments": {}}}, executeur_bidon)
        self.assertTrue(r["result"]["isError"])
        self.assertIn("nominative", r["result"]["content"][0]["text"])

    def test_outil_inconnu_refuse(self):
        r = M.traiter({"id": 5, "method": "tools/call",
                       "params": {"name": "effacer_la_base", "arguments": {}}}, executeur_bidon)
        self.assertIn("error", r)

    def test_un_outil_qui_echoue_le_dit_sans_couper_le_transport(self):
        def executeur_qui_casse(nom, arguments):
            raise RuntimeError("moteur indisponible")
        r = M.traiter({"id": 6, "method": "tools/call",
                       "params": {"name": "notice", "arguments": {"identifiant": 1}}},
                      executeur_qui_casse)
        self.assertTrue(r["result"]["isError"])
        self.assertIn("moteur indisponible", r["result"]["content"][0]["text"])

    def test_methode_inconnue(self):
        r = M.traiter({"id": 7, "method": "danser"}, executeur_bidon)
        self.assertEqual(r["error"]["code"], -32601)

    def test_une_notification_ne_recoit_pas_de_reponse(self):
        self.assertIsNone(M.traiter({"method": "notifications/initialized"}, executeur_bidon))


class TestLectureDeLaQuestion(unittest.TestCase):

    def test_langue_francaise(self):
        self.assertEqual(A.langue_de("Quels livres avez-vous sur la sociologie ?"), "fr")

    def test_langue_anglaise(self):
        self.assertEqual(A.langue_de("Do you have books on sociology in the library?"), "en")

    def test_intention_document(self):
        self.assertEqual(A.intention("Je cherche un livre de Bourdieu"), "document")

    def test_intention_article(self):
        self.assertEqual(A.intention("Trouvez-moi des articles de revue sur les inégalités"),
                         "article")

    def test_intention_pratique(self):
        self.assertEqual(A.intention("Quels sont les horaires d'ouverture ?"), "pratique")

    def test_intention_ressource(self):
        self.assertEqual(A.intention("Avez-vous une base de données en droit ?"), "ressource")

    def test_intention_par_defaut(self):
        self.assertEqual(A.intention("Bourdieu 1979"), "document")

    def test_les_mots_grammaticaux_sont_retires(self):
        self.assertEqual(A.termes("Je cherche des livres sur la sociologie du travail"),
                         "livres sociologie travail")

    def test_une_question_sans_mot_utile_reste_interrogeable(self):
        self.assertTrue(A.termes("le la des"))


class TestReponse(unittest.TestCase):

    SOURCES = [
        {"titre": "La Distinction", "auteur": "Bourdieu, Pierre", "annee": 1979,
         "extrait": "Critique sociale du jugement.", "disponibilite": "Disponible, campus centre"},
        {"titre": "Les Héritiers", "auteur": "Bourdieu, Pierre", "annee": 1964},
    ]

    def test_la_reponse_enumere_les_sources(self):
        r = A.composer_reponse("Bourdieu ?", self.SOURCES)
        self.assertIn("La Distinction", r["reponse"])
        self.assertIn("Les Héritiers", r["reponse"])
        self.assertFalse(r["abstention"])

    def test_sans_source_l_agent_s_abstient(self):
        r = A.composer_reponse("Traité de licorne appliquée", [])
        self.assertTrue(r["abstention"])
        self.assertIn("prêt entre bibliothèques", r["reponse"])
        self.assertEqual(r["sources"], [])

    def test_l_abstention_existe_aussi_en_anglais(self):
        r = A.composer_reponse("Unicorn studies", [], langue="en")
        self.assertIn("interlibrary loan", r["reponse"])

    def test_la_reponse_est_bornee_a_cinq_sources(self):
        r = A.composer_reponse("x", [{"titre": f"T{i}"} for i in range(12)])
        self.assertEqual(len(r["sources"]), 5)


class TestModeleDeLangue(unittest.TestCase):

    def test_l_invite_interdit_d_ajouter_des_references(self):
        invite = A.invite_du_modele("Bourdieu ?", TestReponse.SOURCES)
        self.assertIn("EXCLUSIVEMENT", invite)
        self.assertIn("[1]", invite)
        self.assertIn("La Distinction", invite)

    def test_l_invite_anglaise(self):
        self.assertIn("ONLY", A.invite_du_modele("q", [], langue="en"))

    def test_une_reponse_sans_citation_est_ecartee(self):
        # Elle a toutes les chances d'avoir été composée de mémoire par le modèle.
        self.assertFalse(A.reponse_du_modele_valide(
            "La bibliothèque possède plusieurs ouvrages de cet auteur.", TestReponse.SOURCES))

    def test_une_reponse_citant_les_extraits_est_retenue(self):
        self.assertTrue(A.reponse_du_modele_valide(
            "La Distinction [1] traite de la critique sociale du jugement.",
            TestReponse.SOURCES))

    def test_une_citation_hors_bornes_est_ecartee(self):
        self.assertFalse(A.reponse_du_modele_valide("Voir [9].", TestReponse.SOURCES))

    def test_une_reponse_vide_est_ecartee(self):
        self.assertFalse(A.reponse_du_modele_valide("   ", TestReponse.SOURCES))


if __name__ == "__main__":
    unittest.main()
