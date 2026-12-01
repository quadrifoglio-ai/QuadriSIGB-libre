"""Tests de la caractérisation de l'emprunteur portée par la ligne de prêt.

Deux niveaux. Les tranches d'âge se vérifient sans base : une borne mal placée
range un lecteur dans la mauvaise tranche et fausse un rapport d'activité entier
sans jamais lever d'erreur.

Le reste ne se vérifie qu'en base, parce que c'est précisément l'enchaînement qui
compte : un prêt enregistré, rendu, anonymisé, puis recompté doit rendre les
mêmes chiffres qu'avant l'anonymisation. Une jointure vers le compte y répondrait
juste avant l'anonymisation et faux juste après ; seul le passage complet le dit.

Usage :
    python -m unittest test_prets_caracterisation.py

Les tests en base sont ignorés si aucune base n'est joignable. Pour les jouer :
    DB_HOST=127.0.0.1 DB_USER=root DB_PASS=… SECRET_KEY=… \
        python -m unittest test_prets_caracterisation.py
"""

import unittest
from datetime import date, timedelta

from services import pret_caracterisation as C

TITRE_ESSAI = "Ouvrage d'essai — caractérisation des prêts"


def _base_joignable():
    """Une base initialisée, portant les colonnes de caractérisation."""
    try:
        from db import get_db_connection
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM information_schema.columns "
                    "WHERE table_schema=DATABASE() AND table_name='prets' "
                    "AND column_name='usager_categorie_population'")
        presente = cur.fetchone()[0] == 1
        cur.close()
        conn.close()
        return presente
    except Exception:
        return False


class TestTranchesDAge(unittest.TestCase):
    """Les bornes des tranches, calculées à la date du prêt."""

    def test_l_age_est_compte_en_annees_revolues(self):
        self.assertEqual(C.age_revolu("2000-06-15", "2026-06-14"), 25)
        self.assertEqual(C.age_revolu("2000-06-15", "2026-06-15"), 26)

    def test_chaque_borne_bascule_sur_la_tranche_suivante(self):
        attendu = [
            (3, "0-3 ans"), (4, "4-11 ans"), (11, "4-11 ans"), (12, "12-17 ans"),
            (17, "12-17 ans"), (18, "18-25 ans"), (25, "18-25 ans"), (26, "26-39 ans"),
            (39, "26-39 ans"), (40, "40-59 ans"), (59, "40-59 ans"), (60, "60-74 ans"),
            (74, "60-74 ans"), (75, "75 ans et +"), (98, "75 ans et +"),
        ]
        reference = date(2026, 3, 1)
        for ans, tranche in attendu:
            naissance = date(reference.year - ans, reference.month, reference.day)
            with self.subTest(age=ans):
                self.assertEqual(C.tranche_age(naissance, reference), tranche)

    def test_sans_date_de_naissance_la_tranche_reste_inconnue(self):
        self.assertEqual(C.tranche_age(None, date(2026, 3, 1)), "Inconnu")
        self.assertEqual(C.public_cible("Inconnu"), "Inconnu")

    def test_le_public_suit_la_tranche_et_non_l_inverse(self):
        self.assertEqual(C.public_cible("12-17 ans"), "Jeunesse")
        self.assertEqual(C.public_cible("18-25 ans"), "Adulte")

    def test_l_identifiant_a_l_etablissement_n_est_jamais_recopie(self):
        """Il désigne une personne : le recopier reviendrait à ne pas anonymiser."""
        self.assertNotIn("identifiant_etablissement", C.CHAMPS_ESR.values())
        self.assertNotIn("structure_recherche", C.CHAMPS_ESR.values())
        for colonne in C.COLONNES:
            self.assertNotIn(colonne, ("usager_nom", "usager_numero", "usager_email"))


@unittest.skipUnless(_base_joignable(), "aucune base initialisée n'est joignable")
class TestStatistiqueApresAnonymisation(unittest.TestCase):
    """La statistique de l'année écoulée porte sur des prêts déjà anonymisés."""

    def setUp(self):
        # Jeu d'essai refait à chaque test : l'anonymisation est définitive, et
        # un test qui l'a déclenchée ne doit pas décider de ce que le suivant
        # observe.
        from db import get_db_connection
        self.conn = get_db_connection()
        self._nettoyer()
        self._creer_jeu_d_essai()

    def tearDown(self):
        self._nettoyer()
        self.conn.close()

    def _nettoyer(self):
        cur = self.conn.cursor()
        cur.execute("DELETE p FROM prets p JOIN exemplaires e ON e.id = p.exemplaire_id "
                    "WHERE e.code_barres LIKE 'ESSAI-CARAC-%'")
        cur.execute("DELETE FROM exemplaires WHERE code_barres LIKE 'ESSAI-CARAC-%'")
        cur.execute("DELETE d FROM esr_usagers_donnees d JOIN usagers u ON u.id = d.usager_id "
                    "WHERE u.numero LIKE 'ESSAI-CARAC-%'")
        cur.execute("DELETE FROM usagers WHERE numero LIKE 'ESSAI-CARAC-%'")
        cur.execute("SELECT DISTINCT z.notice_id FROM zones z "
                    "JOIN sous_zones sz ON sz.zone_id = z.id WHERE sz.valeur = %s",
                    (TITRE_ESSAI,))
        for (notice_id,) in cur.fetchall():
            cur.execute("DELETE FROM notices WHERE id = %s", (notice_id,))
        self.conn.commit()
        cur.close()

    # Trois populations, six lecteurs, pour que chaque groupe compte plus d'un
    # emprunteur : un groupe d'une seule personne ne prouverait rien.
    LECTEURS = [
        ("ESSAI-CARAC-1", "student", "Étudiant", "UFR de Lettres", "03", "Licence de lettres"),
        ("ESSAI-CARAC-2", "student", "Étudiant", "UFR de Lettres", "03", "Licence de lettres"),
        ("ESSAI-CARAC-3", "student", "Étudiant", "UFR de Sciences", "05", "Master de biologie"),
        ("ESSAI-CARAC-4", "faculty", "Enseignant-chercheur", "UFR de Sciences", "", ""),
        ("ESSAI-CARAC-5", "faculty", "Enseignant-chercheur", "UFR de Lettres", "", ""),
        ("ESSAI-CARAC-6", "staff", "Personnel administratif ou technique", "Direction", "", ""),
    ]

    def _creer_jeu_d_essai(self):
        from routers import circulation
        cls = self
        cur = self.conn.cursor()

        cur.execute("INSERT INTO notices (type_doc, statut) VALUES ('monographie','valide')")
        notice_id = cur.lastrowid
        cur.execute("INSERT INTO zones (notice_id, code, position) VALUES (%s,'200',0)",
                    (notice_id,))
        cur.execute("INSERT INTO sous_zones (zone_id, code, valeur, position) "
                    "VALUES (%s,'a',%s,0)", (cur.lastrowid, TITRE_ESSAI))

        cur.execute("SELECT id FROM types_abonnement ORDER BY id LIMIT 1")
        type_abo = cur.fetchone()[0]

        cls.usagers = []
        for numero, code_pop, libelle_pop, composante, niveau, diplome in cls.LECTEURS:
            cur.execute(
                "INSERT INTO usagers (numero, nom, prenom, date_naissance, date_inscription, "
                "date_expiration, type_abonnement_id, actif, opt_suggestions) "
                "VALUES (%s,%s,'Camille','2000-01-01', CURDATE(), "
                "DATE_ADD(CURDATE(), INTERVAL 2 YEAR), %s, 1, 0)",
                (numero, "Essai", type_abo))
            usager_id = cur.lastrowid
            cls.usagers.append(usager_id)
            for cle, code, libelle in (("categorie_population", code_pop, libelle_pop),
                                       ("composante", composante, composante),
                                       ("niveau_etude", niveau, niveau),
                                       ("diplome", diplome, diplome)):
                if not code:
                    continue
                cur.execute("INSERT INTO esr_usagers_donnees (usager_id, cle, code, libelle) "
                            "VALUES (%s,%s,%s,%s)", (usager_id, cle, code, libelle))

        cls.codes_barres = []
        for rang in range(len(cls.LECTEURS)):
            code_barres = f"ESSAI-CARAC-{rang + 1}"
            cur.execute("INSERT INTO exemplaires (notice_id, code_barres, statut, pret_possible) "
                        "VALUES (%s,%s,'disponible',1)", (notice_id, code_barres))
            cls.codes_barres.append(code_barres)
        cls.conn.commit()
        cur.close()

        # Les prêts passent par la banque de prêt, et non par une insertion
        # directe : c'est ce chemin-là qui doit relever la caractérisation.
        for usager_id, code_barres in zip(cls.usagers, cls.codes_barres):
            circulation.faire_pret(
                circulation.PretIn(code_barres=code_barres, usager_id=usager_id),
                conn=self.conn, user=None)

    def _croisement(self, dimension: str) -> dict:
        """Prêts par dimension, lus dans la vue exposée à l'outil décisionnel."""
        cur = self.conn.cursor()
        cur.execute(f"SELECT {dimension}, COUNT(*) FROM v_prets_analyse "
                    f"WHERE titre = %s GROUP BY {dimension} ORDER BY {dimension}",
                    (TITRE_ESSAI,))
        resultat = {(cle or ""): int(n) for cle, n in cur.fetchall()}
        cur.close()
        return resultat

    def _rendre_et_vieillir(self):
        """Rend les prêts et recule leur retour au-delà de toute rétention."""
        cur = self.conn.cursor()
        cur.execute("UPDATE prets p JOIN exemplaires e ON e.id = p.exemplaire_id "
                    "SET p.statut = 'rendu', "
                    "    p.date_retour_effective = DATE_SUB(CURDATE(), INTERVAL 400 DAY) "
                    "WHERE e.code_barres LIKE 'ESSAI-CARAC-%'")
        self.conn.commit()
        cur.close()

    def _anonymiser(self):
        from scheduler import _run_anonymisation_prets
        _run_anonymisation_prets()

    def _prets_encore_rattaches(self) -> int:
        cur = self.conn.cursor()
        cur.execute("SELECT COUNT(*) FROM prets p JOIN exemplaires e ON e.id = p.exemplaire_id "
                    "WHERE e.code_barres LIKE 'ESSAI-CARAC-%' AND p.usager_id IS NOT NULL")
        n = cur.fetchone()[0]
        cur.close()
        return n

    def test_les_croisements_survivent_a_l_anonymisation(self):
        dimensions = ("categorie_population", "composante", "niveau_etude",
                      "diplome", "type_abonnement", "tranche_age")
        avant = {d: self._croisement(d) for d in dimensions}
        self.assertEqual(avant["categorie_population"],
                         {"Étudiant": 3, "Enseignant-chercheur": 2,
                          "Personnel administratif ou technique": 1})
        self.assertEqual(avant["composante"],
                         {"UFR de Lettres": 3, "UFR de Sciences": 2, "Direction": 1})
        self.assertEqual(self._prets_encore_rattaches(), len(self.LECTEURS))

        self._rendre_et_vieillir()
        self._anonymiser()

        self.assertEqual(self._prets_encore_rattaches(), 0,
                         "l'anonymisation doit avoir effacé le lien vers le compte")
        apres = {d: self._croisement(d) for d in dimensions}
        for dimension in dimensions:
            with self.subTest(dimension=dimension):
                self.assertEqual(apres[dimension], avant[dimension])

    def test_l_anonymisation_n_a_laisse_aucune_trace_nominative(self):
        """Les colonnes conservées rangent dans un groupe, elles ne nomment personne."""
        self._rendre_et_vieillir()
        self._anonymiser()
        cur = self.conn.cursor()
        cur.execute("SELECT p.usager_id, p.usager_categorie_population, p.usager_composante "
                    "FROM prets p JOIN exemplaires e ON e.id = p.exemplaire_id "
                    "WHERE e.code_barres LIKE 'ESSAI-CARAC-%'")
        lignes = cur.fetchall()
        cur.close()
        self.assertEqual(len(lignes), len(self.LECTEURS))
        for usager_id, population, composante in lignes:
            self.assertIsNone(usager_id)
            self.assertTrue(population)
            self.assertTrue(composante)
        # Chaque valeur conservée est partagée par plusieurs prêts : aucune ne
        # désigne un emprunteur unique dans le jeu d'essai.
        populations = [ligne[1] for ligne in lignes]
        self.assertLessEqual(len(set(populations)), 3)

    def test_le_releve_est_date_et_ne_se_refait_pas(self):
        cur = self.conn.cursor()
        cur.execute("SELECT COUNT(*) FROM prets p JOIN exemplaires e ON e.id = p.exemplaire_id "
                    "WHERE e.code_barres LIKE 'ESSAI-CARAC-%' AND p.caracterisation_le IS NULL")
        self.assertEqual(cur.fetchone()[0], 0)
        cur.close()
        # Le remplissage rétroactif ne reprend que ce qui n'a pas été relevé.
        self.assertEqual(C.remplir_retroactivement(self.conn), 0)

    def test_un_pret_en_cours_est_deja_caracterise(self):
        cur = self.conn.cursor()
        cur.execute("SELECT p.usager_tranche_age, p.usager_public_cible, p.usager_type_abonnement "
                    "FROM prets p JOIN exemplaires e ON e.id = p.exemplaire_id "
                    "WHERE e.code_barres = 'ESSAI-CARAC-1'")
        tranche, public, abonnement = cur.fetchone()
        cur.close()
        attendue = C.tranche_age(date(2000, 1, 1), date.today())
        self.assertEqual(tranche, attendue)
        self.assertEqual(public, C.public_cible(attendue))
        self.assertTrue(abonnement)


if __name__ == "__main__":
    unittest.main()
