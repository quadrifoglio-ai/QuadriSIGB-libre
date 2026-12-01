"""Garde centrale du périmètre par bibliothèque.

Le droit dit si un compte peut modifier une commande ; le périmètre dit si cette
commande-ci est à lui. Le contrôle se pose ici, une seule fois, pour toute route qui
désigne un objet par son identifiant : une table associe chaque motif d'adresse à la
requête qui retrouve la bibliothèque de l'objet. Une route ajoutée à une famille
existante naît gardée, et `test_reseau_bibliotheques.py` refuse toute route paramétrée de
ces préfixes qui n'y figure pas.

Les listes appliquent le même périmètre par `services.perimetre.clause`.
"""
import json
import re
from dataclasses import dataclass
from typing import Optional

from starlette.concurrency import run_in_threadpool
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from auth import _verify_api_key, profil_agent
from db import get_db
from fastapi import HTTPException
from services import perimetre

METHODES_ECRITURE = {"POST", "PUT", "PATCH", "DELETE"}

# Domaines : ils disent quelle liste de sites s'applique et si la lecture est gardée.
ACQUISITIONS = "acquisitions"   # lecture et écriture gardées, sauf gestion groupée
USAGERS = "usagers"             # écriture gardée ; lecture selon la visibilité choisie
INSCRIPTION = "inscription"     # ouvrir sa carte à un lecteur du réseau : suit la lecture
FONDS = "fonds"                 # écriture gardée ; le catalogue reste lisible de tous
CIRCULATION = "circulation"     # paramétrage : écriture gardée, lecture libre
GUICHET = "guichet"             # tickets : lecture et écriture gardées, quel que soit le mode des budgets

# Objet sans bibliothèque : ouvert à tous, lisible seulement, ou fermé aux agents limités.
OUVERT = "ouvert"
LECTURE = "lecture"
FERME = "ferme"


@dataclass(frozen=True)
class Famille:
    motif: "re.Pattern"
    requete: str
    domaine: str
    sans_site: str = OUVERT


def _f(motif, requete, domaine, sans_site=OUVERT):
    return Famille(re.compile(motif), requete, domaine, sans_site)


_SITES_USAGER = ("SELECT u.site_id FROM usagers u WHERE u.id=%s "
                 "UNION SELECT c.site_id FROM usager_cartes c "
                 "WHERE c.usager_id=%s AND c.actif=1 AND c.site_id IS NOT NULL")

_SITE_DU_PRET = ("SELECT COALESCE(p.site_pret_id, e.site_id) FROM prets p "
                 "JOIN exemplaires e ON e.id=p.exemplaire_id WHERE p.id=%s")

# Une réservation relève de son site de retrait et de la bibliothèque de l'exemplaire.
_SITES_RESERVATION = ("SELECT r.site_id FROM reservations r WHERE r.id=%s "
                      "UNION SELECT e.site_id FROM reservations r "
                      "JOIN exemplaires e ON e.id=r.exemplaire_id WHERE r.id=%s")


def _sites_par_lecteur_et_pret(table):
    """Une sanction relève de la bibliothèque du prêt et de celles du lecteur sanctionné."""
    return (f"SELECT COALESCE(p.site_pret_id, e.site_id) FROM {table} o "
            "JOIN prets p ON p.id=o.pret_id JOIN exemplaires e ON e.id=p.exemplaire_id WHERE o.id=%s "
            f"UNION SELECT u.site_id FROM {table} o JOIN usagers u ON u.id=o.usager_id WHERE o.id=%s "
            f"UNION SELECT c.site_id FROM {table} o JOIN usager_cartes c ON c.usager_id=o.usager_id "
            "AND c.actif=1 WHERE o.id=%s")

_SITES_PEB = ("SELECT u.site_id FROM peb_demandes d JOIN usagers u ON u.id=d.usager_id WHERE d.id=%s "
              "UNION SELECT c.site_id FROM peb_demandes d JOIN usager_cartes c ON c.usager_id=d.usager_id "
              "AND c.actif=1 WHERE d.id=%s")

FAMILLES = [
    # Mailing : une campagne ou une requête d'une bibliothèque reste à elle ; celles du réseau
    # se ferment aux agents limités.
    _f(r"^/api/mailing/campagnes/(\d+)(?:/.*)?$", "SELECT site_id FROM mailing_campagnes WHERE id=%s", USAGERS, FERME),
    _f(r"^/api/mailing/requetes/(\d+)$", "SELECT site_id FROM mailing_requetes WHERE id=%s", USAGERS, FERME),
    # Rappels : tournées et réglages d'une bibliothèque, lettres et documents suivis.
    _f(r"^/api/admin/notifications/tournees/(\d+)(?:/.*)?$", "SELECT site_id FROM rappels_tournees WHERE id=%s", USAGERS, FERME),
    _f(r"^/api/admin/notifications/sites/(\d+)(?:/.*)?$", "SELECT id FROM sites WHERE id=%s", USAGERS),
    # Acquisitions
    _f(r"^/api/acquisitions/commandes/(\d+)(?:/.*)?$",
       "SELECT site_id FROM acq_commandes WHERE id=%s", ACQUISITIONS, FERME),
    _f(r"^/api/acquisitions/lignes/(\d+)(?:/.*)?$",
       "SELECT c.site_id FROM acq_lignes_commande l JOIN acq_commandes c ON c.id=l.commande_id "
       "WHERE l.id=%s", ACQUISITIONS, FERME),
    _f(r"^/api/acquisitions/fournisseurs/(\d+)$",
       "SELECT site_id FROM acq_fournisseurs WHERE id=%s", ACQUISITIONS, LECTURE),
    _f(r"^/api/acquisitions/notices/(\d+)(?:/.*)?$",
       "SELECT site_id FROM acq_notices WHERE id=%s", ACQUISITIONS, OUVERT),
    _f(r"^/api/acquisitions/suggestions/(\d+)(?:/.*)?$",
       "SELECT site_id FROM acq_suggestions WHERE id=%s", ACQUISITIONS, OUVERT),
    _f(r"^/api/acquisitions/relances/(\d+)(?:/.*)?$",
       "SELECT site_id FROM acq_relances WHERE id=%s", ACQUISITIONS, OUVERT),
    _f(r"^/api/poldoc/enveloppes/(\d+)$",
       "SELECT site_id FROM poldoc_enveloppes WHERE id=%s", ACQUISITIONS, FERME),
    _f(r"^/api/poldoc/mouvements/(\d+)/contrepasser$",
       "SELECT e.site_id FROM poldoc_mouvements m JOIN poldoc_enveloppes e "
       "ON e.id IN (m.source_id, m.cible_id) WHERE m.id=%s", ACQUISITIONS, FERME),
    _f(r"^/api/poldoc/chargements/(\d+)(?:/.*)?$",
       "SELECT NULL FROM poldoc_chargements WHERE id=%s", ACQUISITIONS, FERME),
    # Tickets du guichet : un ticket du portail, sans bibliothèque, reste aux comptes du réseau.
    _f(r"^/api/support/(\d+)(?:/.*)?$",
       "SELECT COALESCE(t.site_id, u.site_id) FROM support_tickets t "
       "LEFT JOIN usagers u ON u.id=t.usager_id WHERE t.id=%s", GUICHET, FERME),
    # Lecteurs
    _f(r"^/api/usagers/(\d+)(?:/.*)?$", _SITES_USAGER, USAGERS),
    _f(r"^/api/amendes/usager/(\d+)(?:/.*)?$", _SITES_USAGER, USAGERS),
    _f(r"^/api/circulation/prets/usager/(\d+)$", _SITES_USAGER, USAGERS),
    _f(r"^/api/reservations/usager/(\d+)$", _SITES_USAGER, USAGERS),
    # Le réseau partiel repose sur ce geste : un lecteur rattaché ailleurs prend une carte
    # ici. Le corps de la demande doit nommer un site de l'agent.
    _f(r"^/api/reseau/usagers/(\d+)(?:/.*)?$", _SITES_USAGER, INSCRIPTION),
    _f(r"^/api/reseau/cartes/(\d+)$",
       "SELECT site_id FROM usager_cartes WHERE id=%s", USAGERS),
    # Un prêt relève de la bibliothèque qui l'a consenti : seule elle le prolonge ou le modifie.
    _f(r"^/api/circulation/(?:prolonger|prets)/(\d+)(?:/.*)?$", _SITE_DU_PRET, FONDS),
    _f(r"^/api/pnb/prets/(\d+)(?:/.*)?$", "SELECT site_id FROM prets_numeriques WHERE id=%s", FONDS),
    # Livre numérique PNB : seule la bibliothèque qui le détient le détache de sa notice.
    _f(r"^/api/pnb/exemplaires/(\d+)(?:/.*)?$", "SELECT site_id FROM exemplaires WHERE id=%s", FONDS),
    # Réservations, sanctions et prêt entre bibliothèques : elles nomment un lecteur.
    _f(r"^/api/reservations/(\d+)(?:/.*)?$", _SITES_RESERVATION, USAGERS),
    # Document mis de côté dont la réservation est tombée : affaire de la bibliothèque de retrait.
    _f(r"^/api/reservations/alertes/(\d+)(?:/.*)?$",
       "SELECT site_id FROM reservation_alertes WHERE id=%s", USAGERS),
    # Règles de priorité : elles valent pour tout le réseau.
    _f(r"^/api/reservations/priorites/(\d+)$",
       "SELECT NULL FROM reservation_priorites WHERE id=%s", CIRCULATION, LECTURE),
    # Un transit relève des deux bibliothèques qu'il relie ; les retours imposés valent pour le réseau.
    _f(r"^/api/transits/(\d+)(?:/.*)?$",
       "SELECT site_origine_id FROM transits WHERE id=%s UNION SELECT site_destination_id FROM transits WHERE id=%s", CIRCULATION, FERME),
    _f(r"^/api/navette/retours-imposes/(\d+)$", "SELECT NULL FROM retours_imposes WHERE id=%s", CIRCULATION, LECTURE),
    _f(r"^/api/admin/portail/medias-sources/(\d+)$", "SELECT NULL FROM notice_media_sources WHERE id=%s", FONDS, LECTURE),
    # Rapports du mode de secours : ils nomment les lecteurs d'une bibliothèque.
    _f(r"^/api/circulation/secours/rapports/(\d+)(?:/.*)?$",
       "SELECT site_id FROM secours_rapports WHERE id=%s", USAGERS),
    _f(r"^/api/amendes/suspensions/(\d+)(?:/.*)?$", _sites_par_lecteur_et_pret("suspensions"), USAGERS),
    _f(r"^/api/amendes/(\d+)$", _sites_par_lecteur_et_pret("amendes"), USAGERS),
    _f(r"^/api/peb/(\d+)(?:/.*)?$", _SITES_PEB, USAGERS),
    # Périodiques : le catalogue reste commun, chaque bibliothèque gère ses abonnements.
    _f(r"^/api/periodiques/etat-collection/(\d+)$",
       "SELECT site_id FROM periodiques_etat_collection WHERE id=%s", FONDS),
    _f(r"^/api/periodiques/(\d+)(?:/.*)?$",
       "SELECT site_id FROM periodiques_abonnements WHERE id=%s", FONDS),
    # Portail et action culturelle : chaque bibliothèque tient ses pages et ses événements.
    _f(r"^/api/admin/portail/bibliotheques/(\d+)$", "SELECT id FROM sites WHERE id=%s", FONDS),
    # Un objet sans bibliothèque vaut pour tout le réseau : l'agent limité le lit sans le modifier.
    _f(r"^/api/admin/portail/articles/(\d+)(?:/.*)?$", "SELECT site_id FROM portail_articles WHERE id=%s", FONDS, LECTURE),
    _f(r"^/api/admin/portail/coups-de-coeur/(\d+)$", "SELECT site_id FROM notice_coups_de_coeur WHERE id=%s", FONDS, LECTURE),
    _f(r"^/api/admin/site-public/fermetures/(\d+)$", "SELECT site_id FROM fermetures_exceptionnelles WHERE id=%s", FONDS, LECTURE),
    _f(r"^/api/admin/site-public/blocs/(\d+)(?:/.*)?$", "SELECT site_id FROM blocs_contenu WHERE id=%s", FONDS, LECTURE),
    # La fiche d'un événement rend ses inscrits, qui nomment des lecteurs : elle suit la
    # visibilité choisie pour le réseau.
    _f(r"^/api/action-culturelle/evenements/(\d+)(?:/.*)?$", "SELECT site_id FROM ac_evenements WHERE id=%s", USAGERS, LECTURE),
    _f(r"^/api/documents-gestion/invitations/(\d+)$", "SELECT site_id FROM ac_evenements WHERE id=%s", USAGERS, LECTURE),
    _f(r"^/api/action-culturelle/inscriptions/(\d+)(?:/.*)?$",
       "SELECT e.site_id FROM ac_inscriptions i JOIN ac_evenements e ON e.id=i.evenement_id WHERE i.id=%s", USAGERS, LECTURE),
    _f(r"^/api/action-culturelle/commentaires/(\d+)$",
       "SELECT e.site_id FROM ac_commentaires c JOIN ac_evenements e ON e.id=c.evenement_id WHERE c.id=%s", USAGERS, LECTURE),
    # Exemplaires : chaque bibliothèque gère les siens et lit ceux du réseau
    _f(r"^/api/exemplaires/(\d+)(?:/.*)?$",
       "SELECT site_id FROM exemplaires WHERE id=%s", FONDS),
    # Dépôts d'un prêteur extérieur : la bibliothèque dépositaire les gère.
    _f(r"^/api/depots/(\d+)(?:/.*)?$",
       "SELECT site_id FROM depots_externes WHERE id=%s", FONDS, LECTURE),
    # Récolement : une bibliothèque conduit ses campagnes, une campagne de réseau reste ouverte.
    _f(r"^/api/recolement/campagnes/(\d+)(?:/.*)?$",
       "SELECT site_id FROM recolement_campagnes WHERE id=%s", FONDS),
    # Malles et matériel : chaque bibliothèque gère les siens.
    _f(r"^/api/materiel/items/(\d+)(?:/.*)?$",
       "SELECT site_id FROM materiel_items WHERE id=%s", FONDS),
    _f(r"^/api/materiel/reservations/(\d+)$",
       "SELECT i.site_id FROM materiel_reservations r JOIN materiel_items i ON i.id=r.item_id WHERE r.id=%s", FONDS),
    # Paramétrage de la circulation : une bibliothèque règle les siens et lit ceux du réseau
    _f(r"^/api/regles-circulation/(\d+)$",
       "SELECT site_id FROM regles_circulation WHERE id=%s", CIRCULATION, LECTURE),
    _f(r"^/api/admin/abonnements/(\d+)$",
       "SELECT site_id FROM types_abonnement WHERE id=%s", CIRCULATION, LECTURE),
    _f(r"^/api/reseau/abonnements/(\d+)(?:/.*)?$",
       "SELECT site_id FROM types_abonnement WHERE id=%s", CIRCULATION, LECTURE),
    _f(r"^/api/reseau/tarifs/(\d+)$",
       "SELECT COALESCE(t.site_id, a.site_id) FROM abonnement_tarifs t "
       "JOIN types_abonnement a ON a.id=t.type_abonnement_id WHERE t.id=%s", CIRCULATION, LECTURE),
]

# Écritures qui nomment un site dans leur corps : (motif, domaine, champ, valeur par défaut
# de la route quand le champ manque).
CORPS = [
    (re.compile(r"^/api/acquisitions/commandes(?:/\d+)?$"), ACQUISITIONS, "site_id", None),
    (re.compile(r"^/api/acquisitions/fournisseurs(?:/\d+)?$"), ACQUISITIONS, "site_id", None),
    (re.compile(r"^/api/acquisitions/notices(?:/\d+)?$"), ACQUISITIONS, "site_id", None),
    (re.compile(r"^/api/acquisitions/suggestions$"), ACQUISITIONS, "site_id", None),
    (re.compile(r"^/api/acquisitions/factures$"), ACQUISITIONS, "site_id", None),
    (re.compile(r"^/api/acquisitions/modeles$"), ACQUISITIONS, "site_id", None),
    (re.compile(r"^/api/acquisitions/lignes/\d+/recevoir$"), ACQUISITIONS, "site_id", None),
    (re.compile(r"^/api/poldoc/enveloppes(?:/\d+)?$"), ACQUISITIONS, "site_id", None),
    (re.compile(r"^/api/usagers(?:/\d+)?$"), FONDS, "site_id", None),
    (re.compile(r"^/api/exemplaires/(?:notice/\d+|\d+)$"), FONDS, "site_id", None),
    (re.compile(r"^/api/regles-circulation(?:/\d+)?$"), FONDS, "site_id", None),
    (re.compile(r"^/api/admin/abonnements(?:/\d+)?$"), FONDS, "site_id", None),
    (re.compile(r"^/api/reseau/(?:usagers/\d+/cartes|cartes/\d+)$"), FONDS, "site_id", None),
    (re.compile(r"^/api/reseau/usagers/\d+/inscriptions(?:/\d+)?$"), FONDS, "site_id", None),
    (re.compile(r"^/api/circulation/secours/rejeu$"), FONDS, "site_id", 1),
    (re.compile(r"^/api/reseau/(?:abonnements/\d+/tarifs|tarifs/\d+)$"), FONDS, "site_id", None),
    (re.compile(r"^/api/stats/query(?:/.*)?$"), FONDS, "site_id", None),
    (re.compile(r"^/api/periodiques(?:/\d+)?$"), FONDS, "site_id", None),
    (re.compile(r"^/api/depots$"), FONDS, "site_id", None),
    (re.compile(r"^/api/import/confirm/[^/]+$"), FONDS, "site_id", None),
    (re.compile(r"^/api/recolement/campagnes$"), FONDS, "site_id", None),
    (re.compile(r"^/api/materiel/items(?:/\d+)?$"), FONDS, "site_id", None),
    (re.compile(r"^/api/periodiques/etat-collection/\d+$"), FONDS, "site_id", None),
    (re.compile(r"^/api/circulation/pret(?:/lot|/panier|-secours)?$"), FONDS, "site_pret_id", 1),
    (re.compile(r"^/api/circulation/retour(?:/lot|/panier)?$"), FONDS, "site_retour_id", 1),
    (re.compile(r"^/api/circulation/reporter-retours$"), FONDS, "site_id", None),
]

# Écritures dont le corps fixe la portée de l'objet : un site absent le rendrait commun à tout
# le réseau. L'agent limité nomme donc une bibliothèque de son périmètre.
SITE_OBLIGATOIRE = [
    re.compile(r"^/api/admin/portail/articles(?:/\d+)?$"),
    re.compile(r"^/api/admin/portail/(?:coups-de-coeur/\d+|notices/\d+/coups-de-coeur)$"),
    re.compile(r"^/api/admin/site-public/fermetures(?:/jours-feries|/\d+)?$"),
    re.compile(r"^/api/admin/site-public/blocs(?:/\d+(?:/draft)?)?$"),
    re.compile(r"^/api/action-culturelle/evenements(?:/\d+)?$"),
]
# La fermeture porte en plus une portée, qui l'étendrait au réseau malgré son site.
FERMETURES = re.compile(r"^/api/admin/site-public/fermetures(?:/jours-feries|/\d+)?$")
# Suppression qui touche toutes les bibliothèques.
SUPPRESSIONS_RESEAU = re.compile(r"^/api/admin/site-public/fermetures/jours-feries/\d+$")

# Vues de pilotage : un agent limité ne les consulte que pour ses bibliothèques.
# Sans site demandé, la garde pose le premier des siens.
VUES_PAR_SITE = re.compile(r"^/api/(?:dashboard/stats|rapports/mensuel|rapport-mensuel/\d+/\d+|rapport-sll(?:/.*)?)$")

# Opérations qui engagent tout le réseau : exercices budgétaires et chargement des
# dotations. Elles se ferment à un agent limité tant que les acquisitions restent autonomes.
RESERVEES_RESEAU = re.compile(
    r"^/api/poldoc/(?:credits(?:/.*)?|chargements(?:/.*)?|exercices(?:/.*)?)$")


# Formes qu'une route typée `int` lit comme un entier sans les écrire en chiffres purs.
_ENTIER_DEGUISE = re.compile(r"\s*\+?[0-9][0-9_]*(?:\.0+)?\s*")


def chemin_canonique(chemin: str) -> str:
    """Récrit `/usagers/+5` ou `/usagers/5.0` en `/usagers/5`.

    La route convertit ces formes en entier : la garde doit contrôler le même objet
    qu'elle, faute de quoi l'adresse échappe aux motifs et à tout contrôle.
    """
    segments = []
    for segment in chemin.rstrip("/").split("/"):
        if _ENTIER_DEGUISE.fullmatch(segment):
            segment = str(int(segment.strip().lstrip("+").split(".")[0].replace("_", "")))
        segments.append(segment)
    return "/".join(segments)


def _profil(request) -> Optional[dict]:
    """Profil de l'appelant, résolu comme `get_current_user` : la clé passe avant le jeton.

    Une clé fausse lève une erreur 401 et une clé désactivée une erreur 403. Sans identité
    présentée, la fonction rend None : les routes refusent alors elles-mêmes.
    """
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
        return None
    try:
        return profil_agent(entete[7:])
    except HTTPException:
        return None


class CorpsRefuse(Exception):
    def __init__(self, code, detail):
        super().__init__(detail)
        self.code = code
        self.detail = detail


def lire_corps(type_contenu: Optional[str], brut: bytes, attend_un_objet: bool) -> dict:
    """Rend les champs d'une écriture, quel que soit le type qu'elle déclare.

    Le type annoncé ne décide pas du contrôle : un corps sous `text/plain` ou sans type
    se lit comme du JSON. Un envoi de fichiers reste à sa route, qui contrôle ses champs.
    Tout autre corps non vide est refusé : ce qu'on ne sait pas lire, on ne le laisse pas passer.
    """
    genre = (type_contenu or "").split(";")[0].strip().lower()
    if genre == "multipart/form-data" or not brut:
        return {}
    if genre and genre != "text/plain" and genre != "application/json" and not genre.endswith("+json"):
        raise CorpsRefuse(415, "Type de contenu non pris en charge")
    try:
        corps = json.loads(brut)
    except (ValueError, RecursionError):
        raise CorpsRefuse(400, "Corps de la requête illisible")
    if isinstance(corps, dict):
        return corps
    if attend_un_objet:
        raise CorpsRefuse(400, "Corps de la requête illisible")
    return {}


def _concerne(chemin: str, methode: str) -> bool:
    if any(f.motif.match(chemin) for f in FAMILLES):
        return True
    if VUES_PAR_SITE.match(chemin) or RESERVEES_RESEAU.match(chemin):
        return True
    if methode == "DELETE" and SUPPRESSIONS_RESEAU.match(chemin):
        return True
    return methode in METHODES_ECRITURE and (
        any(m.match(chemin) for m, *_ in CORPS) or any(m.match(chemin) for m in SITE_OBLIGATOIRE))


def _sites_du_domaine(conn, profil, domaine, sites_compte):
    if domaine == ACQUISITIONS and perimetre.mode_acquisitions(conn) == "groupe":
        return None
    return sites_compte


def decision_objet(famille: Famille, methode: str, sites_objet: list, trouve: bool,
                   autorises: list, visibilite: str) -> Optional[str]:
    """Rend le motif de refus, ou None. Fonction pure : le banc l'éprouve sans base."""
    if not trouve:
        return None         # la route répondra 404 sans qu'on révèle quoi que ce soit
    ecriture = methode in METHODES_ECRITURE
    if famille.domaine in (FONDS, CIRCULATION) and not ecriture:
        return None
    if famille.domaine == USAGERS and not ecriture and visibilite == "reseau":
        return None
    if famille.domaine == INSCRIPTION and visibilite == "reseau":
        return None
    connus = [s for s in sites_objet if s is not None]
    if not connus:
        if famille.sans_site == OUVERT:
            return None
        if famille.sans_site == LECTURE and not ecriture:
            return None
        return "Cet élément est géré à l'échelle du réseau : votre compte ne peut pas le modifier"
    if any(int(s) in autorises for s in connus):
        return None
    return "Cet élément relève d'une autre bibliothèque"


def _refus_site_obligatoire(chemin: str, corps: dict, sites: list) -> Optional[str]:
    """Rend le motif de refus d'une écriture à portée de bibliothèque, ou None."""
    site = corps.get("site_id")
    if isinstance(site, bool) or not isinstance(site, (int, str)) or site == "":
        return "Indiquez la bibliothèque concernée : votre compte ne gère pas tout le réseau"
    try:
        if int(site) not in sites:
            return "Cette bibliothèque est hors du périmètre de votre compte"
    except ValueError:
        return "Bibliothèque invalide"
    if FERMETURES.match(chemin) and corps.get("portee") != "site":
        return "Votre compte ne peut régler que les fermetures de sa bibliothèque"
    return None


def _controler(request_path, methode, profil, corps, query_site):
    """Corps synchrone du contrôle, exécuté hors de la boucle d'événements.

    Rend (motif de refus, site à poser dans la requête).
    """
    generateur = get_db()
    conn = next(generateur)
    try:
        sites = perimetre.sites_du_compte(conn, profil)
        if sites is None:
            return None, None

        if RESERVEES_RESEAU.match(request_path) and perimetre.mode_acquisitions(conn) != "groupe":
            # L'état d'un exercice se lit, car il décide de ce qu'on peut engager.
            lecture_exercice = methode == "GET" and "/exercices" in request_path
            if not lecture_exercice:
                return "Cette opération s'effectue à l'échelle du réseau", None

        if methode == "DELETE" and SUPPRESSIONS_RESEAU.match(request_path):
            return "Cette opération s'effectue à l'échelle du réseau", None

        visibilite = perimetre.visibilite_usagers(conn)
        for famille in FAMILLES:
            trouve = famille.motif.match(request_path)
            if not trouve:
                continue
            autorises = _sites_du_domaine(conn, profil, famille.domaine, sites)
            if autorises is None:
                break
            identifiant = int(trouve.group(1))
            cur = conn.cursor()
            cur.execute(famille.requete, (identifiant,) * famille.requete.count("%s"))
            lignes = cur.fetchall()
            cur.close()
            motif = decision_objet(famille, methode, [l[0] for l in lignes], bool(lignes),
                                   autorises, visibilite)
            if motif:
                return motif, None
            break

        if methode in METHODES_ECRITURE and corps is not None:
            for motif_url, domaine, champ, defaut in CORPS:
                if not motif_url.match(request_path):
                    continue
                autorises = _sites_du_domaine(conn, profil, domaine, sites)
                if autorises is None:
                    break
                valeur = corps.get(champ, defaut)
                if valeur in (None, ""):
                    break
                try:
                    if int(valeur) not in autorises:
                        return "Cette bibliothèque est hors du périmètre de votre compte", None
                except (TypeError, ValueError):
                    return "Bibliothèque invalide", None
                break

        if methode in ("POST", "PUT", "PATCH") and corps is not None and any(
                m.match(request_path) for m in SITE_OBLIGATOIRE):
            motif = _refus_site_obligatoire(request_path, corps, sites)
            if motif:
                return motif, None

        if VUES_PAR_SITE.match(request_path):
            if query_site in (None, ""):
                return None, sites[0]
            try:
                if int(query_site) not in sites:
                    return "Cette bibliothèque est hors du périmètre de votre compte", None
            except ValueError:
                return "Bibliothèque invalide", None
        return None, None
    finally:
        generateur.close()


class GardePerimetreMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        # Le chemin décodé, celui que le routeur compare à ses routes.
        chemin = chemin_canonique(request.scope["path"])
        methode = request.method
        if methode == "OPTIONS" or not _concerne(chemin, methode):
            return await call_next(request)
        try:
            profil = await run_in_threadpool(_profil, request)
        except HTTPException as refus:
            return JSONResponse({"detail": refus.detail}, status_code=refus.status_code)
        if not profil:
            return await call_next(request)
        corps = None
        if methode in METHODES_ECRITURE:
            type_contenu = request.headers.get("content-type")
            multipart = (type_contenu or "").split(";")[0].strip().lower() == "multipart/form-data"
            brut = b"" if multipart else await request.body()
            try:
                attend_un_objet = (any(m.match(chemin) for m, *_ in CORPS)
                                   or any(m.match(chemin) for m in SITE_OBLIGATOIRE))
                corps = lire_corps(type_contenu, brut, attend_un_objet)
            except CorpsRefuse as refus:
                return JSONResponse({"detail": refus.detail}, status_code=refus.code)
        motif, site_pose = await run_in_threadpool(
            _controler, chemin, methode, profil, corps, request.query_params.get("site_id"))
        if motif:
            return JSONResponse({"detail": motif}, status_code=403)
        if site_pose is not None:
            ajout = f"site_id={int(site_pose)}".encode()
            existant = request.scope.get("query_string", b"")
            request.scope["query_string"] = existant + b"&" + ajout if existant else ajout
        return await call_next(request)
