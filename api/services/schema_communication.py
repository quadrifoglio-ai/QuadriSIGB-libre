"""Schéma de la communication avec les lecteurs et des compléments de circulation.

Toutes les migrations sont additives et rejouables. Les colonnes ENUM reçoivent les
valeurs manquantes sans jamais perdre celles que la base porte déjà : les bases anciennes
diffèrent du CREATE TABLE d'origine.
"""
from __future__ import annotations

TABLES = [
    """CREATE TABLE IF NOT EXISTS usager_responsables (
        id INT AUTO_INCREMENT PRIMARY KEY,
        usager_id INT NOT NULL,
        responsable_id INT NOT NULL,
        lien VARCHAR(60) NULL,
        destinataire_avis TINYINT(1) NOT NULL DEFAULT 1,
        created_at DATETIME DEFAULT NOW(),
        UNIQUE KEY uq_responsable (usager_id, responsable_id),
        INDEX idx_responsable (responsable_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS usager_champs (
        id INT AUTO_INCREMENT PRIMARY KEY,
        code VARCHAR(60) NOT NULL UNIQUE,
        libelle VARCHAR(120) NOT NULL,
        genre VARCHAR(20) NOT NULL DEFAULT 'texte',
        valeurs TEXT NULL,
        obligatoire TINYINT(1) NOT NULL DEFAULT 0,
        visible TINYINT(1) NOT NULL DEFAULT 1,
        onglet VARCHAR(30) NOT NULL DEFAULT 'identite',
        position INT NOT NULL DEFAULT 0,
        systeme TINYINT(1) NOT NULL DEFAULT 0,
        actif TINYINT(1) NOT NULL DEFAULT 1
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS usager_champs_valeurs (
        usager_id INT NOT NULL,
        champ_id INT NOT NULL,
        valeur TEXT NULL,
        PRIMARY KEY (usager_id, champ_id),
        INDEX idx_champ (champ_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS referentiel_csp (
        code VARCHAR(20) PRIMARY KEY,
        libelle VARCHAR(160) NOT NULL,
        position INT NOT NULL DEFAULT 0,
        actif TINYINT(1) NOT NULL DEFAULT 1
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS notification_config_site (
        site_id INT NOT NULL,
        type VARCHAR(30) NOT NULL,
        actif TINYINT(1) NOT NULL DEFAULT 1,
        canal_email TINYINT(1) NOT NULL DEFAULT 1,
        canal_sms TINYINT(1) NOT NULL DEFAULT 0,
        canal_papier TINYINT(1) NOT NULL DEFAULT 0,
        niveaux_relance TEXT NULL,
        jours_avant_expiration INT NULL,
        expediteur_nom VARCHAR(120) NULL,
        expediteur_courriel VARCHAR(190) NULL,
        PRIMARY KEY (site_id, type)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS notification_smtp_config (
        id INT AUTO_INCREMENT PRIMARY KEY,
        connecteur VARCHAR(20) NOT NULL DEFAULT 'environnement',
        hote VARCHAR(190) NULL,
        port INT NULL,
        identifiant VARCHAR(190) NULL,
        secret TEXT NULL,
        expediteur VARCHAR(190) NULL,
        boite_retours_hote VARCHAR(190) NULL,
        boite_retours_identifiant VARCHAR(190) NULL,
        boite_retours_secret TEXT NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS envoi_boite_essai (
        id INT AUTO_INCREMENT PRIMARY KEY,
        canal VARCHAR(10) NOT NULL,
        destinataire VARCHAR(255) NULL,
        expediteur VARCHAR(255) NULL,
        sujet VARCHAR(255) NULL,
        corps MEDIUMTEXT NULL,
        pieces INT NOT NULL DEFAULT 0,
        created_at DATETIME DEFAULT NOW(),
        INDEX idx_date (created_at)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS notification_courriers (
        id INT AUTO_INCREMENT PRIMARY KEY,
        type VARCHAR(30) NOT NULL,
        niveau INT NOT NULL DEFAULT 1,
        usager_id INT NULL,
        site_id INT NULL,
        destinataire_nom VARCHAR(255) NULL,
        adresse VARCHAR(255) NULL,
        code_postal VARCHAR(20) NULL,
        ville VARCHAR(120) NULL,
        corps MEDIUMTEXT NOT NULL,
        statut VARCHAR(20) NOT NULL DEFAULT 'a_imprimer',
        created_at DATETIME DEFAULT NOW(),
        imprime_le DATETIME NULL,
        INDEX idx_statut (statut, site_id),
        INDEX idx_usager (usager_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS rappels_tournees (
        id INT AUTO_INCREMENT PRIMARY KEY,
        site_id INT NULL,
        statut VARCHAR(20) NOT NULL DEFAULT 'preparee',
        origine VARCHAR(20) NOT NULL DEFAULT 'agent',
        cree_par VARCHAR(100) NULL,
        created_at DATETIME DEFAULT NOW(),
        envoyee_le DATETIME NULL,
        INDEX idx_statut (statut)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS rappels_tournee_lignes (
        id INT AUTO_INCREMENT PRIMARY KEY,
        tournee_id INT NOT NULL,
        destinataire_id INT NOT NULL,
        lecteurs TEXT NOT NULL,
        prets TEXT NOT NULL,
        niveau INT NOT NULL,
        site_id INT NULL,
        retenue TINYINT(1) NOT NULL DEFAULT 1,
        statut VARCHAR(20) NOT NULL DEFAULT 'attente',
        INDEX idx_tournee (tournee_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS rappels_derniers (
        id INT AUTO_INCREMENT PRIMARY KEY,
        pret_id INT NOT NULL UNIQUE,
        exemplaire_id INT NOT NULL,
        usager_id INT NULL,
        site_id INT NULL,
        date_rappel DATE NOT NULL,
        reservable_avant TINYINT(1) NULL,
        suggestion_id INT NULL,
        statut VARCHAR(20) NOT NULL DEFAULT 'ouvert',
        INDEX idx_statut (statut),
        INDEX idx_exemplaire (exemplaire_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS mailing_requetes (
        id INT AUTO_INCREMENT PRIMARY KEY,
        titre VARCHAR(160) NOT NULL,
        criteres TEXT NOT NULL,
        site_id INT NULL,
        cree_par VARCHAR(100) NULL,
        created_at DATETIME DEFAULT NOW()
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS mailing_modeles (
        id INT AUTO_INCREMENT PRIMARY KEY,
        titre VARCHAR(160) NOT NULL,
        sujet VARCHAR(255) NOT NULL,
        corps MEDIUMTEXT NOT NULL,
        usage_modele VARCHAR(20) NOT NULL DEFAULT 'tous',
        site_id INT NULL,
        actif TINYINT(1) NOT NULL DEFAULT 1,
        systeme TINYINT(1) NOT NULL DEFAULT 0,
        UNIQUE KEY uq_titre (titre)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS mailing_campagnes (
        id INT AUTO_INCREMENT PRIMARY KEY,
        titre VARCHAR(160) NOT NULL,
        sujet VARCHAR(255) NOT NULL,
        corps MEDIUMTEXT NOT NULL,
        criteres TEXT NOT NULL,
        requete_id INT NULL,
        site_id INT NULL,
        lettre_information TINYINT(1) NOT NULL DEFAULT 1,
        masquer_destinataires TINYINT(1) NOT NULL DEFAULT 1,
        expediteur_libelle VARCHAR(190) NULL,
        statut VARCHAR(20) NOT NULL DEFAULT 'brouillon',
        total INT NOT NULL DEFAULT 0,
        envoyes INT NOT NULL DEFAULT 0,
        erreurs INT NOT NULL DEFAULT 0,
        cree_par VARCHAR(100) NULL,
        created_at DATETIME DEFAULT NOW(),
        lancee_le DATETIME NULL,
        terminee_le DATETIME NULL,
        INDEX idx_statut (statut)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS mailing_pieces (
        id INT AUTO_INCREMENT PRIMARY KEY,
        campagne_id INT NOT NULL,
        fichier VARCHAR(255) NOT NULL,
        type_mime VARCHAR(120) NOT NULL,
        contenu LONGBLOB NOT NULL,
        taille INT NOT NULL,
        en_ligne TINYINT(1) NOT NULL DEFAULT 0,
        INDEX idx_campagne (campagne_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS mailing_destinataires (
        id INT AUTO_INCREMENT PRIMARY KEY,
        campagne_id INT NOT NULL,
        usager_id INT NULL,
        email VARCHAR(255) NOT NULL,
        statut VARCHAR(20) NOT NULL DEFAULT 'attente',
        erreur TEXT NULL,
        envoye_le DATETIME NULL,
        UNIQUE KEY uq_dest (campagne_id, email),
        INDEX idx_statut (campagne_id, statut),
        INDEX idx_usager (usager_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS reservation_alertes (
        id INT AUTO_INCREMENT PRIMARY KEY,
        reservation_id INT NOT NULL,
        exemplaire_id INT NOT NULL,
        notice_id INT NOT NULL,
        site_id INT NULL,
        origine VARCHAR(20) NOT NULL DEFAULT 'agent',
        statut VARCHAR(20) NOT NULL DEFAULT 'a_traiter',
        suite VARCHAR(20) NULL,
        created_at DATETIME DEFAULT NOW(),
        traitee_le DATETIME NULL,
        INDEX idx_statut (statut, site_id)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS reservation_priorites (
        id INT AUTO_INCREMENT PRIMARY KEY,
        critere VARCHAR(30) NOT NULL,
        valeur VARCHAR(120) NULL,
        poids INT NOT NULL DEFAULT 1,
        actif TINYINT(1) NOT NULL DEFAULT 1,
        libelle VARCHAR(160) NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS secours_rapports (
        id INT AUTO_INCREMENT PRIMARY KEY,
        site_id INT NULL,
        agent_login VARCHAR(100) NULL,
        created_at DATETIME DEFAULT NOW(),
        nb_operations INT NOT NULL DEFAULT 0,
        nb_reussies INT NOT NULL DEFAULT 0,
        nb_conflits INT NOT NULL DEFAULT 0,
        detail MEDIUMTEXT NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE IF NOT EXISTS echanges_rapports (
        id INT AUTO_INCREMENT PRIMARY KEY,
        sens VARCHAR(10) NOT NULL,
        objet VARCHAR(80) NOT NULL,
        fichier VARCHAR(255) NULL,
        agent_login VARCHAR(100) NULL,
        site_id INT NULL,
        nb_lignes INT NOT NULL DEFAULT 0,
        nb_reussies INT NOT NULL DEFAULT 0,
        nb_refus INT NOT NULL DEFAULT 0,
        detail MEDIUMTEXT NULL,
        created_at DATETIME DEFAULT NOW(),
        INDEX idx_date (created_at)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
]

COLONNES = {
    "usagers": {
        "accept_courrier": "TINYINT(1) NOT NULL DEFAULT 1",
        "accept_newsletter": "TINYINT(1) NOT NULL DEFAULT 1",
        "sous_tutelle": "TINYINT(1) NOT NULL DEFAULT 0",
        "courriel_invalide_le": "DATETIME NULL",
        "anonymise_le": "DATETIME NULL",
    },
    "notification_config": {
        "bascule_courrier": "TINYINT(1) NOT NULL DEFAULT 1",
    },
    "notification_log": {
        "site_id": "INT NULL",
        "destinataire_id": "INT NULL",
        "sujet": "VARCHAR(255) NULL",
        "campagne_id": "INT NULL",
        "non_distribue_le": "DATETIME NULL",
    },
    "reservations": {
        "priorite_manuelle": "TINYINT(1) NOT NULL DEFAULT 0",
        "suggestion_id": "INT NULL",
    },
    "acq_suggestions": {
        "reservation_demandee": "TINYINT(1) NOT NULL DEFAULT 0",
        "origine": "VARCHAR(30) NULL",
    },
    "exemplaires": {
        "message_circulation": "VARCHAR(500) NULL",
        "depot_site_id": "INT NULL",
        "depot_fin": "DATE NULL",
        "depot_duree_pret_jours": "INT NULL",
    },
    "prets": {
        "secours": "TINYINT(1) NOT NULL DEFAULT 0",
    },
}

# (table, colonne) -> valeurs à ajouter à la liste que la base porte déjà.
ENUMS = {
    ("notification_config", "type"): ["echeance_proche"],
    ("notification_templates", "type"): ["echeance_proche", "liste_emprunts"],
    ("notification_log", "type"): ["echeance_proche", "liste_emprunts", "courriel_lecteur", "mailing"],
    ("notification_log", "statut"): ["a_imprimer", "non_distribue", "ecarte"],
    ("exemplaires", "statut"): ["en_depot"],
}

CSP_INSEE = [
    ("1", "Agriculteurs exploitants"),
    ("2", "Artisans, commerçants et chefs d'entreprise"),
    ("3", "Cadres et professions intellectuelles supérieures"),
    ("4", "Professions intermédiaires"),
    ("5", "Employés"),
    ("6", "Ouvriers"),
    ("7", "Retraités"),
    ("8", "Autres personnes sans activité professionnelle"),
]

# Champs de la fiche déjà portés par la table des lecteurs : l'administrateur règle leur
# obligation, leur présence et leur ordre ; il n'en change ni le code ni le genre.
CHAMPS_SYSTEME = [
    ("date_naissance", "Date de naissance", "identite"), ("email", "Courriel", "identite"),
    ("telephone", "Téléphone", "identite"), ("sexe", "Sexe", "identite"),
    ("csp", "Catégorie socioprofessionnelle", "identite"), ("code_quartier", "Code quartier", "identite"),
    ("adresse", "Adresse", "adresse"), ("complement", "Complément d'adresse", "adresse"),
    ("code_postal", "Code postal", "adresse"), ("ville", "Ville", "adresse"), ("pays", "Pays", "adresse"),
]

PARAMETRES = [
    ("rappels_gestion", "centralisee",
     "Gestion des rappels : centralisee (tout le réseau) ou par_site (chaque bibliothèque pour ses lecteurs)"),
    ("rappels_validation", "false", "Préparer les rappels pour validation par un agent au lieu de les envoyer seuls"),
    ("rappels_regroupement_famille", "false", "Regrouper les rappels d'une famille en un seul message récapitulatif"),
    ("age_majorite", "18", "Âge à partir duquel un lecteur reçoit lui-même ses avis"),
    ("dernier_rappel_non_reservable", "true", "Rendre non réservables les documents d'un dernier rappel"),
    ("dernier_rappel_suggestion_jours", "30", "Jours après un dernier rappel avant la suggestion d'achat automatique (0 : jamais)"),
    ("alerte_deja_emprunte", "false", "Signaler au prêt un document déjà emprunté, pour les lecteurs qui conservent leur historique"),
    ("usager_alerte_renouvellement_jours", "30", "Jours avant l'échéance où le guichet signale un abonnement à renouveler"),
    ("circulation_signal_sonore", "true", "Émettre un signal sonore au guichet lors d'une alerte"),
    ("circulation_secours_duree_jours", "21", "Durée de prêt retenue en mode de secours quand aucune règle ne s'applique"),
    ("rgpd_purge_inactifs_mois", "0", "Mois d'inactivité avant l'anonymisation d'un compte lecteur (0 : jamais)"),
    ("mailing_taille_lot", "50", "Nombre de courriels envoyés par lot de mailing"),
    ("mailing_pause_secondes", "10", "Pause entre deux lots de mailing, en secondes"),
    ("reservation_sur_suggestion", "false", "Permettre au lecteur de réserver un document dès sa suggestion d'achat"),
    ("reservation_anticipee_active", "0", "Réservation d'un titre en commande (1 : autorisée)"),
    ("courrier_police", "Helvetica", "Police des lettres : Helvetica, Times ou Courier"),
    ("courrier_taille", "11", "Taille du texte des lettres, en points"),
    ("courrier_entete", "", "En-tête des lettres ; vide : le nom de l'établissement"),
]

MODELES = [
    ("Inscription à renouveler", "Votre inscription arrive à échéance",
     "<p>Bonjour {{prenom}} {{nom}},</p><p>Votre inscription arrive bientôt à échéance. "
     "Nous vous invitons à la renouveler à l'accueil de votre bibliothèque.</p><p>Cordialement,<br>{{nom_bibliotheque}}</p>", "lecteur"),
    ("Document à rapporter", "Un document vous est réclamé",
     "<p>Bonjour {{prenom}} {{nom}},</p><p>Un document que vous avez emprunté est attendu par un autre lecteur. "
     "Merci de le rapporter dès que possible.</p><p>Cordialement,<br>{{nom_bibliotheque}}</p>", "lecteur"),
    ("Information générale", "Une information de votre bibliothèque",
     "<p>Bonjour {{prenom}},</p><p>Rédigez ici votre message.</p><p>Cordialement,<br>{{nom_bibliotheque}}</p>", "tous"),
]

GABARITS = [
    ("echeance_proche", "email", 1, "Vos documents arrivent à échéance",
     "Bonjour {{prenom}} {{nom}},\n\nLes documents suivants sont à rendre prochainement :\n\n{{liste_documents}}\n\n"
     "Vous pouvez les prolonger depuis votre compte.\n\nCordialement,\n{{nom_bibliotheque}}"),
    ("echeance_proche", "sms", 1, None,
     "{{nom_bibliotheque}} : {{nb_documents}} document(s) à rendre avant le {{date_retour}}."),
    ("echeance_proche", "papier", 1, "Vos documents arrivent à échéance",
     "Bonjour {{prenom}} {{nom}},\n\nLes documents suivants sont à rendre prochainement :\n\n{{liste_documents}}\n\n"
     "Cordialement,\n{{nom_bibliotheque}}"),
    ("retard", "sms", 2, None, "{{nom_bibliotheque}} : 2e rappel, {{nb_documents}} document(s) en retard."),
    ("retard", "sms", 3, None, "{{nom_bibliotheque}} : {{nb_documents}} document(s) en retard important. Merci de nous contacter."),
    ("retard", "papier", 2, "Deuxième rappel",
     "Bonjour {{prenom}} {{nom}},\n\nMalgré notre premier message, les documents suivants restent à rendre :\n\n"
     "{{liste_documents}}\n\nCordialement,\n{{nom_bibliotheque}}"),
    ("retard", "papier", 3, "Dernier rappel",
     "Bonjour {{prenom}} {{nom}},\n\nDernier rappel pour les documents suivants :\n\n{{liste_documents}}\n\n"
     "Sans retour de votre part, leur remplacement vous sera demandé.\n\nCordialement,\n{{nom_bibliotheque}}"),
    ("resa_disponible", "papier", 1, "Votre réservation est disponible",
     "Bonjour {{prenom}} {{nom}},\n\nVotre réservation est disponible :\n{{titre}}\n\n"
     "Elle vous est conservée jusqu'au {{date_expiration_resa}} à {{site_nom}}.\n\nCordialement,\n{{nom_bibliotheque}}"),
    ("liste_emprunts", "email", 1, "La liste de vos emprunts",
     "Bonjour {{prenom}} {{nom}},\n\nVoici vos documents en cours d'emprunt :\n\n{{liste_documents}}\n\nCordialement,\n{{nom_bibliotheque}}"),
    ("liste_emprunts", "sms", 1, None, "{{nom_bibliotheque}} : {{nb_documents}} emprunt(s), prochain retour le {{date_retour}}."),
]


def _enum_union(cur, table: str, colonne: str, ajouts: list) -> None:
    """Ajoute des valeurs à un ENUM sans rien retirer. Une colonne VARCHAR reste telle quelle."""
    cur.execute("SELECT COLUMN_TYPE, IS_NULLABLE, COLUMN_DEFAULT FROM information_schema.COLUMNS "
                "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s AND COLUMN_NAME=%s", (table, colonne))
    ligne = cur.fetchone()
    if not ligne or not str(ligne[0]).lower().startswith("enum("):
        return
    brut = str(ligne[0])
    actuelles = [v.replace("''", "'") for v in brut[5:-1].strip("'").split("','")]
    manquantes = [v for v in ajouts if v not in actuelles]
    if not manquantes:
        return
    liste = ",".join("'" + v.replace("'", "''") + "'" for v in actuelles + manquantes)
    nul = "NULL" if ligne[1] == "YES" else "NOT NULL"
    defaut = ""
    if ligne[2] not in (None, "NULL"):
        defaut = " DEFAULT '" + str(ligne[2]).strip("'") + "'"
    cur.execute(f"ALTER TABLE `{table}` MODIFY `{colonne}` ENUM({liste}) {nul}{defaut}")


def assurer(conn) -> None:
    cur = conn.cursor()
    for instruction in TABLES:
        cur.execute(instruction)
    for table, colonnes in COLONNES.items():
        cur.execute("SELECT COLUMN_NAME FROM information_schema.COLUMNS WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME=%s", (table,))
        presentes = {l[0] for l in cur.fetchall()}
        if not presentes:
            continue
        for nom, definition in colonnes.items():
            if nom not in presentes:
                cur.execute(f"ALTER TABLE `{table}` ADD COLUMN `{nom}` {definition}")
    for (table, colonne), ajouts in ENUMS.items():
        _enum_union(cur, table, colonne, ajouts)
    for cle, valeur, description in PARAMETRES:
        cur.execute("INSERT IGNORE INTO parametres_globaux (cle, valeur, description) VALUES (%s,%s,%s)",
                    (cle, valeur, description))
    for position, (code, libelle) in enumerate(CSP_INSEE, start=1):
        cur.execute("INSERT IGNORE INTO referentiel_csp (code, libelle, position) VALUES (%s,%s,%s)",
                    (code, libelle, position))
    for position, (code, libelle, onglet) in enumerate(CHAMPS_SYSTEME, start=1):
        cur.execute("INSERT IGNORE INTO usager_champs (code, libelle, genre, onglet, position, systeme) "
                    "VALUES (%s,%s,'texte',%s,%s,1)", (code, libelle, onglet, position))
    for titre, sujet, corps, usage in MODELES:
        cur.execute("INSERT IGNORE INTO mailing_modeles (titre, sujet, corps, usage_modele, systeme) "
                    "VALUES (%s,%s,%s,%s,1)", (titre, sujet, corps, usage))
    cur.execute("SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='exemplaire_statuts'")
    if cur.fetchone()[0]:
        cur.execute("INSERT IGNORE INTO exemplaire_statuts (famille, code, libelle, pretable, reservable, visible_portail, position, systeme) "
                    "VALUES ('statut','en_depot','En dépôt',1,1,1,90,1)")
    cur.execute("INSERT IGNORE INTO notification_config (type, actif, canal_email, canal_sms, canal_papier, "
                "jours_avant_expiration) VALUES ('echeance_proche',0,0,1,0,3)")
    for type_, canal, niveau, sujet, corps in GABARITS:
        cur.execute("SELECT COUNT(*) FROM notification_templates WHERE type=%s AND canal=%s AND niveau=%s",
                    (type_, canal, niveau))
        if not cur.fetchone()[0]:
            cur.execute("INSERT INTO notification_templates (type, canal, niveau, sujet, corps) VALUES (%s,%s,%s,%s,%s)",
                        (type_, canal, niveau, sujet, corps))
    conn.commit()
    cur.close()
