"""Initialisation du schéma + seed grilles."""
import re
import mysql.connector, os, sys, time, json

# ── Surveillance des migrations ─────────────────────────────────────────────
#
# Les migrations sont écrites pour être rejouées : la plupart entourent leur
# ALTER d'un filet qui avale l'erreur, puisque sur une base déjà installée
# l'objet existe et le serveur refuse poliment. Ce filet ne faisait aucune
# différence entre « c'est déjà fait » et « je ne comprends pas ce que tu
# demandes ». Une colonne posée après un repère qui n'existe pas encore, une
# clé étrangère vers une table pas encore créée, une syntaxe refusée : tout
# passait sous silence, l'installation annonçait « DB initialisée », et le
# produit était mort sur une base vierge.
#
# Chaque instruction refusée est donc relevée ici, avec son rang, la migration
# qui l'a émise et le message du serveur. Ce qui relève du rejeu se tait ; le
# reste se signale, et sur une installation neuve arrête l'installation.

# Refus qui signifient « c'est déjà en place » : ils sont attendus dès qu'une
# migration est rejouée sur une base constituée.
REFUS_DE_REJEU = {
    1007: "base déjà existante",
    1022: "clé déjà présente",
    1050: "table déjà existante",
    1060: "colonne déjà présente",
    1061: "index déjà présent",
    1062: "valeur déjà présente",
    1068: "clé primaire déjà définie",
    1091: "objet déjà absent",
    1304: "procédure déjà existante",
    1359: "déclencheur déjà existant",
    1826: "contrainte déjà présente",
}

ANOMALIES = []      # instructions refusées pour un autre motif
_RANG = [0]         # rang de l'instruction dans la séquence d'installation


def _origine():
    """Nom de la migration qui a émis l'instruction."""
    try:
        cadre = sys._getframe(2)
        for _ in range(6):
            nom = cadre.f_code.co_name
            if nom not in ("execute", "executemany", "_origine"):
                return nom
            cadre = cadre.f_back
    except Exception:
        pass
    return "migration inconnue"


def _relever(instruction, souci, origine):
    """Classe un refus du serveur ; ne relève que ce qui n'est pas un rejeu."""
    code = getattr(souci, "errno", None)
    if code in REFUS_DE_REJEU:
        return
    ANOMALIES.append({
        "rang": _RANG[0],
        "migration": origine,
        "instruction": " ".join(str(instruction).split())[:220],
        "code": code,
        "message": str(souci).split("\n")[0][:300],
    })


class _CurseurSurveille:
    """Curseur qui relève les instructions refusées avant de les relancer."""

    def __init__(self, curseur):
        self._curseur = curseur

    def execute(self, instruction, *args, **kwargs):
        _RANG[0] += 1
        origine = _origine()
        try:
            return self._curseur.execute(instruction, *args, **kwargs)
        except Exception as souci:
            _relever(instruction, souci, origine)
            raise

    def executemany(self, instruction, *args, **kwargs):
        _RANG[0] += 1
        origine = _origine()
        try:
            return self._curseur.executemany(instruction, *args, **kwargs)
        except Exception as souci:
            _relever(instruction, souci, origine)
            raise

    def __getattr__(self, nom):
        return getattr(self._curseur, nom)

    def __iter__(self):
        return iter(self._curseur)

    def __enter__(self):
        self._curseur.__enter__()
        return self

    def __exit__(self, *args):
        return self._curseur.__exit__(*args)


class _ConnexionSurveillee:
    """Connexion qui ne rend que des curseurs surveillés."""

    def __init__(self, connexion):
        self._connexion = connexion

    def cursor(self, *args, **kwargs):
        return _CurseurSurveille(self._connexion.cursor(*args, **kwargs))

    def __getattr__(self, nom):
        return getattr(self._connexion, nom)

    def __enter__(self):
        self._connexion.__enter__()
        return self

    def __exit__(self, *args):
        return self._connexion.__exit__(*args)


def _base_vierge(connexion):
    """Une base sans aucune table est une installation neuve."""
    curseur = connexion.cursor()
    curseur.execute("SELECT COUNT(*) FROM information_schema.tables "
                    "WHERE table_schema = DATABASE()")
    nombre = curseur.fetchone()[0]
    curseur.close()
    return nombre == 0


def verdict_migrations(installation_neuve):
    """Rend compte des instructions refusées ; arrête une installation neuve.

    Sur une base déjà constituée, le compte rendu est imprimé mais l'instance
    démarre : elle tourne déjà, et l'exploitant doit pouvoir la relancer pour
    corriger. Sur une base vierge, l'installation s'arrête : mieux vaut un
    conteneur qui refuse de démarrer qu'un logiciel qui s'annonce installé et
    tombe à la première écriture.
    """
    if not ANOMALIES:
        if installation_neuve:
            print("Migrations : aucune instruction refusée sur cette base neuve.")
        return
    print()
    print("=" * 78)
    print("MIGRATIONS REFUSÉES PAR LE SERVEUR — %d instruction(s)" % len(ANOMALIES))
    print("=" * 78)
    for anomalie in ANOMALIES:
        print("  · migration %s, instruction n° %d" % (anomalie["migration"], anomalie["rang"]))
        print("    %s" % anomalie["instruction"])
        print("    erreur %s : %s" % (anomalie["code"], anomalie["message"]))
    print("=" * 78)
    if installation_neuve:
        print("Installation interrompue : le schéma de cette base neuve est incomplet.")
        print("Corriger les migrations ci-dessus avant de relancer l'installation.")
        raise SystemExit(1)
    print("Base déjà installée : le démarrage se poursuit, mais ces instructions")
    print("n'ont pas été appliquées et le schéma peut être incomplet.")
    print()


def wait_and_init():
    cfg = {
        "host": os.getenv("DB_HOST", "db"),
        "database": os.getenv("DB_NAME", "quadrisigb_db"),
        "user": os.getenv("DB_USER", "root"),
        "password": os.getenv("DB_PASS", "changeme"),
    }
    for _ in range(30):
        try:
            conn = mysql.connector.connect(**cfg)
            break
        except:
            time.sleep(2)

    # L'état de la base est relevé avant la première création : c'est lui qui
    # décide si une migration refusée doit arrêter l'installation.
    installation_neuve = _base_vierge(conn)
    conn = _ConnexionSurveillee(conn)

    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS notices (
            id INT AUTO_INCREMENT PRIMARY KEY,
            type_doc ENUM('monographie','periodique','dvd','numerique','manuscrit','carte','texte_imprime','musique_notee','video','document_sonore','musique','ressource_electronique','multimedia','objet') DEFAULT 'monographie',
            statut ENUM('en_cours','valide','supprime') DEFAULT 'en_cours',
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW()
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS zones (
            id INT AUTO_INCREMENT PRIMARY KEY,
            notice_id INT NOT NULL,
            code VARCHAR(3) NOT NULL,
            ind1 CHAR(1) DEFAULT ' ',
            ind2 CHAR(1) DEFAULT ' ',
            position INT DEFAULT 0,
            FOREIGN KEY (notice_id) REFERENCES notices(id) ON DELETE CASCADE,
            INDEX idx_notice (notice_id),
            INDEX idx_code (code)
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS sous_zones (
            id INT AUTO_INCREMENT PRIMARY KEY,
            zone_id INT NOT NULL,
            code CHAR(1) NOT NULL,
            valeur TEXT,
            position INT DEFAULT 0,
            FOREIGN KEY (zone_id) REFERENCES zones(id) ON DELETE CASCADE,
            INDEX idx_zone (zone_id)
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS grilles (
            id INT AUTO_INCREMENT PRIMARY KEY,
            nom VARCHAR(100) NOT NULL,
            type_doc VARCHAR(50) NOT NULL,
            description TEXT,
            is_default TINYINT(1) DEFAULT 0,
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW()
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS grille_zones (
            id INT AUTO_INCREMENT PRIMARY KEY,
            grille_id INT NOT NULL,
            code VARCHAR(3) NOT NULL,
            position INT DEFAULT 0,
            obligatoire TINYINT(1) DEFAULT 0,
            FOREIGN KEY (grille_id) REFERENCES grilles(id) ON DELETE CASCADE,
            INDEX idx_grille (grille_id)
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS grille_sous_zones (
            id INT AUTO_INCREMENT PRIMARY KEY,
            grille_zone_id INT NOT NULL,
            code CHAR(1) NOT NULL,
            position INT DEFAULT 0,
            obligatoire TINYINT(1) DEFAULT 0,
            visible TINYINT(1) DEFAULT 1,
            FOREIGN KEY (grille_zone_id) REFERENCES grille_zones(id) ON DELETE CASCADE
        )
    """)

    conn.commit()

    # Seed si pas encore de grilles
    cur.execute("SELECT COUNT(*) FROM grilles")
    if cur.fetchone()[0] == 0:
        _seed_grilles(cur, conn)

    add_exemplaires_table(conn)
    add_search_tables(conn)
    add_users_table(conn)
    add_usagers_tables(conn)
    add_circulation_tables(conn)
    add_duree_pret_columns(conn)
    add_multisite(conn)
    add_periodiques_tables(conn)
    add_amendes_tables(conn)
    add_autorites_tables(conn)
    add_z3950_tables(conn)
    add_paniers_tables(conn)
    add_refs_tables(conn)
    add_cotes_tables(conn)
    add_public_tables(conn)
    add_notifications_tables(conn)
    add_recolement_column(conn)
    add_reservations_table(conn)
    add_transit_tables(conn)
    add_regles_circulation(conn)
    add_nb_prolongations_column(conn)
    add_notice_relations_table(conn)
    add_retour_reclame_column(conn)
    add_pret_sur_place_et_note(conn)
    add_webkiosk_params(conn)
    add_usager_marqueurs_tables(conn)
    add_materiel_tables(conn)
    add_oidc_params(conn)
    add_saml_params(conn)
    add_acquisitions_tables(conn)
    add_acq_suggestions_table(conn)
    add_support_tables(conn)
    add_action_culturelle_tables(conn)
    add_poldoc_tables(conn)
    add_planning_bridge_params(conn)
    add_ncip_params(conn)
    add_enrichment(conn)
    add_preinscriptions(conn)
    add_cc_creneau(conn)
    add_catalogue_commandes_param(conn)
    add_batch_operations(conn)
    add_analyse_rapports_table(conn)
    add_rapport_planifications(conn)
    add_synonymes_recherche(conn)
    add_rameau_import_jobs(conn)
    add_autorite_renvois_relations(conn)
    add_usager_consent_columns(conn)
    add_types_doc_exemplaire_table(conn)
    add_menu_config_table(conn)
    add_panier_pointage_columns(conn)
    add_modeles_export_table(conn)
    add_thesaurus_tables(conn)
    add_exemplaire_flottant(conn)
    add_usager_listes_tables(conn)
    add_usager_avis_table(conn)
    add_usager_alertes_table(conn)
    add_circulation_log_table(conn)
    add_portefeuille_mouvements_table(conn)
    add_kiosk_tables(conn)
    add_image_contrats_tables(conn)
    add_exemplaire_reservable(conn)
    add_type_doc_natures(conn)
    add_statut_desherbee(conn)
    add_desherbage_tables(conn)
    add_frequentation_table(conn)
    add_recherches_enregistrees_table(conn)
    add_reseaux_table(conn)
    # Les tables des ressources électroniques passent avant add_fonds_table :
    # celle-ci crée esr_sushi_comptes, dont la clé étrangère pointe vers
    # re_fournisseurs. Sur une base vierge, l'ordre inverse faisait échouer la
    # création et interrompait toutes les migrations suivantes — sans effet sur
    # une base en service, mais une installation neuve partait amputée.
    add_ressources_electroniques_tables(conn)
    # Les licences portent une clé étrangère vers re_bouquets : elles passent
    # juste après la table qu'elles complètent.
    add_re_licences(conn)
    add_fonds_table(conn)
    add_exemplaire_localisation_hist_table(conn)
    add_localisations_hier_table(conn)
    migrate_flat_localisations(conn)
    add_peb_tables(conn)
    add_oai_sources_table(conn)
    add_rss_externe_table(conn)
    add_liens_856_verif_table(conn)
    add_dam_contrats_tables(conn)
    add_re_acquisitions_liaison(conn)
    add_cas_server_tables(conn)
    add_ead_import_tables(conn)
    add_exemplaire_mode_acquisition(conn)
    add_acq_archivage_et_resa_anticipee(conn)
    add_import_dedup_params(conn)
    add_batch_jobs(conn)
    add_exemplaire_champs_avances(conn)
    add_recherche_public_a3(conn)
    add_periodiques_relances_a4(conn)
    add_admin_a5(conn)
    add_portail_a6(conn)
    add_ac_rappels_a6(conn)
    add_usagers_champs_reseau_c1(conn)
    add_pilon_c2(conn)
    add_acces_expiration_c3(conn)
    add_recherche_federee(conn)
    add_audit_securite(conn)
    add_verrouillage_compte(conn)
    add_verrou_cartes(conn)
    add_siem(conn)
    add_historique_catalogage(conn)
    add_usager_fusion_column(conn)
    add_preferences_ia_agent(conn)
    add_poldoc_budget(conn)
    add_profils_habilitation(conn)
    add_site_fiche_complements(conn)
    add_fermetures_communes(conn)
    # La file de réindexation porte une clé étrangère vers `autorites` : elle
    # passe donc après add_autorites_tables, appelé bien plus haut.
    add_regroupement_oeuvres(conn)
    # Après add_fonds_table, qui crée esr_usagers_donnees : la reprise de
    # l'historique y lit les champs de statistique de l'enseignement supérieur.
    # Avant les vues analytiques, qui exposent les colonnes ajoutées ici.
    add_prets_caracterisation(conn)
    # Après add_multisite, qui crée la table sites où se règle le type de cote
    # par défaut de chaque bibliothèque.
    add_exemplaire_cotation_zones_locales(conn)
    # Après les tables des acquisitions, des budgets, des abonnements et des règles
    # de circulation, que le fonctionnement en réseau complète.
    add_fonctionnement_reseau(conn)
    # Communication avec les lecteurs et compléments de circulation.
    from services import schema_communication
    schema_communication.assurer(conn)
    import migrations_catalogue
    migrations_catalogue.appliquer(conn)
    # Console de reprise multi-bases : tables propres et colonnes facultatives.
    from migration import schema as schema_reprise
    schema_reprise.assurer(conn)
    add_second_facteur_par_classe(conn)
    from services import exploitation_schema
    exploitation_schema.assurer(conn)

    import migrations_portail
    migrations_portail.appliquer(conn)

    import migrations_complements
    migrations_complements.appliquer(conn)

    import migrations_interop
    migrations_interop.appliquer(conn)

    # Couche décisionnelle ouverte : vues analytiques exploitables par un BI tiers (Metabase/Superset)
    try:
        from services.analytics_views import create_views
        created = create_views(conn)
        print(f"Vues analytiques (couche BI) OK : {', '.join(created)}.")
    except Exception as e:
        print(f"Vues analytiques : ignorées ({e})")

    cur.close()
    conn.close()
    verdict_migrations(installation_neuve)
    print("DB initialisée.")


GRILLE_MONOGRAPHIE = {
    "nom": "Monographie",
    "type_doc": "monographie",
    "description": "Grille standard pour les livres (UNIMARC)",
    "is_default": 1,
    "zones": [
        {"code": "010", "obligatoire": 0, "sous_zones": [
            {"code": "a", "obligatoire": 0}, {"code": "z", "obligatoire": 0}]},
        {"code": "101", "obligatoire": 0, "sous_zones": [
            {"code": "a", "obligatoire": 0}]},
        {"code": "102", "obligatoire": 0, "sous_zones": [
            {"code": "a", "obligatoire": 0}]},
        {"code": "200", "obligatoire": 1, "sous_zones": [
            {"code": "a", "obligatoire": 1}, {"code": "e", "obligatoire": 0},
            {"code": "f", "obligatoire": 0}, {"code": "g", "obligatoire": 0}]},
        {"code": "205", "obligatoire": 0, "sous_zones": [
            {"code": "a", "obligatoire": 0}]},
        {"code": "210", "obligatoire": 0, "sous_zones": [
            {"code": "a", "obligatoire": 0}, {"code": "c", "obligatoire": 0},
            {"code": "d", "obligatoire": 0}]},
        {"code": "215", "obligatoire": 0, "sous_zones": [
            {"code": "a", "obligatoire": 0}, {"code": "c", "obligatoire": 0},
            {"code": "d", "obligatoire": 0}]},
        {"code": "225", "obligatoire": 0, "sous_zones": [
            {"code": "a", "obligatoire": 0}, {"code": "v", "obligatoire": 0},
            {"code": "x", "obligatoire": 0}]},
        {"code": "300", "obligatoire": 0, "sous_zones": [
            {"code": "a", "obligatoire": 0}]},
        {"code": "330", "obligatoire": 0, "sous_zones": [
            {"code": "a", "obligatoire": 0}]},
        {"code": "606", "obligatoire": 0, "sous_zones": [
            {"code": "a", "obligatoire": 0}, {"code": "x", "obligatoire": 0}]},
        {"code": "700", "obligatoire": 0, "sous_zones": [
            {"code": "a", "obligatoire": 0}, {"code": "b", "obligatoire": 0},
            {"code": "4", "obligatoire": 0}]},
        {"code": "701", "obligatoire": 0, "sous_zones": [
            {"code": "a", "obligatoire": 0}, {"code": "b", "obligatoire": 0},
            {"code": "4", "obligatoire": 0}]},
        {"code": "801", "obligatoire": 0, "sous_zones": [
            {"code": "a", "obligatoire": 0}, {"code": "b", "obligatoire": 0},
            {"code": "c", "obligatoire": 0}]},
    ]
}

GRILLE_DVD = {
    "nom": "DVD / Vidéo",
    "type_doc": "dvd",
    "description": "Grille pour les documents audiovisuels",
    "is_default": 1,
    "zones": [
        {"code": "010", "obligatoire": 0, "sous_zones": [
            {"code": "a", "obligatoire": 0}]},
        {"code": "101", "obligatoire": 0, "sous_zones": [
            {"code": "a", "obligatoire": 0}]},
        {"code": "200", "obligatoire": 1, "sous_zones": [
            {"code": "a", "obligatoire": 1}, {"code": "b", "obligatoire": 0},
            {"code": "f", "obligatoire": 0}]},
        {"code": "210", "obligatoire": 0, "sous_zones": [
            {"code": "a", "obligatoire": 0}, {"code": "c", "obligatoire": 0},
            {"code": "d", "obligatoire": 1}]},
        {"code": "215", "obligatoire": 0, "sous_zones": [
            {"code": "a", "obligatoire": 0}, {"code": "b", "obligatoire": 0},
            {"code": "d", "obligatoire": 0}]},
        {"code": "300", "obligatoire": 0, "sous_zones": [
            {"code": "a", "obligatoire": 0}]},
        {"code": "330", "obligatoire": 0, "sous_zones": [
            {"code": "a", "obligatoire": 0}]},
        {"code": "606", "obligatoire": 0, "sous_zones": [
            {"code": "a", "obligatoire": 0}]},
        {"code": "700", "obligatoire": 0, "sous_zones": [
            {"code": "a", "obligatoire": 0}, {"code": "b", "obligatoire": 0},
            {"code": "4", "obligatoire": 0}]},
        {"code": "801", "obligatoire": 0, "sous_zones": [
            {"code": "b", "obligatoire": 0}, {"code": "c", "obligatoire": 0}]},
    ]
}

GRILLE_PERIODIQUE = {
    "nom": "Périodique",
    "type_doc": "periodique",
    "description": "Grille pour les revues et journaux",
    "is_default": 1,
    "zones": [
        {"code": "011", "obligatoire": 0, "sous_zones": [
            {"code": "a", "obligatoire": 0}]},
        {"code": "101", "obligatoire": 0, "sous_zones": [
            {"code": "a", "obligatoire": 0}]},
        {"code": "200", "obligatoire": 1, "sous_zones": [
            {"code": "a", "obligatoire": 1}, {"code": "e", "obligatoire": 0},
            {"code": "f", "obligatoire": 0}]},
        {"code": "210", "obligatoire": 0, "sous_zones": [
            {"code": "a", "obligatoire": 0}, {"code": "c", "obligatoire": 0},
            {"code": "d", "obligatoire": 0}]},
        {"code": "300", "obligatoire": 0, "sous_zones": [
            {"code": "a", "obligatoire": 0}]},
        {"code": "310", "obligatoire": 0, "sous_zones": [
            {"code": "a", "obligatoire": 0}]},
        {"code": "606", "obligatoire": 0, "sous_zones": [
            {"code": "a", "obligatoire": 0}]},
        {"code": "801", "obligatoire": 0, "sous_zones": [
            {"code": "b", "obligatoire": 0}, {"code": "c", "obligatoire": 0}]},
    ]
}




def add_search_tables(conn):
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS search_facets (
            id INT AUTO_INCREMENT PRIMARY KEY,
            zone_code VARCHAR(3) NOT NULL,
            sous_zone_code CHAR(1) NOT NULL,
            label VARCHAR(100) NOT NULL,
            facet_key VARCHAR(50) NOT NULL UNIQUE,
            position INT DEFAULT 0,
            actif TINYINT(1) DEFAULT 1,
            INDEX idx_actif (actif)
        )
    """)
    conn.commit()
    cur.execute("SELECT COUNT(*) FROM search_facets")
    if cur.fetchone()[0] == 0:
        seed = [
            ("200", "a", "Titre",              "titre",       0, 1),
            ("700", "a", "Auteur",             "auteur",      1, 1),
            ("606", "a", "Sujet",              "sujets",      2, 1),
            ("607", "a", "Lieu",               "lieu",        3, 1),
            ("101", "a", "Langue",             "langue",      4, 1),
            ("102", "a", "Pays",               "pays",        5, 1),
            ("210", "d", "Date de publication","date_pub",    6, 1),
            ("210", "c", "Éditeur",            "editeur",     7, 1),
            ("225", "a", "Collection",         "collection",  8, 1),
            ("010", "a", "ISBN",               "isbn",        9, 0),
        ]
        for z, sz, label, key, pos, actif in seed:
            cur.execute(
                "INSERT INTO search_facets (zone_code, sous_zone_code, label, facet_key, position, actif) VALUES (%s,%s,%s,%s,%s,%s)",
                (z, sz, label, key, pos, actif)
            )
        conn.commit()
    cur.close()

def _seed_grilles(cur, conn):
    for grille in [GRILLE_MONOGRAPHIE, GRILLE_DVD, GRILLE_PERIODIQUE]:
        cur.execute(
            "INSERT INTO grilles (nom, type_doc, description, is_default) VALUES (%s,%s,%s,%s)",
            (grille["nom"], grille["type_doc"], grille["description"], grille["is_default"])
        )
        grille_id = cur.lastrowid
        for i, z in enumerate(grille["zones"]):
            cur.execute(
                "INSERT INTO grille_zones (grille_id, code, position, obligatoire) VALUES (%s,%s,%s,%s)",
                (grille_id, z["code"], i, z["obligatoire"])
            )
            gz_id = cur.lastrowid
            for j, sz in enumerate(z["sous_zones"]):
                cur.execute(
                    "INSERT INTO grille_sous_zones (grille_zone_id, code, position, obligatoire, visible) VALUES (%s,%s,%s,%s,1)",
                    (gz_id, sz["code"], j, sz["obligatoire"])
                )
    conn.commit()
    print("Grilles seed OK.")


# appelé aussi depuis wait_and_init — on ajoute la table si absente
def add_exemplaires_table(conn):
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS exemplaires (
            id INT AUTO_INCREMENT PRIMARY KEY,
            notice_id INT NOT NULL,
            code_barres VARCHAR(50) UNIQUE,
            cote VARCHAR(100),
            localisation VARCHAR(100),
            section VARCHAR(100),
            type_doc VARCHAR(50),
            statut ENUM('disponible','pretee','reservee','perdue','desherbee','en_traitement') DEFAULT 'disponible',
            pret_possible TINYINT(1) DEFAULT 1,
            reservable TINYINT(1) DEFAULT 1,
            date_acquisition DATE,
            prix DECIMAL(10,2),
            note TEXT,
            note_interne TEXT,
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW(),
            FOREIGN KEY (notice_id) REFERENCES notices(id) ON DELETE CASCADE,
            INDEX idx_notice (notice_id),
            INDEX idx_statut (statut)
        )
    """)
    conn.commit()
    cur.close()


def add_users_table(conn):
    cur = conn.cursor()
    cur.execute(
        """CREATE TABLE IF NOT EXISTS utilisateurs (
            id INT AUTO_INCREMENT PRIMARY KEY,
            login VARCHAR(50) NOT NULL UNIQUE,
            email VARCHAR(150) NOT NULL,
            nom VARCHAR(100) NOT NULL,
            prenom VARCHAR(100) NOT NULL,
            password_hash VARCHAR(255) NOT NULL,
            role ENUM('admin_general','user','demo') DEFAULT 'user',
            permissions JSON,
            actif TINYINT(1) DEFAULT 1,
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW(),
            INDEX idx_login (login),
            INDEX idx_actif (actif)
        )"""
    )
    conn.commit()
    cur.execute('SELECT COUNT(*) FROM utilisateurs')
    if cur.fetchone()[0] == 0:
        from auth import hash_password
        import json
        modules = ['catalogage','circulation','usagers','periodiques','rfid','parametres']
        perms = json.dumps({m: True for m in modules})
        cur.execute(
            'INSERT INTO utilisateurs (login, email, nom, prenom, password_hash, role, permissions) VALUES (%s,%s,%s,%s,%s,%s,%s)',
            ('admin', 'admin@quadrisigb.local', 'Admin', 'Super',
             hash_password('admin'), 'admin_general', perms)
        )
        conn.commit()
        print('Utilisateur admin cree (login=admin, mdp=admin).')
    cur.close()

def add_usagers_tables(conn):
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS types_abonnement (
            id INT AUTO_INCREMENT PRIMARY KEY,
            nom VARCHAR(100) NOT NULL,
            type_usager ENUM('individuel','collectivite','tous') DEFAULT 'tous',
            duree_mois INT DEFAULT 12,
            quota_pret INT DEFAULT 5,
            quota_reservation INT DEFAULT 3,
            tarif DECIMAL(8,2) DEFAULT 0.00,
            actif TINYINT(1) DEFAULT 1,
            created_at DATETIME DEFAULT NOW()
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS usagers (
            id INT AUTO_INCREMENT PRIMARY KEY,
            numero VARCHAR(20) NOT NULL UNIQUE,
            type_usager ENUM('individuel','collectivite') DEFAULT 'individuel',
            nom VARCHAR(100) NOT NULL,
            prenom VARCHAR(100),
            raison_sociale VARCHAR(200),
            date_naissance DATE,
            email VARCHAR(150),
            telephone VARCHAR(20),
            adresse VARCHAR(255),
            complement VARCHAR(100),
            code_postal VARCHAR(10),
            ville VARCHAR(100),
            pays VARCHAR(100) DEFAULT 'France',
            type_abonnement_id INT,
            date_inscription DATE,
            date_expiration DATE,
            compte_maitre_id INT,
            solde_portefeuille DECIMAL(8,2) DEFAULT 0.00,
            actif TINYINT(1) DEFAULT 1,
            note TEXT,
            opt_suggestions TINYINT(1) DEFAULT 0,
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW(),
            FOREIGN KEY (type_abonnement_id) REFERENCES types_abonnement(id) ON DELETE SET NULL,
            FOREIGN KEY (compte_maitre_id) REFERENCES usagers(id) ON DELETE SET NULL,
            INDEX idx_numero (numero),
            INDEX idx_nom (nom),
            INDEX idx_actif (actif),
            INDEX idx_maitre (compte_maitre_id)
        )
    """)

    conn.commit()

    # Seed types d'abonnement par défaut
    cur.execute("SELECT COUNT(*) FROM types_abonnement")
    if cur.fetchone()[0] == 0:
        seed = [
            ('Adulte',      'individuel',   12, 10, 5, 0.00),
            ('Enfant',      'individuel',   12, 10, 5, 0.00),
            ('Famille',     'individuel',   12, 20, 8, 0.00),
            ('Collectivité','collectivite', 12, 50, 20, 0.00),
            ('Gratuit',     'tous',         12, 5,  2, 0.00),
        ]
        for nom, tu, duree, qp, qr, tarif in seed:
            cur.execute(
                "INSERT INTO types_abonnement (nom, type_usager, duree_mois, quota_pret, quota_reservation, tarif) "
                "VALUES (%s,%s,%s,%s,%s,%s)",
                (nom, tu, duree, qp, qr, tarif)
            )
        conn.commit()
        print("Types abonnement seed OK.")
    cur.close()


def add_circulation_tables(conn):
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS prets (
            id INT AUTO_INCREMENT PRIMARY KEY,
            exemplaire_id INT NOT NULL,
            usager_id INT NOT NULL,
            date_pret DATE NOT NULL,
            date_retour_prevue DATE,
            date_retour_effective DATE,
            statut ENUM('en_cours','rendu','retard','perdu') DEFAULT 'en_cours',
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW(),
            FOREIGN KEY (exemplaire_id) REFERENCES exemplaires(id) ON DELETE CASCADE,
            FOREIGN KEY (usager_id) REFERENCES usagers(id) ON DELETE CASCADE,
            INDEX idx_exemplaire (exemplaire_id),
            INDEX idx_usager (usager_id),
            INDEX idx_statut (statut),
            INDEX idx_date_retour (date_retour_prevue)
        )
    """)
    conn.commit()
    cur.close()


def add_duree_pret_columns(conn):
    """Ajoute duree_pret_jours et duree_prolongation_jours à types_abonnement si absentes."""
    cur = conn.cursor()
    cur.execute("SHOW COLUMNS FROM types_abonnement LIKE 'duree_pret_jours'")
    if not cur.fetchone():
        cur.execute("ALTER TABLE types_abonnement ADD COLUMN duree_pret_jours INT DEFAULT 21 AFTER quota_reservation")
        cur.execute("ALTER TABLE types_abonnement ADD COLUMN duree_prolongation_jours INT DEFAULT 14 AFTER duree_pret_jours")
        # Mise à jour des seeds existants
        cur.execute("UPDATE types_abonnement SET duree_pret_jours=21, duree_prolongation_jours=14 WHERE type_usager='individuel'")
        cur.execute("UPDATE types_abonnement SET duree_pret_jours=90, duree_prolongation_jours=30 WHERE type_usager='collectivite'")
        cur.execute("UPDATE types_abonnement SET duree_pret_jours=21, duree_prolongation_jours=14 WHERE type_usager='tous'")
        conn.commit()
        print("Colonnes duree_pret_jours / duree_prolongation_jours ajoutées.")
    cur.close()


def add_multisite(conn):
    """Crée la table sites + ajoute site_id sur exemplaires/usagers/prets."""
    cur = conn.cursor()

    # Table sites
    cur.execute("""
        CREATE TABLE IF NOT EXISTS sites (
            id INT AUTO_INCREMENT PRIMARY KEY,
            code VARCHAR(20) NOT NULL UNIQUE,
            nom VARCHAR(150) NOT NULL,
            adresse VARCHAR(255),
            complement VARCHAR(100),
            code_postal VARCHAR(10),
            ville VARCHAR(100),
            telephone VARCHAR(20),
            email VARCHAR(150),
            logo_url VARCHAR(500),
            actif TINYINT(1) DEFAULT 1,
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW()
        )
    """)
    conn.commit()

    # Site par défaut
    cur.execute("SELECT COUNT(*) FROM sites")
    if cur.fetchone()[0] == 0:
        cur.execute(
            "INSERT INTO sites (code, nom, ville, actif) VALUES ('PRINCIPAL','Bibliothèque principale','',1)"
        )
        conn.commit()
        print("Site par défaut créé.")

    # site_id sur exemplaires
    cur.execute("SHOW COLUMNS FROM exemplaires LIKE 'site_id'")
    if not cur.fetchone():
        cur.execute("ALTER TABLE exemplaires ADD COLUMN site_id INT DEFAULT 1 AFTER notice_id")
        cur.execute("ALTER TABLE exemplaires ADD CONSTRAINT fk_ex_site FOREIGN KEY (site_id) REFERENCES sites(id) ON DELETE SET NULL")
        cur.execute("UPDATE exemplaires SET site_id=1 WHERE site_id IS NULL")
        conn.commit()
        print("exemplaires.site_id ajouté.")

    # site_id sur usagers (site d'inscription)
    cur.execute("SHOW COLUMNS FROM usagers LIKE 'site_id'")
    if not cur.fetchone():
        cur.execute("ALTER TABLE usagers ADD COLUMN site_id INT DEFAULT 1 AFTER pays")
        cur.execute("ALTER TABLE usagers ADD CONSTRAINT fk_us_site FOREIGN KEY (site_id) REFERENCES sites(id) ON DELETE SET NULL")
        cur.execute("UPDATE usagers SET site_id=1 WHERE site_id IS NULL")
        conn.commit()
        print("usagers.site_id ajouté.")

    # sip2_pin sur usagers (code d'accès du lecteur, haché bcrypt)
    # La colonne était lue par le compte lecteur, la borne de prêt et la fiche
    # usager, mais aucune création de schéma ne la posait : sur une base neuve,
    # toute connexion de lecteur échouait sur une colonne inconnue.
    cur.execute("SHOW COLUMNS FROM usagers LIKE 'sip2_pin'")
    if not cur.fetchone():
        cur.execute("ALTER TABLE usagers ADD COLUMN sip2_pin VARCHAR(255)")
        conn.commit()
        print("usagers.sip2_pin ajouté.")

    # site_pret_id sur prets (site où le prêt est enregistré)
    cur.execute("SHOW COLUMNS FROM prets LIKE 'site_pret_id'")
    if not cur.fetchone():
        cur.execute("ALTER TABLE prets ADD COLUMN site_pret_id INT DEFAULT 1 AFTER usager_id")
        cur.execute("ALTER TABLE prets ADD CONSTRAINT fk_pret_site FOREIGN KEY (site_pret_id) REFERENCES sites(id) ON DELETE SET NULL")
        cur.execute("UPDATE prets SET site_pret_id=1 WHERE site_pret_id IS NULL")
        conn.commit()
        print("prets.site_pret_id ajouté.")

    # sites JSON sur utilisateurs (sites accessibles : [] = tous)
    cur.execute("SHOW COLUMNS FROM utilisateurs LIKE 'sites_access'")
    if not cur.fetchone():
        cur.execute("ALTER TABLE utilisateurs ADD COLUMN sites_access JSON AFTER permissions")
        cur.execute("UPDATE utilisateurs SET sites_access='[]'")
        conn.commit()
        print("utilisateurs.sites_access ajouté.")


    # site_defaut_id sur utilisateurs (site de travail proposé à la connexion)
    # Même constat que ci-dessus : la colonne était lue par la connexion du
    # personnel et par la gestion des comptes sans qu'aucune création de schéma
    # ne la pose ; sur une base neuve, plus personne ne pouvait se connecter.
    # Elle se pose sans clause de placement : prendre une autre colonne pour
    # repère ferait dépendre l'installation de l'ordre des migrations, et une
    # base neuve échouerait sur un repère encore inconnu.
    cur.execute("SHOW COLUMNS FROM utilisateurs LIKE 'site_defaut_id'")
    if not cur.fetchone():
        cur.execute("ALTER TABLE utilisateurs ADD COLUMN site_defaut_id INT")
        cur.execute("ALTER TABLE utilisateurs ADD CONSTRAINT fk_ut_site_defaut "
                    "FOREIGN KEY (site_defaut_id) REFERENCES sites(id) ON DELETE SET NULL")
        conn.commit()
        print("utilisateurs.site_defaut_id ajouté.")

    # Migration : supprimer le rôle 'admin' (remplacé par user + permissions)
    cur.execute("SELECT COLUMN_TYPE FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='utilisateurs' AND COLUMN_NAME='role'")
    col_type = cur.fetchone()
    if col_type and "'admin'" in str(col_type[0]) and "'admin_general'" in str(col_type[0]):
        # Compter les 3 valeurs pour savoir si 'admin' est encore dans l'enum
        if str(col_type[0]).count("'admin") > 2:  # admin_general + admin + user
            cur.execute("UPDATE utilisateurs SET role='user' WHERE role='admin'")
            cur.execute("ALTER TABLE utilisateurs MODIFY COLUMN role ENUM('admin_general','user','demo') DEFAULT 'user'")
            conn.commit()
            print("Migration : rôle 'admin' supprimé, remplacé par 'user' + permissions.")

    # Table parametres_globaux (clé/valeur)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS parametres_globaux (
            cle VARCHAR(100) PRIMARY KEY,
            valeur TEXT,
            description VARCHAR(255),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW()
        )
    """)
    conn.commit()

    # Seeds paramètres
    params_seed = [
        ('circulation_intersite', 'true',  'Carte valable dans tous les sites'),
        ('retour_site_origine',   'true',  'Exemplaire rendu dans son site origine'),
        ('nom_reseau', 'Mon réseau de lecture publique', 'Nom du réseau'),
        ('logo_reseau_url',       '',      'URL du logo du réseau (header)'),
        ('email_contact',         '',      'Email de contact général'),
        ('jours_ouverture',       '1,2,3,4,5', 'Jours ouvrés (0=dim … 6=sam, séparés par virgules)'),
        ('heure_ouverture',       '09:00', 'Heure d ouverture'),
        ('heure_fermeture',       '18:00', 'Heure de fermeture'),
        ('reservation_transit',   'false', 'Activer le transit des réservations (choix du site de retrait)'),
        ('reservation_sur_disponible', 'false', 'Autoriser la réservation sur les documents disponibles'),
        ('duree_expiration_resa', '7', 'Nombre de jours pour venir chercher une réservation disponible'),
        ('notification_resa_immediate', 'true', 'Notifier immédiatement au retour (false = attendre la mise à disposition manuelle)'),
        ('borne_code_technicien', '1234', 'Code d accès au menu technicien des bornes libre-service'),
        # Modules optionnels : ÉTEINTS par défaut. Une installation neuve, comme une
        # base existante, ne voit donc rien apparaître tant qu'un administrateur
        # n'a pas activé le module depuis Administration puis Modules. Le registre
        # qui décrit ce que chacun ouvre est dans services/modules.py.
        ('module_ressources_electroniques', 'false',
         'Module optionnel — Ressources électroniques (bouquets, KBART, résolveur de liens)'),
        ('module_index_central', 'false',
         'Module optionnel — Index central de découverte (recherche à l article)'),
        ('module_enseignement_superieur', 'false',
         'Module optionnel — Enseignement supérieur (catalogue collectif, usages, chaîne financière)'),
    ]
    for cle, val, desc in params_seed:
        cur.execute(
            "INSERT IGNORE INTO parametres_globaux (cle, valeur, description) VALUES (%s,%s,%s)",
            (cle, val, desc)
        )
    conn.commit()
    cur.close()
    print("Migration multisite OK.")


def add_periodiques_tables(conn):
    cur = conn.cursor()

    # Fréquences de parution
    cur.execute("""
        CREATE TABLE IF NOT EXISTS periodiques_frequences (
            id INT AUTO_INCREMENT PRIMARY KEY,
            nom VARCHAR(100) NOT NULL,
            unite ENUM('jour','semaine','mois','annee') DEFAULT 'mois',
            nb_unites INT DEFAULT 1,
            description VARCHAR(200),
            actif TINYINT(1) DEFAULT 1
        )
    """)
    conn.commit()
    cur.execute("SELECT COUNT(*) FROM periodiques_frequences")
    if cur.fetchone()[0] == 0:
        seed = [
            ('Quotidien',      'jour',    1),
            ('Hebdomadaire',   'semaine', 1),
            ('Bimensuel',      'semaine', 2),
            ('Mensuel',        'mois',    1),
            ('Bimestriel',     'mois',    2),
            ('Trimestriel',    'mois',    3),
            ('Semestriel',     'mois',    6),
            ('Annuel',         'annee',   1),
            ('Irregulier',     'mois',    0),
        ]
        for nom, unite, nb in seed:
            cur.execute(
                "INSERT INTO periodiques_frequences (nom, unite, nb_unites) VALUES (%s,%s,%s)",
                (nom, unite, nb)
            )
        conn.commit()

    # Modeles de numerotation
    cur.execute("""
        CREATE TABLE IF NOT EXISTS periodiques_patterns (
            id INT AUTO_INCREMENT PRIMARY KEY,
            nom VARCHAR(100) NOT NULL,
            formule VARCHAR(200) NOT NULL,
            var_x_label VARCHAR(50) DEFAULT 'Numéro',
            var_x_increment INT DEFAULT 1,
            var_x_freq INT DEFAULT 1,
            var_x_val_init INT DEFAULT 1,
            var_x_max INT DEFAULT 9999,
            var_y_label VARCHAR(50) DEFAULT NULL,
            var_y_increment INT DEFAULT 1,
            var_y_freq INT DEFAULT 1,
            var_y_val_init INT DEFAULT 1,
            var_y_max INT DEFAULT NULL,
            actif TINYINT(1) DEFAULT 1
        )
    """)
    conn.commit()
    cur.execute("SELECT COUNT(*) FROM periodiques_patterns")
    if cur.fetchone()[0] == 0:
        seed = [
            ('Numéro simple',    'N°{X}',           'Numéro', 1, 1, 1, 9999, None, None, None, None, None),
            ('Volume / Numéro', 'Vol.{X} N°{Y}',   'Volume', 1, 12, 1, 99,  'Numéro', 1, 1, 1, 12),
            ('Année / Numéro',  '{X}/{Y}',          'Année',  1, 12, 2026, 9999, 'Numéro', 1, 1, 1, 12),
            ('Trimestriel',     'N°{X}',            'Numéro', 1, 1, 1, 9999, None, None, None, None, None),
        ]
        for row in seed:
            cur.execute(
                "INSERT INTO periodiques_patterns "
                "(nom, formule, var_x_label, var_x_increment, var_x_freq, var_x_val_init, var_x_max, "
                "var_y_label, var_y_increment, var_y_freq, var_y_val_init, var_y_max) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                row
            )
        conn.commit()

    # Abonnements
    cur.execute("""
        CREATE TABLE IF NOT EXISTS periodiques_abonnements (
            id INT AUTO_INCREMENT PRIMARY KEY,
            notice_id INT NOT NULL,
            site_id INT DEFAULT 1,
            frequence_id INT,
            pattern_id INT,
            fournisseur VARCHAR(200),
            date_debut DATE,
            date_fin DATE,
            grace_jours INT DEFAULT 7,
            cote VARCHAR(100),
            localisation VARCHAR(100),
            nb_exemplaires INT DEFAULT 1,
            note_publique TEXT,
            note_interne TEXT,
            val_x INT DEFAULT 1,
            val_y INT DEFAULT 1,
            actif TINYINT(1) DEFAULT 1,
            conservation_duree INT DEFAULT NULL,
            conservation_unite ENUM('mois','annees','indefini') DEFAULT 'indefini',
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW(),
            FOREIGN KEY (notice_id) REFERENCES notices(id) ON DELETE CASCADE,
            FOREIGN KEY (site_id) REFERENCES sites(id) ON DELETE SET NULL,
            FOREIGN KEY (frequence_id) REFERENCES periodiques_frequences(id) ON DELETE SET NULL,
            FOREIGN KEY (pattern_id) REFERENCES periodiques_patterns(id) ON DELETE SET NULL,
            INDEX idx_notice (notice_id),
            INDEX idx_site (site_id)
        )
    """)

    # Numéros (bulletinage)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS periodiques_numeros (
            id INT AUTO_INCREMENT PRIMARY KEY,
            abonnement_id INT NOT NULL,
            sequence_no INT NOT NULL,
            label VARCHAR(200),
            val_x INT,
            val_y INT,
            statut ENUM('attendu','arrive','retard','manquant','lacune','supprime') DEFAULT 'attendu',
            date_prevue DATE,
            date_reception DATE,
            note TEXT,
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW(),
            FOREIGN KEY (abonnement_id) REFERENCES periodiques_abonnements(id) ON DELETE CASCADE,
            INDEX idx_abo (abonnement_id),
            INDEX idx_statut (statut)
        )
    """)

    # État de collection (cardex) — une ligne par notice × site
    cur.execute("""
        CREATE TABLE IF NOT EXISTS periodiques_etat_collection (
            id INT AUTO_INCREMENT PRIMARY KEY,
            notice_id INT NOT NULL,
            site_id INT DEFAULT 1,
            annee_debut INT,
            annee_fin INT,
            volume_debut VARCHAR(50),
            volume_fin VARCHAR(50),
            numero_debut VARCHAR(50),
            numero_fin VARCHAR(50),
            lacunes JSON,
            nb_recus INT DEFAULT 0,
            nb_lacunes INT DEFAULT 0,
            completude ENUM('complete','lacunaire','en_cours') DEFAULT 'en_cours',
            support ENUM('papier','numerique','microfilm','mixte') DEFAULT 'papier',
            localisation VARCHAR(200),
            note_publique TEXT,
            note_interne TEXT,
            texte_brut_import TEXT,
            auto_genere TINYINT(1) DEFAULT 1,
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW(),
            FOREIGN KEY (notice_id) REFERENCES notices(id) ON DELETE CASCADE,
            FOREIGN KEY (site_id) REFERENCES sites(id) ON DELETE SET NULL,
            UNIQUE KEY uq_notice_site (notice_id, site_id),
            INDEX idx_notice (notice_id)
        )
    """)
    conn.commit()
    cur.close()
    print("Tables périodiques OK.")


def add_amendes_tables(conn):
    cur = conn.cursor()

    # Colonnes retard sur types_abonnement
    cur.execute("SHOW COLUMNS FROM types_abonnement LIKE 'mode_retard'")
    if not cur.fetchone():
        cur.execute("""ALTER TABLE types_abonnement
            ADD COLUMN mode_retard ENUM('aucun','amende','suspension','amende_et_suspension') DEFAULT 'aucun' AFTER actif,
            ADD COLUMN tarif_retard_jour DECIMAL(6,2) DEFAULT 0.10 AFTER mode_retard,
            ADD COLUMN retard_amende_max DECIMAL(8,2) DEFAULT 5.00 AFTER tarif_retard_jour,
            ADD COLUMN suspension_jours_par_jour INT DEFAULT 1 AFTER retard_amende_max
        """)
        conn.commit()
        print("Colonnes retard ajoutées à types_abonnement.")

    # Table amendes
    cur.execute("""
        CREATE TABLE IF NOT EXISTS amendes (
            id INT AUTO_INCREMENT PRIMARY KEY,
            usager_id INT NOT NULL,
            pret_id INT,
            jours_retard INT DEFAULT 0,
            montant DECIMAL(8,2) DEFAULT 0.00,
            statut ENUM('en_cours','payee','annulee','dispensee') DEFAULT 'en_cours',
            note TEXT,
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW(),
            FOREIGN KEY (usager_id) REFERENCES usagers(id) ON DELETE CASCADE,
            FOREIGN KEY (pret_id) REFERENCES prets(id) ON DELETE SET NULL,
            INDEX idx_usager (usager_id),
            INDEX idx_statut (statut)
        )
    """)

    # Table suspensions
    cur.execute("""
        CREATE TABLE IF NOT EXISTS suspensions (
            id INT AUTO_INCREMENT PRIMARY KEY,
            usager_id INT NOT NULL,
            pret_id INT,
            date_debut DATE NOT NULL,
            date_fin DATE NOT NULL,
            motif VARCHAR(255),
            levee TINYINT(1) DEFAULT 0,
            levee_par INT,
            levee_at DATETIME,
            created_at DATETIME DEFAULT NOW(),
            FOREIGN KEY (usager_id) REFERENCES usagers(id) ON DELETE CASCADE,
            FOREIGN KEY (pret_id) REFERENCES prets(id) ON DELETE SET NULL,
            INDEX idx_usager (usager_id),
            INDEX idx_dates (date_debut, date_fin)
        )
    """)
    conn.commit()
    cur.close()
    print("Tables amendes/suspensions OK.")


def add_autorites_tables(conn):
    """Notices d'autorité UNIMARC complet — blocs 0-8."""
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS autorites (
            id INT AUTO_INCREMENT PRIMARY KEY,
            type_autorite ENUM('NP','NCA','NG','NF','TU','NT','VM','SF','SC') NOT NULL,
            statut ENUM('validee','provisoire','supprimee') DEFAULT 'validee',
            forme_retenue TEXT NOT NULL DEFAULT '',
            idref VARCHAR(50) DEFAULT NULL COMMENT 'Identifiant IdRef BnF',
            isni VARCHAR(20) DEFAULT NULL COMMENT 'International Standard Name Identifier',
            bnf_id VARCHAR(30) DEFAULT NULL UNIQUE COMMENT 'Identifiant BnF (FRBNF...)',
            source_agence VARCHAR(20) DEFAULT 'QUADRI',
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW(),
            INDEX idx_type (type_autorite),
            INDEX idx_statut (statut),
            FULLTEXT idx_forme (forme_retenue)
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS autorite_zones (
            id INT AUTO_INCREMENT PRIMARY KEY,
            autorite_id INT NOT NULL,
            code VARCHAR(3) NOT NULL,
            ind1 CHAR(1) DEFAULT ' ',
            ind2 CHAR(1) DEFAULT ' ',
            position INT DEFAULT 0,
            FOREIGN KEY (autorite_id) REFERENCES autorites(id) ON DELETE CASCADE,
            INDEX idx_autorite (autorite_id),
            INDEX idx_code (code)
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS autorite_sous_zones (
            id INT AUTO_INCREMENT PRIMARY KEY,
            zone_id INT NOT NULL,
            code CHAR(1) NOT NULL,
            valeur TEXT,
            position INT DEFAULT 0,
            FOREIGN KEY (zone_id) REFERENCES autorite_zones(id) ON DELETE CASCADE,
            INDEX idx_zone (zone_id)
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS zone_autorite_links (
            id INT AUTO_INCREMENT PRIMARY KEY,
            zone_id INT NOT NULL COMMENT 'zones.id dans notice biblio',
            autorite_id INT NOT NULL,
            FOREIGN KEY (zone_id) REFERENCES zones(id) ON DELETE CASCADE,
            FOREIGN KEY (autorite_id) REFERENCES autorites(id) ON DELETE CASCADE,
            UNIQUE KEY uq_zone (zone_id)
        )
    """)

    # Lien manifestation (notice) -> entité Œuvre (autorité Titre uniforme). cf services/oeuvres.py
    cur.execute("""
        CREATE TABLE IF NOT EXISTS notice_oeuvre (
            id INT AUTO_INCREMENT PRIMARY KEY,
            notice_id INT NOT NULL,
            autorite_id INT NOT NULL,
            source ENUM('titre_uniforme','derive') DEFAULT 'derive',
            FOREIGN KEY (notice_id) REFERENCES notices(id) ON DELETE CASCADE,
            FOREIGN KEY (autorite_id) REFERENCES autorites(id) ON DELETE CASCADE,
            UNIQUE KEY uq_notice (notice_id),
            INDEX idx_oeuvre (autorite_id)
        )
    """)

    conn.commit()
    cur.close()
    print("Tables autorités OK.")


def add_z3950_tables(conn):
    """Sources Z39.50/SRU pour la dérivation de notices."""
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS catalog_sources (
            id INT AUTO_INCREMENT PRIMARY KEY,
            nom VARCHAR(100) NOT NULL,
            protocole ENUM('z3950','sru') NOT NULL DEFAULT 'sru',
            host VARCHAR(255) NOT NULL,
            port INT DEFAULT 210,
            database_name VARCHAR(100) DEFAULT 'TOUT',
            username VARCHAR(100) DEFAULT NULL,
            password VARCHAR(100) DEFAULT NULL,
            record_syntax VARCHAR(50) DEFAULT 'UNIMARC',
            charset VARCHAR(20) DEFAULT 'UTF-8',
            sru_version VARCHAR(10) DEFAULT '1.1',
            sru_schema VARCHAR(50) DEFAULT 'unimarcxchange',
            cql_isbn VARCHAR(100) DEFAULT 'bib.isbn',
            cql_issn VARCHAR(100) DEFAULT 'bib.issn',
            cql_titre VARCHAR(100) DEFAULT 'bib.title',
            cql_auteur VARCHAR(100) DEFAULT 'bib.author',
            actif TINYINT(1) DEFAULT 1,
            position INT DEFAULT 0
        )
    """)

    conn.commit()
    cur.execute("SELECT COUNT(*) FROM catalog_sources")
    if cur.fetchone()[0] == 0:
        seeds = [
            ('BnF — Bibliothèque nationale de France', 'sru',
             'http://catalogue.bnf.fr/api/SRU', 80, 'TOUT', None, None,
             'UNIMARC', 'UTF-8', '1.2', 'unimarcxchange',
             'bib.isbn', 'bib.issn', 'bib.title', 'bib.author', 1, 0),
            ('SUDOC — Système Universitaire de Documentation', 'sru',
             'https://www.sudoc.fr/services/sru/', 443, 'SUDOC', None, None,
             'UNIMARC', 'UTF-8', '1.1', 'unimarc',
             'isbn', 'issn', 'ti', 'au', 1, 1),
            ('BnF Z39.50', 'z3950',
             'z3950.bnf.fr', 2210, 'TOUT', None, None,
             'UNIMARC', 'UTF-8', '1.1', 'unimarcxchange',
             'isbn', 'issn', 'title', 'author', 0, 2),
            ('Library of Congress', 'sru',
             'https://lx2.loc.gov/sru/catalog', 443, 'LCDB', None, None,
             'MARC21', 'UTF-8', '1.1', 'marcxml',
             'bath.isbn', 'bath.issn', 'dc.title', 'dc.creator', 0, 3),
        ]
        for s in seeds:
            cur.execute("""
                INSERT INTO catalog_sources
                (nom,protocole,host,port,database_name,username,password,
                 record_syntax,charset,sru_version,sru_schema,
                 cql_isbn,cql_issn,cql_titre,cql_auteur,actif,position)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
            """, s)
        conn.commit()

    cur.close()
    print("Tables catalog_sources OK.")


def add_paniers_tables(conn):
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS paniers (
            id INT AUTO_INCREMENT PRIMARY KEY,
            nom VARCHAR(100) NOT NULL,
            type_entite ENUM('notice','exemplaire','autorite','usager') NOT NULL,
            user_id INT NOT NULL,
            public_site TINYINT(1) NOT NULL DEFAULT 0,
            titre_public VARCHAR(120) DEFAULT NULL,
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW(),
            INDEX idx_user (user_id)
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS panier_items (
            id INT AUTO_INCREMENT PRIMARY KEY,
            panier_id INT NOT NULL,
            item_id INT NOT NULL,
            added_at DATETIME DEFAULT NOW(),
            UNIQUE KEY uq (panier_id, item_id),
            FOREIGN KEY (panier_id) REFERENCES paniers(id) ON DELETE CASCADE
        )
    """)
    conn.commit()
    cur.close()
    # Un panier de notices alimente une liste du catalogue public, sous un titre
    # que le bibliothécaire choisit. Les bases ouvertes avant cette fonction
    # ignorent les deux colonnes, et la liste des paniers tombe alors en erreur.
    _ajouter_colonnes(conn, "paniers", {
        "public_site": "TINYINT(1) NOT NULL DEFAULT 0",
        "titre_public": "VARCHAR(120) DEFAULT NULL",
    })
    print("Tables paniers OK.")


def add_refs_tables(conn):
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS refs_localisation (
            id INT AUTO_INCREMENT PRIMARY KEY,
            site_id INT NOT NULL,
            section VARCHAR(100) NOT NULL,
            localisation VARCHAR(100) NOT NULL,
            FOREIGN KEY (site_id) REFERENCES sites(id) ON DELETE CASCADE,
            INDEX idx_site (site_id),
            UNIQUE KEY uq_triplet (site_id, section, localisation)
        )
    """)
    conn.commit()
    cur.close()
    print("Table refs_localisation OK.")


def add_cotes_tables(conn):
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS cotes_validees (
            id INT AUTO_INCREMENT PRIMARY KEY,
            cote VARCHAR(100) NOT NULL,
            description TEXT,
            UNIQUE KEY uq_cote (cote)
        )
    """)
    conn.commit()
    cur.close()
    print("Table cotes_validees OK.")


def add_public_tables(conn):
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS horaires (
            id INT AUTO_INCREMENT PRIMARY KEY,
            site_id INT NOT NULL,
            jour_semaine TINYINT NOT NULL COMMENT '1=lundi … 7=dimanche',
            heure_ouverture TIME,
            heure_fermeture TIME,
            ferme TINYINT(1) DEFAULT 0,
            FOREIGN KEY (site_id) REFERENCES sites(id) ON DELETE CASCADE,
            INDEX idx_site_jour (site_id, jour_semaine)
        )
    """)
    # Migration : supprimer l'ancienne contrainte UNIQUE si elle existe (pour supporter les plages multiples)
    try:
        cur.execute("ALTER TABLE horaires DROP INDEX uq_site_jour")
    except Exception:
        pass
    cur.execute("""
        CREATE TABLE IF NOT EXISTS fermetures_exceptionnelles (
            id INT AUTO_INCREMENT PRIMARY KEY,
            site_id INT NOT NULL,
            date_debut DATE NOT NULL,
            date_fin DATE NOT NULL,
            motif VARCHAR(255) DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (site_id) REFERENCES sites(id) ON DELETE CASCADE,
            INDEX idx_site_dates (site_id, date_debut, date_fin)
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS blocs_contenu (
            id INT AUTO_INCREMENT PRIMARY KEY,
            slug VARCHAR(60) NOT NULL,
            titre VARCHAR(200),
            contenu TEXT,
            site_id INT,
            actif TINYINT(1) DEFAULT 1,
            ordre INT DEFAULT 0,
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW(),
            FOREIGN KEY (site_id) REFERENCES sites(id) ON DELETE CASCADE,
            INDEX idx_slug (slug),
            INDEX idx_site (site_id)
        )
    """)
    conn.commit()
    defaults = [
        ('nom_bibliotheque', 'Bibliothèque municipale', 'Nom affiché sur le site public'),
        ('theme_couleur', '#1D6A96', 'Couleur principale du site public (hex)'),
        ('openagenda_slug', '', "Slug de l'agenda OpenAgenda (laisser vide si non utilisé)"),
        ('site_description', '', "Courte description affichée en page d'accueil"),
    ]
    for cle, valeur, desc in defaults:
        cur.execute(
            "INSERT IGNORE INTO parametres_globaux (cle, valeur, description) VALUES (%s, %s, %s)",
            (cle, valeur, desc)
        )
    conn.commit()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS pages_nav (
            id INT AUTO_INCREMENT PRIMARY KEY,
            type ENUM('builtin','custom') NOT NULL DEFAULT 'custom',
            slug VARCHAR(100) NOT NULL UNIQUE,
            titre VARCHAR(200) NOT NULL,
            parent_id INT NULL,
            ordre INT NOT NULL DEFAULT 0,
            dans_nav TINYINT(1) NOT NULL DEFAULT 1,
            actif TINYINT(1) NOT NULL DEFAULT 1,
            FOREIGN KEY (parent_id) REFERENCES pages_nav(id) ON DELETE SET NULL
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    builtins = [
        ('accueil',     'Accueil',         0),
        ('catalogue',   'Catalogue',       1),
        ('bibliotheque','La bibliothèque', 2),
        ('agenda',      'Agenda',          3),
        ('mon-compte',  'Mon compte',      4),
    ]
    for slug, titre, ordre in builtins:
        cur.execute(
            "INSERT IGNORE INTO pages_nav (type, slug, titre, ordre) VALUES ('builtin',%s,%s,%s)",
            (slug, titre, ordre)
        )
    # image_url column migration for existing instances
    try:
        cur.execute("ALTER TABLE blocs_contenu ADD COLUMN image_url VARCHAR(500) NULL AFTER contenu")
    except Exception:
        pass
    # Programmation temporelle des blocs (affichage borné dans le temps, NULL = pas de borne)
    for col, ddl in (
        ("date_debut", "ALTER TABLE blocs_contenu ADD COLUMN date_debut DATE NULL AFTER actif"),
        ("date_fin",   "ALTER TABLE blocs_contenu ADD COLUMN date_fin DATE NULL AFTER date_debut"),
    ):
        try:
            cur.execute(ddl)
        except Exception:
            pass
    # Versions / historique des blocs CMS
    cur.execute("""
        CREATE TABLE IF NOT EXISTS blocs_contenu_history (
            id INT AUTO_INCREMENT PRIMARY KEY,
            bloc_id INT NOT NULL,
            version_at DATETIME DEFAULT NOW(),
            user_id INT NULL,
            user_login VARCHAR(120) NULL,
            action ENUM('create','update','delete') NOT NULL,
            slug VARCHAR(60),
            type VARCHAR(20),
            titre VARCHAR(200),
            contenu TEXT,
            image_url VARCHAR(500),
            panier_id INT NULL,
            site_id INT NULL,
            actif TINYINT(1),
            ordre INT,
            date_debut DATE NULL,
            date_fin DATE NULL,
            INDEX idx_bloc (bloc_id),
            INDEX idx_version_at (version_at)
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS pages_nav_history (
            id INT AUTO_INCREMENT PRIMARY KEY,
            page_id INT NOT NULL,
            version_at DATETIME DEFAULT NOW(),
            user_id INT NULL,
            user_login VARCHAR(120) NULL,
            action ENUM('create','update','delete') NOT NULL,
            type VARCHAR(20),
            slug VARCHAR(60),
            titre VARCHAR(200),
            parent_id INT NULL,
            ordre INT,
            dans_nav TINYINT(1),
            actif TINYINT(1),
            INDEX idx_page (page_id),
            INDEX idx_version_at (version_at)
        )
    """)
    # Étend l'enum action pour accepter 'draft' (état non publié) et 'publish' (publication d'un brouillon)
    from services.schema_communication import _enum_union
    for tbl in ('blocs_contenu_history', 'pages_nav_history'):
        try:
            _enum_union(cur, tbl, 'action', ['create', 'update', 'delete', 'draft', 'publish'])
        except Exception:
            pass
    # Nature du bloc et panier associé. Le routeur du site public écrit et relit
    # ces deux colonnes depuis l'origine, et la page d'accueil s'en sert pour
    # distinguer un texte d'un carrousel : sans elles, la création d'un bloc
    # échoue et l'établissement ne peut composer aucune page d'accueil.
    for col, ddl in (
        ("type",      "ALTER TABLE blocs_contenu ADD COLUMN type VARCHAR(20) NOT NULL DEFAULT 'texte' AFTER slug"),
        ("panier_id", "ALTER TABLE blocs_contenu ADD COLUMN panier_id INT NULL AFTER image_url"),
    ):
        try:
            cur.execute(ddl)
        except Exception:
            pass
    # Layouts multi-colonnes : column_span (1-12 grille) + row_break (force passage à la ligne)
    for col, ddl in (
        ("column_span", "ALTER TABLE blocs_contenu ADD COLUMN column_span TINYINT DEFAULT 12"),
        ("row_break",   "ALTER TABLE blocs_contenu ADD COLUMN row_break TINYINT(1) DEFAULT 0"),
    ):
        try:
            cur.execute(ddl)
        except Exception:
            pass
    # SEO par page (meta description, OG image, OG title)
    for col, ddl in (
        ("meta_description", "ALTER TABLE pages_nav ADD COLUMN meta_description VARCHAR(300) NULL"),
        ("og_title",         "ALTER TABLE pages_nav ADD COLUMN og_title VARCHAR(200) NULL"),
        ("og_image",         "ALTER TABLE pages_nav ADD COLUMN og_image VARCHAR(500) NULL"),
    ):
        try:
            cur.execute(ddl)
        except Exception:
            pass
    # Multilangue : langue d'une page + lien vers la version de référence
    for col, ddl in (
        ("lang_pages",          "ALTER TABLE pages_nav ADD COLUMN lang VARCHAR(5) DEFAULT 'fr'"),
        ("translation_of",      "ALTER TABLE pages_nav ADD COLUMN translation_of INT NULL"),
        ("lang_blocs",          "ALTER TABLE blocs_contenu ADD COLUMN lang VARCHAR(5) DEFAULT 'fr'"),
        ("pages_updated_at",    "ALTER TABLE pages_nav ADD COLUMN updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP"),
    ):
        try:
            cur.execute(ddl)
        except Exception:
            pass
    # Paramètres widget Google Translate (réservé organismes non-commerciaux selon CGU Google)
    for cle, valeur, desc in [
        ('google_translate_actif',     '0',                                "Active le widget Google Translate dans le footer (0 ou 1). Réservé aux établissements non-commerciaux."),
        ('google_translate_languages', 'fr,en,es,de,it,nl,ar,zh-CN,pt,ru', "Liste de codes ISO séparés par des virgules — langues proposées par le widget. Vide = toutes."),
    ]:
        cur.execute(
            "INSERT IGNORE INTO parametres_globaux (cle, valeur, description) VALUES (%s, %s, %s)",
            (cle, valeur, desc)
        )
    # Banque d'images centrale
    cur.execute("""
        CREATE TABLE IF NOT EXISTS media_library (
            id INT AUTO_INCREMENT PRIMARY KEY,
            filename VARCHAR(255) NOT NULL,
            url VARCHAR(500) NOT NULL,
            content_type VARCHAR(100),
            size_bytes INT NULL,
            alt VARCHAR(300) NULL,
            uploaded_at DATETIME DEFAULT NOW(),
            uploaded_by INT NULL,
            uploaded_by_login VARCHAR(120) NULL,
            INDEX idx_uploaded_at (uploaded_at),
            UNIQUE KEY uq_url (url)
        )
    """)
    # WYSIWYG : convertir le contenu plain text legacy en HTML (idempotent : skip si déjà HTML)
    try:
        cur.execute("""
            UPDATE blocs_contenu
            SET contenu = CONCAT('<p>', REPLACE(REPLACE(contenu, '\n\n', '</p><p>'), '\n', '<br>'), '</p>')
            WHERE contenu IS NOT NULL
              AND contenu <> ''
              AND contenu NOT LIKE '%<p>%'
              AND contenu NOT LIKE '%<br%'
              AND contenu NOT LIKE '%<h2%'
              AND contenu NOT LIKE '%<ul%'
              AND contenu NOT LIKE '%<ol%'
        """)
    except Exception:
        pass
    # lat/lng migration for map
    for col in ("latitude", "longitude"):
        try:
            cur.execute(f"ALTER TABLE sites ADD COLUMN {col} DECIMAL(10,7) NULL")
        except Exception:
            pass
    # Config affichage notice publique
    cur.execute("""
        CREATE TABLE IF NOT EXISTS opac_champs_notice (
            id INT AUTO_INCREMENT PRIMARY KEY,
            zone_code VARCHAR(3) NOT NULL,
            sous_zone_code CHAR(1) NOT NULL,
            libelle VARCHAR(100) NOT NULL,
            section ENUM('header','detail') NOT NULL DEFAULT 'detail',
            ordre INT NOT NULL DEFAULT 0,
            actif TINYINT(1) NOT NULL DEFAULT 1
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    # Seed par défaut si table vide
    cur.execute("SELECT COUNT(*) FROM opac_champs_notice")
    if cur.fetchone()[0] == 0:
        defaults = [
            ('200', 'a', 'Titre', 'header', 1),
            ('200', 'e', 'Sous-titre', 'header', 2),
            ('700', 'a', 'Auteur', 'header', 3),
            ('210', 'c', 'Éditeur', 'header', 4),
            ('210', 'd', 'Date', 'header', 5),
            ('010', 'a', 'ISBN', 'detail', 10),
            ('225', 'a', 'Collection', 'detail', 11),
            ('330', 'a', 'Résumé', 'detail', 20),
            ('606', 'a', 'Sujet', 'detail', 30),
            ('686', 'a', 'Indice', 'detail', 31),
            ('215', 'a', 'Description', 'detail', 40),
            ('215', 'd', 'Format', 'detail', 41),
        ]
        for zc, szc, lib, sec, ordre in defaults:
            cur.execute(
                "INSERT INTO opac_champs_notice (zone_code, sous_zone_code, libelle, section, ordre) VALUES (%s,%s,%s,%s,%s)",
                (zc, szc, lib, sec, ordre)
            )

    # PNB — colonnes exemplaires numériques
    for col, ddl in [
        ("format_exemplaire", "ADD COLUMN format_exemplaire ENUM('physique','numerique','audio') DEFAULT 'physique' AFTER type_doc"),
        ("nb_licences", "ADD COLUMN nb_licences INT DEFAULT NULL AFTER format_exemplaire"),
        ("licences_utilisees", "ADD COLUMN licences_utilisees INT DEFAULT 0 AFTER nb_licences"),
        ("url_acces", "ADD COLUMN url_acces VARCHAR(500) DEFAULT NULL AFTER licences_utilisees"),
        ("drm_type", "ADD COLUMN drm_type VARCHAR(20) DEFAULT NULL AFTER url_acces"),
    ]:
        try:
            cur.execute(f"ALTER TABLE exemplaires {ddl}")
        except Exception:
            pass
    # Reprise / circulation — compteurs historiques du système source (désherbage, stats)
    # Sans clause de placement : ces colonnes étaient posées « AFTER date_dernier_vu »,
    # colonne créée plus loin dans la séquence d'installation. Sur une base ancienne
    # elle existait déjà et tout passait ; sur une base neuve les deux ALTER échouaient,
    # silencieusement puisque la boucle avale l'erreur, et la création d'un exemplaire
    # tombait ensuite sur une colonne inconnue.
    for col, ddl in [
        ("nb_prets_total", "ADD COLUMN nb_prets_total INT DEFAULT NULL"),
        ("date_derniere_circulation", "ADD COLUMN date_derniere_circulation DATE DEFAULT NULL AFTER nb_prets_total"),
    ]:
        try:
            cur.execute(f"ALTER TABLE exemplaires {ddl}")
        except Exception:
            pass
    # Paramètres PNB
    for cle, desc in [
        ('pnb_hub_url', "URL du hub Dilicom PNB (laisser vide si non configuré)"),
        ('pnb_gln', "GLN (Global Location Number) de la bibliothèque"),
        ('pnb_login', "Login API PNB Dilicom"),
        ('pnb_password', "Mot de passe API PNB Dilicom"),
        ('pnb_actif', "Activer le prêt numérique PNB (0/1)"),
        ('pnb_last_sync', "Date de dernière synchronisation du catalogue PNB (AAAA-MM-JJ, automatique)"),
    ]:
        cur.execute(
            "INSERT IGNORE INTO parametres_globaux (cle, valeur, description) VALUES (%s, %s, %s)",
            (cle, '', desc)
        )

    # Table images patrimoine
    cur.execute("""
        CREATE TABLE IF NOT EXISTS notice_images (
            id INT AUTO_INCREMENT PRIMARY KEY,
            notice_id INT NOT NULL,
            filename VARCHAR(255) NOT NULL,
            legende VARCHAR(500),
            ordre INT NOT NULL DEFAULT 0,
            created_at DATETIME DEFAULT NOW(),
            FOREIGN KEY (notice_id) REFERENCES notices(id) ON DELETE CASCADE,
            INDEX idx_notice (notice_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    # Colonnes ajoutées après le CREATE initial
    for col, after in [
        ("description VARCHAR(500)", "legende"),
        ("original_filename VARCHAR(255)", "ordre"),
        ("mime_type VARCHAR(50)", "original_filename"),
        ("width INT", "mime_type"),
        ("height INT", "width"),
        # OCR / ALTO (recherche plein texte sur documents patrimoniaux)
        ("ocr_status VARCHAR(20) DEFAULT 'none'", "height"),
        ("ocr_alto_path VARCHAR(500)", "ocr_status"),
        ("ocr_lang VARCHAR(20)", "ocr_alto_path"),
        ("ocr_words_count INT DEFAULT 0", "ocr_lang"),
        ("ocr_at DATETIME NULL", "ocr_words_count"),
        ("ocr_error VARCHAR(500)", "ocr_at"),
        # Audio / Vidéo (extraction automatique via pymediainfo à l'upload)
        ("media_duration_seconds INT", "ocr_error"),
        ("media_video_codec VARCHAR(50)", "media_duration_seconds"),
        ("media_audio_codec VARCHAR(50)", "media_video_codec"),
        ("media_bitrate INT", "media_audio_codec"),
        # Géolocalisation (coordonnées GPS extraites de l'EXIF à l'upload)
        ("geo_lat DECIMAL(10,7)", "media_bitrate"),
        ("geo_lon DECIMAL(10,7)", "geo_lat"),
    ]:
        col_name = col.split()[0]
        cur.execute(f"SHOW COLUMNS FROM notice_images LIKE '{col_name}'")
        if not cur.fetchone():
            cur.execute(f"ALTER TABLE notice_images ADD COLUMN {col} AFTER {after}")

    # Mode démo (couvertures Amazon, etc.)
    cur.execute(
        "INSERT IGNORE INTO parametres_globaux (cle, valeur, description) VALUES (%s, %s, %s)",
        ('demo_mode', '0', "Mode démo (1 = actif, active les sources de couvertures non contractuelles)")
    )

    # Réservations : plafond par document + alerte de forte demande (opt-in, 0 = désactivé)
    for cle, val, desc in [
        ('reservation_max_par_document', '0', "Plafond du nombre de réservations en attente sur un même document (0 = illimité ; au-delà, la réservation est bloquée)"),
        ('reservation_seuil_demande', '0', "Seuil de réservations en attente déclenchant une alerte de forte demande aux acquisitions (0 = désactivé)"),
        ('compte_modif_coordonnees_active', '1', "Autorise l'usager à modifier ses coordonnées depuis Mon compte (1 = oui ; 0 = interdit, certaines bibliothèques ne le permettent pas)"),
        ('reservation_alerte_email', '', "Adresse courriel destinataire de l'alerte de forte demande sur les réservations (laisser vide = pas d'envoi). cf. reservation_seuil_demande"),
        ('reinscription_en_ligne_active', '1', "Autorise l'usager à déclencher une demande de réinscription depuis Mon compte (1 = oui ; 0 = non, réinscription au guichet uniquement)"),
    ]:
        cur.execute(
            "INSERT IGNORE INTO parametres_globaux (cle, valeur, description) VALUES (%s, %s, %s)",
            (cle, val, desc)
        )

    cur.execute('''
        CREATE TABLE IF NOT EXISTS demandes_reinscription (
            id INT AUTO_INCREMENT PRIMARY KEY,
            usager_id INT NOT NULL,
            date_demande TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            statut ENUM('en_attente','validee','rejetee') DEFAULT 'en_attente',
            motif VARCHAR(255) DEFAULT NULL,
            traite_par VARCHAR(100) DEFAULT NULL,
            date_traitement DATETIME DEFAULT NULL,
            INDEX idx_usager (usager_id),
            INDEX idx_statut (statut)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    ''')

    cur.execute('''
        CREATE TABLE IF NOT EXISTS reco_co_emprunts (
            notice_id INT NOT NULL,
            notice_reco_id INT NOT NULL,
            score INT NOT NULL,
            PRIMARY KEY (notice_id, notice_reco_id),
            INDEX idx_notice_score (notice_id, score)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    ''')

    # Electre (couvertures)
    for cle, desc in [
        ('electre_url', "URL de l'API Electre (ex: https://api.electre.com/v1)"),
        ('electre_key', "Clé API Electre (abonnement requis)"),
    ]:
        cur.execute(
            "INSERT IGNORE INTO parametres_globaux (cle, valeur, description) VALUES (%s, %s, %s)",
            (cle, '', desc)
        )

    # Logo
    cur.execute(
        "INSERT IGNORE INTO parametres_globaux (cle, valeur, description) VALUES (%s, %s, %s)",
        ('logo_url', '', "URL du logo affiché dans le header du site public (laisser vide = icône par défaut)")
    )
    # Matomo analytics
    for cle, desc in [
        ('matomo_url', "URL de l'instance Matomo (ex: https://matomo.example.com)"),
        ('matomo_site_id', "ID du site dans Matomo (ex: 1)"),
    ]:
        cur.execute(
            "INSERT IGNORE INTO parametres_globaux (cle, valeur, description) VALUES (%s, %s, %s)",
            (cle, '', desc)
        )
    # Personnalisation graphique du site public
    for cle, valeur, desc in [
        ('couleur_primaire', '#1D6A96', "Couleur principale du site public (hex, ex: #1D6A96). Impacte header, boutons, liens, accents."),
        ('couleur_accent',   '',        "Couleur d'accent secondaire (hex, optionnel). Laisser vide pour utiliser la couleur primaire."),
        ('police_sans',      'Inter',   "Police sans-serif principale (nom Google Fonts, ex: Inter, Roboto, Montserrat)."),
        ('favicon_url',      '',        "URL du favicon du site public (16×16 ou 32×32 idéalement). Laisser vide = favicon par défaut."),
        ('banniere_url',     '',        "URL d'une image de bandeau affichée en haut de la page d'accueil (optionnel)."),
        ('header_html',      '',        "Contenu HTML additionnel injecté dans le header (liens mairie, partenaires…). Optionnel."),
        ('footer_html',      '',        "Contenu HTML libre pour enrichir le footer (mentions complémentaires, logos partenaires…). Optionnel."),
        ('style_preset',     'doux',    "Style des arrondis : doux (défaut), equilibre (arrondis sobres) ou net (angles francs)."),
        ('shadow_preset',    'doux',    "Intensité des ombres : doux (défaut), marque (ombres ancrées) ou aucune (interface plate)."),
        ('density_preset',   'confortable', "Densité de l'interface : confortable (défaut) ou compacte (réduction globale)."),
    ]:
        cur.execute(
            "INSERT IGNORE INTO parametres_globaux (cle, valeur, description) VALUES (%s, %s, %s)",
            (cle, valeur, desc)
        )
    # Réseaux sociaux — affichés dans le footer du site public si renseignés
    for cle, desc in [
        ('social_facebook',  "URL de la page Facebook (ex: https://www.facebook.com/votre-page)"),
        ('social_x',         "URL du compte X / Twitter (ex: https://x.com/votre-compte)"),
        ('social_instagram', "URL du compte Instagram"),
        ('social_linkedin',  "URL de la page LinkedIn"),
        ('social_youtube',   "URL de la chaîne YouTube"),
        ('social_pinterest', "URL du compte Pinterest"),
        ('social_mastodon',  "URL du compte Mastodon (incluant l'instance, ex: https://mastodon.social/@compte)"),
        ('social_bluesky',   "URL du compte Bluesky (ex: https://bsky.app/profile/handle.bsky.social)"),
    ]:
        cur.execute(
            "INSERT IGNORE INTO parametres_globaux (cle, valeur, description) VALUES (%s, %s, %s)",
            (cle, '', desc)
        )
    conn.commit()
    cur.close()
    print("Tables publiques (horaires, blocs_contenu, pages_nav) OK.")


def add_notifications_tables(conn):
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS notification_config (
            type ENUM('retard','resa_disponible','abonnement_expire') NOT NULL PRIMARY KEY,
            actif TINYINT(1) DEFAULT 0,
            canal_email TINYINT(1) DEFAULT 1,
            canal_sms TINYINT(1) DEFAULT 0,
            canal_papier TINYINT(1) DEFAULT 0,
            niveaux_relance JSON,
            jours_avant_expiration INT DEFAULT 30,
            heure_envoi VARCHAR(5) DEFAULT '08:00',
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW()
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS notification_templates (
            id INT AUTO_INCREMENT PRIMARY KEY,
            type ENUM('retard','resa_disponible','abonnement_expire') NOT NULL,
            canal ENUM('email','sms','papier') NOT NULL,
            niveau INT NOT NULL DEFAULT 1,
            sujet VARCHAR(255),
            corps TEXT NOT NULL,
            actif TINYINT(1) DEFAULT 1,
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW(),
            UNIQUE KEY uq_type_canal_niveau (type, canal, niveau)
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS notification_sms_config (
            id INT AUTO_INCREMENT PRIMARY KEY,
            fournisseur ENUM('ovh','custom') DEFAULT 'ovh',
            actif TINYINT(1) DEFAULT 0,
            ovh_app_key VARCHAR(200),
            ovh_app_secret VARCHAR(200),
            ovh_consumer_key VARCHAR(200),
            ovh_service_sms VARCHAR(100),
            ovh_expediteur VARCHAR(20),
            custom_url VARCHAR(500),
            custom_method ENUM('GET','POST') DEFAULT 'POST',
            custom_headers JSON,
            custom_body_template TEXT,
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW()
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS notification_courrier_config (
            id INT AUTO_INCREMENT PRIMARY KEY,
            fournisseur ENUM('manuel','laposte') DEFAULT 'manuel',
            actif TINYINT(1) DEFAULT 1,
            laposte_api_key VARCHAR(500),
            laposte_mode ENUM('NORMAL','LR','LRE') DEFAULT 'NORMAL',
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW()
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS notification_log (
            id INT AUTO_INCREMENT PRIMARY KEY,
            type ENUM('retard','resa_disponible','abonnement_expire') NOT NULL,
            canal ENUM('email','sms','papier') NOT NULL,
            niveau INT DEFAULT 1,
            usager_id INT,
            pret_id INT,
            statut ENUM('envoye','erreur','simule') DEFAULT 'envoye',
            destinataire VARCHAR(255),
            message_erreur TEXT,
            date_envoi DATETIME DEFAULT NOW(),
            INDEX idx_usager (usager_id),
            INDEX idx_date (date_envoi),
            INDEX idx_type (type, statut)
        )
    """)
    conn.commit()

    # Seeds config
    defaults_config = [
        ('retard',            0, '[{"jours":7,"niveau":1},{"jours":14,"niveau":2},{"jours":30,"niveau":3}]', 30),
        ('resa_disponible',   0, None, None),
        ('abonnement_expire', 0, None, 30),
    ]
    for type_, actif, niveaux, jours in defaults_config:
        cur.execute("""
            INSERT IGNORE INTO notification_config
                (type, actif, canal_email, canal_sms, canal_papier, niveaux_relance, jours_avant_expiration)
            VALUES (%s,%s,1,0,0,%s,%s)
        """, (type_, actif, niveaux, jours))

    # Seeds templates email
    templates = [
        ('retard','email',1,"Rappel — Documents à retourner",
         "Bonjour {{prenom}} {{nom}},\n\nNous vous rappelons que les documents suivants sont en retard :\n\n{{liste_documents}}\n\nMerci de les retourner dès que possible.\n\nCordialement,\n{{nom_bibliotheque}}"),
        ('retard','email',2,"2e rappel — Documents en retard",
         "Bonjour {{prenom}} {{nom}},\n\nMalgré notre premier message, les documents suivants sont toujours en retard :\n\n{{liste_documents}}\n\nNous vous demandons de les retourner dans les meilleurs délais.\n\nCordialement,\n{{nom_bibliotheque}}"),
        ('retard','email',4,"Dernier rappel avant recouvrement",
         "Bonjour {{prenom}} {{nom}},\n\nLes documents suivants ne nous sont toujours pas revenus :\n\n{{liste_documents}}\n\nSans retour de votre part sous huit jours, le dossier sera transmis au service compétent et les frais de remplacement vous seront réclamés.\n\nCordialement,\n{{nom_bibliotheque}}"),
        ('retard','email',3,"Retard important — Action requise",
         "Bonjour {{prenom}} {{nom}},\n\nLes documents suivants sont en retard depuis plusieurs semaines :\n\n{{liste_documents}}\n\nMerci de contacter la bibliothèque ou de retourner ces documents de toute urgence.\n\nCordialement,\n{{nom_bibliotheque}}"),
        ('retard','sms',1,None,
         "{{nom_bibliotheque}} : {{nb_documents}} document(s) en retard. Merci de les retourner rapidement."),
        ('retard','papier',1,"Rappel — Documents à retourner",
         "Bonjour {{prenom}} {{nom}},\n\nNous vous rappelons que les documents suivants sont en retard :\n\n{{liste_documents}}\n\nMerci de les retourner dès que possible.\n\nCordialement,\n{{nom_bibliotheque}}"),
        ('resa_disponible','email',1,"Votre réservation est disponible",
         "Bonjour {{prenom}} {{nom}},\n\nVotre réservation est disponible :\n{{titre}}\n\nElle vous sera conservée jusqu'au {{date_expiration_resa}}.\nVenez la retirer à {{site_nom}}.\n\nCordialement,\n{{nom_bibliotheque}}"),
        ('resa_disponible','sms',1,None,
         "{{nom_bibliotheque}} : votre réservation \"{{titre}}\" est disponible jusqu'au {{date_expiration_resa}}."),
        ('abonnement_expire','email',1,"Votre abonnement expire bientôt",
         "Bonjour {{prenom}} {{nom}},\n\nVotre abonnement ({{type_abonnement}}) expire le {{date_expiration}}.\n\nPensez à le renouveler pour continuer à bénéficier de nos services.\n\nCordialement,\n{{nom_bibliotheque}}"),
        ('abonnement_expire','sms',1,None,
         "{{nom_bibliotheque}} : votre abonnement expire le {{date_expiration}}. Pensez à le renouveler."),
        ('abonnement_expire','papier',1,"Votre abonnement expire bientôt",
         "Bonjour {{prenom}} {{nom}},\n\nVotre abonnement ({{type_abonnement}}) à notre bibliothèque expire le {{date_expiration}}.\n\nNous vous invitons à vous présenter à l'accueil pour le renouveler.\n\nCordialement,\n{{nom_bibliotheque}}"),
    ]
    for type_, canal, niveau, sujet, corps in templates:
        cur.execute("""
            INSERT IGNORE INTO notification_templates (type, canal, niveau, sujet, corps)
            VALUES (%s,%s,%s,%s,%s)
        """, (type_, canal, niveau, sujet, corps))

    # Seed config SMS et courrier
    cur.execute("INSERT IGNORE INTO notification_sms_config (id, fournisseur, actif) VALUES (1,'ovh',0)")
    cur.execute("INSERT IGNORE INTO notification_courrier_config (id, fournisseur, actif) VALUES (1,'manuel',1)")

    # Habillage HTML des courriels. Un seul interrupteur : le logo et les
    # couleurs sont pris dans la personnalisation du catalogue public, pour
    # qu'un changement de charte n'ait pas à être fait deux fois. Actif par
    # défaut, la version texte partant de toute façon dans le même message.
    cur.execute(
        "INSERT IGNORE INTO parametres_globaux (cle, valeur, description) VALUES (%s,%s,%s)",
        ('courriel_habillage_html', 'true',
         "Habiller les courriels de notification (en-tête au logo, mise en forme du corps, "
         "pied de page). Le corps en texte simple part toujours dans le même message. "
         "Mettre à false pour n'envoyer que du texte.")
    )

    conn.commit()
    cur.close()
    print("Tables notifications OK.")


def add_recolement_column(conn):
    """Ajoute date_dernier_vu sur exemplaires si absente."""
    cur = conn.cursor()
    cur.execute("SHOW COLUMNS FROM exemplaires LIKE 'date_dernier_vu'")
    if not cur.fetchone():
        cur.execute("ALTER TABLE exemplaires ADD COLUMN date_dernier_vu DATE DEFAULT NULL AFTER note_interne")
        cur.execute("ALTER TABLE exemplaires ADD INDEX idx_dernier_vu (date_dernier_vu)")
        conn.commit()
        print("Colonne date_dernier_vu ajoutee.")
    cur.close()


def add_reservations_table(conn):
    """Crée la table reservations si absente."""
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS reservations (
            id INT AUTO_INCREMENT PRIMARY KEY,
            notice_id INT NOT NULL,
            exemplaire_id INT DEFAULT NULL,
            usager_id INT NOT NULL,
            site_id INT DEFAULT 1,
            statut ENUM('en_attente','disponible','en_transit','expiree','annulee','suspendue','honoree') DEFAULT 'en_attente',
            priorite INT DEFAULT 0,
            date_resa DATETIME NOT NULL DEFAULT NOW(),
            date_disponible DATETIME DEFAULT NULL,
            date_expiration DATETIME DEFAULT NULL,
            date_annulation DATETIME DEFAULT NULL,
            notes TEXT DEFAULT NULL,
            INDEX idx_notice (notice_id),
            INDEX idx_usager (usager_id),
            INDEX idx_statut (statut),
            INDEX idx_priorite (notice_id, statut, priorite, date_resa),
            FOREIGN KEY (notice_id) REFERENCES notices(id) ON DELETE CASCADE,
            FOREIGN KEY (exemplaire_id) REFERENCES exemplaires(id) ON DELETE SET NULL,
            FOREIGN KEY (usager_id) REFERENCES usagers(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()
    cur.close()
    print("Table reservations OK.")


def add_transit_tables(conn):
    """Ajoute statut en_transit sur exemplaires + table transits."""
    cur = conn.cursor()

    # Ajouter en_transit au ENUM si absent
    cur.execute("SHOW COLUMNS FROM exemplaires LIKE 'statut'")
    col = cur.fetchone()
    # Une fois la colonne passée en texte, plus aucune valeur n'est à ajouter : relancer
    # ce ALTER la ramènerait à une liste fixe et refuserait les statuts de l'établissement.
    if col and 'en_transit' not in str(col) and 'enum' in str(col[1]).lower():
        cur.execute("""
            ALTER TABLE exemplaires MODIFY statut
            ENUM('disponible','pretee','reservee','perdue','desherbee','en_traitement','en_transit')
            DEFAULT 'disponible'
        """)
        conn.commit()
        print("Statut en_transit ajouté sur exemplaires.")

    # Table transits
    cur.execute("""
        CREATE TABLE IF NOT EXISTS transits (
            id INT AUTO_INCREMENT PRIMARY KEY,
            exemplaire_id INT NOT NULL,
            notice_id INT DEFAULT NULL,
            code_barres VARCHAR(50),
            titre VARCHAR(255),
            site_origine_id INT NOT NULL,
            site_destination_id INT NOT NULL,
            statut ENUM('en_cours','recu','annule') DEFAULT 'en_cours',
            created_at DATETIME DEFAULT NOW(),
            received_at DATETIME DEFAULT NULL,
            INDEX idx_destination (site_destination_id, statut),
            INDEX idx_origine (site_origine_id, statut),
            INDEX idx_exemplaire (exemplaire_id),
            FOREIGN KEY (exemplaire_id) REFERENCES exemplaires(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()
    cur.close()
    print("Table transits OK.")


def add_regles_circulation(conn):
    """Crée la table regles_circulation (matrice type_doc × type_usager × site)."""
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS regles_circulation (
            id INT AUTO_INCREMENT PRIMARY KEY,
            site_id INT DEFAULT NULL COMMENT 'NULL = tous les sites',
            type_doc VARCHAR(50) DEFAULT NULL COMMENT 'NULL = tous les types',
            type_usager VARCHAR(50) DEFAULT NULL COMMENT 'NULL = tous les types usager',
            duree_pret_jours INT NOT NULL DEFAULT 21,
            duree_prolongation_jours INT NOT NULL DEFAULT 14,
            nb_prolongations_max INT DEFAULT NULL COMMENT 'NULL = illimité',
            quota_pret INT DEFAULT NULL COMMENT 'NULL = selon abonnement',
            pret_possible TINYINT(1) NOT NULL DEFAULT 1,
            reservable TINYINT(1) NOT NULL DEFAULT 1,
            UNIQUE KEY uk_regle (site_id, type_doc, type_usager),
            INDEX idx_site (site_id),
            FOREIGN KEY (site_id) REFERENCES sites(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    # Règle globale par défaut si aucune règle n'existe
    cur.execute("SELECT COUNT(*) FROM regles_circulation")
    if cur.fetchone()[0] == 0:
        cur.execute("""
            INSERT INTO regles_circulation
              (site_id, type_doc, type_usager, duree_pret_jours, duree_prolongation_jours)
            VALUES (NULL, NULL, NULL, 21, 14)
        """)
    conn.commit()
    cur.close()
    print("Table regles_circulation OK.")


def add_notice_relations_table(conn):
    """Crée la table notice_relations pour les notices analytiques (parent-enfant)."""
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS notice_relations (
            id INT AUTO_INCREMENT PRIMARY KEY,
            parent_id INT NOT NULL COMMENT 'Notice mère (ex: revue, monographie multi-volumes)',
            child_id INT NOT NULL COMMENT 'Notice fille (ex: article, chapitre)',
            type_relation ENUM('contient','fait_partie_de') DEFAULT 'contient'
                COMMENT 'contient = 464 UNIMARC, fait_partie_de = 461',
            position INT DEFAULT 0 COMMENT 'Ordre du volume/fascicule/chapitre',
            UNIQUE KEY uk_relation (parent_id, child_id),
            INDEX idx_parent (parent_id),
            INDEX idx_child (child_id),
            FOREIGN KEY (parent_id) REFERENCES notices(id) ON DELETE CASCADE,
            FOREIGN KEY (child_id) REFERENCES notices(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()
    cur.close()
    print("Table notice_relations OK.")


def add_webkiosk_params(conn):
    """Seed paramètres Webkiosk (Aesis) pour gestion postes publics."""
    cur = conn.cursor()
    params = [
        ('webkiosk_url', '', "URL du serveur Webkiosk (ex: https://webkiosk.mabibliotheque.fr)"),
        ('webkiosk_public_key', '', "Clé publique RSA (PEM) pour le chiffrement des données Webkiosk"),
    ]
    for cle, valeur, desc in params:
        cur.execute(
            "INSERT IGNORE INTO parametres_globaux (cle, valeur, description) VALUES (%s, %s, %s)",
            (cle, valeur, desc)
        )
    conn.commit()
    cur.close()
    print("Paramètres Webkiosk OK.")


def add_nb_prolongations_column(conn):
    """Ajoute nb_prolongations sur prets si absent."""
    cur = conn.cursor()
    cur.execute("SHOW COLUMNS FROM prets LIKE 'nb_prolongations'")
    if not cur.fetchone():
        cur.execute("ALTER TABLE prets ADD COLUMN nb_prolongations INT NOT NULL DEFAULT 0 AFTER statut")
        conn.commit()
        print("Colonne nb_prolongations ajoutee sur prets.")
    cur.close()


def add_retour_reclame_column(conn):
    """Ajoute retour_reclame sur prets si absent."""
    cur = conn.cursor()
    cur.execute("SHOW COLUMNS FROM prets LIKE 'retour_reclame'")
    if not cur.fetchone():
        cur.execute("ALTER TABLE prets ADD COLUMN retour_reclame TINYINT NOT NULL DEFAULT 0 AFTER nb_prolongations")
        conn.commit()
        print('Colonne retour_reclame ajoutee sur prets.')
    cur.close()


def add_pret_sur_place_et_note(conn):
    """Ajoute sur_place et note sur prets si absentes.

    La consultation sur place et la note libre sont enregistrées par la banque de
    prêt et relues par le rapport mensuel, mais aucune migration ne créait leurs
    colonnes : une installation neuve refusait donc tout prêt, avec une erreur de
    colonne inconnue. Les bases déjà en service portent ces colonnes et ne voient
    rien changer.
    """
    cur = conn.cursor()
    cur.execute("SHOW COLUMNS FROM prets LIKE 'sur_place'")
    if not cur.fetchone():
        cur.execute("ALTER TABLE prets ADD COLUMN sur_place TINYINT(1) NOT NULL DEFAULT 0 "
                    "COMMENT 'Consultation sur place : ne compte pas dans le quota' "
                    "AFTER retour_reclame")
        conn.commit()
        print("Colonne sur_place ajoutée sur prets.")
    cur.execute("SHOW COLUMNS FROM prets LIKE 'note'")
    if not cur.fetchone():
        cur.execute("ALTER TABLE prets ADD COLUMN note TEXT NULL "
                    "COMMENT 'Note libre saisie à la banque de prêt' AFTER sur_place")
        conn.commit()
        print("Colonne note ajoutée sur prets.")
    cur.close()
def add_usager_marqueurs_tables(conn):
    """Crée les tables usager_marqueurs et usager_messages_circulation."""
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS usager_marqueurs (
            id INT AUTO_INCREMENT PRIMARY KEY,
            usager_id INT NOT NULL,
            type_marqueur VARCHAR(50) NOT NULL COMMENT 'carte_perdue, adresse_douteuse, dette_impayee, custom',
            message VARCHAR(255) DEFAULT '',
            bloquant TINYINT(1) DEFAULT 0 COMMENT 'Si 1, bloque le prêt',
            created_at DATETIME DEFAULT NOW(),
            INDEX idx_usager (usager_id),
            FOREIGN KEY (usager_id) REFERENCES usagers(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS usager_messages_circulation (
            id INT AUTO_INCREMENT PRIMARY KEY,
            usager_id INT NOT NULL,
            message TEXT NOT NULL,
            created_by VARCHAR(100) DEFAULT '',
            created_at DATETIME DEFAULT NOW(),
            INDEX idx_usager (usager_id),
            FOREIGN KEY (usager_id) REFERENCES usagers(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()
    cur.close()
    print("Tables usager_marqueurs + usager_messages_circulation OK.")


def add_materiel_tables(conn):
    """Crée les tables du module Gestion du matériel."""
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS materiel_categories (
            id INT AUTO_INCREMENT PRIMARY KEY,
            nom VARCHAR(100) NOT NULL,
            description TEXT,
            duree_pret_defaut INT DEFAULT 7 COMMENT 'Durée de prêt par défaut en jours',
            icone VARCHAR(50) DEFAULT 'package',
            created_at DATETIME DEFAULT NOW()
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS materiel_items (
            id INT AUTO_INCREMENT PRIMARY KEY,
            categorie_id INT NOT NULL,
            nom VARCHAR(255) NOT NULL,
            numero_serie VARCHAR(100),
            code_barres VARCHAR(50) UNIQUE,
            etat ENUM('fonctionnel','en_panne','en_reparation','reforme') DEFAULT 'fonctionnel',
            date_achat DATE,
            date_fin_garantie DATE,
            prix DECIMAL(10,2),
            marque VARCHAR(100),
            modele VARCHAR(100),
            note TEXT,
            site_id INT DEFAULT NULL,
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW(),
            INDEX idx_categorie (categorie_id),
            INDEX idx_etat (etat),
            FOREIGN KEY (categorie_id) REFERENCES materiel_categories(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS materiel_reservations (
            id INT AUTO_INCREMENT PRIMARY KEY,
            item_id INT NOT NULL,
            usager_id INT DEFAULT NULL,
            reserveur_login VARCHAR(100) DEFAULT '',
            date_debut DATE NOT NULL,
            date_fin DATE NOT NULL,
            motif VARCHAR(255) DEFAULT '',
            statut ENUM('reservee','en_cours','rendue','annulee') DEFAULT 'reservee',
            created_at DATETIME DEFAULT NOW(),
            INDEX idx_item (item_id),
            INDEX idx_dates (date_debut, date_fin),
            INDEX idx_statut (statut),
            FOREIGN KEY (item_id) REFERENCES materiel_items(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS materiel_maintenance (
            id INT AUTO_INCREMENT PRIMARY KEY,
            item_id INT NOT NULL,
            type_intervention ENUM('panne','reparation','maintenance_preventive','autre') DEFAULT 'panne',
            description TEXT NOT NULL,
            cout DECIMAL(10,2) DEFAULT NULL,
            prestataire VARCHAR(255) DEFAULT NULL,
            created_by VARCHAR(100) DEFAULT '',
            created_at DATETIME DEFAULT NOW(),
            INDEX idx_item (item_id),
            FOREIGN KEY (item_id) REFERENCES materiel_items(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    # Seed catégories par défaut si table vide
    cur.execute("SELECT COUNT(*) FROM materiel_categories")
    if cur.fetchone()[0] == 0:
        for nom, desc, duree, icone in [
            ("Tablettes", "Tablettes tactiles (iPad, Android)", 14, "tablet"),
            ("Liseuses", "Liseuses numériques (Kindle, Kobo)", 21, "book-open"),
            ("Ordinateurs portables", "Laptops et Chromebooks", 7, "laptop"),
            ("Robots éducatifs", "Robots de programmation (Bee-Bot, Ozobot, Thymio)", 7, "cpu"),
            ("Jeux vidéo", "Consoles et jeux", 14, "gamepad-2"),
            ("Matériel d'animation", "Vidéoprojecteurs, enceintes, micros", 1, "projector"),
            ("Jeux de société", "Jeux de plateau et jeux éducatifs", 21, "dice-5"),
        ]:
            cur.execute("INSERT INTO materiel_categories (nom, description, duree_pret_defaut, icone) VALUES (%s,%s,%s,%s)",
                        (nom, desc, duree, icone))
        print("Catégories matériel seed OK.")
    conn.commit()
    cur.close()
    print("Tables matériel OK.")


def add_oidc_params(conn):
    """Seed paramètres OIDC (SSO) dans parametres_globaux."""
    cur = conn.cursor()
    params = [
        ('oidc_actif', '0', "Activer l'authentification OIDC (SSO)"),
        ('oidc_discovery_url', '', "URL de découverte OIDC (ex: https://login.microsoftonline.com/{tenant}/v2.0/.well-known/openid-configuration)"),
        ('oidc_client_id', '', "Client ID de l'application enregistrée auprès de l'IdP"),
        ('oidc_client_secret', '', "Client Secret"),
        ('oidc_redirect_uri', '', "URI de callback (ex: https://quadrisigb.example.com/api/auth/oidc/callback)"),
        ('oidc_scope', 'openid email profile', "Scopes demandés à l'IdP"),
        ('oidc_bouton_label', 'Se connecter avec le SSO', "Texte du bouton SSO sur la page de login"),
        ('oidc_auto_create_user', '1', "Créer automatiquement un compte utilisateur si l'email n'existe pas"),
        ('oidc_default_role', 'user', "Rôle par défaut pour les comptes créés via OIDC (user, admin)"),
    ]
    for cle, valeur, desc in params:
        cur.execute(
            "INSERT IGNORE INTO parametres_globaux (cle, valeur, description) VALUES (%s, %s, %s)",
            (cle, valeur, desc)
        )
    conn.commit()
    cur.close()
    print("Paramètres OIDC OK.")


def add_saml_params(conn):
    """Seed paramètres SAML (SP) dans parametres_globaux."""
    cur = conn.cursor()
    params = [
        ('saml_actif', '0', "Activer l'authentification SAML 2.0 (SP)"),
        ('saml_libelle_bouton', 'Connexion agent (Ville)', "Texte du bouton SAML sur la page de login"),
        ('saml_sp_entity_id', '', "Entity ID du SP (ex: https://quadrisigb.example.com/api/auth/saml/metadata)"),
        ('saml_acs_url', '', "URL ACS du SP (ex: https://quadrisigb.example.com/api/auth/saml/acs)"),
        ('saml_sls_url', '', "URL SLS du SP pour la deconnexion unique (defaut: deduit de l'ACS)"),
        ('saml_idp_entity_id', '', "Entity ID de l'IdP de la collectivité"),
        ('saml_idp_sso_url', '', "URL SSO (Single Sign-On) de l'IdP"),
        ('saml_idp_slo_url', '', "URL SLO (Single Logout) de l'IdP (optionnel)"),
        ('saml_idp_x509cert', '', "Certificat X.509 de signature de l'IdP (PEM sans en-têtes)"),
        ('saml_sp_x509cert', '', "Certificat X.509 du SP (optionnel, pour signer les requêtes)"),
        ('saml_sp_private_key', '', "Clé privée du SP (optionnel, pour signer les requêtes)"),
        ('saml_attr_email', 'email', "Nom de l'attribut SAML portant l'email"),
        ('saml_attr_nom', 'sn', "Nom de l'attribut SAML portant le nom de famille"),
        ('saml_attr_prenom', 'givenName', "Nom de l'attribut SAML portant le prénom"),
        ('saml_role_attr', 'groups', "Nom de l'attribut SAML portant les groupes (mappés vers les profils)"),
        ('saml_default_role', 'user', "Rôle par défaut pour les comptes créés via SAML"),
        ('saml_auto_create_user', '1', "Créer automatiquement un compte si l'email n'existe pas"),
        ('saml_overwrite_roles_on_login', '1', "Resynchroniser rôle/permissions depuis les groupes à chaque connexion"),
    ]
    for cle, valeur, desc in params:
        cur.execute(
            "INSERT IGNORE INTO parametres_globaux (cle, valeur, description) VALUES (%s, %s, %s)",
            (cle, valeur, desc)
        )
    conn.commit()
    cur.close()
    print("Paramètres SAML OK.")


def add_acquisitions_tables(conn):
    """Crée les tables du module Acquisitions."""
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS acq_fournisseurs (
            id INT AUTO_INCREMENT PRIMARY KEY,
            nom VARCHAR(255) NOT NULL,
            contact VARCHAR(255) DEFAULT '',
            email VARCHAR(255) DEFAULT '',
            telephone VARCHAR(50) DEFAULT '',
            adresse TEXT,
            remise_defaut DECIMAL(5,2) DEFAULT 0,
            notes TEXT,
            actif TINYINT(1) DEFAULT 1,
            created_at DATETIME DEFAULT NOW()
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS acq_notices (
            id INT AUTO_INCREMENT PRIMARY KEY,
            titre VARCHAR(500) NOT NULL,
            auteur VARCHAR(255) DEFAULT '',
            isbn VARCHAR(20) DEFAULT '',
            editeur VARCHAR(255) DEFAULT '',
            date_publication VARCHAR(10) DEFAULT '',
            prix_public DECIMAL(10,2) DEFAULT NULL,
            type_doc VARCHAR(50) DEFAULT 'monographie',
            couverture_url VARCHAR(500) DEFAULT NULL,
            notes TEXT,
            notice_id INT DEFAULT NULL COMMENT 'Lien vers notice catalogue après conversion',
            created_by VARCHAR(100) DEFAULT '',
            created_at DATETIME DEFAULT NOW(),
            INDEX idx_isbn (isbn),
            INDEX idx_notice (notice_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS acq_commandes (
            id INT AUTO_INCREMENT PRIMARY KEY,
            fournisseur_id INT NOT NULL,
            numero VARCHAR(20) NOT NULL,
            date_commande DATE DEFAULT (CURDATE()),
            site_id INT DEFAULT NULL,
            statut ENUM('brouillon','envoyee','partielle','recue','cloturee') DEFAULT 'brouillon',
            notes TEXT,
            created_by VARCHAR(100) DEFAULT '',
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW(),
            INDEX idx_fournisseur (fournisseur_id),
            INDEX idx_statut (statut),
            FOREIGN KEY (fournisseur_id) REFERENCES acq_fournisseurs(id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS acq_lignes_commande (
            id INT AUTO_INCREMENT PRIMARY KEY,
            commande_id INT NOT NULL,
            acq_notice_id INT NOT NULL,
            quantite INT DEFAULT 1,
            prix_unitaire DECIMAL(10,2) NOT NULL,
            remise_pct DECIMAL(5,2) DEFAULT 0,
            montant_net DECIMAL(10,2) GENERATED ALWAYS AS (ROUND(prix_unitaire * quantite * (1 - remise_pct/100), 2)) STORED,
            statut ENUM('en_attente','recue','annulee') DEFAULT 'en_attente',
            exemplaire_id INT DEFAULT NULL COMMENT 'Rempli à la réception',
            created_at DATETIME DEFAULT NOW(),
            INDEX idx_commande (commande_id),
            FOREIGN KEY (commande_id) REFERENCES acq_commandes(id) ON DELETE CASCADE,
            FOREIGN KEY (acq_notice_id) REFERENCES acq_notices(id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS acq_factures (
            id INT AUTO_INCREMENT PRIMARY KEY,
            fournisseur_id INT NOT NULL,
            numero_facture VARCHAR(50) NOT NULL,
            date_facture DATE,
            montant_total DECIMAL(10,2) NOT NULL,
            notes TEXT,
            created_at DATETIME DEFAULT NOW(),
            FOREIGN KEY (fournisseur_id) REFERENCES acq_fournisseurs(id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS acq_facture_lignes (
            id INT AUTO_INCREMENT PRIMARY KEY,
            facture_id INT NOT NULL,
            commande_id INT NOT NULL,
            montant DECIMAL(10,2) NOT NULL,
            FOREIGN KEY (facture_id) REFERENCES acq_factures(id) ON DELETE CASCADE,
            FOREIGN KEY (commande_id) REFERENCES acq_commandes(id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    conn.commit()
    cur.close()
    print("Tables acquisitions OK.")


def add_acq_suggestions_table(conn):
    """Table suggestions d'achat."""
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS acq_suggestions (
            id INT AUTO_INCREMENT PRIMARY KEY,
            titre VARCHAR(500) NOT NULL,
            auteur VARCHAR(255) DEFAULT '',
            isbn VARCHAR(20) DEFAULT '',
            editeur VARCHAR(255) DEFAULT '',
            notes TEXT,
            usager_id INT DEFAULT NULL COMMENT 'Si suggestion usager',
            agent_login VARCHAR(100) DEFAULT '' COMMENT 'Si suggestion bibliothécaire',
            contact_nom VARCHAR(255) DEFAULT NULL COMMENT 'Si suggestion via formulaire public anonyme',
            contact_email VARCHAR(255) DEFAULT NULL,
            statut ENUM('proposee','acceptee','rejetee','commandee','recue') DEFAULT 'proposee',
            motif_rejet VARCHAR(255) DEFAULT NULL,
            acq_notice_id INT DEFAULT NULL COMMENT 'Lien vers notice acquisition si acceptée',
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW(),
            INDEX idx_statut (statut),
            INDEX idx_usager (usager_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    for col in ("contact_nom", "contact_email"):
        cur.execute("SHOW COLUMNS FROM acq_suggestions LIKE %s", (col,))
        if not cur.fetchone():
            cur.execute(f"ALTER TABLE acq_suggestions ADD COLUMN {col} VARCHAR(255) DEFAULT NULL")
    conn.commit()
    cur.close()
    print("Table acq_suggestions OK.")


def add_support_tables(conn):
    """Tables du module Support intégré (ex-Bibsupport)."""
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS support_tickets (
            id INT AUTO_INCREMENT PRIMARY KEY,
            usager_id INT DEFAULT NULL,
            agent_login VARCHAR(100) DEFAULT NULL,
            titre VARCHAR(300) NOT NULL,
            description TEXT,
            categorie ENUM('pret_retour','inscription','catalogue','reservation','informatique','suggestion','autre') DEFAULT 'autre',
            statut ENUM('ouvert','en_cours','resolu','ferme') DEFAULT 'ouvert',
            reponse_ia TEXT DEFAULT NULL,
            urgence_ia ENUM('faible','normale','haute') DEFAULT 'normale',
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW(),
            INDEX idx_statut (statut),
            INDEX idx_usager (usager_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS support_commentaires (
            id INT AUTO_INCREMENT PRIMARY KEY,
            ticket_id INT NOT NULL,
            auteur VARCHAR(200) DEFAULT '',
            texte TEXT NOT NULL,
            source ENUM('usager','agent','ia') DEFAULT 'usager',
            created_at DATETIME DEFAULT NOW(),
            FOREIGN KEY (ticket_id) REFERENCES support_tickets(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    # Paramètre IA
    cur.execute("INSERT IGNORE INTO parametres_globaux (cle, valeur, description) VALUES (%s, %s, %s)",
                ("support_ia_actif", "0", "Activer le triage IA des tickets support (nécessite ANTHROPIC_API_KEY)"))
    conn.commit()
    cur.close()
    print("Tables support OK.")


def add_action_culturelle_tables(conn):
    """Tables du module Action culturelle (ex-GAC intégré)."""
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS ac_evenements (
            id INT AUTO_INCREMENT PRIMARY KEY,
            titre VARCHAR(300) NOT NULL,
            description TEXT,
            categorie ENUM('animation','formation','atelier','exposition','spectacle','rencontre','autre') DEFAULT 'animation',
            date_debut DATETIME NOT NULL,
            date_fin DATETIME DEFAULT NULL,
            lieu VARCHAR(255) DEFAULT '',
            capacite INT DEFAULT NULL,
            intervenant VARCHAR(255) DEFAULT '',
            public_cible ENUM('tout_public','enfants','ados','adultes','familles','professionnels') DEFAULT 'tout_public',
            site_id INT DEFAULT NULL,
            gratuit TINYINT(1) DEFAULT 1,
            tarif DECIMAL(10,2) DEFAULT NULL,
            statut ENUM('brouillon','publie','annule','termine') DEFAULT 'brouillon',
            publier_site TINYINT(1) DEFAULT 1,
            image_url VARCHAR(500) DEFAULT NULL,
            created_by VARCHAR(100) DEFAULT '',
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW(),
            INDEX idx_date (date_debut),
            INDEX idx_statut (statut),
            INDEX idx_site (site_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS ac_inscriptions (
            id INT AUTO_INCREMENT PRIMARY KEY,
            evenement_id INT NOT NULL,
            usager_id INT DEFAULT NULL,
            nom VARCHAR(200) DEFAULT '',
            email VARCHAR(255) DEFAULT '',
            telephone VARCHAR(50) DEFAULT '',
            nb_places INT DEFAULT 1,
            statut ENUM('inscrit','liste_attente','annule','present','absent') DEFAULT 'inscrit',
            created_at DATETIME DEFAULT NOW(),
            INDEX idx_evenement (evenement_id),
            INDEX idx_usager (usager_id),
            FOREIGN KEY (evenement_id) REFERENCES ac_evenements(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()
    cur.close()
    print("Tables action culturelle OK.")


def add_poldoc_tables(conn):
    """Tables du module Politique documentaire."""
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS poldoc_enveloppes (
            id INT AUTO_INCREMENT PRIMARY KEY,
            nom VARCHAR(255) NOT NULL,
            parent_id INT DEFAULT NULL,
            criteres JSON NOT NULL COMMENT 'Ex: {"section":"Jeunesse","type_doc":"monographie","cote_prefix":"BD"}',
            annee INT NOT NULL,
            montant_cible DECIMAL(10,2) DEFAULT 0,
            docs_cible INT DEFAULT 0,
            taux_renouvellement_cible DECIMAL(5,2) DEFAULT NULL,
            notes TEXT,
            created_at DATETIME DEFAULT NOW(),
            INDEX idx_annee (annee)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()
    cur.close()
    print("Tables politique documentaire OK.")


def add_planning_bridge_params(conn):
    """Paramètres pour le bridge Bibsolver (planning RH)."""
    cur = conn.cursor()
    params = [
        ('bibsolver_url', '', "URL de l'instance Bibsolver (ex: https://bibsolver.example.com)"),
        ('bibsolver_api_key', '', "Clé API ou token JWT Bibsolver pour l'accès inter-services"),
        ('bibsolver_actif', '0', "Activer le module Planning (bridge Bibsolver)"),
    ]
    for cle, valeur, desc in params:
        cur.execute("INSERT IGNORE INTO parametres_globaux (cle, valeur, description) VALUES (%s, %s, %s)", (cle, valeur, desc))
    conn.commit()
    cur.close()
    print("Paramètres bridge Bibsolver OK.")


def add_ncip_params(conn):
    """Paramètre d'activation du serveur NCIP (Z39.83)."""
    cur = conn.cursor()
    params = [
        ('ncip_actif', '0', "Activer le serveur NCIP (Z39.83) sur /api/ncip (automates, partage de ressources)"),
    ]
    for cle, valeur, desc in params:
        cur.execute("INSERT IGNORE INTO parametres_globaux (cle, valeur, description) VALUES (%s, %s, %s)", (cle, valeur, desc))
    conn.commit()
    cur.close()
    print("Paramètre NCIP OK.")


def add_enrichment(conn):
    """Enrichissement externe du catalogue public (Wikipédia/Google Books/oEmbed) : cache + params."""
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS enrichissement_cache (
            cle VARCHAR(255) PRIMARY KEY,
            contenu_json MEDIUMTEXT,
            fetched_at DATETIME
        )
    """)
    params = [
        ('enrichissement_actif', '0', "Activer l'enrichissement externe du catalogue public (Wikipédia, Google Books, oEmbed vidéo)"),
        ('enrich_wikipedia', '1', "Source enrichissement : biographie d'auteur via Wikipédia"),
        ('enrich_google_books', '1', "Source enrichissement : résumé via Google Books (par ISBN)"),
        ('enrich_oembed', '1', "Source enrichissement : bande-annonce via oEmbed (URL vidéo en zone 856)"),
    ]
    for cle, valeur, desc in params:
        cur.execute("INSERT IGNORE INTO parametres_globaux (cle, valeur, description) VALUES (%s, %s, %s)", (cle, valeur, desc))
    conn.commit()
    cur.close()
    print("Enrichissement externe (cache + params) OK.")


def add_preinscriptions(conn):
    """(Pré)inscription en ligne d'un nouvel usager : table des demandes + paramètre d'activation."""
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS preinscriptions (
            id INT AUTO_INCREMENT PRIMARY KEY,
            nom VARCHAR(100) NOT NULL,
            prenom VARCHAR(100),
            date_naissance DATE,
            email VARCHAR(150),
            telephone VARCHAR(20),
            adresse VARCHAR(255),
            code_postal VARCHAR(10),
            ville VARCHAR(100),
            message TEXT,
            site_souhaite_id INT,
            statut ENUM('en_attente','validee','rejetee') DEFAULT 'en_attente',
            motif_rejet VARCHAR(255),
            usager_id INT,
            traite_par INT,
            traite_at DATETIME,
            created_at DATETIME DEFAULT NOW(),
            INDEX idx_statut (statut)
        )
    """)
    cur.execute("INSERT IGNORE INTO parametres_globaux (cle, valeur, description) VALUES (%s, %s, %s)",
                ('preinscription_active', '0', "Activer la (pré)inscription en ligne d'un nouvel usager depuis le portail public"))
    conn.commit()
    cur.close()
    print("(Pré)inscription en ligne (table + param) OK.")


def add_cc_creneau(conn):
    """Clique & Collecte : créneau de retrait choisi par l'usager."""
    cur = conn.cursor()
    for col in (
        "ADD COLUMN IF NOT EXISTS creneau_retrait_date DATE",
        "ADD COLUMN IF NOT EXISTS creneau_retrait_debut TIME",
        "ADD COLUMN IF NOT EXISTS creneau_retrait_fin TIME",
    ):
        try:
            cur.execute(f"ALTER TABLE reservations {col}")
        except Exception:
            pass
    # Une base ancienne porte d'autres valeurs (« satisfaite ») : la migration ajoute
    # les valeurs manquantes à celles qui existent et n'en retire jamais aucune.
    cur.execute("SELECT COLUMN_TYPE FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() "
                "AND TABLE_NAME='reservations' AND COLUMN_NAME='statut'")
    valeurs = re.findall(r"'([^']*)'", cur.fetchone()[0])
    manquantes = [v for v in ('en_attente', 'disponible', 'en_transit', 'expiree', 'annulee',
                              'suspendue', 'honoree') if v not in valeurs]
    if manquantes:
        liste = ",".join(f"'{v}'" for v in valeurs + manquantes)
        cur.execute(f"ALTER TABLE reservations MODIFY COLUMN statut ENUM({liste}) DEFAULT 'en_attente'")
    cur.execute("INSERT IGNORE INTO parametres_globaux (cle, valeur, description) VALUES (%s, %s, %s)",
                ('cc_creneau_actif', '0', "Clique & Collecte : permettre à l'usager de choisir un créneau horaire de retrait pour ses réservations disponibles"))
    conn.commit()
    cur.close()
    print("Clique & Collecte créneau de retrait (colonnes + param) OK.")


def add_catalogue_commandes_param(conn):
    """Affichage public du statut « en commande » au catalogue."""
    cur = conn.cursor()
    cur.execute("INSERT IGNORE INTO parametres_globaux (cle, valeur, description) VALUES (%s, %s, %s)",
                ('catalogue_affiche_commandes', '0', "Afficher au catalogue public le statut « en commande » des documents en cours d'acquisition"))
    conn.commit()
    cur.close()
    print("Param catalogue « en commande » OK.")


def add_batch_operations(conn):
    """Historique des corrections en masse : aperçu avant application et annulation après coup."""
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS batch_operations (
            id INT AUTO_INCREMENT PRIMARY KEY,
            panier_id INT,
            user_id INT,
            type_entite VARCHAR(20),
            action VARCHAR(40),
            cible_table VARCHAR(40),
            cible_colonne VARCHAR(40),
            nouvelle_valeur VARCHAR(255),
            snapshot_json MEDIUMTEXT,
            affected INT DEFAULT 0,
            undone TINYINT(1) DEFAULT 0,
            undone_at DATETIME NULL,
            created_at DATETIME DEFAULT NOW(),
            INDEX idx_user (user_id, created_at)
        )
    """)
    conn.commit()
    cur.close()
    print("Historique corrections en masse (batch_operations) OK.")


def add_analyse_rapports_table(conn):
    """Table des rapports d analyse sauvegardés."""
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS analyse_rapports (
            id INT AUTO_INCREMENT PRIMARY KEY,
            titre VARCHAR(200) NOT NULL,
            commentaire TEXT,
            config JSON NOT NULL,
            created_by INT,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            FOREIGN KEY (created_by) REFERENCES utilisateurs(id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()
    cur.close()
    print("Table analyse_rapports OK.")


def add_rapport_planifications(conn):
    """Programmation (cron) des rapports d'analyse sauvegardés."""
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS rapport_planifications (
            id INT AUTO_INCREMENT PRIMARY KEY,
            rapport_id INT NOT NULL,
            frequence ENUM('quotidien','hebdomadaire','mensuel') NOT NULL DEFAULT 'mensuel',
            jour INT DEFAULT NULL,
            heure INT NOT NULL DEFAULT 7,
            destinataires TEXT NOT NULL,
            format ENUM('csv') NOT NULL DEFAULT 'csv',
            actif TINYINT(1) NOT NULL DEFAULT 1,
            last_run_at DATETIME DEFAULT NULL,
            derniere_erreur VARCHAR(500) DEFAULT NULL,
            created_by INT,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (rapport_id) REFERENCES analyse_rapports(id) ON DELETE CASCADE,
            INDEX idx_actif (actif)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()
    cur.close()
    print("Table rapport_planifications OK.")


def add_synonymes_recherche(conn):
    """Groupes de synonymes pour la recherche : une requête sur un terme du groupe
    ramène aussi les documents indexés sous ses équivalents."""
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS synonymes_recherche (
            id INT AUTO_INCREMENT PRIMARY KEY,
            groupe TEXT NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()
    cur.close()
    print("Table synonymes_recherche OK.")


def add_rameau_import_jobs(conn):
    """Suivi des imports en masse du référentiel Rameau."""
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS rameau_import_jobs (
            id INT AUTO_INCREMENT PRIMARY KEY,
            statut ENUM('en_cours','termine','erreur') NOT NULL DEFAULT 'en_cours',
            source VARCHAR(255),
            total INT DEFAULT 0,
            traites INT DEFAULT 0,
            crees INT DEFAULT 0,
            erreur VARCHAR(500),
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            finished_at DATETIME DEFAULT NULL
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()
    cur.close()
    print("Table rameau_import_jobs OK.")


def add_autorite_renvois_relations(conn):
    """Renvois (formes rejetées) et liens sémantiques TG/TS/TA des autorités — reco BnF RAMEAU."""
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS autorite_renvois (
            id INT AUTO_INCREMENT PRIMARY KEY,
            autorite_id INT NOT NULL,
            forme VARCHAR(500) NOT NULL,
            FOREIGN KEY (autorite_id) REFERENCES autorites(id) ON DELETE CASCADE,
            INDEX idx_aut (autorite_id),
            FULLTEXT idx_forme_renvoi (forme)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS autorite_relations (
            id INT AUTO_INCREMENT PRIMARY KEY,
            autorite_id INT NOT NULL,
            type ENUM('TG','TS','TA') NOT NULL,
            cible_ark VARCHAR(50),
            cible_autorite_id INT DEFAULT NULL,
            cible_label VARCHAR(500),
            FOREIGN KEY (autorite_id) REFERENCES autorites(id) ON DELETE CASCADE,
            INDEX idx_aut (autorite_id),
            INDEX idx_cible (cible_autorite_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()
    cur.close()
    print("Tables autorite_renvois / autorite_relations OK.")


def add_cas_server_tables(conn):
    """Serveur CAS (SSO sortant) : registre des services
    autorisés + tickets de service à usage unique. Gardé par le paramètre
    global `cas_actif` (défaut 0)."""
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS cas_services (
            id INT AUTO_INCREMENT PRIMARY KEY,
            nom VARCHAR(150) NOT NULL,
            service_url VARCHAR(500) NOT NULL,
            actif TINYINT(1) DEFAULT 1,
            attr_nom TINYINT(1) DEFAULT 1,
            attr_email TINYINT(1) DEFAULT 1,
            attr_categorie TINYINT(1) DEFAULT 1,
            attr_ville TINYINT(1) DEFAULT 0,
            created_at DATETIME DEFAULT NOW(),
            INDEX idx_actif (actif)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS cas_tickets (
            id INT AUTO_INCREMENT PRIMARY KEY,
            ticket VARCHAR(80) NOT NULL UNIQUE,
            service VARCHAR(500) NOT NULL,
            usager_id INT NOT NULL,
            created_at DATETIME DEFAULT NOW(),
            consomme TINYINT(1) DEFAULT 0,
            INDEX idx_ticket (ticket),
            FOREIGN KEY (usager_id) REFERENCES usagers(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    cur.execute(
        "INSERT IGNORE INTO parametres_globaux (cle, valeur) VALUES ('cas_actif', '0')"
    )
    conn.commit()
    cur.close()
    print("Tables cas_services / cas_tickets OK.")


def add_exemplaire_mode_acquisition(conn):
    """Mode d'acquisition sur l'exemplaire : distinguer achat,
    don, échange, dépôt légal, etc., et tracer l'origine (donateur, source) pour
    l'exploitation statistique des dons."""
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM information_schema.columns WHERE table_schema=DATABASE() "
                "AND table_name='exemplaires' AND column_name='mode_acquisition'")
    if cur.fetchone()[0] == 0:
        cur.execute("ALTER TABLE exemplaires ADD COLUMN mode_acquisition "
                    "ENUM('achat','don','echange','depot_legal','autre') DEFAULT 'achat' AFTER prix")
        cur.execute("ALTER TABLE exemplaires ADD COLUMN origine_acquisition VARCHAR(200) NULL AFTER mode_acquisition")
        cur.execute("ALTER TABLE exemplaires ADD INDEX idx_mode_acq (mode_acquisition)")
        conn.commit()
        print("Colonnes exemplaires.mode_acquisition / origine_acquisition ajoutées.")
    cur.close()


def add_exemplaire_champs_avances(conn):
    """Champs exemplaire avancés : n° d'inventaire auto +
    date, tomaison, code de gestion, note publique typée, codes statistiques,
    statut nouveauté daté. + paramètre de durée de nouveauté."""
    cur = cur_check = conn.cursor()
    cols = {
        "numero_inventaire": "VARCHAR(30) NULL",
        "date_inventaire": "DATE NULL",
        "tomaison": "VARCHAR(50) NULL",
        "code_gestion": "VARCHAR(40) NULL",          # abîmé, disparu, masqué, en reliure…
        "note_public_type": "VARCHAR(60) NULL",      # consultation sur place, communication différée…
        "code_statistique": "VARCHAR(60) NULL",      # centre d'intérêt / genre / catégorie statistique
        "nouveaute": "TINYINT(1) DEFAULT 0",
        "nouveaute_fin": "DATE NULL",
    }
    cur_check.execute("SELECT column_name FROM information_schema.columns "
                      "WHERE table_schema=DATABASE() AND table_name='exemplaires'")
    present = {r[0] for r in cur_check.fetchall()}
    added = 0
    for name, ddl in cols.items():
        if name not in present:
            cur.execute(f"ALTER TABLE exemplaires ADD COLUMN {name} {ddl}")
            added += 1
    if "numero_inventaire" not in present:
        cur.execute("ALTER TABLE exemplaires ADD INDEX idx_inventaire (numero_inventaire)")
    if "nouveaute" not in present:
        cur.execute("ALTER TABLE exemplaires ADD INDEX idx_nouveaute (nouveaute, nouveaute_fin)")
    cur.execute("INSERT IGNORE INTO parametres_globaux (cle, valeur) VALUES ('nouveaute_duree_jours', '0')")
    conn.commit()
    cur.close()


def add_exemplaire_cotation_zones_locales(conn):
    """Type de cote, localisation temporaire et trois zones locales sur l'exemplaire.

    Le type de cote dit selon quel système la cote se lit : une bibliothèque de
    santé range en NLM quand ses voisines rangent en Dewey, et le lecteur qui
    déchiffre « WB 100 » n'y trouve rien s'il l'attend en décimale. Il se règle
    donc par exemplaire, avec une valeur par défaut portée par la bibliothèque.

    La localisation temporaire double la localisation permanente au lieu de
    l'écraser : un exemplaire parti en exposition six semaines doit retrouver
    son rayon sans qu'un agent ait à se souvenir d'où il venait.

    Les trois zones locales restent vides tant que l'établissement ne les a pas
    nommées, et n'encombrent alors ni la fiche ni les exports.
    """
    cur = conn.cursor()
    colonnes = {
        "cote_type": "VARCHAR(20) NULL",
        "localisation_temporaire": "VARCHAR(150) NULL",
        "localisation_temporaire_fin": "DATE NULL",
        "zone_locale_1": "VARCHAR(120) NULL",
        "zone_locale_2": "VARCHAR(120) NULL",
        "zone_locale_3": "VARCHAR(120) NULL",
    }
    cur.execute("SELECT column_name FROM information_schema.columns "
                "WHERE table_schema=DATABASE() AND table_name='exemplaires'")
    presentes = {r[0] for r in cur.fetchall()}
    for nom, ddl in colonnes.items():
        if nom not in presentes:
            cur.execute(f"ALTER TABLE exemplaires ADD COLUMN {nom} {ddl}")
    if "cote_type" not in presentes:
        cur.execute("ALTER TABLE exemplaires ADD INDEX idx_cote_type (cote_type)")
    if "localisation_temporaire_fin" not in presentes:
        # La tâche quotidienne balaie les échéances dépassées : elle a besoin
        # d'atteindre la poignée d'exemplaires concernés sans lire la table.
        cur.execute("ALTER TABLE exemplaires ADD INDEX idx_loc_temp_fin (localisation_temporaire_fin)")
    for numero in (1, 2, 3):
        if f"zone_locale_{numero}" not in presentes:
            cur.execute(f"ALTER TABLE exemplaires ADD INDEX idx_zone_locale_{numero} (zone_locale_{numero})")

    cur.execute("SHOW COLUMNS FROM sites LIKE 'cote_type_defaut'")
    if not cur.fetchone():
        cur.execute("ALTER TABLE sites ADD COLUMN cote_type_defaut VARCHAR(20) NULL DEFAULT 'dewey'")

    # Le retour automatique à la localisation permanente s'inscrit dans le même
    # journal que les réaffectations manuelles : l'agent qui cherche pourquoi un
    # exemplaire a bougé lit une seule liste.
    cur.execute("SELECT column_type FROM information_schema.columns "
                "WHERE table_schema=DATABASE() AND table_name='exemplaire_localisation_hist' "
                "AND column_name='origine'")
    ligne = cur.fetchone()
    if ligne and "temporaire" not in ligne[0]:
        cur.execute("ALTER TABLE exemplaire_localisation_hist MODIFY origine "
                    "ENUM('panier','unitaire','flottant','temporaire') NOT NULL DEFAULT 'panier'")

    cur.execute("""
        CREATE TABLE IF NOT EXISTS exemplaire_zones_locales (
            numero TINYINT PRIMARY KEY,
            libelle VARCHAR(80) NOT NULL DEFAULT '',
            aide VARCHAR(255) NOT NULL DEFAULT '',
            actif TINYINT(1) DEFAULT 0
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS exemplaire_zones_locales_valeurs (
            id INT AUTO_INCREMENT PRIMARY KEY,
            zone_numero TINYINT NOT NULL,
            valeur VARCHAR(120) NOT NULL,
            ordre INT DEFAULT 0,
            actif TINYINT(1) DEFAULT 1,
            UNIQUE KEY uq_zone_valeur (zone_numero, valeur),
            INDEX idx_zone (zone_numero, ordre),
            FOREIGN KEY (zone_numero) REFERENCES exemplaire_zones_locales(numero) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    # Les trois lignes existent d'emblée, inactives : l'administrateur les nomme,
    # il n'a pas à les créer.
    for numero in (1, 2, 3):
        cur.execute("INSERT IGNORE INTO exemplaire_zones_locales (numero, libelle, actif) "
                    "VALUES (%s, %s, 0)", (numero, f"Zone locale {numero}"))
    conn.commit()
    cur.close()
    print("Type de cote, localisation temporaire et zones locales exemplaire OK.")


def add_recherche_public_a3(conn):
    """Recherche & catalogue public :
    historique passif des recherches professionnelles, seuil d'invitation à
    reformuler, et visibilité de la vue UNIMARC au catalogue public."""
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS historique_recherches (
            id INT AUTO_INCREMENT PRIMARY KEY,
            user_id INT NOT NULL,
            module VARCHAR(50) NOT NULL DEFAULT 'catalogue',
            requete VARCHAR(500) NOT NULL,
            filtres JSON NULL,
            nb_resultats INT NULL,
            created_at DATETIME DEFAULT NOW(),
            INDEX idx_user_date (user_id, created_at),
            FOREIGN KEY (user_id) REFERENCES utilisateurs(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    # Seuil au-delà duquel le catalogue invite à préciser la recherche
    cur.execute("INSERT IGNORE INTO parametres_globaux (cle, valeur) VALUES ('recherche_seuil_reformulation', '500')")
    # Vue UNIMARC visible au catalogue public (1 = oui)
    cur.execute("INSERT IGNORE INTO parametres_globaux (cle, valeur) VALUES ('catalogue_public_vue_unimarc', '1')")
    # Envoi d'une notice par courriel depuis le catalogue public (1 = oui)
    cur.execute("INSERT IGNORE INTO parametres_globaux (cle, valeur) VALUES ('catalogue_public_envoi_mail', '1')")
    conn.commit()
    cur.close()
    print("Recherche/catalogue public A3 OK.")


def add_periodiques_relances_a4(conn):
    """Périodiques : suivi des réclamations fournisseur sur
    les numéros en retard (date de dernière relance + compteur)."""
    cur = conn.cursor()
    cur.execute("SELECT column_name FROM information_schema.columns "
                "WHERE table_schema=DATABASE() AND table_name='periodiques_numeros'")
    present = {r[0] for r in cur.fetchall()}
    if "reclame_le" not in present:
        cur.execute("ALTER TABLE periodiques_numeros ADD COLUMN reclame_le DATE NULL")
    if "nb_relances" not in present:
        cur.execute("ALTER TABLE periodiques_numeros ADD COLUMN nb_relances INT DEFAULT 0")
    conn.commit()
    cur.close()
    print("Périodiques relances A4 OK.")


def add_admin_a5(conn):
    """Circulation & administration :
    identifiant de retrait anonyme des réservations + exports automatiques programmés."""
    cur = conn.cursor()
    # Mode d'étiquette des réservations en étagère : nom | initiales | code
    cur.execute("INSERT IGNORE INTO parametres_globaux (cle, valeur) VALUES ('reservation_etiquette_mode', 'nom')")
    # Exports programmés (s'appuie sur un modèle d'export existant)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS exports_programmes (
            id INT AUTO_INCREMENT PRIMARY KEY,
            user_id INT NOT NULL,
            nom VARCHAR(150) NOT NULL,
            modele_id INT NOT NULL,
            email VARCHAR(190) NOT NULL,
            frequence VARCHAR(20) NOT NULL DEFAULT 'hebdomadaire',
            actif TINYINT(1) DEFAULT 1,
            last_run DATETIME NULL,
            derniere_erreur VARCHAR(500) NULL,
            created_at DATETIME DEFAULT NOW(),
            INDEX idx_actif (actif),
            FOREIGN KEY (user_id) REFERENCES utilisateurs(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()
    cur.close()
    print("Admin A5 (réservation anonyme + exports programmés) OK.")


def add_portail_a6(conn):
    """Portail : liste blanche de domaines pour les blocs widget
    (oEmbed / iframe de confiance)."""
    cur = conn.cursor()
    defaut = ("youtube.com,youtu.be,www.youtube.com,player.vimeo.com,vimeo.com,"
              "dailymotion.com,www.dailymotion.com,geo.dailymotion.com,"
              "openstreetmap.org,www.openstreetmap.org,umap.openstreetmap.fr,"
              "w.soundcloud.com,open.spotify.com,bandcamp.com,"
              "calameo.com,v.calameo.com,gallica.bnf.fr")
    cur.execute("INSERT IGNORE INTO parametres_globaux (cle, valeur) VALUES ('cms_widget_domaines', %s)", (defaut,))
    # Autoriser le type de bloc « widget »
    cur.execute("SHOW COLUMNS FROM blocs_contenu LIKE 'type'")
    col = cur.fetchone()
    if col and "widget" not in (col[1] or ""):
        cur.execute("ALTER TABLE blocs_contenu MODIFY COLUMN type "
                    "ENUM('texte','carousel','widget') NOT NULL DEFAULT 'texte'")
    conn.commit()
    cur.close()
    print("Portail A6 (widget whitelist) OK.")


def add_ac_rappels_a6(conn):
    """Action culturelle : rappels automatiques avant événement
    aux personnes inscrites (délai paramétrable + horodatage anti-doublon)."""
    cur = conn.cursor()
    cur.execute("INSERT IGNORE INTO parametres_globaux (cle, valeur) VALUES ('ac_rappel_jours_avant', '2')")
    cur.execute("SELECT column_name FROM information_schema.columns "
                "WHERE table_schema=DATABASE() AND table_name='ac_inscriptions'")
    present = {r[0] for r in cur.fetchall()}
    if "rappel_le" not in present:
        cur.execute("ALTER TABLE ac_inscriptions ADD COLUMN rappel_le DATE NULL")
    conn.commit()
    cur.close()
    print("Action culturelle rappels A6 OK.")


def add_usagers_champs_reseau_c1(conn):
    """Usagers : champs propres au réseau (sexe, CSP,
    établissement/classe, code quartier) + bornes des tranches d'âge."""
    cur = conn.cursor()
    cols = {
        "sexe": "VARCHAR(20) NULL",            # F, M, autre, non_renseigne
        "csp": "VARCHAR(80) NULL",             # catégorie socioprofessionnelle
        "etablissement": "VARCHAR(150) NULL",  # collectivités : école/organisme
        "classe": "VARCHAR(50) NULL",          # collectivités : classe/niveau
        "code_quartier": "VARCHAR(40) NULL",   # inscrits extérieurs / découpage local
    }
    cur.execute("SELECT column_name FROM information_schema.columns "
                "WHERE table_schema=DATABASE() AND table_name='usagers'")
    present = {r[0] for r in cur.fetchall()}
    for name, ddl in cols.items():
        if name not in present:
            cur.execute(f"ALTER TABLE usagers ADD COLUMN {name} {ddl}")
    # Bornes (âges de bascule) des tranches d'âge, ascendantes
    cur.execute("INSERT IGNORE INTO parametres_globaux (cle, valeur) VALUES "
                "('usager_tranches_age', '3,6,11,15,18,26,45,65')")
    conn.commit()
    cur.close()
    print("Usagers champs réseau C1 OK.")


def add_recherche_federee(conn):
    """Recherche fédérée publique : colonne federe_public sur catalog_sources,
    table de cache des résultats, paramètre d'activation (OFF par défaut)."""
    cur = conn.cursor()
    cur.execute("SHOW COLUMNS FROM catalog_sources LIKE 'federe_public'")
    if not cur.fetchone():
        cur.execute("ALTER TABLE catalog_sources ADD COLUMN federe_public TINYINT(1) DEFAULT 0 AFTER actif")
    cur.execute("""
        CREATE TABLE IF NOT EXISTS federation_cache (
            cle VARCHAR(255) PRIMARY KEY,
            resultats MEDIUMTEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)
    cur.execute("INSERT IGNORE INTO parametres_globaux (cle, valeur) VALUES ('recherche_federee_active', '0')")
    conn.commit()
    cur.close()
    print("Recherche fédérée OK (federe_public + cache + param).")


def add_pilon_c2(conn):
    """Désherbage : codes de pilon paramétrables + motif de
    pilon sur l'exemplaire désherbé."""
    cur = conn.cursor()
    cur.execute("SELECT column_name FROM information_schema.columns "
                "WHERE table_schema=DATABASE() AND table_name='exemplaires'")
    present = {r[0] for r in cur.fetchall()}
    if "motif_pilon" not in present:
        cur.execute("ALTER TABLE exemplaires ADD COLUMN motif_pilon VARCHAR(60) NULL")
    # Vocabulaire de codes de pilon, paramétrable (libellés séparés par des virgules)
    cur.execute("INSERT IGNORE INTO parametres_globaux (cle, valeur) VALUES "
                "('codes_pilon', 'Mauvais état,Obsolète,Doublon,Perdu,Don non retenu,Désuet,Peu emprunté')")
    conn.commit()
    cur.close()
    print("Pilon C2 OK.")


def add_acces_expiration_c3(conn):
    """Comptes agents : expiration d'un accès dans le temps."""
    cur = conn.cursor()
    cur.execute("SELECT column_name FROM information_schema.columns "
                "WHERE table_schema=DATABASE() AND table_name='utilisateurs'")
    present = {r[0] for r in cur.fetchall()}
    if "date_expiration_acces" not in present:
        cur.execute("ALTER TABLE utilisateurs ADD COLUMN date_expiration_acces DATE NULL")
    conn.commit()
    cur.close()
    print("Accès expiration C3 OK.")


def add_audit_securite(conn):
    """Journal d'audit de sécurité (traçabilité ANSSI / marché Justice).
    Table append-only : événements d'authentification, gestion des comptes,
    habilitations, exports. `acteur_login` est conservé en clair pour garder
    la trace même après suppression du compte. `details` contient un contexte
    JSON SANS aucun secret (mot de passe / jeton / OTP jamais journalisés)."""
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS audit_securite (
            id BIGINT AUTO_INCREMENT PRIMARY KEY,
            horodatage DATETIME DEFAULT NOW(),
            acteur_id INT NULL,
            acteur_login VARCHAR(100),
            action VARCHAR(60) NOT NULL,
            cible VARCHAR(255),
            adresse_ip VARCHAR(64),
            details TEXT,
            INDEX idx_audit_horodatage (horodatage),
            INDEX idx_audit_acteur (acteur_login),
            INDEX idx_audit_action (action)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()
    cur.close()
    print("Journal d'audit de sécurité OK.")


def add_siem(conn):
    """Supervision de sécurité à l'échelle de la solution (« SIEM applicatif »).

    Deux tables :
    - `alertes_securite` : alertes graduées produites par le moteur de
      corrélation à partir du journal `audit_securite`. Chaque alerte porte une
      `cle_idempotence` UNIQUE (règle + entité + tranche temporelle) qui évite de
      ré-émettre la même alerte à chaque passage du planificateur.
    - `siem_regles_config` : seuils et fenêtres paramétrables par règle, pour
      adapter la sensibilité au contexte d'exploitation sans redéploiement.

    Périmètre assumé : cette supervision couvre les événements de sécurité de la
    solution QuadriSIGB (authentification, comptes, habilitations, exports). Elle
    ne se substitue pas au SIEM central du système d'information de l'acheteur ;
    l'export JSON Lines du journal d'audit reste disponible pour l'alimenter."""
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS alertes_securite (
            id BIGINT AUTO_INCREMENT PRIMARY KEY,
            horodatage DATETIME DEFAULT NOW(),
            regle VARCHAR(60) NOT NULL,
            gravite ENUM('info','alerte','critique') NOT NULL DEFAULT 'alerte',
            titre VARCHAR(200) NOT NULL,
            resume VARCHAR(500),
            entite VARCHAR(255),
            details TEXT,
            statut ENUM('ouverte','prise_en_compte','ignoree','resolue')
                NOT NULL DEFAULT 'ouverte',
            pris_en_compte_par VARCHAR(100),
            pris_en_compte_le DATETIME NULL,
            notifiee TINYINT(1) NOT NULL DEFAULT 0,
            cle_idempotence VARCHAR(255) NOT NULL,
            UNIQUE KEY uq_alerte_idempotence (cle_idempotence),
            INDEX idx_alerte_horodatage (horodatage),
            INDEX idx_alerte_gravite (gravite),
            INDEX idx_alerte_statut (statut),
            INDEX idx_alerte_regle (regle)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS siem_regles_config (
            code VARCHAR(60) PRIMARY KEY,
            actif TINYINT(1) NOT NULL DEFAULT 1,
            seuil INT NOT NULL DEFAULT 5,
            fenetre_minutes INT NOT NULL DEFAULT 10,
            params JSON NULL,
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW()
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()
    # Seed idempotent des seuils par défaut à partir du catalogue de règles.
    try:
        from services import siem_service
        for code, r in siem_service.REGLES.items():
            import json as _json
            extra = _json.dumps(r.get("params") or {}, ensure_ascii=False)
            cur.execute(
                "INSERT IGNORE INTO siem_regles_config "
                "(code, actif, seuil, fenetre_minutes, params) VALUES (%s,%s,%s,%s,%s)",
                (code, 1, r["seuil"], r["fenetre_minutes"], extra),
            )
        conn.commit()
    except Exception as e:
        print(f"Seed des règles SIEM ignoré ({e})")
    cur.close()
    print("Supervision de sécurité (SIEM applicatif) OK.")


def add_verrouillage_compte(conn):
    """Verrouillage de compte après échecs d'authentification répétés.
    Ajoute un compteur d'échecs et une échéance de déverrouillage sur les
    comptes agents. Idempotent (colonnes ajoutées seulement si absentes)."""
    cur = conn.cursor()
    cur.execute("SELECT column_name FROM information_schema.columns "
                "WHERE table_schema=DATABASE() AND table_name='utilisateurs'")
    present = {r[0] for r in cur.fetchall()}
    if "echecs_login" not in present:
        cur.execute("ALTER TABLE utilisateurs ADD COLUMN echecs_login INT NOT NULL DEFAULT 0")
    if "verrou_jusqu_a" not in present:
        cur.execute("ALTER TABLE utilisateurs ADD COLUMN verrou_jusqu_a DATETIME NULL")
    conn.commit()
    cur.close()
    print("Verrouillage de compte OK.")


def add_verrou_cartes(conn):
    """Verrou du code du lecteur, à la charge de la carte, et essais par session TOTP. Idempotent.
    La colonne s'appelle lecteur_id : la fusion de lecteurs parcourt les colonnes usager_id, et
    rien ici ne mérite d'être transmis d'une fiche à l'autre."""
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS cartes_verrou (
            lecteur_id INT NOT NULL PRIMARY KEY,
            echecs INT NOT NULL DEFAULT 0,
            verrou_jusqu_a DATETIME NULL
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS mfa_totp_login (
            id INT AUTO_INCREMENT PRIMARY KEY,
            session_id VARCHAR(64) NOT NULL UNIQUE,
            user_id INT NOT NULL,
            expires_at DATETIME NOT NULL,
            created_at DATETIME DEFAULT NOW(),
            INDEX idx_session (session_id),
            INDEX idx_expires (expires_at)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    cur.execute("SELECT column_name FROM information_schema.columns "
                "WHERE table_schema=DATABASE() AND table_name='mfa_totp_login'")
    if "essais" not in {r[0] for r in cur.fetchall()}:
        cur.execute("ALTER TABLE mfa_totp_login ADD COLUMN essais INT NOT NULL DEFAULT 0")
    conn.commit()
    cur.close()
    print("Verrou des cartes et essais TOTP OK.")


def add_batch_jobs(conn):
    """Corrections en masse planifiées : exécution différée
    des actions scalaires sur un panier, à une date donnée, avec rapport."""
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS batch_jobs (
            id INT AUTO_INCREMENT PRIMARY KEY,
            panier_id INT NOT NULL,
            type_entite VARCHAR(20),
            action VARCHAR(50),
            params JSON,
            date_execution DATETIME,
            statut ENUM('en_attente','fait','erreur') DEFAULT 'en_attente',
            rapport JSON,
            user_id INT,
            created_at DATETIME DEFAULT NOW(),
            INDEX idx_due (statut, date_execution)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()
    cur.close()


def add_regroupement_oeuvres(conn):
    """Règles administrées du regroupement par œuvre + file de réindexation.

    Les règles étaient écrites dans le code ; elles sont désormais tenues dans
    les paramètres globaux, sous forme d'un objet JSON, et modifiables depuis
    l'écran « Regroupement par œuvre ». La file de réindexation reçoit les
    demandes de recalcul provoquées par une modification d'autorité ou par un
    changement de règles : elle porte une clé étrangère vers `autorites`, ce qui
    impose de l'installer après la création de ce fichier.
    """
    import json as _json
    from services.file_reindexation import DDL as DDL_FILE
    from services.work_key import REGLES_DEFAUT

    cur = conn.cursor()
    cur.execute(DDL_FILE)
    cur.execute(
        "INSERT IGNORE INTO parametres_globaux (cle, valeur, description) VALUES (%s,%s,%s)",
        ("regroupement_oeuvres", _json.dumps(REGLES_DEFAUT, ensure_ascii=False),
         "Règles de regroupement des éditions sous une même œuvre"))
    cur.execute(
        "INSERT IGNORE INTO parametres_globaux (cle, valeur, description) VALUES (%s,%s,%s)",
        ("url_publique", "",
         "Adresse publique du portail (racine des adresses des entités exposées)"))
    conn.commit()
    cur.close()
    print("Regroupement par œuvre (règles + file de réindexation) OK.")


def add_import_dedup_params(conn):
    """Dédoublonnage multi-critères + protection des champs locaux à l'import.
    `import_zones_protegees` = codes de zones conservés lors
    d'un remplacement (locales). Défaut : toutes les zones 9XX."""
    cur = conn.cursor()
    cur.execute("INSERT IGNORE INTO parametres_globaux (cle, valeur) VALUES ('import_zones_protegees', '9XX')")
    conn.commit()
    cur.close()


def add_acq_archivage_et_resa_anticipee(conn):
    """Archivage des commandes + réservation anticipée sur un titre encore en commande."""
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM information_schema.columns WHERE table_schema=DATABASE() "
                "AND table_name='acq_commandes' AND column_name='archivee'")
    if cur.fetchone()[0] == 0:
        cur.execute("ALTER TABLE acq_commandes ADD COLUMN archivee TINYINT(1) DEFAULT 0")
        cur.execute("ALTER TABLE acq_commandes ADD COLUMN archived_at DATETIME NULL")
        cur.execute("ALTER TABLE acq_commandes ADD INDEX idx_archivee (archivee)")
        conn.commit()
        print("Colonnes acq_commandes.archivee / archived_at ajoutées.")
    cur.execute("INSERT IGNORE INTO parametres_globaux (cle, valeur) VALUES ('reservation_anticipee_active', '0')")
    conn.commit()
    cur.close()


def add_ead_import_tables(conn):
    """Import EAD : instruments de recherche archivistiques
    (Tapir, etc.) importés pour indexation/recherche/affichage dans le portail
    patrimonial. Gardé côté public par le paramètre `ead_public_actif`."""
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS ead_fonds (
            id INT AUTO_INCREMENT PRIMARY KEY,
            eadid VARCHAR(120),
            titre VARCHAR(500) NOT NULL,
            repository VARCHAR(300),
            source VARCHAR(300),
            nb_composants INT DEFAULT 0,
            created_at DATETIME DEFAULT NOW()
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS ead_composants (
            id INT AUTO_INCREMENT PRIMARY KEY,
            fonds_id INT NOT NULL,
            parent_id INT DEFAULT NULL,
            niveau VARCHAR(40) DEFAULT 'composant',
            unitid VARCHAR(120),
            unittitle VARCHAR(500) NOT NULL,
            unitdate VARCHAR(120),
            physdesc VARCHAR(500),
            scopecontent TEXT,
            dao_href VARCHAR(500),
            position INT DEFAULT 0,
            FOREIGN KEY (fonds_id) REFERENCES ead_fonds(id) ON DELETE CASCADE,
            INDEX idx_fonds (fonds_id),
            INDEX idx_parent (parent_id),
            FULLTEXT idx_ft (unittitle, unitid, scopecontent)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    cur.execute(
        "INSERT IGNORE INTO parametres_globaux (cle, valeur) VALUES ('ead_public_actif', '0')"
    )
    conn.commit()
    cur.close()
    print("Tables ead_fonds / ead_composants OK.")


def add_usager_consent_columns(conn):
    """Ajoute accept_mail / accept_sms sur la table usagers."""
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM information_schema.columns WHERE table_schema=DATABASE() AND table_name='usagers' AND column_name='accept_mail'")
    if cur.fetchone()[0] == 0:
        cur.execute("ALTER TABLE usagers ADD COLUMN accept_mail TINYINT(1) DEFAULT 1 AFTER note")
        cur.execute("ALTER TABLE usagers ADD COLUMN accept_sms TINYINT(1) DEFAULT 1 AFTER accept_mail")
        conn.commit()
        print("Colonnes accept_mail/accept_sms ajoutees.")
    else:
        print("Colonnes consent deja presentes.")
    cur.close()


def add_types_doc_exemplaire_table(conn):
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS types_doc_exemplaire (
            id INT AUTO_INCREMENT PRIMARY KEY,
            code VARCHAR(50) NOT NULL UNIQUE,
            label VARCHAR(100) NOT NULL,
            icone VARCHAR(10) DEFAULT '',
            ordre INT DEFAULT 0,
            actif TINYINT(1) DEFAULT 1
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    # Seed defaults
    for i, (code, label) in enumerate([
        ('monographie','Monographie'), ('periodique','Periodique'), ('dvd','DVD / Video'),
        ('cd','CD audio'), ('livre_audio','Livre audio'), ('numerique','Numerique'),
        ('manuscrit','Manuscrit'), ('carte','Carte / Plan'), ('jeu','Jeu'),
        ('partition','Partition'), ('estampe','Estampe / Affiche'),
        ('microfilm','Microfilm / Microfiche'), ('objet','Objet'),
    ], 1):
        cur.execute("INSERT IGNORE INTO types_doc_exemplaire (code,label,ordre) VALUES (%s,%s,%s)", (code, label, i))
    conn.commit()
    cur.close()
    print("Table types_doc_exemplaire OK.")


def add_panier_pointage_columns(conn):
    cur = conn.cursor()
    cur.execute("SHOW COLUMNS FROM panier_items LIKE 'pointe'")
    if not cur.fetchone():
        cur.execute("ALTER TABLE panier_items ADD COLUMN pointe TINYINT(1) DEFAULT 0")
        cur.execute("ALTER TABLE panier_items ADD COLUMN pointe_at DATETIME NULL")
        conn.commit()
        print("Colonnes pointe/pointe_at ajoutees sur panier_items.")
    cur.close()


def add_menu_config_table(conn):
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS menu_config (
            id INT AUTO_INCREMENT PRIMARY KEY,
            item_key VARCHAR(100) NOT NULL UNIQUE,
            visible TINYINT(1) DEFAULT 1,
            is_custom TINYINT(1) DEFAULT 0,
            custom_label VARCHAR(100),
            custom_url VARCHAR(500),
            custom_icon VARCHAR(50),
            custom_target VARCHAR(20) DEFAULT '_blank',
            parent_group VARCHAR(50),
            position INT DEFAULT 0,
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW()
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()
    cur.close()
    print("Table menu_config OK.")


def add_modeles_export_table(conn):
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS modeles_export (
            id INT AUTO_INCREMENT PRIMARY KEY,
            user_id INT NOT NULL,
            nom VARCHAR(100) NOT NULL,
            entity_type VARCHAR(20) NOT NULL,
            fields JSON,
            format VARCHAR(20) DEFAULT 'csv',
            filters JSON,
            portee VARCHAR(10) DEFAULT 'perso',
            created_at DATETIME DEFAULT NOW(),
            FOREIGN KEY (user_id) REFERENCES utilisateurs(id) ON DELETE CASCADE,
            INDEX idx_user (user_id)
        )
    """)
    try:
        cur.execute("ALTER TABLE modeles_export ADD COLUMN portee VARCHAR(10) DEFAULT 'perso' AFTER filters")
    except Exception:
        pass
    conn.commit()
    cur.close()
    print("Table modeles_export OK.")


def add_thesaurus_tables(conn):
    """Tables pour les thesauri administrables (genres, public cible, etc.)."""
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS thesaurus (
            id INT AUTO_INCREMENT PRIMARY KEY,
            nom VARCHAR(100) NOT NULL,
            description VARCHAR(255) DEFAULT '',
            actif TINYINT(1) DEFAULT 1,
            created_at DATETIME DEFAULT NOW()
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS thesaurus_termes (
            id INT AUTO_INCREMENT PRIMARY KEY,
            thesaurus_id INT NOT NULL,
            parent_id INT NULL,
            niveau TINYINT NOT NULL DEFAULT 1,
            libelle VARCHAR(200) NOT NULL,
            code VARCHAR(50) DEFAULT '',
            note VARCHAR(500) DEFAULT '',
            position INT DEFAULT 0,
            FOREIGN KEY (thesaurus_id) REFERENCES thesaurus(id) ON DELETE CASCADE,
            FOREIGN KEY (parent_id) REFERENCES thesaurus_termes(id) ON DELETE CASCADE,
            INDEX idx_thesaurus (thesaurus_id),
            INDEX idx_parent (parent_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS exemplaire_thesaurus (
            id INT AUTO_INCREMENT PRIMARY KEY,
            exemplaire_id INT NOT NULL,
            terme_id INT NOT NULL,
            FOREIGN KEY (exemplaire_id) REFERENCES exemplaires(id) ON DELETE CASCADE,
            FOREIGN KEY (terme_id) REFERENCES thesaurus_termes(id) ON DELETE CASCADE,
            UNIQUE KEY uq_ex_terme (exemplaire_id, terme_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    conn.commit()

    # Seed : 2 thesauri par défaut
    cur.execute("SELECT COUNT(*) FROM thesaurus")
    if cur.fetchone()[0] == 0:
        cur.execute("INSERT INTO thesaurus (nom, description) VALUES ('Genres', 'Classification par genre littéraire ou documentaire')")
        cur.execute("INSERT INTO thesaurus (nom, description) VALUES ('Public cible', 'Tranche d''âge ou public visé')")
        conn.commit()
        print("Thesauri par défaut créés (Genres, Public cible).")

    # Migration poldoc : ajouter colonne terme_thesaurus_id si absente
    cur.execute("SHOW COLUMNS FROM poldoc_enveloppes LIKE 'terme_thesaurus_id'")
    if not cur.fetchone():
        cur.execute("ALTER TABLE poldoc_enveloppes ADD COLUMN terme_thesaurus_id INT DEFAULT NULL")
        conn.commit()
        print("Colonne terme_thesaurus_id ajoutée à poldoc_enveloppes.")

    cur.close()
    print("Tables thesaurus OK.")


def add_exemplaire_flottant(conn):
    """Ajoute la colonne flottant aux exemplaires (fonds flottants)."""
    cur = conn.cursor()
    cur.execute("SHOW COLUMNS FROM exemplaires LIKE 'flottant'")
    if not cur.fetchone():
        cur.execute("ALTER TABLE exemplaires ADD COLUMN flottant TINYINT(1) DEFAULT 0 AFTER pret_possible")
        conn.commit()
        print("exemplaires.flottant ajouté.")
    cur.close()


def add_usager_listes_tables(conn):
    """Tables pour les listes de lecture des usagers."""
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS usager_listes (
            id INT AUTO_INCREMENT PRIMARY KEY,
            usager_id INT NOT NULL,
            nom VARCHAR(100) NOT NULL,
            created_at DATETIME DEFAULT NOW(),
            FOREIGN KEY (usager_id) REFERENCES usagers(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS usager_liste_items (
            id INT AUTO_INCREMENT PRIMARY KEY,
            liste_id INT NOT NULL,
            notice_id INT NOT NULL,
            added_at DATETIME DEFAULT NOW(),
            FOREIGN KEY (liste_id) REFERENCES usager_listes(id) ON DELETE CASCADE,
            FOREIGN KEY (notice_id) REFERENCES notices(id) ON DELETE CASCADE,
            UNIQUE KEY uq_liste_notice (liste_id, notice_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()
    cur.close()
    print("Tables usager_listes OK.")


def add_usager_avis_table(conn):
    """Table pour les avis et commentaires des usagers."""
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS usager_avis (
            id INT AUTO_INCREMENT PRIMARY KEY,
            notice_id INT NOT NULL,
            usager_id INT NOT NULL,
            note TINYINT,
            commentaire TEXT,
            statut ENUM('en_attente', 'approuve', 'rejete') DEFAULT 'en_attente',
            created_at DATETIME DEFAULT NOW(),
            FOREIGN KEY (notice_id) REFERENCES notices(id) ON DELETE CASCADE,
            FOREIGN KEY (usager_id) REFERENCES usagers(id) ON DELETE CASCADE,
            UNIQUE KEY uq_avis (notice_id, usager_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()
    cur.close()
    print("Table usager_avis OK.")


def add_usager_alertes_table(conn):
    """Table pour les alertes DSI des usagers."""
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS usager_alertes (
            id INT AUTO_INCREMENT PRIMARY KEY,
            usager_id INT NOT NULL,
            type ENUM('sujet', 'auteur', 'type_doc') NOT NULL,
            valeur VARCHAR(200) NOT NULL,
            actif TINYINT(1) DEFAULT 1,
            dernier_envoi DATE,
            created_at DATETIME DEFAULT NOW(),
            FOREIGN KEY (usager_id) REFERENCES usagers(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()
    cur.close()
    print("Table usager_alertes OK.")


def add_circulation_log_table(conn):
    """Table journal de circulation (append-only) + colonne site_retour_id sur prets."""
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS usager_suggestions (
            id INT AUTO_INCREMENT PRIMARY KEY,
            usager_id INT NOT NULL,
            notice_id INT NOT NULL,
            serie_titre VARCHAR(500),
            lu TINYINT(1) DEFAULT 0,
            created_at DATETIME DEFAULT NOW(),
            FOREIGN KEY (usager_id) REFERENCES usagers(id) ON DELETE CASCADE,
            FOREIGN KEY (notice_id) REFERENCES notices(id) ON DELETE CASCADE,
            UNIQUE KEY uq_usager_notice (usager_id, notice_id),
            INDEX idx_usager_sugg (usager_id),
            INDEX idx_created_sugg (created_at)
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS circulation_log (
            id INT AUTO_INCREMENT PRIMARY KEY,
            exemplaire_id INT NOT NULL,
            notice_id INT,
            code_barres VARCHAR(50),
            type_event ENUM('pret','retour','prolongation','transit_depart','transit_reception','perte','desherbage') NOT NULL,
            usager_id INT,
            usager_nom VARCHAR(200),
            site_id INT,
            site_nom VARCHAR(150),
            details TEXT,
            anonymise TINYINT(1) DEFAULT 0,
            created_at DATETIME DEFAULT NOW(),
            INDEX idx_exemplaire (exemplaire_id),
            INDEX idx_usager (usager_id),
            INDEX idx_created (created_at),
            INDEX idx_type (type_event)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()

    # Ajouter site_retour_id à prets si absent
    cur.execute("SHOW COLUMNS FROM prets LIKE 'site_retour_id'")
    if not cur.fetchone():
        cur.execute("ALTER TABLE prets ADD COLUMN site_retour_id INT NULL AFTER site_pret_id")
        conn.commit()

    cur.close()
    print("Table circulation_log + site_retour_id OK.")


def add_exemplaire_localisation_hist_table(conn):
    """Historique des réaffectations de localisation des exemplaires (fonds tournants,
    bibliothèques éphémères). Chaque changement de site/localisation/section est tracé,
    avec le panier d'origine comme identifiant de lot pour permettre la restauration."""
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS exemplaire_localisation_hist (
            id INT AUTO_INCREMENT PRIMARY KEY,
            exemplaire_id INT NOT NULL,
            ancien_site_id INT NULL,
            ancienne_localisation VARCHAR(150) NULL,
            ancienne_section VARCHAR(150) NULL,
            nouveau_site_id INT NULL,
            nouvelle_localisation VARCHAR(150) NULL,
            nouvelle_section VARCHAR(150) NULL,
            origine ENUM('panier','unitaire','flottant','temporaire') NOT NULL DEFAULT 'panier',
            panier_id INT NULL,
            agent_id INT NULL,
            motif VARCHAR(255) NULL,
            created_at DATETIME DEFAULT NOW(),
            INDEX idx_exemplaire (exemplaire_id),
            INDEX idx_panier (panier_id),
            INDEX idx_created (created_at),
            FOREIGN KEY (exemplaire_id) REFERENCES exemplaires(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()
    cur.close()
    print("Table exemplaire_localisation_hist OK.")


def add_localisations_hier_table(conn):
    """Localisations hiérarchiques (arborescence récursive, profondeur illimitée).
    `path` = chemin matérialisé (ex. '/12/45/'), pour filtrer un sous-arbre par préfixe.
    L'exemplaire pointe vers le nœud feuille (localisation_id) ; section/localisation
    (chaînes) restent maintenues en dénormalisé pour rétrocompatibilité."""
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS localisations_hier (
            id INT AUTO_INCREMENT PRIMARY KEY,
            site_id INT NOT NULL,
            parent_id INT NULL,
            code VARCHAR(50) DEFAULT '',
            libelle VARCHAR(200) NOT NULL,
            position INT DEFAULT 0,
            profondeur TINYINT NOT NULL DEFAULT 1,
            path VARCHAR(255) NOT NULL DEFAULT '',
            actif TINYINT(1) DEFAULT 1,
            FOREIGN KEY (site_id) REFERENCES sites(id) ON DELETE CASCADE,
            FOREIGN KEY (parent_id) REFERENCES localisations_hier(id) ON DELETE CASCADE,
            INDEX idx_site (site_id),
            INDEX idx_parent (parent_id),
            INDEX idx_path (path)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    # Rattachement de l'exemplaire au nœud feuille + chemin dénormalisé
    for col, ddl in [
        ("localisation_id", "ADD COLUMN localisation_id INT NULL AFTER localisation"),
        ("localisation_path", "ADD COLUMN localisation_path VARCHAR(255) NULL AFTER localisation_id"),
    ]:
        try:
            cur.execute(f"ALTER TABLE exemplaires {ddl}")
        except Exception:
            pass
    conn.commit()
    cur.close()
    print("Table localisations_hier (+ colonnes exemplaire) OK.")


def migrate_flat_localisations(conn):
    """Bascule unique des localisations plates (section, localisation) vers l'arbre.
    Idempotent : ne s'exécute que si l'arbre est vide. Crée pour chaque site les nœuds
    section (racine) puis localisation (enfant), et rattache les exemplaires au feuille."""
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT COUNT(*) AS n FROM localisations_hier")
    if cur.fetchone()["n"] > 0:
        cur.close()
        return  # déjà migré
    # Paires distinctes (site, section, localisation) issues des exemplaires + du référentiel
    cur.execute("""
        SELECT DISTINCT site_id, section, localisation FROM exemplaires
        WHERE site_id IS NOT NULL AND section IS NOT NULL AND section <> ''
          AND localisation IS NOT NULL AND localisation <> ''
        UNION
        SELECT site_id, section, localisation FROM refs_localisation
    """)
    paires = cur.fetchall()
    section_node = {}   # (site_id, section) -> id
    leaf_node = {}      # (site_id, section, localisation) -> id
    w = conn.cursor()
    created = 0
    for p in paires:
        sid, sec, loc = p["site_id"], p["section"], p["localisation"]
        if sid is None or not sec or not loc:
            continue
        # nœud section (racine sous le site)
        if (sid, sec) not in section_node:
            w.execute("INSERT INTO localisations_hier (site_id, parent_id, libelle, profondeur) VALUES (%s,NULL,%s,1)", (sid, sec))
            nid = w.lastrowid
            w.execute("UPDATE localisations_hier SET path=%s WHERE id=%s", (f"/{nid}/", nid))
            section_node[(sid, sec)] = nid
            created += 1
        sec_id = section_node[(sid, sec)]
        # nœud localisation (enfant)
        if (sid, sec, loc) not in leaf_node:
            w.execute("INSERT INTO localisations_hier (site_id, parent_id, libelle, profondeur) VALUES (%s,%s,%s,2)", (sid, sec_id, loc))
            lid = w.lastrowid
            w.execute("UPDATE localisations_hier SET path=%s WHERE id=%s", (f"/{sec_id}/{lid}/", lid))
            leaf_node[(sid, sec, loc)] = lid
            created += 1
    conn.commit()
    # Rattachement des exemplaires au nœud feuille + chemin dénormalisé
    rattaches = 0
    for (sid, sec, loc), lid in leaf_node.items():
        w.execute(
            "UPDATE exemplaires SET localisation_id=%s, localisation_path=%s "
            "WHERE site_id=%s AND section=%s AND localisation=%s AND localisation_id IS NULL",
            (lid, f"/{section_node[(sid, sec)]}/{lid}/", sid, sec, loc),
        )
        rattaches += w.rowcount
    conn.commit()
    w.close()
    cur.close()
    if created:
        print(f"Migration localisations plates → arbre : {created} nœud(s), {rattaches} exemplaire(s) rattaché(s).")


def add_portefeuille_mouvements_table(conn):
    """Table des mouvements du porte-monnaie usager + paramètre global."""
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS portefeuille_mouvements (
            id INT AUTO_INCREMENT PRIMARY KEY,
            usager_id INT NOT NULL,
            type ENUM('credit','debit') NOT NULL,
            montant DECIMAL(8,2) NOT NULL,
            motif VARCHAR(255) NOT NULL,
            reference_id INT NULL,
            agent_login VARCHAR(50),
            created_at DATETIME DEFAULT NOW(),
            FOREIGN KEY (usager_id) REFERENCES usagers(id) ON DELETE CASCADE,
            INDEX idx_usager (usager_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    cur.execute(
        "INSERT IGNORE INTO parametres_globaux (cle, valeur, description) VALUES (%s, %s, %s)",
        ('portefeuille_actif', '0', "Activer le porte-monnaie usager (0/1)")
    )
    conn.commit()
    cur.close()
    print("Table portefeuille_mouvements + paramètre OK.")


def add_kiosk_tables(conn):
    """Tables QuadriKiosk — gestion des postes internet publics (EPN)."""
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS kiosk_postes (
            id INT AUTO_INCREMENT PRIMARY KEY,
            nom VARCHAR(100) NOT NULL,
            adresse_ip VARCHAR(45),
            adresse_mac VARCHAR(17),
            site_id INT,
            emplacement VARCHAR(100),
            statut ENUM('libre','occupe','reserve','hors_service') DEFAULT 'libre',
            profil_filtrage ENUM('adulte','enfant','catalogue','aucun') DEFAULT 'adulte',
            actif TINYINT(1) DEFAULT 1,
            derniere_activite DATETIME,
            created_at DATETIME DEFAULT NOW(),
            FOREIGN KEY (site_id) REFERENCES sites(id) ON DELETE SET NULL,
            INDEX idx_site (site_id),
            UNIQUE KEY uq_mac (adresse_mac)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS kiosk_sessions (
            id INT AUTO_INCREMENT PRIMARY KEY,
            poste_id INT NOT NULL,
            usager_id INT NOT NULL,
            debut DATETIME NOT NULL DEFAULT NOW(),
            fin_prevue DATETIME NOT NULL,
            fin_effective DATETIME,
            statut ENUM('en_cours','terminee','expiree','annulee') DEFAULT 'en_cours',
            minutes_utilisees INT DEFAULT 0,
            created_at DATETIME DEFAULT NOW(),
            FOREIGN KEY (poste_id) REFERENCES kiosk_postes(id) ON DELETE CASCADE,
            FOREIGN KEY (usager_id) REFERENCES usagers(id) ON DELETE CASCADE,
            INDEX idx_poste (poste_id),
            INDEX idx_usager (usager_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS kiosk_reservations (
            id INT AUTO_INCREMENT PRIMARY KEY,
            poste_id INT,
            usager_id INT NOT NULL,
            site_id INT NOT NULL,
            date_resa DATE NOT NULL,
            heure_debut TIME NOT NULL,
            heure_fin TIME NOT NULL,
            statut ENUM('confirmee','annulee','utilisee','expiree') DEFAULT 'confirmee',
            created_at DATETIME DEFAULT NOW(),
            FOREIGN KEY (poste_id) REFERENCES kiosk_postes(id) ON DELETE SET NULL,
            FOREIGN KEY (usager_id) REFERENCES usagers(id) ON DELETE CASCADE,
            FOREIGN KEY (site_id) REFERENCES sites(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    # Colonnes quota internet sur types_abonnement
    cur.execute("SHOW COLUMNS FROM types_abonnement LIKE 'minutes_internet_jour'")
    if not cur.fetchone():
        cur.execute("ALTER TABLE types_abonnement ADD COLUMN minutes_internet_jour INT DEFAULT 60")
        cur.execute("ALTER TABLE types_abonnement ADD COLUMN minutes_internet_semaine INT DEFAULT 300")
        print("Colonnes minutes_internet ajoutées sur types_abonnement.")

    # Le profil d'un poste renvoie au référentiel kiosk_profils : la colonne passe en
    # texte, ce qui conserve les valeurs portées par la base, quelles qu'elles soient.
    cur.execute("SELECT DATA_TYPE FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() "
                "AND TABLE_NAME='kiosk_postes' AND COLUMN_NAME='profil_filtrage'")
    col = cur.fetchone()
    if col and col[0].lower() == 'enum':
        cur.execute("ALTER TABLE kiosk_postes MODIFY profil_filtrage VARCHAR(40) DEFAULT 'adulte'")
        print("kiosk_postes.profil_filtrage passe en texte.")

    # Paramètre global kiosk_actif
    cur.execute(
        "INSERT IGNORE INTO parametres_globaux (cle, valeur, description) VALUES (%s, %s, %s)",
        ('kiosk_actif', '0', "Activer le module Postes Internet / EPN (0/1)")
    )

    # Table logs kiosk (traçabilité légale — décret 2006-358, rétention 1 an)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS kiosk_logs (
            id INT AUTO_INCREMENT PRIMARY KEY,
            usager_id INT,
            poste_id INT,
            session_id INT,
            type_evenement ENUM('connexion','deconnexion','echec_auth','expiration','prolongation') NOT NULL,
            adresse_ip VARCHAR(45),
            numero_carte VARCHAR(50),
            details JSON,
            created_at DATETIME DEFAULT NOW(),
            FOREIGN KEY (usager_id) REFERENCES usagers(id) ON DELETE SET NULL,
            FOREIGN KEY (poste_id) REFERENCES kiosk_postes(id) ON DELETE SET NULL,
            FOREIGN KEY (session_id) REFERENCES kiosk_sessions(id) ON DELETE SET NULL,
            INDEX idx_usager (usager_id),
            INDEX idx_date (created_at),
            INDEX idx_type (type_evenement)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    conn.commit()
    cur.close()
    add_kiosk_epn_tables(conn)
    print("Tables kiosk + kiosk_logs + paramètre kiosk_actif OK.")


def add_kiosk_epn_tables(conn):
    """Espace public numérique : profils, droits, jeton de session, réservations du lecteur, impression."""
    from services.kiosk_service import PROFILS_INITIAUX, REGLAGES
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS kiosk_profils (
            id INT AUTO_INCREMENT PRIMARY KEY,
            code VARCHAR(40) NOT NULL UNIQUE,
            libelle VARCHAR(100) NOT NULL,
            age_min INT NULL,
            age_max INT NULL,
            severite INT NOT NULL DEFAULT 10,
            categories_bloquees TEXT,
            acces TINYINT(1) NOT NULL DEFAULT 1,
            duree_max_minutes INT NULL,
            pour_usager TINYINT(1) NOT NULL DEFAULT 1,
            pour_poste TINYINT(1) NOT NULL DEFAULT 1,
            sans_identification TINYINT(1) NOT NULL DEFAULT 0,
            actif TINYINT(1) NOT NULL DEFAULT 1,
            ordre INT NOT NULL DEFAULT 0
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    cur.execute("SELECT COUNT(*) FROM kiosk_profils")
    if cur.fetchone()[0] == 0:
        cur.executemany("""
            INSERT IGNORE INTO kiosk_profils (code, libelle, age_min, age_max, severite, categories_bloquees,
                                              pour_usager, pour_poste, sans_identification, ordre)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        """, PROFILS_INITIAUX)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS kiosk_usager_reglages (
            usager_id INT PRIMARY KEY,
            profil_code VARCHAR(40) NULL,
            solde_credits INT NOT NULL DEFAULT 0,
            dotation_periode CHAR(7) NULL,
            FOREIGN KEY (usager_id) REFERENCES usagers(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS kiosk_impressions (
            id INT AUTO_INCREMENT PRIMARY KEY,
            usager_id INT NOT NULL,
            poste_id INT NULL,
            origine VARCHAR(20) NOT NULL DEFAULT 'portail',
            nom_fichier VARCHAR(200) NOT NULL,
            type_mime VARCHAR(40) NOT NULL,
            taille INT NOT NULL DEFAULT 0,
            contenu MEDIUMBLOB NULL,
            pages INT NOT NULL DEFAULT 1,
            copies INT NOT NULL DEFAULT 1,
            couleur TINYINT(1) NOT NULL DEFAULT 0,
            recto_verso TINYINT(1) NOT NULL DEFAULT 0,
            credits INT NOT NULL DEFAULT 0,
            statut VARCHAR(20) NOT NULL DEFAULT 'en_attente',
            file_cups VARCHAR(255) NULL,
            job_cups_id INT NULL,
            erreur VARCHAR(500) NULL,
            created_at DATETIME NOT NULL,
            envoye_at DATETIME NULL,
            termine_at DATETIME NULL,
            FOREIGN KEY (usager_id) REFERENCES usagers(id) ON DELETE CASCADE,
            FOREIGN KEY (poste_id) REFERENCES kiosk_postes(id) ON DELETE SET NULL,
            INDEX idx_usager (usager_id),
            INDEX idx_statut (statut)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS kiosk_credits_mouvements (
            id INT AUTO_INCREMENT PRIMARY KEY,
            usager_id INT NOT NULL,
            delta INT NOT NULL,
            motif VARCHAR(30) NOT NULL,
            travail_id INT NULL,
            agent VARCHAR(100) NULL,
            commentaire VARCHAR(255) NULL,
            created_at DATETIME NOT NULL DEFAULT NOW(),
            FOREIGN KEY (usager_id) REFERENCES usagers(id) ON DELETE CASCADE,
            INDEX idx_usager (usager_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    colonnes = {
        "kiosk_postes": {
            "mode_acces": "VARCHAR(20) NOT NULL DEFAULT 'mixte'",
            "secret_hash": "CHAR(64) NULL",
            "secret_cree_le": "DATETIME NULL",
            "enrolement_hash": "CHAR(64) NULL",
            "enrolement_expire": "DATETIME NULL",
        },
        "kiosk_sessions": {
            "jeton_hash": "CHAR(64) NULL",
            "code_hash": "CHAR(64) NULL",
            "code_expire": "DATETIME NULL",
            "code_essais": "INT NOT NULL DEFAULT 0",
            "profil_code": "VARCHAR(40) NULL",
            "reservation_id": "INT NULL",
            "origine": "VARCHAR(20) NULL",
            "minutes_prolongees": "INT NOT NULL DEFAULT 0",
        },
        "kiosk_reservations": {
            "origine": "VARCHAR(20) NOT NULL DEFAULT 'agent'",
            "session_id": "INT NULL",
        },
        "types_abonnement": {
            "kiosk_acces": "TINYINT(1) NOT NULL DEFAULT 1",
            "kiosk_duree_max": "INT NULL",
            "kiosk_profil_defaut": "VARCHAR(40) NULL",
            "kiosk_credits_mensuels": "INT NULL",
        },
    }
    for table, ajouts in colonnes.items():
        for nom, definition in ajouts.items():
            cur.execute("SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() "
                        "AND TABLE_NAME=%s AND COLUMN_NAME=%s", (table, nom))
            if cur.fetchone()[0] == 0:
                cur.execute(f"ALTER TABLE {table} ADD COLUMN {nom} {definition}")
    cur.execute("SELECT COUNT(*) FROM information_schema.STATISTICS WHERE TABLE_SCHEMA=DATABASE() "
                "AND TABLE_NAME='kiosk_sessions' AND INDEX_NAME='idx_jeton'")
    if cur.fetchone()[0] == 0:
        cur.execute("ALTER TABLE kiosk_sessions ADD INDEX idx_jeton (jeton_hash)")

    for cle, (defaut, description) in REGLAGES.items():
        cur.execute("INSERT IGNORE INTO parametres_globaux (cle, valeur, description) VALUES (%s,%s,%s)",
                    (cle, str(defaut), description))
    conn.commit()
    cur.close()


def add_image_contrats_tables(conn):
    """Table contrats/licences sur les images numérisées + paramètres filigrane."""
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS image_contrats (
            id INT AUTO_INCREMENT PRIMARY KEY,
            notice_image_id INT NOT NULL,
            type_contrat ENUM(
                'domaine_public',
                'creative_commons',
                'licence_ouverte',
                'droit_auteur',
                'licence_commerciale',
                'usage_interne',
                'autre'
            ) NOT NULL DEFAULT 'droit_auteur',
            licence_code VARCHAR(50) COMMENT 'Ex: CC-BY-4.0, CC-BY-SA-4.0, LO-2.0, etc.',
            titulaire VARCHAR(255) COMMENT 'Titulaire des droits',
            date_debut DATE,
            date_fin DATE COMMENT 'NULL = illimité',
            conditions TEXT COMMENT 'Conditions particulières, texte libre',
            filigrane_requis TINYINT(1) DEFAULT 0 COMMENT '1 = appliquer un filigrane sur les images servies',
            filigrane_texte VARCHAR(255) COMMENT 'Texte filigrane spécifique (sinon texte global)',
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW(),
            FOREIGN KEY (notice_image_id) REFERENCES notice_images(id) ON DELETE CASCADE,
            INDEX idx_image (notice_image_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    # Paramètres globaux filigrane
    for cle, val, desc in [
        ('filigrane_actif', '0', "Activer le filigrane automatique sur les images numérisées (0/1)"),
        ('filigrane_texte', '', "Texte du filigrane par défaut (ex: © Bibliothèque municipale)"),
        ('filigrane_opacite', '40', "Opacité du filigrane en % (0-100)"),
        ('filigrane_position', 'centre', "Position du filigrane : centre, bas_droite, bas_gauche, diagonale"),
        ('filigrane_taille', '36', "Taille de la police du filigrane en px"),
    ]:
        cur.execute(
            "INSERT IGNORE INTO parametres_globaux (cle, valeur, description) VALUES (%s, %s, %s)",
            (cle, val, desc)
        )

    conn.commit()
    cur.close()
    print("Table image_contrats + paramètres filigrane OK.")


def add_statut_desherbee(conn):
    """Renomme la valeur de statut exemplaire 'desincorporee' en 'desherbee'
    (terme métier correct). Migration des bases existantes."""
    cur = conn.cursor()
    cur.execute("SHOW COLUMNS FROM exemplaires LIKE 'statut'")
    row = cur.fetchone()
    if row and "desincorporee" in str(row[1]):
        # On ajoute à ce que porte la base, et seule la valeur remplacée disparaît.
        from services.schema_communication import _enum_union
        _enum_union(cur, 'exemplaires', 'statut', ['desherbee'])
        cur.execute("UPDATE exemplaires SET statut='desherbee' WHERE statut='desincorporee'")
        cur.execute("SELECT COLUMN_TYPE FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() "
                    "AND TABLE_NAME='exemplaires' AND COLUMN_NAME='statut'")
        valeurs = [v for v in re.findall(r"'([^']*)'", cur.fetchone()[0]) if v != 'desincorporee']
        liste = ",".join(f"'{v}'" for v in valeurs)
        cur.execute(f"ALTER TABLE exemplaires MODIFY statut ENUM({liste}) DEFAULT 'disponible'")
        conn.commit()
        print("statut exemplaire desincorporee -> desherbee migré.")
    cur.close()


def add_type_doc_natures(conn):
    """Étend l'ENUM notices.type_doc aux natures UNIMARC (reprise Sierra fidèle :
    leader pos. 6/7 → texte_imprime, musique, video, document_sonore, etc.)."""
    cur = conn.cursor()
    cur.execute("SHOW COLUMNS FROM notices LIKE 'type_doc'")
    row = cur.fetchone()
    if row and "texte_imprime" not in str(row[1]):
        from services.schema_communication import _enum_union
        _enum_union(cur, 'notices', 'type_doc', [
            'monographie', 'periodique', 'dvd', 'numerique', 'manuscrit', 'carte', 'texte_imprime',
            'musique_notee', 'video', 'document_sonore', 'musique', 'ressource_electronique',
            'multimedia', 'objet'])
        conn.commit()
        print("notices.type_doc étendu (natures UNIMARC).")
    cur.close()


def add_exemplaire_reservable(conn):
    """Ajoute le champ reservable sur exemplaires (séparation statut opérationnel / politique de prêt)."""
    cur = conn.cursor()

    def _has_table(t):
        cur.execute("SHOW TABLES LIKE %s", (t,))
        return cur.fetchone() is not None

    # Sur base neuve, certaines tables ne sont pas encore créées au moment de cet
    # appel : on saute (la colonne reservable figure dans leur CREATE TABLE).
    for table in ("exemplaires", "exemplaire_templates", "regles_circulation"):
        if not _has_table(table):
            continue
        cur.execute(f"SHOW COLUMNS FROM {table} LIKE 'reservable'")
        if not cur.fetchone():
            cur.execute(f"ALTER TABLE {table} ADD COLUMN reservable TINYINT(1) DEFAULT 1 AFTER pret_possible")
            conn.commit()
            print(f"{table}.reservable ajouté.")
    cur.close()


def add_frequentation_table(conn):
    """Table de saisie manuelle des entrées quotidiennes (fréquentation physique par site)."""
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS entrees_quotidiennes (
            site_id INT NOT NULL,
            date DATE NOT NULL,
            nb INT NOT NULL,
            saisie_par INT DEFAULT NULL,
            saisie_le DATETIME DEFAULT NOW() ON UPDATE NOW(),
            notes TEXT DEFAULT NULL,
            PRIMARY KEY (site_id, date),
            INDEX idx_date (date),
            FOREIGN KEY (site_id) REFERENCES sites(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()
    cur.close()
    print("Table entrees_quotidiennes OK.")


def add_desherbage_tables(conn):
    """Tables pour le module désherbage intelligent."""
    cur = conn.cursor()

    # Champ état physique sur exemplaires (5=neuf, 4=bon, 3=usé, 2=abîmé, 1=impropre)
    cur.execute("SHOW COLUMNS FROM exemplaires LIKE 'etat_physique'")
    if not cur.fetchone():
        cur.execute("ALTER TABLE exemplaires ADD COLUMN etat_physique TINYINT DEFAULT 4 AFTER reservable")
        conn.commit()
        print("exemplaires.etat_physique ajouté.")

    # Table scores de désherbage (pré-calculés par cron)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS desherbage_scores (
            exemplaire_id INT PRIMARY KEY,
            notice_id INT NOT NULL,
            score INT NOT NULL DEFAULT 0,
            detail JSON COMMENT 'Détail des sous-scores par critère',
            dernier_pret DATE DEFAULT NULL,
            nb_prets INT DEFAULT 0,
            nb_exemplaires_reseau INT DEFAULT 1,
            dernier_exemplaire TINYINT(1) DEFAULT 0,
            fait_partie_serie TINYINT(1) DEFAULT 0,
            reservations_actives INT DEFAULT 0,
            calculated_at DATETIME DEFAULT NOW(),
            FOREIGN KEY (exemplaire_id) REFERENCES exemplaires(id) ON DELETE CASCADE,
            INDEX idx_score (score DESC),
            INDEX idx_notice (notice_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    # Colonne proba_reemprunt : P(au moins 1 emprunt dans 12 mois) produite par
    # le classifieur RandomForest de services.desherbage_predictor (scoring probabiliste).
    # NULL = pas encore calculé pour cet exemplaire.
    cur.execute("SHOW COLUMNS FROM desherbage_scores LIKE 'proba_reemprunt'")
    if not cur.fetchone():
        cur.execute("ALTER TABLE desherbage_scores ADD COLUMN proba_reemprunt FLOAT DEFAULT NULL")
        conn.commit()
        print("desherbage_scores.proba_reemprunt ajouté.")

    # Table profil de pondération
    cur.execute("""
        CREATE TABLE IF NOT EXISTS desherbage_profil (
            id INT AUTO_INCREMENT PRIMARY KEY,
            nom VARCHAR(100) NOT NULL DEFAULT 'Défaut',
            poids_age INT DEFAULT 20,
            poids_nb_prets INT DEFAULT 25,
            poids_dernier_pret INT DEFAULT 25,
            poids_etat_physique INT DEFAULT 15,
            poids_doublons INT DEFAULT 10,
            poids_date_publication INT DEFAULT 5,
            seuil_alerte INT DEFAULT 60 COMMENT 'Score >= seuil = candidat au désherbage',
            exclure_sections TEXT DEFAULT NULL COMMENT 'Sections exclues (CSV)',
            exclure_types_doc TEXT DEFAULT NULL COMMENT 'Types de doc exclus (CSV)',
            actif TINYINT(1) DEFAULT 1,
            created_at DATETIME DEFAULT NOW()
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    # Profil par défaut
    cur.execute("SELECT COUNT(*) FROM desherbage_profil")
    if cur.fetchone()[0] == 0:
        cur.execute("""
            INSERT INTO desherbage_profil (nom, poids_age, poids_nb_prets, poids_dernier_pret,
                poids_etat_physique, poids_doublons, poids_date_publication, seuil_alerte)
            VALUES ('Défaut', 20, 25, 25, 15, 10, 5, 60)
        """)

    # user_id sur profil (profil par utilisateur)
    cur.execute("SHOW COLUMNS FROM desherbage_profil LIKE 'user_id'")
    if not cur.fetchone():
        cur.execute("ALTER TABLE desherbage_profil ADD COLUMN user_id INT DEFAULT NULL AFTER id")
        cur.execute("ALTER TABLE desherbage_profil ADD INDEX idx_user (user_id)")
        conn.commit()
        print("desherbage_profil.user_id ajouté.")

    conn.commit()
    cur.close()
    print("Tables désherbage OK.")


def add_recherches_enregistrees_table(conn):
    """Table pour les recherches enregistrées (désherbage, catalogue, exemplaires)."""
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS recherches_enregistrees (
            id INT AUTO_INCREMENT PRIMARY KEY,
            user_id INT NOT NULL,
            module VARCHAR(50) NOT NULL COMMENT 'desherbage, catalogue, exemplaires',
            nom VARCHAR(150) NOT NULL,
            filtres JSON NOT NULL COMMENT 'Filtres sérialisés',
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW(),
            INDEX idx_user_module (user_id, module),
            FOREIGN KEY (user_id) REFERENCES utilisateurs(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()
    cur.close()
    print("Table recherches_enregistrees OK.")


def add_reseaux_table(conn):
    """Table reseaux — niveau hiérarchique au-dessus des bibliothèques."""
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS reseaux (
            id INT AUTO_INCREMENT PRIMARY KEY,
            code VARCHAR(20) NOT NULL UNIQUE,
            nom VARCHAR(200) NOT NULL,
            description TEXT DEFAULT NULL,
            logo_url VARCHAR(500) DEFAULT NULL,
            actif TINYINT(1) DEFAULT 1,
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW()
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    # Champ reseau_id sur sites
    cur.execute("SHOW COLUMNS FROM sites LIKE 'reseau_id'")
    if not cur.fetchone():
        cur.execute("ALTER TABLE sites ADD COLUMN reseau_id INT DEFAULT NULL AFTER id")
        cur.execute("ALTER TABLE sites ADD INDEX idx_reseau (reseau_id)")
        conn.commit()
        print("sites.reseau_id ajouté.")

    # Réseau par défaut à partir du paramètre nom_reseau existant
    cur.execute("SELECT COUNT(*) FROM reseaux")
    if cur.fetchone()[0] == 0:
        cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='nom_reseau'")
        row = cur.fetchone()
        nom = row[0] if row else 'Mon réseau'
        cur.execute("INSERT INTO reseaux (code, nom) VALUES ('PRINCIPAL', %s)", (nom,))
        reseau_id = cur.lastrowid
        # Rattacher tous les sites existants
        cur.execute("UPDATE sites SET reseau_id=%s WHERE reseau_id IS NULL", (reseau_id,))
        conn.commit()
        print(f"Réseau '{nom}' créé et sites rattachés.")

    conn.commit()
    cur.close()
    print("Table reseaux OK.")


def add_fonds_table(conn):
    """Table fonds — regroupement logique de collections (Romans, BD, Gros caractères…)."""
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS fonds (
            id INT AUTO_INCREMENT PRIMARY KEY,
            code VARCHAR(30) NOT NULL UNIQUE,
            nom VARCHAR(150) NOT NULL,
            description TEXT DEFAULT NULL,
            actif TINYINT(1) DEFAULT 1,
            position INT DEFAULT 0,
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW()
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    # Champ fonds_id sur exemplaires
    cur.execute("SHOW COLUMNS FROM exemplaires LIKE 'fonds_id'")
    if not cur.fetchone():
        cur.execute("ALTER TABLE exemplaires ADD COLUMN fonds_id INT DEFAULT NULL AFTER site_id")
        cur.execute("ALTER TABLE exemplaires ADD INDEX idx_fonds (fonds_id)")
        conn.commit()
        print("exemplaires.fonds_id ajouté.")

    conn.commit()
    cur.close()
    print("Table fonds OK.")

    # ── Recherche sémantique (embeddings) ──
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS notice_embeddings (
            notice_id INT PRIMARY KEY,
            text_hash VARCHAR(64) NOT NULL,
            embedding BLOB NOT NULL,
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW(),
            FOREIGN KEY (notice_id) REFERENCES notices(id) ON DELETE CASCADE
        )
    """)
    conn.commit()
    cur.close()
    print("Table notice_embeddings OK.")

    # ── Moteur d'automatismes de règles ──
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS rules (
            id INT AUTO_INCREMENT PRIMARY KEY,
            nom VARCHAR(200) NOT NULL,
            description TEXT,
            event_type VARCHAR(60) NOT NULL,
            condition_json JSON,
            action_json JSON NOT NULL,
            actif TINYINT DEFAULT 1,
            created_by INT,
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW(),
            INDEX idx_event_type (event_type),
            INDEX idx_actif (actif)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS rule_executions (
            id INT AUTO_INCREMENT PRIMARY KEY,
            rule_id INT NOT NULL,
            event_type VARCHAR(60) NOT NULL,
            entity_id INT,
            payload_json JSON,
            matched TINYINT DEFAULT 0,
            executed TINYINT DEFAULT 0,
            error TEXT,
            executed_at DATETIME DEFAULT NOW(),
            INDEX idx_rule (rule_id, executed_at),
            INDEX idx_date (executed_at)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()
    cur.close()
    print("Tables rules + rule_executions OK.")

    # ── Webhooks ──
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS webhooks (
            id INT AUTO_INCREMENT PRIMARY KEY,
            nom VARCHAR(200) NOT NULL,
            description TEXT,
            url VARCHAR(500) NOT NULL,
            secret VARCHAR(200),
            events_json JSON NOT NULL,
            actif TINYINT DEFAULT 1,
            timeout_ms INT DEFAULT 10000,
            created_by INT,
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW(),
            INDEX idx_actif (actif)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS webhook_deliveries (
            id INT AUTO_INCREMENT PRIMARY KEY,
            webhook_id INT NOT NULL,
            event_type VARCHAR(60) NOT NULL,
            entity_id INT,
            payload_json JSON,
            status_code INT,
            response_excerpt VARCHAR(1000),
            succeeded TINYINT DEFAULT 0,
            error TEXT,
            duration_ms INT,
            delivered_at DATETIME DEFAULT NOW(),
            INDEX idx_webhook (webhook_id, delivered_at),
            INDEX idx_date (delivered_at)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()
    cur.close()
    print("Tables webhooks + webhook_deliveries OK.")

    # Secrets de tiers chiffrés au repos (Fernet) : élargir les colonnes pour
    # accueillir le jeton chiffré (plus long que la valeur en clair). Idempotent.
    cur = conn.cursor()
    for ddl in (
        "ALTER TABLE notification_sms_config MODIFY COLUMN ovh_app_secret VARCHAR(512)",
        "ALTER TABLE notification_sms_config MODIFY COLUMN ovh_consumer_key VARCHAR(512)",
        "ALTER TABLE notification_sms_config MODIFY COLUMN ovh_app_key VARCHAR(512)",
        "ALTER TABLE notification_courrier_config MODIFY COLUMN laposte_api_key VARCHAR(512)",
        "ALTER TABLE webhooks MODIFY COLUMN secret VARCHAR(512)",
    ):
        try:
            cur.execute(ddl)
        except Exception:
            pass
    conn.commit()
    cur.close()
    print("Colonnes secrets élargies (chiffrement au repos) OK.")

    # ── OIDC sessions (cache court terme état/nonce/PKCE entre /login et /callback) ──
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS oidc_sessions (
            state VARCHAR(64) PRIMARY KEY,
            nonce VARCHAR(64) NOT NULL,
            code_verifier VARCHAR(128) NOT NULL,
            created_at DATETIME DEFAULT NOW(),
            consumed TINYINT DEFAULT 0,
            INDEX idx_created (created_at)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()
    cur.close()
    print("Table oidc_sessions OK.")

    # ── OIDC mapping de rôles : règles claim → rôle/permissions QuadriSIGB ──
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS oidc_role_mappings (
            id INT AUTO_INCREMENT PRIMARY KEY,
            claim_value VARCHAR(200) NOT NULL,
            qsigb_role VARCHAR(60) NOT NULL,
            permissions_json JSON NOT NULL,
            priorite INT DEFAULT 100,
            description VARCHAR(255),
            actif TINYINT DEFAULT 1,
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW(),
            INDEX idx_actif_priorite (actif, priorite),
            INDEX idx_claim (claim_value)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    for cle, valeur in [
        ("oidc_role_claim", "groups"),
        ("oidc_overwrite_roles_on_login", "1"),
        ("oidc_request_offline_access", "1"),
    ]:
        cur.execute(
            "INSERT IGNORE INTO parametres_globaux (cle, valeur) VALUES (%s, %s)",
            (cle, valeur)
        )
    conn.commit()
    cur.close()
    print("Table oidc_role_mappings + paramètres OIDC OK.")

    # ── OIDC refresh tokens : un par utilisateur OIDC ──
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS oidc_user_tokens (
            user_id INT PRIMARY KEY,
            refresh_token TEXT NOT NULL,
            obtained_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW(),
            FOREIGN KEY (user_id) REFERENCES utilisateurs(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()
    cur.close()
    print("Table oidc_user_tokens OK.")

    # ── Module Veille : dossiers thématiques, actualités, abonnements ──
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS veille_dossiers (
            id INT AUTO_INCREMENT PRIMARY KEY,
            code VARCHAR(60) NOT NULL UNIQUE,
            nom VARCHAR(200) NOT NULL,
            description TEXT,
            couleur VARCHAR(20),
            icone VARCHAR(60),
            ordre INT DEFAULT 0,
            actif TINYINT DEFAULT 1,
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW(),
            INDEX idx_actif_ordre (actif, ordre)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS veille_sous_thematiques (
            id INT AUTO_INCREMENT PRIMARY KEY,
            dossier_id INT NOT NULL,
            nom VARCHAR(200) NOT NULL,
            ordre INT DEFAULT 0,
            actif TINYINT DEFAULT 1,
            FOREIGN KEY (dossier_id) REFERENCES veille_dossiers(id) ON DELETE CASCADE,
            INDEX idx_dossier (dossier_id, ordre)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS veille_actualites (
            id INT AUTO_INCREMENT PRIMARY KEY,
            titre VARCHAR(500) NOT NULL,
            resume TEXT,
            contenu LONGTEXT,
            sources_json JSON,
            date_publication DATETIME NOT NULL DEFAULT NOW(),
            region_code VARCHAR(20),
            dossier_id INT,
            sous_thematique_id INT,
            auteur_id INT,
            statut ENUM('brouillon', 'publie', 'archive') DEFAULT 'brouillon',
            image_url VARCHAR(500),
            public_freemium TINYINT DEFAULT 1,
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW(),
            FOREIGN KEY (dossier_id) REFERENCES veille_dossiers(id) ON DELETE SET NULL,
            FOREIGN KEY (sous_thematique_id) REFERENCES veille_sous_thematiques(id) ON DELETE SET NULL,
            FOREIGN KEY (auteur_id) REFERENCES utilisateurs(id) ON DELETE SET NULL,
            INDEX idx_statut_date (statut, date_publication),
            INDEX idx_dossier_date (dossier_id, date_publication),
            INDEX idx_region_date (region_code, date_publication)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS veille_abonnements (
            id INT AUTO_INCREMENT PRIMARY KEY,
            user_id INT NULL,
            email VARCHAR(200),
            nom VARCHAR(200),
            organisme VARCHAR(200),
            frequence ENUM('quotidien', 'hebdomadaire', 'mensuel') DEFAULT 'hebdomadaire',
            dossiers_json JSON,
            regions_json JSON,
            actif TINYINT DEFAULT 1,
            confirme TINYINT DEFAULT 0,
            token_unsubscribe VARCHAR(64) NOT NULL,
            token_confirme VARCHAR(64),
            last_sent_at DATETIME NULL,
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW(),
            FOREIGN KEY (user_id) REFERENCES utilisateurs(id) ON DELETE CASCADE,
            INDEX idx_actif_freq (actif, frequence),
            INDEX idx_email (email),
            INDEX idx_token (token_unsubscribe)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()
    cur.close()
    print("Tables veille (dossiers, sous_thematiques, actualites, abonnements) OK.")

    # ── Veille sur les nouveautés de l'index central ──
    # Une recherche enregistrée par un lecteur, relancée périodiquement sur les
    # seules références entrées dans l'index depuis le dernier envoi. Le jeton
    # permet l'arrêt sans compte : c'est le lien du bas de chaque message.
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS index_central_veilles (
            id INT AUTO_INCREMENT PRIMARY KEY,
            courriel VARCHAR(200) NOT NULL,
            libelle VARCHAR(200) NOT NULL,
            requete VARCHAR(500) DEFAULT '',
            facettes VARCHAR(1000) DEFAULT '',
            frequence ENUM('hebdomadaire', 'mensuelle') DEFAULT 'hebdomadaire',
            jeton VARCHAR(64) NOT NULL,
            actif TINYINT DEFAULT 1,
            nb_envois INT DEFAULT 0,
            dernier_envoi DATE NULL,
            cree_le DATETIME DEFAULT NOW(),
            UNIQUE KEY uniq_jeton (jeton),
            INDEX idx_actif_frequence (actif, frequence),
            INDEX idx_courriel (courriel)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()
    cur.close()
    print("Table veille index central OK.")

    # ── Enseignement supérieur — mesure des usages (SUSHI / COUNTER 5) ──
    # Un point de collecte par plateforme : les jetons d'accès y sont rangés, et
    # les relevés moissonnés sont conservés ligne à ligne, titre par titre et mois
    # par mois. C'est cette granularité qui permet ensuite le coût par usage.
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS esr_sushi_comptes (
            id INT AUTO_INCREMENT PRIMARY KEY,
            nom VARCHAR(200) NOT NULL,
            fournisseur_id INT NULL,
            url_base VARCHAR(500) NOT NULL,
            customer_id VARCHAR(200) DEFAULT '',
            requestor_id VARCHAR(200) DEFAULT '',
            api_key VARCHAR(200) DEFAULT '',
            plateforme VARCHAR(120) DEFAULT '',
            actif TINYINT DEFAULT 1,
            derniere_collecte DATETIME NULL,
            dernier_message VARCHAR(500) DEFAULT '',
            cree_le DATETIME DEFAULT NOW(),
            FOREIGN KEY (fournisseur_id) REFERENCES re_fournisseurs(id) ON DELETE SET NULL,
            INDEX idx_actif (actif)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS esr_usages (
            id INT AUTO_INCREMENT PRIMARY KEY,
            compte_id INT NOT NULL,
            rapport VARCHAR(20) NOT NULL,
            periode CHAR(7) NOT NULL,
            titre VARCHAR(400) DEFAULT '',
            cle_titre VARCHAR(120) NOT NULL,
            issn VARCHAR(20) DEFAULT '',
            isbn VARCHAR(20) DEFAULT '',
            doi VARCHAR(200) DEFAULT '',
            editeur VARCHAR(300) DEFAULT '',
            plateforme VARCHAR(200) DEFAULT '',
            type_acces VARCHAR(40) DEFAULT '',
            metrique VARCHAR(60) NOT NULL,
            valeur INT DEFAULT 0,
            collecte_le DATETIME DEFAULT NOW(),
            FOREIGN KEY (compte_id) REFERENCES esr_sushi_comptes(id) ON DELETE CASCADE,
            UNIQUE KEY uniq_releve (compte_id, rapport, periode, cle_titre, metrique),
            INDEX idx_periode (periode),
            INDEX idx_issn (issn)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()
    cur.close()

    # Coût annuel d'un bouquet : sans lui, le coût par usage n'est pas calculable.
    cur_check = conn.cursor()
    cur_check.execute("SELECT column_name FROM information_schema.columns "
                      "WHERE table_schema=DATABASE() AND table_name='re_bouquets'")
    presentes = {r[0] for r in cur_check.fetchall()}
    cur_check.close()
    if presentes and "cout_annuel" not in presentes:
        cur = conn.cursor()
        cur.execute("ALTER TABLE re_bouquets ADD COLUMN cout_annuel DECIMAL(10,2) NULL")
        conn.commit()
        cur.close()
    # ── Enseignement supérieur — circuit avec le catalogue collectif ──
    # Chaque passage laisse une trace, et chaque notice rejetée une ligne portant
    # son motif : c'est ce qui rend le rapport quotidien exploitable le lendemain
    # matin, et la relance possible d'un seul geste une fois la correction faite.
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS esr_sudoc_imports (
            id INT AUTO_INCREMENT PRIMARY KEY,
            source VARCHAR(40) DEFAULT 'reseau',
            jour DATE NOT NULL,
            recues INT DEFAULT 0,
            integrees INT DEFAULT 0,
            rejetees INT DEFAULT 0,
            message VARCHAR(500) DEFAULT '',
            cree_le DATETIME DEFAULT NOW(),
            INDEX idx_jour (jour)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS esr_sudoc_echecs (
            id INT AUTO_INCREMENT PRIMARY KEY,
            import_id INT NULL,
            ppn VARCHAR(20) DEFAULT '',
            notice_id INT NULL,
            titre VARCHAR(400) DEFAULT '',
            support ENUM('imprime','electronique') DEFAULT 'imprime',
            rcr VARCHAR(20) DEFAULT '',
            bibliotheque VARCHAR(200) DEFAULT '',
            motif VARCHAR(40) NOT NULL,
            detail VARCHAR(500) DEFAULT '',
            corrige TINYINT DEFAULT 0,
            corrige_le DATETIME NULL,
            cree_le DATETIME DEFAULT NOW(),
            FOREIGN KEY (import_id) REFERENCES esr_sudoc_imports(id) ON DELETE CASCADE,
            FOREIGN KEY (notice_id) REFERENCES notices(id) ON DELETE SET NULL,
            INDEX idx_corrige (corrige),
            INDEX idx_motif (motif)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS esr_bibliotheques (
            id INT AUTO_INCREMENT PRIMARY KEY,
            rcr VARCHAR(20) NOT NULL UNIQUE,
            nom VARCHAR(200) NOT NULL,
            site_id INT NULL,
            INDEX idx_rcr (rcr)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()
    cur.close()
    # ── Enseignement supérieur — champs de statistique des comptes ──
    # Les données d'identité viennent de l'annuaire de l'établissement. Les champs
    # qui servent aux statistiques — composante, niveau d'étude, structure de
    # recherche — n'ont pas leur place dans la table des comptes : ils sont propres
    # à l'enseignement supérieur et disparaissent avec le module.
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS esr_usagers_donnees (
            id INT AUTO_INCREMENT PRIMARY KEY,
            usager_id INT NOT NULL,
            cle VARCHAR(60) NOT NULL,
            code VARCHAR(200) DEFAULT '',
            libelle VARCHAR(300) DEFAULT '',
            maj_le DATETIME DEFAULT NOW() ON UPDATE NOW(),
            FOREIGN KEY (usager_id) REFERENCES usagers(id) ON DELETE CASCADE,
            UNIQUE KEY uniq_usager_cle (usager_id, cle),
            INDEX idx_cle_code (cle, code)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()
    cur.close()
    # ── Enseignement supérieur — signalement sans commande ──
    # Les titres acquis par licence nationale entrent au catalogue sans passer par
    # une commande. On garde trace de ce que le signalement a créé, pour pouvoir
    # le défaire exactement : sans cette trace, un retrait devrait deviner quelles
    # notices supprimer, et il vaut mieux ne rien supprimer que de se tromper.
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS esr_signalements (
            id INT AUTO_INCREMENT PRIMARY KEY,
            bouquet_id INT NOT NULL,
            titre_id INT NOT NULL,
            notice_id INT NOT NULL,
            cree_le DATETIME DEFAULT NOW(),
            FOREIGN KEY (bouquet_id) REFERENCES re_bouquets(id) ON DELETE CASCADE,
            FOREIGN KEY (titre_id) REFERENCES re_titres(id) ON DELETE CASCADE,
            FOREIGN KEY (notice_id) REFERENCES notices(id) ON DELETE CASCADE,
            UNIQUE KEY uniq_titre (titre_id),
            INDEX idx_bouquet (bouquet_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()
    cur.close()
    # ── Fermetures : portée, mode de traitement et date de retour fixe ──
    # Une fermeture ne se déclare pas toujours au niveau d'une bibliothèque : un
    # jour férié vaut pour l'établissement, une fermeture de campus pour un
    # regroupement de sites. Et un jour fermé ne se traite pas toujours de la même
    # façon, selon qu'il s'agit d'un férié isolé ou d'une fermeture estivale.
    cur_check = conn.cursor()
    cur_check.execute("SELECT column_name FROM information_schema.columns "
                      "WHERE table_schema=DATABASE() AND table_name='fermetures_exceptionnelles'")
    presentes = {r[0] for r in cur_check.fetchall()}
    cur_check.close()
    if presentes:
        ajouts = {
            "portee": "ENUM('institution','reseau','site') NOT NULL DEFAULT 'site'",
            "reseau_id": "INT NULL",
            "mode": "ENUM('decompte','non_decompte','retour_fixe') NOT NULL DEFAULT 'non_decompte'",
            "date_retour_fixe": "DATE NULL",
        }
        cur = conn.cursor()
        for nom, ddl in ajouts.items():
            if nom not in presentes:
                cur.execute(f"ALTER TABLE fermetures_exceptionnelles ADD COLUMN {nom} {ddl}")
        if "portee" not in presentes:
            # Le site devient facultatif : une fermeture d'institution n'en vise aucun.
            cur.execute("ALTER TABLE fermetures_exceptionnelles MODIFY COLUMN site_id INT NULL")
            cur.execute("ALTER TABLE fermetures_exceptionnelles ADD INDEX idx_portee (portee)")
        conn.commit()
        cur.close()
        print("Fermetures : portée, mode et date de retour fixe OK.")

    # ── Paiement en ligne : état d'un mouvement de portefeuille ──
    # Un encaissement au comptoir est acquis dès sa saisie ; un paiement en ligne
    # attend la confirmation de la plateforme. Les deux vivent dans la même table,
    # et c'est l'état qui les distingue.
    cur_check = conn.cursor()
    cur_check.execute("SELECT column_name FROM information_schema.columns "
                      "WHERE table_schema=DATABASE() AND table_name='portefeuille_mouvements'")
    presentes = {r[0] for r in cur_check.fetchall()}
    cur_check.close()
    if presentes and "statut" not in presentes:
        cur = conn.cursor()
        cur.execute("ALTER TABLE portefeuille_mouvements ADD COLUMN statut "
                    "ENUM('immediat','en_attente','paye','refuse') NOT NULL DEFAULT 'immediat'")
        cur.execute("ALTER TABLE portefeuille_mouvements ADD INDEX idx_statut (statut)")
        conn.commit()
        cur.close()
        print("Portefeuille : état des mouvements OK.")

    print("Table enseignement supérieur (signalement sans commande) OK.")

    print("Table enseignement supérieur (données d'identité) OK.")

    print("Tables enseignement supérieur (catalogue collectif) OK.")

    print("Tables enseignement supérieur (SUSHI, usages) OK.")

    # ── Veille — offres payantes et souscriptions Stripe ──
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS veille_offres (
            id INT AUTO_INCREMENT PRIMARY KEY,
            code VARCHAR(60) NOT NULL UNIQUE,
            nom VARCHAR(200) NOT NULL,
            description TEXT,
            prix_centimes INT NOT NULL,
            devise VARCHAR(3) NOT NULL DEFAULT 'EUR',
            periodicite ENUM('mensuel', 'annuel') NOT NULL DEFAULT 'annuel',
            stripe_price_id VARCHAR(120),
            ordre INT DEFAULT 0,
            actif TINYINT DEFAULT 1,
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW(),
            INDEX idx_actif_ordre (actif, ordre)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS veille_souscriptions (
            id INT AUTO_INCREMENT PRIMARY KEY,
            email VARCHAR(200) NOT NULL,
            offre_id INT,
            stripe_customer_id VARCHAR(120),
            stripe_subscription_id VARCHAR(120) UNIQUE,
            statut ENUM('active', 'past_due', 'canceled', 'incomplete', 'trialing', 'paused') NOT NULL DEFAULT 'incomplete',
            date_debut DATETIME,
            current_period_end DATETIME,
            cancel_at_period_end TINYINT DEFAULT 0,
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW(),
            FOREIGN KEY (offre_id) REFERENCES veille_offres(id) ON DELETE SET NULL,
            INDEX idx_email (email),
            INDEX idx_statut (statut, current_period_end)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    # Paramètres Stripe (clés à renseigner par l'admin)
    for cle, valeur, desc in [
        ("stripe_actif", "0", "Activation du paywall freemium (0 = inactif, 1 = actif)"),
        ("stripe_publishable_key", "", "Clé publique Stripe (pk_test_… ou pk_live_…)"),
        ("stripe_currency", "EUR", "Devise par défaut pour les nouvelles offres"),
    ]:
        cur.execute(
            "INSERT IGNORE INTO parametres_globaux (cle, valeur, description) VALUES (%s, %s, %s)",
            (cle, valeur, desc)
        )
    conn.commit()
    cur.close()
    print("Tables veille_offres + veille_souscriptions + paramètres Stripe OK.")

    # ── MFA (OTP par mail) ──
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS mfa_pending (
            id INT AUTO_INCREMENT PRIMARY KEY,
            session_id VARCHAR(64) NOT NULL UNIQUE,
            scope ENUM('staff','patron') NOT NULL,
            user_id INT NOT NULL,
            code_hash VARCHAR(128) NOT NULL,
            expires_at DATETIME NOT NULL,
            attempts INT NOT NULL DEFAULT 0,
            used TINYINT NOT NULL DEFAULT 0,
            created_at DATETIME DEFAULT NOW(),
            INDEX idx_session (session_id),
            INDEX idx_expires (expires_at)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    for cle, valeur, desc in [
        ("mfa_staff_actif", "0", "Active la double authentification (mdp + OTP mail) pour les comptes staff"),
        ("mfa_patron_actif", "0", "Active la double authentification pour les comptes patrons (portail public)"),
        ("mfa_validity_minutes", "10", "Durée de validité d'un code OTP, en minutes"),
    ]:
        cur.execute(
            "INSERT IGNORE INTO parametres_globaux (cle, valeur, description) VALUES (%s, %s, %s)",
            (cle, valeur, desc)
        )
    conn.commit()
    cur.close()
    print("Table mfa_pending + paramètres MFA OK.")

    # ── MFA forte par TOTP applicatif (RFC 6238) ──
    # Second facteur « possession d'un appareil » (Google/Microsoft Authenticator,
    # FreeOTP), en plus de l'OTP par mail. Secret CHIFFRÉ au repos (secret_box).
    cur = conn.cursor()
    # Colonnes ajoutées de façon idempotente sur `utilisateurs`.
    cur.execute("SHOW COLUMNS FROM utilisateurs LIKE 'totp_secret_chiffre'")
    if not cur.fetchone():
        cur.execute(
            "ALTER TABLE utilisateurs "
            "ADD COLUMN totp_secret_chiffre TEXT NULL AFTER sites_access, "
            "ADD COLUMN totp_actif TINYINT NOT NULL DEFAULT 0 AFTER totp_secret_chiffre, "
            "ADD COLUMN totp_confirme_le DATETIME NULL AFTER totp_actif, "
            "ADD COLUMN totp_dernier_pas BIGINT NULL AFTER totp_confirme_le"
        )
    # Codes de secours à usage unique (stockés HACHÉS SHA-256, jamais en clair).
    cur.execute("""
        CREATE TABLE IF NOT EXISTS mfa_totp_recovery (
            id INT AUTO_INCREMENT PRIMARY KEY,
            user_id INT NOT NULL,
            code_hash VARCHAR(128) NOT NULL,
            used TINYINT NOT NULL DEFAULT 0,
            used_at DATETIME NULL,
            created_at DATETIME DEFAULT NOW(),
            INDEX idx_user (user_id),
            FOREIGN KEY (user_id) REFERENCES utilisateurs(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    # Sessions de login en attente du code TOTP (échangées contre un JWT).
    cur.execute("""
        CREATE TABLE IF NOT EXISTS mfa_totp_login (
            id INT AUTO_INCREMENT PRIMARY KEY,
            session_id VARCHAR(64) NOT NULL UNIQUE,
            user_id INT NOT NULL,
            expires_at DATETIME NOT NULL,
            created_at DATETIME DEFAULT NOW(),
            INDEX idx_session (session_id),
            INDEX idx_expires (expires_at)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()
    cur.close()
    print("Colonnes TOTP (utilisateurs) + tables mfa_totp_recovery / mfa_totp_login OK.")

    # ── Expositions virtuelles / dossiers numériques multimédias ──
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS expositions (
            id INT AUTO_INCREMENT PRIMARY KEY,
            titre VARCHAR(255) NOT NULL,
            slug VARCHAR(150) NOT NULL UNIQUE,
            sous_titre VARCHAR(500),
            description LONGTEXT,
            couverture_image_id INT NULL,
            statut ENUM('brouillon','publie','archive') DEFAULT 'brouillon',
            site_id INT NULL,
            ordre INT NOT NULL DEFAULT 0,
            publie_at DATETIME NULL,
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW(),
            INDEX idx_statut_ordre (statut, ordre),
            INDEX idx_slug (slug)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS exposition_etapes (
            id INT AUTO_INCREMENT PRIMARY KEY,
            exposition_id INT NOT NULL,
            position INT NOT NULL DEFAULT 0,
            titre VARCHAR(255),
            contenu LONGTEXT,
            etape_type ENUM('texte','galerie','document','video_externe') NOT NULL DEFAULT 'texte',
            lien_externe VARCHAR(500),
            FOREIGN KEY (exposition_id) REFERENCES expositions(id) ON DELETE CASCADE,
            INDEX idx_expo_pos (exposition_id, position)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS exposition_etape_notices (
            id INT AUTO_INCREMENT PRIMARY KEY,
            etape_id INT NOT NULL,
            notice_id INT NOT NULL,
            position INT NOT NULL DEFAULT 0,
            commentaire VARCHAR(500),
            FOREIGN KEY (etape_id) REFERENCES exposition_etapes(id) ON DELETE CASCADE,
            FOREIGN KEY (notice_id) REFERENCES notices(id) ON DELETE CASCADE,
            INDEX idx_etape (etape_id),
            UNIQUE KEY uniq_etape_notice (etape_id, notice_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()
    cur.close()
    print("Tables expositions / exposition_etapes / exposition_etape_notices OK.")

    # ── Contributions participatives portail public ──
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS contributions (
            id INT AUTO_INCREMENT PRIMARY KEY,
            type_contribution ENUM('transcription','correction_ocr','identification','temoignage','annotation') NOT NULL,
            notice_id INT NOT NULL,
            notice_image_id INT NULL,
            page INT NULL,
            zone_x INT NULL, zone_y INT NULL, zone_w INT NULL, zone_h INT NULL,
            usager_id INT NULL,
            auteur_libelle VARCHAR(120),
            contenu LONGTEXT NOT NULL,
            statut ENUM('en_attente','valide','rejete') NOT NULL DEFAULT 'en_attente',
            motif_rejet VARCHAR(500),
            modere_par INT NULL,
            modere_at DATETIME NULL,
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW(),
            FOREIGN KEY (notice_id) REFERENCES notices(id) ON DELETE CASCADE,
            FOREIGN KEY (notice_image_id) REFERENCES notice_images(id) ON DELETE SET NULL,
            INDEX idx_statut_created (statut, created_at),
            INDEX idx_notice (notice_id, statut),
            INDEX idx_type (type_contribution)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    for cle, valeur, desc in [
        ("contributions_actif", "0", "Active les contributions participatives sur le portail public"),
        ("contributions_types_actifs", "transcription,correction_ocr,identification,temoignage",
            "Types de contributions ouvertes (séparées par virgules)"),
        ("contributions_anonymes", "0", "Autorise les contributions sans authentification (sinon, patron connecté requis)"),
    ]:
        cur.execute(
            "INSERT IGNORE INTO parametres_globaux (cle, valeur, description) VALUES (%s, %s, %s)",
            (cle, valeur, desc)
        )
    conn.commit()
    cur.close()
    print("Table contributions + paramètres participatifs OK.")


def add_peb_tables(conn):
    """Table des demandes de prêt entre bibliothèques (PEB), entrantes et sortantes."""
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS peb_demandes (
            id INT AUTO_INCREMENT PRIMARY KEY,
            sens ENUM('entrant','sortant') NOT NULL,
            statut ENUM('nouvelle','transmise','acceptee','refusee','expediee',
                        'recue','retour_envoye','cloturee','annulee') NOT NULL DEFAULT 'nouvelle',
            notice_id INT DEFAULT NULL,
            titre VARCHAR(500) DEFAULT NULL,
            auteur VARCHAR(300) DEFAULT NULL,
            isbn VARCHAR(20) DEFAULT NULL,
            usager_id INT DEFAULT NULL,
            partenaire VARCHAR(255) DEFAULT NULL,
            partenaire_contact VARCHAR(255) DEFAULT NULL,
            reference_externe VARCHAR(100) DEFAULT NULL,
            date_demande DATETIME NOT NULL DEFAULT NOW(),
            date_envoi DATE DEFAULT NULL,
            date_retour_prevue DATE DEFAULT NULL,
            date_retour_effective DATE DEFAULT NULL,
            frais DECIMAL(8,2) DEFAULT NULL,
            notes TEXT DEFAULT NULL,
            created_by INT DEFAULT NULL,
            INDEX idx_sens (sens),
            INDEX idx_statut (statut),
            INDEX idx_usager (usager_id),
            INDEX idx_notice (notice_id),
            FOREIGN KEY (notice_id) REFERENCES notices(id) ON DELETE SET NULL,
            FOREIGN KEY (usager_id) REFERENCES usagers(id) ON DELETE SET NULL
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    cur.execute(
        "INSERT IGNORE INTO parametres_globaux (cle, valeur, description) VALUES (%s, %s, %s)",
        ("peb_portail_actif", "0",
         "Active la demande de prêt entre bibliothèques depuis le portail public (fiche notice + compte lecteur)")
    )
    conn.commit()
    cur.close()
    print("Table peb_demandes OK.")


def add_oai_sources_table(conn):
    """Entrepôts OAI-PMH distants moissonnés (ingestion de notices)."""
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS oai_sources (
            id INT AUTO_INCREMENT PRIMARY KEY,
            nom VARCHAR(150) NOT NULL,
            base_url VARCHAR(500) NOT NULL,
            metadata_prefix VARCHAR(40) NOT NULL DEFAULT 'oai_dc',
            set_spec VARCHAR(150) DEFAULT NULL,
            from_date DATE DEFAULT NULL,
            frequence_jours INT NOT NULL DEFAULT 0,
            actif TINYINT(1) NOT NULL DEFAULT 1,
            dernier_moisson DATETIME DEFAULT NULL,
            notices_importees INT NOT NULL DEFAULT 0
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()
    cur.close()
    print("Table oai_sources OK.")


def add_rss_externe_table(conn):
    """Flux RSS/Atom externes affichés en actualités sur le portail public."""
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS rss_externe_sources (
            id INT AUTO_INCREMENT PRIMARY KEY,
            nom VARCHAR(150) NOT NULL,
            url VARCHAR(500) NOT NULL,
            actif TINYINT(1) NOT NULL DEFAULT 1,
            position INT NOT NULL DEFAULT 0,
            created_at DATETIME DEFAULT NOW()
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()
    cur.close()
    print("Table rss_externe_sources OK.")


def add_liens_856_verif_table(conn):
    """Journal des liens 856 (ressource électronique) cassés détectés par la vérification."""
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS liens_856_verif (
            id INT AUTO_INCREMENT PRIMARY KEY,
            notice_id INT NOT NULL,
            url VARCHAR(500) NOT NULL,
            http_code INT DEFAULT NULL,
            checked_at DATETIME DEFAULT NOW(),
            INDEX idx_notice (notice_id),
            FOREIGN KEY (notice_id) REFERENCES notices(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()
    cur.close()
    print("Table liens_856_verif OK.")


def add_dam_contrats_tables(conn):
    """Contrats d'accès DAM (matrice de droits par usager/groupe) + colonne usagers."""
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS dam_contrats (
            id INT AUTO_INCREMENT PRIMARY KEY,
            nom VARCHAR(120) NOT NULL,
            consultation TINYINT(1) NOT NULL DEFAULT 1,
            acces_br TINYINT(1) NOT NULL DEFAULT 1,
            dl_br TINYINT(1) NOT NULL DEFAULT 0,
            dl_hd TINYINT(1) NOT NULL DEFAULT 0,
            impression TINYINT(1) NOT NULL DEFAULT 0,
            sans_filigrane TINYINT(1) NOT NULL DEFAULT 0,
            defaut_anonyme TINYINT(1) NOT NULL DEFAULT 0,
            defaut_authentifie TINYINT(1) NOT NULL DEFAULT 0,
            created_at DATETIME DEFAULT NOW()
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    # colonne d'affectation d'un contrat à un usager (override individuel)
    cur.execute("SHOW COLUMNS FROM usagers LIKE 'dam_contrat_id'")
    if not cur.fetchone():
        cur.execute("ALTER TABLE usagers ADD COLUMN dam_contrat_id INT DEFAULT NULL")
    # contrats par défaut (anonyme = consultation + BR filigranée ; authentifié = + DL BR)
    cur.execute("SELECT COUNT(*) FROM dam_contrats")
    if cur.fetchone()[0] == 0:
        cur.execute("""INSERT INTO dam_contrats
            (nom, consultation, acces_br, dl_br, dl_hd, impression, sans_filigrane, defaut_anonyme, defaut_authentifie)
            VALUES
            ('Public anonyme', 1,1,0,0,0,0, 1,0),
            ('Usager authentifié', 1,1,1,0,1,0, 0,1)""")
    conn.commit()
    cur.close()
    print("Table dam_contrats OK.")


def add_ressources_electroniques_tables(conn):
    """Module « Ressources électroniques » : bouquets, titres, champs locaux, imports.

    Le vocabulaire suit KBART, la norme d'échange des listes de titres entre
    éditeurs et bibliothèques, parce que c'est le format dans lequel les données
    arrivent : fichiers publiés par BACON (base de connaissance nationale de
    l'ABES) ou déposés par un fournisseur. Conserver les noms de colonnes KBART
    évite une table de correspondance à maintenir et rend les écarts visibles.

    Trois choix de modélisation méritent d'être expliqués.

    Les champs locaux vivent dans leur PROPRE table, jamais dans re_titres ni
    re_bouquets. Une mise à jour de bouquet remplace les lignes venues du
    fournisseur ; si le travail de description mené par les bibliothécaires
    était mêlé à ces lignes, il disparaîtrait à chaque rafraîchissement.

    La sélection de titres est une colonne de re_titres et non une table
    d'association. Un bouquet acquis en totalité a tous ses titres sélectionnés ;
    un bouquet acheté au titre n'en a qu'une partie. Une seule table suffit et le
    filtre reste un simple prédicat.

    Les imports sont journalisés avec leur rapport d'erreurs. Le cahier des
    charges d'une bibliothèque universitaire demande de pouvoir dire pourquoi une
    ligne n'est pas passée, et de rejouer un import.
    """
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS re_fournisseurs (
            id INT AUTO_INCREMENT PRIMARY KEY,
            code VARCHAR(60) NOT NULL UNIQUE,
            nom VARCHAR(200) NOT NULL,
            url_administration VARCHAR(500),
            identifiant_sushi VARCHAR(200),
            contact VARCHAR(200),
            notes TEXT,
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW()
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    # statut : un bouquet en cours d'évaluation ne se gère pas comme un bouquet
    # souscrit, d'où un affichage différencié et un filtre sur « en test »,
    # « actif », « non actif ».
    cur.execute("""
        CREATE TABLE IF NOT EXISTS re_bouquets (
            id INT AUTO_INCREMENT PRIMARY KEY,
            identifiant VARCHAR(200) NOT NULL UNIQUE,
            fournisseur_id INT,
            nom VARCHAR(300) NOT NULL,
            nom_affiche VARCHAR(300),
            type_publication ENUM('serial','monograph','mixte') DEFAULT 'serial',
            origine ENUM('bacon','fichier','saisie') DEFAULT 'bacon',
            statut ENUM('non_actif','en_test','actif') DEFAULT 'non_actif',
            date_debut DATE,
            date_fin DATE,
            acquisition ENUM('abonnement','achat_perenne','licence_nationale','libre_acces')
                DEFAULT 'abonnement',
            version_source VARCHAR(40),
            maj_automatique TINYINT(1) DEFAULT 1,
            derniere_maj DATETIME,
            nb_titres INT DEFAULT 0,
            nb_titres_selectionnes INT DEFAULT 0,
            priorite INT DEFAULT 0,
            notes TEXT,
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW(),
            FOREIGN KEY (fournisseur_id) REFERENCES re_fournisseurs(id) ON DELETE SET NULL,
            INDEX idx_statut (statut),
            INDEX idx_type (type_publication)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    # Colonnes KBART, sous leurs noms d'origine. best_ppn est l'apport de BACON :
    # il pointe la notice du catalogue collectif, ce qui permet de rattacher un
    # titre du bouquet à une notice locale sans rapprochement approximatif.
    cur.execute("""
        CREATE TABLE IF NOT EXISTS re_titres (
            id INT AUTO_INCREMENT PRIMARY KEY,
            bouquet_id INT NOT NULL,
            publication_title VARCHAR(600) NOT NULL,
            print_identifier VARCHAR(40),
            online_identifier VARCHAR(40),
            date_first_issue_online VARCHAR(20),
            num_first_vol_online VARCHAR(40),
            num_first_issue_online VARCHAR(40),
            date_last_issue_online VARCHAR(20),
            num_last_vol_online VARCHAR(40),
            num_last_issue_online VARCHAR(40),
            title_url VARCHAR(1000),
            first_author VARCHAR(300),
            title_id VARCHAR(200),
            embargo_info VARCHAR(60),
            coverage_depth VARCHAR(40),
            notes TEXT,
            publisher_name VARCHAR(300),
            publication_type VARCHAR(20),
            date_monograph_published_print VARCHAR(20),
            date_monograph_published_online VARCHAR(20),
            monograph_volume VARCHAR(40),
            monograph_edition VARCHAR(60),
            first_editor VARCHAR(300),
            parent_publication_title_id VARCHAR(200),
            preceding_publication_title_id VARCHAR(200),
            access_type VARCHAR(10),
            best_ppn VARCHAR(20),
            notice_id INT DEFAULT NULL,
            selectionne TINYINT(1) DEFAULT 1,
            retire TINYINT(1) DEFAULT 0,
            retire_le DATETIME DEFAULT NULL,
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW(),
            FOREIGN KEY (bouquet_id) REFERENCES re_bouquets(id) ON DELETE CASCADE,
            FOREIGN KEY (notice_id) REFERENCES notices(id) ON DELETE SET NULL,
            INDEX idx_bouquet (bouquet_id),
            INDEX idx_issn_print (print_identifier),
            INDEX idx_issn_online (online_identifier),
            INDEX idx_best_ppn (best_ppn),
            INDEX idx_selection (bouquet_id, selectionne, retire)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    # Un titre qui disparaît de la liste du fournisseur n'est pas supprimé : il est
    # marqué retiré, avec sa date. Le supprimer ferait perdre les champs locaux et
    # le rattachement à la notice, et empêcherait de répondre à la question « depuis
    # quand ce titre n'est-il plus couvert ? ».
    for colonne, definition in (("retire", "TINYINT(1) DEFAULT 0"),
                                ("retire_le", "DATETIME DEFAULT NULL")):
        cur.execute(f"SHOW COLUMNS FROM re_titres LIKE '{colonne}'")
        if not cur.fetchone():
            cur.execute(f"ALTER TABLE re_titres ADD COLUMN {colonne} {definition}")

    # Champs locaux : SÉPARÉS des données du fournisseur, pour survivre aux
    # mises à jour. Portée « bouquet » ou « titre » selon la cible.
    cur.execute("""
        CREATE TABLE IF NOT EXISTS re_champs_locaux (
            id INT AUTO_INCREMENT PRIMARY KEY,
            portee ENUM('bouquet','titre') NOT NULL,
            cible_id INT NOT NULL,
            cle VARCHAR(80) NOT NULL,
            valeur TEXT,
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW(),
            UNIQUE KEY uk_champ (portee, cible_id, cle),
            INDEX idx_cible (portee, cible_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS re_imports (
            id INT AUTO_INCREMENT PRIMARY KEY,
            bouquet_id INT,
            identifiant_source VARCHAR(200),
            origine ENUM('bacon','fichier') NOT NULL,
            nom_fichier VARCHAR(300),
            version_source VARCHAR(40),
            lignes_lues INT DEFAULT 0,
            titres_crees INT DEFAULT 0,
            titres_mis_a_jour INT DEFAULT 0,
            titres_retires INT DEFAULT 0,
            lignes_rejetees INT DEFAULT 0,
            rapport JSON,
            statut ENUM('en_cours','termine','echec') DEFAULT 'en_cours',
            acteur VARCHAR(120),
            started_at DATETIME DEFAULT NOW(),
            finished_at DATETIME,
            FOREIGN KEY (bouquet_id) REFERENCES re_bouquets(id) ON DELETE SET NULL,
            INDEX idx_bouquet (bouquet_id),
            INDEX idx_date (started_at)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    # Modalités d'accès : comment le lecteur atteint la ressource. Le cahier des
    # charges demande de les régler ressource par ressource, parce qu'un bouquet
    # peut être reconnu par adresse, un autre par authentification centralisée,
    # un troisième par serveur mandataire.
    for colonne, definition in (
            ("mode_acces", "ENUM('non_precise','ip','cas','shibboleth','proxy_inverse') "
                           "DEFAULT 'non_precise'"),
            ("url_proxy", "VARCHAR(500) DEFAULT NULL"),
            ("note_acces", "VARCHAR(500) DEFAULT NULL")):
        cur.execute(f"SHOW COLUMNS FROM re_bouquets LIKE '{colonne}'")
        if not cur.fetchone():
            cur.execute(f"ALTER TABLE re_bouquets ADD COLUMN {colonne} {definition}")

    # Signalement d'une erreur dans la base de connaissance, ouvert en un clic
    # depuis n'importe quelle page où la ressource s'affiche, y compris le
    # catalogue public. Le lecteur qui constate un lien mort est le mieux placé
    # pour le dire, encore faut-il qu'il puisse le dire sans chercher où.
    cur.execute("""
        CREATE TABLE IF NOT EXISTS re_signalements (
            id INT AUTO_INCREMENT PRIMARY KEY,
            portee ENUM('bouquet','titre') NOT NULL,
            cible_id INT NOT NULL,
            bouquet_id INT,
            motif ENUM('lien_mort','couverture_erronee','titre_absent',
                       'titre_en_trop','description_erronee','autre') DEFAULT 'autre',
            message TEXT,
            origine ENUM('professionnel','lecteur') DEFAULT 'professionnel',
            auteur VARCHAR(120),
            statut ENUM('ouvert','transmis','resolu','sans_suite') DEFAULT 'ouvert',
            reponse TEXT,
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW(),
            FOREIGN KEY (bouquet_id) REFERENCES re_bouquets(id) ON DELETE CASCADE,
            INDEX idx_statut (statut),
            INDEX idx_cible (portee, cible_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    conn.commit()
    cur.close()
    print("Tables ressources électroniques OK.")


def add_re_licences(conn):
    """Contrats d'abonnement des ressources électroniques : termes et accès simultanés.

    Le contrat dit ce que la liste de titres ne dit pas : ce qui est permis du
    texte, et combien de lecteurs peuvent s'y trouver en même temps. Trois choix
    de modélisation méritent d'être expliqués.

    Une licence est rattachée au bouquet, et un bouquet en porte plusieurs au fil
    des reconductions. La période vit donc sur la licence : c'est elle qui dit
    laquelle des trois s'applique aujourd'hui, sans qu'on ait à supprimer les
    précédentes, dont on a besoin pour justifier un usage passé.

    `acces_simultanes` vaut NULL quand le contrat est muet et 0 quand il déclare
    un accès illimité. Les deux cas ne se confondent pas : le premier appelle une
    question au fournisseur, le second est une réponse. Le nombre décrit la
    limite imposée par l'éditeur ; l'application l'affiche et la transmet, elle ne
    refuse aucune connexion en son nom.

    `acces_simultanes_origine` retient si la valeur vient du fichier ONIX-PL ou de
    la saisie. Sans elle, un import réécrirait en silence une correction faite
    après lecture du contrat signé, qui est la seule pièce qui fasse foi.

    Les termes vivent dans leur propre table, une ligne par clause, avec le code
    d'origine à côté du libellé traduit. Le code est ce qui permet de retrouver la
    clause dans le contrat, et il reste juste quand le vocabulaire évolue ;
    `reconnu` dit si la traduction existe ou si le libellé est celui du fichier.
    """
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS re_licences (
            id INT AUTO_INCREMENT PRIMARY KEY,
            bouquet_id INT NOT NULL,
            nom VARCHAR(300) NOT NULL,
            reference VARCHAR(200) DEFAULT '' COMMENT 'Identifiant du contrat chez le fournisseur',
            statut ENUM('projet','en_vigueur','echue') NOT NULL DEFAULT 'en_vigueur',
            date_debut DATE NULL,
            date_fin DATE NULL,
            acces_simultanes INT NULL
                COMMENT 'Accès simultanés autorisés par le contrat ; NULL = non précisé, 0 = illimité',
            acces_simultanes_origine ENUM('saisie','onixpl') NOT NULL DEFAULT 'saisie',
            origine ENUM('saisie','onixpl') NOT NULL DEFAULT 'saisie',
            fichier VARCHAR(300) DEFAULT '',
            importe_le DATETIME NULL,
            rapport JSON NULL COMMENT 'Compte rendu du dernier import ONIX-PL',
            notes TEXT,
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW(),
            FOREIGN KEY (bouquet_id) REFERENCES re_bouquets(id) ON DELETE CASCADE,
            INDEX idx_licence_bouquet (bouquet_id, date_debut)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS re_licence_termes (
            id INT AUTO_INCREMENT PRIMARY KEY,
            licence_id INT NOT NULL,
            section ENUM('usage','fourniture','acces_perenne','paiement','general')
                NOT NULL DEFAULT 'usage',
            usage_code VARCHAR(120) NOT NULL COMMENT 'Code ONIX-PL d''origine',
            usage_libelle VARCHAR(200) NOT NULL,
            reconnu TINYINT(1) NOT NULL DEFAULT 1
                COMMENT '0 : usage hors vocabulaire traduit, libellé du fichier conservé',
            statut ENUM('permis','interdit','sans_objet','silence','a_verifier')
                NOT NULL DEFAULT 'a_verifier',
            statut_code VARCHAR(60) DEFAULT '',
            statut_libelle VARCHAR(120) DEFAULT '',
            utilisateur VARCHAR(200) DEFAULT '',
            condition_texte TEXT,
            quantite_type VARCHAR(120) DEFAULT '',
            quantite_valeur VARCHAR(60) DEFAULT '',
            position INT DEFAULT 0,
            created_at DATETIME DEFAULT NOW(),
            FOREIGN KEY (licence_id) REFERENCES re_licences(id) ON DELETE CASCADE,
            INDEX idx_terme_licence (licence_id, section, position)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    conn.commit()
    cur.close()
    print("Tables licences des ressources électroniques OK.")


def add_re_acquisitions_liaison(conn):
    """Rattachement d'un bouquet à ses lignes de commande, dans les deux sens.

    Quatre colonnes suffisent, et chacune répond à une question précise.

    ``acq_notices.re_bouquet_id`` dit ce qui est commandé : l'objet de la ligne
    est le bouquet lui-même, et non un titre reconstitué à partir de son
    intitulé. Une seule notice d'acquisition existe par bouquet, réutilisée à
    chaque reconduction, ce qui évite une description par exercice pour un même
    abonnement. C'est aussi ce qui permet de remonter d'une commande vers la
    fiche de la ressource, et de la fiche vers les commandes qui l'ont financée.

    ``acq_lignes_commande.exercice`` porte l'année budgétaire. Elle vit sur la
    ligne et non sur la notice, parce que c'est l'engagement qui est daté : un
    abonnement reconduit cinq ans produit cinq lignes, sur cinq exercices, pour
    une seule ressource.

    ``acq_lignes_commande.enveloppe_id`` désigne la ligne de crédit sur laquelle
    l'engagement est imputé. Elle est facultative, et son absence ne change rien :
    une ligne sans imputation explicite reste rattachée aux enveloppes par leurs
    critères, comme toutes celles écrites jusqu'ici. Quand elle est renseignée,
    elle l'emporte, et l'engagement n'est compté qu'une fois — sur l'enveloppe
    choisie, et sur elle seule.

    ``re_fournisseurs.acq_fournisseur_id`` retient quel compte du module des
    acquisitions correspond au fournisseur de la base de connaissance. Sans ce
    lien, chaque renouvellement rapprocherait les deux répertoires sur le nom, et
    un fournisseur renommé d'un côté produirait un doublon de l'autre.

    Les trois suppressions sont neutres : perdre un bouquet ne doit pas effacer
    l'engagement comptable qui l'a payé, seulement le lien vers sa description.
    """
    cur = conn.cursor()
    cur.execute("SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = DATABASE()")
    tables = {r[0] for r in cur.fetchall()}
    cur.close()

    # Chaque ajout est conditionné à la présence des deux tables concernées : une
    # base où le module des acquisitions n'a pas encore été créé ne doit pas
    # échouer au démarrage, elle sera complétée au passage suivant.
    ajouts = [
        ("acq_notices", "re_bouquet_id", {"re_bouquets"},
         "ALTER TABLE acq_notices ADD COLUMN re_bouquet_id INT NULL "
         "COMMENT 'Bouquet de ressources électroniques commandé'",
         ["ALTER TABLE acq_notices ADD INDEX idx_re_bouquet (re_bouquet_id)",
          "ALTER TABLE acq_notices ADD CONSTRAINT fk_acq_notice_bouquet "
          "FOREIGN KEY (re_bouquet_id) REFERENCES re_bouquets(id) ON DELETE SET NULL"]),
        ("acq_lignes_commande", "quantite_recue", set(),
         "ALTER TABLE acq_lignes_commande ADD COLUMN quantite_recue INT NOT NULL DEFAULT 0", []),
        ("acq_lignes_commande", "exercice", set(),
         "ALTER TABLE acq_lignes_commande ADD COLUMN exercice SMALLINT NULL "
         "COMMENT 'Exercice budgétaire de l''engagement'",
         ["ALTER TABLE acq_lignes_commande ADD INDEX idx_exercice (exercice)"]),
        ("acq_lignes_commande", "enveloppe_id", {"poldoc_enveloppes"},
         "ALTER TABLE acq_lignes_commande ADD COLUMN enveloppe_id INT NULL "
         "COMMENT 'Ligne de crédit sur laquelle l''engagement est imputé'",
         ["ALTER TABLE acq_lignes_commande ADD INDEX idx_enveloppe (enveloppe_id)",
          "ALTER TABLE acq_lignes_commande ADD CONSTRAINT fk_acq_ligne_enveloppe "
          "FOREIGN KEY (enveloppe_id) REFERENCES poldoc_enveloppes(id) "
          "ON DELETE SET NULL"]),
        ("re_fournisseurs", "acq_fournisseur_id", {"acq_fournisseurs"},
         "ALTER TABLE re_fournisseurs ADD COLUMN acq_fournisseur_id INT NULL "
         "COMMENT 'Compte fournisseur du module des acquisitions'",
         ["ALTER TABLE re_fournisseurs ADD CONSTRAINT fk_re_four_acq "
          "FOREIGN KEY (acq_fournisseur_id) REFERENCES acq_fournisseurs(id) "
          "ON DELETE SET NULL"]),
    ]
    faits = []
    for table, colonne, requises, ddl, suites in ajouts:
        if table not in tables or not requises <= tables:
            continue
        cur = conn.cursor()
        cur.execute(f"SHOW COLUMNS FROM {table} LIKE %s", (colonne,))
        if cur.fetchone():
            cur.close()
            continue
        cur.execute(ddl)
        for suite in suites:
            cur.execute(suite)
        conn.commit()
        cur.close()
        faits.append(f"{table}.{colonne}")
    if faits:
        print(f"Liaison bouquets / acquisitions : colonnes {', '.join(faits)} ajoutées.")


def add_historique_catalogage(conn):
    """Historique des interventions sur les notices bibliographiques et sur les
    autorités.

    Pourquoi deux tables et pas une : une notice et une autorité n'ont ni le même
    cycle de vie ni les mêmes écrans, et l'entrepôt OAI-PMH balaie en permanence
    la seule table des notices. Les séparer garde chaque index court.

    Le modèle reprend celui de `exemplaire_localisation_hist` (couples
    ancienne/nouvelle valeur, agent, horodatage) avec une différence assumée :
    AUCUNE clé étrangère vers `notices` ou `autorites`. Une clé étrangère en
    cascade effacerait la trace au moment même où elle devient utile — la
    suppression définitive d'une notice. Or l'entrepôt OAI-PMH doit continuer
    d'annoncer cette suppression aux moissonneurs longtemps après que la ligne
    a disparu du catalogue. La trace survit donc à ce qu'elle décrit.

    Le login de l'agent est recopié en clair à côté de son identifiant, pour la
    même raison : la trace doit rester lisible après la fermeture du compte.
    """
    cur = conn.cursor()

    # Une ligne = une intervention. Pour une modification, une ligne par champ
    # touché (`champ` vaut '200$a', 'statut', 'type_doc'...), ce qui permet
    # d'afficher le détail sans stocker la notice entière à chaque passage.
    #
    # `site_id` sert aux suppressions : un moissonneur doit pouvoir suivre les
    # suppressions de notices ou d'exemplaires d'une bibliothèque donnée. Une
    # suppression de notice écrit une ligne générale (site_id NULL) plus une
    # ligne par bibliothèque où elle était exemplarisée ; l'entrepôt sait ainsi
    # quelles suppressions annoncer dans quel set.
    #
    # Le type de document de la notice est recopié dans (champ='type_doc',
    # ancienne_valeur=...) sur la ligne de suppression : après une suppression
    # définitive, c'est la seule façon de savoir dans quel set « type » la
    # notice se trouvait.
    cur.execute("""
        CREATE TABLE IF NOT EXISTS notice_hist (
            id BIGINT AUTO_INCREMENT PRIMARY KEY,
            notice_id INT NOT NULL,
            action ENUM('creation','modification','suppression','restauration',
                        'fusion','import','moissonnage','suppression_exemplaire')
                   NOT NULL DEFAULT 'modification',
            champ VARCHAR(60) NULL,
            ancienne_valeur TEXT NULL,
            nouvelle_valeur TEXT NULL,
            origine ENUM('catalogage','import','moissonnage','lot','reprise','systeme')
                    NOT NULL DEFAULT 'catalogage',
            agent_id INT NULL,
            agent_login VARCHAR(100) NULL,
            site_id INT NULL,
            motif VARCHAR(255) NULL,
            created_at DATETIME DEFAULT NOW(),
            INDEX idx_hist_notice (notice_id, id),
            INDEX idx_hist_agent (agent_login, created_at),
            INDEX idx_hist_created (created_at),
            INDEX idx_hist_suppr (action, created_at, notice_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS autorite_hist (
            id BIGINT AUTO_INCREMENT PRIMARY KEY,
            autorite_id INT NOT NULL,
            action ENUM('creation','modification','suppression','restauration',
                        'fusion','import','moissonnage')
                   NOT NULL DEFAULT 'modification',
            champ VARCHAR(60) NULL,
            ancienne_valeur TEXT NULL,
            nouvelle_valeur TEXT NULL,
            origine ENUM('catalogage','import','moissonnage','lot','reprise','systeme')
                    NOT NULL DEFAULT 'catalogage',
            agent_id INT NULL,
            agent_login VARCHAR(100) NULL,
            motif VARCHAR(255) NULL,
            created_at DATETIME DEFAULT NOW(),
            INDEX idx_ahist_autorite (autorite_id, id),
            INDEX idx_ahist_agent (agent_login, created_at),
            INDEX idx_ahist_created (created_at)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    # Reprise de l'existant : les notices déjà marquées supprimées avant la mise
    # en service de l'historique n'ont pas de trace, donc l'entrepôt ne pourrait
    # pas les annoncer. On leur en fabrique une, datée de leur dernière
    # modification. L'insertion est rejouable : elle ignore les notices qui ont
    # déjà une ligne de suppression.
    cur.execute("""
        INSERT INTO notice_hist
            (notice_id, action, champ, ancienne_valeur, origine, motif, created_at)
        SELECT n.id, 'suppression', 'type_doc', n.type_doc, 'systeme',
               'Reprise de l''état du catalogue à la mise en service de l''historique',
               n.updated_at
        FROM notices n
        WHERE n.statut = 'supprime'
          AND NOT EXISTS (SELECT 1 FROM notice_hist h
                          WHERE h.notice_id = n.id AND h.action = 'suppression')
    """)
    # Même reprise pour la portée « bibliothèque » : une ligne par site où la
    # notice supprimée restait exemplarisée.
    cur.execute("""
        INSERT INTO notice_hist
            (notice_id, action, champ, ancienne_valeur, origine, site_id, motif, created_at)
        SELECT n.id, 'suppression', 'type_doc', n.type_doc, 'systeme', e.site_id,
               'Reprise de l''état du catalogue à la mise en service de l''historique',
               n.updated_at
        FROM notices n
        JOIN (SELECT DISTINCT notice_id, site_id FROM exemplaires WHERE site_id IS NOT NULL) e
          ON e.notice_id = n.id
        WHERE n.statut = 'supprime'
          AND NOT EXISTS (SELECT 1 FROM notice_hist h
                          WHERE h.notice_id = n.id AND h.action = 'suppression'
                            AND h.site_id = e.site_id)
    """)

    cur.execute("""
        INSERT INTO autorite_hist
            (autorite_id, action, origine, motif, created_at)
        SELECT a.id, 'suppression', 'systeme',
               'Reprise de l''état du catalogue à la mise en service de l''historique',
               a.updated_at
        FROM autorites a
        WHERE a.statut = 'supprimee'
          AND NOT EXISTS (SELECT 1 FROM autorite_hist h
                          WHERE h.autorite_id = a.id AND h.action = 'suppression')
    """)

    conn.commit()
    cur.close()
    print("Historique de catalogage (notices, autorités) OK.")


def add_preferences_ia_agent(conn):
    """Réglage individuel des fonctions d'intelligence artificielle.

    Pourquoi des colonnes sur le compte et non un paramètre global de plus :
    l'établissement décide ce qui est ouvert, l'agent décide ce qu'il veut voir.
    Un catalogueur qui trouve les suggestions sémantiques encombrantes doit
    pouvoir les éteindre sans les retirer à ses collègues, et sans qu'un
    administrateur ait à arbitrer. Le réglage général reste maître : une
    fonction éteinte pour l'établissement l'est pour tout le monde, la
    préférence individuelle ne peut que restreindre, jamais rouvrir.

    Valeur par défaut à 1 : un compte existant garde le comportement qu'il
    avait avant la migration, et un compte créé ensuite voit les fonctions que
    l'établissement a ouvertes.
    """
    cur = conn.cursor()
    colonnes = [
        ("pref_ia_suggestions",
         "TINYINT(1) NOT NULL DEFAULT 1 "
         "COMMENT 'Afficher les suggestions sémantiques à cet agent'"),
        ("pref_ia_assistant",
         "TINYINT(1) NOT NULL DEFAULT 1 "
         "COMMENT 'Donner accès à l''agent conversationnel à cet agent'"),
    ]
    ajoutees = []
    for nom, definition in colonnes:
        cur.execute("SELECT column_name FROM information_schema.columns "
                    "WHERE table_schema=DATABASE() AND table_name='utilisateurs' "
                    "AND column_name=%s", (nom,))
        if not cur.fetchone():
            cur.execute(f"ALTER TABLE utilisateurs ADD COLUMN {nom} {definition}")
            ajoutees.append(nom)
    if ajoutees:
        conn.commit()
    cur.close()
    print("Préférences IA par agent (utilisateurs) OK.")


def add_usager_fusion_column(conn):
    """Traçabilité de la fusion de deux comptes lecteurs.

    Pourquoi une colonne et pas seulement une ligne d'audit : le compte absorbé
    n'est jamais supprimé, il est désactivé. Sans marque sur la fiche elle-même,
    un agent qui la retrouve par une recherche ne saurait pas qu'elle a été
    reprise ailleurs, et le rapprochement la reproposerait indéfiniment comme
    doublon. La colonne porte l'identifiant du compte conservé.
    """
    cur = conn.cursor()
    cur.execute("SELECT column_name FROM information_schema.columns "
                "WHERE table_schema=DATABASE() AND table_name='usagers' "
                "AND column_name='fusionne_dans_id'")
    if not cur.fetchone():
        cur.execute("ALTER TABLE usagers ADD COLUMN fusionne_dans_id INT NULL "
                    "COMMENT 'Compte conservé si cette fiche a été absorbée par une fusion'")
        # ON DELETE SET NULL : la disparition du compte conservé ne doit pas
        # emporter la fiche absorbée, qui reste porteuse de l'historique.
        # La clé étrangère crée elle-même l'index nécessaire aux recherches
        # « quels comptes ont été absorbés par celui-ci ».
        cur.execute("ALTER TABLE usagers ADD CONSTRAINT fk_usager_fusion "
                    "FOREIGN KEY (fusionne_dans_id) REFERENCES usagers(id) ON DELETE SET NULL")
        conn.commit()
    cur.close()
    print("Usagers : colonne fusionne_dans_id (fusion de comptes) OK.")


def _colonnes(conn, table):
    """Colonnes présentes sur une table, ou ensemble vide si la table n'existe pas.

    Toutes les migrations qui suivent s'appuient dessus : une migration doit
    pouvoir être rejouée à chaque démarrage sans échouer, et le seul moyen fiable
    de le savoir en MySQL est d'interroger le dictionnaire de données plutôt que
    d'avaler l'erreur d'un ALTER en double.
    """
    cur = conn.cursor()
    cur.execute("SELECT column_name FROM information_schema.columns "
                "WHERE table_schema=DATABASE() AND table_name=%s", (table,))
    presentes = {r[0] for r in cur.fetchall()}
    cur.close()
    return presentes


def _ajouter_colonnes(conn, table, ajouts):
    """Ajoute les colonnes manquantes d'une table et renvoie les noms ajoutés."""
    presentes = _colonnes(conn, table)
    if not presentes:
        return []
    cur = conn.cursor()
    ajoutees = []
    for nom, ddl in ajouts.items():
        if nom not in presentes:
            cur.execute(f"ALTER TABLE {table} ADD COLUMN {nom} {ddl}")
            ajoutees.append(nom)
    if ajoutees:
        conn.commit()
    cur.close()
    return ajoutees


def add_profils_habilitation(conn):
    """Profils nommés d'habilitation : le niveau qui manquait entre le rôle et le module.

    Les droits se règlent aujourd'hui compte par compte, en cochant les modules
    accessibles. Dans un service de plus de cent personnes, cela veut dire que la
    définition de ce qu'est « un moniteur étudiant » ou « un responsable
    d'acquisitions » n'existe nulle part : elle est répartie dans autant de fiches
    que de comptes, et personne ne peut la relire. Le profil nommé lui donne un
    endroit : un code, un libellé, un rôle et le jeu de modules qui va avec.

    Le lien est porté par une colonne sur le compte, et non par une table de
    liaison. Un compte reçoit un profil, pas plusieurs : deux profils cumulés
    reposeraient la question à laquelle le profil répond, à savoir quels sont
    exactement les droits de cette personne. Les droits effectifs restent écrits
    sur le compte, ce qui garde `auth.py` inchangé et évite qu'une panne de
    lecture du profil n'ouvre ou ne ferme des accès à l'improviste.

    Conséquence assumée : un compte peut s'écarter de son profil, parce qu'un
    administrateur a modifié ses modules directement. L'écart n'est pas empêché,
    il est mesuré et affiché sur la page de suivi, avec le moyen de le résorber.
    Un écart interdit se contournerait par la création d'un profil de plus.
    """
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS profils_habilitation (
            id INT AUTO_INCREMENT PRIMARY KEY,
            code VARCHAR(40) NOT NULL UNIQUE,
            nom VARCHAR(120) NOT NULL,
            description VARCHAR(500) DEFAULT '',
            role ENUM('admin_general','user','demo') NOT NULL DEFAULT 'user',
            permissions JSON,
            sites_access JSON,
            actif TINYINT(1) NOT NULL DEFAULT 1,
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW(),
            INDEX idx_profil_actif (actif)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()
    cur.close()

    if "profil_id" not in _colonnes(conn, "utilisateurs"):
        cur = conn.cursor()
        cur.execute("ALTER TABLE utilisateurs ADD COLUMN profil_id INT NULL "
                    "COMMENT 'Profil nommé d''habilitation attribué à ce compte'")
        # ON DELETE SET NULL : supprimer un profil ne doit jamais fermer un compte
        # ni lui retirer ses droits sans qu'un administrateur l'ait décidé. Le
        # compte redevient simplement un compte à droits individuels.
        cur.execute("ALTER TABLE utilisateurs ADD CONSTRAINT fk_utilisateur_profil "
                    "FOREIGN KEY (profil_id) REFERENCES profils_habilitation(id) "
                    "ON DELETE SET NULL")
        conn.commit()
        cur.close()
    print("Habilitations : profils nommés OK.")


def add_site_fiche_complements(conn):
    """Compléments de la fiche d'une bibliothèque : livraison, facturation, contacts, réseau, impression.

    L'adresse unique de la fiche sert à la fois au public, au transporteur et au
    service financier. Ces trois adresses ne coïncident presque jamais dans une
    université : les livres arrivent par un quai de livraison, les factures
    partent vers un service facturier central, et l'adresse publiée dans le
    catalogue est celle de la porte d'entrée. Les trois sont donc séparées sur la
    fiche, les champs de livraison et de facturation étant facultatifs et
    retombant sur l'adresse postale quand ils sont vides.

    Les trois listes rattachées (contacts, plages d'adresses, imprimantes) sont
    des tables filles plutôt que des colonnes, parce que leur cardinalité est
    ouverte : une bibliothèque a autant de correspondants que de fonctions, et
    autant de plages que de sous-réseaux que la direction du système
    d'information lui a attribués. Toutes suppriment en cascade avec le site :
    aucune n'a de sens détachée de sa bibliothèque.
    """
    _ajouter_colonnes(conn, "sites", {
        # Livraison : ce que le fournisseur doit lire sur le bon de commande.
        "livraison_intitule": "VARCHAR(150) NULL COMMENT 'Destinataire des livraisons'",
        "livraison_adresse": "VARCHAR(255) NULL",
        "livraison_complement": "VARCHAR(150) NULL",
        "livraison_code_postal": "VARCHAR(10) NULL",
        "livraison_ville": "VARCHAR(100) NULL",
        "livraison_contact": "VARCHAR(150) NULL COMMENT 'Personne à prévenir à la livraison'",
        "livraison_horaires": "VARCHAR(255) NULL COMMENT 'Créneaux de réception acceptés'",
        # Facturation : ce que le service financier attend, référence Chorus comprise.
        "facturation_intitule": "VARCHAR(150) NULL COMMENT 'Raison sociale portée sur la facture'",
        "facturation_adresse": "VARCHAR(255) NULL",
        "facturation_complement": "VARCHAR(150) NULL",
        "facturation_code_postal": "VARCHAR(10) NULL",
        "facturation_ville": "VARCHAR(100) NULL",
        "facturation_email": "VARCHAR(150) NULL",
        "facturation_siret": "VARCHAR(20) NULL",
        "facturation_code_service": "VARCHAR(60) NULL COMMENT 'Code service du portail de facturation'",
    })

    cur = conn.cursor()
    # Le contact est identifié par sa FONCTION et non par son nom : c'est la
    # fonction qui survit au départ de la personne, et c'est elle qu'un
    # fournisseur ou un collègue cherche. Le nom peut rester vide le temps d'une
    # vacance de poste sans que la ligne perde son sens.
    cur.execute("""
        CREATE TABLE IF NOT EXISTS site_contacts (
            id INT AUTO_INCREMENT PRIMARY KEY,
            site_id INT NOT NULL,
            fonction VARCHAR(120) NOT NULL,
            nom VARCHAR(150) DEFAULT '',
            email VARCHAR(150) DEFAULT '',
            telephone VARCHAR(30) DEFAULT '',
            note VARCHAR(255) DEFAULT '',
            position INT NOT NULL DEFAULT 0,
            actif TINYINT(1) NOT NULL DEFAULT 1,
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW(),
            FOREIGN KEY (site_id) REFERENCES sites(id) ON DELETE CASCADE,
            INDEX idx_contact_site (site_id, position)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    # La plage est stockée en notation CIDR, validée à l'écriture par le module
    # `ipaddress` de la bibliothèque standard. Stocker le texte tel quel plutôt
    # que des bornes numériques garde la ligne lisible pour l'administrateur
    # réseau qui l'a communiquée, et laisse IPv6 passer sans schéma séparé.
    cur.execute("""
        CREATE TABLE IF NOT EXISTS site_plages_ip (
            id INT AUTO_INCREMENT PRIMARY KEY,
            site_id INT NOT NULL,
            libelle VARCHAR(120) NOT NULL DEFAULT '',
            cidr VARCHAR(49) NOT NULL,
            usage_prevu ENUM('publique','professionnelle','automate','impression','autre')
                        NOT NULL DEFAULT 'publique',
            note VARCHAR(255) DEFAULT '',
            actif TINYINT(1) NOT NULL DEFAULT 1,
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW(),
            FOREIGN KEY (site_id) REFERENCES sites(id) ON DELETE CASCADE,
            INDEX idx_plage_site (site_id, actif)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    # `file_impression` porte le nom exact de la file tel que le système
    # d'exploitation du poste l'expose : c'est cette chaîne, et elle seule, que
    # le pilote d'impression du navigateur sait adresser. Le nom d'usage sert à
    # l'agent, la file sert à la machine ; les confondre condamne l'un des deux.
    cur.execute("""
        CREATE TABLE IF NOT EXISTS site_imprimantes (
            id INT AUTO_INCREMENT PRIMARY KEY,
            site_id INT NOT NULL,
            nom VARCHAR(120) NOT NULL,
            file_impression VARCHAR(200) NOT NULL DEFAULT '',
            usage_prevu ENUM('etiquettes','tickets','recus','bureautique','autre')
                        NOT NULL DEFAULT 'etiquettes',
            emplacement VARCHAR(150) DEFAULT '',
            adresse_ip VARCHAR(45) DEFAULT '',
            par_defaut TINYINT(1) NOT NULL DEFAULT 0,
            actif TINYINT(1) NOT NULL DEFAULT 1,
            created_at DATETIME DEFAULT NOW(),
            updated_at DATETIME DEFAULT NOW() ON UPDATE NOW(),
            FOREIGN KEY (site_id) REFERENCES sites(id) ON DELETE CASCADE,
            INDEX idx_imprimante_site (site_id, usage_prevu)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()
    cur.close()
    print("Sites : compléments de fiche (livraison, facturation, contacts, plages, imprimantes) OK.")


def add_fermetures_communes(conn):
    """Fermetures communes à l'établissement : dérogation locale et origine de la ligne.

    Les trois portées existent déjà et la préséance fait gagner la plus fine. Il y
    manquait le moyen de dire l'inverse de ce que dit l'établissement : une
    bibliothèque de garde qui ouvre le jour où tout le reste ferme n'avait aucune
    façon de le déclarer, puisque toute ligne de portée site ne pouvait que
    fermer davantage. La colonne `ouverture` renverse le sens de la déclaration,
    et la règle de préséance suffit alors à porter l'héritage et l'écart : la
    ligne de site l'emporte, qu'elle ferme ou qu'elle ouvre.

    `source` distingue ce qu'un agent a saisi de ce que la génération des jours
    fériés a produit. Sans cette marque, régénérer une année dupliquerait les
    fériés ou effacerait des fermetures saisies à la main ; avec elle, la
    génération ne touche qu'à ce qu'elle a elle-même écrit.
    """
    if not _colonnes(conn, "fermetures_exceptionnelles"):
        return
    ajoutees = _ajouter_colonnes(conn, "fermetures_exceptionnelles", {
        "ouverture": "TINYINT(1) NOT NULL DEFAULT 0 "
                     "COMMENT 'La bibliothèque ouvre malgré une fermeture plus large'",
        "source": "ENUM('saisie','ferie') NOT NULL DEFAULT 'saisie' "
                  "COMMENT 'Origine de la ligne : saisie par un agent ou générée'",
    })
    if "source" in ajoutees:
        cur = conn.cursor()
        # Index de la génération : elle interroge toujours l'origine et l'année.
        cur.execute("ALTER TABLE fermetures_exceptionnelles "
                    "ADD INDEX idx_source_date (source, date_debut)")
        conn.commit()
        cur.close()
    print("Fermetures : saisie commune à l'établissement et dérogation locale OK.")


def add_poldoc_budget(conn):
    """Gestion des crédits : exercices budgétaires, devise des enveloppes,
    mouvements de crédits et chargements depuis un fichier tableur.

    Quatre décisions de modèle méritent d'être expliquées ici.

    1. La devise est portée par l'enveloppe et non par l'établissement, parce
       que c'est l'enveloppe qui est la ligne de crédit : une bibliothèque qui
       paie un fournisseur nord-américain tient cette ligne en dollars et le
       reste de son budget en euros. Elle est recopiée sur l'exercice pour servir
       de valeur proposée à la création.

    2. Les mouvements de crédits forment un journal en ajout seul. Une
       correction n'efface pas la ligne fautive : elle écrit le mouvement
       inverse et marque l'original comme contrepassé. C'est ce que vient
       chercher un contrôle de gestion, et c'est la seule façon d'expliquer un
       écart plusieurs mois après.

    3. Le nom des enveloppes est recopié dans le mouvement à côté de leur
       identifiant. La trace doit rester lisible après la suppression d'une
       enveloppe, sinon l'historique se vide au moment où il devient utile.

    4. Aucune clé étrangère en cascade depuis les mouvements vers les
       enveloppes, pour la même raison.

    Migration rejouable : chaque ajout de colonne est précédé de sa vérification,
    et les exercices des enveloppes déjà en base sont créés à l'état « ouvert »
    pour que rien de ce qui fonctionnait ne se retrouve bloqué au redémarrage.
    """
    cur = conn.cursor()

    # ── Devise portée par l'enveloppe ────────────────────────────────────────
    cur.execute("SELECT column_name FROM information_schema.columns "
                "WHERE table_schema=DATABASE() AND table_name='poldoc_enveloppes' "
                "AND column_name='devise'")
    if not cur.fetchone():
        cur.execute("ALTER TABLE poldoc_enveloppes ADD COLUMN devise CHAR(3) NOT NULL "
                    "DEFAULT 'EUR' COMMENT 'Devise ISO 4217 des crédits de cette ligne'")
        conn.commit()
        print("poldoc_enveloppes.devise ajoutée.")

    # ── Exercices budgétaires ────────────────────────────────────────────────
    # `date_debut` est le début de la période fiscale ; `ouverture_anticipee_jours`
    # dit combien de jours avant cette date l'exercice peut être ouvert. La valeur
    # NULL renvoie au paramètre global, ce qui évite d'avoir à reprendre chaque
    # exercice quand l'établissement change de règle.
    cur.execute("""
        CREATE TABLE IF NOT EXISTS poldoc_exercices (
            annee INT PRIMARY KEY,
            libelle VARCHAR(80) NOT NULL DEFAULT '',
            date_debut DATE NOT NULL,
            date_fin DATE NOT NULL,
            devise CHAR(3) NOT NULL DEFAULT 'EUR',
            statut ENUM('prepare','ouvert','clos','archive') NOT NULL DEFAULT 'prepare',
            ouverture_anticipee_jours INT NULL
                COMMENT 'Fenêtre d''ouverture avant le début de période ; NULL = paramètre global',
            notes TEXT,
            ouvert_le DATETIME NULL,
            ouvert_par VARCHAR(100) NULL,
            clos_le DATETIME NULL,
            clos_par VARCHAR(100) NULL,
            archive_le DATETIME NULL,
            archive_par VARCHAR(100) NULL,
            created_at DATETIME DEFAULT NOW(),
            INDEX idx_exercice_statut (statut)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    # ── Chargements de crédits depuis un fichier ─────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS poldoc_chargements (
            id INT AUTO_INCREMENT PRIMARY KEY,
            annee INT NOT NULL,
            source ENUM('depot','televerse') NOT NULL DEFAULT 'televerse',
            fichier VARCHAR(500) NOT NULL,
            empreinte CHAR(64) NOT NULL DEFAULT ''
                COMMENT 'SHA-256 du fichier : reconnaît un dépôt déjà traité',
            mode_defaut ENUM('remplacer','ajouter') NOT NULL DEFAULT 'remplacer',
            statut ENUM('simulation','applique','echec') NOT NULL DEFAULT 'simulation',
            nb_lignes INT DEFAULT 0,
            nb_appliquees INT DEFAULT 0,
            nb_rejets INT DEFAULT 0,
            montant_total DECIMAL(14,2) DEFAULT 0,
            rapport JSON NULL COMMENT 'Détail des rejets : ligne, enveloppe, motif',
            erreur VARCHAR(500) NULL,
            agent_login VARCHAR(100) NOT NULL DEFAULT '',
            created_at DATETIME DEFAULT NOW(),
            INDEX idx_chargement_annee (annee, id),
            INDEX idx_chargement_empreinte (empreinte)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)

    # ── Journal des mouvements de crédits ────────────────────────────────────
    cur.execute("""
        CREATE TABLE IF NOT EXISTS poldoc_mouvements (
            id BIGINT AUTO_INCREMENT PRIMARY KEY,
            type ENUM('transfert','chargement','contrepassation') NOT NULL DEFAULT 'transfert',
            annee INT NOT NULL,
            source_id INT NULL,
            source_nom VARCHAR(255) NULL,
            source_avant DECIMAL(12,2) NULL,
            source_apres DECIMAL(12,2) NULL,
            cible_id INT NULL,
            cible_nom VARCHAR(255) NULL,
            cible_avant DECIMAL(12,2) NULL,
            cible_apres DECIMAL(12,2) NULL,
            montant DECIMAL(12,2) NOT NULL,
            devise CHAR(3) NOT NULL DEFAULT 'EUR',
            note TEXT NOT NULL,
            chargement_id INT NULL,
            origine_id BIGINT NULL COMMENT 'Mouvement contrepassé par celui-ci',
            annule_le DATETIME NULL,
            annule_par VARCHAR(100) NULL,
            annule_motif VARCHAR(255) NULL,
            contrepasse_id BIGINT NULL COMMENT 'Mouvement qui contrepasse celui-ci',
            agent_id INT NULL,
            agent_login VARCHAR(100) NOT NULL DEFAULT '',
            created_at DATETIME DEFAULT NOW(),
            INDEX idx_mvt_annee (annee, id),
            INDEX idx_mvt_source (source_id, id),
            INDEX idx_mvt_cible (cible_id, id),
            INDEX idx_mvt_chargement (chargement_id)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()

    # ── Clés d'API ───────────────────────────────────────────────────────────
    # Une application de la collectivité s'authentifie par clé plutôt que par
    # compte nominatif. Le serveur ne conserve que le préfixe, qui identifie la
    # clé dans les journaux, et l'empreinte du secret : une clé perdue se révoque,
    # elle ne se retrouve pas.
    cur.execute("""
        CREATE TABLE IF NOT EXISTS api_keys (
            id INT AUTO_INCREMENT PRIMARY KEY,
            nom VARCHAR(120) NOT NULL,
            key_prefix VARCHAR(16) NOT NULL,
            key_hash CHAR(64) NOT NULL COMMENT 'Empreinte SHA-256 du secret',
            permissions TEXT NULL COMMENT 'Droits de la clé, en JSON',
            actif TINYINT(1) NOT NULL DEFAULT 1,
            created_by INT NULL,
            created_at DATETIME DEFAULT NOW(),
            last_used_at DATETIME NULL,
            UNIQUE KEY uq_api_key (key_prefix, key_hash),
            INDEX idx_api_key_prefix (key_prefix)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()

    # ── Paramètres ───────────────────────────────────────────────────────────
    params = [
        ('poldoc_devise_defaut', 'EUR',
         "Devise proposée par défaut à la création d'une enveloppe budgétaire (ISO 4217)"),
        ('poldoc_ouverture_anticipee_jours', '30',
         "Nombre de jours avant le début de la période fiscale où un exercice peut être ouvert"),
        ('poldoc_exercice_debut_mois', '1',
         "Mois de début de la période fiscale (1 = janvier)"),
        ('poldoc_exercice_debut_jour', '1',
         "Jour de début de la période fiscale dans le mois"),
        ('poldoc_credits_depot', '/data/depots/credits',
         "Répertoire du serveur où le service financier dépose les fichiers de crédits"),
    ]
    for cle, valeur, description in params:
        cur.execute("INSERT INTO parametres_globaux (cle, valeur, description) "
                    "VALUES (%s,%s,%s) ON DUPLICATE KEY UPDATE description=VALUES(description)",
                    (cle, valeur, description))
    conn.commit()

    # ── Reprise de l'existant ────────────────────────────────────────────────
    # Les enveloppes déjà en base appartiennent à des exercices que personne n'a
    # déclarés. On les déclare ouverts : la mise en service de la gestion des
    # exercices ne doit bloquer aucune saisie en cours.
    cur.execute("SELECT DISTINCT annee FROM poldoc_enveloppes")
    annees = sorted({int(r[0]) for r in cur.fetchall() if r[0]})
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='poldoc_devise_defaut'")
    ligne = cur.fetchone()
    devise = (ligne[0] if ligne and ligne[0] else 'EUR')
    crees = 0
    for annee in annees:
        cur.execute("SELECT annee FROM poldoc_exercices WHERE annee=%s", (annee,))
        if cur.fetchone():
            continue
        cur.execute(
            "INSERT INTO poldoc_exercices "
            "(annee, libelle, date_debut, date_fin, devise, statut, ouvert_le, ouvert_par) "
            "VALUES (%s,%s,%s,%s,%s,'ouvert',NOW(),'reprise')",
            (annee, f"Exercice {annee}", f"{annee}-01-01", f"{annee}-12-31", devise))
        crees += 1
    if crees:
        conn.commit()
        print(f"Exercices budgétaires : {crees} exercice(s) repris à l'état ouvert.")

    cur.close()
    print("Budget des acquisitions (exercices, devises, mouvements, chargements) OK.")


def add_prets_caracterisation(conn):
    """Caractérisation de l'emprunteur portée par la ligne de prêt.

    Passé la durée de rétention, le prêt perd son emprunteur : le lien vers le
    compte est effacé et la ligne cesse d'être une donnée personnelle. Les
    chiffres du rapport d'activité et de l'enquête annuelle portent sur l'année
    écoulée, donc sur des prêts déjà anonymisés ; sans les colonnes ajoutées ici,
    ils ne pouvaient plus être produits par catégorie de population, par
    composante ni par niveau d'étude.

    Trois points de modèle.

    1. `usager_id` devient acceptable à vide. Il était déclaré non nul, si bien
       que l'effacement du lien échouait à chaque passage et que rien n'était
       jamais anonymisé. La colonne reste une clé étrangère : une valeur vide
       n'est pas contrôlée, une valeur présente l'est toujours.

    2. Les colonnes ajoutées portent des codes de groupe et pas d'identité.
       Elles rangent l'emprunteur dans une population que des dizaines de
       lecteurs partagent, ce qui est la condition pour les conserver après
       l'effacement du lien. L'identifiant à l'établissement et la structure de
       recherche restent sur le compte : le premier désigne une personne, la
       seconde compte souvent moins de dix membres.

    3. `caracterisation_le` date le relevé. Elle sert à deux choses : montrer au
       délégué à la protection des données que les codes ont été figés à la
       transaction et non recalculés depuis, et marquer les lignes déjà reprises
       pour que la migration se rejoue sans travail inutile.
    """
    from services import pret_caracterisation

    cur = conn.cursor()

    # ── L'effacement du lien vers l'emprunteur doit être possible ────────────
    cur.execute("SELECT is_nullable FROM information_schema.columns "
                "WHERE table_schema=DATABASE() AND table_name='prets' "
                "AND column_name='usager_id'")
    ligne = cur.fetchone()
    if ligne and str(ligne[0]).upper() == 'NO':
        cur.execute("ALTER TABLE prets MODIFY COLUMN usager_id INT NULL "
                    "COMMENT 'Vide après anonymisation : la ligne reste, l''emprunteur non'")
        conn.commit()
        print("prets.usager_id accepte désormais l'absence d'emprunteur (anonymisation).")

    # ── Colonnes de caractérisation ─────────────────────────────────────────
    colonnes = [
        ("usager_type_usager", "VARCHAR(20) NULL COMMENT 'Nature du compte au moment du prêt'"),
        ("usager_type_abonnement", "VARCHAR(100) NULL COMMENT 'Type d''abonnement au moment du prêt'"),
        ("usager_tranche_age", "VARCHAR(20) NULL COMMENT 'Tranche d''âge à la date du prêt'"),
        ("usager_public_cible", "VARCHAR(20) NULL COMMENT 'Jeunesse ou adulte, à la date du prêt'"),
        ("usager_categorie_population", "VARCHAR(120) NULL COMMENT 'Catégorie de population de l''emprunteur'"),
        ("usager_composante", "VARCHAR(200) NULL COMMENT 'Composante d''inscription ou de rattachement'"),
        ("usager_niveau_etude", "VARCHAR(40) NULL COMMENT 'Niveau d''étude au moment du prêt'"),
        ("usager_diplome", "VARCHAR(200) NULL COMMENT 'Diplôme préparé au moment du prêt'"),
        ("caracterisation_le", "DATETIME NULL COMMENT 'Date du relevé des codes ci-dessus'"),
    ]
    cur.execute("SELECT column_name FROM information_schema.columns "
                "WHERE table_schema=DATABASE() AND table_name='prets'")
    presentes = {str(r[0]).lower() for r in cur.fetchall()}
    ajoutees = []
    for nom, definition in colonnes:
        if nom.lower() in presentes:
            continue
        cur.execute(f"ALTER TABLE prets ADD COLUMN {nom} {definition}")
        ajoutees.append(nom)
    if ajoutees:
        conn.commit()
        print(f"prets : {len(ajoutees)} colonne(s) de caractérisation ajoutée(s).")

    # Les croisements du module décisionnel portent d'abord sur la population et
    # sur la composante ; l'index leur évite un parcours complet de l'historique.
    cur.execute("SELECT COUNT(*) FROM information_schema.statistics "
                "WHERE table_schema=DATABASE() AND table_name='prets' "
                "AND index_name='idx_pret_population'")
    if cur.fetchone()[0] == 0:
        cur.execute("ALTER TABLE prets ADD INDEX idx_pret_population "
                    "(usager_categorie_population, date_pret)")
        conn.commit()

    # ── Durées de rétention, réglables depuis Administration puis Paramètres ─
    for cle, valeur, description in [
        ('retention_prets_mois', '2',
         "Durée de conservation du lien entre un prêt rendu et son emprunteur, en mois"),
        ('retention_journal_mois', '3',
         "Durée de conservation du nom de l'emprunteur dans le journal de circulation, en mois"),
    ]:
        cur.execute("INSERT INTO parametres_globaux (cle, valeur, description) "
                    "VALUES (%s,%s,%s) ON DUPLICATE KEY UPDATE description=VALUES(description)",
                    (cle, valeur, description))
    conn.commit()
    cur.close()

    # ── Reprise de l'historique encore rattaché à un emprunteur ─────────────
    repris = pret_caracterisation.remplir_retroactivement(conn)
    if repris:
        print(f"Prêts caractérisés rétroactivement : {repris}.")
    print("Prêts : caractérisation de l'emprunteur OK.")


# ── Fonctionnement en réseau ─────────────────────────────────────────────────

# Valeurs amorcées des référentiels d'exemplaire : (famille, code, libellé, prêtable,
# réservable, visible au portail, position). Le code amorcé reste modifiable en
# libellé ; il ne se supprime pas tant que le logiciel s'en sert.
_STATUTS_AMORCES = [
    ("statut", "disponible", "Disponible", 1, 1, 1, 10),
    ("statut", "pretee", "Prêtée", 0, 1, 1, 20),
    ("statut", "pretee_hors_site", "Prêtée hors de sa bibliothèque", 0, 1, 1, 25),
    ("statut", "reservee", "Réservée", 0, 1, 1, 30),
    ("statut", "en_transit", "En transit", 0, 1, 1, 40),
    ("statut", "en_traitement", "En traitement", 0, 1, 1, 50),
    ("statut", "perdue", "Perdue", 0, 0, 1, 60),
    ("statut", "desherbee", "Désherbée", 0, 0, 0, 70),
    ("gestion", "abime", "Abîmé", 0, 0, 1, 10),
    ("gestion", "disparu", "Disparu", 0, 0, 1, 20),
    ("gestion", "masque", "Masqué", 0, 0, 1, 30),
    ("gestion", "en_reliure", "En reliure", 0, 0, 1, 40),
    ("gestion", "en_restauration", "En restauration", 0, 0, 1, 50),
]


def _index_existe(conn, table, index):
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM information_schema.STATISTICS "
                "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s AND INDEX_NAME=%s",
                (table, index))
    trouve = cur.fetchone()[0] > 0
    cur.close()
    return trouve


def add_fonctionnement_reseau(conn):
    """Cloisonnement par bibliothèque, quotas, tarifs, cartes, statuts et codes-barres.

    Toutes ces colonnes restent vides sur une installation existante, et une valeur
    vide conserve le comportement connu : un site unique ou un compte sans liste de
    sites fonctionne comme avant, sans réglage.
    """
    _ajouter_colonnes(conn, "sites", {
        "prefixe_code_barres": "VARCHAR(12) NULL",
        "longueur_code_barres": "INT NULL",
        "quota_pret_max": "INT NULL",
    })
    # Les clés créées avant ce réglage servaient déjà des échanges sur tout le réseau : elles
    # le gardent, une seule fois, à l'ajout de la colonne. Une clé nouvelle choisit.
    if _ajouter_colonnes(conn, "api_keys", {
        "reseau_entier": "TINYINT(1) NOT NULL DEFAULT 0",
        "sites_access": "JSON NULL",
    }):
        cur = conn.cursor()
        cur.execute("UPDATE api_keys SET reseau_entier=1")
        conn.commit()
        cur.close()
    _ajouter_colonnes(conn, "regles_circulation", {
        "section": "VARCHAR(100) NULL",
        "fonds_id": "INT NULL",
        "type_abonnement_id": "INT NULL",
        "quota_reseau": "INT NULL",
    })
    _ajouter_colonnes(conn, "types_abonnement", {
        "site_id": "INT NULL",
        "quota_reseau": "INT NULL",
    })
    for table in ("acq_fournisseurs", "acq_factures", "acq_notices", "acq_suggestions",
                  "poldoc_enveloppes"):
        _ajouter_colonnes(conn, table, {"site_id": "INT NULL"})
        if _colonnes(conn, table) and not _index_existe(conn, table, "idx_site_reseau"):
            cur = conn.cursor()
            cur.execute(f"ALTER TABLE {table} ADD INDEX idx_site_reseau (site_id)")
            conn.commit()
            cur.close()

    cur = conn.cursor()
    # La clé d'unicité ne portait que trois axes : deux règles d'une même section et
    # de deux fonds différents se seraient exclues. Le doublon exact se refuse à
    # l'enregistrement, parce qu'une clé unique laisse passer les valeurs NULL.
    if _index_existe(conn, "regles_circulation", "uk_regle"):
        cur.execute("ALTER TABLE regles_circulation DROP INDEX uk_regle")
        conn.commit()
    # Une enveloppe déjà ciblée par son critère de site appartient à cette bibliothèque.
    cur.execute("UPDATE poldoc_enveloppes SET site_id=CAST(JSON_UNQUOTE(JSON_EXTRACT(criteres,'$.site_id')) AS UNSIGNED) "
                "WHERE site_id IS NULL AND JSON_EXTRACT(criteres,'$.site_id') IS NOT NULL "
                "AND JSON_UNQUOTE(JSON_EXTRACT(criteres,'$.site_id')) REGEXP '^[0-9]+$'")
    conn.commit()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS abonnement_tarifs (
            id INT AUTO_INCREMENT PRIMARY KEY,
            type_abonnement_id INT NOT NULL,
            libelle VARCHAR(120) NOT NULL DEFAULT '',
            site_id INT NULL,
            commune VARCHAR(100) NULL,
            type_usager VARCHAR(50) NULL,
            age_min INT NULL,
            age_max INT NULL,
            support VARCHAR(50) NULL,
            section VARCHAR(100) NULL,
            fonds_id INT NULL,
            montant DECIMAL(8,2) NOT NULL DEFAULT 0,
            actif TINYINT(1) NOT NULL DEFAULT 1,
            created_at DATETIME DEFAULT NOW(),
            INDEX idx_abonnement (type_abonnement_id),
            INDEX idx_site (site_id),
            FOREIGN KEY (type_abonnement_id) REFERENCES types_abonnement(id) ON DELETE CASCADE
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS usager_cartes (
            id INT AUTO_INCREMENT PRIMARY KEY,
            usager_id INT NOT NULL,
            numero VARCHAR(40) NULL,
            numero_ancien VARCHAR(40) NULL,
            site_id INT NULL,
            type_abonnement_id INT NULL,
            date_inscription DATE NULL,
            date_expiration DATE NULL,
            cotisation DECIMAL(8,2) NULL,
            cotisation_reglee TINYINT(1) NOT NULL DEFAULT 0,
            actif TINYINT(1) NOT NULL DEFAULT 1,
            note VARCHAR(255) NULL,
            created_at DATETIME DEFAULT NOW(),
            UNIQUE KEY uk_carte_numero (numero),
            INDEX idx_carte_ancien (numero_ancien),
            INDEX idx_carte_usager (usager_id, site_id),
            INDEX idx_carte_site (site_id),
            FOREIGN KEY (usager_id) REFERENCES usagers(id) ON DELETE CASCADE,
            FOREIGN KEY (type_abonnement_id) REFERENCES types_abonnement(id) ON DELETE SET NULL
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS exemplaire_statuts (
            famille VARCHAR(20) NOT NULL,
            code VARCHAR(40) NOT NULL,
            libelle VARCHAR(100) NOT NULL,
            pretable TINYINT(1) NOT NULL DEFAULT 0,
            reservable TINYINT(1) NOT NULL DEFAULT 1,
            visible_portail TINYINT(1) NOT NULL DEFAULT 1,
            position INT NOT NULL DEFAULT 100,
            systeme TINYINT(1) NOT NULL DEFAULT 0,
            actif TINYINT(1) NOT NULL DEFAULT 1,
            PRIMARY KEY (famille, code)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    for famille, code, libelle, pretable, reservable, visible, position in _STATUTS_AMORCES:
        cur.execute("INSERT IGNORE INTO exemplaire_statuts "
                    "(famille, code, libelle, pretable, reservable, visible_portail, position, systeme) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,1)",
                    (famille, code, libelle, pretable, reservable, visible, position))
    conn.commit()

    # La colonne quitte son ENUM : une liste fixe interdirait le statut propre à
    # l'établissement. Les valeurs portées par la base, connues ou non, entrent au
    # référentiel avant la conversion, et aucune n'en sort.
    cur.execute("SELECT DATA_TYPE FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() "
                "AND TABLE_NAME='exemplaires' AND COLUMN_NAME='statut'")
    ligne = cur.fetchone()
    if ligne and str(ligne[0]).lower() == "enum":
        cur.execute("ALTER TABLE exemplaires MODIFY statut VARCHAR(40) DEFAULT 'disponible'")
        conn.commit()
    for colonne, famille in (("statut", "statut"), ("code_gestion", "gestion")):
        if colonne not in _colonnes(conn, "exemplaires"):
            continue
        cur.execute(f"SELECT DISTINCT {colonne} FROM exemplaires "
                    f"WHERE {colonne} IS NOT NULL AND {colonne}<>''")
        for (valeur,) in cur.fetchall():
            cur.execute("INSERT IGNORE INTO exemplaire_statuts (famille, code, libelle, position, systeme) "
                        "VALUES (%s,%s,%s,500,0)", (famille, valeur[:40], valeur[:100]))
    conn.commit()

    for cle, valeur, description in [
        ("reseau_acquisitions_mode", "autonome",
         "Acquisitions : autonome (chaque bibliothèque ne voit que les siennes) ou groupe (gestion commune)"),
        ("reseau_usagers_visibilite", "reseau",
         "Usagers visibles d'un agent limité à ses sites : reseau (tous) ou site (les siens seulement)"),
        ("reseau_cartes_mode", "unique",
         "Cartes de lecteur : unique (un numéro valable partout) ou multiple (une carte par bibliothèque)"),
        ("reseau_quota_pret", "0",
         "Nombre maximal de prêts simultanés d'un lecteur sur tout le réseau ; 0 pour aucun plafond"),
    ]:
        cur.execute("INSERT INTO parametres_globaux (cle, valeur, description) VALUES (%s,%s,%s) "
                    "ON DUPLICATE KEY UPDATE description=VALUES(description)",
                    (cle, valeur, description))
    conn.commit()
    cur.close()
    print("Fonctionnement en réseau OK.")


def add_second_facteur_par_classe(conn):
    """Exigence de second facteur par classe de compte. Vide : l'interrupteur général décide."""
    cur = conn.cursor()
    for cle, description in [
        ("mfa_exigence_admin_general", "Second facteur des administrateurs généraux : aucun, courriel ou totp"),
        ("mfa_exigence_admin_module", "Second facteur des administrateurs de module : aucun, courriel ou totp"),
        ("mfa_exigence_agent", "Second facteur des agents et des bénévoles : aucun, courriel ou totp"),
    ]:
        cur.execute("INSERT IGNORE INTO parametres_globaux (cle, valeur, description) VALUES (%s,'',%s)",
                    (cle, description))
    conn.commit()
    cur.close()
    print("Second facteur par classe de compte OK.")


# Le point d'entrée direct se place en fin de fichier : placé plus haut, il
# s'exécutait avant que les fonctions de migration ne soient définies, et
# « python init_db.py » échouait à la première d'entre elles.
if __name__ == "__main__":
    wait_and_init()
