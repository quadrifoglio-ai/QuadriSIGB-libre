from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from typing import Optional, List
from db import get_db
from auth import get_current_user
from services.localisation_temporaire import sql_localisation_effective
import search_sync
import json
import re

router = APIRouter(prefix="/api/search", tags=["search"])


def _echappe_filtre(valeur: str) -> str:
    """Valeur placée entre guillemets dans un filtre du moteur : la barre oblique inverse d'abord."""
    return str(valeur).replace("\\", "\\\\").replace('"', '\\"')


def get_facets_cfg(conn):
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM search_facets ORDER BY position")
    rows = cur.fetchall()
    cur.close()
    return rows


def get_seuil_reformulation(conn) -> int:
    """Seuil de résultats au-delà duquel l'interface invite à reformuler."""
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle='recherche_seuil_reformulation'")
    r = cur.fetchone()
    cur.close()
    try:
        return int(r[0]) if r and r[0] is not None else 500
    except (TypeError, ValueError):
        return 500


def get_full_notice(conn, notice_id: int):
    """Charge une notice complète (zones + sous-zones + autorités) en 2 requêtes max."""
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM notices WHERE id = %s", (notice_id,))
    notice = cur.fetchone()
    if not notice:
        return None

    # Une seule requête JOIN pour zones + sous-zones
    cur.execute("""
        SELECT z.id AS zone_id, z.code, z.ind1, z.ind2, z.position,
               sz.id AS sz_id, sz.code AS sz_code, sz.valeur, sz.position AS sz_position
        FROM zones z
        LEFT JOIN sous_zones sz ON sz.zone_id = z.id
        WHERE z.notice_id = %s
        ORDER BY z.position, z.id, sz.position
    """, (notice_id,))
    rows = cur.fetchall()

    zones_map = {}
    for r in rows:
        zid = r["zone_id"]
        if zid not in zones_map:
            zones_map[zid] = {
                "id": zid, "code": r["code"], "ind1": r["ind1"],
                "ind2": r["ind2"], "position": r["position"], "sous_zones": [],
            }
        if r["sz_id"]:
            zones_map[zid]["sous_zones"].append({
                "id": r["sz_id"], "code": r["sz_code"],
                "valeur": r["valeur"], "position": r["sz_position"],
            })

    zones = list(zones_map.values())

    # Autorités liées (1 requête)
    zone_ids = [z["id"] for z in zones]
    if zone_ids:
        fmt = ','.join(['%s'] * len(zone_ids))
        cur.execute(f"""
            SELECT zal.zone_id, a.forme_retenue
            FROM zone_autorite_links zal
            JOIN autorites a ON a.id = zal.autorite_id
            WHERE zal.zone_id IN ({fmt})
        """, zone_ids)
        autorite_map = {r["zone_id"]: r["forme_retenue"] for r in cur.fetchall()}
        for z in zones:
            if z["id"] in autorite_map:
                z["autorite_forme_retenue"] = autorite_map[z["id"]]

    notice["zones"] = zones
    cur.close()
    return notice


# ── Recherche ────────────────────────────────────────────────────────────────

@router.get("", summary="Recherche catalogue", description="Recherche full-text via Meilisearch. Supporte les facettes, filtres sur exemplaires (statut, site, type_doc, prêtable, réservable), tri et pagination.")
def search(
    q: str = "",
    type_doc: Optional[str] = None,
    facets: Optional[str] = Query(None, description="key:value,key:value"),
    page: int = 1,
    limit: int = 20,
    conn=Depends(get_db),
):
    # Cette route répond sans compte : le moteur ne plafonne plus une recherche à 1 000 résultats.
    page, limit = max(1, min(page, search_sync.MAX_RESULTATS)), max(1, min(limit, 100))
    facets_cfg = get_facets_cfg(conn)
    active_facets = [f for f in facets_cfg if f["actif"]]
    facet_keys = ["type_doc"] + [f["facet_key"] for f in active_facets]

    # Construire les filtres Meilisearch
    # Seules les facettes configurées servent de clé ; chaque valeur passe échappée.
    filters = []
    if type_doc:
        filters.append(f'type_doc = "{_echappe_filtre(type_doc)}"')
    if facets:
        for pair in facets.split(","):
            if ":" in pair:
                k, v = pair.split(":", 1)
                if k not in facet_keys:
                    raise HTTPException(400, "Facette inconnue")
                filters.append(f'{k} = "{_echappe_filtre(v)}"')

    params = {
        "q": q,
        "facets": facet_keys,
        "limit": limit,
        "offset": (page - 1) * limit,
        "attributesToHighlight": ["_fulltext", "titre", "auteur"],
        "highlightPreTag": "<mark>",
        "highlightPostTag": "</mark>",
    }
    if filters:
        params["filter"] = " AND ".join(filters)

    seuil = get_seuil_reformulation(conn)
    champs = _champs_recherche_simple(conn)
    # La recherche ordinaire lit la graphie ; le son n'intervient qu'en complément, signalé.
    params["attributesToSearchOn"] = champs or (["_fulltext", "titre", "auteur"] + [f["facet_key"] for f in active_facets])
    try:
        index = search_sync.get_index()
        try:
            result = index.search(q, params)
        except Exception:
            # Un index pas encore reconfiguré ignore ces champs : la recherche sert quand même.
            params.pop("attributesToSearchOn", None)
            result = index.search(q, params)
        total = result.get("estimatedTotalHits", 0)
        hits = result.get("hits", [])
        phonetiques = 0
        seuil_phonetique = _seuil_phonetique(conn) if q.strip() else 0
        if seuil_phonetique and total < seuil_phonetique and page == 1:
            complements = _complement_phonetique(index, q, params, {h.get("id") for h in hits})
            hits = hits + complements
            phonetiques = len(complements)
            total += phonetiques
        for h in hits:
            h.pop("_phonetique", None)
            if isinstance(h.get("_formatted"), dict):
                h["_formatted"].pop("_phonetique", None)
        return {
            "hits": hits,
            "total": total,
            "phonetiques": phonetiques,
            "facet_distribution": result.get("facetDistribution", {}),
            "facets_cfg": active_facets,
            "page": page,
            "limit": limit,
            "seuil_reformulation": seuil,
            "invite_reformulation": bool(q) and total >= seuil,
        }
    except Exception as e:
        raise search_sync.moteur_indisponible(e)


def _lire_parametre(conn, cle: str) -> Optional[str]:
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle=%s", (cle,))
    ligne = cur.fetchone()
    cur.close()
    return ligne[0] if ligne else None


def _champs_recherche_simple(conn) -> list:
    """Champs choisis par l'établissement pour la recherche simple ; vide pour tous."""
    brut = _lire_parametre(conn, "recherche_champs_simple") or ""
    return [c.strip() for c in brut.split(",") if c.strip()]


def _seuil_phonetique(conn) -> int:
    if _lire_parametre(conn, "recherche_phonetique_active") == "0":
        return 0
    try:
        return max(1, int(_lire_parametre(conn, "recherche_phonetique_seuil") or 20))
    except ValueError:
        return 20


def _complement_phonetique(index, q: str, params: dict, deja: set) -> list:
    """Notices trouvées par le son des mots, quand la graphie saisie rend trop peu."""
    from services.phonetique import cle_texte
    cle = cle_texte(q)
    if not cle:
        return []
    requete = {**params, "attributesToSearchOn": ["_phonetique"], "matchingStrategy": "all", "offset": 0}
    requete.pop("facets", None)
    requete.pop("attributesToHighlight", None)
    try:
        trouves = index.search(cle, requete).get("hits", [])
    except Exception:
        return []
    sortie = []
    for h in trouves:
        if h.get("id") not in deja:
            h["par_phonetique"] = True
            sortie.append(h)
    return sortie


@router.get("/raccourcis", summary="Raccourcis de zones de la recherche avancée")
def raccourcis_recherche(conn=Depends(get_db)):
    brut = _lire_parametre(conn, "recherche_raccourcis") or ""
    try:
        liste = json.loads(brut) if brut.strip() else []
    except ValueError:
        liste = []
    return liste


# ── Recherche avancée (SQL direct sur zones/sous-zones UNIMARC) ──────────────

class AdvancedCriterion(BaseModel):
    zone: str = ""
    sous_zone: str = ""
    value: str
    operator: str = "contains"  # contains | exact | starts_with | ends_with | pattern | gt | gte | lt | lte
    negate: bool = False        # True = SAUF (NOT)
    # Un critère porte soit sur une zone de notice, soit sur un champ
    # d'exemplaire. Les deux voyagent dans la même liste pour que ET, OU et SAUF
    # les traitent au même rang. L'exclusion arrivait auparavant dans un
    # dictionnaire à part, sous une clé « not_statut » que le constructeur de la
    # requête ne lisait pas : elle restait sans effet sur les exemplaires.
    champ_exemplaire: Optional[str] = None


class ExemplaireFilters(BaseModel):
    """Restrictions posées par le panneau latéral, cumulées par ET.

    La liste suit champ pour champ ce que la page propose : un champ absent
    d'ici est un filtre que l'agent saisit sans effet, le modèle écartant en
    silence ce qu'il ne déclare pas.
    """
    type_doc: Optional[str] = None
    statut: Optional[str] = None
    site_id: Optional[int] = None
    flottant: Optional[bool] = None
    cote: Optional[str] = None
    localisation: Optional[str] = None
    section: Optional[str] = None
    code_barres: Optional[str] = None
    pret_possible: Optional[bool] = None
    reservable: Optional[bool] = None
    thesaurus: Optional[str] = None


class AdvancedSearchBody(BaseModel):
    criteria: List[AdvancedCriterion] = []
    logic: str = "ET"  # ET | OU
    exemplaire_filters: Optional[ExemplaireFilters] = None
    limit: int = 50
    offset: int = 0


# Raccourcis de la syntaxe courte : un nom d'index, les zones UNIMARC qu'il
# recouvre, et la sous-zone commune à ces zones.
#
# Un raccourci nomme un index, jamais une zone : l'auteur figure en 700, en 701
# et en 702 à la fois. Ces zones forment donc un seul critère, que le
# constructeur de la requête réunit par OU. Les écrire en trois critères
# revenait à exiger le même nom dans les trois zones : une notice porte son
# auteur principal en 700, son coauteur en 701 et son traducteur en 702, si bien
# qu'aucune ne répondait et que « auteur=Godard » rendait une page vide.
#
# Le catalogue public tient la même table sous le nom PUBLIC_INDEX, dans
# routers/opac.py : deux index du même nom doivent chercher aux mêmes endroits.
FIELD_SHORTCUTS = {
    "titre": ("200", "a"),
    "auteur": ("700,701,702", "a"),
    "sujet": ("606", "a"),
    "isbn": ("010", "a"),
    "editeur": ("210", "c"),
}

EXEMPLAIRE_FIELDS = {"type_doc", "statut", "site", "flottant", "cote", "localisation", "section", "code_barres", "prix", "date_acquisition", "pret_possible", "reservable", "thesaurus"}

# Valeurs qui valent « oui » pour les champs de l'exemplaire à deux états.
VALEURS_VRAI = ("oui", "o", "1", "true", "yes", "vrai")

# Comparaisons ordonnées, utiles aux dates d'acquisition et aux prix.
COMPARAISONS_SQL = {"gt": ">", "gte": ">=", "lt": "<", "lte": "<="}


def _condition_texte(colonne: str, valeur: str, comparaison=None, contient=False):
    """Rend (fragment SQL, paramètres) pour un champ texte de l'exemplaire.

    L'astérisque devient un motif LIKE, ce qui donne la troncature à gauche, à
    droite ou au milieu. Une comparaison ordonnée l'emporte : elle sert aux
    dates, où la troncature n'aurait pas de sens.
    """
    valeur = str(valeur)
    if comparaison in COMPARAISONS_SQL:
        return f"{colonne} {COMPARAISONS_SQL[comparaison]} %s", [valeur]
    if "*" in valeur:
        return f"{colonne} LIKE %s", [valeur.replace("*", "%")]
    if contient:
        return f"{colonne} LIKE %s", [f"%{valeur}%"]
    return f"{colonne} = %s", [valeur]


def _condition_exemplaire(champ: str, valeur, comparaison=None):
    """Rend (fragment SQL, paramètres, jointure_sites) pour un champ d'exemplaire.

    Le même fragment sert à retenir un exemplaire et à l'écarter : une exclusion
    n'est que la négation de la condition qui l'aurait retenu. Rend None quand le
    champ ne se rapporte pas à l'exemplaire, à charge de l'appelant de l'ignorer.
    `jointure_sites` signale que le fragment lit la table des bibliothèques.
    """
    if valeur is None or valeur == "":
        return None
    if champ in ("type_doc", "statut", "section", "code_barres", "prix", "date_acquisition"):
        fragment, params = _condition_texte(f"e.{champ}", valeur, comparaison)
        return fragment, params, False
    if champ == "cote":
        # L'agent cherche une cote par fragment : celui qui tape « 840 » veut
        # toute la tranche de littérature française, pas la seule cote « 840 ».
        fragment, params = _condition_texte("e.cote", valeur, comparaison, contient=True)
        return fragment, params, False
    if champ == "localisation":
        # Le filtre de localisation retient le rayon d'origine comme l'endroit où
        # le document se trouve aujourd'hui : un lecteur qui choisit « Exposition »
        # veut la vitrine, un agent qui choisit « Magasin » veut aussi les
        # exemplaires qui en sont sortis pour six semaines.
        origine, p1 = _condition_texte("e.localisation", valeur, comparaison)
        effective, p2 = _condition_texte(sql_localisation_effective("e"), valeur, comparaison)
        return f"({origine} OR {effective})", p1 + p2, False
    if champ in ("flottant", "pret_possible", "reservable"):
        etat = valeur if isinstance(valeur, bool) else str(valeur).lower() in VALEURS_VRAI
        return f"e.{champ} = %s", [int(etat)], False
    if champ == "site_id":
        try:
            return "e.site_id = %s", [int(valeur)], False
        except (TypeError, ValueError):
            return None
    if champ in ("site", "site_name"):
        # L'agent désigne une bibliothèque par son identifiant ou par son nom.
        try:
            return "e.site_id = %s", [int(valeur)], False
        except (TypeError, ValueError):
            return "s.nom LIKE %s", [f"%{valeur}%"], True
    if champ == "thesaurus":
        motif = str(valeur).replace("*", "%") if "*" in str(valeur) else f"%{valeur}%"
        return (
            "e.id IN (SELECT et.exemplaire_id FROM exemplaire_thesaurus et "
            "JOIN thesaurus_termes tt ON tt.id = et.terme_id WHERE tt.libelle LIKE %s)",
            [motif], False,
        )
    return None


def _depuis_exemplaires(jointure_sites: bool) -> str:
    """Clause FROM des sous-requêtes qui partent de l'exemplaire."""
    if jointure_sites:
        return "FROM exemplaires e LEFT JOIN sites s ON e.site_id = s.id "
    return "FROM exemplaires e "


def _clauses_filtres_exemplaires(ex_filters):
    """Traduit le dictionnaire de filtres en conditions SQL sur l'exemplaire.

    Ces filtres viennent du panneau latéral ou du catalogue public : ce sont des
    restrictions, et non des critères de recherche. La requête les cumule donc
    toujours par ET, même quand elle combine ses critères par OU. Une clé
    préfixée par `not_` écarte au lieu de retenir.

    Rend (retenues, écartées, jointure_sites), chaque liste portant des couples
    (fragment SQL, paramètres).
    """
    retenues, ecartees = [], []
    jointure_sites = False
    for champ, valeur in (ex_filters or {}).items():
        exclut = champ.startswith("not_")
        condition = _condition_exemplaire(champ[4:] if exclut else champ, valeur)
        if condition is None:
            continue
        fragment, params, besoin_site = condition
        (ecartees if exclut else retenues).append((fragment, params))
        jointure_sites = jointure_sites or besoin_site
    return retenues, ecartees, jointure_sites


def _detect_operator_and_value(raw: str):
    """Detect comparison operator in field=value or field>=value etc.
    Returns (operator, value, negate)."""
    # Check for >=, <=, >, < before =
    for op, op_name in [(">=", "gte"), ("<=", "lte"), (">", "gt"), ("<", "lt")]:
        if op in raw:
            parts = raw.split(op, 1)
            return parts[0].strip(), op_name, parts[1].strip().strip('"').strip("'"), False
    # Standard =
    if "=" in raw:
        parts = raw.split("=", 1)
        return parts[0].strip(), None, parts[1].strip().strip('"').strip("'"), False
    return None, None, raw.strip(), False


def _value_to_operator(value: str, explicit_op: str = None) -> tuple:
    """Handle truncation wildcards * in value. Returns (operator, clean_value).
    Explicit_op (gt/gte/lt/lte) takes precedence."""
    if explicit_op:
        return explicit_op, value
    if not value:
        return "contains", value
    has_left = value.startswith("*")
    has_right = value.endswith("*")
    clean = value.strip("*")
    if has_left and has_right:
        return "contains", clean
    if has_right and not has_left:
        return "starts_with", clean
    if has_left and not has_right:
        return "ends_with", clean
    if "*" in clean:
        # Internal wildcard: convert to SQL LIKE pattern
        return "pattern", value.replace("*", "%")
    return "contains", value


def _parse_query_string(q: str):
    """Parse query string like '700a=Godard ET type_doc=DVD SAUF statut=perdue'.
    Supports: troncature *, opérateurs ET/OU/SAUF, comparaisons >=<= pour dates.

    Rend (critères, logique). Les champs d'exemplaire donnent des critères
    comme les zones de notice : c'est ce qui permet à SAUF, à OU et à la
    troncature de porter sur les uns comme sur les autres.
    """
    if not q or not q.strip():
        return [], "ET"

    text = q.strip()

    # Split by boolean operators (ET/OU/SAUF/AND/OR/NOT, case insensitive)
    token_pattern = re.compile(r'\s+(ET|OU|SAUF|AND|OR|NOT)\s+', re.IGNORECASE)
    parts = token_pattern.split(text)

    # Determine global logic (first operator found that's ET or OU)
    logic = "ET"
    terms_with_op = []  # [(term, negate)]
    current_negate = False

    for i, part in enumerate(parts):
        if i % 2 == 0:  # term
            terms_with_op.append((part.strip(), current_negate))
            current_negate = False
        else:  # operator
            upper = part.upper()
            if upper in ("OU", "OR"):
                logic = "OU"
            elif upper in ("SAUF", "NOT"):
                current_negate = True

    criteria = []

    for term, negate in terms_with_op:
        if not term:
            continue

        # Detect operator (>=, <=, >, <, =)
        key, explicit_op, value, _ = _detect_operator_and_value(term)

        if key is None:
            # Plain word: fulltext search
            op, clean_val = _value_to_operator(term)
            criteria.append(AdvancedCriterion(zone="*", sous_zone="*", value=clean_val, operator=op, negate=negate))
            continue

        key = key.lower()
        if not value:
            continue

        # Critère portant sur l'exemplaire. La valeur reste brute : la troncature
        # et la conversion des états à deux valeurs se font au moment de bâtir
        # la condition, pour que l'exclusion en profite comme l'inclusion.
        if key in EXEMPLAIRE_FIELDS:
            criteria.append(AdvancedCriterion(
                champ_exemplaire=key, value=value,
                operator=explicit_op or "contains", negate=negate,
            ))
            continue

        # Determine operator from value wildcards or explicit comparison
        op, clean_val = _value_to_operator(value, explicit_op)

        # Raccourci : un seul critère, quel que soit le nombre de zones visées.
        # La négation en dépend autant que l'inclusion : « SAUF auteur=Godard »
        # doit écarter la notice qui porte le nom dans l'une quelconque des
        # zones du groupe, et non celle qui le porte dans toutes.
        if key in FIELD_SHORTCUTS:
            zones, sous_zone = FIELD_SHORTCUTS[key]
            criteria.append(AdvancedCriterion(zone=zones, sous_zone=sous_zone,
                                              value=clean_val, operator=op, negate=negate))
            continue

        # UNIMARC field syntax: XXXy (e.g. 700a, 210d)
        unimarc_match = re.match(r'^(\d{3})([a-z0-9])$', key)
        if unimarc_match:
            criteria.append(AdvancedCriterion(
                zone=unimarc_match.group(1), sous_zone=unimarc_match.group(2),
                value=clean_val, operator=op, negate=negate
            ))
            continue

        # Unknown key: treat as zone search
        criteria.append(AdvancedCriterion(zone=key, sous_zone="a", value=clean_val, operator=op, negate=negate))

    return criteria, logic


def _resume_criteres(criteria):
    """Rend le résumé de la requête, tel que la page l'affiche en pastilles.

    L'exclusion porte son propre type : la pastille doit dire « SAUF », faute de
    quoi l'agent lit un critère écarté comme un critère retenu.
    """
    resume = []
    for c in criteria:
        if c.champ_exemplaire:
            resume.append({"field": c.champ_exemplaire, "value": str(c.value),
                           "type": "exemplaire_exclusion" if c.negate else "exemplaire_filter"})
        else:
            resume.append({"zone": c.zone, "sous_zone": c.sous_zone, "value": c.value,
                           "type": "zone_exclusion" if c.negate else "zone"})
    return resume


def _build_advanced_query(criteria, logic, ex_filters, limit, offset, conn, statut_notice=None):
    """Build and execute the advanced search SQL query.

    `statut_notice` restreint la recherche à un statut de notice : le catalogue
    public ne doit jamais laisser remonter un brouillon de catalogage, alors que
    l'interface professionnelle travaille sur tout ce qui n'est pas supprimé.
    """
    cur = conn.cursor(dictionary=True)

    if not criteria and not ex_filters:
        return [], 0

    et = logic.upper() in ("ET", "AND")
    criteres_notice = [c for c in criteria if not c.champ_exemplaire]
    criteres_exemplaire = [c for c in criteria if c.champ_exemplaire]

    # Build notice subqueries for each criterion
    # Les paramètres restent attachés à leur critère : la combinaison ci-dessous
    # remonte les exclusions après les inclusions, et un ordre global figé ici
    # décalerait les valeurs par rapport à leurs emplacements dans le SQL final.
    notice_subqueries = []

    for i, c in enumerate(criteres_notice):
        all_params = []
        if c.zone == "*":
            sq = (
                "SELECT DISTINCT z.notice_id FROM zones z "
                "JOIN sous_zones sz ON sz.zone_id = z.id "
                "WHERE sz.valeur LIKE %s"
            )
            all_params.append(f"%{c.value}%")
        else:
            # Un index nommé recouvre parfois plusieurs zones : un auteur se trouve en
            # 700, 701 ou 702, un indice de classification en 676 ou 686. Les codes
            # séparés par une virgule sont donc interrogés ensemble, sans quoi la
            # combinaison ET exigerait la même valeur dans chacune de ces zones.
            codes = [z.strip() for z in c.zone.split(",") if z.strip()]
            if len(codes) > 1:
                placeholders = ",".join(["%s"] * len(codes))
                sq = (
                    "SELECT DISTINCT z.notice_id FROM zones z "
                    "JOIN sous_zones sz ON sz.zone_id = z.id "
                    f"WHERE z.code IN ({placeholders}) AND sz.code = %s"
                )
                all_params.extend(codes + [c.sous_zone])
            else:
                sq = (
                    "SELECT DISTINCT z.notice_id FROM zones z "
                    "JOIN sous_zones sz ON sz.zone_id = z.id "
                    "WHERE z.code = %s AND sz.code = %s"
                )
                all_params.extend([c.zone, c.sous_zone])

            if c.operator == "exact":
                sq += " AND sz.valeur = %s"
                all_params.append(c.value)
            elif c.operator == "starts_with":
                sq += " AND sz.valeur LIKE %s"
                all_params.append(f"{c.value}%")
            elif c.operator == "ends_with":
                sq += " AND sz.valeur LIKE %s"
                all_params.append(f"%{c.value}")
            elif c.operator == "pattern":
                sq += " AND sz.valeur LIKE %s"
                all_params.append(c.value)
            elif c.operator == "gt":
                sq += " AND sz.valeur > %s"
                all_params.append(c.value)
            elif c.operator == "gte":
                sq += " AND sz.valeur >= %s"
                all_params.append(c.value)
            elif c.operator == "lt":
                sq += " AND sz.valeur < %s"
                all_params.append(c.value)
            elif c.operator == "lte":
                sq += " AND sz.valeur <= %s"
                all_params.append(c.value)
            else:  # contains
                sq += " AND sz.valeur LIKE %s"
                all_params.append(f"%{c.value}%")

        notice_subqueries.append((f"({sq})", all_params, c.negate))

    # ── Critères portant sur l'exemplaire ────────────────────────────────────
    # Ils donnent eux aussi une liste de notices, et entrent dans la combinaison
    # au même rang que les zones : un OU réunit alors les deux familles, là où
    # l'ancien code les croisait toujours par ET.
    retenus, ecartes, jointure_criteres = [], [], False
    for c in criteres_exemplaire:
        comparaison = c.operator if c.operator in COMPARAISONS_SQL else None
        condition = _condition_exemplaire(c.champ_exemplaire, c.value, comparaison)
        if condition is None:
            continue
        fragment, params, besoin_site = condition
        (ecartes if c.negate else retenus).append((fragment, params))
        jointure_criteres = jointure_criteres or besoin_site

    filtres_retenus, filtres_ecartes, jointure_filtres = _clauses_filtres_exemplaires(ex_filters)
    ecartes += filtres_ecartes

    if retenus:
        # L'opérateur de la requête combine les conditions retenues, qui portent
        # toutes sur un seul et même exemplaire : « type_doc=DVD ET
        # statut=disponible » cherche un DVD disponible, non une notice qui
        # possède un DVD d'un côté et un exemplaire disponible de l'autre.
        jonction = " AND " if et else " OR "
        conditions = jonction.join(f"({f})" for f, _p in retenus)
        params_retenus = [v for _f, p in retenus for v in p]
        notice_subqueries.append((
            f"(SELECT DISTINCT e.notice_id {_depuis_exemplaires(jointure_criteres)}"
            f"WHERE {conditions})",
            params_retenus, False,
        ))

    # ── Exclusions portant sur l'exemplaire ──────────────────────────────────
    # Sémantique retenue : l'exclusion vise l'exemplaire, non le titre. Une
    # notice qui porte trois exemplaires dont un seul est désherbé reste dans le
    # résultat, puisque deux exemplaires restent en rayon ; seuls les exemplaires
    # visés disparaissent de la ligne de résultat. La notice ne sort donc du
    # résultat que si TOUS ses exemplaires portent la valeur exclue. Une notice
    # sans aucun exemplaire reste elle aussi : elle ne porte pas la valeur.
    masque_sql, masque_params = None, []
    if ecartes:
        masque_sql = " OR ".join(f"({f})" for f, _p in ecartes)
        masque_params = [v for _f, p in ecartes for v in p]

    # Combine criteria with logic (handle negate = SAUF)
    all_params = []
    if notice_subqueries:
        positive = [(sq, p) for sq, p, neg in notice_subqueries if not neg]
        negative = [(sq, p) for sq, p, neg in notice_subqueries if neg]

        if positive:
            if et:
                combined = positive[0][0]
                for sq, _p in positive[1:]:
                    combined = f"SELECT notice_id FROM ({combined}) AS prev WHERE notice_id IN ({sq})"
                notice_id_query = combined
            else:
                notice_id_query = " UNION ".join(sq for sq, _p in positive)
            for _sq, p in positive:
                all_params.extend(p)
        else:
            notice_id_query = "SELECT id AS notice_id FROM notices WHERE statut != 'supprime'"

        # Apply SAUF (NOT IN) for negated criteria
        for sq, p in negative:
            notice_id_query = f"SELECT notice_id FROM ({notice_id_query}) AS pos WHERE notice_id NOT IN ({sq})"
            all_params.extend(p)
    else:
        notice_id_query = None

    # Build main query
    statut_clause = "n.statut = %s" if statut_notice else "n.statut != 'supprime'"
    statut_params = [statut_notice] if statut_notice else []

    select = (
        "SELECT n.id, n.type_doc AS notice_type_doc, n.statut AS notice_statut, "
        "sz_titre.valeur AS titre, sz_auteur.valeur AS auteur "
    )
    from_clause = (
        "FROM notices n "
        "LEFT JOIN zones z_titre ON z_titre.notice_id = n.id AND z_titre.code = '200' "
        "LEFT JOIN sous_zones sz_titre ON sz_titre.zone_id = z_titre.id AND sz_titre.code = 'a' "
        "LEFT JOIN zones z_auteur ON z_auteur.notice_id = n.id AND z_auteur.code = '700' "
        "LEFT JOIN sous_zones sz_auteur ON sz_auteur.zone_id = z_auteur.id AND sz_auteur.code = 'a' "
    )

    where_parts = [statut_clause]
    where_params = list(statut_params)

    if notice_id_query:
        where_parts.append(f"n.id IN ({notice_id_query})")
        where_params.extend(all_params)

    if filtres_retenus:
        # Les filtres du panneau et ceux du catalogue public restreignent le
        # résultat sans jamais entrer dans le OU de la requête, et ils portent
        # sur un même exemplaire.
        conditions = " AND ".join(f"({f})" for f, _p in filtres_retenus)
        where_parts.append(
            f"n.id IN (SELECT DISTINCT e.notice_id {_depuis_exemplaires(jointure_filtres)}"
            f"WHERE {conditions})"
        )
        where_params.extend(v for _f, p in filtres_retenus for v in p)

    if masque_sql:
        # La notice ne tombe que si l'exclusion emporte tous ses exemplaires :
        # le compte des exemplaires visés égale alors le compte total.
        where_parts.append(
            f"n.id NOT IN (SELECT e.notice_id {_depuis_exemplaires(jointure_criteres or jointure_filtres)}"
            f"GROUP BY e.notice_id "
            f"HAVING SUM(CASE WHEN {masque_sql} THEN 1 ELSE 0 END) = COUNT(*))"
        )
        where_params.extend(masque_params)

    where_clause = "WHERE " + " AND ".join(where_parts)

    count_sql = f"SELECT COUNT(DISTINCT n.id) AS total {from_clause} {where_clause}"
    cur.execute(count_sql, where_params)
    total = cur.fetchone()["total"]

    sql = f"{select} {from_clause} {where_clause} GROUP BY n.id ORDER BY n.id DESC LIMIT %s OFFSET %s"
    cur.execute(sql, where_params + [limit, offset])
    rows = cur.fetchall()

    # Enrich each notice with exemplaire count and details
    # L'exclusion vise l'exemplaire : la ligne de résultat ne montre que ceux qui
    # restent. Sans cette clause, une recherche « SAUF statut=desherbee »
    # afficherait sous la notice l'exemplaire même qu'elle vient d'écarter.
    # COALESCE tranche le cas où la condition rend NULL, faute de valeur dans la
    # colonne : l'exemplaire est alors gardé, car rien ne prouve qu'il est visé.
    masque_affichage = f" AND NOT COALESCE({masque_sql}, FALSE)" if masque_sql else ""

    hits = []
    for row in rows:
        nid = row["id"]
        # `localisation` rend l'endroit où le document se trouve aujourd'hui : un
        # exemplaire parti en vitrine ne s'annonce pas à son rayon d'origine. La
        # localisation permanente reste accessible à côté, pour la gestion.
        cur.execute(
            f"SELECT e.id, e.code_barres, e.statut, e.type_doc, e.flottant, e.section, "
            f"{sql_localisation_effective('e')} AS localisation, "
            f"e.localisation AS localisation_permanente, "
            f"e.localisation_temporaire, e.localisation_temporaire_fin, "
            f"e.cote, e.cote_type, "
            f"e.zone_locale_1, e.zone_locale_2, e.zone_locale_3, s.nom AS site "
            f"FROM exemplaires e LEFT JOIN sites s ON e.site_id = s.id "
            f"WHERE e.notice_id = %s{masque_affichage} ORDER BY e.code_barres",
            tuple([nid] + masque_params)
        )
        exemplaires = cur.fetchall()
        for ex in exemplaires:
            ex["flottant"] = bool(ex.get("flottant"))
            if ex.get("localisation_temporaire_fin"):
                ex["localisation_temporaire_fin"] = str(ex["localisation_temporaire_fin"])

        hits.append({
            "id": nid,
            "titre": row.get("titre") or "Sans titre",
            "auteur": row.get("auteur") or "",
            "type_doc": row.get("notice_type_doc") or "",
            "exemplaires": exemplaires,
            "nb_exemplaires": len(exemplaires),
        })

    cur.close()
    return hits, total


@router.post("/advanced")
def advanced_search_post(
    body: AdvancedSearchBody,
    conn=Depends(get_db),
    _=Depends(get_current_user),
):
    """Recherche avancee par zones/sous-zones UNIMARC avec filtres exemplaires."""
    # Le panneau latéral envoie tous les champs déclarés par le modèle : les
    # recopier un à un laissait de côté ceux qu'on ajoutait à la page, et le
    # filtre saisi restait sans effet.
    ex_filters = {}
    if body.exemplaire_filters:
        ex_filters = {k: v for k, v in body.exemplaire_filters.model_dump().items() if v is not None}

    hits, total = _build_advanced_query(
        body.criteria, body.logic, ex_filters, body.limit, body.offset, conn
    )

    query_parsed = _resume_criteres(body.criteria)
    for k, v in ex_filters.items():
        query_parsed.append({"field": k, "value": str(v), "type": "exemplaire_filter"})

    return {"hits": hits, "total": total, "query_parsed": query_parsed}


@router.get("/advanced")
def advanced_search_get(
    q: str = "",
    limit: int = 50,
    offset: int = 0,
    conn=Depends(get_db),
    _=Depends(get_current_user),
):
    """Recherche avancee via syntaxe textuelle (ex: 700a=Godard ET type_doc=DVD)."""
    criteria, logic = _parse_query_string(q)

    hits, total = _build_advanced_query(criteria, logic, {}, limit, offset, conn)

    query_parsed = _resume_criteres(criteria)
    seuil = get_seuil_reformulation(conn)
    return {"hits": hits, "total": total, "query_parsed": query_parsed,
            "seuil_reformulation": seuil,
            "invite_reformulation": bool(q) and total >= seuil}


# ── Config facettes ────────────────────────────────────────────────────────────

@router.get("/facets")
def list_facets(conn=Depends(get_db)):
    return get_facets_cfg(conn)


class FacetIn(BaseModel):
    zone_code: str
    sous_zone_code: str
    label: str
    facet_key: str
    position: int = 0
    actif: bool = True


@router.post("/facets", status_code=201)
def create_facet(data: FacetIn, conn=Depends(get_db)):
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO search_facets (zone_code, sous_zone_code, label, facet_key, position, actif) VALUES (%s,%s,%s,%s,%s,%s)",
        (data.zone_code, data.sous_zone_code, data.label, data.facet_key, data.position, int(data.actif))
    )
    conn.commit()
    cur.close()
    _reconfigure(conn)
    return {"ok": True}


@router.put("/facets/{facet_id}")
def update_facet(facet_id: int, data: FacetIn, conn=Depends(get_db)):
    cur = conn.cursor()
    cur.execute(
        "UPDATE search_facets SET zone_code=%s, sous_zone_code=%s, label=%s, facet_key=%s, position=%s, actif=%s WHERE id=%s",
        (data.zone_code, data.sous_zone_code, data.label, data.facet_key, data.position, int(data.actif), facet_id)
    )
    conn.commit()
    cur.close()
    _reconfigure(conn)
    return {"ok": True}


@router.delete("/facets/{facet_id}")
def delete_facet(facet_id: int, conn=Depends(get_db)):
    cur = conn.cursor()
    cur.execute("DELETE FROM search_facets WHERE id=%s", (facet_id,))
    conn.commit()
    cur.close()
    return {"ok": True}


@router.get("/semantic", summary="Recherche sémantique",
    description="Recherche par similarité vectorielle. Comprend l'intention de la requête, pas seulement les mots-clés.")
def semantic_search_endpoint(
    q: str = "",
    limit: int = Query(10, le=50),
    conn=Depends(get_db),
    user=Depends(get_current_user),
):
    import semantic_search
    from services import preferences_agent

    # L'agent qui a éteint les suggestions dans ses préférences ne doit pas
    # seulement cesser de les voir : le modèle ne doit plus travailler pour lui.
    # La garde est donc ici, avant le calcul, et pas dans l'affichage.
    if not preferences_agent.autorise(conn, user, "suggestions"):
        return {"hits": [], "total": 0, "desactive_par_agent": True}

    if not semantic_search.is_available() or not q or len(q.strip()) < 3:
        return {"hits": [], "total": 0}

    results = semantic_search.search(q, top_k=limit)
    # Filtrer les résultats sous le seuil de pertinence
    results = [r for r in results if r["score"] >= 0.60]
    if not results:
        return {"hits": [], "total": 0}

    # Enrichir avec titre/auteur depuis la DB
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
        WHERE n.id IN ({fmt})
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


@router.post("/semantic/reindex", summary="Réindexation sémantique complète",
    description="Recalcule les embeddings de toutes les notices. Peut prendre plusieurs minutes.")
def reindex_semantic(conn=Depends(get_db), _=Depends(get_current_user)):
    import semantic_search
    if not semantic_search.is_available():
        raise HTTPException(503, "Recherche sémantique non disponible (sentence-transformers non installé)")
    count = semantic_search.reindex_all(conn)
    return {"ok": True, "indexed": count}


@router.post("/reindex")
def reindex(conn=Depends(get_db)):
    """Réindexation complète par lots de 500 (scalable jusqu'à 150 000+ notices)."""
    facets_cfg = get_facets_cfg(conn)
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT id FROM notices WHERE statut != 'supprime'")
    ids = [r["id"] for r in cur.fetchall()]
    cur.close()

    search_sync.configure_index(facets_cfg)
    idx = search_sync.get_index()
    batch_size = 500
    total = 0
    for i in range(0, len(ids), batch_size):
        batch_ids = ids[i:i + batch_size]
        notices = [get_full_notice(conn, nid) for nid in batch_ids]
        notices = [n for n in notices if n]
        docs = [search_sync.build_document(n, facets_cfg) for n in notices]
        if docs:
            idx.add_documents(docs)
        total += len(docs)

    return {"ok": True, "indexed": total}


@router.post("/reindex-oeuvres", summary="(Re)génère les entités Œuvre et les liens manifestation→œuvre",
    description="Crée/met à jour les autorités Œuvre (Titre uniforme) et la table notice_oeuvre. À relancer après une reprise ou un import massif.")
def reindex_oeuvres(conn=Depends(get_db)):
    from services import oeuvres
    return oeuvres.backfill(conn)


@router.post("/vues-analyse", summary="(Re)crée les vues analytiques (couche décisionnelle ouverte)",
    description="Crée/met à jour les vues SQL étiquetées (UNIMARC aplati en clair) exploitables par un outil de BI tiers en lecture seule. À relancer après une évolution de schéma.")
def recreer_vues_analyse(conn=Depends(get_db)):
    from services.analytics_views import create_views
    return {"vues": create_views(conn)}


def _reconfigure(conn):
    facets_cfg = get_facets_cfg(conn)
    try:
        search_sync.configure_index(facets_cfg)
    except Exception:
        pass


@router.get("/index-status/{notice_id}", summary="Diagnostic d'indexation d'une notice",
    description="Détail complet de ce qui est indexé pour une notice : document Meilisearch + embedding sémantique.")
def index_status(notice_id: int, conn=Depends(get_db)):
    """Diagnostic d'indexation : Meilisearch + sémantique."""
    result: dict = {"notice_id": notice_id}

    # Meilisearch
    try:
        idx = search_sync.get_index()
        doc = idx.get_document(notice_id)
        # Convertir l'objet Meilisearch en dict
        meili_doc = dict(doc) if hasattr(doc, '__dict__') else doc
        result["meilisearch"] = {"indexed": True, "document": meili_doc}
    except Exception:
        result["meilisearch"] = {"indexed": False, "document": None}

    # Sémantique
    try:
        import semantic_search
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT text_hash, updated_at FROM notice_embeddings WHERE notice_id = %s", (notice_id,))
        row = cur.fetchone()
        cur.close()

        if row:
            # Reconstituer le texte source pour montrer ce qui est vectorisé
            notice = get_full_notice(conn, notice_id)
            source_text = semantic_search.build_text(notice) if notice else ""
            result["semantic"] = {
                "indexed": True,
                "source_text": source_text,
                "text_hash": row["text_hash"],
                "updated_at": str(row["updated_at"]),
            }
        else:
            result["semantic"] = {"indexed": False, "source_text": None}
    except Exception:
        result["semantic"] = {"indexed": False, "source_text": None}

    return result


@router.post("/reindex/{notice_id}")
def reindex_single(notice_id: int, conn=Depends(get_db)):
    """Réindexe une seule notice."""
    facets_cfg = get_facets_cfg(conn)
    notice = get_full_notice(conn, notice_id)
    if not notice:
        raise HTTPException(404, "Notice introuvable")
    doc = search_sync.build_document(notice, facets_cfg)
    idx = search_sync.get_index()
    idx.add_documents([doc])
    return {"ok": True, "notice_id": notice_id}
