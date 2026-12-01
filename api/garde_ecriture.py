"""Garde centrale des écritures.

Toute requête POST, PUT, PATCH ou DELETE sous /api exige une identité d'agent,
sauf les adresses énumérées dans ANONYMES. Une route nouvelle naît donc fermée :
l'oubli d'une dépendance ne l'ouvre plus aux visiteurs. Les routes conservent
leurs propres contrôles, que celui-ci précède.

Un jeton de lecteur n'est pas une identité d'agent : le portail écrit par ses
adresses, qui contrôlent ce jeton elles-mêmes.
"""
import re

from starlette.concurrency import run_in_threadpool
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from auth import _verify_api_key, profil_agent
from db import get_db
from fastapi import HTTPException

METHODES_ECRITURE = {"POST", "PUT", "PATCH", "DELETE"}

# Adresses appelées sans identité d'agent, chacune pour son motif.
ANONYMES = re.compile(
    r"^/api/(?:"
    r"public/.+"                                  # portail : jeton de lecteur contrôlé par la route
    r"|auth/(?:login|verify-otp|verify-totp)"     # connexion des agents
    r"|auth/mfa-enrolement/(?:demarrer|confirmer)"  # premier appareil à la connexion : session issue du mot de passe, contrôlée par la route
    r"|auth/oidc/refresh|auth/saml/(?:acs|sls)"   # retours des fournisseurs d'identité
    r"|paiement/notification"                     # plateforme de paiement : signature contrôlée
    r"|support/public"                            # formulaire de contact du portail
    r"|exploitation/sonde"                        # sonde extérieure : jeton dédié contrôlé par la route
    r"|action-culturelle/evenements/\d+/inscriptions"  # inscription du public à un événement
    r"|kiosk/(?:poste/(?:ouvrir|identifier|code|enroler)|heartbeat|sessions/\d+/terminer)"  # poste public : secret du poste, code d'enrôlement ou jeton de session contrôlés par la route
    r"|peb/portail/demande|cas/grant"             # jeton de lecteur contrôlé par la route
    r")$"
)

# Lectures réservées aux agents, sur des routes sans contrôle propre.
# La fiche d'un exemplaire porte sa note interne, son prix et son fournisseur ; la liste des
# notices montre les brouillons. Le portail lit le catalogue par /api/public.
LECTURES_FERMEES = re.compile(
    r"^/api/(?:import/preview-match/[^/]+|exemplaires(?:/.*)?|notices(?:/.*)?|search/index-status/[^/]+)$")

# Droits exigés en plus de l'identité : un module, ou None pour l'administration générale.
DROITS = [
    (re.compile(r"^/api/notices(?:/\d+)?$"), "catalogage"),
    (re.compile(r"^/api/exemplaires/(?:notice/\d+|\d+)$"), "catalogage"),
    (re.compile(r"^/api/import/(?:upload|confirm/[^/]+)$"), "catalogage"),
    (re.compile(r"^/api/search/(?:facets(?:/\d+)?|reindex|reindex-oeuvres|vues-analyse)$"), None),
    (re.compile(r"^/api/autorites/aspirer-idref$"), "catalogage"),
    (re.compile(r"^/api/autorites/backfill$"), None),
]


# Écritures des routes à simple identité : le droit du module s'ajoute ici, en un seul endroit.
# Un tuple admet plusieurs modules. Chaque motif ne vise que les méthodes d'écriture.
_CATALOGUE = "catalogage"
_OUTILS_PANIER = ("catalogage", "circulation", "usagers", "periodiques", "acquisitions")
DROITS_ECRITURE = [
    # Acquisitions et budgets
    (re.compile(r"^/api/acquisitions/(?:commandes|factures|fournisseurs|lignes|notices|relances|modeles)(?:/.*)?$"), "acquisitions"),
    (re.compile(r"^/api/acquisitions/suggestions/\d+(?:/.*)?$"), "acquisitions"),
    (re.compile(r"^/api/poldoc/(?:enveloppes|chargements|credits|exercices|mouvements|reconduire|transferts)(?:/.*)?$"), "acquisitions"),
    (re.compile(r"^/api/esr/commandes/"), "acquisitions"),
    (re.compile(r"^/api/re/(?:bouquets/\d+/commande|signalements)$"), "acquisitions"),
    # Circulation
    (re.compile(r"^/api/circulation/(?:catalogage-rapide|pret|pret-secours|pret/lot|pret/panier|prets/\d+/(?:note|marquer_perdu|reclamer_retour|resoudre_reclamation)"
                r"|prolonger/(?:lot|\d+)|reporter-retours|retour|retour/lot|retour/panier|secours/rejeu)$"), "circulation"),
    (re.compile(r"^/api/(?:transits|navette)(?:/.*)?$"), "circulation"),
    (re.compile(r"^/api/reservations(?:/(?:reordonner|supprimer/lot|expirees/traiter|alertes/\d+/traiter|\d+(?:/(?:reactiver|suivant|suspendre|priorite))?))?$"), "circulation"),
    (re.compile(r"^/api/amendes/(?:\d+|suspensions/\d+/lever)$"), "circulation"),
    (re.compile(r"^/api/peb(?:/\d+(?:/statut)?)?$"), "circulation"),
    (re.compile(r"^/api/ncip$"), "circulation"),
    (re.compile(r"^/api/usagers/\d+/portefeuille/(?:credit|debit)$"), "circulation"),
    (re.compile(r"^/api/paiement/demande$"), "circulation"),
    # Périodiques
    (re.compile(r"^/api/periodiques(?:/(?:etat-collection/(?:\d+|recalculer/\d+)|reabonnement-lot|relances/envoyer|\d+(?:/.*)?))?$"), "periodiques"),
    # Catalogue, images, récolement et désherbage
    (re.compile(r"^/api/autorites(?:/(?:import-bnf|import-idref|link/\d+|\d+(?:/(?:link|merge/\d+))?))?$"), _CATALOGUE),
    (re.compile(r"^/api/notices/(?:batch|merge|import-media|\d+/(?:dupliquer|merge/\d+|images(?:/.*)?|medias(?:/.*)?|relations/.*|children|contrats-images/batch))$"), _CATALOGUE),
    (re.compile(r"^/api/images/(?:batch-multi|\d+/contrat)$"), _CATALOGUE),
    (re.compile(r"^/api/exemplaires/(?:notice/\d+|\d+|\d+/thesaurus)$"), _CATALOGUE),
    (re.compile(r"^/api/cover/notice/\d+$"), _CATALOGUE),
    (re.compile(r"^/api/catalogue/notices/\d+/rda$"), _CATALOGUE),
    (re.compile(r"^/api/catalog/derive$"), _CATALOGUE),
    (re.compile(r"^/api/traitements-recurrents(?:/\d+)?$"), _CATALOGUE),
    (re.compile(r"^/api/depots(?:/\d+(?:/exemplaires)?)?$"), _CATALOGUE),
    (re.compile(r"^/api/etiquettes/pdf(?:/panier/\d+)?$"), _CATALOGUE),
    (re.compile(r"^/api/recolement/(?:campagnes(?:/\d+/absents)?|import-fichier|marquer|rapport)$"), _CATALOGUE),
    (re.compile(r"^/api/desherbage/profil$"), _CATALOGUE),
    # Paniers : un outil commun aux modules ; ses traitements de masse relèvent du catalogue.
    (re.compile(r"^/api/paniers/(?:batch-jobs/\d+|batch-operations/\d+/undo|\d+/actions(?:/planifier)?|\d+/restaurer-localisation)$"), _CATALOGUE),
    (re.compile(r"^/api/paniers(?:/.*)?$"), _OUTILS_PANIER),
    # Modules métier
    (re.compile(r"^/api/materiel/(?:items|reservations|scan)(?:/.*)?$"), "materiel"),
    (re.compile(r"^/api/planning/(?:historique/\d+/cell|solver/(?:publish|run)|sync-agents)$"), "planning"),
    (re.compile(r"^/api/action-culturelle/evenements/\d+/rappels$"), "action_culturelle"),
    (re.compile(r"^/api/avis/\d+/statut$"), "site_public"),
    (re.compile(r"^/api/alertes/envoyer$"), "site_public"),
    (re.compile(r"^/api/admin/site-public/documents$"), "site_public"),
    # Réglages et envois programmés
    (re.compile(r"^/api/exports-programmes(?:/.*)?$"), "parametres"),
    (re.compile(r"^/api/export/modeles(?:/\d+)?$"), "parametres"),
    (re.compile(r"^/api/analyse/(?:planifications|rapports/\d+/planifications)(?:/.*)?$"), "parametres"),
    (re.compile(r"^/api/search/semantic/reindex$"), None),
]

# Écritures laissées à la simple identité, chacune pour son motif. Le banc refuse toute route
# qui ne figure ni ici ni dans les droits ci-dessus.
IDENTITE_SEULE = [
    (re.compile(r"^/api/auth/(?:mfa/totp/(?:codes-secours|confirm|disable|enroll)|preferences|oidc/refresh)$"), "le compte de l'agent lui-même"),
    (re.compile(r"^/api/(?:recherches-enregistrees|historique-recherches)(?:/\d+)?$"), "recherches de l'agent lui-même"),
    (re.compile(r"^/api/exploitation/(?:evolutions(?:/\d+/vote)?|formation/(?:lectures|sessions/\d+/reponses))$"), "participation ouverte à tout agent du réseau"),
    (re.compile(r"^/api/support(?:/\d+/(?:commentaires|statut))?$"), "aucun module du guichet : tout agent signale, commente et fait avancer les tickets de son périmètre"),
    (re.compile(r"^/api/acquisitions/suggestions$"), "tout agent peut suggérer un achat ; la décision reste aux acquisitions"),
    (re.compile(r"^/api/acquisitions/etats-titres$"), "lecture : le catalogage lit l'état d'une commande"),
    (re.compile(r"^/api/admin/portail/articles(?:/\d+(?:/(?:publier|refuser|retirer|soumettre|valider))?)?$"), "le circuit de validation contrôle le profil dans la route"),
    (re.compile(r"^/api/(?:search/advanced|catalog/search|assistant/question|ncip/lecture)$"), "lecture : le POST porte une requête"),
    (re.compile(r"^/api/(?:stats/query(?:/(?:csv|docx|odt|pdf|xlsx|xml))?|export/(?!modeles)[^/]+|notices/(?:export|envoyer-mail|\d+/envoyer-mail))$"), "extraction dans le périmètre du compte, sans écriture"),
    (re.compile(r"^/api/(?:pilotage-fonds/simuler|regroupement/simuler|esr/identites/simuler|esr/sudoc/controler-notice|desherbage/calculer|recolement/export-csv)$"), "calcul sans écriture"),
    (re.compile(r"^/api/analyse/rapports(?:/\d+)?$"), "rapports d'analyse de l'agent"),
]


def droit_ecriture_requis(chemin):
    """Rend (trouvé, droit) pour une écriture : le droit est un module, un tuple ou None."""
    for motif, droit in DROITS_ECRITURE:
        if motif.match(chemin):
            return True, droit
    return False, None


def _refus(code, detail):
    return JSONResponse({"detail": detail}, status_code=code)


def _identite(request):
    """Rend le profil de l'agent, ou lève HTTPException."""
    cle = request.headers.get("x-api-key")
    if cle:
        generateur = get_db()
        conn = next(generateur)
        try:
            return _verify_api_key(cle, conn)
        finally:
            generateur.close()
    entete = request.headers.get("authorization", "")
    if not entete.startswith("Bearer "):
        raise HTTPException(401, "Non authentifié")
    return profil_agent(entete[7:])


def droit_suffisant(chemin, profil, methode="GET"):
    """Applique les tables de droits au profil d'un agent identifié."""
    if profil.get("role") in ("admin_general", "demo"):
        return True
    droits = profil.get("permissions") or {}
    for motif, module in DROITS:
        if motif.match(chemin):
            if not (module and droits.get(module)):
                return False
            break
    if methode in METHODES_ECRITURE:
        trouve, droit = droit_ecriture_requis(chemin)
        if trouve:
            if droit is None:
                return False
            modules = droit if isinstance(droit, tuple) else (droit,)
            return any(droits.get(m) for m in modules)
    return True


class GardeEcritureMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        chemin = request.url.path.rstrip("/")
        fermee = (request.method in METHODES_ECRITURE and chemin.startswith("/api/")
                  and not ANONYMES.match(chemin)) or LECTURES_FERMEES.match(chemin)
        if not fermee:
            return await call_next(request)
        try:
            profil = await run_in_threadpool(_identite, request)
        except HTTPException as refus:
            return _refus(refus.status_code, refus.detail)
        if not droit_suffisant(chemin, profil, request.method):
            return _refus(403, "Droits insuffisants pour cette opération")
        return await call_next(request)
