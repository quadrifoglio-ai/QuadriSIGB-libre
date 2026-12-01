"""Habillage HTML des courriels de notification (sans base).

Vérifie la lecture de la charte depuis les paramètres de personnalisation, la
transposition du corps saisi en texte, l'échappement, et surtout la structure du
message : version texte d'abord, version HTML ensuite, pour que le repli en
texte simple reste garanti.

Usage : docker exec quadrisigb-api python -m unittest test_courriel_html
"""
import inspect
import unittest

from services import courriel_html as H


class FakeCursor:
    def __init__(self, lignes):
        self._lignes = lignes
        self._resultat = []

    def execute(self, sql, params=None):
        assert "parametres_globaux" in sql, sql
        demandees = set(params or [])
        self._resultat = [(c, v) for c, v in self._lignes if c in demandees]

    def fetchall(self):
        return self._resultat

    def close(self):
        pass


class FakeConn:
    def __init__(self, valeurs: dict):
        self._lignes = list(valeurs.items())

    def cursor(self, dictionary=False):
        return FakeCursor(self._lignes)


CHARTE_TYPE = {
    "nom_bibliotheque": "Bibliothèque universitaire",
    "logo_url": "https://exemple.test/logo.png",
    "couleur_primaire": "#123456",
    "url_publique": "https://catalogue.exemple.test",
}


class TestCharte(unittest.TestCase):
    def test_lecture_des_parametres_de_personnalisation(self):
        charte = H.lire_charte(FakeConn(CHARTE_TYPE))
        self.assertTrue(charte["actif"])
        self.assertEqual(charte["nom"], "Bibliothèque universitaire")
        self.assertEqual(charte["couleur"], "#123456")
        # Sans couleur d'accent renseignée, la couleur primaire fait office.
        self.assertEqual(charte["couleur_accent"], "#123456")

    def test_couleur_par_defaut_si_absente(self):
        charte = H.lire_charte(FakeConn({"nom_bibliotheque": "Médiathèque"}))
        self.assertEqual(charte["couleur"], H.COULEUR_PAR_DEFAUT)

    def test_interrupteur_eteint(self):
        charte = H.lire_charte(FakeConn({**CHARTE_TYPE, "courriel_habillage_html": "false"}))
        self.assertFalse(charte["actif"])

    def test_base_illisible_ne_bloque_pas(self):
        class ConnCassee:
            def cursor(self, dictionary=False):
                raise RuntimeError("base indisponible")
        self.assertFalse(H.lire_charte(ConnCassee())["actif"])

    def test_cache_relu_apres_vidage(self):
        H.vider_cache()
        premiere = H.charte_courante(FakeConn(CHARTE_TYPE))
        self.assertEqual(premiere["nom"], "Bibliothèque universitaire")
        # Sans vidage, la charte reste celle du premier appel.
        self.assertEqual(H.charte_courante(FakeConn({"nom_bibliotheque": "Autre"}))["nom"],
                         "Bibliothèque universitaire")
        H.vider_cache()
        self.assertEqual(H.charte_courante(FakeConn({"nom_bibliotheque": "Autre"}))["nom"], "Autre")
        H.vider_cache()


class TestCorps(unittest.TestCase):
    def test_paragraphes_et_liste(self):
        html = H.corps_en_html("Bonjour Camille,\n\n- Premier document\n- Second document\n\nCordialement")
        self.assertEqual(html.count("<p "), 2)
        self.assertEqual(html.count("<li "), 2)
        self.assertIn("Premier document", html)

    def test_lignes_consecutives_dans_un_meme_paragraphe(self):
        html = H.corps_en_html("Première ligne\nSeconde ligne")
        self.assertEqual(html.count("<p "), 1)
        self.assertIn("<br>", html)

    def test_le_texte_du_modele_est_echappe(self):
        html = H.corps_en_html("Alerte <script>alert(1)</script> & fin")
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("&amp;", html)

    def test_adresse_rendue_cliquable(self):
        html = H.corps_en_html("Voir https://catalogue.exemple.test/compte")
        self.assertIn('<a href="https://catalogue.exemple.test/compte"', html)


class TestHabillage(unittest.TestCase):
    def test_entete_au_logo_et_pied_de_page(self):
        charte = H.lire_charte(FakeConn(CHARTE_TYPE))
        html = H.habiller("Documents en retard", "Bonjour", charte)
        self.assertIn("https://exemple.test/logo.png", html)
        self.assertIn("Bibliothèque universitaire", html)
        self.assertIn("https://catalogue.exemple.test", html)
        self.assertIn("#123456", html)
        self.assertTrue(html.startswith("<!DOCTYPE html>"))

    def test_nom_en_entete_sans_logo(self):
        charte = H.lire_charte(FakeConn({"nom_bibliotheque": "Médiathèque du centre"}))
        html = H.habiller("Objet", "Corps", charte)
        self.assertIn("Médiathèque du centre", html)
        self.assertNotIn("<img", html)

    def test_sujet_echappe_dans_le_titre(self):
        charte = H.lire_charte(FakeConn(CHARTE_TYPE))
        html = H.habiller("Retard <b>urgent</b>", "Corps", charte)
        self.assertNotIn("<title>Retard <b>", html)
        self.assertIn("&lt;b&gt;", html)


class TestMessage(unittest.TestCase):
    """La structure du message conditionne le repli en texte simple."""

    def test_texte_avant_html(self):
        source = inspect.getsource(__import__("services.notification_service",
                                              fromlist=["send_email"]).send_email)
        position_texte = source.index('MIMEText(body, "plain"')
        position_html = source.index('MIMEText(html_body, "html"')
        self.assertLess(position_texte, position_html,
                        "La partie texte doit précéder la partie HTML")
        self.assertIn('MIMEMultipart("alternative")', source)

    def test_habillage_desactivable_par_appel(self):
        from services.notification_service import send_email
        self.assertIn("habiller", inspect.signature(send_email).parameters)

    def test_messages_techniques_non_habilles(self):
        for module, fonction in (("services.mfa_service", None), ("services.siem_service", None)):
            source = inspect.getsource(__import__(module, fromlist=["x"]))
            self.assertIn("habiller=False", source, module)


if __name__ == "__main__":
    unittest.main()
