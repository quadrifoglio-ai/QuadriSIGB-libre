"""
CRUD utilisateurs pro + endpoint login.
"""
import json
import os
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordRequestForm
from services import rate_limit as rl
from services import audit_service
from services.habilitations import normaliser_sites
from services import perimetre
from pydantic import BaseModel, EmailStr
from typing import List, Optional
from db import get_db
from auth import (
    hash_password, verify_password, create_token,
    get_current_user, require_admin_general, MODULES,
    validate_password_strength, oublier_compte,
)

# Verrouillage de compte après échecs d'authentification répétés.
# Le verrouillage par compte s'ajoute au rate-limit par IP existant, il ne le
# remplace pas. Paramétrable par variable d'environnement.
VERROU_SEUIL_ECHECS = int(os.getenv("VERROU_SEUIL_ECHECS", "10"))
VERROU_DUREE_MINUTES = int(os.getenv("VERROU_DUREE_MINUTES", "15"))
# Essais de code admis sur une même session TOTP. Le dernier échec la détruit : il faut alors
# représenter le mot de passe, qui compte à son tour contre le verrou du compte.
TOTP_ESSAIS_PAR_SESSION = int(os.getenv("TOTP_ESSAIS_PAR_SESSION", "5"))

router = APIRouter(prefix="/api/auth", tags=["auth"])
admin_router = APIRouter(prefix="/api/admin/users", tags=["admin-users"])


# ── Schemas ───────────────────────────────────────────────────────────────────

class UserCreate(BaseModel):
    login: str
    email: str
    nom: str
    prenom: str
    password: str
    role: str = "user"           # admin_general | user
    permissions: dict = {}       # {"catalogage": True, "circulation": False, ...}
    site_defaut_id: Optional[int] = None
    date_expiration_acces: Optional[str] = None   # YYYY-MM-DD, None = sans limite
    # Bibliothèques auxquelles le compte donne accès ; la liste vide vaut « tout le réseau ».
    sites_access: List[int] = []

class UserUpdate(BaseModel):
    email: Optional[str] = None
    nom: Optional[str] = None
    prenom: Optional[str] = None
    password: Optional[str] = None
    role: Optional[str] = None
    permissions: Optional[dict] = None
    actif: Optional[bool] = None
    site_defaut_id: Optional[int] = None
    date_expiration_acces: Optional[str] = None   # "" pour retirer la limite
    sites_access: Optional[List[int]] = None

class UserOut(BaseModel):
    id: int
    login: str
    email: str
    nom: str
    prenom: str
    role: str
    permissions: dict
    actif: bool
    site_defaut_id: Optional[int] = None
    date_expiration_acces: Optional[str] = None
    sites_access: List[int] = []
    totp_actif: bool = False


# ── Helpers DB ────────────────────────────────────────────────────────────────

def _row_to_user(row) -> UserOut:
    return UserOut(
        id=row[0], login=row[1], email=row[2],
        nom=row[3], prenom=row[4], role=row[5],
        permissions=json.loads(row[6] or "{}"),
        actif=bool(row[7]),
        site_defaut_id=row[8] if len(row) > 8 else None,
        date_expiration_acces=(str(row[9]) if len(row) > 9 and row[9] else None),
        sites_access=(perimetre.normaliser(row[10]) if len(row) > 10 else []),
        totp_actif=bool(row[11]) if len(row) > 11 else False,
    )

def _get_by_id(cur, user_id: int):
    """Même ligne que `_get_by_login`, retrouvée par l'identifiant numérique du compte."""
    cur.execute(
        "SELECT id, login, email, nom, prenom, role, permissions, actif, password_hash, site_defaut_id, "
        "date_expiration_acces, echecs_login, verrou_jusqu_a "
        "FROM utilisateurs WHERE id=%s",
        (user_id,)
    )
    return cur.fetchone()


def _get_by_login(cur, login: str):
    cur.execute(
        "SELECT id, login, email, nom, prenom, role, permissions, actif, password_hash, site_defaut_id, "
        "date_expiration_acces, echecs_login, verrou_jusqu_a "
        "FROM utilisateurs WHERE login=%s",
        (login,)
    )
    return cur.fetchone()


def _acteur_id(current: dict):
    """Renvoie l'id numérique de l'acteur (depuis le JWT staff) ou None.
    Les jetons de clé API portent un sub non numérique (apikey:<n>)."""
    sub = (current or {}).get("sub")
    try:
        return int(sub)
    except (TypeError, ValueError):
        return None


def _reset_echecs(conn, user_id: int):
    """Remet à zéro le compteur d'échecs et lève le verrou (login réussi)."""
    cur = conn.cursor()
    cur.execute(
        "UPDATE utilisateurs SET echecs_login=0, verrou_jusqu_a=NULL WHERE id=%s",
        (user_id,),
    )
    conn.commit()
    cur.close()


def _enregistrer_echec(conn, user_id: int, echecs_actuels: int) -> bool:
    """Incrémente le compteur d'échecs et verrouille le compte si le seuil est
    atteint. L'écriture est committée AVANT toute levée d'exception par
    l'appelant (sinon la fermeture de connexion perdrait la mise à jour).
    Renvoie True si le verrouillage vient d'être déclenché."""
    nouveaux = (echecs_actuels or 0) + 1
    cur = conn.cursor()
    if nouveaux >= VERROU_SEUIL_ECHECS:
        verrou = datetime.now() + timedelta(minutes=VERROU_DUREE_MINUTES)
        cur.execute(
            "UPDATE utilisateurs SET echecs_login=%s, verrou_jusqu_a=%s WHERE id=%s",
            (nouveaux, verrou, user_id),
        )
        conn.commit()
        cur.close()
        return True
    cur.execute(
        "UPDATE utilisateurs SET echecs_login=%s WHERE id=%s",
        (nouveaux, user_id),
    )
    conn.commit()
    cur.close()
    return False


def _acces_expire(row, idx: int) -> bool:
    """True si la date d'expiration d'accès (colonne idx) est dépassée."""
    from datetime import date as _date
    exp = row[idx] if len(row) > idx else None
    if not exp:
        return False
    try:
        d = exp if isinstance(exp, _date) else None
    except Exception:
        d = None
    return bool(d) and d < _date.today()


# ── Auth ──────────────────────────────────────────────────────────────────────

def _build_staff_token(row) -> str:
    return create_token({
        "sub": str(row[0]),
        "login": row[1],
        "role": row[5],
        "permissions": json.loads(row[6] or "{}"),
        "nom": row[3],
        "prenom": row[4],
        "site_defaut_id": row[9] if len(row) > 9 else None,
    })


def refuser_si_verrouille(row, ip, porte: str = "locale", mot_de_passe_valide=None) -> None:
    """Refus commun à toutes les portes : pendant le verrou, la réponse ne dépend de rien d'autre.

    Elle ne dépend ni du mot de passe ni de l'annuaire, qui n'est même pas contacté : une réponse
    différente laisserait deviner le mot de passe malgré le verrou. Le journal garde le détail.
    """
    verrou = row[12] if row is not None and len(row) > 12 else None
    if not (verrou and verrou > datetime.now()):
        return
    details = {"verrou_jusqu_a": str(verrou), "porte": porte}
    if mot_de_passe_valide is not None:
        details["mot_de_passe_valide"] = mot_de_passe_valide
    audit_service.journaliser(row[1], "auth.login.verrou", cible=row[1], acteur_id=row[0], ip=ip, details=details)
    raise HTTPException(
        status_code=403,
        detail="Compte temporairement verrouillé après plusieurs tentatives "
               "infructueuses. Réessayez plus tard.",
    )


def controler_premier_facteur(conn, row, mot_de_passe: str, ip) -> None:
    """Contrôle commun aux deux portes de connexion d'un agent : verrou, mot de passe, compteur
    d'échecs, compte désactivé, date d'expiration et journal. `row` vient de `_get_by_login`.
    Rend la main si le premier facteur tient, lève HTTPException sinon."""
    user_id, login_nom = row[0], row[1]
    pwd_ok = verify_password(mot_de_passe, row[8])
    refuser_si_verrouille(row, ip, "locale", mot_de_passe_valide=pwd_ok)

    # Mot de passe invalide : on incrémente le compteur (commit AVANT l'exception)
    # et on verrouille éventuellement le compte.
    if not pwd_ok:
        vient_de_verrouiller = _enregistrer_echec(conn, user_id, row[11] if len(row) > 11 else 0)
        audit_service.journaliser(login_nom, "auth.login.echec",
                                  cible=login_nom, acteur_id=user_id, ip=ip,
                                  details={"motif": "mot de passe invalide"})
        if vient_de_verrouiller:
            audit_service.journaliser(login_nom, "auth.verrou",
                                      cible=login_nom, acteur_id=user_id, ip=ip,
                                      details={"seuil": VERROU_SEUIL_ECHECS,
                                               "duree_minutes": VERROU_DUREE_MINUTES})
        raise HTTPException(status_code=401, detail="Identifiants incorrects")

    if not row[7]:
        audit_service.journaliser(login_nom, "auth.login.echec",
                                  cible=login_nom, acteur_id=user_id, ip=ip,
                                  details={"motif": "compte désactivé"})
        raise HTTPException(status_code=403, detail="Compte desactive")
    if _acces_expire(row, 10):
        audit_service.journaliser(login_nom, "auth.login.echec",
                                  cible=login_nom, acteur_id=user_id, ip=ip,
                                  details={"motif": "accès expiré"})
        raise HTTPException(status_code=403, detail="Accès expiré")

    # Premier facteur validé : on remet le compteur d'échecs à zéro.
    _reset_echecs(conn, user_id)
    audit_service.journaliser(login_nom, "auth.login.ok",
                              cible=login_nom, acteur_id=user_id, ip=ip)


def _origine_du_compte(conn, user_id: int) -> tuple:
    """(origine, identifiant immuable de l'annuaire) du compte : « local » pour un compte créé dans le SIGB."""
    cur = conn.cursor()
    cur.execute("SELECT origine_authentification, ldap_uid FROM utilisateurs WHERE id=%s", (user_id,))
    ligne = cur.fetchone()
    cur.close()
    return (ligne[0] or "local", ligne[1]) if ligne else ("local", None)


def _synchroniser_compte_annuaire(conn, cfg: dict, row, personne: dict, mot_de_passe: str, ip):
    """Crée ou met à jour le compte local d'une personne authentifiée par l'annuaire.

    Les droits viennent du profil nommé qui correspond à ses groupes. Le compte local reste
    la seule source que lit le reste du produit. Rend la ligne `_get_by_login` à jour.
    """
    from services import annuaire_ldap as annuaire
    profil = annuaire.profil_des_groupes(conn, personne["groupes"], cfg.get("ldap_profil_defaut") or "")
    if profil is None:
        audit_service.journaliser(personne["login"], "auth.ldap.echec", cible=personne["login"], ip=ip,
                                  details={"motif": "aucun profil ne correspond aux groupes",
                                           "groupes": personne["groupes"][:20]})
        raise HTTPException(status_code=403, detail="Votre compte d'annuaire n'est rattaché à aucun profil du SIGB.")
    # Le dernier mot de passe accepté n'est gardé que si le repli est admis : sinon le compte
    # porte une empreinte que personne ne connaît et ne s'ouvre que par l'annuaire.
    empreinte = hash_password(mot_de_passe) if cfg.get("ldap_repli_injoignable") == "1" else annuaire.hash_inutilisable()
    uid, dn = personne["uid"], personne["dn"][:500]
    nom = (personne["nom"] or personne["login"])[:100]
    prenom = (personne["prenom"] or "")[:100]
    email = (personne["email"] or "")[:150]
    cur = conn.cursor()
    if row is None:
        if cfg.get("ldap_creer_comptes") != "1":
            cur.close()
            audit_service.journaliser(personne["login"], "auth.ldap.echec", cible=personne["login"], ip=ip,
                                      details={"motif": "création de compte désactivée"})
            raise HTTPException(status_code=403, detail="Aucun compte du SIGB ne correspond à cette personne.")
        try:
            cur.execute(
                "INSERT INTO utilisateurs (login, email, nom, prenom, password_hash, role, permissions, sites_access, "
                "profil_id, actif, origine_authentification, ldap_uid, ldap_dn, ldap_synchro_le) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,1,'ldap',%s,%s,NOW())",
                (personne["login"], email, nom, prenom, empreinte, profil["role"],
                 json.dumps(profil["permissions"]), json.dumps(profil["sites_access"]), profil["id"], uid, dn))
        except Exception:
            # Identifiant ou login déjà pris par une connexion concurrente : aucun partage de compte.
            conn.rollback()
            cur.close()
            raise HTTPException(status_code=401, detail="Identifiants incorrects")
        nouvel_id = cur.lastrowid
        conn.commit()
        audit_service.journaliser(personne["login"], "auth.ldap.creation", cible=personne["login"], acteur_id=nouvel_id,
                                  ip=ip, details={"profil": profil["code"], "dn": personne["dn"]})
    else:
        # L'identifiant ne se pose que sur un compte qui n'en porte aucun ; la condition de la
        # requête le garantit même face à une connexion concurrente.
        if not annuaire.lier_fiche(cur, "utilisateurs", row[0], uid, dn):
            conn.rollback()
            cur.close()
            audit_service.journaliser(personne["login"], "auth.ldap.echec", cible=personne["login"], acteur_id=row[0],
                                      ip=ip, details={"motif": "compte lié à un autre identifiant de l'annuaire"})
            raise HTTPException(status_code=401, detail="Identifiants incorrects")
        cur.execute("UPDATE utilisateurs SET email=%s, nom=%s, prenom=%s, password_hash=%s, "
                    "origine_authentification='ldap', ldap_synchro_le=NOW() WHERE id=%s",
                    (email or row[2], nom, prenom or row[4], empreinte, row[0]))
        if cfg.get("ldap_maj_droits") == "1":
            cur.execute("UPDATE utilisateurs SET role=%s, permissions=%s, sites_access=%s, profil_id=%s WHERE id=%s",
                        (profil["role"], json.dumps(profil["permissions"]), json.dumps(profil["sites_access"]),
                         profil["id"], row[0]))
        nouvel_id = row[0]
        conn.commit()
        oublier_compte(row[0])
        audit_service.journaliser(personne["login"], "auth.ldap.mise_a_jour", cible=personne["login"], acteur_id=row[0],
                                  ip=ip, details={"profil": profil["code"], "droits_recopies": cfg.get("ldap_maj_droits") == "1"})
    cur.close()
    # La ligne rendue est celle que l'on vient d'écrire, jamais une autre retrouvée par identifiant.
    cur = conn.cursor()
    ligne = _get_by_id(cur, nouvel_id)
    cur.close()
    return ligne


def premier_facteur_agent(conn, identifiant: str, mot_de_passe: str, ip):
    """Contrôle du premier facteur d'un agent, par l'annuaire quand il est actif, sinon local.

    Rend la ligne `_get_by_login` du compte qui s'ouvre ; lève HTTPException sinon. Les deux
    portes de connexion, l'espace professionnel et la connexion unifiée du portail, passent ici.
    """
    from services import annuaire_ldap as annuaire
    cur = conn.cursor()
    row = _get_by_login(cur, identifiant)
    cur.close()
    cfg = annuaire.reglages(conn) if annuaire_actif(conn) else None

    if cfg is None or (row and row[8] and _origine_du_compte(conn, row[0])[0] == "local"
                       and cfg.get("ldap_comptes_locaux") == "1"):
        # Compte inconnu ou sans mot de passe : message générique, on ne révèle pas si le login existe.
        if not row or not row[8]:
            audit_service.journaliser(identifiant, "auth.login.echec", cible=identifiant, ip=ip,
                                      details={"motif": "compte inconnu"})
            raise HTTPException(status_code=401, detail="Identifiants incorrects")
        controler_premier_facteur(conn, row, mot_de_passe, ip)
        return row

    # Annuaire actif. Un mot de passe vide produirait une liaison anonyme : refus immédiat.
    if not mot_de_passe:
        audit_service.journaliser(identifiant, "auth.ldap.echec", cible=identifiant, ip=ip,
                                  details={"motif": "mot de passe vide"})
        raise HTTPException(status_code=401, detail="Identifiants incorrects")
    # Les essais sur un identifiant que la base ne connaît pas encore sont bornés à part :
    # le verrou du compte local n'existe pas avant la première connexion.
    cle_essais = f"ldap:{identifiant.strip().lower()}"
    rl.refuser_si_echecs(cle_essais, VERROU_SEUIL_ECHECS, VERROU_DUREE_MINUTES * 60)
    # Compte local verrouillé : refus immédiat, l'annuaire n'est pas contacté.
    refuser_si_verrouille(row, ip, "annuaire")
    try:
        personne = annuaire.authentifier(cfg, identifiant, mot_de_passe)
    except annuaire.AnnuaireErreur as e:
        if e.nature in ("injoignable", "configuration"):
            audit_service.journaliser(identifiant, "auth.ldap.injoignable", cible=identifiant, ip=ip,
                                      details={"motif": e.message})
            # Le repli ne vaut que pour un compte déjà rattaché à l'annuaire : un compte local
            # garde sa propre règle, que la panne ne doit pas contourner.
            if (cfg.get("ldap_repli_injoignable") == "1" and row and row[8]
                    and _origine_du_compte(conn, row[0])[0] == "ldap" and _origine_du_compte(conn, row[0])[1]):
                audit_service.journaliser(identifiant, "auth.ldap.repli", cible=identifiant, acteur_id=row[0], ip=ip)
                controler_premier_facteur(conn, row, mot_de_passe, ip)
                return row
            raise HTTPException(status_code=503, detail="Annuaire injoignable : connexion impossible pour le moment.")
        if e.nature == "sans_identifiant":
            audit_service.journaliser(identifiant, "auth.ldap.echec", cible=identifiant, ip=ip,
                                      details={"motif": e.message})
            raise HTTPException(status_code=403, detail="L'annuaire ne fournit pas l'identifiant qui rattache votre compte.")
        if row:
            vient_de_verrouiller = _enregistrer_echec(conn, row[0], row[11] if len(row) > 11 else 0)
            if vient_de_verrouiller:
                audit_service.journaliser(row[1], "auth.verrou", cible=row[1], acteur_id=row[0], ip=ip,
                                          details={"seuil": VERROU_SEUIL_ECHECS, "duree_minutes": VERROU_DUREE_MINUTES})
        rl.noter_echec(cle_essais)
        audit_service.journaliser(identifiant, "auth.ldap.echec", cible=identifiant, ip=ip,
                                  details={"motif": e.message, "nature": e.nature})
        raise HTTPException(status_code=401, detail="Identifiants incorrects")

    # Mot de passe vérifié par l'annuaire. Le compte se retrouve par la règle commune aux agents
    # et aux lecteurs (`annuaire_ldap.fiche_rattachee`) : l'identifiant immuable d'abord ; à
    # défaut, le compte de même identifiant de connexion, s'il n'a jamais été lié et si
    # l'administrateur admet le rattachement.
    if len(personne["login"]) > 50:
        audit_service.journaliser(identifiant, "auth.ldap.echec", cible=identifiant, ip=ip,
                                  details={"motif": "identifiant trop long pour le SIGB", "dn": personne["dn"]})
        raise HTTPException(status_code=403, detail="Votre identifiant d'annuaire est trop long pour le SIGB.")
    cur = conn.cursor()
    homonyme = _get_by_login(cur, personne["login"])
    candidates = [homonyme[0]] if homonyme and cfg.get("ldap_rattacher_existants") == "1" else []
    try:
        fiche_id, _a_lier = annuaire.fiche_rattachee(cur, "utilisateurs", personne["uid"], candidates)
    except annuaire.RefusRattachement as refus:
        cur.close()
        audit_service.journaliser(identifiant, "auth.ldap.echec", cible=identifiant, acteur_id=refus.fiche_id, ip=ip,
                                  details={"motif": refus.motif, "dn": personne["dn"]})
        raise HTTPException(status_code=401, detail="Identifiants incorrects")
    if fiche_id is None and homonyme:
        # Un compte porte déjà cet identifiant de connexion sans être rattachable : on ne crée
        # pas de second compte du même nom, et on ne reprend pas celui-ci.
        cur.close()
        audit_service.journaliser(identifiant, "auth.ldap.echec", cible=identifiant, acteur_id=homonyme[0], ip=ip,
                                  details={"motif": "compte de même identifiant non rattaché à l'annuaire",
                                           "dn": personne["dn"]})
        raise HTTPException(status_code=401, detail="Identifiants incorrects")
    row = _get_by_id(cur, fiche_id) if fiche_id else None
    cur.close()
    if row:
        refuser_si_verrouille(row, ip, "annuaire")
    row = _synchroniser_compte_annuaire(conn, cfg, row, personne, mot_de_passe, ip)
    if not row[7]:
        audit_service.journaliser(row[1], "auth.login.echec", cible=row[1], acteur_id=row[0], ip=ip,
                                  details={"motif": "compte désactivé", "porte": "annuaire"})
        raise HTTPException(status_code=403, detail="Compte desactive")
    if _acces_expire(row, 10):
        audit_service.journaliser(row[1], "auth.login.echec", cible=row[1], acteur_id=row[0], ip=ip,
                                  details={"motif": "accès expiré", "porte": "annuaire"})
        raise HTTPException(status_code=403, detail="Accès expiré")
    _reset_echecs(conn, row[0])
    audit_service.journaliser(row[1], "auth.ldap.ok", cible=row[1], acteur_id=row[0], ip=ip,
                              details={"dn": personne["dn"]})
    audit_service.journaliser(row[1], "auth.login.ok", cible=row[1], acteur_id=row[0], ip=ip,
                              details={"porte": "annuaire"})
    return row


def annuaire_actif(conn) -> bool:
    cur = conn.cursor()
    try:
        cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='ldap_actif'")
        ligne = cur.fetchone()
    finally:
        cur.close()
    return bool(ligne and ligne[0] == "1")


@router.post("/login")
def login(request: Request, form: OAuth2PasswordRequestForm = Depends(),
          conn=Depends(get_db), _rl=rl.auth_login):
    ip = audit_service.client_ip(request)
    row = premier_facteur_agent(conn, form.username, form.password, ip)
    user_id, login_nom = row[0], row[1]

    # ── Deuxième facteur (MFA) ──
    # Politique FAIL-CLOSED : si un second facteur est requis pour ce compte et
    # qu'il ne peut pas être établi, l'authentification est REFUSÉE (aucun JWT
    # délivré) et l'incident est journalisé. On ne dégrade JAMAIS vers « pas de
    # MFA » par un repli silencieux.
    #
    # Priorité au TOTP applicatif (possession d'un appareil, plus fort que le
    # mail) lorsqu'il est activé pour le compte ; à défaut, OTP par mail si la
    # MFA staff est activée globalement.
    from services import mfa_service, second_facteur
    from services import totp_service

    try:
        totp_actif = totp_service.is_totp_active(conn, user_id)
        exigence = second_facteur.exigence(conn, row[5], row[6])
    except Exception as e:
        # État MFA indéterminé (module/schéma défaillant) → refus, pas de repli.
        audit_service.journaliser(login_nom, "auth.mfa.echec", cible=login_nom,
                                  acteur_id=user_id, ip=ip,
                                  details={"motif": "état MFA indéterminé",
                                           "erreur": type(e).__name__})
        raise HTTPException(status_code=503,
                            detail="Vérification renforcée indisponible — connexion refusée")

    if totp_actif:
        try:
            session_id = totp_service.creer_session_login(conn, user_id)
        except Exception as e:
            audit_service.journaliser(login_nom, "auth.mfa.echec", cible=login_nom,
                                      acteur_id=user_id, ip=ip,
                                      details={"motif": "session TOTP non créée",
                                               "erreur": type(e).__name__})
            raise HTTPException(status_code=503,
                                detail="Vérification renforcée indisponible — connexion refusée")
        return {"otp_required": True, "session_id": session_id, "methode": "totp"}

    if exigence == second_facteur.TOTP:
        # La politique impose l'application d'authentification et le compte n'en a pas encore :
        # le mot de passe seul n'ouvre rien, il ouvre l'enrôlement.
        try:
            session_id = totp_service.creer_session_login(conn, user_id)
        except Exception as e:
            audit_service.journaliser(login_nom, "auth.mfa.echec", cible=login_nom,
                                      acteur_id=user_id, ip=ip,
                                      details={"motif": "session d'enrôlement non créée",
                                               "erreur": type(e).__name__})
            raise HTTPException(status_code=503,
                                detail="Vérification renforcée indisponible — connexion refusée")
        return {"otp_required": False, "enrolement_requis": True, "session_id": session_id}

    if exigence == second_facteur.COURRIEL:
        email = row[2]  # utilisateurs.email
        if not email:
            audit_service.journaliser(login_nom, "auth.mfa.echec", cible=login_nom,
                                      acteur_id=user_id, ip=ip,
                                      details={"motif": "MFA mail requise sans email configuré"})
            raise HTTPException(status_code=403,
                                detail="MFA activé mais aucun email configuré pour ce compte")
        try:
            issued = mfa_service.generate_and_send(
                conn, scope="staff", user_id=user_id, email=email,
                subject="QuadriSIGB — Code de vérification",
            )
        except Exception as e:
            audit_service.journaliser(login_nom, "auth.mfa.echec", cible=login_nom,
                                      acteur_id=user_id, ip=ip,
                                      details={"motif": "émission OTP mail échouée",
                                               "erreur": type(e).__name__})
            raise HTTPException(status_code=503,
                                detail="Vérification renforcée indisponible — connexion refusée")
        return {
            "otp_required": True,
            "session_id": issued["session_id"],
            "otp_target": issued["otp_target"],
            "expires_in_minutes": issued["expires_in_minutes"],
            "methode": "email",
        }

    # Aucun second facteur requis pour ce compte.
    return {"access_token": _build_staff_token(row), "token_type": "bearer"}


class VerifyOtpIn(BaseModel):
    session_id: str
    code: str


@router.post("/verify-otp")
def verify_otp(body: VerifyOtpIn, request: Request, conn=Depends(get_db), _rl=rl.auth_otp):
    ip = audit_service.client_ip(request)
    from services import mfa_service
    try:
        user_id = mfa_service.verify(conn, scope="staff",
                                     session_id=body.session_id, code=body.code)
    except mfa_service.MfaInvalid as e:
        audit_service.journaliser("?", "auth.mfa.echec", ip=ip,
                                  details={"motif": "code invalide"})
        raise HTTPException(status_code=401, detail=str(e))
    except mfa_service.MfaExpired:
        audit_service.journaliser("?", "auth.mfa.echec", ip=ip,
                                  details={"motif": "code expiré"})
        raise HTTPException(status_code=401, detail="Code expiré — relancez la connexion")
    except mfa_service.MfaTooManyAttempts:
        audit_service.journaliser("?", "auth.mfa.echec", ip=ip,
                                  details={"motif": "trop de tentatives"})
        raise HTTPException(status_code=429, detail="Trop de tentatives — relancez la connexion")

    cur = conn.cursor()
    cur.execute(
        "SELECT id, login, email, nom, prenom, role, permissions, actif, password_hash, site_defaut_id, "
        "date_expiration_acces "
        "FROM utilisateurs WHERE id=%s",
        (user_id,),
    )
    row = cur.fetchone()
    cur.close()
    if not row or not row[7]:
        raise HTTPException(status_code=403, detail="Compte inactif")
    if _acces_expire(row, 10):
        raise HTTPException(status_code=403, detail="Accès expiré")
    audit_service.journaliser(row[1], "auth.mfa.ok", cible=row[1],
                              acteur_id=row[0], ip=ip)
    return {"access_token": _build_staff_token(row), "token_type": "bearer"}


# ── MFA forte par TOTP applicatif (RFC 6238) ─────────────────────────────────

class VerifyTotpIn(BaseModel):
    session_id: str
    code: str          # code TOTP à 6 chiffres OU code de secours


def _charger_compte_actif(conn, user_id: int):
    """Recharge un compte pour l'émission du JWT, en refusant s'il est devenu
    inactif ou expiré entre le 1er et le 2e facteur."""
    cur = conn.cursor()
    cur.execute(
        "SELECT id, login, email, nom, prenom, role, permissions, actif, password_hash, "
        "site_defaut_id, date_expiration_acces FROM utilisateurs WHERE id=%s",
        (user_id,),
    )
    row = cur.fetchone()
    cur.close()
    if not row or not row[7]:
        raise HTTPException(status_code=403, detail="Compte inactif")
    if _acces_expire(row, 10):
        raise HTTPException(status_code=403, detail="Accès expiré")
    return row


@router.post("/verify-totp")
def verify_totp(body: VerifyTotpIn, request: Request, conn=Depends(get_db), _rl=rl.auth_otp):
    """Second facteur fort : valide un code TOTP (ou un code de secours) lié à la
    session émise par /login, puis délivre le JWT."""
    ip = audit_service.client_ip(request)
    from services import totp_service

    user_id = totp_service.resoudre_session_login(conn, body.session_id)
    if user_id is None:
        audit_service.journaliser("?", "auth.mfa.echec", ip=ip,
                                  details={"motif": "session TOTP inconnue ou expirée"})
        raise HTTPException(status_code=401, detail="Session expirée — relancez la connexion")

    def _plafond_de_session():
        if totp_service.compter_essai_session(conn, body.session_id) >= TOTP_ESSAIS_PAR_SESSION:
            totp_service.consommer_session_login(conn, body.session_id)
            audit_service.journaliser("?", "auth.mfa.echec", acteur_id=user_id, ip=ip,
                                      details={"motif": "trop d'essais sur la session TOTP"})
            raise HTTPException(status_code=429, detail="Trop d'essais — relancez la connexion")

    try:
        methode = totp_service.verifier_second_facteur(conn, user_id, body.code)
    except totp_service.TotpRejoue:
        audit_service.journaliser("?", "auth.mfa.echec", acteur_id=user_id, ip=ip,
                                  details={"motif": "rejeu code TOTP"})
        _plafond_de_session()
        raise HTTPException(status_code=401, detail="Code déjà utilisé — attendez le code suivant")
    except totp_service.TotpInvalide:
        audit_service.journaliser("?", "auth.mfa.echec", acteur_id=user_id, ip=ip,
                                  details={"motif": "code TOTP/secours invalide"})
        _plafond_de_session()
        raise HTTPException(status_code=401, detail="Code invalide")

    row = _charger_compte_actif(conn, user_id)
    totp_service.consommer_session_login(conn, body.session_id)
    audit_service.journaliser(row[1], "auth.mfa.ok", cible=row[1], acteur_id=row[0], ip=ip,
                              details={"facteur": methode})
    return {"access_token": _build_staff_token(row), "token_type": "bearer"}


class TotpConfirmIn(BaseModel):
    code: str


class TotpDisableIn(BaseModel):
    password: str


class EnrolementConnexionIn(BaseModel):
    session_id: str


class EnrolementConfirmationIn(BaseModel):
    session_id: str
    code: str


def _session_d_enrolement(conn, session_id: str, ip) -> int:
    """Rend le compte d'une session d'enrôlement valide. Un compte déjà doté présente son code."""
    from services import totp_service
    user_id = totp_service.resoudre_session_login(conn, session_id)
    if user_id is None:
        audit_service.journaliser("?", "auth.mfa.echec", ip=ip,
                                  details={"motif": "session d'enrôlement inconnue ou expirée"})
        raise HTTPException(status_code=401, detail="Session expirée — relancez la connexion")
    if totp_service.is_totp_active(conn, user_id):
        raise HTTPException(status_code=409, detail="Ce compte possède déjà une application d'authentification.")
    return user_id


@router.post("/mfa-enrolement/demarrer")
def enrolement_connexion_demarrer(body: EnrolementConnexionIn, request: Request, conn=Depends(get_db),
                                  _rl=rl.auth_otp):
    """Première connexion d'un compte soumis à l'application d'authentification : tire le secret."""
    from services import totp_service
    ip = audit_service.client_ip(request)
    user_id = _session_d_enrolement(conn, body.session_id, ip)
    row = _charger_compte_actif(conn, user_id)
    donnees = totp_service.demarrer_enrolement(conn, user_id, row[1])
    audit_service.journaliser(row[1], "mfa.totp.enrole_demarre", cible=row[1], acteur_id=user_id, ip=ip)
    return donnees


@router.post("/mfa-enrolement/confirmer")
def enrolement_connexion_confirmer(body: EnrolementConfirmationIn, request: Request, conn=Depends(get_db),
                                   _rl=rl.auth_otp):
    """Confirme le premier code : délivre le jeton et les codes de secours, affichés une seule fois."""
    from services import totp_service
    ip = audit_service.client_ip(request)
    user_id = _session_d_enrolement(conn, body.session_id, ip)
    row = _charger_compte_actif(conn, user_id)
    try:
        codes = totp_service.confirmer_enrolement(conn, user_id, body.code)
    except ValueError as e:
        audit_service.journaliser(row[1], "auth.mfa.echec", cible=row[1], acteur_id=user_id, ip=ip,
                                  details={"motif": "premier code d'enrôlement refusé"})
        raise HTTPException(status_code=400, detail=str(e))
    totp_service.consommer_session_login(conn, body.session_id)
    audit_service.journaliser(row[1], "mfa.totp.enrole", cible=row[1], acteur_id=user_id, ip=ip)
    audit_service.journaliser(row[1], "auth.mfa.ok", cible=row[1], acteur_id=user_id, ip=ip,
                              details={"facteur": "enrôlement"})
    return {"access_token": _build_staff_token(row), "token_type": "bearer", "codes_secours": codes}


@router.post("/mfa/totp/enroll")
def totp_enroll(request: Request, conn=Depends(get_db), current=Depends(get_current_user)):
    """Démarre l'enrôlement TOTP de l'utilisateur authentifié : renvoie le secret
    (une seule fois), l'URI otpauth:// et le QR code (PNG data URI si `qrcode`
    est installé). Le TOTP n'est PAS encore actif à ce stade."""
    from services import totp_service
    user_id = _acteur_id(current)
    login = current.get("login") or ""
    if user_id is None:
        raise HTTPException(status_code=403, detail="Enrôlement réservé aux comptes personnels")
    # Un jeton de session seul ne remplace pas l'appareil d'un compte déjà doté : il faut d'abord
    # le retirer, ce qui demande le mot de passe.
    if totp_service.is_totp_active(conn, user_id):
        raise HTTPException(status_code=409, detail="Ce compte possède déjà une application d'authentification : retirez-la d'abord.")
    data = totp_service.demarrer_enrolement(conn, user_id, login)
    audit_service.journaliser(login, "mfa.totp.enrole_demarre", cible=login,
                              acteur_id=user_id, ip=audit_service.client_ip(request))
    if data.get("qr_data_uri") is None:
        data["avertissement"] = ("Génération du QR indisponible (lib qrcode absente) — "
                                  "saisissez l'URI otpauth:// manuellement dans l'application.")
    return data


@router.post("/mfa/totp/confirm")
def totp_confirm(body: TotpConfirmIn, request: Request, conn=Depends(get_db),
                 current=Depends(get_current_user)):
    """Confirme l'enrôlement avec un premier code TOTP valide : active le TOTP et
    renvoie les codes de secours (affichés une seule fois)."""
    from services import totp_service
    user_id = _acteur_id(current)
    login = current.get("login") or ""
    if user_id is None:
        raise HTTPException(status_code=403, detail="Enrôlement réservé aux comptes personnels")
    try:
        codes = totp_service.confirmer_enrolement(conn, user_id, body.code)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    audit_service.journaliser(login, "mfa.totp.enrole", cible=login,
                              acteur_id=user_id, ip=audit_service.client_ip(request))
    return {"actif": True, "codes_secours": codes,
            "message": ("Conservez ces codes de secours en lieu sûr : ils ne seront plus "
                        "affichés et permettent de vous connecter en cas de perte de l'appareil.")}


@router.get("/mfa/totp/status")
def totp_status(conn=Depends(get_db), current=Depends(get_current_user)):
    """État TOTP du compte courant (jamais le secret)."""
    from services import totp_service
    user_id = _acteur_id(current)
    if user_id is None:
        raise HTTPException(status_code=403, detail="Réservé aux comptes personnels")
    return totp_service.statut(conn, user_id)


@router.post("/mfa/totp/codes-secours")
def totp_codes_secours(body: TotpDisableIn, request: Request, conn=Depends(get_db),
                       current=Depends(get_current_user)):
    """Remplace les codes de secours après contrôle du mot de passe. Les anciens cessent de valoir."""
    from services import totp_service
    user_id = _acteur_id(current)
    login = current.get("login") or ""
    if user_id is None:
        raise HTTPException(status_code=403, detail="Réservé aux comptes personnels")
    cur = conn.cursor()
    cur.execute("SELECT password_hash FROM utilisateurs WHERE id=%s", (user_id,))
    r = cur.fetchone()
    cur.close()
    if not r or not r[0] or not verify_password(body.password, r[0]):
        audit_service.journaliser(login, "auth.mfa.echec", cible=login, acteur_id=user_id,
                                  ip=audit_service.client_ip(request),
                                  details={"motif": "codes de secours — mot de passe invalide"})
        raise HTTPException(status_code=400, detail="Mot de passe incorrect")
    try:
        codes = totp_service.regenerer_codes_secours(conn, user_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"codes_secours": codes}


@router.post("/mfa/totp/disable")
def totp_disable(body: TotpDisableIn, request: Request, conn=Depends(get_db),
                 current=Depends(get_current_user)):
    """Désactive le TOTP du compte courant après ré-authentification par mot de
    passe (contrôle raisonnable de possession du compte)."""
    from services import totp_service
    user_id = _acteur_id(current)
    login = current.get("login") or ""
    if user_id is None:
        raise HTTPException(status_code=403, detail="Réservé aux comptes personnels")
    cur = conn.cursor()
    cur.execute("SELECT password_hash FROM utilisateurs WHERE id=%s", (user_id,))
    r = cur.fetchone()
    cur.close()
    if not r or not verify_password(body.password, r[0]):
        audit_service.journaliser(login, "auth.mfa.echec", cible=login, acteur_id=user_id,
                                  ip=audit_service.client_ip(request),
                                  details={"motif": "désactivation TOTP — mot de passe invalide"})
        raise HTTPException(status_code=400, detail="Mot de passe incorrect")
    totp_service.desactiver(conn, user_id)
    audit_service.journaliser(login, "mfa.totp.desactive", cible=login, acteur_id=user_id,
                              ip=audit_service.client_ip(request))
    return {"actif": False}


@router.get("/me")
def me(user=Depends(get_current_user)):
    return user


# ── Préférences du compte ─────────────────────────────────────────────────────

class PreferencesIa(BaseModel):
    """Chaque fonction est facultative : on n'envoie que ce qui change."""
    suggestions: Optional[bool] = None
    assistant: Optional[bool] = None


@router.get("/preferences", summary="Préférences du compte connecté",
            description="Fonctions d'intelligence artificielle que l'agent accepte "
                        "pour son propre compte. Le réglage général de l'établissement "
                        "reste maître : ce qu'il ferme n'est réouvert par personne.")
def lire_preferences(conn=Depends(get_db), user=Depends(get_current_user)):
    from services import preferences_agent
    return preferences_agent.lire(conn, int(user["sub"]))


@router.put("/preferences", summary="Modifier ses préférences",
            description="Éteint ou rallume, pour ce compte seulement, les suggestions "
                        "sémantiques et l'agent conversationnel.")
def ecrire_preferences(body: PreferencesIa, conn=Depends(get_db), user=Depends(get_current_user)):
    from services import preferences_agent
    return preferences_agent.enregistrer(conn, int(user["sub"]), body.model_dump())


# ── CRUD admin ────────────────────────────────────────────────────────────────

@admin_router.get("")
def list_users(conn=Depends(get_db), _=Depends(require_admin_general)):
    cur = conn.cursor()
    cur.execute(
        "SELECT id, login, email, nom, prenom, role, permissions, actif, site_defaut_id, date_expiration_acces, sites_access, totp_actif "
        "FROM utilisateurs ORDER BY nom, prenom"
    )
    rows = cur.fetchall()
    cur.close()
    return [_row_to_user(r) for r in rows]


@admin_router.post("", status_code=201)
def create_user(body: UserCreate, request: Request, conn=Depends(get_db),
                current=Depends(require_admin_general)):
    cur = conn.cursor()
    cur.execute("SELECT id FROM utilisateurs WHERE login=%s", (body.login,))
    if cur.fetchone():
        cur.close()
        raise HTTPException(400, "Login deja utilise")
    validate_password_strength(body.password)
    perms = {m: body.permissions.get(m, False) for m in MODULES}
    cur.execute(
        "INSERT INTO utilisateurs (login, email, nom, prenom, password_hash, role, permissions, actif, site_defaut_id, date_expiration_acces, sites_access) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,1,%s,%s,%s)",
        (body.login, body.email, body.nom, body.prenom,
         hash_password(body.password), body.role, json.dumps(perms), body.site_defaut_id,
         body.date_expiration_acces or None, json.dumps(normaliser_sites(body.sites_access)))
    )
    new_id = cur.lastrowid
    conn.commit()
    # Audit : création de compte (le mot de passe n'est jamais journalisé).
    audit_service.journaliser(
        current.get("login"), "compte.creation", cible=body.login,
        acteur_id=_acteur_id(current), ip=audit_service.client_ip(request),
        details={"role": body.role, "permissions": perms, "sites_access": normaliser_sites(body.sites_access)},
    )
    cur.execute(
        "SELECT id, login, email, nom, prenom, role, permissions, actif, site_defaut_id, date_expiration_acces, sites_access, totp_actif "
        "FROM utilisateurs WHERE id=%s", (new_id,)
    )
    row = cur.fetchone()
    cur.close()
    return _row_to_user(row)


@admin_router.put("/{user_id}")
def update_user(user_id: int, body: UserUpdate, request: Request,
                conn=Depends(get_db), current=Depends(require_admin_general)):
    cur = conn.cursor()
    cur.execute(
        "SELECT login, email, nom, prenom, role, permissions, actif FROM utilisateurs WHERE id=%s",
        (user_id,),
    )
    avant = cur.fetchone()
    if not avant:
        cur.close()
        raise HTTPException(404, "Utilisateur introuvable")
    cible_login = avant[0]
    # On note les catégories d'événements de sécurité déclenchées par la modif.
    evt_profil, evt_habilitation, evt_mdp = {}, {}, False
    fields, vals = [], []
    if body.email is not None:
        if body.email != avant[1]:
            evt_profil["email"] = {"avant": avant[1], "apres": body.email}
        fields.append("email=%s"); vals.append(body.email)
    if body.nom is not None:
        if body.nom != avant[2]:
            evt_profil["nom"] = {"avant": avant[2], "apres": body.nom}
        fields.append("nom=%s"); vals.append(body.nom)
    if body.prenom is not None:
        if body.prenom != avant[3]:
            evt_profil["prenom"] = {"avant": avant[3], "apres": body.prenom}
        fields.append("prenom=%s"); vals.append(body.prenom)
    if body.password:
        validate_password_strength(body.password)
        evt_mdp = True
        fields.append("password_hash=%s"); vals.append(hash_password(body.password))
    if body.role is not None:
        if body.role != avant[4]:
            evt_habilitation["role"] = {"avant": avant[4], "apres": body.role}
        fields.append("role=%s"); vals.append(body.role)
    if body.permissions is not None:
        perms = {m: body.permissions.get(m, False) for m in MODULES}
        try:
            perms_avant = json.loads(avant[5] or "{}")
        except Exception:
            perms_avant = {}
        if perms != perms_avant:
            evt_habilitation["permissions"] = {"avant": perms_avant, "apres": perms}
        fields.append("permissions=%s"); vals.append(json.dumps(perms))
    if body.actif is not None:
        if bool(body.actif) != bool(avant[6]):
            evt_habilitation["actif"] = {"avant": bool(avant[6]), "apres": bool(body.actif)}
        fields.append("actif=%s"); vals.append(int(body.actif))
    if body.site_defaut_id is not None:
        fields.append("site_defaut_id=%s"); vals.append(body.site_defaut_id if body.site_defaut_id else None)
    if body.date_expiration_acces is not None:
        fields.append("date_expiration_acces=%s"); vals.append(body.date_expiration_acces or None)
    if body.sites_access is not None:
        nouveaux_sites = normaliser_sites(body.sites_access)
        evt_habilitation["sites_access"] = {"apres": nouveaux_sites}
        fields.append("sites_access=%s"); vals.append(json.dumps(nouveaux_sites))
    if fields:
        vals.append(user_id)
        cur.execute(f"UPDATE utilisateurs SET {', '.join(fields)} WHERE id=%s", vals)
        conn.commit()
        oublier_compte(user_id)
        # Audit : on distingue profil / habilitation / mot de passe.
        acteur = current.get("login")
        acteur_id = _acteur_id(current)
        ip = audit_service.client_ip(request)
        if evt_profil:
            audit_service.journaliser(acteur, "profil.modif", cible=cible_login,
                                      acteur_id=acteur_id, ip=ip, details=evt_profil)
        if evt_habilitation:
            audit_service.journaliser(acteur, "habilitation.modif", cible=cible_login,
                                      acteur_id=acteur_id, ip=ip, details=evt_habilitation)
        if evt_mdp:
            # Le mot de passe lui-même n'est jamais journalisé, seulement le fait.
            audit_service.journaliser(acteur, "motdepasse.change", cible=cible_login,
                                      acteur_id=acteur_id, ip=ip,
                                      details={"reinitialise_par_admin": True})
    cur.execute(
        "SELECT id, login, email, nom, prenom, role, permissions, actif, site_defaut_id, date_expiration_acces, sites_access, totp_actif "
        "FROM utilisateurs WHERE id=%s", (user_id,)
    )
    row = cur.fetchone()
    cur.close()
    return _row_to_user(row)


@admin_router.delete("/{user_id}", status_code=204)
def delete_user(user_id: int, request: Request, conn=Depends(get_db),
                current=Depends(require_admin_general)):
    if str(user_id) == current.get("sub"):
        raise HTTPException(400, "Impossible de supprimer son propre compte")
    cur = conn.cursor()
    cur.execute("SELECT login, role FROM utilisateurs WHERE id=%s", (user_id,))
    ancien = cur.fetchone()
    cur.execute("DELETE FROM utilisateurs WHERE id=%s", (user_id,))
    conn.commit()
    cur.close()
    oublier_compte(user_id)
    if ancien:
        audit_service.journaliser(
            current.get("login"), "compte.suppression", cible=ancien[0],
            acteur_id=_acteur_id(current), ip=audit_service.client_ip(request),
            details={"role": ancien[1]},
        )


@admin_router.post("/{user_id}/mfa/totp/reset")
def admin_reset_totp(user_id: int, request: Request, conn=Depends(get_db),
                     current=Depends(require_admin_general)):
    """Désactive le TOTP d'un compte (perte d'appareil sans code de secours).
    Réservé à un administrateur général. Le compte devra ré-enrôler son TOTP."""
    from services import totp_service
    cur = conn.cursor()
    cur.execute("SELECT login FROM utilisateurs WHERE id=%s", (user_id,))
    r = cur.fetchone()
    cur.close()
    if not r:
        raise HTTPException(404, "Utilisateur introuvable")
    totp_service.desactiver(conn, user_id)
    audit_service.journaliser(
        current.get("login"), "mfa.totp.desactive", cible=r[0],
        acteur_id=_acteur_id(current), ip=audit_service.client_ip(request),
        details={"par": "administrateur"},
    )
    return {"actif": False, "login": r[0]}


@admin_router.post("/{user_id}/second-facteur/retirer")
def retirer_second_facteur(user_id: int, request: Request, conn=Depends(get_db),
                           admin=Depends(require_admin_general)):
    """Retire l'application d'authentification d'un agent qui a perdu son appareil et ses codes.

    Il présentera ou enrôlera un nouvel appareil à sa prochaine connexion, selon la politique."""
    from services import totp_service
    cur = conn.cursor()
    cur.execute("SELECT login FROM utilisateurs WHERE id=%s", (user_id,))
    ligne = cur.fetchone()
    cur.close()
    if not ligne:
        raise HTTPException(status_code=404, detail="Compte introuvable")
    totp_service.desactiver(conn, user_id)
    audit_service.journaliser(admin.get("login") or "?", "mfa.totp.desactive", cible=ligne[0],
                              ip=audit_service.client_ip(request),
                              details={"origine": "administrateur"})
    return {"actif": False}
