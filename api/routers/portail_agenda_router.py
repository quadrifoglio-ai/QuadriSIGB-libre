"""Agenda du portail : fiche, filtres, inscription, commentaires, calendrier ; référentiels et APIDAE côté agents."""
import io
import os
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import Response
from jose import JWTError
from pydantic import BaseModel

from auth import TYPE_LECTEUR, decode_jeton_de_type, require_module_admin
from db import get_db
from routers.action_culturelle_router import _ics_dt, _ics_esc, confirmer_inscription
from routers.opac import _patron_scheme, get_current_patron
from services import agenda, apidae, rate_limit as rl

public_router = APIRouter(prefix="/api/public/agenda", tags=["public"])
admin_router = APIRouter(prefix="/api/action-culturelle", tags=["action-culturelle"])

_inscription_rl = Depends(rl.limiter("agenda_inscription", max_calls=10, window_s=300))
_gestion = Depends(require_module_admin("action_culturelle"))
EXTENSIONS_IMAGE = {"jpg", "jpeg", "png", "webp", "gif"}


def _referentiel(conn, famille) -> list:
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT code, libelle FROM ac_referentiels WHERE famille=%s AND actif=1 ORDER BY ordre, libelle", (famille,))
    lignes = cur.fetchall()
    cur.close()
    return lignes


def _charger_public(conn, evenement_id) -> dict:
    cur = conn.cursor(dictionary=True)
    cur.execute("""SELECT e.*, COALESCE(s.nom,'') AS site_nom,
                          (SELECT COALESCE(SUM(i.nb_places),0) FROM ac_inscriptions i
                           WHERE i.evenement_id=e.id AND i.statut='inscrit') AS nb_inscrits
                   FROM ac_evenements e LEFT JOIN sites s ON s.id=e.site_id
                   WHERE e.id=%s AND e.statut IN ('publie','annule') AND e.publier_site=1""", (evenement_id,))
    ligne = cur.fetchone()
    cur.close()
    if not ligne:
        raise HTTPException(404, "Événement introuvable")
    return ligne


def _patron_facultatif(token: str = Depends(_patron_scheme)) -> Optional[int]:
    if not token:
        return None
    try:
        return int(decode_jeton_de_type(token, TYPE_LECTEUR)["sub"])
    except JWTError:
        return None


@public_router.get("/filtres", summary="Critères proposés pour filtrer l'agenda")
def filtres(conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute("""SELECT DISTINCT e.lieu FROM ac_evenements e WHERE e.statut='publie' AND e.publier_site=1
                   AND e.lieu IS NOT NULL AND e.lieu<>'' ORDER BY e.lieu""")
    lieux = [r["lieu"] for r in cur.fetchall()]
    cur.execute("SELECT id, nom FROM sites WHERE actif=1 ORDER BY nom")
    sites = cur.fetchall()
    cur.close()
    return {"categories": _referentiel(conn, "categorie"), "publics": _referentiel(conn, "public"),
            "durees": _referentiel(conn, "duree"), "lieux": lieux, "sites": sites}


@public_router.get("/{evenement_id}", summary="Fiche d'un événement")
def fiche(evenement_id: int, conn=Depends(get_db)):
    evenement = _charger_public(conn, evenement_id)
    sortie = agenda.evenement_public(conn, evenement)
    sortie["statut"] = evenement["statut"]
    sortie["champs_obligatoires"] = agenda.champs_obligatoires(conn, evenement)
    sortie["champs"] = _referentiel(conn, "champ_inscription")
    sortie["tranches_age"] = _referentiel(conn, "tranche_age")
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='agenda_commentaires_actifs'")
    general = (cur.fetchone() or {}).get("valeur", "1") != "0"
    sortie["commentaires_ouverts"] = general and bool(evenement.get("commentaires_actifs"))
    cur.execute("SELECT id, auteur, texte, created_at FROM ac_commentaires "
                "WHERE evenement_id=%s AND statut='publie' ORDER BY id", (evenement_id,))
    sortie["commentaires"] = [{**c, "created_at": c["created_at"].isoformat()} for c in cur.fetchall()]
    cur.close()
    return sortie


@public_router.get("/{evenement_id}/calendrier.ics", summary="Ajouter l'événement à son agenda personnel")
def calendrier(evenement_id: int, conn=Depends(get_db)):
    e = _charger_public(conn, evenement_id)
    lignes = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//QuadriSIGB//Agenda//FR", "CALSCALE:GREGORIAN",
              "BEGIN:VEVENT", f"UID:evenement-{e['id']}@quadrisigb",
              f"DTSTAMP:{_ics_dt(e['updated_at'] or e['date_debut'])}", f"DTSTART:{_ics_dt(e['date_debut'])}"]
    if e.get("date_fin"):
        lignes.append(f"DTEND:{_ics_dt(e['date_fin'])}")
    lignes.append(f"SUMMARY:{_ics_esc(e['titre'])}")
    if e.get("description"):
        lignes.append(f"DESCRIPTION:{_ics_esc(e['description'])}")
    if e.get("lieu") or e.get("site_nom"):
        lignes.append(f"LOCATION:{_ics_esc(e.get('lieu') or e.get('site_nom'))}")
    if e["statut"] == "annule":
        lignes.append("STATUS:CANCELLED")
    lignes += ["END:VEVENT", "END:VCALENDAR"]
    return Response("\r\n".join(lignes) + "\r\n", media_type="text/calendar; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="evenement-{e["id"]}.ics"'})


class InscriptionPubliqueIn(BaseModel):
    numero_carte: str = ""
    code: str = ""
    nom: str = ""
    prenom: str = ""
    email: str = ""
    telephone: str = ""
    tranche_age: str = ""
    nb_places: int = 1


@public_router.post("/{evenement_id}/inscription", status_code=201, summary="S'inscrire à un événement",
                    description="Par numéro de carte ou par courriel. Seuls une session de lecteur ou la carte avec son code "
                                "rattachent l'inscription au compte ; un numéro seul reste déclaré, à vérifier par la bibliothèque.")
def inscription(evenement_id: int, body: InscriptionPubliqueIn, conn=Depends(get_db),
                usager=Depends(_patron_facultatif), _rl=_inscription_rl):
    resultat = agenda.inscrire(conn, evenement_id, body.model_dump(), usager_connecte=usager)
    confirmer_inscription(conn, resultat)
    # Ni identifiant ni coordonnée : la réponse ne dit rien de plus que le sort de la demande.
    return {"statut": resultat["statut"]}


class CommentaireIn(BaseModel):
    texte: str


@public_router.post("/{evenement_id}/commentaires", status_code=201, summary="Commenter un événement",
                    description="Réservé au lecteur connecté ; le commentaire paraît après modération.")
def commenter(evenement_id: int, body: CommentaireIn, patron=Depends(get_current_patron), conn=Depends(get_db),
              _rl=Depends(rl.limiter("agenda_commentaire", max_calls=5, window_s=600))):
    evenement = _charger_public(conn, evenement_id)
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='agenda_commentaires_actifs'")
    ligne = cur.fetchone()
    if (ligne and ligne[0] == "0") or not evenement.get("commentaires_actifs"):
        cur.close(); raise HTTPException(403, "Les commentaires ne sont pas ouverts sur cet événement.")
    texte = body.texte.strip()
    if not texte or len(texte) > 2000:
        cur.close(); raise HTTPException(400, "Le commentaire doit compter de 1 à 2 000 caractères.")
    # L'auteur vient du compte : la fiche publique n'affiche que le prénom.
    cur.execute("INSERT INTO ac_commentaires (evenement_id, usager_id, auteur, texte) VALUES (%s,%s,%s,%s)",
                (evenement_id, int(patron["sub"]), (patron.get("prenom") or "Un lecteur")[:150], texte))
    conn.commit(); cur.close()
    return {"statut": "en_attente"}


# ── Côté agents ──────────────────────────────────────────────────────────────

@admin_router.get("/commentaires", summary="Commentaires à modérer")
def commentaires(statut: str = "en_attente", conn=Depends(get_db), _=_gestion):
    cur = conn.cursor(dictionary=True)
    cur.execute("""SELECT c.id, c.evenement_id, c.auteur, c.texte, c.statut, c.created_at, e.titre
                   FROM ac_commentaires c JOIN ac_evenements e ON e.id=c.evenement_id
                   WHERE c.statut=%s ORDER BY c.id DESC LIMIT 200""", (statut,))
    lignes = [{**c, "created_at": c["created_at"].isoformat()} for c in cur.fetchall()]
    cur.close()
    return lignes


@admin_router.patch("/commentaires/{commentaire_id}")
def moderer(commentaire_id: int, statut: str = Query(...), conn=Depends(get_db), _=_gestion):
    if statut not in ("publie", "rejete", "en_attente"):
        raise HTTPException(400, "Statut invalide")
    cur = conn.cursor()
    cur.execute("UPDATE ac_commentaires SET statut=%s WHERE id=%s", (statut, commentaire_id))
    conn.commit(); cur.close()
    return {"ok": True}


@admin_router.post("/evenements/{evenement_id}/image", summary="Photo de l'animation")
def deposer_image(evenement_id: int, file: UploadFile = File(...), conn=Depends(get_db), _=_gestion):
    extension = (file.filename or "").rsplit(".", 1)[-1].lower()
    if extension not in EXTENSIONS_IMAGE:
        raise HTTPException(400, "Déposez une image JPEG, PNG, WebP ou GIF.")
    contenu = file.file.read(10 * 1024 * 1024 + 1)
    if len(contenu) > 10 * 1024 * 1024:
        raise HTTPException(413, "L'image dépasse 10 Mo.")
    dossier = "/app/uploads/agenda"
    os.makedirs(dossier, exist_ok=True)
    nom = f"{uuid.uuid4().hex}.{extension}"
    with open(os.path.join(dossier, nom), "wb") as sortie:
        sortie.write(contenu)
    url = f"/uploads/agenda/{nom}"
    cur = conn.cursor()
    cur.execute("UPDATE ac_evenements SET image_url=%s WHERE id=%s", (url, evenement_id))
    conn.commit(); cur.close()
    return {"url": url}


FAMILLES = {"categorie", "public", "tranche_age", "duree", "champ_inscription"}


class ReferentielIn(BaseModel):
    code: str
    libelle: str
    ordre: int = 0
    actif: bool = True


@admin_router.get("/referentiels", summary="Critères de l'agenda, réglables")
def referentiels(conn=Depends(get_db), _=_gestion):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, famille, code, libelle, ordre, actif FROM ac_referentiels ORDER BY famille, ordre, libelle")
    lignes = cur.fetchall()
    cur.close()
    return lignes


@admin_router.post("/referentiels/{famille}", status_code=201)
def ajouter_critere(famille: str, body: ReferentielIn, conn=Depends(get_db), _=_gestion):
    if famille not in FAMILLES:
        raise HTTPException(404, "Famille inconnue")
    if not body.code.strip() or not body.libelle.strip():
        raise HTTPException(400, "Le code et le libellé sont obligatoires.")
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM ac_referentiels WHERE famille=%s AND code=%s", (famille, body.code.strip()))
    if cur.fetchone():
        cur.close(); raise HTTPException(400, "Ce code existe déjà.")
    cur.execute("INSERT INTO ac_referentiels (famille, code, libelle, ordre, actif) VALUES (%s,%s,%s,%s,%s)",
                (famille, body.code.strip()[:60], body.libelle.strip()[:120], body.ordre, int(body.actif)))
    identifiant = cur.lastrowid
    conn.commit(); cur.close()
    return {"id": identifiant}


@admin_router.put("/referentiels/{critere_id:int}")
def modifier_critere(critere_id: int, body: ReferentielIn, conn=Depends(get_db), _=_gestion):
    cur = conn.cursor()
    # Le code reste : des événements y renvoient. Seuls le libellé, l'ordre et l'activation changent.
    cur.execute("UPDATE ac_referentiels SET libelle=%s, ordre=%s, actif=%s WHERE id=%s",
                (body.libelle.strip()[:120], body.ordre, int(body.actif), critere_id))
    conn.commit(); cur.close()
    return {"ok": True}


@admin_router.post("/apidae/essai", summary="Vérifier le raccordement APIDAE")
def apidae_essai(conn=Depends(get_db), _=_gestion):
    return apidae.essai(conn)


@admin_router.post("/apidae/importer", summary="Importer les manifestations de la sélection APIDAE")
def apidae_importer(conn=Depends(get_db), user=Depends(require_module_admin("action_culturelle"))):
    return apidae.importer(conn, user.get("login", ""))


@admin_router.get("/apidae/export.json", summary="Agenda au format de correspondance APIDAE")
def apidae_fichier(conn=Depends(get_db), _=_gestion):
    import json
    return Response(json.dumps(apidae.objets_a_exporter(conn), ensure_ascii=False, indent=1),
                    media_type="application/json; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="agenda_apidae.json"'})


@admin_router.post("/apidae/exporter", summary="Déposer l'agenda à l'adresse d'écriture APIDAE réglée")
def apidae_exporter(conn=Depends(get_db), _=_gestion):
    return apidae.exporter(conn)
