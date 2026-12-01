import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Accessibility, Feather, WifiOff } from 'lucide-react'
import { useSiteConfig } from '../../hooks/useSiteConfig'

const CLE = 'portail_affichage_adapte'
const REGLAGES = [
  { attribut: 'data-contraste', libelle: 'Contraste renforcé' },
  { attribut: 'data-grands-caracteres', libelle: 'Grands caractères' },
  { attribut: 'data-espacement', libelle: 'Texte plus espacé' },
  { attribut: 'data-sans-animation', libelle: 'Sans animation' },
]

function lire(): string[] {
  try {
    const valeur = JSON.parse(localStorage.getItem(CLE) ?? '[]')
    return Array.isArray(valeur) ? valeur : []
  } catch { return [] }
}

function appliquer(actifs: string[]) {
  REGLAGES.forEach(({ attribut }) => {
    if (actifs.includes(attribut)) document.documentElement.setAttribute(attribut, '')
    else document.documentElement.removeAttribute(attribut)
  })
}

/** Bandeau de toutes les pages du portail : affichage adapté, version allégée, état de la connexion. */
export default function AffichageAdapte() {
  const { affichageAdapteActif, versionAllegeeActive } = useSiteConfig()
  const [actifs, setActifs] = useState<string[]>(lire)
  const [ouvert, setOuvert] = useState(false)
  const [enLigne, setEnLigne] = useState(typeof navigator === 'undefined' ? true : navigator.onLine)
  const zone = useRef<HTMLDivElement>(null)

  useEffect(() => {
    appliquer(affichageAdapteActif ? actifs : [])
    try { localStorage.setItem(CLE, JSON.stringify(actifs)) } catch { /* navigation privée : le réglage vaut pour la page */ }
    // Quitter le portail rend à l'administration son affichage habituel.
    return () => appliquer([])
  }, [actifs, affichageAdapteActif])

  useEffect(() => {
    const suivre = () => setEnLigne(navigator.onLine)
    window.addEventListener('online', suivre)
    window.addEventListener('offline', suivre)
    return () => { window.removeEventListener('online', suivre); window.removeEventListener('offline', suivre) }
  }, [])

  useEffect(() => {
    if (!ouvert) return
    const fermerAuClic = (e: MouseEvent) => { if (!zone.current?.contains(e.target as Node)) setOuvert(false) }
    const fermerAuClavier = (e: KeyboardEvent) => { if (e.key === 'Escape') setOuvert(false) }
    document.addEventListener('mousedown', fermerAuClic)
    document.addEventListener('keydown', fermerAuClavier)
    return () => { document.removeEventListener('mousedown', fermerAuClic); document.removeEventListener('keydown', fermerAuClavier) }
  }, [ouvert])

  const lien = 'inline-flex items-center gap-1.5 text-xs font-medium text-gray-700 hover:text-primary px-2 py-1 rounded'
  return (
    <>
      {!enLigne && (
        <p role="status" className="bg-amber-50 border-b border-amber-200 text-amber-900 text-xs px-4 py-2 flex items-center justify-center gap-2">
          <WifiOff size={13} aria-hidden /> Vous êtes hors connexion : l'agenda déjà consulté reste lisible, le catalogue et le compte demandent le réseau.
        </p>
      )}
      {(affichageAdapteActif || versionAllegeeActive) && (
        <div className="bg-gray-50 border-b border-gray-100">
          <div className="max-w-5xl mx-auto px-4 flex items-center justify-end gap-2" ref={zone}>
            {versionAllegeeActive && (
              <a href="/api/public/allege" className={lien}><Feather size={13} aria-hidden /> Version allégée</a>
            )}
            {affichageAdapteActif && (
              <div className="relative">
                <button type="button" onClick={() => setOuvert(o => !o)} aria-expanded={ouvert} aria-controls="reglages-affichage" className={lien}>
                  <Accessibility size={15} aria-hidden /> Affichage adapté
                </button>
                {ouvert && (
                  <div id="reglages-affichage" className="absolute right-0 top-full mt-1 z-50 w-64 bg-white border border-gray-200 rounded-xl shadow-lg p-4 space-y-2">
                    {REGLAGES.map(({ attribut, libelle }) => (
                      <label key={attribut} className="flex items-center gap-2 text-sm text-gray-800 cursor-pointer">
                        <input type="checkbox" checked={actifs.includes(attribut)}
                          onChange={e => setActifs(a => e.target.checked ? [...a, attribut] : a.filter(x => x !== attribut))} />
                        {libelle}
                      </label>
                    ))}
                    <Link to="/accessibilite" onClick={() => setOuvert(false)} className="block text-xs text-primary underline pt-1">
                      Accessibilité du portail
                    </Link>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </>
  )
}
