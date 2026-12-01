import { useState, useId } from 'react'
import { demander, notifier, saisir } from '../lib/dialogue'
import { messageErreur, telecharger } from '../lib/acquisitions'
import ControleTitre from '../components/ControleTitre'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { clsx } from 'clsx'
import { Lightbulb, Plus, Check, FileDown, X, Trash2, BookOpen } from 'lucide-react'
import { useSort } from '../hooks/useSort'
import SortHeader from '../components/SortHeader'
import { dateFr } from '../lib/format'

interface Suggestion {
  id: number; titre: string; auteur: string; isbn: string; editeur: string
  notes: string; usager_id: number | null; agent_login: string
  statut: string; motif_rejet: string | null; acq_notice_id: number | null
  created_at: string; usager_nom: string
}

const STATUTS = [
  { value: 'proposee', label: 'Proposée', color: 'bg-amber-50 text-amber-600' },
  { value: 'acceptee', label: 'Acceptée', color: 'bg-green-50 text-green-600' },
  { value: 'rejetee', label: 'Rejetée', color: 'bg-red-50 text-red-500' },
  { value: 'commandee', label: 'Commandée', color: 'bg-blue-50 text-blue-600' },
  { value: 'recue', label: 'Reçue', color: 'bg-green-100 text-green-700' },
]

export default function AcquisitionsSuggestions() {
  const uid = useId()
  const qc = useQueryClient()
  const [filtreStatut, setFiltreStatut] = useState('')
  const [showNew, setShowNew] = useState(false)
  const [form, setForm] = useState({ titre: '', auteur: '', isbn: '', editeur: '', notes: '' })
  const [rejectId, setRejectId] = useState<number | null>(null)
  const [rejectMotif, setRejectMotif] = useState('')

  const { data: suggestions = [] } = useQuery<Suggestion[]>({
    queryKey: ['acq-suggestions', filtreStatut],
    queryFn: () => axios.get('/api/acquisitions/suggestions', { params: { statut: filtreStatut || undefined } }).then(r => r.data),
  })

  const createMut = useMutation({
    mutationFn: () => axios.post('/api/acquisitions/suggestions', form),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['acq-suggestions'] }); setShowNew(false); setForm({ titre: '', auteur: '', isbn: '', editeur: '', notes: '' }) },
  })
  const accepterMut = useMutation({
    mutationFn: async (sid: number) => {
      try {
        return await axios.post(`/api/acquisitions/suggestions/${sid}/accepter`)
      } catch (e: any) {
        // Le titre existe déjà : l'agent voit où, puis décide.
        const d = e?.response?.data?.detail
        if (e?.response?.status !== 409 || !d) throw e
        const lieux = [
          ...(d.catalogue ?? []).map((n: any) => `au catalogue, ${n.nb_exemplaires} exemplaire(s) : ${n.titre}`),
          ...(d.commandes ?? []).map((c: any) => `en commande : ${c.numero} chez ${c.fournisseur_nom}`),
          ...(d.suggestions ?? []).map((s: any) => `en suggestion : ${s.titre}`),
        ]
        if (!await demander(`Ce titre existe déjà :\n${lieux.join('\n')}\n\nAccepter quand même cette suggestion ?`, 'Accepter quand même')) return null
        return axios.post(`/api/acquisitions/suggestions/${sid}/accepter`, null, { params: { forcer: true } })
      }
    },
    onSuccess: r => {
      if (r?.data?.reservation_id) notifier('Suggestion acceptée : le titre est réservé pour le lecteur.', 'succes')
      qc.invalidateQueries({ queryKey: ['acq-suggestions'] }); qc.invalidateQueries({ queryKey: ['acq-notices'] })
    },
    onError: e => notifier(messageErreur(e), 'erreur'),
  })
  const rejeterMut = useMutation({
    mutationFn: () => axios.post(`/api/acquisitions/suggestions/${rejectId}/rejeter?motif=${encodeURIComponent(rejectMotif)}`),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['acq-suggestions'] }); setRejectId(null); setRejectMotif('') },
    onError: e => notifier(messageErreur(e), 'erreur'),
  })
  const deleteMut = useMutation({
    mutationFn: (sid: number) => axios.delete(`/api/acquisitions/suggestions/${sid}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['acq-suggestions'] }),
  })

  const inputCls = "w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary"

  const { sorted, sort, toggle } = useSort<any>(suggestions, 'titre', 'asc', { propose_par: s => s.usager_nom || s.agent_login || '' })


  return (
    <div className="p-8 max-w-5xl mx-auto">
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3">
          <Lightbulb size={24} className="text-primary" /> Suggestions d'achat
        </h1>
        <div className="flex items-center gap-3">
          <select value={filtreStatut} onChange={e => setFiltreStatut(e.target.value)}
            className="border border-gray-200 rounded-lg px-3 py-2 text-sm">
            <option value="">Tous statuts</option>
            {STATUTS.map(s => <option key={s.value} value={s.value}>{s.label}</option>)}
          </select>
          <button onClick={() => telecharger('/api/acquisitions/suggestions-export', { format: 'xlsx', statut: filtreStatut || undefined }, 'suggestions.xlsx').catch(e => notifier(messageErreur(e), 'erreur'))}
            className="flex items-center gap-1.5 border border-gray-200 text-gray-600 px-3 py-2 rounded-lg text-sm hover:bg-gray-50">
            <FileDown size={14} /> Tableur
          </button>
          <button onClick={() => setShowNew(true)}
            className="flex items-center gap-2 bg-primary text-white px-4 py-2 rounded-lg text-sm font-medium shadow-btn hover:bg-primary/90">
            <Plus size={15} /> Nouvelle suggestion
          </button>
        </div>
      </div>

      <div className="bg-white rounded-2xl shadow-card overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 border-b border-gray-100">
            <tr>
              <SortHeader label="Titre" sortKey="titre" sort={sort} onSort={toggle} className="text-left px-4 py-3 text-xs text-gray-500 font-medium" />
              <SortHeader label="Auteur" sortKey="auteur" sort={sort} onSort={toggle} className="text-left px-4 py-3 text-xs text-gray-500 font-medium" />
              <SortHeader label="Proposé par" sortKey="propose_par" sort={sort} onSort={toggle} className="text-left px-4 py-3 text-xs text-gray-500 font-medium" />
              <SortHeader label="Date" sortKey="created_at" sort={sort} onSort={toggle} className="text-left px-4 py-3 text-xs text-gray-500 font-medium" />
              <SortHeader label="Statut" sortKey="statut" sort={sort} onSort={toggle} className="text-center px-3 py-3 text-xs text-gray-500 font-medium" />
              <th className="px-3 py-3"></th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-50">
            {sorted.map(s => (
              <tr key={s.id} className="hover:bg-gray-50">
                <td className="px-4 py-3">
                  <p className="font-medium text-gray-800">{s.titre}</p>
                  {s.isbn && <p className="text-xs text-gray-400 font-mono">{s.isbn}</p>}
                  {/^https?:\/\//i.test(s.lien_externe ?? '') && (
                    <a href={s.lien_externe} target="_blank" rel="noopener noreferrer nofollow" className="text-xs text-primary underline">Lien proposé par le lecteur</a>
                  )}
                </td>
                <td className="px-4 py-3 text-gray-600">{s.auteur || ''}</td>
                <td className="px-4 py-3 text-xs text-gray-500">
                  {s.usager_nom || s.agent_login || ''}
                  {s.usager_id && <span className="text-gray-400 ml-1">(usager)</span>}
                </td>
                <td className="px-4 py-3 text-xs text-gray-400">{dateFr(s.created_at)}</td>
                <td className="px-3 py-3 text-center">
                  <span className={clsx('text-[10px] px-2 py-0.5 rounded-full font-medium',
                    STATUTS.find(x => x.value === s.statut)?.color)}>{s.statut}</span>
                  {s.motif_rejet && <p className="text-[10px] text-red-400 mt-0.5">{s.motif_rejet}</p>}
                </td>
                <td className="px-3 py-3">
                  <div className="flex items-center gap-1 justify-end">
                    {s.statut === 'proposee' && (
                      <>
                        <button onClick={() => accepterMut.mutate(s.id)} title="Accepter"
                          className="p-1.5 rounded hover:bg-green-50 text-gray-400 hover:text-green-600"><Check size={14} /></button>
                        <button onClick={() => { setRejectId(s.id); setRejectMotif('') }} title="Rejeter"
                          className="p-1.5 rounded hover:bg-red-50 text-gray-400 hover:text-red-500"><X size={14} /></button>
                      </>
                    )}
                    {s.statut === 'acceptee' && (
                      <a href={`/acquisitions`} className="text-xs text-primary hover:underline flex items-center gap-1">
                        <BookOpen size={11} /> Commander
                      </a>
                    )}
                    {(s.statut === 'acceptee' || s.statut === 'commandee') && (
                      <button onClick={async () => {
                        let usager_id = s.usager_id ?? null
                        if (!usager_id) {
                          const saisie = await saisir('Numéro interne du lecteur pour lequel réserver')
                          if (!saisie) return
                          usager_id = Number(saisie)
                        }
                        try {
                          await axios.post(`/api/acquisitions/suggestions/${s.id}/reserver`, { usager_id })
                          notifier('Titre réservé : le lecteur sera prévenu à la réception.', 'succes')
                        } catch (e) { notifier(messageErreur(e), 'erreur') }
                      }} className="text-xs text-primary hover:underline ml-2">Réserver</button>
                    )}
                    {(s.statut === 'proposee' || s.statut === 'rejetee') && (
                      <button onClick={() => deleteMut.mutate(s.id)} title="Supprimer"
                        className="p-1.5 rounded hover:bg-red-50 text-gray-400 hover:text-red-500"><Trash2 size={13} /></button>
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        {suggestions.length === 0 && (
          <div className="py-16 text-center text-gray-300 text-sm"><Lightbulb size={32} className="mx-auto mb-2 opacity-30" />Aucune suggestion</div>
        )}
      </div>

      {/* Modal nouvelle suggestion */}
      {showNew && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40" onClick={() => setShowNew(false)}>
          <div className="bg-white rounded-2xl shadow-2xl p-6 max-w-md w-full mx-4" onClick={e => e.stopPropagation()}>
            <h2 className="font-semibold text-gray-900 mb-4">Nouvelle suggestion d'achat</h2>
            <div className="space-y-3">
              <div><label htmlFor={`${uid}-1`} className="text-xs text-gray-500 mb-1 block">Titre *</label><input id={`${uid}-1`} value={form.titre} onChange={e => setForm(f => ({ ...f, titre: e.target.value }))} className={inputCls} autoFocus /></div>
              <div className="grid grid-cols-2 gap-3">
                <div><label htmlFor={`${uid}-2`} className="text-xs text-gray-500 mb-1 block">Auteur</label><input id={`${uid}-2`} value={form.auteur} onChange={e => setForm(f => ({ ...f, auteur: e.target.value }))} className={inputCls} /></div>
                <div><label htmlFor={`${uid}-3`} className="text-xs text-gray-500 mb-1 block">ISBN</label><input id={`${uid}-3`} value={form.isbn} onChange={e => setForm(f => ({ ...f, isbn: e.target.value }))} className={inputCls} /></div>
              </div>
              <div><label htmlFor={`${uid}-4`} className="text-xs text-gray-500 mb-1 block">Éditeur</label><input id={`${uid}-4`} value={form.editeur} onChange={e => setForm(f => ({ ...f, editeur: e.target.value }))} className={inputCls} /></div>
              <ControleTitre titre={form.titre} auteur={form.auteur} isbn={form.isbn} />
              <div><label htmlFor={`${uid}-5`} className="text-xs text-gray-500 mb-1 block">Notes</label><textarea id={`${uid}-5`} value={form.notes} onChange={e => setForm(f => ({ ...f, notes: e.target.value }))} rows={2} className={inputCls + ' resize-none'} /></div>
              <div className="flex gap-3 pt-2">
                <button onClick={() => setShowNew(false)} className="flex-1 px-4 py-2 border border-gray-200 rounded-lg text-sm text-gray-600 hover:bg-gray-50">Annuler</button>
                <button onClick={() => createMut.mutate()} disabled={!form.titre.trim()} className="flex-1 px-4 py-2 bg-primary text-white rounded-lg text-sm font-medium hover:bg-primary/90 disabled:opacity-40">Créer</button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Modal rejet */}
      {rejectId && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40" onClick={() => setRejectId(null)}>
          <div className="bg-white rounded-2xl shadow-2xl p-6 max-w-sm w-full mx-4" onClick={e => e.stopPropagation()}>
            <h2 className="font-semibold text-gray-900 mb-4">Motif de rejet</h2>
            <input value={rejectMotif} onChange={e => setRejectMotif(e.target.value)} placeholder="Budget insuffisant, doublon, hors thématique…" className={inputCls} autoFocus />
            <div className="flex gap-3 pt-4">
              <button onClick={() => setRejectId(null)} className="flex-1 px-4 py-2 border border-gray-200 rounded-lg text-sm text-gray-600">Annuler</button>
              <button onClick={() => rejeterMut.mutate()} className="flex-1 px-4 py-2 bg-red-500 text-white rounded-lg text-sm font-medium hover:bg-red-600">Rejeter</button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
