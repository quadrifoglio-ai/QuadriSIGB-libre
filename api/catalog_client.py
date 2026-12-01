"""
Client Z39.50 / SRU pour la dérivation de notices UNIMARC.
Protocoles supportés :
  - SRU  (HTTP/XML, standard CQL) : BnF, SUDOC, et toute source compatible
  - Z39.50 (binaire ISO 2709) : via yaz-client (toolkit YAZ, Index Data)
"""
import os
import re
import shutil
import subprocess
import tempfile
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET
from typing import Optional

# ── Namespaces MarcXchange / SRU ───────────────────────────────────────────────
NS_SRU  = "http://www.loc.gov/zing/srw/"
NS_MARC = "info:lc/xmlns/marcxchange-v1"
NS_MARC2 = "http://www.loc.gov/MARC21/slim"   # MARC21 XML
NS_MARC3 = "info:lc/xmlns/marcxchange-v2"    # BnF

def _parse_marcxml_record(record_el) -> dict:
    """Parse un élément <record> MarcXchange/MARC21-XML → format interne."""
    zones = []
    # Essayer les deux namespaces
    for ns in (NS_MARC, NS_MARC3, NS_MARC2, ""):
        prefix = f"{{{ns}}}" if ns else ""
        leader_el = record_el.find(f"{prefix}leader")
        cfs = record_el.findall(f"{prefix}controlfield")
        dfs = record_el.findall(f"{prefix}datafield")
        if dfs or cfs:
            for cf in cfs:
                tag = cf.get("tag", "")
                if tag and cf.text:
                    zones.append({
                        "code": tag,
                        "ind1": " ", "ind2": " ",
                        "sous_zones": [{"code": "a", "valeur": cf.text, "position": 0}]
                    })
            for df in dfs:
                tag = df.get("tag", "")
                ind1 = df.get("ind1", " ") or " "
                ind2 = df.get("ind2", " ") or " "
                subs = []
                for j, sf in enumerate(df.findall(f"{prefix}subfield")):
                    code = sf.get("code", "a")
                    val = (sf.text or "").strip()
                    if val:
                        subs.append({"code": code, "valeur": val, "position": j})
                if subs:
                    zones.append({"code": tag, "ind1": ind1, "ind2": ind2, "sous_zones": subs})
            break

    return {"zones": zones, "preview": _preview(zones)}

def _preview(zones: list) -> dict:
    """Extrait titre, auteur, isbn, issn, date, editeur pour affichage."""
    def sz(code, sub):
        for z in zones:
            if z["code"] == code:
                for s in z["sous_zones"]:
                    if s["code"] == sub:
                        return s["valeur"]
        return ""
    def sz_all(code, sub):
        vals = []
        for z in zones:
            if z["code"] == code:
                for s in z["sous_zones"]:
                    if s["code"] == sub:
                        vals.append(s["valeur"])
        return vals

    titre = sz("200", "a") or sz("245", "a")
    sous_titre = sz("200", "e") or sz("245", "b")
    if sous_titre:
        titre = f"{titre} : {sous_titre}"

    # Auteur : UNIMARC 700/701/702 $a $b ; MARC21 100$a.
    # Attention : en UNIMARC, 100$a est une zone CODÉE (date + codes), pas l'auteur.
    auteur = ""
    auteur_a = sz("700", "a") or sz("701", "a") or sz("702", "a")
    auteur_b = sz("700", "b") or sz("701", "b") or sz("702", "b")
    if not auteur_a:
        m100 = sz("100", "a")
        if m100 and not re.match(r"^\d{8}", m100):  # exclut la zone codée UNIMARC 100$a
            auteur_a = m100
            auteur_b = sz("100", "b")
    if auteur_a:
        auteur = f"{auteur_a}, {auteur_b}".strip(", ") if auteur_b else auteur_a

    # Date : 100$a positions 9-12 ou 210$d
    date = ""
    z100 = sz("100", "a")
    if z100 and len(z100) >= 13:
        date = z100[9:13].strip()
    if not date:
        date = sz("210", "d") or sz("264", "c")

    isbn = ", ".join(sz_all("010", "a")) or ""
    issn = ", ".join(sz_all("011", "a")) or ""
    editeur = sz("210", "c") or sz("264", "b")

    return {
        "titre": titre,
        "auteur": auteur,
        "date": date,
        "isbn": isbn,
        "issn": issn,
        "editeur": editeur,
    }


# ── SRU ────────────────────────────────────────────────────────────────────────

def search_sru(source: dict, query_type: str, query_value: str, max_records: int = 10) -> list:
    """Recherche via SRU. Retourne liste de {preview, zones}."""
    base_url = source["host"]
    schema = source.get("sru_schema", "unimarcxchange")
    version = source.get("sru_version", "1.1")

    # Construire la query CQL
    cql_field = {
        "isbn":   source.get("cql_isbn", "isbn"),
        "issn":   source.get("cql_issn", "issn"),
        "titre":  source.get("cql_titre", "title"),
        "auteur": source.get("cql_auteur", "author"),
        "ppn":    source.get("cql_ppn", "ppn"),
    }.get(query_type, "title")

    # Pour titre+auteur : si l'utilisateur a mis un | => titre ET auteur séparés
    # Sinon => recherche libre dans tous les champs (bib.anywhere)
    if query_type == "titre_auteur":
        if "|" in query_value:
            parts = query_value.split("|", 1)
            titre_val = parts[0].strip()
            auteur_val = parts[1].strip()
            titre_field = source.get("cql_titre", "title")
            auteur_field = source.get("cql_auteur", "author")
            cql = f'{titre_field} all "{titre_val}" and {auteur_field} all "{auteur_val}"'
        else:
            # Saisie libre — cherche dans tous les champs (titre, auteur, sujet, editeur…)
            anywhere = source.get("cql_anywhere", "bib.anywhere")
            cql = f'{anywhere} all "{query_value}"'
    else:
        cql = f'{cql_field} all "{query_value}"'

    params = {
        "version": version,
        "operation": "searchRetrieve",
        "query": cql,
        "recordSchema": schema,
        "maximumRecords": str(max_records),
    }
    url = base_url + "?" + urllib.parse.urlencode(params)

    try:
        from services import sortie_http
        reponse = sortie_http.demander("GET", url, schemas=("http", "https"), delai=15, plafond=20 * 1024 * 1024)
        if reponse.statut != 200:
            raise ValueError(f"le serveur répond {reponse.statut}")
        xml_data = reponse.contenu
    except Exception as e:
        raise RuntimeError(f"Erreur SRU ({source['nom']}): {e}")

    try:
        root = ET.fromstring(xml_data)
    except ET.ParseError as e:
        raise RuntimeError(f"XML invalide ({source['nom']}): {e}")

    # Chercher les records dans la réponse SRU
    results = []
    records_container = root.find(f"{{{NS_SRU}}}records")
    if records_container is None:
        # Essayer sans namespace
        records_container = root.find("records")

    if records_container is not None:
        for record_el in records_container:
            # Chercher recordData
            rd = record_el.find(f"{{{NS_SRU}}}recordData")
            if rd is None:
                rd = record_el.find("recordData")
            if rd is None:
                continue
            # Le record MARC est imbriqué dans recordData
            marc_el = None
            for child in rd:
                marc_el = child
                break
            if marc_el is None:
                continue
            try:
                parsed = _parse_marcxml_record(marc_el)
                if parsed["zones"]:
                    results.append(parsed)
            except Exception:
                continue

    return results


# ── Z39.50 ─────────────────────────────────────────────────────────────────────

_Z3950_ATTR = {
    "isbn":   "@attr 1=7",
    "issn":   "@attr 1=8",
    "titre":  "@attr 1=4",
    "auteur": "@attr 1=1003",
}
# Syntaxes acceptées par l'option `format` de yaz-client.
_Z3950_FORMATS = {"UNIMARC", "USMARC", "MARC21", "XML", "SUTRS"}


def _sanitize(value: str) -> str:
    """Neutralise tout ce qui pourrait sortir de la chaîne PQF / injecter une
    commande yaz-client (guillemets, retours ligne, caractères de contrôle)."""
    return re.sub(r'[\r\n"\\]', " ", str(value)).strip()


def search_z3950(source: dict, query_type: str, query_value: str, max_records: int = 10) -> list:
    """Recherche Z39.50 via yaz-client (toolkit YAZ).

    Interroge un serveur Z39.50 tiers et dérive les notices au format interne,
    identique au retour SRU. yaz-client est la référence du domaine (même base
    que les SIGB libres) et gère l'encodage du protocole de façon fiable.
    """
    yaz = shutil.which("yaz-client")
    if not yaz:
        raise RuntimeError("yaz-client introuvable (paquet 'yaz' à installer dans l'image).")

    attr = _Z3950_ATTR.get(query_type, "@attr 1=4")
    term = _sanitize(query_value)
    if not term:
        return []
    host = _sanitize(source["host"])
    port = int(source["port"])
    dbname = _sanitize(source.get("database_name", "")) or "Default"
    syntax = str(source.get("record_syntax", "UNIMARC")).upper()
    if syntax not in _Z3950_FORMATS:
        syntax = "UNIMARC"
    n = max(1, min(int(max_records), 50))

    # Source réglée à l'écran : le serveur ne se connecte jamais à une machine interne.
    from services import sortie_http
    sortie_http.verifier_adresse(f"https://{host}:{port}/")
    cmds = [f"open tcp:{host}:{port}/{dbname}"]
    if source.get("username"):
        cmds.append(f"auth {_sanitize(source['username'])} {_sanitize(source.get('password',''))}")
    cmds += [f"format {syntax.lower()}", f'find {attr} "{term}"', f"show 1+{n}", "quit", ""]

    with tempfile.TemporaryDirectory() as tmp:
        cmd_file = os.path.join(tmp, "cmds")
        marc_file = os.path.join(tmp, "out.marc")
        with open(cmd_file, "w", encoding="utf-8") as f:
            f.write("\n".join(cmds))
        try:
            subprocess.run([yaz, "-m", marc_file, "-f", cmd_file],
                           capture_output=True, timeout=45, check=False)
        except subprocess.TimeoutExpired:
            raise RuntimeError(f"Z39.50 : délai dépassé en interrogeant {host}:{port}")
        if not os.path.exists(marc_file) or os.path.getsize(marc_file) == 0:
            return []
        raw = open(marc_file, "rb").read()

    results = []
    try:
        import io
        import pymarc
        for mr in pymarc.MARCReader(io.BytesIO(raw), to_unicode=True, force_utf8=True):
            if mr is None:
                continue
            zones = _pymarc_to_zones(mr)
            if zones:
                results.append({"zones": zones, "preview": _preview(zones)})
            if len(results) >= n:
                break
    except Exception:
        pass
    return results


def _pymarc_to_zones(record) -> list:
    """Convertit un record pymarc en liste de zones internes.

    API pymarc >= 5 : `field.subfields` est une liste de `Subfield(code, value)`
    (et non plus une liste plate code/valeur)."""
    zones = []
    for field in record.fields:
        tag = field.tag
        if field.is_control_field():
            val = (field.data or "").strip()
            if val:
                zones.append({"code": tag, "ind1": " ", "ind2": " ",
                              "sous_zones": [{"code": "a", "valeur": val, "position": 0}]})
            continue
        ind1 = field.indicator1 or " "
        ind2 = field.indicator2 or " "
        subs = []
        for pos, sf in enumerate(field.subfields):
            val = (sf.value or "").strip()
            if val:
                subs.append({"code": sf.code, "valeur": val, "position": pos})
        if subs:
            zones.append({"code": tag, "ind1": ind1, "ind2": ind2, "sous_zones": subs})
    return zones


# ── Dispatch ───────────────────────────────────────────────────────────────────

def search_catalog(source: dict, query_type: str, query_value: str, max_records: int = 10) -> list:
    """Point d'entrée unifié."""
    if not query_value.strip():
        return []
    protocole = source.get("protocole", "sru")
    if protocole == "sru":
        return search_sru(source, query_type, query_value, max_records)
    elif protocole == "z3950":
        return search_z3950(source, query_type, query_value, max_records)
    else:
        raise RuntimeError(f"Protocole inconnu: {protocole}")
