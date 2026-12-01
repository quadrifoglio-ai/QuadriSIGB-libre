import { useState, useId } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { searchApi, SearchFacet } from '../lib/api'
import { ZONES } from '../lib/unimarc'
import { Plus, Trash2, Save, RefreshCw, ToggleLeft, ToggleRight } from 'lucide-react'
import { demander } from '../lib/dialogue'

export default function AdminFacettes() {
  const uid = useId()
  const qc = useQueryClient()
  const { data: facets = [] } = useQuery({ queryKey: ['facets'], queryFn: searchApi.listFacets })

  const [adding, setAdding] = useState(false)
  const [form, setForm] = useState({ zone_code: '606', sous_zone_code: 'a', label: '', facet_key: '', actif: true })

  const createMut = useMutation({
    mutationFn: searchApi.createFacet,
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['facets'] }); setAdding(false); setForm({ zone_code: '606', sous_zone_code: 'a', label: '', facet_key: '', actif: true }) },
  })
  const updateMut = useMutation({
    mutationFn: ({ id, data }: { id: number; data: Partial<SearchFacet> }) => searchApi.updateFacet(id, data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['facets'] }),
  })
  const deleteMut = useMutation({
    mutationFn: searchApi.deleteFacet,
    onSuccess: () => qc.invalidateQueries({ queryKey: ['facets'] }),
  })
  const reindexMut = useMutation({
    mutationFn: searchApi.reindex,
  })

  const zoneOptions = ZONES.filter(z => z.sousZones.length > 0)

  return (
    <div className="p-8 max-w-2xl">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Facettes de recherche</h1>
          <p className="text-sm text-gray-500 mt-1">Configurez les filtres disponibles dans la page Recherche</p>
        </div>
        <div className="flex gap-2">
          <button
            onClick={() => reindexMut.mutate()}
            disabled={reindexMut.isPending}
            className="flex items-center gap-2 border border-gray-200 text-gray-600 px-3 py-2 rounded-lg text-sm hover:border-primary hover:text-primary"
          >
            <RefreshCw size={14} className={reindexMut.isPending ? 'animate-spin' : ''} />
            {reindexMut.isPending ? 'Réindexation…' : 'Réindexer tout'}
          </button>
          <button
            onClick={() => setAdding(true)}
            className="flex items-center gap-2 bg-primary text-white px-4 py-2 rounded-lg text-sm font-medium shadow-btn hover:bg-primary-700"
          >
            <Plus size={14} /> Ajouter
          </button>
        </div>
      </div>

      {reindexMut.isSuccess && (
        <div className="mb-4 text-sm text-green-700 bg-green-50 border border-green-200 rounded-lg px-4 py-2">
          Réindexation terminée : {String((reindexMut.data as Record<string, unknown>)?.indexed ?? 0)} notices indexées.
        </div>
      )}

      {adding && (
        <div className="bg-primary/5 border border-primary/20 rounded-xl p-5 mb-6 space-y-3">
          <h3 className="text-sm font-semibold text-gray-700">Nouvelle facette</h3>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label htmlFor={`${uid}-1`} className="text-xs font-medium text-gray-500 block mb-1">Zone UNIMARC</label>
              <select id={`${uid}-1`} value={form.zone_code} onChange={e => setForm(f => ({ ...f, zone_code: e.target.value }))}
                className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm">
                {zoneOptions.map(z => <option key={z.code} value={z.code}>{z.code} : {z.label}</option>)}
              </select>
            </div>
            <div>
              <label htmlFor={`${uid}-2`} className="text-xs font-medium text-gray-500 block mb-1">Sous-zone</label>
              <select id={`${uid}-2`} value={form.sous_zone_code} onChange={e => setForm(f => ({ ...f, sous_zone_code: e.target.value }))}
                className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm">
                {(ZONES.find(z => z.code === form.zone_code)?.sousZones ?? []).map(sz => (
                  <option key={sz.code} value={sz.code}>${sz.code} : {sz.label}</option>
                ))}
              </select>
            </div>
            <div>
              <label htmlFor={`${uid}-3`} className="text-xs font-medium text-gray-500 block mb-1">Label affiché</label>
              <input id={`${uid}-3`} value={form.label} onChange={e => setForm(f => ({ ...f, label: e.target.value }))}
                placeholder="ex: Éditeur" className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm" />
            </div>
            <div>
              <label htmlFor={`${uid}-4`} className="text-xs font-medium text-gray-500 block mb-1">Clé interne (unique)</label>
              <input id={`${uid}-4`} value={form.facet_key} onChange={e => setForm(f => ({ ...f, facet_key: e.target.value }))}
                placeholder="ex: editeur" className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm font-mono" />
            </div>
          </div>
          <div className="flex gap-2">
            <button onClick={() => createMut.mutate(form)} disabled={!form.label || !form.facet_key}
              className="flex items-center gap-2 bg-primary text-white px-4 py-2 rounded-lg text-sm font-medium disabled:opacity-40">
              <Save size={14} /> Créer
            </button>
            <button onClick={() => setAdding(false)} className="px-4 py-2 text-sm text-gray-500 hover:text-gray-700">Annuler</button>
          </div>
        </div>
      )}

      <div className="bg-white rounded-xl shadow-card overflow-hidden">
        {facets.map((f, i) => (
          <div key={f.id} className={`flex items-center gap-4 px-5 py-3.5 ${i < facets.length - 1 ? 'border-b border-gray-50' : ''}`}>
            <div className="flex-1">
              <span className="text-sm font-medium text-gray-900">{f.label}</span>
              <span className="text-xs text-gray-400 ml-2 font-mono">{f.zone_code}${f.sous_zone_code} → {f.facet_key}</span>
            </div>
            <button
              onClick={() => updateMut.mutate({ id: f.id, data: { ...f, actif: !f.actif } })}
              className={f.actif ? 'text-primary' : 'text-gray-300'}
            >
              {f.actif ? <ToggleRight size={22} /> : <ToggleLeft size={22} />}
            </button>
            <button onClick={async () => { if (await demander(`Supprimer "${f.label}" ?`)) deleteMut.mutate(f.id) }}
              className="p-1.5 rounded hover:bg-red-50 text-gray-300 hover:text-red-500">
              <Trash2 size={14} />
            </button>
          </div>
        ))}
      </div>
    </div>
  )
}
