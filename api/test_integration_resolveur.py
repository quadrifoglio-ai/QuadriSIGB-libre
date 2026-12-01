"""Épreuve d'intégration du résolveur de liens.

Exige une base réelle et un accès à la base de connaissance nationale. Elle
vérifie ce qu'un test de calcul ne peut pas voir : que le rapprochement retrouve
les notices locales, et que les trois règles d'accès sont bien appliquées par les
requêtes.

Ce qu'elle établit :

1. le rapprochement rattache les titres aux notices par PPN puis par ISSN, et ne
   défait jamais un lien posé à la main ;
2. un bouquet non actif ne donne accès à rien ;
3. un titre hors sélection ou retiré ne donne accès à rien ;
4. l'année demandée est confrontée à la couverture réelle ;
5. la priorité du bouquet départage deux accès concurrents ;
6. le résolveur retrouve une référence par son ISSN seul ;
7. la liste alphabétique et les disciplines ne montrent que l'accessible.

Usage, depuis le container API (accès réseau sortant requis) :
    docker exec quadrisigb-api python test_integration_resolveur.py
"""
import sys

import mysql.connector

sys.path.insert(0, "/api")
sys.path.insert(0, ".")

import init_db
from services import resolveur as R
from services import ressources_electroniques as RE

conn = mysql.connector.connect(host="db", user="root", password="changeme",
                               database="quadrisigb_db")

# ── Schéma minimal : notices, zones, sous-zones, puis les tables du module ─────
cur = conn.cursor()
cur.execute("""CREATE TABLE IF NOT EXISTS notices (
    id INT AUTO_INCREMENT PRIMARY KEY, type_doc VARCHAR(40),
    statut VARCHAR(20) DEFAULT 'valide')""")
cur.execute("""CREATE TABLE IF NOT EXISTS zones (
    id INT AUTO_INCREMENT PRIMARY KEY, notice_id INT NOT NULL, code VARCHAR(3),
    ind1 CHAR(1) DEFAULT ' ', ind2 CHAR(1) DEFAULT ' ', position INT DEFAULT 0,
    INDEX idx_notice (notice_id), INDEX idx_code (code))""")
cur.execute("""CREATE TABLE IF NOT EXISTS sous_zones (
    id INT AUTO_INCREMENT PRIMARY KEY, zone_id INT NOT NULL, code CHAR(1),
    valeur TEXT, position INT DEFAULT 0, INDEX idx_zone (zone_id))""")
conn.commit()
cur.close()
init_db.add_ressources_electroniques_tables(conn)

echecs = []


def verifier(libelle, obtenu, attendu):
    ok = obtenu == attendu
    print(f"   {'OK  ' if ok else 'ECHEC'} {libelle} : {obtenu!r}"
          + ("" if ok else f" (attendu {attendu!r})"))
    if not ok:
        echecs.append(libelle)


def creer_notice(conn, zones):
    """zones = [(code_zone, code_sous_zone, valeur)]"""
    cur = conn.cursor()
    cur.execute("INSERT INTO notices (type_doc, statut) VALUES ('periodique','valide')")
    nid = cur.lastrowid
    for i, (zone, sz, valeur) in enumerate(zones):
        cur.execute("INSERT INTO zones (notice_id, code, position) VALUES (%s,%s,%s)",
                    (nid, zone, i))
        cur.execute("INSERT INTO sous_zones (zone_id, code, valeur) VALUES (%s,%s,%s)",
                    (cur.lastrowid, sz, valeur))
    conn.commit()
    cur.close()
    return nid


# ── 1. Import réel puis rapprochement ─────────────────────────────────────────
print("\n1) import réel et rapprochement")
IDENT = "CAIRN_COUPERIN_REVUES-EDUCATION"
r = RE.importer_depuis_bacon(conn, IDENT, acteur="epreuve")
bid = r["bouquet_id"]
print(f"   bouquet {bid} : {r['titres_crees']} titres chargés")

cur = conn.cursor(dictionary=True)
cur.execute("""SELECT id, publication_title, best_ppn, online_identifier
               FROM re_titres WHERE bouquet_id=%s AND best_ppn IS NOT NULL
               ORDER BY id LIMIT 1""", (bid,))
avec_ppn = cur.fetchone()
cur.execute("""SELECT id, publication_title, online_identifier
               FROM re_titres WHERE bouquet_id=%s AND online_identifier IS NOT NULL
                 AND id <> %s ORDER BY id LIMIT 1""", (bid, avec_ppn["id"]))
avec_issn = cur.fetchone()

n_ppn = creer_notice(conn, [("003", "a", f"http://www.sudoc.fr/{avec_ppn['best_ppn']}"),
                            ("200", "a", avec_ppn["publication_title"])])
n_issn = creer_notice(conn, [("011", "a", avec_issn["online_identifier"]),
                             ("200", "a", avec_issn["publication_title"])])
# Lien posé à la main sur un troisième titre : il ne doit pas bouger.
cur.execute("SELECT id FROM re_titres WHERE bouquet_id=%s ORDER BY id DESC LIMIT 1", (bid,))
t_manuel = cur.fetchone()["id"]
n_manuel = creer_notice(conn, [("200", "a", "Notice rattachée à la main")])
c = conn.cursor()
c.execute("UPDATE re_titres SET notice_id=%s WHERE id=%s", (n_manuel, t_manuel))
conn.commit(); c.close()

comptes = R.rapprocher_notices(conn)
print(f"   {comptes}")
cur.execute("SELECT notice_id FROM re_titres WHERE id=%s", (avec_ppn["id"],))
verifier("rattachement par PPN", cur.fetchone()["notice_id"], n_ppn)
cur.execute("SELECT notice_id FROM re_titres WHERE id=%s", (avec_issn["id"],))
verifier("rattachement par ISSN", cur.fetchone()["notice_id"], n_issn)
cur.execute("SELECT notice_id FROM re_titres WHERE id=%s", (t_manuel,))
verifier("lien manuel intact", cur.fetchone()["notice_id"], n_manuel)

# ── 2. Un bouquet non actif ne donne accès à rien ─────────────────────────────
print("\n2) statut du bouquet")
verifier("bouquet non actif", R.acces_pour_notice(conn, n_ppn), [])
c = conn.cursor()
c.execute("UPDATE re_bouquets SET statut='en_test' WHERE id=%s", (bid,)); conn.commit()
verifier("en test, vue lecteur", R.acces_pour_notice(conn, n_ppn), [])
verifier("en test, vue professionnelle",
         len(R.acces_pour_notice(conn, n_ppn, inclure_test=True)), 1)
c.execute("UPDATE re_bouquets SET statut='actif' WHERE id=%s", (bid,)); conn.commit()
verifier("actif, vue lecteur", len(R.acces_pour_notice(conn, n_ppn)), 1)

# ── 3. Sélection et retrait ───────────────────────────────────────────────────
print("\n3) sélection et retrait")
c.execute("UPDATE re_titres SET selectionne=0 WHERE id=%s", (avec_ppn["id"],)); conn.commit()
verifier("hors sélection", R.acces_pour_notice(conn, n_ppn), [])
c.execute("UPDATE re_titres SET selectionne=1, retire=1, retire_le=NOW() WHERE id=%s",
          (avec_ppn["id"],)); conn.commit()
verifier("titre retiré", R.acces_pour_notice(conn, n_ppn), [])
c.execute("UPDATE re_titres SET retire=0, retire_le=NULL WHERE id=%s", (avec_ppn["id"],))
conn.commit()

# ── 4. Période de validité du bouquet ─────────────────────────────────────────
print("\n4) période de validité du bouquet")
c.execute("UPDATE re_bouquets SET date_fin='2020-12-31' WHERE id=%s", (bid,)); conn.commit()
verifier("abonnement échu", R.acces_pour_notice(conn, n_ppn), [])
c.execute("UPDATE re_bouquets SET date_fin=NULL WHERE id=%s", (bid,)); conn.commit()

# ── 5. Couverture et priorité ─────────────────────────────────────────────────
print("\n5) couverture et priorité entre deux bouquets")
c.execute("""UPDATE re_titres SET date_first_issue_online='2010',
             date_last_issue_online='2020', embargo_info=NULL, coverage_depth='fulltext'
             WHERE id=%s""", (avec_ppn["id"],)); conn.commit()
verifier("année couverte", len(R.acces_pour_notice(conn, n_ppn, an=2015)), 1)
verifier("année trop ancienne", R.acces_pour_notice(conn, n_ppn, an=1990), [])
verifier("année trop récente", R.acces_pour_notice(conn, n_ppn, an=2024), [])

r2 = RE.importer_depuis_bacon(conn, "CAIRN_COUPERIN_REVUES-PSYCHOLOGIE", acteur="epreuve")
bid2 = r2["bouquet_id"]
c.execute("UPDATE re_bouquets SET statut='actif', priorite=10 WHERE id=%s", (bid2,))
c.execute("""INSERT INTO re_titres (bouquet_id, publication_title, notice_id,
             online_identifier, date_first_issue_online, coverage_depth, selectionne)
             VALUES (%s, 'Doublon prioritaire', %s, '9999-0001', '2000', 'fulltext', 1)""",
          (bid2, n_ppn))
conn.commit()
acces = R.acces_pour_notice(conn, n_ppn, an=2015)
verifier("deux accès trouvés", len(acces), 2)
verifier("le bouquet prioritaire passe devant", acces[0]["titre"], "Doublon prioritaire")

# ── 6. Résolveur par identifiant seul ─────────────────────────────────────────
print("\n6) résolveur par ISSN")
verifier("ISSN avec tirets", len(R.resoudre(conn, issn="9999-0001", annee_demandee=2015)), 1)
verifier("ISSN sans tiret", len(R.resoudre(conn, issn="99990001", annee_demandee=2015)), 1)
verifier("ISSN inconnu", R.resoudre(conn, issn="0000-0000"), [])
verifier("aucun critère", R.resoudre(conn), [])
verifier("hors couverture", R.resoudre(conn, issn="9999-0001", annee_demandee=1990), [])

# ── 7. Listes publiques ───────────────────────────────────────────────────────
print("\n7) listes publiques")
c.execute("""INSERT INTO re_champs_locaux (portee, cible_id, cle, valeur)
             VALUES ('bouquet',%s,'discipline','Sciences de l éducation')""", (bid,))
conn.commit()
disc = R.disciplines(conn)
verifier("une discipline déclarée", [d["discipline"] for d in disc],
         ["Sciences de l éducation"])
liste = R.liste_ressources(conn, page=1, par_page=5)
print(f"   liste alphabétique : {liste['total']} ressources accessibles, "
      f"{len(liste['ressources'])} affichées")
verifier("la liste n'est pas vide", liste["total"] > 0, True)
par_disc = R.liste_ressources(conn, discipline="Sciences de l éducation")
verifier("filtre par discipline plus restrictif",
         par_disc["total"] <= liste["total"] and par_disc["total"] > 0, True)
lettre = R.liste_ressources(conn, lettre="A")
verifier("filtre par lettre", all(r["publication_title"].upper().startswith("A")
                                  for r in lettre["ressources"]), True)
# Un bouquet éteint disparaît des listes publiques.
c.execute("UPDATE re_bouquets SET statut='non_actif'"); conn.commit()
verifier("tout éteint : liste vide", R.liste_ressources(conn)["total"], 0)
verifier("tout éteint : aucune discipline", R.disciplines(conn), [])

cur.close(); c.close(); conn.close()
print("\n" + ("ÉPREUVE RÉUSSIE" if not echecs
              else f"ÉCHECS : {len(echecs)} -> {echecs}"))
sys.exit(1 if echecs else 0)
