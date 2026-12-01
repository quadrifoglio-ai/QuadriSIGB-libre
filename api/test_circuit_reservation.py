"""Circuit réservation, prêt, réception et rappels, joué sur la base de l'instance de banc.

Le banc crée ses propres lignes, préfixées BANC-, et les retire à la fin.
Usage : docker exec quadrisigb-api python -m unittest test_circuit_reservation
"""
import datetime
import unittest

from fastapi.testclient import TestClient

from auth import create_token
from db import pool
from main import app
from services.notification_service import _deja_envoye

ENTETE = {"Authorization": "Bearer " + create_token(
    {"sub": "1", "login": "banc", "role": "admin_general", "permissions": {}})}


class Circuit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.conn = pool.get_connection()
        cls.conn._cnx.autocommit = True  # une connexion du bassin ne transmet pas l'attribut
        cur = cls.conn.cursor()
        cur.execute("INSERT INTO notices () VALUES ()")
        cls.notice = cur.lastrowid
        cls.usagers = []
        for nom in ("A", "B"):
            cur.execute("INSERT INTO usagers (numero, nom, actif) VALUES (%s,%s,1)",
                        (f"BANC-{nom}-{cls.notice}", f"BANC-{nom}"))
            cls.usagers.append(cur.lastrowid)
        cls.code = f"BANC{cls.notice}"
        cur.execute("INSERT INTO exemplaires (notice_id, code_barres, statut, pret_possible, reservable, site_id) "
                    "VALUES (%s,%s,'disponible',1,1,1)", (cls.notice, cls.code))
        cls.exemplaire = cur.lastrowid

    @classmethod
    def tearDownClass(cls):
        cur = cls.conn.cursor()
        marques = ",".join(["%s"] * len(cls.usagers))
        cur.execute(f"DELETE FROM notification_log WHERE usager_id IN ({marques})", cls.usagers)
        cur.execute(f"DELETE FROM reservations WHERE usager_id IN ({marques})", cls.usagers)
        cur.execute(f"DELETE FROM prets WHERE usager_id IN ({marques})", cls.usagers)
        for ligne in getattr(cls, "lignes", []):
            cur.execute("DELETE FROM acq_lignes_commande WHERE id=%s", (ligne,))
        for commande in getattr(cls, "commandes", []):
            cur.execute("DELETE FROM acq_commandes WHERE id=%s", (commande,))
        cur.execute("DELETE FROM exemplaires WHERE notice_id=%s", (cls.notice,))
        for notice in getattr(cls, "acq_notices", []):
            cur.execute("DELETE FROM acq_notices WHERE id=%s", (notice,))
        cur.execute(f"DELETE FROM usagers WHERE id IN ({marques})", cls.usagers)
        cur.execute("DELETE FROM notices WHERE id=%s", (cls.notice,))
        cls.conn.close()

    def _un(self, requete, *params):
        cur = self.conn.cursor()
        cur.execute(requete, params)
        ligne = cur.fetchone()
        cur.close()
        return ligne

    def test_1_reservation_puis_pret_par_le_seul_reservataire(self):
        a, b = self.usagers
        reponse = self.client.post("/api/reservations", headers=ENTETE,
                                   json={"notice_id": self.notice, "usager_id": a, "site_id": 1})
        self.assertLess(reponse.status_code, 300, reponse.text)
        resa = reponse.json()["id"]
        cur = self.conn.cursor()
        cur.execute("UPDATE reservations SET statut='disponible', exemplaire_id=%s, date_disponible=NOW() "
                    "WHERE id=%s", (self.exemplaire, resa))
        cur.execute("UPDATE exemplaires SET statut='reservee' WHERE id=%s", (self.exemplaire,))

        pret = {"code_barres": self.code, "usager_id": b, "site_pret_id": 1}
        refus = self.client.post("/api/circulation/pret", headers=ENTETE, json=pret)
        self.assertEqual(refus.status_code, 400, refus.text)
        self.assertIn("autre lecteur", refus.text)

        pret["usager_id"] = a
        accord = self.client.post("/api/circulation/pret", headers=ENTETE, json=pret)
        self.assertLess(accord.status_code, 300, accord.text)
        self.assertEqual(self._un("SELECT statut FROM reservations WHERE id=%s", resa)[0], "honoree")
        self.assertEqual(self._un("SELECT statut FROM exemplaires WHERE id=%s", self.exemplaire)[0], "pretee")

    def test_2_reception_cree_autant_d_exemplaires_que_recus(self):
        cur = self.conn.cursor()
        cur.execute("SELECT id FROM acq_fournisseurs LIMIT 1")
        fournisseur = cur.fetchone()
        if not fournisseur:
            cur.execute("INSERT INTO acq_fournisseurs (nom) VALUES ('BANC')")
            fournisseur = (cur.lastrowid,)
        cur.execute("INSERT INTO acq_commandes (fournisseur_id, numero, statut, site_id) "
                    "VALUES (%s,%s,'envoyee',1)", (fournisseur[0], f"BANC{self.notice}"))
        commande = cur.lastrowid
        cur.execute("INSERT INTO acq_notices (titre, notice_id) VALUES ('BANC-acq',%s)", (self.notice,))
        acq = cur.lastrowid
        cur.execute("INSERT INTO acq_lignes_commande (commande_id, acq_notice_id, quantite, prix_unitaire) "
                    "VALUES (%s,%s,3,10)", (commande, acq))
        ligne = cur.lastrowid
        type(self).lignes, type(self).commandes, type(self).acq_notices = [ligne], [commande], [acq]

        adresse = f"/api/acquisitions/lignes/{ligne}/recevoir"
        partielle = self.client.post(adresse, headers=ENTETE, json={"quantite": 1})
        self.assertLess(partielle.status_code, 300, partielle.text)
        self.assertEqual(self._un("SELECT statut, quantite_recue FROM acq_lignes_commande WHERE id=%s", ligne),
                         ("en_attente", 1))
        self.assertEqual(self.client.post(adresse, headers=ENTETE, json={"quantite": 5}).status_code, 400)
        solde = self.client.post(adresse, headers=ENTETE, json={})
        self.assertEqual(len(solde.json()["exemplaires"]), 2, solde.text)
        self.assertEqual(self._un("SELECT statut, quantite_recue FROM acq_lignes_commande WHERE id=%s", ligne),
                         ("recue", 3))

    def test_3_un_rappel_ne_repart_pas_chaque_jour(self):
        usager = self.usagers[0]
        hier = datetime.date.today() - datetime.timedelta(days=1)
        avant = hier - datetime.timedelta(days=9)
        cur = self.conn.cursor()
        cur.execute("INSERT INTO notification_log (type, canal, niveau, usager_id, statut, destinataire, date_envoi) "
                    "VALUES ('retard','email',1,%s,'envoye','banc@exemple.invalid',%s)", (usager, hier))
        self.assertTrue(_deja_envoye(self.conn, "retard", "email", 1, usager, None, avant))
        self.assertFalse(_deja_envoye(self.conn, "retard", "email", 1, usager, None, datetime.date.today()))
        cur.execute("INSERT INTO notification_log (type, canal, niveau, usager_id, statut, destinataire, date_envoi) "
                    "VALUES ('retard','email',2,%s,'simule','banc@exemple.invalid',%s)", (usager, hier))
        self.assertFalse(_deja_envoye(self.conn, "retard", "email", 2, usager, None, avant))
        self.assertTrue(_deja_envoye(self.conn, "retard", "email", 2, usager, None, avant, simulate=True))


if __name__ == "__main__":
    unittest.main()
