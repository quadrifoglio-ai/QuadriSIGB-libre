import db
cx = db.pool.get_connection(); cur = cx.cursor()
ex2le = {}
for line in open("/tmp/pret_link.tsv"):
    p = line.rstrip("\n").split("\t")
    if len(p) == 2: ex2le[p[0]] = p[1]
cur.execute("SELECT source_id, target_id FROM migration_map WHERE entite='exemplaire'")
id2src = {t: s for s, t in cur.fetchall()}
cur.execute("SELECT source_id, target_id FROM migration_map WHERE entite='usager'")
le2uid = {s: t for s, t in cur.fetchall()}
cur.execute("SELECT id, exemplaire_id FROM prets WHERE usager_id IS NULL")
rows = cur.fetchall(); w = cx.cursor(); n = 0
for pid, exid in rows:
    src = id2src.get(exid)
    le = ex2le.get(src) if src else None
    uid = le2uid.get(le) if le else None
    if uid:
        w.execute("UPDATE prets SET usager_id=%s WHERE id=%s", (uid, pid)); n += 1
cx.commit(); print("prêts re-liés:", n, "/ restant NULL:", len(rows) - n)
