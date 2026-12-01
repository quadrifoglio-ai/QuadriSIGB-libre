import { Link } from 'react-router-dom'
import { ChevronRight, Home } from 'lucide-react'

export interface BreadcrumbPage {
  id: number
  slug: string
  titre: string
  type: 'builtin' | 'custom'
  parent_id: number | null
}

const BUILTIN_URLS: Record<string, string> = {
  accueil: '/', catalogue: '/catalogue', bibliotheque: '/bibliotheque',
  agenda: '/agenda', 'mon-compte': '/mon-compte',
}
function urlOf(p: BreadcrumbPage) {
  return BUILTIN_URLS[p.slug] ?? (p.type === 'builtin' ? `/${p.slug}` : `/page/${p.slug}`)
}

interface Props {
  page: BreadcrumbPage
  allPages: BreadcrumbPage[]
}

export default function Breadcrumb({ page, allPages }: Props) {
  // Remonte les ancêtres par parent_id
  const chain: BreadcrumbPage[] = []
  let cur: BreadcrumbPage | undefined = page
  let safety = 5
  while (cur && safety-- > 0) {
    chain.unshift(cur)
    cur = cur.parent_id != null ? allPages.find(p => p.id === cur!.parent_id) : undefined
  }
  if (chain.length <= 1) return null
  return (
    <nav aria-label="Fil d'Ariane" className="text-xs text-gray-500 flex items-center gap-1.5 flex-wrap">
      <Link to="/" className="flex items-center gap-1 hover:text-primary">
        <Home size={11} /> Accueil
      </Link>
      {chain.map((p, i) => {
        const isLast = i === chain.length - 1
        return (
          <span key={p.id} className="flex items-center gap-1.5">
            <ChevronRight size={11} className="text-gray-300" />
            {isLast ? (
              <span className="text-gray-700 font-medium" aria-current="page">{p.titre}</span>
            ) : (
              <Link to={urlOf(p)} className="hover:text-primary">{p.titre}</Link>
            )}
          </span>
        )
      })}
    </nav>
  )
}
