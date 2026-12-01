"""Index central : moisson des cinq sources ouvertes.

Chaque source publie ses métadonnées par une interface qui lui est propre, et
aucune ne pagine de la même façon. Ce module range ces différences en un seul
endroit : le service d'ingestion demande un lot et reçoit des notices brutes,
sans jamais savoir si la source pagine par curseur profond, par marque de
curseur, par décalage ou par numéro de page.

**Le point de reprise est une chaîne opaque.** Le service d'ingestion la conserve
telle quelle en base et la redonne au moissonneur au passage suivant. Chaque
source y met ce dont elle a besoin : le curseur profond de Crossref, la marque
de curseur Solr de HAL, un décalage pour PubMed, un numéro de page pour DOAJ. Un
chantier interrompu au milieu d'un lot reprend donc au début de ce lot, jamais au
début du corpus. Le moissonneur rend une chaîne vide lorsque la source est
épuisée, ce qui clôt le chantier.

**Une panne passagère mérite un deuxième essai.** Une interface publique
moissonnée pendant des heures répond régulièrement 429 ou 503 : ces refus durent
quelques secondes. Le module patiente puis recommence, en respectant l'en-tête
« Retry-After » quand la source en envoie un. Passé quatre essais, la panne
compte pour durable : le moissonneur lève ``ErreurMoisson``, l'ingestion
enregistre le point de reprise atteint et rend un compte rendu qui porte le
motif. Aucune erreur ne part en silence.

**Les usages de chaque interface valent obligation.** Crossref ouvre une file
d'attente plus rapide aux clients qui annoncent une adresse de contact ; PubMed
demande de passer par une recherche avec historique avant d'extraire les
notices ; DOAJ borne la profondeur de sa pagination. Ignorer ces règles fait
couper l'accès, parfois pour l'adresse entière de l'établissement.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request

from services import index_central as ic

AGENT = "QuadriSIGB (bibliotheque; contact via l'etablissement)"
DELAI = 60
ESSAIS = 4
ATTENTE = 2.0
ATTENTE_MAX = 120.0

# Codes qui annoncent un refus momentané : file d'attente saturée, service en
# cours de redémarrage, passerelle qui a lâché. Tout le reste est un refus de
# fond, qu'un deuxième essai ne changera pas.
PASSAGERES = (408, 425, 429, 500, 502, 503, 504)


class ErreurMoisson(RuntimeError):
    """Panne durable d'une source, avec un message affichable à un bibliothécaire."""


def _lire(url: str, *, entetes: dict | None = None, essais: int = ESSAIS) -> bytes:
    """Un appel à une source, avec reprise sur panne passagère.

    L'attente double à chaque essai, de deux secondes jusqu'à deux minutes, et
    l'en-tête « Retry-After » prend le pas sur ce calcul quand la source en donne
    un : c'est la source qui sait le mieux dans combien de temps elle répondra.
    """
    attente = ATTENTE
    motif = ""
    for essai in range(max(1, essais)):
        requete = urllib.request.Request(
            url, headers={"User-Agent": AGENT, "Accept": "application/json",
                          **(entetes or {})})
        try:
            with urllib.request.urlopen(requete, timeout=DELAI) as reponse:
                return reponse.read()
        except urllib.error.HTTPError as e:
            motif = f"{e.code} {e.reason}"
            if e.code not in PASSAGERES:
                raise ErreurMoisson(f"La source a refusé la demande ({motif}).") from e
            patience = (e.headers.get("Retry-After", "") if e.headers else "") or ""
            if str(patience).strip().isdigit():
                attente = float(patience)
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            motif = str(getattr(e, "reason", None) or e)
        if essai + 1 < max(1, essais):
            time.sleep(min(attente * (2 ** essai), ATTENTE_MAX))
    raise ErreurMoisson(
        f"La source reste injoignable après {essais} essais ({motif}). "
        "Le point de reprise est conservé : relancez le chantier plus tard.")


def _lire_json(url: str, *, entetes: dict | None = None) -> dict:
    brut = _lire(url, entetes=entetes)
    try:
        return json.loads(brut.decode("utf-8", errors="replace"))
    except json.JSONDecodeError as e:
        raise ErreurMoisson("Réponse illisible de la source : le corps n'est pas du JSON.") from e


def _adresse(base: str, params: dict) -> str:
    return base + "?" + urllib.parse.urlencode(params, quote_via=urllib.parse.quote)


# ── OpenAlex ──────────────────────────────────────────────────────────────────

OPENALEX = "https://api.openalex.org/works"

# Demander les seuls champs utiles allège la réponse d'un facteur dix sur un lot
# de deux cents notices. « ids » a rejoint la liste pour l'identifiant PubMed, qui
# rapproche les notices sans identifiant d'objet numérique de celles de PubMed.
OPENALEX_CHAMPS = ("id,ids,doi,title,publication_year,type,language,open_access,"
                   "abstract_inverted_index,authorships,primary_location,topics,"
                   "biblio,cited_by_count")


def moissonner_openalex(*, curseur: str = "*", par_lot: int = 200,
                        filtre: str = "", courriel: str = "") -> dict:
    """Un lot OpenAlex, par curseur profond.

    OpenAlex plafonne la pagination classique à dix mille références. Le curseur
    est le seul chemin pour descendre un corpus de trois cents millions de
    notices, et il reste valable d'un passage à l'autre.
    """
    params = {"per-page": max(1, min(int(par_lot), 200)), "cursor": curseur or "*",
              "select": OPENALEX_CHAMPS}
    if filtre:
        params["filter"] = filtre
    if courriel:
        params["mailto"] = courriel
    reponse = _lire_json(_adresse(OPENALEX, params))
    meta = reponse.get("meta") or {}
    notices = reponse.get("results") or []
    return {"notices": notices,
            "curseur": (meta.get("next_cursor") or "") if notices else "",
            "total": meta.get("count")}


# ── Crossref ──────────────────────────────────────────────────────────────────

CROSSREF = "https://api.crossref.org/works"
CROSSREF_CHAMPS = ("DOI,title,subtitle,abstract,author,container-title,"
                   "short-container-title,ISSN,issn-type,publisher,issued,published,"
                   "published-print,published-online,created,type,language,volume,"
                   "issue,page,is-referenced-by-count,subject,license,URL")


def moissonner_crossref(*, curseur: str = "*", par_lot: int = 100,
                        filtre: str = "", courriel: str = "") -> dict:
    """Un lot Crossref, par curseur profond.

    Crossref borne le décalage classique à dix mille références : au-delà, le
    curseur profond est le seul chemin, et lui seul permet de descendre un corpus
    entier. L'adresse de contact ouvre la file d'attente réservée aux clients qui
    s'annoncent, où le débit accordé est nettement plus large ; la donner est la
    contrepartie attendue d'une moisson de longue haleine.

    Le filtre reprend la syntaxe de Crossref, par exemple
    ``from-pub-date:2024-01-01,type:journal-article``.
    """
    params = {"rows": max(1, min(int(par_lot), 1000)), "cursor": curseur or "*",
              "select": CROSSREF_CHAMPS}
    if filtre:
        params["filter"] = filtre
    if courriel:
        params["mailto"] = courriel
    reponse = _lire_json(_adresse(CROSSREF, params))
    message = reponse.get("message") or {}
    notices = message.get("items") or []
    return {"notices": notices,
            "curseur": (message.get("next-cursor") or "") if notices else "",
            "total": message.get("total-results")}


# ── HAL ───────────────────────────────────────────────────────────────────────

HAL = "https://api.archives-ouvertes.fr/search/"
HAL_CHAMPS = ("docid,halId_s,doiId_s,pubmedId_s,title_s,subTitle_s,abstract_s,"
              "authFullName_s,journalTitle_s,journalIssn_s,journalEissn_s,"
              "journalPublisher_s,publisher_s,publicationDateY_i,producedDateY_i,"
              "docType_s,language_s,openAccess_bool,fileMain_s,uri_s,keyword_s,"
              "volume_s,issue_s,page_s")


def moissonner_hal(*, curseur: str = "*", par_lot: int = 200,
                   filtre: str = "", courriel: str = "") -> dict:
    """Un lot HAL, par la marque de curseur de son interface Solr.

    HAL expose un index Solr : la pagination profonde passe par la marque de
    curseur, laquelle exige un tri stable. Le tri par identifiant interne remplit
    cette condition et ne bouge pas quand des dépôts arrivent pendant la moisson.
    HAL signale la fin du corpus en renvoyant la marque même qu'on lui a envoyée.

    Le filtre reprend la syntaxe de Solr, par exemple ``docType_s:ART AND
    publicationDateY_i:[2020 TO *]``.
    """
    params = {"q": filtre or "*:*", "wt": "json",
              "rows": max(1, min(int(par_lot), 1000)), "fl": HAL_CHAMPS,
              "sort": "docid asc", "cursorMark": curseur or "*"}
    reponse = _lire_json(_adresse(HAL, params))
    corps = reponse.get("response") or {}
    notices = corps.get("docs") or []
    suivant = reponse.get("nextCursorMark") or ""
    return {"notices": notices,
            "curseur": "" if (not notices or suivant in ("", curseur)) else suivant,
            "total": corps.get("numFound")}


# ── PubMed ────────────────────────────────────────────────────────────────────

EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"

# L'interface d'extraction accepte davantage, mais les notices PubMed sont
# volumineuses : deux cents par appel tiennent la réponse sous quelques mégaoctets.
PUBMED_LOT_MAX = 200


def moissonner_pubmed(*, curseur: str = "0", par_lot: int = 200,
                      filtre: str = "", courriel: str = "") -> dict:
    """Un lot PubMed, en deux temps : recherche puis extraction des notices.

    L'interface de recherche rend des identifiants, pas des notices : il faut les
    extraire ensuite. Le passage par l'historique du serveur évite de transporter
    deux cents identifiants dans l'adresse et, surtout, il lève la borne de dix
    mille que la recherche impose au décalage.

    Le point de reprise est ce décalage, un simple nombre. L'historique, lui,
    expire au bout de quelques heures : le ranger dans un point de reprise que
    l'on reprend le lendemain donnerait un chantier cassé. La recherche repart
    donc à chaque lot, ce que l'interface prévoit et ce que son débit supporte.

    Le filtre reprend la syntaxe d'interrogation de PubMed, par exemple
    ``"library science"[MeSH Terms] AND 2020:2026[dp]``.
    """
    depart = int(curseur) if str(curseur).strip().isdigit() else 0
    identification = {"tool": "QuadriSIGB", "email": courriel} if courriel else {}

    recherche = {"db": "pubmed", "term": filtre or "all[sb]", "usehistory": "y",
                 "retmax": 0, "retmode": "json", **identification}
    trouve = _lire_json(_adresse(f"{EUTILS}/esearch.fcgi", recherche))
    resultat = trouve.get("esearchresult") or {}
    if resultat.get("ERROR"):
        raise ErreurMoisson(f"PubMed a refusé la recherche : {resultat['ERROR']}")
    total = int(resultat.get("count") or 0)
    if depart >= total:
        return {"notices": [], "curseur": "", "total": total}

    extraction = {"db": "pubmed", "WebEnv": resultat.get("webenv") or "",
                  "query_key": resultat.get("querykey") or "1",
                  "retstart": depart, "retmax": max(1, min(int(par_lot), PUBMED_LOT_MAX)),
                  "retmode": "xml", **identification}
    brut = _lire(_adresse(f"{EUTILS}/efetch.fcgi", extraction),
                 entetes={"Accept": "application/xml"})
    try:
        notices = ic.notices_pubmed(brut.decode("utf-8", errors="replace"))
    except ValueError as e:
        raise ErreurMoisson(str(e)) from e
    avance = depart + len(notices)
    return {"notices": notices,
            "curseur": str(avance) if notices and avance < total else "",
            "total": total}


# ── DOAJ ──────────────────────────────────────────────────────────────────────

DOAJ = "https://doaj.org/api/search/articles/"
DOAJ_LOT_MAX = 100

# DOAJ refuse toute page au-delà de dix mille références cumulées. Le moissonneur
# arrête le chantier à cette borne et le dit dans le compte rendu, au lieu de
# boucler sur un refus que rien ne lèvera.
DOAJ_PROFONDEUR = 10000


def moissonner_doaj(*, curseur: str = "1", par_lot: int = 100,
                    filtre: str = "", courriel: str = "") -> dict:
    """Un lot DOAJ, par numéro de page.

    Le filtre reprend la syntaxe d'interrogation de DOAJ, par exemple
    ``bibjson.journal.language:French``. Un chantier qui doit dépasser dix mille
    références passe par un filtre plus étroit, une revue ou une année à la fois,
    ce que la recherche de DOAJ accepte sans difficulté.
    """
    page = int(curseur) if str(curseur).strip().isdigit() else 1
    taille = max(1, min(int(par_lot), DOAJ_LOT_MAX))
    requete = urllib.parse.quote(filtre or "*", safe="")
    reponse = _lire_json(_adresse(f"{DOAJ}{requete}", {"page": page, "pageSize": taille}))
    notices = reponse.get("results") or []
    total = reponse.get("total")
    atteint = page * taille

    note = ""
    if not notices:
        suivant = ""
    elif atteint >= DOAJ_PROFONDEUR:
        suivant = ""
        note = ("DOAJ borne sa pagination à 10 000 références et le chantier vient "
                "d'atteindre cette borne. Restreignez le filtre, par exemple à une "
                "année ou à une revue, pour moissonner au-delà.")
    elif total is None or atteint < int(total):
        suivant = str(page + 1)
    else:
        suivant = ""
    return {"notices": notices, "curseur": suivant, "total": total, "note": note}


# ── Registre des sources ──────────────────────────────────────────────────────

# Un moissonneur et son normalisateur vont toujours de pair : la forme des notices
# rendues par le premier n'a de sens que pour le second. Les tenir ensemble évite
# qu'une ingestion apparie une source avec la lecture d'une autre.
MOISSONNEURS = {
    "openalex": (moissonner_openalex, ic.normaliser_openalex),
    "crossref": (moissonner_crossref, ic.normaliser_crossref),
    "hal": (moissonner_hal, ic.normaliser_hal),
    "pubmed": (moissonner_pubmed, ic.normaliser_pubmed),
    "doaj": (moissonner_doaj, ic.normaliser_doaj),
}

SOURCES_MOISSONNABLES = tuple(MOISSONNEURS)

# Chaque interface a sa propre syntaxe d'interrogation. L'écran d'administration
# affiche ces exemples sous le champ de filtre : sans eux, un bibliothécaire
# recopierait un filtre OpenAlex dans un chantier PubMed et obtiendrait un refus
# sans comprendre pourquoi.
EXEMPLES_FILTRE = {
    "openalex": "from_publication_date:2024-01-01,type:article",
    "crossref": "from-pub-date:2024-01-01,type:journal-article",
    "hal": "docType_s:ART AND publicationDateY_i:[2020 TO *]",
    "pubmed": '"library science"[MeSH Terms] AND 2020:2026[dp]',
    "doaj": "bibjson.journal.language:French",
}

# Taille de lot que chaque interface accepte au mieux. L'écran la propose, et le
# moissonneur la ramène de toute façon dans les bornes de sa source.
LOT_CONSEILLE = {"openalex": 200, "crossref": 100, "hal": 200, "pubmed": 200, "doaj": 100}
