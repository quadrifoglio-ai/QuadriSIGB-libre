"""Service de suggestions de séries : détecte les nouveaux tomes et notifie les usagers opt-in."""
import logging
import sys
sys.path.insert(0, "/app")
import mysql.connector, os

logger = logging.getLogger("suggestions")

def get_db_conn():
    return mysql.connector.connect(
        host=os.getenv("DB_HOST", "db"), database=os.getenv("DB_NAME", "quadrisigb_db"),
        user=os.getenv("DB_USER", "root"), password=os.getenv("DB_PASS", "changeme"),
    )


def process_series_suggestions(notice_id: int, conn=None):
    """Pour une notice donnée, détecte si elle fait partie d'une série (zone 225$a)
    et crée des suggestions pour les usagers opt-in qui ont emprunté d'autres tomes."""
    own_conn = conn is None
    if own_conn:
        conn = get_db_conn()
    cur = conn.cursor(dictionary=True)

    # 1. Récupérer la série de cette notice (zone 225$a)
    cur.execute("""
        SELECT sz.valeur AS serie_titre
        FROM zones z
        JOIN sous_zones sz ON sz.zone_id = z.id AND sz.code = 'a'
        WHERE z.notice_id = %s AND z.code = '225'
        LIMIT 1
    """, (notice_id,))
    row = cur.fetchone()
    if not row or not row["serie_titre"]:
        cur.close()
        if own_conn: conn.close()
        return 0

    serie_titre = row["serie_titre"].strip()

    # 2. Trouver les autres notices de la même série
    cur.execute("""
        SELECT DISTINCT z2.notice_id
        FROM zones z2
        JOIN sous_zones sz2 ON sz2.zone_id = z2.id AND sz2.code = 'a'
        WHERE z2.code = '225'
          AND LOWER(TRIM(sz2.valeur)) = LOWER(%s)
          AND z2.notice_id != %s
    """, (serie_titre, notice_id))
    other_ids = [r["notice_id"] for r in cur.fetchall()]

    if not other_ids:
        cur.close()
        if own_conn: conn.close()
        return 0

    # 3. Trouver les usagers opt-in qui ont emprunté un autre tome mais pas celui-ci
    placeholders = ",".join(["%s"] * len(other_ids))
    cur.execute(f"""
        SELECT DISTINCT p.usager_id
        FROM prets p
        JOIN usagers u ON u.id = p.usager_id
        JOIN exemplaires e ON e.id = p.exemplaire_id
        WHERE e.notice_id IN ({placeholders})
          AND u.opt_suggestions = 1
          AND u.actif = 1
          AND p.usager_id IS NOT NULL
          AND p.usager_id NOT IN (
              SELECT p2.usager_id FROM prets p2
              JOIN exemplaires e2 ON e2.id = p2.exemplaire_id
              WHERE e2.notice_id = %s AND p2.usager_id IS NOT NULL
          )
    """, other_ids + [notice_id])
    usager_ids = [r["usager_id"] for r in cur.fetchall()]

    if not usager_ids:
        cur.close()
        if own_conn: conn.close()
        return 0

    # 4. Créer les suggestions
    count = 0
    for uid in usager_ids:
        try:
            cur.execute(
                "INSERT IGNORE INTO usager_suggestions (usager_id, notice_id, serie_titre) VALUES (%s, %s, %s)",
                (uid, notice_id, serie_titre)
            )
            if cur.rowcount > 0:
                count += 1
        except Exception:
            pass

    conn.commit()
    cur.close()
    if own_conn:
        conn.close()

    if count > 0:
        logger.info(f"[suggestions] {count} suggestion(s) créée(s) pour la notice {notice_id} (série: {serie_titre})")
    return count


def process_recent_notices(hours: int = 24):
    """Traitement batch : analyse les notices créées dans les dernières N heures."""
    conn = get_db_conn()
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT DISTINCT z.notice_id
        FROM zones z
        JOIN sous_zones sz ON sz.zone_id = z.id AND sz.code = 'a'
        WHERE z.code = '225'
          AND z.notice_id IN (
              SELECT id FROM notices WHERE created_at > DATE_SUB(NOW(), INTERVAL %s HOUR)
          )
    """, (hours,))
    notice_ids = [r["notice_id"] for r in cur.fetchall()]
    cur.close()

    total = 0
    for nid in notice_ids:
        total += process_series_suggestions(nid, conn)

    conn.close()
    logger.info(f"[suggestions] batch terminé — {len(notice_ids)} notices analysées, {total} suggestion(s) créée(s)")
    return total
