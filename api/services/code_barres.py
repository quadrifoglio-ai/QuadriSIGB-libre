"""Distinction des codes-barres : un préfixe par bibliothèque.

Une bibliothèque qui déclare un préfixe reçoit le contrôle à la saisie et la
numérotation automatique. Sans préfixe, rien ne change. Le contrôle porte sur un code
nouveau ou modifié : un exemplaire repris ou transféré garde l'étiquette qu'il porte,
et l'état des écarts permet de relever ceux qui ne suivent pas la règle.
"""
from __future__ import annotations

import re
from typing import Optional

from fastapi import HTTPException

LONGUEUR_PAR_DEFAUT = 10
_FORMAT_PREFIXE = re.compile(r"^[A-Za-z0-9]{1,12}$")


def prefixe_valide(prefixe: Optional[str]) -> bool:
    return not prefixe or bool(_FORMAT_PREFIXE.match(prefixe))


def conflit_de_prefixes(prefixe: str, autres: list) -> Optional[str]:
    """Deux préfixes dont l'un commence l'autre rendraient un code ambigu."""
    p = prefixe.upper()
    for autre in autres:
        a = (autre or "").upper()
        if a and (p.startswith(a) or a.startswith(p)):
            return autre
    return None


def controler_prefixe_de_site(cur, site_id: Optional[int], prefixe: Optional[str]) -> None:
    if not prefixe:
        return
    if not prefixe_valide(prefixe):
        raise HTTPException(400, "Le préfixe de code-barres admet de 1 à 12 lettres ou chiffres")
    cur.execute("SELECT prefixe_code_barres FROM sites WHERE prefixe_code_barres IS NOT NULL "
                "AND prefixe_code_barres<>'' AND id<>%s", (site_id or 0,))
    autre = conflit_de_prefixes(prefixe, [l[0] for l in cur.fetchall()])
    if autre:
        raise HTTPException(400, f"Ce préfixe entre en conflit avec celui d'une autre bibliothèque : {autre}")


def _prefixes(cur) -> dict:
    cur.execute("SELECT id, nom, prefixe_code_barres FROM sites "
                "WHERE prefixe_code_barres IS NOT NULL AND prefixe_code_barres<>''")
    return {l[0]: (l[1], l[2]) for l in cur.fetchall()}


def motif_de_refus(code: Optional[str], site_id: Optional[int], prefixes: dict) -> Optional[str]:
    """prefixes : {site_id: (nom, préfixe)}. Fonction pure."""
    if not code:
        return None
    if site_id in prefixes:
        nom, prefixe = prefixes[site_id]
        if not code.upper().startswith(prefixe.upper()):
            return f"Le code-barres d'un exemplaire de {nom} doit commencer par {prefixe}"
        return None
    for nom, prefixe in prefixes.values():
        if code.upper().startswith(prefixe.upper()):
            return f"Ce code-barres porte le préfixe de {nom}"
    return None


def controler(cur, code: Optional[str], site_id: Optional[int]) -> None:
    motif = motif_de_refus(code, site_id, _prefixes(cur))
    if motif:
        raise HTTPException(400, motif)


def prochain(cur, site_id: int) -> Optional[str]:
    """Code suivant de la bibliothèque, ou None si elle n'a pas déclaré de préfixe."""
    cur.execute("SELECT prefixe_code_barres, longueur_code_barres FROM sites WHERE id=%s", (site_id,))
    ligne = cur.fetchone()
    if not ligne or not ligne[0]:
        return None
    prefixe, longueur = ligne[0], ligne[1] or LONGUEUR_PAR_DEFAUT
    rang = len(prefixe) + 1
    cur.execute("SELECT MAX(CAST(SUBSTRING(code_barres, %s) AS UNSIGNED)) FROM exemplaires "
                "WHERE code_barres LIKE %s AND SUBSTRING(code_barres, %s) REGEXP '^[0-9]+$'",
                (rang, prefixe.replace("%", "") + "%", rang))
    dernier = cur.fetchone()[0] or 0
    largeur = max(longueur - len(prefixe), 1)
    return f"{prefixe}{str(int(dernier) + 1).zfill(largeur)}"


def ecarts(cur, site_id: Optional[int] = None, limite: int = 200) -> dict:
    """Exemplaires dont le code ne suit pas le préfixe de leur bibliothèque."""
    conditions = ["s.prefixe_code_barres IS NOT NULL", "s.prefixe_code_barres<>''",
                  "e.code_barres IS NOT NULL", "e.code_barres<>''",
                  "e.code_barres NOT LIKE CONCAT(s.prefixe_code_barres, '%%')"]
    valeurs = []
    if site_id:
        conditions.append("s.id=%s")
        valeurs.append(site_id)
    where = " AND ".join(conditions)
    cur.execute(f"SELECT COUNT(*) FROM exemplaires e JOIN sites s ON s.id=e.site_id WHERE {where}", valeurs)
    total = cur.fetchone()[0]
    cur.execute(f"SELECT e.id, e.notice_id, e.code_barres, e.cote, s.id, s.nom, s.prefixe_code_barres "
                f"FROM exemplaires e JOIN sites s ON s.id=e.site_id WHERE {where} "
                f"ORDER BY s.nom, e.code_barres LIMIT %s", valeurs + [limite])
    lignes = [{"exemplaire_id": l[0], "notice_id": l[1], "code_barres": l[2], "cote": l[3],
               "site_id": l[4], "site_nom": l[5], "prefixe": l[6]} for l in cur.fetchall()]
    return {"total": total, "lignes": lignes}
