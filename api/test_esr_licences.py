"""Tests du signalement des titres acquis par licence nationale.

Sans base : la fonction vérifiée ici décide de ce qui entre au catalogue. Une
notice de signalement doit rendre le titre trouvable et conduire au texte, sans
inventer ce que la ligne de titre ne porte pas.

Usage :
    python -m unittest test_esr_licences.py
"""

import sys
import types
import unittest

sys.modules.setdefault("db", types.SimpleNamespace(get_db_connection=lambda: None,
                                                   get_db=lambda: None))

from services import esr_licences as L  # noqa: E402


TITRE = {
    "id": 77,
    "publication_title": "Revue française de sociologie",
    "print_identifier": "0035-2969",
    "online_identifier": "1958-5691",
    "publisher_name": "Presses de Sciences Po",
    "title_url": "https://www.cairn.info/revue-rfs.htm",
    "publication_type": "serial",
    "best_ppn": "039123456",
}

BOUQUET = {"id": 3, "nom": "Corpus Elsevier", "nom_affiche": "Licence nationale Elsevier"}


def valeur(notice, code_zone, code_sz):
    for z in notice["zones"]:
        if z["code"] == code_zone:
            for sz in z["sous_zones"]:
                if sz["code"] == code_sz:
                    return sz["valeur"]
    return None


class TestNoticeDeSignalement(unittest.TestCase):

    def setUp(self):
        self.notice = L.notice_depuis_titre(TITRE, BOUQUET)

    def test_le_titre_est_repris(self):
        self.assertEqual(valeur(self.notice, "200", "a"), "Revue française de sociologie")

    def test_l_identifiant_en_ligne_prime_et_est_denude(self):
        self.assertEqual(valeur(self.notice, "011", "a"), "19585691")

    def test_l_identifiant_imprime_sert_a_defaut(self):
        titre = {**TITRE, "online_identifier": ""}
        self.assertEqual(valeur(L.notice_depuis_titre(titre), "011", "a"), "00352969")

    def test_l_editeur_et_le_lien_sont_portes(self):
        self.assertEqual(valeur(self.notice, "210", "c"), "Presses de Sciences Po")
        self.assertEqual(valeur(self.notice, "856", "u"), "https://www.cairn.info/revue-rfs.htm")

    def test_l_identifiant_du_reseau_est_repris_sous_sa_forme(self):
        self.assertEqual(valeur(self.notice, "035", "a"), "(PPN)039123456")

    def test_la_provenance_est_ecrite_dans_la_notice(self):
        note = valeur(self.notice, "317", "a")
        self.assertIn("Licence nationale Elsevier", note)
        self.assertIn("licence nationale", note)

    def test_une_revue_est_typee_comme_telle(self):
        self.assertEqual(self.notice["type_doc"], "periodique")

    def test_une_monographie_est_typee_comme_telle(self):
        titre = {**TITRE, "publication_type": "monograph"}
        self.assertEqual(L.notice_depuis_titre(titre)["type_doc"], "monographie")

    def test_rien_n_est_invente(self):
        # Une ligne sans auteur ne produit pas de zone d'auteur.
        titre = {"publication_title": "Revue X"}
        notice = L.notice_depuis_titre(titre)
        codes = [z["code"] for z in notice["zones"]]
        self.assertEqual(codes, ["200"])

    def test_titre_absent_ne_fait_pas_echouer(self):
        notice = L.notice_depuis_titre({})
        self.assertEqual(valeur(notice, "200", "a"), "Sans titre")

    def test_la_notice_est_valide_donc_visible(self):
        # Une notice de signalement qui resterait en cours ne servirait à rien.
        self.assertEqual(self.notice["statut"], "valide")

    def test_aucune_sous_zone_vide_n_est_ecrite(self):
        titre = {**TITRE, "publisher_name": "", "title_url": None}
        notice = L.notice_depuis_titre(titre)
        for zone in notice["zones"]:
            for sz in zone["sous_zones"]:
                self.assertTrue(sz["valeur"])


if __name__ == "__main__":
    unittest.main()
