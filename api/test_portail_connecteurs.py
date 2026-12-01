"""Recherche fédérée et connecteurs de ressources numériques, version allégée, données des widgets.

Aucun fournisseur réel n'est appelé : les réponses sont simulées au niveau du client HTTP.
Le banc préfixe ses lignes BANCCONN et les retire.
Usage : python -m unittest test_portail_connecteurs
"""
import hashlib
import hmac
import io
import unittest
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from auth import create_token
from db import pool
from main import app
from routers.opac import _create_patron_token
from routers import connecteurs_numeriques_router as connecteurs
from services import pnb_service, rate_limit, sortie_http

ADMIN = {"Authorization": "Bearer " + create_token({"sub": "1", "login": "bancconn", "role": "admin_general", "permissions": {}})}
SANS_DROIT = {"Authorization": "Bearer " + create_token({"sub": "1", "login": "bancconn", "role": "user", "permissions": {"catalogage": True}})}
A = "/api/admin/portail/connecteurs"
OPDS = """<feed xmlns="http://www.w3.org/2005/Atom" xmlns:dc="http://purl.org/dc/elements/1.1/">
<entry><title>BANCCONN Livre opds</title><author><name>Auteur Opds</name></author><id>urn:1</id>
<link rel="http://opds-spec.org/acquisition" href="https://opds.exemple.invalid/1.epub"/>
<link rel="http://opds-spec.org/image" href="https://opds.exemple.invalid/1.jpg"/>
<category term="polar" label="Roman policier"/></entry></feed>"""
SRU = """<searchRetrieveResponse xmlns="http://www.loc.gov/zing/srw/"><records><record><recordData>
<dc xmlns="http://purl.org/dc/elements/1.1/"><title>BANCCONN Livre sru</title><creator>Auteur Sru</creator>
<identifier>https://sru.exemple.invalid/1</identifier><subject>Histoire</subject></dc></recordData></record></records></searchRetrieveResponse>"""


LIRE = "routers.connecteurs_numeriques_router.sortie_http.lire"


def reponse(texte):
    return texte


class Connecteurs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.conn = pool.get_connection()
        cls.conn._cnx.autocommit = True
        cur = cls.conn.cursor()
        cur.execute("INSERT INTO usagers (numero, nom, actif) VALUES ('BANCCONN1','BANCCONN',1)")
        cls.usager = cur.lastrowid
        cls.jeton = {"Authorization": "Bearer " + _create_patron_token(cls.usager, "BANCCONN1", "BANCCONN", "Lea")}

    @classmethod
    def tearDownClass(cls):
        cur = cls.conn.cursor()
        cur.execute("DELETE FROM connecteurs_numeriques WHERE nom LIKE 'BANCCONN%'")
        cur.execute("DELETE FROM usagers WHERE id=%s", (cls.usager,))
        cls.conn.close()

    def setUp(self):
        rate_limit._buckets.clear()
        self.conn.cursor().execute("DELETE FROM connecteurs_numeriques WHERE nom LIKE 'BANCCONN%'")

    def _creer(self, **champs):
        corps = {"nom": "BANCCONN json", "protocole": "json", "url_recherche": "https://json.exemple.invalid/s?q={q}&n={max}&k={cle}",
                 "correspondance": '{"resultats":"data.items","titre":"title","auteur":"by.name","url":"link","genre":"genre"}',
                 "logo_url": "/uploads/logo.png", "actif": True, **champs}
        cree = self.client.post(A, headers=ADMIN, json=corps)
        self.assertEqual(cree.status_code, 201, cree.text)
        return cree.json()["id"]

    def test_1_refus_de_configuration(self):
        base = {"nom": "BANCCONN x", "url_recherche": "https://a.invalid/?q={q}"}
        self.assertEqual(self.client.post(A, headers=SANS_DROIT, json=base).status_code, 403)
        self.assertEqual(self.client.post(A, json=base).status_code, 401)
        for piege in ({"url_recherche": "file:///etc/passwd?{q}"}, {"url_recherche": "https://a.invalid/"},
                      {"url_recherche": "http://a.invalid/?q={q}"}, {"url_recherche": "https://127.0.0.1/?q={q}"},
                      {"url_recherche": "https://10.0.0.8/?q={q}"}, {"url_recherche": "https://169.254.169.254/?q={q}"},
                      {"url_recherche": "https://[::1]/?q={q}"}, {"url_recherche": "https://[::ffff:192.168.0.1]/?q={q}"},
                      {"url_recherche": "https://localhost/?q={q}"}, {"url_recherche": "https://db/?q={q}"},
                      {"protocole": "inconnu"}, {"mode_authentification": "x"}, {"correspondance": "pas du json"}):
            self.assertEqual(self.client.post(A, headers=ADMIN, json={**base, **piege}).status_code, 400, piege)

    def test_2_trois_protocoles_et_logo_dans_les_resultats(self):
        self._creer(cle_acces="BANCCONN-cle")
        self._creer(nom="BANCCONN opds", protocole="opds", url_recherche="https://opds.exemple.invalid/s?q={q}", correspondance=None)
        self._creer(nom="BANCCONN sru", protocole="sru", url_recherche="https://sru.exemple.invalid/s?query={q}", correspondance=None)
        donnees = '{"data":{"items":[{"title":"BANCCONN Livre json","by":{"name":"Auteur Json"},"link":"https://json.exemple.invalid/1","genre":"Roman policier"},' \
                  '{"title":"BANCCONN piege","link":"javascript:alert(1)"},{"link":"https://sans-titre.invalid"}]}}'
        def repond(adresse, **_):
            return reponse(OPDS if "opds" in adresse else SRU if "sru" in adresse else donnees)
        with patch(LIRE, side_effect=repond) as appel:
            lu = self.client.get("/api/public/ressources-numeriques/recherche", params={"q": "été & co"}).json()
        titres = {r["titre"]: r for r in lu["resultats"] if str(r["connecteur"]).startswith("BANCCONN")}
        self.assertEqual(set(titres), {"BANCCONN Livre json", "BANCCONN Livre opds", "BANCCONN Livre sru"})
        self.assertEqual(titres["BANCCONN Livre json"]["auteur"], "Auteur Json")
        self.assertEqual(titres["BANCCONN Livre json"]["logo_url"], "/uploads/logo.png")
        self.assertEqual(titres["BANCCONN Livre opds"]["url"], "https://opds.exemple.invalid/1.epub")
        self.assertEqual(titres["BANCCONN Livre opds"]["genre"], "Roman policier")
        self.assertEqual(titres["BANCCONN Livre sru"]["url"], "https://sru.exemple.invalid/1")
        adresses = " ".join(c.args[0] for c in appel.call_args_list)
        self.assertIn("q=%C3%A9t%C3%A9%20%26%20co", adresses, "la requête reste encodée")
        self.assertIn("k=BANCCONN-cle", adresses)
        self.assertNotIn("BANCCONN-cle", str(lu), "la clé ne revient jamais au navigateur")
        with patch(LIRE, side_effect=repond):
            genre = self.client.get("/api/public/ressources-numeriques/recherche", params={"q": "abc", "genre": "policier"}).json()
        self.assertEqual({r["titre"] for r in genre["resultats"] if str(r["connecteur"]).startswith("BANCCONN")},
                         {"BANCCONN Livre json", "BANCCONN Livre opds"})

    def test_3_un_fournisseur_muet_n_empeche_pas_les_autres(self):
        self._creer(nom="BANCCONN panne", url_recherche="https://panne.exemple.invalid/?q={q}")
        self._creer(nom="BANCCONN opds", protocole="opds", url_recherche="https://opds.exemple.invalid/s?q={q}", correspondance=None)
        def repond(adresse, **_):
            if "panne" in adresse:
                raise TimeoutError("muet")
            return reponse(OPDS)
        with patch(LIRE, side_effect=repond):
            lu = self.client.get("/api/public/ressources-numeriques/recherche", params={"q": "abc"}).json()
        self.assertIn("BANCCONN panne", lu["en_echec"])
        self.assertIn("BANCCONN Livre opds", [r["titre"] for r in lu["resultats"]])

    def test_4_acces_sans_reidentification(self):
        signe = self._creer(nom="BANCCONN signé", mode_authentification="url_signee", secret_partage="BANCCONN-secret",
                            url_acces_modele="https://res.exemple.invalid/sso?carte={carte}&t={horodatage}&s={signature}&c={cible}")
        adresse = f"/api/public/ressources-numeriques/{signe}/acces"
        self.assertEqual(self.client.get(adresse, params={"cible": "https://res.exemple.invalid/l"}).status_code, 401)
        self.assertEqual(self.client.get(adresse, headers=self.jeton, params={"cible": "javascript:alert(1)"}).status_code, 400)
        lu = self.client.get(adresse, headers=self.jeton, params={"cible": "https://res.exemple.invalid/l"}).json()
        self.assertIn("carte=BANCCONN1", lu["url"])
        horodatage = lu["url"].split("&t=")[1].split("&")[0]
        attendu = hmac.new(b"BANCCONN-secret", f"BANCCONN1|{horodatage}".encode(), hashlib.sha256).hexdigest()
        self.assertIn(f"s={attendu}", lu["url"])
        self.assertIn("c=https%3A%2F%2Fres.exemple.invalid%2Fl", lu["url"])
        sans = self._creer(nom="BANCCONN libre")
        self.assertEqual(self.client.get(f"/api/public/ressources-numeriques/{sans}/acces", headers=self.jeton,
                                         params={"cible": "https://libre.invalid/1"}).json()["url"], "https://libre.invalid/1")

    def test_5_secrets_masques_et_conserves(self):
        cid = self._creer(secret_partage="BANCCONN-secret", cle_acces="BANCCONN-cle")
        cur = self.conn.cursor()
        cur.execute("SELECT secret_partage, cle_acces FROM connecteurs_numeriques WHERE id=%s", (cid,))
        en_base = cur.fetchone()
        self.assertNotIn("BANCCONN", en_base[0] + en_base[1], "chiffrés en base")
        vue = self.client.get(A, headers=ADMIN)
        self.assertNotIn("BANCCONN-secret", vue.text)
        ligne = next(c for c in vue.json() if c["id"] == cid)
        self.assertEqual(ligne["secret_partage"], "••••••")
        # Réenregistrer le formulaire avec le masque ne détruit pas le secret.
        corps = {k: ligne[k] for k in ("nom", "protocole", "url_recherche", "secret_partage", "cle_acces", "correspondance")}
        self.assertEqual(self.client.put(f"{A}/{cid}", headers=ADMIN, json=corps).status_code, 200)
        cur.execute("SELECT secret_partage FROM connecteurs_numeriques WHERE id=%s", (cid,))
        self.assertEqual(cur.fetchone()[0], en_base[0])
        publics = self.client.get("/api/public/ressources-numeriques/connecteurs").text
        self.assertNotIn("url_recherche", publics)
        self.assertNotIn("secret_partage", publics)

    def test_6_essai_a_l_ecran(self):
        cid = self._creer(nom="BANCCONN opds", protocole="opds", url_recherche="https://opds.exemple.invalid/s?q={q}", correspondance=None)
        with patch(LIRE, return_value=reponse(OPDS)):
            bilan = self.client.post(f"{A}/{cid}/essai", headers=ADMIN, params={"q": "abc"}).json()
        self.assertEqual(bilan["nombre"], 1)
        with patch(LIRE, return_value=reponse("<pas-du-xml")):
            self.assertFalse(self.client.post(f"{A}/{cid}/essai", headers=ADMIN).json()["ok"])

    def test_60_xml_hostile_refuse(self):
        bombe = """<?xml version="1.0"?><!DOCTYPE lol [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;&a;&a;&a;&a;">]>
<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>&b;</title></entry></feed>"""
        externe = """<!DOCTYPE f [<!ENTITY x SYSTEM "file:///etc/passwd">]><feed xmlns="http://www.w3.org/2005/Atom"><entry><title>&x;</title></entry></feed>"""
        for flux in (bombe, externe):
            with self.assertRaises(Exception):
                connecteurs._analyser_opds(flux)
            with self.assertRaises(Exception):
                connecteurs._analyser_sru(flux)
        self._creer(nom="BANCCONN bombe", protocole="opds", url_recherche="https://opds.exemple.invalid/s?q={q}", correspondance=None)
        with patch(LIRE, return_value=bombe):
            lu = self.client.get("/api/public/ressources-numeriques/recherche", params={"q": "abc"}).json()
        self.assertIn("BANCCONN bombe", lu["en_echec"])
        self.assertNotIn("aaaaaaaaaa", str(lu))

    def test_61_sortie_vers_une_adresse_interne_refusee(self):
        for url in ("http://exemple.invalid/", "https://127.0.0.1/", "https://10.1.2.3/", "https://192.168.1.1/",
                    "https://169.254.169.254/latest", "https://[::1]/", "https://[fd00::1]/", "https://[::ffff:10.0.0.1]/",
                    "https://localhost/", "https://db/", "ftp://exemple.invalid/"):
            with patch("services.sortie_http._flux") as flux:
                with self.assertRaises(sortie_http.AdresseRefusee, msg=url):
                    sortie_http.lire(url)
                flux.assert_not_called()
        # Un nom public qui résout aussi vers une adresse privée est refusé en entier.
        melange = [(2, 1, 6, "", ("93.184.216.34", 443)), (2, 1, 6, "", ("10.0.0.5", 443))]
        with patch("services.sortie_http.socket.getaddrinfo", return_value=melange):
            with self.assertRaises(sortie_http.AdresseRefusee):
                sortie_http.verifier_adresse("https://rebond.exemple.invalid/")

    def test_62_taille_delai_et_connexion_a_l_adresse_controlee(self):
        publique = [(2, 1, 6, "", ("93.184.216.34", 443))]
        def flux(morceaux):
            reponse_http = MagicMock(encoding="utf-8")
            reponse_http.iter_bytes.return_value = iter(morceaux)
            contexte = MagicMock()
            contexte.__enter__.return_value = reponse_http
            contexte.__exit__.return_value = False
            return contexte
        with patch("services.sortie_http.socket.getaddrinfo", return_value=publique):
            with patch("services.sortie_http._flux", return_value=flux([b"abc"])) as appel:
                self.assertEqual(sortie_http.lire("https://res.exemple.invalid/s?q=a", delai=99), "abc")
            self.assertEqual(appel.call_args[0][1], "https://93.184.216.34/s?q=a", "la connexion part vers l'adresse contrôlée")
            self.assertEqual(appel.call_args.kwargs["headers"]["Host"], "res.exemple.invalid")
            self.assertEqual(appel.call_args.kwargs["extensions"]["sni_hostname"], "res.exemple.invalid")
            self.assertFalse(appel.call_args.kwargs["follow_redirects"], "une redirection ramènerait au réseau interne")
            self.assertEqual(appel.call_args.kwargs["timeout"], sortie_http.DELAI_MAX_SECONDES)
            with patch("services.sortie_http._flux", return_value=flux([b"x" * 4000000, b"x" * 4000000])):
                with self.assertRaisesRegex(ValueError, "volumineux"):
                    sortie_http.lire("https://res.exemple.invalid/")
            with patch("services.sortie_http._flux", return_value=flux([b"x"])), \
                    patch("services.sortie_http.time.monotonic", side_effect=[0, 1000]):
                with self.assertRaises(TimeoutError):
                    sortie_http.lire("https://res.exemple.invalid/")

    def test_7_genre_du_pret_numerique(self):
        onix = """<ONIXMessage xmlns="http://www.editeur.org/onix/3.0/reference"><Product>
<ProductIdentifier><ProductIDType>03</ProductIDType><IDValue>9782000000000</IDValue></ProductIdentifier>
<DescriptiveDetail><TitleDetail><TitleElement><TitleText>BANCCONN</TitleText></TitleElement></TitleDetail>
<Subject><SubjectHeadingText>Roman policier</SubjectHeadingText></Subject><Subject><SubjectCode>FF</SubjectCode></Subject>
</DescriptiveDetail></Product></ONIXMessage>"""
        self.assertEqual(pnb_service.parse_onix(onix)[0]["genres"], ["Roman policier", "FF"])

    def test_8_version_allegee_sans_script_ni_image(self):
        for chemin in ("", "/catalogue?q=a", "/agenda", "/bibliotheques"):
            page = self.client.get(f"/api/public/allege{chemin}")
            self.assertEqual(page.status_code, 200, chemin)
            self.assertNotIn("<script", page.text)
            self.assertNotIn("<img", page.text)
            self.assertLess(len(page.content), 30000, f"{chemin} n'est pas léger")
        piege = self.client.get("/api/public/allege/catalogue", params={"q": '"><script>alert(1)</script>'})
        self.assertNotIn("<script>alert", piege.text)
        cur = self.conn.cursor()
        cur.execute("SELECT id FROM notices WHERE statut='valide' LIMIT 1")
        ligne = cur.fetchone()
        if ligne:
            self.assertEqual(self.client.get(f"/api/public/allege/notice/{ligne[0]}").status_code, 200)
        self.assertEqual(self.client.get("/api/public/allege/notice/999999999").status_code, 404)
        cur.execute("UPDATE parametres_globaux SET valeur='0' WHERE cle='version_allegee_active'")
        self.assertEqual(self.client.get("/api/public/allege").status_code, 404)
        cur.execute("UPDATE parametres_globaux SET valeur='1' WHERE cle='version_allegee_active'")

    def test_9_donnees_des_widgets_en_format_bureautique(self):
        cur = self.conn.cursor()
        cur.execute("INSERT INTO sites (code, nom, actif) VALUES ('BANCCONN','=BANCCONN site',1)")
        site = cur.lastrowid
        try:
            csv = self.client.get("/api/public/widgets/bibliotheques/export")
            self.assertEqual(csv.status_code, 200, csv.text)
            self.assertIn("'=BANCCONN site", csv.text, "formule neutralisée")
            classeur = self.client.get("/api/public/widgets/bibliotheques/export", params={"format": "xlsx"})
            feuille = load_workbook(io.BytesIO(classeur.content)).active
            self.assertIn("'=BANCCONN site", [c.value for c in feuille["A"]])
        finally:
            cur.execute("DELETE FROM sites_portail WHERE site_id=%s", (site,))
            cur.execute("DELETE FROM sites WHERE id=%s", (site,))
        for nom in ("agenda", "nouveautes", "articles"):
            self.assertEqual(self.client.get(f"/api/public/widgets/{nom}/export").status_code, 200, nom)
        self.assertEqual(self.client.get("/api/public/widgets/youtube/export").status_code, 404)
        self.assertEqual(self.client.get("/api/public/widgets/agenda/export", params={"format": "exe"}).status_code, 422)


if __name__ == "__main__":
    unittest.main()
