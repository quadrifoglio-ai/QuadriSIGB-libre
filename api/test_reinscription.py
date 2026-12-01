"""Réinscription en ligne jouée par l'API : statut, demande, doublon, validation et rejet par un agent.

Le banc crée son lecteur, préfixé BANC-REIN, et le retire à la fin avec ses demandes.
Usage : python -m unittest test_reinscription
"""
import datetime as dt
import os
import unittest

import bcrypt
from fastapi.testclient import TestClient

from auth import create_token
from db import pool
from main import app
from services import rate_limit

ADMIN = {"Authorization": "Bearer " + create_token(
    {"sub": "1", "login": "banc", "role": "admin_general", "permissions": {}})}
MOT = "Banc-Rein-2026"


class Reinscription(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.conn = pool.get_connection()
        cls.conn._cnx.autocommit = True
        cur = cls.conn.cursor()
        cls.numero = "R" + os.urandom(6).hex()
        cls.expiration = dt.date.today() + dt.timedelta(days=30)
        cur.execute("INSERT INTO usagers (numero, nom, prenom, actif, sip2_pin, date_expiration) "
                    "VALUES (%s,'BANC-REIN','Banc',1,%s,%s)",
                    (cls.numero, bcrypt.hashpw(MOT.encode(), bcrypt.gensalt(rounds=4)).decode(), cls.expiration))
        cls.usager = cur.lastrowid
        cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='reinscription_en_ligne_active'")
        ligne = cur.fetchone()
        cls.reglage_avant = ligne[0] if ligne else None
        cur.close()

    @classmethod
    def tearDownClass(cls):
        cur = cls.conn.cursor()
        cur.execute("DELETE FROM demandes_reinscription WHERE usager_id=%s", (cls.usager,))
        cur.execute("DELETE FROM usagers WHERE id=%s", (cls.usager,))
        if cls.reglage_avant is None:
            cur.execute("DELETE FROM parametres_globaux WHERE cle='reinscription_en_ligne_active'")
        else:
            cur.execute("UPDATE parametres_globaux SET valeur=%s WHERE cle='reinscription_en_ligne_active'", (cls.reglage_avant,))
        cur.close()
        cls.conn.close()

    def setUp(self):
        rate_limit._buckets.clear()
        reponse = self.client.post("/api/public/auth/login", json={"numero": self.numero, "pin": MOT})
        self.assertEqual(reponse.status_code, 200, reponse.text)
        self.lecteur = {"Authorization": "Bearer " + reponse.json()["access_token"]}

    def _reglage(self, valeur):
        cur = self.conn.cursor()
        cur.execute("INSERT INTO parametres_globaux (cle, valeur) VALUES ('reinscription_en_ligne_active',%s) "
                    "ON DUPLICATE KEY UPDATE valeur=VALUES(valeur)", (valeur,))
        cur.close()

    def _statut(self):
        reponse = self.client.get("/api/public/mon-compte/reinscription", headers=self.lecteur)
        self.assertEqual(reponse.status_code, 200, reponse.text)   # l'écran Mon compte appelle cette route à chaque ouverture
        return reponse.json()

    def test_parcours_du_lecteur_et_de_l_agent(self):
        self._reglage("1")
        statut = self._statut()
        self.assertTrue(statut["active"])
        self.assertEqual(statut["date_expiration"], str(self.expiration))
        self.assertFalse(statut["demande_en_cours"])
        self.assertEqual(self.client.post("/api/public/mon-compte/reinscription", headers=self.lecteur).status_code, 201)
        self.assertTrue(self._statut()["demande_en_cours"])
        self.assertEqual(self.client.post("/api/public/mon-compte/reinscription", headers=self.lecteur).status_code, 400)
        demandes = self.client.get("/api/admin/reinscriptions", headers=ADMIN).json()
        demande = next(d for d in demandes if d["usager_id"] == self.usager)
        rejet = self.client.post(f"/api/admin/reinscriptions/{demande['id']}/rejeter", headers=ADMIN, params={"motif": "banc"})
        self.assertEqual(rejet.status_code, 200, rejet.text)
        self.assertFalse(self._statut()["demande_en_cours"])
        self.assertEqual(self._statut()["derniere_demande"]["statut"], "rejetee")
        self.assertEqual(self.client.post("/api/public/mon-compte/reinscription", headers=self.lecteur).status_code, 201)
        demande = next(d for d in self.client.get("/api/admin/reinscriptions", headers=ADMIN).json() if d["usager_id"] == self.usager)
        validee = self.client.post(f"/api/admin/reinscriptions/{demande['id']}/valider", headers=ADMIN)
        self.assertEqual(validee.status_code, 200, validee.text)
        self.assertGreater(self._statut()["date_expiration"], str(self.expiration))

    def test_module_coupe(self):
        self._reglage("0")
        self.assertFalse(self._statut()["active"])
        self.assertEqual(self.client.post("/api/public/mon-compte/reinscription", headers=self.lecteur).status_code, 403)
        self._reglage("1")

    def test_sans_lecteur(self):
        self.assertEqual(self.client.get("/api/public/mon-compte/reinscription").status_code, 401)


if __name__ == "__main__":
    unittest.main()
