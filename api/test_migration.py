"""Tests unitaires du moteur de reprise (migration).

Couvrent les couches pures (sans BnF ni base réelle) :
- lecteur CSV générique (notices pivot-direct, mapping, exemplaires, et les
  données de gestion : fournisseurs, commandes, réservations, circulation) ;
- conversion (perfect match + écrasement par règles) ;
- orchestration `process.run` : idempotence et rattachement des exemplaires,
  via une connexion DB factice (FakeConn) — aucune base requise ;
- chargeurs des données de gestion : rattachement à ce qui a déjà été repris,
  rechargement d'un même lot sans doublon, et motif de chaque ligne écartée.

Usage : depuis le container API,
    docker exec quadrisigb-api python -m unittest test_migration.py
"""
import re
import unittest

from migration.sources import csv_tabulaire
from migration import conversion, loaders, process
from migration.pivot import (NoticePivot, Zone, SousZone, FournisseurPivot,
                             CommandePivot, LigneCommandePivot, ReservationPivot,
                             EvenementCirculationPivot)


def _notice(zones):
    return NoticePivot(source_id="x", zones=[
        Zone(code=c, sous_zones=[SousZone(code=sc, valeur=v) for sc, v in szs]) for c, szs in zones
    ])


class TestCsvNotices(unittest.TestCase):
    def test_pivot_direct_headers_are_targets(self):
        data = "200$a;700$a;010$a;990$a\r\nLe petit prince;Saint-Exupery;9782070612758;Lot 2\r\n".encode("utf-8")
        notices = csv_tabulaire.read_notices(data)
        self.assertEqual(len(notices), 1)
        n = notices[0]
        self.assertEqual(n.valeur("200", "a"), "Le petit prince")
        self.assertEqual(n.valeur("700", "a"), "Saint-Exupery")
        self.assertEqual(n.ean, "9782070612758")        # déduit de 010$a
        self.assertEqual(n.lot, 2)                        # déduit de 990

    def test_mapping_renames_columns(self):
        data = "Titre;ISBN;NoLot;IdSource\nL'Etranger;9782070360024;3;b123\n".encode("utf-8")
        mapping = {"Titre": "200$a", "ISBN": "ean", "NoLot": "lot", "IdSource": "source_id"}
        n = csv_tabulaire.read_notices(data, mapping=mapping)[0]
        self.assertEqual(n.valeur("200", "a"), "L'Etranger")
        self.assertEqual(n.ean, "9782070360024")
        self.assertEqual(n.lot, 3)
        self.assertEqual(n.source_id, "b123")

    def test_bom_and_semicolon(self):
        data = "﻿200$a;source_id\nTitre BOM;b1\n".encode("utf-8")
        n = csv_tabulaire.read_notices(data)[0]
        self.assertEqual(n.valeur("200", "a"), "Titre BOM")
        self.assertEqual(n.source_id, "b1")

    def test_unmapped_columns_kept_local(self):
        data = "200$a;Cree le\nTitre;2019-01-01\n".encode("utf-8")
        n = csv_tabulaire.read_notices(data, mapping={"200$a": "200$a"})[0]
        self.assertEqual(n.champs_locaux.get("Cree le"), "2019-01-01")

    def test_indicators_target(self):
        data = "200$a$2$1;source_id\nTitre;b9\n".encode("utf-8")
        n = csv_tabulaire.read_notices(data)[0]
        z = n.zone("200")
        self.assertEqual((z.ind1, z.ind2), ("2", "1"))


class TestCsvExemplaires(unittest.TestCase):
    def test_pivot_direct(self):
        data = ("code_barres;notice_source_id;localisation_code;cote;statut\n"
                "0001;b123;ADULTE;R SAI;disponible\n").encode("utf-8")
        ex = csv_tabulaire.read_exemplaires(data)
        self.assertEqual(len(ex), 1)
        self.assertEqual(ex[0].code_barres, "0001")
        self.assertEqual(ex[0].notice_source_id, "b123")
        self.assertEqual(ex[0].localisation_code, "ADULTE")
        self.assertEqual(ex[0].cote, "R SAI")

    def test_mapping_and_locaux(self):
        data = ("Code barre Document;Numero de notice (b);Prix\n"
                "0002;b456;12,50\n").encode("utf-8")
        mapping = {"Code barre Document": "code_barres", "Numero de notice (b)": "notice_source_id"}
        ex = csv_tabulaire.read_exemplaires(data, mapping=mapping)[0]
        self.assertEqual(ex.code_barres, "0002")
        self.assertEqual(ex.notice_source_id, "b456")
        self.assertEqual(ex.champs_locaux.get("Prix"), "12,50")


class TestConversion(unittest.TestCase):
    def test_perfect_match_titre_auteur_date(self):
        loc = _notice([("200", [("a", "Germinal")]), ("700", [("a", "Zola")]), ("210", [("d", "1885")])])
        bnf = _notice([("200", [("a", "Germinal")]), ("700", [("a", "Zola")]), ("210", [("d", "1885")])])
        self.assertTrue(conversion.perfect_match(loc, bnf))

    def test_mismatch_titre(self):
        loc = _notice([("200", [("a", "Germinal")])])
        bnf = _notice([("200", [("a", "Nana")])])
        self.assertFalse(conversion.perfect_match(loc, bnf))

    def test_apply_rules_invariants(self):
        loc = _notice([("200", [("a", "germinal")]), ("676", [("a", "843")])])
        bnf = _notice([("200", [("a", "Germinal")]), ("676", [("a", "843.8")])])
        out = conversion.apply_rules(loc, bnf, lot=2)
        # toute zone présente localement reste présente (conservée OU écrasée par la BnF)
        self.assertIsNotNone(out.zone("200"))
        self.assertIsNotNone(out.zone("676"))
        # la valeur de chaque zone vient bien de l'un des deux côtés (pas de fusion partielle)
        self.assertIn(out.valeur("200", "a"), ("germinal", "Germinal"))
        self.assertIn(out.valeur("676", "a"), ("843", "843.8"))

    def test_apply_rules_lot_patrimonial_conserve_tout(self):
        loc = _notice([("200", [("a", "local")]), ("676", [("a", "X")])])
        bnf = _notice([("200", [("a", "BNF")]), ("676", [("a", "Y")])])
        out = conversion.apply_rules(loc, bnf, lot=1)  # lot 1 = passe-plat
        self.assertEqual(out.valeur("200", "a"), "local")
        self.assertEqual(out.valeur("676", "a"), "X")


# ── Connexion DB factice pour tester les chargeurs sans base ──────────────────
#
# Le double répond aux seules requêtes que les chargeurs adressent, et garde ce
# qu'ils écrivent : de quoi vérifier l'idempotence d'un rechargement et le
# contenu des insertions sans monter une base.

_TABLE_INSERT = re.compile(r"INSERT INTO (\w+)")


class FakeCursor:
    def __init__(self, store, dictionary=False):
        self.store = store
        self.dictionary = dictionary
        self._result = None
        self._rows = []
        self.lastrowid = None

    def execute(self, sql, params=()):
        s = " ".join(sql.split())
        self._result, self._rows = None, []
        if s.startswith("SELECT target_id FROM migration_map"):
            entite, source_id = params
            tid = self.store["map"].get((entite, source_id))
            self._result = (tid,) if tid is not None else None
        elif s.startswith("INSERT INTO migration_map"):
            entite, source_id, target_id = params
            self.store["map"][(entite, source_id)] = target_id
        elif s.startswith("SELECT path FROM localisations_hier"):
            self._result = None
        elif s.startswith("SELECT code, id FROM localisations_hier"):
            self._rows = []
        elif s.startswith("SELECT id, nom FROM sites WHERE code"):
            self._result = self.store["sites"].get(params[0])
        elif s.startswith("SELECT nom FROM sites WHERE id"):
            self._result = ("Bibliothèque centrale",)
        elif s.startswith("SELECT notice_id, code_barres FROM exemplaires"):
            self._result = self.store["exemplaires"].get(params[0])
        elif s.startswith("SELECT nom, prenom FROM usagers"):
            self._result = self.store["usagers"].get(params[0])
        elif s.startswith("SELECT sz.valeur FROM zones"):
            self._result = self.store["titres"].get(params[0])
        elif s.startswith("SELECT MAX(CAST(SUBSTRING(numero"):
            self._result = (None,)
        elif s.startswith("SELECT id FROM prets WHERE exemplaire_id"):
            self._result = None
        elif s.startswith("SELECT id FROM reservations WHERE notice_id"):
            notice_id, usager_id = params[0], params[1]
            actives = [r for r in self.store["reservations"]
                       if r["notice_id"] == notice_id and r["usager_id"] == usager_id]
            self._result = (actives[0]["id"],) if actives else None
        elif s.startswith("SELECT COALESCE(MAX(priorite),0)+1 FROM reservations"):
            rangs = [r["priorite"] for r in self.store["reservations"]
                     if r["notice_id"] == params[0]]
            self._result = (max(rangs) + 1 if rangs else 1,)
        elif s.startswith("INSERT INTO"):
            self.store["seq"] += 1
            self.lastrowid = self.store["seq"]
            table = _TABLE_INSERT.match(s).group(1)
            self.store["inserts"].append({"table": table, "params": list(params)})
            if table == "reservations":
                self.store["reservations"].append(
                    {"id": self.lastrowid, "notice_id": params[0],
                     "usager_id": params[2], "priorite": params[5]})
        # CREATE TABLE, UPDATE et le reste ne rendent rien

    def fetchone(self):
        return self._result

    def fetchall(self):
        return self._rows

    def close(self):
        pass


class FakeConn:
    def __init__(self):
        self.store = {"map": {}, "seq": 0, "inserts": [], "reservations": [],
                      "sites": {}, "usagers": {}, "exemplaires": {}, "titres": {}}

    def cursor(self, dictionary=False):
        return FakeCursor(self.store, dictionary)

    def commit(self):
        pass

    # ── Décors : ce qu'une reprise antérieure a déjà chargé ───────────────────

    def poser_correspondance(self, entite, source_id, target_id):
        self.store["map"][(entite, source_id)] = target_id
        self.store["seq"] = max(self.store["seq"], target_id)

    def poser_usager(self, source_id, uid, nom="Martin", prenom="Claire"):
        self.poser_correspondance("usager", source_id, uid)
        self.store["usagers"][uid] = (nom, prenom)

    def poser_exemplaire(self, source_id, ex_id, notice_id, code_barres="0001"):
        self.poser_correspondance("exemplaire", source_id, ex_id)
        self.store["exemplaires"][ex_id] = (notice_id, code_barres)

    def inserts(self, table):
        return [i["params"] for i in self.store["inserts"] if i["table"] == table]


def _fetcher_none(_ean):
    """Aucune notice BnF : les notices restent locales (anomalie), chargées telles quelles."""
    return None


class TestRunOrchestration(unittest.TestCase):
    def _notices(self):
        return [
            NoticePivot(source_id="b1", zones=[Zone(code="200", sous_zones=[SousZone("a", "T1")])], ean=None),
            NoticePivot(source_id="b2", zones=[Zone(code="200", sous_zones=[SousZone("a", "T2")])], ean=None),
        ]

    def test_charge_puis_idempotent(self):
        conn = FakeConn()
        r1 = process.run(self._notices(), conn, fetcher=_fetcher_none)
        self.assertEqual(r1["stats"]["notices_chargees"], 2)
        self.assertEqual(r1["stats"]["notices_existantes"], 0)
        # rejeu : aucune nouvelle notice
        r2 = process.run(self._notices(), conn, fetcher=_fetcher_none)
        self.assertEqual(r2["stats"]["notices_chargees"], 0)
        self.assertEqual(r2["stats"]["notices_existantes"], 2)

    def test_exemplaire_rattache_et_orphelin(self):
        from migration.pivot import ExemplairePivot
        conn = FakeConn()
        exs = [
            ExemplairePivot(code_barres="0001", notice_source_id="b1"),
            ExemplairePivot(code_barres="0002", notice_source_id="inconnu"),
        ]
        r = process.run(self._notices(), conn, fetcher=_fetcher_none, exemplaires=exs)
        self.assertEqual(r["stats"]["exemplaires_charges"], 1)
        self.assertEqual(r["stats"]["exemplaires_orphelins"], 1)
        self.assertIn("0002", r["orphelins"])


# ── Données de gestion : lecture des CSV ──────────────────────────────────────

class TestCsvGestion(unittest.TestCase):
    def test_fournisseurs_pivot_direct(self):
        data = ("source_id;nom;email;remise_defaut;Représentant\n"
                "v1;Librairie du Centre;contact@librairie.fr;9,5;Mme Roux\n").encode("utf-8")
        f = csv_tabulaire.read_fournisseurs(data)[0]
        self.assertEqual(f.source_id, "v1")
        self.assertEqual(f.nom, "Librairie du Centre")
        self.assertEqual(f.remise_defaut, 9.5)
        self.assertEqual(f.champs_locaux.get("Représentant"), "Mme Roux")

    def test_commandes_regroupees_par_bon(self):
        data = ("commande_source_id;numero;fournisseur_source_id;statut_commande;titre;prix_unitaire;quantite\n"
                "c1;BC-14;v1;envoyée;Germinal;12,50;2\n"
                "c1;BC-14;v1;envoyée;Nana;9,90;1\n"
                "c2;BC-15;v2;brouillon;Thérèse Raquin;11,00;1\n").encode("utf-8")
        commandes = csv_tabulaire.read_commandes(data)
        self.assertEqual([c.source_id for c in commandes], ["c1", "c2"])
        self.assertEqual(len(commandes[0].lignes), 2)
        self.assertEqual(commandes[0].lignes[0].prix_unitaire, 12.5)
        self.assertEqual(commandes[0].lignes[0].quantite, 2)
        # une ligne sans identifiant propre reçoit le sien, stable au rejeu
        self.assertEqual([l.source_id for l in commandes[0].lignes], ["c1#1", "c1#2"])

    def test_prix_illisible_reste_lisible_en_champ_local(self):
        data = ("commande_source_id;fournisseur_source_id;titre;prix_unitaire\n"
                "c1;v1;Germinal;prix à convenir\n").encode("utf-8")
        ligne = csv_tabulaire.read_commandes(data)[0].lignes[0]
        self.assertIsNone(ligne.prix_unitaire)
        self.assertEqual(ligne.champs_locaux.get("prix_unitaire"), "prix à convenir")

    def test_reservations_et_circulation(self):
        data = ("usager_source_id;notice_source_id;statut;priorite;date_resa\n"
                "p1;b1;en attente;2;2025-10-01\n").encode("utf-8")
        r = csv_tabulaire.read_reservations(data)[0]
        self.assertEqual((r.usager_source_id, r.notice_source_id, r.priorite), ("p1", "b1", 2))
        data = ("exemplaire_source_id;type_evenement;date_evenement;usager_source_id\n"
                ".i7;Prêt;12-03-2025;p1\n").encode("utf-8")
        ev = csv_tabulaire.read_circulation(data)[0]
        self.assertEqual((ev.exemplaire_source_id, ev.type_evenement), (".i7", "Prêt"))


# ── Données de gestion : chargement ───────────────────────────────────────────

class TestFournisseurs(unittest.TestCase):
    def _fournisseurs(self):
        return [FournisseurPivot(source_id="v1", nom="Librairie du Centre",
                                 email="contact@librairie.fr", remise_defaut=9.5),
                FournisseurPivot(source_id="v2", nom="Papeterie Lambert")]

    def test_charge_puis_rechargement_sans_doublon(self):
        conn = FakeConn()
        r1 = process.run_fournisseurs(self._fournisseurs(), conn)
        self.assertEqual(r1["stats"]["fournisseurs_charges"], 2)
        r2 = process.run_fournisseurs(self._fournisseurs(), conn)
        self.assertEqual(r2["stats"]["fournisseurs_charges"], 0)
        self.assertEqual(r2["stats"]["fournisseurs_existants"], 2)
        self.assertEqual(len(conn.inserts("acq_fournisseurs")), 2)

    def test_sans_nom_part_au_rapport_avec_son_motif(self):
        conn = FakeConn()
        r = process.run_fournisseurs([FournisseurPivot(source_id="v9")], conn)
        self.assertEqual(r["stats"]["fournisseurs_charges"], 0)
        self.assertEqual(r["anomalies"][0]["source_id"], "v9")
        self.assertIn("sans nom", r["anomalies"][0]["raison"])

    def test_sans_code_source_le_nom_fait_la_cle(self):
        conn = FakeConn()
        sans_code = [FournisseurPivot(source_id="", nom="Librairie du Centre")]
        process.run_fournisseurs(sans_code, conn)
        r2 = process.run_fournisseurs(sans_code, conn)
        self.assertEqual(r2["stats"]["fournisseurs_existants"], 1)
        self.assertEqual(len(conn.inserts("acq_fournisseurs")), 1)


class TestCommandes(unittest.TestCase):
    def _conn(self):
        conn = FakeConn()
        process.run_fournisseurs(
            [FournisseurPivot(source_id="v1", nom="Librairie du Centre")], conn)
        return conn

    def _commandes(self):
        return [CommandePivot(
            source_id="c1", fournisseur_source_id="v1", numero="BC-2025-14",
            date_commande="2025-09-03", statut="envoyée",
            lignes=[
                LigneCommandePivot(source_id="c1#1", titre="Germinal", auteur="Zola",
                                   quantite=2, prix_unitaire=12.5, remise_pct=9.0),
                LigneCommandePivot(source_id="c1#2", titre="Nana"),   # sans prix
            ])]

    def test_entete_et_lignes_puis_rechargement(self):
        conn = self._conn()
        r1 = process.run_commandes(self._commandes(), conn)
        self.assertEqual(r1["stats"]["commandes_chargees"], 1)
        self.assertEqual(r1["stats"]["lignes_chargees"], 1)
        self.assertEqual(r1["stats"]["anomalies"], 1)
        self.assertIn("prix unitaire", r1["anomalies"][0]["raison"])
        entete = conn.inserts("acq_commandes")[0]
        self.assertEqual(entete[1], "BC-2025-14")
        self.assertEqual(entete[2], "2025-09-03")
        self.assertEqual(entete[4], "envoyee")       # statut traduit vers la base
        r2 = process.run_commandes(self._commandes(), conn)
        self.assertEqual(r2["stats"]["commandes_chargees"], 0)
        self.assertEqual(r2["stats"]["commandes_existantes"], 1)
        self.assertEqual(r2["stats"]["lignes_chargees"], 0)
        self.assertEqual(r2["stats"]["lignes_existantes"], 1)
        self.assertEqual(len(conn.inserts("acq_lignes_commande")), 1)
        self.assertEqual(len(conn.inserts("acq_notices")), 1)

    def test_fournisseur_non_repris_arrete_le_bon(self):
        conn = FakeConn()
        r = process.run_commandes(self._commandes(), conn)
        self.assertEqual(r["stats"]["commandes_chargees"], 0)
        self.assertIn("absent de la base", r["anomalies"][0]["raison"])

    def test_statut_inconnu_arrete_le_bon(self):
        conn = self._conn()
        commandes = self._commandes()
        commandes[0].statut = "en cours de rédaction"
        r = process.run_commandes(commandes, conn)
        self.assertIn("statut de commande inconnu", r["anomalies"][0]["raison"])

    def test_fournisseur_designe_par_son_nom(self):
        conn = FakeConn()
        process.run_fournisseurs(
            [FournisseurPivot(source_id="", nom="Librairie du Centre")], conn)
        commandes = self._commandes()
        commandes[0].fournisseur_source_id = "Librairie du Centre"
        r = process.run_commandes(commandes, conn)
        self.assertEqual(r["stats"]["commandes_chargees"], 1)

    def test_quantite_nulle_arrete_la_ligne(self):
        conn = self._conn()
        commandes = [CommandePivot(
            source_id="c3", fournisseur_source_id="v1", numero="BC-16",
            lignes=[LigneCommandePivot(source_id="c3#1", titre="Germinal",
                                       prix_unitaire=12.5, quantite=0)])]
        r = process.run_commandes(commandes, conn)
        self.assertEqual(r["stats"]["lignes_chargees"], 0)
        self.assertIn("quantité", r["anomalies"][0]["raison"])

    def test_titre_pris_au_catalogue_quand_la_ligne_n_en_porte_pas(self):
        conn = self._conn()
        conn.poser_correspondance("notice", "b1", 100)
        conn.store["titres"][100] = ("Germinal",)
        commandes = [CommandePivot(
            source_id="c2", fournisseur_source_id="v1", numero="BC-15",
            lignes=[LigneCommandePivot(source_id="c2#1", notice_source_id="b1",
                                       prix_unitaire=10.0)])]
        r = process.run_commandes(commandes, conn)
        self.assertEqual(r["stats"]["lignes_chargees"], 1)
        self.assertEqual(conn.inserts("acq_notices")[0][0], "Germinal")


class TestReservations(unittest.TestCase):
    def _conn(self):
        conn = FakeConn()
        conn.poser_usager("p1", 10)
        conn.poser_usager("p2", 11)
        conn.poser_correspondance("notice", "b1", 100)
        return conn

    def test_file_d_attente_et_rechargement(self):
        conn = self._conn()
        demandes = [
            ReservationPivot(source_id="r1", usager_source_id="p1", notice_source_id="b1",
                             statut="en attente", date_resa="2025-10-01"),
            ReservationPivot(source_id="r2", usager_source_id="p2", notice_source_id="b1"),
        ]
        r1 = process.run_reservations(demandes, conn)
        self.assertEqual(r1["stats"]["reservations_chargees"], 2)
        rangs = [i[5] for i in conn.inserts("reservations")]
        self.assertEqual(rangs, [1, 2])               # ordre d'arrivée respecté
        self.assertEqual(conn.inserts("reservations")[0][6], "2025-10-01 00:00:00")
        r2 = process.run_reservations(demandes, conn)
        self.assertEqual(r2["stats"]["reservations_chargees"], 0)
        self.assertEqual(r2["stats"]["reservations_existantes"], 2)
        self.assertEqual(len(conn.inserts("reservations")), 2)

    def test_rang_de_la_source_conserve(self):
        conn = self._conn()
        r = process.run_reservations(
            [ReservationPivot(source_id="r5", usager_source_id="p1",
                              notice_source_id="b1", priorite=4)], conn)
        self.assertEqual(r["stats"]["reservations_chargees"], 1)
        self.assertEqual(conn.inserts("reservations")[0][5], 4)

    def test_document_trouve_par_l_exemplaire(self):
        conn = self._conn()
        conn.poser_exemplaire("i5", 55, 100)
        r = process.run_reservations(
            [ReservationPivot(source_id="r6", usager_source_id="p2",
                              exemplaire_source_id=".i5")], conn)
        self.assertEqual(r["stats"]["reservations_chargees"], 1)
        insert = conn.inserts("reservations")[0]
        self.assertEqual((insert[0], insert[1]), (100, 55))

    def test_lecteur_et_document_inconnus_partent_au_rapport(self):
        conn = self._conn()
        r = process.run_reservations([
            ReservationPivot(source_id="r7", usager_source_id="p404", notice_source_id="b1"),
            ReservationPivot(source_id="r8", usager_source_id="p1", notice_source_id="b404"),
        ], conn)
        self.assertEqual(r["stats"]["reservations_chargees"], 0)
        motifs = " ".join(a["raison"] for a in r["anomalies"])
        self.assertIn("p404", motifs)
        self.assertIn("document réservé introuvable", motifs)

    def test_statut_inconnu_arrete_la_demande(self):
        conn = self._conn()
        r = process.run_reservations(
            [ReservationPivot(source_id="r9", usager_source_id="p1",
                              notice_source_id="b1", statut="à valider")], conn)
        self.assertIn("statut de réservation inconnu", r["anomalies"][0]["raison"])


class TestCirculation(unittest.TestCase):
    def _conn(self):
        conn = FakeConn()
        conn.poser_exemplaire("i7", 70, 700, "0007")
        conn.poser_usager("p1", 10)
        return conn

    def _evenements(self):
        return [
            EvenementCirculationPivot(exemplaire_source_id=".i7", type_evenement="Prêt",
                                      date_evenement="12-03-2025", usager_source_id="p1"),
            EvenementCirculationPivot(exemplaire_source_id=".i7", type_evenement="retour",
                                      date_evenement="02-04-2025", usager_source_id="p1"),
        ]

    def test_mouvements_charges_puis_rechargement(self):
        conn = self._conn()
        r1 = process.run_circulation(self._evenements(), conn)
        self.assertEqual(r1["stats"]["evenements_charges"], 2)
        premier = conn.inserts("circulation_log")[0]
        self.assertEqual(premier[0], 70)                   # exemplaire résolu
        self.assertEqual(premier[1], 700)                  # notice de l'exemplaire
        self.assertEqual(premier[3], "pret")               # nature traduite
        self.assertEqual(premier[10], "2025-03-12 00:00:00")
        # aucun identifiant de ligne dans la source : la clé synthétique tient au rejeu
        r2 = process.run_circulation(self._evenements(), conn)
        self.assertEqual(r2["stats"]["evenements_charges"], 0)
        self.assertEqual(r2["stats"]["evenements_existants"], 2)
        self.assertEqual(len(conn.inserts("circulation_log")), 2)

    def test_historique_sans_lecteur_repris_anonymise(self):
        conn = self._conn()
        r = process.run_circulation(
            [EvenementCirculationPivot(exemplaire_source_id="i7", type_evenement="checkout",
                                       date_evenement="2024-11-05")], conn)
        self.assertEqual(r["stats"]["evenements_charges"], 1)
        insert = conn.inserts("circulation_log")[0]
        self.assertIsNone(insert[4])
        self.assertEqual(insert[5], "[anonymise]")
        self.assertEqual(insert[9], 1)

    def test_exemplaire_absent_et_nature_inconnue_partent_au_rapport(self):
        conn = self._conn()
        r = process.run_circulation([
            EvenementCirculationPivot(exemplaire_source_id="i404", type_evenement="pret",
                                      date_evenement="2025-01-05"),
            EvenementCirculationPivot(exemplaire_source_id="i7", type_evenement="réintégration",
                                      date_evenement="2025-01-05"),
            EvenementCirculationPivot(exemplaire_source_id="i7", type_evenement="pret",
                                      date_evenement=""),
        ], conn)
        self.assertEqual(r["stats"]["evenements_charges"], 0)
        motifs = [a["raison"] for a in r["anomalies"]]
        self.assertIn("absent de la base", motifs[0])
        self.assertIn("type de mouvement de circulation inconnu", motifs[1])
        self.assertIn("sans date exploitable", motifs[2])


class TestDatesDeReprise(unittest.TestCase):
    def test_les_deux_ordres_de_date(self):
        self.assertEqual(loaders._date("22-10-2025"), "2025-10-22")   # Sierra
        self.assertEqual(loaders._date("2025-10-22"), "2025-10-22")   # exports ISO
        self.assertEqual(loaders._date("03/09/2025"), "2025-09-03")
        self.assertIsNone(loaders._date(" - - "))

    def test_horodatage(self):
        self.assertEqual(loaders._horodatage("2025-10-22 14:05"), "2025-10-22 14:05:00")
        self.assertEqual(loaders._horodatage("2025-10-22T14:05:30"), "2025-10-22 14:05:30")
        self.assertEqual(loaders._horodatage("22-10-2025"), "2025-10-22 00:00:00")


if __name__ == "__main__":
    unittest.main()
