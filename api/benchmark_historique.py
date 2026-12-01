"""Mesure du coût de l'historique de catalogage sur un chargement de masse.

Question posée : écrire une ligne d'historique par notice ralentit-il une reprise
de plusieurs centaines de milliers de notices ? La réponse ne se devine pas, elle
se mesure — d'où ce script, qui charge deux fois le même lot de notices
synthétiques, une fois sans historique et une fois avec, dans les conditions
d'un chargement de masse (INSERT multi-lignes, contrôles de clés étrangères
désactivés, commit toutes les 10 000 notices).

Usage :
    docker exec quadrisigb-api python3 benchmark_historique.py [--notices 100000]

Les deux passes travaillent sur la même base, vidée entre les deux, pour que le
cache et le disque soient dans le même état de part et d'autre.
"""
import argparse
import os
import time

import mysql.connector

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "db"),
    "database": os.getenv("DB_NAME", "quadrisigb_db"),
    "user": os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASS", "changeme"),
}

LOT = 2000            # notices par INSERT multi-lignes
COMMIT_TOUTES_LES = 10000
CIBLE_REPRISE = 495000  # volumétrie annoncée pour la reprise de référence

# Profil d'une notice courante : 12 zones, 26 sous-zones. C'est l'ordre de
# grandeur relevé sur les fichiers UNIMARC de la BnF.
ZONES_PAR_NOTICE = 12
SOUS_ZONES_PAR_ZONE = 2


def _notice_synthetique(i: int):
    zones = []
    for z in range(ZONES_PAR_NOTICE):
        code = ("200", "210", "215", "225", "300", "330", "410", "606",
                "676", "700", "701", "801")[z % 12]
        sous = [("a", f"Valeur {code}a de la notice {i}"),
                ("b", f"Valeur {code}b de la notice {i}")][:SOUS_ZONES_PAR_ZONE]
        zones.append((code, sous))
    return "monographie", zones


def _vider(cur, conn):
    cur.execute("SET FOREIGN_KEY_CHECKS = 0")
    for table in ("sous_zones", "zones", "notice_hist", "exemplaires", "notices"):
        cur.execute(f"TRUNCATE TABLE {table}")
    cur.execute("SET FOREIGN_KEY_CHECKS = 1")
    conn.commit()


def _inserer_lot(cur, lot, avec_historique: bool):
    """Insère un lot de notices. Renvoie le temps passé dans les seules écritures
    d'historique, pour pouvoir isoler ce que coûte la trace."""
    vals = ", ".join(["(%s, 'valide')"] * len(lot))
    cur.execute(f"INSERT INTO notices (type_doc, statut) VALUES {vals}",
                [td for td, _ in lot])
    premier = cur.lastrowid
    ids = list(range(premier, premier + len(lot)))

    lignes_zones = []
    meta = []
    for nid, (_, zones) in zip(ids, lot):
        for pos, (code, sous) in enumerate(zones):
            lignes_zones.append((nid, code, " ", " ", pos))
            meta.append(sous)

    vals = ", ".join(["(%s,%s,%s,%s,%s)"] * len(lignes_zones))
    cur.execute(f"INSERT INTO zones (notice_id, code, ind1, ind2, position) VALUES {vals}",
                [v for ligne in lignes_zones for v in ligne])
    premiere_zone = cur.lastrowid
    zone_ids = list(range(premiere_zone, premiere_zone + len(lignes_zones)))

    lignes_sz = []
    for zid, sous in zip(zone_ids, meta):
        for pos, (code, valeur) in enumerate(sous):
            lignes_sz.append((zid, code, valeur, pos))
    for debut in range(0, len(lignes_sz), 5000):
        tranche = lignes_sz[debut:debut + 5000]
        vals = ", ".join(["(%s,%s,%s,%s)"] * len(tranche))
        cur.execute(f"INSERT INTO sous_zones (zone_id, code, valeur, position) VALUES {vals}",
                    [v for ligne in tranche for v in ligne])

    if not avec_historique:
        return 0.0

    t0 = time.time()
    from services.historique_catalogage import journal_notice_lignes
    journal_notice_lignes(cur, [(nid, "import", "source_id", None, f"src-{nid}",
                                 "reprise", None, "Reprise de données")
                                for nid in ids])
    return time.time() - t0


def _charger(conn, nb: int, avec_historique: bool) -> tuple[float, float]:
    cur = conn.cursor()
    _vider(cur, conn)
    cur.execute("SET FOREIGN_KEY_CHECKS = 0")
    cur.execute("SET UNIQUE_CHECKS = 0")
    conn.commit()

    t0 = time.time()
    temps_hist = 0.0
    lot = []
    faites = 0
    for i in range(nb):
        lot.append(_notice_synthetique(i))
        if len(lot) >= LOT:
            temps_hist += _inserer_lot(cur, lot, avec_historique)
            faites += len(lot)
            lot = []
            if faites % COMMIT_TOUTES_LES == 0:
                conn.commit()
    if lot:
        temps_hist += _inserer_lot(cur, lot, avec_historique)
    conn.commit()
    duree = time.time() - t0

    cur.execute("SET FOREIGN_KEY_CHECKS = 1")
    cur.execute("SET UNIQUE_CHECKS = 1")
    conn.commit()
    cur.close()
    return duree, temps_hist


def _taille_mo(conn, table: str) -> float:
    cur = conn.cursor()
    cur.execute("SELECT ROUND((data_length + index_length)/1024/1024, 1) "
                "FROM information_schema.tables "
                "WHERE table_schema = DATABASE() AND table_name = %s", (table,))
    row = cur.fetchone()
    cur.close()
    return float(row[0]) if row and row[0] is not None else 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--notices", type=int, default=100000)
    args = ap.parse_args()

    conn = mysql.connector.connect(**DB_CONFIG)
    conn.autocommit = False

    print(f"Chargement de {args.notices:,} notices — {ZONES_PAR_NOTICE} zones, "
          f"{ZONES_PAR_NOTICE * SOUS_ZONES_PAR_ZONE} sous-zones par notice")

    sans, _ = _charger(conn, args.notices, avec_historique=False)
    print(f"  sans historique : {sans:8.1f} s  ({args.notices / sans:,.0f} notices/s)")

    avec, temps_hist = _charger(conn, args.notices, avec_historique=True)
    print(f"  avec historique : {avec:8.1f} s  ({args.notices / avec:,.0f} notices/s)")

    ecart = avec - sans
    pct = (ecart / sans * 100) if sans else 0
    print(f"\n  écart          : {ecart:+.1f} s soit {pct:+.1f} %")
    print(f"  dont écriture de la trace elle-même : {temps_hist:.1f} s "
          f"({temps_hist / args.notices * 1e6:.1f} µs par notice)")
    print(f"  poids de notice_hist : {_taille_mo(conn, 'notice_hist')} Mo "
          f"pour {args.notices:,} lignes")

    facteur = CIBLE_REPRISE / args.notices
    print(f"\n  Extrapolation à {CIBLE_REPRISE:,} notices "
          f"(le coût est linéaire, une ligne insérée par notice) :")
    print(f"    sans historique : {sans * facteur / 60:6.1f} min")
    print(f"    avec historique : {avec * facteur / 60:6.1f} min")
    print(f"    surcoût         : {ecart * facteur / 60:+6.1f} min")

    conn.close()


if __name__ == "__main__":
    main()
