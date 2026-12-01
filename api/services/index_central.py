"""Index central de découverte : normalisation, ingestion, recherche.

L'index central répond à une question que le catalogue local ne sait pas traiter :
trouver un article ou un chapitre, et non seulement un livre ou un titre de revue.
Il porte des métadonnées de niveau analytique, à côté du catalogue, et le lecteur
interroge les deux d'un même geste.

**Ce qu'on indexe, et pourquoi ces sources.** Les métadonnées savantes ouvertes
couvrent l'essentiel du besoin sans accord d'éditeur : OpenAlex pour l'ossature,
Crossref pour les dépôts d'éditeurs, HAL pour la production française, PubMed pour
les sciences de la vie, DOAJ pour le libre accès. Mesuré le 30 juillet 2026 :
322 389 262 notices dans OpenAlex, dont 219 085 214 avec identifiant d'objet
numérique et 175 907 453 avec résumé exploitable.

**La limite, mesurée et assumée.** Le résumé d'un article sous licence n'est pas
toujours déposé en accès ouvert. Chez Elsevier, 3 156 029 notices sur 24 318 360
en portent un dans OpenAlex, soit 13 %. C'est pourquoi l'ingestion croise
plusieurs sources : le corpus des licences nationales et PubMed portent des
résumés pour une partie substantielle de ce que le premier ne couvre pas. Le
titre, les auteurs, la revue et les disciplines, eux, sont présents partout.

**Ce que l'index ne fait pas.** Il ne décide pas de l'accès. Savoir si le lecteur
peut lire le texte relève des bouquets souscrits, donc du module des ressources
électroniques : l'index dit ce qui existe, le résolveur dit ce qui est accessible.
Cette séparation évite qu'un index périmé promette un accès qui n'existe plus.
"""

from __future__ import annotations

import hashlib
import html
import re
import unicodedata

# PubMed est la seule des cinq sources à répondre en XML, et ce XML vient du
# réseau : l'analyseur durci écarte les entités externes et les expansions en
# chaîne, deux façons connues de faire tomber un moissonneur avec un document.
from defusedxml import ElementTree

# Sources d'ingestion. « poids » sert au départage quand deux sources décrivent la
# même référence : la plus riche en métadonnées l'emporte pour les champs vides.
SOURCES = {
    "openalex": {"libelle": "OpenAlex", "poids": 3,
                 "note": "ossature du corpus, disciplines et graphe de citations"},
    "crossref": {"libelle": "Crossref", "poids": 2,
                 "note": "dépôts des éditeurs, résumés quand ils sont déposés"},
    "hal": {"libelle": "HAL", "poids": 2, "note": "production scientifique française"},
    "pubmed": {"libelle": "PubMed", "poids": 2,
               "note": "sciences de la vie, résumés y compris sous licence"},
    "doaj": {"libelle": "DOAJ", "poids": 1, "note": "revues en libre accès"},
    "local": {"libelle": "Établissement", "poids": 9,
              "note": "enrichissement local, prioritaire sur toute source externe"},
}

TYPES = {
    "article": "Article", "journal-article": "Article",
    "book-chapter": "Chapitre", "chapter": "Chapitre",
    "book-part": "Chapitre", "book-section": "Chapitre", "reference-entry": "Chapitre",
    "book": "Livre", "monograph": "Livre", "edited-book": "Livre",
    "proceedings-article": "Communication",
    "dissertation": "Thèse", "thesis": "Thèse",
    "report": "Rapport", "report-component": "Rapport",
    "preprint": "Prépublication", "posted-content": "Prépublication",
    "dataset": "Jeu de données",
}

# HAL nomme ses types par un code court et PubMed par un libellé anglais. Sans ces
# deux tables, la facette « type » afficherait « ART », « Journal Article » et
# « Article » comme trois catégories distinctes pour la même réalité.
TYPES_HAL = {
    "ART": "Article", "COMM": "Communication", "POSTER": "Communication",
    "PRESCONF": "Communication", "LECTURE": "Communication",
    "COUV": "Chapitre", "OUV": "Livre", "DOUV": "Livre",
    "THESE": "Thèse", "HDR": "Thèse", "MEM": "Thèse",
    "REPORT": "Rapport", "REPORT_LABO": "Rapport", "REPACT": "Rapport",
    "UNDEFINED": "Prépublication", "PREPRINT": "Prépublication",
    "DOUV_TRAD": "Livre", "SYNTHESE": "Rapport",
}

TYPES_PUBMED = {
    "journal article": "Article", "review": "Article", "systematic review": "Article",
    "meta-analysis": "Article", "clinical trial": "Article", "case reports": "Article",
    "randomized controlled trial": "Article", "comparative study": "Article",
    "editorial": "Article", "letter": "Article", "comment": "Article",
    "preprint": "Prépublication", "book": "Livre", "book chapter": "Chapitre",
    "technical report": "Rapport", "dataset": "Jeu de données",
}

# Chaque source écrit la langue à sa façon : « fr » chez OpenAlex, « fre » ou
# « eng » chez PubMed, parfois le nom en toutes lettres chez DOAJ. Les ramener au
# code à deux lettres évite trois entrées de facette pour le français.
LANGUES = {
    "eng": "en", "fre": "fr", "fra": "fr", "ger": "de", "deu": "de", "spa": "es",
    "ita": "it", "por": "pt", "rus": "ru", "chi": "zh", "zho": "zh", "jpn": "ja",
    "ara": "ar", "dut": "nl", "nld": "nl", "pol": "pl", "tur": "tr", "swe": "sv",
    "nor": "no", "dan": "da", "fin": "fi", "ces": "cs", "cze": "cs", "gre": "el",
    "ell": "el", "heb": "he", "hun": "hu", "kor": "ko", "ron": "ro", "rum": "ro",
    "ukr": "uk", "cat": "ca", "vie": "vi", "lat": "la", "mul": "mul", "und": None,
    "english": "en", "french": "fr", "français": "fr", "francais": "fr",
    "german": "de", "spanish": "es", "italian": "it", "portuguese": "pt",
    "russian": "ru", "chinese": "zh", "japanese": "ja", "arabic": "ar",
    "dutch": "nl", "polish": "pl", "turkish": "tr", "swedish": "sv",
}


# Facettes communes au catalogue et à l'index, pour que l'affinage se comporte de
# la même façon des deux côtés. Le moteur retenu les calcule à sa manière ; le
# vocabulaire, lui, ne change pas.
FACETTES = ["type", "annee", "langue", "revue", "sujets", "libre_acces", "editeur"]

TRIABLES = ["annee", "cite_par"]


def filtres_depuis_facettes(valeurs) -> dict:
    """Traduit « champ:valeur » en filtres par champ, tels que les envoie l'écran.

    Une facette retenue deux fois donne une alternative et non une intersection :
    un lecteur qui coche « 2024 » puis « 2025 » veut les deux années, pas leur
    impossible croisement. Les champs inconnus sont ignorés en silence plutôt que
    refusés, car une adresse partagée ne doit pas cesser de fonctionner le jour où
    l'on renomme une facette.
    """
    resultat: dict = {}
    for brut in valeurs or []:
        if ":" not in str(brut):
            continue
        champ, _, valeur = str(brut).partition(":")
        champ, valeur = champ.strip(), valeur.strip()
        if champ not in FACETTES or not valeur:
            continue
        if champ == "annee" and valeur.isdigit():
            valeur = int(valeur)
        elif champ == "libre_acces":
            valeur = valeur.lower() in ("1", "true", "vrai", "oui")
        resultat.setdefault(champ, []).append(valeur)
    return resultat


def _sans_accent(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", s or "")
                   if not unicodedata.combining(c))


def normaliser_identifiant(v) -> str | None:
    """Identifiant nu, comparable : ni tiret, ni espace, ni ponctuation."""
    if not v:
        return None
    n = re.sub(r"[^0-9xX]", "", str(v)).upper()
    return n or None


def normaliser_doi(v) -> str | None:
    """Un identifiant d'objet numérique, sans son préfixe d'adresse ni sa casse."""
    if not v:
        return None
    d = str(v).strip().lower()
    d = re.sub(r"^https?://(dx\.)?doi\.org/", "", d)
    return d or None


def normaliser_pmid(v) -> str | None:
    """Un identifiant PubMed nu, tiré d'une adresse ou d'un nombre.

    OpenAlex le publie sous forme d'adresse, PubMed et HAL sous forme de nombre.
    La forme nue permet de rapprocher les trois.
    """
    if not v:
        return None
    if isinstance(v, (list, tuple)):
        v = v[0] if v else None
    n = re.sub(r"\D", "", str(v or ""))
    return n or None


def normaliser_langue(v) -> str | None:
    """Ramène un code ou un nom de langue au code à deux lettres de l'index."""
    if isinstance(v, (list, tuple)):
        v = next((x for x in v if x), None)
    code = str(v or "").strip().lower()
    if not code:
        return None
    if code in LANGUES:
        return LANGUES[code]
    return code if len(code) == 2 else None


_BALISES = re.compile(r"<[^>]+>")
_ESPACES = re.compile(r"\s+")
_MOT_RESUME = re.compile(r"^(abstract|résumé|resume)\s*[:.]?\s+", re.IGNORECASE)


def texte_sans_balises(v) -> str | None:
    """Un texte débarrassé de son balisage et de ses entités.

    Crossref dépose le résumé en JATS et HAL laisse parfois passer du HTML.
    Indexer le balisage ferait remonter une notice de chimie sur le mot « jats »,
    et l'afficherait au lecteur avec ses chevrons.
    """
    if not v:
        return None
    texte = _BALISES.sub(" ", str(v))
    texte = html.unescape(texte)
    texte = _ESPACES.sub(" ", texte).strip()
    # Presque tous les éditeurs ouvrent le résumé déposé par le mot « Abstract ».
    # Le garder ferait commencer chaque notice de Crossref par le même mot.
    texte = _MOT_RESUME.sub("", texte).strip()
    return texte or None


def _premier(v) -> str | None:
    """Première valeur utile d'un champ que la source rend parfois en liste.

    HAL et Crossref rendent le titre en liste, y compris quand il n'y en a qu'un.
    """
    if isinstance(v, (list, tuple)):
        v = next((x for x in v if x is not None and str(x).strip()), None)
    texte = str(v).strip() if v is not None else ""
    return texte or None


def _recoller_titre(titre: str, sous_titre: str | None) -> str:
    """Titre et sous-titre en une seule mention, telle qu'une citation la porte.

    Crossref et HAL déposent le sous-titre à part. Le lecteur, lui, lit une
    référence d'un seul tenant. La majuscule est rétablie parce que l'éditeur
    dépose le plus souvent son sous-titre en bas de casse, ce qui donnerait
    « Les usages. une enquête » dans chaque citation exportée.
    """
    if not sous_titre or sous_titre.lower() in titre.lower():
        return titre
    return f"{titre.rstrip('. ')}. {sous_titre[0].upper()}{sous_titre[1:]}"


def _texte_xml(element) -> str | None:
    """Texte d'un élément XML, balisage interne compris.

    Les titres et les résumés de PubMed portent des exposants et de l'italique :
    lire le seul texte direct amputerait le titre à la première balise rencontrée.
    """
    if element is None:
        return None
    texte = _ESPACES.sub(" ", "".join(element.itertext())).strip()
    return texte or None


def resume_depuis_index_inverse(inverse: dict | None) -> str | None:
    """Reconstitue un résumé à partir de sa forme inversée.

    OpenAlex ne distribue pas le résumé en clair mais sous forme d'un index
    position par mot. La reconstitution est fidèle et sans perte.
    """
    if not inverse:
        return None
    mots = [(p, m) for m, positions in inverse.items() for p in positions]
    if not mots:
        return None
    mots.sort()
    return " ".join(m for _, m in mots)


def identifiant_stable(doc: dict) -> str:
    """Identifiant permanent d'une référence dans l'index.

    Il est dérivé du meilleur identifiant disponible, dans cet ordre : l'objet
    numérique, l'identifiant de la source, puis une empreinte du titre et de
    l'année. Un identifiant dérivé plutôt que tiré au sort garantit qu'une
    réingestion ne change pas l'adresse d'une référence, ce qui est la condition
    pour que l'adresse soit pérenne.
    """
    if doc.get("doi"):
        base = "doi:" + doc["doi"]
    elif doc.get("source") and doc.get("id_source"):
        base = f"{doc['source']}:{doc['id_source']}"
    else:
        titre = _sans_accent((doc.get("titre") or "").lower())
        titre = re.sub(r"[^a-z0-9]+", "", titre)[:160]
        base = f"titre:{titre}:{doc.get('annee') or ''}"
    return hashlib.sha1(base.encode("utf-8")).hexdigest()[:24]


def _finaliser(doc: dict) -> dict:
    """Achève un document normalisé, quelle que soit la source qui l'apporte.

    Trois travaux communs aux cinq moissonneurs : dédoublonner les identifiants
    de revue et retenir le premier comme identifiant principal quand la source
    n'en désigne aucun, calculer l'adresse pérenne, calculer la clé de
    rapprochement entre sources. Les regrouper ici est ce qui garantit qu'aucune
    source ne parte avec ses propres conventions.
    """
    tous = ([doc.get("issn")] if doc.get("issn") else []) + (doc.get("issn_tous") or [])
    doc["issn_tous"] = [i for i in dict.fromkeys(tous) if i]
    if not doc.get("issn") and doc["issn_tous"]:
        # Le rattachement aux bouquets souscrits passe par l'identifiant de revue :
        # laisser le champ vide priverait le lecteur du lien vers le texte alors
        # que la source portait bien l'identifiant, sous un autre nom.
        doc["issn"] = doc["issn_tous"][0]
    doc["id"] = identifiant_stable(doc)
    doc["cle"] = cle_dedoublonnage(doc)
    return doc


def normaliser_openalex(w: dict) -> dict | None:
    """Une notice OpenAlex vers le document indexé.

    Renvoie None si la notice ne porte pas de titre : une référence sans titre
    n'est pas trouvable et encombrerait l'index.
    """
    titre = (w.get("title") or w.get("display_name") or "").strip()
    if not titre:
        return None
    lieu = (w.get("primary_location") or {}) or {}
    revue = (lieu.get("source") or {}) or {}
    acces = (w.get("open_access") or {}) or {}

    doc = {
        "source": "openalex",
        "id_source": (w.get("id") or "").rsplit("/", 1)[-1] or None,
        "doi": normaliser_doi(w.get("doi")),
        # OpenAlex reprend l'identifiant PubMed quand il existe : c'est par lui que
        # les notices de sciences de la vie sans identifiant d'objet numérique
        # rejoignent celles moissonnées chez PubMed.
        "pmid": normaliser_pmid((w.get("ids") or {}).get("pmid")),
        "titre": titre,
        "resume": resume_depuis_index_inverse(w.get("abstract_inverted_index")),
        "auteurs": [a["author"]["display_name"]
                    for a in (w.get("authorships") or [])[:40]
                    if (a.get("author") or {}).get("display_name")],
        "revue": revue.get("display_name"),
        "issn": normaliser_identifiant(revue.get("issn_l")),
        "issn_tous": [normaliser_identifiant(i) for i in (revue.get("issn") or []) if i],
        "editeur": revue.get("host_organization_name"),
        "annee": w.get("publication_year"),
        "type": TYPES.get((w.get("type") or "").lower(), "Autre"),
        "langue": normaliser_langue(w.get("language")),
        "libre_acces": bool(acces.get("is_oa")),
        "url_libre_acces": acces.get("oa_url"),
        "sujets": [t["display_name"] for t in (w.get("topics") or [])[:6]
                   if t.get("display_name")],
        "volume": _bibliographique((w.get("biblio") or {}).get("volume")),
        "numero": _bibliographique((w.get("biblio") or {}).get("issue")),
        "pages": _pages(w.get("biblio") or {}),
        "cite_par": w.get("cited_by_count"),
    }
    return _finaliser(doc)


def _bibliographique(v):
    """Un volume ou un numéro à zéro n'existe pas : c'est une absence encodée.

    Sans ce filtre, les citations portent des mentions « n° 0 » qui font douter
    de toute la notice.
    """
    if v in (None, "", "0", 0):
        return None
    return str(v).strip() or None


def _pages(biblio: dict) -> str | None:
    d, f = _bibliographique(biblio.get("first_page")), _bibliographique(biblio.get("last_page"))
    if d and f:
        return f"{d}-{f}"
    return d or f or None


# ── Crossref ──────────────────────────────────────────────────────────────────

def _auteur_crossref(a: dict) -> str | None:
    """Un auteur Crossref, personne physique ou collectivité."""
    nom = " ".join(x for x in ((a.get("given") or "").strip(),
                               (a.get("family") or "").strip()) if x)
    return nom or (a.get("name") or "").strip() or None


def _annee_crossref(w: dict) -> int | None:
    """Année de publication, du dépôt le plus sûr au moins sûr.

    Crossref porte jusqu'à quatre dates : celle que l'éditeur déclare, celle de
    l'impression, celle de la mise en ligne et celle du dépôt. La dernière est la
    date d'enregistrement chez Crossref et n'a rien à voir avec la publication :
    elle n'arrive donc qu'en dernier recours.
    """
    for cle in ("issued", "published", "published-print", "published-online", "created"):
        parties = ((w.get(cle) or {}).get("date-parts") or [[]])[0]
        if parties and str(parties[0]).isdigit():
            return int(parties[0])
    return None


def _libre_acces_crossref(w: dict) -> bool | None:
    """Le libre accès selon Crossref, quand la licence déposée permet de trancher.

    Crossref n'annonce pas le libre accès : il enregistre les licences que
    l'éditeur dépose. Une licence Creative Commons vaut attestation. Hors de ce
    cas, le champ reste vide au lieu de valoir refus, pour qu'une source qui sait
    le renseigne à sa place lors de la fusion.
    """
    for licence in (w.get("license") or []):
        if "creativecommons.org" in str(licence.get("URL") or "").lower():
            return True
    return None


def normaliser_crossref(w: dict) -> dict | None:
    """Une notice Crossref vers le document indexé.

    Crossref décrit le dépôt de l'éditeur. L'identifiant d'objet numérique y est
    toujours présent, ce qui en fait le meilleur pivot de rapprochement entre
    corpus, et le résumé arrive balisé en JATS quand l'éditeur a bien voulu le
    déposer. Renvoie None faute de titre exploitable, comme les quatre autres
    moissonneurs.
    """
    titre = _premier(w.get("title"))
    if not titre:
        return None
    titre = _recoller_titre(titre, _premier(w.get("subtitle")))

    imprime = electronique = None
    for entree in (w.get("issn-type") or []):
        code = normaliser_identifiant(entree.get("value"))
        if not code:
            continue
        if (entree.get("type") or "").lower() == "electronic":
            electronique = electronique or code
        else:
            imprime = imprime or code

    doi = normaliser_doi(w.get("DOI"))
    doc = {
        "source": "crossref",
        # Crossref n'a pas d'identifiant interne distinct : l'identifiant d'objet
        # numérique tient les deux rôles.
        "id_source": doi,
        "doi": doi,
        "pmid": None,
        "titre": titre,
        "resume": texte_sans_balises(w.get("abstract")),
        "auteurs": [n for n in (_auteur_crossref(a) for a in (w.get("author") or [])[:40])
                    if n],
        "revue": _premier(w.get("container-title")) or _premier(w.get("short-container-title")),
        "issn": imprime or electronique,
        "issn_tous": [normaliser_identifiant(i) for i in (w.get("ISSN") or []) if i],
        "editeur": (w.get("publisher") or "").strip() or None,
        "annee": _annee_crossref(w),
        "type": TYPES.get((w.get("type") or "").lower(), "Autre"),
        "langue": normaliser_langue(w.get("language")),
        "libre_acces": _libre_acces_crossref(w),
        "url_libre_acces": None,
        "sujets": [s.strip() for s in (w.get("subject") or [])[:6] if s and s.strip()],
        "volume": _bibliographique(w.get("volume")),
        "numero": _bibliographique(w.get("issue")),
        "pages": _bibliographique(w.get("page")),
        "cite_par": w.get("is-referenced-by-count"),
    }
    return _finaliser(doc)


# ── HAL ───────────────────────────────────────────────────────────────────────

def normaliser_hal(d: dict) -> dict | None:
    """Une notice HAL vers le document indexé.

    HAL porte la production scientifique française, y compris les prépublications
    et les chapitres que les corpus internationaux ignorent, et il donne le texte
    intégral quand le dépôt en comporte un. Ses champs multivalués arrivent en
    listes, jusqu'au titre, ce que la source Solr ne signale nulle part.
    """
    titre = _premier(d.get("title_s"))
    if not titre:
        return None
    titre = _recoller_titre(titre, _premier(d.get("subTitle_s")))

    ouvert = bool(d.get("openAccess_bool"))
    imprime = normaliser_identifiant(_premier(d.get("journalIssn_s")))
    electronique = normaliser_identifiant(_premier(d.get("journalEissn_s")))
    doc = {
        "source": "hal",
        "id_source": d.get("halId_s") or (str(d["docid"]) if d.get("docid") else None),
        "doi": normaliser_doi(_premier(d.get("doiId_s"))),
        "pmid": normaliser_pmid(d.get("pubmedId_s")),
        "titre": titre,
        "resume": texte_sans_balises(_premier(d.get("abstract_s"))),
        "auteurs": [a.strip() for a in (d.get("authFullName_s") or [])[:40]
                    if a and a.strip()],
        "revue": _premier(d.get("journalTitle_s")),
        "issn": imprime or electronique,
        "issn_tous": [i for i in (imprime, electronique) if i],
        "editeur": _premier(d.get("publisher_s")) or _premier(d.get("journalPublisher_s")),
        "annee": d.get("publicationDateY_i") or d.get("producedDateY_i"),
        "type": TYPES_HAL.get((d.get("docType_s") or "").upper(), "Autre"),
        "langue": normaliser_langue(d.get("language_s")),
        # HAL sait qu'un dépôt porte un fichier libre ; il ne sait pas qu'un
        # article sans fichier reste fermé ailleurs. L'absence vaut donc silence
        # et laisse une autre source trancher.
        "libre_acces": True if ouvert else None,
        "url_libre_acces": (d.get("fileMain_s") or d.get("uri_s")) if ouvert else None,
        "sujets": [k.strip() for k in (d.get("keyword_s") or [])[:6] if k and k.strip()],
        "volume": _bibliographique(_premier(d.get("volume_s"))),
        "numero": _bibliographique(_premier(d.get("issue_s"))),
        "pages": _bibliographique(_premier(d.get("page_s"))),
        "cite_par": None,
    }
    return _finaliser(doc)


# ── PubMed ────────────────────────────────────────────────────────────────────

def notices_pubmed(xml_texte: str) -> list:
    """Découpe une réponse d'extraction PubMed en notices d'articles.

    L'interface d'extraction rend un lot entier dans un seul document XML. Les
    notices de livres arrivent sous une autre balise et restent de côté : le
    corpus visé par l'index central est celui des articles.

    Lève ValueError sur un document illisible, pour que le moissonneur compte
    l'incident comme une panne de la source au lieu de rendre un lot vide.
    """
    try:
        racine = ElementTree.fromstring(xml_texte or "")
    except ElementTree.ParseError as e:
        raise ValueError(f"Réponse XML illisible de PubMed : {e}") from e
    return list(racine.iter("PubmedArticle"))


def _resume_pubmed(art) -> str | None:
    """Résumé PubMed, sections comprises.

    Les résumés structurés arrivent en morceaux étiquetés « OBJECTIVE »,
    « METHODS » et ainsi de suite. Recoller les morceaux en gardant l'étiquette
    conserve le plan que l'auteur a voulu et rend le résumé lisible à l'écran.
    """
    bloc = art.find("Abstract")
    if bloc is None:
        return None
    morceaux = []
    for part in bloc.findall("AbstractText"):
        texte = _texte_xml(part)
        if not texte:
            continue
        etiquette = (part.get("Label") or "").strip()
        morceaux.append(f"{etiquette.capitalize()} : {texte}" if etiquette else texte)
    return " ".join(morceaux) or None


def _auteurs_pubmed(art) -> list:
    """Auteurs PubMed, collectivités comprises."""
    liste = art.find("AuthorList")
    if liste is None:
        return []
    noms = []
    for a in liste.findall("Author")[:40]:
        collectif = (a.findtext("CollectiveName") or "").strip()
        if collectif:
            noms.append(collectif)
            continue
        nom = (a.findtext("LastName") or "").strip()
        prenom = (a.findtext("ForeName") or a.findtext("Initials") or "").strip()
        entier = " ".join(x for x in (prenom, nom) if x)
        if entier:
            noms.append(entier)
    return noms


def _annee_pubmed(art) -> int | None:
    """Année de publication, y compris quand PubMed la donne en clair.

    Les revues à parution irrégulière portent « 2019 Jan-Feb » ou « 1998-1999 »
    dans un champ de texte libre : le premier millésime à quatre chiffres reste
    la seule lecture sûre.
    """
    date_ = art.find("Journal/JournalIssue/PubDate")
    if date_ is None:
        return None
    annee = (date_.findtext("Year") or "").strip()
    if annee.isdigit():
        return int(annee)
    trouve = re.search(r"\b(1[5-9]\d{2}|20\d{2})\b", date_.findtext("MedlineDate") or "")
    return int(trouve.group(1)) if trouve else None


def _type_pubmed(art) -> str:
    """Type de document, d'après la liste des types de publication.

    PubMed en attribue souvent plusieurs à la même notice : le premier type connu
    l'emporte. À défaut, « Article » vaut mieux que « Autre », le corpus étant
    presque entièrement fait d'articles de revues.
    """
    liste = art.find("PublicationTypeList")
    for t in (liste.findall("PublicationType") if liste is not None else []):
        connu = TYPES_PUBMED.get((t.text or "").strip().lower())
        if connu:
            return connu
    return "Article"


def normaliser_pubmed(article) -> dict | None:
    """Une notice PubMed vers le document indexé.

    PubMed est la seule des cinq sources à porter le résumé d'articles sous
    licence : c'est ce qui en fait le complément décisif d'OpenAlex en sciences
    de la vie, où treize pour cent seulement des notices d'un grand éditeur
    portent un résumé exploitable.

    Le paramètre attendu est l'élément « PubmedArticle » d'une réponse
    d'extraction, tel que le rend ``notices_pubmed``.
    """
    notice = article.find("MedlineCitation")
    art = notice.find("Article") if notice is not None else None
    if art is None:
        return None
    titre = _texte_xml(art.find("ArticleTitle"))
    if not titre:
        return None

    # Les identifiants voyagent dans deux endroits distincts : la liste finale de
    # PubmedData et, pour l'identifiant d'objet numérique seul, un champ de
    # localisation à l'intérieur de l'article.
    identifiants = {}
    for aid in article.findall("PubmedData/ArticleIdList/ArticleId"):
        genre = (aid.get("IdType") or "").lower()
        if aid.text and genre:
            identifiants.setdefault(genre, aid.text.strip())
    for el in art.findall("ELocationID"):
        if (el.get("EIdType") or "").lower() == "doi" and el.text:
            identifiants.setdefault("doi", el.text.strip())

    revue = art.find("Journal")
    pmc = identifiants.get("pmc")
    doc = {
        "source": "pubmed",
        "id_source": normaliser_pmid(notice.findtext("PMID")),
        "doi": normaliser_doi(identifiants.get("doi")),
        "pmid": normaliser_pmid(notice.findtext("PMID") or identifiants.get("pubmed")),
        "titre": titre,
        "resume": _resume_pubmed(art),
        "auteurs": _auteurs_pubmed(art),
        "revue": ((revue.findtext("Title") if revue is not None else None)
                  or notice.findtext("MedlineJournalInfo/MedlineTA")),
        "issn": normaliser_identifiant(notice.findtext("MedlineJournalInfo/ISSNLinking")),
        "issn_tous": [normaliser_identifiant(revue.findtext("ISSN"))] if revue is not None else [],
        "editeur": None,
        "annee": _annee_pubmed(art),
        "type": _type_pubmed(art),
        "langue": normaliser_langue(art.findtext("Language")),
        # Un dépôt dans PubMed Central vaut texte intégral gratuit ; son absence
        # ne dit rien de l'accès ailleurs et laisse donc le champ vide.
        "libre_acces": True if pmc else None,
        "url_libre_acces": (f"https://www.ncbi.nlm.nih.gov/pmc/articles/{pmc}/"
                            if pmc else None),
        "sujets": [d.text.strip() for d in
                   notice.findall("MeshHeadingList/MeshHeading/DescriptorName")
                   if d.text and d.text.strip()][:6],
        "volume": _bibliographique(art.findtext("Journal/JournalIssue/Volume")),
        "numero": _bibliographique(art.findtext("Journal/JournalIssue/Issue")),
        "pages": _bibliographique(art.findtext("Pagination/MedlinePgn")
                                  or art.findtext("Pagination/StartPage")),
        "cite_par": None,
    }
    return _finaliser(doc)


# ── DOAJ ──────────────────────────────────────────────────────────────────────

def _sujets_doaj(b: dict) -> list:
    """Mots-clés de l'auteur et vedettes de classement, dans cet ordre."""
    termes = [str(k).strip() for k in (b.get("keywords") or []) if str(k or "").strip()]
    termes += [str((s or {}).get("term") or "").strip() for s in (b.get("subject") or [])]
    return [t for t in dict.fromkeys(termes) if t][:6]


def normaliser_doaj(w: dict) -> dict | None:
    """Une notice DOAJ vers le document indexé.

    DOAJ ne recense que des articles de revues en libre accès contrôlées une à
    une. Toute notice qui en vient porte donc un accès ouvert attesté, et le lien
    de texte intégral mène au document lui-même. C'est la source la plus légère
    des cinq en métadonnées, d'où son poids : elle vient confirmer un accès et
    combler un résumé, rarement corriger un titre.
    """
    b = w.get("bibjson") or {}
    titre = (b.get("title") or "").strip()
    if not titre:
        return None

    revue = b.get("journal") or {}
    par_genre = {}
    for i in (b.get("identifier") or []):
        genre = (i.get("type") or "").lower()
        if i.get("id") and genre:
            par_genre.setdefault(genre, str(i["id"]).strip())
    identifiants = [normaliser_identifiant(par_genre.get(g)) for g in ("pissn", "eissn")]
    identifiants += [normaliser_identifiant(i) for i in (revue.get("issns") or []) if i]

    plein_texte = next((l.get("url") for l in (b.get("link") or [])
                        if (l.get("type") or "").lower() == "fulltext" and l.get("url")), None)
    annee = str(b.get("year") or "").strip()
    doc = {
        "source": "doaj",
        "id_source": w.get("id"),
        "doi": normaliser_doi(par_genre.get("doi")),
        "pmid": normaliser_pmid(par_genre.get("pmid")),
        "titre": titre,
        "resume": texte_sans_balises(b.get("abstract")),
        "auteurs": [(a.get("name") or "").strip() for a in (b.get("author") or [])[:40]
                    if (a.get("name") or "").strip()],
        "revue": (revue.get("title") or "").strip() or None,
        "issn": None,
        "issn_tous": [i for i in identifiants if i],
        "editeur": (revue.get("publisher") or "").strip() or None,
        "annee": int(annee) if annee.isdigit() else None,
        "type": "Article",
        "langue": normaliser_langue(revue.get("language")),
        "libre_acces": True,
        "url_libre_acces": plein_texte,
        "sujets": _sujets_doaj(b),
        "volume": _bibliographique(revue.get("volume")),
        "numero": _bibliographique(revue.get("number")),
        "pages": _pages({"first_page": b.get("start_page"), "last_page": b.get("end_page")}),
        "cite_par": None,
    }
    return _finaliser(doc)


def citation(doc: dict) -> str:
    """Référence bibliographique lisible, pour l'affichage et l'export."""
    bouts = []
    if doc.get("auteurs"):
        auteurs = doc["auteurs"]
        bouts.append(auteurs[0] + (" et al." if len(auteurs) > 3 else
                                   (", " + ", ".join(auteurs[1:]) if len(auteurs) > 1 else "")))
    bouts.append(f"« {doc['titre']} »")
    if doc.get("revue"):
        ref = doc["revue"]
        if doc.get("volume"):
            ref += f", vol. {doc['volume']}"
        if doc.get("numero"):
            ref += f", n° {doc['numero']}"
        if doc.get("annee"):
            ref += f", {doc['annee']}"
        if doc.get("pages"):
            ref += f", p. {doc['pages']}"
        bouts.append(ref)
    elif doc.get("annee"):
        bouts.append(str(doc["annee"]))
    return ". ".join(bouts) + "."


def fusionner(existant: dict, nouveau: dict) -> dict:
    """Fusionne deux descriptions d'une même référence, venues de sources différentes.

    Une source ne remplace jamais une valeur déjà renseignée par une source de
    poids supérieur ou égal : c'est ainsi que l'enrichissement local, de poids
    maximal, résiste aux réingestions. En revanche, toute source peut COMBLER un
    champ vide, ce qui est l'intérêt même de croiser plusieurs corpus : un résumé
    absent d'OpenAlex peut venir de PubMed.
    """
    poids_e = SOURCES.get(existant.get("source"), {}).get("poids", 0)
    poids_n = SOURCES.get(nouveau.get("source"), {}).get("poids", 0)
    fusion = dict(existant)
    for cle, valeur in nouveau.items():
        if valeur in (None, "", [], {}):
            continue
        vide = fusion.get(cle) in (None, "", [], {})
        if vide or poids_n > poids_e:
            fusion[cle] = valeur
    # Le poids des sources ne tranche pas le libre accès. Une source qui l'atteste
    # l'a constaté sur un dépôt réel ; une source qui l'ignore n'a rien constaté du
    # tout. Refuser l'attestation au motif que la source pèse moins priverait le
    # lecteur d'un texte qu'il peut lire tout de suite.
    if existant.get("libre_acces") or nouveau.get("libre_acces"):
        fusion["libre_acces"] = True
        fusion["url_libre_acces"] = (fusion.get("url_libre_acces")
                                     or existant.get("url_libre_acces")
                                     or nouveau.get("url_libre_acces"))
    fusion["sources"] = sorted(set((existant.get("sources") or [existant.get("source")])
                                   + [nouveau.get("source")]) - {None})
    fusion["source"] = existant.get("source") if poids_e >= poids_n else nouveau.get("source")
    fusion["id"] = existant.get("id") or identifiant_stable(fusion)
    return fusion


def cle_dedoublonnage(doc: dict) -> str:
    """Clé de rapprochement entre sources, du plus fiable au moins fiable.

    L'identifiant d'objet numérique rapproche la grande majorité des cas : les
    cinq sources le portent pour la même publication, et Crossref le porte
    toujours. L'identifiant PubMed prend le relais pour les notices de sciences
    de la vie qui n'en ont pas, OpenAlex et HAL le reprenant l'un comme l'autre.

    Le rapprochement par titre n'intervient qu'à défaut de tout identifiant, et
    il inclut l'année : deux articles homonymes publiés à dix ans d'écart sont
    deux articles.
    """
    if doc.get("doi"):
        return "doi:" + doc["doi"]
    if doc.get("pmid"):
        return "pmid:" + str(doc["pmid"])
    titre = re.sub(r"[^a-z0-9]+", "", _sans_accent((doc.get("titre") or "").lower()))[:160]
    return f"titre:{titre}:{doc.get('annee') or ''}"
