"""Tests des calendriers de fermeture et du calcul des dates de retour.

Sans base. Une date de retour fausse se voit au comptoir et se discute avec le
lecteur : ce sont la règle de préséance entre niveaux et le traitement du jour
fermé qui sont vérifiés ici.

Usage :
    python -m unittest test_fermetures.py
"""

import unittest
from datetime import date

from services import fermetures as F


def fermeture(identifiant, debut, fin, portee="site", mode="non_decompte",
              site_id=1, reseau_id=None, retour_fixe=None, motif=""):
    return {"id": identifiant, "date_debut": debut, "date_fin": fin, "portee": portee,
            "mode": mode, "site_id": site_id, "reseau_id": reseau_id,
            "date_retour_fixe": retour_fixe, "motif": motif}


class TestPreseanceDesNiveaux(unittest.TestCase):
    """Le niveau le plus fin l'emporte : un site ouvert peut le déclarer."""

    def test_fermeture_d_institution_vaut_pour_tous_les_sites(self):
        f = [fermeture(1, "2027-05-01", "2027-05-01", portee="institution", site_id=None)]
        self.assertIsNotNone(F.fermeture_applicable(f, site_id=7, reseau_id=2,
                                                    jour=date(2027, 5, 1)))

    def test_fermeture_de_reseau_ne_vaut_que_pour_ses_sites(self):
        f = [fermeture(1, "2027-05-03", "2027-05-03", portee="reseau", reseau_id=2)]
        self.assertIsNotNone(F.fermeture_applicable(f, 7, 2, date(2027, 5, 3)))
        self.assertIsNone(F.fermeture_applicable(f, 7, 3, date(2027, 5, 3)))

    def test_fermeture_de_site_ne_vaut_que_pour_lui(self):
        f = [fermeture(1, "2027-05-03", "2027-05-03", site_id=7)]
        self.assertIsNotNone(F.fermeture_applicable(f, 7, 2, date(2027, 5, 3)))
        self.assertIsNone(F.fermeture_applicable(f, 8, 2, date(2027, 5, 3)))

    def test_le_niveau_le_plus_fin_l_emporte(self):
        f = [fermeture(1, "2027-08-01", "2027-08-31", portee="institution",
                       mode="non_decompte", site_id=None),
             fermeture(2, "2027-08-10", "2027-08-10", portee="site", site_id=7,
                       mode="decompte")]
        applicable = F.fermeture_applicable(f, 7, 2, date(2027, 8, 10))
        self.assertEqual(applicable["id"], 2)
        self.assertEqual(applicable["mode"], "decompte")

    def test_hors_periode_rien_ne_s_applique(self):
        f = [fermeture(1, "2027-05-01", "2027-05-05")]
        self.assertIsNone(F.fermeture_applicable(f, 1, None, date(2027, 5, 6)))

    def test_aucune_fermeture_declaree(self):
        self.assertIsNone(F.fermeture_applicable([], 1, None, date(2027, 5, 1)))


class TestJourFerme(unittest.TestCase):

    def test_jour_de_fermeture_hebdomadaire(self):
        # 7 = dimanche
        self.assertTrue(F.jour_ferme([], {7}, 1, None, date(2027, 5, 2)))

    def test_jour_ouvert_sans_fermeture(self):
        self.assertFalse(F.jour_ferme([], {7}, 1, None, date(2027, 5, 3)))

    def test_fermeture_exceptionnelle_un_jour_ouvrable(self):
        f = [fermeture(1, "2027-05-03", "2027-05-03")]
        self.assertTrue(F.jour_ferme(f, {7}, 1, None, date(2027, 5, 3)))


class TestDateDeRetour(unittest.TestCase):

    def test_sans_fermeture_la_duree_s_applique(self):
        r = F.date_de_retour(date(2027, 3, 1), 21, fermetures=[], jours_fermes_hebdo=set(),
                             site_id=1, reseau_id=None)
        self.assertEqual(r["date"], date(2027, 3, 22))
        self.assertEqual(r["regle"], "aucune")

    def test_un_jour_ferie_decompte_allonge_le_pret(self):
        # Sans décompte, le lecteur perdrait une journée d'emprunt.
        f = [fermeture(1, "2027-03-10", "2027-03-10", portee="institution",
                       mode="decompte", site_id=None)]
        r = F.date_de_retour(date(2027, 3, 1), 21, fermetures=f, jours_fermes_hebdo=set(),
                             site_id=1, reseau_id=None)
        self.assertEqual(r["date"], date(2027, 3, 23))
        self.assertEqual(r["jours_ajoutes"], 1)
        self.assertEqual(r["regle"], "decompte")

    def test_une_fermeture_longue_non_decomptee_n_allonge_rien(self):
        # Sans cette distinction, tous les prêts de juin s'allongeraient de trois semaines.
        f = [fermeture(1, "2027-08-01", "2027-08-21", portee="institution",
                       mode="non_decompte", site_id=None)]
        r = F.date_de_retour(date(2027, 7, 20), 21, fermetures=f, jours_fermes_hebdo=set(),
                             site_id=1, reseau_id=None)
        self.assertEqual(r["jours_ajoutes"], 0)
        # L'échéance tombe pendant la fermeture : elle glisse au premier jour ouvert.
        self.assertEqual(r["date"], date(2027, 8, 22))
        self.assertEqual(r["regle"], "glissement")

    def test_date_de_retour_fixe_prevaut(self):
        f = [fermeture(1, "2027-06-25", "2027-08-25", portee="institution",
                       mode="retour_fixe", site_id=None, retour_fixe="2027-09-05",
                       motif="Congés d'été")]
        r = F.date_de_retour(date(2027, 6, 20), 21, fermetures=f, jours_fermes_hebdo=set(),
                             site_id=1, reseau_id=None)
        self.assertEqual(r["date"], date(2027, 9, 5))
        self.assertEqual(r["regle"], "retour_fixe")
        self.assertEqual(r["motif"], "Congés d'été")

    def test_l_echeance_glisse_au_prochain_jour_d_ouverture(self):
        # 2027-03-21 est un dimanche.
        r = F.date_de_retour(date(2027, 2, 28), 21, fermetures=[], jours_fermes_hebdo={7},
                             site_id=1, reseau_id=None)
        self.assertEqual(r["date"], date(2027, 3, 22))
        self.assertEqual(r["jours_glisses"], 1)

    def test_la_regle_est_toujours_rendue(self):
        r = F.date_de_retour(date(2027, 3, 1), 14, fermetures=[], jours_fermes_hebdo=set(),
                             site_id=1, reseau_id=None)
        self.assertIn("regle", r)

    def test_le_calcul_ne_boucle_pas_indefiniment(self):
        # Un établissement dont toutes les fermetures se chevauchent ne doit pas
        # provoquer une boucle sans fin.
        f = [fermeture(1, "2027-01-01", "2030-01-01", portee="institution", site_id=None)]
        r = F.date_de_retour(date(2027, 3, 1), 21, fermetures=f, jours_fermes_hebdo=set(),
                             site_id=1, reseau_id=None)
        self.assertIsInstance(r["date"], date)


class TestReportEnMasse(unittest.TestCase):

    PRETS = [
        {"id": 1, "date_retour_prevue": "2027-03-15"},
        {"id": 2, "date_retour_prevue": "2027-03-20"},
        {"id": 3, "date_retour_prevue": "2027-04-02"},
    ]

    def test_seuls_les_prets_de_la_periode_sont_touches(self):
        touches = F.prets_a_reporter(self.PRETS, date(2027, 3, 14), date(2027, 3, 21),
                                     date(2027, 3, 30))
        self.assertEqual([t["id"] for t in touches], [1, 2])

    def test_l_ancienne_date_est_conservee(self):
        touches = F.prets_a_reporter(self.PRETS, date(2027, 3, 14), date(2027, 3, 21),
                                     date(2027, 3, 30))
        self.assertEqual(touches[0]["ancienne_date"], date(2027, 3, 15))
        self.assertEqual(touches[0]["nouvelle_date"], date(2027, 3, 30))

    def test_aucun_pret_dans_la_periode(self):
        self.assertEqual(F.prets_a_reporter(self.PRETS, date(2027, 5, 1), date(2027, 5, 2),
                                            date(2027, 5, 10)), [])

    def test_liste_vide(self):
        self.assertEqual(F.prets_a_reporter([], date(2027, 5, 1), date(2027, 5, 2),
                                            date(2027, 5, 10)), [])


class TestVocabulaire(unittest.TestCase):

    def test_trois_portees_du_plus_general_au_plus_fin(self):
        self.assertEqual(F.PORTEES, ("institution", "reseau", "site"))

    def test_trois_modes_documentes(self):
        self.assertEqual(set(F.MODES), {"decompte", "non_decompte", "retour_fixe"})
        for libelle in F.MODES.values():
            self.assertGreater(len(libelle), 20)

    def test_deux_origines_documentees(self):
        self.assertEqual(set(F.SOURCES), {"saisie", "ferie"})


def derogation(identifiant, debut, fin, site_id=1, motif=""):
    """Ligne de site déclarant que la bibliothèque ouvre malgré une fermeture plus large."""
    f = fermeture(identifiant, debut, fin, portee="site", site_id=site_id, motif=motif)
    f["ouverture"] = 1
    return f


class TestDerogationDOuverture(unittest.TestCase):
    """Une bibliothèque peut s'écarter d'une fermeture commune à l'établissement."""

    FERMETURE_COMMUNE = fermeture(1, "2027-12-20", "2027-12-31", portee="institution",
                                  site_id=None, motif="Fermeture de fin d'année")

    def test_sans_derogation_la_fermeture_commune_ferme_le_site(self):
        self.assertTrue(F.jour_ferme([self.FERMETURE_COMMUNE], set(), 7, 2,
                                     date(2027, 12, 24)))

    def test_la_derogation_rouvre_la_bibliotheque(self):
        f = [self.FERMETURE_COMMUNE, derogation(2, "2027-12-27", "2027-12-31", site_id=7)]
        self.assertTrue(F.jour_ferme(f, set(), 7, 2, date(2027, 12, 24)))
        self.assertFalse(F.jour_ferme(f, set(), 7, 2, date(2027, 12, 28)))

    def test_la_derogation_ne_vaut_que_pour_son_site(self):
        f = [self.FERMETURE_COMMUNE, derogation(2, "2027-12-27", "2027-12-31", site_id=7)]
        self.assertTrue(F.jour_ferme(f, set(), 8, 2, date(2027, 12, 28)))

    def test_la_derogation_l_emporte_sur_l_horaire_hebdomadaire(self):
        # Une permanence de dimanche en période d'examens : sans cela, la
        # dérogation serait inutilisable là où elle sert le plus.
        f = [derogation(1, "2027-05-16", "2027-05-16", site_id=7)]
        self.assertFalse(F.jour_ferme(f, {7}, 7, 2, date(2027, 5, 16)))
        self.assertTrue(F.jour_ferme(f, {7}, 7, 2, date(2027, 5, 23)))

    def test_une_derogation_ne_se_decompte_pas(self):
        f = [fermeture(1, "2027-03-10", "2027-03-10", portee="institution", site_id=None,
                       mode="decompte"),
             derogation(2, "2027-03-10", "2027-03-10", site_id=7)]
        r = F.date_de_retour(date(2027, 3, 1), 21, fermetures=f, jours_fermes_hebdo=set(),
                             site_id=7, reseau_id=2)
        self.assertEqual(r["jours_ajoutes"], 0)
        self.assertEqual(r["date"], date(2027, 3, 22))

    def test_une_derogation_annule_le_retour_fixe_herite(self):
        f = [fermeture(1, "2027-06-20", "2027-07-10", portee="institution", site_id=None,
                       mode="retour_fixe", retour_fixe="2027-09-05"),
             derogation(2, "2027-06-20", "2027-07-10", site_id=7)]
        r = F.date_de_retour(date(2027, 6, 15), 21, fermetures=f, jours_fermes_hebdo=set(),
                             site_id=7, reseau_id=2)
        self.assertEqual(r["date"], date(2027, 7, 6))
        self.assertEqual(r["regle"], "aucune")

    def test_le_retour_fixe_rend_aussi_le_compte_des_jours_glisses(self):
        # Le contrat de retour est le même sur toutes les branches : un appelant
        # ne doit pas avoir à connaître la règle appliquée pour lire la réponse.
        f = [fermeture(1, "2027-06-20", "2027-07-10", portee="institution", site_id=None,
                       mode="retour_fixe", retour_fixe="2027-09-05")]
        r = F.date_de_retour(date(2027, 6, 15), 21, fermetures=f, jours_fermes_hebdo=set(),
                             site_id=7, reseau_id=2)
        self.assertEqual(r["regle"], "retour_fixe")
        self.assertEqual(r["jours_glisses"], 0)


class TestVueHeritage(unittest.TestCase):
    """L'écran d'une bibliothèque doit dire d'où vient chaque ligne de son calendrier."""

    COMMUNE = fermeture(1, "2027-12-20", "2027-12-31", portee="institution", site_id=None)
    CAMPUS = fermeture(2, "2027-11-02", "2027-11-03", portee="reseau", reseau_id=2)
    LOCALE = fermeture(3, "2027-09-01", "2027-09-02", portee="site", site_id=7)
    AUTRE_SITE = fermeture(4, "2027-09-01", "2027-09-02", portee="site", site_id=8)
    AUTRE_RESEAU = fermeture(5, "2027-11-02", "2027-11-03", portee="reseau", reseau_id=3)

    def _vue(self, site_id=7, reseau_id=2):
        return F.vue_heritage([self.COMMUNE, self.CAMPUS, self.LOCALE,
                               self.AUTRE_SITE, self.AUTRE_RESEAU], site_id, reseau_id)

    def test_seules_les_lignes_qui_concernent_le_site_remontent(self):
        self.assertEqual([f["id"] for f in self._vue()], [3, 2, 1])

    def test_les_lignes_heritees_sont_marquees(self):
        vue = {f["id"]: f for f in self._vue()}
        self.assertTrue(vue[1]["heritee"])
        self.assertTrue(vue[2]["heritee"])
        self.assertFalse(vue[3]["heritee"])

    def test_seule_la_ligne_du_site_se_modifie_sur_place(self):
        vue = {f["id"]: f for f in self._vue()}
        self.assertFalse(vue[1]["modifiable_ici"])
        self.assertTrue(vue[3]["modifiable_ici"])

    def test_une_derogation_est_signalee_sur_la_ligne_heritee(self):
        d = derogation(9, "2027-12-24", "2027-12-26", site_id=7)
        vue = {f["id"]: f for f in F.vue_heritage([self.COMMUNE, d], 7, 2)}
        self.assertEqual(vue[1]["couverte_par"], [9])
        self.assertTrue(vue[9]["derogation"])

    def test_une_derogation_hors_periode_ne_couvre_rien(self):
        d = derogation(9, "2027-01-02", "2027-01-03", site_id=7)
        vue = {f["id"]: f for f in F.vue_heritage([self.COMMUNE, d], 7, 2)}
        self.assertEqual(vue[1]["couverte_par"], [])

    def test_un_site_sans_reseau_ne_voit_pas_les_fermetures_de_campus(self):
        self.assertEqual([f["id"] for f in self._vue(site_id=7, reseau_id=None)], [3, 1])


if __name__ == "__main__":
    unittest.main()
