"""Tests du serveur CAS (helpers purs, sans base ni réseau).

Usage : docker exec quadrisigb-api python -m unittest test_cas
"""
import unittest
from routers.cas_router import (
    gen_ticket, match_service, build_success_xml, build_failure_xml,
    attributs_a_liberer,
)

_SERVICES = [
    {"id": 1, "nom": "Cafeyn", "service_url": "https://cafeyn.example/cas", "actif": 1},
    {"id": 2, "nom": "Arte (inactif)", "service_url": "https://arte.example/", "actif": 0},
    {"id": 3, "nom": "Arte précis", "service_url": "https://arte.example/vod/", "actif": 1},
]


class TestCasHelpers(unittest.TestCase):
    def test_ticket_format(self):
        t = gen_ticket()
        self.assertTrue(t.startswith("ST-"))
        self.assertNotEqual(t, gen_ticket())

    def test_match_prefixe(self):
        s = match_service(_SERVICES, "https://cafeyn.example/cas/login?x=1")
        self.assertEqual(s["id"], 1)

    def test_match_service_inactif_refuse(self):
        # arte.example/ est inactif → la seule correspondance active est /vod/
        self.assertIsNone(match_service(_SERVICES, "https://arte.example/page"))
        self.assertEqual(match_service(_SERVICES, "https://arte.example/vod/film")["id"], 3)

    def test_match_aucun(self):
        self.assertIsNone(match_service(_SERVICES, "https://pirate.example/"))
        self.assertIsNone(match_service(_SERVICES, ""))

    def test_match_prefixe_le_plus_long(self):
        srv = [
            {"id": 10, "service_url": "https://x.fr/", "actif": 1},
            {"id": 11, "service_url": "https://x.fr/app/", "actif": 1},
        ]
        self.assertEqual(match_service(srv, "https://x.fr/app/page")["id"], 11)

    def test_success_xml(self):
        xml = build_success_xml("12345", {"nom": "Hugo & fils", "email": "h@x.fr"})
        self.assertIn("<cas:user>12345</cas:user>", xml)
        self.assertIn("<cas:nom>Hugo &amp; fils</cas:nom>", xml)  # échappement XML
        self.assertIn("<cas:email>h@x.fr</cas:email>", xml)
        self.assertIn("authenticationSuccess", xml)

    def test_success_xml_sans_attributs(self):
        xml = build_success_xml("12345", {})
        self.assertNotIn("<cas:attributes>", xml)
        self.assertIn("<cas:user>12345</cas:user>", xml)

    def test_failure_xml(self):
        xml = build_failure_xml("INVALID_TICKET", "Ticket inconnu")
        self.assertIn("authenticationFailure code='INVALID_TICKET'", xml)

    def test_liberation_attributs_selon_flags(self):
        u = {"nom": "Curie", "prenom": "Marie", "email": "m@x.fr",
             "categorie": "Adulte", "ville": "Villebourg"}
        # tout sauf ville
        srv = {"attr_nom": 1, "attr_email": 1, "attr_categorie": 1, "attr_ville": 0}
        a = attributs_a_liberer(srv, u)
        self.assertEqual(a, {"nom": "Curie", "prenom": "Marie",
                             "email": "m@x.fr", "categorie": "Adulte"})
        # moindre divulgation : seulement la catégorie
        srv2 = {"attr_nom": 0, "attr_email": 0, "attr_categorie": 1, "attr_ville": 0}
        self.assertEqual(attributs_a_liberer(srv2, u), {"categorie": "Adulte"})


if __name__ == "__main__":
    unittest.main()
