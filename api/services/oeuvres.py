"""Entités Œuvre (transition bibliographique).

Modèle pragmatique à deux niveaux : Œuvre (autorité de type Titre uniforme 'TU')
reliée à ses manifestations (notices) par la table `notice_oeuvre`. L'œuvre est une
entité réelle en base, identifiable (IdRef / BnF) et enrichissable — pas un simple
regroupement à l'affichage. Le point d'accès œuvre est le titre uniforme (zone 500)
quand il existe ; à défaut, l'œuvre est construite depuis l'auteur et le titre propre.

Couverture : toute notice disposant d'un auteur ET d'un titre est reliée à une œuvre
(les autres restent sans œuvre). Idempotent : ré-exécutable sans doublon.
"""
from services.work_key import calculer_cle

DDL = """
CREATE TABLE IF NOT EXISTS notice_oeuvre (
    id INT AUTO_INCREMENT PRIMARY KEY,
    notice_id INT NOT NULL,
    autorite_id INT NOT NULL,
    source VARCHAR(20) DEFAULT 'derive',
    FOREIGN KEY (notice_id) REFERENCES notices(id) ON DELETE CASCADE,
    FOREIGN KEY (autorite_id) REFERENCES autorites(id) ON DELETE CASCADE,
    UNIQUE KEY uq_notice (notice_id),
    INDEX idx_oeuvre (autorite_id)
)
"""


def _axes(cur, notice_id):
    """Retourne (auteur, titre_uniforme, id_oeuvre_bnf, titre_propre, provenance)."""
    cur.execute("""SELECT a.forme_retenue FROM zones z
        JOIN zone_autorite_links l ON l.zone_id = z.id
        JOIN autorites a ON a.id = l.autorite_id
        WHERE z.notice_id=%s AND z.code IN ('700','701','702')
        ORDER BY z.position LIMIT 1""", (notice_id,))
    r = cur.fetchone()
    auteur = r[0] if r else None
    if not auteur:
        cur.execute("""SELECT z.id,
                MAX(CASE WHEN sz.code='b' THEN sz.valeur END),
                MAX(CASE WHEN sz.code='a' THEN sz.valeur END)
            FROM zones z JOIN sous_zones sz ON sz.zone_id = z.id
            WHERE z.notice_id=%s AND z.code IN ('700','701','702')
            GROUP BY z.id ORDER BY z.position LIMIT 1""", (notice_id,))
        r = cur.fetchone()
        if r:
            auteur = " ".join(x for x in (r[1], r[2]) if x) or None
    cur.execute("""SELECT z.id,
            MAX(CASE WHEN sz.code='a' THEN sz.valeur END),
            MAX(CASE WHEN sz.code='3' THEN sz.valeur END)
        FROM zones z JOIN sous_zones sz ON sz.zone_id = z.id
        WHERE z.notice_id=%s AND z.code='500'
        GROUP BY z.id ORDER BY z.position LIMIT 1""", (notice_id,))
    r = cur.fetchone()
    tu, tu_id = (r[1], r[2]) if r else (None, None)
    cur.execute("""SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id = z.id
        WHERE z.notice_id=%s AND z.code='200' AND sz.code='a'
        ORDER BY z.position LIMIT 1""", (notice_id,))
    r = cur.fetchone()
    titre = r[0] if r else None
    cur.execute("""SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id = z.id
        WHERE z.notice_id=%s AND z.code='801' AND sz.code='b'
        ORDER BY z.position LIMIT 1""", (notice_id,))
    r = cur.fetchone()
    provenance = r[0] if r else None
    return auteur, tu, tu_id, titre, provenance


def backfill(conn, batch_commit=500, regles=None, notice_ids=None):
    """Crée/maj les autorités Œuvre et les liens notice_oeuvre. Retourne un récap.

    Les règles de regroupement administrées commandent ce traitement comme elles
    commandent l'index : une notice que les règles écartent perd son rattachement
    à une œuvre, sans quoi le fichier d'autorité conserverait des liens que le
    catalogue public ne montre plus.
    """
    if regles is None:
        from services import regroupement
        regles = regroupement.charger(conn)
    cur = conn.cursor()
    cur.execute(DDL)
    # Œuvres existantes (dédoublonnage par forme retenue)
    cur.execute("SELECT id, forme_retenue FROM autorites WHERE type_autorite='TU'")
    by_forme = {fr: aid for aid, fr in cur.fetchall()}

    # Un lien saisi au catalogage ou apporté par la reprise est une décision : le recalcul le garde.
    cur.execute("SELECT notice_id FROM notice_oeuvre WHERE source IN ('saisi','reprise')")
    decides = {r[0] for r in cur.fetchall()}
    if notice_ids is not None:
        # Recalcul borné à quelques notices : après une correction, ou pour une épreuve.
        marques = ",".join(["%s"] * len(notice_ids)) or "NULL"
        cur.execute(f"SELECT id, type_doc FROM notices WHERE statut != 'supprime' AND id IN ({marques})", tuple(notice_ids))
    else:
        cur.execute("SELECT id, type_doc FROM notices WHERE statut != 'supprime'")
    lignes = cur.fetchall()
    ids = [r[0] for r in lignes]
    types_doc = {r[0]: r[1] for r in lignes}

    n_oeuvres_creees, n_liens, n_sans_oeuvre, n_retires, n = 0, 0, 0, 0, 0
    for nid in ids:
        if nid in decides:
            continue
        auteur, tu, tu_id, titre, provenance = _axes(cur, nid)
        if not calculer_cle(auteur=auteur, titre_uniforme=tu, titre_propre=titre,
                            provenance=provenance, type_doc=types_doc.get(nid),
                            regles=regles):
            n_sans_oeuvre += 1
            cur.execute("DELETE FROM notice_oeuvre WHERE notice_id=%s", (nid,))
            n_retires += cur.rowcount if cur.rowcount and cur.rowcount > 0 else 0
            continue
        titre_oeuvre = (tu or titre).strip()
        forme = f"{auteur.strip()} -- {titre_oeuvre}"
        aid = by_forme.get(forme)
        if aid is None:
            bnf = tu_id if (tu_id and len(tu_id) <= 30) else None
            if bnf:  # bnf_id est UNIQUE : éviter toute collision (sinon NULL)
                cur.execute("SELECT 1 FROM autorites WHERE bnf_id=%s LIMIT 1", (bnf,))
                if cur.fetchone():
                    bnf = None
            cur.execute(
                "INSERT INTO autorites (type_autorite, statut, forme_retenue, bnf_id, source_agence) "
                "VALUES ('TU','validee',%s,%s,'QUADRI')",
                (forme, bnf))
            aid = cur.lastrowid
            by_forme[forme] = aid
            n_oeuvres_creees += 1
        src = 'titre_uniforme' if tu else 'derive'
        cur.execute(
            "INSERT INTO notice_oeuvre (notice_id, autorite_id, source) VALUES (%s,%s,%s) "
            "ON DUPLICATE KEY UPDATE autorite_id=VALUES(autorite_id), source=VALUES(source)",
            (nid, aid, src))
        n_liens += 1
        n += 1
        if n % batch_commit == 0:
            conn.commit()
    conn.commit()
    cur.close()
    return {"notices": len(ids), "oeuvres_creees": n_oeuvres_creees,
            "liens": n_liens, "sans_oeuvre": n_sans_oeuvre,
            "liens_retires": n_retires}


if __name__ == "__main__":
    from db import get_db_connection
    c = get_db_connection()
    try:
        print(backfill(c))
    finally:
        c.close()
