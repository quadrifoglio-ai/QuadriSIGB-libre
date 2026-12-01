import { useState, useEffect, useRef } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import { Search, ChevronRight, Calendar, MapPin, ExternalLink, Rss } from 'lucide-react'
import PublicCarousel from './PublicCarousel'
import NouveautesCarousel from './NouveautesCarousel'
import CarteReseau from '../components/public/CarteReseau'
import { AccueilAlertes, ExportWidget, SectionArticles, SectionCoupsDeCoeur, SectionPourMoi } from '../components/public/AccueilAlertes'
import { useAuth } from '../contexts/AuthContext'
import { useCmsLang, useSiteConfig } from '../hooks/useSiteConfig'
import CmsBlocsArea from '../components/cms/CmsBlocsArea'
import { sanitizeHtml } from '../lib/sanitizeHtml'
import CmsRenderedHtml from '../components/cms/CmsRenderedHtml'
import CmsWidget from '../components/cms/CmsWidget'
import type { Bloc as CmsBloc } from '../components/cms/BlocEditor'

interface PageMeta { id: number; slug: string; titre: string; type: 'builtin'|'custom'; actif: boolean; dans_nav: boolean }

interface Suggestion { id: number; titre: string; auteur: string; type_doc: string }
interface Event { uid: number; slug: string; titre: string; date_affichage: string; lieu: string; image: string | null; url: string }

/** Un événement du portail reste dans la page ; celui d'un agenda externe s'ouvre à part. */
function LienEvenement({ url, children }: { url: string; children: React.ReactNode }) {
  return url?.startsWith('/')
    ? <Link to={url} className="block group">{children}</Link>
    : <a href={url} target="_blank" rel="noopener noreferrer" className="block group">{children}<span className="sr-only"> (nouvel onglet)</span></a>
}

export default function PublicHome() {
  const navigate = useNavigate()
  const [q, setQ] = useState('')
  const [suggestions, setSuggestions] = useState<Suggestion[]>([])
  const [showSuggestions, setShowSuggestions] = useState(false)
  const suggestRef = useRef<HTMLDivElement>(null)
  const debounceRef = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)

  useEffect(() => {
    if (debounceRef.current) clearTimeout(debounceRef.current)
    if (q.length < 2) { setSuggestions([]); return }
    debounceRef.current = setTimeout(async () => {
      try {
        const r = await axios.get('/api/public/suggest', { params: { q, limit: 5 } })
        setSuggestions(r.data)
        setShowSuggestions(true)
      } catch { setSuggestions([]) }
    }, 200)
    return () => { if (debounceRef.current) clearTimeout(debounceRef.current) }
  }, [q])

  useEffect(() => {
    function onClick(e: MouseEvent) {
      if (suggestRef.current && !suggestRef.current.contains(e.target as Node)) setShowSuggestions(false)
    }
    document.addEventListener('mousedown', onClick)
    return () => document.removeEventListener('mousedown', onClick)
  }, [])

  const { data: params = {} } = useQuery({
    queryKey: ['public-params'],
    queryFn: () => axios.get('/api/public/params').then(r => r.data),
  })
  const { accueilDisposition, articlesActifs } = useSiteConfig()
  const auth = useAuth()
  const isAdmin = auth.hasModuleAdmin('site_public')
  const [lang] = useCmsLang()
  const { data: publicBlocs = [] } = useQuery<CmsBloc[]>({
    queryKey: ['public-blocs-accueil', lang],
    queryFn: () => axios.get('/api/public/blocs', { params: { slug: 'accueil', lang } }).then(r => r.data),
    enabled: !isAdmin,
  })
  const { data: adminBlocs = [] } = useQuery<CmsBloc[]>({
    queryKey: ['admin-blocs'],
    queryFn: () => axios.get('/api/admin/site-public/blocs').then(r => r.data),
    enabled: isAdmin,
  })
  const { data: adminPages = [] } = useQuery<PageMeta[]>({
    queryKey: ['admin-pages'],
    queryFn: () => axios.get('/api/admin/site-public/pages').then(r => r.data),
    enabled: isAdmin,
  })
  const blocs: CmsBloc[] = isAdmin
    ? adminBlocs.filter(b => b.slug === 'accueil').sort((a, b) => a.ordre - b.ordre)
    : publicBlocs
  const accueilPage = isAdmin ? adminPages.find(p => p.slug === 'accueil') : undefined
  const { data: agendaData } = useQuery({
    queryKey: ['public-agenda-home'],
    queryFn: () => axios.get('/api/public/agenda', { params: { page: 1, size: 5 } }).then(r => r.data),
    staleTime: 5 * 60 * 1000,
  })

  const events: Event[] = agendaData?.events ?? []

  const { data: actuExternes = [] } = useQuery<any[]>({
    queryKey: ['public-actu-externes'],
    queryFn: () => axios.get('/api/public/actualites-externes', { params: { limit: 4 } }).then(r => r.data),
    staleTime: 10 * 60 * 1000,
  })

  function handleSearch(e: React.FormEvent) {
    e.preventDefault()
    setShowSuggestions(false)
    if (q.trim()) navigate(`/catalogue?q=${encodeURIComponent(q.trim())}`)
    else navigate('/catalogue')
  }

  return (
    <div className="max-w-6xl mx-auto px-4 py-12">
      <AccueilAlertes />

      {/* Hero : pleine largeur */}
      <div className="text-center space-y-4 mb-12">
        <h1 className="text-4xl font-bold text-gray-900 leading-tight">
          {params.nom_bibliotheque ?? 'Bienvenue'}
        </h1>
        {params.site_description && (
          <p className="text-lg text-gray-500">{params.site_description}</p>
        )}

        {/* Barre de recherche avec autocomplétion */}
        <form onSubmit={handleSearch} className="mt-6 flex gap-2 max-w-xl mx-auto" role="search">
          <div className="flex-1 relative" ref={suggestRef}>
            <Search size={16} className="absolute left-4 top-1/2 -translate-y-1/2 text-gray-400" aria-hidden />
            <input
              value={q}
              onChange={e => setQ(e.target.value)}
              onFocus={() => suggestions.length > 0 && setShowSuggestions(true)}
              placeholder="Rechercher un livre, un auteur, un sujet…"
              className="w-full pl-11 pr-4 py-3.5 rounded-2xl border border-gray-200 text-sm shadow-sm focus:outline-none focus:ring-2 focus:ring-primary/30 focus:border-primary"
              aria-label="Rechercher dans le catalogue"
              autoComplete="off"
              /* Pas de focus automatique : au clavier, le parcours part du lien d'évitement et de la navigation. */
            />
            {showSuggestions && suggestions.length > 0 && (
              <div role="listbox" aria-label="Suggestions" className="absolute top-full left-0 right-0 mt-1 bg-white border border-gray-200 rounded-xl shadow-lg z-50 overflow-hidden">
                {suggestions.map(s => (
                  <button key={s.id} type="button" role="option"
                    onClick={() => { setShowSuggestions(false); navigate(`/catalogue/${s.id}`) }}
                    className="w-full text-left px-4 py-2.5 hover:bg-gray-50 flex items-center gap-3 border-b border-gray-50 last:border-0">
                    <Search size={13} className="text-gray-500 shrink-0" />
                    <div className="min-w-0">
                      <div className="text-sm text-gray-900 truncate">{s.titre || 'Sans titre'}</div>
                      {s.auteur && <div className="text-xs text-gray-400 truncate">{s.auteur}</div>}
                    </div>
                  </button>
                ))}
                <button type="button"
                  onClick={() => { setShowSuggestions(false); handleSearch(new Event('submit') as any) }}
                  className="w-full text-center px-4 py-2 text-xs text-primary font-medium hover:bg-primary/5">
                  Voir tous les résultats →
                </button>
              </div>
            )}
          </div>
          <button type="submit"
            className="px-6 py-3.5 bg-primary text-white rounded-2xl text-sm font-semibold hover:bg-primary/90 shadow-sm shrink-0">
            Chercher
          </button>
        </form>

        <Link to="/catalogue" className="inline-block text-sm text-gray-400 hover:text-primary mt-1">
          Parcourir tout le catalogue →
        </Link>
      </div>

      {/* Layout 2 colonnes */}
      <div className="flex gap-8">

        {/* Colonne principale */}
        <div className="flex-1 min-w-0 space-y-10">
          <SectionPourMoi />
          {accueilDisposition.map(section => {
            if (section === 'blocs') return <div key={section}>
          {/* Blocs CMS accueil */}
          <CmsBlocsArea
            slug="accueil"
            blocs={blocs}
            page={accueilPage ?? null}
            publicQueryKey={['public-blocs-accueil']}
            renderBloc={b => b.type === 'carousel' && b.panier_id ? (
              <PublicCarousel key={b.id} panierId={b.panier_id} titre={b.titre} />
            ) : b.type === 'widget' && b.contenu ? (
              <CmsWidget key={b.id} url={b.contenu} titre={b.titre} />
            ) : (
              <div key={b.id} className="bg-primary/5 rounded-2xl overflow-hidden border border-primary/10">
                {b.image_url && <img src={b.image_url} alt={b.titre ?? ''} className="w-full max-h-64 object-cover" />}
                <div className="p-6">
                  {b.titre && <h2 className="text-base font-semibold text-gray-900 mb-2">{b.titre}</h2>}
                  {b.contenu && (
                    <CmsRenderedHtml html={sanitizeHtml(b.contenu || '')} className="prose-cms" />
                  )}
                </div>
              </div>
            )}
          />
            </div>
            if (section === 'articles') return articlesActifs ? <SectionArticles key={section} /> : null
            if (section === 'coups-de-coeur') return <SectionCoupsDeCoeur key={section} />
            if (section === 'nouveautes') return (
              <div key={section} className="space-y-2">
                <NouveautesCarousel />
                <ExportWidget nom="nouveautes" libelle="Récupérer les nouveautés" />
              </div>
            )
            if (section === 'carte') return <CarteReseau key={section} titre="Nous trouver" hauteur={280} />
            return null
          })}
        </div>

        {/* Sidebar droite */}
        <aside className="hidden lg:block w-72 shrink-0 space-y-6">

          {/* Prochains événements */}
          {events.length > 0 && (
            <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-5">
              <h3 className="text-sm font-semibold text-gray-900 flex items-center gap-2 mb-4">
                <Calendar size={15} className="text-primary" /> Prochains événements
              </h3>
              <div className="space-y-3">
                {events.map(ev => (
                  <LienEvenement key={ev.uid} url={ev.url}>
                    {ev.image && (
                      <img src={ev.image} alt=""
                        className="w-full h-24 object-cover rounded-lg mb-2" loading="lazy" />
                    )}
                    <p className="text-sm font-medium text-gray-900 leading-snug group-hover:text-primary line-clamp-2">
                      {ev.titre}
                    </p>
                    <p className="text-xs text-primary mt-0.5">{ev.date_affichage}</p>
                    {ev.lieu && (
                      <p className="text-xs text-gray-400 flex items-center gap-1 mt-0.5">
                        <MapPin size={10} /> {ev.lieu}
                      </p>
                    )}
                  </LienEvenement>
                ))}
              </div>
              <Link to="/agenda"
                className="flex items-center justify-center gap-1 mt-4 pt-3 border-t border-gray-100 text-xs text-primary font-medium hover:text-primary/80">
                Tout l'agenda <ChevronRight size={11} />
              </Link>
            </div>
          )}

          {/* Actualités (flux RSS externes) */}
          {actuExternes.length > 0 && (
            <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-5">
              <h3 className="text-sm font-semibold text-gray-900 flex items-center gap-2 mb-4">
                <Rss size={15} className="text-primary" /> Actualités
              </h3>
              <div className="space-y-3">
                {actuExternes.map((a, i) => (
                  <a key={i} href={a.link} target="_blank" rel="noopener noreferrer" className="block group">
                    <p className="text-sm font-medium text-gray-900 leading-snug group-hover:text-primary line-clamp-2">{a.title}</p>
                    {a.source && <p className="text-xs text-gray-400 mt-0.5">{a.source}</p>}
                  </a>
                ))}
              </div>
            </div>
          )}

          {/* Accès rapides */}
          <div className="bg-white rounded-2xl border border-gray-100 shadow-sm p-5">
            <h3 className="text-sm font-semibold text-gray-900 mb-3">Accès rapides</h3>
            <div className="space-y-1.5">
              <Link to="/catalogue" className="flex items-center gap-2 text-sm text-gray-600 hover:text-primary py-1">
                <Search size={13} className="text-gray-400" /> Catalogue
              </Link>
              <Link to="/mon-compte" className="flex items-center gap-2 text-sm text-gray-600 hover:text-primary py-1">
                <ExternalLink size={13} className="text-gray-400" /> Mon compte
              </Link>
              <Link to="/bibliotheque" className="flex items-center gap-2 text-sm text-gray-600 hover:text-primary py-1">
                <MapPin size={13} className="text-gray-400" /> Horaires & accès
              </Link>
              <Link to="/contact" className="flex items-center gap-2 text-sm text-gray-600 hover:text-primary py-1">
                <Calendar size={13} className="text-gray-400" /> Contact
              </Link>
            </div>
          </div>
        </aside>
      </div>
    </div>
  )
}
