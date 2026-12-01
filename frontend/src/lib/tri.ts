/**
 * Comparateur unique de l'application pour le tri des colonnes de tableau.
 *
 * Règles appliquées partout, sans exception :
 *  - ordre alphabétique français, accents et casse ignorés pour le classement ;
 *  - les nombres contenus dans les chaînes sont comparés comme des nombres,
 *    « document 2 » se range donc avant « document 10 » ;
 *  - les valeurs vides sont rejetées en fin de liste dans les deux sens de tri ;
 *  - deux valeurs qui ne diffèrent que par les accents ou la casse gardent un
 *    ordre stable, départagé par une comparaison stricte.
 */

export type SensTri = 'asc' | 'desc'

/** Classement principal : accents et casse ignorés, nombres reconnus. */
const collateurPrincipal = new Intl.Collator('fr', {
  numeric: true,
  sensitivity: 'base',
})

/** Départage les valeurs jugées équivalentes par le classement principal. */
const collateurStrict = new Intl.Collator('fr', {
  numeric: true,
  sensitivity: 'variant',
})

/**
 * Une valeur est vide quand elle ne porte aucune information classable :
 * absence de valeur, chaîne blanche, nombre invalide, tableau sans élément.
 */
export function estVide(valeur: unknown): boolean {
  if (valeur === null || valeur === undefined) return true
  if (typeof valeur === 'string') return valeur.trim() === ''
  if (typeof valeur === 'number') return Number.isNaN(valeur)
  if (valeur instanceof Date) return Number.isNaN(valeur.getTime())
  if (Array.isArray(valeur)) return valeur.length === 0
  return false
}

/**
 * Compare deux valeurs selon les règles de tri du produit.
 * Renvoie un nombre négatif, nul ou positif, comme attendu par Array.sort.
 */
export function comparerValeurs(a: unknown, b: unknown, sens: SensTri = 'asc'): number {
  const aEstVide = estVide(a)
  const bEstVide = estVide(b)
  // Les valeurs vides descendent en fin de liste que le tri soit croissant ou décroissant.
  if (aEstVide && bEstVide) return 0
  if (aEstVide) return 1
  if (bEstVide) return -1

  const signe = sens === 'asc' ? 1 : -1

  if (typeof a === 'boolean' || typeof b === 'boolean') {
    return signe * (Number(a) - Number(b))
  }

  if (a instanceof Date && b instanceof Date) {
    return signe * (a.getTime() - b.getTime())
  }

  if (typeof a === 'number' && typeof b === 'number') {
    return signe * (a - b)
  }

  const chaineA = a instanceof Date ? a.toISOString() : String(a)
  const chaineB = b instanceof Date ? b.toISOString() : String(b)

  let ecart = collateurPrincipal.compare(chaineA, chaineB)
  if (ecart === 0) ecart = collateurStrict.compare(chaineA, chaineB)
  return signe * ecart
}

/**
 * Construit un comparateur d'objets sur une clé donnée.
 * L'accesseur permet de trier une colonne calculée qui ne correspond pas
 * directement à un champ de l'objet.
 */
export function comparateurSur<T>(
  cle: string,
  sens: SensTri = 'asc',
  accesseur?: (element: T) => unknown,
): (a: T, b: T) => number {
  const lire = accesseur ?? ((element: T) => (element as Record<string, unknown>)?.[cle])
  return (a, b) => comparerValeurs(lire(a), lire(b), sens)
}

/** Trie une copie du tableau ; le tableau d'origine n'est pas modifié. */
export function trierPar<T>(
  elements: readonly T[],
  cle: string,
  sens: SensTri = 'asc',
  accesseur?: (element: T) => unknown,
): T[] {
  return [...elements].sort(comparateurSur<T>(cle, sens, accesseur))
}
