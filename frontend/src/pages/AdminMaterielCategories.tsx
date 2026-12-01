import { useState, useId } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { Plus, Edit, Trash2, Package, X } from 'lucide-react'
import { demander } from '../lib/dialogue'

interface Categorie { id: number; nom: string; description: string | null; duree_pret_defaut: number; icone: string; nb_items: number }

const EMPTY = { nom: '', description: '', duree_pret_defaut: 7, icone: 'package' }

export default function AdminMaterielCategories() {
  const uid = useId()
  const qc = useQueryClient()
  const [modal, setModal] = useState<Categorie | typeof EMPTY | null>(null)
  const [form, setForm] = useState({ ...EMPTY })

  const { data: categories = [] } = useQuery<Categorie[]>({
    queryKey: ['materiel-categories'],
    queryFn: () => axios.get('/api/materiel/categories').then(r => r.data),
  })

  const saveMut = useMutation({
    mutationFn: (body: typeof EMPTY) =>
      'id' in modal! && (modal as Categorie).id
        ? axios.put(`/api/materiel/categories/${(modal as Categorie).id}`, body)
        : axios.post('/api/materiel/categories', body),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['materiel-categories'] }); setModal(null) },
  })

  const deleteMut = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/materiel/categories/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['materiel-categories'] }),
  })

  const openEdit = (c: Categorie) => {
    setForm({ nom: c.nom, description: c.description ?? '', duree_pret_defaut: c.duree_pret_defaut, icone: c.icone })
    setModal(c)
  }
  const openNew = () => { setForm({ ...EMPTY }); setModal(EMPTY) }

  return (
    <div className="p-8 max-w-3xl">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Catégories de matériel</h1>
          <p className="text-sm text-gray-400 mt-1">{categories.length} catégorie{categories.length !== 1 ? 's' : ''}</p>
        </div>
        <button onClick={openNew}
          className="flex items-center gap-2 bg-primary text-white px-4 py-2 rounded-lg text-sm font-medium shadow-btn hover:bg-primary/90">
          <Plus size={15} /> Nouvelle catégorie
        </button>
      </div>

      <div className="space-y-2">
        {categories.map(c => (
          <div key={c.id} className="flex items-center gap-4 bg-white rounded-xl border border-gray-100 px-5 py-4 shadow-card">
            <Package size={20} className="text-primary shrink-0" />
            <div className="flex-1 min-w-0">
              <p className="font-semibold text-gray-900">{c.nom}</p>
              {c.description && <p className="text-xs text-gray-400 mt-0.5">{c.description}</p>}
              <p className="text-xs text-gray-400 mt-1">{c.nb_items} item{c.nb_items !== 1 ? 's' : ''} · Prêt {c.duree_pret_defaut}j par défaut</p>
            </div>
            <button onClick={() => openEdit(c)} className="p-1.5 rounded hover:bg-gray-100 text-gray-400 hover:text-primary">
              <Edit size={14} />
            </button>
            <button onClick={async () => { if (await demander(`Supprimer "${c.nom}" ?`)) deleteMut.mutate(c.id) }}
              className="p-1.5 rounded hover:bg-red-50 text-gray-400 hover:text-red-500">
              <Trash2 size={14} />
            </button>
          </div>
        ))}
        {categories.length === 0 && (
          <div className="py-16 text-center text-gray-300 text-sm">
            <Package size={40} className="mx-auto mb-3 opacity-30" />
            Aucune catégorie. Créez-en une pour commencer.
          </div>
        )}
      </div>

      {modal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40" onClick={() => setModal(null)}>
          <div className="bg-white rounded-2xl shadow-2xl p-6 max-w-md w-full mx-4" onClick={e => e.stopPropagation()}>
            <div className="flex items-center justify-between mb-4">
              <h2 className="font-semibold text-gray-900">{'id' in modal ? 'Modifier' : 'Nouvelle'} catégorie</h2>
              <button onClick={() => setModal(null)} className="p-1 rounded hover:bg-gray-100 text-gray-400"><X size={16} /></button>
            </div>
            <div className="space-y-3">
              <div>
                <label htmlFor={`${uid}-1`} className="text-xs text-gray-500 mb-1 block">Nom *</label>
                <input id={`${uid}-1`} value={form.nom} onChange={e => setForm(f => ({ ...f, nom: e.target.value }))}
                  className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary" autoFocus />
              </div>
              <div>
                <label htmlFor={`${uid}-2`} className="text-xs text-gray-500 mb-1 block">Description</label>
                <input id={`${uid}-2`} value={form.description} onChange={e => setForm(f => ({ ...f, description: e.target.value }))}
                  className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary" />
              </div>
              <div>
                <label htmlFor={`${uid}-3`} className="text-xs text-gray-500 mb-1 block">Durée de prêt par défaut (jours)</label>
                <input id={`${uid}-3`} type="number" value={form.duree_pret_defaut} onChange={e => setForm(f => ({ ...f, duree_pret_defaut: Number(e.target.value) }))}
                  className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary" />
              </div>
              <div className="flex gap-3 pt-2">
                <button onClick={() => setModal(null)} className="flex-1 px-4 py-2 border border-gray-200 rounded-lg text-sm text-gray-600 hover:bg-gray-50">Annuler</button>
                <button onClick={() => saveMut.mutate(form)} disabled={!form.nom.trim()}
                  className="flex-1 px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-40">Enregistrer</button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
