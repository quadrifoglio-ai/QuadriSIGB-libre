"""
Modèle pivot de reprise — représentation interne neutre vers laquelle toute
source (ISO2709, CSV, ONIX, Orphée) est normalisée avant chargement. Le chargeur
final ne voit que le pivot ; les adaptateurs de sources produisent du pivot.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class SousZone:
    code: str
    valeur: str


@dataclass
class Zone:
    code: str
    ind1: str = " "
    ind2: str = " "
    sous_zones: list[SousZone] = field(default_factory=list)

    def premiere(self, sz_code: str) -> Optional[str]:
        for sz in self.sous_zones:
            if sz.code == sz_code:
                return sz.valeur
        return None


@dataclass
class NoticePivot:
    source_id: str                       # n° de notice bibliographique Sierra (b…)
    zones: list[Zone] = field(default_factory=list)
    type_doc: str = "monographie"
    lot: Optional[int] = None            # n° de lot (zone 990), pilote la conversion
    ean: Optional[str] = None
    # données complémentaires (en-tête / cartouche Sierra, fournies en CSV)
    champs_locaux: dict = field(default_factory=dict)

    def zone(self, code: str) -> Optional[Zone]:
        for z in self.zones:
            if z.code == code:
                return z
        return None

    def valeur(self, code: str, sz: str) -> Optional[str]:
        z = self.zone(code)
        return z.premiere(sz) if z else None


@dataclass
class ExemplairePivot:
    code_barres: str
    notice_source_id: str
    site_code: Optional[str] = None
    localisation_code: Optional[str] = None      # code localisation Sierra (→ nœud arbre)
    section: Optional[str] = None
    cote: Optional[str] = None
    cote_type: Optional[str] = None              # dewey, pcdm4, cdu, nlm, maison
    type_exemplaire: Optional[str] = None
    statut: Optional[str] = None
    # Zones locales de l'établissement d'origine. Un SIGB quitté porte presque
    # toujours des champs maison ; les reprendre évite de perdre le travail de
    # marquage accumulé, que rien d'autre ne consigne.
    zone_locale_1: Optional[str] = None
    zone_locale_2: Optional[str] = None
    zone_locale_3: Optional[str] = None
    champs_locaux: dict = field(default_factory=dict)
    # Champs de gestion que portent les exemplaires d'un SIGB quitté.
    source_id: Optional[str] = None              # identifiant d'exemplaire dans la source
    fascicule_source_id: Optional[str] = None    # fascicule bulletiné auquel il appartient
    localisation_libelle: Optional[str] = None
    pret_possible: Optional[int] = None
    reservable: Optional[int] = None
    date_acquisition: Optional[str] = None
    prix: Optional[float] = None
    note: Optional[str] = None
    note_interne: Optional[str] = None
    code_statistique: Optional[str] = None
    origine_acquisition: Optional[str] = None
    code_gestion: Optional[str] = None
    numero_inventaire: Optional[str] = None
    tomaison: Optional[str] = None
    date_derniere_circulation: Optional[str] = None
    termes: list = field(default_factory=list)   # (thésaurus, code) des autorités locales


@dataclass
class UsagerPivot:
    source_id: str
    nom: Optional[str] = None
    prenom: Optional[str] = None
    email: Optional[str] = None
    type_lecteur: Optional[str] = None
    site_inscription: Optional[str] = None
    champs_locaux: dict = field(default_factory=dict)
    # Fiche d'inscription complète. Les attributs absents laissent la colonne vide.
    numero_carte: Optional[str] = None
    type_usager: Optional[str] = None            # individuel / collectivite
    raison_sociale: Optional[str] = None
    date_naissance: Optional[str] = None
    sexe: Optional[str] = None
    telephone: Optional[str] = None
    adresse: Optional[str] = None
    complement: Optional[str] = None
    code_postal: Optional[str] = None
    ville: Optional[str] = None
    pays: Optional[str] = None
    csp: Optional[str] = None
    code_quartier: Optional[str] = None
    etablissement: Optional[str] = None
    classe: Optional[str] = None
    type_abonnement_id: Optional[int] = None
    date_inscription: Optional[str] = None
    date_expiration: Optional[str] = None
    actif: Optional[int] = None
    accept_mail: Optional[int] = None
    accept_sms: Optional[int] = None
    note: Optional[str] = None


@dataclass
class PretPivot:
    exemplaire_code_barres: str
    usager_source_id: str
    date_pret: Optional[str] = None
    date_retour_prevue: Optional[str] = None
    nb_prolongations: Optional[int] = None


@dataclass
class PeriodiquePivot:
    source_id: str                       # notice « c » (cardex)
    notice_titre_source_id: Optional[str] = None
    abonnement: dict = field(default_factory=dict)
    etat_collection: list[str] = field(default_factory=list)   # zones 866
    politique_conservation: Optional[str] = None               # zone 843


@dataclass
class FournisseurPivot:
    source_id: str                       # code fournisseur du système sortant
    nom: Optional[str] = None
    contact: Optional[str] = None
    email: Optional[str] = None
    telephone: Optional[str] = None
    adresse: Optional[str] = None
    remise_defaut: Optional[float] = None    # remise contractuelle, en pourcentage
    notes: Optional[str] = None
    actif: bool = True
    champs_locaux: dict = field(default_factory=dict)


@dataclass
class LigneCommandePivot:
    """Une ligne d'un bon de commande. Le titre commandé ne renvoie pas forcément
    à une notice du catalogue : une commande en cours porte souvent un document
    que personne n'a encore catalogué."""
    source_id: str                       # identifiant de ligne dans la source
    titre: Optional[str] = None
    auteur: Optional[str] = None
    isbn: Optional[str] = None
    editeur: Optional[str] = None
    notice_source_id: Optional[str] = None   # notice du catalogue, quand la source la porte
    commande_source_id: Optional[str] = None
    quantite: Optional[int] = None
    prix_unitaire: Optional[float] = None
    remise_pct: Optional[float] = None
    statut: Optional[str] = None             # en_attente / recue / annulee
    exercice: Optional[int] = None           # exercice budgétaire de l'engagement
    champs_locaux: dict = field(default_factory=dict)


@dataclass
class CommandePivot:
    source_id: str                       # n° de bon dans le système sortant
    fournisseur_source_id: Optional[str] = None
    numero: Optional[str] = None
    date_commande: Optional[str] = None
    statut: Optional[str] = None         # brouillon / envoyee / partielle / recue / cloturee
    notes: Optional[str] = None
    lignes: list[LigneCommandePivot] = field(default_factory=list)
    champs_locaux: dict = field(default_factory=dict)


@dataclass
class ReservationPivot:
    """Réservation en cours. La demande porte sur une notice ; l'exemplaire n'est
    renseigné que par les sources qui réservent au document physique."""
    source_id: Optional[str] = None
    usager_source_id: Optional[str] = None
    notice_source_id: Optional[str] = None
    exemplaire_source_id: Optional[str] = None
    statut: Optional[str] = None         # en_attente / disponible / en_transit / suspendue…
    priorite: Optional[int] = None       # rang dans la file d'attente
    date_resa: Optional[str] = None
    date_disponible: Optional[str] = None
    date_expiration: Optional[str] = None
    site_code: Optional[str] = None
    notes: Optional[str] = None
    champs_locaux: dict = field(default_factory=dict)


@dataclass
class EvenementCirculationPivot:
    """Un mouvement du journal de circulation : prêt, retour, prolongation,
    transit, perte ou désherbage. L'usager manque sur les historiques déjà
    anonymisés par le système sortant ; le mouvement compte quand même."""
    exemplaire_source_id: str
    type_evenement: Optional[str] = None
    date_evenement: Optional[str] = None
    usager_source_id: Optional[str] = None
    source_id: Optional[str] = None
    site_code: Optional[str] = None
    details: Optional[str] = None
    champs_locaux: dict = field(default_factory=dict)
