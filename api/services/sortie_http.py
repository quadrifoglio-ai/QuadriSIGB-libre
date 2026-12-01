"""Sorties du serveur vers une adresse réglée à l'écran : jamais vers une machine interne.

L'adresse est résolue, chaque résultat contrôlé, puis la connexion part vers l'adresse IP
contrôlée, avec le nom d'origine pour TLS : un nom qui changerait de cible entre le contrôle
et la connexion ne peut donc pas ramener le serveur sur son propre réseau.
"""
from contextlib import contextmanager
import ipaddress
import os
import socket
import time
from typing import NamedTuple
from urllib.parse import urljoin, urlparse, urlunparse

import httpx

PLAFOND_OCTETS = 5 * 1024 * 1024
DELAI_MAX_SECONDES = 15


@contextmanager
def _flux(methode: str, cible: str, **options):
    """Flux d'une seule requête. `extensions` n'existe que sur le client, non sur `httpx.stream`."""
    with httpx.Client() as client:
        with client.stream(methode, cible, **options) as reponse:
            yield reponse


class AdresseRefusee(ValueError):
    """Adresse qui n'est pas du https vers une destination publique."""


def _reseaux_autorises() -> list:
    """Réseaux internes que l'hébergeur ouvre, par sa configuration et jamais à l'écran."""
    reseaux = []
    for bloc in (os.getenv("QS_SORTIE_RESEAUX_AUTORISES") or "").split(","):
        if bloc.strip():
            try:
                reseaux.append(ipaddress.ip_network(bloc.strip(), strict=False))
            except ValueError:
                continue
    return reseaux


def _publique(ip_texte: str) -> bool:
    ip = ipaddress.ip_address(ip_texte.split("%")[0])
    if getattr(ip, "ipv4_mapped", None):
        ip = ip.ipv4_mapped
    if ip.is_global and not ip.is_multicast:
        return True
    # La boucle locale et la liaison restent fermées : aucun réglage ne ramène le serveur sur
    # lui-même ni sur le service de métadonnées de l'hébergeur.
    if ip.is_loopback or ip.is_link_local or ip.is_unspecified or ip.is_multicast:
        return False
    return any(ip.version == r.version and ip in r for r in _reseaux_autorises())


def verifier_adresse(url: str, resolution_exigee: bool = True, schemas: tuple = ("https",)) -> str | None:
    """Rend l'adresse IP publique à joindre, ou lève AdresseRefusee.

    `resolution_exigee=False` sert à l'enregistrement d'un réglage : un nom qui ne se
    résout pas encore passe, et sera contrôlé de nouveau à chaque appel.
    """
    adresse = urlparse(url)
    if adresse.scheme not in schemas or not adresse.hostname:
        raise AdresseRefusee("L'adresse doit commencer par " + " ou ".join(f"{s}://" for s in schemas) + ".")
    try:
        trouvees = socket.getaddrinfo(adresse.hostname, adresse.port or (443 if adresse.scheme == "https" else 80),
                                      type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError):
        if resolution_exigee:
            raise AdresseRefusee("Ce nom de serveur ne se résout pas.")
        return None
    ips = [t[4][0] for t in trouvees]
    if not ips or not all(_publique(ip) for ip in ips):
        raise AdresseRefusee("Cette adresse désigne une machine privée ou locale.")
    return ips[0]


def lire(url: str, delai: float = 5, plafond: int = PLAFOND_OCTETS, entetes: dict | None = None) -> str:
    """Lit une adresse publique en https, dans une limite de taille et de temps totale."""
    ip = verifier_adresse(url)
    adresse = urlparse(url)
    hote_ip = f"[{ip}]" if ":" in ip else ip
    port = f":{adresse.port}" if adresse.port else ""
    cible = urlunparse(adresse._replace(netloc=f"{hote_ip}{port}"))
    delai = max(1, min(delai, DELAI_MAX_SECONDES))
    echeance = time.monotonic() + delai
    morceaux, total = [], 0
    with _flux("GET", cible, timeout=delai, follow_redirects=False,
                      headers={**(entetes or {}), "Host": f"{adresse.hostname}{port}"},
                      extensions={"sni_hostname": adresse.hostname}) as reponse:
        reponse.raise_for_status()
        for morceau in reponse.iter_bytes():
            total += len(morceau)
            if total > plafond:
                raise ValueError("Flux trop volumineux.")
            if time.monotonic() > echeance:
                raise TimeoutError("Flux trop lent.")
            morceaux.append(morceau)
        encodage = reponse.encoding or "utf-8"
    return b"".join(morceaux).decode(encodage, "replace")


class Reponse(NamedTuple):
    statut: int
    contenu: bytes
    encodage: str


def demander(methode: str, url: str, *, schemas: tuple = ("https",), delai: float = DELAI_MAX_SECONDES,
             plafond: int = PLAFOND_OCTETS, redirections: int = 3, contenu: bytes | None = None,
             entetes: dict | None = None, delai_max: float = 60) -> Reponse:
    """Appelle une adresse orientable par un agent, sans jamais joindre une machine interne.

    Chaque saut résout son nom, contrôle le résultat et se connecte à l'adresse IP contrôlée.
    Une redirection repasse par le même contrôle, dans la limite de `redirections`. Le délai
    et la taille valent pour l'appel entier, redirections comprises. Rend le statut final
    sans lever d'erreur : l'appelant décide de ce qu'il en fait.
    """
    delai = max(1, min(delai, delai_max))
    echeance = time.monotonic() + delai
    courante = url
    for _saut in range(max(0, redirections) + 1):
        ip = verifier_adresse(courante, schemas=schemas)
        adresse = urlparse(courante)
        hote_ip = f"[{ip}]" if ":" in ip else ip
        port = f":{adresse.port}" if adresse.port else ""
        cible = urlunparse(adresse._replace(netloc=f"{hote_ip}{port}"))
        options = {"sni_hostname": adresse.hostname} if adresse.scheme == "https" else {}
        reste = max(0.5, echeance - time.monotonic())
        with _flux(methode, cible, timeout=reste, follow_redirects=False, content=contenu,
                          headers={**(entetes or {}), "Host": f"{adresse.hostname}{port}"},
                          extensions=options) as reponse:
            destination = reponse.headers.get("location")
            if reponse.status_code in (301, 302, 303, 307, 308) and destination:
                courante = urljoin(courante, destination)
                continue
            morceaux, total = [], 0
            for morceau in reponse.iter_bytes():
                total += len(morceau)
                if total > plafond:
                    raise ValueError("Réponse trop volumineuse.")
                if time.monotonic() > echeance:
                    raise TimeoutError("Réponse trop lente.")
                morceaux.append(morceau)
            return Reponse(reponse.status_code, b"".join(morceaux), reponse.encoding or "utf-8")
    raise ValueError("Trop de redirections.")
