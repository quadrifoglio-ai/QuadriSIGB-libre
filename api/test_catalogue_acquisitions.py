"""Catalogue, acquisitions et collections : parcours joués par l'API sur la base du banc.

Les lignes portent le préfixe BLOT3 et disparaissent à la fin.
Usage : python -m unittest test_catalogue_acquisitions
"""
import io
import json
import unittest
from datetime import date, timedelta

from fastapi.testclient import TestClient

from auth import create_token
from db import pool
from main import app
from services.phonetique import cle_mot

ENTETE = {"Authorization": "Bearer " + create_token(
    {"sub": "1", "login": "banc", "role": "admin_general", "permissions": {}})}
SITE = 1


def _isbn13(graine: int) -> str:
    base = f"978{graine:09d}"[:12]
    cle = (10 - sum(int(c) * (3 if i % 2 else 1) for i, c in enumerate(base)) % 10) % 10
    return base + str(cle)


def _notice_unimarc(titre, auteur, isbn, exemplaires=()):
    import pymarc
    r = pymarc.Record(force_utf8=True)
    r.add_field(pymarc.Field(tag="010", indicators=[" ", " "], subfields=[pymarc.Subfield("a", isbn)]))
    r.add_field(pymarc.Field(tag="200", indicators=["1", " "], subfields=[pymarc.Subfield("a", titre)]))
    r.add_field(pymarc.Field(tag="700", indicators=[" ", "1"], subfields=[pymarc.Subfield("a", auteur)]))
    for ex in exemplaires:
        r.add_field(pymarc.Field(tag="995", indicators=[" ", " "], subfields=[pymarc.Subfield(k, v) for k, v in ex.items()]))
    return r.as_marc()


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.conn = pool.get_connection()
        cls.conn._cnx.autocommit = True
        cls.cur = cls.conn.cursor()
        cls.graine = date.today().toordinal() * 1000 + (id(cls) % 1000)

    @classmethod
    def tearDownClass(cls):
        c = cls.cur
        c.execute("DELETE ao FROM acq_anomalies ao JOIN acq_lignes_commande l ON l.id=ao.ligne_id "
                  "JOIN acq_notices n ON n.id=l.acq_notice_id WHERE n.titre LIKE 'BLOT3%'")
        c.execute("DELETE l FROM acq_lignes_commande l JOIN acq_notices n ON n.id=l.acq_notice_id WHERE n.titre LIKE 'BLOT3%'")
        c.execute("DELETE r FROM acq_relances r JOIN acq_fournisseurs f ON f.id=r.fournisseur_id WHERE f.nom LIKE 'BLOT3%'")
        c.execute("DELETE l FROM acq_lignes_commande l JOIN acq_commandes co ON co.id=l.commande_id "
                  "JOIN acq_fournisseurs f ON f.id=co.fournisseur_id WHERE f.nom LIKE 'BLOT3%'")
        c.execute("DELETE co FROM acq_commandes co JOIN acq_fournisseurs f ON f.id=co.fournisseur_id WHERE f.nom LIKE 'BLOT3%'")
        c.execute("DELETE FROM acq_relances WHERE objet LIKE '%Relance%' AND created_by='banc' AND corps LIKE '%BLOT3%'")
        c.execute("DELETE FROM acq_suggestions WHERE titre LIKE 'BLOT3%'")
        c.execute("DELETE FROM acq_notices WHERE titre LIKE 'BLOT3%'")
        c.execute("DELETE FROM acq_fournisseurs WHERE nom LIKE 'BLOT3%'")
        c.execute("DELETE FROM depots_externes WHERE nom LIKE 'BLOT3%'")
        c.execute("DELETE FROM recolement_campagnes WHERE libelle LIKE 'BLOT3%'")
        c.execute("DELETE FROM import_profils WHERE code LIKE 'blot3%'")
        c.execute("DELETE FROM import_rapports WHERE fichier LIKE 'BLOT3%'")
        c.execute("DELETE FROM materiel_items WHERE nom LIKE 'BLOT3%'")
        c.execute("DELETE FROM types_notice WHERE code LIKE 'blot3%'")
        c.execute("DELETE FROM reservations WHERE usager_id IN (SELECT id FROM usagers WHERE nom LIKE 'BLOT3%')")
        c.execute("DELETE FROM usagers WHERE nom LIKE 'BLOT3%'")
        c.execute("SELECT DISTINCT z.notice_id FROM zones z JOIN sous_zones s ON s.zone_id=z.id "
                  "WHERE z.code='200' AND s.code='a' AND s.valeur LIKE 'BLOT3%'")
        for (nid,) in c.fetchall():
            c.execute("DELETE FROM reservations WHERE notice_id=%s", (nid,))
            c.execute("DELETE FROM exemplaires WHERE notice_id=%s", (nid,))
            c.execute("DELETE FROM notices WHERE id=%s", (nid,))
        cls.conn.close()

    def _post(self, url, attendu=None, **k):
        r = self.client.post(url, headers=ENTETE, **k)
        if attendu is None:
            self.assertLess(r.status_code, 300, f"{url} : {r.text}")
        else:
            self.assertEqual(r.status_code, attendu, f"{url} : {r.text}")
        return r.json() if r.headers.get("content-type", "").startswith("application/json") else r

    def _get(self, url, **k):
        r = self.client.get(url, headers=ENTETE, **k)
        self.assertEqual(r.status_code, 200, f"{url} : {r.text}")
        return r

    def _un(self, requete, *params):
        self.cur.execute(requete, params)
        return self.cur.fetchone()

    def _fournisseur(self, remise=12.5):
        return self._post("/api/acquisitions/fournisseurs", json={
            "nom": "BLOT3 Librairie", "email": "banc@example.invalid", "remise_defaut": remise,
            "type_fournisseur": "libraire", "site_id": SITE})["id"]

    def _commande(self, fournisseur):
        return self._post("/api/acquisitions/commandes", json={
            "fournisseur_id": fournisseur, "site_id": SITE, "notes": "BLOT3", "engagement": "ENG-BLOT3", "exercice": 2031})["id"]

    def _acq_notice(self, titre, isbn="", auteur="BLOT3 Auteur", editeur="BLOT3 Éditions", section=None):
        return self._post("/api/acquisitions/notices", json={
            "titre": titre, "auteur": auteur, "isbn": isbn, "editeur": editeur, "prix_public": 20, "site_id": SITE, "section": section})


class Reception(Base):
    def test_circuit_complet_de_la_commande(self):
        f = self._fournisseur()
        cmd = self._commande(f)
        isbn = _isbn13(self.graine % 10**9)
        an = self._acq_notice("BLOT3 Roman commandé", isbn)
        an2 = self._acq_notice("BLOT3 Second titre", _isbn13((self.graine + 1) % 10**9))

        # La ligne reprend d'elle-même la remise du fournisseur.
        detail = self._post(f"/api/acquisitions/commandes/{cmd}/lignes",
                            json={"acq_notice_id": an["id"], "quantite": 3, "prix_unitaire": 20, "section": "Adultes"})
        self.assertEqual(float(detail["lignes"][0]["remise_pct"]), 12.5)
        detail = self._post(f"/api/acquisitions/commandes/{cmd}/lignes",
                            json={"acq_notice_id": an2["id"], "quantite": 1, "prix_unitaire": 10})
        ligne, ligne2 = detail["lignes"][0]["id"], detail["lignes"][1]["id"]

        # Le filtre par engagement et par exercice retrouve le bon, et lui seul.
        trouves = self._get("/api/acquisitions/commandes", params={"engagement": "ENG-BLOT3", "exercice": 2031}).json()
        self.assertIn(cmd, [c["id"] for c in trouves])
        self.assertNotIn(cmd, [c["id"] for c in self._get("/api/acquisitions/commandes", params={"exercice": 1999}).json()])
        self.assertIn(cmd, [c["id"] for c in self._get("/api/acquisitions/commandes", params={"auteur": "BLOT3 Auteur"}).json()])

        # Le bon sort dans les trois formats, avec son modèle.
        for fmt, signature in (("pdf", b"%PDF"), ("docx", b"PK"), ("xlsx", b"PK")):
            r = self._get(f"/api/acquisitions/commandes/{cmd}/document", params={"format": fmt, "ordre": "editeur"})
            self.assertTrue(r.content.startswith(signature), fmt)

        # L'envoi porte le titre au catalogue : le badge et la réservation lisent ce lien.
        self._post(f"/api/acquisitions/commandes/{cmd}/envoyer")
        notice_id = self._un("SELECT notice_id FROM acq_notices WHERE id=%s", an["id"])[0]
        self.assertTrue(notice_id)
        etats = self._post("/api/acquisitions/etats-titres", json={"notice_ids": [notice_id]})
        self.assertEqual(etats[str(notice_id)]["en_commande"], 3)

        # Lecture de l'ISBN : le produit retrouve la ligne, sous sa forme avec tirets.
        vu = self._get(f"/api/acquisitions/commandes/{cmd}/reperer", params={"code": f"{isbn[:3]}-{isbn[3:]}"}).json()
        self.assertEqual(vu["ligne_id"], ligne)
        self.assertFalse(self._get(f"/api/acquisitions/commandes/{cmd}/reperer", params={"code": "9780000000002"}).json()["trouvee"])

        # Un autre ISBN à la réception : refus et anomalie consignée.
        self._post(f"/api/acquisitions/lignes/{ligne}/recevoir", 409, json={"quantite": 1, "isbn_lu": "9780000000002"})
        anomalies = self._get(f"/api/acquisitions/commandes/{cmd}/anomalies").json()
        self.assertEqual(anomalies[0]["nature"], "non_conforme")
        self._post(f"/api/acquisitions/commandes/{cmd}/anomalies/{anomalies[0]['id']}/resoudre")

        # Réception partielle : deux sur trois, avec leurs codes-barres.
        code1, code2 = f"BLOT3A{self.graine}", f"BLOT3B{self.graine}"
        r = self._post(f"/api/acquisitions/lignes/{ligne}/recevoir",
                       json={"quantite": 2, "codes_barres": [code1, code2], "isbn_lu": isbn})
        self.assertEqual(len(r["exemplaires"]), 2)
        self.assertEqual(r["reste"], 1)
        self.assertEqual(self._un("SELECT statut, quantite_recue FROM acq_lignes_commande WHERE id=%s", ligne), ("en_attente", 2))
        self.assertEqual(self._un("SELECT statut FROM acq_commandes WHERE id=%s", cmd)[0], "partielle")
        ex = self._un("SELECT code_barres, section, statut, fournisseur_id FROM exemplaires WHERE id=%s", r["exemplaires"][0])
        self.assertEqual(ex, (code1, "Adultes", "en_traitement", f))

        # Un exemplaire en sus se rattache à la ligne sans solder l'attendu.
        r = self._post(f"/api/acquisitions/lignes/{ligne}/recevoir", json={"quantite": 0, "quantite_en_sus": 1})
        self.assertEqual(self._un("SELECT quantite_en_sus, quantite_recue FROM acq_lignes_commande WHERE id=%s", ligne), (1, 2))
        self.assertEqual(self._un("SELECT acq_ligne_id FROM exemplaires WHERE id=%s", r["exemplaires"][0])[0], ligne)

        # Réponse du fournisseur, puis annulation motivée de l'autre ligne.
        self.client.put(f"/api/acquisitions/lignes/{ligne}/etat", headers=ENTETE, json={"etat_fournisseur": "en_reimpression"})
        suivi = self._get("/api/acquisitions/suivi", params={"etat_fournisseur": "en_reimpression", "numero": detail["numero"]}).json()
        self.assertEqual([l["ligne_id"] for l in suivi["lignes"]], [ligne])
        self.assertTrue(self._get("/api/acquisitions/suivi", params={"format": "xlsx", "numero": detail["numero"]}).content.startswith(b"PK"))
        self._post(f"/api/acquisitions/lignes/{ligne2}/annuler", json={"motif": "Titre épuisé"})
        self.assertEqual(self._un("SELECT statut, motif_annulation FROM acq_lignes_commande WHERE id=%s", ligne2), ("annulee", "Titre épuisé"))

        # Relance d'une monographie : lettre rédigée, ligne marquée, trace conservée.
        self.cur.execute("UPDATE acq_commandes SET date_commande=%s WHERE id=%s", (date.today() - timedelta(days=90), cmd))
        apercu = self._get("/api/acquisitions/relances/apercu", params={"jours": 60}).json()
        self.assertTrue(any(ligne in [l["ligne_id"] for l in g["lignes"]] for g in apercu["groupes"]))
        relance = self._post("/api/acquisitions/relances", json={"fournisseur_id": f, "ligne_ids": [ligne], "canal": "courrier"})
        self.assertIn("BLOT3 Roman commandé", relance["corps"])
        self.assertEqual(self._un("SELECT nb_relances FROM acq_lignes_commande WHERE id=%s", ligne)[0], 1)
        self.assertTrue(self._get(f"/api/acquisitions/relances/{relance['id']}/pdf").content.startswith(b"%PDF"))
        self.assertIn(relance["id"], [x["id"] for x in self._get("/api/acquisitions/relances").json()])
        self._post(f"/api/acquisitions/lignes/{ligne}/recevoir", json={})
        self.assertEqual(self._un("SELECT statut FROM acq_commandes WHERE id=%s", cmd)[0], "recue")

    def test_reception_globale_et_statut_regle(self):
        f = self._fournisseur(0)
        cmd = self._commande(f)
        for i in (11, 12):
            an = self._acq_notice(f"BLOT3 Global {i}", _isbn13((self.graine + i) % 10**9))
            self._post(f"/api/acquisitions/commandes/{cmd}/lignes", json={"acq_notice_id": an["id"], "quantite": 2, "prix_unitaire": 5})
        self._post(f"/api/acquisitions/commandes/{cmd}/recevoir-tout", 400)
        self._post(f"/api/acquisitions/commandes/{cmd}/envoyer")
        r = self._post(f"/api/acquisitions/commandes/{cmd}/recevoir-tout", json={"statut": "disponible"})
        self.assertEqual((r["lignes_recues"], r["exemplaires"], r["erreurs"]), (2, 4, []))
        self.assertEqual(self._un("SELECT statut FROM acq_commandes WHERE id=%s", cmd)[0], "recue")
        self.assertEqual(self._un("SELECT COUNT(*) FROM exemplaires e JOIN acq_lignes_commande l ON l.id=e.acq_ligne_id "
                                  "WHERE l.commande_id=%s AND e.statut='disponible'", cmd)[0], 4)


class Portail(Base):
    def test_lecteur_reserve_un_titre_en_commande(self):
        import auth
        f = self._fournisseur(0)
        cmd = self._commande(f)
        an = self._acq_notice("BLOT3 Portail en commande", _isbn13((self.graine + 90) % 10**9))
        self._post(f"/api/acquisitions/commandes/{cmd}/lignes", json={"acq_notice_id": an["id"], "quantite": 1, "prix_unitaire": 5})
        self._post(f"/api/acquisitions/commandes/{cmd}/envoyer")
        notice = self._un("SELECT notice_id FROM acq_notices WHERE id=%s", an["id"])[0]
        self.cur.execute("INSERT INTO usagers (numero, nom, actif) VALUES (%s,'BLOT3 Portail',1)", (f"BLOT3-W{self.graine}",))
        usager = self.cur.lastrowid
        lecteur = {"Authorization": "Bearer " + auth.create_token({"sub": str(usager), "type": "patron", "numero": f"BLOT3-W{self.graine}"})}
        self.cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='reservation_anticipee_active'")
        avant = self.cur.fetchone()[0]
        try:
            self.cur.execute("UPDATE parametres_globaux SET valeur='0' WHERE cle='reservation_anticipee_active'")
            r = self.client.post("/api/public/mon-compte/reserver", headers=lecteur, json={"notice_id": notice})
            self.assertEqual(r.status_code, 400, r.text)
            self.cur.execute("UPDATE parametres_globaux SET valeur='1' WHERE cle='reservation_anticipee_active'")
            r = self.client.post("/api/public/mon-compte/reserver", headers=lecteur, json={"notice_id": notice})
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual(self._un("SELECT site_id, statut FROM reservations WHERE usager_id=%s", usager), (SITE, "en_attente"))
        finally:
            self.cur.execute("UPDATE parametres_globaux SET valeur=%s WHERE cle='reservation_anticipee_active'", (avant,))


class Doublons(Base):
    def test_titre_deja_au_catalogue(self):
        isbn = _isbn13((self.graine + 30) % 10**9)
        r = self._post("/api/notices", json={"type_doc": "monographie", "statut": "valide", "zones": [
            {"code": "010", "ind1": " ", "ind2": " ", "position": 0, "sous_zones": [{"code": "a", "valeur": isbn, "position": 0}]},
            {"code": "200", "ind1": "1", "ind2": " ", "position": 1, "sous_zones": [{"code": "a", "valeur": "BLOT3 Déjà là", "position": 0}]}]})
        notice_id = r["id"]
        v = self._get("/api/acquisitions/verifier", params={"isbn": isbn}).json()
        self.assertEqual(v["catalogue"][0]["notice_id"], notice_id)
        self.assertTrue(v["doublon"])
        self.assertFalse(self._get("/api/acquisitions/verifier", params={"titre": "BLOT3 Titre inconnu de tous"}).json()["doublon"])

        # La commande de ce titre se rattache à la notice, sans en créer une seconde.
        an = self._acq_notice("BLOT3 Déjà là", isbn)
        self.assertEqual(an["notice_id"], notice_id)

        # Une suggestion du même titre attend la décision de l'agent.
        s = self._post("/api/acquisitions/suggestions", json={"titre": "BLOT3 Déjà là", "isbn": isbn, "site_id": SITE})
        refus = self.client.post(f"/api/acquisitions/suggestions/{s['id']}/accepter", headers=ENTETE)
        self.assertEqual(refus.status_code, 409)
        ok = self._post(f"/api/acquisitions/suggestions/{s['id']}/accepter", params={"forcer": True})
        self.assertEqual(self._un("SELECT notice_id FROM acq_notices WHERE id=%s", ok["acq_notice_id"])[0], notice_id)
        self.assertTrue(self._get("/api/acquisitions/suggestions-export", params={"format": "xlsx"}).content.startswith(b"PK"))

    def test_validation_restreinte(self):
        self.cur.execute("UPDATE parametres_globaux SET valeur='1' WHERE cle='acq_suggestions_validation_restreinte'")
        try:
            s = self._post("/api/acquisitions/suggestions", json={"titre": "BLOT3 Restreinte", "site_id": SITE})
            agent = {"Authorization": "Bearer " + create_token({"sub": "1", "login": "banc2", "role": "user", "permissions": {}})}
            r = self.client.post(f"/api/acquisitions/suggestions/{s['id']}/accepter", headers=agent)
            self.assertEqual(r.status_code, 403, r.text)
            autorise = {"Authorization": "Bearer " + create_token({"sub": "1", "login": "banc3", "role": "user", "permissions": {"acquisitions": True}})}
            r = self.client.post(f"/api/acquisitions/suggestions/{s['id']}/accepter", headers=autorise)
            self.assertEqual(r.status_code, 200, r.text)
        finally:
            self.cur.execute("UPDATE parametres_globaux SET valeur='0' WHERE cle='acq_suggestions_validation_restreinte'")

    def test_reservation_depuis_suggestion_servie_a_la_reception(self):
        self.cur.execute("INSERT INTO usagers (numero, nom, actif) VALUES (%s,'BLOT3 Lecteur',1)", (f"BLOT3-{self.graine}",))
        usager = self.cur.lastrowid
        s = self._post("/api/acquisitions/suggestions", json={"titre": "BLOT3 Suggéré réservé", "usager_id": usager, "site_id": SITE})
        self.client.put("/api/acquisitions/reglages", headers=ENTETE, json={"reglages": {"acq_reservation_depuis_suggestion": "1"}})
        try:
            ok = self._post(f"/api/acquisitions/suggestions/{s['id']}/accepter")
        finally:
            self.client.put("/api/acquisitions/reglages", headers=ENTETE, json={"reglages": {"acq_reservation_depuis_suggestion": "0"}})
        self.assertTrue(ok["reservation_id"])
        f = self._fournisseur(0)
        cmd = self._commande(f)
        self._post(f"/api/acquisitions/commandes/{cmd}/lignes", json={"acq_notice_id": ok["acq_notice_id"], "quantite": 1, "prix_unitaire": 5})
        self._post(f"/api/acquisitions/commandes/{cmd}/envoyer")
        self._post(f"/api/acquisitions/commandes/{cmd}/recevoir-tout")
        statut, ex = self._un("SELECT statut, exemplaire_id FROM reservations WHERE id=%s", ok["reservation_id"])
        self.assertEqual(statut, "disponible")
        self.assertEqual(self._un("SELECT statut FROM exemplaires WHERE id=%s", ex)[0], "reservee")


class Import995(Base):
    def _profil(self, code, **k):
        corps = {"code": code, "nom": f"BLOT3 {code}", "format": "unimarc", "creer_exemplaires": True,
                 "correspondance_995": {"f": "code_barres", "k": "cote", "e": "section", "b": "site_code"}, **k}
        return self._post("/api/import/profils", json=corps)["id"]

    def _charger(self, donnees, profil, nom="BLOT3 fichier.mrc"):
        return self._post("/api/import/upload", files={"file": (nom, io.BytesIO(donnees))},
                          data={"profil_id": str(profil)})

    def test_exemplaires_tires_de_la_995_avec_correspondances(self):
        g = self.graine
        profil = self._profil(f"blot3_a{g % 10000}", correspondance_valeurs={"section": {"ADU": "Adultes"}, "site_code": {"MDA": SITE}})
        fichier = (_notice_unimarc("BLOT3 Notice 995", "BLOT3 A", _isbn13((g + 40) % 10**9),
                                   [{"f": f"BLOT3C{g}", "k": "R DUR", "e": "ADU", "b": "MDA"},
                                    {"f": f"BLOT3D{g}", "k": "R DUR", "e": "ADU", "b": "MDA"}]))
        session = self._charger(fichier, profil)
        self.assertEqual((session["total"], session["nb_exemplaires"]), (1, 2))
        r = self._post(f"/api/import/confirm/{session['session_id']}", json={"site_id": SITE})
        self.assertEqual((r["imported"], r["exemplaires"]), (1, 2))
        ex = self._un("SELECT section, cote, site_id FROM exemplaires WHERE code_barres=%s", f"BLOT3C{g}")
        self.assertEqual(ex, ("Adultes", "R DUR", SITE))
        # La 995 entre en table : elle ne reste pas dans les zones de la notice.
        nid = self._un("SELECT notice_id FROM exemplaires WHERE code_barres=%s", f"BLOT3C{g}")[0]
        self.assertEqual(self._un("SELECT COUNT(*) FROM zones WHERE notice_id=%s AND code='995'", nid)[0], 0)
        # Le compte rendu garde le sort de chaque notice, motif compris.
        session = self._charger(fichier, profil)
        r = self._post(f"/api/import/confirm/{session['session_id']}", params={"matching": "isbn"}, json={"site_id": SITE})
        rapport = self._get(f"/api/import/rapports/{r['rapport_id']}").json()
        self.assertEqual(rapport["lignes"][0]["resultat"], "ignoree")
        self.assertIn("Doublon (ISBN)", rapport["lignes"][0]["motif"])
        self.assertIn("existe déjà", rapport["lignes"][0]["motif"])

    def test_profil_tabule_et_criteres_de_doublon(self):
        g = self.graine
        colonnes = {"titre": "200$a", "auteur": "700$a", "ean": "073$a", "age": "333$a"}
        pid = self._post("/api/import/profils", json={"code": f"blot3_j{g % 10000}", "nom": "BLOT3 Jeux", "format": "csv",
                                                       "colonnes": colonnes, "type_doc": "objet", "separateur": ";"})["id"]
        contenu = f"titre;auteur;ean;age\nBLOT3 Jeu de piste;BLOT3 Ludo;{3000000000000 + g % 10**9};8 ans\n".encode()
        session = self._charger(contenu, pid, "BLOT3 jeux.csv")
        self.assertEqual(session["total"], 1)
        r = self._post(f"/api/import/confirm/{session['session_id']}")
        self.assertEqual(r["imported"], 1)
        nid = self._un("SELECT z.notice_id FROM zones z JOIN sous_zones s ON s.zone_id=z.id WHERE z.code='200' AND s.valeur='BLOT3 Jeu de piste' ORDER BY z.id DESC LIMIT 1")[0]
        self.assertEqual(self._un("SELECT type_doc FROM notices WHERE id=%s", nid)[0], "objet")
        # Une entête qui ne correspond pas se refuse en disant ce qu'elle a lu.
        r = self.client.post("/api/import/upload", headers=ENTETE, files={"file": ("x.csv", io.BytesIO(b"a;b\n1;2\n"))}, data={"profil_id": str(pid)})
        self.assertEqual(r.status_code, 422)
        self.assertIn("Colonnes lues", r.text)
        # L'EAN reconnaît le doublon quand l'établissement le demande.
        self.client.put(f"/api/import/profils/{pid}", headers=ENTETE, json={
            "code": f"blot3_j{g % 10000}", "nom": "BLOT3 Jeux", "format": "csv", "colonnes": colonnes, "type_doc": "objet",
            "criteres_doublon": "ean", "doublon": "isbn"})
        contenu2 = contenu.replace(b"Jeu de piste", b"Autre titre")
        session = self._charger(contenu2, pid, "BLOT3 jeux2.csv")
        r = self._post(f"/api/import/confirm/{session['session_id']}", params={"matching": "isbn"})
        self.assertEqual((r["skipped"], r["imported"]), (1, 0))
        self.assertEqual(self._get("/api/import/reglages").json()["criteres_disponibles"][1], "ean")

    def test_livre_les_profils_nommes(self):
        codes = {p["code"] for p in self._get("/api/import/profils").json()}
        self.assertTrue({"indexpresse", "gam", "libfly", "wikiludo", "mda", "electre"} <= codes)

    def test_circuit_de_depot_mda(self):
        g = self.graine
        profil = self._profil(f"blot3_m{g % 10000}", est_depot=True)
        fichier = b"".join(_notice_unimarc(f"BLOT3 Dépôt {i}", "BLOT3 M", _isbn13((g + 50 + i) % 10**9),
                                           [{"f": f"BLOT3M{i}{g}", "k": f"C{i}"}]) for i in range(3))
        session = self._charger(fichier, profil)
        r = self._post(f"/api/import/confirm/{session['session_id']}",
                       json={"site_id": SITE, "depot_nom": "BLOT3 Navette", "date_retour_prevue": "2031-01-15"})
        depot = r["depot_id"]
        self.assertEqual(r["exemplaires"], 3)
        d = self._get(f"/api/depots/{depot}").json()
        self.assertEqual(len(d["exemplaires"]), 3)
        # Retour partiel : un document en prêt reste au dépôt, un inconnu se signale.
        self.cur.execute("UPDATE exemplaires SET statut='pretee' WHERE code_barres=%s", (f"BLOT3M1{g}",))
        r = self._post(f"/api/depots/{depot}/retour", json={"codes_barres": [f"BLOT3M0{g}", f"BLOT3M1{g}", "BLOT3INCONNU"]})
        self.assertEqual((r["rendus"], r["en_pret"], r["hors_depot"], r["statut_depot"]),
                         ([f"BLOT3M0{g}"], [f"BLOT3M1{g}"], ["BLOT3INCONNU"], "en_cours"))
        self.assertEqual(self._un("SELECT pret_possible FROM exemplaires WHERE code_barres=%s", f"BLOT3M0{g}")[0], 0)
        # Le retrait supprime ce qui est rendu et la notice orpheline, sur demande.
        r = self._post(f"/api/depots/{depot}/retirer", params={"supprimer_notices": True})
        self.assertEqual((r["exemplaires_retires"], r["notices_retirees"]), (1, 1))
        self.assertIsNone(self._un("SELECT id FROM exemplaires WHERE code_barres=%s", f"BLOT3M0{g}"))
        self.cur.execute("UPDATE exemplaires SET statut='disponible' WHERE code_barres=%s", (f"BLOT3M1{g}",))
        self._post(f"/api/depots/{depot}/retour", json={"codes_barres": [f"BLOT3M1{g}", f"BLOT3M2{g}"]})
        self.assertEqual(self._get(f"/api/depots/{depot}").json()["statut"], "clos")
        self.assertIn("Code-barres", self._get(f"/api/depots/{depot}/bordereau").text)


class Catalogue(Base):
    def _notice(self, titre, zones=(), type_doc="monographie"):
        z = [{"code": "200", "ind1": "1", "ind2": " ", "position": 0, "sous_zones": [{"code": "a", "valeur": titre, "position": 0}]}]
        for i, (code, sous) in enumerate(zones):
            z.append({"code": code, "ind1": " ", "ind2": " ", "position": i + 1,
                      "sous_zones": [{"code": c, "valeur": v, "position": j} for j, (c, v) in enumerate(sous)]})
        return self._post("/api/notices", json={"type_doc": type_doc, "statut": "valide", "zones": z})["id"]

    def _exemplaire(self, notice, code, **k):
        self.cur.execute("INSERT INTO exemplaires (notice_id, code_barres, statut, pret_possible, reservable, site_id, cote) "
                         "VALUES (%s,%s,'disponible',1,1,%s,%s)", (notice, code, SITE, k.get("cote", "BLOT3")))
        return self.cur.lastrowid

    def test_tomes_manquants(self):
        serie = f"BLOT3 Saga {self.graine}"
        for t in (1, 2, 5):
            n = self._notice(f"BLOT3 Tome {t}", [("461", [("t", serie), ("v", f"Tome {t}")])])
            self._exemplaire(n, f"BLOT3T{t}{self.graine}")
        r = self._get("/api/series/manques", params={"serie": serie}).json()
        self.assertEqual(r["series"][0]["manquants"], [3, 4])
        self.assertEqual(r["series"][0]["presents"], [1, 2, 5])

    def test_piege_au_pret_et_au_retour(self):
        n = self._notice("BLOT3 Jeu piégé")
        code = f"BLOT3P{self.graine}"
        ex = self._exemplaire(n, code)
        r = self.client.put(f"/api/exemplaires/{ex}", headers=ENTETE, json={"site_id": SITE, "code_barres": code,
                            "message_circulation": "Compter les 54 pièces"})
        self.assertEqual(r.status_code, 200, r.text)
        self.cur.execute("INSERT INTO usagers (numero, nom, actif) VALUES (%s,'BLOT3 Emprunteur',1)", (f"BLOT3-P{self.graine}",))
        usager = self.cur.lastrowid
        p = self._post("/api/circulation/pret", json={"code_barres": code, "usager_id": usager, "site_pret_id": SITE})
        self.assertEqual(p["alertes"]["document"], "Compter les 54 pièces")
        q = self._post("/api/circulation/retour", json={"code_barres": code, "site_retour_id": SITE})
        self.assertEqual(q["alertes"]["document"], "Compter les 54 pièces")
        self.cur.execute("DELETE FROM prets WHERE usager_id=%s", (usager,))

    def test_cote_proposee(self):
        n = self._notice("BLOT3 Les baleines", [("676", [("a", "599.5")]), ("700", [("a", "Écoiffier"), ("b", "Anne")])])
        self.assertEqual(self._get("/api/catalogue/proposer-cote", params={"notice_id": n}).json()["cote"], "599.5 ECO")
        anciens = self._get("/api/catalogue/reglages").json()["cote_regle"]
        self.client.put("/api/catalogue/reglages", headers=ENTETE, json={"reglages": {"cote_regle": "{section} {titre3}"}})
        try:
            self.assertEqual(self._get("/api/catalogue/proposer-cote", params={"notice_id": n, "section": "J"}).json()["cote"], "J BLO")
        finally:
            self.client.put("/api/catalogue/reglages", headers=ENTETE, json={"reglages": {"cote_regle": anciens}})

    def test_elements_rda(self):
        n = self._notice("BLOT3 RDA", type_doc="dvd")
        self.assertEqual(self._post(f"/api/catalogue/notices/{n}/rda")["ajoutees"], ["181", "182", "183"])
        self.assertEqual(self._post(f"/api/catalogue/notices/{n}/rda")["ajoutees"], [])

    def test_type_de_notice_ajoute_a_lenum(self):
        code = f"blot3_type{self.graine % 1000}"
        r = self.client.put("/api/types-notice", headers=ENTETE, json={"code": code, "libelle": "BLOT3 Instrument"})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertIn(code, [t["code"] for t in self._get("/api/types-notice").json()])
        n = self._notice("BLOT3 Violon", type_doc=code)
        self.assertEqual(self._un("SELECT type_doc FROM notices WHERE id=%s", n)[0], code)
        self.cur.execute("UPDATE notices SET type_doc='objet' WHERE id=%s", (n,))

    def test_grille_valeurs_par_defaut_et_listes(self):
        r = self._post("/api/grilles", json={"nom": "BLOT3 Grille", "type_doc": "objet", "zones": [
            {"code": "200", "position": 0, "sous_zones": [{"code": "a", "position": 0}]},
            {"code": "101", "position": 1, "sous_zones": [{"code": "a", "position": 0, "valeur_defaut": "fre",
                                                           "liste_valeurs": "fre\neng", "liste_fermee": True}]}]})
        try:
            sz = r["zones"][1]["sous_zones"][0]
            self.assertEqual((sz["valeur_defaut"], sz["liste_valeurs"], sz["liste_fermee"]), ("fre", "fre\neng", 1))
        finally:
            self.client.delete(f"/api/grilles/{r['id']}", headers=ENTETE)

    def test_modele_dexemplaire(self):
        m = self._post("/api/exemplaire-templates", json={"nom": "BLOT3 Modèle", "section": "Jeunesse"})
        self.addCleanup(lambda: self.client.delete(f"/api/exemplaire-templates/{m['id']}", headers=ENTETE))
        self.assertIn(m["id"], [t["id"] for t in self._get("/api/exemplaire-templates").json()])
        sans = {"Authorization": "Bearer " + create_token({"sub": "1", "login": "blot3s", "role": "user", "permissions": {}})}
        corps = {"nom": "BLOT3 Refusé"}
        self.assertEqual(self.client.post("/api/exemplaire-templates", headers=sans, json=corps).status_code, 403)
        self.assertEqual(self.client.put(f"/api/exemplaire-templates/{m['id']}", headers=sans, json=corps).status_code, 403)
        self.assertEqual(self.client.delete(f"/api/exemplaire-templates/{m['id']}", headers=sans).status_code, 403)
        self.assertEqual(self.client.get("/api/exemplaire-templates", headers=sans).status_code, 200)
        avec = {"Authorization": "Bearer " + create_token({"sub": "1", "login": "blot3c", "role": "user", "permissions": {"catalogage": True}})}
        self.assertEqual(self.client.put(f"/api/exemplaire-templates/{m['id']}", headers=avec, json={"nom": "BLOT3 Modèle revu"}).status_code, 200)

    def test_autorites_liees_au_passage_de_limport(self):
        import pymarc
        r = pymarc.Record(force_utf8=True)
        r.add_field(pymarc.Field(tag="200", indicators=["1", " "], subfields=[pymarc.Subfield("a", "BLOT3 Avec autorité")]))
        r.add_field(pymarc.Field(tag="700", indicators=[" ", "1"], subfields=[pymarc.Subfield("a", f"BLOT3Vedette{self.graine}")]))
        s = self._post("/api/import/upload", files={"file": ("BLOT3.mrc", io.BytesIO(r.as_marc()))}, data={"format": "unimarc"})
        c = self._post(f"/api/import/confirm/{s['session_id']}", json={"lier_autorites": True})
        self.addCleanup(lambda: self.cur.execute("DELETE FROM autorites WHERE forme_retenue LIKE 'BLOT3Vedette%'"))
        self.assertGreaterEqual(c["autorites_liees"], 1)
        self.assertTrue(self._un("SELECT id FROM autorites WHERE forme_retenue=%s", f"BLOT3Vedette{self.graine}"))

    def test_analytique_par_genre(self):
        from routers.poldoc_router import _criteres_to_where
        self.assertIn("n.genre", _criteres_to_where({"genre": "Policier"}, "n")[0])
        self.assertIn("608", _criteres_to_where({"genre": "Policier"}, "e")[0])

    def test_autorite_provisoire_se_retrouve(self):
        self.cur.execute("INSERT INTO autorites (type_autorite, statut, forme_retenue) VALUES ('NP','provisoire',%s)", (f"BLOT3Prov{self.graine}",))
        self.addCleanup(lambda: self.cur.execute("DELETE FROM autorites WHERE forme_retenue LIKE 'BLOT3Prov%'"))
        q = f"BLOT3Prov{self.graine}"
        self.assertEqual(self._get("/api/autorites", params={"q": q, "statut": "actives"}).json()["total"], 1)
        self.assertEqual(len(self._get("/api/autorites/autocomplete", params={"q": q}).json()), 1)

    def test_autorites_par_lot(self):
        ids = []
        for i in range(2):
            self.cur.execute("INSERT INTO autorites (type_autorite, forme_retenue) VALUES ('NP',%s)", (f"BLOT3 Autorité {i}",))
            ids.append(self.cur.lastrowid)
        try:
            a = self._post("/api/catalogue/autorites/lot", json={"ids": ids, "action": "agence", "apercu": True})
            self.assertEqual(a["total"], 2)
            self._post("/api/catalogue/autorites/lot", json={"ids": ids, "action": "agence", "valeur": "BLOT3"})
            self.assertEqual(self._un("SELECT source_agence FROM autorites WHERE id=%s", ids[0])[0], "BLOT3")
            r = self._post("/api/catalogue/autorites/lot", json={"ids": ids, "action": "fusionner", "cible_id": ids[0]})
            self.assertEqual(r["modifiees"], 1)
            self.assertEqual(self._un("SELECT statut FROM autorites WHERE id=%s", ids[1])[0], "supprimee")
        finally:
            self.cur.execute("DELETE FROM autorites WHERE forme_retenue LIKE 'BLOT3%'")

    def test_multicritere_des_abonnes(self):
        g = self.graine
        naissance_10 = date.today().replace(year=date.today().year - 10) - timedelta(days=2)
        naissance_50 = date.today().replace(year=date.today().year - 50) - timedelta(days=2)
        for nom, prenom, ville, cp, ne, mail in (
                ("BLOT3 Abonné A", "Zélie", "Lussas", "07170", naissance_10, f"zelie{g}@example.invalid"),
                ("BLOT3 Abonné B", "Marc", "Aubenas", "07200", naissance_50, f"marc{g}@example.invalid")):
            self.cur.execute("INSERT INTO usagers (numero, nom, prenom, ville, code_postal, date_naissance, email, actif) "
                             "VALUES (%s,%s,%s,%s,%s,%s,%s,1)", (f"BLOT3-{prenom}{g}", nom, prenom, ville, cp, ne, mail))
        def noms(**p):
            return sorted(u["nom"] for u in self._get("/api/usagers", params={"nom": "BLOT3 Abonné", **p}).json()["items"])
        self.assertEqual(len(noms()), 2)
        # Chaque filtre agit : on le mesure un par un.
        self.assertEqual(noms(ville="Lussas"), ["BLOT3 Abonné A"])
        self.assertEqual(noms(code_postal="072"), ["BLOT3 Abonné B"])
        self.assertEqual(noms(age_max=17), ["BLOT3 Abonné A"])
        self.assertEqual(noms(age_min=18), ["BLOT3 Abonné B"])
        self.assertEqual(noms(prenom="Zél"), ["BLOT3 Abonné A"])
        self.assertEqual(noms(email=f"marc{g}"), ["BLOT3 Abonné B"])

    def test_phonetique_de_la_recherche_professionnelle(self):
        import search_sync
        from routers.search import get_facets_cfg
        search_sync.configure_index(get_facets_cfg(self.conn))
        idx = search_sync.get_index()
        doc_id = 900000000 + self.graine % 1000
        tache = idx.add_documents([{"id": doc_id, "titre": "BLOT3 Philosophie", "statut": "valide", "type_doc": "monographie",
                                    "_fulltext": "BLOT3 Philosophie", "_phonetique": cle_mot("Philosophie")}])
        try:
            search_sync.get_client().wait_for_task(tache.task_uid, timeout_in_ms=20000)
            r = self._get("/api/search", params={"q": "filosofie"}).json()
            trouve = next((h for h in r["hits"] if h["id"] == doc_id), None)
            self.assertIsNotNone(trouve, r)
            self.assertTrue(trouve["par_phonetique"])
            self.assertNotIn("_phonetique", trouve)
            self.cur.execute("UPDATE parametres_globaux SET valeur='0' WHERE cle='recherche_phonetique_active'")
            try:
                r = self._get("/api/search", params={"q": "filosofie"}).json()
                self.assertFalse(any(h["id"] == doc_id for h in r["hits"]))
            finally:
                self.cur.execute("UPDATE parametres_globaux SET valeur='1' WHERE cle='recherche_phonetique_active'")
        finally:
            idx.delete_document(doc_id)

    def test_traitement_recurrent(self):
        from routers.catalogue_outils_router import planifier_traitements_dus
        self.cur.execute("SELECT id FROM paniers LIMIT 0")
        self.cur.fetchall()
        n = self._notice("BLOT3 Récurrent")
        ex = self._exemplaire(n, f"BLOT3R{self.graine}")
        self.cur.execute("INSERT INTO paniers (nom, type_entite, user_id) VALUES ('BLOT3 panier','exemplaire',1)")
        pid = self.cur.lastrowid
        self.cur.execute("INSERT INTO panier_items (panier_id, item_id) VALUES (%s,%s)", (pid, ex))
        try:
            t = self._post("/api/traitements-recurrents", json={
                "panier_id": pid, "libelle": "BLOT3 Nettoyage", "action": "set_section", "params": {"valeur": "BLOT3S"},
                "frequence": "mensuelle", "prochaine_execution": "2020-01-01T00:00:00"})
            self.assertGreaterEqual(planifier_traitements_dus(self.conn), 1)
            prochaine = self._un("SELECT prochaine_execution FROM traitements_recurrents WHERE id=%s", t["id"])[0]
            self.assertGreater(prochaine.date(), date.today())
            self.assertEqual(self._un("SELECT COUNT(*) FROM batch_jobs WHERE panier_id=%s AND action='set_section'", pid)[0], 1)
            lignes = self._get("/api/traitements-recurrents").json()
            self.assertIn(t["id"], [l["id"] for l in lignes])
            self.assertEqual(self.client.delete(f"/api/traitements-recurrents/{t['id']}", headers=ENTETE).status_code, 200)
        finally:
            self.cur.execute("DELETE FROM batch_jobs WHERE panier_id=%s", (pid,))
            self.cur.execute("DELETE FROM traitements_recurrents WHERE panier_id=%s", (pid,))
            self.cur.execute("DELETE FROM panier_items WHERE panier_id=%s", (pid,))
            self.cur.execute("DELETE FROM paniers WHERE id=%s", (pid,))


class Periodiques(Base):
    def test_non_parution_depouillement_couverture_budget(self):
        r = self._post("/api/notices", json={"type_doc": "periodique", "statut": "valide", "zones": [
            {"code": "200", "ind1": "1", "ind2": " ", "position": 0, "sous_zones": [{"code": "a", "valeur": "BLOT3 Revue", "position": 0}]}]})
        notice = r["id"]
        self.cur.execute("SELECT id FROM periodiques_patterns ORDER BY id LIMIT 1")
        pattern = self.cur.fetchone()[0]
        self.cur.execute("SELECT id FROM periodiques_frequences WHERE unite='mois' AND nb_unites=1 LIMIT 1")
        ligne = self.cur.fetchone()
        frequence = ligne[0] if ligne else None
        abo = self._post("/api/periodiques", json={"notice_id": notice, "site_id": SITE, "pattern_id": pattern, "frequence_id": frequence,
                                                   "date_debut": "2031-01-01", "fournisseur": "BLOT3", "montant_annuel": 120.5})["id"]
        try:
            np = self._post(f"/api/periodiques/{abo}/non-parutions", json={"date_debut": "2031-07-01", "date_fin": "2031-08-31", "motif": "Été"})
            self._post(f"/api/periodiques/{abo}/generer", params={"nb": 11})
            self.cur.execute("SELECT date_prevue FROM periodiques_numeros WHERE abonnement_id=%s AND date_prevue IS NOT NULL ORDER BY sequence_no", (abo,))
            dates = [l[0] for l in self.cur.fetchall()]
            self.assertTrue(dates)
            if frequence:
                self.assertFalse([d for d in dates if date(2031, 7, 1) <= d <= date(2031, 8, 31)], dates)
                self.assertIn(date(2031, 9, 1), dates)
            self.assertEqual(len(self._get(f"/api/periodiques/{abo}/non-parutions").json()), 1)

            self.cur.execute("SELECT id, label FROM periodiques_numeros WHERE abonnement_id=%s ORDER BY sequence_no LIMIT 1", (abo,))
            numero, label = self.cur.fetchone()
            a = self._post(f"/api/periodiques/{abo}/numeros/{numero}/articles", json={
                "titre": "BLOT3 Article dépouillé", "auteur": "BLOT3 Plume", "pages": "12-14", "sujets": ["Médiation"]})
            liste = self._get(f"/api/periodiques/{abo}/numeros/{numero}/articles").json()
            self.assertEqual(liste[0]["titre"], "BLOT3 Article dépouillé")
            self.assertEqual(self._un("SELECT COUNT(*) FROM zones WHERE notice_id=%s AND code='461'", a["notice_id"])[0], 1)
            png = b"\x89PNG\r\n\x1a\n" + b"0" * 32
            c = self._post(f"/api/periodiques/{abo}/numeros/{numero}/couverture", files={"fichier": ("c.png", io.BytesIO(png))})
            self.assertEqual(self.client.get(c["couverture_url"]).content, png)
            # Un article importé qui cite le titre et le numéro se rattache.
            self.cur.execute("INSERT INTO notices (type_doc, statut) VALUES ('periodique','valide')")
            n2 = self.cur.lastrowid
            self.cur.execute("INSERT INTO zones (notice_id, code, ind1, ind2, position) VALUES (%s,'200',' ',' ',0)", (n2,))
            self.cur.execute("INSERT INTO sous_zones (zone_id, code, valeur, position) VALUES (%s,'a','BLOT3 Article importé',0)", (self.cur.lastrowid,))
            self.cur.execute("INSERT INTO zones (notice_id, code, ind1, ind2, position) VALUES (%s,'461',' ',' ',1)", (n2,))
            z = self.cur.lastrowid
            self.cur.execute("INSERT INTO sous_zones (zone_id, code, valeur, position) VALUES (%s,'t','BLOT3 Revue',0),(%s,'v',%s,1)", (z, z, label))
            self.assertEqual(self._post(f"/api/periodiques/{abo}/rattacher-articles")["rattaches"], 1)
            self.assertEqual(self.client.delete(f"/api/periodiques/{abo}/non-parutions/{np['id']}", headers=ENTETE).status_code, 200)
        finally:
            self.cur.execute("DELETE FROM periodiques_abonnements WHERE id=%s", (abo,))


class Malles(Base):
    def test_malle_reliee_a_ses_notices(self):
        self.cur.execute("SELECT id FROM materiel_categories WHERE nom='Malles thématiques'")
        categorie = self.cur.fetchone()[0]
        r = self._post("/api/notices", json={"type_doc": "monographie", "statut": "valide", "zones": [
            {"code": "200", "ind1": "1", "ind2": " ", "position": 0, "sous_zones": [{"code": "a", "valeur": "BLOT3 Contenu de malle", "position": 0}]}]})
        notice = r["id"]
        item = self._post("/api/materiel/items", json={"categorie_id": categorie, "nom": "BLOT3 Malle Océan", "site_id": SITE, "notice_id": notice})["id"]
        self._post(f"/api/materiel/items/{item}/contenus", json={"notice_id": notice, "quantite": 4})
        c = self._get(f"/api/materiel/items/{item}/contenus").json()
        self.assertEqual(c["contenus"][0]["titre"], "BLOT3 Contenu de malle")
        self.assertEqual(c["chapeau"]["notice_id"], notice)
        res = self._post("/api/materiel/reservations", json={"item_id": item, "date_debut": "2031-02-01", "date_fin": "2031-03-01",
                                                             "motif": "Animation", "site_destinataire_id": SITE})
        self.assertEqual(self._un("SELECT site_destinataire_id FROM materiel_reservations WHERE id=%s", res["id"])[0], SITE)
        self.cur.execute("DELETE FROM materiel_reservations WHERE id=%s", (res["id"],))
        self.assertEqual(self.client.delete(f"/api/materiel/items/{item}/contenus/{c['contenus'][0]['id']}", headers=ENTETE).status_code, 200)


class Collections(Base):
    def _ex(self, titre, code, statut="disponible"):
        r = self._post("/api/notices", json={"type_doc": "monographie", "statut": "valide", "zones": [
            {"code": "200", "ind1": "1", "ind2": " ", "position": 0, "sous_zones": [{"code": "a", "valeur": titre, "position": 0}]}]})
        self.cur.execute("INSERT INTO exemplaires (notice_id, code_barres, statut, pret_possible, reservable, site_id, section) "
                         "VALUES (%s,%s,%s,1,1,%s,'BLOT3S')", (r["id"], code, statut, SITE))
        return r["id"], self.cur.lastrowid

    def test_absence_de_recolement_levee_au_retour_et_au_rayon(self):
        g = self.graine
        _, ex1 = self._ex("BLOT3 Absent 1", f"BLOT3RA{g}")
        _, ex2 = self._ex("BLOT3 Absent 2", f"BLOT3RB{g}")
        camp = self._post("/api/recolement/campagnes", json={"libelle": "BLOT3 Absent 2031 site 1", "site_id": SITE, "statut_absent": "absent_recolement"})["id"]
        self.assertEqual(self._post(f"/api/recolement/campagnes/{camp}/absents", json={"exemplaire_ids": [ex1, ex2]})["absents"], 2)
        self.assertEqual(self._un("SELECT statut FROM exemplaires WHERE id=%s", ex1)[0], "absent_recolement")
        # Le filtre par bibliothèque de la liste agit.
        self.assertEqual(self._get("/api/recolement/liste", params={"site_id": 999999, "statuts": "absent_recolement"}).json()["total"], 0)
        self.assertGreaterEqual(self._get("/api/recolement/liste", params={"site_id": SITE, "statuts": "absent_recolement", "section": "BLOT3S"}).json()["total"], 2)
        # Retrouvé en rayon au récolement suivant.
        r = self._post("/api/recolement/rapport", json={"codes_scannes": [f"BLOT3RA{g}"], "filtres": {"site_id": SITE, "section": "BLOT3S", "statuts": ["disponible"]}})
        self.assertEqual(r["absences_levees"], 1)
        self.assertEqual(self._un("SELECT statut FROM exemplaires WHERE id=%s", ex1)[0], "disponible")
        # Rapporté au guichet.
        q = self._post("/api/circulation/retour", json={"code_barres": f"BLOT3RB{g}", "site_retour_id": SITE})
        self.assertTrue(q["absence_levee"])
        self.assertEqual(self._un("SELECT statut FROM exemplaires WHERE id=%s", ex2)[0], "disponible")
        d = self._get(f"/api/recolement/campagnes/{camp}").json()
        self.assertEqual({a["levee_par"] for a in d["absences"]}, {"recolement", "retour"})

    def test_recolement_numerique(self):
        g = self.graine
        _, ex = self._ex("BLOT3 Numérique", f"BLOT3N{g}")
        self.cur.execute("UPDATE exemplaires SET format_exemplaire='numerique', url_acces=NULL WHERE id=%s", (ex,))
        camp = self._post("/api/recolement/campagnes", json={"libelle": "BLOT3 Numérique", "site_id": SITE, "genre": "numerique"})["id"]
        r = self._post(f"/api/recolement/campagnes/{camp}/numerique", json={"section": "BLOT3S", "marquer_absents": True})
        self.assertEqual([x["exemplaire_id"] for x in r["sans_lien"]], [ex])
        self.assertEqual(r["absents_poses"], 1)

    def test_desherbage_intermediaire_invisible_du_public(self):
        g = self.graine
        notice, ex = self._ex("BLOT3 Désherbé", f"BLOT3H{g}")
        self.assertEqual(self.client.get(f"/api/public/catalogue/{notice}").status_code, 200)
        statuts = {s["code"]: s for s in self._get("/api/reseau/statuts-exemplaire", params={"famille": "statut"}).json()}
        self.assertTrue({"a_donner", "a_vendre", "a_pilonner", "desherbee"} <= set(statuts))
        self.assertFalse(statuts["a_vendre"]["visible_portail"])
        self.cur.execute("UPDATE exemplaires SET statut='a_vendre', motif_pilon='BLOT3 motif' WHERE id=%s", (ex,))
        self.assertEqual(self.client.get(f"/api/public/catalogue/{notice}").status_code, 404)
        # Le motif filtre la recherche d'exemplaires et sort à l'export.
        r = self._get("/api/exemplaires/search", params={"motif_pilon": "BLOT3 motif"}).json()
        self.assertEqual(r["total"], 1)
        self.assertEqual(self._get("/api/exemplaires/search", params={"motif_pilon": "BLOT3 autre"}).json()["total"], 0)

    def test_historique_par_type_de_document(self):
        from routers.catalogue_outils_router import photographier_mois
        g = self.graine
        notice, ex = self._ex("BLOT3 Type", f"BLOT3Y{g}")
        section = f"BLOT3Y{g % 1000}"
        self.cur.execute("UPDATE exemplaires SET date_acquisition=CURDATE(), section=%s WHERE id=%s", (section, ex))
        auj = date.today()
        photographier_mois(self.conn, auj.year, auj.month)
        self.cur.execute("SELECT type_doc FROM notices WHERE id=%s", (notice,))
        type_doc = self.cur.fetchone()[0]
        lignes = self._get("/api/stats-historique", params={"section": section, "type_doc": type_doc}).json()["lignes"]
        self.assertEqual({l["annee"]: l["acquisitions"] for l in lignes}.get(auj.year), 1)
        lignes = self._get("/api/stats-historique", params={"section": section, "type_doc": "banc_type_absent"}).json()["lignes"]
        self.assertEqual(lignes, [])
        self.cur.execute("DELETE FROM stats_historique_type WHERE section=%s", (section,))
        self.cur.execute("DELETE FROM stats_historique_mensuel WHERE section=%s", (section,))

    def test_historique_independant_des_suppressions(self):
        from routers.catalogue_outils_router import photographier_mois
        g = self.graine
        notice, ex = self._ex("BLOT3 Histoire", f"BLOT3I{g}")
        self.cur.execute("UPDATE exemplaires SET date_acquisition=CURDATE(), section=%s WHERE id=%s", (f"BLOT3H{g % 1000}", ex))
        auj = date.today()
        section = f"BLOT3H{g % 1000}"
        try:
            photographier_mois(self.conn, auj.year, auj.month)
            lire = lambda: {l["annee"]: l for l in self._get("/api/stats-historique", params={"section": section}).json()["lignes"]}
            self.assertEqual(lire()[auj.year]["acquisitions"], 1)
            self.cur.execute("DELETE FROM exemplaires WHERE id=%s", (ex,))
            photographier_mois(self.conn, auj.year, auj.month)
            self.assertEqual(lire()[auj.year]["acquisitions"], 1, "La suppression ne réécrit pas l'histoire")
        finally:
            self.cur.execute("DELETE FROM stats_historique_mensuel WHERE section=%s", (section,))


class Perimetre(Base):
    def test_agent_limite_hors_de_ses_bibliotheques(self):
        self.cur.execute("SELECT id FROM sites WHERE id<>%s ORDER BY id LIMIT 1", (SITE,))
        ligne = self.cur.fetchone()
        if not ligne:
            self.cur.execute("INSERT INTO sites (code, nom) VALUES ('BLOT3','BLOT3 Autre site')")
            ligne = (self.cur.lastrowid,)
        autre = ligne[0]
        self.cur.execute("INSERT INTO utilisateurs (login, email, nom, prenom, password_hash, role, sites_access) VALUES (%s,%s,'BLOT3','Agent','x','user',%s)",
                         (f"blot3{self.graine}", f"blot3{self.graine}@example.invalid", json.dumps([autre])))
        uid = self.cur.lastrowid
        agent = {"Authorization": "Bearer " + create_token({"sub": str(uid), "login": "blot3", "role": "user", "permissions": {}})}
        try:
            depot = self._post("/api/depots", json={"nom": "BLOT3 Dépôt site 1", "site_id": SITE})["id"]
            camp = self._post("/api/recolement/campagnes", json={"libelle": "BLOT3 Campagne site 1", "site_id": SITE})["id"]
            for methode, url, corps in (("POST", f"/api/depots/{depot}/retour", {"codes_barres": ["x"]}),
                                        ("POST", f"/api/recolement/campagnes/{camp}/absents", {"exemplaire_ids": []})):
                r = self.client.request(methode, url, headers=agent, json=corps)
                self.assertEqual(r.status_code, 403, url)
            self.assertNotIn(depot, [d["id"] for d in self.client.get("/api/depots", headers=agent).json()])
            r = self.client.post("/api/depots", headers=agent, json={"nom": "BLOT3 Hors périmètre", "site_id": SITE})
            self.assertEqual(r.status_code, 403, r.text)
        finally:
            self.cur.execute("DELETE FROM utilisateurs WHERE id=%s", (uid,))


class ImportPerimetre(Base):
    """L'import n'est ouvert ni à l'anonyme ni hors des bibliothèques de l'agent."""

    def _agent(self, sites):
        self.cur.execute("INSERT INTO utilisateurs (login, email, nom, prenom, password_hash, role, sites_access) "
                         "VALUES (%s,%s,'BLOT3','Agent','x','user',%s)",
                         (f"blot3i{self.graine}", f"blot3i{self.graine}@example.invalid", json.dumps(sites)))
        uid = self.cur.lastrowid
        self.addCleanup(lambda: self.cur.execute("DELETE FROM utilisateurs WHERE id=%s", (uid,)))
        return {"Authorization": "Bearer " + create_token(
            {"sub": str(uid), "login": "blot3i", "role": "user", "permissions": {"catalogage": True}})}

    def _autre_site(self):
        self.cur.execute("SELECT id FROM sites WHERE id<>%s ORDER BY id LIMIT 1", (SITE,))
        ligne = self.cur.fetchone()
        if ligne:
            return ligne[0]
        self.cur.execute("INSERT INTO sites (code, nom) VALUES ('BLOT3I','BLOT3 Autre site')")
        return self.cur.lastrowid

    def _session(self, entete, profil=None, g=0):
        donnees = {"profil_id": str(profil)} if profil else {"format": "unimarc"}
        fichier = _notice_unimarc(f"BLOT3 Hors site {g}", "BLOT3 H", _isbn13((self.graine + 70 + g) % 10**9),
                                  [{"f": f"BLOT3H{g}{self.graine}", "k": "C"}])
        r = self.client.post("/api/import/upload", headers=entete, files={"file": ("BLOT3.mrc", io.BytesIO(fichier))}, data=donnees)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["session_id"]

    def test_anonyme_refuse(self):
        fichier = {"file": ("BLOT3.mrc", io.BytesIO(_notice_unimarc("BLOT3 Anonyme", "X", "9780000000002")))}
        self.assertEqual(self.client.post("/api/import/upload", files=fichier, data={"format": "unimarc"}).status_code, 401)
        self.assertEqual(self.client.post("/api/import/confirm/inconnue", json={}).status_code, 401)
        self.assertEqual(self.client.post("/api/import/profils/1/recuperer", params={"isbn": "1"}).status_code, 401)
        self.assertEqual(self.client.get("/api/import/preview-match/inconnue").status_code, 401)

    def test_sans_droit_de_catalogage_refuse(self):
        sans = {"Authorization": "Bearer " + create_token({"sub": "1", "login": "blot3s", "role": "user", "permissions": {}})}
        fichier = {"file": ("BLOT3.mrc", io.BytesIO(_notice_unimarc("BLOT3 Sans droit", "X", "9780000000002")))}
        self.assertEqual(self.client.post("/api/import/upload", headers=sans, files=fichier, data={"format": "unimarc"}).status_code, 403)

    def test_agent_du_site_a_refuse_sur_le_site_b(self):
        autre = self._autre_site()
        agent = self._agent([autre])  # l'agent relève de l'autre site, SITE lui est étranger
        g = self.graine % 10000
        # Sans profil ni création d'exemplaires
        s = self._session(agent, g=1)
        r = self.client.post(f"/api/import/confirm/{s}", headers=agent, json={"site_id": SITE})
        self.assertEqual(r.status_code, 403, r.text)
        # Avec création d'exemplaires
        pe = self._post("/api/import/profils", json={"code": f"blot3_pe{g}", "nom": "BLOT3 Ex", "creer_exemplaires": True,
                                                     "correspondance_995": {"f": "code_barres", "k": "cote"}})["id"]
        s = self._session(agent, pe, g=2)
        r = self.client.post(f"/api/import/confirm/{s}", headers=agent, json={"site_id": SITE})
        self.assertEqual(r.status_code, 403, r.text)
        self.assertIsNone(self._un("SELECT id FROM exemplaires WHERE code_barres=%s", f"BLOT3H2{self.graine}"))
        # Bibliothèque portée par le profil et non par le corps : la route contrôle aussi.
        pd = self._post("/api/import/profils", json={"code": f"blot3_pd{g}", "nom": "BLOT3 Dépôt", "est_depot": True, "site_id": SITE,
                                                     "creer_exemplaires": True, "correspondance_995": {"f": "code_barres"}})["id"]
        s = self._session(agent, pd, g=3)
        r = self.client.post(f"/api/import/confirm/{s}", headers=agent, json={"depot_nom": "BLOT3 Hors site"})
        self.assertEqual(r.status_code, 403, r.text)
        self.assertIsNone(self._un("SELECT id FROM depots_externes WHERE nom='BLOT3 Hors site'"))
        # Un exemplaire dont la 995 nomme un site étranger ne se crée pas sur le site de l'agent.
        pv = self._post("/api/import/profils", json={"code": f"blot3_pv{g}", "nom": "BLOT3 Site lu", "creer_exemplaires": True,
                                                     "correspondance_995": {"f": "code_barres", "b": "site_code"}})["id"]
        fichier = _notice_unimarc("BLOT3 Hors site 4", "BLOT3 H", _isbn13((self.graine + 74) % 10**9),
                                  [{"f": f"BLOT3H4{self.graine}", "b": str(SITE)}])
        u = self.client.post("/api/import/upload", headers=agent, files={"file": ("BLOT3.mrc", io.BytesIO(fichier))}, data={"profil_id": str(pv)}).json()
        r = self.client.post(f"/api/import/confirm/{u['session_id']}", headers=agent, json={"site_id": autre})
        self.assertEqual((r.status_code, r.json()["exemplaires"]), (200, 0), r.text)
        lignes = self._get(f"/api/import/rapports/{r.json()['rapport_id']}").json()["lignes"]
        self.assertIn("périmètre", lignes[0]["motif"])
        # Sur son propre site, l'agent importe.
        s = self._session(agent, pe, g=5)
        r = self.client.post(f"/api/import/confirm/{s}", headers=agent, json={"site_id": autre})
        self.assertEqual((r.status_code, r.json()["exemplaires"]), (200, 1), r.text)

    def test_session_dun_autre_agent_introuvable(self):
        s = self._session(ENTETE, g=6)
        autre = {"Authorization": "Bearer " + create_token({"sub": "2", "login": "blot3a", "role": "user", "permissions": {"catalogage": True}})}
        self.assertEqual(self.client.post(f"/api/import/confirm/{s}", headers=autre, json={}).status_code, 404)
        self.assertEqual(self.client.get(f"/api/import/preview-match/{s}", headers=autre).status_code, 404)


if __name__ == "__main__":
    unittest.main()
