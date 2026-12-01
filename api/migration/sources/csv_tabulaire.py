"""
Adaptateur source générique : fichiers CSV / tabulaires.

Couvre les exports que le SIGB sortant ne livre PAS en MARC : exemplaires,
usagers, et catalogues à plat. Le moteur de reprise (alignement BnF + règles)
ne voit que du pivot ; cet adaptateur transforme une ligne CSV en pivot.

Le format n'est pas figé dans le code : un *mapping* {colonne source → cible}
décrit l'export du client. Par convention, si aucun mapping n'est fourni, on
considère que l'en-tête de colonne EST déjà la cible (CSV « pivot direct »),
ce qui rend l'adaptateur testable et utilisable sans configuration.

Grammaire des cibles
--------------------
Notices (`read_notices`) :
  - ``"200$a"``           → zone 200, sous-zone ``a`` (indicateurs à blanc)
  - ``"200$a$2"``         → idem avec ind1=2 (ind2 à blanc) ; ``"200$a$2$1"`` pour les deux
  - ``"source_id"``       → identifiant de notice source
  - ``"ean"``             → ISBN/EAN (sinon déduit de 073$a puis 010$a)
  - ``"lot"``             → n° de lot (sinon déduit de la zone 990)
  - ``"type_doc"``        → type de document
Exemplaires (`read_exemplaires`) : la cible est un attribut d'ExemplairePivot
  (``code_barres``, ``notice_source_id``, ``site_code``, ``localisation_code``,
  ``section``, ``cote``, ``type_exemplaire``, ``statut``).
Données de gestion : la cible est de même un attribut du pivot correspondant,
  pour les fournisseurs (`read_fournisseurs`), les commandes et leurs lignes
  (`read_commandes`), les réservations (`read_reservations`) et l'historique de
  circulation (`read_circulation`). Chaque fonction énumère ses cibles.

Les colonnes sans cible (mapping → "" ou absente) sont conservées telles quelles
dans ``champs_locaux`` : aucune donnée source n'est perdue silencieusement.
"""
from __future__ import annotations
import csv
import io
import re
from typing import Optional

from ..pivot import (NoticePivot, Zone, SousZone, ExemplairePivot, FournisseurPivot,
                     CommandePivot, LigneCommandePivot, ReservationPivot,
                     EvenementCirculationPivot)
from ..lots import lot_from_notice

_DELIMITERS = [";", ",", "\t", "|"]
# Cible de zone UNIMARC : tag (3 chiffres) + $sous-zone [+ $ind1 [+ $ind2]]
_RE_ZONE_TARGET = re.compile(r"^(\d{3})\$([0-9a-zA-Z])(?:\$([0-9 ]))?(?:\$([0-9 ]))?$")

_EAN_ZONES = [("073", "a"), ("010", "a")]


def _decode(data: bytes) -> str:
    """Décode en UTF-8 (BOM toléré), repli latin-1 pour les vieux exports."""
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("latin-1")


def _reader(text: str) -> csv.DictReader:
    """DictReader avec délimiteur détecté (``;`` par défaut, exports FR)."""
    sample = text[:4096]
    delim = ";"
    try:
        delim = csv.Sniffer().sniff(sample, delimiters="".join(_DELIMITERS)).delimiter
    except csv.Error:
        # repli : le séparateur le plus fréquent sur la 1re ligne
        first = sample.splitlines()[0] if sample.splitlines() else ""
        delim = max(_DELIMITERS, key=first.count) if first else ";"
    return csv.DictReader(io.StringIO(text), delimiter=delim)


def _target(colonne: str, mapping: Optional[dict]) -> str:
    """Cible d'une colonne : via le mapping, sinon l'en-tête lui-même (pivot direct)."""
    if mapping:
        return (mapping.get(colonne) or "").strip()
    return colonne.strip()


def read_notices(data: bytes, mapping: Optional[dict] = None) -> list[NoticePivot]:
    """Construit une liste de NoticePivot à partir d'un CSV tabulaire.

    Chaque ligne = une notice. Les colonnes ciblant une zone (``200$a``…) sont
    regroupées par tag dans l'ordre de première apparition ; les sous-zones
    suivent l'ordre des colonnes.
    """
    text = _decode(data)
    notices: list[NoticePivot] = []
    for row in _reader(text):
        zones_par_tag: dict[str, Zone] = {}
        ordre: list[str] = []
        source_id = ean = type_doc = None
        lot_explicite: Optional[int] = None
        locaux: dict = {}

        for colonne, valeur in row.items():
            if colonne is None:
                continue
            valeur = (valeur or "").strip()
            cible = _target(colonne, mapping)
            if not cible:
                if valeur:
                    locaux[colonne] = valeur
                continue
            m = _RE_ZONE_TARGET.match(cible)
            if m:
                if not valeur:
                    continue
                tag, sz, ind1, ind2 = m.group(1), m.group(2), m.group(3), m.group(4)
                z = zones_par_tag.get(tag)
                if z is None:
                    z = Zone(code=tag, ind1=ind1 or " ", ind2=ind2 or " ")
                    zones_par_tag[tag] = z
                    ordre.append(tag)
                else:
                    if ind1:
                        z.ind1 = ind1
                    if ind2:
                        z.ind2 = ind2
                z.sous_zones.append(SousZone(code=sz, valeur=valeur))
            elif cible == "source_id":
                source_id = valeur or source_id
            elif cible == "ean":
                ean = valeur or ean
            elif cible == "type_doc":
                type_doc = valeur or type_doc
            elif cible == "lot":
                mlot = re.search(r"\d+", valeur or "")
                lot_explicite = int(mlot.group(0)) if mlot else lot_explicite
            else:
                # cible non reconnue : on n'invente pas, on conserve en local
                if valeur:
                    locaux[colonne] = valeur

        piv = NoticePivot(
            source_id=source_id or "",
            zones=[zones_par_tag[t] for t in ordre],
            type_doc=type_doc or "monographie",
            champs_locaux=locaux,
        )
        if not ean:
            for zc, sz in _EAN_ZONES:
                v = piv.valeur(zc, sz)
                if v:
                    ean = v
                    break
        piv.ean = ean
        piv.lot = lot_explicite if lot_explicite is not None else lot_from_notice(piv)
        notices.append(piv)
    return notices


# Attributs d'ExemplairePivot acceptés comme cibles (les autres → champs_locaux)
_EX_CHAMPS = {
    "code_barres", "notice_source_id", "site_code", "localisation_code",
    "section", "cote", "type_exemplaire", "statut",
}


def _champs(row: dict, mapping: Optional[dict], cibles: set) -> tuple[dict, dict]:
    """Range les cellules d'une ligne : d'un côté les cibles attendues, de l'autre
    les colonnes sans cible, gardées telles quelles."""
    champs: dict = {}
    locaux: dict = {}
    for colonne, valeur in row.items():
        if colonne is None:
            continue
        valeur = (valeur or "").strip()
        cible = _target(colonne, mapping)
        if cible in cibles:
            champs[cible] = valeur or None
        elif valeur:
            locaux[colonne] = valeur
    return champs, locaux


def _entier(champs: dict, locaux: dict, cle: str) -> Optional[int]:
    """Nombre entier d'une cellule. Une valeur illisible reste en clair dans les
    champs locaux : le chargeur dira ce qui manque, la source n'est pas retouchée."""
    brut = (champs.get(cle) or "").strip()
    if not brut:
        return None
    trouve = re.search(r"-?\d+", brut)
    if not trouve:
        locaux[cle] = brut
        return None
    return int(trouve.group(0))


def _decimal(champs: dict, locaux: dict, cle: str) -> Optional[float]:
    """Montant d'une cellule, virgule décimale et symbole monétaire tolérés."""
    brut = (champs.get(cle) or "").strip()
    if not brut:
        return None
    nettoye = re.sub(r"[\s\u00a0\u202f\u20ac]", "", brut).replace(",", ".")
    trouve = re.search(r"-?\d+(?:\.\d+)?", nettoye)
    if not trouve:
        locaux[cle] = brut
        return None
    return float(trouve.group(0))


def read_exemplaires(data: bytes, mapping: Optional[dict] = None) -> list[ExemplairePivot]:
    """Construit une liste d'ExemplairePivot à partir d'un CSV tabulaire.

    Une ligne = un exemplaire. ``code_barres`` et ``notice_source_id`` sont
    nécessaires au rattachement et à l'idempotence ; les colonnes non mappées
    sont conservées dans ``champs_locaux``.
    """
    text = _decode(data)
    exemplaires: list[ExemplairePivot] = []
    for row in _reader(text):
        champs, locaux = _champs(row, mapping, _EX_CHAMPS)
        exemplaires.append(ExemplairePivot(
            code_barres=champs.get("code_barres") or "",
            notice_source_id=champs.get("notice_source_id") or "",
            site_code=champs.get("site_code"),
            localisation_code=champs.get("localisation_code"),
            section=champs.get("section"),
            cote=champs.get("cote"),
            type_exemplaire=champs.get("type_exemplaire"),
            statut=champs.get("statut"),
            champs_locaux=locaux,
        ))
    return exemplaires


# ── Données de gestion ────────────────────────────────────────────────────────

_FOURNISSEUR_CHAMPS = {
    "source_id", "nom", "contact", "email", "telephone", "adresse",
    "remise_defaut", "notes",
}


def read_fournisseurs(data: bytes, mapping: Optional[dict] = None) -> list[FournisseurPivot]:
    """Construit une liste de FournisseurPivot à partir d'un CSV tabulaire.

    Une ligne = un fournisseur. ``nom`` est la seule cible indispensable ; sans
    ``source_id``, le nom fera la clé de correspondance au chargement.
    """
    text = _decode(data)
    fournisseurs: list[FournisseurPivot] = []
    for row in _reader(text):
        champs, locaux = _champs(row, mapping, _FOURNISSEUR_CHAMPS)
        fournisseurs.append(FournisseurPivot(
            source_id=champs.get("source_id") or "",
            nom=champs.get("nom"),
            contact=champs.get("contact"),
            email=champs.get("email"),
            telephone=champs.get("telephone"),
            adresse=champs.get("adresse"),
            remise_defaut=_decimal(champs, locaux, "remise_defaut"),
            notes=champs.get("notes"),
            champs_locaux=locaux,
        ))
    return fournisseurs


# Une ligne de l'export porte à la fois l'en-tête du bon et l'une de ses lignes :
# c'est la forme que prennent les états de commandes en cours des SIGB sortants.
_COMMANDE_CHAMPS = {
    "commande_source_id", "fournisseur_source_id", "numero", "date_commande",
    "statut_commande", "notes_commande",
    "ligne_source_id", "titre", "auteur", "isbn", "editeur", "notice_source_id",
    "quantite", "prix_unitaire", "remise_pct", "statut_ligne", "exercice",
}

_COMMANDE_ENTETE = {"commande_source_id", "fournisseur_source_id", "numero",
                    "date_commande", "statut_commande", "notes_commande"}


def read_commandes(data: bytes, mapping: Optional[dict] = None) -> list[CommandePivot]:
    """Construit une liste de CommandePivot à partir d'un CSV tabulaire.

    Une ligne du fichier = une ligne de commande ; les lignes d'un même bon sont
    regroupées sur ``commande_source_id``, à défaut sur ``numero``. Les colonnes
    d'en-tête répétées sur chaque ligne sont lues sur la première rencontrée.

    Une ligne sans identifiant propre en reçoit un, formé du bon et de son rang :
    le même fichier rejoué redonne les mêmes identifiants, donc les mêmes lignes.
    """
    text = _decode(data)
    commandes: dict[str, CommandePivot] = {}
    ordre: list[str] = []
    for row in _reader(text):
        champs, locaux = _champs(row, mapping, _COMMANDE_CHAMPS)
        cle = (champs.get("commande_source_id") or champs.get("numero") or "").strip()
        if not cle:
            # Sans clé de regroupement, la ligne devient un bon à elle seule :
            # elle partira au rapport d'erreurs si elle n'a pas non plus de numéro.
            cle = f"(sans numéro) {len(ordre) + 1}"
        cmd = commandes.get(cle)
        if cmd is None:
            cmd = CommandePivot(
                source_id=champs.get("commande_source_id") or champs.get("numero") or "",
                fournisseur_source_id=champs.get("fournisseur_source_id"),
                numero=champs.get("numero"),
                date_commande=champs.get("date_commande"),
                statut=champs.get("statut_commande"),
                notes=champs.get("notes_commande"),
                champs_locaux={},
            )
            commandes[cle] = cmd
            ordre.append(cle)
        # Les colonnes hors cible décrivent la ligne, pas le bon : elles suivent
        # la ligne, sauf quand le fichier ne porte aucune ligne exploitable.
        rang = len(cmd.lignes) + 1
        cmd.lignes.append(LigneCommandePivot(
            source_id=(champs.get("ligne_source_id") or f"{cle}#{rang}"),
            titre=champs.get("titre"),
            auteur=champs.get("auteur"),
            isbn=champs.get("isbn"),
            editeur=champs.get("editeur"),
            notice_source_id=champs.get("notice_source_id"),
            commande_source_id=cmd.source_id or cle,
            quantite=_entier(champs, locaux, "quantite"),
            prix_unitaire=_decimal(champs, locaux, "prix_unitaire"),
            remise_pct=_decimal(champs, locaux, "remise_pct"),
            statut=champs.get("statut_ligne"),
            exercice=_entier(champs, locaux, "exercice"),
            champs_locaux=locaux,
        ))
    return [commandes[c] for c in ordre]


_RESERVATION_CHAMPS = {
    "source_id", "usager_source_id", "notice_source_id", "exemplaire_source_id",
    "statut", "priorite", "date_resa", "date_disponible", "date_expiration",
    "site_code", "notes",
}


def read_reservations(data: bytes, mapping: Optional[dict] = None) -> list[ReservationPivot]:
    """Construit une liste de ReservationPivot à partir d'un CSV tabulaire.

    Une ligne = une demande. ``usager_source_id`` et l'un des deux identifiants
    de document sont nécessaires ; ``priorite`` porte le rang de la file, que le
    chargeur reprend tel quel pour ne pas rejouer l'ordre d'arrivée.
    """
    text = _decode(data)
    reservations: list[ReservationPivot] = []
    for row in _reader(text):
        champs, locaux = _champs(row, mapping, _RESERVATION_CHAMPS)
        reservations.append(ReservationPivot(
            source_id=champs.get("source_id"),
            usager_source_id=champs.get("usager_source_id"),
            notice_source_id=champs.get("notice_source_id"),
            exemplaire_source_id=champs.get("exemplaire_source_id"),
            statut=champs.get("statut"),
            priorite=_entier(champs, locaux, "priorite"),
            date_resa=champs.get("date_resa"),
            date_disponible=champs.get("date_disponible"),
            date_expiration=champs.get("date_expiration"),
            site_code=champs.get("site_code"),
            notes=champs.get("notes"),
            champs_locaux=locaux,
        ))
    return reservations


_CIRCULATION_CHAMPS = {
    "source_id", "exemplaire_source_id", "usager_source_id", "type_evenement",
    "date_evenement", "site_code", "details",
}


def read_circulation(data: bytes, mapping: Optional[dict] = None) -> list[EvenementCirculationPivot]:
    """Construit une liste d'EvenementCirculationPivot à partir d'un CSV tabulaire.

    Une ligne = un mouvement. ``exemplaire_source_id``, ``type_evenement`` et
    ``date_evenement`` sont nécessaires ; le lecteur manque sur les historiques
    que le système sortant a déjà anonymisés.
    """
    text = _decode(data)
    evenements: list[EvenementCirculationPivot] = []
    for row in _reader(text):
        champs, locaux = _champs(row, mapping, _CIRCULATION_CHAMPS)
        evenements.append(EvenementCirculationPivot(
            exemplaire_source_id=champs.get("exemplaire_source_id") or "",
            type_evenement=champs.get("type_evenement"),
            date_evenement=champs.get("date_evenement"),
            usager_source_id=champs.get("usager_source_id"),
            source_id=champs.get("source_id"),
            site_code=champs.get("site_code"),
            details=champs.get("details"),
            champs_locaux=locaux,
        ))
    return evenements
