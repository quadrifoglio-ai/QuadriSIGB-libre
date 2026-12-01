"""
Module Support intégré (ex-Bibsupport) — tickets usager/agent, triage IA, commentaires.
"""
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from typing import Optional
from datetime import date, datetime
from db import get_db
from auth import get_current_user, require_admin_general
from services import guichet, perimetre, rate_limit
import os, json

router = APIRouter(prefix="/api/support", tags=["support"])

CATEGORIES = ["pret_retour", "inscription", "catalogue", "reservation", "informatique", "autre"]  # « suggestion » routée vers acquisitions (pont GRU→acq), plus un ticket
STATUT_SUIVANT = {"ouvert": "en_cours", "en_cours": "resolu", "resolu": "ferme"}

SYSTEM_PROMPT = """Tu es un assistant de support pour QuadriSIGB, un Système Intégré de Gestion de Bibliothèque destiné aux bibliothèques publiques françaises.

Modules QuadriSIGB :
- Catalogage (UNIMARC, Z39.50, autorités, exemplaires, paniers)
- Usagers (inscription, abonnements, famille, porte-monnaie)
- Circulation (prêt/retour, réservations, amendes, prolongations, transit intersite)
- Acquisitions (commandes, fournisseurs, réception, facturation)
- Périodiques (bulletinage, abonnements)
- Site public (OPAC, portail usager, agenda)
- Matériel (inventaire, réservation calendaire)

Ton rôle :
1. Diagnostiquer le problème en une phrase claire
2. Proposer une réponse concrète et bienveillante (max 3 étapes si nécessaire)
3. Évaluer l'urgence : "faible" (cosmétique), "normale" (fonctionnel mais contournable), "haute" (bloquant)

Réponds en JSON strict :
{"diagnostic": "...", "reponse": "...", "urgence": "faible|normale|haute"}"""


def _dict(row, cols):
    d = dict(zip(cols, row))
    for k, v in d.items():
        if isinstance(v, (date, datetime)):
            d[k] = v.isoformat()
    return d


def _is_ia_enabled(conn) -> bool:
    """Vérifie si le triage IA est activé dans les paramètres."""
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='support_ia_actif'")
    row = cur.fetchone()
    cur.close()
    return row and row[0] == "1"


def _triage_ia(titre: str, description: str) -> dict:
    """Appelle Claude Haiku pour trier le ticket."""
    api_key = os.getenv("ANTHROPIC_API_KEY", "")
    if not api_key:
        return {"diagnostic": "", "reponse": "", "urgence": "normale"}

    try:
        import httpx
        resp = httpx.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": "claude-haiku-4-5-20251001",
                "max_tokens": 300,
                "system": SYSTEM_PROMPT,
                "messages": [{"role": "user", "content": f"Titre: {titre}\nDescription: {description}"}],
            },
            timeout=15,
        )
        if resp.status_code == 200:
            text = resp.json()["content"][0]["text"]
            # Extraire le JSON de la réponse
            start = text.find("{")
            end = text.rfind("}") + 1
            if start >= 0 and end > start:
                return json.loads(text[start:end])
    except Exception:
        pass
    return {"diagnostic": "", "reponse": "", "urgence": "normale"}


# ── Schemas ──────────────────────────────────────────────────────────────────

class TicketIn(BaseModel):
    titre: str
    description: str = ""
    categorie: str = "autre"
    usager_id: Optional[int] = None
    nature: str = "demande"            # demande | anomalie
    gravite: Optional[str] = None      # code d'un niveau du guichet, pour une anomalie
    site_id: Optional[int] = None

class ActionIn(BaseModel):
    action: str
    texte: str = ""
    gravite: Optional[str] = None

class NiveauIn(BaseModel):
    libelle: str
    definition: str = ""
    accuse_heures: float
    correction_valeur: int
    correction_unite: str
    decompte: str

class ReglagesGuichetIn(BaseModel):
    plages: dict
    telephone: str = ""
    courriel: str = ""
    adresse_web: str = ""
    courriel_astreinte: str = ""
    alerte_minutes: int = 30

class CommentIn(BaseModel):
    texte: str


# ── Tickets ──────────────────────────────────────────────────────────────────

TICKET_COLS = ["id","usager_id","agent_login","titre","description","categorie","statut","reponse_ia","urgence_ia","created_at"]

# ── Guichet : plages, canaux et niveaux ─────────────────────────────────────

def _fiche_guichet(conn) -> dict:
    plages = guichet.lire_plages(conn)
    return {
        "plages": {str(k): v for k, v in plages.items()},
        "plages_en_clair": guichet.plages_en_clair(plages),
        "ouvert": guichet.ouvert_a(plages, datetime.now()),
        "telephone": guichet.reglage(conn, "guichet_telephone"),
        "courriel": guichet.reglage(conn, "guichet_courriel"),
        "adresse_web": guichet.reglage(conn, "guichet_adresse_web"),
        "niveaux": guichet.niveaux(conn),
    }

@router.get("/guichet")
def lire_guichet(conn=Depends(get_db), _=Depends(get_current_user)):
    """Ce que l'agent doit savoir avant d'appeler : horaires, canaux, niveaux de gravité."""
    return _fiche_guichet(conn)

@router.get("/guichet/reglages")
def lire_reglages_guichet(conn=Depends(get_db), _=Depends(require_admin_general)):
    fiche = _fiche_guichet(conn)
    fiche["courriel_astreinte"] = guichet.reglage(conn, "guichet_courriel_astreinte")
    fiche["alerte_minutes"] = int(guichet.reglage(conn, "guichet_alerte_minutes", "30") or 30)
    return fiche

@router.put("/guichet/reglages")
def ecrire_reglages_guichet(body: ReglagesGuichetIn, conn=Depends(get_db), _=Depends(require_admin_general)):
    try:
        plages = guichet.valider_plages(body.plages)
    except (ValueError, TypeError) as e:
        raise HTTPException(400, str(e))
    if body.alerte_minutes < 0:
        raise HTTPException(400, "Le préavis de l'alerte ne peut pas être négatif.")
    cur = conn.cursor()
    for cle, valeur in (("guichet_plages", json.dumps(plages)), ("guichet_telephone", body.telephone.strip()),
                        ("guichet_courriel", body.courriel.strip()), ("guichet_adresse_web", body.adresse_web.strip()),
                        ("guichet_courriel_astreinte", body.courriel_astreinte.strip()),
                        ("guichet_alerte_minutes", str(body.alerte_minutes))):
        cur.execute("INSERT INTO parametres_globaux (cle, valeur) VALUES (%s,%s) "
                    "ON DUPLICATE KEY UPDATE valeur=VALUES(valeur)", (cle, valeur))
    conn.commit(); cur.close()
    return _fiche_guichet(conn)

@router.put("/guichet/niveaux/{code}")
def ecrire_niveau(code: str, body: NiveauIn, conn=Depends(get_db), _=Depends(require_admin_general)):
    if body.correction_unite not in ("heures", "jours_ouvrables"):
        raise HTTPException(400, "L'unité de correction doit être heures ou jours_ouvrables.")
    if body.decompte not in ("continu", "plage"):
        raise HTTPException(400, "Le décompte doit être continu ou plage.")
    if body.accuse_heures <= 0 or body.correction_valeur <= 0 or not body.libelle.strip():
        raise HTTPException(400, "Le libellé et des délais positifs sont obligatoires.")
    cur = conn.cursor()
    cur.execute("UPDATE guichet_niveaux SET libelle=%s, definition=%s, accuse_heures=%s, correction_valeur=%s, "
                "correction_unite=%s, decompte=%s WHERE code=%s",
                (body.libelle.strip(), body.definition, body.accuse_heures, body.correction_valeur,
                 body.correction_unite, body.decompte, code))
    trouve = cur.rowcount
    cur.execute("SELECT 1 FROM guichet_niveaux WHERE code=%s", (code,))
    existe = cur.fetchone()
    conn.commit(); cur.close()
    if not existe and not trouve:
        raise HTTPException(404, "Niveau introuvable")
    return guichet.niveau(conn, code)

@router.get("/suivi/export.csv")
def exporter_suivi(debut: str = Query(...), fin: str = Query(...), conn=Depends(get_db), _=Depends(require_admin_general)):
    """Tableau des anomalies déclarées sur la période, avec chaque horodatage et chaque délai."""
    from services import rapport_suivi
    from fastapi.responses import Response
    return Response(rapport_suivi.anomalies_csv(conn, debut, fin), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="anomalies_{debut}_{fin}.csv"'})


CLAUSE_SITE_TICKET = "COALESCE(t.site_id, u.site_id)"


@router.get("")
def list_tickets(statut: str = Query(""), categorie: str = Query(""), nature: str = Query(""), limit: int = Query(100),
                 conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    where, vals = ["1=1"], []
    if statut:
        where.append("t.statut=%s"); vals.append(statut)
    if categorie:
        where.append("t.categorie=%s"); vals.append(categorie)
    if nature:
        where.append("t.nature=%s"); vals.append(nature)
    # Un ticket nomme parfois un lecteur : un agent limité ne lit que ceux de ses bibliothèques.
    condition, parametres = perimetre.clause(perimetre.sites_du_compte(conn, user), CLAUSE_SITE_TICKET)
    if condition:
        where.append(condition); vals.extend(parametres)
    cur.execute(f"""
        SELECT t.*, COALESCE(CONCAT(u.prenom, ' ', u.nom), '') AS usager_nom,
               (SELECT COUNT(*) FROM support_commentaires WHERE ticket_id=t.id) AS nb_commentaires
        FROM support_tickets t LEFT JOIN usagers u ON u.id = t.usager_id
        WHERE {' AND '.join(where)}
        ORDER BY t.nature='anomalie' AND t.resolu_le IS NULL DESC, t.echeance_correction IS NULL,
                 t.echeance_correction, FIELD(t.urgence_ia, 'haute','normale','faible'), t.created_at DESC
        LIMIT %s
    """, vals + [limit])
    rows = [_ticket_json(r) for r in cur.fetchall()]
    cur.close()
    return rows


def _ticket_json(t: dict) -> dict:
    t = dict(t)
    delais = guichet.etat_des_delais(t)
    if delais:
        for bloc in delais.values():
            for k, v in bloc.items():
                if isinstance(v, datetime):
                    bloc[k] = v.isoformat()
    t["delais"] = delais
    for k, v in t.items():
        if isinstance(v, (date, datetime)):
            t[k] = v.isoformat()
    return t

@router.post("", status_code=201)
def create_ticket(body: TicketIn, conn=Depends(get_db), user=Depends(get_current_user)):
    if body.categorie not in CATEGORIES:
        raise HTTPException(400, f"Catégorie invalide. Valeurs : {CATEGORIES}")
    if not body.titre.strip():
        raise HTTPException(400, "Le titre est obligatoire.")
    if body.nature not in ("demande", guichet.NATURE_ANOMALIE):
        raise HTTPException(400, "La nature doit être demande ou anomalie.")
    site_id = perimetre.site_pour_creation(conn, user, body.site_id)
    if body.nature == guichet.NATURE_ANOMALIE:
        return _declarer_anomalie(body, site_id, conn, user)

    # Triage IA (désactivable dans Administration → Paramètres)
    ia = _triage_ia(body.titre, body.description) if _is_ia_enabled(conn) else {"diagnostic": "", "reponse": "", "urgence": "normale"}

    cur = conn.cursor()
    cur.execute("""
        INSERT INTO support_tickets (usager_id, agent_login, titre, description, categorie, reponse_ia, urgence_ia, site_id)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
    """, (body.usager_id, user.get("login", ""), body.titre, body.description, body.categorie,
          ia.get("reponse", ""), ia.get("urgence", "normale"), site_id))
    tid = cur.lastrowid

    # Ajouter le diagnostic IA comme premier commentaire si disponible
    if ia.get("diagnostic"):
        cur.execute("INSERT INTO support_commentaires (ticket_id, auteur, texte, source) VALUES (%s,'IA QuadriSIGB',%s,'ia')",
                    (tid, f"**Diagnostic :** {ia['diagnostic']}\n\n{ia.get('reponse', '')}"))

    conn.commit(); cur.close()
    return {"id": tid, "urgence_ia": ia.get("urgence", "normale"), "reponse_ia": ia.get("reponse", "")}

def _declarer_anomalie(body: TicketIn, site_id, conn, user) -> dict:
    """Horodate la déclaration, fixe les deux échéances, prévient le guichet et le déclarant."""
    if not guichet.niveau(conn, body.gravite or ""):
        raise HTTPException(400, "Choisissez le niveau de gravité de l'anomalie.")
    cur = conn.cursor()
    cur.execute("SELECT NOW()")
    declare_le = cur.fetchone()[0]
    accuse, correction = guichet.echeances_du_ticket(conn, body.gravite, declare_le)
    cur.execute("""
        INSERT INTO support_tickets (agent_login, titre, description, categorie, nature, gravite, gravite_initiale,
                                     site_id, created_at, echeance_accuse, echeance_correction, echeance_initiale)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
    """, (user.get("login", ""), body.titre.strip(), body.description, body.categorie, guichet.NATURE_ANOMALIE,
          body.gravite, body.gravite, site_id, declare_le, accuse, correction, correction))
    tid = cur.lastrowid
    conn.commit(); cur.close()
    n = guichet.niveau(conn, body.gravite)
    corps = (f"Anomalie {n['libelle'].lower()} déclarée le {declare_le:%d/%m/%Y à %H:%M} par {user.get('login', '')}.\n\n"
             f"{body.titre.strip()}\n{body.description}\n\n"
             f"Accusé de réception attendu avant le {accuse:%d/%m/%Y à %H:%M}.\n"
             f"Correction attendue avant le {correction:%d/%m/%Y à %H:%M}.")
    echecs = guichet.envoyer([guichet.reglage(conn, "guichet_courriel"), guichet.courriel_de_l_agent(conn, user.get("login", ""))],
                             f"Ticket {tid} : anomalie {n['libelle'].lower()}", corps)
    return {"id": tid, "declare_le": declare_le.isoformat(), "echeance_accuse": accuse.isoformat(),
            "echeance_correction": correction.isoformat(), "avis_non_envoyes": echecs}


@router.get("/{tid}")
def get_ticket(tid: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT t.*, COALESCE(CONCAT(u.prenom, ' ', u.nom), '') AS usager_nom
        FROM support_tickets t LEFT JOIN usagers u ON u.id = t.usager_id
        WHERE t.id=%s
    """, (tid,))
    row = cur.fetchone()
    if not row:
        cur.close(); raise HTTPException(404, "Ticket introuvable")
    ticket = _ticket_json(row)

    # Commentaires
    cur2 = conn.cursor()
    cur2.execute("SELECT id, auteur, texte, source, created_at FROM support_commentaires WHERE ticket_id=%s ORDER BY created_at, id", (tid,))
    ticket["commentaires"] = [_dict(r, ["id","auteur","texte","source","created_at"]) for r in cur2.fetchall()]
    cur2.close(); cur.close()
    return ticket


def _commenter(cur, tid: int, auteur: str, texte: str) -> None:
    cur.execute("INSERT INTO support_commentaires (ticket_id, auteur, texte, source) VALUES (%s,%s,%s,'agent')",
                (tid, auteur, texte))


@router.post("/{tid}/action")
def agir_sur_anomalie(tid: int, body: ActionIn, conn=Depends(get_db), user=Depends(require_admin_general)):
    """Fait avancer une anomalie : chaque geste s'horodate, et le déclarant reçoit un avis.

    Actions : accuser, prendre_en_charge, suspendre, reprendre, contourner, requalifier, resoudre, clore, rouvrir.
    """
    if user.get("role") == "demo":
        raise HTTPException(403, "Compte de démonstration : lecture seule.")
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM support_tickets WHERE id=%s", (tid,))
    t = cur.fetchone()
    if not t:
        cur.close(); raise HTTPException(404, "Ticket introuvable")
    if t["nature"] != guichet.NATURE_ANOMALIE:
        cur.close(); raise HTTPException(400, "Cette action concerne une anomalie déclarée au guichet.")
    cur.execute("SELECT NOW() AS n")
    maintenant = cur.fetchone()["n"]
    auteur = user.get("login", "")
    action, texte = body.action, body.texte.strip()
    changes, journal = {}, ""
    if action == "accuser":
        if t["accuse_le"]:
            cur.close(); raise HTTPException(409, "L'accusé de réception figure déjà au ticket.")
        changes, journal = {"accuse_le": maintenant}, "Accusé de réception."
    elif action == "prendre_en_charge":
        changes = {"pris_en_charge_le": t["pris_en_charge_le"] or maintenant, "accuse_le": t["accuse_le"] or maintenant, "statut": "en_cours"}
        journal = "Prise en charge."
    elif action == "suspendre":
        if not texte:
            cur.close(); raise HTTPException(400, "Motivez la suspension : elle repousse l'échéance.")
        if t["suspendu_depuis"]:
            cur.close(); raise HTTPException(409, "Le ticket est déjà suspendu.")
        changes, journal = {"suspendu_depuis": maintenant}, f"Suspension du décompte : {texte}"
    elif action == "reprendre":
        if not t["suspendu_depuis"]:
            cur.close(); raise HTTPException(409, "Le ticket n'est pas suspendu.")
        ecart = maintenant - t["suspendu_depuis"]
        changes = {"suspendu_depuis": None, "suspension_minutes": t["suspension_minutes"] + int(ecart.total_seconds() // 60),
                   "echeance_correction": t["echeance_correction"] + ecart, "echeance_initiale": t["echeance_initiale"] + ecart}
        journal = "Reprise du décompte."
    elif action == "contourner":
        if not texte:
            cur.close(); raise HTTPException(400, "Décrivez la procédure de contournement.")
        mineur = guichet.niveaux(conn)[-1]
        _, nouvelle = guichet.echeances_du_ticket(conn, mineur["code"], t["created_at"])
        changes = {"contournement_le": maintenant, "gravite": mineur["code"], "echeance_correction": nouvelle}
        journal = f"Contournement livré, anomalie requalifiée « {mineur['libelle'].lower()} » : {texte}"
    elif action == "requalifier":
        n = guichet.niveau(conn, body.gravite or "")
        if not n or not texte:
            cur.close(); raise HTTPException(400, "Indiquez le nouveau niveau et le motif de la requalification.")
        accuse, correction = guichet.echeances_du_ticket(conn, n["code"], t["created_at"])
        changes = {"gravite": n["code"], "echeance_accuse": accuse, "echeance_correction": correction, "echeance_initiale": correction}
        journal = f"Requalifiée « {n['libelle'].lower()} » : {texte}"
    elif action == "resoudre":
        if not texte:
            cur.close(); raise HTTPException(400, "Décrivez la correction livrée.")
        if t["suspendu_depuis"]:
            cur.close(); raise HTTPException(409, "Reprenez d'abord le décompte.")
        changes = {"resolu_le": maintenant, "statut": "resolu", "accuse_le": t["accuse_le"] or maintenant}
        journal = f"Correction livrée : {texte}"
    elif action == "clore":
        if not t["resolu_le"]:
            cur.close(); raise HTTPException(409, "Livrez la correction avant de clore le ticket.")
        changes, journal = {"clos_le": maintenant, "statut": "ferme"}, "Ticket clos."
    elif action == "rouvrir":
        if not texte:
            cur.close(); raise HTTPException(400, "Motivez la réouverture.")
        changes = {"resolu_le": None, "clos_le": None, "statut": "en_cours", "alerte_le": None}
        journal = f"Réouverture : {texte}"
    else:
        cur.close(); raise HTTPException(400, "Action inconnue.")

    colonnes = ", ".join(f"`{c}`=%s" for c in changes)
    cur.execute(f"UPDATE support_tickets SET {colonnes} WHERE id=%s", list(changes.values()) + [tid])
    _commenter(cur, tid, auteur, journal)
    conn.commit(); cur.close()
    echecs = guichet.envoyer([guichet.courriel_de_l_agent(conn, t["agent_login"] or "")],
                             f"Ticket {tid} : {t['titre']}", journal)
    fiche = get_ticket(tid, conn, user)
    fiche["avis_non_envoyes"] = echecs
    return fiche


@router.patch("/{tid}/statut")
def advance_statut(tid: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("SELECT statut, nature FROM support_tickets WHERE id=%s", (tid,))
    row = cur.fetchone()
    if not row:
        cur.close(); raise HTTPException(404)
    if row[1] == guichet.NATURE_ANOMALIE:
        cur.close(); raise HTTPException(409, "Une anomalie suit le circuit du guichet : elle ne change pas de statut ici.")
    next_s = STATUT_SUIVANT.get(row[0])
    if not next_s:
        cur.close(); raise HTTPException(400, "Ticket déjà fermé")
    cur.execute("UPDATE support_tickets SET statut=%s WHERE id=%s", (next_s, tid))
    conn.commit(); cur.close()
    return {"statut": next_s}

@router.post("/{tid}/commentaires")
def add_comment(tid: int, body: CommentIn, conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor()
    auteur = f"{user.get('prenom', '')} {user.get('nom', '')}".strip() or user.get("login", "")
    cur.execute("INSERT INTO support_commentaires (ticket_id, auteur, texte, source) VALUES (%s,%s,%s,'agent')",
                (tid, auteur, body.texte))
    conn.commit(); cur.close()
    return {"ok": True}

@router.delete("/{tid}")
def delete_ticket(tid: int, conn=Depends(get_db), _=Depends(require_admin_general)):
    cur = conn.cursor()
    cur.execute("SELECT nature FROM support_tickets WHERE id=%s", (tid,))
    ligne = cur.fetchone()
    if ligne and ligne[0] == guichet.NATURE_ANOMALIE:
        cur.close()
        raise HTTPException(409, "Une anomalie déclarée reste au suivi : le rapport en rend compte.")
    cur.execute("DELETE FROM support_tickets WHERE id=%s", (tid,))
    conn.commit(); cur.close()
    return {"ok": True}

# ── Endpoint public (sans auth) ───────────────────────────────────────────────

class TicketPublicIn(BaseModel):
    titre: str
    description: str = ""
    categorie: str = "autre"
    nom: str = ""
    email: str = ""

@router.post("/public", status_code=201)
def create_ticket_public(body: TicketPublicIn, conn=Depends(get_db),
                         _rl=Depends(rate_limit.limiter("support_public", max_calls=10, window_s=600))):
    """Crée un ticket depuis le portail public (sans authentification).

    Aucun courriel ne part d'ici : l'adresse saisie n'est liée à personne, et un accusé ferait
    porter à un tiers un message déclenché par un inconnu. L'agent la retrouve sur le dépôt."""
    # Pont GRU → acquisitions : une suggestion d'achat n'est pas un ticket, elle entre dans le circuit d'acquisition.
    if body.categorie == "suggestion":
        cur = conn.cursor()
        cur.execute("""INSERT INTO acq_suggestions (titre, notes, contact_nom, contact_email, statut)
                       VALUES (%s,%s,%s,%s,'proposee')""",
                    (body.titre[:500], body.description, (body.nom or "")[:255], (body.email or "")[:255]))
        sid = cur.lastrowid
        conn.commit(); cur.close()
        return {"ok": True, "suggestion_id": sid, "type": "suggestion_achat"}

    if body.categorie not in CATEGORIES:
        body.categorie = "autre"

    # Triage IA si activé
    ia = {"diagnostic": "", "reponse": "", "urgence": "normale"}
    if _is_ia_enabled(conn):
        ia = _triage_ia(body.titre, body.description)

    cur = conn.cursor()
    desc = body.description
    if body.nom or body.email:
        desc = f"[Contact : {body.nom} — {body.email}]\n\n{body.description}"

    cur.execute("""
        INSERT INTO support_tickets (titre, description, categorie, agent_login, reponse_ia, urgence_ia)
        VALUES (%s,%s,%s,%s,%s,%s)
    """, (body.titre, desc, body.categorie, f"public:{body.email or body.nom or 'anonyme'}",
          ia.get("reponse", ""), ia.get("urgence", "normale")))
    tid = cur.lastrowid

    if ia.get("diagnostic"):
        cur.execute("INSERT INTO support_commentaires (ticket_id, auteur, texte, source) VALUES (%s,'IA QuadriSIGB',%s,'ia')",
                    (tid, f"**Diagnostic :** {ia['diagnostic']}\n\n{ia.get('reponse', '')}"))

    conn.commit(); cur.close()
    return {"id": tid, "message": "Votre demande a bien été enregistrée. Merci !"}


@router.get("/stats/overview")
def stats_support(conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("SELECT statut, COUNT(*) FROM support_tickets GROUP BY statut")
    par_statut = {r[0]: r[1] for r in cur.fetchall()}
    cur.execute("SELECT urgence_ia, COUNT(*) FROM support_tickets WHERE statut IN ('ouvert','en_cours') GROUP BY urgence_ia")
    par_urgence = {r[0]: r[1] for r in cur.fetchall()}
    cur.close()
    return {"par_statut": par_statut, "par_urgence": par_urgence}
