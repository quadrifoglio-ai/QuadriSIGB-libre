import { useQuery } from '@tanstack/react-query'
import axios from 'axios'

/**
 * Préférences du compte connecté sur les fonctions d'intelligence artificielle.
 *
 * Ce crochet est partagé par les écrans qui affichent ces fonctions et par la
 * page de préférences elle-même : une seule requête pour toute l'application,
 * et le même identifiant de cache, de sorte qu'un changement de réglage se
 * répercute immédiatement sur les écrans ouverts.
 *
 * Les valeurs par défaut sont actives : tant que la réponse n'est pas arrivée,
 * l'interface se comporte comme avant, et c'est la garde du serveur qui décide
 * réellement : l'affichage ne fait ici qu'éviter un appel inutile.
 */
export interface PreferencesIa {
  suggestions: boolean
  assistant: boolean
}

export const CLE_PREFERENCES_IA = ['preferences-ia'] as const

export function usePreferencesIa() {
  return useQuery<PreferencesIa>({
    queryKey: CLE_PREFERENCES_IA,
    queryFn: () => axios.get('/api/auth/preferences').then(r => r.data),
    staleTime: 5 * 60 * 1000,
  })
}
