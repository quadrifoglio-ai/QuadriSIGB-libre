import { Link, useLocation } from 'react-router-dom'
import { ChevronDown, ChevronRight } from 'lucide-react'
import { useState } from 'react'
import { clsx } from 'clsx'
import type { NavItem } from '../../hooks/useSiteConfig'

// « ressources-en-ligne » et « articles » n'apparaissent au menu que si un
// bibliothécaire les ajoute depuis Administration puis Pages et menu : la
// navigation publique reste administrable, et ces rubriques n'ont de sens que
// leur module activé.
const BUILTIN_SLUGS = new Set(['accueil', 'catalogue', 'bibliotheque', 'agenda', 'mon-compte',
                               'ressources-en-ligne', 'articles', 'actualites'])

export function pageUrl(item: NavItem) {
  if (item.slug === 'accueil') return '/'
  if (BUILTIN_SLUGS.has(item.slug)) return `/${item.slug}`
  return `/page/${item.slug}`
}

export function NavLink({ item, onClick }: { item: NavItem; onClick?: () => void }) {
  const { pathname } = useLocation()
  const url = pageUrl(item)
  const active = item.slug === 'accueil' ? pathname === '/' : pathname.startsWith(url)
  return (
    <Link to={url} onClick={onClick}
      className={clsx(
        'px-3 py-1.5 rounded-lg text-sm font-medium transition-colors',
        active ? 'bg-primary/10 text-primary' : 'text-gray-600 hover:text-gray-900 hover:bg-gray-100'
      )}
      aria-current={active ? 'page' : undefined}>
      {item.titre}
    </Link>
  )
}

// Item de sous-menu emboîté (niveaux 2+) : récursif pour autoriser une profondeur arbitraire
function SubmenuItem({ item, onClick }: { item: NavItem; onClick?: () => void }) {
  const url = pageUrl(item)
  const [open, setOpen] = useState(false)
  const hasChildren = !!item.children?.length

  if (!hasChildren) {
    return (
      <Link role="menuitem" to={url} onClick={onClick}
        className="block px-4 py-2 text-sm text-gray-700 hover:bg-gray-50 hover:text-primary">
        {item.titre}
      </Link>
    )
  }

  return (
    <div className="relative"
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}>
      <Link role="menuitem" to={url} onClick={onClick}
        className="flex items-center justify-between gap-2 px-4 py-2 text-sm text-gray-700 hover:bg-gray-50 hover:text-primary">
        <span>{item.titre}</span>
        <ChevronRight size={12} className="text-gray-400" />
      </Link>
      {open && (
        <div role="menu" className="absolute top-0 left-full bg-white border border-gray-100 rounded-xl shadow-lg py-1 min-w-[180px] z-50">
          {item.children!.map(child => (
            <SubmenuItem key={child.id} item={child} onClick={onClick} />
          ))}
        </div>
      )}
    </div>
  )
}

export function DropdownItem({ item, onClick }: { item: NavItem; onClick?: () => void }) {
  const { pathname } = useLocation()
  const url = pageUrl(item)
  const active = item.slug === 'accueil' ? pathname === '/' : pathname.startsWith(url)
  const [open, setOpen] = useState(false)

  if (!item.children?.length) return <NavLink item={item} onClick={onClick} />

  return (
    <div className="relative"
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}
      onKeyDown={e => { if (e.key === 'Escape') setOpen(false) }}>
      <button
        aria-haspopup="menu" aria-expanded={open}
        onClick={() => setOpen(o => !o)}
        className={clsx(
          'flex items-center gap-1 px-3 py-1.5 rounded-lg text-sm font-medium transition-colors',
          active ? 'bg-primary/10 text-primary' : 'text-gray-600 hover:text-gray-900 hover:bg-gray-100'
        )}>
        {item.titre} <ChevronDown size={12} />
      </button>
      {open && (
        <div role="menu" className="absolute top-full left-0 mt-1 bg-white border border-gray-100 rounded-xl shadow-lg py-1 min-w-[180px] z-50">
          {item.children.map(child => (
            <SubmenuItem key={child.id} item={child} onClick={() => { setOpen(false); onClick?.() }} />
          ))}
        </div>
      )}
    </div>
  )
}

// Item de menu mobile (récursif) : chaque niveau ajoute une indentation et un dépliant
export function MobileNavItem({ item, depth = 0, onNavigate }: { item: NavItem; depth?: number; onNavigate: () => void }) {
  const { pathname } = useLocation()
  const url = pageUrl(item)
  const active = item.slug === 'accueil' ? pathname === '/' : pathname.startsWith(url) && url !== '/'
  const hasChildren = !!item.children?.length
  const [expanded, setExpanded] = useState(false)
  const padLeft = depth === 0 ? 'pl-3' : depth === 1 ? 'pl-6' : 'pl-9'

  if (!hasChildren) {
    return (
      <Link to={url} onClick={onNavigate}
        className={clsx(
          'flex items-center pr-3 py-2.5 rounded-lg text-sm font-medium', padLeft,
          active ? 'bg-primary/10 text-primary' : depth === 0 ? 'text-gray-700 hover:bg-gray-100' : 'text-gray-600 hover:bg-gray-100'
        )}>
        {item.titre}
      </Link>
    )
  }

  return (
    <div>
      <button
        onClick={() => setExpanded(e => !e)}
        className={clsx(
          'w-full flex items-center justify-between pr-3 py-2.5 rounded-lg text-sm font-medium', padLeft,
          active ? 'bg-primary/10 text-primary' : depth === 0 ? 'text-gray-700 hover:bg-gray-100' : 'text-gray-600 hover:bg-gray-100'
        )}>
        {item.titre}
        <ChevronDown size={14} className={clsx('transition-transform', expanded && 'rotate-180')} />
      </button>
      {expanded && (
        <div className="mt-1 space-y-1">
          {item.children!.map(child => (
            <MobileNavItem key={child.id} item={child} depth={depth + 1} onNavigate={onNavigate} />
          ))}
        </div>
      )}
    </div>
  )
}
