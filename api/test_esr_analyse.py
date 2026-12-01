"""Tests de la couche d'analyse des usages des ressources électroniques.

Deux niveaux, et le second est le seul qui prouve quelque chose.

Sans base, on vérifie ce qui relève de la forme : le texte SQL ne porte aucun
caractère de format qui exploserait selon qu'on l'exécute avec ou sans
paramètre, chaque mesure déclare des dimensions qui existent, et le coût par
usage n'est écrit qu'une fois.

En base, on vérifie le seul point qui compte vraiment : **la granularité**. Les
relevés arrivent par titre et par mois, les listes de titres par bouquet, les
engagements par exercice. Un croisement naïf multiplie les lignes et rend une
somme fausse sans jamais lever d'erreur. Le jeu d'essai est donc construit avec
les deux pièges installés à dessein — un titre présent deux fois dans le même
bouquet, un titre partagé par deux bouquets — et les réponses sont connues
d'avance, écrites ici avant d'être demandées à la base.

Usage :
    DB_HOST=127.0.0.1 DB_USER=root DB_PASS=… SECRET_KEY=… \
        python -m unittest test_esr_analyse.py
"""

import unittest

from services import esr_analyse, sushi

MARQUE = "ESSAI-ESR-ANALYSE"


def _base_joignable() -> bool:
    """Une base initialisée, portant les vues d'analyse des usages."""
    try:
        from db import get_db_connection
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) FROM information_schema.views "
                    "WHERE table_schema = DATABASE() AND table_name = %s",
                    (esr_analyse.VUE_USAGES,))
        presente = cur.fetchone()[0] == 1
        cur.close()
        conn.close()
        return presente
    except Exception:
        return False


class TestFormeDuSql(unittest.TestCase):
    """Ce qui se vérifie sans base, et qui casse silencieusement sans cela."""

    def test_aucun_caractere_de_format_dans_le_sql(self):
        """Le même texte s'exécute avec et sans paramètre.

        Un `%` dans la requête est interprété comme une marque de paramètre dès
        qu'une valeur accompagne l'appel. Le coût par usage est justement
        exécuté des deux façons : par la vue, sans paramètre, et par le module
        des ressources électroniques, avec l'année et la métrique demandées.
        """
        for texte in (esr_analyse.sql_usages_analyse(),
                      esr_analyse.sql_usages_analyse(avec_imputation=False),
                      esr_analyse.sql_cout_par_usage(),
                      esr_analyse.sql_cout_par_usage(calendrier="SELECT 1 AS annee")):
            self.assertNotIn("%", texte)

    def test_le_rattachement_est_groupe_par_identifiant(self):
        """L'unicité vient du regroupement, pas d'une convention de lecture."""
        texte = esr_analyse.sql_rattachement()
        self.assertIn("GROUP BY ids.identifiant", texte)
        # Les deux listes ordonnées partagent le même tri : le bouquet retenu et
        # le titre retenu viennent donc de la même ligne.
        self.assertEqual(texte.count("ORDER BY ids.priorite DESC, ids.bouquet_id, ids.titre_id"), 2)

    def test_l_imputation_est_groupee_par_bouquet_et_exercice(self):
        self.assertIn("GROUP BY an.re_bouquet_id, l.exercice", esr_analyse.sql_imputation())

    def test_le_cout_par_usage_n_est_ecrit_qu_une_fois(self):
        """Le module des ressources électroniques n'a pas sa propre division."""
        import inspect
        from services import esr_usages
        source = inspect.getsource(esr_usages.cout_par_usage)
        self.assertIn("esr_analyse.sql_cout_par_usage", source)
        self.assertNotIn("/ consultations", source)
        self.assertNotIn("cout / ", source)

    def test_les_consultations_du_cout_viennent_des_memes_lignes(self):
        """Le coût est bâti sur le grain de référence, et non sur un second calcul."""
        self.assertIn(esr_analyse.sql_usages_analyse(avec_imputation=False).strip(),
                      esr_analyse.sql_cout_par_usage())


class TestCatalogueDesCroisements(unittest.TestCase):
    """Chaque mesure dit ce qu'elle croise, et ne cite que des dimensions réelles."""

    def setUp(self):
        from routers import stats_router
        self.stats = stats_router

    def test_chaque_mesure_declare_ses_dimensions(self):
        for cle, mesure in self.stats.MESURES.items():
            with self.subTest(mesure=cle):
                self.assertTrue(mesure.get("dimensions"),
                                "une mesure sans dimension ne se regroupe pas")

    def test_aucune_dimension_declaree_n_est_inconnue(self):
        for cle, mesure in self.stats.MESURES.items():
            for dimension in mesure["dimensions"]:
                with self.subTest(mesure=cle, dimension=dimension):
                    self.assertIn(dimension, self.stats.DIMENSIONS)

    def test_aucune_dimension_n_est_orpheline(self):
        """Une dimension que plus aucune mesure ne croise n'a pas à être offerte."""
        offertes = {d for m in self.stats.MESURES.values() for d in m["dimensions"]}
        self.assertEqual(set(self.stats.DIMENSIONS) - offertes, set())

    def test_les_mesures_electroniques_couvrent_ce_qui_est_attendu(self):
        for cle in ("esr_consultations", "esr_refus_acces", "esr_recherches",
                    "esr_cout_par_usage", "esr_depense"):
            self.assertIn(cle, self.stats.MESURES)
        dimensions = set(self.stats.MESURES["esr_consultations"]["dimensions"])
        for attendue in ("esr_bouquet", "esr_plateforme", "esr_fournisseur", "esr_titre",
                         "esr_rapport", "esr_imputation", "annee", "mois"):
            self.assertIn(attendue, dimensions)

    def test_le_cout_ne_se_regroupe_ni_par_titre_ni_par_mois(self):
        """Une dépense annuelle rapportée à un mois donnerait un chiffre faux."""
        dimensions = set(self.stats.MESURES["esr_cout_par_usage"]["dimensions"])
        self.assertNotIn("esr_titre", dimensions)
        self.assertNotIn("mois", dimensions)

    def test_les_metriques_de_refus_ne_sont_pas_des_consultations(self):
        self.assertEqual(set(sushi.METRIQUES_REFUS) & {sushi.METRIQUE_DE_REFERENCE}, set())
        self.assertEqual(set(sushi.METRIQUES_RECHERCHE) & set(sushi.METRIQUES_REFUS), set())


@unittest.skipUnless(_base_joignable(), "aucune base initialisée n'est joignable")
class TestGranularite(unittest.TestCase):
    """Le jeu d'essai porte les deux pièges, et les réponses sont écrites d'avance.

    Trois relevés seulement dans un bouquet, mais disposés de façon qu'un
    croisement naïf en compte cinq : la revue de physique figure deux fois dans
    le bouquet Sciences — le fournisseur l'a publiée sous deux lignes — et une
    troisième fois dans le bouquet Lettres, qui la reprend.
    """

    # ── Réponses attendues, posées avant toute interrogation de la base ──────
    CONSULTATIONS_ATTENDUES = {
        "Bouquet Sciences": 190,          # 150 (physique) + 40 (chimie)
        "Bouquet Lettres": 30,
        esr_analyse.MENTION_SANS_BOUQUET: 7,
    }
    TOTAL_CONSULTATIONS = 227
    # Ce qu'un croisement sans précaution renverrait : la physique comptée deux
    # fois dans Sciences, puis une fois de plus dans Lettres.
    TOTAL_SI_MULTIPLICATION = 520
    # Un bouquet sans coût saisi n'affiche pas un coût nul : la case reste vide.
    COUT_PAR_USAGE_ATTENDU = {"Bouquet Sciences": 63.16, "Bouquet Lettres": 100.00,
                              "Bouquet sans coût": None}
    REFUS_ATTENDUS = {"Bouquet Sciences": 8}
    RECHERCHES_ATTENDUES = {esr_analyse.MENTION_SANS_BOUQUET: 500}
    IMPUTATIONS_ATTENDUES = {
        "Documentation électronique — sciences": 190,
        esr_analyse.MENTION_PLUSIEURS_IMPUTATIONS: 30,
        esr_analyse.MENTION_SANS_IMPUTATION: 7,
    }

    @classmethod
    def setUpClass(cls):
        from db import get_db_connection
        cls.conn = get_db_connection()
        _nettoyer(cls.conn)
        _creer_jeu_d_essai(cls.conn)

    @classmethod
    def tearDownClass(cls):
        _nettoyer(cls.conn)
        cls.conn.close()

    def _lignes(self, sql, params=()):
        cur = self.conn.cursor(dictionary=True)
        cur.execute(sql, params)
        lignes = cur.fetchall()
        cur.close()
        return lignes

    def _croisement(self, mesure: str, dimensions: list, debut="2025-01-01", fin="2025-12-31"):
        """Le croisement passe par le constructeur de l'écran d'analyse."""
        from routers import stats_router
        sql, valeurs = stats_router._build_query(mesure, dimensions, debut, fin, None)
        return self._lignes(sql, valeurs)

    # ── Le grain ────────────────────────────────────────────────────────────

    def test_la_vue_rend_une_ligne_par_releve(self):
        releves = self._lignes(
            "SELECT COUNT(*) AS n, COALESCE(SUM(valeur), 0) AS total FROM esr_usages u "
            "JOIN esr_sushi_comptes c ON c.id = u.compte_id WHERE c.nom LIKE %s",
            (MARQUE + "%",))[0]
        vue = self._lignes(
            f"SELECT COUNT(*) AS n, COALESCE(SUM(valeur), 0) AS total "
            f"FROM {esr_analyse.VUE_USAGES} WHERE point_collecte LIKE %s",
            (MARQUE + "%",))[0]
        self.assertEqual(vue["n"], releves["n"],
                         "la vue a dédoublé ou perdu des relevés")
        self.assertEqual(int(vue["total"]), int(releves["total"]))

    def test_un_titre_partage_par_deux_bouquets_n_est_compte_qu_une_fois(self):
        obtenu = {l["bouquet"]: int(l["valeur"])
                  for l in self._croisement("esr_consultations", ["esr_bouquet"])}
        self.assertEqual(obtenu, self.CONSULTATIONS_ATTENDUES)
        self.assertEqual(sum(obtenu.values()), self.TOTAL_CONSULTATIONS)
        self.assertNotEqual(sum(obtenu.values()), self.TOTAL_SI_MULTIPLICATION)

    def test_le_total_sans_regroupement_egale_la_somme_des_groupes(self):
        """Un total qui ne se retrouve pas dans le détail signale une jointure fautive."""
        total = int(self._croisement("esr_consultations", [])[0]["valeur"])
        self.assertEqual(total, self.TOTAL_CONSULTATIONS)

    def test_le_croisement_a_deux_dimensions_ne_gonfle_pas_le_total(self):
        lignes = self._croisement("esr_consultations", ["esr_bouquet", "mois"])
        self.assertEqual(sum(int(l["valeur"]) for l in lignes), self.TOTAL_CONSULTATIONS)

    # ── Les mesures ─────────────────────────────────────────────────────────

    def test_les_refus_ne_sont_pas_melanges_aux_consultations(self):
        obtenu = {l["bouquet"]: int(l["valeur"])
                  for l in self._croisement("esr_refus_acces", ["esr_bouquet"])}
        self.assertEqual(obtenu, self.REFUS_ATTENDUS)

    def test_les_recherches_se_comptent_a_la_plateforme(self):
        obtenu = {l["bouquet"]: int(l["valeur"])
                  for l in self._croisement("esr_recherches", ["esr_bouquet"])}
        self.assertEqual(obtenu, self.RECHERCHES_ATTENDUES)

    def test_le_cout_par_usage_est_celui_qui_etait_attendu(self):
        obtenu = {l["bouquet"]: (float(l["valeur"]) if l["valeur"] is not None else None)
                  for l in self._croisement("esr_cout_par_usage", ["esr_bouquet"])}
        self.assertEqual(obtenu, self.COUT_PAR_USAGE_ATTENDU)

    def test_le_cout_par_usage_porte_ses_consultations_et_sa_depense(self):
        """Les trois chiffres voyagent ensemble, sinon l'arbitrage se fait à l'aveugle."""
        lignes = {l["bouquet"]: l for l in self._croisement("esr_cout_par_usage", ["esr_bouquet"])}
        sciences = lignes["Bouquet Sciences"]
        self.assertEqual(int(sciences["consultations"]), 190)
        self.assertEqual(float(sciences["depense"]), 12000.0)
        self.assertEqual(int(sciences["titres_rapproches"]), 2)
        self.assertEqual(int(sciences["titres_bouquet"]), 3)

    def test_les_deux_ecrans_donnent_le_meme_cout(self):
        """Le module des ressources électroniques et l'écran d'analyse, mot pour mot."""
        from services import esr_usages
        module = {b["bouquet"]: b["cout_par_usage"] for b in esr_usages.cout_par_usage(annee=2025)
                  if b["bouquet"] in self.COUT_PAR_USAGE_ATTENDU}
        self.assertEqual(module, self.COUT_PAR_USAGE_ATTENDU)
        ecran = {l["bouquet"]: (float(l["valeur"]) if l["valeur"] is not None else None)
                 for l in self._croisement("esr_cout_par_usage", ["esr_bouquet"])}
        self.assertEqual(module, ecran)

    def test_le_module_rend_aussi_les_titres_rapproches(self):
        from services import esr_usages
        par_nom = {b["bouquet"]: b for b in esr_usages.cout_par_usage(annee=2025)}
        self.assertEqual(par_nom["Bouquet Sciences"]["nb_titres"], 3)
        self.assertEqual(par_nom["Bouquet Sciences"]["nb_titres_rapproches"], 2)
        self.assertEqual(par_nom["Bouquet Sciences"]["consultations"], 190)
        # Un bouquet hors périmètre de suivi n'entre pas dans l'arbitrage.
        self.assertNotIn("Bouquet Archives", par_nom)

    def test_un_bouquet_sans_cout_n_affiche_pas_un_cout_nul(self):
        from services import esr_usages
        par_nom = {b["bouquet"]: b for b in esr_usages.cout_par_usage(annee=2025)}
        self.assertIsNone(par_nom["Bouquet sans coût"]["cout_par_usage"])
        self.assertEqual(par_nom["Bouquet sans coût"]["consultations"], 0)

    # ── Les dimensions ──────────────────────────────────────────────────────

    def test_l_imputation_budgetaire_remonte_jusqu_au_releve(self):
        obtenu = {l["imputation"]: int(l["valeur"])
                  for l in self._croisement("esr_consultations", ["esr_imputation"])}
        self.assertEqual(obtenu, self.IMPUTATIONS_ATTENDUES)

    def test_aucune_dimension_electronique_ne_reste_vide(self):
        """Une dimension proposée qui ne rend jamais de ligne vaut moins que son absence."""
        from routers import stats_router
        for mesure in ("esr_consultations", "esr_consultations_totales", "esr_refus_acces",
                       "esr_recherches", "esr_cout_par_usage", "esr_depense"):
            for dimension in stats_router.MESURES[mesure]["dimensions"]:
                with self.subTest(mesure=mesure, dimension=dimension):
                    lignes = self._croisement(mesure, [dimension])
                    self.assertTrue(lignes, "croisement sans aucune ligne")
                    alias = stats_router.DIMENSIONS[dimension]["alias"]
                    self.assertTrue(any(l[alias] is not None for l in lignes),
                                    "la dimension ne rend que des cases vides")

    def test_toutes_les_mesures_du_catalogue_s_executent(self):
        """Y compris celles qui ne portent pas sur les ressources électroniques."""
        from routers import stats_router
        for mesure, meta in stats_router.MESURES.items():
            for dimension in meta["dimensions"]:
                with self.subTest(mesure=mesure, dimension=dimension):
                    sql, valeurs = stats_router._build_query(
                        mesure, [dimension], "2025-01-01", "2025-12-31", None)
                    self._lignes(sql, valeurs)

    def test_le_filtre_par_site_ne_casse_pas_les_mesures_sans_site(self):
        """Une valeur ajoutée sans marque décalait tous les paramètres suivants."""
        from routers import stats_router
        sql, valeurs = stats_router._build_query(
            "esr_consultations", ["esr_bouquet"], "2025-01-01", "2025-12-31", 1)
        lignes = self._lignes(sql, valeurs)
        self.assertEqual(sum(int(l["valeur"]) for l in lignes), self.TOTAL_CONSULTATIONS)

    def test_une_dimension_etrangere_a_la_mesure_est_refusee(self):
        from fastapi import HTTPException
        from routers import stats_router
        with self.assertRaises(HTTPException) as capture:
            stats_router._build_query("esr_consultations", ["section"], None, None, None)
        self.assertEqual(capture.exception.status_code, 400)

    # ── Le rapport de bout en bout ──────────────────────────────────────────

    def test_le_tableau_annuel_s_exporte_en_tableur(self):
        """Consultations par bouquet et coût par usage à côté, dans un classeur."""
        from services.formats_export import construire_xlsx
        from routers import stats_router

        lignes = self._croisement("esr_cout_par_usage", ["esr_bouquet"])
        resultat = {"colonnes": ["bouquet", "consultations", "depense",
                                 "titres_rapproches", "titres_bouquet", "valeur"],
                    "mesure": "esr_cout_par_usage",
                    "mesure_label": stats_router.MESURES["esr_cout_par_usage"]["label"]}
        titres = stats_router._titres_colonnes(resultat)
        self.assertIn("Consultations relevées", titres)
        self.assertIn("Dépense annuelle (€)", titres)
        classeur = construire_xlsx(resultat["colonnes"], lignes, titres=titres,
                                   nom_feuille="Coût par consultation")
        self.assertTrue(classeur.startswith(b"PK"))
        self.assertGreater(len(classeur), 500)


# ── Jeu d'essai ─────────────────────────────────────────────────────────────

def _nettoyer(conn):
    cur = conn.cursor()
    cur.execute("DELETE u FROM esr_usages u JOIN esr_sushi_comptes c ON c.id = u.compte_id "
                "WHERE c.nom LIKE %s", (MARQUE + "%",))
    cur.execute("DELETE FROM esr_sushi_comptes WHERE nom LIKE %s", (MARQUE + "%",))
    cur.execute("DELETE l FROM acq_lignes_commande l JOIN acq_notices n ON n.id = l.acq_notice_id "
                "WHERE n.titre LIKE %s", (MARQUE + "%",))
    cur.execute("DELETE FROM acq_notices WHERE titre LIKE %s", (MARQUE + "%",))
    cur.execute("DELETE FROM acq_commandes WHERE numero LIKE %s", ("ESR-ESSAI%",))
    cur.execute("DELETE FROM acq_fournisseurs WHERE nom LIKE %s", (MARQUE + "%",))
    cur.execute("DELETE FROM poldoc_enveloppes WHERE nom IN "
                "('Documentation électronique — sciences', 'Crédits centraux', "
                " 'Crédits de composante')")
    cur.execute("DELETE t FROM re_titres t JOIN re_bouquets b ON b.id = t.bouquet_id "
                "WHERE b.identifiant LIKE %s", (MARQUE + "%",))
    cur.execute("DELETE FROM re_bouquets WHERE identifiant LIKE %s", (MARQUE + "%",))
    cur.execute("DELETE FROM re_fournisseurs WHERE code LIKE %s", (MARQUE + "%",))
    conn.commit()
    cur.close()


# Les relevés du jeu d'essai : identifiant de revue, métrique, mois, valeur.
RELEVES = [
    ("TR_J1", "11111111", "Revue de physique", sushi.METRIQUE_DE_REFERENCE, "2025-01", 100),
    ("TR_J1", "11111111", "Revue de physique", sushi.METRIQUE_DE_REFERENCE, "2025-02", 50),
    ("TR_J1", "22222222", "Revue de chimie", sushi.METRIQUE_DE_REFERENCE, "2025-01", 40),
    ("TR_J1", "33333333", "Revue de lettres", sushi.METRIQUE_DE_REFERENCE, "2025-01", 30),
    ("TR_J1", "99999999", "Revue non suivie", sushi.METRIQUE_DE_REFERENCE, "2025-01", 7),
    ("TR_J1", "11111111", "Revue de physique", "No_License", "2025-01", 5),
    ("TR_J1", "11111111", "Revue de physique", "Limit_Exceeded", "2025-01", 3),
    ("PR", "", "Plateforme boréale", "Searches_Regular", "2025-01", 500),
]


def _creer_jeu_d_essai(conn):
    cur = conn.cursor()

    cur.execute("INSERT INTO re_fournisseurs (code, nom) VALUES (%s, %s)",
                (MARQUE + "-F1", "Éditions boréales"))
    fournisseur_1 = cur.lastrowid
    cur.execute("INSERT INTO re_fournisseurs (code, nom) VALUES (%s, %s)",
                (MARQUE + "-F2", "Presses du Levant"))
    fournisseur_2 = cur.lastrowid

    bouquets = {}
    for suffixe, nom, fournisseur, statut, cout in (
            ("B1", "Bouquet Sciences", fournisseur_1, "actif", 12000),
            ("B2", "Bouquet Lettres", fournisseur_2, "actif", 3000),
            ("B3", "Bouquet Archives", fournisseur_1, "non_actif", 999),
            ("B4", "Bouquet sans coût", fournisseur_2, "actif", None)):
        cur.execute("INSERT INTO re_bouquets (identifiant, nom, fournisseur_id, statut, "
                    "cout_annuel) VALUES (%s, %s, %s, %s, %s)",
                    (f"{MARQUE}-{suffixe}", nom, fournisseur, statut, cout))
        bouquets[suffixe] = cur.lastrowid

    # Le premier piège : la revue de physique figure deux fois dans le même
    # bouquet, sous deux lignes du fichier de l'éditeur.
    # Le second : le bouquet Lettres reprend la même revue.
    for bouquet, titre, imprime, en_ligne in (
            ("B1", "Revue de physique", "1111-1111", ""),
            ("B1", "Revue de chimie", "", "2222-2222"),
            ("B1", "Revue de physique (seconde ligne)", "1111-1111", ""),
            ("B2", "Revue de lettres", "3333-3333", ""),
            ("B2", "Revue de physique (reprise)", "1111-1111", ""),
            ("B3", "Revue ancienne", "4444-4444", ""),
            ("B4", "Revue jamais consultée", "5555-5555", "")):
        cur.execute("INSERT INTO re_titres (bouquet_id, publication_title, print_identifier, "
                    "online_identifier) VALUES (%s, %s, %s, %s)",
                    (bouquets[bouquet], titre, imprime, en_ligne))

    cur.execute("INSERT INTO esr_sushi_comptes (nom, fournisseur_id, url_base, plateforme) "
                "VALUES (%s, %s, %s, %s)",
                (MARQUE + " — plateforme boréale", fournisseur_1,
                 "https://exemple.invalide/sushi", "Plateforme boréale"))
    compte = cur.lastrowid

    for rapport, issn, titre, metrique, periode, valeur in RELEVES:
        cur.execute(
            "INSERT INTO esr_usages (compte_id, rapport, periode, titre, cle_titre, issn, "
            "metrique, valeur, plateforme) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (compte, rapport, periode, titre, f"issn:{issn}" if issn else f"titre:{titre}",
             issn, metrique, valeur, "Plateforme boréale"))

    # Imputation budgétaire : le bouquet Sciences tient sur une seule ligne de
    # crédit, le bouquet Lettres est partagé entre deux — et la vue doit le dire
    # plutôt que d'en choisir une.
    enveloppes = {}
    for nom in ("Documentation électronique — sciences", "Crédits centraux",
                "Crédits de composante"):
        cur.execute("INSERT INTO poldoc_enveloppes (nom, criteres, annee, montant_cible) "
                    "VALUES (%s, %s, %s, %s)", (nom, "{}", 2025, 50000))
        enveloppes[nom] = cur.lastrowid

    cur.execute("INSERT INTO acq_fournisseurs (nom) VALUES (%s)", (MARQUE + " — libraire",))
    acq_fournisseur = cur.lastrowid
    cur.execute("INSERT INTO acq_commandes (fournisseur_id, numero, date_commande) "
                "VALUES (%s, %s, '2025-01-15')", (acq_fournisseur, "ESR-ESSAI-1"))
    commande = cur.lastrowid

    for bouquet, enveloppes_ligne in (("B1", ["Documentation électronique — sciences"]),
                                      ("B2", ["Crédits centraux", "Crédits de composante"])):
        cur.execute("INSERT INTO acq_notices (titre, re_bouquet_id) VALUES (%s, %s)",
                    (f"{MARQUE} — abonnement {bouquet}", bouquets[bouquet]))
        notice = cur.lastrowid
        for nom_enveloppe in enveloppes_ligne:
            cur.execute("INSERT INTO acq_lignes_commande (commande_id, acq_notice_id, quantite, "
                        "prix_unitaire, exercice, enveloppe_id) VALUES (%s, %s, 1, %s, 2025, %s)",
                        (commande, notice, 6000, enveloppes[nom_enveloppe]))

    conn.commit()
    cur.close()


if __name__ == "__main__":
    unittest.main()
