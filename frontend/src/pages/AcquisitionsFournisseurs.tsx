import { useState, useId } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { Plus, Edit, Trash2, X, Truck } from 'lucide-react'
import ChoixBibliotheque from '../components/ChoixBibliotheque'
import { useSite } from '../contexts/SiteContext'

interface Fournisseur { id: number; nom: string; contact: string; email: string; telephone: string; adresse: string; remise_defaut: number; notes: string; actif: boolean; site_id: number | null }

const EMPTY = { nom: '', contact: '', email: '', telephone: '', adresse: '', remise_defaut: 0, notes: '', actif: true, site_id: null as number | null, type_fournisseur: '' }

export default function AcquisitionsFournisseurs() {
  const uid = useId()
  const qc = useQueryClient()
  const [modal, setModal] = useState<Fournisseur | typeof EMPTY | null>(null)
  const [form, setForm] = useState({ ...EMPTY })
  const [erreur, setErreur] = useState('')
  const [aDesactiver, setADesactiver] = useState<number | null>(null)
  const { sites, siteActif, perimetre } = useSite()
  const reduit = !!perimetre?.acquisitions_cloisonnees

  const { data: fournisseurs = [] } = useQuery<Fournisseur[]>({
    queryKey: ['acq-fournisseurs'],
    queryFn: () => axios.get('/api/acquisitions/fournisseurs').then(r => r.data),
  })

  const saveMut = useMutation({
    mutationFn: (body: typeof EMPTY) =>
      'id' in modal! && (modal as Fournisseur).id
        ? axios.put(`/api/acquisitions/fournisseurs/${(modal as Fournisseur).id}`, body)
        : axios.post('/api/acquisitions/fournisseurs', body),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['acq-fournisseurs'] }); setModal(null); setErreur('') },
    onError: (e: any) => setErreur(e?.response?.data?.detail ?? "L'enregistrement a échoué"),
  })
  const deleteMut = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/acquisitions/fournisseurs/${id}`),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['acq-fournisseurs'] }); setADesactiver(null); setErreur('') },
    onError: (e: any) => { setErreur(e?.response?.data?.detail ?? 'La désactivation a échoué'); setADesactiver(null) },
  })

  const openEdit = (f: Fournisseur) => { setForm({ type_fournisseur: (f as any).type_fournisseur ?? '', nom: f.nom, contact: f.contact, email: f.email, telephone: f.telephone, adresse: f.adresse || '', remise_defaut: f.remise_defaut, notes: f.notes || '', actif: f.actif, site_id: f.site_id }); setErreur(''); setModal(f) }
  const openNew = () => { setForm({ ...EMPTY, site_id: reduit ? siteActif?.id ?? null : null }); setErreur(''); setModal(EMPTY) }
  const inputCls = "w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary"
  const { data: typesFournisseur = [] } = useQuery<any[]>({ queryKey: ['acq-valeurs', 'type_fournisseur'], queryFn: () => axios.get('/api/acquisitions/valeurs', { params: { famille: 'type_fournisseur' } }).then(r => r.data.filter((v: any) => v.actif)) })

  return (
    <div className="p-8 max-w-4xl mx-auto">
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3"><Truck size={24} className="text-primary" /> Fournisseurs</h1>
        <button onClick={openNew} className="flex items-center gap-2 bg-primary text-white px-4 py-2 rounded-lg text-sm font-medium shadow-btn hover:bg-primary/90">
          <Plus size={15} /> Nouveau fournisseur
        </button>
      </div>

      {erreur && !modal && <p role="alert" className="text-sm text-red-600 bg-red-50 rounded-lg px-3 py-2 mb-3">{erreur}</p>}
      <div className="space-y-2">
        {fournisseurs.map(f => (
          <div key={f.id} className="flex items-center gap-4 bg-white rounded-xl border border-gray-100 px-5 py-4 shadow-card">
            <Truck size={18} className="text-primary shrink-0" />
            <div className="flex-1">
              <p className="font-semibold text-gray-900">{f.nom}</p>
              <p className="text-xs text-gray-400">{[typesFournisseur.find((t: any) => t.code === (f as any).type_fournisseur)?.libelle, f.contact, f.email, f.telephone].filter(Boolean).join(' · ') || ''}</p>
              {f.remise_defaut > 0 && <p className="text-xs text-green-600">Remise {f.remise_defaut}%</p>}
              {sites.length > 1 && <p className="text-xs text-gray-400">{sites.find(s => s.id === f.site_id)?.nom ?? 'Commun au réseau'}</p>}
            </div>
            <button onClick={() => openEdit(f)} className="p-1.5 rounded hover:bg-gray-100 text-gray-400 hover:text-primary"><Edit size={14} /></button>
            {aDesactiver === f.id ? (
              <span className="inline-flex items-center gap-1">
                <button onClick={() => deleteMut.mutate(f.id)} className="text-xs text-red-600 font-medium px-2 py-1 rounded hover:bg-red-50">Désactiver</button>
                <button onClick={() => setADesactiver(null)} aria-label="Renoncer" className="p-1 text-gray-400"><X size={13} /></button>
              </span>
            ) : (
              <button onClick={() => setADesactiver(f.id)} aria-label={`Désactiver ${f.nom}`}
                className="p-1.5 rounded hover:bg-red-50 text-gray-400 hover:text-red-500"><Trash2 size={14} /></button>
            )}
          </div>
        ))}
        {fournisseurs.length === 0 && (
          <div className="py-16 text-center text-gray-300 text-sm"><Truck size={40} className="mx-auto mb-3 opacity-30" />Aucun fournisseur</div>
        )}
      </div>

      {modal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40" onClick={() => setModal(null)}>
          <div className="bg-white rounded-2xl shadow-2xl p-6 max-w-md w-full mx-4" onClick={e => e.stopPropagation()}>
            <div className="flex items-center justify-between mb-4">
              <h2 className="font-semibold text-gray-900">{'id' in modal ? 'Modifier' : 'Nouveau'} fournisseur</h2>
              <button onClick={() => setModal(null)} className="p-1 rounded hover:bg-gray-100 text-gray-400"><X size={16} /></button>
            </div>
            <div className="space-y-3">
              {erreur && <p role="alert" className="text-sm text-red-600 bg-red-50 rounded-lg px-3 py-2">{erreur}</p>}
              {sites.length > 1 && (
                <div><label htmlFor={`${uid}-site`} className="text-xs text-gray-500 mb-1 block">Bibliothèque</label>
                  <ChoixBibliotheque id={`${uid}-site`} valeur={form.site_id} commun="Commun au réseau" className={inputCls}
                    onChange={v => setForm(f => ({ ...f, site_id: v }))} />
                </div>
              )}
              <div><label htmlFor={`${uid}-1`} className="text-xs text-gray-500 mb-1 block">Nom *</label><input id={`${uid}-1`} value={form.nom} onChange={e => setForm(f => ({ ...f, nom: e.target.value }))} className={inputCls} autoFocus /></div>
              <div className="grid grid-cols-2 gap-3">
                <div><label htmlFor={`${uid}-2`} className="text-xs text-gray-500 mb-1 block">Contact</label><input id={`${uid}-2`} value={form.contact} onChange={e => setForm(f => ({ ...f, contact: e.target.value }))} className={inputCls} /></div>
                <div><label htmlFor={`${uid}-3`} className="text-xs text-gray-500 mb-1 block">Email</label><input id={`${uid}-3`} value={form.email} onChange={e => setForm(f => ({ ...f, email: e.target.value }))} className={inputCls} /></div>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div><label htmlFor={`${uid}-4`} className="text-xs text-gray-500 mb-1 block">Téléphone</label><input id={`${uid}-4`} value={form.telephone} onChange={e => setForm(f => ({ ...f, telephone: e.target.value }))} className={inputCls} /></div>
                <div><label htmlFor={`${uid}-type`} className="text-xs text-gray-500 mb-1 block">Type</label>
                  <select id={`${uid}-type`} value={form.type_fournisseur ?? ''} onChange={e => setForm(f => ({ ...f, type_fournisseur: e.target.value }))} className={inputCls}>
                    <option value="">Non précisé</option>
                    {typesFournisseur.map((t: any) => <option key={t.code} value={t.code}>{t.libelle}</option>)}
                  </select></div>
                <div><label htmlFor={`${uid}-5`} className="text-xs text-gray-500 mb-1 block">Remise par défaut (%)</label><input id={`${uid}-5`} type="number" step="0.5" value={form.remise_defaut} onChange={e => setForm(f => ({ ...f, remise_defaut: Number(e.target.value) }))} className={inputCls} /></div>
              </div>
              <div><label htmlFor={`${uid}-6`} className="text-xs text-gray-500 mb-1 block">Adresse</label><textarea id={`${uid}-6`} value={form.adresse} onChange={e => setForm(f => ({ ...f, adresse: e.target.value }))} rows={2} className={inputCls + ' resize-none'} /></div>
              <div className="flex gap-3 pt-2">
                <button onClick={() => setModal(null)} className="flex-1 px-4 py-2 border border-gray-200 rounded-lg text-sm text-gray-600 hover:bg-gray-50">Annuler</button>
                <button onClick={() => saveMut.mutate(form)} disabled={!form.nom.trim()} className="flex-1 px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-40">Enregistrer</button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
