"""Reprise et fusion multi-bases, jouées par l'API de la console sur la base de l'instance de banc.

Les paquets sortent des vrais connecteurs du dépôt quadri-migration (variable
QUADRI_MIGRATION_DIR, par défaut /quadri-migration), appliqués à trois jeux d'essai fictifs :
deux bases PMB et une base Decalog. Aucun export réel n'a traversé cette épreuve. La BnF est
simulée : le banc ne dépend pas d'un service tiers. Les lignes portent les préfixes BANCL2 et
L2, et le banc les retire à la fin.

Usage : docker exec quadrisigb-api python -m unittest test_reprise_fusion
"""
import datetime
import io
import json
import os
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

from fastapi.testclient import TestClient

from auth import create_token
from db import pool
from main import app
from migration import autorites_lot, bnf, fusion, recouvrement, schema
from migration.pivot import NoticePivot, SousZone, Zone
from services import pseudonymisation

DEPOT = os.getenv("QUADRI_MIGRATION_DIR", "/quadri-migration")
CODES = ("BANCL2A", "BANCL2B", "BANCL2D")
A, B, D = CODES
RACINE = "/api/migration/reprise"


def _entete(role):
    return {"Authorization": "Bearer " + create_token({"sub": "1", "login": "banc", "role": role, "permissions": {}})}


ADMIN = _entete("admin_general")


def _zone(code, **sous):
    return Zone(code=code, sous_zones=[SousZone(code=k.lstrip("_"), valeur=v) for k, v in sous.items()])


def fausse_bnf(cle, valeur):
    """Répond sur une clé de chaque sorte ; lève une panne sur une seule, pour éprouver l'écart."""
    if cle == "isbn" and valeur == "9782900000117":
        return NoticePivot(source_id="", zones=[
            _zone("200", a="Le Phare des Cévennes", f="Maëlle Duponteil"), _zone("210", d="2019"),
            _zone("606", a="Phares", _2="rameau", _3="11931337"),
            _zone("700", a="Duponteil", b="Maëlle", _3="12345678")])
    if cle == "issn" and valeur == "12345679":
        return NoticePivot(source_id="", type_doc="periodique", zones=[
            _zone("200", a="La Revue fictive du Vivarais"), _zone("326", a="Trimestriel")])
    # Livre ancien : la BnF ne connaît que son ISBN à dix chiffres.
    if cle == "isbn" and valeur == recouvrement.isbn10("9782900000315"):
        return NoticePivot(source_id="", zones=[_zone("200", a="Vieux métiers du plateau"), _zone("330", a="Résumé de la BnF")])
    if cle == "isbn" and valeur == "9782900000612":
        raise bnf.SourceInjoignable("panne simulée")
    return None


def _nettoyer(conn):
    schema.assurer(conn)
    cur = conn.cursor(dictionary=True)
    marques = ",".join(["%s"] * len(CODES))
    cur.execute(f"SELECT * FROM reprise_bases WHERE code IN ({marques}) ORDER BY id DESC", CODES)
    for base in cur.fetchall():
        base["cloturee"] = 0
        fusion.vider(conn, base)
        if base.get("paquet_chemin") and os.path.exists(base["paquet_chemin"]):
            os.remove(base["paquet_chemin"])
        cur.execute("DELETE FROM reprise_anomalies WHERE base_code=%s", (base["code"],))
        cur.execute("DELETE FROM reprise_comptes_rendus WHERE base_id=%s", (base["id"],))
        cur.execute("DELETE FROM reprise_collisions WHERE base_id=%s", (base["id"],))
        cur.execute("DELETE FROM reprise_correspondances WHERE base_id=%s", (base["id"],))
        cur.execute("DELETE FROM reprise_taches WHERE base_id=%s", (base["id"],))
        cur.execute("DELETE FROM reprise_bases WHERE id=%s", (base["id"],))
    # La clôture retire le lien entre numéros d'origine et lecteurs : le vidage ne les retrouve plus.
    cur.execute("DELETE FROM usagers WHERE numero LIKE 'L2C%%' OR numero LIKE 'BANCL2%%'")
    cur.execute("DELETE FROM reprise_notices_fournisseur WHERE fichier='BANCL2.mrc'")
    cur.execute("DELETE FROM reprise_cache_sources WHERE cle LIKE '%%2900000%%' OR cle LIKE '%%12345679%%' "
                "OR cle LIKE '%%370000000%%' OR cle IN ('aut:11931337','aut:12345678')")
    conn.commit()
    cur.close()


class Fusion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not os.path.isdir(os.path.join(DEPOT, "connecteurs")):
            raise unittest.SkipTest(f"dépôt des connecteurs absent de {DEPOT}")
        cls.client = TestClient(app, raise_server_exceptions=False)
        cls.conn = pool.get_connection()
        cls.conn._cnx.autocommit = True
        _nettoyer(cls.conn)
        cls.dossier = tempfile.mkdtemp(prefix="banc_reprise_")
        correspondance = os.path.join(cls.dossier, "correspondance_decalog.json")
        sys.path.insert(0, DEPOT)
        try:
            from essais.fabriquer_paquets import fabriquer_paquets
            cls.paquets = fabriquer_paquets(os.path.join(cls.dossier, "paquets"), CODES)
        finally:
            sys.path.remove(DEPOT)
            for nom in [m for m in sys.modules if m == "essais" or m.startswith(("essais.", "connecteurs"))]:
                del sys.modules[nom]
        del correspondance
        cur = cls.conn.cursor()
        cur.execute("SELECT valeur FROM reprise_reglages WHERE cle='campagne'")
        ligne = cur.fetchone()
        cls.reglages_avant = ligne[0] if ligne else None
        cur.execute("SELECT id, nom FROM types_abonnement")
        cls.abonnements_avant = {r[0] for r in cur.fetchall()}
        cur.execute("SELECT id FROM thesaurus")
        cls.thesaurus_avant = {r[0] for r in cur.fetchall()}
        cls.sites = {}
        for code in CODES:
            cur.execute("DELETE FROM sites WHERE code=%s", (code,))
            cur.execute("INSERT INTO sites (code, nom) VALUES (%s,%s)", (code, f"Site de banc {code}"))
            cls.sites[code] = cur.lastrowid
        cls.bases = {}
        cls.bnf = mock.patch.object(recouvrement, "interrogateur", cls._interrogateur())
        cls.bnf.start()
        cur.close()

    @staticmethod
    def _interrogateur():
        vrai = recouvrement.interrogateur
        return lambda conn: vrai(conn, recherche=fausse_bnf)

    @classmethod
    def tearDownClass(cls):
        cls.bnf.stop()
        _nettoyer(cls.conn)
        cur = cls.conn.cursor()
        cur.execute("SELECT id FROM types_abonnement")
        for (ident,) in cur.fetchall():
            if ident not in cls.abonnements_avant:
                cur.execute("DELETE FROM types_abonnement WHERE id=%s AND NOT EXISTS "
                            "(SELECT 1 FROM usagers u WHERE u.type_abonnement_id=%s)", (ident, ident))
        cur.execute("SELECT id FROM thesaurus")
        for (ident,) in cur.fetchall():
            if ident not in cls.thesaurus_avant:
                cur.execute("DELETE FROM thesaurus WHERE id=%s", (ident,))
        for site in cls.sites.values():
            cur.execute("DELETE FROM localisations_hier WHERE site_id=%s", (site,))
            cur.execute("DELETE FROM sites WHERE id=%s", (site,))
        if cls.reglages_avant is None:
            cur.execute("DELETE FROM reprise_reglages WHERE cle='campagne'")
        else:
            cur.execute("UPDATE reprise_reglages SET valeur=%s WHERE cle='campagne'", (cls.reglages_avant,))
        cur.close()
        cls.conn.close()
        shutil.rmtree(cls.dossier, ignore_errors=True)

    # ── Outils ────────────────────────────────────────────────────────────────

    def _un(self, requete, *params):
        cur = self.conn.cursor()
        cur.execute(requete, params)
        ligne = cur.fetchone()
        cur.close()
        return ligne

    def _nb(self, requete, *params):
        return self._un(requete, *params)[0]

    def _post(self, chemin, attendu=200, **kw):
        r = self.client.post(RACINE + chemin, headers=ADMIN, **kw)
        self.assertEqual(r.status_code, attendu, r.text[:600])
        return r.json()

    def _get(self, chemin):
        r = self.client.get(RACINE + chemin, headers=ADMIN)
        self.assertEqual(r.status_code, 200, r.text[:600])
        return r.json()

    def _attendre(self, tache_id, delai=120):
        fin = time.time() + delai
        while time.time() < fin:
            t = self._get(f"/taches/{tache_id}")
            if t["statut"] != "en_cours":
                self.assertEqual(t["statut"], "termine", t.get("message"))
                return t
            time.sleep(0.2)
        self.fail("tâche sans fin")

    def _jouer(self, code):
        tache = self._post(f"/bases/{self.bases[code]}/lancer", 202, json={"mode": "a_blanc", "confirmer": True})["tache_id"]
        cr = self._get(f"/comptes-rendus/{self._attendre(tache)['compte_rendu_id']}")
        return cr

    def _motifs(self, cr_id, nature="rejet"):
        lignes = self._get(f"/comptes-rendus/{cr_id}/anomalies?nature={nature}&taille=1000")["lignes"]
        return {(x["entite"], x["source_id"]): x["motif_code"] for x in lignes}

    def _notice_de(self, code, source):
        ligne = self._un("SELECT target_id FROM migration_map WHERE entite='notice' AND source_id=%s", f"{code}:{source}")
        return ligne[0] if ligne else None

    def _valeurs(self, notice_id, zone, sous="a"):
        cur = self.conn.cursor()
        cur.execute("SELECT s.valeur FROM zones z JOIN sous_zones s ON s.zone_id=z.id WHERE z.notice_id=%s AND z.code=%s AND s.code=%s",
                    (notice_id, zone, sous))
        lignes = [r[0] for r in cur.fetchall()]
        cur.close()
        return lignes

    def _preparer(self):
        """Déclare les bases, dépose les paquets et règle la campagne, une seule fois."""
        if self.bases:
            return
        for code in CODES:
            ident = self._post("/bases", 201, json={"code": code, "libelle": f"Base de banc {code}", "prefixe": code,
                                                    "site_id": self.sites[code]})["id"]
            type(self).bases[code] = ident
            with open(self.paquets[code], "rb") as f:
                self._post(f"/bases/{ident}/paquet", files={"fichier": (f"{code}.zip", f.read(), "application/zip")})
            self._post("/correspondances", 201, json={"base_id": ident, "famille": "site", "valeur_source": code,
                                                      "valeur_cible": str(self.sites[code])})
        r = self._get("/reglages")["reglages"]
        r["blanc_montmayeur"].update(actif=True, exclusions=[{"champ": "section", "valeurs": ["Fonds local", "LOC"]}])
        r["dedoublonnage"]["actif"] = True
        r["collisions"] = {"code_barres": "suspendre", "numero_carte": "suspendre"}
        r["historique"] = {"depuis": "2019-01-01", "reprendre_lecteur": True}
        r["autorites"]["deriver"] = True
        for profil in r["recouvrement"]["profils"]:
            if profil["nom"] == "Imprimés":
                profil["exiger"] = ["titre"]
        r["recouvrement"]["actif"] = True
        rep = self.client.put(RACINE + "/reglages", headers=ADMIN, json=r)
        self.assertEqual(rep.status_code, 200, rep.text[:400])

    # ── Parcours ──────────────────────────────────────────────────────────────

    def test_01_console_fermee_hors_administration(self):
        for chemin in ("/bases", "/reglages", "/collisions", "/comptes-rendus", "/consolide", "/taches"):
            self.assertEqual(self.client.get(RACINE + chemin).status_code, 401, chemin)
            self.assertEqual(self.client.get(RACINE + chemin, headers=_entete("user")).status_code, 403, chemin)
            self.assertEqual(self.client.get(RACINE + chemin, headers=_entete("demo")).status_code, 403, chemin)
        self.assertEqual(self.client.post(RACINE + "/bases", json={"code": "X", "libelle": "X", "prefixe": "X"}).status_code, 401)
        # Le site public ne sert aucune adresse de la console, même avec un jeton de lecteur.
        lecteur = {"Authorization": "Bearer " + create_token({"sub": "1", "role": "lecteur", "usager_id": 1})}
        self.assertIn(self.client.get(RACINE + "/bases", headers=lecteur).status_code, (401, 403))

    def test_02_bases_et_paquets_controles(self):
        self._preparer()
        doublon = self.client.post(RACINE + "/bases", headers=ADMIN, json={"code": "BANCL2Z", "libelle": "Z", "prefixe": A})
        self.assertEqual(doublon.status_code, 409)
        injection = self.client.post(RACINE + "/bases", headers=ADMIN, json={"code": "a b", "libelle": "Z", "prefixe": "c:d"})
        self.assertEqual(injection.status_code, 400)
        with open(self.paquets[A], "rb") as f:
            mauvais = self.client.post(f"{RACINE}/bases/{self.bases[B]}/paquet", headers=ADMIN,
                                       files={"fichier": ("x.zip", f.read(), "application/zip")})
        self.assertEqual(mauvais.status_code, 400)
        self.assertIn(A, mauvais.json()["detail"])
        illisible = self.client.post(f"{RACINE}/bases/{self.bases[B]}/paquet", headers=ADMIN,
                                     files={"fichier": ("x.zip", b"pas une archive", "application/zip")})
        self.assertEqual(illisible.status_code, 400)
        # Le paquet valide reste en place après ces refus.
        relevees = self._get(f"/bases/{self.bases[D]}/valeurs")
        self.assertIn("Statut jamais vu", [v["valeur"] for v in relevees["statut_exemplaire"]])
        refuse = self.client.put(RACINE + "/reglages", headers=ADMIN, json={"collisions": {"code_barres": "ignorer", "numero_carte": "suspendre"}})
        self.assertEqual(refuse.status_code, 400)
        sans_confirmation = self.client.post(f"{RACINE}/bases/{self.bases[A]}/lancer", headers=ADMIN, json={"mode": "a_blanc"})
        self.assertEqual(sans_confirmation.status_code, 400)

    def test_03_correspondances_saisie_fichier_export(self):
        self._preparer()
        fichier = "famille;valeur_source;valeur_cible\r\nsection;Musique;Musique et cinéma\r\ncsp;Artisan;Artisans\r\n"
        fait = self._post("/correspondances/fichier", data={"base_id": str(self.bases[D])},
                          files={"fichier": ("c.csv", fichier.encode("utf-8"), "text/csv")})
        self.assertEqual(fait["lignes"], 2)
        refus = self.client.post(RACINE + "/correspondances", headers=ADMIN,
                                 json={"base_id": 0, "famille": "statut_exemplaire", "valeur_source": "x", "valeur_cible": "inventé"})
        self.assertEqual(refus.status_code, 400)
        export = self.client.get(f"{RACINE}/correspondances/export.csv?base_id={self.bases[D]}", headers=ADMIN)
        self.assertEqual(export.status_code, 200)
        self.assertIn("Musique et cinéma", export.text)

    def test_04_premiere_base_chargee(self):
        self._preparer()
        # Fichier de fournisseur : le disque n'est pas à la BnF.
        from migration.sources import sierra_iso2709  # noqa: F401
        sys.path.insert(0, DEPOT)
        try:
            from connecteurs.commun import iso2709
            n = iso2709.Notice(guide="00000njm  2200000   450 ")
            n.ajouter_controle("001", "F1")
            n.ajouter("073", [("a", "3700000000017")])
            n.ajouter("200", [("a", "Chansons pour un banc d'essai")], ind="1 ")
            n.ajouter("215", [("a", "1 disque compact")])
            donnees = iso2709.ecrire(n)
        finally:
            sys.path.remove(DEPOT)
            for nom in [m for m in sys.modules if m.startswith("connecteurs")]:
                del sys.modules[nom]
        self._post("/fournisseurs/notices", files={"fichier": ("BANCL2.mrc", donnees, "application/octet-stream")})
        self.assertTrue(any(x["fichier"] == "BANCL2.mrc" for x in self._get("/fournisseurs/notices")))

        with mock.patch.object(fusion.Reprise, "_retention_mois", lambda s: 2):
            cr = self._jouer(A)
        v = cr["volumes"]
        self.assertEqual(v["notices"]["source"], 6)
        self.assertEqual(v["notices"]["charges"], 6)
        self.assertEqual(v["exemplaires"]["charges"], 8)
        self.assertEqual(v["usagers"]["charges"], 4)
        motifs = self._motifs(cr["id"])
        self.assertEqual(motifs[("exemplaires", "L2A0007")], "notice_introuvable")
        self.assertTrue(any(k[0] == "prets" and code == "lecteur_introuvable" for k, code in motifs.items()), motifs)
        self.assertEqual([x for x in cr["controles"]["rapprochement"] if x["ecart"]], [])
        self.assertEqual([c for c in cr["controles"]["liens"] if not c["ok"]], [])
        type(self).cr_alpha = cr["id"]

    def test_05_recouvrement_et_blanc_montmayeur(self):
        phare = self._notice_de(A, "1")
        self.assertEqual(self._valeurs(phare, "606"), ["Phares"], "RAMEAU de la BnF remplace Blanc-Montmayeur")
        vieux = self._notice_de(A, "6")
        self.assertEqual(self._valeurs(vieux, "606"), ["Histoire locale"], "fonds local exclu : la vedette reste")
        # La zone locale d'origine et la trace du préfixe survivent au recouvrement.
        self.assertIn(f"{A}:1", self._valeurs(phare, "035"))
        cr = self._get(f"/comptes-rendus/{self.cr_alpha}")
        self.assertGreaterEqual(cr["volumes"]["notices"]["recouvertes"], 2, cr["volumes"]["notices"])
        non = self._motifs(self.cr_alpha, "non_recouverte")
        self.assertEqual(non[("notices", "3")], "sans_cle")
        self.assertIn(non[("notices", "4")], ("absente", "discordance"))
        disque = self._notice_de(A, "2")
        self.assertEqual(self._valeurs(disque, "215"), ["1 disque compact"], "le fichier de fournisseur recouvre le disque")
        revue = self._notice_de(A, "5")
        self.assertEqual(self._valeurs(revue, "326"), ["Trimestriel"], "recouvrement par ISSN")
        self.assertEqual(recouvrement.isbn10("9782070360024"), "2070360024")
        self.assertEqual(self._valeurs(vieux, "330"), ["Résumé de la BnF"], "ISBN à treize chiffres retrouvé sous sa forme à dix")
        self.assertEqual(self._nb("SELECT COUNT(*) FROM reprise_cache_sources WHERE cle='bnf:isbn:9782900000117'"), 1)

    def test_06_periodiques_bulletines_et_liens(self):
        revue = self._notice_de(A, "5")
        abo = self._un("SELECT id FROM periodiques_abonnements WHERE notice_id=%s AND site_id=%s", revue, self.sites[A])[0]
        fiche = self.client.get(f"/api/periodiques/{abo}", headers=ADMIN)
        self.assertEqual(fiche.status_code, 200, fiche.text[:300])
        numeros = fiche.json()["numeros"]
        self.assertEqual(len(numeros), 3)
        self.assertEqual(sum(len(n["exemplaires"]) for n in numeros), 2)
        self.assertEqual({e["code_barres"] for n in numeros for e in n["exemplaires"]}, {"L2A0010", "L2A0011"})
        premier = next(n for n in numeros if "41" in n["label"])
        self.assertEqual(str(premier["date_reception"])[:10], "2025-03-21")
        etat = self._un("SELECT annee_debut, annee_fin, lacunes, completude, texte_brut_import FROM periodiques_etat_collection "
                        "WHERE notice_id=%s AND site_id=%s", revue, self.sites[A])
        self.assertEqual(etat[3], "lacunaire")
        self.assertTrue(etat[4])

    def test_07_champs_exemplaire_et_lecteur(self):
        ex = self._un("SELECT note, note_interne, prix, cote, site_id, statut FROM exemplaires WHERE code_barres='L2A0001'")
        self.assertEqual(ex[0], "Couverture abîmée")
        self.assertIn("association fictive", (ex[1] or "") + (ex[0] or ""))
        self.assertEqual(float(ex[2]), 18.0)
        self.assertEqual(ex[4], self.sites[A])
        self.assertEqual(ex[5], "pretee", "le prêt en cours met l'exemplaire à l'état prêté")
        u = self._un("SELECT nom, prenom, email, telephone, adresse, code_postal, ville, csp, note FROM usagers WHERE numero='L2C104'")
        self.assertEqual(u[0], "Martel")
        self.assertTrue(u[2] and u[4] and u[5] and u[6])
        self.assertIsNone(u[3], "téléphone trop long : pas de troncature")
        self.assertIn("après 18 h", u[8])
        self.assertIn("École fictive", u[8], "champ autorisé par la correspondance")
        self.assertNotIn("surnom-fictif", u[8], "champ non autorisé : écarté")
        self.assertNotIn("secret-fictif", u[8])
        collectivite = self._un("SELECT type_usager, raison_sociale FROM usagers WHERE numero='L2C103'")
        self.assertEqual(collectivite[0], "collectivite", collectivite)

    def test_08_reservation_en_attente_de_retrait(self):
        ligne = self._un("SELECT r.statut, e.statut FROM reservations r JOIN exemplaires e ON e.id=r.exemplaire_id WHERE e.code_barres='L2A0005'")
        self.assertEqual(ligne, ("disponible", "reservee"))
        self.assertEqual(self._nb("SELECT COUNT(*) FROM reservations r JOIN usagers u ON u.id=r.usager_id WHERE u.numero='L2CDOUBLE'"), 1)

    def test_09_historique_anonyme_hors_retention(self):
        cur = self.conn.cursor()
        cur.execute("SELECT p.usager_id, p.date_pret FROM prets p JOIN exemplaires e ON e.id=p.exemplaire_id "
                    "WHERE e.code_barres='L2A0005' AND p.statut='rendu'")
        lignes = cur.fetchall()
        cur.close()
        self.assertEqual(len(lignes), 2, "le prêt de 2018 sort de la période réglée")
        self.assertTrue(all(u is None for u, _d in lignes), "au-delà de la rétention, aucun lecteur")
        cr = self._get(f"/comptes-rendus/{self.cr_alpha}")
        self.assertGreaterEqual(cr["volumes"]["historique"].get("hors_periode", 0), 1)
        self.assertGreaterEqual(cr["volumes"]["historique"].get("hors_retention", 0), 1, "dernier emprunteur non écrit")

    def test_10_seconde_base_fusionnee_avec_collisions(self):
        self._preparer()
        cr = self._jouer(B)
        type(self).cr_beta = cr["id"]
        # Même numéro de notice, autre ouvrage : deux notices.
        self.assertNotEqual(self._notice_de(A, "1"), self._notice_de(B, "1"))
        self.assertEqual(self._valeurs(self._notice_de(B, "1"), "200"), ["Le Grenier de Bêta"])
        # Même ISBN, écrit autrement : la notice est rapprochée, l'exemplaire suit.
        self.assertEqual(self._notice_de(B, "2"), self._notice_de(A, "1"))
        ex = self._un("SELECT notice_id, site_id FROM exemplaires WHERE code_barres='L2B0002'")
        self.assertEqual(ex, (self._notice_de(A, "1"), self.sites[B]))
        doublons = self._motifs(cr["id"], "doublon")
        self.assertEqual(doublons[("notices", "2")], "doublon_isbn")
        self.assertEqual(self._notice_de(B, "5"), self._notice_de(A, "5"), "périodique rapproché par ISSN")
        # Même ISBN, titre tout autre : notices séparées et signalement.
        self.assertNotEqual(self._notice_de(B, "3"), self._notice_de(A, "4"))
        self.assertEqual(self._motifs(cr["id"], "doublon_douteux")[("notices", "3")], "titres_differents")
        # Blanc-Montmayeur sans RAMEAU : conservé et signalé.
        self.assertEqual(self._valeurs(self._notice_de(B, "1"), "606"), ["Greniers"])
        self.assertIn(("notices", "1"), self._motifs(cr["id"], "avertissement"))
        # Collisions relevées, lignes suspendues.
        rejets = self._motifs(cr["id"])
        self.assertEqual(rejets[("exemplaires", "L2DOUBLE1")], "collision")
        self.assertEqual(rejets[("usagers", "L2CDOUBLE")], "collision")
        self.assertEqual(cr["statut"], "termine_avec_rejets", cr["controles"])
        relevees = {(c["entite"], c["valeur"]): c for c in self._get("/collisions?a_decider=true") if c["base_code"] == B}
        self.assertIn(("code_barres", "L2DOUBLE1"), relevees)
        self.assertIn(("numero_carte", "L2CDOUBLE"), relevees)
        self.assertEqual(relevees[("numero_carte", "L2CDOUBLE")]["meme_identite"], 0)
        self.assertEqual(relevees[("code_barres", "L2DOUBLE1")]["base_cible"], A)
        # Un prêt dont le lecteur attend une décision le dit.
        self.assertEqual(rejets[("prets", "L2B0002")], "lecteur_en_collision")
        # Le lecteur inscrit dans deux bases reste en deux fiches, doublon conservé.
        self.assertEqual(self._nb("SELECT COUNT(*) FROM usagers WHERE nom='Vernet' AND prenom='Odile' AND numero IN ('L2C100','L2C203')"), 2)

    def test_10b_inscriptions_par_site_sur_la_fiche(self):
        ident = self._un("SELECT id FROM usagers WHERE numero='L2C203'")[0]
        self.assertEqual(self.client.get(f"/api/usagers/{ident}/inscriptions").status_code, 401)
        r = self.client.get(f"/api/usagers/{ident}/inscriptions", headers=ADMIN)
        self.assertEqual(r.status_code, 200, r.text[:300])
        self.assertEqual([(x["site_id"], x["date_expiration"]) for x in r.json()], [(self.sites[B], "2027-02-01")])

    def test_11_decisions_appliquees_au_rejeu(self):
        relevees = {(c["entite"], c["valeur"]): c for c in self._get("/collisions?a_decider=true") if c["base_code"] == B}
        code, carte = relevees[("code_barres", "L2DOUBLE1")], relevees[("numero_carte", "L2CDOUBLE")]
        vide = self.client.post(f"{RACINE}/collisions/{code['id']}/decision", headers=ADMIN, json={"decision": "nouvelle_valeur"})
        self.assertEqual(vide.status_code, 400)
        prise = self.client.post(f"{RACINE}/collisions/{code['id']}/decision", headers=ADMIN,
                                 json={"decision": "nouvelle_valeur", "nouvelle_valeur": "L2A0001"})
        self.assertEqual(prise.status_code, 409)
        faux = self.client.post(f"{RACINE}/collisions/{code['id']}/decision", headers=ADMIN, json={"decision": "meme_compte"})
        self.assertEqual(faux.status_code, 400)
        self._post(f"/collisions/{code['id']}/decision", json={"decision": "prefixer"})
        self._post(f"/collisions/{carte['id']}/decision", json={"decision": "nouvelle_valeur", "nouvelle_valeur": "L2C299"})
        avant = self._nb("SELECT COUNT(*) FROM exemplaires WHERE code_barres LIKE 'L2B%'")
        cr = self._jouer(B)
        self.assertEqual(self._nb("SELECT COUNT(*) FROM exemplaires WHERE code_barres LIKE 'L2B%'"), avant, "rejeu sans doublon")
        self.assertEqual(cr["volumes"]["notices"].get("charges", 0), 0)
        self.assertGreaterEqual(cr["volumes"]["notices"]["existants"], 1)
        prefixe = self._un("SELECT note_interne FROM exemplaires WHERE code_barres=%s", f"{B}-L2DOUBLE1")
        self.assertIsNotNone(prefixe, "code-barres préfixé par la décision")
        self.assertIn("L2DOUBLE1", prefixe[0], "le code d'origine reste lisible")
        self.assertEqual(self._un("SELECT nom FROM usagers WHERE numero='L2C299'")[0], "Sabatier")
        self.assertEqual(self._nb("SELECT COUNT(*) FROM prets p JOIN usagers u ON u.id=p.usager_id WHERE u.numero='L2C299'"), 1,
                         "le prêt suspendu rejoint le lecteur renuméroté")

    def test_12_base_decalog_et_secrets(self):
        self._preparer()
        cr = self._jouer(D)
        rejets = self._motifs(cr["id"])
        self.assertEqual(rejets[("exemplaires", "L2D0004")], "statut_inconnu")
        self.assertEqual(cr["volumes"]["notices"]["charges"] + cr["volumes"]["notices"].get("rapprochees", 0), 5)
        self.assertEqual(self._notice_de(D, "1"), self._notice_de(A, "1"), "PMB et Decalog : même ISBN, même notice")
        self.assertEqual(self._un("SELECT cote FROM exemplaires WHERE code_barres='L2D0001'")[0], "R DUP")
        non = self._motifs(cr["id"], "non_recouverte")
        self.assertEqual(non[("notices", "4")], "source_injoignable", "une panne ne vaut pas réponse")
        self.assertEqual(self._nb("SELECT COUNT(*) FROM reprise_cache_sources WHERE cle='bnf:isbn:9782900000612'"), 0)
        carte = self._un("SELECT note, numero FROM usagers WHERE numero='L2C300'")
        self.assertNotIn("secret-fictif", carte[0] or "")
        self.assertNotIn("4242", carte[0] or "")
        # Décision en correspondance, puis rejeu : la ligne passe.
        self._post("/correspondances", 201, json={"base_id": self.bases[D], "famille": "statut_exemplaire",
                                                  "valeur_source": "Statut jamais vu", "valeur_cible": "en_traitement"})
        self._jouer(D)
        self.assertEqual(self._un("SELECT statut FROM exemplaires WHERE code_barres='L2D0004'")[0], "en_traitement")
        # Le manifeste nomme les colonnes écartées, sans leurs valeurs.
        base = next(b for b in self._get("/bases") if b["code"] == D)
        ecartees = {c["colonne"] for c in base["manifest"]["colonnes_ecartees"]}
        self.assertTrue({"Mot de passe", "Code PIN"} <= ecartees, ecartees)
        self.assertNotIn("secret-fictif", json.dumps(base["manifest"], ensure_ascii=False))

    def test_13_autorites_derivees_et_actualisees(self):
        phare = self._notice_de(A, "1")
        lien = self._un("SELECT a.id, a.type_autorite, a.bnf_id, a.source_agence, a.forme_retenue FROM zone_autorite_links l "
                        "JOIN zones z ON z.id=l.zone_id JOIN autorites a ON a.id=l.autorite_id WHERE z.notice_id=%s AND z.code='606'", phare)
        self.assertEqual(lien[1:], ("SC", "11931337", "Rameau", "Phares"))
        cr = self._get(f"/comptes-rendus/{self.cr_alpha}")
        controle = next(c for c in cr["controles"]["liens"] if "autorité" in c["lien"])
        self.assertEqual(controle["manquants"], 0)
        self.assertGreater(controle["etablis"], 0)

        def recherche(identifiant):
            if identifiant == "11931337":
                return NoticePivot(source_id="", zones=[_zone("250", a="Phares (architecture)"), _zone("450", a="Tours à feu")])
            return None
        bilan = autorites_lot.actualiser(self.conn, recherche=recherche, ids=[lien[0]])
        self.assertEqual(bilan["mises_a_jour"], 1)
        self.assertEqual(self._un("SELECT forme_retenue FROM autorites WHERE id=%s", lien[0])[0], "Phares (architecture)")
        self.assertEqual(self._nb("SELECT COUNT(*) FROM autorite_renvois WHERE autorite_id=%s AND forme='Tours à feu'", lien[0]), 1)
        # Une panne laisse l'autorité à reprendre au lot suivant.
        cur = self.conn.cursor()
        cur.execute("UPDATE autorites SET bnf_verifie_le=NULL WHERE id=%s", (lien[0],))
        cur.execute("DELETE FROM reprise_cache_sources WHERE cle='aut:11931337'")
        cur.close()

        def panne(_identifiant):
            raise bnf.SourceInjoignable("panne simulée")
        interrompu = autorites_lot.actualiser(self.conn, recherche=panne, ids=[lien[0]])
        self.assertTrue(interrompu["interrompu"])
        self.assertIsNone(self._un("SELECT bnf_verifie_le FROM autorites WHERE id=%s", lien[0])[0])

    def test_14_type_de_cote_pcdm4(self):
        from services.exemplaire_cotation import TYPES_COTE
        self.assertIn("pcdm4", [t[0] for t in TYPES_COTE])
        self._post("/correspondances", 201, json={"base_id": self.bases[B], "famille": "type_cote",
                                                  "valeur_source": "Livre", "valeur_cible": "pcdm4"})
        self._post(f"/bases/{self.bases[B]}/vider", 202, json={"confirmer_code": B})
        time.sleep(0.1)
        taches = self._get("/taches")
        self._attendre(taches[0]["id"])
        self._jouer(B)
        self.assertEqual(self._un("SELECT cote_type FROM exemplaires WHERE code_barres='L2B0002'")[0], "pcdm4")

    def test_15_parcours_apres_reprise(self):
        """Un prêt repris se rend à la banque de prêt : la reprise n'a pas fabriqué une vitrine."""
        site = self.sites[A]
        rendu = self.client.post("/api/circulation/retour", headers=ADMIN, json={"code_barres": "L2A0001", "site_retour_id": site})
        self.assertEqual(rendu.status_code, 200, rendu.text[:400])
        ligne = self._un("SELECT p.statut, p.date_retour_effective IS NOT NULL FROM prets p JOIN exemplaires e ON e.id=p.exemplaire_id "
                         "WHERE e.code_barres='L2A0001' ORDER BY p.id DESC LIMIT 1")
        self.assertEqual(ligne[1], 1)

    def test_16_compte_rendu_conserve_et_consolide(self):
        liste = self._get(f"/comptes-rendus?base_id={self.bases[B]}")
        self.assertGreaterEqual(len(liste), 3)
        export = self.client.get(f"{RACINE}/comptes-rendus/{self.cr_alpha}/export.csv", headers=ADMIN)
        self.assertEqual(export.status_code, 200)
        self.assertIn("L2A0007", export.text)
        self.assertIn("notice_introuvable", export.text)
        total = self._get("/consolide")
        self.assertTrue({A, B, D} <= {b["base_code"] for b in total["bases"]})
        self.assertGreaterEqual(total["total"]["notices"]["source"], 15)
        pagine = self._get(f"/comptes-rendus/{self.cr_alpha}/anomalies?nature=non_recouverte&taille=1")
        self.assertGreaterEqual(pagine["total"], 2)
        self.assertEqual(len(pagine["lignes"]), 1)

    def test_17_reprise_a_blanc_rejouable(self):
        """Vider une base retire ce qu'elle seule a écrit, et les décisions survivent au rejeu."""
        # Bêta : sa notice rapprochée reste, à cause d'Alpha. Son exemplaire part.
        phare = self._notice_de(A, "1")
        partage = self._valeurs(phare, "035")
        self.assertIn(f"{B}:2", partage)
        faux = self.client.post(f"{RACINE}/bases/{self.bases[B]}/vider", headers=ADMIN, json={"confirmer_code": "non"})
        self.assertEqual(faux.status_code, 400)
        tache = self._post(f"/bases/{self.bases[B]}/vider", 202, json={"confirmer_code": B})["tache_id"]
        self._attendre(tache)
        self.assertEqual(self._nb("SELECT COUNT(*) FROM exemplaires WHERE code_barres LIKE 'L2B%'"), 0)
        self.assertEqual(self._nb("SELECT COUNT(*) FROM usagers WHERE numero IN ('L2C200','L2C203','L2C299')"), 0)
        self.assertIsNotNone(self._un("SELECT id FROM notices WHERE id=%s", phare))
        self.assertNotIn(f"{B}:2", self._valeurs(phare, "035"))
        self.assertEqual(self._nb("SELECT COUNT(*) FROM migration_map WHERE base=%s", B), 0)
        # La notice propre à Bêta part avec elle.
        self.assertEqual(self._nb("SELECT COUNT(*) FROM reprise_cles_notices WHERE base_id=%s", self.bases[B]), 0)
        # Le rejeu retrouve les mêmes nombres et applique les décisions déjà prises.
        cr = self._jouer(B)
        self.assertEqual(self._un("SELECT nom FROM usagers WHERE numero='L2C299'")[0], "Sabatier")
        self.assertEqual(cr["volumes"]["usagers"]["charges"], 3)
        self.assertNotIn(("usagers", "L2CDOUBLE"), self._motifs(cr["id"]))

    def test_17b_etapes_choisies_et_reglages_mal_formes(self):
        """À la bascule, seules les étapes cochées se jouent, et le contrôle reste complet."""
        avant = self._nb("SELECT COUNT(*) FROM reprise_comptes_rendus WHERE base_id=%s", self.bases[B])
        tache = self._post(f"/bases/{self.bases[B]}/lancer", 202, json={"mode": "a_blanc", "confirmer": True, "etapes": ["usagers", "prets"]})["tache_id"]
        cr = self._get(f"/comptes-rendus/{self._attendre(tache)['compte_rendu_id']}")
        self.assertEqual(set(cr["volumes"]) & {"notices", "exemplaires"}, set())
        self.assertEqual(cr["volumes"]["usagers"]["existants"], 3)
        self.assertTrue(cr["controles"]["liens"])
        self.assertEqual(self._nb("SELECT COUNT(*) FROM reprise_comptes_rendus WHERE base_id=%s", self.bases[B]), avant + 1)
        # La vue consolidée garde les notices de cette base malgré ce passage partiel.
        complet = self._get("/consolide")["total"]["notices"]["source"]
        self.assertEqual(complet, 15, "6 notices d'Alpha, 4 de Bêta, 5 de Delta")
        inconnue = self.client.post(f"{RACINE}/bases/{self.bases[B]}/lancer", headers=ADMIN, json={"mode": "a_blanc", "confirmer": True, "etapes": ["pirate"]})
        self.assertEqual(inconnue.status_code, 400)
        self.assertEqual(self.client.put(RACINE + "/reglages", headers=ADMIN, json={"collisions": "x"}).status_code, 400)
        # Une base chargée ne se retire pas sans vidage.
        self.assertEqual(self.client.delete(f"{RACINE}/bases/{self.bases[B]}", headers=ADMIN).status_code, 409)

    def test_17c_verification_nocturne_selon_le_reglage(self):
        import scheduler
        r = self._get("/reglages")["reglages"]
        self.assertNotIn("rameau_maj", r)
        r["verification_autorites"] = {"frequence_jours": 0, "lot": 10}
        self.assertEqual(self.client.put(RACINE + "/reglages", headers=ADMIN, json=r).status_code, 200)
        with mock.patch.object(autorites_lot, "actualiser") as lot:
            scheduler._run_verification_autorites()
            lot.assert_not_called()
        r["verification_autorites"] = {"frequence_jours": 30, "lot": 10}
        self.assertEqual(self.client.put(RACINE + "/reglages", headers=ADMIN, json=r).status_code, 200)
        with mock.patch.object(autorites_lot, "actualiser", return_value={"traitees": 0, "vedettes_modifiees": []}) as lot:
            scheduler._run_verification_autorites()
            self.assertEqual(lot.call_args.kwargs, {"limite": 10, "plus_vieilles_que_jours": 30})
        r["verification_autorites"] = {"frequence_jours": "trente", "lot": 10}
        self.assertEqual(self.client.put(RACINE + "/reglages", headers=ADMIN, json=r).status_code, 400)

    def test_17d_export_sans_formule(self):
        from routers.reprise_router import _cellule
        self.assertEqual(_cellule("=1+1"), "'=1+1")
        self.assertEqual(_cellule("@cmd"), "'@cmd")
        self.assertEqual(_cellule("L2A0007"), "L2A0007")

    def test_18_lecteur_nomme_dans_la_retention(self):
        """Dans la rétention, le dernier emprunteur et le lecteur d'un prêt rendu restent liés."""
        tache = self._post(f"/bases/{self.bases[D]}/vider", 202, json={"confirmer_code": D})["tache_id"]
        self._attendre(tache)
        tache = self._post(f"/bases/{self.bases[B]}/vider", 202, json={"confirmer_code": B})["tache_id"]
        self._attendre(tache)
        tache = self._post(f"/bases/{self.bases[A]}/vider", 202, json={"confirmer_code": A})["tache_id"]
        self._attendre(tache)
        self.assertEqual(self._nb("SELECT COUNT(*) FROM exemplaires WHERE code_barres LIKE 'L2%' OR code_barres LIKE 'BANCL2%'"), 0)
        self.assertEqual(self._nb("SELECT COUNT(*) FROM usagers WHERE numero LIKE 'L2C%' OR numero LIKE 'BANCL2%'"), 0)
        self.assertEqual(self._nb("SELECT COUNT(*) FROM migration_map WHERE base LIKE 'BANCL2%'"), 0)
        self.assertEqual(self._nb("SELECT COUNT(*) FROM autorites WHERE forme_retenue IN ('Duponteil, Maëlle','Phares','Phares (architecture)','Greniers','Patois')"), 0,
                         "plus aucune autorité de banc")
        with mock.patch.object(fusion.Reprise, "_retention_mois", lambda s: 24):
            self._jouer(A)
        cur = self.conn.cursor()
        cur.execute("SELECT u.numero, p.date_pret FROM prets p JOIN exemplaires e ON e.id=p.exemplaire_id LEFT JOIN usagers u ON u.id=p.usager_id "
                    "WHERE e.code_barres='L2A0005' AND p.statut='rendu' ORDER BY p.date_retour_effective")
        lignes = cur.fetchall()
        cur.execute("SELECT u.numero FROM prets p JOIN exemplaires e ON e.id=p.exemplaire_id LEFT JOIN usagers u ON u.id=p.usager_id "
                    "WHERE e.code_barres='L2A0005' AND p.note LIKE 'Reprise :%%'")
        dernier = cur.fetchall()
        cur.close()
        self.assertEqual(lignes[0][0], "L2C100", "prêt rendu dans la rétention : le lecteur reste")
        self.assertEqual(lignes[1][0], None, "archive anonyme à l'origine : elle le reste")
        self.assertEqual(dernier, [("L2CDOUBLE",)], "dernier emprunteur repris dans la rétention")

    def test_19_cloture_et_destruction_du_paquet(self):
        base = next(b for b in self._get("/bases") if b["code"] == A)
        ident = base["id"]
        chemin = self._un("SELECT paquet_chemin FROM reprise_bases WHERE id=%s", ident)[0]
        self.assertTrue(os.path.exists(chemin))
        self.assertEqual(oct(os.stat(os.path.dirname(chemin)).st_mode)[-3:], "700")
        mauvaise = self.client.post(f"{RACINE}/bases/{ident}/cloturer", headers=ADMIN, json={"confirmer_code": "x"})
        self.assertEqual(mauvaise.status_code, 400)
        cur = self.conn.cursor()
        cur.execute("INSERT INTO reprise_collisions (base_id, base_code, entite, valeur, source_id) VALUES (%s,%s,'numero_carte','L2CATT','L2CATT')", (ident, A))
        attente = cur.lastrowid
        cur.close()
        refus = self.client.post(f"{RACINE}/bases/{ident}/cloturer", headers=ADMIN, json={"confirmer_code": A})
        self.assertEqual(refus.status_code, 409, "une collision sans décision empêche la clôture")
        self.assertTrue(os.path.exists(chemin))
        cur = self.conn.cursor()
        cur.execute("DELETE FROM reprise_collisions WHERE id=%s", (attente,))
        cur.close()
        self._post(f"/bases/{ident}/cloturer", json={"confirmer_code": A})
        self.assertFalse(os.path.exists(chemin), "la clôture détruit la copie de travail")
        self.assertEqual(self._nb("SELECT COUNT(*) FROM migration_map WHERE base=%s AND entite IN ('usager','usager_carte')", A), 0,
                         "la clôture retire le lien entre numéros d'origine et lecteurs")
        self.assertEqual(self._un("SELECT paquet_chemin FROM reprise_bases WHERE id=%s", ident)[0], None)
        ferme = self.client.post(f"{RACINE}/bases/{ident}/vider", headers=ADMIN, json={"confirmer_code": A})
        self.assertEqual(ferme.status_code, 409)
        relance = self.client.post(f"{RACINE}/bases/{ident}/lancer", headers=ADMIN, json={"mode": "definitive", "confirmer": True})
        self.assertEqual(relance.status_code, 409)
        # Pour le nettoyage du banc.
        cur = self.conn.cursor()
        cur.execute("UPDATE reprise_bases SET cloturee=0 WHERE id=%s", (ident,))
        cur.close()


class Pseudonymisation(unittest.TestCase):
    """Le passage joue sur une base jetable : la base du banc reste intacte."""

    @classmethod
    def setUpClass(cls):
        cls.conn = pool.get_connection()
        cls.conn._cnx.autocommit = True
        cls.base_banc = cls.conn._cnx.database
        cur = cls.conn.cursor()
        cur.execute("DROP DATABASE IF EXISTS banc_l2_pseudo")
        cur.execute("CREATE DATABASE banc_l2_pseudo CHARACTER SET utf8mb4")
        cur.close()

    @classmethod
    def tearDownClass(cls):
        cur = cls.conn.cursor()
        cur.execute("DROP DATABASE IF EXISTS banc_l2_pseudo")
        cur.close()
        cls.conn._cnx.database = cls.base_banc
        cls.conn.close()

    def test_refus_hors_clone(self):
        with self.assertRaises(pseudonymisation.Refus):
            pseudonymisation.pseudonymiser_clone(self.conn, environnement="prod")

    def test_schema_reel_entierement_recense(self):
        self.assertEqual(pseudonymisation.colonnes_non_traitees(self.conn), [])

    def test_cartes_et_textes_libres_ne_passent_pas_au_clone(self):
        """Le recensement lit des noms de colonnes : les textes libres s'énoncent ici, et chaque
        instruction se joue réellement sur le schéma réel, vide."""
        cur = self.conn.cursor()
        base = self.base_banc
        cur.execute("SELECT TABLE_NAME FROM information_schema.TABLES WHERE TABLE_SCHEMA=%s AND TABLE_TYPE='BASE TABLE'", (base,))
        presentes = {r[0] for r in cur.fetchall()}
        tables = (set(pseudonymisation.TRAITEMENTS) | set(pseudonymisation.TABLES_VIDEES)
                  | {"reprise_anomalies", "reprise_collisions", "prets"}) & presentes
        cur.execute("USE banc_l2_pseudo")
        self.addCleanup(lambda: self.conn.cursor().execute(f"USE `{base}`"))
        for table in tables:
            cur.execute(f"DROP TABLE IF EXISTS `{table}`")
            cur.execute(f"CREATE TABLE `{table}` LIKE `{base}`.`{table}`")
        instructions = pseudonymisation.instructions(self.conn)
        for sql in instructions:
            cur.execute(sql)
        texte = " ".join(instructions)
        self.assertIn("DELETE FROM `kiosk_logs`", texte)
        self.assertIn("DELETE FROM `batch_operations`", texte)
        for colonne in ("`numero_carte`", "`notes`", "`note`", "`motif`", "`commentaire`", "`details`"):
            self.assertIn(colonne, texte)
        for table in tables:
            cur.execute(f"DROP TABLE `{table}`")
        cur.close()

    def test_passage_sur_un_clone(self):
        cur = self.conn.cursor()
        base = self.base_banc
        for table in ("usagers", "circulation_log", "notification_log", "reprise_anomalies", "reprise_collisions", "prets", "ac_inscriptions"):
            cur.execute(f"CREATE TABLE banc_l2_pseudo.`{table}` LIKE `{base}`.`{table}`")
        cur.execute("ALTER TABLE banc_l2_pseudo.prets DROP COLUMN IF EXISTS nom_jeton")
        cur.execute("INSERT INTO banc_l2_pseudo.usagers (numero, nom, prenom, email, telephone, adresse, note, date_naissance, ville, actif) "
                    "VALUES ('L2PS1','Vraie','Personne','vraie@essai.invalid','0400000000','1 rue','dit des choses','1978-05-12','Vals-Fictif',1)")
        ident = cur.lastrowid
        cur.execute("INSERT INTO banc_l2_pseudo.circulation_log (exemplaire_id, usager_nom, type_event) VALUES (1,'Vraie Personne','pret')")
        cur.execute("INSERT INTO banc_l2_pseudo.reprise_collisions (base_id, base_code, entite, valeur, source_id) VALUES (1,'X','numero_carte','L2PS1','L2PS1')")
        cur.execute("INSERT INTO banc_l2_pseudo.reprise_anomalies (compte_rendu_id, base_code, nature, entite, source_id, motif_code, motif) "
                    "VALUES (1,'X','rejet','usagers','L2PS1','sans_nom','ligne de Vraie Personne')")
        cur.execute("USE banc_l2_pseudo")
        bilan = pseudonymisation.pseudonymiser_clone(self.conn, environnement="preprod")
        self.assertEqual(bilan["lecteurs"], 1)
        cur.execute("SELECT numero, nom, prenom, email, telephone, adresse, note, date_naissance, ville FROM usagers WHERE id=%s", (ident,))
        u = cur.fetchone()
        self.assertNotIn("Vraie", " ".join(str(x) for x in u))
        self.assertNotEqual(u[0], "L2PS1")
        self.assertIsNone(u[4])
        self.assertEqual(u[7], datetime.date(1978, 1, 1), "l'année de naissance reste")
        self.assertEqual(u[8], "Vals-Fictif", "la commune reste")
        cur.execute("SELECT usager_nom FROM circulation_log")
        self.assertNotIn("Vraie", cur.fetchone()[0])
        cur.execute("SELECT valeur, source_id FROM reprise_collisions")
        self.assertNotIn("L2PS1", cur.fetchone())
        cur.execute("SELECT source_id, motif FROM reprise_anomalies")
        self.assertNotIn("Vraie", str(cur.fetchone()))
        cur.execute(f"USE `{base}`")
        cur.close()


del io
if __name__ == "__main__":
    unittest.main()
