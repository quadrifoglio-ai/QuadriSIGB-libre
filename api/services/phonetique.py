"""Clé phonétique du français, pour la recherche documentaire.

Le moteur tolère une ou deux fautes de frappe, mais une faute d'orthographe peut
s'éloigner bien davantage de la graphie : « filosofie » pour « philosophie »,
« Rimbo » pour « Rimbaud ». Chaque mot reçoit donc une clé qui note ce qu'on
entend : le moteur compare ces clés quand la recherche ordinaire rend trop peu.

Le calcul ne dépend d'aucune bibliothèque et ne consulte aucune base : deux
graphies homophones donnent la même clé, à l'indexation comme à la requête.
"""
from __future__ import annotations

import re
import unicodedata

# Remplacements appliqués dans l'ordre : le plus long et le plus spécifique d'abord.
_REGLES = [
    (r"sch", "X"), (r"ch", "X"), (r"sh", "X"),
    (r"ph", "f"),
    (r"qu", "k"), (r"q", "k"),
    (r"gu(?=[eiy])", "g"),
    (r"g(?=[eiy])", "j"),
    (r"c(?=[eiy])", "s"),
    (r"ç", "s"),
    (r"ck", "k"), (r"cc", "k"), (r"c", "k"),
    (r"gn", "n"),
    (r"(?<=[aeiouy])ill", "i"),
    (r"t(?=ion)", "s"),
    (r"(?<=[aeiouy])s(?=[aeiouy])", "z"),
    (r"x", "ks"),
    (r"w", "v"),
    (r"y", "i"),
    (r"h", ""),
    # Voyelles composées, avant les nasales qui les réemploient
    (r"eau|aux|au", "o"),
    (r"oin", "wE"),
    (r"oi", "wa"),
    (r"ou", "u"),
    (r"(?:ain|ein|aim|eim|in|im|un|um|yn|ym)(?![aeiouy])", "E"),
    (r"(?:an|am|en|em)(?![aeiouy])", "A"),
    (r"(?:on|om)(?![aeiouy])", "O"),
    (r"ai|ei|ey|ay|er$|et$|ez$", "e"),
]
_REGLES = [(re.compile(motif), remplacement) for motif, remplacement in _REGLES]

_FINALES_MUETTES = "stdpzxe"
# Aucun mot d'un catalogue n'atteint cette longueur : au-delà, la saisie n'a plus de son à noter.
LONGUEUR_MAX_MOT = 64
_REDOUBLEMENT = re.compile(r"(.)\1+")
_MOT = re.compile(r"[^\W\d_]+|\d+", re.UNICODE)


def _sans_accent(mot: str) -> str:
    """Retire les accents en gardant la cédille, qui change le son."""
    garde = mot.replace("ç", "\0")
    plat = unicodedata.normalize("NFKD", garde)
    plat = "".join(c for c in plat if not unicodedata.combining(c))
    return plat.replace("\0", "ç").replace("œ", "e").replace("æ", "e")


def cle_mot(mot: str) -> str:
    """Clé phonétique d'un mot ; un nombre reste tel quel."""
    brut = (mot or "").strip().lower()[:LONGUEUR_MAX_MOT]
    if not brut:
        return ""
    if brut.isdigit():
        return brut
    forme = _sans_accent(brut)
    forme = _REDOUBLEMENT.sub(r"\1", forme)
    for motif, remplacement in _REGLES:
        forme = motif.sub(remplacement, forme)
    if len(forme) > 2:
        forme = forme.rstrip(_FINALES_MUETTES) or forme
    return _REDOUBLEMENT.sub(r"\1", forme).lower()


def cle_texte(texte: str) -> str:
    """Clés de tous les mots d'un texte, séparées par une espace."""
    cles = (cle_mot(m) for m in _MOT.findall(texte or ""))
    return " ".join(c for c in cles if c)
