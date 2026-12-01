"""
Règles de circulation : durées, prolongations et quotas selon la bibliothèque, la
catégorie d'emprunteur (type d'usager, type d'abonnement) et la partie de collection
(type de document, section, fonds). Chaque axe vide vaut « tous », et la règle la plus
précise s'applique : voir `services.regles_pret`.
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import Optional
from db import get_db
from auth import get_current_user, require_module_admin
from services import perimetre, regles_pret

router = APIRouter(prefix="/api/regles-circulation", tags=["regles-circulation"])

REGLE_SELECT = """
    SELECT r.id, r.site_id, r.type_doc, r.type_usager, r.type_abonnement_id, r.section, r.fonds_id,
           r.duree_pret_jours, r.duree_prolongation_jours,
           r.nb_prolongations_max, r.quota_pret, r.quota_reseau, r.pret_possible, r.reservable,
           s.nom AS site_nom, f.nom AS fonds_nom, ta.nom AS abonnement_nom
    FROM regles_circulation r
    LEFT JOIN sites s ON s.id = r.site_id
    LEFT JOIN fonds f ON f.id = r.fonds_id
    LEFT JOIN types_abonnement ta ON ta.id = r.type_abonnement_id
"""


def _fmt(r: dict) -> dict:
    r["pret_possible"] = bool(r["pret_possible"])
    r["reservable"] = bool(r["reservable"])
    # Nombre d'axes précisés, pour l'affichage. Le site compte le plus, comme à la résolution.
    r["specificite"] = sum(1 for c in ("type_doc", "type_usager", "type_abonnement_id", "section", "fonds_id")
                           if r.get(c)) + (6 if r.get("site_id") else 0)
    return r


@router.get("")
def liste_regles(conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute(REGLE_SELECT + " ORDER BY (r.site_id IS NOT NULL) DESC, (r.fonds_id IS NOT NULL) DESC, "
                               "(r.section IS NOT NULL) DESC, (r.type_doc IS NOT NULL) DESC, "
                               "(r.type_abonnement_id IS NOT NULL) DESC, (r.type_usager IS NOT NULL) DESC")
    rows = cur.fetchall()
    cur.close()
    return [_fmt(r) for r in rows]


@router.get("/referentiels", summary="Valeurs proposées par le formulaire des règles",
            description="Les types de document, sections, fonds et abonnements viennent de la base : "
                        "une liste recopiée dans l'écran se périmerait.")
def referentiels(conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT code, label FROM types_doc_exemplaire WHERE actif=1 ORDER BY ordre, label")
    types_doc = cur.fetchall()
    cur.execute("SELECT DISTINCT section FROM exemplaires WHERE section IS NOT NULL AND section<>'' "
                "ORDER BY section LIMIT 500")
    sections = [l["section"] for l in cur.fetchall()]
    cur.execute("SELECT id, nom FROM fonds WHERE actif=1 ORDER BY position, nom")
    fonds = cur.fetchall()
    cur.execute("SELECT id, nom FROM types_abonnement WHERE actif=1 ORDER BY nom")
    abonnements = cur.fetchall()
    cur.close()
    return {"types_doc": types_doc, "sections": sections, "fonds": fonds, "abonnements": abonnements}


class RegleIn(BaseModel):
    site_id: Optional[int] = None
    type_doc: Optional[str] = None
    type_usager: Optional[str] = None
    type_abonnement_id: Optional[int] = None
    section: Optional[str] = None
    fonds_id: Optional[int] = None
    duree_pret_jours: int = 21
    duree_prolongation_jours: int = 14
    nb_prolongations_max: Optional[int] = None
    quota_pret: Optional[int] = None
    quota_reseau: Optional[int] = None
    pret_possible: bool = True
    reservable: bool = True


def _valider(data: RegleIn) -> None:
    for valeur, nom in ((data.duree_pret_jours, "La durée de prêt"),
                        (data.duree_prolongation_jours, "La durée de prolongation")):
        if valeur < 1:
            raise HTTPException(400, f"{nom} doit être d'au moins un jour")
    for valeur in (data.quota_pret, data.quota_reseau):
        if valeur is not None and valeur < 0:
            raise HTTPException(400, "Un quota ne peut pas être négatif")
    data.section = (data.section or "").strip() or None
    data.type_doc = data.type_doc or None
    data.type_usager = data.type_usager or None


def _refuser_doublon(cur, data: RegleIn, sauf=None) -> None:
    """La base ne peut pas le faire : pour une clé unique, deux valeurs NULL diffèrent."""
    cur.execute(
        "SELECT id FROM regles_circulation WHERE site_id<=>%s AND type_doc<=>%s AND type_usager<=>%s "
        "AND type_abonnement_id<=>%s AND section<=>%s AND fonds_id<=>%s AND id<>%s",
        (data.site_id, data.type_doc, data.type_usager, data.type_abonnement_id, data.section,
         data.fonds_id, sauf or 0))
    if cur.fetchone():
        raise HTTPException(409, "Une règle existe déjà pour cette combinaison")


def _valeurs(data: RegleIn) -> tuple:
    return (data.site_id, data.type_doc, data.type_usager, data.type_abonnement_id, data.section, data.fonds_id,
            data.duree_pret_jours, data.duree_prolongation_jours, data.nb_prolongations_max,
            data.quota_pret, data.quota_reseau or None, int(data.pret_possible), int(data.reservable))


@router.post("", status_code=201)
def creer_regle(data: RegleIn, conn=Depends(get_db), user=Depends(require_module_admin("circulation"))):
    # Une règle valable pour tout le réseau ne s'écrit pas depuis une seule bibliothèque.
    data.site_id = perimetre.site_pour_creation(conn, user, data.site_id)
    _valider(data)
    cur = conn.cursor(dictionary=True)
    try:
        _refuser_doublon(cur, data)
    except HTTPException:
        cur.close()
        raise
    cur.execute("""
        INSERT INTO regles_circulation
          (site_id, type_doc, type_usager, type_abonnement_id, section, fonds_id,
           duree_pret_jours, duree_prolongation_jours, nb_prolongations_max, quota_pret,
           quota_reseau, pret_possible, reservable)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
    """, _valeurs(data))
    rid = cur.lastrowid
    conn.commit()
    cur.execute(REGLE_SELECT + " WHERE r.id=%s", (rid,))
    row = cur.fetchone()
    cur.close()
    return _fmt(row)


@router.put("/{regle_id}")
def modifier_regle(regle_id: int, data: RegleIn, conn=Depends(get_db), user=Depends(require_module_admin("circulation"))):
    data.site_id = perimetre.site_pour_creation(conn, user, data.site_id)
    _valider(data)
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id FROM regles_circulation WHERE id=%s", (regle_id,))
    if not cur.fetchone():
        cur.close()
        raise HTTPException(404, "Règle introuvable")
    try:
        _refuser_doublon(cur, data, regle_id)
    except HTTPException:
        cur.close()
        raise
    cur.execute("""
        UPDATE regles_circulation SET
          site_id=%s, type_doc=%s, type_usager=%s, type_abonnement_id=%s, section=%s, fonds_id=%s,
          duree_pret_jours=%s, duree_prolongation_jours=%s, nb_prolongations_max=%s, quota_pret=%s,
          quota_reseau=%s, pret_possible=%s, reservable=%s
        WHERE id=%s
    """, _valeurs(data) + (regle_id,))
    conn.commit()
    cur.execute(REGLE_SELECT + " WHERE r.id=%s", (regle_id,))
    row = cur.fetchone()
    cur.close()
    return _fmt(row)


@router.delete("/{regle_id}")
def supprimer_regle(regle_id: int, conn=Depends(get_db), _=Depends(require_module_admin("circulation"))):
    cur = conn.cursor()
    cur.execute("SELECT id FROM regles_circulation WHERE id=%s", (regle_id,))
    if not cur.fetchone():
        cur.close()
        raise HTTPException(404, "Règle introuvable")
    cur.execute("DELETE FROM regles_circulation WHERE id=%s", (regle_id,))
    conn.commit()
    cur.close()
    return {"ok": True}


@router.get("/resolve", summary="Règle qui s'appliquerait à une combinaison",
            description="Répond à la question d'un agent devant un prêt refusé ou une durée inattendue.")
def resoudre_regle(
    site_id: Optional[int] = None,
    type_doc: Optional[str] = None,
    type_usager: Optional[str] = None,
    section: Optional[str] = None,
    fonds_id: Optional[int] = None,
    type_abonnement_id: Optional[int] = None,
    conn=Depends(get_db),
    _=Depends(get_current_user),
):
    cur = conn.cursor(dictionary=True)
    regle = regles_pret.resoudre(cur, site_id, type_doc, type_usager, section=section,
                                 fonds_id=fonds_id, type_abonnement_id=type_abonnement_id)
    if not regle:
        cur.close()
        return None
    cur.execute(REGLE_SELECT + " WHERE r.id=%s", (regle["id"],))
    row = cur.fetchone()
    cur.close()
    return _fmt(row)
