"""Tarifs et cotisations d'un type d'abonnement, selon le contexte de l'inscription.

Un type d'abonnement porte son tarif de base. Des lignes de tarif le précisent par
bibliothèque, commune, catégorie d'emprunteur, tranche d'âge, support, section ou
fonds. La ligne applicable est celle qui répond au contexte et précise le plus de
critères ; le site compte plus que tous les autres, ainsi une cotisation reste
différenciée par bibliothèque même après le passage à la carte unique.
"""
from __future__ import annotations

from datetime import date
from typing import Optional

# Poids des critères : le site l'emporte sur tous les autres réunis.
POIDS = {"site_id": 64, "commune": 16, "type_usager": 8, "age": 8, "support": 4, "section": 2, "fonds_id": 1}


def age_a(date_naissance, reference: Optional[date] = None) -> Optional[int]:
    if not date_naissance:
        return None
    reference = reference or date.today()
    return reference.year - date_naissance.year - (
        (reference.month, reference.day) < (date_naissance.month, date_naissance.day))


def _meme_texte(a, b) -> bool:
    return str(a or "").strip().casefold() == str(b or "").strip().casefold()


def score(ligne: dict, contexte: dict) -> Optional[int]:
    """Poids d'une ligne pour ce contexte, ou None si l'un de ses critères n'y répond pas."""
    total = 0
    for cle in ("site_id", "fonds_id"):
        if ligne.get(cle) is not None:
            if ligne[cle] != contexte.get(cle):
                return None
            total += POIDS[cle]
    for cle in ("commune", "type_usager", "support", "section"):
        if ligne.get(cle):
            if not _meme_texte(ligne[cle], contexte.get(cle)):
                return None
            total += POIDS[cle]
    if ligne.get("age_min") is not None or ligne.get("age_max") is not None:
        age = contexte.get("age")
        if age is None:
            return None
        if ligne.get("age_min") is not None and age < ligne["age_min"]:
            return None
        if ligne.get("age_max") is not None and age > ligne["age_max"]:
            return None
        total += POIDS["age"]
    return total


def choisir(lignes: list, contexte: dict) -> Optional[dict]:
    """La ligne active la plus précise. À égalité, la première créée."""
    meilleure, meilleur = None, -1
    for ligne in sorted(lignes, key=lambda l: l.get("id") or 0):
        if not ligne.get("actif", 1):
            continue
        s = score(ligne, contexte)
        if s is not None and s > meilleur:
            meilleure, meilleur = ligne, s
    return meilleure


def applicable(cur, type_abonnement_id: int, contexte: dict) -> dict:
    """Montant de la cotisation : la ligne retenue, ou le tarif de base du type d'abonnement."""
    cur.execute("SELECT id, nom, tarif FROM types_abonnement WHERE id=%s", (type_abonnement_id,))
    colonnes = [d[0] for d in cur.description]
    abonnement = cur.fetchone()
    if not abonnement:
        return {"trouve": False, "montant": None, "ligne": None, "origine": None}
    abonnement = abonnement if isinstance(abonnement, dict) else dict(zip(colonnes, abonnement))
    cur.execute("SELECT * FROM abonnement_tarifs WHERE type_abonnement_id=%s", (type_abonnement_id,))
    colonnes = [d[0] for d in cur.description]
    lignes = [l if isinstance(l, dict) else dict(zip(colonnes, l)) for l in cur.fetchall()]
    ligne = choisir(lignes, contexte)
    if ligne:
        return {"trouve": True, "montant": float(ligne["montant"]), "origine": "ligne",
                "ligne": {"id": ligne["id"], "libelle": ligne.get("libelle") or ""}}
    return {"trouve": True, "montant": float(abonnement["tarif"] or 0), "origine": "base", "ligne": None}
