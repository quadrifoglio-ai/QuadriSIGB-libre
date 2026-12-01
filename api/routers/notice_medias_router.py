"""Médias d'une notice : vidéos, bandes-annonces, extraits, saisis ou rapatriés d'une source réglée.

Une source est un service que la bibliothèque déclare à l'écran : un modèle d'adresse et la
correspondance de sa réponse JSON. Le produit ne contient ni adresse ni clé de service tiers.
"""
from __future__ import annotations

import json
import logging
import re
from typing import Optional
from urllib.parse import quote, urlparse

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

import secret_box
from auth import get_current_user, require_module_admin
from db import get_db
from routers.connecteurs_numeriques_router import _chemin
from services import enrichment, perimetre, sortie_http

router = APIRouter(prefix="/api/notices", tags=["notices"])
sources_router = APIRouter(prefix="/api/admin/portail/medias-sources", tags=["portail-administration"])
public_router = APIRouter(prefix="/api/public", tags=["public"])

logger = logging.getLogger("notice_medias")
MASQUE = "********"
_NOM_ENTETE = re.compile(r"^[A-Za-z0-9-]{1,80}$")
_VIDEO = re.compile(r"\.(?:mp4|webm|ogv)(?:\?.*)?$", re.I)
_AUDIO = re.compile(r"\.(?:mp3|ogg|oga|m4a|wav)(?:\?.*)?$", re.I)


class MediaIn(BaseModel):
    nature: str
    url: str
    titre: Optional[str] = None
    visible: bool = True
    ordre: int = 0


class SourceIn(BaseModel):
    libelle: str
    url_modele: str
    cle_acces: Optional[str] = None
    cle_entete: Optional[str] = None
    chemin_liste: Optional[str] = None
    champ_url: str = "url"
    champ_titre: Optional[str] = None
    champ_nature: Optional[str] = None
    nature_defaut: str = "video"
    delai_secondes: int = 6
    actif: bool = True


class RapatrierIn(BaseModel):
    source_id: Optional[int] = None


def _adresse_valide(url: str) -> str:
    """Seules les adresses web passent : ni script, ni fichier local."""
    adresse = (url or "").strip()
    morceaux = urlparse(adresse)
    if morceaux.scheme not in ("http", "https") or not morceaux.netloc or len(adresse) > 1000:
        raise HTTPException(422, "L'adresse du média doit commencer par http:// ou https://.")
    return adresse


def _natures(cur, actives=True) -> dict:
    cur.execute("SELECT code, libelle FROM notice_media_natures" + (" WHERE actif=1" if actives else "") + " ORDER BY ordre, code")
    return {ligne["code"]: ligne["libelle"] for ligne in cur.fetchall()}


def _notice_existe(cur, notice_id: int) -> None:
    cur.execute("SELECT 1 AS present FROM notices WHERE id=%s", (notice_id,))
    if not cur.fetchone():
        raise HTTPException(404, "Notice introuvable")


def _presenter(ligne: dict, natures: dict) -> dict:
    """Dit au portail comment montrer le média : un cadre reconnu, un lecteur, ou un lien."""
    url = ligne["url"]
    video = enrichment.detect_video(url)
    forme, adresse = ("lien", url)
    if video:
        forme, adresse = "cadre", video["embed_url"]
    elif _VIDEO.search(url):
        forme = "video"
    elif _AUDIO.search(url):
        forme = "audio"
    return {"id": ligne["id"], "nature": ligne["nature"], "nature_libelle": natures.get(ligne["nature"], ligne["nature"]),
            "titre": ligne.get("titre"), "url": url, "forme": forme, "adresse": adresse,
            "fournisseur": video["provider"] if video else None}


def _meta_notice(cur, notice_id: int) -> dict:
    def valeur(code, sous):
        cur.execute("""SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id
                       WHERE z.notice_id=%s AND z.code=%s AND sz.code=%s LIMIT 1""", (notice_id, code, sous))
        ligne = cur.fetchone()
        return (ligne["valeur"] or "") if ligne else ""
    return {"isbn": valeur("010", "a").replace("-", "").replace(" ", ""), "ean": valeur("073", "a").replace(" ", ""),
            "titre": valeur("200", "a"), "auteur": valeur("700", "a") or valeur("200", "f")}


def _cle_de(source: dict) -> str:
    return secret_box.decrypt(source["cle_acces"]) if source.get("cle_acces") else ""


def _adresse_source(source: dict, meta: dict, cle: str) -> str:
    adresse = source["url_modele"]
    for nom, valeur in {**meta, "cle": cle}.items():
        adresse = adresse.replace("{" + nom + "}", quote(valeur or "", safe=""))
    return adresse


def _entetes_source(source: dict, cle: str) -> Optional[dict]:
    """La clé part par un en-tête quand la source le permet : elle reste hors de toute adresse."""
    return {source["cle_entete"]: cle} if source.get("cle_entete") and cle else None


def _message_d_erreur(erreur: Exception) -> str:
    """Message fixe pour l'écran. Le texte d'une exception peut citer l'adresse, donc la clé."""
    if isinstance(erreur, (TimeoutError, httpx.TimeoutException)):
        return "La source n'a pas répondu dans le délai réglé."
    if isinstance(erreur, httpx.HTTPStatusError):
        return f"La source a répondu par une erreur (code {erreur.response.status_code})."
    if isinstance(erreur, sortie_http.AdresseRefusee):
        return "L'adresse de cette source est refusée : elle doit désigner un serveur public en https."
    if isinstance(erreur, ValueError):
        return "La réponse de la source est illisible."
    return "La source n'a pas pu être interrogée."


def _masquer(texte: str, cle: str) -> str:
    """Retire la clé d'un texte destiné au journal, sous sa forme brute et sous sa forme d'adresse."""
    if cle:
        texte = texte.replace(cle, MASQUE).replace(quote(cle, safe=""), MASQUE)
    return re.sub(r"\?\S*", "?" + MASQUE, texte)


def analyser_reponse(texte: str, source: dict) -> list:
    """Transforme la réponse JSON d'une source en médias, selon sa correspondance."""
    donnees = json.loads(texte)
    lignes = _chemin(donnees, source["chemin_liste"]) if source.get("chemin_liste") else donnees
    if isinstance(lignes, dict):
        lignes = [lignes]
    sortie = []
    for ligne in lignes if isinstance(lignes, list) else []:
        url = _chemin(ligne, source["champ_url"])
        if not isinstance(url, str) or urlparse(url).scheme not in ("http", "https"):
            continue
        titre = _chemin(ligne, source["champ_titre"]) if source.get("champ_titre") else None
        nature = _chemin(ligne, source["champ_nature"]) if source.get("champ_nature") else None
        sortie.append({"url": url[:1000], "titre": str(titre)[:300] if titre else None, "nature": str(nature) if nature else None})
    return sortie


def _rapatrier(conn, notice_id: int, source: dict) -> dict:
    cur = conn.cursor(dictionary=True)
    meta = _meta_notice(cur, notice_id)
    natures = _natures(cur)
    if "{isbn}" in source["url_modele"] and not meta["isbn"] and "{ean}" not in source["url_modele"] and "{titre}" not in source["url_modele"]:
        cur.close()
        return {"source": source["libelle"], "ok": False, "erreur": "Cette notice ne porte pas d'ISBN.", "ajoutes": 0, "connus": 0}
    cle = ""
    try:
        cle = _cle_de(source)
        texte = sortie_http.lire(_adresse_source(source, meta, cle), delai=int(source.get("delai_secondes") or 6),
                                 entetes=_entetes_source(source, cle))
        trouves = analyser_reponse(texte, source)
    except Exception as erreur:
        cur.close()
        logger.warning("Source de médias %s : %s, %s", source["id"], type(erreur).__name__, _masquer(str(erreur), cle))
        return {"source": source["libelle"], "ok": False, "erreur": _message_d_erreur(erreur), "ajoutes": 0, "connus": 0}
    ajoutes = connus = 0
    for media in trouves:
        nature = media["nature"] if media["nature"] in natures else source["nature_defaut"]
        cur.execute("""INSERT IGNORE INTO notice_medias (notice_id, nature, titre, url, source_id) VALUES (%s,%s,%s,%s,%s)""",
                    (notice_id, nature, media["titre"], media["url"], source["id"]))
        if cur.rowcount:
            ajoutes += 1
        else:
            connus += 1
    conn.commit()
    cur.close()
    return {"source": source["libelle"], "ok": True, "ajoutes": ajoutes, "connus": connus}


# ── Médias d'une notice ──────────────────────────────────────────────────────

@router.get("/{notice_id}/medias", summary="Médias de la notice, visibles ou non")
def lister_medias(notice_id: int, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    natures = _natures(cur, actives=False)
    cur.execute("""SELECT m.*, s.libelle AS source_libelle FROM notice_medias m LEFT JOIN notice_media_sources s ON s.id=m.source_id
                   WHERE m.notice_id=%s ORDER BY m.ordre, m.id""", (notice_id,))
    lignes = cur.fetchall()
    cur.close()
    return [{**_presenter(l, natures), "visible": bool(l["visible"]), "ordre": l["ordre"], "source_libelle": l["source_libelle"]} for l in lignes]


@router.get("/medias/natures", summary="Natures de média proposées à la saisie")
def lister_natures(conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    natures = _natures(cur)
    cur.close()
    return [{"code": code, "libelle": libelle} for code, libelle in natures.items()]


@router.post("/{notice_id}/medias", status_code=201, summary="Ajouter un média à la notice")
def ajouter_media(notice_id: int, body: MediaIn, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    adresse = _adresse_valide(body.url)
    cur = conn.cursor(dictionary=True)
    _notice_existe(cur, notice_id)
    if body.nature not in _natures(cur):
        cur.close(); raise HTTPException(422, "Nature de média inconnue")
    cur.execute("SELECT 1 AS present FROM notice_medias WHERE notice_id=%s AND url=%s", (notice_id, adresse))
    if cur.fetchone():
        cur.close(); raise HTTPException(409, "Cette notice porte déjà ce média.")
    cur.execute("INSERT INTO notice_medias (notice_id, nature, titre, url, visible, ordre) VALUES (%s,%s,%s,%s,%s,%s)",
                (notice_id, body.nature, (body.titre or "").strip()[:300] or None, adresse, int(body.visible), body.ordre))
    identifiant = cur.lastrowid
    conn.commit()
    cur.close()
    return {"id": identifiant}


@router.put("/{notice_id}/medias/{media_id}", summary="Modifier un média de la notice")
def modifier_media(notice_id: int, media_id: int, body: MediaIn, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    adresse = _adresse_valide(body.url)
    cur = conn.cursor(dictionary=True)
    if body.nature not in _natures(cur, actives=False):
        cur.close(); raise HTTPException(422, "Nature de média inconnue")
    cur.execute("SELECT 1 AS present FROM notice_medias WHERE id=%s AND notice_id=%s", (media_id, notice_id))
    if not cur.fetchone():
        cur.close(); raise HTTPException(404, "Média introuvable")
    cur.execute("SELECT 1 AS present FROM notice_medias WHERE notice_id=%s AND url=%s AND id<>%s", (notice_id, adresse, media_id))
    if cur.fetchone():
        cur.close(); raise HTTPException(409, "Cette notice porte déjà ce média.")
    cur.execute("UPDATE notice_medias SET nature=%s, titre=%s, url=%s, visible=%s, ordre=%s WHERE id=%s",
                (body.nature, (body.titre or "").strip()[:300] or None, adresse, int(body.visible), body.ordre, media_id))
    conn.commit()
    cur.close()
    return {"ok": True}


@router.delete("/{notice_id}/medias/{media_id}", summary="Retirer un média de la notice")
def retirer_media(notice_id: int, media_id: int, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor()
    cur.execute("DELETE FROM notice_medias WHERE id=%s AND notice_id=%s", (media_id, notice_id))
    conn.commit()
    cur.close()
    return {"ok": True}


@router.post("/{notice_id}/medias/rapatrier", summary="Rapatrier les médias depuis les sources actives",
             description="Un média déjà présent reste tel quel ; une source muette n'empêche pas les autres de répondre.")
def rapatrier_medias(notice_id: int, body: RapatrierIn, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor(dictionary=True)
    _notice_existe(cur, notice_id)
    if body.source_id:
        cur.execute("SELECT * FROM notice_media_sources WHERE id=%s", (body.source_id,))
    else:
        cur.execute("SELECT * FROM notice_media_sources WHERE actif=1 ORDER BY id")
    sources = cur.fetchall()
    cur.close()
    if not sources:
        raise HTTPException(409, "Aucune source active : déclarez-en une dans Réglages du portail, Raccordements.")
    return {"resultats": [_rapatrier(conn, notice_id, source) for source in sources]}


# ── Sources ──────────────────────────────────────────────────────────────────

def _source_sans_secret(ligne: dict) -> dict:
    sortie = {k: v for k, v in ligne.items() if k not in ("cle_acces", "created_at")}
    sortie["cle_acces"] = MASQUE if ligne.get("cle_acces") else ""
    sortie["actif"] = bool(ligne["actif"])
    return sortie


def _controler_source(cur, body: SourceIn) -> None:
    if not body.libelle.strip():
        raise HTTPException(422, "Nommez la source.")
    if not body.url_modele.lower().startswith("https://"):
        raise HTTPException(422, "Le modèle d'adresse doit commencer par https://.")
    if not re.search(r"\{(?:isbn|ean|titre|auteur)\}", body.url_modele):
        raise HTTPException(422, "Le modèle d'adresse doit porter au moins {isbn}, {ean}, {titre} ou {auteur}.")
    if body.cle_entete and not _NOM_ENTETE.match(body.cle_entete):
        raise HTTPException(422, "Le nom de l'en-tête s'écrit en lettres, chiffres et tirets.")
    if body.cle_entete and "{cle}" in body.url_modele:
        raise HTTPException(422, "La clé part par l'en-tête : retirez {cle} du modèle d'adresse.")
    if not body.champ_url.strip():
        raise HTTPException(422, "Indiquez le champ qui porte l'adresse du média.")
    if body.nature_defaut not in _natures(cur):
        raise HTTPException(422, "Nature de média inconnue")
    if not 1 <= body.delai_secondes <= 30:
        raise HTTPException(422, "Le délai se compte de 1 à 30 secondes.")


@sources_router.get("", summary="Sources de médias")
def lister_sources(conn=Depends(get_db), _=Depends(require_module_admin("site_public"))):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM notice_media_sources ORDER BY libelle")
    lignes = [_source_sans_secret(l) for l in cur.fetchall()]
    cur.close()
    return lignes


@sources_router.post("", status_code=201, summary="Déclarer une source de médias")
def creer_source(body: SourceIn, conn=Depends(get_db), user=Depends(require_module_admin("site_public"))):
    if perimetre.sites_du_compte(conn, user) is not None:
        raise HTTPException(403, "Cette opération s'effectue à l'échelle du réseau")
    cur = conn.cursor(dictionary=True)
    _controler_source(cur, body)
    cle = secret_box.encrypt(body.cle_acces) if body.cle_acces and body.cle_acces != MASQUE else None
    cur.execute("""INSERT INTO notice_media_sources (libelle, url_modele, cle_acces, cle_entete, chemin_liste, champ_url, champ_titre, champ_nature, nature_defaut, delai_secondes, actif)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (body.libelle.strip(), body.url_modele.strip(), cle, body.cle_entete or None, body.chemin_liste or None, body.champ_url.strip(), body.champ_titre or None,
                 body.champ_nature or None, body.nature_defaut, body.delai_secondes, int(body.actif)))
    identifiant = cur.lastrowid
    conn.commit()
    cur.close()
    return {"id": identifiant}


@sources_router.put("/{source_id}", summary="Modifier une source de médias")
def modifier_source(source_id: int, body: SourceIn, conn=Depends(get_db), _=Depends(require_module_admin("site_public"))):
    cur = conn.cursor(dictionary=True)
    _controler_source(cur, body)
    cur.execute("SELECT cle_acces, url_modele FROM notice_media_sources WHERE id=%s", (source_id,))
    ligne = cur.fetchone()
    if not ligne:
        cur.close(); raise HTTPException(404, "Source introuvable")
    # Une clé enregistrée ne part jamais vers une adresse que son auteur n'a pas vue : elle se ressaisit.
    if ligne["cle_acces"] and body.url_modele.strip() != (ligne["url_modele"] or "") and body.cle_acces == MASQUE:
        cur.close(); raise HTTPException(422, "L'adresse de la source change : ressaisissez sa clé d'accès.")
    # Le masque renvoyé par le formulaire garde la clé en place ; un champ vide la retire.
    cle = ligne["cle_acces"] if body.cle_acces == MASQUE else (secret_box.encrypt(body.cle_acces) if body.cle_acces else None)
    cur.execute("""UPDATE notice_media_sources SET libelle=%s, url_modele=%s, cle_acces=%s, cle_entete=%s, chemin_liste=%s, champ_url=%s, champ_titre=%s,
                   champ_nature=%s, nature_defaut=%s, delai_secondes=%s, actif=%s WHERE id=%s""",
                (body.libelle.strip(), body.url_modele.strip(), cle, body.cle_entete or None, body.chemin_liste or None, body.champ_url.strip(), body.champ_titre or None,
                 body.champ_nature or None, body.nature_defaut, body.delai_secondes, int(body.actif), source_id))
    conn.commit()
    cur.close()
    return {"ok": True}


@sources_router.delete("/{source_id}", summary="Retirer une source ; ses médias restent sur les notices")
def retirer_source(source_id: int, conn=Depends(get_db), _=Depends(require_module_admin("site_public"))):
    cur = conn.cursor()
    cur.execute("UPDATE notice_medias SET source_id=NULL WHERE source_id=%s", (source_id,))
    cur.execute("DELETE FROM notice_media_sources WHERE id=%s", (source_id,))
    conn.commit()
    cur.close()
    return {"ok": True}


# ── Portail ──────────────────────────────────────────────────────────────────

@public_router.get("/notices/{notice_id}/medias", summary="Vidéos, bandes-annonces et extraits d'une notice publiée")
def medias_publics(notice_id: int, conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT 1 AS present FROM notices WHERE id=%s AND statut='valide'", (notice_id,))
    if not cur.fetchone():
        cur.close(); raise HTTPException(404, "Notice introuvable")
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='notice_medias_actif'")
    reglage = cur.fetchone()
    if reglage and reglage["valeur"] == "0":
        cur.close()
        return []
    natures = _natures(cur)
    cur.execute("SELECT id, nature, titre, url FROM notice_medias WHERE notice_id=%s AND visible=1 ORDER BY ordre, id", (notice_id,))
    lignes = cur.fetchall()
    cur.close()
    return [_presenter(l, natures) for l in lignes if l["nature"] in natures]
