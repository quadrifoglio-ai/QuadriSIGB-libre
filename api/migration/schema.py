"""Tables de la console de reprise multi-bases. Migration additive et rejouable.

Les colonnes d'état restent en VARCHAR : une base ancienne ne doit jamais refuser une
valeur nouvelle. Les colonnes ajoutées aux tables du produit sont facultatives et
n'altèrent aucune ligne existante.
"""
from __future__ import annotations

_DEJA_FAIT = {"ok": False}

TABLES = [
    """CREATE TABLE IF NOT EXISTS reprise_bases (
        id INT AUTO_INCREMENT PRIMARY KEY,
        code VARCHAR(32) NOT NULL UNIQUE,
        libelle VARCHAR(200) NOT NULL,
        prefixe VARCHAR(24) NOT NULL UNIQUE,
        logiciel VARCHAR(60) NULL,
        site_id INT NULL,
        ordre INT NOT NULL DEFAULT 100,
        cloturee TINYINT(1) NOT NULL DEFAULT 0,
        paquet_nom VARCHAR(255) NULL,
        paquet_chemin VARCHAR(500) NULL,
        paquet_empreinte VARCHAR(64) NULL,
        paquet_recu_le DATETIME NULL,
        paquet_detruit_le DATETIME NULL,
        manifest LONGTEXT NULL,
        created_at DATETIME DEFAULT NOW()
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS reprise_reglages (
        cle VARCHAR(40) PRIMARY KEY,
        valeur LONGTEXT NOT NULL,
        updated_at DATETIME DEFAULT NOW() ON UPDATE NOW()
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS reprise_correspondances (
        id INT AUTO_INCREMENT PRIMARY KEY,
        base_id INT NOT NULL DEFAULT 0,
        famille VARCHAR(40) NOT NULL,
        valeur_source VARCHAR(190) NOT NULL,
        valeur_cible VARCHAR(190) NOT NULL,
        UNIQUE KEY uq_correspondance (base_id, famille, valeur_source)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS reprise_taches (
        id INT AUTO_INCREMENT PRIMARY KEY,
        base_id INT NULL,
        nature VARCHAR(30) NOT NULL,
        statut VARCHAR(20) NOT NULL DEFAULT 'en_cours',
        etape VARCHAR(40) NULL,
        fait INT NOT NULL DEFAULT 0,
        message TEXT NULL,
        lance_par VARCHAR(100) NULL,
        compte_rendu_id INT NULL,
        debut DATETIME DEFAULT NOW(),
        maj DATETIME DEFAULT NOW(),
        fin DATETIME NULL,
        INDEX idx_statut (statut)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS reprise_comptes_rendus (
        id INT AUTO_INCREMENT PRIMARY KEY,
        base_id INT NOT NULL,
        base_code VARCHAR(32) NOT NULL,
        mode VARCHAR(20) NOT NULL,
        statut VARCHAR(30) NOT NULL DEFAULT 'en_cours',
        lance_par VARCHAR(100) NULL,
        paquet_empreinte VARCHAR(64) NULL,
        volumes LONGTEXT NULL,
        controles LONGTEXT NULL,
        message TEXT NULL,
        debut DATETIME DEFAULT NOW(),
        fin DATETIME NULL,
        INDEX idx_base (base_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS reprise_anomalies (
        id BIGINT AUTO_INCREMENT PRIMARY KEY,
        compte_rendu_id INT NOT NULL,
        base_code VARCHAR(32) NOT NULL,
        nature VARCHAR(20) NOT NULL,
        entite VARCHAR(30) NOT NULL,
        source_id VARCHAR(190) NULL,
        motif_code VARCHAR(40) NOT NULL,
        motif TEXT NOT NULL,
        INDEX idx_cr (compte_rendu_id, nature, entite)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS reprise_collisions (
        id INT AUTO_INCREMENT PRIMARY KEY,
        base_id INT NOT NULL,
        base_code VARCHAR(32) NOT NULL,
        entite VARCHAR(20) NOT NULL,
        valeur VARCHAR(100) NOT NULL,
        source_id VARCHAR(190) NOT NULL,
        cible_id INT NULL,
        base_cible VARCHAR(32) NULL,
        meme_identite TINYINT(1) NULL,
        decision VARCHAR(20) NULL,
        nouvelle_valeur VARCHAR(100) NULL,
        decide_par VARCHAR(100) NULL,
        decide_le DATETIME NULL,
        created_at DATETIME DEFAULT NOW(),
        UNIQUE KEY uq_collision (base_id, entite, source_id),
        INDEX idx_decision (decision)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS reprise_cles_notices (
        cle VARCHAR(190) PRIMARY KEY,
        notice_id INT NOT NULL,
        base_id INT NOT NULL,
        INDEX idx_notice (notice_id),
        INDEX idx_base (base_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS reprise_cache_sources (
        cle VARCHAR(190) PRIMARY KEY,
        contenu LONGTEXT NULL,
        interroge_le DATETIME DEFAULT NOW()
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS reprise_notices_fournisseur (
        cle VARCHAR(190) PRIMARY KEY,
        fichier VARCHAR(255) NULL,
        contenu LONGTEXT NOT NULL,
        charge_le DATETIME DEFAULT NOW()
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS usager_inscriptions (
        id INT AUTO_INCREMENT PRIMARY KEY,
        usager_id INT NOT NULL,
        site_id INT NOT NULL,
        type_abonnement_id INT NULL,
        date_inscription DATE NULL,
        date_expiration DATE NULL,
        origine VARCHAR(32) NULL,
        UNIQUE KEY uq_inscription (usager_id, site_id),
        INDEX idx_site (site_id),
        FOREIGN KEY (usager_id) REFERENCES usagers(id) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
]

# Valeurs de départ des correspondances : semées à la création, puis à l'administrateur.
SEMENCES = {
    "statut_exemplaire": {
        "disponible": "disponible", "en rayon": "disponible", "exclu du pret": "disponible",
        "sorti": "pretee", "en pret": "pretee", "prete": "pretee", "pretee": "pretee",
        "perdu": "perdue", "perdue": "perdue", "manquant": "perdue",
        "pilon": "desherbee", "pilonne": "desherbee", "desherbe": "desherbee", "retire": "desherbee",
        "en traitement": "en_traitement", "en commande": "en_traitement", "en reparation": "en_traitement",
        "en transit": "en_transit", "reserve": "reservee", "reservee": "reservee",
    },
    "sexe": {"1": "Homme", "h": "Homme", "m": "Homme", "2": "Femme", "f": "Femme", "0": ""},
    "type_usager": {"collectivite": "collectivite", "collectivites": "collectivite",
                    "association": "collectivite", "ecole": "collectivite"},
    "actif_lecteur": {"radie": "0", "inactif": "0", "bloque": "0"},
}


def _colonne_absente(cur, table: str, colonne: str) -> bool:
    cur.execute("SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() "
                "AND TABLE_NAME=%s AND COLUMN_NAME=%s", (table, colonne))
    return not cur.fetchone()[0]


def _largeur(cur, table: str, colonne: str) -> int:
    cur.execute("SELECT CHARACTER_MAXIMUM_LENGTH FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() "
                "AND TABLE_NAME=%s AND COLUMN_NAME=%s", (table, colonne))
    ligne = cur.fetchone()
    return int(ligne[0] or 0) if ligne else 0


def assurer(conn) -> None:
    """Crée ce qui manque. Rejouable ; n'interroge la base qu'une fois par processus."""
    if _DEJA_FAIT["ok"]:
        return
    from . import loaders
    loaders.ensure_map_table(conn)
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() "
                "AND TABLE_NAME='reprise_correspondances'")
    a_semer = not cur.fetchone()[0]
    for ddl in TABLES:
        cur.execute(ddl)
    if a_semer:
        for famille, valeurs in SEMENCES.items():
            for source, cible in valeurs.items():
                cur.execute("INSERT IGNORE INTO reprise_correspondances (base_id, famille, valeur_source, valeur_cible) "
                            "VALUES (0,%s,%s,%s)", (famille, source, cible))
    # Un numéro de carte préfixé dépasse vite vingt caractères.
    if 0 < _largeur(cur, "usagers", "numero") < 50:
        cur.execute("SELECT IS_NULLABLE FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() "
                    "AND TABLE_NAME='usagers' AND COLUMN_NAME='numero'")
        nullable = cur.fetchone()[0] == "YES"
        cur.execute(f"ALTER TABLE usagers MODIFY numero VARCHAR(50) {'NULL' if nullable else 'NOT NULL'}")
    if _colonne_absente(cur, "exemplaires", "numero_periodique_id"):
        cur.execute("ALTER TABLE exemplaires ADD COLUMN numero_periodique_id INT NULL, "
                    "ADD INDEX idx_ex_numero_periodique (numero_periodique_id)")
    if _colonne_absente(cur, "autorites", "bnf_verifie_le"):
        cur.execute("ALTER TABLE autorites ADD COLUMN bnf_verifie_le DATETIME NULL")
    conn.commit()
    cur.close()
    _DEJA_FAIT["ok"] = True
