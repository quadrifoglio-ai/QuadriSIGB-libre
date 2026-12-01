"""Tests des échanges de commande avec les fournisseurs et le système financier.

Sans réseau. Un libraire qui reçoit un message hors norme le rejette sans le
lire, et un refus pris pour un accord coûte une commande : ce sont les deux
erreurs que ces tests cherchent.

Usage :
    python -m unittest test_edi.py
"""

import unittest
from datetime import datetime

from services import edi as E


COMMANDE = {
    "numero": "CMD2026-0042",
    "date": "2026-07-31",
    "devise": "EUR",
    "taux_tva": 5.5,
    "fournisseur_code": "LIB001",
    "fournisseur_nom": "Librairie de l'Université",
    "imputation": "9812-DOC",
    "lignes": [
        {"isbn": "9782070408504", "titre": "Le Petit Prince", "quantite": 3,
         "prix_unitaire": 7.90},
        {"isbn": "9782020238113", "titre": "L'Ordre du discours", "quantite": 1,
         "prix_unitaire": 12.50, "imputation": "9813-REC"},
    ],
}


class TestMessageDeCommande(unittest.TestCase):

    def setUp(self):
        self.message = E.message_commande(COMMANDE, emetteur="3012345000019",
                                          destinataire="3098765000015",
                                          moment=datetime(2026, 7, 31, 14, 30))

    def test_enveloppe_et_en_tete(self):
        self.assertTrue(self.message.startswith("UNB+UNOC:3+"))
        self.assertIn("UNH+1+ORDERS:D:96A:UN:EAN008'", self.message)

    def test_le_numero_de_commande_est_porte(self):
        self.assertIn("CMD2026-0042", self.message)
        self.assertEqual(E.numero_de_commande(self.message), "CMD2026-0042")

    def test_la_date_est_au_format_de_la_norme(self):
        self.assertIn("DTM+137:20260731:102'", self.message)

    def test_une_ligne_par_article(self):
        self.assertEqual(self.message.count("\nLIN+"), 2)

    def test_identifiant_quantite_et_prix(self):
        self.assertIn("LIN+1++9782070408504:EN'", self.message)
        self.assertIn("QTY+21:3'", self.message)
        self.assertIn("PRI+AAA:7.90'", self.message)

    def test_le_total_est_calcule(self):
        # 3 × 7,90 + 1 × 12,50 = 36,20
        self.assertIn("MOA+86:36.20'", self.message)

    def test_le_compte_de_lignes_est_juste(self):
        self.assertIn("CNT+2:2'", self.message)

    def test_l_imputation_de_ligne_est_transmise(self):
        self.assertIn("RFF+ADE:9813-REC'", self.message)

    def test_les_deux_parties_sont_identifiees(self):
        self.assertIn("NAD+BY+3012345000019::9'", self.message)
        self.assertIn("NAD+SU+3098765000015::9'", self.message)

    def test_le_message_est_clos(self):
        self.assertIn("UNT+", self.message)
        self.assertTrue(self.message.rstrip().endswith("UNZ+1+1'"))

    def test_une_apostrophe_dans_un_titre_ne_casse_pas_le_message(self):
        # Sans neutralisation, elle fermerait le segment au milieu du titre.
        commande = {"numero": "C1", "date": "2026-01-05",
                    "lignes": [{"isbn": "1", "titre": "L'Étranger", "quantite": 1}]}
        message = E.message_commande(commande, emetteur="A", destinataire="B")
        self.assertIn("?'", message)
        self.assertEqual(len(E._decouper(message)), message.count("'") - message.count("?'"))

    def test_date_de_livraison_souhaitee_transmise_si_donnee(self):
        commande = {**COMMANDE, "date_livraison_souhaitee": "2026-09-01"}
        message = E.message_commande(commande, emetteur="A", destinataire="B")
        self.assertIn("DTM+2:20260901:102'", message)


class TestLectureDesReponses(unittest.TestCase):

    def test_commande_acceptee(self):
        reponse = ("UNB+UNOC:3+B+A+260731:1500+1'UNH+1+ORDRSP:D:96A:UN'"
                   "BGM+231+CMD2026-0042+29'UNT+3+1'UNZ+1+1'")
        lu = E.lire_reponse(reponse)
        self.assertEqual(lu["statut"], "acceptee")
        self.assertEqual(lu["commande"], "CMD2026-0042")

    def test_commande_rejetee_avec_motif(self):
        reponse = ("BGM+231+CMD2026-0042+27'"
                   "FTX+AAI+++Titre épuisé chez l'éditeur'")
        lu = E.lire_reponse(reponse)
        self.assertEqual(lu["statut"], "rejetee")
        self.assertEqual(lu["libelle"], "Commande rejetée")
        self.assertIn("Titre épuisé", lu["motifs"][0])

    def test_accuse_de_reception(self):
        self.assertEqual(E.lire_reponse("BGM+231+C1+9'")["statut"], "accusee")

    def test_commande_modifiee(self):
        self.assertEqual(E.lire_reponse("BGM+231+C1+4'")["statut"], "modifiee")

    def test_code_inconnu_remonte_sans_etre_range_de_force(self):
        # Prendre un code inconnu pour un accord coûterait une commande.
        lu = E.lire_reponse("BGM+231+C1+77'")
        self.assertEqual(lu["statut"], "a_examiner")
        self.assertEqual(lu["code"], "77")
        self.assertIn("77", lu["libelle"])

    def test_reponse_sans_code_reste_a_examiner(self):
        self.assertEqual(E.lire_reponse("BGM+231+C1'")["statut"], "a_examiner")

    def test_les_lignes_et_leurs_quantites_sont_lues(self):
        reponse = ("BGM+231+C1+4'"
                   "LIN+1++9782070408504:EN'QTY+21:2'FTX+AAI+++Deux exemplaires seulement'"
                   "LIN+2++9782020238113:EN'QTY+21:0'FTX+AAI+++Épuisé'")
        lu = E.lire_reponse(reponse)
        self.assertEqual(len(lu["lignes"]), 2)
        self.assertEqual(lu["lignes"][0]["quantite"], 2)
        self.assertEqual(lu["lignes"][0]["identifiant"], "9782070408504")
        self.assertEqual(lu["lignes"][1]["quantite"], 0)
        self.assertIn("Épuisé", lu["lignes"][1]["motifs"][0])

    def test_un_motif_de_ligne_ne_remonte_pas_au_message(self):
        lu = E.lire_reponse("BGM+231+C1+4'LIN+1++X:EN'FTX+AAI+++Retard fournisseur'")
        self.assertEqual(lu["motifs"], [])
        self.assertEqual(lu["lignes"][0]["motifs"], ["Retard fournisseur"])

    def test_message_vide_ne_leve_pas(self):
        lu = E.lire_reponse("")
        self.assertEqual(lu["statut"], "a_examiner")
        self.assertEqual(lu["lignes"], [])

    def test_aller_retour_sur_notre_propre_message(self):
        message = E.message_commande(COMMANDE, emetteur="A", destinataire="B")
        lu = E.lire_reponse(message)
        self.assertEqual(lu["commande"], "CMD2026-0042")
        self.assertEqual(len(lu["lignes"]), 2)


class TestBonPourLaFinance(unittest.TestCase):

    def setUp(self):
        self.bon = E.bon_pour_le_systeme_financier(COMMANDE)

    def test_les_montants_sont_calcules(self):
        self.assertEqual(self.bon["montant_ht"], 36.20)
        self.assertEqual(self.bon["montant_ttc"], 38.19)

    def test_l_exercice_est_deduit_de_la_date(self):
        self.assertEqual(self.bon["exercice"], 2026)

    def test_l_exercice_peut_etre_impose(self):
        self.assertEqual(E.bon_pour_le_systeme_financier(COMMANDE, exercice=2027)["exercice"],
                         2027)

    def test_chaque_ligne_porte_son_imputation(self):
        self.assertEqual(self.bon["lignes"][0]["imputation"], "9812-DOC")
        self.assertEqual(self.bon["lignes"][1]["imputation"], "9813-REC")

    def test_le_montant_de_ligne_tient_compte_de_la_quantite(self):
        self.assertEqual(self.bon["lignes"][0]["montant_ht"], 23.70)

    def test_le_fournisseur_est_identifie(self):
        self.assertEqual(self.bon["fournisseur"]["nom"], "Librairie de l'Université")

    def test_export_tableur(self):
        texte = E.bon_en_tableur(self.bon)
        self.assertIn("Exercice;Commande;Date", texte)
        self.assertIn("CMD2026-0042", texte)
        self.assertEqual(len(texte.strip().split("\n")), 3)


class TestAnnulation(unittest.TestCase):

    def test_l_annulation_porte_le_numero_et_le_motif(self):
        message = E.message_annulation(COMMANDE, emetteur="A", destinataire="B",
                                       motif="Crédits non reconduits")
        self.assertIn("CMD2026-0042", message)
        self.assertIn("Crédits non reconduits", message)

    def test_l_annulation_est_un_message_clos(self):
        message = E.message_annulation(COMMANDE, emetteur="A", destinataire="B")
        self.assertTrue(message.rstrip().endswith("UNZ+1+1'"))


if __name__ == "__main__":
    unittest.main()


FACTURE = ("UNB+UNOC:3+B+A+260731:1500+1'UNH+1+INVOIC:D:96A:UN:EAN008'"
           "BGM+380+FA2026-118+9'DTM+137:20260731:102'RFF+ON:CMD2026-0042'"
           "CUX+2:EUR:4'"
           "LIN+1++9782070408504:EN'QTY+47:3'PRI+AAA:7.90'MOA+203:23.70'"
           "LIN+2++9782020238113:EN'QTY+47:1'PRI+AAA:12.50'MOA+203:12.50'"
           "UNS+S'MOA+125:36.20'MOA+124:1.99'MOA+77:38.19'UNT+18+1'UNZ+1+1'")


class TestLectureDesFactures(unittest.TestCase):

    def setUp(self):
        self.facture = E.lire_facture(FACTURE)

    def test_le_numero_et_la_date_sont_lus(self):
        self.assertEqual(self.facture["numero"], "FA2026-118")
        self.assertEqual(self.facture["date"], "20260731")

    def test_la_commande_d_origine_est_retrouvee(self):
        self.assertEqual(self.facture["commande"], "CMD2026-0042")

    def test_une_facture_est_reperee_comme_telle(self):
        self.assertEqual(self.facture["type"], "facture")
        self.assertEqual(self.facture["sens"], 1)

    def test_un_avoir_inverse_le_sens(self):
        # Le prendre pour une facture doublerait la dépense au lieu de la réduire.
        avoir = E.lire_facture("BGM+381+AV2026-004+9'MOA+125:36.20'")
        self.assertEqual(avoir["type"], "avoir")
        self.assertEqual(avoir["sens"], -1)

    def test_type_inconnu_reste_a_examiner(self):
        pièce = E.lire_facture("BGM+999+X+9'")
        self.assertEqual(pièce["type"], "a_examiner")
        self.assertIn("999", pièce["libelle"])

    def test_les_montants_sont_ranges_par_qualificatif(self):
        self.assertEqual(self.facture["montants"]["total_ht"], 36.20)
        self.assertEqual(self.facture["montants"]["tva"], 1.99)
        self.assertEqual(self.facture["montants"]["total_ttc"], 38.19)

    def test_les_lignes_portent_quantite_prix_et_montant(self):
        self.assertEqual(len(self.facture["lignes"]), 2)
        self.assertEqual(self.facture["lignes"][0]["quantite"], 3)
        self.assertEqual(self.facture["lignes"][0]["prix_unitaire"], 7.90)
        self.assertEqual(self.facture["lignes"][0]["montant"], 23.70)

    def test_la_devise_est_lue(self):
        self.assertEqual(self.facture["devise"], "EUR")

    def test_message_vide_ne_leve_pas(self):
        self.assertEqual(E.lire_facture("")["lignes"], [])


class TestRapprochementDesFactures(unittest.TestCase):

    def test_facture_conforme(self):
        r = E.rapprocher_facture(E.lire_facture(FACTURE), COMMANDE)
        self.assertTrue(r["conforme"])
        self.assertEqual(r["ecarts"], [])
        self.assertEqual(r["ecart_total"], 0.0)

    def test_ecart_de_prix_signale(self):
        message = FACTURE.replace("PRI+AAA:7.90'", "PRI+AAA:8.90'")
        r = E.rapprocher_facture(E.lire_facture(message), COMMANDE)
        self.assertFalse(r["conforme"])
        self.assertEqual(r["ecarts"][0]["motif"], "prix")
        self.assertEqual(r["ecarts"][0]["attendu"], 7.90)

    def test_ecart_de_quantite_signale(self):
        message = FACTURE.replace("QTY+47:3'", "QTY+47:2'")
        r = E.rapprocher_facture(E.lire_facture(message), COMMANDE)
        self.assertEqual(r["ecarts"][0]["motif"], "quantite")

    def test_ligne_hors_commande_signalee(self):
        message = FACTURE + "LIN+3++9999999999999:EN'QTY+47:1'PRI+AAA:5.00'"
        r = E.rapprocher_facture(E.lire_facture(message), COMMANDE)
        self.assertIn("ligne_hors_commande", [e["motif"] for e in r["ecarts"]])

    def test_ligne_commandee_non_facturee_signalee(self):
        message = FACTURE.split("LIN+2")[0] + "UNS+S'MOA+125:23.70'"
        r = E.rapprocher_facture(E.lire_facture(message), COMMANDE)
        self.assertEqual(r["lignes_non_facturees"], ["9782020238113"])

    def test_un_avoir_vient_en_deduction(self):
        avoir = E.lire_facture("BGM+381+AV1+9'RFF+ON:CMD2026-0042'MOA+125:12.50'")
        r = E.rapprocher_facture(avoir, COMMANDE)
        self.assertEqual(r["montant_facture"], -12.50)
