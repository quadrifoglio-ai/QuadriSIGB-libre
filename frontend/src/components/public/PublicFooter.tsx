import { Link } from 'react-router-dom'
import { Settings, Rss, Smartphone } from 'lucide-react'
import { useSiteConfig } from '../../hooks/useSiteConfig'
import { sanitizeHtml } from '../../lib/sanitizeHtml'
import { pageUrl } from './PublicNav'
import SocialLinks from './SocialLinks'

export default function PublicFooter() {
  const { nomBib, siteDescription, nav, footerHtml, social } = useSiteConfig()
  const isStaff = typeof window !== 'undefined' && !!localStorage.getItem('sigb_token')
  const navItems = nav.filter(p => p.slug !== 'accueil' && p.slug !== 'mon-compte')

  return (
    <footer className="border-t-2 border-accent bg-gray-50 py-10 px-4">
      <div className="max-w-5xl mx-auto grid grid-cols-2 md:grid-cols-4 gap-8 text-sm">
        <div>
          <h4 className="font-semibold text-gray-700 mb-3">Accès rapide</h4>
          <ul className="space-y-1.5 text-gray-500">
            <li><Link to="/catalogue" className="hover:text-primary">Catalogue</Link></li>
            <li><Link to="/agenda" className="hover:text-primary">Agenda</Link></li>
            <li><Link to="/mon-compte" className="hover:text-primary">Mon compte</Link></li>
            <li><Link to="/contact" className="hover:text-primary">Contact</Link></li>
            <li><Link to="/application" className="hover:text-primary inline-flex items-center gap-1.5"><Smartphone size={12} /> Application mobile</Link></li>
            <li>
              <a href="/api/public/rss" className="hover:text-primary inline-flex items-center gap-1.5" title="Fil RSS des nouveautés">
                <Rss size={12} /> Nouveautés (RSS)
              </a>
            </li>
          </ul>
        </div>
        <div>
          <h4 className="font-semibold text-gray-700 mb-3">La bibliothèque</h4>
          <ul className="space-y-1.5 text-gray-500">
            <li><Link to="/bibliotheque" className="hover:text-primary">Horaires & accès</Link></li>
            {navItems.filter(n => n.slug !== 'catalogue' && n.slug !== 'agenda' && n.slug !== 'bibliotheque').map(n => (
              <li key={n.id}><Link to={pageUrl(n)} className="hover:text-primary">{n.titre}</Link></li>
            ))}
          </ul>
        </div>
        <div>
          <h4 className="font-semibold text-gray-700 mb-3">{nomBib}</h4>
          <p className="text-gray-500 leading-relaxed">{siteDescription}</p>
          <SocialLinks social={social} className="mt-4 -ml-1" />
        </div>
        <div>
          <h4 className="font-semibold text-gray-700 mb-3">À propos</h4>
          <p className="text-gray-500">
            Propulsé par{" "}
            <a href="https://quadrifoglio.ai" target="_blank" rel="noopener noreferrer" className="font-semibold text-gray-600 hover:text-primary">
              QuadriSIGB
            </a>
          </p>
          {isStaff && (
            <p className="mt-3">
              <a href="/admin" className="inline-flex items-center gap-1 text-gray-400 hover:text-primary text-xs">
                <Settings size={11} /> Administration
              </a>
            </p>
          )}
        </div>
      </div>
      {footerHtml && (
        <div className="max-w-5xl mx-auto mt-8 pt-6 border-t border-gray-200 text-sm text-gray-600"
          dangerouslySetInnerHTML={{ __html: sanitizeHtml(footerHtml) }} />
      )}
      <div className="max-w-5xl mx-auto mt-8 pt-4 border-t border-gray-200 text-center text-xs text-gray-500 space-y-1">
        <p>© {new Date().getFullYear()} {nomBib}</p>
        <p>
          <Link to="/mentions-legales" className="hover:text-primary">Mentions légales</Link>
          {' · '}
          <Link to="/accessibilite" className="hover:text-primary">Accessibilité : partiellement conforme</Link>
        </p>
      </div>
    </footer>
  )
}
