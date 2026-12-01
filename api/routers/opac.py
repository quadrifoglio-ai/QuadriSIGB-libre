"""Router public (OPAC) — aucune authentification staff requise."""
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from services import rate_limit as rl, export_securise, verrou_carte
import smtplib, os, io, csv
import urllib.request, urllib.parse, json as _json
from email.mime.text import MIMEText
from fastapi.security import OAuth2PasswordBearer
from typing import Optional, List
from pydantic import BaseModel
from db import get_db
from services import cartes_lecteur, statuts_exemplaire
from services.localisation_temporaire import sql_localisation_effective
import search_sync
import os, bcrypt
from datetime import date, timedelta, datetime, timezone
from jose import JWTError, jwt
import hashlib, hmac
from auth import SECRET_KEY as _SECRET, TYPE_LECTEUR, TYPE_REINITIALISATION, decode_jeton_de_type

router = APIRouter(prefix="/api/public", tags=["public"])

# ── Paramètres publics ────────────────────────────────────────────────────────

@router.get("/params", summary="Paramètres publics", description="Retourne les paramètres affichés sur le site public (nom, logo, thème, paramètres de réservation).")
def get_params(conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute("""SELECT cle, valeur FROM parametres_globaux
                   WHERE cle IN ('nom_bibliotheque','accessibilite_declaration_date','accessibilite_contact','theme_couleur','openagenda_slug','site_description','openagenda_key','matomo_url','matomo_site_id','logo_url','reservation_transit','reservation_sur_disponible','couleur_primaire','couleur_accent','police_sans','favicon_url','banniere_url','header_html','footer_html','style_preset','shadow_preset','density_preset','social_facebook','social_x','social_instagram','social_linkedin','social_youtube','social_pinterest','social_mastodon','social_bluesky','google_translate_actif','google_translate_languages','peb_portail_actif','cc_creneau_actif','catalogue_public_vue_unimarc','catalogue_public_envoi_mail','recherche_federee_active','compte_modif_coordonnees_active','carte_fond_url','carte_fond_attribution',
                   'nouveautes_mois','recherche_phonetique_active','suggestions_achat_actives','reservation_exemplaire_active','reservation_choix_retrait','lettre_information_active','accessibilite_mode_actif','version_allegee_active','articles_actifs','police_fichier_url','police_fichier_nom','entete_disposition','css_personnalise','accueil_disposition','carte_services_active','agenda_commentaires_actifs','historique_prets_actif','pwa_notifications_actives')""")
    rows = cur.fetchall()
    cur.close()
    return _appliquer_habillage(conn, {r["cle"]: r["valeur"] for r in rows})


def _appliquer_habillage(conn, params: dict) -> dict:
    """Un habillage événementiel en cours remplace, le temps de sa période, la charte du portail."""
    from services.heure_locale import maintenant
    instant = maintenant(conn)
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT nom, couleur_primaire, couleur_accent, banniere_url, logo_url FROM portail_habillages "
                "WHERE actif=1 AND date_debut <= %s AND date_fin >= %s ORDER BY date_debut DESC LIMIT 1",
                (instant, instant))
    habillage = cur.fetchone()
    cur.close()
    if habillage:
        params["habillage_actif"] = habillage["nom"]
        for cle in ("couleur_primaire", "couleur_accent", "banniere_url", "logo_url"):
            if habillage[cle]:
                params[cle] = habillage[cle]
    return params

# ── Sites & horaires ──────────────────────────────────────────────────────────

@router.get("/sites", summary="Liste des sites", description="Retourne les bibliothèques du réseau avec adresses, horaires et coordonnées.")
def get_sites(conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT s.id, s.nom, s.adresse, s.complement, s.code_postal, s.ville,
               s.telephone, s.email, s.latitude, s.longitude,
               h.jour_semaine, h.heure_ouverture, h.heure_fermeture, h.ferme
        FROM sites s
        LEFT JOIN horaires h ON h.site_id = s.id
        WHERE s.actif = 1
        ORDER BY s.nom, h.jour_semaine
    """)
    rows = cur.fetchall()
    cur.close()
    sites: dict = {}
    for r in rows:
        sid = r["id"]
        if sid not in sites:
            sites[sid] = {k: r[k] for k in ("id","nom","adresse","complement","code_postal","ville","telephone","email","latitude","longitude")}
            # Convert Decimal to float for JSON
            for coord in ("latitude", "longitude"):
                if sites[sid][coord] is not None:
                    sites[sid][coord] = float(sites[sid][coord])
            sites[sid]["horaires"] = []
        if r["jour_semaine"] is not None:
            sites[sid]["horaires"].append({
                "jour": r["jour_semaine"],
                "heure_ouverture": str(r["heure_ouverture"]) if r["heure_ouverture"] is not None else None,
                "heure_fermeture": str(r["heure_fermeture"]) if r["heure_fermeture"] is not None else None,
                "ferme": bool(r["ferme"]),
            })
    # Ajouter les fermetures exceptionnelles futures
    cur2 = conn.cursor(dictionary=True)
    cur2.execute(
        "SELECT id, site_id, date_debut, date_fin, motif FROM fermetures_exceptionnelles WHERE date_fin >= CURDATE() ORDER BY date_debut"
    )
    for f in cur2.fetchall():
        sid = f["site_id"]
        if sid in sites:
            if "fermetures" not in sites[sid]:
                sites[sid]["fermetures"] = []
            sites[sid]["fermetures"].append({
                "date_debut": f["date_debut"].isoformat() if hasattr(f["date_debut"], "isoformat") else str(f["date_debut"]),
                "date_fin": f["date_fin"].isoformat() if hasattr(f["date_fin"], "isoformat") else str(f["date_fin"]),
                "motif": f["motif"],
            })
    cur2.close()
    # S'assurer que chaque site a une clé fermetures
    for sid in sites:
        if "fermetures" not in sites[sid]:
            sites[sid]["fermetures"] = []
    return list(sites.values())

# ── Catalogue (OPAC) ──────────────────────────────────────────────────────────

def _get_facets_cfg(conn):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT facet_key, label FROM search_facets WHERE actif=1 ORDER BY position")
    rows = cur.fetchall()
    cur.close()
    return rows

@router.get("/facettes")
def get_public_facettes(conn=Depends(get_db)):
    return _get_facets_cfg(conn)

def _notices_masquees(conn, ids: list) -> set:
    """Notices dont tous les exemplaires portent un statut retiré du public. Une notice sans
    exemplaire reste visible : ressource numérique, titre en commande, notice chapeau."""
    ids = [i for i in ids if i]
    if not ids:
        return set()
    marques = ",".join(["%s"] * len(ids))
    cur = conn.cursor()
    cur.execute(f"SELECT notice_id FROM exemplaires WHERE notice_id IN ({marques}) GROUP BY notice_id "
                f"HAVING SUM(statut NOT IN {statuts_exemplaire.SQL_MASQUES_PORTAIL})=0", ids)
    masquees = {l[0] for l in cur.fetchall()}
    cur.close()
    return masquees


# Au-delà de ce nombre d'identifiants, le filtre du moteur deviendrait trop lourd :
# la restriction se fait alors sur la fenêtre des résultats les plus pertinents.
LIMITE_FILTRE_ID = 20000
LONGUEUR_MAX_REQUETE = 500
# Fenêtre de résultats que l'application parcourt pour regrouper les éditions ou appliquer une
# restriction calculée en base. Le moteur n'y rend que ces deux champs : les notices complètes
# ne sont demandées que pour la page affichée. Au-delà de la fenêtre, les résultats suivent sans
# regroupement, et le total compte ces notices une à une.
FENETRE_REGROUPEMENT = 20000
FENETRE_RESTRICTION = 20000
CHAMPS_DE_PARCOURS = ["id", "work_key"]
# Le complément phonétique répond à une recherche maigre : il n'a pas à suivre la fenêtre.
LIMITE_COMPLEMENT_PHONETIQUE = 500
LIMITE_SUGGESTIONS = 20


def _guillemets_filtre(valeur) -> str:
    """Écrit une valeur dans le langage de filtre du moteur, sans possibilité d'en sortir."""
    propre = str(valeur).replace("\\", "\\\\").replace('"', '\\"')
    return f'"{propre}"'


def _decouper_facettes(facets: str, autorisees: set) -> list:
    """Lit « clé:valeur,clé:valeur » : une virgule n'ouvre un couple que devant une clé connue.

    Une valeur peut ainsi contenir une virgule (« Roman, policier »). Une clé hors de
    la configuration des facettes est refusée : elle ne vient d'aucun écran du portail.
    """
    couples = []
    for morceau in (facets or "").split(","):
        cle, separateur, valeur = morceau.partition(":")
        if separateur and cle.strip() in autorisees:
            couples.append([cle.strip(), valeur])
        elif couples:
            couples[-1][1] += "," + morceau
        elif morceau.strip():
            raise HTTPException(400, "Filtre de facette inconnu.")
    return [(c, v.strip()) for c, v in couples if v.strip()]


def _filtres_catalogue(type_doc, facets, cles_facettes) -> list:
    filtres = ['statut = "valide"']
    if type_doc:
        filtres.append(f"type_doc = {_guillemets_filtre(type_doc)}")
    for cle, valeur in _decouper_facettes(facets, set(cles_facettes)):
        filtres.append(f"{cle} = {_guillemets_filtre(valeur)}")
    return filtres


def _ids(conn, requete, params=()) -> set:
    cur = conn.cursor()
    cur.execute(requete, params)
    trouves = {r[0] for r in cur.fetchall()}
    cur.close()
    return trouves


def _ids_disponibles(conn, site_id=None) -> set:
    clause = "AND site_id = %s" if site_id else ""
    return _ids(conn, f"SELECT DISTINCT notice_id FROM exemplaires "
                      f"WHERE statut='disponible' AND pret_possible=1 {clause}",
                (site_id,) if site_id else ())


def _ids_du_site(conn, site_id) -> set:
    return _ids(conn, "SELECT DISTINCT notice_id FROM exemplaires "
                      "WHERE site_id=%s AND statut <> 'desherbee'", (site_id,))


def _mois_nouveautes(conn) -> int:
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='nouveautes_mois'")
    ligne = cur.fetchone()
    cur.close()
    try:
        return max(1, int(ligne[0])) if ligne and ligne[0] else 3
    except (TypeError, ValueError):
        return 3


def _ids_nouveautes(conn) -> set:
    return _ids(conn, "SELECT notice_id FROM exemplaires "
                      "WHERE statut <> 'desherbee' AND date_acquisition IS NOT NULL "
                      "GROUP BY notice_id "
                      "HAVING MIN(date_acquisition) >= DATE_SUB(CURDATE(), INTERVAL %s MONTH)",
                (_mois_nouveautes(conn),))


def _ids_coups_de_coeur(conn) -> set:
    return _ids(conn, "SELECT DISTINCT notice_id FROM notice_coups_de_coeur WHERE actif=1 "
                      "AND (date_debut IS NULL OR date_debut <= CURDATE()) "
                      "AND (date_fin IS NULL OR date_fin >= CURDATE())")


def _ids_numeriques(conn) -> set:
    return _ids(conn, "SELECT DISTINCT notice_id FROM exemplaires "
                      "WHERE format_exemplaire IN ('numerique','audio') AND statut <> 'desherbee' "
                      "UNION SELECT id FROM notices WHERE statut='valide' "
                      "AND type_doc IN ('numerique','ressource_electronique')")


def _phonetique_active(conn) -> int:
    """Seuil sous lequel la recherche phonétique complète les résultats ; 0 si elle est coupée."""
    cur = conn.cursor()
    cur.execute("SELECT cle, valeur FROM parametres_globaux "
                "WHERE cle IN ('recherche_phonetique_active','recherche_phonetique_seuil')")
    reglages = dict(cur.fetchall())
    cur.close()
    if reglages.get("recherche_phonetique_active", "1") == "0":
        return 0
    try:
        return max(1, int(reglages.get("recherche_phonetique_seuil") or 20))
    except ValueError:
        return 20


def _complement_phonetique(index, q, parametres, deja) -> list:
    """Notices dont la clé phonétique répond à la requête, hors celles déjà trouvées."""
    from services.phonetique import cle_texte
    cle = cle_texte(q)
    if not cle:
        return []
    requete = {**parametres, "q": cle, "attributesToSearchOn": ["_phonetique"],
               "matchingStrategy": "last", "limit": min(max(parametres.get("limit", 20), 200), LIMITE_COMPLEMENT_PHONETIQUE),
               "offset": 0}
    requete.pop("facets", None)
    try:
        trouves = index.search(cle, requete).get("hits", [])
    except Exception:
        return []
    return [h for h in trouves if h["id"] not in deja]


def _completer_notices(index, hits: list) -> list:
    """Remplace les résultats du parcours par les notices complètes, dans le même ordre."""
    ids = [h["id"] for h in hits]
    if not ids:
        return []
    try:
        trouves = index.search("", {"filter": f"id IN [{','.join(str(i) for i in ids)}]", "limit": len(ids)}).get("hits", [])
    except Exception as e:
        raise search_sync.moteur_indisponible(e)
    completes = {t["id"]: t for t in trouves}
    return [{**completes[h["id"]], **h} for h in hits if h["id"] in completes]


def _alleger_resultat(hit: dict) -> dict:
    """Les champs de travail de l'index ne regardent pas le navigateur."""
    hit.pop("_fulltext", None)
    hit.pop("_phonetique", None)
    return hit


@router.get("/catalogue")
def search_catalogue(
    q: str = Query("", max_length=LONGUEUR_MAX_REQUETE),
    type_doc: Optional[str] = None,
    disponible: Optional[bool] = None,
    site_id: Optional[int] = None,
    nouveautes: bool = Query(False, description="Limiter aux nouveautés"),
    coup_de_coeur: bool = Query(False, description="Limiter aux coups de cœur des bibliothécaires"),
    numerique: bool = Query(False, description="Limiter aux ressources numériques"),
    fonds_site: bool = Query(False, description="Limiter au fonds de la bibliothèque site_id"),
    facets: Optional[str] = Query(None, description="key:value,key2:value2"),
    sort: Optional[str] = Query(None, description="annee:desc, titre:asc, auteur:asc"),
    page: int = 1,
    limit: int = 20,
    regrouper: bool = Query(True, description="Regrouper les éditions d'une même œuvre"),
    conn=Depends(get_db),
):
    facets_cfg = _get_facets_cfg(conn)
    facet_keys = ["type_doc"] + [f["facet_key"] for f in facets_cfg]
    page, limit = max(1, min(page, search_sync.MAX_RESULTATS)), max(1, min(limit, 100))
    filters = _filtres_catalogue(type_doc, facets, facet_keys)

    # Ce que le moteur ignore (disponibilité du jour, nouveautés, coups de cœur) se
    # calcule en base AVANT la recherche. Le total et la pagination restent donc justes,
    # alors qu'un tri après coup laisserait des pages incomplètes.
    restrictions = []
    if disponible:
        restrictions.append(_ids_disponibles(conn, site_id))
    if nouveautes:
        restrictions.append(_ids_nouveautes(conn))
    if coup_de_coeur:
        restrictions.append(_ids_coups_de_coeur(conn))
    if numerique:
        restrictions.append(_ids_numeriques(conn))
    if fonds_site and site_id:
        restrictions.append(_ids_du_site(conn, site_id))
    a_retenir = set.intersection(*restrictions) if restrictions else None
    fenetre_restreinte = False
    if a_retenir is not None:
        if not a_retenir:
            return {"hits": [], "total": 0, "facet_distribution": {}, "page": page, "limit": limit,
                    "seuil_reformulation": 500, "invite_reformulation": False, "phonetique": False}
        if len(a_retenir) <= LIMITE_FILTRE_ID:
            filters.append(f"id IN [{','.join(str(i) for i in a_retenir)}]")
            a_retenir = None
        else:
            fenetre_restreinte = True

    VALID_SORTS = {"annee:asc", "annee:desc", "titre:asc", "titre:desc", "auteur:asc", "auteur:desc"}
    params = {
        "q": q,
        "facets": facet_keys,
        "limit": limit,
        "offset": (page - 1) * limit,
        "filter": " AND ".join(filters),
        **({"sort": [sort]} if sort and sort in VALID_SORTS else {}),
    }
    # Regroupement par œuvre côté application (Meilisearch 1.6 n'expose pas `distinct` à la
    # requête) : on récupère une fenêtre large, on dédoublonne par work_key en gardant la
    # première manifestation, puis on pagine. Les notices sans work_key restent distinctes.
    fenetree = regrouper or fenetre_restreinte
    fenetre = FENETRE_RESTRICTION if fenetre_restreinte else FENETRE_REGROUPEMENT
    search_params = ({**params, "limit": fenetre, "offset": 0, "attributesToRetrieve": CHAMPS_DE_PARCOURS}
                     if fenetree else params)
    index = search_sync.get_index()
    try:
        result = index.search(q, search_params)
        raw_hits = result.get("hits", [])
    except Exception as e:
        raise search_sync.moteur_indisponible(e)
    # Résultats du moteur restés hors de la fenêtre. Une restriction calculée en base ne les
    # compte pas : on ignore lesquels d'entre eux elle retiendrait.
    hors_fenetre = 0
    if fenetree and not fenetre_restreinte:
        hors_fenetre = max(0, result.get("estimatedTotalHits", 0) - len(raw_hits))

    # Recherche phonétique : elle complète une réponse maigre, sans jamais la remplacer.
    # La requête vide affiche le catalogue et n'a donc rien à compléter.
    trouve_par_le_son = []
    seuil_phonetique = _phonetique_active(conn) if q.strip() else 0
    if seuil_phonetique and result.get("estimatedTotalHits", 0) < seuil_phonetique:
        trouve_par_le_son = _complement_phonetique(
            index, q, search_params, {h["id"] for h in raw_hits})
        for h in trouve_par_le_son:
            h["par_phonetique"] = True
        if fenetree:
            raw_hits = raw_hits + trouve_par_le_son
    if a_retenir is not None:
        raw_hits = [h for h in raw_hits if h["id"] in a_retenir]

    # Une notice dont tous les exemplaires sont retirés du public ne paraît plus au catalogue.
    masquees = _notices_masquees(conn, [h.get("id") for h in raw_hits + trouve_par_le_son])
    if masquees:
        raw_hits = [h for h in raw_hits if h.get("id") not in masquees]
        trouve_par_le_son = [h for h in trouve_par_le_son if h.get("id") not in masquees]
        result["hits"] = raw_hits
        result["estimatedTotalHits"] = max(0, result.get("estimatedTotalHits", 0) - len(masquees))

    if regrouper:
        from collections import Counter
        counts = Counter(h["work_key"] for h in raw_hits if h.get("work_key"))
        seen, grouped = set(), []
        for h in raw_hits:
            wk = h.get("work_key")
            if wk:
                if wk in seen:
                    continue
                seen.add(wk)
                h["nb_editions"] = counts[wk]
            grouped.append(h)
        grouped_total = len(grouped) + hors_fenetre
        hits = grouped[(page - 1) * limit: page * limit]
        if hors_fenetre and len(hits) < limit:
            # Page située au-delà de la fenêtre : le moteur reprend là où le parcours s'est arrêté.
            decalage = fenetre + max(0, (page - 1) * limit - len(grouped))
            try:
                suite = index.search(q, {**params, "limit": limit - len(hits), "offset": decalage,
                                         "attributesToRetrieve": CHAMPS_DE_PARCOURS}).get("hits", [])
            except Exception as e:
                raise search_sync.moteur_indisponible(e)
            # La règle de masquage vaut aussi hors de la fenêtre. La page peut alors compter
            # quelques notices de moins que le total annoncé : ce total reste une estimation.
            masquees_suite = _notices_masquees(conn, [h.get("id") for h in suite])
            hits = hits + [h for h in suite if h.get("id") not in masquees_suite]
        # Comptage exact des éditions pour les seuls hits affichés (la fenêtre de dédoublonnage
        # peut sous-compter si des éditions débordent ; on requête le vrai total par œuvre).
        for h in hits:
            wk = h.get("work_key")
            if wk:
                try:
                    c = index.search("", {"filter": f'work_key = {_guillemets_filtre(wk)} AND statut = "valide"', "limit": 0})
                    h["nb_editions"] = c.get("estimatedTotalHits", h.get("nb_editions", 1))
                except Exception:
                    pass
    elif fenetree:
        grouped_total = len(raw_hits)
        hits = raw_hits[(page - 1) * limit: page * limit]
    else:
        hits = raw_hits
        # Sans fenêtre, le complément phonétique s'ajoute à la suite, page après page.
        total_moteur = result.get("estimatedTotalHits", 0)
        grouped_total = total_moteur + len(trouve_par_le_son)
        place = limit - len(hits)
        debut = max(0, (page - 1) * limit - total_moteur)
        if place > 0 and trouve_par_le_son:
            hits = hits + trouve_par_le_son[debut:debut + place]

    if fenetree:
        hits = _completer_notices(index, hits)

    # Enrichir avec disponibilité
    notice_ids = [h["id"] for h in hits]
    if notice_ids:
        fmt = ",".join(["%s"] * len(notice_ids))
        cur = conn.cursor(dictionary=True)
        site_clause = "AND e.site_id = %s" if site_id else ""
        site_args = [site_id] if site_id else []
        cur.execute(f"""
            SELECT e.notice_id,
                   COUNT(*) AS total,
                   SUM(CASE WHEN e.statut='disponible' AND e.pret_possible=1 THEN 1 ELSE 0 END) AS disponibles
            FROM exemplaires e
            WHERE e.notice_id IN ({fmt}) {site_clause}
            GROUP BY e.notice_id
        """, notice_ids + site_args)
        dispo = {r["notice_id"]: r for r in cur.fetchall()}
        cur.close()
        for h in hits:
            d = dispo.get(h["id"])
            h["nb_exemplaires"] = int(d["total"]) if d else 0
            h["nb_disponibles"] = int(d["disponibles"]) if d else 0

        # Statut « en commande » (acquisitions) — affiché publiquement si activé
        cur2 = conn.cursor(dictionary=True)
        cur2.execute("SELECT valeur FROM parametres_globaux WHERE cle='catalogue_affiche_commandes'")
        _cc = cur2.fetchone()
        if _cc and _cc["valeur"] == "1":
            cur2.execute(f"""
                SELECT an.notice_id, COALESCE(SUM(l.quantite), 0) AS nb
                FROM acq_lignes_commande l
                JOIN acq_commandes c ON c.id = l.commande_id
                JOIN acq_notices an ON an.id = l.acq_notice_id
                WHERE an.notice_id IN ({fmt}) AND l.statut = 'en_attente'
                  AND c.statut IN ('envoyee', 'partielle')
                GROUP BY an.notice_id
            """, notice_ids)
            cmd = {r["notice_id"]: int(r["nb"] or 0) for r in cur2.fetchall()}
            for h in hits:
                h["en_commande"] = cmd.get(h["id"], 0)
        cur2.close()

        coeurs = {}
        cur3 = conn.cursor(dictionary=True)
        cur3.execute(f"""SELECT notice_id, MIN(texte) AS texte FROM notice_coups_de_coeur
                         WHERE notice_id IN ({fmt}) AND actif=1
                           AND (date_debut IS NULL OR date_debut <= CURDATE())
                           AND (date_fin IS NULL OR date_fin >= CURDATE())
                         GROUP BY notice_id""", notice_ids)
        for ligne in cur3.fetchall():
            coeurs[ligne["notice_id"]] = ligne["texte"] or ""
        cur3.close()
        for h in hits:
            h["coup_de_coeur"] = h["id"] in coeurs

    for h in hits:
        _alleger_resultat(h)
    total = grouped_total
    cur_s = conn.cursor()
    cur_s.execute("SELECT valeur FROM parametres_globaux WHERE cle='recherche_seuil_reformulation'")
    _r = cur_s.fetchone()
    cur_s.close()
    try:
        seuil = int(_r[0]) if _r and _r[0] is not None else 500
    except (TypeError, ValueError):
        seuil = 500
    return {
        "hits": hits,
        "total": total,
        "facet_distribution": result.get("facetDistribution", {}),
        "page": page,
        "limit": limit,
        "seuil_reformulation": seuil,
        "invite_reformulation": bool(q) and total >= seuil,
        "phonetique": bool(trouve_par_le_son),
        "fenetre_restreinte": fenetre_restreinte,
    }


# ── Recherche avancée publique ────────────────────────────────────────────────

# Le lecteur raisonne en « auteur » ou « sujet », jamais en 700$a : chaque index
# proposé au public nomme une ou plusieurs zones UNIMARC, interrogées ensemble
# lorsqu'elles sont plusieurs (un auteur peut être porté par 700, 701 ou 702).
PUBLIC_INDEX = {
    "tous":       ("*",       "*", "Tous les index"),
    "titre":      ("200",     "a", "Titre"),
    "auteur":     ("700,701,702", "a", "Auteur"),
    "sujet":      ("606",     "a", "Sujet"),
    "editeur":    ("210",     "c", "Éditeur"),
    "collection": ("225",     "a", "Collection"),
    "annee":      ("210",     "d", "Année de publication"),
    "isbn":       ("010",     "a", "ISBN"),
    "langue":     ("101",     "a", "Langue"),
    "resume":     ("330",     "a", "Résumé"),
    "indice":     ("676,686", "a", "Indice de classification"),
}

# L'opérateur voyage en clair dans l'adresse de la page : une recherche partagée
# par courriel reste lisible et se corrige à la main.
PUBLIC_OPERATEURS = {
    "contient": "contains",
    "exact": "exact",
    "commence": "starts_with",
    "finit": "ends_with",
    "sauf": "contains",
}

_avance_rl = Depends(rl.limiter("public_recherche_avancee", max_calls=60, window_s=60))


def _valeur_publique(valeur: str, operateur: str):
    """Traduit ce que le lecteur a saisi en opérateur de recherche.

    Les guillemets et l'astérisque priment sur la liste déroulante : ce sont les
    conventions que le lecteur connaît des moteurs de recherche, et lui demander
    d'accorder les deux serait une source d'erreur silencieuse.
    """
    from routers.search import _value_to_operator

    v = (valeur or "").strip()
    if len(v) >= 2 and v.startswith('"') and v.endswith('"'):
        return "exact", v[1:-1].strip()
    if "*" in v:
        return _value_to_operator(v)
    return PUBLIC_OPERATEURS.get(operateur, "contains"), v


def _criteres_publics(bruts: List[str]):
    """Décode les critères « index~operateur~valeur » portés par l'adresse.

    La découpe s'arrête au deuxième séparateur : une valeur qui contient elle-même
    un tilde reste entière, alors qu'un découpage complet la tronquerait.
    """
    from routers.search import AdvancedCriterion

    criteres, resume = [], []
    for brut in bruts:
        morceaux = (brut or "").split("~", 2)
        if len(morceaux) < 3:
            continue
        index, operateur, valeur = morceaux[0].strip().lower(), morceaux[1].strip().lower(), morceaux[2]
        if index not in PUBLIC_INDEX or not valeur.strip():
            continue
        zone, sous_zone, label = PUBLIC_INDEX[index]
        op, propre = _valeur_publique(valeur, operateur)
        criteres.append(AdvancedCriterion(
            zone=zone, sous_zone=sous_zone, value=propre,
            operator=op, negate=(operateur == "sauf"),
        ))
        resume.append({"index": index, "label": label, "operateur": operateur, "valeur": propre})
    return criteres, resume


@router.get("/catalogue/avance/referentiels", summary="Valeurs proposées à la recherche avancée publique",
    description="Bibliothèques, localisations et types de document réellement présents dans les collections.")
def avance_referentiels(conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, nom FROM sites WHERE actif = 1 ORDER BY nom")
    sites = cur.fetchall()
    # Les localisations temporaires en cours rejoignent la liste : un lecteur qui
    # a lu « Exposition » sur la fiche doit pouvoir filtrer dessus.
    cur.execute(f"""SELECT DISTINCT {sql_localisation_effective('e')} AS localisation
                   FROM exemplaires e
                   WHERE e.statut <> 'desherbee'
                   HAVING localisation IS NOT NULL AND localisation <> ''
                   ORDER BY localisation""")
    localisations = [r["localisation"] for r in cur.fetchall()]
    cur.execute("""SELECT DISTINCT localisation FROM exemplaires
                   WHERE localisation IS NOT NULL AND localisation <> '' AND statut <> 'desherbee'
                   ORDER BY localisation""")
    for r in cur.fetchall():
        if r["localisation"] not in localisations:
            localisations.append(r["localisation"])
    localisations.sort()
    cur.execute("""SELECT DISTINCT type_doc FROM exemplaires
                   WHERE type_doc IS NOT NULL AND type_doc <> '' AND statut <> 'desherbee'
                   ORDER BY type_doc""")
    types_doc = [r["type_doc"] for r in cur.fetchall()]
    cur.close()
    return {"sites": sites, "localisations": localisations, "types_doc": types_doc}


@router.get("/catalogue/avance", summary="Recherche avancée publique",
    description="Compose des critères index par index (zones UNIMARC nommées), combinés par ET ou OU, "
                "avec exclusion (SAUF), expression exacte entre guillemets et troncature par astérisque. "
                "Les filtres bibliothèque, localisation, type de document et disponibilité portent sur les exemplaires.")
def recherche_avancee_publique(
    c: List[str] = Query(default=[], description="Critère « index~operateur~valeur », répétable"),
    logique: str = Query("et", description="et | ou"),
    site_id: Optional[int] = None,
    localisation: Optional[str] = None,
    type_doc: Optional[str] = None,
    disponible: bool = False,
    indice: Optional[str] = None,
    page: int = 1,
    limit: int = 20,
    conn=Depends(get_db),
    _rl=_avance_rl,
):
    from routers.search import _build_advanced_query

    criteres, resume = _criteres_publics(c)
    # L'indice de classification est aussi proposé comme filtre à part, à côté de la
    # bibliothèque et de la localisation : c'est le même index, atteint sans passer
    # par la composition de critères.
    if indice and indice.strip():
        criteres_indice, resume_indice = _criteres_publics([f"indice~commence~{indice.strip()}"])
        criteres += criteres_indice
        resume += resume_indice

    filtres = {}
    if site_id:
        filtres["site_id"] = site_id
    if localisation and localisation.strip():
        filtres["localisation"] = localisation.strip()
    if type_doc and type_doc.strip():
        filtres["type_doc"] = type_doc.strip()
    if disponible:
        filtres["statut"] = "disponible"
        filtres["pret_possible"] = "oui"

    limit = max(1, min(limit, 50))
    page = max(1, page)
    if not criteres and not filtres:
        return {"hits": [], "total": 0, "page": page, "limit": limit,
                "criteres": resume, "logique": logique.lower()}

    hits, total = _build_advanced_query(
        criteres, "OU" if logique.lower() in ("ou", "or") else "ET",
        filtres, limit, (page - 1) * limit, conn, statut_notice="valide",
    )

    # Le catalogue public ne montre ni code-barres ni exemplaire désherbé : la
    # localisation d'un document se donne au lecteur, son identifiant de gestion non.
    publics = []
    cur_s = conn.cursor()
    cur_s.execute("SELECT code FROM exemplaire_statuts WHERE famille='statut' AND visible_portail=0")
    statuts_masques = {l[0] for l in cur_s.fetchall()} | {"desherbee"}
    cur_s.close()
    for h in hits:
        exemplaires = [
            {"cote": e.get("cote"), "localisation": e.get("localisation"),
             "localisation_temporaire_fin": e.get("localisation_temporaire_fin"),
             "section": e.get("section"), "site": e.get("site"), "statut": e.get("statut")}
            for e in h.get("exemplaires", []) if e.get("statut") not in statuts_masques
        ]
        if h.get("exemplaires") and not exemplaires:
            continue
        publics.append({
            "id": h["id"], "titre": h["titre"], "auteur": h["auteur"], "type_doc": h["type_doc"],
            "nb_exemplaires": len(exemplaires),
            "nb_disponibles": sum(1 for e in exemplaires if e["statut"] == "disponible"),
            "exemplaires": exemplaires,
        })

    return {"hits": publics, "total": total, "page": page, "limit": limit,
            "criteres": resume, "logique": logique.lower()}


@router.get("/catalogue/oeuvre/{work_key}", summary="Éditions d'une œuvre",
    description="Liste toutes les manifestations (éditions, traductions, supports) regroupées sous une même œuvre.")
def oeuvre_editions(work_key: str, site_id: Optional[int] = None, conn=Depends(get_db)):
    if not work_key.isalnum():  # garde-fou anti-injection : nos clés sont alphanumériques (w + hexa)
        raise HTTPException(404, "Clé d'œuvre invalide")
    try:
        result = search_sync.get_index().search("", {
            "filter": f'work_key = "{work_key}" AND statut = "valide"',
            "limit": 200,
            "sort": ["annee:desc"],
        })
        hits = result.get("hits", [])
    except Exception as e:
        raise search_sync.moteur_indisponible(e)

    notice_ids = [h["id"] for h in hits]
    if notice_ids:
        fmt = ",".join(["%s"] * len(notice_ids))
        site_clause = "AND e.site_id = %s" if site_id else ""
        site_args = [site_id] if site_id else []
        cur = conn.cursor(dictionary=True)
        cur.execute(f"""
            SELECT e.notice_id, COUNT(*) AS total,
                   SUM(CASE WHEN e.statut='disponible' AND e.pret_possible=1 THEN 1 ELSE 0 END) AS disponibles
            FROM exemplaires e
            WHERE e.notice_id IN ({fmt}) {site_clause}
            GROUP BY e.notice_id
        """, notice_ids + site_args)
        dispo = {r["notice_id"]: r for r in cur.fetchall()}
        cur.close()
        for h in hits:
            d = dispo.get(h["id"])
            h["nb_exemplaires"] = int(d["total"]) if d else 0
            h["nb_disponibles"] = int(d["disponibles"]) if d else 0

    return {"work_key": work_key, "editions": hits, "total": len(hits)}


@router.get("/oeuvre/{oeuvre_id}", summary="Œuvre (entité) et ses manifestations",
    description="Entité Œuvre — autorité Titre uniforme — et la liste de ses manifestations (éditions) reliées en base.")
def get_oeuvre(oeuvre_id: int, site_id: Optional[int] = None, conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, forme_retenue, idref, bnf_id, isni FROM autorites WHERE id=%s AND type_autorite='TU'", (oeuvre_id,))
    oeuvre = cur.fetchone()
    if not oeuvre:
        raise HTTPException(404, "Œuvre introuvable")
    cur.execute("""
        SELECT n.id, n.type_doc, no.source,
               (SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id
                WHERE z.notice_id=n.id AND z.code='200' AND sz.code='a' ORDER BY z.position LIMIT 1) AS titre,
               (SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id
                WHERE z.notice_id=n.id AND z.code='210' AND sz.code='d' ORDER BY z.position LIMIT 1) AS annee
        FROM notice_oeuvre no JOIN notices n ON n.id = no.notice_id
        WHERE no.autorite_id=%s AND n.statut='valide'
        ORDER BY annee DESC, n.id
    """, (oeuvre_id,))
    manifs = cur.fetchall()
    ids = [m["id"] for m in manifs]
    if ids:
        fmt = ",".join(["%s"] * len(ids))
        site_clause = "AND e.site_id = %s" if site_id else ""
        site_args = [site_id] if site_id else []
        cur.execute(f"""
            SELECT e.notice_id, COUNT(*) AS total,
                   SUM(CASE WHEN e.statut='disponible' AND e.pret_possible=1 THEN 1 ELSE 0 END) AS disponibles
            FROM exemplaires e WHERE e.notice_id IN ({fmt}) {site_clause} GROUP BY e.notice_id
        """, ids + site_args)
        dispo = {r["notice_id"]: r for r in cur.fetchall()}
        for m in manifs:
            d = dispo.get(m["id"])
            m["nb_exemplaires"] = int(d["total"]) if d else 0
            m["nb_disponibles"] = int(d["disponibles"]) if d else 0
    cur.close()
    return {"oeuvre": oeuvre, "manifestations": manifs, "total": len(manifs)}


@router.get("/catalogue/semantic", summary="Suggestions sémantiques",
    description="Recherche sémantique pour le catalogue public — comprend l'intention de la requête.")
def semantic_search_public(
    q: str = "",
    limit: int = Query(5, le=20),
    conn=Depends(get_db),
):
    import semantic_search
    if not semantic_search.is_available() or not q or len(q.strip()) < 3:
        return {"hits": [], "total": 0}

    results = semantic_search.search(q, top_k=limit)
    results = [r for r in results if r["score"] >= 0.60]
    if not results:
        return {"hits": [], "total": 0}

    notice_ids = [r["notice_id"] for r in results]
    score_map = {r["notice_id"]: r["score"] for r in results}

    cur = conn.cursor(dictionary=True)
    fmt = ",".join(["%s"] * len(notice_ids))
    cur.execute(f"""
        SELECT n.id, n.type_doc,
               COALESCE(sz_t.valeur, '[sans titre]') AS titre,
               COALESCE(sz_a.valeur, '') AS auteur
        FROM notices n
        LEFT JOIN zones z_t ON z_t.notice_id = n.id AND z_t.code = '200'
        LEFT JOIN sous_zones sz_t ON sz_t.zone_id = z_t.id AND sz_t.code = 'a'
        LEFT JOIN zones z_a ON z_a.notice_id = n.id AND z_a.code = '700'
        LEFT JOIN sous_zones sz_a ON sz_a.zone_id = z_a.id AND sz_a.code = 'a'
        WHERE n.id IN ({fmt}) AND n.statut = 'valide'
        GROUP BY n.id
    """, notice_ids)
    rows = {r["id"]: r for r in cur.fetchall()}
    cur.close()

    hits = []
    for nid in notice_ids:
        r = rows.get(nid)
        if r:
            hits.append({
                "id": nid,
                "titre": r["titre"],
                "auteur": r["auteur"],
                "type_doc": r["type_doc"],
                "score": round(score_map[nid], 3),
            })
    return {"hits": hits, "total": len(hits)}


# Déclarée avant /catalogue/{notice_id} : sinon « export » serait lu comme un identifiant.
# ── Export CSV catalogue ─────────────────────────────────────────────────────

@router.get("/catalogue/export")
def export_catalogue(
    q: str = Query("", max_length=LONGUEUR_MAX_REQUETE),
    type_doc: Optional[str] = None,
    disponible: Optional[bool] = None,
    facets: Optional[str] = Query(None),
    conn=Depends(get_db),
):
    """Export CSV des résultats de recherche (max 500)."""
    facets_cfg = _get_facets_cfg(conn)
    facet_keys = ["type_doc"] + [f["facet_key"] for f in facets_cfg]
    filters = _filtres_catalogue(type_doc, facets, facet_keys)
    if disponible:
        disponibles = _ids_disponibles(conn)
        if len(disponibles) <= LIMITE_FILTRE_ID:
            filters.append(f"id IN [{','.join(str(i) for i in disponibles) }]")

    try:
        result = search_sync.get_index().search(q, {
            "q": q, "limit": 500, "offset": 0,
            "filter": " AND ".join(filters),
        })
        hits = result.get("hits", [])
    except Exception:
        hits = []

    # Enrichir avec dispo
    notice_ids = [h["id"] for h in hits]
    dispo = {}
    if notice_ids:
        fmt = ",".join(["%s"] * len(notice_ids))
        cur = conn.cursor(dictionary=True)
        cur.execute(f"""
            SELECT e.notice_id,
                   COUNT(*) AS total,
                   SUM(CASE WHEN e.statut='disponible' AND e.pret_possible=1 THEN 1 ELSE 0 END) AS disponibles
            FROM exemplaires e WHERE e.notice_id IN ({fmt}) GROUP BY e.notice_id
        """, notice_ids)
        dispo = {r["notice_id"]: r for r in cur.fetchall()}
        cur.close()

    if disponible is True:
        hits = [h for h in hits if dispo.get(h["id"], {}).get("disponibles", 0) > 0]

    buf = io.StringIO()
    buf.write('\ufeff')  # BOM UTF-8
    w = csv.writer(buf, delimiter=';')
    w.writerow(['Titre', 'Auteur', 'Type', 'Année', 'Exemplaires', 'Disponibles'])
    for h in hits:
        d = dispo.get(h["id"], {})
        w.writerow(export_securise.ligne([
            h.get("titre", ""),
            h.get("auteur", ""),
            h.get("type_doc", ""),
            h.get("annee", ""),
            d.get("total", 0),
            d.get("disponibles", 0),
        ]))
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=catalogue_export.csv"},
    )


@router.get("/catalogue/{notice_id}")
def get_notice(notice_id: int, conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM notices WHERE id = %s AND statut = 'valide'", (notice_id,))
    notice = cur.fetchone()
    if not notice or _notices_masquees(conn, [notice_id]):
        raise HTTPException(404, "Notice introuvable")

    cur.execute("SELECT * FROM zones WHERE notice_id = %s ORDER BY position", (notice_id,))
    zones = cur.fetchall()
    for z in zones:
        cur.execute("SELECT * FROM sous_zones WHERE zone_id = %s ORDER BY position", (z["id"],))
        z["sous_zones"] = cur.fetchall()
    notice["zones"] = zones

    # Clé d'œuvre (récupérée de l'index pour rester cohérente avec le regroupement) :
    # permet de proposer « autres éditions de cette œuvre » sur la fiche.
    try:
        _doc = search_sync.get_index().get_document(notice_id)
        notice["work_key"] = getattr(_doc, "work_key", None)
    except Exception:
        notice["work_key"] = None

    # Le lecteur cherche le document là où il est aujourd'hui : la localisation
    # temporaire prime tant que son échéance n'est pas passée, et la date de
    # retour prévue lui dit quand le rayon habituel le retrouvera.
    cur.execute(f"""
        SELECT e.id, e.code_barres, e.cote, e.cote_type,
               {sql_localisation_effective('e')} AS localisation,
               e.localisation AS localisation_permanente,
               e.localisation_temporaire, e.localisation_temporaire_fin,
               e.section,
               e.statut, COALESCE(es.libelle, e.statut) AS statut_libelle, e.pret_possible, e.reservable, e.note AS note_publique,
               e.format_exemplaire, e.nb_licences, e.licences_utilisees,
               e.url_acces, e.drm_type,
               (e.format_exemplaire='numerique' AND (e.pnb_order_line_id IS NOT NULL OR e.note_interne LIKE 'PNB%%')) AS pret_numerique,
               s.nom AS site_nom, s.id AS site_id,
               sp.nom AS site_present_nom,
               (SELECT sd.nom FROM transits t JOIN sites sd ON sd.id=t.site_destination_id
                WHERE t.exemplaire_id=e.id AND t.statut='en_cours' ORDER BY t.id DESC LIMIT 1) AS transit_vers,
               p.date_retour_prevue
        FROM exemplaires e
        LEFT JOIN sites s ON s.id = e.site_id
        LEFT JOIN sites sp ON sp.id = e.site_present_id
        LEFT JOIN prets p ON p.exemplaire_id = e.id AND p.statut = 'en_cours'
        LEFT JOIN exemplaire_statuts es ON es.famille = 'statut' AND es.code = e.statut
        WHERE e.notice_id = %s AND e.statut NOT IN {statuts_exemplaire.SQL_MASQUES_PORTAIL}
        ORDER BY s.nom, e.cote
    """, (notice_id,))
    rows = cur.fetchall()
    for r in rows:
        r["date_retour_prevue"] = str(r["date_retour_prevue"]) if r["date_retour_prevue"] else None
        r["pret_numerique"] = bool(r.get("pret_numerique"))
        if r.get("localisation_temporaire_fin"):
            r["localisation_temporaire_fin"] = str(r["localisation_temporaire_fin"])
    notice["exemplaires"] = rows
    from services import acquisitions_suite
    cur_a = conn.cursor()
    notice["reservable_en_commande"] = acquisitions_suite.permet_reservation_anticipee(cur_a, notice_id)
    cur_a.close()

    cur.execute("""SELECT texte, auteur FROM notice_coups_de_coeur WHERE notice_id=%s AND actif=1
                   AND (date_debut IS NULL OR date_debut <= CURDATE())
                   AND (date_fin IS NULL OR date_fin >= CURDATE()) ORDER BY id""", (notice_id,))
    notice["coups_de_coeur"] = cur.fetchall()

    # Statut « en commande » (acquisitions) — affiché publiquement si activé
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='catalogue_affiche_commandes'")
    _cc = cur.fetchone()
    notice["en_commande"] = 0
    if _cc and _cc["valeur"] == "1":
        cur.execute("""
            SELECT COALESCE(SUM(l.quantite), 0) AS nb
            FROM acq_lignes_commande l
            JOIN acq_commandes c ON c.id = l.commande_id
            JOIN acq_notices an ON an.id = l.acq_notice_id
            WHERE an.notice_id = %s AND l.statut = 'en_attente'
              AND c.statut IN ('envoyee', 'partielle')
        """, (notice_id,))
        notice["en_commande"] = int((cur.fetchone() or {}).get("nb") or 0)

    # État de collection pour les périodiques
    if notice.get("type_doc") == "periodique":
        cur.execute("""
            SELECT ec.id, ec.site_id, ec.annee_debut, ec.annee_fin,
                   ec.volume_debut, ec.volume_fin, ec.numero_debut, ec.numero_fin,
                   ec.lacunes, ec.nb_recus, ec.nb_lacunes, ec.completude,
                   ec.support, ec.note_publique,
                   s.nom AS site_nom
            FROM periodiques_etat_collection ec
            LEFT JOIN sites s ON s.id = ec.site_id
            WHERE ec.notice_id = %s
            ORDER BY s.nom
        """, (notice_id,))
        etats = cur.fetchall()
        for ec in etats:
            if ec["lacunes"] and isinstance(ec["lacunes"], str):
                ec["lacunes"] = _json.loads(ec["lacunes"])
            parts = []
            if ec["volume_debut"]:
                v = f"Vol. {ec['volume_debut']}"
                if ec["volume_fin"] and ec["volume_fin"] != ec["volume_debut"]:
                    v += f" – {ec['volume_fin']}"
                parts.append(v)
            if ec["numero_debut"]:
                n = f"N°{ec['numero_debut']}"
                if ec["numero_fin"] and ec["numero_fin"] != ec["numero_debut"]:
                    n += f" – {ec['numero_fin']}"
                parts.append(n)
            if ec["annee_debut"]:
                a = f"({ec['annee_debut']}"
                if ec["annee_fin"] and ec["annee_fin"] != ec["annee_debut"]:
                    a += f" – {ec['annee_fin']}"
                a += ")"
                parts.append(a)
            lac = ec.get("lacunes") or []
            if lac:
                lac_labels = [l.get("label", "?") for l in lac[:5]]
                lac_str = ", ".join(lac_labels)
                if len(lac) > 5:
                    lac_str += f"… (+{len(lac)-5})"
                parts.append(f"[lac. {lac_str}]")
            ec["resume"] = " ".join(parts) if parts else None
        # Ajouter la politique de conservation par site
        for ec in etats:
            cur.execute("""
                SELECT conservation_duree, conservation_unite
                FROM periodiques_abonnements
                WHERE notice_id = %s AND site_id = %s AND actif = 1
                LIMIT 1
            """, (notice_id, ec["site_id"]))
            cons = cur.fetchone()
            if cons and cons["conservation_unite"] == "indefini":
                ec["conservation"] = "Conservation indéfinie"
            elif cons and cons["conservation_duree"]:
                unite = "mois" if cons["conservation_unite"] == "mois" else "an" + ("s" if cons["conservation_duree"] > 1 else "")
                ec["conservation"] = f"Conservé {cons['conservation_duree']} {unite}"
            else:
                ec["conservation"] = None

        notice["etat_collection"] = etats

    cur.close()
    return notice


# ── Envoi d'une notice par courriel depuis le catalogue public ────────

class PublicEnvoiMailIn(BaseModel):
    email: str


_envoi_mail_rl = Depends(rl.limiter("public_envoi_mail", max_calls=5, window_s=600))


@router.post("/catalogue/{notice_id}/envoyer-mail",
    summary="Envoyer une notice par courriel (public)",
    description="Permet à un visiteur d'envoyer une notice du catalogue à une adresse de courriel. "
                "Activable par paramètre, avec limitation de débit.")
def envoyer_notice_public(notice_id: int, body: PublicEnvoiMailIn,
                          conn=Depends(get_db), _rl=_envoi_mail_rl):
    import re
    from services.notice_mail import envoyer_notices
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='catalogue_public_envoi_mail'")
    r = cur.fetchone()
    cur.close()
    if not (r and r[0] == "1"):
        raise HTTPException(403, "Envoi par courriel désactivé.")
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", (body.email or "").strip()):
        raise HTTPException(400, "Adresse de courriel invalide.")
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM notices WHERE id=%s AND statut='valide'", (notice_id,))
    notice = cur.fetchone()
    if not notice:
        cur.close()
        raise HTTPException(404, "Notice introuvable")
    cur.execute("SELECT * FROM zones WHERE notice_id=%s ORDER BY position", (notice_id,))
    zones = cur.fetchall()
    for z in zones:
        cur.execute("SELECT * FROM sous_zones WHERE zone_id=%s ORDER BY position", (z["id"],))
        z["sous_zones"] = cur.fetchall()
    notice["zones"] = zones
    cur.close()
    # Aucun texte libre : un visiteur anonyme ne fait pas porter ses mots par le domaine de la
    # bibliothèque, vers une adresse de son choix.
    res = envoyer_notices(conn, [notice], body.email.strip(), "")
    if not res.get("ok"):
        raise HTTPException(502, res.get("erreur", "Échec de l'envoi."))
    return res


# ── Authentification usager (PIN obligatoire) ─────────────────────────────────

class PatronLoginIn(BaseModel):
    numero: str
    pin: str

def _create_patron_token(usager_id: int, numero: str,
                         nom: str = "", prenom: str = "") -> str:
    # Le portail reconstruit la session du lecteur à partir du seul jeton dès
    # qu'il recharge une page : sans le nom ni le prénom, l'accueil du compte
    # affiche « Bonjour, » sans personne, et l'entête perd son identité.
    payload = {
        "sub": str(usager_id),
        "numero": numero,
        "nom": nom or "",
        "prenom": prenom or "",
        "type": "patron",
        "exp": datetime.now(timezone.utc) + timedelta(hours=1),
    }
    return jwt.encode(payload, _SECRET, algorithm="HS256")

_patron_scheme = OAuth2PasswordBearer(tokenUrl="/api/public/auth/login", auto_error=False)

def get_current_patron(token: str = Depends(_patron_scheme)):
    if not token:
        raise HTTPException(401, "Authentification requise")
    try:
        return decode_jeton_de_type(token, TYPE_LECTEUR)
    except JWTError:
        raise HTTPException(401, "Token invalide ou expiré")


def _lecteur_de_l_annuaire(conn, body: "PatronLoginIn", ip):
    """Lecteur reconnu par l'annuaire, ou None : la connexion par carte et mot de passe prend le relais.

    Un mot de passe refusé par l'annuaire ne ferme pas la porte locale, car l'identifiant saisi
    peut être un numéro de carte que l'annuaire ignore. Une panne de l'annuaire non plus.
    """
    from services import annuaire_ldap as annuaire
    if not annuaire.lecteurs_actifs(conn) or not body.pin:
        return None
    cle = f"ldap-lecteur:{(body.numero or '').strip().lower()}"
    rl.refuser_si_echecs(cle, 10, 15 * 60)
    try:
        return annuaire.lecteur_par_annuaire(conn, body.numero, body.pin, ip)
    except annuaire.AnnuaireErreur as e:
        if e.nature == "refus":
            rl.noter_echec(cle)
        from services import audit_service
        audit_service.journaliser(body.numero, "auth.ldap.echec" if e.nature == "refus" else "auth.ldap.injoignable",
                                  cible=body.numero, ip=ip, details={"motif": e.message, "lecteur": True})
        return None


@router.post("/auth/unified-login")
def unified_login(body: PatronLoginIn, request: Request, conn=Depends(get_db), _rl=rl.auth_login):
    """Essaie d'abord l'auth patron, puis l'auth staff."""
    from services import audit_service, mfa_service
    from routers.users_router import _build_staff_token, _get_by_login, controler_premier_facteur

    ip = audit_service.client_ip(request)

    # 0) Lecteur de l'annuaire, quand l'établissement l'a branché
    u_annuaire = _lecteur_de_l_annuaire(conn, body, ip)

    # 1) Essai patron
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT u.id, u.numero, u.nom, u.prenom, u.email, u.sip2_pin, u.actif FROM usagers u "
        f"WHERE {cartes_lecteur.condition_numero('u')} OR (u.email = %s AND u.email <> '')",
        (body.numero, body.numero, body.numero, body.numero)
    )
    u_carte = cur.fetchone()
    cur.close()
    u = u_annuaire or u_carte
    carte_verrouillee = bool(u) and verrou_carte.verrouillee(conn, u["id"])
    if (u_annuaire and not carte_verrouillee) or (not u_annuaire and u and not carte_verrouillee and u["sip2_pin"] and bcrypt.checkpw(body.pin.encode(), u["sip2_pin"].encode())):
        verrou_carte.noter_succes(conn, u["id"])
        if not u["actif"]:
            raise HTTPException(403, "Compte désactivé — contactez la bibliothèque")
        if mfa_service.is_active(conn, "patron"):
            if not u.get("email"):
                raise HTTPException(403, "MFA activé mais aucun email configuré — contactez la bibliothèque")
            issued = mfa_service.generate_and_send(
                conn, scope="patron", user_id=int(u["id"]), email=u["email"],
                subject="QuadriSIGB — Code de vérification",
            )
            return {"otp_required": True, "account_type": "patron",
                    "session_id": issued["session_id"],
                    "otp_target": issued["otp_target"],
                    "expires_in_minutes": issued["expires_in_minutes"]}
        token = _create_patron_token(u["id"], u["numero"], u.get("nom"), u.get("prenom"))
        return {"access_token": token, "token_type": "bearer",
                "account_type": "patron", "nom": u["nom"], "prenom": u["prenom"]}

    def _echec_de_la_carte():
        if u and u.get("sip2_pin") and not carte_verrouillee:
            verrou_carte.noter_echec(conn, u["id"])

    # 2) Essai staff : les mêmes contrôles que la connexion de l'espace professionnel
    from routers.users_router import annuaire_actif, premier_facteur_agent
    cur = conn.cursor()
    row = _get_by_login(cur, body.numero)
    cur.close()
    if (row and row[8]) or annuaire_actif(conn):
        try:
            row = premier_facteur_agent(conn, body.numero, body.pin, ip)
        except HTTPException as e:
            if e.status_code != 401 or (row and row[8]):
                _echec_de_la_carte()
                raise
            row = None
    if row and row[8]:
        from services import second_facteur, totp_service
        exigence_compte = second_facteur.exigence(conn, row[5], row[6])
        if totp_service.is_totp_active(conn, int(row[0])) or exigence_compte == second_facteur.TOTP:
            raise HTTPException(403, "Ce compte exige l'application d'authentification : "
                                     "connectez-vous depuis l'espace professionnel.")
        if exigence_compte == second_facteur.COURRIEL:
            if not row[2]:
                raise HTTPException(403, "MFA activé mais aucun email configuré pour ce compte")
            issued = mfa_service.generate_and_send(
                conn, scope="staff", user_id=int(row[0]), email=row[2],
                subject="QuadriSIGB — Code de vérification",
            )
            return {"otp_required": True, "account_type": "staff",
                    "session_id": issued["session_id"],
                    "otp_target": issued["otp_target"],
                    "expires_in_minutes": issued["expires_in_minutes"]}
        return {"access_token": _build_staff_token(row), "token_type": "bearer",
                "account_type": "staff", "nom": row[3], "prenom": row[4]}

    _echec_de_la_carte()
    if carte_verrouillee:
        verrou_carte.refuser_si_verrouillee(conn, u["id"])
    if not u:
        audit_service.journaliser(body.numero, "auth.login.echec", cible=body.numero, ip=ip,
                                  details={"motif": "compte inconnu", "porte": "portail"})
    raise HTTPException(401, "Identifiant ou mot de passe incorrect")


@router.post("/auth/login")
def patron_login(body: PatronLoginIn, request: Request, conn=Depends(get_db), _rl=rl.auth_login):
    from services import audit_service
    u = _lecteur_de_l_annuaire(conn, body, audit_service.client_ip(request))
    if u:
        verrou_carte.refuser_si_verrouillee(conn, u["id"])
    else:
        cur = conn.cursor(dictionary=True)
        cur.execute(
            "SELECT u.id, u.numero, u.nom, u.prenom, u.email, u.sip2_pin, u.actif FROM usagers u "
            f"WHERE {cartes_lecteur.condition_numero('u')} OR (u.email = %s AND u.email <> '')",
            (body.numero, body.numero, body.numero, body.numero)
        )
        u = cur.fetchone()
        cur.close()
        if not u:
            raise HTTPException(401, "Numéro de carte ou mot de passe incorrect")
        verrou_carte.refuser_si_verrouillee(conn, u["id"])
        if not u["sip2_pin"]:
            raise HTTPException(401, "Aucun mot de passe configuré — contactez la bibliothèque")
        if not bcrypt.checkpw(body.pin.encode(), u["sip2_pin"].encode()):
            verrou_carte.noter_echec(conn, u["id"])
            raise HTTPException(401, "Numéro de carte ou mot de passe incorrect")
    verrou_carte.noter_succes(conn, u["id"])
    if not u["actif"]:
        raise HTTPException(403, "Compte désactivé — contactez la bibliothèque")

    # MFA — activable via paramètres_globaux.mfa_patron_actif
    try:
        from services import mfa_service
        if mfa_service.is_active(conn, "patron"):
            if not u.get("email"):
                raise HTTPException(403, "MFA activé mais aucun email configuré — contactez la bibliothèque")
            issued = mfa_service.generate_and_send(
                conn, scope="patron", user_id=int(u["id"]), email=u["email"],
                subject="QuadriSIGB — Code de vérification",
            )
            return {
                "otp_required": True,
                "session_id": issued["session_id"],
                "otp_target": issued["otp_target"],
                "expires_in_minutes": issued["expires_in_minutes"],
            }
    except HTTPException:
        raise
    except Exception:
        pass

    token = _create_patron_token(u["id"], u["numero"], u.get("nom"), u.get("prenom"))
    return {"access_token": token, "token_type": "bearer", "nom": u["nom"], "prenom": u["prenom"]}


class PatronVerifyOtpIn(BaseModel):
    session_id: str
    code: str


@router.post("/auth/verify-otp")
def patron_verify_otp(body: PatronVerifyOtpIn, conn=Depends(get_db), _rl=rl.auth_otp):
    from services import mfa_service
    try:
        user_id = mfa_service.verify(conn, scope="patron",
                                     session_id=body.session_id, code=body.code)
    except mfa_service.MfaInvalid as e:
        raise HTTPException(401, str(e))
    except mfa_service.MfaExpired:
        raise HTTPException(401, "Code expiré — relancez la connexion")
    except mfa_service.MfaTooManyAttempts:
        raise HTTPException(429, "Trop de tentatives — relancez la connexion")

    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id, numero, nom, prenom, actif FROM usagers WHERE id=%s", (user_id,))
    u = cur.fetchone()
    cur.close()
    if not u or not u["actif"]:
        raise HTTPException(403, "Compte inactif")
    token = _create_patron_token(u["id"], u["numero"], u.get("nom"), u.get("prenom"))
    return {"access_token": token, "token_type": "bearer", "nom": u["nom"], "prenom": u["prenom"]}

# ── Suggestions (opt-in) ─────────────────────────────────────────────────────

@router.get("/mon-compte/opt-suggestions")
def get_opt_suggestions(patron=Depends(get_current_patron), conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT opt_suggestions FROM usagers WHERE id = %s", (patron["sub"],))
    row = cur.fetchone()
    cur.close()
    return {"actif": bool(row["opt_suggestions"]) if row else False}


class OptSuggestionsIn(BaseModel):
    actif: bool

@router.put("/mon-compte/opt-suggestions")
def set_opt_suggestions(body: OptSuggestionsIn, patron=Depends(get_current_patron), conn=Depends(get_db)):
    cur = conn.cursor()
    cur.execute("UPDATE usagers SET opt_suggestions = %s WHERE id = %s", (int(body.actif), patron["sub"]))

    # Si révocation → anonymiser les prêts rendus au-delà de la rétention
    if not body.actif:
        cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='retention_prets_mois'")
        row = cur.fetchone()
        mois = int(row[0]) if row else 2
        cur.execute("""
            UPDATE prets SET usager_id = NULL
            WHERE usager_id = %s AND statut = 'rendu'
              AND date_retour_effective < DATE_SUB(NOW(), INTERVAL %s MONTH)
        """, (patron["sub"], mois))

    conn.commit()
    cur.close()
    return {"actif": body.actif}


@router.get("/mon-compte/suggestions")
def mes_suggestions(patron=Depends(get_current_patron), conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT us.id, us.notice_id, us.serie_titre, us.lu, us.created_at,
               COALESCE(sz.valeur, '[sans titre]') AS titre
        FROM usager_suggestions us
        JOIN notices n ON n.id = us.notice_id
        LEFT JOIN zones z ON z.notice_id = n.id AND z.code = '200'
        LEFT JOIN sous_zones sz ON sz.zone_id = z.id AND sz.code = 'a'
        WHERE us.usager_id = %s
        ORDER BY us.created_at DESC
        LIMIT 50
    """, (patron["sub"],))
    rows = cur.fetchall()
    cur.close()
    return rows


@router.put("/mon-compte/suggestions/{suggestion_id}/lu")
def marquer_suggestion_lue(suggestion_id: int, patron=Depends(get_current_patron), conn=Depends(get_db)):
    cur = conn.cursor()
    cur.execute("UPDATE usager_suggestions SET lu = 1 WHERE id = %s AND usager_id = %s",
                (suggestion_id, patron["sub"]))
    conn.commit()
    cur.close()
    return {"ok": True}


class SuggestionAchatIn(BaseModel):
    titre: str
    auteur: str = ""
    isbn: str = ""
    editeur: str = ""
    notes: str = ""
    reserver: bool = False  # réserver dès la suggestion, si le réglage du réseau le permet
    lien_externe: str = ""


@router.get("/mon-compte/suggestions-achat", summary="Mes suggestions d'achat",
    description="Liste les suggestions d'achat déposées par l'usager et leur statut.")
def mes_suggestions_achat(patron=Depends(get_current_patron), conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute("""SELECT id, titre, auteur, statut, motif_rejet, lien_externe, created_at
                   FROM acq_suggestions WHERE usager_id=%s ORDER BY created_at DESC LIMIT 50""",
                (patron["sub"],))
    rows = cur.fetchall()
    cur.close()
    for r in rows:
        r["created_at"] = str(r["created_at"])
    return rows


@router.post("/mon-compte/suggestion-achat", summary="Déposer une suggestion d'achat",
    description="L'usager authentifié propose l'acquisition d'un document ; un accusé de réception lui est envoyé par courriel.")
def deposer_suggestion_achat(body: SuggestionAchatIn, patron=Depends(get_current_patron), conn=Depends(get_db)):
    if not body.titre.strip():
        raise HTTPException(400, "Le titre est obligatoire.")
    lien = body.lien_externe.strip()
    if lien and not lien.lower().startswith(("https://", "http://")):
        raise HTTPException(400, "Le lien doit commencer par https:// ou http://.")
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='suggestions_achat_actives'")
    reglage = cur.fetchone()
    if reglage and reglage["valeur"] == "0":
        cur.close(); raise HTTPException(403, "Les suggestions d'achat ne sont pas ouvertes.")
    # anti-abus : plafond par usager sur 24 h
    cur.execute("SELECT COUNT(*) AS n FROM acq_suggestions WHERE usager_id=%s AND created_at > (NOW() - INTERVAL 1 DAY)",
                (patron["sub"],))
    if (cur.fetchone() or {}).get("n", 0) >= 10:
        cur.close(); raise HTTPException(429, "Trop de suggestions déposées récemment, réessayez plus tard.")
    from services.guichet_lecteur import reglage as _reglage_portail
    reservation = body.reserver and _reglage_portail(cur, "reservation_sur_suggestion", "false") == "true"
    cur.execute("""INSERT INTO acq_suggestions (titre, auteur, isbn, editeur, notes, lien_externe, usager_id, statut, reservation_demandee)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,'proposee',%s)""",
                (body.titre.strip()[:500], body.auteur.strip()[:255], body.isbn.strip()[:20],
                 body.editeur.strip()[:255], (body.notes or "").strip(), lien[:1000] or None, patron["sub"], int(bool(reservation))))
    sid = cur.lastrowid
    cur.execute("SELECT email FROM usagers WHERE id=%s", (patron["sub"],))
    u = cur.fetchone()
    conn.commit(); cur.close()
    from services.acquisitions_suite import rattacher_suggestion
    rattacher_suggestion(conn, sid)
    if u and u.get("email"):
        try:
            from services.notification_service import send_email
            send_email(u["email"], "Votre suggestion d'achat a bien été reçue",
                       f"Bonjour,\n\nVotre suggestion d'achat « {body.titre.strip()} » a bien été enregistrée par la médiathèque. "
                       f"Vous serez informé(e) de la suite qui lui sera donnée.\n\nCordialement.")
        except Exception:
            pass
    return {"ok": True, "id": sid}


class CoordonneesIn(BaseModel):
    email: str = ""
    telephone: str = ""
    adresse: str = ""
    code_postal: str = ""
    ville: str = ""


def _coordonnees_modifiables(conn) -> bool:
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='compte_modif_coordonnees_active'")
    r = cur.fetchone(); cur.close()
    return (r[0] if r else "1") != "0"


@router.get("/mon-compte/coordonnees", summary="Mes coordonnées",
    description="Coordonnées de l'usager et indication si la modification en ligne est autorisée par la bibliothèque.")
def get_coordonnees(patron=Depends(get_current_patron), conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT email, telephone, adresse, code_postal, ville FROM usagers WHERE id=%s", (patron["sub"],))
    u = cur.fetchone() or {}
    cur.close()
    u["modifiable"] = _coordonnees_modifiables(conn)
    return u


@router.get("/adresses/completer", summary="Propositions d'adresses",
    description="Normalise une adresse en cours de saisie. L'appel au service de "
                "normalisation part du serveur de la bibliothèque : le navigateur du "
                "lecteur ne joint aucun domaine tiers.")
def completer_adresse_publique(
    q: str = Query("", max_length=200, description="Adresse en cours de saisie"),
    limit: int = Query(5, ge=1, le=10),
    patron=Depends(get_current_patron),
    conn=Depends(get_db),
):
    from services import adresses
    return adresses.completer(conn, q, limite=limit, type_adresse="housenumber")


@router.put("/mon-compte/coordonnees", summary="Mettre à jour mes coordonnées",
    description="L'usager met à jour ses coordonnees ; possible uniquement si la bibliotheque l'autorise (parametre compte_modif_coordonnees_active).")
def update_coordonnees(body: CoordonneesIn, patron=Depends(get_current_patron), conn=Depends(get_db)):
    if not _coordonnees_modifiables(conn):
        raise HTTPException(403, "La modification des coordonnees en ligne n'est pas autorisee par votre bibliotheque.")
    cur = conn.cursor()
    cur.execute("UPDATE usagers SET email=%s, telephone=%s, adresse=%s, code_postal=%s, ville=%s WHERE id=%s",
                (body.email.strip()[:255], body.telephone.strip()[:30], body.adresse.strip()[:255],
                 body.code_postal.strip()[:10], body.ville.strip()[:100], patron["sub"]))
    conn.commit(); cur.close()
    return {"ok": True}


# ── Mon compte ────────────────────────────────────────────────────────────────

@router.get("/mon-compte/prets")
def mes_prets(patron=Depends(get_current_patron), conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT p.id, p.date_pret, p.date_retour_prevue, p.statut,
               e.code_barres, e.cote,
               COALESCE(sz.valeur, '[sans titre]') AS titre,
               n.id AS notice_id,
               s.nom AS site_nom
        FROM prets p
        JOIN exemplaires e ON e.id = p.exemplaire_id
        JOIN notices n ON n.id = e.notice_id
        LEFT JOIN zones z ON z.notice_id = e.notice_id AND z.code='200'
        LEFT JOIN sous_zones sz ON sz.zone_id = z.id AND sz.code='a'
        LEFT JOIN sites s ON s.id = e.site_id
        WHERE p.usager_id = %s AND p.statut = 'en_cours'
        ORDER BY p.date_retour_prevue ASC
    """, (int(patron["sub"]),))
    prets = cur.fetchall()
    cur.close()
    today = date.today()
    for p in prets:
        drp = p["date_retour_prevue"]
        p["retard_jours"] = (today - drp).days if drp and drp < today else 0
        p["date_pret"] = str(p["date_pret"])
        p["date_retour_prevue"] = str(drp) if drp else None
    return prets


@router.get("/mon-compte/famille", summary="Comptes rattachés (compte famille)",
    description="Liste des usagers rattachés au compte maître connecté, avec un résumé de leurs prêts et réservations.")
def ma_famille(patron=Depends(get_current_patron), conn=Depends(get_db)):
    uid = int(patron["sub"])
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT u.id, u.numero, u.nom, u.prenom,
               (SELECT COUNT(*) FROM prets p WHERE p.usager_id=u.id AND p.statut='en_cours') AS nb_prets,
               (SELECT COUNT(*) FROM reservations r WHERE r.usager_id=u.id
                  AND r.statut IN ('en_attente','disponible','suspendue','en_transit')) AS nb_reservations,
               (SELECT MIN(p.date_retour_prevue) FROM prets p WHERE p.usager_id=u.id AND p.statut='en_cours') AS prochain_retour
        FROM usagers u
        WHERE u.compte_maitre_id = %s AND u.actif = 1
        ORDER BY u.nom, u.prenom
    """, (uid,))
    membres = cur.fetchall()
    cur.close()
    today = date.today()
    for m in membres:
        pr = m["prochain_retour"]
        m["prochain_retour"] = str(pr) if pr else None
        m["en_retard"] = bool(pr and pr < today)
    return membres


@router.get("/mon-compte/famille/{member_id}/prets", summary="Prêts d'un compte rattaché")
def famille_prets(member_id: int, patron=Depends(get_current_patron), conn=Depends(get_db)):
    uid = int(patron["sub"])
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id FROM usagers WHERE id=%s AND compte_maitre_id=%s", (member_id, uid))
    if not cur.fetchone():
        cur.close()
        raise HTTPException(403, "Ce compte n'est pas rattaché au vôtre.")
    cur.execute("""
        SELECT p.id, p.date_pret, p.date_retour_prevue, p.statut,
               COALESCE(sz.valeur, '[sans titre]') AS titre, n.id AS notice_id
        FROM prets p
        JOIN exemplaires e ON e.id = p.exemplaire_id
        JOIN notices n ON n.id = e.notice_id
        LEFT JOIN zones z ON z.notice_id = e.notice_id AND z.code='200'
        LEFT JOIN sous_zones sz ON sz.zone_id = z.id AND sz.code='a'
        WHERE p.usager_id = %s AND p.statut = 'en_cours'
        ORDER BY p.date_retour_prevue ASC
    """, (member_id,))
    prets = cur.fetchall()
    cur.close()
    today = date.today()
    for p in prets:
        drp = p["date_retour_prevue"]
        p["retard_jours"] = (today - drp).days if drp and drp < today else 0
        p["date_pret"] = str(p["date_pret"])
        p["date_retour_prevue"] = str(drp) if drp else None
    return prets


_TITRE_SQ = ("(SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id "
             "WHERE z.notice_id=%(col)s AND z.code='200' AND sz.code='a' LIMIT 1)")
_AUTEUR_SQ = ("(SELECT sz.valeur FROM zones z JOIN sous_zones sz ON sz.zone_id=z.id "
              "WHERE z.notice_id=%(col)s AND z.code='200' AND sz.code='f' LIMIT 1)")


@router.get("/notices/{notice_id}/aussi-empruntes", summary="Les lecteurs ont aussi emprunté",
    description="Recommandation collaborative par co-emprunt. Lecture du précalcul nocturne.")
def aussi_empruntes(notice_id: int, limit: int = 8, conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute(f"""
        SELECT r.notice_reco_id AS notice_id, r.score,
               COALESCE({_TITRE_SQ % {'col': 'r.notice_reco_id'}}, '[sans titre]') AS titre,
               {_AUTEUR_SQ % {'col': 'r.notice_reco_id'}} AS auteur
        FROM reco_co_emprunts r
        WHERE r.notice_id = %s
        ORDER BY r.score DESC, r.notice_reco_id
        LIMIT %s
    """, (notice_id, max(1, min(limit, 24))))
    rows = cur.fetchall()
    cur.close()
    return rows


@router.get("/mon-compte/recommandations", summary="Recommandations personnalisées du lecteur",
    description="Agrège les co-emprunts des titres déjà empruntés par le lecteur, hors titres déjà empruntés.")
def mes_recommandations(limit: int = 8, patron=Depends(get_current_patron), conn=Depends(get_db)):
    uid = int(patron["sub"])
    cur = conn.cursor(dictionary=True)
    cur.execute(f"""
        SELECT r.notice_reco_id AS notice_id, SUM(r.score) AS score,
               COALESCE({_TITRE_SQ % {'col': 'r.notice_reco_id'}}, '[sans titre]') AS titre,
               {_AUTEUR_SQ % {'col': 'r.notice_reco_id'}} AS auteur
        FROM reco_co_emprunts r
        WHERE r.notice_id IN (
                SELECT DISTINCT e.notice_id FROM prets p JOIN exemplaires e ON e.id=p.exemplaire_id WHERE p.usager_id=%s)
          AND r.notice_reco_id NOT IN (
                SELECT DISTINCT e.notice_id FROM prets p JOIN exemplaires e ON e.id=p.exemplaire_id WHERE p.usager_id=%s)
        GROUP BY r.notice_reco_id
        ORDER BY score DESC, r.notice_reco_id
        LIMIT %s
    """, (uid, uid, max(1, min(limit, 24))))
    rows = cur.fetchall()
    cur.close()
    for r in rows:
        r["score"] = int(r["score"]) if r["score"] is not None else 0
    return rows


@router.get("/mon-compte/portefeuille")
def mon_portefeuille(patron=Depends(get_current_patron), conn=Depends(get_db)):
    """Solde et derniers mouvements du porte-monnaie (vue usager)."""
    usager_id = int(patron["sub"])
    cur = conn.cursor()
    cur.execute("SELECT solde_portefeuille FROM usagers WHERE id=%s", (usager_id,))
    row = cur.fetchone()
    solde = float(row[0]) if row else 0.0
    cur.execute("""
        SELECT id, type, montant, motif, created_at
        FROM portefeuille_mouvements
        WHERE usager_id=%s
        ORDER BY created_at DESC
        LIMIT 20
    """, (usager_id,))
    cols = ["id", "type", "montant", "motif", "created_at"]
    mouvements = []
    for r in cur.fetchall():
        d = dict(zip(cols, r))
        d["montant"] = float(d["montant"])
        if d["created_at"]:
            d["created_at"] = str(d["created_at"])
        mouvements.append(d)
    cur.close()
    return {"solde": solde, "mouvements": mouvements}


@router.post("/mon-compte/prets/{pret_id}/renouveler")
def renouveler(pret_id: int, patron=Depends(get_current_patron), conn=Depends(get_db)):
    from services.prolongation import prolonger
    cur = conn.cursor()
    cur.execute("SELECT usager_id FROM prets WHERE id = %s", (pret_id,))
    pret = cur.fetchone()
    if not pret or pret[0] != int(patron["sub"]):
        cur.close()
        raise HTTPException(404, "Prêt introuvable")
    cur.close()
    resultat = prolonger(conn, pret_id)
    if not resultat["ok"]:
        raise HTTPException(400, resultat["motif"])
    return {"ok": True, "nouvelle_date_retour": resultat["nouvelle_date"]}


@router.get("/mon-compte/reservations")
def mes_reservations(patron=Depends(get_current_patron), conn=Depends(get_db)):
    from services.reservation_delay import compute_duree_stats_par_type_doc, estimate_delay

    cur = conn.cursor(dictionary=True)

    # 1. Récupérer les réservations de l'usager + la position dans la queue
    #    et le type_doc majoritaire de la notice (pour le modèle de durée)
    cur.execute("""
        WITH ma_queue AS (
            SELECT r.id, r.notice_id, r.statut, r.date_resa, r.date_expiration,
                   RANK() OVER (
                       PARTITION BY r.notice_id
                       ORDER BY r.priorite DESC, r.date_resa ASC
                   ) AS position_queue
            FROM reservations r
            WHERE r.statut IN ('en_attente','disponible')
        )
        SELECT q.id, q.notice_id, q.statut, q.date_resa, q.date_expiration, q.position_queue,
               r.creneau_retrait_date, r.creneau_retrait_debut, r.creneau_retrait_fin,
               COALESCE(sz.valeur, '[sans titre]') AS titre,
               (SELECT e.type_doc FROM exemplaires e
                WHERE e.notice_id = q.notice_id AND e.pret_possible = 1
                GROUP BY e.type_doc
                ORDER BY COUNT(*) DESC
                LIMIT 1) AS type_doc_dominant,
               (SELECT COUNT(*) FROM exemplaires e
                WHERE e.notice_id = q.notice_id
                  AND e.pret_possible = 1
                  AND e.statut NOT IN ('perdue','desherbee')) AS nb_exemplaires_actifs
        FROM ma_queue q
        JOIN reservations r ON r.id = q.id
        JOIN notices n ON n.id = q.notice_id
        LEFT JOIN zones z ON z.notice_id = n.id AND z.code='200'
        LEFT JOIN sous_zones sz ON sz.zone_id = z.id AND sz.code='a'
        WHERE r.usager_id = %s
        ORDER BY q.date_resa ASC
    """, (int(patron["sub"]),))
    rows = cur.fetchall()
    cur.close()

    # 2. Statistiques de durée effective des prêts par type_doc (une seule requête)
    stats_by_type = compute_duree_stats_par_type_doc(conn)

    # 3. Enrichir chaque résa avec le délai estimé
    for r in rows:
        r["date_reservation"] = str(r["date_resa"])
        r["date_expiration"] = str(r["date_expiration"]) if r["date_expiration"] else None
        r.pop("date_resa", None)

        # Créneau de retrait choisi (Clique & Collecte)
        cdate = r.pop("creneau_retrait_date", None)
        cdeb = r.pop("creneau_retrait_debut", None)
        cfin = r.pop("creneau_retrait_fin", None)
        def _hm(td):
            if td is None:
                return None
            secs = int(td.total_seconds()) if hasattr(td, "total_seconds") else None
            return f"{secs // 3600:02d}:{(secs % 3600) // 60:02d}" if secs is not None else str(td)
        r["creneau_retrait"] = {"date": str(cdate), "debut": _hm(cdeb), "fin": _hm(cfin)} if cdate else None

        position = int(r.pop("position_queue") or 1)
        nb_ex = int(r.pop("nb_exemplaires_actifs") or 1)
        type_doc = r.pop("type_doc_dominant")

        # Si déjà disponible, on n'estime pas
        if r["statut"] == "disponible":
            r["delai"] = None
        else:
            r["delai"] = estimate_delay(position, type_doc, stats_by_type, nb_ex)
            r["position_queue"] = position

    return rows


# ── Mot de passe oublié ────────────────────────────────────────────────────────

class ResetRequestIn(BaseModel):
    numero: str

class ResetConfirmIn(BaseModel):
    token: str
    nouveau_pin: str

def _send_reset_email(to_email: str, nom: str, reset_link: str):
    smtp_host = os.getenv("SMTP_HOST", "")
    if not smtp_host:
        return  # SMTP non configuré — log seulement
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_user = os.getenv("SMTP_USER", "")
    smtp_pass = os.getenv("SMTP_PASS", "")
    smtp_from = os.getenv("SMTP_FROM", smtp_user)
    nom_bib   = os.getenv("NOM_BIBLIOTHEQUE", "la bibliothèque")
    body = f"""Bonjour {nom},

Vous avez demandé la réinitialisation de votre code PIN pour accéder au catalogue de {nom_bib}.

Cliquez sur le lien ci-dessous pour choisir un nouveau PIN (valable 1 heure) :

{reset_link}

Si vous n'êtes pas à l'origine de cette demande, ignorez simplement ce message.

Cordialement,
{nom_bib}
"""
    msg = MIMEText(body, "plain", "utf-8")
    msg["Subject"] = f"Réinitialisation de votre mot de passe — {nom_bib}"
    msg["From"]    = smtp_from
    msg["To"]      = to_email
    try:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as s:
            s.ehlo()
            if smtp_port != 465:
                s.starttls()
            if smtp_user:
                s.login(smtp_user, smtp_pass)
            s.sendmail(smtp_from, [to_email], msg.as_string())
    except Exception as e:
        print(f"[SMTP ERROR] {e}")


def _empreinte_du_code(sip2_pin: Optional[str]) -> str:
    return hmac.new(_SECRET.encode(), b"pin_reset:" + (sip2_pin or "").encode(), hashlib.sha256).hexdigest()[:32]


@router.post("/auth/reset-request")
def reset_request(body: ResetRequestIn, conn=Depends(get_db), _rl=rl.auth_otp):
    """Envoie un lien de réinitialisation PIN à l'email de l'usager."""
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT u.id, u.numero, u.nom, u.prenom, u.email, u.actif, u.sip2_pin FROM usagers u "
        f"WHERE {cartes_lecteur.condition_numero('u')}",
        (body.numero, body.numero, body.numero)
    )
    u = cur.fetchone()
    cur.close()
    # Réponse générique pour ne pas révéler si le numéro existe
    if not u or not u["email"] or not u["actif"]:
        return {"detail": "Si ce numéro est enregistré avec un email, vous recevrez un message."}
    # Le lien n'est conservé nulle part : il porte l'empreinte du code en vigueur à sa demande.
    # Tout changement de code, dont son propre usage, invalide donc les liens déjà envoyés.
    payload = {
        "sub": str(u["id"]),
        "type": TYPE_REINITIALISATION,
        "pv": _empreinte_du_code(u["sip2_pin"]),
        "exp": datetime.now(timezone.utc) + timedelta(hours=1),
    }
    token = jwt.encode(payload, _SECRET, algorithm="HS256")
    base_url = os.getenv("PUBLIC_BASE_URL", "")
    reset_link = f"{base_url}/mon-compte/reset-mdp?token={token}"
    nom = u["prenom"] or u["nom"] or "Cher usager"
    _send_reset_email(u["email"], nom, reset_link)
    return {"detail": "Si ce numéro est enregistré avec un email, vous recevrez un message."}


@router.post("/auth/reset-confirm")
def reset_confirm(body: ResetConfirmIn, conn=Depends(get_db), _rl=rl.auth_otp):
    """Valide le token de réinitialisation et met à jour le PIN. Le lien sert une seule fois."""
    try:
        payload = decode_jeton_de_type(body.token, TYPE_REINITIALISATION)
    except JWTError:
        raise HTTPException(400, "Lien invalide ou expiré")
    if not body.nouveau_pin or len(body.nouveau_pin) < 8:
        raise HTTPException(400, "Le mot de passe doit comporter au moins 8 caractères")
    usager_id = int(payload["sub"])
    cur = conn.cursor()
    cur.execute("SELECT sip2_pin, actif FROM usagers WHERE id=%s", (usager_id,))
    ligne = cur.fetchone()
    if not ligne or not ligne[1] or not hmac.compare_digest(str(payload.get("pv") or ""), _empreinte_du_code(ligne[0])):
        cur.close()
        raise HTTPException(400, "Lien invalide ou déjà utilisé : demandez-en un nouveau.")
    pin_hash = bcrypt.hashpw(body.nouveau_pin.encode(), bcrypt.gensalt()).decode()
    # La condition sur l'ancien code départage deux envois simultanés du même lien.
    cur.execute("UPDATE usagers SET sip2_pin=%s WHERE id=%s AND sip2_pin <=> %s", (pin_hash, usager_id, ligne[0]))
    pose = cur.rowcount
    conn.commit()
    cur.close()
    if not pose:
        raise HTTPException(400, "Lien invalide ou déjà utilisé : demandez-en un nouveau.")
    verrou_carte.noter_succes(conn, usager_id)
    return {"detail": "Mot de passe mis à jour — vous pouvez maintenant vous connecter."}


# ── Config affichage notice publique ──────────────────────────────────────────

@router.get("/notice-fields")
def get_notice_fields(conn=Depends(get_db)):
    """Configuration des champs affichés sur la fiche notice publique."""
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT id, zone_code, sous_zone_code, libelle, section, ordre, rebond
        FROM opac_champs_notice
        WHERE actif = 1
        ORDER BY ordre, id
    """)
    rows = cur.fetchall()
    cur.close()
    return rows


# ── Nouveautés ───────────────────────────────────────────────────────────────

@router.get("/nouveautes")
def get_nouveautes(
    limit: int = 20,
    mois: Optional[int] = None,
    type_doc: Optional[str] = None,
    avec_vignette: bool = False,
    conn=Depends(get_db),
):
    """Nouveautés = notices dont la première acquisition date de moins de X mois.
    Exclut les réassorts (notice dont un exemplaire plus ancien existe déjà).
    avec_vignette=true : ne retourne que les notices avec couverture locale ou ISBN."""
    if mois is None:
        mois = _mois_nouveautes(conn)
    cur = conn.cursor(dictionary=True)
    type_clause = "AND n.type_doc = %s" if type_doc else ""
    type_vals = [type_doc] if type_doc else []
    # Récupérer plus que demandé si filtre vignette (on filtre après)
    fetch_limit = limit * 3 if avec_vignette else limit
    cur.execute(f"""
        SELECT n.id, n.type_doc,
               MIN(e.date_acquisition) AS premiere_acquisition,
               MAX(CASE WHEN z.code='200' AND sz.code='a' THEN sz.valeur END) AS titre,
               MAX(CASE WHEN z.code='200' AND sz.code='f' THEN sz.valeur END) AS auteur,
               MAX(CASE WHEN z.code='210' AND sz.code='d' THEN sz.valeur END) AS annee,
               MAX(CASE WHEN z.code='010' AND sz.code='a' THEN sz.valeur END) AS isbn
        FROM notices n
        JOIN exemplaires e ON e.notice_id = n.id AND e.statut != 'desherbee'
        JOIN zones z ON z.notice_id = n.id
        JOIN sous_zones sz ON sz.zone_id = z.id
        WHERE n.statut = 'valide'
          AND e.date_acquisition IS NOT NULL
          {type_clause}
        GROUP BY n.id
        HAVING premiere_acquisition >= DATE_SUB(CURDATE(), INTERVAL %s MONTH)
        ORDER BY premiere_acquisition DESC
        LIMIT %s
    """, type_vals + [mois, fetch_limit])
    rows = cur.fetchall()
    cur.close()

    if avec_vignette:
        # Filtrer côté serveur les notices sans ISBN et sans couverture locale
        covers_dir = "/app/uploads/covers"
        filtered = []
        for r in rows:
            has_local = any(
                os.path.isfile(os.path.join(covers_dir, f"{r['id']}.{ext}"))
                for ext in ("jpg", "jpeg", "png", "webp")
            )
            if has_local or r.get("isbn"):
                filtered.append(r)
            if len(filtered) >= limit:
                break
        rows = filtered

    for r in rows:
        r["premiere_acquisition"] = str(r["premiere_acquisition"]) if r["premiere_acquisition"] else None
    return rows


# ── Autocomplétion catalogue ──────────────────────────────────────────────────

@router.get("/suggest")
def suggest(q: str = Query("", max_length=LONGUEUR_MAX_REQUETE), limit: int = 5):
    if len(q) < 2:
        return []
    try:
        result = search_sync.get_index().search(q, {
            "limit": max(1, min(limit, LIMITE_SUGGESTIONS)),
            "attributesToRetrieve": ["id", "titre", "auteur", "type_doc"],
            "filter": 'statut = "valide"',
        })
        return [
            {"id": h["id"], "titre": h.get("titre", ""), "auteur": h.get("auteur", ""), "type_doc": h.get("type_doc", "")}
            for h in result.get("hits", [])
        ]
    except Exception:
        return []


# ── Blocs CMS publics ─────────────────────────────────────────────────────────

@router.get("/nav")
def get_nav(lang: Optional[str] = None, conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    target_lang = (lang or 'fr').strip().lower()[:5]
    cur.execute("""
        SELECT id, type, slug, titre, parent_id, ordre, lang, masque_mobile
        FROM pages_nav
        WHERE dans_nav=1 AND actif=1 AND lang=%s
        ORDER BY ordre, id
    """, (target_lang,))
    rows = cur.fetchall()
    cur.close()
    # Construction récursive de l'arbre (profondeur arbitraire, l'admin contrôle visuellement à 3 max)
    by_id = {r["id"]: r for r in rows}
    for r in rows:
        r["children"] = []
    for r in rows:
        pid = r["parent_id"]
        if pid is not None and pid in by_id:
            by_id[pid]["children"].append(r)
    # Tri des enfants par ordre à chaque niveau
    for r in rows:
        r["children"].sort(key=lambda x: (x["ordre"], x["id"]))
    return [r for r in rows if r["parent_id"] is None]

@router.get("/page-meta")
def get_page_meta(slug: str, conn=Depends(get_db)):
    """Métadonnées SEO d'une page (titre, meta description, OpenGraph) pour injection dans le <head>.
    Expose aussi la langue de la page et la liste des traductions disponibles (pour le LangSwitcher)."""
    cur = conn.cursor(dictionary=True)
    cur.execute(
        "SELECT id, slug, titre, meta_description, og_title, og_image, actif, lang, translation_of, gabarit "
        "FROM pages_nav WHERE slug=%s AND actif=1 LIMIT 1",
        (slug,)
    )
    row = cur.fetchone()
    if not row:
        cur.close()
        return {}
    # Source = la page elle-même si elle n'est pas une traduction, sinon translation_of
    src_id = row.get("translation_of") or row["id"]
    cur.execute(
        "SELECT lang, slug, titre FROM pages_nav "
        "WHERE actif=1 AND (id=%s OR translation_of=%s) "
        "ORDER BY id",
        (src_id, src_id)
    )
    translations = cur.fetchall()
    cur.close()
    return {
        "titre": row["titre"],
        "meta_description": row.get("meta_description") or None,
        "og_title": row.get("og_title") or row["titre"],
        "og_image": row.get("og_image") or None,
        "lang": row.get("lang") or "fr",
        "translations": translations,
        "gabarit": row.get("gabarit") or "standard",
    }


@router.get("/blocs")
def get_blocs(slug: str = None, site_id: int = None, lang: str = None, conn=Depends(get_db)):
    from services.heure_locale import maintenant
    cur = conn.cursor(dictionary=True)
    # Un bloc programmé paraît à l'heure près : l'heure manquante vaut le début de la
    # première journée et la fin de la dernière. NULL aux deux bornes : pas de limite.
    instant = maintenant(conn)
    where = [
        "actif = 1",
        "(date_debut IS NULL OR TIMESTAMP(date_debut, COALESCE(heure_debut, '00:00:00')) <= %s)",
        "(date_fin IS NULL OR TIMESTAMP(date_fin, COALESCE(heure_fin, '23:59:59')) >= %s)",
    ]
    vals = [instant, instant]
    if slug:
        where.append("slug = %s"); vals.append(slug)
    if site_id:
        where.append("(site_id = %s OR site_id IS NULL)"); vals.append(site_id)
    if lang:
        where.append("lang = %s"); vals.append(lang.strip().lower()[:5])
    cur.execute(f"SELECT id, slug, type, titre, contenu, image_url, panier_id, site_id, ordre, column_span, row_break, "
                f"masque_mobile, masque_tablette, masque_ordinateur "
                f"FROM blocs_contenu WHERE {' AND '.join(where)} ORDER BY ordre, id", vals)
    rows = cur.fetchall()
    cur.close()
    return rows


# ── Réservation ───────────────────────────────────────────────────────────────

class ReservationIn(BaseModel):
    notice_id: int
    site_id: Optional[int] = None
    exemplaire_id: Optional[int] = None


def _sites_de_retrait(conn, notice_id: int) -> list:
    """Bibliothèques où retirer le document.

    Avec le transit, tout le réseau convient ; sans lui, seules les bibliothèques
    qui détiennent un exemplaire réservable peuvent mettre le document de côté.
    """
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='reservation_transit'")
    transit = (cur.fetchone() or {}).get("valeur") == "true"
    if transit:
        cur.execute("SELECT id, nom FROM sites WHERE actif=1 ORDER BY nom")
    else:
        cur.execute("""SELECT DISTINCT s.id, s.nom FROM exemplaires e JOIN sites s ON s.id=e.site_id
                       WHERE e.notice_id=%s AND e.reservable=1 AND s.actif=1
                         AND e.statut NOT IN ('perdue','desherbee') ORDER BY s.nom""", (notice_id,))
    lignes = cur.fetchall()
    cur.close()
    return lignes


@router.get("/notices/{notice_id}/retrait", summary="Options de réservation d'un document",
    description="Bibliothèques de retrait proposées et réglages de réservation applicables à cette notice.")
def options_retrait(notice_id: int, conn=Depends(get_db)):
    cur = conn.cursor()
    cur.execute("SELECT cle, valeur FROM parametres_globaux WHERE cle IN "
                "('reservation_sur_disponible','reservation_exemplaire_active','reservation_choix_retrait')")
    reglages = dict(cur.fetchall())
    cur.close()
    return {
        "sites": _sites_de_retrait(conn, notice_id),
        "sur_disponible": reglages.get("reservation_sur_disponible") == "true",
        "sur_exemplaire": reglages.get("reservation_exemplaire_active", "1") != "0",
        "choix_retrait": reglages.get("reservation_choix_retrait", "1") != "0",
    }


@router.post("/mon-compte/reserver", summary="Réserver un document", description="Crée une réservation depuis le portail, sur le titre ou sur un exemplaire précis, avec le choix de la bibliothèque de retrait. Vérifie la réservabilité, la disponibilité et les doublons.")
def reserver(body: ReservationIn, patron=Depends(get_current_patron), conn=Depends(get_db)):
    usager_id = int(patron["sub"])
    cur = conn.cursor(dictionary=True)

    # Carte bloquée : le lecteur rend ses documents, il ne réserve plus.
    from services import guichet_lecteur as guichet
    motif_carte = guichet.motif_blocage(cur, usager_id)
    if motif_carte:
        cur.close()
        raise HTTPException(400, motif_carte + ". Adressez-vous à la bibliothèque.")
    from routers.reservations_router import _check_suspension, _quota_ok
    curseur = conn.cursor()
    suspendu, quota_libre = _check_suspension(curseur, usager_id), _quota_ok(curseur, usager_id)
    curseur.close()
    if suspendu:
        cur.close()
        raise HTTPException(400, "Votre compte est suspendu : adressez-vous à la bibliothèque.")
    if not quota_libre:
        cur.close()
        raise HTTPException(400, "Vous avez atteint le nombre de réservations permis par votre abonnement.")

    cur.execute("SELECT cle, valeur FROM parametres_globaux WHERE cle IN "
                "('reservation_sur_disponible','reservation_exemplaire_active','reservation_choix_retrait')")
    params = {r["cle"]: r["valeur"] for r in cur.fetchall()}
    resa_sur_dispo = params.get("reservation_sur_disponible") == "true"

    # Un exemplaire précis doit appartenir à ce document et pouvoir se réserver.
    if body.exemplaire_id:
        if params.get("reservation_exemplaire_active", "1") == "0":
            cur.close()
            raise HTTPException(403, "La réservation d'un exemplaire précis n'est pas ouverte.")
        cur.execute("SELECT id, statut, pret_possible FROM exemplaires "
                    f"WHERE id=%s AND notice_id=%s AND reservable=1 AND statut NOT IN {statuts_exemplaire.SQL_NON_RESERVABLES}",
                    (body.exemplaire_id, body.notice_id))
        vise = cur.fetchone()
        if not vise:
            cur.close()
            raise HTTPException(400, "Cet exemplaire n'est pas réservable.")
        if not resa_sur_dispo and vise["statut"] == "disponible" and vise["pret_possible"]:
            cur.close()
            raise HTTPException(400, "Cet exemplaire est disponible en rayon, la réservation n'est pas nécessaire.")
    else:
        cur.execute("SELECT id FROM exemplaires WHERE notice_id=%s AND reservable=1 "
                    f"AND statut NOT IN {statuts_exemplaire.SQL_NON_RESERVABLES} LIMIT 1", (body.notice_id,))
        if not cur.fetchone():
            # Un titre encore en commande se réserve si l'établissement l'a choisi.
            from services import acquisitions_suite
            cur_a = conn.cursor()
            anticipee = acquisitions_suite.permet_reservation_anticipee(cur_a, body.notice_id)
            cur_a.close()
            if not anticipee:
                cur.close()
                raise HTTPException(400, "Ce document n'est pas réservable.")
        if not resa_sur_dispo:
            cur.execute("SELECT id FROM exemplaires WHERE notice_id=%s AND statut='disponible' "
                        "AND pret_possible=1 AND reservable=1 LIMIT 1", (body.notice_id,))
            if cur.fetchone():
                cur.close()
                raise HTTPException(400, "Ce document est disponible en rayon, la réservation n'est pas nécessaire.")

    cur.execute("SELECT id FROM reservations WHERE usager_id=%s AND notice_id=%s "
                "AND statut IN ('en_attente','disponible','en_transit','suspendue')",
                (usager_id, body.notice_id))
    if cur.fetchone():
        cur.close()
        raise HTTPException(400, "Vous avez déjà une réservation en cours pour ce document.")

    autorises = [s["id"] for s in _sites_de_retrait(conn, body.notice_id)]
    if not autorises:
        # Sans exemplaire encore, la bibliothèque qui a commandé le titre le remettra.
        cur.execute("SELECT DISTINCT c.site_id FROM acq_lignes_commande l JOIN acq_commandes c ON c.id=l.commande_id "
                    "JOIN acq_notices an ON an.id=l.acq_notice_id WHERE an.notice_id=%s AND l.statut='en_attente' "
                    "AND c.site_id IS NOT NULL", (body.notice_id,))
        autorises = [l["site_id"] for l in cur.fetchall()]
    if not autorises:
        cur.close()
        raise HTTPException(400, "Aucune bibliothèque ne peut remettre ce document.")
    choix_ouvert = params.get("reservation_choix_retrait", "1") != "0"
    if body.site_id and choix_ouvert:
        if body.site_id not in autorises:
            cur.close()
            raise HTTPException(400, "Cette bibliothèque ne peut pas remettre ce document.")
        site_id = body.site_id
    else:
        cur.execute("SELECT site_id FROM usagers WHERE id=%s", (usager_id,))
        rattachement = (cur.fetchone() or {}).get("site_id")
        site_id = rattachement if rattachement in autorises else autorises[0]

    cur.execute(
        "INSERT INTO reservations (usager_id, notice_id, site_id, statut, date_resa, exemplaire_demande_id) "
        "VALUES (%s, %s, %s, 'en_attente', NOW(), %s)",
        (usager_id, body.notice_id, site_id, body.exemplaire_id)
    )
    conn.commit()
    cur.close()
    return {"detail": "Réservation enregistrée.", "site_id": site_id, "exemplaire_id": body.exemplaire_id}


# ── Changement de PIN (espace lecteur) ────────────────────────────────────────

class ChangePinIn(BaseModel):
    ancien_pin: str
    nouveau_pin: str

@router.post("/mon-compte/changer-pin")
def changer_pin(body: ChangePinIn, patron=Depends(get_current_patron), conn=Depends(get_db)):
    usager_id = int(patron["sub"])
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT sip2_pin FROM usagers WHERE id=%s", (usager_id,))
    u = cur.fetchone()
    if not u:
        cur.close()
        raise HTTPException(404, "Usager introuvable")
    if not u["sip2_pin"] or not bcrypt.checkpw(body.ancien_pin.encode(), u["sip2_pin"].encode()):
        cur.close()
        raise HTTPException(400, "Ancien mot de passe incorrect")
    if len(body.nouveau_pin) < 8:
        cur.close()
        raise HTTPException(400, "Le nouveau mot de passe doit comporter au moins 8 caractères")
    pin_hash = bcrypt.hashpw(body.nouveau_pin.encode(), bcrypt.gensalt()).decode()
    cur.execute("UPDATE usagers SET sip2_pin=%s WHERE id=%s", (pin_hash, usager_id))
    conn.commit()
    cur.close()
    return {"detail": "Mot de passe mis à jour."}


# ── OpenAgenda ────────────────────────────────────────────────────────────────

_agenda_uid_cache: dict = {}

def _get_agenda_uid(slug: str, key: str) -> int | None:
    if slug in _agenda_uid_cache:
        return _agenda_uid_cache[slug]
    url = f"https://api.openagenda.com/v2/agendas?slug={urllib.parse.quote(slug)}&key={key}&size=1"
    try:
        with urllib.request.urlopen(url, timeout=8) as r:
            data = _json.loads(r.read())
        agendas = data.get("agendas", [])
        if agendas:
            _agenda_uid_cache[slug] = agendas[0]["uid"]
            return agendas[0]["uid"]
    except Exception as e:
        print(f"[OpenAgenda] uid lookup error: {e}")
    return None


@router.get("/agenda")
def get_agenda(
    page: int = 1,
    size: int = 12,
    date_gte: Optional[str] = None,
    date_lte: Optional[str] = None,
    date_jour: Optional[str] = Query(None, description="Une journée précise, AAAA-MM-JJ"),
    categorie: Optional[str] = None,
    public_cible: Optional[str] = None,
    site_id: Optional[int] = None,
    lieu: Optional[str] = None,
    duree_max: Optional[int] = Query(None, description="Durée maximale en minutes"),
    conn=Depends(get_db),
):
    # Source primaire : événements publiés du module Action culturelle intégré.
    # OpenAgenda n'est utilisé qu'en repli, si aucun événement local n'est publié.
    from services.agenda import evenement_public
    page, size = max(1, page), max(1, min(size, 60))
    cur = conn.cursor(dictionary=True)
    where = ["e.statut='publie'", "e.publier_site=1"]
    vals = []
    if date_jour:
        where.append("DATE(e.date_debut) <= %s AND DATE(COALESCE(e.date_fin, e.date_debut)) >= %s")
        vals += [date_jour, date_jour]
    else:
        if date_gte:
            where.append("COALESCE(e.date_fin, e.date_debut) >= %s"); vals.append(date_gte)
        else:
            where.append("COALESCE(e.date_fin, e.date_debut) >= CURDATE()")
        if date_lte:
            where.append("DATE(e.date_debut) <= %s"); vals.append(date_lte)
    if categorie:
        where.append("e.categorie = %s"); vals.append(categorie)
    if public_cible:
        where.append("e.public_cible = %s"); vals.append(public_cible)
    if site_id:
        where.append("e.site_id = %s"); vals.append(site_id)
    if lieu:
        where.append("e.lieu = %s"); vals.append(lieu)
    if duree_max:
        where.append("e.date_fin IS NOT NULL AND TIMESTAMPDIFF(MINUTE, e.date_debut, e.date_fin) <= %s")
        vals.append(duree_max)
    wsql = " AND ".join(where)
    cur.execute(f"SELECT COUNT(*) AS c FROM ac_evenements e WHERE {wsql}", vals)
    total_local = cur.fetchone()["c"]
    filtre_pose = any([categorie, public_cible, site_id, lieu, duree_max, date_jour])
    cur.execute("SELECT COUNT(*) AS c FROM ac_evenements WHERE statut='publie' AND publier_site=1")
    a_des_evenements = cur.fetchone()["c"] > 0
    if total_local or filtre_pose or a_des_evenements:
        cur.execute(
            f"""SELECT e.*, COALESCE(s.nom,'') AS site_nom,
                       (SELECT COALESCE(SUM(i.nb_places),0) FROM ac_inscriptions i
                        WHERE i.evenement_id=e.id AND i.statut='inscrit') AS nb_inscrits
                FROM ac_evenements e LEFT JOIN sites s ON s.id=e.site_id WHERE {wsql}
                ORDER BY e.date_debut LIMIT %s OFFSET %s""", vals + [size, (page - 1) * size])
        rows = cur.fetchall(); cur.close()
        return {"events": [evenement_public(conn, r) for r in rows], "total": total_local, "configured": True}

    # Repli : OpenAgenda (si configuré)
    cur.execute(
        "SELECT cle, valeur FROM parametres_globaux WHERE cle IN ('openagenda_slug','openagenda_key')"
    )
    params = {r["cle"]: r["valeur"] for r in cur.fetchall()}
    cur.close()

    slug = params.get("openagenda_slug", "")
    key  = params.get("openagenda_key", "")

    if not slug or not key:
        return {"events": [], "total": 0, "configured": False}

    uid = _get_agenda_uid(slug, key)
    if not uid:
        raise HTTPException(502, "Agenda introuvable — vérifiez le slug dans les paramètres.")

    offset = (page - 1) * size
    url = (
        f"https://api.openagenda.com/v2/agendas/{uid}/events"
        f"?key={key}&size={size}&offset={offset}&sort=timings.asc"
    )
    if date_gte:
        url += f"&timings[gte]={urllib.parse.quote(date_gte)}"
    if date_lte:
        url += f"&timings[lte]={urllib.parse.quote(date_lte)}"
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            data = _json.loads(r.read())
    except Exception as e:
        raise HTTPException(502, f"Erreur OpenAgenda : {e}")

    def _fmt_event(ev):
        timings = ev.get("timings", [])
        begin = timings[0]["begin"][:10] if timings else None
        end   = timings[-1]["end"][:10]  if timings else None
        return {
            "uid":         ev.get("uid"),
            "slug":        ev.get("slug"),
            "titre":       (ev.get("title") or {}).get("fr") or (ev.get("title") or {}).get("en", ""),
            "description": (ev.get("description") or {}).get("fr", ""),
            "date_debut":  begin,
            "date_fin":    end,
            "date_affichage": (ev.get("dateRange") or {}).get("fr", ""),
            "lieu":        (ev.get("location") or {}).get("name", ""),
            "image":       (lambda img: (img["base"] + img["filename"]) if img and img.get("filename") else None)(ev.get("image")),
            "url":         f"https://openagenda.com/{slug}/events/{ev.get('slug','')}",
        }

    return {
        "events":     [_fmt_event(e) for e in data.get("events", [])],
        "total":      data.get("total", 0),
        "configured": True,
    }


# ── Paniers publics (carrousels) ──────────────────────────────────────────────

@router.get("/paniers")
def list_public_paniers(conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute("""
        SELECT p.id, p.titre_public, COUNT(pi.id) AS nb_items
        FROM paniers p
        LEFT JOIN panier_items pi ON pi.panier_id = p.id
        WHERE p.public_site = 1 AND p.type_entite = 'notice'
        GROUP BY p.id ORDER BY p.id
    """)
    rows = cur.fetchall()
    cur.close()
    return rows

@router.get("/paniers/{pid}/notices")
def get_panier_notices(pid: int, conn=Depends(get_db)):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id FROM paniers WHERE id=%s AND public_site=1 AND type_entite='notice'", (pid,))
    if not cur.fetchone():
        from fastapi import HTTPException as _HTTPException
        raise _HTTPException(404, "Panier non trouvé")
    cur.execute("""
        SELECT n.id,
               MAX(CASE WHEN z.code='200' AND sz.code='a' THEN sz.valeur END) AS titre,
               MAX(CASE WHEN z.code='200' AND sz.code='f' THEN sz.valeur END) AS auteur,
               MAX(CASE WHEN z.code='210' AND sz.code='d' THEN sz.valeur END) AS annee
        FROM panier_items pi
        JOIN notices n ON n.id = pi.item_id
        JOIN zones z ON z.notice_id = n.id
        JOIN sous_zones sz ON sz.zone_id = z.id
        WHERE pi.panier_id = %s
        GROUP BY n.id
        ORDER BY n.id DESC
    """, (pid,))
    rows = cur.fetchall()
    cur.close()
    return rows
