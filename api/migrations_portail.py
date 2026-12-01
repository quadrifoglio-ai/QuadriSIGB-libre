"""Tables et colonnes du portail documentaire et de l'application mobile.

Chaque étape vérifie l'état réel de la base avant d'agir : les bases anciennes
diffèrent du CREATE TABLE d'origine, et une colonne peut déjà exister ou porter
d'autres valeurs. Rien n'est retiré ni renommé.
"""
import threading


def _colonne_existe(cur, table, colonne) -> bool:
    cur.execute("SELECT 1 FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() "
                "AND TABLE_NAME=%s AND COLUMN_NAME=%s", (table, colonne))
    return cur.fetchone() is not None


def _table_existe(cur, table) -> bool:
    cur.execute("SELECT 1 FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() "
                "AND TABLE_NAME=%s", (table,))
    return cur.fetchone() is not None


def _ajouter(cur, table, colonne, definition):
    if _table_existe(cur, table) and not _colonne_existe(cur, table, colonne):
        cur.execute(f"ALTER TABLE {table} ADD COLUMN {colonne} {definition}")


def _enum_vers_texte(cur, table, colonne, longueur=60):
    """Libère une colonne ENUM pour un référentiel administrable, sans toucher aux valeurs."""
    cur.execute("SELECT DATA_TYPE, COLUMN_DEFAULT FROM information_schema.COLUMNS "
                "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s AND COLUMN_NAME=%s", (table, colonne))
    ligne = cur.fetchone()
    if ligne and ligne[0] == "enum":
        defaut = (ligne[1] or "").strip("'")
        clause = f" DEFAULT '{defaut}'" if defaut else ""
        cur.execute(f"ALTER TABLE {table} MODIFY {colonne} VARCHAR({longueur}){clause}")


def _enum_ajouter(cur, table, colonne, valeurs):
    """Ajoute des valeurs à un ENUM à partir de ce que la base porte, sans rien retirer."""
    cur.execute("SELECT COLUMN_TYPE, DATA_TYPE, IS_NULLABLE, COLUMN_DEFAULT FROM information_schema.COLUMNS "
                "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s AND COLUMN_NAME=%s", (table, colonne))
    ligne = cur.fetchone()
    if not ligne or ligne[1] != "enum":
        return
    actuelles = [v.strip("'") for v in ligne[0][5:-1].split("','")]
    manquantes = [v for v in valeurs if v not in actuelles]
    if not manquantes:
        return
    liste = ",".join(f"'{v}'" for v in actuelles + manquantes)
    nullite = "NULL" if ligne[2] == "YES" else "NOT NULL"
    defaut = ligne[3]
    clause = f" DEFAULT {defaut}" if defaut and defaut != "NULL" else ""
    cur.execute(f"ALTER TABLE {table} MODIFY {colonne} ENUM({liste}) {nullite}{clause}")


TABLES = [
    """CREATE TABLE IF NOT EXISTS portail_article_categories (
        id INT AUTO_INCREMENT PRIMARY KEY,
        libelle VARCHAR(120) NOT NULL,
        ordre INT DEFAULT 0,
        actif TINYINT(1) DEFAULT 1
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS portail_centres_interet (
        id INT AUTO_INCREMENT PRIMARY KEY,
        libelle VARCHAR(120) NOT NULL,
        requete VARCHAR(255) DEFAULT NULL,
        ordre INT DEFAULT 0,
        actif TINYINT(1) DEFAULT 1
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS portail_articles (
        id INT AUTO_INCREMENT PRIMARY KEY,
        titre VARCHAR(255) NOT NULL,
        slug VARCHAR(255) NOT NULL,
        chapo TEXT,
        contenu MEDIUMTEXT,
        image_une_url VARCHAR(500) DEFAULT NULL,
        image_une_alt VARCHAR(255) DEFAULT NULL,
        categorie_id INT DEFAULT NULL,
        page_slug VARCHAR(100) DEFAULT NULL,
        site_id INT DEFAULT NULL,
        centre_interet_id INT DEFAULT NULL,
        statut VARCHAR(20) NOT NULL DEFAULT 'brouillon',
        date_publication DATETIME DEFAULT NULL,
        date_fin DATETIME DEFAULT NULL,
        auteur_id INT DEFAULT NULL,
        auteur_login VARCHAR(100) DEFAULT NULL,
        publie_par VARCHAR(100) DEFAULT NULL,
        created_at DATETIME DEFAULT NOW(),
        updated_at DATETIME DEFAULT NOW() ON UPDATE NOW(),
        UNIQUE KEY uk_slug (slug),
        INDEX idx_statut (statut),
        INDEX idx_publication (date_publication),
        INDEX idx_categorie (categorie_id),
        INDEX idx_site (site_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS portail_article_journal (
        id INT AUTO_INCREMENT PRIMARY KEY,
        article_id INT NOT NULL,
        action VARCHAR(20) NOT NULL,
        commentaire TEXT,
        titre VARCHAR(255) DEFAULT NULL,
        contenu MEDIUMTEXT,
        user_id INT DEFAULT NULL,
        user_login VARCHAR(100) DEFAULT NULL,
        created_at DATETIME DEFAULT NOW(),
        INDEX idx_article (article_id),
        FOREIGN KEY (article_id) REFERENCES portail_articles(id) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS portail_services (
        id INT AUTO_INCREMENT PRIMARY KEY,
        libelle VARCHAR(120) NOT NULL,
        ordre INT DEFAULT 0,
        actif TINYINT(1) DEFAULT 1
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS sites_services (
        site_id INT NOT NULL,
        service_id INT NOT NULL,
        PRIMARY KEY (site_id, service_id),
        FOREIGN KEY (service_id) REFERENCES portail_services(id) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS sites_portail (
        site_id INT PRIMARY KEY,
        slug VARCHAR(150) NOT NULL,
        presentation MEDIUMTEXT,
        image_url VARCHAR(500) DEFAULT NULL,
        UNIQUE KEY uk_slug (slug)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS portail_habillages (
        id INT AUTO_INCREMENT PRIMARY KEY,
        nom VARCHAR(150) NOT NULL,
        date_debut DATETIME NOT NULL,
        date_fin DATETIME NOT NULL,
        couleur_primaire VARCHAR(9) DEFAULT NULL,
        couleur_accent VARCHAR(9) DEFAULT NULL,
        banniere_url VARCHAR(500) DEFAULT NULL,
        logo_url VARCHAR(500) DEFAULT NULL,
        actif TINYINT(1) DEFAULT 1
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS portail_gabarits (
        code VARCHAR(40) PRIMARY KEY,
        libelle VARCHAR(120) NOT NULL,
        largeur_max INT NOT NULL DEFAULT 896,
        avec_sommaire TINYINT(1) DEFAULT 1,
        ordre INT DEFAULT 0,
        actif TINYINT(1) DEFAULT 1
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS notice_associations (
        id INT AUTO_INCREMENT PRIMARY KEY,
        notice_id INT NOT NULL,
        notice_liee_id INT NOT NULL,
        libelle VARCHAR(120) DEFAULT NULL,
        ordre INT DEFAULT 0,
        created_by VARCHAR(100) DEFAULT NULL,
        created_at DATETIME DEFAULT NOW(),
        UNIQUE KEY uk_association (notice_id, notice_liee_id),
        INDEX idx_liee (notice_liee_id),
        FOREIGN KEY (notice_id) REFERENCES notices(id) ON DELETE CASCADE,
        FOREIGN KEY (notice_liee_id) REFERENCES notices(id) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS notice_coups_de_coeur (
        id INT AUTO_INCREMENT PRIMARY KEY,
        notice_id INT NOT NULL,
        site_id INT DEFAULT NULL,
        texte TEXT,
        auteur VARCHAR(120) DEFAULT NULL,
        date_debut DATE DEFAULT NULL,
        date_fin DATE DEFAULT NULL,
        actif TINYINT(1) DEFAULT 1,
        created_by VARCHAR(100) DEFAULT NULL,
        created_at DATETIME DEFAULT NOW(),
        INDEX idx_notice (notice_id),
        FOREIGN KEY (notice_id) REFERENCES notices(id) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS enrichissement_liens (
        id INT AUTO_INCREMENT PRIMARY KEY,
        libelle VARCHAR(120) NOT NULL,
        url_modele VARCHAR(1000) NOT NULL,
        types_doc VARCHAR(255) DEFAULT NULL,
        ordre INT DEFAULT 0,
        actif TINYINT(1) DEFAULT 0
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS usager_centres_interet (
        usager_id INT NOT NULL,
        centre_id INT NOT NULL,
        PRIMARY KEY (usager_id, centre_id),
        FOREIGN KEY (centre_id) REFERENCES portail_centres_interet(id) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS usager_preferences_portail (
        usager_id INT PRIMARY KEY,
        modules TEXT,
        lettre_information TINYINT(1) DEFAULT 0,
        updated_at DATETIME DEFAULT NOW() ON UPDATE NOW()
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS usager_alertes_reglage (
        usager_id INT NOT NULL,
        type_alerte VARCHAR(40) NOT NULL,
        canal VARCHAR(20) NOT NULL,
        actif TINYINT(1) NOT NULL DEFAULT 1,
        PRIMARY KEY (usager_id, type_alerte, canal)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS usager_push_abonnements (
        id INT AUTO_INCREMENT PRIMARY KEY,
        usager_id INT NOT NULL,
        endpoint_empreinte CHAR(64) NOT NULL,
        endpoint VARCHAR(1000) NOT NULL,
        cle_p256dh VARCHAR(255) NOT NULL,
        cle_auth VARCHAR(100) NOT NULL,
        appareil VARCHAR(255) DEFAULT NULL,
        created_at DATETIME DEFAULT NOW(),
        dernier_envoi DATETIME DEFAULT NULL,
        UNIQUE KEY uk_empreinte (endpoint_empreinte),
        INDEX idx_usager (usager_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS portail_alertes_types (
        code VARCHAR(40) PRIMARY KEY,
        libelle VARCHAR(160) NOT NULL,
        ordre INT DEFAULT 0
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS pwa_modules (
        code VARCHAR(40) PRIMARY KEY,
        libelle VARCHAR(80) NOT NULL,
        chemin VARCHAR(120) NOT NULL,
        icone VARCHAR(40) DEFAULT 'Circle',
        ordre INT DEFAULT 0,
        actif TINYINT(1) DEFAULT 1,
        par_defaut TINYINT(1) DEFAULT 1
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS portail_lettres (
        id INT AUTO_INCREMENT PRIMARY KEY,
        sujet VARCHAR(255) NOT NULL,
        contenu MEDIUMTEXT,
        centre_interet_id INT DEFAULT NULL,
        statut VARCHAR(20) NOT NULL DEFAULT 'brouillon',
        nb_destinataires INT DEFAULT 0,
        nb_envoyes INT DEFAULT 0,
        envoyee_le DATETIME DEFAULT NULL,
        envoyee_par VARCHAR(100) DEFAULT NULL,
        created_at DATETIME DEFAULT NOW()
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS ac_referentiels (
        id INT AUTO_INCREMENT PRIMARY KEY,
        famille VARCHAR(30) NOT NULL,
        code VARCHAR(60) NOT NULL,
        libelle VARCHAR(120) NOT NULL,
        ordre INT DEFAULT 0,
        actif TINYINT(1) DEFAULT 1,
        UNIQUE KEY uk_code (famille, code)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS ac_commentaires (
        id INT AUTO_INCREMENT PRIMARY KEY,
        evenement_id INT NOT NULL,
        usager_id INT DEFAULT NULL,
        auteur VARCHAR(150) DEFAULT NULL,
        texte TEXT NOT NULL,
        statut VARCHAR(20) NOT NULL DEFAULT 'en_attente',
        created_at DATETIME DEFAULT NOW(),
        INDEX idx_evenement (evenement_id),
        INDEX idx_statut (statut),
        FOREIGN KEY (evenement_id) REFERENCES ac_evenements(id) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS connecteurs_numeriques (
        id INT AUTO_INCREMENT PRIMARY KEY,
        nom VARCHAR(150) NOT NULL,
        protocole VARCHAR(20) NOT NULL DEFAULT 'json',
        url_recherche VARCHAR(1000) NOT NULL,
        logo_url VARCHAR(500) DEFAULT NULL,
        correspondance TEXT,
        mode_authentification VARCHAR(20) NOT NULL DEFAULT 'aucune',
        url_acces_modele VARCHAR(1000) DEFAULT NULL,
        secret_partage TEXT,
        cle_acces TEXT,
        etat_deploiement VARCHAR(20) NOT NULL DEFAULT 'inclus',
        delai_secondes INT DEFAULT 5,
        ordre INT DEFAULT 0,
        actif TINYINT(1) DEFAULT 0,
        dernier_essai DATETIME DEFAULT NULL,
        dernier_resultat VARCHAR(500) DEFAULT NULL,
        created_at DATETIME DEFAULT NOW()
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
]

PARAMETRES = [
    ("articles_actifs", "1", "Le portail publie des articles et leur page Actualités"),
    ("articles_validation_active", "1", "Un article doit être validé avant sa publication"),
    ("articles_validation_nombre", "1", "Nombre de validations distinctes requises avant publication"),
    ("articles_auteur_peut_valider", "0", "L'auteur d'un article peut le valider lui-même"),
    ("cms_documents_extensions",
     "pdf,doc,docx,odt,xls,xlsx,ods,ppt,pptx,odp,txt,csv,jpg,jpeg,png,webp,gif,mp3,mp4,zip",
     "Extensions acceptées pour les documents hébergés par le portail"),
    ("cms_documents_taille_max_mo", "200", "Taille maximale d'un document hébergé, en mégaoctets"),
    ("cms_documents_quota_mo", "0", "Volume total alloué aux documents hébergés, en mégaoctets (0 : sans plafond)"),
    ("nouveautes_mois", "3", "Durée pendant laquelle un document reste une nouveauté, en mois"),
    ("recherche_phonetique_active", "1", "La recherche complète ses résultats par la phonétique"),
    ("recherche_phonetique_seuil", "20", "Nombre de résultats sous lequel la phonétique complète la recherche"),
    ("suggestions_achat_actives", "1", "Le lecteur connecté peut déposer une suggestion d'achat"),
    ("reservation_exemplaire_active", "1", "Le lecteur peut réserver un exemplaire précis en plus du titre"),
    ("reservation_choix_retrait", "1", "Le lecteur choisit sa bibliothèque de retrait"),
    ("lettre_information_active", "1", "Le lecteur peut s'abonner à la lettre d'information"),
    ("historique_prets_actif", "1", "Le lecteur consulte l'historique de ses prêts"),
    ("accessibilite_mode_actif", "1", "Le portail propose le mode d'affichage adapté"),
    ("version_allegee_active", "1", "Le portail propose la version allégée à bas débit"),
    ("carte_services_active", "1", "La carte du réseau propose le filtre par service"),
    ("agenda_commentaires_actifs", "1", "Le lecteur peut commenter un événement, après modération"),
    ("agenda_champs_obligatoires", "nom,email", "Champs obligatoires par défaut à l'inscription"),
    ("pwa_notifications_actives", "1", "L'application mobile propose les notifications"),
    ("web_push_contact", "", "Adresse de contact transmise aux services de notification"),
    ("web_push_hotes", "fcm.googleapis.com,updates.push.services.mozilla.com,push.services.mozilla.com,push.apple.com,notify.windows.com",
     "Services de notification auxquels le serveur accepte d'écrire"),
    ("alertes_echeance_jours", "7", "Nombre de jours avant l'échéance où un prêt s'affiche en alerte sur l'accueil"),
    ("prolongation_retard_interdite", "0", "Un prêt en retard ne se prolonge pas depuis le compte"),
    ("prolongation_reservation_interdite", "1", "Un prêt réservé par un autre lecteur ne se prolonge pas depuis le compte"),
    ("portail_fuseau", "Europe/Paris", "Fuseau horaire du réseau"),
    ("apidae_url_recherche", "", "Adresse de recherche de l'API de lecture APIDAE"),
    ("apidae_projet_id", "", "Identifiant du projet APIDAE"),
    ("apidae_cle_api", "", "Clé d'API du projet APIDAE"),
    ("apidae_selection_id", "", "Identifiant de la sélection APIDAE à importer"),
    ("apidae_url_ecriture", "", "Adresse de dépôt pour l'export vers APIDAE"),
    ("apidae_jeton_ecriture", "", "Jeton d'accès à l'API d'écriture APIDAE"),
    ("entete_disposition", "gauche", "Position du logo dans l'en-tête du portail : gauche, centre ou droite"),
    ("accueil_disposition", "recherche,blocs,articles,nouveautes,carte", "Ordre des sections de l'accueil du portail"),
]

REFERENTIELS_AGENDA = [
    ("categorie", "animation", "Animation"), ("categorie", "formation", "Formation"),
    ("categorie", "atelier", "Atelier"), ("categorie", "exposition", "Exposition"),
    ("categorie", "spectacle", "Spectacle"), ("categorie", "rencontre", "Rencontre"),
    ("categorie", "autre", "Autre"),
    ("public", "tout_public", "Tout public"), ("public", "enfants", "Enfants"),
    ("public", "ados", "Adolescents"), ("public", "adultes", "Adultes"),
    ("public", "familles", "Familles"), ("public", "professionnels", "Professionnels"),
    ("duree", "60", "Moins d'une heure"), ("duree", "120", "Moins de deux heures"), ("duree", "240", "Une demi-journée au plus"),
    ("tranche_age", "moins_6", "Moins de 6 ans"), ("tranche_age", "6_11", "6 à 11 ans"),
    ("tranche_age", "12_17", "12 à 17 ans"), ("tranche_age", "18_64", "18 à 64 ans"),
    ("tranche_age", "65_plus", "65 ans et plus"),
    ("champ_inscription", "nom", "Nom"), ("champ_inscription", "prenom", "Prénom"),
    ("champ_inscription", "tranche_age", "Tranche d'âge"), ("champ_inscription", "telephone", "Téléphone"),
    ("champ_inscription", "email", "Courriel"),
]

MODULES_APPLICATION = [
    ("catalogue", "Catalogue", "/catalogue", "Search", 1),
    ("compte", "Mon compte", "/mon-compte", "User", 2),
    ("agenda", "Agenda", "/agenda", "Calendar", 3),
    ("ressources", "Ressources numériques", "/ressources-en-ligne", "MonitorSmartphone", 4),
    ("actualites", "Actualités", "/actualites", "Newspaper", 5),
    ("bibliotheques", "Bibliothèques", "/bibliotheque", "MapPin", 6),
]

TYPES_ALERTE = [
    ("retard", "Documents en retard", 1),
    ("echeance", "Échéance d'un prêt", 2),
    ("resa_disponible", "Réservation disponible", 3),
    ("abonnement_expire", "Fin d'abonnement", 4),
    ("nouveautes", "Nouveautés selon mes alertes", 5),
]

GABARITS = [
    ("standard", "Colonne de lecture avec sommaire", 896, 1, 1),
    ("large", "Pleine largeur", 1200, 0, 2),
    ("etroit", "Colonne étroite sans sommaire", 720, 0, 3),
]

# Exemples proposés à l'administrateur, éteints tant qu'il ne les a pas vérifiés.
LIENS_ENRICHISSEMENT = [
    ("Avis sur Babelio", "https://www.babelio.com/resrecherche.php?Recherche={titre_auteur}", "monographie,texte_imprime", 1),
    ("Fiche sur Allociné", "https://www.allocine.fr/rechercher/?q={titre}", "dvd,video", 2),
]


def _slug_site(nom, identifiant) -> str:
    import re
    import unicodedata
    plat = unicodedata.normalize("NFKD", nom or "").encode("ascii", "ignore").decode().lower()
    return (re.sub(r"[^a-z0-9]+", "-", plat).strip("-") or "bibliotheque")[:120] + f"-{identifiant}"


def _indexer_phonetique():
    """Calcule une fois les clés phonétiques des notices déjà indexées."""
    import search_sync
    from db import get_db_connection
    conn = get_db_connection()
    try:
        cur = conn.cursor(dictionary=True)
        codes = list(search_sync.ZONES_PHONETIQUES)
        marques = ",".join(["%s"] * len(codes))
        cur.execute(f"""SELECT z.notice_id, z.code, sz.code AS sous_zone, sz.valeur
                        FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id
                        JOIN notices n ON n.id=z.notice_id
                        WHERE z.code IN ({marques}) ORDER BY z.notice_id""", codes)
        notices = {}
        for ligne in cur.fetchall():
            notices.setdefault(ligne["notice_id"], {}).setdefault(ligne["code"], []).append(
                (ligne["sous_zone"], ligne["valeur"]))
        documents = [{"id": nid, "_phonetique": search_sync.cle_phonetique_notice(zones)}
                     for nid, zones in notices.items()]
        index = search_sync.get_index()
        for debut in range(0, len(documents), 1000):
            index.update_documents(documents[debut:debut + 1000])
        cur.execute("UPDATE parametres_globaux SET valeur='oui' WHERE cle='phonetique_indexee'")
        conn.commit()
    except Exception as souci:
        print(f"Clés phonétiques : indexation reportée au prochain démarrage ({souci})")
        cur = conn.cursor()
        cur.execute("DELETE FROM parametres_globaux WHERE cle='phonetique_indexee'")
        conn.commit()
    finally:
        conn.close()


def appliquer(conn):
    cur = conn.cursor()
    for instruction in TABLES:
        cur.execute(instruction)

    for colonne, definition in [
        ("heure_debut", "TIME NULL"), ("heure_fin", "TIME NULL"),
        ("masque_mobile", "TINYINT(1) NOT NULL DEFAULT 0"),
        ("masque_tablette", "TINYINT(1) NOT NULL DEFAULT 0"),
        ("masque_ordinateur", "TINYINT(1) NOT NULL DEFAULT 0"),
    ]:
        _ajouter(cur, "blocs_contenu", colonne, definition)
    for colonne, definition in [
        ("gabarit", "VARCHAR(40) NOT NULL DEFAULT 'standard'"),
        ("masque_mobile", "TINYINT(1) NOT NULL DEFAULT 0"),
    ]:
        _ajouter(cur, "pages_nav", colonne, definition)

    _ajouter(cur, "reservations", "exemplaire_demande_id", "INT NULL")
    _ajouter(cur, "opac_champs_notice", "rebond", "TINYINT(1) NOT NULL DEFAULT 0")
    _ajouter(cur, "acq_suggestions", "lien_externe", "VARCHAR(1000) NULL")

    for colonne, definition in [
        ("date_ouverture_inscriptions", "DATETIME NULL"),
        ("date_cloture_inscriptions", "DATETIME NULL"),
        ("inscription_active", "TINYINT(1) NOT NULL DEFAULT 1"),
        ("champs_obligatoires", "VARCHAR(255) NULL"),
        ("commentaires_actifs", "TINYINT(1) NOT NULL DEFAULT 1"),
        ("apidae_id", "VARCHAR(60) NULL"),
    ]:
        _ajouter(cur, "ac_evenements", colonne, definition)
    for colonne, definition in [
        ("prenom", "VARCHAR(120) DEFAULT ''"),
        ("tranche_age", "VARCHAR(60) DEFAULT ''"),
        ("numero_carte", "VARCHAR(40) DEFAULT ''"),
        ("carte_a_verifier", "TINYINT(1) NOT NULL DEFAULT 0"),
    ]:
        _ajouter(cur, "ac_inscriptions", colonne, definition)
    _enum_ajouter(cur, "notification_log", "canal", ["push"])
    _enum_vers_texte(cur, "ac_evenements", "categorie")
    _enum_vers_texte(cur, "ac_evenements", "public_cible")

    for cle, valeur, description in PARAMETRES:
        cur.execute("INSERT IGNORE INTO parametres_globaux (cle, valeur, description) VALUES (%s,%s,%s)",
                    (cle, valeur, description))
    for ordre, (famille, code, libelle) in enumerate(REFERENTIELS_AGENDA):
        cur.execute("INSERT IGNORE INTO ac_referentiels (famille, code, libelle, ordre) VALUES (%s,%s,%s,%s)",
                    (famille, code, libelle, ordre))
    # Page système des articles : l'administrateur peut la masquer ou la déplacer dans Pages.
    cur.execute("INSERT IGNORE INTO pages_nav (type, slug, titre, ordre) VALUES ('builtin','actualites','Actualités',5)")
    for code, libelle, chemin, icone, ordre in MODULES_APPLICATION:
        cur.execute("INSERT IGNORE INTO pwa_modules (code, libelle, chemin, icone, ordre) VALUES (%s,%s,%s,%s,%s)",
                    (code, libelle, chemin, icone, ordre))
    for code, libelle, ordre in TYPES_ALERTE:
        cur.execute("INSERT IGNORE INTO portail_alertes_types (code, libelle, ordre) VALUES (%s,%s,%s)",
                    (code, libelle, ordre))
    for code, libelle, largeur, sommaire, ordre in GABARITS:
        cur.execute("INSERT IGNORE INTO portail_gabarits (code, libelle, largeur_max, avec_sommaire, ordre) "
                    "VALUES (%s,%s,%s,%s,%s)", (code, libelle, largeur, sommaire, ordre))

    cur.execute("SELECT COUNT(*) FROM enrichissement_liens")
    if cur.fetchone()[0] == 0:
        for libelle, modele, types, ordre in LIENS_ENRICHISSEMENT:
            cur.execute("INSERT INTO enrichissement_liens (libelle, url_modele, types_doc, ordre, actif) "
                        "VALUES (%s,%s,%s,%s,0)", (libelle, modele, types, ordre))

    # Les rebonds naissent sur les champs où le lecteur en attend un.
    cur.execute("SELECT COUNT(*) FROM opac_champs_notice WHERE rebond=1")
    if cur.fetchone()[0] == 0:
        cur.execute("UPDATE opac_champs_notice SET rebond=1 "
                    "WHERE zone_code IN ('700','701','702','710','606','607','225','676','686') "
                    "OR (zone_code='210' AND sous_zone_code='c')")

    # Une page d'accueil pour chaque bibliothèque, à une adresse stable.
    cur.execute("SELECT s.id, s.nom FROM sites s LEFT JOIN sites_portail p ON p.site_id=s.id "
                "WHERE p.site_id IS NULL")
    for identifiant, nom in cur.fetchall():
        cur.execute("INSERT IGNORE INTO sites_portail (site_id, slug) VALUES (%s,%s)",
                    (identifiant, _slug_site(nom, identifiant)))
    conn.commit()

    # Le genre (zone de forme 608, que le prêt numérique alimente) est un filtre public.
    cur.execute("INSERT IGNORE INTO search_facets (zone_code, sous_zone_code, label, facet_key, position, actif) "
                "VALUES ('608','a','Genre','genre',6,1)")
    conn.commit()

    # Réglage de l'index, puis une seule fois les clés phonétiques des notices déjà
    # indexées. Plusieurs processus démarrent ensemble : le premier inséré s'en charge.
    try:
        import search_sync
        cur.execute("SELECT zone_code, sous_zone_code, facet_key, actif FROM search_facets")
        search_sync.configure_index([
            {"zone_code": z, "sous_zone_code": s, "facet_key": k, "actif": a} for z, s, k, a in cur.fetchall()])
        cur.execute("INSERT IGNORE INTO parametres_globaux (cle, valeur, description) "
                    "VALUES ('phonetique_indexee','en_cours','Clés phonétiques calculées sur les notices existantes')")
        premier = cur.rowcount == 1
        conn.commit()
        if premier:
            threading.Thread(target=_indexer_phonetique, daemon=True).start()
    except Exception as souci:
        print(f"Réglage du moteur de recherche reporté ({souci})")
    cur.close()
    print("Portail documentaire et application mobile : schéma OK.")
