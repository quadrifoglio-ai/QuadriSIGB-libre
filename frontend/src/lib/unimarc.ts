// UNIMARC Bibliographique : référentiel complet
// Source : IFLA UNIMARC Manual Bibliographic Format, 2008 edition + updates
// Zones 001–886 couvertes ; 9xx réservé usage local

export interface SousZoneDef {
  code: string
  label: string
  repeatable?: boolean
}

export interface ZoneDef {
  code: string
  label: string
  famille: string
  repeatable?: boolean
  sousZones: SousZoneDef[]
  ind1?: { label: string; values: Record<string, string> }
  ind2?: { label: string; values: Record<string, string> }
}

export const FAMILLES = [
  { code: "0", label: "0xx : Identifiants et numéros" },
  { code: "1", label: "1xx : Données codées" },
  { code: "2", label: "2xx : Description bibliographique" },
  { code: "3", label: "3xx : Notes" },
  { code: "4", label: "4xx : Liens entre notices" },
  { code: "5", label: "5xx : Titres liés" },
  { code: "6", label: "6xx : Accès sujet" },
  { code: "7", label: "7xx : Responsabilité intellectuelle" },
  { code: "8", label: "8xx : Usage international" },
  { code: "9", label: "9xx : Usage local" },
]

export const ZONES: ZoneDef[] = [

  // ─── 0xx Identifiants ───────────────────────────────────────────────────────

  {
    code: "001", label: "Identifiant de la notice", famille: "0",
    repeatable: false, sousZones: []
  },
  {
    code: "005", label: "Identifiant de version", famille: "0",
    repeatable: false, sousZones: []
  },
  {
    code: "010", label: "ISBN", famille: "0", repeatable: true,
    sousZones: [
      { code: "a", label: "ISBN" },
      { code: "b", label: "Qualificatif" },
      { code: "d", label: "Prix" },
      { code: "z", label: "ISBN erroné ou annulé" },
    ]
  },
  {
    code: "011", label: "ISSN", famille: "0", repeatable: true,
    sousZones: [
      { code: "a", label: "ISSN" },
      { code: "b", label: "Qualificatif" },
      { code: "d", label: "Annuel / période" },
      { code: "y", label: "ISSN annulé" },
      { code: "z", label: "ISSN erroné" },
    ]
  },
  {
    code: "012", label: "Empreinte", famille: "0", repeatable: true,
    sousZones: [
      { code: "a", label: "1re et 2e partie" },
      { code: "b", label: "3e et 4e partie" },
      { code: "c", label: "Date et numéro d'édition" },
      { code: "d", label: "Numéro séquentiel" },
    ]
  },
  {
    code: "013", label: "ISMN", famille: "0", repeatable: true,
    sousZones: [
      { code: "a", label: "ISMN" },
      { code: "b", label: "Qualificatif" },
      { code: "z", label: "ISMN erroné" },
    ]
  },
  {
    code: "015", label: "ISRN", famille: "0", repeatable: true,
    sousZones: [
      { code: "a", label: "ISRN" },
      { code: "z", label: "ISRN erroné" },
    ]
  },
  {
    code: "016", label: "Numéro de bibliographie nationale", famille: "0", repeatable: true,
    sousZones: [
      { code: "a", label: "Numéro" },
      { code: "z", label: "Numéro erroné ou annulé" },
    ]
  },
  {
    code: "017", label: "Numéro de dépôt légal", famille: "0", repeatable: true,
    sousZones: [
      { code: "a", label: "Numéro" },
      { code: "b", label: "Organisme" },
      { code: "d", label: "Date" },
      { code: "z", label: "Numéro erroné" },
    ]
  },
  {
    code: "020", label: "Numéro de bibliographie nationale (agence)", famille: "0", repeatable: true,
    sousZones: [
      { code: "a", label: "Numéro" },
      { code: "b", label: "Qualificatif" },
    ]
  },
  {
    code: "021", label: "Numéro de bibliographie nationale (agence d'origine)", famille: "0", repeatable: true,
    sousZones: [
      { code: "a", label: "Pays (ISO 3166)" },
      { code: "b", label: "Numéro" },
      { code: "c", label: "Qualificatif" },
    ]
  },
  {
    code: "022", label: "Numéro de document gouvernemental", famille: "0", repeatable: true,
    sousZones: [
      { code: "a", label: "Numéro" },
      { code: "b", label: "Pays (ISO 3166)" },
    ]
  },
  {
    code: "035", label: "Numéro de contrôle d'un autre système", famille: "0", repeatable: true,
    sousZones: [
      { code: "a", label: "Numéro" },
      { code: "b", label: "Organisme source" },
      { code: "z", label: "Numéro annulé ou erroné" },
    ]
  },
  {
    code: "040", label: "CODEN", famille: "0", repeatable: true,
    sousZones: [
      { code: "a", label: "CODEN" },
      { code: "z", label: "CODEN erroné" },
    ]
  },
  {
    code: "071", label: "Numéro d'éditeur (musique)", famille: "0", repeatable: true,
    sousZones: [
      { code: "a", label: "Numéro d'éditeur" },
      { code: "b", label: "Nom de l'éditeur" },
      { code: "c", label: "Qualificatif" },
      { code: "z", label: "Numéro erroné" },
    ]
  },
  {
    code: "072", label: "UPC (code universel produit)", famille: "0", repeatable: true,
    sousZones: [
      { code: "a", label: "UPC" },
      { code: "z", label: "UPC erroné" },
    ]
  },
  {
    code: "073", label: "EAN", famille: "0", repeatable: true,
    sousZones: [
      { code: "a", label: "EAN" },
      { code: "z", label: "EAN erroné" },
    ]
  },

  // ─── 1xx Données codées ─────────────────────────────────────────────────────

  {
    code: "100", label: "Données générales de traitement", famille: "1",
    repeatable: false,
    sousZones: [{ code: "a", label: "Données codées (35 caractères fixes)" }]
  },
  {
    code: "101", label: "Langue", famille: "1", repeatable: false,
    ind1: {
      label: "Code de traduction",
      values: {
        "0": "Non traduit",
        "1": "Traduit",
        "2": "Traduit : langue(s) source inconnue(s)",
      }
    },
    sousZones: [
      { code: "a", label: "Langue du texte principal", repeatable: true },
      { code: "b", label: "Langue des résumés", repeatable: true },
      { code: "c", label: "Langue du titre original" },
      { code: "d", label: "Langue du résumé (traduction)", repeatable: true },
      { code: "e", label: "Langue de la table des matières", repeatable: true },
      { code: "f", label: "Langue des pages de titre", repeatable: true },
      { code: "g", label: "Langue du titre de partie", repeatable: true },
      { code: "h", label: "Langue du texte original traduit", repeatable: true },
      { code: "i", label: "Langue des livrets", repeatable: true },
      { code: "j", label: "Langue des sous-titres", repeatable: true },
    ]
  },
  {
    code: "102", label: "Pays de publication ou de production", famille: "1", repeatable: false,
    sousZones: [
      { code: "a", label: "Pays (ISO 3166)", repeatable: true },
      { code: "b", label: "Localité (pour les cartes)", repeatable: true },
    ]
  },
  {
    code: "105", label: "Données codées : Monographies textuelles", famille: "1", repeatable: false,
    sousZones: [{ code: "a", label: "Données codées (13 caractères)" }]
  },
  {
    code: "106", label: "Données codées : Forme du document", famille: "1", repeatable: false,
    sousZones: [{ code: "a", label: "Données codées (1 caractère)" }]
  },
  {
    code: "110", label: "Données codées : Publications en série", famille: "1", repeatable: false,
    sousZones: [{ code: "a", label: "Données codées (14 caractères)" }]
  },
  {
    code: "115", label: "Données codées : Images en mouvement", famille: "1", repeatable: false,
    sousZones: [
      { code: "a", label: "Données codées (11 caractères)" },
      { code: "b", label: "Données complémentaires (12 caractères)" },
    ]
  },
  {
    code: "116", label: "Données codées : Documents graphiques", famille: "1", repeatable: false,
    sousZones: [{ code: "a", label: "Données codées (13 caractères)" }]
  },
  {
    code: "117", label: "Données codées : Objets tridimensionnels et réalia", famille: "1", repeatable: false,
    sousZones: [{ code: "a", label: "Données codées (2 caractères)" }]
  },
  {
    code: "120", label: "Données codées : Documents cartographiques (général)", famille: "1", repeatable: false,
    sousZones: [{ code: "a", label: "Données codées (8 caractères)" }]
  },
  {
    code: "121", label: "Données codées : Documents cartographiques (attr. physiques)", famille: "1", repeatable: false,
    sousZones: [{ code: "a", label: "Données codées (8 caractères)" }]
  },
  {
    code: "122", label: "Données codées : Période chronologique", famille: "1", repeatable: false,
    sousZones: [
      { code: "a", label: "Période de début (format YYYYMMDD)" },
      { code: "b", label: "Période de fin (format YYYYMMDD)" },
    ]
  },
  {
    code: "125", label: "Données codées : Enregistrements sonores et musique", famille: "1", repeatable: false,
    sousZones: [
      { code: "a", label: "Données codées (2 caractères)" },
      { code: "b", label: "Données complémentaires (1 caractère)" },
    ]
  },
  {
    code: "126", label: "Données codées : Enregistrements sonores (attr. physiques)", famille: "1", repeatable: false,
    sousZones: [{ code: "a", label: "Données codées (12 caractères)" }]
  },
  {
    code: "127", label: "Données codées : Durée d'enregistrement sonore", famille: "1", repeatable: false,
    sousZones: [{ code: "a", label: "Durée (HHMMSS)" }]
  },
  {
    code: "128", label: "Données codées : Forme d'œuvre musicale et tonalité", famille: "1", repeatable: false,
    sousZones: [
      { code: "a", label: "Données codées sur la forme musicale (3 car.)" },
      { code: "b", label: "Données codées sur le mode/ton (3 car.)" },
    ]
  },
  {
    code: "130", label: "Données codées : Microformes", famille: "1", repeatable: false,
    sousZones: [{ code: "a", label: "Données codées (13 caractères)" }]
  },
  {
    code: "135", label: "Données codées : Ressources électroniques", famille: "1", repeatable: false,
    sousZones: [{ code: "a", label: "Données codées (13 caractères)" }]
  },
  {
    code: "140", label: "Données codées : Documents anciens (général)", famille: "1", repeatable: false,
    sousZones: [{ code: "a", label: "Données codées (14 caractères)" }]
  },

  // ─── 2xx Description ────────────────────────────────────────────────────────

  {
    code: "181", label: "Forme du contenu (RDA)", famille: "1", repeatable: true,
    sousZones: [{ code: "a", label: "Forme du contenu, code ISBD" }, { code: "b", label: "Qualification du contenu" }, { code: "c", label: "Type de contenu RDA" }, { code: "2", label: "Code du système (rdacontent)" }, { code: "6", label: "Lien entre zones" }],
  },
  {
    code: "182", label: "Type de médiation (RDA)", famille: "1", repeatable: true,
    sousZones: [{ code: "a", label: "Type de médiation, code ISBD" }, { code: "c", label: "Type de médiation RDA" }, { code: "2", label: "Code du système (rdamedia)" }, { code: "6", label: "Lien entre zones" }],
  },
  {
    code: "183", label: "Type de support (RDA)", famille: "1", repeatable: true,
    sousZones: [{ code: "a", label: "Type de support" }, { code: "2", label: "Code du système (RDAfrCarrier)" }, { code: "6", label: "Lien entre zones" }],
  },
  {
    code: "200", label: "Titre et mention de responsabilité", famille: "2", repeatable: false,
    ind1: {
      label: "Indicateur de titre significatif",
      values: { "0": "Titre non significatif", "1": "Titre significatif" }
    },
    sousZones: [
      { code: "a", label: "Titre propre" },
      { code: "b", label: "Désignation générale du document" },
      { code: "c", label: "Titre propre de la partie / section" },
      { code: "d", label: "Titre parallèle", repeatable: true },
      { code: "e", label: "Titre complémentaire (complément du titre)", repeatable: true },
      { code: "f", label: "Première mention de responsabilité" },
      { code: "g", label: "Mention(s) de responsabilité suivante(s)", repeatable: true },
      { code: "h", label: "Numéro de partie / section", repeatable: true },
      { code: "i", label: "Nom de partie / section", repeatable: true },
      { code: "v", label: "Désignation de volume" },
      { code: "z", label: "Langue du titre parallèle", repeatable: true },
    ]
  },
  {
    code: "204", label: "Titre parallèle", famille: "2", repeatable: true,
    sousZones: [
      { code: "a", label: "Titre parallèle" },
      { code: "d", label: "Titre parallèle de partie" },
      { code: "e", label: "Complément du titre parallèle" },
      { code: "f", label: "Mention de responsabilité" },
      { code: "h", label: "Numéro de partie" },
      { code: "i", label: "Nom de partie" },
      { code: "z", label: "Langue" },
    ]
  },
  {
    code: "205", label: "Mention d'édition", famille: "2", repeatable: false,
    sousZones: [
      { code: "a", label: "Mention d'édition" },
      { code: "b", label: "Mention d'édition additionnelle" },
      { code: "d", label: "Mention parallèle d'édition", repeatable: true },
      { code: "f", label: "Première mention de responsabilité" },
      { code: "g", label: "Mentions de responsabilité suivantes", repeatable: true },
    ]
  },
  {
    code: "206", label: "Zone spécifique au document : Documents cartographiques", famille: "2", repeatable: false,
    sousZones: [
      { code: "a", label: "Mention d'échelle mathématique" },
      { code: "b", label: "Mention de projection" },
      { code: "c", label: "Mention de coordonnées" },
    ]
  },
  {
    code: "207", label: "Zone spécifique au document : Publications en série", famille: "2", repeatable: false,
    ind1: {
      label: "Type de date",
      values: { " ": "Non précisé", "0": "Numéro de premier volume", "1": "Numéro courant" }
    },
    sousZones: [
      { code: "a", label: "Désignation numérique et/ou chronologique" },
      { code: "z", label: "Source de la donnée" },
    ]
  },
  {
    code: "208", label: "Zone spécifique au document : Musique notée", famille: "2", repeatable: false,
    sousZones: [
      { code: "a", label: "Mention du format de présentation" },
      { code: "d", label: "Mention parallèle" },
    ]
  },
  {
    code: "210", label: "Publication, diffusion, distribution", famille: "2", repeatable: true,
    ind1: {
      label: "Séquence de publication",
      values: {
        " ": "Information actuelle",
        "0": "Séquence de publication actuelle",
        "1": "Premières informations de publication",
        "2": "Informations de publication intermédiaires",
        "3": "Dernières informations de publication",
      }
    },
    sousZones: [
      { code: "a", label: "Lieu de publication / diffusion", repeatable: true },
      { code: "b", label: "Adresse de l'éditeur / diffuseur", repeatable: true },
      { code: "c", label: "Nom de l'éditeur / diffuseur", repeatable: true },
      { code: "d", label: "Date de publication / diffusion" },
      { code: "e", label: "Lieu de fabrication" },
      { code: "f", label: "Fabricant" },
      { code: "g", label: "Date de fabrication" },
      { code: "h", label: "Mention des droits" },
    ]
  },
  {
    code: "211", label: "Date projetée de publication", famille: "2", repeatable: false,
    sousZones: [{ code: "a", label: "Date projetée" }]
  },
  {
    code: "214", label: "Mention de production, publication, distribution, fabrication (RDA-FR)", famille: "2", repeatable: true,
    ind2: {
      label: "Fonction",
      values: { "0": "Production", "1": "Publication", "2": "Distribution", "3": "Fabrication", "4": "Copyright ou protection" }
    },
    sousZones: [
      { code: "a", label: "Lieu", repeatable: true },
      { code: "b", label: "Adresse", repeatable: true },
      { code: "c", label: "Nom", repeatable: true },
      { code: "d", label: "Date", repeatable: true },
    ]
  },
  {
    code: "215", label: "Description matérielle", famille: "2", repeatable: false,
    sousZones: [
      { code: "a", label: "Importance matérielle (nombre de pages, durée…)" },
      { code: "b", label: "Autre détail matériel (illustrations, couleur…)" },
      { code: "c", label: "Illustration", repeatable: true },
      { code: "d", label: "Dimensions", repeatable: true },
      { code: "e", label: "Matériel d'accompagnement", repeatable: true },
    ]
  },
  {
    code: "225", label: "Collection", famille: "2", repeatable: true,
    ind1: {
      label: "Indicateur de vedette de collection",
      values: {
        "0": "Non défini",
        "1": "Défini : vedette de collection faite",
        "2": "Défini : pas de vedette de collection",
      }
    },
    sousZones: [
      { code: "a", label: "Titre de la collection" },
      { code: "d", label: "Titre parallèle de la collection", repeatable: true },
      { code: "e", label: "Titre complémentaire de la collection" },
      { code: "f", label: "Mention de responsabilité" },
      { code: "h", label: "Numéro de section", repeatable: true },
      { code: "i", label: "Nom de section", repeatable: true },
      { code: "v", label: "Numéro dans la collection" },
      { code: "x", label: "ISSN de la collection" },
      { code: "z", label: "Langue du titre parallèle", repeatable: true },
    ]
  },
  {
    code: "230", label: "Zone spécifique : Ressources électroniques", famille: "2", repeatable: false,
    sousZones: [
      { code: "a", label: "Désignation du type de ressource" },
    ]
  },

  // ─── 3xx Notes ──────────────────────────────────────────────────────────────

  {
    code: "300", label: "Note générale", famille: "3", repeatable: true,
    sousZones: [{ code: "a", label: "Texte de la note" }]
  },
  {
    code: "301", label: "Note concernant l'édition et l'historique bibliographique", famille: "3", repeatable: true,
    sousZones: [{ code: "a", label: "Texte de la note" }]
  },
  {
    code: "302", label: "Note concernant l'original", famille: "3", repeatable: true,
    sousZones: [{ code: "a", label: "Texte de la note" }]
  },
  {
    code: "303", label: "Note concernant la version originale catalographiée", famille: "3", repeatable: true,
    sousZones: [{ code: "a", label: "Texte de la note" }]
  },
  {
    code: "304", label: "Note concernant le titre et la mention de responsabilité", famille: "3", repeatable: true,
    sousZones: [{ code: "a", label: "Texte de la note" }]
  },
  {
    code: "305", label: "Note concernant l'édition", famille: "3", repeatable: true,
    sousZones: [{ code: "a", label: "Texte de la note" }]
  },
  {
    code: "306", label: "Note concernant la publication, diffusion, distribution", famille: "3", repeatable: true,
    sousZones: [{ code: "a", label: "Texte de la note" }]
  },
  {
    code: "307", label: "Note concernant la description matérielle", famille: "3", repeatable: true,
    sousZones: [{ code: "a", label: "Texte de la note" }]
  },
  {
    code: "308", label: "Note concernant la collection", famille: "3", repeatable: true,
    sousZones: [{ code: "a", label: "Texte de la note" }]
  },
  {
    code: "310", label: "Note sur la disponibilité et les conditions d'accès", famille: "3", repeatable: true,
    sousZones: [{ code: "a", label: "Texte de la note" }]
  },
  {
    code: "311", label: "Note relative aux zones de liens", famille: "3", repeatable: true,
    sousZones: [{ code: "a", label: "Texte de la note" }]
  },
  {
    code: "312", label: "Note de titre lié", famille: "3", repeatable: true,
    sousZones: [{ code: "a", label: "Texte de la note" }]
  },
  {
    code: "313", label: "Note sur l'accès-sujet", famille: "3", repeatable: true,
    sousZones: [{ code: "a", label: "Texte de la note" }]
  },
  {
    code: "314", label: "Note sur la responsabilité intellectuelle", famille: "3", repeatable: true,
    sousZones: [{ code: "a", label: "Texte de la note" }]
  },
  {
    code: "315", label: "Note sur la nature du contenu", famille: "3", repeatable: true,
    sousZones: [{ code: "a", label: "Texte de la note" }]
  },
  {
    code: "316", label: "Note sur l'exemplaire (localisation, fonds)", famille: "3", repeatable: true,
    sousZones: [{ code: "a", label: "Texte de la note" }]
  },
  {
    code: "317", label: "Note de provenance", famille: "3", repeatable: true,
    sousZones: [
      { code: "a", label: "Texte de la note" },
      { code: "5", label: "Institution propriétaire" },
    ]
  },
  {
    code: "320", label: "Note sur les bibliographies / index internes", famille: "3", repeatable: true,
    sousZones: [{ code: "a", label: "Texte de la note" }]
  },
  {
    code: "321", label: "Note sur les index / résumés / références externes", famille: "3", repeatable: true,
    sousZones: [
      { code: "a", label: "Texte de la note" },
      { code: "b", label: "Abréviation de l'index" },
      { code: "d", label: "Dates couvertes" },
    ]
  },
  {
    code: "322", label: "Note sur les génériques (images animées)", famille: "3", repeatable: true,
    sousZones: [{ code: "a", label: "Texte de la note" }]
  },
  {
    code: "323", label: "Note sur la distribution (images animées)", famille: "3", repeatable: true,
    sousZones: [{ code: "a", label: "Texte de la note" }]
  },
  {
    code: "324", label: "Note de fac-similé", famille: "3", repeatable: true,
    sousZones: [{ code: "a", label: "Texte de la note" }]
  },
  {
    code: "325", label: "Note de reproduction", famille: "3", repeatable: true,
    sousZones: [{ code: "a", label: "Texte de la note" }]
  },
  {
    code: "326", label: "Note de périodicité (publications en série)", famille: "3", repeatable: true,
    sousZones: [
      { code: "a", label: "Périodicité" },
      { code: "b", label: "Date de mise à jour" },
    ]
  },
  {
    code: "327", label: "Note de contenu", famille: "3", repeatable: true,
    ind1: {
      label: "Type de note de contenu",
      values: {
        " ": "Non précisé",
        "0": "Note complète",
        "1": "Note partielle",
        "2": "Note incomplète",
      }
    },
    sousZones: [
      { code: "a", label: "Texte de la note" },
      { code: "p", label: "Titre de la partie" },
      { code: "v", label: "Numéro de volume" },
    ]
  },
  {
    code: "328", label: "Note de thèse", famille: "3", repeatable: true,
    ind1: {
      label: "Type de document",
      values: {
        " ": "Thèse",
        "0": "Thèse de doctorat",
        "1": "Mémoire de maîtrise",
        "2": "Travail de fin d'études",
      }
    },
    sousZones: [
      { code: "a", label: "Texte de la note" },
      { code: "b", label: "Grade académique" },
      { code: "c", label: "Établissement" },
      { code: "d", label: "Date" },
      { code: "e", label: "Directeur de thèse" },
      { code: "f", label: "Jury" },
      { code: "g", label: "Pays" },
    ]
  },
  {
    code: "330", label: "Résumé ou extrait", famille: "3", repeatable: true,
    sousZones: [
      { code: "a", label: "Texte du résumé" },
      { code: "z", label: "Langue du résumé" },
    ]
  },
  {
    code: "332", label: "Référence bibliographique préférée", famille: "3", repeatable: true,
    sousZones: [{ code: "a", label: "Texte de la note" }]
  },
  {
    code: "333", label: "Public visé / niveau de lecture", famille: "3", repeatable: true,
    sousZones: [{ code: "a", label: "Texte de la note" }]
  },
  {
    code: "336", label: "Type de ressource électronique", famille: "3", repeatable: true,
    sousZones: [{ code: "a", label: "Texte de la note" }]
  },
  {
    code: "337", label: "Configuration requise (ressources électroniques)", famille: "3", repeatable: true,
    sousZones: [{ code: "a", label: "Texte de la note" }]
  },
  {
    code: "345", label: "Note sur l'acquisition", famille: "3", repeatable: true,
    sousZones: [{ code: "a", label: "Texte de la note" }]
  },
  {
    code: "359", label: "Sommaire / table des matières", famille: "3", repeatable: false,
    sousZones: [{ code: "a", label: "Texte du sommaire" }]
  },

  // ─── 4xx Liens entre notices ─────────────────────────────────────────────────

  {
    code: "410", label: "Collection (lien)", famille: "4", repeatable: true,
    ind1: {
      label: "Note / vedette d'entrée",
      values: { "0": "Pas de note, pas de vedette", "1": "Note, pas de vedette", "2": "Pas de note, vedette", "3": "Note et vedette" }
    },
    ind2: {
      label: "Version abrégée",
      values: { "0": "Pas d'abréviation", "1": "Abréviation" }
    },
    sousZones: [
      { code: "1", label: "Donnée de lien" },
      { code: "t", label: "Titre" },
      { code: "x", label: "ISSN" },
      { code: "v", label: "Désignation" },
    ]
  },
  {
    code: "421", label: "Supplément de", famille: "4", repeatable: true,
    sousZones: [
      { code: "1", label: "Donnée de lien" },
      { code: "t", label: "Titre" },
      { code: "x", label: "ISSN" },
    ]
  },
  {
    code: "422", label: "Document hôte du supplément", famille: "4", repeatable: true,
    sousZones: [
      { code: "1", label: "Donnée de lien" },
      { code: "t", label: "Titre" },
      { code: "x", label: "ISSN" },
    ]
  },
  {
    code: "430", label: "Suite de", famille: "4", repeatable: true,
    sousZones: [
      { code: "1", label: "Donnée de lien" },
      { code: "t", label: "Titre" },
      { code: "x", label: "ISSN" },
    ]
  },
  {
    code: "440", label: "Continué par", famille: "4", repeatable: true,
    sousZones: [
      { code: "1", label: "Donnée de lien" },
      { code: "t", label: "Titre" },
      { code: "x", label: "ISSN" },
    ]
  },
  {
    code: "451", label: "Autre édition sur le même support", famille: "4", repeatable: true,
    sousZones: [
      { code: "1", label: "Donnée de lien" },
      { code: "t", label: "Titre" },
      { code: "a", label: "ISBN" },
      { code: "x", label: "ISSN" },
    ]
  },
  {
    code: "452", label: "Autre édition sur support différent", famille: "4", repeatable: true,
    sousZones: [
      { code: "1", label: "Donnée de lien" },
      { code: "t", label: "Titre" },
      { code: "a", label: "ISBN" },
      { code: "x", label: "ISSN" },
    ]
  },
  {
    code: "453", label: "Traduit en", famille: "4", repeatable: true,
    sousZones: [
      { code: "1", label: "Donnée de lien" },
      { code: "t", label: "Titre" },
    ]
  },
  {
    code: "454", label: "Traduit de", famille: "4", repeatable: true,
    sousZones: [
      { code: "1", label: "Donnée de lien" },
      { code: "t", label: "Titre" },
    ]
  },
  {
    code: "455", label: "Reproduction de", famille: "4", repeatable: true,
    sousZones: [
      { code: "1", label: "Donnée de lien" },
      { code: "t", label: "Titre" },
    ]
  },
  {
    code: "456", label: "Reproduit sous le titre", famille: "4", repeatable: true,
    sousZones: [
      { code: "1", label: "Donnée de lien" },
      { code: "t", label: "Titre" },
    ]
  },
  {
    code: "461", label: "Ensemble (publication en plusieurs volumes)", famille: "4", repeatable: true,
    sousZones: [
      { code: "1", label: "Donnée de lien" },
      { code: "t", label: "Titre de l'ensemble" },
      { code: "a", label: "ISBN" },
    ]
  },
  {
    code: "462", label: "Sous-ensemble", famille: "4", repeatable: true,
    sousZones: [
      { code: "1", label: "Donnée de lien" },
      { code: "t", label: "Titre du sous-ensemble" },
    ]
  },
  {
    code: "463", label: "Partie de", famille: "4", repeatable: true,
    sousZones: [
      { code: "1", label: "Donnée de lien" },
      { code: "t", label: "Titre de l'hôte" },
      { code: "v", label: "Désignation" },
      { code: "a", label: "ISBN" },
      { code: "x", label: "ISSN" },
    ]
  },
  {
    code: "464", label: "Partie constitutive", famille: "4", repeatable: true,
    sousZones: [
      { code: "1", label: "Donnée de lien" },
      { code: "t", label: "Titre de la partie" },
    ]
  },
  {
    code: "488", label: "Autre document lié", famille: "4", repeatable: true,
    sousZones: [
      { code: "1", label: "Donnée de lien" },
      { code: "t", label: "Titre" },
    ]
  },

  // ─── 5xx Titres liés ─────────────────────────────────────────────────────────

  {
    code: "500", label: "Point d'accès : titre uniforme (œuvre)", famille: "5", repeatable: true,
    ind1: {
      label: "Titre significatif",
      values: { "0": "Titre non significatif", "1": "Titre significatif" }
    },
    ind2: {
      label: "Vedette principale",
      values: { "0": "Pas vedette principale", "1": "Vedette principale" }
    },
    sousZones: [
      { code: "a", label: "Titre de l'œuvre (élément d'entrée)" },
      { code: "b", label: "Désignation générale du type de document" },
      { code: "h", label: "Numéro de partie", repeatable: true },
      { code: "i", label: "Nom de partie", repeatable: true },
      { code: "j", label: "Subdivision de forme", repeatable: true },
      { code: "k", label: "Date de publication" },
      { code: "l", label: "Sous-vedette de forme" },
      { code: "m", label: "Langue (expression)" },
      { code: "n", label: "Information diverse", repeatable: true },
      { code: "q", label: "Version (expression)" },
      { code: "r", label: "Distribution d'exécution (musique)", repeatable: true },
      { code: "s", label: "Numéro d'ordre (musique)", repeatable: true },
      { code: "u", label: "Tonalité (musique)" },
      { code: "w", label: "Mention d'arrangement (musique)" },
      { code: "3", label: "Numéro de la notice d'autorité" },
    ]
  },
  {
    code: "506", label: "Point d'accès contrôlé : identification d'une œuvre (RDA-FR)", famille: "5", repeatable: true,
    sousZones: [
      { code: "a", label: "Titre de l'œuvre (élément d'entrée)" },
      { code: "c", label: "Lieu d'origine de l'œuvre" },
      { code: "h", label: "Numéro de partie", repeatable: true },
      { code: "i", label: "Nom de partie", repeatable: true },
      { code: "k", label: "Date de l'œuvre" },
      { code: "l", label: "Forme de l'œuvre" },
      { code: "n", label: "Autre caractéristique distinctive", repeatable: true },
      { code: "3", label: "Numéro de la notice d'autorité de l'œuvre" },
      { code: "2", label: "Code du système" },
    ]
  },
  {
    code: "507", label: "Point d'accès contrôlé : identification d'une expression (RDA-FR)", famille: "5", repeatable: true,
    sousZones: [
      { code: "a", label: "Titre de l'œuvre (élément d'entrée)" },
      { code: "h", label: "Numéro de partie", repeatable: true },
      { code: "i", label: "Nom de partie", repeatable: true },
      { code: "k", label: "Date de l'expression" },
      { code: "l", label: "Type de contenu de l'expression" },
      { code: "m", label: "Langue de l'expression" },
      { code: "n", label: "Autre caractéristique distinctive", repeatable: true },
      { code: "q", label: "Version" },
      { code: "3", label: "Numéro de la notice d'autorité de l'expression" },
      { code: "2", label: "Code du système" },
    ]
  },
  {
    code: "576", label: "Point d'accès contrôlé : nom-titre d'une œuvre (RDA-FR)", famille: "5", repeatable: true,
    sousZones: [
      { code: "a", label: "Nom (élément d'entrée)" },
      { code: "b", label: "Partie du nom autre que l'élément d'entrée" },
      { code: "c", label: "Compléments au nom" },
      { code: "f", label: "Dates" },
      { code: "t", label: "Titre de l'œuvre" },
      { code: "h", label: "Numéro de partie", repeatable: true },
      { code: "i", label: "Nom de partie", repeatable: true },
      { code: "k", label: "Date de l'œuvre" },
      { code: "l", label: "Forme de l'œuvre" },
      { code: "n", label: "Autre caractéristique distinctive", repeatable: true },
      { code: "3", label: "Numéro de la notice d'autorité de l'œuvre" },
      { code: "2", label: "Code du système" },
    ]
  },
  {
    code: "577", label: "Point d'accès contrôlé : nom-titre d'une expression (RDA-FR)", famille: "5", repeatable: true,
    sousZones: [
      { code: "a", label: "Nom (élément d'entrée)" },
      { code: "b", label: "Partie du nom autre que l'élément d'entrée" },
      { code: "c", label: "Compléments au nom" },
      { code: "f", label: "Dates" },
      { code: "t", label: "Titre de l'œuvre" },
      { code: "k", label: "Date de l'expression" },
      { code: "l", label: "Type de contenu de l'expression" },
      { code: "m", label: "Langue de l'expression" },
      { code: "q", label: "Version" },
      { code: "3", label: "Numéro de la notice d'autorité de l'expression" },
      { code: "2", label: "Code du système" },
    ]
  },
  {
    code: "510", label: "Titre parallèle propre", famille: "5", repeatable: true,
    sousZones: [
      { code: "a", label: "Titre parallèle" },
      { code: "e", label: "Titre complémentaire parallèle" },
      { code: "z", label: "Langue" },
    ]
  },
  {
    code: "512", label: "Titre de couverture", famille: "5", repeatable: true,
    sousZones: [
      { code: "a", label: "Titre de couverture" },
      { code: "e", label: "Complément" },
    ]
  },
  {
    code: "513", label: "Titre de page ajoutée", famille: "5", repeatable: true,
    sousZones: [
      { code: "a", label: "Titre" },
      { code: "e", label: "Complément" },
      { code: "z", label: "Langue" },
    ]
  },
  {
    code: "514", label: "Titre de départ", famille: "5", repeatable: true,
    sousZones: [{ code: "a", label: "Titre" }]
  },
  {
    code: "515", label: "Titre courant", famille: "5", repeatable: true,
    sousZones: [{ code: "a", label: "Titre courant" }]
  },
  {
    code: "516", label: "Titre de dos", famille: "5", repeatable: true,
    sousZones: [{ code: "a", label: "Titre de dos" }]
  },
  {
    code: "517", label: "Autre forme du titre", famille: "5", repeatable: true,
    ind1: {
      label: "Type de titre",
      values: {
        " ": "Type non précisé",
        "0": "Titre de cadre",
        "1": "Titre distinctif",
        "2": "Titre de section",
        "3": "Autre titre variant",
        "8": "Titre pour le tri",
      }
    },
    sousZones: [
      { code: "a", label: "Titre" },
      { code: "e", label: "Complément du titre" },
      { code: "h", label: "Numéro de partie", repeatable: true },
      { code: "i", label: "Nom de partie", repeatable: true },
    ]
  },
  {
    code: "518", label: "Titre dans une autre langue", famille: "5", repeatable: true,
    sousZones: [
      { code: "a", label: "Titre" },
      { code: "e", label: "Complément" },
      { code: "z", label: "Langue" },
    ]
  },
  {
    code: "519", label: "Titre précédent (publications en série)", famille: "5", repeatable: true,
    sousZones: [
      { code: "a", label: "Titre" },
      { code: "x", label: "ISSN" },
    ]
  },
  {
    code: "530", label: "Titre-clé (publications en série)", famille: "5", repeatable: false,
    sousZones: [
      { code: "a", label: "Titre-clé" },
      { code: "b", label: "Qualificatif" },
    ]
  },
  {
    code: "531", label: "Titre abrégé", famille: "5", repeatable: true,
    sousZones: [
      { code: "a", label: "Titre abrégé" },
      { code: "z", label: "Langue" },
    ]
  },

  // ─── 6xx Accès sujet ─────────────────────────────────────────────────────────

  {
    code: "600", label: "Nom de personne : Sujet", famille: "6", repeatable: true,
    ind1: {
      label: "Forme d'entrée",
      values: { "0": "Nom de famille en entrée", "1": "Prénom en entrée", "2": "Nom de famille et prénom" }
    },
    ind2: {
      label: "Thésaurus",
      values: {
        "0": "Thésaurus LCSH",
        "1": "Vedettes-matière de l'ALA",
        "2": "Vedettes-matière de la MeSH",
        "3": "Thésaurus national agricole",
        "4": "Source non spécifiée",
        "5": "Vedettes-matière de Rameau",
      }
    },
    sousZones: [
      { code: "a", label: "Nom de personne" },
      { code: "b", label: "Prénom" },
      { code: "c", label: "Qualificatif autre que dates" },
      { code: "d", label: "Chiffres romains" },
      { code: "f", label: "Dates" },
      { code: "j", label: "Subdivision de forme", repeatable: true },
      { code: "x", label: "Subdivision de sujet", repeatable: true },
      { code: "y", label: "Subdivision géographique", repeatable: true },
      { code: "z", label: "Subdivision chronologique", repeatable: true },
      { code: "2", label: "Code du système (ex: rameau)" },
      { code: "3", label: "Identifiant d'autorité" },
    ]
  },
  {
    code: "601", label: "Nom de collectivité : Sujet", famille: "6", repeatable: true,
    ind1: {
      label: "Forme d'entrée",
      values: { "0": "Nom de collectivité en entrée directe", "1": "Lieu en entrée" }
    },
    sousZones: [
      { code: "a", label: "Nom de collectivité ou nom de juridiction" },
      { code: "b", label: "Subdivision", repeatable: true },
      { code: "c", label: "Lieu du congrès" },
      { code: "d", label: "Date du congrès" },
      { code: "e", label: "Subdivision de forme" },
      { code: "j", label: "Subdivision de forme", repeatable: true },
      { code: "x", label: "Subdivision de sujet", repeatable: true },
      { code: "y", label: "Subdivision géographique", repeatable: true },
      { code: "z", label: "Subdivision chronologique", repeatable: true },
      { code: "2", label: "Code du système" },
      { code: "3", label: "Identifiant d'autorité" },
    ]
  },
  {
    code: "605", label: "Titre : Sujet", famille: "6", repeatable: true,
    sousZones: [
      { code: "a", label: "Titre" },
      { code: "h", label: "Numéro de partie", repeatable: true },
      { code: "i", label: "Nom de partie", repeatable: true },
      { code: "j", label: "Subdivision de forme" },
      { code: "x", label: "Subdivision de sujet", repeatable: true },
      { code: "z", label: "Subdivision chronologique", repeatable: true },
      { code: "2", label: "Code du système" },
      { code: "3", label: "Identifiant d'autorité" },
    ]
  },
  {
    code: "606", label: "Nom commun : Sujet", famille: "6", repeatable: true,
    ind2: {
      label: "Thésaurus",
      values: {
        "0": "Thésaurus LCSH",
        "2": "MeSH",
        "4": "Source non spécifiée",
        "5": "Rameau",
        "6": "Répertoire de vedettes-matière (BnF/Laval)",
        "7": "Source précisée en $2",
      }
    },
    sousZones: [
      { code: "a", label: "Terme" },
      { code: "j", label: "Subdivision de forme", repeatable: true },
      { code: "x", label: "Subdivision de sujet", repeatable: true },
      { code: "y", label: "Subdivision géographique", repeatable: true },
      { code: "z", label: "Subdivision chronologique", repeatable: true },
      { code: "2", label: "Code du système (ex: rameau)" },
      { code: "3", label: "Identifiant d'autorité" },
    ]
  },
  {
    code: "607", label: "Nom géographique : Sujet", famille: "6", repeatable: true,
    sousZones: [
      { code: "a", label: "Nom géographique ou nom de juridiction" },
      { code: "j", label: "Subdivision de forme", repeatable: true },
      { code: "x", label: "Subdivision de sujet", repeatable: true },
      { code: "y", label: "Subdivision géographique", repeatable: true },
      { code: "z", label: "Subdivision chronologique", repeatable: true },
      { code: "2", label: "Code du système" },
      { code: "3", label: "Identifiant d'autorité" },
    ]
  },
  {
    code: "608", label: "Forme, genre ou caractéristiques physiques : Sujet", famille: "6", repeatable: true,
    sousZones: [
      { code: "a", label: "Terme" },
      { code: "j", label: "Subdivision de forme", repeatable: true },
      { code: "x", label: "Subdivision de sujet", repeatable: true },
      { code: "2", label: "Code du système" },
      { code: "3", label: "Identifiant d'autorité" },
    ]
  },
  {
    code: "610", label: "Termes de sujet non contrôlés", famille: "6", repeatable: true,
    sousZones: [
      { code: "a", label: "Terme", repeatable: true },
    ]
  },
  {
    code: "615", label: "Catégorie de sujet (code)", famille: "6", repeatable: true,
    sousZones: [
      { code: "a", label: "Catégorie principale" },
      { code: "b", label: "Sous-catégorie", repeatable: true },
      { code: "2", label: "Système de classification" },
    ]
  },
  {
    code: "620", label: "Lieu et date de l'item", famille: "6", repeatable: true,
    sousZones: [
      { code: "a", label: "Pays (ISO 3166)" },
      { code: "b", label: "État, province ou équivalent" },
      { code: "c", label: "Comté ou région" },
      { code: "d", label: "Ville" },
      { code: "e", label: "Lieu non contrôlé" },
      { code: "f", label: "Date de début" },
      { code: "g", label: "Date de fin" },
    ]
  },

  // ─── 7xx Responsabilité intellectuelle ───────────────────────────────────────

  {
    code: "700", label: "Nom de personne : Responsabilité principale", famille: "7", repeatable: false,
    ind1: {
      label: "Forme d'entrée",
      values: {
        "0": "Nom de famille en entrée",
        "1": "Prénom en entrée",
        "2": "Nom de famille et prénom en entrée",
        "3": "Nom de famille sans prénom",
      }
    },
    ind2: {
      label: "Vedette d'entrée supplémentaire",
      values: { "0": "Pas d'entrée secondaire", "1": "Entrée secondaire" }
    },
    sousZones: [
      { code: "a", label: "Nom de personne / Nom de famille" },
      { code: "b", label: "Prénom" },
      { code: "c", label: "Qualificatif autre que dates", repeatable: true },
      { code: "d", label: "Chiffres romains" },
      { code: "f", label: "Dates (naissance-mort)" },
      { code: "g", label: "Développement des initiales du prénom" },
      { code: "p", label: "Préfixe du nom de personne" },
      { code: "4", label: "Code de relation (ex: 070=auteur, 340=traducteur)", repeatable: true },
    ]
  },
  {
    code: "701", label: "Nom de personne : Responsabilité alternative", famille: "7", repeatable: true,
    ind1: {
      label: "Forme d'entrée",
      values: {
        "0": "Nom de famille en entrée",
        "1": "Prénom en entrée",
        "2": "Nom de famille et prénom",
        "3": "Nom de famille sans prénom",
      }
    },
    ind2: {
      label: "Vedette d'entrée supplémentaire",
      values: { "0": "Pas d'entrée secondaire", "1": "Entrée secondaire" }
    },
    sousZones: [
      { code: "a", label: "Nom de personne / Nom de famille" },
      { code: "b", label: "Prénom" },
      { code: "c", label: "Qualificatif autre que dates", repeatable: true },
      { code: "d", label: "Chiffres romains" },
      { code: "f", label: "Dates (naissance-mort)" },
      { code: "g", label: "Développement des initiales du prénom" },
      { code: "p", label: "Préfixe du nom de personne" },
      { code: "4", label: "Code de relation", repeatable: true },
    ]
  },
  {
    code: "702", label: "Nom de personne : Responsabilité secondaire", famille: "7", repeatable: true,
    ind1: {
      label: "Forme d'entrée",
      values: {
        "0": "Nom de famille en entrée",
        "1": "Prénom en entrée",
        "2": "Nom de famille et prénom",
      }
    },
    ind2: {
      label: "Vedette d'entrée supplémentaire",
      values: { "0": "Pas d'entrée secondaire", "1": "Entrée secondaire" }
    },
    sousZones: [
      { code: "a", label: "Nom de personne / Nom de famille" },
      { code: "b", label: "Prénom" },
      { code: "c", label: "Qualificatif autre que dates", repeatable: true },
      { code: "f", label: "Dates" },
      { code: "4", label: "Code de relation", repeatable: true },
    ]
  },
  {
    code: "710", label: "Nom de collectivité : Responsabilité principale", famille: "7", repeatable: false,
    ind1: {
      label: "Forme d'entrée",
      values: { "0": "Nom de collectivité en entrée directe", "1": "Nom de lieu en entrée" }
    },
    ind2: {
      label: "Vedette d'entrée supplémentaire",
      values: { "0": "Pas d'entrée secondaire", "1": "Entrée secondaire" }
    },
    sousZones: [
      { code: "a", label: "Nom de collectivité ou nom de juridiction" },
      { code: "b", label: "Subdivision", repeatable: true },
      { code: "c", label: "Lieu de réunion (congrès)" },
      { code: "d", label: "Date de réunion" },
      { code: "e", label: "Subdivision de forme" },
      { code: "f", label: "Date de l'œuvre" },
      { code: "4", label: "Code de relation", repeatable: true },
    ]
  },
  {
    code: "711", label: "Nom de collectivité : Responsabilité alternative", famille: "7", repeatable: true,
    ind1: {
      label: "Forme d'entrée",
      values: { "0": "Nom de collectivité en entrée directe", "1": "Nom de lieu en entrée" }
    },
    ind2: {
      label: "Vedette d'entrée supplémentaire",
      values: { "0": "Pas d'entrée secondaire", "1": "Entrée secondaire" }
    },
    sousZones: [
      { code: "a", label: "Nom de collectivité ou nom de juridiction" },
      { code: "b", label: "Subdivision", repeatable: true },
      { code: "c", label: "Lieu de réunion" },
      { code: "d", label: "Date de réunion" },
      { code: "4", label: "Code de relation", repeatable: true },
    ]
  },
  {
    code: "712", label: "Nom de collectivité : Responsabilité secondaire", famille: "7", repeatable: true,
    ind1: {
      label: "Forme d'entrée",
      values: { "0": "Nom de collectivité en entrée directe", "1": "Nom de lieu en entrée" }
    },
    ind2: {
      label: "Vedette d'entrée supplémentaire",
      values: { "0": "Pas d'entrée secondaire", "1": "Entrée secondaire" }
    },
    sousZones: [
      { code: "a", label: "Nom de collectivité ou nom de juridiction" },
      { code: "b", label: "Subdivision", repeatable: true },
      { code: "4", label: "Code de relation", repeatable: true },
    ]
  },
  {
    code: "720", label: "Nom de famille : Responsabilité principale", famille: "7", repeatable: false,
    sousZones: [
      { code: "a", label: "Nom de famille" },
      { code: "f", label: "Dates" },
      { code: "4", label: "Code de relation", repeatable: true },
    ]
  },
  {
    code: "721", label: "Nom de famille : Responsabilité alternative", famille: "7", repeatable: true,
    sousZones: [
      { code: "a", label: "Nom de famille" },
      { code: "f", label: "Dates" },
      { code: "4", label: "Code de relation", repeatable: true },
    ]
  },
  {
    code: "722", label: "Nom de famille : Responsabilité secondaire", famille: "7", repeatable: true,
    sousZones: [
      { code: "a", label: "Nom de famille" },
      { code: "f", label: "Dates" },
      { code: "4", label: "Code de relation", repeatable: true },
    ]
  },

  // ─── 8xx Usage international ──────────────────────────────────────────────────

  {
    code: "801", label: "Source d'origine", famille: "8", repeatable: true,
    ind2: {
      label: "Fonction",
      values: {
        "0": "Organisme d'origine",
        "1": "Organisme de transcription",
        "2": "Organisme de modification",
        "3": "Organisme de distribution",
        "4": "Organisme qui a effectué la révision",
      }
    },
    sousZones: [
      { code: "a", label: "Pays (ISO 3166)" },
      { code: "b", label: "Organisme" },
      { code: "c", label: "Date de la transaction (YYYYMMDD)" },
      { code: "g", label: "Règles de catalogage utilisées" },
      { code: "2", label: "Numéro d'édition UNIMARC" },
    ]
  },
  {
    code: "802", label: "Centre ISSN", famille: "8", repeatable: false,
    sousZones: [
      { code: "a", label: "Centre ISSN (code pays ISO 3166)" },
    ]
  },
  {
    code: "830", label: "Note générale de catalogage", famille: "8", repeatable: true,
    sousZones: [{ code: "a", label: "Texte de la note" }]
  },
  {
    code: "850", label: "Localisation (institution propriétaire)", famille: "8", repeatable: true,
    sousZones: [
      { code: "a", label: "Organisme propriétaire" },
    ]
  },
  {
    code: "852", label: "Localisation / cote", famille: "8", repeatable: true,
    ind1: {
      label: "Méthode de classement",
      values: {
        " ": "Non précisé",
        "0": "Classification du Congrès",
        "1": "Classification Dewey décimale",
        "2": "Classification nationale de médecine",
        "3": "Classification Sudoc",
        "4": "Classification par sources",
        "5": "Classification locale",
        "8": "Autre méthode de classement",
      }
    },
    ind2: {
      label: "Précision sur la cote",
      values: {
        " ": "Non précisé",
        "0": "Cote principale",
        "1": "Cote de copie individuelle",
        "2": "Cote non définie",
      }
    },
    sousZones: [
      { code: "a", label: "Localisation (bibliothèque / fonds)" },
      { code: "b", label: "Sous-localisation (salle, rayon)" },
      { code: "c", label: "Cote" },
      { code: "d", label: "Énumération séquentielle" },
      { code: "e", label: "Date de la publication" },
      { code: "f", label: "Pièce d'identification" },
      { code: "g", label: "Non prêtable : statut" },
      { code: "h", label: "Histoire du fonds" },
      { code: "i", label: "Inventaire" },
      { code: "j", label: "Numéro de copie" },
      { code: "k", label: "Préfixe d'appel de cote" },
      { code: "l", label: "Shelving form (type de rangement)" },
      { code: "m", label: "Suffixe d'appel de cote" },
      { code: "n", label: "Nombre total de copies" },
      { code: "p", label: "Code à barres" },
      { code: "q", label: "Condition de l'exemplaire" },
      { code: "r", label: "Inutilisable : raison" },
      { code: "s", label: "Numéro de copyright" },
      { code: "t", label: "Numéro de copie (séquentiel)" },
      { code: "x", label: "Note non publique" },
      { code: "z", label: "Note publique" },
    ]
  },
  {
    code: "856", label: "Accès et localisation électronique", famille: "8", repeatable: true,
    ind1: {
      label: "Méthode d'accès",
      values: {
        "0": "Email",
        "1": "FTP",
        "2": "Accès dial-up",
        "3": "Telnet",
        "4": "HTTP",
        "7": "Méthode précisée en $2",
      }
    },
    ind2: {
      label: "Relation avec l'item",
      values: {
        " ": "Non précisé",
        "0": "Ressource en ligne : ressource décrite",
        "1": "Ressource en ligne : version électronique",
        "2": "Ressource en ligne : ressource connexe",
        "8": "Aucune précision",
      }
    },
    sousZones: [
      { code: "a", label: "Nom d'hôte", repeatable: true },
      { code: "b", label: "Adresse IP", repeatable: true },
      { code: "c", label: "Informations de compression" },
      { code: "d", label: "Chemin d'accès", repeatable: true },
      { code: "f", label: "Nom du fichier électronique", repeatable: true },
      { code: "h", label: "Processeur de requêtes" },
      { code: "i", label: "Instruction" },
      { code: "j", label: "Numéro de bits par seconde" },
      { code: "k", label: "Mot de passe" },
      { code: "l", label: "Login" },
      { code: "m", label: "Contact pour l'accès" },
      { code: "n", label: "Nom du lieu de réseau" },
      { code: "o", label: "Système de stockage" },
      { code: "p", label: "Port" },
      { code: "q", label: "Format de fichier électronique" },
      { code: "r", label: "Paramètres" },
      { code: "s", label: "Taille du fichier", repeatable: true },
      { code: "t", label: "Temps de connexion" },
      { code: "u", label: "URL", repeatable: true },
      { code: "v", label: "Heures d'accès" },
      { code: "w", label: "Identifiant d'enregistrement" },
      { code: "x", label: "Note non publique" },
      { code: "y", label: "Texte du lien" },
      { code: "z", label: "Note publique" },
      { code: "2", label: "Méthode d'accès (code)" },
    ]
  },
  {
    code: "886", label: "Données issues d'autres formats", famille: "8", repeatable: true,
    ind1: {
      label: "Type de données",
      values: { "0": "Leader", "1": "Zone de longueur fixe", "2": "Zone de longueur variable" }
    },
    sousZones: [
      { code: "0", label: "Contenu du Leader" },
      { code: "1", label: "Contenu de la zone de longueur fixe" },
      { code: "2", label: "Étiquette de la zone de longueur variable" },
      { code: "a", label: "Contenu de la zone" },
      { code: "b", label: "Contenu de la zone : 1er indicateur" },
      { code: "c", label: "Contenu de la zone : 2e indicateur" },
    ]
  },

  // ─── 9xx Usage local ──────────────────────────────────────────────────────────

  {
    code: "900", label: "Zone locale 900 (usage libre)", famille: "9", repeatable: true,
    sousZones: [
      { code: "a", label: "Données locales" },
    ]
  },
  {
    code: "901", label: "Zone locale 901 (usage libre)", famille: "9", repeatable: true,
    sousZones: [{ code: "a", label: "Données locales" }]
  },
  {
    code: "902", label: "Zone locale 902 (usage libre)", famille: "9", repeatable: true,
    sousZones: [{ code: "a", label: "Données locales" }]
  },
  {
    code: "903", label: "Zone locale 903 (usage libre)", famille: "9", repeatable: true,
    sousZones: [{ code: "a", label: "Données locales" }]
  },
  {
    code: "904", label: "Zone locale 904 (usage libre)", famille: "9", repeatable: true,
    sousZones: [{ code: "a", label: "Données locales" }]
  },
  {
    code: "905", label: "Zone locale 905 (usage libre)", famille: "9", repeatable: true,
    sousZones: [{ code: "a", label: "Données locales" }]
  },
  {
    code: "906", label: "Zone locale 906 (usage libre)", famille: "9", repeatable: true,
    sousZones: [{ code: "a", label: "Données locales" }]
  },
  {
    code: "907", label: "Zone locale 907 (usage libre)", famille: "9", repeatable: true,
    sousZones: [{ code: "a", label: "Données locales" }]
  },
  {
    code: "908", label: "Zone locale 908 (usage libre)", famille: "9", repeatable: true,
    sousZones: [{ code: "a", label: "Données locales" }]
  },
  {
    code: "909", label: "Zone locale 909 (usage libre)", famille: "9", repeatable: true,
    sousZones: [{ code: "a", label: "Données locales" }]
  },
  {
    code: "910", label: "Zone locale 910 (usage libre)", famille: "9", repeatable: true,
    sousZones: [{ code: "a", label: "Données locales" }]
  },
  {
    code: "915", label: "Zone locale 915 (usage libre)", famille: "9", repeatable: true,
    sousZones: [{ code: "a", label: "Données locales" }]
  },
  {
    code: "920", label: "Zone locale 920 (usage libre)", famille: "9", repeatable: true,
    sousZones: [{ code: "a", label: "Données locales" }]
  },
  {
    code: "930", label: "Zone locale 930 (usage libre)", famille: "9", repeatable: true,
    sousZones: [{ code: "a", label: "Données locales" }]
  },
  {
    code: "940", label: "Zone locale 940 (usage libre)", famille: "9", repeatable: true,
    sousZones: [{ code: "a", label: "Données locales" }]
  },
  {
    code: "950", label: "Zone locale 950 (usage libre)", famille: "9", repeatable: true,
    sousZones: [{ code: "a", label: "Données locales" }]
  },
  {
    code: "960", label: "Zone locale 960 (usage libre)", famille: "9", repeatable: true,
    sousZones: [{ code: "a", label: "Données locales" }]
  },
  {
    code: "970", label: "Zone locale 970 (usage libre)", famille: "9", repeatable: true,
    sousZones: [{ code: "a", label: "Données locales" }]
  },
  {
    code: "980", label: "Zone locale 980 (usage libre)", famille: "9", repeatable: true,
    sousZones: [{ code: "a", label: "Données locales" }]
  },
  {
    code: "990", label: "Zone locale 990 (usage libre)", famille: "9", repeatable: true,
    sousZones: [{ code: "a", label: "Données locales" }]
  },
  {
    code: "995", label: "Exemplaire (usage national France : 995)", famille: "9", repeatable: true,
    sousZones: [
      { code: "b", label: "Bibliothèque / établissement" },
      { code: "c", label: "Cote" },
      { code: "d", label: "Section" },
      { code: "e", label: "Code statistique (type de document)" },
      { code: "f", label: "Code-barres" },
      { code: "k", label: "Statut de prêt (1=prêtable, 2=exclu du prêt)" },
      { code: "l", label: "Localisation (salle, rayon)" },
      { code: "m", label: "Type de document" },
      { code: "n", label: "Note publique" },
      { code: "o", label: "Note de traitement" },
      { code: "p", label: "Prix d'achat" },
      { code: "q", label: "Date d'acquisition (YYYYMMDD)" },
      { code: "r", label: "Date de retour prévue (YYYYMMDD)" },
      { code: "s", label: "Statut (disponible, prêtée, perdue…)" },
      { code: "t", label: "Numéro d'inventaire" },
      { code: "u", label: "URL de la ressource en ligne" },
      { code: "z", label: "Note interne" },
    ]
  },
  {
    code: "999", label: "Zone locale 999 (usage libre)", famille: "9", repeatable: true,
    sousZones: [{ code: "a", label: "Données locales" }]
  },
]

export const ZONES_MAP: Record<string, ZoneDef> = Object.fromEntries(ZONES.map(z => [z.code, z]))

export function getZonesByFamille(famille: string): ZoneDef[] {
  return ZONES.filter(z => z.famille === famille)
}
