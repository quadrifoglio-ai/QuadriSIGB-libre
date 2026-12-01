import { useEffect, useState } from 'react'
import { sanitizeHtml } from '../lib/sanitizeHtml'
import { Link, useParams } from 'react-router-dom'
import { Calendar, MapPin, Folder, ChevronLeft, ExternalLink, AlertTriangle, Loader2 } from 'lucide-react'
import { api } from '../lib/api'

interface Source {
  url: string
  titre?: string
  date?: string
}

interface ArticleDetail {
  id: number
  titre: string
  resume?: string
  contenu?: string
  sources: Source[]
  date_publication: string
  region_code?: string
  dossier_id?: number
  dossier_nom?: string
  dossier_code?: string
  sous_thematique_nom?: string
  image_url?: string
  public_freemium: boolean
}

export default function PublicVeilleArticle() {
  const { id } = useParams<{ id: string }>()
  const [article, setArticle] = useState<ArticleDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    setLoading(true)
    api.get<ArticleDetail>(`/public/veille/actualites/${id}`)
      .then(r => { setArticle(r.data); setError(null) })
      .catch(e => setError(e?.response?.data?.detail || 'Article introuvable'))
      .finally(() => setLoading(false))
  }, [id])

  if (loading) return (
    <div className="min-h-screen bg-gray-50 p-8 flex items-center justify-center">
      <div className="text-sm text-gray-500"><Loader2 className="inline animate-spin mr-2" size={14} />Chargement…</div>
    </div>
  )
  if (error || !article) return (
    <div className="min-h-screen bg-gray-50 p-8 flex items-center justify-center">
      <div className="bg-white rounded-xl border border-gray-200 p-6 max-w-md">
        <div className="flex items-center gap-2 text-red-600 text-sm font-medium mb-2"><AlertTriangle size={14} /> Erreur</div>
        <p className="text-sm text-gray-600">{error || 'Article introuvable.'}</p>
        <Link to="/veille" className="mt-4 inline-block text-sm text-primary hover:underline"><ChevronLeft size={14} className="inline" /> Retour à la veille</Link>
      </div>
    </div>
  )

  return (
    <div className="min-h-screen bg-gray-50">
      <div className="max-w-3xl mx-auto px-4 py-8">
        <Link to="/veille" className="inline-flex items-center gap-1 text-sm text-gray-500 hover:text-primary mb-4">
          <ChevronLeft size={14} /> Retour à la veille
        </Link>
        <article className="bg-white rounded-xl border border-gray-200 p-6 md:p-8">
          <div className="flex flex-wrap items-center gap-3 text-xs text-gray-500 mb-3">
            <span className="inline-flex items-center gap-1">
              <Calendar size={12} />
              {new Date(article.date_publication).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' })}
            </span>
            {article.dossier_nom && (
              <Link to={`/veille?dossier=${article.dossier_id}`} className="inline-flex items-center gap-1 hover:text-primary">
                <Folder size={12} /> {article.dossier_nom}
              </Link>
            )}
            {article.sous_thematique_nom && (
              <span className="text-gray-400">/ {article.sous_thematique_nom}</span>
            )}
            {article.region_code && (
              <span className="inline-flex items-center gap-1"><MapPin size={12} /> {article.region_code}</span>
            )}
          </div>

          <h1 className="text-2xl md:text-3xl font-bold text-gray-900 leading-tight">{article.titre}</h1>

          {article.image_url && (
            <img src={article.image_url} alt="" className="w-full rounded-lg mt-5 mb-5" />
          )}

          {article.resume && <p className="text-base text-gray-700 mt-5 font-medium">{article.resume}</p>}

          {article.contenu && (
            <div
              className="prose prose-sm md:prose-base max-w-none mt-5 text-gray-700"
              dangerouslySetInnerHTML={{ __html: sanitizeHtml(article.contenu) }}
            />
          )}

          {article.sources && article.sources.length > 0 && (
            <div className="mt-8 pt-5 border-t border-gray-100">
              <h2 className="text-sm font-semibold text-gray-700 mb-2">Sources</h2>
              <ul className="space-y-1">
                {article.sources.map((s, i) => (
                  <li key={i} className="text-sm">
                    <a href={s.url} target="_blank" rel="noopener noreferrer" className="text-primary hover:underline inline-flex items-center gap-1 break-all">
                      {s.titre || s.url}
                      <ExternalLink size={12} className="shrink-0" />
                    </a>
                    {s.date && <span className="text-xs text-gray-400 ml-2"> : {s.date}</span>}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </article>
      </div>
    </div>
  )
}
