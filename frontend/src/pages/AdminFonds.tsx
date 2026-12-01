import { useState, useId } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from '../lib/api'
import { Plus, Pencil, Trash2, Check, X, Layers } from 'lucide-react'
import SortHeader from '../components/SortHeader'
import { useSort } from '../hooks/useSort'
import { demander } from '../lib/dialogue'

interface Fonds { id: number; code: string; nom: string; description?: string; position: number; nb_exemplaires: number }

export default function AdminFonds() {
  const uid = useId()
  const qc = useQueryClient()
  const { data: fonds = [] } = useQuery({ queryKey: ['fonds'], queryFn: () => api.get('/fonds').then(r => r.data) })
  const { sorted, sort, toggle: sortBy } = useSort<Fonds>(fonds as Fonds[])
  const [modal, setModal] = useState<null | 'create' | Fonds>(null)
  const [form, setForm] = useState({ code: '', nom: '', description: '', position: 0 })

  const createMut = useMutation({
    mutationFn: (d: any) => api.post('/fonds', d),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['fonds'] }); setModal(null) }
  })
  const updateMut = useMutation({
    mutationFn: (d: any) => api.put(`/fonds/${(modal as Fonds).id}`, d),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['fonds'] }); setModal(null) }
  })
  const deleteMut = useMutation({
    mutationFn: (id: number) => api.delete(`/fonds/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['fonds'] })
  })

  function openCreate() {
    setForm({ code: '', nom: '', description: '', position: fonds.length }); setModal('create')
  }
  function openEdit(f: Fonds) {
    setForm({ code: f.code, nom: f.nom, description: f.description || '', position: f.position }); setModal(f)
  }
  function save() {
    if (modal === 'create') createMut.mutate(form)
    else updateMut.mutate(form)
  }

  return (
    <div className="p-6 max-w-3xl mx-auto">
      <div className="flex items-center justify-between mb-6">
        <div className="flex items-center gap-3">
          <Layers className="text-primary" size={22} />
          <h1 className="text-xl font-bold text-gray-800">Fonds documentaires</h1>
        </div>
        <button onClick={openCreate}
          className="flex items-center gap-2 bg-primary text-white px-4 py-2 rounded-xl text-sm font-semibold">
          <Plus size={15} /> Nouveau fonds
        </button>
      </div>

      <div className="bg-white border rounded-xl overflow-hidden">
        <table className="w-full text-sm">
          <thead>
            <tr className="bg-gray-50 border-b text-left">
              <SortHeader label="Code" sortKey="code" sort={sort} onSort={sortBy} className="px-4 py-3 text-xs font-semibold text-gray-500 uppercase" />
              <SortHeader label="Nom" sortKey="nom" sort={sort} onSort={sortBy} className="px-4 py-3 text-xs font-semibold text-gray-500 uppercase" />
              <SortHeader label="Description" sortKey="description" sort={sort} onSort={sortBy} className="px-4 py-3 text-xs font-semibold text-gray-500 uppercase" />
              <SortHeader label="Exemplaires" sortKey="nb_exemplaires" sort={sort} onSort={sortBy} className="px-4 py-3 text-xs font-semibold text-gray-500 uppercase text-right" />
              <th className="w-20" />
            </tr>
          </thead>
          <tbody className="divide-y">
            {sorted.map(f => (
              <tr key={f.id} className="hover:bg-gray-50">
                <td className="px-4 py-3 font-mono text-xs text-primary font-medium">{f.code}</td>
                <td className="px-4 py-3 font-medium text-gray-800">{f.nom}</td>
                <td className="px-4 py-3 text-xs text-gray-500 truncate max-w-xs">{f.description || ''}</td>
                <td className="px-4 py-3 text-right text-gray-600">{f.nb_exemplaires}</td>
                <td className="px-4 py-3">
                  <div className="flex items-center gap-1 justify-end">
                    <button onClick={() => openEdit(f)} className="p-1.5 rounded-lg text-gray-400 hover:text-primary hover:bg-primary/5">
                      <Pencil size={13} />
                    </button>
                    <button onClick={async () => { if (await demander(`Supprimer le fonds "${f.nom}" ?`)) deleteMut.mutate(f.id) }}
                      className="p-1.5 rounded-lg text-gray-400 hover:text-red-500 hover:bg-red-50">
                      <Trash2 size={13} />
                    </button>
                  </div>
                </td>
              </tr>
            ))}
            {fonds.length === 0 && (
              <tr><td colSpan={5} className="px-4 py-8 text-center text-gray-400 text-sm">Aucun fonds défini</td></tr>
            )}
          </tbody>
        </table>
      </div>

      {/* Modal */}
      {modal && (
        <div className="fixed inset-0 bg-black/30 flex items-center justify-center z-50" onClick={() => setModal(null)}>
          <div className="bg-white rounded-2xl shadow-xl w-full max-w-md" onClick={e => e.stopPropagation()}>
            <div className="px-6 py-4 border-b border-gray-100">
              <h2 className="font-semibold text-gray-800">{modal === 'create' ? 'Nouveau fonds' : 'Modifier le fonds'}</h2>
            </div>
            <div className="px-6 py-5 space-y-4">
              <div>
                <label htmlFor={`${uid}-1`} className="text-xs font-medium text-gray-600 block mb-1">Code</label>
                <input id={`${uid}-1`} value={form.code} onChange={e => setForm(f => ({ ...f, code: e.target.value }))}
                  placeholder="ROM, BD, GC, DVD…" className="w-full border rounded-lg px-3 py-2 text-sm" />
              </div>
              <div>
                <label htmlFor={`${uid}-2`} className="text-xs font-medium text-gray-600 block mb-1">Nom</label>
                <input id={`${uid}-2`} value={form.nom} onChange={e => setForm(f => ({ ...f, nom: e.target.value }))}
                  placeholder="Romans, Bandes dessinées…" className="w-full border rounded-lg px-3 py-2 text-sm" />
              </div>
              <div>
                <label htmlFor={`${uid}-3`} className="text-xs font-medium text-gray-600 block mb-1">Description</label>
                <input id={`${uid}-3`} value={form.description} onChange={e => setForm(f => ({ ...f, description: e.target.value }))}
                  className="w-full border rounded-lg px-3 py-2 text-sm" />
              </div>
            </div>
            <div className="flex justify-end gap-3 px-6 py-4 border-t border-gray-100">
              <button onClick={() => setModal(null)} className="px-4 py-2 text-sm text-gray-500">Annuler</button>
              <button onClick={save} disabled={!form.code || !form.nom}
                className="flex items-center gap-2 bg-primary text-white px-4 py-2 rounded-lg text-sm font-medium disabled:opacity-60">
                <Check size={14} /> Enregistrer
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
