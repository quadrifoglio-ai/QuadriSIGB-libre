/**
 * Tests du comparateur de tri.
 * Exécution : node src/lib/tri.test.ts (Node lit les types nativement).
 */
import { comparerValeurs, estVide, trierPar } from './tri.ts'

let echecs = 0
let reussites = 0

function verifier(intitule: string, obtenu: unknown, attendu: unknown): void {
  const memeValeur = JSON.stringify(obtenu) === JSON.stringify(attendu)
  if (memeValeur) {
    reussites += 1
  } else {
    echecs += 1
    console.error(`ÉCHEC : ${intitule}\n   attendu : ${JSON.stringify(attendu)}\n   obtenu  : ${JSON.stringify(obtenu)}`)
  }
}

function ordre(valeurs: unknown[], sens: 'asc' | 'desc' = 'asc'): unknown[] {
  return [...valeurs].sort((a, b) => comparerValeurs(a, b, sens))
}

/* ---- ordre alphabétique français : accents et casse ignorés ---- */

verifier(
  'les accents ne changent pas le rang de la lettre',
  ordre(['Zèbre', 'école', 'Élan', 'avion']),
  ['avion', 'école', 'Élan', 'Zèbre'],
)

verifier(
  'les majuscules ne passent pas avant les minuscules',
  ordre(['banane', 'Abricot', 'cerise']),
  ['Abricot', 'banane', 'cerise'],
)

verifier(
  'un accent ne suffit pas à départager avant la lettre suivante',
  ordre(['éveil', 'europe', 'exil']),
  ['europe', 'éveil', 'exil'],
)

/* ---- nombres inclus dans les chaînes ---- */

verifier(
  'les nombres dans les chaînes sont comparés comme des nombres',
  ordre(['doc 10', 'doc 2', 'doc 1']),
  ['doc 1', 'doc 2', 'doc 10'],
)

verifier(
  'les cotes numérotées se rangent dans l’ordre des numéros',
  ordre(['R 100 DUR', 'R 20 DUR', 'R 3 DUR']),
  ['R 3 DUR', 'R 20 DUR', 'R 100 DUR'],
)

verifier(
  'les nombres réels sont comparés numériquement, pas lettre à lettre',
  ordre([10, 2, 1, 20]),
  [1, 2, 10, 20],
)

/* ---- sens du tri ---- */

verifier(
  'le sens décroissant renverse le classement',
  ordre(['avion', 'école', 'Zèbre'], 'desc'),
  ['Zèbre', 'école', 'avion'],
)

verifier(
  'le sens décroissant renverse aussi les nombres',
  ordre([1, 2, 10], 'desc'),
  [10, 2, 1],
)

/* ---- valeurs vides toujours en fin ---- */

// Array.sort place les undefined en fin sans passer par le comparateur ;
// les autres valeurs vides gardent entre elles leur ordre d'origine.
verifier(
  'les valeurs vides ferment la liste en tri croissant',
  ordre(['b', null, 'a', '', undefined, '   ']),
  ['a', 'b', null, '', '   ', undefined],
)

verifier(
  'les valeurs vides ferment aussi la liste en tri décroissant',
  ordre(['b', null, 'a', ''], 'desc'),
  ['b', 'a', null, ''],
)

verifier('une chaîne blanche est vide', estVide('   '), true)
verifier('zéro n’est pas une valeur vide', estVide(0), false)
verifier('false n’est pas une valeur vide', estVide(false), false)
verifier('un tableau sans élément est vide', estVide([]), true)
verifier('un nombre invalide est vide', estVide(Number.NaN), true)

verifier(
  'zéro reste classé avant les autres nombres et non rejeté en fin',
  ordre([5, 0, null, 3]),
  [0, 3, 5, null],
)

/* ---- booléens et dates ---- */

verifier(
  'les booléens se classent du non au oui',
  ordre([true, false, true]),
  [false, true, true],
)

verifier(
  'les dates se classent par ordre chronologique',
  ordre([new Date('2026-03-01'), new Date('2025-01-01')]).map(d => (d as Date).toISOString().slice(0, 10)),
  ['2025-01-01', '2026-03-01'],
)

/* ---- tri d'objets sur une clé ---- */

const lignes = [
  { titre: 'Étude 10', auteur: 'Durand' },
  { titre: 'Étude 2', auteur: '' },
  { titre: 'analyse', auteur: 'Alard' },
]

verifier(
  'le tri par clé applique les mêmes règles',
  trierPar(lignes, 'titre').map(l => l.titre),
  ['analyse', 'Étude 2', 'Étude 10'],
)

verifier(
  'une clé vide sur une ligne rejette cette ligne en fin',
  trierPar(lignes, 'auteur').map(l => l.auteur),
  ['Alard', 'Durand', ''],
)

verifier(
  'un accesseur permet de trier une colonne calculée',
  trierPar(lignes, 'longueur', 'asc', l => l.titre.length).map(l => l.titre),
  ['Étude 2', 'analyse', 'Étude 10'],
)

verifier(
  'le tri ne modifie pas le tableau d’origine',
  lignes.map(l => l.titre),
  ['Étude 10', 'Étude 2', 'analyse'],
)

/* ---- bilan ---- */

console.log(`${reussites} vérifications réussies, ${echecs} en échec.`)
if (echecs > 0) (globalThis as any).process.exit(1)
