"""Index central : ingestion, moteur de recherche, filtre d'accès.

L'index vit dans un index de recherche distinct du catalogue local. Les deux sont
interrogés d'un même geste par l'interface publique, mais restent séparés : le
catalogue décrit ce que la bibliothèque possède, l'index décrit ce qui existe.
Les mélanger dans un même index rendrait impossible de dire au lecteur d'où vient
un résultat, et une réingestion de plusieurs centaines de millions de références
mettrait le catalogue en péril.

**L'ingestion reprend là où elle s'est arrêtée.** Un corpus de cette taille ne
s'ingère pas en une fois. Chaque lot avance un point de reprise conservé en base ;
une interruption, une coupure réseau ou un redémarrage ne font perdre que le lot
en cours. Sans cela, la moindre interruption imposerait de tout recommencer.

**Un chantier par périmètre et par source.** Les cinq sources ouvertes avancent
chacune à son rythme, avec sa syntaxe de filtre et sa façon de paginer. Un
chantier tient donc un point de reprise par source : « sciences » sur HAL peut
être terminé quand « sciences » sur OpenAlex en est au dixième du corpus. Les
chantiers OpenAlex ouverts avant l'arrivée des quatre autres sources gardent leur
nom d'origine en base et poursuivent leur descente sans repartir de zéro.

**Une publication, un document.** Le même article arrive par OpenAlex, par
Crossref et par HAL. Chaque lot passe donc par un rapprochement : la clé de
dédoublonnage désigne les notices déjà indexées, la table des poids tranche les
champs renseignés des deux côtés, et la notice existante garde son adresse
pérenne. Une deuxième source enrichit, elle ne duplique pas.

**Le filtre d'accès n'est pas dans l'index.** Savoir si le lecteur peut lire un
article dépend des bouquets souscrits, qui changent tous les jours. Le stocker
dans l'index obligerait à le réécrire à chaque changement d'abonnement. Il est
donc calculé à la lecture, en rapprochant l'identifiant de revue du résultat des
titres accessibles.
"""

from __future__ import annotations

from datetime import date

from db import get_db_connection
from services import index_central as ic
from services import index_central_moissons as moissons
from services import index_central_moteurs as moteurs

SOURCES_MOISSONNABLES = moissons.SOURCES_MOISSONNABLES

# Valeur acceptée par l'écran d'administration pour lancer les cinq sources en une
# fois, chacune gardant son propre point de reprise.
TOUTES = "toutes"

# Le vocabulaire des facettes et la traduction de ce que l'écran renvoie vivent
# dans le module sans dépendance : ils sont repris ici pour que les appelants
# n'aient pas à savoir où ils sont écrits.
FACETTES = ic.FACETTES
TRIABLES = ic.TRIABLES
filtres_depuis_facettes = ic.filtres_depuis_facettes


def configurer():
    """Crée et règle l'index sur le moteur actif. Idempotent."""
    return moteurs.moteur().configurer()


# ── Ingestion ─────────────────────────────────────────────────────────────────

# Séparateur entre le périmètre d'un chantier et la source qu'il moissonne, dans
# le nom sous lequel le point de reprise est rangé en base.
SEPARATEUR_SOURCE = "__"


def _cle_chantier(chantier: str, source: str) -> str:
    """Nom sous lequel le point de reprise d'un chantier est rangé en base.

    Les chantiers OpenAlex gardent le nom d'origine, sans suffixe. C'est ce qui
    permet à un chantier ouvert avant l'arrivée des quatre autres sources de
    retrouver son point de reprise et de poursuivre sa descente du corpus au lieu
    de le reprendre au début.
    """
    return chantier if source == "openalex" else f"{chantier}{SEPARATEUR_SOURCE}{source}"


def _lire_cle_chantier(cle: str) -> tuple[str, str]:
    """Périmètre et source d'un nom rangé en base, lecture inverse de la précédente."""
    perimetre, _, source = cle.rpartition(SEPARATEUR_SOURCE)
    if perimetre and source in SOURCES_MOISSONNABLES:
        return perimetre, source
    return cle, "openalex"


def _motif_like(prefixe: str) -> str:
    """Motif SQL où le souligné reste un caractère et non un joker.

    Le nom des paramètres en compte plusieurs, et le séparateur de source en met
    deux d'affilée : sans échappement, effacer « general » emporterait aussi
    « generalites ».
    """
    return prefixe.replace("\\", "\\\\").replace("_", "\\_").replace("%", "\\%")


def _point_de_reprise(conn, chantier: str) -> str:
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle = %s",
                (f"index_central_curseur_{chantier}",))
    row = cur.fetchone()
    cur.close()
    return (row[0] if row else "") or "*"


def _deja_ingerees(conn, chantier: str) -> int:
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM parametres_globaux WHERE cle = %s",
                (f"index_central_ingerees_{chantier}",))
    row = cur.fetchone()
    cur.close()
    return int(row[0]) if row and str(row[0]).isdigit() else 0


def _enregistrer_reprise(conn, chantier: str, curseur: str, ingerees: int):
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO parametres_globaux (cle, valeur, description) VALUES (%s,%s,%s) "
        "ON DUPLICATE KEY UPDATE valeur = VALUES(valeur)",
        (f"index_central_curseur_{chantier}", curseur or "",
         f"Index central — point de reprise du chantier « {chantier} »"))
    cur.execute(
        "INSERT INTO parametres_globaux (cle, valeur, description) VALUES (%s,%s,%s) "
        "ON DUPLICATE KEY UPDATE valeur = VALUES(valeur)",
        (f"index_central_ingerees_{chantier}", str(ingerees),
         f"Index central — références ingérées pour « {chantier} »"))
    conn.commit()
    cur.close()


# Les deux moteurs appliquent une écriture en tâche de fond. Interroger l'index
# juste après y avoir écrit rendrait donc un état en retard d'un lot, et la
# deuxième source d'un même passage écraserait la fusion de la première au lieu de
# l'enrichir. Le passage garde en mémoire ce qu'il vient d'écrire, ce qui rend le
# rapprochement juste sans rien devoir à la vitesse du moteur. Le plafond borne
# cette mémoire : un passage de deux cents lots ne doit pas retenir quarante mille
# documents dans une instance qui tourne avec un plafond de mémoire.
PLAFOND_MEMOIRE_PASSAGE = 20000


def rapprocher(documents: list[dict], memoire: dict | None = None) -> tuple[list[dict], int]:
    """Fusionne un lot sur lui-même puis sur ce que l'index porte déjà.

    Une même publication arrive par OpenAlex, par Crossref et par HAL. Écrire
    trois documents donnerait trois résultats pour un seul article, et le lecteur
    croirait à trois publications. Le rapprochement passe par la clé de
    dédoublonnage : identifiant d'objet numérique, à défaut identifiant PubMed, à
    défaut titre et année.

    La notice déjà indexée garde son adresse pérenne et reçoit ce que la nouvelle
    source apporte, la table des poids tranchant les champs renseignés des deux
    côtés. Une source légère comble donc les vides d'une source lourde sans jamais
    écraser ce qu'elle a écrit.

    « memoire » porte ce que le passage en cours a déjà écrit, et prend le pas sur
    l'index : c'est ce qui permet aux cinq sources d'un même lancement de
    s'enrichir l'une l'autre sans attendre que le moteur ait rafraîchi. Elle est
    complétée au passage.

    Renvoie les documents à écrire et le nombre de notices rattachées à une
    référence déjà connue.
    """
    par_cle: dict[str, dict] = {}
    for d in documents:
        cle = d.get("cle") or ic.cle_dedoublonnage(d)
        d["cle"] = cle
        par_cle[cle] = ic.fusionner(par_cle[cle], d) if cle in par_cle else d

    deja_ecrits = memoire if memoire is not None else {}
    a_demander = [c for c in par_cle if c not in deja_ecrits]
    existants = moteurs.moteur().retrouver_par_cles(a_demander) if a_demander else {}

    rapprochees = 0
    sortie = []
    for cle, nouveau in par_cle.items():
        ancien = deja_ecrits.get(cle) or existants.get(cle)
        if ancien:
            entree = ancien.get("indexe_le")
            nouveau = ic.fusionner(dict(ancien), nouveau)
            # La date d'entrée dans l'index est celle de la première venue. Une
            # référence connue depuis trois ans ne redevient pas une nouveauté
            # parce qu'une deuxième source vient de la confirmer : la veille du
            # lecteur signalerait alors le fonds entier à chaque moisson.
            if entree:
                nouveau["indexe_le"] = entree
            nouveau["cle"] = cle
            rapprochees += 1
        if memoire is not None and len(memoire) < PLAFOND_MEMOIRE_PASSAGE:
            memoire[cle] = nouveau
        sortie.append(nouveau)
    return sortie, rapprochees


def _ingerer_une_source(conn, chantier: str, source: str, *, filtre: str, lots: int,
                        par_lot: int, courriel: str, memoire: dict | None = None) -> dict:
    """Ingère quelques lots d'une seule source, à partir de son point de reprise."""
    nom = _cle_chantier(chantier, source)
    curseur = _point_de_reprise(conn, nom)
    deja = _deja_ingerees(conn, nom)
    moissonner, normaliser = moissons.MOISSONNEURS[source]

    ingerees = ecartees = rapprochees = 0
    total_source = None
    note = motif = ""
    entree = int(date.today().strftime("%Y%m%d"))

    for _ in range(max(1, lots)):
        if not curseur:
            break                         # le chantier est terminé sur cette source
        try:
            lot = moissonner(curseur=curseur, par_lot=par_lot, filtre=filtre,
                             courriel=courriel)
        except moissons.ErreurMoisson as e:
            # Panne durable de la source. Le point de reprise atteint jusqu'ici est
            # enregistré juste après la boucle et le motif remonte dans le compte
            # rendu : le chantier repartira d'ici même, sans rien perdre ni rien
            # réingérer.
            motif = str(e)
            break

        documents = []
        for notice in lot.get("notices") or []:
            d = normaliser(notice)
            if d is None:
                ecartees += 1
                continue
            # Date d'entrée dans l'index, et non date de publication : c'est
            # elle qui dit ce qui est nouveau POUR LA BIBLIOTHÈQUE, et donc ce
            # qu'une veille doit signaler. Un article de 2019 moissonné
            # aujourd'hui est une nouveauté pour le lecteur qui veille.
            # Écrite en entier AAAAMMJJ : les deux moteurs comparent un nombre
            # de la même façon, ce qui n'est pas vrai des formats de date.
            d["indexe_le"] = entree
            documents.append(d)

        if documents:
            documents, rattachees = rapprocher(documents, memoire)
            rapprochees += rattachees
            ingerees += moteurs.moteur().indexer(documents)

        total_source = lot.get("total") if lot.get("total") is not None else total_source
        note = lot.get("note") or note
        curseur = lot.get("curseur") or ""
        if not (lot.get("notices") or []):
            break

    _enregistrer_reprise(conn, nom, curseur, deja + ingerees)
    return {"source": source, "libelle_source": ic.SOURCES[source]["libelle"],
            "chantier": chantier, "ingerees": ingerees, "ecartees": ecartees,
            "rapprochees": rapprochees, "cumul": deja + ingerees,
            "total_source": total_source, "termine": not curseur,
            "point_de_reprise": bool(curseur), "note": note, "erreur": motif}


def ingerer(chantier: str = "general", filtre: str = "", lots: int = 5,
            par_lot: int = 200, courriel: str = "", source: str = "openalex",
            filtres: dict | None = None) -> dict:
    """Ingère un ou plusieurs lots, en reprenant au dernier point de reprise.

    « chantier » nomme un périmètre d'ingestion : on peut en tenir plusieurs en
    parallèle, par exemple un par discipline de l'établissement, chacun avec son
    propre point de reprise et son propre filtre.

    « source » désigne l'une des cinq sources ouvertes, ou « toutes » pour les
    passer l'une après l'autre. Chaque source garde son point de reprise dans son
    coin : lancer les cinq revient à lancer cinq chantiers du même périmètre.

    « filtre » vaut pour la source désignée et emploie la syntaxe de celle-ci.
    Comme aucune des cinq interfaces ne partage la syntaxe d'une autre, une
    ingestion qui vise « toutes » ne reprend pas ce filtre : elle lit « filtres »,
    qui donne le filtre source par source. Envoyer une syntaxe OpenAlex à PubMed
    ne rendrait rien de bon.

    Renvoie le compte rendu du passage, y compris le point de reprise atteint :
    c'est ce qui permet à l'écran d'administration d'afficher une progression
    honnête plutôt qu'une barre qui repart de zéro.
    """
    demandees = _sources_visees(source)
    par_source = filtres or {}

    conn = get_db_connection()
    try:
        # L'index et ses réglages sont créés au besoin. Une installation neuve
        # ingère ainsi dès le premier lancement, sans réglage préalable à deviner,
        # et le filtre de rapprochement existe avant d'être employé.
        moteurs.moteur().configurer()

        # Mémoire commune aux sources du passage : c'est par elle que la notice
        # écrite par Crossref au premier lot est reconnue quand HAL apporte la
        # même publication au lot suivant, sans dépendre du délai de
        # rafraîchissement du moteur.
        memoire: dict = {}
        comptes = []
        for s in demandees:
            propre = par_source.get(s) or (filtre if len(demandees) == 1 else "")
            comptes.append(_ingerer_une_source(
                conn, chantier, s, filtre=propre, lots=lots,
                par_lot=par_lot, courriel=courriel, memoire=memoire))
    finally:
        conn.close()

    if len(comptes) == 1:
        return {**comptes[0], "sources": [comptes[0]["source"]]}
    return {
        "chantier": chantier,
        "source": TOUTES,
        "sources": [c["source"] for c in comptes],
        "ingerees": sum(c["ingerees"] for c in comptes),
        "ecartees": sum(c["ecartees"] for c in comptes),
        "rapprochees": sum(c["rapprochees"] for c in comptes),
        "cumul": sum(c["cumul"] for c in comptes),
        "termine": all(c["termine"] for c in comptes),
        "point_de_reprise": any(c["point_de_reprise"] for c in comptes),
        "erreur": " ".join(c["erreur"] for c in comptes if c["erreur"]),
        "note": " ".join(c["note"] for c in comptes if c["note"]),
        "par_source": comptes,
    }


def _sources_visees(source: str) -> list:
    """Sources d'un lancement, une seule ou les cinq."""
    demande = (source or "openalex").strip().lower()
    if demande in ("", TOUTES, "*"):
        return list(SOURCES_MOISSONNABLES)
    if demande not in SOURCES_MOISSONNABLES:
        connues = ", ".join(SOURCES_MOISSONNABLES)
        raise ValueError(f"Source inconnue : {source}. Sources moissonnées : {connues}.")
    return [demande]


def remettre_a_zero(chantier: str = "general", source: str = ""):
    """Efface le point de reprise d'un chantier, sans toucher aux documents.

    Sans source précisée, le périmètre entier repart du début, sur les cinq
    sources à la fois.
    """
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        if source:
            nom = _cle_chantier(chantier, source)
            cur.execute("DELETE FROM parametres_globaux WHERE cle IN (%s, %s)",
                        (f"index_central_curseur_{nom}",
                         f"index_central_ingerees_{nom}"))
        else:
            suffixe = _motif_like(f"{chantier}{SEPARATEUR_SOURCE}") + "%"
            cur.execute(
                "DELETE FROM parametres_globaux WHERE cle IN (%s, %s) "
                "OR cle LIKE %s OR cle LIKE %s",
                (f"index_central_curseur_{chantier}",
                 f"index_central_ingerees_{chantier}",
                 _motif_like("index_central_curseur_") + suffixe,
                 _motif_like("index_central_ingerees_") + suffixe))
        conn.commit()
        cur.close()
    finally:
        conn.close()


def etat() -> list:
    """Avancement de chaque chantier d'ingestion, pour l'écran d'administration.

    Un chantier existe par périmètre et par source. « chantier » porte le nom
    rangé en base, celui qu'il faut redonner pour agir dessus ; « perimetre » et
    « source » portent la lecture affichable de ce nom.
    """
    conn = get_db_connection()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT cle, valeur FROM parametres_globaux "
                    "WHERE cle LIKE 'index\\_central\\_%'")
        lignes = {r["cle"]: r["valeur"] for r in cur.fetchall()}
        cur.close()
        chantiers = sorted({c.split("index_central_curseur_", 1)[-1] for c in lignes
                            if c.startswith("index_central_curseur_")})
        rendu = []
        for c in chantiers:
            perimetre, source = _lire_cle_chantier(c)
            rendu.append({
                "chantier": c,
                "perimetre": perimetre,
                "source": source,
                "libelle_source": ic.SOURCES[source]["libelle"],
                "ingerees": int(lignes.get(f"index_central_ingerees_{c}") or 0),
                "termine": not lignes.get(f"index_central_curseur_{c}"),
            })
        return rendu
    finally:
        conn.close()


# ── Recherche ─────────────────────────────────────────────────────────────────

def _titres_accessibles(conn) -> dict:
    """{identifiant de revue: meilleur accès} pour les bouquets actifs.

    Calculé à la lecture et non stocké dans l'index : les abonnements changent
    tous les jours, et réécrire des centaines de millions de documents à chaque
    activation de bouquet serait absurde.
    """
    from services.re_licences import SQL_ACCES_SIMULTANES
    cur = conn.cursor(dictionary=True)
    cur.execute(f"""
        SELECT t.id, t.publication_title, t.notice_id,
               t.print_identifier, t.online_identifier, t.title_url,
               t.access_type, t.embargo_info, t.date_first_issue_online,
               t.date_last_issue_online, t.coverage_depth,
               b.id AS bouquet_id, b.nom AS bouquet_nom, b.nom_affiche AS bouquet_affiche,
               b.priorite, b.mode_acces, b.url_proxy, b.note_acces,
               {SQL_ACCES_SIMULTANES} AS acces_simultanes
        FROM re_titres t
        JOIN re_bouquets b ON b.id = t.bouquet_id
        WHERE t.retire = 0 AND t.selectionne = 1
          AND b.statut = 'actif'
          AND (b.date_debut IS NULL OR b.date_debut <= CURDATE())
          AND (b.date_fin  IS NULL OR b.date_fin  >= CURDATE())
    """)
    par_issn = {}
    for l in cur.fetchall():
        for brut in (l.get("print_identifier"), l.get("online_identifier")):
            cle = ic.normaliser_identifiant(brut)
            if cle:
                par_issn.setdefault(cle, []).append(l)
    cur.close()
    return par_issn


def _acces_du_resultat(doc: dict, par_issn: dict) -> list:
    """Accès disponibles pour une référence, à partir de son identifiant de revue."""
    from services import resolveur
    lignes = []
    for cle in (doc.get("issn_tous") or ([doc["issn"]] if doc.get("issn") else [])):
        lignes.extend(par_issn.get(cle, []))
    if not lignes:
        return []
    vus, uniques = set(), []
    for l in lignes:
        if l["bouquet_id"] in vus:
            continue
        vus.add(l["bouquet_id"])
        uniques.append(l)
    return resolveur._lignes_vers_acces(uniques, doc.get("annee"))


def rechercher(requete: str, *, filtres: dict | None = None, page: int = 1,
               par_page: int = 20, tri: str = "", accessible_seulement: bool = False,
               avec_acces: bool = True, depuis: int = 0) -> dict:
    """Interroge l'index et rattache à chaque résultat ses accès réels.

    Les filtres sont donnés par champ et par valeurs, sans syntaxe de moteur :
    {"annee": [2024, 2025], "libre_acces": [True]}. Chaque moteur les traduit.
    Demander « accessible seulement » fait ramener davantage de résultats avant
    le filtrage par les bouquets, faute de quoi une page se viderait de moitié.
    """
    brut = moteurs.moteur().chercher(
        requete or "", filtres=filtres,
        page=page, par_page=par_page * 5 if accessible_seulement else par_page,
        tri=tri, facettes=FACETTES, depuis=depuis)

    resultats = brut.get("resultats", [])
    if avec_acces:
        conn = get_db_connection()
        try:
            par_issn = _titres_accessibles(conn)
        finally:
            conn.close()
        for d in resultats:
            d["acces"] = _acces_du_resultat(d, par_issn)
            d["accessible"] = bool(d["acces"]) or bool(d.get("libre_acces"))
        if accessible_seulement:
            resultats = [d for d in resultats if d["accessible"]][:par_page]

    return {
        "requete": requete,
        "total": brut.get("total", len(resultats)),
        "page": page, "par_page": par_page,
        "facettes": brut.get("facettes", {}),
        "duree_ms": brut.get("duree_ms"),
        "moteur": brut.get("moteur"),
        "resultats": resultats,
    }


def reference(identifiant: str) -> dict | None:
    """Une référence par son identifiant pérenne, avec ses accès."""
    doc = moteurs.moteur().obtenir(identifiant)
    if not doc:
        return None
    doc = dict(doc)
    conn = get_db_connection()
    try:
        doc["acces"] = _acces_du_resultat(doc, _titres_accessibles(conn))
    finally:
        conn.close()
    doc["accessible"] = bool(doc["acces"]) or bool(doc.get("libre_acces"))
    doc["citation"] = ic.citation(doc)
    return doc


def enrichir(identifiant: str, champs: dict) -> dict | None:
    """Applique un enrichissement local à une référence.

    L'enrichissement est écrit avec la source « local », de poids maximal : il
    survit donc à toutes les réingestions ultérieures : une correction faite à
    la main ne doit jamais être effacée par le prochain chargement de la source.
    """
    existant = moteurs.moteur().obtenir(identifiant)
    if not existant:
        return None
    fusion = ic.fusionner(dict(existant), {**champs, "source": "local"})
    fusion["id"] = identifiant
    moteurs.moteur().indexer([fusion])
    return fusion
