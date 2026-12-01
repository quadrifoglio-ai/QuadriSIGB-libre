"""
Supervision de sécurité de la solution (« SIEM applicatif »).

Réservé aux administrateurs généraux. Expose :
- GET  /api/siem/alertes            : liste filtrée et paginée des alertes ;
- POST /api/siem/alertes/{id}/statut: traitement d'une alerte (prise en compte,
                                       ignorée, résolue), tracé au journal d'audit ;
- GET  /api/siem/tableau-de-bord    : agrégations de supervision ;
- GET  /api/siem/regles             : catalogue des règles actives et leurs seuils ;
- POST /api/siem/evaluer            : évaluation à la demande (démonstration).

Périmètre assumé : la supervision porte sur les événements de sécurité PROPRES à
QuadriSIGB. Elle ne remplace pas le SIEM central du système d'information de
l'acheteur ; l'export JSON Lines du journal d'audit reste disponible pour
l'alimenter.
"""
import json
from typing import Optional

from fastapi import APIRouter, Depends, Request, Query, HTTPException, Body

from db import get_db
from auth import require_admin_general
from services import audit_service, siem_service

router = APIRouter(prefix="/api/siem", tags=["siem"])

# Transitions de statut autorisées depuis l'IHM et action d'audit associée.
_STATUTS = {
    "prise_en_compte": "prise en compte",
    "ignoree": "ignorée",
    "resolue": "résolue",
    "ouverte": "réouverte",
}


def _is_json(txt) -> bool:
    if not txt:
        return False
    try:
        json.loads(txt)
        return True
    except (ValueError, TypeError):
        return False


def _acteur_id(current: dict):
    sub = (current or {}).get("sub")
    try:
        return int(sub)
    except (TypeError, ValueError):
        return None


@router.get("/alertes")
def liste_alertes(
    conn=Depends(get_db),
    _=Depends(require_admin_general),
    gravite: Optional[str] = Query(None, description="info | alerte | critique"),
    statut: Optional[str] = Query(None, description="ouverte | prise_en_compte | ignoree | resolue"),
    regle: Optional[str] = Query(None, description="Code de règle"),
    date_debut: Optional[str] = Query(None, description="Date de début (AAAA-MM-JJ)"),
    date_fin: Optional[str] = Query(None, description="Date de fin (AAAA-MM-JJ)"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
):
    """Liste paginée des alertes de sécurité, filtrable par gravité, statut,
    règle et période. Triée du plus récent au plus ancien."""
    clauses, params = [], []
    if gravite:
        clauses.append("gravite = %s"); params.append(gravite)
    if statut:
        clauses.append("statut = %s"); params.append(statut)
    if regle:
        clauses.append("regle = %s"); params.append(regle)
    if date_debut:
        clauses.append("horodatage >= %s"); params.append(f"{date_debut} 00:00:00")
    if date_fin:
        clauses.append("horodatage <= %s"); params.append(f"{date_fin} 23:59:59")
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""

    cur = conn.cursor()
    cur.execute(f"SELECT COUNT(*) FROM alertes_securite{where}", params)
    total = cur.fetchone()[0]
    offset = (page - 1) * page_size
    cur.execute(
        "SELECT id, horodatage, regle, gravite, titre, resume, entite, details, "
        "       statut, pris_en_compte_par, pris_en_compte_le, notifiee "
        f"FROM alertes_securite{where} ORDER BY horodatage DESC, id DESC "
        "LIMIT %s OFFSET %s",
        params + [page_size, offset],
    )
    rows = cur.fetchall()
    cur.close()
    alertes = [
        {
            "id": r[0], "horodatage": str(r[1]), "regle": r[2], "gravite": r[3],
            "titre": r[4], "resume": r[5], "entite": r[6],
            "details": (json.loads(r[7]) if _is_json(r[7]) else r[7]),
            "statut": r[8], "pris_en_compte_par": r[9],
            "pris_en_compte_le": str(r[10]) if r[10] else None,
            "notifiee": bool(r[11]),
        }
        for r in rows
    ]
    return {"total": total, "page": page, "page_size": page_size, "alertes": alertes}


@router.post("/alertes/{alerte_id}/statut")
def changer_statut(
    alerte_id: int,
    request: Request,
    conn=Depends(get_db),
    current=Depends(require_admin_general),
    statut: str = Body(..., embed=True, description="Nouveau statut de l'alerte"),
):
    """Met à jour le statut d'une alerte (prise en compte, ignorée, résolue,
    réouverte). L'action est tracée au journal d'audit de sécurité."""
    if statut not in _STATUTS:
        raise HTTPException(status_code=400, detail="Statut invalide.")
    cur = conn.cursor()
    cur.execute("SELECT titre, gravite FROM alertes_securite WHERE id=%s", (alerte_id,))
    row = cur.fetchone()
    if not row:
        cur.close()
        raise HTTPException(status_code=404, detail="Alerte introuvable.")
    titre, gravite = row
    login = current.get("login")
    if statut == "ouverte":
        cur.execute(
            "UPDATE alertes_securite SET statut=%s, pris_en_compte_par=NULL, "
            "pris_en_compte_le=NULL WHERE id=%s", (statut, alerte_id),
        )
    else:
        cur.execute(
            "UPDATE alertes_securite SET statut=%s, pris_en_compte_par=%s, "
            "pris_en_compte_le=NOW() WHERE id=%s", (statut, login, alerte_id),
        )
    conn.commit()
    cur.close()

    # Traçabilité du traitement de l'alerte au journal d'audit de sécurité.
    audit_service.journaliser(
        login, "siem.alerte.traitement", cible=f"alerte:{alerte_id}",
        acteur_id=_acteur_id(current), ip=audit_service.client_ip(request),
        details={"alerte_id": alerte_id, "gravite": gravite,
                 "titre": titre, "nouveau_statut": statut},
    )
    return {"ok": True, "id": alerte_id, "statut": statut}


@router.get("/regles")
def liste_regles(conn=Depends(get_db), _=Depends(require_admin_general)):
    """Catalogue des règles de détection avec leurs seuils et fenêtres effectifs
    (défauts du catalogue fusionnés avec la configuration de l'exploitant)."""
    cfgs = siem_service.charger_config(conn)
    return [
        {
            "code": c["code"], "libelle": c["libelle"], "gravite": c["gravite"],
            "description": c["description"], "actif": c["actif"],
            "seuil": c["seuil"], "fenetre_minutes": c["fenetre_minutes"],
            "params": c["params"],
        }
        for c in cfgs.values()
    ]


@router.get("/tableau-de-bord")
def tableau_de_bord(
    conn=Depends(get_db),
    _=Depends(require_admin_general),
    jours: int = Query(30, ge=1, le=365, description="Profondeur d'analyse en jours"),
    top: int = Query(10, ge=1, le=50, description="Taille des palmarès"),
):
    """Agrégations de supervision sur les `jours` derniers jours :
    volume d'événements par jour, répartition par type d'événement, top acteurs,
    top adresses IP, et alertes ouvertes par gravité."""
    cur = conn.cursor()

    # Volume d'événements par jour.
    cur.execute(
        "SELECT DATE(horodatage) j, COUNT(*) n FROM audit_securite "
        "WHERE horodatage >= NOW() - INTERVAL %s DAY GROUP BY j ORDER BY j",
        (jours,),
    )
    par_jour = [{"date": str(r[0]), "n": int(r[1])} for r in cur.fetchall()]

    # Répartition par type d'événement.
    cur.execute(
        "SELECT action, COUNT(*) n FROM audit_securite "
        "WHERE horodatage >= NOW() - INTERVAL %s DAY GROUP BY action ORDER BY n DESC",
        (jours,),
    )
    par_type = [{"action": r[0], "n": int(r[1])} for r in cur.fetchall()]

    # Top acteurs (hors événements anonymes).
    cur.execute(
        "SELECT acteur_login, COUNT(*) n FROM audit_securite "
        "WHERE horodatage >= NOW() - INTERVAL %s DAY AND acteur_login <> '' "
        "GROUP BY acteur_login ORDER BY n DESC LIMIT %s",
        (jours, top),
    )
    top_acteurs = [{"acteur_login": r[0], "n": int(r[1])} for r in cur.fetchall()]

    # Top adresses IP.
    cur.execute(
        "SELECT adresse_ip, COUNT(*) n FROM audit_securite "
        "WHERE horodatage >= NOW() - INTERVAL %s DAY AND adresse_ip <> '' "
        "GROUP BY adresse_ip ORDER BY n DESC LIMIT %s",
        (jours, top),
    )
    top_ip = [{"adresse_ip": r[0], "n": int(r[1])} for r in cur.fetchall()]

    # Échecs d'authentification par jour (indicateur clé de sécurité).
    cur.execute(
        "SELECT DATE(horodatage) j, COUNT(*) n FROM audit_securite "
        "WHERE horodatage >= NOW() - INTERVAL %s DAY AND action='auth.login.echec' "
        "GROUP BY j ORDER BY j",
        (jours,),
    )
    echecs_par_jour = {str(r[0]): int(r[1]) for r in cur.fetchall()}

    # Alertes ouvertes par gravité et total sur la période.
    cur.execute(
        "SELECT gravite, statut, COUNT(*) FROM alertes_securite "
        "WHERE horodatage >= NOW() - INTERVAL %s DAY GROUP BY gravite, statut",
        (jours,),
    )
    alertes_periode = [
        {"gravite": r[0], "statut": r[1], "n": int(r[2])} for r in cur.fetchall()
    ]
    cur.close()

    ouvertes = siem_service.compter_alertes_ouvertes(conn)
    return {
        "jours": jours,
        "evenements_par_jour": par_jour,
        "echecs_par_jour": echecs_par_jour,
        "repartition_par_type": par_type,
        "top_acteurs": top_acteurs,
        "top_ip": top_ip,
        "alertes_periode": alertes_periode,
        "alertes_ouvertes": ouvertes,
    }


@router.get("/alertes-ouvertes")
def alertes_ouvertes(conn=Depends(get_db), _=Depends(require_admin_general)):
    """Indicateur léger : nombre d'alertes ouvertes par gravité (pour un badge IHM)."""
    return siem_service.compter_alertes_ouvertes(conn)


@router.post("/evaluer")
def evaluer_maintenant(
    request: Request,
    current=Depends(require_admin_general),
):
    """Déclenche une évaluation immédiate des règles (utile en démonstration et
    pour lever une alerte sans attendre le cycle du planificateur)."""
    bilan = siem_service.evaluer(notifier=True)
    audit_service.journaliser(
        current.get("login"), "siem.evaluation", cible="siem",
        acteur_id=_acteur_id(current), ip=audit_service.client_ip(request),
        details={"declenchement": "manuel",
                 "nouvelles_alertes": bilan.get("nouvelles", 0)},
    )
    return bilan
