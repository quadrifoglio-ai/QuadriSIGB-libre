import db
cx = db.pool.get_connection(); cur = cx.cursor()
m = {}
for line in open("/tmp/ptype_map.tsv"):
    parts = line.rstrip("\n").split("\t")
    if len(parts) == 2: m[parts[0]] = parts[1]
# 1) un type d'abonnement par code ptype distinct
abos = {}
for pt in sorted(set(m.values())):
    nom = f"Type lecteur Sierra {pt} (à établir depuis Sierra)"
    cur.execute("SELECT id FROM types_abonnement WHERE nom=%s", (nom,))
    r = cur.fetchone()
    if r:
        abos[pt] = r[0]
    else:
        cur.execute("INSERT INTO types_abonnement (nom, type_usager, duree_mois, quota_pret, quota_reservation, tarif) "
                    "VALUES (%s,'individuel',12,0,0,0)", (nom,))
        abos[pt] = cur.lastrowid
cx.commit()
# 2) assigner via migration_map (source_id = RECORD# p...)
cur.execute("SELECT source_id, target_id FROM migration_map WHERE entite='usager'")
rows = cur.fetchall()
upd = 0
w = cx.cursor()
for src, tid in rows:
    pt = m.get(src)
    if pt and pt in abos:
        w.execute("UPDATE usagers SET type_abonnement_id=%s WHERE id=%s", (abos[pt], tid)); upd += 1
cx.commit(); w.close(); cur.close()
print("types d'abonnement créés:", len(abos), "| usagers assignés:", upd)
