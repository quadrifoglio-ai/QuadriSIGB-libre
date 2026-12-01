"""Archive de réversibilité : l'intégralité des données, en formats ouverts et documentés.

L'archive réunit dans un seul fichier ZIP :
- les notices et les autorités en UNIMARC, en ISO 2709 et en MARCXML, avec les exemplaires en 995 ;
- chaque table de la base en CSV, rangée par famille : lecteurs, transactions, réservations,
  paramètres, portail, catalogue et autres ;
- les contenus du portail en JSON et leurs pages en HTML, les fichiers médias d'origine ;
- le schéma SQL, le dictionnaire des données, le programme de chargement, le manifeste.

Le manifeste donne, pour chaque table, le nombre de lignes et une empreinte de contenu. Toute base
rechargée se contrôle ainsi contre lui : `controler(conn, manifeste)` recalcule les empreintes.

Les secrets ne quittent pas l'instance : mots de passe, empreintes, jetons, clés. Le recensement lit
le schéma réel et le filtre refuse de plus toute valeur à la forme d'un secret chiffré ou d'une empreinte
de mot de passe, quelle que soit sa colonne. Le manifeste énumère ce qui a été retiré.

L'archive contient des données personnelles. Le serveur la garde dans un dossier hors du site
servi, sur le volume chiffré, et la retire à l'issue de la durée de conservation réglée à l'écran.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import logging
import os
import re
import threading
import zipfile
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from services.marqueurs_secrets import est_cle_secrete

logger = logging.getLogger(__name__)

NUL = "\\N"
TAILLE_PAQUET = 2000
USAGES = ("essai", "definitive", "annuelle")
DUREE_MAX_HEURES = 24

# Tables de travail : sessions, jetons et files dont le contenu ne survit pas à l'instance.
TABLES_EXCLUES = {
    "mfa_pending", "mfa_totp_login", "mfa_totp_recovery", "cas_tickets", "oidc_sessions", "oidc_user_tokens",
    "reversibilite_archives", "api_keys", "file_reindexation", "federation_cache", "enrichissement_cache",
    "notice_embeddings", "reprise_cache_sources", "cartes_verrou",
}

_RE_COLONNE_SECRETE = re.compile(
    r"(?:^|_)(?:password|passwd|mot_de_passe|mdp|secret|token|jeton|hash|pin|cle_api|api_key|apikey|private_key|cle_privee|consumer_key|app_key|certificat_prive)(?:_|$)"
    r"|totp_", re.I)
_RE_PARAMETRE_SECRET = re.compile(r"(?:password|passwd|mot_de_passe|secret|token|jeton|api_key|apikey|_pass$|_cle$|_key$|client_key|sonde_empreinte)", re.I)


def parametre_secret(cle: str) -> bool:
    """Un paramètre masqué à l'écran ne sort pas non plus dans l'archive."""
    return bool(_RE_PARAMETRE_SECRET.search(cle)) or est_cle_secrete(cle)


_RE_VALEUR_SECRETE = re.compile(r"^(?:enc:v\d+:|\$2[aby]\$\d\d\$|\$argon2)")

_FAMILLES = (
    ("lecteurs", re.compile(r"^(usager|usagers|preinscriptions|demandes_reinscription|portefeuille_|esr_usagers|kiosk_usager)")),
    ("transactions", re.compile(r"^(prets|amendes|suspensions|transits|circulation_log|peb_|kiosk_sessions|kiosk_impressions|kiosk_credits|materiel_reservations)")),
    ("reservations", re.compile(r"^(reservations|kiosk_reservations)$")),
    ("portail", re.compile(r"^(blocs_contenu|pages_nav|media_library|menu_config|horaires|veille_|expositions|exposition_|ac_|rss_externe|contributions)")),
    ("parametres", re.compile(r"^(parametres_globaux|sites|site_|regles_|types_|abonnement_|notification_c|notification_t|exemplaire_statuts|search_facets|opac_|refs_|grille|zones|sous_zones|profils_habilitation|utilisateurs|reseaux|fermetures|cotes_validees|localisations|synonymes|thesaurus|webhooks|rules|modeles_export|exports_programmes|guichet_|catalog_sources|oai_sources|connecteurs)")),
    ("catalogue", re.compile(r"^(notice|notices|exemplaire|exemplaires|autorite|autorites|zone_autorite|paniers|panier_|periodiques_|fonds|ead_|dam_|image_|re_|acq_|poldoc_|desherbage|migration_map|reprise_)")),
)
_TABLES_PORTAIL_JSON = ("blocs_contenu", "pages_nav", "media_library", "menu_config", "horaires", "expositions", "exposition_etapes",
                        "ac_evenements", "veille_actualites")


def dossier() -> Path:
    return Path(os.getenv("REVERSIBILITE_DIR", "/app/reversibilite"))


def famille_de(table: str) -> str:
    for nom, motif in _FAMILLES:
        if motif.match(table):
            return nom
    return "autres"


def colonne_secrete(table: str, colonne: str) -> bool:
    return bool(_RE_COLONNE_SECRETE.search(colonne))


# ── Lecture du schéma ────────────────────────────────────────────────────────

def recenser(conn) -> dict:
    """Rend {table: {colonnes, retirees, binaires, generees, cle}} pour toutes les tables retenues."""
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT TABLE_NAME AS t, COLUMN_NAME AS c, DATA_TYPE AS d, EXTRA AS e, COLUMN_KEY AS k FROM information_schema.COLUMNS "
                "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME IN (SELECT TABLE_NAME FROM information_schema.TABLES "
                "WHERE TABLE_SCHEMA=DATABASE() AND TABLE_TYPE='BASE TABLE') ORDER BY TABLE_NAME, ORDINAL_POSITION")
    fiches = {}
    for l in cur.fetchall():
        if l["t"] in TABLES_EXCLUES:
            continue
        fiche = fiches.setdefault(l["t"], {"colonnes": [], "retirees": [], "binaires": [], "cle": []})
        if "GENERATED" in (l["e"] or "").upper():
            continue
        if colonne_secrete(l["t"], l["c"]):
            fiche["retirees"].append(l["c"])
            continue
        fiche["colonnes"].append(l["c"])
        if l["d"] in ("blob", "tinyblob", "mediumblob", "longblob", "binary", "varbinary", "bit", "geometry", "point"):
            fiche["binaires"].append(l["c"])
        if l["k"] == "PRI":
            fiche["cle"].append(l["c"])
    cur.close()
    return fiches


def _texte(valeur, binaire: bool) -> str:
    """Rend la forme canonique d'une valeur : le CSV et l'empreinte reposent sur elle."""
    if valeur is None:
        return NUL
    if binaire:
        brut = valeur if isinstance(valeur, (bytes, bytearray)) else str(valeur).encode()
        return bytes(brut).hex().upper()
    if isinstance(valeur, (bytes, bytearray)):
        valeur = bytes(valeur).decode("utf-8", "replace")
    if isinstance(valeur, datetime):
        return valeur.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(valeur, date):
        return valeur.isoformat()
    if isinstance(valeur, Decimal):
        return format(valeur.normalize(), "f")
    if isinstance(valeur, float):
        return repr(valeur)
    if isinstance(valeur, timedelta):
        secondes = int(valeur.total_seconds())
        return f"{secondes // 3600:02d}:{secondes % 3600 // 60:02d}:{secondes % 60:02d}"
    return str(valeur)


def lignes_de_table(conn, table: str, fiche: dict):
    """Parcourt une table dans un ordre stable et rend chaque ligne sous sa forme canonique."""
    colonnes = fiche["colonnes"]
    if not colonnes:
        return
    binaires = [c in fiche["binaires"] for c in colonnes]
    ordre = fiche["cle"] or colonnes[:8]
    cible = ", ".join(f"`{c}`" for c in colonnes)
    tri = ", ".join(f"`{c}`" for c in ordre)
    index_cle = colonnes.index("cle") if table == "parametres_globaux" and "cle" in colonnes else None
    position = 0
    cur = conn.cursor()
    while True:
        cur.execute(f"SELECT {cible} FROM `{table}` ORDER BY {tri} LIMIT %s OFFSET %s", (TAILLE_PAQUET, position))
        paquet = cur.fetchall()
        if not paquet:
            break
        for ligne in paquet:
            if index_cle is not None and parametre_secret(str(ligne[index_cle])):
                continue
            yield [NUL if isinstance(v, str) and _RE_VALEUR_SECRETE.match(v) else _texte(v, b) for v, b in zip(ligne, binaires)]
        position += len(paquet)
    cur.close()


def _csv_ligne(valeurs) -> bytes:
    tampon = io.StringIO()
    csv.writer(tampon, lineterminator="\n").writerow(valeurs)
    return tampon.getvalue().encode("utf-8")


def empreinte_table(conn, table: str, fiche: dict) -> tuple:
    """Rend (lignes, empreinte) du contenu de la table, calculés comme à l'export."""
    h, n = hashlib.sha256(), 0
    for ligne in lignes_de_table(conn, table, fiche):
        h.update(_csv_ligne(ligne))
        n += 1
    return n, h.hexdigest()


def controler(conn, manifeste: dict) -> list[str]:
    """Compare une base rechargée au manifeste et rend les écarts, table par table."""
    ecarts = []
    for table, attendu in manifeste["tables"].items():
        fiche = {"colonnes": attendu["colonnes"], "binaires": attendu.get("binaires", []), "cle": attendu.get("cle", [])}
        try:
            n, empreinte = empreinte_table(conn, table, fiche)
        except Exception as e:
            ecarts.append(f"{table} : illisible ({e})")
            continue
        if n != attendu["lignes"]:
            ecarts.append(f"{table} : {n} lignes pour {attendu['lignes']} attendues")
        elif empreinte != attendu["empreinte"]:
            ecarts.append(f"{table} : contenu différent")
    return ecarts


# ── Schéma SQL et dictionnaire ───────────────────────────────────────────────

def _schema_sql(conn) -> str:
    cur = conn.cursor()
    cur.execute("SELECT TABLE_NAME, TABLE_TYPE FROM information_schema.TABLES WHERE TABLE_SCHEMA=DATABASE() ORDER BY TABLE_TYPE, TABLE_NAME")
    objets = cur.fetchall()
    morceaux = []
    for nom, genre in objets:
        if genre == "BASE TABLE":
            if nom in TABLES_EXCLUES:
                continue
            cur.execute(f"SHOW CREATE TABLE `{nom}`")
            morceaux.append(cur.fetchone()[1] + ";")
    for nom, genre in objets:
        if genre == "VIEW":
            cur.execute(f"SHOW CREATE VIEW `{nom}`")
            creation = re.sub(r"DEFINER=`[^`]*`@`[^`]*`\s*", "", cur.fetchone()[1])
            creation = re.sub(r"SQL SECURITY DEFINER\s*", "", creation)
            morceaux.append(creation + ";")
    cur.close()
    return "\n\n".join(morceaux) + "\n"


def dictionnaire(conn) -> list[dict]:
    """Une entrée par colonne : table, famille, type, contrainte, commentaire, présence dans l'archive."""
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT c.TABLE_NAME AS table_nom, c.COLUMN_NAME AS colonne, c.COLUMN_TYPE AS type_sql, c.IS_NULLABLE AS nul_admis, "
                "c.COLUMN_KEY AS cle, c.COLUMN_COMMENT AS commentaire FROM information_schema.COLUMNS c "
                "JOIN information_schema.TABLES t ON t.TABLE_SCHEMA=c.TABLE_SCHEMA AND t.TABLE_NAME=c.TABLE_NAME "
                "WHERE c.TABLE_SCHEMA=DATABASE() AND t.TABLE_TYPE='BASE TABLE' ORDER BY c.TABLE_NAME, c.ORDINAL_POSITION")
    lignes = cur.fetchall()
    cur.close()
    for l in lignes:
        l["famille"] = famille_de(l["table_nom"])
        l["presente_dans_l_archive"] = "non" if l["table_nom"] in TABLES_EXCLUES or colonne_secrete(l["table_nom"], l["colonne"]) else "oui"
    return lignes


# ── Notices et autorités ─────────────────────────────────────────────────────

def _notices(conn):
    from routers.notices import fetch_notice
    cur = conn.cursor()
    cur.execute("SELECT id FROM notices ORDER BY id")
    identifiants = [r[0] for r in cur.fetchall()]
    cur.close()
    ex = conn.cursor(dictionary=True)
    for nid in identifiants:
        notice = fetch_notice(conn, nid)
        ex.execute("SELECT code_barres, cote, localisation, section, type_doc, statut FROM exemplaires WHERE notice_id=%s ORDER BY id", (nid,))
        notice["exemplaires"] = ex.fetchall()
        yield notice
    ex.close()


def _autorites(conn):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM autorites ORDER BY id")
    autorites = cur.fetchall()
    for a in autorites:
        cur.execute("SELECT id, code, ind1, ind2 FROM autorite_zones WHERE autorite_id=%s ORDER BY position, id", (a["id"],))
        zones = cur.fetchall()
        for z in zones:
            cur.execute("SELECT code, valeur FROM autorite_sous_zones WHERE zone_id=%s ORDER BY position, id", (z["id"],))
            z["sous_zones"] = cur.fetchall()
        a["zones"] = zones
        yield a
    cur.close()


def autorite_vers_marc(a: dict):
    """Rend la notice d'autorité UNIMARC : les zones saisies, l'identifiant en 001, les renvois en 035."""
    import pymarc
    r = pymarc.Record(force_utf8=True, leader="     nx  a22     3  45  ")
    r.add_field(pymarc.Field(tag="001", data=str(a["id"])))
    for source, valeur in (("IDREF", a.get("idref")), ("ISNI", a.get("isni")), ("BNF", a.get("bnf_id"))):
        if valeur:
            r.add_field(pymarc.Field(tag="035", indicators=[" ", " "], subfields=[pymarc.Subfield("a", f"({source}){valeur}")]))
    for z in a.get("zones", []):
        sous = [pymarc.Subfield(s["code"] or "a", s["valeur"] or "") for s in z.get("sous_zones", [])]
        if not sous:
            continue
        r.add_field(pymarc.Field(tag=z["code"], indicators=[z.get("ind1") or " ", z.get("ind2") or " "], subfields=sous))
    if not a.get("zones"):
        tag = {"NP": "200", "NCA": "210", "TU": "230", "VM": "250", "NG": "215", "NF": "220"}.get(a.get("type_autorite"), "250")
        r.add_field(pymarc.Field(tag=tag, indicators=[" ", " "], subfields=[pymarc.Subfield("a", a.get("forme_retenue") or "")]))
    return r


def _page_du_portail(titre: str, corps: str) -> str:
    import html as h
    return (f'<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>{h.escape(titre)}</title></head>'
            f"<body><h1>{h.escape(titre)}</h1>\n{corps}\n</body></html>\n")


LISEZMOI = """Archive de réversibilité de QuadriSIGB

Cette archive restitue les données de l'instance dans des formats ouverts.

bibliographie/notices.mrc       notices en UNIMARC, ISO 2709, exemplaires en 995
bibliographie/notices.marcxml   les mêmes notices en MARCXML
bibliographie/autorites.mrc     notices d'autorité en UNIMARC, ISO 2709
bibliographie/autorites.marcxml les mêmes notices en MARCXML
donnees/<famille>/<table>.csv   chaque table, en UTF-8, séparateur virgule ; \\N désigne une valeur absente ;
                                une colonne binaire s'écrit en hexadécimal
portail/contenus.json           contenus du portail
portail/pages/                  pages et blocs du portail en HTML
medias/                         fichiers d'origine déposés sur l'instance
schema/schema.sql               structure de la base
dictionnaire/                   description de chaque colonne, en CSV et en JSON
outils/charger_archive.py       recharge l'archive dans une base vide
MANIFESTE.json                  version, nombre de lignes et empreinte de chaque table, éléments retirés

Recharger la base :
    python3 outils/charger_archive.py archive.zip | mariadb -u utilisateur -p base_vide

Les mots de passe, les empreintes, les jetons et les clés ne figurent pas dans l'archive : les lecteurs
et les agents définissent un nouveau mot de passe sur le système qui reprend les données.
"""


def produire(conn, chemin: Path, dossier_medias: Path | None = None) -> dict:
    """Écrit l'archive et rend son manifeste. Le fichier final n'apparaît qu'une fois complet."""
    from importers.exporters import notice_to_unimarc_record
    from services.versions import VERSION_PRODUIT
    dossier_medias = dossier_medias if dossier_medias is not None else Path("/app/uploads")
    fiches = recenser(conn)
    provisoire = chemin.with_suffix(".tmp")
    manifeste = {"format": 1, "produit": "QuadriSIGB", "version": VERSION_PRODUIT, "produite_le": datetime.now().isoformat(timespec="seconds"),
                 "tables": {}, "tables_exclues": sorted(TABLES_EXCLUES), "colonnes_retirees": {}, "bibliographie": {}, "medias": {"fichiers": 0, "octets": 0}}
    with zipfile.ZipFile(provisoire, "w", zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as archive:
        archive.writestr("LISEZMOI.txt", LISEZMOI)
        archive.writestr("schema/schema.sql", _schema_sql(conn))
        archive.write(Path(__file__).with_name("reversibilite_chargeur.py"), "outils/charger_archive.py")

        termes = dictionnaire(conn)
        archive.writestr("dictionnaire/dictionnaire_donnees.json", json.dumps(termes, ensure_ascii=False, indent=1, default=str))
        tampon = io.StringIO()
        ecrivain = csv.DictWriter(tampon, fieldnames=list(termes[0].keys()), lineterminator="\n")
        ecrivain.writeheader()
        ecrivain.writerows(termes)
        archive.writestr("dictionnaire/dictionnaire_donnees.csv", tampon.getvalue())

        manifeste["bibliographie"]["notices"] = _ecrire_marc(
            archive, "bibliographie/notices", (notice_to_unimarc_record(n) for n in _notices(conn)))
        manifeste["bibliographie"]["autorites"] = _ecrire_marc(
            archive, "bibliographie/autorites", (autorite_vers_marc(a) for a in _autorites(conn)))

        for table, fiche in fiches.items():
            famille = famille_de(table)
            fichier = f"donnees/{famille}/{table}.csv"
            h, n = hashlib.sha256(), 0
            with archive.open(fichier, "w", force_zip64=True) as sortie:
                sortie.write(_csv_ligne(fiche["colonnes"]))
                for ligne in lignes_de_table(conn, table, fiche):
                    brut = _csv_ligne(ligne)
                    sortie.write(brut)
                    h.update(brut)
                    n += 1
            manifeste["tables"][table] = {"famille": famille, "fichier": fichier, "lignes": n, "empreinte": h.hexdigest(),
                                          "colonnes": fiche["colonnes"], "binaires": fiche["binaires"], "cle": fiche["cle"]}
            if fiche["retirees"]:
                manifeste["colonnes_retirees"][table] = fiche["retirees"]

        contenus = {}
        cur = conn.cursor(dictionary=True)
        for table in _TABLES_PORTAIL_JSON:
            if table in fiches:
                cur.execute(f"SELECT {', '.join(f'`{c}`' for c in fiches[table]['colonnes'])} FROM `{table}`")
                contenus[table] = cur.fetchall()
        cur.close()
        archive.writestr("portail/contenus.json", json.dumps(contenus, ensure_ascii=False, indent=1, default=str))
        for table, cle_titre in (("pages_nav", "titre"), ("blocs_contenu", "titre")):
            for ligne in contenus.get(table, []):
                corps = str(ligne.get("contenu") or ligne.get("contenu_html") or ligne.get("html") or "")
                titre = str(ligne.get(cle_titre) or ligne.get("slug") or ligne.get("id"))
                archive.writestr(f"portail/pages/{table}_{ligne.get('id')}.html", _page_du_portail(titre, corps))

        if dossier_medias.is_dir():
            for racine, _, fichiers in os.walk(dossier_medias):
                for nom in sorted(fichiers):
                    source = Path(racine) / nom
                    relatif = source.relative_to(dossier_medias).as_posix()
                    archive.write(source, f"medias/{relatif}", compress_type=zipfile.ZIP_STORED)
                    manifeste["medias"]["fichiers"] += 1
                    manifeste["medias"]["octets"] += source.stat().st_size
        archive.writestr("MANIFESTE.json", json.dumps(manifeste, ensure_ascii=False, indent=1))
    os.chmod(provisoire, 0o600)
    provisoire.replace(chemin)
    return manifeste


def _ecrire_marc(archive: zipfile.ZipFile, racine: str, enregistrements) -> int:
    """Écrit en flux l'ISO 2709, puis le MARCXML composé dans un fichier de travail chiffré par le volume."""
    import tempfile
    from pymarc.marcxml import record_to_xml
    n = 0
    with tempfile.TemporaryFile(dir=str(dossier()) if dossier().is_dir() else None) as xml:
        xml.write(b'<?xml version="1.0" encoding="UTF-8"?>\n<collection xmlns="http://www.loc.gov/MARC21/slim">\n')
        with archive.open(f"{racine}.mrc", "w", force_zip64=True) as iso:
            for enregistrement in enregistrements:
                iso.write(enregistrement.as_marc())
                xml.write(record_to_xml(enregistrement) + b"\n")
                n += 1
        xml.write(b"</collection>\n")
        xml.seek(0)
        with archive.open(f"{racine}.marcxml", "w", force_zip64=True) as sortie:
            while True:
                bloc = xml.read(1 << 20)
                if not bloc:
                    break
                sortie.write(bloc)
    return n


# ── Tâche de fond ────────────────────────────────────────────────────────────

def _travail(archive_id: int, medias) -> None:
    from db import get_db_connection
    conn = get_db_connection()
    try:
        nom = f"reversibilite_{archive_id}_{datetime.now():%Y%m%dT%H%M%S}.zip"
        chemin = dossier() / nom
        manifeste = produire(conn, chemin, medias)
        h = hashlib.sha256()
        with open(chemin, "rb") as f:
            for bloc in iter(lambda: f.read(1 << 20), b""):
                h.update(bloc)
        synthese = {t: v["lignes"] for t, v in manifeste["tables"].items()}
        conn.commit()
        cur = conn.cursor()
        cur.execute("UPDATE reversibilite_archives SET statut='prete', fin=NOW(), fichier=%s, taille_octets=%s, empreinte=%s, comptages=%s WHERE id=%s",
                    (nom, chemin.stat().st_size, h.hexdigest(),
                     json.dumps({"tables": synthese, "bibliographie": manifeste["bibliographie"], "medias": manifeste["medias"]}), archive_id))
        conn.commit()
        cur.close()
    except Exception as e:
        logger.exception("[réversibilité] archive %s en échec", archive_id)
        conn.rollback()
        cur = conn.cursor()
        cur.execute("UPDATE reversibilite_archives SET statut='echec', fin=NOW(), erreur=%s WHERE id=%s", (str(e)[:2000], archive_id))
        conn.commit()
        cur.close()
    finally:
        conn.close()


def demander(conn, usage: str, auteur: str, attendre: bool = False, medias=None) -> int:
    """Enregistre la demande et lance la production en tâche de fond. Une seule à la fois."""
    if usage not in USAGES:
        raise ValueError("L'usage doit être essai, definitive ou annuelle.")
    dossier().mkdir(parents=True, exist_ok=True, mode=0o700)
    purger_abandons(conn)
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM reversibilite_archives WHERE statut='en_cours'")
    if cur.fetchone()[0]:
        cur.close()
        raise RuntimeError("Une archive est déjà en cours de production.")
    cur.execute("INSERT INTO reversibilite_archives (usage_archive, demandee_par) VALUES (%s,%s)", (usage, auteur))
    identifiant = cur.lastrowid
    conn.commit()
    cur.close()
    if attendre:
        _travail(identifiant, medias)
    else:
        threading.Thread(target=_travail, args=(identifiant, medias), daemon=True, name=f"reversibilite-{identifiant}").start()
    return identifiant


def purger_abandons(conn) -> None:
    """Une production interrompue par un redémarrage ne bloque pas les suivantes."""
    cur = conn.cursor()
    cur.execute("UPDATE reversibilite_archives SET statut='echec', fin=NOW(), erreur='Production interrompue' "
                "WHERE statut='en_cours' AND debut < NOW() - INTERVAL %s HOUR", (DUREE_MAX_HEURES,))
    conn.commit()
    cur.close()


def retirer(conn, archive_id: int) -> bool:
    cur = conn.cursor()
    cur.execute("SELECT fichier FROM reversibilite_archives WHERE id=%s", (archive_id,))
    ligne = cur.fetchone()
    if not ligne:
        cur.close()
        return False
    if ligne[0]:
        (dossier() / Path(ligne[0]).name).unlink(missing_ok=True)
    cur.execute("UPDATE reversibilite_archives SET statut='retiree', supprimee_le=NOW() WHERE id=%s", (archive_id,))
    conn.commit()
    cur.close()
    return True


def purger(conn) -> int:
    from services.guichet import reglage
    try:
        jours = int(reglage(conn, "reversibilite_conservation_jours", "7"))
    except ValueError:
        jours = 7
    cur = conn.cursor()
    cur.execute("SELECT id FROM reversibilite_archives WHERE statut='prete' AND fin < NOW() - INTERVAL %s DAY", (jours,))
    ids = [r[0] for r in cur.fetchall()]
    cur.close()
    for archive_id in ids:
        retirer(conn, archive_id)
    return len(ids)
