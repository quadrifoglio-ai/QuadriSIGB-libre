"""Espace public numérique joué par l'API : poste, jeton, droits, réservation, impression, statistiques.

Le banc crée ses lignes, préfixées BANC-EPN, et les retire à la fin. Il rétablit les réglages du module.
Une petite file IPP tourne dans le processus du banc : elle décode réellement chaque requête.
Usage : python -m unittest test_kiosk_epn
"""
import datetime as dt
import http.server
import io
import os
import struct
import threading
import unittest

import bcrypt
import pikepdf
from fastapi.testclient import TestClient

import init_db
from auth import create_token
from db import pool
from main import app
from services import impression_ipp as ipp
from services import kiosk_service as ks
from services import rate_limit

ADMIN = {"Authorization": "Bearer " + create_token(
    {"sub": "1", "login": "banc", "role": "admin_general", "permissions": {}})}
AGENT = {"Authorization": "Bearer " + create_token(
    {"sub": "2", "login": "banc2", "role": "user", "permissions": {"circulation": True}})}
MOT = "Banc-Epn-2026"
EMPREINTE_MOT = bcrypt.hashpw(MOT.encode(), bcrypt.gensalt(rounds=4)).decode()


def pdf(pages=3) -> bytes:
    sortie = io.BytesIO()
    with pikepdf.new() as document:
        for _ in range(pages):
            document.add_blank_page()
        document.save(sortie)
    return sortie.getvalue()


class FileIPP(http.server.BaseHTTPRequestHandler):
    """Répond comme une file CUPS et garde ce qu'elle a reçu."""
    recus: list = []
    refuser = False
    etat_travail = 9

    def log_message(self, *args):
        pass

    def do_POST(self):
        corps = self.rfile.read(int(self.headers["Content-Length"]))
        operation = struct.unpack(">H", corps[2:4])[0]
        attributs, position = {}, 8
        document = b""
        while True:
            tag = corps[position]
            position += 1
            if tag == 3:
                document = corps[position:]
                break
            if tag < 0x10:
                continue
            lg = struct.unpack(">H", corps[position:position + 2])[0]
            nom = corps[position + 2:position + 2 + lg].decode()
            position += 2 + lg
            lg = struct.unpack(">H", corps[position:position + 2])[0]
            valeur = corps[position + 2:position + 2 + lg]
            position += 2 + lg
            attributs[nom] = struct.unpack(">i", valeur)[0] if tag == 0x21 else valeur.decode()
        type(self).recus.append({"operation": operation, "attributs": attributs, "document": document})
        statut = 0x0400 if type(self).refuser else 0
        reponse = struct.pack(">BBHI", 1, 1, statut, 1) + b"\x01"
        reponse += ipp._texte(ipp.T_CHARSET, "attributes-charset", "utf-8")
        if statut:
            reponse += ipp._texte(0x41, "status-message", "bac vide")
        elif operation == ipp.OP_PRINT_JOB:
            reponse += b"\x02" + ipp._entier("job-id", 4242)
        elif operation == ipp.OP_GET_JOB_ATTRIBUTES:
            reponse += b"\x02" + ipp._attribut(ipp.T_ENUM, "job-state", struct.pack(">i", type(self).etat_travail))
        elif operation == ipp.OP_GET_PRINTER_ATTRIBUTES:
            reponse += b"\x04" + ipp._texte(ipp.T_NOM, "printer-name", "banc")
            reponse += ipp._attribut(ipp.T_ENUM, "printer-state", struct.pack(">i", 3))
        reponse += b"\x03"
        self.send_response(200)
        self.send_header("Content-Type", "application/ipp")
        self.send_header("Content-Length", str(len(reponse)))
        self.end_headers()
        self.wfile.write(reponse)


class Epn(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.conn = pool.get_connection()
        cls.conn._cnx.autocommit = True
        init_db.add_kiosk_tables(cls.conn)
        init_db.add_kiosk_tables(cls.conn)   # rejouée : la migration ne change plus rien
        cur = cls.conn.cursor()
        cur.execute("SELECT cle, valeur FROM parametres_globaux WHERE cle LIKE 'kiosk\\_%' OR cle='cas_actif'")
        cls.reglages_avant = cur.fetchall()
        cur.execute("UPDATE parametres_globaux SET valeur='1' WHERE cle='kiosk_actif'")
        for cle, (defaut, _) in ks.REGLAGES.items():
            cur.execute("UPDATE parametres_globaux SET valeur=%s WHERE cle=%s", (str(defaut), cle))
        cle = os.urandom(6).hex()
        cls.suffixe = cle
        cur.execute("INSERT INTO sites (code, nom) VALUES (%s,'BANC-EPN')", (f"E{cle}",))
        cls.site = cur.lastrowid
        cur.execute("INSERT INTO types_abonnement (nom, minutes_internet_jour, minutes_internet_semaine) "
                    "VALUES (%s, 900, 3000)", (f"BANC-EPN-{cle}",))
        cls.categorie = cur.lastrowid
        cur.execute("INSERT INTO types_abonnement (nom, minutes_internet_jour, minutes_internet_semaine, kiosk_acces) "
                    "VALUES (%s, 900, 3000, 0)", (f"BANC-EPN-FERMEE-{cle}",))
        cls.categorie_fermee = cur.lastrowid
        cls.usagers, cls.numeros = {}, {}
        jour = dt.date.today()
        for nom, age, categorie in (("adulte", 40, cls.categorie), ("adulte2", 35, cls.categorie),
                                    ("ado", 15, cls.categorie), ("enfant", 9, cls.categorie),
                                    ("sansage", None, cls.categorie), ("ferme", 40, cls.categorie_fermee)):
            numero = f"E{cle}{nom[:3]}{nom[-1]}"
            naissance = jour.replace(year=jour.year - age, day=1) if age else None
            cur.execute("INSERT INTO usagers (numero, nom, prenom, actif, sip2_pin, date_naissance, type_abonnement_id) "
                        "VALUES (%s,%s,'Banc',1,%s,%s,%s)", (numero, f"BANC-EPN-{nom}", EMPREINTE_MOT, naissance, categorie))
            cls.usagers[nom], cls.numeros[nom] = cur.lastrowid, numero
        cls.postes = {}
        for nom, mode, profil in (("mixte", "mixte", "adulte"), ("resa", "reservation", "adulte"),
                                  ("libre", "libre", "adulte"), ("jeune", "libre", "enfant")):
            mac = "02:%02x:%s:%s:%s:%02x" % (len(nom), cle[:2], cle[2:4], cle[4:6], ord(nom[0]))
            cur.execute("INSERT INTO kiosk_postes (nom, adresse_ip, adresse_mac, site_id, profil_filtrage, mode_acces) "
                        "VALUES (%s,%s,%s,%s,%s,%s)", (f"BANC-EPN-{nom}", f"10.9.{len(nom)}.{ord(nom[0])}", mac,
                                                       cls.site, profil, mode))
            cls.postes[nom] = {"id": cur.lastrowid, "mac": mac}
        # Chaque poste reçoit son secret à l'enrôlement, jamais la même chose qu'un autre.
        cls.cles = {}
        for nom, poste in cls.postes.items():
            code = cls.client.post(f"/api/kiosk/postes/{poste['id']}/enrolement", headers=ADMIN).json()["code"]
            cls.cles[nom] = {"X-Kiosk-Cle": cls.client.post("/api/kiosk/poste/enroler", json={"code": code}).json()["secret"]}
        cls.cle = cls.cles["mixte"]
        cls.cle_filtrage = {"X-Kiosk-Filtrage": cls.client.post("/api/kiosk/cle-filtrage", headers=ADMIN).json()["cle"]}
        cls.serveur = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FileIPP)
        threading.Thread(target=cls.serveur.serve_forever, daemon=True).start()
        cls.url_file = f"ipp://127.0.0.1:{cls.serveur.server_address[1]}/printers/banc"

    @classmethod
    def tearDownClass(cls):
        cls.serveur.shutdown()
        cur = cls.conn.cursor()
        ids = list(cls.usagers.values())
        marques = ",".join(["%s"] * len(ids))
        postes = [p["id"] for p in cls.postes.values()]
        marques_p = ",".join(["%s"] * len(postes))
        cur.execute(f"DELETE FROM kiosk_logs WHERE usager_id IN ({marques}) OR poste_id IN ({marques_p}) "
                    "OR numero_carte LIKE %s", ids + postes + [f"E{cls.suffixe}%"])
        cur.execute(f"DELETE FROM kiosk_reservations WHERE usager_id IN ({marques})", ids)
        cur.execute(f"DELETE FROM kiosk_impressions WHERE usager_id IN ({marques})", ids)
        cur.execute(f"DELETE FROM cas_tickets WHERE usager_id IN ({marques})", ids)
        cur.execute("DELETE FROM cas_services WHERE nom='BANC-EPN'")
        cur.execute(f"DELETE FROM usagers WHERE id IN ({marques})", ids)
        cur.execute(f"DELETE FROM kiosk_postes WHERE id IN ({marques_p})", postes)
        cur.execute("DELETE FROM kiosk_profils WHERE code LIKE 'banc%'")
        cur.execute("DELETE FROM types_abonnement WHERE id IN (%s,%s)", (cls.categorie, cls.categorie_fermee))
        cur.execute("DELETE FROM sites WHERE id=%s", (cls.site,))
        cur.execute("DELETE FROM parametres_globaux WHERE cle LIKE 'kiosk\\_%' AND cle<>'kiosk_actif'")
        for cle, valeur in cls.reglages_avant:
            cur.execute("REPLACE INTO parametres_globaux (cle, valeur) VALUES (%s,%s)", (cle, valeur))
        cls.conn.close()

    def setUp(self):
        rate_limit._buckets.clear()
        cur = self.conn.cursor()
        ids = list(self.usagers.values())
        marques = ",".join(["%s"] * len(ids))
        cur.execute(f"DELETE FROM kiosk_sessions WHERE usager_id IN ({marques})", ids)
        cur.execute(f"DELETE FROM kiosk_reservations WHERE usager_id IN ({marques})", ids)
        cur.execute(f"DELETE FROM kiosk_logs WHERE numero_carte LIKE %s", (f"E{self.suffixe}%",))
        cur.execute("UPDATE kiosk_postes SET statut='libre' WHERE id IN (%s,%s,%s,%s)",
                    tuple(p["id"] for p in self.postes.values()))
        for cle, (defaut, _) in ks.REGLAGES.items():
            cur.execute("UPDATE parametres_globaux SET valeur=%s WHERE cle=%s", (str(defaut), cle))

    def _un(self, requete, *params):
        cur = self.conn.cursor()
        cur.execute(requete, params)
        ligne = cur.fetchone()
        cur.close()
        return ligne

    def _sql(self, requete, *params):
        cur = self.conn.cursor()
        cur.execute(requete, params)
        cur.close()

    def _ouvrir(self, qui="adulte", poste="mixte", **autres):
        return self.client.post("/api/kiosk/poste/ouvrir", headers=self.cles[poste], json={
            "numero_carte": self.numeros[qui], "mot_de_passe": MOT, **autres})

    def _lecteur(self, qui="adulte"):
        reponse = self.client.post("/api/public/auth/login", json={"numero": self.numeros[qui], "pin": MOT})
        self.assertEqual(reponse.status_code, 200, reponse.text)
        return {"Authorization": "Bearer " + reponse.json()["access_token"]}

    def _reglages(self, **valeurs):
        reponse = self.client.put("/api/kiosk/reglages", headers=ADMIN, json={"valeurs": valeurs})
        self.assertEqual(reponse.status_code, 200, reponse.text)

    def _maintenant(self):
        return ks.maintenant(ks.lire_reglages(self.conn))

    def _demain(self):
        return (self._maintenant() + dt.timedelta(days=1)).date().isoformat()

    # ── Le trou fermé ────────────────────────────────────────────────────────

    def test_01_sans_cle_ni_jeton_rien_ne_passe(self):
        c = self.client
        self.assertEqual(c.post("/api/kiosk/poste/ouvrir", json={
            "numero_carte": self.numeros["adulte"], "mot_de_passe": MOT, "mac": self.postes["mixte"]["mac"]}).status_code, 403)
        self.assertEqual(c.post("/api/kiosk/poste/ouvrir", headers={"X-Kiosk-Cle": "fausse"}, json={
            "numero_carte": self.numeros["adulte"], "mot_de_passe": MOT, "mac": self.postes["mixte"]["mac"]}).status_code, 403)
        # L'adresse MAC, qui se lit et s'imite, n'ouvre rien.
        self.assertEqual(c.get("/api/kiosk/poste/etat", params={"mac": self.postes["mixte"]["mac"]}).status_code, 403)
        self.assertEqual(c.get("/api/kiosk/postes-config").status_code, 403)
        # Le secret d'un poste ne vaut pas clé du filtrage, ni l'inverse.
        self.assertEqual(c.get("/api/kiosk/postes-config", headers={"X-Kiosk-Filtrage": self.cle["X-Kiosk-Cle"]}).status_code, 403)
        self.assertEqual(c.get("/api/kiosk/poste/etat", headers={"X-Kiosk-Cle": self.cle_filtrage["X-Kiosk-Filtrage"]}).status_code, 403)
        self.assertEqual(c.post("/api/kiosk/sessions", json={"poste_id": 1, "usager_id": 1}).status_code, 401)
        self.assertEqual(c.post("/api/kiosk/auth", json={"numero_carte": "x", "mot_de_passe": "y"}).status_code, 401)
        ouverte = self._ouvrir()
        self.assertEqual(ouverte.status_code, 200, ouverte.text)
        sid = ouverte.json()["id"]
        # Connaître le numéro ne suffit plus.
        self.assertEqual(c.post(f"/api/kiosk/sessions/{sid}/terminer").status_code, 403)
        self.assertEqual(c.post(f"/api/kiosk/sessions/{sid}/terminer", headers={"X-Kiosk-Session": "faux"}).status_code, 403)
        self.assertEqual(c.post(f"/api/kiosk/sessions/{sid}/terminer", headers=AGENT).status_code, 403)
        self.assertEqual(c.post(f"/api/kiosk/sessions/{sid}/terminer",
                                headers={"Authorization": "Bearer " + ouverte.json()["jeton_lecteur"]}).status_code, 403)
        self.assertEqual(c.post("/api/kiosk/heartbeat").status_code, 403)
        self.assertFalse(c.post("/api/kiosk/heartbeat", headers={"X-Kiosk-Session": "faux"}).json()["active"])
        self.assertFalse(c.post("/api/kiosk/heartbeat", json={"session_id": sid},
                                headers={"X-Kiosk-Session": "faux"}).json()["active"])
        self.assertEqual(self._un("SELECT statut FROM kiosk_sessions WHERE id=%s", sid)[0], "en_cours")
        # Un jeton d'une autre session ne vaut pas pour celle-ci.
        autre = self._ouvrir("adulte2", "libre")
        refus = c.post(f"/api/kiosk/sessions/{sid}/terminer", headers={"X-Kiosk-Session": autre.json()["jeton"]})
        self.assertEqual(refus.status_code, 403)

    def test_02_le_poste_ouvre_vit_et_ferme_sa_session(self):
        c = self.client
        ouverte = self._ouvrir(duree_minutes=30)
        self.assertEqual(ouverte.status_code, 200, ouverte.text)
        corps = ouverte.json()
        self.assertEqual(corps["duree_minutes"], 30)
        self.assertEqual(self._un("SELECT statut FROM kiosk_postes WHERE id=%s", self.postes["mixte"]["id"])[0], "occupe")
        en_tete = {"X-Kiosk-Session": corps["jeton"]}
        vie = c.post("/api/kiosk/heartbeat", headers=en_tete).json()
        self.assertTrue(vie["active"])
        self.assertLessEqual(vie["minutes_restantes"], 30)
        # Le jeton ne vit en base que sous forme d'empreinte.
        self.assertEqual(self._un("SELECT jeton_hash FROM kiosk_sessions WHERE id=%s", corps["id"])[0], ks.empreinte(corps["jeton"]))
        # Un second lecteur trouve le poste occupé.
        self.assertEqual(self._ouvrir("adulte2").status_code, 409)
        # Le poste redémarre : le même lecteur reprend, l'ancien jeton meurt.
        reprise = self._ouvrir()
        self.assertTrue(reprise.json()["reprise"])
        self.assertFalse(c.post("/api/kiosk/heartbeat", headers=en_tete).json()["active"])
        en_tete = {"X-Kiosk-Session": reprise.json()["jeton"]}
        fin = c.post(f"/api/kiosk/sessions/{corps['id']}/terminer", headers=en_tete)
        self.assertEqual(fin.status_code, 200, fin.text)
        self.assertEqual(self._un("SELECT statut FROM kiosk_postes WHERE id=%s", self.postes["mixte"]["id"])[0], "libre")
        self.assertFalse(c.post("/api/kiosk/heartbeat", headers=en_tete).json()["active"])
        self.assertGreaterEqual(self._un("SELECT COUNT(*) FROM kiosk_logs WHERE session_id=%s AND type_evenement='deconnexion'", corps["id"])[0], 1)

    def test_02b_carte_d_une_autre_bibliotheque_du_reseau(self):
        from routers.kiosk_router import _identifier_lecteur
        usager = self._un("SELECT id FROM usagers WHERE numero=%s", self.numeros["adulte"])[0]
        carte = f"E{self.suffixe}rc"
        self._sql("INSERT INTO usager_cartes (usager_id, numero, actif) VALUES (%s,%s,1)", usager, carte)
        self.addCleanup(self._sql, "DELETE FROM usager_cartes WHERE numero=%s", carte)
        self.assertEqual(_identifier_lecteur(self.conn, carte, MOT, ks.lire_reglages(self.conn)), usager)
        self._sql("UPDATE usager_cartes SET actif=0 WHERE numero=%s", carte)
        with self.assertRaises(Exception):
            _identifier_lecteur(self.conn, carte, MOT, ks.lire_reglages(self.conn))

    def test_03_essais_repetes_freines_et_journalises(self):
        for _ in range(5):
            self.assertEqual(self.client.post("/api/kiosk/poste/ouvrir", headers=self.cle, json={
                "numero_carte": self.numeros["adulte"], "mot_de_passe": "faux"
            }).status_code, 401)
        self.assertEqual(self._ouvrir().status_code, 429)
        self.assertEqual(self._un("SELECT COUNT(*) FROM kiosk_logs WHERE numero_carte=%s AND type_evenement='echec_auth'",
                                  self.numeros["adulte"])[0], 5)
        inconnue = self.client.post("/api/kiosk/poste/ouvrir", headers=self.cle, json={
            "numero_carte": f"E{self.suffixe}zz", "mot_de_passe": "x"})
        fausse = self.client.post("/api/kiosk/poste/ouvrir", headers=self.cle, json={
            "numero_carte": self.numeros["ado"], "mot_de_passe": "x"})
        self.assertEqual(inconnue.json()["detail"], fausse.json()["detail"])   # la réponse ne révèle pas les cartes

    def _ouvrir_par_agent(self, poste="mixte", qui="adulte"):
        ouverte = self.client.post("/api/kiosk/sessions", headers=ADMIN, json={
            "poste_id": self.postes[poste]["id"], "usager_id": self.usagers[qui], "duree_minutes": 20})
        self.assertEqual(ouverte.status_code, 200, ouverte.text)
        return ouverte.json()

    def _saisir_code(self, code, poste="mixte"):
        return self.client.post("/api/kiosk/poste/code", headers=self.cles[poste], json={"code": code})

    def _etat(self, poste="mixte", **params):
        return self.client.get("/api/kiosk/poste/etat", headers=self.cles[poste], params=params)

    def test_04_agent_ouvre_le_lecteur_saisit_le_code(self):
        ouverte = self._ouvrir_par_agent()
        self.assertNotIn("jeton", ouverte)
        self.assertRegex(ouverte["code_poste"], r"^\d{6}$")
        self.assertEqual(ouverte["code_valable_minutes"], 5)
        # La base ne garde que l'empreinte du code, et la session n'a aucun jeton avant la saisie.
        hache, jeton_hash = self._un("SELECT code_hash, jeton_hash FROM kiosk_sessions WHERE id=%s", ouverte["id"])
        self.assertNotIn(ouverte["code_poste"], hache)
        self.assertIsNone(jeton_hash)
        self.assertTrue(self._etat().json()["attente_code"])
        remise = self._saisir_code(ouverte["code_poste"])
        self.assertEqual(remise.status_code, 200, remise.text)
        corps = remise.json()
        self.assertEqual(corps["id"], ouverte["id"])
        self.assertEqual(corps["usager"]["numero"], self.numeros["adulte"])
        vie = self.client.post("/api/kiosk/heartbeat", headers={"X-Kiosk-Session": corps["jeton"]}).json()
        self.assertTrue(vie["active"])
        portail = self.client.get("/api/public/kiosk/etat", headers={"Authorization": "Bearer " + corps["jeton_lecteur"]})
        self.assertEqual(portail.status_code, 200, portail.text)
        etat = self._etat().json()
        self.assertTrue(etat["occupe"])
        self.assertFalse(etat["attente_code"])
        self.assertEqual(self.client.post(f"/api/kiosk/sessions/{ouverte['id']}/terminer", headers=ADMIN).status_code, 200)

    def test_06_etat_du_poste_sans_aucun_jeton(self):
        # La session vient d'un agent, puis d'un lecteur : la réponse ne porte jamais de jeton ni de lecteur.
        for ouvrir in (self._ouvrir_par_agent, lambda: self._ouvrir().json()):
            session = ouvrir()
            for params in ({}, {"mac": self.postes["mixte"]["mac"]}, {"poste_id": self.postes["mixte"]["id"]}):
                reponse = self._etat(**params)
                self.assertEqual(reponse.status_code, 200, reponse.text)
                corps = reponse.json()
                for interdit in ("jeton", "jeton_lecteur", "session_a_reprendre", "usager", "secret", "code", "code_poste"):
                    self.assertNotIn(interdit, corps)
                self.assertNotIn("Bearer", reponse.text)
                self.assertNotIn("eyJ", reponse.text)
                self.assertNotIn(self.numeros["adulte"], reponse.text)
                self.assertNotIn("BANC-EPN-adulte", reponse.text)
                self.assertTrue(corps["occupe"])
            self.assertEqual(self.client.post(f"/api/kiosk/sessions/{session['id']}/terminer", headers=ADMIN).status_code, 200)

    def test_07_le_secret_d_un_poste_ne_parle_pas_pour_un_autre(self):
        autre = self.postes["libre"]
        # Le secret du poste « mixte » désigne ce poste, quels que soient l'adresse MAC et le numéro présentés.
        for params in ({"mac": autre["mac"]}, {"poste_id": autre["id"]}):
            self.assertEqual(self._etat("mixte", **params).json()["poste_id"], self.postes["mixte"]["id"])
        ouverte = self.client.post("/api/kiosk/poste/ouvrir", headers=self.cles["mixte"], json={
            "numero_carte": self.numeros["adulte"], "mot_de_passe": MOT, "mac": autre["mac"], "poste_id": autre["id"]})
        self.assertEqual(ouverte.status_code, 200, ouverte.text)
        self.assertEqual(self._un("SELECT poste_id FROM kiosk_sessions WHERE id=%s", ouverte.json()["id"])[0], self.postes["mixte"]["id"])
        self.assertEqual(self._un("SELECT statut FROM kiosk_postes WHERE id=%s", autre["id"])[0], "libre")
        # Le code d'une session ne vaut que sur son poste, et l'essai ne le consomme pas.
        sur_autre = self._ouvrir_par_agent("libre", "adulte2")
        self.assertEqual(self._saisir_code(sur_autre["code_poste"], "mixte").status_code, 403)
        self.assertEqual(self._saisir_code(sur_autre["code_poste"], "jeune").status_code, 403)
        self.assertEqual(self._saisir_code(sur_autre["code_poste"], "libre").status_code, 200)
        # Deux postes n'ont jamais le même secret.
        self.assertEqual(len({c["X-Kiosk-Cle"] for c in self.cles.values()}), len(self.cles))

    def test_08_code_deja_utilise_expire_ou_trop_essaye(self):
        ouverte = self._ouvrir_par_agent()
        self.assertEqual(self._saisir_code(ouverte["code_poste"]).status_code, 200)
        reutilise = self._saisir_code(ouverte["code_poste"])
        self.assertEqual(reutilise.status_code, 403)
        self.assertNotIn("jeton", reutilise.text.replace("jetons", ""))
        # Expiré : refusé, et un nouveau code remplace l'ancien.
        neuf = self.client.post(f"/api/kiosk/sessions/{ouverte['id']}/code", headers=ADMIN).json()
        self._sql("UPDATE kiosk_sessions SET code_expire=%s WHERE id=%s", self._maintenant() - dt.timedelta(seconds=1), ouverte["id"])
        self.assertEqual(self._saisir_code(neuf["code_poste"]).status_code, 403)
        self.assertIsNone(self._un("SELECT code_hash FROM kiosk_sessions WHERE id=%s", ouverte["id"])[0])
        self.assertEqual(self._saisir_code(neuf["code_poste"]).status_code, 403)
        # Un nouveau code fait mourir le précédent, et l'ancien jeton du poste quand il sert.
        premier = self.client.post(f"/api/kiosk/sessions/{ouverte['id']}/code", headers=ADMIN).json()["code_poste"]
        second = self.client.post(f"/api/kiosk/sessions/{ouverte['id']}/code", headers=ADMIN).json()["code_poste"]
        if premier != second:
            self.assertEqual(self._saisir_code(premier).status_code, 403)
        self.assertEqual(self._saisir_code(second).status_code, 200)
        # Trop d'essais : le code tombe, même juste.
        bon = self.client.post(f"/api/kiosk/sessions/{ouverte['id']}/code", headers=ADMIN).json()["code_poste"]
        faux = "000000" if bon != "000000" else "111111"
        for _ in range(ks.REGLAGES["kiosk_tentatives_max"][0]):
            self.assertEqual(self._saisir_code(faux).status_code, 403)
        self.assertEqual(self._saisir_code(bon).status_code, 403)
        # Le lecteur lui-même peut toujours reprendre avec sa carte, et un code en attente meurt alors.
        self.client.post(f"/api/kiosk/sessions/{ouverte['id']}/code", headers=ADMIN)
        self.assertTrue(self._ouvrir().json()["reprise"])
        self.assertIsNone(self._un("SELECT code_hash FROM kiosk_sessions WHERE id=%s", ouverte["id"])[0])
        self.assertEqual(self.client.post(f"/api/kiosk/sessions/{ouverte['id']}/code", headers=AGENT).status_code, 403)
        # Sans session en cours, aucun code ne passe.
        self.assertEqual(self.client.post(f"/api/kiosk/sessions/{ouverte['id']}/terminer", headers=ADMIN).status_code, 200)
        self.assertEqual(self._saisir_code(bon).status_code, 403)
        self.assertEqual(self.client.post(f"/api/kiosk/sessions/{ouverte['id']}/code", headers=ADMIN).status_code, 404)

    def test_09_enrolement_et_revocation(self):
        c, poste = self.client, self.postes["jeune"]
        self.assertEqual(c.post(f"/api/kiosk/postes/{poste['id']}/enrolement").status_code, 401)
        self.assertEqual(c.post(f"/api/kiosk/postes/{poste['id']}/enrolement", headers=AGENT).status_code, 403)
        self.assertEqual(c.delete(f"/api/kiosk/postes/{poste['id']}/secret", headers=AGENT).status_code, 403)
        self.assertEqual(c.post("/api/kiosk/postes/999999999/enrolement", headers=ADMIN).status_code, 404)
        self.assertEqual(c.post("/api/kiosk/poste/enroler", json={"code": "INVENTE000"}).status_code, 403)
        ancien = self.cles["jeune"]
        try:
            code = c.post(f"/api/kiosk/postes/{poste['id']}/enrolement", headers=ADMIN).json()["code"]
            # Le poste garde son secret tant qu'il n'a pas échangé le code.
            self.assertEqual(c.get("/api/kiosk/poste/etat", headers=ancien).status_code, 200)
            recu = c.post("/api/kiosk/poste/enroler", json={"code": code.lower()})
            self.assertEqual(recu.status_code, 200, recu.text)
            self.assertEqual(recu.json()["nom"], "BANC-EPN-jeune")
            secret = recu.json()["secret"]
            self.assertEqual(self._un("SELECT secret_hash FROM kiosk_postes WHERE id=%s", poste["id"])[0], ks.empreinte(secret))
            self.assertEqual(c.post("/api/kiosk/poste/enroler", json={"code": code}).status_code, 403)   # une seule fois
            self.assertEqual(c.get("/api/kiosk/poste/etat", headers=ancien).status_code, 403)
            neuf = {"X-Kiosk-Cle": secret}
            self.assertEqual(c.get("/api/kiosk/poste/etat", headers=neuf).json()["poste_id"], poste["id"])
            ligne = next(p for p in c.get("/api/kiosk/postes", headers=ADMIN).json() if p["id"] == poste["id"])
            self.assertEqual(ligne["enrole"], 1)
            self.assertNotIn("secret_hash", ligne)
            # Code expiré.
            expire = c.post(f"/api/kiosk/postes/{poste['id']}/enrolement", headers=ADMIN).json()["code"]
            self._sql("UPDATE kiosk_postes SET enrolement_expire=%s WHERE id=%s", self._maintenant() - dt.timedelta(seconds=1), poste["id"])
            self.assertEqual(c.post("/api/kiosk/poste/enroler", json={"code": expire}).status_code, 403)
            # Révocation : le secret tombe, la session en cours se ferme, son jeton meurt.
            ouverte = c.post("/api/kiosk/poste/ouvrir", headers=neuf, json={"numero_carte": self.numeros["enfant"], "mot_de_passe": MOT}).json()
            self.assertEqual(c.delete(f"/api/kiosk/postes/{poste['id']}/secret", headers=ADMIN).status_code, 200)
            self.assertEqual(c.get("/api/kiosk/poste/etat", headers=neuf).status_code, 403)
            self.assertEqual(c.post("/api/kiosk/poste/ouvrir", headers=neuf, json={"numero_carte": self.numeros["enfant"], "mot_de_passe": MOT}).status_code, 403)
            self.assertFalse(c.post("/api/kiosk/heartbeat", headers={"X-Kiosk-Session": ouverte["jeton"]}).json()["active"])
            self.assertEqual(self._un("SELECT statut FROM kiosk_sessions WHERE id=%s", ouverte["id"])[0], "terminee")
            ligne = next(p for p in c.get("/api/kiosk/postes", headers=ADMIN).json() if p["id"] == poste["id"])
            self.assertEqual(ligne["enrole"], 0)
            self.assertEqual(c.delete("/api/kiosk/postes/999999999/secret", headers=ADMIN).status_code, 404)
        finally:
            code = c.post(f"/api/kiosk/postes/{poste['id']}/enrolement", headers=ADMIN).json()["code"]
            self.cles["jeune"] = {"X-Kiosk-Cle": c.post("/api/kiosk/poste/enroler", json={"code": code}).json()["secret"]}

    def test_05_session_expiree_libere_le_poste(self):
        corps = self._ouvrir().json()
        passe = self._maintenant() - dt.timedelta(minutes=1)
        self._sql("UPDATE kiosk_sessions SET fin_prevue=%s, debut=%s WHERE id=%s", passe, passe - dt.timedelta(minutes=30), corps["id"])
        vie = self.client.post("/api/kiosk/heartbeat", headers={"X-Kiosk-Session": corps["jeton"]}).json()
        self.assertFalse(vie["active"])
        self.assertEqual(self._un("SELECT statut, minutes_utilisees FROM kiosk_sessions WHERE id=%s", corps["id"]), ("expiree", 30))
        self.assertEqual(self._un("SELECT statut FROM kiosk_postes WHERE id=%s", self.postes["mixte"]["id"])[0], "libre")

    # ── Profils et droits ────────────────────────────────────────────────────

    def test_10_profil_par_age_et_le_plus_strict_avec_le_poste(self):
        attendus = (("adulte", "mixte", "adulte"), ("ado", "resa", None), ("enfant", "libre", "enfant"))
        for qui, poste, code in attendus:
            if code:
                reponse = self._ouvrir(qui, poste)
                self.assertEqual(reponse.json()["profil_code"], code, reponse.text)
        ado = self.client.get(f"/api/kiosk/lecteurs/{self.usagers['ado']}", headers=ADMIN).json()
        self.assertEqual(ado["droits"]["profil"]["code"], "adolescent")
        self.assertEqual(ado["droits"]["profil_source"], "age")
        # Un adulte reste filtré sur le poste de l'espace jeunesse.
        adulte2 = self._ouvrir("adulte2", "jeune")
        self.assertEqual(adulte2.json()["profil_code"], "enfant", adulte2.text)
        # Le proxy lit le profil appliqué par poste, session comprise.
        config = self.client.get("/api/kiosk/postes-config", headers=self.cle_filtrage).json()
        par_ip = {c["adresse_ip"]: c for c in config}
        cur = self.conn.cursor()
        cur.execute("SELECT adresse_ip FROM kiosk_postes WHERE id=%s", (self.postes["libre"]["id"],))
        ligne = par_ip[cur.fetchone()[0]]
        cur.close()
        self.assertEqual(ligne["profil_applique"], "enfant")
        self.assertIn("adult", ligne["categories"])

    def test_11_categorie_et_fiche_designent_le_profil(self):
        sans_age = f"/api/kiosk/lecteurs/{self.usagers['sansage']}"
        self.assertEqual(self.client.get(sans_age, headers=ADMIN).json()["droits"]["profil_source"], "defaut")
        reponse = self.client.put(f"/api/kiosk/categories/{self.categorie}", headers=ADMIN, json={
            "kiosk_acces": True, "kiosk_profil_defaut": "adolescent", "minutes_internet_jour": 900,
            "minutes_internet_semaine": 3000})
        self.assertEqual(reponse.status_code, 200, reponse.text)
        droits = self.client.get(sans_age, headers=ADMIN).json()["droits"]
        self.assertEqual((droits["profil"]["code"], droits["profil_source"]), ("adolescent", "categorie"))
        fiche = self.client.put(f"{sans_age}/profil", headers=ADMIN, json={"profil_code": "enfant"})
        self.assertEqual(fiche.json()["droits"]["profil"]["code"], "enfant")
        self.assertEqual(self.client.put(f"{sans_age}/profil", headers=ADMIN, json={"profil_code": "inconnu"}).status_code, 400)
        self.client.put(f"{sans_age}/profil", headers=ADMIN, json={"profil_code": None})
        self.client.put(f"/api/kiosk/categories/{self.categorie}", headers=ADMIN, json={
            "kiosk_acces": True, "minutes_internet_jour": 900, "minutes_internet_semaine": 3000})

    def test_12_droits_par_categorie_et_par_age(self):
        refus = self._ouvrir("ferme")
        self.assertEqual(refus.status_code, 403, refus.text)
        self.assertIn("catégorie", refus.json()["detail"])
        profil = next(p for p in self.client.get("/api/kiosk/profils", headers=ADMIN).json() if p["code"] == "enfant")
        corps = {k: profil[k] for k in ("code", "libelle", "age_min", "age_max", "severite", "categories_bloquees",
                                        "pour_usager", "pour_poste", "sans_identification", "actif", "ordre")}
        adresse = f"/api/kiosk/profils/{profil['id']}"
        try:
            self.assertEqual(self.client.put(adresse, headers=ADMIN, json={**corps, "acces": False}).status_code, 200)
            self.assertEqual(self._ouvrir("enfant").status_code, 403)
            self.assertEqual(self.client.put(adresse, headers=ADMIN, json={**corps, "acces": True, "duree_max_minutes": 25}).status_code, 200)
            self.assertEqual(self._ouvrir("enfant", duree_minutes=120).json()["duree_minutes"], 25)
        finally:
            self.client.put(adresse, headers=ADMIN, json={**corps, "acces": True, "duree_max_minutes": profil["duree_max_minutes"]})

    def test_13_durees_reglables_de_15_minutes_a_3_heures(self):
        self._reglages(kiosk_duree_session=15)
        self.assertEqual(self._ouvrir().json()["duree_minutes"], 15)
        self._reglages(kiosk_duree_session=180)
        self.assertEqual(self._ouvrir("adulte2", "libre").json()["duree_minutes"], 180)
        trop = self.client.put("/api/kiosk/reglages", headers=ADMIN, json={"valeurs": {"kiosk_duree_session": 200}})
        self.assertEqual(trop.status_code, 400)
        hors = self._ouvrir("ado", "resa", duree_minutes=5)
        self.assertEqual(hors.status_code, 400)
        self.assertEqual(self.client.put("/api/kiosk/reglages", headers=AGENT, json={"valeurs": {}}).status_code, 403)
        self.assertEqual(self.client.put("/api/kiosk/reglages", headers=ADMIN, json={"valeurs": {"inconnu": 1}}).status_code, 400)

    def test_14_quota_regle_a_l_ecran_plafonne_la_session(self):
        adresse = f"/api/kiosk/categories/{self.categorie}"
        self.assertEqual(self.client.put(adresse, headers=ADMIN, json={
            "kiosk_acces": True, "minutes_internet_jour": 20, "minutes_internet_semaine": 3000}).status_code, 200)
        try:
            self.assertEqual(self._ouvrir(duree_minutes=60).json()["duree_minutes"], 20)
            self._sql("UPDATE kiosk_sessions SET statut='terminee', minutes_utilisees=20, fin_effective=debut "
                      "WHERE usager_id=%s", self.usagers["adulte"])
            self._sql("UPDATE kiosk_postes SET statut='libre' WHERE id=%s", self.postes["mixte"]["id"])
            self.assertEqual(self._ouvrir().status_code, 409)
        finally:
            self.client.put(adresse, headers=ADMIN, json={
                "kiosk_acces": True, "minutes_internet_jour": 900, "minutes_internet_semaine": 3000})

    def test_15_prolongation_a_la_volee(self):
        corps = self._ouvrir(duree_minutes=15).json()
        adresse = f"/api/kiosk/sessions/{corps['id']}/prolonger"
        self.assertEqual(self.client.post(adresse, json={"minutes": 15}).status_code, 401)
        self.assertEqual(self.client.post(adresse, headers=AGENT, json={"minutes": 15}).status_code, 403)
        self.assertEqual(self.client.post(adresse, headers=ADMIN, json={"minutes": 0}).status_code, 400)
        avant = self.client.post("/api/kiosk/heartbeat", headers={"X-Kiosk-Session": corps["jeton"]}).json()["minutes_restantes"]
        accord = self.client.post(adresse, headers=ADMIN, json={"minutes": 45})
        self.assertEqual(accord.status_code, 200, accord.text)
        apres = self.client.post("/api/kiosk/heartbeat", headers={"X-Kiosk-Session": corps["jeton"]}).json()["minutes_restantes"]
        self.assertGreaterEqual(apres - avant, 44)
        self.assertEqual(self._un("SELECT COUNT(*) FROM kiosk_logs WHERE session_id=%s AND type_evenement='prolongation'", corps["id"])[0], 1)
        # Le créneau réservé par un autre lecteur arrête la prolongation, sauf décision expresse.
        fin = self._un("SELECT fin_prevue FROM kiosk_sessions WHERE id=%s", corps["id"])[0]
        debut_r = fin + dt.timedelta(minutes=10)
        if debut_r.date() == fin.date() and (debut_r + dt.timedelta(minutes=15)).date() == fin.date():
            self._sql("INSERT INTO kiosk_reservations (poste_id, usager_id, site_id, date_resa, heure_debut, heure_fin) "
                      "VALUES (%s,%s,%s,%s,%s,%s)", self.postes["mixte"]["id"], self.usagers["adulte2"], self.site,
                      debut_r.date(), debut_r.time(), (debut_r + dt.timedelta(minutes=15)).time())
            self.assertEqual(self.client.post(adresse, headers=ADMIN, json={"minutes": 30}).status_code, 409)
            self.assertEqual(self.client.post(adresse, headers=ADMIN, json={"minutes": 30, "forcer": True}).status_code, 200)

    # ── Réservation par le lecteur ───────────────────────────────────────────

    def test_20_le_lecteur_reserve_depuis_son_compte(self):
        c = self.client
        lecteur, autre = self._lecteur(), self._lecteur("adulte2")
        dispo = c.get("/api/public/kiosk/disponibilites", headers=lecteur,
                      params={"site_id": self.site, "date": self._demain(), "duree": 60})
        self.assertEqual(dispo.status_code, 200, dispo.text)
        self.assertEqual({p["nom"] for p in dispo.json()["postes"]}, {"BANC-EPN-mixte", "BANC-EPN-resa"})
        self.assertEqual(dispo.json()["creneaux"][0]["postes_libres"], 2)
        creneau = {"site_id": self.site, "date_resa": self._demain(), "heure_debut": "10:00", "heure_fin": "11:00"}
        self.assertEqual(c.post("/api/public/kiosk/reservations", json=creneau).status_code, 401)
        premiere = c.post("/api/public/kiosk/reservations", headers=lecteur, json=creneau)
        self.assertEqual(premiere.status_code, 200, premiere.text)
        self.assertIn(premiere.json()["poste_id"], (self.postes["mixte"]["id"], self.postes["resa"]["id"]))
        self.assertEqual(self._un("SELECT origine FROM kiosk_reservations WHERE id=%s", premiere.json()["id"])[0], "portail")
        # Le même lecteur ne double pas son créneau ; le second lecteur reçoit l'autre poste.
        self.assertEqual(c.post("/api/public/kiosk/reservations", headers=lecteur, json=creneau).status_code, 409)
        seconde = c.post("/api/public/kiosk/reservations", headers=autre, json=creneau)
        self.assertEqual(seconde.status_code, 200, seconde.text)
        self.assertNotEqual(seconde.json()["poste_id"], premiere.json()["poste_id"])
        # Plus de poste : le troisième est refusé.
        self.assertEqual(c.post("/api/public/kiosk/reservations", headers=self._lecteur("ado"), json=creneau).status_code, 409)
        apres = c.get("/api/public/kiosk/disponibilites", headers=lecteur,
                      params={"site_id": self.site, "date": self._demain(), "duree": 60}).json()
        self.assertEqual(next(x for x in apres["creneaux"] if x["debut"] == "10:00")["postes_libres"], 0)
        # Le mien, et personne d'autre, s'annule depuis mon compte.
        self.assertEqual(c.delete(f"/api/public/kiosk/reservations/{premiere.json()['id']}", headers=autre).status_code, 404)
        self.assertEqual(c.delete(f"/api/public/kiosk/reservations/{premiere.json()['id']}", headers=lecteur).status_code, 200)
        etat = c.get("/api/public/kiosk/etat", headers=autre).json()
        self.assertEqual([r["id"] for r in etat["reservations"]], [seconde.json()["id"]])
        self.assertEqual(c.get("/api/public/kiosk/etat", headers=lecteur).json()["reservations"], [])

    def test_21_regles_de_reservation(self):
        c, lecteur = self.client, self._lecteur()
        adresse = "/api/public/kiosk/reservations"
        base = {"site_id": self.site, "date_resa": self._demain()}
        # Poste en libre accès : il ne se réserve pas.
        self.assertEqual(c.post(adresse, headers=lecteur, json={**base, "heure_debut": "10:00", "heure_fin": "11:00",
                                                                "poste_id": self.postes["libre"]["id"]}).status_code, 409)
        self.assertEqual(c.post(adresse, headers=lecteur, json={**base, "heure_debut": "10:00", "heure_fin": "10:05"}).status_code, 400)
        self.assertEqual(c.post(adresse, headers=lecteur, json={**base, "heure_debut": "10:00", "heure_fin": "14:00"}).status_code, 400)
        loin = (self._maintenant() + dt.timedelta(days=60)).date().isoformat()
        self.assertEqual(c.post(adresse, headers=lecteur, json={**base, "date_resa": loin, "heure_debut": "10:00", "heure_fin": "11:00"}).status_code, 400)
        hier = (self._maintenant() - dt.timedelta(days=1)).date().isoformat()
        self.assertEqual(c.post(adresse, headers=lecteur, json={**base, "date_resa": hier, "heure_debut": "10:00", "heure_fin": "11:00"}).status_code, 400)
        # Plafond par jour.
        self._reglages(kiosk_resa_max_jour=1)
        self.assertEqual(c.post(adresse, headers=lecteur, json={**base, "heure_debut": "10:00", "heure_fin": "11:00"}).status_code, 200)
        self.assertEqual(c.post(adresse, headers=lecteur, json={**base, "heure_debut": "14:00", "heure_fin": "15:00"}).status_code, 409)
        # Réservation fermée aux lecteurs, ouverte aux agents ; catégorie fermée refusée.
        self._reglages(kiosk_resa_active=0)
        self.assertEqual(c.post(adresse, headers=self._lecteur("adulte2"), json={**base, "heure_debut": "16:00", "heure_fin": "17:00"}).status_code, 409)
        par_agent = c.post("/api/kiosk/reservations", headers=ADMIN, json={
            **base, "usager_id": self.usagers["adulte2"], "heure_debut": "16:00", "heure_fin": "17:00"})
        self.assertEqual(par_agent.status_code, 200, par_agent.text)
        self._reglages(kiosk_resa_active=1)
        self.assertEqual(c.post(adresse, headers=self._lecteur("ferme"), json={**base, "heure_debut": "12:00", "heure_fin": "13:00"}).status_code, 403)
        # Horaires et fermeture du site.
        jour = dt.date.fromisoformat(base["date_resa"])
        self._sql("INSERT INTO horaires (site_id, jour_semaine, heure_ouverture, heure_fermeture) VALUES (%s,%s,'09:00','12:00')",
                  self.site, jour.isoweekday())
        try:
            self.assertEqual(c.post(adresse, headers=self._lecteur("ado"), json={**base, "heure_debut": "13:00", "heure_fin": "14:00"}).status_code, 409)
            creneaux = c.get("/api/public/kiosk/disponibilites", headers=lecteur, params={"site_id": self.site, "date": base["date_resa"], "duree": 60}).json()["creneaux"]
            self.assertEqual((creneaux[0]["debut"], creneaux[-1]["fin"]), ("09:00", "12:00"))
        finally:
            self._sql("DELETE FROM horaires WHERE site_id=%s", self.site)

    def _creneau_en_cours(self, qui, poste, avance=-5, duree=40):
        debut = self._maintenant() + dt.timedelta(minutes=avance)
        fin = debut + dt.timedelta(minutes=duree)
        if fin.date() != debut.date():
            self.skipTest("trop près de minuit pour poser un créneau du jour")
        cur = self.conn.cursor()
        cur.execute("INSERT INTO kiosk_reservations (poste_id, usager_id, site_id, date_resa, heure_debut, heure_fin) "
                    "VALUES (%s,%s,%s,%s,%s,%s)", (self.postes[poste]["id"], self.usagers[qui], self.site,
                                                  debut.date(), debut.time(), fin.time()))
        ident = cur.lastrowid
        cur.close()
        return ident

    def test_22_la_reservation_commande_l_acces_au_poste(self):
        # Poste sur réservation : personne sans créneau.
        refus = self._ouvrir(poste="resa")
        self.assertEqual(refus.status_code, 409)
        self.assertIn("réservation", refus.json()["detail"])
        resa = self._creneau_en_cours("adulte", "resa")
        # Un autre lecteur reste dehors, même par un agent qui force l'ouverture.
        self.assertEqual(self._ouvrir("adulte2", "resa").status_code, 409)
        self.assertEqual(self.client.post("/api/kiosk/sessions", headers=ADMIN, json={
            "poste_id": self.postes["resa"]["id"], "usager_id": self.usagers["adulte2"]}).status_code, 409)
        postes = self.client.get("/api/kiosk/postes", headers=ADMIN).json()
        self.assertEqual(next(p for p in postes if p["id"] == self.postes["resa"]["id"])["statut"], "reserve")
        accord = self._ouvrir(poste="resa")
        self.assertEqual(accord.status_code, 200, accord.text)
        self.assertEqual(accord.json()["reservation_id"], resa)
        self.assertLessEqual(accord.json()["duree_minutes"], 35)
        self.assertEqual(self._un("SELECT statut, session_id FROM kiosk_reservations WHERE id=%s", resa),
                         ("utilisee", accord.json()["id"]))

    def test_23_creneau_a_venir_ecourte_et_absent_libere(self):
        self._creneau_en_cours("adulte2", "mixte", avance=20)
        courte = self._ouvrir(duree_minutes=60)
        self.assertEqual(courte.status_code, 200, courte.text)
        self.assertLessEqual(courte.json()["duree_minutes"], 20)
        self.client.post(f"/api/kiosk/sessions/{courte.json()['id']}/terminer", headers=ADMIN)
        absent = self._creneau_en_cours("adulte2", "libre", avance=-30)
        self.client.get("/api/kiosk/postes", headers=ADMIN)
        self.assertEqual(self._un("SELECT statut FROM kiosk_reservations WHERE id=%s", absent)[0], "expiree")
        self.assertEqual(self._ouvrir(poste="libre").status_code, 200)

    def test_24_le_poste_identifie_sans_ouvrir_de_session(self):
        reponse = self.client.post("/api/kiosk/poste/identifier", headers=self.cle, json={
            "numero_carte": self.numeros["adulte"], "mot_de_passe": MOT})
        self.assertEqual(reponse.status_code, 200, reponse.text)
        en_tete = {"Authorization": "Bearer " + reponse.json()["jeton_lecteur"]}
        resa = self.client.post("/api/public/kiosk/reservations", headers=en_tete, json={
            "site_id": self.site, "date_resa": self._demain(), "heure_debut": "09:00", "heure_fin": "10:00"})
        self.assertEqual(resa.status_code, 200, resa.text)
        self.assertEqual(self._un("SELECT origine FROM kiosk_reservations WHERE id=%s", resa.json()["id"])[0], "poste")
        self.assertEqual(self._un("SELECT statut FROM kiosk_postes WHERE id=%s", self.postes["mixte"]["id"])[0], "libre")

    # ── Impression contingentée ──────────────────────────────────────────────

    def _impression_ouverte(self, **autres):
        self._reglages(kiosk_impression_active=1, kiosk_impression_url=self.url_file, **autres)
        FileIPP.recus, FileIPP.refuser, FileIPP.etat_travail = [], False, 9

    def _deposer(self, en_tete, contenu=None, nom="essai.pdf", **options):
        return self.client.post("/api/public/kiosk/impression", headers=en_tete,
                                files={"fichier": (nom, contenu if contenu is not None else pdf(), "application/pdf")},
                                data={k: str(v) for k, v in options.items()})

    def _vider_credits(self):
        self._sql("DELETE FROM kiosk_usager_reglages WHERE usager_id IN (%s,%s)", self.usagers["adulte"], self.usagers["adulte2"])

    def test_30_depot_decompte_et_envoi_a_la_file(self):
        self._vider_credits()
        self._impression_ouverte()
        lecteur = self._lecteur()
        self.assertEqual(self.client.post("/api/public/kiosk/impression", files={"fichier": ("a.pdf", pdf())}).status_code, 401)
        self.assertEqual(self._deposer(lecteur, b"pas un document", nom="a.exe").status_code, 400)
        self.assertEqual(self._deposer(lecteur, b"%PDF-1.4 tronque").status_code, 400)
        depot = self._deposer(lecteur, copies=2, nom="../../secret/cv.pdf")
        self.assertEqual(depot.status_code, 200, depot.text)
        self.assertEqual((depot.json()["pages"], depot.json()["credits"], depot.json()["nom_fichier"]), (3, 6, "cv.pdf"))
        etat = self.client.get("/api/public/kiosk/etat", headers=lecteur).json()
        self.assertEqual(etat["solde_credits"], 20)   # dotation du mois, posée une fois
        self.assertEqual(etat["travaux"][0]["statut"], "en_attente")
        # Un autre lecteur ne touche pas à ce document.
        autre = self._lecteur("adulte2")
        ident = depot.json()["id"]
        self.assertEqual(self.client.post(f"/api/public/kiosk/impression/{ident}/lancer", headers=autre).status_code, 404)
        self.assertEqual(self.client.delete(f"/api/public/kiosk/impression/{ident}", headers=autre).status_code, 404)
        lance = self.client.post(f"/api/public/kiosk/impression/{ident}/lancer", headers=lecteur)
        self.assertEqual(lance.status_code, 200, lance.text)
        self.assertEqual((lance.json()["solde"], lance.json()["job_cups_id"]), (14, 4242))
        recu = FileIPP.recus[-1]
        self.assertEqual(recu["operation"], ipp.OP_PRINT_JOB)
        self.assertEqual((recu["attributs"]["copies"], recu["attributs"]["print-color-mode"], recu["attributs"]["sides"]),
                         (2, "monochrome", "one-sided"))
        self.assertEqual(recu["attributs"]["document-format"], "application/pdf")
        self.assertTrue(recu["document"].startswith(b"%PDF-"))
        # Un travail parti ne repart pas.
        self.assertEqual(self.client.post(f"/api/public/kiosk/impression/{ident}/lancer", headers=lecteur).status_code, 409)
        self.assertEqual(self.client.post(f"/api/kiosk/impression/travaux/{ident}/actualiser", headers=ADMIN).json()["statut"], "imprime")
        self.client.get("/api/kiosk/impression/travaux", headers=ADMIN)
        self.assertIsNone(self._un("SELECT contenu FROM kiosk_impressions WHERE id=%s", ident)[0])  # document imprimé effacé
        self.assertEqual(self._un("SELECT SUM(delta) FROM kiosk_credits_mouvements WHERE usager_id=%s", self.usagers["adulte"])[0], 14)

    def test_31_credits_insuffisants_et_echec_de_la_file_ne_coutent_rien(self):
        self._vider_credits()
        self._impression_ouverte(kiosk_impression_dotation=5, kiosk_impression_cout_couleur=3)
        lecteur = self._lecteur()
        cher = self._deposer(lecteur, couleur=True)
        self.assertEqual(cher.json()["credits"], 9)
        refus = self.client.post(f"/api/public/kiosk/impression/{cher.json()['id']}/lancer", headers=lecteur)
        self.assertEqual(refus.status_code, 409, refus.text)
        self.assertIn("insuffisants", refus.json()["detail"])
        self.assertEqual(FileIPP.recus, [])
        leger = self._deposer(lecteur, pdf(2))
        FileIPP.refuser = True
        echec = self.client.post(f"/api/public/kiosk/impression/{leger.json()['id']}/lancer", headers=lecteur)
        self.assertEqual(echec.status_code, 502, echec.text)
        self.assertEqual(self._un("SELECT statut FROM kiosk_impressions WHERE id=%s", leger.json()["id"])[0], "erreur")
        self.assertEqual(self.client.get("/api/public/kiosk/etat", headers=lecteur).json()["solde_credits"], 5)
        # File rétablie : le lecteur relance, sans déposer de nouveau.
        FileIPP.refuser = False
        self.assertEqual(self.client.post(f"/api/public/kiosk/impression/{leger.json()['id']}/lancer", headers=lecteur).status_code, 200)
        self.assertEqual(self.client.get("/api/public/kiosk/etat", headers=lecteur).json()["solde_credits"], 3)
        # File injoignable : même remboursement.
        self._reglages(kiosk_impression_url="ipp://127.0.0.1:1/printers/absente")
        depot = self._deposer(lecteur, pdf(1))
        self.assertEqual(self.client.post(f"/api/public/kiosk/impression/{depot.json()['id']}/lancer", headers=lecteur).status_code, 502)
        self.assertEqual(self.client.get("/api/public/kiosk/etat", headers=lecteur).json()["solde_credits"], 3)
        # Travail abandonné par la file après envoi : les crédits reviennent.
        self._reglages(kiosk_impression_url=self.url_file)
        FileIPP.etat_travail = 8
        parti = self._deposer(lecteur, pdf(1))
        self.client.post(f"/api/public/kiosk/impression/{parti.json()['id']}/lancer", headers=lecteur)
        self.assertEqual(self.client.get("/api/public/kiosk/etat", headers=lecteur).json()["solde_credits"], 2)
        self.assertEqual(self.client.post(f"/api/kiosk/impression/travaux/{parti.json()['id']}/actualiser", headers=ADMIN).json()["statut"], "erreur")
        self.assertEqual(self.client.get("/api/public/kiosk/etat", headers=lecteur).json()["solde_credits"], 3)

    def test_32_administration_des_credits_et_de_la_file(self):
        self._vider_credits()
        self._impression_ouverte()
        adresse = f"/api/kiosk/lecteurs/{self.usagers['adulte']}"
        self.assertEqual(self.client.post(f"{adresse}/credits", headers=AGENT, json={"delta": 5}).status_code, 403)
        ajout = self.client.post(f"{adresse}/credits", headers=ADMIN, json={"delta": 7, "commentaire": "Recharge"})
        self.assertEqual(ajout.status_code, 200, ajout.text)
        self.assertEqual(ajout.json()["solde_credits"], 27)
        self.assertEqual(ajout.json()["mouvements"][0]["agent"], "banc")
        self.assertEqual(self.client.post(f"{adresse}/credits", headers=ADMIN, json={"delta": -100}).status_code, 409)
        file = self.client.post("/api/kiosk/impression/tester", headers=ADMIN, json={})
        self.assertEqual((file.status_code, file.json().get("etat")), (200, "disponible"), file.text)
        lecteur = self._lecteur()
        depot = self._deposer(lecteur, pdf(1))
        travaux = self.client.get("/api/kiosk/impression/travaux", headers=ADMIN, params={"statut": "en_attente"}).json()
        self.assertIn(depot.json()["id"], [t["id"] for t in travaux])
        self.assertNotIn("contenu", travaux[0])
        self.assertEqual(self.client.post(f"/api/kiosk/impression/travaux/{depot.json()['id']}/annuler", headers=ADMIN).status_code, 200)
        self.assertEqual(self.client.post(f"/api/public/kiosk/impression/{depot.json()['id']}/lancer", headers=lecteur).status_code, 409)
        self._reglages(kiosk_impression_active=0)
        self.assertEqual(self._deposer(lecteur).status_code, 409)
        self.assertEqual(self.client.put("/api/kiosk/reglages", headers=ADMIN, json={"valeurs": {"kiosk_impression_url": "ftp://x"}}).status_code, 400)

    # ── Statistiques, ressources ─────────────────────────────────────────────

    def test_40_statistiques_calculees_sur_les_sessions(self):
        jour = dt.datetime(2019, 3, 12, 15, 10)
        self._sql("INSERT INTO kiosk_sessions (poste_id, usager_id, debut, fin_prevue, fin_effective, statut, minutes_utilisees, "
                  "profil_code, minutes_prolongees) VALUES (%s,%s,%s,%s,%s,'terminee',25,'adulte',5)",
                  self.postes["mixte"]["id"], self.usagers["adulte"], jour, jour, jour)
        self._sql("INSERT INTO kiosk_sessions (poste_id, usager_id, debut, fin_prevue, fin_effective, statut, minutes_utilisees, "
                  "profil_code) VALUES (%s,%s,%s,%s,%s,'expiree',35,'enfant')",
                  self.postes["libre"]["id"], self.usagers["enfant"], jour, jour, jour)
        bilan = self.client.get("/api/kiosk/stats/usage", headers=ADMIN, params={"du": "2019-03-12", "au": "2019-03-12", "site_id": self.site})
        self.assertEqual(bilan.status_code, 200, bilan.text)
        b = bilan.json()
        self.assertEqual((b["sessions"], b["lecteurs_distincts"], b["minutes_totales"], b["duree_moyenne"], b["minutes_prolongees"]), (2, 2, 60, 30.0, 5))
        self.assertEqual(b["par_heure"], [{"heure": 15, "sessions": 2, "minutes": 60}])
        self.assertEqual({p["poste"] for p in b["par_poste"]}, {"BANC-EPN-mixte", "BANC-EPN-libre"})
        self.assertEqual({p["profil"] for p in b["par_profil"]}, {"adulte", "enfant"})
        self.assertEqual(self.client.get("/api/kiosk/stats/usage", headers=ADMIN, params={"du": "2019-03-13", "au": "2019-03-13", "site_id": self.site}).json()["sessions"], 0)
        self.assertEqual(self.client.get("/api/kiosk/stats/usage", headers=AGENT).status_code, 403)
        # Une session en cours compte pour le temps écoulé, jamais pour le temps prévu.
        ouverte = self._ouvrir("adulte2", "libre", duree_minutes=120).json()
        depart = self._maintenant() - dt.timedelta(minutes=10)
        self._sql("UPDATE kiosk_sessions SET debut=%s WHERE id=%s", depart, ouverte["id"])
        aujourdhui = self._maintenant().date().isoformat()
        en_cours = self.client.get("/api/kiosk/stats/usage", headers=ADMIN, params={"du": aujourdhui, "au": aujourdhui, "site_id": self.site}).json()
        self.assertIn(en_cours["minutes_totales"], (10, 11))
        postes = self.client.get("/api/kiosk/postes", headers=ADMIN).json()
        ligne = next(p for p in postes if p["id"] == self.postes["libre"]["id"])
        self.assertIn(ligne["minutes_restantes"], (119, 120))
        fichier = self.client.get("/api/kiosk/stats/usage.csv", headers=ADMIN, params={"du": "2019-03-12", "au": "2019-03-12", "site_id": self.site})
        self.assertIn("Poste;BANC-EPN-mixte;1;25", fichier.text)

    def test_41_ressources_sans_reidentification(self):
        ouverte = self._ouvrir().json()
        lecteur = {"Authorization": "Bearer " + ouverte["jeton_lecteur"]}
        # Le portail reconnaît le lecteur du poste, sans mot de passe.
        self.assertEqual(self.client.get("/api/public/mon-compte/prets", headers=lecteur).status_code, 200)
        self._sql("UPDATE parametres_globaux SET valeur='0' WHERE cle='cas_actif'")
        self.assertEqual(self.client.get("/api/public/kiosk/etat", headers=lecteur).json()["ressources"], [])
        self._sql("REPLACE INTO parametres_globaux (cle, valeur) VALUES ('cas_actif','1')")
        service = "https://ressource.exemple.invalid/entree"
        self._sql("INSERT INTO cas_services (nom, service_url, actif) VALUES ('BANC-EPN',%s,1)", service)
        ressources = self.client.get("/api/public/kiosk/etat", headers=lecteur).json()["ressources"]
        self.assertIn(service, [r["url"] for r in ressources])
        ticket = self.client.post("/api/cas/grant", headers=lecteur, json={"service": service})
        self.assertEqual(ticket.status_code, 200, ticket.text)
        validation = self.client.get("/api/cas/serviceValidate", params={"service": service, "ticket": ticket.json()["ticket"]})
        self.assertIn(self.numeros["adulte"], validation.text)
        # Le jeton suit la session : le signal de vie en délivre un neuf.
        self.assertTrue(self.client.post("/api/kiosk/heartbeat", headers={"X-Kiosk-Session": ouverte["jeton"]}).json()["jeton_lecteur"])

    # ── Administration des postes et migration ───────────────────────────────

    def test_50_postes_et_profils_administres(self):
        corps = {"nom": "BANC-EPN-ajout", "site_id": self.site, "profil_filtrage": "adolescent", "mode_acces": "reservation",
                 "adresse_mac": "02-AA-BB-CC-DD-EE", "adresse_ip": "10.9.9.9"}
        self.assertEqual(self.client.post("/api/kiosk/postes", headers=ADMIN, json={**corps, "profil_filtrage": "inconnu"}).status_code, 400)
        self.assertEqual(self.client.post("/api/kiosk/postes", headers=ADMIN, json={**corps, "mode_acces": "autre"}).status_code, 400)
        self.assertEqual(self.client.post("/api/kiosk/postes", headers=ADMIN, json={**corps, "adresse_mac": "pas;une;mac"}).status_code, 422)
        cree = self.client.post("/api/kiosk/postes", headers=ADMIN, json=corps)
        self.assertEqual(cree.status_code, 200, cree.text)
        ident = cree.json()["id"]
        try:
            init_db.add_kiosk_tables(self.conn)
            self.assertEqual(self._un("SELECT profil_filtrage, adresse_mac FROM kiosk_postes WHERE id=%s", ident),
                             ("adolescent", "02:aa:bb:cc:dd:ee"))
            dhcp = self.client.get("/api/kiosk/pxe-config", headers=ADMIN).json()
            self.assertIn("dhcp-host=02:aa:bb:cc:dd:ee,10.9.9.9,banc-epn-ajout", dhcp["config_dnsmasq"])
            self.assertEqual(self.client.put(f"/api/kiosk/postes/{ident}", headers=ADMIN, json={**corps, "mode_acces": "libre"}).status_code, 200)
        finally:
            self.assertEqual(self.client.delete(f"/api/kiosk/postes/{ident}", headers=ADMIN).status_code, 200)
        self.assertEqual(self.client.delete(f"/api/kiosk/postes/{ident}", headers=ADMIN).status_code, 404)
        profil = {"code": "banc_epn", "libelle": "Banc", "age_min": 3, "age_max": 2}
        self.assertEqual(self.client.post("/api/kiosk/profils", headers=ADMIN, json=profil).status_code, 400)
        cree = self.client.post("/api/kiosk/profils", headers=ADMIN, json={**profil, "age_max": 5, "pour_usager": False})
        self.assertEqual(cree.status_code, 200, cree.text)
        self.assertEqual(self.client.post("/api/kiosk/profils", headers=ADMIN, json={**profil, "age_max": 5}).status_code, 409)
        self.assertEqual(self.client.delete(f"/api/kiosk/profils/{cree.json()['id']}", headers=ADMIN).status_code, 200)
        enfant = next(p for p in self.client.get("/api/kiosk/profils", headers=ADMIN).json() if p["code"] == "enfant")
        self.assertEqual(self.client.delete(f"/api/kiosk/profils/{enfant['id']}", headers=ADMIN).status_code, 409)

    def test_51_module_coupe_tout_ferme(self):
        self._sql("UPDATE parametres_globaux SET valeur='0' WHERE cle='kiosk_actif'")
        try:
            self.assertEqual(self._ouvrir().status_code, 403)
            self.assertEqual(self.client.get("/api/public/kiosk/etat", headers=self._lecteur()).status_code, 403)
        finally:
            self._sql("UPDATE parametres_globaux SET valeur='1' WHERE cle='kiosk_actif'")


if __name__ == "__main__":
    unittest.main()
