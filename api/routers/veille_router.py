"""
Module Veille — actualités, dossiers thématiques, abonnements.

Couvre le besoin d'un service de veille documentaire : publication régulière
d'actualités courtes (titre, résumé, sources, région, dossier thématique),
exposition publique avec filtres, et système d'abonnements aux alertes pour
diffusion par newsletter.

Endpoints :
- /api/admin/veille/dossiers          : CRUD dossiers thématiques (admin)
- /api/admin/veille/sous-thematiques  : CRUD sous-thématiques (admin)
- /api/admin/veille/actualites        : CRUD actualités (admin)
- /api/admin/veille/abonnements       : listing/désactivation abonnements (admin)
- /api/public/veille/dossiers         : listing dossiers actifs (public)
- /api/public/veille/actualites       : listing actualités publiées avec filtres
- /api/public/veille/actualites/{id}  : détail d'une actualité publiée
- /api/public/veille/abonnement       : inscription publique aux alertes
- /api/public/veille/abonnement/confirmer/{token} : confirmation double opt-in
- /api/public/veille/desinscription/{token}       : désinscription par lien
"""
from __future__ import annotations

import json
import logging
import secrets
import re
from typing import Any, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from pydantic import BaseModel

from db import get_db
from auth import require_admin_general
from services import rate_limit

logger = logging.getLogger(__name__)

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

admin_router = APIRouter(prefix="/api/admin/veille", tags=["admin-veille"])
public_router = APIRouter(prefix="/api/public/veille", tags=["public-veille"])


# ──────────────────────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────────────────────

def _row_actualite(row: dict) -> dict:
    """Normalise une ligne actualité pour réponse API."""
    sources = row.get("sources_json")
    if isinstance(sources, str):
        try:
            sources = json.loads(sources)
        except Exception:
            sources = []
    elif sources is None:
        sources = []
    out = dict(row)
    out["sources"] = sources or []
    out.pop("sources_json", None)
    return out


def _row_abonnement(row: dict) -> dict:
    out = dict(row)
    for key in ("dossiers_json", "regions_json"):
        v = out.get(key)
        if isinstance(v, str):
            try:
                v = json.loads(v)
            except Exception:
                v = []
        elif v is None:
            v = []
        out[key.replace("_json", "")] = v
        out.pop(key, None)
    out["actif"] = bool(out.get("actif"))
    out["confirme"] = bool(out.get("confirme"))
    return out


# ──────────────────────────────────────────────────────────────────────────
# Modèles Pydantic — entrées admin
# ──────────────────────────────────────────────────────────────────────────

class DossierIn(BaseModel):
    code: str
    nom: str
    description: Optional[str] = None
    couleur: Optional[str] = None
    icone: Optional[str] = None
    ordre: int = 0
    actif: bool = True


class SousThematiqueIn(BaseModel):
    dossier_id: int
    nom: str
    ordre: int = 0
    actif: bool = True


class ActualiteIn(BaseModel):
    titre: str
    resume: Optional[str] = None
    contenu: Optional[str] = None
    sources: list[dict] = []
    date_publication: Optional[str] = None  # ISO datetime
    region_code: Optional[str] = None
    dossier_id: Optional[int] = None
    sous_thematique_id: Optional[int] = None
    statut: str = "brouillon"
    image_url: Optional[str] = None
    public_freemium: bool = True


class AbonnementPublicIn(BaseModel):
    email: str
    nom: Optional[str] = None
    organisme: Optional[str] = None
    frequence: str = "hebdomadaire"
    dossiers: list[int] = []
    regions: list[str] = []


# ──────────────────────────────────────────────────────────────────────────
# CRUD — Dossiers thématiques (admin)
# ──────────────────────────────────────────────────────────────────────────

@admin_router.get("/dossiers")
def list_dossiers(user=Depends(require_admin_general), conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT id, code, nom, description, couleur, icone, ordre, actif, "
        "created_at, updated_at FROM veille_dossiers ORDER BY ordre ASC, nom ASC"
    )
    rows = cur.fetchall()
    cur.close()
    for r in rows:
        r["actif"] = bool(r.get("actif"))
    return rows


@admin_router.post("/dossiers")
def create_dossier(payload: DossierIn,
                   user=Depends(require_admin_general),
                   conn=Depends(get_db)):
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO veille_dossiers (code, nom, description, couleur, icone, ordre, actif) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s)",
        (payload.code, payload.nom, payload.description, payload.couleur,
         payload.icone, payload.ordre, 1 if payload.actif else 0)
    )
    new_id = cur.lastrowid
    conn.commit()
    cur.close()
    return {"id": new_id}


@admin_router.put("/dossiers/{dossier_id}")
def update_dossier(dossier_id: int, payload: DossierIn,
                   user=Depends(require_admin_general),
                   conn=Depends(get_db)):
    cur = conn.cursor()
    cur.execute(
        "UPDATE veille_dossiers SET code=%s, nom=%s, description=%s, "
        "couleur=%s, icone=%s, ordre=%s, actif=%s WHERE id=%s",
        (payload.code, payload.nom, payload.description, payload.couleur,
         payload.icone, payload.ordre, 1 if payload.actif else 0, dossier_id)
    )
    if cur.rowcount == 0:
        cur.close()
        raise HTTPException(404, "Dossier introuvable")
    conn.commit()
    cur.close()
    return {"ok": True}


@admin_router.delete("/dossiers/{dossier_id}")
def delete_dossier(dossier_id: int,
                   user=Depends(require_admin_general),
                   conn=Depends(get_db)):
    cur = conn.cursor()
    cur.execute("DELETE FROM veille_dossiers WHERE id=%s", (dossier_id,))
    if cur.rowcount == 0:
        cur.close()
        raise HTTPException(404, "Dossier introuvable")
    conn.commit()
    cur.close()
    return {"ok": True}


# ──────────────────────────────────────────────────────────────────────────
# CRUD — Sous-thématiques (admin)
# ──────────────────────────────────────────────────────────────────────────

@admin_router.get("/sous-thematiques")
def list_sous_thematiques(dossier_id: Optional[int] = None,
                          user=Depends(require_admin_general),
                          conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    if dossier_id:
        cur.execute(
            "SELECT id, dossier_id, nom, ordre, actif FROM veille_sous_thematiques "
            "WHERE dossier_id=%s ORDER BY ordre ASC, nom ASC",
            (dossier_id,)
        )
    else:
        cur.execute(
            "SELECT id, dossier_id, nom, ordre, actif FROM veille_sous_thematiques "
            "ORDER BY dossier_id ASC, ordre ASC, nom ASC"
        )
    rows = cur.fetchall()
    cur.close()
    for r in rows:
        r["actif"] = bool(r.get("actif"))
    return rows


@admin_router.post("/sous-thematiques")
def create_sous_thematique(payload: SousThematiqueIn,
                           user=Depends(require_admin_general),
                           conn=Depends(get_db)):
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO veille_sous_thematiques (dossier_id, nom, ordre, actif) "
        "VALUES (%s, %s, %s, %s)",
        (payload.dossier_id, payload.nom, payload.ordre, 1 if payload.actif else 0)
    )
    new_id = cur.lastrowid
    conn.commit()
    cur.close()
    return {"id": new_id}


@admin_router.put("/sous-thematiques/{st_id}")
def update_sous_thematique(st_id: int, payload: SousThematiqueIn,
                           user=Depends(require_admin_general),
                           conn=Depends(get_db)):
    cur = conn.cursor()
    cur.execute(
        "UPDATE veille_sous_thematiques SET dossier_id=%s, nom=%s, ordre=%s, "
        "actif=%s WHERE id=%s",
        (payload.dossier_id, payload.nom, payload.ordre,
         1 if payload.actif else 0, st_id)
    )
    if cur.rowcount == 0:
        cur.close()
        raise HTTPException(404, "Sous-thématique introuvable")
    conn.commit()
    cur.close()
    return {"ok": True}


@admin_router.delete("/sous-thematiques/{st_id}")
def delete_sous_thematique(st_id: int,
                           user=Depends(require_admin_general),
                           conn=Depends(get_db)):
    cur = conn.cursor()
    cur.execute("DELETE FROM veille_sous_thematiques WHERE id=%s", (st_id,))
    if cur.rowcount == 0:
        cur.close()
        raise HTTPException(404, "Sous-thématique introuvable")
    conn.commit()
    cur.close()
    return {"ok": True}


# ──────────────────────────────────────────────────────────────────────────
# CRUD — Actualités (admin)
# ──────────────────────────────────────────────────────────────────────────

@admin_router.get("/actualites")
def list_actualites_admin(statut: Optional[str] = None,
                          dossier_id: Optional[int] = None,
                          q: Optional[str] = None,
                          limit: int = 50,
                          offset: int = 0,
                          user=Depends(require_admin_general),
                          conn=Depends(get_db)):
    where = []
    args: list[Any] = []
    if statut:
        where.append("a.statut = %s"); args.append(statut)
    if dossier_id:
        where.append("a.dossier_id = %s"); args.append(dossier_id)
    if q:
        where.append("(a.titre LIKE %s OR a.resume LIKE %s)")
        args.extend([f"%{q}%", f"%{q}%"])
    sql = (
        "SELECT a.id, a.titre, a.resume, a.date_publication, a.region_code, "
        "a.dossier_id, a.sous_thematique_id, a.statut, a.image_url, "
        "a.public_freemium, a.created_at, a.updated_at, "
        "d.nom AS dossier_nom, st.nom AS sous_thematique_nom "
        "FROM veille_actualites a "
        "LEFT JOIN veille_dossiers d ON d.id = a.dossier_id "
        "LEFT JOIN veille_sous_thematiques st ON st.id = a.sous_thematique_id"
    )
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY a.date_publication DESC LIMIT %s OFFSET %s"
    args.extend([int(limit), int(offset)])
    cur = conn.cursor(dictionary=True)
    cur.execute(sql, tuple(args))
    rows = cur.fetchall()
    cur.close()
    for r in rows:
        r["public_freemium"] = bool(r.get("public_freemium"))
    return rows


@admin_router.get("/actualites/{actu_id}")
def get_actualite_admin(actu_id: int,
                        user=Depends(require_admin_general),
                        conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT * FROM veille_actualites WHERE id=%s", (actu_id,)
    )
    row = cur.fetchone()
    cur.close()
    if not row:
        raise HTTPException(404, "Actualité introuvable")
    row["public_freemium"] = bool(row.get("public_freemium"))
    return _row_actualite(row)


@admin_router.post("/actualites")
def create_actualite(payload: ActualiteIn,
                     user=Depends(require_admin_general),
                     conn=Depends(get_db)):
    auteur_id = (user or {}).get("sub")
    auteur_id = int(auteur_id) if (isinstance(auteur_id, str) and auteur_id.isdigit()) else None
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO veille_actualites
           (titre, resume, contenu, sources_json, date_publication, region_code,
            dossier_id, sous_thematique_id, auteur_id, statut, image_url,
            public_freemium)
           VALUES (%s, %s, %s, %s, COALESCE(%s, NOW()), %s, %s, %s, %s, %s, %s, %s)""",
        (payload.titre, payload.resume, payload.contenu,
         json.dumps(payload.sources or []),
         payload.date_publication, payload.region_code,
         payload.dossier_id, payload.sous_thematique_id, auteur_id,
         payload.statut, payload.image_url,
         1 if payload.public_freemium else 0)
    )
    new_id = cur.lastrowid
    conn.commit()
    cur.close()
    try:
        from services.actualites_search import fetch_full_actu, index_actualite_async
        full = fetch_full_actu(conn, new_id)
        if full:
            index_actualite_async(full)
    except Exception:
        pass
    return {"id": new_id}


@admin_router.put("/actualites/{actu_id}")
def update_actualite(actu_id: int, payload: ActualiteIn,
                     user=Depends(require_admin_general),
                     conn=Depends(get_db)):
    cur = conn.cursor()
    cur.execute(
        """UPDATE veille_actualites SET
           titre=%s, resume=%s, contenu=%s, sources_json=%s,
           date_publication=COALESCE(%s, date_publication),
           region_code=%s, dossier_id=%s, sous_thematique_id=%s,
           statut=%s, image_url=%s, public_freemium=%s
           WHERE id=%s""",
        (payload.titre, payload.resume, payload.contenu,
         json.dumps(payload.sources or []),
         payload.date_publication, payload.region_code,
         payload.dossier_id, payload.sous_thematique_id,
         payload.statut, payload.image_url,
         1 if payload.public_freemium else 0, actu_id)
    )
    if cur.rowcount == 0:
        cur.close()
        raise HTTPException(404, "Actualité introuvable")
    conn.commit()
    cur.close()
    try:
        from services.actualites_search import fetch_full_actu, index_actualite_async
        full = fetch_full_actu(conn, actu_id)
        if full:
            index_actualite_async(full)
    except Exception:
        pass
    return {"ok": True}


@admin_router.delete("/actualites/{actu_id}")
def delete_actualite(actu_id: int,
                     user=Depends(require_admin_general),
                     conn=Depends(get_db)):
    cur = conn.cursor()
    cur.execute("DELETE FROM veille_actualites WHERE id=%s", (actu_id,))
    if cur.rowcount == 0:
        cur.close()
        raise HTTPException(404, "Actualité introuvable")
    conn.commit()
    cur.close()
    try:
        from services.actualites_search import delete_actualite as _meili_del
        _meili_del(actu_id)
    except Exception:
        pass
    return {"ok": True}


# ──────────────────────────────────────────────────────────────────────────
# Abonnements — admin (lecture seule + désactivation)
# ──────────────────────────────────────────────────────────────────────────

@admin_router.get("/abonnements")
def list_abonnements_admin(actif: Optional[bool] = None,
                           confirme: Optional[bool] = None,
                           user=Depends(require_admin_general),
                           conn=Depends(get_db)):
    where = []
    args: list[Any] = []
    if actif is not None:
        where.append("actif = %s"); args.append(1 if actif else 0)
    if confirme is not None:
        where.append("confirme = %s"); args.append(1 if confirme else 0)
    sql = (
        "SELECT id, user_id, email, nom, organisme, frequence, dossiers_json, "
        "regions_json, actif, confirme, last_sent_at, created_at "
        "FROM veille_abonnements"
    )
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY created_at DESC LIMIT 500"
    cur = conn.cursor(dictionary=True)
    cur.execute(sql, tuple(args))
    rows = cur.fetchall()
    cur.close()
    return [_row_abonnement(r) for r in rows]


@admin_router.delete("/abonnements/{abo_id}")
def delete_abonnement_admin(abo_id: int,
                            user=Depends(require_admin_general),
                            conn=Depends(get_db)):
    cur = conn.cursor()
    cur.execute("DELETE FROM veille_abonnements WHERE id=%s", (abo_id,))
    if cur.rowcount == 0:
        cur.close()
        raise HTTPException(404, "Abonnement introuvable")
    conn.commit()
    cur.close()
    return {"ok": True}


@admin_router.post("/abonnements/{abo_id}/renvoyer-confirmation")
def resend_confirmation(abo_id: int,
                        user=Depends(require_admin_general),
                        conn=Depends(get_db)):
    """Renvoie le mail de double opt-in à un abonné qui ne l'a pas reçu ou
    n'a pas cliqué. Si l'abonné est déjà confirmé, ne fait rien."""
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT id, confirme, token_confirme FROM veille_abonnements WHERE id=%s",
        (abo_id,)
    )
    row = cur.fetchone()
    cur.close()
    if not row:
        raise HTTPException(404, "Abonnement introuvable")
    if row["confirme"]:
        return {"status": "already_confirmed"}
    if not row["token_confirme"]:
        # régénère un token au passage
        new_token = secrets.token_urlsafe(32)
        cur = conn.cursor()
        cur.execute(
            "UPDATE veille_abonnements SET token_confirme=%s WHERE id=%s",
            (new_token, abo_id)
        )
        conn.commit()
        cur.close()
    from services.veille_newsletter import send_confirmation_email
    ok = send_confirmation_email(abo_id, conn)
    return {"status": "sent" if ok else "send_failed"}


@admin_router.post("/newsletter/envoyer-maintenant")
def trigger_newsletter(frequence: str = "quotidien",
                       user=Depends(require_admin_general),
                       conn=Depends(get_db)):
    """Déclenche immédiatement l'envoi du digest pour la fréquence donnée.
    Utile pour tester ou pour rattraper un envoi raté. Met à jour last_sent_at
    en cas de succès."""
    if frequence not in ("quotidien", "hebdomadaire", "mensuel"):
        raise HTTPException(400, "Fréquence invalide")
    from services.veille_newsletter import send_digest
    return send_digest(frequence, conn)


# ──────────────────────────────────────────────────────────────────────────
# Endpoints publics
# ──────────────────────────────────────────────────────────────────────────

@public_router.get("/dossiers")
def list_dossiers_public(conn=Depends(get_db)):
    """Liste publique des dossiers thématiques actifs avec compteur d'actualités."""
    cur = conn.cursor(dictionary=True)
    cur.execute(
        """SELECT d.id, d.code, d.nom, d.description, d.couleur, d.icone, d.ordre,
                  COUNT(a.id) AS nb_actualites
           FROM veille_dossiers d
           LEFT JOIN veille_actualites a
                  ON a.dossier_id = d.id
                 AND a.statut = 'publie'
                 AND a.date_publication <= NOW()
           WHERE d.actif = 1
           GROUP BY d.id
           ORDER BY d.ordre ASC, d.nom ASC"""
    )
    rows = cur.fetchall()
    cur.close()
    return rows


@public_router.get("/regions/counts")
def regions_counts_public(dossier_id: Optional[int] = None,
                          conn=Depends(get_db)):
    """Compteur d'actualités publiées par code région — alimente la carte."""
    args: list[Any] = []
    sql = (
        "SELECT region_code, COUNT(*) AS n FROM veille_actualites "
        "WHERE statut='publie' AND date_publication<=NOW() "
        "AND region_code IS NOT NULL AND region_code != ''"
    )
    if dossier_id:
        sql += " AND dossier_id = %s"
        args.append(dossier_id)
    sql += " GROUP BY region_code"
    cur = conn.cursor()
    cur.execute(sql, tuple(args))
    rows = cur.fetchall()
    cur.close()
    return {r[0]: int(r[1]) for r in rows}


# ──────────────────────────────────────────────────────────────────────────
# Paywall — offres publiques, checkout, portail abonné, webhook Stripe
# ──────────────────────────────────────────────────────────────────────────

class CheckoutIn(BaseModel):
    email: str
    offre_id: int


class PortalIn(BaseModel):
    email: str


class LienAbonneIn(BaseModel):
    jeton: str


@public_router.get("/offres")
def list_offres_public(conn=Depends(get_db)):
    """Liste publique des offres payantes actives. Renvoie aussi
    `paywall_actif` pour que le frontend masque l'entrée si désactivé."""
    from services.veille_stripe import is_active, list_offres_publiques
    actif = is_active(conn)
    return {
        "paywall_actif": actif,
        "offres": list_offres_publiques(conn) if actif else [],
    }


@public_router.post("/checkout")
def public_checkout(payload: CheckoutIn, conn=Depends(get_db)):
    """Crée une session Stripe Checkout. Retourne {url} à laquelle le
    frontend doit rediriger pour le paiement."""
    email = (payload.email or "").strip().lower()
    if not _EMAIL_RE.match(email):
        raise HTTPException(400, "Adresse email invalide")
    from services.veille_stripe import is_active, create_checkout_session
    if not is_active(conn):
        raise HTTPException(503, "Paywall désactivé sur cet environnement")
    try:
        return create_checkout_session(conn, payload.offre_id, email)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        # Le détail de l'erreur va au journal ; l'usager reçoit un message sans contenu interne.
        logger.warning("Veille : ouverture du paiement Stripe en échec (%s)", e)
        raise HTTPException(502, "Le service de paiement est momentanément indisponible.")


def _email_du_lien(jeton: str) -> str:
    from services.veille_stripe import email_du_jeton
    email = email_du_jeton(jeton)
    if not email:
        raise HTTPException(401, "Lien expiré ou invalide : demandez-en un nouveau.")
    return email


def _envoyer_lien_abonne(email: str) -> None:
    """Tâche lancée après la réponse : recherche de l'abonné et envoi du lien.

    Toute demande reçoit sa réponse dans le même temps, que l'adresse soit abonnée
    ou non : ni le corps ni la durée de la réponse ne trahissent un abonné."""
    from db import get_db_connection
    from services.veille_stripe import a_un_client_stripe, is_active, jeton_abonne, _public_base
    conn = get_db_connection()
    try:
        if not (is_active(conn) and a_un_client_stripe(conn, email)):
            return
        from services.notification_service import send_email
        lien = f"{_public_base()}/veille/mon-abonnement?jeton={jeton_abonne(email)}"
        motif = send_email(
            email, "Gérer votre abonnement à la veille",
            "Bonjour,\n\nPour consulter votre abonnement, changer de moyen de paiement ou le résilier, "
            f"ouvrez ce lien dans les trente minutes :\n\n{lien}\n\n"
            "Si vous n'avez rien demandé, ignorez ce message : sans ce lien, personne ne peut "
            "accéder à votre abonnement.")
        if motif:
            logger.warning("Veille : envoi du lien d'abonné en échec (%s)", motif)
    except Exception as e:  # noqa: BLE001 — la tâche tourne après la réponse : elle journalise
        logger.warning("Veille : préparation du lien d'abonné en échec (%s)", e)
    finally:
        try:
            conn.close()
        except Exception:  # noqa: BLE001
            pass


@public_router.post("/portal")
def public_customer_portal(payload: PortalIn, taches: BackgroundTasks,
                           _rl=Depends(rate_limit.limiter("veille_lien_abonne", max_calls=5, window_s=600))):
    """Envoie à l'abonné un lien signé vers la gestion de son abonnement.

    L'adresse seule n'ouvre rien : la réponse est la même que l'adresse soit
    abonnée ou non, et seul le lien reçu dans la boîte de l'abonné ouvre son
    statut et le portail Stripe à son nom."""
    email = (payload.email or "").strip().lower()
    if not _EMAIL_RE.match(email):
        raise HTTPException(400, "Adresse email invalide")
    rate_limit.check_cle(f"veille_lien_abonne:{email}", max_calls=3, window_s=3600)
    taches.add_task(_envoyer_lien_abonne, email)
    return {"envoye": True,
            "message": "Si un abonnement est associé à cette adresse, vous allez recevoir un lien pour le gérer."}


@public_router.post("/portal/ouvrir")
def public_ouvrir_portail(payload: LienAbonneIn, conn=Depends(get_db)):
    """Ouvre le portail Stripe de l'abonné désigné par le lien signé."""
    email = _email_du_lien(payload.jeton)
    from services.veille_stripe import create_portal_session, is_active
    if not is_active(conn):
        raise HTTPException(503, "Paywall désactivé sur cet environnement")
    try:
        return create_portal_session(conn, email)
    except ValueError:
        raise HTTPException(404, "Aucun abonnement n'est associé à cette adresse.")
    except Exception as e:
        logger.warning("Veille : ouverture du portail Stripe en échec (%s)", e)
        raise HTTPException(502, "Le service de paiement est momentanément indisponible.")


@public_router.post("/mon-statut")
def public_subscription_status(payload: LienAbonneIn, conn=Depends(get_db)):
    """Statut de l'abonné désigné par le lien signé : anonyme, freemium ou
    abonné, avec l'offre et la fin de la période en cours."""
    email = _email_du_lien(payload.jeton)
    from services.veille_stripe import get_status_for_email
    statut = get_status_for_email(conn, email)
    statut["email"] = email
    return statut


@public_router.get("/paiement/{session_id}")
def public_statut_paiement(session_id: str, conn=Depends(get_db),
                           _rl=Depends(rate_limit.limiter("veille_paiement", max_calls=30, window_s=600))):
    """Après le paiement, la page de retour connaît l'identifiant secret de la
    session Checkout : il ne donne que le niveau d'accès de cet abonné."""
    from services.veille_stripe import statut_du_paiement
    try:
        return statut_du_paiement(conn, session_id)
    except Exception as e:
        logger.warning("Veille : lecture d'une session de paiement en échec (%s)", e)
        return {"tier": "inconnu"}


@public_router.post("/stripe-webhook", include_in_schema=False)
async def stripe_webhook(request: Request, conn=Depends(get_db)):
    """Webhook Stripe : valide la signature, met à jour les souscriptions.
    À déclarer côté tableau de bord Stripe avec l'URL publique de cet endpoint."""
    from services.veille_stripe import handle_webhook
    payload = await request.body()
    sig = request.headers.get("stripe-signature", "")
    try:
        return handle_webhook(conn, payload, sig)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        logger.error("Veille : traitement d'un événement Stripe en échec (%s)", e)
        raise HTTPException(500, "Événement non traité.")


# ──────────────────────────────────────────────────────────────────────────
# Admin — CRUD offres et listing souscriptions
# ──────────────────────────────────────────────────────────────────────────

class OffreIn(BaseModel):
    code: str
    nom: str
    description: Optional[str] = None
    prix_centimes: int
    devise: str = "EUR"
    periodicite: str = "annuel"  # mensuel | annuel
    stripe_price_id: Optional[str] = None
    ordre: int = 0
    actif: bool = True


@admin_router.get("/offres")
def list_offres_admin(user=Depends(require_admin_general), conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT id, code, nom, description, prix_centimes, devise, periodicite, "
        "stripe_price_id, ordre, actif, created_at, updated_at "
        "FROM veille_offres ORDER BY ordre ASC, prix_centimes ASC"
    )
    rows = cur.fetchall()
    cur.close()
    for r in rows:
        r["actif"] = bool(r.get("actif"))
    return rows


@admin_router.post("/offres")
def create_offre(payload: OffreIn,
                 user=Depends(require_admin_general),
                 conn=Depends(get_db)):
    if payload.periodicite not in ("mensuel", "annuel"):
        raise HTTPException(400, "Périodicité invalide")
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO veille_offres (code, nom, description, prix_centimes, "
        "devise, periodicite, stripe_price_id, ordre, actif) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (payload.code, payload.nom, payload.description, payload.prix_centimes,
         payload.devise, payload.periodicite, payload.stripe_price_id,
         payload.ordre, 1 if payload.actif else 0)
    )
    new_id = cur.lastrowid
    conn.commit()
    cur.close()
    return {"id": new_id}


@admin_router.put("/offres/{offre_id}")
def update_offre(offre_id: int, payload: OffreIn,
                 user=Depends(require_admin_general),
                 conn=Depends(get_db)):
    cur = conn.cursor()
    cur.execute(
        "UPDATE veille_offres SET code=%s, nom=%s, description=%s, "
        "prix_centimes=%s, devise=%s, periodicite=%s, stripe_price_id=%s, "
        "ordre=%s, actif=%s WHERE id=%s",
        (payload.code, payload.nom, payload.description, payload.prix_centimes,
         payload.devise, payload.periodicite, payload.stripe_price_id,
         payload.ordre, 1 if payload.actif else 0, offre_id)
    )
    if cur.rowcount == 0:
        cur.close()
        raise HTTPException(404, "Offre introuvable")
    conn.commit()
    cur.close()
    return {"ok": True}


@admin_router.delete("/offres/{offre_id}")
def delete_offre(offre_id: int,
                 user=Depends(require_admin_general),
                 conn=Depends(get_db)):
    cur = conn.cursor()
    cur.execute("DELETE FROM veille_offres WHERE id=%s", (offre_id,))
    if cur.rowcount == 0:
        cur.close()
        raise HTTPException(404, "Offre introuvable")
    conn.commit()
    cur.close()
    return {"ok": True}


@admin_router.get("/souscriptions")
def list_souscriptions_admin(statut: Optional[str] = None,
                             user=Depends(require_admin_general),
                             conn=Depends(get_db)):
    where = []
    args: list[Any] = []
    if statut:
        where.append("s.statut = %s"); args.append(statut)
    sql = (
        "SELECT s.id, s.email, s.offre_id, o.nom AS offre_nom, "
        "s.stripe_customer_id, s.stripe_subscription_id, s.statut, "
        "s.date_debut, s.current_period_end, s.cancel_at_period_end, "
        "s.created_at "
        "FROM veille_souscriptions s "
        "LEFT JOIN veille_offres o ON o.id = s.offre_id"
    )
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY s.created_at DESC LIMIT 500"
    cur = conn.cursor(dictionary=True)
    cur.execute(sql, tuple(args))
    rows = cur.fetchall()
    cur.close()
    return rows


@public_router.get("/actualites")
def list_actualites_public(dossier_id: Optional[int] = None,
                           sous_thematique_id: Optional[int] = None,
                           region_code: Optional[str] = None,
                           q: Optional[str] = None,
                           limit: int = 20,
                           offset: int = 0,
                           conn=Depends(get_db)):
    """Liste publique des actualités publiées avec filtres et pagination."""
    where = ["a.statut = 'publie'", "a.date_publication <= NOW()"]
    args: list[Any] = []
    if dossier_id:
        where.append("a.dossier_id = %s"); args.append(dossier_id)
    if sous_thematique_id:
        where.append("a.sous_thematique_id = %s"); args.append(sous_thematique_id)
    if region_code:
        where.append("a.region_code = %s"); args.append(region_code)
    if q:
        where.append("(a.titre LIKE %s OR a.resume LIKE %s)")
        args.extend([f"%{q}%", f"%{q}%"])
    sql = (
        "SELECT a.id, a.titre, a.resume, a.date_publication, a.region_code, "
        "a.dossier_id, a.sous_thematique_id, a.image_url, a.public_freemium, "
        "d.nom AS dossier_nom, d.code AS dossier_code, "
        "st.nom AS sous_thematique_nom "
        "FROM veille_actualites a "
        "LEFT JOIN veille_dossiers d ON d.id = a.dossier_id "
        "LEFT JOIN veille_sous_thematiques st ON st.id = a.sous_thematique_id "
        "WHERE " + " AND ".join(where) +
        " ORDER BY a.date_publication DESC LIMIT %s OFFSET %s"
    )
    args.extend([int(limit), int(offset)])
    cur = conn.cursor(dictionary=True)
    cur.execute(sql, tuple(args))
    rows = cur.fetchall()
    cur.close()
    for r in rows:
        r["public_freemium"] = bool(r.get("public_freemium"))
    return rows


@public_router.get("/recherche")
def search_actualites_public(q: str = "",
                             dossier_id: Optional[int] = None,
                             sous_thematique_id: Optional[int] = None,
                             region_code: Optional[str] = None,
                             limit: int = 20,
                             offset: int = 0):
    """Recherche full-text Meilisearch sur les actualités publiées, avec
    facettes en temps réel. Renvoie hits + facetDistribution + estimatedTotalHits."""
    try:
        from services.actualites_search import search as _search
    except Exception as e:
        logger.warning("Veille : moteur de recherche indisponible (%s)", e)
        raise HTTPException(503, "La recherche est momentanément indisponible.")
    filters = ['statut = "publie"']
    if dossier_id:
        filters.append(f"dossier_id = {int(dossier_id)}")
    if sous_thematique_id:
        filters.append(f"sous_thematique_id = {int(sous_thematique_id)}")
    if region_code:
        # Échappement basique : on n'accepte que des codes alphanumériques courts
        rc = "".join(c for c in region_code if c.isalnum() or c in "-_")[:20]
        if rc:
            filters.append(f'region_code = "{rc}"')
    try:
        return _search(q, filters, limit=limit, offset=offset)
    except Exception as e:
        logger.warning("Veille : recherche des actualités en échec (%s)", e)
        raise HTTPException(502, "La recherche est momentanément indisponible.")


@admin_router.post("/reindex-meilisearch")
def reindex_meilisearch(user=Depends(require_admin_general),
                        conn=Depends(get_db)):
    """Réindexation complète des actualités dans Meilisearch.
    Utile après un changement de configuration ou une désync constatée."""
    try:
        from services.actualites_search import configure_index, reindex_all
        configure_index()
        n = reindex_all(conn)
        return {"status": "ok", "indexed": n}
    except Exception as e:
        raise HTTPException(500, f"Échec de la réindexation : {e}")


@public_router.get("/actualites/{actu_id}")
def get_actualite_public(actu_id: int, conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT a.*, d.nom AS dossier_nom, d.code AS dossier_code, "
        "st.nom AS sous_thematique_nom "
        "FROM veille_actualites a "
        "LEFT JOIN veille_dossiers d ON d.id = a.dossier_id "
        "LEFT JOIN veille_sous_thematiques st ON st.id = a.sous_thematique_id "
        "WHERE a.id=%s AND a.statut='publie' AND a.date_publication<=NOW()",
        (actu_id,)
    )
    row = cur.fetchone()
    cur.close()
    if not row:
        raise HTTPException(404, "Actualité introuvable ou non publiée")
    row["public_freemium"] = bool(row.get("public_freemium"))
    return _row_actualite(row)


@public_router.post("/abonnement")
def public_subscribe(payload: AbonnementPublicIn, conn=Depends(get_db),
                     _rl=Depends(rate_limit.limiter("veille_abonnement", max_calls=5, window_s=600))):
    """Inscription publique aux alertes (double opt-in : un email de confirmation
    sera envoyé contenant le lien à cliquer pour activer l'abonnement)."""
    email = (payload.email or "").strip().lower()
    if not _EMAIL_RE.match(email):
        raise HTTPException(400, "Adresse email invalide")
    if payload.frequence not in ("quotidien", "hebdomadaire", "mensuel"):
        raise HTTPException(400, "Fréquence invalide")
    # La confirmation vise une adresse encore déclarée : une même boîte n'en reçoit que quelques-unes.
    rate_limit.check_cle(f"veille_abonnement:{email}", max_calls=3, window_s=3600)
    token_unsub = secrets.token_urlsafe(32)
    token_conf = secrets.token_urlsafe(32)
    cur = conn.cursor()
    cur.execute(
        """INSERT INTO veille_abonnements
           (email, nom, organisme, frequence, dossiers_json, regions_json,
            actif, confirme, token_unsubscribe, token_confirme)
           VALUES (%s, %s, %s, %s, %s, %s, 1, 0, %s, %s)""",
        (email, payload.nom, payload.organisme, payload.frequence,
         json.dumps(payload.dossiers or []),
         json.dumps(payload.regions or []),
         token_unsub, token_conf)
    )
    new_id = cur.lastrowid
    conn.commit()
    cur.close()
    # Envoi du mail de confirmation (best-effort, non bloquant pour le client)
    try:
        from services.veille_newsletter import send_confirmation_email
        send_confirmation_email(new_id, conn)
    except Exception:
        # L'admin pourra renvoyer la confirmation manuellement via l'endpoint
        # /admin/veille/abonnements/{id}/renvoyer-confirmation au besoin.
        pass
    return {"id": new_id, "status": "pending_confirmation"}


@public_router.get("/abonnement/confirmer/{token}")
def public_confirm_subscription(token: str, conn=Depends(get_db)):
    cur = conn.cursor()
    cur.execute(
        "UPDATE veille_abonnements SET confirme=1, token_confirme=NULL "
        "WHERE token_confirme=%s",
        (token,)
    )
    if cur.rowcount == 0:
        cur.close()
        raise HTTPException(404, "Lien de confirmation invalide ou déjà utilisé")
    conn.commit()
    cur.close()
    return {"status": "confirmed"}


@public_router.get("/desinscription/{token}")
def public_unsubscribe(token: str, conn=Depends(get_db)):
    cur = conn.cursor()
    cur.execute(
        "UPDATE veille_abonnements SET actif=0 WHERE token_unsubscribe=%s",
        (token,)
    )
    if cur.rowcount == 0:
        cur.close()
        raise HTTPException(404, "Lien de désinscription invalide")
    conn.commit()
    cur.close()
    return {"status": "unsubscribed"}
