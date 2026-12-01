"""Compte du lecteur sur le portail : prolongation groupée, historique, export, alertes, préférences, notifications."""
import hashlib
import json
from datetime import date, timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel

from auth import require_module_admin
from db import get_db
from routers.opac import get_current_patron
from services import rate_limit as rl
from services.heure_locale import maintenant
from services.prolongation import prolonger

router = APIRouter(prefix="/api/public", tags=["public"])
admin_router = APIRouter(prefix="/api/admin/portail", tags=["portail-administration"])

CANAUX = ("email", "sms", "push")
_envoi_rl = Depends(rl.limiter("compte_envoi_prets", max_calls=5, window_s=600))


def _reglage(conn, cle, defaut=""):
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle=%s", (cle,))
    ligne = cur.fetchone()
    cur.close()
    return ligne[0] if ligne and ligne[0] is not None else defaut


def _membres(conn, usager_id) -> list:
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, nom, prenom FROM usagers WHERE compte_maitre_id=%s AND actif=1", (usager_id,))
    lignes = cur.fetchall()
    cur.close()
    return lignes


def _prets_en_cours(conn, usagers: list) -> list:
    marques = ",".join(["%s"] * len(usagers))
    cur = conn.cursor(dictionary=True)
    cur.execute(f"""SELECT p.id, p.usager_id, p.date_pret, p.date_retour_prevue, e.cote, s.nom AS site_nom,
                           COALESCE((SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id
                                     WHERE z.notice_id=e.notice_id AND z.code='200' AND sz.code='a' LIMIT 1),
                                    '[sans titre]') AS titre,
                           CONCAT_WS(' ', u.prenom, u.nom) AS emprunteur
                    FROM prets p JOIN exemplaires e ON e.id=p.exemplaire_id
                    JOIN usagers u ON u.id=p.usager_id LEFT JOIN sites s ON s.id=e.site_id
                    WHERE p.usager_id IN ({marques}) AND p.statut='en_cours'
                    ORDER BY p.date_retour_prevue""", usagers)
    lignes = cur.fetchall()
    cur.close()
    return lignes


class ProlongationGroupeeIn(BaseModel):
    pret_ids: Optional[List[int]] = None
    famille: bool = True


@router.post("/mon-compte/prets/prolonger-groupe", summary="Prolonger en une fois ses prêts et ceux de sa famille",
             description="Chaque prêt suit les règles fixées par les bibliothécaires ; la réponse dit, ligne par ligne, "
                         "ce qui a réussi et le motif de chaque refus.")
def prolonger_groupe(body: ProlongationGroupeeIn, patron=Depends(get_current_patron), conn=Depends(get_db)):
    moi = int(patron["sub"])
    autorises = [moi] + ([m["id"] for m in _membres(conn, moi)] if body.famille else [])
    prets = _prets_en_cours(conn, autorises)
    if body.pret_ids is not None:
        voulus = set(body.pret_ids)
        # Un prêt d'un autre foyer est simplement ignoré : la réponse ne révèle rien de lui.
        prets = [p for p in prets if p["id"] in voulus]
    resultats = []
    for pret in prets:
        issue = prolonger(conn, pret["id"])
        resultats.append({"pret_id": pret["id"], "titre": pret["titre"], "emprunteur": pret["emprunteur"],
                          "ok": issue["ok"], "motif": issue.get("motif"), "nouvelle_date": issue.get("nouvelle_date")})
    return {"resultats": resultats, "prolonges": sum(1 for r in resultats if r["ok"]),
            "refuses": sum(1 for r in resultats if not r["ok"])}


@router.get("/mon-compte/historique", summary="Historique de mes prêts rendus")
def historique(page: int = 1, limit: int = Query(20, ge=1, le=100), patron=Depends(get_current_patron), conn=Depends(get_db)):
    if _reglage(conn, "historique_prets_actif", "1") == "0":
        raise HTTPException(403, "L'historique des prêts n'est pas proposé par la bibliothèque.")
    moi = int(patron["sub"])
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT COUNT(*) AS n FROM prets WHERE usager_id=%s AND statut='rendu'", (moi,))
    total = cur.fetchone()["n"]
    cur.execute("""SELECT p.id, p.date_pret, p.date_retour_effective, e.notice_id, s.nom AS site_nom,
                          COALESCE((SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id
                                    WHERE z.notice_id=e.notice_id AND z.code='200' AND sz.code='a' LIMIT 1),
                                   '[sans titre]') AS titre
                   FROM prets p JOIN exemplaires e ON e.id=p.exemplaire_id LEFT JOIN sites s ON s.id=e.site_id
                   WHERE p.usager_id=%s AND p.statut='rendu'
                   ORDER BY p.date_retour_effective DESC, p.id DESC LIMIT %s OFFSET %s""",
                (moi, limit, (max(1, page) - 1) * limit))
    lignes = cur.fetchall()
    cur.execute("SELECT opt_suggestions FROM usagers WHERE id=%s", (moi,))
    consentement = (cur.fetchone() or {}).get("opt_suggestions")
    cur.close()
    for ligne in lignes:
        ligne["date_pret"] = str(ligne["date_pret"]) if ligne["date_pret"] else None
        ligne["date_retour_effective"] = str(ligne["date_retour_effective"]) if ligne["date_retour_effective"] else None
    return {"prets": lignes, "total": total, "conservation_longue": bool(consentement),
            "retention_mois": _reglage(conn, "retention_prets_mois", "2")}


def _pdf_des_prets(conn, usagers: list) -> bytes:
    from fpdf import FPDF

    def lisible(texte) -> str:
        # La police d'un PDF standard s'arrête au latin : le reste ne doit pas faire échouer l'export.
        propre = str(texte or "").replace("œ", "oe").replace("Œ", "Oe").replace("’", "'").replace("…", "...")
        return propre.encode("latin-1", "replace").decode("latin-1")

    nom = _reglage(conn, "nom_bibliotheque", "La bibliothèque")
    prets = _prets_en_cours(conn, usagers)
    pdf = FPDF()
    pdf.add_page()
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.set_font("Helvetica", "B", 14)
    pdf.cell(0, 9, lisible(nom), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, lisible(f"Prêts en cours au {date.today().strftime('%d/%m/%Y')} : {len(prets)}"),
             new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    largeur = pdf.w - pdf.l_margin - pdf.r_margin
    for pret in prets:
        retour = pret["date_retour_prevue"]
        pdf.set_font("Helvetica", "B", 10)
        pdf.multi_cell(largeur, 5, lisible(pret["titre"]), new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 9)
        detail = [f"Retour le {retour.strftime('%d/%m/%Y')}" if retour else "", pret["site_nom"], pret["cote"]]
        if len(usagers) > 1:
            detail.append(pret["emprunteur"])
        pdf.multi_cell(largeur, 5, lisible(" - ".join(d for d in detail if d)), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2)
    return bytes(pdf.output())


def _foyer(conn, moi, famille) -> list:
    return [moi] + ([m["id"] for m in _membres(conn, moi)] if famille else [])


@router.get("/mon-compte/prets.pdf", summary="Liste de mes prêts en PDF")
def prets_pdf(famille: bool = True, patron=Depends(get_current_patron), conn=Depends(get_db)):
    contenu = _pdf_des_prets(conn, _foyer(conn, int(patron["sub"]), famille))
    return Response(contenu, media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="mes_prets.pdf"'})


@router.post("/mon-compte/prets/envoyer", summary="Recevoir la liste de mes prêts par courriel")
def prets_par_courriel(famille: bool = True, patron=Depends(get_current_patron), conn=Depends(get_db), _rl=_envoi_rl):
    from services.notification_service import send_email
    moi = int(patron["sub"])
    cur = conn.cursor()
    cur.execute("SELECT email FROM usagers WHERE id=%s", (moi,))
    ligne = cur.fetchone()
    cur.close()
    # L'adresse est celle du compte : la route ne peut pas servir à écrire à un tiers.
    if not ligne or not ligne[0]:
        raise HTTPException(400, "Aucune adresse de courriel n'est enregistrée sur votre compte.")
    erreur = send_email(ligne[0], "La liste de vos prêts", "Bonjour,\n\nVous trouverez en pièce jointe la liste de vos prêts en cours.",
                        attachments=[("mes_prets.pdf", _pdf_des_prets(conn, _foyer(conn, moi, famille)), "application/pdf")])
    if erreur:
        raise HTTPException(503, "L'envoi par courriel n'est pas disponible pour le moment.")
    return {"ok": True}


@router.get("/mon-compte/alertes-accueil", summary="Alertes affichées dès l'accueil du portail")
def alertes_accueil(patron=Depends(get_current_patron), conn=Depends(get_db)):
    moi = int(patron["sub"])
    try:
        jours = int(_reglage(conn, "alertes_echeance_jours", "7"))
    except ValueError:
        jours = 7
    aujourdhui = maintenant(conn).date()
    alertes = []
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT date_expiration FROM usagers WHERE id=%s", (moi,))
    fin = (cur.fetchone() or {}).get("date_expiration")
    if fin and fin < aujourdhui:
        alertes.append({"type": "adhesion", "gravite": "haute", "lien": "/mon-compte",
                        "texte": f"Votre adhésion a pris fin le {fin.strftime('%d/%m/%Y')} : pensez à la renouveler."})
    elif fin and fin <= aujourdhui + timedelta(days=30):
        alertes.append({"type": "adhesion", "gravite": "moyenne", "lien": "/mon-compte",
                        "texte": f"Votre adhésion prend fin le {fin.strftime('%d/%m/%Y')}."})
    cur.execute("SELECT COUNT(*) AS n, MIN(date_expiration) AS limite FROM reservations WHERE usager_id=%s AND statut='disponible'", (moi,))
    resas = cur.fetchone()
    if resas["n"]:
        fin_retrait = f" à retirer avant le {resas['limite'].strftime('%d/%m/%Y')}" if resas["limite"] else ""
        pluriel = "s" if resas["n"] > 1 else ""
        alertes.append({"type": "reservation", "gravite": "moyenne", "lien": "/mon-compte",
                        "texte": f"{resas['n']} réservation{pluriel} disponible{pluriel}{fin_retrait}."})
    cur.execute("""SELECT SUM(date_retour_prevue < %s) AS retards,
                          SUM(date_retour_prevue >= %s AND date_retour_prevue <= %s) AS proches,
                          MIN(CASE WHEN date_retour_prevue >= %s THEN date_retour_prevue END) AS prochaine
                   FROM prets WHERE usager_id=%s AND statut='en_cours'""",
                (aujourdhui, aujourdhui, aujourdhui + timedelta(days=jours), aujourdhui, moi))
    prets = cur.fetchone()
    cur.close()
    if int(prets["retards"] or 0):
        n = int(prets["retards"])
        alertes.append({"type": "retard", "gravite": "haute", "lien": "/mon-compte",
                        "texte": f"{n} prêt{'s' if n > 1 else ''} en retard."})
    if int(prets["proches"] or 0):
        n = int(prets["proches"])
        alertes.append({"type": "echeance", "gravite": "moyenne", "lien": "/mon-compte",
                        "texte": f"{n} prêt{'s' if n > 1 else ''} à rendre d'ici le "
                                 f"{(aujourdhui + timedelta(days=jours)).strftime('%d/%m/%Y')} ; prochain retour le "
                                 f"{prets['prochaine'].strftime('%d/%m/%Y')}."})
    return alertes


@router.get("/mon-compte/listes/signalement", summary="Listes du lecteur où figurent des notices de résultats")
def signalement_listes(ids: str = Query("", max_length=2000), patron=Depends(get_current_patron), conn=Depends(get_db)):
    notices = [int(i) for i in ids.split(",") if i.strip().isdigit()][:100]
    if not notices:
        return {}
    marques = ",".join(["%s"] * len(notices))
    cur = conn.cursor(dictionary=True)
    cur.execute(f"""SELECT li.notice_id, l.nom FROM usager_liste_items li JOIN usager_listes l ON l.id=li.liste_id
                    WHERE l.usager_id=%s AND li.notice_id IN ({marques})""", (int(patron["sub"]), *notices))
    sortie = {}
    for ligne in cur.fetchall():
        sortie.setdefault(str(ligne["notice_id"]), []).append(ligne["nom"])
    cur.close()
    return sortie


# ── Centres d'intérêt et lettre d'information ────────────────────────────────

@router.get("/centres-interet")
def centres_interet(conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, libelle FROM portail_centres_interet WHERE actif=1 ORDER BY ordre, libelle")
    lignes = cur.fetchall()
    cur.close()
    return lignes


class PreferencesIn(BaseModel):
    centres: Optional[List[int]] = None
    modules: Optional[List[str]] = None
    lettre_information: Optional[bool] = None


@router.get("/mon-compte/preferences", summary="Centres d'intérêt, modules affichés et lettre d'information")
def lire_preferences(patron=Depends(get_current_patron), conn=Depends(get_db)):
    moi = int(patron["sub"])
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT centre_id FROM usager_centres_interet WHERE usager_id=%s", (moi,))
    centres = [r["centre_id"] for r in cur.fetchall()]
    cur.execute("SELECT modules, lettre_information FROM usager_preferences_portail WHERE usager_id=%s", (moi,))
    ligne = cur.fetchone() or {}
    cur.close()
    return {"centres": centres, "modules": json.loads(ligne["modules"]) if ligne.get("modules") else None,
            "lettre_information": bool(ligne.get("lettre_information"))}


@router.put("/mon-compte/preferences")
def ecrire_preferences(body: PreferencesIn, patron=Depends(get_current_patron), conn=Depends(get_db)):
    moi = int(patron["sub"])
    cur = conn.cursor()
    if body.centres is not None:
        cur.execute("DELETE FROM usager_centres_interet WHERE usager_id=%s", (moi,))
        if body.centres:
            marques = ",".join(["%s"] * len(body.centres))
            cur.execute(f"SELECT id FROM portail_centres_interet WHERE actif=1 AND id IN ({marques})", body.centres)
            for (centre,) in cur.fetchall():
                cur.execute("INSERT INTO usager_centres_interet (usager_id, centre_id) VALUES (%s,%s)", (moi, centre))
    cur.execute("INSERT IGNORE INTO usager_preferences_portail (usager_id) VALUES (%s)", (moi,))
    if body.modules is not None:
        cur.execute("SELECT code FROM pwa_modules WHERE actif=1")
        connus = {r[0] for r in cur.fetchall()}
        cur.execute("UPDATE usager_preferences_portail SET modules=%s WHERE usager_id=%s",
                    (json.dumps([m for m in body.modules if m in connus]), moi))
    if body.lettre_information is not None:
        cur.execute("UPDATE usager_preferences_portail SET lettre_information=%s WHERE usager_id=%s",
                    (int(body.lettre_information), moi))
        # Le mailing et le lien de désinscription lisent ce même accord.
        cur.execute("UPDATE usagers SET accept_newsletter=%s WHERE id=%s", (int(body.lettre_information), moi))
    conn.commit()
    cur.close()
    return {"ok": True}


@router.get("/mon-compte/pour-moi", summary="Contenus choisis selon les centres d'intérêt du lecteur")
def pour_moi(patron=Depends(get_current_patron), conn=Depends(get_db)):
    import search_sync
    moi = int(patron["sub"])
    instant = maintenant(conn)
    cur = conn.cursor(dictionary=True)
    cur.execute("""SELECT c.id, c.libelle, c.requete FROM usager_centres_interet u
                   JOIN portail_centres_interet c ON c.id=u.centre_id WHERE u.usager_id=%s AND c.actif=1""", (moi,))
    centres = cur.fetchall()
    sections = []
    for centre in centres:
        cur.execute("""SELECT titre, slug FROM portail_articles WHERE centre_interet_id=%s AND statut='publie'
                       AND (date_publication IS NULL OR date_publication <= %s)
                       AND (date_fin IS NULL OR date_fin >= %s) ORDER BY date_publication DESC LIMIT 3""",
                    (centre["id"], instant, instant))
        articles = cur.fetchall()
        documents = []
        requete = centre["requete"] or centre["libelle"]
        try:
            for hit in search_sync.get_index().search(requete, {
                    "filter": 'statut = "valide"', "limit": 4,
                    "attributesToRetrieve": ["id", "titre", "auteur", "isbn"]}).get("hits", []):
                documents.append({"id": hit["id"], "titre": hit.get("titre"), "auteur": hit.get("auteur")})
        except Exception:
            pass
        sections.append({"centre": centre["libelle"], "articles": articles, "documents": documents})
    cur.close()
    return sections


class LettreIn(BaseModel):
    sujet: str
    contenu: str
    centre_interet_id: Optional[int] = None


def _destinataires(conn, centre) -> list:
    cur = conn.cursor(dictionary=True)
    jointure = "JOIN usager_centres_interet c ON c.usager_id=u.id AND c.centre_id=%s" if centre else ""
    cur.execute(f"""SELECT DISTINCT u.email FROM usagers u
                    JOIN usager_preferences_portail p ON p.usager_id=u.id AND p.lettre_information=1 {jointure}
                    WHERE u.actif=1 AND u.accept_mail=1 AND u.accept_newsletter=1 AND u.email IS NOT NULL AND u.email<>''""",
                (centre,) if centre else ())
    adresses = [r["email"] for r in cur.fetchall()]
    cur.close()
    return adresses


@admin_router.get("/lettres")
def lister_lettres(conn=Depends(get_db), _=Depends(require_module_admin("site_public"))):
    cur = conn.cursor(dictionary=True)
    cur.execute("""SELECT l.*, c.libelle AS centre FROM portail_lettres l
                   LEFT JOIN portail_centres_interet c ON c.id=l.centre_interet_id ORDER BY l.id DESC LIMIT 100""")
    lignes = [{k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in l.items()} for l in cur.fetchall()]
    cur.close()
    return lignes


@admin_router.post("/lettres", status_code=201)
def creer_lettre(body: LettreIn, conn=Depends(get_db), _=Depends(require_module_admin("site_public"))):
    if not body.sujet.strip() or not body.contenu.strip():
        raise HTTPException(400, "Le sujet et le texte sont obligatoires.")
    cur = conn.cursor()
    cur.execute("INSERT INTO portail_lettres (sujet, contenu, centre_interet_id) VALUES (%s,%s,%s)",
                (body.sujet.strip(), body.contenu, body.centre_interet_id))
    identifiant = cur.lastrowid
    conn.commit(); cur.close()
    return {"id": identifiant, "destinataires": len(_destinataires(conn, body.centre_interet_id))}


@admin_router.post("/lettres/{lettre_id}/envoyer", summary="Envoyer une lettre aux lecteurs abonnés")
def envoyer_lettre(lettre_id: int, conn=Depends(get_db), user=Depends(require_module_admin("site_public"))):
    from services.notification_service import send_email
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM portail_lettres WHERE id=%s", (lettre_id,))
    lettre = cur.fetchone()
    if not lettre:
        cur.close(); raise HTTPException(404, "Lettre introuvable")
    if lettre["statut"] == "envoyee":
        cur.close(); raise HTTPException(400, "Cette lettre est déjà partie.")
    adresses = _destinataires(conn, lettre["centre_interet_id"])
    envoyes = sum(1 for a in adresses if not send_email(a, lettre["sujet"], lettre["contenu"]))
    cur.execute("UPDATE portail_lettres SET statut='envoyee', nb_destinataires=%s, nb_envoyes=%s, envoyee_le=%s, envoyee_par=%s WHERE id=%s",
                (len(adresses), envoyes, maintenant(conn), user.get("login"), lettre_id))
    conn.commit(); cur.close()
    return {"destinataires": len(adresses), "envoyes": envoyes}


# ── Application mobile : modules, alertes réglées par l'usager, web push ─────

@router.get("/application/modules", summary="Modules que l'usager peut afficher dans l'application")
def modules_application(conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT code, libelle, chemin, icone, par_defaut FROM pwa_modules WHERE actif=1 ORDER BY ordre")
    lignes = cur.fetchall()
    cur.close()
    return lignes


@router.get("/mon-compte/alertes-reglage", summary="Alertes activées par le lecteur, type par type et canal par canal")
def lire_reglage_alertes(patron=Depends(get_current_patron), conn=Depends(get_db)):
    moi = int(patron["sub"])
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT code, libelle FROM portail_alertes_types ORDER BY ordre")
    types = cur.fetchall()
    cur.execute("SELECT type_alerte, canal, actif FROM usager_alertes_reglage WHERE usager_id=%s", (moi,))
    enregistre = {(r["type_alerte"], r["canal"]): bool(r["actif"]) for r in cur.fetchall()}
    cur.execute("SELECT COUNT(*) AS n FROM usager_push_abonnements WHERE usager_id=%s", (moi,))
    appareils = cur.fetchone()["n"]
    cur.close()
    return {"types": [{**t, "canaux": {c: enregistre.get((t["code"], c), True) for c in CANAUX}} for t in types],
            "appareils_abonnes": appareils}


class ReglageAlerteIn(BaseModel):
    type_alerte: str
    canal: str
    actif: bool


@router.put("/mon-compte/alertes-reglage")
def ecrire_reglage_alerte(body: ReglageAlerteIn, patron=Depends(get_current_patron), conn=Depends(get_db)):
    if body.canal not in CANAUX:
        raise HTTPException(400, "Canal inconnu.")
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM portail_alertes_types WHERE code=%s", (body.type_alerte,))
    if not cur.fetchone():
        cur.close(); raise HTTPException(400, "Type d'alerte inconnu.")
    cur.execute("""INSERT INTO usager_alertes_reglage (usager_id, type_alerte, canal, actif) VALUES (%s,%s,%s,%s)
                   ON DUPLICATE KEY UPDATE actif=VALUES(actif)""",
                (int(patron["sub"]), body.type_alerte, body.canal, int(body.actif)))
    conn.commit(); cur.close()
    return {"ok": True}


@router.get("/web-push/cle", summary="Clé publique nécessaire à l'abonnement du navigateur")
def cle_web_push(conn=Depends(get_db)):
    from services import web_push
    if _reglage(conn, "pwa_notifications_actives", "1") == "0":
        return {"actif": False, "cle": None}
    return {"actif": True, "cle": web_push.cles_serveur(conn)[1]}


class AbonnementIn(BaseModel):
    endpoint: str
    p256dh: str
    auth: str


@router.post("/mon-compte/web-push", status_code=201, summary="Abonner cet appareil aux notifications")
def abonner(body: AbonnementIn, request: Request, patron=Depends(get_current_patron), conn=Depends(get_db)):
    from urllib.parse import urlparse
    adresse = urlparse(body.endpoint)
    hote = (adresse.hostname or "").lower()
    # Le serveur écrira à cette adresse : seuls les services de notification déclarés sont
    # admis, sinon un compte lecteur pourrait lui faire appeler une machine interne.
    admis = {h.strip().lower() for h in _reglage(conn, "web_push_hotes").split(",") if h.strip()}
    if adresse.scheme != "https" or not any(hote == h or hote.endswith("." + h) for h in admis):
        raise HTTPException(400, "Adresse d'abonnement invalide.")
    if len(body.endpoint) > 1000:
        raise HTTPException(400, "Adresse d'abonnement trop longue.")
    empreinte = hashlib.sha256(body.endpoint.encode()).hexdigest()
    cur = conn.cursor()
    cur.execute("""INSERT INTO usager_push_abonnements (usager_id, endpoint_empreinte, endpoint, cle_p256dh, cle_auth, appareil)
                   VALUES (%s,%s,%s,%s,%s,%s)
                   ON DUPLICATE KEY UPDATE usager_id=VALUES(usager_id), cle_p256dh=VALUES(cle_p256dh), cle_auth=VALUES(cle_auth)""",
                (int(patron["sub"]), empreinte, body.endpoint, body.p256dh[:255], body.auth[:100],
                 (request.headers.get("user-agent") or "")[:255]))
    conn.commit(); cur.close()
    return {"ok": True}


class DesabonnementIn(BaseModel):
    endpoint: str


@router.post("/mon-compte/web-push/retirer", summary="Désabonner cet appareil")
def desabonner(body: DesabonnementIn, patron=Depends(get_current_patron), conn=Depends(get_db)):
    cur = conn.cursor()
    cur.execute("DELETE FROM usager_push_abonnements WHERE usager_id=%s AND endpoint_empreinte=%s",
                (int(patron["sub"]), hashlib.sha256(body.endpoint.encode()).hexdigest()))
    conn.commit(); cur.close()
    return {"ok": True}


@router.post("/mon-compte/web-push/essai", summary="Envoyer une notification d'essai à mes appareils")
def essai_push(patron=Depends(get_current_patron), conn=Depends(get_db),
               _rl=Depends(rl.limiter("web_push_essai", max_calls=5, window_s=600))):
    from services import web_push
    return web_push.envoyer(conn, int(patron["sub"]), "Notifications activées",
                            "Cet appareil recevra les alertes que vous avez choisies.")
