import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import { Link } from 'react-router-dom'
import { Tags } from 'lucide-react'
import { dateFr } from '../lib/format'

/** Version en service et journal, tel que le dépôt le livre. */
export default function VersionsProduit() {
  const { data, isLoading } = useQuery<{ version: string; versions: { numero: string; date: string; changements: string[] }[] }>({
    queryKey: ['journal-versions'],
    queryFn: () => axios.get('/api/exploitation/journal-versions').then(r => r.data),
  })
  return (
    <div className="p-6 max-w-4xl">
      <h1 className="text-xl font-bold text-gray-900 flex items-center gap-2 mb-1"><Tags size={20} className="text-primary" aria-hidden /> Versions du produit</h1>
      <p className="text-sm text-gray-500 mb-5">Chaque version porte une balise de même numéro dans le dépôt du produit, qui livre aussi ce journal. La <Link to="/feuille-de-route" className="text-primary underline">feuille de route</Link> annonce les versions à venir.</p>
      <div className="grid sm:grid-cols-2 gap-3 mb-6" data-testid="version-en-service">
        <div className="bg-white rounded-xl shadow-card p-4"><p className="text-xs text-gray-500">Service en fonction</p><p className="text-2xl font-semibold text-gray-900">{data?.version ?? '…'}</p></div>
        <div className="bg-white rounded-xl shadow-card p-4"><p className="text-xs text-gray-500">Interface chargée dans ce navigateur</p><p className="text-2xl font-semibold text-gray-900">{__APP_VERSION__}</p>
          {data && data.version !== __APP_VERSION__ && <p role="alert" className="text-xs text-amber-700 mt-1">Rechargez la page : l'interface date d'une autre version.</p>}</div>
      </div>
      <h2 className="font-semibold text-gray-900 mb-3">Journal des versions</h2>
      {isLoading ? <p className="text-sm text-gray-400">Chargement…</p> : (
        <ol className="space-y-4" data-testid="journal-versions">
          {(data?.versions ?? []).map(v => (
            <li key={v.numero} className="bg-white rounded-xl shadow-card p-4">
              <p className="font-medium text-gray-900">{v.numero} <span className="text-xs text-gray-400 font-normal">{dateFr(v.date)}</span></p>
              <ul className="list-disc ml-5 mt-2 space-y-1 text-sm text-gray-700">{v.changements.map((c, i) => <li key={i}>{c}</li>)}</ul>
            </li>
          ))}
          {!data?.versions?.length && <li className="text-sm text-gray-400">Ce service ne porte aucun journal.</li>}
        </ol>
      )}
    </div>
  )
}
