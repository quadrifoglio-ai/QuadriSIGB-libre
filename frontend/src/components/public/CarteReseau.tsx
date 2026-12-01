import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import LeafletMap from '../LeafletMap'
import { useSiteConfig } from '../../hooks/useSiteConfig'

export interface SiteReseau {
  id: number; nom: string; adresse?: string; latitude?: number; longitude?: number; url?: string | null; image_url?: string | null
  services: { id: number; libelle: string }[]
  ouverture: { ouvert: boolean | null; libelle: string; motif?: string | null }
}

export function StatutOuverture({ etat }: { etat: SiteReseau['ouverture'] }) {
  const couleur = etat.ouvert === true ? 'text-green-700' : etat.ouvert === false ? 'text-red-700' : 'text-gray-600'
  const point = etat.ouvert === true ? 'bg-green-600' : etat.ouvert === false ? 'bg-red-600' : 'bg-gray-400'
  return (
    <span className={`inline-flex items-center gap-1.5 text-xs font-medium shrink-0 ${couleur}`}>
      <span className={`w-2 h-2 rounded-full ${point}`} aria-hidden />
      {etat.libelle}{etat.motif ? ` : ${etat.motif}` : ''}
    </span>
  )
}

/** Carte des bibliothèques : statut à l'instant, bulle au survol, lien vers chaque page, filtre par service. */
export default function CarteReseau({ hauteur = 300, titre }: { hauteur?: number; titre?: string }) {
  const { carteServicesActive } = useSiteConfig()
  const [voulus, setVoulus] = useState<number[]>([])
  const { data } = useQuery<{ sites: SiteReseau[] }>({
    queryKey: ['public-reseau', voulus],
    queryFn: () => axios.get('/api/public/reseau', {
      params: { services: voulus }, paramsSerializer: { indexes: null },
    }).then(r => r.data),
    placeholderData: precedent => precedent,
    staleTime: 60 * 1000,
  })
  const { data: services = [] } = useQuery<{ id: number; libelle: string }[]>({
    queryKey: ['public-services-bibliotheques'],
    queryFn: () => axios.get('/api/public/services-bibliotheques').then(r => r.data),
    enabled: carteServicesActive,
  })
  const sites = data?.sites ?? []
  const situes = useMemo(() => sites.filter(s => s.latitude && s.longitude), [sites])
  if (!data || (sites.length === 0 && voulus.length === 0)) return null

  return (
    <div>
      {titre && <h2 className="text-base font-semibold text-gray-900 mb-3">{titre}</h2>}
      {carteServicesActive && services.length > 0 && (
        <fieldset className="mb-3">
          <legend className="text-xs font-semibold text-gray-700 mb-1.5">Filtrer par service</legend>
          <div className="flex flex-wrap gap-x-4 gap-y-1.5">
            {services.map(s => (
              <label key={s.id} className="flex items-center gap-1.5 text-sm text-gray-800 cursor-pointer">
                <input type="checkbox" checked={voulus.includes(s.id)}
                  onChange={e => setVoulus(v => e.target.checked ? [...v, s.id] : v.filter(x => x !== s.id))} />
                {s.libelle}
              </label>
            ))}
          </div>
        </fieldset>
      )}
      {situes.length > 0 && <LeafletMap sites={situes} height={hauteur} />}
      {sites.length === 0
        ? <p className="text-sm text-gray-600 mt-3" role="status">Aucune bibliothèque ne propose tous ces services.</p>
        : (
          <ul className="mt-3 grid grid-cols-1 sm:grid-cols-2 gap-x-6 gap-y-1">
            {sites.map(s => (
              <li key={s.id} className="min-w-0 flex items-start justify-between gap-3 py-1 text-sm">
                {s.url
                  ? <Link to={s.url} className="text-gray-900 font-medium hover:text-primary underline-offset-2 hover:underline break-words min-w-0">{s.nom}</Link>
                  : <span className="text-gray-900 font-medium break-words min-w-0">{s.nom}</span>}
                <StatutOuverture etat={s.ouverture} />
              </li>
            ))}
          </ul>
        )}
    </div>
  )
}
