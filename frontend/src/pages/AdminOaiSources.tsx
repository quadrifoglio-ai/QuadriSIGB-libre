import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { Plus, Trash2, Edit2, X, Download, Globe, CheckCircle2, XCircle } from 'lucide-react'
import SortHeader from '../components/SortHeader'
import { useSort } from '../hooks/useSort'
import { demander } from '../lib/dialogue'

interface OaiSource {
  id: number
  nom: string
  base_url: string
  metadata_prefix: string
  set_spec: string | null
  from_date: string | null
  frequence_jours: number
  actif: boolean | number
  dernier_moisson: string | null
  notices_importees: number
}

const EMPTY: Partial<OaiSource> = {
  nom: '', base_url: '', metadata_prefix: 'oai_dc', set_spec: '', from_date: '', frequence_jours: 0, actif: true,
}

export default function AdminOaiSources() {
  const qc = useQueryClient()
  const [editing, setEditing] = useState<Partial<OaiSource> | null>(null)
  const [showForm, setShowForm] = useState(false)
  const [msg, setMsg] = useState('')

  const { data: sources = [], isLoading } = useQuery<OaiSource[]>({
    queryKey: ['oai-sources'],
    queryFn: () => axios.get('/api/oai-sources').then(r => r.data),
  })
  const { sorted, sort, toggle: sortBy } = useSort<OaiSource>(sources)

  const saveMut = useMutation({
    mutationFn: (data: Partial<OaiSource>) =>
      data.id ? axios.put(`/api/oai-sources/${data.id}`, data) : axios.post('/api/oai-sources', data),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['oai-sources'] }); setShowForm(false); setEditing(null) },
  })
  const delMut = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/oai-sources/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['oai-sources'] }),
  })
  const harvestMut = useMutation({
    mutationFn: (id: number) => axios.post(`/api/oai-sources/${id}/moissonner`).then(r => r.data),
    onSuccess: (data) => { setMsg(`Moissonnage terminé : ${data.imported} notice(s) importée(s), ${data.skipped} ignorée(s).`); qc.invalidateQueries({ queryKey: ['oai-sources'] }) },
    onError: (e: any) => setMsg(e?.response?.data?.detail || 'Échec du moissonnage'),
  })

  function openNew() { setEditing({ ...EMPTY }); setShowForm(true) }
  function openEdit(s: OaiSource) { setEditing({ ...s, actif: !!s.actif }); setShowForm(true) }

  return (
    <div className="p-6 max-w-5xl mx-auto">
      <div className="flex items-center justify-between mb-2">
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-2"><Globe className="text-primary" /> Sources OAI moissonnées</h1>
        <button onClick={openNew} className="flex items-center gap-1 bg-primary text-white px-3 py-2 rounded-lg text-sm font-semibold"><Plus size={16} /> Ajouter une source</button>
      </div>
      <p className="text-sm text-gray-500 mb-4">Entrepôts OAI-PMH distants moissonnés vers le catalogue (format <code>oai_dc</code> universel, ou MARCXML). Le moissonnage automatique s'exécute chaque nuit pour les sources actives à fréquence définie.</p>

      {msg && <div className="bg-blue-50 border border-blue-200 text-blue-800 text-sm px-3 py-2 rounded-lg mb-3 flex justify-between"><span>{msg}</span><button onClick={() => setMsg('')}><X size={16} /></button></div>}

      <div className="bg-white border border-gray-200 rounded-xl overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 text-gray-500 text-xs uppercase">
            <tr>
              <SortHeader label="Nom" sortKey="nom" sort={sort} onSort={sortBy} className="text-left px-3 py-2" />
              <SortHeader label="Format" sortKey="metadata_prefix" sort={sort} onSort={sortBy} className="text-left px-3 py-2" />
              <SortHeader label="Fréquence" sortKey="frequence_jours" sort={sort} onSort={sortBy} className="text-left px-3 py-2" />
              <SortHeader label="Dernier moissonnage" sortKey="dernier_moisson" sort={sort} onSort={sortBy} className="text-left px-3 py-2" />
              <SortHeader label="Importées" sortKey="notices_importees" sort={sort} onSort={sortBy} className="text-right px-3 py-2" />
              <th className="px-3 py-2"></th>
            </tr>
          </thead>
          <tbody>
            {isLoading && <tr><td colSpan={6} className="text-center py-6 text-gray-400">Chargement…</td></tr>}
            {!isLoading && sources.length === 0 && <tr><td colSpan={6} className="text-center py-6 text-gray-400">Aucune source déclarée</td></tr>}
            {sorted.map(s => (
              <tr key={s.id} className="border-t border-gray-100 hover:bg-gray-50">
                <td className="px-3 py-2">
                  <div className="font-medium text-gray-900 flex items-center gap-1">
                    {s.actif ? <CheckCircle2 size={14} className="text-green-500" /> : <XCircle size={14} className="text-gray-300" />}
                    {s.nom}
                  </div>
                  <div className="text-xs text-gray-400 truncate max-w-md">{s.base_url}{s.set_spec ? ` · set:${s.set_spec}` : ''}</div>
                </td>
                <td className="px-3 py-2 text-gray-600">{s.metadata_prefix}</td>
                <td className="px-3 py-2 text-gray-600">{s.frequence_jours > 0 ? `tous les ${s.frequence_jours} j` : 'manuel'}</td>
                <td className="px-3 py-2 text-gray-600">{s.dernier_moisson ? new Date(s.dernier_moisson).toLocaleString('fr-FR') : ''}</td>
                <td className="px-3 py-2 text-right text-gray-700">{s.notices_importees}</td>
                <td className="px-3 py-2">
                  <div className="flex items-center gap-1 justify-end">
                    <button onClick={() => harvestMut.mutate(s.id)} disabled={harvestMut.isPending}
                      className="text-xs px-2 py-1 rounded border border-primary/30 text-primary hover:bg-primary/5 flex items-center gap-1 disabled:opacity-50">
                      <Download size={13} /> Moissonner
                    </button>
                    <button onClick={() => openEdit(s)} className="text-gray-400 hover:text-gray-700 p-1"><Edit2 size={14} /></button>
                    <button onClick={async () => { if (await demander('Supprimer cette source ?')) delMut.mutate(s.id) }} className="text-gray-300 hover:text-red-500 p-1"><Trash2 size={14} /></button>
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
              <h2 className="text-lg font-bold">{editing.id ? 'Modifier' : 'Nouvelle'} source OAI</h2>
              <button onClick={() => setShowForm(false)}><X size={20} className="text-gray-400" /></button>
            </div>
            <div className="space-y-3">
              <label className="block"><span className="text-xs font-semibold text-gray-500">Nom</span>
                <input className="input" value={editing.nom || ''} onChange={e => setEditing({ ...editing, nom: e.target.value })} /></label>
              <label className="block"><span className="text-xs font-semibold text-gray-500">URL de base OAI</span>
                <input className="input" placeholder="https://entrepot.exemple.fr/oai" value={editing.base_url || ''} onChange={e => setEditing({ ...editing, base_url: e.target.value })} /></label>
              <div className="grid grid-cols-2 gap-3">
                <label className="block"><span className="text-xs font-semibold text-gray-500">Format de métadonnées</span>
                  <select className="input" value={editing.metadata_prefix || 'oai_dc'} onChange={e => setEditing({ ...editing, metadata_prefix: e.target.value })}>
                    <option value="oai_dc">oai_dc (Dublin Core)</option>
                    <option value="marcxml">marcxml</option>
                  </select></label>
                <label className="block"><span className="text-xs font-semibold text-gray-500">Set (optionnel)</span>
                  <input className="input" value={editing.set_spec || ''} onChange={e => setEditing({ ...editing, set_spec: e.target.value })} /></label>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <label className="block"><span className="text-xs font-semibold text-gray-500">Depuis (moissonnage incrémental)</span>
                  <input type="date" className="input" value={editing.from_date || ''} onChange={e => setEditing({ ...editing, from_date: e.target.value })} /></label>
                <label className="block"><span className="text-xs font-semibold text-gray-500">Fréquence auto (jours, 0 = manuel)</span>
                  <input type="number" min={0} className="input" value={editing.frequence_jours ?? 0} onChange={e => setEditing({ ...editing, frequence_jours: Number(e.target.value) })} /></label>
              </div>
              <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={!!editing.actif} onChange={e => setEditing({ ...editing, actif: e.target.checked })} /> Source active</label>
            </div>
            <div className="flex justify-end gap-2 mt-5">
              <button onClick={() => setShowForm(false)} className="px-4 py-2 text-sm text-gray-600">Annuler</button>
              <button onClick={() => saveMut.mutate(editing)} disabled={saveMut.isPending || !editing.nom || !editing.base_url}
                className="px-4 py-2 bg-primary text-white rounded-lg text-sm font-semibold disabled:opacity-50">Enregistrer</button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
