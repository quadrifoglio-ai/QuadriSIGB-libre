"""Comptes de lecteurs alimentés depuis l'annuaire de l'établissement.

Une bibliothèque universitaire ne saisit pas ses lecteurs, elle les reçoit : les
comptes viennent de l'annuaire, par versement périodique ou à la connexion par
authentification unique. Ce module range ce que ``services.supann`` a traduit et
tient les champs de statistique propres à l'enseignement supérieur.

**Le versement met à jour, il ne recrée pas.** Un compte se reconnaît à son
identifiant ; le retrouver et le corriger conserve son historique de prêts, ses
amendes et ses réservations, là où une recréation les perdrait.

**Un compte n'est jamais supprimé par un versement.** Un lecteur absent du
fichier du jour est peut-être un lecteur parti, mais aussi bien un export
incomplet. Le versement signale les comptes qu'il n'a pas revus ; c'est à la
bibliothèque de décider ce qu'elle en fait.
"""

from __future__ import annotations

import json
from datetime import date

from db import get_db_connection
from services import supann

CLE_CORRESPONDANCES = "esr_identites_correspondances"
CLE_CHAMPS_LOCAUX = "esr_identites_champs_locaux"


def _lire_parametre(cle: str):
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT valeur FROM parametres_globaux WHERE cle = %s", (cle,))
        row = cur.fetchone()
        cur.close()
    finally:
        conn.close()
    if not row or not row[0]:
        return None
    try:
        return json.loads(row[0])
    except (TypeError, ValueError):
        return None


def _ecrire_parametre(cle: str, valeur) -> None:
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("INSERT INTO parametres_globaux (cle, valeur) VALUES (%s, %s) "
                    "ON DUPLICATE KEY UPDATE valeur = VALUES(valeur)",
                    (cle, json.dumps(valeur, ensure_ascii=False)))
        conn.commit()
        cur.close()
    finally:
        conn.close()


def reglage() -> dict:
    """Correspondances en vigueur, celles de l'établissement ou celles par défaut."""
    correspondances = _lire_parametre(CLE_CORRESPONDANCES)
    champs = _lire_parametre(CLE_CHAMPS_LOCAUX)
    return {
        "correspondances": supann.CORRESPONDANCES_DEFAUT if correspondances is None
                           else correspondances,
        "champs_locaux": supann.CHAMPS_LOCAUX if champs is None else champs,
        "par_defaut": correspondances is None and champs is None,
    }


def enregistrer_reglage(correspondances: dict | None = None,
                        champs_locaux: dict | None = None) -> dict:
    if correspondances is not None:
        _ecrire_parametre(CLE_CORRESPONDANCES, correspondances)
    if champs_locaux is not None:
        _ecrire_parametre(CLE_CHAMPS_LOCAUX, champs_locaux)
    return reglage()


def simuler(attributs: dict) -> dict:
    """Montre ce qu'un jeu d'attributs donnerait, sans rien écrire.

    C'est l'outil à employer avant de brancher l'annuaire : la direction des
    systèmes d'information fournit un compte d'essai, et l'écran montre le compte
    qui en sortirait, avec la liste des attributs attendus mais absents.
    """
    r = reglage()
    resultat = supann.depuis_attributs(attributs, r["correspondances"], r["champs_locaux"])
    resultat["attributs_attendus"] = supann.attributs_attendus(
        r["correspondances"], r["champs_locaux"])
    return resultat


def _champs_locaux_de(conn, usager_id: int) -> dict:
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT cle, code, libelle FROM esr_usagers_donnees WHERE usager_id = %s",
                (usager_id,))
    lignes = {l["cle"]: {"code": l["code"], "libelle": l["libelle"]} for l in cur.fetchall()}
    cur.close()
    return lignes


def champs_locaux_du_compte(usager_id: int) -> dict:
    conn = get_db_connection()
    try:
        return _champs_locaux_de(conn, usager_id)
    finally:
        conn.close()


def _ecrire_champs_locaux(conn, usager_id: int, locaux: dict) -> None:
    if not locaux:
        return
    cur = conn.cursor()
    cur.executemany(
        """INSERT INTO esr_usagers_donnees (usager_id, cle, code, libelle)
           VALUES (%s, %s, %s, %s)
           ON DUPLICATE KEY UPDATE code = VALUES(code), libelle = VALUES(libelle)""",
        [(usager_id, cle[:60], str(v.get("code", ""))[:200], str(v.get("libelle", ""))[:300])
         for cle, v in locaux.items()])
    conn.commit()
    cur.close()


CHAMPS_COMPTE = ("nom", "prenom", "email", "telephone", "adresse",
                 "date_naissance", "date_expiration")


def verser(comptes: list, *, duree_defaut: int | None = None,
           aujourdhui: date | None = None) -> dict:
    """Verse un lot de comptes venus de l'annuaire.

    Chaque élément du lot est un dictionnaire d'attributs tel que l'annuaire les
    rend. La traduction suit le réglage de l'établissement, et le rapport dit ce
    qui a été créé, mis à jour, et ce qui a été écarté faute d'identifiant.
    """
    r = reglage()
    crees = majs = 0
    ecartes, vus = [], []

    conn = get_db_connection()
    try:
        for attributs in comptes or []:
            traduit = supann.depuis_attributs(attributs, r["correspondances"],
                                              r["champs_locaux"])
            compte = traduit["compte"]
            numero = (compte.get("numero") or "").strip()
            if not numero or not compte.get("nom"):
                ecartes.append({"numero": numero,
                                "motif": "Identifiant ou nom absent",
                                "absents": traduit["absents"]})
                continue

            compte["date_expiration"] = supann.expiration(
                compte, duree_jours=duree_defaut, aujourdhui=aujourdhui)

            cur = conn.cursor()
            cur.execute("SELECT id FROM usagers WHERE numero = %s", (numero,))
            ligne = cur.fetchone()

            champs = {c: compte.get(c) for c in CHAMPS_COMPTE if compte.get(c)}
            if ligne:
                usager_id = ligne[0]
                if champs:
                    sets = ", ".join(f"{c} = %s" for c in champs)
                    cur.execute(f"UPDATE usagers SET {sets} WHERE id = %s",
                                list(champs.values()) + [usager_id])
                majs += 1
            else:
                colonnes = ["numero"] + list(champs)
                valeurs = [numero] + list(champs.values())
                cur.execute(
                    f"INSERT INTO usagers ({', '.join(colonnes)}, date_inscription) "
                    f"VALUES ({', '.join(['%s'] * len(colonnes))}, %s)",
                    valeurs + [(aujourdhui or date.today())])
                usager_id = cur.lastrowid
                crees += 1
            conn.commit()
            cur.close()

            _ecrire_champs_locaux(conn, usager_id, traduit["locaux"])
            vus.append(usager_id)

        # Les comptes absents du lot sont signalés, jamais supprimés : un export
        # incomplet ne doit pas fermer des comptes valides.
        non_revus = 0
        if vus:
            cur = conn.cursor()
            marques = ",".join(["%s"] * len(vus))
            cur.execute(f"SELECT COUNT(*) FROM usagers WHERE actif = 1 "
                        f"AND id NOT IN ({marques})", vus)
            non_revus = cur.fetchone()[0]
            cur.close()
    finally:
        conn.close()

    return {"recus": len(comptes or []), "crees": crees, "mis_a_jour": majs,
            "ecartes": ecartes, "comptes_non_revus": non_revus}


def statistiques(cle: str = "categorie_population", limite: int = 50) -> list:
    """Effectifs par champ de statistique : population, composante, diplôme…

    C'est ce que la bibliothèque produit pour son rapport d'activité et pour
    l'enquête annuelle de la tutelle.
    """
    conn = get_db_connection()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute("""SELECT d.code, d.libelle, COUNT(*) AS effectif
                       FROM esr_usagers_donnees d
                       JOIN usagers u ON u.id = d.usager_id AND u.actif = 1
                       WHERE d.cle = %s AND d.code <> ''
                       GROUP BY d.code, d.libelle
                       ORDER BY effectif DESC LIMIT %s""",
                    (cle, max(1, min(limite, 500))))
        lignes = cur.fetchall()
        cur.close()
        return [{**l, "effectif": int(l["effectif"])} for l in lignes]
    finally:
        conn.close()


def cles_disponibles() -> list:
    """Champs de statistique effectivement peuplés, pour ne proposer que du réel."""
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT DISTINCT cle FROM esr_usagers_donnees ORDER BY cle")
        cles = [r[0] for r in cur.fetchall()]
        cur.close()
    finally:
        conn.close()
    definitions = reglage()["champs_locaux"]
    return [{"cle": c, "libelle": (definitions.get(c) or {}).get("libelle", c)} for c in cles]
