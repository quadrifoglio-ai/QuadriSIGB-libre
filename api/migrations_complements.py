"""Schéma des compléments : navette, médias des notices, feuille de route, correspondances de reprise.

Instructions additives et idempotentes : une base ancienne garde ce qu'elle porte.
"""
from migrations_portail import _ajouter

TABLES = [
    """CREATE TABLE IF NOT EXISTS retours_imposes (
        id INT AUTO_INCREMENT PRIMARY KEY,
        type_doc VARCHAR(50) NOT NULL,
        site_id INT NOT NULL,
        hors_navette TINYINT(1) NOT NULL DEFAULT 0,
        actif TINYINT(1) NOT NULL DEFAULT 1,
        UNIQUE KEY uq_retour_impose_type (type_doc)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS notice_media_natures (
        code VARCHAR(40) PRIMARY KEY,
        libelle VARCHAR(120) NOT NULL,
        ordre INT NOT NULL DEFAULT 0,
        actif TINYINT(1) NOT NULL DEFAULT 1
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS notice_media_sources (
        id INT AUTO_INCREMENT PRIMARY KEY,
        libelle VARCHAR(120) NOT NULL,
        url_modele VARCHAR(1000) NOT NULL,
        cle_acces TEXT NULL,
        cle_entete VARCHAR(80) NULL,
        chemin_liste VARCHAR(200) NULL,
        champ_url VARCHAR(120) NOT NULL DEFAULT 'url',
        champ_titre VARCHAR(120) NULL,
        champ_nature VARCHAR(120) NULL,
        nature_defaut VARCHAR(40) NOT NULL DEFAULT 'video',
        delai_secondes INT NOT NULL DEFAULT 6,
        actif TINYINT(1) NOT NULL DEFAULT 1,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS notice_medias (
        id INT AUTO_INCREMENT PRIMARY KEY,
        notice_id INT NOT NULL,
        nature VARCHAR(40) NOT NULL,
        titre VARCHAR(300) NULL,
        url VARCHAR(1000) NOT NULL,
        source_id INT NULL,
        visible TINYINT(1) NOT NULL DEFAULT 1,
        ordre INT NOT NULL DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        INDEX idx_notice_medias_notice (notice_id),
        UNIQUE KEY uq_notice_media (notice_id, url(191))
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS feuille_route_entrees (
        id INT AUTO_INCREMENT PRIMARY KEY,
        titre VARCHAR(200) NOT NULL,
        description TEXT NULL,
        horizon VARCHAR(60) NULL,
        etat VARCHAR(60) NULL,
        publiee TINYINT(1) NOT NULL DEFAULT 0,
        ordre INT NOT NULL DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS reprise_correspondances_connecteur (
        logiciel VARCHAR(40) PRIMARY KEY,
        contenu MEDIUMTEXT NOT NULL,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
]

PARAMETRES = [
    ("transit_arrivee_automatique", "0", "L'arrivée d'un transit se clôt sans validation manuelle"),
    ("transit_arrivee_delai_heures", "24", "Heures de route de la navette avant l'arrivée automatique ; 0 : à l'instant du départ"),
    ("feuille_route_etats", "", "États proposés pour une entrée de la feuille de route, un par ligne"),
    ("feuille_route_cadence", "", "Cadence des versions et mode de livraison, publiés avec la feuille de route"),
    ("notice_medias_actif", "1", "Le portail affiche les vidéos, bandes-annonces et extraits des notices"),
]

NATURES = [("video", "Vidéo", 10), ("bande_annonce", "Bande-annonce", 20), ("extrait", "Extrait", 30)]


def appliquer(conn):
    cur = conn.cursor()
    for instruction in TABLES:
        cur.execute(instruction)
    _ajouter(cur, "exemplaires", "site_present_id", "INT NULL")
    _ajouter(cur, "notice_media_sources", "cle_entete", "VARCHAR(80) NULL")
    for cle, valeur, description in PARAMETRES:
        cur.execute("INSERT IGNORE INTO parametres_globaux (cle, valeur, description) VALUES (%s,%s,%s)", (cle, valeur, description))
    cur.execute("SELECT COUNT(*) FROM notice_media_natures")
    if not cur.fetchone()[0]:
        cur.executemany("INSERT INTO notice_media_natures (code, libelle, ordre) VALUES (%s,%s,%s)", NATURES)
    conn.commit()
    cur.close()
    print("Compléments (navette, médias, feuille de route, reprise) OK.")
