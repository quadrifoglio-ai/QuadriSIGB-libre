import { useState, useEffect, useId } from 'react'
import RecherchesEnregistrees from '../components/RecherchesEnregistrees'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import {
  Search, Plus, Trash2, HelpCircle, ChevronDown, ChevronRight,
  BookOpen, CheckCircle2, Clock, AlertTriangle, XCircle, Package, X, Filter
} from 'lucide-react'
import { clsx } from 'clsx'
import axios from 'axios'
import { useSelection } from '../contexts/SelectionContext'
import PanierBar from '../components/PanierBar'
import { RowMenu } from '../components/ContextMenu'
import SortHeader from '../components/SortHeader'
import { useSort } from '../hooks/useSort'
import { useStatutsExemplaire } from '../hooks/useStatutsExemplaire'

// ── Types ─────────────────────────────────────────────────────────────────────

interface Criterion {
  zone: string
  sous_zone: string
  value: string
  operator: string
  // Un critère écarté du résultat, l'équivalent de SAUF dans la syntaxe courte.
  negate?: boolean
}

interface ExemplaireFilters {
  type_doc?: string
  statut?: string
  site_id?: number
  flottant?: boolean
  cote?: string
  localisation?: string
  section?: string
  code_barres?: string
  pret_possible?: boolean
  reservable?: boolean
  thesaurus?: string
}

interface ExemplaireHit {
  id: number
  code_barres: string | null
  statut: string
  type_doc: string | null
  flottant: boolean
  section: string | null
  localisation: string | null
  cote: string | null
  site: string | null
}

interface NoticeHit {
  id: number
  titre: string
  auteur: string
  type_doc: string
  exemplaires: ExemplaireHit[]
  nb_exemplaires: number
}

interface SearchResponse {
  hits: NoticeHit[]
  total: number
  query_parsed: Array<Record<string, string>>
}

// ── Statut badge ──────────────────────────────────────────────────────────────

const STATUTS = [
  { value: 'disponible',    label: 'Disponible',     color: 'text-green-600 bg-green-50',   icon: CheckCircle2 },
  { value: 'pretee',        label: 'Pretee',          color: 'text-blue-600 bg-blue-50',     icon: BookOpen },
  { value: 'reservee',      label: 'Reservee',        color: 'text-amber-600 bg-amber-50',   icon: Clock },
  { value: 'en_traitement', label: 'En traitement',   color: 'text-purple-600 bg-purple-50', icon: Package },
  { value: 'perdue',        label: 'Perdue',          color: 'text-red-600 bg-red-50',       icon: AlertTriangle },
  { value: 'desherbee', label: 'Desherbee',       color: 'text-gray-400 bg-gray-50',     icon: XCircle },
]

function StatutBadge({ statut }: { statut: string }) {
  const { libelle } = useStatutsExemplaire()
  const s = STATUTS.find(x => x.value === statut)
  if (!s || !s.color) return <span className="text-xs text-gray-500">{libelle(statut)}</span>
  const Icon = s.icon
  return (
    <span className={clsx('inline-flex items-center gap-1 text-xs px-2 py-0.5 rounded-full font-medium', s.color)}>
      <Icon size={11} />
      {libelle(statut)}
    </span>
  )
}

// ── Zone presets ──────────────────────────────────────────────────────────────

const ZONE_PRESETS_ORIGINE = [
  { label: 'Titre (200$a)', zone: '200', sous_zone: 'a' },
  { label: 'Auteur principal (700$a)', zone: '700', sous_zone: 'a' },
  { label: 'Co-auteur (701$a)', zone: '701', sous_zone: 'a' },
  { label: 'Auteur secondaire (702$a)', zone: '702', sous_zone: 'a' },
  { label: 'Sujet (606$a)', zone: '606', sous_zone: 'a' },
  { label: 'ISBN (010$a)', zone: '010', sous_zone: 'a' },
  { label: 'Editeur (210$c)', zone: '210', sous_zone: 'c' },
  { label: 'Date de publication (210$d)', zone: '210', sous_zone: 'd' },
  { label: 'Collection (225$a)', zone: '225', sous_zone: 'a' },
  { label: 'Langue (101$a)', zone: '101', sous_zone: 'a' },
  { label: 'Pays (102$a)', zone: '102', sous_zone: 'a' },
  { label: 'Note generale (300$a)', zone: '300', sous_zone: 'a' },
  { label: 'Resume (330$a)', zone: '330', sous_zone: 'a' },
  { label: '── Zone libre (saisir ci-dessous) ──', zone: '', sous_zone: '' },
]

const OPERATORS = [
  { value: 'contains', label: 'contient' },
  { value: 'exact', label: 'est exactement' },
  { value: 'starts_with', label: 'commence par' },
  { value: 'ends_with', label: 'finit par' },
  { value: 'gt', label: '> (apres)' },
  { value: 'gte', label: '>= (a partir de)' },
  { value: 'lt', label: '< (avant)' },
  { value: 'lte', label: '<= (jusqu\'a)' },
]

// ── Tableau des exemplaires d'une notice (triable) ──────────────────────────────

function ExemplairesTable({ exemplaires, isSelected, toggle }: {
  exemplaires: ExemplaireHit[]
  isSelected: (id: number) => boolean
  toggle: (id: number) => void
}) {
  const { sorted, sort, toggle: sortBy } = useSort<ExemplaireHit>(exemplaires)
  return (
    <table className="w-full text-sm">
      <thead>
        <tr className="border-b border-gray-100 text-xs text-gray-500 uppercase tracking-wide">
          <th className="px-4 py-2 w-8"></th>
          <SortHeader label="Code-barres" sortKey="code_barres" sort={sort} onSort={sortBy} className="px-4 py-2 text-left" />
          <SortHeader label="Cote" sortKey="cote" sort={sort} onSort={sortBy} className="px-4 py-2 text-left" />
          <th className="px-4 py-2 text-left">Section</th>
          <SortHeader label="Statut" sortKey="statut" sort={sort} onSort={sortBy} className="px-4 py-2 text-left" />
          <SortHeader label="Site" sortKey="site" sort={sort} onSort={sortBy} className="px-4 py-2 text-left" />
          <th className="px-4 py-2 w-8"></th>
        </tr>
      </thead>
      <tbody className="divide-y divide-gray-100">
        {sorted.map((ex) => (
          <tr key={ex.id} className={clsx('hover:bg-white', isSelected(ex.id) && 'bg-primary/5')}>
            <td className="px-4 py-2">
              <input
                type="checkbox"
                checked={isSelected(ex.id)}
                onChange={() => toggle(ex.id)}
                className="rounded"
              />
            </td>
            <td className="px-4 py-2">
              {ex.code_barres
                ? <span className="font-mono text-xs bg-gray-50 border border-gray-200 px-2 py-0.5 rounded">{ex.code_barres}</span>
                : <span className="text-gray-300">--</span>}
            </td>
            <td className="px-4 py-2 text-xs font-medium text-gray-800">{ex.cote || '--'}</td>
            <td className="px-4 py-2 text-xs text-gray-500">
              {[ex.section, ex.localisation].filter(Boolean).join(' > ') || '--'}
            </td>
            <td className="px-4 py-2">
              <div className="flex items-center gap-1.5 flex-wrap">
                <StatutBadge statut={ex.statut} />
                {ex.flottant && (
                  <span className="text-[10px] bg-cyan-50 text-cyan-600 px-1.5 py-0.5 rounded-full font-medium">Flottant</span>
                )}
              </div>
            </td>
            <td className="px-4 py-2 text-xs text-gray-400">{ex.site || '--'}</td>
            <td className="px-4 py-2">
              <RowMenu type="exemplaire" id={ex.id} label={ex.code_barres || ex.cote || `#${ex.id}`} />
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

// ── Main component ────────────────────────────────────────────────────────────

export default function RechercheAvancee() {
  const { statuts: statutsExemplaire } = useStatutsExemplaire()
  const uid = useId()
  const [mode, setMode] = useState<'syntax' | 'form'>('syntax')
  const [queryText, setQueryText] = useState('')
  // L'établissement peut régler ses propres raccourcis ; sans réglage, la liste d'origine reste.
  const { data: raccourcis = [] } = useQuery<{ label: string; zone: string; sous_zone: string }[]>({
    queryKey: ['recherche-raccourcis'], queryFn: () => axios.get('/api/search/raccourcis').then(r => r.data),
  })
  const ZONE_PRESETS = raccourcis.length ? [...raccourcis, ZONE_PRESETS_ORIGINE[ZONE_PRESETS_ORIGINE.length - 1]] : ZONE_PRESETS_ORIGINE
  const [criteria, setCriteria] = useState<Criterion[]>([
    { zone: '200', sous_zone: 'a', value: '', operator: 'contains' },
  ])
  const [logic, setLogic] = useState<'ET' | 'OU'>('ET')
  const [exFilters, setExFilters] = useState<ExemplaireFilters>({})
  const [showHelp, setShowHelp] = useState(true)
  const [expandedNotices, setExpandedNotices] = useState<Set<number>>(new Set())
  const [page, setPage] = useState(1)
  const [searchTrigger, setSearchTrigger] = useState(0)
  const [lastQuery, setLastQuery] = useState<{ mode: string; queryText: string; criteria: Criterion[]; logic: string; exFilters: ExemplaireFilters } | null>(null)

  const limit = 50
  const { toggle, toggleAll, isSelected, count, setType } = useSelection()
  useState(() => setType('exemplaire'))

  const doSearch = () => {
    setPage(1)
    setLastQuery({ mode, queryText, criteria, logic, exFilters })
    setSearchTrigger(t => t + 1)
  }

  const { data, isFetching } = useQuery<SearchResponse>({
    queryKey: ['advanced-search', searchTrigger, page],
    queryFn: async () => {
      if (!lastQuery && searchTrigger === 0) return { hits: [], total: 0, query_parsed: [] }

      const q = lastQuery ?? { mode, queryText, criteria, logic, exFilters }

      if (q.mode === 'syntax') {
        const r = await axios.get('/api/search/advanced', {
          params: { q: q.queryText, limit, offset: (page - 1) * limit },
        })
        return r.data
      } else {
        const validCriteria = q.criteria.filter(c => c.value.trim())
        const body: Record<string, unknown> = {
          criteria: validCriteria,
          logic: q.logic,
          limit,
          offset: (page - 1) * limit,
        }
        // Tout filtre saisi part avec la requête : n'en tester que quatre
        // laissait la cote, la localisation ou le thesaurus sans effet.
        const ef = q.exFilters
        if (Object.values(ef).some(v => v !== undefined && v !== '')) {
          body.exemplaire_filters = ef
        }
        const r = await axios.post('/api/search/advanced', body)
        return r.data
      }
    },
    enabled: searchTrigger > 0,
    placeholderData: (prev: SearchResponse | undefined) => prev,
  })

  // Le catalogue professionnel dit quels titres sont en commande ou en suggestion ; le portail ne le dit pas.
  const idsAffiches = (data?.hits ?? []).map(h => Number(h.id)).filter(Boolean).slice(0, 200).join(',')
  const { data: etatsTitres } = useQuery<Record<string, any>>({
    queryKey: ['etats-titres', idsAffiches],
    queryFn: () => axios.post('/api/acquisitions/etats-titres', { notice_ids: idsAffiches.split(',').map(Number) }).then(r => r.data),
    enabled: !!idsAffiches,
  })

  const toggleExpanded = (id: number) => {
    setExpandedNotices(prev => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id); else next.add(id)
      return next
    })
  }

  // Criterion form helpers
  const updateCriterion = (i: number, field: keyof Criterion, value: string) => {
    setCriteria(prev => {
      const next = [...prev]
      next[i] = { ...next[i], [field]: value }
      return next
    })
  }

  const applyPreset = (i: number, presetIdx: number) => {
    const preset = ZONE_PRESETS[presetIdx]
    if (!preset) return
    setCriteria(prev => {
      const next = [...prev]
      next[i] = { ...next[i], zone: preset.zone, sous_zone: preset.sous_zone }
      return next
    })
  }

  const toggleNegate = (i: number) => {
    setCriteria(prev => {
      const next = [...prev]
      next[i] = { ...next[i], negate: !next[i].negate }
      return next
    })
  }

  const removeCriterion = (i: number) => {
    setCriteria(prev => prev.length <= 1 ? prev : prev.filter((_, idx) => idx !== i))
  }

  const addCriterion = () => {
    setCriteria(prev => [...prev, { zone: '200', sous_zone: 'a', value: '', operator: 'contains', negate: false }])
  }

  const totalPages = data ? Math.ceil(data.total / limit) : 0

  return (
    <div className="flex h-full">
      {/* Sidebar: filters + help */}
      <aside className="w-64 bg-white border-r border-gray-100 overflow-auto p-4 shrink-0">
        <div className="flex items-center justify-between mb-4">
          <span className="text-xs font-semibold text-gray-500 uppercase tracking-wide flex items-center gap-1.5">
            <Filter size={12} /> Filtres exemplaires
          </span>
        </div>

        {/* Exemplaire filters */}
        <div className="space-y-2.5">
          <div>
            <label htmlFor={`${uid}-1`} className="text-xs font-medium text-gray-500 block mb-1">Type de document</label>
            <input id={`${uid}-1`} value={exFilters.type_doc ?? ''}
              onChange={e => setExFilters(f => ({ ...f, type_doc: e.target.value || undefined }))}
              placeholder="DVD, Roman..."
              className="w-full text-xs border border-gray-200 rounded-lg px-2.5 py-1.5 focus:outline-none focus:border-primary" />
          </div>
          <div>
            <label htmlFor={`${uid}-2`} className="text-xs font-medium text-gray-500 block mb-1">Statut</label>
            <select id={`${uid}-2`} value={exFilters.statut ?? ''}
              onChange={e => setExFilters(f => ({ ...f, statut: e.target.value || undefined }))}
              className="w-full text-xs border border-gray-200 rounded-lg px-2.5 py-1.5 focus:outline-none focus:border-primary">
              <option value="">Tous les statuts</option>
              {statutsExemplaire.map(s => <option key={s.code} value={s.code}>{s.libelle}</option>)}
            </select>
          </div>
          <div>
            <label htmlFor={`${uid}-3`} className="text-xs font-medium text-gray-500 block mb-1">Cote</label>
            <input id={`${uid}-3`} value={exFilters.cote ?? ''}
              onChange={e => setExFilters(f => ({ ...f, cote: e.target.value || undefined }))}
              placeholder="A*, BD*..."
              className="w-full text-xs border border-gray-200 rounded-lg px-2.5 py-1.5 focus:outline-none focus:border-primary" />
          </div>
          <div>
            <label htmlFor={`${uid}-4`} className="text-xs font-medium text-gray-500 block mb-1">Localisation</label>
            <input id={`${uid}-4`} value={exFilters.localisation ?? ''}
              onChange={e => setExFilters(f => ({ ...f, localisation: e.target.value || undefined }))}
              placeholder="Adultes, Jeunesse..."
              className="w-full text-xs border border-gray-200 rounded-lg px-2.5 py-1.5 focus:outline-none focus:border-primary" />
          </div>
          <div>
            <label htmlFor={`${uid}-5`} className="text-xs font-medium text-gray-500 block mb-1">Section</label>
            <input id={`${uid}-5`} value={exFilters.section ?? ''}
              onChange={e => setExFilters(f => ({ ...f, section: e.target.value || undefined }))}
              placeholder="Fiction, Documentaire..."
              className="w-full text-xs border border-gray-200 rounded-lg px-2.5 py-1.5 focus:outline-none focus:border-primary" />
          </div>
          <div>
            <label htmlFor={`${uid}-6`} className="text-xs font-medium text-gray-500 block mb-1">Code-barres</label>
            <input id={`${uid}-6`} value={exFilters.code_barres ?? ''}
              onChange={e => setExFilters(f => ({ ...f, code_barres: e.target.value || undefined }))}
              placeholder="EX00123..."
              className="w-full text-xs border border-gray-200 rounded-lg px-2.5 py-1.5 focus:outline-none focus:border-primary" />
          </div>
          <div>
            <label htmlFor={`${uid}-7`} className="text-xs font-medium text-gray-500 block mb-1">Thésaurus</label>
            <input id={`${uid}-7`} value={exFilters.thesaurus ?? ''}
              onChange={e => setExFilters(f => ({ ...f, thesaurus: e.target.value || undefined }))}
              placeholder="Roman policier..."
              className="w-full text-xs border border-gray-200 rounded-lg px-2.5 py-1.5 focus:outline-none focus:border-primary" />
          </div>
          <div className="grid grid-cols-3 gap-2">
            <div>
              <label htmlFor={`${uid}-8`} className="text-xs font-medium text-gray-500 block mb-1">Prêtable</label>
              <select id={`${uid}-8`} value={exFilters.pret_possible === undefined ? '' : exFilters.pret_possible ? '1' : '0'}
                onChange={e => setExFilters(f => ({ ...f, pret_possible: e.target.value === '' ? undefined : e.target.value === '1' }))}
                className="w-full text-xs border border-gray-200 rounded-lg px-2.5 py-1.5 focus:outline-none focus:border-primary">
                <option value="">Tous</option>
                <option value="1">Oui</option>
                <option value="0">Non</option>
              </select>
            </div>
            <div>
              <label htmlFor={`${uid}-9`} className="text-xs font-medium text-gray-500 block mb-1">Réservable</label>
              <select id={`${uid}-9`} value={exFilters.reservable === undefined ? '' : exFilters.reservable ? '1' : '0'}
                onChange={e => setExFilters(f => ({ ...f, reservable: e.target.value === '' ? undefined : e.target.value === '1' }))}
                className="w-full text-xs border border-gray-200 rounded-lg px-2.5 py-1.5 focus:outline-none focus:border-primary">
                <option value="">Tous</option>
                <option value="1">Oui</option>
                <option value="0">Non</option>
              </select>
            </div>
            <div>
              <label htmlFor={`${uid}-10`} className="text-xs font-medium text-gray-500 block mb-1">Flottant</label>
              <select id={`${uid}-10`} value={exFilters.flottant === undefined ? '' : exFilters.flottant ? '1' : '0'}
                onChange={e => setExFilters(f => ({ ...f, flottant: e.target.value === '' ? undefined : e.target.value === '1' }))}
                className="w-full text-xs border border-gray-200 rounded-lg px-2.5 py-1.5 focus:outline-none focus:border-primary">
                <option value="">Tous</option>
                <option value="1">Oui</option>
                <option value="0">Non</option>
              </select>
            </div>
          </div>
        </div>

        {/* Syntax help */}
        <div className="mt-6 pt-4 border-t border-gray-100">
          <button
            onClick={() => setShowHelp(h => !h)}
            className="flex items-center gap-1.5 text-xs font-semibold text-gray-500 uppercase tracking-wide w-full text-left"
          >
            <HelpCircle size={12} />
            Aide syntaxe
            {showHelp ? <ChevronDown size={11} className="ml-auto" /> : <ChevronRight size={11} className="ml-auto" />}
          </button>
          {showHelp && (
            <div className="mt-3 bg-gray-50 rounded-lg p-3">
              <div className="text-[11px] text-gray-600 leading-relaxed space-y-3">
                <div>
                  <div className="font-semibold text-gray-700 mb-1">Toutes les zones UNIMARC sont interrogeables</div>
                  <div className="font-mono">XXXy=valeur (ex: 700a=Godard, 606a=cinema, 210d=1990)</div>
                  <div className="mt-1 text-gray-400">
                    <a href="https://www.transition-bibliographique.fr/unimarc/manuel-unimarc-format-bibliographique/" target="_blank" rel="noopener" className="text-primary hover:underline">
                      Reference UNIMARC en ligne ↗
                    </a>
                  </div>
                </div>
                <div>
                  <div className="font-semibold text-gray-700 mb-1">Raccourcis</div>
                  <pre className="font-mono">{`titre=     → 200a     sujet=    → 606a
auteur=    → 700a, 701a ou 702a
isbn=      → 010a     editeur=  → 210c`}</pre>
                  <div className="mt-1 text-gray-400">
                    Un raccourci qui recouvre plusieurs zones les interroge ensemble :
                    « auteur=Godard » retient la notice qui porte le nom en 700, en 701
                    ou en 702.
                  </div>
                </div>
                <div>
                  <div className="font-semibold text-gray-700 mb-1">Donnees exemplaire</div>
                  <pre className="font-mono">{`type_doc=  statut=    cote=
localisation=  section=   site=
code_barres=   thesaurus=
flottant=oui   pret_possible=oui   reservable=non`}</pre>
                </div>
                <div>
                  <div className="font-semibold text-gray-700 mb-1">Operateurs</div>
                  <pre className="font-mono">{`ET   intersection    OU   union
SAUF exclusion
>  >=  <  <=  comparaison (dates)`}</pre>
                  <div className="mt-1 text-gray-400">
                    Sur une donnée d'exemplaire, SAUF écarte l'exemplaire et non le titre :
                    une notice qui porte trois exemplaires dont un seul est désherbé reste
                    au résultat, avec ses deux autres exemplaires.
                  </div>
                </div>
                <div>
                  <div className="font-semibold text-gray-700 mb-1">Troncature</div>
                  <pre className="font-mono">{`god*     commence par
*ard     finit par
*odar*   contient`}</pre>
                </div>
                <div>
                  <div className="font-semibold text-gray-700 mb-1">Exemples</div>
                  <pre className="font-mono">{`700a=Godard ET type_doc=DVD
210d>=1990 ET 210d<=2000
sujet=cinema SAUF type_doc=periodique
thesaurus=policier ET statut=disponible`}</pre>
                </div>
              </div>
            </div>
          )}
        </div>
      </aside>

      {/* Main area */}
      <div className="flex-1 overflow-auto flex flex-col">
        {/* Header: mode toggle + search */}
        <div className="sticky top-0 z-10 bg-white border-b border-gray-100 px-6 py-4">
          {/* Mode toggle */}
          <div className="flex items-center gap-3 mb-3">
            <div className="flex bg-gray-100 rounded-lg p-0.5">
              <button
                onClick={() => setMode('syntax')}
                className={clsx('px-3 py-1.5 text-xs font-medium rounded-md transition-colors',
                  mode === 'syntax' ? 'bg-white text-primary shadow-sm' : 'text-gray-500 hover:text-gray-700')}
              >
                Syntaxe
              </button>
              <button
                onClick={() => setMode('form')}
                className={clsx('px-3 py-1.5 text-xs font-medium rounded-md transition-colors',
                  mode === 'form' ? 'bg-white text-primary shadow-sm' : 'text-gray-500 hover:text-gray-700')}
              >
                Formulaire
              </button>
            </div>
            <span className="text-xs text-gray-400">Recherche avancée UNIMARC</span>
            <RecherchesEnregistrees module="recherche_avancee" filtres={{ mode, queryText, criteria, logic, exFilters }}
              onAppliquer={(f: any) => { setMode(f.mode ?? 'form'); setQueryText(f.queryText ?? ''); setCriteria(f.criteria ?? []); setLogic(f.logic ?? 'ET'); setExFilters(f.exFilters ?? {}) }} />
          </div>

          {mode === 'syntax' ? (
            /* Syntax mode */
            <div className="flex items-center gap-2 max-w-3xl">
              <div className="relative flex-1">
                <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
                <input
                  value={queryText}
                  onChange={e => setQueryText(e.target.value)}
                  onKeyDown={e => { if (e.key === 'Enter') doSearch() }}
                  placeholder="700a=Godard ET type_doc=DVD"
                  className="w-full pl-9 pr-4 py-2.5 border border-gray-200 rounded-xl text-sm font-mono focus:outline-none focus:border-primary"
                  autoFocus
                />
              </div>
              <button
                onClick={doSearch}
                className="flex items-center gap-1.5 bg-primary text-white px-4 py-2.5 rounded-xl text-sm font-medium hover:bg-primary-700 shadow-btn shrink-0"
              >
                <Search size={14} /> Rechercher
              </button>
            </div>
          ) : (
            /* Form mode */
            <div className="space-y-2 max-w-4xl">
              <p className="text-xs text-gray-400 mb-3">Les raccourcis pre-remplis sont les plus courants. <strong className="text-gray-500">Toutes les zones UNIMARC (001-999) sont interrogeables</strong> : saisissez le code zone et sous-zone directement.</p>
              {criteria.map((c, i) => (
                <div key={i} className="flex items-center gap-2">
                  {i > 0 && (
                    <span className="text-xs font-bold text-primary w-8 text-center shrink-0">{logic}</span>
                  )}
                  {i === 0 && <span className="w-8 shrink-0" />}

                  {/* Exclusion du critere, equivalent de SAUF dans la syntaxe */}
                  <button
                    onClick={() => toggleNegate(i)}
                    title="Écarter ce critère du résultat"
                    aria-pressed={!!c.negate}
                    className={clsx('px-2 py-1 text-[11px] rounded-md font-bold shrink-0 border',
                      c.negate
                        ? 'bg-red-50 text-red-600 border-red-200'
                        : 'bg-gray-50 text-gray-300 border-gray-200 hover:text-gray-500')}
                  >
                    SAUF
                  </button>

                  {/* Preset selector */}
                  <select
                    value={ZONE_PRESETS.findIndex(p => p.zone === c.zone && p.sous_zone === c.sous_zone)}
                    onChange={e => {
                      const idx = Number(e.target.value)
                      if (idx >= 0) applyPreset(i, idx)
                    }}
                    className="text-xs border border-gray-200 rounded-lg px-2 py-2 w-52 shrink-0 focus:outline-none focus:border-primary"
                  >
                    <option value={-1}>Zone personnalisee</option>
                    {ZONE_PRESETS.map((p, idx) => (
                      <option key={idx} value={idx}>{p.label}</option>
                    ))}
                  </select>

                  {/* Zone code + sous-zone code (editable) */}
                  <input
                    value={c.zone}
                    onChange={e => updateCriterion(i, 'zone', e.target.value)}
                    className="w-14 text-center font-mono text-xs border border-gray-200 rounded-lg px-2 py-2 focus:outline-none focus:border-primary"
                    placeholder="200"
                  />
                  <span className="text-gray-400 text-xs">$</span>
                  <input
                    value={c.sous_zone}
                    onChange={e => updateCriterion(i, 'sous_zone', e.target.value.slice(0, 1))}
                    className="w-10 text-center font-mono text-xs border border-gray-200 rounded-lg px-2 py-2 focus:outline-none focus:border-primary"
                    placeholder="a"
                  />

                  {/* Operator */}
                  <select
                    value={c.operator}
                    onChange={e => updateCriterion(i, 'operator', e.target.value)}
                    className="text-xs border border-gray-200 rounded-lg px-2 py-2 w-32 shrink-0 focus:outline-none focus:border-primary"
                  >
                    {OPERATORS.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
                  </select>

                  {/* Value */}
                  <input
                    value={c.value}
                    onChange={e => updateCriterion(i, 'value', e.target.value)}
                    onKeyDown={e => { if (e.key === 'Enter') doSearch() }}
                    placeholder="Valeur..."
                    className="flex-1 text-sm border border-gray-200 rounded-lg px-3 py-2 focus:outline-none focus:border-primary"
                  />

                  {/* Remove */}
                  <button
                    onClick={() => removeCriterion(i)}
                    disabled={criteria.length <= 1}
                    className="p-1.5 rounded hover:bg-red-50 text-gray-300 hover:text-red-400 disabled:opacity-30 shrink-0"
                  >
                    <Trash2 size={13} />
                  </button>
                </div>
              ))}

              <div className="flex items-center gap-3 pt-1">
                <span className="w-8 shrink-0" />
                <button
                  onClick={addCriterion}
                  className="flex items-center gap-1 text-xs text-primary hover:text-primary-700"
                >
                  <Plus size={12} /> Ajouter un critere
                </button>

                <div className="flex items-center gap-1 ml-4">
                  <span className="text-xs text-gray-500">Logique :</span>
                  <button
                    onClick={() => setLogic('ET')}
                    className={clsx('px-2 py-0.5 text-xs rounded-md font-medium',
                      logic === 'ET' ? 'bg-primary text-white' : 'bg-gray-100 text-gray-500 hover:bg-gray-200')}
                  >
                    ET
                  </button>
                  <button
                    onClick={() => setLogic('OU')}
                    className={clsx('px-2 py-0.5 text-xs rounded-md font-medium',
                      logic === 'OU' ? 'bg-primary text-white' : 'bg-gray-100 text-gray-500 hover:bg-gray-200')}
                  >
                    OU
                  </button>
                </div>

                <button
                  onClick={doSearch}
                  className="flex items-center gap-1.5 bg-primary text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-primary-700 shadow-btn ml-auto"
                >
                  <Search size={14} /> Rechercher
                </button>
              </div>
            </div>
          )}

          {/* Query parsed chips */}
          {data?.query_parsed && data.query_parsed.length > 0 && (
            <div className="flex flex-wrap gap-2 mt-3">
              {data.query_parsed.map((qp, i) => {
                // Un critère écarté porte sa propre couleur : sans cela, la
                // pastille d'une exclusion ressemble à celle d'une inclusion.
                const exclu = qp.type === 'zone_exclusion' || qp.type === 'exemplaire_exclusion'
                const surNotice = qp.type === 'zone' || qp.type === 'zone_exclusion'
                return (
                  <span
                    key={i}
                    className={clsx(
                      'text-xs px-2 py-1 rounded-full',
                      exclu ? 'bg-red-50 text-red-600 line-through decoration-red-300'
                        : surNotice ? 'bg-primary/10 text-primary' : 'bg-amber-100 text-amber-700'
                    )}
                  >
                    {exclu && <span className="font-bold no-underline mr-1">SAUF</span>}
                    {surNotice
                      ? `${qp.zone === '*' ? 'tous' : qp.zone + '$' + qp.sous_zone} = "${qp.value}"`
                      : `${qp.field} = "${qp.value}"`}
                  </span>
                )
              })}
            </div>
          )}
        </div>

        {/* Results */}
        <div className="flex-1 p-6">
          {searchTrigger === 0 ? (
            <div className="text-center py-20 text-gray-300">
              <Search size={48} className="mx-auto mb-4 opacity-30" />
              <p className="text-sm">Saisissez des criteres et lancez la recherche</p>
            </div>
          ) : isFetching && !data ? (
            <div className="text-center py-8 text-gray-400 text-sm">Recherche...</div>
          ) : data && data.hits.length === 0 ? (
            <div className="text-center py-20 text-gray-300">
              <BookOpen size={48} className="mx-auto mb-4 opacity-30" />
              <p className="text-sm">Aucun resultat</p>
            </div>
          ) : data ? (
            <>
              <p className="text-xs text-gray-400 mb-4">
                {isFetching ? 'Mise a jour...' : `${data.total} resultat${data.total > 1 ? 's' : ''}`}
              </p>

              <div className="space-y-2">
                {data.hits.map((hit) => {
                  const expanded = expandedNotices.has(hit.id)
                  return (
                    <div key={hit.id} className="bg-white rounded-xl border border-gray-100 overflow-hidden hover:border-primary/30 transition-all">
                      {/* Notice row */}
                      <div className="px-5 py-4 flex items-center gap-4">
                        <button
                          onClick={() => toggleExpanded(hit.id)}
                          className="text-gray-400 hover:text-primary shrink-0"
                        >
                          {expanded ? <ChevronDown size={16} /> : <ChevronRight size={16} />}
                        </button>

                        <div className="flex-1 min-w-0">
                          <div className="flex items-center gap-3">
                            <Link
                              to={`/notices/${hit.id}`}
                              className="font-medium text-gray-900 hover:text-primary truncate"
                            >
                              {hit.titre}
                            </Link>
                            {etatsTitres?.[String(hit.id)]?.en_commande > 0 && <span className="text-[10px] text-blue-700 bg-blue-50 rounded-full px-2 py-0.5 shrink-0">En commande : {etatsTitres?.[String(hit.id)]?.en_commande}</span>}
                            {etatsTitres?.[String(hit.id)]?.suggestions > 0 && <span className="text-[10px] text-amber-700 bg-amber-50 rounded-full px-2 py-0.5 shrink-0">Suggéré</span>}
                            {hit.type_doc && (
                              <span className="text-xs bg-blue-50 text-blue-700 px-2 py-0.5 rounded-full shrink-0">
                                {hit.type_doc}
                              </span>
                            )}
                          </div>
                          {hit.auteur && (
                            <p className="text-sm text-gray-500 mt-0.5 truncate">{hit.auteur}</p>
                          )}
                        </div>

                        <div className="flex items-center gap-2 shrink-0">
                          <span className="text-xs text-gray-400">
                            {hit.nb_exemplaires} ex.
                          </span>
                          <button
                            onClick={() => toggleExpanded(hit.id)}
                            className="text-xs text-primary hover:underline"
                          >
                            {expanded ? 'Masquer' : 'Voir les exemplaires'}
                          </button>
                        </div>
                      </div>

                      {/* Exemplaires expanded */}
                      {expanded && (
                        <div className="border-t border-gray-100 bg-gray-50/50">
                          {hit.exemplaires.length === 0 ? (
                            <div className="px-5 py-4 text-sm text-gray-400 text-center">
                              Aucun exemplaire
                            </div>
                          ) : (
                            <ExemplairesTable exemplaires={hit.exemplaires} isSelected={isSelected} toggle={toggle} />
                          )}

                          {/* Select all exemplaires of this notice */}
                          {hit.exemplaires.length > 0 && (
                            <div className="px-5 py-2 border-t border-gray-100 flex items-center gap-3">
                              <button
                                onClick={() => toggleAll(hit.exemplaires.map(e => e.id))}
                                className="text-xs text-primary hover:underline"
                              >
                                {hit.exemplaires.every(e => isSelected(e.id))
                                  ? 'Tout deselectioner'
                                  : `Selectionner les ${hit.exemplaires.length} exemplaires`}
                              </button>
                            </div>
                          )}
                        </div>
                      )}
                    </div>
                  )
                })}
              </div>

              {/* Pagination */}
              {totalPages > 1 && (
                <div className="flex items-center justify-center gap-2 mt-8">
                  <button
                    onClick={() => setPage(p => Math.max(1, p - 1))}
                    disabled={page === 1}
                    className="px-3 py-1.5 text-sm border border-gray-200 rounded-lg disabled:opacity-40 hover:border-primary hover:text-primary"
                  >
                    Precedent
                  </button>
                  <span className="text-sm text-gray-500">Page {page} / {totalPages}</span>
                  <button
                    onClick={() => setPage(p => Math.min(totalPages, p + 1))}
                    disabled={page === totalPages}
                    className="px-3 py-1.5 text-sm border border-gray-200 rounded-lg disabled:opacity-40 hover:border-primary hover:text-primary"
                  >
                    Suivant
                  </button>
                </div>
              )}
            </>
          ) : null}
        </div>
      </div>

      <PanierBar typeEntite="exemplaire" />
    </div>
  )
}
