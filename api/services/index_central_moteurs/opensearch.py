"""Index central sur OpenSearch, pour les volumes que Meilisearch ne tient plus.

Le dialogue se fait en HTTP sur l'interface de recherche, sans bibliothèque
supplémentaire : le socle embarque déjà un client HTTP, et une dépendance de moins
est une dépendance de moins à suivre en sécurité.

Trois partis pris méritent d'être expliqués.

**L'analyse est française.** Le champ du titre et celui du résumé passent par un
analyseur qui replie les accents, retire les mots vides et ramène les mots à leur
racine : « bibliothèques » et « bibliothèque » ramènent le même résultat. Un
sous-champ non analysé est conservé pour le tri et pour les agrégations exactes.

**Les facettes sont des agrégations.** OpenSearch les calcule sur l'ensemble du
résultat et non sur la page affichée, ce qui donne des compteurs justes. Les
champs qui portent une facette sont indexés en mot-clé, sans analyse, sinon
« Revue d'histoire » se compterait en trois valeurs.

**L'écriture se fait en lot.** Une ingestion écrit par paquets de quelques
centaines de documents avec l'interface de masse, un aller-retour par paquet
plutôt qu'un par document.
"""

from __future__ import annotations

import json
import os

import httpx

URL = os.environ.get("OPENSEARCH_URL", "http://opensearch:9200").rstrip("/")
UTILISATEUR = os.environ.get("OPENSEARCH_USER", "")
MOT_DE_PASSE = os.environ.get("OPENSEARCH_PASSWORD", "")
INDEX = os.environ.get("OPENSEARCH_INDEX", "index_central")
DELAI = float(os.environ.get("OPENSEARCH_TIMEOUT", "30"))

CHAMPS_RECHERCHE = ["titre^4", "auteurs^2", "revue^2", "sujets^2", "resume", "doi",
                    "note_locale^3"]
FACETTES = ["type", "annee", "langue", "revue", "sujets", "libre_acces", "editeur"]
TRIABLES = ["annee", "cite_par"]

ANALYSE = {
    "analysis": {
        "filter": {
            "vides_fr": {"type": "stop", "stopwords": "_french_"},
            "racines_fr": {"type": "stemmer", "language": "light_french"},
            "elisions_fr": {"type": "elision", "articles_case": True,
                            "articles": ["l", "d", "j", "n", "s", "t", "qu", "m", "c"]},
        },
        "analyzer": {
            "francais": {
                "tokenizer": "standard",
                "filter": ["lowercase", "elisions_fr", "asciifolding", "vides_fr", "racines_fr"],
            }
        },
    }
}

TEXTE = {"type": "text", "analyzer": "francais",
         "fields": {"exact": {"type": "keyword", "ignore_above": 512}}}
MOT_CLE = {"type": "keyword", "ignore_above": 512}

CORRESPONDANCE = {
    "properties": {
        "id": MOT_CLE,
        "titre": TEXTE,
        "resume": {"type": "text", "analyzer": "francais"},
        "auteurs": TEXTE,
        "revue": TEXTE,
        "sujets": TEXTE,
        "editeur": MOT_CLE,
        "doi": MOT_CLE,
        # Clé de rapprochement entre sources : identifiant d'objet numérique, à
        # défaut identifiant PubMed, à défaut titre et année. L'ingestion la filtre
        # pour reconnaître une publication déjà indexée par une autre source.
        "cle": MOT_CLE,
        "pmid": MOT_CLE,
        "issn": MOT_CLE,
        "issn_tous": MOT_CLE,
        "type": MOT_CLE,
        "langue": MOT_CLE,
        "annee": {"type": "integer"},
        "cite_par": {"type": "integer"},
        "libre_acces": {"type": "boolean"},
        "url": MOT_CLE,
        "source": MOT_CLE,
        "sources": MOT_CLE,
        # Note rédigée par la bibliothèque sur une référence : elle est cherchée
        # avec un poids fort, parce qu'une note locale dit exactement ce que
        # l'établissement veut voir remonter.
        "note_locale": {"type": "text", "analyzer": "francais"},
        # Date d'entrée dans l'index, en entier AAAAMMJJ : support des veilles
        # sur les nouveautés.
        "indexe_le": {"type": "integer"},
    }
}

# Les facettes portent sur la forme exacte : « Revue d'histoire » compte pour une
# valeur et non pour trois mots.
CHAMP_FACETTE = {"type": "type", "annee": "annee", "langue": "langue",
                 "revue": "revue.exact", "sujets": "sujets.exact",
                 "libre_acces": "libre_acces", "editeur": "editeur"}


def _auth():
    return (UTILISATEUR, MOT_DE_PASSE) if UTILISATEUR else None


def _appel(methode: str, chemin: str, corps=None, texte: str | None = None) -> dict:
    entetes = {"Content-Type": "application/x-ndjson" if texte else "application/json"}
    with httpx.Client(timeout=DELAI, auth=_auth(), verify=False) as client:
        r = client.request(methode, URL + chemin, headers=entetes,
                           content=texte.encode() if texte else None,
                           json=corps if texte is None else None)
    if r.status_code >= 400:
        raise RuntimeError(f"OpenSearch {r.status_code} sur {chemin} : {r.text[:300]}")
    return r.json() if r.content else {}


def configurer() -> dict:
    """Crée l'index avec son analyse et sa correspondance de champs. Idempotent."""
    try:
        _appel("PUT", f"/{INDEX}", {
            "settings": {**ANALYSE, "index": {"number_of_shards": 3, "number_of_replicas": 1}},
            "mappings": CORRESPONDANCE,
        })
    except RuntimeError as e:
        if "resource_already_exists_exception" not in str(e):
            raise
        # L'index existe : on met à jour la correspondance, qui peut s'enrichir de
        # champs nouveaux sans reconstruction tant qu'aucun type ne change.
        _appel("PUT", f"/{INDEX}/_mapping", CORRESPONDANCE)
    return {"moteur": "opensearch", "index": INDEX, "url": URL,
            "champs": CHAMPS_RECHERCHE, "facettes": FACETTES}


def indexer(documents: list[dict]) -> int:
    if not documents:
        return 0
    lignes = []
    for d in documents:
        lignes.append(json.dumps({"index": {"_index": INDEX, "_id": d["id"]}}, ensure_ascii=False))
        lignes.append(json.dumps(d, ensure_ascii=False))
    # « refresh=wait_for » rend le lot visible avant de rendre la main. Sans lui,
    # le rapprochement du lot suivant interrogerait l'index avant que celui-ci ait
    # rafraîchi, et une deuxième source écraserait la fusion de la première au
    # lieu de l'enrichir.
    reponse = _appel("POST", "/_bulk?refresh=wait_for", texte="\n".join(lignes) + "\n")
    if reponse.get("errors"):
        echecs = [o["index"].get("error") for o in reponse.get("items", [])
                  if o.get("index", {}).get("error")]
        raise RuntimeError(f"{len(echecs)} document(s) refusé(s) : {echecs[:2]}")
    return len(documents)


def corps_recherche(requete: str, *, filtres: dict | None = None, page: int = 1,
                    par_page: int = 20, tri: str = "", facettes: list | None = None,
                    depuis: int = 0) -> dict:
    """Construit la requête envoyée au moteur, isolée pour être vérifiable sans serveur."""
    demandees = facettes or FACETTES
    corps: dict = {
        "from": (page - 1) * par_page,
        "size": par_page,
        "track_total_hits": True,
        "aggs": {f: {"terms": {"field": CHAMP_FACETTE.get(f, f), "size": 40}}
                 for f in demandees},
    }
    if requete:
        corps["query"] = {"multi_match": {
            "query": requete, "fields": CHAMPS_RECHERCHE,
            "type": "best_fields", "operator": "and", "fuzziness": "AUTO",
        }}
    else:
        corps["query"] = {"match_all": {}}
    conditions = []
    for champ, valeurs in (filtres or {}).items():
        if not valeurs:
            continue
        conditions.append({"terms": {CHAMP_FACETTE.get(champ, champ): list(valeurs)}})
    if depuis:
        conditions.append({"range": {"indexe_le": {"gte": int(depuis)}}})
    if conditions:
        corps["query"] = {"bool": {"must": corps["query"], "filter": conditions}}
    if tri in TRIABLES:
        corps["sort"] = [{tri: {"order": "desc", "missing": "_last"}}]
    return corps


def chercher(requete: str, *, filtres: dict | None = None, page: int = 1,
             par_page: int = 20, tri: str = "", facettes: list | None = None,
             depuis: int = 0) -> dict:
    demandees = facettes or FACETTES
    corps = corps_recherche(requete, filtres=filtres, page=page, par_page=par_page,
                            tri=tri, facettes=demandees, depuis=depuis)
    brut = _appel("POST", f"/{INDEX}/_search", corps)
    hits = brut.get("hits", {})
    resultats = [h["_source"] for h in hits.get("hits", [])]
    distribution = {}
    for f in demandees:
        seaux = brut.get("aggregations", {}).get(f, {}).get("buckets", [])
        distribution[f] = {str(s["key_as_string"] if "key_as_string" in s else s["key"]): s["doc_count"]
                           for s in seaux}
    return {
        "total": hits.get("total", {}).get("value", len(resultats)),
        "resultats": resultats,
        "facettes": distribution,
        "duree_ms": brut.get("took"),
        "moteur": "opensearch",
    }


def obtenir(identifiant: str) -> dict | None:
    try:
        return _appel("GET", f"/{INDEX}/_doc/{identifiant}").get("_source")
    except RuntimeError:
        return None


# Un lot moissonné compte quelques centaines de références. Les demander par
# tranches tient la requête sous la limite de clauses du moteur, à un aller-retour
# par tranche là où une demande par référence en ferait deux cents.
TRANCHE_RAPPROCHEMENT = 500


def retrouver_par_cles(cles: list[str]) -> dict:
    """Documents déjà indexés pour ces clés de rapprochement, rangés par clé.

    C'est ce qui permet à l'ingestion d'enrichir une notice existante au lieu
    d'en créer une seconde quand la même publication arrive par une deuxième
    source.
    """
    retenues = [str(c) for c in dict.fromkeys(cles or []) if c]
    if not retenues:
        return {}
    trouves: dict = {}
    for debut in range(0, len(retenues), TRANCHE_RAPPROCHEMENT):
        tranche = retenues[debut:debut + TRANCHE_RAPPROCHEMENT]
        brut = _appel("POST", f"/{INDEX}/_search", {
            "size": len(tranche), "track_total_hits": False,
            "query": {"terms": {"cle": tranche}},
        })
        for hit in brut.get("hits", {}).get("hits", []):
            doc = hit.get("_source") or {}
            if doc.get("cle"):
                trouves[doc["cle"]] = doc
    return trouves


def compter() -> int:
    try:
        return int(_appel("GET", f"/{INDEX}/_count").get("count", 0))
    except RuntimeError:
        return 0


def vider() -> None:
    _appel("POST", f"/{INDEX}/_delete_by_query?conflicts=proceed",
           {"query": {"match_all": {}}})
