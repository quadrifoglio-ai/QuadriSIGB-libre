import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { api } from '../lib/api'
import { ListOrdered } from 'lucide-react'

interface Item { id: number; forme_retenue: string; type_autorite: string }
interface IndexResp { items: Item[]; total: number; limit: number; offset: number }

const LETTRES = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ'.split('')
const LIMIT = 100

export default function AdminIndexMatieres() {
  const [lettre, setLettre] = useState('A')
  const [page, setPage] = useState(0)

  const { data, isLoading } = useQuery<IndexResp>({
    queryKey: ['index-matieres', lettre, page],
    queryFn: () => api.get(`/autorites/index?type_autorite=SC&lettre=${encodeURIComponent(lettre)}&limit=${LIMIT}&offset=${page * LIMIT}`).then(r => r.data),
  })

  const setL = (l: string) => { setLettre(l); setPage(0) }
  const total = data?.total ?? 0
  const nbPages = Math.ceil(total / LIMIT)

  return (
    <div className="max-w-3xl mx-auto px-4 py-6">
      <h1 className="text-xl font-bold text-gray-900 flex items-center gap-2 mb-1">
        <ListOrdered size={20} className="text-primary" /> Index alphabétique des vedettes-matière
      </h1>
      <p className="text-sm text-gray-500 mb-4">
        Parcours du vocabulaire matières (Rameau et autorités sujet) par ordre alphabétique.
      </p>

      <div className="flex flex-wrap gap-1 mb-5">
        {LETTRES.map(l => (
          <button key={l} onClick={() => setL(l)}
            className={`w-8 h-8 rounded-lg text-sm font-medium ${lettre === l ? 'bg-primary text-white' : 'bg-gray-100 text-gray-600 hover:bg-gray-200'}`}>
            {l}
          </button>
        ))}
      </div>

      {isLoading ? (
        <p className="text-sm text-gray-400">Chargement…</p>
      ) : !data || data.items.length === 0 ? (
        <p className="text-sm text-gray-400">Aucune vedette pour « {lettre} ».</p>
      ) : (
        <>
          <p className="text-xs text-gray-400 mb-2">{total} vedette(s) commençant par « {lettre} »</p>
          <ul className="divide-y divide-gray-100 border border-gray-100 rounded-xl overflow-hidden bg-white">
            {data.items.map(it => (
              <li key={it.id}>
                <Link to={`/autorites/${it.id}`} className="block px-4 py-2 text-sm text-gray-700 hover:bg-gray-50 hover:text-primary">
                  {it.forme_retenue}
                </Link>
              </li>
            ))}
          </ul>
          {nbPages > 1 && (
            <div className="flex items-center justify-center gap-3 mt-4 text-sm">
              <button disabled={page === 0} onClick={() => setPage(p => p - 1)}
                className="px-3 py-1.5 rounded-lg bg-gray-100 disabled:opacity-40">Précédent</button>
              <span className="text-gray-500">{page + 1} / {nbPages}</span>
              <button disabled={page + 1 >= nbPages} onClick={() => setPage(p => p + 1)}
                className="px-3 py-1.5 rounded-lg bg-gray-100 disabled:opacity-40">Suivant</button>
            </div>
          )}
        </>
      )}
    </div>
  )
}
