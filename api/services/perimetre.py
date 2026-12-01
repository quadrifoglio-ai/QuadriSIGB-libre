"""Périmètre d'un agent dans le réseau : les bibliothèques auxquelles son compte donne accès.

La colonne `utilisateurs.sites_access` porte la liste. La liste vide vaut « tous les
sites » : un compte créé sans réglage, et donc toute instance à un seul site,
fonctionne comme avant. L'administrateur général et le compte de démonstration échappent
à la restriction. Une clé d'API porte son propre périmètre : sa liste de sites, ou le
choix explicite de couvrir tout le réseau.

Les droits se relisent en base à chaque demande : retirer un site à un agent prend
effet tout de suite, sans attendre l'expiration de son jeton.

Ce module décide ; `garde_perimetre.py` applique la décision aux routes qui désignent
un objet, et les listes appellent `clause` pour montrer le même périmètre.
"""
from __future__ import annotations

import json
import re
from datetime import date
from typing import Iterable, Optional

from fastapi import HTTPException

ROLES_SANS_RESTRICTION = ("admin_general", "demo")

# Liste rendue quand on ne retrouve pas le compte du jeton : aucun site ne porte
# l'identifiant 0, et rien ne s'ouvre par défaut.
AUCUN_SITE = [0]

MODES_ACQUISITIONS = ("autonome", "groupe")
VISIBILITES_USAGERS = ("reseau", "site")
MODES_CARTES = ("unique", "multiple")


def normaliser(brut) -> list:
    """Décode la colonne JSON et rend une liste d'entiers sans doublon."""
    if isinstance(brut, (bytes, bytearray)):
        brut = brut.decode()
    if isinstance(brut, str):
        try:
            brut = json.loads(brut) if brut.strip() else []
        except ValueError:
            return []
    if not isinstance(brut, list):
        return []
    sortie = []
    for valeur in brut:
        try:
            n = int(valeur)
        except (TypeError, ValueError):
            continue
        if n not in sortie:
            sortie.append(n)
    return sorted(sortie)


def sites_du_compte(conn, profil: Optional[dict]) -> Optional[list]:
    """Sites accessibles au compte, ou None quand il n'en subit aucune limite."""
    if profil and profil.get("api_key"):
        # Une clé ne couvre tout le réseau que si l'administrateur l'a décidé. Sans ce
        # choix ni liste de sites, elle n'ouvre aucune bibliothèque.
        if profil.get("reseau_entier"):
            return None
        return normaliser(profil.get("sites_access")) or AUCUN_SITE
    if not profil or profil.get("role") in ROLES_SANS_RESTRICTION:
        return None
    try:
        identifiant = int(profil.get("sub"))
    except (TypeError, ValueError):
        return AUCUN_SITE
    cur = conn.cursor()
    cur.execute("SELECT sites_access FROM utilisateurs WHERE id=%s", (identifiant,))
    ligne = cur.fetchone()
    cur.close()
    if not ligne:
        return AUCUN_SITE
    sites = normaliser(ligne[0])
    if sites:
        return sites
    return None if _liste_vide(ligne[0]) else AUCUN_SITE


def _liste_vide(brut) -> bool:
    """Seule une liste vraiment vide ouvre le réseau : une valeur illisible n'ouvre rien."""
    if isinstance(brut, (bytes, bytearray)):
        brut = brut.decode(errors="replace")
    if brut is None or brut == [] or (isinstance(brut, str) and not brut.strip()):
        return True
    if isinstance(brut, str):
        try:
            return json.loads(brut) == []
        except ValueError:
            return False
    return False


def sites_du_compte_id(conn, identifiant) -> Optional[list]:
    """Même décision pour ce qui s'exécute hors d'une requête : rapports planifiés, envois.

    Le traitement garde les droits actuels du compte qui l'a créé. Un compte disparu ne
    transmet plus aucun droit.
    """
    if identifiant is None:
        return None
    cur = conn.cursor()
    cur.execute("SELECT role FROM utilisateurs WHERE id=%s", (identifiant,))
    ligne = cur.fetchone()
    cur.close()
    if not ligne:
        return AUCUN_SITE
    return sites_du_compte(conn, {"sub": identifiant, "role": ligne[0]})


def sites_du_proprietaire(conn, identifiant) -> Optional[list]:
    """Périmètre du compte propriétaire d'un traitement différé, relu à l'exécution.

    Contrairement aux rapports, un traitement qui écrit n'a pas de propriétaire implicite :
    un identifiant nul, un compte supprimé, désactivé ou expiré lèvent un refus, quel que
    soit le type des éléments traités.
    """
    if identifiant is None:
        raise HTTPException(403, "Ce traitement n'a pas de compte propriétaire")
    cur = conn.cursor()
    cur.execute("SELECT role, actif, date_expiration_acces FROM utilisateurs WHERE id=%s", (identifiant,))
    ligne = cur.fetchone()
    cur.close()
    if not ligne:
        raise HTTPException(403, "Le compte propriétaire de ce traitement n'existe plus")
    role, actif, expiration = ligne
    if not actif:
        raise HTTPException(403, "Le compte propriétaire de ce traitement est désactivé")
    if expiration and expiration < date.today():
        raise HTTPException(403, "L'accès du compte propriétaire de ce traitement a expiré")
    return sites_du_compte(conn, {"sub": identifiant, "role": role})


def reglage(conn, cle: str, defaut: str) -> str:
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle=%s", (cle,))
    ligne = cur.fetchone()
    cur.close()
    return ligne[0] if ligne and ligne[0] not in (None, "") else defaut


def mode_acquisitions(conn) -> str:
    valeur = reglage(conn, "reseau_acquisitions_mode", "autonome")
    return valeur if valeur in MODES_ACQUISITIONS else "autonome"


def visibilite_usagers(conn) -> str:
    valeur = reglage(conn, "reseau_usagers_visibilite", "reseau")
    return valeur if valeur in VISIBILITES_USAGERS else "reseau"


def mode_cartes(conn) -> str:
    valeur = reglage(conn, "reseau_cartes_mode", "unique")
    return valeur if valeur in MODES_CARTES else "unique"


def sites_acquisitions(conn, profil) -> Optional[list]:
    """Sites dont l'agent voit les acquisitions. La gestion groupée lève le cloisonnement."""
    if mode_acquisitions(conn) == "groupe":
        return None
    return sites_du_compte(conn, profil)


def sites_usagers(conn, profil) -> Optional[list]:
    """Sites dont l'agent voit les lecteurs, selon la visibilité choisie pour le réseau."""
    if visibilite_usagers(conn) == "reseau":
        return None
    return sites_du_compte(conn, profil)


def clause(sites: Optional[Iterable[int]], colonne: str, avec_nul: bool = False):
    """Rend (sql, paramètres) d'un filtre de liste, « 1=1 » quand rien ne restreint."""
    if sites is None:
        return "1=1", []
    sites = list(sites)
    marques = ",".join(["%s"] * len(sites))
    sql = f"{colonne} IN ({marques})"
    if avec_nul:
        sql = f"({colonne} IS NULL OR {sql})"
    return sql, sites


def clause_usagers(sites: Optional[Iterable[int]], alias: str = "u"):
    """Un lecteur relève d'un site par son rattachement ou par une carte qu'il y détient.

    Le lecteur sans site de rattachement appartient à tout le réseau.
    """
    if sites is None:
        return "1=1", []
    sites = list(sites)
    marques = ",".join(["%s"] * len(sites))
    sql = (f"({alias}.site_id IS NULL OR {alias}.site_id IN ({marques}) OR EXISTS "
           f"(SELECT 1 FROM usager_cartes c_p WHERE c_p.usager_id={alias}.id AND c_p.actif=1 "
           f"AND c_p.site_id IN ({marques})))")
    return sql, sites + sites


# Distingue « liste non fournie » de « aucune restriction », que None désigne déjà.
_COMPTE = object()


def exiger_site(conn, profil, site_id, sites=_COMPTE) -> None:
    """Refuse un site hors du périmètre. Sert aux écritures qui nomment un site."""
    autorises = sites_du_compte(conn, profil) if sites is _COMPTE else sites
    if autorises is None or site_id is None:
        return
    if int(site_id) not in autorises:
        raise HTTPException(403, "Cette bibliothèque est hors du périmètre de votre compte")


def exiger_site_de_l_objet(conn, profil, site_id) -> None:
    """Variante pour un objet existant : l'objet sans bibliothèque vaut pour tout le réseau,
    et un agent limité ne l'écrit pas."""
    autorises = sites_du_compte(conn, profil)
    if autorises is None:
        return
    if site_id is None:
        raise HTTPException(403, "Cet élément est géré à l'échelle du réseau : votre compte ne peut pas le modifier")
    exiger_site(conn, profil, site_id, autorises)


def site_cible(conn, profil, valeur, sites=_COMPTE) -> int:
    """Bibliothèque visée par une affectation : valeur normalisée une fois, puis contrôlée.

    Le contrôle et l'écriture portent ainsi sur le même entier. `int(True)` et `int(1.5)`
    passeraient le contrôle sous un numéro, et la base en écrirait un autre. L'appelant
    enregistre et lie la valeur rendue, jamais la valeur reçue.
    """
    if isinstance(valeur, str) and re.fullmatch(r"[0-9]{1,10}", valeur):
        valeur = int(valeur)
    if isinstance(valeur, bool) or not isinstance(valeur, int) or valeur <= 0:
        raise HTTPException(400, "Bibliothèque invalide : indiquez le numéro d'un site")
    exiger_site(conn, profil, valeur, sites)
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM sites WHERE id=%s", (valeur,))
    existe = cur.fetchone()
    cur.close()
    if not existe:
        raise HTTPException(400, "Cette bibliothèque n'existe pas")
    return valeur


def site_pour_creation(conn, profil, demande, sites=_COMPTE):
    """Site d'un objet qu'un agent limité crée.

    Un agent limité à une seule bibliothèque n'a pas à la préciser. Limité à
    plusieurs, il choisit : le logiciel ne devine pas à quel budget rattacher l'objet.
    """
    autorises = sites_du_compte(conn, profil) if sites is _COMPTE else sites
    if autorises is None:
        return demande
    if demande is None:
        if len(autorises) == 1:
            return autorises[0]
        raise HTTPException(400, "Précisez la bibliothèque : votre compte en couvre plusieurs")
    exiger_site(conn, profil, demande, autorises)
    return demande


def refuser_lot_hors_perimetre(conn, profil, type_entite: str, ids: list, sites=_COMPTE) -> None:
    """Un traitement par lot échoue en entier dès qu'un élément sort du périmètre.

    Sauter ces éléments en silence laisserait croire que tout le panier a été traité.
    """
    if not ids:
        return
    if sites is _COMPTE:
        sites = sites_du_compte(conn, profil)
    if sites is None:
        return
    marques = ",".join(["%s"] * len(ids))
    cur = conn.cursor()
    if type_entite == "exemplaire":
        filtre, valeurs = clause(sites, "site_id", avec_nul=True)
        cur.execute(f"SELECT COUNT(*) FROM exemplaires WHERE id IN ({marques}) AND NOT {filtre}",
                    list(ids) + valeurs)
    elif type_entite == "usager":
        filtre, valeurs = clause_usagers(sites)
        cur.execute(f"SELECT COUNT(*) FROM usagers u WHERE u.id IN ({marques}) AND NOT {filtre}",
                    list(ids) + valeurs)
    else:
        cur.close()
        return
    hors = cur.fetchone()[0]
    cur.close()
    if hors:
        raise HTTPException(403, f"{hors} élément(s) de ce panier relèvent d'une autre bibliothèque : "
                                 "retirez-les avant d'appliquer le traitement")
