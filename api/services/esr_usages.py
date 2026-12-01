"""Relevés d'usage des ressources électroniques : rangement, synthèses, coût par usage.

Ce module range ce que la moisson SUSHI a rapporté et répond aux trois questions
qu'une bibliothèque universitaire pose à ses relevés : qu'est-ce qui est
consulté, comment cela évolue, et combien chaque consultation nous coûte.

**Le coût par usage est la seule mesure qui aide à décider.** Un bouquet à
40 000 euros consulté 80 000 fois est bon marché ; le même à 4 000 consultations
ne l'est pas. Le calcul croise le coût annuel saisi sur le bouquet et les
consultations de ses titres, rapprochés par identifiant de revue. Il est donné
avec le nombre de titres effectivement rapprochés : un coût par usage calculé sur
trois titres rapprochés sur deux cents ne veut rien dire, et l'écran doit pouvoir
le dire plutôt que d'afficher un chiffre net et faux.

**Une remoisson met à jour, elle n'ajoute pas.** La clé d'unicité porte sur le
compte, le rapport, le mois, le titre et la métrique : remoissonner un trimestre
déjà collecté corrige les valeurs sans jamais les additionner à elles-mêmes.
"""

from __future__ import annotations

from datetime import date

from db import get_db_connection
from services import esr_analyse, sushi


def comptes(actifs_seulement: bool = False) -> list:
    conn = get_db_connection()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute(
            "SELECT c.id, c.nom, c.fournisseur_id, c.url_base, c.customer_id, c.requestor_id, "
            "       c.api_key, c.plateforme, c.actif, c.derniere_collecte, c.dernier_message, "
            "       f.nom AS fournisseur_nom "
            "FROM esr_sushi_comptes c "
            "LEFT JOIN re_fournisseurs f ON f.id = c.fournisseur_id "
            + ("WHERE c.actif = 1 " if actifs_seulement else "")
            + "ORDER BY c.nom")
        lignes = cur.fetchall()
        cur.close()
        # Le secret ne ressort jamais en clair : l'écran a besoin de savoir qu'il
        # est renseigné, pas de le relire.
        for l in lignes:
            l["api_key_presente"] = bool(l.pop("api_key", ""))
        return lignes
    finally:
        conn.close()


def compte(identifiant: int) -> dict | None:
    """Compte complet, jetons compris : réservé à l'appel de la plateforme."""
    conn = get_db_connection()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT * FROM esr_sushi_comptes WHERE id = %s", (identifiant,))
        ligne = cur.fetchone()
        cur.close()
        return ligne
    finally:
        conn.close()


def creer_compte(donnees: dict) -> int:
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            """INSERT INTO esr_sushi_comptes
               (nom, fournisseur_id, url_base, customer_id, requestor_id, api_key,
                plateforme, actif)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
            (donnees["nom"][:200], donnees.get("fournisseur_id"),
             donnees["url_base"][:500], (donnees.get("customer_id") or "")[:200],
             (donnees.get("requestor_id") or "")[:200], (donnees.get("api_key") or "")[:200],
             (donnees.get("plateforme") or "")[:120], 1 if donnees.get("actif", True) else 0))
        conn.commit()
        identifiant = cur.lastrowid
        cur.close()
        return identifiant
    finally:
        conn.close()


def modifier_compte(identifiant: int, donnees: dict) -> bool:
    """Met à jour un compte. Un jeton laissé vide n'efface pas celui qui est en place."""
    champs, valeurs = [], []
    for cle, taille in (("nom", 200), ("url_base", 500), ("customer_id", 200),
                        ("requestor_id", 200), ("plateforme", 120)):
        if cle in donnees:
            champs.append(f"{cle} = %s")
            valeurs.append((donnees[cle] or "")[:taille])
    if donnees.get("api_key"):
        champs.append("api_key = %s")
        valeurs.append(donnees["api_key"][:200])
    if "fournisseur_id" in donnees:
        champs.append("fournisseur_id = %s")
        valeurs.append(donnees["fournisseur_id"])
    if "actif" in donnees:
        champs.append("actif = %s")
        valeurs.append(1 if donnees["actif"] else 0)
    if not champs:
        return False
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute(f"UPDATE esr_sushi_comptes SET {', '.join(champs)} WHERE id = %s",
                    valeurs + [identifiant])
        conn.commit()
        touchees = cur.rowcount
        cur.close()
        return touchees > 0
    finally:
        conn.close()


def supprimer_compte(identifiant: int) -> bool:
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("DELETE FROM esr_sushi_comptes WHERE id = %s", (identifiant,))
        conn.commit()
        touchees = cur.rowcount
        cur.close()
        return touchees > 0
    finally:
        conn.close()


def enregistrer(compte_id: int, lignes: list) -> int:
    """Range les relevés. Une ligne déjà connue est corrigée, jamais doublée."""
    if not lignes:
        return 0
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.executemany(
            """INSERT INTO esr_usages
               (compte_id, rapport, periode, titre, cle_titre, issn, isbn, doi,
                editeur, plateforme, type_acces, metrique, valeur)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
               ON DUPLICATE KEY UPDATE valeur = VALUES(valeur), titre = VALUES(titre),
                                       editeur = VALUES(editeur), collecte_le = NOW()""",
            [(compte_id, l["rapport"], l["periode"], l["titre"], l["cle_titre"],
              l.get("issn", ""), l.get("isbn", ""), l.get("doi", ""), l.get("editeur", ""),
              l.get("plateforme", ""), l.get("type_acces", ""), l["metrique"], l["valeur"])
             for l in lignes])
        conn.commit()
        cur.close()
        return len(lignes)
    finally:
        conn.close()


def collecter(compte_id: int, rapports: list, debut: str, fin: str) -> dict:
    """Moissonne une plateforme sur une période et range ce qui revient.

    Le compte rendu distingue ce qui a été rangé de ce que la plateforme a refusé :
    une réponse vide accompagnée d'une exception n'est pas une absence d'usage,
    c'est un appel rejeté, et les deux ne se traitent pas de la même façon.
    """
    cpt = compte(compte_id)
    if not cpt:
        raise ValueError("Compte de collecte introuvable.")

    detail, total, messages = [], 0, []
    for rapport in rapports or ["tr_j1"]:
        resultat = sushi.moissonner(cpt, rapport, debut, fin)
        rangees = enregistrer(compte_id, resultat["lignes"])
        total += rangees
        messages.extend(f"{rapport.upper()} : {m}" for m in resultat["messages"])
        detail.append({"rapport": rapport.upper(), "lignes": rangees,
                       "messages": resultat["messages"], "succes": resultat["succes"]})

    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("UPDATE esr_sushi_comptes SET derniere_collecte = NOW(), "
                    "dernier_message = %s WHERE id = %s",
                    (" | ".join(messages)[:500], compte_id))
        conn.commit()
        cur.close()
    finally:
        conn.close()

    return {"compte": compte_id, "periode": f"{debut} → {fin}", "lignes": total,
            "detail": detail, "messages": messages}


def _annee_bornes(annee: int) -> tuple:
    return f"{annee}-01", f"{annee}-12"


def synthese_par_titre(*, annee: int | None = None, rapport: str = "TR_J1",
                       metrique: str = sushi.METRIQUE_DE_REFERENCE,
                       compte_id: int | None = None, limite: int = 100) -> list:
    """Titres les plus consultés sur une année, du plus fort au plus faible."""
    annee = annee or date.today().year
    debut, fin = _annee_bornes(annee)
    conditions = ["rapport = %s", "metrique = %s", "periode BETWEEN %s AND %s"]
    valeurs = [rapport, metrique, debut, fin]
    if compte_id:
        conditions.append("compte_id = %s")
        valeurs.append(compte_id)
    conn = get_db_connection()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute(
            "SELECT titre, issn, isbn, editeur, plateforme, SUM(valeur) AS total "
            "FROM esr_usages WHERE " + " AND ".join(conditions) +
            " GROUP BY cle_titre, titre, issn, isbn, editeur, plateforme "
            "ORDER BY total DESC LIMIT %s", valeurs + [max(1, min(limite, 1000))])
        lignes = cur.fetchall()
        cur.close()
        return [{**l, "total": int(l["total"] or 0)} for l in lignes]
    finally:
        conn.close()


def synthese_par_mois(*, annee: int | None = None, rapport: str = "TR_J1",
                      metrique: str = sushi.METRIQUE_DE_REFERENCE,
                      compte_id: int | None = None) -> list:
    """Courbe mensuelle : c'est elle qui montre un accès rompu ou un pic d'examens."""
    annee = annee or date.today().year
    debut, fin = _annee_bornes(annee)
    conditions = ["rapport = %s", "metrique = %s", "periode BETWEEN %s AND %s"]
    valeurs = [rapport, metrique, debut, fin]
    if compte_id:
        conditions.append("compte_id = %s")
        valeurs.append(compte_id)
    conn = get_db_connection()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT periode, SUM(valeur) AS total FROM esr_usages WHERE "
                    + " AND ".join(conditions) + " GROUP BY periode ORDER BY periode", valeurs)
        lignes = cur.fetchall()
        cur.close()
        return [{"periode": l["periode"], "total": int(l["total"] or 0)} for l in lignes]
    finally:
        conn.close()


def cout_par_usage(*, annee: int | None = None,
                   metrique: str = sushi.METRIQUE_DE_REFERENCE) -> list:
    """Coût d'une consultation, bouquet par bouquet.

    **Le calcul n'est pas écrit ici.** Il vit dans la couche de vues, où l'écran
    d'analyse le lit également : deux formules pour la même question finiraient
    par donner deux chiffres, et c'est le défaut le plus coûteux qu'un outil
    d'aide à la décision puisse avoir. Cette fonction fournit l'année et la
    métrique demandées, la couche de vues fait le reste.

    Le nombre de titres rapprochés accompagne chaque ligne : sans lui, un coût
    calculé sur une poignée de titres passerait pour une mesure de l'ensemble.
    """
    annee = annee or date.today().year
    conn = get_db_connection()
    try:
        sql = esr_analyse.sql_cout_par_usage(
            calendrier="SELECT %s AS annee",
            metriques="SELECT %s AS metrique",
            avec_imputation=esr_analyse.imputation_joignable(conn))
        cur = conn.cursor(dictionary=True)
        cur.execute(f"SELECT * FROM ({sql}) AS c ORDER BY consultations DESC, bouquet",
                    (annee, metrique))
        lignes = cur.fetchall()
        cur.close()
    finally:
        conn.close()

    return [{
        "bouquet_id": l["bouquet_id"],
        "bouquet": l["bouquet"],
        "statut": l["statut_code"],
        "cout_annuel": float(l["cout_annuel"]) if l["cout_annuel"] is not None else None,
        "consultations": int(l["consultations"] or 0),
        "nb_titres": int(l["nb_titres"] or 0),
        "nb_titres_rapproches": int(l["nb_titres_rapproches"] or 0),
        # Un coût par usage sans consultation n'est pas nul : il n'existe pas.
        "cout_par_usage": float(l["cout_par_usage"]) if l["cout_par_usage"] is not None else None,
    } for l in lignes]


def annees_disponibles() -> list:
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT DISTINCT LEFT(periode, 4) AS annee FROM esr_usages "
                    "ORDER BY annee DESC")
        annees = [int(r[0]) for r in cur.fetchall() if r[0]]
        cur.close()
        return annees
    finally:
        conn.close()
