"""Compte lecteur : prolongation groupée, historique, PDF, alertes, préférences, listes ; web push ; lettre.

Le banc préfixe ses lignes BANCLECTEUR et les retire.
Usage : python -m unittest test_portail_lecteur
"""
import base64
import hashlib
import hmac
import json
import unittest
from datetime import date, timedelta
from unittest.mock import MagicMock, patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi.testclient import TestClient

from auth import create_token
from db import pool
from main import app
from routers.opac import _create_patron_token
from services import notification_service, rate_limit, web_push

ADMIN = {"Authorization": "Bearer " + create_token({"sub": "1", "login": "banclecteur", "role": "admin_general", "permissions": {}})}
PUSH = "https://fcm.googleapis.com/fcm/send/banclecteur"


def _b64(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _deb64(t):
    return base64.urlsafe_b64decode(t + "=" * (-len(t) % 4))


class Lecteur(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.conn = pool.get_connection()
        cls.conn._cnx.autocommit = True
        cur = cls.conn.cursor()
        cur.execute("SELECT cle, valeur FROM parametres_globaux WHERE cle IN ('prolongation_reservation_interdite','historique_prets_actif')")
        cls.reglages = dict(cur.fetchall())
        cur.execute("INSERT INTO notices (statut, type_doc) VALUES ('valide','monographie')")
        cls.notice = cur.lastrowid
        cur.execute("INSERT INTO zones (notice_id, code) VALUES (%s,'200')", (cls.notice,))
        cur.execute("INSERT INTO sous_zones (zone_id, code, valeur) VALUES (%s,'a','BANCLECTEUR Cœur d’été')", (cur.lastrowid,))
        cls.usagers = []
        exp = date.today() + timedelta(days=10)
        for nom, maitre in (("Maitre", None), ("Enfant", "m"), ("Tiers", None), ("Autre", None)):
            cur.execute("INSERT INTO usagers (numero, nom, prenom, email, actif, compte_maitre_id, date_expiration) VALUES (%s,%s,'Banc',%s,1,%s,%s)",
                        (f"BL{nom}{cls.notice}", f"BANCLECTEUR{nom}", f"{nom}.banclecteur@exemple.invalid", cls.usagers[0] if maitre else None, exp))
            cls.usagers.append(cur.lastrowid)
        cls.maitre, cls.enfant, cls.tiers, cls.autre = cls.usagers
        cls.jeton = {"Authorization": "Bearer " + _create_patron_token(cls.maitre, f"BLMaitre{cls.notice}", "BANCLECTEURMaitre", "Banc")}
        cls.jeton_tiers = {"Authorization": "Bearer " + _create_patron_token(cls.tiers, f"BLTiers{cls.notice}", "BANCLECTEURTiers", "Banc")}
        cls.exemplaires = []

    @classmethod
    def tearDownClass(cls):
        cur = cls.conn.cursor()
        for cle, valeur in cls.reglages.items():
            cur.execute("UPDATE parametres_globaux SET valeur=%s WHERE cle=%s", (valeur, cle))
        marques = ",".join(["%s"] * len(cls.usagers))
        for table in ("usager_push_abonnements", "usager_alertes_reglage", "usager_preferences_portail",
                      "usager_centres_interet", "reservations", "prets", "notification_log", "usager_listes"):
            cur.execute(f"DELETE FROM {table} WHERE usager_id IN ({marques})", cls.usagers)
        cur.execute("DELETE FROM circulation_log WHERE notice_id=%s", (cls.notice,))
        cur.execute("DELETE FROM exemplaires WHERE notice_id=%s", (cls.notice,))
        cur.execute(f"DELETE FROM usagers WHERE id IN ({marques})", cls.usagers)
        cur.execute("DELETE FROM notices WHERE id=%s", (cls.notice,))
        cur.execute("DELETE FROM portail_centres_interet WHERE libelle LIKE 'BANCLECTEUR%'")
        cur.execute("DELETE FROM portail_lettres WHERE sujet LIKE 'BANCLECTEUR%'")
        cls.conn.close()

    def setUp(self):
        rate_limit._buckets.clear()

    def _pret(self, usager, statut="en_cours", retour=None):
        cur = self.conn.cursor()
        cur.execute("INSERT INTO exemplaires (notice_id, code_barres, statut, pret_possible, reservable, site_id) VALUES (%s,NULL,'pretee',1,1,1)", (self.notice,))
        ex = cur.lastrowid
        cur.execute("INSERT INTO prets (exemplaire_id, usager_id, date_pret, date_retour_prevue, statut, date_retour_effective) VALUES (%s,%s,NOW(),%s,%s,%s)",
                    (ex, usager, retour or date.today() + timedelta(days=3), statut, date.today() if statut == "rendu" else None))
        return cur.lastrowid

    def test_1_prolongation_groupee_de_la_famille(self):
        cur = self.conn.cursor()
        cur.execute("UPDATE parametres_globaux SET valeur='1' WHERE cle='prolongation_reservation_interdite'")
        mien, enfant, tiers = self._pret(self.maitre), self._pret(self.enfant), self._pret(self.tiers)
        adresse = "/api/public/mon-compte/prets/prolonger-groupe"
        self.assertEqual(self.client.post(adresse, json={}).status_code, 401)
        # Le prêt d'un autre foyer est ignoré même s'il est demandé nommément.
        visee = self.client.post(adresse, headers=self.jeton, json={"pret_ids": [tiers]}).json()
        self.assertEqual(visee["resultats"], [])
        reponse = self.client.post(adresse, headers=self.jeton, json={"pret_ids": [mien, enfant, tiers]})
        self.assertEqual(reponse.status_code, 200, reponse.text)
        self.assertEqual(reponse.json()["prolonges"], 2, reponse.text)
        cur.execute("SELECT nb_prolongations, date_retour_prevue FROM prets WHERE id=%s", (enfant,))
        nb, retour = cur.fetchone()
        self.assertEqual(nb, 1)
        self.assertGreater(retour, date.today() + timedelta(days=3))
        cur.execute("SELECT nb_prolongations FROM prets WHERE id=%s", (tiers,))
        self.assertEqual(cur.fetchone()[0] or 0, 0)
        # Une règle des bibliothécaires refuse, avec son motif, sans bloquer le reste.
        cur.execute("INSERT INTO reservations (usager_id, notice_id, site_id, statut, date_resa) VALUES (%s,%s,1,'en_attente',NOW())", (self.tiers, self.notice))
        refus = self.client.post(adresse, headers=self.jeton, json={"pret_ids": [mien]}).json()
        self.assertEqual(refus["refuses"], 1)
        self.assertIn("réservé", refus["resultats"][0]["motif"])
        seul = self.client.post(f"/api/public/mon-compte/prets/{mien}/renouveler", headers=self.jeton)
        self.assertEqual(seul.status_code, 400, "le prêt à l'unité suit les mêmes règles")
        self.assertEqual(self.client.post(f"/api/public/mon-compte/prets/{tiers}/renouveler", headers=self.jeton).status_code, 404)
        cur.execute("DELETE FROM reservations WHERE usager_id=%s", (self.tiers,))

    def test_2_historique(self):
        rendu = self._pret(self.maitre, "rendu")
        self._pret(self.tiers, "rendu")
        lu = self.client.get("/api/public/mon-compte/historique", headers=self.jeton).json()
        self.assertIn(rendu, [p["id"] for p in lu["prets"]])
        self.assertEqual({p["titre"] for p in lu["prets"]}, {"BANCLECTEUR Cœur d’été"})
        self.assertEqual(lu["total"], len(lu["prets"]))
        cur = self.conn.cursor()
        cur.execute("UPDATE parametres_globaux SET valeur='0' WHERE cle='historique_prets_actif'")
        self.assertEqual(self.client.get("/api/public/mon-compte/historique", headers=self.jeton).status_code, 403)
        cur.execute("UPDATE parametres_globaux SET valeur='1' WHERE cle='historique_prets_actif'")

    def test_3_export_pdf_et_courriel(self):
        self._pret(self.maitre)
        pdf = self.client.get("/api/public/mon-compte/prets.pdf", headers=self.jeton)
        self.assertEqual(pdf.status_code, 200, pdf.text)
        self.assertEqual(pdf.content[:5], b"%PDF-")
        self.assertEqual(self.client.get("/api/public/mon-compte/prets.pdf").status_code, 401)
        with patch("services.notification_service.send_email", return_value=None) as envoi:
            self.assertEqual(self.client.post("/api/public/mon-compte/prets/envoyer", headers=self.jeton).status_code, 200)
        self.assertEqual(envoi.call_args[0][0], "Maitre.banclecteur@exemple.invalid", "seule l'adresse du compte reçoit la liste")
        self.assertEqual(envoi.call_args.kwargs["attachments"][0][1][:5], b"%PDF-")
        with patch("services.notification_service.send_email", return_value="SMTP non configuré"):
            self.assertEqual(self.client.post("/api/public/mon-compte/prets/envoyer", headers=self.jeton).status_code, 503)

    def test_4_alertes_de_l_accueil(self):
        jeton = {"Authorization": "Bearer " + _create_patron_token(self.autre, f"BLAutre{self.notice}", "x", "x")}
        self._pret(self.autre, retour=date.today() + timedelta(days=2))
        self._pret(self.autre, retour=date.today() - timedelta(days=4))
        cur = self.conn.cursor()
        cur.execute("INSERT INTO reservations (usager_id, notice_id, site_id, statut, date_resa, date_expiration) VALUES (%s,%s,1,'disponible',NOW(),%s)",
                    (self.autre, self.notice, date.today() + timedelta(days=5)))
        alertes = {a["type"]: a for a in self.client.get("/api/public/mon-compte/alertes-accueil", headers=jeton).json()}
        self.assertEqual(set(alertes), {"adhesion", "reservation", "retard", "echeance"})
        self.assertIn("1 prêt en retard", alertes["retard"]["texte"])
        self.assertEqual(self.client.get("/api/public/mon-compte/alertes-accueil").status_code, 401)
        cur.execute("UPDATE usagers SET date_expiration=%s WHERE id=%s", (date.today() - timedelta(days=1), self.autre))
        self.assertEqual({a["type"]: a["gravite"] for a in self.client.get("/api/public/mon-compte/alertes-accueil", headers=jeton).json()}["adhesion"], "haute")

    def test_5_preferences_centres_et_modules(self):
        cree = self.client.post("/api/admin/portail/referentiels/centres-interet", headers=ADMIN, json={"libelle": "BANCLECTEUR polar", "requete": "polar", "actif": 1})
        centre = cree.json()["id"]
        self.assertIn(centre, [c["id"] for c in self.client.get("/api/public/centres-interet").json()])
        adresse = "/api/public/mon-compte/preferences"
        reponse = self.client.put(adresse, headers=self.jeton, json={"centres": [centre, 999999], "modules": ["agenda", "catalogue", "inventé"], "lettre_information": True})
        self.assertEqual(reponse.status_code, 200, reponse.text)
        lu = self.client.get(adresse, headers=self.jeton).json()
        self.assertEqual(lu["centres"], [centre])
        self.assertEqual(lu["modules"], ["agenda", "catalogue"])
        self.assertTrue(lu["lettre_information"])
        self.assertEqual(self.client.get(adresse, headers=self.jeton_tiers).json()["centres"], [])
        pour_moi = self.client.get("/api/public/mon-compte/pour-moi", headers=self.jeton).json()
        self.assertEqual(pour_moi[0]["centre"], "BANCLECTEUR polar")
        codes = [m["code"] for m in self.client.get("/api/public/application/modules").json()]
        self.assertIn("agenda", codes)

        lettre = self.client.post("/api/admin/portail/lettres", headers=ADMIN, json={"sujet": "BANCLECTEUR lettre", "contenu": "Bonjour", "centre_interet_id": centre})
        self.assertEqual(lettre.json()["destinataires"], 1)
        with patch("services.notification_service.send_email", return_value=None) as envoi:
            sortie = self.client.post(f"/api/admin/portail/lettres/{lettre.json()['id']}/envoyer", headers=ADMIN)
        self.assertEqual(sortie.json(), {"destinataires": 1, "envoyes": 1})
        self.assertEqual(envoi.call_args[0][0], "Maitre.banclecteur@exemple.invalid")
        self.assertEqual(self.client.post(f"/api/admin/portail/lettres/{lettre.json()['id']}/envoyer", headers=ADMIN).status_code, 400)

    def test_6_signalement_des_listes(self):
        cur = self.conn.cursor()
        cur.execute("INSERT INTO usager_listes (usager_id, nom) VALUES (%s,'BANCLECTEUR à lire')", (self.maitre,))
        cur.execute("INSERT INTO usager_liste_items (liste_id, notice_id) VALUES (%s,%s)", (cur.lastrowid, self.notice))
        adresse = "/api/public/mon-compte/listes/signalement"
        self.assertEqual(self.client.get(adresse, headers=self.jeton, params={"ids": f"{self.notice},abc"}).json(), {str(self.notice): ["BANCLECTEUR à lire"]})
        self.assertEqual(self.client.get(adresse, headers=self.jeton_tiers, params={"ids": str(self.notice)}).json(), {})

    def test_7_web_push_chiffre_pour_le_seul_navigateur(self):
        cle = self.client.get("/api/public/web-push/cle").json()
        self.assertTrue(cle["actif"])
        self.assertEqual(len(_deb64(cle["cle"])), 65)
        prive = ec.generate_private_key(ec.SECP256R1())
        publique = prive.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        auth = b"0123456789abcdef"
        adresse = "/api/public/mon-compte/web-push"
        corps = {"endpoint": PUSH, "p256dh": _b64(publique), "auth": _b64(auth)}
        self.assertEqual(self.client.post(adresse, json=corps).status_code, 401)
        # Le serveur écrira à cette adresse : une machine interne n'est pas admise.
        for piege in ("https://quadrisigb-db/x", "http://fcm.googleapis.com/x", "https://fcm.googleapis.com.exemple.invalid/x", "https://169.254.169.254/x"):
            self.assertEqual(self.client.post(adresse, headers=self.jeton, json={**corps, "endpoint": piege}).status_code, 400, piege)
        self.assertEqual(self.client.post(adresse, headers=self.jeton, json=corps).status_code, 201)

        capture = MagicMock(status_code=201)
        with patch("services.web_push.httpx.post", return_value=capture) as appel:
            bilan = self.client.post("/api/public/mon-compte/web-push/essai", headers=self.jeton).json()
        self.assertEqual(bilan["envoyes"], 1, bilan)
        self.assertEqual(appel.call_args[0][0], PUSH)
        entetes = appel.call_args.kwargs["headers"]
        self.assertEqual(entetes["Content-Encoding"], "aes128gcm")
        self.assertIn(f"k={cle['cle']}", entetes["Authorization"])

        # Déchiffrement côté navigateur, selon la RFC 8291 : le message n'est lisible qu'avec ses clés.
        donnees = appel.call_args.kwargs["content"]
        sel, taille_cle = donnees[:16], donnees[20]
        cle_serveur = donnees[21:21 + taille_cle]
        chiffre = donnees[21 + taille_cle:]
        partage = prive.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), cle_serveur))
        def hkdf(s, m, i, n):
            return hmac.new(hmac.new(s, m, hashlib.sha256).digest(), i + b"\x01", hashlib.sha256).digest()[:n]
        ikm = hkdf(auth, partage, b"WebPush: info\x00" + publique + cle_serveur, 32)
        clair = AESGCM(hkdf(sel, ikm, b"Content-Encoding: aes128gcm\x00", 16)).decrypt(
            hkdf(sel, ikm, b"Content-Encoding: nonce\x00", 12), chiffre, None)
        self.assertEqual(clair[-1], 2)
        self.assertEqual(json.loads(clair[:-1])["titre"], "Notifications activées")
        self.assertNotIn(b"Notifications", donnees)

        # Un abonnement abandonné par le navigateur disparaît.
        with patch("services.web_push.httpx.post", return_value=MagicMock(status_code=410)):
            self.assertEqual(web_push.envoyer(self.conn, self.maitre, "t", "c")["retires"], 1)
        self.assertEqual(web_push.envoyer(self.conn, self.maitre, "t", "c")["envoyes"], 0)

    def test_8_reglage_individuel_des_alertes_respecte(self):
        prive = ec.generate_private_key(ec.SECP256R1())
        publique = prive.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        self.client.post("/api/public/mon-compte/web-push", headers=self.jeton,
                         json={"endpoint": PUSH + "/2", "p256dh": _b64(publique), "auth": _b64(b"0123456789abcdef")})
        adresse = "/api/public/mon-compte/alertes-reglage"
        lu = self.client.get(adresse, headers=self.jeton).json()
        self.assertEqual(lu["appareils_abonnes"], 1)
        retard = next(t for t in lu["types"] if t["code"] == "retard")
        self.assertTrue(all(retard["canaux"].values()), "tout est actif par défaut")
        self.assertEqual(self.client.put(adresse, headers=self.jeton, json={"type_alerte": "retard", "canal": "pigeon", "actif": False}).status_code, 400)
        self.assertEqual(self.client.put(adresse, headers=self.jeton, json={"type_alerte": "inconnu", "canal": "email", "actif": False}).status_code, 400)

        usager = {"id": self.maitre, "email": "Maitre.banclecteur@exemple.invalid", "telephone": "", "nom": "x", "prenom": "y"}
        config = {"canal_email": True, "canal_sms": False, "canal_papier": False}
        def dispatch():
            cur = self.conn.cursor()
            cur.execute("DELETE FROM notification_log WHERE usager_id=%s", (self.maitre,))
            with patch("services.notification_service.send_email", return_value=None) as courriel, \
                    patch("services.web_push.httpx.post", return_value=MagicMock(status_code=201)) as push:
                notification_service._dispatch(self.conn, "retard", 1, config, usager, "Sujet", "Corps")
            return courriel.call_count, push.call_count
        self.assertEqual(dispatch(), (1, 1))
        self.client.put(adresse, headers=self.jeton, json={"type_alerte": "retard", "canal": "email", "actif": False})
        self.assertEqual(dispatch(), (0, 1), "le courriel coupé ne part plus")
        self.client.put(adresse, headers=self.jeton, json={"type_alerte": "retard", "canal": "push", "actif": False})
        self.assertEqual(dispatch(), (0, 0))
        self.client.put(adresse, headers=self.jeton, json={"type_alerte": "retard", "canal": "email", "actif": True})
        self.assertEqual(dispatch(), (1, 0), "couper un canal laisse l'autre")
        self.assertEqual(self.client.post("/api/public/mon-compte/web-push/retirer", headers=self.jeton, json={"endpoint": PUSH + "/2"}).status_code, 200)
        self.assertEqual(self.client.get(adresse, headers=self.jeton).json()["appareils_abonnes"], 0)

    def test_9_suggestion_avec_lien_et_reglage(self):
        adresse = "/api/public/mon-compte/suggestion-achat"
        self.assertEqual(self.client.post(adresse, headers=self.jeton, json={"titre": "BANCLECTEUR", "lien_externe": "javascript:alert(1)"}).status_code, 400)
        cur = self.conn.cursor()
        with patch("services.notification_service.send_email", return_value=None):
            cree = self.client.post(adresse, headers=self.jeton, json={"titre": "BANCLECTEUR sugg", "lien_externe": "https://exemple.invalid/livre"})
        self.assertEqual(cree.status_code, 200, cree.text)
        agents = self.client.get("/api/acquisitions/suggestions", headers=ADMIN).json()
        self.assertEqual(next(s for s in agents if s["id"] == cree.json()["id"])["lien_externe"], "https://exemple.invalid/livre")
        cur.execute("DELETE FROM acq_suggestions WHERE id=%s", (cree.json()["id"],))
        cur.execute("UPDATE parametres_globaux SET valeur='0' WHERE cle='suggestions_achat_actives'")
        self.assertEqual(self.client.post(adresse, headers=self.jeton, json={"titre": "BANCLECTEUR non"}).status_code, 403)
        cur.execute("UPDATE parametres_globaux SET valeur='1' WHERE cle='suggestions_achat_actives'")


if __name__ == "__main__":
    unittest.main()
