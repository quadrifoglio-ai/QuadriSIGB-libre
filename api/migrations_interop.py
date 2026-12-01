"""Schéma de l'interopérabilité : annuaires, prêt numérique, entités de la transition bibliographique.

Instructions additives et idempotentes : une base ancienne garde ce qu'elle porte, aucune liste
fixe ne remplace les valeurs d'une colonne existante.
"""
import json

from migrations_portail import _ajouter, _enum_vers_texte

TABLES = [
    # Prêts de livres numériques : une ligne par licence demandée au hub, échecs compris.
    """CREATE TABLE IF NOT EXISTS prets_numeriques (
        id INT AUTO_INCREMENT PRIMARY KEY,
        exemplaire_id INT NOT NULL,
        notice_id INT NULL,
        usager_id INT NOT NULL,
        site_id INT NULL,
        ean13 VARCHAR(20) NULL,
        order_line_id VARCHAR(64) NULL,
        reference VARCHAR(64) NOT NULL,
        date_pret DATETIME NOT NULL,
        date_fin DATETIME NOT NULL,
        date_retour DATETIME NULL,
        statut VARCHAR(20) NOT NULL DEFAULT 'en_cours',
        mode VARCHAR(20) NOT NULL DEFAULT 'dilicom',
        acces VARCHAR(20) NULL,
        lien TEXT NULL,
        rendu_par VARCHAR(20) NULL,
        erreur VARCHAR(500) NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        UNIQUE KEY uq_pret_numerique_reference (reference),
        INDEX idx_pret_numerique_usager (usager_id, statut),
        INDEX idx_pret_numerique_exemplaire (exemplaire_id, statut),
        INDEX idx_pret_numerique_fin (statut, date_fin)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    # Groupe de l'annuaire (nom distinctif complet ou nom commun) vers profil nommé d'habilitation.
    """CREATE TABLE IF NOT EXISTS ldap_correspondances (
        id INT AUTO_INCREMENT PRIMARY KEY,
        groupe VARCHAR(500) NOT NULL,
        profil_id INT NOT NULL,
        priorite INT NOT NULL DEFAULT 100,
        actif TINYINT(1) NOT NULL DEFAULT 1,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        INDEX idx_ldap_corr_priorite (actif, priorite),
        CONSTRAINT fk_ldap_corr_profil FOREIGN KEY (profil_id) REFERENCES profils_habilitation(id) ON DELETE CASCADE
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
]

# Profils proposés au premier démarrage, modifiables et supprimables à l'écran des habilitations.
PROFILS = [
    ("administrateur", "Administrateur", "Accès à toutes les fonctions et à tous les réglages du réseau.",
     "admin_general", {}),
    ("catalogueur", "Catalogueur", "Catalogage, autorités, périodiques et acquisitions.",
     "user", {"catalogage": True, "periodiques": True, "acquisitions": True}),
    ("pret_retour", "Prêt et retour", "Guichet de prêt, de retour et de réservation, inscription des lecteurs.",
     "user", {"circulation": True, "usagers": True}),
    ("regisseur", "Régisseur", "Guichet de prêt, encaissement des cotisations et des amendes, fiches des lecteurs.",
     "user", {"circulation": True, "usagers": True}),
    ("benevole", "Bénévole", "Prêt, retour et réservation au guichet de sa bibliothèque.",
     "user", {"circulation": True}),
]


def appliquer(conn):
    from services import annuaire_ldap, pnb_prets
    cur = conn.cursor()
    cur.execute(TABLES[0])
    # Le profil nommé doit exister avant la correspondance qui le désigne.
    cur.execute("SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() "
                "AND TABLE_NAME='profils_habilitation'")
    if cur.fetchone()[0]:
        for instruction in TABLES[1:]:
            cur.execute(instruction)
        cur.execute("SELECT COUNT(*) FROM profils_habilitation")
        if not cur.fetchone()[0]:
            for code, nom, description, role, permissions in PROFILS:
                cur.execute("INSERT IGNORE INTO profils_habilitation (code, nom, description, role, permissions, sites_access) "
                            "VALUES (%s,%s,%s,%s,%s,'[]')", (code, nom, description, role, json.dumps(permissions)))
    _ajouter(cur, "utilisateurs", "origine_authentification",
             "VARCHAR(20) NOT NULL DEFAULT 'local' COMMENT 'local : mot de passe du SIGB ; ldap : annuaire'")
    _ajouter(cur, "utilisateurs", "ldap_dn", "VARCHAR(500) NULL COMMENT 'Nom distinctif, pour l''affichage et le journal : ne rattache jamais'")
    _ajouter(cur, "usagers", "ldap_dn", "VARCHAR(500) NULL COMMENT 'Nom distinctif, pour l''affichage et le journal : ne rattache jamais'")
    # Identifiant immuable de l'entrée (entryUUID, objectGUID) : seule clé de rattachement,
    # comparée à l'octet près et portée par une seule fiche.
    for table in ("utilisateurs", "usagers"):
        _ajouter(cur, table, "ldap_uid", "VARCHAR(64) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin NULL "
                 "COMMENT 'Identifiant immuable de l''entrée de l''annuaire'")
        cur.execute("SELECT COUNT(*) FROM information_schema.STATISTICS WHERE TABLE_SCHEMA=DATABASE() "
                    "AND TABLE_NAME=%s AND INDEX_NAME='uq_ldap_uid'", (table,))
        if not cur.fetchone()[0]:
            cur.execute(f"ALTER TABLE {table} ADD UNIQUE INDEX uq_ldap_uid (ldap_uid)")
    _ajouter(cur, "utilisateurs", "ldap_synchro_le", "DATETIME NULL COMMENT 'Dernière connexion par l''annuaire'")
    # Entités du modèle LRM sur les autorités Titre uniforme : œuvre ou expression, et pour une
    # expression son œuvre, sa langue, sa forme et sa date. La manifestation est la notice.
    from services.oeuvres import DDL as DDL_NOTICE_OEUVRE
    cur.execute(DDL_NOTICE_OEUVRE)
    _ajouter(cur, "autorites", "entite_lrm", "VARCHAR(20) NULL COMMENT 'oeuvre ou expression (titre uniforme)'")
    _ajouter(cur, "autorites", "oeuvre_id", "INT NULL COMMENT 'Œuvre que réalise cette expression'")
    _ajouter(cur, "autorites", "langue_expression", "VARCHAR(10) NULL")
    _ajouter(cur, "autorites", "forme_oeuvre", "VARCHAR(120) NULL COMMENT 'Forme de l''œuvre ou contenu de l''expression'")
    _ajouter(cur, "autorites", "date_oeuvre", "VARCHAR(40) NULL")
    _ajouter(cur, "autorites", "version_expression", "VARCHAR(120) NULL")
    # Origine du lien : derive et titre_uniforme (calculés), saisi et reprise (décidés, que le
    # recalcul du regroupement ne touche pas). La colonne devient un texte, sans perte.
    _enum_vers_texte(cur, "notice_oeuvre", "source", 20)
    _ajouter(cur, "notice_oeuvre", "expression_id", "INT NULL COMMENT 'Expression que matérialise la notice'")
    _ajouter(cur, "prets_numeriques", "retour_demande_le", "DATETIME NULL COMMENT 'Début du retour en cours chez le hub'")
    _ajouter(cur, "exemplaires", "pnb_order_line_id", "VARCHAR(64) NULL COMMENT 'Ligne de commande du hub de prêt numérique'")
    _ajouter(cur, "exemplaires", "pnb_prets_restants", "INT NULL COMMENT 'Crédit de prêts restant sur la licence'")
    _ajouter(cur, "exemplaires", "pnb_fin_droits", "DATE NULL COMMENT 'Fin des droits de prêt de la licence'")
    _ajouter(cur, "exemplaires", "pnb_gln_distributeur", "VARCHAR(20) NULL COMMENT 'GLN du distributeur du titre'")
    for cle, valeur, description in annuaire_ldap.PARAMETRES + pnb_prets.PARAMETRES:
        cur.execute("INSERT IGNORE INTO parametres_globaux (cle, valeur, description) VALUES (%s,%s,%s)",
                    (cle, valeur, description))
    # Secrets du hub Dilicom et du compte de service : chiffrés sur place, liés à leur usage, sans
    # perte. Une valeur en clair ou chiffrée à l'ancien format est convertie ; la passe se rejoue.
    from services import pnb_service
    for cle in ("pnb_password", "ldap_bind_password"):
        if pnb_service.lier_secret_stocke(cur, cle):
            print(f"Secret {cle} chiffré au repos, lié à son usage.")
    conn.commit()
    cur.close()
    print("Interopérabilité (annuaire, prêt numérique) OK.")
