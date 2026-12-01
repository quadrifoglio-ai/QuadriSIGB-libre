"""Index central sur Meilisearch, le moteur déjà présent dans le socle.

Convient jusqu'à quelques millions de références : au-delà, la mémoire de
l'instance devient le facteur limitant et l'on bascule sur OpenSearch en changeant
le paramètre « index_central_backend », sans rien réécrire.
"""

from __future__ import annotations

from meilisearch.errors import MeilisearchApiError

INDEX = "index_central"

# Champs interrogés, du plus au moins déterminant. L'ordre compte : un mot trouvé
# dans le titre pèse plus qu'un mot trouvé dans le résumé.
CHAMPS_RECHERCHE = ["titre", "auteurs", "revue", "sujets", "resume", "doi", "note_locale"]

# Facettes communes au catalogue et à l'index, pour que l'affinage se comporte de
# la même façon des deux côtés.
FACETTES = ["type", "annee", "langue", "revue", "sujets", "libre_acces", "editeur"]

TRIABLES = ["annee", "cite_par"]


def _index():
    from search_sync import get_client
    return get_client().index(INDEX)


def configurer() -> dict:
    """Crée et règle l'index. Idempotent : appelable à chaque démarrage."""
    from search_sync import get_client
    client = get_client()
    try:
        client.create_index(INDEX, {"primaryKey": "id"})
    except Exception:
        pass          # l'index existe déjà
    idx = client.index(INDEX)
    tache = idx.update_settings({
        "searchableAttributes": CHAMPS_RECHERCHE,
        # « cle » porte le rapprochement entre sources : l'ingestion la filtre pour
        # savoir si une publication moissonnée chez Crossref est déjà connue par
        # OpenAlex. Sans elle dans cette liste, Meilisearch refuse le filtre.
        "filterableAttributes": FACETTES + ["issn", "issn_tous", "annee", "indexe_le", "cle"],
        "sortableAttributes": TRIABLES + ["indexe_le"],
        "displayedAttributes": ["*"],
        "pagination": {"maxTotalHits": 100000},
    })
    # Meilisearch applique les réglages en tâche de fond. Attendre la fin de cette
    # tâche est ce qui permet à une ingestion lancée juste après de filtrer sur
    # « cle » sans essuyer un refus, notamment sur une installation neuve.
    _attendre(tache)
    return {"moteur": "meili", "index": INDEX,
            "champs": CHAMPS_RECHERCHE, "facettes": FACETTES}


DELAI_TACHE = 30000


def _attendre(tache, delai: int = DELAI_TACHE) -> bool:
    """Attend qu'une tâche d'écriture soit appliquée. Rend vrai si elle l'a été.

    Meilisearch accepte une écriture puis l'applique en tâche de fond. Sans cette
    attente, l'ingestion interrogerait l'index avant que le lot précédent y soit
    visible, et le nombre de références affiché à l'écran d'administration
    resterait en retard d'un lot sur la réalité.

    Le client rend selon sa version un objet ou un dictionnaire. Un serveur qui
    tarde ne doit pas faire échouer l'appelant : le retour dit ce qu'il en est, et
    l'ingestion tient de son côté la mémoire de ce qu'elle vient d'écrire.
    """
    from search_sync import get_client
    identifiant = getattr(tache, "task_uid", None)
    if identifiant is None and hasattr(tache, "get"):
        identifiant = tache.get("taskUid")
    if identifiant is None:
        return False
    try:
        etat = get_client().wait_for_task(identifiant, timeout_in_ms=delai)
    except Exception:
        return False
    statut = getattr(etat, "status", None) or (etat.get("status") if hasattr(etat, "get") else None)
    return statut == "succeeded"


def indexer(documents: list[dict]) -> int:
    if not documents:
        return 0
    _attendre(_index().add_documents(documents))
    return len(documents)


def _clause(champ: str, valeurs: list) -> str:
    """Un filtre à plusieurs valeurs est une disjonction : « annee = 2024 OR annee = 2025 »."""
    morceaux = []
    for v in valeurs:
        if isinstance(v, bool):
            morceaux.append(f"{champ} = {'true' if v else 'false'}")
        elif isinstance(v, (int, float)):
            morceaux.append(f"{champ} = {v}")
        else:
            echappe = str(v).replace("\\", "\\\\").replace('"', '\\"')
            morceaux.append(f'{champ} = "{echappe}"')
    return "(" + " OR ".join(morceaux) + ")" if morceaux else ""


def chercher(requete: str, *, filtres: dict | None = None, page: int = 1,
             par_page: int = 20, tri: str = "", facettes: list | None = None,
             depuis: int = 0) -> dict:
    options = {
        "limit": par_page,
        "offset": (page - 1) * par_page,
        "facets": facettes or FACETTES,
    }
    clauses = [_clause(c, v) for c, v in (filtres or {}).items() if v]
    clauses = [c for c in clauses if c]
    if depuis:
        clauses.append(f"indexe_le >= {int(depuis)}")
    if clauses:
        options["filter"] = " AND ".join(clauses)
    if tri in TRIABLES:
        options["sort"] = [f"{tri}:desc"]
    try:
        brut = _index().search(requete or "", options)
    except MeilisearchApiError as erreur:
        # Tant qu'aucune ingestion n'a créé l'index, la recherche rend zéro résultat, sans erreur.
        # Un filtre que le moteur refuse ne donne aucun résultat, jamais une erreur 500.
        if erreur.code not in ("index_not_found", "invalid_search_filter"):
            raise
        brut = {}
    return {
        "total": brut.get("estimatedTotalHits", len(brut.get("hits", []))),
        "resultats": brut.get("hits", []),
        "facettes": brut.get("facetDistribution", {}),
        "duree_ms": brut.get("processingTimeMs"),
        "moteur": "meili",
    }


def obtenir(identifiant: str) -> dict | None:
    try:
        return dict(_index().get_document(identifiant))
    except Exception:
        return None


# Un lot moissonné compte quelques centaines de références. Les demander par
# tranches garde le filtre à une longueur que le moteur accepte, tout en restant
# à un aller-retour par tranche là où une demande par référence en ferait deux
# cents.
TRANCHE_RAPPROCHEMENT = 100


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
        brut = _index().search("", {"filter": _clause("cle", tranche),
                                    "limit": len(tranche)})
        for doc in brut.get("hits", []):
            if doc.get("cle"):
                trouves[doc["cle"]] = dict(doc)
    return trouves


def compter() -> int:
    """Nombre de documents indexés.

    Le client Meilisearch 0.41 rend un objet ``IndexStats``, non un dictionnaire :
    l'ancien appel à ``.get`` levait une exception que le filet attrapait, et la
    page d'administration annonçait un index vide alors qu'il était garni. On lit
    donc l'attribut, en gardant la lecture par clé pour les clients plus anciens.
    """
    try:
        stats = _index().get_stats()
    except Exception:
        return 0
    valeur = getattr(stats, "number_of_documents", None)
    if valeur is None and hasattr(stats, "get"):
        valeur = stats.get("numberOfDocuments")
    return int(valeur or 0)


def vider() -> None:
    try:
        _index().delete_all_documents()
    except Exception:
        pass
