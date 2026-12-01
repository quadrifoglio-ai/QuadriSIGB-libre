"""
Autorités UNIMARC — CRUD complet + autocomplete + fusion.
Couvre les blocs 0-8 du format UNIMARC Autorités (IFLA).
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from typing import Optional, List, Any
from datetime import datetime
from db import get_db
from auth import get_current_user
from services import file_reindexation
from services import historique_catalogage as hist


def _agent(user) -> Optional[int]:
    """Identifiant numérique de l'agent, quand le jeton en porte un."""
    if not isinstance(user, dict):
        return None
    try:
        return int(user.get("sub") or user.get("id"))
    except (TypeError, ValueError):
        return None

router = APIRouter(prefix="/api/autorites", tags=["autorites"])


@router.post("/backfill", summary="(Re)génère les autorités personnes/collectivités/géographiques",
             description="Crée les autorités à partir des zones 6XX/7XX des notices (dédoublonnage "
                         "par identifiant BnF puis par forme) et les lie via zone_autorite_links. "
                         "À relancer après une reprise ou un import massif.")
def backfill_autorites(conn=Depends(get_db)):
    from services import autorites_backfill
    return autorites_backfill.backfill(conn)


@router.post("/aspirer-idref", summary="Aspire les notices d'autorité IdRef (forme retenue + variantes + ARK BnF/ISNI)",
             description="Pour les autorités identifiées (PPN issu du $3), récupère la notice IdRef "
                         "et enrichit forme retenue, renvois (variantes), ARK BnF et ISNI. Plafonné "
                         "par 'limit' (la reprise complète se lance en tâche de fond).")
def aspirer_idref(limit: int = 200, conn=Depends(get_db)):
    from services import idref_aspirate
    return idref_aspirate.aspirate(conn, limit=limit)


# ── Schémas Pydantic ──────────────────────────────────────────────────────────

class SousZoneIn(BaseModel):
    code: str
    valeur: str = ""
    position: int = 0

class ZoneIn(BaseModel):
    code: str
    ind1: str = " "
    ind2: str = " "
    position: int = 0
    sous_zones: List[SousZoneIn] = []

class AutoriteIn(BaseModel):
    type_autorite: str   # NP/NCA/NG/NF/TU/NT/VM/SF/SC
    statut: str = "validee"
    idref: Optional[str] = None
    isni: Optional[str] = None
    bnf_id: Optional[str] = None
    source_agence: str = "QUADRI"
    zones: List[ZoneIn] = []


# ── Calcul de la forme retenue ────────────────────────────────────────────────

def _sz_val(zones_data: list, zone_code: str, sz_code: str) -> str:
    """Retourne la première valeur de zone_code$sz_code."""
    for z in zones_data:
        if z["code"] == zone_code:
            for sz in z.get("sous_zones", []):
                if sz["code"] == sz_code and sz.get("valeur"):
                    return sz["valeur"].strip()
    return ""

def _sz_all(zones_data: list, zone_code: str, sz_code: str) -> list:
    """Retourne toutes les valeurs de zone_code$sz_code."""
    vals = []
    for z in zones_data:
        if z["code"] == zone_code:
            for sz in z.get("sous_zones", []):
                if sz["code"] == sz_code and sz.get("valeur"):
                    vals.append(sz["valeur"].strip())
    return vals

def calc_forme_retenue(type_autorite: str, zones_data: list) -> str:
    """Calcule la forme retenue selon le type et les zones."""
    t = type_autorite

    if t == "NP":
        # 200$a (nom) , 200$b (prénom) , 200$c (titre) — 200$f (dates)
        a = _sz_val(zones_data, "200", "a")
        b = _sz_val(zones_data, "200", "b")
        c = _sz_val(zones_data, "200", "c")
        f = _sz_val(zones_data, "200", "f")
        forme = a
        if b:
            forme = f"{a}, {b}" if a else b
        if c:
            forme += f" ({c})"
        if f:
            forme += f" ({f})"
        return forme.strip(" ,")

    elif t == "NCA":
        # 210$a . 210$b (subdivision) — 210$c (lieu) — 210$d (date)
        a = _sz_val(zones_data, "210", "a")
        b = _sz_val(zones_data, "210", "b")
        c = _sz_val(zones_data, "210", "c")
        d = _sz_val(zones_data, "210", "d")
        forme = a
        if b:
            forme += f". {b}"
        if c:
            forme += f" ({c})"
        if d:
            forme += f" ({d})"
        return forme.strip()

    elif t == "NG":
        # 215$a ($c qualificatif)
        a = _sz_val(zones_data, "215", "a")
        c = _sz_val(zones_data, "215", "c")
        forme = a
        if c:
            forme += f" ({c})"
        return forme.strip()

    elif t == "NF":
        # 220$a ($f dates)
        a = _sz_val(zones_data, "220", "a")
        f = _sz_val(zones_data, "220", "f")
        forme = a
        if f:
            forme += f" ({f})"
        return forme.strip()

    elif t == "TU":
        # 230$a ($j qualificatif) ($l langue)
        a = _sz_val(zones_data, "230", "a")
        j = _sz_val(zones_data, "230", "j")
        l_ = _sz_val(zones_data, "230", "l")
        forme = a
        if j:
            forme += f" ({j})"
        if l_:
            forme += f" [{l_}]"
        return forme.strip()

    elif t == "NT":
        # 240 : personne + titre
        a = _sz_val(zones_data, "240", "a")
        b = _sz_val(zones_data, "240", "b")
        t_titre = _sz_val(zones_data, "240", "t")
        forme = a
        if b:
            forme += f", {b}"
        if t_titre:
            forme += f". {t_titre}"
        return forme.strip()

    elif t == "VM":
        # 250$a (-- $x -- $y -- $z -- $w)
        a = _sz_val(zones_data, "250", "a")
        parts = [a]
        for code in ("x", "y", "z", "w"):
            vals = _sz_all(zones_data, "250", code)
            parts.extend(vals)
        return " -- ".join(p for p in parts if p).strip(" --")

    elif t == "SF":
        return _sz_val(zones_data, "260", "a")

    elif t == "SC":
        return _sz_val(zones_data, "280", "a")

    return ""


# ── Helpers DB ────────────────────────────────────────────────────────────────

def _load_autorite(cur, autorite_id: int) -> dict:
    cur.execute("SELECT id,type_autorite,statut,forme_retenue,idref,isni,bnf_id,source_agence,created_at,updated_at FROM autorites WHERE id=%s", (autorite_id,))
    row = cur.fetchone()
    if not row:
        raise HTTPException(404, "Autorité introuvable")
    cols = ["id","type_autorite","statut","forme_retenue","idref","isni","bnf_id","source_agence","created_at","updated_at"]
    d = dict(zip(cols, row))
    for k in ("created_at", "updated_at"):
        if isinstance(d[k], datetime):
            d[k] = d[k].isoformat()

    # Zones
    cur.execute("SELECT id,code,ind1,ind2,position FROM autorite_zones WHERE autorite_id=%s ORDER BY position", (autorite_id,))
    zones = []
    for zrow in cur.fetchall():
        z = {"id": zrow[0], "code": zrow[1], "ind1": zrow[2], "ind2": zrow[3], "position": zrow[4], "sous_zones": []}
        cur.execute("SELECT id,code,valeur,position FROM autorite_sous_zones WHERE zone_id=%s ORDER BY position", (z["id"],))
        z["sous_zones"] = [{"id": r[0], "code": r[1], "valeur": r[2] or "", "position": r[3]} for r in cur.fetchall()]
        zones.append(z)
    d["zones"] = zones

    # Renvois (formes rejetées) + liens sémantiques TG/TS/TA — reco BnF RAMEAU
    cur.execute("SELECT forme FROM autorite_renvois WHERE autorite_id=%s ORDER BY forme", (autorite_id,))
    d["renvois"] = [r[0] for r in cur.fetchall()]
    cur.execute("SELECT type, cible_autorite_id, cible_ark, cible_label FROM autorite_relations WHERE autorite_id=%s ORDER BY type, cible_label", (autorite_id,))
    d["relations"] = [{"type": r[0], "cible_id": r[1], "cible_ark": r[2], "cible_label": r[3]} for r in cur.fetchall()]
    return d

def _save_zones(cur, autorite_id: int, zones: List[ZoneIn]):
    cur.execute("DELETE FROM autorite_zones WHERE autorite_id=%s", (autorite_id,))
    for i, z in enumerate(zones):
        cur.execute(
            "INSERT INTO autorite_zones (autorite_id,code,ind1,ind2,position) VALUES (%s,%s,%s,%s,%s)",
            (autorite_id, z.code, z.ind1 or " ", z.ind2 or " ", i)
        )
        zone_id = cur.lastrowid
        for j, sz in enumerate(z.sous_zones):
            if sz.valeur.strip():
                cur.execute(
                    "INSERT INTO autorite_sous_zones (zone_id,code,valeur,position) VALUES (%s,%s,%s,%s)",
                    (zone_id, sz.code, sz.valeur.strip(), j)
                )

def _zones_to_list(zones: List[ZoneIn]) -> list:
    return [{"code": z.code, "sous_zones": [{"code": sz.code, "valeur": sz.valeur} for sz in z.sous_zones]} for z in zones]


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("")
def list_autorites(
    q: str = Query(""),
    type_autorite: str = Query(""),
    statut: str = Query("validee"),
    limit: int = Query(50),
    offset: int = Query(0),
    conn=Depends(get_db),
    _=Depends(get_current_user),
):
    cur = conn.cursor()
    where, vals = ["1=1"], []
    if q and q.strip() not in ("*", "%"):
        like = f"%{q}%"
        # Recherche par mots : vedette OU renvoi (forme rejetée) — reco BnF RAMEAU
        where.append("(forme_retenue LIKE %s OR id IN (SELECT autorite_id FROM autorite_renvois WHERE forme LIKE %s))")
        vals.append(like); vals.append(like)
    if type_autorite:
        where.append("type_autorite=%s"); vals.append(type_autorite)
    if statut == "actives":
        # Validées et provisoires : une autorité créée depuis une notice doit se retrouver.
        where.append("statut<>'supprimee'")
    elif statut:
        where.append("statut=%s"); vals.append(statut)

    sql = f"SELECT id,type_autorite,statut,forme_retenue,idref,isni,bnf_id,source_agence,created_at FROM autorites WHERE {' AND '.join(where)} ORDER BY forme_retenue LIMIT %s OFFSET %s"
    cur.execute(sql, vals + [limit, offset])
    cols = ["id","type_autorite","statut","forme_retenue","idref","isni","bnf_id","source_agence","created_at"]
    rows = []
    for row in cur.fetchall():
        d = dict(zip(cols, row))
        if isinstance(d["created_at"], datetime):
            d["created_at"] = d["created_at"].isoformat()
        rows.append(d)

    cur.execute(f"SELECT COUNT(*) FROM autorites WHERE {' AND '.join(where)}", vals)
    total = cur.fetchone()[0]
    cur.close()
    return {"total": total, "items": rows}


@router.get("/autocomplete")
def autocomplete(
    q: str = Query(""),
    type_autorite: str = Query(""),
    limit: int = Query(10),
    conn=Depends(get_db),
    _=Depends(get_current_user),
):
    """Recherche légère pour autocomplete dans le catalogage."""
    cur = conn.cursor()
    where, vals = ["statut<>'supprimee'"], []
    if q.strip():
        where.append("forme_retenue LIKE %s")
        vals.append(f"%{q}%")
    if type_autorite:
        types = type_autorite.split(",")
        placeholders = ",".join(["%s"] * len(types))
        where.append(f"type_autorite IN ({placeholders})")
        vals.extend(types)
    cur.execute(
        f"SELECT id,type_autorite,forme_retenue,idref FROM autorites WHERE {' AND '.join(where)} ORDER BY forme_retenue LIMIT %s",
        vals + [limit]
    )
    cols = ["id", "type_autorite", "forme_retenue", "idref"]
    results = [dict(zip(cols, row)) for row in cur.fetchall()]
    cur.close()
    return results


# Déclaré AVANT /{autorite_id} pour ne pas être capté par le param int.
# fetch_bnf_autorites est défini plus bas (résolu à l'exécution).
@router.get("/recherche-bnf", summary="Rechercher des autorités via la BnF (Rameau & autres)")
def recherche_bnf(q: str, n: int = 15, type: Optional[str] = None, _=Depends(get_current_user)):
    res = fetch_bnf_autorites(q, min(max(n, 1), 30))
    if type:
        res = [r for r in res if r["type_autorite"] == type]
    return res


# Index alphabétique des vedettes-matière (reco BnF RAMEAU #4). Avant /{autorite_id}.
@router.get("/index", summary="Index alphabétique des vedettes")
def index_alphabetique(lettre: str = "", type_autorite: str = "SC", limit: int = 100, offset: int = 0,
                       conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    where, vals = ["statut<>'supprimee'"], []
    if type_autorite:
        where.append("type_autorite=%s"); vals.append(type_autorite)
    if lettre.strip():
        where.append("forme_retenue LIKE %s"); vals.append(lettre.strip() + "%")
    w = " AND ".join(where)
    cur.execute(f"SELECT id, forme_retenue, type_autorite FROM autorites WHERE {w} ORDER BY forme_retenue LIMIT %s OFFSET %s",
                vals + [min(max(limit, 1), 500), offset])
    items = [{"id": r[0], "forme_retenue": r[1], "type_autorite": r[2]} for r in cur.fetchall()]
    cur.execute(f"SELECT COUNT(*) FROM autorites WHERE {w}", vals)
    total = cur.fetchone()[0]
    cur.close()
    return {"items": items, "total": total, "limit": limit, "offset": offset}


@router.get("/{autorite_id}")
def get_autorite(autorite_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    d = _load_autorite(cur, autorite_id)
    cur.close()
    return d


@router.post("")
def create_autorite(data: AutoriteIn, conn=Depends(get_db), user=Depends(get_current_user)):
    if data.type_autorite not in ("NP", "NCA", "NG", "NF", "TU", "NT", "VM", "SF", "SC"):
        raise HTTPException(400, f"Type d'autorité inconnu : {data.type_autorite}")
    cur = conn.cursor()
    zones_list = _zones_to_list(data.zones)
    forme = calc_forme_retenue(data.type_autorite, zones_list)
    cur.execute(
        "INSERT INTO autorites (type_autorite,statut,forme_retenue,idref,isni,bnf_id,source_agence) VALUES (%s,%s,%s,%s,%s,%s,%s)",
        (data.type_autorite, data.statut, forme, data.idref, data.isni, data.bnf_id, data.source_agence)
    )
    autorite_id = cur.lastrowid
    _save_zones(cur, autorite_id, data.zones)
    hist.journal_autorite(cur, autorite_id, "creation", user=user,
                          champ="forme_retenue", apres=forme)
    conn.commit()
    d = _load_autorite(cur, autorite_id)
    cur.close()
    return d


# ── Import d'autorité depuis IdRef (Rameau & autres) ──────────────────────────
import urllib.request as _urlreq, json as _json


def parse_idref_name(payload: dict):
    """Extrait le libellé d'une autorité depuis la réponse IdRef (testable, sans réseau)."""
    name = (((payload or {}).get("sudoc") or {}).get("result") or {}).get("name") or ""
    return name.strip() or None


def fetch_idref_name(ppn: str):
    """Récupère le libellé d'une autorité IdRef par son PPN (None si indisponible)."""
    ppn = (ppn or "").strip().replace(" ", "")
    if not ppn:
        return None
    try:
        u = f"https://www.idref.fr/services/biblio/{ppn}.json"
        r = _urlreq.urlopen(_urlreq.Request(u, headers={"User-Agent": "QuadriSIGB"}), timeout=12)
        return parse_idref_name(_json.loads(r.read()))
    except Exception:
        return None


class ImportIdrefIn(BaseModel):
    ppn: str
    type_autorite: str = "SC"   # SC = concept/sujet (Rameau) par défaut


@router.post("/import-idref", status_code=201,
             summary="Importer une autorité depuis IdRef (par PPN)",
             description="Crée une autorité à partir de son identifiant IdRef (PPN). "
                         "Couvre les concepts Rameau (matières) et les autres autorités IdRef. "
                         "La synchronisation de masse par recherche dépend de l'API de recherche de l'éditeur.")
def import_idref(body: ImportIdrefIn, conn=Depends(get_db), _=Depends(get_current_user)):
    ppn = (body.ppn or "").strip().replace(" ", "")
    name = fetch_idref_name(ppn)
    if not name:
        raise HTTPException(404, "PPN introuvable dans IdRef (ou autorité sans libellé).")
    cur = conn.cursor()
    cur.execute("SELECT id FROM autorites WHERE idref=%s", (ppn,))
    ex = cur.fetchone()
    if ex:
        cur.close()
        raise HTTPException(409, f"Cette autorité IdRef est déjà importée (id {ex[0]}).")
    cur.execute("INSERT INTO autorites (type_autorite,statut,forme_retenue,idref,source_agence) "
                "VALUES (%s,'validee',%s,%s,'IdRef')", (body.type_autorite, name, ppn))
    aid = cur.lastrowid
    conn.commit()
    cur.close()
    return {"id": aid, "forme_retenue": name, "idref": ppn, "type_autorite": body.type_autorite}


# ── Recherche d'autorités par terme via la BnF (Rameau & autres) — SRU BnF ─────
from defusedxml.ElementTree import fromstring as _xml_fromstring
import urllib.parse as _urlparse

# Zone UNIMARC de vedette → (type_autorite, libellé du type), par priorité
_HEADING_ZONES = [
    ("250", "SC", "Sujet (Rameau)"),
    ("200", "NP", "Personne"),
    ("210", "NCA", "Collectivité"),
    ("215", "NG", "Lieu / nom géographique"),
    ("220", "NF", "Famille"),
    ("230", "TU", "Titre"),
]


def _ln(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def parse_bnf_autorites(xml_text) -> list:
    """Parse une réponse SRU BnF (autorités UNIMARC/MARCXchange) → liste de candidats. Testable."""
    try:
        root = _xml_fromstring(xml_text)
    except Exception:
        return []
    out = []
    for rec in root.iter():
        if _ln(rec.tag) != "record":
            continue
        ark = rec.get("id") or ""
        frbnf, fields = None, {}
        for f in rec:
            ln = _ln(f.tag)
            if ln == "controlfield" and f.get("tag") == "001":
                frbnf = (f.text or "").strip()
            elif ln == "datafield":
                tag = f.get("tag")
                for sf in f:
                    if _ln(sf.tag) == "subfield" and sf.get("code") == "a" and (sf.text or "").strip():
                        fields.setdefault(tag, (sf.text or "").strip())
                        break
        label = tcode = tlabel = None
        for ztag, code, lib in _HEADING_ZONES:
            if ztag in fields:
                label, tcode, tlabel = fields[ztag], code, lib
                break
        if label:
            out.append({"label": label, "bnf_id": frbnf or ark, "ark": ark,
                        "type_autorite": tcode, "type_label": tlabel})
    return out


def fetch_bnf_autorites(q: str, n: int = 15) -> list:
    if not (q or "").strip():
        return []
    cql = f'aut.accesspoint all "{q.strip()}"'
    url = ("https://catalogue.bnf.fr/api/SRU?version=1.2&operation=searchRetrieve"
           f"&query={_urlparse.quote(cql)}&recordSchema=unimarcXchange&maximumRecords={int(n)}")
    try:
        r = _urlreq.urlopen(_urlreq.Request(url, headers={"User-Agent": "QuadriSIGB"}), timeout=20)
        return parse_bnf_autorites(r.read())
    except Exception:
        return []




class ImportBnfIn(BaseModel):
    label: str
    bnf_id: Optional[str] = None
    type_autorite: str = "SC"


@router.post("/import-bnf", status_code=201, summary="Importer une autorité issue de la recherche BnF")
def import_bnf(body: ImportBnfIn, conn=Depends(get_db), _=Depends(get_current_user)):
    if not (body.label or "").strip():
        raise HTTPException(400, "Libellé requis")
    cur = conn.cursor()
    if body.bnf_id:
        cur.execute("SELECT id FROM autorites WHERE bnf_id=%s", (body.bnf_id,))
        ex = cur.fetchone()
        if ex:
            cur.close()
            raise HTTPException(409, f"Cette autorité BnF est déjà importée (id {ex[0]}).")
    cur.execute("INSERT INTO autorites (type_autorite,statut,forme_retenue,bnf_id,source_agence) "
                "VALUES (%s,'validee',%s,%s,'BnF')", (body.type_autorite, body.label.strip(), body.bnf_id))
    aid = cur.lastrowid
    conn.commit()
    cur.close()
    return {"id": aid, "forme_retenue": body.label.strip(), "bnf_id": body.bnf_id, "type_autorite": body.type_autorite}


@router.put("/{autorite_id}")
def update_autorite(autorite_id: int, data: AutoriteIn, conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("SELECT id FROM autorites WHERE id=%s", (autorite_id,))
    if not cur.fetchone():
        raise HTTPException(404, "Autorité introuvable")
    # État avant enregistrement : les zones sont réécrites intégralement, il faut
    # donc les avoir lues pour dire ce qui a changé.
    avant = _load_autorite(cur, autorite_id)
    zones_list = _zones_to_list(data.zones)
    forme = calc_forme_retenue(data.type_autorite, zones_list)
    cur.execute(
        "UPDATE autorites SET type_autorite=%s,statut=%s,forme_retenue=%s,idref=%s,isni=%s,bnf_id=%s,source_agence=%s,updated_at=NOW() WHERE id=%s",
        (data.type_autorite, data.statut, forme, data.idref, data.isni, data.bnf_id, data.source_agence, autorite_id)
    )
    _save_zones(cur, autorite_id, data.zones)
    hist.journal_modification_autorite(
        cur, autorite_id, avant.get("zones", []), data.zones, user=user,
        attributs=[("type_autorite", avant.get("type_autorite"), data.type_autorite),
                   ("statut", avant.get("statut"), data.statut),
                   ("forme_retenue", avant.get("forme_retenue"), forme),
                   ("idref", avant.get("idref"), data.idref),
                   ("isni", avant.get("isni"), data.isni),
                   ("bnf_id", avant.get("bnf_id"), data.bnf_id)])
    if avant.get("statut") == "supprimee" and data.statut != "supprimee":
        hist.journal_autorite(cur, autorite_id, "restauration", user=user,
                              champ="statut", avant="supprimee", apres=data.statut)
    conn.commit()
    d = _load_autorite(cur, autorite_id)
    cur.close()
    # La forme retenue est recopiée dans l'index de chaque notice reliée : celles-ci
    # doivent être réindexées. Une autorité très employée en porte des milliers, donc
    # la demande part en file d'attente au lieu de faire patienter le catalogueur.
    d["reindexation"] = file_reindexation.deposer_pour_autorite(
        conn, autorite_id, libelle=forme, demande_par=_agent(user))
    return d


@router.delete("/{autorite_id}")
def delete_autorite(autorite_id: int, conn=Depends(get_db), user=Depends(get_current_user)):
    """Suppression logique (statut=supprimee)."""
    cur = conn.cursor()
    cur.execute("UPDATE autorites SET statut='supprimee' WHERE id=%s", (autorite_id,))
    hist.journal_autorite(cur, autorite_id, "suppression", user=user,
                          champ="statut", apres="supprimee")
    conn.commit()
    cur.close()
    tache = file_reindexation.deposer_pour_autorite(
        conn, autorite_id, libelle=f"Autorité {autorite_id} supprimée",
        demande_par=_agent(user))
    return {"ok": True, "reindexation": tache}


@router.post("/{autorite_id}/merge/{other_id}")
def merge_autorites(autorite_id: int, other_id: int, conn=Depends(get_db), user=Depends(get_current_user)):
    """Fusionne other_id dans autorite_id : tous les liens biblio de other sont transférés."""
    cur = conn.cursor()
    # Vérifier existence
    for aid in (autorite_id, other_id):
        cur.execute("SELECT id FROM autorites WHERE id=%s", (aid,))
        if not cur.fetchone():
            raise HTTPException(404, f"Autorité {aid} introuvable")
    # Transférer les liens zone_autorite_links
    cur.execute(
        "UPDATE IGNORE zone_autorite_links SET autorite_id=%s WHERE autorite_id=%s",
        (autorite_id, other_id)
    )
    # Supprimer les éventuels doublons restants (conflit UNIQUE)
    cur.execute("DELETE FROM zone_autorite_links WHERE autorite_id=%s", (other_id,))
    # Supprimer other
    hist.journal_autorite_lignes(
        cur,
        [(autorite_id, "fusion", "fusion_avec", None, str(other_id), "catalogage",
          f"Fusion de l'autorité {other_id} dans l'autorité {autorite_id}"),
         (other_id, "suppression", "statut", None, "supprimee", "catalogage",
          f"Fusionnée dans l'autorité {autorite_id}")],
        user=user)
    cur.execute("UPDATE autorites SET statut='supprimee' WHERE id=%s", (other_id,))
    conn.commit()
    cur.close()
    # Les notices de l'autorité absorbée pointent désormais vers l'autorité
    # retenue : elles portent donc une autre forme retenue et doivent être reprises.
    tache = file_reindexation.deposer_pour_autorite(
        conn, autorite_id, libelle=f"Fusion de {other_id} dans {autorite_id}",
        demande_par=_agent(user))
    return {"ok": True, "merged_into": autorite_id, "reindexation": tache}


@router.post("/{autorite_id}/link")
def link_to_zone(autorite_id: int, zone_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    """Lie une zone bibliographique à une autorité."""
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO zone_autorite_links (zone_id,autorite_id) VALUES (%s,%s) ON DUPLICATE KEY UPDATE autorite_id=%s",
        (zone_id, autorite_id, autorite_id)
    )
    conn.commit()
    cur.close()
    return {"ok": True}


@router.delete("/link/{zone_id}")
def unlink_zone(zone_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    """Retire le lien entre une zone bibliographique et son autorité."""
    cur = conn.cursor()
    cur.execute("DELETE FROM zone_autorite_links WHERE zone_id=%s", (zone_id,))
    conn.commit()
    cur.close()
    return {"ok": True}


@router.get("/links/notice/{notice_id}")
def get_notice_links(notice_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    """Retourne tous les liens autorités d'une notice biblio."""
    cur = conn.cursor()
    cur.execute("""
        SELECT zal.zone_id, zal.autorite_id, a.type_autorite, a.forme_retenue, a.idref
        FROM zone_autorite_links zal
        JOIN autorites a ON a.id = zal.autorite_id
        JOIN zones z ON z.id = zal.zone_id
        WHERE z.notice_id = %s
    """, (notice_id,))
    cols = ["zone_id", "autorite_id", "type_autorite", "forme_retenue", "idref"]
    links = [dict(zip(cols, row)) for row in cur.fetchall()]
    cur.close()
    return links


@router.get("/{autorite_id}/raw")
def get_autorite_raw(autorite_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    """Retourne l'autorite au format texte UNIMARC Autorites brut."""
    cur = conn.cursor()
    a = _load_autorite(cur, autorite_id)
    cur.close()
    if not a:
        raise HTTPException(404, "Autorite introuvable")

    lines = []
    lines.append(f"LDR     [autorite #{autorite_id} — {a.get('type_autorite','?')} — {a.get('statut','?')}]")

    # Identifiants (toujours afficher)
    if a.get("bnf_id"):
        lines.append(f"035 ##  $$a {a['bnf_id']}")
    if a.get("isni"):
        lines.append(f"010 ##  $$a ISNI{a['isni']}")
    if a.get("source_agence"):
        lines.append(f"040 ##  $$a {a['source_agence']}")

    zones = a.get("zones") or []
    if zones:
        # Zones UNIMARC réelles
        for z in zones:
            i1 = (z.get("ind1") or " ").replace(" ", "#")
            i2 = (z.get("ind2") or " ").replace(" ", "#")
            subs = "  ".join(
                f"$${sz['code']} {sz['valeur']}"
                for sz in (z.get("sous_zones") or [])
                if sz.get("valeur")
            )
            lines.append(f"{z['code']} {i1}{i2}  {subs}")
    else:
        # Reconstruction synthétique depuis forme_retenue
        forme = a.get("forme_retenue", "")
        type_aut = a.get("type_autorite", "")
        AUT_ZONE = {
            "NP": "200", "NCA": "210", "NF": "220", "TU": "230",
            "VM": "250", "NG": "215", "NT": "240", "SF": "260", "SC": "280",
        }
        zone_code = AUT_ZONE.get(type_aut, "200")
        if forme:
            # Tenter de décomposer NP : "Nom, Prénom (dates)"
            if type_aut == "NP":
                import re as _re
                m = _re.match(r"^([^,]+),\s*([^(]+?)(?:\s*\(([^)]+)\))?$", forme)
                if m:
                    nom, prenom, dates = m.group(1).strip(), m.group(2).strip(), (m.group(3) or "").strip()
                    parts = [f"$$a {nom}"]
                    if prenom: parts.append(f"$$b {prenom}")
                    if dates:  parts.append(f"$$f {dates}")
                    lines.append(f"{zone_code} ##  {'  '.join(parts)}")
                else:
                    lines.append(f"{zone_code} ##  $$a {forme}")
            elif type_aut in ("VM",):
                # forme : "Mot -- subdivision -- subdivision"
                parts_vm = [p.strip() for p in forme.split(" -- ")]
                sub_codes = ["a", "x", "y", "z", "z", "z"]
                subs = "  ".join(f"$${sub_codes[i]} {p}" for i, p in enumerate(parts_vm) if i < len(sub_codes))
                lines.append(f"{zone_code} ##  {subs}")
            else:
                lines.append(f"{zone_code} ##  $$a {forme}")
        lines.append(f"        (zones UNIMARC non saisies — forme retenue uniquement)")

    return {"autorite_id": autorite_id, "raw": "\n".join(lines)}
