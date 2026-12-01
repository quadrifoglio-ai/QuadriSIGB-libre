"""
Database connection pool for SIP2 service.
Same MariaDB instance as the API.
"""
import os
import time
import logging
import mysql.connector
from mysql.connector import pooling

_pool: pooling.MySQLConnectionPool | None = None


def _build_config() -> dict:
    return {
        "host":     os.getenv("DB_HOST", "db"),
        "database": os.getenv("DB_NAME", "quadrisigb_db"),
        "user":     os.getenv("DB_USER", "root"),
        "password": os.getenv("DB_PASS", "changeme"),
    }


def get_pool() -> pooling.MySQLConnectionPool:
    global _pool
    if _pool is None:
        _pool = pooling.MySQLConnectionPool(
            pool_name="z3950", pool_size=10, **_build_config()
        )
    return _pool


def get_conn():
    return get_pool().get_connection()


def wait_for_db(retries: int = 30, delay: float = 2.0) -> None:
    cfg = _build_config()
    for attempt in range(retries):
        try:
            c = mysql.connector.connect(**cfg)
            c.close()
            logging.info("DB connection OK")
            return
        except Exception as e:
            logging.warning(f"DB not ready ({e}), retry {attempt + 1}/{retries}")
            time.sleep(delay)
    raise RuntimeError("Cannot connect to DB after %d attempts" % retries)


INIT_SQL = [
    # Reservations / holds
    """CREATE TABLE IF NOT EXISTS reservations (
        id             INT AUTO_INCREMENT PRIMARY KEY,
        usager_id      INT NOT NULL,
        notice_id      INT,
        exemplaire_id  INT,
        date_reservation DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
        date_expiration  DATE,
        statut  ENUM('en_attente','disponible','annulee','satisfaite') NOT NULL DEFAULT 'en_attente',
        position_queue   INT DEFAULT 1,
        pickup_location  VARCHAR(50),
        INDEX (usager_id), INDEX (statut),
        FOREIGN KEY (usager_id) REFERENCES usagers(id) ON DELETE CASCADE
    )""",
    # Optional PIN on usagers for SIP2 patron password
    "ALTER TABLE usagers ADD COLUMN IF NOT EXISTS sip2_pin VARCHAR(255) DEFAULT NULL",
]


def init_schema(conn) -> None:
    cur = conn.cursor()
    for sql in INIT_SQL:
        try:
            cur.execute(sql)
        except Exception as e:
            logging.warning(f"Schema init: {e}")
    conn.commit()
    cur.close()
