import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import { AlertTriangle, Download, Heart, Newspaper, Sparkles } from 'lucide-react'
import { usePatronAuth } from '../../contexts/PublicAuthContext'

/** Alertes du lecteur connecté, dès l'accueil : fin d'adhésion, réservations, échéances. */
export function AccueilAlertes() {
  const { token } = usePatronAuth()
  const { data = [] } = useQuery<{ type: string; gravite: string; texte: string; lien: string }[]>({
    queryKey: ['accueil-alertes', token],
    queryFn: () => axios.get('/api/public/mon-compte/alertes-accueil', { headers: { Authorization: `Bearer ${token}` } }).then(r => r.data),
    enabled: !!token,
    retry: false,
  })
  if (data.length === 0) return null
  return (
    <section aria-label="Vos alertes" className="mb-8 space-y-2">
      {data.map(a => (
        <Link key={a.type} to={a.lien}
          className={`flex items-center gap-2 text-sm rounded-xl px-4 py-2.5 border ${a.gravite === 'haute' ? 'bg-red-50 border-red-200 text-red-900' : 'bg-amber-50 border-amber-200 text-amber-900'}`}>
          <AlertTriangle size={15} aria-hidden className="shrink-0" /> {a.texte}
        </Link>
      ))}
    </section>
  )
}

/** Contenus choisis d'après les centres d'intérêt du lecteur connecté. */
export function SectionPourMoi() {
  const { token } = usePatronAuth()
  const { data = [] } = useQuery<{ centre: string; articles: { slug: string; titre: string }[]; documents: { id: number; titre?: string }[] }[]>({
    queryKey: ['accueil-pour-moi', token],
    queryFn: () => axios.get('/api/public/mon-compte/pour-moi', { headers: { Authorization: `Bearer ${token}` } }).then(r => r.data),
    enabled: !!token,
    retry: false,
  })
  const remplis = data.filter(s => s.articles.length + s.documents.length > 0)
  if (remplis.length === 0) return null
  return (
    <section aria-labelledby="titre-pour-moi" className="bg-white rounded-2xl border border-gray-100 p-5">
      <h2 id="titre-pour-moi" className="flex items-center gap-2 text-base font-semibold text-gray-900 mb-3"><Sparkles size={16} className="text-primary" aria-hidden /> Pour vous</h2>
      <div className="grid sm:grid-cols-2 gap-4">
        {remplis.map(s => (
          <div key={s.centre}>
            <h3 className="text-sm font-semibold text-gray-700 mb-1">{s.centre}</h3>
            <ul className="space-y-1 text-sm">
              {s.articles.map(a => <li key={a.slug}><Link to={`/actualites/${a.slug}`} className="text-primary hover:underline">{a.titre}</Link></li>)}
              {s.documents.map(d => <li key={d.id}><Link to={`/catalogue/${d.id}`} className="text-gray-800 hover:text-primary hover:underline">{d.titre ?? 'Sans titre'}</Link></li>)}
            </ul>
          </div>
        ))}
      </div>
    </section>
  )
}

export interface ArticleResume {
  id: number; titre: string; slug: string; chapo?: string; image_une_url?: string; image_une_alt?: string
  date_publication?: string; categorie?: string; site_nom?: string
}

export function CarteArticle({ article }: { article: ArticleResume }) {
  return (
    <article className="bg-white rounded-2xl border border-gray-100 shadow-sm overflow-hidden flex flex-col">
      {article.image_une_url && <img src={article.image_une_url} alt={article.image_une_alt ?? ''} loading="lazy" className="w-full aspect-video object-cover" />}
      <div className="p-4 flex-1">
        <p className="text-xs text-gray-600 mb-1">
          {[article.categorie, article.site_nom, article.date_publication && new Date(article.date_publication).toLocaleDateString('fr-FR')].filter(Boolean).join(' · ')}
        </p>
        <h3 className="text-sm font-semibold text-gray-900 leading-snug">
          <Link to={`/actualites/${article.slug}`} className="hover:text-primary hover:underline">{article.titre}</Link>
        </h3>
        {article.chapo && <p className="text-xs text-gray-600 mt-1.5 line-clamp-3">{article.chapo}</p>}
      </div>
    </article>
  )
}

/** Derniers articles du portail, éventuellement ceux d'une bibliothèque. */
export function SectionArticles({ siteId, limite = 3 }: { siteId?: number; limite?: number }) {
  const { data } = useQuery<{ articles: ArticleResume[]; total: number }>({
    queryKey: ['public-articles', 'section', siteId, limite],
    queryFn: () => axios.get('/api/public/articles', { params: { limit: limite, ...(siteId ? { site_id: siteId } : {}) } }).then(r => r.data),
    staleTime: 5 * 60 * 1000,
  })
  if (!data?.articles.length) return null
  return (
    <section aria-labelledby="titre-section-articles">
      <div className="flex items-baseline justify-between mb-3">
        <h2 id="titre-section-articles" className="flex items-center gap-2 text-base font-semibold text-gray-900">
          <Newspaper size={16} className="text-primary" aria-hidden /> Actualités
        </h2>
        <Link to="/actualites" className="text-xs text-primary font-medium hover:underline">Toutes les actualités</Link>
      </div>
      <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
        {data.articles.map(a => <CarteArticle key={a.id} article={a} />)}
      </div>
    </section>
  )
}

export function SectionCoupsDeCoeur({ siteId }: { siteId?: number }) {
  const { data = [] } = useQuery<{ notice_id: number; titre?: string; texte?: string; auteur?: string }[]>({
    queryKey: ['public-coups-de-coeur', siteId],
    queryFn: () => axios.get('/api/public/coups-de-coeur', { params: { limit: 6, ...(siteId ? { site_id: siteId } : {}) } }).then(r => r.data),
    staleTime: 5 * 60 * 1000,
  })
  if (data.length === 0) return null
  return (
    <section aria-labelledby="titre-coups-de-coeur">
      <div className="flex items-baseline justify-between mb-3">
        <h2 id="titre-coups-de-coeur" className="flex items-center gap-2 text-base font-semibold text-gray-900">
          <Heart size={16} className="text-accent-fonce" aria-hidden /> Coups de cœur
        </h2>
        <Link to="/catalogue?coup_de_coeur=1" className="text-xs text-primary font-medium hover:underline">Tous les coups de cœur</Link>
      </div>
      <ul className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4">
        {data.map(c => (
          <li key={c.notice_id} className="bg-accent-pale rounded-2xl p-4">
            <Link to={`/catalogue/${c.notice_id}`} className="text-sm font-semibold text-gray-900 hover:underline">{c.titre ?? 'Sans titre'}</Link>
            {c.texte && <p className="text-xs text-gray-800 mt-1.5 line-clamp-4">{c.texte}</p>}
            {c.auteur && <p className="text-xs text-gray-700 mt-1">{c.auteur}</p>}
          </li>
        ))}
      </ul>
    </section>
  )
}

/** Récupération des données d'un widget natif en format bureautique. */
export function ExportWidget({ nom, libelle }: { nom: string; libelle: string }) {
  return (
    <p className="text-xs text-gray-600 flex flex-wrap items-center gap-2">
      <Download size={12} aria-hidden /> {libelle} :
      <a className="text-primary underline" href={`/api/public/widgets/${nom}/export?format=csv`}>CSV</a>
      <a className="text-primary underline" href={`/api/public/widgets/${nom}/export?format=xlsx`}>classeur</a>
    </p>
  )
}
