"""Rapprochement de comptes lecteurs (doublons) + fusion de deux comptes.

Tests légers sans base : la base est remplacée par un curseur d'essai qui
répond aux requêtes attendues et enregistre les ordres SQL émis, ce qui permet
de vérifier la règle métier (ce qui est transféré, ce qui est désactivé) sans
serveur MariaDB.

Usage : docker exec quadrisigb-api python -m unittest test_usagers_doublons_fusion
"""
import unittest
from datetime import date

from services import usagers_doublons as dbl
from services import usagers_fusion as fus
from routers.usagers_router import router


# ── Normalisation ────────────────────────────────────────────────────────────

class TestNormalisation(unittest.TestCase):
    def test_accents_et_casse(self):
        self.assertEqual(dbl.normaliser("Lefèvre"), dbl.normaliser("LEFEVRE"))
        self.assertEqual(dbl.normaliser("Éloïse"), dbl.normaliser("eloise"))
        self.assertEqual(dbl.normaliser("Müller"), dbl.normaliser("muller"))

    def test_separateurs(self):
        self.assertEqual(dbl.normaliser("Le Fèvre"), dbl.normaliser("Lefevre"))
        self.assertEqual(dbl.normaliser("Jean-Pierre"), dbl.normaliser("jean pierre"))
        self.assertEqual(dbl.normaliser("O'Brien"), dbl.normaliser("obrien"))
        self.assertEqual(dbl.normaliser("O’Brien"), dbl.normaliser("obrien"))

    def test_vide(self):
        self.assertEqual(dbl.normaliser(None), "")
        self.assertEqual(dbl.normaliser("   "), "")

    def test_noms_differents(self):
        self.assertNotEqual(dbl.normaliser("Dupont"), dbl.normaliser("Dupond"))


class TestEvaluation(unittest.TestCase):
    def _c(self, **kw):
        base = {"nom": "Lefèvre", "prenom": "Éloïse",
                "date_naissance": "1990-05-04", "email": "e.lefevre@example.org"}
        base.update(kw)
        return base

    def test_certain_nom_prenom_naissance(self):
        niveau, motifs = dbl.evaluer(self._c(email=None), "LEFEVRE", "eloise",
                                     date(1990, 5, 4), "")
        self.assertEqual(niveau, "certain")
        self.assertTrue(any("date de naissance" in m for m in motifs))

    def test_certain_email(self):
        niveau, motifs = dbl.evaluer(self._c(), "Autre", "Personne", None,
                                     "E.Lefevre@example.org")
        self.assertEqual(niveau, "certain")
        self.assertIn("Adresse électronique identique", motifs)

    def test_probable_sans_date(self):
        niveau, _ = dbl.evaluer(self._c(date_naissance=None, email=None),
                                "Lefevre", "Eloise", None, "")
        self.assertEqual(niveau, "probable")

    def test_possible_homonyme(self):
        niveau, motifs = dbl.evaluer(self._c(email=None), "Lefevre", "Eloise",
                                     date(1975, 1, 1), "")
        self.assertEqual(niveau, "possible")
        self.assertTrue(any("Homonyme" in m for m in motifs))

    def test_aucun_rapprochement(self):
        niveau, _ = dbl.evaluer(self._c(), "Martin", "Paul", date(1980, 1, 1),
                                "paul@example.org")
        self.assertIsNone(niveau)


# ── Rapprochement (curseur d'essai) ──────────────────────────────────────────

class _CurRapprochement:
    """Curseur qui renvoie deux comptes quelle que soit la requête."""

    def __init__(self, lignes):
        self.lignes = lignes
        self.sql = ""

    def execute(self, sql, params=None):
        self.sql, self.params = sql, params

    def fetchall(self):
        return self.lignes

    def close(self):
        pass


class _ConnRapprochement:
    def __init__(self, lignes):
        self.cur = _CurRapprochement(lignes)

    def cursor(self, *a, **k):
        return self.cur


def _ligne(**kw):
    valeurs = {"id": 1, "numero": "000123", "type_usager": "individuel",
               "nom": "Lefèvre", "prenom": "Éloïse", "date_naissance": date(1990, 5, 4),
               "email": "e.lefevre@example.org", "telephone": "", "code_postal": "",
               "ville": "", "date_inscription": None, "date_expiration": None,
               "actif": 1, "fusionne_dans_id": None}
    valeurs.update(kw)
    return tuple(valeurs[c] for c in dbl.COLS_CANDIDAT)


class TestRapprocher(unittest.TestCase):
    def test_signale_le_doublon_certain(self):
        conn = _ConnRapprochement([_ligne()])
        res = dbl.rapprocher(conn, "LEFEVRE", "eloise", date(1990, 5, 4), "")
        self.assertEqual(res["total"], 1)
        self.assertTrue(res["certain"])
        self.assertEqual(res["items"][0]["niveau"], "certain")

    def test_ecarte_les_faux_positifs_de_la_base(self):
        # La pré-sélection SQL peut ramener un compte qui ne correspond pas :
        # la qualification en Python doit l'écarter.
        conn = _ConnRapprochement([_ligne(nom="Martin", prenom="Paul",
                                          email="paul@example.org")])
        res = dbl.rapprocher(conn, "Lefevre", "Eloise", date(1990, 5, 4),
                             "e.lefevre@example.org")
        self.assertEqual(res["total"], 0)
        self.assertFalse(res["certain"])

    def test_certain_avant_possible(self):
        conn = _ConnRapprochement([
            _ligne(id=2, nom="Lefevre", prenom="Eloise",
                   date_naissance=date(1975, 1, 1), email=None),   # homonyme
            _ligne(id=1),                                          # doublon certain
        ])
        res = dbl.rapprocher(conn, "Lefèvre", "Éloïse", date(1990, 5, 4), "")
        self.assertEqual([i["niveau"] for i in res["items"]], ["certain", "possible"])

    def test_exclut_la_fiche_en_cours(self):
        conn = _ConnRapprochement([_ligne()])
        dbl.rapprocher(conn, "Lefevre", "Eloise", None, "", exclure_id=7)
        self.assertIn("id <> %s", conn.cur.sql)
        self.assertIn(7, conn.cur.params)

    def test_ignore_les_comptes_deja_fusionnes(self):
        conn = _ConnRapprochement([_ligne()])
        dbl.rapprocher(conn, "Lefevre")
        self.assertIn("fusionne_dans_id IS NULL", conn.cur.sql)

    def test_rien_a_comparer(self):
        conn = _ConnRapprochement([_ligne()])
        self.assertEqual(dbl.rapprocher(conn, "", email="")["total"], 0)

    def test_troncature_annoncee(self):
        conn = _ConnRapprochement([_ligne(id=i) for i in range(1, 6)])
        res = dbl.rapprocher(conn, "Lefevre", "Eloise", date(1990, 5, 4), "", limite=3)
        self.assertTrue(res["tronque"])
        self.assertEqual(len(res["items"]), 3)


# ── Fusion (curseur d'essai) ─────────────────────────────────────────────────

TABLES = ["amendes", "prets", "reservations", "usager_marqueurs"]


class _CurFusion:
    """Curseur d'essai : répond aux requêtes de la fusion et garde la trace des
    ordres SQL, pour vérifier ce qui est transféré et ce qui ne l'est pas."""

    def __init__(self, comptes, effectifs):
        self.comptes = comptes          # {id: dict}
        self.effectifs = effectifs      # {(table, usager_id): nb}
        self.sql = []
        self.rowcount = 0
        self._resultat = None

    def execute(self, sql, params=None):
        self.sql.append((" ".join(sql.split()), params))
        s = " ".join(sql.split())
        self.rowcount = 0
        if "information_schema.columns" in s:
            self._resultat = [(t,) for t in TABLES]
        elif s.startswith("SELECT COUNT(*) FROM `"):
            table = s.split("`")[1]
            self._resultat = [(self.effectifs.get((table, params[0]), 0),)]
        elif s.startswith("SELECT COUNT(*) FROM usagers WHERE compte_maitre_id"):
            self._resultat = [(1,)]
        elif s.startswith("SELECT ") and "FROM usagers WHERE id=" in s:
            c = self.comptes.get(params[0])
            self._resultat = [tuple(c[k] for k in fus.COLS_APERCU)] if c else []
        elif s.startswith("UPDATE IGNORE"):
            table = s.split("`")[1]
            self.rowcount = self.effectifs.get((table, params[1]), 0)
            self.effectifs[(table, params[1])] = 0
            self._resultat = []
        elif s.startswith("UPDATE usagers SET compte_maitre_id"):
            self.rowcount = 1
            self._resultat = []
        else:
            self._resultat = []

    def fetchall(self):
        return self._resultat or []

    def fetchone(self):
        return (self._resultat or [None])[0]

    def close(self):
        pass


class _ConnFusion:
    def __init__(self, cur):
        self.cur = cur
        self.commits = 0

    def cursor(self, *a, **k):
        return self.cur

    def commit(self):
        self.commits += 1


def _compte(cid, numero, **kw):
    c = {k: None for k in fus.COLS_APERCU}
    c.update({"id": cid, "numero": numero, "nom": "Lefèvre", "prenom": "Éloïse",
              "type_usager": "individuel", "solde_portefeuille": 0, "actif": 1,
              "fusionne_dans_id": None})
    c.update(kw)
    return c


class TestFusion(unittest.TestCase):
    def setUp(self):
        self.effectifs = {("prets", 2): 5, ("amendes", 2): 2,
                          ("usager_marqueurs", 2): 1, ("reservations", 2): 0}
        self.cur = _CurFusion({1: _compte(1, "000001"),
                               2: _compte(2, "000002", solde_portefeuille=3.5)},
                              dict(self.effectifs))
        self.conn = _ConnFusion(self.cur)
        self.audit = []
        from services import audit_service
        self._vrai_journaliser = audit_service.journaliser
        audit_service.journaliser = lambda *a, **k: self.audit.append((a, k))

    def tearDown(self):
        from services import audit_service
        audit_service.journaliser = self._vrai_journaliser

    def _ordres(self):
        return [s for s, _ in self.cur.sql]

    def test_apercu_ne_modifie_rien(self):
        res = fus.apercu(self.conn, 1, 2)
        self.assertEqual(res["total"], 5 + 2 + 1 + 1)   # + 1 compte fils
        self.assertEqual(res["solde_transfere"], 3.5)
        self.assertFalse(any(o.startswith(("UPDATE", "INSERT", "DELETE"))
                             for o in self._ordres()))

    def test_transfere_les_donnees_rattachees(self):
        res = fus.fusionner(self.conn, 1, 2, acteur_login="agent")
        par_table = {d["table"]: d["transferes"] for d in res["detail"]}
        self.assertEqual(par_table["prets"], 5)
        self.assertEqual(par_table["amendes"], 2)
        self.assertEqual(par_table["usager_marqueurs"], 1)
        self.assertNotIn("reservations", par_table)     # rien à transférer
        self.assertEqual(par_table["usagers.compte_maitre_id"], 1)
        self.assertEqual(res["total_transfere"], 9)

    def test_aucune_suppression(self):
        fus.fusionner(self.conn, 1, 2, acteur_login="agent")
        self.assertFalse(any(o.startswith("DELETE") for o in self._ordres()))

    def test_desactive_le_compte_absorbe(self):
        fus.fusionner(self.conn, 1, 2, acteur_login="agent")
        desactivation = [o for o in self._ordres()
                         if o.startswith("UPDATE usagers SET actif=0")]
        self.assertEqual(len(desactivation), 1)
        self.assertIn("fusionne_dans_id=%s", desactivation[0])

    def test_transfere_le_solde(self):
        res = fus.fusionner(self.conn, 1, 2, acteur_login="agent")
        self.assertEqual(res["solde_transfere"], 3.5)
        self.assertTrue(any("solde_portefeuille = solde_portefeuille + %s" in o
                            for o in self._ordres()))

    def test_journal_audit(self):
        fus.fusionner(self.conn, 1, 2, acteur_login="agent", acteur_id=9, ip="10.0.0.1")
        self.assertEqual(len(self.audit), 1)
        args, kwargs = self.audit[0]
        self.assertEqual(args[0], "agent")
        self.assertEqual(args[1], "usager.fusion")
        self.assertEqual(kwargs["acteur_id"], 9)
        self.assertEqual(kwargs["ip"], "10.0.0.1")
        details = kwargs["details"]
        self.assertEqual(details["compte_conserve"]["numero"], "000001")
        self.assertEqual(details["compte_absorbe"]["numero"], "000002")
        self.assertTrue(details["transferts"])

    def test_refuse_le_meme_compte(self):
        with self.assertRaises(fus.FusionImpossible):
            fus.fusionner(self.conn, 1, 1)

    def test_refuse_un_compte_deja_fusionne(self):
        self.cur.comptes[2]["fusionne_dans_id"] = 3
        with self.assertRaises(fus.FusionImpossible):
            fus.fusionner(self.conn, 1, 2)

    def test_refuse_un_compte_inconnu(self):
        with self.assertRaises(fus.FusionImpossible):
            fus.fusionner(self.conn, 1, 99)


class TestRoutes(unittest.TestCase):
    def test_routes_presentes(self):
        chemins = {getattr(r, "path", "") for r in router.routes}
        self.assertIn("/api/usagers/doublons", chemins)
        self.assertIn("/api/usagers/fusion", chemins)
        self.assertIn("/api/usagers/fusion/apercu", chemins)

    def test_doublons_declare_avant_la_fiche(self):
        # Sinon « doublons » serait lu comme un identifiant d'usager.
        ordre = [getattr(r, "path", "") for r in router.routes]
        self.assertLess(ordre.index("/api/usagers/doublons"),
                        ordre.index("/api/usagers/{usager_id}"))


if __name__ == "__main__":
    unittest.main()
