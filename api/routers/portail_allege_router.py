"""Version allégée du portail : pages servies toutes faites, sans script ni image.

Elle répond à trois situations que l'application ne couvre pas : la connexion à bas débit,
où télécharger l'interface prendrait trop de temps ; un navigateur ancien qui n'exécute
pas l'application ; un lecteur d'écran ou un terminal texte.
"""
from html import escape
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import HTMLResponse

from db import get_db
from routers.opac import get_agenda, get_notice, get_sites, search_catalogue

router = APIRouter(prefix="/api/public/allege", tags=["public"], include_in_schema=False)
RACINE = "/api/public/allege"
_STYLE = ("body{font:1em/1.5 sans-serif;max-width:40em;margin:0 auto;padding:.5em}"
          "input{font-size:1em}li{margin:.5em 0}table{border-collapse:collapse}td,th{border:1px solid #666;padding:.2em .4em;text-align:left}")


def _page(conn, titre: str, corps: str) -> HTMLResponse:
    cur = conn.cursor()
    cur.execute("SELECT cle, valeur FROM parametres_globaux WHERE cle IN ('nom_bibliotheque','version_allegee_active')")
    reglages = dict(cur.fetchall())
    cur.close()
    if reglages.get("version_allegee_active") == "0":
        raise HTTPException(404, "Version allégée non proposée")
    nom = escape(reglages.get("nom_bibliotheque") or "Bibliothèque")
    menu = " | ".join(f'<a href="{RACINE}{c}">{l}</a>' for c, l in
                      (("", "Accueil"), ("/catalogue", "Catalogue"), ("/agenda", "Agenda"), ("/bibliotheques", "Bibliothèques")))
    return HTMLResponse(
        f'<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>{escape(titre)} - {nom}</title><style>{_STYLE}</style></head><body>"
        f'<header><strong>{nom}</strong><nav>{menu}</nav></header><main><h1>{escape(titre)}</h1>{corps}</main>'
        f'<footer><p><a href="/">Version complète du portail</a></p></footer></body></html>')


def _formulaire(q="") -> str:
    return (f'<form action="{RACINE}/catalogue" method="get" role="search"><label for="q">Rechercher un document</label> '
            f'<input id="q" name="q" type="search" value="{escape(q, quote=True)}"> <input type="submit" value="Chercher"></form>')


@router.get("", response_class=HTMLResponse)
def accueil(conn=Depends(get_db)):
    return _page(conn, "Version allégée", _formulaire() +
                 "<p>Cette version sans image ni script convient aux connexions lentes et aux navigateurs anciens.</p>")


@router.get("/catalogue", response_class=HTMLResponse)
def catalogue(q: str = Query("", max_length=500), page: int = 1, conn=Depends(get_db)):
    resultat = search_catalogue(q=q, type_doc=None, disponible=None, site_id=None, nouveautes=False, coup_de_coeur=False,
                                numerique=False, fonds_site=False, facets=None, sort=None, page=page, limit=20,
                                regrouper=True, conn=conn)
    lignes = []
    for hit in resultat["hits"]:
        titre = hit.get("titre")
        titre = titre[0] if isinstance(titre, list) else titre
        dispo = "disponible" if hit.get("nb_disponibles") else "non disponible"
        auteur = f" - {escape(str(hit['auteur']))}" if hit.get("auteur") else ""
        lignes.append(f'<li><a href="{RACINE}/notice/{hit["id"]}">{escape(str(titre or "Sans titre"))}</a>{auteur} ({dispo})</li>')
    suite = ""
    if page * 20 < resultat["total"]:
        suite = f'<p><a href="{RACINE}/catalogue?{urlencode({"q": q, "page": page + 1})}">Page suivante</a></p>'
    corps = _formulaire(q) + f"<p>{resultat['total']} résultat(s)</p><ul>{''.join(lignes)}</ul>{suite}"
    return _page(conn, "Catalogue", corps)


@router.get("/notice/{notice_id}", response_class=HTMLResponse)
def notice(notice_id: int, conn=Depends(get_db)):
    fiche = get_notice(notice_id, conn)
    valeurs = {}
    for zone in fiche["zones"]:
        for sous_zone in zone["sous_zones"]:
            if sous_zone["valeur"]:
                valeurs.setdefault(f"{zone['code']}{sous_zone['code']}", sous_zone["valeur"])
    titre = valeurs.get("200a", "Sans titre")
    details = "".join(f"<p>{escape(libelle)} : {escape(valeurs[cle])}</p>" for cle, libelle in
                      (("200f", "Auteur"), ("210c", "Éditeur"), ("210d", "Date"), ("010a", "ISBN"), ("330a", "Résumé"))
                      if cle in valeurs)
    lignes = "".join(
        f"<tr><td>{escape(e.get('site_nom') or '')}</td><td>{escape(e.get('cote') or '')}</td>"
        f"<td>{escape(e.get('statut') or '')}</td><td>{escape(e.get('date_retour_prevue') or '')}</td></tr>"
        for e in fiche["exemplaires"])
    tableau = (f"<h2>Exemplaires</h2><table><tr><th>Bibliothèque</th><th>Cote</th><th>État</th><th>Retour prévu</th></tr>{lignes}</table>"
               if lignes else "")
    return _page(conn, titre, details + tableau)


@router.get("/agenda", response_class=HTMLResponse)
def agenda(conn=Depends(get_db)):
    donnees = get_agenda(page=1, size=30, date_gte=None, date_lte=None, date_jour=None, categorie=None, public_cible=None,
                         site_id=None, lieu=None, duree_max=None, conn=conn)
    lignes = "".join(f"<li><strong>{escape(e['titre'])}</strong><br>{escape(e.get('date_affichage') or '')}"
                     f"{' - ' + escape(e['lieu']) if e.get('lieu') else ''}</li>" for e in donnees["events"])
    return _page(conn, "Agenda", f"<ul>{lignes}</ul>" if lignes else "<p>Aucun événement à venir.</p>")


@router.get("/bibliotheques", response_class=HTMLResponse)
def bibliotheques(conn=Depends(get_db)):
    from routers.portail_reseau_router import _enrichir
    lignes = []
    for site in _enrichir(conn, get_sites(conn)):
        adresse = " ".join(str(site.get(c) or "") for c in ("adresse", "code_postal", "ville")).strip()
        telephone = f"<br>{escape(site['telephone'])}" if site.get("telephone") else ""
        lignes.append(f"<li><strong>{escape(site['nom'])}</strong> : {escape(site['ouverture']['libelle'])}"
                      f"<br>{escape(adresse)}{telephone}</li>")
    return _page(conn, "Bibliothèques", f"<ul>{''.join(lignes)}</ul>")
