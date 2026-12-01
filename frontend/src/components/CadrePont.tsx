import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import { useAuth } from '../contexts/AuthContext'
import { detail } from './EnrolementTotp'

/**
 * Ouvre un module dans un cadre. L'adresse du cadre porte un jeton d'une minute, demandé à
 * l'ouverture : le jeton de session de l'agent ne quitte pas cette page.
 */
export default function CadrePont({ route, adresse, titre, droit }: { route: string; adresse?: string; titre: string; droit: string }) {
  const { hasModuleAdmin } = useAuth()
  const autorise = hasModuleAdmin(droit)
  const { data, error, isLoading } = useQuery<{ jeton: string; adresse?: string }>({
    queryKey: ['pont-module', route],
    queryFn: () => axios.post(route).then(r => r.data),
    enabled: autorise,
    // Un nouveau jeton recharge le cadre : il ne se redemande qu'à la prochaine ouverture de la page.
    staleTime: Infinity, gcTime: 0, retry: false, refetchOnWindowFocus: false, refetchOnReconnect: false,
  })

  if (!autorise) {
    return <p role="alert" className="p-8 text-sm text-gray-500">Votre compte ne porte pas le droit d'accès à ce module. L'administrateur peut l'accorder depuis la fiche de l'utilisateur.</p>
  }
  if (error) return <p role="alert" className="p-8 text-sm text-red-600">{detail(error, "Le passage vers ce module a échoué.")}</p>
  if (isLoading || !data) return <p className="p-8 text-sm text-gray-400">Ouverture du module…</p>

  return (
    <div className="flex flex-col h-full" style={{ minHeight: 'calc(100vh - 64px)' }}>
      <iframe
        src={`${(data.adresse || adresse || '').replace(/\/$/, '')}/bridge?token=${encodeURIComponent(data.jeton)}`}
        className="flex-1 border-0 w-full"
        style={{ minHeight: 'calc(100vh - 64px)' }}
        allow="clipboard-write"
        referrerPolicy="no-referrer"
        title={titre}
      />
    </div>
  )
}
