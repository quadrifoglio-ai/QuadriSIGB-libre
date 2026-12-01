"""Couche décisionnelle ouverte : vues analytiques.

Aplatissent les données du SIGB, y compris l'UNIMARC (stocké en zones/sous_zones),
en colonnes étiquetées en clair (titre, auteur, sujet, section, tranche d'âge...),
directement exploitables par un outil de BI tiers (Metabase, Apache Superset)
branché en lecture seule, sans connaître les codes UNIMARC.

La logique d'aplatissement est exactement celle du module d'analyse interne
(routers.analyse_router) : on réutilise ses requêtes en version « sans filtre de
date », transformées en vues. Compte de lecture seule limité aux seules vues.
"""

from services.esr_analyse import VUES as VUES_ESR

# Noms de vues -> nom de la fonction SQL du module d'analyse (import différé).
VIEW_BUILDERS = [
    ("v_prets_analyse", "_sql_prets"),
    ("v_retours_analyse", "_sql_retours"),
    ("v_exemplaires_analyse", "_sql_exemplaires"),
    ("v_notices_analyse", "_sql_notices"),
    ("v_reservations_analyse", "_sql_reservations"),
    ("v_usagers_analyse", "_sql_usagers"),
]

# Les usages des ressources électroniques ont leur propre couche, parce que leur
# grain n'est pas celui du prêt : un relevé porte sur un titre et sur un mois.
# Elle est construite en dernier, après les tables des ressources électroniques
# et celles des acquisitions dont elle tire l'imputation budgétaire.
VIEW_NAMES = [v for v, _ in VIEW_BUILDERS] + list(VUES_ESR)


def create_views(conn):
    """(Re)crée les vues analytiques. Idempotent (CREATE OR REPLACE).

    Une vue qui échoue n'interrompt plus les suivantes : la panne est nommée à
    la fin, une fois toutes les autres créées. Une base amputée d'un module
    obtient ainsi le reste de sa couche décisionnelle au lieu de n'en avoir
    aucune, et l'erreur reste visible plutôt que d'être avalée.
    """
    from routers import analyse_router  # import différé (évite le coût au démarrage)
    from services import esr_analyse

    a_creer = []
    for view_name, fn_name in VIEW_BUILDERS:
        sql, params = getattr(analyse_router, fn_name)(None, None)
        if params:
            raise RuntimeError(f"{view_name} : une vue ne peut pas porter de paramètres ({params})")
        a_creer.append((view_name, sql))
    a_creer.extend(esr_analyse.sql_des_vues(conn))

    cur = conn.cursor()
    created, echecs = [], []
    for view_name, sql in a_creer:
        # SECURITY DEFINER (défaut) : le compte BI lit la vue sans accès aux tables sources.
        # Enveloppe en sous-requête : MariaDB résout mal certaines références d'alias en
        # LEFT JOIN à la création d'une vue directe, mais pas à travers une table dérivée.
        try:
            cur.execute(f"CREATE OR REPLACE VIEW `{view_name}` AS SELECT * FROM ( {sql} ) AS t")
            created.append(view_name)
        except Exception as e:  # noqa: BLE001 — la vue suivante doit être tentée
            echecs.append(f"{view_name} : {e}")
    conn.commit()
    cur.close()
    if echecs:
        raise RuntimeError("Vues analytiques non créées — " + " | ".join(echecs))
    return created


def grant_readonly(conn, user, password, host="%"):
    """Crée/met à jour un compte de lecture seule limité aux vues analytiques."""
    cur = conn.cursor()
    cur.execute("SELECT DATABASE()")
    db = cur.fetchone()[0]
    cur.execute(f"CREATE USER IF NOT EXISTS '{user}'@'{host}' IDENTIFIED BY %s", (password,))
    cur.execute(f"ALTER USER '{user}'@'{host}' IDENTIFIED BY %s", (password,))
    for view_name in VIEW_NAMES:
        cur.execute(f"GRANT SELECT ON `{db}`.`{view_name}` TO '{user}'@'{host}'")
    cur.execute("FLUSH PRIVILEGES")
    conn.commit()
    cur.close()
    return {"user": f"{user}@{host}", "db": db, "views": VIEW_NAMES}


def dictionnaire(conn):
    """Retourne le dictionnaire de données des vues (vue -> colonnes), depuis le schéma."""
    cur = conn.cursor()
    cur.execute("SELECT DATABASE()")
    db = cur.fetchone()[0]
    out = {}
    for view_name in VIEW_NAMES:
        cur.execute(
            "SELECT COLUMN_NAME, DATA_TYPE FROM information_schema.COLUMNS "
            "WHERE TABLE_SCHEMA=%s AND TABLE_NAME=%s ORDER BY ORDINAL_POSITION",
            (db, view_name))
        out[view_name] = [{"colonne": c, "type": t} for c, t in cur.fetchall()]
    cur.close()
    return out


if __name__ == "__main__":
    import sys
    from db import get_db_connection
    c = get_db_connection()
    try:
        print("Vues créées :", create_views(c))
        if len(sys.argv) > 2 and sys.argv[1] == "--readonly":
            print(grant_readonly(c, "bi_readonly", sys.argv[2]))
    finally:
        c.close()
