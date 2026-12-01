"""Tests du paiement en ligne des droits de bibliothèque.

Sans réseau ni plateforme. Deux erreurs sont cherchées : accepter un encaissement
que la plateforme n'a pas confirmé, et calculer une empreinte que la plateforme
recalculera autrement, ce qui fait échouer tout paiement sans message clair.

Usage :
    python -m unittest test_paiement.py
"""

import unittest
from datetime import datetime

from services import paiement as P

SECRET = "secret-de-la-boutique"


class TestMontants(unittest.TestCase):

    def test_conversion_en_plus_petite_unite(self):
        self.assertEqual(P.montant_en_centimes(34.20), 3420)

    def test_arrondi_sans_derive_flottante(self):
        # 8,15 × 100 vaut 814,9999 en virgule flottante : sans arrondi, la
        # signature serait calculée sur 814 et la plateforme la rejetterait.
        self.assertEqual(P.montant_en_centimes(8.15), 815)
        self.assertEqual(P.montant_en_centimes("12.00"), 1200)

    def test_montant_nul(self):
        self.assertEqual(P.montant_en_centimes(0), 0)


class TestSignature(unittest.TestCase):

    def setUp(self):
        self.profil = P.PROFILS["generique_hmac"]
        self.donnees = {"boutique": "UNIV-VILLEBOURG", "reference": "INS-2027-000412",
                        "montant": "3400", "devise": "978"}

    def test_la_signature_est_reproductible(self):
        self.assertEqual(P.signer(self.donnees, SECRET, self.profil),
                         P.signer(dict(self.donnees), SECRET, self.profil))

    def test_l_ordre_des_champs_ne_change_pas_la_signature(self):
        inverse = dict(reversed(list(self.donnees.items())))
        self.assertEqual(P.signer(self.donnees, SECRET, self.profil),
                         P.signer(inverse, SECRET, self.profil))

    def test_un_champ_modifie_change_la_signature(self):
        altere = {**self.donnees, "montant": "100"}
        self.assertNotEqual(P.signer(self.donnees, SECRET, self.profil),
                            P.signer(altere, SECRET, self.profil))

    def test_un_autre_secret_change_la_signature(self):
        self.assertNotEqual(P.signer(self.donnees, SECRET, self.profil),
                            P.signer(self.donnees, "autre", self.profil))

    def test_la_signature_ne_se_signe_pas_elle_meme(self):
        avec = {**self.donnees, "signature": "peu importe"}
        self.assertEqual(P.signer(self.donnees, SECRET, self.profil),
                         P.signer(avec, SECRET, self.profil))

    def test_le_profil_a_prefixe_ne_signe_que_ses_champs(self):
        profil = P.PROFILS["payzen"]
        donnees = {"vads_montant": "3400", "vads_site": "X", "parasite": "à ignorer"}
        self.assertEqual(P.champs_a_signer(donnees, profil), ["vads_montant", "vads_site"])

    def test_signature_absente_refusee(self):
        self.assertFalse(P.signature_valide(self.donnees, SECRET, self.profil))

    def test_signature_fausse_refusee(self):
        donnees = {**self.donnees, "signature": "0" * 64}
        self.assertFalse(P.signature_valide(donnees, SECRET, self.profil))

    def test_signature_juste_acceptee(self):
        donnees = {**self.donnees}
        donnees["signature"] = P.signer(donnees, SECRET, self.profil)
        self.assertTrue(P.signature_valide(donnees, SECRET, self.profil))


class TestDemande(unittest.TestCase):

    def setUp(self):
        self.demande = P.composer_demande(
            reference="INS-2027-000412", montant=34.00, courriel="lecteur@univ-villebourg.fr",
            profil_cle="generique_hmac", boutique="UNIV-VILLEBOURG", secret=SECRET,
            retour="https://bib.univ-villebourg.fr/retour", notification="https://bib.univ-villebourg.fr/notif",
            libelle="Inscription lecteur extérieur", moment=datetime(2027, 1, 5, 10, 30))

    def test_la_demande_porte_les_champs_attendus(self):
        for champ in ("boutique", "reference", "montant", "devise", "courriel",
                      "url_retour", "url_notification", "signature"):
            self.assertIn(champ, self.demande)

    def test_le_montant_est_en_plus_petite_unite(self):
        self.assertEqual(self.demande["montant"], "3400")

    def test_la_demande_est_signee_et_verifiable(self):
        self.assertTrue(P.signature_valide(self.demande, SECRET,
                                           P.PROFILS["generique_hmac"]))

    def test_profil_inconnu_refuse(self):
        with self.assertRaises(ValueError):
            P.composer_demande(reference="X", montant=1, courriel="a@b.fr",
                               profil_cle="inexistant", boutique="B", secret=SECRET,
                               retour="r", notification="n")


class TestNotification(unittest.TestCase):

    def _notifier(self, **champs):
        donnees = {"boutique": "UNIV-VILLEBOURG", "reference": "INS-2027-000412",
                   "montant": "3400", "transaction": "TR-99", **champs}
        donnees["signature"] = P.signer(donnees, SECRET, P.PROFILS["generique_hmac"])
        return donnees

    def test_paiement_confirme(self):
        lu = P.lire_notification(self._notifier(statut="paid"), SECRET, "generique_hmac")
        self.assertEqual(lu["statut"], "paye")
        self.assertEqual(lu["montant"], 34.0)
        self.assertEqual(lu["reference"], "INS-2027-000412")
        self.assertEqual(lu["transaction"], "TR-99")

    def test_paiement_refuse(self):
        lu = P.lire_notification(self._notifier(statut="refused"), SECRET, "generique_hmac")
        self.assertEqual(lu["statut"], "refuse")

    def test_code_inconnu_reste_a_examiner(self):
        # Un doute sur un encaissement se tranche par un agent, pas par un défaut.
        lu = P.lire_notification(self._notifier(statut="peut-etre"), SECRET, "generique_hmac")
        self.assertEqual(lu["statut"], "a_examiner")

    def test_notification_non_signee_rejetee(self):
        donnees = {"reference": "X", "montant": "3400", "statut": "paid"}
        lu = P.lire_notification(donnees, SECRET, "generique_hmac")
        self.assertFalse(lu["signature"])
        self.assertEqual(lu["statut"], "refuse")

    def test_notification_alteree_rejetee(self):
        # Un montant modifié après signature ne doit jamais solder une dette.
        donnees = self._notifier(statut="paid")
        donnees["montant"] = "1"
        lu = P.lire_notification(donnees, SECRET, "generique_hmac")
        self.assertFalse(lu["signature"])
        self.assertEqual(lu["statut"], "refuse")


class TestAttestation(unittest.TestCase):

    def test_l_attestation_porte_transaction_et_date(self):
        a = P.attestation({"reference": "INS-1", "transaction": "TR-99", "montant": 34.0,
                           "date": "2027-01-05 10:32"}, etablissement="UNIV-VILLEBOURG")
        self.assertEqual(a["transaction"], "TR-99")
        self.assertEqual(a["date"], "2027-01-05 10:32")
        self.assertEqual(a["etablissement"], "UNIV-VILLEBOURG")

    def test_la_date_est_fournie_a_defaut(self):
        self.assertTrue(P.attestation({"reference": "X"})["date"])


class TestVocabulaire(unittest.TestCase):

    def test_les_profils_livres_sont_documentes(self):
        for cle, profil in P.PROFILS.items():
            self.assertIn("libelle", profil)
            self.assertIn("champ_signature", profil)

    def test_les_statuts_sont_documentes(self):
        self.assertEqual(set(P.STATUTS),
                         {"en_attente", "paye", "refuse", "abandonne", "a_examiner"})


if __name__ == "__main__":
    unittest.main()
