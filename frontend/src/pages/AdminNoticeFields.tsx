import { useState, useId } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { demander } from '../lib/dialogue'
import { Plus, Trash2, Save, ArrowUp, ArrowDown, Eye, EyeOff, BookOpen } from 'lucide-react'

interface Field {
  id: number; zone_code: string; sous_zone_code: string
  libelle: string; section: string; ordre: number; actif: boolean; rebond?: boolean | number
}

const inputCls = "border border-gray-200 rounded-lg px-2.5 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-primary/30"

export default function AdminNoticeFields() {
  const uid = useId()
  const qc = useQueryClient()
  const [newField, setNewField] = useState({ zone_code: '', sous_zone_code: '', libelle: '', section: 'detail' })

  const { data: fields = [] } = useQuery<Field[]>({
    queryKey: ['admin-notice-fields'],
    queryFn: () => axios.get('/api/admin/site-public/notice-fields').then(r => r.data),
  })

  const saveMut = useMutation({
    mutationFn: (f: Field) => axios.put(`/api/admin/site-public/notice-fields/${f.id}`, f),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['admin-notice-fields'] }),
  })
  const [createError, setCreateError] = useState('')
  const createMut = useMutation({
    mutationFn: (f: typeof newField) => axios.post('/api/admin/site-public/notice-fields', { ...f, ordre: fields.length * 10, actif: true }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['admin-notice-fields'] }); setNewField({ zone_code: '', sous_zone_code: '', libelle: '', section: 'detail' }); setCreateError('') },
    onError: (e: any) => setCreateError(e.response?.data?.detail ?? 'Erreur'),
  })
  const deleteMut = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/admin/site-public/notice-fields/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['admin-notice-fields'] }),
  })

  function move(id: number, dir: 'up' | 'down') {
    const sorted = [...fields].sort((a, b) => a.ordre - b.ordre)
    const idx = sorted.findIndex(f => f.id === id)
    const swapIdx = dir === 'up' ? idx - 1 : idx + 1
    if (swapIdx < 0 || swapIdx >= sorted.length) return
    const a = sorted[idx], b = sorted[swapIdx]
    saveMut.mutate({ ...a, ordre: b.ordre })
    saveMut.mutate({ ...b, ordre: a.ordre })
  }

  const headerFields = fields.filter(f => f.section === 'header').sort((a, b) => a.ordre - b.ordre)
  const detailFields = fields.filter(f => f.section === 'detail').sort((a, b) => a.ordre - b.ordre)

  return (
    <div className="p-8 max-w-3xl space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3">
          <BookOpen size={20} className="text-primary" /> Affichage notice publique
        </h1>
        <p className="text-sm text-gray-400 mt-1">
          Configurez les champs UNIMARC affichés sur la fiche notice du catalogue public.
        </p>
      </div>

      {/* En-tête */}
      <div className="bg-white rounded-2xl border border-gray-200 p-5">
        <h2 className="text-sm font-semibold text-gray-700 mb-3">En-tête de la notice</h2>
        <p className="text-xs text-gray-400 mb-3">Champs affichés dans la partie haute (titre, auteur, éditeur…)</p>
        <FieldList fields={headerFields} onSave={f => saveMut.mutate(f)} onDelete={id => deleteMut.mutate(id)} onMove={move} />
      </div>

      {/* Détails */}
      <div className="bg-white rounded-2xl border border-gray-200 p-5">
        <h2 className="text-sm font-semibold text-gray-700 mb-3">Détails bibliographiques</h2>
        <p className="text-xs text-gray-400 mb-3">Champs affichés dans la section « Informations » (ISBN, collection, résumé, sujets…)</p>
        <FieldList fields={detailFields} onSave={f => saveMut.mutate(f)} onDelete={id => deleteMut.mutate(id)} onMove={move} />
      </div>

      {/* Ajouter */}
      <form className="bg-white rounded-2xl border border-dashed border-gray-300 p-5"
        onSubmit={e => {
          e.preventDefault()
          if (!newField.zone_code.trim() || !newField.sous_zone_code.trim() || !newField.libelle.trim()) {
            setCreateError('Remplissez tous les champs')
            return
          }
          setCreateError('')
          createMut.mutate(newField)
        }}>
        <h2 className="text-sm font-semibold text-gray-700 mb-3">Ajouter un champ</h2>
        <div className="grid grid-cols-[4rem_3rem_1fr_7rem] gap-2 items-end">
          <div>
            <label htmlFor={`${uid}-1`} className="text-xs text-gray-500 block mb-1">Zone</label>
            <input id={`${uid}-1`} value={newField.zone_code} onChange={e => setNewField(f => ({ ...f, zone_code: e.target.value }))}
              placeholder="200" maxLength={3} className={inputCls + ' w-full'} />
          </div>
          <div>
            <label htmlFor={`${uid}-2`} className="text-xs text-gray-500 block mb-1">$</label>
            <input id={`${uid}-2`} value={newField.sous_zone_code} onChange={e => setNewField(f => ({ ...f, sous_zone_code: e.target.value }))}
              placeholder="a" maxLength={1} className={inputCls + ' w-full'} />
          </div>
          <div>
            <label htmlFor={`${uid}-3`} className="text-xs text-gray-500 block mb-1">Libellé</label>
            <input id={`${uid}-3`} value={newField.libelle} onChange={e => setNewField(f => ({ ...f, libelle: e.target.value }))}
              placeholder="Titre principal" className={inputCls + ' w-full'} />
          </div>
          <div>
            <label htmlFor={`${uid}-4`} className="text-xs text-gray-500 block mb-1">Section</label>
            <select id={`${uid}-4`} value={newField.section} onChange={e => setNewField(f => ({ ...f, section: e.target.value }))}
              className={inputCls + ' w-full'}>
              <option value="header">En-tête</option>
              <option value="detail">Détail</option>
            </select>
          </div>
        </div>
        <div className="mt-3 flex items-center gap-3">
          <button type="submit" disabled={createMut.isPending}
            className="flex items-center gap-1.5 px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-40">
            <Plus size={13} /> {createMut.isPending ? 'Ajout…' : 'Ajouter'}
          </button>
          {createError && <p className="text-xs text-red-600">{createError}</p>}
        </div>
      </form>
    </div>
  )
}

function FieldRow({ field, onSave, onDelete, onMove }: {
  field: Field; onSave: (f: Field) => void; onDelete: (id: number) => void; onMove: (id: number, dir: 'up' | 'down') => void
}) {
  const [libelle, setLibelle] = useState(field.libelle)
  const dirty = libelle !== field.libelle

  return (
    <div className="flex items-center gap-2 py-1.5 border-b border-gray-50 last:border-0">
      <code className="text-xs text-primary font-mono w-12 shrink-0">{field.zone_code}${field.sous_zone_code}</code>
      <input value={libelle} onChange={e => setLibelle(e.target.value)}
        className="text-sm text-gray-700 flex-1 border-0 bg-transparent focus:outline-none focus:bg-gray-50 rounded px-1 py-0.5" />
      <div className="flex items-center gap-0.5 shrink-0">
        {dirty && (
          <button onClick={() => onSave({ ...field, libelle })}
            className="p-1 text-primary hover:text-primary/80" title="Enregistrer">
            <Save size={12} />
          </button>
        )}
        <button onClick={() => onMove(field.id, 'up')} className="p-1 text-gray-300 hover:text-gray-600"><ArrowUp size={12} /></button>
        <button onClick={() => onMove(field.id, 'down')} className="p-1 text-gray-300 hover:text-gray-600"><ArrowDown size={12} /></button>
        <label className="flex items-center gap-1 text-xs text-gray-600 px-1 cursor-pointer" title="La valeur devient un lien qui relance une recherche sur le portail">
          <input type="checkbox" checked={!!field.rebond} onChange={e => onSave({ ...field, rebond: e.target.checked })} /> Rebond
        </label>
        <button onClick={() => onSave({ ...field, actif: !field.actif })}
          className={`p-1 ${field.actif ? 'text-green-500' : 'text-gray-300'} hover:text-gray-600`}>
          {field.actif ? <Eye size={12} /> : <EyeOff size={12} />}
        </button>
        <button onClick={async () => { if (await demander(`Supprimer le champ « ${field.libelle} » ?`, 'Supprimer')) onDelete(field.id) }}
          className="p-1 text-gray-300 hover:text-red-500"><Trash2 size={12} /></button>
      </div>
    </div>
  )
}

function FieldList({ fields, onSave, onDelete, onMove }: {
  fields: Field[]; onSave: (f: Field) => void; onDelete: (id: number) => void; onMove: (id: number, dir: 'up' | 'down') => void
}) {
  return (
    <div className="space-y-1">
      {fields.map(f => (
        <FieldRow key={f.id} field={f} onSave={onSave} onDelete={onDelete} onMove={onMove} />
      ))}
      {fields.length === 0 && <p className="text-xs text-gray-300 italic py-2">Aucun champ configuré.</p>}
    </div>
  )
}
