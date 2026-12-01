import { ListOrdered } from 'lucide-react'
import type { Heading } from '../../lib/cmsContent'

interface Props {
  headings: Heading[]
}

export default function PageToc({ headings }: Props) {
  if (headings.length < 3) return null
  return (
    <nav aria-label="Sommaire de la page"
      className="rounded-2xl border border-gray-100 bg-gray-50/60 px-5 py-4">
      <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide flex items-center gap-1.5 mb-2">
        <ListOrdered size={12} /> Dans cette page
      </p>
      <ol className="space-y-1 text-sm">
        {headings.map(h => (
          <li key={h.id} className={h.level === 3 ? 'ml-4' : ''}>
            <a href={`#${h.id}`}
              className="text-gray-700 hover:text-primary hover:underline">
              {h.text}
            </a>
          </li>
        ))}
      </ol>
    </nav>
  )
}
