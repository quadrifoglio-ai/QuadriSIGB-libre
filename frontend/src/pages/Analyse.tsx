import { useState, useMemo, useRef, useEffect } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { BarChart3, RefreshCw, Download, X, Filter, Search, Save, FolderOpen, Plus, Trash2, ChevronDown, ChevronRight, CalendarRange } from 'lucide-react'
import { clsx } from 'clsx'
import { demander } from '../lib/dialogue'

type Row = Record<string, unknown>
type Dataset = { count: number; columns: string[]; data: Row[] }
type Filters = Record<string, Set<string>>
type Period = { label: string; du: string; au: string }

/* ── Labels & Thèmes ─────────────────────────────────────────── */
const LABELS: Record<string, string> = {
  date_pret: 'Date prêt', date_retour_prevue: 'Retour prévu', date_retour_effective: 'Retour effectif', date_retour: 'Date retour',
  statut_pret: 'Statut prêt', nb_prolongations: 'Prolongations',
  mois: 'Mois', annee: 'Année', trimestre: 'Trimestre', jour_semaine: 'Jour', heure_pret: 'Heure',
  mois_creation: 'Mois création', annee_creation: 'Année création',
  mois_inscription: 'Mois inscr.', annee_inscription: 'Année inscr.',
  en_retard: 'En retard', duree_pret_jours: 'Durée (j)',
  section: 'Section', type_doc: 'Type doc', cote: 'Cote', localisation: 'Localisation',
  statut_exemplaire: 'Statut ex.', pretable: 'Prêtable', reservable: 'Réservable', debut_cote: 'Début de cote', fonds: 'Fonds', prix: 'Prix', annee_acquisition: 'Année acq.',
  date_acquisition: 'Date acq.',
  titre: 'Titre', auteur: 'Auteur', editeur: 'Éditeur', date_publication: 'Date pub.',
  collection_editoriale: 'Collection éd.', sujet_principal: 'Sujet', langue: 'Langue',
  type_usager: 'Type usager', tranche_age: 'Tranche d\'âge', public_cible: 'Public',
  ville_usager: 'Ville', cp_usager: 'Code postal', ville: 'Ville', code_postal: 'Code postal',
  statut_usager: 'Statut usager', statut_abo: 'Statut abo.',
  type_abonnement: 'Type abo.', site_pret: 'Site prêt', site_exemplaire: 'Site ex.',
  categorie_population: 'Catégorie de population', composante: 'Composante',
  niveau_etude: 'Niveau d\'étude', diplome: 'Diplôme préparé', pret_anonymise: 'Prêt anonymisé',
  site: 'Site', site_resa: 'Site résa', site_inscription: 'Site inscr.',
  type_notice: 'Type notice', nb_exemplaires: 'Nb exemplaires',
  statut_resa: 'Statut résa', date_resa: 'Date résa', date_inscription: 'Date inscr.',
  actif: 'Actif', solde_portefeuille: 'Solde',
  _periode: 'Période',
}

const THEMES: { label: string; keys: string[] }[] = [
  { label: 'Temps', keys: ['annee', 'trimestre', 'mois', 'jour_semaine', 'heure_pret', 'mois_creation', 'annee_creation', 'mois_inscription', 'annee_inscription', '_periode'] },
  { label: 'Document', keys: ['section', 'type_doc', 'type_notice', 'localisation', 'cote', 'debut_cote', 'fonds', 'pretable', 'reservable', 'statut_exemplaire', 'annee_acquisition', 'nb_exemplaires'] },
  { label: 'Bibliographie', keys: ['titre', 'auteur', 'editeur', 'collection_editoriale', 'sujet_principal', 'langue', 'date_publication'] },
  { label: 'Usager', keys: ['type_usager', 'tranche_age', 'public_cible', 'type_abonnement', 'statut_usager', 'statut_abo', 'actif'] },
  // Relevées sur la ligne de prêt à la transaction : elles restent mesurables
  // après l'anonymisation, là où les dimensions tirées du compte s'éteignent.
  { label: 'Population', keys: ['categorie_population', 'composante', 'niveau_etude', 'diplome'] },
  { label: 'Géographie', keys: ['ville_usager', 'cp_usager', 'ville', 'code_postal'] },
  { label: 'Site', keys: ['site_pret', 'site_exemplaire', 'site', 'site_resa', 'site_inscription'] },
  { label: 'Prêt', keys: ['statut_pret', 'en_retard', 'duree_pret_jours', 'nb_prolongations', 'date_pret', 'date_retour', 'date_retour_prevue', 'date_retour_effective', 'pret_anonymise'] },
  { label: 'Valeur', keys: ['prix', 'solde_portefeuille'] },
  { label: 'Réservation', keys: ['statut_resa', 'date_resa'] },
]

function label(col: string) { return LABELS[col] || col }

type Agg = 'count' | 'sum' | 'avg' | 'min' | 'max' | 'count_distinct'
const AGG_LABELS: Record<Agg, string> = {
  count: 'Nombre', sum: 'Somme', avg: 'Moyenne', min: 'Min', max: 'Max', count_distinct: 'Valeurs uniques',
}

const MEASURES = [
  { key: 'prets', label: 'Prêts' }, { key: 'retours', label: 'Retours' },
  { key: 'exemplaires', label: 'Exemplaires' }, { key: 'notices', label: 'Notices' },
  { key: 'reservations', label: 'Réservations' }, { key: 'usagers', label: 'Usagers' },
]

/* ── Aggregation & Pivot ──────────────────────────────────────── */
function aggregate(values: unknown[], agg: Agg): number | string {
  const nums = values.map(Number).filter(n => !isNaN(n))
  if (agg === 'count') return values.length
  if (agg === 'count_distinct') return new Set(values.map(String)).size
  if (nums.length === 0) return 0
  if (agg === 'sum') return Math.round(nums.reduce((a, b) => a + b, 0) * 100) / 100
  if (agg === 'avg') return Math.round(nums.reduce((a, b) => a + b, 0) / nums.length * 100) / 100
  if (agg === 'min') return Math.min(...nums)
  if (agg === 'max') return Math.max(...nums)
  return 0
}

function buildPivot(data: Row[], rowField: string, colField: string, valField: string, agg: Agg) {
  const rowVals = new Set<string>()
  const colVals = new Set<string>()
  const cells: Record<string, unknown[]> = {}
  for (const row of data) {
    const r = String(row[rowField] ?? '(vide)')
    const c = String(row[colField] ?? '(vide)')
    rowVals.add(r); colVals.add(c)
    const key = `${r}\0${c}`
    if (!cells[key]) cells[key] = []
    cells[key].push(row[valField])
  }
  const rows = [...rowVals].sort(), cols = [...colVals].sort()
  const matrix: (number | string)[][] = [], rowTotals: (number | string)[] = []
  const colAccum: unknown[][] = cols.map(() => [])
  for (const r of rows) {
    const rowAccum: unknown[] = [], line: (number | string)[] = []
    for (let ci = 0; ci < cols.length; ci++) {
      const vals = cells[`${r}\0${cols[ci]}`] || []
      line.push(aggregate(vals, agg)); rowAccum.push(...vals); colAccum[ci].push(...vals)
    }
    matrix.push(line); rowTotals.push(aggregate(rowAccum, agg))
  }
  return { rows, cols, matrix, rowTotals, colTotals: colAccum.map(v => aggregate(v, agg)), grandTotal: aggregate(data.map(r => r[valField]), agg) }
}

function formatCell(v: number | string): string {
  if (typeof v === 'number') return Number.isInteger(v) ? v.toLocaleString('fr-FR') : v.toLocaleString('fr-FR', { maximumFractionDigits: 2 })
  return String(v)
}

function heatColor(v: number | string, max: number): string {
  if (typeof v !== 'number' || max === 0) return ''
  const ratio = v / max
  return ratio < 0.01 ? '' : `rgba(79, 70, 229, ${Math.min(0.7, ratio * 0.8)})`
}

/* ── Filter Popup ─────────────────────────────────────────────── */
function FilterPopup({ field, data, selected, onApply, onClose }: {
  field: string; data: Row[]; selected: Set<string> | undefined
  onApply: (field: string, values: Set<string> | null) => void; onClose: () => void
}) {
  const ref = useRef<HTMLDivElement>(null)
  const [search, setSearch] = useState('')
  const [checked, setChecked] = useState<Set<string>>(() => selected ? new Set(selected) : new Set())
  const [mode, setMode] = useState<'include' | 'all'>(() => selected ? 'include' : 'all')
  const valuesWithCounts = useMemo(() => {
    const counts: Record<string, number> = {}
    for (const row of data) { const v = String(row[field] ?? '(vide)'); counts[v] = (counts[v] || 0) + 1 }
    return Object.entries(counts).sort((a, b) => b[1] - a[1])
  }, [data, field])
  const filtered = search ? valuesWithCounts.filter(([v]) => v.toLowerCase().includes(search.toLowerCase())) : valuesWithCounts
  useEffect(() => {
    const h = (e: MouseEvent) => { if (ref.current && !ref.current.contains(e.target as Node)) onClose() }
    document.addEventListener('mousedown', h); return () => document.removeEventListener('mousedown', h)
  }, [onClose])
  const toggleVal = (v: string) => { const n = new Set(checked); if (n.has(v)) n.delete(v); else n.add(v); setChecked(n); setMode('include') }
  const apply = () => { if (mode === 'all' || checked.size === 0) onApply(field, null); else onApply(field, checked) }

  return (
    <div ref={ref} className="absolute left-full top-0 ml-1 z-50 bg-white rounded-xl border border-gray-200 shadow-xl w-64" onClick={e => e.stopPropagation()}>
      <div className="p-3 border-b border-gray-100">
        <p className="text-xs font-semibold text-gray-700 mb-2">Filtrer : {label(field)}</p>
        <div className="relative">
          <Search size={12} className="absolute left-2 top-1/2 -translate-y-1/2 text-gray-300" />
          <input value={search} onChange={e => setSearch(e.target.value)} placeholder="Chercher…"
            className="w-full pl-7 pr-2 py-1.5 text-xs border border-gray-200 rounded-lg focus:outline-none focus:border-primary" autoFocus />
        </div>
        <div className="flex gap-2 mt-2">
          <button onClick={() => { setChecked(new Set()); setMode('all') }} className="text-[10px] text-primary hover:underline">Tout</button>
          <button onClick={() => { setChecked(new Set()); setMode('include') }} className="text-[10px] text-primary hover:underline">Aucun</button>
        </div>
      </div>
      <div className="max-h-52 overflow-auto p-2 space-y-0.5">
        {filtered.map(([v, count]) => (
          <label key={v} className="flex items-center gap-2 px-2 py-1 rounded hover:bg-gray-50 cursor-pointer">
            <input type="checkbox" checked={mode === 'all' || checked.has(v)}
              onChange={() => { if (mode === 'all') { setMode('include'); setChecked(new Set([v])) } else toggleVal(v) }}
              className="rounded border-gray-300 text-primary focus:ring-primary w-3 h-3" />
            <span className="flex-1 text-xs text-gray-700 truncate">{v}</span>
            <span className="text-[10px] text-gray-400">{count}</span>
          </label>
        ))}
      </div>
      <div className="p-2 border-t border-gray-100 flex justify-end gap-2">
        <button onClick={onClose} className="text-xs text-gray-400 px-2 py-1">Annuler</button>
        <button onClick={apply} className="text-xs bg-primary text-white px-3 py-1 rounded-lg font-medium">Appliquer</button>
      </div>
    </div>
  )
}

/* ── Dimension Row ────────────────────────────────────────────── */
function DimRow({ col, isRow, isCol, hasFilter, filterCount, onFilter, onRow, onCol, filterPopup, dataset, filters, onFilterApply, onFilterClose }: {
  col: string; isRow: boolean; isCol: boolean; hasFilter: boolean; filterCount: number
  onFilter: () => void; onRow: () => void; onCol: () => void
  filterPopup: boolean; dataset: Dataset | undefined; filters: Filters
  onFilterApply: (f: string, v: Set<string> | null) => void; onFilterClose: () => void
}) {
  return (
    <div className={clsx('relative flex items-center gap-0.5 group py-0.5 rounded px-1 -mx-1', isRow && 'bg-blue-50', isCol && 'bg-amber-50')}>
      {isRow ? <span className="text-[9px] font-bold text-blue-500 w-3 shrink-0">L</span>
        : isCol ? <span className="text-[9px] font-bold text-amber-500 w-3 shrink-0">C</span>
        : <span className="w-3 shrink-0" />}
      <span className={clsx('flex-1 text-xs truncate', isRow ? 'text-blue-700 font-medium' : isCol ? 'text-amber-700 font-medium' : 'text-gray-600')}>{label(col)}</span>
      {hasFilter && <span className="text-[9px] bg-green-100 text-green-700 px-1 rounded-full font-medium">{filterCount}</span>}
      <button onClick={onFilter} title="Filtrer" className={clsx('text-[10px] px-1 py-0.5 rounded transition-opacity', hasFilter ? 'text-green-600 opacity-100' : 'opacity-0 group-hover:opacity-100 text-gray-400 hover:text-primary')}><Filter size={10} /></button>
      <button onClick={onRow} title="Lignes" className={clsx('text-[10px] font-bold px-1 py-0.5 rounded transition-opacity', isRow ? 'bg-blue-200 text-blue-700 opacity-100' : 'opacity-0 group-hover:opacity-100 bg-blue-50 text-blue-600 hover:bg-blue-100')}>L</button>
      <button onClick={onCol} title="Colonnes" className={clsx('text-[10px] font-bold px-1 py-0.5 rounded transition-opacity', isCol ? 'bg-amber-200 text-amber-700 opacity-100' : 'opacity-0 group-hover:opacity-100 bg-amber-50 text-amber-600 hover:bg-amber-100')}>C</button>
      {filterPopup && dataset && <FilterPopup field={col} data={dataset.data} selected={filters[col]} onApply={onFilterApply} onClose={onFilterClose} />}
    </div>
  )
}

/* ── Main ─────────────────────────────────────────────────────── */
export default function Analyse() {
  const qc = useQueryClient()
  const [measure, setMeasure] = useState('prets')
  const [periods, setPeriods] = useState<Period[]>([])
  const [rowField, setRowField] = useState<string>('section')
  const [colField, setColField] = useState<string>('type_doc')
  const [valField, setValField] = useState<string>('titre')
  const [agg, setAgg] = useState<Agg>('count')
  const [showHeatmap, setShowHeatmap] = useState(true)
  const [filters, setFilters] = useState<Filters>({})
  const [filterPopup, setFilterPopup] = useState<string | null>(null)
  const [collapsedThemes, setCollapsedThemes] = useState<Record<string, boolean>>({})

  // Rapports
  const [showRapports, setShowRapports] = useState(false)
  const [rapportTitre, setRapportTitre] = useState('')
  const [rapportComment, setRapportComment] = useState('')
  const [showSave, setShowSave] = useState(false)

  // Single period (no comparaison)
  const [du, setDu] = useState('')
  const [au, setAu] = useState('')
  const [showPeriods, setShowPeriods] = useState(false)

  const hasPeriods = periods.length >= 2

  // Fetch data : if comparing periods, fetch each and merge with _periode tag
  const periodsKey = hasPeriods ? JSON.stringify(periods) : `${du}|${au}`
  const { data: dataset, isLoading, isFetching } = useQuery<Dataset>({
    queryKey: ['analyse-dataset', measure, periodsKey],
    queryFn: async () => {
      if (hasPeriods) {
        const results = await Promise.all(periods.map(p =>
          axios.get('/api/analyse/dataset', { params: { measure, du: p.du || undefined, au: p.au || undefined } }).then(r => r.data as Dataset)
        ))
        const allData: Row[] = []
        let columns: string[] = []
        for (let i = 0; i < results.length; i++) {
          if (i === 0) columns = ['_periode', ...results[i].columns]
          for (const row of results[i].data) allData.push({ ...row, _periode: periods[i].label })
        }
        return { count: allData.length, columns, data: allData }
      }
      return axios.get('/api/analyse/dataset', { params: { measure, du: du || undefined, au: au || undefined } }).then(r => r.data)
    },
    staleTime: 5 * 60 * 1000,
  })

  // Reset filters on measure change
  const prevMeasure = useRef(measure)
  useEffect(() => { if (prevMeasure.current !== measure) { setFilters({}); prevMeasure.current = measure } }, [measure])

  const filteredData = useMemo(() => {
    if (!dataset) return []
    let rows = dataset.data
    for (const [f, vals] of Object.entries(filters)) rows = rows.filter(r => vals.has(String(r[f] ?? '(vide)')))
    return rows
  }, [dataset, filters])

  const pivot = useMemo(() => {
    if (!filteredData.length || !rowField || !colField) return null
    return buildPivot(filteredData, rowField, colField, valField, agg)
  }, [filteredData, rowField, colField, valField, agg])

  const maxVal = useMemo(() => {
    if (!pivot) return 0
    let m = 0; for (const line of pivot.matrix) for (const v of line) if (typeof v === 'number' && v > m) m = v; return m
  }, [pivot])

  // All fields, organized by theme
  const fieldSet = useMemo(() => new Set(dataset?.columns ?? []), [dataset])

  const themedFields = useMemo(() => {
    const used = new Set<string>()
    const result: { label: string; fields: string[] }[] = []
    for (const theme of THEMES) {
      const fields = theme.keys.filter(k => fieldSet.has(k))
      fields.forEach(k => used.add(k))
      if (fields.length > 0) result.push({ label: theme.label, fields })
    }
    // Orphans
    const orphans = [...fieldSet].filter(k => !used.has(k))
    if (orphans.length > 0) result.push({ label: 'Autre', fields: orphans })
    return result
  }, [fieldSet])

  const setField = (target: 'row' | 'col', col: string) => {
    if (target === 'row') { if (col === colField) setColField(rowField); setRowField(col) }
    else { if (col === rowField) setRowField(colField); setColField(col) }
  }
  const handleFilterApply = (field: string, values: Set<string> | null) => {
    setFilters(prev => { const n = { ...prev }; if (!values) delete n[field]; else n[field] = values; return n }); setFilterPopup(null)
  }
  const removeFilter = (field: string) => setFilters(prev => { const n = { ...prev }; delete n[field]; return n })

  // Rapports CRUD
  const { data: rapports = [] } = useQuery<{ id: number; titre: string; commentaire?: string; auteur?: string; updated_at: string }[]>({
    queryKey: ['analyse-rapports'],
    queryFn: () => axios.get('/api/analyse/rapports').then(r => r.data),
    enabled: showRapports,
  })

  const getConfig = () => ({
    measure, du, au, rowField, colField, valField, agg, showHeatmap, periods,
    filters: Object.fromEntries(Object.entries(filters).map(([k, v]) => [k, [...v]])),
  })

  const loadConfig = (cfg: Record<string, unknown>) => {
    if (cfg.measure) setMeasure(cfg.measure as string)
    if (cfg.du !== undefined) setDu(cfg.du as string)
    if (cfg.au !== undefined) setAu(cfg.au as string)
    if (cfg.rowField) setRowField(cfg.rowField as string)
    if (cfg.colField) setColField(cfg.colField as string)
    if (cfg.valField) setValField(cfg.valField as string)
    if (cfg.agg) setAgg(cfg.agg as Agg)
    if (cfg.showHeatmap !== undefined) setShowHeatmap(cfg.showHeatmap as boolean)
    if (cfg.periods) setPeriods(cfg.periods as Period[])
    if (cfg.filters) {
      const f: Filters = {}
      for (const [k, v] of Object.entries(cfg.filters as Record<string, string[]>)) f[k] = new Set(v)
      setFilters(f)
    }
  }

  const saveMut = useMutation({
    mutationFn: (body: { titre: string; commentaire?: string; config: object }) =>
      axios.post('/api/analyse/rapports', body),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['analyse-rapports'] }); setShowSave(false); setRapportTitre(''); setRapportComment('') },
  })

  const deleteMut = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/analyse/rapports/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['analyse-rapports'] }),
  })

  const loadRapport = async (id: number) => {
    const res = await axios.get(`/api/analyse/rapports/${id}`)
    loadConfig(res.data.config)
    setRapportTitre(res.data.titre)
    setRapportComment(res.data.commentaire || '')
    setShowRapports(false)
  }

  const handleExportCsv = () => {
    if (!pivot) return
    const header = ['', ...pivot.cols, 'Total'].join(';')
    const lines = pivot.rows.map((r, i) => [r, ...pivot.matrix[i].map(formatCell), formatCell(pivot.rowTotals[i])].join(';'))
    lines.push(['Total', ...pivot.colTotals.map(formatCell), formatCell(pivot.grandTotal)].join(';'))
    const blob = new Blob(['\ufeff' + [header, ...lines].join('\n')], { type: 'text/csv;charset=utf-8;' })
    const a = document.createElement('a'); a.href = URL.createObjectURL(blob)
    a.download = `analyse_${rowField}_x_${colField}_${new Date().toISOString().slice(0, 10)}.csv`
    a.click(); URL.revokeObjectURL(a.href)
  }

  // Periods management
  const addPeriod = () => setPeriods(p => [...p, { label: `P${p.length + 1}`, du: '', au: '' }])
  const removePeriod = (i: number) => setPeriods(p => p.filter((_, j) => j !== i))
  const updatePeriod = (i: number, field: keyof Period, val: string) =>
    setPeriods(p => p.map((pp, j) => j === i ? { ...pp, [field]: val } : pp))

  const activeFilterCount = Object.keys(filters).length

  return (
    <div className="flex h-full bg-surface">
      {/* ── Sidebar ──────────────────────────────────────── */}
      <aside className="w-56 bg-white border-r border-gray-100 overflow-auto p-3 shrink-0">
        {themedFields.map(theme => {
          const collapsed = collapsedThemes[theme.label]
          return (
            <div key={theme.label} className="mb-2">
              <button onClick={() => setCollapsedThemes(c => ({ ...c, [theme.label]: !c[theme.label] }))}
                className="flex items-center gap-1 w-full text-left mb-1">
                {collapsed ? <ChevronRight size={11} className="text-gray-400" /> : <ChevronDown size={11} className="text-gray-400" />}
                <span className="text-[10px] font-semibold text-gray-400 uppercase tracking-wider">{theme.label}</span>
              </button>
              {!collapsed && theme.fields.map(col => (
                <DimRow key={col} col={col} isRow={col === rowField} isCol={col === colField}
                  hasFilter={!!filters[col]} filterCount={filters[col]?.size ?? 0}
                  onFilter={() => setFilterPopup(filterPopup === col ? null : col)}
                  onRow={() => setField('row', col)} onCol={() => setField('col', col)}
                  filterPopup={filterPopup === col} dataset={dataset} filters={filters}
                  onFilterApply={handleFilterApply} onFilterClose={() => setFilterPopup(null)} />
              ))}
            </div>
          )
        })}
      </aside>

      {/* ── Main zone ────────────────────────────────────── */}
      <div className="flex-1 overflow-auto flex flex-col min-w-0">
        {/* Header */}
        <div className="px-6 pt-4 pb-3 bg-white border-b border-gray-100">
          <div className="flex items-center gap-3 flex-wrap">
            <h1 className="text-lg font-bold text-gray-900 flex items-center gap-2">
              <BarChart3 size={18} className="text-primary" /> Analyse croisée
            </h1>
            <div className="flex items-center gap-1">
              {MEASURES.map(m => (
                <button key={m.key} onClick={() => setMeasure(m.key)}
                  className={clsx('text-xs px-2 py-1 rounded-lg font-medium transition-colors',
                    measure === m.key ? 'bg-primary text-white' : 'text-gray-500 border border-gray-200 hover:bg-gray-50')}>
                  {m.label}
                </button>
              ))}
            </div>
            {isFetching && <RefreshCw size={13} className="animate-spin text-gray-300" />}
            <div className="ml-auto flex items-center gap-2">
              <button onClick={() => { setShowRapports(true) }}
                className="flex items-center gap-1 text-xs text-gray-500 border border-gray-200 rounded-lg px-2 py-1.5 hover:bg-gray-50">
                <FolderOpen size={12} /> Rapports
              </button>
              <button onClick={() => setShowSave(true)}
                className="flex items-center gap-1 text-xs text-primary border border-primary/30 rounded-lg px-2 py-1.5 hover:bg-primary/5">
                <Save size={12} /> Sauvegarder
              </button>
            </div>
          </div>

          {/* Période / Comparaison */}
          <div className="flex items-center gap-3 mt-2 flex-wrap">
            {!showPeriods ? (
              <>
                <span className="text-xs text-gray-400">Du</span>
                <input type="date" value={du} onChange={e => setDu(e.target.value)} className="text-xs border border-gray-200 rounded-md px-2 py-1 bg-white" />
                <span className="text-xs text-gray-400">au</span>
                <input type="date" value={au} onChange={e => setAu(e.target.value)} className="text-xs border border-gray-200 rounded-md px-2 py-1 bg-white" />
                {(du || au) && <button onClick={() => { setDu(''); setAu('') }}><X size={12} className="text-red-400" /></button>}
                <button onClick={() => { setShowPeriods(true); if (periods.length < 2) setPeriods([{ label: 'Période 1', du, au }, { label: 'Période 2', du: '', au: '' }]) }}
                  className="flex items-center gap-1 text-xs text-gray-400 hover:text-primary ml-1">
                  <CalendarRange size={12} /> Comparer des périodes
                </button>
              </>
            ) : (
              <div className="flex-1">
                <div className="flex items-center gap-2 mb-1">
                  <CalendarRange size={12} className="text-primary" />
                  <span className="text-xs font-semibold text-primary">Périodes comparées</span>
                  <button onClick={addPeriod} className="text-xs text-gray-400 hover:text-primary"><Plus size={12} /></button>
                  <button onClick={() => { setShowPeriods(false); setPeriods([]) }} className="text-xs text-red-400 hover:text-red-600 ml-auto">Annuler comparaison</button>
                </div>
                <div className="flex flex-wrap gap-2">
                  {periods.map((p, i) => (
                    <div key={i} className="flex items-center gap-1 bg-gray-50 rounded-lg px-2 py-1">
                      <input value={p.label} onChange={e => updatePeriod(i, 'label', e.target.value)}
                        className="text-xs font-medium w-20 bg-transparent border-b border-gray-300 focus:border-primary focus:outline-none" />
                      <input type="date" value={p.du} onChange={e => updatePeriod(i, 'du', e.target.value)} className="text-xs border border-gray-200 rounded px-1 py-0.5" />
                      <span className="text-xs text-gray-300">→</span>
                      <input type="date" value={p.au} onChange={e => updatePeriod(i, 'au', e.target.value)} className="text-xs border border-gray-200 rounded px-1 py-0.5" />
                      {periods.length > 2 && <button onClick={() => removePeriod(i)}><X size={10} className="text-red-300 hover:text-red-500" /></button>}
                    </div>
                  ))}
                </div>
                {hasPeriods && <p className="text-[10px] text-gray-400 mt-1">Utilisez la dimension « Période » en lignes ou colonnes pour comparer.</p>}
              </div>
            )}
            <span className="text-xs text-gray-400 ml-auto">
              {dataset && <>{filteredData.length.toLocaleString('fr-FR')}{filteredData.length < dataset.count ? <> / {dataset.count.toLocaleString('fr-FR')}</> : ''} {MEASURES.find(m => m.key === measure)?.label.toLowerCase()}</>}
            </span>
          </div>
        </div>

        {/* Config row */}
        <div className="px-6 py-2 bg-white border-b border-gray-50 flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-1.5">
            <span className="text-xs text-blue-500 font-semibold">↕ Lignes</span>
            {rowField ? <span className="text-xs px-2 py-0.5 rounded-md bg-blue-50 border border-blue-200 text-blue-700 font-medium inline-flex items-center gap-1">{label(rowField)} <button onClick={() => setRowField('')}><X size={10} /></button></span>
              : <span className="text-xs text-gray-300 italic">← L</span>}
          </div>
          <button onClick={() => { const t = rowField; setRowField(colField); setColField(t) }} className="text-xs text-gray-400 hover:text-primary font-bold">⇄</button>
          <div className="flex items-center gap-1.5">
            <span className="text-xs text-amber-500 font-semibold">↔ Colonnes</span>
            {colField ? <span className="text-xs px-2 py-0.5 rounded-md bg-amber-50 border border-amber-200 text-amber-700 font-medium inline-flex items-center gap-1">{label(colField)} <button onClick={() => setColField('')}><X size={10} /></button></span>
              : <span className="text-xs text-gray-300 italic">← C</span>}
          </div>
          <span className="text-gray-200">|</span>
          <select value={agg} onChange={e => setAgg(e.target.value as Agg)} className="text-xs border border-gray-200 rounded-md px-2 py-1 bg-white">
            {Object.entries(AGG_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
          </select>
          {(agg === 'sum' || agg === 'avg' || agg === 'min' || agg === 'max') && (
            <select value={valField} onChange={e => setValField(e.target.value)} className="text-xs border border-gray-200 rounded-md px-2 py-1 bg-white">
              {dataset?.columns.map(c => <option key={c} value={c}>{label(c)}</option>)}
            </select>
          )}
          <div className="ml-auto flex items-center gap-2">
            <label className="flex items-center gap-1 text-xs text-gray-500 cursor-pointer">
              <input type="checkbox" checked={showHeatmap} onChange={e => setShowHeatmap(e.target.checked)} className="rounded border-gray-300 text-primary focus:ring-primary" /> Heatmap
            </label>
            <button onClick={handleExportCsv} disabled={!pivot} className="flex items-center gap-1 text-xs text-gray-500 border border-gray-200 rounded-lg px-2 py-1.5 hover:bg-gray-50 disabled:opacity-40">
              <Download size={12} /> CSV
            </button>
          </div>
        </div>

        {/* Active filters */}
        {activeFilterCount > 0 && (
          <div className="px-6 py-2 bg-green-50/50 border-b border-green-100 flex flex-wrap items-center gap-2">
            <Filter size={12} className="text-green-600" />
            {Object.entries(filters).map(([f, vals]) => (
              <span key={f} className="inline-flex items-center gap-1 text-xs bg-white border border-green-200 text-green-700 px-2 py-0.5 rounded-full">
                {label(f)} = {vals.size <= 3 ? [...vals].join(', ') : `${vals.size} val.`}
                <button onClick={() => removeFilter(f)}><X size={10} /></button>
              </span>
            ))}
            <button onClick={() => setFilters({})} className="text-xs text-red-400 hover:text-red-600 ml-1">Effacer</button>
          </div>
        )}

        {/* Pivot table */}
        <div className="flex-1 overflow-auto p-4">
          {isLoading ? (
            <div className="flex items-center justify-center h-64"><RefreshCw size={24} className="animate-spin text-primary" /></div>
          ) : !pivot || !rowField || !colField ? (
            <div className="text-center text-gray-300 py-20 text-sm">Sélectionnez une dimension en lignes et une en colonnes.</div>
          ) : (
            <div className="overflow-auto rounded-lg border border-gray-200 bg-white">
              <table className="text-xs border-collapse w-full">
                <thead>
                  <tr>
                    <th className="sticky left-0 z-20 bg-gray-100 border-b border-r border-gray-200 px-3 py-2 text-left font-semibold text-gray-600 min-w-[140px]">
                      {label(rowField)} ╲ {label(colField)}
                    </th>
                    {pivot.cols.map(c => <th key={c} className="bg-gray-50 border-b border-r border-gray-200 px-2 py-2 text-center font-medium text-gray-600 whitespace-nowrap">{c}</th>)}
                    <th className="bg-gray-100 border-b border-gray-200 px-2 py-2 text-center font-bold text-gray-700">Total</th>
                  </tr>
                </thead>
                <tbody>
                  {pivot.rows.map((r, ri) => (
                    <tr key={r} className="hover:bg-blue-50/30">
                      <td className="sticky left-0 z-10 bg-white border-b border-r border-gray-200 px-3 py-1.5 font-medium text-gray-700 whitespace-nowrap">{r}</td>
                      {pivot.matrix[ri].map((v, ci) => (
                        <td key={ci} className="border-b border-r border-gray-100 px-2 py-1.5 text-right tabular-nums text-gray-700"
                          style={showHeatmap ? { backgroundColor: heatColor(v, maxVal), color: typeof v === 'number' && v / maxVal > 0.5 ? 'white' : undefined } : undefined}>
                          {formatCell(v)}
                        </td>
                      ))}
                      <td className="border-b border-gray-200 px-2 py-1.5 text-right tabular-nums font-semibold text-gray-800 bg-gray-50">{formatCell(pivot.rowTotals[ri])}</td>
                    </tr>
                  ))}
                  <tr className="bg-gray-50">
                    <td className="sticky left-0 z-10 bg-gray-100 border-r border-gray-200 px-3 py-2 font-bold text-gray-700">Total</td>
                    {pivot.colTotals.map((v, ci) => <td key={ci} className="border-r border-gray-200 px-2 py-2 text-right tabular-nums font-semibold text-gray-800">{formatCell(v)}</td>)}
                    <td className="px-2 py-2 text-right tabular-nums font-bold text-gray-900">{formatCell(pivot.grandTotal)}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      {/* ── Modal Sauvegarder ────────────────────────────── */}
      {showSave && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-2xl shadow-xl w-full max-w-md p-5">
            <h2 className="text-sm font-semibold text-gray-900 mb-3">Sauvegarder le rapport</h2>
            <input value={rapportTitre} onChange={e => setRapportTitre(e.target.value)} placeholder="Titre du rapport"
              className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2 mb-2 focus:outline-none focus:border-primary" autoFocus />
            <textarea value={rapportComment} onChange={e => setRapportComment(e.target.value)} placeholder="Commentaires, notes d'interprétation…"
              rows={3} className="w-full text-sm border border-gray-200 rounded-lg px-3 py-2 mb-3 focus:outline-none focus:border-primary" />
            <div className="flex gap-2 justify-end">
              <button onClick={() => setShowSave(false)} className="px-4 py-2 text-sm text-gray-500">Annuler</button>
              <button onClick={() => saveMut.mutate({ titre: rapportTitre, commentaire: rapportComment || undefined, config: getConfig() })}
                disabled={!rapportTitre.trim() || saveMut.isPending}
                className="px-4 py-2 bg-primary text-white text-sm font-medium rounded-lg disabled:opacity-50">
                {saveMut.isPending ? 'Enregistrement…' : 'Enregistrer'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ── Modal Rapports ───────────────────────────────── */}
      {showRapports && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-2xl shadow-xl w-full max-w-lg">
            <div className="px-5 py-4 border-b border-gray-100 flex items-center justify-between">
              <h2 className="text-sm font-semibold text-gray-900">Rapports sauvegardés</h2>
              <button onClick={() => setShowRapports(false)}><X size={16} className="text-gray-400" /></button>
            </div>
            <div className="max-h-96 overflow-auto p-3 space-y-2">
              {rapports.length === 0 ? (
                <p className="text-sm text-gray-300 text-center py-8">Aucun rapport sauvegardé</p>
              ) : rapports.map(r => (
                <div key={r.id} className="flex items-start gap-3 p-3 rounded-lg border border-gray-100 hover:border-primary/30 hover:bg-primary/5 cursor-pointer transition-colors"
                  onClick={() => loadRapport(r.id)}>
                  <div className="flex-1 min-w-0">
                    <p className="text-sm font-medium text-gray-900">{r.titre}</p>
                    {r.commentaire && <p className="text-xs text-gray-400 mt-0.5 line-clamp-2">{r.commentaire}</p>}
                    <p className="text-[10px] text-gray-300 mt-1">{r.auteur} · {new Date(r.updated_at).toLocaleDateString('fr-FR')}</p>
                  </div>
                  <button onClick={async e => { e.stopPropagation(); if (await demander('Supprimer ce rapport ?')) deleteMut.mutate(r.id) }}
                    className="p-1 text-gray-300 hover:text-red-400"><Trash2 size={13} /></button>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
