import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import { MapPin } from 'lucide-react'
import LeafletMap from '../components/LeafletMap'

export default function PublicCarte() {
  const { data: docs = [], isLoading } = useQuery<any[]>({
    queryKey: ['public-carte'],
    queryFn: () => axios.get('/api/public/carte').then(r => r.data),
    staleTime: 5 * 60 * 1000,
  })

  return (
    <div className="max-w-5xl mx-auto px-4 py-10 space-y-6">
      <header className="flex items-start gap-3">
        <MapPin size={28} className="text-primary mt-1" />
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Carte des documents</h1>
          <p className="text-gray-500 text-sm mt-1">
            Documents localisés à partir de leurs métadonnées géographiques (coordonnées GPS).
          </p>
        </div>
      </header>

      {isLoading && <p className="text-sm text-gray-400 italic">Chargement…</p>}
      {!isLoading && docs.length === 0 && (
        <p className="text-sm text-gray-400 italic">Aucun document géolocalisé pour le moment.</p>
      )}
      {docs.length > 0 && (
        <>
          <LeafletMap sites={docs} height={500} />
          <p className="text-xs text-gray-400">{docs.length} document{docs.length > 1 ? 's' : ''} localisé{docs.length > 1 ? 's' : ''}. Cliquez un repère pour ouvrir la notice.</p>
        </>
      )}
    </div>
  )
}
