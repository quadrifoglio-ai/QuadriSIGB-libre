"""Navette : lieu de retour imposé, mise à la navette, arrivée automatique, état et mention « perdue ».

Le banc crée ses propres lignes, préfixées BANCNAV, et les retire à la fin.
Usage : python -m unittest test_navette
"""
import datetime
import unittest

from fastapi.testclient import TestClient

from auth import create_token
from db import pool
from main import app

ADMIN = {"Authorization": "Bearer " + create_token({"sub": "1", "login": "banc", "role": "admin_general", "permissions": {}})}
TYPE_JEU = "BANCNAV-jeu"
TYPE_DVD = "BANCNAV-dvd"


class Navette(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.conn = pool.get_connection()
        cls.conn._cnx.autocommit = True
        cur = cls.conn.cursor()
        cls.sites = []
        for nom in "ABC":
            cur.execute("INSERT INTO sites (code, nom) VALUES (%s,%s)", (f"BNV{nom}", f"BANCNAV site {nom}"))
            cls.sites.append(cur.lastrowid)
        cur.execute("SELECT cle, valeur FROM parametres_globaux WHERE cle LIKE 'transit_arrivee%'")
        cls.reglages = cur.fetchall()
        cur.execute("INSERT INTO notices (statut) VALUES ('valide')")
        cls.notice = cur.lastrowid
        cur.execute("INSERT INTO usagers (numero, nom, actif, site_id) VALUES (%s,'BANCNAV',1,%s)", (f"BANCNAV-{cls.notice}", cls.sites[0]))
        cls.lecteur = cur.lastrowid
        cls.compteur = 0
        cur.close()

    @classmethod
    def tearDownClass(cls):
        cur = cls.conn.cursor()
        cur.execute("DELETE FROM retours_imposes WHERE type_doc LIKE 'BANCNAV%'")
        for cle, valeur in cls.reglages:
            cur.execute("UPDATE parametres_globaux SET valeur=%s WHERE cle=%s", (valeur, cle))
        cur.execute("SELECT id FROM paniers WHERE nom='BANCNAV panier'")
        for (panier,) in cur.fetchall():
            cur.execute("DELETE FROM panier_items WHERE panier_id=%s", (panier,))
            cur.execute("DELETE FROM paniers WHERE id=%s", (panier,))
        cur.execute("DELETE FROM reservations WHERE usager_id=%s", (cls.lecteur,))
        cur.execute("DELETE FROM circulation_log WHERE notice_id=%s", (cls.notice,))
        cur.execute("DELETE FROM transits WHERE notice_id=%s", (cls.notice,))
        cur.execute("DELETE FROM prets WHERE usager_id=%s", (cls.lecteur,))
        cur.execute("DELETE FROM exemplaires WHERE notice_id=%s", (cls.notice,))
        cur.execute("DELETE FROM usagers WHERE id=%s", (cls.lecteur,))
        cur.execute("DELETE FROM notices WHERE id=%s", (cls.notice,))
        for site in cls.sites:
            cur.execute("DELETE FROM sites WHERE id=%s", (site,))
        cls.conn.close()

    def setUp(self):
        cur = self.conn.cursor()
        cur.execute("DELETE FROM retours_imposes WHERE type_doc LIKE 'BANCNAV%'")
        cur.execute("DELETE FROM reservations WHERE usager_id=%s", (self.lecteur,))
        cur.close()
        self.arrivee(False, 24)

    def arrivee(self, automatique, delai):
        reponse = self.client.put("/api/navette/reglages", headers=ADMIN, json={"automatique": automatique, "delai_heures": delai})
        self.assertEqual(reponse.status_code, 200, reponse.text)

    def exemplaire(self, type_doc=TYPE_DVD, site=None, statut="disponible"):
        Navette.compteur += 1
        code = f"BANCNAV{self.notice}-{self.compteur}"
        cur = self.conn.cursor()
        cur.execute("INSERT INTO exemplaires (notice_id, code_barres, statut, pret_possible, reservable, site_id, type_doc) VALUES (%s,%s,%s,1,1,%s,%s)",
                    (self.notice, code, statut, site or self.sites[0], type_doc))
        identifiant = cur.lastrowid
        cur.close()
        return identifiant, code

    def pret(self, code, site=None):
        reponse = self.client.post("/api/circulation/pret", headers=ADMIN, json={"usager_id": self.lecteur, "code_barres": code, "site_pret_id": site or self.sites[0]})
        self.assertLess(reponse.status_code, 300, reponse.text)
        return reponse.json()

    def retour(self, code, site):
        return self.client.post("/api/circulation/retour", headers=ADMIN, json={"code_barres": code, "site_retour_id": site})

    def etat(self, exemplaire):
        cur = self.conn.cursor(dictionary=True)
        cur.execute("SELECT statut, site_present_id FROM exemplaires WHERE id=%s", (exemplaire,))
        ligne = cur.fetchone()
        cur.close()
        return ligne

    def regle(self, type_doc, site, hors_navette):
        reponse = self.client.post("/api/navette/retours-imposes", headers=ADMIN, json={"type_doc": type_doc, "site_id": site, "hors_navette": hors_navette})
        self.assertEqual(reponse.status_code, 201, reponse.text)
        return reponse.json()["id"]

    def test_01_hors_navette_seul_le_lieu_impose_accepte_le_retour(self):
        a, b, c = self.sites
        self.regle(TYPE_JEU, b, True)
        exemplaire, code = self.exemplaire(TYPE_JEU, a)
        pret = self.pret(code)
        self.assertEqual(pret["alertes"]["retour_impose"], "BANCNAV site B")
        refus = self.retour(code, c)
        self.assertEqual(refus.status_code, 409, refus.text)
        self.assertIn("BANCNAV site B", refus.json()["detail"])
        self.assertEqual(self.etat(exemplaire)["statut"], "pretee", "un retour refusé laisse le prêt ouvert")
        bon = self.retour(code, b)
        self.assertEqual(bon.status_code, 200, bon.text)
        self.assertIsNone(bon.json()["transit"], "aucun transit hors navette")
        self.assertEqual(self.etat(exemplaire), {"statut": "disponible", "site_present_id": b})

    def test_02_hors_navette_la_reservation_se_retire_au_lieu_impose(self):
        a, b, c = self.sites
        self.regle(TYPE_JEU, b, True)
        exemplaire, code = self.exemplaire(TYPE_JEU, a)
        self.pret(code)
        cur = self.conn.cursor()
        cur.execute("INSERT INTO reservations (notice_id, usager_id, site_id, statut) VALUES (%s,%s,%s,'en_attente')", (self.notice, self.lecteur, c))
        reservation = cur.lastrowid
        reponse = self.retour(code, b)
        self.assertEqual(reponse.status_code, 200, reponse.text)
        self.assertIsNone(reponse.json()["transit"])
        self.assertEqual(reponse.json()["retrait_deplace"], "BANCNAV site B")
        cur.execute("SELECT site_id, statut FROM reservations WHERE id=%s", (reservation,))
        self.assertEqual(cur.fetchone(), (b, "disponible"))
        cur.close()
        self.assertEqual(self.etat(exemplaire)["statut"], "reservee")

    def test_03_lieu_impose_avec_navette_le_document_y_part(self):
        a, b, c = self.sites
        self.regle(TYPE_JEU, b, False)
        exemplaire, code = self.exemplaire(TYPE_JEU, a)
        self.pret(code)
        reponse = self.retour(code, c)
        self.assertEqual(reponse.status_code, 200, reponse.text)
        self.assertEqual(reponse.json()["transit"]["site_destination_id"], b)
        self.assertEqual(self.etat(exemplaire)["statut"], "en_transit")

    def test_04_regle_coupee_le_document_regagne_sa_bibliotheque(self):
        a, b, c = self.sites
        regle = self.regle(TYPE_JEU, b, True)
        modif = self.client.put(f"/api/navette/retours-imposes/{regle}", headers=ADMIN, json={"type_doc": TYPE_JEU, "site_id": b, "hors_navette": True, "actif": False})
        self.assertEqual(modif.status_code, 200, modif.text)
        _, code = self.exemplaire(TYPE_JEU, a)
        self.pret(code)
        reponse = self.retour(code, c)
        self.assertEqual(reponse.json()["transit"]["site_destination_id"], a)

    def test_05_doublon_de_regle_refuse_et_retrait(self):
        regle = self.regle(TYPE_JEU, self.sites[0], False)
        doublon = self.client.post("/api/navette/retours-imposes", headers=ADMIN, json={"type_doc": TYPE_JEU, "site_id": self.sites[1]})
        self.assertEqual(doublon.status_code, 409)
        self.assertIn(regle, [l["id"] for l in self.client.get("/api/navette/retours-imposes", headers=ADMIN).json()])
        self.assertEqual(self.client.delete(f"/api/navette/retours-imposes/{regle}", headers=ADMIN).status_code, 200)
        self.assertNotIn(regle, [l["id"] for l in self.client.get("/api/navette/retours-imposes", headers=ADMIN).json()])

    def test_06_mise_a_la_navette_sans_reservation_puis_reception(self):
        a, b, _ = self.sites
        exemplaire, code = self.exemplaire(TYPE_DVD, a)
        depart = self.client.post("/api/transits", headers=ADMIN, json={"code_barres": code, "site_destination_id": b})
        self.assertEqual(depart.status_code, 201, depart.text)
        self.assertEqual(self.etat(exemplaire)["statut"], "en_transit")
        # L'état du transfert se lit au guichet comme au portail.
        fiche = [e for e in self.client.get(f"/api/exemplaires/notice/{self.notice}", headers=ADMIN).json() if e["id"] == exemplaire][0]
        self.assertEqual(fiche["transit_vers"], "BANCNAV site B")
        recu = self.client.post(f"/api/transits/{depart.json()['transit_id']}/recevoir", headers=ADMIN)
        self.assertEqual(recu.status_code, 200, recu.text)
        self.assertEqual(self.etat(exemplaire), {"statut": "disponible", "site_present_id": b})
        fiche = [e for e in self.client.get(f"/api/exemplaires/notice/{self.notice}", headers=ADMIN).json() if e["id"] == exemplaire][0]
        self.assertEqual(fiche["site_present_nom"], "BANCNAV site B")

    def test_07_mise_a_la_navette_refus(self):
        a, b, _ = self.sites
        self.regle(TYPE_JEU, b, True)
        _, jeu = self.exemplaire(TYPE_JEU, a)
        _, prete = self.exemplaire(TYPE_DVD, a)
        self.pret(prete)
        _, ici = self.exemplaire(TYPE_DVD, a)
        for code, destination, attendu in ((jeu, b, 409), (prete, b, 409), (ici, a, 409), ("BANCNAV-inconnu", b, 404)):
            reponse = self.client.post("/api/transits", headers=ADMIN, json={"code_barres": code, "site_destination_id": destination})
            self.assertEqual(reponse.status_code, attendu, f"{code} : {reponse.text}")
        self.assertEqual(self.client.post("/api/transits", headers=ADMIN, json={"code_barres": ici, "site_destination_id": 99999999}).status_code, 404)

    def test_08_mise_a_la_navette_depuis_un_panier(self):
        a, b, _ = self.sites
        self.regle(TYPE_JEU, b, True)
        partant, code_partant = self.exemplaire(TYPE_DVD, a)
        reste, _ = self.exemplaire(TYPE_JEU, a)
        cur = self.conn.cursor()
        cur.execute("INSERT INTO paniers (nom, type_entite, user_id) VALUES ('BANCNAV panier','exemplaire',1)")
        panier = cur.lastrowid
        cur.executemany("INSERT INTO panier_items (panier_id, item_id) VALUES (%s,%s)", [(panier, partant), (panier, reste)])
        cur.close()
        reponse = self.client.post("/api/transits/panier", headers=ADMIN, json={"panier_id": panier, "site_destination_id": b})
        self.assertEqual(reponse.status_code, 200, reponse.text)
        self.assertEqual((reponse.json()["partis"], reponse.json()["refuses"]), (1, 1))
        self.assertEqual(self.etat(partant)["statut"], "en_transit")
        self.assertEqual(self.etat(reste)["statut"], "disponible")
        self.assertIn("navette", [l for l in reponse.json()["lignes"] if not l["ok"]][0]["motif"])
        self.assertEqual(code_partant, [l for l in reponse.json()["lignes"] if l["ok"]][0]["code_barres"])

    def test_09_arrivee_automatique_au_bout_du_delai(self):
        a, b, _ = self.sites
        exemplaire, code = self.exemplaire(TYPE_DVD, a)
        depart = self.client.post("/api/transits", headers=ADMIN, json={"code_barres": code, "site_destination_id": b}).json()
        # Réglage coupé : rien ne bouge, même après la durée de route.
        cur = self.conn.cursor()
        cur.execute("UPDATE transits SET created_at=%s WHERE id=%s", (datetime.datetime.now() - datetime.timedelta(hours=30), depart["transit_id"]))
        self.assertEqual(self.client.post("/api/navette/arrivees", headers=ADMIN).json()["recus"], 0)
        self.assertEqual(self.etat(exemplaire)["statut"], "en_transit")
        # Réglage posé, route non finie : le transit attend.
        self.arrivee(True, 48)
        self.client.post("/api/navette/arrivees", headers=ADMIN)
        self.assertEqual(self.etat(exemplaire)["statut"], "en_transit")
        # Route finie : le document passe disponible au site attendu, sans geste d'agent.
        self.arrivee(True, 24)
        self.assertGreaterEqual(self.client.post("/api/navette/arrivees", headers=ADMIN).json()["recus"], 1)
        self.assertEqual(self.etat(exemplaire), {"statut": "disponible", "site_present_id": b})
        cur.execute("SELECT statut FROM transits WHERE id=%s", (depart["transit_id"],))
        self.assertEqual(cur.fetchone()[0], "recu")
        cur.close()

    def test_10_arrivee_sans_delai_sert_la_reservation(self):
        a, b, c = self.sites
        self.arrivee(True, 0)
        exemplaire, code = self.exemplaire(TYPE_DVD, a)
        self.pret(code)
        cur = self.conn.cursor()
        cur.execute("INSERT INTO reservations (notice_id, usager_id, site_id, statut) VALUES (%s,%s,%s,'en_attente')", (self.notice, self.lecteur, b))
        reservation = cur.lastrowid
        reponse = self.retour(code, c)
        self.assertEqual(reponse.status_code, 200, reponse.text)
        self.assertTrue(reponse.json()["transit"]["arrive"])
        self.assertEqual(self.etat(exemplaire), {"statut": "reservee", "site_present_id": b})
        cur.execute("SELECT statut FROM reservations WHERE id=%s", (reservation,))
        self.assertEqual(cur.fetchone()[0], "disponible")
        cur.close()

    def test_11_reservation_va_directement_de_c_a_b_sans_le_site_d_origine(self):
        a, b, c = self.sites
        exemplaire, code = self.exemplaire(TYPE_DVD, a)
        self.pret(code)
        cur = self.conn.cursor()
        cur.execute("INSERT INTO reservations (notice_id, usager_id, site_id, statut) VALUES (%s,%s,%s,'en_attente')", (self.notice, self.lecteur, b))
        reponse = self.retour(code, c)
        self.assertEqual(reponse.json()["transit"]["site_destination_id"], b)
        self.assertEqual(reponse.json()["action"], "transfert_reservation", "le logiciel attribue l'action, sans choix de l'agent")
        cur.execute("SELECT site_origine_id, site_destination_id FROM transits WHERE exemplaire_id=%s AND statut='en_cours'", (exemplaire,))
        self.assertEqual(cur.fetchone(), (c, b))
        cur.close()
        # Portail : le lecteur voit le transfert, l'arrivée ensuite.
        publique = self.client.get(f"/api/public/catalogue/{self.notice}")
        self.assertEqual(publique.status_code, 200, publique.text)
        ligne = [e for e in publique.json()["exemplaires"] if e["id"] == exemplaire][0]
        self.assertEqual((ligne["statut"], ligne["transit_vers"]), ("en_transit", "BANCNAV site B"))

    def test_11b_action_attribuee_au_retour(self):
        """Retour sur un autre site : transfert ; retour chez soi : réintégration ; réservation sur place : mise de côté."""
        a, b, c = self.sites
        _, code = self.exemplaire(TYPE_DVD, a)
        self.pret(code)
        self.assertEqual(self.retour(code, b).json()["action"], "transfert")
        _, code2 = self.exemplaire(TYPE_DVD, a)
        self.pret(code2)
        reponse = self.retour(code2, a).json()
        self.assertEqual((reponse["action"], reponse["action_libelle"]), ("reintegration", "Réintégration au rayon"))
        _, code3 = self.exemplaire(TYPE_DVD, a)
        self.pret(code3)
        cur = self.conn.cursor()
        cur.execute("INSERT INTO reservations (notice_id, usager_id, site_id, statut) VALUES (%s,%s,%s,'en_attente')", (self.notice, self.lecteur, a))
        cur.close()
        self.assertEqual(self.retour(code3, a).json()["action"], "reservation")

    def test_12_mention_perdue_effacee_au_retour(self):
        a, _, _ = self.sites
        exemplaire, code = self.exemplaire(TYPE_DVD, a)
        pret = self.pret(code)
        perdu = self.client.post(f"/api/circulation/prets/{pret['id']}/marquer_perdu", headers=ADMIN, json={})
        self.assertLess(perdu.status_code, 300, perdu.text)
        self.assertEqual(self.etat(exemplaire)["statut"], "perdue")
        retour = self.retour(code, a)
        self.assertEqual(retour.status_code, 200, retour.text)
        self.assertTrue(retour.json()["retrouve"])
        self.assertEqual(self.etat(exemplaire)["statut"], "disponible")


class DroitsNavette(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app, raise_server_exceptions=False)

    def test_un_compte_sans_droit_est_refuse(self):
        entete = {"Authorization": "Bearer " + create_token({"sub": "1", "login": "banc", "role": "user", "permissions": {"catalogage": True}})}
        self.assertEqual(self.client.post("/api/transits", headers=entete, json={"code_barres": "x", "site_destination_id": 1}).status_code, 403)
        self.assertEqual(self.client.put("/api/navette/reglages", headers=entete, json={"automatique": True, "delai_heures": 1}).status_code, 403)


if __name__ == "__main__":
    unittest.main()
