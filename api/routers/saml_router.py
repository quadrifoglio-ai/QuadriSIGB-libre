"""
Fournisseur de service SAML 2.0 (SP) — authentification déléguée à un IdP SAML.

Cas d'usage courant : interconnexion avec l'annuaire LDAP de la collectivité ou
de l'établissement, exposé via une fédération SAML. Pendant complémentaire au client OIDC
(routers/oidc_router.py) : même logique de mappage des groupes → profils
applicatifs, même finalité (émission d'un JWT QuadriSIGB puis redirection /login).

Endpoints :
- GET  /api/auth/saml/metadata  : métadonnées SP (à fournir à l'IdP de la collectivité).
- GET  /api/auth/saml/login     : génère l'AuthnRequest et redirige vers l'IdP (SSO).
- POST /api/auth/saml/acs       : Assertion Consumer Service — valide la réponse SAML,
                             mappe les attributs → rôle, crée/rattache l'utilisateur,
                             émet un JWT et redirige vers /login?oidc_token=...
- GET  /api/auth/saml/config    : configuration publique (SAML actif ? pour le bouton login).
- GET  /api/auth/saml/health    : diagnostic admin (paramètres présents, certificat lisible).

La configuration vit dans `parametres_globaux` (clés `saml_*`), éditable par un
administrateur général sans redéploiement, exactement comme OIDC.
"""
from __future__ import annotations
import json
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse, Response

from db import get_db
from auth import create_token, require_admin_general
# Réutilisation des helpers de mappage de rôles (mêmes règles que OIDC)
from routers.oidc_router import (
    _resolve_role_from_mappings,
    _extract_claim_values,
    _perms_to_dict,
)

router = APIRouter(prefix="/api/auth/saml", tags=["auth-saml"])

# Durée de vie d'un AuthnRequest en attente de réponse (anti-rejeu InResponseTo)
_AUTHN_TTL_MIN = 10


# ── Paramètres ──────────────────────────────────────────────────────────────

def _get_saml_params(conn) -> dict:
    cur = conn.cursor()
    cur.execute("SELECT cle, valeur FROM parametres_globaux WHERE cle LIKE 'saml_%'")
    params = {k: v for k, v in cur.fetchall()}
    cur.close()
    return params


def _build_settings(params: dict) -> dict:
    """Construit le dictionnaire de configuration OneLogin python3-saml à partir
    des paramètres stockés en base. Le SP signe ses requêtes si une clé est fournie."""
    sp_cert = params.get("saml_sp_x509cert", "") or ""
    sp_key = params.get("saml_sp_private_key", "") or ""
    want_signed = bool(sp_cert and sp_key)
    return {
        "strict": True,
        "debug": False,
        "sp": {
            "entityId": params.get("saml_sp_entity_id", ""),
            "assertionConsumerService": {
                "url": params.get("saml_acs_url", ""),
                "binding": "urn:oasis:names:tc:SAML:2.0:bindings:HTTP-POST",
            },
            "singleLogoutService": {
                "url": params.get("saml_sls_url", "") or params.get("saml_acs_url", "").replace("/acs", "/sls"),
                "binding": "urn:oasis:names:tc:SAML:2.0:bindings:HTTP-Redirect",
            },
            "NameIDFormat": "urn:oasis:names:tc:SAML:1.1:nameid-format:emailAddress",
            "x509cert": sp_cert,
            "privateKey": sp_key,
        },
        "idp": {
            "entityId": params.get("saml_idp_entity_id", ""),
            "singleSignOnService": {
                "url": params.get("saml_idp_sso_url", ""),
                "binding": "urn:oasis:names:tc:SAML:2.0:bindings:HTTP-Redirect",
            },
            "singleLogoutService": {
                "url": params.get("saml_idp_slo_url", ""),
                "binding": "urn:oasis:names:tc:SAML:2.0:bindings:HTTP-Redirect",
            },
            "x509cert": params.get("saml_idp_x509cert", ""),
        },
        "security": {
            "authnRequestsSigned": want_signed,
            "wantAssertionsSigned": True,
            "wantMessagesSigned": False,
            "signatureAlgorithm": "http://www.w3.org/2001/04/xmldsig-more#rsa-sha256",
            "digestAlgorithm": "http://www.w3.org/2001/04/xmlenc#sha256",
        },
    }


async def _prepare_request(request: Request) -> dict:
    """Adapte une requête Starlette au format attendu par OneLogin_Saml2_Auth."""
    form = {}
    if request.method == "POST":
        form = dict(await request.form())
    host = request.headers.get("host", request.url.hostname or "")
    return {
        "https": "on",   # le SP est exposé derrière TLS (reverse proxy)
        "http_host": host,
        "server_port": "443",
        "script_name": request.url.path,
        "get_data": dict(request.query_params),
        "post_data": form,
    }


def _import_auth():
    """Import tardif de python3-saml (dépend de xmlsec1 ; isole l'erreur si absent)."""
    try:
        from onelogin.saml2.auth import OneLogin_Saml2_Auth  # noqa
        return OneLogin_Saml2_Auth
    except Exception as e:  # pragma: no cover
        raise HTTPException(500, f"Module SAML indisponible (xmlsec1 ?) : {str(e)[:200]}")


# ── Suivi des AuthnRequest (anti-rejeu) ───────────────────────────────────────

def _ensure_authn_table(conn) -> None:
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS saml_auth_requests (
            request_id VARCHAR(128) PRIMARY KEY,
            created_at DATETIME DEFAULT NOW()
        ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
    """)
    conn.commit()
    cur.close()


def _store_request_id(conn, request_id: str) -> None:
    _ensure_authn_table(conn)
    cur = conn.cursor()
    cur.execute("DELETE FROM saml_auth_requests WHERE created_at < (NOW() - INTERVAL %s MINUTE)", (_AUTHN_TTL_MIN,))
    cur.execute("INSERT INTO saml_auth_requests (request_id) VALUES (%s) "
                "ON DUPLICATE KEY UPDATE created_at=NOW()", (request_id,))
    conn.commit()
    cur.close()


def _consume_request_id(conn, request_id: str) -> bool:
    """Valide qu'un AuthnRequest connu et non expiré correspond, et le consomme."""
    if not request_id:
        return False
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM saml_auth_requests WHERE request_id=%s "
                "AND created_at >= (NOW() - INTERVAL %s MINUTE)", (request_id, _AUTHN_TTL_MIN))
    ok = cur.fetchone() is not None
    if ok:
        cur.execute("DELETE FROM saml_auth_requests WHERE request_id=%s", (request_id,))
        conn.commit()
    cur.close()
    return ok


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("/config", summary="Configuration publique SAML")
def saml_public_config(conn=Depends(get_db)):
    """Indique si l'authentification SAML est active (pour afficher le bouton de login)."""
    params = _get_saml_params(conn)
    return {
        "actif": params.get("saml_actif") == "1",
        "libelle": params.get("saml_libelle_bouton", "Connexion agent (Ville)"),
    }


@router.get("/health", summary="Diagnostic SAML (admin)")
def saml_health(user=Depends(require_admin_general), conn=Depends(get_db)):
    params = _get_saml_params(conn)
    checks = []

    def add(name, ok, detail=""):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})

    add("saml_actif", params.get("saml_actif") == "1", params.get("saml_actif", ""))
    add("sp_entity_id", bool(params.get("saml_sp_entity_id")), params.get("saml_sp_entity_id", ""))
    add("acs_url", bool(params.get("saml_acs_url")), params.get("saml_acs_url", ""))
    add("idp_entity_id", bool(params.get("saml_idp_entity_id")), params.get("saml_idp_entity_id", ""))
    add("idp_sso_url", bool(params.get("saml_idp_sso_url")), params.get("saml_idp_sso_url", ""))
    add("idp_x509cert", bool(params.get("saml_idp_x509cert")), "présent" if params.get("saml_idp_x509cert") else "manquant")
    try:
        _import_auth()
        add("module_saml", True, "python3-saml + xmlsec1 OK")
    except HTTPException as e:
        add("module_saml", False, e.detail)
    return {"checks": checks, "ok": all(c["ok"] for c in checks)}


@router.get("/metadata", summary="Métadonnées SP (à transmettre à l'IdP)")
def saml_metadata(conn=Depends(get_db)):
    from onelogin.saml2.settings import OneLogin_Saml2_Settings
    params = _get_saml_params(conn)
    settings = OneLogin_Saml2_Settings(_build_settings(params), sp_validation_only=True)
    metadata = settings.get_sp_metadata()
    errors = settings.validate_metadata(metadata)
    if errors:
        raise HTTPException(500, f"Métadonnées SP invalides : {', '.join(errors)}")
    return Response(content=metadata, media_type="application/xml")


@router.get("/login", summary="Démarrer l'authentification SAML (SSO)")
async def saml_login(request: Request, conn=Depends(get_db)):
    params = _get_saml_params(conn)
    if params.get("saml_actif") != "1":
        raise HTTPException(400, "SAML non activé")
    OneLogin_Saml2_Auth = _import_auth()
    req = await _prepare_request(request)
    auth = OneLogin_Saml2_Auth(req, _build_settings(params))
    sso_url = auth.login()                     # construit l'AuthnRequest + URL de redirection
    _store_request_id(conn, auth.get_last_request_id())
    return RedirectResponse(url=sso_url)


@router.get("/logout", summary="Déconnexion unique SAML (SLO)")
async def saml_logout(request: Request, conn=Depends(get_db)):
    """Initie la déconnexion unique : propage la fin de session vers l'IdP.
    Si l'IdP n'expose pas de SLO, déconnexion locale simple (le SP étant en
    JWT, le client efface son jeton)."""
    params = _get_saml_params(conn)
    if params.get("saml_actif") != "1":
        raise HTTPException(400, "SAML non activé")
    if not params.get("saml_idp_slo_url"):
        return RedirectResponse(url="/login")
    OneLogin_Saml2_Auth = _import_auth()
    req = await _prepare_request(request)
    auth = OneLogin_Saml2_Auth(req, _build_settings(params))
    slo_url = auth.logout(return_to="/login")
    return RedirectResponse(url=slo_url)


@router.api_route("/sls", methods=["GET", "POST"], summary="Single Logout Service (retour IdP)")
async def saml_sls(request: Request, conn=Depends(get_db)):
    """Point de retour du SLO : traite la LogoutResponse de l'IdP (déconnexion
    initiée par le SP) ou une LogoutRequest de l'IdP (déconnexion initiée par
    l'IdP), puis redirige. Le SP est sans état (JWT côté client)."""
    params = _get_saml_params(conn)
    if params.get("saml_actif") != "1":
        raise HTTPException(400, "SAML non activé")
    OneLogin_Saml2_Auth = _import_auth()
    req = await _prepare_request(request)
    auth = OneLogin_Saml2_Auth(req, _build_settings(params))
    redirect_url = auth.process_slo(delete_session_cb=lambda: None)
    errors = auth.get_errors()
    if errors:
        raise HTTPException(400, f"Erreur SLO : {', '.join(errors)}")
    return RedirectResponse(url=redirect_url or "/login")


@router.post("/acs", summary="Assertion Consumer Service (retour de l'IdP)")
async def saml_acs(request: Request, conn=Depends(get_db)):
    params = _get_saml_params(conn)
    if params.get("saml_actif") != "1":
        raise HTTPException(400, "SAML non activé")
    OneLogin_Saml2_Auth = _import_auth()
    req = await _prepare_request(request)
    auth = OneLogin_Saml2_Auth(req, _build_settings(params))

    # Récupère l'InResponseTo pour validation anti-rejeu si on l'a émis
    in_response_to = None
    try:
        in_response_to = auth.get_last_response_in_response_to()
    except Exception:
        in_response_to = None
    request_id_valid = _consume_request_id(conn, in_response_to) if in_response_to else False

    auth.process_response(request_id=in_response_to if request_id_valid else None)
    errors = auth.get_errors()
    if errors:
        raise HTTPException(401, f"Réponse SAML invalide : {', '.join(errors)} — {auth.get_last_error_reason() or ''}"[:300])
    if not auth.is_authenticated():
        raise HTTPException(401, "Authentification SAML non aboutie")

    attrs = auth.get_attributes() or {}
    name_id = auth.get_nameid() or ""

    def _attr(key_param: str, default_key: str = "") -> str:
        key = params.get(key_param) or default_key
        vals = attrs.get(key) if key else None
        if vals:
            return vals[0] if isinstance(vals, list) else str(vals)
        return ""

    email = _attr("saml_attr_email", "email") or (name_id if "@" in name_id else "")
    nom = _attr("saml_attr_nom", "sn")
    prenom = _attr("saml_attr_prenom", "givenName")
    if not email:
        raise HTTPException(400, "L'IdP n'a pas retourné d'adresse email")

    # Mappage groupes → rôle/permissions (même table que OIDC)
    group_attr = params.get("saml_role_attr", "groups")
    group_values = []
    if group_attr in attrs:
        gv = attrs.get(group_attr)
        group_values = gv if isinstance(gv, list) else [gv]
    else:
        group_values = _extract_claim_values(attrs, group_attr)
    default_role = params.get("saml_default_role", "user")
    resolved_role, resolved_perms = _resolve_role_from_mappings(conn, group_values, default_role)
    overwrite = params.get("saml_overwrite_roles_on_login", "1") == "1"

    cur = conn.cursor()
    cur.execute(
        "SELECT id, login, nom, prenom, role, permissions, actif, site_defaut_id "
        "FROM utilisateurs WHERE email=%s", (email,))
    row = cur.fetchone()

    if row:
        if not row[6]:
            cur.close()
            raise HTTPException(403, "Compte désactivé")
        user_id, login, u_nom, u_prenom, role, perms_json, _, site_defaut_id = row
        if overwrite and (role != resolved_role or _perms_to_dict(perms_json) != resolved_perms):
            cur.execute("UPDATE utilisateurs SET role=%s, permissions=%s WHERE id=%s",
                        (resolved_role, json.dumps(resolved_perms), user_id))
            conn.commit()
            role, perms_json = resolved_role, json.dumps(resolved_perms)
    elif params.get("saml_auto_create_user") == "1":
        login = email.split("@")[0]
        cur.execute("SELECT id FROM utilisateurs WHERE login=%s", (login,))
        if cur.fetchone():
            login = email
        from auth import hash_password
        random_pw = hash_password(secrets.token_hex(16))
        cur.execute(
            "INSERT INTO utilisateurs (login, email, nom, prenom, password_hash, role, permissions, actif) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,1)",
            (login, email, nom or login, prenom or "", random_pw, resolved_role, json.dumps(resolved_perms)))
        user_id = cur.lastrowid
        role, perms_json = resolved_role, json.dumps(resolved_perms)
        u_nom, u_prenom, site_defaut_id = nom or login, prenom or "", None
        conn.commit()
    else:
        cur.close()
        raise HTTPException(403, "Aucun compte correspondant et création automatique désactivée")
    cur.close()

    jwt_token = create_token({
        "sub": str(user_id), "login": login, "role": role,
        "permissions": _perms_to_dict(perms_json),
        "nom": u_nom, "prenom": u_prenom, "site_defaut_id": site_defaut_id,
    })
    return RedirectResponse(url=f"/login?oidc_token={jwt_token}", status_code=303)
