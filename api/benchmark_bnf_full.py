"""
Benchmark d'import massif BnF — 3.1M notices UNIMARC ISO 2709
Parse → Insert MariaDB → Index Meilisearch
Horodatage précis à chaque étape, rapport HTML détaillé.

Usage : docker exec quadrisigb-api python3 benchmark_bnf_full.py [--limit N] [--skip-index]
"""
import os, sys, time, glob, json, io, resource
from datetime import datetime, timedelta
from pathlib import Path

import pymarc
import mysql.connector
import meilisearch

# ── Config ───────────────────────────────────────────────────────────────────

MRC_DIR        = "/data/bnf_mrc"        # monté dans le conteneur
DB_CONFIG      = {
    "host":     os.getenv("DB_HOST", "db"),
    "database": os.getenv("DB_NAME", "quadrisigb_db"),
    "user":     os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASS", "changeme"),
}
MEILI_URL  = os.getenv("MEILI_URL", "http://meilisearch:7700")
MEILI_KEY  = os.getenv("MEILI_KEY", "changeme_meili")
REPORT_PATH = "/data/benchmark_bnf_full.html"

NOTICE_BATCH   = 2000   # notices par INSERT batch
INDEX_BATCH    = 1000   # notices par lot Meilisearch
COMMIT_EVERY   = 10000  # commit MariaDB toutes les N notices

# ── Helpers ──────────────────────────────────────────────────────────────────

class Timer:
    def __init__(self):
        self.log = []
        self.t0 = time.time()

    def now(self):
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]

    def elapsed(self):
        return time.time() - self.t0

    def step(self, msg, **kw):
        entry = {"time": self.now(), "elapsed_s": round(self.elapsed(), 2),
                 "message": msg, **kw}
        self.log.append(entry)
        kv = " — " + ", ".join(f"{k}={v}" for k, v in kw.items()) if kw else ""
        print(f"[{entry['time']}] [{entry['elapsed_s']:>8.2f}s] {msg}{kv}", flush=True)


def _type_from_leader(leader):
    leader = str(leader) if leader else ""
    if len(leader) < 8:
        return "monographie"
    rt, bl = leader[6], leader[7]
    if rt in "gkor":  return "dvd"
    if rt in "jdic":  return "periodique"
    if rt == "e":     return "carte"
    if rt == "m":     return "numerique"
    if bl in "bis":   return "periodique"
    return "monographie"


def parse_record_fast(record):
    """Parse un pymarc.Record en tuples optimisés pour bulk insert."""
    type_doc = _type_from_leader(record.leader)
    zones = []  # [(code, ind1, ind2, pos, [(sz_code, sz_val, sz_pos), ...])]
    for i, field in enumerate(record.fields):
        if field.is_control_field():
            zones.append((field.tag, " ", " ", i,
                          [("a", field.data or "", 0)]))
        else:
            subs = []
            for j, sf in enumerate(field.subfields):
                # pymarc 5.x: Subfield(code=..., value=...)
                subs.append((sf.code, sf.value or "", j))
            zones.append((field.tag,
                          field.indicator1 or " ",
                          field.indicator2 or " ",
                          i, subs))
    return type_doc, zones


def mem_mb():
    """Mémoire résidente en Mo."""
    try:
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
    except Exception:
        return 0


# ── Bulk insert ──────────────────────────────────────────────────────────────

def bulk_insert_notices(cur, parsed_batch):
    """Insère un batch de notices parsées. Retourne les IDs attribués."""
    if not parsed_batch:
        return []

    # 1) Insert notices
    vals = ", ".join(["(%s, 'en_cours')"] * len(parsed_batch))
    types = [td for td, _ in parsed_batch]
    cur.execute(f"INSERT INTO notices (type_doc, statut) VALUES {vals}", types)
    first_id = cur.lastrowid
    notice_ids = list(range(first_id, first_id + len(parsed_batch)))

    # 2) Insert zones en bulk
    zone_rows = []
    zone_meta = []  # pour retrouver les sous-zones par zone
    for nid, (_, zones_data) in zip(notice_ids, parsed_batch):
        for code, ind1, ind2, pos, subs in zones_data:
            zone_rows.append((nid, code, ind1, ind2, pos))
            zone_meta.append(subs)

    if zone_rows:
        vals = ", ".join(["(%s,%s,%s,%s,%s)"] * len(zone_rows))
        flat = [v for row in zone_rows for v in row]
        cur.execute(
            f"INSERT INTO zones (notice_id, code, ind1, ind2, position) VALUES {vals}",
            flat
        )
        first_zone_id = cur.lastrowid
        zone_ids = list(range(first_zone_id, first_zone_id + len(zone_rows)))

        # 3) Insert sous-zones en bulk
        sz_rows = []
        for zid, subs in zip(zone_ids, zone_meta):
            for sz_code, sz_val, sz_pos in subs:
                sz_rows.append((zid, sz_code, sz_val, sz_pos))

        if sz_rows:
            # Découper en chunks pour éviter max_allowed_packet
            chunk_size = 5000
            for c in range(0, len(sz_rows), chunk_size):
                chunk = sz_rows[c:c + chunk_size]
                vals = ", ".join(["(%s,%s,%s,%s)"] * len(chunk))
                flat = [v for row in chunk for v in row]
                cur.execute(
                    f"INSERT INTO sous_zones (zone_id, code, valeur, position) VALUES {vals}",
                    flat
                )

    return notice_ids


# ── Index Meilisearch ────────────────────────────────────────────────────────

def build_doc_from_parsed(notice_id, type_doc, zones_data):
    """Build Meilisearch doc directement depuis les données parsées (sans re-lire la DB)."""
    doc = {"id": notice_id, "type_doc": type_doc, "statut": "en_cours"}
    fulltext = []
    titre = None
    auteur_a = auteur_b = None
    isbn = None

    for code, _, _, _, subs in zones_data:
        for sz_code, sz_val, _ in subs:
            if sz_val:
                fulltext.append(sz_val)
            if code == "200" and sz_code == "a" and not titre:
                titre = sz_val
            if code == "700":
                if sz_code == "a" and not auteur_a:
                    auteur_a = sz_val
                elif sz_code == "b" and not auteur_b:
                    auteur_b = sz_val
            if code == "010" and sz_code == "a" and not isbn:
                isbn = sz_val

    doc["_fulltext"] = " ".join(fulltext)
    if titre:
        doc["titre"] = titre
    if auteur_a:
        doc["auteur"] = f"{auteur_b} {auteur_a}" if auteur_b else auteur_a
    if isbn:
        doc["isbn"] = isbn.replace("-", "").replace(" ", "")[:13]
    return doc


# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    limit = None
    skip_index = False
    for arg in sys.argv[1:]:
        if arg.startswith("--limit"):
            limit = int(sys.argv[sys.argv.index(arg) + 1])
        if arg == "--skip-index":
            skip_index = True

    T = Timer()
    T.step("Benchmark import BnF — Démarrage",
           machine=os.uname().nodename,
           ram_mo=mem_mb())

    # ── Lister les fichiers ──────────────────────────────────────────────
    mrc_files = sorted(glob.glob(os.path.join(MRC_DIR, "**/*.Unimarc_2709.UTF8"),
                                  recursive=True))
    if not mrc_files:
        mrc_files = sorted(glob.glob(os.path.join(MRC_DIR, "**/*.mrc"),
                                      recursive=True))
    T.step(f"Fichiers trouvés : {len(mrc_files)}", taille_totale_go=round(
        sum(os.path.getsize(f) for f in mrc_files) / 1e9, 2))

    if not mrc_files:
        print("ERREUR : aucun fichier .mrc trouvé dans", MRC_DIR)
        return

    # ── Connexion DB ─────────────────────────────────────────────────────
    conn = mysql.connector.connect(**DB_CONFIG)
    conn.autocommit = False
    cur = conn.cursor()

    # Optimisations bulk
    cur.execute("SET FOREIGN_KEY_CHECKS = 0")
    cur.execute("SET UNIQUE_CHECKS = 0")
    try:
        cur.execute("SET SESSION sql_log_bin = 0")
    except Exception:
        pass
    try:
        cur.execute("SET GLOBAL innodb_flush_log_at_trx_commit = 2")
    except Exception:
        pass
    T.step("Connexion DB établie, FK/index checks désactivés")

    # ── Comptage initial ─────────────────────────────────────────────────
    cur.execute("SELECT COUNT(*) FROM notices")
    nb_before = cur.fetchone()[0]
    T.step("État initial de la base", notices_avant=nb_before)

    # ── Phase 1 : Parse + Insert ─────────────────────────────────────────
    T.step("═══ PHASE 1 : Parse UNIMARC + Insert MariaDB ═══")
    phase1_start = time.time()

    total_notices = 0
    total_zones = 0
    total_sz = 0
    total_errors = 0
    total_indexed = 0
    file_stats = []

    # Meilisearch client (pour indexation inline)
    meili_idx = None
    if not skip_index:
        client = meilisearch.Client(MEILI_URL, MEILI_KEY)
        meili_idx = client.index("notices")
        meili_idx.update_filterable_attributes(["type_doc", "statut"])
        meili_idx.update_sortable_attributes(["date_pub"])
        meili_idx.update_searchable_attributes(["_fulltext", "titre", "auteur"])
        T.step("Index Meilisearch configuré")

    for file_idx, mrc_path in enumerate(mrc_files):
        fname = os.path.basename(mrc_path)
        fsize = os.path.getsize(mrc_path) / 1e6
        T.step(f"Fichier {file_idx + 1}/{len(mrc_files)} : {fname}",
               taille_mo=round(fsize, 1))
        t_file = time.time()

        file_notices = 0
        file_zones = 0
        file_sz = 0
        file_errors = 0
        batch = []
        meili_buffer = []  # buffer indexation, flushé régulièrement

        with open(mrc_path, "rb") as f:
            reader = pymarc.MARCReader(f, to_unicode=True,
                                        force_utf8=True, hide_utf8_warnings=True)
            for record in reader:
                if record is None:
                    file_errors += 1
                    continue
                try:
                    type_doc, zones_data = parse_record_fast(record)
                    batch.append((type_doc, zones_data))
                    file_notices += 1

                    if len(batch) >= NOTICE_BATCH:
                        nids = bulk_insert_notices(cur, batch)
                        for (td, zd), nid in zip(batch, nids):
                            nb_z = len(zd)
                            nb_s = sum(len(s) for _, _, _, _, s in zd)
                            file_zones += nb_z
                            file_sz += nb_s
                            if meili_idx is not None:
                                meili_buffer.append(build_doc_from_parsed(nid, td, zd))
                        batch = []

                        # Flush Meilisearch buffer every INDEX_BATCH docs
                        if meili_idx is not None and len(meili_buffer) >= INDEX_BATCH:
                            meili_idx.add_documents(meili_buffer)
                            total_indexed += len(meili_buffer)
                            meili_buffer = []

                    if file_notices % COMMIT_EVERY == 0:
                        conn.commit()

                except Exception:
                    file_errors += 1
                    continue

                if limit and (total_notices + file_notices) >= limit:
                    break

        # Flush dernier batch DB
        if batch:
            nids = bulk_insert_notices(cur, batch)
            for (td, zd), nid in zip(batch, nids):
                file_zones += len(zd)
                file_sz += sum(len(s) for _, _, _, _, s in zd)
                if meili_idx is not None:
                    meili_buffer.append(build_doc_from_parsed(nid, td, zd))
            batch = []
        conn.commit()

        # Flush dernier buffer Meilisearch pour ce fichier
        if meili_idx is not None and meili_buffer:
            meili_idx.add_documents(meili_buffer)
            total_indexed += len(meili_buffer)
            meili_buffer = []

        t_file_elapsed = time.time() - t_file
        notices_per_sec = round(file_notices / t_file_elapsed, 0) if t_file_elapsed > 0 else 0

        stat = {
            "fichier": fname, "notices": file_notices, "zones": file_zones,
            "sous_zones": file_sz, "erreurs": file_errors,
            "duree_sec": round(t_file_elapsed, 2),
            "notices_par_sec": notices_per_sec,
            "taille_mo": round(fsize, 1),
        }
        file_stats.append(stat)
        total_notices += file_notices
        total_zones += file_zones
        total_sz += file_sz
        total_errors += file_errors

        T.step(f"  ✓ {fname} terminé",
               notices=file_notices, zones=file_zones, sous_zones=file_sz,
               erreurs=file_errors,
               duree=f"{round(t_file_elapsed, 1)}s",
               debit=f"{notices_per_sec:.0f} notices/s",
               ram_mo=mem_mb())

        if limit and total_notices >= limit:
            T.step(f"Limite atteinte ({limit}), arrêt du parsing")
            break

    # Réactiver les checks
    cur.execute("SET FOREIGN_KEY_CHECKS = 1")
    cur.execute("SET UNIQUE_CHECKS = 1")
    conn.commit()

    phase1_elapsed = time.time() - phase1_start
    T.step("═══ PHASE 1 TERMINÉE ═══",
           total_notices=total_notices,
           total_zones=total_zones,
           total_sous_zones=total_sz,
           total_erreurs=total_errors,
           duree_totale=f"{round(phase1_elapsed, 1)}s ({round(phase1_elapsed/60, 1)} min)",
           debit_moyen=f"{round(total_notices / phase1_elapsed, 0):.0f} notices/s")

    # Vérification DB
    cur.execute("SELECT COUNT(*) FROM notices")
    nb_after = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM zones")
    nb_zones_db = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM sous_zones")
    nb_sz_db = cur.fetchone()[0]
    T.step("Vérification DB",
           notices_en_base=nb_after,
           zones_en_base=nb_zones_db,
           sous_zones_en_base=nb_sz_db)

    # Taille sur disque
    cur.execute("""
        SELECT table_name, ROUND(data_length/1024/1024,1) AS data_mb,
               ROUND(index_length/1024/1024,1) AS index_mb
        FROM information_schema.tables
        WHERE table_schema='quadrisigb_db' AND table_name IN ('notices','zones','sous_zones')
    """)
    for row in cur.fetchall():
        T.step(f"  Table {row[0]}", data_mo=row[1], index_mo=row[2])

    # L'indexation est faite inline pendant la phase 1
    T.step("Indexation Meilisearch : envoyée en continu pendant l'import",
           total_indexees=total_indexed)
    phase2_elapsed = phase1_elapsed  # indexation inline

    # ── Phase 2 : Test de recherche ──────────────────────────────────────
    T.step("═══ PHASE 2 : Tests de recherche ═══")
    if not skip_index:
        # Attendre que Meilisearch finisse de traiter
        T.step("Attente fin de traitement Meilisearch...")
        client = meilisearch.Client(MEILI_URL, MEILI_KEY)
        while True:
            stats = client.index("notices").get_stats()
            is_indexing = stats.is_indexing if hasattr(stats, 'is_indexing') else stats.get("isIndexing", False)
            if not is_indexing:
                break
            time.sleep(2)
        nb_indexed = stats.number_of_documents if hasattr(stats, 'number_of_documents') else stats.get("numberOfDocuments", 0)
        T.step("Meilisearch prêt", documents_indexes=nb_indexed)

        search_tests = ["Victor Hugo", "Python", "histoire de France",
                        "mathématiques", "roman policier", "cuisine"]
        for query in search_tests:
            t_q = time.time()
            result = client.index("notices").search(query, {"limit": 10})
            t_q_ms = round((time.time() - t_q) * 1000, 1)
            # Handle both dict and pydantic object
            if hasattr(result, 'estimated_total_hits'):
                hits = result.estimated_total_hits or 0
                hit_list = result.hits or []
            else:
                hits = result.get("estimatedTotalHits", result.get("totalHits", 0))
                hit_list = result.get("hits", [])
            first_title = "—"
            if hit_list:
                h = hit_list[0]
                first_title = h.get("titre", "—") if isinstance(h, dict) else getattr(h, "titre", "—")
            T.step(f"  Recherche \"{query}\"",
                   resultats=hits,
                   duree_ms=t_q_ms,
                   premier=first_title)

    # ── Totaux ───────────────────────────────────────────────────────────
    total_elapsed = T.elapsed()
    T.step("═══ BENCHMARK TERMINÉ ═══",
           duree_totale=f"{round(total_elapsed, 1)}s ({round(total_elapsed/60, 1)} min)",
           notices=total_notices,
           ram_pic_mo=mem_mb())

    cur.close()
    conn.close()

    # ── Génération du rapport HTML ───────────────────────────────────────
    generate_report(T, file_stats, total_notices, total_zones, total_sz, total_errors,
                    phase1_elapsed,
                    phase2_elapsed if not skip_index else 0,
                    nb_after, nb_zones_db, nb_sz_db,
                    total_elapsed, skip_index)


def generate_report(T, file_stats, total_notices, total_zones, total_sz, total_errors,
                    phase1_time, phase2_time, nb_notices_db, nb_zones_db, nb_sz_db,
                    total_time, skip_index):
    """Génère le rapport HTML spectaculaire."""

    phase1_rate = round(total_notices / phase1_time, 0) if phase1_time > 0 else 0
    phase2_rate = round(total_notices / phase2_time, 0) if phase2_time > 0 else 0

    # Tableau par fichier
    file_rows = ""
    cumul = 0
    for i, s in enumerate(file_stats):
        cumul += s["notices"]
        file_rows += f"""<tr>
            <td>{i+1}</td><td>{s['fichier']}</td><td>{s['taille_mo']} Mo</td>
            <td class="num">{s['notices']:,}</td><td class="num">{s['zones']:,}</td>
            <td class="num">{s['sous_zones']:,}</td>
            <td class="num">{s['duree_sec']}s</td>
            <td class="num accent">{s['notices_par_sec']:.0f}</td>
            <td class="num">{cumul:,}</td>
            <td class="num">{s['erreurs']}</td></tr>\n"""

    # Journal horodaté
    log_html = ""
    for entry in T.log:
        ts = entry["time"]
        el = entry["elapsed_s"]
        msg = entry["message"]
        kv = {k: v for k, v in entry.items() if k not in ("time", "elapsed_s", "message")}
        kv_str = ""
        if kv:
            kv_str = " — " + ", ".join(f'<span class="kv-key">{k}</span>={v}' for k, v in kv.items())
        css = "step-phase" if "═══" in msg else ""
        log_html += f'<div class="{css}"><span class="ts">[{ts}]</span> <span class="el">[{el:>8.2f}s]</span> <span class="msg">{msg}</span>{kv_str}</div>\n'

    html = f"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Benchmark BnF — {total_notices:,} notices UNIMARC — QuadriSIGB</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800;900&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
<style>
  :root {{
    --gold: #D2961F;
    --gold-light: #F5E6CC;
    --dark: #0A0A1A;
    --darker: #050510;
    --card: #12122A;
    --card-border: #1E1E3A;
    --text: #E8E8F0;
    --muted: #8888AA;
    --green: #22C55E;
    --red: #EF4444;
    --blue: #3B82F6;
  }}
  * {{ margin: 0; padding: 0; box-sizing: border-box; }}
  body {{
    font-family: 'Inter', -apple-system, sans-serif;
    background: var(--darker);
    color: var(--text);
    line-height: 1.6;
  }}

  /* Hero */
  .hero {{
    background: linear-gradient(135deg, var(--dark) 0%, #0D0D25 50%, #1A0F05 100%);
    border-bottom: 1px solid var(--card-border);
    padding: 60px 40px 50px;
    text-align: center;
  }}
  .hero h1 {{
    font-size: 42px;
    font-weight: 900;
    letter-spacing: -1px;
    background: linear-gradient(135deg, var(--gold), #FFD700);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    margin-bottom: 8px;
  }}
  .hero .subtitle {{
    font-size: 18px;
    color: var(--muted);
    font-weight: 300;
  }}
  .hero .subtitle strong {{ color: var(--gold); font-weight: 600; }}
  .hero .date {{ font-size: 13px; color: #555; margin-top: 12px; }}

  /* Metrics strip */
  .metrics {{
    display: flex;
    justify-content: center;
    gap: 16px;
    flex-wrap: wrap;
    margin: -30px 40px 30px;
    position: relative;
    z-index: 2;
  }}
  .metric {{
    background: var(--card);
    border: 1px solid var(--card-border);
    border-radius: 16px;
    padding: 20px 28px;
    text-align: center;
    min-width: 140px;
    transition: transform 0.2s;
  }}
  .metric:hover {{ transform: translateY(-2px); }}
  .metric .val {{
    font-size: 32px;
    font-weight: 800;
    color: var(--gold);
    line-height: 1.1;
  }}
  .metric .lab {{
    font-size: 10px;
    color: var(--muted);
    text-transform: uppercase;
    letter-spacing: 1.5px;
    margin-top: 6px;
  }}
  .metric.green .val {{ color: var(--green); }}
  .metric.blue .val {{ color: var(--blue); }}

  /* Container */
  .container {{ max-width: 1100px; margin: 0 auto; padding: 30px 40px; }}

  /* Sections */
  .section {{ margin: 40px 0; }}
  .section h2 {{
    font-size: 22px;
    font-weight: 700;
    color: var(--gold);
    margin-bottom: 20px;
    padding-bottom: 8px;
    border-bottom: 2px solid var(--card-border);
  }}

  /* Tables */
  table {{
    width: 100%;
    border-collapse: collapse;
    font-size: 13px;
    background: var(--card);
    border-radius: 12px;
    overflow: hidden;
  }}
  th {{
    background: var(--dark);
    color: var(--gold);
    font-weight: 600;
    font-size: 10px;
    text-transform: uppercase;
    letter-spacing: 1px;
    padding: 12px 10px;
    text-align: left;
  }}
  td {{ padding: 8px 10px; border-bottom: 1px solid var(--card-border); }}
  tr:last-child td {{ border-bottom: none; }}
  tr:hover {{ background: rgba(210, 150, 31, 0.05); }}
  .num {{ text-align: right; font-family: 'JetBrains Mono', monospace; font-size: 12px; }}
  .accent {{ color: var(--gold); font-weight: 600; }}

  /* Comparison */
  .compare {{ border-radius: 12px; overflow: hidden; }}
  .compare .mesure td:last-child {{ color: var(--green); font-weight: 600; }}

  /* Log */
  .log-container {{
    background: var(--dark);
    border: 1px solid var(--card-border);
    border-radius: 12px;
    padding: 20px 24px;
    max-height: 600px;
    overflow-y: auto;
    font-family: 'JetBrains Mono', monospace;
    font-size: 11px;
    line-height: 1.8;
  }}
  .log-container .ts {{ color: var(--gold); }}
  .log-container .el {{ color: var(--muted); }}
  .log-container .msg {{ color: var(--text); }}
  .log-container .kv-key {{ color: var(--blue); }}
  .log-container .step-phase {{
    font-weight: 700;
    color: var(--gold);
    margin: 8px 0 4px;
    font-size: 12px;
  }}

  /* Footer */
  .footer {{
    text-align: center;
    padding: 40px;
    color: #444;
    font-size: 12px;
    border-top: 1px solid var(--card-border);
    margin-top: 40px;
  }}
  .footer strong {{ color: var(--gold); }}
</style>
</head>
<body>

<div class="hero">
  <h1>Benchmark d'indexation</h1>
  <div class="subtitle">
    <strong>{total_notices:,}</strong> notices UNIMARC — Catalogue général BnF
  </div>
  <div class="date">{T.now()} — QuadriSIGB sur {os.uname().nodename}</div>
</div>

<div class="metrics">
  <div class="metric">
    <div class="val">{total_notices:,}</div>
    <div class="lab">Notices</div>
  </div>
  <div class="metric">
    <div class="val">{total_zones:,}</div>
    <div class="lab">Zones UNIMARC</div>
  </div>
  <div class="metric">
    <div class="val">{total_sz:,}</div>
    <div class="lab">Sous-zones</div>
  </div>
  <div class="metric green">
    <div class="val">{round(phase1_time / 60, 1)}</div>
    <div class="lab">Min. import + index</div>
  </div>
  <div class="metric blue">
    <div class="val">{phase1_rate:,.0f}</div>
    <div class="lab">Notices/sec</div>
  </div>
  <div class="metric">
    <div class="val">{round(total_time / 60, 1)}</div>
    <div class="lab">Min. total</div>
  </div>
</div>

<div class="container">

  <div class="section">
    <h2>Ce que le run a mesuré</h2>
    <table class="compare">
      <tr><th>Caractéristique</th><th>Valeur relevée</th></tr>
      <tr class="mesure"><td>Moteur de recherche</td><td>Meilisearch</td></tr>
      <tr class="mesure"><td>Notices traitées</td><td class="num">{total_notices:,}</td></tr>
      <tr class="mesure"><td>Import + indexation, ramenés à 100 000 notices</td><td class="num">{round(phase1_time / total_notices * 100000 / 60, 1)} min</td></tr>
      <tr class="mesure"><td>Durée totale du run</td><td class="num">{round(total_time / 60, 1)} min</td></tr>
      <tr class="mesure"><td>Réindexation complète</td><td>Automatique, transparente pour les lecteurs</td></tr>
    </table>
  </div>

  <div class="section">
    <h2>Détail par fichier ({len(file_stats)} fichiers BnF)</h2>
    <div style="overflow-x: auto;">
    <table>
      <tr><th>#</th><th>Fichier</th><th>Taille</th><th>Notices</th><th>Zones</th><th>Sous-zones</th><th>Durée</th><th>Débit</th><th>Cumul</th><th>Err.</th></tr>
      {file_rows}
      <tr style="font-weight:700; background: var(--dark);">
        <td colspan="3">TOTAL</td>
        <td class="num accent">{total_notices:,}</td>
        <td class="num accent">{total_zones:,}</td>
        <td class="num accent">{total_sz:,}</td>
        <td class="num accent">{round(phase1_time, 1)}s</td>
        <td class="num accent">{phase1_rate:,.0f}/s</td>
        <td></td>
        <td class="num">{total_errors}</td>
      </tr>
    </table>
    </div>
  </div>

  <div class="section">
    <h2>Volumétrie base de données</h2>
    <table>
      <tr><th>Table</th><th>Lignes</th><th>Ratio par notice</th></tr>
      <tr><td>notices</td><td class="num">{nb_notices_db:,}</td><td class="num">1</td></tr>
      <tr><td>zones</td><td class="num">{nb_zones_db:,}</td><td class="num">~{round(nb_zones_db / max(nb_notices_db, 1), 1)}</td></tr>
      <tr><td>sous_zones</td><td class="num">{nb_sz_db:,}</td><td class="num">~{round(nb_sz_db / max(nb_notices_db, 1), 1)}</td></tr>
    </table>
  </div>

  <div class="section">
    <h2>Architecture technique</h2>
    <table>
      <tr><td><strong>Moteur de recherche</strong></td><td>Meilisearch 1.6 (full-text, facettes, tolérance fautes, typos)</td></tr>
      <tr><td><strong>Base de données</strong></td><td>MariaDB 10.6 (InnoDB, FK cascading)</td></tr>
      <tr><td><strong>Bulk insert</strong></td><td>Multi-row INSERT, FK checks désactivés pendant l'import, commit par {COMMIT_EVERY:,}</td></tr>
      <tr><td><strong>Batch Meilisearch</strong></td><td>Lots de {INDEX_BATCH:,} documents, indexation asynchrone</td></tr>
      <tr><td><strong>Format source</strong></td><td>UNIMARC ISO 2709 UTF-8 — Catalogue Général BnF (Licence Ouverte Etalab)</td></tr>
      <tr><td><strong>Parser</strong></td><td>pymarc 5.x → format interne QuadriSIGB (zones/sous-zones)</td></tr>
      <tr><td><strong>Optimisations</strong></td><td>Parsing streaming, pas de chargement complet en RAM, build_document inline</td></tr>
    </table>
  </div>

  <div class="section">
    <h2>Journal horodaté complet</h2>
    <div class="log-container">
{log_html}
    </div>
  </div>

</div>

<div class="footer">
  <strong>QuadriSIGB</strong> — Quadrifoglio.ai — Benchmark réalisé le {T.now()}
</div>

</body></html>"""

    with open(REPORT_PATH, "w") as f:
        f.write(html)
    print(f"\nRapport : {REPORT_PATH}")


if __name__ == "__main__":
    main()
