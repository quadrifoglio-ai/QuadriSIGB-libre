import json, re, db

# Commune portée sur les sites créés : à adapter avant toute reprise réelle.
VILLE_PAR_DEFAUT = "Villebourg"

refs = json.load(open('/app/migration/config/references.json'))['localisations']
bycode = {x['code']: x for x in refs}
bylib = {}
for x in refs:
    bylib.setdefault(x['libelle'], x)

def chain(code):
    out=[]; seen=set()
    while code and code in bycode and code not in seen:
        seen.add(code); out.append(bycode[code]); code=bycode[code]['parent']
    return out[::-1]

def norm(s): return re.sub(r'\s+',' ', s).strip().lower()

def strip_prefix(s, pref):
    if not pref: return s
    if norm(s).startswith(norm(pref)):
        r = re.sub(r'\s+',' ', s).strip()[len(re.sub(r'\s+',' ', pref).strip()):].strip()
        return r or s
    return s

def decomp(val):
    n = bycode.get(val) or bylib.get(val)
    if not n: return None
    ch = chain(n['code'])
    site_code = ch[0]['code']; site = ch[0]['libelle']; leaf = ch[-1]['libelle']
    if len(ch) >= 3:
        section = strip_prefix(ch[1]['libelle'], site)
        loc = strip_prefix(leaf, ch[1]['libelle'])
        if norm(loc) == norm(leaf): loc = strip_prefix(leaf, site)
    elif len(ch) == 2:
        section = 'Général'; loc = strip_prefix(leaf, site)
    else:
        section = 'Général'; loc = site
    return site_code, site, section, (loc or leaf)

cx = db.pool.get_connection(); cur = cx.cursor()

# 1) sites : upsert bibliothèques par code racine
cur.execute("SELECT DISTINCT localisation FROM exemplaires WHERE localisation IS NOT NULL AND localisation<>''")
vals = [r[0] for r in cur.fetchall()]
site_map = {}   # site_code -> site_id
for v in vals:
    d = decomp(v)
    if not d: continue
    sc, sl = d[0], d[1]
    if sc in site_map: continue
    cur.execute("SELECT id FROM sites WHERE code=%s", (sc,))
    row = cur.fetchone()
    if row: site_map[sc] = row[0]
    else:
        cur.execute("INSERT INTO sites (code, nom, ville) VALUES (%s,%s,%s)", (sc, sl, VILLE_PAR_DEFAUT))
        site_map[sc] = cur.lastrowid
cx.commit()
print("sites:", len(site_map))

# 2) recâbler les exemplaires par id (pas de collision)
cur.execute("SELECT id, localisation FROM exemplaires WHERE localisation IS NOT NULL AND localisation<>''")
rows = cur.fetchall()
upd = []
triplets = set()
for eid, val in rows:
    d = decomp(val)
    if not d: continue
    sc, sl, section, loc = d
    sid = site_map[sc]
    upd.append((sid, section, loc, eid))
    triplets.add((sid, section, loc))
w = cx.cursor()
w.executemany("UPDATE exemplaires SET site_id=%s, section=%s, localisation=%s WHERE id=%s", upd)
cx.commit()
print("exemplaires recâblés:", len(upd))

# 3) refs_localisation : triplets pour les listes du formulaire
for sid, section, loc in triplets:
    w.execute("INSERT IGNORE INTO refs_localisation (site_id, section, localisation) VALUES (%s,%s,%s)", (sid, section, loc))
cx.commit()
print("triplets refs_localisation:", len(triplets))
cx.close()
