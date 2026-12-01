"""Cellules d'un export bureautique : neutralise les formules venues des données.

Un tableur exécute comme une formule toute cellule qui commence par certains
caractères. Un titre de notice ou un commentaire saisi par un tiers ne doit pas
pouvoir agir sur le poste de l'agent qui ouvre l'export : une apostrophe en tête
fait lire la cellule comme du texte.
"""

AMORCES_DE_FORMULE = ("=", "+", "-", "@", "\t", "\r")


def cellule(valeur):
    """Rend la valeur à écrire ; seul un texte peut porter une formule, un nombre reste un nombre."""
    if isinstance(valeur, str) and valeur.startswith(AMORCES_DE_FORMULE):
        return "'" + valeur
    return valeur


def ligne(valeurs) -> list:
    """Applique `cellule` à tous les champs d'une ligne d'export."""
    return [cellule(v) for v in valeurs]
