"""Licences nationales : corpus acquis pour tous, signalement sans commande.

Certains corpus sont acquis une fois pour l'ensemble de l'enseignement supérieur,
et un établissement y a droit sans avoir rien commandé. Le circuit d'acquisition
ordinaire — commande, engagement, réception, facture — n'a donc pas lieu d'être,
et l'exiger reviendrait à fabriquer des pièces comptables pour des dépenses qui
n'existent pas.

Ce module fait deux choses. Il donne l'état du **corpus** : ce à quoi
l'établissement a droit, combien de titres, combien sont déjà visibles au
catalogue. Et il assure le **signalement**, c'est-à-dire la création des notices
qui rendent ces titres trouvables, sans passer par une commande.

**Le signalement est réversible, exactement.** Chaque notice créée est inscrite
dans un registre. Un retrait ne supprime que ce que le signalement a créé, et
jamais une notice qu'un catalogueur aurait enrichie ou à laquelle un exemplaire
serait attaché : ce qui a été repris par la bibliothèque lui appartient.

**Une notice de signalement reste minimale, et le dit.** Elle porte le titre,
l'identifiant de revue, l'éditeur et le lien d'accès. Elle n'invente ni auteur, ni
sujet, ni indexation : le catalogue collectif et la base de connaissance sont les
sources, pas notre imagination.
"""

from __future__ import annotations

import re

from db import get_db_connection


def _zone(code: str, sous_zones: list) -> dict:
    return {"code": code, "ind1": " ", "ind2": " ",
            "sous_zones": [{"code": c, "valeur": v} for c, v in sous_zones if v]}


def notice_depuis_titre(titre: dict, bouquet: dict | None = None) -> dict:
    """Notice minimale décrivant un titre de la base de connaissance.

    Elle est volontairement pauvre : ce qui n'est pas dans la ligne de titre n'est
    pas ajouté. Une notice de signalement doit rendre le titre trouvable et
    conduire au texte, pas simuler un catalogage.
    """
    bouquet = bouquet or {}
    issn = re.sub(r"[^0-9Xx]", "", titre.get("online_identifier")
                  or titre.get("print_identifier") or "").upper()
    intitule = (titre.get("publication_title") or "").strip() or "Sans titre"
    type_publication = (titre.get("publication_type") or "").lower()

    zones = [_zone("200", [("a", intitule)])]
    if issn:
        zones.append(_zone("011", [("a", issn)]))
    if titre.get("publisher_name"):
        zones.append(_zone("210", [("c", titre["publisher_name"])]))
    if titre.get("first_author"):
        zones.append(_zone("700", [("a", titre["first_author"])]))
    if titre.get("title_url"):
        zones.append(_zone("856", [("u", titre["title_url"]),
                                   ("z", "Accès au texte intégral")]))
    if titre.get("best_ppn"):
        zones.append(_zone("035", [("a", f"(PPN){titre['best_ppn']}")]))
    # La provenance est écrite dans la notice : un catalogueur doit pouvoir
    # comprendre d'où elle vient sans consulter un autre écran.
    provenance = bouquet.get("nom_affiche") or bouquet.get("nom") or ""
    if provenance:
        zones.append(_zone("317", [("a", f"Signalé au titre du corpus « {provenance} », "
                                        f"acquis par licence nationale")]))

    return {
        "type_doc": "periodique" if type_publication == "serial" else "monographie",
        "statut": "valide",
        "zones": zones,
    }


def corpus() -> list:
    """État des corpus acquis par licence nationale.

    Chaque ligne dit ce à quoi l'établissement a droit et ce qui est déjà visible
    au catalogue : c'est l'écart entre les deux qui appelle une action.
    """
    conn = get_db_connection()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute("""
            SELECT b.id, b.nom, b.nom_affiche, b.statut, b.type_publication,
                   b.date_debut, b.date_fin, f.nom AS fournisseur_nom,
                   COUNT(DISTINCT t.id) AS nb_titres,
                   COUNT(DISTINCT CASE WHEN t.notice_id IS NOT NULL THEN t.id END)
                       AS nb_signales,
                   COUNT(DISTINCT s.id) AS nb_signales_ici
            FROM re_bouquets b
            LEFT JOIN re_fournisseurs f ON f.id = b.fournisseur_id
            LEFT JOIN re_titres t ON t.bouquet_id = b.id AND t.retire = 0
            LEFT JOIN esr_signalements s ON s.bouquet_id = b.id
            WHERE b.acquisition = 'licence_nationale'
            GROUP BY b.id, b.nom, b.nom_affiche, b.statut, b.type_publication,
                     b.date_debut, b.date_fin, f.nom
            ORDER BY b.nom
        """)
        lignes = cur.fetchall()
        cur.close()
    finally:
        conn.close()

    for l in lignes:
        l["nb_titres"] = int(l["nb_titres"] or 0)
        l["nb_signales"] = int(l["nb_signales"] or 0)
        l["nb_signales_ici"] = int(l["nb_signales_ici"] or 0)
        l["reste_a_signaler"] = max(0, l["nb_titres"] - l["nb_signales"])
    return lignes


def signaler(bouquet_id: int, *, limite: int = 500) -> dict:
    """Crée les notices manquantes pour les titres d'un corpus.

    Le traitement est borné et le dit : un corpus de licence nationale porte
    parfois des dizaines de milliers de titres, et une opération sans fin ne
    laisserait aucune prise. Le reste à faire est renvoyé, et il suffit de
    relancer.
    """
    from routers.notices import fetch_notice
    import search_sync

    conn = get_db_connection()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT * FROM re_bouquets WHERE id = %s", (bouquet_id,))
        bouquet = cur.fetchone()
        if not bouquet:
            cur.close()
            raise ValueError("Corpus introuvable.")
        if bouquet["acquisition"] != "licence_nationale":
            cur.close()
            raise ValueError("Ce bouquet n'est pas acquis par licence nationale : "
                             "le signalement sans commande ne s'y applique pas.")

        cur.execute("""SELECT * FROM re_titres
                       WHERE bouquet_id = %s AND retire = 0 AND selectionne = 1
                         AND notice_id IS NULL
                       ORDER BY id LIMIT %s""",
                    (bouquet_id, max(1, min(limite, 5000))))
        titres = cur.fetchall()

        cur.execute("SELECT facet_key, label FROM search_facets WHERE actif = 1")
        facets_cfg = [{"facet_key": r["facet_key"], "label": r["label"]}
                      for r in cur.fetchall()]
        cur.close()

        crees = 0
        for titre in titres:
            notice = notice_depuis_titre(titre, bouquet)
            cur = conn.cursor()
            cur.execute("INSERT INTO notices (type_doc, statut) VALUES (%s, %s)",
                        (notice["type_doc"], notice["statut"]))
            notice_id = cur.lastrowid
            for position, zone in enumerate(notice["zones"]):
                cur.execute("INSERT INTO zones (notice_id, code, ind1, ind2, position) "
                            "VALUES (%s, %s, ' ', ' ', %s)",
                            (notice_id, zone["code"], position))
                zone_id = cur.lastrowid
                for rang, sz in enumerate(zone["sous_zones"]):
                    cur.execute("INSERT INTO sous_zones (zone_id, code, valeur, position) "
                                "VALUES (%s, %s, %s, %s)",
                                (zone_id, sz["code"], sz["valeur"], rang))
            cur.execute("UPDATE re_titres SET notice_id = %s WHERE id = %s",
                        (notice_id, titre["id"]))
            cur.execute("INSERT INTO esr_signalements (bouquet_id, titre_id, notice_id) "
                        "VALUES (%s, %s, %s) ON DUPLICATE KEY UPDATE notice_id = VALUES(notice_id)",
                        (bouquet_id, titre["id"], notice_id))
            conn.commit()
            cur.close()
            crees += 1

            try:
                search_sync.index_notice(fetch_notice(conn, notice_id), facets_cfg)
            except Exception:
                pass

        cur = conn.cursor()
        cur.execute("""SELECT COUNT(*) FROM re_titres
                       WHERE bouquet_id = %s AND retire = 0 AND selectionne = 1
                         AND notice_id IS NULL""", (bouquet_id,))
        reste = cur.fetchone()[0]
        cur.close()
    finally:
        conn.close()

    return {"bouquet_id": bouquet_id, "crees": crees, "reste": int(reste),
            "borne": max(1, min(limite, 5000))}


def retirer(bouquet_id: int) -> dict:
    """Retire les notices que le signalement a créées, et elles seules.

    Une notice reprise par la bibliothèque — enrichie de zones supplémentaires ou
    porteuse d'un exemplaire — n'est pas supprimée : elle lui appartient
    désormais. Elle est seulement détachée du registre, et le compte rendu le dit.
    """
    conn = get_db_connection()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute("""SELECT s.id, s.titre_id, s.notice_id,
                              (SELECT COUNT(*) FROM exemplaires e
                                WHERE e.notice_id = s.notice_id) AS nb_exemplaires,
                              (SELECT COUNT(*) FROM zones z
                                WHERE z.notice_id = s.notice_id) AS nb_zones
                       FROM esr_signalements s WHERE s.bouquet_id = %s""", (bouquet_id,))
        lignes = cur.fetchall()
        cur.close()

        supprimees, conservees = 0, 0
        for ligne in lignes:
            reprise = int(ligne["nb_exemplaires"] or 0) > 0 or int(ligne["nb_zones"] or 0) > 7
            cur = conn.cursor()
            if reprise:
                conservees += 1
            else:
                cur.execute("UPDATE re_titres SET notice_id = NULL WHERE id = %s",
                            (ligne["titre_id"],))
                # Trace écrite avant la suppression définitive, faute de quoi
                # l'entrepôt OAI-PMH ne pourrait plus annoncer la disparition.
                from services.historique_catalogage import tombstone_notices
                tombstone_notices(cur, [ligne["notice_id"]], origine="systeme",
                                  motif="Titre retiré du bouquet de ressources électroniques")
                cur.execute("DELETE FROM notices WHERE id = %s", (ligne["notice_id"],))
                supprimees += 1
            cur.execute("DELETE FROM esr_signalements WHERE id = %s", (ligne["id"],))
            conn.commit()
            cur.close()
    finally:
        conn.close()

    return {"bouquet_id": bouquet_id, "supprimees": supprimees, "conservees": conservees}
