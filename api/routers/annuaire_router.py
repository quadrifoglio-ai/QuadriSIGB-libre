"""Administration de l'annuaire LDAP ou Active Directory.

Réglages de connexion, essai pas à pas et correspondance des groupes de l'annuaire vers les
profils nommés d'habilitation. Réservé à l'administrateur général : ces réglages décident
de qui ouvre une session d'agent.
"""
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from auth import require_admin_general
import secret_box
from db import get_db
from services import annuaire_ldap as annuaire
from services import audit_service

router = APIRouter(prefix="/api/admin/annuaire", tags=["annuaire"])


class EssaiIn(BaseModel):
    reglages: dict = {}
    login: str = ""
    mot_de_passe: str = ""


class CorrespondanceIn(BaseModel):
    groupe: str = Field(..., min_length=1, max_length=500)
    profil_id: int
    priorite: int = 100
    actif: bool = True


def _acteur(user):
    try:
        return int(user.get("sub"))
    except (TypeError, ValueError):
        return None


@router.get("", summary="Réglages de l'annuaire",
            description="Le mot de passe du compte de service n'est jamais renvoyé : un masque signale sa présence.")
def lire(conn=Depends(get_db), _=Depends(require_admin_general)):
    return {"reglages": annuaire.reglages_publics(conn),
            "modele_active_directory": annuaire.MODELE_ACTIVE_DIRECTORY,
            "descriptions": {cle: d for cle, _, d in annuaire.PARAMETRES}}


@router.put("", summary="Enregistrer les réglages de l'annuaire")
def enregistrer(body: dict, request: Request, conn=Depends(get_db), user=Depends(require_admin_general)):
    try:
        modifies = annuaire.enregistrer(conn, body or {})
    except annuaire.AnnuaireErreur as e:
        raise HTTPException(400, e.message)
    audit_service.journaliser(user.get("login"), "annuaire.reglages", cible="annuaire", acteur_id=_acteur(user),
                              ip=audit_service.client_ip(request),
                              details={"cles": modifies, "secret_change": "ldap_bind_password" in modifies})
    return annuaire.reglages_publics(conn)


@router.post("/tester", summary="Tester la connexion à l'annuaire",
             description="Joue la liaison du compte de service, puis, si un identifiant est fourni, la recherche "
                         "de la personne, la lecture de ses groupes, le profil qui en découle et la vérification "
                         "de son mot de passe. Les réglages saisis à l'écran priment sur ceux enregistrés, sans "
                         "être enregistrés.")
def tester(body: EssaiIn, request: Request, conn=Depends(get_db), user=Depends(require_admin_general)):
    stocke = annuaire.reglages(conn)
    cfg = dict(stocke)
    for cle, valeur in (body.reglages or {}).items():
        if cle not in annuaire.CLES:
            continue
        if cle in annuaire.SECRETS and valeur in (None, "", annuaire.MASQUE):
            continue
        if cle in annuaire.SECRETS:
            try:
                secret_box.controler_saisie(str(valeur))
            except secret_box.SecretRefuse as e:
                raise HTTPException(400, str(e))
            cfg[cle] = str(valeur)
            continue
        try:
            cfg[cle] = annuaire.normaliser(cle, valeur)
        except annuaire.AnnuaireErreur as e:
            raise HTTPException(400, e.message)
    if stocke["ldap_bind_password"] and annuaire.destination_changee(stocke, cfg) \
            and not annuaire.secret_saisi(body.reglages or {}):
        # Le mot de passe enregistré ne part jamais vers un serveur saisi à l'écran.
        etapes = [{"etape": "Liaison chiffrée du compte de service", "ok": False,
                   "detail": annuaire.MESSAGE_SECRET_A_RESSAISIR}]
        audit_service.journaliser(user.get("login"), "annuaire.test", cible=body.login.strip() or "compte de service",
                                  acteur_id=_acteur(user), ip=audit_service.client_ip(request),
                                  details={"reussi": False, "motif": "secret à ressaisir",
                                           "cles": annuaire.destination_changee(stocke, cfg)})
        return {"ok": False, "etapes": etapes, "profil": None}
    etapes = annuaire.tester(cfg, body.login.strip(), body.mot_de_passe)
    profil = None
    groupes_etape = next((e for e in etapes if e["etape"] == "Lecture des groupes" and e["ok"]), None)
    if groupes_etape is not None:
        groupes = [] if groupes_etape["detail"] == "aucun groupe" else groupes_etape["detail"].split(", ")
        trouve = annuaire.profil_des_groupes(conn, groupes, cfg.get("ldap_profil_defaut") or "")
        etapes.append({"etape": "Profil du SIGB", "ok": trouve is not None,
                       "detail": trouve["nom"] if trouve else "aucune correspondance : la connexion serait refusée"})
        profil = trouve
    audit_service.journaliser(user.get("login"), "annuaire.test", cible=body.login.strip() or "compte de service",
                              acteur_id=_acteur(user), ip=audit_service.client_ip(request),
                              details={"reussi": all(e["ok"] for e in etapes)})
    return {"ok": all(e["ok"] for e in etapes), "etapes": etapes,
            "profil": {"code": profil["code"], "nom": profil["nom"]} if profil else None}


@router.get("/correspondances", summary="Correspondance des groupes vers les profils")
def correspondances(conn=Depends(get_db), _=Depends(require_admin_general)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT c.id, c.groupe, c.profil_id, c.priorite, c.actif, p.nom AS profil_nom, p.code AS profil_code "
                "FROM ldap_correspondances c LEFT JOIN profils_habilitation p ON p.id=c.profil_id "
                "ORDER BY c.priorite, c.id")
    lignes = cur.fetchall()
    cur.close()
    for ligne in lignes:
        ligne["actif"] = bool(ligne["actif"])
    return lignes


def _profil_existe(conn, profil_id: int) -> None:
    cur = conn.cursor()
    cur.execute("SELECT id FROM profils_habilitation WHERE id=%s", (profil_id,))
    trouve = cur.fetchone()
    cur.close()
    if not trouve:
        raise HTTPException(400, "Profil inconnu")


@router.post("/correspondances", status_code=201, summary="Ajouter une correspondance")
def ajouter(body: CorrespondanceIn, request: Request, conn=Depends(get_db), user=Depends(require_admin_general)):
    _profil_existe(conn, body.profil_id)
    cur = conn.cursor()
    cur.execute("INSERT INTO ldap_correspondances (groupe, profil_id, priorite, actif) VALUES (%s,%s,%s,%s)",
                (body.groupe.strip(), body.profil_id, body.priorite, int(body.actif)))
    ident = cur.lastrowid
    conn.commit()
    cur.close()
    audit_service.journaliser(user.get("login"), "annuaire.correspondance", cible=body.groupe.strip(),
                              acteur_id=_acteur(user), ip=audit_service.client_ip(request),
                              details={"profil_id": body.profil_id, "operation": "ajout"})
    return {"id": ident}


@router.put("/correspondances/{ident}", summary="Modifier une correspondance")
def modifier(ident: int, body: CorrespondanceIn, request: Request, conn=Depends(get_db),
             user=Depends(require_admin_general)):
    _profil_existe(conn, body.profil_id)
    cur = conn.cursor()
    cur.execute("UPDATE ldap_correspondances SET groupe=%s, profil_id=%s, priorite=%s, actif=%s WHERE id=%s",
                (body.groupe.strip(), body.profil_id, body.priorite, int(body.actif), ident))
    if not cur.rowcount:
        cur.execute("SELECT id FROM ldap_correspondances WHERE id=%s", (ident,))
        if not cur.fetchone():
            cur.close()
            raise HTTPException(404, "Correspondance introuvable")
    conn.commit()
    cur.close()
    audit_service.journaliser(user.get("login"), "annuaire.correspondance", cible=body.groupe.strip(),
                              acteur_id=_acteur(user), ip=audit_service.client_ip(request),
                              details={"profil_id": body.profil_id, "operation": "modification", "id": ident})
    return {"id": ident}


@router.delete("/correspondances/{ident}", status_code=204, summary="Supprimer une correspondance")
def supprimer(ident: int, request: Request, conn=Depends(get_db), user=Depends(require_admin_general)):
    cur = conn.cursor()
    cur.execute("DELETE FROM ldap_correspondances WHERE id=%s", (ident,))
    conn.commit()
    cur.close()
    audit_service.journaliser(user.get("login"), "annuaire.correspondance", cible=str(ident),
                              acteur_id=_acteur(user), ip=audit_service.client_ip(request),
                              details={"operation": "suppression"})


@router.get("/comptes", summary="Comptes d'agents ouverts par l'annuaire")
def comptes(conn=Depends(get_db), _=Depends(require_admin_general)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT u.id, u.login, u.nom, u.prenom, u.email, u.actif, u.ldap_dn, u.ldap_uid, u.ldap_synchro_le, "
                "p.nom AS profil_nom FROM utilisateurs u LEFT JOIN profils_habilitation p ON p.id=u.profil_id "
                "WHERE u.origine_authentification='ldap' ORDER BY u.ldap_synchro_le DESC LIMIT 500")
    lignes = cur.fetchall()
    cur.close()
    for ligne in lignes:
        ligne["actif"] = bool(ligne["actif"])
        ligne["ldap_synchro_le"] = str(ligne["ldap_synchro_le"]) if ligne["ldap_synchro_le"] else None
    return lignes


# ── Rattachement manuel ──────────────────────────────────────────────────────

_TABLES_CIBLES = {"agent": "utilisateurs", "lecteur": "usagers"}


class RattachementIn(BaseModel):
    cible: str = Field(..., pattern="^(agent|lecteur)$")
    fiche_id: int
    identifiant: str = Field(..., min_length=1, max_length=64)
    dn: str = Field("", max_length=500)


@router.post("/rattachements", summary="Rattacher une fiche à une entrée de l'annuaire",
             description="Seule voie pour lier une fiche qui porte déjà un nom distinctif ou un autre identifiant. "
                         "L'identifiant immuable se lit dans le résultat de l'essai de connexion.")
def rattacher(body: RattachementIn, request: Request, conn=Depends(get_db), user=Depends(require_admin_general)):
    table = _TABLES_CIBLES[body.cible]
    identifiant = body.identifiant.strip()
    cur = conn.cursor()
    cur.execute(f"SELECT id, ldap_uid FROM {table} WHERE id=%s", (body.fiche_id,))
    fiche = cur.fetchone()
    if not fiche:
        cur.close()
        raise HTTPException(404, "Fiche introuvable")
    cur.execute(f"SELECT id, ldap_uid FROM {table} WHERE ldap_uid=%s", (identifiant,))
    autre = next((l for l in cur.fetchall() if l[1] == identifiant and l[0] != body.fiche_id), None)
    if autre:
        cur.close()
        raise HTTPException(409, f"Cet identifiant est déjà lié à la fiche n° {autre[0]} : détachez-la d'abord.")
    cur.execute(f"UPDATE {table} SET ldap_uid=%s, ldap_dn=NULLIF(%s,'')"
                + (", origine_authentification='ldap'" if table == "utilisateurs" else "") + " WHERE id=%s",
                (identifiant, body.dn.strip(), body.fiche_id))
    conn.commit()
    cur.close()
    audit_service.journaliser(user.get("login"), "annuaire.rattachement", cible=f"{body.cible}:{body.fiche_id}",
                              acteur_id=_acteur(user), ip=audit_service.client_ip(request),
                              details={"identifiant": identifiant, "ancien": fiche[1], "dn": body.dn.strip()})
    return {"cible": body.cible, "fiche_id": body.fiche_id, "identifiant": identifiant}


@router.delete("/rattachements/{cible}/{fiche_id}", status_code=204, summary="Détacher une fiche de l'annuaire")
def detacher(cible: str, fiche_id: int, request: Request, conn=Depends(get_db), user=Depends(require_admin_general)):
    if cible not in _TABLES_CIBLES:
        raise HTTPException(404, "Cible inconnue")
    table = _TABLES_CIBLES[cible]
    cur = conn.cursor()
    cur.execute(f"UPDATE {table} SET ldap_uid=NULL, ldap_dn=NULL WHERE id=%s", (fiche_id,))
    conn.commit()
    cur.close()
    audit_service.journaliser(user.get("login"), "annuaire.rattachement", cible=f"{cible}:{fiche_id}",
                              acteur_id=_acteur(user), ip=audit_service.client_ip(request),
                              details={"operation": "détachement"})
