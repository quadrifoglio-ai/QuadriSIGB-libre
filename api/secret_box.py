"""Chiffrement au repos des secrets de tiers (clés SMS, La Poste, secrets webhook).

Les secrets stockés en base sont chiffrés avec une clé symétrique (Fernet / AES-128-CBC + HMAC)
qui ne se trouve PAS en base : elle vient de la variable d'environnement QSIGB_SECRET_ENC_KEY,
ou à défaut est dérivée de SECRET_KEY. Un dump de la base seule ne révèle donc aucun secret.

Rétrocompatible : les valeurs déjà stockées en clair (sans préfixe) sont renvoyées telles quelles
en lecture et rechiffrées au prochain enregistrement.
"""
import os
import base64
import hashlib
from functools import lru_cache

from cryptography.fernet import Fernet, InvalidToken

_PREFIX = "enc:v1:"


@lru_cache(maxsize=1)
def _fernet() -> Fernet:
    key = os.getenv("QSIGB_SECRET_ENC_KEY")
    if key:
        return Fernet(key.encode())
    # Dérivation déterministe depuis SECRET_KEY (obligatoire en production, cf. auth.py)
    from auth import SECRET_KEY
    derived = base64.urlsafe_b64encode(
        hashlib.sha256(("secretbox:" + SECRET_KEY).encode()).digest()
    )
    return Fernet(derived)


def encrypt(value):
    """Chiffre une chaîne pour stockage. None/'' inchangés ; déjà chiffré -> inchangé."""
    if value is None or value == "":
        return value
    if isinstance(value, str) and value.startswith(_PREFIX):
        return value
    token = _fernet().encrypt(str(value).encode()).decode()
    return _PREFIX + token


def decrypt(value):
    """Déchiffre une valeur stockée. Valeur en clair (legacy) ou vide -> renvoyée telle quelle."""
    if not value or not isinstance(value, str) or not value.startswith(_PREFIX):
        return value
    try:
        return _fernet().decrypt(value[len(_PREFIX):].encode()).decode()
    except InvalidToken:
        # Clé changée ou donnée corrompue : on ne casse pas l'appelant.
        return value


# ── Secrets liés à leur usage ────────────────────────────────────────────────
# Le mot de passe du hub Dilicom et celui du compte de service de l'annuaire sont chiffrés avec
# une clé dérivée de leur usage. Un chiffré de l'un ne se déchiffre jamais comme l'autre : un
# administrateur qui collerait dans un champ le chiffré d'un autre secret n'obtiendrait rien. Le
# chiffrement est strict : la saisie est toujours chiffrée telle quelle, jamais reconnue comme
# déjà chiffrée.
_PREFIXE_USAGE = "enc:u1:"
PREFIXES = ("enc:",)


class SecretRefuse(ValueError):
    """Saisie qui ressemble à un chiffré : elle n'est jamais admise comme secret."""


@lru_cache(maxsize=16)
def _fernet_usage(usage: str) -> Fernet:
    import hmac
    cle = os.getenv("QSIGB_SECRET_ENC_KEY")
    if cle:
        matiere = cle.encode()
    else:
        from auth import SECRET_KEY
        matiere = ("secretbox:" + SECRET_KEY).encode()
    derivee = hmac.new(matiere, ("secretbox-usage:" + usage).encode(), hashlib.sha256).digest()
    return Fernet(base64.urlsafe_b64encode(derivee))


def controler_saisie(valeur) -> None:
    """Refuse une saisie qui porte un préfixe de chiffré : seul un secret en clair s'enregistre."""
    if isinstance(valeur, str) and valeur.strip().lower().startswith(PREFIXES):
        raise SecretRefuse("Saisissez le mot de passe lui-même, jamais une valeur chiffrée.")


def chiffrer_pour(usage: str, valeur) -> str:
    """Chiffre strictement la saisie pour un usage. Vide reste vide ; un préfixe de chiffré est refusé."""
    if valeur is None or valeur == "":
        return ""
    controler_saisie(valeur)
    return _PREFIXE_USAGE + _fernet_usage(usage).encrypt(str(valeur).encode()).decode()


def dechiffrer_pour(usage: str, valeur) -> str:
    """Déchiffre une valeur stockée pour son usage.

    Une valeur en clair (saisie avant le chiffrement, que la migration convertit) est rendue telle
    quelle. Un chiffré d'un autre usage, un chiffré de l'ancien format ou une donnée corrompue
    rendent une chaîne vide : rien de lisible ne part vers un serveur.
    """
    if not valeur or not isinstance(valeur, str):
        return ""
    if not valeur.startswith(PREFIXES):
        return valeur
    if not valeur.startswith(_PREFIXE_USAGE):
        return ""
    try:
        return _fernet_usage(usage).decrypt(valeur[len(_PREFIXE_USAGE):].encode()).decode()
    except InvalidToken:
        return ""


def lier_a_son_usage(usage: str, stocke):
    """Forme stockée d'un secret existant, convertie au chiffrement lié à son usage.

    En clair ou chiffré à l'ancien format (`enc:v1:`) : rechiffré pour son usage, sans perte. Déjà
    lié : inchangé. Ancien chiffré illisible : None, la valeur est laissée en place.
    """
    if not stocke or not isinstance(stocke, str) or stocke.startswith(_PREFIXE_USAGE):
        return stocke
    if stocke.startswith(_PREFIX):
        clair = decrypt(stocke)
        if clair == stocke:
            return None
    elif stocke.startswith(PREFIXES):
        return None
    else:
        clair = stocke
    return _PREFIXE_USAGE + _fernet_usage(usage).encrypt(clair.encode()).decode()
