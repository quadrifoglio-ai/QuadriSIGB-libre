"""
Aspiration de notices BnF via SRU — données ouvertes (Licence Ouverte Etalab).
Insère directement dans QuadriSIGB.
Usage : docker exec quadrisigb-api python3 harvest_bnf.py [nb_notices]
"""
import sys
import xml.etree.ElementTree as ET
import urllib.request
import urllib.parse
import random
import time
from db import pool

SRU_BASE = "https://catalogue.bnf.fr/api/SRU"
NS = {
    "srw": "http://www.loc.gov/zing/srw/",
    "mxc": "info:lc/xmlns/marcxchange-v2",
}

# Termes de recherche variés pour diversifier le fonds
QUERIES = [
    'bib.title all "roman"',
    'bib.title all "histoire"',
    'bib.title all "enfant"',
    'bib.title all "guide"',
    'bib.title all "cuisine"',
    'bib.title all "voyage"',
    'bib.title all "sciences"',
    'bib.title all "musique"',
    'bib.title all "art"',
    'bib.title all "philosophie"',
    'bib.title all "poésie"',
    'bib.title all "théâtre"',
    'bib.title all "conte"',
    'bib.title all "album"',
    'bib.title all "aventure"',
    'bib.title all "amour"',
    'bib.title all "guerre"',
    'bib.title all "nature"',
    'bib.title all "sport"',
    'bib.title all "photographie"',
    'bib.title all "jardin"',
    'bib.title all "mer"',
    'bib.title all "montagne"',
    'bib.title all "polar"',
    'bib.title all "fantastique"',
    'bib.title all "manga"',
    'bib.title all "bande dessinée"',
    'bib.title all "dictionnaire"',
    'bib.title all "psychologie"',
    'bib.title all "économie"',
]

SECTIONS = ["Adulte", "Adulte", "Adulte", "Jeunesse", "Ado"]
LOCALISATIONS = ["Rez-de-chaussée", "1er étage", "Espace multimédia", "Salle d'étude"]


def fetch_sru(query, start=1, max_records=50):
    """Requête SRU vers la BnF."""
    params = urllib.parse.urlencode({
        "version": "1.2",
        "operation": "searchRetrieve",
        "query": query,
        "maximumRecords": str(max_records),
        "startRecord": str(start),
        "recordSchema": "unimarcXchange",
    })
    url = f"{SRU_BASE}?{params}"
    try:
        req = urllib.request.urlopen(url, timeout=30)
        return ET.parse(req).getroot()
    except Exception as e:
        print(f"  Erreur SRU: {e}")
        return None


def parse_record(record_el):
    """Parse un record MarcXchange en dict de zones/sous-zones."""
    rec = record_el.find(".//mxc:record", NS)
    if rec is None:
        return None

    zones = []
    for df in rec.findall("mxc:datafield", NS):
        tag = df.get("tag", "")
        if not tag or tag.startswith("00"):
            continue
        ind1 = df.get("ind1", " ") or " "
        ind2 = df.get("ind2", " ") or " "
        sous_zones = []
        for sf in df.findall("mxc:subfield", NS):
            code = sf.get("code", "")
            valeur = (sf.text or "").strip()
            if code and valeur:
                sous_zones.append({"code": code, "valeur": valeur})
        if sous_zones:
            zones.append({"code": tag, "ind1": ind1, "ind2": ind2, "sous_zones": sous_zones})

    if not zones:
        return None

    # Déterminer type_doc
    type_doc = "monographie"
    for z in zones:
        if z["code"] == "011":
            type_doc = "periodique"
            break
        if z["code"] == "200":
            for sz in z["sous_zones"]:
                if sz["code"] == "b" and "DVD" in sz["valeur"].upper():
                    type_doc = "dvd"
                    break

    return {"type_doc": type_doc, "zones": zones}


def insert_notice(cur, conn, record, site_ids):
    """Insère une notice + zones + sous-zones + exemplaire dans la DB."""
    type_doc = record["type_doc"]
    cur.execute("INSERT INTO notices (type_doc, statut) VALUES (%s, 'valide')", (type_doc,))
    notice_id = cur.lastrowid

    for i, zone in enumerate(record["zones"]):
        cur.execute("INSERT INTO zones (notice_id, code, ind1, ind2, position) VALUES (%s,%s,%s,%s,%s)",
                    (notice_id, zone["code"], zone["ind1"], zone["ind2"], i))
        zone_id = cur.lastrowid
        for j, sz in enumerate(zone["sous_zones"]):
            cur.execute("INSERT INTO sous_zones (zone_id, code, valeur, position) VALUES (%s,%s,%s,%s)",
                        (zone_id, sz["code"], sz["valeur"][:500], j))

    # Créer 1 exemplaire
    # Extraire la cote depuis l'auteur (zone 700$a) ou le titre (zone 200$a)
    auteur_nom = ""
    titre = ""
    isbn = ""
    for z in record["zones"]:
        if z["code"] == "700":
            for sz in z["sous_zones"]:
                if sz["code"] == "a":
                    auteur_nom = sz["valeur"]
        elif z["code"] == "200":
            for sz in z["sous_zones"]:
                if sz["code"] == "a":
                    titre = sz["valeur"]
        elif z["code"] == "010":
            for sz in z["sous_zones"]:
                if sz["code"] == "a":
                    isbn = sz["valeur"]

    prefix = "R" if type_doc == "monographie" else ("DVD" if type_doc == "dvd" else "P")
    cote = f"{prefix} {auteur_nom[:3].upper()}" if auteur_nom else f"{prefix} {titre[:3].upper()}"
    section = random.choice(SECTIONS)
    site_id = random.choice(site_ids) if site_ids else None
    cb = f"BNF{notice_id:07d}"

    cur.execute("""
        INSERT INTO exemplaires (notice_id, code_barres, cote, section, localisation, type_doc, statut, pret_possible, date_acquisition, site_id)
        VALUES (%s,%s,%s,%s,%s,%s,'disponible',1,CURDATE(),%s)
    """, (notice_id, cb, cote, section, random.choice(LOCALISATIONS), type_doc, site_id))

    return notice_id


def main():
    target = int(sys.argv[1]) if len(sys.argv) > 1 else 100000
    print(f"=== Aspiration BnF — cible : {target} notices ===")

    conn = pool.get_connection()
    cur = conn.cursor()

    # Sites disponibles
    cur.execute("SELECT id FROM sites")
    site_ids = [r[0] for r in cur.fetchall()]

    total = 0
    batch_count = 0
    records_per_query = min(50, max(10, target // len(QUERIES)))

    for query in QUERIES:
        if total >= target:
            break

        remaining = target - total
        pages = min(remaining // 50 + 1, records_per_query // 50 + 1, 40)  # Max 40 pages par query (2000 notices)

        print(f"\nRequête: {query}")
        for page in range(pages):
            if total >= target:
                break

            start = page * 50 + 1
            root = fetch_sru(query, start=start, max_records=50)
            if root is None:
                time.sleep(2)
                continue

            records = root.findall(".//srw:record", NS)
            if not records:
                break

            for rec_el in records:
                if total >= target:
                    break
                try:
                    record = parse_record(rec_el)
                    if record:
                        insert_notice(cur, conn, record, site_ids)
                        total += 1
                        batch_count += 1
                except Exception as e:
                    continue

                # Commit par lots de 500
                if batch_count >= 500:
                    conn.commit()
                    print(f"  {total} notices insérées...")
                    batch_count = 0

            # Pause pour ne pas surcharger l'API BnF
            time.sleep(0.3)

    # Dernier commit
    if batch_count > 0:
        conn.commit()

    cur.close()
    conn.close()

    print(f"\n=== Aspiration terminée : {total} notices BnF importées ===")
    print("Lancer la réindexation : POST /api/search/reindex")


if __name__ == "__main__":
    main()
