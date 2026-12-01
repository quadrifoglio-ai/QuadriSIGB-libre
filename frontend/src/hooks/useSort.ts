import { useState, useMemo } from 'react'
import { comparateurSur, type SensTri } from '../lib/tri'

export type SortDir = SensTri
export interface SortState { key: string; dir: SortDir }

/** Accesseurs de colonnes calculées : clé de tri vers la valeur à comparer. */
export type Accesseurs<T> = Record<string, (element: T) => unknown>

/**
 * Activer la colonne déjà triée renverse le sens ; activer une autre colonne
 * la classe dans le sens d'entrée, croissant sauf mention contraire. Une liste
 * de scores ou de comptages se lit d'abord par le haut : ces pages demandent
 * donc un sens d'entrée décroissant.
 */
function basculer(precedent: SortState, key: string, sensEntree: SortDir): SortState {
  return precedent.key === key
    ? { key, dir: precedent.dir === 'asc' ? 'desc' : 'asc' }
    : { key, dir: sensEntree }
}

/**
 * Tri d'une liste entièrement chargée côté navigateur.
 * Le classement suit le comparateur unique de l'application.
 */
export function useSort<T>(
  items: T[],
  defaultKey = '',
  defaultDir: SortDir = 'asc',
  accesseurs?: Accesseurs<T>,
  sensEntree: SortDir = 'asc',
) {
  const [sort, setSort] = useState<SortState>({ key: defaultKey, dir: defaultDir })

  const toggle = (key: string) => setSort(prev => basculer(prev, key, sensEntree))

  const sorted = useMemo(() => {
    if (!sort.key || !items.length) return items
    return [...items].sort(comparateurSur<T>(sort.key, sort.dir, accesseurs?.[sort.key]))
  }, [items, sort, accesseurs])

  return { sorted, sort, toggle }
}

/**
 * Tri d'une liste paginée par le serveur : l'état de tri est tenu ici,
 * la page l'envoie dans sa requête et le classement est fait par la base.
 * Aucun tri local n'est appliqué, il ne porterait que sur la page affichée
 * et donnerait un classement faux.
 */
export function useSortServeur(
  defaultKey = '',
  defaultDir: SortDir = 'asc',
  sensEntree: SortDir = 'asc',
) {
  const [sort, setSort] = useState<SortState>({ key: defaultKey, dir: defaultDir })
  const toggle = (key: string) => setSort(prev => basculer(prev, key, sensEntree))
  return { sort, toggle }
}
