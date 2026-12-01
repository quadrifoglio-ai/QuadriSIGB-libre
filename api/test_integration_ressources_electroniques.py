"""Épreuve d'intégration du module « Ressources électroniques ».

Contrairement aux tests unitaires, celle-ci exige une base réelle et un accès à
la base de connaissance nationale : elle vérifie ce qu'un test à connexion
factice ne peut pas voir, à savoir que la migration passe, que le différentiel
d'import préserve le travail des bibliothécaires, et que les compteurs affichés
disent la vérité.

Ce qu'elle établit :

1. la migration crée les cinq tables ;
2. un import réel depuis la base nationale charge un bouquet complet ;
3. **un rafraîchissement ne détruit ni le rattachement à une notice, ni la
   sélection, ni les champs locaux** — c'est le point qui justifie toute la
   conception du module ;
4. un titre disparu de la liste du fournisseur est marqué retiré avec sa date,
   pas supprimé, et sort des compteurs ;
5. un titre de retour est dé-marqué ;
6. chaque import laisse une trace chiffrée ;
7. deux bouquets se comparent sur la clé de rapprochement.

Usage, depuis le container API (accès réseau sortant requis) :
    docker exec quadrisigb-api python test_integration_ressources_electroniques.py
"""
import mysql.connector, sys
sys.path.insert(0, "/api")
sys.path.insert(0, ".")
import init_db
from services import bacon, kbart
from services import ressources_electroniques as R

conn = mysql.connector.connect(host="db", user="root", password="changeme",
                               database="quadrisigb_db")
cur = conn.cursor()
# La table notices est référencée par re_titres.notice_id : minimum viable.
cur.execute("""CREATE TABLE IF NOT EXISTS notices (
    id INT AUTO_INCREMENT PRIMARY KEY, type_doc VARCHAR(40), statut VARCHAR(20))""")
conn.commit(); cur.close()

init_db.add_ressources_electroniques_tables(conn)

cur = conn.cursor()
cur.execute("SHOW TABLES LIKE 're_%'")
print("tables créées :", sorted(t[0] for t in cur.fetchall()))
cur.close()

# ── 1. Import réel depuis BACON ───────────────────────────────────────────────
IDENT = "CAIRN_COUPERIN_REVUES-EDUCATION"
r1 = R.importer_depuis_bacon(conn, IDENT, acteur="essai")
print(f"\n1) import initial : {r1['lignes_lues']} lues, {r1['titres_crees']} créés, "
      f"{r1['titres_mis_a_jour']} mis à jour, {r1['titres_retires']} retirés, "
      f"{len(r1['rejets'])} rejets")
bid = r1["bouquet_id"]

cur = conn.cursor(dictionary=True)
cur.execute("SELECT nom, statut, origine, version_source, nb_titres, nb_titres_selectionnes "
            "FROM re_bouquets WHERE id=%s", (bid,))
print("   bouquet :", cur.fetchone())

# ── 2. Décisions de la bibliothèque, qui doivent survivre ─────────────────────
cur.execute("INSERT INTO notices (type_doc, statut) VALUES ('periodique','valide')")
conn.commit(); nid = cur.lastrowid
cur.execute("SELECT id, publication_title FROM re_titres WHERE bouquet_id=%s "
            "ORDER BY id LIMIT 2", (bid,))
t1, t2 = cur.fetchall()
cur.execute("UPDATE re_titres SET notice_id=%s, selectionne=0 WHERE id=%s", (nid, t1["id"]))
cur.execute("INSERT INTO re_champs_locaux (portee, cible_id, cle, valeur) "
            "VALUES ('titre',%s,'niveau','master')", (t1["id"],))
cur.execute("INSERT INTO re_champs_locaux (portee, cible_id, cle, valeur) "
            "VALUES ('bouquet',%s,'referent','Service des periodiques')", (bid,))
conn.commit()
print(f"\n2) décisions posées sur « {t1['publication_title'][:40]} » : "
      f"notice {nid}, hors sélection, champ local « niveau »")

# ── 3. Rafraîchissement : le fournisseur réécrit ses colonnes, pas les nôtres ──
r2 = R.importer_depuis_bacon(conn, IDENT, acteur="essai")
print(f"\n3) rafraîchissement : {r2['titres_crees']} créés, {r2['titres_mis_a_jour']} mis à jour, "
      f"{r2['titres_retires']} retirés, {r2.get('doublons_source',0)} doublons source")
cur.execute("SELECT notice_id, selectionne, retire FROM re_titres WHERE id=%s", (t1["id"],))
apres = cur.fetchone()
cur.execute("SELECT valeur FROM re_champs_locaux WHERE portee='titre' AND cible_id=%s "
            "AND cle='niveau'", (t1["id"],))
champ = cur.fetchone()
ok = (apres["notice_id"] == nid and apres["selectionne"] == 0 and champ
      and champ["valeur"] == "master")
print(f"   rattachement conservé : {apres['notice_id'] == nid}")
print(f"   hors sélection conservé : {apres['selectionne'] == 0}")
print(f"   champ local conservé : {bool(champ) and champ['valeur'] == 'master'}")
print(f"   -> {'CONSERVATION OK' if ok else 'ECHEC : le travail local a été écrasé'}")

# ── 4. Un titre qui disparaît est marqué retiré, pas supprimé ─────────────────
lignes = bacon.kbart_du_bouquet(IDENT)
rapport = kbart.analyser_lignes(lignes)
cles_sans = [t for t in rapport["titres"]
             if kbart.cle_de_titre(t) != kbart.cle_de_titre(
                 {"publication_title": t2["publication_title"]})]
# on retire volontairement le 2e titre de la liste transmise
sans_t2 = [t for t in rapport["titres"] if t["publication_title"] != t2["publication_title"]]
c = R.appliquer_titres(conn, bid, sans_t2, retirer_absents=True)
cur.execute("SELECT retire, retire_le IS NOT NULL AS date_posee FROM re_titres WHERE id=%s",
            (t2["id"],))
etat = cur.fetchone()
print(f"\n4) titre absent de la nouvelle liste : {c['titres_retires']} marqué(s) retiré(s)")
print(f"   « {t2['publication_title'][:40]} » retire={etat['retire']}, date posée={bool(etat['date_posee'])}")
cur.execute("SELECT nb_titres FROM re_bouquets WHERE id=%s", (bid,))
print("   compteur du bouquet (retirés exclus) :", cur.fetchone()["nb_titres"])

# ── 5. Le titre revient ───────────────────────────────────────────────────────
c = R.appliquer_titres(conn, bid, rapport["titres"], retirer_absents=True)
cur.execute("SELECT retire FROM re_titres WHERE id=%s", (t2["id"],))
print(f"\n5) titre de retour : {c['titres_revenus']} revenu(s), retire={cur.fetchone()['retire']}")

# ── 6. Traces d'import ────────────────────────────────────────────────────────
cur.execute("SELECT origine, statut, lignes_lues, titres_crees, titres_mis_a_jour, "
            "titres_retires, lignes_rejetees FROM re_imports ORDER BY id")
print("\n6) journal des imports :")
for row in cur.fetchall(): print("   ", row)

# ── 7. Comparaison de deux bouquets ───────────────────────────────────────────
r3 = R.importer_depuis_bacon(conn, "CAIRN_COUPERIN_REVUES-PSYCHOLOGIE", acteur="essai")
cur.execute("SELECT id, publication_title, title_id, online_identifier, print_identifier, "
            "best_ppn FROM re_titres WHERE bouquet_id=%s AND retire=0", (bid,))
A = {kbart.cle_de_titre(r) for r in cur.fetchall()}
cur.execute("SELECT id, publication_title, title_id, online_identifier, print_identifier, "
            "best_ppn FROM re_titres WHERE bouquet_id=%s AND retire=0", (r3["bouquet_id"],))
B = {kbart.cle_de_titre(r) for r in cur.fetchall()}
print(f"\n7) comparaison éducation ({len(A)}) / psychologie ({len(B)}) : "
      f"{len(A & B)} communs, {len(A - B)} propres au premier, {len(B - A)} au second")
cur.close(); conn.close()
print("\nÉPREUVE TERMINÉE")
