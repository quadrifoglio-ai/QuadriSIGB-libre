/**
 * Liste publique des expositions virtuelles publiées.
 *
 * Affichage en grille avec couverture, titre, sous-titre, date de
 * publication. Chaque carte renvoie vers la page de détail du parcours.
 */
import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import { Link } from 'react-router-dom'
import { Sparkles, BookOpen, Rss } from 'lucide-react'

interface Expo {
  id: number
  titre: string
  slug: string
  sous_titre: string | null
  publie_at: string | null
  couverture_url?: string
  couverture_thumbnail?: string
}

export default function PublicExpositions() {
  const { data: expos = [], isLoading } = useQuery<Expo[]>({
    queryKey: ['public-expositions'],
    queryFn: () => axios.get('/api/public/expositions').then(r => r.data),
  })

  return (
    <div className="max-w-5xl mx-auto px-4 py-10 space-y-8">
      <header className="flex items-start gap-3">
        <Sparkles size={28} className="text-primary mt-1" />
        <div className="flex-1">
          <h1 className="text-2xl font-bold text-gray-900">Expositions virtuelles</h1>
          <p className="text-gray-500 text-sm mt-1">
            Parcours thématiques composés à partir des fonds de la bibliothèque.
          </p>
        </div>
        <a href="/api/public/rss/expositions" target="_blank" rel="noreferrer"
          className="flex items-center gap-1.5 text-xs text-gray-400 hover:text-primary mt-2 shrink-0"
          title="S'abonner au flux RSS des expositions">
          <Rss size={14} /> Flux RSS
        </a>
      </header>

      {isLoading && <p className="text-sm text-gray-400 italic">Chargement…</p>}

      {!isLoading && expos.length === 0 && (
        <p className="text-sm text-gray-400 italic">
          Aucune exposition n'est actuellement publiée. Revenez bientôt !
        </p>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        {expos.map(e => (
          <Link
            key={e.id}
            to={`/expositions/${e.slug}`}
            className="group rounded-2xl overflow-hidden border border-gray-100 bg-white hover:shadow-lg transition-shadow flex flex-col"
          >
            <div className="aspect-[4/3] bg-gray-100 overflow-hidden">
              {e.couverture_thumbnail ? (
                <img
                  src={e.couverture_thumbnail}
                  alt={e.titre}
                  className="w-full h-full object-cover group-hover:scale-105 transition-transform"
                />
              ) : (
                <div className="w-full h-full flex items-center justify-center bg-gradient-to-br from-primary/5 to-primary/20">
                  <BookOpen size={48} className="text-primary/30" />
                </div>
              )}
            </div>
            <div className="p-5 flex-1 flex flex-col">
              <h2 className="text-lg font-semibold text-gray-900 group-hover:text-primary transition-colors">
                {e.titre}
              </h2>
              {e.sous_titre && (
                <p className="text-sm text-gray-500 mt-1 line-clamp-2">{e.sous_titre}</p>
              )}
              {e.publie_at && (
                <p className="text-[11px] text-gray-300 mt-auto pt-3">
                  Publiée le {new Date(e.publie_at).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' })}
                </p>
              )}
            </div>
          </Link>
        ))}
      </div>
    </div>
  )
}
