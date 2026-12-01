"""
Module Réservations — file d'attente, confirmation, annulation, transit.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from typing import Optional
from datetime import date, datetime, timedelta
from db import get_db
from services import perimetre, statuts_exemplaire, regles_pret, reservations_priorites
from services import guichet_lecteur as guichet
from auth import get_current_user, require_admin_general, require_module_admin

router = APIRouter(prefix="/api/reservations", tags=["reservations"])

DUREE_EXPIRATION_JOURS_DEFAUT = 7

def _get_duree_expiration(conn) -> int:
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='duree_expiration_resa'")
    row = cur.fetchone()
    cur.close()
    return int(row[0]) if row else DUREE_EXPIRATION_JOURS_DEFAUT


# ── Schemas ───────────────────────────────────────────────────────────────────

class ResaIn(BaseModel):
    notice_id: int
    usager_id: int
    exemplaire_id: Optional[int] = None
    site_id: int = 1
    notes: Optional[str] = None

class SuspendreIn(BaseModel):
    date_reprise: Optional[str] = None   # ISO date, None = reprise manuelle

class SupprimerLotIn(BaseModel):
    reservation_ids: list[int]

class PrioriteIn(BaseModel):
    priorite: int

class ReordonnerIn(BaseModel):
    notice_id: int
    ordre: list[int]  # ordered list of resa IDs


# ── Helpers ───────────────────────────────────────────────────────────────────

RESA_SELECT = """
    SELECT r.id, r.notice_id, r.exemplaire_id, r.usager_id, r.site_id,
           r.statut, r.priorite, r.date_resa, r.date_disponible,
           r.date_expiration, r.date_annulation, r.notes,
           COALESCE(sz.valeur,'[sans titre]') AS titre,
           COALESCE(sf.valeur,'')             AS auteur,
           u.nom, u.prenom, u.numero AS numero_usager,
           s.nom AS site_nom, r.exemplaire_demande_id,
           (SELECT ed.code_barres FROM exemplaires ed WHERE ed.id=r.exemplaire_demande_id) AS exemplaire_demande_code
    FROM reservations r
    LEFT JOIN notices n    ON n.id = r.notice_id
    LEFT JOIN zones z      ON z.notice_id = r.notice_id AND z.code='200'
    LEFT JOIN sous_zones sz ON sz.zone_id = z.id AND sz.code='a'
    LEFT JOIN sous_zones sf ON sf.zone_id = z.id AND sf.code='f'
    LEFT JOIN usagers u    ON u.id = r.usager_id
    LEFT JOIN sites s      ON s.id = r.site_id
"""

def _etiquette_mode(conn) -> str:
    """Mode d'identifiant sur le ticket de réservation en étagère."""
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='reservation_etiquette_mode'")
    r = cur.fetchone()
    cur.close()
    return (r[0] if r and r[0] else "nom")


def _identifiant_retrait(mode: str, resa_id: int, nom, prenom, numero) -> str:
    """Identifiant affiché sur l'étagère de retrait, selon le mode choisi."""
    nom = nom or ""
    prenom = prenom or ""
    if mode == "code":
        # Code anonyme stable, sans donnée nominative (communiqué à l'usager)
        return f"R-{resa_id:05d}"
    if mode == "initiales":
        ini = (nom[:1] + "." + prenom[:1] + ".").upper()
        suffixe = f" {str(numero)[-2:]}" if numero else ""
        return (ini + suffixe).strip()
    # mode "nom" (défaut)
    return f"{nom} {prenom}".strip()


def _format(row, mode: str = "nom") -> dict:
    (id_, notice_id, ex_id, usager_id, site_id, statut, priorite,
     date_resa, date_dispo, date_exp, date_ann, notes,
     titre, auteur, nom, prenom, numero_usager, site_nom, ex_demande, code_demande) = row
    return {
        "id": id_,
        "notice_id": notice_id,
        "exemplaire_id": ex_id,
        "exemplaire_demande_id": ex_demande,
        "exemplaire_demande_code": code_demande,
        "usager_id": usager_id,
        "site_id": site_id,
        "statut": statut,
        "priorite": priorite,
        "date_resa": str(date_resa) if date_resa else None,
        "date_disponible": str(date_dispo) if date_dispo else None,
        "date_expiration": str(date_exp) if date_exp else None,
        "date_annulation": str(date_ann) if date_ann else None,
        "notes": notes,
        "titre": titre,
        "auteur": auteur,
        "usager_nom": nom,
        "usager_prenom": prenom,
        "usager_numero": numero_usager,
        "site_nom": site_nom,
        "identifiant_retrait": _identifiant_retrait(mode, id_, nom, prenom, numero_usager),
        "etiquette_mode": mode,
    }

def _prochain_priorite(cur, notice_id: int) -> int:
    cur.execute(
        "SELECT COALESCE(MAX(priorite),0)+1 FROM reservations WHERE notice_id=%s AND statut NOT IN ('annulee','expiree')",
        (notice_id,)
    )
    return cur.fetchone()[0]

def _check_doublon(cur, notice_id: int, usager_id: int):
    cur.execute(
        """SELECT id FROM reservations
           WHERE notice_id=%s AND usager_id=%s
           AND statut IN ('en_attente','disponible','suspendue','en_transit')
           LIMIT 1""",
        (notice_id, usager_id)
    )
    return cur.fetchone()

def _check_pret_actif(cur, notice_id: int, usager_id: int):
    """Interdit de réserver un document qu'on a déjà en prêt."""
    cur.execute(
        """SELECT p.id FROM prets p
           JOIN exemplaires e ON e.id = p.exemplaire_id
           WHERE e.notice_id=%s AND p.usager_id=%s AND p.statut='en_cours'
           LIMIT 1""",
        (notice_id, usager_id)
    )
    return cur.fetchone()

def _check_suspension(cur, usager_id: int):
    today = date.today()
    cur.execute(
        """SELECT id FROM suspensions
           WHERE usager_id=%s AND date_debut<=%s AND (date_fin IS NULL OR date_fin>=%s) AND levee=0
           LIMIT 1""",
        (usager_id, today, today)
    )
    return cur.fetchone()

def _quota_ok(cur, usager_id: int) -> bool:
    cur.execute(
        """SELECT COALESCE(ta.quota_reservation, 3)
           FROM usagers u
           LEFT JOIN types_abonnement ta ON ta.id=u.type_abonnement_id
           WHERE u.id=%s""",
        (usager_id,)
    )
    quota_row = cur.fetchone()
    quota = quota_row[0] if quota_row else 3
    cur.execute(
        "SELECT COUNT(*) FROM reservations WHERE usager_id=%s AND statut IN ('en_attente','disponible','suspendue','en_transit')",
        (usager_id,)
    )
    current = cur.fetchone()[0]
    return current < quota


def _file_active_count(cur, notice_id: int) -> int:
    """Nombre de réservations actives (file d'attente) sur un document."""
    cur.execute(
        "SELECT COUNT(*) FROM reservations WHERE notice_id=%s AND statut IN ('en_attente','disponible','suspendue','en_transit')",
        (notice_id,)
    )
    return cur.fetchone()[0]


def _param_int(cur, cle: str, default: int = 0) -> int:
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle=%s", (cle,))
    r = cur.fetchone()
    try:
        return int(r[0]) if r and r[0] not in (None, "") else default
    except (ValueError, TypeError):
        return default


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("", summary="Rechercher des réservations", description="Liste paginée avec filtres : statut, usager, notice, site, recherche textuelle.")
def list_reservations(
    statut: Optional[str]  = Query(None),
    usager_id: Optional[int] = Query(None),
    notice_id: Optional[int] = Query(None),
    site_id: Optional[int] = Query(None),
    search: Optional[str] = Query(None),
    sort: Optional[str] = Query(None),
    sens: str = Query("asc", pattern="^(asc|desc)$"),
    limit: int = Query(200, le=500),
    offset: int = Query(0),
    conn=Depends(get_db), user=Depends(get_current_user)
):
    where: list[str] = []
    params: list = []
    # Quand les lecteurs ne se voient pas d'une bibliothèque à l'autre, leurs réservations non plus.
    sites_visibles = perimetre.sites_usagers(conn, user)
    if sites_visibles is not None:
        filtre_site, valeurs_site = perimetre.clause_usagers(sites_visibles)
        where.append(filtre_site)
        params += valeurs_site
    if statut:
        statut_conds = []
        for s in statut.split(","):
            statut_conds.append("r.statut = %s")
            params.append(s.strip())
        where.append("(" + " OR ".join(statut_conds) + ")")
    if usager_id:
        where.append("r.usager_id = %s"); params.append(usager_id)
    if notice_id:
        where.append("r.notice_id = %s"); params.append(notice_id)
    if site_id:
        where.append("r.site_id = %s"); params.append(site_id)
    if search:
        where.append("(u.nom LIKE %s OR u.prenom LIKE %s OR u.numero LIKE %s OR sz.valeur LIKE %s)")
        like = f"%{search}%"
        params += [like, like, like, like]

    # Count total
    count_sql = """SELECT COUNT(*) FROM reservations r
        LEFT JOIN notices n ON n.id=r.notice_id
        LEFT JOIN zones z ON z.notice_id=r.notice_id AND z.code='200'
        LEFT JOIN sous_zones sz ON sz.zone_id=z.id AND sz.code='a'
        LEFT JOIN usagers u ON u.id=r.usager_id
        LEFT JOIN sites s ON s.id=r.site_id"""
    if where:
        count_sql += " WHERE " + " AND ".join(where)
    cur = conn.cursor()
    cur.execute(count_sql, params[:])
    total = cur.fetchone()[0]

    # Sort
    order_map = {
        "date_resa": "r.date_resa",
        "usager": "u.nom, u.prenom",
        "titre": "sz.valeur",
        "priorite": "r.priorite",
        "statut": "r.statut",
    }
    # Le sens vient d'une liste fermée, il ne peut donc pas être injecté dans le SQL.
    # Il s'applique à chaque colonne du classement, sans quoi un tri composé ne
    # serait renversé que sur sa dernière colonne.
    colonnes = order_map.get(sort or "", "r.statut, r.priorite, r.date_resa")
    suffixe = " DESC" if sens == "desc" else " ASC"
    order = ", ".join(c.strip() + suffixe for c in colonnes.split(","))

    sql = RESA_SELECT
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += f" ORDER BY {order} LIMIT %s OFFSET %s"
    params += [limit, offset]

    cur.execute(sql, params)
    rows = cur.fetchall()
    cur.close()
    mode = _etiquette_mode(conn)
    return {"items": [_format(r, mode) for r in rows], "total": total}


@router.get("/notice/{notice_id}")
def file_attente(notice_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    """File d'attente complète pour une notice."""
    cur = conn.cursor()
    cur.execute(
        RESA_SELECT + " WHERE r.notice_id=%s AND r.statut NOT IN ('annulee','expiree') ORDER BY r.priorite, r.date_resa",
        (notice_id,)
    )
    rows = cur.fetchall()
    cur.close()
    return [_format(r) for r in rows]


@router.get("/usager/{usager_id}")
def resas_usager(usager_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute(
        RESA_SELECT + " WHERE r.usager_id=%s ORDER BY r.statut, r.date_resa DESC",
        (usager_id,)
    )
    rows = cur.fetchall()
    cur.close()
    return [_format(r) for r in rows]


@router.post("", summary="Créer une réservation", description="Crée une réservation pour un usager sur une notice. Vérifie les doublons, prêts actifs, suspensions, quotas et la réservabilité des exemplaires.")
def creer_resa(body: ResaIn, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()

    # Vérifier que la notice a au moins un exemplaire réservable…
    cur.execute(
        "SELECT id FROM exemplaires WHERE notice_id=%s AND reservable=1 "
        f"AND statut NOT IN {statuts_exemplaire.SQL_NON_RESERVABLES} LIMIT 1",
        (body.notice_id,)
    )
    if not cur.fetchone():
        # … sauf réservation anticipée d'un titre en commande (gardé par paramètre)
        cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='reservation_anticipee_active'")
        pr = cur.fetchone()
        cur.execute(
            "SELECT 1 FROM acq_lignes_commande l "
            "JOIN acq_commandes c ON c.id=l.commande_id "
            "JOIN acq_notices an ON an.id=l.acq_notice_id "
            "WHERE an.notice_id=%s AND l.statut='en_attente' AND c.statut IN ('envoyee','partielle') LIMIT 1",
            (body.notice_id,)
        )
        en_commande = cur.fetchone() is not None
        if not (pr and str(pr[0]) == "1" and en_commande):
            cur.close(); raise HTTPException(400, "Ce document n'est pas réservable")

    # Réservation d'un exemplaire précis : il doit appartenir au titre et rester réservable.
    if body.exemplaire_id:
        cur.execute("SELECT reservable FROM exemplaires WHERE id=%s AND notice_id=%s", (body.exemplaire_id, body.notice_id))
        vise = cur.fetchone()
        if not vise or not vise[0]:
            cur.close(); raise HTTPException(400, "Cet exemplaire n'est pas réservable")

    # Carte bloquée
    blocage = guichet.motif_blocage(cur, body.usager_id)
    if blocage:
        cur.close(); raise HTTPException(400, blocage)

    # Règle de circulation : elle peut interdire la réservation à ce type de document.
    cur.execute("SELECT ta.type_usager FROM usagers u LEFT JOIN types_abonnement ta ON ta.id=u.type_abonnement_id WHERE u.id=%s",
                (body.usager_id,))
    type_usager = (cur.fetchone() or (None,))[0]
    cur.execute("SELECT e.type_doc, e.section, e.fonds_id FROM exemplaires e WHERE e.notice_id=%s AND e.reservable=1 "
                + ("AND e.id=%s " if body.exemplaire_id else "") + "LIMIT 20",
                (body.notice_id, body.exemplaire_id) if body.exemplaire_id else (body.notice_id,))
    candidats = cur.fetchall()
    if candidats:
        permis = False
        for type_doc, section, fonds_id in candidats:
            regle = regles_pret.resoudre(cur, body.site_id, type_doc, type_usager, section=section, fonds_id=fonds_id)
            if not regle or regle.get("reservable", 1):
                permis = True
                break
        if not permis:
            cur.close(); raise HTTPException(400, "La règle de circulation interdit de réserver ce type de document")

    # Doublon
    if _check_doublon(cur, body.notice_id, body.usager_id):
        cur.close(); raise HTTPException(400, "L'usager a déjà une réservation active sur ce document")

    # Prêt actif
    if _check_pret_actif(cur, body.notice_id, body.usager_id):
        cur.close(); raise HTTPException(400, "L'usager a déjà ce document en prêt")

    # Suspension
    if _check_suspension(cur, body.usager_id):
        cur.close(); raise HTTPException(400, "Le compte de l'usager est suspendu")

    # Quota usager
    if not _quota_ok(cur, body.usager_id):
        cur.close(); raise HTTPException(400, "Quota de réservations atteint")

    # Plafond et seuil d'alerte PAR DOCUMENT
    nb_file = _file_active_count(cur, body.notice_id)
    plafond = _param_int(cur, "reservation_max_par_document", 0)
    seuil = _param_int(cur, "reservation_seuil_demande", 0)
    if plafond > 0 and nb_file >= plafond:
        cur.close()
        raise HTTPException(400, "Le nombre de réservations en attente sur ce document a atteint le plafond ; la réservation est bloquée.")

    priorite = _prochain_priorite(cur, body.notice_id)
    cur.execute(
        """INSERT INTO reservations (notice_id, exemplaire_demande_id, usager_id, site_id, priorite, notes)
           VALUES (%s,%s,%s,%s,%s,%s)""",
        (body.notice_id, body.exemplaire_id, body.usager_id, body.site_id, priorite, body.notes)
    )
    conn.commit()
    resa_id = cur.lastrowid
    cur.execute(RESA_SELECT + " WHERE r.id=%s", (resa_id,))
    row = cur.fetchone()
    cur.close()
    resa_out = _format(row)
    try:
        from services.rule_engine import emit_event_safe
        emit_event_safe(conn, "reservation_prise", resa_out, entity_id=resa_id)
        # Alerte de forte demande aux acquisitions au franchissement du seuil
        if seuil > 0 and nb_file + 1 == seuil:
            emit_event_safe(conn, "reservation_forte_demande",
                            {**resa_out, "nb_en_attente": nb_file + 1}, entity_id=resa_id)
            # Alerte courriel pré-câblée : adresse à renseigner dans reservation_alerte_email
            ac = conn.cursor()
            ac.execute("SELECT valeur FROM parametres_globaux WHERE cle='reservation_alerte_email'")
            _row = ac.fetchone(); ac.close()
            dest = _row[0] if _row and _row[0] else ""
            if dest:
                from services.notification_service import send_email
                _titre = resa_out.get("titre", "")
                send_email(dest, f"Forte demande sur un document : {_titre}",
                           f"Bonjour,\n\nLe document « {_titre} » compte {nb_file + 1} réservations en attente, "
                           f"signe d'une forte demande. Il peut être opportun d'acquérir des exemplaires supplémentaires.\n\n"
                           f"Aide au dimensionnement : Administration → Pilotage du fonds.\n\nQuadriSIGB.")
    except Exception:
        pass
    return resa_out


@router.delete("/{resa_id}", summary="Annuler une réservation", description="Annule une réservation active. L'exemplaire éventuellement réservé repasse en disponible. Les priorités sont rééquilibrées.")
def annuler_resa(resa_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("SELECT id, statut, notice_id, exemplaire_id FROM reservations WHERE id=%s", (resa_id,))
    resa = cur.fetchone()
    if not resa:
        cur.close(); raise HTTPException(404, "Réservation introuvable")
    if resa[1] in ('annulee', 'expiree'):
        cur.close(); raise HTTPException(400, "Réservation déjà terminée")

    now = datetime.now()
    cur.execute(
        "UPDATE reservations SET statut='annulee', date_annulation=%s WHERE id=%s",
        (now, resa_id)
    )
    # Un document mis de côté reste sur l'étagère : l'alerte demande à l'agent de le remettre
    # en rayon ou de le donner au réservataire suivant.
    alerte = alerter_annulation(cur, resa_id, resa[3], resa[2], "agent")
    conn.commit()
    _reequilibrer_priorites(cur, conn, resa[2])
    cur.close()
    return {"ok": True, "alerte_id": alerte}


@router.post("/{resa_id}/confirmer", summary="Confirmer la disponibilité", description="L'exemplaire est mis de côté pour l'usager. Déclenche la notification et définit la date d'expiration (7 jours).")
def confirmer_disponibilite(resa_id: int, conn=Depends(get_db), _=Depends(require_module_admin("circulation"))):
    """Staff : confirme que l'exemplaire est mis de côté pour l'usager."""
    cur = conn.cursor()
    cur.execute("SELECT id, statut, exemplaire_id FROM reservations WHERE id=%s", (resa_id,))
    resa = cur.fetchone()
    if not resa:
        cur.close(); raise HTTPException(404)
    if resa[1] != 'en_attente':
        cur.close(); raise HTTPException(400, "La réservation n'est pas en attente")

    now = datetime.now()
    expire = now + timedelta(days=_get_duree_expiration(conn))
    cur.execute(
        "UPDATE reservations SET statut='disponible', date_disponible=%s, date_expiration=%s WHERE id=%s",
        (now, expire, resa_id)
    )
    if resa[2]:
        cur.execute("UPDATE exemplaires SET statut='reservee' WHERE id=%s", (resa[2],))
    conn.commit()
    cur.execute(RESA_SELECT + " WHERE r.id=%s", (resa_id,))
    row = cur.fetchone()
    cur.close()
    return _format(row, _etiquette_mode(conn))


@router.post("/{resa_id}/suspendre")
def suspendre_resa(resa_id: int, body: SuspendreIn, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("SELECT id, statut FROM reservations WHERE id=%s", (resa_id,))
    resa = cur.fetchone()
    if not resa:
        cur.close(); raise HTTPException(404)
    if resa[1] != 'en_attente':
        cur.close(); raise HTTPException(400, "Seules les réservations en attente peuvent être suspendues")
    cur.execute("UPDATE reservations SET statut='suspendue' WHERE id=%s", (resa_id,))
    conn.commit()
    cur.close()
    return {"ok": True}


@router.post("/{resa_id}/reactiver")
def reactiver_resa(resa_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("SELECT id, statut, notice_id FROM reservations WHERE id=%s", (resa_id,))
    resa = cur.fetchone()
    if not resa:
        cur.close(); raise HTTPException(404)
    if resa[1] != 'suspendue':
        cur.close(); raise HTTPException(400, "La réservation n'est pas suspendue")
    priorite = _prochain_priorite(cur, resa[2])
    cur.execute(
        "UPDATE reservations SET statut='en_attente', priorite=%s WHERE id=%s",
        (priorite, resa_id)
    )
    conn.commit()
    cur.close()
    return {"ok": True}


@router.post("/{resa_id}/transit", summary="Mettre en transit", description="Marque la réservation comme en transit vers le site de retrait.")
def mettre_en_transit(resa_id: int, conn=Depends(get_db), _=Depends(require_module_admin("circulation"))):
    """Marque l'exemplaire comme en transit vers le site de retrait."""
    cur = conn.cursor()
    cur.execute("SELECT id, statut, exemplaire_id FROM reservations WHERE id=%s", (resa_id,))
    resa = cur.fetchone()
    if not resa:
        cur.close(); raise HTTPException(404)
    if resa[1] != 'en_attente':
        cur.close(); raise HTTPException(400, "État incorrect pour mise en transit")
    cur.execute("UPDATE reservations SET statut='en_transit' WHERE id=%s", (resa_id,))
    if resa[2]:
        cur.execute("UPDATE exemplaires SET statut='reservee' WHERE id=%s", (resa[2],))
    conn.commit()
    cur.close()
    return {"ok": True}


@router.post("/supprimer/lot")
def supprimer_lot(body: SupprimerLotIn, conn=Depends(get_db), _=Depends(get_current_user)):
    """Supprimer plusieurs réservations en lot."""
    cur = conn.cursor()
    results = []
    notice_ids = set()
    for rid in body.reservation_ids:
        cur.execute("SELECT id, statut, notice_id, exemplaire_id FROM reservations WHERE id=%s", (rid,))
        resa = cur.fetchone()
        if not resa:
            results.append({"id": rid, "ok": False, "error": "Introuvable"})
            continue
        if resa[1] in ('annulee', 'expiree'):
            results.append({"id": rid, "ok": False, "error": "Déjà terminée"})
            continue
        now = datetime.now()
        cur.execute("UPDATE reservations SET statut='annulee', date_annulation=%s WHERE id=%s", (now, rid))
        ex_id = resa[3]
        if ex_id:
            cur.execute("UPDATE exemplaires SET statut='disponible' WHERE id=%s AND statut='reservee'", (ex_id,))
        notice_ids.add(resa[2])
        results.append({"id": rid, "ok": True})
    conn.commit()
    for nid in notice_ids:
        _reequilibrer_priorites(cur, conn, nid)
    cur.close()
    return {"results": results}


@router.post("/{resa_id}/suivant")
def passer_au_suivant(resa_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    """Annule la réservation courante et active la suivante dans la file."""
    cur = conn.cursor()
    cur.execute("SELECT id, statut, notice_id, exemplaire_id FROM reservations WHERE id=%s", (resa_id,))
    resa = cur.fetchone()
    if not resa:
        cur.close(); raise HTTPException(404, "Réservation introuvable")
    if resa[1] in ('annulee', 'expiree'):
        cur.close(); raise HTTPException(400, "Réservation déjà terminée")

    notice_id = resa[2]
    ex_id = resa[3]
    now = datetime.now()

    # Annuler la réservation courante
    cur.execute("UPDATE reservations SET statut='annulee', date_annulation=%s WHERE id=%s", (now, resa_id))
    if ex_id:
        cur.execute("UPDATE exemplaires SET statut='disponible' WHERE id=%s AND statut='reservee'", (ex_id,))

    conn.commit()
    _reequilibrer_priorites(cur, conn, notice_id)

    # Activer le suivant si exemplaire dispo
    next_resa = None
    if ex_id:
        cur.execute(
            """SELECT id FROM reservations
               WHERE notice_id=%s AND statut='en_attente'
               ORDER BY priorite, date_resa LIMIT 1""",
            (notice_id,)
        )
        nxt = cur.fetchone()
        if nxt:
            expire = now + timedelta(days=_get_duree_expiration(conn))
            cur.execute(
                "UPDATE reservations SET statut='disponible', exemplaire_id=%s, date_disponible=%s, date_expiration=%s WHERE id=%s",
                (ex_id, now, expire, nxt[0])
            )
            cur.execute("UPDATE exemplaires SET statut='reservee' WHERE id=%s", (ex_id,))
            conn.commit()
            next_resa = nxt[0]

    cur.close()
    return {"ok": True, "next_resa_id": next_resa}


@router.put("/{resa_id}/priorite")
def changer_priorite(resa_id: int, body: PrioriteIn, conn=Depends(get_db), _=Depends(get_current_user)):
    """Change la priorité d'une réservation."""
    cur = conn.cursor()
    cur.execute("SELECT id, statut FROM reservations WHERE id=%s", (resa_id,))
    resa = cur.fetchone()
    if not resa:
        cur.close(); raise HTTPException(404, "Réservation introuvable")
    if resa[1] in ('annulee', 'expiree'):
        cur.close(); raise HTTPException(400, "Réservation terminée")
    cur.execute("UPDATE reservations SET priorite=%s, priorite_manuelle=1 WHERE id=%s", (body.priorite, resa_id))
    conn.commit()
    cur.close()
    return {"ok": True}


@router.post("/reordonner")
def reordonner(body: ReordonnerIn, conn=Depends(get_db), _=Depends(get_current_user)):
    """Réordonne les réservations actives d'une notice selon l'ordre fourni."""
    cur = conn.cursor()
    for i, rid in enumerate(body.ordre, start=1):
        cur.execute(
            "UPDATE reservations SET priorite=%s, priorite_manuelle=1 WHERE id=%s AND notice_id=%s",
            (i, rid, body.notice_id)
        )
    conn.commit()
    cur.close()
    return {"ok": True}


@router.get("/stats", summary="Statistiques des réservations", description="Compteurs par statut + nombre de réservations expirées non traitées.")
def stats_reservations(conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("""
        SELECT statut, COUNT(*) FROM reservations GROUP BY statut
    """)
    rows = cur.fetchall()
    cur.execute("SELECT COUNT(*) FROM reservations WHERE statut='disponible' AND date_expiration < NOW()")
    expirees = cur.fetchone()[0]
    cur.close()
    result = {r[0]: r[1] for r in rows}
    result['_expirees_non_traitees'] = expirees
    return result


@router.get("/expirees", summary="Réservations expirées à traiter",
    description="Liste par site : résas expirées (à ranger) et résas passées au suivant (ticket à changer).")
def resas_expirees(
    site_id: Optional[int] = Query(None),
    conn=Depends(get_db), _=Depends(get_current_user)
):
    cur = conn.cursor(dictionary=True)
    where = "r.statut = 'disponible' AND r.date_expiration < NOW()"
    params = []
    if site_id:
        where += " AND r.site_id = %s"
        params.append(site_id)

    cur.execute(f"""
        SELECT r.id, r.notice_id, r.usager_id, r.site_id, r.date_expiration, r.exemplaire_id,
               COALESCE(sz.valeur, '[sans titre]') AS titre,
               u.nom AS usager_nom, u.prenom AS usager_prenom, u.numero AS usager_numero,
               s.nom AS site_nom,
               e.code_barres, e.cote
        FROM reservations r
        LEFT JOIN zones z ON z.notice_id = r.notice_id AND z.code = '200'
        LEFT JOIN sous_zones sz ON sz.zone_id = z.id AND sz.code = 'a'
        LEFT JOIN usagers u ON u.id = r.usager_id
        LEFT JOIN sites s ON s.id = r.site_id
        LEFT JOIN exemplaires e ON e.id = r.exemplaire_id
        WHERE {where}
        ORDER BY s.nom, r.date_expiration
    """, params)
    expirees = cur.fetchall()
    for r in expirees:
        if r.get("date_expiration"): r["date_expiration"] = str(r["date_expiration"])
    cur.close()
    return expirees


@router.post("/expirees/traiter", summary="Traiter les réservations expirées",
    description="Expire les résas dont la date est dépassée et active le réservataire suivant dans la file. Retourne la liste des résas passées au suivant (ticket à remplacer).")
def traiter_expirees(conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT r.id, r.notice_id, r.exemplaire_id, r.site_id,
               COALESCE(sz.valeur, '[sans titre]') AS titre,
               s.nom AS site_nom
        FROM reservations r
        LEFT JOIN zones z ON z.notice_id = r.notice_id AND z.code = '200'
        LEFT JOIN sous_zones sz ON sz.zone_id = z.id AND sz.code = 'a'
        LEFT JOIN sites s ON s.id = r.site_id
        WHERE r.statut = 'disponible' AND r.date_expiration < NOW()
    """)
    expirees = cur.fetchall()

    a_ranger = []
    ticket_a_changer = []

    for resa in expirees:
        resa_id = resa["id"]
        notice_id = resa["notice_id"]
        ex_id = resa["exemplaire_id"]

        # Expirer la résa
        cur.execute("UPDATE reservations SET statut='expiree' WHERE id=%s", (resa_id,))

        # Chercher le suivant dans la file
        cur.execute("""
            SELECT id, usager_id FROM reservations
            WHERE notice_id=%s AND statut='en_attente'
              AND (exemplaire_demande_id IS NULL OR exemplaire_demande_id=%s)
            ORDER BY priorite, date_resa LIMIT 1
        """, (notice_id, ex_id))
        suivant = cur.fetchone()

        if suivant and ex_id:
            # Activer le suivant
            duree = _get_duree_expiration(conn)
            now = datetime.now()
            expire = now + timedelta(days=duree)
            cur.execute("""
                UPDATE reservations SET statut='disponible', exemplaire_id=%s,
                    date_disponible=%s, date_expiration=%s
                WHERE id=%s
            """, (ex_id, now, expire, suivant["id"]))

            # Récupérer les infos du nouveau réservataire
            cur.execute("SELECT nom, prenom, numero FROM usagers WHERE id=%s", (suivant["usager_id"],))
            u = cur.fetchone()
            ticket_a_changer.append({
                "resa_id": suivant["id"],
                "titre": resa.get("titre"),
                "site_nom": resa.get("site_nom"),
                "nouveau_reservataire": f"{u['prenom']} {u['nom']}" if u else "?",
                "numero_carte": u["numero"] if u else "",
                "date_expiration": str(expire),
            })
        else:
            # Pas de suivant : remettre l'exemplaire en disponible
            if ex_id:
                cur.execute("UPDATE exemplaires SET statut='disponible' WHERE id=%s AND statut='reservee'", (ex_id,))
            a_ranger.append({
                "titre": resa.get("titre"),
                "site_nom": resa.get("site_nom"),
                "code_barres": resa.get("code_barres") if "code_barres" in resa else None,
            })

        _reequilibrer_priorites(cur, conn, notice_id)

    conn.commit()
    cur.close()
    return {"expirees": len(expirees), "a_ranger": a_ranger, "ticket_a_changer": ticket_a_changer}


@router.get("/a-chercher", summary="Réservations à chercher en rayon", description="Liste les réservations en attente dont un exemplaire est disponible. Enrichi avec la cote et localisation de l'exemplaire suggéré. Filtrable par site.")
def reservations_a_chercher(
    site_id: Optional[int] = Query(None),
    conn=Depends(get_db), _=Depends(get_current_user)
):
    """Réservations en attente dont un exemplaire est disponible en rayon sur le site donné.
    Utilisé pour générer la liste des documents à aller chercher."""
    cur = conn.cursor()
    where = "r.statut = 'en_attente' AND r.exemplaire_id IS NULL"
    params: list = []

    # Sous-requête : notices ayant au moins un exemplaire disponible sur le site
    dispo_sub = """EXISTS (
        SELECT 1 FROM exemplaires e2
        WHERE e2.notice_id = r.notice_id
        AND e2.statut = 'disponible' AND e2.pret_possible = 1 AND e2.reservable = 1
        AND (r.exemplaire_demande_id IS NULL OR e2.id = r.exemplaire_demande_id)
        {site_filter}
    )"""
    if site_id:
        dispo_sub = dispo_sub.format(site_filter="AND e2.site_id = %s")
        where += " AND " + dispo_sub
        params.append(site_id)
    else:
        dispo_sub = dispo_sub.format(site_filter="")
        where += " AND " + dispo_sub

    sql = RESA_SELECT + " WHERE " + where + " ORDER BY r.priorite, r.date_resa"
    cur.execute(sql, params)
    rows = cur.fetchall()

    # Enrichir avec la cote et le code-barres du premier exemplaire disponible
    mode = _etiquette_mode(conn)
    items = []
    for row in rows:
        item = _format(row, mode)
        # Trouver le meilleur exemplaire disponible
        ex_params: list = [item["notice_id"]]
        ex_sql = """SELECT id, code_barres, cote, site_id, localisation, section
                    FROM exemplaires WHERE notice_id=%s AND statut='disponible' AND pret_possible=1 AND reservable=1"""
        # Le lecteur a pu demander un exemplaire précis : c'est celui-là qu'il faut sortir du rayon.
        cur.execute("SELECT exemplaire_demande_id FROM reservations WHERE id=%s", (item["id"],))
        demande = cur.fetchone()
        if demande and demande[0]:
            ex_sql += " AND id=%s"
            ex_params.append(demande[0])
        if site_id:
            ex_sql += " AND site_id=%s"
            ex_params.append(site_id)
        ex_sql += " LIMIT 1"
        cur.execute(ex_sql, ex_params)
        ex = cur.fetchone()
        if ex:
            item["exemplaire_suggere"] = {
                "id": ex[0], "code_barres": ex[1], "cote": ex[2],
                "site_id": ex[3], "localisation": ex[4], "section": ex[5],
            }
        items.append(item)

    cur.close()
    return {"items": items, "total": len(items)}


@router.get("/{resa_id}/ticket", summary="Données du ticket de réservation", description="Retourne les informations nécessaires pour imprimer un ticket thermique : destination, réservataire, document, dates.")
def ticket_reservation(resa_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    """Retourne les données nécessaires pour imprimer un ticket de réservation (transit / mise de côté)."""
    cur = conn.cursor()
    cur.execute(RESA_SELECT + " WHERE r.id=%s", (resa_id,))
    row = cur.fetchone()
    if not row:
        cur.close(); raise HTTPException(404, "Réservation introuvable")
    resa = _format(row)

    # Ajouter info exemplaire si présent
    if resa["exemplaire_id"]:
        cur.execute("SELECT code_barres, cote FROM exemplaires WHERE id=%s", (resa["exemplaire_id"],))
        ex = cur.fetchone()
        if ex:
            resa["code_barres"] = ex[0]
            resa["cote"] = ex[1]

    cur.close()
    return resa


# ── Alertes d'annulation ─────────────────────────────────────────────────────

@router.get("/alertes", summary="Documents mis de côté dont la réservation est tombée")
def alertes_annulation(conn=Depends(get_db), user=Depends(get_current_user)):
    filtre, valeurs = perimetre.clause(perimetre.sites_du_compte(conn, user), "a.site_id", avec_nul=True)
    cur = conn.cursor(dictionary=True)
    cur.execute(f"""
        SELECT a.id, a.reservation_id, a.exemplaire_id, a.notice_id, a.site_id, a.origine, a.created_at,
               s.nom AS site_nom, e.code_barres, e.cote,
               (SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id
                WHERE z.notice_id=a.notice_id AND z.code='200' AND sz.code='a' LIMIT 1) AS titre,
               (SELECT COUNT(*) FROM reservations r WHERE r.notice_id=a.notice_id AND r.statut='en_attente') AS file_attente
        FROM reservation_alertes a
        JOIN exemplaires e ON e.id=a.exemplaire_id
        LEFT JOIN sites s ON s.id=a.site_id
        WHERE a.statut='a_traiter' AND {filtre} ORDER BY a.id DESC""", valeurs)
    lignes = [{k: (str(v) if hasattr(v, "isoformat") else v) for k, v in l.items()} for l in cur.fetchall()]
    cur.close()
    return lignes


class SuiteAlerteIn(BaseModel):
    suite: str  # rayon ou suivant


@router.post("/alertes/{alerte_id}/traiter", summary="Remettre en rayon ou attribuer au réservataire suivant")
def traiter_alerte(alerte_id: int, body: SuiteAlerteIn, conn=Depends(get_db), _=Depends(get_current_user)):
    if body.suite not in ("rayon", "suivant"):
        raise HTTPException(400, "Suite inconnue")
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM reservation_alertes WHERE id=%s AND statut='a_traiter'", (alerte_id,))
    alerte = cur.fetchone()
    if not alerte:
        cur.close(); raise HTTPException(404, "Alerte introuvable ou déjà traitée")
    cur.execute("UPDATE exemplaires SET statut='disponible' WHERE id=%s AND statut='reservee'", (alerte["exemplaire_id"],))
    cur.execute("UPDATE reservation_alertes SET statut='traitee', suite=%s, traitee_le=NOW() WHERE id=%s", (body.suite, alerte_id))
    conn.commit()
    cur.close()
    activee = None
    if body.suite == "suivant":
        activee = notifier_premiere_resa(conn, alerte["notice_id"], alerte["exemplaire_id"])
        if not activee:
            return {"ok": True, "suite": "rayon", "detail": "Aucun réservataire en attente : le document retourne en rayon"}
    return {"ok": True, "suite": body.suite, "resa_activee": activee}


# ── Règles de priorité ───────────────────────────────────────────────────────

class PrioriteRegleIn(BaseModel):
    critere: str
    valeur: Optional[str] = None
    poids: int = 1
    actif: bool = True
    libelle: Optional[str] = None


def _controler_critere(body: PrioriteRegleIn):
    if body.critere not in reservations_priorites.CRITERES:
        raise HTTPException(400, "Critère inconnu")
    if body.critere != "meme_site" and not (body.valeur or "").strip():
        raise HTTPException(400, "Ce critère demande une valeur")


@router.get("/priorites", summary="Règles de priorité des réservations")
def lister_priorites(conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, critere, valeur, poids, actif, libelle FROM reservation_priorites ORDER BY poids DESC, id")
    lignes = cur.fetchall()
    cur.close()
    return lignes


@router.post("/priorites", status_code=201, summary="Ajouter une règle de priorité")
def ajouter_priorite(body: PrioriteRegleIn, conn=Depends(get_db), _=Depends(require_module_admin("circulation"))):
    _controler_critere(body)
    cur = conn.cursor()
    cur.execute("INSERT INTO reservation_priorites (critere, valeur, poids, actif, libelle) VALUES (%s,%s,%s,%s,%s)",
                (body.critere, body.valeur, body.poids, int(body.actif), body.libelle))
    identifiant = cur.lastrowid
    conn.commit()
    cur.close()
    return {"id": identifiant}


@router.put("/priorites/{regle_id}", summary="Modifier une règle de priorité")
def modifier_priorite(regle_id: int, body: PrioriteRegleIn, conn=Depends(get_db), _=Depends(require_module_admin("circulation"))):
    _controler_critere(body)
    cur = conn.cursor()
    cur.execute("UPDATE reservation_priorites SET critere=%s, valeur=%s, poids=%s, actif=%s, libelle=%s WHERE id=%s",
                (body.critere, body.valeur, body.poids, int(body.actif), body.libelle, regle_id))
    conn.commit()
    cur.close()
    return {"ok": True}


@router.delete("/priorites/{regle_id}", status_code=204, summary="Retirer une règle de priorité")
def retirer_priorite(regle_id: int, conn=Depends(get_db), _=Depends(require_module_admin("circulation"))):
    cur = conn.cursor()
    cur.execute("DELETE FROM reservation_priorites WHERE id=%s", (regle_id,))
    conn.commit()
    cur.close()


def _reequilibrer_priorites(cur, conn, notice_id: int):
    """Réassigne les priorités 1,2,3... après annulation."""
    cur.execute(
        """SELECT id FROM reservations
           WHERE notice_id=%s AND statut IN ('en_attente','suspendue')
           ORDER BY priorite, date_resa""",
        (notice_id,)
    )
    rows = cur.fetchall()
    for i, (rid,) in enumerate(rows, start=1):
        cur.execute("UPDATE reservations SET priorite=%s WHERE id=%s", (i, rid))
    conn.commit()


def alerter_annulation(cur, resa_id, exemplaire_id, notice_id, origine: str):
    """Pose l'alerte d'un document mis de côté dont la réservation vient de tomber."""
    if not exemplaire_id:
        return None
    cur.execute("SELECT statut, site_id FROM exemplaires WHERE id=%s", (exemplaire_id,))
    ligne = cur.fetchone()
    if not ligne or ligne[0] != "reservee":
        return None
    cur.execute("SELECT site_id FROM reservations WHERE id=%s", (resa_id,))
    retrait = cur.fetchone()
    cur.execute("INSERT INTO reservation_alertes (reservation_id, exemplaire_id, notice_id, site_id, origine) "
                "VALUES (%s,%s,%s,%s,%s)", (resa_id, exemplaire_id, notice_id, (retrait or (None,))[0] or ligne[1], origine))
    return cur.lastrowid


def prochaine_reservation(conn, notice_id: int, exemplaire_id: int):
    """Première réservation que ce document peut servir, selon la file et les règles de priorité.

    Une réservation portée sur un autre exemplaire du titre l'attend, elle.
    """
    reservations_priorites.reclasser(conn, notice_id, exemplaire_id)
    cur = conn.cursor(dictionary=True)
    cur.execute(
        """SELECT id, usager_id, site_id FROM reservations
           WHERE notice_id=%s AND statut='en_attente' AND (exemplaire_demande_id IS NULL OR exemplaire_demande_id=%s)
           ORDER BY priorite, date_resa LIMIT 1""",
        (notice_id, exemplaire_id))
    ligne = cur.fetchone()
    cur.close()
    return ligne


def notifier_premiere_resa(conn, notice_id: int, exemplaire_id: int):
    """
    Appelé quand un exemplaire est sur place : au retour, à l'arrivée d'un transit.
    La réservation qui l'attendait en route passe d'abord ; sinon la première de la file.
    Elle passe à 'disponible' et l'exemplaire en 'reservee'.
    Retourne la réservation activée ou None.
    """
    cur = conn.cursor()
    cur.execute("SELECT id, usager_id FROM reservations WHERE exemplaire_id=%s AND statut='en_transit' "
                "ORDER BY date_resa LIMIT 1", (exemplaire_id,))
    resa = cur.fetchone()
    if not resa:
        suivante = prochaine_reservation(conn, notice_id, exemplaire_id)
        resa = (suivante["id"], suivante["usager_id"]) if suivante else None
    if not resa:
        cur.close()
        return None

    resa_id, usager_id = resa
    now = datetime.now()
    expire = now + timedelta(days=_get_duree_expiration(conn))
    cur.execute(
        """UPDATE reservations
           SET statut='disponible', exemplaire_id=%s, date_disponible=%s, date_expiration=%s
           WHERE id=%s""",
        (exemplaire_id, now, expire, resa_id)
    )
    cur.execute("UPDATE exemplaires SET statut='reservee' WHERE id=%s", (exemplaire_id,))
    conn.commit()

    # Récupérer les infos complètes pour le ticket
    cur.execute(RESA_SELECT + " WHERE r.id=%s", (resa_id,))
    row = cur.fetchone()
    cur.close()
    if row:
        info = _format(row)
        # Notification immédiate (si activée)
        try:
            _cur_p = conn.cursor()
            _cur_p.execute("SELECT valeur FROM parametres_globaux WHERE cle='notification_resa_immediate'")
            _p = _cur_p.fetchone()
            _cur_p.close()
            _notif_immediate = _p[0] != 'false' if _p else True
            if not _notif_immediate:
                raise Exception("skip")  # sauter la notif, l'agent fera la mise à dispo
            from services.notification_service import (
                _get_config, _get_template, _ctx_base, render, _dispatch, get_db_conn
            )
            import os as _os
            notif_conn = get_db_conn()
            cfg = _get_config(notif_conn, "resa_disponible")
            if cfg and cfg.get("actif"):
                tpl = _get_template(notif_conn, "resa_disponible", "email", 1)
                if tpl:
                    cur2 = notif_conn.cursor(dictionary=True)
                    cur2.execute("SELECT * FROM usagers WHERE id=%s", (usager_id,))
                    usager = cur2.fetchone()
                    cur2.close()
                    if usager:
                        nom_bib = _os.getenv("NOM_BIBLIOTHEQUE", "la bibliothèque")
                        ctx = {
                            **_ctx_base(usager, nom_bib),
                            "titre": info.get("titre", ""),
                            "auteur": info.get("auteur", ""),
                            "site_nom": info.get("site_nom", ""),
                            "date_expiration_resa": info.get("date_expiration", ""),
                        }
                        body = render(tpl["corps"], ctx)
                        subject = render(tpl.get("sujet", "Votre réservation est disponible"), ctx)
                        from services.notification_service import destinataires_de
                        for destinataire in destinataires_de(notif_conn, usager):
                            _dispatch(notif_conn, "resa_disponible", 1, cfg, destinataire, subject, body,
                                      pret_id=resa_id, simulate=False, lecteurs=[usager_id], site_id=info.get("site_id"))
            notif_conn.close()
        except Exception:
            pass  # Ne pas bloquer le retour si la notif échoue
        return {
            "resa_id": resa_id,
            "usager_id": usager_id,
            "usager_nom": info.get("usager_nom"),
            "usager_prenom": info.get("usager_prenom"),
            "titre": info.get("titre"),
            "site_nom": info.get("site_nom"),
            "site_id": info.get("site_id"),
            "date_expiration": info.get("date_expiration"),
        }
    return {"resa_id": resa_id, "usager_id": usager_id}
