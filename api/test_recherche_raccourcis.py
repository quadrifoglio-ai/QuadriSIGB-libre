"""Les raccourcis nommés de la recherche professionnelle, et les zones qu'ils recouvrent.

Un raccourci porte le nom d'un index, non celui d'une zone. « auteur » recouvre
700$a, 701$a et 702$a, parce qu'une notice porte son auteur principal en 700,
son coauteur en 701 et son traducteur ou son réalisateur en 702. Trois critères
combinés par ET exigeaient le même nom dans les trois zones à la fois : aucune
notice ne remplit cette condition, et « auteur=Godard ET type_doc=DVD SAUF
statut=perdue », l'exemple du mémoire, rendait une page vide.

Deux niveaux, comme pour l'exclusion. La lecture de la requête tient sans base :
un raccourci doit rendre un critère unique portant ses trois zones. Le reste
exige la base, parce que la réunion par OU ne se voit que sur des notices
réparties entre les trois zones.

Usage :
    docker exec quadrisigb-api python -m unittest test_recherche_raccourcis

Les tests en base sont ignorés si aucune base n'est joignable.
"""

import unittest

from routers.search import FIELD_SHORTCUTS, _parse_query_string

AUTEUR_ESSAI = "GodardEssaiRaccourci"
SUJET_ESSAI = "CinemaEssaiRaccourci"
CODE_ESSAI = "ESSAI-RACC-"


def _base_joignable():
    """Une base initialisée, portant les tables de notices et d'exemplaires."""
    try:
        from db import get_db_connection
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM information_schema.tables "
                    "WHERE table_schema=DATABASE() AND table_name IN ('notices','exemplaires')")
        completes = cur.fetchone()[0] == 2
        cur.close()
        conn.close()
        return completes
    except Exception:
        return False


class TestLectureDUnRaccourci(unittest.TestCase):
    """Un raccourci rend un critère, quel que soit le nombre de zones visées."""

    def test_le_raccourci_auteur_rend_un_seul_critere(self):
        criteres, logique = _parse_query_string("auteur=Godard")
        self.assertEqual(logique, "ET")
        self.assertEqual(len(criteres), 1)
        self.assertEqual(criteres[0].zone, "700,701,702")
        self.assertEqual(criteres[0].sous_zone, "a")
        self.assertEqual(criteres[0].value, "Godard")

    def test_chaque_raccourci_rend_un_critere_et_un_seul(self):
        for nom in FIELD_SHORTCUTS:
            criteres, _logique = _parse_query_string(f"{nom}=valeur")
            self.assertEqual(len(criteres), 1, nom)

    def test_le_et_demande_reste_un_et_entre_les_criteres(self):
        criteres, logique = _parse_query_string("auteur=Godard ET type_doc=DVD")
        self.assertEqual(logique, "ET")
        self.assertEqual(len(criteres), 2)
        self.assertEqual(criteres[0].zone, "700,701,702")
        self.assertEqual(criteres[1].champ_exemplaire, "type_doc")

    def test_la_negation_porte_sur_le_groupe_entier(self):
        criteres, _logique = _parse_query_string("sujet=cinema SAUF auteur=Godard")
        exclus = [c for c in criteres if c.negate]
        self.assertEqual(len(exclus), 1)
        self.assertEqual(exclus[0].zone, "700,701,702")

    def test_la_troncature_survit_au_raccourci(self):
        criteres, _logique = _parse_query_string("auteur=Godar*")
        self.assertEqual(criteres[0].operator, "starts_with")
        self.assertEqual(criteres[0].value, "Godar")
        self.assertEqual(criteres[0].zone, "700,701,702")

    def test_l_exemple_du_memoire_donne_trois_criteres(self):
        criteres, logique = _parse_query_string(
            "auteur=Godard ET type_doc=DVD SAUF statut=perdue")
        self.assertEqual(logique, "ET")
        self.assertEqual(len(criteres), 3)
        self.assertEqual([c.negate for c in criteres], [False, False, True])


@unittest.skipUnless(_base_joignable(), "aucune base initialisée n'est joignable")
class TestRaccourciEnBase(unittest.TestCase):
    """Quatre notices, le même nom réparti entre 700, 701 et 702."""

    # NOTICES : (zone d'auteur, nom porté, exemplaires)
    #   A — auteur principal en 700, un DVD disponible et un DVD perdu
    #   B — coauteur en 701, un seul DVD, perdu
    #   C — réalisateur en 702, une monographie disponible
    #   D — un autre nom en 700 : elle ne doit jamais répondre au raccourci
    EXEMPLAIRES_A = [("A1", "disponible", "dvd"), ("A2", "perdue", "dvd")]
    EXEMPLAIRES_B = [("B1", "perdue", "dvd")]
    EXEMPLAIRES_C = [("C1", "disponible", "monographie")]
    EXEMPLAIRES_D = [("D1", "disponible", "dvd")]

    def setUp(self):
        from db import get_db_connection
        self.conn = get_db_connection()
        self._nettoyer()
        self._creer_jeu_d_essai()

    def tearDown(self):
        self._nettoyer()
        self.conn.close()

    def _nettoyer(self):
        cur = self.conn.cursor()
        cur.execute("DELETE FROM exemplaires WHERE code_barres LIKE %s", (CODE_ESSAI + "%",))
        cur.execute("SELECT DISTINCT z.notice_id FROM zones z "
                    "JOIN sous_zones sz ON sz.zone_id = z.id WHERE sz.valeur LIKE %s",
                    ("%" + SUJET_ESSAI + "%",))
        for (notice_id,) in cur.fetchall():
            cur.execute("DELETE FROM notices WHERE id = %s", (notice_id,))
        self.conn.commit()
        cur.close()

    def _creer_notice(self, cur, titre, zone_auteur, auteur, exemplaires):
        cur.execute("INSERT INTO notices (type_doc, statut) VALUES ('monographie','valide')")
        notice_id = cur.lastrowid
        for code_zone, valeur in (("200", titre), ("606", SUJET_ESSAI),
                                  (zone_auteur, auteur)):
            cur.execute("INSERT INTO zones (notice_id, code, position) VALUES (%s,%s,0)",
                        (notice_id, code_zone))
            cur.execute("INSERT INTO sous_zones (zone_id, code, valeur, position) "
                        "VALUES (%s,'a',%s,0)", (cur.lastrowid, valeur))
        for suffixe, statut, type_doc in exemplaires:
            cur.execute(
                "INSERT INTO exemplaires (notice_id, code_barres, statut, type_doc, "
                "date_acquisition, cote) VALUES (%s,%s,%s,%s,'2020-01-01','791 ESS')",
                (notice_id, CODE_ESSAI + suffixe, statut, type_doc))
        return notice_id

    def _creer_jeu_d_essai(self):
        cur = self.conn.cursor()
        self.notice_a = self._creer_notice(cur, "Alphaville " + SUJET_ESSAI, "700",
                                           AUTEUR_ESSAI, self.EXEMPLAIRES_A)
        self.notice_b = self._creer_notice(cur, "Bande a part " + SUJET_ESSAI, "701",
                                           AUTEUR_ESSAI, self.EXEMPLAIRES_B)
        self.notice_c = self._creer_notice(cur, "Chinoise " + SUJET_ESSAI, "702",
                                           AUTEUR_ESSAI, self.EXEMPLAIRES_C)
        self.notice_d = self._creer_notice(cur, "Domicile " + SUJET_ESSAI, "700",
                                           "TruffautEssaiRaccourci", self.EXEMPLAIRES_D)
        self.conn.commit()
        cur.close()

    def _chercher(self, requete, **filtres):
        """Rend les notices trouvées, par identifiant, pour la syntaxe courte."""
        from routers.search import _build_advanced_query
        criteres, logique = _parse_query_string(requete)
        hits, total = _build_advanced_query(criteres, logique, filtres, 100, 0, self.conn)
        self.assertEqual(total, len(hits))
        return {h["id"]: h for h in hits}

    def test_le_raccourci_atteint_les_trois_zones_a_la_fois(self):
        trouves = self._chercher(f"auteur={AUTEUR_ESSAI}")
        self.assertEqual(set(trouves), {self.notice_a, self.notice_b, self.notice_c})

    def test_l_auteur_principal_repond(self):
        self.assertIn(self.notice_a, self._chercher(f"auteur={AUTEUR_ESSAI}"))
        self.assertEqual(set(self._chercher(f"700a={AUTEUR_ESSAI}")), {self.notice_a})

    def test_le_coauteur_repond(self):
        self.assertIn(self.notice_b, self._chercher(f"auteur={AUTEUR_ESSAI}"))
        self.assertEqual(set(self._chercher(f"701a={AUTEUR_ESSAI}")), {self.notice_b})

    def test_l_auteur_secondaire_repond(self):
        self.assertIn(self.notice_c, self._chercher(f"auteur={AUTEUR_ESSAI}"))
        self.assertEqual(set(self._chercher(f"702a={AUTEUR_ESSAI}")), {self.notice_c})

    def test_un_autre_nom_ne_repond_pas(self):
        self.assertNotIn(self.notice_d, self._chercher(f"auteur={AUTEUR_ESSAI}"))

    def test_le_raccourci_se_combine_avec_un_critere_d_exemplaire(self):
        # Le ET reste un ET : seules les notices qui portent un DVD répondent,
        # et la monographie de la notice C sort du résultat.
        trouves = self._chercher(f"auteur={AUTEUR_ESSAI} ET type_doc=DVD")
        self.assertEqual(set(trouves), {self.notice_a, self.notice_b})

    def test_l_exemple_du_memoire_rend_des_resultats(self):
        # La requête que l'évaluateur recopie. Elle rendait une page vide.
        trouves = self._chercher(
            f"auteur={AUTEUR_ESSAI} ET type_doc=DVD SAUF statut=perdue")
        self.assertEqual(set(trouves), {self.notice_a})
        self.assertEqual(trouves[self.notice_a]["nb_exemplaires"], 1)
        self.assertEqual(trouves[self.notice_a]["exemplaires"][0]["code_barres"],
                         CODE_ESSAI + "A1")

    def test_la_negation_ecarte_le_nom_ou_qu_il_soit(self):
        # Le nom porté en 701 ou en 702 suffit à écarter la notice : une exclusion
        # qui aurait exigé les trois zones aurait tout laissé passer.
        trouves = self._chercher(f"sujet={SUJET_ESSAI} SAUF auteur={AUTEUR_ESSAI}")
        self.assertEqual(set(trouves), {self.notice_d})

    def test_le_ou_entre_deux_raccourcis_reunit_leurs_notices(self):
        trouves = self._chercher(f"auteur={AUTEUR_ESSAI} OU titre=Domicile")
        self.assertEqual(set(trouves),
                         {self.notice_a, self.notice_b, self.notice_c, self.notice_d})


if __name__ == "__main__":
    unittest.main()
