"""Tests du calendrier des jours fériés.

Sans base. Une date de férié fausse déplace toutes les dates de retour de la
semaine : les dates de référence ci-dessous sont vérifiables au calendrier.

Usage :
    python -m unittest test_jours_feries.py
"""

import unittest
from datetime import date

from services import jours_feries as JF


class TestPaques(unittest.TestCase):
    """Quatre fériés se déplacent avec Pâques : la date doit être exacte à l'année."""

    REFERENCES = {
        2024: date(2024, 3, 31),
        2025: date(2025, 4, 20),
        2026: date(2026, 4, 5),
        2027: date(2027, 3, 28),
        2028: date(2028, 4, 16),
        2030: date(2030, 4, 21),
        2038: date(2038, 4, 25),
    }

    def test_dimanche_de_paques(self):
        for annee, attendue in self.REFERENCES.items():
            with self.subTest(annee=annee):
                self.assertEqual(JF._paques(annee), attendue)

    def test_paques_tombe_toujours_un_dimanche(self):
        for annee in range(2020, 2061):
            self.assertEqual(JF._paques(annee).isoweekday(), 7)


class TestCalendrier(unittest.TestCase):

    def test_onze_feries_en_regime_general(self):
        self.assertEqual(len(JF.jours_feries(2027)), 11)

    def test_treize_feries_en_droit_local(self):
        self.assertEqual(len(JF.jours_feries(2027, droit_local=True)), 13)

    def test_les_feries_sont_rendus_dans_l_ordre_du_calendrier(self):
        dates = [f["date"] for f in JF.jours_feries(2027, droit_local=True)]
        self.assertEqual(dates, sorted(dates))

    def test_tous_les_feries_sont_dans_l_annee_demandee(self):
        for f in JF.jours_feries(2027, droit_local=True):
            self.assertEqual(f["date"].year, 2027)

    def test_dates_mobiles_de_2027(self):
        par_nom = {f["nom"]: f["date"] for f in JF.jours_feries(2027, droit_local=True)}
        self.assertEqual(par_nom["Vendredi saint"], date(2027, 3, 26))
        self.assertEqual(par_nom["Lundi de Pâques"], date(2027, 3, 29))
        self.assertEqual(par_nom["Ascension"], date(2027, 5, 6))
        self.assertEqual(par_nom["Lundi de Pentecôte"], date(2027, 5, 17))

    def test_dates_fixes(self):
        par_nom = {f["nom"]: f["date"] for f in JF.jours_feries(2027)}
        self.assertEqual(par_nom["Jour de l'an"], date(2027, 1, 1))
        self.assertEqual(par_nom["Fête nationale"], date(2027, 7, 14))
        self.assertEqual(par_nom["Noël"], date(2027, 12, 25))

    def test_chaque_ferie_porte_un_nom_lisible(self):
        for f in JF.jours_feries(2027, droit_local=True):
            self.assertTrue(f["nom"].strip())
            self.assertNotIn("_", f["nom"])


class TestLignesDeFermeture(unittest.TestCase):
    """Les fériés sortent prêts à insérer, avec la portée et le mode qui conviennent."""

    def test_une_ligne_par_ferie_sur_un_seul_jour(self):
        lignes = JF.fermetures_feriees(2027)
        self.assertEqual(len(lignes), 11)
        for l in lignes:
            self.assertEqual(l["date_debut"], l["date_fin"])

    def test_portee_etablissement_et_mode_decompte_par_defaut(self):
        for l in JF.fermetures_feriees(2027):
            self.assertEqual(l["portee"], "institution")
            self.assertEqual(l["mode"], "decompte")
            self.assertIsNone(l["site_id"])
            self.assertEqual(l["ouverture"], 0)

    def test_l_origine_permet_de_regenerer_sans_ecraser_les_saisies(self):
        for l in JF.fermetures_feriees(2027):
            self.assertEqual(l["source"], "ferie")

    def test_le_mode_et_la_portee_se_choisissent(self):
        lignes = JF.fermetures_feriees(2027, mode="non_decompte", portee="site")
        self.assertTrue(all(l["mode"] == "non_decompte" for l in lignes))
        self.assertTrue(all(l["portee"] == "site" for l in lignes))

    def test_le_motif_reprend_le_nom_du_ferie(self):
        motifs = {l["motif"] for l in JF.fermetures_feriees(2027)}
        self.assertIn("Fête du Travail", motifs)
        self.assertIn("Toussaint", motifs)


class TestCompatibiliteAvecLeCalculDesRetours(unittest.TestCase):
    """Les lignes produites doivent se comporter comme des fermetures ordinaires."""

    def test_les_feries_generes_allongent_le_pret_d_autant_de_jours(self):
        from services import fermetures as F
        lignes = [dict(l, id=i + 1) for i, l in enumerate(JF.fermetures_feriees(2027))]
        # Prêt de trois semaines au 3 mai 2027 : l'Ascension le 6, la Victoire de
        # 1945 le 8 et le lundi de Pentecôte le 17 tombent dans la période, cette
        # dernière parce que l'échéance a déjà reculé de deux jours.
        r = F.date_de_retour(date(2027, 5, 3), 21, fermetures=lignes,
                             jours_fermes_hebdo=set(), site_id=1, reseau_id=None)
        self.assertEqual(r["jours_ajoutes"], 3)
        self.assertEqual(r["date"], date(2027, 5, 27))
        self.assertEqual(r["regle"], "decompte")

    def test_un_ferie_hors_periode_ne_change_rien(self):
        from services import fermetures as F
        lignes = [dict(l, id=i + 1) for i, l in enumerate(JF.fermetures_feriees(2027))]
        r = F.date_de_retour(date(2027, 2, 1), 21, fermetures=lignes,
                             jours_fermes_hebdo=set(), site_id=1, reseau_id=None)
        self.assertEqual(r["jours_ajoutes"], 0)
        self.assertEqual(r["date"], date(2027, 2, 22))


if __name__ == "__main__":
    unittest.main()
