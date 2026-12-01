"""L'exclusion SAUF de la recherche professionnelle, et les autres opérateurs.

Deux niveaux. La lecture de la requête tient sans base : un champ d'exemplaire
écarté doit devenir un critère comme un autre, sinon l'exclusion retombe dans un
dictionnaire que le constructeur de la requête ne lit pas — c'est exactement le
défaut qui laissait « sujet=sociolog* SAUF statut=desherbee » rendre autant de
résultats que « sujet=sociolog* ».

Le reste exige la base, parce que la sémantique tient à un décompte :
une notice qui porte trois exemplaires dont un seul est désherbé reste au
résultat, avec deux exemplaires affichés, alors qu'une notice dont tous les
exemplaires sont désherbés en sort. Aucune lecture de code ne le dit ; seul le
passage complet le dit.

Usage :
    docker exec quadrisigb-api python -m unittest test_recherche_exclusion

Les tests en base sont ignorés si aucune base n'est joignable.
"""

import unittest

from routers.search import (
    _condition_exemplaire, _parse_query_string, _resume_criteres,
)

SUJET_ESSAI = "SociologieEssaiExclusion"
CODE_ESSAI = "ESSAI-EXCL-"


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


class TestLectureDeLaRequete(unittest.TestCase):
    """La syntaxe courte rend des critères, jamais un filtre muet."""

    def test_l_exclusion_sur_un_champ_d_exemplaire_devient_un_critere(self):
        criteres, logique = _parse_query_string("sujet=sociolog* SAUF statut=desherbee")
        self.assertEqual(logique, "ET")
        exclus = [c for c in criteres if c.negate]
        self.assertEqual(len(exclus), 1)
        self.assertEqual(exclus[0].champ_exemplaire, "statut")
        self.assertEqual(exclus[0].value, "desherbee")

    def test_l_exclusion_sur_une_zone_de_notice_reste_un_critere(self):
        criteres, _logique = _parse_query_string("titre=cinema SAUF 606a=periodique")
        exclus = [c for c in criteres if c.negate]
        self.assertEqual(len(exclus), 1)
        self.assertEqual((exclus[0].zone, exclus[0].sous_zone), ("606", "a"))
        self.assertIsNone(exclus[0].champ_exemplaire)

    def test_deux_exclusions_de_suite_tiennent_toutes_les_deux(self):
        # Un dictionnaire à une clé par champ perdait la première des deux.
        criteres, _logique = _parse_query_string(
            "titre=cinema SAUF statut=perdue SAUF statut=desherbee")
        valeurs = sorted(c.value for c in criteres if c.negate)
        self.assertEqual(valeurs, ["desherbee", "perdue"])

    def test_la_comparaison_de_date_survit_sur_un_champ_d_exemplaire(self):
        criteres, _logique = _parse_query_string("date_acquisition<=2020-01-01")
        self.assertEqual(criteres[0].champ_exemplaire, "date_acquisition")
        self.assertEqual(criteres[0].operator, "lte")
        self.assertEqual(criteres[0].value, "2020-01-01")

    def test_deux_valeurs_du_meme_champ_ne_s_ecrasent_pas(self):
        criteres, logique = _parse_query_string("type_doc=dvd OU type_doc=monographie")
        self.assertEqual(logique, "OU")
        self.assertEqual([c.value for c in criteres], ["dvd", "monographie"])

    def test_la_pastille_annonce_l_exclusion(self):
        criteres, _logique = _parse_query_string("sujet=cinema SAUF type_doc=periodique")
        types = [pastille["type"] for pastille in _resume_criteres(criteres)]
        self.assertIn("zone", types)
        self.assertIn("exemplaire_exclusion", types)


class TestConditionsSurLExemplaire(unittest.TestCase):
    """Un fragment SQL par champ, le même pour retenir et pour écarter."""

    def test_la_troncature_devient_un_motif(self):
        fragment, params, _jointure = _condition_exemplaire("type_doc", "dv*")
        self.assertIn("LIKE", fragment)
        self.assertEqual(params, ["dv%"])

    def test_sans_troncature_la_valeur_est_exacte(self):
        fragment, params, _jointure = _condition_exemplaire("statut", "desherbee")
        self.assertIn("e.statut = %s", fragment)
        self.assertEqual(params, ["desherbee"])

    def test_la_comparaison_l_emporte_sur_l_egalite(self):
        fragment, params, _jointure = _condition_exemplaire(
            "date_acquisition", "2020-01-01", "lte")
        self.assertIn("e.date_acquisition <= %s", fragment)
        self.assertEqual(params, ["2020-01-01"])

    def test_un_etat_a_deux_valeurs_accepte_oui_et_non(self):
        _fragment, params, _jointure = _condition_exemplaire("flottant", "oui")
        self.assertEqual(params, [1])
        _fragment, params, _jointure = _condition_exemplaire("pret_possible", "non")
        self.assertEqual(params, [0])

    def test_la_bibliotheque_accepte_son_nom_comme_son_numero(self):
        fragment, params, jointure = _condition_exemplaire("site", "3")
        self.assertIn("e.site_id = %s", fragment)
        self.assertEqual(params, [3])
        self.assertFalse(jointure)
        fragment, params, jointure = _condition_exemplaire("site", "Annexe Nord")
        self.assertIn("s.nom LIKE %s", fragment)
        self.assertTrue(jointure)

    def test_une_cote_repond_a_un_fragment(self):
        _fragment, params, _jointure = _condition_exemplaire("cote", "840")
        self.assertEqual(params, ["%840%"])

    def test_un_champ_etranger_a_l_exemplaire_ne_rend_rien(self):
        self.assertIsNone(_condition_exemplaire("200a", "Godard"))
        self.assertIsNone(_condition_exemplaire("statut", ""))


@unittest.skipUnless(_base_joignable(), "aucune base initialisée n'est joignable")
class TestExclusionEnBase(unittest.TestCase):
    """Trois notices d'essai, sept exemplaires, et le décompte qui en découle."""

    # NOTICES : (titre, nombre d'exemplaires et leurs statuts)
    #   A — trois exemplaires, un seul désherbé : la notice reste, la ligne en montre deux
    #   B — un seul exemplaire, désherbé : la notice sort
    #   C — aucun exemplaire : la notice reste, elle ne porte pas la valeur exclue
    EXEMPLAIRES_A = [("A1", "disponible", "dvd", "2024-03-01"),
                     ("A2", "disponible", "monographie", "2018-05-01"),
                     ("A3", "desherbee", "monographie", "2018-05-01")]
    EXEMPLAIRES_B = [("B1", "desherbee", "monographie", "2019-01-01")]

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

    def _creer_notice(self, cur, titre, exemplaires):
        cur.execute("INSERT INTO notices (type_doc, statut) VALUES ('monographie','valide')")
        notice_id = cur.lastrowid
        for code_zone, valeur in (("200", titre), ("606", SUJET_ESSAI)):
            cur.execute("INSERT INTO zones (notice_id, code, position) VALUES (%s,%s,0)",
                        (notice_id, code_zone))
            cur.execute("INSERT INTO sous_zones (zone_id, code, valeur, position) "
                        "VALUES (%s,'a',%s,0)", (cur.lastrowid, valeur))
        for suffixe, statut, type_doc, acquisition in exemplaires:
            cur.execute(
                "INSERT INTO exemplaires (notice_id, code_barres, statut, type_doc, "
                "date_acquisition, cote) VALUES (%s,%s,%s,%s,%s,'301 ESS')",
                (notice_id, CODE_ESSAI + suffixe, statut, type_doc, acquisition))
        return notice_id

    def _creer_jeu_d_essai(self):
        cur = self.conn.cursor()
        self.notice_a = self._creer_notice(cur, "Organisations " + SUJET_ESSAI,
                                           self.EXEMPLAIRES_A)
        self.notice_b = self._creer_notice(cur, "Travail " + SUJET_ESSAI,
                                           self.EXEMPLAIRES_B)
        self.notice_c = self._creer_notice(cur, "Manifeste " + SUJET_ESSAI, [])
        self.conn.commit()
        cur.close()

    def _chercher(self, requete, **filtres):
        """Rend (identifiants trouvés, réponse complète) pour la syntaxe courte."""
        from routers.search import _build_advanced_query
        criteres, logique = _parse_query_string(requete)
        hits, total = _build_advanced_query(criteres, logique, filtres, 100, 0, self.conn)
        self.assertEqual(total, len(hits))
        return {h["id"]: h for h in hits}

    def test_sans_exclusion_les_trois_notices_repondent(self):
        trouves = self._chercher(f"sujet={SUJET_ESSAI}")
        self.assertEqual(set(trouves), {self.notice_a, self.notice_b, self.notice_c})

    def test_une_notice_dont_un_seul_exemplaire_est_vise_reste_au_resultat(self):
        # Deux exemplaires restent en rayon : l'exclusion vise l'exemplaire, non
        # le titre, et la notice n'a aucune raison de disparaître.
        trouves = self._chercher(f"sujet={SUJET_ESSAI} SAUF statut=desherbee")
        self.assertIn(self.notice_a, trouves)

    def test_la_ligne_de_resultat_ne_montre_que_les_exemplaires_retenus(self):
        trouves = self._chercher(f"sujet={SUJET_ESSAI} SAUF statut=desherbee")
        notice = trouves[self.notice_a]
        self.assertEqual(notice["nb_exemplaires"], 2)
        self.assertEqual(sorted(e["code_barres"] for e in notice["exemplaires"]),
                         [CODE_ESSAI + "A1", CODE_ESSAI + "A2"])
        self.assertNotIn("desherbee", [e["statut"] for e in notice["exemplaires"]])

    def test_une_notice_dont_tous_les_exemplaires_sont_vises_disparait(self):
        trouves = self._chercher(f"sujet={SUJET_ESSAI} SAUF statut=desherbee")
        self.assertNotIn(self.notice_b, trouves)

    def test_une_notice_sans_exemplaire_echappe_a_l_exclusion(self):
        # Elle ne porte pas la valeur exclue : rien ne justifie de l'écarter.
        trouves = self._chercher(f"sujet={SUJET_ESSAI} SAUF statut=desherbee")
        self.assertIn(self.notice_c, trouves)

    def test_l_exclusion_sur_une_zone_de_notice_ecarte_le_titre_entier(self):
        trouves = self._chercher(f"sujet={SUJET_ESSAI} SAUF titre=Travail")
        self.assertEqual(set(trouves), {self.notice_a, self.notice_c})

    def test_l_exclusion_par_le_dictionnaire_de_filtres_agit_aussi(self):
        # Le catalogue public et le panneau latéral passent par ce chemin-là.
        trouves = self._chercher(f"sujet={SUJET_ESSAI}", not_statut="desherbee")
        self.assertEqual(set(trouves), {self.notice_a, self.notice_c})
        self.assertEqual(trouves[self.notice_a]["nb_exemplaires"], 2)

    def test_la_troncature_porte_sur_un_champ_d_exemplaire(self):
        trouves = self._chercher(f"code_barres={CODE_ESSAI}A*")
        self.assertEqual(set(trouves), {self.notice_a})

    def test_la_comparaison_de_date_distingue_les_deux_sens(self):
        recentes = self._chercher(f"sujet={SUJET_ESSAI} ET date_acquisition>=2020-01-01")
        anciennes = self._chercher(f"sujet={SUJET_ESSAI} ET date_acquisition<2020-01-01")
        self.assertEqual(set(recentes), {self.notice_a})
        self.assertEqual(set(anciennes), {self.notice_a, self.notice_b})

    def test_le_ou_reunit_une_zone_et_un_champ_d_exemplaire(self):
        trouves = self._chercher(f"titre=Manifeste {SUJET_ESSAI} OU code_barres={CODE_ESSAI}B1")
        self.assertEqual(set(trouves), {self.notice_b, self.notice_c})

    def test_le_ou_reunit_deux_valeurs_du_meme_champ_d_exemplaire(self):
        trouves = self._chercher(
            f"code_barres={CODE_ESSAI}A1 OU code_barres={CODE_ESSAI}B1")
        self.assertEqual(set(trouves), {self.notice_a, self.notice_b})

    def test_le_et_entre_champs_d_exemplaire_porte_sur_le_meme_exemplaire(self):
        # A porte un DVD et un exemplaire désherbé, mais aucun DVD désherbé.
        self.assertEqual(self._chercher(f"sujet={SUJET_ESSAI} ET type_doc=dvd "
                                        f"ET statut=desherbee"), {})
        self.assertEqual(set(self._chercher(f"sujet={SUJET_ESSAI} ET type_doc=dvd "
                                            f"ET statut=disponible")), {self.notice_a})

    def test_trois_criteres_et_une_exclusion_tiennent_ensemble(self):
        trouves = self._chercher(f"sujet={SUJET_ESSAI} ET cote=301 ET type_doc=monographie "
                                 f"SAUF statut=desherbee")
        self.assertEqual(set(trouves), {self.notice_a})
        self.assertEqual(trouves[self.notice_a]["nb_exemplaires"], 2)

    def test_deux_exclusions_ecartent_chacune_leur_exemplaire(self):
        # A1 est un DVD, A3 est désherbé : il ne reste que A2.
        trouves = self._chercher(f"sujet={SUJET_ESSAI} SAUF statut=desherbee "
                                 f"SAUF type_doc=dvd")
        self.assertEqual(trouves[self.notice_a]["nb_exemplaires"], 1)
        self.assertEqual(trouves[self.notice_a]["exemplaires"][0]["code_barres"],
                         CODE_ESSAI + "A2")
        self.assertNotIn(self.notice_b, trouves)


if __name__ == "__main__":
    unittest.main()
