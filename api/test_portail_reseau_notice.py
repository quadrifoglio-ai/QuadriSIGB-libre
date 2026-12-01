"""Réseau et notice sur le portail : services, statut ouvert, page de bibliothèque, similaires,
associations, coups de cœur, liens externes, réservation sur exemplaire ou titre.

Le banc préfixe ses lignes BANCRESEAU et les retire.
Usage : python -m unittest test_portail_reseau_notice
"""
import unittest
from datetime import datetime

from fastapi.testclient import TestClient

from auth import create_token
from db import pool
from main import app
from routers.opac import _create_patron_token
from routers.reservations_router import notifier_premiere_resa
from services import ouverture

ADMIN = {"Authorization": "Bearer " + create_token({"sub": "1", "login": "bancreseau", "role": "admin_general", "permissions": {}})}
AGENT = {"Authorization": "Bearer " + create_token({"sub": "1", "login": "bancreseau", "role": "user", "permissions": {"circulation": True}})}


class Ouverture(unittest.TestCase):
    H = [{"jour": 1, "heure_ouverture": "09:00:00", "heure_fermeture": "12:00:00", "ferme": False},
         {"jour": 1, "heure_ouverture": "14:00:00", "heure_fermeture": "18:00:00", "ferme": False},
         {"jour": 2, "heure_ouverture": None, "heure_fermeture": None, "ferme": True}]
    LUNDI = datetime(2026, 11, 2)

    def _a(self, heure, minute=0, jour=0, fermetures=None):
        return ouverture.etat(self.H, fermetures or [], self.LUNDI.replace(day=2 + jour, hour=heure, minute=minute))

    def test_selon_le_jour_et_l_heure(self):
        self.assertTrue(self._a(10)["ouvert"])
        self.assertFalse(self._a(12)["ouvert"], "la fermeture est exclue")
        self.assertEqual(self._a(13)["libelle"], "Ouvre à 14 h 00")
        self.assertFalse(self._a(19)["ouvert"])
        self.assertFalse(self._a(10, jour=1)["ouvert"], "mardi fermé")
        self.assertFalse(self._a(10, jour=2)["ouvert"], "mercredi sans plage")

    def test_fermeture_exceptionnelle_et_horaires_absents(self):
        ferme = self._a(10, fermetures=[{"date_debut": "2026-11-01", "date_fin": "2026-11-03", "motif": "Travaux"}])
        self.assertFalse(ferme["ouvert"])
        self.assertEqual(ferme["motif"], "Travaux")
        self.assertIsNone(ouverture.etat([], [], self.LUNDI)["ouvert"])


class ReseauNotice(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.conn = pool.get_connection()
        cls.conn._cnx.autocommit = True
        cur = cls.conn.cursor()
        cur.execute("SELECT cle, valeur FROM parametres_globaux WHERE cle IN "
                    "('reservation_transit','reservation_sur_disponible','reservation_exemplaire_active','prolongation_reservation_interdite')")
        cls.reglages = dict(cur.fetchall())
        cur.execute("INSERT INTO sites (code, nom, actif, latitude, longitude) VALUES ('BANCRES1','BANCRESEAU Un',1,44.6,4.4)")
        cls.site1 = cur.lastrowid
        cur.execute("INSERT INTO sites (code, nom, actif, latitude, longitude) VALUES ('BANCRES2','BANCRESEAU Deux',1,44.7,4.5)")
        cls.site2 = cur.lastrowid
        cur.execute("INSERT INTO usagers (numero, nom, prenom, actif) VALUES (%s,'BANCRESEAU','Lea',1)", (f"BR{cls.site1}",))
        cls.usager = cur.lastrowid
        cls.lecteur = {"Authorization": "Bearer " + _create_patron_token(cls.usager, f"BR{cls.site1}", "BANCRESEAU", "Lea")}
        cls.notices = [cls._notice(cur, t, a, s) for t, a, s in [
            ("BANCRESEAU Titre un", "Auteurbanc", "Sujetbanc"),
            ("BANCRESEAU Titre deux", "Auteurbanc", "Autresujet"),
            ("BANCRESEAU Titre trois", "Tiers", "Sujetbanc"),
            ("BANCRESEAU Sans lien", "Autre", "Rien"),
        ]]
        cur.execute("INSERT INTO exemplaires (notice_id, code_barres, statut, pret_possible, reservable, site_id, note) "
                    "VALUES (%s,%s,'pretee',1,1,%s,'Reliure fragile')", (cls.notices[0], f"BR1-{cls.site1}", cls.site1))
        cls.ex1 = cur.lastrowid
        cur.execute("INSERT INTO exemplaires (notice_id, code_barres, statut, pret_possible, reservable, site_id) "
                    "VALUES (%s,%s,'pretee',1,1,%s)", (cls.notices[0], f"BR2-{cls.site1}", cls.site2))
        cls.ex2 = cur.lastrowid

    @classmethod
    def _notice(cls, cur, titre, auteur, sujet):
        cur.execute("INSERT INTO notices (statut, type_doc) VALUES ('valide','monographie')")
        nid = cur.lastrowid
        for zone, sous_zone, valeur in (("200", "a", titre), ("700", "a", auteur), ("606", "a", sujet), ("010", "a", "978-2-07-0")):
            cur.execute("INSERT INTO zones (notice_id, code) VALUES (%s,%s)", (nid, zone))
            cur.execute("INSERT INTO sous_zones (zone_id, code, valeur) VALUES (%s,%s,%s)", (cur.lastrowid, sous_zone, valeur))
        return nid

    @classmethod
    def tearDownClass(cls):
        cur = cls.conn.cursor()
        for cle, valeur in cls.reglages.items():
            cur.execute("UPDATE parametres_globaux SET valeur=%s WHERE cle=%s", (valeur, cle))
        cur.execute("DELETE FROM reservations WHERE usager_id=%s", (cls.usager,))
        marques = ",".join(["%s"] * len(cls.notices))
        cur.execute(f"DELETE FROM exemplaires WHERE notice_id IN ({marques})", cls.notices)
        cur.execute(f"DELETE FROM notices WHERE id IN ({marques})", cls.notices)
        cur.execute("DELETE FROM usagers WHERE id=%s", (cls.usager,))
        cur.execute("DELETE FROM portail_services WHERE libelle LIKE 'BANCRESEAU%'")
        cur.execute("DELETE FROM enrichissement_liens WHERE libelle LIKE 'BANCRESEAU%'")
        for site in (cls.site1, cls.site2):
            cur.execute("DELETE FROM sites_services WHERE site_id=%s", (site,))
            cur.execute("DELETE FROM sites_portail WHERE site_id=%s", (site,))
            cur.execute("DELETE FROM sites WHERE id=%s", (site,))
        cls.conn.close()

    def _regler(self, cle, valeur):
        self.conn.cursor().execute("INSERT INTO parametres_globaux (cle, valeur) VALUES (%s,%s) "
                                   "ON DUPLICATE KEY UPDATE valeur=%s", (cle, valeur, valeur))

    def test_1_services_filtrent_la_carte_et_page_de_bibliotheque(self):
        adresse = "/api/admin/portail/referentiels/services"
        impression = self.client.post(adresse, headers=ADMIN, json={"libelle": "BANCRESEAU impression", "actif": 1}).json()["id"]
        wifi = self.client.post(adresse, headers=ADMIN, json={"libelle": "BANCRESEAU wifi", "actif": 1}).json()["id"]
        self.assertEqual(self.client.post(adresse, headers=AGENT, json={"libelle": "x"}).status_code, 403)
        for site, services, slug in ((self.site1, [impression, wifi], "bancreseau-un"), (self.site2, [wifi], "bancreseau-deux")):
            reponse = self.client.put(f"/api/admin/portail/bibliotheques/{site}", headers=ADMIN,
                                      json={"slug": slug, "presentation": "<p>Bienvenue</p>", "services": services})
            self.assertEqual(reponse.status_code, 200, reponse.text)
        doublon = self.client.put(f"/api/admin/portail/bibliotheques/{self.site2}", headers=ADMIN, json={"slug": "bancreseau-un"})
        self.assertEqual(doublon.status_code, 400)

        def sites(*services):
            lus = self.client.get("/api/public/reseau", params={"services": list(services)}).json()["sites"]
            return {s["id"] for s in lus if s["id"] in (self.site1, self.site2)}
        self.assertEqual(sites(), {self.site1, self.site2})
        self.assertEqual(sites(impression), {self.site1})
        self.assertEqual(sites(wifi), {self.site1, self.site2})
        self.assertEqual(sites(impression, wifi), {self.site1})

        lus = self.client.get("/api/public/reseau").json()["sites"]
        un = next(s for s in lus if s["id"] == self.site1)
        self.assertEqual(un["url"], "/bibliotheques/bancreseau-un")
        self.assertIn("ouvert", un["ouverture"])
        page = self.client.get("/api/public/bibliotheques/bancreseau-un").json()
        self.assertEqual(page["presentation"], "<p>Bienvenue</p>")
        self.assertEqual(page["bloc_slug"], "bibliotheque-bancreseau-un")
        self.assertEqual({s["libelle"] for s in page["services"]}, {"BANCRESEAU impression", "BANCRESEAU wifi"})
        self.assertEqual(self.client.get("/api/public/bibliotheques/inconnue").status_code, 404)

    def test_2_similaires_et_association_manuelle_dans_les_deux_sens(self):
        un, deux, trois, sans = self.notices
        lus = self.client.get(f"/api/public/notices/{un}/similaires").json()
        self.assertIn(deux, [d["id"] for d in lus["meme_auteur"]])
        self.assertIn(trois, [d["id"] for d in lus["meme_theme"]])
        self.assertNotIn(sans, [d["id"] for d in lus["meme_auteur"] + lus["meme_theme"]])

        adresse = f"/api/admin/portail/notices/{un}/associations"
        self.assertEqual(self.client.post(adresse, headers=AGENT, json={"notice_liee_id": sans}).status_code, 403)
        self.assertEqual(self.client.post(adresse, headers=ADMIN, json={"notice_liee_id": un}).status_code, 400)
        creee = self.client.post(adresse, headers=ADMIN, json={"notice_liee_id": sans, "libelle": "Pour aller plus loin"})
        self.assertEqual(creee.status_code, 201, creee.text)
        self.assertEqual(self.client.post(f"/api/admin/portail/notices/{sans}/associations", headers=ADMIN,
                                          json={"notice_liee_id": un}).status_code, 400)
        self.assertIn(sans, [d["id"] for d in self.client.get(f"/api/public/notices/{un}/similaires").json()["associes"]])
        self.assertIn(un, [d["id"] for d in self.client.get(f"/api/public/notices/{sans}/similaires").json()["associes"]])
        self.assertEqual(self.client.delete(f"/api/admin/portail/associations/{creee.json()['id']}", headers=ADMIN).status_code, 204)
        self.assertEqual(self.client.get(f"/api/public/notices/{un}/similaires").json()["associes"], [])

    def test_3_coup_de_coeur_sur_la_notice_et_le_portail(self):
        un = self.notices[0]
        creee = self.client.post(f"/api/admin/portail/notices/{un}/coups-de-coeur", headers=ADMIN,
                                 json={"texte": "BANCRESEAU à lire", "auteur": "Léa"})
        self.assertEqual(creee.status_code, 201, creee.text)
        notice = self.client.get(f"/api/public/catalogue/{un}").json()
        self.assertEqual(notice["coups_de_coeur"][0]["texte"], "BANCRESEAU à lire")
        self.assertIn(un, [c["notice_id"] for c in self.client.get("/api/public/coups-de-coeur", params={"limit": 50}).json()])
        self.client.put(f"/api/admin/portail/coups-de-coeur/{creee.json()['id']}", headers=ADMIN,
                        json={"texte": "x", "date_fin": "2020-01-01"})
        self.assertEqual(self.client.get(f"/api/public/catalogue/{un}").json()["coups_de_coeur"], [], "échu, il disparaît")

    def test_4_liens_externes_par_modele_sans_cle(self):
        un = self.notices[0]
        adresse = "/api/admin/portail/referentiels/liens-enrichissement"
        self.assertEqual(self.client.post(adresse, headers=ADMIN, json={"libelle": "BANCRESEAU piege", "url_modele": "javascript:alert(1)"}).status_code, 400)
        actif = self.client.post(adresse, headers=ADMIN, json={"libelle": "BANCRESEAU avis", "url_modele": "https://exemple.invalid/?q={titre}&i={isbn}", "actif": 1}).json()["id"]
        self.client.post(adresse, headers=ADMIN, json={"libelle": "BANCRESEAU film", "url_modele": "https://exemple.invalid/f?q={titre}", "types_doc": "dvd", "actif": 1})
        self.client.post(adresse, headers=ADMIN, json={"libelle": "BANCRESEAU coupé", "url_modele": "https://exemple.invalid/c", "actif": 0})
        liens = {l["libelle"]: l["url"] for l in self.client.get(f"/api/public/notices/{un}/liens-externes").json()}
        self.assertEqual(liens["BANCRESEAU avis"], "https://exemple.invalid/?q=BANCRESEAU%20Titre%20un&i=9782070")
        self.assertNotIn("BANCRESEAU film", liens, "réservé aux DVD")
        self.assertNotIn("BANCRESEAU coupé", liens)
        self.assertGreater(actif, 0)

    def test_5_exemplaire_detaille_sur_la_notice(self):
        exemplaires = self.client.get(f"/api/public/catalogue/{self.notices[0]}").json()["exemplaires"]
        vise = next(e for e in exemplaires if e["id"] == self.ex1)
        self.assertEqual(vise["note_publique"], "Reliure fragile")
        self.assertEqual(vise["code_barres"], f"BR1-{self.site1}")

    def test_6_reservation_sur_exemplaire_ou_titre_et_lieu_de_retrait(self):
        un = self.notices[0]
        self._regler("reservation_transit", "false")
        options = self.client.get(f"/api/public/notices/{un}/retrait").json()
        self.assertEqual({s["id"] for s in options["sites"]}, {self.site1, self.site2})
        trois = self.notices[2]
        refus = self.client.post("/api/public/mon-compte/reserver", headers=self.lecteur,
                                 json={"notice_id": un, "exemplaire_id": 999999999})
        self.assertEqual(refus.status_code, 400)
        hors = self.client.post("/api/public/mon-compte/reserver", headers=self.lecteur,
                                json={"notice_id": trois})
        self.assertEqual(hors.status_code, 400, "sans exemplaire, rien à réserver")
        # Sans transit, une bibliothèque qui ne détient pas le document ne peut pas le remettre.
        cur = self.conn.cursor()
        cur.execute("SELECT id FROM sites WHERE id NOT IN (%s,%s) AND actif=1 LIMIT 1", (self.site1, self.site2))
        autre = cur.fetchone()
        if autre:
            self.assertEqual(self.client.post("/api/public/mon-compte/reserver", headers=self.lecteur,
                                              json={"notice_id": un, "site_id": autre[0]}).status_code, 400)
        accord = self.client.post("/api/public/mon-compte/reserver", headers=self.lecteur,
                                  json={"notice_id": un, "exemplaire_id": self.ex1, "site_id": self.site2})
        self.assertEqual(accord.status_code, 200, accord.text)
        self.assertEqual(accord.json()["site_id"], self.site2)
        cur.execute("SELECT exemplaire_demande_id, site_id FROM reservations WHERE usager_id=%s AND notice_id=%s AND statut='en_attente'", (self.usager, un))
        self.assertEqual(cur.fetchone(), (self.ex1, self.site2))
        self.assertEqual(self.client.post("/api/public/mon-compte/reserver", headers=self.lecteur,
                                          json={"notice_id": un}).status_code, 400, "doublon")

        # Le retour d'un AUTRE exemplaire ne satisfait pas une réservation d'exemplaire précis.
        cur.execute("UPDATE exemplaires SET statut='disponible' WHERE id=%s", (self.ex2,))
        self.assertIsNone(notifier_premiere_resa(self.conn, un, self.ex2))
        cur.execute("SELECT statut FROM reservations WHERE usager_id=%s AND notice_id=%s", (self.usager, un))
        self.assertEqual(cur.fetchone()[0], "en_attente")
        cur.execute("UPDATE exemplaires SET statut='pretee' WHERE id=%s", (self.ex2,))
        self.assertIsNotNone(notifier_premiere_resa(self.conn, un, self.ex1))
        cur.execute("SELECT statut, exemplaire_id FROM reservations WHERE usager_id=%s AND notice_id=%s", (self.usager, un))
        self.assertEqual(cur.fetchone(), ("disponible", self.ex1))
        cur.execute("DELETE FROM reservations WHERE usager_id=%s", (self.usager,))
        cur.execute("UPDATE exemplaires SET statut='pretee' WHERE id=%s", (self.ex1,))

        self._regler("reservation_exemplaire_active", "0")
        self.assertEqual(self.client.post("/api/public/mon-compte/reserver", headers=self.lecteur,
                                          json={"notice_id": un, "exemplaire_id": self.ex1}).status_code, 403)
        self._regler("reservation_exemplaire_active", "1")
        titre = self.client.post("/api/public/mon-compte/reserver", headers=self.lecteur, json={"notice_id": un})
        self.assertEqual(titre.status_code, 200, titre.text)
        cur.execute("DELETE FROM reservations WHERE usager_id=%s", (self.usager,))

    def test_7_disponible_selon_le_reglage(self):
        un = self.notices[0]
        cur = self.conn.cursor()
        cur.execute("UPDATE exemplaires SET statut='disponible' WHERE id=%s", (self.ex2,))
        self._regler("reservation_sur_disponible", "false")
        self.assertEqual(self.client.post("/api/public/mon-compte/reserver", headers=self.lecteur, json={"notice_id": un}).status_code, 400)
        self._regler("reservation_sur_disponible", "true")
        self.assertEqual(self.client.post("/api/public/mon-compte/reserver", headers=self.lecteur, json={"notice_id": un}).status_code, 200)
        cur.execute("DELETE FROM reservations WHERE usager_id=%s", (self.usager,))
        cur.execute("UPDATE exemplaires SET statut='pretee' WHERE id=%s", (self.ex2,))

    def test_8_rebond_regle_a_l_ecran_sert_la_fiche(self):
        A = "/api/admin/site-public/notice-fields"
        cree = self.client.post(A, headers=ADMIN, json={"zone_code": "700", "sous_zone_code": "a", "libelle": "BANCRESEAU auteur"})
        self.assertIn(cree.status_code, (200, 201), cree.text)
        champ = next(c for c in self.client.get(A, headers=ADMIN).json() if c["libelle"] == "BANCRESEAU auteur")
        try:
            corps = {"zone_code": "700", "sous_zone_code": "a", "libelle": "BANCRESEAU auteur", "section": "detail", "ordre": 0, "actif": True, "rebond": True}
            self.assertEqual(self.client.put(f"{A}/{champ['id']}", headers=ADMIN, json=corps).status_code, 200)
            public = next(c for c in self.client.get("/api/public/notice-fields").json() if c["libelle"] == "BANCRESEAU auteur")
            self.assertTrue(public["rebond"])
        finally:
            self.client.delete(f"{A}/{champ['id']}", headers=ADMIN)

    def test_9_page_selon_le_terminal_et_gabarit(self):
        A = "/api/admin/site-public/pages"
        page = self.client.post(A, headers=ADMIN, json={"titre": "BANCRESEAU page", "slug": "bancreseau-page"}).json()
        try:
            corps = {"titre": "BANCRESEAU page", "ordre": 90, "dans_nav": True, "actif": True, "masque_mobile": True, "gabarit": "large"}
            self.assertEqual(self.client.put(f"{A}/{page['id']}", headers=ADMIN, json=corps).status_code, 200)
            ligne = next(p for p in self.client.get("/api/public/nav").json() if p["id"] == page["id"])
            self.assertTrue(ligne["masque_mobile"])
            meta = self.client.get("/api/public/page-meta", params={"slug": ligne["slug"]}).json()
            self.assertEqual(meta["gabarit"], "large")
        finally:
            self.client.delete(f"{A}/{page['id']}", headers=ADMIN)

    def test_10_page_systeme_des_actualites(self):
        self.assertIn("actualites", [p["slug"] for p in self.client.get("/api/public/nav").json()])


if __name__ == "__main__":
    unittest.main()
