import axios from 'axios'

/**
 * Fond de plan des cartes.
 *
 * Les tuiles venaient d'un serveur extérieur, appelé directement par le
 * navigateur du lecteur : celui-ci apprenait donc quelle zone était consultée,
 * sur quel catalogue, et depuis quelle adresse réseau. Le fond de plan est
 * désormais un réglage, vide par défaut, et la carte reste lisible sans lui.
 *
 * `carte_fond_url` : gabarit de tuiles servi par l'établissement ou par un
 *     service qu'il a retenu, par exemple
 *     https://tuiles.ma-collectivite.fr/{z}/{x}/{y}.png
 * `carte_fond_attribution` : la mention à afficher, exigée par la plupart des
 *     fournisseurs de fonds de plan.
 *
 * Tant que le gabarit est vide, la carte affiche un canevas neutre : quadrillage
 * des degrés, échelle métrique et repères des sites. On y lit les positions
 * relatives et les distances, ce qui suffit à situer un réseau de lecture
 * publique, et aucune requête ne part vers un domaine tiers.
 */

let promesseParametres: Promise<Record<string, string>> | null = null

function parametresPublics(): Promise<Record<string, string>> {
  if (!promesseParametres) {
    promesseParametres = axios.get('/api/public/params')
      .then(r => r.data || {})
      .catch(() => ({}))
  }
  return promesseParametres
}

/** Trace un quadrillage des degrés entiers sur l'étendue visible. */
function quadrillage(L: any, carte: any) {
  const couche = L.layerGroup().addTo(carte)
  const style = { color: '#94a3b8', weight: 1, opacity: 0.45, interactive: false }

  function redessiner() {
    // Tant que la carte n'a pas de vue, il n'y a pas d'étendue à quadriller :
    // le tracé se fera au premier cadrage.
    if (!carte._loaded) return
    couche.clearLayers()
    const b = carte.getBounds()
    const etendue = Math.max(b.getNorth() - b.getSouth(), b.getEast() - b.getWest())
    const pas = etendue > 12 ? 5 : etendue > 4 ? 2 : etendue > 1.5 ? 1 : etendue > 0.6 ? 0.5 : 0.1
    const arrondi = (v: number) => Math.floor(v / pas) * pas
    for (let lat = arrondi(b.getSouth()); lat <= b.getNorth() + pas; lat += pas) {
      L.polyline([[lat, b.getWest() - pas], [lat, b.getEast() + pas]], style).addTo(couche)
    }
    for (let lon = arrondi(b.getWest()); lon <= b.getEast() + pas; lon += pas) {
      L.polyline([[b.getSouth() - pas, lon], [b.getNorth() + pas, lon]], style).addTo(couche)
    }
  }

  redessiner()
  carte.on('moveend zoomend', redessiner)
}

/**
 * Applique le fond de plan à une carte Leaflet.
 * Renvoie true si un fond de tuiles configuré a été posé, false si la carte
 * s'affiche sur le canevas neutre.
 */
export async function appliquerFondDeCarte(L: any, carte: any): Promise<boolean> {
  const params = await parametresPublics()
  const gabarit = (params.carte_fond_url || '').trim()

  L.control.scale({ imperial: false, position: 'bottomleft' }).addTo(carte)

  if (gabarit) {
    L.tileLayer(gabarit, {
      attribution: (params.carte_fond_attribution || '').trim() || undefined,
    }).addTo(carte)
    return true
  }

  const conteneur = carte.getContainer() as HTMLElement
  conteneur.style.background = '#eef2f7'
  quadrillage(L, carte)
  carte.attributionControl.addAttribution(
    'Repères et échelle : aucun fond de plan extérieur configuré')
  return false
}
