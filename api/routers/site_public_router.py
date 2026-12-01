"""
Admin : gestion des horaires et des blocs CMS du site public.
"""
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from pydantic import BaseModel
from typing import Optional
from db import get_db
from auth import require_module_admin
from services import perimetre
import os, uuid, shutil

router = APIRouter(prefix="/api/admin/site-public", tags=["admin-site-public"])


# Domaines de confiance par défaut pour les blocs « widget » (oEmbed / iframe)
_WIDGET_DOMAINES_DEFAUT = (
    "youtube.com,youtu.be,www.youtube.com,player.vimeo.com,vimeo.com,"
    "dailymotion.com,www.dailymotion.com,geo.dailymotion.com,"
    "openstreetmap.org,www.openstreetmap.org,umap.openstreetmap.fr,"
    "w.soundcloud.com,open.spotify.com,bandcamp.com,"
    "calameo.com,v.calameo.com,gallica.bnf.fr"
)


def _widget_domaines(conn) -> set:
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='cms_widget_domaines'")
    r = cur.fetchone()
    cur.close()
    raw = (r[0] if r and r[0] else _WIDGET_DOMAINES_DEFAUT)
    return {d.strip().lower() for d in raw.split(",") if d.strip()}


def _valider_widget(conn, contenu: Optional[str]):
    """Vérifie que l'URL d'un bloc widget pointe vers un domaine de la liste blanche."""
    from urllib.parse import urlparse
    url = (contenu or "").strip()
    if not url:
        raise HTTPException(400, "Le bloc widget doit contenir une URL.")
    try:
        host = (urlparse(url).hostname or "").lower()
    except Exception:
        host = ""
    if not host:
        raise HTTPException(400, "URL de widget invalide.")
    autorises = _widget_domaines(conn)
    # Autorise le domaine exact ou un sous-domaine d'un domaine listé
    ok = any(host == d or host.endswith("." + d) for d in autorises)
    if not ok:
        raise HTTPException(400, f"Domaine non autorisé : {host}. "
                                 f"Ajoutez-le à la liste blanche (paramètre cms_widget_domaines).")


def _heure_affichee(valeur) -> Optional[str]:
    """TIME de MariaDB (un timedelta) vers « HH:MM », la forme du champ de saisie."""
    if valeur is None:
        return None
    secondes = int(valeur.total_seconds()) if hasattr(valeur, "total_seconds") else None
    return f"{secondes // 3600:02d}:{(secondes % 3600) // 60:02d}" if secondes is not None else str(valeur)[:5]


# ── Helpers history (snapshot avant modif) ────────────────────────────────────

def _snapshot_bloc(conn, bloc_id: int, user: dict, action: str) -> None:
    """Snapshot de l'état courant d'un bloc dans blocs_contenu_history.
    À appeler AVANT toute modification ou suppression."""
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM blocs_contenu WHERE id=%s", (bloc_id,))
    row = cur.fetchone()
    cur.close()
    if not row:
        return
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO blocs_contenu_history "
        "(bloc_id, user_id, user_login, action, slug, type, titre, contenu, image_url, panier_id, site_id, actif, ordre, date_debut, date_fin) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (bloc_id, int(user["sub"]) if user.get("sub") else None, user.get("login"), action,
         row.get("slug"), row.get("type"), row.get("titre"), row.get("contenu"), row.get("image_url"),
         row.get("panier_id"), row.get("site_id"), row.get("actif"), row.get("ordre"),
         row.get("date_debut"), row.get("date_fin"))
    )
    cur.close()


def _snapshot_page(conn, page_id: int, user: dict, action: str) -> None:
    """Snapshot de l'état courant d'une page dans pages_nav_history."""
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM pages_nav WHERE id=%s", (page_id,))
    row = cur.fetchone()
    cur.close()
    if not row:
        return
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO pages_nav_history "
        "(page_id, user_id, user_login, action, type, slug, titre, parent_id, ordre, dans_nav, actif) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (page_id, int(user["sub"]) if user.get("sub") else None, user.get("login"), action,
         row.get("type"), row.get("slug"), row.get("titre"),
         row.get("parent_id"), row.get("ordre"), row.get("dans_nav"), row.get("actif"))
    )
    cur.close()


# ── Horaires ──────────────────────────────────────────────────────────────────

class HoraireIn(BaseModel):
    site_id: int
    jour_semaine: int   # 1=lun … 7=dim
    heure_ouverture: Optional[str] = None
    heure_fermeture: Optional[str] = None
    ferme: bool = False

@router.get("/horaires")
def list_horaires(site_id: int = None, conn=Depends(get_db), _=Depends(require_module_admin("site_public"))):
    cur = conn.cursor(dictionary=True)
    if site_id:
        cur.execute("SELECT * FROM horaires WHERE site_id=%s ORDER BY jour_semaine", (site_id,))
    else:
        cur.execute("SELECT * FROM horaires ORDER BY site_id, jour_semaine")
    rows = cur.fetchall()
    cur.close()
    return rows

@router.put("/horaires")
def upsert_horaires(horaires: list[HoraireIn], conn=Depends(get_db), user=Depends(require_module_admin("site_public"))):
    for h in horaires:
        perimetre.exiger_site_de_l_objet(conn, user, h.site_id)
    cur = conn.cursor()
    for h in horaires:
        cur.execute(
            """INSERT INTO horaires (site_id, jour_semaine, heure_ouverture, heure_fermeture, ferme)
               VALUES (%s,%s,%s,%s,%s)
               ON DUPLICATE KEY UPDATE heure_ouverture=%s, heure_fermeture=%s, ferme=%s""",
            (h.site_id, h.jour_semaine, h.heure_ouverture, h.heure_fermeture, int(h.ferme),
             h.heure_ouverture, h.heure_fermeture, int(h.ferme))
        )
    conn.commit()
    cur.close()
    return {"detail": "Horaires mis à jour."}


# ── Fermetures exceptionnelles ────────────────────────────────────────────────

class FermetureIn(BaseModel):
    # Le site n'est requis que pour une fermeture de portée « site » : un jour férié
    # vaut pour l'établissement entier et ne vise aucune bibliothèque en particulier.
    site_id: Optional[int] = None
    reseau_id: Optional[int] = None
    portee: str = "site"
    date_debut: str   # AAAA-MM-JJ
    date_fin: str     # AAAA-MM-JJ
    mode: str = "non_decompte"
    date_retour_fixe: Optional[str] = None
    motif: str = ""
    # Dérogation : la bibliothèque annonce qu'elle ouvre malgré une fermeture
    # déclarée plus haut. Elle n'a de sens qu'à la portée « site », puisqu'elle
    # ne vaut que par la règle de préséance qui fait gagner la déclaration la
    # plus fine sur celle qu'elle contredit.
    ouverture: bool = False


class JoursFeriesIn(BaseModel):
    """Génération du calendrier des jours fériés pour une année civile."""
    annee: int
    # L'établissement est la portée qui convient au calendrier national. Les
    # bibliothèques qui assurent une permanence posent ensuite leur dérogation.
    portee: str = "institution"
    site_id: Optional[int] = None
    reseau_id: Optional[int] = None
    mode: str = "decompte"
    droit_local: bool = False

@router.get("/fermetures")
def list_fermetures(site_id: int = None, conn=Depends(get_db), _=Depends(require_module_admin("site_public"))):
    cur = conn.cursor(dictionary=True)
    if site_id:
        # Les fermetures d'un site comprennent celles de son réseau et de
        # l'institution : c'est ce que l'agent doit voir devant son calendrier.
        cur.execute("SELECT reseau_id FROM sites WHERE id=%s", (site_id,))
        ligne = cur.fetchone()
        reseau_id = (ligne or {}).get("reseau_id")
        cur.execute("SELECT * FROM fermetures_exceptionnelles "
                    "WHERE portee='institution' OR (portee='reseau' AND reseau_id <=> %s) "
                    "   OR (portee='site' AND site_id=%s) "
                    "ORDER BY date_debut DESC", (reseau_id, site_id))
    else:
        cur.execute("SELECT * FROM fermetures_exceptionnelles ORDER BY site_id, date_debut DESC")
    rows = cur.fetchall()
    for r in rows:
        for k, v in r.items():
            if hasattr(v, "isoformat"):
                r[k] = v.isoformat()
    cur.close()
    return rows

@router.post("/fermetures", status_code=201)
def create_fermeture(body: FermetureIn, conn=Depends(get_db), _=Depends(require_module_admin("site_public"))):
    """Déclare une fermeture à l'un des trois niveaux, avec son mode de traitement.

    Le mode décide de l'effet sur les prêts : un jour férié isolé s'ajoute à la
    durée, une fermeture longue ne s'y ajoute pas, et une période à retour fixe
    impose une date commune à tous les prêts qui y échoient.
    """
    from services import fermetures as fermetures_service

    if body.portee not in fermetures_service.PORTEES:
        raise HTTPException(400, f"Portée inconnue : {body.portee}.")
    if body.mode not in fermetures_service.MODES:
        raise HTTPException(400, f"Mode inconnu : {body.mode}.")
    if body.portee == "site" and not body.site_id:
        raise HTTPException(400, "Une fermeture de portée « site » doit désigner un site.")
    if body.portee == "reseau" and not body.reseau_id:
        raise HTTPException(400, "Une fermeture de portée « réseau » doit désigner un réseau.")
    if body.mode == "retour_fixe" and not body.date_retour_fixe and not body.ouverture:
        raise HTTPException(400, "Le mode « retour fixe » suppose une date de retour.")
    if body.ouverture and body.portee != "site":
        raise HTTPException(400, "Une dérogation d'ouverture se déclare au niveau d'une "
                                 "bibliothèque : c'est elle qui s'écarte de la fermeture commune.")

    cur = conn.cursor()
    cur.execute(
        "INSERT INTO fermetures_exceptionnelles "
        "(site_id, reseau_id, portee, date_debut, date_fin, mode, date_retour_fixe, motif, "
        " ouverture, source) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'saisie')",
        (body.site_id if body.portee == "site" else None,
         body.reseau_id if body.portee == "reseau" else None,
         body.portee, body.date_debut, body.date_fin, body.mode,
         body.date_retour_fixe, body.motif, int(body.ouverture))
    )
    conn.commit()
    new_id = cur.lastrowid
    cur.close()
    return {"id": new_id}


@router.put("/fermetures/{fermeture_id}")
def update_fermeture(fermeture_id: int, body: FermetureIn, conn=Depends(get_db),
                     _=Depends(require_module_admin("site_public"))):
    """Corrige une fermeture existante sans passer par une suppression.

    Une fermeture supprimée puis recréée change d'identifiant, donc de rang dans
    la préséance à portée égale, et une dérogation qui la visait cesse de la
    contredire. La modification sur place évite cet effet de bord.
    """
    from services import fermetures as fermetures_service

    if body.portee not in fermetures_service.PORTEES:
        raise HTTPException(400, f"Portée inconnue : {body.portee}.")
    if body.mode not in fermetures_service.MODES:
        raise HTTPException(400, f"Mode inconnu : {body.mode}.")
    if body.portee == "site" and not body.site_id:
        raise HTTPException(400, "Une fermeture de portée « site » doit désigner un site.")
    if body.portee == "reseau" and not body.reseau_id:
        raise HTTPException(400, "Une fermeture de portée « réseau » doit désigner un réseau.")
    if body.mode == "retour_fixe" and not body.date_retour_fixe and not body.ouverture:
        raise HTTPException(400, "Le mode « retour fixe » suppose une date de retour.")
    if body.ouverture and body.portee != "site":
        raise HTTPException(400, "Une dérogation d'ouverture se déclare au niveau d'une "
                                 "bibliothèque : c'est elle qui s'écarte de la fermeture commune.")
    cur = conn.cursor()
    cur.execute("SELECT id FROM fermetures_exceptionnelles WHERE id=%s", (fermeture_id,))
    if not cur.fetchone():
        cur.close()
        raise HTTPException(404, "Fermeture introuvable")
    cur.execute(
        "UPDATE fermetures_exceptionnelles SET site_id=%s, reseau_id=%s, portee=%s, "
        "date_debut=%s, date_fin=%s, mode=%s, date_retour_fixe=%s, motif=%s, ouverture=%s "
        "WHERE id=%s",
        (body.site_id if body.portee == "site" else None,
         body.reseau_id if body.portee == "reseau" else None,
         body.portee, body.date_debut, body.date_fin, body.mode,
         body.date_retour_fixe, body.motif, int(body.ouverture), fermeture_id))
    conn.commit()
    cur.close()
    return {"id": fermeture_id}


@router.get("/fermetures/heritage")
def heritage_fermetures(site_id: int, conn=Depends(get_db),
                        _=Depends(require_module_admin("site_public"))):
    """Calendrier d'une bibliothèque, en disant de quel niveau vient chaque ligne.

    Sans cette distinction, l'agent qui ouvre son calendrier le croit vide alors
    que ses prêts sont déjà calculés sur les fermetures de l'établissement, et il
    saisit une seconde fois ce qui est déjà déclaré.
    """
    from services import fermetures as fermetures_service

    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT reseau_id FROM sites WHERE id=%s", (site_id,))
    ligne = cur.fetchone()
    if ligne is None:
        cur.close()
        raise HTTPException(404, "Bibliothèque introuvable")
    reseau_id = ligne.get("reseau_id")
    cur.execute("SELECT * FROM fermetures_exceptionnelles "
                "WHERE portee='institution' OR (portee='reseau' AND reseau_id <=> %s) "
                "   OR (portee='site' AND site_id=%s)", (reseau_id, site_id))
    rows = cur.fetchall()
    cur.close()
    vue = fermetures_service.vue_heritage(rows, site_id, reseau_id)
    for r in vue:
        for k, v in list(r.items()):
            if hasattr(v, "isoformat"):
                r[k] = v.isoformat()
    return {"site_id": site_id, "reseau_id": reseau_id, "fermetures": vue}


@router.post("/fermetures/jours-feries")
def generer_jours_feries(body: JoursFeriesIn, conn=Depends(get_db),
                         _=Depends(require_module_admin("site_public"))):
    """Écrit les jours fériés d'une année civile, sans jamais toucher aux saisies.

    L'opération est rejouable : elle ne crée que les fériés absents, et la
    colonne `source` garantit qu'une régénération ne peut pas effacer une
    fermeture déclarée par un agent. Une année déjà générée renvoie donc zéro
    création plutôt qu'un doublon.
    """
    from services import fermetures as fermetures_service
    from services import jours_feries as feries_service

    if body.portee not in fermetures_service.PORTEES:
        raise HTTPException(400, f"Portée inconnue : {body.portee}.")
    if body.mode not in fermetures_service.MODES:
        raise HTTPException(400, f"Mode inconnu : {body.mode}.")
    if body.portee == "site" and not body.site_id:
        raise HTTPException(400, "Une génération de portée « site » doit désigner un site.")
    if body.portee == "reseau" and not body.reseau_id:
        raise HTTPException(400, "Une génération de portée « réseau » doit désigner un réseau.")
    if not (1970 <= body.annee <= 2200):
        raise HTTPException(400, "Année hors du calendrier grégorien pris en charge.")

    site_id = body.site_id if body.portee == "site" else None
    reseau_id = body.reseau_id if body.portee == "reseau" else None
    lignes = feries_service.fermetures_feriees(body.annee, body.droit_local,
                                               mode=body.mode, portee=body.portee)
    cur = conn.cursor()
    crees, deja = [], []
    for f in lignes:
        cur.execute("SELECT id FROM fermetures_exceptionnelles "
                    "WHERE source='ferie' AND portee=%s AND date_debut=%s "
                    "  AND site_id <=> %s AND reseau_id <=> %s",
                    (body.portee, f["date_debut"], site_id, reseau_id))
        if cur.fetchone():
            deja.append(f["motif"])
            continue
        cur.execute(
            "INSERT INTO fermetures_exceptionnelles "
            "(site_id, reseau_id, portee, date_debut, date_fin, mode, date_retour_fixe, "
            " motif, ouverture, source) VALUES (%s,%s,%s,%s,%s,%s,NULL,%s,0,'ferie')",
            (site_id, reseau_id, body.portee, f["date_debut"], f["date_fin"],
             body.mode, f["motif"]))
        crees.append({"date": f["date_debut"].isoformat(), "motif": f["motif"]})
    conn.commit()
    cur.close()
    return {"annee": body.annee, "portee": body.portee, "mode": body.mode,
            "crees": crees, "deja_presents": deja,
            "nb_crees": len(crees), "nb_deja_presents": len(deja)}


@router.delete("/fermetures/jours-feries/{annee}")
def supprimer_jours_feries(annee: int, conn=Depends(get_db),
                           _=Depends(require_module_admin("site_public"))):
    """Retire les fériés générés d'une année, et eux seuls.

    Le filtre sur `source` est ce qui rend l'opération sûre : une fermeture
    estivale saisie à la main pendant la même année n'est pas concernée.
    """
    cur = conn.cursor()
    cur.execute("DELETE FROM fermetures_exceptionnelles "
                "WHERE source='ferie' AND YEAR(date_debut)=%s", (annee,))
    supprimes = cur.rowcount
    conn.commit()
    cur.close()
    return {"annee": annee, "supprimes": supprimes}


@router.get("/fermetures/modes")
def modes_de_fermeture(_=Depends(require_module_admin("site_public"))):
    """Vocabulaire des portées et des modes, pour que l'écran n'ait pas à le deviner."""
    from services import fermetures as fermetures_service
    return {"portees": list(fermetures_service.PORTEES),
            "modes": fermetures_service.MODES,
            "sources": fermetures_service.SOURCES}

@router.delete("/fermetures/{fermeture_id}", status_code=204)
def delete_fermeture(fermeture_id: int, conn=Depends(get_db), _=Depends(require_module_admin("site_public"))):
    cur = conn.cursor()
    cur.execute("DELETE FROM fermetures_exceptionnelles WHERE id=%s", (fermeture_id,))
    conn.commit()
    cur.close()


# ── Blocs CMS ─────────────────────────────────────────────────────────────────

UPLOAD_DIR = "/app/uploads/blocs"

class BlocIn(BaseModel):
    slug: str
    type: str = 'texte'
    titre: Optional[str] = None
    contenu: Optional[str] = None
    image_url: Optional[str] = None
    panier_id: Optional[int] = None
    site_id: Optional[int] = None
    actif: bool = True
    ordre: int = 0
    date_debut: Optional[str] = None  # YYYY-MM-DD
    date_fin: Optional[str] = None    # YYYY-MM-DD
    column_span: int = 12             # 1-12, grille à 12 colonnes
    row_break: bool = False           # force le passage à la ligne avant ce bloc
    heure_debut: Optional[str] = None  # HH:MM, à l'heure près
    heure_fin: Optional[str] = None
    masque_mobile: bool = False
    masque_tablette: bool = False
    masque_ordinateur: bool = False

@router.get("/blocs")
def list_blocs(conn=Depends(get_db), _=Depends(require_module_admin("site_public"))):
    cur = conn.cursor(dictionary=True)
    # has_draft : id du brouillon en cours s'il existe (NULL sinon).
    # Convention : un brouillon est nettoyé à chaque update/publish/restore, donc s'il en reste, il est actif.
    cur.execute("""
        SELECT b.*,
          (SELECT h.id FROM blocs_contenu_history h
           WHERE h.bloc_id = b.id AND h.action = 'draft'
           ORDER BY h.version_at DESC, h.id DESC LIMIT 1) AS draft_id
        FROM blocs_contenu b
        ORDER BY b.ordre, b.id
    """)
    rows = cur.fetchall()
    for r in rows:
        for k, v in r.items():
            if hasattr(v, "isoformat"):
                r[k] = v.isoformat()
            elif k in ("heure_debut", "heure_fin"):
                r[k] = _heure_affichee(v)
    cur.close()
    return rows

@router.post("/blocs", status_code=201)
def create_bloc(body: BlocIn, conn=Depends(get_db), _=Depends(require_module_admin("site_public"))):
    if body.type == 'widget':
        _valider_widget(conn, body.contenu)
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO blocs_contenu (slug, type, titre, contenu, image_url, panier_id, site_id, actif, ordre, date_debut, date_fin, column_span, row_break, "
        "heure_debut, heure_fin, masque_mobile, masque_tablette, masque_ordinateur) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (body.slug, body.type, body.titre, body.contenu, body.image_url, body.panier_id, body.site_id,
         int(body.actif), body.ordre, body.date_debut or None, body.date_fin or None,
         max(1, min(12, body.column_span or 12)), int(body.row_break),
         body.heure_debut or None, body.heure_fin or None,
         int(body.masque_mobile), int(body.masque_tablette), int(body.masque_ordinateur))
    )
    conn.commit()
    new_id = cur.lastrowid
    cur.close()
    return {"id": new_id}

@router.put("/blocs/{bloc_id}")
def update_bloc(bloc_id: int, body: BlocIn, conn=Depends(get_db), user=Depends(require_module_admin("site_public"))):
    if body.type == 'widget':
        _valider_widget(conn, body.contenu)
    _snapshot_bloc(conn, bloc_id, user, 'update')
    cur = conn.cursor()
    cur.execute(
        "UPDATE blocs_contenu SET slug=%s, type=%s, titre=%s, contenu=%s, image_url=%s, panier_id=%s, "
        "site_id=%s, actif=%s, ordre=%s, date_debut=%s, date_fin=%s, column_span=%s, row_break=%s, "
        "heure_debut=%s, heure_fin=%s, masque_mobile=%s, masque_tablette=%s, masque_ordinateur=%s WHERE id=%s",
        (body.slug, body.type, body.titre, body.contenu, body.image_url, body.panier_id, body.site_id,
         int(body.actif), body.ordre, body.date_debut or None, body.date_fin or None,
         max(1, min(12, body.column_span or 12)), int(body.row_break),
         body.heure_debut or None, body.heure_fin or None,
         int(body.masque_mobile), int(body.masque_tablette), int(body.masque_ordinateur), bloc_id)
    )
    # Toute publication directe invalide les brouillons en cours
    cur.execute("DELETE FROM blocs_contenu_history WHERE bloc_id=%s AND action='draft'", (bloc_id,))
    conn.commit()
    cur.close()
    return {"detail": "OK"}

@router.post("/blocs/{bloc_id}/image")
def upload_bloc_image(bloc_id: int, file: UploadFile = File(...),
                      conn=Depends(get_db), user=Depends(require_module_admin("site_public"))):
    url = _save_media(conn, file, user)
    cur = conn.cursor()
    cur.execute("UPDATE blocs_contenu SET image_url=%s WHERE id=%s", (url, bloc_id))
    conn.commit()
    cur.close()
    return {"url": url}

def _save_media(conn, file: UploadFile, user: dict) -> str:
    """Sauvegarde un fichier image, l'enregistre dans media_library, retourne l'URL."""
    allowed = {"image/jpeg", "image/png", "image/webp", "image/gif", "image/svg+xml"}
    if file.content_type not in allowed:
        raise HTTPException(400, "Format non supporté (JPEG, PNG, WebP, GIF, SVG)")
    ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else "jpg"
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    filename = f"{uuid.uuid4().hex}.{ext}"
    dest = os.path.join(UPLOAD_DIR, filename)
    with open(dest, "wb") as f:
        shutil.copyfileobj(file.file, f)
    size = os.path.getsize(dest)
    url = f"/uploads/blocs/{filename}"
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO media_library (filename, url, content_type, size_bytes, uploaded_by, uploaded_by_login) "
        "VALUES (%s,%s,%s,%s,%s,%s)",
        (file.filename, url, file.content_type, size,
         int(user["sub"]) if user.get("sub") else None, user.get("login"))
    )
    conn.commit()
    cur.close()
    return url


@router.post("/upload-image")
def upload_inline_image(file: UploadFile = File(...),
                        conn=Depends(get_db),
                        user=Depends(require_module_admin("site_public"))):
    """Upload d'une image (TipTap inline image). Stockage + enregistrement dans la médiathèque."""
    url = _save_media(conn, file, user)
    return {"url": url}


@router.get("/media")
def list_media(q: Optional[str] = None, limit: int = 100, offset: int = 0,
               conn=Depends(get_db), _=Depends(require_module_admin("site_public"))):
    """Liste paginée de la médiathèque avec recherche par nom de fichier ou alt."""
    cur = conn.cursor(dictionary=True)
    where = []
    vals: list = []
    if q and q.strip():
        where.append("(filename LIKE %s OR alt LIKE %s)")
        vals.extend([f"%{q.strip()}%", f"%{q.strip()}%"])
    sql = "SELECT id, filename, url, content_type, size_bytes, alt, uploaded_at, uploaded_by_login FROM media_library"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY uploaded_at DESC LIMIT %s OFFSET %s"
    vals.extend([limit, offset])
    cur.execute(sql, vals)
    rows = cur.fetchall()
    for r in rows:
        if r.get("uploaded_at") and hasattr(r["uploaded_at"], "isoformat"):
            r["uploaded_at"] = r["uploaded_at"].isoformat()
    cur.execute("SELECT COUNT(*) AS total FROM media_library")
    total = cur.fetchone()["total"]
    cur.close()
    return {"items": rows, "total": total, "limit": limit, "offset": offset}


class MediaUpdate(BaseModel):
    alt: Optional[str] = None


@router.put("/media/{media_id}")
def update_media(media_id: int, body: MediaUpdate,
                 conn=Depends(get_db), _=Depends(require_module_admin("site_public"))):
    cur = conn.cursor()
    cur.execute("UPDATE media_library SET alt=%s WHERE id=%s", (body.alt or None, media_id))
    conn.commit()
    cur.close()
    return {"detail": "OK"}


@router.delete("/media/{media_id}", status_code=204)
def delete_media(media_id: int, conn=Depends(get_db), _=Depends(require_module_admin("site_public"))):
    """Supprime un fichier média et son entrée. ATTENTION : ne vérifie pas s'il est encore utilisé dans un bloc."""
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT url FROM media_library WHERE id=%s", (media_id,))
    row = cur.fetchone()
    cur.close()
    if row and row["url"] and row["url"].startswith("/uploads/"):
        path = "/app" + row["url"]
        if os.path.exists(path):
            try:
                os.remove(path)
            except Exception:
                pass
    cur = conn.cursor()
    cur.execute("DELETE FROM media_library WHERE id=%s", (media_id,))
    conn.commit()
    cur.close()

@router.delete("/blocs/{bloc_id}", status_code=204)
def delete_bloc(bloc_id: int, conn=Depends(get_db), user=Depends(require_module_admin("site_public"))):
    _snapshot_bloc(conn, bloc_id, user, 'delete')
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT image_url FROM blocs_contenu WHERE id=%s", (bloc_id,))
    row = cur.fetchone()
    if row and row["image_url"] and row["image_url"].startswith("/uploads/"):
        path = "/app" + row["image_url"]
        if os.path.exists(path):
            os.remove(path)
    cur.execute("DELETE FROM blocs_contenu WHERE id=%s", (bloc_id,))
    conn.commit()
    cur.close()


class BlocReorder(BaseModel):
    id: int
    ordre: int
    slug: Optional[str] = None

@router.put("/blocs/reorder")
def reorder_blocs(items: list[BlocReorder], conn=Depends(get_db), _=Depends(require_module_admin("site_public"))):
    cur = conn.cursor()
    for item in items:
        if item.slug is not None:
            cur.execute("UPDATE blocs_contenu SET ordre=%s, slug=%s WHERE id=%s", (item.ordre, item.slug, item.id))
        else:
            cur.execute("UPDATE blocs_contenu SET ordre=%s WHERE id=%s", (item.ordre, item.id))
    conn.commit()
    cur.close()
    return {"detail": "OK"}


# ── Pages nav ─────────────────────────────────────────────────────────────────

class PageIn(BaseModel):
    titre: str
    slug: Optional[str] = None
    parent_id: Optional[int] = None
    ordre: int = 0
    dans_nav: bool = True
    actif: bool = True
    meta_description: Optional[str] = None
    og_title: Optional[str] = None
    og_image: Optional[str] = None
    lang: Optional[str] = 'fr'
    translation_of: Optional[int] = None
    gabarit: Optional[str] = None
    masque_mobile: Optional[bool] = None

class PageReorder(BaseModel):
    id: int
    ordre: int
    parent_id: Optional[int] = None

import re as _re

def _slugify(titre: str) -> str:
    s = titre.lower().strip()
    s = _re.sub(r'[àâä]', 'a', s)
    s = _re.sub(r'[éèêë]', 'e', s)
    s = _re.sub(r'[îï]', 'i', s)
    s = _re.sub(r'[ôö]', 'o', s)
    s = _re.sub(r'[ùûü]', 'u', s)
    s = _re.sub(r'[ç]', 'c', s)
    s = _re.sub(r'[^a-z0-9]+', '-', s)
    return s.strip('-')

@router.get("/pages")
def list_pages(conn=Depends(get_db), _=Depends(require_module_admin("site_public"))):
    cur = conn.cursor(dictionary=True)
    # On joint sur la page source pour calculer le décalage de fraîcheur des traductions :
    # source_updated_at = updated_at de la page source ; si > updated_at de la traduction → désynchro
    cur.execute("""
        SELECT p.*, src.updated_at AS source_updated_at
        FROM pages_nav p
        LEFT JOIN pages_nav src ON src.id = p.translation_of
        ORDER BY p.ordre, p.id
    """)
    rows = cur.fetchall()
    for r in rows:
        for k, v in r.items():
            if hasattr(v, "isoformat"):
                r[k] = v.isoformat()
    cur.close()
    return rows

@router.post("/pages", status_code=201)
def create_page(body: PageIn, conn=Depends(get_db), _=Depends(require_module_admin("site_public"))):
    slug = body.slug or _slugify(body.titre)
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO pages_nav (type, slug, titre, parent_id, ordre, dans_nav, actif) VALUES ('custom',%s,%s,%s,%s,%s,%s)",
        (slug, body.titre, body.parent_id, body.ordre, int(body.dans_nav), int(body.actif))
    )
    conn.commit()
    new_id = cur.lastrowid
    cur.close()
    return {"id": new_id, "slug": slug}

@router.put("/pages/reorder")
def reorder_pages(items: list[PageReorder], conn=Depends(get_db), _=Depends(require_module_admin("site_public"))):
    cur = conn.cursor()
    for item in items:
        cur.execute(
            "UPDATE pages_nav SET ordre=%s, parent_id=%s WHERE id=%s",
            (item.ordre, item.parent_id, item.id)
        )
    conn.commit()
    cur.close()
    return {"detail": "OK"}

@router.put("/pages/{page_id}")
def update_page(page_id: int, body: PageIn, conn=Depends(get_db), user=Depends(require_module_admin("site_public"))):
    _snapshot_page(conn, page_id, user, 'update')
    cur = conn.cursor()
    cur.execute(
        "UPDATE pages_nav SET titre=%s, parent_id=%s, ordre=%s, dans_nav=%s, actif=%s, "
        "meta_description=%s, og_title=%s, og_image=%s, lang=%s, translation_of=%s WHERE id=%s",
        (body.titre, body.parent_id, body.ordre, int(body.dans_nav), int(body.actif),
         body.meta_description or None, body.og_title or None, body.og_image or None,
         body.lang or 'fr', body.translation_of, page_id)
    )
    # Champs facultatifs : un écran qui ne les envoie pas laisse la valeur en place.
    if body.gabarit:
        cur.execute("UPDATE pages_nav SET gabarit=%s WHERE id=%s", (body.gabarit, page_id))
    if body.masque_mobile is not None:
        cur.execute("UPDATE pages_nav SET masque_mobile=%s WHERE id=%s", (int(body.masque_mobile), page_id))
    conn.commit()
    cur.close()
    return {"detail": "OK"}


class TranslateBody(BaseModel):
    lang: str  # langue cible (ISO 639-1, ex: 'en')


@router.post("/pages/{page_id}/translate", status_code=201)
def translate_page(page_id: int, body: TranslateBody, conn=Depends(get_db),
                   user=Depends(require_module_admin("site_public"))):
    """Crée une copie de la page (et ses blocs) dans une autre langue, marquée translation_of=page_id.
    Le slug cible est suffixé par -lang (ex: 'horaires' → 'horaires-en')."""
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM pages_nav WHERE id=%s", (page_id,))
    src = cur.fetchone()
    cur.close()
    if not src:
        raise HTTPException(404, "Page introuvable")
    target_lang = body.lang.strip().lower()[:5] or 'fr'
    if target_lang == src.get("lang"):
        raise HTTPException(400, "La langue cible est identique à la langue source")
    # Vérifier qu'une traduction n'existe pas déjà
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT id FROM pages_nav WHERE translation_of=%s AND lang=%s LIMIT 1",
        (page_id, target_lang)
    )
    if cur.fetchone():
        cur.close()
        raise HTTPException(409, f"Une traduction de cette page en {target_lang} existe déjà")
    cur.close()
    # Slug suffixé par la langue cible (et incrémente s'il existe)
    base_slug = f"{src['slug']}-{target_lang}"
    slug = base_slug
    cur = conn.cursor(dictionary=True)
    suffix = 2
    while True:
        cur.execute("SELECT id FROM pages_nav WHERE slug=%s", (slug,))
        if not cur.fetchone():
            break
        slug = f"{base_slug}-{suffix}"
        suffix += 1
    cur.close()
    # Création de la page traduction (type=custom, dans_nav=0 par défaut, actif=0 — l'admin l'active une fois traduite)
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO pages_nav (type, slug, titre, parent_id, ordre, dans_nav, actif, lang, translation_of) "
        "VALUES ('custom',%s,%s,%s,%s,0,0,%s,%s)",
        (slug, src["titre"], src.get("parent_id"), src.get("ordre", 0) + 1, target_lang, page_id)
    )
    new_page_id = cur.lastrowid
    cur.close()
    # Duplication des blocs : on les copie avec le slug de la nouvelle page et la langue cible
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM blocs_contenu WHERE slug=%s ORDER BY ordre, id", (src["slug"],))
    blocs = cur.fetchall()
    cur.close()
    cur = conn.cursor()
    for b in blocs:
        cur.execute(
            "INSERT INTO blocs_contenu "
            "(slug, type, titre, contenu, image_url, panier_id, site_id, actif, ordre, date_debut, date_fin, lang) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (slug, b.get("type", "texte"), b.get("titre"), b.get("contenu"), b.get("image_url"),
             b.get("panier_id"), b.get("site_id"), b.get("actif", 1), b.get("ordre", 0),
             b.get("date_debut"), b.get("date_fin"), target_lang)
        )
    conn.commit()
    cur.close()
    return {"id": new_page_id, "slug": slug, "lang": target_lang}

@router.delete("/pages/{page_id}", status_code=204)
def delete_page(page_id: int, conn=Depends(get_db), user=Depends(require_module_admin("site_public"))):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT type FROM pages_nav WHERE id=%s", (page_id,))
    row = cur.fetchone()
    if not row:
        raise HTTPException(404, "Page introuvable")
    if row["type"] == "builtin":
        raise HTTPException(400, "Impossible de supprimer une page système")
    cur.close()
    _snapshot_page(conn, page_id, user, 'delete')
    cur = conn.cursor()
    # Remonter les enfants au niveau supérieur
    cur.execute("UPDATE pages_nav SET parent_id=NULL WHERE parent_id=%s", (page_id,))
    cur.execute("DELETE FROM blocs_contenu WHERE slug=(SELECT slug FROM pages_nav WHERE id=%s)", (page_id,))
    cur.execute("DELETE FROM pages_nav WHERE id=%s", (page_id,))
    conn.commit()
    cur.close()


# ── Champs notice publique ───────────────────────────────────────────────────

class ChampNoticeIn(BaseModel):
    zone_code: str
    sous_zone_code: str
    libelle: str
    section: str = 'detail'
    ordre: int = 0
    actif: bool = True
    rebond: bool = False

@router.get("/notice-fields")
def admin_get_notice_fields(conn=Depends(get_db), _=Depends(require_module_admin("site_public"))):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM opac_champs_notice ORDER BY ordre, id")
    rows = cur.fetchall()
    cur.close()
    return rows

@router.post("/notice-fields")
def admin_create_notice_field(body: ChampNoticeIn, conn=Depends(get_db), _=Depends(require_module_admin("site_public"))):
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO opac_champs_notice (zone_code, sous_zone_code, libelle, section, ordre, actif) VALUES (%s,%s,%s,%s,%s,%s)",
        (body.zone_code, body.sous_zone_code, body.libelle, body.section, body.ordre, body.actif)
    )
    conn.commit()
    fid = cur.lastrowid
    cur.close()
    return {"id": fid}

@router.put("/notice-fields/{field_id}")
def admin_update_notice_field(field_id: int, body: ChampNoticeIn, conn=Depends(get_db), _=Depends(require_module_admin("site_public"))):
    cur = conn.cursor()
    cur.execute(
        "UPDATE opac_champs_notice SET zone_code=%s, sous_zone_code=%s, libelle=%s, section=%s, ordre=%s, actif=%s, rebond=%s WHERE id=%s",
        (body.zone_code, body.sous_zone_code, body.libelle, body.section, body.ordre, body.actif, int(body.rebond), field_id)
    )
    conn.commit()
    cur.close()
    return {"ok": True}

@router.delete("/notice-fields/{field_id}")
def admin_delete_notice_field(field_id: int, conn=Depends(get_db), _=Depends(require_module_admin("site_public"))):
    cur = conn.cursor()
    cur.execute("DELETE FROM opac_champs_notice WHERE id=%s", (field_id,))
    conn.commit()
    cur.close()
    return {"ok": True}


# ── Recherche dans le contenu CMS ─────────────────────────────────────────────

@router.get("/search")
def search_cms(q: str, conn=Depends(get_db), _=Depends(require_module_admin("site_public"))):
    """Recherche full-text simple (LIKE) dans le titre et le contenu des blocs, et le titre des pages.
    Retourne au plus 30 résultats par catégorie."""
    if not q or len(q.strip()) < 2:
        return {"pages": [], "blocs": []}
    needle = f"%{q.strip()}%"
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT id, type, slug, titre FROM pages_nav "
        "WHERE titre LIKE %s ORDER BY titre LIMIT 30",
        (needle,)
    )
    pages = cur.fetchall()
    cur.execute(
        "SELECT id, slug, type, titre, contenu, image_url, actif FROM blocs_contenu "
        "WHERE titre LIKE %s OR contenu LIKE %s ORDER BY ordre LIMIT 30",
        (needle, needle)
    )
    blocs = cur.fetchall()
    cur.close()
    # Petit extrait du contenu autour du match pour donner du contexte
    needle_lower = q.strip().lower()
    for b in blocs:
        contenu = (b.get("contenu") or "")
        idx = contenu.lower().find(needle_lower)
        if idx >= 0:
            start = max(0, idx - 60)
            end = min(len(contenu), idx + len(q) + 60)
            extrait = contenu[start:end]
            # Strip HTML pour l'extrait
            import re
            extrait = re.sub(r'<[^>]+>', ' ', extrait)
            extrait = re.sub(r'\s+', ' ', extrait).strip()
            b["extrait"] = ('…' if start > 0 else '') + extrait + ('…' if end < len(contenu) else '')
        else:
            b["extrait"] = None
        # On retire le contenu HTML brut du retour
        b.pop("contenu", None)
    return {"pages": pages, "blocs": blocs}


# ── Historique / restauration ─────────────────────────────────────────────────

@router.get("/blocs/{bloc_id}/history")
def get_bloc_history(bloc_id: int, conn=Depends(get_db), _=Depends(require_module_admin("site_public"))):
    """Retourne la liste des versions d'un bloc, plus récentes d'abord."""
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT id, bloc_id, version_at, user_id, user_login, action, slug, type, titre, contenu, image_url, "
        "panier_id, site_id, actif, ordre, date_debut, date_fin "
        "FROM blocs_contenu_history WHERE bloc_id=%s ORDER BY version_at DESC, id DESC",
        (bloc_id,)
    )
    rows = cur.fetchall()
    cur.close()
    for r in rows:
        for k, v in r.items():
            if hasattr(v, "isoformat"):
                r[k] = v.isoformat()
    return rows


@router.post("/blocs/{bloc_id}/restore/{history_id}")
def restore_bloc(bloc_id: int, history_id: int, conn=Depends(get_db), user=Depends(require_module_admin("site_public"))):
    """Restaure un bloc à une version antérieure. Snapshot l'état actuel avant restauration."""
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM blocs_contenu_history WHERE id=%s AND bloc_id=%s", (history_id, bloc_id))
    h = cur.fetchone()
    cur.close()
    if not h:
        raise HTTPException(404, "Version introuvable pour ce bloc")
    perimetre.exiger_site_de_l_objet(conn, user, h["site_id"])
    if h["type"] == "widget":
        _valider_widget(conn, h["contenu"])
    # Snapshot l'état actuel (sera enregistré comme une version 'update' provoquée par la restauration)
    _snapshot_bloc(conn, bloc_id, user, 'update')
    # Si l'état courant n'existe plus (bloc supprimé), on recrée
    cur = conn.cursor()
    cur.execute("SELECT id FROM blocs_contenu WHERE id=%s", (bloc_id,))
    exists = cur.fetchone() is not None
    if exists:
        cur.execute(
            "UPDATE blocs_contenu SET slug=%s, type=%s, titre=%s, contenu=%s, image_url=%s, panier_id=%s, "
            "site_id=%s, actif=%s, ordre=%s, date_debut=%s, date_fin=%s WHERE id=%s",
            (h["slug"], h["type"], h["titre"], h["contenu"], h["image_url"], h["panier_id"],
             h["site_id"], h["actif"], h["ordre"], h.get("date_debut"), h.get("date_fin"), bloc_id)
        )
    else:
        # Restauration d'un bloc supprimé : on insère avec son id original (qui est libre puisque supprimé)
        cur.execute(
            "INSERT INTO blocs_contenu (id, slug, type, titre, contenu, image_url, panier_id, site_id, actif, ordre, date_debut, date_fin) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (bloc_id, h["slug"], h["type"], h["titre"], h["contenu"], h["image_url"], h["panier_id"],
             h["site_id"], h["actif"], h["ordre"], h.get("date_debut"), h.get("date_fin"))
        )
    # La restauration invalide aussi les brouillons en cours
    cur.execute("DELETE FROM blocs_contenu_history WHERE bloc_id=%s AND action='draft'", (bloc_id,))
    conn.commit()
    cur.close()
    return {"detail": "OK", "restored_from": history_id, "version_at": h["version_at"].isoformat() if hasattr(h["version_at"], "isoformat") else h["version_at"]}


@router.post("/blocs/{bloc_id}/draft", status_code=201)
def save_bloc_draft(bloc_id: int, body: BlocIn, conn=Depends(get_db), user=Depends(require_module_admin("site_public"))):
    """Enregistre un brouillon de bloc dans l'historique sans toucher à la version publiée."""
    cur = conn.cursor()
    cur.execute("SELECT id FROM blocs_contenu WHERE id=%s", (bloc_id,))
    if cur.fetchone() is None:
        cur.close()
        raise HTTPException(404, "Bloc introuvable")
    cur.execute(
        "INSERT INTO blocs_contenu_history "
        "(bloc_id, user_id, user_login, action, slug, type, titre, contenu, image_url, panier_id, site_id, actif, ordre, date_debut, date_fin) "
        "VALUES (%s,%s,%s,'draft',%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (bloc_id, int(user["sub"]) if user.get("sub") else None, user.get("login"),
         body.slug, body.type, body.titre, body.contenu, body.image_url, body.panier_id, body.site_id,
         int(body.actif), body.ordre, body.date_debut or None, body.date_fin or None)
    )
    conn.commit()
    new_id = cur.lastrowid
    cur.close()
    return {"id": new_id, "detail": "Brouillon enregistré"}


@router.get("/blocs/{bloc_id}/draft")
def get_bloc_draft(bloc_id: int, conn=Depends(get_db), _=Depends(require_module_admin("site_public"))):
    """Retourne le brouillon le plus récent du bloc s'il existe et est postérieur au dernier update.
    Sinon retourne 204 No Content."""
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT * FROM blocs_contenu_history "
        "WHERE bloc_id=%s AND action IN ('draft','update','create','delete') "
        "ORDER BY version_at DESC, id DESC LIMIT 1",
        (bloc_id,)
    )
    last = cur.fetchone()
    cur.close()
    if not last or last["action"] != "draft":
        from fastapi import Response
        return Response(status_code=204)
    for k, v in last.items():
        if hasattr(v, "isoformat"):
            last[k] = v.isoformat()
    return last


@router.post("/blocs/{bloc_id}/publish-draft/{history_id}")
def publish_bloc_draft(bloc_id: int, history_id: int, conn=Depends(get_db), user=Depends(require_module_admin("site_public"))):
    """Promeut un brouillon en version publiée : applique ses valeurs sur le bloc puis enregistre l'action 'publish'."""
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM blocs_contenu_history WHERE id=%s AND bloc_id=%s AND action='draft'", (history_id, bloc_id))
    h = cur.fetchone()
    cur.close()
    if not h:
        raise HTTPException(404, "Brouillon introuvable pour ce bloc")
    perimetre.exiger_site_de_l_objet(conn, user, h["site_id"])
    if h["type"] == "widget":
        _valider_widget(conn, h["contenu"])
    _snapshot_bloc(conn, bloc_id, user, 'update')
    cur = conn.cursor()
    cur.execute(
        "UPDATE blocs_contenu SET slug=%s, type=%s, titre=%s, contenu=%s, image_url=%s, panier_id=%s, "
        "site_id=%s, actif=%s, ordre=%s, date_debut=%s, date_fin=%s WHERE id=%s",
        (h["slug"], h["type"], h["titre"], h["contenu"], h["image_url"], h["panier_id"],
         h["site_id"], h["actif"], h["ordre"], h.get("date_debut"), h.get("date_fin"), bloc_id)
    )
    # Trace de la publication (snapshot du nouvel état + action 'publish')
    cur.execute(
        "INSERT INTO blocs_contenu_history "
        "(bloc_id, user_id, user_login, action, slug, type, titre, contenu, image_url, panier_id, site_id, actif, ordre, date_debut, date_fin) "
        "VALUES (%s,%s,%s,'publish',%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (bloc_id, int(user["sub"]) if user.get("sub") else None, user.get("login"),
         h["slug"], h["type"], h["titre"], h["contenu"], h["image_url"], h["panier_id"],
         h["site_id"], h["actif"], h["ordre"], h.get("date_debut"), h.get("date_fin"))
    )
    # Tous les autres brouillons en cours sont invalidés (un seul peut être actif à la fois)
    cur.execute("DELETE FROM blocs_contenu_history WHERE bloc_id=%s AND action='draft'", (bloc_id,))
    conn.commit()
    cur.close()
    return {"detail": "OK", "published_from": history_id}


@router.delete("/blocs/{bloc_id}/draft", status_code=204)
def discard_bloc_draft(bloc_id: int, conn=Depends(get_db), _=Depends(require_module_admin("site_public"))):
    """Supprime tous les brouillons en cours pour ce bloc (entrées history action='draft' depuis le dernier update)."""
    cur = conn.cursor()
    cur.execute(
        "DELETE FROM blocs_contenu_history WHERE bloc_id=%s AND action='draft'",
        (bloc_id,)
    )
    conn.commit()
    cur.close()


@router.get("/pages/{page_id}/history")
def get_page_history(page_id: int, conn=Depends(get_db), _=Depends(require_module_admin("site_public"))):
    """Retourne la liste des versions d'une page, plus récentes d'abord."""
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT id, page_id, version_at, user_id, user_login, action, type, slug, titre, parent_id, ordre, dans_nav, actif "
        "FROM pages_nav_history WHERE page_id=%s ORDER BY version_at DESC, id DESC",
        (page_id,)
    )
    rows = cur.fetchall()
    cur.close()
    for r in rows:
        for k, v in r.items():
            if hasattr(v, "isoformat"):
                r[k] = v.isoformat()
    return rows


@router.post("/pages/{page_id}/restore/{history_id}")
def restore_page(page_id: int, history_id: int, conn=Depends(get_db), user=Depends(require_module_admin("site_public"))):
    """Restaure une page à une version antérieure (titre, parent_id, ordre, dans_nav, actif).
    Note : le slug et le type ne sont pas restaurés (ils sont structurels)."""
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM pages_nav_history WHERE id=%s AND page_id=%s", (history_id, page_id))
    h = cur.fetchone()
    cur.close()
    if not h:
        raise HTTPException(404, "Version introuvable pour cette page")
    cur = conn.cursor()
    cur.execute("SELECT id FROM pages_nav WHERE id=%s", (page_id,))
    exists = cur.fetchone() is not None
    cur.close()
    if not exists:
        raise HTTPException(400, "La page a été supprimée — la restauration de pages supprimées n'est pas supportée (utiliser la création)")
    _snapshot_page(conn, page_id, user, 'update')
    cur = conn.cursor()
    cur.execute(
        "UPDATE pages_nav SET titre=%s, parent_id=%s, ordre=%s, dans_nav=%s, actif=%s WHERE id=%s",
        (h["titre"], h["parent_id"], h["ordre"], h["dans_nav"], h["actif"], page_id)
    )
    conn.commit()
    cur.close()
    return {"detail": "OK", "restored_from": history_id, "version_at": h["version_at"].isoformat() if hasattr(h["version_at"], "isoformat") else h["version_at"]}
