"""Articles du portail, documents hébergés, habillages, gabarits et réglages."""
import mimetypes
import os
import re
import unicodedata
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel

import secret_box
from auth import get_current_user, require_module_admin
from db import get_db
from services.heure_locale import maintenant

admin_router = APIRouter(prefix="/api/admin/portail", tags=["portail-administration"])
documents_router = APIRouter(prefix="/api/admin/site-public", tags=["admin-site-public"])
public_router = APIRouter(prefix="/api/public", tags=["public"])

UPLOAD_DIR = "/app/uploads/blocs"
# Seuls ces formats peuvent être hébergés ; le réglage de l'administrateur restreint encore
# cette liste, sans jamais l'étendre : un format actif ne s'ouvre pas à l'écran.
EXTENSIONS_SURES = {"pdf", "doc", "docx", "odt", "xls", "xlsx", "ods", "ppt", "pptx", "odp", "txt", "csv",
                    "jpg", "jpeg", "png", "webp", "gif", "mp3", "mp4", "zip"}
EXTENSIONS_POLICE = {"woff2", "woff", "ttf", "otf"}


def _reglage(conn, cle, defaut=""):
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle=%s", (cle,))
    ligne = cur.fetchone()
    cur.close()
    return ligne[0] if ligne and ligne[0] is not None else defaut


def _a_droit(user, *modules) -> bool:
    if user.get("role") == "admin_general":
        return True
    droits = user.get("permissions") or {}
    return any(droits.get(m) for m in modules)


def redacteur(user=Depends(get_current_user)):
    if user.get("role") == "demo" or _a_droit(user, "site_public", "portail_redaction", "portail_validation"):
        return user
    raise HTTPException(403, "Droit de rédaction du portail requis")


def _peut_valider(user) -> bool:
    return _a_droit(user, "portail_validation")


def _slug(texte: str) -> str:
    plat = unicodedata.normalize("NFKD", texte or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", plat).strip("-")[:200] or "article"


def _slug_libre(cur, base: str, exclu: Optional[int] = None) -> str:
    candidat, rang = base, 1
    while True:
        cur.execute("SELECT id FROM portail_articles WHERE slug=%s", (candidat,))
        ligne = cur.fetchone()
        if not ligne or (exclu and (ligne[0] if not isinstance(ligne, dict) else ligne["id"]) == exclu):
            return candidat
        rang += 1
        candidat = f"{base}-{rang}"


def _serialiser(ligne: dict) -> dict:
    return {k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in ligne.items()}


def _etat_affiche(article: dict, instant) -> str:
    """Le statut enregistré, précisé par la date : publié à venir vaut planifié."""
    if article["statut"] != "publie":
        return article["statut"]
    if article.get("date_publication") and article["date_publication"] > instant:
        return "planifie"
    if article.get("date_fin") and article["date_fin"] < instant:
        return "expire"
    return "publie"


def _journal(conn, article_id, action, user, commentaire=None, titre=None, contenu=None):
    cur = conn.cursor()
    cur.execute("INSERT INTO portail_article_journal (article_id, action, commentaire, titre, contenu, user_id, user_login) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (article_id, action, commentaire, titre, contenu,
                 int(user["sub"]) if str(user.get("sub", "")).isdigit() else None, user.get("login")))
    cur.close()


def _charger(conn, article_id) -> dict:
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM portail_articles WHERE id=%s", (article_id,))
    article = cur.fetchone()
    cur.close()
    if not article:
        raise HTTPException(404, "Article introuvable")
    return article


class ArticleIn(BaseModel):
    titre: str
    chapo: Optional[str] = None
    contenu: Optional[str] = None
    image_une_url: Optional[str] = None
    image_une_alt: Optional[str] = None
    categorie_id: Optional[int] = None
    page_slug: Optional[str] = None
    site_id: Optional[int] = None
    centre_interet_id: Optional[int] = None
    date_publication: Optional[str] = None
    date_fin: Optional[str] = None


class DecisionIn(BaseModel):
    commentaire: Optional[str] = None
    date_publication: Optional[str] = None


@admin_router.get("/articles", summary="Articles du portail, filtrés par statut, catégorie, page ou bibliothèque")
def lister_articles(statut: Optional[str] = None, categorie_id: Optional[int] = None, page_slug: Optional[str] = None,
                    site_id: Optional[int] = None, q: Optional[str] = None,
                    conn=Depends(get_db), user=Depends(redacteur)):
    conditions, valeurs = ["1=1"], []
    if categorie_id:
        conditions.append("a.categorie_id=%s"); valeurs.append(categorie_id)
    if page_slug:
        conditions.append("a.page_slug=%s"); valeurs.append(page_slug)
    if site_id:
        conditions.append("a.site_id=%s"); valeurs.append(site_id)
    if q:
        conditions.append("a.titre LIKE %s"); valeurs.append(f"%{q}%")
    cur = conn.cursor(dictionary=True)
    cur.execute(f"""SELECT a.id, a.titre, a.slug, a.chapo, a.image_une_url, a.categorie_id, a.page_slug, a.site_id,
                           a.statut, a.date_publication, a.date_fin, a.auteur_login, a.publie_par, a.updated_at,
                           c.libelle AS categorie, s.nom AS site_nom
                    FROM portail_articles a
                    LEFT JOIN portail_article_categories c ON c.id=a.categorie_id
                    LEFT JOIN sites s ON s.id=a.site_id
                    WHERE {' AND '.join(conditions)} ORDER BY a.updated_at DESC LIMIT 500""", valeurs)
    lignes = cur.fetchall()
    cur.close()
    instant = maintenant(conn)
    sortie = []
    for ligne in lignes:
        ligne["etat"] = _etat_affiche(ligne, instant)
        if not statut or ligne["etat"] == statut:
            sortie.append(_serialiser(ligne))
    return {"articles": sortie, "peut_valider": _peut_valider(user),
            "validation_active": _reglage(conn, "articles_validation_active", "1") != "0"}


@admin_router.get("/articles/{article_id}")
def lire_article(article_id: int, conn=Depends(get_db), _=Depends(redacteur)):
    article = _charger(conn, article_id)
    article["etat"] = _etat_affiche(article, maintenant(conn))
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, action, commentaire, user_login, created_at FROM portail_article_journal "
                "WHERE article_id=%s ORDER BY id DESC", (article_id,))
    journal = [_serialiser(l) for l in cur.fetchall()]
    cur.close()
    return {**_serialiser(article), "journal": journal}


@admin_router.post("/articles", status_code=201)
def creer_article(body: ArticleIn, conn=Depends(get_db), user=Depends(redacteur)):
    if not body.titre.strip():
        raise HTTPException(400, "Le titre est obligatoire.")
    cur = conn.cursor()
    slug = _slug_libre(cur, _slug(body.titre))
    cur.execute("""INSERT INTO portail_articles (titre, slug, chapo, contenu, image_une_url, image_une_alt, categorie_id,
                       page_slug, site_id, centre_interet_id, date_publication, date_fin, auteur_id, auteur_login)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (body.titre.strip(), slug, body.chapo, body.contenu, body.image_une_url, body.image_une_alt,
                 body.categorie_id, body.page_slug or None, body.site_id, body.centre_interet_id,
                 body.date_publication or None, body.date_fin or None,
                 int(user["sub"]) if str(user.get("sub", "")).isdigit() else None, user.get("login")))
    identifiant = cur.lastrowid
    cur.close()
    _journal(conn, identifiant, "creation", user)
    conn.commit()
    return {"id": identifiant, "slug": slug}


@admin_router.put("/articles/{article_id}")
def modifier_article(article_id: int, body: ArticleIn, conn=Depends(get_db), user=Depends(redacteur)):
    article = _charger(conn, article_id)
    valideur = _peut_valider(user)
    auteur = article["auteur_login"] == user.get("login")
    validation = _reglage(conn, "articles_validation_active", "1") != "0"
    if not valideur:
        if article["statut"] == "publie" and validation:
            raise HTTPException(403, "Un article publié ne se corrige que par une personne habilitée à valider.")
        if article["statut"] == "a_valider":
            raise HTTPException(403, "Cet article attend sa validation : seule une personne habilitée peut le corriger.")
        if not auteur and not _a_droit(user, "site_public"):
            raise HTTPException(403, "Vous ne pouvez modifier que vos propres articles.")
    if not body.titre.strip():
        raise HTTPException(400, "Le titre est obligatoire.")
    # Toute correction garde la version précédente : l'auteur retrouve ce qui a changé.
    _journal(conn, article_id, "correction", user, titre=article["titre"], contenu=article["contenu"])
    if article["statut"] == "a_valider":
        # Le texte change : les validations déjà données portaient sur la version précédente.
        _journal(conn, article_id, "soumission", user, "Corrigé pendant la validation")
    cur = conn.cursor()
    cur.execute("""UPDATE portail_articles SET titre=%s, chapo=%s, contenu=%s, image_une_url=%s, image_une_alt=%s,
                       categorie_id=%s, page_slug=%s, site_id=%s, centre_interet_id=%s, date_publication=%s, date_fin=%s
                   WHERE id=%s""",
                (body.titre.strip(), body.chapo, body.contenu, body.image_une_url, body.image_une_alt, body.categorie_id,
                 body.page_slug or None, body.site_id, body.centre_interet_id,
                 body.date_publication or None, body.date_fin or None, article_id))
    conn.commit()
    cur.close()
    return {"ok": True}


def _changer_statut(conn, article_id, statut, publie_par=None, date_publication=None):
    cur = conn.cursor()
    if statut == "publie":
        cur.execute("UPDATE portail_articles SET statut='publie', publie_par=%s, "
                    "date_publication=COALESCE(%s, date_publication, %s) WHERE id=%s",
                    (publie_par, date_publication or None, maintenant(conn), article_id))
    else:
        cur.execute("UPDATE portail_articles SET statut=%s WHERE id=%s", (statut, article_id))
    cur.close()


@admin_router.post("/articles/{article_id}/soumettre", summary="Soumettre un article à la validation")
def soumettre(article_id: int, conn=Depends(get_db), user=Depends(redacteur)):
    article = _charger(conn, article_id)
    if article["statut"] not in ("brouillon", "refuse"):
        raise HTTPException(400, "Seul un brouillon ou un article refusé peut être soumis.")
    if not (article["contenu"] or "").strip():
        raise HTTPException(400, "L'article est vide.")
    _changer_statut(conn, article_id, "a_valider")
    _journal(conn, article_id, "soumission", user)
    conn.commit()
    return {"statut": "a_valider"}


@admin_router.post("/articles/{article_id}/valider", summary="Valider un article ; la dernière validation requise le publie")
def valider(article_id: int, body: DecisionIn, conn=Depends(get_db), user=Depends(redacteur)):
    if not _peut_valider(user):
        raise HTTPException(403, "Cette validation demande le droit « Validation des articles ».")
    article = _charger(conn, article_id)
    if article["statut"] != "a_valider":
        raise HTTPException(400, "Cet article n'attend pas de validation.")
    if article["auteur_login"] == user.get("login") and _reglage(conn, "articles_auteur_peut_valider", "0") != "1":
        raise HTTPException(403, "L'auteur d'un article ne peut pas le valider lui-même.")
    cur = conn.cursor()
    # Seules comptent les validations données depuis la dernière soumission.
    cur.execute("SELECT MAX(id) FROM portail_article_journal WHERE article_id=%s AND action='soumission'", (article_id,))
    depuis = cur.fetchone()[0] or 0
    cur.execute("SELECT user_login FROM portail_article_journal WHERE article_id=%s AND action='correction' "
                "ORDER BY id DESC LIMIT 1", (article_id,))
    derniere_correction = cur.fetchone()
    if (derniere_correction and derniere_correction[0] == user.get("login")
            and _reglage(conn, "articles_auteur_peut_valider", "0") != "1"):
        cur.close()
        raise HTTPException(403, "Vous avez corrigé ce texte : un autre valideur doit le relire.")
    cur.execute("SELECT COUNT(*) FROM portail_article_journal WHERE article_id=%s AND action='validation' "
                "AND id>%s AND user_login=%s", (article_id, depuis, user.get("login")))
    if cur.fetchone()[0]:
        cur.close()
        raise HTTPException(400, "Vous avez déjà validé cet article.")
    _journal(conn, article_id, "validation", user, body.commentaire)
    cur.execute("SELECT COUNT(DISTINCT user_login) FROM portail_article_journal WHERE article_id=%s "
                "AND action='validation' AND id>%s", (article_id, depuis))
    obtenues = cur.fetchone()[0]
    cur.close()
    try:
        requises = max(1, int(_reglage(conn, "articles_validation_nombre", "1")))
    except ValueError:
        requises = 1
    if obtenues >= requises:
        _changer_statut(conn, article_id, "publie", user.get("login"), body.date_publication)
        _journal(conn, article_id, "publication", user)
    conn.commit()
    return {"statut": _charger(conn, article_id)["statut"], "validations": obtenues, "requises": requises}


@admin_router.post("/articles/{article_id}/refuser", summary="Renvoyer un article à son auteur, avec un motif")
def refuser(article_id: int, body: DecisionIn, conn=Depends(get_db), user=Depends(redacteur)):
    if not _peut_valider(user):
        raise HTTPException(403, "Ce refus demande le droit « Validation des articles ».")
    if _charger(conn, article_id)["statut"] != "a_valider":
        raise HTTPException(400, "Cet article n'attend pas de validation.")
    if not (body.commentaire or "").strip():
        raise HTTPException(400, "Indiquez le motif du refus.")
    _changer_statut(conn, article_id, "refuse")
    _journal(conn, article_id, "refus", user, body.commentaire)
    conn.commit()
    return {"statut": "refuse"}


@admin_router.post("/articles/{article_id}/publier", summary="Publier sans circuit, lorsque la validation est coupée")
def publier(article_id: int, body: DecisionIn, conn=Depends(get_db), user=Depends(redacteur)):
    if _reglage(conn, "articles_validation_active", "1") != "0":
        raise HTTPException(403, "La validation est active : cet article doit passer par le circuit.")
    if not _a_droit(user, "site_public", "portail_validation"):
        raise HTTPException(403, "Droit de publication requis.")
    _charger(conn, article_id)
    _changer_statut(conn, article_id, "publie", user.get("login"), body.date_publication)
    _journal(conn, article_id, "publication", user)
    conn.commit()
    return {"statut": "publie"}


@admin_router.post("/articles/{article_id}/retirer", summary="Retirer un article du portail")
def retirer(article_id: int, conn=Depends(get_db), user=Depends(redacteur)):
    if not _a_droit(user, "site_public", "portail_validation"):
        raise HTTPException(403, "Droit de publication requis.")
    _charger(conn, article_id)
    _changer_statut(conn, article_id, "brouillon")
    _journal(conn, article_id, "retrait", user)
    conn.commit()
    return {"statut": "brouillon"}


@admin_router.delete("/articles/{article_id}", status_code=204)
def supprimer_article(article_id: int, conn=Depends(get_db), user=Depends(redacteur)):
    article = _charger(conn, article_id)
    if article["statut"] == "publie" and not _a_droit(user, "site_public", "portail_validation"):
        raise HTTPException(403, "Un article publié ne se supprime que par une personne habilitée.")
    if article["auteur_login"] != user.get("login") and not _a_droit(user, "site_public", "portail_validation"):
        raise HTTPException(403, "Vous ne pouvez supprimer que vos propres articles.")
    cur = conn.cursor()
    cur.execute("DELETE FROM portail_articles WHERE id=%s", (article_id,))
    conn.commit()
    cur.close()


# ── Lecture publique ─────────────────────────────────────────────────────────

_VISIBLE = "a.statut='publie' AND (a.date_publication IS NULL OR a.date_publication <= %s) " \
           "AND (a.date_fin IS NULL OR a.date_fin >= %s)"


@public_router.get("/articles", summary="Articles publiés")
def articles_publics(categorie_id: Optional[int] = None, site_id: Optional[int] = None, page_slug: Optional[str] = None,
                     centre_interet_id: Optional[int] = None, page: int = 1, limit: int = Query(12, le=50),
                     conn=Depends(get_db)):
    if _reglage(conn, "articles_actifs", "1") == "0":
        return {"articles": [], "total": 0}
    instant = maintenant(conn)
    conditions, valeurs = [_VISIBLE], [instant, instant]
    for colonne, valeur in (("a.categorie_id", categorie_id), ("a.site_id", site_id), ("a.page_slug", page_slug),
                            ("a.centre_interet_id", centre_interet_id)):
        if valeur:
            conditions.append(f"{colonne}=%s"); valeurs.append(valeur)
    clause = " AND ".join(conditions)
    cur = conn.cursor(dictionary=True)
    cur.execute(f"SELECT COUNT(*) AS n FROM portail_articles a WHERE {clause}", valeurs)
    total = cur.fetchone()["n"]
    cur.execute(f"""SELECT a.id, a.titre, a.slug, a.chapo, a.image_une_url, a.image_une_alt, a.date_publication,
                           c.libelle AS categorie, s.nom AS site_nom
                    FROM portail_articles a LEFT JOIN portail_article_categories c ON c.id=a.categorie_id
                    LEFT JOIN sites s ON s.id=a.site_id WHERE {clause}
                    ORDER BY a.date_publication DESC, a.id DESC LIMIT %s OFFSET %s""",
                valeurs + [limit, (max(1, page) - 1) * limit])
    lignes = [_serialiser(l) for l in cur.fetchall()]
    cur.close()
    return {"articles": lignes, "total": total}


@public_router.get("/articles/categories")
def categories_publiques(conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, libelle FROM portail_article_categories WHERE actif=1 ORDER BY ordre, libelle")
    lignes = cur.fetchall()
    cur.close()
    return lignes


@public_router.get("/articles/{slug}", summary="Un article publié")
def article_public(slug: str, conn=Depends(get_db)):
    instant = maintenant(conn)
    cur = conn.cursor(dictionary=True)
    cur.execute(f"""SELECT a.id, a.titre, a.slug, a.chapo, a.contenu, a.image_une_url, a.image_une_alt, a.date_publication,
                           a.site_id, c.libelle AS categorie, s.nom AS site_nom
                    FROM portail_articles a LEFT JOIN portail_article_categories c ON c.id=a.categorie_id
                    LEFT JOIN sites s ON s.id=a.site_id WHERE a.slug=%s AND {_VISIBLE}""", (slug, instant, instant))
    ligne = cur.fetchone()
    cur.close()
    if not ligne:
        raise HTTPException(404, "Article introuvable")
    return _serialiser(ligne)


# ── Documents hébergés ───────────────────────────────────────────────────────

def _enregistrer_fichier(file: UploadFile, plafond_octets: int, dossier: str, extension: str) -> tuple:
    os.makedirs(dossier, exist_ok=True)
    nom = f"{uuid.uuid4().hex}.{extension}"
    chemin = os.path.join(dossier, nom)
    taille = 0
    try:
        with open(chemin, "wb") as sortie:
            while True:
                morceau = file.file.read(1024 * 1024)
                if not morceau:
                    break
                taille += len(morceau)
                if plafond_octets and taille > plafond_octets:
                    raise HTTPException(413, f"Fichier trop volumineux : la limite est de {plafond_octets // (1024 * 1024)} Mo.")
                sortie.write(morceau)
    except HTTPException:
        os.remove(chemin)
        raise
    return nom, taille


@documents_router.post("/documents", status_code=201, summary="Héberger un document sur le portail")
def deposer_document(file: UploadFile = File(...), conn=Depends(get_db), user=Depends(redacteur)):
    nom_client = os.path.basename(file.filename or "")
    extension = nom_client.rsplit(".", 1)[-1].lower() if "." in nom_client else ""
    autorisees = {e.strip().lower() for e in _reglage(conn, "cms_documents_extensions").split(",") if e.strip()}
    if not (extension in EXTENSIONS_SURES and extension in autorisees):
        raise HTTPException(400, f"Format non accepté : .{extension or '?'}. La liste se règle dans Portail > Réglages.")
    try:
        plafond = int(_reglage(conn, "cms_documents_taille_max_mo", "200")) * 1024 * 1024
        quota = int(_reglage(conn, "cms_documents_quota_mo", "0")) * 1024 * 1024
    except ValueError:
        plafond, quota = 200 * 1024 * 1024, 0
    if quota:
        cur = conn.cursor()
        cur.execute("SELECT COALESCE(SUM(size_bytes),0) FROM media_library")
        reste = quota - int(cur.fetchone()[0])
        cur.close()
        if reste <= 0:
            raise HTTPException(413, "Le volume alloué aux documents est atteint.")
        plafond = min(plafond, reste) if plafond else reste
    nom, taille = _enregistrer_fichier(file, plafond, UPLOAD_DIR, extension)
    url = f"/uploads/blocs/{nom}"
    # Le type vient de l'extension contrôlée, jamais de ce que le navigateur déclare.
    type_mime = mimetypes.guess_type(nom)[0] or "application/octet-stream"
    cur = conn.cursor()
    cur.execute("INSERT INTO media_library (filename, url, content_type, size_bytes, uploaded_by, uploaded_by_login) "
                "VALUES (%s,%s,%s,%s,%s,%s)",
                (nom_client[:255], url, type_mime, taille,
                 int(user["sub"]) if str(user.get("sub", "")).isdigit() else None, user.get("login")))
    identifiant = cur.lastrowid
    conn.commit()
    cur.close()
    return {"id": identifiant, "url": url, "filename": nom_client, "content_type": type_mime, "size_bytes": taille}


@admin_router.post("/police", summary="Déposer la police de la charte")
def deposer_police(nom: str = Query(..., min_length=1, max_length=80), file: UploadFile = File(...),
                   conn=Depends(get_db), _=Depends(require_module_admin("site_public"))):
    extension = (file.filename or "").rsplit(".", 1)[-1].lower()
    if extension not in EXTENSIONS_POLICE:
        raise HTTPException(400, "Déposez un fichier WOFF2, WOFF, TTF ou OTF.")
    if not re.fullmatch(r"[\w À-ÿ'-]+", nom):
        raise HTTPException(400, "Le nom de la police ne peut contenir que des lettres, des chiffres et des espaces.")
    fichier, _taille = _enregistrer_fichier(file, 20 * 1024 * 1024, UPLOAD_DIR, extension)
    url = f"/uploads/blocs/{fichier}"
    cur = conn.cursor()
    for cle, valeur in (("police_fichier_url", url), ("police_fichier_nom", nom)):
        cur.execute("INSERT INTO parametres_globaux (cle, valeur) VALUES (%s,%s) "
                    "ON DUPLICATE KEY UPDATE valeur=%s", (cle, valeur, valeur))
    conn.commit()
    cur.close()
    return {"url": url, "nom": nom}


# ── Réglages ─────────────────────────────────────────────────────────────────

REGLAGES = {
    "articles_actifs", "articles_validation_active", "articles_validation_nombre", "articles_auteur_peut_valider",
    "cms_documents_extensions", "cms_documents_taille_max_mo", "cms_documents_quota_mo",
    "nouveautes_mois", "recherche_phonetique_active", "recherche_phonetique_seuil", "suggestions_achat_actives",
    "reservation_exemplaire_active", "reservation_choix_retrait", "lettre_information_active", "historique_prets_actif",
    "accessibilite_mode_actif", "version_allegee_active", "carte_services_active", "agenda_commentaires_actifs",
    "agenda_champs_obligatoires", "pwa_notifications_actives", "web_push_contact", "web_push_hotes", "entete_disposition",
    "accueil_disposition", "css_personnalise", "portail_fuseau", "alertes_echeance_jours",
    "prolongation_retard_interdite", "prolongation_reservation_interdite", "police_fichier_nom", "police_fichier_url",
    "apidae_url_recherche", "apidae_projet_id", "apidae_cle_api", "apidae_selection_id", "apidae_url_ecriture",
    "apidae_jeton_ecriture", "lecteur_verrou_seuil", "lecteur_verrou_minutes", "deconnexion_origines_admises",
    "accessibilite_declaration_date", "accessibilite_contact", "gac_url",
}
REGLAGES_SECRETS = {"apidae_cle_api", "apidae_jeton_ecriture"}
# Ces réglages protègent les comptes et les jetons : seul l'administrateur général les change.
# Une adresse APIDAE modifiée enverrait le jeton enregistré au serveur qu'elle désigne.
REGLAGES_ADMINISTRATEUR = {"lecteur_verrou_seuil", "lecteur_verrou_minutes", "deconnexion_origines_admises",
                           "apidae_url_recherche", "apidae_url_ecriture", "apidae_cle_api", "apidae_jeton_ecriture",
                           "gac_url"}
MASQUE = "••••••"


@admin_router.get("/reglages")
def lire_reglages(conn=Depends(get_db), _=Depends(require_module_admin("site_public"))):
    cur = conn.cursor()
    marques = ",".join(["%s"] * len(REGLAGES))
    cur.execute(f"SELECT cle, valeur FROM parametres_globaux WHERE cle IN ({marques})", tuple(REGLAGES))
    valeurs = dict(cur.fetchall())
    cur.close()
    for cle in REGLAGES_SECRETS:
        if valeurs.get(cle):
            valeurs[cle] = MASQUE
    return valeurs


@admin_router.put("/reglages")
def ecrire_reglages(valeurs: dict, conn=Depends(get_db), user=Depends(require_module_admin("site_public"))):
    inconnus = set(valeurs) - REGLAGES
    if inconnus:
        raise HTTPException(400, "Réglage inconnu : " + ", ".join(sorted(inconnus)))
    if user.get("role") != "admin_general":
        cur = conn.cursor()
        marques = ",".join(["%s"] * len(REGLAGES_ADMINISTRATEUR))
        cur.execute(f"SELECT cle, valeur FROM parametres_globaux WHERE cle IN ({marques})", tuple(REGLAGES_ADMINISTRATEUR))
        actuels = dict(cur.fetchall())
        cur.close()
        for cle in REGLAGES_ADMINISTRATEUR & set(valeurs):
            if str(valeurs[cle]) != str(actuels.get(cle, "")) and valeurs[cle] != MASQUE:
                raise HTTPException(403, "Seul l'administrateur général peut changer ce réglage.")
            del valeurs[cle]
    cur = conn.cursor()
    for cle, valeur in valeurs.items():
        if cle in REGLAGES_SECRETS:
            if valeur == MASQUE:
                continue
            valeur = secret_box.encrypt(valeur) if valeur else ""
        if cle == "gac_url" and valeur and not re.fullmatch(r"https://[A-Za-z0-9.\-]+(:\d+)?/?", str(valeur)):
            cur.close()
            raise HTTPException(400, "L'adresse du module commence par https:// et ne porte que le nom du serveur.")
        if cle == "css_personnalise" and valeur and re.search(r"</|@import|expression\(|javascript:", str(valeur), re.I):
            cur.close()
            raise HTTPException(400, "La feuille de style ne peut contenir ni balise, ni @import, ni script.")
        cur.execute("INSERT INTO parametres_globaux (cle, valeur) VALUES (%s,%s) ON DUPLICATE KEY UPDATE valeur=%s",
                    (cle, str(valeur), str(valeur)))
    conn.commit()
    cur.close()
    return {"ok": True}


# ── Référentiels du portail, tous sur le même modèle ─────────────────────────

REFERENTIELS = {
    "categories": ("portail_article_categories", "id", ["libelle", "ordre", "actif"], "site_public"),
    "centres-interet": ("portail_centres_interet", "id", ["libelle", "requete", "ordre", "actif"], "site_public"),
    "services": ("portail_services", "id", ["libelle", "ordre", "actif"], "site_public"),
    "liens-enrichissement": ("enrichissement_liens", "id", ["libelle", "url_modele", "types_doc", "ordre", "actif"], "site_public"),
    "natures-medias": ("notice_media_natures", "code", ["code", "libelle", "ordre", "actif"], "site_public"),
    "habillages": ("portail_habillages", "id", ["nom", "date_debut", "date_fin", "couleur_primaire", "couleur_accent",
                                                "banniere_url", "logo_url", "actif"], "site_public"),
    "gabarits": ("portail_gabarits", "code", ["code", "libelle", "largeur_max", "avec_sommaire", "ordre", "actif"], "site_public"),
    "modules-application": ("pwa_modules", "code", ["code", "libelle", "chemin", "icone", "ordre", "actif", "par_defaut"], "site_public"),
}


def _referentiel(nom):
    if nom not in REFERENTIELS:
        raise HTTPException(404, "Référentiel inconnu")
    return REFERENTIELS[nom]


def _controler_ligne(nom, corps):
    if nom == "liens-enrichissement":
        if not str(corps.get("url_modele") or "").lower().startswith("https://"):
            raise HTTPException(400, "Le modèle de lien doit commencer par https://.")
    if nom == "habillages" and not (corps.get("date_debut") and corps.get("date_fin")):
        raise HTTPException(400, "Indiquez les dates de début et de fin de l'habillage.")
    if nom == "modules-application" and not str(corps.get("chemin") or "").startswith("/"):
        raise HTTPException(400, "Le chemin d'un module commence par /.")


@admin_router.get("/referentiels/{nom}")
def lire_referentiel(nom: str, conn=Depends(get_db), _=Depends(require_module_admin("site_public"))):
    table, cle, colonnes, _module = _referentiel(nom)
    cur = conn.cursor(dictionary=True)
    cur.execute(f"SELECT * FROM {table} ORDER BY {'ordre, ' if 'ordre' in colonnes else ''}{cle}")
    lignes = [_serialiser(l) for l in cur.fetchall()]
    cur.close()
    return lignes


@admin_router.post("/referentiels/{nom}", status_code=201)
def ajouter_au_referentiel(nom: str, corps: dict, conn=Depends(get_db), _=Depends(require_module_admin("site_public"))):
    table, _cle, colonnes, _module = _referentiel(nom)
    _controler_ligne(nom, corps)
    retenues = [c for c in colonnes if c in corps]
    if not retenues:
        raise HTTPException(400, "Ligne vide.")
    cur = conn.cursor()
    cur.execute(f"INSERT INTO {table} ({','.join(retenues)}) VALUES ({','.join(['%s'] * len(retenues))})",
                [corps[c] if corps[c] != "" else None for c in retenues])
    identifiant = cur.lastrowid
    conn.commit()
    cur.close()
    return {"id": identifiant}


@admin_router.put("/referentiels/{nom}/{identifiant}")
def modifier_referentiel(nom: str, identifiant: str, corps: dict, conn=Depends(get_db),
                         _=Depends(require_module_admin("site_public"))):
    table, cle, colonnes, _module = _referentiel(nom)
    _controler_ligne(nom, corps)
    retenues = [c for c in colonnes if c in corps and c != cle]
    if not retenues:
        raise HTTPException(400, "Rien à enregistrer.")
    cur = conn.cursor()
    cur.execute(f"UPDATE {table} SET {','.join(c + '=%s' for c in retenues)} WHERE {cle}=%s",
                [corps[c] if corps[c] != "" else None for c in retenues] + [identifiant])
    conn.commit()
    cur.close()
    return {"ok": True}


@admin_router.delete("/referentiels/{nom}/{identifiant}", status_code=204)
def supprimer_du_referentiel(nom: str, identifiant: str, conn=Depends(get_db),
                             _=Depends(require_module_admin("site_public"))):
    table, cle, _colonnes, _module = _referentiel(nom)
    cur = conn.cursor()
    cur.execute(f"DELETE FROM {table} WHERE {cle}=%s", (identifiant,))
    conn.commit()
    cur.close()


@public_router.get("/gabarits")
def gabarits_publics(conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT code, libelle, largeur_max, avec_sommaire FROM portail_gabarits WHERE actif=1 ORDER BY ordre")
    lignes = cur.fetchall()
    cur.close()
    return lignes
