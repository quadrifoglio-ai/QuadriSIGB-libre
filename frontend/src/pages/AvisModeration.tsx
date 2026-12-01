import { useEffect, useState } from 'react'
import { Star, Check, X, RefreshCw } from 'lucide-react'
import axios from 'axios'
import { useAuth } from '../contexts/AuthContext'

interface AvisItem {
  id: number
  note: number
  commentaire: string | null
  statut: string
  created_at: string
  prenom: string
  usager_nom: string
  titre: string
}

export default function AvisModeration() {
  const { token } = useAuth()
  const [avis, setAvis] = useState<AvisItem[]>([])
  const [loading, setLoading] = useState(true)
  const [filter, setFilter] = useState('en_attente')
  const headers = { Authorization: `Bearer ${token}` }

  const fetchAvis = () => {
    setLoading(true)
    axios.get(`/api/avis?statut=${filter}`, { headers })
      .then(r => setAvis(r.data))
      .finally(() => setLoading(false))
  }

  useEffect(() => { fetchAvis() }, [filter])

  const updateStatut = async (id: number, statut: string) => {
    await axios.patch(`/api/avis/${id}/statut`, { statut }, { headers })
    setAvis(prev => prev.filter(a => a.id !== id))
  }

  return (
    <div className="max-w-4xl mx-auto">
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-xl font-bold text-gray-900">Modération des avis</h1>
        <div className="flex items-center gap-2">
          {['en_attente', 'approuve', 'rejete'].map(s => (
            <button key={s} onClick={() => setFilter(s)}
              className={`px-3 py-1.5 rounded-lg text-sm font-medium transition-colors ${
                filter === s ? 'bg-primary text-white' : 'bg-gray-100 text-gray-600 hover:bg-gray-200'
              }`}>
              {{ en_attente: 'En attente', approuve: 'Approuvés', rejete: 'Rejetés' }[s]}
            </button>
          ))}
        </div>
      </div>

      {loading ? (
        <div className="text-center py-12 text-gray-400 text-sm">Chargement...</div>
      ) : avis.length === 0 ? (
        <div className="text-center py-12 text-gray-400 text-sm">
          Aucun avis {filter === 'en_attente' ? 'en attente de modération' : filter === 'approuve' ? 'approuvé' : 'rejeté'}.
        </div>
      ) : (
        <div className="space-y-3">
          {avis.map(a => (
            <div key={a.id} className="bg-white rounded-xl border border-gray-100 p-4">
              <div className="flex items-start justify-between gap-4">
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 mb-1">
                    <span className="text-sm font-medium text-gray-900">{a.prenom} {a.usager_nom}</span>
                    <div className="flex items-center gap-0.5">
                      {[1, 2, 3, 4, 5].map(i => (
                        <Star key={i} size={12}
                          className={i <= a.note ? 'text-yellow-400 fill-yellow-400' : 'text-gray-300'} />
                      ))}
                    </div>
                    <span className="text-xs text-gray-400">
                      {new Date(a.created_at).toLocaleDateString('fr-FR')}
                    </span>
                  </div>
                  <p className="text-sm text-primary font-medium">{a.titre}</p>
                  {a.commentaire && <p className="text-sm text-gray-600 mt-1">{a.commentaire}</p>}
                </div>
                {filter === 'en_attente' && (
                  <div className="flex items-center gap-1.5 shrink-0">
                    <button onClick={() => updateStatut(a.id, 'approuve')}
                      className="flex items-center gap-1 px-3 py-1.5 bg-green-50 text-green-700 rounded-lg text-xs font-medium hover:bg-green-100 transition-colors">
                      <Check size={12} /> Approuver
                    </button>
                    <button onClick={() => updateStatut(a.id, 'rejete')}
                      className="flex items-center gap-1 px-3 py-1.5 bg-red-50 text-red-600 rounded-lg text-xs font-medium hover:bg-red-100 transition-colors">
                      <X size={12} /> Rejeter
                    </button>
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
