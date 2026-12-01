"""Exposition du catalogue aux agents externes, par protocole de contexte applicatif.

Les assistants conversationnels que les établissements déploient — celui de
l'université, celui d'une composante, celui d'un laboratoire — ont besoin
d'interroger le catalogue sans que chacun réécrive un client. Le protocole de
contexte applicatif règle ce point : le serveur déclare les outils dont il
dispose, l'agent les découvre, et les appelle en indiquant ses arguments.

**Le serveur n'expose que ce qui est public.** Les outils déclarés ici portent sur
le catalogue, la disponibilité des exemplaires, les ressources électroniques
accessibles et l'index central. Aucun n'expose de compte de lecteur, d'historique
de prêt ni de donnée financière : un agent externe n'a pas à savoir qui a emprunté
quoi, et cette limite est posée dans le code plutôt que dans une consigne.

**Chaque agent appelant porte sa propre clé**, à laquelle sont attachés un
périmètre et une date de fin, et ses appels sont journalisés comme ceux de
l'interface applicative.

**Un outil qui échoue le dit.** Le protocole prévoit qu'un résultat porte un
indicateur d'erreur plutôt qu'une exception de transport : un agent doit pouvoir
expliquer à son utilisateur que la recherche a échoué, au lieu de rester muet.
"""

from __future__ import annotations

PROTOCOLE = "2024-11-05"
SERVEUR = {"name": "quadrisigb", "version": "1.0"}

# Outils déclarés au client. Le schéma des arguments est celui qu'attend le
# protocole ; il est rendu tel quel à la découverte, sans transformation.
OUTILS = [
    {
        "name": "rechercher_catalogue",
        "description": "Cherche des documents dans le catalogue de la bibliothèque : "
                       "livres, revues, thèses, documents audiovisuels. Renvoie les "
                       "titres, les auteurs, l'année et la disponibilité.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "requete": {"type": "string", "description": "Termes recherchés"},
                "limite": {"type": "integer", "description": "Nombre de résultats, 10 par défaut"},
                "disponible_seulement": {"type": "boolean",
                                         "description": "N'inclure que les documents empruntables"},
            },
            "required": ["requete"],
        },
    },
    {
        "name": "notice",
        "description": "Donne la description complète d'un document du catalogue à partir "
                       "de son identifiant, avec ses exemplaires et leur localisation.",
        "inputSchema": {
            "type": "object",
            "properties": {"identifiant": {"type": "integer"}},
            "required": ["identifiant"],
        },
    },
    {
        "name": "rechercher_articles",
        "description": "Cherche des articles de revues et des chapitres dans l'index "
                       "central, au-delà des collections de la bibliothèque. Indique pour "
                       "chaque référence si la bibliothèque y donne accès.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "requete": {"type": "string"},
                "limite": {"type": "integer"},
                "accessible_seulement": {"type": "boolean"},
            },
            "required": ["requete"],
        },
    },
    {
        "name": "ressources_en_ligne",
        "description": "Liste les ressources électroniques auxquelles la bibliothèque "
                       "donne accès, éventuellement filtrées par discipline.",
        "inputSchema": {
            "type": "object",
            "properties": {"discipline": {"type": "string"}, "limite": {"type": "integer"}},
        },
    },
    {
        "name": "informations_pratiques",
        "description": "Donne les horaires, adresses et conditions d'accès des "
                       "bibliothèques de l'établissement.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]

# Outils portant sur des données nominatives : refusés par construction. La liste
# existe pour que le refus porte un message explicite plutôt qu'un silence.
OUTILS_INTERDITS = {"compte_lecteur", "historique_prets", "amendes", "budgets"}


def _erreur(identifiant, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": identifiant,
            "error": {"code": code, "message": message}}


def _resultat(identifiant, contenu) -> dict:
    return {"jsonrpc": "2.0", "id": identifiant, "result": contenu}


def texte(valeur: str) -> dict:
    """Contenu textuel au format que le protocole attend en retour d'outil."""
    return {"type": "text", "text": valeur}


def resultat_outil(elements: list, *, erreur: bool = False) -> dict:
    return {"content": elements, "isError": bool(erreur)}


def traiter(requete: dict, executeur) -> dict | None:
    """Traite un message du protocole et renvoie la réponse à transmettre.

    L'exécution des outils est confiée à l'appelant, qui seul dispose de la base :
    ce module tient le protocole, et le protocole se teste sans base. Une
    notification, c'est-à-dire un message sans identifiant, ne reçoit pas de
    réponse, comme la spécification l'exige.
    """
    identifiant = requete.get("id")
    methode = requete.get("method") or ""
    parametres = requete.get("params") or {}

    if identifiant is None and methode.startswith("notifications/"):
        return None

    if methode == "initialize":
        return _resultat(identifiant, {
            "protocolVersion": PROTOCOLE,
            "serverInfo": SERVEUR,
            "capabilities": {"tools": {"listChanged": False}},
            "instructions": "Ce serveur expose le catalogue d'une bibliothèque et ses "
                            "ressources en ligne. Il ne donne accès à aucune donnée "
                            "nominative de lecteur.",
        })

    if methode == "tools/list":
        return _resultat(identifiant, {"tools": OUTILS})

    if methode == "tools/call":
        nom = parametres.get("name") or ""
        arguments = parametres.get("arguments") or {}
        if nom in OUTILS_INTERDITS:
            return _resultat(identifiant, resultat_outil(
                [texte("Cet outil n'est pas exposé : le serveur ne donne accès à aucune "
                       "donnée nominative de lecteur.")], erreur=True))
        if nom not in {o["name"] for o in OUTILS}:
            return _erreur(identifiant, -32602, f"Outil inconnu : {nom}")
        try:
            return _resultat(identifiant, executeur(nom, arguments))
        except Exception as e:  # noqa: BLE001 — l'agent doit pouvoir l'expliquer
            return _resultat(identifiant, resultat_outil(
                [texte(f"L'outil n'a pas abouti : {e}")], erreur=True))

    if methode == "ping":
        return _resultat(identifiant, {})

    return _erreur(identifiant, -32601, f"Méthode inconnue : {methode}")
