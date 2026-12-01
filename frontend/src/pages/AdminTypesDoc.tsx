import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { Plus, Save, Trash2, X, GripVertical } from 'lucide-react'
import SortHeader from '../components/SortHeader'
import { useSort } from '../hooks/useSort'
import { demander } from '../lib/dialogue'

interface TypeDoc { id: number; code: string; label: string; icone: string; ordre: number; actif: number }

export default function AdminTypesDoc() {
  const qc = useQueryClient()
  const [editId, setEditId] = useState<number | null>(null)
  const [form, setForm] = useState({ code: '', label: '', icone: '', ordre: 0 })
  const [showNew, setShowNew] = useState(false)

  const { data: types = [] } = useQuery<TypeDoc[]>({
    queryKey: ['types-doc-exemplaire'],
    queryFn: () => axios.get('/api/types-doc-exemplaire?actif_only=false').then(r => r.data),
  })
  const { sorted, sort, toggle: sortBy } = useSort<TypeDoc>(types)

  const saveMut = useMutation({
    mutationFn: (body: { id?: number; code: string; label: string; icone: string; ordre: number; actif: boolean }) =>
      body.id
        ? axios.put(`/api/types-doc-exemplaire/${body.id}`, body)
        : axios.post('/api/types-doc-exemplaire', body),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['types-doc-exemplaire'] })
      setEditId(null); setShowNew(false); setForm({ code: '', label: '', icone: '', ordre: 0 })
    },
  })

  const deleteMut = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/types-doc-exemplaire/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['types-doc-exemplaire'] }),
  })

  const startEdit = (t: TypeDoc) => {
    setEditId(t.id)
    setForm({ code: t.code, label: t.label, icone: t.icone || '', ordre: t.ordre })
  }

  return (
    <div className="p-8 max-w-3xl">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-xl font-bold text-gray-900">Types de document (exemplaire)</h1>
          <p className="text-sm text-gray-400 mt-1">Liste paramétrable des types de support physique</p>
        </div>
        <button onClick={() => { setShowNew(true); setForm({ code: '', label: '', icone: '', ordre: types.length + 1 }) }}
          className="flex items-center gap-1.5 bg-primary text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-primary/90">
          <Plus size={14} /> Ajouter
        </button>
      </div>

      <div className="bg-white rounded-2xl shadow-card overflow-hidden">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-gray-100 text-xs text-gray-500 uppercase tracking-wide">
              <SortHeader label="Ordre" sortKey="ordre" sort={sort} onSort={sortBy} className="px-4 py-3 text-left w-12" />
              <SortHeader label="Code" sortKey="code" sort={sort} onSort={sortBy} className="px-4 py-3 text-left" />
              <SortHeader label="Libellé" sortKey="label" sort={sort} onSort={sortBy} className="px-4 py-3 text-left" />
              <SortHeader label="Icône" sortKey="icone" sort={sort} onSort={sortBy} className="px-4 py-3 text-left w-16" />
              <SortHeader label="Actif" sortKey="actif" sort={sort} onSort={sortBy} className="px-4 py-3 text-left w-16" />
              <th className="px-4 py-3 w-24"></th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-50">
            {showNew && (
              <tr className="bg-primary/5">
                <td className="px-4 py-2">
                  <input type="number" value={form.ordre} onChange={e => setForm(f => ({ ...f, ordre: Number(e.target.value) }))}
                    className="w-12 text-xs border border-gray-200 rounded px-2 py-1" />
                </td>
                <td className="px-4 py-2">
                  <input value={form.code} onChange={e => setForm(f => ({ ...f, code: e.target.value }))}
                    placeholder="code_technique" className="text-sm border border-gray-200 rounded px-2 py-1 w-full font-mono" autoFocus />
                </td>
                <td className="px-4 py-2">
                  <input value={form.label} onChange={e => setForm(f => ({ ...f, label: e.target.value }))}
                    placeholder="Libellé affiché" className="text-sm border border-gray-200 rounded px-2 py-1 w-full" />
                </td>
                <td className="px-4 py-2">
                  <input value={form.icone} onChange={e => setForm(f => ({ ...f, icone: e.target.value }))}
                    placeholder="📖" className="text-sm border border-gray-200 rounded px-2 py-1 w-12" />
                </td>
                <td></td>
                <td className="px-4 py-2 text-right">
                  <button onClick={() => saveMut.mutate({ ...form, actif: true })}
                    disabled={!form.code.trim() || !form.label.trim()}
                    className="text-xs text-primary hover:underline disabled:opacity-40 mr-2">Enregistrer</button>
                  <button onClick={() => setShowNew(false)} className="text-xs text-gray-400">Annuler</button>
                </td>
              </tr>
            )}
            {sorted.map(t => (
              <tr key={t.id} className={t.actif ? '' : 'opacity-50'}>
                {editId === t.id ? (
                  <>
                    <td className="px-4 py-2">
                      <input type="number" value={form.ordre} onChange={e => setForm(f => ({ ...f, ordre: Number(e.target.value) }))}
                        className="w-12 text-xs border border-gray-200 rounded px-2 py-1" />
                    </td>
                    <td className="px-4 py-2">
                      <input value={form.code} onChange={e => setForm(f => ({ ...f, code: e.target.value }))}
                        className="text-sm border border-gray-200 rounded px-2 py-1 w-full font-mono" />
                    </td>
                    <td className="px-4 py-2">
                      <input value={form.label} onChange={e => setForm(f => ({ ...f, label: e.target.value }))}
                        className="text-sm border border-gray-200 rounded px-2 py-1 w-full" />
                    </td>
                    <td className="px-4 py-2">
                      <input value={form.icone} onChange={e => setForm(f => ({ ...f, icone: e.target.value }))}
                        className="text-sm border border-gray-200 rounded px-2 py-1 w-12" />
                    </td>
                    <td className="px-4 py-2">
                      <input type="checkbox" checked={!!t.actif}
                        onChange={() => saveMut.mutate({ id: t.id, ...form, actif: !t.actif })}
                        className="rounded" />
                    </td>
                    <td className="px-4 py-2 text-right">
                      <button onClick={() => saveMut.mutate({ id: t.id, ...form, actif: !!t.actif })}
                        className="text-xs text-primary hover:underline mr-2">OK</button>
                      <button onClick={() => setEditId(null)} className="text-xs text-gray-400">Annuler</button>
                    </td>
                  </>
                ) : (
                  <>
                    <td className="px-4 py-3 text-xs text-gray-400">{t.ordre}</td>
                    <td className="px-4 py-3 font-mono text-xs text-gray-600">{t.code}</td>
                    <td className="px-4 py-3 font-medium text-gray-800">{t.icone} {t.label}</td>
                    <td className="px-4 py-3 text-center">{t.icone || ''}</td>
                    <td className="px-4 py-3">
                      <span className={t.actif ? 'text-green-500 text-xs' : 'text-red-400 text-xs'}>
                        {t.actif ? 'Oui' : 'Non'}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <button onClick={() => startEdit(t)} className="text-xs text-gray-400 hover:text-primary mr-2">Modifier</button>
                      <button onClick={async () => { if (await demander(`Supprimer "${t.label}" ?`)) deleteMut.mutate(t.id) }}
                        className="text-xs text-gray-300 hover:text-red-500"><Trash2 size={12} /></button>
                    </td>
                  </>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
