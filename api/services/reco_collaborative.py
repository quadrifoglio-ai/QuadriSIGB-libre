"""Recommandation collaborative par co-emprunt.

Précalcul nocturne : pour chaque notice, les notices les plus souvent empruntées
par les MÊMES lecteurs (« les lecteurs ont aussi emprunté »). Comportemental, pas
de contenu — complémentaire de la recherche sémantique.

RGPD :
- agrégat uniquement, jamais d'individu ;
- seuil minimal de co-lecteurs distincts (anti-réidentification) : en deçà, rien
  n'est stocké ni affiché ;
- n'utilise QUE l'historique conservé : les prêts anonymisés (usager_id NULL après
  la rétention, sauf usagers opt-in) sortent naturellement du calcul.

Le résultat est lu à la volée par les endpoints (fiche notice + compte lecteur) ;
le calcul lourd est fait une fois par nuit (scheduler).
"""
import logging

logger = logging.getLogger("reco_collaborative")

SEUIL_CO_LECTEURS = 3   # nb minimal de co-lecteurs distincts pour retenir une paire


def rebuild(conn, seuil: int = SEUIL_CO_LECTEURS) -> int:
    """Reconstruit intégralement la table reco_co_emprunts. Renvoie le nb de paires."""
    cur = conn.cursor()
    # Table de staging NORMALE (pas TEMPORARY : MariaDB interdit de rouvrir une
    # table temporaire deux fois dans la même requête, ce que fait l'auto-jointure).
    cur.execute("""
        CREATE TABLE IF NOT EXISTS reco_un_pairs (
            u INT NOT NULL, n INT NOT NULL,
            PRIMARY KEY (u, n), INDEX idx_n (n)
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    cur.execute("TRUNCATE reco_un_pairs")
    # Paires distinctes (usager, notice) sur l'historique conservé
    cur.execute("""
        INSERT IGNORE INTO reco_un_pairs (u, n)
        SELECT DISTINCT p.usager_id, e.notice_id
        FROM prets p
        JOIN exemplaires e ON e.id = p.exemplaire_id
        WHERE p.usager_id IS NOT NULL
    """)
    # Co-occurrence : chaque ligne (a,b) = une paire usager distincte, donc COUNT(*)
    # = nb de lecteurs distincts ayant emprunté les deux notices.
    cur.execute("TRUNCATE reco_co_emprunts")
    cur.execute("""
        INSERT INTO reco_co_emprunts (notice_id, notice_reco_id, score)
        SELECT a.n, b.n, COUNT(*) AS score
        FROM reco_un_pairs a
        JOIN reco_un_pairs b ON a.u = b.u AND a.n <> b.n
        GROUP BY a.n, b.n
        HAVING COUNT(*) >= %s
    """, (seuil,))
    n = cur.rowcount
    cur.execute("TRUNCATE reco_un_pairs")   # libère l'espace de staging
    conn.commit()
    cur.close()
    logger.info(f"reco co-emprunts reconstruite : {n} paires (seuil {seuil})")
    return n
