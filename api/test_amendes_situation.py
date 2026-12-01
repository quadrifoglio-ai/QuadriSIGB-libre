"""Situation financière d'un lecteur : amendes en cours, porte-monnaie, suspension.

Essais légers sans base : un curseur d'essai répond aux quatre requêtes de la
route et enregistre les ordres SQL émis. Deux erreurs sont cherchées : compter
des amendes déjà payées ou annulées dans ce que le lecteur doit, et présenter
comme active une suspension déjà levée ou arrivée à son terme.

Usage : docker exec quadrisigb-api python -m unittest test_amendes_situation
"""
import unittest
from datetime import date, timedelta
from decimal import Decimal

from routers.amendes import check_suspension_active, situation_usager


class _Curseur:
    """Curseur d'essai. Il reconnaît chaque requête de la route à son texte et
    renvoie la valeur correspondante, ce qui permet de vérifier la règle métier
    sans serveur MariaDB."""

    def __init__(self, total=Decimal("0.00"), nb=0, solde=Decimal("0.00"),
                 suspension=None):
        self.total = total
        self.nb = nb
        self.solde = solde
        self.suspension = suspension       # ligne (id, date_fin, motif) ou None
        self.sql = []
        self.ferme = False
        self._resultat = None

    def execute(self, sql, params=None):
        texte = " ".join(sql.split())
        self.sql.append((texte, params))
        if "SUM(montant)" in texte:
            self._resultat = (self.total,)
        elif "solde_portefeuille" in texte:
            # « solde = None » figure un identifiant sans ligne dans usagers.
            self._resultat = None if self.solde is None else (self.solde,)
        elif "FROM suspensions" in texte:
            self._resultat = self.suspension
        elif "COUNT(*)" in texte:
            self._resultat = (self.nb,)
        else:                              # pragma: no cover
            raise AssertionError(f"Requête inattendue : {texte}")

    def fetchone(self):
        return self._resultat

    def close(self):
        self.ferme = True


class _Connexion:
    def __init__(self, curseur):
        self.curseur = curseur

    def cursor(self, *a, **k):
        return self.curseur


def _situation(**kw):
    curseur = _Curseur(**kw)
    resultat = situation_usager(42, conn=_Connexion(curseur), _=None)
    return resultat, curseur


class TestMontants(unittest.TestCase):

    def test_compte_en_regle(self):
        res, _ = _situation()
        self.assertEqual(res["total_amendes"], 0.0)
        self.assertEqual(res["nb_amendes"], 0)
        self.assertEqual(res["solde_portefeuille"], 0.0)
        self.assertIsNone(res["suspension_active"])
        self.assertFalse(res["bloque"])

    def test_total_et_nombre_d_amendes(self):
        res, _ = _situation(total=Decimal("4.50"), nb=3)
        self.assertEqual(res["total_amendes"], 4.50)
        self.assertEqual(res["nb_amendes"], 3)

    def test_les_montants_sortent_en_flottants(self):
        # Le décimal de MariaDB ne passe pas tel quel en JSON : la route le
        # convertit, sinon l'interface reçoit une chaîne et l'addition échoue.
        res, _ = _situation(total=Decimal("12.00"), solde=Decimal("-2.40"))
        self.assertIsInstance(res["total_amendes"], float)
        self.assertIsInstance(res["solde_portefeuille"], float)
        self.assertEqual(res["solde_portefeuille"], -2.40)

    def test_porte_monnaie_a_decouvert(self):
        res, _ = _situation(solde=Decimal("-7.30"))
        self.assertEqual(res["solde_portefeuille"], -7.30)

    def test_usager_introuvable_ne_fait_pas_echouer_la_lecture(self):
        # Aucune ligne pour cet identifiant : le solde vaut zéro plutôt que de
        # faire échouer l'ouverture du dossier sur une erreur d'indexation.
        curseur = _Curseur()
        curseur.solde = None
        res = situation_usager(999, conn=_Connexion(curseur), _=None)
        self.assertEqual(res["solde_portefeuille"], 0.0)


class TestPerimetre(unittest.TestCase):

    def test_seules_les_amendes_en_cours_sont_comptees(self):
        # Une amende payée, annulée ou dispensée n'est plus due : la somme et le
        # décompte portent tous deux la restriction sur le statut.
        _, curseur = _situation(total=Decimal("4.50"), nb=3)
        requetes_amendes = [s for s, _p in curseur.sql if "FROM amendes" in s]
        self.assertEqual(len(requetes_amendes), 2)
        for requete in requetes_amendes:
            self.assertIn("statut='en_cours'", requete)

    def test_les_requetes_portent_sur_l_usager_demande(self):
        _, curseur = _situation()
        for _requete, params in curseur.sql:
            self.assertIn(42, params)

    def test_le_curseur_est_referme(self):
        _, curseur = _situation()
        self.assertTrue(curseur.ferme)


class TestSuspension(unittest.TestCase):

    def _fin(self, jours):
        return date.today() + timedelta(days=jours)

    def test_suspension_active_bloque_le_compte(self):
        fin = self._fin(5)
        res, _ = _situation(suspension=(8, fin, "Retard de 4 jours"))
        self.assertEqual(res["suspension_active"],
                         {"id": 8, "date_fin": str(fin), "motif": "Retard de 4 jours"})
        self.assertTrue(res["bloque"])

    def test_la_date_de_fin_sort_en_texte_iso(self):
        # L'interface met la date au format français : elle attend « 2026-10-31 »
        # et non l'objet date, que JSON ne sait pas rendre.
        fin = self._fin(12)
        res, _ = _situation(suspension=(8, fin, None))
        self.assertIsInstance(res["suspension_active"]["date_fin"], str)
        self.assertEqual(res["suspension_active"]["date_fin"], fin.isoformat())

    def test_sans_suspension_le_compte_reste_ouvert(self):
        res, _ = _situation(total=Decimal("4.50"), nb=3)
        self.assertIsNone(res["suspension_active"])
        self.assertFalse(res["bloque"])

    def test_les_suspensions_levees_ou_echues_sont_ecartees(self):
        curseur = _Curseur()
        check_suspension_active(curseur, 42)
        requete, params = curseur.sql[-1]
        self.assertIn("levee=0", requete)
        self.assertIn("date_fin >= %s", requete)
        self.assertEqual(params[1], date.today())


if __name__ == "__main__":
    unittest.main()
