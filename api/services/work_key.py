"""Calcul de la clé d'œuvre (work_key) pour le regroupement par œuvre au catalogue.

Approche « FRBRisation à l'affichage » : on regroupe les manifestations (éditions)
d'une même œuvre sans modèle LRM en base. La clé est dérivée des données UNIMARC
existantes : auteur principal (forme retenue de l'autorité de préférence) + titre
uniforme (zone 500) ou, à défaut, titre propre (zone 200).

Les règles de rapprochement ne sont plus figées : elles sont décrites par le
dictionnaire ``REGLES_DEFAUT`` et modifiables depuis l'administration, ce que le
module ``services.regroupement`` se charge de lire et d'écrire. Le présent module
ne contient que le calcul, sans base de données, pour qu'il reste testable seul.

Règle de prudence conservée par défaut : on ne produit une clé que si auteur ET
titre sont disponibles ; sinon None (la notice reste seule). Mieux vaut
sous-regrouper que mal regrouper.
"""
import hashlib
import re
import unicodedata

# Articles initiaux retirés avant comparaison (FR + langues courantes du catalogue)
_ARTICLES = {
    "le", "la", "les", "l", "un", "une", "des", "du", "de", "d",
    "the", "a", "an", "der", "die", "das", "el", "los", "las", "il", "lo",
}

# Traitement de la provenance (agence de catalogage, sous-zone 801$b) :
#   « ignoree »   : la provenance n'entre pas dans la clé, deux notices d'origines
#                   différentes se regroupent si elles décrivent le même texte ;
#   « identique » : deux notices ne se regroupent que si elles viennent de la même
#                   agence, ce qui isole chaque réservoir dans ses propres œuvres ;
#   « isolees »   : seules les agences énumérées dans « provenances_isolees » sont
#                   tenues à l'écart, les autres se regroupent entre elles.
MODES_PROVENANCE = ("ignoree", "identique", "isolees")

REGLES_DEFAUT: dict = {
    "actif": True,
    "titre_uniforme_prioritaire": True,
    "auteur_obligatoire": True,
    "retirer_articles_initiaux": True,
    "provenance": "ignoree",
    "provenances_isolees": [],
    # Un état de collection ne se regroupe pas : rassembler des périodiques sous
    # une même œuvre produirait une entrée unique pour des collections distinctes.
    "types_doc_exclus": ["periodique"],
}


def _liste_de_chaines(valeur) -> list:
    if valeur is None:
        return []
    if isinstance(valeur, str):
        valeur = valeur.split(",")
    sortie = []
    for element in valeur:
        texte = str(element or "").strip()
        if texte and texte not in sortie:
            sortie.append(texte)
    return sortie


def _booleen(valeur, defaut: bool) -> bool:
    if valeur is None:
        return defaut
    if isinstance(valeur, bool):
        return valeur
    if isinstance(valeur, (int, float)):
        return bool(valeur)
    return str(valeur).strip().lower() in ("1", "true", "vrai", "oui", "on")


def normaliser_regles(brut) -> dict:
    """Complète et assainit un jeu de règles, quel qu'en soit l'état d'origine.

    Une règle absente reprend sa valeur par défaut, une valeur aberrante est
    ramenée dans le domaine admis. Le reste du produit peut donc lire le résultat
    sans jamais vérifier quoi que ce soit.
    """
    brut = brut if isinstance(brut, dict) else {}
    regles = dict(REGLES_DEFAUT)
    for cle in ("actif", "titre_uniforme_prioritaire", "auteur_obligatoire",
                "retirer_articles_initiaux"):
        regles[cle] = _booleen(brut.get(cle), REGLES_DEFAUT[cle])
    mode = str(brut.get("provenance") or REGLES_DEFAUT["provenance"]).strip().lower()
    regles["provenance"] = mode if mode in MODES_PROVENANCE else REGLES_DEFAUT["provenance"]
    # Une clé absente reprend son défaut ; une liste explicitement vide reste vide,
    # sans quoi on ne pourrait jamais lever une exclusion depuis l'écran de réglage.
    if "provenances_isolees" in brut:
        regles["provenances_isolees"] = _liste_de_chaines(brut["provenances_isolees"])
    else:
        regles["provenances_isolees"] = list(REGLES_DEFAUT["provenances_isolees"])
    if "types_doc_exclus" in brut:
        regles["types_doc_exclus"] = [t.lower() for t in
                                      _liste_de_chaines(brut["types_doc_exclus"])]
    else:
        regles["types_doc_exclus"] = list(REGLES_DEFAUT["types_doc_exclus"])
    return regles


def normalize(s: str, retirer_articles: bool = True) -> str:
    """Minuscule, sans accents, sans ponctuation, articles initiaux retirés."""
    if not s:
        return ""
    s = s.lower().strip()
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    s = re.sub(r"[^a-z0-9\s]", " ", s)
    tokens = [t for t in s.split() if t]
    if retirer_articles:
        while tokens and tokens[0] in _ARTICLES:
            tokens.pop(0)
    return " ".join(tokens)


def _discriminant_provenance(provenance: str | None, regles: dict) -> str:
    """Fragment ajouté à la clé pour tenir compte de l'origine de la notice."""
    mode = regles["provenance"]
    if mode == "ignoree":
        return ""
    valeur = normalize(provenance or "", retirer_articles=False)
    if mode == "identique":
        # Une notice sans mention d'agence forme son propre groupe d'origine
        # plutôt que de rejoindre arbitrairement l'une des agences connues.
        return valeur or "sans_provenance"
    isolees = {normalize(p, retirer_articles=False) for p in regles["provenances_isolees"]}
    return valeur if valeur and valeur in isolees else ""


def calculer_cle(auteur: str | None = None,
                 titre_uniforme: str | None = None,
                 titre_propre: str | None = None,
                 provenance: str | None = None,
                 type_doc: str | None = None,
                 regles: dict | None = None) -> str | None:
    """Clé d'œuvre déterministe, ou None si les règles interdisent le regroupement.

    Le résultat ne dépend que des arguments : c'est ce qui permet de rejouer le
    calcul sur un catalogue entier et d'obtenir exactement le même découpage.
    """
    regles = normaliser_regles(regles if regles is not None else REGLES_DEFAUT)
    if not regles["actif"]:
        return None
    if type_doc and str(type_doc).lower() in regles["types_doc_exclus"]:
        return None

    if regles["titre_uniforme_prioritaire"]:
        titre = titre_uniforme or titre_propre
    else:
        titre = titre_propre or titre_uniforme

    articles = regles["retirer_articles_initiaux"]
    na = normalize(auteur or "", retirer_articles=articles)
    nt = normalize(titre or "", retirer_articles=articles)
    if regles["auteur_obligatoire"] and not na:
        return None
    if not nt:
        return None

    raw = f"{na}::{nt}"
    discriminant = _discriminant_provenance(provenance, regles)
    if discriminant:
        raw = f"{raw}::{discriminant}"
    return "w" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def compute_work_key(auteur: str | None,
                     titre_uniforme: str | None,
                     titre_propre: str | None) -> str | None:
    """Clé d'œuvre selon les règles livrées par défaut (auteur ET titre requis)."""
    return calculer_cle(auteur=auteur, titre_uniforme=titre_uniforme,
                        titre_propre=titre_propre)
