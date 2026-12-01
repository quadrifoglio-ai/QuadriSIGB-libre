import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import axios from 'axios'
import { Link } from 'react-router-dom'
import { Unlink, RefreshCw, ExternalLink, CheckCircle2 } from 'lucide-react'
import SortHeader from '../components/SortHeader'
import { useSort } from '../hooks/useSort'

interface LienCasse {
  id: number; notice_id: number; url: string; http_code: number | null; checked_at: string | null; titre: string
}

export default function AdminLiensCasses() {
  const qc = useQueryClient()
  const { data: liens = [], isLoading } = useQuery<LienCasse[]>({
    queryKey: ['dam-liens-casses'],
    queryFn: () => axios.get('/api/dam/liens-casses').then(r => r.data),
  })
  const { sorted, sort, toggle: sortBy } = useSort<LienCasse>(liens)
  const verifMut = useMutation({
    mutationFn: () => axios.post('/api/dam/verif-liens').then(r => r.data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['dam-liens-casses'] }),
  })
  // Vérifier un lien suppose de le joindre : c'est la seule tâche planifiée qui
  // sorte du réseau de l'établissement. Elle doit donc pouvoir être arrêtée.
  const { data: parametres = {} } = useQuery<Record<string, { valeur: string }>>({
    queryKey: ['parametres'],
    queryFn: () => axios.get('/api/parametres').then(r => r.data),
  })
  const hebdoActive = parametres['verif_liens_856_actif']?.valeur !== '0'
  const hebdoMut = useMutation({
    mutationFn: (actif: boolean) =>
      axios.put('/api/parametres/verif_liens_856_actif', { valeur: actif ? '1' : '0' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['parametres'] }),
  })

  return (
    <div className="p-6 max-w-4xl mx-auto">
      <div className="flex items-center justify-between mb-2">
        <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-2"><Unlink className="text-primary" /> Liens cassés (ressources 856)</h1>
        <button onClick={() => verifMut.mutate()} disabled={verifMut.isPending}
          className="flex items-center gap-1 bg-primary text-white px-3 py-2 rounded-lg text-sm font-semibold disabled:opacity-50">
          <RefreshCw size={15} className={verifMut.isPending ? 'animate-spin' : ''} /> Vérifier maintenant
        </button>
      </div>
      <p className="text-sm text-gray-500 mb-4">Intégrité des liens de ressource électronique (zone UNIMARC 856$u) des notices. Bouton ci-dessus pour relancer immédiatement.</p>

      <div className="bg-gray-50 border border-gray-200 rounded-lg px-3 py-2.5 mb-4">
        <label className="flex items-start gap-2 text-sm text-gray-700">
          <input type="checkbox" className="mt-0.5" checked={hebdoActive}
            disabled={hebdoMut.isPending}
            onChange={e => hebdoMut.mutate(e.target.checked)} />
          <span>
            Vérifier automatiquement les liens chaque dimanche à 4 h 30
            <span className="block text-xs text-gray-500 mt-0.5">
              Contrôler un lien suppose de joindre le site qui l'héberge : c'est la seule tâche planifiée qui sorte du réseau de l'établissement. Là où la politique de sécurité l'interdit, décochez : la vérification reste lançable à la demande par le bouton ci-dessus.
            </span>
          </span>
        </label>
      </div>

      {verifMut.isSuccess && (
        <div className="bg-blue-50 border border-blue-200 text-blue-800 text-sm px-3 py-2 rounded-lg mb-3">
          Vérification terminée : {verifMut.data.verifies} lien(s) contrôlé(s), {verifMut.data.casses} cassé(s).
        </div>
      )}

      <div className="bg-white border border-gray-200 rounded-xl overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 text-gray-500 text-xs uppercase">
            <tr>
              <SortHeader label="Notice" sortKey="titre" sort={sort} onSort={sortBy} className="text-left px-3 py-2" />
              <SortHeader label="Lien (856$u)" sortKey="url" sort={sort} onSort={sortBy} className="text-left px-3 py-2" />
              <SortHeader label="Code" sortKey="http_code" sort={sort} onSort={sortBy} className="text-left px-3 py-2" />
              <SortHeader label="Vérifié le" sortKey="checked_at" sort={sort} onSort={sortBy} className="text-left px-3 py-2" />
            </tr>
          </thead>
          <tbody>
            {isLoading && <tr><td colSpan={4} className="text-center py-6 text-gray-400">Chargement…</td></tr>}
            {!isLoading && liens.length === 0 && (
              <tr><td colSpan={4} className="text-center py-8 text-green-600 flex items-center justify-center gap-2"><CheckCircle2 size={16} /> Aucun lien cassé détecté.</td></tr>
            )}
            {sorted.map(l => (
              <tr key={l.id} className="border-t border-gray-100 hover:bg-gray-50">
                <td className="px-3 py-2">
                  <Link to={`/notices/${l.notice_id}`} className="text-primary hover:underline font-medium">{l.titre}</Link>
                  <span className="text-xs text-gray-400 ml-1">#{l.notice_id}</span>
                </td>
                <td className="px-3 py-2 text-gray-500 truncate max-w-xs">
                  <a href={l.url} target="_blank" rel="noreferrer" className="hover:text-primary inline-flex items-center gap-1">{l.url} <ExternalLink size={11} /></a>
                </td>
                <td className="px-3 py-2 text-red-600">{l.http_code ?? 'introuvable'}</td>
                <td className="px-3 py-2 text-gray-400">{l.checked_at ? new Date(l.checked_at).toLocaleString('fr-FR') : ''}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
