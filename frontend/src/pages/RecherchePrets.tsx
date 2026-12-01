import { useState, useEffect, useCallback } from 'react'
import axios from 'axios'
import { Search, ChevronLeft, ChevronRight, CalendarPlus, AlertTriangle, Check, X, ArrowDownLeft, Download } from 'lucide-react'
import ExportDialog from '../components/ExportDialog'
import SortHeader from '../components/SortHeader'
import { useSortServeur } from '../hooks/useSort'
import { useSite } from '../contexts/SiteContext'
import { demander, notifier } from '../lib/dialogue'

interface Pret {
  id: number
  exemplaire_id: number
  usager_id: number
  date_pret: string
  date_retour_prevue: string | null
  date_retour_effective: string | null
  statut: string
  code_barres: string
  cote: string | null
  titre: string
  usager_nom: string
  usager_numero: string
  retard_jours: number
  nb_prolongations: number
  site_pret_nom: string | null
  site_exemplaire_nom: string | null
}

const STATUTS = [
  { value: '', label: 'Tous les statuts' },
  { value: 'en_cours', label: 'En cours' },
  { value: 'rendu', label: 'Rendu' },
  { value: 'retard', label: 'En retard' },
  { value: 'perdu', label: 'Perdu' },
]

const PAGE_SIZE = 50

function formatDate(d: string | null): string {
  if (!d) return ''
  const dt = new Date(d + 'T00:00:00')
  return dt.toLocaleDateString('fr-FR')
}

function defaultTargetDate(): string {
  const d = new Date()
  d.setDate(d.getDate() + 14)
  return d.toISOString().slice(0, 10)
}

export default function RecherchePrets() {
  const { sites, siteActif } = useSite()
  const [prets, setPrets] = useState<Pret[]>([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(false)
  const [page, setPage] = useState(0)

  // Filters
  const [search, setSearch] = useState('')
  const [showExport, setShowExport] = useState(false)
  const [statut, setStatut] = useState('en_cours')
  const [siteId, setSiteId] = useState('')
  const [datePretFrom, setDatePretFrom] = useState('')
  const [datePretTo, setDatePretTo] = useState('')
  const [dateRetourFrom, setDateRetourFrom] = useState('')
  const [dateRetourTo, setDateRetourTo] = useState('')
  // Liste paginée par le serveur : le tri est envoyé dans la requête, jamais
  // appliqué aux seules lignes affichées.
  const { sort, toggle: toggleSort } = useSortServeur('date_retour_prevue')

  // Selection
  const [selected, setSelected] = useState<Set<number>>(new Set())
  const [targetDate, setTargetDate] = useState(defaultTargetDate)
  const [extending, setExtending] = useState(false)
  const [extResult, setExtResult] = useState<any>(null)
  const [returning, setReturning] = useState<number | null>(null) // pret id being returned
  const [confirmRetour, setConfirmRetour] = useState<Pret | null>(null)

  const doRetour = async (pret: Pret) => {
    setReturning(pret.id)
    try {
      await axios.post('/api/circulation/retour', { code_barres: pret.code_barres, site_retour_id: siteActif?.id || 1 })
      setConfirmRetour(null)
      load()
    } catch (e: any) {
      notifier(e?.response?.data?.detail || 'Erreur retour', 'erreur')
    } finally {
      setReturning(null)
    }
  }

  const doRetourMasse = async () => {
    if (!await demander(`Retourner ${selected.size} prêt(s) sélectionnés ?`)) return
    const codes = prets.filter(p => selected.has(p.id) && p.statut === 'en_cours').map(p => p.code_barres)
    if (!codes.length) return
    setReturning(-1)
    try {
      await axios.post('/api/circulation/retour/lot', { codes_barres: codes, site_retour_id: siteActif?.id || 1 })
      setSelected(new Set())
      load()
    } catch (e: any) {
      notifier(e?.response?.data?.detail || 'Erreur retour en masse', 'erreur')
    } finally {
      setReturning(null)
    }
  }

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const params: Record<string, any> = {
        limit: PAGE_SIZE,
        offset: page * PAGE_SIZE,
        sort: sort.key,
        sens: sort.dir,
      }
      if (search) params.search = search
      if (statut) params.statut = statut
      if (siteId) params.site_id = siteId
      if (datePretFrom) params.date_pret_from = datePretFrom
      if (datePretTo) params.date_pret_to = datePretTo
      if (dateRetourFrom) params.date_retour_from = dateRetourFrom
      if (dateRetourTo) params.date_retour_to = dateRetourTo

      const r = await axios.get('/api/circulation/prets', { params })
      setPrets(r.data.items ?? [])
      setTotal(r.data.total ?? 0)
    } finally {
      setLoading(false)
    }
  }, [search, statut, siteId, datePretFrom, datePretTo, dateRetourFrom, dateRetourTo, sort, page])

  useEffect(() => { load() }, [load])
  useEffect(() => { setPage(0) }, [search, statut, siteId, datePretFrom, datePretTo, dateRetourFrom, dateRetourTo])

  const toggleSelect = (id: number) => {
    setSelected(prev => {
      const s = new Set(prev)
      if (s.has(id)) s.delete(id); else s.add(id)
      return s
    })
  }

  const toggleAll = () => {
    if (selected.size === prets.filter(p => p.statut === 'en_cours').length) {
      setSelected(new Set())
    } else {
      setSelected(new Set(prets.filter(p => p.statut === 'en_cours').map(p => p.id)))
    }
  }

  const prolongerLot = async () => {
    if (selected.size === 0) return
    setExtending(true)
    setExtResult(null)
    try {
      const r = await axios.post('/api/circulation/prolonger/lot', {
        pret_ids: Array.from(selected),
        nouvelle_date: targetDate,
      })
      setExtResult(r.data)
      setSelected(new Set())
      load()
    } catch (e: any) {
      setExtResult({ error: e.response?.data?.detail || 'Erreur' })
    } finally {
      setExtending(false)
    }
  }

  const totalPages = Math.ceil(total / PAGE_SIZE)

  return (
    <div className="flex flex-col h-full bg-surface">
      {/* Header */}
      <div className="px-8 pt-6 pb-4">
        <h1 className="text-2xl font-bold text-gray-800">Recherche des prets</h1>
        <p className="text-sm text-gray-500 mt-1">{total} resultat{total !== 1 ? 's' : ''}</p>
      </div>

      {/* Filters */}
      <div className="px-8 pb-4 space-y-3">
        <div className="flex items-center gap-3 flex-wrap">
          <div className="relative flex-1 min-w-[250px]">
            <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
            <input
              type="text"
              value={search}
              onChange={e => setSearch(e.target.value)}
              placeholder="Usager, titre, code-barres..."
              className="w-full pl-9 pr-3 py-2 border border-gray-300 rounded-lg text-sm focus:border-blue-500 focus:ring-1 focus:ring-blue-500 outline-none"
            />
          </div>
          <select value={statut} onChange={e => setStatut(e.target.value)}
            className="px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white">
            {STATUTS.map(s => <option key={s.value} value={s.value}>{s.label}</option>)}
          </select>
          <select value={siteId} onChange={e => setSiteId(e.target.value)}
            className="px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white">
            <option value="">Tous les sites</option>
            {sites.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}
          </select>
          <button onClick={() => setShowExport(true)}
            className="flex items-center gap-1.5 px-3 py-2 border border-gray-300 rounded-lg text-sm text-gray-600 hover:bg-gray-50 ml-auto">
            <Download size={14} className="text-primary" /> Export
          </button>
        </div>
        <div className="flex items-center gap-3 flex-wrap text-sm">
          <span className="text-gray-500">Pret du</span>
          <input type="date" value={datePretFrom} onChange={e => setDatePretFrom(e.target.value)}
            className="px-2 py-1.5 border border-gray-300 rounded-lg text-sm" />
          <span className="text-gray-500">au</span>
          <input type="date" value={datePretTo} onChange={e => setDatePretTo(e.target.value)}
            className="px-2 py-1.5 border border-gray-300 rounded-lg text-sm" />
          <span className="text-gray-400 mx-1">|</span>
          <span className="text-gray-500">Retour du</span>
          <input type="date" value={dateRetourFrom} onChange={e => setDateRetourFrom(e.target.value)}
            className="px-2 py-1.5 border border-gray-300 rounded-lg text-sm" />
          <span className="text-gray-500">au</span>
          <input type="date" value={dateRetourTo} onChange={e => setDateRetourTo(e.target.value)}
            className="px-2 py-1.5 border border-gray-300 rounded-lg text-sm" />
        </div>
      </div>

      {/* Table */}
      <div className="flex-1 overflow-auto px-8">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 sticky top-0 z-10">
            <tr className="border-b border-gray-200">
              <th className="px-3 py-2 text-left w-8">
                <input type="checkbox" checked={selected.size > 0 && selected.size === prets.filter(p => p.statut === 'en_cours').length}
                  onChange={toggleAll} className="rounded" />
              </th>
              <SortHeader label="Usager" sortKey="usager" sort={sort} onSort={toggleSort} className="px-3 py-2 text-left" />
              <SortHeader label="Titre" sortKey="titre" sort={sort} onSort={toggleSort} className="px-3 py-2 text-left" />
              <th className="px-3 py-2 text-left">Code-barres</th>
              <SortHeader label="Date prêt" sortKey="date_pret" sort={sort} onSort={toggleSort} className="px-3 py-2 text-left" />
              <SortHeader label="Retour prévu" sortKey="date_retour_prevue" sort={sort} onSort={toggleSort} className="px-3 py-2 text-left" />
              <th className="px-3 py-2 text-left">Retard</th>
              <th className="px-3 py-2 text-left">Statut</th>
              <th className="px-3 py-2 text-left">Site</th>
              <th className="px-3 py-2"></th>
            </tr>
          </thead>
          <tbody>
            {loading && (
              <tr><td colSpan={9} className="px-3 py-8 text-center text-gray-400">Chargement...</td></tr>
            )}
            {!loading && prets.length === 0 && (
              <tr><td colSpan={9} className="px-3 py-8 text-center text-gray-400">Aucun resultat</td></tr>
            )}
            {!loading && prets.map(p => (
              <tr key={p.id}
                className={`border-b border-gray-100 hover:bg-gray-50 ${p.retard_jours > 0 ? 'bg-red-50' : ''}`}>
                <td className="px-3 py-2">
                  {p.statut === 'en_cours' && (
                    <input type="checkbox" checked={selected.has(p.id)}
                      onChange={() => toggleSelect(p.id)} className="rounded" />
                  )}
                </td>
                <td className="px-3 py-2 font-medium">{p.usager_nom}
                  <span className="text-gray-400 ml-1 text-xs">#{p.usager_numero}</span>
                </td>
                <td className="px-3 py-2 max-w-[250px] truncate" title={p.titre}>{p.titre}</td>
                <td className="px-3 py-2 font-mono text-xs">{p.code_barres}</td>
                <td className="px-3 py-2">{formatDate(p.date_pret)}</td>
                <td className="px-3 py-2">{formatDate(p.date_retour_prevue)}</td>
                <td className="px-3 py-2">
                  {p.retard_jours > 0 ? (
                    <span className="inline-flex items-center gap-1 text-red-600 font-semibold">
                      <AlertTriangle size={14} /> {p.retard_jours}j
                    </span>
                  ) : ''}
                </td>
                <td className="px-3 py-2">
                  <span className={`text-xs font-semibold px-2 py-0.5 rounded-full border ${
                    p.statut === 'en_cours' ? 'bg-blue-50 border-blue-200 text-blue-700'
                    : p.statut === 'rendu' ? 'bg-green-50 border-green-200 text-green-700'
                    : p.statut === 'perdu' ? 'bg-red-50 border-red-200 text-red-700'
                    : 'bg-gray-50 border-gray-200 text-gray-500'
                  }`}>
                    {p.statut}
                  </span>
                </td>
                <td className="px-3 py-2 text-xs text-gray-500">{p.site_pret_nom || ''}</td>
                <td className="px-3 py-2">
                  {p.statut === 'en_cours' && (
                    <button
                      onClick={() => setConfirmRetour(p)}
                      disabled={returning === p.id}
                      className="flex items-center gap-1 text-xs text-green-600 hover:text-green-800 font-medium disabled:opacity-50"
                      title="Faire le retour">
                      <ArrowDownLeft size={12} /> Retour
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Pagination */}
      {totalPages > 1 && (
        <div className="px-8 py-3 border-t border-gray-200 flex items-center justify-between">
          <span className="text-sm text-gray-500">
            {page * PAGE_SIZE + 1}–{Math.min((page + 1) * PAGE_SIZE, total)} sur {total}
          </span>
          <div className="flex items-center gap-2">
            <button disabled={page === 0} onClick={() => setPage(p => p - 1)}
              className="p-1.5 rounded hover:bg-gray-100 disabled:opacity-30">
              <ChevronLeft size={18} />
            </button>
            <span className="text-sm text-gray-600">Page {page + 1}/{totalPages}</span>
            <button disabled={page >= totalPages - 1} onClick={() => setPage(p => p + 1)}
              className="p-1.5 rounded hover:bg-gray-100 disabled:opacity-30">
              <ChevronRight size={18} />
            </button>
          </div>
        </div>
      )}

      {/* Selection bar */}
      {selected.size > 0 && (
        <div className="px-8 py-3 bg-blue-50 border-t-2 border-blue-300 flex items-center gap-4">
          <span className="font-semibold text-blue-800">{selected.size} pret{selected.size > 1 ? 's' : ''} selectionne{selected.size > 1 ? 's' : ''}</span>
          <div className="flex items-center gap-2 ml-auto">
            <CalendarPlus size={16} className="text-blue-600" />
            <span className="text-sm text-blue-700">Prolonger jusqu'au</span>
            <input type="date" value={targetDate} onChange={e => setTargetDate(e.target.value)}
              className="px-2 py-1 border border-blue-300 rounded text-sm" />
            <button onClick={prolongerLot} disabled={extending}
              className="px-4 py-1.5 bg-blue-600 text-white rounded-lg text-sm font-medium hover:bg-blue-700 disabled:opacity-50 flex items-center gap-1.5">
              {extending ? 'En cours...' : <><Check size={14} /> Prolonger</>}
            </button>
            <span className="text-blue-300 mx-1">|</span>
            <button onClick={doRetourMasse} disabled={returning === -1}
              className="px-4 py-1.5 bg-green-600 text-white rounded-lg text-sm font-medium hover:bg-green-700 disabled:opacity-50 flex items-center gap-1.5">
              {returning === -1 ? 'En cours...' : <><ArrowDownLeft size={14} /> Retourner</>}
            </button>
            <button onClick={() => setSelected(new Set())}
              className="p-1.5 rounded hover:bg-blue-100 text-blue-600">
              <X size={16} />
            </button>
          </div>
        </div>
      )}

      {/* Confirmation retour individuel */}
      {confirmRetour && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4" onClick={() => setConfirmRetour(null)}>
          <div className="bg-white rounded-2xl shadow-xl p-6 max-w-sm w-full" onClick={e => e.stopPropagation()}>
            <h3 className="font-semibold text-gray-900 mb-2">Confirmer le retour</h3>
            <p className="text-sm text-gray-600 mb-1">
              <strong>{confirmRetour.titre}</strong>
            </p>
            <p className="text-xs text-gray-400 mb-4">
              {confirmRetour.code_barres} : emprunté par {confirmRetour.usager_nom}
            </p>
            <div className="flex gap-2 justify-end">
              <button onClick={() => setConfirmRetour(null)}
                className="px-4 py-2 text-sm text-gray-500 hover:text-gray-700">Annuler</button>
              <button onClick={() => doRetour(confirmRetour)} disabled={returning === confirmRetour.id}
                className="px-4 py-2 bg-green-600 text-white rounded-lg text-sm font-medium hover:bg-green-700 disabled:opacity-50 flex items-center gap-1.5">
                {returning === confirmRetour.id ? 'En cours...' : <><ArrowDownLeft size={14} /> Retourner</>}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Extension result toast */}
      {extResult && (
        <div className="px-8 py-2 bg-green-50 border-t border-green-200 flex items-center gap-2">
          {extResult.error ? (
            <span className="text-red-600 text-sm">{extResult.error}</span>
          ) : (
            <span className="text-green-700 text-sm">
              {extResult.results?.filter((r: any) => r.ok).length} pret(s) prolonge(s) avec succes
              {extResult.results?.some((r: any) => !r.ok) && (
                <>, {extResult.results.filter((r: any) => !r.ok).length} erreur(s)</>
              )}
            </span>
          )}
          <button onClick={() => setExtResult(null)} className="ml-auto text-gray-400 hover:text-gray-600">
            <X size={14} />
          </button>
        </div>
      )}
      {showExport && (
        <ExportDialog entity="prets" label="Prêts" panierType="pret"
          selectedIds={Array.from(selected)}
          filters={{ search, statut, site_id: siteId, date_pret_from: datePretFrom, date_pret_to: datePretTo,
            date_retour_from: dateRetourFrom, date_retour_to: dateRetourTo }}
          onClose={() => setShowExport(false)} />
      )}
    </div>
  )
}
