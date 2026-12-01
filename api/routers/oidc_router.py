"""
Router OIDC — authentification SSO via OpenID Connect.

Compatible avec tout IdP standard OIDC (OneLogin, Azure AD, Keycloak, Google
Workspace, France Connect, Okta, Auth0…).

Sécurité (RFC 6749, 7636, OpenID Connect Core 1.0) :
- state aléatoire stocké côté serveur (table oidc_sessions), validé au callback
  pour empêcher les attaques CSRF.
- nonce aléatoire transmis dans la requête d'autorisation et vérifié dans
  l'id_token pour prévenir le rejeu.
- PKCE S256 (code_verifier / code_challenge) systématique : exigé par les IdP
  entreprise les plus rigoureux et best practice OAuth 2.0 actuelle.
- Vérification de signature de l'id_token via le JWKS de l'IdP (jose) avec
  contrôle de l'audience (client_id) et de l'issuer.

La table oidc_sessions est créée par init_db. Les entrées sont consommées au
callback ; les sessions non consommées de plus de 15 minutes sont périmées
(elles ne peuvent plus être validées même si non purgées).
"""
from __future__ import annotations

import base64
import hashlib
import json
import secrets
import urllib.parse

import os
from typing import Any, Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse
from jose import jwt as jose_jwt
from pydantic import BaseModel

from db import get_db
from auth import create_token, profil_agent, require_admin_general, get_current_user
from services import redirections

router = APIRouter(prefix="/api/auth/oidc", tags=["auth-oidc"])

SESSION_TTL_SECONDS = 15 * 60  # 15 minutes


# ──────────────────────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────────────────────

def _get_oidc_params(conn) -> dict:
    cur = conn.cursor()
    cur.execute("SELECT cle, valeur FROM parametres_globaux WHERE cle LIKE 'oidc_%'")
    params = {r[0]: r[1] for r in cur.fetchall()}
    cur.close()
    return params


_PROVIDER_CACHE: dict = {}


def _get_provider_config(discovery_url: str) -> dict:
    """Récupère la configuration du provider OIDC via discovery (avec cache)."""
    if discovery_url in _PROVIDER_CACHE:
        return _PROVIDER_CACHE[discovery_url]
    r = httpx.get(discovery_url, timeout=10)
    r.raise_for_status()
    cfg = r.json()
    _PROVIDER_CACHE[discovery_url] = cfg
    return cfg


_JWKS_CACHE: dict = {}


def _get_jwks(jwks_uri: str) -> dict:
    """Récupère les clés publiques de signature de l'IdP (avec cache)."""
    if jwks_uri in _JWKS_CACHE:
        return _JWKS_CACHE[jwks_uri]
    r = httpx.get(jwks_uri, timeout=10)
    r.raise_for_status()
    jwks = r.json()
    _JWKS_CACHE[jwks_uri] = jwks
    return jwks


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _make_pkce() -> tuple[str, str]:
    """Retourne (code_verifier, code_challenge) — méthode S256."""
    verifier = _b64url(secrets.token_bytes(32))
    challenge = _b64url(hashlib.sha256(verifier.encode()).digest())
    return verifier, challenge


def _store_session(conn, state: str, nonce: str, code_verifier: str) -> None:
    cur = conn.cursor()
    cur.execute(
        "DELETE FROM oidc_sessions WHERE created_at < (NOW() - INTERVAL %s SECOND)",
        (SESSION_TTL_SECONDS,)
    )
    cur.execute(
        "INSERT INTO oidc_sessions (state, nonce, code_verifier) VALUES (%s, %s, %s)",
        (state, nonce, code_verifier)
    )
    conn.commit()
    cur.close()


def _consume_session(conn, state: str) -> dict:
    """Récupère la session OIDC associée au state, la marque consommée."""
    cur = conn.cursor(dictionary=True)
    cur.execute(
        """SELECT state, nonce, code_verifier, consumed,
                  TIMESTAMPDIFF(SECOND, created_at, NOW()) AS age_seconds
           FROM oidc_sessions WHERE state = %s""",
        (state,)
    )
    row = cur.fetchone()
    if not row:
        cur.close()
        raise HTTPException(400, "État OIDC inconnu (état CSRF invalide)")
    if row["consumed"]:
        cur.close()
        raise HTTPException(400, "État OIDC déjà consommé")
    if row["age_seconds"] is None or row["age_seconds"] > SESSION_TTL_SECONDS:
        cur.close()
        raise HTTPException(400, "État OIDC expiré")
    cur2 = conn.cursor()
    cur2.execute("UPDATE oidc_sessions SET consumed = 1 WHERE state = %s", (state,))
    conn.commit()
    cur2.close()
    cur.close()
    return row


def _verify_id_token(id_token: str, provider: dict, client_id: str,
                     expected_nonce: str) -> dict:
    """Vérifie la signature de l'id_token via JWKS, plus iss / aud / nonce."""
    jwks_uri = provider.get("jwks_uri")
    if not jwks_uri:
        raise HTTPException(500, "Provider OIDC sans jwks_uri (non conforme)")
    jwks = _get_jwks(jwks_uri)

    try:
        header = jose_jwt.get_unverified_header(id_token)
    except Exception as e:
        raise HTTPException(400, f"id_token mal formé : {e}")
    kid = header.get("kid")

    key = None
    for k in jwks.get("keys", []):
        if k.get("kid") == kid:
            key = k
            break
    if key is None and jwks.get("keys"):
        key = jwks["keys"][0]
    if key is None:
        raise HTTPException(400, "Aucune clé JWKS correspondante pour l'id_token")

    issuer = provider.get("issuer")
    try:
        claims = jose_jwt.decode(
            id_token,
            key,
            algorithms=[header.get("alg", "RS256")],
            audience=client_id,
            issuer=issuer,
            options={"verify_at_hash": False},
        )
    except Exception as e:
        raise HTTPException(400, f"Signature id_token invalide : {e}")

    if claims.get("nonce") != expected_nonce:
        raise HTTPException(400, "Nonce id_token invalide (rejeu détecté)")

    return claims


def _extract_claim_values(claims: dict, claim_name: str) -> list[str]:
    """Récupère les valeurs d'un claim — supporte string, liste, ou notation
    pointée pour claims imbriqués (ex 'department.code')."""
    parts = claim_name.split(".")
    val: Any = claims
    for p in parts:
        if not isinstance(val, dict):
            return []
        val = val.get(p)
        if val is None:
            return []
    if isinstance(val, list):
        return [str(v) for v in val if v is not None]
    return [str(val)]


def _resolve_role_from_mappings(conn, claim_values: list[str], default_role: str
                                ) -> tuple[str, dict]:
    """Cherche le premier mapping actif qui matche un des claim_values, dans
    l'ordre de priorité croissante. Retourne (rôle, permissions). Si aucun
    mapping ne matche, retourne (default_role, permissions par défaut)."""
    if not claim_values:
        claim_values = []
    cur = conn.cursor(dictionary=True)
    cur.execute(
        """SELECT qsigb_role, permissions_json FROM oidc_role_mappings
           WHERE actif = 1 AND claim_value IN ({})
           ORDER BY priorite ASC, id ASC LIMIT 1""".format(
            ",".join(["%s"] * len(claim_values)) if claim_values else "NULL"
        ),
        tuple(claim_values) if claim_values else ()
    )
    row = cur.fetchone()
    cur.close()

    if row:
        perms = row["permissions_json"]
        if isinstance(perms, str):
            try:
                perms = json.loads(perms)
            except Exception:
                perms = {}
        return row["qsigb_role"], (perms or {})

    # Fallback : rôle par défaut, permissions par défaut sur les modules de base
    default_perms = {m: True for m in ["catalogage", "circulation", "usagers"]}
    return default_role, default_perms


# ──────────────────────────────────────────────────────────────────────────
# Endpoints
# ──────────────────────────────────────────────────────────────────────────

@router.get("/config")
def oidc_public_config(conn=Depends(get_db)):
    """Configuration publique OIDC (pour le bouton login frontend)."""
    params = _get_oidc_params(conn)
    return {
        "actif": params.get("oidc_actif") == "1",
        "bouton_label": params.get("oidc_bouton_label", "Se connecter avec le SSO"),
    }


@router.get("/health")
def oidc_health(user=Depends(require_admin_general), conn=Depends(get_db)):
    """Diagnostic de la configuration OIDC, accessible aux administrateurs.

    Vérifie l'accessibilité du discovery_url et du jwks_uri du fournisseur,
    contrôle la présence des paramètres minimum, et identifie les capacités
    déclarées par l'IdP (Single Logout, refresh tokens). Permet à un admin
    de valider la configuration avant l'activation effective."""
    params = _get_oidc_params(conn)
    report: dict = {
        "actif": params.get("oidc_actif") == "1",
        "checks": [],
    }

    def add(name: str, ok: bool, detail: str = ""):
        report["checks"].append({"name": name, "ok": ok, "detail": detail})

    required = ["oidc_discovery_url", "oidc_client_id", "oidc_client_secret",
                "oidc_redirect_uri"]
    for k in required:
        v = (params.get(k) or "").strip()
        add(f"paramètre {k}", bool(v),
            "" if v else "vide — à renseigner dans Paramètres généraux")

    discovery_url = (params.get("oidc_discovery_url") or "").strip()
    if discovery_url:
        try:
            r = httpx.get(discovery_url, timeout=8)
            r.raise_for_status()
            cfg = r.json()
            add("discovery accessible", True, f"issuer = {cfg.get('issuer', '?')}")

            for endpoint in ["authorization_endpoint", "token_endpoint",
                             "userinfo_endpoint", "jwks_uri"]:
                add(f"endpoint {endpoint}", bool(cfg.get(endpoint)),
                    cfg.get(endpoint, "absent"))

            add("end_session_endpoint (SLO)",
                bool(cfg.get("end_session_endpoint")),
                cfg.get("end_session_endpoint", "absent — Single Logout indisponible"))

            grants = cfg.get("grant_types_supported", [])
            add("refresh_token supporté",
                "refresh_token" in grants,
                f"grant_types_supported = {grants}")

            jwks_uri = cfg.get("jwks_uri")
            if jwks_uri:
                try:
                    rj = httpx.get(jwks_uri, timeout=8)
                    rj.raise_for_status()
                    keys = rj.json().get("keys", [])
                    add("JWKS accessible", True, f"{len(keys)} clé(s) publiée(s)")
                except Exception as e:
                    add("JWKS accessible", False, str(e)[:200])
        except Exception as e:
            add("discovery accessible", False, str(e)[:200])

    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM oidc_role_mappings WHERE actif = 1")
    n_mappings = cur.fetchone()[0]
    cur.close()
    add("mappings de rôles configurés", n_mappings > 0,
        f"{n_mappings} mapping(s) actif(s) — fallback sur oidc_default_role sinon")

    report["all_ok"] = all(c["ok"] for c in report["checks"])
    return report


@router.get("/login")
def oidc_login(conn=Depends(get_db)):
    """Redirige vers l'IdP OIDC. Génère state, nonce et PKCE, et stocke côté serveur."""
    params = _get_oidc_params(conn)
    if params.get("oidc_actif") != "1":
        raise HTTPException(400, "OIDC non activé")

    discovery_url = params.get("oidc_discovery_url", "")
    if not discovery_url:
        raise HTTPException(500, "URL de découverte OIDC non configurée")

    provider = _get_provider_config(discovery_url)
    auth_endpoint = provider["authorization_endpoint"]

    client_id = params["oidc_client_id"]
    redirect_uri = params["oidc_redirect_uri"]
    scope = params.get("oidc_scope", "openid email profile")

    # Demander offline_access pour obtenir un refresh_token (si activé)
    if params.get("oidc_request_offline_access", "1") == "1":
        if "offline_access" not in scope.split():
            scope = scope + " offline_access"

    state = _b64url(secrets.token_bytes(32))
    nonce = _b64url(secrets.token_bytes(32))
    code_verifier, code_challenge = _make_pkce()

    _store_session(conn, state, nonce, code_verifier)

    qs = urllib.parse.urlencode({
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": scope,
        "state": state,
        "nonce": nonce,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
    })
    return RedirectResponse(url=f"{auth_endpoint}?{qs}")


@router.get("/callback")
def oidc_callback(code: str, state: str = "", conn=Depends(get_db)):
    """Callback OIDC : valide le state, échange le code (avec PKCE), vérifie
    l'id_token (signature, audience, issuer, nonce), crée/match l'utilisateur
    local, retourne un JWT QuadriSIGB."""
    params = _get_oidc_params(conn)
    if params.get("oidc_actif") != "1":
        raise HTTPException(400, "OIDC non activé")

    if not state:
        raise HTTPException(400, "Paramètre state manquant")

    session = _consume_session(conn, state)
    expected_nonce = session["nonce"]
    code_verifier = session["code_verifier"]

    discovery_url = params["oidc_discovery_url"]
    provider = _get_provider_config(discovery_url)
    token_endpoint = provider["token_endpoint"]
    userinfo_endpoint = provider.get("userinfo_endpoint", "")

    client_id = params["oidc_client_id"]

    token_resp = httpx.post(token_endpoint, data={
        "grant_type": "authorization_code",
        "code": code,
        "client_id": client_id,
        "client_secret": params["oidc_client_secret"],
        "redirect_uri": params["oidc_redirect_uri"],
        "code_verifier": code_verifier,
    }, timeout=10)

    if token_resp.status_code != 200:
        raise HTTPException(502, f"Erreur échange de code OIDC : {token_resp.text[:200]}")

    token_data = token_resp.json()
    access_token = token_data.get("access_token")
    id_token = token_data.get("id_token", "")

    if not id_token:
        raise HTTPException(502, "L'IdP n'a pas retourné d'id_token")
    claims = _verify_id_token(id_token, provider, client_id, expected_nonce)

    userinfo: dict = {}
    if userinfo_endpoint and access_token:
        try:
            userinfo_resp = httpx.get(
                userinfo_endpoint,
                headers={"Authorization": f"Bearer {access_token}"},
                timeout=10,
            )
            if userinfo_resp.status_code == 200:
                userinfo = userinfo_resp.json()
        except Exception:
            userinfo = {}
    if not userinfo:
        userinfo = claims

    email = userinfo.get("email", "") or claims.get("email", "")
    nom = userinfo.get("family_name") or userinfo.get("name") or ""
    prenom = userinfo.get("given_name", "")

    if not email:
        raise HTTPException(400, "L'IdP n'a pas retourné d'adresse email")

    # Résolution du rôle/permissions à partir des claims via le mapping
    role_claim = params.get("oidc_role_claim", "groups")
    claim_values = _extract_claim_values(userinfo, role_claim) or _extract_claim_values(claims, role_claim)
    default_role = params.get("oidc_default_role", "user")
    resolved_role, resolved_perms = _resolve_role_from_mappings(conn, claim_values, default_role)
    overwrite_on_login = params.get("oidc_overwrite_roles_on_login", "1") == "1"

    cur = conn.cursor()
    cur.execute(
        "SELECT id, login, nom, prenom, role, permissions, actif, site_defaut_id "
        "FROM utilisateurs WHERE email=%s",
        (email,)
    )
    row = cur.fetchone()

    if row:
        if not row[6]:
            cur.close()
            raise HTTPException(403, "Compte désactivé")
        user_id, login, u_nom, u_prenom, role, perms_json, _, site_defaut_id = row
        # Synchronisation rôle/permissions à chaque login si activé
        if overwrite_on_login and (role != resolved_role or
                                   _perms_to_dict(perms_json) != resolved_perms):
            cur.execute(
                "UPDATE utilisateurs SET role=%s, permissions=%s WHERE id=%s",
                (resolved_role, json.dumps(resolved_perms), user_id)
            )
            conn.commit()
            role = resolved_role
            perms_json = json.dumps(resolved_perms)
    elif params.get("oidc_auto_create_user") == "1":
        login = email.split("@")[0]
        cur.execute("SELECT id FROM utilisateurs WHERE login=%s", (login,))
        if cur.fetchone():
            login = email
        from auth import hash_password
        random_pw = hash_password(secrets.token_hex(16))
        cur.execute(
            "INSERT INTO utilisateurs (login, email, nom, prenom, password_hash, role, permissions, actif) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,1)",
            (login, email, nom or login, prenom or "", random_pw,
             resolved_role, json.dumps(resolved_perms))
        )
        user_id = cur.lastrowid
        role = resolved_role
        perms_json = json.dumps(resolved_perms)
        u_nom = nom or login
        u_prenom = prenom or ""
        site_defaut_id = None
        conn.commit()
    else:
        cur.close()
        raise HTTPException(403, "Aucun compte correspondant et la création automatique est désactivée")

    cur.close()

    # Stocker le refresh_token côté serveur si l'IdP en a fourni un
    refresh_token = token_data.get("refresh_token")
    if refresh_token:
        cur = conn.cursor()
        cur.execute(
            """INSERT INTO oidc_user_tokens (user_id, refresh_token)
               VALUES (%s, %s)
               ON DUPLICATE KEY UPDATE refresh_token = VALUES(refresh_token)""",
            (user_id, refresh_token)
        )
        conn.commit()
        cur.close()

    jwt_token = create_token({
        "sub": str(user_id),
        "login": login,
        "role": role,
        "permissions": _perms_to_dict(perms_json),
        "nom": u_nom,
        "prenom": u_prenom,
        "site_defaut_id": site_defaut_id,
    })

    return RedirectResponse(url=f"/login?oidc_token={jwt_token}")


@router.get("/logout")
def oidc_logout(redirect: str = "", conn=Depends(get_db)):
    """Single Logout : redirige vers l'IdP pour terminer la session.

    L'IdP redirigera ensuite vers post_logout_redirect_uri (par défaut la
    page de login QuadriSIGB). Si l'IdP n'expose pas de end_session_endpoint
    ou si OIDC est désactivé, redirige directement vers la page de login.
    """
    if not redirections.cible_admise(redirect, redirections.origines_declarees(conn)):
        redirect = ""
    fallback = redirect or "/login"
    params = _get_oidc_params(conn)
    if params.get("oidc_actif") != "1":
        return RedirectResponse(url=fallback)

    discovery_url = params.get("oidc_discovery_url", "")
    if not discovery_url:
        return RedirectResponse(url=fallback)

    try:
        provider = _get_provider_config(discovery_url)
    except Exception:
        return RedirectResponse(url=fallback)

    end_session = provider.get("end_session_endpoint", "")
    if not end_session:
        return RedirectResponse(url=fallback)

    public_base = (os.getenv("PUBLIC_BASE_URL") or "").rstrip("/")
    post_logout = redirect or (f"{public_base}/login" if public_base else "/login")

    qs = urllib.parse.urlencode({
        "post_logout_redirect_uri": post_logout,
        "client_id": params.get("oidc_client_id", ""),
    })
    return RedirectResponse(url=f"{end_session}?{qs}")


# ──────────────────────────────────────────────────────────────────────────
# Refresh tokens
# ──────────────────────────────────────────────────────────────────────────

class RefreshIn(BaseModel):
    token: str


@router.post("/refresh")
def oidc_refresh(payload: RefreshIn, conn=Depends(get_db)):
    """Rafraîchit le JWT QuadriSIGB sans nouveau passage utilisateur par l'IdP.

    Contrôle le JWT QuadriSIGB envoyé comme toute identité d'agent (signature, type, expiration,
    compte ouvert), avant tout le reste et que l'OIDC soit actif ou non. Récupère le
    refresh_token côté serveur, l'échange avec l'IdP, resynchronise rôle et
    permissions via le mapping si les claims ont évolué, retourne un nouveau
    JWT QuadriSIGB. Si l'IdP rejette le refresh, le refresh_token est purgé
    et le client doit re-login complet.
    """
    user_id = int(profil_agent(payload.token, conn)["sub"])

    params = _get_oidc_params(conn)
    if params.get("oidc_actif") != "1":
        raise HTTPException(400, "OIDC non activé")

    cur = conn.cursor()
    cur.execute("SELECT refresh_token FROM oidc_user_tokens WHERE user_id=%s", (user_id,))
    row = cur.fetchone()
    cur.close()
    if not row:
        raise HTTPException(401, "Aucun refresh_token stocké pour cet utilisateur")
    refresh_token = row[0]

    discovery_url = params["oidc_discovery_url"]
    provider = _get_provider_config(discovery_url)
    token_endpoint = provider["token_endpoint"]

    token_resp = httpx.post(token_endpoint, data={
        "grant_type": "refresh_token",
        "refresh_token": refresh_token,
        "client_id": params["oidc_client_id"],
        "client_secret": params["oidc_client_secret"],
    }, timeout=10)

    if token_resp.status_code != 200:
        cur = conn.cursor()
        cur.execute("DELETE FROM oidc_user_tokens WHERE user_id=%s", (user_id,))
        conn.commit()
        cur.close()
        raise HTTPException(401, "Refresh refusé par l'IdP, re-login nécessaire")

    token_data = token_resp.json()
    new_refresh = token_data.get("refresh_token")
    if new_refresh and new_refresh != refresh_token:
        cur = conn.cursor()
        cur.execute(
            "UPDATE oidc_user_tokens SET refresh_token=%s WHERE user_id=%s",
            (new_refresh, user_id)
        )
        conn.commit()
        cur.close()

    # Récupérer userinfo pour resync rôle si demandé
    access_token = token_data.get("access_token", "")
    userinfo: dict = {}
    userinfo_endpoint = provider.get("userinfo_endpoint", "")
    if userinfo_endpoint and access_token:
        try:
            r = httpx.get(
                userinfo_endpoint,
                headers={"Authorization": f"Bearer {access_token}"},
                timeout=10
            )
            if r.status_code == 200:
                userinfo = r.json()
        except Exception:
            userinfo = {}

    cur = conn.cursor()
    cur.execute(
        "SELECT login, nom, prenom, role, permissions, actif, site_defaut_id "
        "FROM utilisateurs WHERE id=%s",
        (user_id,)
    )
    row = cur.fetchone()
    if not row:
        cur.close()
        raise HTTPException(401, "Utilisateur introuvable")
    if not row[5]:
        cur.close()
        raise HTTPException(403, "Compte désactivé")
    login, u_nom, u_prenom, role, perms_json, _, site_defaut_id = row

    overwrite = params.get("oidc_overwrite_roles_on_login", "1") == "1"
    if userinfo and overwrite:
        role_claim = params.get("oidc_role_claim", "groups")
        claim_values = _extract_claim_values(userinfo, role_claim)
        default_role = params.get("oidc_default_role", "user")
        resolved_role, resolved_perms = _resolve_role_from_mappings(conn, claim_values, default_role)
        if role != resolved_role or _perms_to_dict(perms_json) != resolved_perms:
            cur.execute(
                "UPDATE utilisateurs SET role=%s, permissions=%s WHERE id=%s",
                (resolved_role, json.dumps(resolved_perms), user_id)
            )
            conn.commit()
            role = resolved_role
            perms_json = json.dumps(resolved_perms)
    cur.close()

    new_jwt = create_token({
        "sub": str(user_id),
        "login": login,
        "role": role,
        "permissions": _perms_to_dict(perms_json),
        "nom": u_nom,
        "prenom": u_prenom,
        "site_defaut_id": site_defaut_id,
    })
    return {"token": new_jwt}


@router.delete("/refresh")
def oidc_revoke_refresh(user=Depends(get_current_user), conn=Depends(get_db)):
    """Supprime le refresh_token côté serveur pour l'utilisateur courant.
    Appelé par le frontend juste avant un logout SSO."""
    sub = str(user.get("sub", "")) if isinstance(user, dict) else ""
    if not sub.isdigit():
        return {"ok": True}
    user_id = int(sub)
    cur = conn.cursor()
    cur.execute("DELETE FROM oidc_user_tokens WHERE user_id=%s", (user_id,))
    conn.commit()
    cur.close()
    return {"ok": True}


def _perms_to_dict(perms_json) -> dict:
    if isinstance(perms_json, dict):
        return perms_json
    if isinstance(perms_json, str):
        try:
            return json.loads(perms_json)
        except Exception:
            return {}
    return {}


# ──────────────────────────────────────────────────────────────────────────
# Endpoints CRUD admin pour les mappings de rôles
# ──────────────────────────────────────────────────────────────────────────

class RoleMappingIn(BaseModel):
    claim_value: str
    qsigb_role: str
    permissions: dict
    priorite: int = 100
    description: Optional[str] = None
    actif: bool = True


@router.get("/mappings")
def list_role_mappings(user=Depends(require_admin_general), conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT id, claim_value, qsigb_role, permissions_json, priorite, "
        "description, actif, created_at, updated_at "
        "FROM oidc_role_mappings ORDER BY priorite ASC, id ASC"
    )
    rows = cur.fetchall()
    cur.close()
    for r in rows:
        if isinstance(r.get("permissions_json"), str):
            try:
                r["permissions"] = json.loads(r["permissions_json"])
            except Exception:
                r["permissions"] = {}
        else:
            r["permissions"] = r.get("permissions_json") or {}
        r.pop("permissions_json", None)
        r["actif"] = bool(r.get("actif"))
    return rows


@router.post("/mappings")
def create_role_mapping(payload: RoleMappingIn,
                        user=Depends(require_admin_general),
                        conn=Depends(get_db)):
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO oidc_role_mappings "
        "(claim_value, qsigb_role, permissions_json, priorite, description, actif) "
        "VALUES (%s, %s, %s, %s, %s, %s)",
        (payload.claim_value, payload.qsigb_role, json.dumps(payload.permissions),
         payload.priorite, payload.description, 1 if payload.actif else 0)
    )
    new_id = cur.lastrowid
    conn.commit()
    cur.close()
    return {"id": new_id}


@router.put("/mappings/{mapping_id}")
def update_role_mapping(mapping_id: int, payload: RoleMappingIn,
                        user=Depends(require_admin_general),
                        conn=Depends(get_db)):
    cur = conn.cursor()
    cur.execute(
        "UPDATE oidc_role_mappings SET claim_value=%s, qsigb_role=%s, "
        "permissions_json=%s, priorite=%s, description=%s, actif=%s WHERE id=%s",
        (payload.claim_value, payload.qsigb_role, json.dumps(payload.permissions),
         payload.priorite, payload.description, 1 if payload.actif else 0, mapping_id)
    )
    if cur.rowcount == 0:
        cur.close()
        raise HTTPException(404, "Mapping introuvable")
    conn.commit()
    cur.close()
    return {"ok": True}


@router.delete("/mappings/{mapping_id}")
def delete_role_mapping(mapping_id: int,
                        user=Depends(require_admin_general),
                        conn=Depends(get_db)):
    cur = conn.cursor()
    cur.execute("DELETE FROM oidc_role_mappings WHERE id=%s", (mapping_id,))
    if cur.rowcount == 0:
        cur.close()
        raise HTTPException(404, "Mapping introuvable")
    conn.commit()
    cur.close()
    return {"ok": True}
