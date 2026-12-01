"""
Router PNB — Prêt Numérique en Bibliothèque (connecteur Hub Dilicom).

Administration du connecteur : test de connexion, synchronisation du catalogue
numérique (flux ONIX Dilicom → notices + exemplaires numériques), état.
La configuration (GLN, mot de passe, URL Hub) se fait dans Site public → PNB
(paramètres pnb_*), cf. AdminPnb.
"""
from datetime import date, datetime
from typing import Optional

from html import escape

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

import secret_box
from db import get_db
from auth import require_module_admin
import services.pnb_service as pnb
from services import audit_service, pnb_prets, perimetre
from services import rate_limit as rl
from routers.opac import get_current_patron

router = APIRouter(prefix="/api/pnb", tags=["pnb"])
public_router = APIRouter(prefix="/api/public/pnb", tags=["public"])
_emprunt_rl = Depends(rl.limiter("pnb_emprunt", max_calls=20, window_s=60))


def _get_param(conn, cle: str) -> str:
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle=%s", (cle,))
    row = cur.fetchone()
    cur.close()
    return (row[0] if row and row[0] else "") or ""


def _set_param(conn, cle: str, valeur: str) -> None:
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO parametres_globaux (cle, valeur) VALUES (%s,%s) "
        "ON DUPLICATE KEY UPDATE valeur=VALUES(valeur)",
        (cle, valeur),
    )
    conn.commit()
    cur.close()


@router.get("/status", summary="État du connecteur PNB",
            description="Configuration, activation, date de dernière synchronisation "
                        "et nombre d'exemplaires numériques en base.")
def status(conn=Depends(get_db), _=Depends(require_module_admin("parametres"))):
    cfg = pnb_prets.reglages(conn)
    pnb_prets.expirer(conn, reprendre=False)
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT COUNT(*) AS n FROM exemplaires WHERE format_exemplaire='numerique'")
    nb_num = cur.fetchone()["n"]
    cur.execute("SELECT COUNT(*) AS n FROM prets_numeriques WHERE statut='en_cours'")
    en_cours = cur.fetchone()["n"]
    cur.execute("SELECT COUNT(*) AS n FROM prets_numeriques WHERE statut<>'echec' AND date_pret >= NOW() - INTERVAL 30 DAY")
    trente = cur.fetchone()["n"]
    cur.execute("SELECT COUNT(*) AS n FROM prets_numeriques WHERE statut='echec' AND date_pret >= NOW() - INTERVAL 30 DAY")
    echecs = cur.fetchone()["n"]
    site = pnb_prets.site_preteur(cfg)
    site_nom = None
    if site:
        cur.execute("SELECT nom FROM sites WHERE id=%s", (site,))
        site_nom = (cur.fetchone() or {}).get("nom")
    cur.close()
    return {
        "mode": cfg.get("pnb_mode") or "dilicom",
        "site_preteur": site, "site_preteur_nom": site_nom,
        "prets_en_cours": en_cours, "prets_trente_jours": trente, "echecs_trente_jours": echecs,
        "configure": cfg.get("pnb_mode") == "demonstration" or bool(cfg.get("pnb_gln") and cfg.get("pnb_password")),
        "actif": cfg.get("pnb_actif") == "1",
        "hub_url": cfg.get("pnb_hub_url") or pnb.SERVERS["production"],
        "derniere_sync": _get_param(conn, "pnb_last_sync") or None,
        "exemplaires_numeriques": nb_num,
    }


@router.post("/test-connexion", summary="Tester la connexion au Hub Dilicom",
             description="Vérifie les identifiants PNB (GLN / mot de passe) auprès du Hub Dilicom.")
def test_connexion(conn=Depends(get_db), _=Depends(require_module_admin("parametres"))):
    if pnb_prets.reglages(conn).get("pnb_mode") == "demonstration":
        return {"ok": True, "message": "Mode de démonstration : aucun échange avec Dilicom, les prêts sont fictifs."}
    try:
        # Flux incrémental à une date future : valide l'authentification sans
        # rapatrier tout le catalogue.
        pnb.get_notices(conn, since=date.today().isoformat())
        return {"ok": True, "message": "Connexion au Hub Dilicom réussie."}
    except pnb.PnbNotConfigured as e:
        raise HTTPException(400, f"PNB non configuré : {e}")
    except pnb.PnbError as e:
        raise HTTPException(502, str(e))


# La synchronisation et le rattachement manuel passent par la même fonction d'insertion.
_upsert_titre = pnb_prets.integrer_titre_onix


@router.post("/sync", summary="Synchroniser le catalogue numérique",
             description="Rapatrie le flux ONIX Dilicom des titres acquis et crée/met à jour "
                         "les notices et exemplaires numériques. Incrémental depuis la dernière "
                         "synchronisation ; passer full=1 pour un flux complet.")
def sync(full: int = 0, conn=Depends(get_db), _=Depends(require_module_admin("parametres"))):
    since = None if full else (_get_param(conn, "pnb_last_sync") or None)
    try:
        urls = pnb.get_notices(conn, since=since)
    except pnb.PnbNotConfigured as e:
        raise HTTPException(400, f"PNB non configuré : {e}")
    except pnb.PnbError as e:
        raise HTTPException(502, str(e))

    crees = maj = ignores = fichiers = 0
    for url in urls:
        try:
            xml = pnb.download_onix(conn, url)
        except pnb.PnbError:
            continue
        fichiers += 1
        for produit in pnb.parse_onix(xml):
            res = _upsert_titre(conn, produit)
            if res == "cree":
                crees += 1
            elif res == "maj":
                maj += 1
            else:
                ignores += 1

    _set_param(conn, "pnb_last_sync", date.today().isoformat())
    return {
        "ok": True, "fichiers_onix": fichiers,
        "titres_crees": crees, "titres_maj": maj, "ignores": ignores,
        "date_sync": date.today().isoformat(),
    }


# ── Réglages ─────────────────────────────────────────────────────────────────

_CLES_CONNECTEUR = [("pnb_actif", "Prêt de livres numériques ouvert (0/1)"),
                    ("pnb_hub_url", "Adresse du hub Dilicom ; vide : serveur de production"),
                    ("pnb_gln", "GLN de la collectivité contractante"),
                    ("pnb_password", "Mot de passe du hub Dilicom")]
_MASQUE = "••••••"


def _cles_reglables():
    return dict(_CLES_CONNECTEUR + [(c, d) for c, _, d in pnb_prets.PARAMETRES])


def _adresse_hub(valeur) -> str:
    return ("" if valeur is None else str(valeur)).strip().rstrip("/").lower()


@router.get("/reglages", summary="Réglages du prêt numérique",
            description="Le mot de passe du hub n'est jamais renvoyé : un masque signale sa présence.")
def lire_reglages(conn=Depends(get_db), _=Depends(require_module_admin("parametres"))):
    cfg = pnb_prets.reglages(conn)
    cles = _cles_reglables()
    sortie = {cle: cfg.get(cle, "") for cle in cles}
    sortie["pnb_password"] = _MASQUE if cfg.get("pnb_password") else ""
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, nom FROM sites ORDER BY nom")
    sites = cur.fetchall()
    cur.close()
    return {"reglages": sortie, "descriptions": cles, "sites": sites}


@router.put("/reglages", summary="Enregistrer les réglages du prêt numérique")
def ecrire_reglages(body: dict, conn=Depends(get_db), _=Depends(require_module_admin("parametres"))):
    cles = _cles_reglables()
    body = body or {}
    # Le mot de passe enregistré ne suit pas un changement d'adresse du hub : sans quoi un compte
    # des paramètres qui saisit l'adresse d'un serveur à lui recevrait le mot de passe à la
    # synchronisation suivante, sans l'avoir jamais lu.
    avant = pnb_prets.reglages(conn)
    if "pnb_hub_url" in body and avant.get("pnb_password") \
            and _adresse_hub(body.get("pnb_hub_url")) != _adresse_hub(avant.get("pnb_hub_url")) \
            and body.get("pnb_password") in (None, _MASQUE):
        raise HTTPException(400, "L'adresse du hub change : ressaisissez le mot de passe du hub Dilicom. Le mot de "
                                 "passe enregistré n'est remis qu'au hub pour lequel il a été saisi.")
    if body.get("pnb_password") not in (None, _MASQUE):
        try:
            secret_box.controler_saisie(str(body.get("pnb_password")))
        except secret_box.SecretRefuse as e:
            raise HTTPException(400, str(e))
    cur = conn.cursor()
    for cle, valeur in body.items():
        if cle not in cles or (cle == "pnb_password" and valeur in (None, _MASQUE)):
            continue
        texte = "" if valeur is None else str(valeur).strip()
        if cle == "pnb_mode" and texte not in pnb_prets.MODES:
            cur.close()
            raise HTTPException(400, "Mode inconnu : dilicom ou demonstration.")
        if cle in ("pnb_quota_simultanes", "pnb_quota_mensuel", "pnb_duree_jours", "pnb_site_id") and texte and not texte.isdigit():
            cur.close()
            raise HTTPException(400, "Les quotas, la durée et la bibliothèque s'écrivent en chiffres.")
        if cle == pnb.CLE_SECRETE:
            # Chiffré au repos, lié à son usage : un chiffré collé ici est refusé, jamais repris.
            try:
                texte = secret_box.chiffrer_pour(pnb.CLE_SECRETE, texte)
            except secret_box.SecretRefuse as e:
                cur.close()
                raise HTTPException(400, str(e))
        cur.execute("INSERT INTO parametres_globaux (cle, valeur, description) VALUES (%s,%s,%s) "
                    "ON DUPLICATE KEY UPDATE valeur=VALUES(valeur)", (cle, texte, cles[cle]))
    conn.commit()
    cur.close()
    return lire_reglages(conn)


# ── Catalogue : rattacher un livre numérique à une notice ────────────────────

class RattachementIn(BaseModel):
    ean13: str


def _acteur(user) -> Optional[int]:
    try:
        return int(user.get("sub"))
    except (TypeError, ValueError):
        return None


@router.get("/notices/{notice_id}/livre-numerique", summary="Livre numérique PNB d'une notice",
            description="Exemplaires numériques PNB rattachés à la notice, EAN lu dans ses zones 073 ou 010, "
                        "bibliothèque qui prête.")
def livre_numerique(notice_id: int, conn=Depends(get_db), _=Depends(require_module_admin("parametres"))):
    try:
        return pnb_prets.livre_numerique_de_la_notice(conn, notice_id)
    except pnb_prets.RefusRattachement as e:
        raise HTTPException(e.code, str(e))


@router.post("/notices/{notice_id}/livre-numerique", summary="Rattacher un livre numérique PNB à une notice",
             description="Crée sur la notice l'exemplaire numérique du titre acquis chez Dilicom, avec son EAN, "
                         "dans la bibliothèque qui prête. La synchronisation ONIX met ensuite à jour cet "
                         "exemplaire sans créer d'autre notice.")
def rattacher_livre_numerique(notice_id: int, body: RattachementIn, request: Request, conn=Depends(get_db),
                              user=Depends(require_module_admin("parametres"))):
    # L'exemplaire naît dans la bibliothèque qui prête : un agent limité à d'autres
    # bibliothèques n'y crée rien. La garde centrale ne voit pas ce site, absent de l'adresse.
    site = pnb_prets.site_preteur(pnb_prets.reglages(conn))
    sites = perimetre.sites_du_compte(conn, user)
    if site is not None and sites is not None and site not in sites:
        raise HTTPException(403, "La bibliothèque qui prête les livres numériques est hors de votre périmètre.")
    try:
        resultat = pnb_prets.rattacher(conn, notice_id, body.ean13)
    except pnb_prets.RefusRattachement as e:
        raise HTTPException(e.code, str(e))
    audit_service.journaliser(user.get("login"), "pnb.rattachement", cible=f"notice {notice_id}",
                              acteur_id=_acteur(user), ip=audit_service.client_ip(request),
                              details={"ean13": resultat["ean13"], "exemplaire_id": resultat["exemplaire_id"],
                                       "site_id": resultat["site_id"]})
    return resultat


@router.delete("/exemplaires/{exemplaire_id}/livre-numerique", summary="Détacher un livre numérique PNB",
               description="Retire l'exemplaire numérique de sa notice, si aucun prêt n'est en cours. "
                           "La notice et l'historique des prêts restent.")
def detacher_livre_numerique(exemplaire_id: int, request: Request, conn=Depends(get_db),
                             user=Depends(require_module_admin("parametres"))):
    try:
        resultat = pnb_prets.detacher(conn, exemplaire_id)
    except pnb_prets.RefusRattachement as e:
        raise HTTPException(e.code, str(e))
    audit_service.journaliser(user.get("login"), "pnb.detachement", cible=f"notice {resultat['notice_id']}",
                              acteur_id=_acteur(user), ip=audit_service.client_ip(request),
                              details={"ean13": resultat["ean13"], "exemplaire_id": exemplaire_id})
    return resultat


# ── Prêts numériques : agents ────────────────────────────────────────────────

@router.post("/offres/actualiser", summary="Actualiser les licences acquises",
             description="Recopie sur les exemplaires numériques les offres du hub : ligne de commande, "
                         "lecteurs simultanés, crédit de prêts, fin des droits. En démonstration, pose des "
                         "licences fictives et rattache les titres à la bibliothèque qui prête.")
def actualiser_offres(conn=Depends(get_db), _=Depends(require_module_admin("parametres"))):
    try:
        return pnb_prets.actualiser_offres(conn)
    except pnb.PnbNotConfigured as e:
        raise HTTPException(400, f"PNB non configuré : {e}")
    except pnb.PnbError as e:
        raise HTTPException(502, str(e))


@router.get("/prets", summary="Prêts numériques",
            description="Prêts de livres numériques du périmètre du compte, en cours par défaut.")
def liste_prets(statut: str = Query("en_cours"), usager_id: Optional[int] = None,
                limite: int = Query(200, ge=1, le=1000),
                conn=Depends(get_db), user=Depends(require_module_admin("circulation"))):
    pnb_prets.expirer(conn, reprendre=False)
    sites = perimetre.sites_du_compte(conn, user)
    filtre, valeurs = perimetre.clause(sites, "p.site_id", avec_nul=True)
    conditions, params = [filtre], list(valeurs)
    if statut != "tous":
        conditions.append("p.statut=%s"); params.append(statut)
    if usager_id:
        conditions.append("p.usager_id=%s"); params.append(usager_id)
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT p.id, p.usager_id, p.exemplaire_id, p.notice_id, p.ean13, p.date_pret, p.date_fin, p.date_retour, "
                "p.statut, p.mode, p.rendu_par, p.erreur, u.nom AS usager_nom, u.prenom AS usager_prenom, u.numero AS usager_numero, "
                "(SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id AND sz.code='a' "
                " WHERE z.notice_id=p.notice_id AND z.code='200' ORDER BY z.position, sz.position LIMIT 1) AS titre "
                "FROM prets_numeriques p LEFT JOIN usagers u ON u.id=p.usager_id "
                f"WHERE {' AND '.join(conditions)} ORDER BY p.date_pret DESC LIMIT %s", (*params, limite))
    lignes = cur.fetchall()
    cur.close()
    for l in lignes:
        for cle in ("date_pret", "date_fin", "date_retour"):
            l[cle] = str(l[cle]) if l[cle] else None
    return lignes


@router.post("/prets/{pret_id}/rendre", summary="Rendre un prêt numérique pour le lecteur",
             description="Retour anticipé demandé au guichet : le hub reprend la licence.")
def rendre_pour_le_lecteur(pret_id: int, conn=Depends(get_db), _=Depends(require_module_admin("circulation"))):
    try:
        return pnb_prets.rendre(conn, pret_id, par="agent")
    except LookupError:
        raise HTTPException(404, "Prêt introuvable")
    except pnb_prets.RefusPret as e:
        raise HTTPException(409, str(e))


# ── Prêts numériques : lecteur connecté au portail ───────────────────────────

class EmpruntIn(BaseModel):
    exemplaire_id: int


def _lecteur(patron) -> int:
    return int(patron["sub"])


@public_router.get("/droits", summary="Droits du lecteur au prêt numérique")
def droits(conn=Depends(get_db), patron=Depends(get_current_patron)):
    return pnb_prets.droits(conn, _lecteur(patron))


@public_router.post("/emprunter", summary="Emprunter un livre numérique",
                    description="Vérifie les droits, les quotas et les licences, demande la licence au hub "
                                "et rend le lien de téléchargement.")
def emprunter(body: EmpruntIn, conn=Depends(get_db), patron=Depends(get_current_patron), _rl=_emprunt_rl):
    try:
        return pnb_prets.emprunter(conn, _lecteur(patron), body.exemplaire_id)
    except pnb_prets.RefusPret as e:
        raise HTTPException(409, str(e))


@public_router.get("/demonstration/{reference}", response_class=HTMLResponse, include_in_schema=False)
def page_de_demonstration(reference: str, conn=Depends(get_db)):
    """Page du lien d'un prêt de démonstration : ce que ferait le lien d'un prêt réel."""
    pret = pnb_prets.pret_de_demonstration(conn, reference[:64])
    if not pret:
        raise HTTPException(404, "Prêt de démonstration introuvable ou rendu.")
    titre = escape(pret["titre"] or "Livre numérique")
    fin = pret["date_fin"].strftime("%d/%m/%Y") if hasattr(pret["date_fin"], "strftime") else escape(str(pret["date_fin"]))
    return HTMLResponse(
        "<!doctype html><html lang=\"fr\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
        "<title>Prêt numérique de démonstration</title>"
        "<style>body{font-family:system-ui,sans-serif;max-width:40rem;margin:3rem auto;padding:0 1rem;"
        "color:#1f2937;line-height:1.55}h1{font-size:1.4rem}p.note{color:#4b5563}</style></head><body>"
        f"<h1>{titre}</h1>"
        f"<p>Prêt de démonstration, ouvert jusqu'au {fin}.</p>"
        "<p>En service, ce bouton télécharge la licence de lecture que le hub Dilicom délivre pour ce prêt. "
        "Le lecteur l'ouvre dans une application de lecture compatible LCP, sur son ordinateur, sa liseuse "
        "ou son téléphone ; la licence s'éteint d'elle-même à l'échéance ou au retour anticipé.</p>"
        "<p class=\"note\">Le portail fonctionne ici en mode de démonstration : aucun échange n'a lieu avec "
        "Dilicom et aucun fichier n'est délivré.</p></body></html>",
        headers={"Cache-Control": "no-store", "X-Robots-Tag": "noindex"})


@public_router.get("/prets", summary="Mes prêts numériques")
def mes_prets(historique: int = 0, conn=Depends(get_db), patron=Depends(get_current_patron)):
    return pnb_prets.prets_du_lecteur(conn, _lecteur(patron), tous=bool(historique))


@public_router.post("/prets/{pret_id}/rendre", summary="Rendre un livre numérique avant l'échéance")
def rendre(pret_id: int, conn=Depends(get_db), patron=Depends(get_current_patron)):
    try:
        return pnb_prets.rendre(conn, pret_id, usager_id=_lecteur(patron), par="lecteur")
    except LookupError:
        raise HTTPException(404, "Prêt introuvable")
    except pnb_prets.RefusPret as e:
        raise HTTPException(409, str(e))
