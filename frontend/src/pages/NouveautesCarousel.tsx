import useEmblaCarousel from 'embla-carousel-react'
import Autoplay from 'embla-carousel-autoplay'
import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import { Link } from 'react-router-dom'
import { BookOpen, ChevronLeft, ChevronRight, Sparkles } from 'lucide-react'
import { useCallback, useState, useRef } from 'react'
import { clsx } from 'clsx'

interface Notice { id: number; type_doc: string; titre: string | null; auteur: string | null; annee: string | null; isbn: string | null }

const FILTERS = [
  { value: '', label: 'Tous' },
  { value: 'monographie', label: 'Livres' },
  { value: 'dvd', label: 'DVD' },
  { value: 'periodique', label: 'Périodiques' },
  { value: 'numerique', label: 'Numérique' },
]

function CoverItem({ notice }: { notice: Notice }) {
  const [visible, setVisible] = useState(true)
  const [loaded, setLoaded] = useState(false)
  const [src, setSrc] = useState(`/api/cover/notice/${notice.id}`)
  const triedIsbn = useRef(false)

  const isbn = notice.isbn?.replace(/[-\s]/g, '').match(/\d{10,13}/)?.[0]

  return (
    <div className="flex-none w-28 sm:w-32">
      <Link to={`/catalogue/${notice.id}`} className="block hover:opacity-90 transition-opacity">
        <div className="aspect-[2/3] bg-gray-100 rounded-lg overflow-hidden">
          {/* Sans couverture, le document garde sa place : le carrousel ne se vide jamais. */}
          {!visible && (
            <div className="w-full h-full bg-primary/10 flex items-center justify-center"><BookOpen size={24} className="text-primary" aria-hidden /></div>
          )}
          {visible && !loaded && (
            <div className="w-full h-full bg-gray-100 animate-pulse rounded-lg" />
          )}
          <img
            src={src}
            alt={notice.titre ?? ''}
            className={`w-full h-full object-cover ${loaded && visible ? '' : 'hidden'}`}
            onLoad={e => {
              const img = e.target as HTMLImageElement
              if (img.naturalWidth <= 1) {
                // Pas de couverture locale : essayer par ISBN
                if (!triedIsbn.current && isbn) {
                  triedIsbn.current = true
                  setSrc(`/api/cover/${isbn}`)
                } else {
                  setVisible(false)
                }
              } else {
                setLoaded(true)
              }
            }}
            onError={() => {
              if (!triedIsbn.current && isbn) {
                triedIsbn.current = true
                setSrc(`/api/cover/${isbn}`)
              } else {
                setVisible(false)
              }
            }}
          />
        </div>
        <p className="mt-1.5 text-xs text-gray-800 font-medium leading-tight line-clamp-2">{notice.titre}</p>
        {notice.auteur && <p className="text-xs text-gray-400 truncate mt-0.5">{notice.auteur}</p>}
      </Link>
    </div>
  )
}

export default function NouveautesCarousel() {
  const [typeDoc, setTypeDoc] = useState('')

  const [emblaRef, emblaApi] = useEmblaCarousel(
    { loop: true, align: 'start', slidesToScroll: 1 },
    [Autoplay({ delay: 4000, stopOnInteraction: true })]
  )

  const scrollPrev = useCallback(() => emblaApi?.scrollPrev(), [emblaApi])
  const scrollNext = useCallback(() => emblaApi?.scrollNext(), [emblaApi])

  const { data: notices = [] } = useQuery<Notice[]>({
    queryKey: ['public-nouveautes', typeDoc],
    queryFn: () => axios.get('/api/public/nouveautes', {
      params: { limit: 30, mois: 3, avec_vignette: true, ...(typeDoc && { type_doc: typeDoc }) }
    }).then(r => r.data),
    staleTime: 10 * 60 * 1000,
  })

  if (!notices.length && !typeDoc) return null

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <h2 className="text-base font-semibold text-gray-900 flex items-center gap-2">
          <Sparkles size={16} className="text-primary" /> Nouveautés
        </h2>
        <div className="flex items-center gap-1">
          {FILTERS.map(f => (
            <button key={f.value} onClick={() => setTypeDoc(f.value)}
              className={clsx(
                'px-2.5 py-1 rounded-full text-xs font-medium transition-colors',
                typeDoc === f.value
                  ? 'bg-primary text-white'
                  : 'bg-gray-100 text-gray-500 hover:bg-gray-200'
              )}>
              {f.label}
            </button>
          ))}
        </div>
      </div>

      {notices.length === 0 ? (
        <p className="text-sm text-gray-400 py-4">Aucune nouveauté pour ce type de document.</p>
      ) : (
        <div className="relative group">
          <div className="overflow-hidden" ref={emblaRef}>
            <div className="flex gap-3">
              {notices.map(n => <CoverItem key={n.id} notice={n} />)}
            </div>
          </div>
          <button onClick={scrollPrev}
            aria-label="Précédent" className="absolute left-0 top-1/3 -translate-y-1/2 -translate-x-3 bg-white border border-gray-200 rounded-full p-1.5 shadow-sm opacity-0 group-hover:opacity-100 focus:opacity-100 transition-opacity hover:bg-gray-50">
            <ChevronLeft size={16} className="text-gray-600" />
          </button>
          <button onClick={scrollNext}
            aria-label="Suivant" className="absolute right-0 top-1/3 -translate-y-1/2 translate-x-3 bg-white border border-gray-200 rounded-full p-1.5 shadow-sm opacity-0 group-hover:opacity-100 focus:opacity-100 transition-opacity hover:bg-gray-50">
            <ChevronRight size={16} className="text-gray-600" />
          </button>
        </div>
      )}
    </div>
  )
}
