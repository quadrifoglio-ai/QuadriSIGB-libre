"""Moteurs de l'index central : le stockage est interchangeable, pas le métier.

L'index central n'a pas la même taille selon l'établissement qui l'ouvre. Une
médiathèque qui veut donner accès à quelques centaines de milliers de références
d'articles en libre accès n'a pas besoin de la même machine qu'une université qui
en indexe plusieurs centaines de millions. Plutôt que d'imposer l'infrastructure
la plus lourde à tout le monde, ou de promettre l'échelle avec un outil qui ne la
tient pas, le service métier ignore le moteur et parle à une interface commune.

Deux implémentations sont livrées :

- **meili** : Meilisearch, déjà présent dans le socle pour le catalogue. Aucune
  installation supplémentaire, excellent sur quelques millions de documents.
- **opensearch** : OpenSearch, pour les volumes où le premier ne suit plus.
  Agrégations natives, donc facettes calculées côté moteur, analyse française,
  et une exploitation en grappe que les directions des systèmes d'information
  connaissent.

Le choix se fait par le paramètre global « index_central_backend », sans toucher
au code. Les deux moteurs répondent exactement le même contrat :

    configurer()                     -> dict, création et réglage de l'index
    indexer(documents)               -> nombre de documents écrits
    chercher(requete, filtres, page, par_page, tri, facettes, depuis) -> dict
    obtenir(identifiant)             -> dict | None
    retrouver_par_cles(cles)         -> {clé de rapprochement: document}
    compter()                        -> int
    vider()                          -> None

``retrouver_par_cles`` sert au rapprochement entre sources : une même publication
arrive par OpenAlex, par Crossref et par HAL, et l'ingestion doit reconnaître
celle qu'elle porte déjà pour l'enrichir au lieu d'en écrire une deuxième.

Le résultat de `chercher` est identique quel que soit le moteur : total, liste de
résultats, distribution des facettes, durée. C'est ce qui permet d'écrire l'écran
une fois pour toutes.
"""

from __future__ import annotations

BACKEND_DEFAUT = "meili"
BACKENDS = ("meili", "opensearch")


def nom_backend() -> str:
    """Moteur retenu par l'établissement, « meili » à défaut."""
    from db import get_db_connection
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT valeur FROM parametres_globaux WHERE cle = %s",
                    ("index_central_backend",))
        row = cur.fetchone()
        cur.close()
    except Exception:
        return BACKEND_DEFAUT
    finally:
        conn.close()
    valeur = (row[0] if row else "") or ""
    return valeur if valeur in BACKENDS else BACKEND_DEFAUT


DESCRIPTIONS = {
    "meili": {
        "libelle": "Meilisearch",
        "resume": "Moteur déjà présent dans le socle pour le catalogue. Aucune "
                  "installation supplémentaire, réponses immédiates jusqu'à quelques "
                  "millions de références.",
        "conseil": "Convient aux établissements dont l'index central reste dans "
                   "l'ordre de quelques millions de références.",
    },
    "opensearch": {
        "libelle": "OpenSearch",
        "resume": "Moteur distribué, agrégations calculées côté serveur donc facettes "
                  "exactes sur de très grands volumes, analyse française, exploitation "
                  "en grappe.",
        "conseil": "À retenir au-delà de quelques millions de références, ou dès lors "
                   "que l'établissement veut répartir l'index sur plusieurs machines. "
                   "Demande un service OpenSearch joignable à l'adresse OPENSEARCH_URL.",
    },
}


def definir_backend(nom: str) -> str:
    """Enregistre le moteur retenu par l'établissement.

    Le changement de moteur ne déplace pas les documents : chaque moteur tient son
    propre index. Après une bascule, l'index du nouveau moteur se crée puis
    s'alimente par les chantiers d'ingestion, qui reprennent où ils en étaient.
    C'est dit à l'écran, pour qu'une bascule ne passe pas pour une perte.
    """
    if nom not in BACKENDS:
        raise ValueError(f"Moteur inconnu : {nom}")
    from db import get_db_connection
    conn = get_db_connection()
    try:
        cur = conn.cursor()
        cur.execute("""INSERT INTO parametres_globaux (cle, valeur)
                       VALUES (%s, %s)
                       ON DUPLICATE KEY UPDATE valeur = VALUES(valeur)""",
                    ("index_central_backend", nom))
        conn.commit()
        cur.close()
    finally:
        conn.close()
    return nom


def moteur(nom: str | None = None):
    """Module du moteur actif. Le nom permet de forcer un moteur, pour les tests."""
    choisi = nom or nom_backend()
    if choisi == "opensearch":
        from . import opensearch as m
    else:
        from . import meili as m
    return m
