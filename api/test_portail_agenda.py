"""Agenda du portail : inscription sans fuite de données, champs obligatoires, date d'ouverture,
filtres, fiche, calendrier, commentaires modérés, connecteur APIDAE.

Le banc préfixe ses lignes BANCAGENDA et les retire.
Usage : python -m unittest test_portail_agenda
"""
import json
import unittest
from datetime import timedelta
from unittest.mock import MagicMock, patch

import bcrypt
from fastapi.testclient import TestClient

from auth import create_token
from db import pool
from main import app
from routers.opac import _create_patron_token
from services import rate_limit
from services.heure_locale import maintenant

ADMIN = {"Authorization": "Bearer " + create_token({"sub": "1", "login": "bancagenda", "role": "admin_general", "permissions": {}})}
AGENT = {"Authorization": "Bearer " + create_token({"sub": "1", "login": "bancagenda", "role": "user", "permissions": {"action_culturelle": True}})}
SANS_DROIT = {"Authorization": "Bearer " + create_token({"sub": "1", "login": "bancagenda", "role": "user", "permissions": {"catalogage": True}})}
E = "/api/action-culturelle/evenements"
P = "/api/public/agenda"
COURRIEL_LECTEUR = "lecteur.bancagenda@exemple.invalid"
TELEPHONE_LECTEUR = "0600000001"
NOM_LECTEUR = "Bancagendanom"
CODE = "code-secret-banc"


class Agenda(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.conn = pool.get_connection()
        cls.conn._cnx.autocommit = True
        cur = cls.conn.cursor()
        cur.execute("SELECT cle, valeur FROM parametres_globaux WHERE cle LIKE 'apidae\\_%' OR cle='agenda_champs_obligatoires'")
        cls.reglages = dict(cur.fetchall())
        cls.numero = f"BANCAG{id(cls) % 100000}"
        cur.execute("INSERT INTO usagers (numero, nom, prenom, email, telephone, actif, sip2_pin) VALUES (%s,%s,'Prenombanc',%s,%s,1,%s)",
                    (cls.numero, NOM_LECTEUR, COURRIEL_LECTEUR, TELEPHONE_LECTEUR, bcrypt.hashpw(CODE.encode(), bcrypt.gensalt(4)).decode()))
        cls.usager = cur.lastrowid
        cls.jeton = {"Authorization": "Bearer " + _create_patron_token(cls.usager, cls.numero, NOM_LECTEUR, "Prenombanc")}

    @classmethod
    def tearDownClass(cls):
        cur = cls.conn.cursor()
        for cle, valeur in cls.reglages.items():
            cur.execute("UPDATE parametres_globaux SET valeur=%s WHERE cle=%s", (valeur, cle))
        cur.execute("DELETE FROM ac_evenements WHERE titre LIKE 'BANCAGENDA%'")
        cur.execute("DELETE FROM ac_referentiels WHERE code LIKE 'bancagenda%'")
        cur.execute("DELETE FROM usagers WHERE id=%s", (cls.usager,))
        cls.conn.close()

    def setUp(self):
        rate_limit._buckets.clear()

    def _evenement(self, **champs):
        debut = maintenant(self.conn) + timedelta(days=5)
        corps = {"titre": "BANCAGENDA essai", "date_debut": debut.isoformat(), "date_fin": (debut + timedelta(minutes=90)).isoformat(),
                 "lieu": "Salle banc", "statut": "publie", "publier_site": True, "champs_obligatoires": "nom", **champs}
        reponse = self.client.post(E, headers=ADMIN, json=corps)
        self.assertEqual(reponse.status_code, 201, reponse.text)
        return reponse.json()["id"]

    def _inscriptions(self, eid):
        cur = self.conn.cursor(dictionary=True)
        cur.execute("SELECT * FROM ac_inscriptions WHERE evenement_id=%s ORDER BY id", (eid,))
        lignes = cur.fetchall()
        cur.close()
        return lignes

    def _inscrire(self, eid, entetes=None, **corps):
        return self.client.post(f"{P}/{eid}/inscription", headers=entetes or {}, json=corps)

    # ── Le relevé de sécurité : un numéro seul ne livre rien ─────────────────

    def test_01_numero_seul_ne_rattache_ni_ne_revele_rien(self):
        eid = self._evenement(champs_obligatoires="nom,email,telephone")
        with patch("services.notification_service.send_email") as courriel:
            connu = self._inscrire(eid, numero_carte=self.numero, nom="Declare", telephone="0611111111")
            inconnu = self._inscrire(eid, numero_carte="BANCAG-INCONNU", nom="Declare", telephone="0611111111")
        self.assertEqual(connu.status_code, 201, connu.text)
        self.assertEqual(inconnu.status_code, connu.status_code)
        self.assertEqual(connu.json(), inconnu.json(), "la réponse trahit l'existence de la carte")
        self.assertEqual(connu.json(), {"statut": "inscrit"})
        for fuite in (NOM_LECTEUR, "Prenombanc", COURRIEL_LECTEUR, TELEPHONE_LECTEUR):
            self.assertNotIn(fuite, connu.text)
        courriel.assert_not_called()

        ligne = self._inscriptions(eid)[0]
        self.assertIsNone(ligne["usager_id"], "un numéro sans code a rattaché le compte")
        self.assertEqual(ligne["carte_a_verifier"], 1)
        self.assertEqual(ligne["numero_carte"], self.numero)
        self.assertEqual((ligne["nom"], ligne["prenom"], ligne["email"], ligne["telephone"]),
                         ("Declare", "", "", "0611111111"), "des données du compte ont été reprises")

    def test_02_numero_seul_le_champ_vide_n_est_pas_comble_par_le_compte(self):
        eid = self._evenement(champs_obligatoires="nom,telephone")
        connu = self._inscrire(eid, numero_carte=self.numero)
        inconnu = self._inscrire(eid, numero_carte="BANCAG-INCONNU")
        self.assertEqual(connu.status_code, 400)
        self.assertEqual(connu.json(), inconnu.json(), "le message d'erreur trahit l'existence de la carte")
        self.assertEqual(self._inscriptions(eid), [])

    def test_03_numero_seul_courriel_saisi_seul_destinataire(self):
        eid = self._evenement()
        with patch("services.notification_service.send_email") as courriel:
            self._inscrire(eid, numero_carte=self.numero, nom="Declare", email="saisi.bancagenda@exemple.invalid")
        courriel.assert_called_once()
        self.assertEqual(courriel.call_args[0][0], "saisi.bancagenda@exemple.invalid")
        self.assertNotIn(NOM_LECTEUR, str(courriel.call_args))

    def test_04_doublon_sans_identite_ne_se_signale_pas(self):
        eid = self._evenement()
        with patch("services.notification_service.send_email") as courriel:
            premier = self._inscrire(eid, nom="A", email="dup.bancagenda@exemple.invalid")
            second = self._inscrire(eid, nom="B", email="dup.bancagenda@exemple.invalid")
        self.assertEqual((second.status_code, second.json()), (premier.status_code, premier.json()))
        self.assertEqual(len(self._inscriptions(eid)), 1)
        self.assertEqual(courriel.call_count, 1, "une demande répétée ne doit pas multiplier les courriels")
        numero_un = self._inscrire(eid, numero_carte=self.numero, nom="C")
        numero_deux = self._inscrire(eid, numero_carte=self.numero, nom="D")
        self.assertEqual(numero_un.json(), numero_deux.json())
        self.assertEqual(len(self._inscriptions(eid)), 2)

    def test_05_carte_et_code_rattachent(self):
        eid = self._evenement(champs_obligatoires="nom,email")
        with patch("services.notification_service.send_email") as courriel:
            faux = self._inscrire(eid, numero_carte=self.numero, code="mauvais")
            inconnu = self._inscrire(eid, numero_carte="BANCAG-INCONNU", code="mauvais")
            self.assertEqual(faux.status_code, 400)
            self.assertEqual(faux.json(), inconnu.json(), "code faux et carte inconnue se distinguent")
            self.assertEqual(self._inscriptions(eid), [])
            courriel.assert_not_called()
            bon = self._inscrire(eid, numero_carte=self.numero, code=CODE)
        self.assertEqual(bon.status_code, 201, bon.text)
        self.assertEqual(bon.json(), {"statut": "inscrit"})
        self.assertNotIn(COURRIEL_LECTEUR, bon.text)
        ligne = self._inscriptions(eid)[0]
        self.assertEqual((ligne["usager_id"], ligne["carte_a_verifier"], ligne["email"]), (self.usager, 0, COURRIEL_LECTEUR))
        self.assertNotIn(CODE, json.dumps(ligne, default=str))
        courriel.assert_called_once()
        self.assertEqual(self._inscrire(eid, numero_carte=self.numero, code=CODE).status_code, 400, "déjà inscrit")

    def test_06_les_essais_de_code_sont_bornes_par_carte(self):
        eid = self._evenement()
        for rang in range(5):
            self.assertEqual(self.client.post(f"{P}/{eid}/inscription", headers={"X-Forwarded-For": f"10.9.0.{rang}"},
                                              json={"numero_carte": self.numero, "code": "faux"}).status_code, 400)
        # Changer d'adresse ne donne pas d'essai de plus, même avec le bon code.
        bloque = self.client.post(f"{P}/{eid}/inscription", headers={"X-Forwarded-For": "10.9.0.200"},
                                  json={"numero_carte": self.numero, "code": CODE})
        self.assertEqual(bloque.status_code, 429)

    def test_07_jeton_de_lecteur_rattache(self):
        eid = self._evenement(champs_obligatoires="nom,email")
        reponse = self._inscrire(eid, self.jeton)
        self.assertEqual(reponse.status_code, 201, reponse.text)
        ligne = self._inscriptions(eid)[0]
        self.assertEqual((ligne["usager_id"], ligne["email"], ligne["carte_a_verifier"]), (self.usager, COURRIEL_LECTEUR, 0))

    def test_08_route_publique_limitee(self):
        eid = self._evenement()
        codes = [self._inscrire(eid, numero_carte=f"BANCAG-{n}", nom="x").status_code for n in range(11)]
        self.assertEqual(codes[:10], [201] * 10)
        self.assertEqual(codes[10], 429)

    def test_09_ancienne_route_soumise_aux_memes_regles(self):
        eid = self._evenement()
        adresse = f"{E}/{eid}/inscriptions"
        anonyme = self.client.post(adresse, json={"usager_id": self.usager, "numero_carte": self.numero, "nom": "Declare"})
        self.assertEqual(anonyme.status_code, 201, anonyme.text)
        self.assertEqual(anonyme.json(), {"statut": "inscrit"})
        ligne = self._inscriptions(eid)[0]
        self.assertIsNone(ligne["usager_id"], "un visiteur a désigné un lecteur par son identifiant")
        self.assertEqual(ligne["email"], "")
        codes = [self.client.post(adresse, json={"numero_carte": f"BANCAG-L{n}", "nom": "x"}).status_code for n in range(11)]
        self.assertEqual(codes[-1], 429)
        rate_limit._buckets.clear()
        agent = self.client.post(adresse, headers=AGENT, json={"usager_id": self.usager})
        self.assertEqual(agent.status_code, 201, agent.text)
        self.assertEqual(self._inscriptions(eid)[-1]["usager_id"], self.usager)

    def test_10_la_bibliotheque_verifie_le_numero_declare(self):
        eid = self._evenement()
        self._inscrire(eid, numero_carte=self.numero, nom="Declare")
        self._inscrire(eid, numero_carte="BANCAG-INCONNU", nom="Declare")
        connu, inconnu = self._inscriptions(eid)
        fiche = self.client.get(f"{E}/{eid}", headers=AGENT).json()
        self.assertEqual({i["carte_a_verifier"] for i in fiche["inscriptions"]}, {1})
        self.assertEqual(self.client.post(f"/api/action-culturelle/inscriptions/{connu['id']}/rattacher").status_code, 401)
        self.assertEqual(self.client.post(f"/api/action-culturelle/inscriptions/{connu['id']}/rattacher", headers=SANS_DROIT).status_code, 403)
        self.assertEqual(self.client.post(f"/api/action-culturelle/inscriptions/{inconnu['id']}/rattacher", headers=AGENT).status_code, 400)
        self.assertEqual(self.client.post(f"/api/action-culturelle/inscriptions/{connu['id']}/rattacher", headers=AGENT).status_code, 200)
        ligne = self._inscriptions(eid)[0]
        self.assertEqual((ligne["usager_id"], ligne["carte_a_verifier"]), (self.usager, 0))

    # ── Le reste du parcours ─────────────────────────────────────────────────

    def test_20_champs_obligatoires_reglables(self):
        eid = self._evenement(champs_obligatoires="nom,prenom,tranche_age,telephone")
        refus = self._inscrire(eid, email="a.bancagenda@exemple.invalid", nom="N")
        self.assertEqual(refus.status_code, 400)
        self.assertIn("Prénom", refus.json()["detail"])
        self.assertIn("Téléphone", refus.json()["detail"])
        accord = self._inscrire(eid, email="a.bancagenda@exemple.invalid", nom="N", prenom="P", tranche_age="18_64", telephone="06")
        self.assertEqual(accord.status_code, 201, accord.text)
        self.assertEqual(self._inscrire(eid, nom="N", prenom="P", tranche_age="18_64", telephone="06").status_code, 400, "ni carte ni courriel")
        self.assertEqual(self._inscrire(eid, email="pas-une-adresse", nom="N", prenom="P", tranche_age="x", telephone="06").status_code, 400)

    def test_21_date_d_ouverture_independante(self):
        instant = maintenant(self.conn)
        plus_tard = self._evenement(date_ouverture_inscriptions=(instant + timedelta(hours=2)).isoformat())
        refus = self._inscrire(plus_tard, email="b.bancagenda@exemple.invalid", nom="N")
        self.assertEqual(refus.status_code, 400)
        self.assertIn("ouvriront", refus.json()["detail"])
        fiche = self.client.get(f"{P}/{plus_tard}").json()
        self.assertFalse(fiche["inscription"]["ouverte"])
        self.assertEqual(fiche["titre"], "BANCAGENDA essai", "l'événement reste en ligne avant l'ouverture")
        ouvert = self._evenement(date_ouverture_inscriptions=(instant - timedelta(hours=2)).isoformat())
        self.assertEqual(self._inscrire(ouvert, email="b.bancagenda@exemple.invalid", nom="N").status_code, 201)
        clos = self._evenement(date_cloture_inscriptions=(instant - timedelta(hours=1)).isoformat())
        self.assertEqual(self._inscrire(clos, email="b.bancagenda@exemple.invalid", nom="N").status_code, 400)
        sans = self._evenement(inscription_active=False)
        self.assertEqual(self._inscrire(sans, email="b.bancagenda@exemple.invalid", nom="N").status_code, 400)

    def test_22_jauge_et_liste_d_attente(self):
        eid = self._evenement(capacite=1)
        self.assertEqual(self._inscrire(eid, email="c1.bancagenda@exemple.invalid", nom="N").json()["statut"], "inscrit")
        self.assertEqual(self._inscrire(eid, email="c2.bancagenda@exemple.invalid", nom="N").json()["statut"], "liste_attente")
        self.assertEqual(self.client.get(f"{P}/{eid}").json()["places_restantes"], 0)

    def test_23_chaque_filtre_change_le_resultat(self):
        instant = maintenant(self.conn)
        jour = instant + timedelta(days=40)
        code = "bancagenda_type"
        self.assertEqual(self.client.post("/api/action-culturelle/referentiels/categorie", headers=AGENT,
                                          json={"code": code, "libelle": "Type banc"}).status_code, 201)
        a = self._evenement(titre="BANCAGENDA a", categorie=code, public_cible="enfants", lieu="Lieu banc A", date_debut=jour.isoformat(),
                            date_fin=(jour + timedelta(minutes=30)).isoformat())
        b = self._evenement(titre="BANCAGENDA b", categorie="atelier", public_cible="adultes", lieu="Lieu banc B",
                            date_debut=(jour + timedelta(days=1)).isoformat(), date_fin=(jour + timedelta(days=1, hours=5)).isoformat())
        def ids(**params):
            reponse = self.client.get("/api/public/agenda", params={"size": 60, **params})
            self.assertEqual(reponse.status_code, 200, reponse.text)
            return {e["id"] for e in reponse.json()["events"]} & {a, b}
        self.assertEqual(ids(), {a, b})
        self.assertEqual(ids(categorie=code), {a})
        self.assertEqual(ids(public_cible="adultes"), {b})
        self.assertEqual(ids(lieu="Lieu banc A"), {a})
        self.assertEqual(ids(date_jour=jour.date().isoformat()), {a})
        self.assertEqual(ids(duree_max=60), {a})
        filtres = self.client.get(f"{P}/filtres").json()
        self.assertIn(code, [c["code"] for c in filtres["categories"]])
        self.assertIn("Lieu banc A", filtres["lieux"])
        self.assertTrue(filtres["durees"])

    def test_24_fiche_calendrier_et_brouillon(self):
        eid = self._evenement(titre="BANCAGENDA ; fiche, avec virgule")
        fiche = self.client.get(f"{P}/{eid}").json()
        self.assertEqual(fiche["url"], f"/agenda/{eid}")
        self.assertEqual(fiche["duree_minutes"], 90)
        self.assertNotIn("inscriptions", fiche)
        ics = self.client.get(f"{P}/{eid}/calendrier.ics")
        self.assertEqual(ics.status_code, 200)
        self.assertIn("text/calendar", ics.headers["content-type"])
        self.assertIn("SUMMARY:BANCAGENDA \; fiche\\, avec virgule", ics.text)
        self.assertIn("BEGIN:VEVENT", ics.text)
        brouillon = self._evenement(statut="brouillon")
        self.assertEqual(self.client.get(f"{P}/{brouillon}").status_code, 404)
        self.assertEqual(self.client.get(f"{P}/{brouillon}/calendrier.ics").status_code, 404)

    def test_25_droits_sur_la_gestion(self):
        self.assertEqual(self.client.post(E, headers=SANS_DROIT, json={"titre": "BANCAGENDA non", "date_debut": "2030-01-01"}).status_code, 403)
        eid = self._evenement()
        self.assertEqual(self.client.get(f"{E}/{eid}", headers=SANS_DROIT).status_code, 403, "les inscrits sont des données personnelles")
        self.assertEqual(self.client.delete(f"{E}/{eid}", headers=SANS_DROIT).status_code, 403)

    def test_26_commentaires_moderes(self):
        eid = self._evenement()
        self.assertEqual(self.client.post(f"{P}/{eid}/commentaires", json={"texte": "x"}).status_code, 401)
        cree = self.client.post(f"{P}/{eid}/commentaires", headers=self.jeton, json={"texte": "BANCAGENDA très bien"})
        self.assertEqual(cree.status_code, 201, cree.text)
        self.assertEqual(self.client.get(f"{P}/{eid}").json()["commentaires"], [], "paru avant modération")
        attente = self.client.get("/api/action-culturelle/commentaires", headers=AGENT).json()
        cible = next(c for c in attente if c["evenement_id"] == eid)
        self.assertEqual(self.client.patch(f"/api/action-culturelle/commentaires/{cible['id']}", headers=SANS_DROIT, params={"statut": "publie"}).status_code, 403)
        self.assertEqual(self.client.patch(f"/api/action-culturelle/commentaires/{cible['id']}", headers=AGENT, params={"statut": "publie"}).status_code, 200)
        lus = self.client.get(f"{P}/{eid}").json()["commentaires"]
        self.assertEqual(lus[0]["texte"], "BANCAGENDA très bien")
        self.assertNotIn(NOM_LECTEUR, json.dumps(lus))
        ferme = self._evenement(commentaires_actifs=False)
        self.assertEqual(self.client.post(f"{P}/{ferme}/commentaires", headers=self.jeton, json={"texte": "x"}).status_code, 403)

    def test_27_apidae_connecteur_configurable(self):
        cur = self.conn.cursor()
        reglages = "/api/admin/portail/reglages"
        self.client.put(reglages, headers=ADMIN, json={"apidae_url_recherche": "", "apidae_projet_id": "", "apidae_cle_api": "", "apidae_url_ecriture": "", "apidae_jeton_ecriture": ""})
        self.assertEqual(self.client.post("/api/action-culturelle/apidae/importer", headers=AGENT).status_code, 400, "sans réglage, rien n'est appelé")
        self.assertEqual(self.client.post("/api/action-culturelle/apidae/exporter", headers=AGENT).status_code, 400)
        self.client.put(reglages, headers=ADMIN, json={
            "apidae_url_recherche": "https://apidae.exemple.invalid/recherche", "apidae_projet_id": "12",
            "apidae_cle_api": "BANCAGENDA-cle", "apidae_selection_id": "34",
            "apidae_url_ecriture": "https://apidae.exemple.invalid/depot", "apidae_jeton_ecriture": "BANCAGENDA-jeton"})
        cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='apidae_cle_api'")
        self.assertNotIn("BANCAGENDA-cle", cur.fetchone()[0])
        objet = {"id": 987654, "nom": {"libelleFr": "BANCAGENDA manifestation"},
                 "presentation": {"descriptifCourt": {"libelleFr": "Résumé"}},
                 "ouverture": {"periodesOuvertures": [{"dateDebut": "2031-03-02", "dateFin": "2031-03-03", "horaireOuverture": "10:00:00"}]},
                 "localisation": {"adresse": {"commune": {"nom": "Commune banc"}}},
                 "illustrations": [{"traductionFichiers": [{"url": "https://apidae.exemple.invalid/i.jpg"}]}]}
        ip_publique = patch("services.sortie_http.socket.getaddrinfo", return_value=[(2, 1, 6, "", ("93.184.216.34", 443))])
        ip_publique.start()
        lecture = MagicMock(status_code=200)
        lecture.json.return_value = {"objetsTouristiques": [objet, {"id": 1, "nom": {"libelleFr": "BANCAGENDA sans date"}}]}
        with patch("services.apidae.httpx.get", return_value=lecture) as appel:
            premier = self.client.post("/api/action-culturelle/apidae/importer", headers=AGENT)
            second = self.client.post("/api/action-culturelle/apidae/importer", headers=AGENT)
        self.assertEqual(premier.json(), {"lus": 2, "crees": 1, "mis_a_jour": 0, "ignores": 1}, premier.text)
        self.assertEqual(second.json()["mis_a_jour"], 1)
        requete = json.loads(appel.call_args.kwargs["params"]["query"])
        self.assertEqual((requete["apiKey"], requete["projetId"], requete["selectionIds"]), ("BANCAGENDA-cle", "12", ["34"]))
        cur.execute("SELECT statut, publier_site, lieu, date_debut FROM ac_evenements WHERE apidae_id='987654'")
        statut, publier, lieu, debut = cur.fetchone()
        self.assertEqual((statut, publier, lieu), ("brouillon", 0, "Commune banc"), "un import reste à relire")
        self.assertEqual(debut.isoformat(), "2031-03-02T10:00:00")

        eid = self._evenement(titre="BANCAGENDA export")
        fichier = self.client.get("/api/action-culturelle/apidae/export.json", headers=AGENT).json()
        noms = [o["nom"]["libelleFr"] for o in fichier]
        self.assertIn("BANCAGENDA export", noms)
        self.assertNotIn("BANCAGENDA manifestation", noms, "ce qui vient d'APIDAE n'y retourne pas")
        depot = MagicMock(status_code=200)
        with patch("services.apidae.httpx.post", return_value=depot) as appel:
            sortie = self.client.post("/api/action-culturelle/apidae/exporter", headers=AGENT)
        self.assertEqual(sortie.status_code, 200, sortie.text)
        self.assertEqual(appel.call_args.kwargs["headers"]["Authorization"], "Bearer BANCAGENDA-jeton")
        self.assertGreater(eid, 0)
        panne = MagicMock(status_code=500)
        with patch("services.apidae.httpx.get", return_value=panne):
            self.assertEqual(self.client.post("/api/action-culturelle/apidae/essai", headers=AGENT).status_code, 502)
        cur.execute("DELETE FROM ac_evenements WHERE apidae_id='987654'")
        ip_publique.stop()
        self.client.put(reglages, headers=ADMIN, json={"apidae_url_recherche": "https://127.0.0.1/recherche", "apidae_url_ecriture": "http://apidae.exemple.invalid/depot"})
        with patch("services.apidae.httpx.get") as appel, patch("services.apidae.httpx.post") as depot_refuse:
            self.assertEqual(self.client.post("/api/action-culturelle/apidae/essai", headers=AGENT).status_code, 400)
            self.assertEqual(self.client.post("/api/action-culturelle/apidae/exporter", headers=AGENT).status_code, 400)
        appel.assert_not_called()
        depot_refuse.assert_not_called()


if __name__ == "__main__":
    unittest.main()
