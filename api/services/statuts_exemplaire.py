"""Référentiels administrables de l'exemplaire : statuts et codes de gestion.

Un statut porte trois effets réglables : autoriser le prêt au comptoir, compter pour
la réservation d'un titre, paraître au portail. Les statuts amorcés (`systeme`) servent
au logiciel, qui les pose lui-même au prêt, au retour et au transit : on peut en changer
le libellé, pas les retirer. L'établissement ajoute les siens.
"""
from __future__ import annotations

import re
from typing import Optional

from fastapi import HTTPException

FAMILLES = ("statut", "gestion")
_FORMAT_CODE = re.compile(r"^[a-z0-9_]{2,40}$")

# Statuts qu'un agent ne peut pas écarter de leur rôle : le logiciel en dépend.
EFFETS_FIGES = {"disponible": {"pretable": 1}, "pretee": {"pretable": 0}, "desherbee": {"pretable": 0}}

SQL_NON_RESERVABLES = "(SELECT code FROM exemplaire_statuts WHERE famille='statut' AND reservable=0)"
SQL_MASQUES_PORTAIL = "(SELECT code FROM exemplaire_statuts WHERE famille='statut' AND visible_portail=0)"

_COLONNES = "famille, code, libelle, pretable, reservable, visible_portail, position, systeme, actif"


def code_valide(code: str) -> bool:
    return bool(_FORMAT_CODE.match(code or ""))


def _lignes(cur) -> list:
    colonnes = [d[0] for d in cur.description]
    sortie = []
    for ligne in cur.fetchall():
        d = ligne if isinstance(ligne, dict) else dict(zip(colonnes, ligne))
        for cle in ("pretable", "reservable", "visible_portail", "systeme", "actif"):
            d[cle] = bool(d[cle])
        sortie.append(d)
    return sortie


def lister(cur, famille: Optional[str] = None, actifs_seulement: bool = False) -> list:
    conditions, valeurs = [], []
    if famille:
        conditions.append("famille=%s")
        valeurs.append(famille)
    if actifs_seulement:
        conditions.append("actif=1")
    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    cur.execute(f"SELECT {_COLONNES} FROM exemplaire_statuts {where} "
                "ORDER BY famille, position, libelle", valeurs)
    return _lignes(cur)


def lire(cur, famille: str, code: str) -> Optional[dict]:
    cur.execute(f"SELECT {_COLONNES} FROM exemplaire_statuts WHERE famille=%s AND code=%s", (famille, code))
    lignes = _lignes(cur)
    return lignes[0] if lignes else None


def exiger(cur, famille: str, code: Optional[str]) -> None:
    """Refuse une valeur hors du référentiel. Le vide reste permis pour le code de gestion."""
    if not code:
        if famille == "statut":
            raise HTTPException(400, "Statut manquant")
        return
    ligne = lire(cur, famille, code)
    if not ligne or not ligne["actif"]:
        nom = "Statut" if famille == "statut" else "Code de gestion"
        raise HTTPException(400, f"{nom} inconnu : {code}")


def pretable(cur, code: str) -> bool:
    """Le statut autorise-t-il le prêt ? Un statut absent du référentiel ne l'autorise pas."""
    ligne = lire(cur, "statut", code)
    return bool(ligne and ligne["pretable"])


def libelles(cur) -> dict:
    cur.execute("SELECT code, libelle FROM exemplaire_statuts WHERE famille='statut'")
    return {l[0]: l[1] for l in cur.fetchall()}


# ── Prêt hors de la bibliothèque d'appartenance ──────────────────────────────
# `exemplaires.statut` reste « pretee » : les quotas, les réservations, le SIP2 et les
# statistiques lisent cette valeur. Le statut réglé par l'établissement se déduit du
# prêt en cours et s'efface avec lui, quel que soit le chemin qui clôt le prêt.

STATUT_HORS_SITE_DEFAUT = "pretee_hors_site"


def code_hors_site(cur) -> str:
    """Statut réglé pour un prêt hors site ; vide si l'établissement n'en veut aucun."""
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='statut_pret_hors_site'")
    ligne = cur.fetchone()
    if not ligne:
        return STATUT_HORS_SITE_DEFAUT
    valeur = ligne["valeur"] if isinstance(ligne, dict) else ligne[0]
    return STATUT_HORS_SITE_DEFAUT if valeur is None else valeur


def completer_statut_affiche(cur, exemplaires: list) -> list:
    """Ajoute à chaque exemplaire son `statut_affiche` : le statut déduit, sinon le statut porté."""
    for e in exemplaires:
        e["statut_affiche"] = e.get("statut")
    pretes = [e for e in exemplaires if e.get("statut") == "pretee" and e.get("id")]
    if not pretes:
        return exemplaires
    code = code_hors_site(cur)
    if not code:
        return exemplaires
    marques = ",".join(["%s"] * len(pretes))
    cur.execute(f"SELECT p.exemplaire_id AS id, sp.nom AS site FROM prets p JOIN exemplaires e ON e.id=p.exemplaire_id "
                f"LEFT JOIN sites sp ON sp.id=p.site_pret_id "
                f"WHERE p.statut='en_cours' AND p.site_pret_id<>e.site_id AND p.exemplaire_id IN ({marques})",
                [e["id"] for e in pretes])
    colonnes = [d[0] for d in cur.description]
    hors_site = {}
    for ligne in cur.fetchall():
        d = ligne if isinstance(ligne, dict) else dict(zip(colonnes, ligne))
        hors_site[d["id"]] = d["site"]
    for e in pretes:
        if e["id"] in hors_site:
            e["statut_affiche"] = code
            e["pret_hors_site"] = hors_site[e["id"]]
    return exemplaires
