"""File de réindexation : porter les réindexations longues hors de la requête.

Deux évènements obligent à recalculer ce que l'index de recherche contient : la
modification d'une autorité, dont la forme retenue est recopiée dans les notices
qui s'y rattachent, et le changement des règles de regroupement par œuvre, qui
change la clé d'œuvre de tout le catalogue.

Une autorité très employée porte des milliers de notices. Réindexer pendant
l'enregistrement ferait attendre le catalogueur plusieurs minutes et occuperait
un ouvrier de l'interface de programmation pour rien. La demande est donc
déposée ici, et le planificateur la traite à la minute suivante, comme les
corrections en masse différées le font déjà.

Le dépôt est idempotent : dix corrections successives sur la même autorité ne
laissent qu'une demande en attente.
"""
import logging
import threading

logger = logging.getLogger(__name__)

# Une seule exécution à la fois : deux réindexations complètes menées de front
# se disputeraient la base et l'index sans rien accélérer.
_verrou_execution = threading.Lock()

MOTIFS = ("autorite", "regles_regroupement", "manuelle")
LOT = 200

DDL = """
CREATE TABLE IF NOT EXISTS file_reindexation (
    id INT AUTO_INCREMENT PRIMARY KEY,
    motif ENUM('autorite','regles_regroupement','manuelle') NOT NULL DEFAULT 'autorite',
    autorite_id INT NULL,
    libelle VARCHAR(255) NULL,
    statut ENUM('en_attente','en_cours','fait','erreur') NOT NULL DEFAULT 'en_attente',
    notices_prevues INT DEFAULT 0,
    notices_traitees INT DEFAULT 0,
    message TEXT NULL,
    demande_par INT NULL,
    created_at DATETIME DEFAULT NOW(),
    commence_at DATETIME NULL,
    termine_at DATETIME NULL,
    INDEX idx_attente (statut, id),
    INDEX idx_autorite (autorite_id),
    FOREIGN KEY (autorite_id) REFERENCES autorites(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
"""


def deposer(conn, motif: str, autorite_id: int | None = None,
            libelle: str = "", demande_par: int | None = None) -> int | None:
    """Dépose une demande de réindexation. Rend son identifiant, ou None si inutile.

    Ne lève jamais : une réindexation qui n'a pas pu être mise en file ne doit
    pas faire échouer l'enregistrement d'une autorité.
    """
    if motif not in MOTIFS:
        return None
    try:
        cur = conn.cursor()
        if motif == "autorite":
            if not autorite_id:
                cur.close()
                return None
            cur.execute("SELECT id FROM file_reindexation WHERE motif='autorite' "
                        "AND autorite_id=%s AND statut='en_attente' LIMIT 1", (autorite_id,))
            deja = cur.fetchone()
            if deja:
                cur.close()
                return int(deja[0])
        else:
            cur.execute("SELECT id FROM file_reindexation WHERE motif=%s "
                        "AND statut='en_attente' LIMIT 1", (motif,))
            deja = cur.fetchone()
            if deja:
                cur.close()
                return int(deja[0])
        cur.execute(
            "INSERT INTO file_reindexation (motif, autorite_id, libelle, demande_par) "
            "VALUES (%s,%s,%s,%s)",
            (motif, autorite_id, (libelle or "")[:255], demande_par))
        identifiant = cur.lastrowid
        conn.commit()
        cur.close()
        return int(identifiant)
    except Exception as e:
        logger.warning("[file_reindexation] dépôt impossible (%s) : %s", motif, e)
        return None


def deposer_pour_autorite(conn, autorite_id: int, libelle: str = "",
                          demande_par: int | None = None) -> int | None:
    """Raccourci employé partout où une autorité vient d'être modifiée."""
    return deposer(conn, "autorite", autorite_id=autorite_id,
                   libelle=libelle, demande_par=demande_par)


def notices_d_une_autorite(conn, autorite_id: int) -> list:
    """Notices dont une zone est reliée à cette autorité."""
    cur = conn.cursor()
    cur.execute("""
        SELECT DISTINCT z.notice_id
        FROM zone_autorite_links l
        JOIN zones z ON z.id = l.zone_id
        JOIN notices n ON n.id = z.notice_id
        WHERE l.autorite_id = %s AND n.statut <> 'supprime'
    """, (autorite_id,))
    identifiants = [int(r[0]) for r in cur.fetchall()]
    cur.close()
    return identifiants


def _toutes_les_notices(conn) -> list:
    cur = conn.cursor()
    cur.execute("SELECT id FROM notices WHERE statut <> 'supprime' ORDER BY id")
    identifiants = [int(r[0]) for r in cur.fetchall()]
    cur.close()
    return identifiants


def _reindexer(conn, identifiants: list, tache_id: int) -> int:
    """Reconstruit les documents d'index par lots et rend le nombre traité."""
    import search_sync
    from routers.search import get_facets_cfg, get_full_notice
    from services import regroupement

    regles = regroupement.charger(conn)
    facettes = get_facets_cfg(conn)
    index = search_sync.get_index()
    traitees = 0
    for debut in range(0, len(identifiants), LOT):
        lot = identifiants[debut:debut + LOT]
        documents = []
        for identifiant in lot:
            notice = get_full_notice(conn, identifiant)
            if notice:
                documents.append(search_sync.build_document(notice, facettes, regles=regles))
        if documents:
            index.add_documents(documents)
        traitees += len(documents)
        cur = conn.cursor()
        cur.execute("UPDATE file_reindexation SET notices_traitees=%s WHERE id=%s",
                    (traitees, tache_id))
        conn.commit()
        cur.close()
    return traitees


def traiter_une(conn) -> dict | None:
    """Exécute la plus ancienne demande en attente. Rend son compte rendu."""
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM file_reindexation WHERE statut='en_attente' "
                "ORDER BY id LIMIT 1")
    tache = cur.fetchone()
    cur.close()
    if not tache:
        return None

    cur = conn.cursor()
    cur.execute("UPDATE file_reindexation SET statut='en_cours', commence_at=NOW() "
                "WHERE id=%s AND statut='en_attente'", (tache["id"],))
    conn.commit()
    prise = cur.rowcount
    cur.close()
    if not prise:
        return None

    try:
        if tache["motif"] == "autorite":
            identifiants = notices_d_une_autorite(conn, tache["autorite_id"])
        else:
            identifiants = _toutes_les_notices(conn)

        cur = conn.cursor()
        cur.execute("UPDATE file_reindexation SET notices_prevues=%s WHERE id=%s",
                    (len(identifiants), tache["id"]))
        conn.commit()
        cur.close()

        traitees = _reindexer(conn, identifiants, tache["id"])
        message = f"{traitees} notice(s) réindexée(s)."

        # Un changement de règles déplace aussi les entités Œuvre du fichier
        # d'autorité : les recalculer ici évite que l'index et le fichier
        # d'autorité racontent deux histoires différentes.
        if tache["motif"] == "regles_regroupement":
            from services import oeuvres
            recap = oeuvres.backfill(conn)
            message += (f" Entités Œuvre : {recap['oeuvres_creees']} créée(s), "
                        f"{recap['liens']} lien(s), {recap['liens_retires']} retiré(s), "
                        f"{recap['sans_oeuvre']} notice(s) sans œuvre.")

        cur = conn.cursor()
        cur.execute("UPDATE file_reindexation SET statut='fait', termine_at=NOW(), "
                    "message=%s WHERE id=%s", (message, tache["id"]))
        conn.commit()
        cur.close()
        return {"id": tache["id"], "motif": tache["motif"], "statut": "fait",
                "notices": traitees, "message": message}
    except Exception as e:
        logger.exception("[file_reindexation] échec de la tâche %s", tache["id"])
        cur = conn.cursor()
        cur.execute("UPDATE file_reindexation SET statut='erreur', termine_at=NOW(), "
                    "message=%s WHERE id=%s", (str(e)[:2000], tache["id"]))
        conn.commit()
        cur.close()
        return {"id": tache["id"], "motif": tache["motif"], "statut": "erreur",
                "message": str(e)}


def traiter(conn, maximum: int = 3) -> list:
    """Exécute au plus « maximum » demandes, de la plus ancienne à la plus récente."""
    comptes_rendus = []
    for _ in range(max(1, maximum)):
        rendu = traiter_une(conn)
        if not rendu:
            break
        comptes_rendus.append(rendu)
    return comptes_rendus


def traiter_si_libre(conn, maximum: int = 3) -> list | None:
    """Traite la file sauf si un autre traitement court déjà. None dans ce cas."""
    if not _verrou_execution.acquire(blocking=False):
        return None
    try:
        return traiter(conn, maximum=maximum)
    finally:
        _verrou_execution.release()


def _boucle_de_travail(maximum: int):
    from db import get_db_connection
    conn = None
    try:
        conn = get_db_connection()
        rendus = traiter_si_libre(conn, maximum=maximum)
        if rendus:
            logger.info("[file_reindexation] %s tâche(s) traitée(s)", len(rendus))
    except Exception:
        logger.exception("[file_reindexation] boucle de travail interrompue")
    finally:
        if conn is not None:
            conn.close()


def lancer_en_arriere_plan(maximum: int = 3) -> bool:
    """Traite la file dans un fil séparé. Rend False si un traitement court déjà."""
    if _verrou_execution.locked():
        return False
    fil = threading.Thread(target=_boucle_de_travail, args=(maximum,),
                           name="file_reindexation", daemon=True)
    fil.start()
    return True


def etat(conn, limite: int = 20) -> dict:
    """Dernières demandes et nombre de demandes encore en attente."""
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT f.id, f.motif, f.autorite_id, f.libelle, f.statut, f.notices_prevues,
               f.notices_traitees, f.message, f.created_at, f.commence_at, f.termine_at,
               a.forme_retenue AS autorite_forme
        FROM file_reindexation f
        LEFT JOIN autorites a ON a.id = f.autorite_id
        ORDER BY f.id DESC LIMIT %s
    """, (limite,))
    taches = cur.fetchall()
    cur.execute("SELECT COUNT(*) AS n FROM file_reindexation WHERE statut='en_attente'")
    en_attente = cur.fetchone()["n"]
    cur.close()
    for tache in taches:
        for champ in ("created_at", "commence_at", "termine_at"):
            if tache.get(champ):
                tache[champ] = tache[champ].isoformat(sep=" ", timespec="seconds")
    return {"taches": taches, "en_attente": int(en_attente)}
