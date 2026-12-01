"""Moisson des relevés d'usage normalisés : protocole SUSHI, rapports COUNTER 5.

Une bibliothèque universitaire dépense l'essentiel de son budget documentaire en
abonnements électroniques, et n'a longtemps disposé, pour les évaluer, que de
tableaux envoyés à la main par les éditeurs. Le protocole SUSHI règle ce point :
la plateforme expose ses relevés, la bibliothèque les moissonne, et les chiffres
entrent dans le système sans ressaisie.

**Ce module fait deux choses distinctes**, et c'est délibéré : appeler la
plateforme d'une part, comprendre ce qu'elle renvoie d'autre part. La seconde est
écrite en fonctions pures, sans réseau, parce que c'est là que se logent les
erreurs qui faussent une décision de renouvellement — un identifiant mal lu, un
mois attribué au mauvais exercice, une métrique confondue avec sa voisine.

**Les rapports retenus sont les quatre rapports maîtres de COUNTER 5** :

- ``TR_J1`` : usage des revues, hors accès en libre accès doré ;
- ``TR_B1`` : usage des livres, mêmes réserves ;
- ``DR`` : usage par base de données ;
- ``PR`` : usage par plateforme, tous titres confondus.

**Une métrique n'est pas un total.** COUNTER distingue les requêtes de tout
document (``Total_Item_Requests``) des requêtes uniques par session
(``Unique_Item_Requests``), et c'est la seconde qui sert aux comparaisons entre
éditeurs, parce qu'elle ne récompense pas les plateformes qui découpent un
article en plusieurs fichiers. Les deux sont conservées, la seconde est celle que
les écrans mettent en avant.
"""

from __future__ import annotations

import re
import unicodedata

RAPPORTS = {
    "tr_j1": {"code": "TR_J1", "libelle": "Usage des revues", "chemin": "/reports/tr_j1"},
    "tr_b1": {"code": "TR_B1", "libelle": "Usage des livres", "chemin": "/reports/tr_b1"},
    "dr": {"code": "DR", "libelle": "Usage par base de données", "chemin": "/reports/dr"},
    "pr": {"code": "PR", "libelle": "Usage par plateforme", "chemin": "/reports/pr"},
}

# Métrique mise en avant : celle qui se compare d'un éditeur à l'autre.
METRIQUE_DE_REFERENCE = "Unique_Item_Requests"

# Un accès refusé ne se lit pas comme une absence de consultation : il dit qu'un
# lecteur s'est présenté et n'est pas entré. C'est l'argument le plus solide pour
# ouvrir un abonnement, et il se perd si les deux métriques sont confondues.
METRIQUES_REFUS = ("No_License", "Limit_Exceeded")

# Les recherches se comptent au niveau de la plateforme ou de la base, jamais du
# titre : elles répondent à « combien de fois est-on venu chercher », là où les
# consultations répondent à « combien de fois a-t-on lu ».
METRIQUES_RECHERCHE = ("Searches_Regular", "Searches_Automated",
                       "Searches_Federated", "Searches_Platform")

METRIQUES_CONNUES = (
    "Total_Item_Requests", "Unique_Item_Requests", "Unique_Title_Requests",
    "Total_Item_Investigations", "Unique_Item_Investigations",
    *METRIQUES_RECHERCHE,
    *METRIQUES_REFUS,
)


def _sans_accent(valeur: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", valeur or "")
                   if not unicodedata.combining(c))


def cle_titre(item: dict) -> str:
    """Clé stable d'un relevé, pour qu'une remoisson mette à jour au lieu d'ajouter.

    L'identifiant de revue prime, puis celui de livre, puis l'identifiant d'objet
    numérique, et le titre normalisé seulement à défaut. Prendre le titre en
    premier créerait un doublon au premier changement de graphie chez l'éditeur.
    """
    for cle in ("issn", "isbn", "doi"):
        valeur = (item.get(cle) or "").strip()
        if valeur:
            return f"{cle}:{valeur.lower()}"
    titre = _sans_accent((item.get("titre") or "").lower())
    titre = re.sub(r"[^a-z0-9]+", "", titre)[:100]
    plateforme = _sans_accent((item.get("plateforme") or "").lower())[:20]
    return f"titre:{plateforme}:{titre}" if titre else "titre:inconnu"


def normaliser_identifiant(valeur: str) -> str:
    """Identifiant nu, comparable : ni tiret, ni espace."""
    return re.sub(r"[^0-9xX]", "", str(valeur or "")).upper()


def _identifiants(item: dict) -> dict:
    """Identifiants d'un élément de rapport, quelle que soit la forme employée.

    COUNTER 5 les donne en liste d'objets ``Item_ID``. Certaines plateformes les
    présentent en dictionnaire. Les deux formes sont lues, faute de quoi la moitié
    des éditeurs seraient rejetés pour une question de présentation.
    """
    trouves: dict = {}
    brut = item.get("Item_ID")
    paires = []
    if isinstance(brut, list):
        paires = [(e.get("Type"), e.get("Value")) for e in brut if isinstance(e, dict)]
    elif isinstance(brut, dict):
        paires = list(brut.items())
    for typ, valeur in paires:
        cle = (typ or "").strip().lower()
        if not valeur:
            continue
        if cle in ("print_issn", "online_issn", "issn"):
            trouves.setdefault("issn", normaliser_identifiant(valeur))
        elif cle in ("print_isbn", "online_isbn", "isbn"):
            trouves.setdefault("isbn", normaliser_identifiant(valeur))
        elif cle == "doi":
            trouves.setdefault("doi", str(valeur).strip().lower())
        elif cle == "proprietary":
            trouves.setdefault("proprietaire", str(valeur).strip())
    return trouves


def _mois(debut: str) -> str:
    """Mois d'une période, sous la forme AAAA-MM.

    COUNTER date chaque période par son premier et son dernier jour. Seul le
    premier compte : un relevé porte sur un mois entier.
    """
    texte = str(debut or "")[:7]
    return texte if re.fullmatch(r"\d{4}-\d{2}", texte) else ""


def normaliser_rapport(charge: dict, rapport: str = "") -> list:
    """Transforme un rapport COUNTER 5 en lignes prêtes à ranger.

    Une ligne par titre, par mois et par métrique : c'est la forme qui permet
    ensuite d'additionner selon n'importe quel axe sans avoir à remoissonner.
    Les éléments sans mois exploitable sont écartés en silence plutôt que rangés
    sous une période fausse.
    """
    entete = charge.get("Report_Header") or {}
    code = (rapport or entete.get("Report_ID") or "").upper()
    lignes = []

    for item in charge.get("Report_Items") or []:
        if not isinstance(item, dict):
            continue
        identifiants = _identifiants(item)
        base = {
            "rapport": code,
            "titre": (item.get("Title") or item.get("Database")
                      or item.get("Platform") or "").strip()[:400],
            "issn": identifiants.get("issn", ""),
            "isbn": identifiants.get("isbn", ""),
            "doi": identifiants.get("doi", ""),
            "editeur": (item.get("Publisher") or "").strip()[:300],
            "plateforme": (item.get("Platform") or entete.get("Created_By") or "").strip()[:200],
            "type_acces": (item.get("Access_Type") or "").strip()[:40],
        }
        base["cle_titre"] = cle_titre(base)

        for performance in item.get("Performance") or []:
            if not isinstance(performance, dict):
                continue
            periode = _mois((performance.get("Period") or {}).get("Begin_Date"))
            if not periode:
                continue
            for instance in performance.get("Instance") or []:
                if not isinstance(instance, dict):
                    continue
                metrique = (instance.get("Metric_Type") or "").strip()
                if not metrique:
                    continue
                try:
                    valeur = int(instance.get("Count") or 0)
                except (TypeError, ValueError):
                    continue
                lignes.append({**base, "periode": periode,
                               "metrique": metrique[:60], "valeur": valeur})
    return lignes


def exceptions_du_rapport(charge: dict) -> list:
    """Messages d'erreur que la plateforme a joints au rapport.

    Une réponse COUNTER peut être formellement valide et ne rien contenir, en
    portant une exception qui l'explique : identifiants refusés, période non
    encore disponible, rapport non pris en charge. Les taire ferait passer un
    refus pour une absence d'usage.
    """
    messages = []
    entete = charge.get("Report_Header") or {}
    brut = entete.get("Exceptions") or charge.get("Exception") or charge.get("Exceptions")
    if isinstance(brut, dict):
        brut = [brut]
    for e in brut or []:
        if not isinstance(e, dict):
            continue
        code = e.get("Code")
        message = (e.get("Message") or "").strip()
        detail = (e.get("Data") or "").strip()
        messages.append(" ".join(x for x in [f"[{code}]" if code else "", message, detail] if x))
    return messages


def parametres_appel(compte: dict, debut: str, fin: str) -> dict:
    """Paramètres d'un appel SUSHI, sans les valeurs vides.

    Les plateformes n'exigent pas toutes les mêmes clés ; envoyer une clé vide
    provoque chez certaines un refus alors que l'omettre est accepté.
    """
    params = {"begin_date": debut, "end_date": fin}
    for cle, valeur in (("customer_id", compte.get("customer_id")),
                        ("requestor_id", compte.get("requestor_id")),
                        ("api_key", compte.get("api_key")),
                        ("platform", compte.get("plateforme"))):
        if (valeur or "").strip():
            params[cle] = valeur.strip()
    return params


def url_du_rapport(url_base: str, rapport: str) -> str:
    """Adresse d'un rapport à partir de l'adresse de service de la plateforme."""
    cle = (rapport or "").strip().lower()
    if cle not in RAPPORTS:
        raise ValueError(f"Rapport inconnu : {rapport}")
    return url_base.rstrip("/") + RAPPORTS[cle]["chemin"]


def moissonner(compte: dict, rapport: str, debut: str, fin: str, *, delai: int = 60) -> dict:
    """Appelle la plateforme et renvoie les lignes normalisées.

    L'appel est isolé ici, et lui seul touche au réseau : tout ce qui interprète
    la réponse est vérifiable sans plateforme en face.
    """
    import httpx
    import json

    url = url_du_rapport(compte["url_base"], rapport)
    params = parametres_appel(compte, debut, fin)
    try:
        from services import sortie_http
        complete = str(httpx.URL(url, params=params))
        reponse = sortie_http.demander("GET", complete, delai=delai, plafond=50 * 1024 * 1024)
        if reponse.statut >= 400:
            raise ValueError(f"la plateforme répond {reponse.statut}")
        charge = json.loads(reponse.contenu.decode(reponse.encodage, "replace"))
    except Exception as e:  # noqa: BLE001 — réseau, format, statut : même issue
        return {"lignes": [], "messages": [f"Appel impossible : {e}"], "succes": False}

    if isinstance(charge, list):  # certaines plateformes renvoient l'exception seule
        charge = {"Report_Header": {"Exceptions": charge}}

    messages = exceptions_du_rapport(charge)
    lignes = normaliser_rapport(charge, RAPPORTS[rapport.lower()]["code"])
    return {"lignes": lignes, "messages": messages, "succes": True}
