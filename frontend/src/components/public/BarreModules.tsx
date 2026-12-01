import { Link, useLocation } from 'react-router-dom'
import { Bell, BookOpen, Calendar, Globe, Home, MapPin, Newspaper, Search, Smartphone, User, type LucideIcon } from 'lucide-react'
import { usePatronAuth } from '../../contexts/PublicAuthContext'
import { useModulesAffiches } from './PreferencesApplication'

const ICONES: Record<string, LucideIcon> = {
  bell: Bell, 'book-open': BookOpen, book: BookOpen, calendar: Calendar, globe: Globe, home: Home,
  'map-pin': MapPin, map: MapPin, newspaper: Newspaper, search: Search, user: User, monitorsmartphone: Smartphone,
}

/** Barre du bas sur téléphone : les modules que le lecteur a choisis. */
export default function BarreModules() {
  const { pathname } = useLocation()
  const { token } = usePatronAuth()
  const modules = useModulesAffiches(token)
  if (modules.length === 0) return null
  return (
    <>
      <div className="h-16 md:hidden" aria-hidden />
      <nav aria-label="Modules de l'application"
        className="md:hidden fixed bottom-0 inset-x-0 z-30 bg-white border-t border-gray-200 flex justify-around">
        {modules.slice(0, 6).map(m => {
          const Icone = ICONES[(m.icone ?? '').toLowerCase()] ?? Globe
          const actif = m.chemin === '/' ? pathname === '/' : pathname.startsWith(m.chemin)
          return (
            <Link key={m.code} to={m.chemin} aria-current={actif ? 'page' : undefined}
              className={`flex-1 min-w-0 flex flex-col items-center gap-0.5 py-2 text-[10px] leading-tight tracking-tighter font-medium ${actif ? 'text-primary' : 'text-gray-700'}`}>
              <Icone size={18} aria-hidden />
              <span className="max-w-full text-center [overflow-wrap:anywhere]">{m.libelle}</span>
            </Link>
          )
        })}
      </nav>
    </>
  )
}
