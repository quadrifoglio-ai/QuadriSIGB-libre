"""
Serveur CAS — SSO sortant (QuadriSIGB = fournisseur d'identité).

Objectif : propager l'identité de l'usager (n° de carte,
nom, catégorie d'abonnement…) vers les ressources numériques tierces qui
consomment un SSO CAS (le standard en bibliothèque française).

À ne pas confondre avec `oidc_router` / `saml_router`, qui sont CLIENT (RP/SP) :
QuadriSIGB y *consomme* une identité externe. Ici c'est l'inverse, QuadriSIGB
*fournit* l'identité — il joue le rôle de serveur CAS (Apereo CAS 1.0/2.0/3.0).

Flux (vu d'une e-ressource « CAS client ») :
  1. l'e-ressource redirige le navigateur vers  /api/cas/login?service=<url>
  2. QuadriSIGB authentifie l'usager (page portail) puis renvoie le navigateur
     vers  <url>?ticket=ST-xxxx
  3. l'e-ressource valide le ticket en serveur-à-serveur :
        /api/cas/serviceValidate?service=<url>&ticket=ST-xxxx
     → QuadriSIGB renvoie l'identité (XML CAS) avec les attributs libérés.

Sécurité :
- registre des services autorisés (table `cas_services`) : seuls les `service`
  dont l'URL commence par une entrée active sont acceptés (anti open-redirect /
  fuite d'identité vers un service tiers non enregistré).
- Service Ticket à usage unique, TTL court (table `cas_tickets`), lié au
  `service` exact présenté au login et revalidé à l'identique.
- libération d'attributs paramétrable par service (moindre divulgation).
- l'ensemble est gardé par le paramètre global `cas_actif` (défaut 0, OFF —
  jamais activé sur la démo).
"""
from __future__ import annotations

import secrets
from datetime import datetime, timezone, timedelta
from typing import Optional
from xml.sax.saxutils import escape

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response, RedirectResponse
from pydantic import BaseModel
from urllib.parse import quote

from db import get_db
from auth import require_admin_general
from routers.opac import get_current_patron
from services import redirections

router = APIRouter(prefix="/api/cas", tags=["cas-sso"])

TICKET_TTL_SECONDS = 300  # 5 minutes (recommandation CAS)
_CAS_NS = "http://www.yale.edu/tp/cas"


# ──────────────────────────────────────────────────────────────────────────
# Helpers purs (testables sans base ni réseau)
# ──────────────────────────────────────────────────────────────────────────

def gen_ticket() -> str:
    return "ST-" + secrets.token_urlsafe(32)


def match_service(services: list[dict], requested: str) -> Optional[dict]:
    """Retourne le service enregistré (actif) dont l'URL est un préfixe de
    l'URL demandée, le préfixe le plus long d'abord. None si aucun."""
    if not requested:
        return None
    candidats = [s for s in services if s.get("actif") and s.get("service_url")
                 and requested.startswith(s["service_url"])]
    if not candidats:
        return None
    return max(candidats, key=lambda s: len(s["service_url"]))


def build_success_xml(user: str, attributes: dict) -> str:
    attrs = ""
    if attributes:
        lignes = "".join(
            f"      <cas:{k}>{escape(str(v))}</cas:{k}>\n"
            for k, v in attributes.items() if v not in (None, "")
        )
        attrs = f"    <cas:attributes>\n{lignes}    </cas:attributes>\n"
    return (
        f"<cas:serviceResponse xmlns:cas='{_CAS_NS}'>\n"
        f"  <cas:authenticationSuccess>\n"
        f"    <cas:user>{escape(str(user))}</cas:user>\n"
        f"{attrs}"
        f"  </cas:authenticationSuccess>\n"
        f"</cas:serviceResponse>\n"
    )


def build_failure_xml(code: str, message: str) -> str:
    return (
        f"<cas:serviceResponse xmlns:cas='{_CAS_NS}'>\n"
        f"  <cas:authenticationFailure code='{escape(code)}'>{escape(message)}"
        f"</cas:authenticationFailure>\n"
        f"</cas:serviceResponse>\n"
    )


def attributs_a_liberer(srv: dict, usager: dict) -> dict:
    """Construit le dictionnaire d'attributs à libérer pour ce service,
    selon ses cases attr_* activées."""
    out: dict = {}
    if srv.get("attr_nom"):
        out["nom"] = usager.get("nom")
        out["prenom"] = usager.get("prenom")
    if srv.get("attr_email"):
        out["email"] = usager.get("email")
    if srv.get("attr_categorie"):
        out["categorie"] = usager.get("categorie")
    if srv.get("attr_ville"):
        out["ville"] = usager.get("ville")
    return out


# ──────────────────────────────────────────────────────────────────────────
# Accès base
# ──────────────────────────────────────────────────────────────────────────

def _cas_actif(cur) -> bool:
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='cas_actif'")
    r = cur.fetchone()
    return bool(r and str(r[0]) == "1")


def _load_services(cur) -> list[dict]:
    cur.execute(
        "SELECT id, nom, service_url, actif, attr_nom, attr_email, "
        "attr_categorie, attr_ville FROM cas_services ORDER BY nom"
    )
    cols = [c[0] for c in cur.description]
    return [dict(zip(cols, row)) for row in cur.fetchall()]


def _xml(body: str, status: int = 200) -> Response:
    return Response(content=body, media_type="application/xml", status_code=status)


# ──────────────────────────────────────────────────────────────────────────
# Protocole CAS — endpoints publics
# ──────────────────────────────────────────────────────────────────────────

@router.get("/login")
def cas_login(service: str = "", conn=Depends(get_db)):
    """Point d'entrée CAS. Vérifie que le service est autorisé puis renvoie le
    navigateur vers la page d'authentification du portail, qui finira par
    délivrer le ticket (POST /grant)."""
    cur = conn.cursor()
    if not _cas_actif(cur):
        cur.close()
        raise HTTPException(403, "SSO CAS désactivé")
    if not service or not match_service(_load_services(cur), service):
        cur.close()
        raise HTTPException(400, "Service non autorisé")
    cur.close()
    return RedirectResponse(url=f"/cas-login?service={quote(service, safe='')}", status_code=302)


class GrantIn(BaseModel):
    service: str


@router.post("/grant")
def cas_grant(body: GrantIn, conn=Depends(get_db), patron=Depends(get_current_patron)):
    """Appelé par la page d'authentification du portail une fois l'usager
    identifié : délivre un Service Ticket lié au service demandé."""
    cur = conn.cursor()
    if not _cas_actif(cur):
        cur.close()
        raise HTTPException(403, "SSO CAS désactivé")
    srv = match_service(_load_services(cur), body.service)
    if not srv:
        cur.close()
        raise HTTPException(400, "Service non autorisé")
    usager_id = int(patron["sub"])
    cur.execute("SELECT actif FROM usagers WHERE id=%s", (usager_id,))
    u = cur.fetchone()
    if not u or not u[0]:
        cur.close()
        raise HTTPException(403, "Compte usager inactif")
    ticket = gen_ticket()
    cur.execute(
        "INSERT INTO cas_tickets (ticket, service, usager_id, created_at, consomme) "
        "VALUES (%s, %s, %s, %s, 0)",
        (ticket, body.service, usager_id, datetime.now(timezone.utc)),
    )
    conn.commit()
    cur.close()
    sep = "&" if "?" in body.service else "?"
    return {"ticket": ticket, "redirect": f"{body.service}{sep}ticket={ticket}"}


def _valider_ticket(conn, service: str, ticket: str):
    """Valide et consomme un Service Ticket. Retourne (user, attributs) ou
    lève (code, message) via tuple d'erreur."""
    cur = conn.cursor(dictionary=True)
    if not service or not ticket:
        cur.close()
        return None, ("INVALID_REQUEST", "service et ticket sont requis")
    cur.execute(
        "SELECT id, service, usager_id, created_at, consomme FROM cas_tickets WHERE ticket=%s",
        (ticket,),
    )
    t = cur.fetchone()
    if not t:
        cur.close()
        return None, ("INVALID_TICKET", "Ticket inconnu")
    # consommation immédiate (usage unique), même si la suite échoue
    cur2 = conn.cursor()
    cur2.execute("UPDATE cas_tickets SET consomme=1 WHERE id=%s", (t["id"],))
    conn.commit()
    cur2.close()
    if t["consomme"]:
        cur.close()
        return None, ("INVALID_TICKET", "Ticket déjà utilisé")
    created = t["created_at"]
    if created and created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    if not created or (datetime.now(timezone.utc) - created).total_seconds() > TICKET_TTL_SECONDS:
        cur.close()
        return None, ("INVALID_TICKET", "Ticket expiré")
    if t["service"] != service:
        cur.close()
        return None, ("INVALID_SERVICE", "Le service ne correspond pas au ticket")
    srv = match_service(_load_services(conn.cursor()), service)
    if not srv:
        cur.close()
        return None, ("INVALID_SERVICE", "Service non autorisé")
    cur.execute(
        "SELECT u.numero, u.nom, u.prenom, u.email, u.ville, u.actif, ta.nom AS categorie "
        "FROM usagers u LEFT JOIN types_abonnement ta ON ta.id = u.type_abonnement_id "
        "WHERE u.id=%s",
        (t["usager_id"],),
    )
    u = cur.fetchone()
    cur.close()
    if not u or not u["actif"]:
        return None, ("INVALID_TICKET", "Compte usager inactif")
    return (u["numero"], attributs_a_liberer(srv, u)), None


@router.get("/serviceValidate")
@router.get("/p3/serviceValidate")
def service_validate(service: str = "", ticket: str = "", conn=Depends(get_db)):
    """Validation CAS 2.0 / 3.0 (réponse XML, attributs inclus)."""
    res, err = _valider_ticket(conn, service, ticket)
    if err:
        return _xml(build_failure_xml(*err))
    user, attrs = res
    return _xml(build_success_xml(user, attrs))


@router.get("/validate")
def validate_v1(service: str = "", ticket: str = "", conn=Depends(get_db)):
    """Validation CAS 1.0 (réponse texte : « yes\\nuser\\n » ou « no\\n\\n »)."""
    res, err = _valider_ticket(conn, service, ticket)
    if err:
        return Response(content="no\n\n", media_type="text/plain")
    user, _ = res
    return Response(content=f"yes\n{user}\n", media_type="text/plain")


@router.get("/logout")
def cas_logout(service: str = "", url: str = "", conn=Depends(get_db)):
    """Déconnexion CAS. Les tickets étant à usage unique et sans état de session
    serveur persistant, la déconnexion se résume à renvoyer l'usager, vers une adresse locale,
    une origine déclarée ou celle d'un service actif du registre, et nulle part ailleurs."""
    cible = url or service
    if cible:
        cur = conn.cursor()
        services = _load_services(cur)
        cur.close()
        origines = redirections.origines_declarees(conn) | {
            redirections.origine(s["service_url"]) for s in services if s.get("actif") and s.get("service_url")}
        if redirections.cible_admise(cible, origines - {None}):
            return RedirectResponse(url=cible, status_code=302)
    return Response(content="Déconnecté.", media_type="text/plain")


# ──────────────────────────────────────────────────────────────────────────
# Administration — registre des services + activation
# ──────────────────────────────────────────────────────────────────────────

class ServiceIn(BaseModel):
    nom: str
    service_url: str
    actif: bool = True
    attr_nom: bool = True
    attr_email: bool = True
    attr_categorie: bool = True
    attr_ville: bool = False


@router.get("/status")
def cas_status(conn=Depends(get_db), _=Depends(require_admin_general)):
    cur = conn.cursor()
    actif = _cas_actif(cur)
    cur.execute("SELECT COUNT(*) FROM cas_services WHERE actif=1")
    nb = cur.fetchone()[0]
    cur.close()
    return {"actif": actif, "nb_services_actifs": nb}


@router.post("/config")
def cas_config(actif: bool, conn=Depends(get_db), _=Depends(require_admin_general)):
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO parametres_globaux (cle, valeur) VALUES ('cas_actif', %s) "
        "ON DUPLICATE KEY UPDATE valeur=VALUES(valeur)",
        ("1" if actif else "0",),
    )
    conn.commit()
    cur.close()
    return {"actif": actif}


@router.get("/services")
def list_services(conn=Depends(get_db), _=Depends(require_admin_general)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM cas_services ORDER BY nom")
    rows = cur.fetchall()
    cur.close()
    return rows


@router.post("/services")
def create_service(body: ServiceIn, conn=Depends(get_db), _=Depends(require_admin_general)):
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO cas_services (nom, service_url, actif, attr_nom, attr_email, "
        "attr_categorie, attr_ville) VALUES (%s,%s,%s,%s,%s,%s,%s)",
        (body.nom, body.service_url, int(body.actif), int(body.attr_nom),
         int(body.attr_email), int(body.attr_categorie), int(body.attr_ville)),
    )
    conn.commit()
    new_id = cur.lastrowid
    cur.close()
    return {"id": new_id}


@router.put("/services/{sid}")
def update_service(sid: int, body: ServiceIn, conn=Depends(get_db), _=Depends(require_admin_general)):
    cur = conn.cursor()
    cur.execute(
        "UPDATE cas_services SET nom=%s, service_url=%s, actif=%s, attr_nom=%s, "
        "attr_email=%s, attr_categorie=%s, attr_ville=%s WHERE id=%s",
        (body.nom, body.service_url, int(body.actif), int(body.attr_nom),
         int(body.attr_email), int(body.attr_categorie), int(body.attr_ville), sid),
    )
    conn.commit()
    found = cur.rowcount
    cur.close()
    if not found:
        raise HTTPException(404, "Service introuvable")
    return {"ok": True}


@router.delete("/services/{sid}")
def delete_service(sid: int, conn=Depends(get_db), _=Depends(require_admin_general)):
    cur = conn.cursor()
    cur.execute("DELETE FROM cas_services WHERE id=%s", (sid,))
    conn.commit()
    cur.close()
    return {"ok": True}
