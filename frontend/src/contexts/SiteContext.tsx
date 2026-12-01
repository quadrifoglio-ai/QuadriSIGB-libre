import { createContext, useContext, useState, useEffect, ReactNode } from 'react'
import axios from 'axios'

interface Site {
  id: number; code: string; nom: string
  ville?: string; actif: boolean
}

export interface Perimetre {
  restreint: boolean
  sites: { id: number; code: string; nom: string }[]
  acquisitions_mode: string
  usagers_visibilite: string
  cartes_mode: string
  acquisitions_cloisonnees: boolean
  usagers_cloisonnes: boolean
}

interface SiteCtx {
  sites: Site[]
  // Bibliothèques où l'agent connecté peut travailler : tout le réseau s'il n'est pas limité.
  sitesAgent: Site[]
  perimetre: Perimetre | null
  siteActif: Site | null
  setSiteActif: (s: Site) => void
  reloadSites: () => Promise<Site[]>
  loading: boolean
}

const Ctx = createContext<SiteCtx | null>(null)

export function SiteProvider({ children }: { children: ReactNode }) {
  const [sites, setSites] = useState<Site[]>([])
  const [siteActif, setSiteActifState] = useState<Site | null>(null)
  const [perimetre, setPerimetre] = useState<Perimetre | null>(null)
  const [loading, setLoading] = useState(true)

  const loadSites = async (): Promise<Site[]> => {
    const token = localStorage.getItem('sigb_token')
    if (!token) { setLoading(false); return [] }
    setLoading(true)
    try {
      const r = await axios.get('/api/sites', { headers: { Authorization: `Bearer ${token}` } })
      const actifs = (r.data as Site[]).filter((s: Site) => s.actif)
      setSites(actifs)
      // La lecture du périmètre ne doit jamais empêcher l'agent de travailler.
      let accessibles: Site[] = actifs
      try {
        const p = await axios.get('/api/reseau/perimetre', { headers: { Authorization: `Bearer ${token}` } })
        setPerimetre(p.data)
        if (p.data.restreint) {
          const ids = new Set((p.data.sites as { id: number }[]).map(s => s.id))
          accessibles = actifs.filter(s => ids.has(s.id))
        }
      } catch {
        setPerimetre(null)
      }
      let userDefaultId: number | null = null
      try {
        const payload = JSON.parse(atob(token.split('.')[1]))
        userDefaultId = payload.site_defaut_id ?? null
      } catch {}
      const saved = localStorage.getItem('sigb_site_actif')
      const fromSaved = saved ? accessibles.find((s: Site) => s.id === Number(saved)) : null
      const fromUserDefault = userDefaultId ? accessibles.find((s: Site) => s.id === userDefaultId) : null
      setSiteActifState(fromSaved ?? fromUserDefault ?? accessibles[0] ?? null)
      return actifs
    } catch {
      return []
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { loadSites() }, [])

  const sitesAgent = perimetre?.restreint
    ? sites.filter(s => perimetre.sites.some(p => p.id === s.id))
    : sites

  const setSiteActif = (s: Site) => {
    setSiteActifState(s)
    localStorage.setItem('sigb_site_actif', String(s.id))
  }

  return (
    <Ctx.Provider value={{ sites, sitesAgent, perimetre, siteActif, setSiteActif, reloadSites: loadSites, loading }}>
      {children}
    </Ctx.Provider>
  )
}

export function useSite() {
  const ctx = useContext(Ctx)
  if (!ctx) throw new Error('useSite must be used within SiteProvider')
  return ctx
}
