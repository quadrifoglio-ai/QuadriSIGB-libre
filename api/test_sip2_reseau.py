"""Automate de prêt (SIP2) dans un réseau : joue les messages sur la base de banc.

Le service SIP2 vit à côté de l'API et lit la même base. Il doit retrouver un lecteur par
n'importe laquelle de ses cartes et refuser les mêmes prêts que la banque de prêt : carte
absente, quotas de la carte, de la bibliothèque et du réseau, règle par section ou fonds,
statut propre à l'établissement. Le banc crée ses lignes avec le préfixe BRSIP et les
retire à la fin.

Usage : le dossier `sip2` du dépôt doit être lisible, à côté de `api` ou monté sur /sip2.
"""
import importlib.util
import os
import sys
import unittest
import uuid
from datetime import date, timedelta

import init_db


def _charger_sip2():
    """Charge le service sous ses propres noms : son `db` n'est pas celui de l'API."""
    ici = os.path.dirname(os.path.abspath(__file__))
    dossier = next((d for d in (os.path.join(ici, "..", "sip2"), "/sip2") if os.path.isfile(os.path.join(d, "handlers.py"))), None)
    if dossier is None:
        raise unittest.SkipTest("dossier sip2 introuvable")
    sauvegarde = {nom: sys.modules.get(nom) for nom in ("db", "protocol", "handlers")}
    sys.path.insert(0, dossier)
    try:
        for nom in sauvegarde:
            sys.modules.pop(nom, None)
        specification = importlib.util.spec_from_file_location("handlers", os.path.join(dossier, "handlers.py"))
        module = importlib.util.module_from_spec(specification)
        sys.modules["handlers"] = module
        specification.loader.exec_module(module)
        return module, sys.modules["protocol"], sys.modules["db"]
    finally:
        sys.path.remove(dossier)
        for nom, valeur in sauvegarde.items():
            sys.modules.pop(nom, None)
            if valeur is not None:
                sys.modules[nom] = valeur


handlers, protocol, db_sip2 = _charger_sip2()
JETON = uuid.uuid4().hex[:6].upper()


class Automate(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.conn = db_sip2.get_conn()
        cls.conn._cnx.autocommit = True
        # La base de banc peut avoir été servie par une version plus ancienne.
        init_db.add_fonctionnement_reseau(cls.conn)
        cur = cls.conn.cursor()
        cls.sites = []
        for rang in (1, 2):
            cur.execute("INSERT INTO sites (code, nom, actif) VALUES (%s,%s,1)",
                        (f"BS{rang}{JETON}", f"BRSIP site {rang} {JETON}"))
            cls.sites.append(cur.lastrowid)
        cls.site_a, cls.site_b = cls.sites
        cur.execute("INSERT INTO notices () VALUES ()")
        cls.notice = cur.lastrowid
        cur.execute("SELECT cle, valeur FROM parametres_globaux WHERE cle IN ('reseau_cartes_mode','reseau_quota_pret')")
        cls.reglages = dict(cur.fetchall())
        cls.usagers, cls.abonnements, cls.regles, cls.statuts = [], [], [], []
        cur.close()

    @classmethod
    def tearDownClass(cls):
        cur = cls.conn.cursor()
        for cle in ("reseau_cartes_mode", "reseau_quota_pret"):
            cur.execute("DELETE FROM parametres_globaux WHERE cle=%s", (cle,))
            if cle in cls.reglages:
                cur.execute("INSERT INTO parametres_globaux (cle, valeur) VALUES (%s,%s)", (cle, cls.reglages[cle]))
        for i in cls.regles:
            cur.execute("DELETE FROM regles_circulation WHERE id=%s", (i,))
        cur.execute("SELECT id FROM exemplaires WHERE notice_id=%s", (cls.notice,))
        for (i,) in cur.fetchall():
            cur.execute("DELETE FROM prets WHERE exemplaire_id=%s", (i,))
            cur.execute("DELETE FROM circulation_log WHERE exemplaire_id=%s", (i,))
        cur.execute("DELETE FROM exemplaires WHERE notice_id=%s", (cls.notice,))
        cur.execute("DELETE FROM notices WHERE id=%s", (cls.notice,))
        for i in cls.usagers:
            cur.execute("DELETE FROM usager_cartes WHERE usager_id=%s", (i,))
            cur.execute("DELETE FROM usagers WHERE id=%s", (i,))
        for i in cls.abonnements:
            cur.execute("DELETE FROM types_abonnement WHERE id=%s", (i,))
        for code in cls.statuts:
            cur.execute("DELETE FROM exemplaire_statuts WHERE famille='statut' AND code=%s", (code,))
        for i in cls.sites:
            cur.execute("DELETE FROM sites WHERE id=%s", (i,))
        cur.close()
        cls.conn.close()

    # ── Outils ───────────────────────────────────────────────────────────────
    def _sql(self, requete, valeurs=()):
        cur = self.conn.cursor()
        cur.execute(requete, valeurs)
        rang = cur.lastrowid
        cur.close()
        return rang

    def _reglage(self, cle, valeur):
        self._sql("DELETE FROM parametres_globaux WHERE cle=%s", (cle,))
        self._sql("INSERT INTO parametres_globaux (cle, valeur) VALUES (%s,%s)", (cle, valeur))

    def _abonnement(self, **colonnes):
        champs = {"nom": f"BRSIP abo {uuid.uuid4().hex[:6]}", **colonnes}
        rang = self._sql(f"INSERT INTO types_abonnement ({','.join(champs)}) VALUES ({','.join(['%s'] * len(champs))})",
                         list(champs.values()))
        self.abonnements.append(rang)
        return rang

    def _lecteur(self, site=None, abonnement=None):
        numero = f"BRSIP{uuid.uuid4().hex[:10]}"
        rang = self._sql("INSERT INTO usagers (numero, nom, actif, site_id, type_abonnement_id) VALUES (%s,'BRSIP',1,%s,%s)",
                         (numero, site, abonnement))
        self.usagers.append(rang)
        return rang, numero

    def _carte(self, usager, site, abonnement=None, expiration=None):
        numero = f"BRSIPC{uuid.uuid4().hex[:10]}"
        self._sql("INSERT INTO usager_cartes (usager_id, site_id, numero, type_abonnement_id, date_expiration, actif) "
                  "VALUES (%s,%s,%s,%s,%s,1)", (usager, site, numero, abonnement, expiration))
        return numero

    def _exemplaire(self, site, statut="disponible", section=None):
        code = f"BRSIPX{uuid.uuid4().hex[:12]}"
        self._sql("INSERT INTO exemplaires (notice_id, code_barres, statut, pret_possible, site_id, section) "
                  "VALUES (%s,%s,%s,1,%s,%s)", (self.notice, code, statut, site, section))
        return code

    def _pret(self, lecteur, code, site):
        now = protocol.sip_date()
        message = f"11YN{now}{now}AO{handlers.INSTITUTION_ID}|AA{lecteur}|AB{code}|AC|"
        reponse = handlers.handle_checkout(protocol.parse_message(message), {"site_id": site})
        return reponse[2] == "1", reponse

    # ── Parcours ─────────────────────────────────────────────────────────────
    def test_lecteur_retrouve_par_sa_carte_de_bibliotheque(self):
        uid, principal = self._lecteur(self.site_a)
        carte = self._carte(uid, self.site_b)
        for numero in (principal, carte):
            cur = self.conn.cursor()
            cur.execute(handlers._PATRON_SELECT, (numero,))
            lignes = cur.fetchall()
            cur.close()
            self.assertEqual([l[0] for l in lignes], [uid], numero)
        cur = self.conn.cursor()
        cur.execute(handlers._PATRON_SELECT, (f"BRSIP-inconnu-{JETON}",))
        self.assertEqual(cur.fetchall(), [])
        cur.close()

    def test_inscription_du_site_et_carte_bloquee(self):
        uid, principal = self._lecteur(self.site_a)
        # L'échéance du site de l'automate commande, comme au guichet.
        self._sql("INSERT INTO usager_inscriptions (usager_id, site_id, date_expiration, origine) VALUES (%s,%s,%s,'BLOT4')",
                  (uid, self.site_a, date.today() - timedelta(days=1)))
        self._sql("INSERT INTO usager_inscriptions (usager_id, site_id, date_expiration, origine) VALUES (%s,%s,%s,'BLOT4')",
                  (uid, self.site_b, date.today() + timedelta(days=30)))
        ok, reponse = self._pret(principal, self._exemplaire(self.site_a), self.site_a)
        self.assertFalse(ok)
        self.assertIn("expiré", reponse)
        ok, reponse = self._pret(principal, self._exemplaire(self.site_b), self.site_b)
        self.assertTrue(ok, reponse)
        # Carte bloquée : plus de prêt à l'automate.
        self._sql("INSERT INTO usager_marqueurs (usager_id, type_marqueur, message, bloquant) VALUES (%s,'carte_perdue','BLOT4',1)", (uid,))
        ok, reponse = self._pret(principal, self._exemplaire(self.site_b), self.site_b)
        self.assertFalse(ok)
        self.assertIn("bloquée", reponse)

    def test_carte_fermee_refuse_la_prolongation(self):
        for fermeture in ("usager_marqueurs", "suspensions"):
            uid, numero = self._lecteur(self.site_a)
            code = self._exemplaire(self.site_a)
            self.assertTrue(self._pret(numero, code, self.site_a)[0])
            echeance = self._echeance(code)
            if fermeture == "usager_marqueurs":
                self._sql("INSERT INTO usager_marqueurs (usager_id, type_marqueur, message, bloquant) VALUES (%s,'carte_perdue','BLOT4',1)", (uid,))
                attendu = "bloquée"
            else:
                self._sql("INSERT INTO suspensions (usager_id, date_debut, date_fin, motif, levee) VALUES (%s,%s,%s,'BLOT4',0)",
                          (uid, date.today(), date.today() + timedelta(days=5)))
                attendu = "suspendu"
            ok, reponse = self._renouveler(numero, code)
            self.assertFalse(ok, reponse)
            self.assertIn(attendu, reponse)
            now = protocol.sip_date()
            tous = handlers.handle_renew_all(protocol.parse_message(f"65{now}AO{handlers.INSTITUTION_ID}|AA{numero}|"), {})
            self.assertEqual(tous[2], "0", tous)
            self.assertIn(attendu, tous)
            self.assertEqual(self._echeance(code), echeance, "aucune date ne bouge")
            self._sql(f"DELETE FROM {fermeture} WHERE usager_id=%s", (uid,))
            self.assertTrue(self._renouveler(numero, code)[0], "levée, la prolongation repart")

    def test_prolongation_controle_le_mot_de_passe(self):
        uid, numero = self._lecteur(self.site_a)
        code = self._exemplaire(self.site_a)
        self.assertTrue(self._pret(numero, code, self.site_a)[0])
        import bcrypt
        self._sql("UPDATE usagers SET sip2_pin=%s WHERE id=%s", (bcrypt.hashpw(b"blot4-secret", bcrypt.gensalt()).decode(), uid))
        now = protocol.sip_date()
        def renouveler(mot):
            suite = f"AD{mot}|" if mot else ""
            return handlers.handle_renew(protocol.parse_message(f"29NN{now}{now}AO{handlers.INSTITUTION_ID}|AA{numero}|{suite}AB{code}|"), {})
        for mot in (None, "faux"):
            reponse = renouveler(mot)
            self.assertEqual(reponse[2], "0", reponse)
            self.assertIn("Mot de passe", reponse)
        self.assertEqual(renouveler("blot4-secret")[2], "1")

    def test_sans_carte_la_bibliotheque_voisine_refuse(self):
        self._reglage("reseau_cartes_mode", "multiple")
        try:
            uid, principal = self._lecteur(self.site_a)
            ok, reponse = self._pret(principal, self._exemplaire(self.site_b), self.site_b)
            self.assertFalse(ok)
            self.assertIn("pas de carte", reponse)
            ok, reponse = self._pret(principal, self._exemplaire(self.site_a), self.site_a)
            self.assertTrue(ok, reponse)
            self._carte(uid, self.site_b, expiration=date.today() - timedelta(days=1))
            ok, reponse = self._pret(principal, self._exemplaire(self.site_b), self.site_b)
            self.assertFalse(ok)
            self.assertIn("expirée", reponse)
        finally:
            self._reglage("reseau_cartes_mode", "unique")

    def test_quota_de_la_carte_compte_a_sa_bibliotheque(self):
        fiche = self._abonnement(quota_pret=1)
        locale = self._abonnement(quota_pret=2)
        uid, principal = self._lecteur(self.site_a, fiche)
        self._carte(uid, self.site_b, locale)
        self.assertTrue(self._pret(principal, self._exemplaire(self.site_a), self.site_a)[0])
        self.assertTrue(self._pret(principal, self._exemplaire(self.site_b), self.site_b)[0],
                        "le prêt de la fiche ne pèse pas sur le quota de la carte")
        self.assertTrue(self._pret(principal, self._exemplaire(self.site_b), self.site_b)[0])
        ok, reponse = self._pret(principal, self._exemplaire(self.site_b), self.site_b)
        self.assertFalse(ok)
        self.assertIn("Quota de prêts atteint (2/2)", reponse)

    def test_quota_de_la_bibliotheque_et_du_reseau(self):
        abo = self._abonnement(quota_pret=50, quota_reseau=3)
        self._sql("UPDATE sites SET quota_pret_max=2 WHERE id=%s", (self.site_a,))
        try:
            _, numero = self._lecteur(self.site_a, abo)
            self.assertTrue(self._pret(numero, self._exemplaire(self.site_a), self.site_a)[0])
            self.assertTrue(self._pret(numero, self._exemplaire(self.site_a), self.site_a)[0])
            ok, reponse = self._pret(numero, self._exemplaire(self.site_a), self.site_a)
            self.assertFalse(ok)
            self.assertIn("Quota de cette bibliothèque atteint (2/2)", reponse)
            self.assertTrue(self._pret(numero, self._exemplaire(self.site_b), self.site_b)[0])
            ok, reponse = self._pret(numero, self._exemplaire(self.site_b), self.site_b)
            self.assertFalse(ok)
            self.assertIn("Quota du réseau atteint (3/3)", reponse)
        finally:
            self._sql("UPDATE sites SET quota_pret_max=NULL WHERE id=%s", (self.site_a,))

    def test_regle_de_section_appliquee_a_cette_section_seulement(self):
        section = f"BS{JETON}"
        regle = self._sql("INSERT INTO regles_circulation (site_id, section, duree_pret_jours, duree_prolongation_jours, "
                          "pret_possible, reservable) VALUES (%s,%s,7,7,0,1)", (self.site_a, section))
        self.regles.append(regle)
        _, numero = self._lecteur(self.site_a)
        ok, reponse = self._pret(numero, self._exemplaire(self.site_a, section=section), self.site_a)
        self.assertFalse(ok)
        self.assertIn("pas prêtable", reponse)
        self.assertTrue(self._pret(numero, self._exemplaire(self.site_a), self.site_a)[0],
                        "la règle d'une section ne touche pas le reste du fonds")
        self._sql("UPDATE regles_circulation SET pret_possible=1 WHERE id=%s", (regle,))
        self.assertTrue(self._pret(numero, self._exemplaire(self.site_a, section=section), self.site_a)[0])
        cur = self.conn.cursor()
        cur.execute("SELECT DATEDIFF(date_retour_prevue, date_pret) FROM prets WHERE usager_id=%s ORDER BY id DESC LIMIT 1",
                    (self.usagers[-1],))
        self.assertEqual(cur.fetchone()[0], 7, "la durée vient de la règle")
        cur.close()

    # ── Prolongation : même règle qu'au prêt, à l'automate et à la banque de prêt ──
    def _renouveler(self, lecteur, code):
        now = protocol.sip_date()
        reponse = handlers.handle_renew(protocol.parse_message(f"29NN{now}{now}AO{handlers.INSTITUTION_ID}|AA{lecteur}|AB{code}|AC|"), {})
        return reponse[2] == "1", reponse

    def _renouveler_tout(self, lecteur):
        now = protocol.sip_date()
        reponse = handlers.handle_renew_all(protocol.parse_message(f"65{now}AO{handlers.INSTITUTION_ID}|AA{lecteur}|AC|"), {})
        return int(reponse[3:7]), int(reponse[7:11]), reponse

    def _deux_cartes(self):
        """Fiche sans plafond ; carte de A sans prolongation, carte de B avec deux prolongations."""
        fiche, abo_a, abo_b = self._abonnement(), self._abonnement(), self._abonnement()
        for abonnement, plafond, duree in ((fiche, 9, 30), (abo_a, 0, 3), (abo_b, 2, 5)):
            self.regles.append(self._sql(
                "INSERT INTO regles_circulation (type_abonnement_id, duree_pret_jours, duree_prolongation_jours, "
                "nb_prolongations_max, pret_possible, reservable) VALUES (%s,7,%s,%s,1,1)", (abonnement, duree, plafond)))
        uid, numero = self._lecteur(self.site_a, fiche)
        self._carte(uid, self.site_a, abo_a)
        self._carte(uid, self.site_b, abo_b)
        return uid, numero

    def _echeance(self, code):
        cur = self.conn.cursor()
        cur.execute("SELECT p.date_retour_prevue, p.id FROM prets p JOIN exemplaires e ON e.id=p.exemplaire_id "
                    "WHERE e.code_barres=%s AND p.statut='en_cours'", (code,))
        ligne = cur.fetchone()
        cur.close()
        return ligne

    def test_prolongation_a_l_automate_selon_la_carte_du_pret(self):
        uid, numero = self._deux_cartes()
        code_a, code_b = self._exemplaire(self.site_a), self._exemplaire(self.site_b)
        self.assertTrue(self._pret(numero, code_a, self.site_a)[0])
        self.assertTrue(self._pret(numero, code_b, self.site_b)[0])
        ok, reponse = self._renouveler(numero, code_a)
        self.assertFalse(ok, "la carte de A interdit la prolongation")
        self.assertIn("maximum de prolongations atteint (0)", reponse)
        avant = self._echeance(code_b)[0]
        self.assertTrue(self._renouveler(numero, code_b)[0])
        self.assertEqual((self._echeance(code_b)[0] - avant).days, 5, "la durée suit la carte de B")
        # Renouveler tout : le prêt de B passe encore une fois, celui de A jamais.
        renouveles, refuses, reponse = self._renouveler_tout(numero)
        self.assertEqual((renouveles, refuses), (1, 1), reponse)
        self.assertFalse(self._renouveler(numero, code_b)[0], "le plafond de la carte de B est atteint")

    def test_prolongation_a_la_banque_de_pret_selon_la_carte_du_pret(self):
        from fastapi.testclient import TestClient
        from auth import create_token
        from main import app
        client = TestClient(app, raise_server_exceptions=False)
        admin = {"Authorization": "Bearer " + create_token(
            {"sub": "1", "login": "banc", "role": "admin_general", "permissions": {}})}
        uid, numero = self._deux_cartes()
        code_a, code_b = self._exemplaire(self.site_a), self._exemplaire(self.site_b)
        for code, site in ((code_a, self.site_a), (code_b, self.site_b)):
            r = client.post("/api/circulation/pret", json={"code_barres": code, "usager_id": uid, "site_pret_id": site}, headers=admin)
            self.assertEqual(r.status_code, 200, r.text)
        pret_a, pret_b = self._echeance(code_a)[1], self._echeance(code_b)[1]
        r = client.post(f"/api/circulation/prolonger/{pret_a}", json={}, headers=admin)
        self.assertEqual(r.status_code, 400, r.text)
        self.assertIn("(0)", r.json()["detail"])
        for _ in range(2):
            r = client.post(f"/api/circulation/prolonger/{pret_b}", json={}, headers=admin)
            self.assertEqual(r.status_code, 200, r.text)
        r = client.post(f"/api/circulation/prolonger/{pret_b}", json={}, headers=admin)
        self.assertEqual(r.status_code, 400, r.text)
        self.assertIn("(2)", r.json()["detail"])

    def test_prolongation_sans_carte_suit_la_fiche(self):
        fiche = self._abonnement()
        self.regles.append(self._sql(
            "INSERT INTO regles_circulation (type_abonnement_id, duree_pret_jours, duree_prolongation_jours, "
            "nb_prolongations_max, pret_possible, reservable) VALUES (%s,7,4,0,1,1)", (fiche,)))
        _, numero = self._lecteur(self.site_a, fiche)
        code = self._exemplaire(self.site_a)
        self.assertTrue(self._pret(numero, code, self.site_a)[0])
        self.assertFalse(self._renouveler(numero, code)[0])

    def test_statut_propre_a_l_etablissement(self):
        pretable, ferme = f"bs{JETON}p".lower(), f"bs{JETON}f".lower()
        for code, valeur in ((pretable, 1), (ferme, 0)):
            self._sql("INSERT INTO exemplaire_statuts (famille, code, libelle, pretable) VALUES ('statut',%s,'BRSIP',%s)",
                      (code, valeur))
            self.statuts.append(code)
        _, numero = self._lecteur(self.site_a)
        self.assertTrue(self._pret(numero, self._exemplaire(self.site_a, statut=pretable), self.site_a)[0])
        ok, reponse = self._pret(numero, self._exemplaire(self.site_a, statut=ferme), self.site_a)
        self.assertFalse(ok)
        self.assertIn("non disponible", reponse)


if __name__ == "__main__":
    unittest.main()
