"""Suivi des acquisitions : contrôle des titres, réception guidée, relances, bons et réglages."""
from __future__ import annotations

import csv
import io
import json
from datetime import date, datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel

from auth import get_current_user, require_admin_general
from db import get_db
from routers.acquisitions_router import ReceptionIn, get_commande, recevoir_ligne, _exiger_fournisseur_accessible
from services import acquisitions_suite as suite, perimetre, statuts_exemplaire

router = APIRouter(prefix="/api/acquisitions", tags=["acquisitions"])

MIMES = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "csv": "text/csv; charset=utf-8",
}


def _jsonable(d: dict) -> dict:
    return {k: (v.isoformat() if isinstance(v, (date, datetime)) else (float(v) if hasattr(v, "as_tuple") else v))
            for k, v in d.items()}


def _fichier(contenu: bytes, format_: str, nom: str) -> Response:
    return Response(content=contenu, media_type=MIMES[format_],
                    headers={"Content-Disposition": f'attachment; filename="{nom}.{format_}"'})


def _tableur(entetes: list, lignes: list, format_: str, nom: str) -> Response:
    if format_ == "xlsx":
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.append(entetes)
        for ligne in lignes:
            ws.append(ligne)
        tampon = io.BytesIO()
        wb.save(tampon)
        return _fichier(tampon.getvalue(), "xlsx", nom)
    tampon = io.StringIO()
    ecrivain = csv.writer(tampon, delimiter=";")
    ecrivain.writerow(entetes)
    # Une cellule qui commence par = + - @ s'exécuterait dans le tableur.
    for ligne in lignes:
        ecrivain.writerow(["'" + c if isinstance(c, str) and c[:1] in "=+-@" else c for c in ligne])
    return _fichier(("﻿" + tampon.getvalue()).encode("utf-8"), "csv", nom)


# ── Contrôle d'un titre ──────────────────────────────────────────────────────

@router.get("/verifier", summary="Ce titre existe-t-il déjà ?",
            description="Cherche un titre ou un ISBN au catalogue, dans les commandes ouvertes et dans les suggestions.")
def verifier(titre: str = "", auteur: str = "", isbn: str = "", conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor()
    resultat = suite.verifier_titre(cur, titre, auteur, isbn, perimetre.sites_acquisitions(conn, user))
    cur.close()
    return resultat


class EtatsIn(BaseModel):
    notice_ids: List[int]


@router.post("/etats-titres", summary="État des titres vus du catalogue professionnel")
def etats_titres(body: EtatsIn, conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor()
    etats = suite.etats_notices(cur, body.notice_ids[:200], perimetre.sites_acquisitions(conn, user))
    cur.close()
    return {str(k): v for k, v in etats.items()}


# ── Saisie depuis le signet ──────────────────────────────────────────────────

class LigneRapideIn(BaseModel):
    titre: str
    auteur: str = ""
    isbn: str = ""
    editeur: str = ""
    prix_unitaire: float = 0
    quantite: int = 1
    remise_pct: Optional[float] = None
    source_url: Optional[str] = None
    type_doc: str = "monographie"


@router.post("/commandes/{cid}/lignes-rapides", status_code=201,
             summary="Ajouter à une commande le titre vu sur un site de fournisseur")
def ligne_rapide(cid: int, body: LigneRapideIn, conn=Depends(get_db), user=Depends(get_current_user)):
    titre = body.titre.strip()
    if not titre:
        raise HTTPException(400, "Le titre est obligatoire")
    if body.quantite < 1:
        raise HTTPException(400, "La quantité doit valoir au moins 1")
    cur = conn.cursor()
    cur.execute("SELECT statut, site_id, fournisseur_id FROM acq_commandes WHERE id=%s", (cid,))
    cmd = cur.fetchone()
    if not cmd:
        cur.close(); raise HTTPException(404, "Commande introuvable")
    if cmd[0] != "brouillon":
        cur.close(); raise HTTPException(400, "Seule une commande en brouillon reçoit de nouvelles lignes")
    notice_id = suite.notice_par_code(cur, body.isbn)
    note = f"Vu sur {body.source_url[:400]}" if body.source_url else None
    cur.execute("INSERT INTO acq_notices (titre, auteur, isbn, editeur, prix_public, type_doc, notes, created_by, site_id, notice_id) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (titre, body.auteur, body.isbn, body.editeur, body.prix_unitaire or None, body.type_doc, note,
                 user.get("login", ""), cmd[1], notice_id))
    an_id = cur.lastrowid
    remise = body.remise_pct
    if remise is None:
        cur.execute("SELECT remise_defaut FROM acq_fournisseurs WHERE id=%s", (cmd[2],))
        remise = float((cur.fetchone() or [0])[0] or 0)
    cur.execute("INSERT INTO acq_lignes_commande (commande_id, acq_notice_id, quantite, prix_unitaire, remise_pct) "
                "VALUES (%s,%s,%s,%s,%s)", (cid, an_id, body.quantite, body.prix_unitaire, remise))
    ligne_id = cur.lastrowid
    conn.commit(); cur.close()
    return {"ligne_id": ligne_id, "acq_notice_id": an_id, "notice_id": notice_id}


# ── Réception ────────────────────────────────────────────────────────────────

@router.get("/commandes/{cid}/reperer", summary="Retrouver une ligne par la lecture de son ISBN ou de son EAN")
def reperer_ligne(cid: int, code: str = Query(...), conn=Depends(get_db), user=Depends(get_current_user)):
    formes = set(suite.formes_code(code))
    if not formes:
        raise HTTPException(400, "Code illisible")
    cur = conn.cursor()
    cur.execute("SELECT l.id, n.titre, n.isbn, l.statut, l.quantite, COALESCE(l.quantite_recue,0) "
                "FROM acq_lignes_commande l JOIN acq_notices n ON n.id=l.acq_notice_id WHERE l.commande_id=%s", (cid,))
    trouvee, recue = None, None
    for lid, titre, isbn, statut, qte, rec in cur.fetchall():
        if formes & set(suite.formes_code(isbn)):
            infos = {"ligne_id": lid, "titre": titre, "isbn": isbn, "statut": statut, "reste": max((qte or 1) - rec, 0)}
            if statut == "en_attente":
                trouvee = infos
                break
            recue = infos
    if trouvee:
        cur.close()
        return {"trouvee": True, **trouvee}
    if recue:
        cur.close()
        return {"trouvee": True, **recue, "deja_soldee": True}
    autres = suite.verifier_titre(cur, isbn=code, sites=perimetre.sites_acquisitions(conn, user))
    cur.close()
    return {"trouvee": False, "autres_commandes": [c for c in autres["commandes"] if c["commande_id"] != cid],
            "catalogue": autres["catalogue"]}


class ReceptionGlobaleIn(BaseModel):
    statut: Optional[str] = None
    section: Optional[str] = None
    localisation: Optional[str] = None


@router.post("/commandes/{cid}/recevoir-tout", summary="Réception globale d'une commande",
             description="Réceptionne tout ce qui reste attendu, ligne par ligne. "
                         "Une ligne qui échoue n'empêche pas les suivantes et figure au compte rendu.")
def recevoir_tout(cid: int, body: Optional[ReceptionGlobaleIn] = None, conn=Depends(get_db), user=Depends(get_current_user)):
    body = body or ReceptionGlobaleIn()
    cur = conn.cursor()
    cur.execute("SELECT statut FROM acq_commandes WHERE id=%s", (cid,))
    c = cur.fetchone()
    if not c:
        cur.close(); raise HTTPException(404, "Commande introuvable")
    if c[0] not in ("envoyee", "partielle"):
        cur.close(); raise HTTPException(400, "Seule une commande envoyée ou partielle se réceptionne")
    cur.execute("SELECT id FROM acq_lignes_commande WHERE commande_id=%s AND statut='en_attente' ORDER BY id", (cid,))
    ids = [l[0] for l in cur.fetchall()]
    cur.close()
    recues, erreurs, exemplaires = 0, [], 0
    for lid in ids:
        try:
            r = recevoir_ligne(lid, ReceptionIn(statut=body.statut, section=body.section, localisation=body.localisation), conn, user)
            recues += 1
            exemplaires += len(r.get("exemplaires") or [])
        except HTTPException as e:
            conn.rollback()
            erreurs.append({"ligne_id": lid, "motif": str(e.detail)})
    return {"lignes_recues": recues, "exemplaires": exemplaires, "erreurs": erreurs}


class AnomalieIn(BaseModel):
    nature: str
    quantite: int = 1
    commentaire: Optional[str] = None


def _exiger_valeur(cur, famille: str, code: Optional[str]) -> None:
    if not code:
        return
    cur.execute("SELECT actif FROM acq_valeurs WHERE famille=%s AND code=%s", (famille, code))
    ligne = cur.fetchone()
    if not ligne or not ligne[0]:
        raise HTTPException(400, f"Valeur inconnue : {code}")


@router.post("/lignes/{lid}/anomalies", status_code=201, summary="Signaler un manquant, une non-conformité ou un défaut")
def creer_anomalie(lid: int, body: AnomalieIn, conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor()
    _exiger_valeur(cur, "anomalie", body.nature)
    cur.execute("INSERT INTO acq_anomalies (ligne_id, nature, quantite, commentaire, created_by) VALUES (%s,%s,%s,%s,%s)",
                (lid, body.nature, max(body.quantite, 1), body.commentaire, user.get("login", "")))
    aid = cur.lastrowid
    conn.commit(); cur.close()
    return {"id": aid}


@router.get("/commandes/{cid}/anomalies", summary="Anomalies de réception d'une commande")
def lister_anomalies(cid: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute("""SELECT a.id, a.ligne_id, a.nature, COALESCE(v.libelle, a.nature) AS nature_libelle, a.quantite,
                          a.commentaire, a.statut, a.created_by, a.created_at, n.titre
                   FROM acq_anomalies a JOIN acq_lignes_commande l ON l.id=a.ligne_id
                   JOIN acq_notices n ON n.id=l.acq_notice_id
                   LEFT JOIN acq_valeurs v ON v.famille='anomalie' AND v.code=a.nature
                   WHERE l.commande_id=%s ORDER BY a.created_at DESC""", (cid,))
    lignes = [_jsonable(l) for l in cur.fetchall()]
    cur.close()
    return lignes


@router.post("/commandes/{cid}/anomalies/{aid}/resoudre", summary="Clore une anomalie de réception")
def resoudre_anomalie(cid: int, aid: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("UPDATE acq_anomalies a JOIN acq_lignes_commande l ON l.id=a.ligne_id SET a.statut='resolue' "
                "WHERE a.id=%s AND l.commande_id=%s", (aid, cid))
    if cur.rowcount == 0:
        cur.close(); raise HTTPException(404, "Anomalie introuvable")
    conn.commit(); cur.close()
    return {"ok": True}


class EtatLigneIn(BaseModel):
    etat_fournisseur: Optional[str] = None


@router.put("/lignes/{lid}/etat", summary="Réponse du fournisseur : à paraître, en réimpression, épuisé")
def poser_etat(lid: int, body: EtatLigneIn, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    _exiger_valeur(cur, "etat_fournisseur", body.etat_fournisseur)
    cur.execute("UPDATE acq_lignes_commande SET etat_fournisseur=%s WHERE id=%s", (body.etat_fournisseur or None, lid))
    conn.commit(); cur.close()
    return {"ok": True}


# ── Suivi des lignes ─────────────────────────────────────────────────────────

@router.get("/suivi", summary="Documents en attente et commandés",
            description="Toutes les lignes d'une commande envoyée, filtrées, à l'écran ou en tableur.")
def suivi(
    statut_ligne: str = Query("en_attente"), etat_fournisseur: str = "", fournisseur_id: Optional[int] = None,
    site_id: Optional[int] = None, numero: str = "", engagement: str = "", exercice: Optional[int] = None,
    enveloppe_id: Optional[int] = None, titre: str = "", auteur: str = "", retard_min: Optional[int] = None,
    format: str = Query("json"), limite: int = Query(500, le=5000),
    conn=Depends(get_db), user=Depends(get_current_user),
):
    sites = perimetre.sites_acquisitions(conn, user)
    filtre, valeurs = perimetre.clause(sites, "c.site_id")
    where, vals = ["c.statut IN ('envoyee','partielle','recue','cloturee')", "c.archivee=0", filtre], list(valeurs)
    if statut_ligne:
        where.append("l.statut=%s"); vals.append(statut_ligne)
    if etat_fournisseur:
        where.append("l.etat_fournisseur=%s"); vals.append(etat_fournisseur)
    if fournisseur_id:
        where.append("c.fournisseur_id=%s"); vals.append(fournisseur_id)
    if site_id:
        where.append("c.site_id=%s"); vals.append(site_id)
    if numero:
        where.append("c.numero LIKE %s"); vals.append(f"%{numero}%")
    if engagement:
        where.append("c.engagement LIKE %s"); vals.append(f"%{engagement}%")
    if exercice:
        where.append("COALESCE(l.exercice, c.exercice, YEAR(c.date_commande))=%s"); vals.append(exercice)
    if enveloppe_id:
        where.append("COALESCE(l.enveloppe_id, c.enveloppe_id)=%s"); vals.append(enveloppe_id)
    if titre:
        where.append("n.titre LIKE %s"); vals.append(f"%{titre}%")
    if auteur:
        where.append("n.auteur LIKE %s"); vals.append(f"%{auteur}%")
    if retard_min is not None:
        where.append("DATEDIFF(CURDATE(), c.date_commande)>=%s"); vals.append(retard_min)
    cur = conn.cursor(dictionary=True)
    cur.execute(f"""
        SELECT l.id AS ligne_id, c.id AS commande_id, c.numero, c.date_commande, c.engagement, s.nom AS site_nom,
               c.fournisseur_id, f.nom AS fournisseur_nom, f.email AS fournisseur_email, n.titre, n.auteur, n.isbn,
               l.quantite, COALESCE(l.quantite_recue,0) AS quantite_recue,
               GREATEST(l.quantite-COALESCE(l.quantite_recue,0),0) AS reste, l.statut,
               l.etat_fournisseur, COALESCE(v.libelle, l.etat_fournisseur) AS etat_libelle, l.motif_annulation,
               l.nb_relances, l.date_relance, l.montant_net, DATEDIFF(CURDATE(), c.date_commande) AS jours,
               (SELECT COUNT(*) FROM acq_anomalies a WHERE a.ligne_id=l.id AND a.statut='ouverte') AS nb_anomalies
        FROM acq_lignes_commande l JOIN acq_commandes c ON c.id=l.commande_id
        JOIN acq_fournisseurs f ON f.id=c.fournisseur_id JOIN acq_notices n ON n.id=l.acq_notice_id
        LEFT JOIN sites s ON s.id=c.site_id
        LEFT JOIN acq_valeurs v ON v.famille='etat_fournisseur' AND v.code=l.etat_fournisseur
        WHERE {' AND '.join(where)} ORDER BY c.date_commande, c.id, l.id LIMIT %s""", vals + [limite])
    lignes = [_jsonable(l) for l in cur.fetchall()]
    cur.close()
    if format in ("csv", "xlsx"):
        entetes = ["Commande", "Date", "Fournisseur", "Bibliothèque", "Titre", "Auteur", "ISBN", "Commandés", "Reçus",
                   "Reste", "Réponse du fournisseur", "Relances", "Anomalies"]
        rangs = [[l["numero"], l["date_commande"], l["fournisseur_nom"], l["site_nom"] or "", l["titre"], l["auteur"] or "",
                  l["isbn"] or "", l["quantite"], l["quantite_recue"], l["reste"], l["etat_libelle"] or "",
                  l["nb_relances"], l["nb_anomalies"]] for l in lignes]
        return _tableur(entetes, rangs, format, "suivi_commandes")
    return {"total": len(lignes), "lignes": lignes}


# ── Relances ─────────────────────────────────────────────────────────────────

@router.get("/relances/apercu", summary="Lignes à relancer, regroupées par fournisseur")
def relances_apercu(jours: Optional[int] = None, site_id: Optional[int] = None,
                    conn=Depends(get_db), user=Depends(get_current_user)):
    cur = conn.cursor()
    delai = jours if jours is not None else int(suite.reglage(cur, "acq_relance_delai") or 30)
    cur.close()
    reponse = suivi(statut_ligne="en_attente", etat_fournisseur="", fournisseur_id=None, site_id=site_id, numero="",
                    engagement="", exercice=None, enveloppe_id=None, titre="", auteur="", retard_min=delai,
                    format="json", limite=5000, conn=conn, user=user)
    groupes: dict = {}
    for l in reponse["lignes"]:
        g = groupes.setdefault(l["fournisseur_id"], {"fournisseur_id": l["fournisseur_id"], "fournisseur_nom": l["fournisseur_nom"],
                                                     "email": l["fournisseur_email"], "lignes": []})
        g["lignes"].append(l)
    return {"delai": delai, "groupes": sorted(groupes.values(), key=lambda g: g["fournisseur_nom"].casefold())}


class RelanceIn(BaseModel):
    fournisseur_id: int
    ligne_ids: List[int]
    canal: str = "courrier"  # courriel | courrier
    email: Optional[str] = None
    message: str = ""


@router.post("/relances", status_code=201, summary="Émettre une lettre de relance",
             description="Rédige la lettre, l'envoie par courriel avec son PDF ou la prépare pour l'impression, puis marque les lignes.")
def emettre_relance(body: RelanceIn, conn=Depends(get_db), user=Depends(get_current_user)):
    if not body.ligne_ids:
        raise HTTPException(400, "Choisissez au moins une ligne")
    if body.canal not in ("courriel", "courrier"):
        raise HTTPException(400, "Canal inconnu")
    sites = perimetre.sites_acquisitions(conn, user)
    _exiger_fournisseur_accessible(conn, body.fournisseur_id, sites)
    filtre, valeurs = perimetre.clause(sites, "c.site_id")
    marques = ",".join(["%s"] * len(body.ligne_ids))
    cur = conn.cursor(dictionary=True)
    cur.execute(f"""SELECT l.id, c.numero, c.date_commande, c.site_id, n.titre, n.auteur, n.isbn,
                           GREATEST(l.quantite-COALESCE(l.quantite_recue,0),0) AS reste
                    FROM acq_lignes_commande l JOIN acq_commandes c ON c.id=l.commande_id
                    JOIN acq_notices n ON n.id=l.acq_notice_id
                    WHERE l.id IN ({marques}) AND l.statut='en_attente' AND c.fournisseur_id=%s AND {filtre}""",
                list(body.ligne_ids) + [body.fournisseur_id] + valeurs)
    lignes = cur.fetchall()
    cur.execute("SELECT nom, email FROM acq_fournisseurs WHERE id=%s", (body.fournisseur_id,))
    fournisseur = cur.fetchone()
    cur.close()
    if not lignes or not fournisseur:
        raise HTTPException(404, "Aucune ligne en attente à relancer chez ce fournisseur")
    site_id = lignes[0]["site_id"]
    cur = conn.cursor()
    objet, corps = suite.courrier_relance(cur, fournisseur["nom"], lignes, body.message)
    modele = suite.lire_modele(cur, "relance", site_id)
    destinataire = (body.email or fournisseur["email"] or "").strip()
    pdf = suite.texte_pdf(objet, corps, modele)
    if body.canal == "courriel":
        import re
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", destinataire):
            cur.close(); raise HTTPException(400, "Adresse de courriel absente ou invalide")
        from services.notification_service import send_email
        erreur = send_email(destinataire, objet, corps, attachments=[("relance.pdf", pdf, "application/pdf")])
        if erreur:
            cur.close(); raise HTTPException(502, f"Le courriel n'est pas parti : {erreur}")
    cur.execute("INSERT INTO acq_relances (fournisseur_id, site_id, canal, destinataire, objet, corps, nb_lignes, created_by) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                (body.fournisseur_id, site_id, body.canal, destinataire or None, objet, corps, len(lignes), user.get("login", "")))
    rid = cur.lastrowid
    ids = [l["id"] for l in lignes]
    cur.execute(f"UPDATE acq_lignes_commande SET date_relance=CURDATE(), nb_relances=nb_relances+1 "
                f"WHERE id IN ({','.join(['%s'] * len(ids))})", ids)
    conn.commit(); cur.close()
    return {"id": rid, "objet": objet, "corps": corps, "nb_lignes": len(ids), "canal": body.canal}


@router.get("/relances", summary="Relances déjà émises")
def historique_relances(limite: int = Query(100, le=500), conn=Depends(get_db), user=Depends(get_current_user)):
    filtre, valeurs = perimetre.clause(perimetre.sites_acquisitions(conn, user), "r.site_id", avec_nul=True)
    cur = conn.cursor(dictionary=True)
    cur.execute(f"""SELECT r.id, r.fournisseur_id, f.nom AS fournisseur_nom, r.canal, r.destinataire, r.objet, r.corps,
                           r.nb_lignes, r.created_by, r.created_at
                    FROM acq_relances r JOIN acq_fournisseurs f ON f.id=r.fournisseur_id
                    WHERE {filtre} ORDER BY r.created_at DESC LIMIT %s""", valeurs + [limite])
    lignes = [_jsonable(l) for l in cur.fetchall()]
    cur.close()
    return lignes


@router.get("/relances/{rid}/pdf", summary="Lettre de relance en PDF")
def relance_pdf(rid: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("SELECT objet, corps, site_id FROM acq_relances WHERE id=%s", (rid,))
    r = cur.fetchone()
    if not r:
        cur.close(); raise HTTPException(404, "Relance introuvable")
    modele = suite.lire_modele(cur, "relance", r[2])
    cur.close()
    return Response(content=suite.texte_pdf(r[0], r[1], modele), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="relance_{rid}.pdf"'})


# ── Bons de commande ─────────────────────────────────────────────────────────

@router.get("/commandes/{cid}/document", summary="Bon de commande en PDF, Word ou tableur")
def document_commande(cid: int, format: str = Query("pdf"), ordre: str = Query(""),
                      conn=Depends(get_db), _=Depends(get_current_user)):
    if format not in ("pdf", "docx", "xlsx"):
        raise HTTPException(400, "Format inconnu")
    cmd = get_commande(cid, conn)
    cur = conn.cursor()
    modele = suite.lire_modele(cur, "bon_commande", cmd.get("site_id"))
    cur.close()
    fabrique = {"pdf": suite.bon_pdf, "docx": suite.bon_docx, "xlsx": suite.bon_xlsx}[format]
    return _fichier(fabrique(cmd, modele, ordre or None), format, f"bon_{cmd['numero']}")


class EnvoiBonIn(BaseModel):
    email: Optional[str] = None
    message: str = ""
    ordre: str = ""


@router.post("/commandes/{cid}/courriel", summary="Envoyer le bon de commande par courriel")
def courriel_commande(cid: int, body: EnvoiBonIn, conn=Depends(get_db), _=Depends(get_current_user)):
    import re
    cmd = get_commande(cid, conn)
    destinataire = (body.email or cmd.get("fournisseur_email") or "").strip()
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", destinataire):
        raise HTTPException(400, "Adresse de courriel absente ou invalide")
    cur = conn.cursor()
    modele = suite.lire_modele(cur, "bon_commande", cmd.get("site_id"))
    cur.close()
    from services.notification_service import send_email
    corps = body.message.strip() or f"Madame, Monsieur,\n\nVeuillez trouver ci-joint notre bon de commande {cmd['numero']}.\n\nCordialement."
    erreur = send_email(destinataire, f"Bon de commande {cmd['numero']}", corps,
                        attachments=[(f"{cmd['numero']}.pdf", suite.bon_pdf(cmd, modele, body.ordre or None), "application/pdf")])
    if erreur:
        raise HTTPException(502, f"Le courriel n'est pas parti : {erreur}")
    return {"ok": True, "destinataire": destinataire}


@router.get("/modeles", summary="Mise en forme d'un document de gestion")
def lire_modele(type_document: str = Query("bon_commande"), site_id: Optional[int] = None,
                conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    m = suite.lire_modele(cur, type_document, site_id)
    cur.close()
    a_logo = bool(m.pop("logo"))
    m.pop("logo_mime")
    if m.get("police") not in suite.POLICES:
        m["police"] = "helvetica"
    return {**m, "a_logo": a_logo, "colonnes_disponibles": [{"code": c[0], "libelle": c[1]} for c in suite.COLONNES_BON],
            "tris": sorted(suite.TRIS_BON), "polices": sorted(suite.POLICES)}


class ModeleIn(BaseModel):
    type_document: str = "bon_commande"
    site_id: Optional[int] = None
    police: str = "helvetica"
    taille: int = 9
    couleur: str = "#0F2A3D"
    entete: str = ""
    pied: str = ""
    colonnes: List[str] = []
    tri: str = "titre"


def _exiger_droit_modele(type_document: str, user) -> None:
    """Les documents d'acquisition restent à leurs agents ; les autres relèvent du paramétrage."""
    from services.documents_gestion import TYPES_ACQUISITIONS, TYPES_DOCUMENT
    if type_document not in TYPES_DOCUMENT:
        raise HTTPException(400, "Document inconnu")
    if type_document not in TYPES_ACQUISITIONS and user.get("role") not in ("admin_general", "demo") \
            and not (user.get("permissions") or {}).get("parametres"):
        raise HTTPException(403, "Le droit Paramètres est requis pour ce document")


def _ligne_modele(cur, type_document: str, site_id) -> Optional[int]:
    cur.execute("SELECT id FROM acq_modeles_document WHERE type_document=%s AND site_id <=> %s", (type_document, site_id))
    ligne = cur.fetchone()
    return ligne[0] if ligne else None


@router.put("/modeles", summary="Enregistrer la mise en forme d'un document de gestion")
def ecrire_modele(body: ModeleIn, conn=Depends(get_db), user=Depends(get_current_user)):
    import re
    _exiger_droit_modele(body.type_document, user)
    if body.police not in suite.POLICES:
        raise HTTPException(400, "Police inconnue")
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", body.couleur or ""):
        raise HTTPException(400, "Couleur attendue au format #RRVVBB")
    if not 6 <= body.taille <= 14:
        raise HTTPException(400, "La taille va de 6 à 14 points")
    if body.tri not in suite.TRIS_BON:
        raise HTTPException(400, "Tri inconnu")
    connues = {c[0] for c in suite.COLONNES_BON}
    if not body.colonnes:
        body.colonnes = list(suite.COLONNES_DEFAUT)
    if set(body.colonnes) - connues:
        raise HTTPException(400, "Choisissez au moins une colonne connue")
    site_id = perimetre.site_pour_creation(conn, user, body.site_id, perimetre.sites_acquisitions(conn, user))
    cur = conn.cursor()
    existant = _ligne_modele(cur, body.type_document, site_id)
    valeurs = (body.police, body.taille, body.couleur, body.entete, body.pied, json.dumps(body.colonnes), body.tri)
    if existant:
        cur.execute("UPDATE acq_modeles_document SET police=%s, taille=%s, couleur=%s, entete=%s, pied=%s, colonnes=%s, tri=%s "
                    "WHERE id=%s", valeurs + (existant,))
    else:
        cur.execute("INSERT INTO acq_modeles_document (police, taille, couleur, entete, pied, colonnes, tri, type_document, site_id) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)", valeurs + (body.type_document, site_id))
    conn.commit(); cur.close()
    return {"ok": True}


@router.post("/modeles/logo", summary="Déposer le logo des documents de gestion")
async def deposer_logo(type_document: str = Query("bon_commande"), site_id: Optional[int] = Query(None),
                       fichier: UploadFile = File(...), conn=Depends(get_db), user=Depends(get_current_user)):
    _exiger_droit_modele(type_document, user)
    contenu = await fichier.read()
    if len(contenu) > 2 * 1024 * 1024:
        raise HTTPException(400, "Le logo dépasse 2 Mo")
    if contenu[:8] == b"\x89PNG\r\n\x1a\n":
        mime = "image/png"
    elif contenu[:3] == b"\xff\xd8\xff":
        mime = "image/jpeg"
    else:
        raise HTTPException(400, "Le logo doit être une image PNG ou JPEG")
    site = perimetre.site_pour_creation(conn, user, site_id, perimetre.sites_acquisitions(conn, user))
    cur = conn.cursor()
    existant = _ligne_modele(cur, type_document, site)
    if existant:
        cur.execute("UPDATE acq_modeles_document SET logo=%s, logo_mime=%s WHERE id=%s", (contenu, mime, existant))
    else:
        cur.execute("INSERT INTO acq_modeles_document (type_document, site_id, logo, logo_mime, colonnes) VALUES (%s,%s,%s,%s,%s)",
                    (type_document, site, contenu, mime, json.dumps(suite.COLONNES_DEFAUT)))
    conn.commit(); cur.close()
    return {"ok": True}


# ── Suggestions : export ─────────────────────────────────────────────────────

@router.get("/suggestions-export", summary="Suggestions en tableur")
def exporter_suggestions(format: str = Query("csv"), statut: str = "", conn=Depends(get_db), user=Depends(get_current_user)):
    if format not in ("csv", "xlsx"):
        raise HTTPException(400, "Format inconnu")
    filtre, valeurs = perimetre.clause(perimetre.sites_acquisitions(conn, user), "s.site_id", avec_nul=True)
    where, vals = [filtre], list(valeurs)
    if statut:
        where.append("s.statut=%s"); vals.append(statut)
    cur = conn.cursor()
    cur.execute(f"SELECT s.titre, s.auteur, s.isbn, s.editeur, s.statut, s.motif_rejet, s.created_at FROM acq_suggestions s "
                f"WHERE {' AND '.join(where)} ORDER BY s.created_at DESC", vals)
    rangs = [[str(c) if c is not None else "" for c in l] for l in cur.fetchall()]
    cur.close()
    return _tableur(["Titre", "Auteur", "ISBN", "Éditeur", "Statut", "Motif du rejet", "Date"], rangs, format, "suggestions")


class ReservationSuggestionIn(BaseModel):
    usager_id: Optional[int] = None


@router.post("/suggestions/{sid}/reserver", status_code=201, summary="Réserver un titre dès sa suggestion",
             description="Réserve le titre pour le lecteur qui l'a suggéré, ou pour celui qu'indique l'agent. "
                         "La suggestion doit être acceptée : la réservation attend la réception.")
def reserver_suggestion(sid: int, body: Optional[ReservationSuggestionIn] = None, conn=Depends(get_db), _=Depends(get_current_user)):
    from routers.acquisitions_router import _reserver_depuis_suggestion
    cur = conn.cursor()
    cur.execute("SELECT usager_id, acq_notice_id, statut, site_id FROM acq_suggestions WHERE id=%s", (sid,))
    s = cur.fetchone()
    cur.close()
    if not s:
        raise HTTPException(404, "Suggestion introuvable")
    if not s[1] or s[2] not in ("acceptee", "commandee"):
        raise HTTPException(400, "Acceptez d'abord la suggestion")
    usager = (body.usager_id if body else None) or s[0]
    if not usager:
        raise HTTPException(400, "Indiquez le lecteur pour lequel réserver")
    return {"reservation_id": _reserver_depuis_suggestion(conn, s[1], usager, s[3])}


# ── Réglages et référentiels ─────────────────────────────────────────────────

@router.get("/reglages", summary="Réglages du circuit d'acquisition")
def lire_reglages(conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    r = suite.lire_reglages(cur)
    cur.close()
    return r


class ReglagesIn(BaseModel):
    reglages: dict


@router.put("/reglages", summary="Modifier les réglages du circuit d'acquisition")
def ecrire_reglages(body: ReglagesIn, conn=Depends(get_db), _=Depends(require_admin_general)):
    cur = conn.cursor()
    for cle, valeur in body.reglages.items():
        if cle not in suite.REGLAGES:
            cur.close(); raise HTTPException(400, f"Réglage inconnu : {cle}")
        texte = str(valeur)
        if cle == "acq_statut_apres_reception":
            statuts_exemplaire.exiger(cur, "statut", texte)
        if cle == "acq_notice_au_catalogue" and texte not in ("commande", "reception"):
            cur.close(); raise HTTPException(400, "Choisissez commande ou réception")
        if cle == "acq_relance_delai" and not (texte.isdigit() and int(texte) > 0):
            cur.close(); raise HTTPException(400, "Le délai de relance se compte en jours")
        cur.execute("INSERT INTO parametres_globaux (cle, valeur) VALUES (%s,%s) "
                    "ON DUPLICATE KEY UPDATE valeur=VALUES(valeur)", (cle, texte))
    conn.commit(); cur.close()
    return {"ok": True}


FAMILLES_VALEURS = ("type_fournisseur", "etat_fournisseur", "anomalie", "motif_annulation")


@router.get("/valeurs", summary="Valeurs de référence des acquisitions")
def lister_valeurs(famille: Optional[str] = None, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    if famille:
        cur.execute("SELECT * FROM acq_valeurs WHERE famille=%s ORDER BY position, libelle", (famille,))
    else:
        cur.execute("SELECT * FROM acq_valeurs ORDER BY famille, position, libelle")
    lignes = cur.fetchall()
    cur.close()
    for l in lignes:
        l["actif"] = bool(l["actif"])
    return lignes


class ValeurIn(BaseModel):
    famille: str
    code: str
    libelle: str
    position: int = 0
    actif: bool = True


@router.put("/valeurs", summary="Ajouter ou modifier une valeur de référence")
def ecrire_valeur(body: ValeurIn, conn=Depends(get_db), _=Depends(require_admin_general)):
    if body.famille not in FAMILLES_VALEURS:
        raise HTTPException(400, "Famille inconnue")
    if not statuts_exemplaire.code_valide(body.code) or not body.libelle.strip():
        raise HTTPException(400, "Code de 2 à 40 lettres minuscules, chiffres ou tirets bas, et libellé obligatoire")
    cur = conn.cursor()
    cur.execute("INSERT INTO acq_valeurs (famille, code, libelle, position, actif) VALUES (%s,%s,%s,%s,%s) "
                "ON DUPLICATE KEY UPDATE libelle=VALUES(libelle), position=VALUES(position), actif=VALUES(actif)",
                (body.famille, body.code, body.libelle.strip(), body.position, int(body.actif)))
    conn.commit(); cur.close()
    return {"ok": True}
