"""Tests du cycle TOTP (fonctions pures, sans base ni réseau).

Usage : docker exec quadrisigb-api python -m unittest test_totp
"""
import time
import unittest

import pyotp

from services import totp_service as t


class TestCycleTotp(unittest.TestCase):
    def test_secret_base32_unique(self):
        s1, s2 = t.nouveau_secret(), t.nouveau_secret()
        self.assertNotEqual(s1, s2)
        # base32 : longueur standard 32, alphabet A-Z2-7
        self.assertTrue(all(c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567" for c in s1))

    def test_uri_provisioning(self):
        secret = t.nouveau_secret()
        uri = t.uri_provisioning(secret, "jdupont")
        self.assertTrue(uri.startswith("otpauth://totp/"))
        self.assertIn("issuer=QuadriSIGB", uri)
        self.assertIn("jdupont", uri)

    def test_code_pyotp_valide_par_ma_fonction(self):
        # Cœur de l'exigence : un code calculé par pyotp est accepté par notre
        # fonction de vérification, et renvoie le pas de temps courant.
        secret = t.nouveau_secret()
        code = pyotp.TOTP(secret, interval=t.INTERVAL).now()
        pas = t.verifier_code(secret, code)
        self.assertIsNotNone(pas)
        self.assertEqual(pas, int(time.time()) // t.INTERVAL)

    def test_code_faux_refuse(self):
        secret = t.nouveau_secret()
        self.assertIsNone(t.verifier_code(secret, "000000"))
        self.assertIsNone(t.verifier_code(secret, "abcdef"))
        self.assertIsNone(t.verifier_code(secret, ""))

    def test_fenetre_tolerance(self):
        # Un code du pas précédent (±1) reste accepté (dérive d'horloge).
        secret = t.nouveau_secret()
        totp = pyotp.TOTP(secret, interval=t.INTERVAL)
        pas_prec = (int(time.time()) // t.INTERVAL) - 1
        code_prec = totp.at(pas_prec * t.INTERVAL)
        self.assertEqual(t.verifier_code(secret, code_prec), pas_prec)

    def test_anti_rejeu(self):
        # Un pas déjà consommé (dernier_pas) est refusé même si le code est
        # encore dans sa fenêtre de validité.
        secret = t.nouveau_secret()
        code = pyotp.TOTP(secret, interval=t.INTERVAL).now()
        pas = t.verifier_code(secret, code)
        self.assertIsNotNone(pas)
        # Rejeu du même code avec dernier_pas = pas -> refus.
        self.assertIsNone(t.verifier_code(secret, code, dernier_pas=pas))

    def test_codes_secours_format_et_hash(self):
        c = t._format_code_secours()
        # Format XXXXX-XXXXX, base32 sans caractères ambigus.
        self.assertRegex(c, r"^[A-Z2-7]{5}-[A-Z2-7]{5}$")
        # Le hash est insensible au tiret/casse/espaces (normalisation).
        self.assertEqual(t._hash_secours(c), t._hash_secours(c.lower().replace("-", " ")))
        # Codes distincts -> hash distincts.
        self.assertNotEqual(t._hash_secours("AAAAA-BBBBB"), t._hash_secours("AAAAA-BBBBC"))


if __name__ == "__main__":
    unittest.main()
