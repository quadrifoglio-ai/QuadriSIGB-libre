"""Connecteurs de ressources numériques : recherche fédérée et accès par authentification unique.

Chaque plateforme se décrit à l'écran : adresse de recherche, protocole, correspondance
des champs, logo, mode d'accès. Le produit ne contient ni adresse ni clé de fournisseur.
"""
import hashlib
import hmac
import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Optional
from urllib.parse import quote, urlparse

from defusedxml.ElementTree import fromstring as lire_xml
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

import secret_box
from auth import require_module_admin
from db import get_db
from routers.opac import get_current_patron
from services import rate_limit as rl, sortie_http

admin_router = APIRouter(prefix="/api/admin/portail/connecteurs", tags=["portail-administration"])
public_router = APIRouter(prefix="/api/public", tags=["public"])

MASQUE = "••••••"
PROTOCOLES = {"json", "opds", "sru"}
MODES = {"aucune", "cas", "carte", "url_signee"}
ETATS = {"deploye", "inclus", "developpement"}
_DC = "{http://purl.org/dc/elements/1.1/}"
_ATOM = "{http://www.w3.org/2005/Atom}"
_federee_rl = Depends(rl.limiter("recherche_federee_connecteurs", max_calls=60, window_s=60))


def _chemin(objet, chemin: str):
    """Suit un chemin pointé (« items.0.titre ») dans une réponse JSON."""
    for morceau in (chemin or "").split("."):
        if not morceau:
            continue
        if isinstance(objet, list):
            objet = objet[int(morceau)] if morceau.isdigit() and int(morceau) < len(objet) else None
        elif isinstance(objet, dict):
            objet = objet.get(morceau)
        else:
            return None
    return objet


def _analyser_json(texte: str, correspondance: dict) -> list:
    donnees = json.loads(texte)
    lignes = _chemin(donnees, correspondance.get("resultats", "")) if correspondance.get("resultats") else donnees
    sortie = []
    for ligne in lignes if isinstance(lignes, list) else []:
        sortie.append({champ: _chemin(ligne, correspondance.get(champ, champ))
                       for champ in ("titre", "auteur", "url", "image", "date", "genre", "id")})
    return sortie


def _analyser_opds(texte: str) -> list:
    sortie = []
    for entree in lire_xml(texte, forbid_dtd=True).iter(f"{_ATOM}entry"):
        lien = next((l.get("href") for l in entree.findall(f"{_ATOM}link")
                     if "acquisition" in (l.get("rel") or "")), None) or \
            next((l.get("href") for l in entree.findall(f"{_ATOM}link")), None)
        image = next((l.get("href") for l in entree.findall(f"{_ATOM}link") if "image" in (l.get("rel") or "")), None)
        sortie.append({"titre": entree.findtext(f"{_ATOM}title"),
                       "auteur": entree.findtext(f"{_ATOM}author/{_ATOM}name"),
                       "url": lien, "image": image,
                       "date": entree.findtext(f"{_DC}date") or entree.findtext(f"{_ATOM}published"),
                       "genre": next((c.get("label") or c.get("term") for c in entree.findall(f"{_ATOM}category")), None),
                       "id": entree.findtext(f"{_ATOM}id")})
    return sortie


def _analyser_sru(texte: str) -> list:
    sortie = []
    for noeud in lire_xml(texte, forbid_dtd=True).iter():
        if not noeud.tag.endswith("}recordData") and noeud.tag != "recordData":
            continue
        lire = lambda nom: noeud.findtext(f".//{_DC}{nom}")
        sortie.append({"titre": lire("title"), "auteur": lire("creator"), "url": lire("identifier"), "image": None,
                       "date": lire("date"), "genre": lire("subject"), "id": lire("identifier")})
    return sortie


def _interroger(connecteur: dict, q: str, maximum: int) -> list:
    adresse = (connecteur["url_recherche"].replace("{q}", quote(q)).replace("{max}", str(maximum))
               .replace("{cle}", quote(secret_box.decrypt(connecteur["cle_acces"]) if connecteur.get("cle_acces") else "")))
    texte = sortie_http.lire(adresse, delai=int(connecteur.get("delai_secondes") or 5))
    if connecteur["protocole"] == "opds":
        lignes = _analyser_opds(texte)
    elif connecteur["protocole"] == "sru":
        lignes = _analyser_sru(texte)
    else:
        lignes = _analyser_json(texte, json.loads(connecteur.get("correspondance") or "{}"))
    sortie = []
    for ligne in lignes[:maximum]:
        url = ligne.get("url")
        # Une réponse tierce ne doit pas glisser un lien actif dans la page du lecteur.
        if not ligne.get("titre") or (url and not str(url).lower().startswith(("https://", "http://"))):
            continue
        image = ligne.get("image")
        sortie.append({**ligne, "image": image if image and str(image).lower().startswith("https://") else None,
                       "connecteur_id": connecteur["id"], "connecteur": connecteur["nom"],
                       "logo_url": connecteur.get("logo_url"),
                       "acces_authentifie": connecteur["mode_authentification"] != "aucune"})
    return sortie


@public_router.get("/ressources-numeriques/recherche", summary="Recherche fédérée dans les ressources numériques",
                   description="Interroge en parallèle les connecteurs actifs ; un fournisseur muet n'empêche pas les autres de répondre.")
def federee(q: str = Query("", max_length=200), maximum: int = Query(10, ge=1, le=30), genre: Optional[str] = None,
            conn=Depends(get_db), _rl=_federee_rl):
    q = q.strip()
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM connecteurs_numeriques WHERE actif=1 ORDER BY ordre, id")
    connecteurs = cur.fetchall()
    cur.close()
    if len(q) < 2 or not connecteurs:
        return {"actif": bool(connecteurs), "resultats": [], "sources": [], "en_echec": []}
    resultats, sources, en_echec = [], [], []
    with ThreadPoolExecutor(max_workers=min(8, len(connecteurs))) as equipe:
        travaux = {equipe.submit(_interroger, c, q, maximum): c for c in connecteurs}
        for travail in as_completed(travaux):
            connecteur = travaux[travail]
            try:
                resultats += travail.result()
                sources.append({"nom": connecteur["nom"], "logo_url": connecteur.get("logo_url")})
            except Exception:
                en_echec.append(connecteur["nom"])
    if genre:
        resultats = [r for r in resultats if genre.lower() in str(r.get("genre") or "").lower()]
    return {"actif": True, "resultats": resultats, "sources": sources, "en_echec": en_echec}


@public_router.get("/ressources-numeriques/connecteurs", summary="Connecteurs proposés, avec leur état")
def connecteurs_publics(conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, nom, logo_url, etat_deploiement FROM connecteurs_numeriques WHERE actif=1 ORDER BY ordre, id")
    lignes = cur.fetchall()
    cur.close()
    return lignes


@public_router.get("/ressources-numeriques/{connecteur_id}/acces", summary="Adresse d'accès du lecteur connecté à une ressource",
                   description="Évite une seconde identification : l'adresse porte selon le réglage le numéro de carte, "
                               "une signature à durée courte, ou renvoie vers la ressource raccordée au serveur CAS.")
def acces(connecteur_id: int, cible: str = Query("", max_length=1000), patron=Depends(get_current_patron), conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM connecteurs_numeriques WHERE id=%s AND actif=1", (connecteur_id,))
    connecteur = cur.fetchone()
    cur.close()
    if not connecteur:
        raise HTTPException(404, "Ressource introuvable")
    if cible and not cible.lower().startswith(("https://", "http://")):
        raise HTTPException(400, "Adresse de ressource invalide.")
    mode = connecteur["mode_authentification"]
    modele = connecteur.get("url_acces_modele")
    if mode in ("aucune", "cas") or not modele:
        if not cible:
            raise HTTPException(400, "Aucune adresse d'accès n'est réglée pour cette ressource.")
        return {"url": cible, "mode": mode}
    carte = patron.get("numero") or ""
    horodatage = str(int(time.time()))
    signature = ""
    if mode == "url_signee":
        secret = secret_box.decrypt(connecteur["secret_partage"]) if connecteur.get("secret_partage") else ""
        if not secret:
            raise HTTPException(400, "Le secret partagé de cette ressource n'est pas réglé.")
        signature = hmac.new(secret.encode(), f"{carte}|{horodatage}".encode(), hashlib.sha256).hexdigest()
    url = (modele.replace("{carte}", quote(carte)).replace("{horodatage}", horodatage)
           .replace("{signature}", signature).replace("{cible}", quote(cible, safe="")))
    return {"url": url, "mode": mode}


# ── Administration ───────────────────────────────────────────────────────────

class ConnecteurIn(BaseModel):
    nom: str
    protocole: str = "json"
    url_recherche: str
    logo_url: Optional[str] = None
    correspondance: Optional[str] = None
    mode_authentification: str = "aucune"
    url_acces_modele: Optional[str] = None
    secret_partage: Optional[str] = None
    cle_acces: Optional[str] = None
    etat_deploiement: str = "inclus"
    delai_secondes: int = 5
    ordre: int = 0
    actif: bool = False


def _controler(body: ConnecteurIn):
    if not body.nom.strip():
        raise HTTPException(400, "Le nom est obligatoire.")
    if body.protocole not in PROTOCOLES:
        raise HTTPException(400, "Protocole inconnu.")
    if body.mode_authentification not in MODES:
        raise HTTPException(400, "Mode d'authentification inconnu.")
    if body.etat_deploiement not in ETATS:
        raise HTTPException(400, "État de déploiement inconnu.")
    if "{q}" not in body.url_recherche:
        raise HTTPException(400, "L'adresse de recherche doit contenir {q}.")
    try:
        sortie_http.verifier_adresse(body.url_recherche.replace("{q}", "a").replace("{max}", "1").replace("{cle}", "a"),
                                     resolution_exigee=False)
    except sortie_http.AdresseRefusee as refus:
        raise HTTPException(400, str(refus))
    if body.url_acces_modele and urlparse(body.url_acces_modele).scheme not in ("https", "http"):
        raise HTTPException(400, "Le modèle d'accès doit être une adresse web.")
    if body.protocole == "json" and body.correspondance:
        try:
            json.loads(body.correspondance)
        except ValueError:
            raise HTTPException(400, "La correspondance doit être un objet JSON.")


def _secret(valeur, actuel=None):
    if valeur == MASQUE:
        return actuel
    return secret_box.encrypt(valeur) if valeur else None


def _vue(ligne: dict) -> dict:
    ligne = {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in ligne.items()}
    for cle in ("secret_partage", "cle_acces"):
        ligne[cle] = MASQUE if ligne.get(cle) else ""
    return ligne


_gestion = Depends(require_module_admin("site_public"))


@admin_router.get("")
def lister(conn=Depends(get_db), _=_gestion):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM connecteurs_numeriques ORDER BY ordre, id")
    lignes = [_vue(l) for l in cur.fetchall()]
    cur.close()
    return lignes


@admin_router.post("", status_code=201)
def creer(body: ConnecteurIn, conn=Depends(get_db), _=_gestion):
    _controler(body)
    cur = conn.cursor()
    cur.execute("""INSERT INTO connecteurs_numeriques (nom, protocole, url_recherche, logo_url, correspondance,
                       mode_authentification, url_acces_modele, secret_partage, cle_acces, etat_deploiement,
                       delai_secondes, ordre, actif) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (body.nom.strip(), body.protocole, body.url_recherche, body.logo_url or None, body.correspondance or None,
                 body.mode_authentification, body.url_acces_modele or None, _secret(body.secret_partage),
                 _secret(body.cle_acces), body.etat_deploiement, body.delai_secondes, body.ordre, int(body.actif)))
    identifiant = cur.lastrowid
    conn.commit(); cur.close()
    return {"id": identifiant}


@admin_router.put("/{connecteur_id}")
def modifier(connecteur_id: int, body: ConnecteurIn, conn=Depends(get_db), _=_gestion):
    _controler(body)
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT secret_partage, cle_acces FROM connecteurs_numeriques WHERE id=%s", (connecteur_id,))
    actuel = cur.fetchone()
    if not actuel:
        cur.close(); raise HTTPException(404, "Connecteur introuvable")
    cur.execute("""UPDATE connecteurs_numeriques SET nom=%s, protocole=%s, url_recherche=%s, logo_url=%s, correspondance=%s,
                       mode_authentification=%s, url_acces_modele=%s, secret_partage=%s, cle_acces=%s, etat_deploiement=%s,
                       delai_secondes=%s, ordre=%s, actif=%s WHERE id=%s""",
                (body.nom.strip(), body.protocole, body.url_recherche, body.logo_url or None, body.correspondance or None,
                 body.mode_authentification, body.url_acces_modele or None,
                 _secret(body.secret_partage, actuel["secret_partage"]), _secret(body.cle_acces, actuel["cle_acces"]),
                 body.etat_deploiement, body.delai_secondes, body.ordre, int(body.actif), connecteur_id))
    conn.commit(); cur.close()
    return {"ok": True}


@admin_router.delete("/{connecteur_id}", status_code=204)
def supprimer(connecteur_id: int, conn=Depends(get_db), _=_gestion):
    cur = conn.cursor()
    cur.execute("DELETE FROM connecteurs_numeriques WHERE id=%s", (connecteur_id,))
    conn.commit(); cur.close()


@admin_router.post("/{connecteur_id}/essai", summary="Interroger un connecteur et rendre ce qu'il répond")
def essayer(connecteur_id: int, q: str = Query("a", max_length=200), conn=Depends(get_db), _=_gestion):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM connecteurs_numeriques WHERE id=%s", (connecteur_id,))
    connecteur = cur.fetchone()
    if not connecteur:
        cur.close(); raise HTTPException(404, "Connecteur introuvable")
    try:
        lignes = _interroger(connecteur, q, 5)
        bilan = {"ok": True, "nombre": len(lignes), "exemples": lignes[:3]}
        trace = f"{len(lignes)} résultat(s)"
    except Exception as souci:
        bilan = {"ok": False, "erreur": type(souci).__name__}
        trace = f"Échec : {type(souci).__name__}"
    cur.execute("UPDATE connecteurs_numeriques SET dernier_essai=NOW(), dernier_resultat=%s WHERE id=%s", (trace, connecteur_id))
    conn.commit(); cur.close()
    return bilan
