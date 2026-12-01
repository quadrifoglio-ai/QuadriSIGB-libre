import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { Plus, Trash2, Edit2, X, KeyRound, Check } from 'lucide-react'
import SortHeader from '../components/SortHeader'
import { useSort } from '../hooks/useSort'
import { demander } from '../lib/dialogue'

interface Contrat {
  id: number; nom: string
  consultation: number; acces_br: number; dl_br: number; dl_hd: number
  impression: number; sans_filigrane: number
  defaut_anonyme: number; defaut_authentifie: number
}
const DROITS: { k: keyof Contrat; label: string }[] = [
  { k: 'consultation', label: 'Consultation notice' },
  { k: 'acces_br', label: 'Accès image (BR)' },
  { k: 'dl_br', label: 'Téléchargement BR' },
  { k: 'dl_hd', label: 'Téléchargement HD' },
  { k: 'impression', label: 'Impression' },
  { k: 'sans_filigrane', label: 'Sans filigrane' },
]
const EMPTY: any = { nom: '', consultation: true, acces_br: true, dl_br: false, dl_hd: false, impression: false, sans_filigrane: false, defaut_anonyme: false, defaut_authentifie: false }

export default function AdminDamContrats() {
  const qc = useQueryClient()
  const [editing, setEditing] = useState<any>(null)
  const [showForm, setShowForm] = useState(false)

  const { data: contrats = [], isLoading } = useQuery<Contrat[]>({
    queryKey: ['dam-contrats'],
    queryFn: () => axios.get('/api/admin/dam-contrats').then(r => r.data),
  })
  const { sorted, sort, toggle: sortBy } = useSort<Contrat>(contrats)
  const saveMut = useMutation({
    mutationFn: (d: any) => d.id ? axios.put(`/api/admin/dam-contrats/${d.id}`, d) : axios.post('/api/admin/dam-contrats', d),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['dam-contrats'] }); setShowForm(false); setEditing(null) },
  })
  const delMut = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/admin/dam-contrats/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['dam-contrats'] }),
  })

  const toBool = (c: Contrat) => ({ ...c, consultation: !!c.consultation, acces_br: !!c.acces_br, dl_br: !!c.dl_br, dl_hd: !!c.dl_hd, impression: !!c.impression, sans_filigrane: !!c.sans_filigrane, defaut_anonyme: !!c.defaut_anonyme, defaut_authentifie: !!c.defaut_authentifie })

  return (
    <div className="p-6 max-w-5xl mx-auto">
      <div className="flex items-center justify-between mb-2">
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-2"><KeyRound className="text-primary" /> Contrats d'accès DAM</h1>
        <button onClick={() => { setEditing({ ...EMPTY }); setShowForm(true) }} className="flex items-center gap-1 bg-primary text-white px-3 py-2 rounded-lg text-sm font-semibold"><Plus size={16} /> Nouveau contrat</button>
      </div>
      <p className="text-sm text-gray-500 mb-4">Définit les droits sur les documents numérisés (consultation, basse/haute résolution, téléchargement, impression, filigrane). Un contrat est appliqué par défaut aux visiteurs anonymes, un autre aux usagers authentifiés ; un usager peut recevoir un contrat spécifique.</p>

      <div className="bg-white border border-gray-200 rounded-xl overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 text-gray-500 text-xs uppercase">
            <tr>
              <SortHeader label="Contrat" sortKey="nom" sort={sort} onSort={sortBy} className="text-left px-3 py-2" />
              {DROITS.map(d => <th key={d.k} className="px-2 py-2 text-center" title={d.label}>{d.label}</th>)}
              <th className="px-3 py-2"></th>
            </tr>
          </thead>
          <tbody>
            {isLoading && <tr><td colSpan={8} className="text-center py-6 text-gray-400">Chargement…</td></tr>}
            {sorted.map(c => (
              <tr key={c.id} className="border-t border-gray-100 hover:bg-gray-50">
                <td className="px-3 py-2 font-medium text-gray-900">
                  {c.nom}
                  {!!c.defaut_anonyme && <span className="ml-1 text-xs bg-gray-100 text-gray-500 px-1.5 py-0.5 rounded">déf. anonyme</span>}
                  {!!c.defaut_authentifie && <span className="ml-1 text-xs bg-primary/10 text-primary px-1.5 py-0.5 rounded">déf. authentifié</span>}
                </td>
                {DROITS.map(d => <td key={d.k} className="px-2 py-2 text-center">{c[d.k] ? <Check size={14} className="text-green-600 inline" /> : <span className="text-gray-200">-</span>}</td>)}
                <td className="px-3 py-2">
                  <div className="flex items-center gap-1 justify-end">
                    <button onClick={() => { setEditing(toBool(c)); setShowForm(true) }} className="text-gray-400 hover:text-gray-700 p-1"><Edit2 size={14} /></button>
                    <button onClick={async () => { if (await demander('Supprimer ce contrat ?')) delMut.mutate(c.id) }} className="text-gray-300 hover:text-red-500 p-1"><Trash2 size={14} /></button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {showForm && editing && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center z-50 p-4" onClick={() => setShowForm(false)}>
          <div className="bg-white rounded-xl shadow-xl w-full max-w-md p-5" onClick={e => e.stopPropagation()}>
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-lg font-bold">{editing.id ? 'Modifier' : 'Nouveau'} contrat d'accès</h2>
              <button onClick={() => setShowForm(false)}><X size={20} className="text-gray-400" /></button>
            </div>
            <label className="block mb-3"><span className="text-xs font-semibold text-gray-500">Nom du contrat</span>
              <input className="input" value={editing.nom} onChange={e => setEditing({ ...editing, nom: e.target.value })} placeholder="Chercheur accrédité, Étudiant en master…" /></label>
            <div className="space-y-2 mb-3">
              {DROITS.map(d => (
                <label key={d.k} className="flex items-center gap-2 text-sm">
                  <input type="checkbox" checked={!!editing[d.k]} onChange={e => setEditing({ ...editing, [d.k]: e.target.checked })} /> {d.label}
                </label>
              ))}
            </div>
            <div className="border-t border-gray-100 pt-3 space-y-2">
              <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={!!editing.defaut_anonyme} onChange={e => setEditing({ ...editing, defaut_anonyme: e.target.checked })} /> Contrat par défaut des <strong>visiteurs anonymes</strong></label>
              <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={!!editing.defaut_authentifie} onChange={e => setEditing({ ...editing, defaut_authentifie: e.target.checked })} /> Contrat par défaut des <strong>usagers authentifiés</strong></label>
            </div>
            <div className="flex justify-end gap-2 mt-5">
              <button onClick={() => setShowForm(false)} className="px-4 py-2 text-sm text-gray-600">Annuler</button>
              <button onClick={() => saveMut.mutate(editing)} disabled={saveMut.isPending || !editing.nom}
                className="px-4 py-2 bg-primary text-white rounded-lg text-sm font-semibold disabled:opacity-50">Enregistrer</button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
