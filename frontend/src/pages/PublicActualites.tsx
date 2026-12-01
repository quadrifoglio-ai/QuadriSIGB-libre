import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import { ArrowLeft, ChevronLeft, ChevronRight, Newspaper } from 'lucide-react'
import { CarteArticle, ExportWidget, type ArticleResume } from '../components/public/AccueilAlertes'
import PartageContenu from '../components/public/PartageContenu'
import CmsRenderedHtml from '../components/cms/CmsRenderedHtml'
import { sanitizeHtml } from '../lib/sanitizeHtml'
import { usePageMeta } from '../lib/usePageMeta'

const TAILLE = 12

export default function PublicActualites() {
  const [page, setPage] = useState(1)
  const [categorie, setCategorie] = useState('')
  usePageMeta({ title: 'Actualités' })
  const { data: categories = [] } = useQuery<{ id: number; libelle: string }[]>({
    queryKey: ['public-articles-categories'],
    queryFn: () => axios.get('/api/public/articles/categories').then(r => r.data),
  })
  const { data, isLoading } = useQuery<{ articles: ArticleResume[]; total: number }>({
    queryKey: ['public-articles', page, categorie],
    queryFn: () => axios.get('/api/public/articles', { params: { page, limit: TAILLE, ...(categorie ? { categorie_id: categorie } : {}) } }).then(r => r.data),
  })
  const pages = Math.ceil((data?.total ?? 0) / TAILLE)
  return (
    <div className="max-w-5xl mx-auto px-4 py-10">
      <div className="flex items-center justify-between flex-wrap gap-3 mb-6">
        <h1 className="text-3xl font-bold text-gray-900 flex items-center gap-3"><Newspaper size={24} className="text-primary" aria-hidden /> Actualités</h1>
        {categories.length > 0 && (
          <label className="text-sm text-gray-700 flex items-center gap-2">
            Catégorie
            <select value={categorie} onChange={e => { setCategorie(e.target.value); setPage(1) }} className="border border-gray-300 rounded-lg px-2 py-1.5 text-sm">
              <option value="">Toutes</option>
              {categories.map(c => <option key={c.id} value={c.id}>{c.libelle}</option>)}
            </select>
          </label>
        )}
      </div>
      {!isLoading && data?.articles.length === 0 && <p className="text-sm text-gray-600 py-12 text-center">Aucun article pour le moment.</p>}
      <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-5">
        {data?.articles.map(a => <CarteArticle key={a.id} article={a} />)}
      </div>
      {pages > 1 && (
        <nav className="flex items-center justify-center gap-3 mt-8" aria-label="Pages des actualités">
          <button disabled={page === 1} onClick={() => setPage(p => p - 1)} aria-label="Page précédente" className="p-2 rounded-xl border border-gray-200 disabled:opacity-30"><ChevronLeft size={16} aria-hidden /></button>
          <span className="text-sm text-gray-700">Page {page} / {pages}</span>
          <button disabled={page === pages} onClick={() => setPage(p => p + 1)} aria-label="Page suivante" className="p-2 rounded-xl border border-gray-200 disabled:opacity-30"><ChevronRight size={16} aria-hidden /></button>
        </nav>
      )}
      <div className="mt-8"><ExportWidget nom="articles" libelle="Récupérer la liste des articles" /></div>
    </div>
  )
}

export function PublicActualite() {
  const { slug } = useParams<{ slug: string }>()
  const { data: article, isError, isLoading } = useQuery<any>({
    queryKey: ['public-article', slug],
    queryFn: () => axios.get(`/api/public/articles/${slug}`).then(r => r.data),
    retry: false,
  })
  usePageMeta({ title: article?.titre, description: article?.chapo, ogImage: article?.image_une_url, ogType: 'article' })
  if (isLoading) return <div className="max-w-3xl mx-auto px-4 py-10 text-sm text-gray-600">Chargement…</div>
  if (isError || !article) {
    return (
      <div className="max-w-3xl mx-auto px-4 py-16 text-center">
        <p className="text-sm text-gray-700">Cet article n'est pas ou plus disponible.</p>
        <Link to="/actualites" className="text-sm text-primary underline mt-2 inline-block">Retour aux actualités</Link>
      </div>
    )
  }
  return (
    <article className="max-w-3xl mx-auto px-4 py-10">
      <Link to="/actualites" className="inline-flex items-center gap-1 text-sm text-gray-700 hover:text-primary mb-4"><ArrowLeft size={14} aria-hidden /> Actualités</Link>
      <h1 className="text-3xl font-bold text-gray-900">{article.titre}</h1>
      <p className="text-sm text-gray-600 mt-2">
        {[article.categorie, article.site_nom, article.date_publication && new Date(article.date_publication).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' })].filter(Boolean).join(' · ')}
      </p>
      {article.image_une_url && <img src={article.image_une_url} alt={article.image_une_alt ?? ''} className="w-full max-h-96 object-cover rounded-2xl mt-5" />}
      {article.chapo && <p className="text-lg text-gray-800 mt-5">{article.chapo}</p>}
      {article.contenu && <CmsRenderedHtml html={sanitizeHtml(article.contenu)} className="prose-cms mt-5" />}
      <div className="mt-6"><PartageContenu titre={article.titre} libelle="Partager cet article" /></div>
    </article>
  )
}
