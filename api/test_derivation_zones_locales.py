"""La dérivation sur une notice existante ne doit pas emporter les zones locales.

Le catalogueur de l'UPEC dérive tous les jours depuis le catalogue collectif sur
des notices déjà présentes. Avant ce test, la route remplaçait toutes les zones
par celles de la source : la 391, les 92X et la 940 disparaissaient, alors que le
circuit nocturne et l'import de fichiers les préservent.
"""
import unittest
from services.sudoc import fusionner


class DerivationSurNoticeExistante(unittest.TestCase):
    LOCALE = [
        {"code": "200", "sous_zones": [{"code": "a", "valeur": "Titre local"}]},
        {"code": "391", "sous_zones": [{"code": "a", "valeur": "cote maison"}]},
        {"code": "926", "sous_zones": [{"code": "a", "valeur": "note interne"}]},
        {"code": "940", "sous_zones": [{"code": "a", "valeur": "fonds"}]},
    ]
    RESEAU = [
        {"code": "200", "sous_zones": [{"code": "a", "valeur": "Titre du réseau"}]},
        {"code": "700", "sous_zones": [{"code": "a", "valeur": "Auteur"}]},
        {"code": "391", "sous_zones": [{"code": "a", "valeur": "cote d'un autre"}]},
    ]

    def setUp(self):
        self.fusion = fusionner(self.LOCALE, self.RESEAU, "391,92X,940")
        self.zones = {z["code"]: z for z in self.fusion["zones"]}

    def test_les_zones_locales_declarees_survivent(self):
        for code in ("391", "926", "940"):
            self.assertIn(code, self.zones, f"la zone {code} a été perdue")

    def test_la_valeur_locale_prime_sur_celle_du_reseau(self):
        self.assertEqual(self.zones["391"]["sous_zones"][0]["valeur"], "cote maison")

    def test_les_zones_non_protegees_viennent_du_reseau(self):
        self.assertEqual(self.zones["200"]["sous_zones"][0]["valeur"], "Titre du réseau")
        self.assertIn("700", self.zones)

    def test_le_compte_rendu_nomme_ce_qui_a_ete_preserve(self):
        self.assertEqual(self.fusion["conservees"], ["391", "926", "940"])
        self.assertEqual(self.fusion["ecartees"], ["391"])


if __name__ == "__main__":
    unittest.main()
