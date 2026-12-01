"""Recherche unique sur le catalogue local et sur l'index central.

Une recherche de découverte pose une seule question à deux fonds de nature
différente : ce que la bibliothèque détient, décrit notice par notice, et ce qui
existe dans la littérature savante, décrit référence par référence. Ce module
interroge les deux avec la même requête et renvoie les deux ensembles, chacun
avec son total.

**Les résultats ne sont pas fondus en une liste unique.** Deux moteurs classent
sur des scores incomparables : les mêler produirait un ordre arbitraire qui
donnerait à un article de revue l'air d'un livre du magasin. Le lecteur reçoit
donc les deux ensembles côte à côte, ce qui est aussi la façon dont il raisonne :
« est-ce que nous l'avons » n'est pas « est-ce que cela existe ».

**Les facettes communes, elles, sont bien fusionnées.** L'année et la langue ont
le même sens des deux côtés, et un filtre posé sur elles s'applique aux deux
fonds. Cela demande une traduction, car le catalogue décrit ses langues par le
code à trois lettres de la norme bibliographique tandis que les métadonnées
savantes emploient le code à deux lettres. Sans cette traduction, cocher
« Français » viderait l'un des deux volets.

Les autres facettes restent propres à chaque fonds : le type de document d'un
catalogue et le type d'une publication savante ne recouvrent pas le même
vocabulaire, et prétendre le contraire donnerait des compteurs faux.
"""

from __future__ import annotations

import logging

import search_sync

logger = logging.getLogger(__name__)

# L'accès à l'index central passe par une indirection : le module qui le porte
# ouvre une connexion à la base dès son chargement, et cette recherche doit
# rester vérifiable sans base ni moteur.


def chercher_index(requete: str, **kw) -> dict:
    from services import index_central_moteur as moteur
    return moteur.rechercher(requete, **kw)


# Axes de facettes qui ont le même sens des deux côtés, avec le nom qu'ils
# portent dans chaque fonds.
FACETTES_COMMUNES = {
    "annee": {"catalogue": "date_pub", "index": "annee"},
    "langue": {"catalogue": "langue", "index": "langue"},
}

# Code à deux lettres des métadonnées savantes vers le code à trois lettres des
# notices bibliographiques. La liste couvre les langues effectivement présentes
# dans les collections françaises ; une langue absente de la table n'est pas
# traduite et le filtre ne s'applique alors qu'au fonds qui la connaît, plutôt
# que de vider l'autre par une correspondance inventée.
LANGUES_DEUX_VERS_TROIS = {
    "fr": "fre", "en": "eng", "de": "ger", "es": "spa", "it": "ita",
    "pt": "por", "nl": "dut", "ru": "rus", "zh": "chi", "ja": "jpn",
    "ar": "ara", "la": "lat", "el": "gre", "pl": "pol", "sv": "swe",
    "da": "dan", "no": "nor", "fi": "fin", "tr": "tur", "he": "heb",
    "cs": "cze", "hu": "hun", "ro": "rum", "ca": "cat", "uk": "ukr",
}
LANGUES_TROIS_VERS_DEUX = {v: k for k, v in LANGUES_DEUX_VERS_TROIS.items()}


def langue_catalogue(code: str) -> str:
    """Code de langue tel que le catalogue l'écrit."""
    c = (code or "").strip().lower()
    return LANGUES_DEUX_VERS_TROIS.get(c, c)


def langue_index(code: str) -> str:
    """Code de langue tel que l'index central l'écrit."""
    c = (code or "").strip().lower()
    return LANGUES_TROIS_VERS_DEUX.get(c, c)


def _echappe(valeur: str) -> str:
    """Valeur utilisable dans un filtre du moteur du catalogue."""
    return str(valeur).replace("\\", "\\\\").replace('"', '\\"')


def filtre_catalogue(annees: list | None, langues: list | None) -> str:
    """Filtre du catalogue à partir des facettes communes.

    Plusieurs valeurs d'un même axe s'additionnent, deux axes se croisent : cocher
    2024 puis 2025 donne les deux années, et y ajouter « Français » restreint ces
    deux années au français.
    """
    clauses = ['statut = "valide"']
    if annees:
        clauses.append("(" + " OR ".join(f'date_pub = "{_echappe(a)}"' for a in annees) + ")")
    if langues:
        codes = [langue_catalogue(l) for l in langues]
        clauses.append("(" + " OR ".join(f'langue = "{_echappe(c)}"' for c in codes) + ")")
    return " AND ".join(clauses)


def _resultat_catalogue(hit: dict) -> dict:
    """Notice du catalogue réduite à ce que la page de résultats affiche."""
    return {
        "id": hit.get("id"),
        "titre": hit.get("titre") or "Sans titre",
        "auteur": hit.get("auteur"),
        "annee": hit.get("annee") or hit.get("date_pub"),
        "type_doc": hit.get("type_doc"),
        "nb_exemplaires": hit.get("nb_exemplaires"),
        "nb_disponibles": hit.get("nb_disponibles"),
    }


def chercher_catalogue(requete: str, *, annees=None, langues=None,
                       page: int = 1, par_page: int = 10) -> dict:
    """Interroge le catalogue local. Une indisponibilité du moteur n'est pas fatale.

    Si le moteur du catalogue ne répond pas, la recherche sur l'index central se
    poursuit et l'écran signale que le volet du catalogue est momentanément
    absent. L'inverse serait une panne totale pour une panne partielle.
    """
    params = {
        "filter": filtre_catalogue(annees, langues),
        "facets": ["date_pub", "langue"],
        "limit": par_page,
        "offset": (page - 1) * par_page,
    }
    try:
        brut = search_sync.get_index().search(requete or "", params)
    except Exception as e:  # noqa: BLE001 — toute panne du moteur se traite pareil
        logger.warning("Catalogue de découverte : moteur indisponible (%s)", e)
        return {"total": 0, "resultats": [], "facettes": {}, "indisponible": True,
                "message": "Le moteur du catalogue est momentanément indisponible."}

    distribution = brut.get("facetDistribution", {}) or {}
    return {
        "total": brut.get("estimatedTotalHits", 0),
        "resultats": [_resultat_catalogue(h) for h in brut.get("hits", [])],
        "facettes": {"annee": distribution.get("date_pub", {}),
                     "langue": distribution.get("langue", {})},
        "indisponible": False,
    }


def fusionner_facettes(cote_catalogue: dict, cote_index: dict) -> dict:
    """Additionne les compteurs des deux fonds sur les axes communs.

    Les langues sont ramenées au code à deux lettres, qui est celui que l'écran
    affiche en toutes lettres. Une valeur présente d'un seul côté garde son
    compte : elle existe, simplement pas partout.
    """
    fusion: dict = {}
    for axe in FACETTES_COMMUNES:
        compte: dict = {}
        for cote in (cote_catalogue or {}, cote_index or {}):
            for valeur, nb in (cote.get(axe) or {}).items():
                cle = langue_index(valeur) if axe == "langue" else str(valeur)
                compte[cle] = compte.get(cle, 0) + int(nb or 0)
        fusion[axe] = dict(sorted(compte.items(), key=lambda kv: (-kv[1], kv[0]))[:20])
    return fusion


def rechercher(requete: str, *, annees=None, langues=None, facettes_index=None,
               page: int = 1, par_page: int = 10, portee: str = "tout",
               tri: str = "", accessible_seulement: bool = False) -> dict:
    """Une requête, deux fonds, des facettes communes sur l'année et la langue.

    La portée permet de n'interroger qu'un fonds : un lecteur qui sait déjà
    chercher un article ne veut pas attendre le catalogue, et réciproquement.
    """
    annees = [a for a in (annees or []) if str(a).strip()]
    langues = [l for l in (langues or []) if str(l).strip()]

    catalogue = ({"total": 0, "resultats": [], "facettes": {}, "indisponible": False}
                 if portee == "index"
                 else chercher_catalogue(requete, annees=annees, langues=langues,
                                         page=page, par_page=par_page))

    if portee == "catalogue":
        index = {"total": 0, "resultats": [], "facettes": {}}
    else:
        filtres = dict(facettes_index or {})
        if annees:
            filtres["annee"] = [int(a) for a in annees if str(a).isdigit()]
        if langues:
            filtres["langue"] = [langue_index(l) for l in langues]
        index = chercher_index(requete, filtres=filtres, page=page, par_page=par_page,
                               tri=tri, accessible_seulement=accessible_seulement)

    return {
        "requete": requete,
        "page": page,
        "par_page": par_page,
        "portee": portee,
        "catalogue": catalogue,
        "index": index,
        "facettes_communes": fusionner_facettes(catalogue.get("facettes"),
                                                index.get("facettes")),
    }
