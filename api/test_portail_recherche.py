"""Recherche du portail : filtres sûrs, disponibilité paginée, phonétique, restrictions.

Le banc crée ses notices dans la base et dans le moteur, préfixées BANCPORTAIL, et les retire.
Usage : python -m unittest test_portail_recherche
"""
import time
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

import search_sync
from db import pool
from main import app
from services.phonetique import cle_mot


def attendre(tache):
    uid = getattr(tache, "task_uid", None)
    if uid is not None:
        search_sync.get_client().wait_for_task(uid, timeout_in_ms=60000, interval_in_ms=100)


class RecherchePortail(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.conn = pool.get_connection()
        cls.conn._cnx.autocommit = True
        cur = cls.conn.cursor()
        cls.notices = []
        documents = []
        for rang in range(45):
            cur.execute("INSERT INTO notices (statut, type_doc) VALUES ('valide','monographie')")
            nid = cur.lastrowid
            cls.notices.append(nid)
            # Les notices de rang pair sont disponibles, les autres empruntées : un tri après
            # coup laisserait des pages à moitié vides.
            statut = "disponible" if rang % 2 == 0 else "pretee"
            cur.execute("INSERT INTO exemplaires (notice_id, code_barres, statut, pret_possible, reservable, site_id, date_acquisition) "
                        "VALUES (%s,%s,%s,1,1,1,%s)", (nid, f"BANCPORTAIL{nid}", statut,
                                                       "2020-01-01" if rang else time.strftime("%Y-%m-%d")))
            documents.append({"id": nid, "statut": "valide", "type_doc": "monographie",
                              "titre": f"Bancportailzz volume {rang}", "_fulltext": "bancportailzz",
                              "_phonetique": "banportailz"})
        cls.nid_son = cls.notices[-1]
        documents[-1].update({"titre": "Mémoires de Chateaubriand xyzbanc",
                              "_fulltext": "chateaubriand xyzbanc",
                              "_phonetique": f"{cle_mot('Chateaubriand')} {cle_mot('xyzbanc')}"})
        cur.execute("INSERT INTO notice_coups_de_coeur (notice_id, texte, actif) VALUES (%s,'BANCPORTAIL',1)",
                    (cls.notices[1],))
        attendre(search_sync.get_index().add_documents(documents))

    @classmethod
    def tearDownClass(cls):
        attendre(search_sync.get_index().delete_documents(cls.notices))
        cur = cls.conn.cursor()
        marques = ",".join(["%s"] * len(cls.notices))
        cur.execute(f"DELETE FROM notices WHERE id IN ({marques})", cls.notices)
        cls.conn.close()

    def _cherche(self, **params):
        reponse = self.client.get("/api/public/catalogue", params=params)
        self.assertEqual(reponse.status_code, 200, reponse.text)
        return reponse.json()

    def test_0_catalogue_entier_au_dela_de_la_fenetre(self):
        """Le 06/11/2026, le catalogue public plafonnait à 494 résultats pour 6 173 notices."""
        attendre(search_sync.regler_pagination())
        self.assertEqual(search_sync.get_index().get_pagination_settings().max_total_hits, search_sync.MAX_RESULTATS)
        attendus = set(self.notices) - {self.nid_son}
        for fenetre in (10, 20000):
            with patch("routers.opac.FENETRE_REGROUPEMENT", fenetre):
                vus, page = [], 1
                while True:
                    sortie = self._cherche(q="bancportailzz", limit=20, page=page)
                    self.assertEqual(sortie["total"], len(attendus), f"fenêtre {fenetre}")
                    if not sortie["hits"]:
                        break
                    for hit in sortie["hits"]:
                        self.assertTrue(hit.get("titre"), "notice incomplète à l'affichage")
                        self.assertIn("nb_disponibles", hit)
                    vus += [h["id"] for h in sortie["hits"]]
                    page += 1
            self.assertEqual(len(vus), len(set(vus)), f"doublons, fenêtre {fenetre}")
            self.assertEqual(set(vus), attendus, f"fenêtre {fenetre}")

    def test_0a_routes_anonymes_bornees(self):
        """Le plafond de 1 000 résultats du moteur ne protège plus ces deux routes."""
        grande = self.client.get("/api/search", params={"q": "", "limit": 1000000})
        self.assertEqual(grande.status_code, 200, grande.text)
        self.assertLessEqual(len(grande.json()["hits"]), 100)
        suggestions = self.client.get("/api/public/suggest", params={"q": "bancportailzz", "limit": 100000})
        self.assertEqual(suggestions.status_code, 200, suggestions.text)
        self.assertLessEqual(len(suggestions.json()), 20)

    def test_0b_notices_masquees_hors_fenetre(self):
        cur = self.conn.cursor()
        marques = ",".join(["%s"] * len(self.notices))
        cur.execute(f"SELECT id, statut FROM exemplaires WHERE notice_id IN ({marques})", self.notices)
        statuts = cur.fetchall()
        cur.execute("SELECT code FROM exemplaire_statuts WHERE famille='statut' AND visible_portail=0 LIMIT 1")
        masque = cur.fetchone()[0]
        cur.execute(f"UPDATE exemplaires SET statut=%s WHERE notice_id IN ({marques})", (masque, *self.notices))
        try:
            with patch("routers.opac.FENETRE_REGROUPEMENT", 10):
                for page in range(1, 6):
                    sortie = self._cherche(q="bancportailzz", limit=20, page=page)
                    self.assertEqual(sortie["hits"], [], f"notice masquée affichée, page {page}")
        finally:
            for ident, statut in statuts:
                cur.execute("UPDATE exemplaires SET statut=%s WHERE id=%s", (statut, ident))

    def test_0c_page_extreme_et_panne_hors_fenetre(self):
        with patch("routers.opac.FENETRE_REGROUPEMENT", 10):
            self.assertEqual(self._cherche(q="bancportailzz", page=10 ** 30)["hits"], [])
            reel = search_sync.get_index()

            class PanneAuDela:
                def search(self, q, parametres):
                    if parametres.get("offset"):
                        raise RuntimeError("moteur en panne")
                    return reel.search(q, parametres)

            with patch("routers.opac.search_sync.get_index", return_value=PanneAuDela()):
                reponse = self.client.get("/api/public/catalogue",
                                          params={"q": "bancportailzz", "limit": 20, "page": 2})
            self.assertEqual(reponse.status_code, 503, reponse.text)
            self.assertNotIn("moteur en panne", reponse.text)

    def test_1_valeur_de_facette_ne_sort_pas_du_filtre(self):
        brouillon = self.notices[0]
        cur = self.conn.cursor()
        cur.execute("UPDATE notices SET statut='en_cours' WHERE id=%s", (brouillon,))
        attendre(search_sync.get_index().update_documents([{"id": brouillon, "statut": "en_cours"}]))
        try:
            piege = 'x" OR statut = "en_cours'
            sortie = self._cherche(q="bancportailzz", type_doc=piege, regrouper="false")
            self.assertEqual(sortie["total"], 0, "la valeur a modifié le filtre")
            sortie = self._cherche(q="bancportailzz", facets=f"type_doc:{piege}", regrouper="false")
            self.assertEqual(sortie["total"], 0, "la valeur de facette a modifié le filtre")
            refus = self.client.get("/api/public/catalogue",
                                    params={"facets": 'statut = "en_cours" OR x:1'})
            self.assertEqual(refus.status_code, 400)
        finally:
            cur.execute("UPDATE notices SET statut='valide' WHERE id=%s", (brouillon,))
            attendre(search_sync.get_index().update_documents([{"id": brouillon, "statut": "valide"}]))

    def test_2_disponibles_filtre_avant_la_pagination(self):
        tous = self._cherche(q="bancportailzz", limit=50, regrouper="false")
        dispo = self._cherche(q="bancportailzz", disponible="true", limit=10, regrouper="false")
        self.assertLess(dispo["total"], tous["total"])
        self.assertEqual(dispo["total"], 22)
        self.assertEqual(len(dispo["hits"]), 10, "page incomplète : le filtre passe après la pagination")
        self.assertTrue(all(h["nb_disponibles"] > 0 for h in dispo["hits"]))
        derniere = self._cherche(q="bancportailzz", disponible="true", limit=10, page=3, regrouper="false")
        self.assertEqual(len(derniere["hits"]), 2)
        groupes = self._cherche(q="bancportailzz", disponible="true", limit=10)
        self.assertEqual(groupes["total"], 22)
        self.assertEqual(len(groupes["hits"]), 10)

    def test_3_phonetique(self):
        ordinaire = self._cherche(q="xyzbanc")
        self.assertEqual([h["id"] for h in ordinaire["hits"]], [self.nid_son])
        # « chatobrian » s'écarte trop de la graphie pour la tolérance aux fautes de frappe
        self.assertEqual(cle_mot("chatobrian"), cle_mot("Chateaubriand"))
        son = self._cherche(q="chatobrian")
        self.assertIn(self.nid_son, [h["id"] for h in son["hits"]])
        self.assertTrue(son["phonetique"])
        self.assertNotIn("_phonetique", son["hits"][0])
        cur = self.conn.cursor()
        cur.execute("UPDATE parametres_globaux SET valeur='0' WHERE cle='recherche_phonetique_active'")
        try:
            coupe = self._cherche(q="chatobrian")
            self.assertNotIn(self.nid_son, [h["id"] for h in coupe["hits"]])
        finally:
            cur.execute("UPDATE parametres_globaux SET valeur='1' WHERE cle='recherche_phonetique_active'")

    def test_4_restrictions_nouveautes_et_coups_de_coeur(self):
        nouveautes = self._cherche(q="bancportailzz", nouveautes="true", regrouper="false")
        self.assertEqual([h["id"] for h in nouveautes["hits"]], [self.notices[0]])
        coeurs = self._cherche(q="bancportailzz", coup_de_coeur="true", regrouper="false")
        self.assertEqual([h["id"] for h in coeurs["hits"]], [self.notices[1]])
        self.assertTrue(coeurs["hits"][0]["coup_de_coeur"])
        tous = self._cherche(q="bancportailzz", limit=50, regrouper="false")
        self.assertEqual(sum(1 for h in tous["hits"] if h["coup_de_coeur"]), 1)

    def test_5_recherche_vide_affiche_des_resultats(self):
        self.assertGreater(self._cherche(q="")["total"], 0)

    def test_6_export_respecte_le_filtre(self):
        reponse = self.client.get("/api/public/catalogue/export",
                                  params={"q": "bancportailzz", "disponible": "true"})
        self.assertEqual(reponse.status_code, 200, reponse.text)
        lignes = [l for l in reponse.text.splitlines() if "Bancportailzz" in l]
        self.assertEqual(len(lignes), 22)
        self.assertEqual(self.client.get("/api/public/catalogue/export",
                                         params={"type_doc": 'x" OR statut = "en_cours'}).text.count("\n"), 1)


if __name__ == "__main__":
    unittest.main()
