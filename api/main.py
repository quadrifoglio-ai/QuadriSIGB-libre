# Durcissement XXE : neutralise les entités externes et les DTD dans tout le parsing
# XML de la bibliothèque standard (SRU, OAI-PMH, BnF, ONIX/PNB, RSS, MARCXML, EAD…).
# À exécuter avant l'import des routeurs qui parsent du XML.
import defusedxml
defusedxml.defuse_stdlib()

from fastapi import FastAPI, Request
from mysql.connector.errors import PoolError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.openapi.utils import get_openapi
import os
from dotenv import load_dotenv
from routers import notices, grilles, exemplaires, search, import_router, convert_router
from routers.users_router import router as auth_router, admin_router as users_admin_router
from routers.audit_router import router as audit_securite_router
from routers.habilitations_router import router as habilitations_router
from routers.annuaire_router import router as annuaire_router
from routers.lrm_router import router as lrm_router
from routers.siem_router import router as siem_router
from routers.circulation import router as circulation_router, admin_circulation_router
from routers.dashboard import router as dashboard_router
from routers.sites import router as sites_router, params_router
from routers.site_public_router import router as site_public_admin_router
from routers.periodiques import router as periodiques_router
from routers.amendes import router as amendes_router
from routers.autorites import router as autorites_router
from routers.cas_router import router as cas_router
from routers.rameau_router import router as rameau_router
from routers.z3950 import router as catalog_router, admin_router as catalog_admin_router, public_router as catalog_public_router
from routers.oai_sources_router import router as oai_sources_router
from routers.cover_router import router as cover_router
from routers.paniers_router import router as paniers_router
from routers.refs_router import router as refs_router
from routers.localisations_router import router as localisations_router
from routers.migration_router import router as migration_router
from routers.reprise_router import router as reprise_router
from routers.opac import router as opac_router
from routers.notifications_router import router as notifications_router
from routers.recolement_router import router as recolement_router
from routers.reservations_router import router as reservations_router
from routers.peb_router import router as peb_router
from routers.transit_router import router as transit_router, navette_router
from routers.notice_medias_router import router as notice_medias_router, sources_router as medias_sources_router, public_router as medias_public_router
from routers.regles_circulation_router import router as regles_circulation_router
from routers.reseau_router import router as reseau_router
from routers.etiquettes_router import router as etiquettes_router
from routers.relations_router import router as relations_router
from routers.api_keys_router import router as api_keys_router
from routers.exemplaire_templates_router import router as exemplaire_templates_router
from routers.materiel_router import router as materiel_router
from routers.oidc_router import router as oidc_router
from routers.saml_router import router as saml_router
from routers.rapport_sll_router import router as rapport_sll_router
from routers.stats_router import router as stats_router
from routers.rapport_mensuel_router import router as rapport_mensuel_router
from routers.acquisitions_router import router as acquisitions_router
from routers.lecteurs_outils_router import router as lecteurs_outils_router
from routers.mailing_router import router as mailing_router, public_router as mailing_public_router
from routers.acquisitions_suivi_router import router as acquisitions_suivi_router
from routers.catalogue_outils_router import router as catalogue_outils_router
from routers.support_router import router as support_router
from routers.action_culturelle_router import router as action_culturelle_router
from routers.poldoc_router import router as poldoc_router
from routers.analyse_router import router as analyse_router
from routers.iiif_router import router as iiif_router
from routers.types_doc_router import router as types_doc_router
from routers.zones_locales_router import router as zones_locales_router
from routers.planning_bridge_router import router as planning_bridge_router
from routers.pnb_router import router as pnb_router, public_router as pnb_public_router
from routers.rules_router import router as rules_router
from routers.webhooks_router import router as webhooks_router
from routers.webkiosk_router import router as webkiosk_router
from routers.matomo_router import router as matomo_router
from routers.notice_images_router import router as notice_images_router
from routers.ocr_router import router as ocr_router
from routers.ead_router import router as ead_router
from routers.clip_router import router as clip_router
from routers.expositions_router import admin_router as expositions_admin_router, public_router as expositions_public_router
from routers.contributions_router import admin_router as contributions_admin_router, public_router as contributions_public_router
from routers.diagnostic_router import router as diagnostic_router
from routers.offline_sync_router import router as offline_sync_router
from routers.menu_router import router as menu_router
from routers.modules_router import router as modules_router
from routers.ressources_electroniques_router import router as ressources_electroniques_router, \
    public_router as ressources_electroniques_public_router
from routers.index_central_router import router as index_central_router, \
    public_router as index_central_public_router
from routers.esr_router import router as esr_router
from routers.assistant_router import router as assistant_router, \
    public_router as assistant_public_router
from routers.export_router import router as export_router
from routers.exports_programmes_router import router as exports_programmes_router
from routers.sru_router import router as sru_router
from routers.oai_router import router as oai_router
from routers.regroupement_router import router as regroupement_router
from routers.historique_router import router as historique_router
from routers.ncip_router import router as ncip_router
from routers.enrichment_router import router as enrichment_router
from routers.preinscription_router import public_router as preinscription_public_router, admin_router as preinscription_admin_router
from routers.reinscription_router import public_router as reinscription_public_router, admin_router as reinscription_admin_router
from routers.reco_router import admin_router as reco_admin_router
from routers.cc_router import router as cc_router
from routers.integrity_router import router as integrity_router
from routers.seo_router import router as seo_router
from routers.synonymes_router import router as synonymes_router
from routers.rss_externe_router import admin_router as rss_externe_admin_router, public_router as rss_externe_public_router
from routers.dam_liens_router import router as dam_liens_router
from routers.dam_droits_router import admin_router as dam_droits_admin_router, public_router as dam_droits_public_router
from routers.thesaurus_router import router as thesaurus_router
from routers.public_features_router import router as public_features_router
from routers.portefeuille_router import router as portefeuille_router
from routers.kiosk_router import router as kiosk_router, portail_router as kiosk_portail_router
from routers.image_contrats_router import router as image_contrats_router
from routers.desherbage_router import router as desherbage_router
from routers.recherches_router import router as recherches_router
from routers.historique_recherches_router import router as historique_recherches_router
from routers.fonds_router import router as fonds_router
from routers.pilotage_fonds_router import router as pilotage_fonds_router
from routers.rapports_router import router as rapports_router
from routers.frequentation_router import router as frequentation_router
from routers.preprod_router import router as preprod_router
from routers.veille_router import admin_router as veille_admin_router, public_router as veille_public_router
from routers.adresses_router import router as adresses_router
from contextlib import asynccontextmanager
import scheduler as sched
from routers.usagers_router import router as usagers_router, abos_router
import init_db
from services.versions import VERSION_PRODUIT

load_dotenv()
init_db.wait_and_init()

@asynccontextmanager
async def lifespan(app):
    sched.start()
    try:
        import semantic_search
        if semantic_search.is_available():
            semantic_search.load_index()
    except Exception:
        pass
    try:
        from services import clip_search
        if clip_search.is_available():
            clip_search.load_index()
    except Exception:
        pass
    try:
        import search_sync
        search_sync.regler_pagination()
    except Exception:
        pass
    try:
        from services.actualites_search import configure_index
        configure_index()
    except Exception:
        pass
    yield
    sched.shutdown()

_DESCRIPTION = """
## QuadriSIGB — API REST

API complète du Système Intégré de Gestion de Bibliothèque **QuadriSIGB**.

### Authentification

Deux méthodes sont supportées :

**1. Bearer token (sessions interactives)**
```
POST /api/auth/login  →  { access_token, token_type }
Authorization: Bearer <token>
```

**2. Clé API (intégrations tierces, scripts, portails)**
```
X-API-Key: qsigb_xxxxxxxxxxxxxxxxxxxx
```
Les clés API sont générées depuis *Administration → Clés API* (admin général uniquement).

### Interopérabilité

Cette API peut être utilisée par tout système tiers autorisé :
portail usager, application mobile, script d'import/export,
connecteur RH, système de self-checkout…

### Modules
| Tag | Description |
|-----|-------------|
| `auth` | Authentification et profil |
| `notices` | Catalogue (notices bibliographiques) |
| `exemplaires` | Exemplaires et localisation |
| `circulation` | Prêts, retours, prolongations, réservations |
| `usagers` | Comptes usagers et abonnements |
| `opac` | Endpoints publics (sans authentification) |
| `api-keys` | Gestion des clés d'interopérabilité |
"""


_TAGS = [
    # ── Catalogue ──
    {"name": "notices", "description": "Notices bibliographiques — CRUD, recherche, import/export UNIMARC"},
    {"name": "exemplaires", "description": "Exemplaires physiques — création, modification, localisation, statut"},
    {"name": "search", "description": "Recherche full-text (Meilisearch) avec facettes et filtres avancés"},
    {"name": "autorites", "description": "Autorités (auteurs, sujets, éditeurs) — CRUD et fusion"},
    {"name": "grilles", "description": "Grilles de saisie UNIMARC — configuration des zones et sous-zones"},
    {"name": "paniers", "description": "Paniers de notices/exemplaires/usagers — sélection et actions en lot"},
    {"name": "thesaurus", "description": "Thesaurus hiérarchique — termes, relations, indexation"},
    {"name": "import", "description": "Import de notices — UNIMARC, MARC21, MarcXML, Dublin Core"},
    {"name": "convert", "description": "Conversion entre formats bibliographiques"},
    {"name": "relations", "description": "Relations entre notices (suite, traduction, adaptation…)"},
    {"name": "etiquettes", "description": "Génération de planches d'étiquettes (code-barres, cotes) en PDF"},
    {"name": "cover", "description": "Couvertures de documents (recherche automatique par ISBN)"},
    {"name": "recolement", "description": "Récolement — inventaire physique des exemplaires"},
    {"name": "export", "description": "Export de données — notices, exemplaires, usagers en CSV/UNIMARC"},
    {"name": "types_doc", "description": "Types de documents personnalisés"},
    {"name": "refs", "description": "Référentiels — localisations, sections, éditeurs, collections"},
    {"name": "notice-images", "description": "Images numérisées rattachées aux notices"},
    {"name": "image-contrats", "description": "Contrats et licences sur les images numérisées"},
    {"name": "exemplaire-templates", "description": "Modèles d'exemplaires (pré-remplissage formulaire)"},
    # ── Circulation ──
    {"name": "circulation", "description": "Prêt, retour, prolongation — opérations de circulation"},
    {"name": "reservations", "description": "Réservations — file d'attente, transit, tickets, vue à chercher en rayon"},
    {"name": "transits", "description": "Transits inter-sites — expédition et réception"},
    {"name": "regles-circulation", "description": "Règles de circulation — matrice type_doc × type_usager × site"},
    {"name": "admin-circulation", "description": "Administration circulation — jours fériés, paramètres"},
    {"name": "amendes", "description": "Amendes de retard et suspensions"},
    {"name": "portefeuille", "description": "Porte-monnaie usager — solde, mouvements, encaissements"},
    # ── Usagers ──
    {"name": "usagers", "description": "Comptes usagers — CRUD, recherche, familles, historique"},
    {"name": "admin-abonnements", "description": "Types d'abonnement — quotas, durées, tarifs"},
    # ── Périodiques ──
    {"name": "periodiques", "description": "Abonnements périodiques, bulletinage, état de collection"},
    # ── Acquisitions ──
    {"name": "acquisitions", "description": "Commandes, fournisseurs, réception, factures, suggestions d'achat"},
    {"name": "politique-documentaire", "description": "Politique documentaire — objectifs par section/type"},
    # ── Site public (OPAC) ──
    {"name": "public", "description": "Endpoints publics — catalogue, Mon compte, réservation, contact (sans auth staff)"},
    {"name": "public-features", "description": "Fonctionnalités publiques — listes, avis, alertes DSI, RSS"},
    {"name": "modules", "description": "Modules optionnels — état et activation (éteints par défaut)"},
    {"name": "ressources-electroniques", "description": "Bouquets, titres KBART, champs locaux, imports — module optionnel"},
    {"name": "sru", "description": "Serveur SRU (Search/Retrieve via URL) — interopérabilité Z39.50/SRU"},
    {"name": "oai-pmh", "description": "Serveur OAI-PMH — moissonnage de métadonnées"},
    {"name": "regroupement", "description": "Regroupement des éditions sous une œuvre — règles et réindexation"},
    {"name": "iiif", "description": "Serveur IIIF Image API — consultation des images numérisées"},
    # ── Administration ──
    {"name": "auth", "description": "Authentification — login, token JWT"},
    {"name": "auth-oidc", "description": "Authentification SSO via OpenID Connect"},
    {"name": "admin-users", "description": "Gestion des utilisateurs professionnels et permissions"},
    {"name": "api-keys", "description": "Clés API pour intégrations tierces"},
    {"name": "sites", "description": "Sites (bibliothèques) du réseau — CRUD et configuration"},
    {"name": "parametres", "description": "Paramètres généraux du réseau (clé/valeur)"},
    {"name": "admin-site-public", "description": "Configuration du site public — pages, menus, carrousels"},
    {"name": "menu", "description": "Configuration du menu latéral (visibilité, items personnalisés)"},
    {"name": "notifications", "description": "Modèles de notifications — email, SMS, papier"},
    # ── Modules complémentaires ──
    {"name": "materiel", "description": "Gestion du matériel — inventaire, réservations, prêt d'équipements"},
    {"name": "action-culturelle", "description": "Événements, inscriptions, présence, statistiques"},
    {"name": "support", "description": "Tickets de support et modération des avis usagers"},
    {"name": "kiosk", "description": "Postes Internet (EPN) — sessions, quotas, réservations"},
    {"name": "webkiosk", "description": "WebKiosk — interface borne de consultation"},
    {"name": "planning-bridge", "description": "Bridge Bibsolver — planification RH"},
    # ── Évaluation ──
    {"name": "dashboard", "description": "Tableau de bord — KPIs temps réel"},
    {"name": "stats", "description": "Statistiques à la demande — requêtes paramétrables"},
    {"name": "rapport-mensuel", "description": "Rapport mensuel automatique avec comparaison N-1"},
    {"name": "rapport-sll", "description": "Rapport annuel SLL (Service du Livre et de la Lecture)"},
    {"name": "analyse", "description": "Analyse croisée — tableaux croisés dynamiques sur toutes les données"},
    {"name": "matomo", "description": "Intégration Matomo — fréquentation du site public"},
    # ── Technique ──
    {"name": "catalog", "description": "Recherche Z39.50 — dérivation de notices depuis des réservoirs externes"},
    {"name": "admin-catalog", "description": "Configuration des cibles Z39.50"},
    {"name": "admin-diagnostic", "description": "Diagnostic système — état des services, versions"},
    {"name": "offline", "description": "Synchronisation hors-ligne — données pour le mode prêt secouru / bibliobus"},
    {"name": "desherbage", "description": "Désherbage intelligent — scores, calcul, profil de pondération"},
    {"name": "health", "description": "Vérification de disponibilité"},
]

app = FastAPI(
    openapi_tags=_TAGS,
    title="QuadriSIGB API",
    version=VERSION_PRODUIT,
    description=_DESCRIPTION,
    contact={"name": "Quadrifoglio", "url": "https://quadrifoglio.ai"},
    license_info={"name": "Propriétaire — usage client uniquement"},
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)

# Origines autorisées à appeler l'API depuis un navigateur. L'établissement
# déclare les siennes dans QSIGB_ORIGINES, séparées par des virgules : le domaine
# du service et, s'il y a lieu, celui du portail qui embarque une barre de
# recherche. Sans déclaration, on reste ouvert, parce qu'une installation neuve
# et les instances de démonstration servent des domaines qu'on ne connaît pas
# d'avance ; un déploiement chez un client renseigne toujours la variable.
ORIGINES = [o.strip() for o in os.getenv("QSIGB_ORIGINES", "").split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ORIGINES or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Middleware : bloquer les mutations pour le rôle demo
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse
from fastapi import HTTPException as _RefusJeton
from auth import decode_token as _decode_agent

class DemoReadOnlyMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            # Vérifier si c'est un user demo
            auth_header = request.headers.get("authorization", "")
            if auth_header.startswith("Bearer "):
                token = auth_header[7:]
                try:
                    payload = _decode_agent(token)
                    if payload.get("role") == "demo":
                        # Autoriser le login, et les jetons de passage, qui n'écrivent rien
                        if request.url.path in ("/api/auth/login", "/api/action-culturelle/pont-gac", "/api/planning/pont"):
                            return await call_next(request)
                        return JSONResponse(
                            {"detail": "Compte de démonstration : modifications non autorisées"},
                            status_code=403,
                        )
                except _RefusJeton:
                    pass
        return await call_next(request)

app.add_middleware(DemoReadOnlyMiddleware)

from garde_ecriture import GardeEcritureMiddleware
from garde_perimetre import GardePerimetreMiddleware
app.add_middleware(GardePerimetreMiddleware)
app.add_middleware(GardeEcritureMiddleware)


# Middleware : en-têtes de sécurité HTTP (durcissement — anti-clickjacking, sniffing, etc.)
class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        response.headers.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
        # Politique de sécurité de contenu : elle nomme les sources dont le
        # navigateur accepte de charger un script, une feuille de style ou une
        # image. Les interfaces ne chargent rien d'un domaine tiers, d'où la
        # règle par défaut sur le seul domaine du service ; l'établissement qui
        # embarque une mesure d'audience ou une visionneuse ajoute ses domaines
        # dans QSIGB_CSP_SOURCES, séparés par des espaces.
        sources = os.getenv("QSIGB_CSP_SOURCES", "").strip()
        # Les deux pages de documentation de l'API chargent leur visionneuse
        # depuis un dépôt public : sans cette exception, la DSI ouvrirait une
        # page blanche là où le mémoire lui promet d'essayer chaque appel.
        if request.url.path in ("/api/docs", "/api/redoc"):
            sources = (sources + " https://cdn.jsdelivr.net").strip()
        appoint = f" {sources}" if sources else ""
        response.headers.setdefault("Content-Security-Policy", (
            "default-src 'self'; "
            f"script-src 'self' 'unsafe-inline'{appoint}; "
            f"style-src 'self' 'unsafe-inline'{appoint}; "
            f"img-src 'self' data: blob:{appoint}; "
            f"connect-src 'self'{appoint}; "
            "font-src 'self' data:; "
            "object-src 'none'; "
            "base-uri 'self'; "
            "form-action 'self'; "
            "frame-ancestors 'self'"
        ))
        return response

app.add_middleware(SecurityHeadersMiddleware)


@app.exception_handler(PoolError)
def _bassin_plein(request: Request, exc: PoolError):
    """Bassin de connexions plein après le délai d'attente.

    Le client reçoit un 503 avec l'en-tête Retry-After : sa requête n'a pas
    échoué par une panne, le serveur lui demande de revenir. Un 500 ferait
    conclure à une erreur d'application.
    """
    return JSONResponse(
        status_code=503,
        headers={"Retry-After": "2"},
        content={"detail": "Service momentanément saturé, réessayer dans quelques secondes."},
    )


os.makedirs("/app/uploads", exist_ok=True)
from services.uploads_surs import FichiersDeposes
app.mount("/uploads", FichiersDeposes(directory="/app/uploads"), name="uploads")

app.include_router(auth_router)
app.include_router(users_admin_router)
app.include_router(habilitations_router)
app.include_router(annuaire_router)
app.include_router(lrm_router)
app.include_router(audit_securite_router)
app.include_router(siem_router)
# integrity AVANT notices : /api/notices/integrity ne doit pas être capté par /{notice_id:int}
app.include_router(integrity_router)
app.include_router(notice_medias_router)
app.include_router(notices.router)
app.include_router(grilles.router)
app.include_router(exemplaires.router)
app.include_router(search.router)
app.include_router(adresses_router)
app.include_router(import_router.router)
app.include_router(convert_router.router)
app.include_router(usagers_router)
app.include_router(abos_router)
app.include_router(circulation_router)
app.include_router(admin_circulation_router)
app.include_router(dashboard_router)
app.include_router(sites_router)
app.include_router(params_router)
app.include_router(periodiques_router)
app.include_router(amendes_router)
app.include_router(rameau_router)
app.include_router(autorites_router)
app.include_router(cas_router)
app.include_router(catalog_router)
app.include_router(catalog_admin_router)
app.include_router(catalog_public_router)
app.include_router(oai_sources_router)
app.include_router(site_public_admin_router)
app.include_router(cover_router)
app.include_router(paniers_router)
app.include_router(refs_router)
app.include_router(localisations_router)
app.include_router(migration_router)
app.include_router(reprise_router)
# Déclarés avant le routeur public général : leurs adresses fixes priment sur les routes paramétrées.
from routers.portail_contenus_router import admin_router as portail_admin_router, documents_router as portail_documents_router, public_router as portail_public_router
app.include_router(portail_admin_router)
app.include_router(portail_documents_router)
app.include_router(portail_public_router)
from routers.portail_lecteur_router import router as portail_lecteur_router, admin_router as portail_lecteur_admin_router
from routers.connecteurs_numeriques_router import admin_router as connecteurs_admin_router, public_router as connecteurs_public_router
app.include_router(portail_lecteur_router)
app.include_router(portail_lecteur_admin_router)
app.include_router(connecteurs_admin_router)
app.include_router(connecteurs_public_router)
app.include_router(opac_router)
from routers.portail_reseau_router import public_router as portail_reseau_public_router, admin_router as portail_reseau_admin_router
from routers.portail_notice_router import public_router as portail_notice_public_router, admin_router as portail_notice_admin_router
from routers.portail_allege_router import router as portail_allege_router
app.include_router(portail_reseau_public_router)
app.include_router(portail_reseau_admin_router)
app.include_router(portail_notice_public_router)
app.include_router(portail_notice_admin_router)
app.include_router(portail_allege_router)
app.include_router(notifications_router)
app.include_router(recolement_router)
app.include_router(reservations_router)
app.include_router(peb_router)
app.include_router(transit_router)
app.include_router(navette_router)
app.include_router(medias_sources_router)
app.include_router(medias_public_router)
app.include_router(regles_circulation_router)
app.include_router(reseau_router)
app.include_router(etiquettes_router)
app.include_router(relations_router)
app.include_router(api_keys_router)
app.include_router(exemplaire_templates_router)
app.include_router(webkiosk_router)
app.include_router(materiel_router)
app.include_router(oidc_router)
app.include_router(saml_router)
app.include_router(rapport_sll_router)
app.include_router(stats_router)
app.include_router(rapport_mensuel_router)
app.include_router(acquisitions_router)
app.include_router(lecteurs_outils_router)
app.include_router(mailing_router)
app.include_router(mailing_public_router)
app.include_router(acquisitions_suivi_router)
from routers.documents_gestion_router import router as documents_gestion_router
app.include_router(documents_gestion_router)
app.include_router(catalogue_outils_router)
app.include_router(support_router)
from routers.exploitation_router import router as exploitation_router
app.include_router(exploitation_router)
app.include_router(action_culturelle_router)
from routers.portail_agenda_router import public_router as portail_agenda_public_router, admin_router as portail_agenda_admin_router
app.include_router(portail_agenda_public_router)
app.include_router(portail_agenda_admin_router)
app.include_router(rules_router)
app.include_router(webhooks_router)
app.include_router(poldoc_router)
app.include_router(planning_bridge_router)
app.include_router(pnb_router)
app.include_router(pnb_public_router)
app.include_router(analyse_router)
app.include_router(iiif_router)
app.include_router(types_doc_router)
app.include_router(zones_locales_router)
app.include_router(matomo_router)
app.include_router(notice_images_router)
app.include_router(ocr_router)
app.include_router(ead_router)
app.include_router(clip_router)
app.include_router(expositions_admin_router)
app.include_router(expositions_public_router)
app.include_router(contributions_admin_router)
app.include_router(contributions_public_router)
app.include_router(diagnostic_router)
app.include_router(offline_sync_router)
app.include_router(menu_router)
app.include_router(modules_router)
app.include_router(ressources_electroniques_router)
app.include_router(index_central_router)
app.include_router(index_central_public_router)
app.include_router(esr_router)
app.include_router(assistant_router)
app.include_router(assistant_public_router)
app.include_router(ressources_electroniques_public_router)
app.include_router(export_router)
app.include_router(exports_programmes_router)
app.include_router(sru_router)
app.include_router(oai_router)
app.include_router(regroupement_router)
app.include_router(historique_router)
app.include_router(ncip_router)
app.include_router(enrichment_router)
app.include_router(preinscription_public_router)
app.include_router(preinscription_admin_router)
app.include_router(reinscription_public_router)
app.include_router(reinscription_admin_router)
app.include_router(reco_admin_router)
app.include_router(cc_router)
app.include_router(seo_router)
app.include_router(synonymes_router)
app.include_router(thesaurus_router)
app.include_router(public_features_router)
app.include_router(rss_externe_admin_router)
app.include_router(rss_externe_public_router)
app.include_router(dam_liens_router)
app.include_router(dam_droits_admin_router)
app.include_router(dam_droits_public_router)
app.include_router(portefeuille_router)
app.include_router(kiosk_router)
app.include_router(kiosk_portail_router)
app.include_router(image_contrats_router)
app.include_router(desherbage_router)
app.include_router(recherches_router)
app.include_router(historique_recherches_router)
app.include_router(fonds_router)
app.include_router(pilotage_fonds_router)
app.include_router(rapports_router)
app.include_router(frequentation_router)
app.include_router(preprod_router)
app.include_router(veille_admin_router)
app.include_router(veille_public_router)

@app.get("/api/health", tags=["health"], summary="Vérification de disponibilité")
def health():
    return {"status": "ok", "app": "QuadriSIGB", "version": VERSION_PRODUIT}


from services.env import current_env, env_is_explicit, is_preprod

@app.get("/api/system/env", tags=["health"], summary="Environnement applicatif (prod/preprod)")
def system_env():
    return {"env": current_env(), "is_preprod": is_preprod()}


if not env_is_explicit():
    import logging
    logging.getLogger("quadrisigb").warning(
        "QSIGB_ENV non positionné explicitement, défaut='prod'. "
        "Poser QSIGB_ENV=prod ou QSIGB_ENV=preprod dans l'environnement."
    )
