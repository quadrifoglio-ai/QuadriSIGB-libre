"""Fonctionnement en réseau, joué par l'API sur la base de l'instance de banc.

Deux bibliothèques, trois agents : A limité à la première, B limité à la seconde, et un
agent sans liste de sites, qui se comporte comme sur une instance à site unique. Le banc
crée ses lignes avec le préfixe BRES et les retire à la fin.

Usage : docker exec quadrisigb-api python -m unittest test_reseau_bibliotheques
"""
import json
import re
import unittest
import uuid
from datetime import date, timedelta

from fastapi.testclient import TestClient

import garde_perimetre
from auth import MODULES, create_token
from db import pool
from main import app
from services import cartes_lecteur, code_barres, perimetre, regles_pret, tarifs_abonnement

def scheduler_module():
    import scheduler
    return scheduler


JETON = uuid.uuid4().hex[:6].upper()
ADMIN = {"Authorization": "Bearer " + create_token(
    {"sub": "1", "login": "banc", "role": "admin_general", "permissions": {}})}


def _entete(uid, login):
    return {"Authorization": "Bearer " + create_token(
        {"sub": str(uid), "login": login, "role": "user", "permissions": {m: True for m in MODULES}})}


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
                        (f"BR{rang}{JETON}", f"BRES site {rang} {JETON}"))
            cls.sites.append(cur.lastrowid)
        cls.site_a, cls.site_b = cls.sites
        cls.comptes = []
        cls.a = cls._agent(cur, "a", [cls.site_a])
        cls.b = cls._agent(cur, "b", [cls.site_b])
        cls.libre = cls._agent(cur, "l", [])
        cur.execute("INSERT INTO notices () VALUES ()")
        cls.notice = cur.lastrowid
        cls.usagers, cls.exemplaires, cls.commandes, cls.fournisseurs = [], [], [], []
        cls.enveloppes, cls.abonnements, cls.regles, cls.statuts, cls.acq_notices = [], [], [], [], []
        cls.factures = []
        cls.reglages_initiaux = cls._lire_reglages(cur)

    @classmethod
    def _lire_reglages(cls, cur):
        cur.execute("SELECT cle, valeur FROM parametres_globaux WHERE cle LIKE 'reseau\\_%'")
        return dict(cur.fetchall())

    @classmethod
    def _agent(cls, cur, nom, sites):
        login = f"bres_{nom}_{JETON}".lower()
        cur.execute("INSERT INTO utilisateurs (login, email, nom, prenom, password_hash, role, permissions, actif, sites_access) "
                    "VALUES (%s,%s,'BRES','Agent','x','user',%s,1,%s)",
                    (login, f"{login}@exemple.invalid", json.dumps({m: True for m in MODULES}), json.dumps(sites)))
        uid = cur.lastrowid
        cls.comptes.append(uid)
        return _entete(uid, login)

    @classmethod
    def tearDownClass(cls):
        cur = cls.conn.cursor()
        for cle, valeur in cls.reglages_initiaux.items():
            cur.execute("UPDATE parametres_globaux SET valeur=%s WHERE cle=%s", (valeur, cle))
        def retirer(requete, ids):
            for i in ids:
                cur.execute(requete, (i,))
        retirer("DELETE FROM acq_facture_lignes WHERE facture_id=%s", cls.factures)
        retirer("DELETE FROM acq_factures WHERE id=%s", cls.factures)
        retirer("DELETE FROM acq_lignes_commande WHERE commande_id=%s", cls.commandes)
        retirer("DELETE FROM acq_facture_lignes WHERE commande_id=%s", cls.commandes)
        retirer("DELETE FROM acq_commandes WHERE id=%s", cls.commandes)
        retirer("DELETE FROM acq_notices WHERE id=%s", cls.acq_notices)
        retirer("DELETE FROM acq_fournisseurs WHERE id=%s", cls.fournisseurs)
        retirer("DELETE FROM poldoc_mouvements WHERE source_id=%s", cls.enveloppes)
        retirer("DELETE FROM poldoc_mouvements WHERE cible_id=%s", cls.enveloppes)
        retirer("DELETE FROM poldoc_enveloppes WHERE id=%s", cls.enveloppes)
        retirer("DELETE FROM regles_circulation WHERE id=%s", cls.regles)
        retirer("DELETE FROM circulation_log WHERE usager_id=%s", cls.usagers)
        retirer("DELETE FROM prets WHERE usager_id=%s", cls.usagers)
        cur.execute("SELECT id FROM exemplaires WHERE notice_id=%s", (cls.notice,))
        for (identifiant,) in cur.fetchall():
            cur.execute("DELETE FROM prets WHERE exemplaire_id=%s", (identifiant,))
            cur.execute("DELETE FROM circulation_log WHERE exemplaire_id=%s", (identifiant,))
        cur.execute("DELETE FROM exemplaires WHERE notice_id=%s", (cls.notice,))
        cur.execute("DELETE FROM notices WHERE id=%s", (cls.notice,))
        retirer("DELETE FROM usager_cartes WHERE usager_id=%s", cls.usagers)
        retirer("DELETE FROM usagers WHERE id=%s", cls.usagers)
        retirer("DELETE FROM abonnement_tarifs WHERE type_abonnement_id=%s", cls.abonnements)
        retirer("DELETE FROM types_abonnement WHERE id=%s", cls.abonnements)
        for famille, code in cls.statuts:
            cur.execute("DELETE FROM exemplaire_statuts WHERE famille=%s AND code=%s", (famille, code))
        retirer("DELETE FROM utilisateurs WHERE id=%s", cls.comptes)
        retirer("DELETE FROM sites WHERE id=%s", cls.sites)
        cls.conn.close()

    # ── Outils ───────────────────────────────────────────────────────────────
    def _reglages(self, **valeurs):
        actuels = self.client.get("/api/reseau/reglages", headers=ADMIN).json()
        corps = {k: actuels[k] for k in ("acquisitions_mode", "usagers_visibilite", "quota_pret")}
        corps.update(valeurs)
        r = self.client.put("/api/reseau/reglages", json=corps, headers=ADMIN)
        self.assertEqual(r.status_code, 200, r.text)

    def _fournisseur(self, entete=ADMIN, **corps):
        r = self.client.post("/api/acquisitions/fournisseurs",
                             json={"nom": f"BRES four {uuid.uuid4().hex[:6]}", **corps}, headers=entete)
        self.assertEqual(r.status_code, 201, r.text)
        self.fournisseurs.append(r.json()["id"])
        return r.json()["id"]

    def _commande(self, entete, fournisseur, **corps):
        r = self.client.post("/api/acquisitions/commandes", json={"fournisseur_id": fournisseur, **corps}, headers=entete)
        self.assertEqual(r.status_code, 201, r.text)
        self.commandes.append(r.json()["id"])
        return r.json()

    def _usager(self, site=None, **colonnes):
        cur = self.conn.cursor()
        numero = f"BRES{uuid.uuid4().hex[:10]}"
        champs = {"numero": numero, "nom": "BRES", "actif": 1, "site_id": site, **colonnes}
        cur.execute(f"INSERT INTO usagers ({','.join(champs)}) VALUES ({','.join(['%s'] * len(champs))})",
                    list(champs.values()))
        self.usagers.append(cur.lastrowid)
        cur.close()
        return self.usagers[-1], numero

    def _exemplaire(self, site, **colonnes):
        cur = self.conn.cursor()
        code = f"BRX{uuid.uuid4().hex[:12]}"
        champs = {"notice_id": self.notice, "code_barres": code, "statut": "disponible",
                  "pret_possible": 1, "reservable": 1, "site_id": site, **colonnes}
        cur.execute(f"INSERT INTO exemplaires ({','.join(champs)}) VALUES ({','.join(['%s'] * len(champs))})",
                    list(champs.values()))
        cur.close()
        return cur.lastrowid, code

    def _abonnement(self, **corps):
        r = self.client.post("/api/admin/abonnements", json={"nom": f"BRES abo {uuid.uuid4().hex[:6]}", **corps}, headers=ADMIN)
        self.assertEqual(r.status_code, 201, r.text)
        self.abonnements.append(r.json()["id"])
        return r.json()["id"]

    def _regle(self, **corps):
        r = self.client.post("/api/regles-circulation", json=corps, headers=ADMIN)
        self.assertEqual(r.status_code, 201, r.text)
        self.regles.append(r.json()["id"])
        return r.json()["id"]

    def _pret(self, code, usager, site, entete=ADMIN):
        return self.client.post("/api/circulation/pret",
                                json={"code_barres": code, "usager_id": usager, "site_pret_id": site}, headers=entete)


class Acquisitions(Base):
    def test_une_commande_reste_invisible_des_autres_bibliotheques(self):
        four = self._fournisseur()
        cmd = self._commande(self.a, four)
        self.assertEqual(cmd["site_id"], self.site_a, "un agent à site unique n'a pas à préciser sa bibliothèque")

        ids_a = [c["id"] for c in self.client.get("/api/acquisitions/commandes", headers=self.a).json()]
        ids_b = [c["id"] for c in self.client.get("/api/acquisitions/commandes", headers=self.b).json()]
        ids_admin = [c["id"] for c in self.client.get("/api/acquisitions/commandes", headers=ADMIN).json()]
        self.assertIn(cmd["id"], ids_a)
        self.assertNotIn(cmd["id"], ids_b)
        self.assertIn(cmd["id"], ids_admin)
        filtrees = self.client.get("/api/acquisitions/commandes", params={"site_id": self.site_b}, headers=ADMIN).json()
        self.assertNotIn(cmd["id"], [c["id"] for c in filtrees], "le filtre par bibliothèque doit agir")

        # La fiche, ses lignes et ses actions sont fermées à l'autre bibliothèque.
        cid = cmd["id"]
        self.assertEqual(self.client.get(f"/api/acquisitions/commandes/{cid}", headers=self.a).status_code, 200)
        self.assertEqual(self.client.get(f"/api/acquisitions/commandes/{cid}", headers=self.b).status_code, 403)
        self.assertEqual(self.client.put(f"/api/acquisitions/commandes/{cid}", json={"fournisseur_id": four},
                                         headers=self.b).status_code, 403)
        self.assertEqual(self.client.post(f"/api/acquisitions/commandes/{cid}/envoyer", headers=self.b).status_code, 403)
        self.assertEqual(self.client.post(f"/api/acquisitions/commandes/{cid}/lignes",
                                          json={"acq_notice_id": 1, "prix_unitaire": 1}, headers=self.b).status_code, 403)

        an = self.client.post("/api/acquisitions/notices", json={"titre": "BRES titre"}, headers=self.a)
        self.assertEqual(an.status_code, 201, an.text)
        self.acq_notices.append(an.json()["id"])
        ligne = self.client.post(f"/api/acquisitions/commandes/{cid}/lignes",
                                 json={"acq_notice_id": an.json()["id"], "prix_unitaire": 12.5}, headers=self.a).json()["lignes"][0]
        self.assertEqual(self.client.post(f"/api/acquisitions/lignes/{ligne['id']}/annuler", headers=self.b).status_code, 403)
        self.assertEqual(self.client.delete(f"/api/acquisitions/lignes/{ligne['id']}", headers=self.b).status_code, 403)

        vus_b = self.client.get("/api/acquisitions/notices", params={"q": "BRES titre"}, headers=self.b).json()
        self.assertNotIn(an.json()["id"], [n["id"] for n in vus_b])

    def test_on_ne_cree_rien_pour_une_autre_bibliotheque(self):
        four = self._fournisseur()
        r = self.client.post("/api/acquisitions/commandes", json={"fournisseur_id": four, "site_id": self.site_b}, headers=self.a)
        self.assertEqual(r.status_code, 403)
        r = self.client.post("/api/poldoc/enveloppes", json={"nom": "BRES", "annee": 2031, "site_id": self.site_b}, headers=self.a)
        self.assertEqual(r.status_code, 403)

    def test_fournisseur_propre_ou_commun(self):
        commun = self._fournisseur()
        propre_a = self._fournisseur(self.a)
        vus_b = [f["id"] for f in self.client.get("/api/acquisitions/fournisseurs", headers=self.b).json()]
        self.assertIn(commun, vus_b)
        self.assertNotIn(propre_a, vus_b)
        self.assertEqual(self.client.put(f"/api/acquisitions/fournisseurs/{propre_a}", json={"nom": "x"}, headers=self.b).status_code, 403)
        self.assertEqual(self.client.delete(f"/api/acquisitions/fournisseurs/{commun}", headers=self.a).status_code, 403,
                         "un fournisseur commun ne se modifie pas depuis une seule bibliothèque")
        r = self.client.post("/api/acquisitions/commandes", json={"fournisseur_id": propre_a}, headers=self.b)
        self.assertEqual(r.status_code, 403, "une commande ne vise pas le fournisseur d'une autre bibliothèque")

    def test_budget_propre_a_chaque_bibliotheque(self):
        annee = 2031
        def creer(entete, nom):
            r = self.client.post("/api/poldoc/enveloppes", json={"nom": nom, "annee": annee, "montant_cible": 1000}, headers=entete)
            self.assertEqual(r.status_code, 201, r.text)
            self.enveloppes.append(r.json()["id"])
            return r.json()
        env_a, env_b = creer(self.a, "BRES budget A"), creer(self.b, "BRES budget B")
        self.assertEqual(env_a["site_id"], self.site_a)
        vus = [e["id"] for e in self.client.get("/api/poldoc/enveloppes", params={"annee": annee}, headers=self.a).json()["flat"]]
        self.assertIn(env_a["id"], vus)
        self.assertNotIn(env_b["id"], vus)
        self.assertEqual(self.client.get(f"/api/poldoc/enveloppes/{env_b['id']}", headers=self.a).status_code, 403)
        self.assertEqual(self.client.delete(f"/api/poldoc/enveloppes/{env_b['id']}", headers=self.a).status_code, 403)
        synthese = self.client.get(f"/api/poldoc/synthese/{annee}", headers=self.a).json()
        self.assertEqual(synthese["budget_total_cible"], 1000.0, "l'état des comptes ne porte que sur ce budget")
        admin = self.client.get(f"/api/poldoc/synthese/{annee}", params={"site_id": self.site_a}, headers=ADMIN).json()
        self.assertEqual(admin["nb_enveloppes"], 1, "le filtre par bibliothèque doit agir")
        r = self.client.post("/api/poldoc/transferts", json={"source_id": env_a["id"], "cible_id": env_b["id"],
                                                              "montant": 10, "note": "BRES"}, headers=self.a)
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.client.post(f"/api/poldoc/exercices/{annee}/clore", headers=self.a).status_code, 403,
                         "un exercice engage tout le réseau")

        # L'engagé d'un budget propre ne compte que les commandes de sa bibliothèque.
        four = self._fournisseur()
        cmd = self._commande(self.b, four)
        an = self.client.post("/api/acquisitions/notices", json={"titre": "BRES engage"}, headers=self.b).json()
        self.acq_notices.append(an["id"])
        self.client.post(f"/api/acquisitions/commandes/{cmd['id']}/lignes",
                         json={"acq_notice_id": an["id"], "prix_unitaire": 50}, headers=self.b)
        cur = self.conn.cursor()
        cur.execute("UPDATE acq_commandes SET statut='envoyee', date_commande=%s WHERE id=%s", (f"{annee}-03-01", cmd["id"]))
        cur.close()
        lu_a = self.client.get(f"/api/poldoc/enveloppes/{env_a['id']}", headers=self.a).json()
        lu_b = self.client.get(f"/api/poldoc/enveloppes/{env_b['id']}", headers=self.b).json()
        self.assertEqual(lu_a["execution"]["engage"], 0)
        self.assertGreaterEqual(lu_b["execution"]["engage"], 50)

    def test_facture_et_statistiques_cloisonnees(self):
        four = self._fournisseur()
        cmd_a = self._commande(self.a, four)
        r = self.client.post("/api/acquisitions/factures",
                             json={"fournisseur_id": four, "numero_facture": "BRES1", "montant_total": 10,
                                   "commande_ids": [cmd_a["id"]]}, headers=self.b)
        self.assertEqual(r.status_code, 403)
        r = self.client.post("/api/acquisitions/factures",
                             json={"fournisseur_id": four, "numero_facture": "BRES2", "montant_total": 10,
                                   "date_facture": date.today().isoformat(), "commande_ids": [cmd_a["id"]]}, headers=self.a)
        self.assertEqual(r.status_code, 201, r.text)
        self.factures.append(r.json()["id"])
        self.assertIn(r.json()["id"], [f["id"] for f in self.client.get("/api/acquisitions/factures", headers=self.a).json()])
        self.assertNotIn(r.json()["id"], [f["id"] for f in self.client.get("/api/acquisitions/factures", headers=self.b).json()])
        self.assertEqual(self.client.get("/api/acquisitions/stats", headers=self.a).json()["depense"], 10.0)
        self.assertEqual(self.client.get("/api/acquisitions/stats", headers=self.b).json()["depense"], 0.0)

    def test_bascule_vers_la_gestion_groupee(self):
        four = self._fournisseur(self.a)
        cmd = self._commande(self.a, four)
        self._reglages(acquisitions_mode="groupe")
        try:
            self.assertEqual(self.client.get(f"/api/acquisitions/commandes/{cmd['id']}", headers=self.b).status_code, 200)
            self.assertIn(cmd["id"], [c["id"] for c in self.client.get("/api/acquisitions/commandes", headers=self.b).json()])
            self.assertIn(four, [f["id"] for f in self.client.get("/api/acquisitions/fournisseurs", headers=self.b).json()])
            self.assertEqual(self.client.put(f"/api/acquisitions/commandes/{cmd['id']}",
                                             json={"fournisseur_id": four, "site_id": self.site_a}, headers=self.b).status_code, 200)
            self.assertEqual(self.client.get("/api/reseau/perimetre", headers=self.b).json()["acquisitions_cloisonnees"], False)
        finally:
            self._reglages(acquisitions_mode="autonome")
        self.assertEqual(self.client.get(f"/api/acquisitions/commandes/{cmd['id']}", headers=self.b).status_code, 403)

    def test_un_mode_inconnu_est_refuse(self):
        r = self.client.put("/api/reseau/reglages", json={"acquisitions_mode": "autre", "usagers_visibilite": "reseau"}, headers=ADMIN)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.client.put("/api/reseau/reglages", json={"acquisitions_mode": "groupe", "usagers_visibilite": "reseau"},
                                         headers=self.a).status_code, 403)


class Usagers(Base):
    def test_liste_du_reseau_ou_de_la_bibliotheque_connectee(self):
        ua, _ = self._usager(self.site_a)
        ub, _ = self._usager(self.site_b)
        tous = [u["id"] for u in self.client.get("/api/usagers", params={"q": "BRES", "limit": 500}, headers=self.a).json()["items"]]
        self.assertIn(ua, tous)
        self.assertIn(ub, tous, "en réseau, l'agent voit tous les abonnés")
        site = [u["id"] for u in self.client.get("/api/usagers", params={"q": "BRES", "limit": 500, "site_id": self.site_a}, headers=self.a).json()["items"]]
        self.assertIn(ua, site)
        self.assertNotIn(ub, site, "le filtre de la bibliothèque connectée doit agir")

    def test_ecriture_limitee_a_sa_bibliotheque(self):
        ub, _ = self._usager(self.site_b)
        self.assertEqual(self.client.get(f"/api/usagers/{ub}", headers=self.a).status_code, 200)
        corps = {"nom": "BRES"}
        self.assertEqual(self.client.put(f"/api/usagers/{ub}", json=corps, headers=self.a).status_code, 403)
        self.assertEqual(self.client.post(f"/api/usagers/{ub}/renouveler", headers=self.a).status_code, 403)
        self.assertEqual(self.client.delete(f"/api/usagers/{ub}", headers=self.a).status_code, 403)
        self.assertEqual(self.client.put(f"/api/usagers/{ub}", json=corps, headers=self.b).status_code, 200)
        lu = self.client.get(f"/api/usagers/{ub}", headers=ADMIN).json()
        self.assertEqual(lu["site_id"], self.site_b, "enregistrer une fiche sans site ne doit pas effacer le rattachement")

    def test_visibilite_reduite_a_la_bibliotheque(self):
        ua, _ = self._usager(self.site_a)
        ub, _ = self._usager(self.site_b)
        self._reglages(usagers_visibilite="site")
        try:
            vus = [u["id"] for u in self.client.get("/api/usagers", params={"q": "BRES", "limit": 500}, headers=self.a).json()["items"]]
            self.assertIn(ua, vus)
            self.assertNotIn(ub, vus)
            self.assertEqual(self.client.get(f"/api/usagers/{ub}", headers=self.a).status_code, 403)
            self.assertEqual(self.client.get(f"/api/usagers/{ub}/historique-prets", headers=self.a).status_code, 403)
            self.assertEqual(self.client.get(f"/api/circulation/prets/usager/{ub}", headers=self.a).status_code, 403)
            self.assertEqual(self.client.get(f"/api/reservations/usager/{ub}", headers=self.a).status_code, 403)
            self.assertEqual(self.client.get(f"/api/usagers/{ua}", headers=self.a).status_code, 200)
            # L'agent sans liste de sites et l'administrateur ne perdent rien.
            self.assertEqual(self.client.get(f"/api/usagers/{ub}", headers=self.libre).status_code, 200)
            self.assertEqual(self.client.get(f"/api/usagers/{ub}", headers=ADMIN).status_code, 200)
        finally:
            self._reglages(usagers_visibilite="reseau")

    def test_inscription_rattachee_a_la_bibliotheque(self):
        r = self.client.post("/api/usagers", json={"nom": "BRES inscrit"}, headers=self.a)
        self.assertEqual(r.status_code, 201, r.text)
        self.usagers.append(r.json()["id"])
        self.assertEqual(r.json()["site_id"], self.site_a)
        r = self.client.post("/api/usagers", json={"nom": "BRES", "site_id": self.site_b}, headers=self.a)
        self.assertEqual(r.status_code, 403)

    def test_export_des_lecteurs_borne(self):
        ua, numero_a = self._usager(self.site_a)
        ub, numero_b = self._usager(self.site_b)
        r = self.client.post("/api/export/usagers", json={"fields": ["numero"], "format": "csv",
                                                          "filters": {"search": "BRES"}}, headers=self.a)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn(numero_a, r.text)
        self.assertNotIn(numero_b, r.text)


class Exemplaires(Base):
    def test_lecture_commune_gestion_propre(self):
        ex_b, _ = self._exemplaire(self.site_b)
        self.assertEqual(self.client.get(f"/api/exemplaires/{ex_b}", headers=self.a).status_code, 200)
        corps = {"statut": "disponible", "site_id": self.site_b}
        self.assertEqual(self.client.put(f"/api/exemplaires/{ex_b}", json=corps, headers=self.a).status_code, 403)
        self.assertEqual(self.client.patch(f"/api/exemplaires/{ex_b}/statut", params={"statut": "perdue"}, headers=self.a).status_code, 403)
        self.assertEqual(self.client.delete(f"/api/exemplaires/{ex_b}", headers=self.a).status_code, 403)
        self.assertEqual(self.client.patch(f"/api/exemplaires/{ex_b}/statut", params={"statut": "perdue"}, headers=self.b).status_code, 200)
        self.assertEqual(self.client.post(f"/api/exemplaires/notice/{self.notice}", json={"site_id": self.site_b, "statut": "disponible"},
                                          headers=self.a).status_code, 403)
        self.assertEqual(self.client.patch(f"/api/exemplaires/{ex_b}/statut", params={"statut": "disponible"}, headers=self.libre).status_code, 200)

    def _panier(self, uid_entete, item):
        r = self.client.post("/api/paniers", json={"nom": f"BRES {uuid.uuid4().hex[:6]}", "type_entite": "exemplaire"}, headers=uid_entete)
        self.assertIn(r.status_code, (200, 201), r.text)
        pid = r.json()["id"]
        cur = self.conn.cursor()
        cur.execute("INSERT INTO panier_items (panier_id, item_id) VALUES (%s,%s)", (pid, item))
        cur.close()
        return pid

    def test_lot_refuse_hors_perimetre(self):
        ex_b, _ = self._exemplaire(self.site_b)
        pid = self._panier(self.a, ex_b)
        try:
            r = self.client.post(f"/api/paniers/{pid}/actions", json={"action": "set_statut", "params": {"valeur": "perdue"}}, headers=self.a)
            self.assertEqual(r.status_code, 403, r.text)
            cur = self.conn.cursor()
            cur.execute("SELECT statut FROM exemplaires WHERE id=%s", (ex_b,))
            self.assertEqual(cur.fetchone()[0], "disponible")
            cur.close()
        finally:
            cur = self.conn.cursor()
            cur.execute("DELETE FROM panier_items WHERE panier_id=%s", (pid,))
            cur.execute("DELETE FROM paniers WHERE id=%s", (pid,))
            cur.close()


class CorrectionPlanifiee(Base):
    def test_execution_differee_bornee_au_perimetre_actuel(self):
        """Le lot se recontrôle à l'échéance : le panier a pu recevoir un exemplaire d'autrui."""
        import scheduler
        ex_a, _ = self._exemplaire(self.site_a)
        ex_b, _ = self._exemplaire(self.site_b)
        r = self.client.post("/api/paniers", json={"nom": f"BRES {uuid.uuid4().hex[:6]}", "type_entite": "exemplaire"}, headers=self.a)
        pid = r.json()["id"]
        cur = self.conn.cursor()
        cur.execute("INSERT INTO panier_items (panier_id, item_id) VALUES (%s,%s)", (pid, ex_a))
        try:
            hier = (date.today() - timedelta(days=1)).isoformat() + " 08:00"
            r = self.client.post(f"/api/paniers/{pid}/actions/planifier",
                                 json={"action": "set_statut", "params": {"valeur": "perdue"}, "date_execution": hier}, headers=self.a)
            self.assertEqual(r.status_code, 200, r.text)
            job = r.json()["id"]
            cur.execute("INSERT INTO panier_items (panier_id, item_id) VALUES (%s,%s)", (pid, ex_b))
            scheduler._run_batch_jobs()
            cur.execute("SELECT statut FROM batch_jobs WHERE id=%s", (job,))
            self.assertEqual(cur.fetchone()[0], "erreur")
            cur.execute("SELECT statut FROM exemplaires WHERE id IN (%s,%s)", (ex_a, ex_b))
            self.assertEqual({l[0] for l in cur.fetchall()}, {"disponible"})
        finally:
            cur.execute("DELETE FROM batch_jobs WHERE panier_id=%s", (pid,))
            cur.execute("DELETE FROM panier_items WHERE panier_id=%s", (pid,))
            cur.execute("DELETE FROM paniers WHERE id=%s", (pid,))
            cur.close()

    # ── Affectation à une bibliothèque et compte du traitement différé ────────
    def _panier_de(self, entete, *exemplaires, type_entite="exemplaire"):
        r = self.client.post("/api/paniers", json={"nom": f"BRES {uuid.uuid4().hex[:6]}", "type_entite": type_entite}, headers=entete)
        self.assertIn(r.status_code, (200, 201), r.text)
        pid = r.json()["id"]
        cur = self.conn.cursor()
        for ex in exemplaires:
            cur.execute("INSERT INTO panier_items (panier_id, item_id) VALUES (%s,%s)", (pid, ex))
        cur.close()
        self.addCleanup(self._retirer_panier, pid)
        return pid

    def _retirer_panier(self, pid):
        cur = self.conn.cursor()
        cur.execute("DELETE FROM batch_jobs WHERE panier_id=%s", (pid,))
        cur.execute("DELETE FROM panier_items WHERE panier_id=%s", (pid,))
        cur.execute("DELETE FROM paniers WHERE id=%s", (pid,))
        cur.close()

    def _lire(self, requete, *valeurs):
        cur = self.conn.cursor()
        cur.execute(requete, valeurs)
        ligne = cur.fetchone()
        cur.close()
        return ligne[0] if ligne else None

    def _echu(self):
        return (date.today() - timedelta(days=1)).isoformat() + " 08:00"

    def test_affectation_refuse_toute_valeur_qui_n_est_pas_un_numero(self):
        ex, _ = self._exemplaire(self.site_a)
        pid = self._panier_de(self.a, ex)
        invalides = [{"site_id": True}, {"site_id": False}, {"site_id": 1.5}, {"site_id": float(self.site_a)},
                     {"site_id": None}, {}, {"site_id": ""}, {"site_id": f" {self.site_a}"}, {"site_id": f"{self.site_a}.0"},
                     {"site_id": "٣"}, {"site_id": 0}, {"site_id": -1}, {"site_id": [self.site_a]}]
        for params in invalides:
            with self.subTest(params=params):
                for chemin, corps in ((f"/api/paniers/{pid}/actions", {"action": "set_site", "params": params}),
                                      (f"/api/paniers/{pid}/actions", {"action": "set_site", "params": params, "dry_run": True}),
                                      (f"/api/paniers/{pid}/actions/planifier",
                                       {"action": "set_site", "params": params, "date_execution": self._echu()})):
                    r = self.client.post(chemin, json=corps, headers=self.a)
                    self.assertEqual(r.status_code, 400, r.text)
        self.assertEqual(self._lire("SELECT COUNT(*) FROM batch_jobs WHERE panier_id=%s", pid), 0)
        self.assertEqual(self._lire("SELECT site_id FROM exemplaires WHERE id=%s", ex), self.site_a)
        # Un panier vide n'est pas une exemption.
        vide = self._panier_de(self.a)
        r = self.client.post(f"/api/paniers/{vide}/actions", json={"action": "set_site", "params": {}}, headers=self.a)
        self.assertEqual(r.status_code, 400, r.text)

    def test_affectation_hors_perimetre_et_site_inconnu(self):
        ex, _ = self._exemplaire(self.site_a)
        pid = self._panier_de(self.a, ex)
        for valeur in (self.site_b, str(self.site_b)):
            r = self.client.post(f"/api/paniers/{pid}/actions", json={"action": "set_site", "params": {"site_id": valeur}}, headers=self.a)
            self.assertEqual(r.status_code, 403, r.text)
        libre = self._panier_de(self.libre, ex)
        r = self.client.post(f"/api/paniers/{libre}/actions", json={"action": "set_site", "params": {"site_id": 2000000000}}, headers=self.libre)
        self.assertEqual(r.status_code, 400, r.text)
        self.assertEqual(self._lire("SELECT site_id FROM exemplaires WHERE id=%s", ex), self.site_a)

    def test_chaine_de_chiffres_enregistree_et_liee_en_entier(self):
        ex, _ = self._exemplaire(self.site_a)
        pid = self._panier_de(self.libre, ex)
        r = self.client.post(f"/api/paniers/{pid}/actions/planifier",
                             json={"action": "set_site", "params": {"site_id": str(self.site_b)}, "date_execution": self._echu()},
                             headers=self.libre)
        self.assertEqual(r.status_code, 200, r.text)
        job = r.json()["id"]
        self.assertEqual(json.loads(self._lire("SELECT params FROM batch_jobs WHERE id=%s", job))["site_id"], self.site_b)
        scheduler_module()._run_batch_jobs()
        self.assertEqual(self._lire("SELECT statut FROM batch_jobs WHERE id=%s", job), "fait")
        self.assertEqual(self._lire("SELECT site_id FROM exemplaires WHERE id=%s", ex), self.site_b)
        # L'exécution immédiate lie le même entier.
        r = self.client.post(f"/api/paniers/{pid}/actions", json={"action": "set_site", "params": {"site_id": str(self.site_a)}}, headers=self.libre)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self._lire("SELECT site_id FROM exemplaires WHERE id=%s", ex), self.site_a)

    def test_traitement_differe_recontrole_une_valeur_deja_enregistree(self):
        ex, _ = self._exemplaire(self.site_a)
        pid = self._panier_de(self.libre, ex)
        uid = self._lire("SELECT id FROM utilisateurs WHERE login LIKE %s", f"bres_l_{JETON}".lower())
        for brut in ("true", "1.5", "null", '"x"'):
            with self.subTest(brut=brut):
                cur = self.conn.cursor()
                cur.execute("INSERT INTO batch_jobs (panier_id, type_entite, action, params, date_execution, user_id) "
                            "VALUES (%s,'exemplaire','set_site',%s,%s,%s)",
                            (pid, '{"site_id": ' + brut + '}', self._echu(), uid))
                job = cur.lastrowid
                cur.close()
                scheduler_module()._run_batch_jobs()
                self.assertEqual(self._lire("SELECT statut FROM batch_jobs WHERE id=%s", job), "erreur")
        cur = self.conn.cursor()
        cur.execute("INSERT INTO batch_jobs (panier_id, type_entite, action, params, date_execution, user_id) "
                    "VALUES (%s,'exemplaire','set_site','{}',%s,%s)", (pid, self._echu(), uid))
        job = cur.lastrowid
        cur.close()
        scheduler_module()._run_batch_jobs()
        self.assertEqual(self._lire("SELECT statut FROM batch_jobs WHERE id=%s", job), "erreur")
        self.assertEqual(self._lire("SELECT site_id FROM exemplaires WHERE id=%s", ex), self.site_a)

    def test_compte_revoque_apres_planification(self):
        """Compte désactivé, expiré, supprimé ou nul : rien ne s'exécute, quel que soit le type."""
        cur = self.conn.cursor()
        hier = date.today() - timedelta(days=1)
        for nom, panne in (("desactive", ("UPDATE utilisateurs SET actif=0 WHERE id=%s",)),
                           ("expire", ("UPDATE utilisateurs SET date_expiration_acces=%s WHERE id=%s", hier)),
                           ("supprime", ("DELETE FROM utilisateurs WHERE id=%s",)),
                           ("nul", ("UPDATE batch_jobs SET user_id=NULL WHERE user_id=%s",))):
            for type_entite, action, element in (("exemplaire", "set_statut", self._exemplaire(self.site_a)[0]),
                                                 ("notice", "set_statut", self.notice)):
                with self.subTest(panne=nom, type_entite=type_entite):
                    entete = self._agent(cur, f"r{nom[:2]}{type_entite[:1]}", [self.site_a] if nom != "nul" else [])
                    uid = self.comptes[-1]
                    pid = self._panier_de(entete, element, type_entite=type_entite)
                    valeur = "perdue" if type_entite == "exemplaire" else "brouillon"
                    avant = self._lire(f"SELECT statut FROM {type_entite}s WHERE id=%s", element)
                    r = self.client.post(f"/api/paniers/{pid}/actions/planifier",
                                         json={"action": action, "params": {"valeur": valeur}, "date_execution": self._echu()}, headers=entete)
                    self.assertEqual(r.status_code, 200, r.text)
                    job = r.json()["id"]
                    cur.execute(panne[0], tuple(panne[1:]) + (uid,))
                    scheduler_module()._run_batch_jobs()
                    self.assertEqual(self._lire("SELECT statut FROM batch_jobs WHERE id=%s", job), "erreur")
                    self.assertEqual(self._lire(f"SELECT statut FROM {type_entite}s WHERE id=%s", element), avant)
        cur.close()


class Quotas(Base):
    def test_quota_de_la_bibliotheque_et_du_reseau(self):
        abo = self._abonnement(quota_pret=50, quota_reseau=3)
        uid, _ = self._usager(type_abonnement_id=abo)
        cur = self.conn.cursor()
        cur.execute("UPDATE sites SET quota_pret_max=2 WHERE id=%s", (self.site_a,))
        cur.close()
        codes = [self._exemplaire(self.site_a)[1] for _ in range(3)]
        self.assertEqual(self._pret(codes[0], uid, self.site_a).status_code, 200)
        self.assertEqual(self._pret(codes[1], uid, self.site_a).status_code, 200)
        r = self._pret(codes[2], uid, self.site_a)
        self.assertEqual(r.status_code, 400)
        self.assertIn("Quota de cette bibliothèque atteint (2/2)", r.json()["detail"])
        # Une autre bibliothèque accepte encore : seul le plafond du réseau l'arrête.
        autres = [self._exemplaire(self.site_b)[1] for _ in range(2)]
        self.assertEqual(self._pret(autres[0], uid, self.site_b).status_code, 200)
        r = self._pret(autres[1], uid, self.site_b)
        self.assertEqual(r.status_code, 400)
        self.assertIn("Quota du réseau atteint (3/3)", r.json()["detail"])
        cur = self.conn.cursor()
        cur.execute("UPDATE sites SET quota_pret_max=NULL WHERE id=%s", (self.site_a,))
        cur.close()

    def test_regle_du_reseau_lue_depuis_le_reglage(self):
        self._reglages(quota_pret=9999)
        cur = self.conn.cursor()
        self.assertEqual(regles_pret.plafond_reseau(cur, None, None), 9999)
        self.assertEqual(regles_pret.plafond_reseau(cur, None, 7), 7, "l'abonnement précise le réglage")
        self.assertEqual(regles_pret.plafond_reseau(cur, {"quota_reseau": 4}, 7), 4, "la règle précise l'abonnement")
        cur.close()
        self._reglages(quota_pret=0)

    def test_regles_par_site_categorie_section_et_fonds(self):
        cur = self.conn.cursor()
        cur.execute("INSERT INTO fonds (code, nom) VALUES (%s,%s)", (f"BR{JETON}", f"BRES fonds {JETON}"))
        fonds = cur.lastrowid
        cur.close()
        abo = self._abonnement(quota_pret=50)
        section = f"BRES{JETON}"
        try:
            generale = self._regle(site_id=self.site_a, duree_pret_jours=30)
            par_section = self._regle(site_id=self.site_a, section=section, duree_pret_jours=7, quota_pret=1)
            par_fonds = self._regle(site_id=self.site_a, fonds_id=fonds, duree_pret_jours=5)
            par_categorie = self._regle(site_id=self.site_b, type_abonnement_id=abo, duree_pret_jours=3)
            self.assertTrue(all((generale, par_section, par_fonds, par_categorie)))

            uid, _ = self._usager(type_abonnement_id=abo)
            attendu = lambda jours: (date.today() + timedelta(days=jours))
            ex1 = self._exemplaire(self.site_a)[1]
            r = self._pret(ex1, uid, self.site_a)
            self.assertEqual(r.status_code, 200, r.text)
            self.assertGreaterEqual(r.json()["date_retour_prevue"], attendu(30).isoformat())

            ex2 = self._exemplaire(self.site_a, section=section)[1]
            r = self._pret(ex2, uid, self.site_a)
            self.assertEqual(r.status_code, 200, r.text)
            self.assertLess(r.json()["date_retour_prevue"], attendu(15).isoformat(), "la règle de la section l'emporte")

            ex3 = self._exemplaire(self.site_a, section=section)[1]
            r = self._pret(ex3, uid, self.site_a)
            self.assertEqual(r.status_code, 400, "le quota de la règle se compte sur sa seule section")
            self.assertIn("Quota de prêts atteint (1/1)", r.json()["detail"])

            ex4 = self._exemplaire(self.site_a, fonds_id=fonds)[1]
            r = self._pret(ex4, uid, self.site_a)
            self.assertEqual(r.status_code, 200, r.text)
            self.assertLess(r.json()["date_retour_prevue"], attendu(15).isoformat(), "la règle du fonds l'emporte")

            ex5 = self._exemplaire(self.site_b)[1]
            r = self._pret(ex5, uid, self.site_b)
            self.assertEqual(r.status_code, 200, r.text)
            self.assertLess(r.json()["date_retour_prevue"], attendu(10).isoformat(), "la règle de la catégorie s'applique")

            doublon = self.client.post("/api/regles-circulation", json={"site_id": self.site_a, "section": section}, headers=ADMIN)
            self.assertEqual(doublon.status_code, 409)
            resolue = self.client.get("/api/regles-circulation/resolve",
                                      params={"site_id": self.site_a, "section": section}, headers=ADMIN).json()
            self.assertEqual(resolue["id"], par_section)
        finally:
            cur = self.conn.cursor()
            cur.execute("UPDATE exemplaires SET fonds_id=NULL WHERE fonds_id=%s", (fonds,))
            cur.execute("DELETE FROM regles_circulation WHERE fonds_id=%s", (fonds,))
            cur.execute("DELETE FROM fonds WHERE id=%s", (fonds,))
            cur.close()

    def test_regle_propre_a_la_bibliotheque(self):
        r = self.client.post("/api/regles-circulation", json={"duree_pret_jours": 9}, headers=self.a)
        self.assertEqual(r.status_code, 201, r.text)
        self.regles.append(r.json()["id"])
        self.assertEqual(r.json()["site_id"], self.site_a, "une règle ne s'écrit pas pour tout le réseau depuis un site")
        self.assertEqual(self.client.delete(f"/api/regles-circulation/{r.json()['id']}", headers=self.b).status_code, 403)
        regle_b = self._regle(site_id=self.site_b, duree_pret_jours=11)
        self.assertEqual(self.client.put(f"/api/regles-circulation/{regle_b}", json={"site_id": self.site_b}, headers=self.a).status_code, 403)
        for regle in (r.json()["id"], regle_b):
            self.assertEqual(self.client.delete(f"/api/regles-circulation/{regle}", headers=ADMIN).status_code, 200)

    def test_un_agent_ne_touche_pas_au_pret_d_une_autre_bibliotheque(self):
        uid, _ = self._usager()
        r = self._pret(self._exemplaire(self.site_b)[1], uid, self.site_b)
        self.assertEqual(r.status_code, 200, r.text)
        pret = r.json()["id"]
        echeance = r.json()["date_retour_prevue"]
        for chemin, corps in ((f"/api/circulation/prolonger/{pret}", {}),
                              (f"/api/circulation/prets/{pret}/reclamer_retour", None),
                              (f"/api/circulation/prets/{pret}/marquer_perdu", {"montant": 0})):
            r = self.client.post(chemin, json=corps, headers=self.a)
            self.assertEqual(r.status_code, 403, f"{chemin} : {r.text}")
        self.assertEqual(self.client.patch(f"/api/circulation/prets/{pret}/note", json={"note": "BRES"}, headers=self.a).status_code, 403)
        # Le contrôle tient aussi dans la route, sans le middleware.
        from routers.circulation import ProlongIn, prolonger
        from fastapi import HTTPException
        profil = {"sub": str(self.comptes[0]), "role": "user"}
        with self.assertRaises(HTTPException) as refus:
            prolonger(pret, ProlongIn(), self.conn, profil)
        self.assertEqual(refus.exception.status_code, 403)
        # Lot et report groupé : le prêt d'autrui ne bouge pas.
        cible = (date.today() + timedelta(days=90)).isoformat()
        r = self.client.post("/api/circulation/prolonger/lot", json={"pret_ids": [pret], "nouvelle_date": cible}, headers=self.a)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertFalse(r.json()["results"][0]["ok"])
        periode = {"date_debut": date.today().isoformat(), "date_fin": (date.today() + timedelta(days=60)).isoformat(),
                   "nouvelle_date": cible, "simuler": False}
        self.assertEqual(self.client.post("/api/circulation/reporter-retours", json={**periode, "site_id": self.site_b}, headers=self.a).status_code, 403)
        self.assertEqual(self.client.post("/api/circulation/reporter-retours", json=periode, headers=self.a).status_code, 200)
        vus = self.client.get(f"/api/circulation/prets/usager/{uid}", headers=ADMIN).json()
        self.assertEqual([p["date_retour_prevue"] for p in vus if p["id"] == pret], [echeance])
        self.assertEqual(self.client.post(f"/api/circulation/prolonger/{pret}", json={}, headers=self.b).status_code, 200,
                         "la bibliothèque du prêt le prolonge")
        r = self.client.post("/api/circulation/prolonger/lot", json={"pret_ids": [pret], "nouvelle_date": cible}, headers=self.b)
        self.assertTrue(r.json()["results"][0]["ok"], r.text)

    def test_historique_d_un_exemplaire_et_pret_de_secours_bornes(self):
        uid, numero = self._usager(self.site_b)
        ex, code = self._exemplaire(self.site_b)
        self.assertEqual(self._pret(code, uid, self.site_b).status_code, 200)
        self._reglages(usagers_visibilite="site")
        try:
            self.assertEqual(self.client.get(f"/api/circulation/prets/exemplaire/{ex}", headers=self.a).json(), [])
            self.assertEqual(len(self.client.get(f"/api/circulation/prets/exemplaire/{ex}", headers=self.b).json()), 1)
        finally:
            self._reglages(usagers_visibilite="reseau")
        self.assertEqual(len(self.client.get(f"/api/circulation/prets/exemplaire/{ex}", headers=self.a).json()), 1)
        autre = self._exemplaire(self.site_b)[1]
        r = self.client.post("/api/circulation/pret-secours",
                             json={"numero_usager": numero, "code_barres_item": autre, "site_pret_id": self.site_b}, headers=self.a)
        self.assertEqual(r.status_code, 403, r.text)
        r = self.client.post("/api/circulation/pret-secours",
                             json={"numero_usager": numero, "code_barres_item": autre, "site_pret_id": self.site_b}, headers=self.b)
        self.assertEqual(r.status_code, 200, r.text)

    def test_le_pret_ne_se_fait_qu_a_sa_bibliotheque(self):
        uid, _ = self._usager()
        code = self._exemplaire(self.site_a)[1]
        self.assertEqual(self._pret(code, uid, self.site_b, entete=self.a).status_code, 403)
        self.assertEqual(self._pret(code, uid, self.site_a, entete=self.a).status_code, 200)


class CartesEtTarifs(Base):
    def _mode(self, mode):
        r = self.client.post("/api/reseau/cartes-mode", json={"mode": mode}, headers=ADMIN)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_plusieurs_cartes_puis_carte_unique(self):
        abo_a = self._abonnement(quota_pret=1, tarif=5, duree_mois=12)
        abo_b = self._abonnement(quota_pret=9, tarif=7, duree_mois=12)
        uid, principal = self._usager(self.site_a, type_abonnement_id=abo_b)
        self._mode("multiple")
        try:
            # Sans carte, la bibliothèque voisine refuse le prêt.
            ex_b = self._exemplaire(self.site_b)[1]
            r = self._pret(ex_b, uid, self.site_b)
            self.assertEqual(r.status_code, 400)
            self.assertIn("pas de carte", r.json()["detail"])

            # L'agent de la voisine ouvre sa carte à ce lecteur rattaché ailleurs.
            r = self.client.post(f"/api/reseau/usagers/{uid}/cartes",
                                 json={"type_abonnement_id": abo_a}, headers=self.b)
            self.assertEqual(r.status_code, 201, r.text)
            carte = r.json()
            self.assertEqual(carte["site_id"], self.site_b)
            self.assertTrue(carte["numero"], "en réseau partiel, une carte a son numéro")
            self.assertEqual(carte["cotisation"], 5.0, "la cotisation suit le tarif de base")
            self.assertTrue(carte["date_expiration"])
            self.assertEqual(self.client.post(f"/api/reseau/usagers/{uid}/cartes", json={"site_id": self.site_b},
                                              headers=ADMIN).status_code, 400, "une seule carte active par bibliothèque")
            self.assertEqual(self.client.post(f"/api/reseau/usagers/{uid}/cartes", json={"site_id": self.site_a},
                                              headers=self.b).status_code, 403)
            self.assertEqual(self.client.delete(f"/api/reseau/cartes/{carte['id']}", headers=self.a).status_code, 403)

            # Le quota de la carte vaut pour cette bibliothèque.
            self.assertEqual(self._pret(ex_b, uid, self.site_b).status_code, 200)
            r = self._pret(self._exemplaire(self.site_b)[1], uid, self.site_b)
            self.assertEqual(r.status_code, 400)
            self.assertIn("Quota de prêts atteint (1/1)", r.json()["detail"])
            ex_a = self._exemplaire(self.site_a)[1]
            self.assertEqual(self._pret(ex_a, uid, self.site_a).status_code, 200,
                             "le prêt de la bibliothèque de rattachement suit l'abonnement de la fiche")

            # Le numéro de la carte retrouve le lecteur à la recherche.
            trouves = self.client.get("/api/usagers", params={"q": carte["numero"]}, headers=ADMIN).json()["items"]
            self.assertIn(uid, [u["id"] for u in trouves])

            # Carte expirée : le prêt s'arrête, le lecteur reste connu.
            self.client.put(f"/api/reseau/cartes/{carte['id']}",
                            json={**{k: carte[k] for k in ("numero", "site_id", "type_abonnement_id", "date_inscription", "cotisation", "cotisation_reglee", "actif", "note")},
                                  "date_expiration": (date.today() - timedelta(days=1)).isoformat()}, headers=self.b)
            r = self._pret(self._exemplaire(self.site_b)[1], uid, self.site_b)
            self.assertEqual(r.status_code, 400)
            self.assertIn("expirée", r.json()["detail"])
            self.client.put(f"/api/reseau/cartes/{carte['id']}",
                            json={**{k: carte[k] for k in ("numero", "site_id", "type_abonnement_id", "date_inscription", "date_expiration", "cotisation", "cotisation_reglee", "actif", "note")}}, headers=self.b)

            # Évolution vers la carte unique : le numéro part, les droits restent.
            apercu = self.client.get("/api/reseau/cartes-mode/apercu", headers=ADMIN).json()
            self.assertGreaterEqual(apercu["numeros_retires"], 1)
            self.assertGreaterEqual(self._mode("unique")["cartes_modifiees"], 1)
            lues = self.client.get(f"/api/reseau/usagers/{uid}/cartes", headers=ADMIN).json()
            self.assertEqual(lues["mode"], "unique")
            ligne = lues["cartes"][0]
            self.assertIsNone(ligne["numero"])
            self.assertEqual(ligne["numero_ancien"], carte["numero"])
            self.assertEqual(ligne["type_abonnement_id"], abo_a, "les droits de la bibliothèque sont conservés")
            self.assertEqual(ligne["cotisation"], 5.0, "la cotisation différenciée est conservée")
            trouves = self.client.get("/api/usagers", params={"q": carte["numero"]}, headers=ADMIN).json()["items"]
            self.assertIn(uid, [u["id"] for u in trouves], "l'ancienne carte identifie encore le lecteur")
            r = self._pret(self._exemplaire(self.site_b)[1], uid, self.site_b)
            self.assertIn("Quota de prêts atteint (1/1)", r.json()["detail"], "le quota de la bibliothèque tient encore")

            # Retour arrière possible.
            self._mode("multiple")
            lues = self.client.get(f"/api/reseau/usagers/{uid}/cartes", headers=ADMIN).json()
            self.assertEqual(lues["cartes"][0]["numero"], carte["numero"])
        finally:
            self._mode("unique")

    def test_cotisation_selon_le_contexte(self):
        abo = self._abonnement(tarif=20, duree_mois=12)
        def ligne(**corps):
            r = self.client.post(f"/api/reseau/abonnements/{abo}/tarifs", json=corps, headers=ADMIN)
            self.assertEqual(r.status_code, 201, r.text)
            return r.json()
        par_site = ligne(libelle="Site A", site_id=self.site_a, montant=10)
        ligne(libelle="Commune", commune="Bresville", montant=15)
        ligne(libelle="Jeune de A", site_id=self.site_a, age_max=17, montant=2)
        ligne(libelle="Jeux", support="jeu", montant=4)
        adulte, _ = self._usager(ville="Autreville", date_naissance="1980-01-01")
        enfant, _ = self._usager(ville="Autreville", date_naissance=f"{date.today().year - 10}-01-01")
        voisin, _ = self._usager(ville="Bresville", date_naissance="1980-01-01")
        def montant(uid, **params):
            r = self.client.get(f"/api/reseau/usagers/{uid}/tarif", params={"type_abonnement_id": abo, **params}, headers=ADMIN)
            self.assertEqual(r.status_code, 200, r.text)
            return r.json()["montant"]
        self.assertEqual(montant(adulte), 20.0, "sans ligne applicable, le tarif de base")
        self.assertEqual(montant(adulte, site_id=self.site_a), 10.0)
        self.assertEqual(montant(enfant, site_id=self.site_a), 2.0, "la ligne la plus précise l'emporte")
        self.assertEqual(montant(enfant, site_id=self.site_b), 20.0)
        self.assertEqual(montant(voisin), 15.0)
        self.assertEqual(montant(adulte, support="jeu"), 4.0)
        self.assertEqual(self.client.put(f"/api/reseau/tarifs/{par_site['id']}", json={"site_id": self.site_a, "montant": 11}, headers=self.b).status_code, 403)
        r = self.client.put(f"/api/reseau/tarifs/{par_site['id']}", json={"libelle": "Site A", "site_id": self.site_a, "montant": 11}, headers=self.a)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(montant(adulte, site_id=self.site_a), 11.0)
        vus = self.client.get(f"/api/reseau/abonnements/{abo}/tarifs", headers=ADMIN).json()
        self.assertEqual(len(vus), 4)
        self.assertEqual(self.client.delete(f"/api/reseau/tarifs/{par_site['id']}", headers=ADMIN).status_code, 204)

    def test_abonnement_propre_a_une_bibliotheque(self):
        r = self.client.post("/api/admin/abonnements", json={"nom": "BRES propre"}, headers=self.a)
        self.assertEqual(r.status_code, 201, r.text)
        self.abonnements.append(r.json()["id"])
        self.assertEqual(r.json()["site_id"], self.site_a)
        vus_b = [x["id"] for x in self.client.get("/api/admin/abonnements", headers=self.b).json()]
        self.assertNotIn(r.json()["id"], vus_b)
        self.assertEqual(self.client.delete(f"/api/admin/abonnements/{r.json()['id']}", headers=self.b).status_code, 403)


class Statuts(Base):
    def test_statut_propre_a_l_etablissement(self):
        code = f"bres_{JETON.lower()}"
        r = self.client.post("/api/reseau/statuts-exemplaire",
                             json={"famille": "statut", "code": code, "libelle": "Exposition BRES", "pretable": True,
                                   "reservable": False, "visible_portail": False}, headers=ADMIN)
        self.assertEqual(r.status_code, 201, r.text)
        self.statuts.append(("statut", code))
        self.assertEqual(self.client.post("/api/reseau/statuts-exemplaire", json={"code": code, "libelle": "x"}, headers=self.a).status_code, 403)
        listes = self.client.get("/api/reseau/statuts-exemplaire", params={"famille": "statut"}, headers=self.a).json()
        self.assertIn(code, [l["code"] for l in listes])

        ex, cb = self._exemplaire(self.site_a)
        self.assertEqual(self.client.patch(f"/api/exemplaires/{ex}/statut", params={"statut": code}, headers=ADMIN).status_code, 200)
        self.assertEqual(self.client.patch(f"/api/exemplaires/{ex}/statut", params={"statut": "n_existe_pas"}, headers=ADMIN).status_code, 400)
        recherche = self.client.get("/api/exemplaires/search", params={"statut": code}, headers=ADMIN).json()
        self.assertEqual(recherche["total"], 1)

        # Un panier applique ce statut en série, et la recherche retrouve tout le lot.
        ex2, _ = self._exemplaire(self.site_a)
        pid = self.client.post("/api/paniers", json={"nom": f"BRES {uuid.uuid4().hex[:6]}", "type_entite": "exemplaire"}, headers=self.a).json()["id"]
        cur = self.conn.cursor()
        cur.execute("INSERT INTO panier_items (panier_id, item_id) VALUES (%s,%s)", (pid, ex2))
        cur.close()
        try:
            r = self.client.post(f"/api/paniers/{pid}/actions", json={"action": "set_statut", "params": {"valeur": code}}, headers=self.a)
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual(self.client.get("/api/exemplaires/search", params={"statut": code}, headers=ADMIN).json()["total"], 2)
        finally:
            cur = self.conn.cursor()
            cur.execute("UPDATE exemplaires SET statut='disponible' WHERE id=%s", (ex2,))
            cur.execute("DELETE FROM panier_items WHERE panier_id=%s", (pid,))
            cur.execute("DELETE FROM paniers WHERE id=%s", (pid,))
            cur.close()

        # Masqué au portail, comme l'indique son réglage.
        fiche = self.client.get(f"/api/public/notices/{self.notice}")
        if fiche.status_code == 200:
            self.assertNotIn(ex, [e["id"] for e in fiche.json().get("exemplaires", [])])

        # Le réglage « prêtable » décide au comptoir.
        uid, _ = self._usager()
        self.client.put(f"/api/reseau/statuts-exemplaire/statut/{code}",
                        json={"libelle": "Exposition BRES", "pretable": False}, headers=ADMIN)
        self.assertEqual(self._pret(cb, uid, self.site_a).status_code, 400)
        self.client.put(f"/api/reseau/statuts-exemplaire/statut/{code}",
                        json={"libelle": "Exposition BRES", "pretable": True}, headers=ADMIN)
        self.assertEqual(self._pret(cb, uid, self.site_a).status_code, 200)

        cur = self.conn.cursor()
        cur.execute("UPDATE exemplaires SET statut=%s WHERE id=%s", (code, ex))
        r = self.client.delete(f"/api/reseau/statuts-exemplaire/statut/{code}", headers=ADMIN)
        self.assertEqual(r.status_code, 400, "un statut encore porté ne se supprime pas")
        cur.execute("UPDATE exemplaires SET statut='disponible' WHERE id=%s", (ex,))
        cur.close()
        self.assertEqual(self.client.delete(f"/api/reseau/statuts-exemplaire/statut/{code}", headers=ADMIN).status_code, 204)

    def test_statut_du_logiciel_protege(self):
        self.assertEqual(self.client.delete("/api/reseau/statuts-exemplaire/statut/disponible", headers=ADMIN).status_code, 400)
        r = self.client.put("/api/reseau/statuts-exemplaire/statut/disponible", json={"libelle": "Disponible", "actif": False}, headers=ADMIN)
        self.assertEqual(r.status_code, 400)
        cur = self.conn.cursor()
        cur.execute("SELECT DATA_TYPE FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() "
                    "AND TABLE_NAME='exemplaires' AND COLUMN_NAME='statut'")
        self.assertEqual(cur.fetchone()[0].lower(), "varchar", "le statut ne doit plus être une liste fixe")
        cur.close()

    def test_code_de_gestion_par_lot_et_recherche(self):
        code = f"bresg_{JETON.lower()}"
        r = self.client.post("/api/reseau/statuts-exemplaire", json={"famille": "gestion", "code": code, "libelle": "Gestion BRES"}, headers=ADMIN)
        self.assertEqual(r.status_code, 201, r.text)
        self.statuts.append(("gestion", code))
        ex, _ = self._exemplaire(self.site_a)
        r = self.client.post("/api/paniers", json={"nom": f"BRES {uuid.uuid4().hex[:6]}", "type_entite": "exemplaire"}, headers=self.a)
        pid = r.json()["id"]
        cur = self.conn.cursor()
        cur.execute("INSERT INTO panier_items (panier_id, item_id) VALUES (%s,%s)", (pid, ex))
        cur.close()
        try:
            refus = self.client.post(f"/api/paniers/{pid}/actions", json={"action": "set_code_gestion", "params": {"valeur": "inconnu"}}, headers=self.a)
            self.assertEqual(refus.status_code, 400)
            r = self.client.post(f"/api/paniers/{pid}/actions", json={"action": "set_code_gestion", "params": {"valeur": code}}, headers=self.a)
            self.assertEqual(r.status_code, 200, r.text)
            trouve = self.client.get("/api/exemplaires/search", params={"code_gestion": code}, headers=self.a).json()
            self.assertEqual([i["id"] for i in trouve["items"]], [ex])
        finally:
            cur = self.conn.cursor()
            cur.execute("UPDATE exemplaires SET code_gestion=NULL WHERE id=%s", (ex,))
            cur.execute("DELETE FROM panier_items WHERE panier_id=%s", (pid,))
            cur.execute("DELETE FROM paniers WHERE id=%s", (pid,))
            cur.close()


class CodesBarres(Base):
    def _site(self, site, prefixe, longueur=None):
        actuel = next(s for s in self.client.get("/api/sites", headers=ADMIN).json() if s["id"] == site)
        corps = {k: v for k, v in actuel.items() if k != "id"}
        corps.update(prefixe_code_barres=prefixe, longueur_code_barres=longueur)
        return self.client.put(f"/api/sites/{site}", json=corps, headers=ADMIN)

    def test_prefixe_controle_et_numerotation(self):
        p_a, p_b = f"Q{JETON}A", f"Q{JETON}B"
        self.assertEqual(self._site(self.site_a, p_a, 14).status_code, 200)
        self.assertEqual(self._site(self.site_b, p_b).status_code, 200)
        try:
            conflit = self._site(self.site_b, p_a + "X")
            self.assertEqual(conflit.status_code, 400, "un préfixe ne doit pas en commencer un autre")
            self.assertEqual(self._site(self.site_b, "a b").status_code, 400)

            creer = lambda **c: self.client.post(f"/api/exemplaires/notice/{self.notice}", json={"site_id": self.site_a, "statut": "disponible", **c}, headers=ADMIN)
            r = creer()
            self.assertEqual(r.status_code, 201, r.text)
            premier = r.json()["code_barres"]
            self.assertTrue(premier.startswith(p_a))
            self.assertEqual(len(premier), 14)
            prochain = self.client.get("/api/reseau/code-barres/prochain", params={"site_id": self.site_a}, headers=self.a).json()["code_barres"]
            self.assertEqual(int(prochain[len(p_a):]), int(premier[len(p_a):]) + 1)

            self.assertEqual(creer(code_barres=f"{p_b}0001").status_code, 400, "le code d'une autre bibliothèque est refusé")
            self.assertEqual(creer(code_barres="SANSPREFIXE1").status_code, 400)
            self.assertEqual(creer(code_barres=f"{p_a}9000001").status_code, 201)

            # Un exemplaire déjà étiqueté garde son code : l'état des écarts le relève.
            ancien, code_ancien = self._exemplaire(self.site_a)
            r = self.client.put(f"/api/exemplaires/{ancien}", json={"code_barres": code_ancien, "statut": "disponible", "site_id": self.site_a, "cote": "BRES"}, headers=ADMIN)
            self.assertEqual(r.status_code, 200, r.text)
            ecarts = self.client.get("/api/reseau/code-barres/ecarts", params={"site_id": self.site_a}, headers=ADMIN).json()
            self.assertIn(ancien, [l["exemplaire_id"] for l in ecarts["lignes"]])
        finally:
            self._site(self.site_a, None)
            self._site(self.site_b, None)

    def test_sans_prefixe_rien_ne_change(self):
        r = self.client.post(f"/api/exemplaires/notice/{self.notice}",
                             json={"site_id": self.site_a, "statut": "disponible", "code_barres": f"LIBRE{uuid.uuid4().hex[:8]}"}, headers=ADMIN)
        self.assertEqual(r.status_code, 201, r.text)

    def test_fonctions_pures(self):
        prefixes = {1: ("Un", "AA"), 2: ("Deux", "BB")}
        self.assertIsNone(code_barres.motif_de_refus("AA1", 1, prefixes))
        self.assertIsNone(code_barres.motif_de_refus(None, 1, prefixes))
        self.assertIn("doit commencer", code_barres.motif_de_refus("BB1", 1, prefixes))
        self.assertIn("préfixe de Deux", code_barres.motif_de_refus("BB1", 3, prefixes))
        self.assertEqual(code_barres.conflit_de_prefixes("AAB", ["AA"]), "AA")
        self.assertIsNone(code_barres.conflit_de_prefixes("AB", ["AA"]))


class SansReglage(Base):
    def test_agent_sans_liste_et_administrateur_voient_tout(self):
        four = self._fournisseur(self.a)
        cmd = self._commande(self.a, four)
        for entete in (self.libre, ADMIN):
            self.assertEqual(self.client.get(f"/api/acquisitions/commandes/{cmd['id']}", headers=entete).status_code, 200)
            self.assertIn(cmd["id"], [c["id"] for c in self.client.get("/api/acquisitions/commandes", headers=entete).json()])
        perim = self.client.get("/api/reseau/perimetre", headers=self.libre).json()
        self.assertFalse(perim["restreint"])
        self.assertFalse(self.client.get("/api/reseau/perimetre", headers=ADMIN).json()["restreint"])
        self.assertTrue(self.client.get("/api/reseau/perimetre", headers=self.a).json()["restreint"])

    def test_commande_sans_site_et_pret_par_defaut(self):
        four = self._fournisseur(self.libre)
        cmd = self._commande(self.libre, four)
        self.assertIsNone(cmd["site_id"], "une instance à un seul site n'a rien à préciser")
        uid, _ = self._usager()
        code = self._exemplaire(1)[1]
        r = self.client.post("/api/circulation/pret", json={"code_barres": code, "usager_id": uid}, headers=self.libre)
        self.assertEqual(r.status_code, 200, r.text)

    def test_periodique_de_comptes_avec_droits_retires(self):
        """Retirer un site prend effet sans attendre l'expiration du jeton."""
        cur = self.conn.cursor()
        login = f"bres_x_{JETON}".lower()
        cur.execute("INSERT INTO utilisateurs (login, email, nom, prenom, password_hash, role, permissions, actif, sites_access) "
                    "VALUES (%s,%s,'BRES','X','x','user',%s,1,%s)",
                    (login, f"{login}@exemple.invalid", json.dumps({m: True for m in MODULES}), json.dumps([self.site_a])))
        uid = cur.lastrowid
        self.comptes.append(uid)
        entete = _entete(uid, login)
        four = self._fournisseur()
        cmd = self._commande(entete, four)
        self.assertEqual(self.client.get(f"/api/acquisitions/commandes/{cmd['id']}", headers=entete).status_code, 200)
        cur.execute("UPDATE utilisateurs SET sites_access=%s WHERE id=%s", (json.dumps([self.site_b]), uid))
        cur.close()
        self.assertEqual(self.client.get(f"/api/acquisitions/commandes/{cmd['id']}", headers=entete).status_code, 403)

    def test_compte_cree_avec_ses_sites(self):
        login = f"bres_c_{JETON}".lower()
        r = self.client.post("/api/admin/users", json={"login": login, "email": f"{login}@exemple.invalid", "nom": "BRES", "prenom": "C",
                                                       "password": "Mot-de-passe-solide-42", "sites_access": [self.site_a, self.site_a]}, headers=ADMIN)
        self.assertEqual(r.status_code, 201, r.text)
        self.comptes.append(r.json()["id"])
        self.assertEqual(r.json()["sites_access"], [self.site_a])
        r = self.client.put(f"/api/admin/users/{r.json()['id']}", json={"sites_access": [self.site_a, self.site_b]}, headers=ADMIN)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(sorted(r.json()["sites_access"]), sorted([self.site_a, self.site_b]))

    def test_agent_a_plusieurs_sites_doit_choisir(self):
        cur = self.conn.cursor()
        login = f"bres_m_{JETON}".lower()
        cur.execute("INSERT INTO utilisateurs (login, email, nom, prenom, password_hash, role, permissions, actif, sites_access) "
                    "VALUES (%s,%s,'BRES','M','x','user',%s,1,%s)",
                    (login, f"{login}@exemple.invalid", json.dumps({m: True for m in MODULES}), json.dumps([self.site_a, self.site_b])))
        uid = cur.lastrowid
        cur.close()
        self.comptes.append(uid)
        entete = _entete(uid, login)
        four = self._fournisseur()
        r = self.client.post("/api/acquisitions/commandes", json={"fournisseur_id": four}, headers=entete)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.client.get("/api/dashboard/stats", params={"site_id": self.site_a}, headers=entete).status_code, 200)


class Pilotage(Base):
    def test_compteurs_de_circulation_bornes(self):
        uid, _ = self._usager()
        self.assertEqual(self._pret(self._exemplaire(self.site_b)[1], uid, self.site_b).status_code, 200)
        chiffres = lambda e: self.client.get("/api/circulation/stats", headers=e).json()["en_cours"]
        self.assertEqual(chiffres(self.a), 0)
        self.assertEqual(chiffres(self.b), 1)
        self.assertGreaterEqual(chiffres(ADMIN), 1)

    def test_statistiques_bornees(self):
        ex_a, code_a = self._exemplaire(self.site_a)
        ex_b, code_b = self._exemplaire(self.site_b)
        self.assertEqual(self.client.get("/api/dashboard/stats", params={"site_id": self.site_b}, headers=self.a).status_code, 403)
        sans_site = self.client.get("/api/dashboard/stats", headers=self.a)
        self.assertEqual(sans_site.status_code, 200, sans_site.text)
        self.assertEqual(self.client.post("/api/stats/query", json={"mesure": "prets", "dimensions": [], "site_id": self.site_b}, headers=self.a).status_code, 403)

    def test_mesure_sans_bibliotheque_refusee_a_l_agent_limite(self):
        corps = {"mesure": "materiel_reservations", "dimensions": []}
        self.assertEqual(self.client.post("/api/stats/query", json=corps, headers=self.a).status_code, 403)
        self.assertEqual(self.client.post("/api/stats/query/csv", json=corps, headers=self.a).status_code, 403)
        self.assertEqual(self.client.post("/api/stats/query", json={"mesure": "esr_consultations", "dimensions": []}, headers=self.a).status_code, 403)
        self.assertEqual(self.client.post("/api/stats/query", json=corps, headers=self.libre).status_code, 200)
        self.assertEqual(self.client.post("/api/stats/query", json=corps, headers=ADMIN).status_code, 200)
        notices = self.client.post("/api/stats/query", json={"mesure": "notices", "dimensions": []}, headers=self.a)
        self.assertEqual(notices.status_code, 200, notices.text)

    def test_decision_objet_pure(self):
        f = garde_perimetre.Famille(re.compile("x"), "", garde_perimetre.ACQUISITIONS, garde_perimetre.FERME)
        self.assertIsNone(garde_perimetre.decision_objet(f, "GET", [], False, [1], "reseau"), "objet absent : 404 de la route")
        self.assertIsNotNone(garde_perimetre.decision_objet(f, "GET", [None], True, [1], "reseau"))
        self.assertIsNone(garde_perimetre.decision_objet(f, "GET", [1], True, [1], "reseau"))
        self.assertIsNotNone(garde_perimetre.decision_objet(f, "GET", [2], True, [1], "reseau"))
        l = garde_perimetre.Famille(re.compile("x"), "", garde_perimetre.ACQUISITIONS, garde_perimetre.LECTURE)
        self.assertIsNone(garde_perimetre.decision_objet(l, "GET", [None], True, [1], "reseau"))
        self.assertIsNotNone(garde_perimetre.decision_objet(l, "PUT", [None], True, [1], "reseau"))

    def test_normalisation_de_la_liste(self):
        self.assertEqual(perimetre.normaliser('[3,"1",3,"x"]'), [1, 3])
        self.assertEqual(perimetre.normaliser(None), [])
        self.assertEqual(perimetre.normaliser(""), [])
        self.assertEqual(perimetre.clause(None, "c"), ("1=1", []))


class TarifsPurs(unittest.TestCase):
    def test_le_site_l_emporte_sur_les_autres_criteres_reunis(self):
        lignes = [{"id": 1, "site_id": 1, "montant": 1, "actif": 1},
                  {"id": 2, "commune": "X", "type_usager": "individuel", "age_min": 0, "support": "dvd",
                   "section": "S", "fonds_id": 9, "montant": 2, "actif": 1}]
        contexte = {"site_id": 1, "commune": "x", "type_usager": "individuel", "age": 10, "support": "dvd",
                    "section": "s", "fonds_id": 9}
        self.assertEqual(tarifs_abonnement.choisir(lignes, contexte)["id"], 1)

    def test_section_et_fonds_choisissent_leur_ligne(self):
        lignes = [{"id": 1, "section": "S", "montant": 1, "actif": 1},
                  {"id": 2, "fonds_id": 9, "montant": 2, "actif": 1},
                  {"id": 3, "support": "dvd", "montant": 3, "actif": 1}]
        for contexte, attendu in (({"section": "s"}, 1), ({"fonds_id": 9}, 2), ({"support": "dvd"}, 3)):
            self.assertEqual(tarifs_abonnement.choisir(lignes, contexte)["id"], attendu, contexte)
        self.assertIsNone(tarifs_abonnement.choisir(lignes, {"section": "autre", "fonds_id": 8, "support": "livre"}))

    def test_ligne_inactive_ignoree(self):
        self.assertIsNone(tarifs_abonnement.choisir([{"id": 1, "montant": 1, "actif": 0}], {}))

    def test_age_requis_pour_une_tranche(self):
        self.assertIsNone(tarifs_abonnement.score({"age_max": 10}, {}))
        self.assertEqual(tarifs_abonnement.age_a(date(2000, 6, 15), date(2010, 6, 14)), 9)
        self.assertEqual(tarifs_abonnement.age_a(date(2000, 6, 15), date(2010, 6, 15)), 10)

    def test_carte_pure(self):
        hier = date.today() - timedelta(days=1)
        self.assertIsNone(cartes_lecteur.motif_de_refus("unique", None, 2, 1))
        self.assertIsNone(cartes_lecteur.motif_de_refus("multiple", None, None, 1), "lecteur sans rattachement : tout le réseau")
        self.assertIsNone(cartes_lecteur.motif_de_refus("multiple", None, 1, 1), "sa bibliothèque de rattachement")
        self.assertIn("pas de carte", cartes_lecteur.motif_de_refus("multiple", None, 2, 1))
        self.assertIn("expirée", cartes_lecteur.motif_de_refus("multiple", {"date_expiration": hier}, 2, 1))


class GardeNonContournable(Base):
    """Une identité forgée ou un corps mal déclaré ne fait pas sortir du périmètre."""

    def _cle(self, **corps):
        r = self.client.post("/api/admin/api-keys", json={"nom": f"BRES cle {uuid.uuid4().hex[:6]}",
                                                          "permissions": {m: True for m in MODULES}, **corps}, headers=ADMIN)
        self.assertEqual(r.status_code, 201, r.text)
        self.addCleanup(self._retirer_cle, r.json()["id"])
        return r.json()

    def _retirer_cle(self, identifiant):
        cur = self.conn.cursor()
        cur.execute("DELETE FROM api_keys WHERE id=%s", (identifiant,))
        cur.close()

    def test_fausse_cle_refusee_en_lecture_et_en_ecriture(self):
        four = self._fournisseur()
        cmd_b = self._commande(self.b, four)
        ub, _ = self._usager(self.site_b)
        ex_b, _ = self._exemplaire(self.site_b)
        faux = {**self.a, "X-API-Key": "x"}
        self.assertEqual(self.client.get(f"/api/acquisitions/commandes/{cmd_b['id']}", headers=faux).status_code, 401)
        self.assertEqual(self.client.put(f"/api/acquisitions/commandes/{cmd_b['id']}", json={"fournisseur_id": four}, headers=faux).status_code, 401)
        self.assertEqual(self.client.post("/api/acquisitions/commandes", json={"fournisseur_id": four, "site_id": self.site_b}, headers=faux).status_code, 401)
        self.assertEqual(self.client.put(f"/api/usagers/{ub}", json={"nom": "BRES"}, headers=faux).status_code, 401)
        self.assertEqual(self.client.delete(f"/api/exemplaires/{ex_b}", headers=faux).status_code, 401)
        forgee = {**self.a, "X-API-Key": "qsigb_" + "0" * 40}
        self.assertEqual(self.client.get(f"/api/acquisitions/commandes/{cmd_b['id']}", headers=forgee).status_code, 401)
        self.assertEqual(self.client.get(f"/api/acquisitions/commandes/{cmd_b['id']}", headers=self.a).status_code, 403)

    def test_corps_mal_declare_controle_quand_meme(self):
        four = self._fournisseur()
        code = self._exemplaire(self.site_b)[1]
        uid, _ = self._usager()
        corps = json.dumps({"fournisseur_id": four, "site_id": self.site_b})
        for entetes in ({"Content-Type": "text/plain"}, {"Content-Type": "TEXT/PLAIN; charset=utf-8"},
                        {"Content-Type": "application/vnd.banc+json"}, {"Content-Type": ""}, {}):
            with self.subTest(entetes=entetes):
                r = self.client.post("/api/acquisitions/commandes", content=corps, headers={**self.a, **entetes})
                self.assertEqual(r.status_code, 403, r.text)
        r = self.client.post("/api/circulation/pret", content=json.dumps({"code_barres": code, "usager_id": uid, "site_pret_id": self.site_b}),
                             headers={**self.a, "Content-Type": "text/plain"})
        self.assertEqual(r.status_code, 403, r.text)
        r = self.client.post(f"/api/exemplaires/notice/{self.notice}", content=json.dumps({"site_id": self.site_b, "statut": "disponible"}),
                             headers={**self.a, "Content-Type": "text/plain"})
        self.assertEqual(r.status_code, 403, r.text)

    def test_corps_illisible_refuse(self):
        four = self._fournisseur()
        chemin = "/api/acquisitions/commandes"
        self.assertEqual(self.client.post(chemin, content="pas du json", headers={**self.a, "Content-Type": "text/plain"}).status_code, 400)
        self.assertEqual(self.client.post(chemin, content="pas du json", headers={**self.a, "Content-Type": "application/json"}).status_code, 400)
        self.assertEqual(self.client.post(chemin, content="[1]", headers={**self.a, "Content-Type": "application/json"}).status_code, 400)
        self.assertEqual(self.client.post(chemin, content=f"fournisseur_id={four}&site_id={self.site_b}",
                                          headers={**self.a, "Content-Type": "application/x-www-form-urlencoded"}).status_code, 415)
        self.assertEqual(self.client.post(chemin, content="<a/>", headers={**self.a, "Content-Type": "application/xml"}).status_code, 415)

    def test_envoi_de_fichiers_sans_ecriture_hors_perimetre(self):
        avant = self.client.get("/api/exemplaires/notice/" + str(self.notice), headers=ADMIN).json()
        r = self.client.post(f"/api/exemplaires/notice/{self.notice}", data={"site_id": str(self.site_b), "statut": "disponible"},
                             files={"fichier": ("a.txt", b"x")}, headers=self.a)
        self.assertGreaterEqual(r.status_code, 400, r.text)
        apres = self.client.get("/api/exemplaires/notice/" + str(self.notice), headers=ADMIN).json()
        self.assertEqual(len(avant), len(apres))

    def test_cle_valide_selon_son_perimetre(self):
        self.assertEqual(self.client.post("/api/admin/api-keys", json={"nom": "BRES sans choix"}, headers=ADMIN).status_code, 400,
                         "une clé ne couvre le réseau que par un choix explicite")
        four = self._fournisseur()
        cmd_a, cmd_b = self._commande(self.a, four), self._commande(self.b, four)
        limitee = self._cle(sites_access=[self.site_a])
        entete = {"X-API-Key": limitee["key"]}
        self.assertEqual(self.client.get(f"/api/acquisitions/commandes/{cmd_a['id']}", headers=entete).status_code, 200)
        self.assertEqual(self.client.get(f"/api/acquisitions/commandes/{cmd_b['id']}", headers=entete).status_code, 403)
        self.assertEqual(self.client.post("/api/acquisitions/commandes", json={"fournisseur_id": four, "site_id": self.site_b}, headers=entete).status_code, 403)
        ids = [c["id"] for c in self.client.get("/api/acquisitions/commandes", headers=entete).json()]
        self.assertIn(cmd_a["id"], ids)
        self.assertNotIn(cmd_b["id"], ids)
        # La clé passe avant le jeton, comme dans get_current_user : un jeton large n'élargit rien.
        self.assertEqual(self.client.get(f"/api/acquisitions/commandes/{cmd_b['id']}", headers={**ADMIN, **entete}).status_code, 403)

        reseau = self._cle(reseau_entier=True)
        self.assertEqual(self.client.get(f"/api/acquisitions/commandes/{cmd_b['id']}", headers={"X-API-Key": reseau["key"]}).status_code, 200)

        r = self.client.put(f"/api/admin/api-keys/{limitee['id']}/perimetre", json={"sites_access": [self.site_b]}, headers=ADMIN)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.client.get(f"/api/acquisitions/commandes/{cmd_a['id']}", headers=entete).status_code, 403)
        self.assertEqual(self.client.put(f"/api/admin/api-keys/{limitee['id']}/perimetre", json={}, headers=ADMIN).status_code, 400)
        self.client.patch(f"/api/admin/api-keys/{limitee['id']}/toggle", headers=ADMIN)
        self.assertEqual(self.client.get(f"/api/acquisitions/commandes/{cmd_b['id']}", headers=entete).status_code, 403, "clé désactivée")

    def test_cle_sans_liste_ni_choix_n_ouvre_rien(self):
        profil = {"api_key": True, "reseau_entier": False, "sites_access": None}
        self.assertEqual(perimetre.sites_du_compte(self.conn, profil), perimetre.AUCUN_SITE)
        self.assertIsNone(perimetre.sites_du_compte(self.conn, {"api_key": True, "reseau_entier": True}))
        self.assertEqual(perimetre.sites_du_compte(self.conn, {"api_key": True, "sites_access": "[4]"}), [4])

    def test_les_routes_controlent_sans_le_middleware(self):
        """Appel direct des fonctions : la garde centrale n'est pas le seul contrôle."""
        from fastapi import HTTPException
        from routers.circulation import PretIn, faire_pret
        from routers.exemplaires import ExemplaireIn, create_exemplaire, update_exemplaire
        from routers.reseau_router import CarteIn, TarifIn, modifier_carte, modifier_tarif
        agent = {"sub": str(self.comptes[0]), "login": "bres_a", "role": "user", "permissions": {}}

        ex_b, _ = self._exemplaire(self.site_b)
        ex_a, _ = self._exemplaire(self.site_a)
        uid, _ = self._usager(self.site_b)
        abo = self._abonnement()
        carte = self.client.post(f"/api/reseau/usagers/{uid}/cartes", json={"site_id": self.site_b, "type_abonnement_id": abo}, headers=ADMIN).json()
        tarif_b = self.client.post(f"/api/reseau/abonnements/{abo}/tarifs", json={"site_id": self.site_b, "montant": 1}, headers=ADMIN).json()
        tarif_reseau = self.client.post(f"/api/reseau/abonnements/{abo}/tarifs", json={"montant": 2}, headers=ADMIN).json()

        appels = {
            "création": lambda: create_exemplaire(self.notice, ExemplaireIn(site_id=self.site_b), self.conn, agent),
            "modification de l'exemplaire d'autrui": lambda: update_exemplaire(ex_b, ExemplaireIn(site_id=self.site_a), self.conn, agent),
            "transfert vers autrui": lambda: update_exemplaire(ex_a, ExemplaireIn(site_id=self.site_b), self.conn, agent),
            "prêt": lambda: faire_pret(PretIn(code_barres="BRES", usager_id=uid, site_pret_id=self.site_b), self.conn, agent),
            "carte": lambda: modifier_carte(carte["id"], CarteIn(), self.conn, agent),
            "carte déplacée": lambda: modifier_carte(carte["id"], CarteIn(site_id=self.site_a), self.conn, agent),
            "tarif d'autrui": lambda: modifier_tarif(tarif_b["id"], TarifIn(site_id=self.site_a), self.conn, agent),
            "tarif du réseau": lambda: modifier_tarif(tarif_reseau["id"], TarifIn(site_id=self.site_a), self.conn, agent),
        }
        for nom, appel in appels.items():
            with self.subTest(nom):
                with self.assertRaises(HTTPException) as refus:
                    appel()
                self.assertEqual(refus.exception.status_code, 403)

    def test_corps_pur(self):
        self.assertEqual(garde_perimetre.lire_corps("application/json", b"", True), {})
        self.assertEqual(garde_perimetre.lire_corps("multipart/form-data; boundary=x", b"--x", True), {})
        self.assertEqual(garde_perimetre.lire_corps(None, b'{"site_id": 2}', True), {"site_id": 2})
        self.assertEqual(garde_perimetre.lire_corps("application/json", b"[1]", False), {})


    def test_identifiant_deguise_ne_sort_pas_du_perimetre(self):
        """La route lit `+5`, `5.0` ou ` 5` comme l'entier 5 : la garde calcule le même objet."""
        four = self._fournisseur()
        cmd_b = self._commande(self.b, four)["id"]
        ub, _ = self._usager(self.site_b)
        for gabarit in ("+{}", "{}.0", "{}.00", "%20{}", "{}%20", "%09{}", "+{}.0", "0{}"):
            with self.subTest(gabarit=gabarit):
                forme = gabarit.format(ub)
                r = self.client.put(f"/api/usagers/{forme}", json={"nom": "BRESX"}, headers=self.a)
                self.assertEqual(r.status_code, 403, r.text)
                forme = gabarit.format(cmd_b)
                r = self.client.get(f"/api/acquisitions/commandes/{forme}", headers=self.a)
                self.assertEqual(r.status_code, 403, r.text)
        souligne = str(ub)[0] + "_" + str(ub)[1:]
        self.assertEqual(self.client.put(f"/api/usagers/{souligne}", json={"nom": "BRESX"}, headers=self.a).status_code, 403)
        cur = self.conn.cursor()
        cur.execute("SELECT nom FROM usagers WHERE id=%s", (ub,))
        self.assertEqual(cur.fetchone()[0], "BRES")
        cur.close()

    def _ligne(self, table, **colonnes):
        cur = self.conn.cursor()
        cur.execute(f"INSERT INTO {table} ({','.join(colonnes)}) VALUES ({','.join(['%s'] * len(colonnes))})",
                    list(colonnes.values()))
        identifiant = cur.lastrowid
        cur.close()
        self.addCleanup(self._retirer_ligne, table, identifiant)
        return identifiant

    def _retirer_ligne(self, table, identifiant):
        cur = self.conn.cursor()
        cur.execute(f"DELETE FROM {table} WHERE id=%s", (identifiant,))
        cur.close()

    def test_reservation_d_une_autre_bibliotheque(self):
        ub, _ = self._usager(self.site_b)
        resa = self._ligne("reservations", usager_id=ub, notice_id=self.notice, site_id=self.site_b, statut="en_attente")
        self.assertEqual(self.client.delete(f"/api/reservations/{resa}", headers=self.a).status_code, 403)
        self.assertEqual(self.client.post(f"/api/reservations/{resa}/suspendre", json={}, headers=self.a).status_code, 403)
        self.assertNotEqual(self.client.delete(f"/api/reservations/{resa}", headers=self.b).status_code, 403)

    def test_amende_et_suspension_d_une_autre_bibliotheque(self):
        ub, _ = self._usager(self.site_b)
        amende = self._ligne("amendes", usager_id=ub, montant=1, statut="en_cours")
        self.assertEqual(self.client.patch(f"/api/amendes/{amende}", json={"statut": "annulee"}, headers=self.a).status_code, 403)
        self.assertNotEqual(self.client.patch(f"/api/amendes/{amende}", json={"statut": "annulee"}, headers=self.b).status_code, 403)
        susp = self._ligne("suspensions", usager_id=ub, date_debut=date.today(),
                           date_fin=date.today() + timedelta(days=3), motif="BRES")
        self.assertEqual(self.client.post(f"/api/amendes/suspensions/{susp}/lever", json={}, headers=self.a).status_code, 403)
        self.assertNotEqual(self.client.post(f"/api/amendes/suspensions/{susp}/lever", json={}, headers=self.b).status_code, 403)

    def test_periodique_d_une_autre_bibliotheque(self):
        abo = self._ligne("periodiques_abonnements", notice_id=self.notice, site_id=self.site_b)
        self.assertEqual(self.client.get(f"/api/periodiques/{abo}", headers=self.a).status_code, 200, "catalogue commun")
        self.assertEqual(self.client.put(f"/api/periodiques/{abo}", json={"cote": "BRESX"}, headers=self.a).status_code, 403)
        self.assertEqual(self.client.post(f"/api/periodiques/{abo}/generer", json={}, headers=self.a).status_code, 403)
        self.assertEqual(self.client.post("/api/periodiques", json={"notice_id": self.notice, "site_id": self.site_b}, headers=self.a).status_code, 403)
        etat = self._ligne("periodiques_etat_collection", notice_id=self.notice, site_id=self.site_b)
        self.assertEqual(self.client.put(f"/api/periodiques/etat-collection/{etat}", json={"note_interne": "BRESX"}, headers=self.a).status_code, 403)

    def test_peb_d_un_lecteur_d_une_autre_bibliotheque(self):
        ub, _ = self._usager(self.site_b)
        peb = self._ligne("peb_demandes", usager_id=ub, titre="BRES")
        self.assertEqual(self.client.patch(f"/api/peb/{peb}", json={"notes": "BRESX"}, headers=self.a).status_code, 403)
        self.assertEqual(self.client.delete(f"/api/peb/{peb}", headers=self.a).status_code, 403)
        self.assertNotEqual(self.client.patch(f"/api/peb/{peb}", json={"notes": "BRESX"}, headers=self.b).status_code, 403)

    def test_portail_et_action_culturelle_d_une_autre_bibliotheque(self):
        jeton = uuid.uuid4().hex[:8]
        c = self.client
        self.assertEqual(c.put(f"/api/admin/portail/bibliotheques/{self.site_b}", json={"slug": "bres-x"}, headers=self.a).status_code, 403)
        article = self._ligne("portail_articles", titre="BRES", slug=f"bres-{jeton}", site_id=self.site_b)
        self.assertEqual(c.delete(f"/api/admin/portail/articles/{article}", headers=self.a).status_code, 403)
        self.assertEqual(c.post(f"/api/admin/portail/articles/{article}/publier", json={}, headers=self.a).status_code, 403)
        self.assertEqual(c.post("/api/admin/portail/articles", json={"titre": "BRES", "site_id": self.site_b}, headers=self.a).status_code, 403)
        self.assertEqual(c.post("/api/admin/portail/articles", json={"titre": "BRES"}, headers=self.a).status_code, 403, "article commun au réseau")
        coeur = self._ligne("notice_coups_de_coeur", notice_id=self.notice, site_id=self.site_b)
        self.assertEqual(c.delete(f"/api/admin/portail/coups-de-coeur/{coeur}", headers=self.a).status_code, 403)
        ferme = self._ligne("fermetures_exceptionnelles", date_debut=date.today(), date_fin=date.today(), site_id=self.site_b)
        self.assertEqual(c.delete(f"/api/admin/site-public/fermetures/{ferme}", headers=self.a).status_code, 403)
        bloc = self._ligne("blocs_contenu", slug=f"bres-{jeton}", site_id=self.site_b)
        self.assertEqual(c.delete(f"/api/admin/site-public/blocs/{bloc}", headers=self.a).status_code, 403)
        evt = self._ligne("ac_evenements", titre="BRES", date_debut=date.today(), site_id=self.site_b)
        self.assertEqual(c.delete(f"/api/action-culturelle/evenements/{evt}", headers=self.a).status_code, 403)
        inscr = self._ligne("ac_inscriptions", evenement_id=evt, nom="BRES")
        self.assertEqual(c.delete(f"/api/action-culturelle/inscriptions/{inscr}", headers=self.a).status_code, 403)
        self.assertNotEqual(c.delete(f"/api/action-culturelle/inscriptions/{inscr}", headers=self.b).status_code, 403)

    def test_objet_commun_au_reseau_ferme_a_l_agent_limite(self):
        jeton = uuid.uuid4().hex[:8]
        c = self.client
        bloc = self._ligne("blocs_contenu", slug=f"bres-{jeton}", site_id=None)
        self.assertEqual(c.delete(f"/api/admin/site-public/blocs/{bloc}", headers=self.a).status_code, 403)
        ferme = self._ligne("fermetures_exceptionnelles", date_debut=date.today(), date_fin=date.today(), site_id=None)
        self.assertEqual(c.delete(f"/api/admin/site-public/fermetures/{ferme}", headers=self.a).status_code, 403)
        evt = self._ligne("ac_evenements", titre="BRES", date_debut=date.today(), site_id=None)
        self.assertEqual(c.delete(f"/api/action-culturelle/evenements/{evt}", headers=self.a).status_code, 403)
        self.assertEqual(c.get(f"/api/action-culturelle/evenements/{evt}", headers=self.a).status_code, 200)
        self.assertNotEqual(c.delete(f"/api/admin/site-public/blocs/{bloc}", headers=self.libre).status_code, 403)

    def test_fermeture_d_un_agent_limite_reste_a_son_site(self):
        c = self.client
        jour = (date.today() + timedelta(days=400)).isoformat()
        corps = {"date_debut": jour, "date_fin": jour, "site_id": self.site_a}
        for portee in ("institution", "reseau", None):
            r = c.post("/api/admin/site-public/fermetures", json={**corps, "portee": portee}, headers=self.a)
            self.assertEqual(r.status_code, 403, r.text)
        self.assertEqual(c.post("/api/admin/site-public/fermetures/jours-feries", json={"annee": 2099}, headers=self.a).status_code, 403)
        self.assertEqual(c.delete("/api/admin/site-public/fermetures/jours-feries/2099", headers=self.a).status_code, 403)
        horaire = [{"site_id": self.site_b, "jour_semaine": 1, "ferme": True}]
        self.assertEqual(c.put("/api/admin/site-public/horaires", json=horaire, headers=self.a).status_code, 403)

    def test_bloc_brouillon_et_restauration_ne_changent_pas_de_bibliotheque(self):
        jeton = uuid.uuid4().hex[:8]
        c = self.client
        bloc = self._ligne("blocs_contenu", slug=f"bres-{jeton}", site_id=self.site_a, type="texte")
        corps = {"slug": f"bres-{jeton}", "type": "texte", "site_id": self.site_b}
        self.assertEqual(c.post(f"/api/admin/site-public/blocs/{bloc}/draft", json=corps, headers=self.a).status_code, 403)
        hist = self._ligne("blocs_contenu_history", bloc_id=bloc, action="update", slug=f"bres-{jeton}", type="texte", site_id=self.site_b)
        self.assertEqual(c.post(f"/api/admin/site-public/blocs/{bloc}/restore/{hist}", json={}, headers=self.a).status_code, 403)
        brouillon = self._ligne("blocs_contenu_history", bloc_id=bloc, action="draft", slug=f"bres-{jeton}", type="texte", site_id=self.site_b)
        self.assertEqual(c.post(f"/api/admin/site-public/blocs/{bloc}/publish-draft/{brouillon}", json={}, headers=self.a).status_code, 403)
        cur = self.conn.cursor()
        cur.execute("SELECT site_id FROM blocs_contenu WHERE id=%s", (bloc,))
        self.assertEqual(cur.fetchone()[0], self.site_a)
        cur.close()

    def test_fiche_d_evenement_suit_la_visibilite_des_lecteurs(self):
        evt = self._ligne("ac_evenements", titre="BRES", date_debut=date.today(), site_id=self.site_b)
        self._reglages(usagers_visibilite="site")
        self.addCleanup(self._reglages, usagers_visibilite="reseau")
        self.assertEqual(self.client.get(f"/api/action-culturelle/evenements/{evt}", headers=self.a).status_code, 403)

    def test_liste_de_sites_illisible_n_ouvre_rien(self):
        cur = self.conn.cursor()
        self._agent(cur, "r", [])
        uid = self.comptes[-1]
        cur.execute("UPDATE utilisateurs SET sites_access=%s WHERE id=%s", ('["abc"]', uid))
        cur.close()
        self.assertEqual(perimetre.sites_du_compte(self.conn, {"sub": str(uid), "role": "user"}), perimetre.AUCUN_SITE)
        cur = self.conn.cursor()
        cur.execute("UPDATE utilisateurs SET sites_access=%s WHERE id=%s", ("[]", uid))
        cur.close()
        self.assertIsNone(perimetre.sites_du_compte(self.conn, {"sub": str(uid), "role": "user"}))


class Recensement(unittest.TestCase):
    """Toute route paramétrée de ces préfixes passe par la garde, ou justifie son absence."""
    PREFIXES = ("/api/acquisitions/", "/api/usagers/", "/api/exemplaires/", "/api/poldoc/",
                "/api/regles-circulation/", "/api/admin/abonnements/", "/api/reseau/",
                "/api/circulation/prolonger/", "/api/circulation/prets/", "/api/pnb/prets/", "/api/pnb/exemplaires/",
                "/api/reservations/", "/api/amendes/", "/api/periodiques/", "/api/peb/",
                "/api/mailing/", "/api/admin/notifications/tournees/", "/api/admin/notifications/sites/",
                "/api/circulation/secours/", "/api/transits/", "/api/navette/",
                "/api/depots/", "/api/recolement/campagnes/", "/api/materiel/items/", "/api/materiel/reservations/",
                "/api/action-culturelle/evenements/", "/api/action-culturelle/inscriptions/",
                "/api/action-culturelle/commentaires/", "/api/admin/portail/articles/",
                "/api/admin/portail/bibliotheques/", "/api/admin/portail/coups-de-coeur/",
                "/api/admin/site-public/blocs/", "/api/admin/site-public/fermetures/",
                "/api/support/")
    SANS_OBJET_DE_SITE = {
        "/api/mailing/modeles/{modele_id}": "modèle commun au réseau, sans lecteur ni bibliothèque",
        "/api/circulation/prets/exemplaire/{exemplaire_id}": "historique filtré sur les lecteurs visibles",
        "/api/support/guichet/niveaux/{code}": "réglage du guichet, réservé à l'administration générale",
        "/api/exemplaires/notice/{notice_id}": "catalogue commun ; l'écriture nomme son site dans le corps",
        "/api/poldoc/reconduire/{annee_source}/{annee_cible}": "ne copie que les enveloppes du périmètre",
        "/api/poldoc/synthese/{annee}": "calculée sur les enveloppes du périmètre",
        "/api/admin/site-public/fermetures/jours-feries/{annee}": "suppression du réseau, refusée à l'agent limité",
        "/api/reservations/notice/{notice_id}": "file d'attente d'une notice du catalogue commun",
        "/api/periodiques/etat-collection/notice/{notice_id}": "catalogue commun",
        "/api/periodiques/etat-collection/recalculer/{notice_id}": "recalcul sans saisie à partir des fascicules reçus",
        "/api/reseau/statuts-exemplaire/{famille}/{code}": "référentiel du réseau, administrateur général seul",
    }

    def test_aucune_route_ne_passe_a_cote(self):
        echappees = []
        for chemin in app.openapi()["paths"]:
            if "{" not in chemin or not chemin.startswith(self.PREFIXES) or chemin in self.SANS_OBJET_DE_SITE:
                continue
            concret = re.sub(r"\{[^}]+\}", "1", chemin)
            gardee = (any(f.motif.match(concret) for f in garde_perimetre.FAMILLES)
                      or garde_perimetre.RESERVEES_RESEAU.match(concret))
            if not gardee:
                echappees.append(chemin)
        self.assertEqual(echappees, [])


if __name__ == "__main__":
    unittest.main()
