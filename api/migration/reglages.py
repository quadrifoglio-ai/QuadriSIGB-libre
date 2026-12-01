"""Réglages d'une campagne de reprise : dédoublonnage, recouvrement, collisions, rétention.

Tout se règle à l'écran et se conserve en base. Les valeurs ci-dessous ne servent qu'au
premier affichage : un établissement les remplace, et une clé nouvelle du produit
complète les réglages déjà enregistrés sans les écraser.
"""
from __future__ import annotations

import copy
import json

_ZONES_MONOGRAPHIE = ["010", "100", "101", "102", "105", "106", "200", "205", "210", "214", "215",
                      "225", "300", "320", "330", "410", "6XX", "7XX"]

DEFAUT = {
    "dedoublonnage": {
        "actif": True,
        "criteres": [{"cle": "isbn", "actif": True}, {"cle": "ean", "actif": True},
                     {"cle": "issn", "actif": True}, {"cle": "titre_auteur_annee", "actif": False}],
        "verifier_titre": True,
        "seuil_titre": 0.5,
        "meme_base": False,
        "zones_a_cumuler": ["606", "610", "676", "686"],
    },
    "recouvrement": {
        "actif": True,
        "profils": [
            {"nom": "Imprimés", "types_doc": ["monographie", "texte_imprime"], "lots": [], "collections": [],
             "source": "bnf", "cles": ["isbn", "ean"], "exiger": ["titre", "auteur", "date"],
             "zones_ecrasees": _ZONES_MONOGRAPHIE},
            {"nom": "Périodiques", "types_doc": ["periodique"], "lots": [], "collections": [],
             "source": "bnf", "cles": ["issn"], "exiger": ["titre"],
             "zones_ecrasees": ["011", "101", "102", "110", "200", "207", "210", "215", "326", "6XX", "7XX"]},
            {"nom": "Musique et films", "types_doc": ["musique", "document_sonore", "video", "dvd", "multimedia"],
             "lots": [], "collections": [], "source": "fournisseur_puis_bnf", "cles": ["ean", "isbn"],
             "exiger": ["titre"], "zones_ecrasees": ["071", "073", "101", "102", "126", "200", "210", "215", "6XX", "7XX"]},
            {"nom": "Autres documents", "types_doc": [], "lots": [], "collections": [], "source": "bnf",
             "cles": ["isbn", "issn", "ean"], "exiger": ["titre"], "zones_ecrasees": _ZONES_MONOGRAPHIE},
        ],
    },
    "blanc_montmayeur": {
        "actif": False,
        "marqueurs": ["blanc-montmayeur", "blanc montmayeur", "bm"],
        "zones": ["606"],
        "sous_zone": "2",
        "exclusions": [],
        "conserver_sans_rameau": True,
    },
    "collisions": {"code_barres": "suspendre", "numero_carte": "suspendre"},
    "historique": {"depuis": "", "reprendre_lecteur": True},
    "autorites": {"deriver": True, "rameau_marqueurs": ["rameau"]},
    "exemplaires_995": {"f": "code_barres", "k": "cote", "e": "section", "b": "site_code", "r": "type_exemplaire",
                        "d": "statut", "o": "code_statistique", "u": "note", "c": "proprietaire"},
    "verification_autorites": {"frequence_jours": 0, "lot": 2000},
}

POLITIQUES_COLLISION = ("suspendre", "prefixer")
SOURCES_RECOUVREMENT = ("bnf", "fournisseur", "fournisseur_puis_bnf", "bnf_puis_fournisseur", "aucune")
CLES_RECOUVREMENT = ("isbn", "issn", "ean")
CRITERES_DOUBLON = ("isbn", "ean", "issn", "titre_auteur_annee")
CHAMPS_COLLECTION = ("section", "type_exemplaire", "code_statistique", "localisation", "type_doc", "terme")


def _completer(valeur, defaut):
    if isinstance(defaut, dict) and isinstance(valeur, dict):
        sortie = dict(valeur)
        for cle, val in defaut.items():
            sortie[cle] = _completer(valeur[cle], val) if cle in valeur else copy.deepcopy(val)
        return sortie
    return valeur


def lire(conn) -> dict:
    cur = conn.cursor()
    cur.execute("SELECT valeur FROM reprise_reglages WHERE cle='campagne'")
    ligne = cur.fetchone()
    cur.close()
    valeurs = json.loads(ligne[0]) if ligne else {}
    valeurs.pop("rameau_maj", None)
    return _completer(valeurs, DEFAUT)


def valider(r: dict) -> list[str]:
    """Rend les erreurs d'un jeu de réglages, en français, pour l'écran."""
    erreurs = []
    malformees = [cle for cle, defaut in DEFAUT.items() if isinstance(defaut, dict) and not isinstance(r.get(cle), dict)]
    if malformees:
        return [f"Réglages mal formés : {', '.join(malformees)}."]
    for cle in ("code_barres", "numero_carte"):
        if r["collisions"].get(cle) not in POLITIQUES_COLLISION:
            erreurs.append(f"Politique de collision inconnue pour {cle}.")
    for critere in r["dedoublonnage"].get("criteres", []):
        if critere.get("cle") not in CRITERES_DOUBLON:
            erreurs.append(f"Critère de dédoublonnage inconnu : {critere.get('cle')}.")
    try:
        if not 0 <= float(r["dedoublonnage"].get("seuil_titre", 0)) <= 1:
            erreurs.append("Le seuil de ressemblance des titres se situe entre 0 et 1.")
    except (TypeError, ValueError):
        erreurs.append("Le seuil de ressemblance des titres doit être un nombre.")
    for profil in r["recouvrement"].get("profils", []):
        if profil.get("source") not in SOURCES_RECOUVREMENT:
            erreurs.append(f"Profil « {profil.get('nom')} » : source inconnue.")
        for cle in profil.get("cles", []):
            if cle not in CLES_RECOUVREMENT:
                erreurs.append(f"Profil « {profil.get('nom')} » : clé inconnue {cle}.")
    for exclusion in r["blanc_montmayeur"].get("exclusions", []):
        if exclusion.get("champ") not in CHAMPS_COLLECTION:
            erreurs.append(f"Exclusion Blanc-Montmayeur : champ inconnu {exclusion.get('champ')}.")
    for champ, libelle in (("frequence_jours", "La fréquence de vérification"), ("lot", "La taille du lot")):
        if not str(r["verification_autorites"].get(champ, "")).isdigit():
            erreurs.append(f"{libelle} des autorités doit être un nombre entier positif.")
    depuis = (r["historique"].get("depuis") or "").strip()
    if depuis and not (len(depuis) == 10 and depuis[4] == "-" and depuis[7] == "-"):
        erreurs.append("La date de début de l'historique s'écrit AAAA-MM-JJ.")
    return erreurs


def ecrire(conn, r: dict) -> dict:
    complet = _completer(r, DEFAUT)
    cur = conn.cursor()
    cur.execute("INSERT INTO reprise_reglages (cle, valeur) VALUES ('campagne', %s) "
                "ON DUPLICATE KEY UPDATE valeur=VALUES(valeur)", (json.dumps(complet, ensure_ascii=False),))
    conn.commit()
    cur.close()
    return complet
