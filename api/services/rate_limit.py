"""
Limiteur de débit en mémoire (anti-brute-force) pour les endpoints sensibles.

Fenêtre glissante par (clé logique + adresse IP). Suffisant pour un déploiement
mono-instance ; à remplacer par un backend partagé (Redis) en cas de scale-out.
"""
import os
import time
from collections import defaultdict, deque

from fastapi import Request, HTTPException, Depends

_buckets: dict[str, deque] = defaultdict(deque)


def nombre_mandataires() -> int:
    """Mandataires de confiance entre le visiteur et l'API (QSIGB_MANDATAIRES_CONFIANCE).

    Chacun ajoute à droite de X-Forwarded-For l'adresse qui l'a contacté. Le visiteur écrit ce
    qu'il veut à gauche, jamais à droite des maillons ajoutés par nos mandataires.
    Sans réglage, ou sur une valeur illisible, la fonction rend 1 : le maillon retenu ne se
    falsifie pas, quitte à désigner un mandataire intérieur si la chaîne compte davantage de sauts.
    0 écarte l'en-tête, pour une API exposée sans mandataire.
    """
    try:
        nombre = int(os.environ.get("QSIGB_MANDATAIRES_CONFIANCE", "1"))
    except ValueError:
        return 1
    return nombre if nombre >= 0 else 1


def _client_ip(request: Request) -> str:
    """Adresse fournie par le dernier mandataire de confiance, sinon celle du client direct."""
    nombre = nombre_mandataires()
    if nombre:
        maillons = [m.strip() for m in (request.headers.get("x-forwarded-for") or "").split(",") if m.strip()]
        if maillons:
            return maillons[-min(nombre, len(maillons))]
    return request.client.host if request.client else "?"


def check(request: Request, key: str, max_calls: int, window_s: int) -> None:
    ip = _client_ip(request)
    bucket = _buckets[f"{key}:{ip}"]
    now = time.monotonic()
    while bucket and bucket[0] <= now - window_s:
        bucket.popleft()
    if len(bucket) >= max_calls:
        raise HTTPException(status_code=429, detail="Trop de tentatives. Réessayez dans quelques minutes.")
    bucket.append(now)


def check_cle(key: str, max_calls: int, window_s: int) -> None:
    """Même fenêtre, indépendante de l'adresse : borne les essais sur un objet, une carte par exemple."""
    bucket = _buckets[key]
    now = time.monotonic()
    while bucket and bucket[0] <= now - window_s:
        bucket.popleft()
    if len(bucket) >= max_calls:
        raise HTTPException(status_code=429, detail="Trop de tentatives. Réessayez dans quelques minutes.")
    bucket.append(now)


def refuser_si_echecs(key: str, max_echecs: int, window_s: int) -> None:
    """Refuse quand la clé a déjà accumulé ses échecs dans la fenêtre. Ne compte rien."""
    bucket = _buckets[key]
    now = time.monotonic()
    while bucket and bucket[0] <= now - window_s:
        bucket.popleft()
    if len(bucket) >= max_echecs:
        raise HTTPException(status_code=429, detail="Trop de tentatives. Réessayez dans quelques minutes.")


def noter_echec(key: str) -> None:
    """Compte un échec sous la clé : seule une tentative manquée rapproche du refus."""
    _buckets[key].append(time.monotonic())


def limiter(key: str, max_calls: int, window_s: int):
    """Fabrique une dépendance FastAPI appliquant la limite à un endpoint."""
    def _dep(request: Request):
        check(request, key, max_calls, window_s)
    return _dep


# Limites prêtes à l'emploi pour l'authentification
auth_login = Depends(limiter("auth_login", max_calls=10, window_s=60))
auth_otp = Depends(limiter("auth_otp", max_calls=10, window_s=300))
