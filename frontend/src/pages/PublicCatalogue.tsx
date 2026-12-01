import { useState, useEffect, useCallback, useRef } from 'react'
import { Link, useSearchParams, useNavigate } from 'react-router-dom'
import { Search, BookOpen, Check, X, SlidersHorizontal, ChevronDown, ChevronUp, Download, ArrowUpDown, Sparkles, Rss, Heart, ListChecks } from 'lucide-react'
import { usePatronAuth } from '../contexts/PublicAuthContext'
import { PictoSupport } from '../components/public/PictoSupport'
import RessourcesFederees from '../components/public/RessourcesFederees'
import { clsx } from 'clsx'
import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import BookCover from '../components/BookCover'

export const TYPE_LABELS: Record<string, string> = {
  monographie: 'Livre', periodique: 'Périodique', dvd: 'DVD',
  numerique: 'Numérique', manuscrit: 'Manuscrit', carte: 'Carte',
  texte_imprime: 'Texte imprimé', musique_notee: 'Musique notée', video: 'Vidéo', document_sonore: 'Document sonore', musique: 'Musique', ressource_electronique: 'Ressource électronique', multimedia: 'Multimédia', objet: 'Objet',
}

interface Hit {
  id: number; titre?: string; auteur?: string; auteur_prenom?: string
  isbn?: string; type_doc?: string; annee?: string
  nb_exemplaires?: number; nb_disponibles?: number; en_commande?: number
  work_key?: string; nb_editions?: number; coup_de_coeur?: boolean; par_phonetique?: boolean
}
interface SearchResult {
  hits: Hit[]; total: number
  facet_distribution: Record<string, Record<string, number>>
  page: number; limit: number
  invite_reformulation?: boolean
  phonetique?: boolean
}
interface FacetteCfg { facet_key: string; label: string }

function DispoChip({ nb }: { nb: number }) {
  return nb > 0
    ? <span className="inline-flex items-center gap-1 text-xs font-medium text-green-700 bg-green-50 px-2 py-0.5 rounded-full"><Check size={10} /> Disponible</span>
    : <span className="text-xs font-medium text-orange-600 bg-orange-50 px-2 py-0.5 rounded-full">Emprunté</span>
}

type Restrictions = { nouveautes: boolean; coup_de_coeur: boolean; numerique: boolean }
const LIBELLES_RESTRICTIONS: Record<keyof Restrictions, string> = {
  nouveautes: 'Nouveautés uniquement',
  coup_de_coeur: 'Coups de cœur des bibliothécaires',
  numerique: 'Ressources numériques',
}

function FacettePanel({ facettes, distribution, active, onToggle, disponible, onDispo, restrictions, onRestriction }: {
  facettes: FacetteCfg[]
  distribution: Record<string, Record<string, number>>
  active: Record<string, string>
  onToggle: (key: string, val: string) => void
  disponible: boolean
  onDispo: (v: boolean) => void
  restrictions: Restrictions
  onRestriction: (cle: keyof Restrictions, v: boolean) => void
}) {
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({})

  const hasFilters = disponible || Object.keys(active).length > 0 || Object.values(restrictions).some(Boolean)

  return (
    <div className="space-y-1">
      {hasFilters && (
        <div className="pb-2 mb-2 border-b border-gray-100">
          <p className="text-xs font-medium text-gray-400 uppercase tracking-wide mb-2">Filtres actifs</p>
          <div className="flex flex-wrap gap-1.5">
            {disponible && (
              <button onClick={() => onDispo(false)}
                className="flex items-center gap-1 text-xs bg-primary/10 text-primary px-2 py-1 rounded-full hover:bg-primary/20">
                Disponible <X size={10} />
              </button>
            )}
            {(Object.keys(restrictions) as (keyof Restrictions)[]).filter(c => restrictions[c]).map(c => (
              <button key={c} onClick={() => onRestriction(c, false)}
                className="flex items-center gap-1 text-xs bg-primary/10 text-primary px-2 py-1 rounded-full hover:bg-primary/20">
                {LIBELLES_RESTRICTIONS[c]} <X size={10} />
              </button>
            ))}
            {Object.entries(active).map(([k, v]) => {
              const label = facettes.find(f => f.facet_key === k)?.label ?? k
              return (
                <button key={k} onClick={() => onToggle(k, v)}
                  className="flex items-center gap-1 text-xs bg-primary/10 text-primary px-2 py-1 rounded-full hover:bg-primary/20">
                  {label} : {v} <X size={10} />
                </button>
              )
            })}
          </div>
        </div>
      )}

      {/* Disponibilité */}
      <div className="py-2">
        <label className="flex items-center gap-2 cursor-pointer group">
          <input type="checkbox" checked={disponible} onChange={e => onDispo(e.target.checked)}
            className="w-4 h-4 rounded border-gray-300 text-primary focus:ring-primary/30" />
          <span className="text-sm text-gray-700 group-hover:text-primary">Disponibles uniquement</span>
        </label>
        {(Object.keys(LIBELLES_RESTRICTIONS) as (keyof Restrictions)[]).map(cle => (
          <label key={cle} className="flex items-center gap-2 cursor-pointer group mt-2">
            <input type="checkbox" checked={restrictions[cle]} onChange={e => onRestriction(cle, e.target.checked)}
              className="w-4 h-4 rounded border-gray-300 text-primary focus:ring-primary/30" />
            <span className="text-sm text-gray-700 group-hover:text-primary">{LIBELLES_RESTRICTIONS[cle]}</span>
          </label>
        ))}
      </div>

      {/* Type de document */}
      {distribution.type_doc && Object.keys(distribution.type_doc).length > 0 && (
        <FacetGroup label="Type de document" facetKey="type_doc"
          values={distribution.type_doc} active={active}
          onToggle={onToggle} collapsed={collapsed} setCollapsed={setCollapsed}
          labelMap={TYPE_LABELS} />
      )}

      {/* Facettes configurées */}
      {facettes.map(f => {
        const vals = distribution[f.facet_key]
        if (!vals || Object.keys(vals).length === 0) return null
        return (
          <FacetGroup key={f.facet_key} label={f.label} facetKey={f.facet_key}
            values={vals} active={active}
            onToggle={onToggle} collapsed={collapsed} setCollapsed={setCollapsed} />
        )
      })}
    </div>
  )
}

function FacetGroup({ label, facetKey, values, active, onToggle, collapsed, setCollapsed, labelMap }: {
  label: string; facetKey: string
  values: Record<string, number>
  active: Record<string, string>
  onToggle: (key: string, val: string) => void
  collapsed: Record<string, boolean>
  setCollapsed: (fn: (p: Record<string, boolean>) => Record<string, boolean>) => void
  labelMap?: Record<string, string>
}) {
  const isOpen = !collapsed[facetKey]
  const sorted = Object.entries(values).sort((a, b) => b[1] - a[1]).slice(0, 10)

  return (
    <div className="border-t border-gray-100 py-2">
      <button onClick={() => setCollapsed(p => ({ ...p, [facetKey]: !p[facetKey] }))}
        className="w-full flex items-center justify-between text-xs font-semibold text-gray-600 uppercase tracking-wide mb-1.5 hover:text-gray-900">
        {label}
        {isOpen ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
      </button>
      {isOpen && (
        <div className="space-y-0.5">
          {sorted.map(([val, count]) => {
            const isActive = active[facetKey] === val
            return (
              <button key={val} onClick={() => onToggle(facetKey, val)}
                className={clsx(
                  'w-full flex items-center justify-between px-2 py-1.5 rounded-lg text-sm text-left transition-colors',
                  isActive ? 'bg-primary/10 text-primary font-medium' : 'text-gray-700 hover:bg-gray-100'
                )}>
                <span className="truncate">{labelMap?.[val] ?? val}</span>
                <span className="text-xs text-gray-400 ml-2 shrink-0">{count}</span>
              </button>
            )
          })}
        </div>
      )}
    </div>
  )
}

interface Suggestion { id: number; titre: string; auteur: string; type_doc: string }

export default function PublicCatalogue() {
  const navigate = useNavigate()
  const [sp, setSp] = useSearchParams()
  const [query, setQuery] = useState(sp.get('q') ?? '')
  const [suggestions, setSuggestions] = useState<Suggestion[]>([])
  const [showSuggestions, setShowSuggestions] = useState(false)
  const [suggestIdx, setSuggestIdx] = useState(-1)
  const suggestRef = useRef<HTMLDivElement>(null)
  const suggestTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  // La requête peut venir de l'adresse : lien partagé, signet, retour depuis une notice.
  // Dans ce cas la liste de suggestions n'a pas lieu de s'ouvrir, elle recouvrirait les
  // résultats que le lecteur est venu voir. Elle ne s'ouvre donc qu'à la frappe.
  const requeteSaisie = useRef(false)

  useEffect(() => {
    if (suggestTimer.current) clearTimeout(suggestTimer.current)
    if (query.length < 2) { setSuggestions([]); return }
    if (!requeteSaisie.current) return
    suggestTimer.current = setTimeout(async () => {
      try {
        const r = await axios.get('/api/public/suggest', { params: { q: query, limit: 5 } })
        setSuggestions(r.data)
        setShowSuggestions(true)
        setSuggestIdx(-1)
      } catch { setSuggestions([]) }
    }, 200)
    return () => { if (suggestTimer.current) clearTimeout(suggestTimer.current) }
  }, [query])

  useEffect(() => {
    function onClick(e: MouseEvent) {
      if (suggestRef.current && !suggestRef.current.contains(e.target as Node)) setShowSuggestions(false)
    }
    document.addEventListener('mousedown', onClick)
    return () => document.removeEventListener('mousedown', onClick)
  }, [])
  const [disponible, setDisponible] = useState(sp.get('dispo') === '1')
  const [activeFilters, setActiveFilters] = useState<Record<string, string>>(() => {
    const f = sp.get('facets') ?? ''
    const out: Record<string, string> = {}
    f.split(',').forEach(pair => {
      const i = pair.indexOf(':')
      if (i > 0) out[pair.slice(0, i)] = pair.slice(i + 1)
    })
    return out
  })
  const [restrictions, setRestrictions] = useState<Restrictions>({
    nouveautes: sp.get('nouveautes') === '1',
    coup_de_coeur: sp.get('coup_de_coeur') === '1',
    numerique: sp.get('numerique') === '1',
  })
  const siteId = sp.get('site_id')
  const { token: jetonLecteur } = usePatronAuth()
  const [dansListes, setDansListes] = useState<Record<string, string[]>>({})
  const [page, setPage] = useState(Number(sp.get('page') ?? 1))
  const [sortBy, setSortBy] = useState(sp.get('sort') ?? '')
  const [result, setResult] = useState<SearchResult | null>(null)
  const [loading, setLoading] = useState(false)
  const [drawerOpen, setDrawerOpen] = useState(false)

  const { data: facettes = [] } = useQuery<FacetteCfg[]>({
    queryKey: ['public-facettes'],
    queryFn: () => axios.get('/api/public/facettes').then(r => r.data),
  })

  const buildFacetsParam = (filters: Record<string, string>) =>
    Object.entries(filters).map(([k, v]) => `${k}:${v}`).join(',')

  const filtresLus = useRef(restrictions)
  filtresLus.current = restrictions
  const doSearch = useCallback(async (q: string, dispo: boolean, filters: Record<string, string>, p: number, sort: string = '') => {
    setLoading(true)
    const params = new URLSearchParams({ q, page: String(p), limit: '20' })
    if (dispo) params.set('disponible', 'true')
    if (sort) params.set('sort', sort)
    if (filtresLus.current.nouveautes) params.set('nouveautes', 'true')
    if (filtresLus.current.coup_de_coeur) params.set('coup_de_coeur', 'true')
    if (filtresLus.current.numerique) params.set('numerique', 'true')
    if (siteId) { params.set('site_id', siteId); params.set('fonds_site', 'true') }
    const fp = buildFacetsParam(filters)
    if (fp) params.set('facets', fp)
    try {
      const r = await fetch(`/api/public/catalogue?${params}`)
      if (r.ok) setResult(await r.json())
    } finally {
      setLoading(false)
    }
  }, [siteId])

  // Signalement : une notice déjà présente dans une liste du lecteur connecté se voit dès les résultats.
  useEffect(() => {
    const ids = (result?.hits ?? []).map(h => h.id).join(',')
    if (!jetonLecteur || !ids) { setDansListes({}); return }
    axios.get('/api/public/mon-compte/listes/signalement', { params: { ids }, headers: { Authorization: `Bearer ${jetonLecteur}` } })
      .then(r => setDansListes(r.data)).catch(() => setDansListes({}))
  }, [result, jetonLecteur])

  useEffect(() => {
    doSearch(query, disponible, activeFilters, page, sortBy)
    setSp(prev => {
      const next = new URLSearchParams(prev)
      if (query) next.set('q', query); else next.delete('q')
      if (disponible) next.set('dispo', '1'); else next.delete('dispo')
      if (sortBy) next.set('sort', sortBy); else next.delete('sort')
      if (page > 1) next.set('page', String(page)); else next.delete('page')
      const fp = buildFacetsParam(activeFilters)
      if (fp) next.set('facets', fp); else next.delete('facets')
      ;(Object.keys(restrictions) as (keyof Restrictions)[]).forEach(c => {
        if (restrictions[c]) next.set(c, '1'); else next.delete(c)
      })
      return next
    }, { replace: true })
  }, [query, disponible, activeFilters, page, sortBy, doSearch, restrictions])

  function toggleFilter(key: string, val: string) {
    setActiveFilters(prev => {
      const next = { ...prev }
      if (next[key] === val) delete next[key]; else next[key] = val
      return next
    })
    setPage(1)
  }

  function clearAll() {
    setQuery('')
    setActiveFilters({})
    setDisponible(false)
    setRestrictions({ nouveautes: false, coup_de_coeur: false, numerique: false })
    setSortBy('')
    setPage(1)
  }

  const totalPages = result ? Math.ceil(result.total / result.limit) : 0
  const distribution = result?.facet_distribution ?? {}
  const hasFilters = disponible || Object.keys(activeFilters).length > 0 || Object.values(restrictions).some(Boolean)

  const { data: semanticData } = useQuery({
    queryKey: ['public-semantic', query],
    queryFn: () => axios.get<{ hits: { id: number; titre: string; auteur: string; type_doc: string; score: number }[]; total: number }>('/api/opac/catalogue/semantic', { params: { q: query } }).then(r => r.data),
    enabled: !!query && query.length >= 3 && !loading && (result?.total ?? 999) < 5,
  })

  // Recherche fédérée : autres bibliothèques (CCFr, BnF…). Renvoie {actif:false} si désactivé.
  const { data: federee } = useQuery<{ actif: boolean; resultats: { source: string; titre: string; auteur: string; date: string; editeur: string; isbn: string }[]; sources: string[]; partiel?: boolean }>({
    queryKey: ['public-federee', query],
    queryFn: () => axios.get('/api/public/recherche-federee', { params: { q: query, type: 'titre', max: 5 } }).then(r => r.data),
    enabled: !!query && query.length >= 3 && !loading && (result?.total ?? 999) < 10,
    staleTime: 5 * 60 * 1000,
  })

  const facetPanel = (
    <FacettePanel facettes={facettes} distribution={distribution}
      active={activeFilters} onToggle={toggleFilter}
      disponible={disponible} onDispo={v => { setDisponible(v); setPage(1) }}
      restrictions={restrictions} onRestriction={(c, v) => { setRestrictions(r => ({ ...r, [c]: v })); setPage(1) }} />
  )

  return (
    <div className="max-w-6xl mx-auto px-4 py-8">
      {/* Barre de recherche */}
      <form onSubmit={e => { e.preventDefault(); if (suggestTimer.current) clearTimeout(suggestTimer.current); setShowSuggestions(false); setSuggestions([]); setPage(1); doSearch(query, disponible, activeFilters, 1, sortBy) }}
        role="search" aria-label="Rechercher dans le catalogue">
        <div className="flex gap-2 mb-6">
          <div className="relative flex-1" ref={suggestRef}>
            <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400 pointer-events-none" aria-hidden />
            <input type="search" value={query}
              onChange={e => { requeteSaisie.current = true; setQuery(e.target.value) }}
              onFocus={() => suggestions.length > 0 && setShowSuggestions(true)}
              onKeyDown={e => {
                if (e.key === "ArrowDown" && showSuggestions && suggestions.length > 0) {
                  e.preventDefault(); setSuggestIdx(i => Math.min(i + 1, suggestions.length - 1))
                } else if (e.key === "ArrowUp" && showSuggestions) {
                  e.preventDefault(); setSuggestIdx(i => Math.max(i - 1, -1))
                } else if (e.key === "Enter" && suggestIdx >= 0 && showSuggestions) {
                  e.preventDefault(); setShowSuggestions(false); navigate(`/catalogue/${suggestions[suggestIdx].id}`)
                } else if (e.key === "Enter") {
                  if (suggestTimer.current) clearTimeout(suggestTimer.current); setShowSuggestions(false); setSuggestions([])
                } else if (e.key === "Escape") {
                  setShowSuggestions(false); setSuggestIdx(-1)
                }
              }}
              placeholder="Titre, auteur, ISBN…"
              className="w-full pl-9 pr-10 py-2.5 rounded-xl border border-gray-200 bg-white text-sm focus:outline-none focus:ring-2 focus:ring-primary/30 focus:border-primary"
              autoComplete="off"
              aria-label="Rechercher" />
            {query && (
              <button type="button" onClick={() => { setQuery(''); setSuggestions([]); setShowSuggestions(false) }}
                className="absolute right-1 top-1/2 -translate-y-1/2 w-8 h-8 inline-flex items-center justify-center rounded-lg text-gray-600 hover:text-gray-900 hover:bg-gray-100 focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary" aria-label="Effacer la recherche">
                <X size={16} aria-hidden="true" />
              </button>
            )}
            {showSuggestions && suggestions.length > 0 && (
              <div role="listbox" aria-label="Suggestions" className="absolute top-full left-0 right-0 mt-1 bg-white border border-gray-200 rounded-xl shadow-lg z-50 overflow-hidden">
                {suggestions.map((s, i) => (
                  <button key={s.id} type="button" role="option"
                    aria-selected={i === suggestIdx}
                    onMouseEnter={() => setSuggestIdx(i)}
                    onClick={() => { setShowSuggestions(false); navigate(`/catalogue/${s.id}`) }}
                    className={clsx("w-full text-left px-4 py-2.5 flex items-center gap-3 border-b border-gray-50 last:border-0",
                      i === suggestIdx ? "bg-primary/10" : "hover:bg-gray-50")}>
                    <Search size={13} className="text-gray-500 shrink-0" />
                    <div className="min-w-0">
                      <div className="text-sm text-gray-900 truncate">{s.titre || 'Sans titre'}</div>
                      {s.auteur && <div className="text-xs text-gray-400 truncate">{s.auteur}</div>}
                    </div>
                  </button>
                ))}
              </div>
            )}
          </div>
          <button type="submit"
            className="px-5 py-2.5 bg-primary text-white rounded-xl text-sm font-medium hover:bg-primary/90 transition-colors">
            Rechercher
          </button>
          {/* Bouton filtres mobile */}
          <button type="button" onClick={() => setDrawerOpen(true)}
            aria-haspopup="dialog" aria-expanded={drawerOpen}
            aria-label={hasFilters ? `Filtres, ${Object.keys(activeFilters).length + (disponible ? 1 : 0) + Object.values(restrictions).filter(Boolean).length} actifs` : 'Filtres'}
            className={clsx(
              'md:hidden px-3 py-2.5 rounded-xl border text-sm font-medium transition-colors',
              hasFilters ? 'bg-primary/10 border-primary/30 text-primary' : 'border-gray-200 text-gray-600 hover:bg-gray-50'
            )}>
            <SlidersHorizontal size={15} aria-hidden="true" />
            {hasFilters && <span className="ml-1 text-xs" aria-hidden="true">{Object.keys(activeFilters).length + (disponible ? 1 : 0) + Object.values(restrictions).filter(Boolean).length}</span>}
          </button>
        </div>
      </form>

      <p className="-mt-4 mb-6 text-right">
        <Link to="/catalogue/recherche-avancee" className="text-sm text-primary hover:underline">
          Recherche avancée
        </Link>
      </p>

      <div className="flex gap-8">
        {/* Sidebar desktop */}
        <aside className="hidden md:block w-56 shrink-0">
          <div className="sticky top-20">
            <div className="flex items-center justify-between mb-3">
              <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide">Filtres</p>
              {hasFilters && (
                <button onClick={clearAll} className="px-3 py-1 text-xs font-medium text-primary bg-primary/10 hover:bg-primary/20 rounded-lg">Nouvelle recherche</button>
              )}
            </div>
            {facetPanel}
          </div>
        </aside>

        {/* Résultats */}
        <div className="flex-1 min-w-0">
          {loading && (
            <div className="text-center py-16 text-gray-400 text-sm">Recherche en cours…</div>
          )}

          {!loading && result && (
            <>
              <div className="flex items-center justify-between mb-4 flex-wrap gap-2">
                <p className="text-sm text-gray-500">
                  {result.total === 0
                    ? (semanticData && semanticData.hits.length > 0 ? 'Aucun résultat exact' : 'Aucun résultat')
                    : `${result.total} résultat${result.total > 1 ? 's' : ''}${query ? ` pour « ${query} »` : ''}`}
                </p>
                <div className="flex items-center gap-3">
                  {result.total > 1 && (
                    <div className="flex items-center gap-1.5">
                      <ArrowUpDown size={13} className="text-gray-400" />
                      <select value={sortBy} aria-label="Trier les résultats" onChange={e => { setSortBy(e.target.value); setPage(1) }}
                        className="text-xs border border-gray-200 rounded-lg px-2 py-1 focus:outline-none focus:ring-1 focus:ring-primary/30 text-gray-600 bg-white">
                        <option value="">Pertinence</option>
                        <option value="annee:desc">Date ↓ récent</option>
                        <option value="annee:asc">Date ↑ ancien</option>
                        <option value="titre:asc">Titre A→Z</option>
                        <option value="titre:desc">Titre Z→A</option>
                        <option value="auteur:asc">Auteur A→Z</option>
                      </select>
                    </div>
                  )}
                {result.total > 0 && (
                  <a
                    href={`/api/public/catalogue/export?q=${encodeURIComponent(query)}${disponible ? '&disponible=true' : ''}${buildFacetsParam(activeFilters) ? '&facets=' + encodeURIComponent(buildFacetsParam(activeFilters)) : ''}`}
                    className="flex items-center gap-1.5 text-xs text-gray-400 hover:text-primary"
                    download
                  >
                    <Download size={13} /> CSV
                  </a>
                )}
                {(query || activeFilters['type_doc']) && (
                  <a
                    href={`/api/public/rss?${[query ? `q=${encodeURIComponent(query)}` : '', activeFilters['type_doc'] ? `type_doc=${encodeURIComponent(activeFilters['type_doc'])}` : ''].filter(Boolean).join('&')}`}
                    target="_blank" rel="noreferrer"
                    className="flex items-center gap-1.5 text-xs text-gray-400 hover:text-primary"
                    title="S'abonner au flux RSS de cette recherche"
                  >
                    <Rss size={13} /> Flux RSS
                  </a>
                )}
                </div>
              </div>

              {result.phonetique && (
                <p className="mb-4 text-sm text-gray-600 bg-gray-50 rounded-lg px-3 py-2">
                  Ces résultats comprennent des titres qui se prononcent comme votre recherche.
                </p>
              )}

              {result.invite_reformulation && (
                <div className="mb-4 flex items-start gap-2 text-sm bg-amber-50 border border-amber-200 text-amber-800 rounded-lg px-3 py-2">
                  <span aria-hidden>🔎</span>
                  <span>Beaucoup de résultats. Affinez avec les filtres (type de document, disponibilité, facettes) ou ajoutez des mots pour trouver plus vite.</span>
                </div>
              )}

              <ul className="space-y-3">
                {result.hits.map(hit => (
                  <li key={hit.id}>
                    <Link to={`/catalogue/${hit.id}${query ? `?q=${encodeURIComponent(query)}` : ''}`}
                      className="flex gap-4 p-4 bg-white rounded-xl border border-gray-100 hover:border-primary/30 hover:shadow-sm transition-all group">
                      <div className="shrink-0">
                        <BookCover isbn={hit.isbn} noticeId={hit.id} size="M" className="w-12 h-16" />
                      </div>
                      <div className="flex-1 min-w-0">
                        <h2 className="font-semibold text-gray-900 text-sm leading-snug group-hover:text-primary transition-colors truncate">
                          {hit.titre ?? <span className="text-gray-400 italic">Sans titre</span>}
                        </h2>
                        {hit.auteur && (
                          <p className="text-sm text-gray-500 mt-0.5 truncate">
                            {[hit.auteur_prenom, hit.auteur].filter(Boolean).join(' ')}
                          </p>
                        )}
                        <div className="flex flex-wrap items-center gap-2 mt-2">
                          {hit.type_doc && (
                            <span className="inline-flex items-center gap-1 text-xs text-gray-600 bg-gray-100 px-2 py-0.5 rounded-full">
                              <PictoSupport type={hit.type_doc} /> {TYPE_LABELS[hit.type_doc] ?? hit.type_doc}
                            </span>
                          )}
                          {hit.coup_de_coeur && (
                            <span className="inline-flex items-center gap-1 text-xs font-medium text-accent-fonce bg-accent-pale px-2 py-0.5 rounded-full">
                              <Heart size={10} aria-hidden /> Coup de cœur
                            </span>
                          )}
                          {dansListes[String(hit.id)] && (
                            <span className="inline-flex items-center gap-1 text-xs font-medium text-primary bg-primary/10 px-2 py-0.5 rounded-full"
                              title={dansListes[String(hit.id)].join(', ')}>
                              <ListChecks size={10} aria-hidden /> Dans « {dansListes[String(hit.id)][0]} »
                            </span>
                          )}
                          {hit.annee && <span className="text-xs text-gray-400">{hit.annee}</span>}
                          {(hit.nb_editions ?? 1) > 1 && (
                            <span className="inline-flex items-center gap-1 text-xs font-medium text-primary bg-primary/10 px-2 py-0.5 rounded-full">
                              <BookOpen size={10} /> {hit.nb_editions} éditions
                            </span>
                          )}
                          {hit.nb_exemplaires !== undefined && <DispoChip nb={hit.nb_disponibles ?? 0} />}
                          {(hit.en_commande ?? 0) > 0 && (
                            <span className="inline-flex items-center gap-1 text-xs font-medium text-blue-700 bg-blue-50 px-2 py-0.5 rounded-full">En commande</span>
                          )}
                        </div>
                      </div>
                    </Link>
                  </li>
                ))}
              </ul>

              {totalPages > 1 && (
                <nav className="flex justify-center gap-2 mt-8" aria-label="Pagination">
                  <button aria-label="Page précédente" onClick={() => setPage(p => Math.max(1, p - 1))} disabled={page <= 1}
                    className="px-4 py-2 rounded-lg border border-gray-200 text-sm disabled:opacity-40 hover:bg-gray-50">←</button>
                  <span className="px-4 py-2 text-sm text-gray-600" aria-current="page">{page} / {totalPages}</span>
                  <button aria-label="Page suivante" onClick={() => setPage(p => Math.min(totalPages, p + 1))} disabled={page >= totalPages}
                    className="px-4 py-2 rounded-lg border border-gray-200 text-sm disabled:opacity-40 hover:bg-gray-50">→</button>
                </nav>
              )}

              <RessourcesFederees requete={query} />

              {/* Suggestions sémantiques */}
              {semanticData && semanticData.hits.filter(h => !result?.hits.some(r => r.id === h.id)).length > 0 && (
                <div className={result?.total ? "mt-8 border-t border-gray-100 pt-6" : "mt-6"}>
                  <div className="flex items-center gap-2 mb-3">
                    <Sparkles size={14} className="text-primary" />
                    <span className="text-sm font-medium text-gray-600">Suggestions sémantiques</span>
                  </div>
                  <ul className="space-y-2">
                    {semanticData.hits.filter(h => !result?.hits.some(r => r.id === h.id)).map(hit => (
                      <li key={hit.id}>
                        <Link to={`/catalogue/${hit.id}`}
                          className="flex items-center justify-between p-4 bg-white rounded-xl border border-primary/20 hover:border-primary/40 hover:shadow-sm transition-all">
                          <div>
                            <p className="font-medium text-gray-800 text-sm">{hit.titre}</p>
                            {hit.auteur && <p className="text-xs text-gray-500 mt-0.5">{hit.auteur}</p>}
                          </div>
                          <div className="flex items-center gap-2 shrink-0 ml-4">
                            {hit.type_doc && <span className="text-xs bg-blue-50 text-blue-700 px-2 py-0.5 rounded-full">{TYPE_LABELS[hit.type_doc] ?? hit.type_doc}</span>}
                            <span className="text-xs text-gray-400">{Math.round(hit.score * 100)}%</span>
                          </div>
                        </Link>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {/* Recherche fédérée : autres bibliothèques */}
              {federee?.actif && federee.resultats.length > 0 && (
                <div className={result?.total ? "mt-8 border-t border-gray-100 pt-6" : "mt-6"}>
                  <div className="flex items-center gap-2 mb-1">
                    <BookOpen size={14} className="text-primary" />
                    <span className="text-sm font-medium text-gray-600">Aussi dans d'autres bibliothèques</span>
                  </div>
                  <p className="text-xs text-gray-400 mb-3">
                    Résultats provenant de catalogues partenaires{federee.sources.length ? ` (${federee.sources.join(', ')})` : ''}. Ces documents ne sont pas dans nos collections.
                  </p>
                  <ul className="space-y-2">
                    {federee.resultats.map((r, i) => (
                      <li key={i} className="flex items-start justify-between p-4 bg-white rounded-xl border border-gray-200">
                        <div>
                          <p className="font-medium text-gray-800 text-sm">{r.titre || 'Sans titre'}</p>
                          <p className="text-xs text-gray-500 mt-0.5">
                            {[r.auteur, r.editeur, r.date].filter(Boolean).join(' · ')}
                          </p>
                        </div>
                        <span className="text-xs text-gray-400 shrink-0 ml-4">{r.source}</span>
                      </li>
                    ))}
                  </ul>
                  {federee.partiel && (
                    <p className="text-xs text-gray-400 mt-2">Certaines bibliothèques partenaires n'ont pas répondu à temps.</p>
                  )}
                </div>
              )}
            </>
          )}

          {!loading && !result && (
            <div className="text-center py-16">
              <BookOpen size={40} className="mx-auto text-gray-200 mb-4" />
              <p className="text-gray-400 text-sm">Entrez un titre, auteur ou ISBN pour commencer</p>
            </div>
          )}
        </div>
      </div>

      {/* Drawer mobile */}
      {drawerOpen && (
        <div className="fixed inset-0 z-50 md:hidden" role="dialog" aria-modal="true" aria-label="Filtres"
          onKeyDown={e => { if (e.key === 'Escape') setDrawerOpen(false) }}>
          <div className="absolute inset-0 bg-black/30" onClick={() => setDrawerOpen(false)} />
          <div className="absolute bottom-0 left-0 right-0 bg-white rounded-t-2xl p-5 max-h-[80vh] overflow-y-auto">
            <div className="flex items-center justify-between mb-4">
              <p className="font-semibold text-gray-900">Filtres</p>
              <div className="flex items-center gap-3">
                {hasFilters && (
                  <button onClick={() => { clearAll(); setDrawerOpen(false) }} className="text-sm font-medium text-primary">
                    Nouvelle recherche
                  </button>
                )}
                <button onClick={() => setDrawerOpen(false)} aria-label="Fermer les filtres" className="p-1.5 rounded-lg hover:bg-gray-100">
                  <X size={18} />
                </button>
              </div>
            </div>
            {facetPanel}
            <button onClick={() => setDrawerOpen(false)}
              className="mt-4 w-full py-3 bg-primary text-white rounded-xl text-sm font-medium">
              Voir les résultats
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
