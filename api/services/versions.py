"""Numéro de version du produit : une seule source, le fichier VERSION à la racine de l'API.

Le numéro suit la forme majeure.mineure.corrective. Le manifeste du frontend porte le même numéro,
et `test_exploitation.py` vérifie que les deux concordent.
"""
import re
from pathlib import Path


def _lire() -> str:
    try:
        return (Path(__file__).resolve().parent.parent / "VERSION").read_text(encoding="utf-8").strip()
    except OSError:
        return "inconnue"


VERSION_PRODUIT = _lire()


_TITRE_VERSION = re.compile(r"^## (\d+\.\d+\.\d+) \((\d{4}-\d{2}-\d{2})\)\s*$")


def lire_journal() -> list:
    """Rend les versions de JOURNAL_DES_VERSIONS.md, la plus récente d'abord, comme le fichier les range."""
    try:
        lignes = (Path(__file__).resolve().parent.parent / "JOURNAL_DES_VERSIONS.md").read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    versions = []
    for ligne in lignes:
        titre = _TITRE_VERSION.match(ligne)
        if titre:
            versions.append({"numero": titre.group(1), "date": titre.group(2), "changements": []})
        elif versions and ligne.startswith("- "):
            versions[-1]["changements"].append(ligne[2:].strip())
    return versions
