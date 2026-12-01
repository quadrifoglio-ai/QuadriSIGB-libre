"""Analyseur KBART.

KBART est la norme d'échange des listes de titres entre éditeurs et
bibliothèques : un tableau à colonnes nommées, une ligne par titre, décrivant ce
que couvre un bouquet et où le lire. Les fichiers arrivent de deux sources, la
base de connaissance nationale de l'ABES et les fournisseurs eux-mêmes, et ils
sont irréguliers. Ce module ramène cette irrégularité à une forme unique.

Quatre irrégularités sont traitées, toutes observées sur des fichiers réels.

**Les valeurs vides ne le sont pas de la même façon.** BACON renvoie un objet
vide en JSON, les exports tabulés renvoient une chaîne vide, certains
fournisseurs écrivent « null » ou un tiret. Tout cela devient ``None``.

**L'ordre et la casse des colonnes varient.** On lit par nom, jamais par
position, et on normalise le nom, y compris les variantes connues.

**Les colonnes inconnues ne font pas échouer un import.** Elles sont signalées
dans le rapport et ignorées : un fournisseur qui ajoute une colonne ne doit pas
bloquer le chargement d'un bouquet de dix mille titres.

**Une ligne sans titre n'est pas un titre.** Elle est rejetée avec son numéro de
ligne, pour que le rapport dise laquelle et pourquoi.
"""

import csv
import io
import re

# Colonnes KBART reconnues. Ce sont les noms de la norme, repris tels quels comme
# noms de colonnes en base : pas de table de correspondance à maintenir.
CHAMPS_KBART = [
    "publication_title",
    "print_identifier",
    "online_identifier",
    "date_first_issue_online",
    "num_first_vol_online",
    "num_first_issue_online",
    "date_last_issue_online",
    "num_last_vol_online",
    "num_last_issue_online",
    "title_url",
    "first_author",
    "title_id",
    "embargo_info",
    "coverage_depth",
    "notes",
    "publisher_name",
    "publication_type",
    "date_monograph_published_print",
    "date_monograph_published_online",
    "monograph_volume",
    "monograph_edition",
    "first_editor",
    "parent_publication_title_id",
    "preceding_publication_title_id",
    "access_type",
]

# Variantes rencontrées. À gauche le nom normalisé de la source, à droite le champ.
SYNONYMES = {
    "bestppn": "best_ppn",
    "best_ppn": "best_ppn",
    "ppn": "best_ppn",
    "coverage_notes": "notes",
    "title": "publication_title",
    "journal_title": "publication_title",
    "issn": "print_identifier",
    "eissn": "online_identifier",
    "e_issn": "online_identifier",
    "isbn": "print_identifier",
    "eisbn": "online_identifier",
    "e_isbn": "online_identifier",
    "online_isbn": "online_identifier",
    "print_isbn": "print_identifier",
}

CHAMPS_CONNUS = set(CHAMPS_KBART) | {"best_ppn"}

# Valeurs qui signifient « rien », toutes ramenées à None.
VIDES = {"", "{}", "[]", "null", "none", "nil", "-", "--", "n/a", "na", "s.d."}

# Longueurs maximales des colonnes en base : on tronque plutôt que de faire
# échouer un import de dix mille lignes sur un titre anormalement long.
LONGUEURS = {
    "publication_title": 600,
    "print_identifier": 40,
    "online_identifier": 40,
    "date_first_issue_online": 20,
    "num_first_vol_online": 40,
    "num_first_issue_online": 40,
    "date_last_issue_online": 20,
    "num_last_vol_online": 40,
    "num_last_issue_online": 40,
    "title_url": 1000,
    "first_author": 300,
    "title_id": 200,
    "embargo_info": 60,
    "coverage_depth": 40,
    "publisher_name": 300,
    "publication_type": 20,
    "date_monograph_published_print": 20,
    "date_monograph_published_online": 20,
    "monograph_volume": 40,
    "monograph_edition": 60,
    "first_editor": 300,
    "parent_publication_title_id": 200,
    "preceding_publication_title_id": 200,
    "access_type": 10,
    "best_ppn": 20,
}


def normaliser_nom(nom) -> str:
    """« Date First Issue Online » et « date_first_issue_online » sont la même colonne."""
    if nom is None:
        return ""
    n = str(nom).strip().lower().lstrip("﻿")
    n = re.sub(r"[\s\-.]+", "_", n)
    n = re.sub(r"[^a-z0-9_]", "", n)
    n = re.sub(r"_+", "_", n).strip("_")
    return SYNONYMES.get(n, n)


def valeur(v):
    """Ramène toute forme de vide à None, et nettoie les espaces.

    Le cas de l'objet vide est celui de BACON en JSON : sans ce traitement, la
    base recevrait la chaîne « {} » comme s'il s'agissait d'un contenu.
    """
    if v is None:
        return None
    if isinstance(v, dict) or isinstance(v, list):
        return None if not v else str(v)
    s = str(v).strip()
    if s.lower() in VIDES:
        return None
    return s


def _tronquer(champ, v):
    lim = LONGUEURS.get(champ)
    if v is not None and lim and len(v) > lim:
        return v[:lim], True
    return v, False


def ligne_vers_titre(brut: dict):
    """Une ligne source vers un dictionnaire prêt pour re_titres.

    Renvoie (titre, avertissements). titre vaut None si la ligne n'est pas
    exploitable, c'est-à-dire si elle ne porte pas de titre de publication.
    """
    avertissements = []
    titre = {}
    inconnues = []

    for cle, val in brut.items():
        champ = normaliser_nom(cle)
        if not champ:
            continue
        if champ not in CHAMPS_CONNUS:
            inconnues.append(str(cle))
            continue
        v, tronque = _tronquer(champ, valeur(val))
        if tronque:
            avertissements.append(f"{champ} tronqué à {LONGUEURS[champ]} caractères")
        titre[champ] = v

    if inconnues:
        avertissements.append("colonnes ignorées : " + ", ".join(sorted(set(inconnues))))

    if not titre.get("publication_title"):
        return None, avertissements + ["ligne sans titre de publication"]

    for champ in CHAMPS_KBART:
        titre.setdefault(champ, None)
    titre.setdefault("best_ppn", None)
    return titre, avertissements


def analyser_lignes(lignes) -> dict:
    """Analyse une suite de dictionnaires (JSON de BACON ou fichier tabulé).

    Renvoie un rapport unique quelle que soit la source :
        titres    liste prête pour l'insertion
        rejets    [{ligne, motif}] — le numéro est celui de la source, en-tête compris
        alertes   avertissements dédoublonnés, avec leur nombre d'occurrences
    """
    titres, rejets, alertes = [], [], {}
    for i, brut in enumerate(lignes, start=2):   # 1 = en-tête dans un fichier tabulé
        titre, avs = ligne_vers_titre(brut)
        for a in avs:
            alertes[a] = alertes.get(a, 0) + 1
        if titre is None:
            rejets.append({"ligne": i, "motif": avs[-1] if avs else "ligne inexploitable"})
            continue
        titres.append(titre)
    return {
        "titres": titres,
        "rejets": rejets,
        "alertes": [{"message": m, "occurrences": n} for m, n in sorted(alertes.items())],
        "lignes_lues": len(titres) + len(rejets),
    }


def analyser_fichier(contenu: bytes, nom_fichier: str = "") -> dict:
    """Analyse un fichier KBART déposé par un fournisseur ou un bibliothécaire.

    Le séparateur est déduit de l'en-tête : KBART prescrit la tabulation, mais
    les exports en pratique arrivent aussi en point-virgule ou en virgule. Le
    déduire évite de le demander à l'utilisateur, qui ne le sait pas.
    """
    texte = contenu.decode("utf-8-sig", errors="replace")
    premiere = texte.split("\n", 1)[0] if texte else ""
    separateur = max(("\t", ";", ","), key=premiere.count)
    if premiere.count(separateur) == 0:
        return {
            "titres": [], "rejets": [],
            "alertes": [{"message": "fichier sans colonnes reconnaissables", "occurrences": 1}],
            "lignes_lues": 0,
            "nom_fichier": nom_fichier,
        }
    lecteur = csv.DictReader(io.StringIO(texte), delimiter=separateur)
    rapport = analyser_lignes(list(lecteur))
    rapport["nom_fichier"] = nom_fichier
    rapport["separateur"] = {"\t": "tabulation", ";": "point-virgule", ",": "virgule"}[separateur]
    return rapport


def cle_de_segment(titre: dict) -> str:
    """Clé d'une LIGNE de bouquet, et non d'un titre.

    KBART autorise plusieurs lignes pour un même titre, chacune décrivant une
    fenêtre d'accès distincte. Ce n'est pas un cas de bord : Cairn publie deux
    lignes par revue, l'une payante sur les années récentes, l'autre gratuite sur
    l'antériorité. Sur son bouquet de toutes les revues, 456 titres sur 1 226 sont
    dans ce cas, et les deux lignes divergent chaque fois.

    Rapprocher sur ``cle_de_titre`` à l'import ferait donc perdre une ligne sur
    deux, c'est-à-dire la moitié du modèle d'accès. La clé de segment ajoute ce
    qui distingue les lignes entre elles : type d'accès, embargo et bornes de
    couverture.
    """
    parties = [cle_de_titre(titre)]
    for champ in ("access_type", "embargo_info", "date_first_issue_online",
                  "date_last_issue_online", "coverage_depth"):
        v = titre.get(champ)
        parties.append(re.sub(r"[^a-z0-9]", "", str(v).lower()) if v else "")
    return "|".join(parties)


def cle_de_titre(titre: dict) -> str:
    """Clé de rapprochement d'un titre entre deux versions d'un même bouquet.

    L'ordre des candidats va du plus fiable au moins fiable : identifiant du
    fournisseur, puis identifiants normalisés, puis le titre lui-même en dernier
    recours. Sans cette clé, une mise à jour de bouquet effacerait et recréerait
    tous les titres, ce qui ferait perdre les rattachements aux notices locales.
    """
    for champ in ("title_id", "online_identifier", "print_identifier", "best_ppn"):
        v = titre.get(champ)
        if v:
            return f"{champ}:{re.sub(r'[^a-z0-9]', '', str(v).lower())}"
    t = (titre.get("publication_title") or "").lower()
    return "titre:" + re.sub(r"[^a-z0-9]", "", t)[:120]
