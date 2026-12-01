import { useParams, Navigate } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { useMemo } from 'react'
import axios from 'axios'
import PublicCarousel from './PublicCarousel'
import { useAuth } from '../contexts/AuthContext'
import CmsBlocsArea from '../components/cms/CmsBlocsArea'
import Breadcrumb, { BreadcrumbPage } from '../components/cms/Breadcrumb'
import PageToc from '../components/cms/PageToc'
import CmsRenderedHtml from '../components/cms/CmsRenderedHtml'
import CmsWidget from '../components/cms/CmsWidget'
import { sanitizeHtml } from '../lib/sanitizeHtml'
import { extractHeadings, Heading } from '../lib/cmsContent'
import { usePageMeta } from '../lib/usePageMeta'
import { useCmsLang } from '../hooks/useSiteConfig'
import { GlobeLock } from 'lucide-react'
import type { Bloc as CmsBloc } from '../components/cms/BlocEditor'

interface Page extends BreadcrumbPage {
  actif: boolean
  dans_nav: boolean
  meta_description?: string | null
  og_title?: string | null
  og_image?: string | null
}

function BlocRenderer({ b, html }: { b: CmsBloc; html: string }) {
  if (b.type === 'carousel' && b.panier_id) {
    return (
      <div className="py-2">
        <PublicCarousel panierId={b.panier_id} titre={b.titre} />
      </div>
    )
  }
  if (b.type === 'widget' && b.contenu) {
    return <CmsWidget url={b.contenu} titre={b.titre} />
  }
  return (
    <div className="rounded-2xl overflow-hidden border border-gray-100 bg-white shadow-sm">
      {b.image_url && <img src={b.image_url} alt={b.titre ?? ''} className="w-full max-h-64 object-cover" />}
      <div className="p-6">
        {b.titre && <h2 className="text-lg font-semibold text-gray-900 mb-2">{b.titre}</h2>}
        {b.contenu && <CmsRenderedHtml html={html} className="prose-cms" />}
      </div>
    </div>
  )
}

// Aplatit l'arbre de nav publique en une liste plate (utile pour reconstituer le breadcrumb)
function flattenNav(items: any[]): BreadcrumbPage[] {
  const out: BreadcrumbPage[] = []
  for (const it of items) {
    out.push({ id: it.id, slug: it.slug, titre: it.titre, type: it.type, parent_id: it.parent_id ?? null })
    if (it.children?.length) out.push(...flattenNav(it.children))
  }
  return out
}

export default function PublicPage() {
  const { slug } = useParams<{ slug: string }>()
  const auth = useAuth()
  const isAdmin = auth.hasModuleAdmin('site_public')
  const [lang] = useCmsLang()

  const { data: nav = [] } = useQuery({
    queryKey: ['public-nav'],
    queryFn: () => axios.get('/api/public/nav').then(r => r.data),
  })

  const { data: publicBlocs = [], isLoading: publicLoading } = useQuery<CmsBloc[]>({
    queryKey: ['public-blocs', slug, lang],
    queryFn: () => axios.get('/api/public/blocs', { params: { slug, lang } }).then(r => r.data),
    enabled: !!slug && !isAdmin,
  })

  const { data: adminBlocs = [], isLoading: adminBlocsLoading } = useQuery<CmsBloc[]>({
    queryKey: ['admin-blocs'],
    queryFn: () => axios.get('/api/admin/site-public/blocs').then(r => r.data),
    enabled: isAdmin,
  })

  const { data: adminPages = [], isLoading: adminPagesLoading } = useQuery<Page[]>({
    queryKey: ['admin-pages'],
    queryFn: () => axios.get('/api/admin/site-public/pages').then(r => r.data),
    enabled: isAdmin,
  })

  const isLoading = isAdmin ? (adminBlocsLoading || adminPagesLoading) : publicLoading

  const blocs: CmsBloc[] = isAdmin
    ? adminBlocs.filter(b => b.slug === slug).sort((a, b) => a.ordre - b.ordre)
    : publicBlocs

  const allPages: BreadcrumbPage[] = isAdmin ? adminPages : flattenNav(nav as any[])
  const page = allPages.find(p => p.slug === slug) as Page | undefined

  // Côté public, les métadonnées SEO ne sont pas dans nav → endpoint dédié
  // Expose aussi la langue de la page et la liste des traductions disponibles (LangSwitcher s'en sert)
  const { data: publicPageMeta } = useQuery<{
    titre?: string; meta_description?: string | null; og_title?: string | null; og_image?: string | null;
    lang?: string; translations?: { lang: string; slug: string; titre: string }[]; gabarit?: string;
  }>({
    queryKey: ['public-page-meta', slug],
    queryFn: () => axios.get('/api/public/page-meta', { params: { slug } }).then(r => r.data),
    enabled: !!slug && !isAdmin,
  })
  const seoTitle = isAdmin ? page?.titre : publicPageMeta?.titre
  const seoDescription = isAdmin ? page?.meta_description : publicPageMeta?.meta_description
  const seoOgTitle = isAdmin ? page?.og_title : publicPageMeta?.og_title
  const seoOgImage = isAdmin ? page?.og_image : publicPageMeta?.og_image
  usePageMeta({
    title: seoTitle,
    description: seoDescription,
    ogTitle: seoOgTitle,
    ogImage: seoOgImage,
    ogType: 'article',
  })

  // Préparation du contenu : on injecte des id sur les H2/H3 et on collecte les titres
  // pour le sommaire de page. La même Set est partagée entre tous les blocs pour garantir
  // l'unicité des id à travers la page entière.
  const { renderedBlocs, headings } = useMemo(() => {
    const seen = new Set<string>()
    const allHeadings: Heading[] = []
    const rendered = blocs.map(b => {
      const sanitized = sanitizeHtml(b.contenu || '')
      const { html, headings: hs } = extractHeadings(sanitized, seen)
      allHeadings.push(...hs)
      return { bloc: b, html }
    })
    return { renderedBlocs: rendered, headings: allHeadings }
  }, [blocs])

  const { data: gabarits = [] } = useQuery<{ code: string; largeur_max: number | null; avec_sommaire: number }[]>({
    queryKey: ['public-gabarits'],
    queryFn: () => axios.get('/api/public/gabarits').then(r => r.data),
    staleTime: 10 * 60 * 1000,
  })
  const codeGabarit = isAdmin ? (page as any)?.gabarit : publicPageMeta?.gabarit
  const gabarit = gabarits.find(g => g.code === (codeGabarit || 'standard'))

  if (!isLoading && !page && !isAdmin) return <Navigate to="/" replace />

  return (
    <div className="mx-auto px-4 py-10 space-y-6" style={{ maxWidth: gabarit?.largeur_max ? `${gabarit.largeur_max}px` : '48rem' }}>
      {page && (
        <div className="space-y-3">
          {isAdmin && !page.actif && (
            <div className="flex items-center gap-2 px-3 py-2 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-800">
              <GlobeLock size={14} /> Cette page est <strong>hors ligne</strong> et n'est pas visible des visiteurs.
            </div>
          )}
          {!isAdmin && publicPageMeta?.lang && publicPageMeta.lang !== lang && (
            <div className="px-3 py-2 rounded-lg bg-blue-50 border border-blue-200 text-xs text-blue-800">
              {(() => {
                const trad = publicPageMeta.translations?.find(t => t.lang === lang)
                if (trad) {
                  return (<>Une version dans la langue choisie est disponible. <a href={`/page/${trad.slug}`} className="underline font-medium">Voir cette page en {lang.toUpperCase()}</a>.</>)
                }
                return <>Cette page n'est pas encore traduite dans la langue choisie ({lang.toUpperCase()}). Version <strong>{(publicPageMeta.lang || 'fr').toUpperCase()}</strong> affichée.</>
              })()}
            </div>
          )}
          <Breadcrumb page={page} allPages={allPages} />
          <h1 className="text-3xl font-bold text-gray-900">{page.titre}</h1>
        </div>
      )}
      {gabarit?.avec_sommaire !== 0 && <PageToc headings={headings} />}
      {blocs.length === 0 && !isLoading && !isAdmin && (
        <p className="text-gray-400 italic text-sm">Cette page n'a pas encore de contenu.</p>
      )}
      {slug && (
        <CmsBlocsArea
          slug={slug}
          blocs={blocs}
          page={page ?? null}
          renderBloc={b => {
            const r = renderedBlocs.find(x => x.bloc.id === b.id)
            return <BlocRenderer key={b.id} b={b} html={r?.html ?? sanitizeHtml(b.contenu || '')} />
          }}
          publicQueryKey={['public-blocs', slug]}
        />
      )}
    </div>
  )
}
