import db, time
from services.idref_aspirate import aspirate
cx = db.pool.get_connection()
for p in range(25):
    r = aspirate(cx, delay=0.4)
    cur = cx.cursor()
    cur.execute("SELECT COUNT(*) FROM autorites WHERE bnf_id IS NOT NULL AND (idref IS NULL OR idref='')")
    rem = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM autorites WHERE idref IS NOT NULL AND idref<>''")
    done = cur.fetchone()[0]
    cur.close()
    print(f"pass {p}: {r} | enrichies={done} restantes={rem}", flush=True)
    if rem < 30:
        print("FINI", flush=True); break
    time.sleep(15)
cx.close()
