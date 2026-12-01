import type { ReactNode } from 'react'
import { ChevronUp, ChevronDown } from 'lucide-react'
import type { SortState } from '../hooks/useSort'

interface Props {
  label: string
  sortKey: string
  sort: SortState
  onSort: (key: string) => void
  className?: string
  /** Contenu ajouté en fin de cellule, par exemple une poignée de largeur. */
  children?: ReactNode
}

/**
 * En-tête de colonne triable, unique dans l'application.
 * L'état courant du tri est porté par l'attribut aria-sort de la cellule,
 * et le déclencheur est un bouton pour rester utilisable au clavier.
 */
export default function SortHeader({ label, sortKey, sort, onSort, className = '', children }: Props) {
  const active = sort.key === sortKey
  const etatTri = active ? (sort.dir === 'asc' ? 'ascending' : 'descending') : 'none'
  return (
    <th
      scope="col"
      aria-sort={etatTri}
      className={`relative px-4 py-3 text-left font-medium select-none ${className}`}
    >
      <button
        type="button"
        onClick={() => onSort(sortKey)}
        className="inline-flex items-center gap-1 cursor-pointer hover:text-primary transition-colors rounded focus:outline-none focus-visible:ring-2 focus-visible:ring-primary"
      >
        {label}
        <span aria-hidden="true" className="inline-flex flex-col -space-y-1">
          <ChevronUp size={10} className={active && sort.dir === 'asc' ? 'text-primary' : 'text-gray-300'} />
          <ChevronDown size={10} className={active && sort.dir === 'desc' ? 'text-primary' : 'text-gray-300'} />
        </span>
      </button>
      {children}
    </th>
  )
}
