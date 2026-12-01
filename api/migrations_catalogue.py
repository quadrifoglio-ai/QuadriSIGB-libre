"""Migrations du catalogue, des acquisitions et des collections.

Tout est additif et rejouable : le dictionnaire de données dit ce qui manque, rien
n'est retiré, et une base ancienne qui porte d'autres valeurs d'ENUM ne gêne pas.
"""
from __future__ import annotations

import json

COLONNES = {
    "acq_fournisseurs": {"type_fournisseur": "VARCHAR(40) NULL"},
    "acq_commandes": {
        "engagement": "VARCHAR(60) NULL",
        "exercice": "INT NULL",
        "enveloppe_id": "INT NULL",
    },
    "acq_lignes_commande": {
        "section": "VARCHAR(100) NULL",
        "etat_fournisseur": "VARCHAR(40) NULL",
        "motif_annulation": "VARCHAR(255) NULL",
        "quantite_en_sus": "INT NOT NULL DEFAULT 0",
        "date_relance": "DATE NULL",
        "nb_relances": "INT NOT NULL DEFAULT 0",
    },
    "acq_notices": {"genre": "VARCHAR(100) NULL", "section": "VARCHAR(100) NULL"},
    "acq_suggestions": {"notice_id": "INT NULL", "notice_creee": "TINYINT(1) NOT NULL DEFAULT 0"},
    "catalog_sources": {"zones_ecartees": "VARCHAR(255) NULL"},
    "exemplaires": {
        "fournisseur_id": "INT NULL",
        "enveloppe_id": "INT NULL",
        "acq_ligne_id": "INT NULL",
    },
    "grilles": {"exemplaire_template_id": "INT NULL"},
    "grille_sous_zones": {
        "valeur_defaut": "VARCHAR(255) NULL",
        "liste_valeurs": "TEXT NULL",
        "liste_fermee": "TINYINT(1) NOT NULL DEFAULT 0",
    },
    "materiel_items": {"notice_id": "INT NULL"},
    "materiel_reservations": {"site_destinataire_id": "INT NULL"},
    "periodiques_abonnements": {"enveloppe_id": "INT NULL", "montant_annuel": "DECIMAL(10,2) NULL"},
    "periodiques_numeros": {"couverture_url": "VARCHAR(500) NULL"},
}

TABLES = [
    # L'écran et les routes des modèles d'exemplaire existaient sans leur table.
    """CREATE TABLE IF NOT EXISTS exemplaire_templates (
        id INT AUTO_INCREMENT PRIMARY KEY,
        nom VARCHAR(120) NOT NULL,
        cote VARCHAR(100) NULL,
        localisation VARCHAR(100) NULL,
        section VARCHAR(100) NULL,
        type_doc VARCHAR(40) NULL,
        pret_possible TINYINT(1) DEFAULT 1,
        reservable TINYINT(1) DEFAULT 1,
        note TEXT NULL,
        note_interne TEXT NULL,
        created_at DATETIME NOT NULL DEFAULT NOW()
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS acq_valeurs (
        famille VARCHAR(40) NOT NULL,
        code VARCHAR(40) NOT NULL,
        libelle VARCHAR(120) NOT NULL,
        position INT NOT NULL DEFAULT 0,
        actif TINYINT(1) NOT NULL DEFAULT 1,
        PRIMARY KEY (famille, code)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS acq_anomalies (
        id INT AUTO_INCREMENT PRIMARY KEY,
        ligne_id INT NOT NULL,
        nature VARCHAR(40) NOT NULL,
        quantite INT NOT NULL DEFAULT 1,
        commentaire VARCHAR(500) NULL,
        statut VARCHAR(20) NOT NULL DEFAULT 'ouverte',
        created_by VARCHAR(100) NULL,
        created_at DATETIME NOT NULL DEFAULT NOW(),
        INDEX idx_ligne (ligne_id),
        FOREIGN KEY (ligne_id) REFERENCES acq_lignes_commande(id) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS acq_relances (
        id INT AUTO_INCREMENT PRIMARY KEY,
        fournisseur_id INT NOT NULL,
        site_id INT NULL,
        canal VARCHAR(20) NOT NULL,
        destinataire VARCHAR(200) NULL,
        objet VARCHAR(255) NOT NULL,
        corps TEXT NOT NULL,
        nb_lignes INT NOT NULL DEFAULT 0,
        created_by VARCHAR(100) NULL,
        created_at DATETIME NOT NULL DEFAULT NOW(),
        INDEX idx_fournisseur (fournisseur_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS acq_modeles_document (
        id INT AUTO_INCREMENT PRIMARY KEY,
        type_document VARCHAR(30) NOT NULL,
        site_id INT NULL,
        police VARCHAR(20) NOT NULL DEFAULT 'helvetica',
        taille INT NOT NULL DEFAULT 9,
        couleur VARCHAR(7) NOT NULL DEFAULT '#0F2A3D',
        entete TEXT NULL,
        pied TEXT NULL,
        colonnes TEXT NULL,
        tri VARCHAR(20) NOT NULL DEFAULT 'titre',
        logo MEDIUMBLOB NULL,
        logo_mime VARCHAR(40) NULL,
        updated_at DATETIME NOT NULL DEFAULT NOW() ON UPDATE NOW(),
        UNIQUE KEY uq_type_site (type_document, site_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS import_profils (
        id INT AUTO_INCREMENT PRIMARY KEY,
        code VARCHAR(40) NOT NULL UNIQUE,
        nom VARCHAR(120) NOT NULL,
        description TEXT NULL,
        format VARCHAR(20) NOT NULL DEFAULT 'unimarc',
        separateur VARCHAR(4) NOT NULL DEFAULT ';',
        encodage VARCHAR(20) NOT NULL DEFAULT 'utf-8',
        type_doc VARCHAR(40) NULL,
        colonnes TEXT NULL,
        renommages TEXT NULL,
        zones_ignorees VARCHAR(255) NULL,
        zones_ajoutees TEXT NULL,
        creer_exemplaires TINYINT(1) NOT NULL DEFAULT 0,
        correspondance_995 TEXT NULL,
        correspondance_valeurs TEXT NULL,
        site_id INT NULL,
        fonds_id INT NULL,
        statut_exemplaire VARCHAR(40) NULL,
        doublon VARCHAR(20) NOT NULL DEFAULT 'none',
        criteres_doublon VARCHAR(120) NULL,
        lier_autorites TINYINT(1) NOT NULL DEFAULT 0,
        zones_protegees VARCHAR(255) NULL,
        url_notice VARCHAR(500) NULL,
        est_depot TINYINT(1) NOT NULL DEFAULT 0,
        actif TINYINT(1) NOT NULL DEFAULT 1,
        systeme TINYINT(1) NOT NULL DEFAULT 0,
        created_at DATETIME NOT NULL DEFAULT NOW()
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS import_rapports (
        id INT AUTO_INCREMENT PRIMARY KEY,
        profil_id INT NULL,
        profil_nom VARCHAR(120) NULL,
        fichier VARCHAR(255) NULL,
        site_id INT NULL,
        total INT NOT NULL DEFAULT 0,
        importees INT NOT NULL DEFAULT 0,
        remplacees INT NOT NULL DEFAULT 0,
        ignorees INT NOT NULL DEFAULT 0,
        erreurs INT NOT NULL DEFAULT 0,
        exemplaires INT NOT NULL DEFAULT 0,
        autorites INT NOT NULL DEFAULT 0,
        created_by VARCHAR(100) NULL,
        created_at DATETIME NOT NULL DEFAULT NOW()
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS import_rapport_lignes (
        id BIGINT AUTO_INCREMENT PRIMARY KEY,
        rapport_id INT NOT NULL,
        rang INT NOT NULL,
        titre VARCHAR(255) NULL,
        resultat VARCHAR(20) NOT NULL,
        notice_id INT NULL,
        motif VARCHAR(500) NULL,
        INDEX idx_rapport (rapport_id),
        FOREIGN KEY (rapport_id) REFERENCES import_rapports(id) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS depots_externes (
        id INT AUTO_INCREMENT PRIMARY KEY,
        nom VARCHAR(160) NOT NULL,
        site_id INT NOT NULL,
        fonds_id INT NULL,
        profil_id INT NULL,
        date_arrivee DATE NULL,
        date_retour_prevue DATE NULL,
        statut VARCHAR(20) NOT NULL DEFAULT 'en_cours',
        note TEXT NULL,
        created_by VARCHAR(100) NULL,
        created_at DATETIME NOT NULL DEFAULT NOW()
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS depot_exemplaires (
        id INT AUTO_INCREMENT PRIMARY KEY,
        depot_id INT NOT NULL,
        exemplaire_id INT NULL,
        code_barres VARCHAR(100) NULL,
        titre VARCHAR(255) NULL,
        statut VARCHAR(20) NOT NULL DEFAULT 'en_depot',
        date_retour DATE NULL,
        UNIQUE KEY uq_depot_ex (depot_id, exemplaire_id),
        INDEX idx_depot (depot_id),
        FOREIGN KEY (depot_id) REFERENCES depots_externes(id) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS materiel_contenus (
        id INT AUTO_INCREMENT PRIMARY KEY,
        item_id INT NOT NULL,
        notice_id INT NOT NULL,
        quantite INT NOT NULL DEFAULT 1,
        position INT NOT NULL DEFAULT 0,
        UNIQUE KEY uq_item_notice (item_id, notice_id),
        FOREIGN KEY (item_id) REFERENCES materiel_items(id) ON DELETE CASCADE,
        FOREIGN KEY (notice_id) REFERENCES notices(id) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS periodiques_non_parutions (
        id INT AUTO_INCREMENT PRIMARY KEY,
        abonnement_id INT NOT NULL,
        date_debut DATE NOT NULL,
        date_fin DATE NOT NULL,
        motif VARCHAR(255) NULL,
        INDEX idx_abo (abonnement_id),
        FOREIGN KEY (abonnement_id) REFERENCES periodiques_abonnements(id) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS periodiques_articles (
        id INT AUTO_INCREMENT PRIMARY KEY,
        numero_id INT NOT NULL,
        notice_id INT NOT NULL,
        pages VARCHAR(40) NULL,
        created_at DATETIME NOT NULL DEFAULT NOW(),
        INDEX idx_numero (numero_id),
        FOREIGN KEY (numero_id) REFERENCES periodiques_numeros(id) ON DELETE CASCADE,
        FOREIGN KEY (notice_id) REFERENCES notices(id) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS traitements_recurrents (
        id INT AUTO_INCREMENT PRIMARY KEY,
        user_id INT NOT NULL,
        panier_id INT NOT NULL,
        libelle VARCHAR(160) NOT NULL,
        action VARCHAR(60) NOT NULL,
        params TEXT NULL,
        frequence VARCHAR(20) NOT NULL DEFAULT 'mensuelle',
        prochaine_execution DATETIME NOT NULL,
        derniere_execution DATETIME NULL,
        dernier_resultat VARCHAR(255) NULL,
        actif TINYINT(1) NOT NULL DEFAULT 1,
        created_at DATETIME NOT NULL DEFAULT NOW(),
        INDEX idx_due (actif, prochaine_execution)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS recolement_campagnes (
        id INT AUTO_INCREMENT PRIMARY KEY,
        libelle VARCHAR(160) NOT NULL,
        site_id INT NULL,
        statut_absent VARCHAR(40) NOT NULL,
        genre VARCHAR(20) NOT NULL DEFAULT 'physique',
        criteres TEXT NULL,
        created_by VARCHAR(100) NULL,
        created_at DATETIME NOT NULL DEFAULT NOW(),
        cloturee_le DATETIME NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS recolement_absences (
        id INT AUTO_INCREMENT PRIMARY KEY,
        campagne_id INT NOT NULL,
        exemplaire_id INT NOT NULL,
        statut_precedent VARCHAR(40) NOT NULL,
        date_absence DATE NOT NULL,
        date_levee DATETIME NULL,
        levee_par VARCHAR(40) NULL,
        UNIQUE KEY uq_campagne_ex (campagne_id, exemplaire_id),
        INDEX idx_ex (exemplaire_id, date_levee),
        FOREIGN KEY (campagne_id) REFERENCES recolement_campagnes(id) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS stats_historique_mensuel (
        annee INT NOT NULL,
        mois INT NOT NULL,
        site_id INT NOT NULL DEFAULT 0,
        section VARCHAR(100) NOT NULL DEFAULT '',
        mesure VARCHAR(30) NOT NULL,
        valeur BIGINT NOT NULL DEFAULT 0,
        calcule_le DATETIME NOT NULL DEFAULT NOW() ON UPDATE NOW(),
        PRIMARY KEY (annee, mois, site_id, section, mesure)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS stats_historique_type (
        annee INT NOT NULL,
        mois INT NOT NULL,
        site_id INT NOT NULL DEFAULT 0,
        section VARCHAR(100) NOT NULL DEFAULT '',
        type_doc VARCHAR(40) NOT NULL DEFAULT '',
        mesure VARCHAR(30) NOT NULL,
        valeur BIGINT NOT NULL DEFAULT 0,
        calcule_le DATETIME NOT NULL DEFAULT NOW() ON UPDATE NOW(),
        PRIMARY KEY (annee, mois, site_id, section, type_doc, mesure)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
]

VALEURS_ACQ = {
    "type_fournisseur": [("libraire", "Librairie"), ("grossiste", "Grossiste"), ("editeur", "Éditeur"),
                         ("disquaire", "Fournisseur de documents audio et vidéo"),
                         ("agence_abonnement", "Agence d'abonnement"), ("jeux", "Fournisseur de jeux")],
    "etat_fournisseur": [("a_paraitre", "À paraître"), ("en_reimpression", "En réimpression"),
                         ("epuise", "Épuisé"), ("indisponible", "Indisponible chez le fournisseur")],
    "anomalie": [("manquant", "Manquant au colis"), ("non_conforme", "Non conforme à la commande"),
                 ("defectueux", "Défectueux"), ("quantite", "Écart de quantité")],
    "motif_annulation": [("epuise", "Titre épuisé"), ("abandon", "Achat abandonné"),
                         ("doublon", "Déjà présent au catalogue"), ("budget", "Crédits insuffisants")],
}

STATUTS_DESHERBAGE = [("a_donner", "À donner"), ("a_vendre", "À vendre"), ("a_pilonner", "À pilonner"),
                      ("absent_recolement", "Absent du récolement")]

PARAMETRES = [
    ("acq_statut_apres_reception", "en_traitement", "Statut donné à l'exemplaire à sa réception"),
    ("acq_notice_au_catalogue", "commande", "Entrée au catalogue de la notice commandée : commande ou reception"),
    ("acq_suggestions_validation_restreinte", "0", "Seul un agent doté du droit Acquisitions décide d'une suggestion"),
    ("acq_reservation_depuis_suggestion", "0", "Accepter la suggestion d'un lecteur lui réserve le titre"),
    ("acq_relance_delai", "30", "Jours après l'envoi au-delà desquels une ligne se propose à la relance"),
    ("acq_relance_texte", "Sauf erreur de notre part, les documents suivants ne nous sont pas parvenus. "
                          "Merci de nous indiquer leur date de livraison ou leur indisponibilité.",
     "Texte d'introduction de la lettre de relance"),
    ("import_criteres_doublon", "isbn,titre_auteur", "Critères de doublon à l'import, dans l'ordre d'essai"),
    ("cote_regle", "{classe} {auteur3}", "Règle de proposition automatique de la cote"),
    ("recherche_champs_simple", "", "Champs interrogés par la recherche simple, vide pour tous"),
    ("recherche_raccourcis", "", "Raccourcis de zones de la recherche avancée, au format JSON"),
    ("recherche_phonetique_active", "1", "La recherche complète ses résultats par la phonétique"),
    ("recherche_phonetique_seuil", "20", "Nombre de résultats sous lequel la phonétique complète la recherche"),
]

# Profils livrés : un point de départ que l'établissement ajuste à l'écran. Hors de la 995,
# qui suit la recommandation professionnelle, le fichier réel du fournisseur fait foi.
COLONNES_ARTICLE = {"titre": "200$a", "auteur": "700$a", "resume": "330$a", "periodique": "461$t",
                    "date": "210$d", "theme": "606$a", "issn": "011$a", "numero": "461$v"}
COLONNES_JEU = {"titre": "200$a", "auteur": "700$a", "editeur": "210$c", "annee": "210$d",
                "ean": "073$a", "resume": "330$a", "age": "333$a", "joueurs": "300$a", "duree": "215$a"}
CORRESPONDANCE_995 = {"f": "code_barres", "k": "cote", "e": "section", "b": "site_code", "r": "type_exemplaire",
                      "u": "note", "c": "proprietaire", "s": "localisation_libelle"}

PROFILS = [
    {"code": "unimarc_995", "nom": "Fichier UNIMARC avec exemplaires en 995",
     "description": "Fichier ISO 2709 qui décrit ses exemplaires en zone 995, selon la recommandation professionnelle.",
     "format": "unimarc", "creer_exemplaires": 1, "correspondance_995": CORRESPONDANCE_995},
    {"code": "mda", "nom": "Médiathèque départementale",
     "description": "Dépôt de la médiathèque départementale : notices ISO 2709, exemplaires en 995, regroupés dans un dépôt "
                    "à suivre jusqu'à son retour.",
     "format": "unimarc", "creer_exemplaires": 1, "correspondance_995": CORRESPONDANCE_995, "est_depot": 1,
     "doublon": "isbn", "statut_exemplaire": "disponible"},
    {"code": "gam", "nom": "GAM, documents audio et vidéo",
     "description": "Notices UNIMARC en ISO 2709 reçues du fournisseur.", "format": "unimarc", "doublon": "isbn",
     "type_doc": "document_sonore"},
    {"code": "indexpresse", "nom": "IndexPresse, articles de presse",
     "description": "Références d'articles en fichier tabulé. Ajustez les colonnes à l'en-tête du fichier reçu.",
     "format": "csv", "colonnes": COLONNES_ARTICLE, "type_doc": "periodique"},
    {"code": "libfly", "nom": "Libfly, notices et couvertures",
     "description": "Notices UNIMARC en ISO 2709. Choisissez le format tabulé si le service vous remet un autre fichier.",
     "format": "unimarc", "doublon": "isbn"},
    {"code": "wikiludo", "nom": "WikiLudo, jeux",
     "description": "Fiches de jeux en fichier tabulé. Ajustez les colonnes à l'en-tête du fichier reçu.",
     "format": "csv", "colonnes": COLONNES_JEU, "type_doc": "objet"},
    {"code": "electre", "nom": "Electre, notices",
     "description": "Notices UNIMARC en ISO 2709 téléchargées depuis le service.", "format": "unimarc", "doublon": "isbn"},
]


def _colonnes(cur, table) -> set:
    cur.execute("SELECT column_name FROM information_schema.columns "
                "WHERE table_schema=DATABASE() AND table_name=%s", (table,))
    return {l[0] for l in cur.fetchall()}


def appliquer(conn) -> None:
    cur = conn.cursor()
    for ddl in TABLES:
        cur.execute(ddl)
    for table, ajouts in COLONNES.items():
        presentes = _colonnes(cur, table)
        if not presentes:
            continue
        for nom, definition in ajouts.items():
            if nom not in presentes:
                cur.execute(f"ALTER TABLE {table} ADD COLUMN {nom} {definition}")
    conn.commit()

    for famille, valeurs in VALEURS_ACQ.items():
        for rang, (code, libelle) in enumerate(valeurs):
            cur.execute("INSERT IGNORE INTO acq_valeurs (famille, code, libelle, position) VALUES (%s,%s,%s,%s)",
                        (famille, code, libelle, rang))
    for rang, (code, libelle) in enumerate(STATUTS_DESHERBAGE):
        cur.execute("INSERT IGNORE INTO exemplaire_statuts "
                    "(famille, code, libelle, pretable, reservable, visible_portail, position, systeme, actif) "
                    "VALUES ('statut',%s,%s,0,0,0,%s,0,1)", (code, libelle, 200 + rang))
    for cle, valeur, description in PARAMETRES:
        cur.execute("INSERT IGNORE INTO parametres_globaux (cle, valeur, description) VALUES (%s,%s,%s)",
                    (cle, valeur, description))
    # Une malle se réserve comme un matériel : la catégorie arrive prête à l'emploi.
    cur.execute("SELECT id FROM materiel_categories WHERE nom='Malles thématiques'")
    if not cur.fetchone():
        cur.execute("INSERT INTO materiel_categories (nom, description, duree_pret_defaut, icone) "
                    "VALUES ('Malles thématiques','Outils d''animation réservés par les bibliothèques du réseau, "
                    "jamais par les lecteurs',42,'package')")
    for p in PROFILS:
        cur.execute(
            "INSERT IGNORE INTO import_profils (code, nom, description, format, type_doc, colonnes, creer_exemplaires, "
            "correspondance_995, statut_exemplaire, doublon, est_depot, systeme) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,1)",
            (p["code"], p["nom"], p["description"], p["format"], p.get("type_doc"),
             json.dumps(p["colonnes"], ensure_ascii=False) if p.get("colonnes") else None,
             p.get("creer_exemplaires", 0),
             json.dumps(p["correspondance_995"]) if p.get("correspondance_995") else None,
             p.get("statut_exemplaire"), p.get("doublon", "none"), p.get("est_depot", 0)))
    # Un type de notice ajouté à l'écran entre dans l'ENUM ; les valeurs d'une base ancienne restent.
    cur.execute("""CREATE TABLE IF NOT EXISTS types_notice (
        code VARCHAR(40) PRIMARY KEY,
        libelle VARCHAR(100) NOT NULL,
        position INT NOT NULL DEFAULT 0,
        actif TINYINT(1) NOT NULL DEFAULT 1,
        systeme TINYINT(1) NOT NULL DEFAULT 0
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")
    cur.execute("SELECT column_type FROM information_schema.columns WHERE table_schema=DATABASE() "
                "AND table_name='notices' AND column_name='type_doc'")
    ligne = cur.fetchone()
    if ligne:
        brut = ligne[0].decode() if isinstance(ligne[0], (bytes, bytearray)) else str(ligne[0])
        for rang, code in enumerate(valeurs_enum(brut)):
            cur.execute("INSERT IGNORE INTO types_notice (code, libelle, position, systeme) VALUES (%s,%s,%s,1)",
                        (code, LIBELLES_TYPE.get(code, code.replace("_", " ").capitalize()), rang))
    conn.commit()
    cur.close()
    print("Catalogue, acquisitions et collections OK.")


LIBELLES_TYPE = {
    "monographie": "Monographie", "periodique": "Périodique", "dvd": "DVD", "numerique": "Document numérique",
    "manuscrit": "Manuscrit", "carte": "Carte", "texte_imprime": "Texte imprimé", "musique_notee": "Musique notée",
    "video": "Vidéo", "document_sonore": "Document sonore", "musique": "Musique",
    "ressource_electronique": "Ressource électronique", "multimedia": "Multimédia", "objet": "Objet ou jeu",
}


def valeurs_enum(type_colonne: str) -> list:
    """Valeurs d'une définition `enum('a','b')` lue dans le dictionnaire de données."""
    debut, fin = type_colonne.find("("), type_colonne.rfind(")")
    if debut < 0 or fin < 0 or not type_colonne.lower().startswith("enum"):
        return []
    return [v.strip().strip("'").replace("''", "'") for v in type_colonne[debut + 1:fin].split(",")]
