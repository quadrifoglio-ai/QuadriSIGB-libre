"""Connecteur d'impression : file CUPS jointe par le protocole IPP.

Le service parle IPP 1.1 directement sur HTTP : le conteneur de l'API n'a besoin
ni du paquet cups-client ni d'un pilote. CUPS reçoit le document, le convertit et
le transmet à l'imprimante qui porte la file désignée par l'adresse.
"""
import struct
from urllib.parse import urlsplit, urlunsplit

import httpx

OP_PRINT_JOB = 0x0002
OP_GET_JOB_ATTRIBUTES = 0x0009
OP_GET_PRINTER_ATTRIBUTES = 0x000B

GROUPE_OPERATION = 0x01
GROUPE_TRAVAIL = 0x02
FIN = 0x03

T_ENTIER = 0x21
T_ENUM = 0x23
T_NOM = 0x42
T_MOTCLE = 0x44
T_URI = 0x45
T_CHARSET = 0x47
T_LANGUE = 0x48
T_FORMAT = 0x49

ETATS_IMPRIMANTE = {3: "disponible", 4: "en cours d'impression", 5: "arrêtée"}
# Code IPP d'un travail : valeur rendue au module d'impression.
ETATS_TRAVAIL = {3: "envoye", 4: "envoye", 5: "envoye", 6: "envoye",
                 7: "annule", 8: "erreur", 9: "imprime"}


class ErreurImpression(Exception):
    """La file n'a pas pu recevoir ou décrire le travail."""


def adresses(url: str) -> tuple:
    """Rend (adresse HTTP à joindre, identifiant ipp:// de la file)."""
    morceaux = urlsplit((url or "").strip())
    correspondances = {"ipp": ("http", "ipp"), "http": ("http", "ipp"),
                       "ipps": ("https", "ipps"), "https": ("https", "ipps")}
    if morceaux.scheme not in correspondances or not morceaux.hostname or not morceaux.path.strip("/"):
        raise ErreurImpression("Adresse de file invalide : attendu ipp://serveur:631/printers/nom")
    web, ipp = correspondances[morceaux.scheme]
    port = morceaux.port or 631
    hote = f"{morceaux.hostname}:{port}"
    return (urlunsplit((web, hote, morceaux.path, "", "")),
            urlunsplit((ipp, hote, morceaux.path, "", "")))


def _attribut(tag: int, nom: str, valeur: bytes) -> bytes:
    nom_octets = nom.encode()
    return (struct.pack(">BH", tag, len(nom_octets)) + nom_octets
            + struct.pack(">H", len(valeur)) + valeur)


def _texte(tag: int, nom: str, valeur: str) -> bytes:
    return _attribut(tag, nom, valeur.encode("utf-8"))


def _entier(nom: str, valeur: int) -> bytes:
    return _attribut(T_ENTIER, nom, struct.pack(">i", valeur))


def _requete(operation: int, uri: str, utilisateur: str, attributs: bytes = b"",
             travail: bytes = b"") -> bytes:
    corps = struct.pack(">BBHI", 1, 1, operation, 1) + bytes([GROUPE_OPERATION])
    corps += _texte(T_CHARSET, "attributes-charset", "utf-8")
    corps += _texte(T_LANGUE, "attributes-natural-language", "fr")
    corps += _texte(T_URI, "printer-uri", uri)
    corps += _texte(T_NOM, "requesting-user-name", utilisateur or "anonyme")
    corps += attributs
    if travail:
        corps += bytes([GROUPE_TRAVAIL]) + travail
    return corps + bytes([FIN])


def lire_reponse(contenu: bytes) -> tuple:
    """Décode une réponse IPP : (code de statut, {attribut: [valeurs]})."""
    if len(contenu) < 9:
        raise ErreurImpression("Réponse IPP tronquée")
    statut = struct.unpack(">H", contenu[2:4])[0]
    attributs: dict = {}
    position, dernier = 8, None
    while position < len(contenu):
        tag = contenu[position]
        position += 1
        if tag == FIN:
            break
        if tag < 0x10:
            continue
        lg_nom = struct.unpack(">H", contenu[position:position + 2])[0]
        position += 2
        nom = contenu[position:position + lg_nom].decode("utf-8", "replace")
        position += lg_nom
        lg_valeur = struct.unpack(">H", contenu[position:position + 2])[0]
        position += 2
        brut = contenu[position:position + lg_valeur]
        position += lg_valeur
        if tag in (T_ENTIER, T_ENUM) and lg_valeur == 4:
            valeur = struct.unpack(">i", brut)[0]
        else:
            valeur = brut.decode("utf-8", "replace")
        dernier = nom or dernier
        attributs.setdefault(dernier, []).append(valeur)
    return statut, attributs


def _appeler(url_web: str, requete: bytes, delai: float) -> tuple:
    try:
        reponse = httpx.post(url_web, content=requete, timeout=delai,
                             headers={"Content-Type": "application/ipp"})
    except httpx.HTTPError as erreur:
        raise ErreurImpression(f"File d'impression injoignable : {erreur.__class__.__name__}") from erreur
    if reponse.status_code != 200:
        raise ErreurImpression(f"La file a répondu par le code HTTP {reponse.status_code}")
    statut, attributs = lire_reponse(reponse.content)
    if statut >= 0x0100:
        message = (attributs.get("status-message") or [""])[0]
        raise ErreurImpression(f"La file a refusé la demande (code IPP 0x{statut:04x}) {message}".strip())
    return statut, attributs


def etat_file(url: str, utilisateur: str, delai: float = 8) -> dict:
    """Interroge la file : nom, état, formats acceptés."""
    web, uri = adresses(url)
    _, attributs = _appeler(web, _requete(OP_GET_PRINTER_ATTRIBUTES, uri, utilisateur), delai)
    etat = (attributs.get("printer-state") or [None])[0]
    return {
        "nom": (attributs.get("printer-name") or [""])[0],
        "etat": ETATS_IMPRIMANTE.get(etat, "inconnu"),
        "message": (attributs.get("printer-state-message") or [""])[0],
        "formats": attributs.get("document-format-supported") or [],
    }


def envoyer(url: str, utilisateur: str, nom_travail: str, document: bytes, type_mime: str,
            copies: int = 1, couleur: bool = False, recto_verso: bool = False,
            delai: float = 30) -> int:
    """Soumet un document à la file et rend le numéro de travail attribué par CUPS."""
    web, uri = adresses(url)
    attributs = _texte(T_NOM, "job-name", nom_travail[:200]) + _texte(T_FORMAT, "document-format", type_mime)
    travail = _entier("copies", copies)
    travail += _texte(T_MOTCLE, "print-color-mode", "color" if couleur else "monochrome")
    travail += _texte(T_MOTCLE, "sides", "two-sided-long-edge" if recto_verso else "one-sided")
    _, reponse = _appeler(web, _requete(OP_PRINT_JOB, uri, utilisateur, attributs, travail) + document, delai)
    numero = (reponse.get("job-id") or [None])[0]
    if not isinstance(numero, int):
        raise ErreurImpression("La file n'a pas rendu de numéro de travail")
    return numero


def etat_travail(url: str, utilisateur: str, numero: int, delai: float = 8) -> str:
    """Rend l'état d'un travail : envoye, imprime, annule ou erreur."""
    web, uri = adresses(url)
    requete = _requete(OP_GET_JOB_ATTRIBUTES, uri, utilisateur, _entier("job-id", numero))
    _, attributs = _appeler(web, requete, delai)
    return ETATS_TRAVAIL.get((attributs.get("job-state") or [None])[0], "envoye")
