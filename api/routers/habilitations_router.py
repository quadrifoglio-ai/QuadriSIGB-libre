"""Profils nommés d'habilitation et page de suivi des droits.

Le rôle et le droit par module suffisent à faire fonctionner un compte, pas à
faire tenir une politique d'accès dans un service de plus de cent personnes. Ce
routeur ajoute le niveau qui manquait : un profil porte un nom, un rôle et un jeu
de modules, s'attribue à des comptes, et se relit.

Le suivi n'est pas un tableau de bord de plus. Il produit exactement ce que la
revue annuelle des droits demande : les comptes par rôle, les titulaires de
chaque profil, l'état de chacun et la date de sa dernière action.
"""

import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request, Query
from pydantic import BaseModel, Field
from typing import List

from db import get_db
from auth import require_admin_general, MODULES
from services import audit_service
from services import habilitations as hab

router = APIRouter(prefix="/api/admin/habilitations", tags=["habilitations"])

ROLES = ("admin_general", "user", "demo")


# ── Schémas ───────────────────────────────────────────────────────────────────

class ProfilIn(BaseModel):
    code: str = Field(..., min_length=2, max_length=40)
    nom: str = Field(..., min_length=2, max_length=120)
    description: str = ""
    role: str = "user"
    permissions: dict = {}
    sites_access: List[int] = []
    actif: bool = True


class AttributionIn(BaseModel):
    utilisateur_ids: List[int]
    # Attribuer sans appliquer laisserait un titulaire affiché en écart dès la
    # première seconde, ce qui viderait la page de suivi de son sens. L'option
    # existe malgré tout pour rattacher un compte dont les droits ont été réglés
    # à la main et que l'on ne veut pas modifier tout de suite.
    appliquer: bool = True


# ── Utilitaires ───────────────────────────────────────────────────────────────

def _json_charge(valeur, defaut):
    """Décode une colonne JSON, quel que soit ce que le pilote a rendu."""
    if valeur is None or valeur == "":
        return defaut
    if isinstance(valeur, (dict, list)):
        return valeur
    try:
        return json.loads(valeur)
    except (ValueError, TypeError):
        return defaut


def _profil_ligne(r: dict) -> dict:
    return {
        "id": r["id"], "code": r["code"], "nom": r["nom"],
        "description": r.get("description") or "",
        "role": r.get("role") or "user",
        "permissions": hab.normaliser_permissions(_json_charge(r.get("permissions"), {}), MODULES),
        "sites_access": hab.normaliser_sites(_json_charge(r.get("sites_access"), [])),
        "actif": bool(r.get("actif")),
        "nb_titulaires": int(r.get("nb_titulaires") or 0),
    }


def _acteur_id(current):
    try:
        return int(current.get("sub"))
    except (TypeError, ValueError):
        return None


def _appliquer_profil(cur, profil: dict, utilisateur_ids: list) -> int:
    """Recopie le rôle, les modules et les sites du profil sur des comptes.

    Les droits effectifs restent écrits sur le compte : `auth.py` continue de
    lire une seule source, et une lecture de profil qui échouerait ne pourrait
    pas ouvrir ou fermer un accès à l'improviste.
    """
    if not utilisateur_ids:
        return 0
    perms = json.dumps(profil["permissions"])
    sites = json.dumps(profil["sites_access"])
    marques = ",".join(["%s"] * len(utilisateur_ids))
    cur.execute(
        f"UPDATE utilisateurs SET role=%s, permissions=%s, sites_access=%s, profil_id=%s "
        f"WHERE id IN ({marques})",
        (profil["role"], perms, sites, profil["id"], *utilisateur_ids))
    return cur.rowcount


def _lire_profil(cur, profil_id: int) -> dict:
    cur.execute("SELECT p.*, (SELECT COUNT(*) FROM utilisateurs u WHERE u.profil_id=p.id) "
                "AS nb_titulaires FROM profils_habilitation p WHERE p.id=%s", (profil_id,))
    r = cur.fetchone()
    if not r:
        raise HTTPException(404, "Profil introuvable")
    return _profil_ligne(r)


def _dernieres_actions(cur) -> dict:
    """Date de dernière action par login, tous journaux confondus.

    Deux traces répondent à la question et aucune n'y répond seule : le journal
    de sécurité connaît les connexions et les changements de droits, l'historique
    de catalogage connaît le travail quotidien. Un agent qui catalogue tous les
    jours sans jamais rien administrer paraîtrait dormant si l'on ne regardait
    que le premier.
    """
    par_login: dict = {}
    for requete in (
        "SELECT acteur_login AS login, MAX(horodatage) AS quand, "
        "       SUBSTRING_INDEX(GROUP_CONCAT(action ORDER BY horodatage DESC), ',', 1) AS quoi "
        "FROM audit_securite WHERE acteur_login IS NOT NULL GROUP BY acteur_login",
        "SELECT agent_login AS login, MAX(created_at) AS quand, 'catalogage' AS quoi "
        "FROM notice_hist WHERE agent_login IS NOT NULL GROUP BY agent_login",
    ):
        try:
            cur.execute(requete)
        except Exception:
            # Une installation dont le journal n'existe pas encore doit rendre la
            # page quand même : une colonne vide se lit, une page en erreur non.
            continue
        for ligne in cur.fetchall():
            login = ligne.get("login")
            quand = ligne.get("quand")
            if not login or not quand:
                continue
            connu = par_login.get(login)
            if not connu or quand > connu["quand"]:
                par_login[login] = {"quand": quand, "quoi": ligne.get("quoi") or ""}
    return par_login


# ── Vocabulaire ───────────────────────────────────────────────────────────────

@router.get("/vocabulaire", summary="Modules, rôles et états connus",
            description="Sert à construire les écrans sans recopier la liste des "
                        "modules côté navigateur : une liste recopiée se périme.")
def vocabulaire(_=Depends(require_admin_general)):
    return {"modules": list(MODULES), "roles": list(ROLES), "statuts": hab.STATUTS}


# ── Profils ───────────────────────────────────────────────────────────────────

@router.get("/profils", summary="Liste des profils nommés")
def liste_profils(conn=Depends(get_db), _=Depends(require_admin_general)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT p.*, (SELECT COUNT(*) FROM utilisateurs u WHERE u.profil_id=p.id) "
                "AS nb_titulaires FROM profils_habilitation p ORDER BY p.nom")
    lignes = [_profil_ligne(r) for r in cur.fetchall()]
    cur.close()
    return lignes


@router.post("/profils", status_code=201, summary="Créer un profil nommé")
def creer_profil(body: ProfilIn, request: Request, conn=Depends(get_db),
                 current=Depends(require_admin_general)):
    if body.role not in ROLES:
        raise HTTPException(400, f"Rôle inconnu : {body.role}")
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id FROM profils_habilitation WHERE code=%s", (body.code,))
    if cur.fetchone():
        cur.close()
        raise HTTPException(400, "Code de profil déjà utilisé")
    perms = hab.normaliser_permissions(body.permissions, MODULES)
    sites = hab.normaliser_sites(body.sites_access)
    cur.execute("INSERT INTO profils_habilitation "
                "(code, nom, description, role, permissions, sites_access, actif) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (body.code, body.nom, body.description, body.role,
                 json.dumps(perms), json.dumps(sites), 1 if body.actif else 0))
    nouveau = cur.lastrowid
    conn.commit()
    audit_service.journaliser(
        current.get("login"), "habilitation.modif", cible=f"profil:{body.code}",
        acteur_id=_acteur_id(current), ip=audit_service.client_ip(request),
        details={"operation": "creation", "role": body.role, "permissions": perms})
    profil = _lire_profil(cur, nouveau)
    cur.close()
    return profil


@router.put("/profils/{profil_id}", summary="Modifier un profil et ses titulaires")
def modifier_profil(profil_id: int, body: ProfilIn, request: Request,
                    propager: bool = Query(True, description="Réappliquer aux titulaires"),
                    conn=Depends(get_db), current=Depends(require_admin_general)):
    """La modification d'un profil descend sur ses titulaires par défaut.

    C'est tout l'intérêt du niveau intermédiaire : ouvrir un module aux moniteurs
    étudiants doit être une opération, pas quarante. `propager=false` permet de
    corriger un libellé sans toucher aux comptes.
    """
    if body.role not in ROLES:
        raise HTTPException(400, f"Rôle inconnu : {body.role}")
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id FROM profils_habilitation WHERE id=%s", (profil_id,))
    if not cur.fetchone():
        cur.close()
        raise HTTPException(404, "Profil introuvable")
    cur.execute("SELECT id FROM profils_habilitation WHERE code=%s AND id<>%s",
                (body.code, profil_id))
    if cur.fetchone():
        cur.close()
        raise HTTPException(400, "Code de profil déjà utilisé")
    perms = hab.normaliser_permissions(body.permissions, MODULES)
    sites = hab.normaliser_sites(body.sites_access)
    cur.execute("UPDATE profils_habilitation SET code=%s, nom=%s, description=%s, role=%s, "
                "permissions=%s, sites_access=%s, actif=%s WHERE id=%s",
                (body.code, body.nom, body.description, body.role, json.dumps(perms),
                 json.dumps(sites), 1 if body.actif else 0, profil_id))
    propages = 0
    if propager:
        cur.execute("SELECT id FROM utilisateurs WHERE profil_id=%s", (profil_id,))
        titulaires = [r["id"] for r in cur.fetchall()]
        propages = _appliquer_profil(
            cur, {"id": profil_id, "role": body.role, "permissions": perms,
                  "sites_access": sites}, titulaires)
    conn.commit()
    audit_service.journaliser(
        current.get("login"), "habilitation.modif", cible=f"profil:{body.code}",
        acteur_id=_acteur_id(current), ip=audit_service.client_ip(request),
        details={"operation": "modification", "role": body.role,
                 "permissions": perms, "comptes_mis_a_jour": propages})
    profil = _lire_profil(cur, profil_id)
    cur.close()
    return {**profil, "comptes_mis_a_jour": propages}


@router.delete("/profils/{profil_id}", status_code=204, summary="Supprimer un profil")
def supprimer_profil(profil_id: int, request: Request, conn=Depends(get_db),
                     current=Depends(require_admin_general)):
    """Les titulaires ne perdent aucun droit : ils redeviennent des comptes individuels.

    Supprimer un profil est une décision d'organisation, pas une décision de
    fermeture d'accès. Retirer les droits au passage transformerait un ménage
    dans les libellés en interruption de service au comptoir.
    """
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT code FROM profils_habilitation WHERE id=%s", (profil_id,))
    r = cur.fetchone()
    if not r:
        cur.close()
        raise HTTPException(404, "Profil introuvable")
    cur.execute("DELETE FROM profils_habilitation WHERE id=%s", (profil_id,))
    conn.commit()
    cur.close()
    audit_service.journaliser(
        current.get("login"), "habilitation.modif", cible=f"profil:{r['code']}",
        acteur_id=_acteur_id(current), ip=audit_service.client_ip(request),
        details={"operation": "suppression"})
    return None


# ── Attribution ───────────────────────────────────────────────────────────────

@router.get("/profils/{profil_id}/titulaires", summary="Comptes portant ce profil")
def titulaires(profil_id: int, conn=Depends(get_db), _=Depends(require_admin_general)):
    cur = conn.cursor(dictionary=True)
    profil = _lire_profil(cur, profil_id)
    cur.execute("SELECT id, login, nom, prenom, role, permissions, sites_access, actif, "
                "date_expiration_acces, verrou_jusqu_a FROM utilisateurs "
                "WHERE profil_id=%s ORDER BY nom, prenom", (profil_id,))
    comptes = cur.fetchall()
    cur.close()
    sortie = []
    for c in comptes:
        compte = {**c,
                  "permissions": _json_charge(c.get("permissions"), {}),
                  "sites_access": _json_charge(c.get("sites_access"), [])}
        sortie.append({
            "id": c["id"], "login": c["login"], "nom": c["nom"], "prenom": c["prenom"],
            "statut": hab.statut_compte(compte),
            "ecart": hab.ecart_au_profil(profil, compte, MODULES),
        })
    return {"profil": profil, "titulaires": sortie}


@router.post("/profils/{profil_id}/titulaires", summary="Attribuer le profil à des comptes")
def attribuer(profil_id: int, body: AttributionIn, request: Request,
              conn=Depends(get_db), current=Depends(require_admin_general)):
    cur = conn.cursor(dictionary=True)
    profil = _lire_profil(cur, profil_id)
    if not profil["actif"]:
        cur.close()
        raise HTTPException(400, "Ce profil est désactivé : le réactiver avant de l'attribuer")
    ids = [int(i) for i in body.utilisateur_ids]
    if not ids:
        cur.close()
        raise HTTPException(400, "Aucun compte désigné")
    marques = ",".join(["%s"] * len(ids))
    cur.execute(f"SELECT id, login FROM utilisateurs WHERE id IN ({marques})", tuple(ids))
    trouves = cur.fetchall()
    if len(trouves) != len(set(ids)):
        cur.close()
        raise HTTPException(404, "Un des comptes désignés est introuvable")
    if body.appliquer:
        touches = _appliquer_profil(cur, profil, ids)
    else:
        cur.execute(f"UPDATE utilisateurs SET profil_id=%s WHERE id IN ({marques})",
                    (profil_id, *ids))
        touches = cur.rowcount
    conn.commit()
    cur.close()
    audit_service.journaliser(
        current.get("login"), "habilitation.modif", cible=f"profil:{profil['code']}",
        acteur_id=_acteur_id(current), ip=audit_service.client_ip(request),
        details={"operation": "attribution", "comptes": [t["login"] for t in trouves],
                 "droits_appliques": body.appliquer})
    return {"profil_id": profil_id, "comptes_rattaches": touches,
            "droits_appliques": body.appliquer}


@router.delete("/profils/{profil_id}/titulaires/{utilisateur_id}", status_code=204,
               summary="Détacher un compte de son profil")
def detacher(profil_id: int, utilisateur_id: int, request: Request,
             conn=Depends(get_db), current=Depends(require_admin_general)):
    """Le compte garde les droits qu'il avait. Il cesse seulement de les tenir du profil."""
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT login FROM utilisateurs WHERE id=%s AND profil_id=%s",
                (utilisateur_id, profil_id))
    r = cur.fetchone()
    if not r:
        cur.close()
        raise HTTPException(404, "Ce compte ne porte pas ce profil")
    cur.execute("UPDATE utilisateurs SET profil_id=NULL WHERE id=%s", (utilisateur_id,))
    conn.commit()
    cur.close()
    audit_service.journaliser(
        current.get("login"), "habilitation.modif", cible=r["login"],
        acteur_id=_acteur_id(current), ip=audit_service.client_ip(request),
        details={"operation": "detachement", "profil_id": profil_id})
    return None


@router.post("/profils/{profil_id}/reappliquer", summary="Résorber les écarts au profil")
def reappliquer(profil_id: int, request: Request, conn=Depends(get_db),
                current=Depends(require_admin_general)):
    """Remet tous les titulaires sur les droits du profil, écarts compris."""
    cur = conn.cursor(dictionary=True)
    profil = _lire_profil(cur, profil_id)
    cur.execute("SELECT id FROM utilisateurs WHERE profil_id=%s", (profil_id,))
    ids = [r["id"] for r in cur.fetchall()]
    touches = _appliquer_profil(cur, profil, ids)
    conn.commit()
    cur.close()
    audit_service.journaliser(
        current.get("login"), "habilitation.modif", cible=f"profil:{profil['code']}",
        acteur_id=_acteur_id(current), ip=audit_service.client_ip(request),
        details={"operation": "reapplication", "comptes_mis_a_jour": touches})
    return {"profil_id": profil_id, "comptes_mis_a_jour": touches}


# ── Suivi ─────────────────────────────────────────────────────────────────────

@router.get("/suivi", summary="État des comptes, des profils et des dernières actions",
            description="Produit la matière de la revue annuelle des droits : comptes "
                        "par rôle, titulaires de chaque profil, état de chacun et date "
                        "de sa dernière action.")
def suivi(inactifs_depuis_jours: int = Query(180, ge=1, le=3650),
          conn=Depends(get_db), _=Depends(require_admin_general)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT p.*, (SELECT COUNT(*) FROM utilisateurs u WHERE u.profil_id=p.id) "
                "AS nb_titulaires FROM profils_habilitation p ORDER BY p.nom")
    profils = {p["id"]: _profil_ligne(p) for p in cur.fetchall()}
    cur.execute("SELECT id, login, email, nom, prenom, role, permissions, sites_access, "
                "actif, profil_id, date_expiration_acces, verrou_jusqu_a "
                "FROM utilisateurs ORDER BY nom, prenom")
    brut = cur.fetchall()
    dernieres = _dernieres_actions(cur)
    cur.close()

    maintenant = datetime.now()
    comptes, sans_profil, jamais_vus = [], 0, 0
    for c in brut:
        compte = {**c,
                  "permissions": _json_charge(c.get("permissions"), {}),
                  "sites_access": _json_charge(c.get("sites_access"), [])}
        profil = profils.get(c.get("profil_id"))
        derniere = dernieres.get(c["login"])
        quand = derniere["quand"] if derniere else None
        if quand is None:
            jamais_vus += 1
        if profil is None:
            sans_profil += 1
        jours = None
        if isinstance(quand, datetime):
            jours = (maintenant - quand).days
        comptes.append({
            "id": c["id"], "login": c["login"], "nom": c["nom"], "prenom": c["prenom"],
            "email": c.get("email") or "",
            "role": c.get("role") or "user",
            "statut": hab.statut_compte(compte, maintenant),
            "profil_id": c.get("profil_id"),
            "profil_nom": profil["nom"] if profil else None,
            "ecart": hab.ecart_au_profil(profil, compte, MODULES) if profil else None,
            "derniere_action": quand.isoformat(sep=" ", timespec="minutes") if quand else None,
            "derniere_action_nature": derniere["quoi"] if derniere else None,
            "jours_sans_action": jours,
            # La colonne qui déclenche la conversation en revue de droits : un
            # compte ouvert que personne n'a utilisé depuis six mois.
            "dormant": bool(jours is not None and jours >= inactifs_depuis_jours
                            and hab.statut_compte(compte, maintenant) == "actif"),
        })
    en_ecart = [c for c in comptes if c["ecart"] and not c["ecart"]["conforme"]]
    return {
        "roles": hab.repartition_par_role(
            [{"role": c["role"],
              "actif": c["statut"] == "actif",
              "date_expiration_acces": None, "verrou_jusqu_a": None} for c in comptes],
            ROLES),
        "profils": [{**p, "titulaires": [c["login"] for c in comptes if c["profil_id"] == p["id"]]}
                    for p in profils.values()],
        "comptes": comptes,
        "synthese": {
            "total": len(comptes),
            "actifs": sum(1 for c in comptes if c["statut"] == "actif"),
            "sans_profil": sans_profil,
            "en_ecart": len(en_ecart),
            "jamais_vus": jamais_vus,
            "dormants": sum(1 for c in comptes if c["dormant"]),
            "seuil_dormance_jours": inactifs_depuis_jours,
        },
    }
