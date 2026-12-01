/**
 * Mise en ligne d'une nouvelle version pendant qu'un onglet reste ouvert.
 *
 * Chaque page de l'application arrive en morceau séparé, chargé à la première visite. Une mise en
 * ligne remplace ces morceaux : l'onglet ouvert sur l'ancienne version demande alors un morceau
 * qui n'existe plus, le serveur répond 404 et la page resterait blanche. Vite signale cet échec par
 * l'événement « vite:preloadError » ; on recharge alors l'onglet, qui reçoit la nouvelle version.
 * Un second échec dans les trente secondes n'entraîne pas de nouveau rechargement : la panne ne
 * vient plus de la version, et l'onglet ne doit pas boucler.
 */

export const CLE_RECHARGEMENT = 'quadrisigb-rechargement-version'
export const DELAI_ENTRE_RECHARGEMENTS_MS = 30_000

type Stockage = Pick<Storage, 'getItem' | 'setItem'>

export function doitRecharger(stockage: Stockage | null, maintenant: number): boolean {
  let dernier: string | null = null
  try { dernier = stockage ? stockage.getItem(CLE_RECHARGEMENT) : null } catch { dernier = null }
  if (dernier && maintenant - Number(dernier) < DELAI_ENTRE_RECHARGEMENTS_MS) return false
  try { stockage?.setItem(CLE_RECHARGEMENT, String(maintenant)) } catch { /* stockage refusé : on recharge quand même */ }
  return true
}

interface Fenetre {
  addEventListener: (type: string, ecouteur: (evenement: Event) => void) => void
  location: { reload: () => void }
  sessionStorage?: Stockage
}

export function installerRechargementApresMiseEnLigne(fenetre: Fenetre, horloge: () => number = Date.now): void {
  fenetre.addEventListener('vite:preloadError', evenement => {
    let stockage: Stockage | null = null
    try { stockage = fenetre.sessionStorage ?? null } catch { stockage = null }
    if (!doitRecharger(stockage, horloge())) return
    evenement.preventDefault()
    fenetre.location.reload()
  })
}
