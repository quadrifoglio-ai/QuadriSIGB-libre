import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'

const CLE = 'guichet_lecteur'

/** Le lecteur en cours suit l'agent d'une fonction à l'autre du guichet. */
export function usageGuichet() {
  const [usagerActif, setActif] = useState<number | null>(() => {
    try { const v = sessionStorage.getItem(CLE); return v ? Number(v) : null } catch { return null }
  })
  const poserUsager = useCallback((id: number | null) => {
    try { if (id) sessionStorage.setItem(CLE, String(id)); else sessionStorage.removeItem(CLE) } catch { /* poste sans stockage */ }
    setActif(id)
  }, [])
  return { usagerActif, poserUsager }
}

function lecteurActif(): number | null {
  try { const v = sessionStorage.getItem(CLE); return v ? Number(v) : null } catch { return null }
}

/** Bascule en un clic, ou par Alt et un chiffre, entre les fonctions du guichet. */
export function BarreGuichet() {
  const naviguer = useNavigate()
  const fonctions = [
    { touche: '1', libelle: 'Prêt', vers: () => '/pret' },
    { touche: '2', libelle: 'Retour', vers: () => '/retour' },
    { touche: '3', libelle: 'Renouvellement', vers: () => lecteurActif() ? `/usagers/${lecteurActif()}?onglet=prets` : '/recherche-prets' },
    { touche: '4', libelle: 'Réservation', vers: () => '/reservations' },
    { touche: '5', libelle: 'Inscription', vers: () => '/usagers/nouveau' },
    { touche: '6', libelle: 'Compte du lecteur', vers: () => lecteurActif() ? `/usagers/${lecteurActif()}` : '/usagers' },
    { touche: '7', libelle: 'Amendes', vers: () => '/amendes' },
    { touche: '8', libelle: 'Catalogage', vers: () => '/notices' },
  ]
  useEffect(() => {
    const f = (e: KeyboardEvent) => {
      if (!e.altKey || e.ctrlKey || e.metaKey) return
      const cible = fonctions.find(x => x.touche === e.key)
      if (cible) { e.preventDefault(); naviguer(cible.vers()) }
    }
    window.addEventListener('keydown', f)
    return () => window.removeEventListener('keydown', f)
  }, [])
  return (
    <nav aria-label="Fonctions du guichet" className="flex flex-wrap gap-1.5 mt-3" data-testid="barre-guichet">
      {fonctions.map(x => (
        <Link key={x.touche} to={x.vers()} title={`Alt+${x.touche}`} className="px-2.5 py-1 rounded-lg bg-white border border-gray-200 text-xs text-gray-600 hover:border-primary/40 hover:text-primary">
          {x.libelle}<span className="ml-1 text-[10px] text-gray-400">Alt+{x.touche}</span>
        </Link>))}
    </nav>
  )
}
