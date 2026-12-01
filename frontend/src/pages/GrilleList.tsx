import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { grillesApi, Grille } from '../lib/api'
import { Plus, Edit, Trash2, Star, LayoutGrid } from 'lucide-react'
import { demander } from '../lib/dialogue'

const TYPE_LABELS: Record<string, string> = {
  monographie: 'Monographie',
  dvd: 'DVD / Vidéo',
  periodique: 'Périodique',
  numerique: 'Numérique',
  manuscrit: 'Manuscrit',
  carte: 'Carte',
  texte_imprime: 'Texte imprimé', musique_notee: 'Musique notée', video: 'Vidéo', document_sonore: 'Document sonore', musique: 'Musique', ressource_electronique: 'Ressource électronique', multimedia: 'Multimédia', objet: 'Objet',
}

export default function GrilleList() {
  const qc = useQueryClient()
  const { data: grilles = [], isLoading } = useQuery({
    queryKey: ['grilles'],
    queryFn: grillesApi.list,
  })

  const createMutation = useMutation({
    mutationFn: () => grillesApi.create({
      nom: 'Nouvelle grille',
      type_doc: 'monographie',
      description: '',
      is_default: false,
      zones: [],
    }),
    onSuccess: (g) => {
      qc.invalidateQueries({ queryKey: ['grilles'] })
      window.location.href = `/admin/grilles/${g.id}`
    },
  })

  const deleteMutation = useMutation({
    mutationFn: grillesApi.delete,
    onSuccess: () => qc.invalidateQueries({ queryKey: ['grilles'] }),
  })

  const grouped = grilles.reduce((acc: Record<string, Grille[]>, g) => {
    if (!acc[g.type_doc]) acc[g.type_doc] = []
    acc[g.type_doc].push(g)
    return acc
  }, {})

  return (
    <div className="p-8">
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Grilles de saisie</h1>
          <p className="text-sm text-gray-500 mt-1">Configurez les zones UNIMARC affichées par type de document</p>
        </div>
        <button
          onClick={() => createMutation.mutate()}
          className="flex items-center gap-2 bg-primary text-white px-4 py-2 rounded-lg text-sm font-medium hover:bg-primary-700 shadow-btn transition-colors"
        >
          <Plus size={16} /> Nouvelle grille
        </button>
      </div>

      {isLoading ? (
        <div className="text-gray-400 text-sm">Chargement…</div>
      ) : Object.keys(grouped).length === 0 ? (
        <div className="text-center py-20 text-gray-400">
          <LayoutGrid size={48} className="mx-auto mb-4 opacity-30" />
          <p>Aucune grille configurée.</p>
        </div>
      ) : (
        <div className="space-y-6">
          {Object.entries(grouped).map(([type_doc, gs]) => (
            <div key={type_doc}>
              <h2 className="text-xs font-semibold text-gray-400 uppercase tracking-wide mb-2">
                {TYPE_LABELS[type_doc] ?? type_doc}
              </h2>
              <div className="bg-white rounded-xl shadow-card overflow-hidden">
                {gs.map((g, i) => (
                  <div
                    key={g.id}
                    className={`flex items-center gap-4 px-5 py-4 ${i < gs.length - 1 ? 'border-b border-gray-50' : ''}`}
                  >
                    <div className="flex-1">
                      <div className="flex items-center gap-2">
                        <span className="font-medium text-gray-900">{g.nom}</span>
                        {g.is_default && (
                          <span className="flex items-center gap-1 text-xs bg-amber-50 text-amber-600 px-2 py-0.5 rounded-full">
                            <Star size={10} /> défaut
                          </span>
                        )}
                      </div>
                      {g.description && (
                        <p className="text-xs text-gray-400 mt-0.5">{g.description}</p>
                      )}
                    </div>
                    <span className="text-xs text-gray-400">{g.zones?.length ?? 0} zones</span>
                    <div className="flex items-center gap-1">
                      <Link
                        to={`/admin/grilles/${g.id}`}
                        className="p-1.5 rounded hover:bg-gray-100 text-gray-400 hover:text-primary"
                      >
                        <Edit size={14} />
                      </Link>
                      <button
                        onClick={async () => { if (await demander(`Supprimer "${g.nom}" ?`)) deleteMutation.mutate(g.id) }}
                        className="p-1.5 rounded hover:bg-red-50 text-gray-400 hover:text-red-500"
                      >
                        <Trash2 size={14} />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
