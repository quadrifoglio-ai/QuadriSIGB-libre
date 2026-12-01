"""Tests unitaires pour les fonctions auxiliaires du router OIDC.

Ces tests ne nécessitent pas de connexion à un IdP réel — ils valident le
comportement local des helpers : extraction des claims, génération PKCE,
résolution du mapping de rôles. Pour un test bout en bout contre un tenant
OneLogin developer free, voir docs/oidc-test-onelogin.md.

Usage : depuis le container API,
    docker exec quadrisigb-api python -m unittest test_oidc.py
"""

import base64
import hashlib
import json
import unittest
from unittest.mock import MagicMock

from routers.oidc_router import (
    _extract_claim_values,
    _make_pkce,
    _resolve_role_from_mappings,
    _b64url,
)


class TestPkce(unittest.TestCase):
    def test_make_pkce_returns_valid_pair(self):
        verifier, challenge = _make_pkce()
        # Verifier : 43 chars (32 bytes encoded), URL-safe base64
        self.assertEqual(len(verifier), 43)
        self.assertNotIn("=", verifier)
        # Challenge = SHA256(verifier) en URL-safe base64
        expected = base64.urlsafe_b64encode(
            hashlib.sha256(verifier.encode()).digest()
        ).rstrip(b"=").decode()
        self.assertEqual(challenge, expected)

    def test_make_pkce_random(self):
        v1, _ = _make_pkce()
        v2, _ = _make_pkce()
        self.assertNotEqual(v1, v2)

    def test_b64url_no_padding(self):
        self.assertNotIn("=", _b64url(b"\x00\x01\x02"))


class TestExtractClaimValues(unittest.TestCase):
    def test_string_claim(self):
        self.assertEqual(_extract_claim_values({"groups": "admin"}, "groups"),
                         ["admin"])

    def test_list_claim(self):
        self.assertEqual(_extract_claim_values({"groups": ["a", "b"]}, "groups"),
                         ["a", "b"])

    def test_list_claim_with_none_values(self):
        self.assertEqual(_extract_claim_values({"g": ["a", None, "b"]}, "g"),
                         ["a", "b"])

    def test_missing_claim(self):
        self.assertEqual(_extract_claim_values({"other": "x"}, "groups"), [])

    def test_nested_claim(self):
        self.assertEqual(
            _extract_claim_values({"department": {"code": "BU"}}, "department.code"),
            ["BU"]
        )

    def test_nested_missing(self):
        self.assertEqual(
            _extract_claim_values({"department": {"name": "x"}}, "department.code"),
            []
        )

    def test_numeric_claim_coerced_to_string(self):
        self.assertEqual(_extract_claim_values({"id": 42}, "id"), ["42"])


class TestResolveRoleFromMappings(unittest.TestCase):
    """Mock du curseur DB pour valider la logique sans MySQL."""

    def _mock_conn(self, rows):
        cur = MagicMock()
        cur.fetchone.return_value = rows[0] if rows else None
        cur.execute.return_value = None
        cur.close.return_value = None
        conn = MagicMock()
        conn.cursor.return_value = cur
        return conn, cur

    def test_no_claim_values_returns_default(self):
        conn, _ = self._mock_conn([])
        role, perms = _resolve_role_from_mappings(conn, [], "user")
        self.assertEqual(role, "user")
        self.assertIn("catalogage", perms)
        self.assertTrue(perms["catalogage"])

    def test_match_returns_mapping(self):
        conn, _ = self._mock_conn([
            {"qsigb_role": "admin_general",
             "permissions_json": json.dumps({"all": True})}
        ])
        role, perms = _resolve_role_from_mappings(conn, ["QuadriSIGB Admin"], "user")
        self.assertEqual(role, "admin_general")
        self.assertEqual(perms, {"all": True})

    def test_match_with_dict_permissions(self):
        conn, _ = self._mock_conn([
            {"qsigb_role": "agent",
             "permissions_json": {"catalogage": True}}
        ])
        role, perms = _resolve_role_from_mappings(conn, ["agent"], "user")
        self.assertEqual(role, "agent")
        self.assertEqual(perms, {"catalogage": True})

    def test_invalid_json_falls_back_to_empty_dict(self):
        conn, _ = self._mock_conn([
            {"qsigb_role": "agent", "permissions_json": "{not json"}
        ])
        role, perms = _resolve_role_from_mappings(conn, ["agent"], "user")
        self.assertEqual(role, "agent")
        self.assertEqual(perms, {})

    def test_no_mapping_falls_back_to_default(self):
        conn, _ = self._mock_conn([])
        role, perms = _resolve_role_from_mappings(conn,
                                                   ["unknown_group"], "user")
        self.assertEqual(role, "user")
        # Permissions par défaut sur les modules de base
        self.assertEqual(set(perms.keys()), {"catalogage", "circulation", "usagers"})


if __name__ == "__main__":
    unittest.main()
