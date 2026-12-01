"""Module de synchronisation avec Meilisearch."""
import logging, os, re
import meilisearch
from fastapi import HTTPException
from typing import Optional
from concurrent.futures import ThreadPoolExecutor

# Codes pays ISO 3166 → libellés français (les plus courants en bibliothèque)
_PAYS = {
    "FR": "France", "US": "États-Unis", "GB": "Royaume-Uni", "DE": "Allemagne",
    "ES": "Espagne", "IT": "Italie", "BE": "Belgique", "CH": "Suisse",
    "CA": "Canada", "JP": "Japon", "CN": "Chine", "BR": "Brésil",
    "RU": "Russie", "NL": "Pays-Bas", "PT": "Portugal", "SE": "Suède",
    "NO": "Norvège", "DK": "Danemark", "FI": "Finlande", "PL": "Pologne",
    "AT": "Autriche", "IE": "Irlande", "GR": "Grèce", "CZ": "Tchéquie",
    "RO": "Roumanie", "HU": "Hongrie", "IL": "Israël", "IN": "Inde",
    "AU": "Australie", "NZ": "Nouvelle-Zélande", "MX": "Mexique",
    "AR": "Argentine", "CL": "Chili", "CO": "Colombie", "MA": "Maroc",
    "DZ": "Algérie", "TN": "Tunisie", "SN": "Sénégal", "LB": "Liban",
    "TR": "Turquie", "KR": "Corée du Sud", "TW": "Taïwan",
}

_YEAR_RE = re.compile(r'(\d{4})')

def _clean_pays(code: str) -> str:
    """Convertit un code ISO 2 lettres en nom de pays."""
    return _PAYS.get(code.upper().strip(), code)

def _clean_date_pub(raw: str) -> str | None:
    """Extrait l'année (4 chiffres) d'une mention de date UNIMARC."""
    m = _YEAR_RE.search(raw)
    return m.group(1) if m else None

# Thread pool pour indexation asynchrone (évite de bloquer les requêtes HTTP)
_executor = ThreadPoolExecutor(max_workers=2)

MEILI_URL = os.getenv("MEILI_URL", "http://meilisearch:7700")
MEILI_KEY  = os.getenv("MEILI_KEY",  "changeme_meili")
INDEX_NAME = "notices"

_client: Optional[meilisearch.Client] = None

def get_client() -> meilisearch.Client:
    global _client
    if _client is None:
        _client = meilisearch.Client(MEILI_URL, MEILI_KEY)
    return _client

def get_index():
    return get_client().index(INDEX_NAME)


# Zones dont les mots reçoivent une clé phonétique : celles que le lecteur écrit de
# mémoire, souvent de travers. Le reste du texte n'apporterait que du bruit.
ZONES_PHONETIQUES = {"200": "aef", "225": "a", "461": "t", "500": "a",
                     "600": "ab", "601": "a", "606": "a", "607": "a",
                     "700": "ab", "701": "ab", "702": "ab", "710": "a", "711": "a", "712": "a"}


def cle_phonetique_notice(zones_idx: dict) -> str:
    """Clés phonétiques d'une notice, à partir de l'index zone → [(sous-zone, valeur)]."""
    from services.phonetique import cle_texte
    morceaux = []
    for zone, sous_zones in ZONES_PHONETIQUES.items():
        morceaux += [v for c, v in zones_idx.get(zone, []) if c in sous_zones and v]
    return cle_texte(" ".join(morceaux))


def build_document(notice: dict, facets_cfg: list, regles: dict | None = None) -> dict:
    """Construit le document Meilisearch à partir d'une notice complète."""
    doc: dict = {
        "id": notice["id"],
        "type_doc": notice.get("type_doc", ""),
        "statut": notice.get("statut", ""),
    }

    # Indexer toutes les sous-zones dans un champ fulltext
    fulltext_parts = []
    zones = notice.get("zones", [])

    # Construire un index rapide zone_code → [sous_zones]
    zones_idx: dict[str, list] = {}
    for z in zones:
        code = z["code"]
        if code not in zones_idx:
            zones_idx[code] = []
        for sz in z.get("sous_zones", []):
            if sz.get("valeur"):
                zones_idx[code].append((sz["code"], sz["valeur"]))
                fulltext_parts.append(sz["valeur"])

    doc["_fulltext"] = " ".join(fulltext_parts)
    doc["_phonetique"] = cle_phonetique_notice(zones_idx)

    # Toujours indexer titre et auteur (indépendamment des facettes)
    # ISBN (010a UNIMARC ou 020a MARC21)
    isbns = [v for c, v in zones_idx.get("010", []) if c == "a"]
    if not isbns:
        isbns = [v for c, v in zones_idx.get("020", []) if c == "a"]
    if isbns:
        doc["isbn"] = isbns[0].replace("-", "").replace(" ", "")[:13]

    titres = [v for c, v in zones_idx.get("200", []) if c == "a"]
    if titres:
        doc["titre"] = titres[0]
    # Année de publication (nettoyée)
    dates = [v for c, v in zones_idx.get("210", []) if c == "d" and v]
    if dates:
        annee = _clean_date_pub(dates[0])
        if annee:
            doc["annee"] = annee
    # Auteur : priorité à la forme retenue de l'autorité liée (700/710)
    auteur_via_autorite = None
    for z in zones:
        if z["code"] in ("700", "710") and z.get("autorite_forme_retenue"):
            auteur_via_autorite = z["autorite_forme_retenue"]
            break
    if auteur_via_autorite:
        doc["auteur"] = auteur_via_autorite
    else:
        def _auteur_from_zone(code):
            sz_map = {}
            for c, v in zones_idx.get(code, []):
                if c in ("a", "b") and c not in sz_map:
                    sz_map[c] = v
            if not sz_map:
                return None
            parts = [sz_map.get("b", ""), sz_map.get("a", "")]
            return " ".join(p for p in parts if p)
        auteur = _auteur_from_zone("700") or _auteur_from_zone("710")
        if auteur:
            doc["auteur"] = auteur

    # Clé d'œuvre (regroupement par œuvre au catalogue) : auteur + titre uniforme (500)
    # ou titre (200), selon les règles administrées. La provenance de la notice est
    # l'agence de catalogage inscrite en 801$b ; elle sert de critère de rapprochement
    # quand les règles le demandent.
    try:
        from services.work_key import calculer_cle
        from services import regroupement
        if regles is None:
            regles = regroupement.regles_courantes()
        titres_unif = [v for c, v in zones_idx.get("500", []) if c == "a" and v]
        provenances = [v for c, v in zones_idx.get("801", []) if c == "b" and v]
        wk = calculer_cle(auteur=doc.get("auteur"),
                          titre_uniforme=titres_unif[0] if titres_unif else None,
                          titre_propre=doc.get("titre"),
                          provenance=provenances[0] if provenances else None,
                          type_doc=notice.get("type_doc"),
                          regles=regles)
        if wk:
            doc["work_key"] = wk
    except Exception:
        pass

    # Champs facettes configurés (avec nettoyage par type)
    for cfg in facets_cfg:
        z_code  = cfg["zone_code"]
        sz_code = cfg["sous_zone_code"]
        key     = cfg["facet_key"]
        # Pour l'auteur : ne pas écraser la valeur Prénom+Nom déjà construite
        if key == "auteur" and "auteur" in doc:
            continue
        values  = [v for c, v in zones_idx.get(z_code, []) if c == sz_code and v]
        if not values:
            continue
        # Nettoyage spécifique par zone
        if z_code == "102":  # Pays → libellé
            values = [_clean_pays(v) for v in values]
        elif z_code == "210" and sz_code == "d":  # Date pub → année 4 chiffres
            values = [y for v in values if (y := _clean_date_pub(v))]
        if values:
            doc[key] = values if len(values) > 1 else values[0]

    return doc


# Le moteur plafonne par défaut chaque recherche à 1 000 résultats, total compris : le catalogue
# d'un réseau en compte des centaines de milliers.
MAX_RESULTATS = 1_000_000


def moteur_indisponible(erreur: Exception) -> HTTPException:
    """Le journal garde le détail de la panne : ces routes répondent sans compte."""
    logging.getLogger(__name__).warning("Moteur de recherche indisponible : %s", erreur)
    return HTTPException(503, "Moteur de recherche indisponible")


def regler_pagination():
    return get_index().update_pagination_settings({"maxTotalHits": MAX_RESULTATS})


def configure_index(facets_cfg: list):
    """Configure les attributs filtrables/facettables dans Meilisearch."""
    idx = get_index()
    regler_pagination()
    facet_keys = [cfg["facet_key"] for cfg in facets_cfg if cfg.get("actif")]
    # « id » rend possible la restriction du catalogue à un ensemble calculé en base :
    # documents disponibles, nouveautés, coups de cœur, fonds d'une bibliothèque.
    filterable = ["id", "type_doc", "statut", "work_key"] + facet_keys
    idx.update_filterable_attributes(filterable)
    idx.update_sortable_attributes(["date_pub", "annee", "titre", "auteur"])
    idx.update_searchable_attributes(["_fulltext", "titre", "auteur"] + facet_keys + ["_phonetique"])


def build_synonyms_dict(groupes: list) -> dict:
    """Transforme des groupes de termes équivalents en dictionnaire Meilisearch symétrique.
    groupes : liste de chaînes « terme1, terme2, … ». Fonction pure (testable)."""
    out = {}
    for g in groupes:
        termes = [t.strip() for t in (g or "").split(",") if t.strip()]
        if len(termes) < 2:
            continue
        for t in termes:
            autres = [x for x in termes if x.lower() != t.lower()]
            if autres:
                out.setdefault(t, [])
                for a in autres:
                    if a not in out[t]:
                        out[t].append(a)
    return out


def configure_synonyms(groupes: list):
    """Pousse les synonymes vers Meilisearch (remplace l'ensemble). Silencieux si indispo."""
    try:
        get_index().update_synonyms(build_synonyms_dict(groupes))
    except Exception:
        pass


def index_notice(notice: dict, facets_cfg: list):
    """Indexe une notice dans Meilisearch + sémantique (asynchrone, non bloquant)."""
    doc = build_document(notice, facets_cfg)
    _executor.submit(_safe_add_doc, doc)
    # Indexation sémantique (fire-and-forget)
    try:
        import semantic_search
        if semantic_search.is_available():
            from db import get_db_connection
            semantic_search.index_notice_async(notice, get_db_connection)
    except Exception:
        pass


def index_notice_sync(notice: dict, facets_cfg: list):
    """Indexe une notice de façon synchrone (pour les cas où on a besoin du résultat)."""
    doc = build_document(notice, facets_cfg)
    get_index().add_documents([doc])


def _safe_add_doc(doc: dict):
    """Ajoute un document à l'index de façon sûre (silencieux si erreur)."""
    try:
        get_index().add_documents([doc])
    except Exception:
        pass


def delete_notice(notice_id: int):
    try:
        get_index().delete_document(notice_id)
    except Exception:
        pass


def reindex_all(notices: list, facets_cfg: list, batch_size: int = 500,
                regles: dict | None = None):
    """Réindexation complète par lots (évite saturation RAM sur grandes collections)."""
    configure_index(facets_cfg)
    idx = get_index()
    if regles is None:
        from services import regroupement
        regles = regroupement.regles_courantes()
    for i in range(0, len(notices), batch_size):
        batch = notices[i:i + batch_size]
        docs = [build_document(n, facets_cfg, regles=regles) for n in batch]
        if docs:
            idx.add_documents(docs)
