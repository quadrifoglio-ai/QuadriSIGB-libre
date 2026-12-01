import { useQuery } from '@tanstack/react-query'
import axios from 'axios'

export interface ValeurExemplaire {
  famille: 'statut' | 'gestion'
  code: string
  libelle: string
  pretable: boolean
  reservable: boolean
  visible_portail: boolean
  position: number
  systeme: boolean
  actif: boolean
  nb_exemplaires?: number
  deduit?: boolean
}

// Le référentiel vit en base : l'établissement y ajoute ses statuts et ses codes de gestion.
export function useValeursExemplaire(famille: 'statut' | 'gestion') {
  const { data = [] } = useQuery<ValeurExemplaire[]>({
    queryKey: ['valeurs-exemplaire', famille],
    queryFn: () => axios.get('/api/reseau/statuts-exemplaire', { params: { famille } }).then(r => r.data),
    staleTime: 5 * 60 * 1000,
  })
  return data
}

export function useStatutsExemplaire() {
  const statuts = useValeursExemplaire('statut')
  // Un statut déduit du prêt ne se pose pas à la main : il reste hors des listes de saisie.
  const actifs = statuts.filter(s => s.actif && !s.deduit)
  const libelle = (code: string) => statuts.find(s => s.code === code)?.libelle ?? code
  return { statuts, actifs, libelle }
}
