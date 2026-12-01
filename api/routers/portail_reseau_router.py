"""Réseau des bibliothèques sur le portail : services, statut ouvert ou fermé, page de chaque bibliothèque."""
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from auth import require_module_admin
from db import get_db
from routers.opac import get_sites
from services import ouverture
from services.heure_locale import maintenant

public_router = APIRouter(prefix="/api/public", tags=["public"])
admin_router = APIRouter(prefix="/api/admin/portail", tags=["portail-administration"])


def _services_par_site(conn) -> dict:
    cur = conn.cursor(dictionary=True)
    cur.execute("""SELECT ss.site_id, s.id, s.libelle FROM sites_services ss
                   JOIN portail_services s ON s.id=ss.service_id WHERE s.actif=1 ORDER BY s.ordre, s.libelle""")
    resultat = {}
    for ligne in cur.fetchall():
        resultat.setdefault(ligne["site_id"], []).append({"id": ligne["id"], "libelle": ligne["libelle"]})
    cur.close()
    return resultat


def _fiches_portail(conn) -> dict:
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT site_id, slug, image_url FROM sites_portail")
    fiches = {l["site_id"]: l for l in cur.fetchall()}
    cur.close()
    return fiches


def _enrichir(conn, sites: list) -> list:
    instant = maintenant(conn)
    services = _services_par_site(conn)
    fiches = _fiches_portail(conn)
    for site in sites:
        fiche = fiches.get(site["id"], {})
        site["slug"] = fiche.get("slug")
        site["url"] = f"/bibliotheques/{fiche['slug']}" if fiche.get("slug") else None
        site["image_url"] = fiche.get("image_url")
        site["services"] = services.get(site["id"], [])
        site["ouverture"] = ouverture.etat(site.get("horaires"), site.get("fermetures"), instant)
    return sites


@public_router.get("/reseau", summary="Bibliothèques du réseau pour la carte",
                   description="Statut ouvert ou fermé calculé à l'instant de la demande, services, adresse de la "
                               "page de chaque bibliothèque. `services` restreint aux bibliothèques qui les proposent tous.")
def reseau(services: List[int] = Query(default=[]), conn=Depends(get_db)):
    sites = _enrichir(conn, get_sites(conn))
    if services:
        voulus = set(services)
        sites = [s for s in sites if voulus <= {x["id"] for x in s["services"]}]
    return {"sites": sites, "instant": maintenant(conn).isoformat()}


@public_router.get("/services-bibliotheques", summary="Liste paramétrable des services proposés par les bibliothèques")
def services_publics(conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, libelle FROM portail_services WHERE actif=1 ORDER BY ordre, libelle")
    lignes = cur.fetchall()
    cur.close()
    return lignes


@public_router.get("/bibliotheques/{slug}", summary="Accueil propre à une bibliothèque")
def bibliotheque(slug: str, conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT site_id, slug, presentation, image_url FROM sites_portail WHERE slug=%s", (slug,))
    fiche = cur.fetchone()
    cur.close()
    if not fiche:
        raise HTTPException(404, "Bibliothèque introuvable")
    site = next((s for s in _enrichir(conn, get_sites(conn)) if s["id"] == fiche["site_id"]), None)
    if not site:
        raise HTTPException(404, "Bibliothèque introuvable")
    site["presentation"] = fiche["presentation"]
    site["bloc_slug"] = f"bibliotheque-{slug}"
    return site


class FichePortailIn(BaseModel):
    slug: str
    presentation: Optional[str] = None
    image_url: Optional[str] = None
    services: List[int] = []


@admin_router.get("/bibliotheques", summary="Fiches portail des bibliothèques")
def lister_fiches(conn=Depends(get_db), _=Depends(require_module_admin("site_public"))):
    cur = conn.cursor(dictionary=True)
    cur.execute("""SELECT s.id, s.nom, s.actif, p.slug, p.presentation, p.image_url
                   FROM sites s LEFT JOIN sites_portail p ON p.site_id=s.id ORDER BY s.nom""")
    lignes = cur.fetchall()
    cur.execute("SELECT site_id, service_id FROM sites_services")
    liens = cur.fetchall()
    cur.close()
    for ligne in lignes:
        ligne["services"] = [l["service_id"] for l in liens if l["site_id"] == ligne["id"]]
    return lignes


@admin_router.put("/bibliotheques/{site_id}", summary="Régler la page et les services d'une bibliothèque")
def regler_fiche(site_id: int, body: FichePortailIn, conn=Depends(get_db), _=Depends(require_module_admin("site_public"))):
    import re
    slug = re.sub(r"[^a-z0-9-]+", "-", body.slug.strip().lower()).strip("-")[:150]
    if not slug:
        raise HTTPException(400, "L'adresse de la page est obligatoire.")
    cur = conn.cursor()
    cur.execute("SELECT id FROM sites WHERE id=%s", (site_id,))
    if not cur.fetchone():
        cur.close(); raise HTTPException(404, "Site introuvable")
    cur.execute("SELECT site_id FROM sites_portail WHERE slug=%s AND site_id<>%s", (slug, site_id))
    if cur.fetchone():
        cur.close(); raise HTTPException(400, "Cette adresse est déjà prise par une autre bibliothèque.")
    cur.execute("""INSERT INTO sites_portail (site_id, slug, presentation, image_url) VALUES (%s,%s,%s,%s)
                   ON DUPLICATE KEY UPDATE slug=VALUES(slug), presentation=VALUES(presentation), image_url=VALUES(image_url)""",
                (site_id, slug, body.presentation, body.image_url or None))
    cur.execute("DELETE FROM sites_services WHERE site_id=%s", (site_id,))
    for service in set(body.services):
        cur.execute("INSERT INTO sites_services (site_id, service_id) VALUES (%s,%s)", (site_id, service))
    conn.commit()
    cur.close()
    return {"ok": True, "slug": slug}


# ── Données des widgets natifs du portail, en format bureautique ─────────────

def _lignes_widget(conn, nom: str) -> tuple:
    from routers.opac import get_agenda, get_nouveautes
    if nom == "agenda":
        evenements = get_agenda(page=1, size=60, date_gte=None, date_lte=None, date_jour=None, categorie=None,
                                public_cible=None, site_id=None, lieu=None, duree_max=None, conn=conn)["events"]
        return ["Événement", "Date", "Lieu", "Bibliothèque", "Places restantes"], [
            [e["titre"], e.get("date_affichage"), e.get("lieu"), e.get("site_nom"), e.get("places_restantes")] for e in evenements]
    if nom == "nouveautes":
        return ["Titre", "Auteur", "Type", "Année", "Acquis le"], [
            [n.get("titre"), n.get("auteur"), n.get("type_doc"), n.get("annee"), n.get("premiere_acquisition")]
            for n in get_nouveautes(limit=500, mois=_mois(conn), type_doc=None, avec_vignette=False, conn=conn)]
    if nom == "bibliotheques":
        return ["Bibliothèque", "Adresse", "Code postal", "Ville", "Téléphone", "Statut", "Services"], [
            [s["nom"], s.get("adresse"), s.get("code_postal"), s.get("ville"), s.get("telephone"), s["ouverture"]["libelle"],
             ", ".join(x["libelle"] for x in s["services"])] for s in _enrichir(conn, get_sites(conn))]
    if nom == "articles":
        from routers.portail_contenus_router import articles_publics
        lignes = articles_publics(categorie_id=None, site_id=None, page_slug=None, centre_interet_id=None,
                                  page=1, limit=50, conn=conn)["articles"]
        return ["Titre", "Catégorie", "Bibliothèque", "Publié le", "Résumé"], [
            [a["titre"], a.get("categorie"), a.get("site_nom"), a.get("date_publication"), a.get("chapo")] for a in lignes]
    raise HTTPException(404, "Ce widget ne fournit pas de données : un cadre externe garde les siennes.")


def _mois(conn) -> int:
    from routers.opac import _mois_nouveautes
    return _mois_nouveautes(conn)


@public_router.get("/widgets/{nom}/export", summary="Données d'un widget natif du portail, en CSV ou en classeur",
                   description="Agenda, nouveautés, bibliothèques, articles. Un widget intégré depuis un site tiers reste "
                               "un cadre dont le portail ne détient pas les données.")
def export_widget(nom: str, format: str = Query("csv", pattern="^(csv|xlsx)$"), conn=Depends(get_db)):
    import csv
    import io
    from fastapi.responses import Response
    from services.export_securise import ligne as ligne_sure
    entetes, lignes = _lignes_widget(conn, nom)
    lignes = [ligne_sure(l) for l in lignes]
    if format == "xlsx":
        from openpyxl import Workbook
        classeur = Workbook()
        feuille = classeur.active
        feuille.append(entetes)
        for ligne in lignes:
            feuille.append(ligne)
        tampon = io.BytesIO()
        classeur.save(tampon)
        return Response(tampon.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": f'attachment; filename="{nom}.xlsx"'})
    tampon = io.StringIO()
    tampon.write("﻿")
    sortie = csv.writer(tampon, delimiter=";")
    sortie.writerow(entetes)
    sortie.writerows(lignes)
    return Response(tampon.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{nom}.csv"'})
