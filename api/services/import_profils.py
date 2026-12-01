"""Profils d'import : ce qu'une source apporte et comment le catalogue le reçoit.

Un profil choisit le format du fichier, ses colonnes quand il est tabulé, les zones à
écarter, renommer ou ajouter, la lecture de la 995, la correspondance des valeurs et le
sort des doublons. Toute source qui remet un fichier s'ajoute à l'écran, sans développement.
"""
from __future__ import annotations

import csv
import io
import json
import re
from typing import Optional
from urllib.parse import quote

from fastapi import HTTPException

from migration.paquet import lire_995
from services import sortie_http
from migration.pivot import NoticePivot, SousZone, Zone

FORMATS = ("unimarc", "intermarc", "marc21", "marcxml", "dublincore", "csv")
CRITERES_DOUBLON = ("isbn", "ean", "issn", "titre_auteur", "titre_auteur_editeur", "titre_edition")
CRITERES_DEFAUT = ["isbn", "titre_auteur"]
_ZONE_SOUS_ZONE = re.compile(r"^(\d{3})\$([0-9a-z])$")


def _json(valeur, defaut):
    if isinstance(valeur, (dict, list)):
        return valeur
    try:
        return json.loads(valeur) if valeur else defaut
    except ValueError:
        return defaut


def normaliser(ligne: dict) -> dict:
    """Profil lu en base, champs JSON décodés."""
    p = dict(ligne)
    for cle, defaut in (("colonnes", {}), ("renommages", {}), ("zones_ajoutees", []),
                        ("correspondance_995", {}), ("correspondance_valeurs", {})):
        p[cle] = _json(p.get(cle), defaut)
    for cle in ("creer_exemplaires", "lier_autorites", "est_depot", "actif", "systeme"):
        p[cle] = bool(p.get(cle))
    if p.get("created_at") is not None:
        p["created_at"] = str(p["created_at"])
    return p


def parse_tabule(data: bytes, profil: dict) -> list:
    """Fichier tabulé : une ligne donne une notice, les colonnes du profil donnent ses zones."""
    encodage = profil.get("encodage") or "utf-8"
    try:
        texte = data.decode("utf-8-sig" if encodage.lower().startswith("utf") else encodage)
    except (UnicodeDecodeError, LookupError):
        texte = data.decode("latin-1")
    separateur = (profil.get("separateur") or ";").replace("\\t", "\t")[:1]
    lecteur = csv.DictReader(io.StringIO(texte), delimiter=separateur)
    colonnes = {str(k).strip().casefold(): v for k, v in (profil.get("colonnes") or {}).items()}
    if not colonnes:
        raise ValueError("Ce profil ne déclare aucune colonne")
    entetes = {str(e).strip().casefold() for e in (lecteur.fieldnames or [])}
    if not entetes & set(colonnes):
        raise ValueError("Aucune colonne du fichier ne correspond au profil. Colonnes lues : "
                         + ", ".join(lecteur.fieldnames or []))
    notices = []
    for rang, ligne in enumerate(lecteur):
        par_zone: dict = {}
        for entete, valeur in ligne.items():
            cible = colonnes.get(str(entete or "").strip().casefold())
            valeur = (valeur or "").strip() if isinstance(valeur, str) else ""
            if not cible or not valeur:
                continue
            m = _ZONE_SOUS_ZONE.match(str(cible))
            if m:
                par_zone.setdefault(m.group(1), []).append({"code": m.group(2), "valeur": valeur, "position": len(par_zone.get(m.group(1), []))})
        if not par_zone:
            continue
        zones = [{"code": code, "ind1": " ", "ind2": " ", "position": i, "sous_zones": sz}
                 for i, (code, sz) in enumerate(sorted(par_zone.items()))]
        notices.append({"type_doc": profil.get("type_doc") or "monographie", "zones": zones, "rang_source": rang})
    return notices


def _liste_codes(valeur: Optional[str]) -> list:
    return [c.strip().upper() for c in re.split(r"[,;\s]+", valeur or "") if c.strip()]


def _concerne(code: str, motifs: list) -> bool:
    return any(len(m) == len(code) and all(a == "X" or a == b for a, b in zip(m, code.upper())) for m in motifs)


def appliquer(notice: dict, profil: dict) -> dict:
    """Applique le profil à une notice lue : zones écartées, renommées, ajoutées, type de document."""
    ignorees = _liste_codes(profil.get("zones_ignorees"))
    renommages = {str(k): str(v) for k, v in (profil.get("renommages") or {}).items()}
    zones = []
    for z in notice.get("zones", []):
        if _concerne(z["code"], ignorees):
            continue
        zones.append({**z, "code": renommages.get(z["code"], z["code"])})
    rang = len(zones)
    for ajout in profil.get("zones_ajoutees") or []:
        m = _ZONE_SOUS_ZONE.match(str(ajout.get("cible") or ""))
        if m and ajout.get("valeur"):
            zones.append({"code": m.group(1), "ind1": " ", "ind2": " ", "position": rang,
                          "sous_zones": [{"code": m.group(2), "valeur": str(ajout["valeur"]), "position": 0}]})
            rang += 1
    sortie = {**notice, "zones": zones}
    if profil.get("type_doc"):
        sortie["type_doc"] = profil["type_doc"]
    return sortie


def _pivot(notice: dict) -> NoticePivot:
    return NoticePivot(source_id=str(notice.get("rang_source", "")), zones=[
        Zone(code=z["code"], sous_zones=[SousZone(code=s["code"], valeur=s.get("valeur") or "") for s in z.get("sous_zones", [])])
        for z in notice.get("zones", [])])


def _traduire(valeurs: dict, champ: str, valeur):
    table = valeurs.get(champ) or {}
    return table.get(valeur, valeur) if valeur not in (None, "") else valeur


def exemplaires_de_notice(notice: dict, profil: dict) -> list:
    """Exemplaires décrits en 995 : la lecture de zone est celle de la reprise de données."""
    correspondance = profil.get("correspondance_995") or {}
    valeurs = profil.get("correspondance_valeurs") or {}
    sortie = []
    for ex in lire_995(_pivot(notice), correspondance):
        sortie.append({
            "code_barres": ex.code_barres or None,
            "cote": ex.cote,
            "section": _traduire(valeurs, "section", ex.section),
            "localisation": _traduire(valeurs, "localisation", getattr(ex, "localisation_libelle", None)),
            "type_doc": _traduire(valeurs, "type_exemplaire", ex.type_exemplaire),
            "site_code": _traduire(valeurs, "site_code", ex.site_code),
            "statut": _traduire(valeurs, "statut", ex.statut),
            "note": getattr(ex, "note", None),
        })
    return sortie


def sans_995(notice: dict) -> dict:
    return {**notice, "zones": [z for z in notice.get("zones", []) if z["code"] != "995"]}


def site_de_code(cur, code, defaut: Optional[int]) -> Optional[int]:
    """Le code lu désigne un site par son identifiant, une fois passé par la correspondance."""
    if code is None or code == "":
        return defaut
    if str(code).isdigit():
        cur.execute("SELECT id FROM sites WHERE id=%s", (int(code),))
        trouve = cur.fetchone()
        if trouve:
            return trouve[0]
    cur.execute("SELECT id FROM sites WHERE code=%s OR nom=%s LIMIT 1", (str(code), str(code)))
    trouve = cur.fetchone()
    return trouve[0] if trouve else defaut


# ── Récupération d'une notice chez un fournisseur ────────────────────────────

ISBN_ADMIS = re.compile(r"^[0-9Xx-]{10,17}$")


def recuperer(url_modele: str, isbn: str, plafond: int = 5 * 1024 * 1024) -> bytes:
    """Télécharge la notice d'un ISBN à l'adresse déclarée dans le profil.

    Seul le protocole https sort, vers une adresse publique ; chaque redirection repasse par
    le même contrôle, et la taille comme le délai restent plafonnés.
    """
    import httpx
    if not ISBN_ADMIS.fullmatch(isbn or ""):
        raise HTTPException(400, "ISBN invalide")
    url = (url_modele or "").replace("{isbn}", quote(isbn, safe=""))
    try:
        reponse = sortie_http.demander("GET", url, delai=20, plafond=plafond)
    except sortie_http.AdresseRefusee as refus:
        raise HTTPException(400, f"Adresse du fournisseur refusée : {refus}")
    except ValueError as refus:
        raise HTTPException(502, f"Réponse du fournisseur refusée : {refus}")
    except (httpx.HTTPError, TimeoutError) as e:
        raise HTTPException(502, f"Le fournisseur ne répond pas : {e}")
    if reponse.statut != 200:
        raise HTTPException(502, f"Le fournisseur répond {reponse.statut}")
    return reponse.contenu
