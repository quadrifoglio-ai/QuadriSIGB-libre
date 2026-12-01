"""Catalogage au modèle LRM : œuvre, expression, manifestation, item.

La notice décrit la manifestation et ses exemplaires les items. L'œuvre et l'expression sont des
autorités Titre uniforme (colonne entite_lrm), l'expression rattachée à son œuvre. Une notice
se relie à son œuvre et à son expression par notice_oeuvre ; le catalogage écrit en même temps
les points d'accès de la transition bibliographique en UNIMARC : 506 et 507 pour une œuvre
anonyme, 576 et 577 pour une œuvre à auteur, chacun avec le numéro de l'autorité en $3.
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from auth import get_current_user, require_module_admin
from db import get_db

router = APIRouter(prefix="/api/catalogue", tags=["catalogue"])

ZONES_LRM = ("506", "507", "576", "577")
SYSTEME = "lrm"


class OeuvreIn(BaseModel):
    titre: str = Field(..., min_length=1, max_length=500)
    auteur: str = Field("", max_length=300)
    date: str = Field("", max_length=40)
    forme: str = Field("", max_length=120)


class ExpressionIn(BaseModel):
    langue: str = Field("", max_length=10)
    contenu: str = Field("", max_length=120)
    version: str = Field("", max_length=120)
    date: str = Field("", max_length=40)


class LienLrmIn(BaseModel):
    oeuvre_id: Optional[int] = None
    oeuvre: Optional[OeuvreIn] = None
    expression_id: Optional[int] = None
    expression: Optional[ExpressionIn] = None


def _autorite(cur, ident: int) -> Optional[dict]:
    cur.execute("SELECT id, forme_retenue, entite_lrm, oeuvre_id, langue_expression, forme_oeuvre, date_oeuvre, "
                "version_expression, idref, bnf_id FROM autorites WHERE id=%s AND type_autorite='TU' AND statut<>'supprimee'",
                (ident,))
    return cur.fetchone()


def _titre_et_auteur(forme: str) -> tuple:
    """La forme « auteur -- titre » du regroupement par œuvre, séparée en ses deux éléments."""
    morceaux = (forme or "").split(" -- ")
    if len(morceaux) >= 2:
        return morceaux[1], morceaux[0]
    return forme or "", ""


def _creer_oeuvre(cur, o: OeuvreIn) -> int:
    forme = f"{o.auteur.strip()} -- {o.titre.strip()}" if o.auteur.strip() else o.titre.strip()
    cur.execute("SELECT id FROM autorites WHERE type_autorite='TU' AND forme_retenue=%s AND statut<>'supprimee' "
                "AND (entite_lrm IS NULL OR entite_lrm='oeuvre') LIMIT 1", (forme,))
    ligne = cur.fetchone()
    if ligne:
        cur.execute("UPDATE autorites SET entite_lrm='oeuvre', date_oeuvre=COALESCE(date_oeuvre, NULLIF(%s,'')), "
                    "forme_oeuvre=COALESCE(forme_oeuvre, NULLIF(%s,'')) WHERE id=%s", (o.date, o.forme, ligne["id"]))
        return ligne["id"]
    cur.execute("INSERT INTO autorites (type_autorite, statut, forme_retenue, source_agence, entite_lrm, date_oeuvre, forme_oeuvre) "
                "VALUES ('TU','validee',%s,'QUADRI','oeuvre',NULLIF(%s,''),NULLIF(%s,''))", (forme, o.date, o.forme))
    return cur.lastrowid


def _creer_expression(cur, oeuvre: dict, e: ExpressionIn) -> int:
    precision = e.langue or e.version or e.contenu
    if not precision:
        raise HTTPException(400, "Une expression se distingue par sa langue, sa version ou son type de contenu.")
    forme = f"{oeuvre['forme_retenue']} -- {precision}"
    cur.execute("SELECT id FROM autorites WHERE type_autorite='TU' AND entite_lrm='expression' AND oeuvre_id=%s "
                "AND forme_retenue=%s AND statut<>'supprimee' LIMIT 1", (oeuvre["id"], forme))
    ligne = cur.fetchone()
    if ligne:
        return ligne["id"]
    cur.execute("INSERT INTO autorites (type_autorite, statut, forme_retenue, source_agence, entite_lrm, oeuvre_id, "
                "langue_expression, forme_oeuvre, version_expression, date_oeuvre) "
                "VALUES ('TU','validee',%s,'QUADRI','expression',%s,NULLIF(%s,''),NULLIF(%s,''),NULLIF(%s,''),NULLIF(%s,''))",
                (forme, oeuvre["id"], e.langue, e.contenu, e.version, e.date))
    return cur.lastrowid


def _ajouter_zone(cur, notice_id: int, code: str, sous: list, position: int) -> None:
    cur.execute("INSERT INTO zones (notice_id, code, ind1, ind2, position) VALUES (%s,%s,' ',' ',%s)",
                (notice_id, code, position))
    zone = cur.lastrowid
    for rang, (c, valeur) in enumerate((c, v) for c, v in sous if v):
        cur.execute("INSERT INTO sous_zones (zone_id, code, valeur, position) VALUES (%s,%s,%s,%s)", (zone, c, str(valeur), rang))


def ecrire_points_d_acces(cur, notice_id: int, oeuvre: dict, expression: Optional[dict]) -> list:
    """Remplace les points d'accès LRM de la notice. Les autres zones 5xx ne sont pas touchées."""
    cur.execute(f"SELECT z.id FROM zones z JOIN sous_zones s ON s.zone_id=z.id AND s.code='2' AND s.valeur=%s "
                f"WHERE z.notice_id=%s AND z.code IN ({','.join(['%s'] * len(ZONES_LRM))})",
                (SYSTEME, notice_id, *ZONES_LRM))
    for (zone_id,) in [(l["id"],) for l in cur.fetchall()]:
        cur.execute("DELETE FROM sous_zones WHERE zone_id=%s", (zone_id,))
        cur.execute("DELETE FROM zones WHERE id=%s", (zone_id,))
    cur.execute("SELECT COALESCE(MAX(position),0) AS p FROM zones WHERE notice_id=%s", (notice_id,))
    position = cur.fetchone()["p"]
    titre, auteur = _titre_et_auteur(oeuvre["forme_retenue"])
    ecrites = []
    if auteur:
        # « Nom, Prénom » se sépare à la virgule ; une autre forme reste entière en $a, sans deviner.
        nom, virgule, prenom = auteur.partition(", ")
        entree = [("a", nom), ("b", prenom)] if virgule else [("a", auteur)]
        _ajouter_zone(cur, notice_id, "576", entree + [("t", titre), ("k", oeuvre.get("date_oeuvre")),
                                                       ("l", oeuvre.get("forme_oeuvre")), ("3", oeuvre["id"]), ("2", SYSTEME)], position + 1)
        ecrites.append("576")
        if expression:
            _ajouter_zone(cur, notice_id, "577", entree + [("t", titre), ("k", expression.get("date_oeuvre")),
                                                           ("l", expression.get("forme_oeuvre")), ("m", expression.get("langue_expression")),
                                                           ("q", expression.get("version_expression")), ("3", expression["id"]), ("2", SYSTEME)],
                          position + 2)
            ecrites.append("577")
    else:
        _ajouter_zone(cur, notice_id, "506", [("a", titre), ("k", oeuvre.get("date_oeuvre")), ("l", oeuvre.get("forme_oeuvre")),
                                              ("3", oeuvre["id"]), ("2", SYSTEME)], position + 1)
        ecrites.append("506")
        if expression:
            _ajouter_zone(cur, notice_id, "507", [("a", titre), ("k", expression.get("date_oeuvre")),
                                                  ("l", expression.get("forme_oeuvre")), ("m", expression.get("langue_expression")),
                                                  ("q", expression.get("version_expression")), ("3", expression["id"]), ("2", SYSTEME)],
                          position + 2)
            ecrites.append("507")
    return ecrites


def _titre_notice(cur, notice_id: int) -> str:
    cur.execute("SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id AND sz.code='a' "
                "WHERE z.notice_id=%s AND z.code='200' ORDER BY z.position, sz.position LIMIT 1", (notice_id,))
    ligne = cur.fetchone()
    return ligne["valeur"] if ligne else ""


def arbre_oeuvre(cur, oeuvre_id: int) -> dict:
    """L'œuvre, ses expressions, et pour chacune les manifestations et leurs exemplaires."""
    oeuvre = _autorite(cur, oeuvre_id)
    if not oeuvre:
        raise HTTPException(404, "Œuvre introuvable")
    cur.execute("SELECT id FROM autorites WHERE oeuvre_id=%s AND entite_lrm='expression' AND statut<>'supprimee' "
                "ORDER BY langue_expression, id", (oeuvre_id,))
    expressions = [_autorite(cur, l["id"]) for l in cur.fetchall()]
    cur.execute("SELECT n.notice_id, n.expression_id, (SELECT COUNT(*) FROM exemplaires e WHERE e.notice_id=n.notice_id) AS items "
                "FROM notice_oeuvre n WHERE n.autorite_id=%s ORDER BY n.notice_id LIMIT 500", (oeuvre_id,))
    manifestations = cur.fetchall()
    for m in manifestations:
        m["titre"] = _titre_notice(cur, m["notice_id"])
    for e in expressions:
        e["manifestations"] = [m for m in manifestations if m["expression_id"] == e["id"]]
    return {"oeuvre": oeuvre, "expressions": expressions,
            "manifestations_sans_expression": [m for m in manifestations if not m["expression_id"]]}


@router.get("/notices/{notice_id}/lrm", summary="Œuvre et expression d'une notice")
def lire(notice_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id FROM notices WHERE id=%s", (notice_id,))
    if not cur.fetchone():
        cur.close(); raise HTTPException(404, "Notice introuvable")
    cur.execute("SELECT autorite_id, expression_id, source FROM notice_oeuvre WHERE notice_id=%s", (notice_id,))
    lien = cur.fetchone()
    sortie = {"oeuvre": None, "expression": None, "source": None, "arbre": None}
    if lien:
        sortie["source"] = lien["source"]
        sortie["oeuvre"] = _autorite(cur, lien["autorite_id"])
        sortie["expression"] = _autorite(cur, lien["expression_id"]) if lien["expression_id"] else None
        if sortie["oeuvre"]:
            sortie["arbre"] = arbre_oeuvre(cur, lien["autorite_id"])
    cur.close()
    return sortie


@router.put("/notices/{notice_id}/lrm", summary="Relier une notice à son œuvre et à son expression",
            description="Choisit une œuvre existante ou en crée une, puis une expression existante de cette œuvre ou "
                        "une nouvelle, distinguée par sa langue, sa version ou son type de contenu. Écrit les points "
                        "d'accès 506/507, ou 576/577 pour une œuvre à auteur, avec le numéro d'autorité en $3.")
def relier(notice_id: int, body: LienLrmIn, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id FROM notices WHERE id=%s", (notice_id,))
    if not cur.fetchone():
        cur.close(); raise HTTPException(404, "Notice introuvable")
    if body.oeuvre_id:
        oeuvre = _autorite(cur, body.oeuvre_id)
        if not oeuvre or oeuvre["entite_lrm"] == "expression":
            cur.close(); raise HTTPException(400, "Cette autorité n'est pas une œuvre.")
        if oeuvre["entite_lrm"] is None:
            cur.execute("UPDATE autorites SET entite_lrm='oeuvre' WHERE id=%s", (oeuvre["id"],))
    elif body.oeuvre:
        oeuvre = _autorite(cur, _creer_oeuvre(cur, body.oeuvre))
    else:
        cur.close(); raise HTTPException(400, "Choisissez une œuvre ou décrivez-en une.")
    expression = None
    if body.expression_id:
        expression = _autorite(cur, body.expression_id)
        if not expression or expression["entite_lrm"] != "expression" or expression["oeuvre_id"] != oeuvre["id"]:
            cur.close(); raise HTTPException(400, "Cette expression ne réalise pas l'œuvre choisie.")
    elif body.expression:
        expression = _autorite(cur, _creer_expression(cur, oeuvre, body.expression))
    cur.execute("INSERT INTO notice_oeuvre (notice_id, autorite_id, source, expression_id) VALUES (%s,%s,'saisi',%s) "
                "ON DUPLICATE KEY UPDATE autorite_id=VALUES(autorite_id), source='saisi', expression_id=VALUES(expression_id)",
                (notice_id, oeuvre["id"], expression["id"] if expression else None))
    zones = ecrire_points_d_acces(cur, notice_id, oeuvre, expression)
    conn.commit()
    cur.close()
    from routers.notices import _sync, fetch_notice
    _sync(conn, fetch_notice(conn, notice_id))  # le catalogue montre aussitôt les nouveaux points d'accès
    return {**lire(notice_id, conn, None), "zones_ecrites": zones}


@router.delete("/notices/{notice_id}/lrm", status_code=204, summary="Détacher une notice de son œuvre")
def detacher(notice_id: int, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor(dictionary=True)
    cur.execute("DELETE FROM notice_oeuvre WHERE notice_id=%s", (notice_id,))
    cur.execute(f"SELECT z.id FROM zones z JOIN sous_zones s ON s.zone_id=z.id AND s.code='2' AND s.valeur=%s "
                f"WHERE z.notice_id=%s AND z.code IN ({','.join(['%s'] * len(ZONES_LRM))})", (SYSTEME, notice_id, *ZONES_LRM))
    for ligne in cur.fetchall():
        cur.execute("DELETE FROM sous_zones WHERE zone_id=%s", (ligne["id"],))
        cur.execute("DELETE FROM zones WHERE id=%s", (ligne["id"],))
    conn.commit()
    cur.close()


@router.get("/oeuvres", summary="Chercher une œuvre")
def chercher(q: str = Query("", max_length=200), conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT a.id, a.forme_retenue, a.entite_lrm, a.date_oeuvre, a.forme_oeuvre, "
                "(SELECT COUNT(*) FROM autorites x WHERE x.oeuvre_id=a.id) AS expressions, "
                "(SELECT COUNT(*) FROM notice_oeuvre n WHERE n.autorite_id=a.id) AS manifestations "
                "FROM autorites a WHERE a.type_autorite='TU' AND a.statut<>'supprimee' "
                "AND (a.entite_lrm IS NULL OR a.entite_lrm='oeuvre') AND a.forme_retenue LIKE %s "
                "ORDER BY manifestations DESC, a.forme_retenue LIMIT 30", (f"%{q.strip()}%",))
    lignes = cur.fetchall()
    cur.close()
    return lignes


@router.get("/oeuvres/{oeuvre_id}", summary="Une œuvre, ses expressions et ses manifestations")
def oeuvre(oeuvre_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    try:
        return arbre_oeuvre(cur, oeuvre_id)
    finally:
        cur.close()
