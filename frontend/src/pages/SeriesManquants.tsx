import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import { Library } from 'lucide-react'
import { useSite } from '../contexts/SiteContext'

const inputCls = 'border border-gray-200 rounded-lg px-3 py-2 text-sm focus:outline-none focus:border-primary'

export default function SeriesManquants() {
  const { sitesAgent: sites } = useSite()
  const [site, setSite] = useState('')
  const [serie, setSerie] = useState('')
  const { data, isLoading } = useQuery<any>({
    queryKey: ['series-manques', site, serie],
    queryFn: () => axios.get('/api/series/manques', { params: { site_id: site || undefined, serie: serie || undefined } }).then(r => r.data),
  })
  return (
    <div className="p-8 max-w-5xl">
      <h1 className="text-2xl font-bold text-gray-900 flex items-center gap-3 mb-1"><Library size={24} className="text-primary" /> Tomes manquants</h1>
      <p className="text-sm text-gray-500 mb-5">Séries dont la numérotation présente un trou. Le numéro vient de la zone 461 ou 225, sous-zone v, à défaut de la tomaison de l'exemplaire.</p>
      <div className="flex flex-wrap gap-2 mb-4">
        <input aria-label="Série" placeholder="Nom de la série" value={serie} onChange={e => setSerie(e.target.value)} className={inputCls} />
        {sites.length > 1 && (
          <select aria-label="Bibliothèque" value={site} onChange={e => setSite(e.target.value)} className={inputCls}>
            <option value="">Tout le réseau</option>
            {sites.map(s => <option key={s.id} value={s.id}>{s.nom}</option>)}
          </select>
        )}
      </div>
      <div className="bg-white rounded-xl shadow-card overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 text-xs text-gray-500"><tr>
            <th className="text-left px-4 py-2 font-medium">Série</th><th className="text-left px-3 py-2 font-medium">Présents</th>
            <th className="text-left px-3 py-2 font-medium">Manquants</th><th className="text-left px-3 py-2 font-medium">Notices</th></tr></thead>
          <tbody className="divide-y divide-gray-50">
            {(data?.series ?? []).map((s: any) => (
              <tr key={s.serie}>
                <td className="px-4 py-2 font-medium text-gray-800">{s.serie}</td>
                <td className="px-3 py-2 text-xs text-gray-500">{s.presents.slice(0, 40).join(', ')}{s.presents.length > 40 ? ` et ${s.presents.length - 40} autres` : ''}</td>
                <td className="px-3 py-2 font-semibold text-red-600">{s.manquants.slice(0, 40).join(', ')}{s.manquants.length > 40 ? ` et ${s.manquants.length - 40} autres` : ''}</td>
                <td className="px-3 py-2 text-xs">{s.notice_ids.slice(0, 8).map((id: number) => <Link key={id} className="text-primary hover:underline mr-2" to={`/notices/${id}`}>{id}</Link>)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {!isLoading && !data?.series?.length && <p className="py-10 text-center text-sm text-gray-400">Aucune série incomplète.</p>}
      </div>
    </div>
  )
}
