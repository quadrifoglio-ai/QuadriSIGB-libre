import { useState, useId, useEffect } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { Bookmark, CheckCircle2 } from 'lucide-react'
import ControleTitre from '../components/ControleTitre'
import { messageErreur } from '../lib/acquisitions'
import { notifier } from '../lib/dialogue'

const inputCls = 'w-full border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary'

/** Page ouverte par le signet posé sur un site de fournisseur : le titre vu, sa présence au catalogue, l'ajout à un bon. */
export default function AcquisitionsSignet() {
  const uid = useId()
  const qc = useQueryClient()
  const [p] = useSearchParams()
  const source = p.get('url') ?? ''
  const [form, setForm] = useState({ titre: p.get('titre') ?? '', auteur: p.get('auteur') ?? '', isbn: p.get('isbn') ?? '', editeur: '', prix: p.get('prix') ?? '', quantite: 1 })
  const [commande, setCommande] = useState('')
  const [ajoute, setAjoute] = useState<string | null>(null)
  const { data: commandes = [] } = useQuery<any[]>({
    queryKey: ['acq-commandes', 'brouillons'],
    queryFn: () => axios.get('/api/acquisitions/commandes', { params: { statut: 'brouillon' } }).then(r => r.data),
  })
  useEffect(() => { if (!commande && commandes.length) setCommande(String(commandes[0].id)) }, [commandes, commande])
  const ajout = useMutation({
    mutationFn: () => axios.post(`/api/acquisitions/commandes/${commande}/lignes-rapides`, {
      titre: form.titre, auteur: form.auteur, isbn: form.isbn, editeur: form.editeur, quantite: form.quantite,
      prix_unitaire: Number(form.prix.replace(',', '.')) || 0, source_url: source || null,
    }),
    onSuccess: () => {
      setAjoute(commandes.find(c => String(c.id) === commande)?.numero ?? '')
      qc.invalidateQueries({ queryKey: ['acq-commandes'] })
      qc.invalidateQueries({ queryKey: ['acq-verifier'] })
    },
    onError: e => notifier(messageErreur(e), 'erreur'),
  })
  return (
    <div className="p-6 max-w-xl mx-auto">
      <h1 className="text-xl font-bold text-gray-900 flex items-center gap-2 mb-1"><Bookmark size={20} className="text-primary" /> Titre vu chez un fournisseur</h1>
      {source && <p className="text-xs text-gray-400 break-all mb-4">{source}</p>}
      <div className="space-y-3">
        <div><label htmlFor={`${uid}-t`} className="text-xs text-gray-500 mb-1 block">Titre</label><input id={`${uid}-t`} value={form.titre} onChange={e => setForm(f => ({ ...f, titre: e.target.value }))} className={inputCls} /></div>
        <div className="grid grid-cols-2 gap-3">
          <div><label htmlFor={`${uid}-a`} className="text-xs text-gray-500 mb-1 block">Auteur</label><input id={`${uid}-a`} value={form.auteur} onChange={e => setForm(f => ({ ...f, auteur: e.target.value }))} className={inputCls} /></div>
          <div><label htmlFor={`${uid}-i`} className="text-xs text-gray-500 mb-1 block">ISBN ou EAN</label><input id={`${uid}-i`} value={form.isbn} onChange={e => setForm(f => ({ ...f, isbn: e.target.value }))} className={`${inputCls} font-mono`} /></div>
          <div><label htmlFor={`${uid}-e`} className="text-xs text-gray-500 mb-1 block">Éditeur</label><input id={`${uid}-e`} value={form.editeur} onChange={e => setForm(f => ({ ...f, editeur: e.target.value }))} className={inputCls} /></div>
          <div className="grid grid-cols-2 gap-3">
            <div><label htmlFor={`${uid}-p`} className="text-xs text-gray-500 mb-1 block">Prix</label><input id={`${uid}-p`} inputMode="decimal" value={form.prix} onChange={e => setForm(f => ({ ...f, prix: e.target.value }))} className={inputCls} /></div>
            <div><label htmlFor={`${uid}-q`} className="text-xs text-gray-500 mb-1 block">Quantité</label><input id={`${uid}-q`} type="number" min={1} value={form.quantite} onChange={e => setForm(f => ({ ...f, quantite: Number(e.target.value) }))} className={inputCls} /></div>
          </div>
        </div>
        <ControleTitre titre={form.titre} auteur={form.auteur} isbn={form.isbn} />
        <div><label htmlFor={`${uid}-c`} className="text-xs text-gray-500 mb-1 block">Ajouter à la commande en brouillon</label>
          <select id={`${uid}-c`} value={commande} onChange={e => setCommande(e.target.value)} className={inputCls}>
            {commandes.length === 0 && <option value="">Aucun brouillon : créez d'abord une commande</option>}
            {commandes.map(c => <option key={c.id} value={c.id}>{c.numero} · {c.fournisseur_nom}{c.site_nom ? ` · ${c.site_nom}` : ''}</option>)}
          </select>
        </div>
        <button disabled={!commande || !form.titre.trim() || ajout.isPending} onClick={() => ajout.mutate()}
          className="w-full px-4 py-2.5 bg-primary text-white rounded-lg text-sm font-medium disabled:opacity-40">Ajouter à la commande</button>
        {ajoute !== null && <p role="status" className="text-sm text-green-700 flex items-center gap-1.5"><CheckCircle2 size={15} /> Titre ajouté à la commande {ajoute}.</p>}
      </div>
    </div>
  )
}
