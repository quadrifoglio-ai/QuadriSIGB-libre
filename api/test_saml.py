"""Tests unitaires des helpers du SP SAML (sans IdP réel).

Valident la construction des settings OneLogin à partir des paramètres stockés,
et la mécanique anti-rejeu des AuthnRequest (table saml_auth_requests) via une
connexion factice — aucune base ni IdP requis.

Usage : depuis le container API,
    docker exec quadrisigb-api python -m unittest test_saml.py
"""
import unittest

from routers.saml_router import _build_settings, _store_request_id, _consume_request_id


class TestBuildSettings(unittest.TestCase):
    def _params(self, **over):
        p = {
            "saml_sp_entity_id": "https://sigb.ex/api/auth/saml/metadata",
            "saml_acs_url": "https://sigb.ex/api/auth/saml/acs",
            "saml_idp_entity_id": "https://idp.ville.fr/idp",
            "saml_idp_sso_url": "https://idp.ville.fr/sso",
            "saml_idp_x509cert": "MIIB...",
        }
        p.update(over)
        return p

    def test_wiring_sp_idp(self):
        s = _build_settings(self._params())
        self.assertEqual(s["sp"]["entityId"], "https://sigb.ex/api/auth/saml/metadata")
        self.assertEqual(s["sp"]["assertionConsumerService"]["url"], "https://sigb.ex/api/auth/saml/acs")
        self.assertEqual(s["idp"]["entityId"], "https://idp.ville.fr/idp")
        self.assertEqual(s["idp"]["singleSignOnService"]["url"], "https://idp.ville.fr/sso")
        self.assertEqual(s["idp"]["x509cert"], "MIIB...")

    def test_assertions_always_signed(self):
        s = _build_settings(self._params())
        self.assertTrue(s["security"]["wantAssertionsSigned"])
        self.assertTrue(s["strict"])

    def test_authn_signed_only_with_sp_keypair(self):
        # sans clé SP → pas de signature des requêtes
        self.assertFalse(_build_settings(self._params())["security"]["authnRequestsSigned"])
        # avec cert + clé SP → signature activée
        s = _build_settings(self._params(saml_sp_x509cert="CERT", saml_sp_private_key="KEY"))
        self.assertTrue(s["security"]["authnRequestsSigned"])

    def test_sha256_algorithms(self):
        s = _build_settings(self._params())
        self.assertIn("sha256", s["security"]["signatureAlgorithm"])
        self.assertIn("sha256", s["security"]["digestAlgorithm"])


# ── Connexion factice pour la table anti-rejeu ────────────────────────────────

class FakeCursor:
    def __init__(self, store):
        self.store = store
        self._res = None

    def execute(self, sql, params=()):
        s = " ".join(sql.split()).upper()
        if s.startswith("CREATE TABLE"):
            self._res = None
        elif s.startswith("DELETE FROM SAML_AUTH_REQUESTS WHERE REQUEST_ID="):
            self.store.pop(params[0], None)
            self._res = None
        elif s.startswith("DELETE FROM SAML_AUTH_REQUESTS WHERE CREATED_AT"):
            self._res = None  # purge TTL : no-op en test
        elif s.startswith("INSERT INTO SAML_AUTH_REQUESTS"):
            self.store[params[0]] = True
            self._res = None
        elif s.startswith("SELECT 1 FROM SAML_AUTH_REQUESTS"):
            self._res = (1,) if self.store.get(params[0]) else None
        else:
            self._res = None

    def fetchone(self):
        return self._res

    def close(self):
        pass


class FakeConn:
    def __init__(self):
        self.store = {}

    def cursor(self):
        return FakeCursor(self.store)

    def commit(self):
        pass


class TestAntiReplay(unittest.TestCase):
    def test_store_then_consume_once(self):
        conn = FakeConn()
        _store_request_id(conn, "_req123")
        self.assertTrue(_consume_request_id(conn, "_req123"))   # 1er usage : valide
        self.assertFalse(_consume_request_id(conn, "_req123"))  # rejeu : refusé

    def test_unknown_request_rejected(self):
        conn = FakeConn()
        self.assertFalse(_consume_request_id(conn, "_inconnu"))

    def test_empty_request_rejected(self):
        conn = FakeConn()
        self.assertFalse(_consume_request_id(conn, ""))


if __name__ == "__main__":
    unittest.main()
