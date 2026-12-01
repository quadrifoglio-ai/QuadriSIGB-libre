"""
Module Planning (bridge Bibsolver) — proxy API vers l'instance Bibsolver externe.
Sync agents, affichage planning, lancement solveur, tout intégré dans QuadriSIGB.
"""
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from db import get_db
from auth import get_current_user, jeton_pont_de_l_agent, require_module_admin
import httpx

router = APIRouter(prefix="/api/planning", tags=["planning-bridge"])


def _get_bridge_config(conn) -> dict:
    cur = conn.cursor()
    cur.execute("SELECT cle, valeur FROM parametres_globaux WHERE cle LIKE 'bibsolver_%'")
    params = {r[0]: r[1] for r in cur.fetchall()}
    cur.close()
    return params


def _bibsolver_request(method: str, path: str, conn, json=None, params=None) -> dict:
    """Proxy une requête vers l'API Bibsolver."""
    config = _get_bridge_config(conn)
    if config.get("bibsolver_actif") != "1":
        raise HTTPException(400, "Module Planning non activé")
    base_url = config.get("bibsolver_url", "").rstrip("/")
    api_key = config.get("bibsolver_api_key", "")
    if not base_url:
        raise HTTPException(500, "URL Bibsolver non configurée")

    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    try:
        r = httpx.request(method, f"{base_url}{path}", json=json, params=params, headers=headers, timeout=30)
        if r.status_code >= 400:
            raise HTTPException(r.status_code, r.text[:500])
        return r.json()
    except httpx.RequestError as e:
        raise HTTPException(502, f"Bibsolver injoignable : {str(e)[:200]}")


# ── Config publique ──────────────────────────────────────────────────────────

@router.get("/config")
def planning_config(conn=Depends(get_db), _=Depends(get_current_user)):
    config = _get_bridge_config(conn)
    return {
        "actif": config.get("bibsolver_actif") == "1",
        "url": config.get("bibsolver_url_public", config.get("bibsolver_url", "")),
    }


@router.post("/pont", summary="Jeton de passage vers le module de planning",
             description="Jeton d'une minute à placer dans l'adresse du cadre ; il n'ouvre aucune route du SIGB.")
def pont_planning(conn=Depends(get_db), user=Depends(require_module_admin("planning"))):
    return jeton_pont_de_l_agent(user, conn)


# ── Sync agents : QuadriSIGB → Bibsolver ────────────────────────────────────

@router.post("/sync-agents")
def sync_agents(conn=Depends(get_db), _=Depends(get_current_user)):
    """Pousse les utilisateurs pro actifs de QuadriSIGB vers Bibsolver."""
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, login, nom, prenom, email, role FROM utilisateurs WHERE actif=1")
    users = cur.fetchall()
    cur.close()

    # Récupérer les agents existants dans Bibsolver
    bs_agents = _bibsolver_request("GET", "/api/agents", conn)
    bs_emails = {a.get("mail", "").lower(): a["id"] for a in bs_agents if a.get("mail")}

    created = 0
    updated = 0
    for u in users:
        email = (u["email"] or "").lower()
        agent_data = {
            "nom": u["nom"],
            "prenom": u["prenom"] or "",
            "mail": u["email"] or "",
            "categorie": "A" if u["role"] == "admin_general" else "B",
            "type_agent": "titulaire",
        }
        if email and email in bs_emails:
            _bibsolver_request("PUT", f"/api/agents/{bs_emails[email]}", conn, json=agent_data)
            updated += 1
        else:
            _bibsolver_request("POST", "/api/agents", conn, json=agent_data)
            created += 1

    return {"ok": True, "created": created, "updated": updated, "total": len(users)}


# ── Proxy endpoints Bibsolver ────────────────────────────────────────────────

@router.get("/agents")
def proxy_agents(conn=Depends(get_db), _=Depends(get_current_user)):
    return _bibsolver_request("GET", "/api/agents", conn)

@router.get("/libraries")
def proxy_libraries(conn=Depends(get_db), _=Depends(get_current_user)):
    return _bibsolver_request("GET", "/api/libraries", conn)

@router.get("/postes")
def proxy_postes(conn=Depends(get_db), _=Depends(get_current_user)):
    return _bibsolver_request("GET", "/api/postes", conn)

@router.get("/grilles")
def proxy_grilles(lib_id: int = Query(None), conn=Depends(get_db), _=Depends(get_current_user)):
    return _bibsolver_request("GET", "/api/grilles", conn, params={"lib_id": lib_id} if lib_id else None)

@router.get("/absences")
def proxy_absences(conn=Depends(get_db), _=Depends(get_current_user)):
    return _bibsolver_request("GET", "/api/absences", conn)

@router.get("/stats")
def proxy_stats(conn=Depends(get_db), _=Depends(get_current_user)):
    return _bibsolver_request("GET", "/api/planning/stats", conn)

@router.get("/historique")
def proxy_historique(conn=Depends(get_db), _=Depends(get_current_user)):
    return _bibsolver_request("GET", "/api/planning/historique", conn)

@router.get("/historique/{planning_id}")
def proxy_planning_detail(planning_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    return _bibsolver_request("GET", f"/api/planning/historique/{planning_id}", conn)

@router.get("/historique/{planning_id}/data")
def proxy_planning_data(planning_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    return _bibsolver_request("GET", f"/api/planning/historique/{planning_id}/data", conn)

@router.get("/current")
def proxy_current(lib_id: int = Query(...), date_semaine: str = Query(...),
                  conn=Depends(get_db), _=Depends(get_current_user)):
    return _bibsolver_request("GET", "/api/planning/current", conn,
                              params={"lib_id": lib_id, "date_semaine": date_semaine})

@router.post("/solver/run")
def proxy_solver_run(request_body: dict, conn=Depends(get_db), _=Depends(get_current_user)):
    return _bibsolver_request("POST", "/api/planning/solver/run", conn, json=request_body)

@router.get("/solver/status")
def proxy_solver_status(conn=Depends(get_db), _=Depends(get_current_user)):
    return _bibsolver_request("GET", "/api/planning/solver/status", conn)

@router.post("/solver/publish")
def proxy_solver_publish(conn=Depends(get_db), _=Depends(get_current_user)):
    return _bibsolver_request("POST", "/api/planning/solver/publish", conn)

@router.get("/weights")
def proxy_weights(conn=Depends(get_db), _=Depends(get_current_user)):
    return _bibsolver_request("GET", "/api/planning/weights", conn)

@router.patch("/historique/{planning_id}/cell")
def proxy_edit_cell(planning_id: int, body: dict, conn=Depends(get_db), _=Depends(get_current_user)):
    return _bibsolver_request("PATCH", f"/api/planning/historique/{planning_id}/cell", conn, json=body)
