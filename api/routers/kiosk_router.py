"""
QuadriKiosk : gestion des postes Internet publics (espace public numérique).

Trois portes conduisent aux mêmes règles (services/kiosk_service.py) :
- l'administration, réservée à l'administrateur général ;
- le poste, qui présente son secret propre, puis le jeton de la session ouverte ;
- le portail, sous /api/public/kiosk, avec le jeton du lecteur.
"""
import csv
import io
import re
from datetime import date, datetime, time, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response
from jose import jwt
from pydantic import BaseModel, field_validator
import bcrypt
import json
import secrets

from auth import get_current_user, profil_agent, require_admin_general
from db import get_db
from routers.opac import _SECRET, get_current_patron
from services import kiosk_service as ks
from services import impression_ipp as ipp
from services import rate_limit as rl

router = APIRouter(prefix="/api/kiosk", tags=["kiosk"])
portail_router = APIRouter(prefix="/api/public/kiosk", tags=["kiosk"])

_limite_poste = Depends(rl.limiter("kiosk_poste", max_calls=60, window_s=60))
_limite_enrolement = Depends(rl.limiter("kiosk_enrolement", max_calls=10, window_s=60))
_MOTIF_MAC = re.compile(r"^[0-9a-f]{2}(:[0-9a-f]{2}){5}$")
_MOTIF_IP = re.compile(r"^[0-9a-fA-F:.]{2,45}$")


# ── Schémas ──────────────────────────────────────────────────────────────────

def normaliser_mac(valeur: Optional[str]) -> Optional[str]:
    if not valeur or not valeur.strip():
        return None
    mac = valeur.strip().lower().replace("-", ":")
    if not _MOTIF_MAC.match(mac):
        raise ValueError("Adresse MAC invalide : attendu AA:BB:CC:DD:EE:FF")
    return mac


class PosteIn(BaseModel):
    nom: str
    adresse_ip: Optional[str] = None
    adresse_mac: Optional[str] = None
    site_id: Optional[int] = None
    emplacement: Optional[str] = None
    profil_filtrage: str = "adulte"
    mode_acces: str = "mixte"

    @field_validator("adresse_mac")
    @classmethod
    def _mac(cls, v):
        return normaliser_mac(v)

    @field_validator("adresse_ip")
    @classmethod
    def _ip(cls, v):
        if not v or not v.strip():
            return None
        if not _MOTIF_IP.match(v.strip()):
            raise ValueError("Adresse IP invalide")
        return v.strip()

    @field_validator("site_id", mode="before")
    @classmethod
    def _site(cls, v):
        return None if v == "" else v


class PosteStatutIn(BaseModel):
    statut: str


class SessionIn(BaseModel):
    poste_id: int
    usager_id: int
    duree_minutes: Optional[int] = None


class ProlongationIn(BaseModel):
    minutes: int
    forcer: bool = False


class ReservationIn(BaseModel):
    usager_id: int
    site_id: int
    date_resa: date
    heure_debut: time
    heure_fin: time
    poste_id: Optional[int] = None


class ReservationLecteurIn(BaseModel):
    site_id: int
    date_resa: date
    heure_debut: time
    heure_fin: time
    poste_id: Optional[int] = None


class IdentificationPosteIn(BaseModel):
    numero_carte: str
    mot_de_passe: str
    duree_minutes: Optional[int] = None


class CodeIn(BaseModel):
    code: str


class ReglagesIn(BaseModel):
    valeurs: dict


class ProfilIn(BaseModel):
    code: str
    libelle: str
    age_min: Optional[int] = None
    age_max: Optional[int] = None
    severite: int = 10
    categories_bloquees: Optional[str] = ""
    acces: bool = True
    duree_max_minutes: Optional[int] = None
    pour_usager: bool = True
    pour_poste: bool = True
    sans_identification: bool = False
    actif: bool = True
    ordre: int = 0


class CategorieIn(BaseModel):
    kiosk_acces: bool = True
    kiosk_duree_max: Optional[int] = None
    kiosk_profil_defaut: Optional[str] = None
    kiosk_credits_mensuels: Optional[int] = None
    minutes_internet_jour: int = 60
    minutes_internet_semaine: int = 300


class ProfilLecteurIn(BaseModel):
    profil_code: Optional[str] = None


class CreditsIn(BaseModel):
    delta: int
    commentaire: Optional[str] = None


class TestFileIn(BaseModel):
    url: Optional[str] = None


# ── Aides ────────────────────────────────────────────────────────────────────

def _dict(row, cols):
    d = dict(zip(cols, row))
    return {k: _valeur(v) for k, v in d.items()}


def _valeur(v):
    if isinstance(v, timedelta):
        return str(v)
    if isinstance(v, (date, datetime, time)):
        return v.isoformat()
    return v


def _lignes(cur):
    cols = [d[0] for d in cur.description]
    return [_dict(r, cols) for r in cur.fetchall()]


def _avec_temps_restant(lignes: list, reglages: dict) -> list:
    """Le serveur compte le temps restant : l'horloge et le fuseau du navigateur n'y entrent pas."""
    now = ks.maintenant(reglages)
    for ligne in lignes:
        fin = ligne.get("fin_prevue")
        ligne["minutes_restantes"] = (max(0, int((datetime.fromisoformat(fin) - now).total_seconds() // 60))
                                      if fin else None)
    return lignes


def _client_ip(request: Request):
    return request.client.host if request.client else None


def _module_actif(conn) -> bool:
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='kiosk_actif'")
    ligne = cur.fetchone()
    cur.close()
    return bool(ligne and ligne[0] == "1")


def _exiger_module(conn):
    if not _module_actif(conn):
        raise HTTPException(403, "L'espace public numérique n'est pas activé.")


def _poste_du_secret(conn, secret: Optional[str]) -> dict:
    """Le secret délivré à l'enrôlement désigne le poste, et lui seul : aucune adresse MAC n'entre en jeu."""
    _exiger_module(conn)
    poste = None
    if secret:
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT id, nom, site_id, emplacement, statut, mode_acces, profil_filtrage FROM kiosk_postes "
                    "WHERE secret_hash=%s AND actif=1", (ks.empreinte(secret),))
        poste = cur.fetchone()
        cur.close()
    if not poste:
        raise HTTPException(403, "Secret du poste refusé : enrôlez ce poste dans la gestion des postes.")
    return poste


def _exiger_cle_filtrage(conn, cle: Optional[str]):
    """Le serveur de filtrage lit les profils à appliquer : sa clé ne donne accès à rien d'autre."""
    _exiger_module(conn)
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle=%s", (ks.CLE_FILTRAGE,))
    ligne = cur.fetchone()
    cur.close()
    if not ligne or not ligne[0] or not cle or not secrets.compare_digest(ks.empreinte(cle), ligne[0]):
        raise HTTPException(403, "Clé du serveur de filtrage refusée.")


def _identifier_lecteur(conn, numero: str, mot_de_passe: str, reglages: dict, poste_id=None, ip=None) -> int:
    """Contrôle la carte et le mot de passe, freine les essais répétés sur une carte."""
    now = ks.maintenant(reglages)
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM kiosk_logs WHERE type_evenement='echec_auth' AND numero_carte=%s "
                "AND created_at>=%s", (numero, now - timedelta(minutes=15)))
    if cur.fetchone()[0] >= reglages["kiosk_tentatives_max"]:
        cur.close()
        raise HTTPException(429, "Trop de tentatives sur cette carte. Réessayez dans quinze minutes ou adressez-vous à l'accueil.")
    # En réseau partiel, un lecteur peut présenter la carte de n'importe quelle bibliothèque.
    cur.execute("SELECT id, sip2_pin FROM usagers WHERE numero=%s OR (email=%s AND email<>'') OR id IN "
                "(SELECT usager_id FROM usager_cartes WHERE actif=1 AND (numero=%s OR numero_ancien=%s))",
                (numero, numero, numero, numero))
    ligne = cur.fetchone()
    cur.close()
    usager_id = ligne[0] if ligne else None
    valide = False
    if ligne and ligne[1]:
        try:
            valide = bcrypt.checkpw(mot_de_passe.encode(), ligne[1].encode())
        except ValueError:
            valide = False
    if not valide:
        raison = "carte_inconnue" if not ligne else ("pas_de_mot_de_passe" if not ligne[1] else "mot_de_passe_incorrect")
        ks.journaliser(conn, "echec_auth", numero_carte=numero, usager_id=usager_id, poste_id=poste_id,
                       adresse_ip=ip, details={"raison": raison}, quand=now)
        raise HTTPException(401, "Numéro de carte ou mot de passe incorrect.")
    return usager_id


def _jeton_lecteur(droits: dict, secondes: int, poste_id=None) -> str:
    """Connecte le lecteur au portail le temps de sa session : ni le portail ni les ressources ne redemandent son mot de passe."""
    charge = {
        "sub": str(droits["usager_id"]), "numero": droits["numero"],
        "nom": droits["nom"] or "", "prenom": droits["prenom"] or "", "type": "patron",
        "exp": datetime.now(timezone.utc) + timedelta(seconds=max(60, secondes)),
    }
    if poste_id:
        charge["kiosk_poste"] = poste_id
    return jwt.encode(charge, _SECRET, algorithm="HS256")


def _session_par_jeton(conn, jeton: Optional[str]) -> Optional[dict]:
    if not jeton:
        return None
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, poste_id, usager_id, debut, fin_prevue, statut, profil_code FROM kiosk_sessions "
                "WHERE jeton_hash=%s", (ks.empreinte(jeton),))
    session = cur.fetchone()
    cur.close()
    return session


def _est_administrateur(authorization: Optional[str]) -> Optional[str]:
    """Rend l'identifiant de l'administrateur porteur de l'en-tête, sinon None."""
    if not authorization or not authorization.startswith("Bearer "):
        return None
    try:
        profil = profil_agent(authorization[7:])
    except HTTPException:
        return None
    if profil.get("role") not in ("admin_general", "demo"):
        return None
    return profil.get("login") or str(profil.get("sub"))


def _agent(user: dict) -> str:
    return user.get("login") or str(user.get("sub"))


def _profil_poste_valide(conn, code: str):
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM kiosk_profils WHERE code=%s AND actif=1 AND pour_poste=1", (code,))
    if not cur.fetchone()[0]:
        cur.close()
        raise HTTPException(400, f"Profil de poste inconnu : {code}")
    cur.close()


def _ressources(conn) -> list:
    """Ressources numériques joignables sans réidentification, par le serveur CAS du SIGB."""
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='cas_actif'")
    ligne = cur.fetchone()
    if not ligne or str(ligne[0]) != "1":
        cur.close()
        return []
    cur.execute("SELECT id, nom, service_url FROM cas_services WHERE actif=1 ORDER BY nom")
    services = [{"id": r[0], "nom": r[1], "url": r[2]} for r in cur.fetchall()]
    cur.close()
    return services


# ══════════════════════════════════════════════════════════════════════════════
#  ADMINISTRATION
# ══════════════════════════════════════════════════════════════════════════════

@router.get("/postes")
def list_postes(conn=Depends(get_db), _=Depends(require_admin_general)):
    reglages = ks.lire_reglages(conn)
    ks.balayer(conn, reglages)
    cur = conn.cursor()
    cur.execute("""
        SELECT p.id, p.nom, p.adresse_ip, p.adresse_mac, p.site_id, p.emplacement,
               p.statut, p.profil_filtrage, p.mode_acces, p.actif, p.derniere_activite, p.created_at,
               p.secret_hash IS NOT NULL AS enrole, p.secret_cree_le,
               s.nom AS site_nom,
               ks.id AS session_id, ks.usager_id, ks.debut, ks.fin_prevue, ks.profil_code,
               ks.minutes_prolongees, ks.jeton_hash IS NULL AS attente_code,
               u.nom AS usager_nom, u.prenom AS usager_prenom, u.numero AS usager_numero
        FROM kiosk_postes p
        LEFT JOIN sites s ON p.site_id = s.id
        LEFT JOIN kiosk_sessions ks ON ks.poste_id = p.id AND ks.statut = 'en_cours'
        LEFT JOIN usagers u ON ks.usager_id = u.id
        ORDER BY p.nom
    """)
    rows = _lignes(cur)
    cur.close()
    return _avec_temps_restant(rows, reglages)


def _ecrire_poste(conn, data: PosteIn, poste_id=None):
    _profil_poste_valide(conn, data.profil_filtrage)
    if data.mode_acces not in ks.MODES_ACCES:
        raise HTTPException(400, "Mode d'accès inconnu.")
    valeurs = (data.nom, data.adresse_ip, data.adresse_mac, data.site_id, data.emplacement,
               data.profil_filtrage, data.mode_acces)
    cur = conn.cursor()
    try:
        if poste_id:
            cur.execute("UPDATE kiosk_postes SET nom=%s, adresse_ip=%s, adresse_mac=%s, site_id=%s, emplacement=%s, "
                        "profil_filtrage=%s, mode_acces=%s WHERE id=%s", valeurs + (poste_id,))
            cur.execute("SELECT id FROM kiosk_postes WHERE id=%s", (poste_id,))
            if not cur.fetchone():
                raise HTTPException(404, "Poste introuvable")
        else:
            cur.execute("INSERT INTO kiosk_postes (nom, adresse_ip, adresse_mac, site_id, emplacement, profil_filtrage, "
                        "mode_acces) VALUES (%s,%s,%s,%s,%s,%s,%s)", valeurs)
            poste_id = cur.lastrowid
        conn.commit()
    except Exception as erreur:
        conn.rollback()
        if "Duplicate entry" in str(erreur):
            raise HTTPException(409, "Un autre poste porte déjà cette adresse MAC.")
        raise
    finally:
        cur.close()
    return poste_id


@router.post("/postes")
def create_poste(data: PosteIn, conn=Depends(get_db), _=Depends(require_admin_general)):
    return {"id": _ecrire_poste(conn, data), "message": "Poste créé"}


@router.put("/postes/{poste_id}")
def update_poste(poste_id: int, data: PosteIn, conn=Depends(get_db), _=Depends(require_admin_general)):
    _ecrire_poste(conn, data, poste_id)
    return {"message": "Poste mis à jour"}


@router.delete("/postes/{poste_id}")
def delete_poste(poste_id: int, conn=Depends(get_db), _=Depends(require_admin_general)):
    cur = conn.cursor()
    cur.execute("DELETE FROM kiosk_postes WHERE id=%s", (poste_id,))
    supprimes = cur.rowcount
    conn.commit()
    cur.close()
    if supprimes == 0:
        raise HTTPException(404, "Poste introuvable")
    return {"message": "Poste supprimé"}


@router.patch("/postes/{poste_id}/statut")
def patch_poste_statut(poste_id: int, data: PosteStatutIn, conn=Depends(get_db), _=Depends(require_admin_general)):
    if data.statut not in ('libre', 'occupe', 'reserve', 'hors_service'):
        raise HTTPException(400, "Statut invalide")
    cur = conn.cursor()
    cur.execute("SELECT id FROM kiosk_postes WHERE id=%s", (poste_id,))
    if not cur.fetchone():
        cur.close()
        raise HTTPException(404, "Poste introuvable")
    cur.execute("UPDATE kiosk_postes SET statut=%s WHERE id=%s", (data.statut, poste_id))
    conn.commit()
    cur.close()
    return {"message": "Statut mis à jour"}


# ── Sessions ─────────────────────────────────────────────────────────────────

@router.post("/postes/{poste_id}/enrolement")
def enrolement_poste(poste_id: int, conn=Depends(get_db), _=Depends(require_admin_general)):
    """Rend le code à saisir sur le poste. Le poste garde son secret actuel tant qu'il n'a pas échangé ce code."""
    return ks.code_d_enrolement(conn, poste_id, ks.lire_reglages(conn))


@router.delete("/postes/{poste_id}/secret")
def revoquer_secret_poste(poste_id: int, conn=Depends(get_db), user=Depends(require_admin_general)):
    ks.revoquer_poste(conn, poste_id, ks.lire_reglages(conn), _agent(user))
    return {"message": "Secret du poste révoqué"}


@router.get("/sessions")
def list_sessions(statut: Optional[str] = Query(None), conn=Depends(get_db), _=Depends(require_admin_general)):
    reglages = ks.lire_reglages(conn)
    ks.balayer(conn, reglages)
    cur = conn.cursor()
    sql = """
        SELECT ks.id, ks.poste_id, ks.usager_id, ks.debut, ks.fin_prevue, ks.fin_effective,
               ks.statut, ks.minutes_utilisees, ks.minutes_prolongees, ks.profil_code, ks.origine,
               p.nom AS poste_nom,
               u.nom AS usager_nom, u.prenom AS usager_prenom, u.numero AS usager_numero
        FROM kiosk_sessions ks
        JOIN kiosk_postes p ON ks.poste_id = p.id
        JOIN usagers u ON ks.usager_id = u.id
    """
    params = []
    if statut:
        sql += " WHERE ks.statut = %s"
        params.append(statut)
    sql += " ORDER BY ks.debut DESC LIMIT 200"
    cur.execute(sql, params)
    rows = _lignes(cur)
    cur.close()
    return _avec_temps_restant(rows, reglages)


def _reponse_session(session: dict) -> dict:
    reponse = {k: _valeur(v) for k, v in session.items() if k not in ("droits", "jeton")}
    droits = session["droits"]
    reponse["usager"] = {"prenom": droits["prenom"], "nom": droits["nom"], "numero": droits["numero"],
                         "profil": (droits["profil"] or {}).get("libelle")}
    return reponse


@router.post("/sessions")
def start_session(data: SessionIn, request: Request, conn=Depends(get_db), user=Depends(require_admin_general)):
    """Un agent ouvre la session : le lecteur saisit sur le poste le code affiché ici."""
    reglages = ks.lire_reglages(conn)
    session = ks.ouvrir_session(conn, data.poste_id, data.usager_id, reglages, duree=data.duree_minutes,
                                origine="agent", agent=True, adresse_ip=_client_ip(request))
    return {**_reponse_session(session), **ks.code_de_session(conn, session["id"], reglages)}


@router.post("/sessions/{session_id}/code")
def nouveau_code_session(session_id: int, conn=Depends(get_db), _=Depends(require_admin_general)):
    """Un nouveau code remplace le précédent : perdu, expiré, ou lecteur changé de place après une panne."""
    return ks.code_de_session(conn, session_id, ks.lire_reglages(conn))


@router.post("/sessions/{session_id}/prolonger")
def prolonger(session_id: int, data: ProlongationIn, conn=Depends(get_db), user=Depends(require_admin_general)):
    reglages = ks.lire_reglages(conn)
    fin = ks.prolonger_session(conn, session_id, data.minutes, reglages, _agent(user), forcer=data.forcer)
    return _avec_temps_restant([{"message": "Session prolongée", "fin_prevue": fin.isoformat()}], reglages)[0]


@router.post("/sessions/{session_id}/terminer")
def end_session(session_id: int, conn=Depends(get_db),
                x_kiosk_session: Optional[str] = Header(None),
                authorization: Optional[str] = Header(None)):
    """Clôt une session : le poste présente son jeton, ou un administrateur s'identifie."""
    session = _session_par_jeton(conn, x_kiosk_session)
    agent = _est_administrateur(authorization)
    if not agent and not (session and session["id"] == session_id):
        raise HTTPException(403, "Jeton de session requis.")
    minutes = ks.terminer_session(conn, session_id, ks.lire_reglages(conn), par=agent)
    return {"message": "Session terminée", "minutes_utilisees": minutes}


# ── Réservations ─────────────────────────────────────────────────────────────

@router.get("/reservations")
def list_reservations(
    date_resa: Optional[str] = Query(None, alias="date"),
    site_id: Optional[int] = Query(None),
    conn=Depends(get_db),
    _=Depends(require_admin_general),
):
    ks.balayer(conn, ks.lire_reglages(conn))
    cur = conn.cursor()
    sql = """
        SELECT r.id, r.poste_id, r.usager_id, r.site_id, r.date_resa,
               r.heure_debut, r.heure_fin, r.statut, r.origine, r.created_at,
               p.nom AS poste_nom,
               u.nom AS usager_nom, u.prenom AS usager_prenom, u.numero AS usager_numero,
               s.nom AS site_nom
        FROM kiosk_reservations r
        LEFT JOIN kiosk_postes p ON r.poste_id = p.id
        JOIN usagers u ON r.usager_id = u.id
        JOIN sites s ON r.site_id = s.id
    """
    where, params = [], []
    if date_resa:
        where.append("r.date_resa = %s")
        params.append(date_resa)
    if site_id:
        where.append("r.site_id = %s")
        params.append(site_id)
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY r.date_resa, r.heure_debut"
    cur.execute(sql, params)
    rows = _lignes(cur)
    cur.close()
    return rows


@router.post("/reservations")
def create_reservation(data: ReservationIn, conn=Depends(get_db), _=Depends(require_admin_general)):
    return ks.creer_reservation(conn, data.usager_id, data.site_id, data.date_resa, data.heure_debut, data.heure_fin,
                                ks.lire_reglages(conn), poste_id=data.poste_id, origine="agent", agent=True)


@router.delete("/reservations/{resa_id}")
def cancel_reservation(resa_id: int, conn=Depends(get_db), _=Depends(require_admin_general)):
    cur = conn.cursor()
    cur.execute("UPDATE kiosk_reservations SET statut='annulee' WHERE id=%s AND statut='confirmee'", (resa_id,))
    annulees = cur.rowcount
    conn.commit()
    cur.close()
    if annulees == 0:
        raise HTTPException(404, "Réservation introuvable ou déjà annulée")
    return {"message": "Réservation annulée"}


# ── Tableau de bord et statistiques ──────────────────────────────────────────

@router.get("/stats")
def kiosk_stats(conn=Depends(get_db), _=Depends(require_admin_general)):
    reglages = ks.lire_reglages(conn)
    ks.balayer(conn, reglages)
    jour = ks.maintenant(reglages).date()
    debut, fin = datetime.combine(jour, time.min), datetime.combine(jour, time.max)
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM kiosk_postes WHERE actif=1")
    total = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM kiosk_postes WHERE actif=1 AND statut='libre'")
    libres = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM kiosk_sessions WHERE debut BETWEEN %s AND %s", (debut, fin))
    sessions_today = cur.fetchone()[0]
    cur.execute("SELECT COALESCE(AVG(minutes_utilisees), 0) FROM kiosk_sessions "
                "WHERE debut BETWEEN %s AND %s AND statut IN ('terminee', 'expiree')", (debut, fin))
    avg_min = round(float(cur.fetchone()[0] or 0), 1)
    cur.close()
    return {"postes_total": total, "postes_libres": libres, "sessions_aujourd_hui": sessions_today,
            "temps_moyen_minutes": avg_min}


def _bilan(conn, du: date, au: date, site_id: Optional[int], instant: datetime) -> dict:
    """Bilan calculé sur les sessions réelles, sur toute période."""
    debut, fin = datetime.combine(du, time.min), datetime.combine(au, time.max)
    filtre_site = " AND p.site_id=%s" if site_id else ""
    base = [debut, fin] + ([site_id] if site_id else [])
    # Une session en cours compte pour le temps déjà écoulé.
    minutes = "IF(ks.statut='en_cours', GREATEST(0, TIMESTAMPDIFF(MINUTE, ks.debut, LEAST(ks.fin_prevue, %s))), ks.minutes_utilisees)"
    now = min(instant, datetime.combine(au, time.max))
    cur = conn.cursor()
    de_sessions = ("FROM kiosk_sessions ks JOIN kiosk_postes p ON p.id=ks.poste_id "
                   "LEFT JOIN usagers u ON u.id=ks.usager_id "
                   "LEFT JOIN types_abonnement ta ON ta.id=u.type_abonnement_id "
                   f"WHERE ks.debut BETWEEN %s AND %s AND ks.statut<>'annulee'{filtre_site}")
    cur.execute(f"SELECT COUNT(*), COUNT(DISTINCT ks.usager_id), COALESCE(SUM({minutes}),0), "
                f"COALESCE(SUM(ks.minutes_prolongees),0) {de_sessions}", [now] + base)
    nb, lecteurs, total, prolongees = cur.fetchone()
    total = int(total)

    def groupe(expression, alias):
        cur.execute(f"SELECT {expression} AS {alias}, COUNT(*) AS sessions, COALESCE(SUM({minutes}),0) AS minutes "
                    f"{de_sessions} GROUP BY 1 ORDER BY 1", [now] + base)
        return [{alias: _valeur(r[0]) if r[0] is not None else "", "sessions": r[1], "minutes": int(r[2])}
                for r in cur.fetchall()]

    resultat = {
        "du": du.isoformat(), "au": au.isoformat(),
        "sessions": nb, "lecteurs_distincts": lecteurs, "minutes_totales": total,
        "minutes_prolongees": int(prolongees),
        "duree_moyenne": round(total / nb, 1) if nb else 0,
        "par_jour": groupe("DATE(ks.debut)", "jour"),
        "par_heure": groupe("HOUR(ks.debut)", "heure"),
        "par_poste": groupe("p.nom", "poste"),
        "par_profil": groupe("COALESCE(ks.profil_code, 'non renseigné')", "profil"),
        "par_categorie": groupe("COALESCE(ta.nom, 'sans catégorie')", "categorie"),
    }

    filtre_resa = " AND site_id=%s" if site_id else ""
    cur.execute("SELECT statut, COUNT(*) FROM kiosk_reservations WHERE date_resa BETWEEN %s AND %s"
                f"{filtre_resa} GROUP BY statut", [du, au] + ([site_id] if site_id else []))
    resultat["reservations"] = dict(cur.fetchall())

    cur.execute("SELECT statut, COUNT(*), COALESCE(SUM(pages*copies),0), COALESCE(SUM(credits),0) "
                "FROM kiosk_impressions WHERE created_at BETWEEN %s AND %s GROUP BY statut", (debut, fin))
    resultat["impressions"] = [{"statut": r[0], "travaux": r[1], "pages": int(r[2]), "credits": int(r[3])}
                               for r in cur.fetchall()]
    cur.close()
    return resultat


def _bornes(du: Optional[date], au: Optional[date], reglages: dict) -> tuple:
    fin = au or ks.maintenant(reglages).date()
    return du or fin - timedelta(days=29), fin


@router.get("/stats/usage")
def stats_usage(du: Optional[date] = None, au: Optional[date] = None, site_id: Optional[int] = None,
                conn=Depends(get_db), _=Depends(require_admin_general)):
    reglages = ks.lire_reglages(conn)
    ks.balayer(conn, reglages)
    debut, fin = _bornes(du, au, reglages)
    if fin < debut:
        raise HTTPException(400, "La date de fin précède la date de début.")
    return _bilan(conn, debut, fin, site_id, ks.maintenant(reglages))


@router.get("/stats/usage.csv")
def stats_usage_csv(du: Optional[date] = None, au: Optional[date] = None, site_id: Optional[int] = None,
                    conn=Depends(get_db), _=Depends(require_admin_general)):
    reglages = ks.lire_reglages(conn)
    debut, fin = _bornes(du, au, reglages)
    bilan = _bilan(conn, debut, fin, site_id, ks.maintenant(reglages))
    sortie = io.StringIO()
    ecrire = csv.writer(sortie, delimiter=";")
    ecrire.writerow(["Axe", "Valeur", "Sessions", "Minutes"])
    axes = (("Jour", "par_jour", "jour"), ("Heure", "par_heure", "heure"), ("Poste", "par_poste", "poste"),
            ("Profil", "par_profil", "profil"), ("Catégorie", "par_categorie", "categorie"))
    for libelle, liste, cle in axes:
        for ligne in bilan[liste]:
            ecrire.writerow([libelle, ligne[cle], ligne["sessions"], ligne["minutes"]])
    return Response("﻿" + sortie.getvalue(), media_type="text/csv; charset=utf-8", headers={
        "Content-Disposition": f'attachment; filename="epn-{debut}-{fin}.csv"'})


@router.get("/config")
def kiosk_config(conn=Depends(get_db), _=Depends(get_current_user)):
    return {"actif": _module_actif(conn)}


# ── Réglages ─────────────────────────────────────────────────────────────────

@router.get("/reglages")
def lire_reglages(conn=Depends(get_db), _=Depends(require_admin_general)):
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle=%s", (ks.CLE_FILTRAGE,))
    ligne = cur.fetchone()
    cur.close()
    return {"valeurs": ks.lire_reglages(conn), "cle_filtrage_generee": bool(ligne and ligne[0]),
            "module_actif": _module_actif(conn), "modes_acces": list(ks.MODES_ACCES)}


@router.put("/reglages")
def ecrire_reglages(data: ReglagesIn, conn=Depends(get_db), _=Depends(require_admin_general)):
    actuels = ks.lire_reglages(conn)
    nouveaux = dict(actuels)
    for cle, valeur in data.valeurs.items():
        if cle not in ks.REGLAGES:
            raise HTTPException(400, f"Réglage inconnu : {cle}")
        if isinstance(ks.REGLAGES[cle][0], int):
            try:
                nouveaux[cle] = int(valeur)
            except (TypeError, ValueError):
                raise HTTPException(400, f"Valeur entière attendue pour {ks.REGLAGES[cle][1]}")
            if nouveaux[cle] < 0:
                raise HTTPException(400, f"Valeur négative refusée pour {ks.REGLAGES[cle][1]}")
        else:
            nouveaux[cle] = str(valeur or "").strip()
    if not 1 <= nouveaux["kiosk_duree_min"] <= nouveaux["kiosk_duree_session"] <= nouveaux["kiosk_duree_max"]:
        raise HTTPException(400, "Le créneau courant doit rester entre la durée la plus courte et la plus longue.")
    if nouveaux["kiosk_code_session_duree"] < 1 or nouveaux["kiosk_code_enrolement_duree"] < 1:
        raise HTTPException(400, "Un code doit rester valable au moins une minute.")
    if nouveaux["kiosk_impression_url"]:
        try:
            ipp.adresses(nouveaux["kiosk_impression_url"])
        except ipp.ErreurImpression as erreur:
            raise HTTPException(400, str(erreur))
    try:
        from zoneinfo import ZoneInfo
        ZoneInfo(nouveaux["kiosk_fuseau"])
    except Exception:
        raise HTTPException(400, "Fuseau horaire inconnu : attendu par exemple Europe/Paris.")
    for cle, valeur in nouveaux.items():
        if valeur != actuels[cle]:
            ks.ecrire_reglage(conn, cle, valeur, ks.REGLAGES[cle][1])
    conn.commit()
    return {"message": "Réglages enregistrés", "valeurs": nouveaux}


@router.post("/cle-filtrage")
def generer_cle_filtrage(conn=Depends(get_db), _=Depends(require_admin_general)):
    """Rend la clé une seule fois : la base n'en garde que l'empreinte."""
    cle = secrets.token_urlsafe(32)
    ks.ecrire_reglage(conn, ks.CLE_FILTRAGE, ks.empreinte(cle), "Empreinte de la clé du serveur de filtrage")
    conn.commit()
    return {"cle": cle}


# ── Profils, catégories, lecteurs ────────────────────────────────────────────

@router.get("/profils")
def list_profils(conn=Depends(get_db), _=Depends(require_admin_general)):
    return ks.lire_profils(conn, seulement_actifs=False)


def _ecrire_profil(conn, data: ProfilIn, profil_id=None):
    code = data.code.strip().lower()
    if not re.fullmatch(r"[a-z0-9_-]{1,40}", code):
        raise HTTPException(400, "Le code ne prend que des minuscules sans accent, des chiffres, le tiret et le souligné.")
    if not data.libelle.strip():
        raise HTTPException(400, "Le libellé est obligatoire.")
    if data.age_min is not None and data.age_max is not None and data.age_min > data.age_max:
        raise HTTPException(400, "L'âge minimal dépasse l'âge maximal.")
    valeurs = (code, data.libelle.strip(), data.age_min, data.age_max, data.severite, data.categories_bloquees or "",
               int(data.acces), data.duree_max_minutes or None, int(data.pour_usager), int(data.pour_poste),
               int(data.sans_identification), int(data.actif), data.ordre)
    cur = conn.cursor()
    try:
        if profil_id:
            cur.execute("SELECT code FROM kiosk_profils WHERE id=%s", (profil_id,))
            ancien = cur.fetchone()
            if not ancien:
                raise HTTPException(404, "Profil introuvable")
            if ancien[0] != code:
                raise HTTPException(409, "Le code d'un profil ne change pas : créez-en un autre.")
            cur.execute("UPDATE kiosk_profils SET code=%s, libelle=%s, age_min=%s, age_max=%s, severite=%s, "
                        "categories_bloquees=%s, acces=%s, duree_max_minutes=%s, pour_usager=%s, pour_poste=%s, "
                        "sans_identification=%s, actif=%s, ordre=%s WHERE id=%s", valeurs + (profil_id,))
        else:
            cur.execute("INSERT INTO kiosk_profils (code, libelle, age_min, age_max, severite, categories_bloquees, "
                        "acces, duree_max_minutes, pour_usager, pour_poste, sans_identification, actif, ordre) "
                        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)", valeurs)
            profil_id = cur.lastrowid
        conn.commit()
    except Exception as erreur:
        conn.rollback()
        if "Duplicate entry" in str(erreur):
            raise HTTPException(409, "Ce code de profil existe déjà.")
        raise
    finally:
        cur.close()
    return profil_id


@router.post("/profils")
def create_profil(data: ProfilIn, conn=Depends(get_db), _=Depends(require_admin_general)):
    return {"id": _ecrire_profil(conn, data), "message": "Profil créé"}


@router.put("/profils/{profil_id}")
def update_profil(profil_id: int, data: ProfilIn, conn=Depends(get_db), _=Depends(require_admin_general)):
    _ecrire_profil(conn, data, profil_id)
    return {"message": "Profil mis à jour"}


@router.delete("/profils/{profil_id}")
def delete_profil(profil_id: int, conn=Depends(get_db), _=Depends(require_admin_general)):
    cur = conn.cursor()
    cur.execute("SELECT code FROM kiosk_profils WHERE id=%s", (profil_id,))
    ligne = cur.fetchone()
    if not ligne:
        cur.close()
        raise HTTPException(404, "Profil introuvable")
    cur.execute("""
        SELECT (SELECT COUNT(*) FROM kiosk_postes WHERE profil_filtrage=%s)
             + (SELECT COUNT(*) FROM kiosk_usager_reglages WHERE profil_code=%s)
             + (SELECT COUNT(*) FROM types_abonnement WHERE kiosk_profil_defaut=%s)
    """, (ligne[0], ligne[0], ligne[0]))
    if cur.fetchone()[0]:
        cur.close()
        raise HTTPException(409, "Un poste, un lecteur ou une catégorie emploie ce profil : désactivez-le plutôt.")
    cur.execute("DELETE FROM kiosk_profils WHERE id=%s", (profil_id,))
    conn.commit()
    cur.close()
    return {"message": "Profil supprimé"}


@router.get("/categories")
def list_categories(conn=Depends(get_db), _=Depends(require_admin_general)):
    cur = conn.cursor()
    cur.execute("SELECT id, nom, actif, kiosk_acces, kiosk_duree_max, kiosk_profil_defaut, kiosk_credits_mensuels, "
                "minutes_internet_jour, minutes_internet_semaine FROM types_abonnement ORDER BY nom")
    rows = _lignes(cur)
    cur.close()
    return rows


@router.put("/categories/{categorie_id}")
def update_categorie(categorie_id: int, data: CategorieIn, conn=Depends(get_db), _=Depends(require_admin_general)):
    if data.minutes_internet_jour < 0 or data.minutes_internet_semaine < 0:
        raise HTTPException(400, "Un quota ne peut pas être négatif.")
    cur = conn.cursor()
    cur.execute("SELECT id FROM types_abonnement WHERE id=%s", (categorie_id,))
    if not cur.fetchone():
        cur.close()
        raise HTTPException(404, "Catégorie introuvable")
    cur.execute("UPDATE types_abonnement SET kiosk_acces=%s, kiosk_duree_max=%s, kiosk_profil_defaut=%s, "
                "kiosk_credits_mensuels=%s, minutes_internet_jour=%s, minutes_internet_semaine=%s WHERE id=%s",
                (int(data.kiosk_acces), data.kiosk_duree_max or None, data.kiosk_profil_defaut or None,
                 data.kiosk_credits_mensuels, data.minutes_internet_jour, data.minutes_internet_semaine, categorie_id))
    conn.commit()
    cur.close()
    return {"message": "Catégorie mise à jour"}


def _situation_lecteur(conn, usager_id: int, reglages: dict, droits=None) -> dict:
    droits = droits or ks.droits_lecteur(conn, usager_id, reglages)
    now = ks.maintenant(reglages)
    cur = conn.cursor()
    cur.execute("SELECT delta, motif, agent, commentaire, travail_id, created_at FROM kiosk_credits_mouvements "
                "WHERE usager_id=%s ORDER BY id DESC LIMIT 20", (usager_id,))
    mouvements = _lignes(cur)
    cur.close()
    return {
        "droits": {k: v for k, v in droits.items() if k != "credits_categorie"},
        "quota": ks.quota(conn, usager_id, droits["quota_jour"], droits["quota_semaine"], now),
        "solde_credits": ks.solde_credits(conn, usager_id, reglages, droits),
        "mouvements": mouvements,
    }


@router.get("/lecteurs/{usager_id}")
def situation_lecteur(usager_id: int, conn=Depends(get_db), _=Depends(require_admin_general)):
    return _situation_lecteur(conn, usager_id, ks.lire_reglages(conn))


@router.put("/lecteurs/{usager_id}/profil")
def imposer_profil(usager_id: int, data: ProfilLecteurIn, conn=Depends(get_db), _=Depends(require_admin_general)):
    reglages = ks.lire_reglages(conn)
    ks.droits_lecteur(conn, usager_id, reglages)
    code = data.profil_code or None
    cur = conn.cursor()
    if code:
        cur.execute("SELECT COUNT(*) FROM kiosk_profils WHERE code=%s AND actif=1 AND pour_usager=1", (code,))
        if not cur.fetchone()[0]:
            cur.close()
            raise HTTPException(400, "Profil de lecteur inconnu.")
    cur.execute("INSERT INTO kiosk_usager_reglages (usager_id, profil_code) VALUES (%s,%s) "
                "ON DUPLICATE KEY UPDATE profil_code=VALUES(profil_code)", (usager_id, code))
    conn.commit()
    cur.close()
    return _situation_lecteur(conn, usager_id, reglages)


@router.post("/lecteurs/{usager_id}/credits")
def ajuster_credits(usager_id: int, data: CreditsIn, conn=Depends(get_db), user=Depends(require_admin_general)):
    if data.delta == 0:
        raise HTTPException(400, "Indiquez un nombre de crédits à ajouter ou à retirer.")
    reglages = ks.lire_reglages(conn)
    ks.ajuster_credits(conn, usager_id, data.delta, reglages, _agent(user), data.commentaire)
    return _situation_lecteur(conn, usager_id, reglages)


# ── Impression : écran d'administration ──────────────────────────────────────

_COLONNES_TRAVAIL = ("i.id, i.usager_id, i.poste_id, i.origine, i.nom_fichier, i.type_mime, i.taille, i.pages, i.copies, "
                     "i.couleur, i.recto_verso, i.credits, i.statut, i.job_cups_id, i.erreur, i.created_at, i.envoye_at, "
                     "i.termine_at")


@router.get("/impression/travaux")
def list_travaux(statut: Optional[str] = Query(None), limit: int = Query(200, le=1000),
                 conn=Depends(get_db), _=Depends(require_admin_general)):
    ks.balayer(conn, ks.lire_reglages(conn))
    sql = (f"SELECT {_COLONNES_TRAVAIL}, u.nom AS usager_nom, u.prenom AS usager_prenom, u.numero AS usager_numero, "
           "p.nom AS poste_nom FROM kiosk_impressions i JOIN usagers u ON u.id=i.usager_id "
           "LEFT JOIN kiosk_postes p ON p.id=i.poste_id")
    params: list = []
    if statut:
        sql += " WHERE i.statut=%s"
        params.append(statut)
    sql += " ORDER BY i.id DESC LIMIT %s"
    params.append(limit)
    cur = conn.cursor()
    cur.execute(sql, params)
    rows = _lignes(cur)
    cur.close()
    return rows


@router.post("/impression/travaux/{travail_id}/lancer")
def lancer_travail(travail_id: int, conn=Depends(get_db), user=Depends(require_admin_general)):
    return ks.lancer_impression(conn, travail_id, ks.lire_reglages(conn), agent=_agent(user))


@router.post("/impression/travaux/{travail_id}/annuler")
def annuler_travail(travail_id: int, conn=Depends(get_db), _=Depends(require_admin_general)):
    return _annuler_travail(conn, travail_id)


@router.post("/impression/travaux/{travail_id}/actualiser")
def actualiser_travail(travail_id: int, conn=Depends(get_db), _=Depends(require_admin_general)):
    return {"statut": ks.actualiser_travail(conn, travail_id, ks.lire_reglages(conn))}


@router.post("/impression/tester")
def tester_file(data: TestFileIn, conn=Depends(get_db), _=Depends(require_admin_general)):
    """Interroge la file sans rien imprimer : ce contrôle dit si l'adresse répond, pas si le papier sort."""
    reglages = ks.lire_reglages(conn)
    url = (data.url or reglages["kiosk_impression_url"] or "").strip()
    if not url:
        raise HTTPException(400, "Indiquez l'adresse de la file.")
    try:
        return ipp.etat_file(url, reglages["kiosk_impression_utilisateur"])
    except ipp.ErreurImpression as erreur:
        raise HTTPException(502, str(erreur))


def _annuler_travail(conn, travail_id: int, usager_id: Optional[int] = None) -> dict:
    cur = conn.cursor()
    cur.execute("SELECT usager_id FROM kiosk_impressions WHERE id=%s", (travail_id,))
    ligne = cur.fetchone()
    if not ligne or (usager_id is not None and ligne[0] != usager_id):
        cur.close()
        raise HTTPException(404, "Document introuvable")
    cur.execute("UPDATE kiosk_impressions SET statut='annule', contenu=NULL "
                "WHERE id=%s AND statut IN ('en_attente','erreur')", (travail_id,))
    annules = cur.rowcount
    conn.commit()
    cur.close()
    if not annules:
        raise HTTPException(409, "Ce document est déjà parti à l'impression.")
    return {"message": "Document retiré"}


# ── Journal (traçabilité légale) ─────────────────────────────────────────────

@router.get("/logs")
def list_logs(
    date_debut: Optional[str] = Query(None, description="YYYY-MM-DD"),
    date_fin: Optional[str] = Query(None, description="YYYY-MM-DD"),
    type_evenement: Optional[str] = Query(None),
    usager_id: Optional[int] = Query(None),
    numero_carte: Optional[str] = Query(None),
    limit: int = Query(200, le=1000),
    conn=Depends(get_db),
    _=Depends(require_admin_general),
):
    """Consultation du journal : traçabilité légale (décret 2006-358)."""
    cur = conn.cursor()
    sql = """
        SELECT l.id, l.usager_id, l.poste_id, l.session_id, l.type_evenement,
               l.adresse_ip, l.numero_carte, l.details, l.created_at,
               u.nom AS usager_nom, u.prenom AS usager_prenom, u.numero AS usager_numero,
               p.nom AS poste_nom
        FROM kiosk_logs l
        LEFT JOIN usagers u ON l.usager_id = u.id
        LEFT JOIN kiosk_postes p ON l.poste_id = p.id
    """
    where, params = [], []
    if date_debut:
        where.append("l.created_at >= %s")
        params.append(date_debut + " 00:00:00")
    if date_fin:
        where.append("l.created_at <= %s")
        params.append(date_fin + " 23:59:59")
    if type_evenement:
        where.append("l.type_evenement = %s")
        params.append(type_evenement)
    if usager_id:
        where.append("l.usager_id = %s")
        params.append(usager_id)
    if numero_carte:
        where.append("l.numero_carte LIKE %s")
        params.append(f"%{numero_carte}%")
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY l.created_at DESC LIMIT %s"
    params.append(limit)
    cur.execute(sql, params)
    rows = []
    for d in _lignes(cur):
        if d.get('details') and isinstance(d['details'], str):
            try:
                d['details'] = json.loads(d['details'])
            except (json.JSONDecodeError, TypeError):
                pass
        rows.append(d)
    cur.close()
    return rows


@router.get("/logs/stats")
def logs_stats(jours: int = Query(30, description="Nombre de jours"), conn=Depends(get_db),
               _=Depends(require_admin_general)):
    cur = conn.cursor()
    cur.execute("SELECT type_evenement, COUNT(*) FROM kiosk_logs "
                "WHERE created_at >= DATE_SUB(NOW(), INTERVAL %s DAY) GROUP BY type_evenement", (jours,))
    par_type = dict(cur.fetchall())
    cur.execute("SELECT COUNT(DISTINCT numero_carte) FROM kiosk_logs WHERE type_evenement='echec_auth' "
                "AND created_at >= DATE_SUB(NOW(), INTERVAL %s DAY)", (jours,))
    cartes_echec = cur.fetchone()[0]
    cur.close()
    return {"periode_jours": jours, "par_type": par_type, "cartes_distinctes_echec": cartes_echec}


# ── Configuration du démarrage réseau ────────────────────────────────────────

@router.get("/pxe-config")
def pxe_config(conn=Depends(get_db), _=Depends(require_admin_general)):
    cur = conn.cursor()
    cur.execute("SELECT nom, adresse_mac, adresse_ip FROM kiosk_postes "
                "WHERE actif=1 AND adresse_mac IS NOT NULL AND adresse_ip IS NOT NULL ORDER BY nom")
    isc, dnsmasq = [], []
    for nom, mac, ip in cur.fetchall():
        slug = re.sub(r"[^a-z0-9_-]+", "-", nom.lower()).strip("-") or "poste"
        isc.append(f"host {slug.replace('-', '_')} {{\n  hardware ethernet {mac};\n  fixed-address {ip};\n}}")
        dnsmasq.append(f"dhcp-host={mac},{ip},{slug}")
    cur.close()
    return {"config": "\n\n".join(isc), "config_dnsmasq": "\n".join(dnsmasq), "count": len(isc)}


# ══════════════════════════════════════════════════════════════════════════════
#  PORTE DU POSTE
# ══════════════════════════════════════════════════════════════════════════════

def _reponse_au_poste(session: dict, droits: dict, poste_id: int, reglages: dict) -> dict:
    """Seul chemin vers le jeton du lecteur depuis le poste : il suit une carte et un mot de passe, ou un code remis par l'accueil."""
    restant = int((session["fin_prevue"] - ks.maintenant(reglages)).total_seconds())
    return {"jeton": session["jeton"], "secondes_restantes": restant,
            "jeton_lecteur": _jeton_lecteur(droits, restant, poste_id)}


@router.post("/poste/enroler")
def poste_enroler(data: CodeIn, conn=Depends(get_db), _rl=_limite_enrolement):
    """Le poste échange le code affiché à l'administrateur contre son secret, rendu cette seule fois."""
    _exiger_module(conn)
    return ks.enroler_poste(conn, data.code, ks.lire_reglages(conn))


@router.get("/poste/etat")
def poste_etat(conn=Depends(get_db), x_kiosk_cle: Optional[str] = Header(None), _rl=_limite_poste):
    """Interrogé par le poste au démarrage puis à l'écran d'accueil : il ne dit que l'état du poste."""
    poste = _poste_du_secret(conn, x_kiosk_cle)
    reglages = ks.lire_reglages(conn)
    ks.balayer(conn, reglages)
    now = ks.maintenant(reglages)
    cur = conn.cursor(dictionary=True)
    cur.execute("UPDATE kiosk_postes SET derniere_activite=%s WHERE id=%s", (now, poste["id"]))
    conn.commit()
    cur.execute("SELECT nom FROM sites WHERE id=%s", (poste["site_id"],))
    site = cur.fetchone()
    cur.execute("SELECT libelle, sans_identification FROM kiosk_profils WHERE code=%s", (poste["profil_filtrage"],))
    profil = cur.fetchone() or {}
    cur.execute("SELECT jeton_hash IS NULL AS sans_jeton, code_hash IS NOT NULL AS avec_code FROM kiosk_sessions "
                "WHERE poste_id=%s AND statut='en_cours'", (poste["id"],))
    session = cur.fetchone()
    cur.execute("SELECT statut FROM kiosk_postes WHERE id=%s", (poste["id"],))
    statut = cur.fetchone()["statut"]
    cur.execute("""
        SELECT heure_debut, heure_fin FROM kiosk_reservations
        WHERE poste_id=%s AND statut='confirmee' AND date_resa=%s AND TIMESTAMP(date_resa, heure_fin)>%s
        ORDER BY heure_debut LIMIT 1
    """, (poste["id"], now.date(), now))
    prochaine = cur.fetchone()
    cur.close()
    return {
        "poste_id": poste["id"], "nom": poste["nom"], "site_id": poste["site_id"],
        "site_nom": site["nom"] if site else None, "emplacement": poste["emplacement"], "statut": statut,
        "mode_acces": poste["mode_acces"], "profil": poste["profil_filtrage"],
        "profil_libelle": profil.get("libelle"), "sans_identification": bool(profil.get("sans_identification")),
        "occupe": bool(session), "attente_code": bool(session and (session["sans_jeton"] or session["avec_code"])),
        "prochaine_reservation": {"debut": str(prochaine["heure_debut"])[:5], "fin": str(prochaine["heure_fin"])[:5]}
        if prochaine else None,
        "duree_session": reglages["kiosk_duree_session"],
        "reservation_active": bool(reglages["kiosk_resa_active"]),
        "impression_active": bool(reglages["kiosk_impression_active"]),
    }


@router.post("/poste/ouvrir")
def poste_ouvrir(data: IdentificationPosteIn, request: Request, conn=Depends(get_db),
                 x_kiosk_cle: Optional[str] = Header(None), _rl=_limite_poste):
    """Le lecteur s'identifie devant le poste et reçoit un jeton de session."""
    poste = _poste_du_secret(conn, x_kiosk_cle)
    reglages = ks.lire_reglages(conn)
    ip = _client_ip(request)
    usager_id = _identifier_lecteur(conn, data.numero_carte.strip(), data.mot_de_passe, reglages, poste["id"], ip)
    session = ks.ouvrir_session(conn, poste["id"], usager_id, reglages, duree=data.duree_minutes,
                                origine="poste", adresse_ip=ip)
    return {**_reponse_session(session), **_reponse_au_poste(session, session["droits"], poste["id"], reglages)}


@router.post("/poste/code")
def poste_code(data: CodeIn, conn=Depends(get_db), x_kiosk_cle: Optional[str] = Header(None), _rl=_limite_poste):
    """Le lecteur saisit le code remis par l'accueil : le poste reprend la session ouverte par l'agent."""
    poste = _poste_du_secret(conn, x_kiosk_cle)
    reglages = ks.lire_reglages(conn)
    session = ks.remettre_session(conn, poste["id"], data.code.strip(), reglages)
    droits = ks.droits_lecteur(conn, session["usager_id"], reglages)
    return {"id": session["id"], "profil_code": session["profil_code"], "fin_prevue": session["fin_prevue"].isoformat(),
            "usager": {"prenom": droits["prenom"], "nom": droits["nom"], "numero": droits["numero"]},
            **_reponse_au_poste(session, droits, poste["id"], reglages)}


@router.post("/poste/identifier")
def poste_identifier(data: IdentificationPosteIn, request: Request, conn=Depends(get_db),
                     x_kiosk_cle: Optional[str] = Header(None), _rl=_limite_poste):
    """Le lecteur s'identifie pour réserver sur place, sans ouvrir de session : le jeton dure dix minutes."""
    poste = _poste_du_secret(conn, x_kiosk_cle)
    reglages = ks.lire_reglages(conn)
    usager_id = _identifier_lecteur(conn, data.numero_carte.strip(), data.mot_de_passe, reglages, poste["id"],
                                    _client_ip(request))
    droits = ks.droits_lecteur(conn, usager_id, reglages)
    if not droits["acces"]:
        raise HTTPException(403, droits["motif_refus"])
    return {"jeton_lecteur": _jeton_lecteur(droits, 600, poste["id"]),
            "usager": {"prenom": droits["prenom"], "nom": droits["nom"], "numero": droits["numero"]}}


@router.post("/heartbeat")
def kiosk_heartbeat(conn=Depends(get_db), x_kiosk_session: Optional[str] = Header(None)):
    """Signal de vie du poste : le jeton de session seul désigne la session."""
    if not x_kiosk_session:
        raise HTTPException(403, "Jeton de session requis.")
    reglages = ks.lire_reglages(conn)
    session = _session_par_jeton(conn, x_kiosk_session)
    if not session:
        # Jeton effacé : la session a expiré, s'est terminée, ou le jeton n'a jamais existé.
        return {"active": False, "statut": "terminee", "minutes_restantes": 0, "secondes_restantes": 0}
    ks.balayer(conn, reglages)
    session = _session_par_jeton(conn, x_kiosk_session)
    if not session or session["statut"] != "en_cours":
        return {"active": False, "statut": "expiree", "minutes_restantes": 0, "secondes_restantes": 0}
    now = ks.maintenant(reglages)
    cur = conn.cursor()
    cur.execute("UPDATE kiosk_postes SET derniere_activite=%s WHERE id=%s", (now, session["poste_id"]))
    conn.commit()
    cur.close()
    restant = int((session["fin_prevue"] - now).total_seconds())
    droits = ks.droits_lecteur(conn, session["usager_id"], reglages)
    return {"active": True, "statut": "en_cours", "session_id": session["id"],
            "fin_prevue": session["fin_prevue"].isoformat(),
            "secondes_restantes": restant, "minutes_restantes": max(0, restant // 60),
            "profil_code": session["profil_code"],
            "jeton_lecteur": _jeton_lecteur(droits, restant, session["poste_id"])}


@router.get("/postes-libres")
def postes_libres(site_id: Optional[int] = Query(None), conn=Depends(get_db)):
    """Postes libres, pour l'affichage public : aucune donnée de lecteur."""
    ks.balayer(conn, ks.lire_reglages(conn))
    cur = conn.cursor()
    sql = """
        SELECT p.id, p.nom, p.emplacement, s.nom AS site_nom
        FROM kiosk_postes p
        LEFT JOIN sites s ON p.site_id = s.id
        WHERE p.actif=1 AND p.statut='libre'
    """
    params = []
    if site_id:
        sql += " AND p.site_id = %s"
        params.append(site_id)
    sql += " ORDER BY p.nom"
    cur.execute(sql, params)
    rows = _lignes(cur)
    cur.close()
    return rows


@router.get("/postes-config")
def postes_config(conn=Depends(get_db), x_kiosk_filtrage: Optional[str] = Header(None)):
    """Adresse et catégories à bloquer de chaque poste, pour le proxy filtrant.

    Le profil appliqué suit la session en cours : le lecteur enfant reste filtré sur un poste adulte.
    """
    _exiger_cle_filtrage(conn, x_kiosk_filtrage)
    ks.balayer(conn, ks.lire_reglages(conn))
    cur = conn.cursor()
    cur.execute("""
        SELECT p.adresse_ip, p.profil_filtrage, COALESCE(s.profil_code, p.profil_filtrage) AS profil_applique,
               f.categories_bloquees, f.sans_identification
        FROM kiosk_postes p
        LEFT JOIN kiosk_sessions s ON s.poste_id=p.id AND s.statut='en_cours'
        LEFT JOIN kiosk_profils f ON f.code=COALESCE(s.profil_code, p.profil_filtrage)
        WHERE p.actif=1 AND p.adresse_ip IS NOT NULL
    """)
    rows = [{"adresse_ip": r[0], "profil_filtrage": r[1], "profil_applique": r[2],
             "categories": [c.strip() for c in (r[3] or "").split(",") if c.strip()],
             "catalogue_seul": bool(r[4])} for r in cur.fetchall()]
    cur.close()
    return rows


# ══════════════════════════════════════════════════════════════════════════════
#  PORTE DU LECTEUR : portail, téléphone, et poste une fois le lecteur identifié
# ══════════════════════════════════════════════════════════════════════════════

def _lecteur(patron: dict) -> int:
    return int(patron["sub"])


def _origine(patron: dict) -> str:
    return "poste" if patron.get("kiosk_poste") else "portail"


@portail_router.get("/etat")
def portail_etat(conn=Depends(get_db), patron=Depends(get_current_patron)):
    """Tout ce que le lecteur doit voir : droits, créneaux, crédits, documents, ressources."""
    _exiger_module(conn)
    reglages = ks.lire_reglages(conn)
    ks.balayer(conn, reglages)
    usager_id = _lecteur(patron)
    droits = ks.droits_lecteur(conn, usager_id, reglages)
    now = ks.maintenant(reglages)
    cur = conn.cursor()
    cur.execute("""
        SELECT r.id, r.date_resa, r.heure_debut, r.heure_fin, r.statut, r.site_id, s.nom AS site_nom, p.nom AS poste_nom
        FROM kiosk_reservations r JOIN sites s ON s.id=r.site_id LEFT JOIN kiosk_postes p ON p.id=r.poste_id
        WHERE r.usager_id=%s AND r.statut='confirmee' ORDER BY r.date_resa, r.heure_debut
    """, (usager_id,))
    reservations = _lignes(cur)
    cur.execute(f"""
        SELECT {_COLONNES_TRAVAIL} FROM kiosk_impressions i
        WHERE i.usager_id=%s AND i.statut NOT IN ('annule','expire') ORDER BY i.id DESC LIMIT 20
    """, (usager_id,))
    travaux = _lignes(cur)
    cur.execute("SELECT DISTINCT s.id, s.nom FROM kiosk_postes p JOIN sites s ON s.id=p.site_id "
                "WHERE p.actif=1 AND p.mode_acces<>'libre' ORDER BY s.nom")
    sites = [{"id": r[0], "nom": r[1]} for r in cur.fetchall()]
    cur.close()
    impression = bool(reglages["kiosk_impression_active"])
    return {
        "acces": droits["acces"], "motif_refus": droits["motif_refus"],
        "profil": (droits["profil"] or {}).get("libelle"), "categorie": droits["categorie"],
        "duree_max": droits["duree_max"], "quota": ks.quota(conn, usager_id, droits["quota_jour"],
                                                            droits["quota_semaine"], now),
        "reservation_active": bool(reglages["kiosk_resa_active"]), "sites": sites,
        "reservations": reservations,
        "duree_session": reglages["kiosk_duree_session"], "duree_min": reglages["kiosk_duree_min"],
        "impression_active": impression,
        "solde_credits": ks.solde_credits(conn, usager_id, reglages, droits) if impression else 0,
        "cout_noir": reglages["kiosk_impression_cout_noir"], "cout_couleur": reglages["kiosk_impression_cout_couleur"],
        "taille_max_mo": min(reglages["kiosk_impression_taille_max"], ks.TAILLE_MAX_ABSOLUE_MO),
        "travaux": travaux, "ressources": _ressources(conn),
    }


@portail_router.get("/disponibilites")
def portail_disponibilites(site_id: int, jour: date = Query(..., alias="date"), duree: Optional[int] = None,
                           conn=Depends(get_db), patron=Depends(get_current_patron)):
    _exiger_module(conn)
    reglages = ks.lire_reglages(conn)
    if duree is not None and not reglages["kiosk_duree_min"] <= duree <= reglages["kiosk_duree_max"]:
        raise HTTPException(400, f"Un créneau dure de {reglages['kiosk_duree_min']} à {reglages['kiosk_duree_max']} minutes.")
    return ks.disponibilites(conn, site_id, jour, duree, reglages)


@portail_router.post("/reservations")
def portail_reserver(data: ReservationLecteurIn, conn=Depends(get_db), patron=Depends(get_current_patron)):
    _exiger_module(conn)
    return ks.creer_reservation(conn, _lecteur(patron), data.site_id, data.date_resa, data.heure_debut, data.heure_fin,
                                ks.lire_reglages(conn), poste_id=data.poste_id, origine=_origine(patron))


@portail_router.delete("/reservations/{resa_id}")
def portail_annuler_reservation(resa_id: int, conn=Depends(get_db), patron=Depends(get_current_patron)):
    cur = conn.cursor()
    cur.execute("UPDATE kiosk_reservations SET statut='annulee' WHERE id=%s AND usager_id=%s AND statut='confirmee'",
                (resa_id, _lecteur(patron)))
    annulees = cur.rowcount
    conn.commit()
    cur.close()
    if not annulees:
        raise HTTPException(404, "Réservation introuvable")
    return {"message": "Réservation annulée"}


@portail_router.post("/impression")
async def portail_deposer(fichier: UploadFile = File(...), copies: int = Form(1), couleur: bool = Form(False),
                          recto_verso: bool = Form(False), conn=Depends(get_db),
                          patron=Depends(get_current_patron)):
    """Dépôt depuis un téléphone connecté ou depuis un poste : le lecteur authentifié seul dépose."""
    _exiger_module(conn)
    contenu = await fichier.read((ks.TAILLE_MAX_ABSOLUE_MO * 1024 * 1024) + 1)
    return ks.deposer_document(conn, _lecteur(patron), fichier.filename, contenu, copies, couleur, recto_verso,
                               ks.lire_reglages(conn), origine=_origine(patron), poste_id=patron.get("kiosk_poste"))


@portail_router.post("/impression/{travail_id}/lancer")
def portail_lancer(travail_id: int, conn=Depends(get_db), patron=Depends(get_current_patron)):
    _exiger_module(conn)
    return ks.lancer_impression(conn, travail_id, ks.lire_reglages(conn), usager_id=_lecteur(patron))


@portail_router.delete("/impression/{travail_id}")
def portail_retirer(travail_id: int, conn=Depends(get_db), patron=Depends(get_current_patron)):
    return _annuler_travail(conn, travail_id, usager_id=_lecteur(patron))
