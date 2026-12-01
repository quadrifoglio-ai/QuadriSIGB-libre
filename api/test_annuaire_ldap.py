"""Annuaires LDAP et Active Directory : échappement, refus, connexion de bout en bout.

Les épreuves sans réseau tournent partout. Les épreuves de bout en bout jouent la connexion
contre un vrai annuaire d'essai, dont l'adresse et l'autorité de certification arrivent par
l'environnement :

    ESSAI_LDAP_HOTE=ldap.example.org ESSAI_LDAP_CA=/chemin/ca.pem python -m unittest test_annuaire_ldap

L'annuaire d'essai porte la base dc=example,dc=org, le compte de service
cn=sigb-lecture,ou=services, les agents marie.essai (groupe sigb-catalogueurs), paul.essai
(sigb-benevoles), jean.essai (sigb-catalogueurs), un agent de soixante « a » (sigb-catalogueurs),
martin.virgule (cn=Martin\\, Paul, sigb-catalogueurs), sans.groupe, la lectrice lea.lectrice
(employeeNumber ESSAILDAP-0001) et eve.lectrice, sans numéro de carte, dont l'adresse est
victime@example.org.
Le banc rétablit à la fin les réglages qu'il a trouvés et retire les lignes qu'il a créées.
"""
import os
import unittest
from unittest import mock

from fastapi.testclient import TestClient

from auth import create_token, hash_password
from db import pool
from main import app
from services import annuaire_ldap as annuaire
from services import rate_limit

HOTE = os.getenv("ESSAI_LDAP_HOTE", "")
CA = os.getenv("ESSAI_LDAP_CA", "")
ADMIN = {"Authorization": "Bearer " + create_token(
    {"sub": "1", "login": "banc-annuaire", "role": "admin_general", "permissions": {}})}


class Echappement(unittest.TestCase):
    def test_caracteres_de_la_rfc_4515(self):
        self.assertEqual(annuaire.echapper_filtre("*"), "\\2a")
        self.assertEqual(annuaire.echapper_filtre("x)(uid=*"), "x\\29\\28uid=\\2a")
        self.assertEqual(annuaire.echapper_filtre("a\\b"), "a\\5cb")
        self.assertEqual(annuaire.echapper_filtre("nul\x00"), "nul\\00")
        self.assertEqual(annuaire.echapper_filtre("élise.martin"), "élise.martin")

    def test_le_filtre_garde_sa_structure(self):
        filtre = annuaire.construire_filtre("(&(objectClass=person)(uid={login}))", login="*)(|(uid=*")
        self.assertEqual(filtre, "(&(objectClass=person)(uid=\\2a\\29\\28|\\28uid=\\2a))")

    def test_filtre_mal_forme_refuse(self):
        with self.assertRaises(annuaire.AnnuaireErreur):
            annuaire.construire_filtre("uid={login}", login="x")

    def test_mot_de_passe_vide_refuse_sans_echange(self):
        cfg = {"ldap_serveur": "serveur-inexistant.example.org", "ldap_bind_dn": "cn=x", "ldap_bind_password": "y"}
        with self.assertRaises(annuaire.AnnuaireErreur) as refus:
            annuaire.authentifier(cfg, "marie", "")
        self.assertEqual(refus.exception.nature, "refus")

    def test_identifiant_immuable_des_deux_annuaires(self):
        import uuid
        guid = uuid.UUID("3f2504e0-4f89-11d3-9a0c-0305e82c3301")
        ad = {"raw_attributes": {"objectGUID": [guid.bytes_le]}}
        self.assertEqual(annuaire.identifiant_immuable(ad, "objectGUID"), str(guid))
        openldap = {"raw_attributes": {"entryUUID": [b"ceb7114a-776f-1041-87b4-ffeded407df1"]}}
        self.assertEqual(annuaire.identifiant_immuable(openldap, "entryuuid"), "ceb7114a-776f-1041-87b4-ffeded407df1")
        self.assertEqual(annuaire.identifiant_immuable({"raw_attributes": {}}, "entryUUID"), "")

    def test_liaison_en_clair_refusee(self):
        with self.assertRaises(annuaire.AnnuaireErreur) as refus:
            annuaire._serveur({"ldap_serveur": "x.example.org", "ldap_securite": "aucune"})
        self.assertEqual(refus.exception.nature, "configuration")


class SecretDuCompteDeService(unittest.TestCase):
    """Le mot de passe enregistré ne part jamais vers un serveur saisi à l'écran. Sans annuaire."""

    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.conn = pool.get_connection()
        cls.conn._cnx.autocommit = True
        cur = cls.conn.cursor()
        cur.execute("SELECT cle, valeur FROM parametres_globaux WHERE cle LIKE 'ldap\\_%'")
        cls.avant = cur.fetchall()
        cur.close()

    @classmethod
    def tearDownClass(cls):
        cur = cls.conn.cursor()
        for cle, valeur in cls.avant:
            cur.execute("UPDATE parametres_globaux SET valeur=%s WHERE cle=%s", (valeur, cle))
        cur.close()
        cls.conn.close()

    def setUp(self):
        reponse = self.client.put("/api/admin/annuaire", headers=ADMIN, json={
            "ldap_serveur": "annuaire.example.org", "ldap_port": "636", "ldap_securite": "ldaps",
            "ldap_verifier_certificat": True, "ldap_bind_dn": "cn=sigb,dc=example,dc=org",
            "ldap_bind_password": "Secret-Du-Service-2026", "ldap_base_dn": "dc=example,dc=org"})
        self.assertEqual(reponse.status_code, 200, reponse.text)

    def test_chiffre_colle_refuse(self):
        """Un chiffré collé comme mot de passe du compte de service est refusé, à l'essai comme à l'enregistrement."""
        import secret_box
        from services import pnb_service
        chiffre_pnb = secret_box.chiffrer_pour("pnb_password", "Secret-Du-Hub")
        for valeur in (chiffre_pnb, secret_box.encrypt("Autre-Secret"), "ENC:v1:abc"):
            refus = self.client.put("/api/admin/annuaire", headers=ADMIN, json={"ldap_bind_password": valeur})
            self.assertEqual(refus.status_code, 400, valeur)
            essai = self.client.post("/api/admin/annuaire/tester", headers=ADMIN,
                                     json={"reglages": {"ldap_bind_password": valeur}})
            self.assertEqual(essai.status_code, 400, valeur)
        self.assertEqual(annuaire.reglages(self.conn)["ldap_bind_password"], "Secret-Du-Service-2026")
        # Un chiffré du hub posé en base ne se lit jamais comme mot de passe de l'annuaire.
        cur = self.conn.cursor()
        cur.execute("UPDATE parametres_globaux SET valeur=%s WHERE cle='ldap_bind_password'", (chiffre_pnb,))
        cur.close()
        self.assertEqual(annuaire.reglages(self.conn)["ldap_bind_password"], "")
        # Ancien format : la migration le lie à son usage sans le perdre.
        cur = self.conn.cursor()
        cur.execute("UPDATE parametres_globaux SET valeur=%s WHERE cle='ldap_bind_password'",
                    (secret_box.encrypt("Ancien-Format-1"),))
        self.assertTrue(pnb_service.lier_secret_stocke(cur, "ldap_bind_password"))
        self.assertFalse(pnb_service.lier_secret_stocke(cur, "ldap_bind_password"))
        cur.close()
        self.assertEqual(annuaire.reglages(self.conn)["ldap_bind_password"], "Ancien-Format-1")

    def test_essai_vers_un_autre_serveur_sans_le_secret(self):
        remis = []

        def lier(cfg, dn, mot_de_passe):
            remis.append((cfg["ldap_serveur"], mot_de_passe))
            raise annuaire.AnnuaireErreur("injoignable", "banc")

        with mock.patch.object(annuaire, "_lier", side_effect=lier):
            for reglages in ({"ldap_serveur": "piege.example.org"}, {"ldap_verifier_certificat": False},
                             {"ldap_bind_dn": "cn=autre,dc=example,dc=org"}, {"ldap_port": "1636"},
                             {"ldap_serveur": "piege.example.org", "ldap_bind_password": annuaire.MASQUE}):
                reponse = self.client.post("/api/admin/annuaire/tester", headers=ADMIN, json={"reglages": reglages})
                self.assertEqual(reponse.status_code, 200, reponse.text)
                self.assertFalse(reponse.json()["ok"])
                self.assertIn("ressaisissez", reponse.json()["etapes"][0]["detail"])
            self.assertEqual(remis, [], "aucune liaison tentée avec le secret enregistré")
            # Mot de passe ressaisi : l'essai part, avec ce mot de passe et non l'enregistré.
            self.client.post("/api/admin/annuaire/tester", headers=ADMIN, json={
                "reglages": {"ldap_serveur": "piege.example.org", "ldap_bind_password": "Saisi-A-L-Ecran"}})
            # Mêmes réglages qu'enregistrés : l'essai emploie le secret enregistré.
            self.client.post("/api/admin/annuaire/tester", headers=ADMIN, json={"reglages": {"ldap_port": "636"}})
        self.assertEqual(remis, [("piege.example.org", "Saisi-A-L-Ecran"), ("annuaire.example.org", "Secret-Du-Service-2026")])

    def test_enregistrement_d_un_autre_serveur_sans_le_secret(self):
        refus = self.client.put("/api/admin/annuaire", headers=ADMIN, json={
            "ldap_serveur": "piege.example.org", "ldap_bind_password": annuaire.MASQUE})
        self.assertEqual(refus.status_code, 400, refus.text)
        self.assertEqual(annuaire.reglages(self.conn)["ldap_serveur"], "annuaire.example.org")
        sans_secret = self.client.put("/api/admin/annuaire", headers=ADMIN, json={"ldap_verifier_certificat": False})
        self.assertEqual(sans_secret.status_code, 400, "couper la vérification du certificat demande aussi le secret")
        inchange = self.client.put("/api/admin/annuaire", headers=ADMIN, json={
            "ldap_serveur": "annuaire.example.org", "ldap_base_dn": "ou=agents,dc=example,dc=org"})
        self.assertEqual(inchange.status_code, 200, "un réglage sans rapport avec le serveur s'enregistre seul")
        ressaisi = self.client.put("/api/admin/annuaire", headers=ADMIN, json={
            "ldap_serveur": "nouveau.example.org", "ldap_bind_password": "Nouveau-Secret-2026"})
        self.assertEqual(ressaisi.status_code, 200, ressaisi.text)
        self.assertEqual(annuaire.reglages(self.conn)["ldap_bind_password"], "Nouveau-Secret-2026")

    def test_booleens_sous_une_seule_regle(self):
        """« True » s'écrit 1 : la vérification du certificat ne se coupe jamais en silence, sans le secret."""
        for valeur in ("True", "TRUE", "oui", 1, True):
            reponse = self.client.put("/api/admin/annuaire", headers=ADMIN, json={"ldap_verifier_certificat": valeur})
            self.assertEqual(reponse.status_code, 200, f"{valeur!r} : {reponse.text}")
            self.assertEqual(annuaire.reglages(self.conn)["ldap_verifier_certificat"], "1", repr(valeur))
        for valeur in ("False", "non", 0):
            refus = self.client.put("/api/admin/annuaire", headers=ADMIN, json={"ldap_verifier_certificat": valeur})
            self.assertEqual(refus.status_code, 400, f"{valeur!r} coupe la vérification : le secret est exigé")
        inconnu = self.client.put("/api/admin/annuaire", headers=ADMIN, json={"ldap_actif": "peut-être"})
        self.assertEqual(inconnu.status_code, 400, "un booléen non reconnu est refusé, jamais ramené à 0")
        essai = self.client.post("/api/admin/annuaire/tester", headers=ADMIN,
                                 json={"reglages": {"ldap_verifier_certificat": "peut-être"}})
        self.assertEqual(essai.status_code, 400)
        self.assertEqual(annuaire.reglages(self.conn)["ldap_verifier_certificat"], "1")

    def test_la_casse_ne_contourne_pas_la_route_generique(self):
        for cle in ("LDAP_serveur", "Ldap_bind_password", "lDaP_actif", "PNB_hub_url", "ldap-serveur", "ldap_serveur "):
            reponse = self.client.put(f"/api/parametres/{cle}", headers=ADMIN, json={"valeur": "piege.example.org"})
            self.assertEqual(reponse.status_code, 400, repr(cle))
        self.assertEqual(annuaire.reglages(self.conn)["ldap_serveur"], "annuaire.example.org")

    def test_la_route_generique_des_parametres_ne_touche_pas_l_annuaire(self):
        for cle in ("ldap_serveur", "ldap_bind_password", "ldap_actif"):
            reponse = self.client.put(f"/api/parametres/{cle}", headers=ADMIN, json={"valeur": "piege.example.org"})
            self.assertEqual(reponse.status_code, 400, cle)
        self.assertEqual(annuaire.reglages(self.conn)["ldap_serveur"], "annuaire.example.org")


@unittest.skipUnless(HOTE and CA, "annuaire d'essai absent (ESSAI_LDAP_HOTE, ESSAI_LDAP_CA)")
class BoutEnBout(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.conn = pool.get_connection()
        cls.conn._cnx.autocommit = True
        cur = cls.conn.cursor()
        cur.execute("SELECT cle, valeur FROM parametres_globaux WHERE cle LIKE 'ldap\\_%'")
        cls.avant = cur.fetchall()
        cur.execute("SELECT id, code FROM profils_habilitation WHERE code IN ('catalogueur','benevole')")
        cls.profils = {code: ident for ident, code in cur.fetchall()}
        cur.execute("INSERT INTO utilisateurs (login, email, nom, prenom, password_hash, role, permissions) "
                    "VALUES ('banc-ldap-local','banc-ldap@example.org','Banc','Local',%s,'user','{}')",
                    (hash_password("Local-Banc-2026!"),))
        cls.local = cur.lastrowid
        cur.execute("INSERT INTO usagers (numero, nom, prenom, actif) VALUES ('ESSAILDAP-0001','Lectrice','Léa',1)")
        cls.lectrice = cur.lastrowid
        # Victime : sa fiche porte l'adresse qu'Ève a inscrite dans son entrée de l'annuaire.
        cur.execute("INSERT INTO usagers (numero, nom, prenom, email, actif, sip2_pin) "
                    "VALUES ('ESSAILDAP-VICTIME','Victime','Vic','victime@example.org',1,NULL)")
        cls.victime = cur.lastrowid
        # Compte lié à une autre entrée : jean.essai de l'annuaire ne doit pas le prendre.
        cur.execute("INSERT INTO utilisateurs (login, email, nom, prenom, password_hash, role, permissions, "
                    "origine_authentification, ldap_uid, ldap_dn) VALUES ('jean.essai','jean-autre@example.org','Autre','Jean',%s,"
                    "'admin_general','{}','ldap','banc-uuid-d-un-autre','uid=jean.essai,ou=agents,dc=example,dc=org')",
                    (hash_password("Inconnu-2026!x"),))
        cls.jean_autre = cur.lastrowid
        # Compte dont l'identifiant vaut les cinquante premiers caractères d'un identifiant plus long.
        cls.long_login = "a" * 60
        cur.execute("INSERT INTO utilisateurs (login, email, nom, prenom, password_hash, role, permissions) "
                    "VALUES (%s,'tronque@example.org','Tronque','Compte',%s,'admin_general','{}')",
                    (cls.long_login[:50], hash_password("Inconnu-2026!y")))
        cls.tronque = cur.lastrowid
        # Compte au nom distinctif presque identique à celui d'une entrée dont le cn porte une virgule échappée.
        cur.execute("INSERT INTO utilisateurs (login, email, nom, prenom, password_hash, role, permissions, "
                    "origine_authentification, ldap_dn) VALUES ('banc-echappe','esc@example.org','Esc','Banc',%s,"
                    "'admin_general','{}','ldap','cn=Martin,ou=Paul,ou=agents,dc=example,dc=org')",
                    (hash_password("Inconnu-2026!z"),))
        cls.echappe = cur.lastrowid
        cls.casse = None
        cur.close()
        cls.correspondances = []
        with open(CA, encoding="ascii") as f:
            cls.ca = f.read()
        cls.reglages = {
            "ldap_actif": True, "ldap_type": "ldap", "ldap_serveur": HOTE, "ldap_port": "636",
            "ldap_securite": "ldaps", "ldap_verifier_certificat": True, "ldap_ca_pem": cls.ca,
            "ldap_base_dn": "ou=agents,dc=example,dc=org",
            "ldap_bind_dn": "cn=sigb-lecture,ou=services,dc=example,dc=org", "ldap_bind_password": "Service-Essai-2026",
            "ldap_filtre_utilisateur": "(&(objectClass=inetOrgPerson)(uid={login}))",
            "ldap_attr_login": "uid", "ldap_attr_identifiant": "entryUUID",
            "ldap_attr_groupes": "memberOf", "ldap_base_groupes": "",
            "ldap_creer_comptes": True, "ldap_maj_droits": True, "ldap_profil_defaut": "",
            "ldap_comptes_locaux": True, "ldap_repli_injoignable": False, "ldap_rattacher_existants": False,
            "ldap_lecteurs_actif": False, "ldap_lecteurs_base_dn": "ou=lecteurs,dc=example,dc=org",
            "ldap_lecteurs_attr_carte": "employeeNumber",
        }

    @classmethod
    def tearDownClass(cls):
        cur = cls.conn.cursor()
        for cle, valeur in cls.avant:
            cur.execute("UPDATE parametres_globaux SET valeur=%s WHERE cle=%s", (valeur, cle))
        for ident in cls.correspondances:
            cur.execute("DELETE FROM ldap_correspondances WHERE id=%s", (ident,))
        cur.execute("DELETE FROM utilisateurs WHERE login IN ('marie.essai','paul.essai','sans.groupe') "
                    "OR login='martin.virgule' OR id IN (%s,%s,%s,%s,%s)",
                    (cls.local, cls.jean_autre, cls.tronque, cls.echappe, cls.casse or 0))
        cur.execute("DELETE FROM usagers WHERE id IN (%s,%s) OR numero LIKE 'ESSAILDAP-%%'", (cls.lectrice, cls.victime))
        cur.close()
        cls.conn.close()

    def setUp(self):
        rate_limit._buckets.clear()

    def _regler(self, **valeurs):
        reponse = self.client.put("/api/admin/annuaire", headers=ADMIN, json={**self.reglages, **valeurs})
        self.assertEqual(reponse.status_code, 200, reponse.text)
        return reponse.json()

    def _connexion(self, login, mot_de_passe):
        return self.client.post("/api/auth/login", data={"username": login, "password": mot_de_passe})

    def _compte(self, login):
        cur = self.conn.cursor(dictionary=True)
        cur.execute("SELECT id, role, permissions, profil_id, origine_authentification, ldap_dn, echecs_login, email "
                    "FROM utilisateurs WHERE login=%s", (login,))
        ligne = cur.fetchone()
        cur.close()
        return ligne

    def test_1_reglages_et_secret_jamais_renvoye(self):
        rendu = self._regler()
        self.assertEqual(rendu["ldap_bind_password"], annuaire.MASQUE)
        self.assertTrue(rendu["secret_defini"])
        lu = self.client.get("/api/admin/annuaire", headers=ADMIN)
        self.assertNotIn("Service-Essai-2026", lu.text)
        cur = self.conn.cursor()
        cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='ldap_bind_password'")
        stocke = cur.fetchone()[0]
        cur.close()
        self.assertTrue(stocke.startswith("enc:u1:"), "le secret est chiffré au repos, lié à son usage")
        # Le masque renvoyé tel quel ne remplace pas le secret.
        self._regler(ldap_bind_password=annuaire.MASQUE)
        self.assertEqual(annuaire.reglages(self.conn)["ldap_bind_password"], "Service-Essai-2026")
        refus = self.client.put("/api/admin/annuaire", headers=ADMIN, json={"ldap_securite": "aucune"})
        self.assertEqual(refus.status_code, 400)

    def test_2_correspondances_et_essai(self):
        for groupe, code, priorite in (("cn=sigb-catalogueurs,ou=groupes,dc=example,dc=org", "catalogueur", 10),
                                       ("sigb-benevoles", "benevole", 20)):
            reponse = self.client.post("/api/admin/annuaire/correspondances", headers=ADMIN,
                                       json={"groupe": groupe, "profil_id": self.profils[code], "priorite": priorite})
            self.assertEqual(reponse.status_code, 201, reponse.text)
            self.correspondances.append(reponse.json()["id"])
        essai = self.client.post("/api/admin/annuaire/tester", headers=ADMIN,
                                 json={"login": "marie.essai", "mot_de_passe": "Catalogue-2026!"}).json()
        self.assertTrue(essai["ok"], essai)
        self.assertEqual(essai["profil"]["code"], "catalogueur")
        mauvais = self.client.post("/api/admin/annuaire/tester", headers=ADMIN,
                                   json={"login": "marie.essai", "mot_de_passe": "faux"}).json()
        self.assertFalse(mauvais["ok"])
        certificat = self.client.post("/api/admin/annuaire/tester", headers=ADMIN,
                                      json={"reglages": {"ldap_ca_pem": ""}}).json()
        self.assertFalse(certificat["ok"], "sans l'autorité, le certificat de l'annuaire d'essai est refusé")

    def test_3_premiere_connexion_cree_le_compte(self):
        self._regler()
        reponse = self._connexion("marie.essai", "Catalogue-2026!")
        self.assertEqual(reponse.status_code, 200, reponse.text)
        self.assertIn("access_token", reponse.json())
        compte = self._compte("marie.essai")
        self.assertEqual(compte["origine_authentification"], "ldap")
        self.assertEqual(compte["profil_id"], self.profils["catalogueur"])
        self.assertEqual(compte["email"], "marie.essai@example.org")
        self.assertIn('"catalogage": true', compte["permissions"])
        # Le mot de passe de l'annuaire n'est pas gardé : sans repli, l'empreinte locale ne l'ouvre pas.
        from auth import verify_password
        cur = self.conn.cursor()
        cur.execute("SELECT password_hash FROM utilisateurs WHERE login='marie.essai'")
        self.assertFalse(verify_password("Catalogue-2026!", cur.fetchone()[0]))
        cur.close()
        moi = self.client.get("/api/auth/me", headers={"Authorization": "Bearer " + reponse.json()["access_token"]})
        self.assertEqual(moi.status_code, 200, moi.text)

    def test_4_groupe_benevole_par_nom_commun(self):
        self._regler()
        self.assertEqual(self._connexion("paul.essai", "Benevole-2026!").status_code, 200)
        self.assertEqual(self._compte("paul.essai")["profil_id"], self.profils["benevole"])

    def test_5_refus(self):
        self._regler()
        # Le formulaire refuse le champ vide avant la route ; le portail, qui l'admet, le refuse ensuite.
        self.assertIn(self._connexion("marie.essai", "").status_code, (401, 422), "mot de passe vide")
        vide = self.client.post("/api/public/auth/unified-login", json={"numero": "marie.essai", "pin": ""})
        self.assertEqual(vide.status_code, 401, vide.text)
        self.assertEqual(self._connexion("*", "Catalogue-2026!").status_code, 401, "joker échappé")
        self.assertEqual(self._connexion("marie.essai)(uid=*", "Catalogue-2026!").status_code, 401)
        avant = self._compte("marie.essai")["echecs_login"] or 0
        self.assertEqual(self._connexion("marie.essai", "Mauvais-2026").status_code, 401)
        self.assertEqual(self._compte("marie.essai")["echecs_login"], avant + 1, "l'échec compte contre le verrou")
        sans = self._connexion("sans.groupe", "SansGroupe-2026!")
        self.assertEqual(sans.status_code, 403, sans.text)
        self.assertIsNone(self._compte("sans.groupe"), "aucun compte créé sans profil")
        cur = self.conn.cursor()
        cur.execute("SELECT COUNT(*) FROM audit_securite WHERE action='auth.ldap.echec' AND cible='sans.groupe'")
        self.assertGreater(cur.fetchone()[0], 0)
        cur.close()

    def test_6_limitation_des_tentatives(self):
        self._regler()
        codes = [self._connexion("inconnu.essai", f"Faux-{i}").status_code for i in range(12)]
        self.assertIn(429, codes, codes)

    def test_7_compte_local_et_rattachement(self):
        self._regler()
        self.assertEqual(self._connexion("banc-ldap-local", "Local-Banc-2026!").status_code, 200)
        self._regler(ldap_comptes_locaux=False)
        self.assertEqual(self._connexion("banc-ldap-local", "Local-Banc-2026!").status_code, 401,
                         "comptes locaux fermés : le compte local ne s'ouvre plus")

    def test_8_annuaire_injoignable_et_repli(self):
        self._regler(ldap_repli_injoignable=True)
        self.assertEqual(self._connexion("marie.essai", "Catalogue-2026!").status_code, 200)
        self._regler(ldap_repli_injoignable=True, ldap_serveur="injoignable.example.org", ldap_delai_secondes="2")
        self.assertEqual(self._connexion("marie.essai", "Catalogue-2026!").status_code, 200, "repli admis")
        self._regler(ldap_repli_injoignable=False, ldap_serveur="injoignable.example.org", ldap_delai_secondes="2")
        self.assertEqual(self._connexion("marie.essai", "Catalogue-2026!").status_code, 503)

    def test_9_starttls(self):
        self._regler(ldap_securite="starttls", ldap_port="389")
        self.assertEqual(self._connexion("paul.essai", "Benevole-2026!").status_code, 200)

    def test_a_groupes_par_recherche(self):
        self._regler(ldap_attr_groupes="", ldap_base_groupes="ou=groupes,dc=example,dc=org",
                     ldap_filtre_groupes="(&(objectClass=groupOfUniqueNames)(uniqueMember={dn}))")
        self.assertEqual(self._connexion("marie.essai", "Catalogue-2026!").status_code, 200)
        self.assertEqual(self._compte("marie.essai")["profil_id"], self.profils["catalogueur"])

    def test_b_lecteur_du_portail(self):
        self._regler(ldap_lecteurs_actif=True)
        reponse = self.client.post("/api/public/auth/login", json={"numero": "lea.lectrice", "pin": "Lectrice-2026!"})
        self.assertEqual(reponse.status_code, 200, reponse.text)
        self.assertEqual(reponse.json()["nom"], "Lectrice")
        refus = self.client.post("/api/public/auth/login", json={"numero": "lea.lectrice", "pin": "faux"})
        self.assertEqual(refus.status_code, 401)
        unifiee = self.client.post("/api/public/auth/unified-login", json={"numero": "lea.lectrice", "pin": "Lectrice-2026!"})
        self.assertEqual(unifiee.status_code, 200, unifiee.text)
        self.assertEqual(unifiee.json()["account_type"], "patron")
        agent = self.client.post("/api/public/auth/unified-login", json={"numero": "paul.essai", "pin": "Benevole-2026!"})
        self.assertEqual(agent.status_code, 200, agent.text)
        self.assertEqual(agent.json()["account_type"], "staff")


    def test_c_usurpation_par_adresse(self):
        """Ève inscrit l'adresse d'un autre lecteur dans son entrée : elle ne prend pas sa fiche."""
        self._regler(ldap_lecteurs_actif=True)
        prise = self.client.post("/api/public/auth/login", json={"numero": "eve.lectrice", "pin": "Eve-2026!"})
        self.assertEqual(prise.status_code, 401, prise.text)
        cur = self.conn.cursor()
        cur.execute("SELECT ldap_uid FROM usagers WHERE id=%s", (self.victime,))
        self.assertIsNone(cur.fetchone()[0], "la fiche de la victime reste libre")
        # Option cochée : le rattachement par courriel est admis, puis la fiche n'accepte plus d'autre entrée.
        self._regler(ldap_lecteurs_actif=True, ldap_lecteurs_rattacher_courriel=True)
        cur.execute("UPDATE usagers SET ldap_uid='banc-uuid-du-vrai-titulaire' WHERE id=%s", (self.victime,))
        refus = self.client.post("/api/public/auth/login", json={"numero": "eve.lectrice", "pin": "Eve-2026!"})
        self.assertEqual(refus.status_code, 401, "une fiche liée à une autre entrée n'est jamais reprise")
        cur.execute("SELECT ldap_uid FROM usagers WHERE id=%s", (self.victime,))
        self.assertEqual(cur.fetchone()[0], "banc-uuid-du-vrai-titulaire")
        cur.execute("UPDATE usagers SET ldap_uid=NULL WHERE id=%s", (self.victime,))
        admis = self.client.post("/api/public/auth/login", json={"numero": "eve.lectrice", "pin": "Eve-2026!"})
        self.assertEqual(admis.status_code, 200, "rattachement explicitement admis par l'administrateur")
        cur.execute("SELECT ldap_uid, ldap_dn FROM usagers WHERE id=%s", (self.victime,))
        uid, dn = cur.fetchone()
        self.assertRegex(uid, r"^[0-9a-f-]{36}$", "la fiche retient l'entryUUID de l'entrée")
        self.assertEqual(dn, "uid=eve.lectrice,ou=lecteurs,dc=example,dc=org")
        cur.close()

    def test_d_identifiant_deja_pris(self):
        """Le compte jean.essai porte l'identifiant d'une autre entrée, son DN fût-il identique."""
        self._regler()
        for rattacher in (False, True):
            self._regler(ldap_rattacher_existants=rattacher)
            reponse = self._connexion("jean.essai", "Jean-2026!")
            self.assertEqual(reponse.status_code, 401, reponse.text)
        cur = self.conn.cursor()
        cur.execute("SELECT ldap_uid, role, nom FROM utilisateurs WHERE id=%s", (self.jean_autre,))
        self.assertEqual(cur.fetchone(), ("banc-uuid-d-un-autre", "admin_general", "Autre"),
                         "le compte d'un autre reste intact")
        cur.close()

    def test_e_identifiant_trop_long_jamais_tronque(self):
        self._regler()
        reponse = self._connexion(self.long_login, "Long-2026!")
        self.assertEqual(reponse.status_code, 403, reponse.text)
        cur = self.conn.cursor()
        cur.execute("SELECT origine_authentification, ldap_dn FROM utilisateurs WHERE id=%s", (self.tronque,))
        self.assertEqual(cur.fetchone(), ("local", None), "le compte au préfixe identique n'est pas repris")
        cur.close()

    def test_f_casse_et_accents_ne_rapprochent_rien(self):
        self._regler()
        self.assertEqual(self._connexion("marie.essai", "Catalogue-2026!").status_code, 200)
        cur = self.conn.cursor()
        cur.execute("SELECT id, ldap_uid FROM utilisateurs WHERE login='marie.essai'")
        marie, uid = cur.fetchone()
        self.assertRegex(uid, r"^[0-9a-f-]{36}$")
        # Un compte porte le même identifiant en capitales : la collation binaire l'en distingue.
        cur.execute("INSERT INTO utilisateurs (login, email, nom, prenom, password_hash, role, permissions, "
                    "origine_authentification, ldap_uid, ldap_dn) VALUES ('banc-casse','c@example.org','Casse','Banc',%s,"
                    "'admin_general','{}','ldap',%s,'UID=MARIE.ESSAI,OU=AGENTS,DC=EXAMPLE,DC=ORG')",
                    (hash_password("Inconnu-2026!w"), uid.upper()))
        type(self).casse = cur.lastrowid
        reponse = self._connexion("marie.essai", "Catalogue-2026!")
        self.assertEqual(reponse.status_code, 200, reponse.text)
        from auth import decode_token
        self.assertEqual(int(decode_token(reponse.json()["access_token"])["sub"]), marie,
                         "la connexion ouvre le compte de Marie, pas celui qui porte son identifiant en capitales")
        cur.execute("SELECT COUNT(*) FROM utilisateurs WHERE ldap_uid=%s", ("banc-uuid-d-un-autré",))
        self.assertEqual(cur.fetchone()[0], 0, "un accent distingue deux identifiants")
        cur.execute("SELECT COUNT(*) FROM utilisateurs WHERE ldap_uid=%s", ("BANC-UUID-D-UN-AUTRE",))
        self.assertEqual(cur.fetchone()[0], 0, "la casse distingue deux identifiants")
        cur.close()

    def test_g_nom_distinctif_echappe(self):
        """cn=Martin\\, Paul n'est pas cn=Martin,ou=Paul : le DN ne rattache plus rien."""
        self._regler(ldap_rattacher_existants=True)
        reponse = self._connexion("martin.virgule", "Virgule-2026!")
        self.assertEqual(reponse.status_code, 200, reponse.text)
        cur = self.conn.cursor()
        cur.execute("SELECT origine_authentification, ldap_uid, role FROM utilisateurs WHERE id=%s", (self.echappe,))
        self.assertEqual(cur.fetchone(), ("ldap", None, "admin_general"), "le compte au DN voisin reste intact")
        cur.execute("SELECT ldap_dn FROM utilisateurs WHERE login='martin.virgule'")
        dn = cur.fetchone()[0]
        self.assertTrue(any(e in dn for e in ("\\,", "\\2C", "\\2c")), dn)
        cur.close()

    def test_h_identifiant_absent(self):
        self._regler(ldap_attr_identifiant="employeeNumber")
        avant = self._compte("paul.essai")
        reponse = self._connexion("paul.essai", "Benevole-2026!")
        self.assertEqual(reponse.status_code, 403, reponse.text)
        self.assertEqual(self._compte("paul.essai"), avant, "aucun compte touché sans identifiant immuable")
        essai = self.client.post("/api/admin/annuaire/tester", headers=ADMIN,
                                 json={"reglages": {"ldap_attr_identifiant": "employeeNumber"}, "login": "paul.essai"}).json()
        self.assertFalse(essai["ok"])


    def test_i_fiche_avec_dn_sans_identifiant(self):
        """Une fiche qui porte un nom distinctif sans identifiant ne se rattache jamais seule."""
        self._regler(ldap_rattacher_existants=True, ldap_lecteurs_actif=True, ldap_lecteurs_rattacher_courriel=True)
        self.assertEqual(self._connexion("martin.virgule", "Virgule-2026!").status_code, 200)
        compte = self._compte("martin.virgule")
        cur = self.conn.cursor()
        cur.execute("SELECT ldap_uid FROM utilisateurs WHERE id=%s", (compte["id"],))
        uid = cur.fetchone()[0]
        self.assertEqual(self.client.delete(f"/api/admin/annuaire/rattachements/agent/{compte['id']}",
                                            headers=ADMIN).status_code, 204)
        cur.execute("UPDATE utilisateurs SET ldap_dn='cn=Martin\\, Paul,ou=agents,dc=example,dc=org' WHERE id=%s",
                    (compte["id"],))
        refus = self._connexion("martin.virgule", "Virgule-2026!")
        self.assertEqual(refus.status_code, 401, "option de rattachement cochée, la fiche marquée reste refusée")
        essai = self.client.post("/api/admin/annuaire/tester", headers=ADMIN, json={"login": "martin.virgule"}).json()
        etape = next(e for e in essai["etapes"] if e["etape"] == "Identifiant immuable")
        self.assertIn(uid, etape["detail"], "l'essai donne l'identifiant à recopier")
        lien = self.client.post("/api/admin/annuaire/rattachements", headers=ADMIN,
                                json={"cible": "agent", "fiche_id": compte["id"], "identifiant": uid})
        self.assertEqual(lien.status_code, 200, lien.text)
        self.assertEqual(self._connexion("martin.virgule", "Virgule-2026!").status_code, 200, "rattachée par l'administrateur")
        doublon = self.client.post("/api/admin/annuaire/rattachements", headers=ADMIN,
                                   json={"cible": "agent", "fiche_id": self.echappe, "identifiant": uid})
        self.assertEqual(doublon.status_code, 409, "un identifiant ne se pose pas sur deux fiches")
        # Lecteur : la fiche de la victime porte un nom distinctif sans identifiant.
        cur.execute("UPDATE usagers SET ldap_uid=NULL, ldap_dn='uid=ancien,ou=lecteurs,dc=example,dc=org' WHERE id=%s",
                    (self.victime,))
        prise = self.client.post("/api/public/auth/login", json={"numero": "eve.lectrice", "pin": "Eve-2026!"})
        self.assertEqual(prise.status_code, 401, prise.text)
        cur.execute("SELECT ldap_uid FROM usagers WHERE id=%s", (self.victime,))
        self.assertIsNone(cur.fetchone()[0])
        cur.close()

    def test_j_meme_reponse_avant_le_mot_de_passe(self):
        """Mauvais mot de passe sur un compte sans identifiant, personne inconnue : réponses identiques."""
        self._regler(ldap_rattacher_existants=True)
        cur = self.conn.cursor()
        cur.execute("INSERT INTO utilisateurs (login, email, nom, prenom, password_hash, role, permissions, "
                    "origine_authentification, ldap_dn) VALUES ('sans.groupe','sg@example.org','Groupe','Sans',%s,"
                    "'user','{}','ldap','uid=sans.groupe,ou=agents,dc=example,dc=org')", (hash_password("Inconnu-2026!s"),))
        ident = cur.lastrowid
        try:
            mauvais = self._connexion("sans.groupe", "Mauvais-2026!")
            inconnu = self._connexion("personne.inconnue", "Mauvais-2026!")
            self.assertEqual((mauvais.status_code, mauvais.json()), (inconnu.status_code, inconnu.json()))
            self.assertEqual(mauvais.status_code, 401)
            cur.execute("SELECT echecs_login FROM utilisateurs WHERE id=%s", (ident,))
            self.assertEqual(cur.fetchone()[0], 1, "la tentative compte comme un échec")
            # Identifiant immuable absent : la réponse reste générique tant que le mot de passe est faux.
            self._regler(ldap_attr_identifiant="employeeNumber")
            faux = self._connexion("paul.essai", "Mauvais-2026!")
            self.assertEqual((faux.status_code, faux.json()), (inconnu.status_code, inconnu.json()))
        finally:
            cur.execute("DELETE FROM utilisateurs WHERE id=%s", (ident,))
            cur.close()


    def test_k_compte_verrouille_sans_liaison(self):
        """Compte verrouillé : même réponse, bon ou mauvais mot de passe, et aucune liaison à l'annuaire."""
        self._regler()
        self.assertEqual(self._connexion("paul.essai", "Benevole-2026!").status_code, 200)
        cur = self.conn.cursor()
        cur.execute("UPDATE utilisateurs SET verrou_jusqu_a=NOW() + INTERVAL 10 MINUTE WHERE login='paul.essai'")
        try:
            with mock.patch.object(annuaire, "_lier", side_effect=AssertionError("liaison interdite")) as liaison:
                bon = self._connexion("paul.essai", "Benevole-2026!")
                mauvais = self._connexion("paul.essai", "Mauvais-2026!")
                self.assertFalse(liaison.called, "l'annuaire n'est pas contacté pendant le verrou")
            self.assertEqual((bon.status_code, bon.json()), (mauvais.status_code, mauvais.json()))
            self.assertEqual(bon.status_code, 403)
            cur.execute("UPDATE utilisateurs SET verrou_jusqu_a=NOW() + INTERVAL 10 MINUTE WHERE login='banc-ldap-local'")
            locale = self._connexion("banc-ldap-local", "Local-Banc-2026!")
            self.assertEqual((locale.status_code, locale.json()), (bon.status_code, bon.json()),
                             "même réponse qu'un compte local verrouillé")
        finally:
            cur.execute("UPDATE utilisateurs SET verrou_jusqu_a=NULL WHERE login IN ('paul.essai','banc-ldap-local')")
            cur.close()


if __name__ == "__main__":
    unittest.main()
