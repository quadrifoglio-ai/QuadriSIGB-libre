import os
import time
import mysql.connector
from mysql.connector import errors, pooling

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "db"),
    "database": os.getenv("DB_NAME", "quadrisigb_db"),
    "user": os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASS", "changeme"),
}

# Une page d'administration lance jusqu'à cinq appels de front, auxquels
# s'ajoutent ceux du bandeau et du menu : cinq connexions ne suffisent pas, et la
# sixième repart en erreur 500. La taille du bassin se règle par l'environnement.
# La bibliothèque plafonne ce bassin à trente-deux connexions, et chaque
# processus de service ouvre le sien : douze par processus tiennent sous la
# limite de connexions du serveur de base.
pool = pooling.MySQLConnectionPool(pool_name="main",
                                   pool_size=int(os.getenv("DB_POOL_SIZE", "12")),
                                   **DB_CONFIG)

# Au-delà du bassin, la bibliothèque lève « pool exhausted » sans attendre : sous
# une centaine d'appels de front, un tir de charge recevait une erreur 500 sur la
# moitié des requêtes, alors que la base répondait encore. L'appel attend
# désormais qu'une connexion se libère, ce que fait tout serveur devant une file.
ATTENTE_MAX = float(os.getenv("DB_POOL_ATTENTE", "20"))
PAS = 0.02


def _connexion():
    """Connexion du bassin, en attendant qu'une place se libère.

    Lève l'erreur d'origine seulement si le bassin reste plein pendant tout le
    délai : l'appelant renvoie alors un 503, qui dit au client de revenir, là où
    un 500 laisse croire à une panne.
    """
    limite = time.monotonic() + ATTENTE_MAX
    while True:
        try:
            return pool.get_connection()
        except errors.PoolError:
            if time.monotonic() >= limite:
                raise
            time.sleep(PAS)


def get_db():
    """Dependency FastAPI : yield d'une connexion, fermée automatiquement."""
    conn = _connexion()
    try:
        yield conn
    finally:
        conn.close()


def get_db_connection():
    """Renvoie une connexion DB directe (pour usage hors-request : scheduler,
    tâches asynchrones, workers OCR/CLIP). L'appelant est responsable du close()."""
    return _connexion()
