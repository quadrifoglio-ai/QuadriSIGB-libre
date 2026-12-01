import { useState, useEffect, useId } from 'react'
import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import { clsx } from 'clsx'
import { Search, Download, X, RefreshCw, BookOpen, AlertCircle, CheckCircle2 } from 'lucide-react'

interface CatalogSource { id: number; nom: string; protocole: string }
interface RecordPreview { titre: string; auteur: string; date: string; isbn: string; issn: string; editeur: string }
interface SearchResult { preview: RecordPreview; zones: object[] }

type QueryType = 'isbn' | 'issn' | 'titre' | 'auteur' | 'titre_auteur'

interface Props {
  /** 'notice' = import complet, 'periodique' = seulement ISSN + titre */
  mode: 'notice' | 'periodique'
  /** Notice existante à mettre à jour (undefined = créer) */
  noticeId?: number
  /** Callback : retourne le notice_id importé + preview */
  onImport: (noticeId: number, preview: RecordPreview) => void
  onClose: () => void
}

const QUERY_TYPES: { value: QueryType; label: string; placeholder: string }[] = [
  { value: 'titre_auteur', label: 'Recherche libre', placeholder: 'ex : bourdieu distinction   :   ou : la distinction | bourdieu' },
  { value: 'isbn',         label: 'ISBN',             placeholder: 'ex : 9782070368228' },
  { value: 'issn',         label: 'ISSN',             placeholder: 'ex : 1234-5678' },
  { value: 'titre',        label: 'Titre seul',       placeholder: 'ex : les misérables' },
  { value: 'auteur',       label: 'Auteur seul',      placeholder: 'ex : hugo victor' },
]

export default function DeriverDialog({ mode, noticeId, onImport, onClose }: Props) {
  const uid = useId()
  const [sourceId, setSourceId] = useState<number | null>(null)
  const [queryType, setQueryType] = useState<QueryType>(mode === 'periodique' ? 'issn' : 'titre_auteur')
  const [q, setQ] = useState('')
  const [results, setResults] = useState<SearchResult[]>([])
  const [searching, setSearching] = useState(false)
  const [importing, setImporting] = useState<number | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [importedIdx, setImportedIdx] = useState<number | null>(null)

  const { data: sources = [] } = useQuery<CatalogSource[]>({
    queryKey: ['catalog-sources'],
    queryFn: () => axios.get('/api/catalog/sources').then(r => r.data),
  })

  useEffect(() => {
    if (sources.length > 0 && !sourceId) setSourceId(sources[0].id)
  }, [sources])

  async function doSearch(e?: React.FormEvent) {
    e?.preventDefault()
    if (!sourceId || !q.trim()) return
    setSearching(true)
    setError(null)
    setResults([])
    setImportedIdx(null)
    try {
      const cibles = sourceId === -1 ? sources : sources.filter(s => s.id === sourceId)
      // Toutes les sources partent ensemble : une base injoignable ne prive pas des autres.
      const reponses = await Promise.allSettled(cibles.map(s =>
        axios.post('/api/catalog/search', null, { params: { source_id: s.id, query_type: queryType, q: q.trim(), max_records: 20 } })
          .then(r => (r.data.records ?? []).map((rec: any, rang: number) => ({ ...rec, source_id: s.id, source_nom: s.nom, rang })))))
      const notices = reponses.flatMap(r => r.status === 'fulfilled' ? r.value : [])
      const echecs = cibles.filter((_, i) => reponses[i].status === 'rejected').map(s => s.nom)
      setResults(notices)
      if (echecs.length && (sourceId !== -1 || !notices.length)) {
        const cause = (reponses.find(r => r.status === 'rejected') as PromiseRejectedResult)?.reason
        setError(cause?.response?.data?.detail ?? `Sources injoignables : ${echecs.join(', ')}.`)
      } else if (echecs.length) {
        setError(`Sources injoignables : ${echecs.join(', ')}.`)
      } else if (notices.length === 0) setError('Aucun résultat pour cette recherche.')
    } catch (err: any) {
      setError(err.response?.data?.detail ?? 'Erreur de connexion au catalogue.')
    } finally {
      setSearching(false)
    }
  }

  async function doImport(idx: number) {
    const sourceChoisie = (results[idx] as any)?.source_id ?? sourceId
    if (!sourceChoisie || sourceChoisie < 0) return
    setImporting(idx)
    setError(null)
    try {
      const r = await axios.post('/api/catalog/derive', null, {
        params: {
          source_id: sourceChoisie,
          query_type: queryType,
          q: q.trim(),
          record_index: (results[idx] as any)?.rang ?? idx,
          notice_id: noticeId ?? null,
        }
      }).then(r => r.data)
      setImportedIdx(idx)
      onImport(r.notice_id, results[idx].preview)
    } catch (err: any) {
      setError(err.response?.data?.detail ?? 'Erreur lors de l\'import.')
    } finally {
      setImporting(null)
    }
  }

  const currentQT = QUERY_TYPES.find(t => t.value === queryType)!

  return (
    <div className="fixed inset-0 bg-black/40 z-50 flex items-center justify-center p-4" onClick={onClose}>
      <div className="bg-white rounded-2xl shadow-2xl w-full max-w-2xl max-h-[85vh] flex flex-col" onClick={e => e.stopPropagation()}>
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-gray-100">
          <div>
            <h2 className="text-base font-bold text-gray-900 flex items-center gap-2">
              <Download size={16} className="text-primary" />
              Dériver depuis un catalogue externe
            </h2>
            <p className="text-xs text-gray-400 mt-0.5">
              {noticeId ? `Mise à jour de la notice #${noticeId}` : 'Création d\'une nouvelle notice'}
            </p>
          </div>
          <button onClick={onClose} className="p-1.5 rounded-lg hover:bg-gray-100 text-gray-400">
            <X size={16} />
          </button>
        </div>

        {/* Formulaire */}
        <form onSubmit={doSearch} className="px-6 py-4 border-b border-gray-100 space-y-3">
          {/* Source */}
          <div className="flex gap-3">
            <div className="flex-1">
              <label htmlFor={`${uid}-1`} className="text-xs text-gray-400 mb-1 block">Source</label>
              <select id={`${uid}-1`} value={sourceId ?? ''} onChange={e => setSourceId(Number(e.target.value))}
                className="w-full px-3 py-2 border border-gray-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-primary/30">
                <option value="" disabled>Choisir une source…</option>
                {sources.length > 1 && <option value={-1}>Toutes les sources</option>}
                {sources.map(s => (
                  <option key={s.id} value={s.id}>
                    {s.nom} ({s.protocole.toUpperCase()})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor={`${uid}-2`} className="text-xs text-gray-400 mb-1 block">Champ</label>
              <select id={`${uid}-2`} value={queryType} onChange={e => setQueryType(e.target.value as QueryType)}
                className="px-3 py-2 border border-gray-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-primary/30">
                {QUERY_TYPES
                  .filter(t => mode === 'notice' || t.value === 'issn' || t.value === 'titre')
                  .map(t => <option key={t.value} value={t.value}>{t.label}</option>)}
              </select>
            </div>
          </div>

          {/* Recherche */}
          <div className="flex gap-2">
            <div className="flex-1 relative">
              <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
              <input
                value={q}
                onChange={e => setQ(e.target.value)}
                placeholder={currentQT.placeholder}
                className="w-full pl-8 pr-3 py-2.5 border border-gray-200 rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-primary/30"
                autoFocus
              />
            </div>
            <button type="submit" disabled={!sourceId || !q.trim() || searching}
              className="px-5 py-2.5 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-40 flex items-center gap-2">
              {searching ? <RefreshCw size={14} className="animate-spin" /> : <Search size={14} />}
              Chercher
            </button>
          </div>

          {queryType === 'titre_auteur' && (
            <p className="text-xs text-gray-400">
              Tapez librement titre et auteur : ou séparez-les avec <code className="bg-gray-100 px-1 rounded">|</code> pour une recherche plus précise : <em>les misérables | hugo</em>
            </p>
          )}
        </form>

        {/* Résultats */}
        <div className="flex-1 overflow-y-auto px-6 py-4">
          {error && (
            <div className="flex items-center gap-2 p-3 bg-red-50 border border-red-200 rounded-xl text-sm text-red-600 mb-4">
              <AlertCircle size={15} /> {error}
            </div>
          )}

          {!searching && results.length === 0 && !error && (
            <div className="text-center py-10 text-gray-300">
              <BookOpen size={28} className="mx-auto mb-2" />
              <p className="text-sm">Lancez une recherche pour dériver une notice</p>
            </div>
          )}

          {results.map((r, i) => {
            const p = r.preview
            const isImported = importedIdx === i
            return (
              <div key={i} className={clsx(
                'border rounded-xl p-4 mb-3 transition-colors',
                isImported ? 'border-green-300 bg-green-50' : 'border-gray-200 hover:border-primary/30 hover:bg-gray-50/50'
              )}>
                <div className="flex items-start gap-3">
                  <div className="flex-1 min-w-0">
                    <p className="font-semibold text-gray-900 text-sm leading-tight">
                      {p.titre || <span className="text-gray-400 italic">Sans titre</span>}
                      {sourceId === -1 && <span className="ml-2 text-xs font-normal text-primary">{(r as any).source_nom}</span>}
                    </p>
                    {p.auteur && <p className="text-sm text-gray-600 mt-0.5">{p.auteur}</p>}
                    <div className="flex gap-3 mt-1.5 flex-wrap">
                      {p.date && <span className="text-xs text-gray-400">{p.date}</span>}
                      {p.editeur && <span className="text-xs text-gray-400">{p.editeur}</span>}
                      {p.isbn && <span className="text-xs font-mono text-gray-400">ISBN {p.isbn}</span>}
                      {p.issn && <span className="text-xs font-mono text-gray-400">ISSN {p.issn}</span>}
                      <span className="text-xs text-gray-300">{r.zones.length} zones</span>
                    </div>
                  </div>
                  {isImported ? (
                    <span className="flex items-center gap-1.5 text-xs text-green-600 font-medium shrink-0 px-3 py-1.5 bg-green-100 rounded-lg">
                      <CheckCircle2 size={13} /> Importé
                    </span>
                  ) : (
                    <button
                      onClick={() => doImport(i)}
                      disabled={importing !== null}
                      className="flex items-center gap-1.5 text-xs font-medium text-white bg-primary hover:bg-primary/90 disabled:opacity-40 px-3 py-1.5 rounded-lg transition-colors shrink-0">
                      {importing === i ? <RefreshCw size={12} className="animate-spin" /> : <Download size={12} />}
                      Dériver
                    </button>
                  )}
                </div>
              </div>
            )
          })}
        </div>
      </div>
    </div>
  )
}
