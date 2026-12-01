"""
Module Action culturelle (GAC intégré) — événements, inscriptions, calendrier.
"""
from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File
from fastapi.responses import Response
from pydantic import BaseModel
from typing import Optional, List
from datetime import date, datetime
import csv as _csv
import io as _io
import re as _re
from db import get_db
from auth import get_current_user, get_current_user_optional, jeton_pont_de_l_agent, require_module_admin
from services import rate_limit as rl

router = APIRouter(prefix="/api/action-culturelle", tags=["action-culturelle"])


def _dict(row, cols):
    d = dict(zip(cols, row))
    for k, v in d.items():
        if isinstance(v, (date, datetime)):
            d[k] = v.isoformat()
    return d


# ── Schemas ──────────────────────────────────────────────────────────────────

class EvenementIn(BaseModel):
    titre: str
    description: Optional[str] = None
    categorie: str = "animation"
    date_debut: str
    date_fin: Optional[str] = None
    lieu: str = ""
    capacite: Optional[int] = None
    intervenant: str = ""
    public_cible: str = "tout_public"
    site_id: Optional[int] = None
    gratuit: bool = True
    tarif: Optional[float] = None
    statut: str = "brouillon"
    publier_site: bool = True
    image_url: Optional[str] = None
    inscription_active: bool = True
    date_ouverture_inscriptions: Optional[str] = None
    date_cloture_inscriptions: Optional[str] = None
    champs_obligatoires: Optional[str] = None
    commentaires_actifs: bool = True

class InscriptionIn(BaseModel):
    usager_id: Optional[int] = None
    numero_carte: str = ""
    code: str = ""
    nom: str = ""
    prenom: str = ""
    email: str = ""
    telephone: str = ""
    tranche_age: str = ""
    nb_places: int = 1


# ── Événements ───────────────────────────────────────────────────────────────

EVT_COLS = ["id","titre","description","categorie","date_debut","date_fin","lieu","capacite",
            "intervenant","public_cible","site_id","gratuit","tarif","statut","publier_site","image_url","created_by","created_at",
            "inscription_active","date_ouverture_inscriptions","date_cloture_inscriptions","champs_obligatoires","commentaires_actifs","apidae_id"]

@router.post("/pont-gac", summary="Jeton de passage vers le module d'action culturelle",
             description="Jeton d'une minute à placer dans l'adresse du cadre ; il n'ouvre aucune route du SIGB.")
def pont_gac(conn=Depends(get_db), user=Depends(require_module_admin("action_culturelle"))):
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='gac_url'")
    ligne = cur.fetchone()
    cur.close()
    adresse = (ligne[0] if ligne else "") or ""
    if not adresse:
        raise HTTPException(409, "L'adresse du module d'action culturelle reste à régler : Administration, réglages du portail.")
    return {**jeton_pont_de_l_agent(user, conn), "adresse": adresse}


@router.get("/evenements")
def list_evenements(
    statut: str = Query(""),
    categorie: str = Query(""),
    date_debut: str = Query(""),
    date_fin: str = Query(""),
    site_id: int = Query(None),
    limit: int = Query(100),
    conn=Depends(get_db), _=Depends(require_module_admin("action_culturelle")),
):
    cur = conn.cursor()
    where, vals = ["1=1"], []
    if statut:
        where.append("e.statut=%s"); vals.append(statut)
    if categorie:
        where.append("e.categorie=%s"); vals.append(categorie)
    if date_debut:
        where.append("e.date_debut >= %s"); vals.append(date_debut)
    if date_fin:
        where.append("e.date_debut <= %s"); vals.append(date_fin)
    if site_id:
        where.append("e.site_id=%s"); vals.append(site_id)

    cur.execute(f"""
        SELECT e.id, e.titre, e.description, e.categorie, e.date_debut, e.date_fin, e.lieu, e.capacite,
               e.intervenant, e.public_cible, e.site_id, e.gratuit, e.tarif, e.statut, e.publier_site, e.image_url, e.created_by, e.created_at,
               e.inscription_active, e.date_ouverture_inscriptions, e.date_cloture_inscriptions, e.champs_obligatoires, e.commentaires_actifs, e.apidae_id,
               (SELECT SUM(nb_places) FROM ac_inscriptions WHERE evenement_id=e.id AND statut='inscrit') AS nb_inscrits,
               COALESCE(s.nom, '') AS site_nom
        FROM ac_evenements e LEFT JOIN sites s ON s.id=e.site_id
        WHERE {' AND '.join(where)}
        ORDER BY e.date_debut DESC LIMIT %s
    """, vals + [limit])
    cols = EVT_COLS + ["nb_inscrits", "site_nom"]
    rows = [_dict(r, cols) for r in cur.fetchall()]
    cur.close()
    return rows

@router.get("/evenements/{eid}")
def get_evenement(eid: int, conn=Depends(get_db), _=Depends(require_module_admin("action_culturelle"))):
    cur = conn.cursor()
    cur.execute(f"SELECT {','.join(EVT_COLS)} FROM ac_evenements WHERE id=%s", (eid,))
    row = cur.fetchone()
    if not row:
        cur.close(); raise HTTPException(404, "Événement introuvable")
    evt = _dict(row, EVT_COLS)

    # Inscriptions
    cur.execute("""
        SELECT i.id, i.usager_id, i.nom, i.email, i.telephone, i.nb_places, i.statut, i.created_at,
               COALESCE(CONCAT(u.prenom, ' ', u.nom), TRIM(CONCAT(i.prenom, ' ', i.nom))) AS nom_complet,
               i.prenom, i.tranche_age, i.numero_carte, i.carte_a_verifier
        FROM ac_inscriptions i LEFT JOIN usagers u ON u.id=i.usager_id
        WHERE i.evenement_id=%s ORDER BY i.created_at
    """, (eid,))
    insc_cols = ["id","usager_id","nom","email","telephone","nb_places","statut","created_at","nom_complet","prenom","tranche_age","numero_carte","carte_a_verifier"]
    evt["inscriptions"] = [_dict(r, insc_cols) for r in cur.fetchall()]
    evt["nb_inscrits"] = sum(i["nb_places"] for i in evt["inscriptions"] if i["statut"] == "inscrit")
    cur.close()
    return evt

@router.post("/evenements", status_code=201)
def create_evenement(body: EvenementIn, conn=Depends(get_db), user=Depends(require_module_admin("action_culturelle"))):
    cur = conn.cursor()
    cur.execute("""INSERT INTO ac_evenements (titre,description,categorie,date_debut,date_fin,lieu,capacite,
                   intervenant,public_cible,site_id,gratuit,tarif,statut,publier_site,image_url,created_by,
                   inscription_active,date_ouverture_inscriptions,date_cloture_inscriptions,champs_obligatoires,commentaires_actifs)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (body.titre, body.description, body.categorie, body.date_debut, body.date_fin or None,
                 body.lieu, body.capacite, body.intervenant, body.public_cible, body.site_id,
                 int(body.gratuit), body.tarif, body.statut, int(body.publier_site), body.image_url,
                 user.get("login", ""), int(body.inscription_active), body.date_ouverture_inscriptions or None,
                 body.date_cloture_inscriptions or None, body.champs_obligatoires or None, int(body.commentaires_actifs)))
    eid = cur.lastrowid
    conn.commit(); cur.close()
    return get_evenement(eid, conn)

@router.put("/evenements/{eid}")
def update_evenement(eid: int, body: EvenementIn, conn=Depends(get_db), _=Depends(require_module_admin("action_culturelle"))):
    cur = conn.cursor()
    cur.execute("SELECT statut FROM ac_evenements WHERE id=%s", (eid,))
    _old = cur.fetchone()
    _ancien_statut = _old[0] if _old else None
    cur.execute("""UPDATE ac_evenements SET titre=%s,description=%s,categorie=%s,date_debut=%s,date_fin=%s,
                   lieu=%s,capacite=%s,intervenant=%s,public_cible=%s,site_id=%s,gratuit=%s,tarif=%s,
                   statut=%s,publier_site=%s,image_url=%s,inscription_active=%s,date_ouverture_inscriptions=%s,
                   date_cloture_inscriptions=%s,champs_obligatoires=%s,commentaires_actifs=%s WHERE id=%s""",
                (body.titre, body.description, body.categorie, body.date_debut, body.date_fin or None,
                 body.lieu, body.capacite, body.intervenant, body.public_cible, body.site_id,
                 int(body.gratuit), body.tarif, body.statut, int(body.publier_site), body.image_url,
                 int(body.inscription_active), body.date_ouverture_inscriptions or None,
                 body.date_cloture_inscriptions or None, body.champs_obligatoires or None, int(body.commentaires_actifs), eid))
    conn.commit(); cur.close()
    if body.statut == "annule" and _ancien_statut != "annule":
        try:
            _notifier_annulation_evenement(conn, eid)
        except Exception:
            pass
    return get_evenement(eid, conn)

@router.delete("/evenements/{eid}")
def delete_evenement(eid: int, conn=Depends(get_db), _=Depends(require_module_admin("action_culturelle"))):
    cur = conn.cursor()
    cur.execute("DELETE FROM ac_evenements WHERE id=%s", (eid,))
    conn.commit(); cur.close()
    return {"ok": True}


def _promouvoir_liste_attente(conn, eid: int) -> int:
    """Quand des places se libèrent, promeut les inscriptions en liste d'attente
    (les plus anciennes d'abord, dans la limite de la capacité) et les notifie."""
    from services.notification_service import send_email
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT titre, date_debut, lieu, capacite FROM ac_evenements WHERE id=%s", (eid,))
    evt = cur.fetchone()
    if not evt or not evt["capacite"]:
        cur.close(); return 0
    nb = _nom_bib(conn.cursor())
    promus = 0
    while True:
        cur.execute("SELECT COALESCE(SUM(nb_places),0) AS t FROM ac_inscriptions "
                    "WHERE evenement_id=%s AND statut='inscrit'", (eid,))
        libre = evt["capacite"] - cur.fetchone()["t"]
        if libre <= 0:
            break
        cur.execute("SELECT id, nom, email FROM ac_inscriptions "
                    "WHERE evenement_id=%s AND statut='liste_attente' AND nb_places<=%s "
                    "ORDER BY created_at, id LIMIT 1", (eid, libre))
        suivant = cur.fetchone()
        if not suivant:
            break
        c2 = conn.cursor()
        c2.execute("UPDATE ac_inscriptions SET statut='inscrit' WHERE id=%s", (suivant["id"],))
        conn.commit(); c2.close()
        promus += 1
        if suivant.get("email"):
            corps = (f"{_bonjour(suivant.get('nom'), suivant.get('usager_id'))}\n\nUne place s'est libérée : vous êtes désormais "
                     f"inscrit(e) à « {evt['titre']} », le {evt['date_debut']}"
                     + (f" à {evt['lieu']}" if evt.get('lieu') else "") + ".\n\nÀ bientôt,\n" + nb)
            try:
                send_email(suivant["email"], f"[{nb}] Une place s'est libérée : {evt['titre']}", corps)
            except Exception:
                pass
    cur.close()
    return promus


def _bonjour(nom, lie_au_compte) -> str:
    """Le nom déclaré par un visiteur anonyme n'entre pas dans un courriel : l'adresse aussi est
    déclarée, et ce serait laisser un inconnu écrire à un tiers au nom de la bibliothèque."""
    return f"Bonjour {nom}," if nom and lie_au_compte else "Bonjour,"


def _notifier_annulation_evenement(conn, eid: int) -> int:
    """Prévient par courriel tous les inscrits et la liste d'attente d'un événement annulé."""
    from services.notification_service import send_email
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT titre, date_debut FROM ac_evenements WHERE id=%s", (eid,))
    evt = cur.fetchone()
    if not evt:
        cur.close(); return 0
    nb = _nom_bib(conn.cursor())
    cur.execute("SELECT nom, email, usager_id FROM ac_inscriptions WHERE evenement_id=%s "
                "AND statut IN ('inscrit','liste_attente') AND email<>''", (eid,))
    dest = cur.fetchall(); cur.close()
    n = 0
    for d in dest:
        corps = (f"{_bonjour(d.get('nom'), d.get('usager_id'))}\n\nNous sommes au regret de vous informer que l'événement "
                 f"« {evt['titre']} » prévu le {evt['date_debut']} est annulé.\n\nAvec nos excuses,\n{nb}")
        try:
            if not send_email(d["email"], f"[{nb}] Annulation : {evt['titre']}", corps):
                n += 1
        except Exception:
            pass
    return n


# ── Inscriptions ─────────────────────────────────────────────────────────────

def confirmer_inscription(conn, resultat: dict):
    """Accuse réception d'une inscription par courriel, sans jamais faire échouer l'inscription."""
    if not resultat.get("email"):
        return
    try:
        from services.notification_service import send_email
        nb = _nom_bib(conn.cursor())
        titre = resultat["titre"]
        bonjour = _bonjour(resultat.get("nom"), resultat.get("lie_au_compte"))
        if resultat["statut"] == "liste_attente":
            suj = f"[{nb}] Liste d'attente : {titre}"
            corps = (f"{bonjour}\n\nVotre demande d'inscription à « {titre} » a bien été reçue. "
                     f"L'événement étant complet, vous êtes placé(e) en liste d'attente ; nous vous préviendrons "
                     f"par courriel si une place se libère.\n\n{nb}")
        else:
            suj = f"[{nb}] Inscription confirmée : {titre}"
            corps = f"{bonjour}\n\nVotre inscription à « {titre} » est confirmée.\n\nÀ bientôt,\n{nb}"
        send_email(resultat["email"], suj, corps)
    except Exception:
        pass


@router.post("/evenements/{eid}/inscriptions", status_code=201)
def inscrire(eid: int, body: InscriptionIn, conn=Depends(get_db), agent=Depends(get_current_user_optional),
             _rl=Depends(rl.limiter("agenda_inscription_directe", max_calls=10, window_s=300))):
    """Inscription à un événement. Seul un agent identifié peut désigner un lecteur par son
    identifiant interne ; un visiteur s'inscrit par son numéro de carte ou son courriel."""
    from services import agenda
    usager = body.usager_id if agent else None
    resultat = agenda.inscrire(conn, eid, body.model_dump(), usager_connecte=usager)
    # Un agent répond du nom qu'il saisit ; seul un visiteur anonyme reçoit l'accusé sans nom.
    resultat["lie_au_compte"] = resultat.get("lie_au_compte") or bool(agent)
    confirmer_inscription(conn, resultat)
    return {"id": resultat["id"], "statut": resultat["statut"]} if agent else {"statut": resultat["statut"]}

@router.post("/inscriptions/{iid}/rattacher", summary="Vérifier un numéro de carte déclaré et rattacher l'inscription au lecteur")
def rattacher_inscription(iid: int, conn=Depends(get_db), _=Depends(require_module_admin("action_culturelle"))):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT numero_carte FROM ac_inscriptions WHERE id=%s", (iid,))
    ligne = cur.fetchone()
    if not ligne:
        cur.close(); raise HTTPException(404, "Inscription introuvable")
    cur.execute("SELECT id FROM usagers WHERE numero=%s AND actif=1", (ligne["numero_carte"],))
    usager = cur.fetchone()
    if not usager:
        cur.close(); raise HTTPException(400, "Ce numéro de carte ne correspond à aucun lecteur actif.")
    cur.execute("UPDATE ac_inscriptions SET usager_id=%s, carte_a_verifier=0 WHERE id=%s", (usager["id"], iid))
    conn.commit(); cur.close()
    return {"ok": True, "usager_id": usager["id"]}


@router.patch("/inscriptions/{iid}/statut")
def update_inscription_statut(iid: int, statut: str = Query(...), conn=Depends(get_db), _=Depends(require_module_admin("action_culturelle"))):
    if statut not in ("inscrit", "liste_attente", "annule", "present", "absent"):
        raise HTTPException(400, "Statut invalide")
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT evenement_id, statut FROM ac_inscriptions WHERE id=%s", (iid,))
    row = cur.fetchone()
    c2 = conn.cursor(); c2.execute("UPDATE ac_inscriptions SET statut=%s WHERE id=%s", (statut, iid)); conn.commit(); c2.close()
    cur.close()
    if row and row["statut"] == "inscrit" and statut != "inscrit":
        _promouvoir_liste_attente(conn, row["evenement_id"])
    return {"ok": True}

@router.delete("/inscriptions/{iid}")
def delete_inscription(iid: int, conn=Depends(get_db), _=Depends(require_module_admin("action_culturelle"))):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT evenement_id, statut FROM ac_inscriptions WHERE id=%s", (iid,))
    row = cur.fetchone()
    c2 = conn.cursor(); c2.execute("DELETE FROM ac_inscriptions WHERE id=%s", (iid,)); conn.commit(); c2.close()
    cur.close()
    if row and row["statut"] == "inscrit":
        _promouvoir_liste_attente(conn, row["evenement_id"])
    return {"ok": True}


# ── Calendrier public ────────────────────────────────────────────────────────

@router.get("/public/evenements")
def public_evenements(mois: str = Query(""), conn=Depends(get_db)):
    """Liste des événements publiés (accessible sans auth)."""
    cur = conn.cursor()
    where = ["e.statut='publie'", "e.publier_site=1"]
    vals = []
    if mois:
        where.append("DATE_FORMAT(e.date_debut, '%%Y-%%m') = %s")
        vals.append(mois)
    else:
        where.append("e.date_debut >= CURDATE()")

    cur.execute(f"""
        SELECT e.id, e.titre, e.description, e.categorie, e.date_debut, e.date_fin, e.lieu, e.capacite,
               e.intervenant, e.public_cible, e.gratuit, e.tarif, e.image_url,
               (SELECT COALESCE(SUM(nb_places), 0) FROM ac_inscriptions WHERE evenement_id=e.id AND statut='inscrit') AS nb_inscrits,
               COALESCE(s.nom, '') AS site_nom
        FROM ac_evenements e LEFT JOIN sites s ON s.id=e.site_id
        WHERE {' AND '.join(where)}
        ORDER BY e.date_debut LIMIT 50
    """, vals)
    cols = ["id","titre","description","categorie","date_debut","date_fin","lieu","capacite",
            "intervenant","public_cible","gratuit","tarif","image_url","nb_inscrits","site_nom"]
    rows = [_dict(r, cols) for r in cur.fetchall()]
    cur.close()
    return rows


# ── Stats (pour rapport SLL codes H) ─────────────────────────────────────────

@router.get("/stats")
def stats_action_culturelle(annee: int = Query(None), conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    a = annee or date.today().year
    cur.execute("SELECT categorie, COUNT(*) AS nb, SUM((SELECT COALESCE(SUM(nb_places),0) FROM ac_inscriptions WHERE evenement_id=e.id AND statut IN ('inscrit','present'))) AS frequentation FROM ac_evenements e WHERE YEAR(e.date_debut)=%s AND e.statut != 'annule' GROUP BY e.categorie", (a,))
    par_categorie = [{"categorie": r[0], "nb_evenements": r[1], "frequentation": int(r[2] or 0)} for r in cur.fetchall()]

    cur.execute("SELECT COUNT(*) FROM ac_evenements WHERE YEAR(date_debut)=%s AND statut != 'annule'", (a,))
    total_evt = cur.fetchone()[0]
    cur.execute("SELECT COALESCE(SUM(i.nb_places), 0) FROM ac_inscriptions i JOIN ac_evenements e ON e.id=i.evenement_id WHERE YEAR(e.date_debut)=%s AND i.statut IN ('inscrit','present') AND e.statut != 'annule'", (a,))
    total_freq = cur.fetchone()[0]

    cur.close()
    return {
        "annee": a,
        "total_evenements": total_evt,
        "frequentation_totale": int(total_freq),
        "par_categorie": par_categorie,
    }


# ── Rappels automatiques avant événement ──────────────────────────────────────

def _nom_bib(cur) -> str:
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='nom_bibliotheque'")
    r = cur.fetchone()
    return (r[0] if r and r[0] else "La bibliothèque")


def envoyer_rappels_evenement(conn, eid: int, force: bool = False) -> dict:
    """Envoie un rappel par courriel aux inscrits (statut 'inscrit') d'un événement.
    N'envoie qu'une fois par inscription (rappel_le) sauf si force=True. Retourne un rapport."""
    from services.notification_service import send_email
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, titre, date_debut, lieu FROM ac_evenements WHERE id=%s", (eid,))
    evt = cur.fetchone()
    if not evt:
        cur.close()
        return {"ok": False, "erreur": "Événement introuvable"}
    nom_bib = _nom_bib(conn.cursor())
    cur.execute("SELECT id, nom, email, usager_id FROM ac_inscriptions "
                "WHERE evenement_id=%s AND statut='inscrit' AND email<>'' "
                + ("" if force else "AND rappel_le IS NULL"), (eid,))
    inscrits = cur.fetchall()
    quand = str(evt["date_debut"])
    lieu = evt.get("lieu") or ""
    envoyes, erreurs = 0, 0
    cur2 = conn.cursor()
    for ins in inscrits:
        corps = (f"{_bonjour(ins.get('nom'), ins.get('usager_id'))}\n\n"
                 f"Nous vous rappelons votre inscription à « {evt['titre']} », "
                 f"le {quand}" + (f" à {lieu}" if lieu else "") + ".\n\n"
                 f"À bientôt,\n{nom_bib}")
        err = send_email(ins["email"], f"[{nom_bib}] Rappel : {evt['titre']}", corps)
        if err:
            erreurs += 1
        else:
            envoyes += 1
            cur2.execute("UPDATE ac_inscriptions SET rappel_le=%s WHERE id=%s", (date.today(), ins["id"]))
    conn.commit()
    cur.close(); cur2.close()
    return {"ok": True, "evenement_id": eid, "envoyes": envoyes, "erreurs": erreurs,
            "destinataires": len(inscrits)}


@router.post("/evenements/{eid}/rappels", summary="Envoyer les rappels d'un événement",
             description="Envoie un rappel par courriel aux personnes inscrites. Par défaut, "
                         "n'envoie qu'aux inscriptions pas encore relancées (force=true pour renvoyer).")
def rappels_evenement(eid: int, force: bool = Query(False),
                      conn=Depends(get_db), _=Depends(get_current_user)):
    res = envoyer_rappels_evenement(conn, eid, force=force)
    if not res.get("ok"):
        raise HTTPException(404, res.get("erreur", "Erreur"))
    return res


# ── Interopérabilité agenda : export iCal + import iCal/CSV ────────────────────

def _ics_esc(v) -> str:
    s = str(v or "")
    return s.replace("\\", "\\\\").replace("\n", "\\n").replace(",", "\\,").replace(";", "\\;")


def _ics_dt(dt) -> str:
    if isinstance(dt, str):
        try:
            dt = datetime.fromisoformat(dt)
        except Exception:
            return ""
    return dt.strftime("%Y%m%dT%H%M%S") if dt else ""


@router.get("/public/evenements.ics", summary="Agenda public au format iCalendar")
def export_ics(conn=Depends(get_db)):
    """Exporte les événements publiés au format iCal (.ics), abonnable par un
    agenda tiers (Outlook, Google Agenda, site de la Ville…)."""
    cur = conn.cursor()
    cur.execute("SELECT id,titre,description,date_debut,date_fin,lieu FROM ac_evenements "
                "WHERE statut='publie' AND publier_site=1 ORDER BY date_debut")
    rows = cur.fetchall()
    cur.close()
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Quadrifoglio//QuadriSIGB//FR", "CALSCALE:GREGORIAN"]
    now = datetime.now().strftime("%Y%m%dT%H%M%S")
    for rid, titre, desc, dd, df, lieu in rows:
        lines += ["BEGIN:VEVENT", f"UID:evt-{rid}@quadrisigb", f"DTSTAMP:{now}"]
        if dd: lines.append(f"DTSTART:{_ics_dt(dd)}")
        if df: lines.append(f"DTEND:{_ics_dt(df)}")
        lines.append(f"SUMMARY:{_ics_esc(titre)}")
        if desc: lines.append(f"DESCRIPTION:{_ics_esc(desc)}")
        if lieu: lines.append(f"LOCATION:{_ics_esc(lieu)}")
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    body = "\r\n".join(lines) + "\r\n"
    return Response(content=body, media_type="text/calendar",
                    headers={"Content-Disposition": "attachment; filename=agenda.ics"})


def _parse_import_dt(v: str):
    v = (v or "").strip()
    if not v:
        return None
    m = _re.match(r"^(\d{4})(\d{2})(\d{2})(?:T(\d{2})(\d{2})(\d{2}))?Z?$", v)
    if m:
        y, mo, d, hh, mi, ss = m.groups()
        return f"{y}-{mo}-{d} {hh or '00'}:{mi or '00'}:{ss or '00'}"
    try:
        return datetime.fromisoformat(v.replace("T", " ")).strftime("%Y-%m-%d %H:%M:%S")
    except Exception:
        return None


def _parse_ics(text: str) -> list:
    raw = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    unfolded = []
    for ln in raw:
        if ln[:1] in (" ", "\t") and unfolded:
            unfolded[-1] += ln[1:]
        else:
            unfolded.append(ln)
    evts, cur = [], None
    for ln in unfolded:
        if ln.strip() == "BEGIN:VEVENT":
            cur = {}
        elif ln.strip() == "END:VEVENT":
            if cur is not None:
                evts.append(cur); cur = None
        elif cur is not None and ":" in ln:
            key, val = ln.split(":", 1)
            key = key.split(";", 1)[0].upper()
            val = val.replace("\\n", "\n").replace("\\,", ",").replace("\\;", ";").replace("\\\\", "\\")
            cur[key] = val
    out = []
    for e in evts:
        out.append({"titre": e.get("SUMMARY", "").strip(),
                    "date_debut": _parse_import_dt(e.get("DTSTART", "")),
                    "date_fin": _parse_import_dt(e.get("DTEND", "")),
                    "lieu": e.get("LOCATION", "").strip(),
                    "description": e.get("DESCRIPTION", "").strip()})
    return out


def _parse_csv(text: str) -> list:
    rdr = _csv.DictReader(_io.StringIO(text))
    out = []
    for row in rdr:
        r = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items()}
        out.append({"titre": r.get("titre") or r.get("title") or "",
                    "date_debut": _parse_import_dt(r.get("date_debut") or r.get("debut") or r.get("date")),
                    "date_fin": _parse_import_dt(r.get("date_fin") or r.get("fin")),
                    "lieu": r.get("lieu") or r.get("location") or "",
                    "description": r.get("description") or "",
                    "categorie": (r.get("categorie") or "").lower()})
    return out


_CATS = {"animation", "formation", "atelier", "exposition", "spectacle", "rencontre", "autre"}


@router.post("/evenements/import", summary="Import d'événements (iCal .ics ou CSV)")
def import_evenements(fichier: UploadFile = File(...), conn=Depends(get_db), user=Depends(require_module_admin("action_culturelle"))):
    """Importe des événements depuis un fichier iCal (.ics) ou CSV. Créés en
    brouillon (à relire/publier). CSV : colonnes titre, date_debut, date_fin,
    lieu, description, categorie."""
    raw = fichier.file.read()
    try:
        text = raw.decode("utf-8-sig")
    except Exception:
        text = raw.decode("latin-1", "replace")
    if "BEGIN:VCALENDAR" in text or (fichier.filename or "").lower().endswith(".ics"):
        items = _parse_ics(text)
    else:
        items = _parse_csv(text)

    cur = conn.cursor()
    cur.execute("SELECT code FROM ac_referentiels WHERE famille='categorie'")
    categories = {r[0] for r in cur.fetchall()} or _CATS
    cree, ignores = 0, 0
    for it in items:
        if not it.get("titre") or not it.get("date_debut"):
            ignores += 1
            continue
        cat = it.get("categorie") if it.get("categorie") in categories else "animation"
        cur.execute("""INSERT INTO ac_evenements (titre,description,categorie,date_debut,date_fin,lieu,
                       statut,publier_site,created_by)
                       VALUES (%s,%s,%s,%s,%s,%s,'brouillon',0,%s)""",
                    (it["titre"][:300], it.get("description", ""), cat, it["date_debut"],
                     it.get("date_fin"), (it.get("lieu") or "")[:255], user.get("login", "")))
        cree += 1
    conn.commit(); cur.close()
    return {"importes": cree, "ignores": ignores, "total": len(items)}
