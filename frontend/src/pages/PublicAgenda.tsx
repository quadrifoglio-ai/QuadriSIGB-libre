import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import { Calendar, MapPin, ChevronLeft, ChevronRight, ExternalLink, Rss, WifiOff } from 'lucide-react'
import { clsx } from 'clsx'
import { ExportWidget } from '../components/public/AccueilAlertes'

type TimeFilter = 'all' | 'today' | 'week' | 'weekend'

const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`

function getDateRange(filter: TimeFilter): { gte?: string; lte?: string } {
  if (filter === 'all') return {}
  const now = new Date()
  const today = iso(now)
  if (filter === 'today') return { gte: today, lte: today }
  const day = now.getDay() || 7 // 1 = lundi … 7 = dimanche
  if (filter === 'week') {
    const endOfWeek = new Date(now)
    endOfWeek.setDate(now.getDate() + (7 - day))
    return { gte: today, lte: iso(endOfWeek) }
  }
  const saturday = new Date(now)
  saturday.setDate(now.getDate() + (6 - day))
  const sunday = new Date(saturday)
  sunday.setDate(saturday.getDate() + 1)
  return { gte: iso(saturday), lte: iso(sunday) }
}

interface Event {
  uid: number; slug: string; titre: string; description: string
  date_debut: string | null; date_fin: string | null; date_affichage: string
  lieu: string; site_nom?: string; image: string | null; url: string; places_restantes?: number | null
}
interface Critere { code: string; libelle: string }
interface Filtres { categories: Critere[]; publics: Critere[]; durees: Critere[]; lieux: string[]; sites: { id: number; nom: string }[] }

function fmtDate(d: string | null) {
  if (!d) return ''
  return new Date(d).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' })
}

const SIZE = 12
const VIDES = { categorie: '', public_cible: '', site_id: '', lieu: '', duree_max: '' }

function Carte({ ev }: { ev: Event }) {
  const local = ev.url?.startsWith('/')
  const corps = (
    <>
      {ev.image ? (
        <div className="aspect-video overflow-hidden bg-gray-100">
          <img src={ev.image} alt="" className="w-full h-full object-cover" loading="lazy" />
        </div>
      ) : (
        <div className="aspect-video bg-primary/5 flex items-center justify-center"><Calendar size={32} className="text-primary/40" aria-hidden /></div>
      )}
      <div className="p-4 flex flex-col flex-1">
        <div className="flex items-start justify-between gap-2 mb-2">
          <span className="text-xs font-semibold text-primary-800 bg-primary/10 px-2 py-0.5 rounded-full">{ev.date_affichage || fmtDate(ev.date_debut)}</span>
          {!local && <ExternalLink size={12} className="text-gray-500 shrink-0 mt-0.5" aria-hidden />}
        </div>
        <h2 className="text-sm font-semibold text-gray-900 leading-snug mb-1.5 line-clamp-2">{ev.titre}</h2>
        {ev.description && <p className="text-xs text-gray-600 line-clamp-2 leading-relaxed mb-3 flex-1">{ev.description}</p>}
        {(ev.lieu || ev.site_nom) && (
          <div className="flex items-center gap-1.5 text-xs text-gray-600 mt-auto">
            <MapPin size={11} className="shrink-0" aria-hidden />
            <span className="truncate">{ev.lieu || ev.site_nom}</span>
          </div>
        )}
      </div>
    </>
  )
  const classe = 'group bg-white rounded-2xl border border-gray-100 shadow-sm hover:shadow-md hover:border-primary/20 transition-all overflow-hidden flex flex-col'
  return local
    ? <Link to={ev.url} className={classe}>{corps}</Link>
    : <a href={ev.url} target="_blank" rel="noopener noreferrer" className={classe}>{corps}<span className="sr-only"> (nouvel onglet)</span></a>
}

export default function PublicAgenda() {
  const [page, setPage] = useState(1)
  const [timeFilter, setTimeFilter] = useState<TimeFilter>('all')
  const [jour, setJour] = useState('')
  const [criteres, setCriteres] = useState(VIDES)
  const range = useMemo(() => getDateRange(timeFilter), [timeFilter])

  const { data: filtres } = useQuery<Filtres>({
    queryKey: ['public-agenda-filtres'],
    queryFn: () => axios.get('/api/public/agenda/filtres').then(r => r.data),
    staleTime: 10 * 60 * 1000,
  })
  const actifs = Object.fromEntries(Object.entries(criteres).filter(([, v]) => v))
  const { data, isLoading, isError } = useQuery({
    queryKey: ['public-agenda', page, timeFilter, jour, criteres],
    queryFn: () => axios.get('/api/public/agenda', {
      params: {
        page, size: SIZE, ...actifs,
        ...(jour ? { date_jour: jour } : {}),
        ...(!jour && range.gte ? { date_gte: range.gte } : {}),
        ...(!jour && range.lte ? { date_lte: range.lte } : {}),
      },
    }).then(r => r.data),
    staleTime: 5 * 60 * 1000,
    networkMode: 'always',
  })

  const events: Event[] = data?.events ?? []
  const total: number = data?.total ?? 0
  const configured: boolean = data?.configured ?? true
  const pages = Math.ceil(total / SIZE)
  const champ = 'border border-gray-300 rounded-lg px-2 py-1.5 text-sm bg-white w-full'
  const poser = (cle: keyof typeof VIDES, valeur: string) => { setCriteres(c => ({ ...c, [cle]: valeur })); setPage(1) }

  return (
    <div className="max-w-5xl mx-auto px-4 py-10">
      <div className="mb-6 flex items-center justify-between flex-wrap gap-4">
        <div>
          <h1 className="text-3xl font-bold text-gray-900 flex items-center gap-3"><Calendar size={24} className="text-primary" aria-hidden /> Agenda</h1>
          {total > 0 && <p className="text-sm text-gray-600 mt-1" role="status">{total} événement{total > 1 ? 's' : ''}</p>}
        </div>
        <div className="flex flex-wrap gap-2">
          {([['all', 'Tous'], ['today', "Aujourd'hui"], ['week', 'Cette semaine'], ['weekend', 'Ce week-end']] as [TimeFilter, string][]).map(([key, label]) => (
            <button key={key} aria-pressed={!jour && timeFilter === key}
              onClick={() => { setTimeFilter(key); setJour(''); setPage(1) }}
              className={clsx('px-3 py-1.5 rounded-lg text-sm font-medium transition-colors',
                !jour && timeFilter === key ? 'bg-primary text-white' : 'bg-gray-100 text-gray-700 hover:bg-gray-200')}>
              {label}
            </button>
          ))}
        </div>
      </div>

      <form className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3 mb-8" onSubmit={e => e.preventDefault()} aria-label="Filtres de l'agenda">
        <div className="text-xs font-medium text-gray-700 space-y-1">
          <label htmlFor="agenda-date" className="block">Date</label>
          <input id="agenda-date" type="date" value={jour} onChange={e => { setJour(e.target.value); setPage(1) }} className={champ} />
        </div>
        {filtres && ([
          ['categorie', 'Type', filtres.categories.map(c => [c.code, c.libelle])],
          ['public_cible', 'Public', filtres.publics.map(c => [c.code, c.libelle])],
          ['site_id', 'Bibliothèque', filtres.sites.map(s => [String(s.id), s.nom])],
          ['lieu', 'Lieu', filtres.lieux.map(l => [l, l])],
          ['duree_max', 'Durée', filtres.durees.map(c => [c.code, c.libelle])],
        ] as [keyof typeof VIDES, string, string[][]][]).map(([cle, libelle, options]) => (
          <div key={cle} className="text-xs font-medium text-gray-700 space-y-1">
            <label htmlFor={`agenda-${cle}`} className="block">{libelle}</label>
            <select id={`agenda-${cle}`} value={criteres[cle]} onChange={e => poser(cle, e.target.value)} className={champ}>
              <option value="">Tous</option>
              {options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </select>
          </div>
        ))}
      </form>

      {isLoading && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-5">
          {Array.from({ length: 6 }).map((_, i) => <div key={i} className="bg-gray-100 rounded-2xl h-64 animate-pulse" />)}
        </div>
      )}
      {!configured && (
        <div className="text-center py-20 text-gray-600">
          <Calendar size={32} className="mx-auto mb-3" aria-hidden />
          <p className="text-sm">L'agenda n'est pas encore alimenté.</p>
        </div>
      )}
      {isError && (
        <div className="text-center py-16 text-sm text-gray-700">
          {navigator.onLine ? "L'agenda ne répond pas pour le moment."
            : <span className="inline-flex items-center gap-2"><WifiOff size={15} aria-hidden /> Cette vue de l'agenda n'a pas encore été consultée sur cet appareil.</span>}
        </div>
      )}
      {configured && !isLoading && events.length === 0 && !isError && (
        <div className="text-center py-20 text-gray-600">
          <Calendar size={32} className="mx-auto mb-3" aria-hidden />
          <p className="text-sm">Aucun événement ne correspond.</p>
        </div>
      )}

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-5">
        {events.map(ev => <Carte key={ev.uid} ev={ev} />)}
      </div>

      {pages > 1 && (
        <nav className="flex items-center justify-center gap-3 mt-10" aria-label="Pages de l'agenda">
          <button disabled={page === 1} onClick={() => setPage(p => p - 1)} aria-label="Page précédente" className="p-2 rounded-xl border border-gray-200 hover:bg-gray-50 disabled:opacity-30"><ChevronLeft size={16} aria-hidden /></button>
          <span className="text-sm text-gray-700">Page {page} / {pages}</span>
          <button disabled={page === pages} onClick={() => setPage(p => p + 1)} aria-label="Page suivante" className="p-2 rounded-xl border border-gray-200 hover:bg-gray-50 disabled:opacity-30"><ChevronRight size={16} aria-hidden /></button>
        </nav>
      )}

      <div className="mt-8 flex flex-wrap items-center gap-x-6 gap-y-2">
        <a href="/api/action-culturelle/public/evenements.ics" className="inline-flex items-center gap-1.5 text-xs text-primary underline"><Rss size={12} aria-hidden /> S'abonner à l'agenda (iCalendar)</a>
        <ExportWidget nom="agenda" libelle="Récupérer l'agenda" />
      </div>
    </div>
  )
}
