import uuid, json, re, time, unicodedata
from typing import Optional
from fastapi import APIRouter, Depends, UploadFile, File, Form, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from db import get_db
from importers.parsers import (
    parse_unimarc_iso, parse_marcxml, parse_marc21,
    parse_dublincore, extract_preview
)
from routers.notices import _save_zones, fetch_notice
from routers.search import get_facets_cfg
from auth import get_current_user, require_module_admin
from services import acquisitions_suite as suite, code_barres, historique_catalogage as hist, import_profils, perimetre, statuts_exemplaire
import search_sync

router = APIRouter(prefix="/api/import", tags=["import"])

# Stockage temporaire des notices parsées (en mémoire, entre la prévisualisation
# et la confirmation). Une session n'est supprimée qu'à la confirmation de
# l'import : sans expiration, tout upload prévisualisé puis abandonné garderait
# le fichier entier en RAM jusqu'au redémarrage.
_SESSION_TTL = 1800  # 30 min
_sessions: dict[str, tuple[float, list[dict]]] = {}
# Profil et nom du fichier d'une session, le temps de la confirmation.
_contextes: dict[str, dict] = {}


def _purge_sessions() -> None:
    now = time.time()
    for sid in [s for s, (ts, _) in _sessions.items() if now - ts >= _SESSION_TTL]:
        del _sessions[sid]
        _contextes.pop(sid, None)


def _get_session(session_id: str):
    entry = _sessions.get(session_id)
    return entry[1] if entry else None

FORMAT_PARSERS = {
    "unimarc":    parse_unimarc_iso,
    "intermarc":  parse_unimarc_iso,   # même parseur
    "marc21":     parse_marc21,
    "marcxml":    parse_marcxml,
    "dublincore": parse_dublincore,
}


# ── Dédoublonnage multi-critères + protection des champs locaux ───────

def _sz(notice: dict, code: str, sub: str):
    """Valeur d'une sous-zone (1re occurrence) d'une notice parsée."""
    for z in notice.get("zones", []):
        if z["code"] == code:
            for s in z.get("sous_zones", []):
                if s["code"] == sub and (s.get("valeur") or "").strip():
                    return s["valeur"].strip()
    return None


def _criteres_doublon(conn, profil: Optional[dict] = None) -> list:
    """Critères essayés dans l'ordre : ceux du profil, à défaut ceux de l'établissement."""
    brut = (profil or {}).get("criteres_doublon")
    if not brut:
        cur = conn.cursor()
        cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='import_criteres_doublon'")
        r = cur.fetchone(); cur.close()
        brut = r[0] if r else ""
    criteres = [c.strip() for c in (brut or "").split(",") if c.strip() in import_profils.CRITERES_DOUBLON]
    return criteres or list(import_profils.CRITERES_DEFAUT)


def _notice_par_valeurs(cur, conditions: list) -> Optional[int]:
    """Notice dont chaque zone porte la valeur demandée : [(zone, sous-zone, valeur), …]."""
    jointures, valeurs = [], []
    for i, (zone, sous_zone, valeur) in enumerate(conditions):
        jointures.append(f"JOIN zones z{i} ON z{i}.notice_id=n.id AND z{i}.code=%s "
                         f"JOIN sous_zones s{i} ON s{i}.zone_id=z{i}.id AND s{i}.code=%s AND TRIM(s{i}.valeur)=%s ")
        valeurs += [zone, sous_zone, valeur]
    cur.execute(f"SELECT n.id FROM notices n {''.join(jointures)} WHERE n.statut!='supprime' LIMIT 1", valeurs)
    r = cur.fetchone()
    return r[0] if r else None


def _find_duplicate(cur, notice: dict, criteres: Optional[list] = None):
    """Recherche un doublon par critères successifs, réglés par l'établissement ou le profil.
    Retourne (id, raison) ou (None, None). La comparaison des textes s'appuie sur la
    collation de la base (insensible à la casse et aux accents)."""
    titre = _sz(notice, "200", "a")
    auteur = _sz(notice, "700", "a")
    for critere in criteres or import_profils.CRITERES_DEFAUT:
        trouve, raison = None, None
        if critere == "isbn" and _sz(notice, "010", "a"):
            trouve = _notice_par_valeurs(cur, [("010", "a", _sz(notice, "010", "a"))]) or suite.notice_par_code(cur, _sz(notice, "010", "a"))
            raison = "ISBN"
        elif critere == "ean" and _sz(notice, "073", "a"):
            trouve = _notice_par_valeurs(cur, [("073", "a", _sz(notice, "073", "a"))])
            raison = "EAN"
        elif critere == "issn" and _sz(notice, "011", "a"):
            trouve = _notice_par_valeurs(cur, [("011", "a", _sz(notice, "011", "a"))])
            raison = "ISSN"
        elif critere == "titre_auteur" and titre and auteur:
            trouve = _notice_par_valeurs(cur, [("200", "a", titre), ("700", "a", auteur)])
            raison = "titre + auteur"
        elif critere == "titre_auteur_editeur" and titre and auteur and _sz(notice, "210", "c"):
            trouve = _notice_par_valeurs(cur, [("200", "a", titre), ("700", "a", auteur), ("210", "c", _sz(notice, "210", "c"))])
            raison = "titre + auteur + éditeur"
        elif critere == "titre_edition" and titre and _sz(notice, "205", "a"):
            trouve = _notice_par_valeurs(cur, [("200", "a", titre), ("205", "a", _sz(notice, "205", "a"))])
            raison = "titre + édition"
        if trouve:
            return trouve, raison
    return None, None


def _zones_protegees(conn):
    """Codes des zones locales préservées au remplacement.

    La notation est interprétée par services.sudoc, seul endroit où cette règle
    est écrite : le circuit avec le catalogue collectif s'y adresse aussi, et une
    seconde implémentation finirait par s'en écarter.
    """
    from services import sudoc
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='import_zones_protegees'")
    r = cur.fetchone(); cur.close()
    return sudoc.zones_protegees((r[0] if r and r[0] else "9XX"))


def _est_protegee(code: str, codes_proteges: set) -> bool:
    from services import sudoc
    return sudoc.est_protegee(code, codes_proteges)


def _lire_profil(conn, profil_id: Optional[int]) -> Optional[dict]:
    if not profil_id:
        return None
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM import_profils WHERE id=%s AND actif=1", (profil_id,))
    ligne = cur.fetchone()
    cur.close()
    if not ligne:
        raise HTTPException(404, "Profil d'import introuvable")
    return import_profils.normaliser(ligne)


def _ouvrir_session(notices: list, profil: Optional[dict], fichier: str, user: dict) -> dict:
    if not notices:
        raise HTTPException(422, "Aucune notice trouvée dans le fichier.")
    if profil:
        notices = [import_profils.appliquer(n, profil) for n in notices]
    _purge_sessions()
    session_id = str(uuid.uuid4())
    _sessions[session_id] = (time.time(), notices)
    _contextes[session_id] = {"profil": profil, "fichier": fichier, "auteur": user.get("sub")}
    nb_exemplaires = 0
    if profil and profil.get("creer_exemplaires"):
        nb_exemplaires = sum(len(import_profils.exemplaires_de_notice(n, profil)) for n in notices)
    return {
        "session_id": session_id,
        "total": len(notices),
        "previews": [extract_preview(n) for n in notices[:10]],
        "nb_exemplaires": nb_exemplaires,
        "profil": {"id": profil["id"], "nom": profil["nom"], "doublon": profil["doublon"],
                   "creer_exemplaires": profil["creer_exemplaires"], "est_depot": profil["est_depot"],
                   "site_id": profil.get("site_id"), "fonds_id": profil.get("fonds_id"),
                   "lier_autorites": profil["lier_autorites"]} if profil else None,
    }


@router.post("/upload")
async def upload(
    file: UploadFile = File(...),
    format: str = Form("unimarc"),
    profil_id: Optional[int] = Form(None),
    conn=Depends(get_db),
    user=Depends(require_module_admin("catalogage")),
):
    profil = _lire_profil(conn, profil_id)
    format_lu = profil["format"] if profil else format
    data = await file.read()
    try:
        if format_lu == "csv":
            if not profil:
                raise HTTPException(400, "Un fichier tabulé se charge avec un profil qui déclare ses colonnes.")
            notices = import_profils.parse_tabule(data, profil)
        elif format_lu in FORMAT_PARSERS:
            notices = FORMAT_PARSERS[format_lu](data)
        else:
            raise HTTPException(400, f"Format inconnu. Valeurs : {list(FORMAT_PARSERS)}")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(422, f"Erreur de parsing : {e}")
    return _ouvrir_session(notices, profil, file.filename or "", user)


@router.post("/profils/{profil_id}/recuperer", summary="Récupérer une notice chez le fournisseur",
             description="Télécharge la notice d'un ISBN à l'adresse déclarée dans le profil, puis ouvre l'aperçu d'import habituel.")
def recuperer_notice(profil_id: int, isbn: str = Query(...), conn=Depends(get_db), user=Depends(require_module_admin("catalogage"))):
    profil = _lire_profil(conn, profil_id)
    if not profil.get("url_notice"):
        raise HTTPException(400, "Ce profil ne déclare aucune adresse de fournisseur")
    data = import_profils.recuperer(profil["url_notice"], isbn)
    try:
        if profil["format"] == "csv":
            notices = import_profils.parse_tabule(data, profil)
        else:
            notices = FORMAT_PARSERS[profil["format"]](data)
    except Exception as e:
        raise HTTPException(422, f"Réponse illisible : {e}")
    return _ouvrir_session(notices, profil, f"{profil['nom']} {isbn}", user)


def _creer_exemplaires(cur, notice: dict, notice_id: int, profil: dict, site_defaut, fonds_id, statut, depot_id,
                       titre: str, sites_agent=None) -> tuple:
    """Crée les exemplaires de la notice. Rend (créés, motifs des refus)."""
    crees, refus = 0, []
    for ex in import_profils.exemplaires_de_notice(notice, profil):
        site_id = import_profils.site_de_code(cur, ex["site_code"], site_defaut)
        if not site_id:
            refus.append(f"Exemplaire {ex['code_barres'] or 'sans code'} : aucune bibliothèque de rattachement")
            continue
        if sites_agent is not None and site_id not in sites_agent:
            refus.append(f"Exemplaire {ex['code_barres'] or 'sans code'} : cette bibliothèque sort de votre périmètre")
            continue
        code = ex["code_barres"]
        if code:
            cur.execute("SELECT id FROM exemplaires WHERE code_barres=%s", (code,))
            if cur.fetchone():
                refus.append(f"Exemplaire {code} : ce code-barres existe déjà")
                continue
        statut_ex = statut or "disponible"
        cur.execute("INSERT INTO exemplaires (notice_id, site_id, fonds_id, code_barres, cote, section, localisation, "
                    "type_doc, statut, pret_possible, reservable, date_acquisition, note, mode_acquisition) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,1,1,CURDATE(),%s,'autre')",
                    (notice_id, site_id, fonds_id, code, ex["cote"], ex["section"], ex["localisation"],
                     ex["type_doc"], statut_ex, ex["note"]))
        ex_id = cur.lastrowid
        if depot_id:
            cur.execute("INSERT INTO depot_exemplaires (depot_id, exemplaire_id, code_barres, titre) VALUES (%s,%s,%s,%s)",
                        (depot_id, ex_id, code, (titre or "")[:255]))
        crees += 1
    return crees, refus


class ConfirmIn(BaseModel):
    site_id: Optional[int] = None
    fonds_id: Optional[int] = None
    lier_autorites: Optional[bool] = None
    depot_nom: Optional[str] = None
    date_retour_prevue: Optional[str] = None


@router.post("/confirm/{session_id}")
def confirm_import(
    session_id: str,
    matching: str = "none",   # none | isbn | replace
    body: Optional[ConfirmIn] = None,
    conn=Depends(get_db),
    user=Depends(require_module_admin("catalogage")),
):
    """
    Confirme l'import d'une session. Le doublon est recherché selon les critères
    réglés par l'établissement ou par le profil.

    - **matching=none** : toujours ajouter (comportement par défaut)
    - **matching=isbn** : ignorer si un doublon existe déjà
    - **matching=replace** : remplacer la notice existante en **préservant ses
      zones locales** (paramètre `import_zones_protegees`, 9XX par défaut)

    Un profil qui lit la 995 crée les exemplaires ; le compte rendu garde le sort de
    chaque notice et le motif de chaque refus.
    """
    _purge_sessions()
    notices = _get_session(session_id)
    if notices is None:
        raise HTTPException(404, "Session introuvable ou expirée.")
    body = body or ConfirmIn()
    contexte = _contextes.get(session_id) or {}
    # Une session appartient à l'agent qui a chargé le fichier.
    if contexte.get("auteur") != user.get("sub"):
        raise HTTPException(404, "Session introuvable ou expirée.")
    profil = contexte.get("profil")

    cur = conn.cursor()
    facets_cfg = get_facets_cfg(conn)
    codes_proteges = _zones_protegees(conn)
    if profil and profil.get("zones_protegees"):
        from services import sudoc
        codes_proteges = sudoc.zones_protegees(profil["zones_protegees"])
    criteres = _criteres_doublon(conn, profil)
    imported = skipped = replaced = errors = 0
    nb_exemplaires = 0
    # L'historique d'un import s'écrit à la fin, en une seule requête pour tout
    # le lot : une ligne par notice suffit à savoir d'où elle vient, et l'écriture
    # groupée est ce qui rend la trace indolore sur les gros fichiers.
    lignes_hist: list = []
    rapport: list = []
    notices_ecrites: list = []

    avec_exemplaires = bool(profil and profil.get("creer_exemplaires"))
    site_defaut = body.site_id or (profil or {}).get("site_id")
    fonds_id = body.fonds_id or (profil or {}).get("fonds_id")
    statut_ex = (profil or {}).get("statut_exemplaire") or None
    # Toute bibliothèque nommée, par le corps ou par le profil, se contrôle : avec ou sans
    # exemplaires, avec ou sans dépôt. Le compte rendu la cite et le dépôt s'y rattache.
    if site_defaut:
        site_defaut = perimetre.site_cible(conn, user, site_defaut)
    sites_agent = perimetre.sites_du_compte(conn, user)
    depot_id = None
    if profil and profil.get("est_depot"):
        if not site_defaut:
            cur.close()
            raise HTTPException(400, "Un dépôt se rattache à une bibliothèque : choisissez-la.")
        cur.execute("INSERT INTO depots_externes (nom, site_id, fonds_id, profil_id, date_arrivee, date_retour_prevue, created_by) "
                    "VALUES (%s,%s,%s,%s,CURDATE(),%s,%s)",
                    ((body.depot_nom or f"{profil['nom']} {contexte.get('fichier') or ''}").strip()[:160], site_defaut,
                     fonds_id, profil["id"], body.date_retour_prevue or None, user.get("login", "")))
        depot_id = cur.lastrowid
        conn.commit()

    for rang, notice_brute in enumerate(notices):
        # La 995 décrit des exemplaires : elle entre en table, non dans les zones de la notice.
        notice = import_profils.sans_995(notice_brute) if avec_exemplaires else notice_brute
        titre = _sz(notice, "200", "a") or _sz(notice, "245", "a") or ""
        try:
            # Recherche d'un doublon multi-critères
            existing_id = None
            raison = None
            if matching in ("isbn", "replace"):
                existing_id, raison = _find_duplicate(cur, notice, criteres)

            if existing_id:
                motifs = []
                if matching == "replace":
                    # Remplacement protégeant les zones locales : on ne supprime
                    # que les zones NON protégées et on n'écrase pas le local.
                    cur.execute("SELECT id, code FROM zones WHERE notice_id=%s", (existing_id,))
                    for zid, zcode in cur.fetchall():
                        if not _est_protegee(zcode, codes_proteges):
                            cur.execute("DELETE FROM zones WHERE id=%s", (zid,))
                    incoming = [z for z in notice["zones"] if not _est_protegee(z["code"], codes_proteges)]
                    _save_zones(cur, existing_id, _zones_to_pydantic(incoming))
                if avec_exemplaires:
                    crees, motifs = _creer_exemplaires(cur, notice_brute, existing_id, profil, site_defaut, fonds_id,
                                                       statut_ex, depot_id, titre, sites_agent)
                    nb_exemplaires += crees
                conn.commit()
                if matching == "isbn":
                    skipped += 1
                    rapport.append((rang, titre, "ignoree", existing_id, "; ".join([f"Doublon ({raison})"] + motifs)))
                    continue
                # Après le commit seulement : une notice dont l'écriture a
                # échoué et qui repart en arrière ne doit pas laisser de trace.
                lignes_hist.append((existing_id, "modification", "import_remplacement",
                                    None, None, "import", None,
                                    "Notice remplacée par un import (zones locales préservées)"))
                full = fetch_notice(conn, existing_id)
                try:
                    search_sync.index_notice(full, facets_cfg)
                except Exception:
                    pass
                replaced += 1
                notices_ecrites.append(existing_id)
                rapport.append((rang, titre, "remplacee", existing_id, "; ".join([f"Doublon ({raison})"] + motifs)))
                continue

            # Insertion normale
            cur.execute(
                "INSERT INTO notices (type_doc, statut) VALUES (%s, %s)",
                (notice.get("type_doc", "monographie"), "en_cours")
            )
            notice_id = cur.lastrowid
            _save_zones(cur, notice_id, _zones_to_pydantic(notice["zones"]))
            motifs = []
            if avec_exemplaires:
                crees, motifs = _creer_exemplaires(cur, notice_brute, notice_id, profil, site_defaut, fonds_id,
                                                   statut_ex, depot_id, titre, sites_agent)
                nb_exemplaires += crees
            conn.commit()
            lignes_hist.append((notice_id, "import", "type_doc", None,
                                notice.get("type_doc", "monographie"), "import", None,
                                "Chargement d'un fichier de notices"))
            full = fetch_notice(conn, notice_id)
            try:
                search_sync.index_notice(full, facets_cfg)
            except Exception:
                pass
            imported += 1
            notices_ecrites.append(notice_id)
            rapport.append((rang, titre, "importee", notice_id, "; ".join(motifs) or None))
        except Exception as e:
            conn.rollback()
            errors += 1
            rapport.append((rang, titre, "erreur", None, str(e)[:480]))

    # Écriture groupée de la trace, par tranches : un INSERT géant sur un fichier
    # de plusieurs centaines de milliers de notices dépasserait max_allowed_packet.
    for debut in range(0, len(lignes_hist), 2000):
        hist.journal_notice_lignes(cur, lignes_hist[debut:debut + 2000], user=user)
    if lignes_hist:
        conn.commit()

    # Le rapport des échanges garde le motif de chaque notice écartée : le compteur seul n'explique rien.
    refus = [{"ligne": r[0] + 1, "titre": r[1] or "Sans titre", "motif": r[4]} for r in rapport if r[2] in ("ignoree", "erreur")]
    cur.execute("INSERT INTO echanges_rapports (sens, objet, fichier, agent_login, nb_lignes, nb_reussies, nb_refus, detail) "
                "VALUES ('import','Notices',%s,%s,%s,%s,%s,%s)",
                ((contexte.get("fichier") or "")[:255] or None, (user or {}).get("login", ""),
                 imported + replaced + skipped + errors, imported + replaced, skipped + errors,
                 json.dumps(refus[:2000], ensure_ascii=False)))
    conn.commit()
    # Contrôle des autorités au passage : les zones écrites se lient aux autorités du catalogue.
    lier = body.lier_autorites if body.lier_autorites is not None else bool((profil or {}).get("lier_autorites"))
    autorites = 0
    if lier and notices_ecrites:
        from services.autorites_backfill import backfill
        for debut in range(0, len(notices_ecrites), 1000):
            r = backfill(conn, notice_ids=notices_ecrites[debut:debut + 1000])
            autorites += int(r.get("liens") or 0)
        conn.commit()

    cur.execute("INSERT INTO import_rapports (profil_id, profil_nom, fichier, site_id, total, importees, remplacees, ignorees, "
                "erreurs, exemplaires, autorites, created_by) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                ((profil or {}).get("id"), (profil or {}).get("nom"), (contexte.get("fichier") or "")[:255], site_defaut,
                 len(notices), imported, replaced, skipped, errors, nb_exemplaires, autorites, user.get("login", "")))
    rapport_id = cur.lastrowid
    for debut in range(0, len(rapport), 1000):
        cur.executemany("INSERT INTO import_rapport_lignes (rapport_id, rang, titre, resultat, notice_id, motif) "
                        "VALUES (%s,%s,%s,%s,%s,%s)",
                        [(rapport_id, r[0] + 1, (r[1] or "")[:255], r[2], r[3], r[4]) for r in rapport[debut:debut + 1000]])
    conn.commit()
    cur.close()
    del _sessions[session_id]
    _contextes.pop(session_id, None)

    return {"imported": imported, "skipped": skipped, "replaced": replaced, "errors": errors,
            "refus": refus[:200], "exemplaires": nb_exemplaires, "autorites_liees": autorites, "rapport_id": rapport_id, "depot_id": depot_id}


# ── Comptes rendus ────────────────────────────────────────────────────────────

@router.get("/rapports", summary="Comptes rendus des derniers imports")
def lister_rapports(limite: int = Query(50, le=200), conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM import_rapports ORDER BY id DESC LIMIT %s", (limite,))
    lignes = cur.fetchall()
    cur.close()
    for l in lignes:
        l["created_at"] = str(l["created_at"])
    return lignes


@router.get("/rapports/{rapport_id}", summary="Sort de chaque notice d'un import")
def lire_rapport(rapport_id: int, resultat: str = "", format: str = "json", conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM import_rapports WHERE id=%s", (rapport_id,))
    entete = cur.fetchone()
    if not entete:
        cur.close(); raise HTTPException(404, "Compte rendu introuvable")
    entete["created_at"] = str(entete["created_at"])
    sql, vals = "SELECT rang, titre, resultat, notice_id, motif FROM import_rapport_lignes WHERE rapport_id=%s", [rapport_id]
    if resultat:
        sql += " AND resultat=%s"; vals.append(resultat)
    cur.execute(sql + " ORDER BY rang LIMIT 20000", vals)
    lignes = cur.fetchall()
    cur.close()
    if format == "csv":
        from routers.acquisitions_suivi_router import _tableur
        return _tableur(["Rang", "Titre", "Résultat", "Notice", "Motif"],
                        [[l["rang"], l["titre"], l["resultat"], l["notice_id"], l["motif"]] for l in lignes],
                        "csv", f"import_{rapport_id}")
    return {**entete, "lignes": lignes}


# ── Profils ──────────────────────────────────────────────────────────────────

class ProfilIn(BaseModel):
    code: str
    nom: str
    description: Optional[str] = None
    format: str = "unimarc"
    separateur: str = ";"
    encodage: str = "utf-8"
    type_doc: Optional[str] = None
    colonnes: dict = {}
    renommages: dict = {}
    zones_ignorees: Optional[str] = None
    zones_ajoutees: list = []
    creer_exemplaires: bool = False
    correspondance_995: dict = {}
    correspondance_valeurs: dict = {}
    site_id: Optional[int] = None
    fonds_id: Optional[int] = None
    statut_exemplaire: Optional[str] = None
    doublon: str = "none"
    criteres_doublon: Optional[str] = None
    lier_autorites: bool = False
    zones_protegees: Optional[str] = None
    url_notice: Optional[str] = None
    est_depot: bool = False
    actif: bool = True


def _valeurs_profil(cur, b: ProfilIn) -> tuple:
    if b.format not in import_profils.FORMATS:
        raise HTTPException(400, "Format inconnu")
    if b.doublon not in ("none", "isbn", "replace"):
        raise HTTPException(400, "Stratégie de doublon inconnue")
    if b.format == "csv" and not b.colonnes:
        raise HTTPException(400, "Un fichier tabulé demande au moins une colonne")
    if b.url_notice and not b.url_notice.startswith("https://"):
        raise HTTPException(400, "L'adresse du fournisseur doit commencer par https://")
    if b.statut_exemplaire:
        statuts_exemplaire.exiger(cur, "statut", b.statut_exemplaire)
    for c in (b.criteres_doublon or "").split(","):
        if c.strip() and c.strip() not in import_profils.CRITERES_DOUBLON:
            raise HTTPException(400, f"Critère de doublon inconnu : {c.strip()}")
    return (b.nom.strip(), b.description, b.format, b.separateur or ";", b.encodage or "utf-8", b.type_doc or None,
            json.dumps(b.colonnes, ensure_ascii=False), json.dumps(b.renommages), b.zones_ignorees or None,
            json.dumps(b.zones_ajoutees, ensure_ascii=False), int(b.creer_exemplaires), json.dumps(b.correspondance_995),
            json.dumps(b.correspondance_valeurs, ensure_ascii=False), b.site_id, b.fonds_id, b.statut_exemplaire or None,
            b.doublon, b.criteres_doublon or None, int(b.lier_autorites), b.zones_protegees or None, b.url_notice or None,
            int(b.est_depot), int(b.actif))


_COLONNES_PROFIL = ("nom", "description", "format", "separateur", "encodage", "type_doc", "colonnes", "renommages",
                    "zones_ignorees", "zones_ajoutees", "creer_exemplaires", "correspondance_995", "correspondance_valeurs",
                    "site_id", "fonds_id", "statut_exemplaire", "doublon", "criteres_doublon", "lier_autorites",
                    "zones_protegees", "url_notice", "est_depot", "actif")


@router.get("/profils", summary="Profils d'import")
def lister_profils(actifs: bool = False, conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM import_profils " + ("WHERE actif=1 " if actifs else "") + "ORDER BY systeme DESC, nom")
    lignes = [import_profils.normaliser(l) for l in cur.fetchall()]
    cur.close()
    return lignes


@router.post("/profils", status_code=201, summary="Créer un profil d'import")
def creer_profil(body: ProfilIn, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    if not statuts_exemplaire.code_valide(body.code) or not body.nom.strip():
        raise HTTPException(400, "Code de 2 à 40 lettres minuscules, chiffres ou tirets bas, et nom obligatoire")
    cur = conn.cursor()
    cur.execute("SELECT 1 FROM import_profils WHERE code=%s", (body.code,))
    if cur.fetchone():
        cur.close(); raise HTTPException(409, "Ce code de profil existe déjà")
    valeurs = _valeurs_profil(cur, body)
    marques = ",".join(["%s"] * (len(valeurs) + 1))
    cur.execute(f"INSERT INTO import_profils (code, {','.join(_COLONNES_PROFIL)}) VALUES ({marques})", (body.code,) + valeurs)
    pid = cur.lastrowid
    conn.commit(); cur.close()
    return {"id": pid}


@router.put("/profils/{profil_id}", summary="Modifier un profil d'import")
def modifier_profil(profil_id: int, body: ProfilIn, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor()
    valeurs = _valeurs_profil(cur, body)
    cur.execute("SELECT 1 FROM import_profils WHERE id=%s", (profil_id,))
    if not cur.fetchone():
        cur.close(); raise HTTPException(404, "Profil introuvable")
    cur.execute(f"UPDATE import_profils SET {','.join(c + '=%s' for c in _COLONNES_PROFIL)} WHERE id=%s", valeurs + (profil_id,))
    conn.commit(); cur.close()
    return {"ok": True}


@router.delete("/profils/{profil_id}", summary="Supprimer un profil d'import")
def supprimer_profil(profil_id: int, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    cur = conn.cursor()
    cur.execute("SELECT systeme FROM import_profils WHERE id=%s", (profil_id,))
    ligne = cur.fetchone()
    if not ligne:
        cur.close(); raise HTTPException(404, "Profil introuvable")
    if ligne[0]:
        cur.close(); raise HTTPException(400, "Un profil livré se désactive, il ne se supprime pas")
    cur.execute("DELETE FROM import_profils WHERE id=%s", (profil_id,))
    conn.commit(); cur.close()
    return {"ok": True}


# ── Réglages de l'import ─────────────────────────────────────────────────────

@router.get("/reglages", summary="Critères de doublon et zones protégées")
def lire_reglages_import(conn=Depends(get_db), _=Depends(get_current_user)):
    cur = conn.cursor()
    cur.execute("SELECT cle, valeur FROM parametres_globaux WHERE cle IN ('import_criteres_doublon','import_zones_protegees')")
    lus = dict(cur.fetchall())
    cur.close()
    return {"criteres_doublon": lus.get("import_criteres_doublon") or ",".join(import_profils.CRITERES_DEFAUT),
            "zones_protegees": lus.get("import_zones_protegees") or "9XX",
            "criteres_disponibles": list(import_profils.CRITERES_DOUBLON)}


class ReglagesImportIn(BaseModel):
    criteres_doublon: str
    zones_protegees: str = "9XX"


@router.put("/reglages", summary="Régler les critères de doublon et les zones protégées")
def ecrire_reglages_import(body: ReglagesImportIn, conn=Depends(get_db), _=Depends(require_module_admin("catalogage"))):
    criteres = [c.strip() for c in body.criteres_doublon.split(",") if c.strip()]
    if not criteres or set(criteres) - set(import_profils.CRITERES_DOUBLON):
        raise HTTPException(400, "Choisissez au moins un critère connu")
    cur = conn.cursor()
    for cle, valeur in (("import_criteres_doublon", ",".join(criteres)), ("import_zones_protegees", body.zones_protegees or "9XX")):
        cur.execute("INSERT INTO parametres_globaux (cle, valeur) VALUES (%s,%s) ON DUPLICATE KEY UPDATE valeur=VALUES(valeur)", (cle, valeur))
    conn.commit(); cur.close()
    return {"ok": True}


@router.get("/preview-match/{session_id}")
def preview_match(session_id: str, conn=Depends(get_db), user=Depends(get_current_user)):
    """Aperçu de dédoublonnage avant import : pour chaque notice de la session,
    renvoie ses champs-clés (titre, auteur, ISBN) et, le cas échéant, le doublon
    détecté (avec sa raison), pour comparaison côte à côte avant confirmation."""
    _purge_sessions()
    notices = _get_session(session_id)
    if notices is None or (_contextes.get(session_id) or {}).get("auteur") != user.get("sub"):
        raise HTTPException(404, "Session introuvable ou expirée.")
    cur = conn.cursor()
    out = []
    criteres = _criteres_doublon(conn, (_contextes.get(session_id) or {}).get("profil"))
    for notice in notices:
        dup_id, reason = _find_duplicate(cur, notice, criteres)
        match = None
        if dup_id:
            cur.execute(
                "SELECT "
                "(SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id AND sz.code='a' "
                " WHERE z.notice_id=%s AND z.code='200' LIMIT 1), "
                "(SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id AND sz.code='a' "
                " WHERE z.notice_id=%s AND z.code='700' LIMIT 1), "
                "(SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id AND sz.code='a' "
                " WHERE z.notice_id=%s AND z.code='010' LIMIT 1)",
                (dup_id, dup_id, dup_id))
            t, a, i = cur.fetchone()
            match = {"notice_id": dup_id, "titre": t, "auteur": a, "isbn": i, "raison": reason}
        out.append({
            "incoming": {"titre": _sz(notice, "200", "a"), "auteur": _sz(notice, "700", "a"),
                         "isbn": _sz(notice, "010", "a")},
            "match": match,
        })
    cur.close()
    nb_doublons = sum(1 for o in out if o["match"])
    return {"total": len(out), "doublons": nb_doublons, "items": out}


def _zones_to_pydantic(zones: list[dict]):
    """Convertit les dicts en objets compatibles avec _save_zones."""
    class _SZ:
        def __init__(self, d): self.code=d["code"]; self.valeur=d["valeur"]; self.position=d.get("position",0)
    class _Z:
        def __init__(self, d):
            self.code=d["code"]; self.ind1=d.get("ind1"," "); self.ind2=d.get("ind2"," ")
            self.position=d.get("position",0)
            self.sous_zones=[_SZ(s) for s in d.get("sous_zones",[])]
    return [_Z(z) for z in zones]
