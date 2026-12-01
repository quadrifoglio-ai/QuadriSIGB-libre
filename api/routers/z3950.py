"""
Router Z39.50 / SRU — gestion sources + dérivation de notices.
"""
from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from pydantic import BaseModel
import re
from typing import Optional, List
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from db import get_db
from auth import get_current_user, require_admin_general, require_module_admin
import catalog_client
from services import sudoc
from services.esr_sudoc import zones_protegees_configurees

# ── Zones d'autorité → type_autorite ─────────────────────────────────────────
ZONE_TO_AUT_TYPE = {
    "600": "NP", "601": "NCA", "602": "NF", "604": "NP",
    "605": "TU", "606": "VM", "607": "NG", "608": "SF",
    "700": "NP", "701": "NP", "702": "NP",
    "710": "NCA", "711": "NCA", "712": "NCA",
}

def _build_forme_retenue(zone_code: str, sous_zones: list) -> str:
    """Construit la forme retenue depuis les sous-zones d'une zone biblio."""
    sz = {s["code"]: s["valeur"] for s in sous_zones}
    code = zone_code[:3]
    if code in ("700", "701", "702", "600"):
        parts = [sz.get("a","")]
        if sz.get("b"): parts[0] += ", " + sz["b"]
        if sz.get("f"): parts.append(f"({sz['f']})")
        return " ".join(p for p in parts if p)
    if code in ("710", "711", "712", "601"):
        result = sz.get("a","")
        if sz.get("b"): result += ". " + sz["b"]
        return result
    if code == "606":  # vedette-matière
        parts = [sz.get("a","")]
        for sub in ("x", "y", "z"):
            if sz.get(sub): parts.append(sz[sub])
        return " -- ".join(p for p in parts if p)
    if code == "607":  # géographique
        return sz.get("a","")
    return sz.get("a","") or ""

def _create_or_get_autorite(cur, zone: dict) -> int | None:
    """Cherche ou crée une autorité depuis une zone biblio dérivée. Retourne l'id."""
    sz = {s["code"]: s["valeur"] for s in zone.get("sous_zones",[])}
    bnf_raw = sz.get("3","").strip()
    if not bnf_raw:
        return None
    bnf_id = f"FRBNF{bnf_raw}" if not bnf_raw.startswith("FRBNF") else bnf_raw
    # Dédoublonnage sur bnf_id
    cur.execute("SELECT id FROM autorites WHERE bnf_id=%s", (bnf_id,))
    row = cur.fetchone()
    if row:
        return row[0] if isinstance(row, tuple) else row["id"]
    # Créer
    type_aut = ZONE_TO_AUT_TYPE.get(zone["code"][:3], "NP")
    forme = _build_forme_retenue(zone["code"], zone.get("sous_zones",[]))
    if not forme:
        return None
    isni = sz.get("o","").replace("ISNI","").strip() or None
    cur.execute(
        "INSERT INTO autorites (type_autorite, statut, forme_retenue, bnf_id, isni, source_agence) "
        "VALUES (%s,'validee',%s,%s,%s,'BNF')",
        (type_aut, forme, bnf_id, isni)
    )
    aut_id = cur.lastrowid

    # Sauvegarder les sous-zones comme zones UNIMARC Autorités
    # Mapping zone biblio → zone autorité
    AUT_ZONE_CODE = {
        "NP": "200", "NCA": "210", "NF": "220", "TU": "230",
        "VM": "250", "NG": "215", "NT": "240", "SF": "260",
    }
    aut_zone_code = AUT_ZONE_CODE.get(type_aut, "200")
    # Sous-zones utiles : exclure les identifiants ($$3=bnf, $$o=isni, $$4=relation)
    EXCLUDED_SZ = {"3", "o", "4", "5"}
    useful_sz = [
        s for s in zone.get("sous_zones", [])
        if s.get("code") not in EXCLUDED_SZ and s.get("valeur", "").strip()
    ]
    if useful_sz:
        cur.execute(
            "INSERT INTO autorite_zones (autorite_id, code, ind1, ind2, position) VALUES (%s,%s,' ',' ',0)",
            (aut_id, aut_zone_code)
        )
        zone_id = cur.lastrowid
        for pos, sz_item in enumerate(useful_sz):
            cur.execute(
                "INSERT INTO autorite_sous_zones (zone_id, code, valeur, position) VALUES (%s,%s,%s,%s)",
                (zone_id, sz_item["code"], sz_item["valeur"].strip(), pos)
            )

    return aut_id


router = APIRouter(prefix="/api/catalog", tags=["catalog"])
admin_router = APIRouter(prefix="/api/admin/catalog-sources", tags=["admin-catalog"])

# ── Schémas ───────────────────────────────────────────────────────────────────

class CatalogSourceIn(BaseModel):
    nom: str
    protocole: str = "sru"
    host: str
    port: int = 210
    database_name: str = "TOUT"
    username: Optional[str] = None
    password: Optional[str] = None
    record_syntax: str = "UNIMARC"
    charset: str = "UTF-8"
    sru_version: str = "1.1"
    sru_schema: str = "unimarcxchange"
    cql_isbn: str = "bib.isbn"
    cql_issn: str = "bib.issn"
    cql_titre: str = "bib.title"
    cql_auteur: str = "bib.author"
    actif: bool = True
    federe_public: bool = False
    zones_ecartees: Optional[str] = None
    position: int = 0

COLS = ["id","nom","protocole","host","port","database_name","username",
        "record_syntax","charset","sru_version","sru_schema",
        "cql_isbn","cql_issn","cql_titre","cql_auteur","actif","federe_public","position","zones_ecartees"]

def _row(row) -> dict:
    d = dict(zip(COLS, row))
    d["actif"] = bool(d["actif"])
    d["federe_public"] = bool(d.get("federe_public"))
    return d

# ── Endpoints publics (catalogueurs) ─────────────────────────────────────────

@router.get("/sources")
def list_sources(conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute(f"SELECT {','.join(COLS)} FROM catalog_sources WHERE actif=1 ORDER BY position, nom")
    rows = [_row(r) for r in cur.fetchall()]
    cur.close()
    return rows


@router.post("/search")
def search(
    source_id: int,
    query_type: str = Query(description="isbn|issn|titre|auteur|titre_auteur|ppn"),
    q: str = Query(description="Valeur(s) à rechercher. Pour titre_auteur : titre|auteur"),
    max_records: int = Query(default=20, le=50),
    conn=Depends(get_db),
    _=Depends(get_current_user),
):
    cur = conn.cursor()
    cur.execute(
        f"SELECT {','.join(COLS)} FROM catalog_sources WHERE id=%s",
        (source_id,)
    )
    row = cur.fetchone()
    cur.close()
    if not row:
        raise HTTPException(404, "Source introuvable")
    source = _row(row)

    try:
        results = catalog_client.search_catalog(source, query_type, q, max_records)
    except RuntimeError as e:
        raise HTTPException(502, str(e))
    except Exception as e:
        raise HTTPException(502, f"Erreur de communication avec {source['nom']}: {e}")

    return {
        "source": source["nom"],
        "query_type": query_type,
        "q": q,
        "total": len(results),
        "records": results,
    }


def _zones_locales(conn, notice_id: int) -> list:
    """Rend les zones d'une notice sous la forme qu'attend la fusion protectrice."""
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, code, ind1, ind2, position FROM zones WHERE notice_id=%s "
                "ORDER BY position, id", (notice_id,))
    zones = cur.fetchall()
    for z in zones:
        cur.execute("SELECT code, valeur FROM sous_zones WHERE zone_id=%s "
                    "ORDER BY position, id", (z["id"],))
        z["sous_zones"] = cur.fetchall()
    cur.close()
    return zones


@router.post("/derive")
def derive_into_notice(
    source_id: int,
    query_type: str,
    q: str,
    record_index: int = Query(default=0, description="Indice du record à dériver (0-based)"),
    notice_id: Optional[int] = Query(default=None, description="Notice existante à mettre à jour (None = créer)"),
    conn=Depends(get_db),
    user=Depends(get_current_user),
):
    """
    Dérive un record depuis une source externe et l'importe dans une notice.
    - Si notice_id est fourni : remplace les zones de cette notice
    - Sinon : crée une nouvelle notice et retourne son id
    """
    # Récupérer la source
    cur = conn.cursor()
    cur.execute(f"SELECT {','.join(COLS)} FROM catalog_sources WHERE id=%s", (source_id,))
    row = cur.fetchone()
    if not row:
        raise HTTPException(404, "Source introuvable")
    source = _row(row)

    # Chercher le record
    try:
        results = catalog_client.search_catalog(source, query_type, q, record_index + 1)
    except RuntimeError as e:
        raise HTTPException(502, str(e))

    if not results or record_index >= len(results):
        raise HTTPException(404, "Record introuvable dans la source distante")

    record = results[record_index]
    zones = filtrer_zones(record["zones"], source.get("zones_ecartees") if isinstance(source, dict) else None)

    # Déterminer le type_doc
    type_doc = "monographie"
    for z in zones:
        if z["code"] == "011":  # ISSN → périodique
            type_doc = "periodique"
            break

    # ── Dédoublonnage par ISBN si création ────────────────────────────────
    if not notice_id:
        isbn_dedup = None
        for z in zones:
            if z["code"] == "010":
                for sz in z.get("sous_zones", []):
                    if sz["code"] == "a" and sz.get("valeur", "").strip():
                        isbn_dedup = sz["valeur"].strip().replace("-", "").replace(" ", "")
                        break
                if isbn_dedup:
                    break
        if isbn_dedup:
            cur.execute("""
                SELECT n.id FROM notices n
                JOIN zones z ON z.notice_id = n.id AND z.code = '010'
                JOIN sous_zones sz ON sz.zone_id = z.id AND sz.code = 'a'
                WHERE REPLACE(REPLACE(TRIM(sz.valeur), '-', ''), ' ', '') = %s
                AND n.statut != 'supprime' LIMIT 1
            """, (isbn_dedup,))
            dup = cur.fetchone()
            if dup:
                notice_id = dup[0]  # Basculer en mode mise à jour

    conservees, ecartees = [], []
    if notice_id:
        # Mettre à jour la notice existante, en préservant les zones que
        # l'établissement a déclarées locales. Une dérivation sur une notice qui
        # existe déjà suit la même règle que le circuit nocturne et que l'import
        # de fichiers : ce qui est protégé ne se remplace pas par ce qui vient du
        # réseau, et une zone protégée absente en local ne se fabrique pas.
        # Une dérivation ne rétablit pas une notice écartée du catalogue : la
        # remplir de nouveau la remettrait dans la recherche sans que personne
        # l'ait rétablie. Le dédoublonnage par ISBN suit déjà cette règle.
        cur.execute("SELECT id FROM notices WHERE id=%s AND statut != 'supprime'", (notice_id,))
        if not cur.fetchone():
            cur.close()
            raise HTTPException(404, "Notice locale introuvable")
        locales = _zones_locales(conn, notice_id)
        fusion = sudoc.fusionner(locales, zones, zones_protegees_configurees())
        zones = fusion["zones"]
        conservees, ecartees = fusion["conservees"], fusion["ecartees"]
        cur.execute("DELETE FROM zones WHERE notice_id=%s", (notice_id,))
        cur.execute("UPDATE notices SET updated_at=NOW() WHERE id=%s", (notice_id,))
    else:
        # Créer une nouvelle notice
        cur.execute(
            "INSERT INTO notices (type_doc, statut) VALUES (%s, 'en_cours')",
            (type_doc,)
        )
        notice_id = cur.lastrowid

    # Insérer les zones + créer les autorités liées
    for i, zone in enumerate(zones):
        cur.execute(
            "INSERT INTO zones (notice_id,code,ind1,ind2,position) VALUES (%s,%s,%s,%s,%s)",
            (notice_id, zone["code"], zone.get("ind1"," "), zone.get("ind2"," "), i)
        )
        zone_id = cur.lastrowid
        for j, sz in enumerate(zone.get("sous_zones", [])):
            if sz.get("valeur","").strip():
                cur.execute(
                    "INSERT INTO sous_zones (zone_id,code,valeur,position) VALUES (%s,%s,%s,%s)",
                    (zone_id, sz["code"], sz["valeur"].strip(), j)
                )
        # Lier à une autorité si zone d'accès avec $3
        if zone["code"][:3] in ZONE_TO_AUT_TYPE:
            try:
                aut_id = _create_or_get_autorite(cur, zone)
                if aut_id:
                    cur.execute(
                        "INSERT IGNORE INTO zone_autorite_links (zone_id, autorite_id) VALUES (%s,%s)",
                        (zone_id, aut_id)
                    )
            except Exception:
                pass

    conn.commit()

    # Déclencher la réindexation de cette notice dans Meilisearch.
    # Le contrôle passe avant l'indexation : la notice relue porte la condition
    # qui la garde dans le catalogue. Indexer d'abord et contrôler ensuite
    # laissait un document fantôme, que la recherche continuait de rendre pour
    # une notice écartée du catalogue.
    try:
        import search_sync
        cur2 = conn.cursor()
        cur2.execute("SELECT id,type_doc,statut FROM notices WHERE id=%s AND statut != 'supprime'",
                     (notice_id,))
        n = cur2.fetchone()
        if n:
            cur2.execute("SELECT id,code,ind1,ind2,position FROM zones WHERE notice_id=%s ORDER BY position", (notice_id,))
            z_rows = cur2.fetchall()
            notice_full = {"id": n[0], "type_doc": n[1], "statut": n[2], "zones": []}
            for zr in z_rows:
                zd = {"id": zr[0], "code": zr[1], "ind1": zr[2], "ind2": zr[3], "position": zr[4], "sous_zones": []}
                cur2.execute("SELECT code,valeur FROM sous_zones WHERE zone_id=%s ORDER BY position", (zr[0],))
                zd["sous_zones"] = [{"code": r[0], "valeur": r[1] or ""} for r in cur2.fetchall()]
                notice_full["zones"].append(zd)
            cur2.execute("SELECT zone_code,sous_zone_code,facet_key,actif FROM search_facets ORDER BY position")
            facets_cfg = [{"zone_code": r[0], "sous_zone_code": r[1], "facet_key": r[2], "actif": r[3]} for r in cur2.fetchall()]
            search_sync.index_notice(notice_full, facets_cfg)
        cur2.close()
    except Exception:
        pass

    cur.close()

    return {
        "notice_id": notice_id,
        "zones_locales_conservees": conservees,
        "zones_reseau_ecartees": ecartees,
        "type_doc": type_doc,
        "preview": record["preview"],
        "zones_count": len(zones),
    }


# ── Réservoirs standardisés prêts à l'emploi (BnF, SUDOC, CCFr) ──────

CATALOG_PRESETS = [
    {
        "cle": "bnf", "nom": "BnF (catalogue général)", "protocole": "sru",
        "host": "https://catalogue.bnf.fr/api/SRU", "port": 0, "database_name": "",
        "record_syntax": "UNIMARC", "charset": "UTF-8",
        "sru_version": "1.2", "sru_schema": "unimarcxchange",
        "cql_isbn": "bib.isbn", "cql_issn": "bib.issn",
        "cql_titre": "bib.title", "cql_auteur": "bib.author",
        "note": "Opérationnel sans inscription (accès SRU public).",
    },
    {
        "cle": "sudoc", "nom": "SUDOC (Abes)", "protocole": "sru",
        "host": "https://www.sudoc.abes.fr/cbs/sru/", "port": 0, "database_name": "",
        "record_syntax": "UNIMARC", "charset": "UTF-8",
        "sru_version": "1.1", "sru_schema": "unimarc",
        "cql_isbn": "isb", "cql_issn": "isn", "cql_titre": "mti", "cql_auteur": "aut",
        "note": "Accès SRU Abes ; indices CQL à ajuster selon la configuration retenue.",
    },
    {
        "cle": "ccfr", "nom": "CCFr — Catalogue collectif de France", "protocole": "z3950",
        "host": "z3950.ccfr.bnf.fr", "port": 2200, "database_name": "TOUT",
        "record_syntax": "UNIMARC", "charset": "UTF-8",
        "sru_version": "1.1", "sru_schema": "unimarc",
        "cql_isbn": "bib.isbn", "cql_issn": "bib.issn",
        "cql_titre": "bib.title", "cql_auteur": "bib.author",
        "note": "Accès Z39.50 standardisé. Hôte, port et identifiants à confirmer "
                "lors du raccordement (inscription CCFr) ; dépendance protocolaire Z39.50 "
                "activée à la mise en œuvre.",
    },
]


@admin_router.get("/presets", summary="Réservoirs standardisés prêts à l'emploi",
                  description="Presets de sources externes standardisées (BnF SRU, SUDOC, CCFr) "
                              "à ajouter en un clic, puis à ajuster.")
def admin_presets(_=Depends(require_module_admin("catalogage"))):
    return CATALOG_PRESETS


def _zones_ecartees(valeur: Optional[str]) -> Optional[str]:
    """Liste réglée à l'écran : codes de zone à trois signes, « x » valant tout chiffre (9xx)."""
    codes = [c.strip().lower() for c in (valeur or "").replace(";", ",").split(",") if c.strip()]
    for code in codes:
        if not re.fullmatch(r"[0-9x]{3}", code):
            raise HTTPException(400, f"Zone à écarter invalide : {code}. Exemples : 610, 9xx")
    return ",".join(codes) or None


def filtrer_zones(zones: list, ecartees: Optional[str]) -> list:
    """Retire d'une notice reçue les zones que l'établissement n'importe pas de cette source."""
    motifs = [re.compile("^" + c.replace("x", "[0-9]") + "$") for c in (ecartees or "").split(",") if c]
    return [z for z in zones if not any(m.match(str(z.get("code", ""))) for m in motifs)]


# ── Admin CRUD sources ────────────────────────────────────────────────────────

@admin_router.get("")
def admin_list_sources(conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute(f"SELECT {','.join(COLS)} FROM catalog_sources ORDER BY position, nom")
    rows = [_row(r) for r in cur.fetchall()]
    cur.close()
    return rows

@admin_router.post("")
def admin_create_source(data: CatalogSourceIn, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor()
    cur.execute("""INSERT INTO catalog_sources
        (nom,protocole,host,port,database_name,username,password,
         record_syntax,charset,sru_version,sru_schema,
         cql_isbn,cql_issn,cql_titre,cql_auteur,actif,federe_public,position,zones_ecartees)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (data.nom,data.protocole,data.host,data.port,data.database_name,
         data.username,data.password,data.record_syntax,data.charset,
         data.sru_version,data.sru_schema,data.cql_isbn,data.cql_issn,
         data.cql_titre,data.cql_auteur,int(data.actif),int(data.federe_public),data.position,_zones_ecartees(data.zones_ecartees)))
    conn.commit()
    new_id = cur.lastrowid
    cur.close()
    return {"id": new_id, "ok": True}

@admin_router.put("/{source_id}")
def admin_update_source(source_id: int, data: CatalogSourceIn, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor()
    cur.execute("""UPDATE catalog_sources SET
        nom=%s,protocole=%s,host=%s,port=%s,database_name=%s,username=%s,password=COALESCE(NULLIF(%s,''),password),
        record_syntax=%s,charset=%s,sru_version=%s,sru_schema=%s,
        cql_isbn=%s,cql_issn=%s,cql_titre=%s,cql_auteur=%s,actif=%s,federe_public=%s,position=%s,zones_ecartees=%s
        WHERE id=%s""",
        (data.nom,data.protocole,data.host,data.port,data.database_name,
         data.username,data.password,data.record_syntax,data.charset,
         data.sru_version,data.sru_schema,data.cql_isbn,data.cql_issn,
         data.cql_titre,data.cql_auteur,int(data.actif),int(data.federe_public),data.position,_zones_ecartees(data.zones_ecartees),source_id))
    conn.commit()
    cur.close()
    return {"ok": True}

@admin_router.delete("/{source_id}")
def admin_delete_source(source_id: int, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor()
    cur.execute("DELETE FROM catalog_sources WHERE id=%s", (source_id,))
    conn.commit()
    cur.close()
    return {"ok": True}

@admin_router.patch("/{source_id}/toggle")
def admin_toggle_source(source_id: int, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor()
    cur.execute("UPDATE catalog_sources SET actif=1-actif WHERE id=%s", (source_id,))
    conn.commit()
    cur.close()
    return {"ok": True}


# ── Recherche fédérée publique (portail) ──────────────────────────────────────
# Interroge en parallèle les sources externes marquées "federe_public" et renvoie
# des résultats d'affichage (lecture seule, pas de dérivation). Gated par le
# paramètre recherche_federee_active. Cache 60 min, timeout global ~18 s.
public_router = APIRouter(prefix="/api/public", tags=["public"])

_FED_COLS = ["id", "nom", "protocole", "host", "port", "database_name", "username",
             "password", "record_syntax", "charset", "sru_version", "sru_schema",
             "cql_isbn", "cql_issn", "cql_titre", "cql_auteur"]


def _fed_active(cur) -> bool:
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='recherche_federee_active'")
    r = cur.fetchone()
    return bool(r and str(r[0]) == "1")


@public_router.get("/recherche-federee")
def recherche_federee(
    q: str = Query(..., description="Termes recherchés"),
    type: str = Query("titre", description="titre|auteur|isbn"),
    max: int = Query(5, le=10),
    conn=Depends(get_db),
):
    q = (q or "").strip()
    cur = conn.cursor()
    if not _fed_active(cur):
        cur.close()
        return {"actif": False, "resultats": [], "sources": []}
    if len(q) < 2:
        cur.close()
        return {"actif": True, "resultats": [], "sources": []}

    cle = f"{type}|{max}|{q.lower()}"
    cur.execute("SELECT resultats FROM federation_cache WHERE cle=%s "
                "AND TIMESTAMPDIFF(MINUTE, created_at, NOW()) < 60", (cle,))
    cached = cur.fetchone()
    if cached:
        cur.close()
        return json.loads(cached[0])

    cur.execute(f"SELECT {','.join(_FED_COLS)} FROM catalog_sources "
                f"WHERE federe_public=1 AND actif=1 ORDER BY position, nom")
    sources = [dict(zip(_FED_COLS, r)) for r in cur.fetchall()]
    cur.close()
    if not sources:
        return {"actif": True, "resultats": [], "sources": []}

    def _q(src):
        try:
            res = catalog_client.search_catalog(src, type, q, max)
            out = []
            for r in res[:max]:
                pv = r.get("preview") or {}
                out.append({"source": src["nom"], "titre": pv.get("titre", ""),
                            "auteur": pv.get("auteur", ""), "date": pv.get("date", ""),
                            "editeur": pv.get("editeur", ""), "isbn": pv.get("isbn", "")})
            return src["nom"], out, None
        except Exception as e:
            return src["nom"], [], str(e)[:120]

    resultats, ok_sources, partiel = [], [], False
    with ThreadPoolExecutor(max_workers=min(4, len(sources))) as ex:
        futs = [ex.submit(_q, s) for s in sources]
        try:
            for f in as_completed(futs, timeout=18):
                nom, out, err = f.result()
                if err:
                    partiel = True
                else:
                    ok_sources.append(nom)
                    resultats.extend(out)
        except Exception:
            partiel = True  # délai global dépassé : on renvoie ce qu'on a

    payload = {"actif": True, "resultats": resultats, "sources": ok_sources, "partiel": partiel}
    if resultats:
        try:
            c2 = conn.cursor()
            c2.execute("REPLACE INTO federation_cache (cle, resultats) VALUES (%s, %s)",
                       (cle, json.dumps(payload)))
            conn.commit()
            c2.close()
        except Exception:
            pass
    return payload
