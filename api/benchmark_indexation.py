"""
Benchmark d'indexation — génère un rapport HTML horodaté de la réindexation complète.
Mesure chaque étape avec timestamps et métriques.
Usage : docker exec quadrisigb-api python3 benchmark_indexation.py
"""
import time
import json
from datetime import datetime
from db import pool

def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]

def elapsed(start):
    return round(time.time() - start, 2)

def main():
    log = []
    def step(msg, **kw):
        entry = {"time": now(), "message": msg, **kw}
        log.append(entry)
        print(f"[{entry['time']}] {msg}" + (f" — {kw}" if kw else ""))

    step("Benchmark d'indexation QuadriSIGB — Début")

    conn = pool.get_connection()
    cur = conn.cursor()

    # ── Comptage initial ─────────────────────────────────────────────────────
    cur.execute("SELECT COUNT(*) FROM notices")
    nb_notices = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM zones")
    nb_zones = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM sous_zones")
    nb_sous_zones = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM exemplaires")
    nb_exemplaires = cur.fetchone()[0]

    step("État de la base", notices=nb_notices, zones=nb_zones, sous_zones=nb_sous_zones, exemplaires=nb_exemplaires)

    # ── Test lecture notice (avec JOIN optimisé) ─────────────────────────────
    step("Test lecture notice unitaire (JOIN optimisé)")
    t0 = time.time()
    cur.execute("SELECT id FROM notices LIMIT 1")
    test_id = cur.fetchone()[0]
    cur.execute("""
        SELECT z.id AS zone_id, z.code, sz.id AS sz_id, sz.code AS sz_code, sz.valeur
        FROM zones z LEFT JOIN sous_zones sz ON sz.zone_id = z.id
        WHERE z.notice_id = %s ORDER BY z.position, sz.position
    """, (test_id,))
    _ = cur.fetchall()
    step("Lecture 1 notice", duree_ms=round((time.time() - t0) * 1000, 1))

    # ── Test lecture 100 notices ─────────────────────────────────────────────
    step("Test lecture 100 notices (JOIN)")
    t0 = time.time()
    cur.execute("SELECT id FROM notices LIMIT 100")
    ids_100 = [r[0] for r in cur.fetchall()]
    for nid in ids_100:
        cur.execute("""
            SELECT z.id, z.code, z.ind1, z.ind2, z.position,
                   sz.id, sz.code, sz.valeur, sz.position
            FROM zones z LEFT JOIN sous_zones sz ON sz.zone_id = z.id
            WHERE z.notice_id = %s ORDER BY z.position, sz.position
        """, (nid,))
        _ = cur.fetchall()
    t100 = elapsed(t0)
    step("100 notices lues", duree_sec=t100, par_notice_ms=round(t100 / 100 * 1000, 1))

    # ── Réindexation complète Meilisearch ────────────────────────────────────
    step(f"Réindexation Meilisearch — {nb_notices} notices, par lots de 500")
    t_reindex_start = time.time()

    import search_sync
    cur.execute("SELECT * FROM search_facets WHERE actif=1 ORDER BY position")
    cols = [d[0] for d in cur.description]
    facets_cfg = [dict(zip(cols, r)) for r in cur.fetchall()]
    search_sync.configure_index(facets_cfg)
    step("Index Meilisearch configuré", facettes=len(facets_cfg))

    # Charger toutes les notices par lots
    cur.execute("SELECT id FROM notices WHERE statut != 'supprime'")
    all_ids = [r[0] for r in cur.fetchall()]
    step(f"IDs chargés : {len(all_ids)}")

    batch_size = 500
    total_indexed = 0
    batch_times = []

    for i in range(0, len(all_ids), batch_size):
        t_batch = time.time()
        batch_ids = all_ids[i:i + batch_size]
        notices = []
        for nid in batch_ids:
            cur.execute("SELECT id, type_doc, statut FROM notices WHERE id=%s", (nid,))
            n = cur.fetchone()
            if not n:
                continue
            notice = {"id": n[0], "type_doc": n[1], "statut": n[2]}
            cur.execute("""
                SELECT z.id, z.code, z.ind1, z.ind2, z.position,
                       sz.id AS sz_id, sz.code AS sz_code, sz.valeur, sz.position AS sz_pos
                FROM zones z LEFT JOIN sous_zones sz ON sz.zone_id = z.id
                WHERE z.notice_id = %s ORDER BY z.position, sz.position
            """, (nid,))
            zones_map = {}
            for r in cur.fetchall():
                zid = r[0]
                if zid not in zones_map:
                    zones_map[zid] = {"id": zid, "code": r[1], "ind1": r[2], "ind2": r[3], "position": r[4], "sous_zones": []}
                if r[5]:
                    zones_map[zid]["sous_zones"].append({"id": r[5], "code": r[6], "valeur": r[7], "position": r[8]})
            notice["zones"] = list(zones_map.values())
            notices.append(notice)

        docs = [search_sync.build_document(n, facets_cfg) for n in notices]
        if docs:
            search_sync.get_index().add_documents(docs)
        total_indexed += len(docs)
        batch_time = elapsed(t_batch)
        batch_times.append(batch_time)

        if (i // batch_size) % 20 == 0 or i + batch_size >= len(all_ids):
            step(f"Lot {i // batch_size + 1}/{(len(all_ids) - 1) // batch_size + 1}", indexees=total_indexed, duree_lot_sec=batch_time)

    t_reindex_total = elapsed(t_reindex_start)
    avg_batch = round(sum(batch_times) / len(batch_times), 2) if batch_times else 0
    notices_per_sec = round(total_indexed / t_reindex_total, 1) if t_reindex_total > 0 else 0

    step("Réindexation terminée",
         total_indexees=total_indexed,
         duree_totale_sec=t_reindex_total,
         duree_totale_min=round(t_reindex_total / 60, 1),
         notices_par_seconde=notices_per_sec,
         temps_moyen_lot_sec=avg_batch)

    cur.close()
    conn.close()

    # ── Générer le rapport HTML ──────────────────────────────────────────────
    step("Génération du rapport")

    html = f"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8">
<title>Benchmark indexation QuadriSIGB — {nb_notices} notices</title>
<style>
  body {{ font-family: 'Inter', sans-serif; max-width: 900px; margin: 40px auto; padding: 0 20px; color: #1a1a2e; }}
  h1 {{ color: #D2961F; font-size: 24px; }}
  .metric {{ display: inline-block; background: #f8f9fa; border: 1px solid #e5e7eb; border-radius: 12px; padding: 16px 24px; margin: 6px; text-align: center; }}
  .metric .val {{ font-size: 28px; font-weight: 700; color: #D2961F; }}
  .metric .lab {{ font-size: 11px; color: #888; text-transform: uppercase; }}
  .log {{ font-family: 'JetBrains Mono', monospace; font-size: 12px; background: #1a1a2e; color: #e0e0e0; border-radius: 12px; padding: 20px; margin: 20px 0; overflow-x: auto; }}
  .log .ts {{ color: #D2961F; }}
  .log .msg {{ color: #fff; }}
  .log .kv {{ color: #7dd3fc; }}
  .compare {{ margin: 20px 0; }}
  .compare td {{ padding: 8px 16px; }}
  .compare th {{ text-align: left; padding: 8px 16px; background: #f1f3f5; }}
  .footer {{ text-align: center; margin-top: 40px; font-size: 11px; color: #aaa; }}
</style></head><body>
<h1>Benchmark indexation QuadriSIGB</h1>
<p>Réindexation complète de {nb_notices:,} notices UNIMARC (BnF) — {now()}</p>

<div style="margin: 24px 0;">
  <div class="metric"><div class="val">{nb_notices:,}</div><div class="lab">Notices</div></div>
  <div class="metric"><div class="val">{nb_zones:,}</div><div class="lab">Zones UNIMARC</div></div>
  <div class="metric"><div class="val">{nb_sous_zones:,}</div><div class="lab">Sous-zones</div></div>
  <div class="metric"><div class="val">{nb_exemplaires:,}</div><div class="lab">Exemplaires</div></div>
  <div class="metric"><div class="val">{round(t_reindex_total / 60, 1)}</div><div class="lab">Minutes</div></div>
  <div class="metric"><div class="val">{notices_per_sec}</div><div class="lab">Notices/sec</div></div>
</div>

<h2>Durée de réindexation, mesurée puis extrapolée</h2>
<table class="compare" border="0" cellspacing="0">
  <tr><th>Volume</th><th>Moteur</th><th>Durée</th><th>Origine du chiffre</th></tr>
  <tr><td>{nb_notices:,} notices</td><td>Meilisearch</td><td><strong>{round(t_reindex_total / 60, 1)} min</strong></td><td>mesurée sur ce run</td></tr>
  <tr><td>500 000 notices</td><td>Meilisearch</td><td><strong>~{round(t_reindex_total / 60 * 5, 0):.0f} min</strong></td><td>extrapolée linéairement</td></tr>
</table>

<h2>Journal horodaté</h2>
<div class="log">"""

    for entry in log:
        ts = entry["time"]
        msg = entry["message"]
        kv = {k: v for k, v in entry.items() if k not in ("time", "message")}
        kv_str = " — " + ", ".join(f"{k}={v}" for k, v in kv.items()) if kv else ""
        html += f'<div><span class="ts">[{ts}]</span> <span class="msg">{msg}</span><span class="kv">{kv_str}</span></div>\n'

    html += f"""</div>

<h2>Détails techniques</h2>
<ul>
  <li><strong>Moteur de recherche</strong> : Meilisearch 1.x (full-text, facettes, tolérance aux fautes)</li>
  <li><strong>Lecture DB</strong> : JOIN optimisé (2 requêtes/notice au lieu de 22 — N+1 éliminé)</li>
  <li><strong>Indexation</strong> : par lots de {batch_size} notices (pas de saturation RAM)</li>
  <li><strong>Indexation unitaire</strong> : asynchrone (ThreadPoolExecutor, non bloquant)</li>
  <li><strong>Source des notices</strong> : BnF — données ouvertes (Licence Ouverte Etalab)</li>
  <li><strong>Format</strong> : UNIMARC via SRU (MarcXchange XML)</li>
</ul>

<div class="footer">QuadriSIGB — Quadrifoglio.ai — Benchmark réalisé le {now()}</div>
</body></html>"""

    with open("/tmp/benchmark_indexation.html", "w") as f:
        f.write(html)
    print(f"\nRapport : /tmp/benchmark_indexation.html")


if __name__ == "__main__":
    main()
