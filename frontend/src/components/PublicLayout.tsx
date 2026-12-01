import { useLocation, useSearchParams } from 'react-router-dom'
import { useEffect } from 'react'
import { useSiteConfig } from '../hooks/useSiteConfig'
import PublicHeader from './public/PublicHeader'
import PublicFooter from './public/PublicFooter'
import ThemeInjector from './public/ThemeInjector'
import AffichageAdapte from './public/AffichageAdapte'
import BarreModules from './public/BarreModules'

// Titre de chaque page du portail, devant le nom de la bibliothèque : le lecteur d'écran l'annonce
// à l'arrivée et l'onglet du navigateur le montre. Une page à contenu propre (notice, événement,
// page éditoriale, fiche de bibliothèque) pose elle-même un titre plus précis.
const TITRES_PAGES: Record<string, string> = {
  '/': 'Accueil', '/catalogue': 'Catalogue', '/catalogue/recherche-avancee': 'Recherche avancée',
  '/agenda': 'Agenda', '/carte': 'Carte des bibliothèques', '/bibliotheque': 'Les bibliothèques',
  '/accessibilite': 'Accessibilité', '/mentions-legales': 'Mentions légales', '/contact': 'Contact',
  '/mon-compte': 'Mon compte', '/mon-compte/login': 'Connexion à mon compte',
  '/mon-compte/mdp-oublie': 'Mot de passe oublié', '/mon-compte/reset-mdp': 'Nouveau mot de passe',
  '/expositions': 'Expositions', '/actualites': 'Actualités', '/application': 'Application mobile',
  '/recherche-visuelle': 'Recherche visuelle', '/veille': 'Veille', '/veille/abonnement': 'Abonnement à la veille',
  '/veille/tarifs': 'Tarifs de la veille', '/veille/mon-abonnement': 'Mon abonnement à la veille',
}

export default function PublicLayout({ children }: { children: React.ReactNode }) {
  const { pathname } = useLocation()
  const { nomBib, matomoUrl, matomoSiteId, googleTranslateActif, googleTranslateLanguages } = useSiteConfig()

  useEffect(() => { window.scrollTo(0, 0) }, [pathname])

  const [parametres] = useSearchParams()
  const recherche = parametres.get('q')
  useEffect(() => {
    const section = TITRES_PAGES[pathname.replace(/\/$/, '') || '/']
    if (!section) return
    const precise = pathname === '/catalogue' && recherche ? `Résultats pour « ${recherche} »` : section
    document.title = nomBib ? `${precise} — ${nomBib}` : precise
  }, [pathname, recherche, nomBib])

  // Widget Google Translate (chargé une fois si activé). Réservé non-commercial.
  useEffect(() => {
    if (!googleTranslateActif || (window as any).googleTranslateInited) return
    ;(window as any).googleTranslateInited = true
    ;(window as any).googleTranslateElementInit = () => {
      // eslint-disable-next-line @typescript-eslint/no-explicit-any
      const G = (window as any).google
      if (!G?.translate) return
      new G.translate.TranslateElement({
        pageLanguage: 'fr',
        includedLanguages: googleTranslateLanguages || undefined,
        layout: G.translate.TranslateElement.InlineLayout.SIMPLE,
        autoDisplay: false,
      }, 'google_translate_element')
    }
    const s = document.createElement('script')
    s.src = '//translate.google.com/translate_a/element.js?cb=googleTranslateElementInit'
    s.async = true
    document.body.appendChild(s)
  }, [googleTranslateActif, googleTranslateLanguages])

  useEffect(() => {
    if (!matomoUrl || !matomoSiteId || (window as any)._paq) return
    const baseUrl = matomoUrl.replace(/\/$/, '')
    const _paq = (window as any)._paq = (window as any)._paq || []
    _paq.push(['setTrackerUrl', baseUrl + '/matomo.php'])
    _paq.push(['setSiteId', matomoSiteId])
    _paq.push(['trackPageView'])
    _paq.push(['enableLinkTracking'])
    const g = document.createElement('script')
    g.async = true
    g.src = baseUrl + '/matomo.js'
    document.head.appendChild(g)
  }, [matomoUrl, matomoSiteId])

  const schemaOrg = JSON.stringify({
    "@context": "https://schema.org",
    "@type": "WebSite",
    "name": nomBib,
    "url": window.location.origin,
    "potentialAction": {
      "@type": "SearchAction",
      "target": `${window.location.origin}/catalogue?q={search_term_string}`,
      "query-input": "required name=search_term_string"
    }
  })

  return (
    <div className="min-h-screen flex flex-col bg-white">
      <ThemeInjector />
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: schemaOrg }} />
      <a href="#main-content"
        className="sr-only focus:not-sr-only focus:absolute focus:top-2 focus:left-2 focus:z-50 focus:bg-primary focus:text-white focus:px-4 focus:py-2 focus:rounded">
        Aller au contenu principal
      </a>

      <AffichageAdapte />
      <PublicHeader />

      <main id="main-content" className="flex-1">
        {children}
      </main>

      {googleTranslateActif && (
        <div className="border-t border-gray-100 bg-gray-50 py-3 px-4 flex items-center justify-center gap-3 text-xs text-gray-500">
          <span>Traduction automatique :</span>
          <div id="google_translate_element" />
        </div>
      )}

      <PublicFooter />
      <BarreModules />
    </div>
  )
}
