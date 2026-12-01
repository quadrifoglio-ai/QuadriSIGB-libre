import { useState, useId } from 'react'
import { useQuery, useMutation } from '@tanstack/react-query'
import axios from 'axios'
import { clsx } from 'clsx'
import {
  BarChart3, Play, Download, Table2, BarChart, PieChart as PieIcon, TrendingUp, Plus, X,
  FileSpreadsheet, FileCode2, FileText } from 'lucide-react'
import {
  BarChart as ReBarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer,
  LineChart, Line, PieChart, Pie, Cell, Legend,
} from 'recharts'
import { useSite } from '../contexts/SiteContext'
import SortHeader from '../components/SortHeader'
import { useSort } from '../hooks/useSort'

const COLORS = ['#D2961F', '#2563eb', '#059669', '#d946ef', '#f97316', '#0891b2', '#dc2626', '#6366f1', '#84cc16', '#f43f5e']

type Visu = 'table' | 'bar' | 'line' | 'pie'

// Trois fichiers pour trois usages : le CSV s'ouvre partout, le tableur garde
// les mesures sous forme de nombres sommables, le XML alimente une chaîne de
// traitement ou un rapport monté ailleurs.
const FORMATS_EXPORT = [
  { cle: 'csv', libelle: 'CSV', Icone: Download },
  { cle: 'xlsx', libelle: 'Tableur', Icone: FileSpreadsheet },
  { cle: 'xml', libelle: 'XML', Icone: FileCode2 },
  { cle: 'docx', libelle: 'Word', Icone: FileText },
  { cle: 'odt', libelle: 'OpenDocument', Icone: FileText },
  { cle: 'pdf', libelle: 'PDF', Icone: FileText },
]

interface CatalogueMesure { key: string; label: string; has_date: boolean; dimensions: string[] }
interface CatalogueDimension { key: string; label: string }
interface QueryResult {
  mesure: string; mesure_label: string; dimensions: string[]
  dimension_labels: string[]; colonnes: string[]; donnees: Record<string, any>[]
  colonnes_mesure?: string[]
  nb_resultats: number
}

export default function StatsBuilder() {
  const uid = useId()
  const { sites } = useSite()
  const [mesure, setMesure] = useState('')
  const [dims, setDims] = useState<string[]>([])
  const [dateDebut, setDateDebut] = useState('')
  const [dateFin, setDateFin] = useState('')
  const [siteId, setSiteId] = useState('')
  const [visu, setVisu] = useState<Visu>('bar')
  const [result, setResult] = useState<QueryResult | null>(null)

  const { data: catalogue } = useQuery({
    queryKey: ['stats-catalogue'],
    queryFn: () => axios.get('/api/stats/catalogue').then(r => r.data),
  })

  const queryMut = useMutation({
    mutationFn: () => axios.post('/api/stats/query', {
      mesure, dimensions: dims,
      date_debut: dateDebut || undefined, date_fin: dateFin || undefined,
      site_id: siteId ? Number(siteId) : undefined,
    }),
    onSuccess: r => setResult(r.data),
  })

  const mesures: CatalogueMesure[] = catalogue?.mesures ?? []
  const dimensions: CatalogueDimension[] = catalogue?.dimensions ?? []
  const mesureMeta = mesures.find(m => m.key === mesure)

  // Seules les dimensions que la mesure sait croiser sont proposées. Une
  // dimension qui ne rendrait jamais de ligne vaut moins que son absence : elle
  // promet une analyse et renvoie une erreur.
  const dimensionsOffertes = mesureMeta
    ? dimensions.filter(d => mesureMeta.dimensions.includes(d.key))
    : []

  // Changer de mesure abandonne les regroupements qu'elle ne porte pas, plutôt
  // que de laisser à l'écran une sélection que le calcul refuserait.
  const choisirMesure = (cle: string) => {
    setMesure(cle)
    const offertes = mesures.find(m => m.key === cle)?.dimensions ?? []
    setDims(d => d.filter(x => offertes.includes(x)))
  }

  const addDim = (d: string) => { if (!dims.includes(d) && dims.length < 2) setDims([...dims, d]) }
  const removeDim = (d: string) => setDims(dims.filter(x => x !== d))

  // Les mesures s'alignent à droite et se comparent ; les dimensions rangent.
  const colonnesMesure = new Set(result?.colonnes_mesure ?? ['valeur'])

  // Le croisement affiché est rejoué côté serveur pour l'export : le fichier
  // porte donc exactement les critères visibles à l'écran, sans que le
  // navigateur ait à reformater les données lui-même.
  const telecharger = (formatDemande: string) => {
    axios.post(`/api/stats/query/${formatDemande}`, {
      mesure, dimensions: dims,
      date_debut: dateDebut || undefined, date_fin: dateFin || undefined,
      site_id: siteId ? Number(siteId) : undefined,
    }, { responseType: 'blob' }).then(r => {
      const url = URL.createObjectURL(r.data)
      const a = document.createElement('a')
      a.href = url; a.download = `stats_${mesure}.${formatDemande}`
      a.click(); URL.revokeObjectURL(url)
    })
  }

  // Données pour le chart
  const chartData = result?.donnees ?? []
  const dimKey = result?.dimension_labels?.[0] ?? 'dimension'
  const { sorted: sortedRows, sort, toggle: sortBy } = useSort<Record<string, any>>(chartData)

  return (
    <div className="p-8 max-w-6xl mx-auto">
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3">
          <BarChart3 size={24} className="text-primary" /> Statistiques à la demande
        </h1>
        <p className="text-sm text-gray-400 mt-1">Croisez librement les données du SIGB</p>
      </div>

      {/* Formulaire */}
      <div className="bg-white rounded-2xl shadow-card p-6 mb-6 space-y-4">
        <div className="grid grid-cols-2 gap-4">
          {/* Mesure */}
          <div>
            <label htmlFor={`${uid}-1`} className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2 block">Que mesurer ?</label>
            <select id={`${uid}-1`} value={mesure} onChange={e => choisirMesure(e.target.value)}
              className="w-full border border-gray-200 rounded-lg px-3 py-2.5 text-sm focus:outline-none focus:border-primary">
              <option value="">Choisir une mesure</option>
              {mesures.map(m => <option key={m.key} value={m.key}>{m.label}</option>)}
            </select>
          </div>

          {/* Dimensions */}
          <div role="group" aria-labelledby={`${uid}-regrouper`}>
            <span id={`${uid}-regrouper`} className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2 block">Regrouper par (max 2)</span>
            <div className="flex flex-wrap gap-2 mb-2">
              {dims.map(d => {
                const dm = dimensions.find(x => x.key === d)
                return (
                  <span key={d} className="inline-flex items-center gap-1 bg-primary/10 text-primary text-xs font-medium px-2.5 py-1 rounded-lg">
                    {dm?.label}
                    <button onClick={() => removeDim(d)} className="hover:text-red-500"><X size={11} /></button>
                  </span>
                )
              })}
            </div>
            <select value="" onChange={e => { if (e.target.value) addDim(e.target.value) }}
              disabled={dims.length >= 2 || !mesure}
              className="w-full border border-gray-200 rounded-lg px-3 py-2.5 text-sm focus:outline-none focus:border-primary disabled:opacity-40">
              <option value="">{mesure ? '+ Ajouter une dimension…' : 'Choisissez d\'abord une mesure'}</option>
              {dimensionsOffertes.filter(d => !dims.includes(d.key)).map(d => (
                <option key={d.key} value={d.key}>{d.label}</option>
              ))}
            </select>
          </div>
        </div>

        {/* Filtres */}
        <div className="grid grid-cols-3 gap-4">
          <div>
            <label htmlFor={`${uid}-2`} className="text-xs text-gray-500 mb-1 block">Date début</label>
            <input id={`${uid}-2`} type="date" value={dateDebut} onChange={e => setDateDebut(e.target.value)}
              disabled={!mesureMeta?.has_date}
              className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary disabled:opacity-30" />
          </div>
          <div>
            <label htmlFor={`${uid}-3`} className="text-xs text-gray-500 mb-1 block">Date fin</label>
            <input id={`${uid}-3`} type="date" value={dateFin} onChange={e => setDateFin(e.target.value)}
              disabled={!mesureMeta?.has_date}
              className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary disabled:opacity-30" />
          </div>
          <div>
            <label htmlFor={`${uid}-4`} className="text-xs text-gray-500 mb-1 block">Site</label>
            <select id={`${uid}-4`} value={siteId} onChange={e => setSiteId(e.target.value)}
              className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm">
              <option value="">Tous les sites</option>
              {sites.map((s: any) => <option key={s.id} value={s.id}>{s.nom}</option>)}
            </select>
          </div>
        </div>

        {/* Actions */}
        <div className="flex items-center gap-3 pt-2">
          <button onClick={() => queryMut.mutate()} disabled={!mesure || queryMut.isPending}
            className="flex items-center gap-2 bg-primary text-white px-5 py-2.5 rounded-lg text-sm font-medium shadow-btn hover:bg-primary/90 disabled:opacity-40">
            <Play size={14} /> {queryMut.isPending ? 'Calcul…' : 'Exécuter'}
          </button>

          {result && FORMATS_EXPORT.map(({ cle, libelle, Icone }) => (
            <button key={cle} onClick={() => telecharger(cle)}
              className="flex items-center gap-2 border border-gray-200 text-gray-600 px-4 py-2.5 rounded-lg text-sm hover:bg-gray-50">
              <Icone size={14} /> {libelle}
            </button>
          ))}

          <div className="ml-auto flex items-center gap-1 bg-gray-100 rounded-lg p-0.5">
            {([['table', Table2], ['bar', BarChart], ['line', TrendingUp], ['pie', PieIcon]] as [Visu, any][]).map(([v, Icon]) => (
              <button key={v} onClick={() => setVisu(v)}
                className={clsx('p-2 rounded-md', visu === v ? 'bg-white shadow text-primary' : 'text-gray-400 hover:text-gray-600')}>
                <Icon size={14} />
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Erreur */}
      {queryMut.isError && (
        <div className="mb-4 bg-red-50 border border-red-200 rounded-xl px-4 py-3 text-sm text-red-600">
          {(queryMut.error as any)?.response?.data?.detail ?? 'Erreur'}
        </div>
      )}

      {/* Résultats */}
      {result && (
        <div className="bg-white rounded-2xl shadow-card overflow-hidden">
          <div className="px-5 py-3 border-b border-gray-100 flex items-center justify-between">
            <div>
              <span className="text-sm font-semibold text-gray-900">{result.mesure_label}</span>
              {dims.length > 0 && <span className="text-sm text-gray-400 ml-2">par {result.dimension_labels.join(' × ')}</span>}
            </div>
            <span className="text-xs text-gray-400">{result.nb_resultats} résultat{result.nb_resultats > 1 ? 's' : ''}</span>
          </div>

          {/* Tableau */}
          {visu === 'table' && (
            <table className="w-full text-sm">
              <thead className="bg-gray-50">
                <tr>
                  {result.colonnes.map(c => (
                    <SortHeader key={c} label={c} sortKey={c} sort={sort} onSort={sortBy} className={clsx('px-4 py-2 font-medium text-xs text-gray-500 uppercase', colonnesMesure.has(c) ? 'text-right' : 'text-left')} />
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-50">
                {sortedRows.map((row, i) => (
                  <tr key={i} className="hover:bg-gray-50">
                    {result.colonnes.map(c => (
                      <td key={c} className={clsx('px-4 py-2',
                        c === 'valeur' ? 'text-right font-semibold text-primary'
                          : colonnesMesure.has(c) ? 'text-right text-gray-700' : 'text-gray-700')}>
                        {typeof row[c] === 'number' ? row[c].toLocaleString('fr-FR') : row[c] ?? ''}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          )}

          {/* Bar chart */}
          {visu === 'bar' && chartData.length > 0 && (
            <div className="p-6" style={{ height: Math.max(300, Math.min(chartData.length * 35, 600)) }}>
              <ResponsiveContainer width="100%" height="100%">
                <ReBarChart data={chartData} layout={chartData.length > 10 ? 'vertical' : 'horizontal'}>
                  <CartesianGrid strokeDasharray="3 3" />
                  {chartData.length > 10 ? (
                    <>
                      <YAxis dataKey={dimKey} type="category" width={120} tick={{ fontSize: 11 }} />
                      <XAxis type="number" tick={{ fontSize: 11 }} />
                      <Bar dataKey="valeur" fill="#D2961F" radius={[0, 4, 4, 0]} />
                    </>
                  ) : (
                    <>
                      <XAxis dataKey={dimKey} tick={{ fontSize: 11 }} />
                      <YAxis tick={{ fontSize: 11 }} />
                      <Bar dataKey="valeur" fill="#D2961F" radius={[4, 4, 0, 0]} />
                    </>
                  )}
                  <Tooltip />
                </ReBarChart>
              </ResponsiveContainer>
            </div>
          )}

          {/* Line chart */}
          {visu === 'line' && chartData.length > 0 && (
            <div className="p-6" style={{ height: 350 }}>
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={chartData}>
                  <CartesianGrid strokeDasharray="3 3" />
                  <XAxis dataKey={dimKey} tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip />
                  <Line type="monotone" dataKey="valeur" stroke="#D2961F" strokeWidth={2} dot={{ r: 3 }} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}

          {/* Pie chart */}
          {visu === 'pie' && chartData.length > 0 && (
            <div className="p-6" style={{ height: 350 }}>
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={chartData} dataKey="valeur" nameKey={dimKey} cx="50%" cy="50%" outerRadius={120} label={({ name, percent }: any) => `${name} (${(percent * 100).toFixed(0)}%)`}>
                    {chartData.map((_, i) => <Cell key={i} fill={COLORS[i % COLORS.length]} />)}
                  </Pie>
                  <Tooltip />
                  <Legend />
                </PieChart>
              </ResponsiveContainer>
            </div>
          )}

          {chartData.length === 0 && (
            <div className="py-16 text-center text-gray-300 text-sm">Aucune donnée pour ces critères</div>
          )}
        </div>
      )}
    </div>
  )
}
