/**
 * Liste admin des expositions virtuelles.
 *
 * Affiche les expositions classées par ordre puis date, avec actions
 * rapides (nouvelle, ouvrir, dupliquer, supprimer). Le détail d'une
 * exposition (étapes, contenu, notices liées) est édité dans
 * AdminExpositionEditor.
 */
import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { Link } from 'react-router-dom'
import { Plus, Eye, EyeOff, Archive, Trash2, Pencil, ImageIcon } from 'lucide-react'
import { clsx } from 'clsx'
import { demander } from '../lib/dialogue'

interface Expo {
  id: number
  titre: string
  slug: string
  sous_titre: string | null
  statut: 'brouillon' | 'publie' | 'archive'
  ordre: number
  publie_at: string | null
  couverture_image_id: number | null
  updated_at: string
}

const STATUT_LABEL: Record<Expo['statut'], string> = {
  brouillon: 'Brouillon', publie: 'Publié', archive: 'Archivé',
}
const STATUT_COLOR: Record<Expo['statut'], string> = {
  brouillon: 'bg-gray-100 text-gray-600',
  publie: 'bg-green-100 text-green-700',
  archive: 'bg-amber-100 text-amber-700',
}

export default function AdminExpositions() {
  const qc = useQueryClient()
  const [filter, setFilter] = useState<'all' | 'publie' | 'brouillon'>('all')

  const { data: expos = [] } = useQuery<Expo[]>({
    queryKey: ['admin-expositions'],
    queryFn: () => axios.get('/api/admin/expositions').then(r => r.data),
  })

  const createMut = useMutation({
    mutationFn: () =>
      axios.post('/api/admin/expositions', { titre: 'Nouvelle exposition' }).then(r => r.data),
    onSuccess: (data) => {
      qc.invalidateQueries({ queryKey: ['admin-expositions'] })
      window.location.assign(`/admin/expositions/${data.id}`)
    },
  })

  const updateStatutMut = useMutation({
    mutationFn: ({ id, statut }: { id: number; statut: Expo['statut'] }) =>
      axios.put(`/api/admin/expositions/${id}`, { statut }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['admin-expositions'] }),
  })

  const deleteMut = useMutation({
    mutationFn: (id: number) => axios.delete(`/api/admin/expositions/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['admin-expositions'] }),
  })

  const filtered = expos.filter(e => filter === 'all' || e.statut === filter)

  return (
    <div className="max-w-5xl mx-auto p-6 space-y-6">
      <header className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold text-gray-900">Expositions virtuelles</h1>
          <p className="text-sm text-gray-400 mt-1">
            Parcours thématiques publiés sur le portail public.
          </p>
        </div>
        <button
          onClick={() => createMut.mutate()}
          className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-primary text-white text-sm hover:bg-primary/90"
        >
          <Plus size={14} /> Nouvelle exposition
        </button>
      </header>

      {/* Filtres */}
      <div className="inline-flex rounded-lg border border-gray-200 bg-white p-1 text-sm">
        {(['all', 'publie', 'brouillon'] as const).map(k => (
          <button
            key={k}
            onClick={() => setFilter(k)}
            className={clsx(
              'px-3 py-1.5 rounded-md',
              filter === k ? 'bg-primary text-white' : 'text-gray-500 hover:text-gray-800'
            )}
          >
            {k === 'all' ? 'Toutes' : k === 'publie' ? 'Publiées' : 'Brouillons'}
          </button>
        ))}
      </div>

      {/* Liste */}
      <div className="bg-white rounded-xl border border-gray-100 overflow-hidden">
        {filtered.length === 0 ? (
          <p className="text-sm text-gray-300 text-center py-12 italic">
            Aucune exposition pour ce filtre.
          </p>
        ) : (
          <ul className="divide-y divide-gray-50">
            {filtered.map(e => (
              <li key={e.id} className="flex items-center gap-4 px-4 py-3">
                <div className="w-16 h-16 shrink-0 rounded-lg overflow-hidden bg-gray-100 flex items-center justify-center">
                  {e.couverture_image_id ? (
                    <img
                      src={`/api/iiif/${e.couverture_image_id}/full/200,/0/default.jpg`}
                      alt={e.titre}
                      className="w-full h-full object-cover"
                    />
                  ) : (
                    <ImageIcon size={20} className="text-gray-300" />
                  )}
                </div>

                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2">
                    <Link
                      to={`/admin/expositions/${e.id}`}
                      className="text-sm font-medium text-gray-900 hover:text-primary truncate"
                    >
                      {e.titre}
                    </Link>
                    <span className={clsx('px-1.5 py-0.5 rounded text-[10px] font-medium uppercase', STATUT_COLOR[e.statut])}>
                      {STATUT_LABEL[e.statut]}
                    </span>
                  </div>
                  {e.sous_titre && (
                    <p className="text-xs text-gray-400 truncate">{e.sous_titre}</p>
                  )}
                  <p className="text-[10px] text-gray-300 mt-1">
                    /{e.slug} · maj {new Date(e.updated_at).toLocaleDateString('fr-FR')}
                  </p>
                </div>

                <div className="flex items-center gap-1">
                  {e.statut !== 'publie' && (
                    <button
                      onClick={() => updateStatutMut.mutate({ id: e.id, statut: 'publie' })}
                      title="Publier"
                      className="p-1.5 rounded-md hover:bg-green-50 text-green-600"
                    >
                      <Eye size={15} />
                    </button>
                  )}
                  {e.statut === 'publie' && (
                    <button
                      onClick={() => updateStatutMut.mutate({ id: e.id, statut: 'brouillon' })}
                      title="Dépublier"
                      className="p-1.5 rounded-md hover:bg-gray-50 text-gray-500"
                    >
                      <EyeOff size={15} />
                    </button>
                  )}
                  {e.statut !== 'archive' && (
                    <button
                      onClick={() => updateStatutMut.mutate({ id: e.id, statut: 'archive' })}
                      title="Archiver"
                      className="p-1.5 rounded-md hover:bg-amber-50 text-amber-600"
                    >
                      <Archive size={15} />
                    </button>
                  )}
                  <Link to={`/admin/expositions/${e.id}`} title="Éditer" className="p-1.5 rounded-md hover:bg-gray-50 text-gray-500">
                    <Pencil size={15} />
                  </Link>
                  <button
                    onClick={async () => {
                      if (await demander(`Supprimer définitivement « ${e.titre} » ?`)) {
                        deleteMut.mutate(e.id)
                      }
                    }}
                    title="Supprimer"
                    className="p-1.5 rounded-md hover:bg-red-50 text-red-500"
                  >
                    <Trash2 size={15} />
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}
