import db, re
cx = db.pool.get_connection(); cur = cx.cursor(dictionary=True)
cur.execute("SELECT id, note_interne FROM exemplaires WHERE note_interne LIKE 'Reprise Sierra :%'")
rows = cur.fetchall(); w = cx.cursor(); n = 0
for r in rows:
    note = r["note_interne"]
    mp = re.search(r'(\d+)\s+prêts cumulés', note)
    mr = re.search(r'dernier retour\s+(\d{2})-(\d{2})-(\d{4})', note)
    mc = re.search(r'code gestion\s+(\S+)', note)
    nb = int(mp.group(1)) if mp else None
    dat = f"{mr.group(3)}-{mr.group(2)}-{mr.group(1)}" if mr else None
    code = mc.group(1) if mc else None
    w.execute("UPDATE exemplaires SET nb_prets_total=%s, date_derniere_circulation=%s, "
              "code_gestion=COALESCE(%s,code_gestion), note_interne=NULL WHERE id=%s",
              (nb, dat, code, r["id"])); n += 1
cx.commit(); print("exemplaires re-ventilés:", n)
