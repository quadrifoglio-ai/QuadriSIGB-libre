"""Revue de sécurité du lot de durcissement : périmètre, droits et sorties réseau.

Chaque épreuve joue une route par l'API avec un agent limité à une bibliothèque, ou appelle
le service de sortie contre une adresse interne. Les lignes portent le préfixe BDUR et
disparaissent à la fin.
Usage : docker exec quadrisigb-api python -m unittest test_revue_securite
"""
import datetime
import json
import os
import pathlib
import re
import shutil
import socket
import threading
import unittest
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

from fastapi import HTTPException
from fastapi.testclient import TestClient
from jose import jwt

import auth
import garde_ecriture
import garde_perimetre
from auth import MODULES, create_token
from db import pool
from main import app
from routers import oidc_router, portefeuille_router, users_router
from services import audit_service, import_profils, liens_dam, rate_limit, sortie_http

JETON = uuid.uuid4().hex[:6].upper()
ADMIN = {"Authorization": "Bearer " + create_token(
    {"sub": "1", "login": "banc", "role": "admin_general", "permissions": {}})}


def _entete(uid, login, modules):
    return {"Authorization": "Bearer " + create_token(
        {"sub": str(uid), "login": login, "role": "user", "permissions": {m: True for m in modules}})}


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.conn = pool.get_connection()
        cls.conn._cnx.autocommit = True
        cur = cls.conn.cursor()
        cls.sites = []
        for rang in (1, 2):
            cur.execute("INSERT INTO sites (code, nom, actif) VALUES (%s,%s,1)",
                        (f"BD{rang}{JETON}", f"BDUR site {rang} {JETON}"))
            cls.sites.append(cur.lastrowid)
        cls.site_a, cls.site_b = cls.sites
        cls.comptes = []
        tous = list(MODULES)
        cls.a = cls._agent(cur, "a", [cls.site_a], tous)
        # Agent de la bibliothèque, sans le droit d'administrer le catalogage.
        cls.sans_catalogage = cls._agent(cur, "s", [cls.site_a], [m for m in tous if m != "catalogage"])
        cur.execute("INSERT INTO notices () VALUES ()")
        cls.notice = cur.lastrowid
        cur.execute("INSERT INTO usagers (numero, nom, actif, site_id) VALUES (%s,'BDUR',1,%s)",
                    (f"BDUR{JETON}", cls.site_a))
        cls.usager = cur.lastrowid
        cls.depots, cls.compteur = [], 0

    @classmethod
    def _agent(cls, cur, nom, sites, modules):
        login = f"bdur_{nom}_{JETON}".lower()
        cur.execute("INSERT INTO utilisateurs (login, email, nom, prenom, password_hash, role, permissions, actif, sites_access) "
                    "VALUES (%s,%s,'BDUR','Agent','x','user',%s,1,%s)",
                    (login, f"{login}@exemple.invalid", json.dumps({m: True for m in modules}), json.dumps(sites)))
        cls.comptes.append(cur.lastrowid)
        return _entete(cur.lastrowid, login, modules)

    @classmethod
    def tearDownClass(cls):
        cur = cls.conn.cursor()
        for d in cls.depots:
            cur.execute("DELETE FROM depot_exemplaires WHERE depot_id=%s", (d,))
            cur.execute("DELETE FROM depots_externes WHERE id=%s", (d,))
        cur.execute("DELETE FROM usager_inscriptions WHERE usager_id=%s", (cls.usager,))
        cur.execute("DELETE FROM usagers WHERE id=%s", (cls.usager,))
        cur.execute("SELECT id FROM exemplaires WHERE notice_id=%s", (cls.notice,))
        for (identifiant,) in cur.fetchall():
            cur.execute("DELETE FROM transits WHERE exemplaire_id=%s", (identifiant,))
        cur.execute("DELETE FROM exemplaires WHERE notice_id=%s", (cls.notice,))
        cur.execute("DELETE FROM notices WHERE id=%s", (cls.notice,))
        for c in cls.comptes:
            cur.execute("DELETE FROM utilisateurs WHERE id=%s", (c,))
        for s in cls.sites:
            cur.execute("DELETE FROM sites WHERE id=%s", (s,))
        cls.conn.close()

    def _depot(self, site):
        cur = self.conn.cursor()
        cur.execute("INSERT INTO depots_externes (nom, site_id) VALUES (%s,%s)", (f"BDUR depot {JETON}", site))
        self.depots.append(cur.lastrowid)
        return cur.lastrowid

    def _exemplaire(self, site, statut="disponible"):
        self.__class__.compteur += 1
        cur = self.conn.cursor()
        code = f"BDUR{JETON}{self.compteur}"
        cur.execute("INSERT INTO exemplaires (notice_id, code_barres, statut, pret_possible, reservable, site_id) "
                    "VALUES (%s,%s,%s,1,1,%s)", (self.notice, code, statut, site))
        return cur.lastrowid, code


class DepotsExternes(Base):
    def test_depot_d_une_autre_bibliotheque_ferme_a_l_ecriture(self):
        depot = self._depot(self.site_b)
        for methode, adresse, corps in (
                ("put", f"/api/depots/{depot}", {"nom": "BDUR pris"}),
                ("post", f"/api/depots/{depot}/exemplaires", {"codes_barres": ["x"]}),
                ("post", f"/api/depots/{depot}/retour", {"codes_barres": ["x"]}),
                ("post", f"/api/depots/{depot}/retirer", None)):
            r = self.client.request(methode, adresse, json=corps, headers=self.a)
            self.assertEqual(r.status_code, 403, f"{methode} {adresse} : {r.text}")

    def test_depot_sans_bibliotheque_ferme_a_l_agent_limite(self):
        """La colonne interdit aujourd'hui l'absence de site ; une base ancienne peut l'admettre."""
        famille = next(f for f in garde_perimetre.FAMILLES if f.motif.match("/api/depots/1"))
        self.assertIsNone(garde_perimetre.decision_objet(famille, "GET", [None], True, [self.site_a], "site"))
        for methode in ("PUT", "POST"):
            self.assertIsNotNone(garde_perimetre.decision_objet(famille, methode, [None], True, [self.site_a], "site"))

    def test_retirer_et_retour_exigent_le_catalogage(self):
        depot = self._depot(self.site_a)
        exemplaire, code = self._exemplaire(self.site_a)
        self.conn.cursor().execute(
            "INSERT INTO depot_exemplaires (depot_id, exemplaire_id, code_barres, titre, statut) "
            "VALUES (%s,%s,%s,'BDUR','rendu')", (depot, exemplaire, code))
        for geste in ("retirer", "retour"):
            corps = {"codes_barres": [code]} if geste == "retour" else None
            r = self.client.post(f"/api/depots/{depot}/{geste}", json=corps, headers=self.sans_catalogage)
            self.assertEqual(r.status_code, 403, f"{geste} : {r.text}")
        cur = self.conn.cursor()
        cur.execute("SELECT COUNT(*) FROM exemplaires WHERE id=%s", (exemplaire,))
        self.assertEqual(cur.fetchone()[0], 1, "l'exemplaire a été supprimé par un agent sans droit de catalogage")
        r = self.client.post(f"/api/depots/{depot}/retirer", headers=self.a)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["exemplaires_retires"], 1)


class DepotTemporaire(Base):
    def test_exemplaire_d_une_autre_bibliotheque_ferme(self):
        autre, _ = self._exemplaire(self.site_b)
        r = self.client.post(f"/api/exemplaires/{autre}/depot", json={"site_depot_id": self.site_a}, headers=self.a)
        self.assertEqual(r.status_code, 403, r.text)
        r = self.client.delete(f"/api/exemplaires/{autre}/depot", headers=self.a)
        self.assertEqual(r.status_code, 403, r.text)

    def test_le_lieu_de_depot_doit_exister(self):
        ex, _ = self._exemplaire(self.site_a)
        r = self.client.post(f"/api/exemplaires/{ex}/depot", json={"site_depot_id": 2000000000}, headers=self.a)
        self.assertEqual(r.status_code, 404, r.text)
        cur = self.conn.cursor()
        cur.execute("SELECT depot_site_id, statut FROM exemplaires WHERE id=%s", (ex,))
        self.assertEqual(cur.fetchone(), (None, "disponible"))

    def test_depot_puis_cloture_chez_soi(self):
        ex, _ = self._exemplaire(self.site_a)
        r = self.client.post(f"/api/exemplaires/{ex}/depot", json={"site_depot_id": self.site_b}, headers=self.a)
        self.assertEqual(r.status_code, 200, r.text)
        r = self.client.delete(f"/api/exemplaires/{ex}/depot", headers=self.a)
        self.assertEqual(r.status_code, 200, r.text)


class Inscriptions(Base):
    corps = {"date_expiration": "2031-01-01"}

    def test_ajouter_hors_perimetre_ferme(self):
        adresse = f"/api/reseau/usagers/{self.usager}/inscriptions"
        for valeur in (self.site_b, str(self.site_b)):
            r = self.client.post(adresse, json={**self.corps, "site_id": valeur}, headers=self.a)
            self.assertEqual(r.status_code, 403, r.text)
        r = self.client.post(adresse, json={**self.corps, "site_id": 2000000000}, headers=ADMIN)
        self.assertEqual(r.status_code, 404, r.text)

    def test_modifier_controle_l_ancien_et_le_nouveau(self):
        cur = self.conn.cursor()
        cur.execute("INSERT INTO usager_inscriptions (usager_id, site_id, date_inscription, date_expiration, origine) "
                    "VALUES (%s,%s,CURDATE(),'2031-01-01','guichet')", (self.usager, self.site_a))
        chez_soi = cur.lastrowid
        cur.execute("INSERT INTO usager_inscriptions (usager_id, site_id, date_inscription, date_expiration, origine) "
                    "VALUES (%s,%s,CURDATE(),'2031-01-01','guichet')", (self.usager, self.site_b))
        ailleurs = cur.lastrowid
        adresse = f"/api/reseau/usagers/{self.usager}/inscriptions"
        r = self.client.put(f"{adresse}/{chez_soi}", json={**self.corps, "site_id": self.site_b}, headers=self.a)
        self.assertEqual(r.status_code, 403, "vers une autre bibliothèque : " + r.text)
        r = self.client.put(f"{adresse}/{ailleurs}", json={**self.corps, "site_id": self.site_a}, headers=self.a)
        self.assertEqual(r.status_code, 403, "depuis une autre bibliothèque : " + r.text)
        r = self.client.put(f"{adresse}/{chez_soi}", json={**self.corps, "site_id": self.site_a}, headers=self.a)
        self.assertEqual(r.status_code, 200, r.text)
        r = self.client.put(f"{adresse}/{chez_soi}", json={**self.corps, "site_id": 2000000000}, headers=ADMIN)
        self.assertEqual(r.status_code, 404, r.text)


class LecturesAnonymes(Base):
    def test_fiche_d_exemplaire_et_notice_fermees_aux_visiteurs(self):
        ex, _ = self._exemplaire(self.site_a)
        self.conn.cursor().execute("UPDATE exemplaires SET note_interne='BDUR confidentiel', prix=12 WHERE id=%s", (ex,))
        for adresse in (f"/api/exemplaires/{ex}", f"/api/exemplaires/notice/{self.notice}", f"/api/%65xemplaires/{ex}",
                        f"/api/exemplaires/{ex}/", "/api/notices", f"/api/notices/{self.notice}",
                        f"/api/search/index-status/{self.notice}"):
            r = self.client.get(adresse)
            self.assertEqual(r.status_code, 401, f"{adresse} : {r.text[:200]}")
        r = self.client.get(f"/api/exemplaires/{ex}", headers=self.a)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["note_interne"], "BDUR confidentiel")


class EnvoiPublic(Base):
    def test_un_visiteur_ne_fait_pas_porter_son_texte_par_le_serveur(self):
        """Sans cela, le domaine de la bibliothèque relaie tout message vers toute adresse."""
        cur = self.conn.cursor()
        cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='catalogue_public_envoi_mail'")
        ancien = cur.fetchone()
        cur.execute("UPDATE notices SET statut='valide' WHERE id=%s", (self.notice,))
        cur.execute("INSERT INTO parametres_globaux (cle, valeur) VALUES ('catalogue_public_envoi_mail','1') "
                    "ON DUPLICATE KEY UPDATE valeur='1'")
        try:
            with mock.patch("services.notice_mail.envoyer_notices", return_value={"ok": True}) as envoi:
                r = self.client.post(f"/api/public/catalogue/{self.notice}/envoyer-mail",
                                     json={"email": "bdur@exemple.invalid", "message": "Cliquez ici : https://piege.exemple"})
            self.assertEqual(r.status_code, 200, r.text)
            self.assertNotIn("piege", str(envoi.call_args))
        finally:
            cur.execute("UPDATE parametres_globaux SET valeur=%s WHERE cle='catalogue_public_envoi_mail'",
                        (ancien[0] if ancien else "0",))


class FichiersDeposes(Base):
    def test_document_depose_ne_s_execute_jamais_dans_le_portail(self):
        """Une page HTML déclarée en image, déposée sur une notice, reste un simple téléchargement."""
        envoi = self.client.post("/api/notices/import-media", headers=self.a,
                                 data={"titre": f"BDUR {JETON}"},
                                 files={"file": ("BDUR.html", b"<script>alert(1)</script>", "video/mp4")})
        self.assertEqual(envoi.status_code, 201, envoi.text)
        notice = envoi.json()["notice_id"]
        cur = self.conn.cursor()
        cur.execute("SELECT filename FROM notice_images WHERE notice_id=%s", (notice,))
        nom = cur.fetchone()[0]
        try:
            r = self.client.get(f"/uploads/notice_images/{notice}/{nom}")
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.headers.get("content-security-policy"), "sandbox", r.headers)
            self.assertEqual(r.headers.get("x-content-type-options"), "nosniff")
            self.assertEqual(r.headers.get("content-disposition"), "attachment")
        finally:
            cur.execute("DELETE FROM notice_images WHERE notice_id=%s", (notice,))
            cur.execute("DELETE sz FROM sous_zones sz JOIN zones z ON z.id=sz.zone_id WHERE z.notice_id=%s", (notice,))
            cur.execute("DELETE FROM zones WHERE notice_id=%s", (notice,))
            cur.execute("DELETE FROM notices WHERE id=%s", (notice,))
            shutil.rmtree(f"/app/uploads/notice_images/{notice}", ignore_errors=True)

    def test_chemin_detourne_refuse(self):
        for adresse in (f"/api/public/notices/{self.notice}/images/..%2f..%2f..%2fmain.py",
                        "/uploads/..%2fmain.py", "/uploads/%2e%2e/main.py"):
            self.assertIn(self.client.get(adresse).status_code, (404, 405), adresse)


class _ServeurInterne(BaseHTTPRequestHandler):
    appels = []

    def do_GET(self):
        self.__class__.appels.append(self.path)
        self.send_response(200); self.end_headers(); self.wfile.write(b"INTERNE")

    do_HEAD = do_GET

    def log_message(self, *a):
        pass


def _publique_puis(ip_finale):
    """Fausse résolution : tout nom est public, sauf celui qu'on ramène sur une machine interne."""
    def resoudre(hote, port, *a, **k):
        ip = ip_finale if hote == "interne.exemple" else "93.184.216.34"
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port or 443))]
    return resoudre


class SortiesReseau(unittest.TestCase):
    INTERDITES = ("https://127.0.0.1/", "https://10.0.0.1/", "https://192.168.1.1/", "https://172.17.0.1/",
                  "https://169.254.169.254/latest/meta-data/", "https://[::1]/", "https://[fe80::1]/",
                  "https://[::ffff:127.0.0.1]/", "https://0.0.0.0/", "https://2130706433/")

    @classmethod
    def setUpClass(cls):
        cls.serveur = HTTPServer(("127.0.0.1", 0), _ServeurInterne)
        cls.port = cls.serveur.server_address[1]
        threading.Thread(target=cls.serveur.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.serveur.shutdown()

    def setUp(self):
        _ServeurInterne.appels = []

    def test_lien_vers_une_machine_interne_jamais_appele(self):
        ok, code = liens_dam._lien_ok(f"http://127.0.0.1:{self.port}/secret")
        self.assertEqual(_ServeurInterne.appels, [], "le serveur a joint une adresse interne")
        self.assertFalse(ok)
        self.assertIsNone(code)

    def test_profil_d_import_vers_une_machine_interne_refuse(self):
        for adresse in self.INTERDITES:
            with self.assertRaises(HTTPException) as refus:
                import_profils.recuperer(adresse + "{isbn}", "9782070413119")
            self.assertEqual(refus.exception.status_code, 400, adresse)

    def test_isbn_valide_et_encode(self):
        for isbn in ("../../admin", "978?x=1", "978#a", "abc", "9782070413119&a=1", "9" * 18, ""):
            with self.assertRaises(HTTPException) as refus:
                import_profils.recuperer("https://fournisseur.exemple/{isbn}", isbn)
            self.assertEqual(refus.exception.status_code, 400, isbn)
        with mock.patch.object(sortie_http, "demander", return_value=sortie_http.Reponse(200, b"ok", "utf-8")) as appel:
            self.assertEqual(import_profils.recuperer("https://fournisseur.exemple/{isbn}", "978-2-07-041311-9"), b"ok")
        self.assertEqual(appel.call_args.args[1], "https://fournisseur.exemple/978-2-07-041311-9")

    def test_redirection_vers_une_machine_interne_arretee(self):
        """Un serveur public renvoie vers l'interne : le saut suivant est contrôlé à son tour."""
        class Flux:
            def __init__(self, statut, entetes):
                self.status_code, self.headers, self.encoding = statut, entetes, "utf-8"
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def iter_bytes(self): return iter([b""])
        appels = []
        def stream(methode, cible, **k):
            appels.append(cible)
            return Flux(302, {"location": "https://interne.exemple/secret"})
        with mock.patch("socket.getaddrinfo", _publique_puis("10.0.0.5")), mock.patch.object(sortie_http, "_flux", stream):
            with self.assertRaises(sortie_http.AdresseRefusee):
                sortie_http.demander("GET", "https://public.exemple/a")
        self.assertEqual(len(appels), 1, "le saut vers l'adresse interne a été tenté")

    def test_taille_et_redirections_plafonnees(self):
        class Flux:
            def __init__(self, statut, entetes, morceaux):
                self.status_code, self.headers, self.encoding, self.m = statut, entetes, "utf-8", morceaux
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def iter_bytes(self): return iter(self.m)
        with mock.patch("socket.getaddrinfo", _publique_puis("10.0.0.5")):
            with mock.patch.object(sortie_http, "_flux", lambda *a, **k: Flux(200, {}, [b"x" * 2000])):
                with self.assertRaises(ValueError):
                    sortie_http.demander("GET", "https://public.exemple/a", plafond=1000)
            with mock.patch.object(sortie_http, "_flux", lambda *a, **k: Flux(302, {"location": "https://public.exemple/b"}, [])):
                with self.assertRaises(ValueError):
                    sortie_http.demander("GET", "https://public.exemple/a", redirections=2)

    def test_schema_refuse_sans_autorisation(self):
        with self.assertRaises(sortie_http.AdresseRefusee):
            sortie_http.demander("GET", "http://public.exemple/a")
        with self.assertRaises(sortie_http.AdresseRefusee):
            sortie_http.demander("GET", "file:///etc/passwd", schemas=("http", "https"))

    def test_reseau_declare_par_l_hebergeur_admis(self):
        with mock.patch.dict("os.environ", {"QS_SORTIE_RESEAUX_AUTORISES": "10.20.0.0/16"}):
            with mock.patch("socket.getaddrinfo", lambda h, p, *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.20.1.1", p))]):
                self.assertEqual(sortie_http.verifier_adresse("https://intranet.exemple/"), "10.20.1.1")
            with mock.patch("socket.getaddrinfo", lambda h, p, *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", p))]):
                with self.assertRaises(sortie_http.AdresseRefusee):
                    sortie_http.verifier_adresse("https://intranet.exemple/")


class RoutesSortantes(Base):
    def test_verification_des_liens_reservee_au_catalogage(self):
        cur = self.conn.cursor()
        cur.execute("INSERT INTO recolement_campagnes (libelle, site_id, statut_absent) VALUES (%s,%s,'perdue')",
                    (f"BDUR {JETON}", self.site_a))
        campagne = cur.lastrowid
        try:
            r = self.client.post(f"/api/recolement/campagnes/{campagne}/numerique", json={}, headers=self.sans_catalogage)
            self.assertEqual(r.status_code, 403, r.text)
        finally:
            cur.execute("DELETE FROM recolement_campagnes WHERE id=%s", (campagne,))

    def test_import_ead_par_adresse_interne_refuse(self):
        r = self.client.post("/api/ead/import", params={"url": "http://127.0.0.1:8000/api/health"}, headers=ADMIN)
        self.assertEqual(r.status_code, 400, r.text)
        self.assertIn("privée", r.text)

    def test_webhook_et_regle_vers_une_machine_interne_refuses(self):
        from services import rule_engine, webhook_service
        with self.assertRaises(sortie_http.AdresseRefusee):
            rule_engine._action_webhook(None, {"url": "http://169.254.169.254/latest/meta-data/"}, {})
        with self.assertRaises(sortie_http.AdresseRefusee):
            webhook_service._poster("http://127.0.0.1:8000/api/health", b"{}", {}, 1000)



# ── Lot de sécurité : épreuves des défauts graves G1 à G4 et des réserves ─────────────────────
# Les lignes portent le préfixe BSEC. Aucun courriel ne part : send_email est remplacé.

def _jeton_brut(charge, heures=1):
    """Signe une charge telle quelle, sans la marque que create_token pose."""
    charge = dict(charge)
    charge["exp"] = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=heures)
    return jwt.encode(charge, auth.SECRET_KEY, algorithm="HS256")


def _porteur(jeton):
    return {"Authorization": "Bearer " + jeton}


class BaseBsec(unittest.TestCase):
    MOT_DE_PASSE = "BSEC-Mot-De-Passe-12"
    CODE = "BSEC-code-lecteur"

    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.conn = pool.get_connection()
        cls.conn._cnx.autocommit = True
        cls.jeton = uuid.uuid4().hex[:6].upper()
        cls.empreinte_agent = auth.hash_password(cls.MOT_DE_PASSE)
        cls.empreinte_code = auth.hash_password(cls.CODE)
        cls.agents, cls.lecteurs, cls.reglages = [], [], {}

    @classmethod
    def tearDownClass(cls):
        cur = cls.conn.cursor()
        for cle, valeur in cls.reglages.items():
            if valeur is None:
                cur.execute("DELETE FROM parametres_globaux WHERE cle=%s", (cle,))
            else:
                cur.execute("UPDATE parametres_globaux SET valeur=%s WHERE cle=%s", (valeur, cle))
        for uid in cls.agents:
            cur.execute("DELETE FROM audit_securite WHERE acteur_id=%s", (uid,))
            cur.execute("DELETE FROM oidc_user_tokens WHERE user_id=%s", (uid,))
            cur.execute("DELETE FROM mfa_totp_login WHERE user_id=%s", (uid,))
            cur.execute("DELETE FROM mfa_totp_recovery WHERE user_id=%s", (uid,))
            cur.execute("DELETE FROM utilisateurs WHERE id=%s", (uid,))
        for uid in cls.lecteurs:
            cur.execute("DELETE FROM usagers WHERE id=%s", (uid,))
            cur.execute("SHOW TABLES LIKE 'cartes_verrou'")
            if cur.fetchone():
                cur.execute("DELETE FROM cartes_verrou WHERE lecteur_id=%s", (uid,))
        cur.execute("DELETE FROM audit_securite WHERE acteur_login LIKE 'bsec%' OR cible LIKE 'bsec%'")
        cur.close()
        cls.conn.close()

    def setUp(self):
        rate_limit._buckets.clear()
        if hasattr(auth, "oublier_compte"):
            auth.oublier_compte()

    def _agent(self, nom="a", role="user", actif=1, expiration=None, permissions=None):
        login = f"bsec_{nom}_{self.jeton}_{uuid.uuid4().hex[:4]}".lower()
        cur = self.conn.cursor()
        cur.execute("INSERT INTO utilisateurs (login, email, nom, prenom, password_hash, role, permissions, actif, date_expiration_acces) "
                    "VALUES (%s,%s,'BSEC','Agent',%s,%s,%s,%s,%s)",
                    (login, f"{login}@exemple.invalid", self.empreinte_agent, role,
                     json.dumps(permissions or {}), actif, expiration))
        identifiant = cur.lastrowid
        cur.close()
        type(self).agents.append(identifiant)
        return identifiant, login

    def _lecteur(self, courriel=True):
        numero = f"BSEC{self.jeton}{uuid.uuid4().hex[:6]}"
        adresse = f"{numero.lower()}@exemple.invalid" if courriel else None
        cur = self.conn.cursor()
        cur.execute("INSERT INTO usagers (numero, nom, prenom, email, sip2_pin, actif) VALUES (%s,'BSEC','Lecteur',%s,%s,1)",
                    (numero, adresse, self.empreinte_code))
        identifiant = cur.lastrowid
        cur.close()
        type(self).lecteurs.append(identifiant)
        return identifiant, numero

    def _regler(self, cle, valeur):
        cur = self.conn.cursor()
        cur.execute("SELECT valeur FROM parametres_globaux WHERE cle=%s", (cle,))
        ligne = cur.fetchone()
        if cle not in self.reglages:
            type(self).reglages[cle] = ligne[0] if ligne else None
        cur.execute("INSERT INTO parametres_globaux (cle, valeur) VALUES (%s,%s) ON DUPLICATE KEY UPDATE valeur=%s", (cle, valeur, valeur))
        cur.close()

    def _ligne(self, requete, *parametres):
        cur = self.conn.cursor()
        cur.execute(requete, parametres)
        ligne = cur.fetchone()
        cur.close()
        return ligne


class G1Jetons(BaseBsec):
    """Seul un jeton d'agent ouvre les fonctions professionnelles."""

    ROUTES = (("GET", "/api/usagers?size=1", {}), ("GET", "/api/parametres", {}), ("GET", "/api/avis", {}),
              ("POST", "/api/export/usagers", {}), ("PATCH", "/api/exemplaires/999999999/statut?statut=x", {}),
              ("GET", "/api/auth/mfa/totp/status", {}), ("POST", "/api/auth/mfa/totp/enroll", {}),
              ("GET", "/api/auth/me", {}))

    def _refus_partout(self, jeton, motif):
        for methode, chemin, options in self.ROUTES:
            reponse = self.client.request(methode, chemin, headers=_porteur(jeton), **options)
            self.assertEqual(reponse.status_code, 401, f"{motif} : {methode} {chemin} a rendu {reponse.status_code}")

    def test_01_jeton_reel_de_reinitialisation_refuse(self):
        usager, numero = self._lecteur()
        pris = {}
        with mock.patch("routers.opac._send_reset_email", lambda to, nom, lien: pris.update(lien=lien)):
            self.assertEqual(self.client.post("/api/public/auth/reset-request", json={"numero": numero}).status_code, 200)
        self._refus_partout(pris["lien"].split("token=")[1], "lien de réinitialisation")

    def test_02_finalites_speciales_et_structures_inattendues(self):
        agent, login = self._agent()
        identite = {"sub": str(agent), "login": login, "role": "admin_general", "permissions": {}}
        cas = {
            "pin_reset": {"sub": str(agent), "type": "pin_reset"},
            "patron": {"sub": str(agent), "type": "patron", "numero": "x"},
            "type inconnu avec identité complète": {**identite, "type": "kiosque"},
            "type inconnu": {"sub": str(agent), "type": "webhook"},
            "sans type ni structure": {"sub": str(agent)},
            "sans type, sans droits": {"sub": str(agent), "login": login, "role": "admin_general"},
            "sans type, sub non numérique": {**identite, "sub": "apikey:1"},
            "type agent sans identifiant": {"sub": str(agent), "type": "agent", "role": "admin_general"},
            "type agent sans rôle": {"sub": str(agent), "type": "agent", "login": login},
        }
        for motif, charge in cas.items():
            with self.subTest(motif):
                self._refus_partout(_jeton_brut(charge), motif)

    def test_03_gardes_et_kiosque_refusent_le_jeton_special(self):
        agent, _ = self._agent(role="admin_general")
        jeton = _jeton_brut({"sub": str(agent), "type": "pin_reset", "role": "admin_general"})
        requete = mock.Mock()
        requete.headers = {"authorization": "Bearer " + jeton}
        with self.assertRaises(HTTPException):
            garde_ecriture._identite(requete)
        self.assertIsNone(garde_perimetre._profil(requete))
        from routers.kiosk_router import _est_administrateur
        self.assertIsNone(_est_administrateur("Bearer " + jeton))

    def test_04_lecteur_supplante_refuse_aux_routes_des_lecteurs(self):
        """Un jeton d'agent ou de réinitialisation ne vaut pas le lecteur de même numéro."""
        from routers.contributions_router import _try_get_patron
        usager, numero = self._lecteur()
        self.assertIsNone(_try_get_patron("Bearer " + _jeton_brut({"sub": str(usager), "type": "pin_reset"})))
        self.assertIsNone(_try_get_patron("Bearer " + create_token({"sub": "1", "login": "x", "role": "user", "permissions": {}})))
        self.assertEqual(_try_get_patron("Bearer " + _jeton_brut({"sub": str(usager), "type": "patron"}))["sub"], str(usager))

    def test_05_un_seul_chemin_de_decodage(self):
        """Seul auth.py décode nos jetons ; oidc_router lit en plus le jeton du fournisseur, signé par lui."""
        racine = pathlib.Path(__file__).parent
        fichiers = [racine / "main.py", racine / "garde_ecriture.py", racine / "garde_perimetre.py", *(racine / "routers").glob("*.py"), *(racine / "services").glob("*.py")]
        trouves = {}
        for fichier in fichiers:
            for rang, ligne in enumerate(fichier.read_text(encoding="utf-8").splitlines(), 1):
                if re.search(r"\bjw?t\.decode\(|jose_jwt\.decode\(", ligne):
                    trouves[f"{fichier.name}:{rang}"] = ligne.strip()
        self.assertEqual([c.split(":")[0] for c in trouves], ["oidc_router.py"], trouves)
        self.assertIn("claims = jose_jwt.decode(", " ".join(trouves.values()))

    def test_06_jeton_agent_marque_et_jeton_deja_emis(self):
        agent, login = self._agent()
        identite = {"sub": str(agent), "login": login, "role": "user", "permissions": {},
                    "nom": "BSEC", "prenom": "Agent", "site_defaut_id": None}
        neuf = create_token(identite)
        self.assertEqual(jwt.get_unverified_claims(neuf)["type"], "agent")
        for jeton in (neuf, _jeton_brut(identite)):
            self.assertEqual(self.client.get("/api/auth/me", headers=_porteur(jeton)).status_code, 200)
        # Toutes les portes d'émission marquent leurs jetons.
        connexion = self.client.post("/api/auth/login", data={"username": login, "password": self.MOT_DE_PASSE})
        self.assertEqual(jwt.get_unverified_claims(connexion.json()["access_token"])["type"], "agent")
        portail = self.client.post("/api/public/auth/unified-login", json={"numero": login, "pin": self.MOT_DE_PASSE})
        self.assertEqual(jwt.get_unverified_claims(portail.json()["access_token"])["type"], "agent")

    def test_07_compte_relu_en_base(self):
        desactive, login = self._agent()
        identite = {"sub": str(desactive), "login": login, "role": "user", "permissions": {}}
        jeton = create_token(identite)
        self.assertEqual(self.client.get("/api/auth/me", headers=_porteur(jeton)).status_code, 200)
        reponse = self.client.put(f"/api/admin/users/{desactive}", headers=ADMIN, json={"actif": False})
        self.assertEqual(reponse.status_code, 200, reponse.text)
        self.assertEqual(self.client.get("/api/auth/me", headers=_porteur(jeton)).status_code, 401)
        self.assertEqual(self.client.post("/api/notices", headers=_porteur(jeton), json={}).status_code, 401)

        hier = datetime.date.today() - datetime.timedelta(days=1)
        expire, login = self._agent(expiration=hier)
        self.assertEqual(self.client.get("/api/auth/me", headers=_porteur(create_token(
            {"sub": str(expire), "login": login, "role": "user", "permissions": {}}))).status_code, 401)
        self.assertEqual(self.client.get("/api/auth/me", headers=_porteur(create_token(
            {"sub": "2147483000", "login": "bsec_absent", "role": "user", "permissions": {}}))).status_code, 401)

    def test_08_relecture_sans_cout_notable(self):
        """Une seule requête en base pour dix appels, tant que la mémoire courte reste valable."""
        agent, login = self._agent()
        jeton = create_token({"sub": str(agent), "login": login, "role": "user", "permissions": {}})
        with mock.patch.object(auth, "_lire_compte", wraps=auth._lire_compte) as lecture:
            for _ in range(10):
                self.assertEqual(self.client.get("/api/auth/me", headers=_porteur(jeton)).status_code, 200)
        self.assertEqual(lecture.call_count, 1)

    def test_09_reinitialisation_a_usage_unique(self):
        usager, numero = self._lecteur()
        liens = []
        with mock.patch("routers.opac._send_reset_email", lambda to, nom, lien: liens.append(lien)):
            for _ in range(2):
                self.client.post("/api/public/auth/reset-request", json={"numero": numero})
        premier, second = [l.split("token=")[1] for l in liens]
        nouveau = "BSEC-nouveau-code-1"
        self.assertEqual(self.client.post("/api/public/auth/reset-confirm", json={"token": premier, "nouveau_pin": nouveau}).status_code, 200)
        for jeton, motif in ((premier, "le même lien"), (second, "le lien demandé avant l'usage")):
            reponse = self.client.post("/api/public/auth/reset-confirm", json={"token": jeton, "nouveau_pin": "BSEC-pirate-code-2"})
            self.assertEqual(reponse.status_code, 400, motif)
        self.assertEqual(self.client.post("/api/public/auth/login", json={"numero": numero, "pin": nouveau}).status_code, 200)
        # Un lien émis avant le correctif, sans empreinte, ne vaut plus.
        ancien = _jeton_brut({"sub": str(usager), "type": "pin_reset"})
        self.assertEqual(self.client.post("/api/public/auth/reset-confirm", json={"token": ancien, "nouveau_pin": "BSEC-pirate-code-3"}).status_code, 400)

    def test_10_reinitialisation_bornee(self):
        codes = [self.client.post("/api/public/auth/reset-confirm", json={"token": "x", "nouveau_pin": "y"}).status_code for _ in range(15)]
        self.assertIn(429, codes)


class G2Adresses(BaseBsec):
    @staticmethod
    def _requete(entete=None, pair="172.18.0.5"):
        requete = mock.Mock()
        requete.headers = {"x-forwarded-for": entete} if entete is not None else {}
        requete.client = mock.Mock(host=pair)
        return requete

    def test_01_maillon_du_dernier_mandataire(self):
        cas = [
            ("2", "forge, 203.0.113.9, 172.18.0.2", "203.0.113.9"),
            ("2", "203.0.113.9, 172.18.0.2", "203.0.113.9"),
            ("2", "203.0.113.9", "203.0.113.9"),
            ("1", "forge, 203.0.113.9", "203.0.113.9"),
            ("1", "203.0.113.9", "203.0.113.9"),
            ("0", "forge", "172.18.0.5"),
            ("2", None, "172.18.0.5"),
            ("2", "", "172.18.0.5"),
            ("-3", "forge, 203.0.113.9", "203.0.113.9"),
            ("n'importe quoi", "forge, 203.0.113.9", "203.0.113.9"),
        ]
        for nombre, entete, attendu in cas:
            with self.subTest(nombre=nombre, entete=entete), mock.patch.dict(os.environ, {"QSIGB_MANDATAIRES_CONFIANCE": nombre}):
                self.assertEqual(rate_limit._client_ip(self._requete(entete)), attendu)
                self.assertEqual(audit_service.client_ip(self._requete(entete)), attendu)

    def test_02_valeur_par_defaut_non_falsifiable(self):
        env = {k: v for k, v in os.environ.items() if k != "QSIGB_MANDATAIRES_CONFIANCE"}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(rate_limit._client_ip(self._requete("forge, 203.0.113.9")), "203.0.113.9")

    def test_03_limite_de_debit_tenue_sous_entete_changeant(self):
        with mock.patch.dict(os.environ, {"QSIGB_MANDATAIRES_CONFIANCE": "2"}):
            codes = [self.client.post("/api/public/auth/login", json={"numero": f"BSEC-inconnu-{self.jeton}", "pin": "x"},
                                      headers={"X-Forwarded-For": f"10.9.8.{i}, 203.0.113.9, 172.18.0.2"}).status_code for i in range(12)]
        self.assertEqual(codes[:10], [401] * 10)
        self.assertEqual(codes[10:], [429, 429])

    def test_04_journal_retient_l_adresse_vraie(self):
        _, login = self._agent()
        with mock.patch.dict(os.environ, {"QSIGB_MANDATAIRES_CONFIANCE": "2"}):
            self.client.post("/api/auth/login", data={"username": login, "password": "faux"},
                             headers={"X-Forwarded-For": "6.6.6.6, 203.0.113.9, 172.18.0.2"})
        self.assertEqual(self._ligne("SELECT adresse_ip FROM audit_securite WHERE cible=%s ORDER BY id DESC LIMIT 1", login)[0], "203.0.113.9")

    def _unified(self, numero, pin):
        return self.client.post("/api/public/auth/unified-login", json={"numero": numero, "pin": pin})

    def test_05_connexion_unifiee_compte_les_echecs_et_verrouille(self):
        agent, login = self._agent()
        for rang in range(users_router.VERROU_SEUIL_ECHECS):
            rate_limit._buckets.clear()
            self.assertEqual(self._unified(login, "faux").status_code, 401, rang)
        echecs, verrou = self._ligne("SELECT echecs_login, verrou_jusqu_a FROM utilisateurs WHERE id=%s", agent)
        self.assertEqual(echecs, users_router.VERROU_SEUIL_ECHECS)
        self.assertIsNotNone(verrou)
        self.assertEqual(self._unified(login, self.MOT_DE_PASSE).status_code, 403)
        actions = {l[0] for l in self._tous("SELECT action FROM audit_securite WHERE cible=%s", login)}
        self.assertLessEqual({"auth.login.echec", "auth.verrou", "auth.login.verrou"}, actions)

    def test_05b_pendant_le_verrou_la_reponse_ne_depend_pas_du_mot_de_passe(self):
        agent, login = self._agent()
        for _ in range(users_router.VERROU_SEUIL_ECHECS):
            rate_limit._buckets.clear()
            self._unified(login, "faux")
        for porte in ("agent", "unifiee"):
            rate_limit._buckets.clear()
            if porte == "agent":
                faux = self.client.post("/api/auth/login", data={"username": login, "password": "faux"})
                bon = self.client.post("/api/auth/login", data={"username": login, "password": self.MOT_DE_PASSE})
            else:
                faux, bon = self._unified(login, "faux"), self._unified(login, self.MOT_DE_PASSE)
            self.assertEqual((faux.status_code, faux.json()), (bon.status_code, bon.json()), porte)
            self.assertEqual(bon.status_code, 403)

    def _tous(self, requete, *parametres):
        cur = self.conn.cursor()
        cur.execute(requete, parametres)
        lignes = cur.fetchall()
        cur.close()
        return lignes

    def test_06_connexion_unifiee_refuse_le_compte_expire_et_journalise(self):
        hier = datetime.date.today() - datetime.timedelta(days=1)
        _, expire = self._agent(expiration=hier)
        self.assertEqual(self._unified(expire, self.MOT_DE_PASSE).status_code, 403)
        _, valable = self._agent()
        reponse = self._unified(valable, self.MOT_DE_PASSE)
        self.assertEqual(reponse.status_code, 200, reponse.text)
        self.assertEqual(reponse.json()["account_type"], "staff")
        self.assertEqual(self._ligne("SELECT COUNT(*) FROM audit_securite WHERE cible=%s AND action='auth.login.ok'", valable)[0], 1)
        self.assertEqual(self._ligne("SELECT COUNT(*) FROM audit_securite WHERE cible=%s AND action='auth.login.echec'", expire)[0], 1)

    def test_07_verrou_du_code_a_la_charge_de_la_carte(self):
        self._regler("lecteur_verrou_seuil", "3")
        self._regler("lecteur_verrou_minutes", "15")
        for route in ("/api/public/auth/login", "/api/public/auth/unified-login"):
            with self.subTest(route):
                _, numero = self._lecteur()
                for _ in range(3):
                    self.assertEqual(self.client.post(route, json={"numero": numero, "pin": "faux"}).status_code, 401)
                rate_limit._buckets.clear()
                refus = self.client.post(route, json={"numero": numero, "pin": self.CODE})
                self.assertEqual(refus.status_code, 429, refus.text)
                self.assertIn("carte", refus.json()["detail"])
                # L'erreur ne distingue plus le bon code du mauvais.
                self.assertEqual(self.client.post(route, json={"numero": numero, "pin": "faux"}).status_code, 429)

    def test_08_verrou_leve_a_l_echeance_et_succes_remet_a_zero(self):
        self._regler("lecteur_verrou_seuil", "3")
        usager, numero = self._lecteur()
        for _ in range(2):
            self.client.post("/api/public/auth/login", json={"numero": numero, "pin": "faux"})
        self.assertEqual(self.client.post("/api/public/auth/login", json={"numero": numero, "pin": self.CODE}).status_code, 200)
        self.assertEqual(self._ligne("SELECT echecs FROM cartes_verrou WHERE lecteur_id=%s", usager)[0], 0)
        for _ in range(3):
            self.client.post("/api/public/auth/login", json={"numero": numero, "pin": "faux"})
        self.assertEqual(self.client.post("/api/public/auth/login", json={"numero": numero, "pin": self.CODE}).status_code, 429)
        cur = self.conn.cursor()
        cur.execute("UPDATE cartes_verrou SET verrou_jusqu_a=NOW() - INTERVAL 1 MINUTE WHERE lecteur_id=%s", (usager,))
        cur.close()
        self.assertEqual(self.client.post("/api/public/auth/login", json={"numero": numero, "pin": self.CODE}).status_code, 200)

    def test_09_verrou_reglable_et_desactivable(self):
        self._regler("lecteur_verrou_seuil", "0")
        _, numero = self._lecteur()
        for _ in range(5):
            self.client.post("/api/public/auth/login", json={"numero": numero, "pin": "faux"})
        self.assertEqual(self.client.post("/api/public/auth/login", json={"numero": numero, "pin": self.CODE}).status_code, 200)
        self._regler("lecteur_verrou_seuil", "2")
        reponse = self.client.get("/api/admin/portail/reglages", headers=ADMIN)
        self.assertEqual(reponse.status_code, 200, reponse.text)
        self.assertEqual(reponse.json().get("lecteur_verrou_seuil"), "2")
        self.assertEqual(self.client.put("/api/admin/portail/reglages", headers=ADMIN,
                                         json={"lecteur_verrou_seuil": "4", "lecteur_verrou_minutes": "20"}).status_code, 200)
        self.assertEqual(self._ligne("SELECT valeur FROM parametres_globaux WHERE cle='lecteur_verrou_seuil'")[0], "4")

    def test_10_reinitialisation_leve_le_verrou(self):
        self._regler("lecteur_verrou_seuil", "2")
        _, numero = self._lecteur()
        for _ in range(2):
            self.client.post("/api/public/auth/login", json={"numero": numero, "pin": "faux"})
        liens = []
        with mock.patch("routers.opac._send_reset_email", lambda to, nom, lien: liens.append(lien)):
            self.client.post("/api/public/auth/reset-request", json={"numero": numero})
        nouveau = "BSEC-apres-verrou-1"
        self.assertEqual(self.client.post("/api/public/auth/reset-confirm", json={"token": liens[0].split("token=")[1], "nouveau_pin": nouveau}).status_code, 200)
        self.assertEqual(self.client.post("/api/public/auth/login", json={"numero": numero, "pin": nouveau}).status_code, 200)

    def test_10b_preuve_carte_et_code_de_l_agenda(self):
        """Le verrou tient aussi sur l'autre porte qui contrôle le code, sous le même refus qu'un code faux."""
        from services import agenda
        self._regler("lecteur_verrou_seuil", "3")
        _, numero = self._lecteur()
        for _ in range(3):
            rate_limit._buckets.clear()
            with self.assertRaises(HTTPException) as refus:
                agenda._carte_et_code(self.conn, numero, "faux")
            self.assertEqual(refus.exception.status_code, 400)
        rate_limit._buckets.clear()
        with self.assertRaises(HTTPException) as refus:
            agenda._carte_et_code(self.conn, numero, self.CODE)
        self.assertEqual(refus.exception.status_code, 400)
        self.assertEqual(self.client.post("/api/public/auth/login", json={"numero": numero, "pin": self.CODE}).status_code, 429)

    def test_11_verify_totp_compte_les_essais_par_session(self):
        import pyotp
        from services import totp_service
        agent, login = self._agent()
        secret = totp_service.demarrer_enrolement(self.conn, agent, login)["secret"]
        totp_service.confirmer_enrolement(self.conn, agent, pyotp.TOTP(secret).now())
        session = totp_service.creer_session_login(self.conn, agent)
        autre = totp_service.creer_session_login(self.conn, agent)
        codes = []
        for _ in range(users_router.TOTP_ESSAIS_PAR_SESSION):
            rate_limit._buckets.clear()
            codes.append(self.client.post("/api/auth/verify-totp", json={"session_id": session, "code": "000000"}).status_code)
        self.assertEqual(codes[:-1], [401] * (users_router.TOTP_ESSAIS_PAR_SESSION - 1))
        self.assertEqual(codes[-1], 429)
        # La session n'existe plus : même le bon code ne l'ouvre pas, il faut repasser par le mot de passe.
        apres = self.client.post("/api/auth/verify-totp", json={"session_id": session, "code": pyotp.TOTP(secret).now()})
        self.assertEqual(apres.status_code, 401)
        self.assertIsNone(self._ligne("SELECT id FROM mfa_totp_login WHERE session_id=%s", session))
        # Une autre session garde son propre compte.
        self.assertEqual(self.client.post("/api/auth/verify-totp", json={"session_id": autre, "code": "000000"}).status_code, 401)


class G3CourrielsAnonymes(BaseBsec):
    PIEGE = "Cliquez https://malveillant.example/"

    def test_01_support_public_n_envoie_rien(self):
        cur = self.conn.cursor()
        with mock.patch("services.notification_service.send_email") as envoi:
            reponse = self.client.post("/api/support/public", json={"titre": f"BSEC {self.PIEGE}", "description": "x", "categorie": "suggestion",
                                                                     "email": "victime@example.org", "nom": "BSEC"})
        self.assertEqual(reponse.status_code, 201, reponse.text)
        # Le dépôt reste, l'adresse reste à la disposition de l'agent.
        cur.execute("SELECT contact_email FROM acq_suggestions WHERE id=%s", (reponse.json()["suggestion_id"],))
        adresse = cur.fetchone()[0]
        cur.execute("DELETE FROM acq_suggestions WHERE id=%s", (reponse.json()["suggestion_id"],))
        cur.close()
        self.assertEqual(envoi.call_count, 0)
        self.assertEqual(adresse, "victime@example.org")

    def test_02_support_public_limite(self):
        ids_tickets, ids_suggestions, codes = [], [], []
        for rang in range(15):
            categorie = "suggestion" if rang % 2 else "autre"
            reponse = self.client.post("/api/support/public", json={"titre": f"BSEC limite {self.jeton}", "categorie": categorie})
            codes.append(reponse.status_code)
            if reponse.status_code == 201:
                donnees = reponse.json()
                (ids_suggestions if "suggestion_id" in donnees else ids_tickets).append(donnees.get("suggestion_id") or donnees["id"])
        cur = self.conn.cursor()
        for t in ids_tickets:
            cur.execute("DELETE FROM support_commentaires WHERE ticket_id=%s", (t,))
            cur.execute("DELETE FROM support_tickets WHERE id=%s", (t,))
        for s in ids_suggestions:
            cur.execute("DELETE FROM acq_suggestions WHERE id=%s", (s,))
        cur.close()
        self.assertIn(201, codes)
        self.assertEqual(codes[-1], 429)

    def test_03_veille_sans_texte_libre_et_limitee(self):
        envois = []
        adresse = f"bsec{self.jeton}@exemple.invalid".lower()
        codes, ids = [], []
        with mock.patch("services.veille_newsletter._send_html", lambda to, sujet, html, texte="": envois.append((to, sujet, html, texte)) or True):
            for rang in range(8):
                reponse = self.client.post("/api/public/veille/abonnement", json={"email": adresse, "nom": self.PIEGE, "organisme": "BSEC"})
                codes.append(reponse.status_code)
                if reponse.status_code == 200:
                    ids.append(reponse.json()["id"])
        cur = self.conn.cursor()
        cur.execute("DELETE FROM veille_abonnements WHERE email=%s", (adresse,))
        cur.close()
        self.assertTrue(envois)
        for envoi in envois:
            self.assertNotIn("malveillant", " ".join(envoi[1:]))
        self.assertEqual(codes[-1], 429)
        self.assertLessEqual(len(envois), 3)

    def test_04_inscription_anonyme_sans_texte_libre(self):
        from routers.action_culturelle_router import confirmer_inscription
        with mock.patch("services.notification_service.send_email") as envoi:
            confirmer_inscription(self.conn, {"statut": "inscrit", "email": "victime@example.org", "nom": self.PIEGE,
                                              "titre": "Conte", "lie_au_compte": False})
        self.assertNotIn("malveillant", " ".join(str(a) for a in envoi.call_args[0]))
        with mock.patch("services.notification_service.send_email") as envoi:
            confirmer_inscription(self.conn, {"statut": "inscrit", "email": "lecteur@exemple.invalid", "nom": "Camille",
                                              "titre": "Conte", "lie_au_compte": True})
        self.assertIn("Camille", " ".join(str(a) for a in envoi.call_args[0]))


class G4RafraichissementOidc(BaseBsec):
    def _appel(self, jeton):
        return self.client.post("/api/auth/oidc/refresh", json={"token": jeton})

    def _simuler(self, actif="1"):
        class Rep:
            status_code = 200
            def json(self):
                return {}
        return (
            mock.patch.object(oidc_router, "_get_oidc_params", lambda c: {
                "oidc_actif": actif, "oidc_discovery_url": "https://idp.invalid", "oidc_client_id": "a",
                "oidc_client_secret": "b", "oidc_overwrite_roles_on_login": "0"}),
            mock.patch.object(oidc_router, "_get_provider_config", lambda u: {"token_endpoint": "https://idp.invalid/t"}),
            mock.patch.object(oidc_router, "httpx", mock.Mock(post=lambda *a, **k: Rep(), get=lambda *a, **k: Rep())),
        )

    def test_refus_sans_exception_oidc_actif_ou_eteint(self):
        agent, login = self._agent(role="admin_general")
        cur = self.conn.cursor()
        cur.execute("INSERT INTO oidc_user_tokens (user_id, refresh_token) VALUES (%s,'bsec')", (agent,))
        cur.close()
        identite = {"sub": str(agent), "login": login, "role": "admin_general", "permissions": {}}
        cas = {
            "lecteur valable": _jeton_brut({"sub": str(agent), "type": "patron"}),
            "lecteur expiré": _jeton_brut({"sub": str(agent), "type": "patron"}, heures=-720),
            "réinitialisation": _jeton_brut({"sub": str(agent), "type": "pin_reset"}),
            "agent expiré": _jeton_brut({**identite, "type": "agent"}, heures=-1),
            "agent ancien expiré": _jeton_brut(identite, heures=-1),
        }
        for actif in ("1", "0"):
            a, b, c = self._simuler(actif)
            with a, b, c:
                for motif, jeton in cas.items():
                    with self.subTest(motif, actif=actif):
                        reponse = self._appel(jeton)
                        self.assertEqual(reponse.status_code, 401, reponse.text)

    def test_jeton_d_agent_valable(self):
        agent, login = self._agent(role="user")
        cur = self.conn.cursor()
        cur.execute("INSERT INTO oidc_user_tokens (user_id, refresh_token) VALUES (%s,'bsec')", (agent,))
        cur.close()
        jeton = create_token({"sub": str(agent), "login": login, "role": "user", "permissions": {}})
        a, b, c = self._simuler("1")
        with a, b, c:
            reponse = self._appel(jeton)
        self.assertEqual(reponse.status_code, 200, reponse.text)
        self.assertEqual(jwt.get_unverified_claims(reponse.json()["token"])["type"], "agent")
        a, b, c = self._simuler("0")
        with a, b, c:
            self.assertEqual(self._appel(jeton).status_code, 400)


class ReservesMoyennes(BaseBsec):
    def _notification(self, secret, mouvement, secret_config, actif=True):
        from services import paiement
        profil = paiement.PROFILS["generique_hmac"]
        prefixe = profil.get("prefixe_signe", "")
        donnees = {f"{prefixe}statut": "paid", f"{prefixe}reference": f"BIB-{mouvement}-x", f"{prefixe}montant": "100"}
        donnees[profil.get("champ_signature", "signature")] = paiement.signer(donnees, secret, profil)
        config = {"actif": actif, "profil": "generique_hmac", "boutique": "", "secret": secret_config,
                  "url_retour": "", "url_notification": "", "url_plateforme": ""}
        with mock.patch.object(portefeuille_router, "_config_paiement", lambda c: config):
            return self.client.post("/api/paiement/notification", data=donnees)

    def test_paiement_secret_vide_refuse(self):
        usager, _ = self._lecteur()
        cur = self.conn.cursor()
        cur.execute("INSERT INTO portefeuille_mouvements (usager_id, type, montant, motif, statut) VALUES (%s,'credit',1,'BSEC','en_attente')", (usager,))
        mouvement = cur.lastrowid
        try:
            reponse = self._notification("", mouvement, "")
            self.assertEqual(reponse.status_code, 403, reponse.text)
            self.assertEqual(self._ligne("SELECT statut FROM portefeuille_mouvements WHERE id=%s", mouvement)[0], "en_attente")
            self.assertEqual(self._notification("BSEC-secret", mouvement, "   ").status_code, 403)
            # Le service lui-même ne valide aucune signature sans secret.
            from services import paiement
            profil = paiement.PROFILS["generique_hmac"]
            donnees = {"statut": "paid"}
            donnees[profil.get("champ_signature", "signature")] = paiement.signer(donnees, "", profil)
            self.assertFalse(paiement.signature_valide(donnees, "", profil))
            # Avec son secret, la plateforme solde toujours le mouvement.
            self.assertEqual(self._notification("BSEC-secret", mouvement, "BSEC-secret").status_code, 200)
            self.assertEqual(self._ligne("SELECT statut FROM portefeuille_mouvements WHERE id=%s", mouvement)[0], "paye")
        finally:
            cur.execute("DELETE FROM portefeuille_mouvements WHERE id=%s", (mouvement,))
            cur.close()

    def test_reversibilite_memes_marqueurs_que_le_masquage(self):
        from routers.sites import _is_secret_key
        from services import reversibilite
        for cle in ("apidae_cle_api", "apidae_jeton_ecriture", "paiement_secret", "smtp_password", "oidc_client_secret", "exemple_pwd"):
            with self.subTest(cle):
                self.assertTrue(_is_secret_key(cle))
                self.assertTrue(reversibilite.parametre_secret(cle))
        self.assertFalse(reversibilite.parametre_secret("nom_bibliotheque"))
        cur = self.conn.cursor()
        cur.execute("SELECT cle FROM parametres_globaux")
        for (cle,) in cur.fetchall():
            if _is_secret_key(cle):
                self.assertTrue(reversibilite.parametre_secret(cle), cle)
        cur.close()

    def test_redirections_de_deconnexion(self):
        mechant = "https://malveillant.example/"
        for parametre in ("url", "service"):
            reponse = self.client.get("/api/cas/logout", params={parametre: mechant}, follow_redirects=False)
            self.assertEqual(reponse.status_code, 200, parametre)
            self.assertNotIn("location", reponse.headers)
        for piege in ("//malveillant.example/", "/\\malveillant.example/", "https:malveillant.example", "javascript:alert(1)",
                      "https://malveillant.example@quadri.invalid/", "https://quadri.invalid.malveillant.example/", "/ok\r\nX: y"):
            with self.subTest(piege):
                self.assertNotIn("location", self.client.get("/api/cas/logout", params={"url": piege}, follow_redirects=False).headers)
                suite = self.client.get("/api/auth/oidc/logout", params={"redirect": piege}, follow_redirects=False)
                self.assertEqual(suite.headers.get("location"), "/login")
        self.assertEqual(self.client.get("/api/auth/oidc/logout", params={"redirect": mechant}, follow_redirects=False).headers.get("location"), "/login")
        # Une adresse locale et une origine déclarée passent.
        self.assertEqual(self.client.get("/api/auth/oidc/logout", params={"redirect": "/portail"}, follow_redirects=False).headers.get("location"), "/portail")
        self._regler("deconnexion_origines_admises", "https://sso.exemple.invalid, https://quadri.invalid")
        self.assertEqual(self.client.get("/api/auth/oidc/logout", params={"redirect": "https://sso.exemple.invalid/fin"}, follow_redirects=False).headers.get("location"), "https://sso.exemple.invalid/fin")
        self.assertEqual(self.client.get("/api/cas/logout", params={"url": "https://quadri.invalid/x"}, follow_redirects=False).headers.get("location"), "https://quadri.invalid/x")
        # Le service inscrit au registre CAS reste admis tant qu'il est actif.
        cur = self.conn.cursor()
        cur.execute("INSERT INTO cas_services (nom, service_url, actif) VALUES (%s,%s,1)", (f"BSEC {self.jeton}", "https://ent.exemple.invalid/cas"))
        service = cur.lastrowid
        try:
            self.assertEqual(self.client.get("/api/cas/logout", params={"service": "https://ent.exemple.invalid/retour"}, follow_redirects=False).headers.get("location"), "https://ent.exemple.invalid/retour")
            cur.execute("UPDATE cas_services SET actif=0 WHERE id=%s", (service,))
            self.assertNotIn("location", self.client.get("/api/cas/logout", params={"service": "https://ent.exemple.invalid/retour"}, follow_redirects=False).headers)
        finally:
            cur.execute("DELETE FROM cas_services WHERE id=%s", (service,))
            cur.close()


if __name__ == "__main__":
    unittest.main()
