from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel
from typing import Optional, Any
import json
from db import get_db
from auth import get_current_user, require_module_admin
from services import perimetre, notification_service as _notif
from secret_box import encrypt as _enc
from services.notification_service import (process_all, process_retards, process_abonnements_expires,
                                          process_resas_disponibles, process_echeances, generate_pdf)

router = APIRouter(prefix="/api/admin/notifications", tags=["notifications"])


# ── Helpers DB ─────────────────────────────────────────────────────────────────

def _one(conn, sql, args=()):
    cur = conn.cursor(dictionary=True)
    cur.execute(sql, args)
    row = cur.fetchone(); cur.close()
    return row

def _all(conn, sql, args=()):
    cur = conn.cursor(dictionary=True)
    cur.execute(sql, args)
    rows = cur.fetchall(); cur.close()
    return rows

def _exec(conn, sql, args=()):
    cur = conn.cursor()
    cur.execute(sql, args)
    conn.commit(); cur.close()


# ── Configuration ──────────────────────────────────────────────────────────────

@router.get("/config")
def get_config(conn=Depends(get_db), _=Depends(require_module_admin("parametres"))):
    rows = _all(conn, "SELECT * FROM notification_config")
    for r in rows:
        if isinstance(r.get("niveaux_relance"), str):
            r["niveaux_relance"] = json.loads(r["niveaux_relance"])
    return rows


class ConfigUpdate(BaseModel):
    actif: bool
    canal_email: bool = True
    canal_sms: bool = False
    canal_papier: bool = False
    bascule_courrier: bool = True
    niveaux_relance: Optional[Any] = None
    jours_avant_expiration: Optional[int] = None
    heure_envoi: Optional[str] = "08:00"


@router.put("/config/{type_notif}")
def update_config(type_notif: str, body: ConfigUpdate, conn=Depends(get_db), _=Depends(require_module_admin("parametres"))):
    niveaux_json = json.dumps(body.niveaux_relance) if body.niveaux_relance is not None else None
    _exec(conn, """
        INSERT INTO notification_config
            (type, actif, canal_email, canal_sms, canal_papier, bascule_courrier, niveaux_relance, jours_avant_expiration, heure_envoi)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
        ON DUPLICATE KEY UPDATE
            actif=%s, canal_email=%s, canal_sms=%s, canal_papier=%s, bascule_courrier=%s,
            niveaux_relance=%s, jours_avant_expiration=%s, heure_envoi=%s
    """, (type_notif, body.actif, body.canal_email, body.canal_sms, body.canal_papier, body.bascule_courrier,
          niveaux_json, body.jours_avant_expiration, body.heure_envoi,
          body.actif, body.canal_email, body.canal_sms, body.canal_papier, body.bascule_courrier,
          niveaux_json, body.jours_avant_expiration, body.heure_envoi))
    return {"ok": True}


# ── Templates ──────────────────────────────────────────────────────────────────

@router.get("/templates")
def get_templates(conn=Depends(get_db), _=Depends(require_module_admin("parametres"))):
    return _all(conn, "SELECT * FROM notification_templates ORDER BY type, canal, niveau")


class TemplateUpdate(BaseModel):
    sujet: Optional[str] = None
    corps: str
    actif: bool = True


@router.put("/templates/{id}")
def update_template(id: int, body: TemplateUpdate, conn=Depends(get_db), _=Depends(require_module_admin("parametres"))):
    _exec(conn, "UPDATE notification_templates SET sujet=%s, corps=%s, actif=%s WHERE id=%s",
          (body.sujet, body.corps, body.actif, id))
    return {"ok": True}


# ── Aperçu de l'habillage HTML ────────────────────────────────────────────────

_CONTEXTE_APERCU = {
    "prenom": "Camille", "nom": "Durand", "email": "camille.durand@example.org",
    "telephone": "01 23 45 67 89", "nb_documents": 2,
    "liste_documents": "- Le Nom de la rose / Umberto Eco [monographie] — Salle de lecture · retard : 9 j\n"
                       "- Traité de sociologie / Raymond Boudon [monographie] — Magasin · retard : 3 j",
    "titre": "Le Nom de la rose", "auteur": "Umberto Eco",
    "site_nom": "Bibliothèque centrale", "date_expiration_resa": "12/03/2027",
    "date_expiration": "30/06/2027", "type_abonnement": "Étudiant", "date_retour": "15/06/2027", "montant_penalites": "2,40 €",
}


@router.get("/apercu-html/{template_id}",
            summary="Aperçu du courriel habillé",
            description="Rend le modèle avec un jeu de données d'exemple et l'habillage "
                        "HTML tel qu'il partira : en-tête au logo de l'établissement, corps "
                        "mis en forme, pied de page.")
def apercu_html(template_id: int, conn=Depends(get_db), _=Depends(require_module_admin("parametres"))):
    """Sert l'aperçu au format HTML, affichable directement dans un cadre.

    L'aperçu relit la charte sans passer par le cache : un administrateur qui
    vient de changer la couleur ou le logo doit voir son effet immédiatement,
    et non au bout d'une minute.
    """
    from services import courriel_html as habillage
    from services.notification_service import render

    tpl = _one(conn, "SELECT * FROM notification_templates WHERE id=%s", (template_id,))
    if not tpl:
        raise HTTPException(404, "Modèle introuvable")

    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='nom_bibliotheque'")
    ligne = cur.fetchone(); cur.close()
    contexte = {**_CONTEXTE_APERCU,
                "nom_bibliotheque": (ligne or {}).get("valeur") or "La bibliothèque"}

    sujet = render(tpl.get("sujet") or "Aperçu", contexte)
    corps = render(tpl["corps"], contexte)

    charte = habillage.lire_charte(conn)
    if not charte.get("actif"):
        # Habillage éteint : on montre ce qui partira réellement, du texte.
        return Response(content=corps, media_type="text/plain; charset=utf-8")
    return Response(content=habillage.habiller(sujet, corps, charte),
                    media_type="text/html; charset=utf-8")


# ── Log ────────────────────────────────────────────────────────────────────────

@router.get("/log")
def get_log(limit: int = 200, type_: Optional[str] = None, canal: Optional[str] = None,
            conn=Depends(get_db), _=Depends(require_module_admin("parametres"))):
    sql = """
        SELECT l.*, u.nom, u.prenom
        FROM notification_log l
        LEFT JOIN usagers u ON l.usager_id = u.id
        WHERE 1=1
    """
    args = []
    if type_:
        sql += " AND l.type=%s"; args.append(type_)
    if canal:
        sql += " AND l.canal=%s"; args.append(canal)
    sql += " ORDER BY l.date_envoi DESC LIMIT %s"
    args.append(limit)
    return _all(conn, sql, args)


# ── Déclenchement manuel ───────────────────────────────────────────────────────

@router.post("/run/{type_notif}")
def run_notifications(type_notif: str, simulate: bool = False, site_id: Optional[int] = None,
                      conn=Depends(get_db), user=Depends(require_module_admin("parametres"))):
    site_id = _site_demande(conn, user, site_id)
    if type_notif == "retard":
        return process_retards(simulate, site_id)
    elif type_notif == "abonnement_expire":
        return process_abonnements_expires(simulate, site_id)
    elif type_notif == "resa_disponible":
        return process_resas_disponibles(simulate, site_id)
    elif type_notif == "echeance_proche":
        return process_echeances(simulate, site_id)
    elif type_notif == "all":
        return process_all(simulate, site_id)
    raise HTTPException(404, "Type de notification inconnu")


def _site_demande(conn, user, site_id):
    """Un agent limité travaille pour une bibliothèque de son périmètre, jamais pour le réseau."""
    sites = perimetre.sites_du_compte(conn, user)
    if sites is None:
        return site_id
    if site_id is None:
        if len(sites) == 1:
            return sites[0]
        raise HTTPException(400, "Précisez la bibliothèque")
    perimetre.exiger_site(conn, user, site_id, sites)
    return site_id


# ── Gestion par bibliothèque ──────────────────────────────────────────────────

@router.get("/reglages", summary="Réglages généraux des rappels")
def lire_reglages(conn=Depends(get_db), _=Depends(require_module_admin("parametres"))):
    cles = ("rappels_gestion", "rappels_validation", "rappels_regroupement_famille", "age_majorite",
            "dernier_rappel_non_reservable", "dernier_rappel_suggestion_jours", "courrier_police", "courrier_taille", "courrier_entete")
    return {c: _notif._reglage(conn, c, "") for c in cles}


class ReglagesIn(BaseModel):
    valeurs: dict


@router.put("/reglages", summary="Modifier les réglages généraux des rappels")
def ecrire_reglages(body: ReglagesIn, conn=Depends(get_db), _=Depends(require_module_admin("parametres"))):
    permis = {"rappels_gestion": ("centralisee", "par_site"), "rappels_validation": ("true", "false"),
              "rappels_regroupement_famille": ("true", "false"), "dernier_rappel_non_reservable": ("true", "false"),
              "courrier_police": ("Helvetica", "Times", "Courier")}
    libres = ("age_majorite", "dernier_rappel_suggestion_jours", "courrier_taille", "courrier_entete")
    for cle, valeur in body.valeurs.items():
        texte = str(valeur)
        if cle in permis:
            if texte not in permis[cle]:
                raise HTTPException(422, f"Valeur refusée pour {cle}")
        elif cle not in libres:
            raise HTTPException(422, f"Réglage inconnu : {cle}")
        elif cle != "courrier_entete" and not texte.isdigit():
            raise HTTPException(422, f"Un nombre est attendu pour {cle}")
        _exec(conn, "INSERT INTO parametres_globaux (cle, valeur) VALUES (%s,%s) ON DUPLICATE KEY UPDATE valeur=VALUES(valeur)", (cle, texte))
    return {"ok": True}


@router.get("/sites/{site_id}/config", summary="Réglages des rappels propres à une bibliothèque")
def config_du_site(site_id: int, conn=Depends(get_db), user=Depends(require_module_admin("parametres"))):
    perimetre.exiger_site(conn, user, site_id)
    lignes = _all(conn, "SELECT * FROM notification_config_site WHERE site_id=%s", (site_id,))
    for ligne in lignes:
        if isinstance(ligne.get("niveaux_relance"), str):
            ligne["niveaux_relance"] = json.loads(ligne["niveaux_relance"])
    return lignes


class ConfigSiteIn(BaseModel):
    actif: bool = True
    canal_email: bool = True
    canal_sms: bool = False
    canal_papier: bool = False
    niveaux_relance: Optional[Any] = None
    jours_avant_expiration: Optional[int] = None
    expediteur_nom: Optional[str] = None
    expediteur_courriel: Optional[str] = None


@router.put("/sites/{site_id}/config/{type_notif}", summary="Régler les rappels d'une bibliothèque")
def ecrire_config_du_site(site_id: int, type_notif: str, body: ConfigSiteIn, conn=Depends(get_db),
                          user=Depends(require_module_admin("parametres"))):
    perimetre.exiger_site(conn, user, site_id)
    niveaux = json.dumps(body.niveaux_relance) if body.niveaux_relance is not None else None
    _exec(conn, """INSERT INTO notification_config_site (site_id, type, actif, canal_email, canal_sms, canal_papier, niveaux_relance,
                     jours_avant_expiration, expediteur_nom, expediteur_courriel) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                     ON DUPLICATE KEY UPDATE actif=VALUES(actif), canal_email=VALUES(canal_email), canal_sms=VALUES(canal_sms),
                     canal_papier=VALUES(canal_papier), niveaux_relance=VALUES(niveaux_relance),
                     jours_avant_expiration=VALUES(jours_avant_expiration), expediteur_nom=VALUES(expediteur_nom),
                     expediteur_courriel=VALUES(expediteur_courriel)""",
          (site_id, type_notif, int(body.actif), int(body.canal_email), int(body.canal_sms), int(body.canal_papier), niveaux,
           body.jours_avant_expiration, body.expediteur_nom, body.expediteur_courriel))
    return {"ok": True}


# ── Sélection des relances ────────────────────────────────────────────────────

class TourneeIn(BaseModel):
    site_id: Optional[int] = None


@router.post("/tournees", status_code=201, summary="Préparer les relances sans les envoyer")
def preparer(body: TourneeIn, conn=Depends(get_db), user=Depends(require_module_admin("parametres"))):
    site_id = _site_demande(conn, user, body.site_id)
    return _notif.preparer_tournee(conn, site_id, "agent", user.get("login", ""))


def _tournee(conn, user, tournee_id):
    tournee = _one(conn, "SELECT * FROM rappels_tournees WHERE id=%s", (tournee_id,))
    if not tournee:
        raise HTTPException(404, "Tournée introuvable")
    if tournee["site_id"]:
        perimetre.exiger_site(conn, user, tournee["site_id"])
    elif perimetre.sites_du_compte(conn, user) is not None:
        raise HTTPException(403, "Cette tournée couvre tout le réseau : votre compte ne peut pas la traiter")
    return tournee


@router.get("/tournees", summary="Tournées de relance")
def lister_tournees(conn=Depends(get_db), user=Depends(require_module_admin("parametres"))):
    filtre, valeurs = perimetre.clause(perimetre.sites_du_compte(conn, user), "t.site_id")
    lignes = _all(conn, f"""SELECT t.*, s.nom AS site_nom,
                            (SELECT COUNT(*) FROM rappels_tournee_lignes l WHERE l.tournee_id=t.id) AS lignes
                            FROM rappels_tournees t LEFT JOIN sites s ON s.id=t.site_id
                            WHERE {filtre} ORDER BY t.id DESC LIMIT 30""", valeurs)
    return [{k: (str(v) if hasattr(v, "isoformat") else v) for k, v in l.items()} for l in lignes]


@router.get("/tournees/{tournee_id}", summary="Détail d'une tournée : destinataires et documents")
def lire_tournee(tournee_id: int, conn=Depends(get_db), user=Depends(require_module_admin("parametres"))):
    tournee = _tournee(conn, user, tournee_id)
    lignes = _all(conn, "SELECT * FROM rappels_tournee_lignes WHERE tournee_id=%s ORDER BY niveau DESC, id", (tournee_id,))
    sortie = []
    for ligne in lignes:
        dest = _one(conn, "SELECT id, numero, nom, prenom, email, telephone, adresse, accept_mail, accept_sms, accept_courrier, courriel_invalide_le FROM usagers WHERE id=%s",
                    (ligne["destinataire_id"],)) or {}
        prets = json.loads(ligne["prets"])
        documents = []
        if prets:
            marques = ",".join(["%s"] * len(prets))
            documents = _all(conn, f"""SELECT p.id, p.date_retour_prevue, DATEDIFF(CURDATE(), p.date_retour_prevue) AS retard, u.nom, u.prenom,
                                  (SELECT sz.valeur FROM exemplaires e JOIN zones z ON z.notice_id=e.notice_id AND z.code='200'
                                   JOIN sous_zones sz ON sz.zone_id=z.id AND sz.code='a' WHERE e.id=p.exemplaire_id LIMIT 1) AS titre
                                  FROM prets p JOIN usagers u ON u.id=p.usager_id WHERE p.id IN ({marques})""", prets)
        cfg = _notif._config_du_site(conn, _notif._get_config(conn, "retard") or {}, "retard", ligne["site_id"])
        niveau_def = next((n for n in (cfg.get("niveaux_relance") or []) if n["niveau"] == ligne["niveau"]), None)
        canaux = _notif.canaux_retenus(cfg, dest, niveau_def) if dest else {}
        sortie.append({"id": ligne["id"], "niveau": ligne["niveau"], "retenue": bool(ligne["retenue"]), "statut": ligne["statut"],
                       "destinataire": {k: dest.get(k) for k in ("id", "numero", "nom", "prenom", "email")},
                       "canaux": canaux,
                       "documents": [{k: (str(v) if hasattr(v, "isoformat") else v) for k, v in d.items()} for d in documents]})
    return {"id": tournee_id, "statut": tournee["statut"], "site_id": tournee["site_id"], "origine": tournee["origine"], "lignes": sortie}


class SelectionIn(BaseModel):
    retenues: list[int]


@router.post("/tournees/{tournee_id}/envoyer", summary="Envoyer les relances choisies")
def envoyer_selection(tournee_id: int, body: SelectionIn, conn=Depends(get_db), user=Depends(require_module_admin("parametres"))):
    tournee = _tournee(conn, user, tournee_id)
    if tournee["statut"] != "preparee":
        raise HTTPException(400, "Cette tournée est déjà traitée")
    _exec(conn, "UPDATE rappels_tournee_lignes SET retenue=0 WHERE tournee_id=%s", (tournee_id,))
    for identifiant in body.retenues:
        _exec(conn, "UPDATE rappels_tournee_lignes SET retenue=1 WHERE id=%s AND tournee_id=%s", (identifiant, tournee_id))
    return _notif.envoyer_tournee(conn, tournee_id)


# ── Courriers à imprimer ──────────────────────────────────────────────────────

@router.get("/courriers", summary="Lettres à imprimer")
def lister_courriers(statut: str = "a_imprimer", conn=Depends(get_db), user=Depends(require_module_admin("parametres"))):
    filtre, valeurs = perimetre.clause(perimetre.sites_du_compte(conn, user), "site_id", avec_nul=True)
    lignes = _all(conn, f"SELECT id, type, niveau, usager_id, site_id, destinataire_nom, adresse, code_postal, ville, statut, created_at, imprime_le "
                        f"FROM notification_courriers WHERE statut=%s AND {filtre} ORDER BY created_at DESC, id DESC LIMIT 500", [statut] + valeurs)
    return [{k: (str(v) if hasattr(v, "isoformat") else v) for k, v in l.items()} for l in lignes]


class ImpressionIn(BaseModel):
    ids: list[int]
    marquer: bool = True
    format: str = "pdf"


@router.post("/courriers/planche", summary="PDF des lettres choisies, une par page")
def planche(body: ImpressionIn, conn=Depends(get_db), user=Depends(require_module_admin("parametres"))):
    if not body.ids:
        raise HTTPException(400, "Choisissez au moins une lettre")
    filtre, valeurs = perimetre.clause(perimetre.sites_du_compte(conn, user), "site_id", avec_nul=True)
    marques = ",".join(["%s"] * len(body.ids))
    lignes = _all(conn, f"SELECT * FROM notification_courriers WHERE id IN ({marques}) AND {filtre} ORDER BY id", list(body.ids) + valeurs)
    if not lignes:
        raise HTTPException(404, "Aucune lettre à imprimer")
    from services import documents_gestion as _documents
    if body.format not in _documents.FORMATS:
        raise HTTPException(400, f"Format inconnu : {body.format}")
    c = conn.cursor()
    modele = _documents.lire_modele(c, _documents.type_de_lettre(lignes[0].get("type")), lignes[0].get("site_id"))
    c.close()
    contenu = _documents.lettres(lignes, modele, body.format, _notif._nom_etablissement(conn))
    if body.marquer:
        retenus = [l["id"] for l in lignes]
        _exec(conn, f"UPDATE notification_courriers SET statut='imprime', imprime_le=NOW() WHERE id IN ({','.join(['%s'] * len(retenus))})", retenus)
    return Response(content=contenu, media_type=_documents.FORMATS[body.format],
                    headers={"Content-Disposition": f"{'inline' if body.format == 'pdf' else 'attachment'}; filename=courriers.{body.format}"})


# ── Derniers rappels ──────────────────────────────────────────────────────────

@router.get("/derniers-rappels", summary="Documents d'un dernier rappel")
def derniers_rappels(format: str = "json", conn=Depends(get_db), user=Depends(require_module_admin("parametres"))):
    filtre, valeurs = perimetre.clause(perimetre.sites_du_compte(conn, user), "d.site_id", avec_nul=True)
    lignes = _all(conn, f"""SELECT d.id, d.date_rappel, d.statut, d.suggestion_id, e.code_barres, e.cote, e.reservable, s.nom AS site_nom,
                          u.numero, u.nom, u.prenom, p.date_retour_prevue,
                          (SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id
                           WHERE z.notice_id=e.notice_id AND z.code='200' AND sz.code='a' LIMIT 1) AS titre
                          FROM rappels_derniers d JOIN exemplaires e ON e.id=d.exemplaire_id LEFT JOIN sites s ON s.id=d.site_id
                          LEFT JOIN usagers u ON u.id=d.usager_id LEFT JOIN prets p ON p.id=d.pret_id
                          WHERE d.statut='ouvert' AND {filtre} ORDER BY d.date_rappel, d.id""", valeurs)
    propres = [{k: (str(v) if hasattr(v, "isoformat") else v) for k, v in l.items()} for l in lignes]
    if format == "csv":
        import csv, io
        tampon = io.StringIO()
        ecriture = csv.writer(tampon, delimiter=";", lineterminator="\r\n")
        ecriture.writerow(["Date du rappel", "Titre", "Code-barres", "Cote", "Bibliothèque", "Lecteur", "Carte", "Retour prévu", "Réservable", "Suggestion d'achat"])
        for l in propres:
            ecriture.writerow([l["date_rappel"], l["titre"], l["code_barres"], l["cote"], l["site_nom"], f"{l['prenom'] or ''} {l['nom'] or ''}".strip(),
                               l["numero"], l["date_retour_prevue"], "oui" if l["reservable"] else "non", l["suggestion_id"] or ""])
        return Response(content=b"\xef\xbb\xbf" + tampon.getvalue().encode("utf-8"), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": 'attachment; filename="derniers_rappels.csv"'})
    return propres


# ── Connecteurs et boîte d'essai ──────────────────────────────────────────────

@router.get("/smtp-config", summary="Connecteur de courriel")
def lire_smtp(conn=Depends(get_db), _=Depends(require_module_admin("parametres"))):
    ligne = _one(conn, "SELECT * FROM notification_smtp_config ORDER BY id LIMIT 1") or {"connecteur": "environnement"}
    for champ in ("secret", "boite_retours_secret"):
        if ligne.get(champ):
            ligne[champ] = "••••••••"
    import os
    ligne["essai_impose"] = os.getenv("QSIGB_ENVOI_ESSAI", "") in ("1", "true")
    return ligne


class SmtpIn(BaseModel):
    connecteur: str = "environnement"   # environnement, smtp ou journal
    hote: Optional[str] = None
    port: Optional[int] = None
    identifiant: Optional[str] = None
    secret: Optional[str] = None
    expediteur: Optional[str] = None
    boite_retours_hote: Optional[str] = None
    boite_retours_identifiant: Optional[str] = None
    boite_retours_secret: Optional[str] = None


@router.put("/smtp-config", summary="Régler le connecteur de courriel")
def ecrire_smtp(body: SmtpIn, conn=Depends(get_db), _=Depends(require_module_admin("parametres"))):
    if body.connecteur not in ("environnement", "smtp", "journal"):
        raise HTTPException(422, "Connecteur inconnu")
    existant = _one(conn, "SELECT id, secret, boite_retours_secret FROM notification_smtp_config ORDER BY id LIMIT 1")
    secret = _enc(body.secret) if body.secret and "••" not in body.secret else (existant or {}).get("secret")
    retours = _enc(body.boite_retours_secret) if body.boite_retours_secret and "••" not in body.boite_retours_secret else (existant or {}).get("boite_retours_secret")
    valeurs = (body.connecteur, body.hote, body.port, body.identifiant, secret, body.expediteur,
               body.boite_retours_hote, body.boite_retours_identifiant, retours)
    if existant:
        _exec(conn, "UPDATE notification_smtp_config SET connecteur=%s, hote=%s, port=%s, identifiant=%s, secret=%s, expediteur=%s, "
                    "boite_retours_hote=%s, boite_retours_identifiant=%s, boite_retours_secret=%s WHERE id=%s", valeurs + (existant["id"],))
    else:
        _exec(conn, "INSERT INTO notification_smtp_config (connecteur, hote, port, identifiant, secret, expediteur, boite_retours_hote, "
                    "boite_retours_identifiant, boite_retours_secret) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)", valeurs)
    return {"ok": True}


@router.get("/boite-essai", summary="Messages gardés par le connecteur d'essai")
def boite_essai(limit: int = 100, conn=Depends(get_db), _=Depends(require_module_admin("parametres"))):
    lignes = _all(conn, "SELECT id, canal, destinataire, expediteur, sujet, corps, pieces, created_at FROM envoi_boite_essai ORDER BY id DESC LIMIT %s", (min(limit, 500),))
    return [{k: (str(v) if hasattr(v, "isoformat") else v) for k, v in l.items()} for l in lignes]


@router.delete("/boite-essai", status_code=204, summary="Vider la boîte d'essai")
def vider_boite_essai(conn=Depends(get_db), _=Depends(require_module_admin("parametres"))):
    _exec(conn, "DELETE FROM envoi_boite_essai")


# ── Courriels non distribués ──────────────────────────────────────────────────

@router.get("/non-distribues", summary="Courriels revenus non distribués")
def non_distribues(conn=Depends(get_db), user=Depends(require_module_admin("parametres"))):
    filtre, valeurs = perimetre.clause_usagers(perimetre.sites_usagers(conn, user))
    lignes = _all(conn, f"""SELECT l.id, l.type, l.destinataire, l.message_erreur, l.date_envoi, l.non_distribue_le, l.usager_id, u.nom, u.prenom, u.numero
                          FROM notification_log l JOIN usagers u ON u.id=l.usager_id
                          WHERE (l.statut='non_distribue' OR (l.statut='erreur' AND l.canal='email')) AND {filtre}
                          ORDER BY l.id DESC LIMIT 300""", valeurs)
    return [{k: (str(v) if hasattr(v, "isoformat") else v) for k, v in l.items()} for l in lignes]


class RetourIn(BaseModel):
    email: str
    motif: Optional[str] = None


@router.post("/non-distribues", summary="Déclarer un courriel revenu")
def declarer_non_distribue(body: RetourIn, conn=Depends(get_db), _=Depends(require_module_admin("parametres"))):
    if "@" not in body.email:
        raise HTTPException(422, "Adresse non valable")
    return {"journal": _notif.marquer_non_distribue(conn, body.email.strip(), body.motif or "Déclaré par un agent")}


@router.post("/non-distribues/relever", summary="Relever la boîte des retours")
def relever_retours(conn=Depends(get_db), _=Depends(require_module_admin("parametres"))):
    return _notif.relever_boite_retours(conn)


# ── Aperçu PDF courrier ────────────────────────────────────────────────────────

@router.get("/courrier-preview/{template_id}")
def preview_courrier(template_id: int, conn=Depends(get_db), _=Depends(require_module_admin("parametres"))):
    tpl = _one(conn, "SELECT * FROM notification_templates WHERE id=%s", (template_id,))
    if not tpl:
        raise HTTPException(404)
    usager_demo = {"prenom": "Jean", "nom": "Dupont",
                   "adresse": "12 rue de la Paix", "code_postal": "75001", "ville": "Paris"}
    pdf = generate_pdf(tpl["corps"], usager_demo, _notif.mise_en_page_courrier(conn))
    return Response(content=pdf, media_type="application/pdf",
                    headers={"Content-Disposition": "inline; filename=apercu.pdf"})


# ── Config SMS ─────────────────────────────────────────────────────────────────

@router.get("/sms-config")
def get_sms_config(conn=Depends(get_db), _=Depends(require_module_admin("parametres"))):
    row = _one(conn, "SELECT * FROM notification_sms_config ORDER BY id LIMIT 1")
    if row:
        for f in ("ovh_app_secret","ovh_consumer_key"):
            if row.get(f):
                row[f] = "••••••••"
    return row or {}


class SmsConfigUpdate(BaseModel):
    fournisseur: str = "ovh"   # ovh, custom, ou journal pour garder les messages sans les envoyer
    actif: bool = False
    ovh_app_key: Optional[str] = None
    ovh_app_secret: Optional[str] = None
    ovh_consumer_key: Optional[str] = None
    ovh_service_sms: Optional[str] = None
    ovh_expediteur: Optional[str] = None
    custom_url: Optional[str] = None
    custom_method: Optional[str] = "POST"
    custom_headers: Optional[Any] = None
    custom_body_template: Optional[str] = None


@router.put("/sms-config")
def update_sms_config(body: SmsConfigUpdate, conn=Depends(get_db), _=Depends(require_module_admin("parametres"))):
    existing = _one(conn, "SELECT id FROM notification_sms_config ORDER BY id LIMIT 1")
    custom_headers = json.dumps(body.custom_headers) if body.custom_headers else None
    if existing:
        fields, vals = [], []
        updates = {"fournisseur": body.fournisseur, "actif": body.actif,
                   "ovh_app_key": body.ovh_app_key, "ovh_service_sms": body.ovh_service_sms,
                   "ovh_expediteur": body.ovh_expediteur, "custom_url": body.custom_url,
                   "custom_method": body.custom_method, "custom_headers": custom_headers,
                   "custom_body_template": body.custom_body_template}
        if body.ovh_app_secret and "••" not in body.ovh_app_secret:
            updates["ovh_app_secret"] = _enc(body.ovh_app_secret)
        if body.ovh_consumer_key and "••" not in body.ovh_consumer_key:
            updates["ovh_consumer_key"] = _enc(body.ovh_consumer_key)
        for k, v in updates.items():
            fields.append(f"{k}=%s"); vals.append(v)
        vals.append(existing["id"])
        _exec(conn, f"UPDATE notification_sms_config SET {','.join(fields)} WHERE id=%s", vals)
    else:
        _exec(conn, """
            INSERT INTO notification_sms_config
                (fournisseur,actif,ovh_app_key,ovh_app_secret,ovh_consumer_key,
                 ovh_service_sms,ovh_expediteur,custom_url,custom_method,custom_headers,custom_body_template)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        """, (body.fournisseur, body.actif, body.ovh_app_key, _enc(body.ovh_app_secret),
              _enc(body.ovh_consumer_key), body.ovh_service_sms, body.ovh_expediteur,
              body.custom_url, body.custom_method, custom_headers, body.custom_body_template))
    return {"ok": True}


# ── Config courrier ─────────────────────────────────────────────────────────────

@router.get("/courrier-config")
def get_courrier_config(conn=Depends(get_db), _=Depends(require_module_admin("parametres"))):
    row = _one(conn, "SELECT * FROM notification_courrier_config ORDER BY id LIMIT 1")
    if row and row.get("laposte_api_key"):
        row["laposte_api_key"] = "••••••••"
    return row or {}


class CourrierConfigUpdate(BaseModel):
    fournisseur: str = "manuel"
    actif: bool = True
    laposte_api_key: Optional[str] = None
    laposte_mode: Optional[str] = "NORMAL"


@router.put("/courrier-config")
def update_courrier_config(body: CourrierConfigUpdate, conn=Depends(get_db), _=Depends(require_module_admin("parametres"))):
    existing = _one(conn, "SELECT id FROM notification_courrier_config ORDER BY id LIMIT 1")
    if existing:
        sql = "UPDATE notification_courrier_config SET fournisseur=%s,actif=%s,laposte_mode=%s"
        args = [body.fournisseur, body.actif, body.laposte_mode]
        if body.laposte_api_key and "••" not in body.laposte_api_key:
            sql += ",laposte_api_key=%s"; args.append(_enc(body.laposte_api_key))
        sql += " WHERE id=%s"; args.append(existing["id"])
        _exec(conn, sql, args)
    else:
        _exec(conn, """
            INSERT INTO notification_courrier_config (fournisseur,actif,laposte_api_key,laposte_mode)
            VALUES (%s,%s,%s,%s)
        """, (body.fournisseur, body.actif, _enc(body.laposte_api_key), body.laposte_mode))
    return {"ok": True}
