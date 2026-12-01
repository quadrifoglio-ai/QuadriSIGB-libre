"""Prêt numérique : droits, licences, quotas, retour anticipé, échéance, hub réel simulé.

Le banc crée ses titres et ses lecteurs, préfixés BANCPNB, joue le circuit par l'API du
portail et de l'espace professionnel, puis retire ses lignes et rétablit les réglages.
Usage : python -m unittest test_pnb_prets
"""
import json
import unittest
from unittest import mock

from fastapi.testclient import TestClient

from auth import create_token
from db import pool
from main import app
from routers.opac import _create_patron_token
from services import pnb_prets, rate_limit

AGENT = {"Authorization": "Bearer " + create_token(
    {"sub": "1", "login": "banc-pnb", "role": "admin_general", "permissions": {}})}


class Reponse:
    def __init__(self, donnees, code=200):
        self.status_code, self._donnees = code, donnees

    def json(self):
        return self._donnees


class PretNumerique(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.conn = pool.get_connection()
        cls.conn._cnx.autocommit = True
        cur = cls.conn.cursor()
        cur.execute("SELECT cle, valeur FROM parametres_globaux WHERE cle LIKE 'pnb\\_%'")
        cls.avant = cur.fetchall()
        cur.execute("SELECT id FROM sites ORDER BY id LIMIT 2")
        sites = [l[0] for l in cur.fetchall()]
        cls.site, cls.autre_site = sites[0], (sites[1] if len(sites) > 1 else None)
        cls.notices, cls.exemplaires = [], []
        for rang in range(3):
            cur.execute("INSERT INTO notices (type_doc, statut) VALUES ('numerique','valide')")
            notice = cur.lastrowid
            cur.execute("INSERT INTO zones (notice_id, code, ind1, ind2, position) VALUES (%s,'200','1',' ',1)", (notice,))
            cur.execute("INSERT INTO sous_zones (zone_id, code, valeur, position) VALUES (%s,'a',%s,0)",
                        (cur.lastrowid, f"BANCPNB titre {rang}"))
            site = cls.autre_site if rang == 2 and cls.autre_site else cls.site
            cur.execute("INSERT INTO exemplaires (notice_id, code_barres, type_doc, format_exemplaire, statut, pret_possible, "
                        "reservable, nb_licences, licences_utilisees, note_interne, site_id, pnb_order_line_id) "
                        "VALUES (%s,%s,'numerique','numerique','disponible',1,0,1,0,'PNB Dilicom; banc',%s,%s)",
                        (notice, f"97800000{notice:05d}", site, f"BANC-LIGNE-{notice}"))
            cls.notices.append(notice)
            cls.exemplaires.append(cur.lastrowid)
        cls.lecteurs = {}
        for nom, site in (("A", cls.site), ("B", cls.autre_site), ("C", cls.site)):
            cur.execute("INSERT INTO usagers (numero, nom, prenom, actif, site_id) VALUES (%s,%s,'Banc',1,%s)",
                        (f"BANCPNB-{nom}", f"BANCPNB-{nom}", site))
            cls.lecteurs[nom] = cur.lastrowid
        cur.close()
        cls.jetons = {n: {"Authorization": "Bearer " + _create_patron_token(i, f"BANCPNB-{n}")}
                      for n, i in cls.lecteurs.items()}

    @classmethod
    def tearDownClass(cls):
        cur = cls.conn.cursor()
        for cle, valeur in cls.avant:
            cur.execute("UPDATE parametres_globaux SET valeur=%s WHERE cle=%s", (valeur, cle))
        marques = ",".join(["%s"] * len(cls.lecteurs))
        cur.execute(f"DELETE FROM prets_numeriques WHERE usager_id IN ({marques})", list(cls.lecteurs.values()))
        cur.execute(f"DELETE FROM usagers WHERE id IN ({marques})", list(cls.lecteurs.values()))
        for notice in cls.notices:
            cur.execute("DELETE FROM exemplaires WHERE notice_id=%s", (notice,))
            cur.execute("DELETE sz FROM sous_zones sz JOIN zones z ON z.id=sz.zone_id WHERE z.notice_id=%s", (notice,))
            cur.execute("DELETE FROM zones WHERE notice_id=%s", (notice,))
            cur.execute("DELETE FROM notices WHERE id=%s", (notice,))
        cur.close()
        cls.conn.close()

    def setUp(self):
        rate_limit._buckets.clear()
        self._regler(pnb_actif="1", pnb_mode="demonstration", pnb_site_id=str(self.site),
                     pnb_exiger_inscription_site="1", pnb_quota_simultanes="3", pnb_quota_mensuel="10",
                     pnb_duree_jours="21", pnb_types_abonnement="")

    def _regler(self, **valeurs):
        cur = self.conn.cursor()
        for cle, valeur in valeurs.items():
            cur.execute("INSERT INTO parametres_globaux (cle, valeur) VALUES (%s,%s) "
                        "ON DUPLICATE KEY UPDATE valeur=VALUES(valeur)", (cle, valeur))
        cur.close()

    def _licences(self, rang):
        cur = self.conn.cursor()
        cur.execute("SELECT licences_utilisees FROM exemplaires WHERE id=%s", (self.exemplaires[rang],))
        n = cur.fetchone()[0]
        cur.close()
        return n

    def _emprunter(self, lecteur, rang):
        return self.client.post("/api/public/pnb/emprunter", headers=self.jetons[lecteur],
                                json={"exemplaire_id": self.exemplaires[rang]})

    def _solder(self):
        cur = self.conn.cursor()
        # Les prêts soldés sortent aussi de la fenêtre de trente jours : chaque épreuve part de zéro.
        cur.execute(f"UPDATE prets_numeriques SET statut='rendu', date_pret=date_pret - INTERVAL 60 DAY "
                    f"WHERE usager_id IN ({','.join(['%s'] * 3)})",
                    list(self.lecteurs.values()))
        cur.execute(f"UPDATE exemplaires SET licences_utilisees=0 WHERE id IN ({','.join(['%s'] * 3)})", self.exemplaires)
        cur.close()

    def test_1_circuit_complet_en_demonstration(self):
        self._solder()
        droits = self.client.get("/api/public/pnb/droits", headers=self.jetons["A"]).json()
        self.assertTrue(droits["autorise"], droits)
        pret = self._emprunter("A", 0)
        self.assertEqual(pret.status_code, 200, pret.text)
        lien = pret.json()["lien"]
        self.assertTrue(lien.startswith("/api/public/pnb/demonstration/"), lien)
        page = self.client.get(lien)
        self.assertEqual(page.status_code, 200, "le lien de démonstration mène à une page du SIGB, jamais à un site fictif")
        self.assertIn("démonstration", page.text)
        self.assertEqual(self.client.get("/api/public/pnb/demonstration/inconnue").status_code, 404)
        self.assertEqual(self._licences(0), 1)
        self.assertEqual(self._emprunter("A", 0).status_code, 409, "déjà en prêt")
        refus = self._emprunter("C", 0)
        self.assertEqual(refus.status_code, 409)
        self.assertIn("licences", refus.json()["detail"])
        mes = self.client.get("/api/public/pnb/prets", headers=self.jetons["A"]).json()
        self.assertEqual([p["id"] for p in mes], [pret.json()["id"]])
        rendu = self.client.post(f"/api/public/pnb/prets/{pret.json()['id']}/rendre", headers=self.jetons["A"])
        self.assertEqual(rendu.status_code, 200, rendu.text)
        self.assertEqual(rendu.json()["statut"], "rendu")
        self.assertEqual(self.client.get(lien).status_code, 404, "la page ne survit pas au retour")
        self.assertNotIn("lien", rendu.json(), "le lien ne survit pas au retour")
        self.assertEqual(self._licences(0), 0)
        self.assertEqual(self._emprunter("C", 0).status_code, 200, "la licence rendue sert au lecteur suivant")

    def test_2_inscription_et_bibliotheque_qui_prete(self):
        self._solder()
        if self.autre_site:
            refus = self._emprunter("B", 1)
            self.assertEqual(refus.status_code, 409)
            self.assertIn("inscrits", refus.json()["detail"])
            hors_site = self._emprunter("A", 2)
            self.assertEqual(hors_site.status_code, 409, "titre d'une autre bibliothèque")
        self._regler(pnb_exiger_inscription_site="0")
        if self.autre_site:
            self.assertEqual(self._emprunter("B", 1).status_code, 200, "exigence levée par le réglage")

    def test_3_quotas(self):
        self._solder()
        self._regler(pnb_quota_simultanes="1")
        self.assertEqual(self._emprunter("A", 0).status_code, 200)
        refus = self._emprunter("A", 1)
        self.assertEqual(refus.status_code, 409)
        self.assertIn("maximum est de 1", refus.json()["detail"])
        self._solder()
        self._regler(pnb_quota_simultanes="5", pnb_quota_mensuel="1")
        premier = self._emprunter("A", 0).json()
        self.client.post(f"/api/public/pnb/prets/{premier['id']}/rendre", headers=self.jetons["A"])
        refus = self._emprunter("A", 1)
        self.assertEqual(refus.status_code, 409, "un prêt dans les trente jours suffit au quota mensuel de 1")
        self.assertIn("trente jours", refus.json()["detail"])

    def test_4_echeance(self):
        self._solder()
        pret = self._emprunter("A", 0).json()
        cur = self.conn.cursor()
        cur.execute("UPDATE prets_numeriques SET date_fin=NOW() - INTERVAL 1 MINUTE WHERE id=%s", (pret["id"],))
        cur.close()
        self.assertGreaterEqual(pnb_prets.expirer(self.conn), 1)
        self.assertEqual(pnb_prets.lire(self.conn, pret["id"])["statut"], "expire")
        self.assertEqual(self._licences(0), 0)

    def test_5_agent_liste_et_rend(self):
        self._solder()
        pret = self._emprunter("C", 1).json()
        liste = self.client.get("/api/pnb/prets", headers=AGENT).json()
        self.assertIn(pret["id"], [p["id"] for p in liste])
        rendu = self.client.post(f"/api/pnb/prets/{pret['id']}/rendre", headers=AGENT)
        self.assertEqual(rendu.status_code, 200, rendu.text)
        self.assertEqual(self.client.post(f"/api/pnb/prets/{pret['id']}/rendre", headers=AGENT).status_code, 409)
        etat = self.client.get("/api/pnb/status", headers=AGENT).json()
        self.assertEqual(etat["mode"], "demonstration")
        self.assertEqual(etat["site_preteur"], self.site)

    def test_6_autre_lecteur_ne_rend_pas(self):
        self._solder()
        pret = self._emprunter("A", 0).json()
        self.assertEqual(self.client.post(f"/api/public/pnb/prets/{pret['id']}/rendre",
                                          headers=self.jetons["C"]).status_code, 404)

    def test_7_hub_dilicom_simule(self):
        """Mode réel : les paramètres partent au hub, le lien se lit au chemin réglé, le retour appelle endLoan."""
        self._solder()
        self._regler(pnb_mode="dilicom", pnb_gln="3010000000001", pnb_password="banc",
                     pnb_hub_url="https://hub-banc.example.org", pnb_champ_lien="loanResponse.link")
        appels = []

        def faux_get(url, params=None, auth=None, timeout=None):
            appels.append((url, dict(params or {})))
            if url.endswith("/json/loanBook"):
                return Reponse({"returnStatus": "OK", "loanResponse": {"link": "https://lecture.example.org/l/1"}})
            return Reponse({"returnStatus": "OK"})

        with mock.patch.object(pnb_prets.httpx, "get", faux_get):
            pret = self._emprunter("A", 0)
            self.assertEqual(pret.status_code, 200, pret.text)
            self.assertEqual(pret.json()["lien"], "https://lecture.example.org/l/1")
            url, params = appels[0]
            self.assertEqual(url, "https://hub-banc.example.org/v1/hub-numerique-api/json/loanBook")
            self.assertEqual(params["glnContractor"], "3010000000001")
            self.assertEqual(params["orderLineId"], f"BANC-LIGNE-{self.notices[0]}")
            self.assertIn("loanEndDate", params)
            self.client.post(f"/api/public/pnb/prets/{pret.json()['id']}/rendre", headers=self.jetons["A"])
            self.assertTrue(appels[-1][0].endswith("/json/endLoan"))
            self.assertEqual(appels[-1][1]["loanId"], params["loanId"])

        def hub_lien_douteux(url, params=None, auth=None, timeout=None):
            return Reponse({"returnStatus": "OK", "loanResponse": {"link": "javascript:alert(document.cookie)"}})

        with mock.patch.object(pnb_prets.httpx, "get", hub_lien_douteux):
            douteux = self._emprunter("A", 0)
        self.assertEqual(douteux.status_code, 409, "un lien hors https n'entre jamais dans le portail")
        self.assertEqual(self._licences(0), 0)

        def hub_en_panne(url, params=None, auth=None, timeout=None):
            return Reponse({"returnStatus": "ERROR", "returnMessage": "licence épuisée"})

        with mock.patch.object(pnb_prets.httpx, "get", hub_en_panne):
            refus = self._emprunter("A", 0)
        self.assertEqual(refus.status_code, 409)
        self.assertEqual(self._licences(0), 0, "un refus du hub ne consomme aucune licence")
        cur = self.conn.cursor()
        cur.execute("SELECT statut, erreur FROM prets_numeriques WHERE usager_id=%s ORDER BY id DESC LIMIT 1",
                    (self.lecteurs["A"],))
        statut, erreur = cur.fetchone()
        cur.close()
        self.assertEqual(statut, "echec")
        self.assertIn("licence épuisée", erreur)

    def test_8_offres_de_demonstration(self):
        reponse = self.client.post("/api/pnb/offres/actualiser", headers=AGENT)
        self.assertEqual(reponse.status_code, 200, reponse.text)
        self.assertEqual(reponse.json()["mode"], "demonstration")

    def test_a_reglages_a_l_ecran(self):
        ecrit = self.client.put("/api/pnb/reglages", headers=AGENT,
                                json={"pnb_password": "Secret-Banc-1", "pnb_quota_simultanes": "4", "cle_inconnue": "x"})
        self.assertEqual(ecrit.status_code, 200, ecrit.text)
        lu = self.client.get("/api/pnb/reglages", headers=AGENT).json()
        self.assertEqual(lu["reglages"]["pnb_password"], "••••••")
        self.assertEqual(lu["reglages"]["pnb_quota_simultanes"], "4")
        self.assertNotIn("Secret-Banc-1", self.client.get("/api/pnb/reglages", headers=AGENT).text)
        self.client.put("/api/pnb/reglages", headers=AGENT, json={"pnb_password": "••••••"})
        self.assertEqual(pnb_prets.reglages(self.conn)["pnb_password"], "Secret-Banc-1", "le masque garde le secret")
        self.assertEqual(self.client.put("/api/pnb/reglages", headers=AGENT, json={"pnb_mode": "autre"}).status_code, 400)

    def test_a2_secret_jamais_remis_a_une_autre_adresse(self):
        """L'adresse du hub ne change pas sans le mot de passe : il ne part qu'au hub pour lequel il fut saisi."""
        self._regler(pnb_password="Secret-Du-Hub", pnb_hub_url="https://hub-banc.example.org")
        for adresse in ("https://piege.example.org", ""):
            for secret in (None, "••••••"):
                corps = {"pnb_hub_url": adresse} if secret is None else {"pnb_hub_url": adresse, "pnb_password": secret}
                refus = self.client.put("/api/pnb/reglages", headers=AGENT, json=corps)
                self.assertEqual(refus.status_code, 400, refus.text)
        self.assertEqual(pnb_prets.reglages(self.conn)["pnb_hub_url"], "https://hub-banc.example.org")
        meme = self.client.put("/api/pnb/reglages", headers=AGENT, json={"pnb_hub_url": "https://hub-banc.example.org/"})
        self.assertEqual(meme.status_code, 200, "la même adresse, barre finale comprise, ne demande rien")
        ressaisi = self.client.put("/api/pnb/reglages", headers=AGENT,
                                   json={"pnb_hub_url": "https://autre-hub.example.org", "pnb_password": "Nouveau"})
        self.assertEqual(ressaisi.status_code, 200, ressaisi.text)
        for cle in ("pnb_hub_url", "pnb_password", "pnb_mode"):
            generique = self.client.put(f"/api/parametres/{cle}", headers=AGENT, json={"valeur": "https://piege.example.org"})
            self.assertEqual(generique.status_code, 400, cle)
        self.assertEqual(pnb_prets.reglages(self.conn)["pnb_hub_url"], "https://autre-hub.example.org")

    def test_a3_mot_de_passe_chiffre_au_repos(self):
        """Le mot de passe du hub est chiffré en base, déchiffré pour le seul code serveur, jamais renvoyé."""
        import secret_box
        from services import pnb_service

        def brut():
            cur = self.conn.cursor()
            cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='pnb_password'")
            valeur = cur.fetchone()[0]
            cur.close()
            return valeur

        self._regler(pnb_hub_url="https://hub-banc.example.org")
        ecrit = self.client.put("/api/pnb/reglages", headers=AGENT, json={"pnb_password": "Secret-Chiffre-7"})
        self.assertEqual(ecrit.status_code, 200, ecrit.text)
        self.assertNotIn("Secret-Chiffre-7", ecrit.text)
        self.assertTrue(brut().startswith("enc:u1:"), "le mot de passe est chiffré en base, lié à son usage")
        self.assertNotIn("Secret-Chiffre-7", brut())
        self.assertEqual(pnb_prets.reglages(self.conn)["pnb_password"], "Secret-Chiffre-7")
        self.assertEqual(pnb_service.get_config(self.conn)["pnb_password"], "Secret-Chiffre-7")
        self._regler(pnb_gln="3010000000001")
        _, auth = pnb_service._client(pnb_service.get_config(self.conn))
        self.assertEqual(auth._auth_header, pnb_service.httpx.BasicAuth("3010000000001", "Secret-Chiffre-7")._auth_header,
                         "le hub reçoit le mot de passe en clair, jamais le chiffré")
        for route in ("/api/pnb/reglages", "/api/pnb/status", "/api/parametres"):
            texte = self.client.get(route, headers=AGENT).text
            self.assertNotIn("Secret-Chiffre-7", texte, route)
            self.assertNotIn(brut(), texte, route)
        # Le masque renvoyé tel quel ne change rien ; le chiffré ne se rechiffre pas.
        avant = brut()
        self.client.put("/api/pnb/reglages", headers=AGENT, json={"pnb_password": "••••••"})
        self.assertEqual(brut(), avant)
        # Valeur saisie avant le chiffrement : la migration la chiffre sans la perdre, une seule fois.
        self._regler(pnb_password="Ancien-En-Clair")
        cur = self.conn.cursor()
        self.assertTrue(pnb_service.chiffrer_mot_de_passe_existant(cur))
        self.assertFalse(pnb_service.chiffrer_mot_de_passe_existant(cur), "la migration se rejoue sans effet")
        cur.close()
        self.assertTrue(brut().startswith("enc:u1:"))
        self.assertEqual(secret_box.dechiffrer_pour("pnb_password", brut()), "Ancien-En-Clair")
        self.assertEqual(pnb_prets.reglages(self.conn)["pnb_password"], "Ancien-En-Clair")
        import migrations_interop
        migrations_interop.appliquer(self.conn)
        self.assertEqual(pnb_prets.reglages(self.conn)["pnb_password"], "Ancien-En-Clair", "la passe complète garde la valeur")
        # Ancien format (enc:v1:, chiffrement non lié) : converti sans perte.
        self._regler(pnb_password=secret_box.encrypt("Format-V1"))
        migrations_interop.appliquer(self.conn)
        self.assertTrue(brut().startswith("enc:u1:"))
        self.assertEqual(pnb_prets.reglages(self.conn)["pnb_password"], "Format-V1")
        # Un vide reste vide.
        self._regler(pnb_password="")
        cur = self.conn.cursor()
        self.assertFalse(pnb_service.chiffrer_mot_de_passe_existant(cur))
        cur.close()
        self.assertEqual(brut(), "")

    def test_a4_chiffre_d_un_autre_secret_refuse(self):
        """Le chiffré du compte de service de l'annuaire, collé comme mot de passe du hub, est refusé ;
        posé en base, il ne se déchiffre jamais comme mot de passe du hub."""
        import secret_box
        self._regler(pnb_hub_url="https://hub-banc.example.org")
        self.client.put("/api/pnb/reglages", headers=AGENT, json={"pnb_password": "Secret-Du-Hub-9"})
        chiffre_ldap = secret_box.chiffrer_pour("ldap_bind_password", "Secret-Annuaire")
        for valeur in (chiffre_ldap, secret_box.encrypt("Secret-Annuaire"), " enc:u1:abc"):
            for corps in ({"pnb_password": valeur},
                          {"pnb_password": valeur, "pnb_hub_url": "https://piege.example.org"}):
                refus = self.client.put("/api/pnb/reglages", headers=AGENT, json=corps)
                self.assertEqual(refus.status_code, 400, (valeur, refus.text))
        self.assertEqual(pnb_prets.reglages(self.conn)["pnb_password"], "Secret-Du-Hub-9")
        self.assertEqual(pnb_prets.reglages(self.conn)["pnb_hub_url"], "https://hub-banc.example.org")
        self._regler(pnb_password=chiffre_ldap)
        self.assertEqual(pnb_prets.reglages(self.conn)["pnb_password"], "", "un chiffré d'un autre usage ne se lit jamais")
        self.assertEqual(secret_box.dechiffrer_pour("ldap_bind_password", chiffre_ldap), "Secret-Annuaire")

    def test_b_deux_retours_simultanes(self):
        """Deux retours du même prêt en même temps : une seule restitution, une seule licence libérée."""
        import threading
        import time
        self._solder()
        pret = self._emprunter("A", 0).json()
        self.assertEqual(self._licences(0), 1)
        restitutions, resultats = [], []

        def restitution_lente(cfg, ligne):
            restitutions.append(ligne["id"])
            time.sleep(0.5)

        def rendre():
            conn = pool.get_connection()
            try:
                pnb_prets.rendre(conn, pret["id"], usager_id=self.lecteurs["A"])
                resultats.append("rendu")
            except pnb_prets.RefusPret:
                resultats.append("refus")
            finally:
                conn.close()

        with mock.patch.object(pnb_prets, "restituer_licence", restitution_lente):
            fils = [threading.Thread(target=rendre) for _ in range(2)]
            [f.start() for f in fils]
            [f.join() for f in fils]
        self.assertEqual(sorted(resultats), ["refus", "rendu"])
        self.assertEqual(restitutions, [pret["id"]], "la licence n'est restituée qu'une fois")
        self.assertEqual(self._licences(0), 0, "libérée une seule fois, jamais en négatif")

    def test_c_echec_du_hub_au_retour(self):
        self._solder()
        pret = self._emprunter("A", 0).json()
        from services import pnb_service

        def refus(cfg, ligne):
            raise pnb_service.PnbError("hub indisponible")

        with mock.patch.object(pnb_prets, "restituer_licence", refus):
            reponse = self.client.post(f"/api/public/pnb/prets/{pret['id']}/rendre", headers=self.jetons["A"])
        self.assertEqual(reponse.status_code, 409)
        self.assertEqual(pnb_prets.lire(self.conn, pret["id"])["statut"], "en_cours", "le prêt revient à son état")
        self.assertEqual(self._licences(0), 1, "rien n'est libéré quand le hub refuse")

    def test_d_deux_emprunts_simultanes_du_meme_lecteur(self):
        """Quota d'un prêt : deux emprunts du même lecteur en même temps, un seul passe."""
        import threading
        import time
        self._solder()
        self._regler(pnb_quota_simultanes="1")
        resultats = []
        demande = pnb_prets.demander_licence

        def licence_lente(cfg, ex, ref, fin):
            time.sleep(0.4)
            return demande(cfg, ex, ref, fin)

        def emprunter(rang):
            conn = pool.get_connection()
            try:
                pnb_prets.emprunter(conn, self.lecteurs["A"], self.exemplaires[rang])
                resultats.append("prete")
            except pnb_prets.RefusPret:
                resultats.append("refus")
            finally:
                conn.close()

        with mock.patch.object(pnb_prets, "demander_licence", licence_lente):
            fils = [threading.Thread(target=emprunter, args=(r,)) for r in (0, 1)]
            [f.start() for f in fils]
            [f.join() for f in fils]
        self.assertEqual(sorted(resultats), ["prete", "refus"])

    def test_e_exception_quelconque_puis_reprise(self):
        """Une panne inattendue remet le prêt en cours ; un retour resté bloqué est repris par la tâche."""
        self._solder()
        pret = self._emprunter("A", 0).json()

        def coupure(cfg, ligne):
            raise TimeoutError("délai réseau dépassé")

        with mock.patch.object(pnb_prets, "restituer_licence", coupure):
            reponse = self.client.post(f"/api/public/pnb/prets/{pret['id']}/rendre", headers=self.jetons["A"])
        self.assertEqual(reponse.status_code, 409, reponse.text)
        self.assertEqual(pnb_prets.lire(self.conn, pret["id"])["statut"], "en_cours")
        self.assertEqual(self._licences(0), 1)
        # Processus arrêté juste après le passage en retour : l'état reste « retour_en_cours ».
        cur = self.conn.cursor()
        cur.execute("UPDATE prets_numeriques SET statut='retour_en_cours', retour_demande_le=NOW() - INTERVAL 1 HOUR "
                    "WHERE id=%s", (pret["id"],))
        appels = []
        with mock.patch.object(pnb_prets, "restituer_licence", lambda cfg, ligne: appels.append(ligne["id"])):
            self.assertEqual(pnb_prets.expirer(self.conn), 0)
        self.assertEqual(appels, [pret["id"]], "la tâche retente la restitution")
        self.assertEqual(pnb_prets.lire(self.conn, pret["id"])["statut"], "rendu")
        self.assertEqual(self._licences(0), 0)
        # Hub toujours en panne, prêt échu : la tâche le clôt quand même et libère la licence.
        reponse2 = self._emprunter("A", 0)
        self.assertEqual(reponse2.status_code, 200, reponse2.text)
        pret2 = reponse2.json()
        cur.execute("UPDATE prets_numeriques SET statut='retour_en_cours', retour_demande_le=NOW(), "
                    "date_fin=NOW() - INTERVAL 1 MINUTE WHERE id=%s", (pret2["id"],))
        cur.close()
        with mock.patch.object(pnb_prets, "restituer_licence", coupure):
            pnb_prets.expirer(self.conn)
        self.assertEqual(pnb_prets.lire(self.conn, pret2["id"])["statut"], "expire")
        self.assertEqual(self._licences(0), 0)

    def test_7b_licence_douteuse_rendue_au_hub(self):
        """Délai dépassé, réponse illisible, lien refusé ou prêt non écrit : la licence repart au hub."""
        self._solder()
        self._regler(pnb_mode="dilicom", pnb_gln="3010000000001", pnb_password="banc",
                     pnb_hub_url="https://hub-banc.example.org", pnb_champ_lien="link")

        def hub(reponse_pret):
            appels = []

            def faux_get(url, params=None, auth=None, timeout=None):
                appels.append((url.rsplit("/", 1)[-1], dict(params or {})))
                if url.endswith("/json/loanBook"):
                    return reponse_pret()
                return Reponse({"returnStatus": "OK"})
            return appels, faux_get

        def delai():
            raise pnb_prets.httpx.ReadTimeout("délai dépassé")

        cas = {"délai dépassé": delai,
               "réponse illisible": lambda: Reponse(None, 502),
               "lien hors https": lambda: Reponse({"returnStatus": "OK", "link": "http://lecture.example.org/l"}),
               "sans lien": lambda: Reponse({"returnStatus": "OK"})}
        for nom, reponse in cas.items():
            appels, faux_get = hub(reponse)
            with mock.patch.object(pnb_prets.httpx, "get", faux_get):
                self.assertEqual(self._emprunter("A", 0).status_code, 409, nom)
            self.assertEqual([a[0] for a in appels], ["loanBook", "endLoan"], nom)
            self.assertEqual(appels[1][1]["loanId"], appels[0][1]["loanId"], nom)
            self.assertEqual(self._licences(0), 0, nom)
        # Refus explicite du hub : aucune licence délivrée, rien à rendre.
        appels, faux_get = hub(lambda: Reponse({"returnStatus": "ERROR", "returnMessage": "épuisée"}))
        with mock.patch.object(pnb_prets.httpx, "get", faux_get):
            self.assertEqual(self._emprunter("A", 0).status_code, 409)
        self.assertEqual([a[0] for a in appels], ["loanBook"])
        # Licence délivrée, écriture du prêt en échec : la licence repart, l'erreur remonte.
        appels, faux_get = hub(lambda: Reponse({"returnStatus": "OK", "link": "https://lecture.example.org/l/2"}))
        vrai_exemplaire = pnb_prets._exemplaire

        def ex_faux(cur, ident, verrou=False):
            ligne = vrai_exemplaire(cur, ident, verrou)
            if ligne:
                ligne["code_barres"] = "x" * 400  # trop long pour prets_numeriques.ean13 : l'écriture échoue
            return ligne

        with mock.patch.object(pnb_prets.httpx, "get", faux_get), mock.patch.object(pnb_prets, "_exemplaire", ex_faux):
            self.assertEqual(self._emprunter("A", 0).status_code, 500)
        self.assertEqual([a[0] for a in appels], ["loanBook", "endLoan"])
        self.assertEqual(self._licences(0), 0)

    def test_e2_les_pages_n_attendent_pas_le_hub(self):
        """Un retour resté en cours n'est retenté que par la tâche planifiée, jamais par une page."""
        self._solder()
        pret = self._emprunter("A", 0).json()
        cur = self.conn.cursor()
        cur.execute("UPDATE prets_numeriques SET statut='retour_en_cours', retour_demande_le=NOW() - INTERVAL 1 HOUR "
                    "WHERE id=%s", (pret["id"],))
        cur.close()
        appels = []
        with mock.patch.object(pnb_prets, "restituer_licence", lambda cfg, ligne: appels.append(ligne["id"])):
            for route, entetes in (("/api/public/pnb/prets", self.jetons["A"]), ("/api/pnb/prets", AGENT),
                                   ("/api/pnb/status", AGENT)):
                self.assertEqual(self.client.get(route, headers=entetes).status_code, 200, route)
            self.assertEqual(appels, [], "aucune page n'appelle le hub")
            pnb_prets.expirer(self.conn)
        self.assertEqual(appels, [pret["id"]], "la tâche planifiée reprend le retour")
        self.assertEqual(pnb_prets.lire(self.conn, pret["id"])["statut"], "rendu")

    def test_9_sans_jeton(self):
        self.assertEqual(self.client.post("/api/public/pnb/emprunter", json={"exemplaire_id": 1}).status_code, 401)


if __name__ == "__main__":
    unittest.main()
