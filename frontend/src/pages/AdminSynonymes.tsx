import { useState } from 'react'
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from '../lib/api'
import { Shuffle, Plus, Trash2 } from 'lucide-react'
import { demander, notifier } from '../lib/dialogue'

interface Groupe { id: number; groupe: string }

export default function AdminSynonymes() {
  const qc = useQueryClient()
  const [nouveau, setNouveau] = useState('')

  const { data: groupes = [] } = useQuery<Groupe[]>({
    queryKey: ['synonymes'],
    queryFn: () => api.get('/admin/synonymes').then(r => r.data),
  })
  const inval = () => qc.invalidateQueries({ queryKey: ['synonymes'] })

  const create = useMutation({
    mutationFn: () => api.post('/admin/synonymes', { groupe: nouveau }),
    onSuccess: () => { inval(); setNouveau('') },
    onError: (e: any) => notifier(e?.response?.data?.detail || 'Erreur', 'erreur'),
  })
  const del = useMutation({
    mutationFn: (id: number) => api.delete(`/admin/synonymes/${id}`),
    onSuccess: inval,
  })

  return (
    <div className="max-w-3xl mx-auto px-4 py-6">
      <h1 className="text-xl font-bold text-gray-900 flex items-center gap-2 mb-1">
        <Shuffle size={20} className="text-primary" /> Synonymes de recherche
      </h1>
      <p className="text-sm text-gray-500 mb-5">
        Définissez des groupes de termes équivalents. Une recherche sur l'un ramène aussi les
        documents contenant les autres (ex. « BU, bibliothèque universitaire »). Appliqué au moteur Meilisearch.
      </p>

      <div className="flex gap-2 mb-6">
        <input value={nouveau} onChange={e => setNouveau(e.target.value)}
          placeholder="terme1, terme2, terme3…"
          className="flex-1 rounded-lg border border-gray-200 px-3 py-2 text-sm focus:ring-2 focus:ring-primary/30 focus:border-primary outline-none"
          onKeyDown={e => { if (e.key === 'Enter' && nouveau.includes(',')) create.mutate() }} />
        <button onClick={() => create.mutate()} disabled={!nouveau.includes(',') || create.isPending}
          className="inline-flex items-center gap-1.5 px-4 py-2 bg-primary text-white text-sm font-medium rounded-lg hover:bg-primary/90 disabled:opacity-50">
          <Plus size={14} /> Ajouter
        </button>
      </div>

      {groupes.length === 0 ? (
        <p className="text-sm text-gray-400">Aucun groupe de synonymes.</p>
      ) : (
        <div className="space-y-2">
          {groupes.map(g => (
            <div key={g.id} className="flex items-center justify-between gap-3 border border-gray-200 rounded-xl px-4 py-2.5 bg-white">
              <div className="flex flex-wrap gap-1.5">
                {g.groupe.split(',').map((t, i) => (
                  <span key={i} className="text-xs bg-primary/10 text-primary px-2 py-0.5 rounded-full">{t.trim()}</span>
                ))}
              </div>
              <button onClick={async () => { if (await demander('Supprimer ce groupe ?')) del.mutate(g.id) }}
                className="text-gray-300 hover:text-red-500 shrink-0"><Trash2 size={15} /></button>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
