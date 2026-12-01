import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { Plus, Trash2, Edit2, X, Rss, CheckCircle2, XCircle } from 'lucide-react'
import SortHeader from '../components/SortHeader'
import { useSort } from '../hooks/useSort'
import { demander } from '../lib/dialogue'

interface Source {
  id: number; nom: string; url: string; actif: boolean | number; position: number
}
const EMPTY: Partial<Source> = { nom: '', url: '', actif: true, position: 0 }

export default function AdminRssExternes() {
  const qc = useQueryClient()
  const [editing, setEditing] = useState<Partial<Source> | null>(null)
  const [showForm, setShowForm] = useState(false)

  const { data: sources = [], isLoading } = useQuery<Source[]>({
    queryKey: ['rss-externes'],
    queryFn: () => axios.get('/api/admin/rss-externes').then(r => r.data),
  })
  const { sorted, sort, toggle: sortBy } = useSort<Source>(sources)
  const saveMut = useMutation({
    mutationFn: (d: Partial<Source>) =>
      d.id ? axios.put(`/api/admin/rss-externes/${d.id}`, d) : axios.post('/api/admin/rss-externes', d),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['rss-externes'] }); setShowForm(false); setEditing(null) },
  })
  const delMut = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/admin/rss-externes/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['rss-externes'] }),
  })

  return (
    <div className="p-6 max-w-4xl mx-auto">
      <div className="flex items-center justify-between mb-2">
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-2"><Rss className="text-primary" /> Flux RSS externes (actualités portail)</h1>
        <button onClick={() => { setEditing({ ...EMPTY }); setShowForm(true) }} className="flex items-center gap-1 bg-primary text-white px-3 py-2 rounded-lg text-sm font-semibold"><Plus size={16} /> Ajouter un flux</button>
      </div>
      <p className="text-sm text-gray-500 mb-4">Flux RSS/Atom externes (site de la collectivité, partenaires culturels, réseaux documentaires…) agrégés en encart d'actualités sur le portail public. Mise en cache 15 min.</p>

      <div className="bg-white border border-gray-200 rounded-xl overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 text-gray-500 text-xs uppercase">
            <tr><SortHeader label="Nom" sortKey="nom" sort={sort} onSort={sortBy} className="text-left px-3 py-2" /><SortHeader label="URL du flux" sortKey="url" sort={sort} onSort={sortBy} className="text-left px-3 py-2" /><th className="px-3 py-2"></th></tr>
          </thead>
          <tbody>
            {isLoading && <tr><td colSpan={3} className="text-center py-6 text-gray-400">Chargement…</td></tr>}
            {!isLoading && sources.length === 0 && <tr><td colSpan={3} className="text-center py-6 text-gray-400">Aucun flux déclaré</td></tr>}
            {sorted.map(s => (
              <tr key={s.id} className="border-t border-gray-100 hover:bg-gray-50">
                <td className="px-3 py-2 font-medium text-gray-900 flex items-center gap-1">
                  {s.actif ? <CheckCircle2 size={14} className="text-green-500" /> : <XCircle size={14} className="text-gray-300" />}{s.nom}
                </td>
                <td className="px-3 py-2 text-gray-400 truncate max-w-md">{s.url}</td>
                <td className="px-3 py-2">
                  <div className="flex items-center gap-1 justify-end">
                    <button onClick={() => { setEditing({ ...s, actif: !!s.actif }); setShowForm(true) }} className="text-gray-400 hover:text-gray-700 p-1"><Edit2 size={14} /></button>
                    <button onClick={async () => { if (await demander('Supprimer ce flux ?')) delMut.mutate(s.id) }} className="text-gray-300 hover:text-red-500 p-1"><Trash2 size={14} /></button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {showForm && editing && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4" onClick={() => setShowForm(false)}>
          <div className="bg-white rounded-xl shadow-xl w-full max-w-lg p-5" onClick={e => e.stopPropagation()}>
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-lg font-bold">{editing.id ? 'Modifier' : 'Nouveau'} flux RSS externe</h2>
              <button onClick={() => setShowForm(false)}><X size={20} className="text-gray-400" /></button>
            </div>
            <div className="space-y-3">
              <label className="block"><span className="text-xs font-semibold text-gray-500">Nom</span>
                <input className="input" value={editing.nom || ''} onChange={e => setEditing({ ...editing, nom: e.target.value })} /></label>
              <label className="block"><span className="text-xs font-semibold text-gray-500">URL du flux RSS/Atom</span>
                <input className="input" placeholder="https://www.justice.gouv.fr/rss.xml" value={editing.url || ''} onChange={e => setEditing({ ...editing, url: e.target.value })} /></label>
              <div className="grid grid-cols-2 gap-3">
                <label className="block"><span className="text-xs font-semibold text-gray-500">Position</span>
                  <input type="number" className="input" value={editing.position ?? 0} onChange={e => setEditing({ ...editing, position: Number(e.target.value) })} /></label>
                <label className="flex items-center gap-2 text-sm mt-5"><input type="checkbox" checked={!!editing.actif} onChange={e => setEditing({ ...editing, actif: e.target.checked })} /> Actif</label>
              </div>
            </div>
            <div className="flex justify-end gap-2 mt-5">
              <button onClick={() => setShowForm(false)} className="px-4 py-2 text-sm text-gray-600">Annuler</button>
              <button onClick={() => saveMut.mutate(editing)} disabled={saveMut.isPending || !editing.nom || !editing.url}
                className="px-4 py-2 bg-primary text-white rounded-lg text-sm font-semibold disabled:opacity-50">Enregistrer</button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
