"""Catalogage au modèle LRM : œuvre, expression, manifestation, points d'accès 506/507 et 576/577.

Le banc crée ses notices et ses autorités, titres préfixés BANCLRM, joue le parcours par l'API
de l'espace professionnel, puis retire ses lignes.
Usage : python -m unittest test_lrm_catalogage
"""
import unittest

from fastapi.testclient import TestClient

from auth import create_token
from db import pool
from main import app

CATALOGUEUR = {"Authorization": "Bearer " + create_token(
    {"sub": "1", "login": "banc-lrm", "role": "admin_general", "permissions": {}})}
SANS_DROIT = {"Authorization": "Bearer " + create_token(
    {"sub": "1", "login": "banc-lrm-pret", "role": "user", "permissions": {"circulation": True}})}


class CatalogageLrm(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.conn = pool.get_connection()
        cls.conn._cnx.autocommit = True
        cls.notices = []
        cur = cls.conn.cursor()
        for titre in ("BANCLRM Le Phare", "BANCLRM The Lighthouse", "BANCLRM Chronique anonyme"):
            cur.execute("INSERT INTO notices (type_doc, statut) VALUES ('monographie','valide')")
            notice = cur.lastrowid
            cur.execute("INSERT INTO zones (notice_id, code, ind1, ind2, position) VALUES (%s,'200','1',' ',1)", (notice,))
            cur.execute("INSERT INTO sous_zones (zone_id, code, valeur, position) VALUES (%s,'a',%s,0)", (cur.lastrowid, titre))
            cls.notices.append(notice)
        cur.close()

    @classmethod
    def tearDownClass(cls):
        cur = cls.conn.cursor()
        marques = ",".join(["%s"] * len(cls.notices))
        cur.execute(f"DELETE FROM notice_oeuvre WHERE notice_id IN ({marques})", cls.notices)
        cur.execute(f"DELETE sz FROM sous_zones sz JOIN zones z ON z.id=sz.zone_id WHERE z.notice_id IN ({marques})", cls.notices)
        cur.execute(f"DELETE FROM zones WHERE notice_id IN ({marques})", cls.notices)
        cur.execute(f"DELETE FROM notices WHERE id IN ({marques})", cls.notices)
        cur.execute("DELETE FROM autorites WHERE type_autorite='TU' AND forme_retenue LIKE '%%BANCLRM%%' AND entite_lrm='expression'")
        cur.execute("DELETE FROM autorites WHERE type_autorite='TU' AND forme_retenue LIKE '%%BANCLRM%%'")
        cur.close()
        cls.conn.close()

    def _zones(self, notice_id):
        cur = self.conn.cursor()
        cur.execute("SELECT z.code, s.code, s.valeur FROM zones z JOIN sous_zones s ON s.zone_id=z.id "
                    "WHERE z.notice_id=%s AND z.code IN ('506','507','576','577') ORDER BY z.code, s.position", (notice_id,))
        sortie = {}
        for zone, sous, valeur in cur.fetchall():
            sortie.setdefault(zone, {})[sous] = valeur
        cur.close()
        return sortie

    def test_1_oeuvre_a_auteur_et_deux_expressions(self):
        original, traduction, _ = self.notices
        r = self.client.put(f"/api/catalogue/notices/{original}/lrm", headers=CATALOGUEUR, json={
            "oeuvre": {"titre": "BANCLRM Le Phare des Cévennes", "auteur": "Duponteil, Maëlle", "date": "2019", "forme": "Roman"},
            "expression": {"langue": "fre", "contenu": "texte"}})
        self.assertEqual(r.status_code, 200, r.text)
        oeuvre = r.json()["oeuvre"]
        self.assertEqual(oeuvre["entite_lrm"], "oeuvre")
        self.assertEqual(r.json()["zones_ecrites"], ["576", "577"])
        zones = self._zones(original)
        self.assertEqual((zones["576"]["a"], zones["576"]["b"], zones["576"]["t"]),
                         ("Duponteil", "Maëlle", "BANCLRM Le Phare des Cévennes"))
        self.assertEqual(zones["576"]["3"], str(oeuvre["id"]))
        self.assertEqual((zones["577"]["m"], zones["577"]["3"]), ("fre", str(r.json()["expression"]["id"])))
        # La traduction : même œuvre, choisie dans la liste, nouvelle expression.
        trouvees = self.client.get("/api/catalogue/oeuvres", headers=CATALOGUEUR, params={"q": "BANCLRM Le Phare"}).json()
        self.assertIn(oeuvre["id"], [o["id"] for o in trouvees])
        r2 = self.client.put(f"/api/catalogue/notices/{traduction}/lrm", headers=CATALOGUEUR, json={
            "oeuvre_id": oeuvre["id"], "expression": {"langue": "eng"}})
        self.assertEqual(r2.status_code, 200, r2.text)
        arbre = self.client.get(f"/api/catalogue/oeuvres/{oeuvre['id']}", headers=CATALOGUEUR).json()
        self.assertEqual(sorted(e["langue_expression"] for e in arbre["expressions"]), ["eng", "fre"])
        par_langue = {e["langue_expression"]: [m["notice_id"] for m in e["manifestations"]] for e in arbre["expressions"]}
        self.assertEqual(par_langue, {"fre": [original], "eng": [traduction]})
        # Rejouer le même lien remplace les points d'accès sans les doubler.
        self.client.put(f"/api/catalogue/notices/{traduction}/lrm", headers=CATALOGUEUR, json={
            "oeuvre_id": oeuvre["id"], "expression_id": r2.json()["expression"]["id"]})
        cur = self.conn.cursor()
        cur.execute("SELECT COUNT(*) FROM zones WHERE notice_id=%s AND code IN ('576','577')", (traduction,))
        self.assertEqual(cur.fetchone()[0], 2)
        cur.close()

    def test_2_oeuvre_anonyme_en_506_507(self):
        anonyme = self.notices[2]
        r = self.client.put(f"/api/catalogue/notices/{anonyme}/lrm", headers=CATALOGUEUR, json={
            "oeuvre": {"titre": "BANCLRM Chronique du plateau"}, "expression": {"version": "version abrégée"}})
        self.assertEqual(r.status_code, 200, r.text)
        zones = self._zones(anonyme)
        self.assertEqual(set(zones), {"506", "507"})
        self.assertEqual(zones["507"]["q"], "version abrégée")
        lu = self.client.get(f"/api/catalogue/notices/{anonyme}/lrm", headers=CATALOGUEUR).json()
        self.assertEqual(lu["expression"]["version_expression"], "version abrégée")

    def test_3_refus(self):
        original, _, anonyme = self.notices
        lien = self.client.get(f"/api/catalogue/notices/{anonyme}/lrm", headers=CATALOGUEUR).json()
        autre = self.client.put(f"/api/catalogue/notices/{original}/lrm", headers=CATALOGUEUR, json={
            "oeuvre_id": self.client.get(f"/api/catalogue/notices/{original}/lrm", headers=CATALOGUEUR).json()["oeuvre"]["id"],
            "expression_id": lien["expression"]["id"]})
        self.assertEqual(autre.status_code, 400, "une expression d'une autre œuvre est refusée")
        vide = self.client.put(f"/api/catalogue/notices/{original}/lrm", headers=CATALOGUEUR, json={
            "oeuvre": {"titre": "BANCLRM Sans précision"}, "expression": {}})
        self.assertEqual(vide.status_code, 400, "une expression se distingue par quelque chose")
        self.assertEqual(self.client.put(f"/api/catalogue/notices/{original}/lrm", headers=SANS_DROIT,
                                         json={"oeuvre": {"titre": "BANCLRM x"}}).status_code, 403)

    def test_3b_le_recalcul_garde_le_lien_saisi(self):
        from services import oeuvres
        original = self.notices[0]
        avant = self.client.get(f"/api/catalogue/notices/{original}/lrm", headers=CATALOGUEUR).json()
        self.assertEqual(avant["source"], "saisi")
        cur = self.conn.cursor()
        cur.execute("SELECT notice_id FROM notice_oeuvre WHERE source IN ('saisi','reprise')")
        self.assertIn(original, [r[0] for r in cur.fetchall()])
        cur.close()
        # Une 500 et une 700 donneraient au recalcul une autre œuvre : le lien saisi doit rester.
        cur = self.conn.cursor()
        for code, sous in (("500", [("a", "BANCLRM Autre titre")]), ("700", [("a", "Autre"), ("b", "Auteur")])):
            cur.execute("INSERT INTO zones (notice_id, code, ind1, ind2, position) VALUES (%s,%s,' ',' ',50)", (original, code))
            zone = cur.lastrowid
            for rang, (c, v) in enumerate(sous):
                cur.execute("INSERT INTO sous_zones (zone_id, code, valeur, position) VALUES (%s,%s,%s,%s)", (zone, c, v, rang))
        cur.close()
        oeuvres.backfill(self.conn, notice_ids=[original])
        apres = self.client.get(f"/api/catalogue/notices/{original}/lrm", headers=CATALOGUEUR).json()
        self.assertEqual((apres["source"], apres["oeuvre"]["id"]), ("saisi", avant["oeuvre"]["id"]))

    def test_4_detacher(self):
        anonyme = self.notices[2]
        self.assertEqual(self.client.delete(f"/api/catalogue/notices/{anonyme}/lrm", headers=CATALOGUEUR).status_code, 204)
        self.assertEqual(self._zones(anonyme), {})
        self.assertIsNone(self.client.get(f"/api/catalogue/notices/{anonyme}/lrm", headers=CATALOGUEUR).json()["oeuvre"])


if __name__ == "__main__":
    unittest.main()
