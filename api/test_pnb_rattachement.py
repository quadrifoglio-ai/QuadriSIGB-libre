"""Prêt numérique : rattacher un livre numérique acquis chez Dilicom à une notice du catalogue.

Le banc crée ses notices et son lecteur, préfixés BANCRAT, rattache un EAN à une notice dérivée,
éprouve les refus, rejoue la synchronisation ONIX, puis le parcours du lecteur en démonstration :
emprunt, « Mes livres numériques », retour anticipé. Il retire ensuite ses lignes et rétablit les
réglages.
Usage : python -m unittest test_pnb_rattachement
"""
import unittest
from unittest import mock

from fastapi.testclient import TestClient

from auth import create_token
from db import pool
from main import app
from routers.opac import _create_patron_token
from services import pnb_prets, pnb_service, rate_limit

def _jeton(compte_id: int, login: str, role: str, permissions: dict) -> dict:
    return {"Authorization": "Bearer " + create_token(
        {"sub": str(compte_id), "login": login, "role": role, "permissions": permissions})}


AGENT = _jeton(1, "banc-rattachement", "admin_general", {})
# CATALOGUEUR : droit du catalogue sans celui des paramètres, il ne gère pas le prêt numérique.
# GESTIONNAIRE : le profil qui gère le prêt numérique, droit du module Paramètres sans être
# administrateur. Leurs comptes existent en base, créés par le banc.
CATALOGUEUR = GESTIONNAIRE = None


def ean_valide(base12: str) -> str:
    somme = sum(int(c) * (3 if i % 2 else 1) for i, c in enumerate(base12))
    return base12 + str((10 - somme % 10) % 10)


class RattachementLivreNumerique(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.conn = pool.get_connection()
        cls.conn._cnx.autocommit = True
        cur = cls.conn.cursor()
        cur.execute("SELECT cle, valeur FROM parametres_globaux WHERE cle LIKE 'pnb\\_%'")
        cls.avant = cur.fetchall()
        cur.execute("SELECT id FROM sites ORDER BY id LIMIT 1")
        cls.site = cur.fetchone()[0]
        cls.notices = []
        cls.ean = ean_valide("978299990%03d" % 1)
        cls.ean_073 = ean_valide("978299990%03d" % 2)
        cls.ean_onix = ean_valide("978299990%03d" % 3)
        # Notice 0 : dérivée de la BnF, ISBN en 010 avec tirets ; notice 1 : EAN en 073 ; notice 2 : nue.
        for rang, zones in enumerate((
                [("010", "a", f"{cls.ean[:3]}-{cls.ean[3:5]}-{cls.ean[5:12]}-{cls.ean[12]}")],
                [("010", "a", "2-07-036822-X"), ("073", "a", cls.ean_073)],
                [])):
            cur.execute("INSERT INTO notices (type_doc, statut) VALUES ('monographie','valide')")
            notice = cur.lastrowid
            cur.execute("INSERT INTO zones (notice_id, code, ind1, ind2, position) VALUES (%s,'200','1',' ',1)", (notice,))
            cur.execute("INSERT INTO sous_zones (zone_id, code, valeur, position) VALUES (%s,'a',%s,0)",
                        (cur.lastrowid, f"BANCRAT titre {rang}"))
            for position, (code, sz, valeur) in enumerate(zones, start=2):
                cur.execute("INSERT INTO zones (notice_id, code, ind1, ind2, position) VALUES (%s,%s,' ',' ',%s)",
                            (notice, code, position))
                cur.execute("INSERT INTO sous_zones (zone_id, code, valeur, position) VALUES (%s,%s,%s,0)",
                            (cur.lastrowid, sz, valeur))
            cls.notices.append(notice)
        cur.execute("INSERT INTO usagers (numero, nom, prenom, actif, site_id) VALUES ('BANCRAT-L','BANCRAT-L','Banc',1,%s)",
                    (cls.site,))
        cls.lecteur = cur.lastrowid
        global CATALOGUEUR, GESTIONNAIRE
        cls.comptes = []
        for login, permissions in (("banc-catalogueur", '{"catalogue": true}'),
                                   ("banc-gestionnaire-pnb", '{"parametres": true}')):
            cur.execute("INSERT INTO utilisateurs (login, email, nom, prenom, password_hash, role, permissions, actif) "
                        "VALUES (%s,%s,'Banc','Rattachement','!','user',%s,1)",
                        (login, f"{login}@example.org", permissions))
            cls.comptes.append(cur.lastrowid)
        CATALOGUEUR = _jeton(cls.comptes[0], "banc-catalogueur", "user", {"catalogue": True})
        GESTIONNAIRE = _jeton(cls.comptes[1], "banc-gestionnaire-pnb", "user", {"parametres": True})
        cur.close()
        cls.jeton = {"Authorization": "Bearer " + _create_patron_token(cls.lecteur, "BANCRAT-L")}

    @classmethod
    def tearDownClass(cls):
        cur = cls.conn.cursor()
        for cle, valeur in cls.avant:
            cur.execute("UPDATE parametres_globaux SET valeur=%s WHERE cle=%s", (valeur, cle))
        cur.execute("DELETE FROM prets_numeriques WHERE usager_id=%s", (cls.lecteur,))
        cur.execute("DELETE FROM usagers WHERE id=%s", (cls.lecteur,))
        cur.execute(f"DELETE FROM utilisateurs WHERE id IN ({','.join(['%s'] * len(cls.comptes))})", cls.comptes)
        cur.execute("DELETE FROM audit_securite WHERE acteur_login LIKE 'banc-%%' AND action LIKE 'pnb.%%'")
        cur.execute("SELECT notice_id FROM exemplaires WHERE code_barres IN (%s,%s,%s)", (cls.ean, cls.ean_073, cls.ean_onix))
        notices = set(cls.notices) | {l[0] for l in cur.fetchall()}
        for notice in notices:
            cur.execute("DELETE FROM exemplaires WHERE notice_id=%s", (notice,))
            cur.execute("DELETE sz FROM sous_zones sz JOIN zones z ON z.id=sz.zone_id WHERE z.notice_id=%s", (notice,))
            cur.execute("DELETE FROM zones WHERE notice_id=%s", (notice,))
            cur.execute("DELETE FROM notices WHERE id=%s", (notice,))
        cur.close()
        # Le bassin rend cette connexion à l'épreuve suivante : elle repart en mode transactionnel,
        # faute de quoi les verrous FOR UPDATE du prêt tombent dès leur pose.
        cls.conn._cnx.autocommit = False
        cls.conn.close()

    def setUp(self):
        rate_limit._buckets.clear()
        cur = self.conn.cursor()
        for cle, valeur in dict(pnb_actif="1", pnb_mode="demonstration", pnb_site_id=str(self.site),
                                pnb_exiger_inscription_site="1", pnb_quota_simultanes="3",
                                pnb_quota_mensuel="10", pnb_duree_jours="21", pnb_types_abonnement="").items():
            cur.execute("INSERT INTO parametres_globaux (cle, valeur) VALUES (%s,%s) "
                        "ON DUPLICATE KEY UPDATE valeur=VALUES(valeur)", (cle, valeur))
        cur.close()

    def _route(self, rang):
        return f"/api/pnb/notices/{self.notices[rang]}/livre-numerique"

    def _exemplaire(self, ean):
        cur = self.conn.cursor(dictionary=True)
        cur.execute("SELECT * FROM exemplaires WHERE code_barres=%s", (ean,))
        ligne = cur.fetchone()
        cur.close()
        return ligne

    def _nb_notices(self):
        cur = self.conn.cursor()
        cur.execute("SELECT COUNT(*) FROM notices")
        n = cur.fetchone()[0]
        cur.close()
        return n

    def test_1_rattachement(self):
        etat = self.client.get(self._route(0), headers=GESTIONNAIRE)
        self.assertEqual(etat.status_code, 200, etat.text)
        self.assertEqual(etat.json()["ean_propose"], self.ean, "EAN lu dans la zone 010, tirets ôtés")
        self.assertEqual(etat.json()["exemplaires"], [])
        self.assertEqual(self.client.get(self._route(1), headers=GESTIONNAIRE).json()["ean_propose"], self.ean_073,
                         "la zone 073 prime sur la zone 010")
        self.assertIsNone(self.client.get(self._route(2), headers=GESTIONNAIRE).json()["ean_propose"])

        r = self.client.post(self._route(0), headers=GESTIONNAIRE, json={"ean13": self.ean})
        self.assertEqual(r.status_code, 200, r.text)
        ex = self._exemplaire(self.ean)
        self.assertEqual(ex["notice_id"], self.notices[0])
        self.assertEqual(ex["site_id"], self.site, "rattaché à la bibliothèque qui prête")
        self.assertEqual(ex["format_exemplaire"], "numerique")
        self.assertTrue(ex["note_interne"].startswith("PNB"))
        self.assertTrue(pnb_prets.est_pnb(ex))
        etat = self.client.get(self._route(0), headers=GESTIONNAIRE).json()
        self.assertEqual([e["ean13"] for e in etat["exemplaires"]], [self.ean])
        self.assertIsNone(etat["ean_propose"], "l'EAN déjà rattaché n'est plus proposé")
        cur = self.conn.cursor(dictionary=True)
        cur.execute("SELECT acteur_login, cible, details FROM audit_securite WHERE action='pnb.rattachement' "
                    "AND acteur_login='banc-gestionnaire-pnb' ORDER BY id DESC LIMIT 1")
        trace = cur.fetchone()
        cur.close()
        self.assertIsNotNone(trace, "le rattachement s'inscrit au journal d'audit")
        self.assertIn(self.ean, trace["details"])
        self.assertEqual(trace["cible"], f"notice {self.notices[0]}")

    def test_2_ean_invalide(self):
        for saisie, motif in (("97822999900", "treize chiffres"), ("97822999900AB", "treize chiffres"),
                              (self.ean[:12] + str((int(self.ean[12]) + 1) % 10), "clé")):
            r = self.client.post(self._route(2), headers=GESTIONNAIRE, json={"ean13": saisie})
            self.assertEqual(r.status_code, 400, saisie)
            self.assertIn(motif, r.json()["detail"])
        self.assertEqual(self.client.post("/api/pnb/notices/999999999/livre-numerique", headers=GESTIONNAIRE,
                                          json={"ean13": self.ean_073}).status_code, 404, "notice inexistante")

    def test_3_ean_deja_pris(self):
        if not self._exemplaire(self.ean):
            self.client.post(self._route(0), headers=GESTIONNAIRE, json={"ean13": self.ean})
        r = self.client.post(self._route(2), headers=GESTIONNAIRE, json={"ean13": self.ean})
        self.assertEqual(r.status_code, 409, r.text)
        self.assertIn(f"notice {self.notices[0]}", r.json()["detail"])
        r = self.client.post(self._route(0), headers=GESTIONNAIRE, json={"ean13": self.ean})
        self.assertEqual(r.status_code, 409)
        self.assertIn("cette notice", r.json()["detail"])
        self.assertEqual(self._exemplaire(self.ean)["notice_id"], self.notices[0])

    def test_4_profil_non_autorise(self):
        self.assertEqual(self.client.post(self._route(1), headers=CATALOGUEUR,
                                          json={"ean13": self.ean_073}).status_code, 403)
        self.assertEqual(self.client.get(self._route(1), headers=CATALOGUEUR).status_code, 403)
        self.assertEqual(self.client.post(self._route(1), headers=self.jeton,
                                          json={"ean13": self.ean_073}).status_code in (401, 403), True,
                         "un jeton de lecteur n'ouvre pas la route")
        self.assertEqual(self.client.post(self._route(1), json={"ean13": self.ean_073}).status_code, 401)
        self.assertIsNone(self._exemplaire(self.ean_073))
        ex = self._exemplaire(self.ean)
        if ex:
            self.assertEqual(self.client.delete(f"/api/pnb/exemplaires/{ex['id']}/livre-numerique",
                                                headers=CATALOGUEUR).status_code, 403)

    def test_5_synchronisation_retrouve_l_exemplaire(self):
        if not self._exemplaire(self.ean):
            self.client.post(self._route(0), headers=GESTIONNAIRE, json={"ean13": self.ean})
        avant = self._exemplaire(self.ean)
        notices_avant = self._nb_notices()
        titre = {"ean13": self.ean, "titre": "Titre ONIX", "auteur": "Auteur ONIX", "nb_licences": 5,
                 "drm_type": "lcp", "gln_distributor": "3012345678901", "genres": []}
        nouveau = {"ean13": self.ean_onix, "titre": "BANCRAT titre ONIX inconnu", "auteur": "Auteur", "genres": []}
        with mock.patch.object(pnb_service, "get_notices", return_value=["https://hub.test/onix-1.xml"]), \
                mock.patch.object(pnb_service, "download_onix", return_value="<ONIXMessage/>"), \
                mock.patch.object(pnb_service, "parse_onix", return_value=[titre, nouveau]):
            r = self.client.post("/api/pnb/sync?full=1", headers=AGENT)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual((r.json()["titres_crees"], r.json()["titres_maj"]), (1, 1))
        self.assertEqual(self._nb_notices(), notices_avant + 1, "seul le titre inconnu crée sa notice")
        self.assertNotIn(self._exemplaire(self.ean_onix)["notice_id"], self.notices)
        apres = self._exemplaire(self.ean)
        self.assertEqual(apres["id"], avant["id"])
        self.assertEqual(apres["notice_id"], self.notices[0], "la notice choisie par le bibliothécaire reste")
        self.assertEqual((apres["nb_licences"], apres["drm_type"], apres["pnb_gln_distributeur"]),
                         (5, "lcp", "3012345678901"))

    def test_6_parcours_du_lecteur_et_detachement(self):
        if not self._exemplaire(self.ean):
            self.client.post(self._route(0), headers=GESTIONNAIRE, json={"ean13": self.ean})
        ex = self._exemplaire(self.ean)
        # Actualisation des offres en démonstration : licences fictives DEMO-… sur l'exemplaire rattaché.
        self.assertEqual(self.client.post("/api/pnb/offres/actualiser", headers=GESTIONNAIRE).status_code, 200)
        ex = self._exemplaire(self.ean)
        self.assertEqual(ex["pnb_order_line_id"], f"DEMO-{ex['id']}")
        self.assertIsNotNone(ex["pnb_fin_droits"])
        self.assertIsNotNone(ex["pnb_prets_restants"])
        # Le portail propose l'emprunt sur la fiche de la notice dérivée.
        fiche = self.client.get(f"/api/public/catalogue/{self.notices[0]}")
        self.assertEqual(fiche.status_code, 200, fiche.text)
        self.assertTrue(any(e.get("pret_numerique") for e in fiche.json()["exemplaires"]), fiche.text)
        pret = self.client.post("/api/public/pnb/emprunter", headers=self.jeton, json={"exemplaire_id": ex["id"]})
        self.assertEqual(pret.status_code, 200, pret.text)
        self.assertEqual(pret.json()["notice_id"], self.notices[0])
        self.assertEqual(pret.json()["titre"], "BANCRAT titre 0")
        mes = self.client.get("/api/public/pnb/prets", headers=self.jeton).json()
        self.assertEqual([p["id"] for p in mes], [pret.json()["id"]], "Mes livres numériques")
        refus = self.client.delete(f"/api/pnb/exemplaires/{ex['id']}/livre-numerique", headers=GESTIONNAIRE)
        self.assertEqual(refus.status_code, 409, "pas de détachement pendant un prêt")
        self.assertIn("détachez-le après leur retour", refus.json()["detail"], "le refus ne promet aucune attente")
        rendu = self.client.post(f"/api/public/pnb/prets/{pret.json()['id']}/rendre", headers=self.jeton)
        self.assertEqual(rendu.status_code, 200, rendu.text)
        self.assertEqual(rendu.json()["statut"], "rendu")
        self.assertEqual(self.client.get("/api/public/pnb/prets", headers=self.jeton).json(), [])
        detache = self.client.delete(f"/api/pnb/exemplaires/{ex['id']}/livre-numerique", headers=GESTIONNAIRE)
        self.assertEqual(detache.status_code, 200, detache.text)
        self.assertIsNone(self._exemplaire(self.ean))
        cur = self.conn.cursor()
        cur.execute("SELECT COUNT(*) FROM notices WHERE id=%s", (self.notices[0],))
        self.assertEqual(cur.fetchone()[0], 1, "la notice reste")
        cur.execute("SELECT COUNT(*) FROM prets_numeriques WHERE exemplaire_id=%s", (ex["id"],))
        self.assertEqual(cur.fetchone()[0], 1, "l'historique des prêts reste")
        cur.execute("SELECT COUNT(*) FROM audit_securite WHERE action='pnb.detachement' AND acteur_login='banc-gestionnaire-pnb'")
        self.assertGreaterEqual(cur.fetchone()[0], 1)
        cur.close()
        self.assertEqual(self.client.delete(f"/api/pnb/exemplaires/{ex['id']}/livre-numerique",
                                            headers=GESTIONNAIRE).status_code, 404)

    def test_8_perimetre_de_la_bibliotheque_qui_prete(self):
        # Gestionnaire limité à une autre bibliothèque : il ne crée ni ne détache rien dans celle qui prête.
        cur = self.conn.cursor()
        cur.execute("INSERT INTO utilisateurs (login, email, nom, prenom, password_hash, role, permissions, "
                    "sites_access, actif) VALUES ('banc-gestionnaire-ailleurs','banc-ailleurs@example.org','Banc',"
                    "'Ailleurs','!','user','{\"parametres\": true}','[999999]',1)")
        compte = cur.lastrowid
        cur.close()
        self.comptes.append(compte)
        ailleurs = _jeton(compte, "banc-gestionnaire-ailleurs", "user", {"parametres": True})
        r = self.client.post(self._route(1), headers=ailleurs, json={"ean13": self.ean_073})
        self.assertEqual(r.status_code, 403, r.text)
        self.assertIsNone(self._exemplaire(self.ean_073))
        if not self._exemplaire(self.ean):
            self.client.post(self._route(0), headers=GESTIONNAIRE, json={"ean13": self.ean})
        ex = self._exemplaire(self.ean)
        r = self.client.delete(f"/api/pnb/exemplaires/{ex['id']}/livre-numerique", headers=ailleurs)
        self.assertEqual(r.status_code, 403, r.text)
        self.assertIsNotNone(self._exemplaire(self.ean), "l'exemplaire reste")

    def test_9_exemplaire_hors_pnb_qui_porte_l_ean(self):
        # Une ressource numérique cataloguée à la main porte l'EAN en code-barres : ni la
        # synchronisation ni le rattachement n'en font un livre numérique PNB.
        ean = ean_valide("978299990%03d" % 4)
        cur = self.conn.cursor()
        cur.execute("INSERT INTO exemplaires (notice_id, code_barres, type_doc, format_exemplaire, statut, "
                    "note_interne, site_id) VALUES (%s,%s,'numerique','numerique','disponible','Accès Cairn',%s)",
                    (self.notices[2], ean, self.site))
        exemplaire = cur.lastrowid
        cur.close()
        try:
            r = self.client.post(self._route(2), headers=GESTIONNAIRE, json={"ean13": ean})
            self.assertEqual(r.status_code, 409, r.text)
            self.assertIn("pas un livre numérique PNB", r.json()["detail"])
            self.assertEqual(pnb_prets.integrer_titre_onix(self.conn, {"ean13": ean, "titre": "ONIX", "nb_licences": 3,
                                                                       "genres": []}), "ignore")
            ex = self._exemplaire(ean)
            self.assertEqual((ex["id"], ex["note_interne"], ex["nb_licences"]), (exemplaire, "Accès Cairn", None))
            self.assertFalse(pnb_prets.est_pnb(ex))
            # L'actualisation des offres Dilicom ne lui pose pas non plus de ligne de commande.
            cur = self.conn.cursor()
            cur.execute("UPDATE parametres_globaux SET valeur='dilicom' WHERE cle='pnb_mode'")
            cur.close()
            offre = {"ean13": ean, "order_line_id": "OL-BANCRAT", "simultanes": 5, "prets_restants": 40,
                     "fin_droits": "2030-01-01", "gln_distributeur": "3012345678901"}
            with mock.patch.object(pnb_prets, "lire_offres", return_value=[offre]):
                self.assertEqual(pnb_prets.actualiser_offres(self.conn)["exemplaires_mis_a_jour"], 0)
            ex = self._exemplaire(ean)
            self.assertEqual((ex["pnb_order_line_id"], ex["nb_licences"], ex["note_interne"]), (None, None, "Accès Cairn"))
            self.assertFalse(pnb_prets.est_pnb(ex))
            r = self.client.delete(f"/api/pnb/exemplaires/{exemplaire}/livre-numerique", headers=GESTIONNAIRE)
            self.assertEqual(r.status_code, 404, "un exemplaire hors PNB ne se détache pas")
        finally:
            cur = self.conn.cursor()
            cur.execute("DELETE FROM exemplaires WHERE id=%s", (exemplaire,))
            cur.close()

    def test_9b_synchronisation_croise_un_rattachement(self):
        # Le bibliothécaire rattache l'EAN pendant que la synchronisation le lit absent : l'unicité
        # du code-barres refuse l'insertion, la notice minimale disparaît, le titre met à jour
        # l'exemplaire rattaché et la synchronisation continue.
        if not self._exemplaire(self.ean):
            self.client.post(self._route(0), headers=GESTIONNAIRE, json={"ean13": self.ean})
        avant = self._exemplaire(self.ean)
        notices_avant = self._nb_notices()
        vraie = pnb_prets.exemplaire_par_ean
        lectures = []

        def lecture_en_retard(cur, ean):
            lectures.append(ean)
            return None if len(lectures) == 1 else vraie(cur, ean)

        conn = pool.get_connection()
        try:
            with mock.patch.object(pnb_prets, "exemplaire_par_ean", side_effect=lecture_en_retard):
                res = pnb_prets.integrer_titre_onix(conn, {"ean13": self.ean, "titre": "ONIX croisé",
                                                           "nb_licences": 7, "genres": []})
            conn.commit()
        finally:
            conn.close()
        self.assertEqual(res, "maj")
        self.assertEqual(len(lectures), 2)
        self.assertEqual(self._nb_notices(), notices_avant, "aucune notice minimale ne reste")
        apres = self._exemplaire(self.ean)
        self.assertEqual((apres["id"], apres["notice_id"], apres["nb_licences"]), (avant["id"], self.notices[0], 7))

    def test_7_fonctions_ean(self):
        self.assertTrue(pnb_prets.cle_ean_valide("9782070368228"))
        self.assertFalse(pnb_prets.cle_ean_valide("9782070368229"))
        self.assertEqual(pnb_prets.ean_depuis_isbn("2-07-036822-X"), "9782070368228", "ISBN-10 converti en 978")
        self.assertIsNone(pnb_prets.ean_depuis_isbn("2-07-036822-8"), "ISBN-10 à clé fausse")
        self.assertEqual(pnb_prets.ean_depuis_isbn("978-2-07-036822-8"), "9782070368228")


if __name__ == "__main__":
    unittest.main()
