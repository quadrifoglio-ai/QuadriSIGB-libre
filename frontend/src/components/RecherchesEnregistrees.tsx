import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { Bookmark, Trash2 } from 'lucide-react'
import { demander, notifier, saisir } from '../lib/dialogue'
import { messageErreur } from '../lib/acquisitions'

/** Filtres nommés d'un écran : l'agent les enregistre et les rappelle d'un clic. */
export default function RecherchesEnregistrees<T>({ module, filtres, onAppliquer }: {
  module: string; filtres: T; onAppliquer: (f: T) => void
}) {
  const qc = useQueryClient()
  const [choisi, setChoisi] = useState('')
  const { data = [] } = useQuery<any[]>({
    queryKey: ['recherches-enregistrees', module],
    queryFn: () => axios.get('/api/recherches-enregistrees', { params: { module } }).then(r => r.data),
  })
  const creer = useMutation({
    mutationFn: (nom: string) => axios.post('/api/recherches-enregistrees', { module, nom, filtres }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ['recherches-enregistrees', module] }); notifier('Filtre enregistré.', 'succes') },
    onError: e => notifier(messageErreur(e), 'erreur'),
  })
  const retirer = useMutation({
    mutationFn: (id: string) => axios.delete(`/api/recherches-enregistrees/${id}`),
    onSuccess: () => { setChoisi(''); qc.invalidateQueries({ queryKey: ['recherches-enregistrees', module] }) },
    onError: e => notifier(messageErreur(e), 'erreur'),
  })
  return (
    <div className="flex items-center gap-1.5">
      <select aria-label="Filtres enregistrés" value={choisi} className="border border-gray-200 rounded-lg px-2 py-2 text-sm text-gray-600 max-w-44"
        onChange={e => {
          setChoisi(e.target.value)
          const r = data.find(x => String(x.id) === e.target.value)
          if (r) onAppliquer(r.filtres as T)
        }}>
        <option value="">Filtres enregistrés</option>
        {data.map(r => <option key={r.id} value={r.id}>{r.nom}</option>)}
      </select>
      {choisi && (
        <button aria-label="Supprimer ce filtre" title="Supprimer ce filtre" className="p-2 text-gray-400 hover:text-red-500"
          onClick={async () => { if (await demander('Supprimer ce filtre enregistré ?', 'Supprimer')) retirer.mutate(choisi) }}><Trash2 size={14} /></button>
      )}
      <button className="flex items-center gap-1.5 px-3 py-2 border border-gray-200 rounded-lg text-sm text-gray-600 hover:bg-gray-50"
        onClick={async () => { const nom = await saisir('Nom de ce filtre'); if (nom && nom.trim()) creer.mutate(nom.trim()) }}>
        <Bookmark size={14} /> Enregistrer
      </button>
    </div>
  )
}
