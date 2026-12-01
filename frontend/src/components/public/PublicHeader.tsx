import { Link, useLocation, useNavigate } from 'react-router-dom'
import { LogOut, BookOpen, User, Menu, X, Settings, Search } from 'lucide-react'
import { useState } from 'react'
import { clsx } from 'clsx'
import { usePatronAuth } from '../../contexts/PublicAuthContext'
import { useSiteConfig } from '../../hooks/useSiteConfig'
import { DropdownItem, MobileNavItem } from './PublicNav'
import LangSwitcher from './LangSwitcher'

/** Recherche de l'en-tête : l'accueil et le catalogue portent déjà leur propre barre. */
function RechercheEntete({ classe }: { classe: string }) {
  const navigate = useNavigate()
  const [q, setQ] = useState('')
  return (
    <form role="search" className={classe} onSubmit={e => { e.preventDefault(); navigate(q.trim() ? `/catalogue?q=${encodeURIComponent(q.trim())}` : '/catalogue'); setQ('') }}>
      <div className="relative w-full">
        <Search size={14} className="absolute left-2.5 top-1/2 -translate-y-1/2 text-gray-500" aria-hidden />
        <input type="search" value={q} onChange={e => setQ(e.target.value)} placeholder="Rechercher au catalogue" aria-label="Rechercher dans le catalogue"
          className="w-full pl-8 pr-2 py-1.5 text-sm border border-gray-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-primary/30" />
      </div>
    </form>
  )
}

export default function PublicHeader() {
  const { pathname } = useLocation()
  const { patron, logout } = usePatronAuth()
  const { nomBib, logoUrl, nav, headerHtml, enteteDisposition, banniereUrl } = useSiteConfig()
  const [menuOpen, setMenuOpen] = useState(false)
  const isStaff = typeof window !== 'undefined' && !!localStorage.getItem('sigb_token')

  const navItems = nav.filter(p => p.slug !== 'accueil' && p.slug !== 'mon-compte')
  const avecRecherche = pathname !== '/' && pathname !== '/catalogue'
  const centre = enteteDisposition === 'centre'
  const droite = enteteDisposition === 'droite'

  return (
    <header className="bg-white border-b-2 border-accent sticky top-0 z-40">
      {headerHtml && (
        <div className="bg-gray-50 border-b border-gray-100">
          <div className="max-w-5xl mx-auto px-4 py-1.5 text-xs text-gray-600"
            dangerouslySetInnerHTML={{ __html: headerHtml }} />
        </div>
      )}
      <div className={clsx('max-w-6xl mx-auto px-4 flex flex-wrap items-center gap-x-2 sm:gap-x-4 gap-y-1 py-1.5 min-h-14', centre && 'justify-center')}>
        <Link to="/" className={clsx('flex items-center gap-2 font-bold text-gray-900 shrink-0', centre && 'w-full justify-center', droite && 'order-last')} aria-label="Accueil">
          {logoUrl
            ? <img src={logoUrl} alt={nomBib} className="h-8 object-contain" />
            : <BookOpen size={20} className="text-primary" />}
          <span className="hidden sm:inline">{nomBib}</span>
        </Link>

        <nav className="hidden md:flex items-center gap-1 flex-1 whitespace-nowrap" aria-label="Navigation principale">
          {navItems.map(item => <DropdownItem key={item.id} item={item} />)}
          <Link to="/contact"
            className={clsx('px-3 py-1.5 rounded-lg text-sm font-medium transition-colors',
              pathname === '/contact' ? 'bg-primary/10 text-primary' : 'text-gray-600 hover:text-gray-900 hover:bg-gray-50')}>
            Contact
          </Link>
        </nav>

        <div className={clsx('flex items-center gap-1 sm:gap-2', !centre && 'ml-auto')}>
          {isStaff && (
            <a href="/admin"
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium text-primary bg-primary/10 hover:bg-primary/20 transition-colors">
              <Settings size={13} /> Administration
            </a>
          )}
          <LangSwitcher />
          {patron ? (
            <div className="flex items-center gap-2">
              <Link to="/mon-compte" aria-label="Mon compte lecteur"
                className={clsx(
                  'flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium transition-colors',
                  pathname.startsWith('/mon-compte') ? 'bg-primary text-white' : 'text-gray-700 hover:bg-gray-100'
                )}>
                <User size={15} />
                <span className="hidden sm:inline">{patron.prenom}</span>
              </Link>
              <button onClick={logout} className="text-xs text-gray-400 hover:text-gray-700 px-2 py-1" aria-label="Se déconnecter">
                <LogOut size={16} className="sm:hidden" aria-hidden />
                <span className="hidden sm:inline">Déconnexion</span>
              </button>
            </div>
          ) : (
            <Link to="/mon-compte/login"
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium text-gray-700 hover:bg-gray-100 transition-colors">
              <User size={15} />
              Mon compte
            </Link>
          )}
          <button onClick={() => setMenuOpen(o => !o)}
            className="md:hidden p-2 rounded-lg hover:bg-gray-100"
            aria-label={menuOpen ? 'Fermer le menu' : 'Ouvrir le menu'}
            aria-expanded={menuOpen}>
            {menuOpen ? <X size={18} /> : <Menu size={18} />}
          </button>
        </div>
      </div>

      {avecRecherche && <RechercheEntete classe="max-w-6xl mx-auto px-4 pb-2" />}

      {menuOpen && (
        <nav className="md:hidden border-t border-gray-100 bg-white px-4 py-3 space-y-1" aria-label="Navigation mobile">
          {navItems.filter(item => !item.masque_mobile).map(item => (
            <MobileNavItem key={item.id} item={item} onNavigate={() => setMenuOpen(false)} />
          ))}
        </nav>
      )}
      {banniereUrl && <img src={banniereUrl} alt="" className="w-full max-h-40 object-cover" />}
    </header>
  )
}
