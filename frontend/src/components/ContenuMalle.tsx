import { useEffect, useId, useState } from 'react'
import { Link } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { Trash2, X } from 'lucide-react'
import { notifier } from '../lib/dialogue'
import { messageErreur } from '../lib/acquisitions'

/** Une malle se réserve d'un bloc ; ce panneau dit ce qu'elle contient, par les notices du catalogue. */
export default function ContenuMalle({ itemId, nom, onClose }: { itemId: number; nom: string; onClose: () => void }) {
  const uid = useId()
  const qc = useQueryClient()
  const [q, setQ] = useState('')
  const [quantite, setQuantite] = useState(1)
  const [resultats, setResultats] = useState<any[]>([])
  const { data } = useQuery<any>({ queryKey: ['malle', itemId], queryFn: () => axios.get(`/api/materiel/items/${itemId}/contenus`).then(r => r.data) })
  useEffect(() => {
    if (q.trim().length < 2) { setResultats([]); return }
    const t = setTimeout(() => {
      axios.get('/api/search', { params: { q, limit: 8 } }).then(r => setResultats(r.data.hits ?? [])).catch(() => setResultats([]))
    }, 300)
    return () => clearTimeout(t)
  }, [q])
  const maj = () => qc.invalidateQueries({ queryKey: ['malle', itemId] })
  const ajouter = useMutation({
    mutationFn: (notice_id: number) => axios.post(`/api/materiel/items/${itemId}/contenus`, { notice_id, quantite }),
    onSuccess: () => { setQ(''); setQuantite(1); maj() }, onError: e => notifier(messageErreur(e), 'erreur'),
  })
  const retirer = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/materiel/items/${itemId}/contenus/${id}`),
    onSuccess: maj, onError: e => notifier(messageErreur(e), 'erreur'),
  })
  const chapeau = useMutation({
    mutationFn: async (notice_id: number | null) => {
      const item = await axios.get(`/api/materiel/items/${itemId}`).then(r => r.data)
      return axios.put(`/api/materiel/items/${itemId}`, { ...item, notice_id })
    },
    onSuccess: () => { setQ(''); maj() }, onError: e => notifier(messageErreur(e), 'erreur'),
  })
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" onClick={onClose}>
      <div role="dialog" aria-modal="true" aria-label={`Contenu de ${nom}`} onKeyDown={e => { if (e.key === 'Escape') onClose() }}
        onClick={e => e.stopPropagation()} className="bg-white rounded-2xl shadow-2xl p-6 max-w-2xl w-full max-h-[85vh] overflow-auto space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="font-semibold text-gray-900">Contenu de {nom}</h2>
          <button onClick={onClose} aria-label="Fermer" className="p-1 text-gray-400"><X size={16} /></button>
        </div>
        <p className="text-sm text-gray-600">
          Notice chapeau : {data?.chapeau
            ? <><Link className="text-primary underline" to={`/notices/${data.chapeau.notice_id}`}>{data.chapeau.titre}</Link> <button className="text-xs text-gray-400 hover:text-red-500 ml-1" onClick={() => chapeau.mutate(null)}>détacher</button></>
            : 'aucune. Cherchez une notice ci-dessous pour la désigner.'}
        </p>
        <div className="flex gap-2 items-end">
          <div className="flex-1"><label htmlFor={`${uid}-q`} className="text-xs text-gray-500 block mb-1">Chercher une notice du catalogue</label>
            <input id={`${uid}-q`} autoFocus value={q} onChange={e => setQ(e.target.value)} className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm" /></div>
          <div className="w-24"><label htmlFor={`${uid}-n`} className="text-xs text-gray-500 block mb-1">Quantité</label>
            <input id={`${uid}-n`} type="number" min={1} value={quantite} onChange={e => setQuantite(Number(e.target.value))} className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm" /></div>
        </div>
        {resultats.length > 0 && (
          <ul className="border border-gray-100 rounded-lg divide-y divide-gray-50 text-sm">
            {resultats.map(h => (
              <li key={h.id} className="flex items-center gap-2 px-3 py-2">
                <span className="flex-1">{h.titre}{h.auteur ? `, ${h.auteur}` : ''}</span>
                <button className="text-xs text-primary hover:underline" onClick={() => ajouter.mutate(h.id)}>Ajouter</button>
                <button className="text-xs text-gray-500 hover:underline" onClick={() => chapeau.mutate(h.id)}>Notice chapeau</button>
              </li>
            ))}
          </ul>
        )}
        <ul className="divide-y divide-gray-50 text-sm">
          {(data?.contenus ?? []).map((c: any) => (
            <li key={c.id} className="flex items-center gap-2 py-2">
              <Link className="flex-1 text-primary hover:underline" to={`/notices/${c.notice_id}`}>{c.titre}</Link>
              <span className="text-xs text-gray-500">× {c.quantite}</span>
              <button aria-label={`Retirer ${c.titre}`} onClick={() => retirer.mutate(c.id)} className="p-1 text-gray-400 hover:text-red-500"><Trash2 size={13} /></button>
            </li>
          ))}
          {data && data.contenus.length === 0 && <li className="py-4 text-center text-gray-400">Malle vide.</li>}
        </ul>
      </div>
    </div>
  )
}
