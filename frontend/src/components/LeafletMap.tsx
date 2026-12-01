import { useEffect, useRef } from 'react'
import { appliquerFondDeCarte } from '../lib/fondDeCarte'

function echapper(texte: unknown): string {
  return String(texte ?? '').replace(/[&<>"']/g, c => (
    { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' } as Record<string, string>)[c])
}

const COULEUR_STATUT = { ouvert: '#15803d', ferme: '#b91c1c', inconnu: '#4b5563' }

export default function LeafletMap({ sites, height = 300 }: { sites: any[]; height?: number }) {
  const mapRef = useRef<HTMLDivElement>(null)
  const mapInstance = useRef<any>(null)

  useEffect(() => {
    if (!mapRef.current || !sites.length) return
    let cancelled = false
    ;(async () => {
      // Feuille de style, marqueurs et fond de plan servis par l'application
      // elle-même : aucune requête ne part vers un domaine tiers, ce qui se
      // vérifie dans l'onglet réseau du navigateur. Une carte du catalogue
      // public ne doit rien faire savoir d'un lecteur à un service extérieur
      // or les tuiles, elles, partaient bien vers un serveur extérieur, et
      // lui apprenaient la zone consultée. Voir lib/fondDeCarte.
      await import('leaflet/dist/leaflet.css')
      if (cancelled) return
      const L = await import('leaflet')
      const [icone2x, icone, ombre] = await Promise.all([
        import('leaflet/dist/images/marker-icon-2x.png'),
        import('leaflet/dist/images/marker-icon.png'),
        import('leaflet/dist/images/marker-shadow.png'),
      ])
      if (cancelled || !mapRef.current) return
      delete (L.Icon.Default.prototype as any)._getIconUrl
      L.Icon.Default.mergeOptions({
        iconRetinaUrl: icone2x.default,
        iconUrl: icone.default,
        shadowUrl: ombre.default,
      })

      const map = L.map(mapRef.current, { scrollWheelZoom: false })
      mapInstance.current = map

      const bounds = L.latLngBounds(sites.map(s => [s.latitude, s.longitude] as [number, number]))
      map.fitBounds(bounds, { padding: [50, 50], maxZoom: 15 })

      // Le fond s'applique une fois la vue cadrée : sans étendue, il n'y aurait
      // ni quadrillage ni échelle à tracer.
      const avecFond = await appliquerFondDeCarte(L, map)
      if (cancelled) return

      sites.forEach(s => {
        const titre = s.nom ?? s.titre ?? ''
        const nom = echapper(titre)
        const corps = s.url
          ? `<a href="${echapper(s.url)}" style="color:#1d6a96;font-weight:600">${nom}</a>`
          : `<strong>${nom}</strong>`
        // Le statut se lit dans la bulle en toutes lettres ; la couleur du repère l'annonce sans changer de page.
        const statut = s.ouverture
          ? `<br><span style="font-weight:600;color:${s.ouverture.ouvert === true ? COULEUR_STATUT.ouvert : s.ouverture.ouvert === false ? COULEUR_STATUT.ferme : COULEUR_STATUT.inconnu}">${echapper(s.ouverture.libelle)}</span>`
          : ''
        const options: any = { alt: titre, title: titre }
        if (s.ouverture) {
          const couleur = s.ouverture.ouvert === true ? COULEUR_STATUT.ouvert : s.ouverture.ouvert === false ? COULEUR_STATUT.ferme : COULEUR_STATUT.inconnu
          options.icon = L.divIcon({
            className: '',
            html: `<span style="display:block;width:20px;height:20px;border-radius:50%;background:${couleur};border:3px solid #fff;box-shadow:0 1px 4px rgba(0,0,0,.5)"></span>`,
            iconSize: [20, 20], iconAnchor: [10, 10], popupAnchor: [0, -10],
          })
        }
        const marqueur = L.marker([s.latitude, s.longitude], options).addTo(map)
          .bindPopup(`${corps}${s.adresse ? '<br>' + echapper(s.adresse) : ''}${statut}`)
        // La bulle s'ouvre au survol et au clavier : la page ne change pas tant que le lecteur ne suit pas le lien.
        marqueur.on('mouseover', () => marqueur.openPopup())
        marqueur.on('keypress', () => marqueur.openPopup())
        // Sans fond cartographique, un point nu ne dit rien : on affiche le nom
        // à côté du repère pour que la carte reste lisible.
        if (!avecFond && titre) {
          marqueur.bindTooltip(titre, { permanent: true, direction: 'right', offset: [10, -10] })
        }
      })
    })()
    return () => {
      cancelled = true
      if (mapInstance.current) {
        mapInstance.current.remove()
        mapInstance.current = null
      }
    }
  }, [sites])

  return (
    <div className="rounded-2xl overflow-hidden border border-gray-100 shadow-sm" role="region" aria-label="Carte interactive des bibliothèques">
      <div ref={mapRef} style={{ height, width: '100%' }} />
    </div>
  )
}
