/**
 * Essais de la localisation d'exemplaire : rayon permanent, séjour provisoire.
 *
 * Exécution : node src/lib/localisation_exemplaire.test.ts
 */
import {
  deplacementEnCours,
  localisationDuJour,
  mentionDeplacement,
  libelleTypeCote,
  abregeTypeCote,
} from './localisation_exemplaire.ts'
import type { LocalisationExemplaire } from './localisation_exemplaire.ts'

let echecs = 0
let reussites = 0

function verifier(intitule: string, obtenu: unknown, attendu: unknown): void {
  if (JSON.stringify(obtenu) === JSON.stringify(attendu)) {
    reussites += 1
  } else {
    echecs += 1
    console.error(`ÉCHEC : ${intitule}\n   attendu : ${JSON.stringify(attendu)}\n   obtenu  : ${JSON.stringify(obtenu)}`)
  }
}

const enVitrine: LocalisationExemplaire = {
  localisation: 'Magasin 2',
  localisation_temporaire: 'Vitrine du hall',
  localisation_temporaire_fin: '2026-09-30',
}

const aSaPlace: LocalisationExemplaire = { localisation: 'Magasin 2' }

/* ---- le déplacement provisoire et son échéance ---- */

verifier(
  'un séjour dont la date est à venir vaut',
  deplacementEnCours(enVitrine, '2026-09-01'),
  true,
)

verifier(
  'le dernier jour du séjour compte encore',
  deplacementEnCours(enVitrine, '2026-09-30'),
  true,
)

verifier(
  "le lendemain de l'échéance, l'exemplaire est rentré",
  deplacementEnCours(enVitrine, '2026-10-01'),
  false,
)

verifier(
  'un séjour sans échéance dure jusqu’à ce qu’un agent le lève',
  deplacementEnCours({ localisation: 'Magasin 2', localisation_temporaire: 'Atelier de reliure' }, '2030-01-01'),
  true,
)

verifier(
  'un exemplaire à sa place ne se dit pas déplacé',
  deplacementEnCours(aSaPlace, '2026-09-01'),
  false,
)

verifier(
  'une localisation temporaire vide ne déplace rien',
  deplacementEnCours({ localisation: 'Magasin 2', localisation_temporaire: '   ' }, '2026-09-01'),
  false,
)

/* ---- la localisation utile au lecteur ---- */

verifier(
  'pendant le séjour, le lecteur est envoyé à la vitrine',
  localisationDuJour(enVitrine, '2026-09-15'),
  'Vitrine du hall',
)

verifier(
  "passée l'échéance, le lecteur est renvoyé au rayon",
  localisationDuJour(enVitrine, '2026-10-02'),
  'Magasin 2',
)

verifier(
  'la localisation permanente reste lisible pendant le séjour',
  enVitrine.localisation,
  'Magasin 2',
)

/* ---- le bandeau posé sur la fiche ---- */

verifier(
  'le bandeau nomme le lieu, la date et le rayon de retour',
  mentionDeplacement(enVitrine, '2026-09-15'),
  "Déplacé en Vitrine du hall jusqu'au 30/09/2026 puis retour en Magasin 2",
)

verifier(
  'un séjour sans échéance le dit',
  mentionDeplacement({ localisation: 'Magasin 2', localisation_temporaire: 'Atelier de reliure' }, '2026-09-15'),
  'Déplacé en Atelier de reliure, sans date de retour prévue',
)

verifier(
  'aucun bandeau pour un exemplaire à sa place',
  mentionDeplacement(aSaPlace, '2026-09-15'),
  '',
)

verifier(
  'aucun bandeau une fois le séjour terminé',
  mentionDeplacement(enVitrine, '2026-11-01'),
  '',
)

/* ---- systèmes de cotation ---- */

const types = [
  { code: 'dewey', libelle: 'Classification décimale de Dewey', abrege: 'Dewey' },
  { code: 'nlm', libelle: 'Classification de la National Library of Medicine', abrege: 'NLM' },
]

verifier(
  'un code connu se lit en toutes lettres',
  libelleTypeCote('nlm', types),
  'Classification de la National Library of Medicine',
)

verifier(
  'un champ vide se montre par un tiret',
  libelleTypeCote(null, types),
  '',
)

verifier(
  'un code repris d’un autre système reste affiché tel quel',
  libelleTypeCote('lc', types),
  'lc',
)

verifier(
  'la colonne de tableau abrège le système',
  abregeTypeCote('nlm', types),
  'NLM',
)

verifier(
  'un champ vide abrégé se montre aussi par un tiret',
  abregeTypeCote('', types),
  '',
)

console.log(`${reussites} essai(s) réussi(s), ${echecs} échec(s)`)
// Une exception suffit à rendre un code de sortie non nul, sans réclamer les
// types de Node que le projet n'installe pas.
if (echecs > 0) throw new Error(`${echecs} essai(s) en échec`)
