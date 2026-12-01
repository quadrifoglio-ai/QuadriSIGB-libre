"""Console de reprise multi-bases : bases, paquets, réglages, correspondances, collisions,
comptes rendus, autorités.

Réservée à l'administration générale. Le rôle de démonstration en est exclu, y compris en
lecture : la console montre des lecteurs. Aucune de ces adresses n'est servie au site public.
Les paquets contiennent des données personnelles : ils vivent hors du dossier servi, et
la console permet de les détruire une fois la reprise close.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unicodedata
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from auth import get_current_user
from db import get_db, get_db_connection
from migration import autorites_lot, fusion, paquet as module_paquet, recouvrement, reglages, schema
from migration.paquet import Paquet, PaquetInvalide

router = APIRouter(prefix="/api/migration/reprise", tags=["migration"])

DOSSIER_PAQUETS = os.getenv("REPRISE_DIR", "/app/reprise_paquets")
FAMILLES = ("site", "statut_exemplaire", "section", "type_exemplaire", "type_cote", "categorie", "type_abonnement",
            "type_usager", "actif_lecteur", "sexe", "csp", "terme")
DECISIONS = ("prefixer", "nouvelle_valeur", "ecarter", "meme_compte")
NATURES = ("rejet", "non_recouverte", "doublon", "doublon_douteux", "avertissement")
DELAI_TACHE_MUETTE = 900  # secondes sans nouvelle avant de déclarer une tâche interrompue


def administrateur(user=Depends(get_current_user)):
    """Administrateur général, compte réel. La démonstration voit tout en lecture ailleurs, pas ici."""
    if user.get("role") != "admin_general":
        raise HTTPException(403, "Console de reprise réservée aux administrateurs.")
    return user


def _schema(conn=Depends(get_db)):
    schema.assurer(conn)
    return conn


def _base(conn, base_id: int) -> dict:
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM reprise_bases WHERE id=%s", (base_id,))
    base = cur.fetchone()
    cur.close()
    if not base:
        raise HTTPException(404, "Base inconnue.")
    return base


def _dates(ligne: dict) -> dict:
    return {k: (str(v) if hasattr(v, "isoformat") else v) for k, v in ligne.items()}


# ── Bases ─────────────────────────────────────────────────────────────────────

class BaseIn(BaseModel):
    code: str
    libelle: str
    prefixe: str
    logiciel: Optional[str] = None
    site_id: Optional[int] = None
    ordre: int = 100


def _valider_base(body: BaseIn) -> None:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", body.code or ""):
        raise HTTPException(400, "Le code de la base s'écrit en lettres et chiffres, sans espace.")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,24}", body.prefixe or ""):
        raise HTTPException(400, "Le préfixe s'écrit en lettres et chiffres, sans espace ni deux-points.")
    if not (body.libelle or "").strip():
        raise HTTPException(400, "Le nom de la bibliothèque est requis.")


@router.get("/bases", summary="Bases de la campagne, avec leur dernier compte rendu")
def lister_bases(conn=Depends(_schema), _=Depends(administrateur)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT b.id, b.code, b.libelle, b.prefixe, b.logiciel, b.site_id, b.ordre, b.cloturee, b.paquet_nom, "
                "b.paquet_empreinte, b.paquet_recu_le, b.paquet_detruit_le, b.manifest, s.nom AS site_nom "
                "FROM reprise_bases b LEFT JOIN sites s ON s.id=b.site_id ORDER BY b.ordre, b.code")
    bases = [_dates(b) for b in cur.fetchall()]
    for b in bases:
        b["manifest"] = json.loads(b["manifest"]) if b.get("manifest") else None
        cur.execute("SELECT id, mode, statut, debut, fin FROM reprise_comptes_rendus WHERE base_id=%s ORDER BY id DESC LIMIT 1", (b["id"],))
        dernier = cur.fetchone()
        b["dernier_compte_rendu"] = _dates(dernier) if dernier else None
        cur.execute("SELECT COUNT(*) AS n FROM reprise_collisions WHERE base_id=%s AND decision IS NULL", (b["id"],))
        b["collisions_a_decider"] = cur.fetchone()["n"]
    cur.close()
    return bases


@router.post("/bases", status_code=201, summary="Déclarer une base à reprendre")
def creer_base(body: BaseIn, conn=Depends(_schema), _=Depends(administrateur)):
    _valider_base(body)
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM reprise_bases WHERE code=%s OR prefixe=%s", (body.code, body.prefixe))
    if cur.fetchone()[0]:
        cur.close()
        raise HTTPException(409, "Ce code ou ce préfixe est déjà pris : deux bases ne peuvent pas partager un préfixe.")
    cur.execute("INSERT INTO reprise_bases (code, libelle, prefixe, logiciel, site_id, ordre) VALUES (%s,%s,%s,%s,%s,%s)",
                (body.code, body.libelle.strip(), body.prefixe, body.logiciel, body.site_id, body.ordre))
    ident = cur.lastrowid
    conn.commit()
    cur.close()
    return {"id": ident}


@router.put("/bases/{base_id}", summary="Modifier une base")
def modifier_base(base_id: int, body: BaseIn, conn=Depends(_schema), _=Depends(administrateur)):
    _valider_base(body)
    base = _base(conn, base_id)
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM migration_map WHERE base=%s", (base["code"],))
    deja_chargee = cur.fetchone()[0] > 0
    if deja_chargee and (body.code != base["code"] or body.prefixe != base["prefixe"]):
        cur.close()
        raise HTTPException(409, "Cette base a des lignes chargées : videz-la avant de changer son code ou son préfixe.")
    cur.execute("SELECT COUNT(*) FROM reprise_bases WHERE (code=%s OR prefixe=%s) AND id<>%s", (body.code, body.prefixe, base_id))
    if cur.fetchone()[0]:
        cur.close()
        raise HTTPException(409, "Ce code ou ce préfixe est déjà pris.")
    cur.execute("UPDATE reprise_bases SET code=%s, libelle=%s, prefixe=%s, logiciel=%s, site_id=%s, ordre=%s WHERE id=%s",
                (body.code, body.libelle.strip(), body.prefixe, body.logiciel, body.site_id, body.ordre, base_id))
    conn.commit()
    cur.close()
    return {"ok": True}


@router.delete("/bases/{base_id}", summary="Retirer une base sans ligne chargée")
def retirer_base(base_id: int, conn=Depends(_schema), _=Depends(administrateur)):
    base = _base(conn, base_id)
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM migration_map WHERE base=%s", (base["code"],))
    if cur.fetchone()[0]:
        cur.close()
        raise HTTPException(409, "Cette base a des lignes chargées : videz-la d'abord.")
    _detruire_fichier(base)
    cur.execute("DELETE FROM reprise_collisions WHERE base_id=%s", (base_id,))
    cur.execute("DELETE FROM reprise_correspondances WHERE base_id=%s", (base_id,))
    cur.execute("DELETE FROM reprise_bases WHERE id=%s", (base_id,))
    conn.commit()
    cur.close()
    return {"ok": True}


def _detruire_fichier(base: dict) -> bool:
    chemin = base.get("paquet_chemin")
    if chemin and os.path.exists(chemin):
        os.remove(chemin)
        return True
    return False


def _preparer_dossier() -> None:
    """Docker crée un dossier monté à son nom, en 755. Sous un compte sans privilège, le dépôt
    dit alors à l'administrateur ce qu'il faut faire, au lieu d'une erreur interne."""
    try:
        os.makedirs(DOSSIER_PAQUETS, mode=0o700, exist_ok=True)
        os.chmod(DOSSIER_PAQUETS, 0o700)
    except OSError:
        raise HTTPException(503, f"Le dossier des paquets ({DOSSIER_PAQUETS}) n'est pas accessible en écriture : "
                                 "rendez-le à l'utilisateur du service, puis déposez de nouveau le paquet.")


def _installer_paquet(conn, base_id: int, provisoire: str, chemin: str, nom: str, empreinte: str, manifest: dict) -> None:
    os.chmod(provisoire, 0o600)
    os.replace(provisoire, chemin)
    cur = conn.cursor()
    cur.execute("UPDATE reprise_bases SET paquet_nom=%s, paquet_chemin=%s, paquet_empreinte=%s, paquet_recu_le=NOW(), "
                "paquet_detruit_le=NULL, manifest=%s, logiciel=COALESCE(logiciel,%s) WHERE id=%s",
                (nom[:255], chemin, empreinte, json.dumps(manifest, ensure_ascii=False),
                 (manifest.get("base") or {}).get("logiciel"), base_id))
    conn.commit()
    cur.close()


@router.post("/bases/{base_id}/paquet", summary="Déposer le paquet d'une base")
async def deposer_paquet(base_id: int, fichier: UploadFile = File(...), conn=Depends(_schema), _=Depends(administrateur)):
    base = _base(conn, base_id)
    _preparer_dossier()
    chemin = os.path.join(DOSSIER_PAQUETS, f"base_{base_id}.zip")
    provisoire = chemin + ".partiel"
    empreinte = hashlib.sha256()
    with open(provisoire, "wb") as sortie:
        recu = 0
        while bloc := await fichier.read(1024 * 1024):
            recu += len(bloc)
            if recu > module_paquet.TAILLE_MAX:
                sortie.close()
                os.remove(provisoire)
                raise HTTPException(413, "Archive trop volumineuse.")
            sortie.write(bloc)
            empreinte.update(bloc)
    try:
        with Paquet(provisoire) as p:
            manifest = p.manifest
            depose = (manifest.get("base") or {}).get("code")
            if manifest.get("version") != "2.0":
                raise PaquetInvalide(f"Version de paquet non prise en charge : {manifest.get('version')}.")
    except PaquetInvalide as e:
        os.remove(provisoire)
        raise HTTPException(400, str(e))
    if depose and depose != base["code"]:
        os.remove(provisoire)
        raise HTTPException(400, f"Ce paquet porte la base « {depose} », pas « {base['code']} ».")
    _installer_paquet(conn, base_id, provisoire, chemin, fichier.filename or "", empreinte.hexdigest(), manifest)
    return {"manifest": manifest, "empreinte": empreinte.hexdigest()}


# ── Connecteurs par exports tabulaires ───────────────────────────────────────
#
# Un connecteur vit dans son propre dépôt, que l'instance monte en lecture. La console règle sa
# correspondance à l'écran et le lance sur les exports déposés : le paquet rejoint alors la base.

DEPOT_CONNECTEURS = os.getenv("QUADRI_MIGRATION_DIR", "/quadri-migration")
CONNECTEURS_EXPORTS = {"syrtis": "Syrtis", "decalog": "Decalog"}
EXPORTS = ("exemplaires", "lecteurs", "prets", "reservations", "abonnements", "etats", "fascicules",
           "historique", "amendes", "autorites")
DELAI_CONVERSION = 1800


def _programme_connecteur(code: str) -> str:
    if code not in CONNECTEURS_EXPORTS:
        raise HTTPException(404, "Connecteur inconnu.")
    return os.path.join(DEPOT_CONNECTEURS, "connecteurs", code, "convertir.py")


def _correspondance_defaut(code: str) -> Optional[dict]:
    chemin = os.path.join(os.path.dirname(_programme_connecteur(code)), "correspondance_defaut.json")
    try:
        with open(chemin, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _correspondance_reglee(conn, code: str) -> Optional[dict]:
    cur = conn.cursor()
    cur.execute("SELECT contenu FROM reprise_correspondances_connecteur WHERE logiciel=%s", (code,))
    ligne = cur.fetchone()
    cur.close()
    return json.loads(ligne[0]) if ligne else None


def _controler_correspondance(contenu: dict) -> None:
    fichiers = contenu.get("fichiers")
    if not isinstance(fichiers, dict) or not fichiers:
        raise HTTPException(422, "La correspondance doit décrire au moins un export.")
    for nom, regle in fichiers.items():
        colonnes = regle.get("colonnes") if isinstance(regle, dict) else None
        if not isinstance(colonnes, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in colonnes.items()):
            raise HTTPException(422, f"Export {nom} : chaque colonne doit nommer une cible en texte.")
    zone = contenu.get("zone_995", {})
    if not isinstance(zone, dict) or not all(isinstance(v, str) for v in zone.values()):
        raise HTTPException(422, "Zone 995 : chaque sous-zone doit nommer une cible en texte.")


@router.get("/connecteurs", summary="Connecteurs lancés depuis la console")
def lister_connecteurs(conn=Depends(_schema), _=Depends(administrateur)):
    cur = conn.cursor()
    cur.execute("SELECT logiciel FROM reprise_correspondances_connecteur")
    reglees = {ligne[0] for ligne in cur.fetchall()}
    cur.close()
    return [{"code": code, "libelle": libelle, "disponible": os.path.isfile(_programme_connecteur(code)), "reglee": code in reglees}
            for code, libelle in CONNECTEURS_EXPORTS.items()]


@router.get("/connecteurs/{code}/correspondance", summary="Correspondance du connecteur, réglée ou par défaut")
def lire_correspondance_connecteur(code: str, conn=Depends(_schema), _=Depends(administrateur)):
    defaut = _correspondance_defaut(code)
    reglee = _correspondance_reglee(conn, code)
    if reglee is None and defaut is None:
        raise HTTPException(409, "Le dépôt des connecteurs n'est pas monté sur cette instance : indiquez son chemin par QUADRI_MIGRATION_DIR.")
    return {"contenu": reglee if reglee is not None else defaut, "reglee": reglee is not None, "exports": ["notices", *EXPORTS]}


@router.put("/connecteurs/{code}/correspondance", summary="Régler la correspondance du connecteur")
def ecrire_correspondance_connecteur(code: str, contenu: dict, conn=Depends(_schema), _=Depends(administrateur)):
    _programme_connecteur(code)
    _controler_correspondance(contenu)
    cur = conn.cursor()
    cur.execute("INSERT INTO reprise_correspondances_connecteur (logiciel, contenu) VALUES (%s,%s) ON DUPLICATE KEY UPDATE contenu=VALUES(contenu)",
                (code, json.dumps(contenu, ensure_ascii=False)))
    conn.commit()
    cur.close()
    return {"ok": True}


@router.delete("/connecteurs/{code}/correspondance", summary="Revenir à la correspondance par défaut")
def retirer_correspondance_connecteur(code: str, conn=Depends(_schema), _=Depends(administrateur)):
    _programme_connecteur(code)
    cur = conn.cursor()
    cur.execute("DELETE FROM reprise_correspondances_connecteur WHERE logiciel=%s", (code,))
    conn.commit()
    cur.close()
    return {"ok": True}


@router.post("/connecteurs/{code}/colonnes", summary="Colonnes d'un export, sans ses données",
             description="Lit la seule ligne d'en-tête : l'écran dit quelles colonnes reçues n'ont pas de cible.")
async def colonnes_d_un_export(code: str, export: str = Form(...), fichier: UploadFile = File(...), conn=Depends(_schema), _=Depends(administrateur)):
    _programme_connecteur(code)
    debut = await fichier.read(256 * 1024)
    for encodage in ("utf-8-sig", "cp1252"):
        try:
            texte = debut.decode(encodage)
            break
        except UnicodeDecodeError:
            continue
    entete = (texte.splitlines() or [""])[0]
    separateur = max(";\t,|", key=entete.count)
    noms = [n.strip() for n in next(csv.reader(io.StringIO(entete), delimiter=separateur), []) if n.strip()]
    contenu = _correspondance_reglee(conn, code) or _correspondance_defaut(code) or {}
    colonnes = {_plier(k): v for k, v in ((contenu.get("fichiers") or {}).get(export) or {}).get("colonnes", {}).items()}
    return {"colonnes": [{"nom": nom, "cible": colonnes.get(_plier(nom))} for nom in noms]}


def _plier(texte: str) -> str:
    """Même comparaison que les connecteurs : sans accent, sans casse, sans ponctuation."""
    forme = "".join(c for c in unicodedata.normalize("NFKD", str(texte or "")) if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", " ", forme).strip()


def _lancer_connecteur(commande: list) -> subprocess.CompletedProcess:
    return subprocess.run(commande, cwd=DEPOT_CONNECTEURS, capture_output=True, text=True, timeout=DELAI_CONVERSION, check=False)


@router.post("/bases/{base_id}/convertir", summary="Convertir des exports en paquet, avec la correspondance réglée")
async def convertir_exports(base_id: int, connecteur: str = Form(...), unimarc: Optional[UploadFile] = File(None), notices: Optional[UploadFile] = File(None),
                            exemplaires: Optional[UploadFile] = File(None), lecteurs: Optional[UploadFile] = File(None), prets: Optional[UploadFile] = File(None),
                            reservations: Optional[UploadFile] = File(None), abonnements: Optional[UploadFile] = File(None), etats: Optional[UploadFile] = File(None),
                            fascicules: Optional[UploadFile] = File(None), historique: Optional[UploadFile] = File(None), amendes: Optional[UploadFile] = File(None),
                            autorites: Optional[UploadFile] = File(None), conn=Depends(_schema), _=Depends(administrateur)):
    base = _base(conn, base_id)
    programme = _programme_connecteur(connecteur)
    if not os.path.isfile(programme):
        raise HTTPException(409, "Le dépôt des connecteurs n'est pas monté sur cette instance : indiquez son chemin par QUADRI_MIGRATION_DIR.")
    if not unimarc and not notices:
        raise HTTPException(422, "Déposez les notices, en ISO 2709 ou en export tabulaire.")
    if connecteur != "syrtis" and not unimarc:
        raise HTTPException(422, "Ce connecteur lit les notices en ISO 2709.")
    contenu = _correspondance_reglee(conn, connecteur) or _correspondance_defaut(connecteur)
    if contenu is None:
        raise HTTPException(409, "Ce connecteur ne porte aucune correspondance.")
    _preparer_dossier()
    fichiers = {"unimarc": unimarc, "notices": notices, "exemplaires": exemplaires, "lecteurs": lecteurs, "prets": prets, "reservations": reservations,
                "abonnements": abonnements, "etats": etats, "fascicules": fascicules, "historique": historique, "amendes": amendes, "autorites": autorites}
    # Les exports nomment des lecteurs : ils ne survivent pas à la conversion.
    dossier = tempfile.mkdtemp(prefix="exports_", dir=DOSSIER_PAQUETS)
    try:
        chemin_correspondance = os.path.join(dossier, "correspondance.json")
        with open(chemin_correspondance, "w", encoding="utf-8") as f:
            json.dump(contenu, f, ensure_ascii=False)
        sortie = os.path.join(dossier, "paquet.zip")
        commande = [sys.executable, programme, "--code", base["code"], "--libelle", base["libelle"],
                    "--correspondance", chemin_correspondance, "--logiciel", CONNECTEURS_EXPORTS[connecteur], "--zip", sortie]
        for nom, envoi in fichiers.items():
            if not envoi:
                continue
            chemin = os.path.join(dossier, f"{nom}.depot")
            recu = 0
            with open(chemin, "wb") as destination:
                while bloc := await envoi.read(1024 * 1024):
                    recu += len(bloc)
                    if recu > module_paquet.TAILLE_MAX:
                        raise HTTPException(413, "Export trop volumineux.")
                    destination.write(bloc)
            commande += [f"--{nom}", chemin]
        try:
            bilan = await run_in_threadpool(_lancer_connecteur, commande)
        except subprocess.TimeoutExpired:
            raise HTTPException(504, "La conversion a dépassé le temps alloué : découpez les exports ou lancez le connecteur à part.")
        if bilan.returncode != 0 or not os.path.isfile(sortie):
            raise HTTPException(422, "Le connecteur a refusé ces exports : " + (bilan.stderr or bilan.stdout or "aucun détail")[-400:])
        with Paquet(sortie) as p:
            manifest = p.manifest
        empreinte = hashlib.sha256()
        with open(sortie, "rb") as f:
            while bloc := f.read(1024 * 1024):
                empreinte.update(bloc)
        chemin = os.path.join(DOSSIER_PAQUETS, f"base_{base_id}.zip")
        provisoire = chemin + ".partiel"
        shutil.move(sortie, provisoire)
        _installer_paquet(conn, base_id, provisoire, chemin, f"conversion {CONNECTEURS_EXPORTS[connecteur]}", empreinte.hexdigest(), manifest)
        return {"manifest": manifest, "empreinte": empreinte.hexdigest()}
    except PaquetInvalide as e:
        raise HTTPException(400, str(e))
    finally:
        shutil.rmtree(dossier, ignore_errors=True)


@router.delete("/bases/{base_id}/paquet", summary="Détruire la copie de travail du paquet")
def detruire_paquet(base_id: int, conn=Depends(_schema), _=Depends(administrateur)):
    base = _base(conn, base_id)
    detruit = _detruire_fichier(base)
    cur = conn.cursor()
    cur.execute("UPDATE reprise_bases SET paquet_chemin=NULL, paquet_detruit_le=NOW() WHERE id=%s", (base_id,))
    conn.commit()
    cur.close()
    return {"detruit": detruit}


@router.get("/bases/{base_id}/valeurs", summary="Valeurs codées du paquet, à faire correspondre")
def valeurs(base_id: int, conn=Depends(_schema), _=Depends(administrateur)):
    base = _base(conn, base_id)
    if not base.get("paquet_chemin"):
        raise HTTPException(400, "Aucun paquet déposé pour cette base.")
    try:
        with Paquet(base["paquet_chemin"]) as p:
            relevees = module_paquet.valeurs_rencontrees(p)
    except PaquetInvalide as e:
        raise HTTPException(400, str(e))
    cur = conn.cursor()
    cur.execute("SELECT base_id, famille, valeur_source, valeur_cible FROM reprise_correspondances WHERE base_id IN (0,%s) ORDER BY base_id", (base_id,))
    cibles = {(f, fusion._plier(s)): c for _b, f, s, c in cur.fetchall()}
    cur.close()
    return {famille: [{"valeur": v, "occurrences": n, "cible": cibles.get((famille, fusion._plier(v)))}
                      for v, n in sorted(vals.items())] for famille, vals in relevees.items()}


# ── Exécution ─────────────────────────────────────────────────────────────────

class LancementIn(BaseModel):
    mode: str = "a_blanc"
    etapes: Optional[list[str]] = None
    confirmer: bool = False


def _tache_en_cours(conn) -> Optional[dict]:
    cur = conn.cursor(dictionary=True)
    cur.execute("UPDATE reprise_taches SET statut='interrompue', fin=NOW(), message='Tâche sans nouvelle : serveur redémarré ou arrêté. Relancez : la reprise repart sans doublon.' "
                "WHERE statut='en_cours' AND maj < NOW() - INTERVAL %s SECOND", (DELAI_TACHE_MUETTE,))
    conn.commit()
    cur.execute("SELECT id, nature, base_id FROM reprise_taches WHERE statut='en_cours' LIMIT 1")
    ligne = cur.fetchone()
    cur.close()
    return ligne


def _demarrer(conn, base_id, nature: str, lance_par: str, travail) -> int:
    """Une tâche à la fois : deux reprises simultanées se disputeraient les mêmes collisions."""
    if _tache_en_cours(conn):
        raise HTTPException(409, "Une tâche de reprise est déjà en cours.")
    cur = conn.cursor()
    cur.execute("INSERT INTO reprise_taches (base_id, nature, lance_par) VALUES (%s,%s,%s)", (base_id, nature, lance_par))
    tache = cur.lastrowid
    conn.commit()
    cur.close()

    def corps():
        c = get_db_connection()

        def progres(etape, fait):
            w = c.cursor()
            w.execute("UPDATE reprise_taches SET etape=%s, fait=%s, maj=NOW() WHERE id=%s", (etape, fait, tache))
            c.commit()
            w.close()
        statut, message, cr = "termine", None, None
        try:
            resultat = travail(c, progres)
            if isinstance(resultat, int):
                cr = resultat
            elif resultat is not None:
                message = json.dumps(resultat, ensure_ascii=False)
        except Exception as e:
            try:
                c.rollback()
            except Exception:
                pass
            statut, message = "echec", str(e)[:1000]
        w = c.cursor()
        w.execute("UPDATE reprise_taches SET statut=%s, message=%s, compte_rendu_id=%s, fin=NOW(), maj=NOW() WHERE id=%s",
                  (statut, message, cr, tache))
        c.commit()
        w.close()
        c.close()

    threading.Thread(target=corps, daemon=True, name=f"reprise-{tache}").start()
    return tache


def _qui(user) -> str:
    return str(user.get("login") or user.get("sub") or "")[:100]


@router.post("/bases/{base_id}/lancer", status_code=202, summary="Jouer la reprise d'une base")
def lancer(base_id: int, body: LancementIn, conn=Depends(_schema), user=Depends(administrateur)):
    if not body.confirmer:
        raise HTTPException(400, "Chargement réel : confirmer=true est requis (écriture en base).")
    if body.mode not in ("a_blanc", "definitive"):
        raise HTTPException(400, "Mode inconnu.")
    if body.etapes and any(e not in fusion.ETAPES for e in body.etapes):
        raise HTTPException(400, "Étape inconnue.")
    base = _base(conn, base_id)
    if base["cloturee"]:
        raise HTTPException(409, "Cette base est close.")
    if not base.get("paquet_chemin") or not os.path.exists(base["paquet_chemin"]):
        raise HTTPException(400, "Aucun paquet déposé pour cette base.")
    if not base.get("site_id"):
        raise HTTPException(400, "Choisissez d'abord le site de rattachement de cette base.")
    qui = _qui(user)
    tache = _demarrer(conn, base_id, "reprise", qui,
                      lambda c, progres: fusion.executer(c, base, body.mode, qui, etapes=body.etapes, progres=progres))
    return {"tache_id": tache}


class ConfirmationIn(BaseModel):
    confirmer_code: str


@router.post("/bases/{base_id}/vider", status_code=202, summary="Vider une base pour rejouer la reprise à blanc")
def vider(base_id: int, body: ConfirmationIn, conn=Depends(_schema), user=Depends(administrateur)):
    base = _base(conn, base_id)
    if body.confirmer_code != base["code"]:
        raise HTTPException(400, "Saisissez le code de la base pour confirmer.")
    if base["cloturee"]:
        raise HTTPException(409, "Cette base est close : sa reprise définitive ne se vide plus.")
    tache = _demarrer(conn, base_id, "vidage", _qui(user), lambda c, progres: fusion.vider(c, base))
    return {"tache_id": tache}


@router.post("/bases/{base_id}/cloturer", summary="Clore la reprise définitive d'une base")
def cloturer(base_id: int, body: ConfirmationIn, conn=Depends(_schema), _=Depends(administrateur)):
    base = _base(conn, base_id)
    if body.confirmer_code != base["code"]:
        raise HTTPException(400, "Saisissez le code de la base pour confirmer.")
    if _tache_en_cours(conn):
        raise HTTPException(409, "Une tâche de reprise est en cours : attendez sa fin.")
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM reprise_collisions WHERE base_id=%s AND decision IS NULL", (base_id,))
    attente = cur.fetchone()[0]
    if attente:
        cur.close()
        raise HTTPException(409, f"{attente} collision(s) attendent une décision : une base close ne se rejoue plus, et ces lignes resteraient hors du catalogue.")
    detruit = _detruire_fichier(base)
    cur.execute("UPDATE reprise_bases SET cloturee=1, paquet_chemin=NULL, paquet_detruit_le=COALESCE(paquet_detruit_le, NOW()) WHERE id=%s", (base_id,))
    # Ces lignes relient un numéro de carte d'origine à un lecteur : elles n'ont plus d'usage.
    cur.execute("DELETE FROM migration_map WHERE base=%s AND entite IN ('usager','usager_carte')", (base["code"],))
    conn.commit()
    cur.close()
    return {"ok": True, "paquet_detruit": detruit}


@router.get("/taches", summary="Dernières tâches")
def taches(conn=Depends(_schema), _=Depends(administrateur)):
    _tache_en_cours(conn)
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT t.*, b.code AS base_code FROM reprise_taches t LEFT JOIN reprise_bases b ON b.id=t.base_id ORDER BY t.id DESC LIMIT 20")
    lignes = [_dates(t) for t in cur.fetchall()]
    cur.close()
    return lignes


@router.get("/taches/{tache_id}", summary="État d'une tâche")
def tache(tache_id: int, conn=Depends(_schema), _=Depends(administrateur)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM reprise_taches WHERE id=%s", (tache_id,))
    ligne = cur.fetchone()
    cur.close()
    if not ligne:
        raise HTTPException(404, "Tâche inconnue.")
    return _dates(ligne)


# ── Réglages et correspondances ───────────────────────────────────────────────

@router.get("/reglages", summary="Réglages de la campagne")
def lire_reglages(conn=Depends(_schema), _=Depends(administrateur)):
    return {"reglages": reglages.lire(conn), "familles": FAMILLES, "criteres": reglages.CRITERES_DOUBLON,
            "sources": reglages.SOURCES_RECOUVREMENT, "cles": reglages.CLES_RECOUVREMENT,
            "champs_collection": reglages.CHAMPS_COLLECTION}


@router.put("/reglages", summary="Enregistrer les réglages de la campagne")
def ecrire_reglages(body: dict, conn=Depends(_schema), _=Depends(administrateur)):
    complet = reglages._completer(body, reglages.DEFAUT)
    erreurs = reglages.valider(complet)
    if erreurs:
        raise HTTPException(400, " ".join(erreurs))
    return reglages.ecrire(conn, complet)


class CorrespondanceIn(BaseModel):
    base_id: int = 0
    famille: str
    valeur_source: str
    valeur_cible: str


@router.get("/correspondances", summary="Tables de correspondance")
def lister_correspondances(base_id: Optional[int] = None, famille: Optional[str] = None,
                           conn=Depends(_schema), _=Depends(administrateur)):
    cur = conn.cursor(dictionary=True)
    ou, params = [], []
    if base_id is not None:
        ou.append("base_id=%s"); params.append(base_id)
    if famille:
        ou.append("famille=%s"); params.append(famille)
    cur.execute("SELECT * FROM reprise_correspondances" + (" WHERE " + " AND ".join(ou) if ou else "") + " ORDER BY famille, base_id, valeur_source", params)
    lignes = cur.fetchall()
    cur.close()
    return lignes


def _ecrire_correspondance(cur, base_id, famille, source, cible) -> None:
    if famille not in FAMILLES:
        raise HTTPException(400, f"Famille inconnue : {famille}.")
    if not (source or "").strip():
        raise HTTPException(400, "La valeur source est requise.")
    if famille == "statut_exemplaire" and cible not in fusion.STATUTS_EXEMPLAIRE:
        raise HTTPException(400, f"Statut d'exemplaire inconnu : {cible}.")
    cur.execute("INSERT INTO reprise_correspondances (base_id, famille, valeur_source, valeur_cible) VALUES (%s,%s,%s,%s) "
                "ON DUPLICATE KEY UPDATE valeur_cible=VALUES(valeur_cible)", (base_id, famille, source.strip()[:190], (cible or "").strip()[:190]))


@router.post("/correspondances", status_code=201, summary="Ajouter ou modifier une correspondance")
def poser_correspondance(body: CorrespondanceIn, conn=Depends(_schema), _=Depends(administrateur)):
    cur = conn.cursor()
    _ecrire_correspondance(cur, body.base_id, body.famille, body.valeur_source, body.valeur_cible)
    conn.commit()
    cur.close()
    return {"ok": True}


@router.delete("/correspondances/{ident}", summary="Retirer une correspondance")
def retirer_correspondance(ident: int, conn=Depends(_schema), _=Depends(administrateur)):
    cur = conn.cursor()
    cur.execute("DELETE FROM reprise_correspondances WHERE id=%s", (ident,))
    conn.commit()
    cur.close()
    return {"ok": True}


@router.post("/correspondances/fichier", summary="Charger un fichier de correspondances")
async def charger_correspondances(fichier: UploadFile = File(...), base_id: int = Form(0),
                                  conn=Depends(_schema), _=Depends(administrateur)):
    """CSV à colonnes famille ; valeur_source ; valeur_cible, séparées par un point-virgule."""
    brut = await fichier.read()
    try:
        texte = brut.decode("utf-8-sig")
    except UnicodeDecodeError:
        texte = brut.decode("cp1252", "replace")
    lecteur = csv.DictReader(io.StringIO(texte), delimiter=";")
    if not {"famille", "valeur_source", "valeur_cible"} <= set(lecteur.fieldnames or []):
        raise HTTPException(400, "Le fichier doit porter les colonnes famille ; valeur_source ; valeur_cible.")
    cur = conn.cursor()
    n = 0
    for ligne in lecteur:
        _ecrire_correspondance(cur, base_id, (ligne["famille"] or "").strip(), ligne["valeur_source"], ligne["valeur_cible"])
        n += 1
    conn.commit()
    cur.close()
    return {"lignes": n}


def _cellule(valeur):
    """Une donnée source n'est jamais une formule dans le tableur de l'administrateur."""
    texte = "" if valeur is None else str(valeur)
    return "'" + texte if texte[:1] in ("=", "+", "-", "@", "\t", "\r") else texte


def _csv_reponse(nom: str, entetes: list, lignes) -> StreamingResponse:
    sortie = io.StringIO(newline="")
    e = csv.writer(sortie, delimiter=";", lineterminator="\r\n")
    e.writerow(entetes)
    e.writerows([_cellule(c) for c in ligne] for ligne in lignes)
    return StreamingResponse(iter(["﻿" + sortie.getvalue()]), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="{nom}"'})


@router.get("/correspondances/export.csv", summary="Exporter les correspondances")
def exporter_correspondances(base_id: int = 0, conn=Depends(_schema), _=Depends(administrateur)):
    cur = conn.cursor()
    cur.execute("SELECT famille, valeur_source, valeur_cible FROM reprise_correspondances WHERE base_id=%s ORDER BY famille, valeur_source", (base_id,))
    lignes = cur.fetchall()
    cur.close()
    return _csv_reponse("correspondances.csv", ["famille", "valeur_source", "valeur_cible"], lignes)


# ── Collisions ────────────────────────────────────────────────────────────────

@router.get("/collisions", summary="Relevé des collisions de codes-barres et de cartes")
def collisions(a_decider: bool = False, conn=Depends(_schema), _=Depends(administrateur)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM reprise_collisions" + (" WHERE decision IS NULL" if a_decider else "") + " ORDER BY decision IS NOT NULL, entite, valeur, id LIMIT 2000")
    lignes = [_dates(c) for c in cur.fetchall()]
    cur.close()
    return lignes


class DecisionIn(BaseModel):
    decision: str
    nouvelle_valeur: Optional[str] = None


@router.post("/collisions/{ident}/decision", summary="Décider d'une collision")
def decider(ident: int, body: DecisionIn, conn=Depends(_schema), user=Depends(administrateur)):
    if body.decision not in DECISIONS:
        raise HTTPException(400, "Décision inconnue.")
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM reprise_collisions WHERE id=%s", (ident,))
    collision = cur.fetchone()
    if not collision:
        cur.close()
        raise HTTPException(404, "Collision inconnue.")
    if body.decision == "meme_compte" and collision["entite"] != "numero_carte":
        cur.close()
        raise HTTPException(400, "Le rattachement à un même compte ne vaut que pour une carte de lecteur.")
    nouvelle = (body.nouvelle_valeur or "").strip() or None
    if body.decision == "nouvelle_valeur":
        if not nouvelle:
            cur.close()
            raise HTTPException(400, "Saisissez la nouvelle valeur.")
        table, colonne = ("exemplaires", "code_barres") if collision["entite"] == "code_barres" else ("usagers", "numero")
        cur.execute(f"SELECT COUNT(*) AS n FROM {table} WHERE {colonne}=%s", (nouvelle,))
        if cur.fetchone()["n"]:
            cur.close()
            raise HTTPException(409, f"La valeur « {nouvelle} » est déjà prise.")
    cur.execute("UPDATE reprise_collisions SET decision=%s, nouvelle_valeur=%s, decide_par=%s, decide_le=NOW() WHERE id=%s",
                (body.decision, nouvelle, _qui(user), ident))
    conn.commit()
    cur.close()
    return {"ok": True, "rappel": "Relancez la base : le rejeu applique la décision sans doublon."}


# ── Comptes rendus ────────────────────────────────────────────────────────────

def _compte_rendu(ligne: dict) -> dict:
    d = _dates(ligne)
    for cle in ("volumes", "controles"):
        d[cle] = json.loads(d[cle]) if d.get(cle) else None
    return d


@router.get("/comptes-rendus", summary="Comptes rendus conservés")
def comptes_rendus(base_id: Optional[int] = None, conn=Depends(_schema), _=Depends(administrateur)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, base_id, base_code, mode, statut, lance_par, debut, fin FROM reprise_comptes_rendus"
                + (" WHERE base_id=%s" if base_id else "") + " ORDER BY id DESC LIMIT 200", (base_id,) if base_id else ())
    lignes = [_dates(c) for c in cur.fetchall()]
    cur.close()
    return lignes


@router.get("/comptes-rendus/{ident}", summary="Compte rendu détaillé")
def compte_rendu(ident: int, conn=Depends(_schema), _=Depends(administrateur)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM reprise_comptes_rendus WHERE id=%s", (ident,))
    ligne = cur.fetchone()
    if not ligne:
        cur.close()
        raise HTTPException(404, "Compte rendu inconnu.")
    cur.execute("SELECT nature, entite, motif_code, COUNT(*) AS nombre FROM reprise_anomalies WHERE compte_rendu_id=%s "
                "GROUP BY nature, entite, motif_code ORDER BY nature, entite, nombre DESC", (ident,))
    synthese = cur.fetchall()
    cur.close()
    d = _compte_rendu(ligne)
    d["synthese_anomalies"] = synthese
    return d


@router.get("/comptes-rendus/{ident}/anomalies", summary="Lignes rejetées, non recouvertes, rapprochées")
def anomalies(ident: int, nature: Optional[str] = None, entite: Optional[str] = None, page: int = Query(1, ge=1),
              taille: int = Query(100, ge=1, le=1000), conn=Depends(_schema), _=Depends(administrateur)):
    ou, params = ["compte_rendu_id=%s"], [ident]
    if nature:
        ou.append("nature=%s"); params.append(nature)
    if entite:
        ou.append("entite=%s"); params.append(entite)
    filtre = " AND ".join(ou)
    cur = conn.cursor(dictionary=True)
    cur.execute(f"SELECT COUNT(*) AS n FROM reprise_anomalies WHERE {filtre}", params)
    total = cur.fetchone()["n"]
    cur.execute(f"SELECT nature, entite, source_id, motif_code, motif FROM reprise_anomalies WHERE {filtre} ORDER BY id LIMIT %s OFFSET %s",
                params + [taille, (page - 1) * taille])
    lignes = cur.fetchall()
    cur.close()
    return {"total": total, "page": page, "taille": taille, "lignes": lignes}


@router.get("/comptes-rendus/{ident}/export.csv", summary="Exporter la liste complète des anomalies")
def exporter_anomalies(ident: int, conn=Depends(_schema), _=Depends(administrateur)):
    cur = conn.cursor()
    cur.execute("SELECT base_code, nature, entite, source_id, motif_code, motif FROM reprise_anomalies WHERE compte_rendu_id=%s ORDER BY id", (ident,))
    lignes = cur.fetchall()
    cur.close()
    return _csv_reponse(f"compte_rendu_{ident}.csv", ["base", "nature", "categorie", "identifiant_origine", "code_motif", "motif"], lignes)


@router.get("/consolide", summary="Dernier compte rendu de chaque base, réunis")
def consolide(conn=Depends(_schema), _=Depends(administrateur)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT c.* FROM reprise_comptes_rendus c JOIN (SELECT base_id, MAX(id) AS dernier FROM reprise_comptes_rendus "
                "WHERE statut<>'echec' GROUP BY base_id) d ON d.dernier=c.id ORDER BY c.base_code")
    lignes = [_compte_rendu(c) for c in cur.fetchall()]
    total: dict = {}
    for ligne in lignes:
        # Un passage limité à quelques étapes ne dit rien des autres : on remonte jusqu'au
        # dernier passage complet de la base, et chaque catégorie garde son chiffre le plus récent.
        volumes = dict(ligne.get("volumes") or {})
        if "notices" not in volumes:
            cur.execute("SELECT volumes FROM reprise_comptes_rendus WHERE base_id=%s AND id<%s AND statut<>'echec' ORDER BY id DESC",
                        (ligne["base_id"], ligne["id"]))
            for anterieur in cur.fetchall():
                valeurs = json.loads(anterieur["volumes"]) if anterieur["volumes"] else {}
                for entite, compteurs in valeurs.items():
                    volumes.setdefault(entite, compteurs)
                if "notices" in valeurs:
                    break
        for entite, compteurs in volumes.items():
            cumul = total.setdefault(entite, {})
            for cle, valeur in compteurs.items():
                cumul[cle] = cumul.get(cle, 0) + valeur
    cur.close()
    return {"bases": lignes, "total": total}


# ── Autorités, fournisseurs, cache ────────────────────────────────────────────

class LotAutoritesIn(BaseModel):
    limite: int = 2000
    plus_vieilles_que_jours: int = 0


@router.post("/autorites/actualiser", status_code=202, summary="Récupérer et mettre à jour les autorités BnF, par lot")
def actualiser_autorites(body: LotAutoritesIn, conn=Depends(_schema), user=Depends(administrateur)):
    tache = _demarrer(conn, None, "autorites_bnf", _qui(user),
                      lambda c, progres: autorites_lot.actualiser(c, limite=body.limite,
                                                                  plus_vieilles_que_jours=body.plus_vieilles_que_jours, progres=progres))
    return {"tache_id": tache}


@router.post("/fournisseurs/notices", summary="Charger un fichier UNIMARC de fournisseur")
async def charger_fournisseur(fichier: UploadFile = File(...), conn=Depends(_schema), _=Depends(administrateur)):
    return recouvrement.charger_fichier_fournisseur(conn, await fichier.read(), fichier.filename or "")


@router.get("/fournisseurs/notices", summary="Fichiers de fournisseur chargés")
def etat_fournisseur(conn=Depends(_schema), _=Depends(administrateur)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT fichier, COUNT(*) AS cles, MAX(charge_le) AS charge_le FROM reprise_notices_fournisseur GROUP BY fichier")
    lignes = [_dates(l) for l in cur.fetchall()]
    cur.close()
    return lignes


@router.delete("/fournisseurs/notices", summary="Retirer les notices de fournisseur")
def vider_fournisseur(conn=Depends(_schema), _=Depends(administrateur)):
    cur = conn.cursor()
    cur.execute("DELETE FROM reprise_notices_fournisseur")
    n = cur.rowcount
    conn.commit()
    cur.close()
    return {"retirees": n}


@router.delete("/cache-sources", summary="Oublier les réponses de la BnF gardées en cache")
def vider_cache(conn=Depends(_schema), _=Depends(administrateur)):
    cur = conn.cursor()
    cur.execute("DELETE FROM reprise_cache_sources")
    n = cur.rowcount
    conn.commit()
    cur.close()
    return {"retirees": n}


@router.post("/reindexer", status_code=202, summary="Réindexer le catalogue après une reprise")
def reindexer(conn=Depends(_schema), user=Depends(administrateur)):
    def travail(c, progres):
        from routers import search
        return search.reindex(conn=c)
    return {"tache_id": _demarrer(conn, None, "reindexation", _qui(user), travail)}
