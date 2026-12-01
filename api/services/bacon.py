"""Client de la base de connaissance nationale des ressources électroniques (BACON, ABES).

BACON publie, en accès libre et sans authentification, les listes de titres des
bouquets de revues et de livres numériques souscrits par les établissements
français, au format KBART. C'est la source de référence pour savoir ce que
contient un bouquet, et elle couvre les licences nationales comme les
abonnements négociés par les consortiums.

Deux points d'entrée suffisent, tous deux vérifiés le 30 juillet 2026 :

``/list.json``
    Catalogue des bouquets publiés, 1 565 à cette date. Chaque entrée porte un
    identifiant, un fournisseur, un type (revues ou livres) et une date de
    version.

``/package2kbart/{identifiant}.json``
    Contenu KBART d'un bouquet. L'identifiant s'écrit **sans le suffixe de
    date** présent dans le catalogue : la forme courte renvoie la version
    courante, ce qui est ce qu'on veut pour un rafraîchissement.

Le format renvoyé porte un piège : les valeurs absentes arrivent comme objet
vide et non comme chaîne vide. C'est ``services.kbart.valeur`` qui le neutralise,
pas ce module, pour que le traitement soit le même quelle que soit la source.
"""

import json
import re
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://bacon.abes.fr"
DELAI = 60
AGENT = "QuadriSIGB (bibliotheque; contact via l'etablissement)"

# Le catalogue suffixe les identifiants par leur date de version. La forme sans
# date désigne la version courante, la seule qu'on veuille rafraîchir.
_SUFFIXE_DATE = re.compile(r"_\d{4}-\d{2}-\d{2}$")


class ErreurBacon(RuntimeError):
    """Échec d'appel à BACON, avec un message affichable à un bibliothécaire."""


def identifiant_courant(package_id: str) -> str:
    """« CAIRN_GLOBAL_ALLJOURNALS_2026-07-28 » vers « CAIRN_GLOBAL_ALLJOURNALS »."""
    return _SUFFIXE_DATE.sub("", (package_id or "").strip())


def _appeler(chemin: str) -> dict:
    url = BASE + chemin
    req = urllib.request.Request(url, headers={"User-Agent": AGENT})
    try:
        with urllib.request.urlopen(req, timeout=DELAI) as r:
            return json.loads(r.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise ErreurBacon(
                "Ce bouquet n'est pas publié dans la base de connaissance nationale."
            ) from e
        raise ErreurBacon(
            f"La base de connaissance nationale a répondu {e.code}. Réessayez plus tard."
        ) from e
    except urllib.error.URLError as e:
        raise ErreurBacon(
            "La base de connaissance nationale est injoignable. Vérifiez l'accès au réseau."
        ) from e
    except json.JSONDecodeError as e:
        raise ErreurBacon("Réponse illisible de la base de connaissance nationale.") from e


def lister_bouquets(filtre: str = "", type_publication: str = "") -> list:
    """Catalogue des bouquets publiés.

    filtre             fragment cherché dans l'identifiant ou le nom du fournisseur
    type_publication   « serial » ou « monograph » pour ne garder qu'un type

    Chaque entrée renvoyée porte ``identifiant`` (forme courante, sans date) et
    ``identifiant_date`` (forme complète du catalogue), pour pouvoir afficher la
    version tout en interrogeant la bonne adresse.
    """
    d = _appeler("/list.json")
    try:
        entrees = d["bacon"]["query"]["results"]
    except (KeyError, TypeError) as e:
        raise ErreurBacon("Catalogue de la base de connaissance nationale illisible.") from e

    f = (filtre or "").strip().lower()
    sortie = []
    for e in entrees:
        el = e.get("element") or {}
        pid = el.get("package_id") or ""
        if not pid:
            continue
        if type_publication and el.get("type") != type_publication:
            continue
        if f and f not in pid.lower() and f not in (el.get("display_name") or "").lower():
            continue
        sortie.append({
            "identifiant": identifiant_courant(pid),
            "identifiant_date": pid,
            "fournisseur_code": el.get("provider"),
            "fournisseur_nom": el.get("display_name"),
            "nom": el.get("package"),
            "type_publication": el.get("type"),
            "version": el.get("date"),
            "certifie": el.get("label") == "Y",
        })
    sortie.sort(key=lambda x: (x["fournisseur_nom"] or "", x["nom"] or ""))
    return sortie


def kbart_du_bouquet(identifiant: str) -> list:
    """Lignes KBART brutes d'un bouquet, telles que BACON les renvoie.

    Aucune normalisation ici : c'est ``services.kbart.analyser_lignes`` qui s'en
    charge, afin qu'un fichier déposé par un fournisseur et un bouquet tiré de la
    base nationale suivent exactement le même chemin.
    """
    ident = identifiant_courant(identifiant)
    if not ident or not re.fullmatch(r"[A-Za-z0-9._\-]+", ident):
        raise ErreurBacon("Identifiant de bouquet invalide.")
    d = _appeler("/package2kbart/" + urllib.parse.quote(ident) + ".json")
    try:
        lignes = d["query"]["kbart"]
    except (KeyError, TypeError) as e:
        raise ErreurBacon(
            "Contenu du bouquet illisible dans la base de connaissance nationale."
        ) from e
    if isinstance(lignes, dict):     # un bouquet à titre unique arrive non enveloppé
        lignes = [lignes]
    return lignes or []
