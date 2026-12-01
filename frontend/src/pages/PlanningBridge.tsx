import { useQuery } from '@tanstack/react-query'
import axios from 'axios'
import { CalendarDays } from 'lucide-react'
import CadrePont from '../components/CadrePont'

export default function PlanningBridge() {
  const { data: config } = useQuery({
    queryKey: ['planning-config'],
    queryFn: () => axios.get('/api/planning/config').then(r => r.data),
  })

  if (!config?.actif) {
    return (
      <div className="p-8 max-w-2xl mx-auto text-center py-20">
        <CalendarDays size={48} className="mx-auto mb-4 text-gray-300" />
        <h2 className="text-xl font-bold text-gray-900 mb-2">Module Planning</h2>
        <p className="text-gray-500 mb-4">Le module Planning ouvre Bibsolver, le solveur de planning des équipes des bibliothèques.</p>
        <p className="text-sm text-gray-400">Pour l'activer, réglez ces paramètres dans <strong>Administration &rarr; Paramètres généraux</strong> :</p>
        <ul className="text-sm text-gray-400 mt-2 space-y-1">
          <li><code>bibsolver_url</code> : adresse de l'instance Bibsolver</li>
          <li><code>bibsolver_api_key</code> : jeton d'accès</li>
          <li><code>bibsolver_actif</code> : passer à 1</li>
        </ul>
      </div>
    )
  }

  return <CadrePont route="/api/planning/pont" adresse={config.url || ''} titre="Planning" droit="planning" />
}
