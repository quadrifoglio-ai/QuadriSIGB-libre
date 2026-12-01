import { useState, useEffect, useCallback } from 'react'
import axios from 'axios'
import { Search, ChevronLeft, ChevronRight, Trash2, SkipForward, ChevronUp, ChevronDown, X } from 'lucide-react'
import { useSite } from '../contexts/SiteContext'
import SortHeader from '../components/SortHeader'
import { useSort, useSortServeur } from '../hooks/useSort'

interface Resa {
  id: number
  notice_id: number
  exemplaire_id: number | null
  usager_id: number
  site_id: number
  statut: string
  priorite: number
  date_resa: string | null
  date_disponible: string | null
  date_expiration: string | null
  date_annulation: string | null
  notes: string | null
  titre: string
  auteur: string
  usager_nom: string
  usager_prenom: string
  usager_numero: string
  site_nom: string | null
}

const STATUTS: Record<string, { label: string; color: string; bg: string }> = {
  en_attente:  { label: 'En attente',  color: 'text-amber-700',  bg: 'bg-amber-50 border-amber-200' },
  disponible:  { label: 'Disponible',  color: 'text-green-700',  bg: 'bg-green-50 border-green-200' },
  en_transit:  { label: 'En transit',  color: 'text-blue-700',   bg: 'bg-blue-50 border-blue-200' },
  suspendue:   { label: 'Suspendue',   color: 'text-gray-500',   bg: 'bg-gray-50 border-gray-200' },
  honoree:     { label: 'Honorée',     color: 'text-green-700',  bg: 'bg-green-50 border-green-200' },
  expiree:     { label: 'Expiree',     color: 'text-red-500',    bg: 'bg-red-50 border-red-200' },
  annulee:     { label: 'Annulee',     color: 'text-gray-400',   bg: 'bg-gray-50 border-gray-200' },
}

const STATUT_OPTIONS = [
  { value: 'actif', label: 'Actives' },
  { value: '', label: 'Toutes' },
  { value: 'en_attente', label: 'En attente' },
  { value: 'disponible', label: 'Disponible' },
  { value: 'en_transit', label: 'En transit' },
  { value: 'expiree', label: 'Expiree' },
  { value: 'annulee', label: 'Annulee' },
]

const PAGE_SIZE = 50

function formatDate(d: string | null): string {
  if (!d) return ''
  const dt = new Date(d + 'T00:00:00')
  return dt.toLocaleDateString('fr-FR')
}

function StatutBadge({ statut }: { statut: string }) {
  const s = STATUTS[statut] || { label: statut, color: 'text-gray-500', bg: 'bg-gray-50 border-gray-200' }
  return (
    <span className={`text-xs font-semibold px-2 py-0.5 rounded-full border ${s.bg} ${s.color}`}>
      {s.label}
    </span>
  )
}

/** File d'attente d'une notice. Entièrement chargée, le tri se fait donc ici. */
function FileAttente({ queue }: { queue: any[] }) {
  const { sorted, sort, toggle } = useSort<any>(queue, 'priorite', 'asc', {
    usager: q => `${q.usager_prenom ?? ''} ${q.usager_nom ?? ''}`.trim(),
  })
  return (
    <table className="w-full text-xs">
      <thead>
        <tr className="border-b border-blue-200">
          <SortHeader label="Priorité" sortKey="priorite" sort={sort} onSort={toggle} className="px-2 py-1 text-left" />
          <SortHeader label="Usager" sortKey="usager" sort={sort} onSort={toggle} className="px-2 py-1 text-left" />
          <SortHeader label="Date" sortKey="date_resa" sort={sort} onSort={toggle} className="px-2 py-1 text-left" />
          <SortHeader label="Statut" sortKey="statut" sort={sort} onSort={toggle} className="px-2 py-1 text-left" />
        </tr>
      </thead>
      <tbody>
        {sorted.map(q => (
          <tr key={q.id} className="border-b border-blue-100">
            <td className="px-2 py-1 font-mono">{q.priorite}</td>
            <td className="px-2 py-1">{q.usager_prenom} {q.usager_nom}</td>
            <td className="px-2 py-1">{formatDate(q.date_resa)}</td>
            <td className="px-2 py-1"><StatutBadge statut={q.statut} /></td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

export default function RechercheReservations() {
  const { sites } = useSite()
  const [resas, setResas] = useState<Resa[]>([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(false)
  const [page, setPage] = useState(0)

  // Filters
  const [search, setSearch] = useState('')
  const [statut, setStatut] = useState('actif')
  const [siteId, setSiteId] = useState('')
  // Liste paginée par le serveur : le tri est envoyé dans la requête, jamais
  // appliqué aux seules lignes affichées.
  const { sort, toggle: toggleSort } = useSortServeur()

  // Selection
  const [selected, setSelected] = useState<Set<number>>(new Set())
  const [deleting, setDeleting] = useState(false)

  // Expanded notice queue
  const [expandedNotice, setExpandedNotice] = useState<number | null>(null)
  const [queue, setQueue] = useState<Resa[]>([])

  // Confirm dialogs
  const [confirmAction, setConfirmAction] = useState<{ type: 'supprimer' | 'suivant'; id: number } | null>(null)

  const load = useCallback(async () => {
    setLoading(true)
    try {
      const params: Record<string, any> = {
        limit: PAGE_SIZE,
        offset: page * PAGE_SIZE,
      }
      if (sort.key) { params.sort = sort.key; params.sens = sort.dir }
      if (search) params.search = search
      if (statut === 'actif') {
        params.statut = 'en_attente,disponible,en_transit,suspendue'
      } else if (statut) {
        params.statut = statut
      }
      if (siteId) params.site_id = siteId

      const r = await axios.get('/api/reservations', { params })
      setResas(r.data.items ?? [])
      setTotal(r.data.total ?? 0)
    } finally {
      setLoading(false)
    }
  }, [search, statut, siteId, sort, page])

  useEffect(() => { load() }, [load])
  useEffect(() => { setPage(0) }, [search, statut, siteId])

  const toggleSelect = (id: number) => {
    setSelected(prev => {
      const s = new Set(prev)
      if (s.has(id)) s.delete(id); else s.add(id)
      return s
    })
  }

  const selectableResas = resas.filter(r => !['annulee', 'expiree'].includes(r.statut))
  const toggleAll = () => {
    if (selected.size === selectableResas.length) {
      setSelected(new Set())
    } else {
      setSelected(new Set(selectableResas.map(r => r.id)))
    }
  }

  const supprimerLot = async () => {
    if (selected.size === 0) return
    setDeleting(true)
    try {
      await axios.post('/api/reservations/supprimer/lot', {
        reservation_ids: Array.from(selected),
      })
      setSelected(new Set())
      load()
    } finally {
      setDeleting(false)
    }
  }

  const supprimerUne = async (id: number) => {
    await axios.delete(`/api/reservations/${id}`)
    setConfirmAction(null)
    load()
  }

  const suivant = async (id: number) => {
    await axios.post(`/api/reservations/${id}/suivant`)
    setConfirmAction(null)
    load()
    if (expandedNotice) loadQueue(expandedNotice)
  }

  const changerPriorite = async (id: number, delta: number) => {
    const resa = resas.find(r => r.id === id)
    if (!resa) return
    const newPrio = Math.max(1, resa.priorite + delta)
    await axios.put(`/api/reservations/${id}/priorite`, { priorite: newPrio })
    load()
    if (expandedNotice) loadQueue(expandedNotice)
  }

  const loadQueue = async (noticeId: number) => {
    const r = await axios.get(`/api/reservations/notice/${noticeId}`)
    setQueue(r.data)
  }

  const toggleQueue = async (noticeId: number) => {
    if (expandedNotice === noticeId) {
      setExpandedNotice(null)
      setQueue([])
    } else {
      setExpandedNotice(noticeId)
      await loadQueue(noticeId)
    }
  }

  const totalPages = Math.ceil(total / PAGE_SIZE)

  return (
    <div className="flex flex-col h-full bg-surface">
      {/* Header */}
      <div className="px-8 pt-6 pb-4">
        <h1 className="text-2xl font-bold text-gray-800">Recherche des reservations</h1>
        <p className="text-sm text-gray-500 mt-1">{total} resultat{total !== 1 ? 's' : ''}</p>
      </div>

      {/* Filters */}
      <div className="px-8 pb-4">
        <div className="flex items-center gap-3 flex-wrap">
          <div className="relative flex-1 min-w-[250px]">
            <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
            <input
              type="text"
              value={search}
              onChange={e => setSearch(e.target.value)}
              placeholder="Usager, titre..."
              className="w-full pl-9 pr-3 py-2 border border-gray-300 rounded-lg text-sm focus:border-blue-500 focus:ring-1 focus:ring-blue-500 outline-none"
            />
          </div>
          <select value={statut} onChange={e => setStatut(e.target.value)}
            className="px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white">
            {STATUT_OPTIONS.map(s => <option key={s.value} value={s.value}>{s.label}</option>)}
          </select>
          <select value={siteId} onChange={e => setSiteId(e.target.value)}
            className="px-3 py-2 border border-gray-300 rounded-lg text-sm bg-white">
            <option value="">Tous les sites</option>
            {sites.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}
          </select>
        </div>
      </div>

      {/* Table */}
      <div className="flex-1 overflow-auto px-8">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 sticky top-0 z-10">
            <tr className="border-b border-gray-200">
              <th className="px-3 py-2 text-left w-8">
                <input type="checkbox"
                  checked={selected.size > 0 && selected.size === selectableResas.length}
                  onChange={toggleAll} className="rounded" />
              </th>
              <SortHeader label="Usager" sortKey="usager" sort={sort} onSort={toggleSort} className="px-3 py-2 text-left" />
              <SortHeader label="Titre" sortKey="titre" sort={sort} onSort={toggleSort} className="px-3 py-2 text-left" />
              <SortHeader label="Date résa" sortKey="date_resa" sort={sort} onSort={toggleSort} className="px-3 py-2 text-left" />
              <SortHeader label="Statut" sortKey="statut" sort={sort} onSort={toggleSort} className="px-3 py-2 text-left" />
              <SortHeader label="Priorité" sortKey="priorite" sort={sort} onSort={toggleSort} className="px-3 py-2 text-left" />
              <th className="px-3 py-2 text-left">Site</th>
              <th className="px-3 py-2 text-left">Actions</th>
            </tr>
          </thead>
          <tbody>
            {loading && (
              <tr><td colSpan={8} className="px-3 py-8 text-center text-gray-400">Chargement...</td></tr>
            )}
            {!loading && resas.length === 0 && (
              <tr><td colSpan={8} className="px-3 py-8 text-center text-gray-400">Aucun resultat</td></tr>
            )}
            {!loading && resas.map(r => (
              <>
                <tr key={r.id}
                  className={`border-b border-gray-100 hover:bg-gray-50`}>
                  <td className="px-3 py-2">
                    {!['annulee', 'expiree'].includes(r.statut) && (
                      <input type="checkbox" checked={selected.has(r.id)}
                        onChange={() => toggleSelect(r.id)} className="rounded" />
                    )}
                  </td>
                  <td className="px-3 py-2 font-medium">
                    {r.usager_prenom} {r.usager_nom}
                    <span className="text-gray-400 ml-1 text-xs">#{r.usager_numero}</span>
                  </td>
                  <td className="px-3 py-2 max-w-[250px]">
                    <button onClick={() => toggleQueue(r.notice_id)}
                      className="text-left hover:text-blue-600 truncate block max-w-full" title={r.titre}>
                      {r.titre}
                    </button>
                  </td>
                  <td className="px-3 py-2">{formatDate(r.date_resa)}</td>
                  <td className="px-3 py-2"><StatutBadge statut={r.statut} /></td>
                  <td className="px-3 py-2">
                    <div className="flex items-center gap-1">
                      <span className="font-mono text-xs">{r.priorite}</span>
                      {!['annulee', 'expiree'].includes(r.statut) && (
                        <>
                          <button onClick={() => changerPriorite(r.id, -1)} title="Monter"
                            className="p-0.5 rounded hover:bg-gray-200 text-gray-400 hover:text-gray-600">
                            <ChevronUp size={14} />
                          </button>
                          <button onClick={() => changerPriorite(r.id, 1)} title="Descendre"
                            className="p-0.5 rounded hover:bg-gray-200 text-gray-400 hover:text-gray-600">
                            <ChevronDown size={14} />
                          </button>
                        </>
                      )}
                    </div>
                  </td>
                  <td className="px-3 py-2 text-xs text-gray-500">{r.site_nom || ''}</td>
                  <td className="px-3 py-2">
                    {!['annulee', 'expiree'].includes(r.statut) && (
                      <div className="flex items-center gap-1">
                        <button onClick={() => setConfirmAction({ type: 'suivant', id: r.id })}
                          title="Passer au suivant"
                          className="p-1 rounded hover:bg-amber-100 text-amber-600">
                          <SkipForward size={14} />
                        </button>
                        <button onClick={() => setConfirmAction({ type: 'supprimer', id: r.id })}
                          title="Supprimer"
                          className="p-1 rounded hover:bg-red-100 text-red-500">
                          <Trash2 size={14} />
                        </button>
                      </div>
                    )}
                  </td>
                </tr>

                {/* Expanded queue for notice */}
                {expandedNotice === r.notice_id && queue.length > 0 && (
                  <tr key={`queue-${r.notice_id}`}>
                    <td colSpan={8} className="bg-blue-50 px-6 py-3">
                      <div className="text-xs font-semibold text-blue-700 mb-2">
                        File d'attente pour «&nbsp;{r.titre}&nbsp;» ({queue.length} réservation{queue.length > 1 ? 's' : ''})
                      </div>
                      <FileAttente queue={queue} />
                    </td>
                  </tr>
                )}
              </>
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
        <div className="px-8 py-3 bg-red-50 border-t-2 border-red-300 flex items-center gap-4">
          <span className="font-semibold text-red-800">{selected.size} reservation{selected.size > 1 ? 's' : ''} selectionnee{selected.size > 1 ? 's' : ''}</span>
          <div className="flex items-center gap-2 ml-auto">
            <button onClick={supprimerLot} disabled={deleting}
              className="px-4 py-1.5 bg-red-600 text-white rounded-lg text-sm font-medium hover:bg-red-700 disabled:opacity-50 flex items-center gap-1.5">
              {deleting ? 'En cours...' : <><Trash2 size={14} /> Supprimer</>}
            </button>
            <button onClick={() => setSelected(new Set())}
              className="p-1.5 rounded hover:bg-red-100 text-red-600">
              <X size={16} />
            </button>
          </div>
        </div>
      )}

      {/* Confirm dialog */}
      {confirmAction && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40">
          <div className="bg-white rounded-xl shadow-xl p-6 max-w-sm w-full mx-4">
            <h3 className="font-bold text-gray-800 mb-2">
              {confirmAction.type === 'supprimer' ? 'Supprimer cette reservation ?' : 'Passer au reservataire suivant ?'}
            </h3>
            <p className="text-sm text-gray-500 mb-4">
              {confirmAction.type === 'supprimer'
                ? 'La reservation sera annulee. Cette action est irreversible.'
                : 'La reservation actuelle sera annulee et le suivant dans la file sera active si un exemplaire est disponible.'}
            </p>
            <div className="flex justify-end gap-2">
              <button onClick={() => setConfirmAction(null)}
                className="px-4 py-2 border border-gray-300 rounded-lg text-sm hover:bg-gray-50">
                Annuler
              </button>
              <button
                onClick={() => confirmAction.type === 'supprimer'
                  ? supprimerUne(confirmAction.id)
                  : suivant(confirmAction.id)}
                className={`px-4 py-2 rounded-lg text-sm font-medium text-white ${
                  confirmAction.type === 'supprimer' ? 'bg-red-600 hover:bg-red-700' : 'bg-amber-600 hover:bg-amber-700'
                }`}>
                Confirmer
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
