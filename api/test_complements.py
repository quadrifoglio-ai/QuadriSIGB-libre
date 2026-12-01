"""Compléments : médias de notice, modèle d'exemplaire de la grille, journal, feuille de route, reprise par exports.

Le banc crée ses propres lignes, préfixées BANCPLUS, et les retire à la fin. Les sources tierces et les
exports de reprise sont simulés : aucun service réel ni export réel n'y passe.
Usage : python -m unittest test_complements
"""
import csv
import io
import json
import os
import re
import unittest
from unittest import mock

import httpx
from fastapi.testclient import TestClient

from auth import create_token
from db import pool
from main import app
from services import sortie_http

ADMIN = {"Authorization": "Bearer " + create_token({"sub": "1", "login": "banc", "role": "admin_general", "permissions": {}})}
CATALOGUE = {"Authorization": "Bearer " + create_token({"sub": "1", "login": "banc", "role": "user", "permissions": {"catalogage": True}})}
LECTEUR_SANS_DROIT = {"Authorization": "Bearer " + create_token({"sub": "1", "login": "banc", "role": "user", "permissions": {"circulation": True}})}
DEPOT = os.getenv("QUADRI_MIGRATION_DIR", "/quadri-migration")


def _un(conn, requete, *params):
    cur = conn.cursor()
    cur.execute(requete, params)
    ligne = cur.fetchone()
    cur.close()
    return ligne


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.conn = pool.get_connection()
        cls.conn._cnx.autocommit = True

    @classmethod
    def tearDownClass(cls):
        cls.conn.close()


class Medias(Base):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cur = cls.conn.cursor()
        cur.execute("INSERT INTO notices (statut) VALUES ('valide')")
        cls.notice = cur.lastrowid
        cur.execute("INSERT INTO zones (notice_id, code) VALUES (%s,'010')", (cls.notice,))
        cur.execute("INSERT INTO sous_zones (zone_id, code, valeur) VALUES (%s,'a','978-2-07-036024-5')", (cur.lastrowid,))
        cur.execute("INSERT INTO notices (statut) VALUES ('en_cours')")
        cls.brouillon = cur.lastrowid
        cur.close()

    @classmethod
    def tearDownClass(cls):
        cur = cls.conn.cursor()
        cur.execute("DELETE FROM notice_medias WHERE notice_id IN (%s,%s)", (cls.notice, cls.brouillon))
        cur.execute("DELETE FROM notice_media_sources WHERE libelle LIKE 'BANCPLUS%'")
        cur.execute("DELETE sz FROM sous_zones sz JOIN zones z ON z.id=sz.zone_id WHERE z.notice_id=%s", (cls.notice,))
        cur.execute("DELETE FROM zones WHERE notice_id=%s", (cls.notice,))
        cur.execute("DELETE FROM notices WHERE id IN (%s,%s)", (cls.notice, cls.brouillon))
        cur.close()
        super().tearDownClass()

    def setUp(self):
        cur = self.conn.cursor()
        cur.execute("DELETE FROM notice_medias WHERE notice_id=%s", (self.notice,))
        cur.execute("DELETE FROM notice_media_sources WHERE libelle LIKE 'BANCPLUS%'")
        cur.close()

    def ajouter(self, **champs):
        corps = {"nature": "bande_annonce", "url": "https://www.youtube.com/watch?v=abcdefghijk", "titre": "BANCPLUS", **champs}
        return self.client.post(f"/api/notices/{self.notice}/medias", headers=CATALOGUE, json=corps)

    def test_saisie_affichee_au_portail_selon_sa_forme(self):
        self.assertEqual(self.ajouter().status_code, 201)
        self.assertEqual(self.ajouter(url="https://exemple.invalid/extrait.mp4", nature="extrait").status_code, 201)
        self.assertEqual(self.ajouter(url="https://exemple.invalid/son.mp3", nature="extrait").status_code, 201)
        self.assertEqual(self.ajouter(url="https://exemple.invalid/fiche", nature="video").status_code, 201)
        publics = self.client.get(f"/api/public/notices/{self.notice}/medias")
        self.assertEqual(publics.status_code, 200)
        formes = [m["forme"] for m in publics.json()]
        self.assertEqual(formes, ["cadre", "video", "audio", "lien"])
        self.assertIn("youtube", publics.json()[0]["adresse"])
        self.assertEqual(publics.json()[0]["nature_libelle"], "Bande-annonce")

    def test_refus_de_saisie(self):
        for url in ("javascript:alert(1)", "file:///etc/passwd", "ftp://exemple.invalid/x", "pas une adresse"):
            self.assertEqual(self.ajouter(url=url).status_code, 422, url)
        self.assertEqual(self.ajouter(nature="BANCPLUS-inconnue").status_code, 422)
        self.assertEqual(self.ajouter().status_code, 201)
        self.assertEqual(self.ajouter().status_code, 409)
        self.assertEqual(self.client.post("/api/notices/99999999/medias", headers=CATALOGUE, json={"nature": "video", "url": "https://x.invalid/a"}).status_code, 404)

    def test_droit_de_catalogage(self):
        corps = {"nature": "video", "url": "https://exemple.invalid/a.mp4"}
        self.assertEqual(self.client.post(f"/api/notices/{self.notice}/medias", headers=LECTEUR_SANS_DROIT, json=corps).status_code, 403)
        self.assertEqual(self.client.post(f"/api/notices/{self.notice}/medias", json=corps).status_code, 401)
        self.assertEqual(self.client.get(f"/api/notices/{self.notice}/medias").status_code, 401)
        self.assertEqual(self.client.get("/api/admin/portail/medias-sources", headers=CATALOGUE).status_code, 403)

    def test_masque_retire_et_reglage_general(self):
        identifiant = self.ajouter().json()["id"]
        corps = {"nature": "bande_annonce", "url": "https://www.youtube.com/watch?v=abcdefghijk", "visible": False}
        self.assertEqual(self.client.put(f"/api/notices/{self.notice}/medias/{identifiant}", headers=CATALOGUE, json=corps).status_code, 200)
        self.assertEqual(self.client.get(f"/api/public/notices/{self.notice}/medias").json(), [])
        self.assertEqual(self.client.get(f"/api/notices/{self.notice}/medias", headers=CATALOGUE).json()[0]["visible"], False)
        corps["visible"] = True
        self.client.put(f"/api/notices/{self.notice}/medias/{identifiant}", headers=CATALOGUE, json=corps)
        cur = self.conn.cursor()
        cur.execute("UPDATE parametres_globaux SET valeur='0' WHERE cle='notice_medias_actif'")
        try:
            self.assertEqual(self.client.get(f"/api/public/notices/{self.notice}/medias").json(), [])
        finally:
            cur.execute("UPDATE parametres_globaux SET valeur='1' WHERE cle='notice_medias_actif'")
            cur.close()
        self.assertEqual(len(self.client.get(f"/api/public/notices/{self.notice}/medias").json()), 1)
        self.assertEqual(self.client.delete(f"/api/notices/{self.notice}/medias/{identifiant}", headers=CATALOGUE).status_code, 200)
        self.assertEqual(self.client.get(f"/api/public/notices/{self.notice}/medias").json(), [])

    def test_notice_non_publiee_fermee_au_portail(self):
        self.assertEqual(self.client.get(f"/api/public/notices/{self.brouillon}/medias").status_code, 404)

    def source(self, **champs):
        corps = {"libelle": "BANCPLUS source", "url_modele": "https://service.invalid/v?isbn={isbn}&cle={cle}", "cle_acces": "secret-fictif",
                 "chemin_liste": "data.videos", "champ_url": "lien", "champ_titre": "nom", "champ_nature": "genre", "nature_defaut": "video", **champs}
        return self.client.post("/api/admin/portail/medias-sources", headers=ADMIN, json=corps)

    def test_source_validee_et_cle_masquee(self):
        self.assertEqual(self.source(url_modele="http://service.invalid/{isbn}").status_code, 422)
        self.assertEqual(self.source(url_modele="https://service.invalid/fixe").status_code, 422)
        self.assertEqual(self.source(nature_defaut="BANCPLUS-inconnue").status_code, 422)
        identifiant = self.source().json()["id"]
        ligne = [s for s in self.client.get("/api/admin/portail/medias-sources", headers=ADMIN).json() if s["id"] == identifiant][0]
        self.assertEqual(ligne["cle_acces"], "********")
        self.assertNotIn(b"secret-fictif", json.dumps(ligne).encode())
        chiffree = _un(self.conn, "SELECT cle_acces FROM notice_media_sources WHERE id=%s", identifiant)[0]
        self.assertNotIn("secret-fictif", chiffree)
        # Le masque renvoyé par le formulaire garde la clé en place.
        modif = {k: v for k, v in ligne.items() if k != "id"}
        self.assertEqual(self.client.put(f"/api/admin/portail/medias-sources/{identifiant}", headers=ADMIN, json=modif).status_code, 200)
        self.assertEqual(_un(self.conn, "SELECT cle_acces FROM notice_media_sources WHERE id=%s", identifiant)[0], chiffree)

    def test_rapatriement_selon_la_correspondance_reglee(self):
        self.source()
        reponse = json.dumps({"data": {"videos": [
            {"lien": "https://www.dailymotion.com/video/x8abcd", "nom": "Bande-annonce fictive", "genre": "bande_annonce"},
            {"lien": "https://exemple.invalid/e.mp4", "nom": "Extrait", "genre": "BANCPLUS-inconnue"},
            {"lien": "javascript:alert(1)", "nom": "Refusé"},
            {"nom": "Sans adresse"},
        ]}})
        with mock.patch("services.sortie_http.lire", return_value=reponse) as appel:
            r = self.client.post(f"/api/notices/{self.notice}/medias/rapatrier", headers=CATALOGUE, json={})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["resultats"][0]["ajoutes"], 2)
        adresse = appel.call_args[0][0]
        self.assertIn("isbn=9782070360245", adresse)
        self.assertIn("cle=secret-fictif", adresse)
        lignes = self.client.get(f"/api/notices/{self.notice}/medias", headers=CATALOGUE).json()
        self.assertEqual([(m["nature"], m["source_libelle"]) for m in lignes], [("bande_annonce", "BANCPLUS source"), ("video", "BANCPLUS source")])
        with mock.patch("services.sortie_http.lire", return_value=reponse):
            again = self.client.post(f"/api/notices/{self.notice}/medias/rapatrier", headers=CATALOGUE, json={}).json()["resultats"][0]
        self.assertEqual((again["ajoutes"], again["connus"]), (0, 2))

    def test_source_muette_signalee_sans_erreur(self):
        self.source()
        with mock.patch("services.sortie_http.lire", side_effect=TimeoutError("Flux trop lent.")):
            r = self.client.post(f"/api/notices/{self.notice}/medias/rapatrier", headers=CATALOGUE, json={})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.json()["resultats"][0]["ok"])
        self.assertIn("délai", r.json()["resultats"][0]["erreur"])

    def test_adresse_changee_exige_de_ressaisir_la_cle(self):
        corps = {"libelle": "BANCPLUS clé", "url_modele": "https://source.example/v?isbn={isbn}", "cle_acces": "bancsecret",
                 "champ_url": "url", "nature_defaut": "video"}
        r = self.client.post("/api/admin/portail/medias-sources", headers=ADMIN, json=corps)
        self.assertEqual(r.status_code, 201, r.text)
        from routers.notice_medias_router import MASQUE
        adresse = f"/api/admin/portail/medias-sources/{r.json()['id']}"
        volee = {**corps, "url_modele": "https://autre.example/v?isbn={isbn}", "cle_acces": MASQUE}
        self.assertEqual(self.client.put(adresse, headers=ADMIN, json=volee).status_code, 422)
        self.assertEqual(self.client.put(adresse, headers=ADMIN, json={**corps, "cle_acces": MASQUE}).status_code, 200)
        self.assertEqual(self.client.put(adresse, headers=ADMIN, json={**volee, "cle_acces": "neuve"}).status_code, 200)

    def test_une_erreur_de_source_ne_rend_jamais_la_cle(self):
        """Le texte de l'exception cite l'adresse, clé comprise : ni l'écran ni le journal ne la montrent."""
        self.source(cle_acces="cle secrete/fictive")
        adresse = "https://service.invalid/v?isbn=9782070360245&cle=cle%20secrete%2Ffictive"
        requete = httpx.Request("GET", adresse)
        cas = (
            (httpx.HTTPStatusError(f"Client error '403' for url '{adresse}'", request=requete, response=httpx.Response(403, request=requete)), "code 403"),
            (httpx.ConnectTimeout(f"délai sur {adresse}"), "délai"),
            (TimeoutError(f"lent {adresse} cle secrete/fictive"), "délai"),
            (ValueError(f"illisible {adresse}"), "illisible"),
            (sortie_http.AdresseRefusee(f"refus {adresse}"), "refusée"),
            (RuntimeError(f"inconnue {adresse}"), "pas pu être interrogée"),
        )
        for erreur, attendu in cas:
            with mock.patch("services.sortie_http.lire", side_effect=erreur), self.assertLogs("notice_medias", "WARNING") as journal:
                r = self.client.post(f"/api/notices/{self.notice}/medias/rapatrier", headers=CATALOGUE, json={})
            self.assertEqual(r.status_code, 200, r.text)
            self.assertIn(attendu, r.json()["resultats"][0]["erreur"])
            for texte in (r.text, "\n".join(journal.output)):
                self.assertNotIn("secrete", texte)
                self.assertNotIn("cle=", texte)

    def test_reponse_illisible_message_fixe(self):
        self.source(cle_acces="cle-fictive-illisible")
        with mock.patch("services.sortie_http.lire", return_value="<html>pas du JSON cle-fictive-illisible</html>"):
            r = self.client.post(f"/api/notices/{self.notice}/medias/rapatrier", headers=CATALOGUE, json={})
        self.assertEqual(r.json()["resultats"][0]["erreur"], "La réponse de la source est illisible.")
        self.assertNotIn("cle-fictive-illisible", r.text)

    def test_la_cle_part_par_l_en_tete_quand_la_source_le_permet(self):
        self.assertEqual(self.source(cle_entete="X-Api-Key").status_code, 422, "{cle} et en-tête s'excluent")
        self.assertEqual(self.source(url_modele="https://service.invalid/v?isbn={isbn}", cle_entete="En tête: x").status_code, 422)
        self.assertEqual(self.source(url_modele="https://service.invalid/v?isbn={isbn}", cle_entete="X-Api-Key", cle_acces="cle-en-tete").status_code, 201)
        with mock.patch("services.sortie_http.lire", return_value="{}") as appel:
            self.client.post(f"/api/notices/{self.notice}/medias/rapatrier", headers=CATALOGUE, json={})
        self.assertNotIn("cle-en-tete", appel.call_args[0][0])
        self.assertEqual(appel.call_args.kwargs["entetes"], {"X-Api-Key": "cle-en-tete"})

    def test_sans_source_le_message_guide_l_agent(self):
        cur = self.conn.cursor()
        cur.execute("SELECT COUNT(*) FROM notice_media_sources WHERE actif=1")
        if cur.fetchone()[0]:
            cur.close()
            self.skipTest("une autre source active occupe la base partagée")
        cur.close()
        self.assertEqual(self.client.post(f"/api/notices/{self.notice}/medias/rapatrier", headers=CATALOGUE, json={}).status_code, 409)

    def test_liens_de_recherche_conserves(self):
        self.assertEqual(self.client.get(f"/api/public/notices/{self.notice}/liens-externes").status_code, 200)


class GrilleEtModele(Base):
    def test_le_modele_de_la_grille_par_defaut_est_servi_au_type_de_document(self):
        modele = self.client.post("/api/exemplaire-templates", headers=ADMIN, json={"nom": "BANCPLUS modèle", "cote": "BD", "section": "Jeunesse", "pret_possible": False})
        self.assertEqual(modele.status_code, 201, modele.text)
        modele_id = modele.json()["id"]
        type_doc = "BANCPLUS-type"
        grille = self.client.post("/api/grilles", headers=ADMIN, json={"nom": "BANCPLUS grille", "type_doc": type_doc, "is_default": True, "exemplaire_template_id": modele_id, "zones": []})
        try:
            self.assertEqual(grille.status_code, 201, grille.text)
            lue = self.client.get(f"/api/grilles/by_type/{type_doc}").json()
            self.assertEqual(lue["exemplaire_template_id"], modele_id)
            servi = [m for m in self.client.get("/api/exemplaire-templates", headers=CATALOGUE).json() if m["id"] == lue["exemplaire_template_id"]][0]
            self.assertEqual((servi["cote"], servi["section"], servi["pret_possible"]), ("BD", "Jeunesse", False))
            maj = self.client.put(f"/api/grilles/{grille.json()['id']}", headers=ADMIN, json={"nom": "BANCPLUS grille", "type_doc": type_doc, "is_default": True, "exemplaire_template_id": None, "zones": []})
            self.assertEqual(maj.status_code, 200)
            self.assertIsNone(self.client.get(f"/api/grilles/by_type/{type_doc}").json()["exemplaire_template_id"])
        finally:
            if grille.status_code == 201:
                self.client.delete(f"/api/grilles/{grille.json()['id']}", headers=ADMIN)
            self.client.delete(f"/api/exemplaire-templates/{modele_id}", headers=ADMIN)


class Journal(Base):
    def test_le_journal_vient_du_depot_et_suit_le_numero(self):
        from services.versions import VERSION_PRODUIT
        reponse = self.client.get("/api/exploitation/journal-versions", headers=LECTEUR_SANS_DROIT)
        self.assertEqual(reponse.status_code, 200)
        self.assertEqual(reponse.json()["version"], VERSION_PRODUIT)
        versions = reponse.json()["versions"]
        self.assertEqual(versions[0]["numero"], VERSION_PRODUIT, "le journal ouvre sur la version en service")
        self.assertTrue(all(v["changements"] for v in versions))
        self.assertEqual(self.client.get("/api/exploitation/journal-versions").status_code, 401)

    def test_le_journal_ne_nomme_ni_marche_ni_machine(self):
        texte = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "JOURNAL_DES_VERSIONS.md"), encoding="utf-8").read()
        self.assertIsNone(re.search(r"CCTP|vatanen|toivonen|\blot \d|march[ée] public", texte, re.I))


class FeuilleDeRoute(Base):
    def setUp(self):
        self.avant = self.client.get("/api/exploitation/feuille-de-route", headers=ADMIN).json()

    def tearDown(self):
        cur = self.conn.cursor()
        cur.execute("DELETE FROM feuille_route_entrees WHERE titre LIKE 'BANCPLUS%'")
        cur.close()
        self.client.put("/api/exploitation/feuille-de-route/reglages", headers=ADMIN, json={"etats": self.avant["etats"], "cadence": self.avant["cadence"]})

    def test_redaction_publication_et_lecture(self):
        cree = self.client.post("/api/exploitation/feuille-de-route/entrees", headers=ADMIN, json={"titre": "BANCPLUS entrée", "horizon": "2099", "etat": "Prévue", "description": "Essai"})
        self.assertEqual(cree.status_code, 201, cree.text)
        identifiant = cree.json()["id"]
        cherche = lambda entete: [e for e in self.client.get("/api/exploitation/feuille-de-route", headers=entete).json()["entrees"] if e["id"] == identifiant]
        self.assertEqual(len(cherche(ADMIN)), 1, "le rédacteur voit son brouillon")
        self.assertEqual(cherche(LECTEUR_SANS_DROIT), [], "un agent ne voit pas ce qui n'est pas publié")
        publie = self.client.put(f"/api/exploitation/feuille-de-route/entrees/{identifiant}", headers=ADMIN, json={"titre": "BANCPLUS entrée", "horizon": "2099", "publiee": True})
        self.assertEqual(publie.status_code, 200, publie.text)
        self.assertEqual(cherche(LECTEUR_SANS_DROIT)[0]["horizon"], "2099")
        self.assertEqual(self.client.delete(f"/api/exploitation/feuille-de-route/entrees/{identifiant}", headers=ADMIN).status_code, 200)
        self.assertEqual(cherche(ADMIN), [])

    def test_droits_et_refus(self):
        corps = {"titre": "BANCPLUS refus"}
        self.assertEqual(self.client.post("/api/exploitation/feuille-de-route/entrees", headers=LECTEUR_SANS_DROIT, json=corps).status_code, 403)
        self.assertEqual(self.client.put("/api/exploitation/feuille-de-route/reglages", headers=LECTEUR_SANS_DROIT, json={}).status_code, 403)
        self.assertEqual(self.client.post("/api/exploitation/feuille-de-route/entrees", headers=ADMIN, json={"titre": "   "}).status_code, 422)
        self.assertEqual(self.client.put("/api/exploitation/feuille-de-route/entrees/99999999", headers=ADMIN, json=corps).status_code, 404)

    def test_reglages(self):
        r = self.client.put("/api/exploitation/feuille-de-route/reglages", headers=ADMIN, json={"etats": ["Prévue", " En cours ", "", "Prévue"], "cadence": "BANCPLUS cadence"})
        self.assertEqual(r.json(), {"etats": ["Prévue", "En cours"], "cadence": "BANCPLUS cadence"})
        self.assertEqual(self.client.get("/api/exploitation/feuille-de-route", headers=LECTEUR_SANS_DROIT).json()["cadence"], "BANCPLUS cadence")


class RepriseParExports(Base):
    API = "/api/migration/reprise"

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not os.path.isfile(os.path.join(DEPOT, "connecteurs", "syrtis", "convertir.py")):
            raise unittest.SkipTest(f"connecteur Syrtis absent de {DEPOT}")
        base = cls.client.post(f"{cls.API}/bases", headers=ADMIN, json={"code": "BANCPLUS", "libelle": "BANCPLUS fictive", "prefixe": "BANCPLUS", "logiciel": "Syrtis"})
        assert base.status_code == 201, base.text
        cls.base = base.json()["id"]

    @classmethod
    def tearDownClass(cls):
        cls.client.delete(f"{cls.API}/connecteurs/syrtis/correspondance", headers=ADMIN)
        cls.client.delete(f"{cls.API}/bases/{cls.base}/paquet", headers=ADMIN)
        cls.client.delete(f"{cls.API}/bases/{cls.base}", headers=ADMIN)
        super().tearDownClass()

    def tearDown(self):
        self.client.delete(f"{self.API}/connecteurs/syrtis/correspondance", headers=ADMIN)

    @staticmethod
    def csv_de(entete, lignes):
        tampon = io.StringIO()
        ecrivain = csv.writer(tampon, delimiter=";")
        ecrivain.writerow(entete)
        ecrivain.writerows(lignes)
        return tampon.getvalue().encode("utf-8")

    def test_console_reservee_a_l_administrateur(self):
        self.assertEqual(self.client.get(f"{self.API}/connecteurs", headers=CATALOGUE).status_code, 403)
        self.assertEqual(self.client.put(f"{self.API}/connecteurs/syrtis/correspondance", headers=CATALOGUE, json={}).status_code, 403)

    def test_connecteur_disponible_et_correspondance_par_defaut(self):
        ligne = [c for c in self.client.get(f"{self.API}/connecteurs", headers=ADMIN).json() if c["code"] == "syrtis"][0]
        self.assertTrue(ligne["disponible"])
        corr = self.client.get(f"{self.API}/connecteurs/syrtis/correspondance", headers=ADMIN).json()
        self.assertFalse(corr["reglee"])
        self.assertEqual(corr["contenu"]["fichiers"]["notices"]["colonnes"]["titre"], "200$a")
        self.assertEqual(self.client.get(f"{self.API}/connecteurs/inconnu/correspondance", headers=ADMIN).status_code, 404)

    def test_correspondance_validee(self):
        for mauvaise in ({}, {"fichiers": {}}, {"fichiers": {"notices": {"colonnes": {"a": 1}}}}, {"fichiers": {"notices": {"colonnes": {}}}, "zone_995": {"f": 3}}):
            self.assertEqual(self.client.put(f"{self.API}/connecteurs/syrtis/correspondance", headers=ADMIN, json=mauvaise).status_code, 422, mauvaise)

    def test_lecture_des_colonnes_sans_les_donnees(self):
        contenu = self.csv_de(["Titre", "Colonne inconnue"], [["Donnée fictive", "x"]])
        r = self.client.post(f"{self.API}/connecteurs/syrtis/colonnes", headers=ADMIN, data={"export": "notices"}, files={"fichier": ("n.csv", contenu)})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["colonnes"], [{"nom": "Titre", "cible": "200$a"}, {"nom": "Colonne inconnue", "cible": None}])
        self.assertNotIn("Donnée fictive", r.text)

    def test_correspondance_reglee_produit_le_paquet_et_rejoint_la_base(self):
        corr = {"fichiers": {"notices": {"colonnes": {"Identifiant": "001", "Intitulé": "200$a"}},
                             "exemplaires": {"colonnes": {"Code": "code_barres", "Notice": "notice_source_id"}}}}
        self.assertEqual(self.client.put(f"{self.API}/connecteurs/syrtis/correspondance", headers=ADMIN, json=corr).status_code, 200)
        self.assertTrue(self.client.get(f"{self.API}/connecteurs/syrtis/correspondance", headers=ADMIN).json()["reglee"])
        notices = self.csv_de(["Identifiant", "Intitulé", "Ignorée"], [["S1", "Titre fictif", "z"]])
        exemplaires = self.csv_de(["Code", "Notice"], [["BANCPLUS1", "S1"]])
        r = self.client.post(f"{self.API}/bases/{self.base}/convertir", headers=ADMIN, data={"connecteur": "syrtis"},
                             files={"notices": ("n.csv", notices), "exemplaires": ("e.csv", exemplaires)})
        self.assertEqual(r.status_code, 200, r.text)
        manifeste = r.json()["manifest"]
        self.assertEqual(manifeste["comptages"]["notices"], 1)
        self.assertEqual(manifeste["comptages"]["exemplaires"], 1)
        self.assertEqual(manifeste["base"]["logiciel"], "Syrtis")
        self.assertIn("Ignorée", [c["colonne"] for c in manifeste["colonnes_ecartees"]])
        fiche = [b for b in self.client.get(f"{self.API}/bases", headers=ADMIN).json() if b["id"] == self.base][0]
        self.assertTrue(fiche["paquet_nom"].startswith("conversion"))
        # Les exports déposés ne survivent pas à la conversion.
        from routers.reprise_router import DOSSIER_PAQUETS
        self.assertEqual([n for n in os.listdir(DOSSIER_PAQUETS) if n.startswith("exports_")], [])

    def test_conversion_refusee_sans_notices(self):
        r = self.client.post(f"{self.API}/bases/{self.base}/convertir", headers=ADMIN, data={"connecteur": "syrtis"},
                             files={"exemplaires": ("e.csv", b"a;b\n1;2\n")})
        self.assertEqual(r.status_code, 422)


if __name__ == "__main__":
    unittest.main()
