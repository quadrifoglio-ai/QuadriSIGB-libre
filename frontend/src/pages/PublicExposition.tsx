/**
 * Page publique de détail d'une exposition virtuelle.
 *
 * Affiche couverture + introduction puis le parcours linéaire des étapes,
 * avec rendu HTML enrichi des contenus, galerie d'images de notices liées,
 * et embeds vidéo pour les étapes de type vidéo externe.
 */
import { useState } from 'react'
import { sanitizeHtml } from '../lib/sanitizeHtml'
import { useQuery } from '@tanstack/react-query'
import { useParams, Link } from 'react-router-dom'
import axios from 'axios'
import { ArrowLeft, BookOpen, ExternalLink, ChevronLeft, ChevronRight } from 'lucide-react'

interface NoticeLink {
  notice_id: number
  titre: string | null
  auteur: string | null
  type_doc: string
  commentaire: string | null
  thumbnail?: string
  image_url?: string
}

interface Etape {
  id: number
  position: number
  titre: string | null
  contenu: string | null
  etape_type: 'texte' | 'galerie' | 'document' | 'video_externe'
  lien_externe: string | null
  notices: NoticeLink[]
}

interface Expo {
  id: number
  titre: string
  slug: string
  sous_titre: string | null
  description: string | null
  publie_at: string | null
  etapes: Etape[]
  couverture_url?: string
}

function videoEmbed(url: string): string | null {
  // YouTube
  const yt = url.match(/(?:youtu\.be\/|youtube\.com\/(?:watch\?v=|embed\/))([\w-]{11})/)
  if (yt) return `https://www.youtube.com/embed/${yt[1]}`
  // Vimeo
  const vm = url.match(/vimeo\.com\/(\d+)/)
  if (vm) return `https://player.vimeo.com/video/${vm[1]}`
  return null
}

export default function PublicExposition() {
  const { slug } = useParams<{ slug: string }>()
  const [current, setCurrent] = useState(0)

  const { data: expo, isError } = useQuery<Expo>({
    queryKey: ['public-exposition', slug],
    queryFn: () => axios.get(`/api/public/expositions/${slug}`).then(r => r.data),
    enabled: !!slug,
  })

  if (isError) {
    return (
      <div className="max-w-3xl mx-auto px-4 py-20 text-center">
        <p className="text-gray-500 text-sm mb-4">Cette exposition n'existe pas ou n'est plus accessible.</p>
        <Link to="/expositions" className="text-primary hover:text-primary/80 text-sm">
          ← Toutes les expositions
        </Link>
      </div>
    )
  }
  if (!expo) return <div className="max-w-3xl mx-auto px-4 py-10 text-gray-400">Chargement…</div>

  const etape = expo.etapes[current]
  const hasEtapes = expo.etapes.length > 0

  return (
    <article className="max-w-4xl mx-auto px-4 py-10 space-y-8">
      {/* Retour */}
      <Link to="/expositions" className="text-sm text-gray-400 hover:text-gray-700 inline-flex items-center gap-1">
        <ArrowLeft size={14} /> Toutes les expositions
      </Link>

      {/* Bannière */}
      <header className="rounded-2xl overflow-hidden bg-gray-100">
        {expo.couverture_url && (
          <img src={expo.couverture_url} alt={expo.titre} className="w-full max-h-96 object-cover" />
        )}
        <div className="p-8">
          <h1 className="text-3xl font-bold text-gray-900">{expo.titre}</h1>
          {expo.sous_titre && (
            <p className="text-lg text-gray-600 mt-2">{expo.sous_titre}</p>
          )}
        </div>
      </header>

      {/* Introduction */}
      {expo.description && (
        <section
          className="prose prose-sm max-w-none text-gray-700"
          dangerouslySetInnerHTML={{ __html: sanitizeHtml(expo.description) }}
        />
      )}

      {/* Sommaire (si plusieurs étapes) */}
      {expo.etapes.length > 1 && (
        <nav className="border-y border-gray-100 py-3">
          <p className="text-xs font-semibold text-gray-400 uppercase tracking-wide mb-2">Parcours</p>
          <ol className="flex flex-wrap gap-2">
            {expo.etapes.map((e, idx) => (
              <li key={e.id}>
                <button
                  onClick={() => setCurrent(idx)}
                  className={`text-sm px-3 py-1 rounded-full border transition-colors ${
                    idx === current
                      ? 'bg-primary text-white border-primary'
                      : 'bg-white text-gray-600 border-gray-200 hover:border-primary/50'
                  }`}
                >
                  {idx + 1}. {e.titre ?? `Étape ${idx + 1}`}
                </button>
              </li>
            ))}
          </ol>
        </nav>
      )}

      {/* Étape courante */}
      {hasEtapes && etape && (
        <section className="space-y-6">
          {etape.titre && (
            <h2 className="text-2xl font-semibold text-gray-900">{etape.titre}</h2>
          )}

          {etape.contenu && (
            <div
              className="prose prose-sm max-w-none text-gray-700"
              dangerouslySetInnerHTML={{ __html: sanitizeHtml(etape.contenu) }}
            />
          )}

          {/* Vidéo externe */}
          {etape.etape_type === 'video_externe' && etape.lien_externe && (() => {
            const embed = videoEmbed(etape.lien_externe)
            return embed ? (
              <div className="aspect-video rounded-xl overflow-hidden bg-black">
                <iframe
                  src={embed}
                  className="w-full h-full"
                  allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
                  allowFullScreen
                  title={etape.titre ?? 'Vidéo'}
                />
              </div>
            ) : (
              <a href={etape.lien_externe} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1.5 text-primary hover:text-primary/80">
                <ExternalLink size={14} /> {etape.lien_externe}
              </a>
            )
          })()}

          {/* Document externe */}
          {etape.etape_type === 'document' && etape.lien_externe && (
            <a
              href={etape.lien_externe}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 text-primary hover:text-primary/80 text-sm border border-primary/30 rounded-lg px-3 py-2"
            >
              <ExternalLink size={14} /> Consulter le document
            </a>
          )}

          {/* Galerie de notices */}
          {etape.notices.length > 0 && (
            <div>
              <p className="text-xs font-semibold text-gray-400 uppercase tracking-wide mb-3">
                Documents associés ({etape.notices.length})
              </p>
              <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
                {etape.notices.map(n => (
                  <Link
                    key={n.notice_id}
                    to={`/catalogue/${n.notice_id}`}
                    className="group rounded-xl overflow-hidden border border-gray-100 bg-white hover:shadow-md transition-shadow"
                  >
                    <div className="aspect-[4/3] bg-gray-50 overflow-hidden">
                      {n.thumbnail ? (
                        <img src={n.thumbnail} alt={n.titre ?? ''} className="w-full h-full object-cover group-hover:scale-105 transition-transform" />
                      ) : (
                        <div className="w-full h-full flex items-center justify-center">
                          <BookOpen size={28} className="text-gray-200" />
                        </div>
                      )}
                    </div>
                    <div className="p-3">
                      <p className="text-sm text-gray-800 line-clamp-2">{n.titre ?? `Notice #${n.notice_id}`}</p>
                      {n.auteur && <p className="text-xs text-gray-400 mt-1 line-clamp-1">{n.auteur}</p>}
                    </div>
                  </Link>
                ))}
              </div>
            </div>
          )}
        </section>
      )}

      {/* Navigation linéaire */}
      {expo.etapes.length > 1 && (
        <div className="flex items-center justify-between border-t border-gray-100 pt-6">
          <button
            onClick={() => setCurrent(i => Math.max(0, i - 1))}
            disabled={current === 0}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg border border-gray-200 text-sm text-gray-700 hover:bg-gray-50 disabled:opacity-30"
          >
            <ChevronLeft size={14} /> Étape précédente
          </button>
          <span className="text-sm text-gray-400">
            {current + 1} / {expo.etapes.length}
          </span>
          <button
            onClick={() => setCurrent(i => Math.min(expo.etapes.length - 1, i + 1))}
            disabled={current === expo.etapes.length - 1}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg border border-gray-200 text-sm text-gray-700 hover:bg-gray-50 disabled:opacity-30"
          >
            Étape suivante <ChevronRight size={14} />
          </button>
        </div>
      )}
    </article>
  )
}
