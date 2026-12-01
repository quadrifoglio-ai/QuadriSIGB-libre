"""Import et mise à jour des bouquets de ressources électroniques.

Ce module écrit en base ce que ``services.kbart`` a normalisé, qu'il vienne de la
base de connaissance nationale ou d'un fichier déposé. Il applique un
différentiel plutôt qu'un remplacement, et c'est tout l'enjeu.

**Pourquoi un différentiel et pas un remplacement.** Un bouquet se rafraîchit
plusieurs fois par an. Trois informations attachées à un titre appartiennent à la
bibliothèque et non au fournisseur : le rattachement à une notice du catalogue
local, l'appartenance à la sélection quand le bouquet est acheté au titre, et les
champs locaux. Vider la table et réinsérer les ferait disparaître à chaque mise à
jour. On rapproche donc les lignes par une clé stable, on met à jour les colonnes
du fournisseur, et on ne touche jamais aux colonnes de la bibliothèque.

**Pourquoi les titres disparus ne sont pas supprimés.** Quand un titre quitte un
bouquet, la bibliothèque doit pouvoir dire depuis quand il n'est plus couvert, et
retrouver le travail de description qui y était attaché. Le titre est donc marqué
retiré, avec sa date. Un titre qui revient est simplement dé-marqué.
"""

import json
from datetime import datetime

from services import bacon, kbart

# Colonnes alimentées par le fournisseur : elles seules sont écrasées à la mise à
# jour. Tout ce qui n'est pas dans cette liste appartient à la bibliothèque.
COLONNES_FOURNISSEUR = list(kbart.CHAMPS_KBART) + ["best_ppn"]


def _cursor(conn):
    return conn.cursor(dictionary=True)


# ── Fournisseurs et bouquets ──────────────────────────────────────────────────

def fournisseur_id(conn, code, nom=None):
    """Trouve ou crée un fournisseur. Le code est celui de la source (BACON)."""
    if not code:
        return None
    cur = _cursor(conn)
    cur.execute("SELECT id FROM re_fournisseurs WHERE code = %s", (code,))
    row = cur.fetchone()
    if row:
        cur.close()
        return row["id"]
    cur.execute(
        "INSERT INTO re_fournisseurs (code, nom) VALUES (%s, %s)",
        (code[:60], (nom or code)[:200]),
    )
    conn.commit()
    ident = cur.lastrowid
    cur.close()
    return ident


def bouquet_id(conn, identifiant, *, defauts=None, creer=True):
    """Trouve ou crée un bouquet par son identifiant de source.

    Un bouquet créé par import naît « non actif » : charger sa liste de titres
    n'est pas la même décision que le rendre visible aux lecteurs.
    """
    cur = _cursor(conn)
    cur.execute("SELECT id FROM re_bouquets WHERE identifiant = %s", (identifiant,))
    row = cur.fetchone()
    if row:
        cur.close()
        return row["id"]
    if not creer:
        cur.close()
        return None
    d = dict(defauts or {})
    cur.execute(
        """INSERT INTO re_bouquets
             (identifiant, fournisseur_id, nom, type_publication, origine,
              statut, acquisition, version_source)
           VALUES (%s,%s,%s,%s,%s,'non_actif',%s,%s)""",
        (identifiant[:200], d.get("fournisseur_id"),
         (d.get("nom") or identifiant)[:300],
         d.get("type_publication") or "serial",
         d.get("origine") or "bacon",
         d.get("acquisition") or "abonnement",
         (d.get("version_source") or None)),
    )
    conn.commit()
    ident = cur.lastrowid
    cur.close()
    return ident


# ── Différentiel ──────────────────────────────────────────────────────────────

def _titres_existants(conn, bid):
    """{clé de segment: ligne} pour les lignes déjà en base.

    La clé est celle du SEGMENT et non du titre : un même titre peut porter
    plusieurs lignes, chacune décrivant une fenêtre d'accès distincte. Les
    colonnes qui les distinguent doivent donc figurer dans le SELECT, sinon le
    rapprochement les confondrait et le rafraîchissement recréerait tout.
    """
    cur = _cursor(conn)
    cur.execute(
        "SELECT id, title_id, online_identifier, print_identifier, best_ppn, "
        "publication_title, access_type, embargo_info, date_first_issue_online, "
        "date_last_issue_online, coverage_depth, retire "
        "FROM re_titres WHERE bouquet_id = %s", (bid,))
    index = {}
    for row in cur.fetchall():
        index.setdefault(kbart.cle_de_segment(row), row)
    cur.close()
    return index


def _inserer(cur, bid, titre):
    colonnes = ["bouquet_id"] + COLONNES_FOURNISSEUR
    valeurs = [bid] + [titre.get(c) for c in COLONNES_FOURNISSEUR]
    cur.execute(
        f"INSERT INTO re_titres ({','.join(colonnes)}) "
        f"VALUES ({','.join(['%s'] * len(colonnes))})",
        valeurs,
    )


def _mettre_a_jour(cur, tid, titre):
    # selectionne, notice_id et les champs locaux ne figurent pas ici : ce sont
    # des décisions de la bibliothèque, le fournisseur ne les écrase pas.
    sets = ", ".join(f"{c} = %s" for c in COLONNES_FOURNISSEUR)
    cur.execute(
        f"UPDATE re_titres SET {sets}, retire = 0, retire_le = NULL WHERE id = %s",
        [titre.get(c) for c in COLONNES_FOURNISSEUR] + [tid],
    )


def appliquer_titres(conn, bid, titres, *, retirer_absents=True):
    """Applique une liste de titres normalisés à un bouquet. Renvoie le décompte."""
    existants = _titres_existants(conn, bid)
    cur = conn.cursor()
    crees = maj = revenus = 0
    vus = set()

    for titre in titres:
        cle = kbart.cle_de_segment(titre)
        if cle in vus:
            continue                 # ligne strictement identique : la première gagne
        vus.add(cle)
        ancien = existants.get(cle)
        if ancien is None:
            _inserer(cur, bid, titre)
            crees += 1
        else:
            if ancien.get("retire"):
                revenus += 1
            _mettre_a_jour(cur, ancien["id"], titre)
            maj += 1

    retires = 0
    if retirer_absents:
        absents = [r["id"] for c, r in existants.items()
                   if c not in vus and not r.get("retire")]
        if absents:
            marques = ",".join(["%s"] * len(absents))
            cur.execute(
                f"UPDATE re_titres SET retire = 1, retire_le = NOW() "
                f"WHERE id IN ({marques})", absents)
            retires = len(absents)

    conn.commit()
    cur.close()
    maj_compteurs(conn, bid)
    return {"titres_crees": crees, "titres_mis_a_jour": maj,
            "titres_retires": retires, "titres_revenus": revenus,
            # Lignes strictement identiques à une autre : ni couverture, ni type
            # d'accès, ni embargo ne les distinguent. Elles n'apportent rien.
            "lignes_identiques_ignorees": len(titres) - len(vus)}


def maj_compteurs(conn, bid):
    """Recalcule les compteurs affichés du bouquet. Les titres retirés ne comptent pas."""
    cur = conn.cursor()
    cur.execute(
        """UPDATE re_bouquets b SET
             nb_titres = (SELECT COUNT(*) FROM re_titres t
                          WHERE t.bouquet_id = b.id AND t.retire = 0),
             nb_titres_selectionnes = (SELECT COUNT(*) FROM re_titres t
                          WHERE t.bouquet_id = b.id AND t.retire = 0 AND t.selectionne = 1),
             derniere_maj = NOW()
           WHERE b.id = %s""", (bid,))
    conn.commit()
    cur.close()


# ── Imports ───────────────────────────────────────────────────────────────────

def _ouvrir_import(conn, *, bid, identifiant, origine, nom_fichier, version, acteur):
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO re_imports
             (bouquet_id, identifiant_source, origine, nom_fichier, version_source,
              statut, acteur)
           VALUES (%s,%s,%s,%s,%s,'en_cours',%s)""",
        (bid, (identifiant or "")[:200], origine, (nom_fichier or None),
         (version or None), (acteur or "")[:120]))
    conn.commit()
    ident = cur.lastrowid
    cur.close()
    return ident


def _clore_import(conn, iid, *, statut, rapport, comptes=None):
    c = comptes or {}
    cur = conn.cursor()
    cur.execute(
        """UPDATE re_imports SET statut = %s, rapport = %s, finished_at = NOW(),
             lignes_lues = %s, titres_crees = %s, titres_mis_a_jour = %s,
             titres_retires = %s, lignes_rejetees = %s
           WHERE id = %s""",
        (statut, json.dumps(rapport, ensure_ascii=False),
         rapport.get("lignes_lues", 0), c.get("titres_crees", 0),
         c.get("titres_mis_a_jour", 0), c.get("titres_retires", 0),
         len(rapport.get("rejets", [])), iid))
    conn.commit()
    cur.close()


def importer(conn, *, identifiant, origine, acteur, lignes_brutes=None, rapport=None,
             nom_fichier=None, version_source=None, defauts=None,
             retirer_absents=True):
    """Chemin unique d'import : normalise si besoin, applique, journalise.

    On fournit soit ``lignes_brutes`` (elles seront analysées ici), soit un
    ``rapport`` déjà produit par ``kbart.analyser_fichier``. Les deux sources
    convergent ainsi vers le même différentiel et la même trace.

    Renvoie le rapport complet, tel qu'il sera affiché au bibliothécaire et
    conservé dans re_imports.
    """
    if (lignes_brutes is None) == (rapport is None):
        raise ValueError("Fournir soit lignes_brutes, soit rapport, mais pas les deux.")
    bid = bouquet_id(conn, identifiant, defauts=defauts)
    iid = _ouvrir_import(conn, bid=bid, identifiant=identifiant, origine=origine,
                         nom_fichier=nom_fichier, version=version_source, acteur=acteur)
    try:
        if rapport is None:
            rapport = kbart.analyser_lignes(lignes_brutes)
        comptes = appliquer_titres(conn, bid, rapport["titres"],
                                   retirer_absents=retirer_absents)
        if version_source:
            cur = conn.cursor()
            cur.execute("UPDATE re_bouquets SET version_source = %s WHERE id = %s",
                        (version_source[:40], bid))
            conn.commit()
            cur.close()
        # Les titres eux-mêmes ne sont pas recopiés dans le rapport conservé :
        # ils sont en base, et un bouquet de dix mille titres gonflerait la trace
        # pour rien.
        trace = {k: v for k, v in rapport.items() if k != "titres"}
        trace.update(comptes)
        _clore_import(conn, iid, statut="termine", rapport=trace, comptes=comptes)
        return {"import_id": iid, "bouquet_id": bid, **trace}
    except Exception as e:
        _clore_import(conn, iid, statut="echec",
                      rapport={"erreur": str(e)[:500], "lignes_lues": 0, "rejets": []})
        raise


def importer_depuis_bacon(conn, identifiant, *, acteur, retirer_absents=True):
    """Charge ou rafraîchit un bouquet depuis la base de connaissance nationale.

    Le catalogue est consulté pour récupérer le nom, le fournisseur, le type et la
    version : un bouquet créé par cette voie porte donc d'emblée son intitulé
    officiel, comme l'exige la conformité des intitulés avec ceux de la base
    nationale.
    """
    ident = bacon.identifiant_courant(identifiant)
    fiche = next((b for b in bacon.lister_bouquets(filtre=ident)
                  if b["identifiant"] == ident), None)
    defauts = {"origine": "bacon"}
    if fiche:
        defauts.update({
            "nom": fiche["nom"] or ident,
            "type_publication": fiche["type_publication"] or "serial",
            "version_source": fiche["version"],
            "fournisseur_id": fournisseur_id(conn, fiche["fournisseur_code"],
                                             fiche["fournisseur_nom"]),
        })
    lignes = bacon.kbart_du_bouquet(ident)
    return importer(
        conn, identifiant=ident, lignes_brutes=lignes, origine="bacon", acteur=acteur,
        version_source=(fiche or {}).get("version"), defauts=defauts,
        retirer_absents=retirer_absents)


def importer_depuis_fichier(conn, *, identifiant, contenu, nom_fichier, acteur,
                            defauts=None, retirer_absents=False):
    """Charge un bouquet depuis un fichier KBART déposé.

    ``retirer_absents`` vaut faux par défaut ici : un fichier envoyé par un
    fournisseur est souvent un extrait, et marquer retiré tout ce qui n'y figure
    pas viderait le bouquet. Le bibliothécaire l'active s'il sait que le fichier
    est une liste complète.
    """
    d = dict(defauts or {})
    d.setdefault("origine", "fichier")
    return importer(
        conn, identifiant=identifiant,
        rapport=kbart.analyser_fichier(contenu, nom_fichier),
        origine="fichier", acteur=acteur, nom_fichier=nom_fichier,
        defauts=d, retirer_absents=retirer_absents)
