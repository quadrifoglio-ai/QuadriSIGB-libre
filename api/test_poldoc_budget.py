"""Tests des règles de gestion des crédits budgétaires.

Sans base : ce qui est vérifié ici, ce sont les décisions prises avant toute
écriture — refuser un transfert qui déséquilibrerait une enveloppe, rejeter une
ligne de fichier plutôt que de la deviner, interdire l'ouverture d'un exercice
trop en avance sur sa période fiscale.

Usage :
    python -m unittest test_poldoc_budget.py
"""

import sys
import types
import unittest
from datetime import date

sys.modules.setdefault("db", types.SimpleNamespace(get_db_connection=lambda: None,
                                                   get_db=lambda: None))

from services import poldoc_budget as B  # noqa: E402


def enveloppe(eid, nom, montant=1000.0, annee=2026, devise="EUR", parent_id=None):
    return {"id": eid, "nom": nom, "montant_cible": montant, "annee": annee,
            "devise": devise, "parent_id": parent_id}


# ── Devises ──────────────────────────────────────────────────────────────────

class TestDevise(unittest.TestCase):

    def test_le_code_est_mis_en_majuscules(self):
        self.assertEqual(B.normaliser_devise("usd"), "USD")

    def test_une_saisie_vide_prend_le_defaut(self):
        self.assertEqual(B.normaliser_devise(""), "EUR")
        self.assertEqual(B.normaliser_devise(None, defaut="CHF"), "CHF")

    def test_un_code_hors_liste_reste_accepte(self):
        self.assertEqual(B.normaliser_devise("TND"), "TND")

    def test_un_code_manifestement_faux_est_refuse(self):
        with self.assertRaises(ValueError):
            B.normaliser_devise("euros")
        with self.assertRaises(ValueError):
            B.normaliser_devise("E1R")


# ── Lecture des montants ─────────────────────────────────────────────────────

class TestLectureDesMontants(unittest.TestCase):

    def test_les_ecritures_francaises_et_anglaises_se_lisent(self):
        self.assertEqual(B.lire_montant("1 234,56"), 1234.56)
        self.assertEqual(B.lire_montant("1234.56"), 1234.56)
        self.assertEqual(B.lire_montant("1,234.56"), 1234.56)
        self.assertEqual(B.lire_montant("1.234,56"), 1234.56)

    def test_l_espace_insecable_et_le_symbole_ne_genent_pas(self):
        self.assertEqual(B.lire_montant("12 500 €"), 12500.0)
        self.assertEqual(B.lire_montant("12500 EUR"), 12500.0)

    def test_le_negatif_est_conserve(self):
        self.assertEqual(B.lire_montant("-250,50"), -250.5)

    def test_un_montant_illisible_leve_plutot_que_de_valoir_zero(self):
        with self.assertRaises(ValueError):
            B.lire_montant("à revoir")
        with self.assertRaises(ValueError):
            B.lire_montant("")


# ── Transfert de crédits ─────────────────────────────────────────────────────

class TestTransfert(unittest.TestCase):

    def setUp(self):
        self.source = enveloppe(1, "Droit", 5000)
        self.cible = enveloppe(2, "Sciences", 2000)

    def test_un_transfert_finance_passe(self):
        self.assertIsNone(B.motif_de_refus_transfert(
            self.source, self.cible, 500, "Redéploiement décidé en commission", 4000))

    def test_la_note_de_transaction_est_obligatoire(self):
        motif = B.motif_de_refus_transfert(self.source, self.cible, 500, "   ", 4000)
        self.assertIn("note de transaction", motif)

    def test_le_montant_doit_etre_positif(self):
        self.assertIn("strictement positif",
                      B.motif_de_refus_transfert(self.source, self.cible, 0, "note", 4000))
        self.assertIn("strictement positif",
                      B.motif_de_refus_transfert(self.source, self.cible, -10, "note", 4000))

    def test_le_disponible_borne_le_transfert_pas_la_dotation(self):
        # Dotation 5000, mais 4200 déjà dépensés ou engagés : 900 ne passent pas.
        motif = B.motif_de_refus_transfert(self.source, self.cible, 900, "note", 800)
        self.assertIn("800.00", motif)
        self.assertIn("900.00", motif)

    def test_deux_devises_differentes_sont_refusees_sans_taux_invente(self):
        motif = B.motif_de_refus_transfert(
            self.source, enveloppe(2, "Revues US", 2000, devise="USD"), 500, "note", 4000)
        self.assertIn("USD", motif)
        self.assertIn("taux de change", motif)

    def test_deux_exercices_differents_sont_refuses(self):
        motif = B.motif_de_refus_transfert(
            self.source, enveloppe(2, "Sciences", 2000, annee=2027), 500, "note", 4000)
        self.assertIn("2027", motif)

    def test_une_enveloppe_ne_se_transfere_pas_vers_elle_meme(self):
        self.assertIn("même enveloppe",
                      B.motif_de_refus_transfert(self.source, self.source, 100, "note", 4000))

    def test_un_exercice_clos_refuse_le_mouvement(self):
        motif = B.motif_de_refus_transfert(self.source, self.cible, 100, "note", 4000,
                                           statut_exercice="clos")
        self.assertIn("clos", motif)


class TestContrepassation(unittest.TestCase):

    def setUp(self):
        self.mouvement = {"id": 7, "annee": 2026, "montant": 500.0, "devise": "EUR",
                          "annule_le": None}

    def test_un_mouvement_intact_se_contrepasse(self):
        self.assertIsNone(B.motif_de_refus_annulation(self.mouvement, disponible_cible=900))

    def test_un_mouvement_deja_contrepasse_ne_se_reprend_pas(self):
        self.mouvement["annule_le"] = "2026-03-02T10:00:00"
        self.assertIn("déjà été contrepassé", B.motif_de_refus_annulation(self.mouvement))

    def test_on_ne_reprend_pas_des_credits_deja_consommes(self):
        motif = B.motif_de_refus_annulation(self.mouvement, disponible_cible=120)
        self.assertIn("120.00", motif)
        self.assertIn("500.00", motif)


# ── Lecture d'un fichier de crédits ──────────────────────────────────────────

CSV_SIMPLE = (
    "Enveloppe;Montant;Devise;Note\r\n"
    "Droit;12 000,00;EUR;Dotation initiale\r\n"
    "Sciences;8 500,50;;Dotation initiale\r\n"
).encode("utf-8")


class TestLectureDuTableur(unittest.TestCase):

    def test_le_csv_a_point_virgule_se_lit(self):
        entetes, lignes = B.analyser_tableur(CSV_SIMPLE, "credits.csv")
        self.assertEqual(entetes, ["enveloppe", "montant", "devise", "note"])
        self.assertEqual(len(lignes), 2)
        self.assertEqual(lignes[0]["_ligne"], 2)
        self.assertEqual(lignes[0]["enveloppe"], "Droit")

    def test_le_csv_a_virgule_se_lit_aussi(self):
        contenu = b"enveloppe,montant\nDroit,1000\n"
        _entetes, lignes = B.analyser_tableur(contenu, "credits.csv")
        self.assertEqual(lignes[0]["montant"], "1000")

    def test_les_entetes_accentues_sont_ramenes_a_leur_forme_canonique(self):
        self.assertEqual(B.normaliser_entete("Année"), "annee")
        self.assertEqual(B.normaliser_entete("Ligne budgétaire"), "enveloppe")
        self.assertEqual(B.normaliser_entete("  MONTANT  "), "montant")

    def test_un_fichier_sans_colonne_enveloppe_est_refuse_en_disant_pourquoi(self):
        with self.assertRaises(ValueError) as ctx:
            B.analyser_tableur(b"compte;valeur\nDroit;10\n", "x.csv")
        self.assertIn("montant", str(ctx.exception))

    def test_le_format_xls_binaire_est_refuse_avec_la_marche_a_suivre(self):
        with self.assertRaises(ValueError) as ctx:
            B.lire_tableur(b"\xd0\xcf", "credits.xls")
        self.assertIn(".xlsx", str(ctx.exception))

    def test_l_encodage_windows_ne_fait_pas_echouer_la_lecture(self):
        contenu = "enveloppe;montant\nLittérature;10\n".encode("cp1252")
        _entetes, lignes = B.analyser_tableur(contenu, "credits.csv")
        self.assertEqual(lignes[0]["enveloppe"], "Littérature")


class TestPreparationDuChargement(unittest.TestCase):

    def setUp(self):
        self.enveloppes = [
            enveloppe(1, "Droit", 1000),
            enveloppe(2, "Sciences", 2000),
            enveloppe(3, "Monographies", 300, parent_id=1),
            enveloppe(4, "Monographies", 400, parent_id=2),
            enveloppe(5, "Revues américaines", 0, devise="USD"),
        ]

    def prepare(self, lignes, **kw):
        return B.preparer_chargement(lignes, self.enveloppes, 2026, **kw)

    def test_le_mode_remplacer_fixe_la_dotation(self):
        operations, rejets = self.prepare([{"_ligne": 2, "enveloppe": "Droit", "montant": "5000"}])
        self.assertEqual(rejets, [])
        self.assertEqual(operations[0]["avant"], 1000)
        self.assertEqual(operations[0]["apres"], 5000)
        self.assertEqual(operations[0]["delta"], 4000)

    def test_le_mode_ajouter_cumule(self):
        operations, _ = self.prepare([{"_ligne": 2, "enveloppe": "Droit", "montant": "250"}],
                                     mode_defaut="ajouter")
        self.assertEqual(operations[0]["apres"], 1250)

    def test_le_nom_inconnu_est_rejete_avec_son_numero_de_ligne(self):
        _operations, rejets = self.prepare([{"_ligne": 4, "enveloppe": "Théologie", "montant": "10"}])
        self.assertEqual(rejets[0]["ligne"], 4)
        self.assertIn("Théologie", rejets[0]["motif"])

    def test_un_nom_ambigu_est_rejete_au_lieu_d_etre_devine(self):
        _operations, rejets = self.prepare([{"_ligne": 2, "enveloppe": "Monographies", "montant": "10"}])
        self.assertIn("2 enveloppes", rejets[0]["motif"])
        self.assertIn("chemin complet", rejets[0]["motif"])

    def test_le_chemin_complet_leve_l_ambiguite(self):
        operations, rejets = self.prepare(
            [{"_ligne": 2, "enveloppe": "Droit > Monographies", "montant": "900"}])
        self.assertEqual(rejets, [])
        self.assertEqual(operations[0]["enveloppe_id"], 3)

    def test_le_rapprochement_ignore_la_casse_et_les_accents(self):
        operations, rejets = self.prepare(
            [{"_ligne": 2, "enveloppe": "revues americaines", "montant": "100", "devise": "USD"}])
        self.assertEqual(rejets, [])
        self.assertEqual(operations[0]["enveloppe_id"], 5)

    def test_une_devise_qui_ne_correspond_pas_a_l_enveloppe_est_rejetee(self):
        _operations, rejets = self.prepare(
            [{"_ligne": 2, "enveloppe": "Droit", "montant": "100", "devise": "USD"}])
        self.assertIn("USD", rejets[0]["motif"])
        self.assertIn("EUR", rejets[0]["motif"])

    def test_un_montant_illisible_est_rejete_pas_arrondi_a_zero(self):
        _operations, rejets = self.prepare([{"_ligne": 2, "enveloppe": "Droit", "montant": "à voir"}])
        self.assertIn("illisible", rejets[0]["motif"])

    def test_deux_lignes_sur_la_meme_enveloppe_sont_signalees(self):
        operations, rejets = self.prepare([
            {"_ligne": 2, "enveloppe": "Droit", "montant": "100"},
            {"_ligne": 3, "enveloppe": "Droit", "montant": "200"},
        ])
        self.assertEqual(len(operations), 1)
        self.assertIn("ligne 2", rejets[0]["motif"])

    def test_une_ligne_visant_un_autre_exercice_est_ecartee(self):
        _operations, rejets = self.prepare(
            [{"_ligne": 2, "enveloppe": "Droit", "montant": "100", "annee": "2027"}])
        self.assertIn("2027", rejets[0]["motif"])

    def test_un_exercice_clos_refuse_le_chargement_ligne_a_ligne(self):
        _operations, rejets = self.prepare([{"_ligne": 2, "enveloppe": "Droit", "montant": "100"}],
                                           statuts_exercices={2026: "clos"})
        self.assertIn("clos", rejets[0]["motif"])

    def test_une_dotation_negative_est_refusee(self):
        _operations, rejets = self.prepare(
            [{"_ligne": 2, "enveloppe": "Droit", "montant": "-5000", "mode": "ajouter"}])
        self.assertIn("n'a pas de sens", rejets[0]["motif"])

    def test_le_rapport_de_rejets_sort_au_format_tableur(self):
        _operations, rejets = self.prepare([{"_ligne": 2, "enveloppe": "Théologie", "montant": "10"}])
        csv = B.rapport_csv(rejets)
        self.assertIn("Motif du rejet", csv)
        self.assertIn("Théologie", csv)
        self.assertTrue(csv.startswith("﻿"))


# ── Exercices ────────────────────────────────────────────────────────────────

def exercice(annee=2027, statut="prepare", debut=None, anticipation=None):
    debut = debut or f"{annee}-01-01"
    return {"annee": annee, "statut": statut, "date_debut": debut,
            "date_fin": f"{annee}-12-31", "devise": "EUR",
            "ouverture_anticipee_jours": anticipation}


class TestOuvertureDExercice(unittest.TestCase):

    def test_l_ouverture_est_possible_dans_la_fenetre_d_anticipation(self):
        self.assertIsNone(B.motif_de_refus_ouverture(
            exercice(2027), aujourdhui=date(2026, 12, 10), jours_anticipation=30,
            nb_enveloppes=12))

    def test_l_ouverture_trop_en_avance_est_refusee_en_donnant_la_date(self):
        motif = B.motif_de_refus_ouverture(
            exercice(2027), aujourdhui=date(2026, 9, 1), jours_anticipation=30,
            nb_enveloppes=12)
        self.assertIn("02/12/2026", motif)

    def test_la_fenetre_se_surcharge_exercice_par_exercice(self):
        self.assertIsNone(B.motif_de_refus_ouverture(
            exercice(2027, anticipation=180), aujourdhui=date(2026, 9, 1),
            jours_anticipation=30, nb_enveloppes=12))

    def test_une_fenetre_nulle_interdit_toute_anticipation(self):
        motif = B.motif_de_refus_ouverture(
            exercice(2027, anticipation=0), aujourdhui=date(2026, 12, 31),
            nb_enveloppes=1)
        self.assertIn("01/01/2027", motif)

    def test_l_administrateur_general_peut_forcer_la_date(self):
        self.assertIsNone(B.motif_de_refus_ouverture(
            exercice(2027), aujourdhui=date(2026, 1, 1), nb_enveloppes=3, force=True))

    def test_forcer_ne_leve_pas_les_autres_regles(self):
        self.assertIn("déjà ouvert", B.motif_de_refus_ouverture(
            exercice(2027, statut="ouvert"), aujourdhui=date(2026, 1, 1), force=True))
        self.assertIn("aucune enveloppe", B.motif_de_refus_ouverture(
            exercice(2027), aujourdhui=date(2026, 12, 20), nb_enveloppes=0, force=True))

    def test_un_exercice_archive_se_desarchive_avant_tout(self):
        self.assertIn("Désarchivez",
                      B.motif_de_refus_ouverture(exercice(2025, statut="archive")))


class TestClotureEtArchivage(unittest.TestCase):

    def test_un_exercice_sans_engagement_se_clot(self):
        self.assertIsNone(B.motif_de_refus_cloture(exercice(2026, statut="ouvert"), engage=0))

    def test_les_engagements_non_soldes_bloquent_la_cloture(self):
        motif = B.motif_de_refus_cloture(exercice(2026, statut="ouvert"), engage=3200.0)
        self.assertIn("3200.00", motif)

    def test_l_administrateur_general_peut_clore_malgre_les_engagements(self):
        self.assertIsNone(B.motif_de_refus_cloture(
            exercice(2026, statut="ouvert"), engage=3200.0, force=True))

    def test_un_exercice_jamais_ouvert_n_a_rien_a_clore(self):
        self.assertIn("jamais été ouvert",
                      B.motif_de_refus_cloture(exercice(2027, statut="prepare")))

    def test_seul_un_exercice_clos_s_archive(self):
        self.assertIsNone(B.motif_de_refus_archivage(exercice(2025, statut="clos")))
        self.assertIn("Seul un exercice clos",
                      B.motif_de_refus_archivage(exercice(2026, statut="ouvert")))

    def test_l_ecriture_est_bloquee_sur_un_exercice_clos_ou_archive(self):
        self.assertIn("clos", B.motif_de_refus_ecriture(exercice(2025, statut="clos")))
        self.assertIn("reconductibles", B.motif_de_refus_ecriture(exercice(2024, statut="archive")))

    def test_l_ecriture_reste_libre_sur_un_exercice_prepare_ou_ouvert(self):
        self.assertIsNone(B.motif_de_refus_ecriture(exercice(2027, statut="prepare")))
        self.assertIsNone(B.motif_de_refus_ecriture(exercice(2026, statut="ouvert")))
        self.assertIsNone(B.motif_de_refus_ecriture(None))


class TestPeriodeFiscale(unittest.TestCase):

    def test_la_periode_par_defaut_suit_l_annee_civile(self):
        debut, fin = B.periode_par_defaut(2026)
        self.assertEqual((debut.isoformat(), fin.isoformat()), ("2026-01-01", "2026-12-31"))

    def test_une_periode_decalee_court_sur_douze_mois(self):
        debut, fin = B.periode_par_defaut(2026, debut_mois=9, debut_jour=1)
        self.assertEqual((debut.isoformat(), fin.isoformat()), ("2026-09-01", "2027-08-31"))


if __name__ == "__main__":
    unittest.main()
