import useEmblaCarousel from 'embla-carousel-react'
import Autoplay from 'embla-carousel-autoplay'
import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import { Link } from 'react-router-dom'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { useCallback } from 'react'

interface Notice { id: number; titre: string | null; auteur: string | null; annee: string | null }

function CoverImg({ noticeId, titre }: { noticeId: number; titre: string | null }) {
  return (
    <div className="aspect-[2/3] bg-gray-100 rounded-lg overflow-hidden">
      <img
        src={`/api/cover/notice/${noticeId}`}
        alt={titre ?? ''}
        className="w-full h-full object-cover"
        onError={e => { (e.target as HTMLImageElement).style.display = 'none' }}
      />
    </div>
  )
}

export default function PublicCarousel({ panierId, titre }: { panierId: number; titre?: string | null }) {
  const [emblaRef, emblaApi] = useEmblaCarousel(
    { loop: true, align: 'start', slidesToScroll: 1 },
    [Autoplay({ delay: 4000, stopOnInteraction: true })]
  )

  const scrollPrev = useCallback(() => emblaApi?.scrollPrev(), [emblaApi])
  const scrollNext = useCallback(() => emblaApi?.scrollNext(), [emblaApi])

  const { data: notices = [] } = useQuery<Notice[]>({
    queryKey: ['public-panier-notices', panierId],
    queryFn: () => axios.get(`/api/public/paniers/${panierId}/notices`).then(r => r.data),
  })

  if (!notices.length) return null

  return (
    <div className="space-y-3">
      {titre && <h2 className="text-base font-semibold text-gray-900">{titre}</h2>}
      <div className="relative group">
        <div className="overflow-hidden" ref={emblaRef}>
          <div className="flex gap-3">
            {notices.map(n => (
              <div key={n.id} className="flex-none w-28 sm:w-32">
                <Link to={`/catalogue/${n.id}`} className="block hover:opacity-90 transition-opacity">
                  <CoverImg noticeId={n.id} titre={n.titre} />
                  <p className="mt-1.5 text-xs text-gray-800 font-medium leading-tight line-clamp-2">{n.titre}</p>
                  {n.auteur && <p className="text-xs text-gray-400 truncate mt-0.5">{n.auteur}</p>}
                </Link>
              </div>
            ))}
          </div>
        </div>

        {/* Flèches */}
        <button onClick={scrollPrev} aria-label="Titres précédents"
          className="absolute left-0 top-1/3 -translate-y-1/2 -translate-x-3 bg-white border border-gray-200 rounded-full p-1.5 shadow-sm opacity-0 group-hover:opacity-100 transition-opacity hover:bg-gray-50">
          <ChevronLeft size={16} className="text-gray-600" />
        </button>
        <button onClick={scrollNext} aria-label="Titres suivants"
          className="absolute right-0 top-1/3 -translate-y-1/2 translate-x-3 bg-white border border-gray-200 rounded-full p-1.5 shadow-sm opacity-0 group-hover:opacity-100 transition-opacity hover:bg-gray-50">
          <ChevronRight size={16} className="text-gray-600" />
        </button>
      </div>
    </div>
  )
}
