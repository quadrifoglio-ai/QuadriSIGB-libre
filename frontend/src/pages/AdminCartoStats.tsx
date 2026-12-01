import { useEffect, useRef, useState } from 'react'
import { appliquerFondDeCarte } from '../lib/fondDeCarte'
import { useQuery } from '@tanstack/react-query'
import { api } from '../lib/api'
import { Map as MapIcon } from 'lucide-react'

interface SiteStat { id: number; nom: string; latitude: number | null; longitude: number | null; valeur: number }
interface Carto { mesure: string; label: string; sites: SiteStat[]; total: number }

const MESURES = [
  { v: 'prets', label: 'Prêts' },
  { v: 'reservations', label: 'Réservations' },
  { v: 'exemplaires', label: 'Exemplaires (fonds)' },
  { v: 'usagers', label: 'Usagers rattachés' },
]

function CartoMap({ sites, label }: { sites: SiteStat[]; label: string }) {
  const mapRef = useRef<HTMLDivElement>(null)
  const inst = useRef<any>(null)
  useEffect(() => {
    const geo = sites.filter(s => s.latitude != null && s.longitude != null)
    if (!mapRef.current || geo.length === 0) return
    let cancelled = false
    ;(async () => {
      // Feuille de style et fond de plan servis par l'application, jamais par
      // un domaine tiers : la zone consultée dit où se trouvent les publics de
      // l'établissement, elle n'a pas à sortir. Voir lib/fondDeCarte.
      await import('leaflet/dist/leaflet.css')
      if (cancelled) return
      const L = await import('leaflet')
      if (cancelled || !mapRef.current) return
      const map = L.map(mapRef.current, { scrollWheelZoom: false })
      inst.current = map
      map.fitBounds(L.latLngBounds(geo.map(s => [s.latitude!, s.longitude!] as [number, number])),
        { padding: [50, 50], maxZoom: 14 })
      const avecFond = await appliquerFondDeCarte(L, map)
      if (cancelled) return
      const maxVal = Math.max(1, ...geo.map(s => s.valeur))
      geo.forEach(s => {
        const r = 8 + 32 * Math.sqrt(s.valeur / maxVal)   // rayon proportionnel (racine = aire ∝ valeur)
        L.circleMarker([s.latitude!, s.longitude!], {
          radius: r, color: '#0F2A3D', weight: 1, fillColor: '#1d6a96', fillOpacity: 0.55,
        }).addTo(map).bindPopup(`<strong>${s.nom}</strong><br>${label} : ${s.valeur}`)
          .bindTooltip(avecFond ? `${s.nom}` : `${s.nom} : ${s.valeur}`,
                       { permanent: !avecFond, direction: 'right', offset: [8, 0] })
      })
    })()
    return () => { cancelled = true; if (inst.current) { inst.current.remove(); inst.current = null } }
  }, [sites, label])
  return <div className="rounded-2xl overflow-hidden border border-gray-100 shadow-sm">
    <div ref={mapRef} style={{ height: 480, width: '100%' }} />
  </div>
}

export default function AdminCartoStats() {
  const [mesure, setMesure] = useState('prets')
  const [du, setDu] = useState('')
  const [au, setAu] = useState('')

  const { data, isLoading } = useQuery<Carto>({
    queryKey: ['carto-stats', mesure, du, au],
    queryFn: () => api.get(`/stats/carto?mesure=${mesure}${du ? `&du=${du}` : ''}${au ? `&au=${au}` : ''}`).then(r => r.data),
  })

  const sansCoords = data ? data.sites.filter(s => s.latitude == null).length : 0

  return (
    <div className="max-w-4xl mx-auto px-4 py-6">
      <h1 className="text-xl font-bold text-gray-900 flex items-center gap-2 mb-1">
        <MapIcon size={20} className="text-primary" /> Cartographie des statistiques
      </h1>
      <p className="text-sm text-gray-500 mb-5">
        Visualisez une mesure par bibliothèque sur une carte (taille des cercles proportionnelle à la valeur).
      </p>

      <div className="flex flex-wrap items-end gap-3 mb-5 p-4 bg-gray-50 rounded-xl">
        <label className="text-sm">
          <span className="block text-gray-600 mb-1">Mesure</span>
          <select value={mesure} onChange={e => setMesure(e.target.value)}
            className="rounded-lg border border-gray-200 px-3 py-2 text-sm">
            {MESURES.map(m => <option key={m.v} value={m.v}>{m.label}</option>)}
          </select>
        </label>
        <label className="text-sm">
          <span className="block text-gray-600 mb-1">Du</span>
          <input type="date" value={du} onChange={e => setDu(e.target.value)}
            className="rounded-lg border border-gray-200 px-3 py-2 text-sm" />
        </label>
        <label className="text-sm">
          <span className="block text-gray-600 mb-1">Au</span>
          <input type="date" value={au} onChange={e => setAu(e.target.value)}
            className="rounded-lg border border-gray-200 px-3 py-2 text-sm" />
        </label>
      </div>

      {isLoading ? (
        <p className="text-sm text-gray-400">Chargement…</p>
      ) : !data || data.sites.filter(s => s.latitude != null).length === 0 ? (
        <p className="text-sm text-amber-700 bg-amber-50 border border-amber-200 rounded-lg px-3 py-2">
          Aucune bibliothèque géolocalisée. Renseignez la latitude/longitude des sites dans <strong>Administration → Sites</strong>.
        </p>
      ) : (
        <>
          <p className="text-sm text-gray-600 mb-3">
            <strong>{data.label}</strong> : total réseau : <strong>{data.total}</strong>
            {sansCoords > 0 && <span className="text-gray-400"> ({sansCoords} site(s) sans coordonnées, non affiché(s))</span>}
          </p>
          <CartoMap sites={data.sites} label={data.label} />
        </>
      )}
    </div>
  )
}
