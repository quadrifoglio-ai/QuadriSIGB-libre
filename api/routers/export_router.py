"""
Export configurable : CSV, tableur (.xlsx), XML, PDF (HTML imprimable), UNIMARC ISO 2709.
Entités supportées : notices, exemplaires, usagers.
Export unifié : notices + exemplaires dénormalisés (1 ligne par exemplaire).
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse, Response
from pydantic import BaseModel
from typing import Optional
from db import get_db
from services import perimetre
from auth import get_current_user
from services.formats_export import TYPE_MIME_XLSX
from services import exemplaire_cotation
import csv
import io
import json
from datetime import date, datetime

router = APIRouter(prefix="/api/export", tags=["export"])

# Formats servis par le moteur tabulaire. Le CSV s'ouvre partout, le tableur
# conserve les nombres, le XML alimente une chaîne de traitement, le PDF passe
# par un tableau imprimable. UNIMARC suit un chemin distinct : il ne s'agit pas
# de colonnes mais de notices complètes.
FORMATS_TABULAIRES = ("csv", "xlsx", "xml", "pdf", "docx", "odt")


# ── Schémas ──────────────────────────────────────────────────────────────────

class ExportRequest(BaseModel):
    fields: list[str]
    format: str = "csv"           # csv | xlsx | xml | pdf
    filters: dict = {}            # search, statut, site_id …
    panier_id: int | None = None
    notice_ids: list[int] = []    # direct list of notice IDs (from selection)

class UnifiedExportRequest(BaseModel):
    notice_fields: list[str] = []      # zone_200, zone_700, titre, auteur, isbn, etc.
    exemplaire_fields: list[str] = []  # ex_code_barres, ex_cote, ex_statut, etc.
    format: str = "csv"                # csv | xlsx | xml | pdf
    filters: dict = {}                 # search, statut, site_id, type_doc
    notice_ids: list[int] = []         # from selection
    panier_id: int | None = None
    modele_id: int | None = None       # load a saved model

class UnimarcExportRequest(BaseModel):
    notice_ids: list[int] = []
    panier_id: int | None = None
    search: str | None = None

class ModeleExportIn(BaseModel):
    nom: str
    entity_type: str = "unified"  # unified | notices | exemplaires | usagers
    fields: list[str] = []        # legacy format
    notice_fields: list[str] = [] # new unified format
    exemplaire_fields: list[str] = []  # new unified format
    format: str = "csv"
    filters: dict = {}
    portee: str = "perso"             # perso | partage


# ── Modèles d'export (CRUD) ─────────────────────────────────────────────────

@router.get("/modeles")
def list_modeles(conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor()
    uid = int(user["sub"])
    cur.execute(
        "SELECT id, nom, entity_type, fields, format, filters, created_at, portee, user_id "
        "FROM modeles_export WHERE user_id=%s OR portee='partage' ORDER BY (portee='partage'), nom",
        (uid,)
    )
    rows = cur.fetchall()
    cur.close()
    result = []
    for r in rows:
        fields_raw = json.loads(r[3] or "[]")
        filters_raw = json.loads(r[5] or "{}")
        entry = {
            "id": r[0], "nom": r[1], "entity_type": r[2],
            "format": r[4], "filters": filters_raw,
            "created_at": r[6].isoformat() if r[6] else None,
            "portee": r[7] or "perso", "owner": r[8] == uid,
        }
        # Backward compat: old format stores list of strings in fields
        # New format stores {"notice_fields": [...], "exemplaire_fields": [...]}
        if isinstance(fields_raw, dict):
            entry["notice_fields"] = fields_raw.get("notice_fields", [])
            entry["exemplaire_fields"] = fields_raw.get("exemplaire_fields", [])
            entry["fields"] = []
        else:
            entry["fields"] = fields_raw
            entry["notice_fields"] = []
            entry["exemplaire_fields"] = []
        result.append(entry)
    return result

@router.post("/modeles")
def create_modele(body: ModeleExportIn, conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor()
    # New unified format: store notice_fields + exemplaire_fields as dict
    if body.notice_fields or body.exemplaire_fields:
        fields_data = json.dumps({"notice_fields": body.notice_fields, "exemplaire_fields": body.exemplaire_fields})
    else:
        fields_data = json.dumps(body.fields)
    cur.execute(
        "INSERT INTO modeles_export (nom, entity_type, fields, format, filters, portee, user_id) VALUES (%s,%s,%s,%s,%s,%s,%s)",
        (body.nom, body.entity_type, fields_data, body.format, json.dumps(body.filters),
         "partage" if body.portee == "partage" else "perso", int(user["sub"]))
    )
    conn.commit()
    mid = cur.lastrowid
    cur.close()
    return {"id": mid, "nom": body.nom}

@router.delete("/modeles/{mid}")
def delete_modele(mid: int, conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("DELETE FROM modeles_export WHERE id=%s AND user_id=%s", (mid, int(user["sub"])))
    conn.commit()
    cur.close()
    return {"ok": True}


# ── Définition des champs exportables ────────────────────────────────────────

FIELDS_NOTICES = [
    # Champs calculés
    {"key": "titre",            "label": "Titre",              "default": True},
    {"key": "auteur",           "label": "Auteur",             "default": True},
    {"key": "editeur",          "label": "Éditeur",            "default": True},
    {"key": "date_publication", "label": "Date de publication", "default": True},
    {"key": "isbn",             "label": "ISBN",               "default": True},
    {"key": "type_doc",         "label": "Type de document",   "default": True},
    {"key": "cote",             "label": "Cote",               "default": False},
    {"key": "nb_exemplaires",   "label": "Nb exemplaires",     "default": False},
    # Toutes les zones UNIMARC
    {"key": "zone_001", "label": "001 Identifiant notice",     "default": False},
    {"key": "zone_010", "label": "010 ISBN",                   "default": False},
    {"key": "zone_011", "label": "011 ISSN",                   "default": False},
    {"key": "zone_020", "label": "020 Numéro biblio. national","default": False},
    {"key": "zone_035", "label": "035 Identifiants système",   "default": False},
    {"key": "zone_073", "label": "073 EAN",                    "default": False},
    {"key": "zone_100", "label": "100 Données générales",      "default": False},
    {"key": "zone_101", "label": "101 Langue",                 "default": False},
    {"key": "zone_102", "label": "102 Pays de publication",    "default": False},
    {"key": "zone_105", "label": "105 Codes textes monogr.",   "default": False},
    {"key": "zone_106", "label": "106 Codes forme",            "default": False},
    {"key": "zone_110", "label": "110 Codes périodiques",      "default": False},
    {"key": "zone_115", "label": "115 Codes images animées",   "default": False},
    {"key": "zone_116", "label": "116 Codes images fixes",     "default": False},
    {"key": "zone_120", "label": "120 Codes cartographiques",  "default": False},
    {"key": "zone_135", "label": "135 Codes ressources élec.", "default": False},
    {"key": "zone_181", "label": "181 Type de contenu",        "default": False},
    {"key": "zone_182", "label": "182 Type de médiation",      "default": False},
    {"key": "zone_183", "label": "183 Type de support",        "default": False},
    {"key": "zone_200", "label": "200 Titre et responsabilité","default": False},
    {"key": "zone_205", "label": "205 Édition",                "default": False},
    {"key": "zone_210", "label": "210 Publication/diffusion",  "default": False},
    {"key": "zone_214", "label": "214 Publication (RDA)",      "default": False},
    {"key": "zone_215", "label": "215 Description physique",   "default": False},
    {"key": "zone_225", "label": "225 Collection",             "default": False},
    {"key": "zone_300", "label": "300 Notes générales",        "default": False},
    {"key": "zone_301", "label": "301 Notes identifiant",      "default": False},
    {"key": "zone_302", "label": "302 Notes information codée","default": False},
    {"key": "zone_303", "label": "303 Notes générales (suite)","default": False},
    {"key": "zone_304", "label": "304 Notes titre/responsab.", "default": False},
    {"key": "zone_305", "label": "305 Notes édition",          "default": False},
    {"key": "zone_306", "label": "306 Notes publication",      "default": False},
    {"key": "zone_307", "label": "307 Notes description phys.","default": False},
    {"key": "zone_310", "label": "310 Notes reliure/dispo",    "default": False},
    {"key": "zone_320", "label": "320 Notes bibliogr./index",  "default": False},
    {"key": "zone_321", "label": "321 Notes index cumulatif",  "default": False},
    {"key": "zone_327", "label": "327 Notes contenu",          "default": False},
    {"key": "zone_328", "label": "328 Notes thèse",            "default": False},
    {"key": "zone_330", "label": "330 Résumé/extrait",         "default": False},
    {"key": "zone_345", "label": "345 Notes acquisition",      "default": False},
    {"key": "zone_410", "label": "410 Collection",             "default": False},
    {"key": "zone_452", "label": "452 Édition sur autre support","default": False},
    {"key": "zone_461", "label": "461 Niveau ensemble",        "default": False},
    {"key": "zone_462", "label": "462 Niveau sous-ensemble",   "default": False},
    {"key": "zone_463", "label": "463 Niveau pièce",           "default": False},
    {"key": "zone_464", "label": "464 Pièce analytique",       "default": False},
    {"key": "zone_500", "label": "500 Titre uniforme",         "default": False},
    {"key": "zone_501", "label": "501 Titre collectif uniforme","default": False},
    {"key": "zone_503", "label": "503 Titre forme",            "default": False},
    {"key": "zone_510", "label": "510 Titre parallèle",        "default": False},
    {"key": "zone_512", "label": "512 Titre couverture",       "default": False},
    {"key": "zone_516", "label": "516 Titre de dos",           "default": False},
    {"key": "zone_517", "label": "517 Autres variantes titre", "default": False},
    {"key": "zone_600", "label": "600 Nom de personne sujet",  "default": False},
    {"key": "zone_601", "label": "601 Collectivité sujet",     "default": False},
    {"key": "zone_602", "label": "602 Nom de famille sujet",   "default": False},
    {"key": "zone_604", "label": "604 Auteur-titre sujet",     "default": False},
    {"key": "zone_605", "label": "605 Titre sujet",            "default": False},
    {"key": "zone_606", "label": "606 Vedette matière",        "default": False},
    {"key": "zone_607", "label": "607 Vedette géographique",   "default": False},
    {"key": "zone_608", "label": "608 Vedette forme/genre",    "default": False},
    {"key": "zone_610", "label": "610 Indexation libre",       "default": False},
    {"key": "zone_615", "label": "615 Catégorie sujet",        "default": False},
    {"key": "zone_616", "label": "616 Marque deposee",         "default": False},
    {"key": "zone_620", "label": "620 Lieu accès",             "default": False},
    {"key": "zone_676", "label": "676 Classification Dewey",   "default": False},
    {"key": "zone_680", "label": "680 Classification LC",      "default": False},
    {"key": "zone_686", "label": "686 Autres classifications", "default": False},
    {"key": "zone_700", "label": "700 Auteur principal",       "default": False},
    {"key": "zone_701", "label": "701 Co-auteur",              "default": False},
    {"key": "zone_702", "label": "702 Auteur secondaire",      "default": False},
    {"key": "zone_710", "label": "710 Collectivité principale","default": False},
    {"key": "zone_711", "label": "711 Co-collectivité",        "default": False},
    {"key": "zone_712", "label": "712 Collectivité secondaire","default": False},
    {"key": "zone_801", "label": "801 Source catalogage",      "default": False},
    {"key": "zone_856", "label": "856 Accès électronique",     "default": False},
    {"key": "zone_900", "label": "900+ Zones locales",         "default": False},
]
# Note: le backend accepte n'importe quelle clé "zone_XXX" (001-999).
# La liste ci-dessus contient les zones courantes pour l'affichage UI.
# Le frontend permet d'ajouter des zones libres.

FIELDS_EXEMPLAIRES = [
    {"key": "code_barres",      "label": "Code-barres",        "default": True},
    {"key": "cote",             "label": "Cote",               "default": True},
    {"key": "cote_type",        "label": "Type de cote",       "default": False},
    {"key": "titre",            "label": "Titre",              "default": True},
    {"key": "auteur",           "label": "Auteur",             "default": True},
    {"key": "type_doc",         "label": "Type de document",   "default": True},
    {"key": "statut",           "label": "Statut",             "default": True},
    {"key": "localisation",     "label": "Localisation",       "default": True},
    {"key": "localisation_temporaire",     "label": "Localisation temporaire",     "default": False},
    {"key": "localisation_temporaire_fin", "label": "Fin de localisation temporaire", "default": False},
    {"key": "zone_locale_1",    "label": "Zone locale 1",      "default": False},
    {"key": "zone_locale_2",    "label": "Zone locale 2",      "default": False},
    {"key": "zone_locale_3",    "label": "Zone locale 3",      "default": False},
    {"key": "section",          "label": "Section",            "default": True},
    {"key": "site",             "label": "Site",               "default": False},
    {"key": "motif_pilon",      "label": "Motif de désherbage", "default": False},
    {"key": "date_acquisition", "label": "Date d'acquisition", "default": False},
    {"key": "prix",             "label": "Prix",               "default": False},
    {"key": "pret_possible",    "label": "Prêt possible",      "default": False},
    {"key": "reservable",       "label": "Réservable",          "default": False},
    # Champs de gestion / circulation (cumul source + circulation)
    {"key": "nb_prets_total",          "label": "Nb prêts cumulés",        "default": False},
    {"key": "date_derniere_circulation","label": "Dernière circulation",    "default": False},
    {"key": "code_gestion",            "label": "Code de gestion",         "default": False},
    {"key": "dernier_emprunteur",      "label": "Dernier emprunteur",      "default": False},
    {"key": "numero_inventaire",       "label": "N° d'inventaire",         "default": False},
]

FIELDS_EXEMPLAIRES_UNIFIED = [
    {"key": "ex_code_barres",      "label": "Code-barres"},
    {"key": "ex_cote",             "label": "Cote"},
    {"key": "ex_cote_type",        "label": "Type de cote"},
    {"key": "ex_statut",           "label": "Statut"},
    {"key": "ex_type_doc",         "label": "Type de document"},
    {"key": "ex_localisation",     "label": "Localisation"},
    {"key": "ex_localisation_temporaire",     "label": "Localisation temporaire"},
    {"key": "ex_localisation_temporaire_fin", "label": "Fin de localisation temporaire"},
    {"key": "ex_zone_locale_1",    "label": "Zone locale 1"},
    {"key": "ex_zone_locale_2",    "label": "Zone locale 2"},
    {"key": "ex_zone_locale_3",    "label": "Zone locale 3"},
    {"key": "ex_section",          "label": "Section"},
    {"key": "ex_site",             "label": "Site / Bibliothèque"},
    {"key": "ex_flottant",         "label": "Fonds flottant"},
    {"key": "ex_pret_possible",    "label": "Prêtable"},
    {"key": "ex_reservable",       "label": "Réservable"},
    {"key": "ex_prix",             "label": "Prix"},
    {"key": "ex_date_acquisition", "label": "Date d'acquisition"},
    {"key": "ex_note",             "label": "Note"},
    {"key": "ex_thesaurus",        "label": "Thésaurus"},
]

FIELDS_USAGERS = [
    {"key": "numero",           "label": "Numéro",             "default": True},
    {"key": "nom",              "label": "Nom",                "default": True},
    {"key": "prenom",           "label": "Prénom",             "default": True},
    {"key": "email",            "label": "E-mail",             "default": True},
    {"key": "telephone",        "label": "Téléphone",          "default": False},
    {"key": "adresse",          "label": "Adresse",            "default": False},
    {"key": "ville",            "label": "Ville",              "default": False},
    {"key": "code_postal",      "label": "Code postal",        "default": False},
    {"key": "type_abonnement",  "label": "Type d'abonnement",  "default": True},
    {"key": "date_inscription", "label": "Date d'inscription",  "default": True},
    {"key": "date_expiration",  "label": "Date d'expiration",   "default": False},
    {"key": "actif",            "label": "Actif",              "default": True},
    {"key": "nb_prets_en_cours","label": "Prêts en cours",     "default": False},
]

FIELDS_PRETS = [
    {"key": "emprunteur",         "label": "Emprunteur",          "default": True},
    {"key": "usager_numero",      "label": "N° usager",           "default": True},
    {"key": "code_barres",        "label": "Code-barres",         "default": True},
    {"key": "titre",              "label": "Titre",               "default": True},
    {"key": "cote",               "label": "Cote",                "default": False},
    {"key": "date_pret",          "label": "Prêté le",            "default": True},
    {"key": "date_retour_prevue", "label": "Échéance",            "default": True},
    {"key": "retard_jours",       "label": "Retard (jours)",      "default": True},
    {"key": "date_retour_effective","label": "Rendu le",          "default": False},
    {"key": "statut",             "label": "Statut",              "default": True},
    {"key": "nb_prolongations",   "label": "Prolongations",       "default": False},
    {"key": "site_pret",          "label": "Site de prêt",        "default": False},
    {"key": "site_retour",        "label": "Site de retour",      "default": False},
]

FIELDS_MAP = {
    "notices": FIELDS_NOTICES,
    "exemplaires": FIELDS_EXEMPLAIRES,
    "usagers": FIELDS_USAGERS,
    "prets": FIELDS_PRETS,
}


# ── Helpers ──────────────────────────────────────────────────────────────────

def _fmt(val) -> str:
    if val is None:
        return ""
    if isinstance(val, (date, datetime)):
        return val.isoformat()
    if isinstance(val, bool):
        return "Oui" if val else "Non"
    return str(val)


def _get_zone_text(zones: list[dict], zone_code: str) -> str:
    """Concatène toutes les sous-zones d'une zone donnée."""
    parts = []
    for z in zones:
        if z.get("code") == zone_code:
            for sz in z.get("sous_zones", []):
                if sz.get("valeur"):
                    parts.append(sz["valeur"])
    return " ; ".join(parts)


def _panier_item_ids(conn, panier_id: int) -> list[int]:
    cur = conn.cursor()
    cur.execute("SELECT item_id FROM panier_items WHERE panier_id = %s", (panier_id,))
    ids = [r[0] for r in cur.fetchall()]
    cur.close()
    return ids


# ── Requêtes données ─────────────────────────────────────────────────────────

def _query_notices(conn, fields: list[str], filters: dict, panier_id: int | None, notice_ids: list[int] | None = None) -> list[dict]:
    cur = conn.cursor(dictionary=True)

    # Récupérer les notices brutes
    where, vals = ["n.statut != 'supprime'"], []

    if notice_ids:
        ph = ",".join(["%s"] * len(notice_ids))
        where.append(f"n.id IN ({ph})")
        vals.extend(notice_ids)

    if panier_id:
        item_ids = _panier_item_ids(conn, panier_id)
        if not item_ids:
            return []
        ph = ",".join(["%s"] * len(item_ids))
        where.append(f"n.id IN ({ph})")
        vals.extend(item_ids)

    search = filters.get("search", "").strip()
    if search:
        where.append("""EXISTS (
            SELECT 1 FROM zones z2 JOIN sous_zones sz2 ON sz2.zone_id = z2.id
            WHERE z2.notice_id = n.id AND sz2.valeur LIKE %s
        )""")
        vals.append(f"%{search}%")

    statut = filters.get("statut", "").strip()
    if statut:
        where.append("n.statut = %s")
        vals.append(statut)

    cur.execute(f"""
        SELECT n.id, n.type_doc, n.statut
        FROM notices n
        WHERE {' AND '.join(where)}
        ORDER BY n.id
    """, vals)
    notices_raw = cur.fetchall()

    if not notices_raw:
        cur.close()
        return []

    # Préparer les résultats
    notice_ids = [n["id"] for n in notices_raw]
    notice_map = {n["id"]: n for n in notices_raw}

    # Charger les zones en une seule requête
    need_zones = any(f.startswith("zone_") for f in fields) or \
                 any(f in ("titre", "auteur", "editeur", "date_publication", "isbn", "cote") for f in fields)
    zones_map: dict[int, list[dict]] = {nid: [] for nid in notice_ids}

    if need_zones:
        ph = ",".join(["%s"] * len(notice_ids))
        cur.execute(f"""
            SELECT z.notice_id, z.code, sz.code AS sz_code, sz.valeur
            FROM zones z
            LEFT JOIN sous_zones sz ON sz.zone_id = z.id
            WHERE z.notice_id IN ({ph})
            ORDER BY z.notice_id, z.position, sz.position
        """, notice_ids)
        for r in cur.fetchall():
            zones_map[r["notice_id"]].append(r)

    # Nb exemplaires si demandé
    nb_ex_map: dict[int, int] = {}
    if "nb_exemplaires" in fields:
        ph = ",".join(["%s"] * len(notice_ids))
        cur.execute(f"SELECT notice_id, COUNT(*) AS cnt FROM exemplaires WHERE notice_id IN ({ph}) GROUP BY notice_id", notice_ids)
        for r in cur.fetchall():
            nb_ex_map[r["notice_id"]] = r["cnt"]

    cur.close()

    # Assemblage
    results = []
    for nid in notice_ids:
        n = notice_map[nid]
        row: dict = {}
        # Regrouper les zones par code
        zbc: dict[str, list[dict]] = {}
        for zr in zones_map.get(nid, []):
            zbc.setdefault(zr["code"], []).append(zr)

        def _sz_val(zone_code: str, sz_code: str) -> str:
            for z in zbc.get(zone_code, []):
                if z.get("sz_code") == sz_code and z.get("valeur"):
                    return z["valeur"]
            return ""

        def _sz_all(zone_code: str) -> str:
            parts = []
            for z in zbc.get(zone_code, []):
                if z.get("valeur"):
                    parts.append(z["valeur"])
            return " ; ".join(parts)

        for f in fields:
            if f == "titre":
                row[f] = _sz_val("200", "a")
            elif f == "auteur":
                nom = _sz_val("700", "a")
                prenom = _sz_val("700", "b")
                row[f] = f"{nom}, {prenom}".strip(", ") if nom else ""
            elif f == "editeur":
                row[f] = _sz_val("210", "c")
            elif f == "date_publication":
                row[f] = _sz_val("210", "d")
            elif f == "isbn":
                row[f] = _sz_val("010", "a")
            elif f == "type_doc":
                row[f] = n.get("type_doc", "")
            elif f == "cote":
                row[f] = _sz_val("686", "a") or _sz_val("676", "a")
            elif f == "nb_exemplaires":
                row[f] = nb_ex_map.get(nid, 0)
            elif f.startswith("zone_"):
                zcode = f.replace("zone_", "")
                row[f] = _sz_all(zcode)
            else:
                row[f] = ""
        results.append(row)
    return results


def _query_exemplaires(conn, fields: list[str], filters: dict, panier_id: int | None) -> list[dict]:
    cur = conn.cursor(dictionary=True)
    where, vals = ["1=1"], []

    if panier_id:
        item_ids = _panier_item_ids(conn, panier_id)
        if not item_ids:
            return []
        ph = ",".join(["%s"] * len(item_ids))
        where.append(f"e.id IN ({ph})")
        vals.extend(item_ids)

    search = filters.get("search", "").strip()
    if search:
        where.append("(e.code_barres LIKE %s OR e.cote LIKE %s)")
        vals += [f"%{search}%", f"%{search}%"]

    statut = filters.get("statut", "").strip()
    if statut:
        where.append("e.statut = %s")
        vals.append(statut)

    site_id = filters.get("site_id")
    if site_id:
        where.append("e.site_id = %s")
        vals.append(int(site_id))

    # Parité facettes avec /exemplaires/search
    for fkey, col in (("section", "e.section"), ("localisation", "e.localisation"),
                      ("type_doc", "e.type_doc"), ("site", "s.nom"),
                      ("cote_type", "e.cote_type"),
                      ("zone_locale_1", "e.zone_locale_1"),
                      ("zone_locale_2", "e.zone_locale_2"),
                      ("zone_locale_3", "e.zone_locale_3")):
        v = filters.get(fkey)
        if v:
            where.append(f"{col} = %s")
            vals.append(v)
    flottant = filters.get("flottant")
    if flottant not in (None, ""):
        where.append("e.flottant = %s")
        vals.append(int(flottant))

    # Parité avec le filtre « déplacement provisoire » de la recherche : l'agent
    # qui a isolé sa vitrine à l'écran doit exporter la même liste.
    deplace = filters.get("deplace")
    if deplace in ("1", 1, True):
        where.append("e.localisation_temporaire IS NOT NULL AND e.localisation_temporaire <> '' "
                     "AND (e.localisation_temporaire_fin IS NULL "
                     "OR e.localisation_temporaire_fin >= CURDATE())")
    elif deplace in ("0", 0, False) and deplace != "":
        where.append("(e.localisation_temporaire IS NULL OR e.localisation_temporaire = '' "
                     "OR (e.localisation_temporaire_fin IS NOT NULL "
                     "AND e.localisation_temporaire_fin < CURDATE()))")

    cur.execute(f"""
        SELECT e.id, e.code_barres, e.cote, e.cote_type, e.type_doc, e.statut,
               e.localisation, e.localisation_temporaire, e.localisation_temporaire_fin,
               e.zone_locale_1, e.zone_locale_2, e.zone_locale_3,
               e.section, e.site_id, e.date_acquisition, e.prix, e.motif_pilon,
               e.pret_possible, e.reservable, e.notice_id,
               e.nb_prets_total, e.date_derniere_circulation, e.code_gestion, e.numero_inventaire,
               (SELECT CONCAT_WS(' ', uu.nom, uu.prenom) FROM prets pp JOIN usagers uu ON uu.id=pp.usager_id
                WHERE pp.exemplaire_id=e.id ORDER BY pp.date_pret DESC, pp.id DESC LIMIT 1) AS dernier_emprunteur,
               s.nom AS site_nom
        FROM exemplaires e
        LEFT JOIN sites s ON s.id = e.site_id
        WHERE {' AND '.join(where)}
        ORDER BY e.id
    """, vals)
    rows = cur.fetchall()

    if not rows:
        cur.close()
        return []

    # Charger titre/auteur des notices si demandé
    need_notice = "titre" in fields or "auteur" in fields
    notice_info: dict[int, dict] = {}
    if need_notice:
        nids = list({r["notice_id"] for r in rows if r.get("notice_id")})
        if nids:
            ph = ",".join(["%s"] * len(nids))
            cur.execute(f"""
                SELECT z.notice_id,
                       MAX(CASE WHEN z.code='200' AND sz.code='a' THEN sz.valeur END) AS titre,
                       MAX(CASE WHEN z.code='700' AND sz.code='a' THEN sz.valeur END) AS auteur
                FROM zones z
                JOIN sous_zones sz ON sz.zone_id = z.id
                WHERE z.notice_id IN ({ph})
                GROUP BY z.notice_id
            """, nids)
            for r2 in cur.fetchall():
                notice_info[r2["notice_id"]] = r2

    cur.close()

    results = []
    for r in rows:
        out: dict = {}
        ni = notice_info.get(r.get("notice_id", 0), {})
        for f in fields:
            if f == "titre":
                out[f] = ni.get("titre", "")
            elif f == "auteur":
                out[f] = ni.get("auteur", "")
            elif f == "site":
                out[f] = r.get("site_nom", "")
            elif f == "pret_possible":
                out[f] = "Oui" if r.get("pret_possible") else "Non"
            elif f == "reservable":
                out[f] = "Oui" if r.get("reservable") else "Non"
            elif f == "cote_type":
                # Le tableur part chez un acquéreur ou un prestataire de reliure :
                # « Classification de la NLM » se lit, « nlm » se devine.
                out[f] = exemplaire_cotation.libelle(r.get("cote_type"))
            elif f in r:
                out[f] = r[f]
            else:
                out[f] = ""
        results.append(out)
    return results


def _query_usagers(conn, fields: list[str], filters: dict, panier_id: int | None) -> list[dict]:
    cur = conn.cursor(dictionary=True)
    where, vals = ["1=1"], []

    if panier_id:
        item_ids = _panier_item_ids(conn, panier_id)
        if not item_ids:
            return []
        ph = ",".join(["%s"] * len(item_ids))
        where.append(f"u.id IN ({ph})")
        vals.extend(item_ids)

    search = filters.get("search", "").strip()
    if search:
        where.append("(u.nom LIKE %s OR u.prenom LIKE %s OR u.numero LIKE %s OR u.email LIKE %s)")
        like = f"%{search}%"
        vals += [like, like, like, like]

    actif = filters.get("actif")
    if actif is not None and actif != "":
        where.append("u.actif = %s")
        vals.append(int(actif))

    site_id = filters.get("site_id")
    if site_id:
        where.append("u.site_id = %s")
        vals.append(int(site_id))

    # Extraire des données personnelles reste borné aux lecteurs des bibliothèques de
    # l'agent, quelle que soit la visibilité des fiches à l'écran.
    if filters.get("_sites") is not None:
        filtre_perimetre, valeurs_perimetre = perimetre.clause_usagers(filters["_sites"])
        where.append(filtre_perimetre)
        vals.extend(valeurs_perimetre)

    type_usager = filters.get("type_usager")
    if type_usager:
        where.append("u.type_usager = %s")
        vals.append(type_usager)

    cur.execute(f"""
        SELECT u.id, u.numero, u.nom, u.prenom, u.email, u.telephone,
               u.adresse, u.ville, u.code_postal,
               u.date_inscription, u.date_expiration, u.actif,
               u.type_abonnement_id, ta.nom AS type_abonnement_nom
        FROM usagers u
        LEFT JOIN types_abonnement ta ON ta.id = u.type_abonnement_id
        WHERE {' AND '.join(where)}
        ORDER BY u.nom, u.prenom
    """, vals)
    rows = cur.fetchall()

    # Nb prêts en cours si demandé
    nb_prets_map: dict[int, int] = {}
    if "nb_prets_en_cours" in fields and rows:
        uids = [r["id"] for r in rows]
        ph = ",".join(["%s"] * len(uids))
        cur.execute(f"""
            SELECT usager_id, COUNT(*) AS cnt FROM prets
            WHERE usager_id IN ({ph}) AND statut = 'en_cours'
            GROUP BY usager_id
        """, uids)
        for r2 in cur.fetchall():
            nb_prets_map[r2["usager_id"]] = r2["cnt"]

    cur.close()

    results = []
    for r in rows:
        out: dict = {}
        for f in fields:
            if f == "type_abonnement":
                out[f] = r.get("type_abonnement_nom", "")
            elif f == "actif":
                out[f] = "Oui" if r.get("actif") else "Non"
            elif f == "nb_prets_en_cours":
                out[f] = nb_prets_map.get(r["id"], 0)
            elif f in r:
                out[f] = r[f]
            else:
                out[f] = ""
        results.append(out)
    return results


def _query_prets(conn, fields: list[str], filters: dict, panier_id: int | None) -> list[dict]:
    cur = conn.cursor(dictionary=True)
    where, vals = ["1=1"], []

    if panier_id:
        item_ids = _panier_item_ids(conn, panier_id)
        if not item_ids:
            return []
        ph = ",".join(["%s"] * len(item_ids))
        where.append(f"p.id IN ({ph})")
        vals.extend(item_ids)

    statut = filters.get("statut", "").strip()
    if statut:
        where.append("p.statut = %s")
        vals.append(statut)

    if filters.get("en_retard"):
        where.append("p.statut = 'en_cours' AND p.date_retour_prevue < CURDATE()")

    usager_id = filters.get("usager_id")
    if usager_id:
        where.append("p.usager_id = %s")
        vals.append(int(usager_id))

    site_id = filters.get("site_id")
    if site_id:
        where.append("p.site_pret_id = %s")
        vals.append(int(site_id))

    if filters.get("_sites") is not None:
        filtre_perimetre, valeurs_perimetre = perimetre.clause(filters["_sites"], "p.site_pret_id")
        where.append(filtre_perimetre)
        vals.extend(valeurs_perimetre)

    search = filters.get("search", "").strip()
    if search:
        where.append("(e.code_barres LIKE %s OR u.nom LIKE %s OR u.numero LIKE %s)")
        like = f"%{search}%"
        vals += [like, like, like]

    # Parité plages de dates avec /circulation/prets
    for fkey, col in (("date_pret_from", "p.date_pret >= %s"), ("date_pret_to", "p.date_pret <= %s"),
                      ("date_retour_from", "p.date_retour_effective >= %s"), ("date_retour_to", "p.date_retour_effective <= %s")):
        v = filters.get(fkey)
        if v:
            where.append(col)
            vals.append(v)

    cur.execute(f"""
        SELECT p.id, p.date_pret, p.date_retour_prevue, p.date_retour_effective, p.statut,
               p.nb_prolongations,
               u.numero AS usager_numero, CONCAT_WS(' ', u.nom, u.prenom) AS emprunteur,
               e.code_barres, e.cote,
               (SELECT MAX(CASE WHEN z.code='200' AND sz.code='a' THEN sz.valeur END)
                FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id WHERE z.notice_id=e.notice_id) AS titre,
               sp.nom AS site_pret, sr.nom AS site_retour,
               CASE WHEN p.statut='en_cours' AND p.date_retour_prevue < CURDATE()
                    THEN DATEDIFF(CURDATE(), p.date_retour_prevue) ELSE 0 END AS retard_jours
        FROM prets p
        LEFT JOIN usagers u ON u.id = p.usager_id
        LEFT JOIN exemplaires e ON e.id = p.exemplaire_id
        LEFT JOIN sites sp ON sp.id = p.site_pret_id
        LEFT JOIN sites sr ON sr.id = p.site_retour_id
        WHERE {' AND '.join(where)}
        ORDER BY p.date_pret DESC, p.id DESC
    """, vals)
    rows = cur.fetchall()
    cur.close()
    return [{f: r.get(f, "") for f in fields} for r in rows]


QUERY_MAP = {
    "notices": _query_notices,
    "exemplaires": _query_exemplaires,
    "usagers": _query_usagers,
    "prets": _query_prets,
}


# ── Génération CSV ───────────────────────────────────────────────────────────

def _build_csv(rows: list[dict], fields: list[str], field_defs: list[dict]) -> bytes:
    label_map = {f["key"]: f["label"] for f in field_defs}
    # Pour les zones ajoutées manuellement (zone_333 etc.) qui ne sont pas dans field_defs
    for f in fields:
        if f not in label_map and f.startswith("zone_"):
            label_map[f] = f"Zone {f.replace('zone_', '')}"
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=";", quoting=csv.QUOTE_ALL)
    # En-tête
    writer.writerow([label_map.get(f, f) for f in fields])
    for row in rows:
        writer.writerow([_fmt(row.get(f, "")) for f in fields])
    # BOM + contenu
    return b"\xef\xbb\xbf" + buf.getvalue().encode("utf-8")


# ── Génération tableur et XML ───────────────────────────────────────────────

def _libelles(fields: list[str], field_defs: list[dict]) -> list[str]:
    """Libellés affichés pour les colonnes demandées.

    Les zones UNIMARC ajoutées à la main par l'agent, du type « zone_330 », ne
    figurent dans aucune définition de champ : elles reçoivent ici un libellé
    lisible plutôt que leur clé technique.
    """
    label_map = {f["key"]: f["label"] for f in field_defs}
    return [label_map.get(f, f"Zone {f[5:]}" if f.startswith("zone_") else f) for f in fields]


def _build_xlsx(rows: list[dict], fields: list[str], field_defs: list[dict],
                entity_type: str = "Export") -> bytes:
    """Classeur d'une feuille. Les valeurs numériques restent des nombres.

    C'est la raison d'être de ce format à côté du CSV : le service peut faire
    une somme ou un tri sur le fichier reçu sans le retravailler colonne par
    colonne.
    """
    from services.formats_export import construire_xlsx
    return construire_xlsx(fields, rows, titres=_libelles(fields, field_defs),
                           nom_feuille=entity_type)


def _build_xml(rows: list[dict], fields: list[str], field_defs: list[dict],
               entity_type: str = "export") -> bytes:
    """Document XML destiné aux reprises et aux chaînes de traitement."""
    from services.formats_export import construire_xml
    singulier = {"notices": "notice", "exemplaires": "exemplaire",
                 "usagers": "usager", "prets": "pret"}.get(entity_type, "ligne")
    return construire_xml(fields, rows, racine=f"export_{entity_type}",
                          element=singulier, titres=_libelles(fields, field_defs),
                          meta={"genere_le": datetime.now().isoformat(timespec="seconds"),
                                "nb_lignes": len(rows)})


# ── Génération HTML imprimable (PDF) ────────────────────────────────────────

def _reponse_traitement_de_texte(conn, rows, fields, field_defs, nom, format_sortie):
    """Le tableau de l'export en Word ou en OpenDocument, à la mise en forme de la bibliographie."""
    from services import documents_gestion as doc
    cur = conn.cursor()
    modele = doc.lire_modele(cur, "bibliographie")
    cur.close()
    tableau = doc.Tableau(_libelles(fields, field_defs), [[_fmt(r.get(f, "")) for f in fields] for r in rows])
    return Response(content=doc.produire(format_sortie, f"Export {nom}", [tableau], modele),
                    media_type=doc.FORMATS[format_sortie],
                    headers={"Content-Disposition": f"attachment; filename=export_{nom}.{format_sortie}"})


def _build_html(rows: list[dict], fields: list[str], field_defs: list[dict], entity_type: str) -> str:
    label_map = {f["key"]: f["label"] for f in field_defs}
    for f in fields:
        if f not in label_map and f.startswith("zone_"):
            label_map[f] = f"Zone {f.replace('zone_', '')}"
    titles = {"notices": "Notices", "exemplaires": "Exemplaires", "usagers": "Usagers", "prets": "Prêts"}
    title = f"Export {titles.get(entity_type, entity_type)}"

    html = f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<title>{title}</title>
<style>
  @page {{ size: landscape; margin: 10mm; }}
  body {{ font-family: Inter, -apple-system, sans-serif; font-size: 11px; color: #1a1a1a; margin: 0; padding: 20px; }}
  h1 {{ font-size: 16px; font-weight: 700; margin-bottom: 4px; }}
  .meta {{ font-size: 10px; color: #888; margin-bottom: 16px; }}
  table {{ width: 100%; border-collapse: collapse; }}
  th {{ background: #f3f4f6; font-weight: 600; text-align: left; padding: 6px 8px; border: 1px solid #d1d5db; font-size: 10px; }}
  td {{ padding: 5px 8px; border: 1px solid #e5e7eb; font-size: 10px; vertical-align: top; }}
  tr:nth-child(even) {{ background: #f9fafb; }}
  @media print {{
    body {{ padding: 0; }}
    .no-print {{ display: none; }}
  }}
</style>
</head>
<body>
<h1>{title}</h1>
<p class="meta">{len(rows)} enregistrement{"s" if len(rows) != 1 else ""} — export du {datetime.now().strftime("%d/%m/%Y %H:%M")}</p>
<button class="no-print" onclick="window.print()" style="margin-bottom:12px;padding:6px 16px;background:#D2961F;color:white;border:none;border-radius:6px;cursor:pointer;font-size:12px;font-weight:600;">Imprimer / PDF</button>
<table>
<thead><tr>"""
    for f in fields:
        html += f"<th>{label_map.get(f, f)}</th>"
    html += "</tr></thead>\n<tbody>\n"
    for row in rows:
        html += "<tr>"
        for f in fields:
            html += f"<td>{_fmt(row.get(f, ''))}</td>"
        html += "</tr>\n"
    html += "</tbody></table>\n</body></html>"
    return html


# ── Unified export query ────────────────────────────────────────────────────

def _query_unified(conn, notice_fields: list[str], exemplaire_fields: list[str],
                   filters: dict, panier_id: int | None, notice_ids: list[int] | None = None) -> list[dict]:
    """
    Returns one row per exemplaire with notice data denormalized.
    If no exemplaire_fields requested, returns one row per notice.
    """
    cur = conn.cursor(dictionary=True)

    # 1. Get notices
    where, vals = ["n.statut != 'supprime'"], []

    if notice_ids:
        ph = ",".join(["%s"] * len(notice_ids))
        where.append(f"n.id IN ({ph})")
        vals.extend(notice_ids)

    if panier_id:
        item_ids = _panier_item_ids(conn, panier_id)
        if not item_ids:
            return []
        ph = ",".join(["%s"] * len(item_ids))
        where.append(f"n.id IN ({ph})")
        vals.extend(item_ids)

    search = filters.get("search", "").strip()
    if search:
        where.append("""EXISTS (
            SELECT 1 FROM zones z2 JOIN sous_zones sz2 ON sz2.zone_id = z2.id
            WHERE z2.notice_id = n.id AND sz2.valeur LIKE %s
        )""")
        vals.append(f"%{search}%")

    statut_filter = filters.get("statut", "").strip()
    if statut_filter:
        where.append("n.statut = %s")
        vals.append(statut_filter)

    type_doc_filter = filters.get("type_doc", "").strip()
    if type_doc_filter:
        where.append("n.type_doc = %s")
        vals.append(type_doc_filter)

    cur.execute(f"""
        SELECT n.id, n.type_doc, n.statut
        FROM notices n
        WHERE {' AND '.join(where)}
        ORDER BY n.id
    """, vals)
    notices_raw = cur.fetchall()

    if not notices_raw:
        cur.close()
        return []

    nids = [n["id"] for n in notices_raw]
    notice_map = {n["id"]: n for n in notices_raw}

    # 2. Load zones (for notice fields)
    need_zones = any(f.startswith("zone_") for f in notice_fields) or \
                 any(f in ("titre", "auteur", "editeur", "date_publication", "isbn", "cote") for f in notice_fields)
    zones_map: dict[int, list[dict]] = {nid: [] for nid in nids}

    if need_zones:
        ph = ",".join(["%s"] * len(nids))
        cur.execute(f"""
            SELECT z.notice_id, z.code, sz.code AS sz_code, sz.valeur
            FROM zones z
            LEFT JOIN sous_zones sz ON sz.zone_id = z.id
            WHERE z.notice_id IN ({ph})
            ORDER BY z.notice_id, z.position, sz.position
        """, nids)
        for r in cur.fetchall():
            zones_map[r["notice_id"]].append(r)

    # Nb exemplaires if requested
    nb_ex_map: dict[int, int] = {}
    if "nb_exemplaires" in notice_fields:
        ph = ",".join(["%s"] * len(nids))
        cur.execute(f"SELECT notice_id, COUNT(*) AS cnt FROM exemplaires WHERE notice_id IN ({ph}) GROUP BY notice_id", nids)
        for r in cur.fetchall():
            nb_ex_map[r["notice_id"]] = r["cnt"]

    # 3. Load exemplaires if exemplaire_fields requested
    exemplaires_map: dict[int, list[dict]] = {nid: [] for nid in nids}
    thesaurus_map: dict[int, str] = {}
    has_ex_fields = bool(exemplaire_fields)

    if has_ex_fields:
        ph = ",".join(["%s"] * len(nids))
        ex_where = [f"e.notice_id IN ({ph})"]
        ex_vals = list(nids)

        site_id_filter = filters.get("site_id")
        if site_id_filter:
            ex_where.append("e.site_id = %s")
            ex_vals.append(int(site_id_filter))

        cur.execute(f"""
            SELECT e.id, e.notice_id, e.code_barres, e.cote, e.cote_type, e.type_doc, e.statut,
                   e.localisation, e.localisation_temporaire, e.localisation_temporaire_fin,
                   e.zone_locale_1, e.zone_locale_2, e.zone_locale_3,
                   e.section, e.site_id, e.date_acquisition, e.prix, e.motif_pilon,
                   e.pret_possible, e.reservable, e.flottant, e.note,
                   s.nom AS site_nom
            FROM exemplaires e
            LEFT JOIN sites s ON s.id = e.site_id
            WHERE {' AND '.join(ex_where)}
            ORDER BY e.id
        """, ex_vals)
        for ex in cur.fetchall():
            exemplaires_map[ex["notice_id"]].append(ex)

        # Load thesaurus if requested
        if "ex_thesaurus" in exemplaire_fields:
            all_ex_ids = []
            for exs in exemplaires_map.values():
                all_ex_ids.extend([e["id"] for e in exs])
            if all_ex_ids:
                ph = ",".join(["%s"] * len(all_ex_ids))
                cur.execute(f"""
                    SELECT et.exemplaire_id, GROUP_CONCAT(tt.libelle SEPARATOR ' ; ') AS labels
                    FROM exemplaire_thesaurus et
                    JOIN thesaurus_termes tt ON tt.id = et.terme_id
                    WHERE et.exemplaire_id IN ({ph})
                    GROUP BY et.exemplaire_id
                """, all_ex_ids)
                for r in cur.fetchall():
                    thesaurus_map[r["exemplaire_id"]] = r["labels"] or ""

    cur.close()

    # 4. Build notice field extractor
    def _extract_notice_row(nid: int) -> dict:
        n = notice_map[nid]
        zbc: dict[str, list[dict]] = {}
        for zr in zones_map.get(nid, []):
            zbc.setdefault(zr["code"], []).append(zr)

        def _sz_val(zone_code: str, sz_code: str) -> str:
            for z in zbc.get(zone_code, []):
                if z.get("sz_code") == sz_code and z.get("valeur"):
                    return z["valeur"]
            return ""

        def _sz_all(zone_code: str) -> str:
            parts = []
            for z in zbc.get(zone_code, []):
                if z.get("valeur"):
                    parts.append(z["valeur"])
            return " ; ".join(parts)

        row: dict = {}
        for f in notice_fields:
            if f == "titre":
                row[f] = _sz_val("200", "a")
            elif f == "auteur":
                nom = _sz_val("700", "a")
                prenom = _sz_val("700", "b")
                row[f] = f"{nom}, {prenom}".strip(", ") if nom else ""
            elif f == "editeur":
                row[f] = _sz_val("210", "c")
            elif f == "date_publication":
                row[f] = _sz_val("210", "d")
            elif f == "isbn":
                row[f] = _sz_val("010", "a")
            elif f == "type_doc":
                row[f] = n.get("type_doc", "")
            elif f == "cote":
                row[f] = _sz_val("686", "a") or _sz_val("676", "a")
            elif f == "nb_exemplaires":
                row[f] = nb_ex_map.get(nid, 0)
            elif f.startswith("zone_"):
                zcode = f.replace("zone_", "")
                row[f] = _sz_all(zcode)
            else:
                row[f] = ""
        return row

    def _extract_exemplaire_row(ex: dict) -> dict:
        row: dict = {}
        for f in exemplaire_fields:
            if f == "ex_code_barres":
                row[f] = ex.get("code_barres", "")
            elif f == "ex_cote":
                row[f] = ex.get("cote", "")
            elif f == "ex_statut":
                row[f] = ex.get("statut", "")
            elif f == "ex_type_doc":
                row[f] = ex.get("type_doc", "")
            elif f == "ex_cote_type":
                row[f] = exemplaire_cotation.libelle(ex.get("cote_type"))
            elif f == "ex_localisation":
                row[f] = ex.get("localisation", "")
            elif f == "ex_localisation_temporaire":
                row[f] = ex.get("localisation_temporaire", "")
            elif f == "ex_localisation_temporaire_fin":
                row[f] = _fmt(ex.get("localisation_temporaire_fin"))
            elif f in ("ex_zone_locale_1", "ex_zone_locale_2", "ex_zone_locale_3"):
                row[f] = ex.get(f[3:], "")
            elif f == "ex_section":
                row[f] = ex.get("section", "")
            elif f == "ex_site":
                row[f] = ex.get("site_nom", "")
            elif f == "ex_flottant":
                row[f] = "Oui" if ex.get("flottant") else "Non"
            elif f == "ex_pret_possible":
                row[f] = "Oui" if ex.get("pret_possible") else "Non"
            elif f == "ex_reservable":
                row[f] = "Oui" if ex.get("reservable") else "Non"
            elif f == "ex_prix":
                row[f] = ex.get("prix", "")
            elif f == "ex_date_acquisition":
                row[f] = ex.get("date_acquisition", "")
            elif f == "ex_note":
                row[f] = ex.get("note", "")
            elif f == "ex_thesaurus":
                row[f] = thesaurus_map.get(ex["id"], "") if "ex_thesaurus" in exemplaire_fields else ""
            else:
                row[f] = ""
        return row

    # 5. Assemble rows
    results = []
    for nid in nids:
        notice_row = _extract_notice_row(nid)
        if has_ex_fields:
            exs = exemplaires_map.get(nid, [])
            if not exs:
                # Notice with no exemplaires: output one row with empty exemplaire fields
                ex_row = {f: "" for f in exemplaire_fields}
                results.append({**notice_row, **ex_row})
            else:
                for ex in exs:
                    ex_row = _extract_exemplaire_row(ex)
                    results.append({**notice_row, **ex_row})
        else:
            results.append(notice_row)

    return results


# ── Endpoints ────────────────────────────────────────────────────────────────

def _zones_locales_nommees(conn, prefixe: str, champs: list[dict]) -> list[dict]:
    """Renomme les colonnes de zones locales et retire celles que l'établissement n'emploie pas.

    Sortir une colonne « Zone locale 2 » n'apprend rien à qui reçoit le tableau ;
    sortir « Programme d'enseignement » se comprend sans notice explicative.
    """
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT numero, libelle, actif FROM exemplaire_zones_locales")
    zones = {r["numero"]: r for r in cur.fetchall()}
    cur.close()
    resultat = []
    for champ in champs:
        cle = champ["key"]
        if not cle.startswith(f"{prefixe}zone_locale_"):
            resultat.append(champ)
            continue
        numero = int(cle[-1])
        zone = zones.get(numero)
        if not zone or not zone["actif"]:
            continue
        resultat.append({**champ, "label": zone["libelle"] or champ["label"]})
    return resultat


@router.get("/unified-fields")
def get_unified_fields(conn=Depends(get_db), _=Depends(get_current_user)):
    """Returns available fields for the unified export."""
    return {
        "notice_fields": FIELDS_NOTICES,
        "exemplaire_fields": _zones_locales_nommees(conn, "ex_", FIELDS_EXEMPLAIRES_UNIFIED),
    }


@router.post("/download")
def unified_download(body: UnifiedExportRequest, conn=Depends(get_db), _=Depends(get_current_user)):
    """Unified export: notices + exemplaires denormalized, one line per exemplaire."""
    if not body.notice_fields and not body.exemplaire_fields:
        raise HTTPException(400, "Aucun champ selectionne")
    if body.format not in FORMATS_TABULAIRES:
        raise HTTPException(400, f"Format inconnu ({', '.join(FORMATS_TABULAIRES)})")

    rows = _query_unified(
        conn,
        notice_fields=body.notice_fields,
        exemplaire_fields=body.exemplaire_fields,
        filters=body.filters,
        panier_id=body.panier_id,
        notice_ids=body.notice_ids or None,
    )

    all_fields = body.notice_fields + body.exemplaire_fields
    all_field_defs = FIELDS_NOTICES + FIELDS_EXEMPLAIRES_UNIFIED

    if body.format in ("docx", "odt"):
        return _reponse_traitement_de_texte(conn, rows, all_fields, all_field_defs, "notices_exemplaires", body.format)
    if body.format == "csv":
        data = _build_csv(rows, all_fields, all_field_defs)
        return StreamingResponse(
            iter([data]),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": "attachment; filename=export_notices_exemplaires.csv"},
        )
    elif body.format == "xlsx":
        data = _build_xlsx(rows, all_fields, all_field_defs, "Notices et exemplaires")
        return StreamingResponse(
            iter([data]), media_type=TYPE_MIME_XLSX,
            headers={"Content-Disposition": "attachment; filename=export_notices_exemplaires.xlsx"},
        )
    elif body.format == "xml":
        data = _build_xml(rows, all_fields, all_field_defs, "notices_exemplaires")
        return StreamingResponse(
            iter([data]), media_type="application/xml; charset=utf-8",
            headers={"Content-Disposition": "attachment; filename=export_notices_exemplaires.xml"},
        )
    else:
        html = _build_html(rows, all_fields, all_field_defs, "notices + exemplaires")
        return Response(content=html, media_type="text/html; charset=utf-8")


@router.get("/fields/{entity_type}")
def get_fields(entity_type: str, conn=Depends(get_db), _=Depends(get_current_user)):
    if entity_type not in FIELDS_MAP:
        raise HTTPException(400, f"Type inconnu : {entity_type}. Valeurs possibles : notices, exemplaires, usagers")
    if entity_type == "exemplaires":
        return _zones_locales_nommees(conn, "", FIELDS_MAP[entity_type])
    return FIELDS_MAP[entity_type]


@router.post("/unimarc")
def export_unimarc(body: UnimarcExportRequest, conn=Depends(get_db), _=Depends(get_current_user)):
    from routers.notices import fetch_notice
    from importers.exporters import notices_to_unimarc_iso, charger_exemplaires_995

    notice_ids = list(body.notice_ids)

    # Si panier, charger les IDs
    if body.panier_id:
        notice_ids = _panier_item_ids(conn, body.panier_id)

    # Si recherche textuelle
    if body.search and body.search.strip() and not notice_ids:
        cur = conn.cursor()
        cur.execute("""
            SELECT DISTINCT z.notice_id
            FROM zones z
            JOIN sous_zones sz ON sz.zone_id = z.id
            JOIN notices n ON n.id = z.notice_id
            WHERE sz.valeur LIKE %s AND n.statut != 'supprime'
            LIMIT 5000
        """, (f"%{body.search.strip()}%",))
        notice_ids = [r[0] for r in cur.fetchall()]
        cur.close()

    if not notice_ids:
        raise HTTPException(400, "Aucune notice à exporter")

    notices_data = []
    for nid in notice_ids:
        try:
            notices_data.append(fetch_notice(conn, nid))
        except Exception:
            pass

    if not notices_data:
        raise HTTPException(400, "Aucune notice valide")

    charger_exemplaires_995(conn, notices_data)
    data = notices_to_unimarc_iso(notices_data)
    return Response(
        content=data,
        media_type="application/octet-stream",
        headers={"Content-Disposition": "attachment; filename=export_unimarc.mrc"},
    )


@router.post("/{entity_type}")
def do_export(entity_type: str, body: ExportRequest, conn=Depends(get_db), user=Depends(get_current_user)):
    if entity_type not in FIELDS_MAP:
        raise HTTPException(400, f"Type inconnu : {entity_type}")
    # Le filtre vient du compte, jamais de la demande : on écrase ce qu'elle aurait porté.
    body.filters = {k: v for k, v in (body.filters or {}).items() if k != "_sites"}
    body.filters["_sites"] = perimetre.sites_du_compte(conn, user)
    if not body.fields:
        raise HTTPException(400, "Aucun champ sélectionné")
    if body.format not in FORMATS_TABULAIRES:
        raise HTTPException(400, f"Format inconnu ({', '.join(FORMATS_TABULAIRES)})")

    query_fn = QUERY_MAP[entity_type]
    if entity_type == "notices" and body.notice_ids:
        rows = query_fn(conn, body.fields, body.filters, body.panier_id, notice_ids=body.notice_ids)
    else:
        rows = query_fn(conn, body.fields, body.filters, body.panier_id)

    # Chaque export laisse son rapport : qui, quoi, combien de lignes.
    _cur = conn.cursor()
    _cur.execute("INSERT INTO echanges_rapports (sens, objet, fichier, agent_login, nb_lignes, nb_reussies, nb_refus, detail) "
                 "VALUES ('export',%s,%s,%s,%s,%s,0,'[]')",
                 (entity_type, body.format, user.get("login", ""), len(rows), len(rows)))
    conn.commit()
    _cur.close()

    # L'en-tête du tableau porte le nom que l'établissement a donné à ses zones
    # locales, comme le choix des colonnes le lui a proposé.
    definitions = FIELDS_MAP[entity_type]
    if entity_type == "exemplaires":
        definitions = _zones_locales_nommees(conn, "", definitions)

    if body.format in ("docx", "odt"):
        return _reponse_traitement_de_texte(conn, rows, body.fields, definitions, entity_type, body.format)
    if body.format == "csv":
        data = _build_csv(rows, body.fields, definitions)
        filename = f"export_{entity_type}.csv"
        return StreamingResponse(
            iter([data]),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f"attachment; filename={filename}"},
        )
    elif body.format == "xlsx":
        data = _build_xlsx(rows, body.fields, definitions, entity_type.capitalize())
        return StreamingResponse(
            iter([data]), media_type=TYPE_MIME_XLSX,
            headers={"Content-Disposition": f"attachment; filename=export_{entity_type}.xlsx"},
        )
    elif body.format == "xml":
        data = _build_xml(rows, body.fields, definitions, entity_type)
        return StreamingResponse(
            iter([data]), media_type="application/xml; charset=utf-8",
            headers={"Content-Disposition": f"attachment; filename=export_{entity_type}.xml"},
        )
    else:
        html = _build_html(rows, body.fields, definitions, entity_type)
        return Response(content=html, media_type="text/html; charset=utf-8")


@router.get("/paniers")
def list_paniers_for_export(conn=Depends(get_db), user=Depends(get_current_user)):
    """Liste les paniers de l'utilisateur pour le sélecteur d'export."""
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT p.id, p.nom, p.type_entite, COUNT(pi.id) AS nb_items
        FROM paniers p
        LEFT JOIN panier_items pi ON pi.panier_id = p.id
        WHERE p.user_id = %s
        GROUP BY p.id ORDER BY p.nom
    """, (int(user["sub"]),))
    rows = cur.fetchall()
    cur.close()
    return rows


@router.get("/sites")
def list_sites_for_export(conn=Depends(get_db), _=Depends(get_current_user)):
    """Liste les sites pour le filtre d'export."""
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, nom FROM sites ORDER BY nom")
    rows = cur.fetchall()
    cur.close()
    return rows


# ── Export vers un gestionnaire de références bibliographiques ────────────────

@router.get("/notice/{notice_id}/citation")
def exporter_citation(notice_id: int, forme: str = Query("ris", pattern="^(ris|bibtex)$"),
                      conn=Depends(get_db)):
    """Référence d'une notice, au format des gestionnaires de références.

    Cette adresse est ouverte au lecteur depuis le catalogue public : verser une
    référence dans son gestionnaire ne suppose ni compte, ni authentification.
    """
    from routers.notices import fetch_notice
    from services import citations

    notice = fetch_notice(conn, notice_id)
    if not notice:
        raise HTTPException(404, "Notice introuvable.")

    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='url_publique'")
    ligne = cur.fetchone()
    cur.close()
    base = (ligne[0] if ligne and ligne[0] else "").rstrip("/")

    if forme == "bibtex":
        contenu = citations.notice_vers_bibtex(notice, base_url=base)
        media, extension = "application/x-bibtex", "bib"
    else:
        contenu = citations.notice_vers_ris(notice, base_url=base)
        media, extension = "application/x-research-info-systems", "ris"
    return Response(content=contenu, media_type=f"{media}; charset=utf-8",
                    headers={"Content-Disposition":
                             f'attachment; filename="notice-{notice_id}.{extension}"'})
