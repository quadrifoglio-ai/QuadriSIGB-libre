"""Type de cote, localisation temporaire et zones locales de l'exemplaire.

Tests légers sans base : liste fermée des systèmes de cotation, expression SQL
de la localisation utile, schéma ExemplaireIn, colonnes persistées, actions par
lot, colonnes d'export, reprise de données et tâche de nuit.

Usage : docker exec quadrisigb-api python -m unittest test_exemplaire_cotation
"""
import datetime
import inspect
import unittest

from routers.exemplaires import ExemplaireIn, _FIELDS, _vals
from services import exemplaire_cotation
from services import localisation_temporaire


class TestTypesCote(unittest.TestCase):
    def test_les_quatre_systemes_sont_offerts(self):
        codes = exemplaire_cotation.CODES_COTE
        for attendu in ("dewey", "cdu", "nlm", "maison"):
            self.assertIn(attendu, codes)

    def test_la_liste_est_fermee(self):
        self.assertFalse(exemplaire_cotation.valide("marc21"))
        self.assertTrue(exemplaire_cotation.valide("nlm"))

    def test_un_type_vide_reste_acceptable(self):
        # Tous les fonds ne cotent pas : un exemplaire de prêt direct n'a pas de cote.
        self.assertTrue(exemplaire_cotation.valide(None))
        self.assertTrue(exemplaire_cotation.valide(""))

    def test_le_libelle_est_lisible(self):
        self.assertEqual(exemplaire_cotation.libelle("nlm"),
                         "Classification de la National Library of Medicine")
        self.assertEqual(exemplaire_cotation.libelle("inconnu"), "")


class FauxCurseur:
    """Curseur minimal rendant une ligne fixe, pour éprouver la valeur par site."""

    def __init__(self, ligne):
        self.ligne = ligne
        self.requetes = []

    def execute(self, sql, params=None):
        self.requetes.append((sql, params))

    def fetchone(self):
        return self.ligne


class TestDefautParSite(unittest.TestCase):
    def test_le_reglage_du_site_est_rendu(self):
        cur = FauxCurseur({"cote_type_defaut": "nlm"})
        self.assertEqual(exemplaire_cotation.type_par_defaut(cur, 3), "nlm")

    def test_un_reglage_absurde_retombe_sur_dewey(self):
        cur = FauxCurseur({"cote_type_defaut": "zzz"})
        self.assertEqual(exemplaire_cotation.type_par_defaut(cur, 3), "dewey")

    def test_site_inconnu_retombe_sur_dewey(self):
        cur = FauxCurseur(None)
        self.assertEqual(exemplaire_cotation.type_par_defaut(cur, 99), "dewey")

    def test_sans_site_aucune_requete_n_est_lancee(self):
        cur = FauxCurseur({"cote_type_defaut": "nlm"})
        self.assertEqual(exemplaire_cotation.type_par_defaut(cur, None), "dewey")
        self.assertEqual(cur.requetes, [])


class TestLocalisationTemporaire(unittest.TestCase):
    def test_l_expression_verifie_l_echeance(self):
        sql = localisation_temporaire.sql_localisation_effective("e")
        self.assertIn("e.localisation_temporaire", sql)
        self.assertIn("CURDATE()", sql)
        self.assertIn("ELSE e.localisation END", sql)

    def test_l_expression_suit_l_alias(self):
        self.assertIn("x.localisation_temporaire",
                      localisation_temporaire.sql_localisation_effective("x"))

    def test_un_deplacement_en_cours_vaut(self):
        aujourdhui = datetime.date(2026, 9, 1)
        self.assertTrue(localisation_temporaire.est_en_cours(
            "Vitrine", datetime.date(2026, 9, 30), aujourdhui))

    def test_le_dernier_jour_compte_encore(self):
        aujourdhui = datetime.date(2026, 9, 30)
        self.assertTrue(localisation_temporaire.est_en_cours(
            "Vitrine", datetime.date(2026, 9, 30), aujourdhui))

    def test_une_echeance_passee_ne_vaut_plus(self):
        aujourdhui = datetime.date(2026, 10, 1)
        self.assertFalse(localisation_temporaire.est_en_cours(
            "Vitrine", datetime.date(2026, 9, 30), aujourdhui))

    def test_sans_echeance_le_deplacement_dure(self):
        # Un chantier dont personne ne connaît le terme : l'agent le lèvera.
        self.assertTrue(localisation_temporaire.est_en_cours(
            "Réserve", None, datetime.date(2030, 1, 1)))

    def test_sans_localisation_rien_ne_vaut(self):
        self.assertFalse(localisation_temporaire.est_en_cours(
            "", datetime.date(2030, 1, 1), datetime.date(2026, 1, 1)))

    def test_le_retour_est_journalise_avant_d_etre_ecrit(self):
        src = inspect.getsource(localisation_temporaire.liberer_echues)
        insertion = src.index("INSERT INTO exemplaire_localisation_hist")
        effacement = src.index("SET localisation_temporaire=NULL")
        self.assertLess(insertion, effacement)
        self.assertIn("'temporaire'", src)


class TestSchemaExemplaire(unittest.TestCase):
    def test_les_champs_sont_au_schema(self):
        ex = ExemplaireIn()
        for champ in ("cote_type", "localisation_temporaire", "localisation_temporaire_fin",
                      "zone_locale_1", "zone_locale_2", "zone_locale_3"):
            self.assertTrue(hasattr(ex, champ), champ)

    def test_les_champs_sont_persistes(self):
        for champ in ("cote_type", "localisation_temporaire", "localisation_temporaire_fin",
                      "zone_locale_1", "zone_locale_2", "zone_locale_3"):
            self.assertIn(champ, _FIELDS)

    def test_la_localisation_permanente_reste_un_champ_distinct(self):
        # Le déplacement provisoire ne doit jamais écraser le rayon d'origine.
        self.assertIn("localisation", _FIELDS)
        valeurs = _vals(ExemplaireIn(localisation="Magasin",
                                     localisation_temporaire="Vitrine"))
        self.assertEqual(valeurs["localisation"], "Magasin")
        self.assertEqual(valeurs["localisation_temporaire"], "Vitrine")

    def test_la_date_de_fin_traverse_le_schema(self):
        valeurs = _vals(ExemplaireIn(localisation_temporaire_fin="2026-09-30"))
        self.assertEqual(valeurs["localisation_temporaire_fin"], datetime.date(2026, 9, 30))


class TestValidationListesFermees(unittest.TestCase):
    def test_la_creation_et_la_modification_controlent(self):
        from routers import exemplaires
        for fonction in (exemplaires.create_exemplaire, exemplaires.update_exemplaire):
            self.assertIn("_valider_listes_fermees", inspect.getsource(fonction))

    def test_une_zone_sans_valeur_declaree_n_est_pas_controlee(self):
        src = inspect.getsource(
            __import__("routers.exemplaires", fromlist=["x"])._valider_listes_fermees)
        self.assertIn("if autorisees and valeur not in autorisees", src)

    def test_le_defaut_du_site_s_applique_a_la_creation(self):
        from routers import exemplaires
        src = inspect.getsource(exemplaires.create_exemplaire)
        self.assertIn("type_par_defaut", src)


class TestRecherchePro(unittest.TestCase):
    def test_les_filtres_existent(self):
        from routers import exemplaires
        signature = inspect.signature(exemplaires.search_exemplaires)
        for parametre in ("cote_type", "zone_locale_1", "zone_locale_2",
                          "zone_locale_3", "deplace"):
            self.assertIn(parametre, signature.parameters)

    def test_les_facettes_couvrent_les_nouveaux_champs(self):
        from routers import exemplaires
        src = inspect.getsource(exemplaires.search_exemplaires)
        for facette in ("cote_type", "zone_locale_1", "zone_locale_2", "zone_locale_3"):
            self.assertIn(f'"{facette}"', src)

    def test_la_liste_rend_la_localisation_utile(self):
        from routers import exemplaires
        self.assertIn("localisation_effective",
                      inspect.getsource(exemplaires.search_exemplaires))


class TestCataloguePublic(unittest.TestCase):
    def test_la_fiche_publique_montre_la_localisation_du_jour(self):
        from routers import opac
        src = inspect.getsource(opac)
        self.assertIn("sql_localisation_effective('e')", src)
        self.assertIn("localisation_permanente", src)

    def test_la_recherche_publique_montre_la_localisation_du_jour(self):
        from routers import search
        src = inspect.getsource(search._build_advanced_query)
        self.assertIn("sql_localisation_effective('e')", src)

    def test_le_filtre_retient_les_deux_localisations(self):
        from routers import search
        fragment, params, _jointure = search._condition_exemplaire("localisation", "Magasin 2")
        self.assertIn("e.localisation", fragment)
        self.assertIn("localisation_temporaire", fragment)
        self.assertIn(" OR ", fragment)
        self.assertEqual(len(params), 2)


class TestTraitementsParLot(unittest.TestCase):
    def test_les_actions_sont_declarees(self):
        from routers.paniers_router import SCALAR_ACTIONS
        for action in ("set_cote_type", "set_zone_locale_1", "set_zone_locale_2",
                       "set_zone_locale_3", "set_localisation_temporaire"):
            self.assertIn(("exemplaire", action), SCALAR_ACTIONS)

    def test_les_actions_sont_annulables(self):
        from routers.paniers_router import _UNDO_ALLOWED
        for colonne in ("cote_type", "zone_locale_1", "localisation_temporaire"):
            self.assertIn(("exemplaires", colonne), _UNDO_ALLOWED)

    def test_le_lot_controle_les_listes_fermees(self):
        from routers import paniers_router
        src = inspect.getsource(paniers_router.execute_action)
        self.assertIn("Type de cote inconnu", src)
        self.assertIn("Valeur hors liste pour la zone locale", src)

    def test_l_envoi_en_exposition_preserve_la_localisation_permanente(self):
        from routers import paniers_router
        src = inspect.getsource(paniers_router.execute_action)
        debut = src.index('a == "set_localisation_temporaire"')
        extrait = src[debut:debut + 900]
        self.assertIn("SET localisation_temporaire=%s", extrait)
        self.assertNotIn("SET localisation=", extrait)


class TestExports(unittest.TestCase):
    def test_les_colonnes_sont_offertes(self):
        from routers.export_router import FIELDS_EXEMPLAIRES, FIELDS_EXEMPLAIRES_UNIFIED
        cles = {c["key"] for c in FIELDS_EXEMPLAIRES}
        for cle in ("cote_type", "localisation_temporaire", "localisation_temporaire_fin",
                    "zone_locale_1", "zone_locale_2", "zone_locale_3"):
            self.assertIn(cle, cles)
        cles_unifiees = {c["key"] for c in FIELDS_EXEMPLAIRES_UNIFIED}
        for cle in ("ex_cote_type", "ex_zone_locale_1", "ex_localisation_temporaire"):
            self.assertIn(cle, cles_unifiees)

    def test_les_zones_inactives_disparaissent_du_choix(self):
        from routers import export_router
        src = inspect.getsource(export_router._zones_locales_nommees)
        self.assertIn('if not zone or not zone["actif"]', src)
        self.assertIn("continue", src)

    def test_le_type_de_cote_sort_en_clair(self):
        from routers import export_router
        self.assertIn("exemplaire_cotation.libelle",
                      inspect.getsource(export_router._query_exemplaires))

    def test_l_en_tete_porte_le_nom_de_la_zone(self):
        # Le choix des colonnes propose « Programme d'enseignement » : le fichier
        # produit doit porter le même mot, sinon le destinataire ne s'y retrouve pas.
        from routers import export_router
        src = inspect.getsource(export_router.do_export)
        self.assertIn("_zones_locales_nommees(conn, \"\", definitions)", src)
        self.assertNotIn("FIELDS_MAP[entity_type], entity_type", src)

    def test_le_filtre_de_deplacement_vaut_aussi_a_l_export(self):
        from routers import export_router
        src = inspect.getsource(export_router._query_exemplaires)
        self.assertIn('filters.get("deplace")', src)


class TestReprise(unittest.TestCase):
    def test_le_pivot_porte_les_champs(self):
        from migration.pivot import ExemplairePivot
        ex = ExemplairePivot(code_barres="X", notice_source_id="b1")
        for champ in ("cote_type", "zone_locale_1", "zone_locale_2", "zone_locale_3"):
            self.assertTrue(hasattr(ex, champ), champ)

    def test_le_chargeur_ecrit_les_champs(self):
        from migration import loaders
        src = inspect.getsource(loaders.load_exemplaire)
        self.assertIn("cote_type", src)
        self.assertIn("zone_locale_1", src)
        # Les valeurs reprises entrent au référentiel, sinon la fiche migrée
        # deviendrait inéditable.
        self.assertIn("INSERT IGNORE INTO exemplaire_zones_locales_valeurs", src)


class TestParametrage(unittest.TestCase):
    def test_le_site_porte_son_type_de_cote_par_defaut(self):
        from routers.sites import SiteIn, COLS, COLS_ECRITURE
        self.assertTrue(hasattr(SiteIn(code="X", nom="X"), "cote_type_defaut"))
        self.assertIn("cote_type_defaut", COLS)
        self.assertIn("cote_type_defaut", COLS_ECRITURE)

    def test_le_site_refuse_un_systeme_inconnu(self):
        from routers import sites
        self.assertIn("Type de cote inconnu", inspect.getsource(sites._valeurs_ecriture))

    def test_le_referentiel_des_zones_est_servi(self):
        from routers import zones_locales_router
        chemins = {r.path for r in zones_locales_router.router.routes}
        self.assertIn("/api/zones-locales-exemplaire", chemins)
        self.assertIn("/api/zones-locales-exemplaire/{numero}", chemins)
        self.assertIn("/api/zones-locales-exemplaire/{numero}/valeurs", chemins)
        self.assertIn("/api/zones-locales-exemplaire/valeurs/{valeur_id}", chemins)

    def test_une_zone_activee_doit_porter_un_nom(self):
        from routers import zones_locales_router
        self.assertIn("Une zone activée doit porter un nom",
                      inspect.getsource(zones_locales_router.modifier))

    def test_une_valeur_employee_ne_se_supprime_pas(self):
        from routers import zones_locales_router
        self.assertIn("corrigez-les d'abord",
                      inspect.getsource(zones_locales_router.supprimer_valeur))

    def test_le_referentiel_est_monte_dans_l_application(self):
        import main
        source = inspect.getsource(main)
        self.assertIn("app.include_router(zones_locales_router)", source)

    def test_la_liste_des_types_de_cote_est_servie(self):
        from routers.exemplaires import router
        chemins = {r.path for r in router.routes}
        self.assertIn("/api/exemplaires/refs/types-cote", chemins)


class TestMigrationEtCron(unittest.TestCase):
    def test_la_migration_pose_colonnes_et_tables(self):
        import init_db
        src = inspect.getsource(init_db.add_exemplaire_cotation_zones_locales)
        for attendu in ("cote_type", "localisation_temporaire", "zone_locale_1",
                        "exemplaire_zones_locales", "exemplaire_zones_locales_valeurs",
                        "cote_type_defaut"):
            self.assertIn(attendu, src)

    def test_la_migration_est_appelee_a_l_installation(self):
        import init_db
        self.assertIn("add_exemplaire_cotation_zones_locales(conn)",
                      inspect.getsource(init_db.wait_and_init))

    def test_la_tache_de_nuit_libere_les_echeances(self):
        import scheduler
        src = inspect.getsource(scheduler._run_localisations_temporaires)
        self.assertIn("liberer_echues", src)
        self.assertIn("localisation_temporaire", src)

    def test_la_tache_est_planifiee(self):
        import scheduler
        self.assertIn("id=\"localisations_temporaires\"", inspect.getsource(scheduler.start))


if __name__ == "__main__":
    unittest.main()
