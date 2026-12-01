// UNIMARC Autorités : référentiel complet
// Source : IFLA UNIMARC Manual Authorities Format, 2009 edition + updates
// Blocs 0-8 couverts

export type TypeAutorite = 'NP' | 'NCA' | 'NG' | 'NF' | 'TU' | 'NT' | 'VM' | 'SF' | 'SC'

export const TYPES_AUTORITE: Record<TypeAutorite, string> = {
  NP:  'Nom de personne',
  NCA: 'Nom de collectivité / réunion',
  NG:  'Nom géographique',
  NF:  'Nom de famille',
  TU:  'Titre uniforme',
  NT:  'Nom/Titre (combiné)',
  VM:  'Vedette-matière',
  SF:  'Subdivision de forme',
  SC:  'Subdivision chronologique',
}

// Zone vedette principale par type
export const ZONE_VEDETTE: Record<TypeAutorite, string> = {
  NP: '200', NCA: '210', NG: '215', NF: '220',
  TU: '230', NT: '240', VM: '250', SF: '260', SC: '280',
}

export interface SousZoneDefA {
  code: string
  label: string
  repeatable?: boolean
}

export interface ZoneDefA {
  code: string
  label: string
  bloc: string  // '0'..'8'
  repeatable?: boolean
  applicableTo?: TypeAutorite[]  // undefined = tous types
  isVedette?: boolean            // zone vedette principale
  sousZones: SousZoneDefA[]
  ind1?: { label: string; values: Record<string, string> }
  ind2?: { label: string; values: Record<string, string> }
}

export const FAMILLES_AUTO = [
  { code: '0', label: '0xx : Identification' },
  { code: '1', label: '1xx : Informations codées' },
  { code: '2', label: '2xx : Vedette principale' },
  { code: '3', label: '3xx : Notes et renvois' },
  { code: '4', label: '4xx : Formes rejetées (EP)' },
  { code: '5', label: '5xx : Voir aussi (VA)' },
  { code: '6', label: '6xx : Classification' },
  { code: '7', label: '7xx : Responsabilité' },
  { code: '8', label: '8xx : Usage international' },
]

export const ZONES_AUTO: ZoneDefA[] = [

  // ─── 0xx Identification ────────────────────────────────────────────────────

  {
    code: '001', label: 'Numéro d\'identifiant notice autorité', bloc: '0',
    repeatable: false, sousZones: []
  },
  {
    code: '003', label: 'Identifiant persistant (URI)', bloc: '0',
    repeatable: false,
    sousZones: [{ code: 'a', label: 'URI' }]
  },
  {
    code: '005', label: 'Date et heure de mise à jour', bloc: '0',
    repeatable: false, sousZones: []
  },
  {
    code: '010', label: 'ISNI', bloc: '0', repeatable: true,
    sousZones: [
      { code: 'a', label: 'ISNI' },
      { code: 'z', label: 'ISNI erroné ou annulé' },
    ]
  },
  {
    code: '015', label: 'Numéro d\'autorité national', bloc: '0', repeatable: true,
    sousZones: [
      { code: 'a', label: 'Numéro (ex: IdRef)' },
      { code: 'b', label: 'Code de l\'agence' },
      { code: 'c', label: 'Date de transaction' },
    ]
  },
  {
    code: '016', label: 'Numéro BnF / Bibliothèque nationale', bloc: '0', repeatable: true,
    sousZones: [
      { code: 'a', label: 'Numéro' },
      { code: 'b', label: 'Code de l\'agence' },
      { code: 'c', label: 'Date' },
    ]
  },
  {
    code: '035', label: 'Identifiant dans un autre système', bloc: '0', repeatable: true,
    sousZones: [
      { code: 'a', label: 'Identifiant' },
      { code: 'b', label: 'Code de l\'organisation' },
    ]
  },

  // ─── 1xx Informations codées ───────────────────────────────────────────────

  {
    code: '100', label: 'Données codées générales (NP)', bloc: '1',
    repeatable: false, applicableTo: ['NP'],
    sousZones: [
      { code: 'a', label: 'Données codées (35 caractères ISO)' },
    ]
  },
  {
    code: '101', label: 'Langue de l\'entité', bloc: '1', repeatable: false,
    sousZones: [
      { code: 'a', label: 'Langue principale (ISO 639-2)' },
      { code: 'c', label: 'Langue des titres associés' },
    ]
  },
  {
    code: '102', label: 'Pays associé', bloc: '1', repeatable: false,
    sousZones: [
      { code: 'a', label: 'Code pays (ISO 3166)' },
    ]
  },
  {
    code: '106', label: 'Données codées : Genre (NP)', bloc: '1',
    repeatable: false, applicableTo: ['NP'],
    sousZones: [
      { code: 'a', label: 'Genre (a=féminin, b=masculin, c=non binaire, #=inconnu)' },
    ]
  },
  {
    code: '110', label: 'Données codées : NCA', bloc: '1',
    repeatable: false, applicableTo: ['NCA'],
    sousZones: [
      { code: 'a', label: 'Type de collectivité (a=internationale, b=nationale, c=locale)' },
    ]
  },

  // ─── 2xx Vedettes principales ──────────────────────────────────────────────

  {
    code: '200', label: 'Vedette : Nom de personne', bloc: '2',
    repeatable: false, applicableTo: ['NP', 'NT'], isVedette: true,
    ind1: {
      label: 'Type de vedette',
      values: { '0': 'Entrée sous prénom', '1': 'Entrée sous nom de famille', '2': 'Entrée sous patronyme' }
    },
    sousZones: [
      { code: 'a', label: 'Élément d\'entrée (nom de famille)' },
      { code: 'b', label: 'Partie du nom : prénom(s)' },
      { code: 'c', label: 'Additions au nom (titre, qualité)' },
      { code: 'd', label: 'Chiffres romains' },
      { code: 'f', label: 'Dates (naissance-mort)' },
      { code: 'g', label: 'Développement des initiales du prénom' },
      { code: 'j', label: 'Qualificatif autre' },
      { code: 'x', label: 'Subdivision thématique' },
      { code: 'y', label: 'Subdivision géographique' },
      { code: 'z', label: 'Subdivision chronologique' },
    ]
  },
  {
    code: '210', label: 'Vedette : Nom de collectivité / réunion', bloc: '2',
    repeatable: false, applicableTo: ['NCA', 'NT'], isVedette: true,
    ind1: {
      label: 'Type de vedette',
      values: { '0': 'Entrée directe', '1': 'Entrée par juridiction' }
    },
    sousZones: [
      { code: 'a', label: 'Élément d\'entrée' },
      { code: 'b', label: 'Subdivision (unité subordonnée)' },
      { code: 'c', label: 'Lieu associé à la collectivité' },
      { code: 'd', label: 'Date associée à la collectivité' },
      { code: 'e', label: 'Autre information (type)' },
      { code: 'f', label: 'Dates de la réunion' },
      { code: 'g', label: 'Développement de l\'abréviation' },
      { code: 'n', label: 'Numéro de la réunion' },
      { code: 'x', label: 'Subdivision thématique' },
      { code: 'y', label: 'Subdivision géographique' },
      { code: 'z', label: 'Subdivision chronologique' },
    ]
  },
  {
    code: '215', label: 'Vedette : Nom géographique', bloc: '2',
    repeatable: false, applicableTo: ['NG'], isVedette: true,
    sousZones: [
      { code: 'a', label: 'Élément d\'entrée' },
      { code: 'c', label: 'Qualificatif (ex: département, pays)' },
      { code: 'x', label: 'Subdivision thématique' },
      { code: 'y', label: 'Subdivision géographique' },
      { code: 'z', label: 'Subdivision chronologique' },
      { code: 'w', label: 'Subdivision de forme' },
    ]
  },
  {
    code: '216', label: 'Vedette : Marque / Nom commercial', bloc: '2',
    repeatable: false, applicableTo: ['NCA'], isVedette: false,
    sousZones: [
      { code: 'a', label: 'Élément d\'entrée' },
      { code: 'c', label: 'Pays d\'enregistrement' },
      { code: 'f', label: 'Dates d\'enregistrement' },
    ]
  },
  {
    code: '220', label: 'Vedette : Nom de famille', bloc: '2',
    repeatable: false, applicableTo: ['NF'], isVedette: true,
    sousZones: [
      { code: 'a', label: 'Élément d\'entrée' },
      { code: 'c', label: 'Lieu de la famille' },
      { code: 'f', label: 'Dates' },
      { code: 'x', label: 'Subdivision thématique' },
      { code: 'y', label: 'Subdivision géographique' },
      { code: 'z', label: 'Subdivision chronologique' },
    ]
  },
  {
    code: '230', label: 'Vedette : Titre uniforme', bloc: '2',
    repeatable: false, applicableTo: ['TU', 'NT'], isVedette: true,
    sousZones: [
      { code: 'a', label: 'Titre propre (élément d\'entrée)' },
      { code: 'h', label: 'Numéro de partie / section' },
      { code: 'i', label: 'Nom de la partie / section' },
      { code: 'j', label: 'Qualificatif (ex: roman, opéra)' },
      { code: 'k', label: 'Date de publication' },
      { code: 'l', label: 'Langue de l\'œuvre' },
      { code: 'm', label: 'Clé de tri musicale' },
      { code: 'n', label: 'Divers (arrangements, opus)' },
      { code: 'q', label: 'Version / édition / arrangement' },
      { code: 'r', label: 'Tonalité musicale' },
      { code: 's', label: 'Parties / voix / instrument' },
      { code: 'u', label: 'Clé de tri alphabétique' },
      { code: 'w', label: 'Sous-titre' },
    ]
  },
  {
    code: '231', label: 'Point d\'accès autorisé : titre d\'une œuvre (RDA-FR)', bloc: '2',
    repeatable: false, applicableTo: ['TU'], isVedette: true,
    sousZones: [
      { code: 'a', label: 'Titre de l\'œuvre (élément d\'entrée)' },
      { code: 'c', label: 'Lieu d\'origine' },
      { code: 'h', label: 'Numéro de partie' },
      { code: 'i', label: 'Nom de partie' },
      { code: 'k', label: 'Date de l\'œuvre' },
      { code: 'l', label: 'Forme de l\'œuvre' },
      { code: 'n', label: 'Autre caractéristique distinctive' },
    ]
  },
  {
    code: '232', label: 'Point d\'accès autorisé : titre d\'une expression (RDA-FR)', bloc: '2',
    repeatable: false, applicableTo: ['TU'], isVedette: true,
    sousZones: [
      { code: 'a', label: 'Titre de l\'œuvre (élément d\'entrée)' },
      { code: 'k', label: 'Date de l\'expression' },
      { code: 'l', label: 'Type de contenu' },
      { code: 'm', label: 'Langue de l\'expression' },
      { code: 'q', label: 'Version' },
    ]
  },
  {
    code: '240', label: 'Vedette : Nom/Titre combiné', bloc: '2',
    repeatable: false, applicableTo: ['NT'], isVedette: true,
    sousZones: [
      { code: 'a', label: 'Élément d\'entrée (nom)' },
      { code: 'b', label: 'Prénom(s)' },
      { code: 'c', label: 'Additions au nom' },
      { code: 'f', label: 'Dates (personne)' },
      { code: 't', label: 'Titre de l\'œuvre' },
      { code: 'k', label: 'Date de publication' },
      { code: 'l', label: 'Langue de l\'œuvre' },
      { code: 'r', label: 'Tonalité musicale' },
    ]
  },
  {
    code: '250', label: 'Vedette : Vedette-matière', bloc: '2',
    repeatable: false, applicableTo: ['VM'], isVedette: true,
    ind1: {
      label: 'Niveau de subdivision',
      values: { ' ': 'Vedette simple ou entrée principale', '0': 'Vedette principale', '1': 'Vedette secondaire' }
    },
    sousZones: [
      { code: 'a', label: 'Élément d\'entrée' },
      { code: 'j', label: 'Qualificatif' },
      { code: 'x', label: 'Subdivision thématique', repeatable: true },
      { code: 'y', label: 'Subdivision géographique', repeatable: true },
      { code: 'z', label: 'Subdivision chronologique', repeatable: true },
      { code: 'w', label: 'Subdivision de forme', repeatable: true },
    ]
  },
  {
    code: '260', label: 'Vedette : Subdivision de forme', bloc: '2',
    repeatable: false, applicableTo: ['SF'], isVedette: true,
    sousZones: [
      { code: 'a', label: 'Élément d\'entrée' },
    ]
  },
  {
    code: '280', label: 'Vedette : Subdivision chronologique', bloc: '2',
    repeatable: false, applicableTo: ['SC'], isVedette: true,
    sousZones: [
      { code: 'a', label: 'Élément d\'entrée' },
    ]
  },

  // ─── 3xx Notes ─────────────────────────────────────────────────────────────

  {
    code: '300', label: 'Note générale : non publique (catalogueur)', bloc: '3',
    repeatable: true,
    sousZones: [{ code: 'a', label: 'Texte de la note' }]
  },
  {
    code: '305', label: 'Note de source / justification', bloc: '3',
    repeatable: true,
    sousZones: [{ code: 'a', label: 'Texte de la note (source utilisée)' }]
  },
  {
    code: '310', label: 'Note générale : publique', bloc: '3',
    repeatable: true,
    sousZones: [{ code: 'a', label: 'Texte de la note' }]
  },
  {
    code: '315', label: 'Note sur le champ d\'application', bloc: '3',
    repeatable: true,
    sousZones: [{ code: 'a', label: 'Texte' }]
  },
  {
    code: '320', label: 'Renvoi global de voir', bloc: '3',
    repeatable: true,
    sousZones: [{ code: 'a', label: 'Texte du renvoi' }]
  },
  {
    code: '330', label: 'Renvoi explicatif de voir (EP)', bloc: '3',
    repeatable: true,
    sousZones: [{ code: 'a', label: 'Note explicative (pourquoi EP ?)' }]
  },
  {
    code: '340', label: 'Note biographique / historique', bloc: '3',
    repeatable: true,
    sousZones: [{ code: 'a', label: 'Texte' }]
  },
  {
    code: '356', label: 'Coordonnées / Informations de contact', bloc: '3',
    repeatable: true, applicableTo: ['NP', 'NCA'],
    sousZones: [
      { code: 'a', label: 'Adresse postale' },
      { code: 'b', label: 'Téléphone' },
      { code: 'c', label: 'Adresse électronique' },
      { code: 'd', label: 'URL' },
    ]
  },
  {
    code: '360', label: 'Renvoi de voir aussi complexe', bloc: '3',
    repeatable: true,
    sousZones: [
      { code: 'a', label: 'Texte du renvoi' },
      { code: 'b', label: 'Vedette générale' },
    ]
  },

  // ─── 4xx Formes rejetées (EP : Emploi Pour) ────────────────────────────────

  {
    code: '400', label: 'EP : Nom de personne rejeté', bloc: '4',
    repeatable: true, applicableTo: ['NP', 'NT'],
    ind1: { label: 'Type', values: { '0': 'Prénom', '1': 'Nom de famille', '2': 'Patronyme' } },
    sousZones: [
      { code: 'a', label: 'Élément d\'entrée' },
      { code: 'b', label: 'Prénom(s)' },
      { code: 'c', label: 'Additions au nom' },
      { code: 'f', label: 'Dates' },
      { code: 'x', label: 'Subdivision thématique' },
    ]
  },
  {
    code: '410', label: 'EP : Nom de collectivité rejeté', bloc: '4',
    repeatable: true, applicableTo: ['NCA', 'NT'],
    sousZones: [
      { code: 'a', label: 'Élément d\'entrée' },
      { code: 'b', label: 'Subdivision' },
      { code: 'c', label: 'Lieu' },
      { code: 'd', label: 'Date' },
    ]
  },
  {
    code: '415', label: 'EP : Nom géographique rejeté', bloc: '4',
    repeatable: true, applicableTo: ['NG'],
    sousZones: [
      { code: 'a', label: 'Élément d\'entrée' },
      { code: 'c', label: 'Qualificatif' },
    ]
  },
  {
    code: '420', label: 'EP : Nom de famille rejeté', bloc: '4',
    repeatable: true, applicableTo: ['NF'],
    sousZones: [
      { code: 'a', label: 'Élément d\'entrée' },
      { code: 'f', label: 'Dates' },
    ]
  },
  {
    code: '430', label: 'EP : Titre uniforme rejeté', bloc: '4',
    repeatable: true, applicableTo: ['TU', 'NT'],
    sousZones: [
      { code: 'a', label: 'Titre propre' },
      { code: 'j', label: 'Qualificatif' },
      { code: 'l', label: 'Langue' },
    ]
  },
  {
    code: '450', label: 'EP : Vedette-matière rejetée', bloc: '4',
    repeatable: true, applicableTo: ['VM'],
    sousZones: [
      { code: 'a', label: 'Élément d\'entrée' },
      { code: 'x', label: 'Subdivision thématique', repeatable: true },
      { code: 'y', label: 'Subdivision géographique', repeatable: true },
      { code: 'z', label: 'Subdivision chronologique', repeatable: true },
      { code: 'w', label: 'Subdivision de forme', repeatable: true },
    ]
  },
  {
    code: '460', label: 'EP : Subdivision de forme rejetée', bloc: '4',
    repeatable: true, applicableTo: ['SF'],
    sousZones: [{ code: 'a', label: 'Élément d\'entrée' }]
  },
  {
    code: '480', label: 'EP : Subdivision chronologique rejetée', bloc: '4',
    repeatable: true, applicableTo: ['SC'],
    sousZones: [{ code: 'a', label: 'Élément d\'entrée' }]
  },
  {
    code: '490', label: 'EP : Subdivision indéterminée rejetée', bloc: '4',
    repeatable: true,
    sousZones: [
      { code: 'a', label: 'Élément d\'entrée' },
      { code: 'i', label: 'Relation (texte explicatif)' },
    ]
  },

  // ─── 5xx Voir aussi (VA) ───────────────────────────────────────────────────

  {
    code: '500', label: 'VA : Nom de personne associé', bloc: '5',
    repeatable: true, applicableTo: ['NP'],
    ind1: { label: 'Type', values: { '0': 'Prénom', '1': 'Nom de famille', '2': 'Patronyme' } },
    sousZones: [
      { code: 'a', label: 'Élément d\'entrée' },
      { code: 'b', label: 'Prénom(s)' },
      { code: 'c', label: 'Additions au nom' },
      { code: 'f', label: 'Dates' },
      { code: 'i', label: 'Relation (texte: pseudonyme de, fils de…)' },
    ]
  },
  {
    code: '510', label: 'VA : Nom de collectivité associée', bloc: '5',
    repeatable: true, applicableTo: ['NCA'],
    sousZones: [
      { code: 'a', label: 'Élément d\'entrée' },
      { code: 'b', label: 'Subdivision' },
      { code: 'i', label: 'Relation' },
    ]
  },
  {
    code: '515', label: 'VA : Nom géographique associé', bloc: '5',
    repeatable: true, applicableTo: ['NG'],
    sousZones: [
      { code: 'a', label: 'Élément d\'entrée' },
      { code: 'c', label: 'Qualificatif' },
      { code: 'i', label: 'Relation' },
    ]
  },
  {
    code: '520', label: 'VA : Nom de famille associé', bloc: '5',
    repeatable: true, applicableTo: ['NF'],
    sousZones: [
      { code: 'a', label: 'Élément d\'entrée' },
      { code: 'i', label: 'Relation' },
    ]
  },
  {
    code: '530', label: 'VA : Titre uniforme associé', bloc: '5',
    repeatable: true, applicableTo: ['TU'],
    sousZones: [
      { code: 'a', label: 'Titre propre' },
      { code: 'i', label: 'Relation' },
    ]
  },
  {
    code: '550', label: 'VA : Vedette-matière associée (terme générique / spécifique)', bloc: '5',
    repeatable: true, applicableTo: ['VM'],
    sousZones: [
      { code: 'a', label: 'Élément d\'entrée' },
      { code: 'i', label: 'Relation (TG: terme générique, TS: terme spécifique, TA: terme associé)' },
      { code: 'x', label: 'Subdivision thématique', repeatable: true },
    ]
  },
  {
    code: '560', label: 'VA : Subdivision de forme associée', bloc: '5',
    repeatable: true, applicableTo: ['SF'],
    sousZones: [
      { code: 'a', label: 'Élément d\'entrée' },
      { code: 'i', label: 'Relation' },
    ]
  },
  {
    code: '580', label: 'VA : Subdivision chronologique associée', bloc: '5',
    repeatable: true, applicableTo: ['SC'],
    sousZones: [
      { code: 'a', label: 'Élément d\'entrée' },
      { code: 'i', label: 'Relation' },
    ]
  },
  {
    code: '590', label: 'VA : Subdivision indéterminée associée', bloc: '5',
    repeatable: true,
    sousZones: [
      { code: 'a', label: 'Élément d\'entrée' },
      { code: 'i', label: 'Relation' },
    ]
  },

  // ─── 6xx Classification ────────────────────────────────────────────────────

  {
    code: '660', label: 'Notation de classification : dewey', bloc: '6',
    repeatable: true,
    sousZones: [
      { code: 'a', label: 'Notation' },
      { code: 'b', label: 'Source (ex: DDC23)' },
    ]
  },
  {
    code: '686', label: 'Classification : usage local', bloc: '6',
    repeatable: true,
    sousZones: [
      { code: 'a', label: 'Notation' },
      { code: 'b', label: 'Numéro d\'édition' },
      { code: '2', label: 'Source du numéro' },
    ]
  },

  // ─── 7xx Responsabilité (pour la notice d\'autorité elle-même) ───────────────

  {
    code: '700', label: 'Responsable de la notice d\'autorité (NP)', bloc: '7',
    repeatable: true,
    sousZones: [
      { code: 'a', label: 'Élément d\'entrée' },
      { code: 'b', label: 'Prénom(s)' },
      { code: 'f', label: 'Dates' },
      { code: '4', label: 'Code de relation' },
    ]
  },
  {
    code: '710', label: 'Responsable de la notice d\'autorité (NCA)', bloc: '7',
    repeatable: true,
    sousZones: [
      { code: 'a', label: 'Élément d\'entrée' },
      { code: 'b', label: 'Subdivision' },
      { code: '4', label: 'Code de relation' },
    ]
  },

  // ─── 8xx Usage international ───────────────────────────────────────────────

  {
    code: '801', label: 'Source de catalogage', bloc: '8',
    repeatable: true,
    ind1: {
      label: 'Fonction',
      values: { '0': 'Notice originale', '1': 'Notice transcrite', '2': 'Notice modifiée', '3': 'Notice augmentée' }
    },
    sousZones: [
      { code: 'a', label: 'Pays (ISO 3166)' },
      { code: 'b', label: 'Code de l\'agence (ex: FR-751131010)' },
      { code: 'c', label: 'Date de transaction (YYYYMMDD)' },
      { code: 'g', label: 'Règles de catalogage (RDA, AFNOR, ISAD…)' },
    ]
  },
  {
    code: '830', label: 'Source des données : notice liée', bloc: '8',
    repeatable: true,
    sousZones: [
      { code: 'a', label: 'Titre de la source' },
      { code: 'b', label: 'Édition' },
      { code: 'd', label: 'Lieu, éditeur, date' },
    ]
  },

]

export const ZONES_AUTO_MAP: Record<string, ZoneDefA> = Object.fromEntries(
  ZONES_AUTO.map(z => [z.code, z])
)

/** Zones applicables à un type d'autorité donné */
export function getZonesForType(type: TypeAutorite): ZoneDefA[] {
  return ZONES_AUTO.filter(z => !z.applicableTo || z.applicableTo.includes(type))
}

/** Zones applicables par bloc pour un type donné */
export function getZonesByBloc(type: TypeAutorite, bloc: string): ZoneDefA[] {
  return getZonesForType(type).filter(z => z.bloc === bloc)
}

/** Zones vedettes disponibles pour un type */
export function getVedetteZone(type: TypeAutorite): ZoneDefA | undefined {
  return ZONES_AUTO.find(z => z.isVedette && z.applicableTo?.includes(type))
}
