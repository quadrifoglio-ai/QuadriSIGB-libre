"""
Module PEB — Prêt Entre Bibliothèques.

Gère les demandes entrantes (une bibliothèque partenaire emprunte un de nos
documents) et sortantes (nous empruntons pour un usager un document non détenu
localement). Articulé avec le catalogue (notice_id) et le portail (formulaire de
demande depuis la fiche notice — cf. compte lecteur).
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from typing import Optional
from datetime import date, datetime
from db import get_db
from auth import get_current_user
from routers.opac import get_current_patron

router = APIRouter(prefix="/api/peb", tags=["peb"])

# Statuts partagés entrant/sortant. Le libellé d'affichage dépend du sens (front).
STATUTS = [
    "nouvelle",      # demande créée, pas encore transmise au partenaire
    "transmise",     # transmise au partenaire (ou au réseau Sudoc-PEB)
    "acceptee",      # le partenaire accepte
    "refusee",       # le partenaire refuse
    "expediee",      # document expédié
    "recue",         # document reçu (prêt en cours)
    "retour_envoye", # document renvoyé au prêteur
    "cloturee",      # opération terminée
    "annulee",
]

# ── Schemas ───────────────────────────────────────────────────────────────────

class PebIn(BaseModel):
    sens: str                              # 'entrant' | 'sortant'
    notice_id: Optional[int] = None        # lien catalogue local si applicable
    titre: Optional[str] = None            # description libre si hors catalogue
    auteur: Optional[str] = None
    isbn: Optional[str] = None
    usager_id: Optional[int] = None        # demandeur (sortant)
    partenaire: Optional[str] = None       # bibliothèque fournisseuse/demandeuse
    partenaire_contact: Optional[str] = None
    reference_externe: Optional[str] = None
    date_retour_prevue: Optional[str] = None
    frais: Optional[float] = None
    notes: Optional[str] = None

class PebPatch(BaseModel):
    partenaire: Optional[str] = None
    partenaire_contact: Optional[str] = None
    reference_externe: Optional[str] = None
    date_envoi: Optional[str] = None
    date_retour_prevue: Optional[str] = None
    date_retour_effective: Optional[str] = None
    frais: Optional[float] = None
    notes: Optional[str] = None

class StatutIn(BaseModel):
    statut: str

class DemandePortailIn(BaseModel):
    notice_id: Optional[int] = None
    titre: Optional[str] = None
    auteur: Optional[str] = None
    isbn: Optional[str] = None
    notes: Optional[str] = None

# ── Helpers ───────────────────────────────────────────────────────────────────

PEB_SELECT = """
    SELECT p.id, p.sens, p.statut, p.notice_id, p.titre, p.auteur, p.isbn,
           p.usager_id, p.partenaire, p.partenaire_contact, p.reference_externe,
           p.date_demande, p.date_envoi, p.date_retour_prevue, p.date_retour_effective,
           p.frais, p.notes, p.created_by,
           COALESCE(sz.valeur, p.titre, '[sans titre]') AS titre_affiche,
           COALESCE(szf.valeur, p.auteur, '')           AS auteur_affiche,
           u.nom AS usager_nom, u.prenom AS usager_prenom, u.numero AS usager_numero
    FROM peb_demandes p
    LEFT JOIN zones z       ON z.notice_id = p.notice_id AND z.code = '200'
    LEFT JOIN sous_zones sz ON sz.zone_id = z.id AND sz.code = 'a'
    LEFT JOIN sous_zones szf ON szf.zone_id = z.id AND szf.code = 'f'
    LEFT JOIN usagers u     ON u.id = p.usager_id
"""

def _rows(cur):
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]

def _one(cur):
    cols = [d[0] for d in cur.description]
    row = cur.fetchone()
    return dict(zip(cols, row)) if row else None

def _get(conn, peb_id: int):
    cur = conn.cursor()
    cur.execute(PEB_SELECT + " WHERE p.id = %s", (peb_id,))
    d = _one(cur)
    cur.close()
    if not d:
        raise HTTPException(404, "Demande PEB introuvable")
    return d

def _portail_actif(conn) -> bool:
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='peb_portail_actif'")
    row = cur.fetchone()
    cur.close()
    return bool(row) and str(row[0]) == "1"

# ── Routes professionnelles ─────────────────────────────────────────────────────

@router.get("", summary="Lister les demandes PEB",
            description="Liste filtrable des demandes de prêt entre bibliothèques (entrantes et sortantes).")
def list_peb(
    sens: Optional[str] = Query(None, description="'entrant' ou 'sortant'"),
    statut: Optional[str] = Query(None, description="statut(s) séparés par des virgules"),
    usager_id: Optional[int] = Query(None),
    search: Optional[str] = Query(None),
    limit: int = Query(200, le=500),
    offset: int = Query(0),
    conn=Depends(get_db), _=Depends(get_current_user),
):
    where: list[str] = []
    params: list = []
    if sens:
        where.append("p.sens = %s"); params.append(sens)
    if statut:
        conds = []
        for s in statut.split(","):
            conds.append("p.statut = %s"); params.append(s.strip())
        where.append("(" + " OR ".join(conds) + ")")
    if usager_id:
        where.append("p.usager_id = %s"); params.append(usager_id)
    if search:
        where.append("(p.titre LIKE %s OR p.auteur LIKE %s OR p.partenaire LIKE %s OR p.reference_externe LIKE %s OR sz.valeur LIKE %s)")
        like = f"%{search}%"
        params += [like, like, like, like, like]
    sql = PEB_SELECT
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY p.date_demande DESC LIMIT %s OFFSET %s"
    params += [limit, offset]
    cur = conn.cursor()
    cur.execute(sql, tuple(params))
    rows = _rows(cur)
    cur.close()
    return rows

@router.get("/stats", summary="Statistiques PEB",
            description="Compteurs par sens et par statut, pour le tableau de bord et les rapports d'activité.")
def stats_peb(conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("SELECT sens, statut, COUNT(*) FROM peb_demandes GROUP BY sens, statut")
    par_statut = [{"sens": s, "statut": st, "nombre": n} for (s, st, n) in cur.fetchall()]
    cur.execute("SELECT sens, COUNT(*) FROM peb_demandes GROUP BY sens")
    par_sens = {s: n for (s, n) in cur.fetchall()}
    cur.execute("SELECT COUNT(*) FROM peb_demandes WHERE statut='recue'")
    en_cours = cur.fetchone()[0]
    cur.close()
    return {"par_sens": par_sens, "par_statut": par_statut, "prets_en_cours": en_cours}

@router.get("/{peb_id}", summary="Détail d'une demande PEB")
def get_peb(peb_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    return _get(conn, peb_id)

@router.post("", summary="Créer une demande PEB",
             description="Crée une demande entrante ou sortante. Pour une demande sortante depuis le catalogue, renseigner notice_id ; sinon décrire le document (titre/auteur/ISBN).")
def create_peb(body: PebIn, conn=Depends(get_db), user=Depends(get_current_user)):
    if body.sens not in ("entrant", "sortant"):
        raise HTTPException(422, "sens doit être 'entrant' ou 'sortant'")
    if not body.notice_id and not body.titre:
        raise HTTPException(422, "Renseigner notice_id ou un titre")
    created_by = int(user["sub"]) if str(user.get("sub", "")).isdigit() else None
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO peb_demandes
           (sens, statut, notice_id, titre, auteur, isbn, usager_id, partenaire,
            partenaire_contact, reference_externe, date_retour_prevue, frais, notes, created_by)
           VALUES (%s,'nouvelle',%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (body.sens, body.notice_id, body.titre, body.auteur, body.isbn, body.usager_id,
         body.partenaire, body.partenaire_contact, body.reference_externe,
         body.date_retour_prevue or None, body.frais, body.notes, created_by),
    )
    conn.commit()
    new_id = cur.lastrowid
    cur.close()
    return _get(conn, new_id)

@router.patch("/{peb_id}", summary="Modifier une demande PEB")
def update_peb(peb_id: int, body: PebPatch, conn=Depends(get_db), _=Depends(get_current_user)):
    _get(conn, peb_id)  # 404 si absent
    fields = body.model_dump(exclude_unset=True)
    if not fields:
        return _get(conn, peb_id)
    sets = ", ".join(f"{k} = %s" for k in fields)
    params = list(fields.values()) + [peb_id]
    cur = conn.cursor()
    cur.execute(f"UPDATE peb_demandes SET {sets} WHERE id = %s", tuple(params))
    conn.commit()
    cur.close()
    return _get(conn, peb_id)

@router.post("/{peb_id}/statut", summary="Changer le statut d'une demande PEB",
             description="Fait avancer le workflow. Renseigne automatiquement la date d'expédition (statut 'expediee') et la date de retour effective (statut 'retour_envoye').")
def set_statut(peb_id: int, body: StatutIn, conn=Depends(get_db), _=Depends(get_current_user)):
    if body.statut not in STATUTS:
        raise HTTPException(422, f"statut invalide (attendus : {', '.join(STATUTS)})")
    _get(conn, peb_id)
    cur = conn.cursor()
    cur.execute("UPDATE peb_demandes SET statut = %s WHERE id = %s", (body.statut, peb_id))
    if body.statut == "expediee":
        cur.execute("UPDATE peb_demandes SET date_envoi = COALESCE(date_envoi, CURDATE()) WHERE id = %s", (peb_id,))
    if body.statut == "retour_envoye":
        cur.execute("UPDATE peb_demandes SET date_retour_effective = COALESCE(date_retour_effective, CURDATE()) WHERE id = %s", (peb_id,))
    conn.commit()
    cur.close()
    return _get(conn, peb_id)

@router.delete("/{peb_id}", summary="Supprimer une demande PEB")
def delete_peb(peb_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    _get(conn, peb_id)
    cur = conn.cursor()
    cur.execute("DELETE FROM peb_demandes WHERE id = %s", (peb_id,))
    conn.commit()
    cur.close()
    return {"ok": True}

# ── Routes portail (compte lecteur) ──────────────────────────────────────────────

@router.post("/portail/demande", summary="Demande PEB depuis le portail",
             description="Permet à un usager authentifié de demander, depuis la fiche d'un document indisponible localement, son emprunt auprès d'une autre bibliothèque. Crée une demande sortante au statut 'nouvelle'.")
def demande_portail(body: DemandePortailIn, patron=Depends(get_current_patron), conn=Depends(get_db)):
    if not _portail_actif(conn):
        raise HTTPException(403, "La demande de PEB depuis le portail n'est pas activée.")
    usager_id = int(patron["sub"])
    if not body.notice_id and not body.titre:
        raise HTTPException(422, "Renseigner le document souhaité (notice ou titre)")
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO peb_demandes
           (sens, statut, notice_id, titre, auteur, isbn, usager_id, notes)
           VALUES ('sortant','nouvelle',%s,%s,%s,%s,%s,%s)""",
        (body.notice_id, body.titre, body.auteur, body.isbn, usager_id, body.notes),
    )
    conn.commit()
    new_id = cur.lastrowid
    cur.close()
    return _get(conn, new_id)

@router.get("/portail/mes-demandes", summary="Mes demandes PEB (portail)",
            description="Liste les demandes de prêt entre bibliothèques de l'usager authentifié, affichées dans son compte lecteur.")
def mes_demandes(patron=Depends(get_current_patron), conn=Depends(get_db)):
    usager_id = int(patron["sub"])
    cur = conn.cursor()
    cur.execute(PEB_SELECT + " WHERE p.sens='sortant' AND p.usager_id = %s ORDER BY p.date_demande DESC", (usager_id,))
    rows = _rows(cur)
    cur.close()
    return rows
