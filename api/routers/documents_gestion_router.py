"""Éditions du réseau : nouveautés, fermetures, invitations, bibliographies, en PDF, Word ou OpenDocument."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response

from auth import get_current_user, require_module_admin
from db import get_db
from services import documents_gestion as doc
from services import perimetre

router = APIRouter(prefix="/api/documents-gestion", tags=["Documents de gestion"])


def _reponse(contenu: bytes, format_sortie: str, nom: str) -> Response:
    return Response(content=contenu, media_type=doc.FORMATS[format_sortie],
                    headers={"Content-Disposition": f'attachment; filename="{nom}.{format_sortie}"'})


def _verifier(format_sortie: str) -> None:
    if format_sortie not in doc.FORMATS:
        raise HTTPException(400, f"Format inconnu : {format_sortie}")


def _titre_auteur_sql(alias: str = "e") -> str:
    return (f"(SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id WHERE z.notice_id={alias}.notice_id "
            "AND z.code='200' AND sz.code='a' LIMIT 1) AS titre, "
            f"(SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id WHERE z.notice_id={alias}.notice_id "
            "AND z.code IN ('700','710') AND sz.code='a' LIMIT 1) AS auteur")


@router.get("/types", summary="Documents dont la mise en forme se règle")
def types_document(_=Depends(get_current_user)):
    return [{"code": c, "libelle": l} for c, l in doc.TYPES_DOCUMENT.items()]


@router.get("/nouveautes", summary="Liste de nouveautés")
def nouveautes(format: str = Query("pdf"), site_id: Optional[int] = None, conn=Depends(get_db), user=Depends(get_current_user)):
    _verifier(format)
    sites = perimetre.sites_du_compte(conn, user)
    if site_id is not None:
        perimetre.exiger_site(conn, user, site_id)
        sites = [site_id]
    filtre, valeurs = perimetre.clause(sites, "e.site_id")
    cur = conn.cursor(dictionary=True)
    cur.execute(f"SELECT {_titre_auteur_sql()}, e.cote, s.nom AS site FROM exemplaires e LEFT JOIN sites s ON s.id=e.site_id "
                f"WHERE e.nouveaute=1 AND e.statut<>'desherbee' AND {filtre} ORDER BY titre LIMIT 2000", valeurs)
    lignes = cur.fetchall()
    c = conn.cursor()
    modele = doc.lire_modele(c, "nouveautes", site_id)
    c.close(); cur.close()
    blocs = [doc.Tableau(["Titre", "Auteur", "Cote", "Bibliothèque"], [[l["titre"], l["auteur"], l["cote"], l["site"]] for l in lignes])]
    if not lignes:
        blocs = [doc.Paragraphe("Aucune nouveauté signalée.")]
    return _reponse(doc.produire(format, "Liste de nouveautés", blocs, modele), format, "nouveautes")


@router.get("/fermetures", summary="Fermetures à venir")
def fermetures(format: str = Query("pdf"), site_id: Optional[int] = None, conn=Depends(get_db), user=Depends(get_current_user)):
    _verifier(format)
    sites = perimetre.sites_du_compte(conn, user)
    if site_id is not None:
        perimetre.exiger_site(conn, user, site_id)
        sites = [site_id]
    filtre, valeurs = perimetre.clause(sites, "f.site_id")
    cur = conn.cursor(dictionary=True)
    cur.execute(f"SELECT s.nom AS site, f.date_debut, f.date_fin, f.motif FROM fermetures_exceptionnelles f "
                f"JOIN sites s ON s.id=f.site_id WHERE f.date_fin>=CURDATE() AND {filtre} ORDER BY f.date_debut, s.nom", valeurs)
    lignes = cur.fetchall()
    c = conn.cursor()
    modele = doc.lire_modele(c, "fermetures", site_id)
    c.close(); cur.close()
    blocs = [doc.Tableau(["Bibliothèque", "Du", "Au", "Motif"], [[l["site"], l["date_debut"].strftime("%d/%m/%Y"), l["date_fin"].strftime("%d/%m/%Y"), l["motif"]] for l in lignes])]
    if not lignes:
        blocs = [doc.Paragraphe("Aucune fermeture annoncée.")]
    return _reponse(doc.produire(format, "Fermetures de la bibliothèque", blocs, modele), format, "fermetures")


@router.get("/invitations/{evenement_id}", summary="Invitation à une animation")
def invitation(evenement_id: int, format: str = Query("pdf"), conn=Depends(get_db), _=Depends(require_module_admin("action_culturelle"))):
    _verifier(format)
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT titre, description, date_debut, lieu, site_id FROM ac_evenements WHERE id=%s", (evenement_id,))
    e = cur.fetchone()
    if not e:
        cur.close(); raise HTTPException(404, "Animation introuvable")
    c = conn.cursor()
    modele = doc.lire_modele(c, "invitation", e.get("site_id"))
    c.close(); cur.close()
    quand = e["date_debut"].strftime("%d/%m/%Y à %H h %M") if hasattr(e["date_debut"], "strftime") else str(e["date_debut"])
    blocs = [doc.Paragraphe("Madame, Monsieur,"), doc.Paragraphe(""),
             doc.Paragraphe(f"Nous avons le plaisir de vous inviter à « {e['titre']} », le {quand}"
                            + (f", à {e['lieu']}" if e.get("lieu") else "") + "."),
             doc.Paragraphe("")]
    if e.get("description"):
        blocs += [doc.Paragraphe(l) for l in str(e["description"]).splitlines()]
    return _reponse(doc.produire(format, f"Invitation : {e['titre']}", blocs, modele), format, f"invitation_{evenement_id}")


@router.get("/bibliographie/{panier_id}", summary="Bibliographie tirée d'un panier de notices")
def bibliographie(panier_id: int, format: str = Query("docx"), conn=Depends(get_db), user=Depends(get_current_user)):
    _verifier(format)
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, nom, type_entite FROM paniers WHERE id=%s AND user_id=%s", (panier_id, int(user["sub"])))
    p = cur.fetchone()
    if not p:
        cur.close(); raise HTTPException(404, "Panier introuvable")
    if p["type_entite"] not in (None, "", "notice"):
        cur.close(); raise HTTPException(400, "Une bibliographie se tire d'un panier de notices")
    cur.execute("SELECT item_id FROM panier_items WHERE panier_id=%s", (panier_id,))
    lignes = []
    for ligne in cur.fetchall():
        cur.execute("SELECT z.code, s.code AS sous_zone, s.valeur FROM zones z JOIN sous_zones s ON s.zone_id=z.id "
                    "WHERE z.notice_id=%s AND z.code IN ('200','210') ORDER BY z.position, s.position", (ligne["item_id"],))
        valeurs = {(z["code"], z["sous_zone"]): z["valeur"] for z in cur.fetchall()}
        lignes.append([valeurs.get(("200", "a"), ""), valeurs.get(("200", "f"), ""), valeurs.get(("210", "c"), ""), valeurs.get(("210", "d"), "")])
    c = conn.cursor()
    modele = doc.lire_modele(c, "bibliographie")
    c.close(); cur.close()
    blocs = [doc.Tableau(["Titre", "Auteur", "Éditeur", "Date"], sorted(lignes, key=lambda l: l[0].casefold()))]
    return _reponse(doc.produire(format, p["nom"] or "Bibliographie", blocs, modele), format, "bibliographie")
