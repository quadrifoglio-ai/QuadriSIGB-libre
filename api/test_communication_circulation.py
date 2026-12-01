"""Communication avec les lecteurs et compléments de circulation, joués par l'API.

Le banc crée ses lignes, préfixées BLOT4, et les retire à la fin. Aucun message ne quitte
l'instance : QSIGB_ENVOI_ESSAI impose le connecteur « journal », et l'épreuve vérifie que le
SMTP n'est jamais appelé.
Usage : python -m unittest test_communication_circulation
"""
import csv
import datetime
import io
import json
import os
import smtplib
import unittest
from unittest import mock

os.environ["QSIGB_ENVOI_ESSAI"] = "1"

from fastapi.testclient import TestClient

from auth import create_token
from db import pool
from main import app
from services import mailing, notification_service as notif, schema_communication

ADMIN = {"Authorization": "Bearer " + create_token(
    {"sub": "1", "login": "BLOT4", "role": "admin_general", "permissions": {}})}
AUJOURD_HUI = datetime.date.today()


def jours(n):
    return (AUJOURD_HUI + datetime.timedelta(days=n)).isoformat()


class Banc(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.conn = pool.get_connection()
        cls.conn._cnx.autocommit = True
        schema_communication.assurer(cls.conn)
        cls._purger_restes()
        cls.garde_smtp = mock.patch.object(smtplib, "SMTP", side_effect=AssertionError("SMTP appelé"))
        cls.garde_smtp.start()
        cur = cls.conn.cursor()
        cls.sites = []
        for nom in ("A", "B", "C"):
            cur.execute("INSERT INTO sites (code, nom, actif) VALUES (%s,%s,1)", (f"BLOT4{nom}", f"BLOT4 {nom}"))
            cls.sites.append(cur.lastrowid)
        cur.execute("INSERT INTO types_abonnement (nom, type_usager, duree_mois, quota_pret, quota_reservation, actif) "
                    "VALUES ('BLOT4 Abonnement','tous',12,20,5,1)")
        cls.abo = cur.lastrowid
        cur.execute("INSERT INTO notices (type_doc) VALUES ('monographie')")
        cls.notice = cur.lastrowid
        cur.execute("INSERT INTO zones (notice_id, code, ind1, ind2, position) VALUES (%s,'200',' ',' ',0)", (cls.notice,))
        cur.execute("INSERT INTO sous_zones (zone_id, code, valeur, position) VALUES (%s,'a','BLOT4 Titre',0)", (cur.lastrowid,))
        cls.usagers, cls.exemplaires = [], []
        cls.reglages = {}
        cur.execute("SELECT cle, valeur FROM parametres_globaux")
        cls.parametres_avant = dict(cur.fetchall())
        cur.execute("SELECT * FROM notification_config")
        colonnes = [d[0] for d in cur.description]
        cls.config_avant = [dict(zip(colonnes, l)) for l in cur.fetchall()]
        cur.close()

    @classmethod
    def _purger_restes(cls):
        """Une épreuve interrompue laisse des lignes : elles partent avant de recommencer."""
        cur = cls.conn.cursor()
        cur.execute("SELECT id FROM usagers WHERE nom LIKE 'BLOT4%'")
        cls.usagers = [l[0] for l in cur.fetchall()]
        cur.execute("SELECT id FROM sites WHERE nom LIKE 'BLOT4%'")
        cls.sites = [l[0] for l in cur.fetchall()]
        cur.execute("SELECT z.notice_id FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id WHERE sz.valeur='BLOT4 Titre'")
        notices = [l[0] for l in cur.fetchall()]
        cur.execute("SELECT id FROM types_abonnement WHERE nom='BLOT4 Abonnement'")
        abos = [l[0] for l in cur.fetchall()]
        cur.close()
        for notice in notices or [0]:
            cls.notice, cls.abo = notice, abos[0] if abos else 0
            cls.parametres_avant, cls.config_avant = {}, []
            while len(cls.sites) < 3:
                cls.sites.append(0)
            cls._nettoyer()
            cls.usagers, cls.sites = [], []

    @classmethod
    def tearDownClass(cls):
        cls._nettoyer()
        cls.conn.close()
        cls.garde_smtp.stop()

    @classmethod
    def _nettoyer(cls):
        cur = cls.conn.cursor()
        ids = cls.usagers
        if ids:
            m = ",".join(["%s"] * len(ids))
            for table in ("notification_log", "notification_courriers", "reservations", "prets", "usager_inscriptions", "usager_cartes",
                          "usager_responsables", "usager_champs_valeurs", "usager_marqueurs", "usager_messages_circulation",
                          "mailing_destinataires", "rappels_derniers", "suspensions", "amendes", "ac_inscriptions", "circulation_log"):
                cur.execute(f"DELETE FROM {table} WHERE usager_id IN ({m})", ids)
            cur.execute(f"DELETE FROM notification_courriers WHERE usager_id IN ({m})", ids)
            cur.execute(f"DELETE FROM usager_responsables WHERE responsable_id IN ({m})", ids)
            cur.execute(f"DELETE FROM acq_suggestions WHERE usager_id IN ({m})", ids)
            cur.execute(f"DELETE FROM rappels_tournee_lignes WHERE destinataire_id IN ({m})", ids)
            cur.execute(f"UPDATE usagers SET compte_maitre_id=NULL, fusionne_dans_id=NULL WHERE id IN ({m})", ids)
        cur.execute("DELETE l FROM rappels_tournee_lignes l JOIN rappels_tournees t ON t.id=l.tournee_id WHERE t.cree_par='BLOT4' OR t.site_id IN (%s,%s,%s)", tuple(cls.sites[:3]))
        cur.execute("DELETE FROM rappels_tournees WHERE cree_par='BLOT4' OR site_id IN (%s,%s,%s)", tuple(cls.sites[:3]))
        cur.execute("DELETE FROM reservation_priorites WHERE libelle LIKE 'BLOT4%'")
        cur.execute("DELETE FROM usager_champs WHERE code LIKE 'blot4%'")
        cur.execute("DELETE FROM reservation_alertes WHERE notice_id=%s", (cls.notice,))
        cur.execute("DELETE FROM utilisateurs WHERE login LIKE 'blot4%'")
        cur.execute("DELETE FROM secours_rapports WHERE agent_login='BLOT4'")
        cur.execute("DELETE FROM echanges_rapports WHERE agent_login='BLOT4'")
        cur.execute("SELECT id FROM mailing_campagnes WHERE titre LIKE 'BLOT4%'")
        for (campagne,) in cur.fetchall():
            cur.execute("DELETE FROM mailing_pieces WHERE campagne_id=%s", (campagne,))
            cur.execute("DELETE FROM mailing_destinataires WHERE campagne_id=%s", (campagne,))
            cur.execute("DELETE FROM mailing_campagnes WHERE id=%s", (campagne,))
        cur.execute("DELETE FROM mailing_requetes WHERE titre LIKE 'BLOT4%'")
        cur.execute("DELETE FROM mailing_modeles WHERE titre LIKE 'BLOT4%'")
        cur.execute("DELETE FROM acq_suggestions WHERE agent_login='rappel automatique' AND titre LIKE 'BLOT4%'")
        cur.execute("DELETE FROM envoi_boite_essai WHERE destinataire LIKE '%blot4%' OR destinataire LIKE '06990%' OR corps LIKE '%BLOT4%'")
        cur.execute("DELETE FROM transits WHERE notice_id=%s", (cls.notice,))
        cur.execute("DELETE FROM exemplaires WHERE notice_id=%s", (cls.notice,))
        if ids:
            cur.execute(f"DELETE FROM usagers WHERE id IN ({m})", ids)
        cur.execute("DELETE sz FROM sous_zones sz JOIN zones z ON z.id=sz.zone_id WHERE z.notice_id=%s", (cls.notice,))
        cur.execute("DELETE FROM zones WHERE notice_id=%s", (cls.notice,))
        cur.execute("DELETE FROM notices WHERE id=%s", (cls.notice,))
        cur.execute("DELETE FROM types_abonnement WHERE nom='BLOT4 Abonnement'")
        for site in [x for x in cls.sites if x]:
            cur.execute("DELETE FROM notification_config_site WHERE site_id=%s", (site,))
            cur.execute("DELETE FROM sites WHERE id=%s", (site,))
        for cle, valeur in cls.parametres_avant.items():
            cur.execute("UPDATE parametres_globaux SET valeur=%s WHERE cle=%s", (valeur, cle))
        for ligne in cls.config_avant:
            cur.execute("UPDATE notification_config SET actif=%s, canal_email=%s, canal_sms=%s, canal_papier=%s, niveaux_relance=%s, "
                        "jours_avant_expiration=%s WHERE type=%s",
                        (ligne["actif"], ligne["canal_email"], ligne["canal_sms"], ligne["canal_papier"], ligne["niveaux_relance"],
                         ligne["jours_avant_expiration"], ligne["type"]))
        cur.close()

    # ── Fabriques ───────────────────────────────────────────────────────────
    def lecteur(self, nom, site=None, **champs):
        cur = self.conn.cursor()
        valeurs = {"numero": f"BLOT4-{nom}-{len(self.usagers)}-{self.notice}", "nom": f"BLOT4 {nom}", "actif": 1,
                   "type_abonnement_id": self.abo, "site_id": site, **champs}
        cles = ",".join(valeurs)
        cur.execute(f"INSERT INTO usagers ({cles}) VALUES ({','.join(['%s'] * len(valeurs))})", list(valeurs.values()))
        identifiant = cur.lastrowid
        cur.close()
        self.usagers.append(identifiant)
        return identifiant

    def exemplaire(self, site, statut="disponible", **champs):
        cur = self.conn.cursor()
        code = f"BLOT4{self.notice}X{len(self.exemplaires)}"
        valeurs = {"notice_id": self.notice, "code_barres": code, "statut": statut, "pret_possible": 1, "reservable": 1,
                   "site_id": site, "type_doc": "monographie", **champs}
        cles = ",".join(valeurs)
        cur.execute(f"INSERT INTO exemplaires ({cles}) VALUES ({','.join(['%s'] * len(valeurs))})", list(valeurs.values()))
        identifiant = cur.lastrowid
        cur.close()
        self.exemplaires.append(identifiant)
        return identifiant, code

    def pret_en_retard(self, usager, exemplaire, retard=10):
        cur = self.conn.cursor()
        cur.execute("INSERT INTO prets (exemplaire_id, usager_id, site_pret_id, date_pret, date_retour_prevue, statut) VALUES "
                    "(%s,%s,%s,%s,%s,'en_cours')", (exemplaire, usager, self.sites[0], jours(-retard - 21), jours(-retard)))
        identifiant = cur.lastrowid
        cur.execute("UPDATE exemplaires SET statut='pretee' WHERE id=%s", (exemplaire,))
        cur.close()
        return identifiant

    def un(self, requete, *valeurs):
        cur = self.conn.cursor()
        cur.execute(requete, valeurs)
        ligne = cur.fetchone()
        cur.close()
        return ligne

    def regler(self, **valeurs):
        cur = self.conn.cursor()
        for cle, valeur in valeurs.items():
            cur.execute("INSERT INTO parametres_globaux (cle, valeur) VALUES (%s,%s) ON DUPLICATE KEY UPDATE valeur=VALUES(valeur)", (cle, str(valeur)))
        cur.close()

    def config(self, type_, **valeurs):
        reponse = self.client.get("/api/admin/notifications/config", headers=ADMIN).json()
        actuel = next(c for c in reponse if c["type"] == type_)
        corps = {k: actuel.get(k) for k in ("actif", "canal_email", "canal_sms", "canal_papier", "niveaux_relance",
                                            "jours_avant_expiration", "heure_envoi", "bascule_courrier")}
        corps = {k: (v if v is not None else {"bascule_courrier": True}.get(k)) for k, v in corps.items()}
        corps.update(valeurs)
        retour = self.client.put(f"/api/admin/notifications/config/{type_}", headers=ADMIN, json=corps)
        self.assertEqual(retour.status_code, 200, retour.text)

    def journal(self, usager, type_="retard"):
        cur = self.conn.cursor(dictionary=True)
        cur.execute("SELECT * FROM notification_log WHERE usager_id=%s AND type=%s ORDER BY id", (usager, type_))
        lignes = cur.fetchall()
        cur.close()
        return lignes


class Lignes(Banc):
    def test_01_preferences_du_lecteur_decident_du_canal(self):
        self.config("retard", actif=True, canal_email=True, canal_sms=True, canal_papier=False, bascule_courrier=True,
                    niveaux_relance=[{"jours": 7, "niveau": 1}])
        site = self.sites[0]
        tous = self.lecteur("Pref1", site, email="p1@blot4.invalid", telephone="0699000001", adresse="1 rue B")
        sans_sms = self.lecteur("Pref2", site, email="p2@blot4.invalid", telephone="0699000002", accept_sms=0, adresse="2 rue B")
        sans_mail = self.lecteur("Pref3", site, telephone="0699000003", accept_mail=0, email="p3@blot4.invalid", adresse="3 rue B")
        for u in (tous, sans_sms, sans_mail):
            self.pret_en_retard(u, self.exemplaire(site)[0])
        notif.process_retards(usager_ids=[tous, sans_sms, sans_mail], forcer=True)
        self.assertEqual({l["canal"] for l in self.journal(tous)}, {"email", "sms"})
        self.assertEqual({l["canal"] for l in self.journal(sans_sms)}, {"email"})
        # Refus du courriel : le SMS part, et le courrier prend le relais, comme le demande la bascule.
        self.assertEqual({l["canal"] for l in self.journal(sans_mail)}, {"sms", "papier"})
        # Le même rappel ne repart pas le lendemain.
        avant = len(self.journal(tous))
        notif.process_retards(usager_ids=[tous], forcer=True)
        self.assertEqual(len(self.journal(tous)), avant)

    def test_02_courrier_manuel_produit_une_lettre_imprimable(self):
        self.config("retard", actif=True, canal_email=True, canal_sms=False, canal_papier=False, bascule_courrier=True,
                    niveaux_relance=[{"jours": 7, "niveau": 1}])
        lecteur = self.lecteur("Papier", self.sites[0], adresse="4 rue de l'Essai — bât. B", code_postal="07200", ville="Essai")
        self.pret_en_retard(lecteur, self.exemplaire(self.sites[0])[0])
        notif.process_retards(usager_ids=[lecteur], forcer=True)
        self.assertEqual(self.journal(lecteur)[0]["statut"], "a_imprimer")
        lettres = [c for c in self.client.get("/api/admin/notifications/courriers", headers=ADMIN).json() if c["usager_id"] == lecteur]
        self.assertEqual(len(lettres), 1)
        pdf = self.client.post("/api/admin/notifications/courriers/planche", headers=ADMIN, json={"ids": [lettres[0]["id"]]})
        self.assertEqual(pdf.status_code, 200, pdf.text)
        self.assertTrue(pdf.content.startswith(b"%PDF"))
        restantes = [c for c in self.client.get("/api/admin/notifications/courriers", headers=ADMIN).json() if c["usager_id"] == lecteur]
        self.assertEqual(restantes, [])

    def test_03_responsables_et_famille_recomposee(self):
        self.config("retard", actif=True, canal_email=True, canal_sms=False, canal_papier=False,
                    niveaux_relance=[{"jours": 7, "niveau": 1}])
        site = self.sites[0]
        mere = self.lecteur("Mere", site, email="mere@blot4.invalid")
        pere = self.lecteur("Pere", site, email="pere@blot4.invalid")
        enfant = self.lecteur("Enfant", site, email="enfant@blot4.invalid", date_naissance=jours(-3650))
        protege = self.lecteur("Protege", site, email="protege@blot4.invalid", sous_tutelle=1, date_naissance=jours(-20000))
        for responsable, lecteur in ((mere, enfant), (pere, enfant), (mere, protege)):
            r = self.client.post(f"/api/usagers/{lecteur}/responsables", headers=ADMIN,
                                 json={"responsable_id": responsable, "lien": "parent"})
            self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(self.client.post(f"/api/usagers/{enfant}/responsables", headers=ADMIN, json={"responsable_id": enfant}).status_code, 400)
        fiche = self.client.get(f"/api/usagers/{enfant}/responsables", headers=ADMIN).json()
        self.assertEqual(len(fiche["responsables"]), 2)
        self.pret_en_retard(enfant, self.exemplaire(site)[0])
        self.pret_en_retard(protege, self.exemplaire(site)[0])
        notif.process_retards(usager_ids=[enfant, protege], forcer=True)
        # L'enfant : les deux parents reçoivent l'avis, jamais l'enfant.
        self.assertEqual({l["destinataire"] for l in self.journal(enfant)}, {"mere@blot4.invalid", "pere@blot4.invalid"})
        self.assertEqual({l["destinataire"] for l in self.journal(protege)}, {"mere@blot4.invalid"})

    def test_04_regroupement_par_famille_un_seul_message(self):
        self.config("retard", actif=True, canal_email=True, canal_sms=False, canal_papier=False,
                    niveaux_relance=[{"jours": 7, "niveau": 1}])
        self.regler(rappels_regroupement_famille="true")
        site = self.sites[0]
        parent = self.lecteur("Famille", site, email="famille@blot4.invalid")
        a = self.lecteur("FilsA", site, compte_maitre_id=parent, email="a@blot4.invalid")
        b = self.lecteur("FilsB", site, compte_maitre_id=parent, email="b@blot4.invalid")
        self.pret_en_retard(a, self.exemplaire(site)[0])
        self.pret_en_retard(b, self.exemplaire(site)[0])
        self.pret_en_retard(parent, self.exemplaire(site)[0])
        cur = self.conn.cursor()
        cur.execute("SELECT COUNT(*) FROM envoi_boite_essai WHERE destinataire='famille@blot4.invalid'")
        avant = cur.fetchone()[0]
        notif.process_retards(usager_ids=[parent, a, b], forcer=True)
        cur.execute("SELECT COUNT(*), MAX(corps) FROM envoi_boite_essai WHERE destinataire='famille@blot4.invalid'")
        total, corps = cur.fetchone()
        cur.close()
        self.regler(rappels_regroupement_famille="false")
        self.assertEqual(total - avant, 1, "un seul message pour la famille")
        self.assertIn("BLOT4 FilsA", corps)
        self.assertIn("BLOT4 FilsB", corps)
        self.assertEqual({l["destinataire"] for l in self.journal(a)}, {"famille@blot4.invalid"})

    def test_05_selection_des_relances_avant_envoi(self):
        self.config("retard", actif=True, canal_email=True, canal_sms=False, canal_papier=False,
                    niveaux_relance=[{"jours": 7, "niveau": 1}])
        self.regler(rappels_validation="true")
        site = self.sites[1]
        garde = self.lecteur("Garde", site, email="garde@blot4.invalid")
        ecarte = self.lecteur("Ecarte", site, email="ecarte@blot4.invalid")
        self.pret_en_retard(garde, self.exemplaire(site)[0])
        self.pret_en_retard(ecarte, self.exemplaire(site)[0])
        # La procédure planifiée prépare et n'envoie rien.
        auto = notif.process_retards(site_id=site)
        self.assertEqual(auto["processed"], 0)
        self.assertEqual(self.journal(garde), [])
        tournee = auto["tournee"]["id"]
        detail = self.client.get(f"/api/admin/notifications/tournees/{tournee}", headers=ADMIN).json()
        self.assertEqual(len(detail["lignes"]), 2)
        retenue = next(l["id"] for l in detail["lignes"] if l["destinataire"]["id"] == garde)
        envoi = self.client.post(f"/api/admin/notifications/tournees/{tournee}/envoyer", headers=ADMIN, json={"retenues": [retenue]})
        self.assertEqual(envoi.status_code, 200, envoi.text)
        self.assertEqual(envoi.json(), {"envoyes": 1, "ecartes": 1})
        self.assertEqual(len(self.journal(garde)), 1)
        self.assertEqual(self.journal(ecarte), [])
        self.regler(rappels_validation="false")

    def test_06_gestion_par_bibliotheque(self):
        site_a, site_b = self.sites[0], self.sites[2]
        self.config("retard", actif=False, canal_email=True, canal_sms=False, canal_papier=False,
                    niveaux_relance=[{"jours": 7, "niveau": 1}])
        self.regler(rappels_gestion="par_site")
        r = self.client.put(f"/api/admin/notifications/sites/{site_b}/config/retard", headers=ADMIN, json={
            "actif": True, "canal_email": True, "niveaux_relance": [{"jours": 3, "niveau": 1}],
            "expediteur_nom": "BLOT4 C", "expediteur_courriel": "c@blot4.invalid"})
        self.assertEqual(r.status_code, 200, r.text)
        ici = self.lecteur("SiteC", site_b, email="sitec@blot4.invalid")
        ailleurs = self.lecteur("SiteA", site_a, email="sitea@blot4.invalid")
        self.pret_en_retard(ici, self.exemplaire(site_b)[0], retard=4)
        self.pret_en_retard(ailleurs, self.exemplaire(site_a)[0], retard=40)
        notif.process_retards(usager_ids=[ici, ailleurs], forcer=True)
        self.regler(rappels_gestion="centralisee")
        self.assertEqual(len(self.journal(ici)), 1, "le délai du site vaut pour ses lecteurs")
        self.assertEqual(self.journal(ailleurs), [], "le réseau reste éteint pour les autres")
        expediteur = self.un("SELECT expediteur FROM envoi_boite_essai WHERE destinataire='sitec@blot4.invalid' ORDER BY id DESC LIMIT 1")[0]
        self.assertEqual(expediteur, "BLOT4 C <c@blot4.invalid>")

    def test_07_niveaux_dernier_rappel_liste_non_reservable_suggestion(self):
        self.config("retard", actif=True, canal_email=True, canal_sms=False, canal_papier=False, niveaux_relance=[
            {"jours": 7, "niveau": 1, "canaux": {"email": True, "sms": False, "papier": False}},
            {"jours": 30, "niveau": 3, "dernier": True, "canaux": {"email": False, "sms": False, "papier": True}}])
        self.regler(dernier_rappel_non_reservable="true", dernier_rappel_suggestion_jours="5")
        lecteur = self.lecteur("Dernier", self.sites[0], email="dernier@blot4.invalid", adresse="5 rue B")
        exemplaire, code = self.exemplaire(self.sites[0])
        pret = self.pret_en_retard(lecteur, exemplaire, retard=31)
        notif.process_retards(usager_ids=[lecteur], forcer=True)
        canaux = {l["canal"] for l in self.journal(lecteur)}
        self.assertEqual(canaux, {"papier"}, "le dernier niveau part sur papier")
        self.assertEqual(self.un("SELECT reservable FROM exemplaires WHERE id=%s", exemplaire)[0], 0)
        liste = self.client.get("/api/admin/notifications/derniers-rappels", headers=ADMIN).json()
        self.assertTrue(any(l["code_barres"] == code for l in liste))
        export = self.client.get("/api/admin/notifications/derniers-rappels?format=csv", headers=ADMIN)
        self.assertIn(code, export.text)
        # Passé le délai, le document est proposé à l'achat, une seule fois.
        cur = self.conn.cursor()
        cur.execute("UPDATE rappels_derniers SET date_rappel=%s WHERE pret_id=%s", (jours(-6), pret))
        notif.traiter_derniers_rappels()
        notif.traiter_derniers_rappels()
        cur.execute("SELECT suggestion_id FROM rappels_derniers WHERE pret_id=%s", (pret,))
        suggestion = cur.fetchone()[0]
        self.assertIsNotNone(suggestion)
        cur.execute("SELECT COUNT(*) FROM acq_suggestions WHERE id=%s AND origine='dernier_rappel'", (suggestion,))
        self.assertEqual(cur.fetchone()[0], 1)
        cur.execute("DELETE FROM acq_suggestions WHERE id=%s", (suggestion,))
        cur.close()
        # Le retour rend le document réservable et clôt le suivi.
        retour = self.client.post("/api/circulation/retour", headers=ADMIN, json={"code_barres": code, "site_retour_id": self.sites[0]})
        self.assertEqual(retour.status_code, 200, retour.text)
        self.assertEqual(self.un("SELECT reservable FROM exemplaires WHERE id=%s", exemplaire)[0], 1)

    def test_08_sms_avant_echeance_une_fois(self):
        self.config("echeance_proche", actif=True, canal_email=False, canal_sms=True, canal_papier=False, jours_avant_expiration=3)
        lecteur = self.lecteur("Echeance", self.sites[0], telephone="0699000010", email="echeance@blot4.invalid")
        loin = self.lecteur("Loin", self.sites[0], telephone="0699000011")
        cur = self.conn.cursor()
        for u, delai in ((lecteur, 2), (loin, 10)):
            cur.execute("INSERT INTO prets (exemplaire_id, usager_id, site_pret_id, date_pret, date_retour_prevue, statut) VALUES (%s,%s,%s,%s,%s,'en_cours')",
                        (self.exemplaire(self.sites[0])[0], u, self.sites[0], jours(-5), jours(delai)))
        cur.close()
        notif.process_echeances(usager_ids=[lecteur, loin])
        notif.process_echeances(usager_ids=[lecteur, loin])
        lignes = self.journal(lecteur, "echeance_proche")
        self.assertEqual([l["canal"] for l in lignes], ["sms"])
        self.assertEqual(self.journal(loin, "echeance_proche"), [])
        corps = self.un("SELECT corps FROM envoi_boite_essai WHERE destinataire='0699000010' ORDER BY id DESC LIMIT 1")[0]
        self.assertIn(datetime.date.fromisoformat(jours(2)).strftime("%d/%m/%Y"), corps)

    def test_09_non_distribues(self):
        self.config("retard", actif=True, canal_email=True, canal_sms=False, canal_papier=False, bascule_courrier=True,
                    niveaux_relance=[{"jours": 7, "niveau": 1}])
        lecteur = self.lecteur("Rebond", self.sites[0], email="rebond@blot4.invalid", adresse="6 rue B")
        self.pret_en_retard(lecteur, self.exemplaire(self.sites[0])[0])
        notif.process_retards(usager_ids=[lecteur], forcer=True)
        dsn = (b"From: MAILER-DAEMON\r\nMIME-Version: 1.0\r\nContent-Type: multipart/report; report-type=delivery-status; boundary=\"x\"\r\n\r\n"
               b"--x\r\nContent-Type: text/plain\r\n\r\nEchec\r\n--x\r\nContent-Type: message/delivery-status\r\n\r\n"
               b"Reporting-MTA: dns; essai\r\n\r\nFinal-Recipient: rfc822; rebond@blot4.invalid\r\nAction: failed\r\nStatus: 5.1.1\r\n"
               b"Diagnostic-Code: smtp; 550 boite inconnue\r\n\r\n--x--\r\n")
        retour = notif.extraire_retour(dsn)
        self.assertEqual(retour["email"], "rebond@blot4.invalid")
        self.assertIn("550", retour["motif"])
        r = self.client.post("/api/admin/notifications/non-distribues", headers=ADMIN, json={"email": retour["email"], "motif": retour["motif"]})
        self.assertEqual(r.json()["journal"], 1)
        liste = self.client.get("/api/admin/notifications/non-distribues", headers=ADMIN).json()
        self.assertTrue(any(l["usager_id"] == lecteur for l in liste))
        # Le prochain avis prend le courrier, faute d'adresse valable.
        fiche = notif._fiche(self.conn, lecteur)
        self.assertTrue(notif.canaux_retenus({"canal_email": 1, "bascule_courrier": 1}, fiche)["papier"])

    def test_10_liste_des_emprunts_toutes_formes(self):
        lecteur = self.lecteur("Liste", self.sites[0], email="liste@blot4.invalid", telephone="0699000012")
        self.pret_en_retard(lecteur, self.exemplaire(self.sites[0])[0], retard=1)
        texte = self.client.get(f"/api/usagers/{lecteur}/emprunts/liste?format=txt", headers=ADMIN)
        self.assertEqual(texte.status_code, 200, texte.text)
        self.assertIn("BLOT4 Titre", texte.text)
        pdf = self.client.get(f"/api/usagers/{lecteur}/emprunts/liste?format=pdf", headers=ADMIN)
        self.assertTrue(pdf.content.startswith(b"%PDF"))
        for canal, dest in (("email", "liste@blot4.invalid"), ("sms", "0699000012")):
            r = self.client.post(f"/api/usagers/{lecteur}/emprunts/envoyer", headers=ADMIN, json={"canal": canal})
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual(r.json()["destinataire"], dest)
        self.assertEqual({l["canal"] for l in self.journal(lecteur, "liste_emprunts")}, {"email", "sms"})

    def test_11_date_de_retour_un_tous_famille(self):
        site = self.sites[0]
        parent = self.lecteur("DateP", site)
        enfant = self.lecteur("DateE", site, compte_maitre_id=parent)
        p1 = self.pret_en_retard(parent, self.exemplaire(site)[0])
        p2 = self.pret_en_retard(parent, self.exemplaire(site)[0])
        p3 = self.pret_en_retard(enfant, self.exemplaire(site)[0])
        date_un, date_tous, date_famille = jours(20), jours(25), jours(30)
        lire = lambda p: str(self.un("SELECT date_retour_prevue FROM prets WHERE id=%s", p)[0])
        r = self.client.post(f"/api/usagers/{parent}/date-retour", headers=ADMIN, json={"portee": "un", "pret_id": p1, "nouvelle_date": date_un})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(lire(p1), date_un)
        self.assertNotEqual(lire(p2), date_un)
        self.client.post(f"/api/usagers/{parent}/date-retour", headers=ADMIN, json={"portee": "tous", "nouvelle_date": date_tous})
        self.assertEqual((lire(p1), lire(p2)), (date_tous, date_tous))
        self.assertNotEqual(lire(p3), date_tous)
        self.client.post(f"/api/usagers/{enfant}/date-retour", headers=ADMIN, json={"portee": "famille", "nouvelle_date": date_famille})
        self.assertEqual((lire(p1), lire(p2), lire(p3)), (date_famille,) * 3)
        self.assertEqual(self.client.post(f"/api/usagers/{parent}/date-retour", headers=ADMIN,
                                          json={"portee": "tous", "nouvelle_date": jours(-1)}).status_code, 400)

    def test_11b_date_de_retour_refusee_sur_une_carte_fermee(self):
        site = self.sites[0]
        parent = self.lecteur("FermeP", site)
        enfant = self.lecteur("FermeE", site, compte_maitre_id=parent)
        p_parent = self.pret_en_retard(parent, self.exemplaire(site)[0], retard=1)
        p_enfant = self.pret_en_retard(enfant, self.exemplaire(site)[0], retard=1)
        cur = self.conn.cursor()
        cur.execute("INSERT INTO usager_marqueurs (usager_id, type_marqueur, message, bloquant) VALUES (%s,'carte_perdue','BLOT4',1)", (parent,))
        cur.close()
        avant = str(self.un("SELECT date_retour_prevue FROM prets WHERE id=%s", p_parent)[0])
        lire = lambda p: str(self.un("SELECT date_retour_prevue FROM prets WHERE id=%s", p)[0])
        for corps in ({"portee": "tous", "nouvelle_date": jours(30)}, {"portee": "un", "pret_id": p_parent, "nouvelle_date": jours(30)}):
            r = self.client.post(f"/api/usagers/{parent}/date-retour", headers=ADMIN, json=corps)
            self.assertEqual(r.status_code, 409, r.text)
            self.assertIn("bloquée", r.text)
            self.assertEqual(lire(p_parent), avant)
        # La famille traite les autres cartes et nomme celle qui reste telle quelle.
        famille = self.client.post(f"/api/usagers/{enfant}/date-retour", headers=ADMIN, json={"portee": "famille", "nouvelle_date": jours(30)})
        self.assertEqual(famille.status_code, 200, famille.text)
        self.assertEqual([c["usager_id"] for c in famille.json()["cartes_fermees"]], [parent])
        self.assertEqual(lire(p_parent), avant)
        self.assertNotEqual(lire(p_enfant), avant)
        # Le report général d'une fermeture touche tous les prêts, carte fermée comprise.
        echeance = datetime.date.fromisoformat(avant)
        report = self.client.post("/api/circulation/reporter-retours", headers=ADMIN, json={
            "date_debut": str(echeance), "date_fin": str(echeance), "nouvelle_date": jours(35), "site_id": site, "simuler": False})
        self.assertEqual(report.status_code, 200, report.text)
        self.assertEqual(lire(p_parent), jours(35))

    def test_12_echeance_par_site_commande_le_pret(self):
        a, b = self.sites[0], self.sites[1]
        lecteur = self.lecteur("Echeances", a, date_expiration=jours(100))
        # Échue à A, valable à B.
        r = self.client.post(f"/api/reseau/usagers/{lecteur}/inscriptions", headers=ADMIN,
                             json={"site_id": a, "date_expiration": jours(-5), "type_abonnement_id": self.abo})
        self.assertEqual(r.status_code, 201, r.text)
        ident_a = r.json()["id"]
        r = self.client.post(f"/api/reseau/usagers/{lecteur}/inscriptions", headers=ADMIN, json={"site_id": b, "date_expiration": jours(50)})
        self.assertEqual(r.status_code, 201, r.text)
        self.assertEqual(self.client.post(f"/api/reseau/usagers/{lecteur}/inscriptions", headers=ADMIN,
                                          json={"site_id": b, "date_expiration": jours(50)}).status_code, 409)
        code_a = self.exemplaire(a)[1]
        refus = self.client.post("/api/circulation/pret", headers=ADMIN, json={"code_barres": code_a, "usager_id": lecteur, "site_pret_id": a})
        self.assertEqual(refus.status_code, 400)
        self.assertIn("expirée", refus.text)
        accord = self.client.post("/api/circulation/pret", headers=ADMIN, json={"code_barres": self.exemplaire(b)[1], "usager_id": lecteur, "site_pret_id": b})
        self.assertEqual(accord.status_code, 200, accord.text)
        # L'écran renouvelle l'inscription du site : le prêt repasse.
        r = self.client.put(f"/api/reseau/usagers/{lecteur}/inscriptions/{ident_a}", headers=ADMIN,
                            json={"site_id": a, "date_expiration": jours(10), "type_abonnement_id": self.abo})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(self.client.post("/api/circulation/pret", headers=ADMIN, json={"code_barres": code_a, "usager_id": lecteur, "site_pret_id": a}).status_code, 200)
        alertes = self.client.get(f"/api/usagers/{lecteur}/alertes?site_id={a}", headers=ADMIN).json()
        self.assertEqual(alertes["renouvellement"]["source"], "inscription")
        self.assertTrue(alertes["renouvellement"]["a_renouveler"])
        liste = self.client.get(f"/api/usagers/{lecteur}/inscriptions", headers=ADMIN).json()
        self.assertEqual({str(l["date_expiration"]) for l in liste}, {jours(10), jours(50)})

    def test_13_fusion_au_passage_a_la_carte_unique(self):
        a, b, c = self.sites
        garde = self.lecteur("Fusion", a, email="fusion@blot4.invalid", date_expiration=jours(30))
        absorbe = self.lecteur("Fusion2", b, email="fusion2@blot4.invalid", date_expiration=jours(200))
        numero_absorbe = self.un("SELECT numero FROM usagers WHERE id=%s", absorbe)[0]
        # Site commun C : l'échéance la plus tardive doit rester.
        cur = self.conn.cursor()
        for u, site, fin in ((garde, c, jours(60)), (absorbe, c, jours(90))):
            cur.execute("INSERT INTO usager_inscriptions (usager_id, site_id, date_expiration, origine) VALUES (%s,%s,%s,'BLOT4')", (u, site, fin))
        cur.execute("INSERT INTO usager_cartes (usager_id, numero, site_id, date_expiration) VALUES (%s,%s,%s,%s)",
                    (absorbe, f"BLOT4CARTE{absorbe}", b, jours(200)))
        cur.close()
        pret = self.pret_en_retard(absorbe, self.exemplaire(b)[0], retard=1)
        tuteur = self.lecteur("Tuteur", a)
        self.client.post(f"/api/usagers/{absorbe}/responsables", headers=ADMIN, json={"responsable_id": tuteur})
        apercu = self.client.get(f"/api/usagers/fusion/apercu?garde_id={garde}&absorbe_id={absorbe}", headers=ADMIN)
        self.assertEqual(apercu.status_code, 200, apercu.text)
        self.assertEqual({i["site_id"]: str(i["date_expiration"]) for i in apercu.json()["inscriptions"]},
                         {a: jours(30), b: jours(200), c: jours(90)}, "l'aperçu annonce ce que la fusion fera")
        r = self.client.post("/api/usagers/fusion", headers=ADMIN, json={"garde_id": garde, "absorbe_id": absorbe})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["reliquat"], 0, json.dumps(r.json()["detail"]))
        # Chaque site garde son échéance : A et B venues des fiches, C la plus tardive.
        apres = {l["site_id"]: str(l["date_expiration"]) for l in self.client.get(f"/api/usagers/{garde}/inscriptions", headers=ADMIN).json()}
        self.assertEqual(apres, {a: jours(30), b: jours(200), c: jours(90)})
        self.assertEqual(self.un("SELECT usager_id FROM prets WHERE id=%s", pret)[0], garde)
        self.assertEqual(self.un("SELECT usager_id FROM usager_responsables WHERE responsable_id=%s", tuteur)[0], garde)
        # Les deux anciens numéros identifient le lecteur conservé, jamais la fiche fermée.
        for numero in (numero_absorbe, f"BLOT4CARTE{absorbe}"):
            ligne = self.client.get(f"/api/usagers?q={numero}", headers=ADMIN).json()
            self.assertEqual([i["id"] for i in ligne["items"]], [garde], numero)
            self.assertTrue(ligne["items"][0]["carte_exacte"])
        # Le passage à la carte unique retire le numéro secondaire sans toucher aux échéances.
        apercu_mode = self.client.get("/api/reseau/cartes-mode/apercu", headers=ADMIN)
        self.assertEqual(apercu_mode.status_code, 200, apercu_mode.text)
        from services import cartes_lecteur
        cur = self.conn.cursor()
        cur.execute("UPDATE usager_cartes SET numero_ancien=numero, numero=NULL WHERE usager_id=%s AND numero IS NOT NULL", (garde,))
        cur.close()
        ligne = self.client.get(f"/api/usagers?q=BLOT4CARTE{absorbe}", headers=ADMIN).json()
        self.assertEqual([i["id"] for i in ligne["items"]], [garde])
        self.assertEqual(cartes_lecteur.condition_numero("u").count("%s"), 3)
        # Le prêt à C se fonde sur l'échéance conservée.
        accord = self.client.post("/api/circulation/pret", headers=ADMIN, json={"code_barres": self.exemplaire(c)[1], "usager_id": garde, "site_pret_id": c})
        self.assertEqual(accord.status_code, 200, accord.text)

    def test_14_carte_bloquee(self):
        lecteur = self.lecteur("Bloque", self.sites[0])
        exemplaire, code = self.exemplaire(self.sites[0])
        self.pret_en_retard(lecteur, exemplaire, retard=1)
        r = self.client.post(f"/api/usagers/{lecteur}/marqueurs", headers=ADMIN, json={"type_marqueur": "carte_perdue", "bloquant": True, "message": "BLOT4"})
        self.assertEqual(r.status_code, 201, r.text)
        refus = self.client.post("/api/circulation/pret", headers=ADMIN, json={"code_barres": self.exemplaire(self.sites[0])[1], "usager_id": lecteur, "site_pret_id": self.sites[0]})
        self.assertEqual(refus.status_code, 400)
        self.assertIn("Carte bloquée", refus.text)
        resa = self.client.post("/api/reservations", headers=ADMIN, json={"notice_id": self.notice, "usager_id": lecteur, "site_id": self.sites[0]})
        self.assertEqual(resa.status_code, 400)
        self.assertIn("Carte bloquée", resa.text)
        retour = self.client.post("/api/circulation/retour", headers=ADMIN, json={"code_barres": code, "site_retour_id": self.sites[0]})
        self.assertEqual(retour.status_code, 200, retour.text)
        self.assertTrue(retour.json()["alertes"]["lecteur"]["bloque"], "le retour montre le blocage")

    def test_14b_carte_fermee_refuse_la_prolongation(self):
        from routers.opac import get_current_patron
        for fermeture in ("usager_marqueurs", "suspensions"):
            lecteur = self.lecteur("Ferme" + fermeture[:3], self.sites[0])
            exemplaire, _ = self.exemplaire(self.sites[0])
            pret = self.pret_en_retard(lecteur, exemplaire, retard=1)
            cur = self.conn.cursor()
            if fermeture == "usager_marqueurs":
                cur.execute("INSERT INTO usager_marqueurs (usager_id, type_marqueur, message, bloquant) VALUES (%s,'carte_perdue','BLOT4',1)", (lecteur,))
                attendu = "bloquée"
            else:
                cur.execute("INSERT INTO suspensions (usager_id, date_debut, date_fin, motif, levee) VALUES (%s,%s,%s,'BLOT4',0)", (lecteur, jours(0), jours(5)))
                attendu = "suspendu"
            cur.close()
            avant = self.un("SELECT date_retour_prevue FROM prets WHERE id=%s", pret)[0]
            seul = self.client.post(f"/api/circulation/prolonger/{pret}", headers=ADMIN, json={})
            self.assertEqual(seul.status_code, 400, seul.text)
            self.assertIn(attendu, seul.text)
            lot = self.client.post("/api/circulation/prolonger/lot", headers=ADMIN, json={"pret_ids": [pret], "nouvelle_date": jours(40)})
            self.assertEqual(lot.status_code, 200, lot.text)
            self.assertFalse(lot.json()["results"][0]["ok"])
            self.assertIn(attendu, lot.json()["results"][0]["error"])
            app.dependency_overrides[get_current_patron] = lambda: {"sub": str(lecteur)}
            try:
                portail = self.client.post(f"/api/public/mon-compte/prets/{pret}/renouveler")
            finally:
                app.dependency_overrides.pop(get_current_patron, None)
            self.assertEqual(portail.status_code, 400, portail.text)
            self.assertIn(attendu, portail.text)
            self.assertEqual(self.un("SELECT date_retour_prevue FROM prets WHERE id=%s", pret)[0], avant, "aucune date ne bouge")
            cur = self.conn.cursor()
            cur.execute(f"DELETE FROM {fermeture} WHERE usager_id=%s", (lecteur,))
            cur.close()
            self.assertEqual(self.client.post(f"/api/circulation/prolonger/{pret}", headers=ADMIN, json={}).status_code, 200)

    def test_15_reservation_transite_vers_le_site_de_retrait(self):
        a, b, c = self.sites
        emprunteur = self.lecteur("EmpruntC", c)
        reservataire = self.lecteur("Retrait", b, email="retrait@blot4.invalid")
        exemplaire, code = self.exemplaire(a)
        # Notice propre pour une file isolée.
        cur = self.conn.cursor()
        cur.execute("INSERT INTO reservations (notice_id, usager_id, site_id, statut, priorite) VALUES (%s,%s,%s,'en_attente',1)", (self.notice, reservataire, b))
        resa = cur.lastrowid
        cur.close()
        self.pret_en_retard(emprunteur, exemplaire, retard=1)
        # Rendu à C, attendu à B, appartenant à A : il va directement à B.
        retour = self.client.post("/api/circulation/retour", headers=ADMIN, json={"code_barres": code, "site_retour_id": c})
        self.assertEqual(retour.status_code, 200, retour.text)
        self.assertEqual(retour.json()["transit"]["site_destination"], "BLOT4 B")
        self.assertEqual(self.un("SELECT statut FROM reservations WHERE id=%s", resa)[0], "en_transit")
        arrivee = self.client.post("/api/circulation/retour", headers=ADMIN, json={"code_barres": code, "site_retour_id": b})
        self.assertEqual(arrivee.status_code, 200, arrivee.text)
        self.assertEqual(self.un("SELECT statut FROM reservations WHERE id=%s", resa)[0], "disponible")
        self.assertEqual(self.un("SELECT statut FROM exemplaires WHERE id=%s", exemplaire)[0], "reservee")
        # Le lecteur annule : l'alerte attend l'agent, qui remet en rayon.
        annulation = self.client.delete(f"/api/reservations/{resa}", headers=ADMIN)
        self.assertEqual(annulation.status_code, 200, annulation.text)
        alerte = annulation.json()["alerte_id"]
        self.assertIsNotNone(alerte)
        self.assertEqual(self.un("SELECT statut FROM exemplaires WHERE id=%s", exemplaire)[0], "reservee")
        self.assertTrue(any(a_["id"] == alerte for a_ in self.client.get("/api/reservations/alertes", headers=ADMIN).json()))
        suite = self.client.post(f"/api/reservations/alertes/{alerte}/traiter", headers=ADMIN, json={"suite": "rayon"})
        self.assertEqual(suite.status_code, 200, suite.text)
        self.assertEqual(self.un("SELECT statut FROM exemplaires WHERE id=%s", exemplaire)[0], "disponible")

    def test_16_regles_de_priorite(self):
        a = self.sites[0]
        cur = self.conn.cursor()
        cur.execute("INSERT INTO notices (type_doc) VALUES ('monographie')")
        notice = cur.lastrowid
        premier = self.lecteur("PremierArrive", self.sites[1])
        second = self.lecteur("SiteProche", a)
        for usager, rang, date_resa in ((premier, 1, jours(-3)), (second, 2, jours(-1))):
            cur.execute("INSERT INTO reservations (notice_id, usager_id, site_id, statut, priorite, date_resa) VALUES (%s,%s,%s,'en_attente',%s,%s)",
                        (notice, usager, a, rang, date_resa))
        cur.close()
        from routers.reservations_router import prochaine_reservation
        exemplaire, _ = self.exemplaire(a, notice_id=notice)
        self.assertEqual(prochaine_reservation(self.conn, notice, exemplaire)["usager_id"], premier, "sans règle : la date")
        r = self.client.post("/api/reservations/priorites", headers=ADMIN, json={"critere": "site_lecteur", "valeur": str(a), "poids": 5, "libelle": "BLOT4 site"})
        self.assertEqual(r.status_code, 201, r.text)
        regle = r.json()["id"]
        self.assertEqual(prochaine_reservation(self.conn, notice, exemplaire)["usager_id"], second, "la règle passe devant")
        self.assertEqual(self.client.post("/api/reservations/priorites", headers=ADMIN, json={"critere": "inconnu"}).status_code, 400)
        self.client.put(f"/api/reservations/priorites/{regle}", headers=ADMIN, json={"critere": "site_lecteur", "valeur": str(a), "poids": 5, "actif": False, "libelle": "BLOT4 site"})
        self.client.delete(f"/api/reservations/priorites/{regle}", headers=ADMIN)
        cur = self.conn.cursor()
        cur.execute("DELETE FROM reservations WHERE notice_id=%s", (notice,))
        cur.execute("DELETE FROM exemplaires WHERE notice_id=%s", (notice,))
        cur.execute("DELETE FROM notices WHERE id=%s", (notice,))
        cur.close()

    def test_17_alertes_au_guichet_et_deja_emprunte(self):
        site = self.sites[0]
        lecteur = self.lecteur("Alerte", site, opt_suggestions=1, date_expiration=jours(5))
        exemplaire, code = self.exemplaire(self.sites[1], message_circulation="BLOT4 : trois disques joints")
        self.regler(alerte_deja_emprunte="true", usager_alerte_renouvellement_jours="10")
        premier = self.client.post("/api/circulation/pret", headers=ADMIN, json={"code_barres": code, "usager_id": lecteur, "site_pret_id": site})
        self.assertEqual(premier.status_code, 200, premier.text)
        self.assertIn("trois disques", premier.json()["alertes"]["document"])
        self.assertEqual(premier.json()["alertes"]["hors_site"], "BLOT4 B")
        self.assertIsNone(premier.json()["alertes"]["deja_emprunte"])
        self.client.post("/api/circulation/retour", headers=ADMIN, json={"code_barres": code, "site_retour_id": self.sites[1]})
        second = self.client.post("/api/circulation/pret", headers=ADMIN, json={"code_barres": code, "usager_id": lecteur, "site_pret_id": site})
        self.assertIsNotNone(second.json()["alertes"]["deja_emprunte"], second.text)
        # Sans consentement, rien ne ressort, même si l'historique existe.
        cur = self.conn.cursor()
        cur.execute("UPDATE usagers SET opt_suggestions=0 WHERE id=%s", (lecteur,))
        cur.close()
        self.client.post("/api/circulation/retour", headers=ADMIN, json={"code_barres": code, "site_retour_id": self.sites[1]})
        troisieme = self.client.post("/api/circulation/pret", headers=ADMIN, json={"code_barres": code, "usager_id": lecteur, "site_pret_id": site})
        self.assertIsNone(troisieme.json()["alertes"]["deja_emprunte"])
        self.regler(alerte_deja_emprunte="false")
        alertes = self.client.get(f"/api/usagers/{lecteur}/alertes", headers=ADMIN).json()
        self.assertTrue(alertes["renouvellement"]["a_renouveler"])
        self.assertTrue(alertes["signal_sonore"] in (True, False))

    def test_18_mode_de_secours_complet(self):
        site = self.sites[0]
        lecteur = self.lecteur("Secours", site)
        numero = self.un("SELECT numero FROM usagers WHERE id=%s", lecteur)[0]
        ex1, code1 = self.exemplaire(site)
        ex2, code2 = self.exemplaire(site)
        ex3, code3 = self.exemplaire(site)
        en_retard = self.pret_en_retard(lecteur, ex3, retard=2)
        cur = self.conn.cursor()
        cur.execute("INSERT INTO regles_circulation (site_id, duree_pret_jours, duree_prolongation_jours, pret_possible) VALUES (%s,9,7,1)", (site,))
        regle = cur.lastrowid
        cur.close()
        hier = jours(-1) + "T10:00:00"
        corps = {"site_id": site, "operations": [
            {"type": "retour", "code_barres": code3, "horodatage": hier},
            {"type": "pret", "numero_usager": numero, "code_barres": code1, "horodatage": hier},
            {"type": "pret", "numero_usager": numero, "code_barres": code1, "horodatage": jours(-1) + "T10:05:00"},
            {"type": "pret", "numero_usager": "INCONNU", "code_barres": code2, "horodatage": jours(-1) + "T10:06:00"},
            {"type": "retour", "code_barres": "INCONNU", "horodatage": jours(-1) + "T10:07:00"},
        ]}
        reponse = self.client.post("/api/circulation/secours/rejeu", headers=ADMIN, json=corps)
        self.assertEqual(reponse.status_code, 200, reponse.text)
        rapport = reponse.json()
        self.assertEqual((rapport["reussies"], rapport["conflits"]), (2, 3), json.dumps(rapport, ensure_ascii=False))
        ligne = self.un("SELECT date_pret, date_retour_prevue, secours FROM prets WHERE exemplaire_id=%s AND statut='en_cours'", ex1)
        self.assertEqual(str(ligne[0]), jours(-1))
        self.assertEqual(str(ligne[1]), jours(8), "la durée suit la règle du site")
        self.assertEqual(ligne[2], 1)
        self.assertEqual(self.un("SELECT statut, date_retour_effective FROM prets WHERE id=%s", en_retard)[0], "rendu")
        self.assertEqual(str(self.un("SELECT date_retour_effective FROM prets WHERE id=%s", en_retard)[0]), jours(-1))
        detail = self.client.get(f"/api/circulation/secours/rapports/{rapport['rapport_id']}", headers=ADMIN).json()
        self.assertEqual(len(detail["detail"]), 5)
        self.assertTrue(any(r["id"] == rapport["rapport_id"] for r in self.client.get("/api/circulation/secours/rapports", headers=ADMIN).json()))
        pdf = self.client.get(f"/api/circulation/secours/rapports/{rapport['rapport_id']}/pdf", headers=ADMIN)
        self.assertTrue(pdf.content.startswith(b"%PDF"), pdf.text[:200])
        cur = self.conn.cursor()
        cur.execute("DELETE FROM regles_circulation WHERE id=%s", (regle,))
        cur.close()

    def test_19_depot_temporaire(self):
        a, b = self.sites[0], self.sites[1]
        lecteur = self.lecteur("Depot", b, date_expiration=jours(100))
        exemplaire, code = self.exemplaire(a)
        r = self.client.post("/api/circulation/depots", headers=ADMIN, json={"codes_barres": [code, "INCONNU"], "site_depot_id": b, "localisation": "BLOT4 vitrine",
                                                                              "date_fin": jours(30), "duree_pret_jours": 7})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual([x["ok"] for x in r.json()], [True, False])
        self.assertEqual(self.un("SELECT statut, site_id FROM exemplaires WHERE id=%s", exemplaire), ("en_depot", a))
        self.assertTrue(any(d["code_barres"] == code and d["site_depot"] == "BLOT4 B" and d["site_appartenance"] == "BLOT4 A"
                            for d in self.client.get("/api/circulation/depots", headers=ADMIN).json()))
        pret = self.client.post("/api/circulation/pret", headers=ADMIN, json={"code_barres": code, "usager_id": lecteur, "site_pret_id": b})
        self.assertEqual(pret.status_code, 200, pret.text)
        # Sept jours, à un jour férié près : la durée d'abonnement en donnerait vingt et un.
        self.assertTrue(jours(7) <= pret.json()["date_retour_prevue"] <= jours(10), pret.text)
        retour = self.client.post("/api/circulation/retour", headers=ADMIN, json={"code_barres": code, "site_retour_id": b})
        self.assertIsNone(retour.json()["transit"], "rendu au lieu de dépôt, il y reste")
        self.assertEqual(self.un("SELECT statut FROM exemplaires WHERE id=%s", exemplaire)[0], "en_depot")
        fin = self.client.delete(f"/api/exemplaires/{exemplaire}/depot", headers=ADMIN)
        self.assertEqual(fin.status_code, 200, fin.text)
        self.assertEqual(fin.json()["transit"]["site_destination"], "BLOT4 A")
        self.assertIsNone(self.un("SELECT depot_site_id FROM exemplaires WHERE id=%s", exemplaire)[0])

    def test_20_perdu_retrouve_au_retour(self):
        lecteur = self.lecteur("Perdu", self.sites[0])
        exemplaire, code = self.exemplaire(self.sites[0])
        pret = self.pret_en_retard(lecteur, exemplaire, retard=1)
        self.assertEqual(self.client.post(f"/api/circulation/prets/{pret}/marquer_perdu", headers=ADMIN, json={}).status_code, 200)
        retour = self.client.post("/api/circulation/retour", headers=ADMIN, json={"code_barres": code, "site_retour_id": self.sites[0]})
        self.assertEqual(retour.status_code, 200, retour.text)
        self.assertTrue(retour.json()["retrouve"])
        self.assertEqual(self.un("SELECT statut FROM exemplaires WHERE id=%s", exemplaire)[0], "disponible")

    def test_21_fiche_parametrable(self):
        r = self.client.post("/api/fiche-lecteur/champs", headers=ADMIN, json={"code": "blot4_commune", "libelle": "Commune BLOT4", "genre": "liste",
                                                                              "valeurs": ["Aubin", "Bellac"], "obligatoire": True})
        self.assertEqual(r.status_code, 201, r.text)
        champ = r.json()["id"]
        self.assertEqual(self.client.post("/api/fiche-lecteur/champs", headers=ADMIN, json={"code": "blot4_vide", "libelle": "X", "genre": "liste", "valeurs": []}).status_code, 422)
        self.assertEqual(self.client.post("/api/fiche-lecteur/champs", headers=ADMIN, json={"code": "PAS BON", "libelle": "X"}).status_code, 422)
        base = {"nom": "BLOT4 Parametre", "numero": f"BLOT4P{self.notice}", "site_id": self.sites[0]}
        manque = self.client.post("/api/usagers", headers=ADMIN, json=base)
        self.assertEqual(manque.status_code, 422)
        self.assertIn("Commune BLOT4", manque.text)
        faux = self.client.post("/api/usagers", headers=ADMIN, json={**base, "champs": {"blot4_commune": "Cergy"}})
        self.assertEqual(faux.status_code, 422)
        bon = self.client.post("/api/usagers", headers=ADMIN, json={**base, "champs": {"blot4_commune": "Bellac"}})
        self.assertEqual(bon.status_code, 201, bon.text)
        self.usagers.append(bon.json()["id"])
        self.assertEqual(bon.json()["champs"], {"blot4_commune": "Bellac"})
        # Champ du socle rendu obligatoire, puis rétabli.
        champs = self.client.get("/api/fiche-lecteur/champs", headers=ADMIN).json()
        telephone = next(c for c in champs if c["code"] == "telephone")
        self.client.put(f"/api/fiche-lecteur/champs/{telephone['id']}", headers=ADMIN, json={**telephone, "obligatoire": True})
        sans = self.client.post("/api/usagers", headers=ADMIN, json={**base, "numero": f"BLOT4Q{self.notice}", "champs": {"blot4_commune": "Aubin"}})
        self.client.put(f"/api/fiche-lecteur/champs/{telephone['id']}", headers=ADMIN, json={**telephone, "obligatoire": False})
        self.assertEqual(sans.status_code, 422)
        self.assertIn("Téléphone", sans.text)
        self.assertEqual(self.client.delete(f"/api/fiche-lecteur/champs/{telephone['id']}", headers=ADMIN).status_code, 400)
        self.assertEqual(self.client.delete(f"/api/fiche-lecteur/champs/{champ}", headers=ADMIN).status_code, 204)
        self.assertTrue(any(c["code"] == "7" for c in self.client.get("/api/fiche-lecteur/csp", headers=ADMIN).json()))

    def test_22_comptes_inactifs(self):
        inactif = self.lecteur("Inactif", self.sites[0], date_expiration=jours(-800), email="inactif@blot4.invalid", created_at=jours(-1000))
        actif_recent = self.lecteur("Recent", self.sites[0], date_expiration=jours(-800), created_at=jours(-1000))
        self.pret_en_retard(actif_recent, self.exemplaire(self.sites[0])[0], retard=2)
        apercu = self.client.get("/api/fiche-lecteur/inactifs?mois=12", headers=ADMIN)
        self.assertEqual(apercu.status_code, 200, apercu.text)
        trouves = {c["id"] for c in self.client.get("/api/fiche-lecteur/inactifs?mois=12", headers=ADMIN).json()["comptes"]}
        self.assertFalse(actif_recent in trouves, "un prêt en cours protège le compte")
        r = self.client.post("/api/fiche-lecteur/inactifs/anonymiser", headers=ADMIN, json={"usager_ids": [inactif, actif_recent], "mois": 12})
        self.assertEqual(r.json(), {"anonymises": 1})
        ligne = self.un("SELECT nom, email, actif, anonymise_le FROM usagers WHERE id=%s", inactif)
        self.assertEqual(ligne[0], "Compte anonymisé")
        self.assertIsNone(ligne[1])
        self.assertIsNotNone(ligne[3])

    def test_23_mailing_chaque_critere_agit(self):
        a, b = self.sites[0], self.sites[1]
        jeune = self.lecteur("Crit1", a, email="crit1@blot4.invalid", date_naissance=jours(-3650), csp="5", code_quartier="BLOT4Q", ville="BLOT4Ville", code_postal="07299", type_usager="individuel")
        senior = self.lecteur("Crit2", b, email="crit2@blot4.invalid", date_naissance=jours(-25000), csp="7", code_quartier="BLOT4R", ville="BLOT4Autre", code_postal="07298", type_usager="collectivite")
        refus = self.lecteur("Crit3", a, email="crit3@blot4.invalid", accept_newsletter=0, csp="5", code_quartier="BLOT4Q", ville="BLOT4Ville")
        sans = self.lecteur("Crit4", a, csp="5", code_quartier="BLOT4Q", ville="BLOT4Ville")
        def ids(**criteres):
            base = {"sites": [a, b]}
            base.update(criteres)
            r = self.client.post("/api/mailing/apercu", headers=ADMIN, json={"criteres": base, "lettre_information": True})
            self.assertEqual(r.status_code, 200, r.text)
            return {x["id"] for x in r.json()["extrait"]} & {jeune, senior, refus, sans}
        self.assertEqual(ids(), {jeune, senior})
        self.assertEqual(ids(types_usager=["collectivite"]), {senior})
        self.assertEqual(ids(age_max=17), {jeune})
        self.assertEqual(ids(age_min=60), {senior})
        self.assertEqual(ids(csp=["7"]), {senior})
        self.assertEqual(ids(secteurs=["BLOT4Q"]), {jeune})
        self.assertEqual(ids(sites=[b]), {senior})
        self.assertEqual(ids(villes=["BLOT4Autre"]), {senior})
        self.assertEqual(ids(codes_postaux=["07299"]), {jeune})
        self.assertEqual(ids(abonnements=[self.abo]), {jeune, senior})
        # Compte exact : la lettre écarte le refus, le courriel simple le garde.
        c = self.client.post("/api/mailing/apercu", headers=ADMIN, json={"criteres": {"secteurs": ["BLOT4Q"]}}).json()
        self.assertEqual((c["lecteurs"], c["joignables_courriel"], c["joignables_lettre"]), (3, 2, 1))

    def test_24_campagne_complete_requete_pieces_cadence_masquage_desinscription(self):
        site = self.sites[2]
        destinataires = [self.lecteur(f"Camp{i}", site, email=f"camp{i}@blot4.invalid", code_quartier="BLOT4CAMP") for i in range(5)]
        public = {"sites": [site], "secteurs": ["BLOT4CAMP"]}
        requete = self.client.post("/api/mailing/requetes", headers=ADMIN, json={"titre": "BLOT4 requête", "criteres": public})
        self.assertEqual(requete.status_code, 201, requete.text)
        relue = next(r for r in self.client.get("/api/mailing/requetes", headers=ADMIN).json() if r["id"] == requete.json()["id"])
        self.assertEqual(relue["criteres"], public)
        modele = self.client.post("/api/mailing/modeles", headers=ADMIN, json={"titre": "BLOT4 modèle", "sujet": "Sujet", "corps": "<p>Bonjour {{prenom}}</p>"})
        self.assertEqual(modele.status_code, 201, modele.text)
        corps = ('<h1>BLOT4 Lettre</h1><p>Bonjour {{nom}}</p><a href="https://exemple.invalid/x">Lien</a><img src="cid:piece0" alt="Image">'
                 '<script>alert(1)</script><p onclick="x()">clic</p>')
        creation = self.client.post("/api/mailing/campagnes", headers=ADMIN, json={"titre": "BLOT4 Campagne", "sujet": "Lettre {{nom_bibliotheque}}", "corps": corps,
                                                                                  "criteres": relue["criteres"], "requete_id": relue["id"], "site_id": site})
        self.assertEqual(creation.status_code, 201, creation.text)
        campagne = creation.json()["id"]
        fichier = self.client.post(f"/api/mailing/campagnes/{campagne}/pieces", headers=ADMIN, files={"fichier": ("programme.pdf", b"%PDF-1.4 essai", "application/pdf")})
        self.assertEqual(fichier.status_code, 201, fichier.text)
        image = self.client.post(f"/api/mailing/campagnes/{campagne}/pieces?en_ligne=true", headers=ADMIN, files={"fichier": ("a.png", b"\x89PNG", "image/png")})
        self.assertEqual(image.status_code, 201, image.text)
        refus = self.client.post(f"/api/mailing/campagnes/{campagne}/pieces?en_ligne=true", headers=ADMIN, files={"fichier": ("a.pdf", b"x", "application/pdf")})
        self.assertEqual(refus.status_code, 422)
        export = self.client.get(f"/api/mailing/campagnes/{campagne}/destinataires.csv?separateur=tabulation", headers=ADMIN)
        self.assertEqual(export.status_code, 200, export.text)
        self.assertEqual(len(list(csv.reader(io.StringIO(export.text.lstrip("﻿")), delimiter="\t"))), 6)
        self.regler(mailing_taille_lot="2", mailing_pause_secondes="0")
        lance = self.client.post(f"/api/mailing/campagnes/{campagne}/lancer", headers=ADMIN)
        self.assertEqual(lance.status_code, 200, lance.text)
        self.assertEqual(lance.json()["total"], 5)
        detail = self.client.get(f"/api/mailing/campagnes/{campagne}", headers=ADMIN).json()
        self.assertEqual(detail["statut"], "terminee", json.dumps(detail, ensure_ascii=False)[:300])
        self.assertEqual((detail["envoyes"], detail["erreurs"]), (5, 0))
        self.assertEqual(self.client.post(f"/api/mailing/campagnes/{campagne}/lancer", headers=ADMIN).status_code, 400)
        message = self.un("SELECT corps, pieces, destinataire FROM envoi_boite_essai WHERE destinataire='camp0@blot4.invalid' ORDER BY id DESC LIMIT 1")
        self.assertIn("BLOT4 Camp0", message[0], "personnalisé pour chaque lecteur")
        self.assertNotIn("<script", message[0])
        self.assertNotIn("onclick", message[0])
        self.assertIn("cid:piece", message[0])
        self.assertEqual(message[1], 1, "pièce jointe")
        self.assertEqual(message[2], "camp0@blot4.invalid", "le lecteur ne voit que sa propre adresse")
        self.assertEqual(self.journal(destinataires[0], "mailing")[0]["campagne_id"], campagne)
        # Destinataires visibles : un seul message par lot, à la demande.
        visible = self.client.post("/api/mailing/campagnes", headers=ADMIN, json={"titre": "BLOT4 Visible", "sujet": "S", "corps": "<p>BLOT4</p>", "criteres": public,
                                                                                  "site_id": site, "masquer_destinataires": False, "lettre_information": False}).json()["id"]
        self.assertEqual(self.client.post(f"/api/mailing/campagnes/{visible}/lancer", headers=ADMIN).status_code, 200)
        groupe = self.un("SELECT destinataire FROM envoi_boite_essai WHERE sujet='S' ORDER BY id DESC LIMIT 1")[0]
        self.assertEqual(groupe.count("@"), 1, "le lot de cinq se coupe par deux : le dernier message porte le cinquième")
        lot = self.un("SELECT destinataire FROM envoi_boite_essai WHERE sujet='S' AND destinataire LIKE '%%,%%' ORDER BY id DESC LIMIT 1")[0]
        self.assertEqual(lot.count("@"), 2, "les destinataires se voient, sur demande")
        # Se désinscrire ouvre une page sans compte et refuse un jeton faux.
        lecteur = destinataires[1]
        faux = self.client.post(f"/api/public/mailing/desinscription?lecteur={lecteur}&jeton=faux")
        self.assertIn("non valable", faux.text)
        self.assertEqual(self.un("SELECT accept_newsletter FROM usagers WHERE id=%s", lecteur)[0], 1)
        jeton = mailing.jeton_desinscription(lecteur)
        self.assertIn("Confirmez", self.client.get(f"/api/public/mailing/desinscription?lecteur={lecteur}&jeton={jeton}").text)
        self.client.post(f"/api/public/mailing/desinscription?lecteur={lecteur}&jeton={jeton}")
        self.assertEqual(self.un("SELECT accept_newsletter FROM usagers WHERE id=%s", lecteur)[0], 0)

    def test_25_publipostage_choix_du_separateur(self):
        site = self.sites[2]
        self.lecteur("Publi", site, email="publi@blot4.invalid", adresse="7 rue, B", code_postal="07000")
        for nom, sep in (("point-virgule", ";"), ("virgule", ","), ("tabulation", "\t"), ("barre", "|")):
            r = self.client.post("/api/mailing/publipostage", headers=ADMIN, json={"criteres": {"sites": [site]}, "separateur": nom})
            self.assertEqual(r.status_code, 200, r.text)
            lignes = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig")), delimiter=sep))
            self.assertEqual(lignes[0][0], "numero", nom)
            self.assertTrue(any("7 rue, B" in l for l in lignes), nom)
        self.assertEqual(self.client.post("/api/mailing/publipostage", headers=ADMIN, json={"separateur": "espace"}).status_code, 422)

    def test_26_courriel_depuis_la_fiche(self):
        lecteur = self.lecteur("Ecrire", self.sites[0], email="ecrire@blot4.invalid", prenom="Essai")
        modeles = self.client.get("/api/mailing/modeles?usage=lecteur", headers=ADMIN).json()
        self.assertTrue(modeles)
        r = self.client.post(f"/api/usagers/{lecteur}/courriel", headers=ADMIN, json={"sujet": "Pour {{prenom}}", "corps": "<p>Bonjour {{prenom}} BLOT4</p>"})
        self.assertEqual(r.status_code, 200, r.text)
        ligne = self.un("SELECT sujet, corps FROM envoi_boite_essai WHERE destinataire='ecrire@blot4.invalid' ORDER BY id DESC LIMIT 1")
        self.assertEqual(ligne[0], "Pour Essai")
        self.assertIn("Bonjour Essai", ligne[1])
        historique = self.client.get(f"/api/usagers/{lecteur}/communications", headers=ADMIN).json()
        self.assertEqual(historique[0]["type"], "courriel_lecteur")
        sans = self.lecteur("SansAdresse", self.sites[0])
        self.assertEqual(self.client.post(f"/api/usagers/{sans}/courriel", headers=ADMIN, json={"sujet": "S", "corps": "C"}).status_code, 400)

    def test_27_portail_avis_preferences_prolongation_annulation(self):
        from auth import create_token as jeton
        site = self.sites[0]
        lecteur = self.lecteur("Portail", site, date_expiration=jours(5), email="portail@blot4.invalid")
        attente = self.lecteur("Attente", site)
        self.regler(usager_alerte_renouvellement_jours="10")
        from routers.opac import get_current_patron
        app.dependency_overrides[get_current_patron] = lambda: {"sub": str(lecteur)}
        try:
            avis = self.client.get("/api/public/mon-compte/avis")
            self.assertEqual(avis.status_code, 200, avis.text)
            self.assertTrue(any(a["genre"] == "cotisation" for a in avis.json()))
            # Une inscription ailleurs ne cache pas l'échéance que la fiche porte pour son site.
            curseur = self.conn.cursor()
            curseur.execute("INSERT INTO usager_inscriptions (usager_id, site_id, date_expiration, origine) VALUES (%s,%s,%s,'BLOT4')", (lecteur, self.sites[1], jours(200)))
            curseur.close()
            self.assertTrue(any("BLOT4 A" in a["texte"] for a in self.client.get("/api/public/mon-compte/avis").json()))
            prefs = self.client.put("/api/public/mon-compte/canaux", json={"accept_mail": True, "accept_sms": False, "accept_courrier": True, "accept_newsletter": False})
            self.assertEqual(prefs.status_code, 200, prefs.text)
            self.assertEqual(self.client.get("/api/public/mon-compte/canaux").json()["accept_sms"], False)
            # Prolongation : plafond de la règle, compteur incrémenté, file d'attente respectée.
            ex, _ = self.exemplaire(site, section="BLOT4S")
            cur = self.conn.cursor()
            cur.execute("INSERT INTO prets (exemplaire_id, usager_id, site_pret_id, date_pret, date_retour_prevue, statut) VALUES (%s,%s,%s,%s,%s,'en_cours')",
                        (ex, lecteur, site, jours(-5), jours(5)))
            pret = cur.lastrowid
            cur.execute("INSERT INTO regles_circulation (site_id, section, duree_pret_jours, duree_prolongation_jours, nb_prolongations_max, pret_possible) VALUES (%s,'BLOT4S',21,10,1,1)", (site,))
            regle = cur.lastrowid
            cur.close()
            ok = self.client.post(f"/api/public/mon-compte/prets/{pret}/renouveler")
            self.assertEqual(ok.status_code, 200, ok.text)
            self.assertEqual(ok.json()["nouvelle_date_retour"], jours(15))
            self.assertEqual(self.un("SELECT nb_prolongations FROM prets WHERE id=%s", pret)[0], 1)
            plafond = self.client.post(f"/api/public/mon-compte/prets/{pret}/renouveler")
            self.assertEqual(plafond.status_code, 400)
            self.assertIn("maximum", plafond.text)
            cur = self.conn.cursor()
            cur.execute("UPDATE prets SET nb_prolongations=0 WHERE id=%s", (pret,))
            cur.execute("INSERT INTO reservations (notice_id, usager_id, site_id, statut, priorite) VALUES (%s,%s,%s,'en_attente',9)", (self.notice, attente, site))
            file = cur.lastrowid
            cur.close()
            attendu = self.client.post(f"/api/public/mon-compte/prets/{pret}/renouveler")
            self.assertEqual(attendu.status_code, 400)
            self.assertIn("réservé", attendu.text)
            cur = self.conn.cursor()
            cur.execute("DELETE FROM reservations WHERE id=%s", (file,))
            cur.execute("DELETE FROM regles_circulation WHERE id=%s", (regle,))
            # Annulation par le lecteur d'une réservation mise de côté.
            ex2, _ = self.exemplaire(site, statut="reservee")
            cur.execute("INSERT INTO reservations (notice_id, usager_id, site_id, statut, exemplaire_id, priorite) VALUES (%s,%s,%s,'disponible',%s,1)", (self.notice, lecteur, site, ex2))
            resa = cur.lastrowid
            cur.close()
            annule = self.client.delete(f"/api/public/mon-compte/reservations/{resa}")
            self.assertEqual(annule.status_code, 200, annule.text)
            alerte = self.un("SELECT id, origine FROM reservation_alertes WHERE reservation_id=%s", resa)
            self.assertEqual(alerte[1], "lecteur")
        finally:
            app.dependency_overrides.pop(get_current_patron, None)

    def test_30_assainissement_a_l_envoi(self):
        # Le message passe par la liste d'autorisation, même ligne ancienne écrite en base sans contrôle.
        site = self.sites[2]
        lecteur = self.lecteur("Piege", site, email="piege@blot4.invalid", prenom='<img src=x onerror=alert(2)>', code_quartier="BLOT4PIEGE")
        piege = ('<p>BLOT4 piege {{prenom}}</p><script>alert(1)</script><img src="x" onerror="alert(3)">'
                 '<a href="javascript:alert(4)">a</a><a href=" JaVa\tScript:alert(5)">b</a><a href="https://exemple.invalid/ok">c</a>'
                 '<img src="cid:piece1" alt="&quot; onerror=&quot;alert(6)"><img src="data:image/png;base64,AA" alt="d">'
                 '<iframe src="https://x.invalid">e</iframe><svg onload="alert(7)"><script>alert(8)</script></svg>'
                 '<p style="color:red;background:url(javascript:alert(9))">f</p>')
        propre = mailing.assainir(piege)
        for interdit in ("<script", "alert(1)", "onerror=\"alert(3)", "javascript", "JaVa", "data:", "<iframe", "<svg", "alert(8)", "url("):
            self.assertNotIn(interdit, propre, interdit)
        self.assertIn('href="https://exemple.invalid/ok"', propre)
        self.assertIn('src="cid:piece1"', propre)
        self.assertIn('alt="&quot; onerror=&quot;alert(6)"', propre, "le piège du alt reste du texte dans son attribut")
        self.assertIn('style="color: red"', propre)
        creation = self.client.post("/api/mailing/campagnes", headers=ADMIN, json={"titre": "BLOT4 Piege", "sujet": "BLOT4 ligne\r\nBcc: x@blot4.invalid", "corps": "<p>x</p>",
                                                                                  "criteres": {"secteurs": ["BLOT4PIEGE"]}, "site_id": site, "lettre_information": False})
        campagne = creation.json()["id"]
        cur = self.conn.cursor()
        cur.execute("UPDATE mailing_campagnes SET corps=%s WHERE id=%s", (piege, campagne))
        cur.close()
        self.assertEqual(self.client.post(f"/api/mailing/campagnes/{campagne}/lancer", headers=ADMIN).status_code, 200)
        corps, sujet = self.un("SELECT corps, sujet FROM envoi_boite_essai WHERE destinataire='piege@blot4.invalid' ORDER BY id DESC LIMIT 1")
        for interdit in ("<script", "javascript", 'onerror="alert(3)', "<img src=x"):
            self.assertNotIn(interdit, corps, interdit)
        self.assertIn("&lt;img src=x onerror=alert(2)&gt;", corps, "le prénom d'une fiche reste du texte")
        self.assertNotIn("\n", sujet)
        direct = self.client.post(f"/api/usagers/{lecteur}/courriel", headers=ADMIN, json={"sujet": "BLOT4", "corps": piege})
        self.assertEqual(direct.status_code, 200, direct.text)
        corps = self.un("SELECT corps FROM envoi_boite_essai WHERE destinataire='piege@blot4.invalid' ORDER BY id DESC LIMIT 1")[0]
        self.assertNotIn("<script", corps)
        self.assertNotIn("javascript", corps)
        modele = self.client.post("/api/mailing/modeles", headers=ADMIN, json={"titre": "BLOT4 piege", "sujet": "S", "corps": piege}).json()["id"]
        relu = next(m for m in self.client.get("/api/mailing/modeles", headers=ADMIN).json() if m["id"] == modele)
        self.assertNotIn("<script", relu["corps"])

    def test_31_droits_sur_le_document_et_message(self):
        a, b = self.sites[0], self.sites[1]
        ex_a, code_a = self.exemplaire(a, message_circulation="BLOT4 message A")
        ex_b, code_b = self.exemplaire(b, message_circulation="BLOT4 message B : pour M. Martin")
        cur = self.conn.cursor()
        cur.execute("INSERT INTO utilisateurs (login, email, nom, prenom, password_hash, role, sites_access, actif, permissions) VALUES (%s,'b4@blot4.invalid','BLOT4','Banc','x','user',%s,1,%s)",
                    (f"blot4d{self.notice}", json.dumps([a]), json.dumps({"circulation": True})))
        guichet = cur.lastrowid
        cur.execute("INSERT INTO utilisateurs (login, email, nom, prenom, password_hash, role, sites_access, actif, permissions) VALUES (%s,'b5@blot4.invalid','BLOT4','Banc','x','user',%s,1,%s)",
                    (f"blot4e{self.notice}", json.dumps([a]), json.dumps({"catalogage": True})))
        sans_droit = cur.lastrowid
        cur.close()
        droit = {"Authorization": "Bearer " + create_token({"sub": str(guichet), "login": "BLOT4", "role": "user", "permissions": {"circulation": True}})}
        autre = {"Authorization": "Bearer " + create_token({"sub": str(sans_droit), "login": "BLOT4", "role": "user", "permissions": {"catalogage": True}})}
        # Sans le droit de circulation : rien, ni en lecture ni en écriture.
        self.assertEqual(self.client.get(f"/api/circulation/exemplaire/{code_a}", headers=autre).status_code, 403)
        self.assertEqual(self.client.get(f"/api/exemplaires/{ex_a}/message-circulation", headers=autre).status_code, 403)
        self.assertEqual(self.client.put(f"/api/exemplaires/{ex_a}/message-circulation", headers=autre, json={"message": "x"}).status_code, 403)
        # Le document d'une autre bibliothèque se lit au guichet, sans son texte libre ni aucun lecteur.
        lu = self.client.get(f"/api/circulation/exemplaire/{code_b}", headers=droit)
        self.assertEqual(lu.status_code, 200, lu.text)
        self.assertEqual(lu.json()["titre"], "BLOT4 Titre")
        self.assertIsNone(lu.json()["message_circulation"])
        self.assertNotIn("Martin", lu.text)
        self.assertFalse({"usager_id", "usager_nom", "emprunteur"} & set(lu.json()))
        self.assertIsNone(self.client.get(f"/api/exemplaires/{ex_b}/message-circulation", headers=droit).json()["message"])
        self.assertEqual(self.client.get(f"/api/circulation/exemplaire/{code_a}", headers=droit).json()["message_circulation"], "BLOT4 message A")
        # L'écriture reste à la bibliothèque du document ; un exemplaire sans bibliothèque se ferme.
        self.assertEqual(self.client.put(f"/api/exemplaires/{ex_b}/message-circulation", headers=droit, json={"message": "x"}).status_code, 403)
        self.assertEqual(self.client.put(f"/api/exemplaires/{ex_a}/message-circulation", headers=droit, json={"message": "BLOT4 neuf"}).status_code, 200)
        self.assertEqual(self.un("SELECT message_circulation FROM exemplaires WHERE id=%s", ex_a)[0], "BLOT4 neuf")
        self.assertEqual(self.un("SELECT message_circulation FROM exemplaires WHERE id=%s", ex_b)[0], "BLOT4 message B : pour M. Martin")
        sans_site, _ = self.exemplaire(None)
        self.assertEqual(self.client.put(f"/api/exemplaires/{sans_site}/message-circulation", headers=droit, json={"message": "x"}).status_code, 403)
        self.assertEqual(self.client.put("/api/exemplaires/999999999/message-circulation", headers=droit, json={"message": "x"}).status_code, 404)

    def test_28_perimetre_d_un_agent_limite(self):
        a, b = self.sites[0], self.sites[1]
        cur = self.conn.cursor()
        cur.execute("INSERT INTO utilisateurs (login, email, nom, prenom, password_hash, role, sites_access, actif) VALUES (%s,'blot4@blot4.invalid','BLOT4','Banc','x','user',%s,1)",
                    (f"blot4{self.notice}", json.dumps([a])))
        agent = cur.lastrowid
        cur.close()
        droits = {"usagers": True, "circulation": True, "parametres": True}
        entete = {"Authorization": "Bearer " + create_token({"sub": str(agent), "login": "BLOT4", "role": "user", "permissions": droits})}
        cur = self.conn.cursor()
        cur.execute("UPDATE utilisateurs SET permissions=%s WHERE id=%s", (json.dumps(droits), agent))
        cur.close()
        try:
            chez_lui = self.lecteur("LimiteA", a)
            ailleurs = self.lecteur("LimiteB", b)
            campagne_b = self.client.post("/api/mailing/campagnes", headers=ADMIN, json={"titre": "BLOT4 Autre", "sujet": "S", "corps": "<p>x</p>", "site_id": b}).json()["id"]
            self.assertEqual(self.client.post(f"/api/mailing/campagnes/{campagne_b}/lancer", headers=entete).status_code, 403)
            self.assertEqual(self.client.post(f"/api/usagers/{ailleurs}/responsables", headers=entete, json={"responsable_id": chez_lui}).status_code, 403)
            self.assertEqual(self.client.post(f"/api/usagers/{ailleurs}/date-retour", headers=entete, json={"portee": "tous", "nouvelle_date": jours(5)}).status_code, 403)
            self.assertEqual(self.client.post(f"/api/admin/notifications/run/retard?site_id={b}", headers=entete).status_code, 403)
            self.assertEqual(self.client.post("/api/admin/notifications/tournees", headers=entete, json={"site_id": b}).status_code, 403)
            self.assertEqual(self.client.put(f"/api/admin/notifications/sites/{b}/config/retard", headers=entete, json={}).status_code, 403)
            # Le public du mailing reste borné à ses lecteurs, même quand il demande l'autre site.
            r = self.client.post("/api/mailing/apercu", headers=entete, json={"criteres": {"sites": [b]}})
            self.assertEqual(r.status_code, 200, r.text)
            self.assertNotIn(ailleurs, [x["id"] for x in r.json()["extrait"]])
            self.assertEqual(self.client.post(f"/api/usagers/{chez_lui}/responsables", headers=entete, json={"responsable_id": chez_lui}).status_code, 400)
            # Lecteurs cloisonnés : le lecteur nommé dans le corps obéit à la visibilité de sa fiche.
            self.regler(reseau_usagers_visibilite="site")
            par_carte = self.lecteur("LimiteCarte", b)
            curseur = self.conn.cursor()
            curseur.execute("INSERT INTO usager_cartes (usager_id, numero, site_id) VALUES (%s,%s,%s)", (par_carte, f"BLOT4C{par_carte}", a))
            curseur.close()
            self.assertEqual(self.client.get(f"/api/usagers/{ailleurs}", headers=entete).status_code, 403)
            refuse = self.client.post(f"/api/usagers/{chez_lui}/responsables", headers=entete, json={"responsable_id": ailleurs})
            self.assertEqual(refuse.status_code, 404, refuse.text)
            self.assertIsNone(self.un("SELECT id FROM usager_responsables WHERE usager_id=%s AND responsable_id=%s", chez_lui, ailleurs))
            permis = self.client.post(f"/api/usagers/{chez_lui}/responsables", headers=entete, json={"responsable_id": par_carte})
            self.assertEqual(permis.status_code, 201, "une carte du site rend le lecteur visible : " + permis.text)
            # Un lien posé par l'administration ne livre pas l'autre lecteur à l'agent limité.
            for usager, responsable in ((chez_lui, ailleurs), (ailleurs, chez_lui)):
                self.assertEqual(self.client.post(f"/api/usagers/{usager}/responsables", headers=ADMIN, json={"responsable_id": responsable}).status_code, 201)
            vue = self.client.get(f"/api/usagers/{chez_lui}/responsables", headers=entete).json()
            self.assertEqual([r["responsable_id"] for r in vue["responsables"]], [par_carte])
            self.assertEqual(vue["a_charge"], [])
            vue_admin = self.client.get(f"/api/usagers/{chez_lui}/responsables", headers=ADMIN).json()
            self.assertEqual({r["responsable_id"] for r in vue_admin["responsables"]}, {par_carte, ailleurs})
        finally:
            self.regler(reseau_usagers_visibilite=self.parametres_avant.get("reseau_usagers_visibilite", "reseau"))
            cur = self.conn.cursor()
            cur.execute("DELETE FROM utilisateurs WHERE id=%s", (agent,))
            cur.close()

    def test_29_reservation_depuis_une_suggestion_et_rapport_d_echange(self):
        from routers.opac import get_current_patron
        lecteur = self.lecteur("Suggere", self.sites[0], email="suggere@blot4.invalid")
        self.regler(reservation_sur_suggestion="true")
        app.dependency_overrides[get_current_patron] = lambda: {"sub": str(lecteur)}
        try:
            r = self.client.post("/api/public/mon-compte/suggestion-achat", json={"titre": "BLOT4 Suggestion", "reserver": True})
            self.assertLess(r.status_code, 300, r.text)
        finally:
            app.dependency_overrides.pop(get_current_patron, None)
        ligne = self.un("SELECT id, reservation_demandee FROM acq_suggestions WHERE usager_id=%s", lecteur)
        self.assertEqual(ligne[1], 1)
        # La réception pose la réservation à la date de la suggestion.
        from routers.acquisitions_router import _inscrire_reservations_suggerees
        cur = self.conn.cursor()
        cur.execute("INSERT INTO acq_notices (titre) VALUES ('BLOT4 Acq')")
        acq = cur.lastrowid
        cur.execute("UPDATE acq_suggestions SET acq_notice_id=%s WHERE id=%s", (acq, ligne[0]))
        cur.close()
        _inscrire_reservations_suggerees(self.conn, acq, self.notice)
        self.assertEqual(self.un("SELECT statut, suggestion_id FROM reservations WHERE usager_id=%s", lecteur), ("en_attente", ligne[0]))
        cur = self.conn.cursor()
        cur.execute("DELETE FROM acq_suggestions WHERE id=%s", (ligne[0],))
        cur.execute("DELETE FROM acq_notices WHERE id=%s", (acq,))
        cur.close()
        self.regler(reservation_sur_suggestion="false")
        publi = self.client.post("/api/mailing/publipostage", headers=ADMIN, json={"criteres": {"sites": [self.sites[2]]}})
        self.assertEqual(publi.status_code, 200)
        rapports = self.client.get("/api/mailing/echanges", headers=ADMIN).json()
        self.assertEqual(rapports[0]["sens"], "export")


if __name__ == "__main__":
    unittest.main()
