"""Reprise PMB des œuvres et expressions jusqu'au regroupement par œuvre.

Le paquet sort du vrai connecteur PMB (dépôt quadri-migration, variable QUADRI_MIGRATION_DIR,
par défaut /quadri-migration), appliqué au jeu FICTIF de son épreuve test_oeuvres_pmb : une
œuvre, ses expressions française et anglaise, trois manifestations. Le banc déclare sa base
BANCL2W, joue la reprise à blanc, vérifie les entités et les liens, puis vide la base et
rétablit les réglages de la campagne.
Usage : python -m unittest test_reprise_oeuvres
"""
import json
import os
import sys
import tempfile
import time
import unittest

from fastapi.testclient import TestClient

from auth import create_token
from db import pool
from main import app
from migration import fusion, schema

DEPOT = os.getenv("QUADRI_MIGRATION_DIR", "/quadri-migration")
CODE = "BANCL2W"
RACINE = "/api/migration/reprise"
ADMIN = {"Authorization": "Bearer " + create_token({"sub": "1", "login": "banc", "role": "admin_general", "permissions": {}})}


def _paquet(dossier: str) -> str:
    sys.path.insert(0, DEPOT)
    try:
        from connecteurs.pmb.convertir import convertir
        from essais.test_oeuvres_pmb import export_unimarc_partiel, tables_oeuvres
        paquet = convertir(tables_oeuvres(), CODE, "Base de banc des œuvres", unimarc=export_unimarc_partiel(dossier))
        chemin = os.path.join(dossier, f"{CODE}.zip")
        paquet.ecrire_archive(chemin)
        return chemin
    finally:
        sys.path.remove(DEPOT)
        for nom in [m for m in sys.modules if m == "essais" or m.startswith(("essais.", "connecteurs"))]:
            del sys.modules[nom]


def _vider(conn):
    schema.assurer(conn)
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM reprise_bases WHERE code=%s", (CODE,))
    for base in cur.fetchall():
        base["cloturee"] = 0
        fusion.vider(conn, base)
        if base.get("paquet_chemin") and os.path.exists(base["paquet_chemin"]):
            os.remove(base["paquet_chemin"])
        for table in ("reprise_anomalies", "reprise_comptes_rendus", "reprise_correspondances", "reprise_taches"):
            colonne = "base_code" if table == "reprise_anomalies" else "base_id"
            cur.execute(f"DELETE FROM {table} WHERE {colonne}=%s", (base["code"] if colonne == "base_code" else base["id"],))
        cur.execute("DELETE FROM reprise_bases WHERE id=%s", (base["id"],))
    cur.execute("DELETE FROM sites WHERE code=%s", (CODE,))
    conn.commit()
    cur.close()


class RepriseOeuvres(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.path.isdir(os.path.join(DEPOT, "connecteurs")):
            raise unittest.SkipTest(f"dépôt des connecteurs absent de {DEPOT}")
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.conn = pool.get_connection()
        cls.conn._cnx.autocommit = True
        _vider(cls.conn)
        cls.dossier = tempfile.TemporaryDirectory()
        chemin = _paquet(cls.dossier.name)
        cur = cls.conn.cursor()
        cur.execute("SELECT valeur FROM reprise_reglages WHERE cle='campagne'")
        ligne = cur.fetchone()
        cls.reglages_avant = ligne[0] if ligne else None
        cur.execute("INSERT INTO sites (code, nom) VALUES (%s,'Site de banc des œuvres')", (CODE,))
        cls.site = cur.lastrowid
        cur.close()
        r = cls.client.get(RACINE + "/reglages", headers=ADMIN).json()["reglages"]
        r["recouvrement"]["actif"] = False
        r["blanc_montmayeur"]["actif"] = False
        r["dedoublonnage"]["actif"] = False
        r["autorites"]["deriver"] = False
        assert cls.client.put(RACINE + "/reglages", headers=ADMIN, json=r).status_code == 200
        cls.base = cls.client.post(RACINE + "/bases", headers=ADMIN, json={
            "code": CODE, "libelle": "Base de banc des œuvres", "prefixe": CODE, "site_id": cls.site}).json()["id"]
        with open(chemin, "rb") as f:
            assert cls.client.post(f"{RACINE}/bases/{cls.base}/paquet", headers=ADMIN,
                                   files={"fichier": (f"{CODE}.zip", f.read(), "application/zip")}).status_code == 200
        tache = cls.client.post(f"{RACINE}/bases/{cls.base}/lancer", headers=ADMIN,
                                json={"mode": "a_blanc", "confirmer": True}).json()["tache_id"]
        fin = time.time() + 120
        while time.time() < fin:
            t = cls.client.get(f"{RACINE}/taches/{tache}", headers=ADMIN).json()
            if t["statut"] != "en_cours":
                break
            time.sleep(0.2)
        assert t["statut"] == "termine", t
        cls.cr = cls.client.get(f"{RACINE}/comptes-rendus/{t['compte_rendu_id']}", headers=ADMIN).json()

    @classmethod
    def tearDownClass(cls):
        _vider(cls.conn)
        cur = cls.conn.cursor()
        if cls.reglages_avant is None:
            cur.execute("DELETE FROM reprise_reglages WHERE cle='campagne'")
        else:
            cur.execute("UPDATE reprise_reglages SET valeur=%s WHERE cle='campagne'", (cls.reglages_avant,))
        cur.close()
        cls.conn.close()
        cls.dossier.cleanup()

    def _un(self, requete, *params):
        cur = self.conn.cursor(dictionary=True)
        cur.execute(requete, params)
        ligne = cur.fetchone()
        cur.close()
        return ligne

    def _notice(self, source):
        ligne = self._un("SELECT target_id FROM migration_map WHERE entite='notice' AND source_id=%s", f"{CODE}:{source}")
        return ligne["target_id"] if ligne else None

    def _autorite(self, source):
        ligne = self._un("SELECT a.* FROM migration_map m JOIN autorites a ON a.id=m.target_id "
                         "WHERE m.entite='oeuvre' AND m.source_id=%s", f"{CODE}:oeuvre:{source}")
        return ligne

    def test_1_volumes_au_compte_rendu(self):
        v = self.cr["volumes"]
        self.assertEqual(v["oeuvres"]["source"], 4, v.get("oeuvres"))
        self.assertEqual(v["notices_oeuvres"]["charges"], 3, v.get("notices_oeuvres"))

    def test_2_entites_oeuvre_et_expressions(self):
        oeuvre = self._autorite("1")
        self.assertEqual((oeuvre["type_autorite"], oeuvre["entite_lrm"]), ("TU", "oeuvre"))
        self.assertEqual(oeuvre["forme_retenue"], "Maëlle Duponteil -- Le Phare des Cévennes")
        francais, anglais = self._autorite("2"), self._autorite("3")
        for expression, langue in ((francais, "fre"), (anglais, "eng")):
            self.assertEqual(expression["entite_lrm"], "expression")
            self.assertEqual(expression["oeuvre_id"], oeuvre["id"])
            self.assertEqual(expression["langue_expression"], langue)
        self.assertIsNone(self._autorite("4")["oeuvre_id"], "expression orpheline reprise isolée")

    def test_3_manifestations_liees(self):
        oeuvre, francais, anglais = self._autorite("1"), self._autorite("2"), self._autorite("3")
        for source, expression in (("1", francais), ("7", anglais), ("8", francais)):
            lien = self._un("SELECT autorite_id, expression_id, source FROM notice_oeuvre WHERE notice_id=%s", self._notice(source))
            self.assertEqual((lien["autorite_id"], lien["expression_id"], lien["source"]),
                             (oeuvre["id"], expression["id"], "reprise"))
        self.assertIsNone(self._un("SELECT 1 AS x FROM notice_oeuvre WHERE notice_id=%s", self._notice("9")))

    def test_4_regroupement_par_oeuvre(self):
        """Les trois manifestations, traduction comprise, tombent sous la même clé d'œuvre."""
        from services import oeuvres as svc
        from services.work_key import calculer_cle
        cur = self.conn.cursor()
        cles = set()
        for source in ("1", "7", "8"):
            auteur, tu, _tu_id, titre, provenance = svc._axes(cur, self._notice(source))
            self.assertEqual(tu, "Le Phare des Cévennes")
            cles.add(calculer_cle(auteur=auteur, titre_uniforme=tu, titre_propre=titre))
        cur.close()
        self.assertEqual(len(cles), 1, cles)
        self.assertIsNotNone(cles.pop())

    def test_5_vidage_retire_les_entites(self):
        ids = [self._autorite(s)["id"] for s in ("1", "2", "3", "4")]
        cur = self.conn.cursor(dictionary=True)
        cur.execute("SELECT * FROM reprise_bases WHERE id=%s", (self.base,))
        base = cur.fetchone()
        base["cloturee"] = 0
        fusion.vider(self.conn, base)
        marques = ",".join(["%s"] * len(ids))
        cur.execute(f"SELECT COUNT(*) AS n FROM autorites WHERE id IN ({marques})", ids)
        self.assertEqual(cur.fetchone()["n"], 0)
        cur.close()

    def test_6_expression_deja_au_catalogue(self):
        """Un titre uniforme sans nature, de même forme qu'une expression reprise, devient cette expression."""
        cur = self.conn.cursor(dictionary=True)
        cur.execute("INSERT INTO autorites (type_autorite, statut, forme_retenue) VALUES ('TU','validee',%s)",
                    ("Maëlle Duponteil -- Le Phare des Cévennes -- eng",))
        existante = cur.lastrowid
        try:
            tache = self.client.post(f"{RACINE}/bases/{self.base}/lancer", headers=ADMIN,
                                     json={"mode": "a_blanc", "confirmer": True}).json()["tache_id"]
            fin = time.time() + 120
            while time.time() < fin:
                t = self.client.get(f"{RACINE}/taches/{tache}", headers=ADMIN).json()
                if t["statut"] != "en_cours":
                    break
                time.sleep(0.2)
            self.assertEqual(t["statut"], "termine", t)
            oeuvre = self._autorite("1")
            cur.execute("SELECT entite_lrm, oeuvre_id FROM autorites WHERE id=%s", (existante,))
            self.assertEqual(cur.fetchone(), {"entite_lrm": "expression", "oeuvre_id": oeuvre["id"]})
            reponse = self.client.get(f"/api/catalogue/oeuvres/{oeuvre['id']}", headers=ADMIN).json()
            self.assertIn(existante, [e["id"] for e in reponse["expressions"]], "l'expression paraît sous son œuvre")
        finally:
            # L'expression du banc d'abord : tant qu'elle désigne l'œuvre reprise, le vidage garde l'œuvre.
            cur.execute("UPDATE notice_oeuvre SET expression_id=NULL WHERE expression_id=%s", (existante,))
            cur.execute("DELETE FROM autorites WHERE id=%s", (existante,))
            cur.execute("SELECT * FROM reprise_bases WHERE id=%s", (self.base,))
            base = cur.fetchone()
            base["cloturee"] = 0
            fusion.vider(self.conn, base)
            cur.close()


if __name__ == "__main__":
    unittest.main()
