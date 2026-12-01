"""Suivi du circuit avec le catalogue collectif : rapport quotidien et qualité des identifiants.

Ce module range ce que le circuit produit et répond aux questions qu'un
catalogueur se pose le lendemain matin : qu'est-ce qui n'est pas passé cette
nuit, pourquoi, et sur quelle bibliothèque. La logique de fusion et de contrôle
elle-même vit dans ``services.sudoc``, en fonctions pures ; ici commencent la
base et les décisions d'exploitation.

**Le rapport est groupé par cause, pas par notice.** Dix notices rejetées pour le
même motif se corrigent d'un geste ; une liste à plat oblige à rouvrir chaque
ligne pour comprendre qu'il s'agissait dix fois de la même chose.

**Une ligne en échec porte de quoi agir** : l'identifiant, le titre, le support,
la bibliothèque concernée et l'adresse de la notice au catalogue collectif. Une
fois la correction faite, la relance se demande sur cette même ligne.
"""

from __future__ import annotations

from datetime import date

from db import get_db_connection
from services import sudoc

# Le réglage des zones protégées existait déjà pour l'import de fichiers. On s'y
# adresse plutôt que d'en créer un second : deux réglages pour la même règle
# divergent tôt ou tard, et la divergence se paie en zones locales effacées.
CLE_ZONES_PROTEGEES = "import_zones_protegees"


def zones_protegees_configurees() -> list:
    """Zones locales que l'établissement protège, telles qu'il les a réglées."""
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT valeur FROM parametres_globaux WHERE cle = %s",
                    (CLE_ZONES_PROTEGEES,))
        row = cur.fetchone()
        cur.close()
    finally:
        conn.close()
    if row and row[0]:
        return [e.strip() for e in row[0].split(",") if e.strip()]
    return list(sudoc.ZONES_LOCALES_DEFAUT)


def enregistrer_zones_protegees(zones: list) -> list:
    """Enregistre le réglage. Les tranches sont conservées telles qu'écrites."""
    valeur = ",".join(z.strip().upper() for z in zones if z.strip())
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("INSERT INTO parametres_globaux (cle, valeur) VALUES (%s, %s) "
                    "ON DUPLICATE KEY UPDATE valeur = VALUES(valeur)",
                    (CLE_ZONES_PROTEGEES, valeur))
        conn.commit()
        cur.close()
    finally:
        conn.close()
    return zones_protegees_configurees()


def bibliotheques() -> list:
    """Correspondance entre numéro de bibliothèque et nom lisible.

    Le rapport nomme la bibliothèque concernée et pas seulement son numéro : un
    catalogueur ne connaît pas par cœur les numéros des autres sites.
    """
    conn = get_db_connection()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT id, rcr, nom, site_id FROM esr_bibliotheques ORDER BY rcr")
        lignes = cur.fetchall()
        cur.close()
        return lignes
    finally:
        conn.close()


def enregistrer_bibliotheque(rcr: str, nom: str, site_id: int | None = None) -> None:
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("INSERT INTO esr_bibliotheques (rcr, nom, site_id) VALUES (%s, %s, %s) "
                    "ON DUPLICATE KEY UPDATE nom = VALUES(nom), site_id = VALUES(site_id)",
                    (rcr.strip()[:20], nom.strip()[:200], site_id))
        conn.commit()
        cur.close()
    finally:
        conn.close()


def supprimer_bibliotheque(identifiant: int) -> bool:
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM esr_bibliotheques WHERE id = %s", (identifiant,))
        conn.commit()
        touchees = cur.rowcount
        cur.close()
        return touchees > 0
    finally:
        conn.close()


def journaliser_import(*, source: str, jour: date | None, recues: int, integrees: int,
                       echecs: list, message: str = "") -> int:
    """Inscrit un passage du circuit et les notices qu'il n'a pas pu traiter."""
    jour = jour or date.today()
    noms = {b["rcr"]: b["nom"] for b in bibliotheques()}
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("""INSERT INTO esr_sudoc_imports
                       (source, jour, recues, integrees, rejetees, message)
                       VALUES (%s, %s, %s, %s, %s, %s)""",
                    (source[:40], jour, recues, integrees, len(echecs or []), message[:500]))
        import_id = cur.lastrowid
        if echecs:
            cur.executemany(
                """INSERT INTO esr_sudoc_echecs
                   (import_id, ppn, notice_id, titre, support, rcr, bibliotheque,
                    motif, detail)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                [(import_id, (e.get("ppn") or "")[:20], e.get("notice_id"),
                  (e.get("titre") or "")[:400],
                  "electronique" if e.get("support") == "electronique" else "imprime",
                  (e.get("rcr") or "")[:20],
                  (e.get("bibliotheque") or noms.get(e.get("rcr"), ""))[:200],
                  (e.get("motif") or "format_illisible")[:40],
                  (e.get("detail") or "")[:500])
                 for e in echecs])
        conn.commit()
        cur.close()
        return import_id
    finally:
        conn.close()


def rapport(jour: date | None = None, *, inclure_corriges: bool = False) -> dict:
    """Rapport d'un passage : chiffres du jour et échecs groupés par cause."""
    jour = jour or date.today()
    conn = get_db_connection()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT * FROM esr_sudoc_imports WHERE jour = %s ORDER BY id DESC", (jour,))
        passages = cur.fetchall()
        identifiants = [p["id"] for p in passages]
        lignes = []
        if identifiants:
            marques = ",".join(["%s"] * len(identifiants))
            condition = "" if inclure_corriges else " AND corrige = 0"
            cur.execute(f"SELECT * FROM esr_sudoc_echecs WHERE import_id IN ({marques})"
                        f"{condition} ORDER BY motif, id", identifiants)
            lignes = cur.fetchall()
        cur.close()
    finally:
        conn.close()

    for l in lignes:
        l["url_sudoc"] = sudoc.url_notice(l.get("ppn") or "")

    return {
        "jour": jour.isoformat(),
        "passages": passages,
        "recues": sum(p["recues"] for p in passages),
        "integrees": sum(p["integrees"] for p in passages),
        "rejetees": len(lignes),
        "groupes": sudoc.regrouper_echecs(lignes),
    }


def jours_avec_rapport(limite: int = 30) -> list:
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT DISTINCT jour FROM esr_sudoc_imports ORDER BY jour DESC LIMIT %s",
                    (max(1, min(limite, 365)),))
        jours = [r[0].isoformat() for r in cur.fetchall() if r[0]]
        cur.close()
        return jours
    finally:
        conn.close()


def marquer_corrige(echec_id: int) -> bool:
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("UPDATE esr_sudoc_echecs SET corrige = 1, corrige_le = NOW() "
                    "WHERE id = %s", (echec_id,))
        conn.commit()
        touchees = cur.rowcount
        cur.close()
        return touchees > 0
    finally:
        conn.close()


def _zones_de_la_notice(conn, notice_id: int) -> list:
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, code, ind1, ind2, position FROM zones WHERE notice_id = %s "
                "ORDER BY position, id", (notice_id,))
    zones = cur.fetchall()
    for z in zones:
        cur.execute("SELECT code, valeur FROM sous_zones WHERE zone_id = %s "
                    "ORDER BY position, id", (z["id"],))
        z["sous_zones"] = cur.fetchall()
    cur.close()
    return zones


def _ecrire_zones(conn, notice_id: int, zones: list) -> None:
    """Remplace les zones d'une notice. La notice elle-même n'est pas recréée."""
    cur = conn.cursor()
    cur.execute("DELETE FROM zones WHERE notice_id = %s", (notice_id,))
    for position, zone in enumerate(zones):
        cur.execute("INSERT INTO zones (notice_id, code, ind1, ind2, position) "
                    "VALUES (%s, %s, %s, %s, %s)",
                    (notice_id, zone.get("code"), zone.get("ind1") or " ",
                     zone.get("ind2") or " ", position))
        zone_id = cur.lastrowid
        for rang, sz in enumerate(zone.get("sous_zones") or []):
            cur.execute("INSERT INTO sous_zones (zone_id, code, valeur, position) "
                        "VALUES (%s, %s, %s, %s)",
                        (zone_id, sz.get("code"), sz.get("valeur"), rang))
    conn.commit()
    cur.close()


def relancer(echec_id: int) -> dict:
    """Reprend une notice en échec : on va la rechercher au réseau et on refusionne.

    C'est la reprise « d'un seul geste » une fois la correction faite. La fusion protège les zones locales exactement comme
    lors d'un passage automatique : la reprise manuelle ne doit pas être une porte
    dérobée qui les emporterait.
    """
    import catalog_client

    conn = get_db_connection()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT * FROM esr_sudoc_echecs WHERE id = %s", (echec_id,))
        echec = cur.fetchone()
        cur.close()
        if not echec:
            raise ValueError("Ligne du rapport introuvable.")

        ppn = sudoc.normaliser_ppn(echec.get("ppn") or "")
        if not ppn:
            return {"succes": False,
                    "message": "Cette ligne n'a pas d'identifiant exploitable : "
                               "la notice doit d'abord recevoir son identifiant."}
        if not echec.get("notice_id"):
            return {"succes": False,
                    "message": "Cette ligne ne pointe aucune notice locale : "
                               "il s'agit d'une création, à faire depuis le catalogage."}

        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT * FROM catalog_sources WHERE cle = 'sudoc' OR nom LIKE '%%SUDOC%%' "
                    "ORDER BY actif DESC LIMIT 1")
        source = cur.fetchone()
        cur.close()
        if not source:
            return {"succes": False,
                    "message": "Aucune source de catalogage n'est déclarée pour le "
                               "catalogue collectif."}

        try:
            resultats = catalog_client.search_catalog(source, "ppn",
                                                      ppn.replace("(PPN)", ""), 1)
        except Exception as e:  # noqa: BLE001 — réseau ou format : même issue
            return {"succes": False, "message": f"Interrogation impossible : {e}"}

        if not resultats:
            return {"succes": False,
                    "message": "Le catalogue collectif ne renvoie rien pour cet identifiant."}

        locales = _zones_de_la_notice(conn, echec["notice_id"])
        fusion = sudoc.fusionner(locales, resultats[0].get("zones") or [],
                                 zones_protegees_configurees())
        _ecrire_zones(conn, echec["notice_id"], fusion["zones"])
    finally:
        conn.close()

    marquer_corrige(echec_id)
    return {"succes": True, "notice_id": echec["notice_id"],
            "conservees": fusion["conservees"], "ecartees": fusion["ecartees"],
            "message": f"Notice mise à jour depuis le catalogue collectif. "
                       f"{len(fusion['conservees'])} zone(s) locale(s) préservée(s)."}


def controle_des_identifiants(limite: int = 200) -> dict:
    """Vérifie les identifiants du catalogue collectif présents dans la base locale.

    Deux anomalies sont cherchées : le
    même identifiant porté par plusieurs notices, qui signale un doublon ou une
    erreur de saisie, et les identifiants qui ne respectent pas la forme imposée.
    """
    conn = get_db_connection()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute("""
            SELECT sz.valeur AS identifiant, COUNT(DISTINCT z.notice_id) AS nb_notices,
                   GROUP_CONCAT(DISTINCT z.notice_id ORDER BY z.notice_id) AS notices
            FROM zones z
            JOIN sous_zones sz ON sz.zone_id = z.id AND sz.code = 'a'
            WHERE z.code = '035' AND sz.valeur LIKE '(PPN)%%'
            GROUP BY sz.valeur
            HAVING nb_notices > 1
            ORDER BY nb_notices DESC
            LIMIT %s
        """, (max(1, min(limite, 1000)),))
        doublons = cur.fetchall()

        cur.execute("""
            SELECT z.notice_id, sz.valeur AS identifiant
            FROM zones z
            JOIN sous_zones sz ON sz.zone_id = z.id AND sz.code = 'a'
            WHERE z.code = '035' AND sz.valeur LIKE '(PPN)%%'
            LIMIT 5000
        """)
        candidats = cur.fetchall()
        cur.close()
    finally:
        conn.close()

    mal_formes = [c for c in candidats if not sudoc.ppn_valide(c["identifiant"] or "")]
    for d in doublons:
        d["notices"] = [int(n) for n in (d["notices"] or "").split(",") if n]
        d["url_sudoc"] = sudoc.url_notice(d["identifiant"])

    return {
        "doublons": doublons,
        "mal_formes": mal_formes[:limite],
        "nb_examines": len(candidats),
        # Le plafond d'examen est annoncé : un contrôle silencieusement tronqué
        # ferait passer une base incomplètement vérifiée pour une base saine.
        "examen_complet": len(candidats) < 5000,
    }


# ── Ingestion d'un lot venu du catalogue collectif ────────────────────────────

def _ppn_de_la_notice(zones: list) -> str | None:
    """Identifiant du réseau porté par une notice reçue.

    Il se lit en 035 dans la plupart des flux, et en 003 sous forme d'adresse
    dans certains autres. Les deux sont examinés, dans cet ordre.
    """
    controle = sudoc.controler_notice(zones)
    if controle["ppn"]:
        return controle["ppn"]
    for z in zones or []:
        if (z.get("code") or "") == "003":
            for sz in z.get("sous_zones") or []:
                trouve = sudoc.normaliser_ppn(sz.get("valeur") or "")
                if trouve:
                    return trouve
    return None


def _premiere_valeur(zones: list, code_zone: str, code_sz: str) -> str:
    for z in zones or []:
        if (z.get("code") or "") == code_zone:
            for sz in z.get("sous_zones") or []:
                if (sz.get("code") or "") == code_sz and (sz.get("valeur") or "").strip():
                    return sz["valeur"].strip()
    return ""


def _support(zones: list) -> str:
    """Imprimé ou électronique, distinction que le rapport quotidien doit porter.

    Une adresse d'accès en ligne suffit à trancher : c'est le critère que les
    catalogueurs emploient eux-mêmes devant une notice.
    """
    for z in zones or []:
        if (z.get("code") or "") == "856":
            for sz in z.get("sous_zones") or []:
                if (sz.get("code") or "") == "u" and (sz.get("valeur") or "").strip():
                    return "electronique"
    return "imprime"


def _notices_par_ppn(conn, ppn: str) -> list:
    cur = conn.cursor()
    cur.execute("""SELECT DISTINCT z.notice_id FROM zones z
                   JOIN sous_zones sz ON sz.zone_id = z.id AND sz.code = 'a'
                   WHERE z.code = '035' AND sz.valeur = %s""", (ppn,))
    identifiants = [r[0] for r in cur.fetchall()]
    cur.close()
    return identifiants


def importer_lot(contenu: bytes, *, nom_fichier: str = "", source: str = "reseau",
                 jour: date | None = None) -> dict:
    """Intègre un lot de notices reçu du catalogue collectif.

    Le circuit est le suivant : les notices sur
    lesquelles l'établissement est localisé arrivent en lot, et chacune met à
    jour la notice locale correspondante **sans emporter ses zones locales**. Ce
    qui ne passe pas n'est pas perdu : chaque rejet devient une ligne du rapport,
    avec son motif, de quoi retrouver la notice, et de quoi la reprendre.

    Une notice inconnue en local est créée : l'établissement se localise sur des
    notices nouvelles, et refuser la création obligerait à les saisir à la main.
    """
    from importers import parsers

    import search_sync

    jour = jour or date.today()
    nom = (nom_fichier or "").lower()
    try:
        if nom.endswith(".xml") or contenu.lstrip()[:1] == b"<":
            recues = parsers.parse_marcxml(contenu)
        else:
            recues = parsers.parse_unimarc_iso(contenu)
    except Exception as e:  # noqa: BLE001 — un fichier illisible n'est pas une exception métier
        journaliser_import(source=source, jour=jour, recues=0, integrees=0, echecs=[],
                           message=f"Fichier illisible : {e}")
        return {"recues": 0, "integrees": 0, "rejetees": 0,
                "message": f"Fichier illisible : {e}"}

    protegees = zones_protegees_configurees()
    integrees, creees, echecs = 0, 0, []

    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT facet_key, label FROM search_facets WHERE actif = 1")
        facets_cfg = [{"facet_key": r[0], "label": r[1]} for r in cur.fetchall()]
        cur.close()

        for notice in recues:
            zones = notice.get("zones") or []
            titre = _premiere_valeur(zones, "200", "a")
            support = _support(zones)
            rcr = _premiere_valeur(zones, "930", "b")
            ppn = _ppn_de_la_notice(zones)

            if not ppn:
                echecs.append({"motif": "ppn_absent", "titre": titre, "support": support,
                               "rcr": rcr,
                               "detail": "La notice reçue ne porte aucun identifiant du réseau."})
                continue

            locales = _notices_par_ppn(conn, ppn)
            if len(locales) > 1:
                echecs.append({"motif": "doublon_ppn", "ppn": ppn, "titre": titre,
                               "support": support, "rcr": rcr, "notice_id": locales[0],
                               "detail": f"{len(locales)} notices locales portent cet "
                                         f"identifiant : {', '.join(str(n) for n in locales)}."})
                continue

            try:
                if locales:
                    notice_id = locales[0]
                    fusion = sudoc.fusionner(_zones_de_la_notice(conn, notice_id),
                                             zones, protegees)
                    _ecrire_zones(conn, notice_id, fusion["zones"])
                else:
                    cur = conn.cursor()
                    cur.execute("INSERT INTO notices (type_doc, statut) VALUES (%s, %s)",
                                (notice.get("type_doc", "monographie"), "valide"))
                    notice_id = cur.lastrowid
                    conn.commit()
                    cur.close()
                    _ecrire_zones(conn, notice_id, zones)
                    creees += 1
                integrees += 1
            except Exception as e:  # noqa: BLE001 — une notice fautive n'arrête pas le lot
                echecs.append({"motif": "format_illisible", "ppn": ppn, "titre": titre,
                               "support": support, "rcr": rcr,
                               "detail": f"Enregistrement impossible : {e}"})
                continue

            # L'index de recherche suit, mais son indisponibilité ne remet pas en
            # cause une intégration déjà écrite en base.
            try:
                from routers.notices import fetch_notice
                search_sync.index_notice(fetch_notice(conn, notice_id), facets_cfg)
            except Exception:
                pass
    finally:
        conn.close()

    journaliser_import(source=source, jour=jour, recues=len(recues), integrees=integrees,
                       echecs=echecs,
                       message=f"{creees} notice(s) créée(s), "
                               f"{integrees - creees} mise(s) à jour.")

    return {"recues": len(recues), "integrees": integrees, "creees": creees,
            "rejetees": len(echecs), "jour": jour.isoformat()}
