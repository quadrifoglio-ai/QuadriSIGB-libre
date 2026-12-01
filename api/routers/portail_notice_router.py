"""Enrichissement d'une notice sur le portail : documents similaires, associations, coups de cœur, liens externes."""
from typing import Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

import search_sync
from auth import get_current_user, require_module_admin
from db import get_db
from routers.opac import _guillemets_filtre

public_router = APIRouter(prefix="/api/public", tags=["public"])
admin_router = APIRouter(prefix="/api/admin/portail", tags=["portail-administration"])

_TITRE = ("(SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id "
          "WHERE z.notice_id={c} AND z.code='200' AND sz.code='a' ORDER BY z.position LIMIT 1)")


def _valeurs(cur, notice_id, zone, sous_zones=("a",)) -> list:
    marques = ",".join(["%s"] * len(sous_zones))
    cur.execute(f"""SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id
                    WHERE z.notice_id=%s AND z.code=%s AND sz.code IN ({marques}) ORDER BY z.position, sz.position""",
                (notice_id, zone, *sous_zones))
    return [r["valeur"] for r in cur.fetchall() if r["valeur"]]


def _carte(hit) -> dict:
    titre = hit.get("titre")
    return {"id": hit["id"], "titre": titre[0] if isinstance(titre, list) else titre,
            "auteur": hit.get("auteur"), "isbn": hit.get("isbn"), "type_doc": hit.get("type_doc")}


def _recherche(filtre_ou_q, exclus, limite, q="") -> list:
    try:
        trouves = search_sync.get_index().search(q, {
            "filter": filtre_ou_q, "limit": limite + len(exclus),
            "attributesToRetrieve": ["id", "titre", "auteur", "isbn", "type_doc"]}).get("hits", [])
    except Exception:
        return []
    return [_carte(h) for h in trouves if h["id"] not in exclus][:limite]


@public_router.get("/notices/{notice_id}/similaires", summary="Documents similaires à une notice",
                   description="Associations posées par les bibliothécaires, version numérique du même titre, "
                               "autres titres du même auteur, même thématique.")
def similaires(notice_id: int, limit: int = Query(6, ge=1, le=20), conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, type_doc FROM notices WHERE id=%s AND statut='valide'", (notice_id,))
    if not cur.fetchone():
        cur.close(); raise HTTPException(404, "Notice introuvable")

    # L'association manuelle vaut dans les deux sens : le lien se lit depuis chaque document.
    cur.execute(f"""SELECT n.id, n.type_doc, a.libelle, {_TITRE.format(c='n.id')} AS titre
                    FROM notice_associations a
                    JOIN notices n ON n.id = IF(a.notice_id=%s, a.notice_liee_id, a.notice_id)
                    WHERE (a.notice_id=%s OR a.notice_liee_id=%s) AND n.statut='valide'
                    ORDER BY a.ordre, a.id""", (notice_id, notice_id, notice_id))
    associes = cur.fetchall()
    exclus = {notice_id} | {a["id"] for a in associes}

    titre = (_valeurs(cur, notice_id, "200") or [None])[0]
    auteurs = _valeurs(cur, notice_id, "700") + _valeurs(cur, notice_id, "710")
    sujets = _valeurs(cur, notice_id, "606")[:3]

    # Version numérique : un même titre porté par une notice numérique.
    numeriques = []
    if titre:
        numeriques = [h for h in _recherche(
            'statut = "valide" AND type_doc IN ["numerique","ressource_electronique"]', exclus, limit, q=titre)
            if (h["titre"] or "").strip().lower() == titre.strip().lower()]
        exclus |= {h["id"] for h in numeriques}

    meme_auteur = []
    if auteurs:
        cur.execute("""SELECT DISTINCT z.notice_id FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id
                       JOIN notices n ON n.id=z.notice_id
                       WHERE z.code IN ('700','710') AND sz.code='a' AND sz.valeur=%s AND n.statut='valide'
                         AND z.notice_id<>%s LIMIT %s""", (auteurs[0], notice_id, limit + len(exclus)))
        ids = [r["notice_id"] for r in cur.fetchall() if r["notice_id"] not in exclus][:limit]
        meme_auteur = _cartes_base(cur, ids)
        exclus |= set(ids)

    meme_theme = []
    if sujets:
        marques = ",".join(["%s"] * len(sujets))
        cur.execute(f"""SELECT z.notice_id, COUNT(*) AS communs FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id
                        JOIN notices n ON n.id=z.notice_id
                        WHERE z.code='606' AND sz.code='a' AND sz.valeur IN ({marques}) AND n.statut='valide'
                          AND z.notice_id<>%s GROUP BY z.notice_id ORDER BY communs DESC, z.notice_id DESC LIMIT %s""",
                    (*sujets, notice_id, limit + len(exclus)))
        ids = [r["notice_id"] for r in cur.fetchall() if r["notice_id"] not in exclus][:limit]
        meme_theme = _cartes_base(cur, ids)
    cur.close()
    return {"associes": associes, "version_numerique": numeriques, "meme_auteur": meme_auteur,
            "meme_theme": meme_theme, "auteur": auteurs[0] if auteurs else None}


def _cartes_base(cur, ids) -> list:
    if not ids:
        return []
    marques = ",".join(["%s"] * len(ids))
    cur.execute(f"SELECT n.id, n.type_doc, {_TITRE.format(c='n.id')} AS titre FROM notices n WHERE n.id IN ({marques})", ids)
    lignes = {l["id"]: l for l in cur.fetchall()}
    return [lignes[i] for i in ids if i in lignes]


@public_router.get("/notices/{notice_id}/liens-externes", summary="Liens externes configurés pour une notice",
                   description="Liens construits depuis les modèles réglés par l'administrateur. Ni clé d'API ni appel "
                               "au service tiers : le lecteur suit le lien s'il le souhaite.")
def liens_externes(notice_id: int, conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT type_doc FROM notices WHERE id=%s AND statut='valide'", (notice_id,))
    notice = cur.fetchone()
    if not notice:
        cur.close(); raise HTTPException(404, "Notice introuvable")
    titre = (_valeurs(cur, notice_id, "200") or [""])[0]
    auteur = " ".join(reversed(_valeurs(cur, notice_id, "700", ("a", "b"))[:2])) or \
             (_valeurs(cur, notice_id, "200", ("f",)) or [""])[0]
    isbn = ((_valeurs(cur, notice_id, "010") or [""])[0]).replace("-", "").replace(" ", "")
    cur.execute("SELECT libelle, url_modele, types_doc FROM enrichissement_liens WHERE actif=1 ORDER BY ordre, id")
    modeles = cur.fetchall()
    cur.close()
    sortie = []
    for modele in modeles:
        types = {t.strip() for t in (modele["types_doc"] or "").split(",") if t.strip()}
        if types and notice["type_doc"] not in types:
            continue
        gabarit = modele["url_modele"]
        # Un modèle qui exige l'ISBN n'a pas de sens pour un document qui n'en porte pas.
        if "{isbn}" in gabarit and not isbn:
            continue
        url = (gabarit.replace("{titre_auteur}", quote(f"{titre} {auteur}".strip()))
               .replace("{titre}", quote(titre)).replace("{auteur}", quote(auteur)).replace("{isbn}", quote(isbn)))
        sortie.append({"libelle": modele["libelle"], "url": url})
    return sortie


# ── Administration depuis la fiche du document ───────────────────────────────

class AssociationIn(BaseModel):
    notice_liee_id: int
    libelle: Optional[str] = None


class CoupDeCoeurIn(BaseModel):
    texte: Optional[str] = None
    auteur: Optional[str] = None
    site_id: Optional[int] = None
    date_debut: Optional[str] = None
    date_fin: Optional[str] = None
    actif: bool = True


@admin_router.get("/notices/{notice_id}/mise-en-valeur", summary="Associations et coups de cœur d'une notice")
def mise_en_valeur(notice_id: int, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor(dictionary=True)
    cur.execute(f"""SELECT a.id, a.libelle, n.id AS notice_id, {_TITRE.format(c='n.id')} AS titre
                    FROM notice_associations a JOIN notices n ON n.id = IF(a.notice_id=%s, a.notice_liee_id, a.notice_id)
                    WHERE a.notice_id=%s OR a.notice_liee_id=%s ORDER BY a.ordre, a.id""",
                (notice_id, notice_id, notice_id))
    associations = cur.fetchall()
    cur.execute("SELECT id, texte, auteur, site_id, date_debut, date_fin, actif FROM notice_coups_de_coeur "
                "WHERE notice_id=%s ORDER BY id DESC", (notice_id,))
    coeurs = [{k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in l.items()} for l in cur.fetchall()]
    cur.close()
    return {"associations": associations, "coups_de_coeur": coeurs}


@admin_router.post("/notices/{notice_id}/associations", status_code=201)
def associer(notice_id: int, body: AssociationIn, conn=Depends(get_db), user=Depends(require_module_admin("catalogage"))):
    if body.notice_liee_id == notice_id:
        raise HTTPException(400, "Un document ne s'associe pas à lui-même.")
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM notices WHERE id IN (%s,%s)", (notice_id, body.notice_liee_id))
    if cur.fetchone()[0] != 2:
        cur.close(); raise HTTPException(404, "Notice introuvable")
    cur.execute("SELECT 1 FROM notice_associations WHERE (notice_id=%s AND notice_liee_id=%s) OR (notice_id=%s AND notice_liee_id=%s)",
                (notice_id, body.notice_liee_id, body.notice_liee_id, notice_id))
    if cur.fetchone():
        cur.close(); raise HTTPException(400, "Ces deux documents sont déjà associés.")
    cur.execute("INSERT INTO notice_associations (notice_id, notice_liee_id, libelle, created_by) VALUES (%s,%s,%s,%s)",
                (notice_id, body.notice_liee_id, body.libelle or None, user.get("login")))
    identifiant = cur.lastrowid
    conn.commit(); cur.close()
    return {"id": identifiant}


@admin_router.delete("/associations/{association_id}", status_code=204)
def dissocier(association_id: int, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor()
    cur.execute("DELETE FROM notice_associations WHERE id=%s", (association_id,))
    conn.commit(); cur.close()


@admin_router.post("/notices/{notice_id}/coups-de-coeur", status_code=201)
def ajouter_coeur(notice_id: int, body: CoupDeCoeurIn, conn=Depends(get_db), user=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor()
    cur.execute("SELECT id FROM notices WHERE id=%s", (notice_id,))
    if not cur.fetchone():
        cur.close(); raise HTTPException(404, "Notice introuvable")
    cur.execute("""INSERT INTO notice_coups_de_coeur (notice_id, texte, auteur, site_id, date_debut, date_fin, actif, created_by)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                (notice_id, body.texte, body.auteur, body.site_id, body.date_debut or None, body.date_fin or None,
                 int(body.actif), user.get("login")))
    identifiant = cur.lastrowid
    conn.commit(); cur.close()
    return {"id": identifiant}


@admin_router.put("/coups-de-coeur/{coeur_id}")
def modifier_coeur(coeur_id: int, body: CoupDeCoeurIn, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor()
    cur.execute("""UPDATE notice_coups_de_coeur SET texte=%s, auteur=%s, site_id=%s, date_debut=%s, date_fin=%s, actif=%s
                   WHERE id=%s""", (body.texte, body.auteur, body.site_id, body.date_debut or None, body.date_fin or None,
                                    int(body.actif), coeur_id))
    conn.commit(); cur.close()
    return {"ok": True}


@admin_router.delete("/coups-de-coeur/{coeur_id}", status_code=204)
def retirer_coeur(coeur_id: int, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor()
    cur.execute("DELETE FROM notice_coups_de_coeur WHERE id=%s", (coeur_id,))
    conn.commit(); cur.close()


@public_router.get("/coups-de-coeur", summary="Coups de cœur des bibliothécaires, pour le portail")
def coups_de_coeur(limit: int = Query(12, ge=1, le=50), site_id: Optional[int] = None, conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    clause = "AND (c.site_id=%s OR c.site_id IS NULL)" if site_id else ""
    cur.execute(f"""SELECT c.notice_id, c.texte, c.auteur, n.type_doc, {_TITRE.format(c='c.notice_id')} AS titre
                    FROM notice_coups_de_coeur c JOIN notices n ON n.id=c.notice_id
                    WHERE c.actif=1 AND n.statut='valide'
                      AND (c.date_debut IS NULL OR c.date_debut <= CURDATE())
                      AND (c.date_fin IS NULL OR c.date_fin >= CURDATE()) {clause}
                    ORDER BY c.id DESC LIMIT %s""", ((site_id, limit) if site_id else (limit,)))
    lignes = cur.fetchall()
    cur.close()
    return lignes
