"""Portail : secrets masqués, coût borné de la phonétique, formules neutralisées à l'export.

Le banc crée ses lignes, préfixées BANCSECU, et les retire.
Usage : python -m unittest test_portail_securite
"""
import time
import unittest

from fastapi.testclient import TestClient

import search_sync
from auth import create_token
from db import pool
from main import app
from routers.sites import _SECRET_SENTINEL, _is_secret_key
from services import export_securise
from services.phonetique import LONGUEUR_MAX_MOT, cle_mot, cle_texte


def entete(role, permissions=None):
    return {"Authorization": "Bearer " + create_token(
        {"sub": "1", "login": "bancsecu", "role": role, "permissions": permissions or {}})}


AGENT = entete("user", {"catalogage": True})
ADMIN = entete("admin_general")
SECRETS = {"apidae_cle_api": "BANCSECU-cle-confidentielle", "apidae_jeton_ecriture": "BANCSECU-jeton-confidentiel"}
# Empreinte de la clé de filtrage des postes publics : le masque lui convient aussi.
AUTRES_SECRETS = {"kiosk_cle_filtrage_hash"}


class SecretsMasques(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.conn = pool.get_connection()
        cls.conn._cnx.autocommit = True
        cur = cls.conn.cursor()
        cur.execute("SELECT cle, valeur FROM parametres_globaux WHERE cle IN (%s,%s)", tuple(SECRETS))
        cls.avant = dict(cur.fetchall())
        for cle, valeur in SECRETS.items():
            cur.execute("INSERT INTO parametres_globaux (cle, valeur) VALUES (%s,%s) "
                        "ON DUPLICATE KEY UPDATE valeur=%s", (cle, valeur, valeur))

    @classmethod
    def tearDownClass(cls):
        cur = cls.conn.cursor()
        for cle in SECRETS:
            cur.execute("UPDATE parametres_globaux SET valeur=%s WHERE cle=%s", (cls.avant.get(cle, ""), cle))
        cls.conn.close()

    def test_1_masques_pour_un_non_administrateur(self):
        reponse = self.client.get("/api/parametres", headers=AGENT)
        self.assertEqual(reponse.status_code, 200, reponse.text)
        for cle, valeur in SECRETS.items():
            self.assertEqual(reponse.json()[cle]["valeur"], _SECRET_SENTINEL)
            self.assertNotIn(valeur, reponse.text)

    def test_2_masques_aussi_pour_l_administrateur(self):
        reponse = self.client.get("/api/parametres", headers=ADMIN)
        for valeur in SECRETS.values():
            self.assertNotIn(valeur, reponse.text)

    def test_3_absents_des_parametres_publics(self):
        reponse = self.client.get("/api/public/params")
        self.assertEqual(reponse.status_code, 200)
        for cle, valeur in SECRETS.items():
            self.assertNotIn(cle, reponse.json())
            self.assertNotIn(valeur, reponse.text)

    def test_4_renvoyer_le_masque_ne_detruit_pas_le_secret(self):
        cle = "apidae_cle_api"
        reponse = self.client.put(f"/api/parametres/{cle}", headers=ADMIN, json={"valeur": _SECRET_SENTINEL})
        self.assertEqual(reponse.status_code, 200, reponse.text)
        cur = self.conn.cursor()
        cur.execute("SELECT valeur FROM parametres_globaux WHERE cle=%s", (cle,))
        self.assertEqual(cur.fetchone()[0], SECRETS[cle])

    def test_5_seuls_les_secrets_prennent_le_masque(self):
        cur = self.conn.cursor()
        cur.execute("SELECT cle FROM parametres_globaux WHERE LOWER(cle) LIKE '%cle\\_api%' "
                    "OR LOWER(cle) LIKE '%\\_cle%' OR LOWER(cle) LIKE '%jeton%'")
        self.assertEqual({r[0] for r in cur.fetchall()} - AUTRES_SECRETS, set(SECRETS),
                         "un nouveau marqueur masque une clé qui n'est pas un secret")
        for cle in ("nouveautes_mois", "apidae_url_recherche", "apidae_projet_id", "cycle_pret"):
            self.assertFalse(_is_secret_key(cle), cle)


class PhonetiqueBornee(unittest.TestCase):
    def test_1_entree_hostile_au_cout_lineaire(self):
        # L'ancienne expression régulière prenait un temps quadratique sur ce motif.
        debut = time.perf_counter()
        cle_mot("s" * 200000 + "a")
        cle_texte(" ".join(["st" * 50000 + "a"] * 5))
        self.assertLess(time.perf_counter() - debut, 0.5)

    def test_2_les_finales_muettes_tombent_toujours(self):
        self.assertEqual(cle_mot("gorilles"), cle_mot("gorille"))
        self.assertEqual(cle_mot("Rimbaud"), cle_mot("Rimbo"))

    def test_3_mot_plafonne(self):
        self.assertEqual(cle_mot("b" + "a" * 500), cle_mot("b" + "a" * (LONGUEUR_MAX_MOT - 1)))

    def test_4_requete_plafonnee_a_la_route(self):
        client = TestClient(app, raise_server_exceptions=False)
        for adresse in ("/api/public/catalogue", "/api/public/catalogue/export", "/api/public/suggest"):
            self.assertEqual(client.get(adresse, params={"q": "a" * 501}).status_code, 422, adresse)
            self.assertLess(client.get(adresse, params={"q": "a" * 500}).status_code, 500, adresse)


class FormulesNeutralisees(unittest.TestCase):
    def test_1_fonction_commune(self):
        for amorce in ("=", "+", "-", "@", "\t", "\r"):
            self.assertEqual(export_securise.cellule(amorce + "1+1"), "'" + amorce + "1+1")
        self.assertEqual(export_securise.cellule("Le gorille = roi"), "Le gorille = roi")
        self.assertEqual(export_securise.cellule(""), "")
        self.assertEqual(export_securise.cellule(-3), -3)
        self.assertEqual(export_securise.ligne(["=A1", 2]), ["'=A1", 2])

    def test_2_export_du_catalogue(self):
        client = TestClient(app, raise_server_exceptions=False)
        conn = pool.get_connection()
        conn._cnx.autocommit = True
        cur = conn.cursor()
        cur.execute("INSERT INTO notices (statut, type_doc) VALUES ('valide','monographie')")
        nid = cur.lastrowid
        index = search_sync.get_index()
        tache = index.add_documents([{
            "id": nid, "statut": "valide", "type_doc": "monographie", "_fulltext": "bancsecuzz",
            "titre": '=HYPERLINK("http://exemple.invalid","bancsecuzz")', "auteur": "@bancsecu",
            "annee": "-2020"}])
        search_sync.get_client().wait_for_task(tache.task_uid, timeout_in_ms=60000, interval_in_ms=100)
        try:
            reponse = client.get("/api/public/catalogue/export", params={"q": "bancsecuzz"})
            self.assertEqual(reponse.status_code, 200, reponse.text)
            lignes = [l for l in reponse.text.splitlines() if "bancsecu" in l]
            self.assertEqual(len(lignes), 1, reponse.text)
            self.assertTrue(lignes[0].startswith('"\'=HYPERLINK'), lignes[0])
            self.assertIn(";'@bancsecu;", lignes[0])
            self.assertIn(";'-2020;", lignes[0])
        finally:
            tache = index.delete_document(nid)
            search_sync.get_client().wait_for_task(tache.task_uid, timeout_in_ms=60000, interval_in_ms=100)
            cur.execute("DELETE FROM notices WHERE id=%s", (nid,))
            conn.close()


class ReglagesDeProtection(unittest.TestCase):
    """Le droit du portail ne suffit pas à retirer le verrou des cartes ; la veille publique a une limite."""

    def setUp(self):
        self.client = TestClient(app, raise_server_exceptions=False)
        self.conn = pool.get_connection()
        self.conn._cnx.autocommit = True
        cur = self.conn.cursor()
        cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='lecteur_verrou_seuil'")
        ligne = cur.fetchone()
        cur.close()
        self.avant = ligne[0] if ligne else None

    def tearDown(self):
        cur = self.conn.cursor()
        if self.avant is None:
            cur.execute("DELETE FROM parametres_globaux WHERE cle='lecteur_verrou_seuil'")
        else:
            cur.execute("UPDATE parametres_globaux SET valeur=%s WHERE cle='lecteur_verrou_seuil'", (self.avant,))
        cur.close()
        self.conn.close()

    def _entete(self, role, **droits):
        return {"Authorization": "Bearer " + create_token(
            {"sub": "1", "login": "bancreglage", "role": role, "permissions": droits})}

    def test_verrou_reserve_a_l_administrateur_general(self):
        corps = {"lecteur_verrou_seuil": "0"}
        r = self.client.put("/api/admin/portail/reglages", json=corps, headers=self._entete("user", site_public=True))
        self.assertEqual(r.status_code, 403, r.text)
        r = self.client.put("/api/admin/portail/reglages", json={"lecteur_verrou_seuil": "7"},
                            headers=self._entete("admin_general"))
        self.assertEqual(r.status_code, 200, r.text)

    def test_adresse_et_jeton_apidae_reserves(self):
        entete = self._entete("user", site_public=True)
        for corps in ({"apidae_url_ecriture": "https://banc.example/vol"}, {"apidae_url_recherche": "https://banc.example/vol"},
                      {"apidae_jeton_ecriture": "bancjeton"}, {"apidae_cle_api": "bancjeton"}):
            r = self.client.put("/api/admin/portail/reglages", json=corps, headers=entete)
            self.assertEqual(r.status_code, 403, (corps, r.text))
        r = self.client.put("/api/admin/portail/reglages", json={"apidae_jeton_ecriture": "••••••"}, headers=entete)
        self.assertEqual(r.status_code, 200, r.text)

    def test_adresse_du_module_gac(self):
        cur = self.conn.cursor()
        cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='gac_url'")
        avant = cur.fetchone()
        admin = self._entete("admin_general")
        self.assertEqual(self.client.put("/api/admin/portail/reglages", json={"gac_url": "https://banc.example"},
                                         headers=self._entete("user", site_public=True)).status_code, 403)
        self.assertEqual(self.client.put("/api/admin/portail/reglages", json={"gac_url": "javascript:alert(1)"},
                                         headers=admin).status_code, 400)
        self.assertEqual(self.client.put("/api/admin/portail/reglages", json={"gac_url": "https://banc.example"},
                                         headers=admin).status_code, 200)
        r = self.client.post("/api/action-culturelle/pont-gac", headers=admin)
        self.assertEqual(r.json().get("adresse"), "https://banc.example", r.text)
        if avant:
            cur.execute("UPDATE parametres_globaux SET valeur=%s WHERE cle='gac_url'", avant)
        else:
            cur.execute("DELETE FROM parametres_globaux WHERE cle='gac_url'")
        cur.close()

    def test_date_de_declaration_publiee(self):
        cur = self.conn.cursor()
        cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='accessibilite_declaration_date'")
        avant = cur.fetchone()
        r = self.client.put("/api/admin/portail/reglages", json={"accessibilite_declaration_date": "12 mars 2027"},
                            headers=self._entete("user", site_public=True))
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.client.get("/api/public/params").json().get("accessibilite_declaration_date"), "12 mars 2027")
        if avant:
            cur.execute("UPDATE parametres_globaux SET valeur=%s WHERE cle='accessibilite_declaration_date'", avant)
        else:
            cur.execute("DELETE FROM parametres_globaux WHERE cle='accessibilite_declaration_date'")
        cur.close()

    def test_recherche_sans_index_rend_zero_resultat(self):
        from unittest import mock
        from search_sync import get_client
        from services.index_central_moteurs import meili
        absent = get_client().index("banc_index_qui_n_existe_pas")
        with mock.patch.object(meili, "_index", return_value=absent):
            r = self.client.get("/api/public/index-central/recherche-unifiee?q=&page=1&par_page=10")
        self.assertEqual(r.status_code, 200, r.text)

    def test_veille_publique_limitee(self):
        codes = [self.client.post("/api/public/index-central/veille", json={}).status_code for _ in range(6)]
        self.assertEqual(codes[-1], 429, codes)


if __name__ == "__main__":
    unittest.main()
