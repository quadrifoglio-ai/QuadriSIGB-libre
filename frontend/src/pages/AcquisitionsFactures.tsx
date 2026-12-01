import { useState, useId } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { Receipt, Plus, X } from 'lucide-react'
import { useSort } from '../hooks/useSort'
import SortHeader from '../components/SortHeader'
import { dateFr, montantFr } from '../lib/format'
import ChoixBibliotheque from '../components/ChoixBibliotheque'
import { useSite } from '../contexts/SiteContext'

interface Facture { id: number; fournisseur_id: number; fournisseur_nom: string; numero_facture: string; date_facture: string; montant_total: number; notes: string }
interface Fournisseur { id: number; nom: string }
interface Commande { id: number; numero: string; fournisseur_nom: string; montant_total: number; statut: string }

export default function AcquisitionsFactures() {
  const uid = useId()
  const qc = useQueryClient()
  const [showNew, setShowNew] = useState(false)
  const { sites, siteActif } = useSite()
  const [siteFacture, setSiteFacture] = useState<number | null>(null)
  const [erreur, setErreur] = useState('')
  const [form, setForm] = useState({ fournisseur_id: '', numero_facture: '', date_facture: '', montant_total: '', commande_ids: [] as number[], notes: '' })

  const { data: factures = [] } = useQuery<Facture[]>({
    queryKey: ['acq-factures'],
    queryFn: () => axios.get('/api/acquisitions/factures').then(r => r.data),
  })
  const { data: fournisseurs = [] } = useQuery<Fournisseur[]>({
    queryKey: ['acq-fournisseurs'],
    queryFn: () => axios.get('/api/acquisitions/fournisseurs').then(r => r.data),
  })
  const { data: commandes = [] } = useQuery<Commande[]>({
    queryKey: ['acq-commandes-recues'],
    queryFn: () => axios.get('/api/acquisitions/commandes', { params: { statut: 'recue' } }).then(r => r.data),
    enabled: showNew,
  })

  const createMut = useMutation({
    mutationFn: () => axios.post('/api/acquisitions/factures', {
      ...form, fournisseur_id: Number(form.fournisseur_id), montant_total: Number(form.montant_total),
      site_id: siteFacture ?? siteActif?.id ?? null,
    }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['acq-factures'] }); qc.invalidateQueries({ queryKey: ['acq-commandes'] }); setShowNew(false); setErreur('') },
    onError: (e: any) => setErreur(e?.response?.data?.detail ?? "L'enregistrement a échoué"),
  })

  const inputCls = "w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary"

  const { sorted, sort, toggle } = useSort(factures, 'numero_facture', 'asc')


  return (
    <div className="p-8 max-w-4xl mx-auto">
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3"><Receipt size={24} className="text-primary" /> Factures</h1>
        <button onClick={() => setShowNew(true)} className="flex items-center gap-2 bg-primary text-white px-4 py-2 rounded-lg text-sm font-medium shadow-btn hover:bg-primary/90">
          <Plus size={15} /> Nouvelle facture
        </button>
      </div>

      <div className="bg-white rounded-2xl shadow-card overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 border-b border-gray-100">
            <tr>
              <SortHeader label="N° Facture" sortKey="numero_facture" sort={sort} onSort={toggle} className="text-left px-4 py-3 text-xs text-gray-500 font-medium" />
              <SortHeader label="Fournisseur" sortKey="fournisseur_nom" sort={sort} onSort={toggle} className="text-left px-4 py-3 text-xs text-gray-500 font-medium" />
              <SortHeader label="Date" sortKey="date_facture" sort={sort} onSort={toggle} className="text-left px-4 py-3 text-xs text-gray-500 font-medium" />
              <SortHeader label="Montant" sortKey="montant_total" sort={sort} onSort={toggle} className="text-right px-4 py-3 text-xs text-gray-500 font-medium" />
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-50">
            {sorted.map(f => (
              <tr key={f.id} className="hover:bg-gray-50">
                <td className="px-4 py-3 font-medium text-gray-800">{f.numero_facture}</td>
                <td className="px-4 py-3 text-gray-600">{f.fournisseur_nom}</td>
                <td className="px-4 py-3 text-gray-500">{dateFr(f.date_facture)}</td>
                <td className="px-4 py-3 text-right font-semibold text-primary">{montantFr(f.montant_total)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {factures.length === 0 && <div className="py-16 text-center text-gray-300 text-sm">Aucune facture</div>}
      </div>

      {showNew && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40" onClick={() => setShowNew(false)}>
          <div className="bg-white rounded-2xl shadow-2xl p-6 max-w-md w-full mx-4" onClick={e => e.stopPropagation()}>
            <div className="flex items-center justify-between mb-4">
              <h2 className="font-semibold text-gray-900">Nouvelle facture</h2>
              <button onClick={() => setShowNew(false)} className="p-1 rounded hover:bg-gray-100 text-gray-400"><X size={16} /></button>
            </div>
            <div className="space-y-3">
              {erreur && <p role="alert" className="text-sm text-red-600 bg-red-50 rounded-lg px-3 py-2">{erreur}</p>}
              {sites.length > 1 && (
                <div><label htmlFor={`${uid}-site`} className="text-xs text-gray-500 mb-1 block">Bibliothèque</label>
                  <ChoixBibliotheque id={`${uid}-site`} valeur={siteFacture ?? siteActif?.id ?? null} commun="Commune au réseau"
                    onChange={setSiteFacture} className={inputCls} />
                </div>
              )}
              <div><label htmlFor={`${uid}-1`} className="text-xs text-gray-500 mb-1 block">Fournisseur *</label>
                <select id={`${uid}-1`} value={form.fournisseur_id} onChange={e => setForm(f => ({ ...f, fournisseur_id: e.target.value }))} className={inputCls}>
                  <option value="">Choisir</option>
                  {fournisseurs.map(f => <option key={f.id} value={f.id}>{f.nom}</option>)}
                </select>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div><label htmlFor={`${uid}-2`} className="text-xs text-gray-500 mb-1 block">N° facture *</label><input id={`${uid}-2`} value={form.numero_facture} onChange={e => setForm(f => ({ ...f, numero_facture: e.target.value }))} className={inputCls} /></div>
                <div><label htmlFor={`${uid}-3`} className="text-xs text-gray-500 mb-1 block">Date</label><input id={`${uid}-3`} type="date" value={form.date_facture} onChange={e => setForm(f => ({ ...f, date_facture: e.target.value }))} className={inputCls} /></div>
              </div>
              <div><label htmlFor={`${uid}-4`} className="text-xs text-gray-500 mb-1 block">Montant total *</label><input id={`${uid}-4`} type="number" step="0.01" value={form.montant_total} onChange={e => setForm(f => ({ ...f, montant_total: e.target.value }))} className={inputCls} /></div>
              {commandes.length > 0 && (
                <div role="group" aria-labelledby={`${uid}-commandes`}>
                  <span id={`${uid}-commandes`} className="text-xs text-gray-500 mb-1 block">Commandes à rattacher</span>
                  <div className="max-h-32 overflow-y-auto space-y-1 bg-gray-50 rounded-lg p-2">
                    {commandes.map(c => (
                      <label key={c.id} className="flex items-center gap-2 text-xs cursor-pointer">
                        <input type="checkbox" checked={form.commande_ids.includes(c.id)}
                          onChange={e => setForm(f => ({ ...f, commande_ids: e.target.checked ? [...f.commande_ids, c.id] : f.commande_ids.filter(x => x !== c.id) }))} />
                        {c.numero} : {c.fournisseur_nom} ({montantFr(c.montant_total)})
                      </label>
                    ))}
                  </div>
                </div>
              )}
              <div className="flex gap-3 pt-2">
                <button onClick={() => setShowNew(false)} className="flex-1 px-4 py-2 border border-gray-200 rounded-lg text-sm text-gray-600 hover:bg-gray-50">Annuler</button>
                <button onClick={() => createMut.mutate()} disabled={!form.fournisseur_id || !form.numero_facture || !form.montant_total}
                  className="flex-1 px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-40">Enregistrer</button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
