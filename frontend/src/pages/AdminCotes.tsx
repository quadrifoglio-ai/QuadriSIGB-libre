import { useRef, useState, useId } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { Plus, Trash2, Upload, Tag, X, AlertTriangle } from 'lucide-react'
import SortHeader from '../components/SortHeader'
import { useSort } from '../hooks/useSort'

interface Cote { id: number; cote: string; description?: string }

export default function AdminCotes() {
  const uid = useId()
  const qc = useQueryClient()
  const fileRef = useRef<HTMLInputElement>(null)
  const [cote, setCote] = useState('')
  const [description, setDescription] = useState('')
  const [error, setError] = useState('')
  const [importResult, setImportResult] = useState<{ added: number; skipped: number } | null>(null)
  const [confirmClear, setConfirmClear] = useState(false)

  const { data: cotes = [] } = useQuery<Cote[]>({
    queryKey: ['cotes-validees'],
    queryFn: () => axios.get('/api/refs/cotes').then(r => r.data),
  })
  const { sorted, sort, toggle: sortBy } = useSort<Cote>(cotes)

  const createMut = useMutation({
    mutationFn: (d: { cote: string; description?: string }) => axios.post('/api/refs/cotes', d),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['cotes-validees'] })
      setCote(''); setDescription(''); setError('')
    },
    onError: (e: any) => setError(e.response?.data?.detail ?? 'Erreur (cote déjà présente ?)'),
  })

  const deleteMut = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/refs/cotes/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['cotes-validees'] }),
  })

  const clearMut = useMutation({
    mutationFn: () => axios.delete('/api/refs/cotes'),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['cotes-validees'] }); setConfirmClear(false) },
  })

  const importMut = useMutation({
    mutationFn: (file: File) => {
      const fd = new FormData()
      fd.append('file', file)
      return axios.post('/api/refs/cotes/import', fd, { headers: { 'Content-Type': 'multipart/form-data' } })
        .then(r => r.data)
    },
    onSuccess: (data) => {
      qc.invalidateQueries({ queryKey: ['cotes-validees'] })
      setImportResult(data)
    },
    onError: (e: any) => setError(e.response?.data?.detail ?? 'Erreur import'),
  })

  const handleFile = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (file) importMut.mutate(file)
    e.target.value = ''
  }

  return (
    <div className="p-8 max-w-3xl">
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3">
          <Tag size={22} className="text-primary" />
          Cotes validées
        </h1>
        <p className="text-sm text-gray-400 mt-1">
          Liste de contrôle des cotes autorisées. Format CSV : <code className="bg-gray-100 px-1 rounded text-xs">cote,description</code> (une par ligne, description optionnelle)
        </p>
      </div>

      {/* Ajout manuel */}
      <div className="bg-white rounded-2xl border border-gray-200 p-5 mb-4">
        <h2 className="text-sm font-semibold text-gray-700 mb-4">Ajouter une cote</h2>
        <div className="flex gap-3 items-end">
          <div className="w-40">
            <label htmlFor={`${uid}-1`} className="block text-xs text-gray-500 mb-1">Cote <span className="text-red-400">*</span></label>
            <input id={`${uid}-1`} value={cote} onChange={e => setCote(e.target.value)}
              placeholder="ex: ROM"
              onKeyDown={e => { if (e.key === 'Enter' && cote) createMut.mutate({ cote: cote.trim(), description: description || undefined }) }}
              className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm font-mono focus:outline-none focus:border-primary" />
          </div>
          <div className="flex-1">
            <label htmlFor={`${uid}-2`} className="block text-xs text-gray-500 mb-1">Description</label>
            <input id={`${uid}-2`} value={description} onChange={e => setDescription(e.target.value)}
              placeholder="ex: Romans"
              className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary" />
          </div>
          <button
            onClick={() => { if (!cote) { setError('Cote requise'); return }; createMut.mutate({ cote: cote.trim(), description: description || undefined }) }}
            disabled={createMut.isPending}
            className="flex items-center gap-2 bg-primary text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-primary/90 shadow-btn shrink-0 disabled:opacity-60">
            <Plus size={14} /> Ajouter
          </button>
        </div>
        {error && <p className="text-xs text-red-500 mt-2">{error}</p>}
      </div>

      {/* Import CSV */}
      <div className="bg-white rounded-2xl border border-gray-200 p-5 mb-6">
        <h2 className="text-sm font-semibold text-gray-700 mb-3">Import CSV</h2>
        <div className="flex items-center gap-3">
          <input ref={fileRef} type="file" accept=".csv,.txt" onChange={handleFile} className="hidden" />
          <button onClick={() => fileRef.current?.click()} disabled={importMut.isPending}
            className="flex items-center gap-2 border border-gray-200 text-gray-600 px-4 py-2 rounded-lg text-sm font-medium hover:bg-gray-50 disabled:opacity-60">
            <Upload size={14} />
            {importMut.isPending ? 'Import en cours…' : 'Choisir un fichier CSV'}
          </button>
          {cotes.length > 0 && (
            <button onClick={() => setConfirmClear(true)}
              className="flex items-center gap-2 border border-red-200 text-red-500 px-4 py-2 rounded-lg text-sm font-medium hover:bg-red-50">
              <Trash2 size={14} /> Tout vider
            </button>
          )}
        </div>

        {importResult && (
          <div className="mt-3 flex items-center gap-3 bg-green-50 border border-green-200 text-green-700 px-4 py-3 rounded-xl text-sm">
            <span><strong>{importResult.added}</strong> ajoutée{importResult.added !== 1 ? 's' : ''}</span>
            {importResult.skipped > 0 && <span className="text-gray-500">· {importResult.skipped} ignorée{importResult.skipped !== 1 ? 's' : ''} (doublons)</span>}
            <button onClick={() => setImportResult(null)} className="ml-auto text-green-600 hover:text-green-800"><X size={14} /></button>
          </div>
        )}

        <p className="text-xs text-gray-400 mt-3">
          Les doublons sont ignorés. L'import est cumulatif (n'efface pas les cotes existantes).
        </p>
      </div>

      {/* Liste */}
      <div className="flex items-center justify-between mb-3">
        <span className="text-sm text-gray-500">{cotes.length} cote{cotes.length !== 1 ? 's' : ''} enregistrée{cotes.length !== 1 ? 's' : ''}</span>
      </div>

      <div className="bg-white rounded-2xl border border-gray-100 overflow-hidden">
        {cotes.length === 0 ? (
          <div className="py-14 text-center text-gray-300 text-sm">
            <Tag size={32} className="mx-auto mb-2 opacity-40" />
            Aucune cote : ajoutez-en une ou importez un CSV
          </div>
        ) : (
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-gray-100 text-xs text-gray-400 uppercase tracking-wide">
                <SortHeader label="Cote" sortKey="cote" sort={sort} onSort={sortBy} className="px-4 py-3 text-left font-medium" />
                <SortHeader label="Description" sortKey="description" sort={sort} onSort={sortBy} className="px-4 py-3 text-left font-medium" />
                <th className="px-4 py-3 w-10"></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-50">
              {sorted.map(c => (
                <tr key={c.id} className="hover:bg-gray-50">
                  <td className="px-4 py-2.5 font-mono font-medium text-gray-800">{c.cote}</td>
                  <td className="px-4 py-2.5 text-gray-500">{c.description || <span className="text-gray-300">-</span>}</td>
                  <td className="px-4 py-2.5">
                    <button onClick={() => deleteMut.mutate(c.id)}
                      className="p-1 text-gray-300 hover:text-red-400 hover:bg-red-50 rounded">
                      <Trash2 size={13} />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {/* Modal confirmation tout vider */}
      {confirmClear && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-2xl shadow-xl p-6 max-w-sm w-full">
            <div className="flex items-center gap-3 mb-4">
              <AlertTriangle size={20} className="text-amber-500 shrink-0" />
              <h3 className="font-semibold text-gray-900">Vider la liste ?</h3>
            </div>
            <p className="text-sm text-gray-500 mb-6">
              Les {cotes.length} cotes seront supprimées. Cette action est irréversible.
            </p>
            <div className="flex gap-3">
              <button onClick={() => setConfirmClear(false)}
                className="flex-1 px-4 py-2 border border-gray-200 rounded-lg text-sm text-gray-600 hover:bg-gray-50">
                Annuler
              </button>
              <button onClick={() => clearMut.mutate()} disabled={clearMut.isPending}
                className="flex-1 px-4 py-2 bg-red-500 text-white rounded-lg text-sm font-medium hover:bg-red-600">
                {clearMut.isPending ? 'Suppression…' : 'Tout supprimer'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
