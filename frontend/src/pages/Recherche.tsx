import { useState, useEffect, useRef } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link, useNavigate } from 'react-router-dom'
import { searchApi, SearchResult, historiqueApi } from '../lib/api'
import { sanitizeHighlight } from '../lib/sanitizeHtml'
import { Search, X, BookOpen, Filter, ChevronDown, ChevronRight, Sparkles, Clock, AlertCircle } from 'lucide-react'
import { clsx } from 'clsx'
import BookCover from "../components/BookCover"
import { registerShortcut, unregisterShortcut } from '../hooks/useKeyboardShortcuts'
import { usePreferencesIa } from '../hooks/usePreferencesIa'
import AssistantPanel from '../components/AssistantPanel'
import ReservationRapide from '../components/ReservationRapide'

const TYPE_LABELS: Record<string, string> = {
  monographie: 'Monographie', dvd: 'DVD / Vidéo', periodique: 'Périodique',
  numerique: 'Numérique', manuscrit: 'Manuscrit', carte: 'Carte',
  texte_imprime: 'Texte imprimé', musique_notee: 'Musique notée', video: 'Vidéo', document_sonore: 'Document sonore', musique: 'Musique', ressource_electronique: 'Ressource électronique', multimedia: 'Multimédia', objet: 'Objet',
}

function FacetPanel({
  distribution, facetsCfg, activeFilters, onToggle,
}: {
  distribution: Record<string, Record<string, number>>
  facetsCfg: SearchResult['facets_cfg']
  activeFilters: Record<string, string>
  onToggle: (key: string, value: string) => void
}) {
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({})

  return (
    <div className="space-y-4">
      {facetsCfg.map(f => {
        const dist = distribution[f.facet_key] ?? {}
        const entries = Object.entries(dist).sort((a, b) => b[1] - a[1])
        if (entries.length === 0) return null
        const isCollapsed = collapsed[f.facet_key]
        const shown = isCollapsed === false ? entries : entries.slice(0, 5)

        return (
          <div key={f.facet_key}>
            <button
              onClick={() => setCollapsed(c => ({ ...c, [f.facet_key]: !c[f.facet_key] }))}
              className="flex items-center justify-between w-full text-left mb-2"
            >
              <span className="text-xs font-semibold text-gray-600 uppercase tracking-wide">{f.label}</span>
              {isCollapsed !== false ? <ChevronRight size={12} className="text-gray-400" /> : <ChevronDown size={12} className="text-gray-400" />}
            </button>
            <div className="space-y-1">
              {shown.map(([val, count]) => {
                const active = activeFilters[f.facet_key] === val
                return (
                  <button
                    key={val}
                    onClick={() => onToggle(f.facet_key, val)}
                    className={clsx(
                      'flex items-center justify-between w-full text-left px-2 py-1.5 rounded-lg text-sm transition-colors',
                      active ? 'bg-primary text-white' : 'hover:bg-gray-100 text-gray-700'
                    )}
                  >
                    <span className="truncate">{val}</span>
                    <span className={clsx('text-xs ml-2 shrink-0', active ? 'text-white/70' : 'text-gray-400')}>{count}</span>
                  </button>
                )
              })}
              {entries.length > 5 && (
                <button
                  onClick={() => setCollapsed(c => ({ ...c, [f.facet_key]: !c[f.facet_key] }))}
                  className="text-xs text-primary hover:underline pl-2 mt-1"
                >
                  {isCollapsed ? `Voir ${entries.length - 5} de plus…` : 'Voir moins'}
                </button>
              )}
            </div>
          </div>
        )
      })}
    </div>
  )
}

export default function Recherche() {
  const [reserverNotice, setReserverNotice] = useState<{ id: number; titre: string } | null>(null)
  const [q, setQ] = useState('')
  const [debouncedQ, setDebouncedQ] = useState('')
  const [typeDoc, setTypeDoc] = useState('')
  const [activeFilters, setActiveFilters] = useState<Record<string, string>>({})
  const [page, setPage] = useState(1)
  const [focusIdx, setFocusIdx] = useState(-1)
  const inputRef = useRef<HTMLInputElement>(null)
  const navigate = useNavigate()

  // Debounce
  useEffect(() => {
    const t = setTimeout(() => setDebouncedQ(q), 300)
    return () => clearTimeout(t)
  }, [q])

  const facetsParam = Object.entries(activeFilters).map(([k, v]) => `${k}:${v}`).join(',') || undefined

  const { data, isLoading, isFetching } = useQuery({
    queryKey: ['search', debouncedQ, typeDoc, facetsParam, page],
    queryFn: () => searchApi.search({ q: debouncedQ, type_doc: typeDoc || undefined, facets: facetsParam, page, limit: 20 }),
    placeholderData: prev => prev,
  })

  // Recherche sémantique : se déclenche quand peu de résultats.
  // Éteinte dans les préférences du compte, la requête ne part même pas.
  const { data: preferencesIa } = usePreferencesIa()
  const suggestionsActives = preferencesIa?.suggestions ?? true
  const { data: semanticData } = useQuery({
    queryKey: ['semantic', debouncedQ],
    queryFn: () => searchApi.semantic(debouncedQ),
    enabled: suggestionsActives && !!debouncedQ && debouncedQ.length >= 3 && (data?.total ?? 999) < 5,
  })

  // Historique des recherches : mémorisation passive + rappel
  const [showRecents, setShowRecents] = useState(false)
  const { data: recents, refetch: refetchRecents } = useQuery({
    queryKey: ['historique-recherches', 'catalogue'],
    queryFn: () => historiqueApi.list('catalogue', 15),
  })
  const lastRecorded = useRef('')
  useEffect(() => {
    const term = debouncedQ.trim()
    if (!term || data === undefined) return
    const key = `${term}|${typeDoc}|${facetsParam ?? ''}`
    if (lastRecorded.current === key) return
    lastRecorded.current = key
    historiqueApi.add(term, 'catalogue', data.total, { type_doc: typeDoc || undefined, facets: facetsParam })
      .then(() => refetchRecents()).catch(() => {})
  }, [debouncedQ, data?.total])

  const toggleFilter = (key: string, value: string) => {
    setActiveFilters(prev => {
      if (prev[key] === value) {
        const next = { ...prev }; delete next[key]; return next
      }
      return { ...prev, [key]: value }
    })
    setPage(1)
  }

  const clearAll = () => { setActiveFilters({}); setTypeDoc(''); setQ(''); setPage(1) }
  const hasFilters = typeDoc || Object.keys(activeFilters).length > 0

  const totalPages = data ? Math.ceil(data.total / data.limit) : 0

  // Reset focus when results change
  useEffect(() => { setFocusIdx(-1) }, [debouncedQ, typeDoc, activeFilters, page])

  // Keyboard navigation
  useEffect(() => {
    const hits = data?.hits ?? []
    const handleKey = (e: KeyboardEvent) => {
      // Ne rien faire si une palette/modal cmdk est ouverte (elle gère ses propres touches)
      if (document.querySelector('[cmdk-root]')) return

      const target = e.target as HTMLElement
      const inInput = target?.tagName === 'INPUT' || target?.tagName === 'TEXTAREA'

      // "/" pour re-focus la recherche (hors champs de saisie)
      if (e.key === '/' && !inInput) {
        e.preventDefault()
        inputRef.current?.focus()
        inputRef.current?.select()
        return
      }
      // Esc dans la recherche : vide, sinon défocusse
      if (e.key === 'Escape' && inInput && target === inputRef.current) {
        if (q) { e.preventDefault(); setQ('') }
        return
      }
      if (hits.length === 0) return
      if (e.key === 'ArrowDown') {
        e.preventDefault()
        setFocusIdx(i => Math.min(hits.length - 1, i + 1))
      } else if (e.key === 'ArrowUp') {
        e.preventDefault()
        setFocusIdx(i => Math.max(-1, i - 1))
      } else if (e.key === 'Enter' && focusIdx >= 0 && focusIdx < hits.length) {
        e.preventDefault()
        const hit = hits[focusIdx] as any
        navigate(`/notices/${hit.id}`)
      }
    }
    window.addEventListener('keydown', handleKey)
    return () => window.removeEventListener('keydown', handleKey)
  }, [data, focusIdx, q, navigate])

  // Scroll into view quand focusIdx change
  useEffect(() => {
    if (focusIdx >= 0) {
      const el = document.querySelector<HTMLElement>(`[data-result-idx="${focusIdx}"]`)
      el?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
    }
  }, [focusIdx])

  // Raccourcis exposés dans Ctrl+K
  useEffect(() => {
    registerShortcut('recherche-slash', {
      combo: '/',
      label: 'Focus recherche',
      handler: () => { inputRef.current?.focus(); inputRef.current?.select() },
    })
    registerShortcut('recherche-arrows', {
      combo: '↑/↓',
      label: 'Naviguer dans les résultats',
      handler: () => {},
    })
    registerShortcut('recherche-enter', {
      combo: 'Entrée',
      label: 'Ouvrir le résultat sélectionné',
      handler: () => {},
    })
    return () => {
      unregisterShortcut('recherche-slash')
      unregisterShortcut('recherche-arrows')
      unregisterShortcut('recherche-enter')
    }
  }, [])

  return (
    <div className="flex h-full">
      {reserverNotice && <ReservationRapide noticeId={reserverNotice.id} titre={reserverNotice.titre} onClose={() => setReserverNotice(null)} />}
      {/* Panneau facettes */}
      <aside className="w-56 bg-white border-r border-gray-100 overflow-auto p-4 shrink-0">
        <div className="flex items-center justify-between mb-4">
          <span className="text-xs font-semibold text-gray-500 uppercase tracking-wide flex items-center gap-1.5">
            <Filter size={12} /> Filtres
          </span>
          {hasFilters && (
            <button onClick={clearAll} className="text-xs text-red-400 hover:text-red-600">Effacer</button>
          )}
        </div>

        {/* Type de document : depuis la distribution (libellé + décompte), comme les autres facettes */}
        {data?.facet_distribution?.type_doc && Object.keys(data.facet_distribution.type_doc).length > 0 && (
        <div className="mb-4">
          <p className="text-xs font-semibold text-gray-600 uppercase tracking-wide mb-2">Type</p>
          <div className="space-y-1">
            {Object.entries(data.facet_distribution.type_doc).sort((a, b) => Number(b[1]) - Number(a[1])).map(([val, count]) => (
              <button key={val} onClick={() => { setTypeDoc(t => t === val ? '' : val); setPage(1) }}
                className={clsx('flex items-center justify-between w-full text-left px-2 py-1.5 rounded-lg text-sm transition-colors',
                  typeDoc === val ? 'bg-primary text-white' : 'hover:bg-gray-100 text-gray-700')}>
                <span>{TYPE_LABELS[val] ?? val}</span>
                <span className={clsx('text-xs ml-2 shrink-0', typeDoc === val ? 'text-white/70' : 'text-gray-400')}>{String(count)}</span>
              </button>
            ))}
          </div>
        </div>
        )}

        {data && (
          <FacetPanel
            distribution={data.facet_distribution}
            facetsCfg={data.facets_cfg}
            activeFilters={activeFilters}
            onToggle={toggleFilter}
          />
        )}
      </aside>

      {/* Zone principale */}
      <div className="flex-1 overflow-auto flex flex-col">
        {/* Barre de recherche */}
        <div className="sticky top-0 z-10 bg-white border-b border-gray-100 px-6 py-4">
          <div className="relative max-w-2xl">
            <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
            <input
              ref={inputRef}
              value={q}
              onChange={e => { setQ(e.target.value); setPage(1) }}
              placeholder="Rechercher titres, auteurs, sujets, ISBN…  (↑↓ pour naviguer, Entrée pour ouvrir)"
              className="w-full pl-9 pr-9 py-2.5 border border-gray-200 rounded-xl text-sm focus:outline-none focus:border-primary"
              autoFocus
              aria-label="Recherche catalogue"
            />
            {q && (
              <button onClick={() => setQ('')} className="absolute right-9 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600">
                <X size={14} />
              </button>
            )}
            {recents && recents.length > 0 && (
              <button onClick={() => setShowRecents(s => !s)}
                title="Recherches récentes"
                className="absolute right-1 top-1/2 -translate-y-1/2 w-8 h-8 inline-flex items-center justify-center rounded-lg text-gray-600 hover:text-gray-900 hover:bg-gray-100">
                <Clock size={15} />
              </button>
            )}
            {showRecents && recents && recents.length > 0 && (
              <div className="absolute z-20 mt-1 w-full bg-white border border-gray-200 rounded-xl shadow-lg py-1 max-h-72 overflow-auto">
                <div className="flex items-center justify-between px-3 py-1.5 text-[11px] uppercase tracking-wide text-gray-400">
                  <span>Recherches récentes</span>
                  <button className="hover:text-red-500 normal-case"
                    onClick={() => { historiqueApi.clear().then(() => refetchRecents()); setShowRecents(false) }}>
                    Effacer
                  </button>
                </div>
                {recents.map(r => (
                  <button key={r.id}
                    onClick={() => { setQ(r.requete); setPage(1); setShowRecents(false) }}
                    className="w-full text-left px-3 py-1.5 text-sm hover:bg-gray-50 flex items-center justify-between gap-2">
                    <span className="truncate">{r.requete}</span>
                    {r.nb_resultats != null && <span className="text-xs text-gray-400 shrink-0">{r.nb_resultats}</span>}
                  </button>
                ))}
              </div>
            )}
          </div>

          {/* Agent conversationnel : replié sous la barre de recherche, il
              reprend la requête en cours comme point de départ. */}
          <AssistantPanel questionInitiale={q} />

          {/* Invitation à reformuler au-delà d'un volume élevé */}
          {data?.invite_reformulation && (
            <div className="mt-3 max-w-2xl flex items-start gap-2 text-xs bg-amber-50 border border-amber-200 text-amber-800 rounded-lg px-3 py-2">
              <AlertCircle size={14} className="shrink-0 mt-0.5" />
              <span>
                <strong>{data.total.toLocaleString('fr-FR')} résultats.</strong>{' '}
                Précisez votre recherche (ajout de critères, facettes, type de document) pour des résultats plus pertinents.
              </span>
            </div>
          )}

          {/* Filtres actifs */}
          {hasFilters && (
            <div className="flex flex-wrap gap-2 mt-3">
              {typeDoc && (
                <span className="flex items-center gap-1 text-xs bg-primary/10 text-primary px-2 py-1 rounded-full">
                  {TYPE_LABELS[typeDoc]}
                  <button onClick={() => setTypeDoc('')}><X size={10} /></button>
                </span>
              )}
              {Object.entries(activeFilters).map(([k, v]) => (
                <span key={k} className="flex items-center gap-1 text-xs bg-primary/10 text-primary px-2 py-1 rounded-full">
                  {v}
                  <button onClick={() => toggleFilter(k, v)}><X size={10} /></button>
                </span>
              ))}
            </div>
          )}
        </div>

        {/* Résultats */}
        <div className="flex-1 p-6">
          {isLoading ? (
            <div className="text-gray-400 text-sm">Recherche…</div>
          ) : !data ? null : data.hits.length === 0 ? (
            <div className="text-center py-20 text-gray-300">
              <BookOpen size={48} className="mx-auto mb-4 opacity-30" />
              <p className="text-sm">Aucun résultat{q ? ` pour « ${q} »` : ''}</p>
              {hasFilters && <p className="text-xs mt-1">Essayez de supprimer des filtres</p>}
              {semanticData && semanticData.hits.length > 0 && (
                <div className="mt-8 text-left max-w-2xl mx-auto">
                  <div className="flex items-center gap-2 mb-3">
                    <Sparkles size={14} className="text-primary" />
                    <span className="text-sm font-medium text-gray-600">Suggestions sémantiques</span>
                  </div>
                  <div className="space-y-2">
                    {semanticData.hits.map(hit => (
                      <Link key={hit.id} to={`/notices/${hit.id}`}
                        className="block bg-white rounded-xl border border-primary/20 px-4 py-3 hover:border-primary/40 hover:shadow-sm transition-all">
                        <div className="flex items-center justify-between">
                          <div>
                            <p className="font-medium text-gray-800">{hit.titre}</p>
                            {hit.auteur && <p className="text-xs text-gray-500">{hit.auteur}</p>}
                          </div>
                          <div className="flex items-center gap-2">
                            <span className="text-xs bg-blue-50 text-blue-700 px-2 py-0.5 rounded-full">{TYPE_LABELS[String(hit.type_doc ?? '')] ?? hit.type_doc}</span>
                            <span className="text-xs text-gray-400">{Math.round(hit.score * 100)}%</span>
                          </div>
                        </div>
                      </Link>
                    ))}
                  </div>
                </div>
              )}
            </div>
          ) : (
            <>
              <p className="text-xs text-gray-400 mb-4">
                {isFetching ? 'Mise à jour…' : `${data.total} résultat${data.total > 1 ? 's' : ''}`}
              </p>
              <div className="space-y-2">
                {data.hits.map((hit: Record<string, unknown>, idx: number) => (
                  <Link key={String(hit.id)} to={`/notices/${hit.id}`}
                    data-result-idx={idx}
                    className={clsx(
                      'block bg-white rounded-xl border px-5 py-4 hover:border-primary/30 hover:shadow-card transition-all',
                      focusIdx === idx ? 'border-primary shadow-card ring-2 ring-primary/20' : 'border-gray-100'
                    )}
                    aria-selected={focusIdx === idx}>
                    <div className="flex items-start gap-3">
                      <BookCover isbn={hit.isbn ? String(hit.isbn) : null} size="M" className="w-10 h-14 shrink-0" />
                      <button type="button" data-testid="reserver-recherche" className="order-last shrink-0 text-xs text-primary border border-primary/30 rounded-lg px-2 py-1 hover:bg-primary/5"
                        onClick={e => { e.preventDefault(); e.stopPropagation(); setReserverNotice({ id: Number(hit.id), titre: String(hit.titre ?? '') }) }}>Réserver</button>
                      <div className="flex-1 min-w-0 flex items-start justify-between gap-4">
                        <p className="font-medium text-gray-900 truncate"
                          dangerouslySetInnerHTML={{ __html: sanitizeHighlight(String((hit as Record<string, Record<string, string>>)._formatted?.titre ?? hit.titre ?? 'Sans titre')) }} />
                        {!!hit.auteur && (
                          <p className="text-sm text-gray-500 mt-0.5 truncate"
                            dangerouslySetInnerHTML={{ __html: sanitizeHighlight(String((hit as Record<string, Record<string, string>>)._formatted?.auteur ?? hit.auteur)) }} />
                        )}
                        <div className="flex flex-wrap gap-2 mt-2">
                          {!!hit.sujets && (Array.isArray(hit.sujets) ? hit.sujets : [hit.sujets]).slice(0, 4).map((s: unknown, i: number) => (
                            <span key={i} className="text-xs bg-gray-50 text-gray-500 border border-gray-100 px-2 py-0.5 rounded-full">{String(s)}</span>
                          ))}
                        </div>
                      </div>
                      <div className="text-right shrink-0">
                        <span className="text-xs bg-blue-50 text-blue-700 px-2 py-0.5 rounded-full">{TYPE_LABELS[String(hit.type_doc ?? '')] ?? String(hit.type_doc ?? '')}</span>
                        {!!hit.date_pub && <p className="text-xs text-gray-400 mt-1">{String(hit.date_pub)}</p>}
                        {!!hit.isbn && <p className="text-xs font-mono text-gray-400 mt-0.5">{String(hit.isbn)}</p>}
                      </div>
                    </div>
                  </Link>
                ))}
              </div>

              {/* Suggestions sémantiques */}
              {semanticData && semanticData.hits.length > 0 && (
                <div className="mt-8 border-t pt-6">
                  <div className="flex items-center gap-2 mb-3">
                    <Sparkles size={14} className="text-primary" />
                    <span className="text-sm font-medium text-gray-600">Suggestions sémantiques</span>
                  </div>
                  <div className="space-y-2">
                    {semanticData.hits.filter(sh => !data.hits.some((h: any) => h.id === sh.id)).map(hit => (
                      <Link key={hit.id} to={`/notices/${hit.id}`}
                        className="block bg-white rounded-xl border border-primary/20 px-4 py-3 hover:border-primary/40 hover:shadow-sm transition-all">
                        <div className="flex items-center justify-between">
                          <div>
                            <p className="font-medium text-gray-800">{hit.titre}</p>
                            {hit.auteur && <p className="text-xs text-gray-500">{hit.auteur}</p>}
                          </div>
                          <div className="flex items-center gap-2">
                            <span className="text-xs bg-blue-50 text-blue-700 px-2 py-0.5 rounded-full">{TYPE_LABELS[String(hit.type_doc ?? '')] ?? hit.type_doc}</span>
                            <span className="text-xs text-gray-400">{Math.round(hit.score * 100)}%</span>
                          </div>
                        </div>
                      </Link>
                    ))}
                  </div>
                </div>
              )}

              {/* Pagination */}
              {totalPages > 1 && (
                <div className="flex items-center justify-center gap-2 mt-8">
                  <button onClick={() => setPage(p => Math.max(1, p - 1))} disabled={page === 1}
                    className="px-3 py-1.5 text-sm border border-gray-200 rounded-lg disabled:opacity-40 hover:border-primary hover:text-primary">
                    ← Précédent
                  </button>
                  <span className="text-sm text-gray-500">Page {page} / {totalPages}</span>
                  <button onClick={() => setPage(p => Math.min(totalPages, p + 1))} disabled={page === totalPages}
                    className="px-3 py-1.5 text-sm border border-gray-200 rounded-lg disabled:opacity-40 hover:border-primary hover:text-primary">
                    Suivant →
                  </button>
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  )
}
