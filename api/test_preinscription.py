"""Tests du router de pré-inscription en ligne (sans base réelle).

Couvre le gating par paramètre, le honeypot anti-spam et la validation du nom.
Usage : docker exec quadrisigb-api python -m unittest test_preinscription.py
"""
import unittest
from fastapi import HTTPException

from routers import preinscription_router as P


class FakeCursor:
    def __init__(self, param_value):
        self._pv = param_value
        self.lastrowid = 42
        self._inserts = 0

    def execute(self, sql, params=None):
        if sql.strip().upper().startswith("INSERT"):
            self._inserts += 1

    def fetchone(self):
        return (self._pv,)

    def close(self):
        pass


class FakeConn:
    def __init__(self, param_value):
        self.cur = FakeCursor(param_value)
        self.commits = 0

    def cursor(self):
        return self.cur

    def commit(self):
        self.commits += 1


def _body(**over):
    base = dict(nom="Durand", prenom="Marie", website=None)
    base.update(over)
    return P.PreinscriptionIn(**base)


class TestPreinscriptionPublic(unittest.TestCase):
    def test_inactif_refuse(self):
        conn = FakeConn("0")
        with self.assertRaises(HTTPException) as ctx:
            P.creer_preinscription(_body(), conn)
        self.assertEqual(ctx.exception.status_code, 403)

    def test_honeypot_silencieux(self):
        conn = FakeConn("1")
        r = P.creer_preinscription(_body(website="http://spam.example"), conn)
        self.assertEqual(r, {"ok": True})
        self.assertEqual(conn.cur._inserts, 0)  # rien inséré

    def test_nom_obligatoire(self):
        conn = FakeConn("1")
        with self.assertRaises(HTTPException) as ctx:
            P.creer_preinscription(_body(nom="   "), conn)
        self.assertEqual(ctx.exception.status_code, 400)

    def test_creation_ok(self):
        conn = FakeConn("1")
        r = P.creer_preinscription(_body(), conn)
        self.assertTrue(r["ok"])
        self.assertEqual(r["id"], 42)
        self.assertEqual(conn.cur._inserts, 1)


if __name__ == "__main__":
    unittest.main()
