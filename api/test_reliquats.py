"""Restes des lots du catalogue et de la circulation : parcours joués par l'API sur la base du banc.

Les lignes portent le préfixe BREL et disparaissent à la fin.
Usage : python -m unittest test_reliquats
"""
import io
import json
import os
import socket
import ssl
import tempfile
import threading
import unittest
import xml.etree.ElementTree as ET
import zipfile
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest import mock

import pymarc
from fastapi.testclient import TestClient

from auth import create_token
from db import pool
from main import app

ENTETE = {"Authorization": "Bearer " + create_token(
    {"sub": "1", "login": "banc", "role": "admin_general", "permissions": {}})}
PNG = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360000002000001"
                    "e221bc330000000049454e44ae426082")


def _isbn13(graine: int) -> str:
    base = f"978{graine % 10**9:09d}"
    cle = (10 - sum(int(c) * (3 if i % 2 else 1) for i, c in enumerate(base)) % 10) % 10
    return base + str(cle)


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app, raise_server_exceptions=os.getenv("BANC_LEVER") == "1")
        cls.conn = pool.get_connection()
        cls.conn._cnx.autocommit = True
        cls.cur = cls.conn.cursor()
        cls.graine = int(datetime.now().timestamp()) % 10**8
        cls.reglages = {}

    @classmethod
    def tearDownClass(cls):
        c = cls.cur
        for cle, valeur in cls.reglages.items():
            if valeur is None:
                c.execute("DELETE FROM parametres_globaux WHERE cle=%s", (cle,))
            else:
                c.execute("UPDATE parametres_globaux SET valeur=%s WHERE cle=%s", (valeur, cle))
        c.execute("SELECT DISTINCT z.notice_id FROM zones z JOIN sous_zones s ON s.zone_id=z.id "
                  "WHERE z.code='200' AND s.code='a' AND s.valeur LIKE 'BREL%'")
        notices = [l[0] for l in c.fetchall()]
        for nid in notices:
            c.execute("DELETE FROM prets WHERE exemplaire_id IN (SELECT id FROM exemplaires WHERE notice_id=%s)", (nid,))
            c.execute("DELETE FROM exemplaires WHERE notice_id=%s", (nid,))
            c.execute("DELETE FROM periodiques_numeros WHERE abonnement_id IN (SELECT id FROM periodiques_abonnements WHERE notice_id=%s)", (nid,))
            c.execute("DELETE FROM periodiques_abonnements WHERE notice_id=%s", (nid,))
            c.execute("DELETE FROM acq_notices WHERE notice_id=%s", (nid,))
            c.execute("DELETE FROM notices WHERE id=%s", (nid,))
        c.execute("DELETE FROM acq_suggestions WHERE titre LIKE 'BREL%'")
        c.execute("DELETE FROM acq_notices WHERE titre LIKE 'BREL%'")
        c.execute("DELETE FROM acq_fournisseurs WHERE nom LIKE 'BREL%'")
        c.execute("DELETE FROM poldoc_enveloppes WHERE nom LIKE 'BREL%'")
        c.execute("DELETE FROM import_profils WHERE code LIKE 'brel%'")
        c.execute("DELETE FROM import_rapports WHERE fichier LIKE 'BREL%'")
        c.execute("DELETE FROM ac_inscriptions WHERE evenement_id IN (SELECT id FROM ac_evenements WHERE titre LIKE 'BREL%')")
        c.execute("DELETE FROM ac_evenements WHERE titre LIKE 'BREL%'")
        c.execute("DELETE FROM usagers WHERE nom LIKE 'BREL%'")
        c.execute("DELETE FROM notification_courriers WHERE destinataire_nom LIKE 'BREL%'")
        c.execute("DELETE FROM acq_modeles_document WHERE entete LIKE 'BREL%'")
        c.execute("DELETE FROM paniers WHERE nom LIKE 'BREL%'")
        c.execute("DELETE FROM fermetures_exceptionnelles WHERE motif LIKE 'BREL%'")
        cls.conn.close()

    def _un(self, sql, *params):
        self.cur.execute(sql, params)
        return self.cur.fetchone()

    def _regler(self, cle, valeur):
        if cle not in type(self).reglages:
            ligne = self._un("SELECT valeur FROM parametres_globaux WHERE cle=%s", cle)
            type(self).reglages[cle] = ligne[0] if ligne else None
        self._put("/api/catalogue/reglages", json={"reglages": {cle: valeur}})

    def _post(self, url, attendu=None, **k):
        r = self.client.post(url, headers=ENTETE, **k)
        if attendu is None:
            self.assertLess(r.status_code, 300, f"{url} : {r.text}")
        else:
            self.assertEqual(r.status_code, attendu, f"{url} : {r.text}")
        return r.json() if r.headers.get("content-type", "").startswith("application/json") else r

    def _put(self, url, **k):
        r = self.client.put(url, headers=ENTETE, **k)
        self.assertLess(r.status_code, 300, f"{url} : {r.text}")
        return r.json()

    def _get(self, url, **k):
        r = self.client.get(url, headers=ENTETE, **k)
        self.assertEqual(r.status_code, 200, f"{url} : {r.text}")
        return r

    def _notice(self, titre, type_doc="monographie", statut="valide"):
        self.cur.execute("INSERT INTO notices (type_doc, statut) VALUES (%s,%s)", (type_doc, statut))
        nid = self.cur.lastrowid
        self.cur.execute("INSERT INTO zones (notice_id, code, ind1, ind2, position) VALUES (%s,'200',' ',' ',0)", (nid,))
        self.cur.execute("INSERT INTO sous_zones (zone_id, code, valeur, position) VALUES (%s,'a',%s,0)", (self.cur.lastrowid, titre))
        return nid

    def _deux_sites(self):
        self.cur.execute("SELECT id FROM sites ORDER BY id LIMIT 2")
        sites = [l[0] for l in self.cur.fetchall()]
        if len(sites) < 2:
            self.skipTest("Le banc ne porte qu'une bibliothèque")
        return sites

    def _lecteur(self, suffixe):
        self.cur.execute("INSERT INTO usagers (numero, nom, prenom, email, date_expiration, actif) "
                         "VALUES (%s,%s,'Banc',%s,%s,1)",
                         (f"BREL{self.graine}{suffixe}", f"BREL{suffixe}", f"brel{suffixe}@example.invalid", date.today() + timedelta(days=300)))
        return self.cur.lastrowid


class ExecutionBudgetaire(Base):
    """Ligne 112 : le montant d'abonnement entre dans l'exécution de l'enveloppe."""

    def _enveloppe(self, nom, annee):
        return self._post("/api/poldoc/enveloppes", json={"nom": nom, "annee": annee, "montant_cible": 1000, "criteres": {"section": "BREL-aucune"}})["id"]

    def _execution(self, eid):
        return self._get(f"/api/poldoc/enveloppes/{eid}").json()["execution"]

    def test_abonnement_impute_engage_le_credit(self):
        annee = date.today().year + 3
        eid = self._enveloppe("BREL Revues", annee)
        self.assertEqual(self._execution(eid)["engage"], 0)
        notice = self._notice("BREL Revue", "periodique")
        corps = {"notice_id": notice, "site_id": 1, "frequence_id": None, "pattern_id": None, "fournisseur": "BREL",
                 "date_debut": f"{annee}-01-01", "enveloppe_id": eid, "montant_annuel": 120.5}
        abo = self._post("/api/periodiques", json=corps)["id"]
        ex = self._execution(eid)
        self.assertEqual(ex["engage"], 120.5)
        self.assertEqual(ex["abonnements"], {"nombre": 1, "montant": 120.5})
        self.assertEqual(ex["reste"], 879.5)
        self.assertAlmostEqual(ex["pct_execution"], 12.05, delta=0.06)

        # Un abonnement clos avant l'exercice ne pèse plus sur lui.
        self.cur.execute("UPDATE periodiques_abonnements SET date_debut=%s, date_fin=%s WHERE id=%s", (f"{annee - 3}-01-01", f"{annee - 1}-12-31", abo))
        self.assertEqual(self._execution(eid)["engage"], 0)
        # Un abonnement arrêté non plus.
        self.cur.execute("UPDATE periodiques_abonnements SET date_debut=%s, date_fin=NULL, actif=0 WHERE id=%s", (f"{annee}-01-01", abo))
        self.assertEqual(self._execution(eid)["engage"], 0)

    def test_exemplaire_impute_nommement_compte_au_realise(self):
        annee = date.today().year
        eid = self._enveloppe("BREL Imputation", annee)
        notice = self._notice("BREL Imputé")
        self._post(f"/api/exemplaires/notice/{notice}", json={
            "code_barres": f"BREL{self.graine}E", "statut": "disponible", "site_id": 1, "prix": 30,
            "date_acquisition": f"{annee}-02-03", "enveloppe_id": eid})
        ex = self._execution(eid)
        self.assertEqual((ex["depense"], ex["docs_acquis"]), (30, 1))


class Export995(Base):
    """Ligne 81 : l'export restitue le fournisseur et le budget saisis sur l'exemplaire."""

    def _preparer(self):
        fournisseur = self._post("/api/acquisitions/fournisseurs", json={"nom": "BREL Librairie"})["id"]
        enveloppe = self._post("/api/poldoc/enveloppes", json={"nom": "BREL Budget Jeunesse", "annee": date.today().year, "montant_cible": 10, "criteres": {}})["id"]
        notice = self._notice("BREL Export")
        type(self).rang = getattr(type(self), "rang", 0) + 1
        code = f"BREL{self.graine}F{self.rang}"
        self._post(f"/api/exemplaires/notice/{notice}", json={
            "code_barres": code, "cote": "BREL 1", "statut": "disponible", "site_id": 1, "prix": 12.5, "section": "Jeunesse",
            "fournisseur_id": fournisseur, "enveloppe_id": enveloppe, "note": "BREL note", "nouveaute": True,
            "origine_acquisition": "BREL Mairie", "pret_possible": False})
        return notice, code

    def _zone(self, contenu, code):
        lecteur = pymarc.MARCReader(io.BytesIO(contenu), to_unicode=True, force_utf8=True)
        for notice in lecteur:
            for z in notice.get_fields("995"):
                if code in z.get_subfields("f"):
                    return z
        self.fail("Exemplaire absent de la 995")

    def test_fournisseur_et_budget_dans_les_deux_exports(self):
        notice, code = self._preparer()
        r = self._post("/api/notices/export", json={"notice_ids": [notice], "format": "unimarc"})
        z = self._zone(r.content, code)
        self.assertEqual(z.get_subfields("a"), ["BREL Librairie"])
        self.assertEqual(z.get_subfields("w"), ["BREL Budget Jeunesse"])
        self.assertEqual(z.get_subfields("v"), ["12.50"])
        self.assertEqual(z.get_subfields("k"), ["BREL 1"])
        self.assertEqual(z.get_subfields("o"), ["c"])
        self.assertEqual(z.get_subfields("u"), ["BREL note"])
        self.assertEqual(z.get_subfields("b"), ["BREL Mairie"])
        self.assertEqual(z.get_subfields("y"), ["oui"])
        # L'export du panier et de la recherche passait sans ses exemplaires.
        r = self._post("/api/export/unimarc", json={"notice_ids": [notice]})
        self.assertEqual(self._zone(r.content, code).get_subfields("a"), ["BREL Librairie"])

    def test_formulaire_vide_accepte(self):
        """Le formulaire envoie des chaînes vides : l'ajout d'un exemplaire ne doit pas échouer."""
        notice = self._notice("BREL Formulaire vide")
        r = self._post(f"/api/exemplaires/notice/{notice}", json={
            "code_barres": f"BREL{self.graine}V", "statut": "disponible", "site_id": 1, "cote_type": "",
            "localisation_temporaire_fin": "", "date_inventaire": "", "prix": "", "nb_prets_total": "", "fournisseur_id": ""})
        self.assertIsNone(r["localisation_temporaire_fin"])
        self.assertIsNone(r["prix"])

    def test_code_barres_deja_pris_refuse_sans_erreur_serveur(self):
        notice, code = self._preparer()
        r = self.client.post(f"/api/exemplaires/notice/{notice}", headers=ENTETE, json={"code_barres": code, "statut": "disponible", "site_id": 1})
        self.assertEqual(r.status_code, 409, r.text)
        self.assertIn("déjà", r.json()["detail"])

    def test_correspondance_reglable_a_l_ecran(self):
        notice, code = self._preparer()
        self.addCleanup(self._regler, "export_995_correspondance", "")
        self._regler("export_995_correspondance", json.dumps({"budget": "9", "prix": ""}))
        r = self._post("/api/notices/export", json={"notice_ids": [notice], "format": "unimarc"})
        z = self._zone(r.content, code)
        self.assertEqual(z.get_subfields("9"), ["BREL Budget Jeunesse"])
        self.assertEqual(z.get_subfields("w"), [])
        self.assertEqual(z.get_subfields("v"), [])
        # Deux données sur la même sous-zone se confondraient à la relecture.
        r = self.client.put("/api/catalogue/reglages", headers=ENTETE,
                            json={"reglages": {"export_995_correspondance": json.dumps({"budget": "a"})}})
        self.assertLess(r.status_code, 300)  # « a » n'est alors porté explicitement que par le budget
        r = self.client.put("/api/catalogue/reglages", headers=ENTETE,
                            json={"reglages": {"export_995_correspondance": json.dumps({"budget": "a", "fournisseur": "a"})}})
        self.assertEqual(r.status_code, 400)


class SuggestionSignalee(Base):
    """Ligne 137 : le titre suggéré paraît au catalogue professionnel et reste caché du public."""

    def test_titre_absent_notice_en_cours_invisible_du_public(self):
        s = self._post("/api/acquisitions/suggestions", json={"titre": f"BREL Suggéré {self.graine}", "auteur": "BREL Auteur"})
        notice = s["notice_id"]
        self.assertTrue(notice)
        self.assertEqual(self._un("SELECT statut FROM notices WHERE id=%s", notice)[0], "en_cours")
        etats = self._post("/api/acquisitions/etats-titres", json={"notice_ids": [notice]})
        self.assertEqual(etats[str(notice)]["suggestions"], 1)
        # Le portail refuse la notice.
        self.assertIn(TestClient(app).get(f"/api/opac/notices/{notice}").status_code, (403, 404))
        # L'acceptation ne prend pas cette notice pour un doublon et la garde.
        accepte = self._post(f"/api/acquisitions/suggestions/{s['id']}/accepter")
        self.assertEqual(self._un("SELECT notice_id FROM acq_notices WHERE id=%s", accepte["acq_notice_id"])[0], notice)
        etats = self._post("/api/acquisitions/etats-titres", json={"notice_ids": [notice]})
        self.assertEqual(etats[str(notice)]["suggestions"], 1)

    def test_rejet_retire_la_notice_nee_de_la_suggestion(self):
        s = self._post("/api/acquisitions/suggestions", json={"titre": f"BREL Rejeté {self.graine}"})
        self._post(f"/api/acquisitions/suggestions/{s['id']}/rejeter", params={"motif": "Hors politique"})
        self.assertEqual(self._un("SELECT statut FROM notices WHERE id=%s", s["notice_id"])[0], "supprime")
        etats = self._post("/api/acquisitions/etats-titres", json={"notice_ids": [s["notice_id"]]})
        self.assertEqual(etats[str(s["notice_id"])]["suggestions"], 0)

    def test_titre_present_le_badge_vient_sur_sa_notice(self):
        isbn = _isbn13(self.graine + 7)
        notice = self._notice("BREL Déjà là")
        self.cur.execute("INSERT INTO zones (notice_id, code, ind1, ind2, position) VALUES (%s,'010',' ',' ',1)", (notice,))
        self.cur.execute("INSERT INTO sous_zones (zone_id, code, valeur, position) VALUES (%s,'a',%s,0)", (self.cur.lastrowid, isbn))
        s = self._post("/api/acquisitions/suggestions", json={"titre": "BREL Titre saisi autrement", "isbn": isbn})
        self.assertEqual(s["notice_id"], notice)
        self.assertEqual(self._post("/api/acquisitions/etats-titres", json={"notice_ids": [notice]})[str(notice)]["suggestions"], 1)
        # La suppression d'une suggestion n'emporte jamais une notice qui existait avant elle.
        self.client.delete(f"/api/acquisitions/suggestions/{s['id']}", headers=ENTETE)
        self.assertEqual(self._un("SELECT statut FROM notices WHERE id=%s", notice)[0], "valide")


class ElementsRda(Base):
    """Ligne 70 : zones 181, 182 et 183 aux codes de la liste RDAfrCarrier et du mémo de l'Abes."""

    ATTENDU = {"monographie": ("txt", "n", "nga"), "carte": ("cri", "n", "nda"), "dvd": ("tdi", "v", "vcc"),
               "document_sonore": ("spw", "s", "sea"), "numerique": ("txt", "c", "ceb"), "objet": ("tdf", "n", "nez")}

    def _zones(self, notice):
        self.cur.execute("SELECT z.code, z.ind2, s.code, s.valeur FROM zones z JOIN sous_zones s ON s.zone_id=z.id "
                         "WHERE z.notice_id=%s AND z.code IN ('181','182','183') ORDER BY z.code, s.position", (notice,))
        return [(a, b.strip() or " ", c, d) for a, b, c, d in self.cur.fetchall()]

    def test_codes_par_type_avec_leur_source(self):
        for type_doc, (contenu, mediation, support) in self.ATTENDU.items():
            notice = self._notice(f"BREL RDA {type_doc}", type_doc)
            self.assertEqual(self._post(f"/api/catalogue/notices/{notice}/rda")["ajoutees"], ["181", "182", "183"])
            self.assertEqual(self._zones(notice), [
                ("181", " ", "c", contenu), ("181", " ", "2", "rdacontent"),
                ("182", " ", "c", mediation), ("182", " ", "2", "rdamedia"),
                ("183", "1", "a", support), ("183", "1", "2", "RDAfrCarrier")])

    def test_zone_presente_intacte_et_correspondance_reglable(self):
        notice = self._notice("BREL RDA réglé", "objet")
        self.cur.execute("INSERT INTO zones (notice_id, code, ind1, ind2, position) VALUES (%s,'183',' ',' ',5)", (notice,))
        self.cur.execute("INSERT INTO sous_zones (zone_id, code, valeur, position) VALUES (%s,'a','neb',0)", (self.cur.lastrowid,))
        avant = self._un("SELECT valeur FROM parametres_globaux WHERE cle='rda_correspondance'")
        type(self).reglages.setdefault("rda_correspondance", avant[0] if avant else None)
        table = self._get("/api/catalogue/rda").json()
        table["objet"]["contenu"] = "tdm"
        self._put("/api/catalogue/rda", json={"correspondance": table})
        self.assertEqual(self._post(f"/api/catalogue/notices/{notice}/rda")["ajoutees"], ["181", "182"])
        zones = self._zones(notice)
        self.assertIn(("181", " ", "c", "tdm"), zones)
        self.assertIn(("183", " ", "a", "neb"), zones)
        table["objet"]["support"] = "beaucoup trop long"
        self.assertEqual(self.client.put("/api/catalogue/rda", headers=ENTETE, json={"correspondance": table}).status_code, 400)


class ServeurFournisseur(BaseHTTPRequestHandler):
    reponse = b""
    demandes = []

    def do_GET(self):
        type(self).demandes.append(self.path)
        self.send_response(200 if self.reponse else 404)
        self.send_header("Content-Length", str(len(self.reponse)))
        self.end_headers()
        self.wfile.write(self.reponse)

    def log_message(self, *a):
        pass


class RecuperationFournisseur(Base):
    """Ligne 182 : la notice du fournisseur arrive par son adresse, en TLS, sur un serveur de banc."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import ec
        cle = ec.generate_private_key(ec.SECP256R1())
        # Le conteneur joint son propre nom sur le réseau du banc : la garde de sortie joue pour de vrai,
        # sa boucle locale restant fermée. Seule cette adresse s'ouvre, par le réglage de l'hébergeur.
        cls.hote = socket.gethostname()
        cls.reglage_sortie = {"QS_SORTIE_RESEAUX_AUTORISES": socket.gethostbyname(cls.hote) + "/32"}
        nom = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, cls.hote)])
        maintenant = datetime(2020, 1, 1)
        cert = (x509.CertificateBuilder().subject_name(nom).issuer_name(nom).public_key(cle.public_key())
                .serial_number(x509.random_serial_number()).not_valid_before(maintenant).not_valid_after(datetime(2040, 1, 1))
                .add_extension(x509.SubjectAlternativeName([x509.DNSName(cls.hote)]), False)
                .add_extension(x509.BasicConstraints(ca=True, path_length=None), True).sign(cle, hashes.SHA256()))
        cls.dossier = tempfile.TemporaryDirectory()
        cls.chemin_cert = os.path.join(cls.dossier.name, "c.pem")
        chemin_cle = os.path.join(cls.dossier.name, "k.pem")
        with open(cls.chemin_cert, "wb") as f:
            f.write(cert.public_bytes(serialization.Encoding.PEM))
        with open(chemin_cle, "wb") as f:
            f.write(cle.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
        contexte = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        contexte.load_cert_chain(cls.chemin_cert, chemin_cle)
        cls.serveur = HTTPServer(("0.0.0.0", 0), ServeurFournisseur)
        cls.serveur.socket = contexte.wrap_socket(cls.serveur.socket, server_side=True)
        cls.port = cls.serveur.server_address[1]
        threading.Thread(target=cls.serveur.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.serveur.shutdown()
        cls.serveur.server_close()
        cls.dossier.cleanup()
        super().tearDownClass()

    def _profil(self, url, code):
        return self._post("/api/import/profils", json={"code": code, "nom": f"BREL {code}", "format": "unimarc", "url_notice": url})["id"]

    def test_sortie_reelle_sans_doublure(self):
        """La sortie HTTP s'éprouve sur une vraie connexion : une doublure de `httpx` masquait une erreur à chaque appel."""
        from services import sortie_http
        ServeurFournisseur.reponse = b"contenu du banc"
        with self._banc():
            self.assertEqual(sortie_http.lire(f"https://{self.hote}:{self.port}/lire"), "contenu du banc")
            reponse = sortie_http.demander("GET", f"https://{self.hote}:{self.port}/demander")
        self.assertEqual((reponse.statut, reponse.contenu), (200, b"contenu du banc"))

    def _banc(self):
        return mock.patch.dict(os.environ, {"SSL_CERT_FILE": self.chemin_cert, **self.reglage_sortie})

    def test_notice_recue_du_serveur_puis_importee(self):
        isbn = _isbn13(self.graine + 11)
        r = pymarc.Record(force_utf8=True)
        r.add_field(pymarc.Field(tag="010", indicators=[" ", " "], subfields=[pymarc.Subfield("a", isbn)]))
        r.add_field(pymarc.Field(tag="200", indicators=["1", " "], subfields=[pymarc.Subfield("a", "BREL Notice du fournisseur")]))
        ServeurFournisseur.reponse = r.as_marc()
        ServeurFournisseur.demandes = []
        profil = self._profil(f"https://{self.hote}:{self.port}/notice/{{isbn}}.mrc", f"brel{self.graine}a")
        with self._banc():
            session = self._post(f"/api/import/profils/{profil}/recuperer", params={"isbn": isbn})
        self.assertEqual(ServeurFournisseur.demandes, [f"/notice/{isbn}.mrc"])
        self.assertEqual(session["total"], 1)
        # Puis l'import habituel : la notice entre au catalogue, à l'état réglé par l'aperçu.
        fin = self._post(f"/api/import/confirm/{session['session_id']}", params={"matching": "none"}, json={"site_id": 1})
        self.assertEqual(fin["imported"], 1)
        self.assertEqual(self._un("SELECT COUNT(*) FROM sous_zones WHERE valeur='BREL Notice du fournisseur'")[0] >= 1, True)

    def test_garde_sortante_intacte(self):
        isbn = _isbn13(self.graine + 12)
        # La boucle locale reste fermée, sans réglage ou avec.
        profil = self._profil(f"https://localhost:{self.port}/{{isbn}}", f"brel{self.graine}b")
        r = self.client.post(f"/api/import/profils/{profil}/recuperer", headers=ENTETE, params={"isbn": isbn})
        self.assertEqual(r.status_code, 400)
        self.assertIn("refusée", r.json()["detail"])
        # L'adresse du banc, sans le réglage de l'hébergeur, est une machine privée.
        profil = self._profil(f"https://{self.hote}:{self.port}/{{isbn}}", f"brel{self.graine}e")
        r = self.client.post(f"/api/import/profils/{profil}/recuperer", headers=ENTETE, params={"isbn": isbn})
        self.assertEqual(r.status_code, 400)
        r = self.client.post("/api/import/profils", headers=ENTETE, json={"code": f"brel{self.graine}c", "nom": "BREL c", "format": "unimarc", "url_notice": "http://exemple.fr/{isbn}"})
        self.assertEqual(r.status_code, 400)

    def test_fournisseur_en_erreur(self):
        ServeurFournisseur.reponse = b""
        profil = self._profil(f"https://{self.hote}:{self.port}/x/{{isbn}}", f"brel{self.graine}d")
        with self._banc():
            r = self.client.post(f"/api/import/profils/{profil}/recuperer", headers=ENTETE, params={"isbn": _isbn13(self.graine + 13)})
        self.assertEqual(r.status_code, 502)
        self.assertIn("404", r.json()["detail"])


class DocumentsGestion(Base):
    """Lignes 191, 192 et 193 : mise en forme, logo et traitement de texte."""

    def _modele(self, type_document, **k):
        corps = {"type_document": type_document, "police": "times", "taille": 13, "couleur": "#AA0011",
                 "entete": "BREL en-tête réglé", "pied": "BREL pied réglé", "colonnes": [], "tri": "titre"}
        corps.update(k)
        self._put("/api/acquisitions/modeles", json=corps)
        self._post("/api/acquisitions/modeles/logo", params={"type_document": type_document},
                   files={"fichier": ("logo.png", PNG, "image/png")})

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.cur.execute("SELECT type_document, site_id FROM acq_modeles_document")
        cls.modeles_avant = set(cls.cur.fetchall())

    @classmethod
    def tearDownClass(cls):
        cls.cur.execute("DELETE FROM acq_modeles_document WHERE entete LIKE 'BREL%' OR entete IS NULL AND logo IS NOT NULL AND type_document IN "
                        "('rappel','mise_a_disposition','statistiques','fermetures','invitation','nouveautes','bibliographie','etiquette_cote')")
        super().tearDownClass()

    def _controle_docx(self, contenu, attendus):
        z = zipfile.ZipFile(io.BytesIO(contenu))
        document = z.read("word/document.xml").decode()
        ET.fromstring(document)
        ET.fromstring(z.read("word/_rels/document.xml.rels"))
        self.assertTrue(any(n.startswith("word/media/image") for n in z.namelist()), "logo absent")
        self.assertIn('w:ascii="Times New Roman"', document)
        self.assertIn('w:sz w:val="26"', document)
        for a in attendus:
            self.assertIn(a, document)

    def _controle_odt(self, contenu, attendus):
        z = zipfile.ZipFile(io.BytesIO(contenu))
        self.assertEqual(z.namelist()[0], "mimetype")
        self.assertEqual(z.read("mimetype").decode(), "application/vnd.oasis.opendocument.text")
        document = z.read("content.xml").decode()
        ET.fromstring(document)
        self.assertTrue(any(n.startswith("Pictures/image") for n in z.namelist()), "logo absent")
        self.assertIn("Times New Roman", document)
        self.assertIn('fo:font-size="13pt"', document)
        self.assertIn('#AA0011', document)
        for a in attendus:
            self.assertIn(a, document)

    def test_nouveautes_fermetures_invitation_aux_trois_formats(self):
        notice = self._notice("BREL Nouveau titre")
        self._post(f"/api/exemplaires/notice/{notice}", json={"code_barres": f"BREL{self.graine}N", "statut": "disponible", "site_id": 1, "nouveaute": True, "cote": "BREL N"})
        self.cur.execute("INSERT INTO fermetures_exceptionnelles (site_id, date_debut, date_fin, motif) VALUES (1,%s,%s,'BREL inventaire')",
                         (date.today() + timedelta(days=30), date.today() + timedelta(days=31)))
        evenement = self._post("/api/action-culturelle/evenements", json={
            "titre": "BREL Rencontre", "date_debut": (date.today() + timedelta(days=20)).isoformat() + "T18:00:00", "lieu": "BREL salle", "statut": "publie"})["id"]
        for type_doc, url, attendu in (("nouveautes", "/api/documents-gestion/nouveautes", "BREL Nouveau titre"),
                                       ("fermetures", "/api/documents-gestion/fermetures", "BREL inventaire"),
                                       ("invitation", f"/api/documents-gestion/invitations/{evenement}", "BREL Rencontre")):
            self._modele(type_doc)
            self.assertTrue(self._get(url, params={"format": "pdf"}).content.startswith(b"%PDF"))
            self._controle_docx(self._get(url, params={"format": "docx"}).content, [attendu, "BREL en-tête réglé", "BREL pied réglé"])
            self._controle_odt(self._get(url, params={"format": "odt"}).content, [attendu, "BREL en-tête réglé", "BREL pied réglé"])

    def test_lettres_de_rappel_au_modele(self):
        self._modele("rappel")
        ids = []
        for i in range(2):
            self.cur.execute("INSERT INTO notification_courriers (type, niveau, site_id, destinataire_nom, adresse, code_postal, ville, corps) "
                             "VALUES ('retard',1,NULL,%s,'1 rue du Banc','07200','Banc',%s)", (f"BREL Lecteur {i}", f"BREL corps de la lettre {i}\nDeuxième ligne"))
            ids.append(self.cur.lastrowid)
        url = "/api/admin/notifications/courriers/planche"
        self.assertTrue(self._post(url, json={"ids": ids, "marquer": False}).content.startswith(b"%PDF"))
        contenu = self._post(url, json={"ids": ids, "marquer": False, "format": "docx"}).content
        self._controle_docx(contenu, ["BREL corps de la lettre 1", "BREL Lecteur 0", 'w:type="page"'])
        self._controle_odt(self._post(url, json={"ids": ids, "marquer": False, "format": "odt"}).content, ["BREL corps de la lettre 1", "Saut"])
        self.assertEqual(self.client.post(url, headers=ENTETE, json={"ids": ids, "format": "rtf"}).status_code, 400)

    def test_statistiques_avec_graphique(self):
        self._modele("statistiques")
        corps = {"mesure": "prets", "dimensions": ["annee"]}
        for fmt in ("docx", "odt", "pdf"):
            r = self._post(f"/api/stats/query/{fmt}", json=corps)
            self.assertGreater(len(r.content), 500)
        z = zipfile.ZipFile(io.BytesIO(self._post("/api/stats/query/docx", json=corps).content))
        self.assertGreaterEqual(sum(n.startswith("word/media/") for n in z.namelist()), 1)

    def test_export_tabulaire_en_traitement_de_texte(self):
        for fmt in ("docx", "odt"):
            r = self._post("/api/export/usagers", json={"fields": ["nom", "prenom"], "format": fmt, "filters": {}})
            self.assertTrue(zipfile.ZipFile(io.BytesIO(r.content)).namelist())

    def test_droits_et_valeurs_du_modele(self):
        agent = {"Authorization": "Bearer " + create_token({"sub": "2", "login": "brel", "role": "user", "permissions": {"circulation": True}})}
        corps = {"type_document": "rappel", "police": "times", "taille": 12, "couleur": "#000000", "entete": "BREL", "pied": "", "colonnes": [], "tri": "titre"}
        self.assertEqual(self.client.put("/api/acquisitions/modeles", headers=agent, json=corps).status_code, 403)
        self.assertEqual(self.client.post("/api/acquisitions/modeles/logo", headers=agent, params={"type_document": "rappel"},
                                          files={"fichier": ("l.png", PNG, "image/png")}).status_code, 403)
        self.assertEqual(self.client.put("/api/acquisitions/modeles", headers=ENTETE, json={**corps, "type_document": "inconnu"}).status_code, 400)
        self.assertEqual(self.client.put("/api/acquisitions/modeles", headers=ENTETE, json={**corps, "police": "comic"}).status_code, 400)


class PretHorsSite(Base):
    """Ligne 245 : statut réglable d'un prêt hors site, `pretee` intact pour tout le reste."""

    def test_statut_deduit_du_pret_et_efface_au_retour(self):
        site_a, site_b = self._deux_sites()
        notice = self._notice("BREL Hors site")
        code = f"BREL{self.graine}H"
        ex = self._post(f"/api/exemplaires/notice/{notice}", json={"code_barres": code, "statut": "disponible", "site_id": site_a, "pret_possible": True})["id"]
        lecteur = self._lecteur("H")
        pret = self._post("/api/circulation/pret", json={"code_barres": code, "usager_id": lecteur, "site_pret_id": site_b})
        self.assertEqual(pret["statut_exemplaire"], "pretee_hors_site")
        self.assertTrue(pret["alertes"]["hors_site"])
        # La colonne reste celle que lisent les quotas, le SIP2 et les statistiques.
        self.assertEqual(self._un("SELECT statut FROM exemplaires WHERE id=%s", ex)[0], "pretee")
        fiche = self._get(f"/api/exemplaires/{ex}").json()
        self.assertEqual(fiche["statut_affiche"], "pretee_hors_site")
        self.assertTrue(fiche["pret_hors_site"])
        liste = self._get(f"/api/exemplaires/notice/{notice}").json()
        self.assertEqual(liste[0]["statut_affiche"], "pretee_hors_site")

        # L'établissement peut désigner un autre statut, ou aucun.
        self._regler("statut_pret_hors_site", "")
        self.assertEqual(self._get(f"/api/exemplaires/{ex}").json()["statut_affiche"], "pretee")
        self.assertEqual(self.client.put("/api/catalogue/reglages", headers=ENTETE, json={"reglages": {"statut_pret_hors_site": "inconnu_brel"}}).status_code, 400)
        self._regler("statut_pret_hors_site", "pretee_hors_site")

        # Le retour dans sa bibliothèque efface le statut, et le document redevient disponible.
        self._post("/api/circulation/retour", json={"code_barres": code, "site_retour_id": site_a})
        fiche = self._get(f"/api/exemplaires/{ex}").json()
        self.assertEqual((fiche["statut"], fiche["statut_affiche"]), ("disponible", "disponible"))
        self.assertNotIn("pret_hors_site", fiche)

    def test_le_dernier_emprunteur_ne_sort_pas_sans_compte(self):
        notice = self._notice("BREL Emprunteur protégé")
        ex = self._post(f"/api/exemplaires/notice/{notice}", json={"code_barres": f"BREL{self.graine}Z", "statut": "disponible", "site_id": 1})["id"]
        public = TestClient(app)
        self.assertEqual(public.get(f"/api/exemplaires/notice/{notice}").status_code, 401)
        self.assertEqual(public.get(f"/api/exemplaires/{ex}").status_code, 401)

    def test_pret_dans_sa_bibliotheque_reste_pretee(self):
        site_a, _ = self._deux_sites()
        notice = self._notice("BREL Sur place")
        code = f"BREL{self.graine}S"
        self._post(f"/api/exemplaires/notice/{notice}", json={"code_barres": code, "statut": "disponible", "site_id": site_a, "pret_possible": True})
        pret = self._post("/api/circulation/pret", json={"code_barres": code, "usager_id": self._lecteur("S"), "site_pret_id": site_a})
        self.assertEqual(pret["statut_exemplaire"], "pretee")

    def test_retour_hors_site_passe_en_transit(self):
        site_a, site_b = self._deux_sites()
        notice = self._notice("BREL Rendu ailleurs")
        code = f"BREL{self.graine}T"
        ex = self._post(f"/api/exemplaires/notice/{notice}", json={"code_barres": code, "statut": "disponible", "site_id": site_a, "pret_possible": True})["id"]
        self._post("/api/circulation/pret", json={"code_barres": code, "usager_id": self._lecteur("T"), "site_pret_id": site_a})
        retour = self._post("/api/circulation/retour", json={"code_barres": code, "site_retour_id": site_b})
        self.assertTrue(retour.get("transit"))
        self.assertEqual(self._un("SELECT statut FROM exemplaires WHERE id=%s", ex)[0], "en_transit")
        self.cur.execute("DELETE FROM transits WHERE exemplaire_id=%s", (ex,))


class FiltrageDerivation(unittest.TestCase):
    """Ligne 127 : l'établissement écarte des zones par source."""

    def test_zones_ecartees(self):
        from routers.z3950 import filtrer_zones, _zones_ecartees
        zones = [{"code": c} for c in ("200", "610", "995", "901")]
        self.assertEqual([z["code"] for z in filtrer_zones(zones, "610,9xx")], ["200"])
        self.assertEqual(len(filtrer_zones(zones, None)), 4)
        self.assertEqual(_zones_ecartees(" 610 ; 9XX "), "610,9xx")
        self.assertIsNone(_zones_ecartees(""))
        with self.assertRaises(Exception):
            _zones_ecartees("6;")


class ReservationExemplairePrecis(Base):
    """Ligne 281 : la réservation d'un exemplaire n'est servie que par cet exemplaire."""

    def test_autre_exemplaire_ne_la_sert_pas(self):
        notice = self._notice("BREL Exemplaire précis")
        code_a, code_b = f"BREL{self.graine}PA", f"BREL{self.graine}PB"
        site = {"statut": "disponible", "site_id": 1, "pret_possible": True, "reservable": True}
        self._post(f"/api/exemplaires/notice/{notice}", json={"code_barres": code_a, **site})
        vise = self._post(f"/api/exemplaires/notice/{notice}", json={"code_barres": code_b, **site})["id"]
        emprunteur, demandeur = self._lecteur("PE"), self._lecteur("PD")
        for code in (code_a, code_b):
            self._post("/api/circulation/pret", json={"code_barres": code, "usager_id": emprunteur, "site_pret_id": 1})
        resa = self._post("/api/reservations", json={"notice_id": notice, "usager_id": demandeur, "site_id": 1, "exemplaire_id": vise})
        self.assertEqual((resa["exemplaire_demande_id"], resa["exemplaire_demande_code"]), (vise, code_b))
        # L'autre exemplaire rentre : il ne sert pas la réservation.
        self._post("/api/circulation/retour", json={"code_barres": code_a, "site_retour_id": 1})
        self.assertEqual(self._un("SELECT statut FROM reservations WHERE id=%s", resa["id"])[0], "en_attente")
        # L'exemplaire demandé rentre : la réservation devient disponible, sur lui.
        self._post("/api/circulation/retour", json={"code_barres": code_b, "site_retour_id": 1})
        self.assertEqual(self._un("SELECT statut, exemplaire_id FROM reservations WHERE id=%s", resa["id"]), ("disponible", vise))
        self.cur.execute("DELETE FROM reservations WHERE id=%s", (resa["id"],))
        self.cur.execute("UPDATE exemplaires SET statut='disponible' WHERE id=%s", (vise,))


class InscriptionAnimation(Base):
    """Ligne 266 : inscription depuis la fiche du lecteur et depuis l'agenda public."""

    def _evenement(self, titre, **k):
        corps = {"titre": titre, "date_debut": (date.today() + timedelta(days=15)).isoformat() + "T15:00:00",
                 "statut": "publie", "publier_site": True, "inscription_active": True, "capacite": 2, **k}
        return self._post("/api/action-culturelle/evenements", json=corps)["id"]

    def test_fiche_lecteur_puis_liste_d_attente(self):
        evenement = self._evenement(f"BREL Atelier {self.graine}", capacite=1)
        lecteur = self._lecteur("A")
        vu = self._get(f"/api/usagers/{lecteur}/animations").json()
        self.assertIn(evenement, [e["id"] for e in vu["a_venir"]])
        self._post(f"/api/action-culturelle/evenements/{evenement}/inscriptions", json={"usager_id": lecteur, "nom": "BREL A", "email": "", "nb_places": 1})
        vu = self._get(f"/api/usagers/{lecteur}/animations").json()
        self.assertIn(evenement, [i["evenement_id"] for i in vu["inscriptions"]])
        second = self._lecteur("B")
        r = self._post(f"/api/action-culturelle/evenements/{evenement}/inscriptions", json={"usager_id": second, "nom": "BREL B", "email": "", "nb_places": 1})
        self.assertEqual(r["statut"], "liste_attente")

    def test_agenda_public_sans_compte(self):
        evenement = self._evenement(f"BREL Public {self.graine}")
        public = TestClient(app)
        fiche = public.get(f"/api/public/agenda/{evenement}")
        self.assertEqual(fiche.status_code, 200, fiche.text)
        r = public.post(f"/api/public/agenda/{evenement}/inscription", json={"nom": "BREL Visiteur", "email": "brel.visiteur@example.invalid", "nb_places": 1})
        self.assertLess(r.status_code, 300, r.text)
        self.assertEqual(self._un("SELECT COUNT(*) FROM ac_inscriptions WHERE evenement_id=%s AND nom='BREL Visiteur'", evenement)[0], 1)


if __name__ == "__main__":
    unittest.main()
