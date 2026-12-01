"""Marqueurs d'un paramètre secret, communs au masquage à l'écran et à l'archive de réversibilité."""

MARQUEURS_SECRETS = ("password", "_pwd", "_pass", "secret", "_key", "token", "api_key", "cle_api", "_cle", "jeton")


def est_cle_secrete(cle: str) -> bool:
    minuscule = (cle or "").lower()
    return any(m in minuscule for m in MARQUEURS_SECRETS)
